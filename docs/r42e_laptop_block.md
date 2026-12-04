# R42e laptop block — Pendle V2 fees for 2025-09-08..2025-10-29

Jake's decision 1 (2026-12-04): "Pendle V2 re-read for 2025-09-08..2025-10-29: YES … store-lock check first, --wait 60 on writes, into the same append file, so the three Q-3 cells get their values back."

Run this in PowerShell 5.1 from the repo root, in order, after lane PE (R42e) is merged into `claude/post-freeze`. If a line prints something other than what is listed below, stop and paste it back.

**What it does.** The frozen Pendle dump (2026-10-13) holds 52 parent fee days, 2025-09-08..2025-10-29, that the append file has no V2 row for. Your store should already hold them: since D5-0, every run keeps every day DefiLlama returns for `fees_usd_defillama` (`pendle-v2`, history from 2023-07-07), and the D3-5 re-read of 2026-10-27 stored `fees_usd` from the same child. Your 12-04 dump started on 2025-10-30 only because a dump keeps 400 days. So the block normally just exports. Only if the store lacks them does PE2 run Pendle once (an existing command, no new reader), which stores the whole `pendle-v2` history.

The rows go into `fixtures/append_pendle.json`, in Pendle's section, as more `fees_usd` rows. Nothing else changes: the file already declares the `fees_usd` replacement (`config.FIXTURE_APPEND_REPLACES`). The loader requires every row to lie inside the dump's range, 2025-09-08..2026-10-13, and these do. No `fixtures/real_*.json` is touched.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze
New-Item -ItemType Directory -Force logs | Out-Null

# S0. READ-ONLY: no scheduled run holds the store. Prints the lock holder if one does; then the scheduled task's state.
if (Test-Path logs\store.lock) { "LOCK HELD:"; Get-Content logs\store.lock } else { "store free (no logs\store.lock)" }
Get-ScheduledTask | Where-Object { $_.TaskName -like "*daily*" -or $_.TaskName -like "*token*" } | Select-Object TaskName, State | Format-Table -AutoSize

# PE1. READ-ONLY: does the store hold Pendle's V2 fees for the 52 days? Exit code 3 = neither series holds all 52.
@'
import sqlite3, sys
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
full = 0
got = {}
for m in ("fees_usd", "fees_usd_defillama"):
    rows = c.execute("SELECT substr(date,1,10), value, source, fetched_at FROM metrics WHERE project='Pendle' AND metric=? "
                     "AND source='defillama' AND substr(date,1,10) BETWEEN '2025-09-08' AND '2025-10-29'", (m,)).fetchall()
    got[m] = {d: v for d, v, s, f in rows}
    fa = sorted(str(f)[:10] for d, v, s, f in rows)
    print(m, "days", len(got[m]), "of 52, sum", round(sum(got[m].values())), "read", fa[0] if fa else None, "..", fa[-1] if fa else None)
    full = full or len(got[m]) == 52
both = set(got["fees_usd"]) & set(got["fees_usd_defillama"])
print("days both hold", len(both), "worst |difference|", max((abs(got["fees_usd"][d] - got["fees_usd_defillama"][d]) for d in both), default=None))
sys.exit(0 if full else 3)
'@ | python -
$pe1 = $LASTEXITCODE

# PE2. ONLY IF PE1 EXITED 3: one Pendle run stores the whole pendle-v2 history (fetch.base.window keeps every day the
# DefiLlama fee family returns, D5-0). Then PE1 again.
if ($pe1 -eq 3) {
  python token_metrics.py --project Pendle --wait 60 2>&1 | Tee-Object logs\r42e_pendle_run.txt | Select-Object -Last 15
  "PE2 ran: run PE1 again before PE3"
} else { "PE2 not needed: the store holds the 52 days" }

