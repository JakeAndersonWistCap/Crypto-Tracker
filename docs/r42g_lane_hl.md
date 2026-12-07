# R42g lane HL: the blank Highlights tab (Jake, 2026-12-07)

Investigation only. No code, config, highlights, leaderboard, baseline or fixture is changed. No frozen cell moves.

## The short answer

- The floor is 5 cards. Today 4 render: C3, C6, C8, C9.
- Only C7 changed between 12-04 and 12-07. C1 did not cost the floor.
- C1 failed on 12-04 as well. Its rule is "key >= 1.0 and key > -1q > -2q > -3q". A key of 0.9405 is below 1.0.
- So on 12-04 the five were C3, C6, C7, C8, C9. Unblocking GEODNET at 0.9405 would not bring a fifth card back.
- Nothing that landed in 925bc58..46b0bf0 can lift another project's revenue growth above NEAR's 2.247.
- The one change that touches NEAR's own line (NEAR Perps) lifts NEAR's growth a little. It does not push it down.
- So the project that beats NEAR does so on the live store's numbers. The repo cannot name it. 11 of the 31 projects
  have no dump, and the 13 frozen dumps stop on 2026-10-13. Block C7 below names it and shows whether it is an artefact.
- GEODNET's "blocked" does not come from our recent code. None of the landed changes touches its key or its inputs.
  Block C1 below prints the reason from the cell and the input series that cause it.

## 1. What C7 measures

- `highlights.card_c7`: NEAR must have the strictly highest value in Summary's "Revenue growth, selected period"
  column, over every non-parked row (`Lookup.column`, `reader.parked_reason`). Text cells (n/a, lumpy) do not compete.
- The cell is `reader._period_formula_cell(..., config.revenue_headline_metric(name), "flow")` on Summary.
- The series is the headline revenue line. That is `revenue_total_usd` for NEAR, Hyperliquid and Pendle (REVENUE_TOTAL),
  and `revenue_usd` for every other project. It is protocol revenue. It is not S13 holder revenue or customer revenue.
- The windows are not quarters. They follow the selected period (Summary B2, 90D by default). The figure is the sum over
  the last 90 days to the series' last complete day, divided by the sum over the 90 days before, minus 1.
- It is not annualised. Every day of both windows must hold a row, else n/a. An earlier window of 0 reads n/a.
- A window carried by a few days reads "lumpy" (PR1B.10a). Maple's monthly series uses the month rule (PR3B.2).
- For a 12-07 build the windows are about 2026-09-08..12-06 against 2026-06-10..09-07.

## 2. What C1 measures and what blocks it

- `highlights.card_c1` reads GEODNET's A2 key ("Network economics: rev ÷ emissions") and its -1q, -2q, -3q cells.
- The audit key is `build_workbook._rev_emissions_value_day`. It is customer revenue $ ÷ emissions $ per covered day
  over Q0. Emissions $ is each day's emissions × that day's price (`emissions_day_priced_usd`).
- GEODNET's legs are `customer_revenue_usd` (= DefiLlama `fees_usd`), `emissions_tokens` (= `pool_release_tokens`, the
  `balance_flow` Polygon archive read of the mining wallets) and `price_usd` (CoinGecko).
- The reader writes "blocked" when the audit text starts with BLOCKED (`reader.code_of`). For this cell that is
  `_coverage_guard`. It blocks in two cases:
  - a leg covers fewer than 7 days of Q0;
  - a leg's covered days differ from customer revenue's by more than 9 (a tenth of 90).
- A leg's covered days run to its own last row (PR1.S1). So a leg that stops while the others carry on blocks the key
  once it is about 10 days behind. A number on 12-04 and blocked on 12-07 fits a leg whose last row is around
  2026-11-25..27. A view that cannot form (a `BLOCKED — no rows stored` view block) would also read blocked.
- `balance_flow` is the most likely leg to stop. A run fills missing days from archive reads inside a 60-second budget.
  An archive refusal, a budget stop or an "external outflow below zero" refusal stores nothing for that run.
  The `derived` line then says "emissions_tokens: it IS pool_release_tokens, which produced nothing this run".
