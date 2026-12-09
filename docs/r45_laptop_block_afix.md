# R45 laptop block (lane A-FIX): Aerodrome's missing days, and two read-only checks

Run this in PowerShell 5.1 from the repo root, as one paste. It changes no code.

Steps S0, R1, R2, R4, R5, R6 and R7 only read. W1 writes one small cache file, not the store. W2 is the only store write.

If a write prints `STORE LOCKED`, the block stops by itself. Nothing was written then. Run the block again later.

If a step prints something other than what is listed below, stop and paste it back.

**Why.** The container holds only the committed dumps. It cannot see your store. Three answers need it. R1 and R2 show which Aerodrome source row is missing on 12-04, 12-05 and 12-06. W1 and W2 fill those days from DefiLlama. R5 shows why Near's BigQuery series stopped on 12-01. R6 shows which leg of Hyperliquid's issuance stopped on 12-04. R7 shows whether Pendle's buyback contract read is still storing rows.

```powershell
& {
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

# R1. READ-ONLY: Aerodrome, day by day 2026-12-01..2026-12-09, which source series hold a row
$aero = @'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
ms = ("holders_revenue_usd", "revenue_usd", "fees_usd", "voter_rewards_onchain_usd", "price_usd")
days = ["2026-12-%02d" % d for d in range(1, 10)]
print("day        " + "  ".join(ms))
for d in days:
    out = []
    for m in ms:
        r = c.execute("SELECT value, substr(fetched_at,1,16) FROM metrics WHERE project='Aerodrome' AND metric=? AND substr(date,1,10)=? ORDER BY fetched_at DESC LIMIT 1", (m, d)).fetchone()
        out.append("-" if r is None else "%.2f @%s" % (r[0], r[1]))
    print(d, " | ".join(out))
q = "SELECT metric, MAX(substr(date,1,10)), COUNT(*) FROM metrics WHERE project='Aerodrome' AND (metric LIKE 'aero_leaf_%' OR metric LIKE 'voter_rewards%') GROUP BY metric ORDER BY metric"
for r in c.execute(q):
    print("epoch series", r)
'@
$aero | python -

# R2. READ-ONLY: what the runs since 2026-12-04 logged for Aerodrome's DefiLlama read, and today's mark
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
q = """SELECT substr(ts,1,16), source, project, rows, status, substr(message,1,200) FROM run_log
       WHERE ts >= '2026-12-04' AND ((source LIKE '%defillama%' AND project='Aerodrome') OR message LIKE 'defillama: STOPPED%')
       ORDER BY ts"""
for r in c.execute(q):
    print(r)
from fetch.logcache import DailyChecks
d = DailyChecks()
print("cursor:", repr(d.get("defillama:cursor")))
print("Aerodrome mark:", d.get("defillama:project:Aerodrome"))
'@ | python -

# W1. A WRITE to .cache/logscan/daily-checks.json only (not the store): drop Aerodrome's DefiLlama fees mark,
#     so W2 reads it even where a run marked it earlier today
if (Test-Path logs\store.lock) { "STOP: logs\store.lock appeared - nothing written"; return }
@'
from fetch.logcache import DailyChecks
d = DailyChecks()
print("Aerodrome", d.forget("defillama:project:Aerodrome"))
'@ | python -

# W2. A STORE WRITE: one run of Aerodrome; the DefiLlama fees tier gets 900 s this run only
$env:TOKEN_METRICS_BUDGET_DEFILLAMA = "900"
$w2 = python token_metrics.py --project Aerodrome --wait 60 2>&1 | Tee-Object logs\r45_afix_fill.txt
Remove-Item Env:\TOKEN_METRICS_BUDGET_DEFILLAMA
$w2 | Select-Object -Last 15
if ($w2 -match "STORE LOCKED") { "STOP: STORE LOCKED - nothing written; run the block again later"; return }

# R4. READ-ONLY: the same Aerodrome table after the run
$aero | python -

# R5. READ-ONLY: Near. Is the BigQuery read skipped, and what did the runs since 2026-12-01 log for it
"TOKEN_METRICS_SKIP_NEAR_BQ = [" + $env:TOKEN_METRICS_SKIP_NEAR_BQ + "]"
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for m in ("gross_burn_tokens_bigquery", "revenue_total_usd", "intents_revenue_usd", "price_usd"):
    print("Near", m, c.execute("SELECT MAX(substr(date,1,10)), MAX(substr(fetched_at,1,16)) FROM metrics WHERE project='Near' AND metric=?", (m,)).fetchone())
q = """SELECT substr(ts,1,16), source, rows, status, substr(message,1,220) FROM run_log
       WHERE ts >= '2026-12-01' AND (source LIKE '%bigquery%' OR message LIKE '%BigQuery%') ORDER BY ts"""
for r in c.execute(q):
    print(r)
'@ | python -
Select-String -Path logs\*.log -Pattern "NEAR BigQuery skipped" -ErrorAction SilentlyContinue | Select-Object -Last 8 | ForEach-Object { $_.Filename + ": " + $_.Line }
python near_p2p_history.py ledger

# R6. READ-ONLY: Hyperliquid. The last stored rows of each leg of issuance_option_c_tokens, and the refusals logged
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
ms = ("emissions_tokens", "future_emissions_tokens", "team_wallet_tokens", "excluded_wallets_tokens",
      "excluded_wallets_spot_tokens", "locked_tokens")
for m in ms:
    print(m)
    q = "SELECT substr(date,1,10), value, substr(source,1,60), substr(fetched_at,1,16) FROM metrics WHERE project='Hyperliquid' AND metric=? ORDER BY date DESC LIMIT 7"
    for r in c.execute(q, (m,)):
        print("   ", r)
q = """SELECT substr(ts,1,16), source, rows, status, substr(message,1,220) FROM run_log
       WHERE ts >= '2026-12-04' AND project='Hyperliquid' AND (status='failed' OR message LIKE '%NOT AVAILABLE%' OR message LIKE '%span=%')
       ORDER BY ts"""
for r in c.execute(q):
    print(r)
'@ | python -

# R7. READ-ONLY: Pendle. Is the buyback contract read still storing rows, and what did it log
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for m in ("pendle_buyback_bought_tokens", "pendle_buyback_paid_tokens", "pendle_distributed_tokens"):
    a = c.execute("SELECT COUNT(*), MAX(substr(date,1,10)), MAX(substr(fetched_at,1,16)) FROM metrics WHERE project='Pendle' AND metric=?", (m,)).fetchone()
    b = c.execute("SELECT MAX(substr(date,1,10)) FROM metrics WHERE project='Pendle' AND metric=? AND value<>0", (m,)).fetchone()
    print(m, "rows", a[0], "last day", a[1], "last read", a[2], "last non-zero day", b[0])
q = """SELECT substr(ts,1,16), rows, status, substr(message,1,220) FROM run_log
       WHERE source='pendle_buyback_chain' ORDER BY ts DESC LIMIT 12"""
for r in c.execute(q):
    print(r)
'@ | python -
}
```

