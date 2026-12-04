# R42d laptop block — the fee legs (lane FL, steps FL1 to FL7)

These are the FL steps only. The coordinator puts them into the round's single PowerShell 5.1 block, after the check that no scheduled run holds the store. Run them from the repo root on `claude/post-freeze` once lane FL's part (A) has landed. Part (A) is fetch only: the three DefiLlama component slugs and the five series they store. Nothing is summed until part (B) lands together with the append (route B, Jake 2026-12-04). If a line prints something other than what is listed under the block, stop and paste it back.

**No frozen dump is re-dumped here.** NEAR, Hyperliquid and Uniswap are frozen, and their dumps are the 2026-10-13 vintage. FL6 exports only the five new series, cut to each frozen dump's own date range, into a new file, `fixtures/r42d_fee_legs.json`. The file is in the append-file format of lane BO's loader (`tests/real_dump.with_appends`, docs/r42d_lane_bo.md). Next round, the whole append step is adding it to `config.FIXTURE_APPENDS` for the three projects, together with part (B). Ethereum is not in these steps: its blob fees stay a named gap.

FL3 carries `--wait 60`. If it still prints STORE LOCKED, stop. Do not export or commit.

```powershell
# FL1. READ-ONLY: the five component series are not stored yet
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for p, m in (("Near", "near_perps_fees_usd"), ("Near", "near_perps_revenue_usd"),
             ("Hyperliquid", "hyperevm_gas_fees_usd"), ("Hyperliquid", "hyperevm_gas_burned_usd"),
             ("Uniswap", "unichain_fees_usd")):
    print(p, m, c.execute("SELECT COUNT(*), MIN(substr(date,1,10)), MAX(substr(date,1,10)) FROM metrics "
                          "WHERE project=? AND metric=?", (p, m)).fetchone())
'@ | python -

# FL2. READ-ONLY: part (A) is in the config — the component slugs, and nothing summed yet
python -c "import config as c; [print(p, [s['slug'] + ':' + s['metric'] for s in c.PROJECT_BY_NAME[p].get('defillama_component_slugs') or ()], c.FEES_TOTAL.get(p)) for p in ('Near', 'Hyperliquid', 'Uniswap')]"

# FL3. THE RUN: the three projects only. The first read of each component series stores 455 days of history.
python token_metrics.py --project Near --project Hyperliquid --project Uniswap --wait 60 2>&1 | Tee-Object logs\r42d_fee_legs_run.txt | Select-Object -Last 15

# FL4. READ-ONLY: what the run stored, and the run-log lines of the components
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
legs = (("Near", "near_perps_fees_usd"), ("Near", "near_perps_revenue_usd"),
        ("Hyperliquid", "hyperevm_gas_fees_usd"), ("Hyperliquid", "hyperevm_gas_burned_usd"),
        ("Uniswap", "unichain_fees_usd"))
for p, m in legs:
    print(p, m, c.execute("SELECT COUNT(*), MIN(substr(date,1,10)), MAX(substr(date,1,10)), MIN(source) FROM metrics "
                          "WHERE project=? AND metric=?", (p, m)).fetchone())
    print("   90 days to 2026-12-02:", c.execute(
        "SELECT COUNT(*), ROUND(SUM(value)) FROM metrics WHERE project=? AND metric=? "
        "AND substr(date,1,10) BETWEEN '2026-09-04' AND '2026-12-02'", (p, m)).fetchone())
for r in c.execute("SELECT ts, project, status, substr(message,1,140) FROM run_log WHERE message LIKE '%near-perps%' "
                   "OR message LIKE '%hyperliquid-l1%' OR message LIKE '%unichain:%' ORDER BY ts DESC LIMIT 10"):
    print(r)
'@ | python -

# FL5. READ-ONLY: the five legs' rows on the workbook's Data tab (the fee lines themselves are unchanged until part B)
@'
import openpyxl
wb = openpyxl.load_workbook("token_metrics_audit.xlsx", read_only=True)
want = ("Near|near_perps_fees_usd", "Near|near_perps_revenue_usd", "Hyperliquid|hyperevm_gas_fees_usd",
        "Hyperliquid|hyperevm_gas_burned_usd", "Uniswap|unichain_fees_usd", "Near|fees_total_usd")
for row in wb["Data"].iter_rows(values_only=True):
    if row[0] in want:
        print(row[0], "| Q0", row[11], "| source", str(row[6])[:60])
'@ | python -

# FL6. THE COMPONENT EXPORT, IN THE APPEND-FILE FORMAT (docs/r42d_lane_bo.md): one section per frozen dump, with its
# own asof and dumped_at; the five series' rows from the dump's first day (as-of - meta.days) to the last day the
# dump's own fees_usd holds; new series only, nothing replaced. fixtures\real_near.json, real_hyperliquid.json and real_uniswap.json
# are only read.
@'
import json, sqlite3, datetime as dt
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
legs = {"Near": ("near_perps_fees_usd", "near_perps_revenue_usd"),
        "Hyperliquid": ("hyperevm_gas_fees_usd", "hyperevm_gas_burned_usd"),
        "Uniswap": ("unichain_fees_usd",)}
out = {"meta": {"kind": "fixture_append", "lane": "R42d lane FL", "made_on": str(dt.date.today()),
                "made_from": "Jake's metrics.db after the R42d FL3 run: the DefiLlama component series near-perps, "
                             "hyperliquid-l1 and unichain (config defillama_component_slugs), verbatim",
                "why": "Jake 2026-12-04 (R42d route B): the new fee legs land on the frozen 2026-10-13 dumps through an "
                       "append file cut to each dump's range; new series only, nothing replaced"},
       "projects": {}}
for p, ms in legs.items():
    meta = json.load(open("fixtures/real_" + p.lower() + ".json", encoding="utf-8"))["meta"]
    asof = str(meta["asof"])[:10]
    lo = str(dt.date.fromisoformat(asof) - dt.timedelta(days=int(meta["days"])))
    # the last day the dump's OWN fees series holds (its last complete day): 2026-10-12 for NEAR and Uniswap, 2026-10-13
    # for Hyperliquid (its dump was refreshed from a later export, so its as-of day is complete) — a leg that stopped a
    # day before the line's base leg would drop that day from the summed line
    hi = max(r["date"][:10] for r in json.load(open("fixtures/real_" + p.lower() + ".json", encoding="utf-8"))["metrics"]
             if r["metric"] == "fees_usd")
    rows = [dict(zip(("date", "metric", "value", "source", "tier", "fetched_at"), r)) for r in c.execute(
        "SELECT substr(date,1,10), metric, value, source, tier, fetched_at FROM metrics WHERE project=? AND metric IN "
        "(%s) AND substr(date,1,10) BETWEEN ? AND ? ORDER BY metric, date" % ",".join("?" * len(ms)), (p, *ms, lo, hi))]
    out["projects"][p] = {"cut": {"from": lo, "to": hi, "why": "the frozen dump's range (as-of - meta.days) to the last "
                                  "day its own fees_usd holds"},
                          "dump": {"asof": meta["asof"], "dumped_at": meta["dumped_at"]}, "metrics": rows}
    print(p, lo, hi, {m: sum(1 for r in rows if r["metric"] == m) for m in ms})
open("fixtures/r42d_fee_legs.json", "w", encoding="utf-8").write(json.dumps(out, indent=1) + "\n")
'@ | python -

# FL7. READ-ONLY: the loader accepts the file on each frozen dump (a dry run in memory: config.py is not edited), the
# Q0 sums, and the frozen dumps untouched; then commit and push the export
@'
import json, sys
sys.path.insert(0, "tests")
import config, real_dump
config.FIXTURE_APPENDS = {**config.FIXTURE_APPENDS,
                          **{p: ("fixtures/r42d_fee_legs.json",) for p in ("Near", "Hyperliquid", "Uniswap")}}
for p in ("Near", "Hyperliquid", "Uniswap"):
    pl = real_dump.with_appends(json.load(open("fixtures/real_" + p.lower() + ".json", encoding="utf-8")))
    q0 = sum(r["value"] for r in pl["metrics"] if r["metric"] in ("near_perps_fees_usd", "hyperevm_gas_fees_usd",
                                                                  "unichain_fees_usd") and r["date"][:10] >= "2026-07-16")
    print(p, pl["meta"]["appends_applied"], round(q0))
'@ | python -
git status --short fixtures
git add fixtures/r42d_fee_legs.json
git commit -m "R42d: the new fee legs' rows for the frozen dumps (near-perps, hyperliquid-l1, unichain), cut to each dump's range; frozen dumps untouched" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01QjjkAGRRivLFCp5XzjAxYs"
git push origin claude/post-freeze
```

