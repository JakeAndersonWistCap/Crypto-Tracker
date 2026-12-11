#!/usr/bin/env python3
"""load_rows.py - add rows to metrics.db from a file read in the container (Jake 2026-12-11, A2: "Where a source is
public and keyless, read it in your container. Give me the rows as a file plus one load command").

    python load_rows.py fixtures/<file>.json --wait 60

The file is {"meta": {...}, "rows": [{date, project, metric, value, source, tier}, ...]}. A row is written only where
the store holds no row for its (date, project, metric): a stored value is never overwritten. Sources go through the
store's own writer (store.Store.upsert, host names only). It takes the store lock and stops with STORE LOCKED (exit 76)
when another writer holds it; --wait N waits up to N minutes. It prints counts only.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file")
    ap.add_argument("--db", default=str(ROOT / "metrics.db"))
    ap.add_argument("--wait", type=float, default=0.0, metavar="N")
    a = ap.parse_args(argv)
    from fetch.base import install_redaction
    install_redaction()
    import pandas as pd
    import storelock
    import store as sm
    doc = json.loads(Path(a.file).read_text(encoding="utf-8"))
    rows = doc.get("rows") or []
    need = ("date", "project", "metric", "value", "source", "tier")
    bad = [r for r in rows if any(k not in r for k in need)]
    if bad:
        print(f"refused: {len(bad)} row(s) lack one of {need}")
        return 2
    db = Path(a.db)
    try:
        with storelock.hold("load_rows " + Path(a.file).name, wait_min=a.wait, path=storelock.lock_path(db)):
            conn = sqlite3.connect(db)
            have = set()
            for p, m in {(r["project"], r["metric"]) for r in rows}:
                have |= {(d[:10], p, m) for (d,) in conn.execute(
                    "SELECT date FROM metrics WHERE project=? AND metric=?", (p, m))}
            conn.close()
            new = [r for r in rows if (str(r["date"])[:10], r["project"], r["metric"]) not in have]
            print(f"rows in file: {len(rows)}; already stored (left as they are): {len(rows) - len(new)}; "
                  f"to write: {len(new)}")
            if new:
                st = sm.Store(db)
                try:
                    written = st.upsert(pd.DataFrame(new)[list(need)])
                finally:
                    st.close()
                print(f"written: {written}")
            by = {}
            for r in new:
                by[(r["project"], r["metric"])] = by.get((r["project"], r["metric"]), 0) + 1
            for (p, m), n in sorted(by.items()):
                print(f"  {p} / {m}: {n}")
            return 0
    except storelock.StoreHeld as e:
        print(str(e).splitlines()[0] if str(e) else "STORE LOCKED")
        return storelock.EXIT_HELD


if __name__ == "__main__":
    sys.exit(main())
