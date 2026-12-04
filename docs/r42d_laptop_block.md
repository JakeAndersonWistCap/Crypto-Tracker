# R42d laptop block

Run this in PowerShell 5.1 from the repo root, in order. It is one block with four parts:

1. **S0:** a check that no scheduled run holds the store.
2. **OT1 to OT3:** the OriginTrail catch-up and re-dump, which OriginTrail freezes on.
3. **PH1 to PH3:** Plume's deposits history and its re-dump.
4. **FL1 to FL7:** the fee-legs fetch and the export for the frozen dumps (route B).

If a line prints something other than what is listed below, stop and paste it back.

Every write step carries `--wait 60`. If a write step still prints STORE LOCKED, stop: don't dump or commit, because the dump would be taken without the fill.

No frozen dump is re-dumped. `exempt_dump.py` now refuses a frozen project.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze
New-Item -ItemType Directory -Force logs | Out-Null

# S0. READ-ONLY: no scheduled run holds the store. Prints the lock holder if one does; then the scheduled task's state.
if (Test-Path logs\store.lock) { "LOCK HELD:"; Get-Content logs\store.lock } else { "store free (no logs\store.lock)" }
Get-ScheduledTask | Where-Object { $_.TaskName -like "*daily*" -or $_.TaskName -like "*token*" } | Select-Object TaskName, State | Format-Table -AutoSize

# ---- ORIGINTRAIL: the circulating catch-up, then the re-dump it freezes on ----
# OT1. THE CATCH-UP: 90 days covers the 23 days still missing (2026-09-13, 2026-09-19..10-11)
python token_metrics.py --catch-up --project OriginTrail --catch-up-days 90 --wait 60 2>&1 | Tee-Object logs\r42d_ot_catchup.txt | Select-String "CATCH-UP OriginTrail|STORE LOCKED|NOT FILLED|HOLE"

# OT2. READ-ONLY: no circulating day missing from 2026-07-15 to 10-26, and locked tokens unchanged
@'
import sqlite3, datetime as dt
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
have = {d for (d,) in c.execute("SELECT substr(date,1,10) FROM metrics WHERE project='OriginTrail' AND metric='circulating_supply'")}
d, miss = dt.date(2026, 7, 15), []
while d <= dt.date(2026, 10, 26):
    if d.isoformat() not in have:
        miss.append(d.isoformat())
    d += dt.timedelta(days=1)
print("circulating missing 2026-07-15..10-26:", len(miss), miss[:10])
print("locked_tokens", c.execute("SELECT COUNT(*), MIN(substr(date,1,10)), MAX(substr(date,1,10)) FROM metrics WHERE project='OriginTrail' AND metric='locked_tokens'").fetchone())
'@ | python -

# OT3. THE RE-DUMP (OriginTrail is not frozen), its check, commit and push
python dump_fixture.py --project OriginTrail
python exempt_dump.py --project OriginTrail
python -c "import json, datetime as dt; d=json.load(open('fixtures/real_origintrail.json', encoding='utf-8')); s={r['date'][:10] for r in d['metrics'] if r['metric']=='circulating_supply'}; miss=[(dt.date(2026,7,15)+dt.timedelta(days=i)).isoformat() for i in range(104) if (dt.date(2026,7,15)+dt.timedelta(days=i)).isoformat() not in s]; print(d['meta']['asof'], bool(d['meta'].get('asof_exempt')), 'circulating missing 07-15..10-26:', len(miss), 'locked', len({r['date'][:10] for r in d['metrics'] if r['metric']=='locked_tokens'}))"
git add fixtures/real_origintrail.json
git commit -m "R42d: OriginTrail re-dumped after the full circulating catch-up (as-of exempt, vintage run id)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01QjjkAGRRivLFCp5XzjAxYs"
git push origin claude/post-freeze

# ---- PLUME: the deposits history, then the re-dump ----
# PH1. THE DEPOSITS HISTORY: Plume's own vault API, keyless, robots checked. Plume's deposits pass only, no archive read.
python archive_backfill.py --run --project Plume --deposits-only --wait 60 2>&1 | Tee-Object logs\r42c_plume_deposits.txt

# PH2. READ-ONLY: what PH1 stored
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
q = "FROM metrics WHERE project='Plume' AND metric='vault_deposits_usd'"
print("all", c.execute("SELECT COUNT(*), MIN(substr(date,1,10)), MAX(substr(date,1,10)) " + q).fetchone())
for r in c.execute("SELECT source, COUNT(*), MIN(substr(date,1,10)), MAX(substr(date,1,10)) " + q + " GROUP BY source"):
    print("by source", r)