# PE3. THE EXPORT into fixtures\append_pendle.json, Pendle's section: the 52 days' V2 rows, verbatim (fees_usd, the D3-5
# re-read, as the file's other rows; fees_usd_defillama only where fees_usd lacks the 52). Checked against the frozen dump
# before anything is written: parent - V2 - Boros = 0 on every day (DefiLlama serves no Boros on 2025-10-17 / 10-18,
# where the parent is the V2 child). fixtures\real_pendle.json is only read.
@'
import json, sqlite3, datetime as dt
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
path = "fixtures/append_pendle.json"
doc = json.load(open(path, encoding="utf-8"))
sec = doc["projects"]["Pendle"]
frozen = json.load(open("fixtures/real_pendle.json", encoding="utf-8"))
assert sec["dump"] == {"asof": frozen["meta"]["asof"], "dumped_at": frozen["meta"]["dumped_at"]}, "file not cut to this dump"
par = {r["date"][:10]: r["value"] for r in frozen["metrics"] if r["metric"] == "fees_usd"}
bor = {r["date"][:10]: r["value"] for r in frozen["metrics"] if r["metric"] == "boros_fees_usd"}
days = sorted(d for d in par if "2025-09-08" <= d <= "2025-10-29")
have = {r["date"][:10] for r in sec["metrics"] if r["metric"] == "fees_usd"}
assert len(days) == 52 and not (set(days) & have), ("already appended?", len(days), sorted(set(days) & have)[:3])
pick = None
for m in ("fees_usd", "fees_usd_defillama"):
    rows = {d: (v, s, t, f) for d, v, s, t, f in c.execute(
        "SELECT substr(date,1,10), value, source, tier, fetched_at FROM metrics WHERE project='Pendle' AND metric=? "
        "AND source='defillama' AND substr(date,1,10) BETWEEN '2025-09-08' AND '2025-10-29'", (m,))}
    if set(days) <= set(rows):
        pick = (m, rows)
        break
if pick is None:
    raise SystemExit("NOT WRITTEN: the store does not hold the 52 days in fees_usd or fees_usd_defillama (run PE2, then PE1)")
m, rows = pick
worst = max(abs(par[d] - rows[d][0] - bor.get(d, 0.0)) for d in days)
no_boros = [d for d in days if d not in bor]
print("from", m, "| days", len(days), "| V2 sum", round(sum(rows[d][0] for d in days)),
      "| parent - V2 - Boros, worst day", worst, "| days with no Boros row", no_boros)
if worst > 0.5:
    raise SystemExit("NOT WRITTEN: CHECK FAILED - the V2 rows do not equal parent - Boros on every day (paste this back)")
new = [{"date": d, "metric": "fees_usd", "value": rows[d][0], "source": rows[d][1], "tier": rows[d][2],
        "fetched_at": rows[d][3]} for d in days]
sec["metrics"] = sorted(sec["metrics"] + new, key=lambda r: (r["metric"], r["date"]))
doc["meta"]["r42e"] = {
    "lane": "R42e lane PE (Jake 2026-12-04, decision 1: Pendle V2 re-read for 2025-09-08..2025-10-29)",
    "made_on": str(dt.date.today()),
    "made_from": "Jake's metrics.db: Pendle " + m + " (DefiLlama 'pendle-v2', source defillama), verbatim",
    "added": {"metric": "fees_usd", "days": 52, "from": days[0], "to": days[-1],
              "v2_sum": round(sum(r["value"] for r in new)),
              "parent_minus_v2_minus_boros_max_abs": worst, "no_boros_days": no_boros}}
