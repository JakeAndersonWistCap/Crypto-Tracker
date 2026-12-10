# R45e laptop block (lane F): the last day held of every headline series, against its cadence

Run this in Windows PowerShell 5.1 from the repo root, as one paste, after the R45e merge. It needs `config.cadence_state` from this lane.

Every step only reads. Nothing is written to the store, the caches or the logs. The store is opened read-only.

**What it prints.**

- S0 stops the block if a run holds the store.
- F1 prints, for every frozen project, each series behind its headline numbers. Those are the series `reader_labels._series_behind` lists: price, circulating supply, the two S13 revenue lines (or the headline revenue series where the lines are not split) and holder value. For each it prints the last day held from the audit file's Data tab, its cadence from `config.series_cadence`, the earliest last day that is current, and a flag. `ok` is current. `BEHIND` is behind its own cadence. `NONE` means no row is held. Part 2 prints the series of item 1. Part 3 prints one line per project.
- F2 prints the run-log lines that confirm the Aerodrome cause: the epoch tier's and the leaf tier's lines since 2026-12-03.
- F3 prints the state of NEAR's lockup read: the pin, how many lockups are read at it, and the last lines of the lockup logs.
- F4 prints Aethir's stored weekly revenue for the last five weeks.

The as-of is the day `token_metrics_audit.xlsx` was last written. A monthly series holding the previous calendar month is current. A weekly series holding its latest complete week is current. A retired or event-driven series is never behind.