- Our changes: FL part B touched NEAR, Hyperliquid and Uniswap only. FF touched the float (OriginTrail, Plume) and
  Plume's Coinbase price. PE touched Pendle. GF touched coverage_audit. The per-dump gap and review changes act on the
  fixture build only. None reaches GEODNET's key. If a leg stopped, the remedy is a fetch on the laptop, not code.

## 3. Each landed change against C7's measure

Computed from the dumps with `aggregate()` at each dump's own as-of, the way the Summary cell computes it
(`reader.revenue_growth`, 90 days).

| Change | Project | Growth with the change | Without it | Artefact? |
|---|---|---|---|---|
| FL B: NEAR Perps in revenue (REVENUE_LEG_FROM 2026-06-08) | NEAR, fixture 10-13 | 1.4091 | 1.3544 | No. Both live windows start after 06-08, so no day is zero-filled. Perps grew from June to September, which lifts NEAR slightly. |
| FL B: HyperEVM gas burn in revenue | Hyperliquid, fixture 10-13 | 0.2361 | 0.2370 | No. Held since 2025-02-22; both windows full. |
| FL B: Unichain | Uniswap | unchanged | 1.2788 at 10-13 | No. Unichain went into the fees line only. |
| PE: Pendle revenue = V2 + Boros | Pendle, 12-04 dump 2b40a51 | -0.2581 | V2 alone -0.2870 | No. See below. |
| FF: float, Coinbase PLUME-USD | Plume, 12-07 dump 46b0bf0 | 0.2767 | same | No revenue input changed. Plume's vault yield is in fees only. |

The fixture build at 10-13 shows no move for NEAR, Hyperliquid or Uniswap from these changes at the live windows,
because the appended legs end on 2026-10-13. The 10-13 figures above are the same comparison at the fixture's windows.

Pendle in detail:
- The 12-04 dump was taken at 12:07 UTC, before PE landed. It holds no `boros_revenue_usd`. On it the line reads
  "BLOCKED — no rows stored for boros_revenue_usd", so Pendle had no number.
- I simulated the leg as 0.999 × Boros fees (the 2026-12-04 read: Boros revenue is about 0.999 of its fees). This is a
  simulation only.
- The live line is V2 + Boros on every day of both windows. Cur 1,563,229 = V2 1,421,749 + Boros 141,480. Prev
  2,107,153 = V2 1,994,130 + Boros 113,024. Growth is -0.258. A scratch reader build at 12-04 reads the same in the cell.
- REVENUE_LEG_INSIDE does not split the windows on the live path. Every stored `revenue_usd` row was read on
  2026-10-27, not before it. The D4-5 epoch view also replaces `revenue_usd` before the summing runs. Its rows carry no
  read time, so `_leg_inside_days` finds no day. Every day's source reads `revenue_usd+boros_revenue_usd`.
- On the frozen 10-13 fixture every day is inside (the parent read). That is one basis as well: -0.5389.
- A late first Boros read would leave days missing, not zeros. `_revenue_total_views` forms a day only where every leg
  holds a row. Pendle would then read n/a, never an inflated growth.

The other figures the repo can compute (live-vintage dumps at their own as-of, then the 10-13 fixtures):

| Project | As-of | Growth |
|---|---|---|
| Pyth | 12-02 | 1.2597 |
| Plume | 12-07 | 0.2767 |
| Solana | 12-03 | 0.2131 |
| Aave | 12-02 | 0.1936 |
| OriginTrail | 12-04 | n/a (series from 2026-11-02) |
| World Mobile | 12-02 | n/a (revenue blocked, pending) |
| NEAR | 10-13 | 1.4091 |
| Uniswap | 10-13 | 1.2788 |
| Aerodrome | 10-13 | 0.5431 |
| Hyperliquid | 10-13 | 0.2361 |
| Ether.fi | 10-13 | 0.0508 |
| GEODNET | 10-13 | 0.0415 |
| Sky, Chainlink, Fluid | 10-13 | -0.024, -0.034, -0.048 |
| Ethereum, Pendle | 10-13 | -0.347, -0.539 |
| Morpho | 10-13 | n/a (0 ÷ 0, fee switch off) |
| Maple | 10-13 | monthly rule, not computed here |
| Aethir | 10-13 | n/a (history too short) |