open(path, "w", encoding="utf-8").write(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
print("written:", path, "fees_usd rows now", sum(1 for r in sec["metrics"] if r["metric"] == "fees_usd"))
'@ | python -

# PE4. READ-ONLY: the dry run of the loader on the frozen Pendle dump, and the Q-3 fees sum (2025-10-19..2026-01-16) of
# the line (V2 + Boros) against the parent it replaced
@'
import json, sys
sys.path.insert(0, "tests")
import real_dump
raw = json.load(open("fixtures/real_pendle.json", encoding="utf-8"))
pl = real_dump.with_appends(json.load(open("fixtures/real_pendle.json", encoding="utf-8")))
print(pl["meta"]["appends_applied"])
s = lambda rows, m: {r["date"][:10]: float(r["value"]) for r in rows if r["metric"] == m}
v2, bo, par = s(pl["metrics"], "fees_usd"), s(pl["metrics"], "boros_fees_usd"), s(raw["metrics"], "fees_usd")
q3 = [d for d in v2 if "2025-10-19" <= d <= "2026-01-16" and d in bo]
print("Q-3 line days", len(q3), "sum", round(sum(v2[d] + bo[d] for d in q3)), "| parent Q-3 days",
      sum(1 for d in par if "2025-10-19" <= d <= "2026-01-16"), "sum", round(sum(v for d, v in par.items() if "2025-10-19" <= d <= "2026-01-16")))
'@ | python -

# PE5. The frozen dumps untouched; the two test files of the append (skip this line if pytest is not installed); commit and push
git status --short fixtures
python -m pytest -p no:cacheprovider -q tests/test_r42d_appends.py tests/test_r42e_pendle.py
git add fixtures/append_pendle.json
git commit -m "R42e: Pendle V2 fees for 2025-09-08..10-29 appended (Jake's store, pendle-v2); Q-3's fee cells read a number again; frozen dumps untouched" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01QjjkAGRRivLFCp5XzjAxYs"
git push origin claude/post-freeze
```

## What each step should print

- **S0.** `store free (no logs\store.lock)`, then your daily task with State `Ready`. If it shows `LOCK HELD` or State `Running`, wait for that run to finish. PE2 would otherwise wait up to 60 minutes.
- **PE1.** Two lines and a check line:
  - `fees_usd days 52 of 52, sum 7056181 read 2026-10-27 .. 2026-10-27` (the D3-5 re-read), and/or
  - `fees_usd_defillama days 52 of 52, sum 7056181 read <your last run's day> .. <the same day>`.
  - `days both hold 52 worst |difference| 0.0`.
  - The sums are DefiLlama's `pendle-v2` dailyFees for the 52 days, read keyless here on 2026-12-04: **$7,056,181**. A different sum means DefiLlama restated those days; PE3 then checks them against the frozen parent.
  - If both lines show fewer than 52 days, PE2 runs.
- **PE2.** `PE2 not needed: the store holds the 52 days`. If it ran: the run's usual closing lines, no traceback, no STORE LOCKED, then `PE2 ran: run PE1 again before PE3`. Run PE1 again; it should now print 52 of 52 for `fees_usd_defillama`.
- **PE3.** Two lines:
  - `from fees_usd | days 52 | V2 sum 7056181 | parent - V2 - Boros, worst day 0.0 | days with no Boros row ['2025-10-17', '2025-10-18']`.
  - `written: fixtures/append_pendle.json fees_usd rows now 400`.
  - `NOT WRITTEN: ...` means nothing was written. Paste it back. `already appended?` means the rows are in the file already.
- **PE4.** Two lines:
  - `[{'file': 'fixtures/append_pendle.json', 'applied': True, 'added': {}, 'replaced': {'fees_usd': {'dump_rows': 400, 'file_rows': 400, 'dump_days_now_unknown': 0}}}]`.
  - `Q-3 line days 90 sum 6414252 | parent Q-3 days 90 sum 6414252`. The line and the parent are the same on every Q-3 day, so Fees Δ9m and the two fee trends read their frozen values again.
  - An `AppendRefused` traceback means the file breaks a loader rule. Don't commit; paste it back.
- **PE5.** `git status --short fixtures` shows only ` M fixtures/append_pendle.json`. If it lists any `fixtures/real_*.json`, stop: a frozen dump was changed. The tests print `15 passed`. Then the commit and the push.

Kill any process by its PID only.

## After the push (for the lead, not the laptop)

With the 52 rows in, Pendle's three Q-3 cells read their baseline values again (simulated in `docs/r42e_lane_pe.md` section 4: all three equal `tests/fixtures/frozen_pendle.json`). `project_freeze.undeclared` passes a cell that equals its baseline before it looks at any declaration, so the three R42d declarations in `FROZEN_MOVES["Pendle"]` need no step back for the gate. They stay as the record of the R42d interval.
