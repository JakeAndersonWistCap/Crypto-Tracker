"""R41 World Mobile — READ-ONLY store check: decisions 1, 2 and 3 (docs/r40_world_mobile_hack.md § R41).

Never writes to the store. It opens metrics.db read-only (sqlite URI mode=ro) and:
  1. prints the inputs of the re-issue guard (decision 1): wm_recovery_mint_tokens from 2026-09-20 (every day held?),
     the running sum of the Base re-issues against the snapshot supply 1,013,930,149.415209, and the headroom;
     whether total_supply_gross / option C ever formed (decision 2); the circulating figure's flat run (decision 3);
  2. copies the store into a temporary folder (sqlite backup, from the read-only connection) and builds World Mobile
     alone from that COPY twice — BEFORE (the R40 treatment: the recovery self-mints net in outflow (e), option C's
     re-issue a constant 0, no hack-origin subtraction, no circulating label) and AFTER (this commit) — then prints the
     cells that move: Dilution (e), TOTAL DILUTION, Outflow (e), net holder yield, total supply, FDV, circulating.
The temporary folder is deleted at the end (--keep keeps it). No network, no key.

    python wm_r41_store_check.py                       # metrics.db in the current folder, as-of = newest circulating day
    python wm_r41_store_check.py --db path\\to\\metrics.db --asof 2026-12-02
"""
import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

P = "World Mobile"
HERE = Path(__file__).resolve().parent
CAP = 1_013_930_149.415209
FROM = "2026-09-20"
REWARD_HUB = {"2026-10-07": 4_998_601.0}
SHOW = re.compile(r"Dilution \(e\)|TOTAL DILUTION|Outflow \(e\)|NET HOLDER YIELD|Net holder yield|DILUTION, % OF MARKET|"
                  r"Dilution, % of market cap|Total dilution|Total supply \(tokens\)|FDV \(\$\)|\|FDV$|"
                  r"Circulating supply \(used\)|our convention|Revenue to holders", re.I)


def _build(variant: str, db: str, out: str, asof: str) -> None:
    """One World Mobile build from the COPY at `db` (subprocess: a clean config per variant)."""
    sys.path.insert(0, str(HERE))
    os.chdir(HERE)
    os.environ["TOKEN_METRICS_STORE_VALUES"] = "1"
    import pandas as pd
    import config
    import store as sm
    import build_workbook as bw
    if variant == "before":                       # the R40 treatment, for the comparison only
        config.OUTFLOW_CATEGORIES[P]["e"] = ("wm_vesting_release_tokens", "wm_recovery_new_supply_tokens")
        spec = config.PROJECT_BY_NAME[P]["total_supply_option_c"]
        spec.pop("reissue_cum_metric", None)
        spec.pop("hack_origin", None)
        for k in [k for k in getattr(config, "CELL_QUALIFIERS", {}) if k[0] == P]:
            config.CELL_QUALIFIERS.pop(k)
    sm.DB_PATH = db
    st = sm.Store(db)
    try:
        bw.build_workbook(st, Path(out) / "audit.xlsx", asof=pd.Timestamp(asof), reader_path=Path(out) / "reader.xlsx",
                          only=[P])
    finally:
        st.close()
    import project_freeze as pf
    json.dump(pf.cells(str(Path(out) / "audit.xlsx"), str(Path(out) / "reader.xlsx"), P),
              open(Path(out) / "cells.json", "w", encoding="utf-8"), ensure_ascii=False)