No dump: Bitcoin, Tron, Canton, Injective, Zcash, peaq, Render, Bittensor, Venice AI, Virtuals, PancakeSwap.
The beater is one of these, or a project whose live figure moved after its dump.

One path to watch is Uniswap's TokenJar takeover (PR1C.2, `_tokenjar_revenue_views`). Its test runs on the data. Once
the jars hold a full Q0 window, `revenue_usd` becomes DefiLlama's rows before the first jar day and the jar rows after.
If the first jar day falls inside the 180 days, the two windows sit on different measuring points. Nothing in
925bc58..46b0bf0 touched this. Block C7 prints the jar rows and the revenue cell's note, so it shows if that happened.
The Summary growth cell does not read COMPARISON_BASIS today. If the laptop shows a handover between the windows, that
is the fix to discuss. I have not made it, because it is not shown to be the cause.

## 4. Laptop lines (read-only)

Run in PowerShell 5.1 from the repo root, on `claude/post-freeze`. Both blocks only read `metrics.db` (`mode=ro`) and
`token_metrics.xlsx`. Neither saves anything. The workbook is evaluated with the same `highlights.Lookup` the build
uses. Close the workbook in Excel first. Both blocks were run here on scratch builds (Pendle and Plume at 12-04,
GEODNET at 10-13) and printed as described.

```powershell
$env:PYTHONIOENCODING = "utf-8"
```

### C7. Who beats NEAR, and is it real

```powershell
@'
import os, sqlite3, sys
from datetime import date, timedelta
import openpyxl
sys.path.insert(0, os.getcwd())
import config, highlights, reader
RD = os.environ.get("HL_READER", "token_metrics.xlsx")
DB = os.environ.get("HL_DB", "metrics.db")
wb = openpyxl.load_workbook(RD)                       # read only: never saved
L = highlights.Lookup(wb)
H = "Revenue growth, selected period"
print("selected period (Summary B2):", wb[reader.SUMMARY]["B2"].value)
g = L.column(reader.SUMMARY, H)
num = {n: v for n, v in g.items() if highlights.num(v) is not None}
print("C7: non-parked projects with a numeric revenue growth, high to low")
for n, v in sorted(num.items(), key=lambda kv: -kv[1]):
    print(f"  {n:14s} {v:9.4f}   ({config.revenue_headline_metric(n)})")
print("  no number:", ", ".join(f"{n}={v!r}" for n, v in g.items() if n not in num))
print("parked (left out):", [n for n in L.rows(reader.SUMMARY) if L.parked(n)])
top = [n for n, _ in sorted(num.items(), key=lambda kv: -kv[1])[:3]]
top += [n for n in ("Near",) if n not in top and n in g]
EXTRA = {"Uniswap": ("tokenjar_inflow_usd", "revenue_usd_defillama"),
         "Pendle": ("revenue_usd_defillama", "pendle_epoch_market_revenue_usd")}
# each top project's two windows, from the reader's own _series column (the cells the growth formula reads)
ws = wb[reader.SERIES_SHEET]
keys = {ws.cell(2, c).value: c for c in range(2, ws.max_column + 1) if ws.cell(2, c).value}
base = date(1899, 12, 30)
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
for n in top:
    m = config.revenue_headline_metric(n)
    ref = L.ref(reader.SUMMARY, n, H)
    print(f"\n===== {n}: Summary {ref.coord} = {ref.value!r}")
    if ref.cell.comment:
        print("  growth cell comment:", " ".join(ref.cell.comment.text.split())[:1800])
    rv = highlights._try(L, reader.SUMMARY, n, "Protocol revenue, annualised")
    if rv is not None and rv.cell.comment:
        print("  revenue cell comment:", " ".join(rv.cell.comment.text.split())[:1800])
    c = keys.get(f"{n}|{m}")
    if not c:
        print(n, "no _series column for", m)
        continue
    vals = {}
    for r in range(reader.SeriesSheet.FIRST, ws.max_row + 1):
        d, v = ws.cell(r, 1).value, ws.cell(r, c).value
        if isinstance(v, (int, float)):
            vals[base + timedelta(days=int(d))] = float(v)
    end = base + timedelta(days=int(ws.cell(3, c).value))
    w1 = [end - timedelta(days=i) for i in range(90)]
    w0 = [end - timedelta(days=90 + i) for i in range(90)]
    cur, prev = sum(vals.get(d, 0) for d in w1), sum(vals.get(d, 0) for d in w0)
    big = max(w1, key=lambda d: vals.get(d, 0))
    print(f"\n{n} {m}: held from {min(vals)} to {end}; cur {w1[-1]}..{end} = {cur:,.0f}; prev {w0[-1]}..{w0[0]} = "
          f"{prev:,.0f}; growth {cur / prev - 1 if prev else float('nan'):.4f}")
    print(f"  largest day in cur: {big} {vals.get(big, 0):,.0f} = {vals.get(big, 0) / cur:.1%} of cur; zero days: "
          f"prev {sum(1 for d in w0 if vals.get(d) == 0)}, cur {sum(1 for d in w1 if vals.get(d) == 0)}; "
          f"days missing: prev {sum(1 for d in w0 if d not in vals)}, cur {sum(1 for d in w1 if d not in vals)}")
    for half, w in (("prev", w0), ("cur", w1)):
        mon = {}
        for d in w:
            mon[d.strftime("%Y-%m")] = mon.get(d.strftime("%Y-%m"), 0) + vals.get(d, 0)
        print(f"  {half} by month:", {k: round(v) for k, v in sorted(mon.items())})
    for leg in (*config.REVENUE_TOTAL.get(n, (m,)), *EXTRA.get(n, ())):
        rows = con.execute("SELECT substr(date,1,7), source, COUNT(*), SUM(value) FROM metrics WHERE project=? AND "
                           "metric=? AND substr(date,1,10) BETWEEN ? AND ? GROUP BY 1, 2 ORDER BY 1, 2",
                           (n, leg, str(w0[-1]), str(end))).fetchall()
        print(f"  stored {leg} (month, source, days, sum):")
        for x in rows:
            print(f"    {x[0]} {str(x[1])[:60]:60s} {x[2]:3d} {x[3] or 0:,.0f}")
'@ | python -
```