## What each step should print

- **S0.** `store free (no logs\store.lock)`. If it shows `LOCK HELD`, the block stops. Wait for that run to finish.
- **R1 (before).** Nine lines, one per day. A `-` means no row is stored for that series on that day. I expect `-` under holders_revenue_usd, revenue_usd and fees_usd on 12-04, 12-05 and 12-06. If those three days hold a row under holders_revenue_usd already, the cause is not the DefiLlama read. Stop after R2 and paste R1 and R2 back.
- **R2.** The DefiLlama lines for Aerodrome since 12-04. A `defillama: STOPPED before its budget` line that names Aerodrome confirms the cause. No Aerodrome line on a day means no run read it that day.
- **W1.** One line with the keys it dropped. An empty list is fine.
- **W2.** The usual run summary. There should be no `defillama: STOPPED` line.
- **R4 (after).** 12-04, 12-05 and 12-06 hold a row under holders_revenue_usd, revenue_usd and fees_usd. DefiLlama served these on 2026-12-09: holders revenue 528,814.57, 367,927.58 and 204,437.24. Revenue 547,950.57, 381,860.58 and 217,790.98. Fees 792,223.57, 592,782.58 and 311,011.18. DefiLlama may restate a day, so small differences are fine. Today's part day is never stored. The next build then shows holder_value_fees_only_usd on those three days.
- **R5.** The first line shows whether the skip switch is set in this shell. The four Near lines show the last stored day of each series. The run_log lines show what each run since 12-01 logged for BigQuery. The `NEAR BigQuery skipped` lines come from the daily run's own log when the Google login check failed. The ledger line is read-only and makes no billed read. Paste all of R5 back.
- **R6.** Seven rows for each of six series, newest first. The series whose newest row is older than the others is the leg that stopped. Any `NOT AVAILABLE` line names the read that was refused. Paste all of R6 back.
- **R7.** Three lines, then the last 12 log lines of the Pendle buyback contract read. If the two contract series have a last day of yesterday or the day before, the feed is running. The payout then reads stale only because purchases happen on a few days in each 14. If their last day is older, or the log lines say `failed`, the feed stopped. Paste all of R7 back.

Kill any process by its PID only. Don't push anything from this block.
