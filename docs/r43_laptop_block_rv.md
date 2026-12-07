# R43 laptop block (lane RV): fill the missing DefiLlama revenue days

Run this in PowerShell 5.1 from the repo root, as one paste. If a line prints something other than what is listed below, stop and paste it back. If a write prints `STORE LOCKED`, the block stops by itself. Nothing was written then. Run the block again once that run has finished.

**Why.** This morning's daily run stopped DefiLlama's fees tier before its budget ran out. Eight projects were left for the next run: Ether.fi, Aethir, Plume, Fluid, Aave, Pyth, Solana, OriginTrail. Plume's own run at 10:43 then cleared the tier's cursor, so tomorrow's run would have started at the head again. The code fix reads the most-behind project first. These steps read the seven projects now, with no budget cut. Every day DefiLlama serves to 12-06 is stored, and Pyth's 12-03 part day is replaced by DefiLlama's full day.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze

& {
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

# R1. READ-ONLY: newest stored day per series, Pyth's 90 days to 12-03, Aave's 12-04..12-06
$check = @'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
q = "SELECT MAX(substr(date,1,10)) FROM metrics WHERE project=? AND metric=? AND source LIKE 'defillama%'"
for p in ("Aave", "Aethir", "Ether.fi", "Pyth", "Solana", "Fluid", "Near"):
    for m in ("revenue_usd", "fees_usd"):
        print(p, m, c.execute(q, (p, m)).fetchone()[0])
print("Near intents_revenue_usd", c.execute(q, ("Near", "intents_revenue_usd")).fetchone()[0])
s = "SELECT COUNT(*), ROUND(SUM(value)) FROM metrics WHERE project=? AND metric='revenue_usd' AND substr(date,1,10) BETWEEN ? AND ?"
print("Pyth revenue 2026-09-05..2026-12-03 (days, sum):", c.execute(s, ("Pyth", "2026-09-05", "2026-12-03")).fetchone())
print("Pyth revenue 2026-12-03:", c.execute("SELECT value, fetched_at FROM metrics WHERE project='Pyth' AND metric='revenue_usd' AND substr(date,1,10)='2026-12-03'").fetchone())
print("Aave revenue 2026-12-04..2026-12-06 (days, sum):", c.execute(s, ("Aave", "2026-12-04", "2026-12-06")).fetchone())
'@
$check | python -

# R2. READ-ONLY: what today's runs logged for the DefiLlama fees tier (the cause)
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for r in c.execute("""SELECT ts, project, rows, substr(message,1,200) FROM run_log WHERE source='defillama'
        AND ts >= '2026-12-07' AND (message LIKE 'defillama: STOPPED%' OR (project='Near' AND message LIKE 'intents_%')
        OR message LIKE '%revenue_usd: DefiLlama read complete%') ORDER BY ts"""):
    print(r)
'@ | python -

# R3. READ-ONLY: the tier's cursor and today's marks for the seven projects
@'
from fetch.logcache import DailyChecks
d = DailyChecks()
print("cursor:", repr(d.get("defillama:cursor")))
for p in ("Aave", "Aethir", "Ether.fi", "Pyth", "Solana", "Fluid", "Near"):
    print(p, d.get("defillama:project:" + p))
'@ | python -

# W1. A WRITE to .cache/logscan/daily-checks.json only (not the store): drop the seven projects' DefiLlama fees marks,
#     so W2 reads them all even where a run marked one earlier today (Near)
if (Test-Path logs\store.lock) { "STOP: logs\store.lock appeared - nothing written"; return }
@'
from fetch.logcache import DailyChecks
d = DailyChecks()
for p in ("Aave", "Aethir", "Ether.fi", "Pyth", "Solana", "Fluid", "Near"):
    print(p, d.forget("defillama:project:" + p))
'@ | python -

# W2. A STORE WRITE: one run of the seven projects; the DefiLlama fees tier gets 900 s this run only
$env:TOKEN_METRICS_BUDGET_DEFILLAMA = "900"
$w2 = python token_metrics.py --project Aave --project Aethir --project Ether.fi --project Pyth --project Solana --project Fluid --project Near --wait 60 2>&1 | Tee-Object logs\r43_rv_fill.txt
Remove-Item Env:\TOKEN_METRICS_BUDGET_DEFILLAMA
$w2 | Select-Object -Last 15
if ($w2 -match "STORE LOCKED") { "STOP: STORE LOCKED - nothing written; run the block again later"; return }

# R4. READ-ONLY: the same check after, and this run's DefiLlama lines
$check | python -
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
last = c.execute("SELECT run_id FROM run_log WHERE source='defillama' ORDER BY ts DESC LIMIT 1").fetchone()[0]
for r in c.execute("""SELECT source, project, substr(message,1,220) FROM run_log WHERE run_id=? AND (source='restated:defillama'
        OR message LIKE 'defillama: STOPPED%' OR message LIKE '%NOT marked read today%' OR status='failed') ORDER BY source, project""", (last,)):
    print(r)
'@ | python -
}
```

## What each step should print

- **S0.** `store free (no logs\store.lock)`. If it shows `LOCK HELD`, the block stops. Wait for that run to finish.
- **R1 (before).** Aave, Aethir, Ether.fi, Pyth and Solana revenue_usd and fees_usd end `2026-12-03`. Fluid ends `2026-12-02`. Near intents_revenue_usd ends `2026-12-01`. Pyth's 90 days print `(90, 1912053.0)`. Pyth's 12-03 prints about 300,961 (worked out from your sum, not seen), read on 2026-12-04. Aave's three days print `(0, None)`.
- **R2.** A `defillama: STOPPED before its budget` line stamped 09:17 that names the eight projects. A Near `intents_revenue_usd = near-intents:dailyRevenue` line from the same run. If Near has no line at 09:17, Near was not read today. A `revenue_usd: DefiLlama read complete ...` line means a run marked that project read earlier today. Paste R2 back either way. It settles Near's cause.
- **R3.** `cursor: ''`. Plume's 10:43 run cleared it. The seven projects print `None` or an earlier date, except Near, which may print `2026-12-07`.
- **W1.** Seven lines, each with the keys it dropped. An empty list is fine.
- **W2.** The usual run summary. There should be no `defillama: STOPPED` line. A change-threshold flag on Aave's fees for 12-04 and 12-05 is expected: DefiLlama books $15.3M and $20.9M on those days.
- **R4 (after).** Every revenue_usd and fees_usd row ends `2026-12-06`. Today's part day is never stored. Near intents_revenue_usd ends `2026-12-06`. If it ends earlier, DefiLlama's NEAR Intents adapter still lags; a `NOT marked read today` line names it, and the next run reads it again. Pyth's 90 days print about `(90, 2345861.0)`, with 12-03 about 734,768 read today. Aave's three days print about `(3, 9627582.0)`. DefiLlama may have moved a few dollars since 18:54 UTC. The Run Log lines include `RESTATED BY THE SOURCE: Pyth revenue_usd 2026Q4 ...` and the same for fees_usd. There is no `STOPPED` line and no failed line for the seven projects.

Kill any process by its PID only. Don't push anything from this block. It changes no code.
