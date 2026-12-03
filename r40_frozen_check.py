"""R40 frozen lane: read-only figures from Jake's live workbook and store (docs/r40_frozen.md).

READ-ONLY. Opens token_metrics_audit.xlsx (openpyxl, read_only) and metrics.db (sqlite URI mode=ro); writes, fetches and
bills nothing; imports nothing from the repo.

    python r40_frozen_check.py [--audit token_metrics_audit.xlsx] [--db metrics.db]

Prints, for paste-back:
  1. NEAR's Subsidy cover and Leakage (ii) both ways, from the audit workbook's Data tab (Q0 totals over their covered
     days, as build_workbook's _flow_rate does): (b) = MPC payouts as now; and (b) = validator rewards + MPC payouts.
  2. Ether.fi's lock and float rows (the stake the float uses, locked_tokens, locked_tokens_underlying, circulating,
     free float) as the workbook holds them.
  3. The Review Queue rows of GEODNET flat_supply, Near impossible_relation and Uniswap onchain_vs_coingecko since
     2026-11-25 (their config answers expired 2026-11-30; r38_review_rows.py does not query these three keys).
A value not found prints as "not found" -- never 0.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

DATA_ROWS = {
    "Near": ("revenue_total_usd", "outflow_a_usd", "outflow_b_usd", "outflow_a_tokens", "outflow_b_tokens",
             "near_mpc_operator_payouts_tokens"),
    "Ether.fi": ("circulating_supply", "circulating_supply_used", "sethfi_staked_all_chains_tokens", "locked_tokens",
                 "locked_tokens_underlying", "sethfi_accountant_rate", "free_float_tokens"),
}
RQ_KEYS = (("GEODNET", "circulating_supply", "flat_supply"), ("Near", "circulating_supply", "impossible_relation"),
           ("Uniswap", "circulating_supply", "onchain_vs_coingecko"))


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _data_rows(audit: Path) -> dict:
    import openpyxl
    wb = openpyxl.load_workbook(audit, read_only=True, data_only=True)
    ws = wb["Data"]
    it = ws.iter_rows(values_only=True)
    hdr = list(next(it))
    col = {h: i for i, h in enumerate(hdr) if h}
    want = {f"{p}|{m}" for p, ms in DATA_ROWS.items() for m in ms}
    out = {}
    q0 = next(h for h in hdr if h and str(h).startswith("Q0 (flow"))
    q0d = "Q0: days of the 90 the series existed for"
    now = next(h for h in hdr if h and str(h).startswith("Now ("))
    for r in it:
        if r and r[0] in want:
            out[r[0]] = {"latest": r[col["Latest date"]], "source": r[col["Source (of latest point)"]],
                         "now": r[col[now]], "q0": r[col[q0]], "q0_days": r[col[q0d]]}
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--audit", default="token_metrics_audit.xlsx")
    ap.add_argument("--db", default="metrics.db")
    a = ap.parse_args()
    audit = Path(a.audit).resolve()
    rows = _data_rows(audit) if audit.exists() else {}
    print(f"audit {audit} ({'read' if rows else 'NOT FOUND or no rows'})\n")
    for k in sorted(rows):
        d = rows[k]
        print(f"  {k}: latest {d['latest']} | now {d['now']} | Q0 {d['q0']} over {d['q0_days']} day(s) | {d['source']}")

    print("\n=== 1. NEAR subsidy cover, both ways (revenue per covered day / (b) per covered day; leakage = max(0, 1 - cover))")

    def rate(m):
        d = rows.get(f"Near|{m}") or {}
        t, n = _num(d.get("q0")), _num(d.get("q0_days"))
        return (t / n) if t is not None and n else None

    rv, a_, b_ = rate("revenue_total_usd"), rate("outflow_a_usd"), rate("outflow_b_usd")
    # R41 decision 9: on a workbook built from R41 on, outflow_b_usd IS validator rewards + MPC payouts and there is no
    # outflow_a_usd row (the first line is then the decided figure; the other two print "not found")
    for label, den in (("as built: (b) = outflow_b_usd (R41 on: validator rewards + MPC payouts; before: MPC payouts)",
                        b_),
                       ("pre-R41 workbook: (b) = validator rewards (a) + MPC payouts", (a_ + b_) if a_ is not None
                        and b_ is not None else None),
                       ("validator rewards alone (a bound only: MPC adds to it)", a_)):
        if rv is None or den is None or den == 0:
            print(f"  {label}: not found (revenue/day {rv}, denominator/day {den})")
        else:
            cov = rv / den
            print(f"  {label}: revenue/day {rv:,.2f} / {den:,.2f} = {cov:.4f}x; leakage (ii) {max(0.0, 1 - cov):.4f}")

    print("\n=== 2. Ether.fi lock and float (the Data rows above); lock rate = stake / circulating in use "
          "(circulating_supply_used)")
    st = _num((rows.get("Ether.fi|sethfi_staked_all_chains_tokens") or {}).get("now"))
    ci = _num((rows.get("Ether.fi|circulating_supply_used") or {}).get("now"))
    print(f"  stake used by the float {st} / circulating in use {ci} = "
          + (f"{st / ci:.6f}" if st is not None and ci else "not found"))

    print("\n=== 3. Review Queue rows since 2026-11-25 for the three keys")
    db = Path(a.db).resolve()
    if not db.exists():
        print(f"  no store at {db}")
        return
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    last = con.execute("SELECT run_id FROM review_queue ORDER BY ts DESC, rowid DESC LIMIT 1").fetchone()
    print(f"  latest review_queue run {last[0] if last else None}")
    for p, m, reason in RQ_KEYS:
        got = con.execute("SELECT run_id, date, value, prior_value, action, basis FROM review_queue WHERE project=? AND "
                          "metric=? AND reason=? AND date >= ? ORDER BY run_id DESC, rowid DESC LIMIT 3",
                          (p, m, reason, "2026-11-25")).fetchall()
        print(f"  {p} | {m} | {reason}: {len(got)} row(s)")
        for run_id, d, v, pv, action, basis in got:
            print(f"     run {run_id} date {d} value {v} prior {pv} action {action}")
            if basis:
                print(f"     basis {str(basis)[:300]}")


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    main()