```powershell
& {
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

# F1. READ-ONLY: every frozen project's headline series, last day held, cadence and flag
@'
import os, sys, sqlite3, datetime as dt
sys.path.insert(0, os.getcwd())
from types import SimpleNamespace
import openpyxl
import config
import reader_labels

audit = sys.argv[1] if len(sys.argv) > 1 else "token_metrics_audit.xlsx"
db = sys.argv[2] if len(sys.argv) > 2 else "metrics.db"
asof = (dt.date.fromisoformat(sys.argv[3]) if len(sys.argv) > 3
        else dt.date.fromtimestamp(os.path.getmtime(audit)))
print(f"audit file: {audit} (as-of used: {asof}); store: {db} (read-only)")

ws = openpyxl.load_workbook(audit, read_only=True)["Data"]
rows = ws.iter_rows(values_only=True)
ix = {str(h or "").strip(): i for i, h in enumerate(next(rows))}
data = {}
for r in rows:
    p, m = r[ix["Project"]], r[ix["Metric"]]
    if p and m:
        data[(str(p), str(m))] = (r[ix["Latest date"]], str(r[ix["Source (of latest point)"]] or ""))


def day(v):
    if v in (None, ""):
        return None
    try:
        return (v.date() if hasattr(v, "date") else dt.date.fromisoformat(str(v)[:10]))
    except ValueError:
        return None


con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)


def stored_last(p, m):
    r = con.execute("SELECT MAX(substr(date,1,10)) FROM metrics WHERE project=? AND metric=?", (p, m)).fetchone()
    return day(r[0]) if r else None


class BW:                                  # the reader's S13 series: the line's metric, or its same-days view
    @staticmethod
    def s13_metric(name, role):
        m = (config.revenue_split(name) or {}).get(role, {}).get("metric")
        held = m and (data.get((name, f"{m}_s13d")) or (None,))[0] not in (None, "")
        return f"{m}_s13d" if held else m


ctx = SimpleNamespace(config=config, bw=BW, p=lambda n: config.PROJECT_BY_NAME[n])


def line(p, m, last, src):
    st = config.cadence_state(p, m, last, asof)
    flag = "NONE" if last is None else "BEHIND" if st["behind"] else "ok"
    due = f"due >= {st['due']}" if st["due"] else "never due"
    return st, f"  {flag:6s} {m:44s} last {str(last or 'NOT HELD'):10s} {st['cadence']:20s} {due:18s} {src[:60]}"


print("\nPART 1. Every frozen project: the series behind its headline numbers (reader_labels._series_behind), the "
      "last day held (audit Data tab), its cadence (config.series_cadence) and whether it is behind it")
summary = []
for name in sorted(config.FROZEN_PROJECTS):
    print(f"\n{name}")
    behind, none, oldest = [], [], None
    for m in reader_labels._series_behind(ctx, name):
        last, src = data.get((name, m), (None, ""))
        last = day(last)
        if last is None and (name, m) not in data:
            last, src = stored_last(name, m), "(not on the Data tab; store)"
        st, txt = line(name, m, last, src)
        print(txt)
        if last is None:
            none.append(m)
        elif st["behind"]:
            behind.append(m)
        if last is not None:
            oldest = last if oldest is None or last < oldest else oldest
    summary.append((name, oldest, behind, none))

print("\nPART 2. The series of Jake's item 1 (2026-12-10), wherever they are held")
item1 = [("Aerodrome", m) for m in ("voter_rewards_onchain_usd", "voter_rewards_onchain_fees_usd",
                                     "voter_rewards_onchain_bribes_usd", "s13_fees_usd", "s13_revenue_usd",
                                     "s13_holder_revenue_usd", "holder_value_revenue_usd")]
item1 += [("Aerodrome", f"aero_leaf_fees_usd_{c}") for c in config.AERO_LEAF_CHAINS["chains"]]
item1 += [("Near", m) for m in ("near_lockup_locked_tokens", "near_lockup_unvested_tokens",
                                "near_lockup_locked_staked_tokens", "gross_burn_tokens_bigquery")]
item1 += [("Maple", m) for m in ("locked_tokens", "stsyrup_legacy_tokens", "issuer_mint_tokens", "revenue_usd")]
item1 += [("Aethir", m) for m in ("customer_revenue_usd", "compute_rewards_tokens", "compute_service_fee_tokens",
                                  "compute_hours_weekly", "customer_revenue_monthly_usd")]
item1 += [(p, m) for p in sorted(config.FROZEN_PROJECTS) for m in ("price_usd_llama", "price_usd_llama_at")]
for p, m in item1:
    last, src = data.get((p, m), (None, ""))
    last = day(last) or stored_last(p, m)
    if last is None and not src:
        continue
    print(f"{p:12s}" + line(p, m, last, src)[1])

print("\nPART 3. Updated, by project: the oldest last day held, and the series behind its cadence")
for name, oldest, behind, none in summary:
    print(f"  {name:13s} oldest {str(oldest):10s} " + ("current by cadence" if not behind else
                                                         "BEHIND: " + ", ".join(behind))
          + (f" | no rows: {', '.join(none)}" if none else ""))
'@ | python -

# F2. READ-ONLY: what the Aerodrome epoch and leaf tiers logged since 2026-12-03 (budget stops, chains left)
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
q = """SELECT substr(ts,1,16), source, status, substr(message,1,260) FROM run_log
       WHERE ts >= '2026-12-03' AND project='Aerodrome' AND source IN ('aero_v3_epoch','aero_leaf')
       AND (status <> 'ok' OR message LIKE '%elysium%' OR message LIKE '%budget%' OR message LIKE '%TIMED OUT%')
       ORDER BY ts"""
for r in c.execute(q):
    print(r)
'@ | python -

# F3. READ-ONLY: NEAR's lockup read - the pin in progress and the end of the lockup logs
@'
import json
from pathlib import Path
from fetch.logcache import LogCache
f = LogCache().root / "near-lockups-read.json"
if f.exists():
    c = json.loads(f.read_text())
    print("pin: block", c.get("height"), "| pinned", c.get("pinned_at"), "| lockups read there", len(c.get("results") or {}),
          "| complete", c.get("complete"), "| route", c.get("route"))
else:
    print("no lockup read in progress:", f)
'@ | python -
Get-ChildItem logs\near_lockups_*.log -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -Last 3 | ForEach-Object { "== " + $_.Name; Get-Content $_.FullName -Tail 4 }
Get-ChildItem logs\run_*.log | Where-Object { $_.Name -ge "run_2026-11-19.log" } | Sort-Object Name | ForEach-Object {
    $hit = Select-String -Path $_.FullName -Pattern "NEAR lockups" | Select-Object -Last 2
    if ($hit) { "== " + $_.Name; $hit | ForEach-Object { "   " + $_.Line } }
}

# F4. READ-ONLY: Aethir's stored weekly revenue, last five weeks (the week of 11-30 read 181,912 on the page on 12-10)
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for r in c.execute("""SELECT substr(date,1,10), value, substr(fetched_at,1,16) FROM metrics WHERE project='Aethir'
                      AND metric='customer_revenue_usd' ORDER BY date DESC LIMIT 5"""):
    print("Aethir customer_revenue_usd", r)
'@ | python -
}
```

