# R45i laptop block (lane DILD, item 7): backfill Pyth's unvested stock and print the result

Run this in Windows PowerShell 5.1 from the repo root, as one paste, after the R45i merge.

It writes one series to the store: `pyth_unvested_tokens` for Pyth. It is the PYTH still vesting in the staking program's
vesting accounts. The rows are a replay of the program's own fixed schedules, read from the public Solana RPC that
`fetch/pyth_chain.py` already uses. This is Jake's exception to R40 (8), dated 2026-12-10.

**What the replay does.**

- It reads every vesting account of the staking program once: 379 genesis accounts and about 912 other locks.
- The genesis leg is replayed exactly, at every past moment.
- Each other lock counts only from its creation. Its creation is the block time of the oldest successful transaction
  that names the account. This takes one or more `getSignaturesForAddress` calls per account, about 912 calls in all.
- A day's row is the stock at 23:59:59 UTC that day.
- It writes only the days before the store's first stored day of the series (2026-12-01 on your store). It never
  overwrites a stored day.
- The rows carry the daily read's own source with the replay in its bracket and the `archive` marker. So the replayed
  days and the daily reads are one measuring point, and the first daily read is not a seam.

**What each step does.**

- S0 stops the block if a run holds the store.
- P1 is the plan. It reads nothing from the network. It prints the days the store holds and the days it would write.
- P2 is the one write step. It carries `--wait 60`. It reads the accounts and their creation dates, then writes. The
  public RPC answers slowly and returns HTTP 429 often, so this step takes about 30 to 45 minutes. The creation dates
  are cached in `.cache\pyth_chain\vesting_created.json`, so a rerun resumes where it stopped. If it prints
  `STORE LOCKED`, `RUN LOCKED` or `NOT READ`, the block stops. A `NOT READ` writes nothing: run the block again.
- P3 only reads. It prints the stored series by month, the 2026-05-19 genesis unlock, the falls over the 90 days to
  the latest stored day, and the replay beside the daily reads' own genesis and other-lock lines on each day both exist.
- P4 rebuilds the workbook from the store with the default scope (`--no-fetch --wait 60`).
- P5 only reads the new files. It prints Pyth's unlock, dilution and holder-yield cells.

**What to expect.**

- P2: about 445 days written, from 455 days before today to 2026-11-30.
- P3: a fall of 2,154,583,334 PYTH on 2026-05-19, the genesis tranche. The other locks fall a little every day.
- P3, the side-by-side: the genesis column matches the daily read to the token. The other-lock column can sit a little
  below the daily read. The replay cannot see an account that was closed before today. On the dumps the gap was under
  0.1% (docs/r45i_lane_dild.md, section 3).
- P5: "Unlocks Q0", "Dilution (e) ÷ circulating" and "Outflow (e) $ a year" read numbers. "DILUTION, % OF MARKET CAP" now
  guards only its own outflow leg, so it reads a number too. "NET HOLDER YIELD" still waits on the holder-value
  decision (clears by 2027-01-31).
- From 2027-05-19 the last genesis tranche enters the window. The yearly figures then count at most what the schedule
  still releases in the next 365 days, which is nothing after the last tranche (config.ENDING_SCHEDULES["Pyth"]).

```powershell
& {
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

# P1. READ-ONLY: the plan (no network, no write)
python archive_backfill.py --project Pyth --pyth-unvested-only

# P2. WRITE: the replay (waits up to 60 minutes for a run that holds the store)
$p2 = python archive_backfill.py --run --project Pyth --pyth-unvested-only --wait 60 2>&1 | Tee-Object logs\r45i_pyth_replay.txt
$p2 | Select-String "Pyth replay|vesting accounts|creation dates|NOT READ|STORE LOCKED|RUN LOCKED"
if ($p2 -match "STORE LOCKED|RUN LOCKED|NOT READ") { "P2 did not write - stop here"; return }

# P3. READ-ONLY: what the store now holds
@'
import sqlite3, datetime as dt, re
con = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
q = "SELECT substr(date,1,10), value, source FROM metrics WHERE project='Pyth' AND metric=? ORDER BY date"
s = {d: (v, src) for d, v, src in con.execute(q, ("pyth_unvested_tokens",))}
days = sorted(s)
print(f"pyth_unvested_tokens: {len(days)} day(s) {days[0]}..{days[-1]}")
rep = [d for d in days if "REPLAY" in s[d][1]]
print(f"  replayed days: {len(rep)} ({rep[0] if rep else '-'}..{rep[-1] if rep else '-'}); daily reads: {len(days) - len(rep)}")
by_month = {}
for d in days:
    by_month[d[:7]] = s[d][0]
for m, v in sorted(by_month.items()):
    print(f"  {m} last day {v:>22,.2f}")
falls = {}
for a, b in zip(days, days[1:]):
    if s[a][0] > s[b][0]:
        falls[b] = s[a][0] - s[b][0]
print(f"2026-05-19 fall: {falls.get('2026-05-19', 0):,.2f}")
last = dt.date.fromisoformat(days[-1])
lo = (last - dt.timedelta(days=89)).isoformat()
w = {d: v for d, v in falls.items() if d >= lo}
print(f"falls over the 90 days {lo}..{last}: {sum(w.values()):,.2f} on {len(w)} day(s); x365/90 = {sum(w.values()) * 365 / 90:,.0f}")
g = {d: v for d, v, _ in con.execute(q, ("pyth_unvested_genesis_tokens",))}
o = {d: v for d, v, _ in con.execute(q, ("pyth_unvested_other_tokens",))}
both = [d for d in days if d in g and d in o]
print("day         replay or read (sum)     daily genesis + other     difference")
for d in both[:40]:
    print(f"{d}  {s[d][0]:>22,.2f}  {g[d] + o[d]:>22,.2f}  {s[d][0] - g[d] - o[d]:>14,.2f}  {'REPLAY' if 'REPLAY' in s[d][1] else 'read'}")
'@ | python -

# P4. WRITE (workbook only): rebuild from the store, default scope
$p4 = python token_metrics.py --no-fetch --wait 60 2>&1 | Tee-Object logs\r45i_pyth_build.txt
$p4 | Select-String "STORE LOCKED|RUN LOCKED|Traceback"
if ($p4 -match "STORE LOCKED|RUN LOCKED") { "P4 did not run - stop here"; return }

# P5. READ-ONLY: Pyth's cells in the new files
@'
import project_freeze as pf
cells = pf.cells("token_metrics_audit.xlsx", "token_metrics.xlsx", "Pyth")
want = ("Unlock", "UNLOCK", "Dilution", "DILUTION", "Outflow (e)", "NET HOLDER", "Net holder", "HOLDER VALUE",
        "Emissions and unlocks", "TOTAL DILUTION", "Total dilution")
for k in sorted(cells):
    if any(w in k.split("|", 2)[-1] for w in want):
        print(f"{k[:150]:150s} {cells[k]!r}"[:300])
'@ | python -
}
```

If P2 prints anything other than the lines above, stop and paste it back. If P3 shows no 2026-05-19 fall, or the
genesis side differs from the daily read, paste P3 back before you use the cells.
