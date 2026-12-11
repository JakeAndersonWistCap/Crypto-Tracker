#!/usr/bin/env python3
"""redact_store.py - a one-time rewrite of the text already in metrics.db so it carries host names only, never keys or
URLs (Jake 2026-12-11). It applies the same helpers every writer now uses (fetch.base.safe_source for source
strings, fetch.base.safe_text for messages) to every stored text column that a fetcher, a run or a check writes:

    metrics.source            run_log.message          gap_report.reason, gap_report.suggestion
    review_queue.source, .basis, .reason              staging.source, staging.note          fetch_status.last_error

    python redact_store.py --wait 60            DRY RUN: counts per column of the rows that would change; writes nothing
    python redact_store.py --write --wait 60    exports every row it will change to logs/redact_store_<stamp>_export.csv
                                                (the old text, so the rewrite can be reversed), then rewrites them

It prints counts only, never a value. It takes the store lock (logs/store.lock) and stops with STORE LOCKED (exit 76)
when another writer holds it; --wait N waits up to N minutes first. Load .env first so the values of secret variables
are masked wherever they appear, not only inside URLs.

THE EXPORT FILE HOLDS THE OLD TEXT, KEYS INCLUDED. Keep it only until the next build has been checked with
key_check.py, then delete it.
"""
from __future__ import annotations

import argparse
import csv
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COLUMNS = (("metrics", "source"), ("run_log", "message"), ("gap_report", "reason"), ("gap_report", "suggestion"),
           ("review_queue", "source"), ("review_queue", "basis"), ("review_queue", "reason"),
           ("staging", "source"), ("staging", "note"), ("fetch_status", "last_error"))


def plan(conn) -> list[tuple]:
    """[(table, column, rowid, old, new)] for every stored text that the helper would change."""
    from fetch.base import safe_source, safe_text
    out = []
    for table, col in COLUMNS:
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        if col not in cols:
            continue
        memo: dict = {}
        for rowid, old in conn.execute(f"SELECT rowid, {col} FROM {table} WHERE {col} IS NOT NULL AND {col} != ''"):
            old = str(old)
            new = memo.get(old)
            if new is None:
                new = memo[old] = (safe_source if col == "source" else safe_text)(old)
            if new != old:
                out.append((table, col, rowid, old, new))
    return out


def counts(rows: list[tuple]) -> dict:
    c: dict = {}
    for table, col, *_ in rows:
        c[f"{table}.{col}"] = c.get(f"{table}.{col}", 0) + 1
    return c


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default=str(ROOT / "metrics.db"))
    ap.add_argument("--write", action="store_true", help="export the rows first, then rewrite them")
    ap.add_argument("--wait", type=float, default=0.0, metavar="N", help="wait up to N minutes for the store lock")
    a = ap.parse_args(argv)
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except Exception:  # noqa: BLE001
        pass
    from fetch.base import install_redaction
    install_redaction()
    import storelock
    db = Path(a.db)
    if not db.exists():
        print(f"no store at {db.name}")
        return 2
    what = "redact_store " + ("--write" if a.write else "dry run")
    try:
        with storelock.hold(what, wait_min=a.wait, path=storelock.lock_path(db)):
            conn = sqlite3.connect(db)
            rows = plan(conn)
            c = counts(rows)
            print(f"rows that would change: {len(rows)}")
            for k in sorted(c):
                print(f"  {k}: {c[k]}")
            if not a.write or not rows:
                print("DRY RUN - nothing written" if not a.write else "nothing to change")
                return 0
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            logs = ROOT / "logs"
            logs.mkdir(exist_ok=True)
            export = logs / f"redact_store_{stamp}_export.csv"
            with export.open("w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["table", "column", "rowid", "old_text"])
                for table, col, rowid, old, _new in rows:
                    w.writerow([table, col, rowid, old])
            print(f"exported {len(rows)} rows to logs/{export.name} (holds the old text: delete it once key_check.py "
                  f"passes)")
            with conn:
                for table, col, rowid, _old, new in rows:
                    conn.execute(f"UPDATE {table} SET {col}=? WHERE rowid=?", (new, rowid))
            left = plan(conn)
            print(f"rewritten: {len(rows)}; rows that would still change: {len(left)}")
            return 0 if not left else 1
    except storelock.StoreHeld as e:
        print(str(e).splitlines()[0] if str(e) else "STORE LOCKED")
        return storelock.EXIT_HELD


if __name__ == "__main__":
    sys.exit(main())
