"""R39 (Jake 2026-12-01): OriginTrail (TRAC) read-only store check for the laptop. Opens metrics.db READ-ONLY; writes,
fetches and bills nothing.

    python r39_trac_store_check.py [--db metrics.db]

Prints:
  1. per OriginTrail series of the chain route (fetch/origintrail.py, tier origintrail_chain): row count, first and
     last date, the last value — or "NO ROWS";
  2. fetch_status for (origintrail_chain, OriginTrail): last attempt, last success, last error;
  3. the last 8 run_log lines of the origintrail_chain tier (status, rows, message cut to 200 characters).
Expected after `python token_metrics.py --project OriginTrail`: rows for every series below, the last date
yesterday (UTC), and an `ok` run_log line. docs/r39_origintrail.md says what to paste back.
"""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

SERIES = ("locked_tokens", "trac_publish_fees_tokens", "fees_usd", "revenue_usd", "trac_staker_rewards_tokens",
          "trac_staker_rewards_usd", "trac_pca_schedule_tokens", "price_usd", "market_cap_usd")


def main() -> int:
    import sys                                   # noqa: PLC0415
    if hasattr(sys.stdout, "reconfigure"):      # R40: utf-8 on Windows PowerShell 5.1 (cp1252 crashed on '\u2212')
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default="metrics.db")
    a = ap.parse_args()
    con = sqlite3.connect(f"file:{Path(a.db).resolve().as_posix()}?mode=ro", uri=True)
    print("[1] OriginTrail series")
    for m in SERIES:
        n, lo, hi = con.execute("SELECT COUNT(*), MIN(date), MAX(date) FROM metrics WHERE project='OriginTrail' "
                                "AND metric=?", (m,)).fetchone()
        if not n:
            print(f"  {m}: NO ROWS")
            continue
        v = con.execute("SELECT value FROM metrics WHERE project='OriginTrail' AND metric=? ORDER BY date DESC "
                        "LIMIT 1", (m,)).fetchone()[0]
        print(f"  {m}: {n} rows, {lo[:10]} .. {hi[:10]}, last {v:,.2f}")
    print("[2] fetch_status origintrail_chain / OriginTrail")
    for r in con.execute("SELECT last_attempt_at, last_success_at, last_error, last_rows FROM fetch_status "
                         "WHERE source='origintrail_chain' AND project='OriginTrail'"):
        print(f"  attempt {r[0]} | success {r[1]} | rows {r[3]} | error {str(r[2] or '')[:200]}")
    print("[3] run_log origintrail_chain (last 8)")
    for r in con.execute("SELECT ts, status, rows, message FROM run_log WHERE source='origintrail_chain' "
                         "ORDER BY ts DESC LIMIT 8"):
        print(f"  {r[0]} {r[1]} rows={r[2]} {str(r[3] or '')[:200]}")
    return 0


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    raise SystemExit(main())
