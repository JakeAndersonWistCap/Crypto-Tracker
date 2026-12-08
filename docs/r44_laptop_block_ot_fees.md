# R44 laptop block (lane OT4): OriginTrail's direct fees and conviction schedule into the live store

Jake's items 1 and 3d (2026-12-08). Run this in PowerShell 5.1 from the repo root, as one paste. Run it only after the
R44 OT4 lane is merged on `claude/post-freeze`. Step C0 checks that. If a line prints something other than what is
listed below, stop and paste it back.

**What it writes.** Two sets of rows, both committed in the repo, so the store gets exactly the rows the frozen dump
reads:
- W1 writes the direct publishing fees of 2026-07-16..11-01 from `fixtures/r44_ot_direct_fees.json`. These are 109 days
  of `trac_publish_fees_tokens`, `fees_usd` and `revenue_usd`, 327 rows. Base is othub's published day figure less the
  flat conviction block. Gnosis was read on chain. The dollar rows are at the day's DefiLlama price, as the stored days
  are. The source text on every row names othub as a published figure.
- W2 writes the conviction schedule `trac_pca_schedule_tokens` of 2026-07-08..12-04 from `fixtures/real_origintrail.json`.
  These are 150 rows on Base and Gnosis. The daily run does not write them: it writes Gnosis only, marked PARTIAL, for
  its own 30-day window.

**The route.** No command of the repo imports rows from a file into the store. The R42d fee legs reached the store
through a `token_metrics.py` run, which reads DefiLlama. The OriginTrail reader cannot read these days: Base's keyless
endpoints serve about a month of logs. So each write step uses the store's own pieces that every writer uses:
- `storelock.hold(..., wait_min=60)` takes `logs\store.lock`. It waits up to 60 minutes for a run that holds it. If the
  run is still there, it prints the `STORE LOCKED` line and nothing is written.
- `store.Store().upsert` writes the rows, as `token_metrics.py` does.

Each write step takes `--wait 60` as its argument. The block also checks `logs\store.lock` itself before each write.

**What it does not change.** No other row, no other project and no dump. Nothing is committed or pushed.

**After it runs: the daily run and the last 30 days.** The daily run rewrites `trac_pca_schedule_tokens` for every day of
its window, about the last 30 days, with Gnosis only and marked PARTIAL. Base's settlements are older than its keyless
window. So from the next daily run, the window's days read Gnosis only again. Days before the window keep W2's full rows.
This is how the reader works today. It is named here and in docs/r44_lane_ot.md § 10 for Jake to decide.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze
New-Item -ItemType Directory -Force logs | Out-Null

