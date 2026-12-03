"""R37 (Jake 2026-12-01): read-only store checks for the laptop. Opens metrics.db READ-ONLY; writes, fetches and bills
nothing.

    python r37_store_check.py [--db metrics.db] [--eth-p2p-csv "<path to Ethereum - P2P Transfer Volume.csv>"]

Prints:
  1. HEAD commit.
  2. Ethereum and NEAR settlement rows (settlement_volume_usd, p2p_transfer_volume_usd): per source the first/last
     date and row count; the last 5 values; the 365-day sum to the last stored day (and how many of the 365 days hold).
  3. NEAR's February restate: which of 2026-02-06..2026-02-28 hold p2p_transfer_volume_usd.
  4. Ethereum's R20 overlap 2026-05-28..2026-08-25: settlement and P2P summed per source; with --eth-p2p-csv, our
     BigQuery P2P against Artemis's P2P directly (docs/r37_ethereum_seam.md predicts about +7%, implied).
  5. Review answers whose `until` has passed: does the store's latest review queue still hold the row (it now FLAGS);
     NEAR stage 2: config.near_stage2_refusal for today (the month-bound approval).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sqlite3
import subprocess
from pathlib import Path

import pandas as pd

import config

ROOT = Path(__file__).resolve().parent
SERIES = ("settlement_volume_usd", "p2p_transfer_volume_usd")


def _ro(db: str) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{Path(db).resolve().as_posix()}?mode=ro", uri=True)


def _q(con, sql, args=()):
    return pd.read_sql_query(sql, con, params=args)


def settlement(con) -> None:
    for proj in ("Ethereum", "Near"):
        for m in SERIES:
            df = _q(con, "SELECT date, value, source FROM metrics WHERE project=? AND metric=? ORDER BY date",
                    (proj, m))
            print(f"\n[{proj} / {m}] {len(df)} row(s)")
            if df.empty:
                continue
            for src, g in df.groupby("source"):
                print(f"  source {src}: {g.date.min()} .. {g.date.max()} ({len(g)} rows)")
            last5 = df.tail(5)
            print("  last 5: " + "; ".join(f"{r.date} {r.value:,.0f} [{str(r.source)[:40]}]"
                                           for r in last5.itertuples()))
            d = pd.to_datetime(df.date.str[:10])
            end = d.max()
            win = df[(d > end - pd.Timedelta(days=365)) & (d <= end)]
            print(f"  365-day sum to {end.date()}: {win.value.sum():,.0f} USD over {len(win)} of 365 day(s)"
                  + ("" if len(win) == 365 else "  <- NOT a full year, the key cannot use it"))


def near_feb(con) -> None:
    df = _q(con, "SELECT date, value, source FROM metrics WHERE project='Near' AND metric='p2p_transfer_volume_usd' "
                 "AND date >= '2026-02-06' AND date <= '2026-02-28' ORDER BY date")
    held = set(df.date.str[:10])
    want = [str(x.date()) for x in pd.date_range("2026-02-06", "2026-02-28")]
    miss = [x for x in want if x not in held]
    print(f"\n[NEAR restate] 2026-02-06..2026-02-28: {len(want) - len(miss)} of {len(want)} day(s) held"
          + (f"; MISSING {miss}" if miss else "; all present"))
    for src, g in df.groupby("source"):
        print(f"  source {src}: {g.date.min()[:10]} .. {g.date.max()[:10]} ({len(g)} rows)")


def eth_overlap(con, csv: str | None) -> None:
    lo, hi = "2026-05-28", "2026-08-25"
    print(f"\n[Ethereum R20 overlap {lo}..{hi}]")
    for m in SERIES + ("dex_volume_usd", "nft_volume_usd"):
        df = _q(con, "SELECT source, COUNT(*) n, SUM(value) s FROM metrics WHERE project='Ethereum' AND metric=? "
                     "AND substr(date,1,10) BETWEEN ? AND ? GROUP BY source", (m, lo, hi))
        for r in df.itertuples():
            print(f"  {m} [{str(r.source)[:60]}]: {r.n} day(s), {r.s / 1e9:,.1f} bn")
    if csv:
        a = pd.read_csv(csv, encoding="utf-8-sig")
        a.columns = ["d", "v"]
        a["d"] = pd.to_datetime(a.d).dt.strftime("%Y-%m-%d")
        a = a[(a.d >= lo) & (a.d <= hi)].set_index("d").v
        ours = _q(con, "SELECT substr(date,1,10) d, value v FROM metrics WHERE project='Ethereum' AND "
                       "metric='p2p_transfer_volume_usd' AND substr(date,1,10) BETWEEN ? AND ?", (lo, hi)).set_index("d").v
        common = a.index.intersection(ours.index)
        if len(common):
            print(f"  P2P direct, {len(common)} common day(s): ours {ours[common].sum() / 1e9:,.1f} bn vs Artemis "
                  f"{a[common].sum() / 1e9:,.1f} bn = {100 * (ours[common].sum() / a[common].sum() - 1):+.2f}%")
        else:
            print("  P2P direct: no common day (our BigQuery P2P is not stored on the overlap)")


def etherfi(con) -> None:
    """R37 item 6: the buyback did not stop (docs/r37_etherfi_buyback.md). The stale line comes from the second leg
    (programmatic_buyback_tokens, from 2026-09-03) having no rows, so build_workbook._buyback_leg_views leaves every day
    from 2026-09-03 out. This shows whether the live store holds that leg."""
    print("\n[Ether.fi buyback legs]")
    for m in ("actual_buyback_tokens", "programmatic_buyback_tokens"):
        df = _q(con, "SELECT source, MIN(date) lo, MAX(date) hi, COUNT(*) n, SUM(value) s FROM metrics WHERE "
                     "project='Ether.fi' AND metric=? GROUP BY source", (m,))
        if df.empty:
            print(f"  {m}: NO ROWS" + ("  <- the cause of the stale line: every day from 2026-09-03 is left out"
                                       if m == "programmatic_buyback_tokens" else ""))
        for r in df.itertuples():
            print(f"  {m} [{str(r.source)[:50]}]: {r.lo[:10]} .. {r.hi[:10]} ({r.n} rows, {r.s:,.0f} ETHFI)")


def flags(con) -> None:
    today = pd.Timestamp.today().normalize()
    print(f"\n[review answers past their `until`, judged on {today.date()}]")
    try:
        last = con.execute("SELECT run_id FROM review_queue ORDER BY rowid DESC LIMIT 1").fetchone()
        rq = _q(con, "SELECT * FROM review_queue WHERE run_id=?", (last[0],)) if last else pd.DataFrame()
    except sqlite3.Error as e:
        rq = pd.DataFrame()
        print(f"  review_queue unreadable: {e}")
    for a in config.REVIEW_ANSWERED:
        if not a.get("until") or pd.Timestamp(a["until"]) >= today:
            continue
        hit = rq[(rq.get("project") == a["project"]) & (rq.get("metric") == a["metric"])
                 & (rq.get("reason") == a["reason"])] if len(rq) else rq
        state = (f"FLAGS ({len(hit)} row(s) in the latest review queue, answer expired {a['until']})" if len(hit)
                 else f"no row in the latest review queue (answer expired {a['until']}; nothing flags)")
        print(f"  {a['project']} / {a['metric']} / {a['reason']}: {state}")
    done_file = ROOT / "data" / "near" / "wallet_inflow_days.json"
    try:
        ran_on = json.loads(done_file.read_text()).get("ran_on")
    except (OSError, ValueError):
        ran_on = None
    why = config.near_stage2_refusal(True, dt.datetime.now(tz=dt.timezone.utc).date(), ran_on)
    print(f"\n[NEAR stage 2, today {dt.datetime.now(tz=dt.timezone.utc).date()}] stage 1 ran {ran_on}: "
          + (f"REFUSED - {why}" if why else "allowed (approval in force this month)"))


def main() -> int:
    import sys                                   # noqa: PLC0415
    if hasattr(sys.stdout, "reconfigure"):      # R40: utf-8 on Windows PowerShell 5.1 (cp1252 crashed on '\u2212')
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=str(ROOT / "metrics.db"))
    ap.add_argument("--eth-p2p-csv", default=None)
    a = ap.parse_args()
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT, check=False).stdout
    print(f"HEAD {head.strip()}  store {Path(a.db).name} (read-only)")
    con = _ro(a.db)
    try:
        settlement(con)
        near_feb(con)
        eth_overlap(con, a.eth_p2p_csv)
        etherfi(con)
        flags(con)
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    raise SystemExit(main())
