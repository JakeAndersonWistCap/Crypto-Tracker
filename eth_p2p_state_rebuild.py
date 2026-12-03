"""FREEZE round (Jake 2026-12-03): rebuild the Ethereum P2P tier's HELD DAYS from the rows the store already holds.

The shared BigQuery state (<logcache>/near-bq.json, key eth_p2p) lost days that the 2026-12-02 run read and stored
(2026-11-23..2026-12-01): before R41 the NEAR and Ethereum tiers each saved their whole copy of the shared file and the
last writer won. The rows are in metrics.db; only the state forgot them, so the next weekly turn would bill them again.

    python eth_p2p_state_rebuild.py            # read-only: what the state holds, what the store holds, what would be added
    python eth_p2p_state_rebuild.py --write    # adds those days to eth_p2p.store_held and saves the state (merge-on-save)

No BigQuery client is created and nothing is queried. A day is added only when the store holds an Ethereum
p2p_transfer_volume_usd row from this tier's own BigQuery read (source eth_settlement:bigquery:p2p...). Such a day
counts as read (EthP2PBigQuery.held_days) and is never re-valued, so its stored row stands as read.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE_PREFIX = "eth_settlement:bigquery:p2p"


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):          # Windows PowerShell 5.1 prints cp1252 otherwise
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default=str(ROOT / "metrics.db"))
    ap.add_argument("--write", action="store_true", help="add the store-held days to the state and save it")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(ROOT))
    from fetch.eth_settlement import EthP2PBigQuery

    con = sqlite3.connect(f"file:{Path(a.db).resolve().as_posix()}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT substr(date,1,10), source FROM metrics WHERE project='Ethereum' AND "
                           "metric='p2p_transfer_volume_usd' AND source LIKE ? ORDER BY date",
                           (SOURCE_PREFIX + "%",)).fetchall()
    finally:
        con.close()
    store_days = sorted({d for d, _s in rows})
    tier = EthP2PBigQuery()
    st = tier._load()
    e = st.setdefault("eth_p2p", {"days": {}, "prices": {}})
    held = tier.held_days(e)
    add = [d for d in store_days if d not in held]
    print(f"store: {len(store_days)} day(s) of Ethereum p2p_transfer_volume_usd from {SOURCE_PREFIX}"
          + (f", {store_days[0]}..{store_days[-1]}" if store_days else ""))
    print(f"state: {len(held)} held day(s)" + (f", last {max(held)}" if held else "")
          + f"; store_held already {len(e.get('store_held') or [])}")
    print(f"to add (stored but not held): {len(add)}" + (f" — {', '.join(add[:40])}" if add else ""))
    if not a.write:
        print("read-only: nothing changed (add --write to save)")
        return 0
    if not add:
        print("nothing to add; state unchanged")
        return 0
    e["store_held"] = sorted(set(e.get("store_held") or ()) | set(add))
    tier._save(st)
    after = tier.held_days(tier._load().get("eth_p2p") or {})
    print(f"saved: {len(add)} day(s) added to eth_p2p.store_held; held now {len(after)}, last {max(after)}")
    return 0


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    raise SystemExit(main())
