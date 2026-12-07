# R42g laptop block — Coinbase future-dated rows, Plume re-dump

Run this in PowerShell 5.1 from the repo root, in order. If a line prints something other than what is listed below, stop and paste it back.

**Why.** Coinbase answers a candles request whose end is in the future with placeholder candles for the days that have not started: volume 0, and open = high = low = close = the last close. Read here on 2026-12-07 at 11:53 UTC, PLUME-USD returned 2026-12-08 and 2026-12-09, each 0.00841 with volume 0. The reader stored the 12-08 placeholder as that day's "open". Because the reader never overwrites a stored day, the real 12-08 open would never have been stored.

The reader is fixed: it keeps only candles whose day has started. These steps remove any placeholder rows already in the store, then re-dump Plume.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze

# S0. READ-ONLY: no scheduled run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD:"; Get-Content logs\store.lock } else { "store free (no logs\store.lock)" }

# C1. READ-ONLY: Coinbase rows dated after the day they were read (placeholders), every project
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
rows = c.execute("""SELECT project, substr(date,1,10), value, fetched_at FROM metrics WHERE metric='price_usd_coinbase'
    AND substr(date,1,10) > substr(fetched_at,1,10) ORDER BY project, date""").fetchall()
print("future-dated Coinbase rows:", len(rows))
for r in rows: print(r)
'@ | python -

# C2. THE DELETE (a store write): only Coinbase rows dated after their own read day
@'
import sqlite3
c = sqlite3.connect("metrics.db")
n = c.execute("""DELETE FROM metrics WHERE metric='price_usd_coinbase' AND substr(date,1,10) > substr(fetched_at,1,10)""").rowcount
c.commit(); print("deleted", n)
'@ | python -

# C3. READ-ONLY: none left
python -c "import sqlite3; c=sqlite3.connect('file:metrics.db?mode=ro', uri=True); print(c.execute(\"SELECT COUNT(*) FROM metrics WHERE metric='price_usd_coinbase' AND substr(date,1,10) > substr(fetched_at,1,10)\").fetchone())"

# P1. THE PLUME RE-DUMP (Plume is not frozen), its check, commit and push
python dump_fixture.py --project Plume
python exempt_dump.py --project Plume
python -c "import json; d=json.load(open('fixtures/real_plume.json', encoding='utf-8')); r=[x for x in d['metrics'] if x['metric']=='price_usd_coinbase']; print(d['meta']['asof'], len(r), max(x['date'][:10] for x in r), sum(1 for x in r if x['date'][:10] > x['fetched_at'][:10]))"
git add fixtures/real_plume.json
git commit -m "R42g: Plume re-dumped without Coinbase's future placeholder candle (as-of exempt, vintage run id)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01QjjkAGRRivLFCp5XzjAxYs"
git push origin claude/post-freeze
```

## What each step should print

- **S0.** `store free (no logs\store.lock)`. If it shows `LOCK HELD`, wait for that run to finish.
- **C1.** `future-dated Coinbase rows: 1`, then `('Plume', '2026-12-08', 0.00841, '2026-12-07T10:43:50Z')`. A later run on 12-07 may have added a 12-08 or 12-09 row too: any row whose date is after its read day is a placeholder. Rows of other projects would show the same thing for their products.
- **C2.** `deleted N`, the same N as C1.
- **C3.** `(0,)`.
- **P1.** The dump and exempt lines as before. The check prints `2026-12-0x <rows> <last date> 0`: the last Coinbase date is the dump day or earlier, and 0 rows are dated after their read day. If `exempt_dump.py` prints REFUSED, don't commit; paste it back.

Kill any process by its PID only.
