"""R37/R38 (Jake 2026-12-01): is bigquery-public-data.crypto_solana_mainnet_us current? The cheapest possible check,
then (only if current) a DRY RUN of one day of the P2P method's tables. Nothing runs past the freshness query.

    python solana_bq_freshness.py

1. Lists the dataset's tables and reads each one's metadata (last modified, rows, partitioning, columns). Metadata
   reads are free and bill nothing. A table's "modified" time is NOT proof of fresh rows; step 2 is.
2. Freshness: dry-runs  SELECT MAX(<time col>), COUNT(*) FROM <Blocks> WHERE <time col> >= now - 1 day  and runs it
   only when the dry run is under the 150 MB cap, with maximum_bytes_billed = 150 MB (R38: one day, not four, and a
   150 MB cap — the four-day dry run was 77.7 MB; if the table is partitioned by MONTH a day's filter still scans
   the month's partition, which the dry run shows). Prints CURRENT or STALE.
3. Only if CURRENT: DRY RUNS (never runs) one full UTC day (yesterday) of the P2P method's tables — Token Transfers
   (SPL) and Instructions (native SOL system transfers) — selecting only the columns the method needs that exist in
   the schema, and prints GB per day and the calibration budget: 90 days (2026-05-28..2026-08-25, against the Artemis
   CSV) plus the gap 2026-08-26..yesterday, against what is left of the month's free 1,000 GB.
Jobs run in the declared project (the NEAR adapter's, config near_bigquery.project) on Jake's ADC login. Stores
nothing.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys

DATASET = "bigquery-public-data.crypto_solana_mainnet_us"
CAP = 150_000_000          # R38: 0.15 GB, trivially inside the free 1,000 GB (the 4-day dry run was 77.7 MB)
MONTH_GB = 1000.0
# the P2P method's columns (docs/r24_solana_settlement.md): time, the two owners, mint, amount; for native SOL the
# system-program transfer's accounts and lamports. Only the ones that exist in the schema are selected.
WANT = {
    "token transfers": ["block_timestamp", "source", "destination", "source_owner", "destination_owner", "mint",
                        "value", "amount", "decimals", "tx_signature", "transfer_type"],
    "instructions": ["block_timestamp", "program", "program_id", "instruction_type", "parsed", "accounts",
                     "tx_signature"],
}


def _project() -> str:
    import config
    for v in vars(config).values():
        if isinstance(v, dict):
            nb = v.get("near_bigquery")
            if isinstance(nb, dict) and nb.get("project"):
                return nb["project"]
    raise SystemExit("config: near_bigquery.project not found")


def _tcol(t) -> str:
    tp = t.time_partitioning
    return tp.field if tp and tp.field else "block_timestamp"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):      # R40: utf-8 on Windows PowerShell 5.1 (cp1252 crashed on '\u2212')
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--used-gb", type=float, default=None,
                    help="BigQuery GB already used this month (e.g. 119.4) for the budget line")
    a = ap.parse_args()
    from google.cloud import bigquery
    client = bigquery.Client(project=_project())
    tables = {}
    for t in client.list_tables(DATASET):
        full = client.get_table(t.reference)
        tables[t.table_id.lower()] = full
        tp = full.time_partitioning
        print(f"  {t.table_id}: modified {full.modified:%Y-%m-%d %H:%M} UTC, {full.num_rows:,} rows, "
              f"partition {tp.field if tp else None} ({tp.type_ if tp else '-'})")
    blocks = tables.get("blocks")
    if blocks is None:
        print("no 'Blocks' table: stop here, nothing queried")
        return 1
    col = _tcol(blocks)
    now = dt.datetime.now(tz=dt.timezone.utc)
    since = (now - dt.timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    sql = (f"SELECT MAX({col}) AS last_ts, COUNT(*) AS n FROM `{blocks.full_table_id.replace(':', '.')}` "
           f"WHERE {col} >= TIMESTAMP('{since}')")
    dry = client.query(sql, job_config=bigquery.QueryJobConfig(dry_run=True, use_query_cache=False))
    print(f"freshness dry run: {dry.total_bytes_processed / 1e6:.1f} MB for\n  {sql}")
    if dry.total_bytes_processed > CAP:
        print(f"over the {CAP / 1e6:.0f} MB cap: NOT run")
        return 1
    job = client.query(sql, job_config=bigquery.QueryJobConfig(maximum_bytes_billed=CAP))
    row = next(iter(job.result()))
    print(f"billed {job.total_bytes_billed or 0:,} bytes; last {col}: {row.last_ts}; blocks in the last 24 h: {row.n:,}")
    if not row.n:
        print("STALE (no block in the last 24 hours): rule BigQuery Solana out")
        return 0
    print("CURRENT")
    # 3. one day of the P2P method's tables, DRY RUN ONLY
    day = (now - dt.timedelta(days=1)).date()
    per_day = 0.0
    for name, want in WANT.items():
        t = tables.get(name) or tables.get(name.replace(" ", "_"))
        if t is None:
            print(f"  {name}: table not found — the method cannot be costed")
            return 1
        have = {f.name for f in t.schema}
        cols = [c for c in want if c in have]
        tc = _tcol(t)
        q = (f"SELECT {', '.join(cols)} FROM `{t.full_table_id.replace(':', '.')}` "
             f"WHERE {tc} >= TIMESTAMP('{day}') AND {tc} < TIMESTAMP('{day + dt.timedelta(days=1)}')")
        d = client.query(q, job_config=bigquery.QueryJobConfig(dry_run=True, use_query_cache=False))
        gb = d.total_bytes_processed / 1e9
        per_day += gb
        tp = t.time_partitioning
        print(f"  DRY RUN {t.table_id}, {day}: {gb:,.2f} GB (columns: {', '.join(cols)}; schema has "
              f"{len(have)} columns; partitioned by {tp.type_ if tp else 'nothing'} — a DAY filter on a MONTH "
              f"partition bills the whole month)")
    gap_days = (day - dt.date(2026, 8, 25)).days
    need = per_day * (90 + gap_days)
    left = MONTH_GB - (a.used_gb or 0.0)
    print(f"P2P method, one day: {per_day:,.2f} GB. Calibration 90 days + gap {gap_days} days = {90 + gap_days} days "
          f"= {need:,.0f} GB; left this month {left:,.0f} GB of {MONTH_GB:,.0f}"
          + ("" if a.used_gb is not None else " (pass --used-gb for the month's use so far)")
          + f" -> {'FITS' if need <= left else 'DOES NOT FIT'} this month (before NEAR's daily read and top-up "
            f"reserve, which come first)")
    return 0


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    sys.exit(main())