& {
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

# C0. READ-ONLY: the lane is here, and the two files hold what this block writes
@'
import json
import config
d = json.load(open("fixtures/r44_ot_direct_fees.json", encoding="utf-8"))
rows = [r for r in d["projects"]["OriginTrail"]["metrics"] if r["source"].startswith("othub:published")]
print("lane OT4:", config.FIXTURE_APPENDS.get("OriginTrail"), "| fill rows", len(rows),
      min(r["date"] for r in rows), "..", max(r["date"] for r in rows))
print("fill TRAC", round(sum(r["value"] for r in rows if r["metric"] == "trac_publish_fees_tokens"), 6),
      "| fees_usd", round(sum(r["value"] for r in rows if r["metric"] == "fees_usd"), 4))
p = json.load(open("fixtures/real_origintrail.json", encoding="utf-8"))
s = [r for r in p["metrics"] if r["metric"] == "trac_pca_schedule_tokens"]
print("schedule rows", len(s), min(r["date"] for r in s), "..", max(r["date"] for r in s),
      "| PARTIAL", sum(":PARTIAL" in r["source"] for r in s))
'@ | python -

# R0. READ-ONLY: what the store holds before
$readback = @'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
q = "FROM metrics WHERE project='OriginTrail' AND metric=? AND substr(date,1,10) BETWEEN ? AND ?"
for m in ("trac_publish_fees_tokens", "fees_usd", "revenue_usd"):
    n, s = c.execute("SELECT COUNT(*), SUM(value) " + q, (m, "2026-07-16", "2026-11-01")).fetchone()
    pub = c.execute("SELECT COUNT(*) " + q + " AND source LIKE 'othub:published%'", (m, "2026-07-16", "2026-11-01")).fetchone()[0]
    print(f"{m} 2026-07-16..11-01: rows {n} | sum {round(s or 0, 6)} | othub-published rows {pub}")
m = "trac_pca_schedule_tokens"
n, lo, hi = c.execute("SELECT COUNT(*), MIN(substr(date,1,10)), MAX(substr(date,1,10)) " + q, (m, "2026-07-08", "2026-12-04")).fetchone()
part = c.execute("SELECT COUNT(*) " + q + " AND source LIKE '%:PARTIAL%'", (m, "2026-07-08", "2026-12-04")).fetchone()[0]
v1115 = c.execute("SELECT value " + q, (m, "2026-11-15", "2026-11-15")).fetchone()
q0 = c.execute("SELECT SUM(value) " + q, (m, "2026-07-16", "2026-10-13")).fetchone()[0]
print(f"{m} 2026-07-08..12-04: rows {n} {lo}..{hi} | PARTIAL {part} | 2026-11-15 {round(v1115[0], 2) if v1115 else None} | "
      f"Q0 2026-07-16..10-13 {round(q0 or 0, 2)}")
'@
$readback | python -

# W1. A STORE WRITE: the direct publishing fees of 2026-07-16..11-01 (stops if any of those days is already held)
if (Test-Path logs\store.lock) { "STOP: logs\store.lock appeared - nothing written"; return }
$w1 = @'
import json, sqlite3, sys
import pandas as pd
import store, storelock
wait = float(sys.argv[sys.argv.index("--wait") + 1])
d = json.load(open("fixtures/r44_ot_direct_fees.json", encoding="utf-8"))
rows = [dict(r, project="OriginTrail") for r in d["projects"]["OriginTrail"]["metrics"]
        if r["source"].startswith("othub:published")]
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
held = c.execute("SELECT COUNT(*) FROM metrics WHERE project='OriginTrail' AND metric IN "
                 "('trac_publish_fees_tokens','fees_usd','revenue_usd') AND substr(date,1,10) BETWEEN "
                 "'2026-07-16' AND '2026-11-01'").fetchone()[0]
c.close()
if held:
    print(f"STOP: the store already holds {held} row(s) of these series on 2026-07-16..11-01 - nothing written")
    sys.exit(3)
try:
    with storelock.hold("R44 OT4 W1: OriginTrail direct fees 2026-07-16..11-01", wait_min=wait):
        n = store.Store().upsert(pd.DataFrame(rows))
except storelock.StoreHeld as e:
    print(e.code)
    sys.exit(76)
print("W1 upserted", n, "row(s)")
'@
$out = $w1 | python - --wait 60 2>&1
$out
if (($out -join "`n") -match "STORE LOCKED|STOP:|Traceback") { "STOP: W1 did not write - paste the lines above back"; return }

# R1. READ-ONLY: the store after W1
$readback | python -

# W2. A STORE WRITE: the conviction schedule of 2026-07-08..12-04, Base and Gnosis
if (Test-Path logs\store.lock) { "STOP: logs\store.lock appeared - W2 not written"; return }
$w2 = @'
import json, sys
import pandas as pd
import store, storelock
wait = float(sys.argv[sys.argv.index("--wait") + 1])
p = json.load(open("fixtures/real_origintrail.json", encoding="utf-8"))
rows = [dict(r, project="OriginTrail") for r in p["metrics"] if r["metric"] == "trac_pca_schedule_tokens"]
if len(rows) != 150 or any(":PARTIAL" in r["source"] for r in rows):
    print("STOP: the dump's schedule rows are not the 150 full rows - nothing written")
    sys.exit(3)
try:
    with storelock.hold("R44 OT4 W2: OriginTrail conviction schedule 2026-07-08..12-04", wait_min=wait):
        n = store.Store().upsert(pd.DataFrame(rows))
except storelock.StoreHeld as e:
    print(e.code)
    sys.exit(76)
print("W2 upserted", n, "row(s)")
'@
$out = $w2 | python - --wait 60 2>&1
$out
if (($out -join "`n") -match "STORE LOCKED|STOP:|Traceback") { "STOP: W2 did not write - paste the lines above back"; return }

# R2. READ-ONLY: the store after W2
$readback | python -
}
```

## What each step should print

- **S0.** `store free (no logs\store.lock)`. If it shows `LOCK HELD`, the block stops. Wait for that run to finish.
- **C0.** Three lines:
  - `lane OT4: ('fixtures/r44_ot_direct_fees.json',) | fill rows 327 2026-07-16 .. 2026-11-01`. If it prints `None`,
    the lane is not merged yet: stop.
  - `fill TRAC 307.699107 | fees_usd 89.9753`.
  - `schedule rows 150 2026-07-08 .. 2026-12-04 | PARTIAL 0`.
- **R0 (before).** Four lines.
  - The three fee series read `rows 0 | sum 0 | othub-published rows 0`. If any shows rows, W1 will stop by itself.
    Paste it back.
  - The schedule line shows what the daily runs stored: Gnosis-only rows from about 2026-11-02, all PARTIAL, with
    `2026-11-15 11390.68` and `Q0 ... 0`. The exact count depends on your store.
- **W1.** `W1 upserted 327 row(s)`. `STORE LOCKED` or `STOP:` means nothing was written: the block stops.
- **R1 (after W1).**
  - `trac_publish_fees_tokens 2026-07-16..11-01: rows 109 | sum 307.699107 | othub-published rows 109`.
  - `fees_usd ...: rows 109 | sum 89.975325 | othub-published rows 109`. `revenue_usd` the same.
  - The schedule line as in R0.
- **W2.** `W2 upserted 150 row(s)`. The store's Gnosis-only PARTIAL rows of 2026-11-02..12-04 are replaced by the full
  rows. It is the same measuring point.
- **R2 (after W2).**
  - The three fee lines as in R1.
  - `trac_pca_schedule_tokens 2026-07-08..12-04: rows 150 2026-07-08..2026-12-04 | PARTIAL 0 | 2026-11-15 15507.43 |
    Q0 2026-07-16..10-13 541505.48`.

## After the block

- Paste S0 to R2 back.
- The next `token_metrics.py --no-fetch` build reads the filled days. The workbook's 90-day window reaches back to
  2026-09-09, so its revenue lines no longer mark those days PARTIAL.
- From the next daily run, the last 30 days of the schedule read Gnosis only again (see "After it runs" above).
- Kill any process by its PID only.
