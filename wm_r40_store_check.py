"""R40 World Mobile — READ-ONLY store check for the hack / migration question (docs/r40_world_mobile_hack.md).

Opens metrics.db read-only (sqlite URI mode=ro) and prints, for World Mobile, what the live store holds of the series
the "migration, not new supply" question touches: the recovery self-mints net (outflow e), the Base direct mints, the
Ethereum migration burns, the buyback dollars (holder value), and whether total_supply_gross / option C ever formed
(the total supply in use). Writes nothing. No network, no key.

    python wm_r40_store_check.py                 # metrics.db in the current folder
    python wm_r40_store_check.py --db path\\to\\metrics.db
"""
import argparse
import sqlite3
import sys

P = "World Mobile"
SERIES = ("wm_recovery_new_supply_tokens", "wm_recovery_mint_tokens", "wm_recovery_burn_tokens",
          "wm_vesting_release_tokens", "wm_reward_new_supply_tokens", "wm_buyback_base_usd", "wm_buyback_bsc_usd",
          "wm_buyback_base_tokens", "wm_buyback_bsc_tokens", "total_supply_gross", "wmtx_cardano_supply_tokens",
          "total_supply", "circulating_supply", "market_cap_usd", "wm_buyback_held_tokens")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="metrics.db")
    a = ap.parse_args()
    con = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    print(f"store {a.db} (read-only) — {P}")
    for m in SERIES:
        r = con.execute("SELECT COUNT(*), SUM(value), MIN(date), MAX(date) FROM metrics WHERE project=? AND metric=?",
                        (P, m)).fetchone()
        last = con.execute("SELECT date, value, source FROM metrics WHERE project=? AND metric=? ORDER BY date DESC "
                           "LIMIT 1", (P, m)).fetchone()
        if not r[0]:
            print(f"  {m}: no rows")
            continue
        print(f"  {m}: {r[0]} rows {r[2]}..{r[3]} sum {r[1]:,.6f} | last {last[0]} {last[1]:,.6f} [{str(last[2])[:90]}]")
    print("  wm_recovery_new_supply_tokens, non-zero days:")
    for d, v in con.execute("SELECT date, value FROM metrics WHERE project=? AND metric='wm_recovery_new_supply_tokens' "
                            "AND value != 0 ORDER BY date", (P,)):
        print(f"     {d} {v:,.6f}")
    print("  total_supply sources (count by source):")
    for s, n, d0, d1 in con.execute("SELECT source, COUNT(*), MIN(date), MAX(date) FROM metrics WHERE project=? AND "
                                    "metric='total_supply' GROUP BY source", (P,)):
        print(f"     {n} rows {d0}..{d1} [{str(s)[:100]}]")
    con.close()
    return 0


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    raise SystemExit(main())