**What to expect on your store.**

- F1, Aerodrome: `voter_rewards_onchain_*`, the `s13_*` lines and `aero_leaf_fees_usd_elysium` read BEHIND until a run after the merge reads the 12-03 epoch. The other six leaf chains read ok.
- F1 and Part 2, Near: the three `near_lockup_*` series read BEHIND (weekly read, last 2026-11-19) until the lockup read completes. `gross_burn_tokens_bigquery` reads BEHIND until the BigQuery reads resume after the R45c scope fix.
- Part 2, Maple: `locked_tokens` reads "retired 2026-10-07" and `issuer_mint_tokens` reads "event-driven". Neither is flagged.
- Part 2, `price_usd_llama` and `price_usd_llama_at` read "retired 2026-11-25" for every project. Neither is flagged.
- Part 2, Aethir: the weekly series read ok while they hold the week of 11-30 (Monday weeks) or 11-29 (Sunday weeks).
- F2 should show the leaf tier's "budget was spent with chain-epoch(s) still owed ... elysium" line on 12-10, and the epoch tier's budget lines.
- F3 shows how far the lockup read got at its pin. After the merge, a pin past 48 hours continues on the archival nodes for up to 7 days.

## Dry run here

Run against the shared baseline (`r45_baseline/audit.xlsx`, a read-only copy of `r45_baseline/metrics.db`), with the as-of set to 2026-10-13, the dumps' as-of:

```
python <F1 python saved to a scratch file> r45_baseline/audit.xlsx <read-only copy of r45_baseline/metrics.db> 2026-10-13
```

Part 3 printed:

```
  Aave          oldest 2026-12-01 current by cadence
  Aerodrome     oldest 2026-10-01 BEHIND: holder_value_revenue_usd
  Aethir        oldest 2026-10-05 current by cadence
  Chainlink     oldest 2026-10-12 current by cadence
  Ether.fi      oldest 2026-10-11 BEHIND: revenue_usd
  Ethereum      oldest 2026-10-13 current by cadence
  Fluid         oldest 2026-10-10 BEHIND: revenue_usd
  GEODNET       oldest 2026-10-13 current by cadence
  Hyperliquid   oldest 2026-10-13 current by cadence
  Maple         oldest 2026-08-31 BEHIND: holder_value_revenue_usd
  Morpho        oldest 2026-10-12 current by cadence
  Near          oldest 2026-10-12 current by cadence
  OriginTrail   oldest 2026-12-03 current by cadence
  Pendle        oldest 2026-09-21 current by cadence
  Plume         oldest 2026-10-13 current by cadence
  Pyth          oldest 2026-12-01 current by cadence
  Sky           oldest 2026-09-30 current by cadence
  Solana        oldest 2026-12-02 current by cadence
  Uniswap       oldest 2026-10-12 current by cadence
  World Mobile  oldest 2026-12-01 current by cadence | no rows: revenue_usd
```

- The dumps end on 2026-10-13. Some projects hold later days from the append fixtures, so their oldest day is after the as-of.
- Aerodrome's holder value ends 10-11 on the dump, one day short of a daily series.
- Ether.fi's and Fluid's DefiLlama revenue end 10-11 and 10-10 on the dump.
- Maple's holder value is monthly buybacks. Its last row on the dump is August, and September was due by 10-13.
- Sky's S13 revenue is monthly and holds September, so it is current.
- World Mobile holds no revenue series. That is lane A-FIX's finding.
- Part 2 on the dump shows Maple `locked_tokens` 10-07 "retired", `issuer_mint_tokens` 10-09 "event-driven", and the DefiLlama price series "retired", none flagged. The Aerodrome leaf and Near lockup rows are mostly not on the dump, which predates them.
