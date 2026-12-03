"""solana_issuance_history.py — Solana's gross issuance history by epoch, keyless (R36 lane 2, Jake 2026-11-30).

    python solana_issuance_history.py --days 400            # read-only: fetch, print the daily series and its sums
    python solana_issuance_history.py --days 400 --write    # also store it (only days before our own first read)

THE SOURCE: Trillium's epoch_data API (config.SOLANA_ISSUANCE_HISTORY; CC BY 4.0, "Fueled By Trillium"), one call per
epoch, User-Agent token-metrics-check/1.0. Per epoch it serves the inflation rewards paid to validators (commission) and
to delegators — the ACTUAL rewards the chain created for that epoch, summed from the reward records, not rate x supply.

THE DAILY SERIES: each epoch's total is spread over its own block-time span (its first block to the next epoch's first
block) and summed per UTC day — the per-day basis our own read uses (fetch/solana.SolanaChain: EpochRewards total ÷ the
epoch's measured days). A day is formed only where the epochs held cover ALL of it: a missing epoch, a field that is not
a number, or a span that does not join the next one leaves the days it touches unformed (unknown, never 0).

THE HANDOVER (config series_handover gross_issuance_tokens): Trillium before our own first read, our EpochRewards read
from it. --write stores only days before the first stored solana_rpc row, so the legs never share a day.

WHY NOT THE PUBLIC RPC: getInflationReward is per account; the EpochRewards sysvar holds only the latest epoch; since
partitioned rewards (SIMD-0118) an epoch's stake rewards are paid over hundreds of blocks, each read in full by getBlock.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

import config  # noqa: E402

SPEC = config.SOLANA_ISSUANCE_HISTORY


def fetch_epoch(epoch: int, timeout: float = 40.0) -> dict | None:
    """One epoch's record, or None when it cannot be read (a hole, never a 0)."""
    req = urllib.request.Request(SPEC["url"].format(epoch=epoch), headers={"User-Agent": SPEC["user_agent"]})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                j = json.loads(r.read().decode("utf-8"))
            return j if isinstance(j, dict) and int(j.get("epoch", -1)) == epoch else None
        except Exception:  # noqa: BLE001 — retried, then a hole
            time.sleep(2.0 * (attempt + 1))
    return None


def epoch_total(rec: dict) -> float | None:
    """The epoch's inflation rewards in SOL: the total field, which must equal its two parts (else not used)."""
    try:
        tot = float(rec[SPEC["field"]])
        parts = sum(float(rec[k]) for k in SPEC["parts"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (math.isfinite(tot) and tot > 0) or abs(tot - parts) > 1e-6 * max(tot, 1.0):
        return None
    return tot


def daily_rows(records: dict) -> list[tuple]:
    """[(UTC day, SOL issued that day)] from {epoch: record}. An epoch is used where its total reads and its span
    (min_block_time .. the next epoch's min_block_time) is positive; a day is kept only where used epochs cover every
    second of it."""
    eps = sorted(records)
    spans = []
    for e in eps:
        nxt = records.get(e + 1)
        tot = epoch_total(records[e])
        try:
            t0 = int(records[e]["min_block_time"])
            t1 = int(nxt["min_block_time"]) if nxt else None
        except (KeyError, TypeError, ValueError):
            continue
        if tot is None or t1 is None or t1 <= t0:
            continue
        spans.append((t0, t1, tot / (t1 - t0)))
    if not spans:
        return []
    covered: dict = {}
    issued: dict = {}
    for t0, t1, rate in spans:
        d = pd.Timestamp(t0, unit="s").normalize()
        while d.value // 10 ** 9 < t1:
            ds, de = d.value // 10 ** 9, d.value // 10 ** 9 + 86400
            s, e = max(ds, t0), min(de, t1)
            if e > s:
                covered[d] = covered.get(d, 0) + (e - s)
                issued[d] = issued.get(d, 0.0) + rate * (e - s)
            d += pd.Timedelta(days=1)
    return [(d, issued[d]) for d in sorted(issued) if covered[d] >= 86400]


def first_own_day(db_path) -> pd.Timestamp | None:
    import sqlite3
    con = sqlite3.connect(db_path)
    try:
        r = con.execute("SELECT MIN(date) FROM metrics WHERE project=? AND metric=? AND source=?",
                        (SPEC["project"], SPEC["metric"], SPEC["handover_to"])).fetchone()
    finally:
        con.close()
    return pd.Timestamp(r[0]) if r and r[0] else None


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):          # R40: Windows PowerShell 5.1 prints cp1252 otherwise
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--days", type=int, default=400, help="how far back to read (calendar days before today)")
    ap.add_argument("--write", action="store_true", help="store the days before our own first read")
    a = ap.parse_args(argv)
    # the newest epoch: from the API's own recent list's first entry would be one more call; the chain's own
    # getEpochInfo is the reader we already use
    from fetch.solana import SolanaRPC
    cur = int(SolanaRPC().epoch_info()["epoch"])
    lo = cur - a.days - 1                    # an epoch lasts at least ~1 day, so --days epochs back cover --days days
    recs, holes = {}, []
    for e in range(max(lo, 0), cur):
        j = fetch_epoch(e)
        if j is None:
            holes.append(e)
        else:
            recs[e] = j
        time.sleep(float(SPEC["pause_s"]))
    rows = daily_rows(recs)
    cutoff = pd.Timestamp.utcnow().tz_localize(None).normalize() - pd.Timedelta(days=a.days)
    rows = [(d, v) for d, v in rows if d >= cutoff]
    print(f"epochs read {len(recs)} ({min(recs) if recs else '-'}..{max(recs) if recs else '-'}), holes {holes}")
    if rows:
        print(f"days formed {len(rows)}: {rows[0][0].date()}..{rows[-1][0].date()}, "
              f"{sum(v for _, v in rows):,.0f} SOL")
    if not a.write:
        return 0
    import store as sm
    from fetch.base import tidy
    own = first_own_day(sm.DB_PATH)
    keep = [(d, v) for d, v in rows if own is None or d < own]
    frame = tidy(keep, SPEC["project"], SPEC["metric"], SPEC["label"], 1)
    st = sm.Store(sm.DB_PATH)
    try:
        st.upsert(frame)
    finally:
        st.close()
    print(f"stored {len(frame)} day(s) before {own.date() if own is not None else '(no own read yet)'}")
    return 0


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    sys.exit(main())
