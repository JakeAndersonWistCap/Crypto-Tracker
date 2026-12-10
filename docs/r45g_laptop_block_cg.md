# R45g laptop block (lane CG): re-read and overwrite the bad CoinGecko days of January to March 2026

**Deadline: run this before 2027-01-10.** CoinGecko's free tier serves 365 days of history. 2026-01-10 leaves it on
2027-01-10. From then the script refuses that day, and each later day drops out one by one.

Run this in Windows PowerShell 5.1 from the repo root, as one paste, after the R45g merge. It needs
`coingecko_reread.py` from this lane and `COINGECKO_API_KEY` in `.env`, as the daily run does.

S0, R1 and R2 only read. D1 reads CoinGecko and writes nothing. W1 is the only store write.

If a step prints `STORE LOCKED`, the block stops by itself. Nothing was written then. Run the block again later.

If a step prints something other than what is listed below, stop and paste it back.

**Why.** The stored CoinGecko price and market cap of 2026-01-10..2026-03-27 are wrong on many days. CoinGecko has
since corrected its own history. The script picks the bad days from your stored rows only: the stored CoinGecko price
more than 2% from the stored DefiLlama price of the same day, in 2026-01-01..2026-03-31, on projects with at least 10
such days. Pendle's three timestamp days (2026-01-19, 02-23 and 02-28) are left out by name. It re-reads those days
through the daily run's own CoinGecko reader and overwrites price, market cap and implied supply on them only.

```powershell
& {
"DEADLINE: CoinGecko's free tier serves 365 days. 2026-01-10 leaves it on 2027-01-10. Run the write before then."
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

# R1. READ-ONLY: per project, how many stored days the rule selects
@'
import sqlite3
import coingecko_reread as cr
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
bad, not_bad, uncovered = cr.select_bad_days(c)
for p in sorted(bad):
    print("selected", p, len(bad[p]), "day(s)", bad[p][0], "..", bad[p][-1])
for p in sorted(not_bad):
    print("not selected", p, [d for d, g, w in not_bad[p]])
print("no stored DefiLlama price in the window (not judged):", ", ".join(uncovered))
'@ | python -

# D1. DRY RUN: the bad days, CoinGecko's re-read, before and after. Writes nothing.
$d1 = python coingecko_reread.py --wait 60 2>&1 | Tee-Object logs\r45g_cg_dryrun.txt
$d1 | Select-String -Pattern "^SUMMARY|^DRY RUN|failed|REFUSED|NOT SERVED|STORE LOCKED|DEADLINE" | ForEach-Object { $_.Line }
if ($d1 -match "STORE LOCKED") { "STOP: STORE LOCKED - nothing written; run the block again later"; return }
if ($d1 -match "market_chart read of .* failed") { "STOP: a CoinGecko read failed - nothing written; paste logs\r45g_cg_dryrun.txt back"; return }

# W1. THE STORE WRITE: export the rows first, overwrite, read back
if (Test-Path logs\store.lock) { "STOP: logs\store.lock appeared - nothing written"; return }
$w1 = python coingecko_reread.py --write --wait 60 2>&1 | Tee-Object logs\r45g_cg_write.txt
$w1 | Select-String -Pattern "^SUMMARY|^EXPORTED|^WROTE|^OVERWRITTEN ROWS|^EXPORT FILE|MISMATCH|READ BACK FAILED|STORE LOCKED|DEADLINE" | ForEach-Object { $_.Line }
if ($w1 -match "STORE LOCKED") { "STOP: STORE LOCKED - nothing written; run the block again later"; return }

# R2. READ-ONLY: read every overwritten row back from the store, against the record the write left in logs\
@'
import glob, json, os, sqlite3
recs = sorted(glob.glob(os.path.join("logs", "coingecko_reread_*_overwritten.json")))
if not recs:
    print("no overwrite record in logs\\ (nothing was written)")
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
print("read back:", ok, "row(s) as written,", bad, "mismatch(es)")
for p, n in sorted(per.items()):
    print("  ", p, n, "row(s) overwritten")
print("export (for --restore):", os.path.join("logs", doc["meta"]["export"]))
'@ | python -
"Send Claude the newest logs\coingecko_reread_*_overwritten.json: the follow-up lane turns it into fixtures\r45g_cg_reread.json and declares every frozen move."
"To undo: python coingecko_reread.py --restore <the export file above> --wait 60"
}
```

## What each step should print

- **Deadline line.** First, always.
- **S0.** `store free (no logs\store.lock)`. If it shows `LOCK HELD`, the block stops. Wait for that run to finish.
- **R1.** One `selected` line per project. On the dumps (as-of 2026-10-13) the rule selects Aerodrome 72, Chainlink 72,
  GEODNET 47, Maple 29, Pendle 25 and Plume 70 days. Your store should show the same. `not selected` lists Pendle's
  three days, Near's four days and one 02-23 day each for Ethereum, Hyperliquid and Sky. The last line lists the
  projects with no stored DefiLlama price in the window. On the dumps those are Aave, Aethir, Ether.fi, Fluid, Morpho,
  OriginTrail, Pyth, Solana, Uniswap and World Mobile. Five of them have bad CoinGecko days that this rule cannot see.
  See docs/r45g_lane_cg.md section 1.3.
- **D1.** Lines `market_chart of <id> for N day(s)`, then one `SUMMARY` line per project and a `DRY RUN` line with the
  number of rows it would overwrite. Aerodrome is read from `aerodrome-finance`, the listing its pre-cutover rows came
  from. `STILL OFF` lines name days whose re-read is still more than 2% from DefiLlama. A few are expected on fast
  days. Many on one project means CoinGecko has not corrected that project: stop and paste D1 back. If a read failed,
  the block stops.
- **W1.** `EXPORTED <n> row(s) before the write: logs\coingecko_reread_<stamp>_export.csv`, then `WROTE <n> row(s)`, a
  `READ BACK ... OK` line per row (in logs\r45g_cg_write.txt), one `SUMMARY` line per project, and the paths of the
  overwrite record and the export file. There should be no `MISMATCH`.
- **R2.** `read back: <n> row(s) as written, 0 mismatch(es)`, the rows per project, and the export file's path.

Kill any process by its PID only. Don't push anything from this block.
