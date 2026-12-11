#!/usr/bin/env python3
"""pyth_council_scan.py - finish the Pyth Council Ops vault scan in one sitting and store its days (Jake 2026-12-11,
item 1a: "cover the full 90 days ... so the cell unblocks now rather than in February").

    python pyth_council_scan.py --minutes 60 --wait 60

The daily tier (fetch/pyth_chain.py) reads the vault's transactions back to scan_from (2025-12-01) a few minutes a day
on the public Solana RPC, so it reaches the 90-day window only in February. This runs the SAME scan, on the SAME saved
progress (.cache/pyth_chain/council_scan.json), for up to --minutes, on your keyed Solana endpoint (SOLANA_RPC_URL or
the Alchemy key in .env, as fetch/chain.rpc_endpoints picks it; the public RPC when neither is set). It stores the
covered days of actual_buyback_tokens and pyth_buyback_returned_tokens exactly as the daily tier does. Re-running it
continues where it stopped. It takes the store lock (--wait N) and stops with STORE LOCKED (exit 76). It prints counts
and host names only.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--minutes", type=float, default=60.0)
    ap.add_argument("--wait", type=float, default=0.0, metavar="N")
    a = ap.parse_args(argv)
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except Exception:  # noqa: BLE001
        pass
    from fetch.base import host_of, install_redaction, today
    install_redaction()
    import pandas as pd
    import storelock
    import store as sm
    from fetch import pyth_chain as pc
    from fetch.chain import rpc_endpoints
    r = pc.PythChain(budget_s=a.minutes * 60)
    keyed = next(iter(rpc_endpoints("solana") or []), None)
    if keyed:
        r.spec = dict(r.spec, rpc=keyed)
    print(f"endpoint: {host_of(r.spec['rpc'])}")
    db = sm.DB_PATH
    try:
        with storelock.hold("pyth_council_scan", wait_min=a.wait, path=storelock.lock_path(db)):
            t0 = time.time()
            try:
                d = r.scan(time.time() + a.minutes * 60)
            except Exception as e:  # noqa: BLE001 — progress is saved whatever stops the scan
                print(f"scan stopped: {type(e).__name__}: {str(e)[:200]} (progress saved; run again to continue)")
                d = pc._State(r.state_dir / "council_scan.json").d
            days = r.covered_days(d, r.spec["scan_from"], str(today().date()))
            print(f"transactions read: {len(d.get('seen') or [])}; complete back to {r.spec['scan_from']}: "
                  f"{bool(d.get('complete'))}; {round(time.time() - t0)} s")
            if not days:
                print("covered days: 0 - nothing stored yet; run again to continue")
                return 1
            rows = []
            for metric, kind in (("actual_buyback_tokens", "bought"), ("pyth_buyback_returned_tokens", "returned")):
                src = f"pyth_chain:council_vault[{r.spec['council_pyth_account']} {kind}; {len(d['seen'])} tx read]"
                rows += [(x, pc.PROJECT, metric, float((d["days"].get(x) or {}).get(kind, 0.0)), src, pc.TIER)
                         for x in days]
            df = pd.DataFrame(rows, columns=["date", "project", "metric", "value", "source", "tier"])
            st = sm.Store(db)
            try:
                n = st.upsert(df)
            finally:
                st.close()
            print(f"covered days: {len(days)} ({days[0]}..{days[-1]}); rows stored: {n}")
            return 0 if d.get("complete") else 1
    except storelock.StoreHeld as e:
        print(str(e).splitlines()[0] if str(e) else "STORE LOCKED")
        return storelock.EXIT_HELD


if __name__ == "__main__":
    sys.exit(main())
