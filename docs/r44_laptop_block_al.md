# R44 laptop block (lane AL): test the Allium reader for Solana P2P

Run this in PowerShell 5.1 from the repo root, as one paste, once `ALLIUM_API_KEY` is in `.env`. Nothing in it writes
to the store. The dry runs print Allium's daily USD values beside Artemis's stored values. If a line prints something
other than what is listed below, stop and paste the whole output back.

**Why.** Solana's A1 key is blocked because its P2P leg stops on 2026-08-25. The Allium reader is built and gated
(docs/r44_lane_al.md). No frozen Solana cell moves until you have seen this test and approved.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze

& {
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

# K1. READ-ONLY: the key is in .env (says set or NOT set; never prints the key)
$k = python -W ignore -m fetch.allium --check-key 2>&1
$k
if ($k -match "NOT set") { "STOP: add ALLIUM_API_KEY to .env, then run the block again"; return }

# R1. READ-ONLY on the store: Artemis's stored Solana P2P days, and no Allium row yet
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
q = "SELECT source, MIN(substr(date,1,10)), MAX(substr(date,1,10)), COUNT(*) FROM metrics WHERE project='Solana' AND metric='p2p_transfer_volume_usd' GROUP BY source"
for r in c.execute(q):
    print(r)
'@ | python -

# D1. DRY RUN (Allium queried, the store untouched): the last week Artemis holds, side by side
python -W ignore -m fetch.allium --dry-run --from 2026-08-19 --to 2026-08-25

# D2. DRY RUN (Allium queried, the store untouched): a recent week, two to eight days back (Artemis holds none)
$d0 = (Get-Date).ToUniversalTime().Date.AddDays(-8).ToString("yyyy-MM-dd")
$d1 = (Get-Date).ToUniversalTime().Date.AddDays(-2).ToString("yyyy-MM-dd")
python -W ignore -m fetch.allium --dry-run --from $d0 --to $d1

# R2. READ-ONLY: the store is unchanged (the same lines as R1)
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
q = "SELECT source, MIN(substr(date,1,10)), MAX(substr(date,1,10)), COUNT(*) FROM metrics WHERE project='Solana' AND metric='p2p_transfer_volume_usd' GROUP BY source"
for r in c.execute(q):
    print(r)
'@ | python -
}
```

## What each step should print

- **S0.** `store free (no logs\store.lock)`. If it shows `LOCK HELD`, the block stops. The block writes nothing to the
  store, but wait for that run to finish anyway.
- **K1.** `ALLIUM_API_KEY is set`. If it says `NOT set`, the block stops.
- **R1.** One line for the Artemis CSV source, from `2020-10-07` to `2026-08-25`, about 2,149 rows. There is no line
  whose source starts with `allium:`.
- **D1.** First `ALLIUM_API_KEY is set`. Then `Allium solana.assets.transfers 2026-08-19..2026-08-25: 7 row(s)
  returned, 7 day(s) with a value, 0 unknown`. Then one line per day: Allium's USD total, its SOL and SPL legs,
  Artemis's stored value and the ratio Allium ÷ Artemis. Then `written to the store: nothing (dry run)`.
  - The ratios are the point of the test. Ethereum's rule passes a week within ±10%, so ratios near 0.9 to 1.1 mean
    the two indexers agree. Paste them back whatever they are.
  - The first run also saves the SQL as a query in your Allium account, titled
    `token-metrics: Solana P2P transfer volume per UTC day`. Its id is kept in `.cache/allium/state.json`.
- **D2.** The same layout for seven recent days. The Artemis column shows `-` on every day, because Artemis stopped.
  The row count should be 7. A day marked `UNKNOWN: incomplete` is still landing at Allium. It is not stored and not 0.
- **R2.** Exactly the same lines as R1.

If D1 or D2 prints `FAILED:` with an HTTP 401 or 403, the key or its access is not active yet. If it names a run that
ended `failed`, paste the line back. Each dry run is one query run on a 7-day piece. Its Explorer Units show in the
Allium app under Settings > Usage.

Kill any process by its PID only. Don't push anything from this block. It changes no code and writes nothing to the
store.
