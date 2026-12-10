# R45g/R45i laptop block (lanes CG and CG2): re-read and overwrite the bad CoinGecko days of January to March 2026

**Deadline: run both pastes before 2027-01-10.** CoinGecko's free tier serves 365 days of history. 2026-01-10 leaves
it on 2027-01-10. From then the script refuses that day, and each later day drops out one by one.

This block is in two pastes. Paste one reads and plans. It writes nothing to the store. Paste two writes. Jake reviews
the output of paste one (the dry run D1) before he runs paste two. Paste two writes exactly the rows D1 listed and
nothing else.

Run both in Windows PowerShell 5.1 from the repo root, after the R45i merge. They need `coingecko_reread.py` as of
lane CG2 and `COINGECKO_API_KEY` in `.env`, as the daily run does. CoinGecko is read only here, on Jake's laptop, through
the repo's own reader (`fetch.coingecko.CoinGecko.market_chart`).

If a step prints `STORE LOCKED`, the paste stops by itself. Nothing was written then. Run that paste again later.

If a step prints something other than what is listed below, stop and paste it back.

**Why.** The stored CoinGecko price and market cap of many days in 2026-01-10..2026-03-27 are wrong. CoinGecko has
since corrected its own history. Two rules pick the bad days. Both use 2026-01-01..2026-03-31, more than 2%, and at
least 10 such days per project. Both leave out Pendle's three timestamp days (2026-01-19, 02-23 and 02-28) by name.

- The stored-DefiLlama rule: the stored CoinGecko price is more than 2% from the stored DefiLlama price of the same day.
  It needs no CoinGecko read.
- The re-read rule: the stored CoinGecko price is more than 2% from CoinGecko's fresh re-read of the same day. The dry
  run re-reads the window for all 20 frozen projects. This is the rule that reaches Aethir, Ether.fi, Fluid, Morpho,
  Uniswap and World Mobile, which have no stored DefiLlama price in the window.

The days written are the union of the two. On them the write overwrites price, market cap and implied supply only.

## Paste one: S0, R1 and the dry run D1 (writes nothing to the store)

```powershell
& {
"DEADLINE: CoinGecko's free tier serves 365 days. 2026-01-10 leaves it on 2027-01-10. Run both pastes before then."
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

# R1. READ-ONLY: per project, the days the stored-DefiLlama rule picks from stored rows
@'
import sqlite3
import coingecko_reread as cr
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
bad, not_bad, uncovered = cr.select_bad_days(c)
for p in sorted(bad):
    print("selected", p, len(bad[p]), "day(s)", bad[p][0], "..", bad[p][-1])
for p in sorted(not_bad):
    print("not selected", p, [d for d, g, w in not_bad[p]])
print("no stored DefiLlama price in the window (only the re-read rule can judge):", ", ".join(uncovered))
'@ | python -

# D1. DRY RUN: re-read the window, apply both rules, write the plan file. Writes nothing to the store.
$d1 = python coingecko_reread.py --wait 60 2>&1 | Tee-Object logs\r45i_cg_dryrun.txt
$d1 | Select-String -Pattern "^PLAN|^DRY RUN|failed|REFUSED|NOT SERVED|STILL OFF|STORE LOCKED|DEADLINE" | ForEach-Object { $_.Line }
if ($d1 -match "STORE LOCKED") { "STOP: STORE LOCKED - nothing run; run paste one again later"; return }
if ($d1 -match "market_chart read of .* failed") { "STOP: a CoinGecko read failed - the plan is incomplete and paste two will refuse it; paste logs\r45i_cg_dryrun.txt back"; return }
"Paste one done. Send Claude logs\r45i_cg_dryrun.txt and the PLAN FILE named above. Do not run paste two until the review says so."
}
```

### What paste one should print

- **Deadline line.** First, always.
- **S0.** `store free (no logs\store.lock)`. If it shows `LOCK HELD`, the paste stops. Wait for that run to finish.
- **R1.** One `selected` line per project. On the dumps (as-of 2026-10-13) the stored-DefiLlama rule selects Aerodrome
  72, Chainlink 72, GEODNET 47, Maple 29, Pendle 25 and Plume 70 days. Your store should show the same. `not selected`
  lists Pendle's three days, Near's four days and one 02-23 day each for Ethereum, Hyperliquid and Sky. The last line
  lists the projects with no stored DefiLlama price in the window. On the dumps those are Aave, Aethir, Ether.fi, Fluid,
  Morpho, OriginTrail, Pyth, Solana, Uniswap and World Mobile.
