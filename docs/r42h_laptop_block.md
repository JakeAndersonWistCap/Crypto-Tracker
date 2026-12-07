# R42h laptop block — GEODNET emissions_tokens fill

Run this in PowerShell 5.1 from the repo root, in order. If a line prints something other than what is listed below, stop and paste it back. If any write step prints `STORE LOCKED`, stop: nothing was written, and you can run the block again once that run has finished.

**Why.** emissions_tokens is a copy of the measured pool_release_tokens, but the copy only covered the days read in the same run. The fix copies every stored measured day. It also stops the derived fallback from storing today's part day, like the 2026-12-07 row read at 09:17. These steps re-read the measured release, let one GEODNET run write the missing copies, and remove the one stored part day.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze

# S0. READ-ONLY: no scheduled run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD:"; Get-Content logs\store.lock } else { "store free (no logs\store.lock)" }

# R1. READ-ONLY: the last 100 days of both series, by source
$check = @'
import sqlite3, datetime
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
lo = (datetime.date(2026, 12, 7) - datetime.timedelta(days=99)).isoformat()
def rows(m):
    return {d: (s, f) for d, s, f in c.execute("SELECT substr(date,1,10), source, fetched_at FROM metrics WHERE project='GEODNET' AND metric=? AND substr(date,1,10) >= ?", (m, lo))}
pr, em = rows("pool_release_tokens"), rows("emissions_tokens")
meas = sorted(d for d, (s, _) in pr.items() if s.startswith("balance_flow:mining_wallets_release"))
der = sorted((d, f) for d, (s, f) in pr.items() if s.startswith("derived:d_circulating-d_total"))
print("pool_release_tokens:", len(pr), "days, last", max(pr) if pr else None, "| measured", len(meas), "| derived", len(der))
print("emissions_tokens:", len(em), "days, last", max(em) if em else None)
print("measured days with no emissions copy:", [d for d in meas if d not in em])
print("derived part-day rows (date, read at):", der)
'@
$check | python -

# W1. A STORE WRITE: the measured mining-wallet release, read with no budget (stores the closed days it holds)
python token_metrics.py --seed geodnet --wait 60 2>&1 | Tee-Object logs\r42h_geod_seed.txt | Select-Object -Last 6

# W2. A STORE WRITE: remove the part day the fallback stored today (the derived row dated on its own read day, 12-07 or later)
@'
import sqlite3
c = sqlite3.connect("metrics.db")
n = c.execute("""DELETE FROM metrics WHERE project='GEODNET' AND metric='pool_release_tokens'
    AND source LIKE 'derived:d_circulating-d_total%' AND substr(date,1,10) >= '2026-12-07'
    AND substr(date,1,10) = substr(fetched_at,1,10)""").rowcount
c.commit(); print("deleted", n)
'@ | python -

# W3. A STORE WRITE: one GEODNET run; the restatement copies every stored measured day
python token_metrics.py --project GEODNET --wait 60 2>&1 | Tee-Object logs\r42h_geod_run.txt | Select-Object -Last 15

# R2. READ-ONLY: the same check after, and this run's two lines from the Run Log
$check | python -
python -c "import sqlite3; c=sqlite3.connect('file:metrics.db?mode=ro', uri=True); [print(r) for r in c.execute(\"SELECT substr(message,1,220) FROM run_log WHERE project='GEODNET' AND (message LIKE 'emissions_tokens%' OR message LIKE 'pool_release_tokens: the derived row%') ORDER BY ts DESC LIMIT 2\")]"
```

## What each step should print

- **S0.** `store free (no logs\store.lock)`. If it shows `LOCK HELD`, wait for that run to finish.
- **R1.** Four lines. They should match Jake's numbers: pool_release_tokens last `2026-12-07`, emissions_tokens last `2026-12-02`. "measured days with no emissions copy" lists the missing days that already hold a measured row. "derived part-day rows" lists the days that hold only the fallback, with the read time on the same day. `2026-12-07` should be among them, read at 09:17. Paste R1 back either way. It is what tells the two causes apart.
- **W1.** It ends with `--seed geodnet: AFTER (...s, N row(s) stored) — mining_wallets_release: ... daily balance(s), ...`. The last balance is today's. If it prints an archive or explorer failure, carry on: W3 still copies every measured day already stored.
- **W2.** `deleted 1`. That is the 12-07 part day. It prints `deleted 0` if a later run already replaced it.
- **W3.** The usual run summary. It should have no FAILED line for `derived / GEODNET`.
- **R2.** "measured days with no emissions copy" prints `[]`. emissions_tokens last equals the last measured day, `2026-12-06` on a 12-07 run. pool_release_tokens has no row dated `2026-12-07` yet: the measured read stores it after the day closes. Any "derived part-day rows" still listed are past days that the measured read does not hold. They are left as they are, and the emissions copy never reads them. Paste the list back if there are any. The Run Log lines read `emissions_tokens = pool_release_tokens (N row(s); M of them stored pool_release_tokens day(s) not yet restated (...))`, and, if balance_flow put nothing in the run, `pool_release_tokens: the derived row dated 2026-12-07 is TODAY and was NOT STORED ...`.

Kill any process by its PID only. Don't push anything from this block. It changes no code.
