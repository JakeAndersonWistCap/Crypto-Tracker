# R45g laptop block (lane AEPOCH): finish Aerodrome's Base epoch 2026-12-03 and print what is held

Run this in Windows PowerShell 5.1 from the repo root, as one paste, after the R45g merge.

**What it does.**

- S0 stops the block if a run holds the store (`logs\store.lock`).
- W1 is the only write. It runs the Aerodrome fetch with the epoch tier's budget raised to 3,600 s for this one run (`TOKEN_METRICS_BUDGET_AERO_V3_EPOCH`, the dispatcher's own per-tier override). With R45g the epoch reader stops itself 40 s before that budget instead of at 200 s. The variable is removed right after the run, so the daily runs keep 240 s and 200 s.
- If W1 prints `STORE LOCKED`, the block stops by itself. Nothing was written. Run the block again later.
- R1 reads the store read-only. It prints the last epochs held of `voter_rewards_onchain_usd` and its parts, and the S13 lines those epochs form, with the same arithmetic as `build_workbook` (holder revenue = fees + incentives - issuer incentives; revenue = holder revenue + DefiLlama revenue - holders revenue over the epoch's 7 days; fees = revenue + DefiLlama fees - revenue over the 7 days). It also prints the last day of `s13_revenue_usd` on the audit file's Data tab.
- R2 prints the epoch tier's latest run_log lines.

**Expected duration of W1.** The 2026-12-03 scan is 33 manager groups of 61 log requests. Your 15:03 run saved groups 1 to 11 and group 12 to block 67,428,121. Each group now continues from its own saved block, so about 1,300 requests remain. In the container the whole scan took 2,002 requests in 497 s (about 4 requests a second on base-rpc.publicnode.com). At that pace W1 takes about 6 to 10 minutes. At the pace of your 11-27 timing line (54 requests in a 240 s tier) it needs most of the hour. If the hour runs out, the run_log line names each group's saved block and running the block again continues from there.

**Expected result.** Read in the container on 2026-12-10 with the same reader: epoch 2026-12-03, fees $1,912,708.94, incentives $8,265.22, `voter_rewards_onchain_usd` $1,920,974.16, issuer incentives $0.00, 3 tokens unpriced. Your figure can differ by a few dollars if DefiLlama's price at the epoch end differs on your read.

```powershell
& {
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

# W1. WRITE: the Aerodrome fetch, the epoch tier given up to 3,600 s for this run only
$env:TOKEN_METRICS_BUDGET_AERO_V3_EPOCH = "3600"
$w1 = python token_metrics.py --project Aerodrome --wait 60 2>&1 | Tee-Object logs\r45g_aepoch_fetch.txt
Remove-Item Env:\TOKEN_METRICS_BUDGET_AERO_V3_EPOCH
$w1 | Select-Object -Last 15
if ($w1 -match "STORE LOCKED") { "STOP: STORE LOCKED - nothing written; run the block again later"; return }

# R1. READ-ONLY: the last epochs held and the S13 lines they form; s13_revenue_usd on the audit Data tab
@'
import os, sqlite3, datetime as dt
db = "metrics.db"
con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)


def series(m):
    return {d[:10]: (v, s) for d, v, s in con.execute(
        "SELECT date, value, source FROM metrics WHERE project='Aerodrome' AND metric=? ORDER BY date", (m,))}


fees, inc = series("voter_rewards_onchain_fees_usd"), series("voter_rewards_onchain_bribes_usd")
usd, iss = series("voter_rewards_onchain_usd"), series("voter_rewards_onchain_bribes_issuer_usd")
dlf, dlr, dlh = series("fees_usd"), series("revenue_usd"), series("holders_revenue_usd")
print("last day held of voter_rewards_onchain_usd:", max(usd) if usd else "NONE")
for e in sorted(usd)[-4:]:
    days = [str(dt.date.fromisoformat(e) + dt.timedelta(i)) for i in range(7)]
    line = f"  epoch {e}: voter_rewards_onchain_usd ${usd[e][0]:,.2f} ({usd[e][1]})"
    if e in fees and e in inc:
        line += f"; fees ${fees[e][0]:,.2f} + incentives ${inc[e][0]:,.2f}"
    print(line)
    if e not in fees or e not in inc or e not in iss:
        print("     S13: not formed (fees, incentives or issuer incentives not held)")
        continue
    if not all(d in dlf and d in dlr and d in dlh for d in days):
        print("     S13: not formed (DefiLlama does not hold all 7 days)")
        continue
    hold = fees[e][0] + inc[e][0] - iss[e][0]
    rev = hold + sum(dlr[d][0] - dlh[d][0] for d in days)
    fee = rev + sum(dlf[d][0] - dlr[d][0] for d in days)
    print(f"     S13: holder revenue ${hold:,.2f}; revenue ${rev:,.2f}; fees ${fee:,.2f}")
try:
    import openpyxl
    ws = openpyxl.load_workbook("token_metrics_audit.xlsx", read_only=True)["Data"]
    rows = ws.iter_rows(values_only=True)
    ix = {str(h or "").strip(): i for i, h in enumerate(next(rows))}
    for r in rows:
        if r[ix["Project"]] == "Aerodrome" and r[ix["Metric"]] in ("s13_revenue_usd", "voter_rewards_onchain_usd"):
            print(f"audit Data tab: {r[ix['Metric']]} latest date {r[ix['Latest date']]} ({r[ix['Source (of latest point)']]})")
except Exception as e:
    print("audit file not read:", e)
'@ | python -

# R2. READ-ONLY: the epoch tier's latest run_log lines
@'
import sqlite3
con = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for ts, st, msg in con.execute("SELECT ts, status, message FROM run_log WHERE source IN ('aero_v3_epoch', 'aero_voter') "
                               "ORDER BY ts DESC LIMIT 12"):
    print(ts, st, (msg or "")[:400])
'@ | python -
}
```

**What to paste back.** The last 15 lines of W1, all of R1 and R2.
