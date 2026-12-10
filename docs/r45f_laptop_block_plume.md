# R45f laptop block (lane PLUME): backfill Plume's vault fees and print the result

Run this in Windows PowerShell 5.1 from the repo root, as one paste, after the R45f merge.

It writes one series to the store: `vault_charged_fees_usd` for Plume. That is the fees the Nest vaults charge, per UTC day, read from Plume's own vault API (`api.nest.credit/v1/vaults/fees`). One keyless GET answers the whole history. The daily run's new `nest_fees` tier reads the same GET every day after this, so the series stays current on its own.

**What each step does.**

- S0 stops the block if a run holds the store.
- V1 is the plan. It reads nothing from the network and prints how many days the store holds now (none before this block).
- V2 is the one write step. It carries `--wait 60`. It reads the API once and writes every complete day from 2026-06-03 to yesterday. It prints the number of days, their sum, the 90-day sum and one `NOT WRITTEN` line for 2026-06-12 (nTBILL's cleared 28.3M accrual, refused by the row bound). If it prints `STORE LOCKED` or `NOT READ`, the block stops.
- V3 only reads. It prints the stored series by month, the 90 days to yesterday, and the same 90 days on the days the fees line holds (gas, vault yield and vault fees all held).
- V4 rebuilds the workbook from the store (`--no-fetch --wait 60`, the default scope).
- V5 only reads the new audit and reader files. It prints Plume's fees, revenue, holder revenue and payout cells, FDV, FDV ÷ revenue and the Data label.

**What to expect.**

- V2: about 190 days written, and a 90-day sum near $277,449 for the 90 days to 2026-12-09. A later read is a later window, so the sum moves with it.
- V5 with Part A only (the default until Jake says yes to Part B): no Plume cell moves. The series is stored and nothing reads it yet.
- V5 with Part B merged: the fees cells move up by the vault fees of the window. Revenue (S13), the holder share and FDV ÷ revenue read "waiting on data". Holder revenue stays 0.
- The dumps in the repo already hold the same rows to 2026-12-06 (`fixtures/r45f_plume_vault_fees.json`). On your store the window ends at your as-of, so your figures are a later window than the dumps' figures.

```powershell
& {
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

# V1. READ-ONLY: the plan (no network, no write)
python archive_backfill.py --project Plume --vault-fees-only

# V2. WRITE: the vault fees, the whole history, one GET (waits up to 60 minutes for a run that holds the store)
$v2 = python archive_backfill.py --run --project Plume --vault-fees-only --wait 60 2>&1 | Tee-Object logs\r45f_plume_vault_fees.txt
$v2 | Select-String "Plume vault fees|NOT WRITTEN|NOT READ|STORE LOCKED|RUN LOCKED"
if ($v2 -match "STORE LOCKED|RUN LOCKED|NOT READ") { "V2 did not write - stop here"; return }

# V3. READ-ONLY: what the store now holds
@'
import sqlite3, datetime as dt
con = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
q = "SELECT date, value FROM metrics WHERE project='Plume' AND metric=? ORDER BY date"
fees = {d[:10]: v for d, v in con.execute(q, ("vault_charged_fees_usd",))}
print(f"vault_charged_fees_usd: {len(fees)} day(s) {min(fees)}..{max(fees)}, sum {sum(fees.values()):,.2f}")
by_month = {}
for d, v in fees.items():
    by_month[d[:7]] = by_month.get(d[:7], 0.0) + v
for m, v in sorted(by_month.items()):
    print(f"  {m}  {v:>14,.2f}")
last = dt.date.fromisoformat(max(fees))
lo = (last - dt.timedelta(days=89)).isoformat()
w = {d: v for d, v in fees.items() if d >= lo}
print(f"90 days {lo}..{last}: sum {sum(w.values()):,.2f} over {len(w)} day(s)")
legs = {}
for m in ("fees_usd", "vault_fees_usd", "vault_charged_fees_usd"):
    legs[m] = {d[:10]: v for d, v in con.execute(q, (m,))}
held = [d for d in w if all(d in legs[m] for m in legs)]
print(f"days in that window every fees leg holds: {len(held)} of {len(w)}")
for m in legs:
    print(f"  {m:24s} {sum(legs[m][d] for d in held):>16,.2f}")
print(f"  {'fees line (sum)':24s} {sum(sum(legs[m][d] for m in legs) for d in held):>16,.2f}")
'@ | python -

# V4. WRITE (workbook only): rebuild from the store
$v4 = python token_metrics.py --no-fetch --wait 60 2>&1 | Tee-Object logs\r45f_plume_build.txt
$v4 | Select-String "STORE LOCKED|RUN LOCKED|Traceback" 
if ($v4 -match "STORE LOCKED|RUN LOCKED") { "V4 did not run - stop here"; return }

# V5. READ-ONLY: Plume's cells in the new files
@'
import openpyxl, xlcalc, headline_diff as hd, project_freeze as pf
audit, reader = "token_metrics_audit.xlsx", "token_metrics.xlsx"
cells = pf.cells(audit, reader, "Plume")
want = ("Fees", "FEES", "REVENUE", "Revenue", "HOLDER", "Holder revenue", "Payout", "FDV", "Data")
for k in sorted(cells):
    if any(w in k.split("|", 2)[-1] for w in want):
        print(f"{k[:150]:150s} {cells[k]!r}"[:260])
'@ | python -
}
```

If V2 prints anything other than the lines above, stop and paste it back. If V5 shows Plume's fees cells unchanged, check that V2 wrote its rows and that V4 built without a traceback.
