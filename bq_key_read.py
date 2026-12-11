#!/usr/bin/env python3
"""bq_key_read.py - one real NEAR BigQuery read through the service-account key (Jake 2026-12-11, item 5), stored like
the daily run's, then the rows it stored printed.

    python bq_key_read.py --wait 60

It needs BQ_SERVICE_ACCOUNT_FILE in .env and refuses without it, so it can never fall back to the user login. It takes
the store lock (--wait N minutes) and stops with STORE LOCKED (exit 76) when another writer holds it. Every job runs
in the key's own project, inside the same guards, dry-run caps and monthly budget as the daily read. It prints the
QUOTA line, then one line per series written: its name, the days written and the last day.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--wait", type=float, default=0.0, metavar="N")
    a = ap.parse_args(argv)
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except Exception:  # noqa: BLE001
        pass
    from fetch.base import FetchOutput, install_redaction
    install_redaction()
    from fetch.near_bigquery import NearBigQuery, SA_FILE_ENV, service_account_file
    if not service_account_file():
        print(f"{SA_FILE_ENV} is not set in .env - refused (this read is for the service-account key only)")
        return 2
    import pandas as pd
    import config
    import storelock
    import store as sm
    db = sm.DB_PATH
    try:
        with storelock.hold("bq_key_read", wait_min=a.wait, path=storelock.lock_path(db)):
            out = FetchOutput()
            NearBigQuery().run([config.PROJECT_BY_NAME["Near"]], 90, out)
            for e in out.log:
                if e.status != "ok" or "QUOTA" in e.message:
                    print(f"{e.status}: {e.message[:300]}")
            frames = [f for f in out.frames if f is not None and not f.empty]
            if not frames:
                print("rows stored: 0")
                return 1
            df = pd.concat(frames)
            st = sm.Store(db)
            try:
                n = st.upsert(df)
            finally:
                st.close()
            print(f"rows stored: {n}")
            for m, g in df.groupby("metric"):
                print(f"  {m}: {len(g)} day(s), last {pd.to_datetime(g['date']).max().date()}")
            return 0
    except storelock.StoreHeld as e:
        print(str(e).splitlines()[0] if str(e) else "STORE LOCKED")
        return storelock.EXIT_HELD


if __name__ == "__main__":
    sys.exit(main())