def _store_facts(con) -> str:
    q = lambda sql, *a: con.execute(sql, a).fetchall()            # noqa: E731
    print(f"\n[1] THE RE-ISSUE GUARD (decision 1): cap = the snapshot supply {CAP:,.6f} (Ethereum block 26,016,081)")
    rows = q("SELECT date, value FROM metrics WHERE project=? AND metric='wm_recovery_mint_tokens' ORDER BY date", P)
    if not rows:
        print("  wm_recovery_mint_tokens: NO ROWS — the guard (and outflow (e)) has no value")
    else:
        import datetime as dt
        days = {str(d)[:10]: float(v) for d, v in rows}
        d0, d1 = dt.date.fromisoformat(FROM), dt.date.fromisoformat(max(days))
        holes, run, d = [], 0.0, d0
        while d <= d1:
            k = d.isoformat()
            if k not in days:
                holes.append(k)
            elif not holes:
                run += days[k] - REWARD_HUB.get(k, 0.0)
            d += dt.timedelta(days=1)
        print(f"  wm_recovery_mint_tokens: {len(rows)} rows {min(days)}..{max(days)}, sum {sum(days.values()):,.6f}")
        print(f"  days missing from {FROM} to {max(days)}: {len(holes)}" + (f" (first {holes[:5]})" if holes else ""))
        if holes:
            print(f"  running sum of re-issues to the day before the first hole: {run:,.6f} — the guard has NO VALUE "
                  f"from {holes[0]} (unknown, never 0), so outflow (e) has none either")
        else:
            print(f"  running sum of Base re-issues {FROM}..{max(days)} (less the 4,998,601 reward-hub mint): {run:,.6f}")
            print(f"  headroom to the cap: {CAP - run:,.6f}  -> excess counted as new supply (e): {max(0.0, run - CAP):,.6f}")
    print("\n[2] CHAIN SUMS (decision 2): total_supply_gross / option C on the store")
    for m in ("total_supply_gross", "wmtx_cardano_supply_tokens"):
        r = q("SELECT COUNT(*), MIN(date), MAX(date) FROM metrics WHERE project=? AND metric=?", P, m)[0]
        print(f"  {m}: {r[0]} rows {r[1]}..{r[2]}")
    for s, n, a, b in q("SELECT source, COUNT(*), MIN(date), MAX(date) FROM metrics WHERE project=? AND "
                        "metric='total_supply' GROUP BY source", P):
        print(f"  total_supply: {n} rows {a}..{b} [{str(s)[:90]}]")
    print("\n[3] CIRCULATING (decision 3): CoinGecko's figure, its flat run")
    rows = q("SELECT date, value, source FROM metrics WHERE project=? AND metric='circulating_supply' ORDER BY date DESC "
             "LIMIT 400", P)
    if rows:
        v0, since = round(rows[0][1]), rows[0][0]
        for d, v, _s in rows:
            if round(v) != v0:
                break
            since = d
        print(f"  newest {rows[0][0]}: {rows[0][1]:,.0f} [{str(rows[0][2])[:60]}]; the same figure every stored day "
              f"since {str(since)[:10]}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="metrics.db")
    ap.add_argument("--asof", default=None)
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--_build", nargs=3, help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a._build:
        _build(a._build[0], a._build[1], a._build[2], a.asof)
        return 0
    db = str(Path(a.db).resolve())
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    asof = a.asof or str(con.execute("SELECT MAX(date) FROM metrics WHERE metric='circulating_supply'").fetchone()[0])[:10]
    print(f"store {db} (read-only) — {P}, as-of {asof}")
    _store_facts(con)
    tmp = tempfile.mkdtemp(prefix="wm_r41_")
    try:
        copy = os.path.join(tmp, "metrics_copy.db")
        dst = sqlite3.connect(copy)
        con.backup(dst)
        dst.close()
        con.close()
        res = {}
        for v in ("before", "after"):
            out = os.path.join(tmp, v)
            os.makedirs(out)
            print(f"\nbuilding {v} (World Mobile only, from the copy) ...", flush=True)
            r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--asof", asof, "--_build", v, copy, out],
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            if r.returncode:
                print(f"  BUILD FAILED ({v}):\n{r.stderr[-3000:]}")
                return 1
            res[v] = json.load(open(os.path.join(out, "cells.json"), encoding="utf-8"))
        print(f"\nBEFORE (R40 treatment) -> AFTER (R41) — {P}, as-of {asof}")
        for k in sorted(set(res["before"]) | set(res["after"])):
            if not SHOW.search(k):
                continue
            b, f = res["before"].get(k, "<none>"), res["after"].get(k, "<none>")
            mark = "  " if b == f else "* "
            print(f"{mark}{k}\n      before: {str(b)[:160]}\n      after:  {str(f)[:160]}")
    finally:
        if a.keep:
            print(f"\nkept: {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    raise SystemExit(main())