print("2026-10-13", c.execute("SELECT ROUND(value, 2), source " + q + " AND substr(date,1,10)='2026-10-13'").fetchone())
'@ | python -

# PH3. THE SECOND RE-DUMP, its check, commit and push
python dump_fixture.py --project Plume
python exempt_dump.py --project Plume
python -c "import json; p=json.load(open('fixtures/real_plume.json', encoding='utf-8')); m=sorted((r['date'][:10], r['value']) for r in p['metrics'] if r['metric']=='vault_deposits_usd'); print(p['meta']['asof'], bool(p['meta'].get('asof_exempt')), len(m), m[0][0], m[-1][0], [round(v, 2) for d, v in m if d=='2026-10-13'])"
git add fixtures/real_plume.json
git commit -m "R42d: Plume re-dumped live with the deposits history (api.nest.credit tvl-history)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01QjjkAGRRivLFCp5XzjAxYs"
git push origin claude/post-freeze

# ---- FEE LEGS (route B): fetch, then the export for the frozen dumps; no frozen dump is re-dumped ----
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

- **S0.** `store free (no logs\store.lock)`, then your daily task with State `Ready`. If it shows `LOCK HELD` or State `Running`, wait for that run to finish before going on. The write steps would otherwise wait up to 60 minutes.
- **OT1.** `CATCH-UP OriginTrail/circulating_supply: 23 day(s) filled (2026-09-13, 2026-09-19..10-11), 0 left`, give or take a day if a daily run filled one meanwhile. `STORE LOCKED`, `NOT FILLED` or `HOLE` means stop.
- **OT2.** `circulating missing 2026-07-15..10-26: 0 []`, then `locked_tokens (165, '2026-06-23', ...)` or more.
- **OT3.** The dump and exempt lines as before, then `2026-12-0x True circulating missing 07-15..10-26: 0 locked 165` or more. If `exempt_dump.py` prints REFUSED, don't commit; paste it back.
- **PH1.** Four lines, if PL2 and PH1 both run on 2026-12-04 UTC (PL2's snapshot is dated that day, so the history's window to 12-03 holds nothing yet; a later day moves every count and end date by a day each):
  - `Plume vault deposits Plume/vault_deposits_usd: 0 of 716 day(s) stored in 2024-12-18..2026-12-03; 716 day(s) to read — Σ tvl of the active vaults per UTC day, https://api.nest.credit/v1/vaults/tvl-history`.
  - `... 15 vault(s); same vault set: <today> history Σ <about 237,000,000> over 15 vault(s) vs stats totalTvl <the same> (0.0000% apart; tolerance 0.5%)`. A few thousandths of a percent is the API ticking between the two GETs.
  - `... 569 row(s) written over 569 day(s) (2025-05-14..2026-12-03) — source scrape:api.nest.credit:archive`. One fewer, with a hole in the range, for each day a snapshot already holds.
  - `NOT WRITTEN Plume/vault_deposits_usd: 147 day(s) (2024-12-18..2025-05-13) — outside the declared bound [10000000.0, 50000000000.0]`. Those are the days the vaults held under $10M. They are not stored, and the bound is not loosened.
  - Stop and paste it back on `NOT READ`, `not the snapshot's measuring point`, `REFUSED`, or any other `NOT WRITTEN` line. An `overlap <day>: stored snapshot ... vs history ...` line is information: the snapshot row stays as read.
- **PH2.** `all (570, '2025-05-14', '<today>')`. Two `by source` lines: `('scrape:api.nest.credit', 1, <PL2's day>, <PL2's day>)` and `('scrape:api.nest.credit:archive', 569, '2025-05-14', '2026-12-03')`. Then `2026-10-13 (190800550.3, 'scrape:api.nest.credit:archive')`.
- **PH3.** `wrote dumps\real_plume.json ...` and `... marked asof_exempt ...` as in PL6. The check prints `2026-12-04 True 401 2025-10-30 2026-12-04 [190800550.3]` if dumped on 2026-12-04: the dump keeps 400 days, so the deposits start 400 days before the dump (400 history rows plus the snapshot). The commit carries `fixtures/real_plume.json` only. If `exempt_dump.py` prints REFUSED, don't commit; paste it back. Detail: `docs/r42c_lane_ph.md`.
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

Kill any process by its PID only.