## What each step should print

- **FL1.** Five lines, each `(0, None, None)`. If one already shows rows, paste it back.
- **FL2.** Three lines. Each lists the project's component slugs, then its `FEES_TOTAL`, which part (A) leaves unchanged.
  - Near: `near-intents:intents_revenue_usd`, `near-intents:intents_fees_usd`, `near-perps:near_perps_revenue_usd`, `near-perps:near_perps_fees_usd`, then `('fees_usd', 'intents_fees_usd')`.
  - Hyperliquid: `hyperliquid-l1:hyperevm_gas_burned_usd`, `hyperliquid-l1:hyperevm_gas_fees_usd`, then `None`.
  - Uniswap: `unichain:unichain_fees_usd`, then `None`.
- **FL3.** The run's usual closing lines, with no traceback and no STORE LOCKED.
- **FL4.** Five pairs of lines, then up to ten run-log lines.
  - `near_perps_fees_usd` and `near_perps_revenue_usd`: about 180 rows from 2026-06-08, source `defillama:near-perps`. 90 days: 90 rows, about 280,000 each. DefiLlama read on 2026-12-04 gave $280,116.
  - `hyperevm_gas_fees_usd` and `hyperevm_gas_burned_usd`: about 455 rows from about 2025-09-05, source `defillama:hyperliquid-l1`. 90 days: about 2,250,000 each ($2,249,288).
  - `unichain_fees_usd`: about 455 rows, source `defillama:unichain`. 90 days: about 30,000 ($30,251).
  - The run-log lines read `ok`, for example `near_perps_fees_usd = near-perps:dailyFees`. A line with `REFUSED ... day(s) where ... < ...` is the partial-day guard. Paste it back.
