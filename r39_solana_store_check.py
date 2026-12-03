"""R39 (Jake 2026-12-01): read-only checks of Solana on the laptop's store and live workbooks. Opens metrics.db
READ-ONLY and the two workbooks read-only; writes, fetches and bills nothing.

    python r39_solana_store_check.py [--db metrics.db] [--reader token_metrics.xlsx] [--audit token_metrics_audit.xlsx]

Prints:
  1. HEAD commit.
  2. Per Solana series that feeds holder value, burns and the float: each source's first / last date and row count
     (gross_burn_tokens, actual_buyback_tokens, actual_buyback_usd, price_usd, revenue_usd, holders_revenue_usd,
     circulating_supply, solana_staked_tokens, solana_noncirc_staked_tokens, solana_staked_circulating_tokens,
     gross_issuance_tokens).
  3. The audit file's Data rows for Solana's holder value / buyback / burn / float series: Latest date, Source of
     latest point, Status, Note — the build's own view of where each one stops.
  4. The reader's Summary and Comparison cells for Solana that R39 names (holder value yield, net holder yield, payout
     ratio, buying pressure, burns on float, total dilution, net float pressure): the shown value and the full comment.
Paste the whole output back.
"""
from __future__ import annotations

import argparse
import sqlite3
import subprocess
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
PROJECT = "Solana"
SERIES = ("gross_burn_tokens", "actual_buyback_tokens", "actual_buyback_usd", "price_usd", "revenue_usd",
          "holders_revenue_usd", "circulating_supply", "solana_staked_tokens", "solana_noncirc_staked_tokens",
          "solana_staked_circulating_tokens", "gross_issuance_tokens")
DATA_KEYS = ("holder_value_revenue_usd", "holder_value_other_usd", "actual_buyback_usd", "actual_buyback_tokens",
             "gross_burn_tokens", "price_usd", "free_float_tokens", "solana_staked_circulating_tokens",
             "float_buying_tokens", "outflow_b_usd")
HEADS = ("holder value yield", "net holder yield", "payout ratio", "buying pressure", "burns on float",
         "total dilution", "net float pressure")
HEADER_ROW = 4


def _ro(db: str) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{Path(db).resolve().as_posix()}?mode=ro", uri=True)


def store(db: str) -> None:
    con = _ro(db)
    try:
        for m in SERIES:
            df = pd.read_sql_query("SELECT source, MIN(date) lo, MAX(date) hi, COUNT(*) n FROM metrics WHERE project=? "
                                   "AND metric=? GROUP BY source ORDER BY lo", con, params=(PROJECT, m))
            print(f"\n[store {m}]" + ("  NO ROWS" if df.empty else ""))
            for r in df.itertuples():
                print(f"  {str(r.lo)[:10]} .. {str(r.hi)[:10]}  {r.n:>5} rows  [{str(r.source)[:90]}]")
    finally:
        con.close()


def audit_rows(path: str) -> None:
    import openpyxl
    if not Path(path).exists():
        print(f"\n[audit Data] {path} not found")
        return
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True)["Data"]
    rows = ws.iter_rows(values_only=True)
    head = None
    for row in rows:
        if row and "Key (project|metric)" in row:
            head = list(row)
            break
    if head is None:
        print("\n[audit Data] header row not found")
        return
    ix = {h: i for i, h in enumerate(head) if h}
    want = {f"{PROJECT}|{m}" for m in DATA_KEYS}
    print("\n[audit Data rows]")
    for row in rows:
        k = row[ix["Key (project|metric)"]] if row else None
        if k in want:
            g = lambda h: row[ix[h]] if h in ix else ""  # noqa: E731
            print(f"  {k}: latest {g('Latest date')} | source {str(g('Source (of latest point)'))[:80]} | "
                  f"status {g('Status')} | note {str(g('Note'))[:160]}")


def reader_cells(path: str) -> None:
    import openpyxl
    if not Path(path).exists():
        print(f"\n[reader] {path} not found")
        return
    wb = openpyxl.load_workbook(path)          # comments need the full load
    wv = openpyxl.load_workbook(path, data_only=True)   # the value last calculated, where the file holds one
    for tab in ("Summary", "Comparison"):
        if tab not in wb.sheetnames:
            continue
        ws, vs = wb[tab], wv[tab]
        heads = {c: str(ws.cell(HEADER_ROW, c).value or "") for c in range(1, ws.max_column + 1)}
        for r in range(HEADER_ROW + 1, ws.max_row + 1):
            if str(ws.cell(r, 1).value or "").strip() != PROJECT:
                continue
            for c, h in heads.items():
                if any(x in h.lower() for x in HEADS):
                    cell = ws.cell(r, c)
                    com = cell.comment.text if cell.comment else ""
                    v = vs.cell(r, c).value
                    print(f"\n[{tab} | {h[:60]}] value {v!r}"
                          + (f" | formula {str(cell.value)[:200]}" if v is None or v != cell.value else "")
                          + f"\n  comment: {com[:900]}")


def main() -> int:
    import sys                                   # noqa: PLC0415
    if hasattr(sys.stdout, "reconfigure"):      # R40: utf-8 on Windows PowerShell 5.1 (cp1252 crashed on '\u2212')
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=str(ROOT / "metrics.db"))
    ap.add_argument("--reader", default=str(ROOT / "token_metrics.xlsx"))
    ap.add_argument("--audit", default=str(ROOT / "token_metrics_audit.xlsx"))
    a = ap.parse_args()
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT,
                          check=False).stdout
    print(f"HEAD {head.strip()}  store {Path(a.db).name} (read-only)")
    store(a.db)
    audit_rows(a.audit)
    reader_cells(a.reader)
    return 0


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    raise SystemExit(main())
