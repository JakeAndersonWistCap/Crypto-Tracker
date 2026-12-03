# Freeze laptop block

Run this in PowerShell 5.1 from the repo root. It does one thing: rebuild the Ethereum P2P held days from the rows already in your store (item 5). There is no BigQuery client and no query. The read-only line runs first, then the write.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze
python eth_p2p_state_rebuild.py
python eth_p2p_state_rebuild.py --write
python eth_p2p_state_rebuild.py
python near_p2p_history.py ledger
```

## What each line should print

1. **`eth_p2p_state_rebuild.py`** (read-only), three lines:
   - `store: N day(s) of Ethereum p2p_transfer_volume_usd from eth_settlement:bigquery:p2p, 2026-05-28..2026-12-01`. In R38 your store held 186 of 186 days for 2026-05-28..11-29; the 12-02 run added up to 12-01.
   - `state: M held day(s), last 2026-11-25`, the gap you saw;
   - `to add (stored but not held): K — 2026-11-24, 2026-11-26, 2026-11-27, ..., 2026-12-01`.
   - A day is added only when the store holds a row from this tier's own BigQuery read. A day the store holds only from Artemis's CSV is never added.
2. **`--write`**: the same three lines, then `saved: K day(s) added to eth_p2p.store_held; held now N, last 2026-12-01`.
3. **The read-only line again**: `to add (stored but not held): 0`.
4. **`near_p2p_history.py ledger`**: the Ethereum held days now end on 2026-12-01 with no hole on 11-24. The month's billed total is unchanged, because the rebuild books no bytes.

**Why this happened.** Before R41, the NEAR and Ethereum tiers each saved their whole copy of the shared state file, and the last writer won. The 12-02 run stored the rows, but NEAR's save then wrote back a copy without Ethereum's new days. R41's merge-on-save prevents this from now on. The rebuild only restores what that bug lost.

**What the added days do.** They count as read, so the next weekly turn won't bill them again. They are never re-valued, because the state holds no token answer for them, so each stored row stands exactly as it was read.