- **FL5.** Six lines.
  - Each of the five legs has a Q0 near its FL4 90-day sum.
  - `Near|fees_total_usd` Q0 is gas + Intents, as before: part (A) sums nothing.
- **FL6.** Three lines.
  - `Near 2025-09-08 2026-10-12 {'near_perps_fees_usd': 127, 'near_perps_revenue_usd': 127}` (the series starts on 2026-06-08).
  - `Hyperliquid 2025-09-08 2026-10-13 {'hyperevm_gas_fees_usd': 401, 'hyperevm_gas_burned_usd': 401}`. Its dump's `fees_usd` holds 2026-10-13, because it was refreshed from a later export.
  - `Uniswap 2025-09-08 2026-10-12 {'unichain_fees_usd': 400}`.
  - A count short of these means the store's history does not reach the dump's first day (the first read stores 455 days). Paste it back.
- **FL7.** Three lines, then `git status`.
  - Each line shows the project, `[{'file': 'fixtures/r42d_fee_legs.json', 'applied': True, 'added': {...}, 'replaced': {}}]`, and the Q0 sum of its fee leg.
  - The sums run from 2026-07-16 to each file's last day. Expect about 106,761 for Near, about 2,721,384 for Hyperliquid (to 2026-10-13) and about 30,621 for Uniswap (DefiLlama read on 2026-12-04; the store's rows may differ by DefiLlama's restatements).
  - An `AppendRefused` traceback means the file breaks a loader rule. Do not commit; paste it back.
  - `git status --short fixtures` shows only `?? fixtures/r42d_fee_legs.json`. If it lists any `fixtures/real_*.json`, stop: a frozen dump was changed.