- **D1.** One `PLAN` line per frozen project: the day count, the first and last day, the worst gap of the stored price
  against the re-read and against DefiLlama, the rule or rules that picked the days, and the rows it would write. A
  project with no bad day reads `PLAN <name>: 0 days picked (...)`. Then `PLAN FILE: logs\coingecko_reread_<stamp>_plan.json`
  and `DRY RUN: <n> row(s) would be overwritten; nothing written`. Lane SEAM's counts suggest Aethir about 72 days,
  Uniswap 63, Morpho 45, Fluid 42, Ether.fi 20 and World Mobile 17 from the re-read rule. Your numbers are the ones that
  count. `STILL OFF` names a re-read day still more than 2% from DefiLlama. Many on one project means CoinGecko has
  not corrected it. If a read failed, the paste stops and paste two will refuse the plan.

## Paste two: W1 and R2 (the only store write)

Run this only after the review of D1. It reads the newest plan file. It refuses, and writes nothing, when there is no
plan file, when the plan is not the newest dry run's, when the plan is incomplete or was made on another store, when a
planned row changed in the store since D1, or when CoinGecko's re-read now disagrees with a planned new value.

```powershell
& {
"DEADLINE: CoinGecko's free tier serves 365 days. 2026-01-10 leaves it on 2027-01-10. Run both pastes before then."
# W1. THE STORE WRITE: exactly the rows of the newest plan file; export first, overwrite, read back
if (Test-Path logs\store.lock) { "STOP: LOCK HELD - nothing written:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }
$w1 = python coingecko_reread.py --write --wait 60 2>&1 | Tee-Object logs\r45i_cg_write.txt
$w1 | Select-String -Pattern "^PLAN FILE|^CHECKED|^SUMMARY|^EXPORTED|^WROTE|^OVERWRITTEN ROWS|^EXPORT FILE|DISAGREES|CHANGED SINCE|MISMATCH|READ BACK FAILED|REFUSED|STORE LOCKED|DEADLINE" | ForEach-Object { $_.Line }
if ($w1 -match "STORE LOCKED") { "STOP: STORE LOCKED - nothing written; run paste two again later"; return }
if ($w1 -match "WRITE REFUSED") { "STOP: the write refused the plan - nothing written; paste logs\r45i_cg_write.txt back"; return }

# R2. READ-ONLY: read every overwritten row back from the store, against the record the write left in logs\
@'
import glob, json, os, sqlite3
recs = sorted(glob.glob(os.path.join("logs", "coingecko_reread_*_overwritten.json")))
if not recs:
    print("no overwrite record in logs (nothing was written)")
    raise SystemExit(0)
rec = recs[-1]
doc = json.load(open(rec, encoding="utf-8"))
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
ok = bad = 0
per = {}
for r in doc["rows"]:
    got = c.execute("SELECT value, fetched_at FROM metrics WHERE project=? AND metric=? AND date=?",
                    (r["project"], r["metric"], r["date"])).fetchone()
    same = got is not None and abs(got[0] - r["new"]["value"]) <= 1e-12 * abs(r["new"]["value"]) and got[1] == r["new"]["fetched_at"]
    ok += same
    bad += not same
    per[r["project"]] = per.get(r["project"], 0) + 1
    if not same:
        print("MISMATCH", r["project"], r["metric"], r["date"], "stored", got, "written", r["new"]["value"])
print("record:", rec)
print("plan it wrote:", doc["meta"].get("plan"))
print("read back:", ok, "row(s) as written,", bad, "mismatch(es)")
for p, n in sorted(per.items()):
    print("  ", p, n, "row(s) overwritten")
export = os.path.join("logs", doc["meta"]["export"])
print("export file:", export)
print("to undo: python coingecko_reread.py --restore " + export + " --wait 60")
'@ | python -
"Send Claude the newest logs\coingecko_reread_*_overwritten.json: the follow-up lane turns it into fixtures\r45g_cg_reread.json and declares every frozen move."
}
```

### What paste two should print

- **Deadline line**, then `store free (no logs\store.lock)`.
- **W1.** `PLAN FILE: ...` with the plan D1 named, `CHECKED: all <n> planned row(s) are as the dry run saw them, and the
  re-read now agrees with every planned new value`, `EXPORTED <n> row(s) before the write`, `WROTE <n> row(s)`, one
  `SUMMARY` line per project, and the paths of the overwrite record and the export file. The row count is D1's
  `DRY RUN` count. There should be no `MISMATCH`. A `WRITE REFUSED` line stops the paste with nothing written: paste
  logs\r45i_cg_write.txt back.
- **R2.** The record and the plan it wrote, `read back: <n> row(s) as written, 0 mismatch(es)`, the rows per project, the
  export file's path and the undo command.

Kill any process by its PID only. Don't push anything from these pastes.
