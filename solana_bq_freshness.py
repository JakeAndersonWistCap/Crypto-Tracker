"""R37 (Jake 2026-12-01): is bigquery-public-data.crypto_solana_mainnet_us current? The cheapest possible check.

    python solana_bq_freshness.py

1. Lists the dataset's tables and reads each one's metadata (last modified, rows, partitioning). Metadata reads are
   free and bill nothing.
2. Dry-runs  SELECT MAX(<time col>), COUNT(*) FROM <blocks table> WHERE <time col> >= now - 4 days  and prints the
   bytes. It runs the query only if the dry run is under 50 MB, with maximum_bytes_billed = 50 MB, so it fails rather
   than bill more.
Jobs run in the declared project (the NEAR adapter's, config near_bigquery.project) on Jake's ADC login. Stores
nothing.
"""
from __future__ import annotations

import datetime as dt
import sys

DATASET = "bigquery-public-data.crypto_solana_mainnet_us"
CAP = 50_000_000


def _project() -> str:
    import config
    for v in vars(config).values():
        if isinstance(v, dict):
            nb = v.get("near_bigquery")
            if isinstance(nb, dict) and nb.get("project"):
                return nb["project"]
    raise SystemExit("config: near_bigquery.project not found")


def main() -> int:
    from google.cloud import bigquery
    client = bigquery.Client(project=_project())
    tables = list(client.list_tables(DATASET))
    print(f"{DATASET}: {len(tables)} table(s) (metadata, free)")
    blocks = None
    for t in tables:
        full = client.get_table(t.reference)
        tp = full.time_partitioning
        print(f"  {t.table_id}: modified {full.modified:%Y-%m-%d %H:%M} UTC, {full.num_rows:,} rows, "
              f"partition {tp.field if tp else None} ({tp.type_ if tp else '-'})")
        if blocks is None and t.table_id.lower() == "blocks":
            blocks = full
    if blocks is None:
        print("no 'Blocks' table: stop here, nothing queried")
        return 1
    col = blocks.time_partitioning.field if blocks.time_partitioning and blocks.time_partitioning.field else "block_timestamp"
    since = (dt.datetime.now(tz=dt.timezone.utc) - dt.timedelta(days=4)).strftime("%Y-%m-%d")
    sql = (f"SELECT MAX({col}) AS last_ts, COUNT(*) AS n FROM `{blocks.full_table_id.replace(':', '.')}` "
           f"WHERE {col} >= TIMESTAMP('{since}')")
    dry = client.query(sql, job_config=bigquery.QueryJobConfig(dry_run=True, use_query_cache=False))
    print(f"dry run: {dry.total_bytes_processed:,} bytes ({dry.total_bytes_processed / 1e6:.1f} MB) for\n  {sql}")
    if dry.total_bytes_processed > CAP:
        print(f"over the {CAP / 1e6:.0f} MB cap: NOT run")
        return 1
    job = client.query(sql, job_config=bigquery.QueryJobConfig(maximum_bytes_billed=CAP))
    row = next(iter(job.result()))
    print(f"billed {job.total_bytes_billed or 0:,} bytes; last {col}: {row.last_ts}; rows since {since}: {row.n:,}")
    print("CURRENT" if row.n else "STALE (no block in the last 4 days): rule BigQuery Solana out")
    return 0


if __name__ == "__main__":
    sys.exit(main())