What it should print:
- `selected period (Summary B2): 90D`.
- The list, high to low. NEAR should read 2.2470. The line above it is the project that beats it, with its figure.
- Then, for the top three and NEAR: the growth cell's comment, the revenue cell's comment, the two windows from
  `_series`, and the stored legs by month and source.
- How to read it for the project above NEAR:
  - "largest day in cur" above about a third of cur means a one-off. The cell would usually read "lumpy" then.
  - Zero days in prev mean a leg or a line that had not started. That is a partial window.
  - A source that changes between prev's months and cur's months is a measuring-point change, not growth. Look for a
    leg with rows in cur only, or a takeover or handover in Uniswap's revenue comment.
  - If none of these shows, the figure is real and the blank tab is right.

### C1. Why GEODNET's key reads blocked

```powershell
@'
import os, sqlite3, sys
from datetime import date, timedelta
import openpyxl
sys.path.insert(0, os.getcwd())
import highlights, reader
RD = os.environ.get("HL_READER", "token_metrics.xlsx")
DB = os.environ.get("HL_DB", "metrics.db")
DAY = os.environ.get("HL_DAY", str(date.today()))
wb = openpyxl.load_workbook(RD)                       # read only: never saved
L = highlights.Lookup(wb)
heads = [highlights.key_headers(reader.A2_TAB)[0], *highlights.key_headers(reader.A2_TAB)[1]]
print("C1 GEODNET, A2 key and its three earlier quarters (C1 needs key >= 1.0 and key > -1q > -2q > -3q):")
for h in heads:
    try:
        r = L.ref(reader.A2_TAB, "GEODNET", h)
    except highlights.Missing as e:
        print(f"  {h}: MISSING {e}")
        continue
    print(f"  {h} [{r.coord}] = {r.value!r}")
    if r.cell.comment:
        print("    comment:", " ".join(r.cell.comment.text.split())[:1500])
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
print(f"\nrun_log for GEODNET on/after {DAY}: failed lines, and the key's own sources' lines:")
for x in con.execute("SELECT ts, source, status, rows, substr(message,1,300) FROM run_log WHERE project='GEODNET' AND "
                     "ts >= ? AND (status = 'failed' OR source = 'balance_flow' OR (source = 'derived' AND message LIKE "
                     "'emissions_tokens%') OR (source IN ('defillama', 'coingecko') AND (message LIKE 'fees_usd%' OR "
                     "message LIKE 'price_usd%'))) ORDER BY ts", (DAY,)).fetchall():
    print("  ", x)
print("runs since", DAY, ":", con.execute("SELECT COUNT(DISTINCT run_id), MIN(ts), MAX(ts) FROM run_log WHERE ts >= ?",
                                          (DAY,)).fetchone())
print("\nlast failed/skipped GEODNET run_log line per source (any day):")
for x in con.execute("SELECT source, MAX(ts), status FROM run_log WHERE project='GEODNET' AND status IN "
                     "('failed','skipped') GROUP BY source, status ORDER BY 2 DESC").fetchall():
    print("  ", x)
print("\nthe key's input series (last day stored, rows, last read, and the days missing in the last 100):")
asof = date.fromisoformat(DAY)
q0 = {str(asof - timedelta(days=i)) for i in range(1, 91)}
held90 = {}
for m in ("customer_revenue_usd", "fees_usd", "emissions_tokens", "pool_release_tokens", "price_usd"):
    last, n, fa = con.execute("SELECT MAX(substr(date,1,10)), COUNT(*), MAX(fetched_at) FROM metrics WHERE "
                              "project='GEODNET' AND metric=?", (m,)).fetchone()
    have = {r[0] for r in con.execute("SELECT DISTINCT substr(date,1,10) FROM metrics WHERE project='GEODNET' AND "
                                      "metric=? AND substr(date,1,10) >= ?", (m, str(asof - timedelta(days=100))))}
    held90[m] = have & q0
    miss = [str(asof - timedelta(days=i)) for i in range(1, 101) if str(asof - timedelta(days=i)) not in have]
    print(f"  {m:22s} last {last}  rows {n}  last read {fa}  missing {len(miss)}: {', '.join(miss[:12])}"
          + (" ..." if len(miss) > 12 else ""))
print("days held of the 90 before today (the A2 key's legs; BLOCKED when one is < 7 or two differ by > 9):",
      {"customer revenue": len(held90["customer_revenue_usd"]), "emissions": len(held90["emissions_tokens"]),
       "emissions $ (emissions and price both held)": len(held90["emissions_tokens"] & held90["price_usd"])})
print("\nGEODNET gap report, latest run:")
rid = con.execute("SELECT MAX(run_id) FROM gap_report").fetchone()[0]
for x in con.execute("SELECT metric, substr(reason,1,200) FROM gap_report WHERE run_id=? AND project='GEODNET'",
                     (rid,)).fetchall():
    print("  ", x)
'@ | python -
```

