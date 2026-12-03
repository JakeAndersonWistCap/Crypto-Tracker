"""R38: the nine Review Queue rows whose config.REVIEW_ANSWERED entry expired 2026-11-30, as the live store holds them.

READ-ONLY. Opens metrics.db with sqlite's URI mode=ro; writes, fetches and bills nothing; imports nothing from the repo.

    python r38_review_rows.py [--db metrics.db] [--days 5]

For each row (docs/r38_review_renewals.md): the latest review_queue rows for (project, metric, reason) with their run,
value, prior value and basis; any review_resolutions entry; and the last N stored days of the series the answer quotes.
Aethir's line also prints ours (circulating_supply_first_party) against CoinGecko's (circulating_supply) and the gap.
A value not in the store prints as "not stored" -- never 0.
"""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

ROWS = [
    ("Ether.fi", "locked_tokens", "supply_partial",
     ("locked_tokens", "locked_tokens_underlying", "sethfi_shares_arbitrum", "sethfi_shares_base",
      "sethfi_shares_optimism", "sethfi_shares_scroll", "sethfi_accountant_rate")),
    ("Ether.fi", "locked_tokens_underlying", "supply_partial", ("locked_tokens_underlying",)),
    ("Aethir", "circulating_supply", "onchain_vs_coingecko", ("circulating_supply_first_party", "circulating_supply")),
    ("Aethir", "locked_tokens_wrapper", "supply_partial", ("locked_tokens_wrapper", "locked_tokens")),
    ("Aethir", "total_supply", "supply_partial", ("total_supply",)),
    ("World Mobile", "total_supply_gross", "out_of_bounds", ("total_supply_gross", "wmtx_cardano_supply_tokens")),
    ("World Mobile", "total_supply_gross", "supply_partial", ()),
    ("Hyperliquid", "gross_burn_tokens", "supply_partial",
     ("gross_burn_tokens", "core_burn_tokens", "hyperevm_priority_burn_tokens")),
    ("Maple", "treasury_holding_tokens_chain", "supply_partial",
     ("treasury_holding_tokens_chain", "treasury_holding_tokens")),
]


def _fmt(v) -> str:
    return "not stored" if v is None else f"{v:,.4f}"


def _tables(con) -> set[str]:
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def main() -> None:
    import sys                                   # noqa: PLC0415
    if hasattr(sys.stdout, "reconfigure"):      # R40: utf-8 on Windows PowerShell 5.1 (cp1252 crashed on '\u2212')
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default="metrics.db")
    ap.add_argument("--days", type=int, default=5, help="stored days to print per series (default 5)")
    a = ap.parse_args()
    p = Path(a.db).resolve()
    if not p.exists():
        raise SystemExit(f"no store at {p}")
    con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
    tables = _tables(con)
    last_run = con.execute("SELECT MAX(run_id) FROM review_queue").fetchone()[0]
    print(f"store {p} (read-only); latest review_queue run {last_run}\n")
    for i, (project, metric, reason, series) in enumerate(ROWS, 1):
        print(f"=== {i}. {project} | {metric} | {reason}")
        rq = con.execute(
            "SELECT run_id, date, value, prior_value, action, source, basis FROM review_queue "
            "WHERE project=? AND metric=? AND reason=? ORDER BY run_id DESC, rowid DESC LIMIT 3",
            (project, metric, reason)).fetchall()
        if not rq:
            print("  review_queue: no row for this key")
        for run_id, date, v, pv, action, src, basis in rq:
            tag = "  (latest run)" if run_id == last_run else ""
            print(f"  RQ run {run_id}{tag} date {date} value {_fmt(v)} prior {_fmt(pv)} action {action}")
            print(f"     source {src}")
            if basis:
                print(f"     basis {basis[:300]}")
        if "review_resolutions" in tables:
            for r in con.execute("SELECT date, resolution, note, resolved_on, resolved_by FROM review_resolutions "
                                 "WHERE project=? AND metric=? AND reason=?", (project, metric, reason)):
                print(f"  RESOLVED {r}")
        for m in series:
            rows = con.execute("SELECT date, value, source FROM metrics WHERE project=? AND metric=? "
                               "ORDER BY date DESC LIMIT ?", (project, m, a.days)).fetchall()
            if not rows:
                print(f"  {m}: not stored")
                continue
            print(f"  {m}:")
            for d, v, s in rows:
                print(f"     {d}  {_fmt(v)}  [{s}]")
        if project == "Aethir" and reason == "onchain_vs_coingecko":
            q = ("SELECT date, value FROM metrics WHERE project='Aethir' AND metric=? ORDER BY date DESC LIMIT 1")
            ours = con.execute(q, ("circulating_supply_first_party",)).fetchone()
            cg = con.execute(q, ("circulating_supply",)).fetchone()
            if ours and cg and cg[1]:
                print(f"  ours {ours[0]} {ours[1]:,.0f} vs CoinGecko {cg[0]} {cg[1]:,.0f}: {ours[1] / cg[1] - 1:+.2%} "
                      f"(schedule: May 2026 20,128,764,593; Nov 24,798,862,034; Dec 25,544,173,917)")
            else:
                print("  ours vs CoinGecko: not formed (a leg is not stored)")
        print()
    con.close()


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    main()