What it should print:
- Four lines: the key and -1q, -2q, -3q. The key should read `'blocked'`. Its comment gives the reason. A
  `BLOCKED — unequal coverage` reason names each leg and how many of the 90 days it covers.
- Today's failed lines and the key's own sources' lines. A `balance_flow` line with `failed` is the stopped leg. So is a
  `derived` line saying "emissions_tokens: it IS pool_release_tokens, which produced nothing this run".
- The last failed or skipped line per source, any day.
- Each input series' last stored day, last read time and the days missing in the last 100. A leg whose last day is about
  10 or more days before today is the cause.
- The days-held line. One leg under 7, or two legs more than 9 apart, is the guard that blocks the key.
- If it is `balance_flow`, the next scheduled run fills the missing days from archive reads, newest first, inside its
  budget. Its run_log line says why it stopped before.
- Even with the key back at about 0.94, C1 stays out. It needs 1.0 or more and a rise every quarter.

## 5. Outcome

- No fix and no commit. The data and read paths of the changes that landed are right for C7's measure.
- No allowlist, baseline or fixture edit. No Highlights or leaderboard edit. The floor and the card rules are unchanged.
- If block C7 shows the beater's figure is real, the blank tab is right.
- If it shows a measuring-point change between the two windows, send the output back. The repo's own way is to compare
  on one basis across both windows (the COMPARISON_BASIS route of P2c-6). That would be a new lane with declared moves.
