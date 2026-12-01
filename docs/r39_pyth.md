# Round 39 — Pyth's done-check cells

Jake 2026-12-01, tasks D1–D4 and E. Every Pyth cell flagged on the repo-dump build (as-of 2026-10-13,
`r39/before_Pyth.txt`, 34 blockers) and on Jake's live list (as-of 2026-12-01) is now a number, or a code whose reason
carries an allowed class: BLOCKED / history with a clear-by date, or a declared n/a with its source. Config block
"ROUND 39 — PYTH" at the end of `config.py`; small shared-code hooks, each keyed by project (below).

All dates are REVIEW DATES proposed in R39 for Jake to confirm, not promises from Pyth. No date later than the clear-by
is written into a cell's text (done_check reads the latest date in a reason).

## What the repo dump holds

`fixtures/real_pyth.json` (dumped 2026-12-01 12:45 UTC) holds only the 17 store-only D7-1 stock lines
(`pyth_mint_supply_tokens`, `pyth_unvested_genesis_tokens`, `pyth_unvested_other_tokens`, the wallet balances…),
2026-10-27..2026-12-01. Its run_log shows the store's Pyth runs up to 2026-12-01 10:03 UTC were store-only (SPEC D7-1):
no CoinGecko, DefiLlama or `fetch/pyth_chain.py` rows (no `total_supply`, `pyth_unvested_tokens`, `locked_tokens`,
`actual_buyback_tokens`, price, revenue). On the repo build (as-of 2026-10-13) Pyth therefore holds no row at all, and
on Jake's store the R22 series start at the R22 code's first run, no earlier than 2026-12-01.

## The clear-by dates

| Date | Name | Why |
|---|---|---|
| 2026-12-08 | `PYTH_REDUMP_BY` | the laptop re-dump of Pyth (commands below): the repo-dump n/a cells are dump artefacts — on Jake's store these series have rows and the text never shows |
| 2027-03-02 | `PYTH_QUARTER_BY` | a full quarter of `fetch/pyth_chain.py`'s own reads: first run no earlier than 2026-12-01, + 90 days, one day of slack. Net supply change (D1) and every cell that sets outflow (e) against a full quarter (D2) |
| 2027-01-31 | `PYTH_DECISION_BY` | the shared R39 review date (as World Mobile's): Jake's decisions on Pyth's open routes — holder value $ wiring, PPR (b), the S13 split basis, the insider list |

## D1 — Net supply change (% a year, 90 days)

**Which bases.** Two bases exist for Pyth's circulating: CoinGecko's (its own figure = supply − 2,125,000,000, the docs'
last tranche; its history is market cap ÷ price, `coingecko:mcap/price`) and ours (`CIRCULATING_ONCHAIN["Pyth"]`: the
mint's supply − every unvested PYTH, 217.2M = 2.8% lower on 2026-11-25). In the repo dump there is no
`circulating_supply` row on either day — the dump has neither basis. On Jake's store they never meet inside
`circulating_supply_used`: once our on-chain figure has a day, CoinGecko never stands in (P2d-3b,
`config.circulating_onchain_only`). So the window's OPENING day (as-of − 90) holds no reading on our basis — our first is
pyth_chain's first run — which the build words as "not measured on one basis over the window (… no circulating reading on
<opening> (the opening))". (If `circulating_supply_used` shows a CoinGecko day on Jake's store, the check command below
will show it.)

**One basis with an existing route?** No:
- CoinGecko on both days: undoes the decided measuring point (R22 `ratios_use: "onchain"`; P2d-3b) — a declared move
  for Jake, and CoinGecko's history is itself market cap ÷ price, not its own figure.
- Ours on both days: the public RPC serves current state; the vesting accounts keep no history.
- A declared handover: needs both bases measured on one day inside the window (NEAR's seam, R13, is NEAR-only code) and
  would make most of the quarter's change CoinGecko's market cap ÷ price.

**Result:** history too short, Hyperliquid's route (`CIRC_CHANGE_DECLARED_GAP["Pyth"]`, R7D 1c): "history too short —
BLOCKED, clears by 2027-03-02 (review date) …". Shown also where no circulating series is held (the repo dump:
`when_no_series`).

**An option for Jake (not done):** the store's D7-1 lines since 2026-10-27 hold exactly the legs pyth_chain maps
(`pyth_mint_supply_tokens` -> `total_supply`; `pyth_unvested_genesis_tokens` + `pyth_unvested_other_tokens` ->
`pyth_unvested_tokens`, the same reader and the same sum). Mapped for those days, our basis — and outflow (e) — would
start 2026-10-27 and both would clear by 2027-01-25. It writes derived rows from stored reads, so it is Jake's decision.

## D2 — Outflow (e) and the cells that read it

(e) = `unlock_release_tokens` = the daily falls of `pyth_unvested_tokens` (`UNLOCK_STOCKS["Pyth"]`: the genesis lockup's
379 `PeriodicVestingAfterListing` accounts + the other periodic vesting locks, PPR and grants). **It waits for reads, not
for an unlock**: the other locks vest continuously, so (e) has a value from the second day of reads; a rate needs 7
covered days (`RATE_MIN_DAYS`); a cell that sets (e) against another leg over the quarter needs ~90 days of reads.

**The schedule on file** (`PYTH_STOCKS` / `CIRCULATING_ONCHAIN["Pyth"]["method"]`, read on chain 2026-11-25,
docs/r22_pyth.md §2): four equal steps of the genesis lockup at the listing time 2023-05-20 14:00 UTC + 1/2/3/4 × 365
days — Jake's "15% at TGE Nov 2023, then 6, 18, 30, 42 months" (May 2024, May 2025, May 2026, May 2027). The last,
2,154,583,334.00 PYTH, releases 2027-05-19 14:00 UTC (the docs say 2.125B; the 29,583,334 more on chain is unexplained
by any primary source). It lands inside (e) as a lump that quarter. The other locks release through ~Oct 2027.

| Cell | The date a value forms | Clear-by in the text | Why |
|---|---|---|---|
| Total dilution, tokens a year / % of float | ~2026-12-09 (7 covered days, if pyth_chain runs daily from 12-01/02) | 2027-03-02 | the cell reads (e)'s block text, which carries the quarter date |
| Net float pressure | ~2026-12-09 (its total-dilution leg) | 2027-03-02 | as above |
| Dilution, % of market cap; Net holder yield | ~2027-02-21 ((e) within a tenth of the 90 days the other leg covers) | 2027-03-02 | the coverage guard sets (e) against the quarter |
| Archetype key / Rank (live) | as net holder yield | 2027-03-02 | the A3 key's denominator is (e) at each day's price |
| Payout ratio | after Jake's holder-value decision | 2027-01-31 | holder value ÷ revenue — it does not read (e): `holder_value_revenue_usd` holds no row (D4) |

Mechanics: `SERIES_PENDING[("Pyth","unlock_release_tokens")]` (and `pyth_unvested_tokens`); `OUTFLOW_LEG_PENDING`
makes the outflow block name it; `COVERAGE_PENDING` puts the date into the "unequal coverage" block while (e)'s quarter
fills (tested on a live-like Pyth build at 2026-12-15: net holder yield and dilution % of market cap read "BLOCKED —
unequal coverage: … outflow e covers 14 days … — BLOCKED, clears by 2027-03-02 (review date) …").

## D3 — Revenue growth "lumpy"

Pyth's revenue lands as monthly transfers: DefiLlama's pyth-pro adapter books Douro Labs' transfers to the DAO / Council
on the day they land (docs/r22_pyth.md §5). A growth whose window is carried by one or two such days reads "lumpy" by
LUMPY_SHARE. Declared (`DECLARED_NA_REASONS["Pyth"]`, match "at these periods the cell reads 'lumpy'", source the
adapter @ dfbf631, read 2026-11-25) as lumpy by design; `LUMPY_FLOWS[("Pyth","revenue_usd")]` records the monthly
cadence. Other projects: no READY project has a lumpy Summary / Comparison cell (frozen baselines: only audit Δ columns
and Uniswap's A4 issuance growth), so this is the first such declaration — proposed, Jake to confirm. On the repo build
the cell reads the revenue series' re-dump text (2026-12-08).

## D4 — the other cells

| Cell(s) | Before | After | Why |
|---|---|---|---|
| Subsidy cover (x) and the 8 cells with its reason; Leakage (ii) | rule-3 "no supply-side incentive (b) series" | n/a — BLOCKED, clears by 2027-01-31 | Pyth pays publishers: PPR, monthly from the 22% allocation via Douro's wallet and GiipfV… (25% spot, 75% locked a year, CO-PIP-137); not a stored series (a named gap since R22). Route: the distribution wallet's transfers (Douro's reports carry tx links); A2 is off by Jake's decision |
| UNIFORMITY (audit CP) | rule-3 "no staker yield … nothing is paid to stakers" | declared n/a | Pyth HAS staking with rewards: OIS paid until its reward pool ran out on 22 Apr 2026 (forum t/2479; OP-PIP-103); y = 0 on chain since (read every run); CO-PIP-139 made OIS legacy, unstake-only; governance staking pays no reward. Staker yield 0 -> the ratio divides by 0 |
| Insider share of stake | not wired | MISSING E … BLOCKED, clears by 2027-01-31 | World Mobile's pattern. The issuer-side wallets are on file (RULE_IN Pyth: Treasury, Community Council, Douro + PPR wallet, the two INFERRED funders, Council vault) but no stake owner is crossed with them; no primary source names the genesis lockup's 379 holders |
| Holder value yield, Payout ratio (Summary, Comparison) | n/a "no rows stored" | BLOCKED, clears by 2027-01-31 | the held buyback is measured in tokens (Council-vault scan from 2025-12-05) but its $ credit is not wired: buyback_route is treasury_inflow with no holding address, and the funding changes in the year (OP-PIP-87 -> OP-PIP-136, first V2 transfer 2026-09-30) — Jake decides the wiring |
| Market cap, FDV, Protocol revenue, Revenue growth, Price change, Fees ÷ FDV, Revenue ÷ market cap, Lock rate (repo build) | n/a "no rows stored" | BLOCKED, clears by 2026-12-08 | dump artefacts (see above); `SERIES_PENDING` for price, market cap, FDV, revenue, fees, locked_tokens |
| Net float pressure, Buying pressure, Total dilution (repo build) | n/a "free float: circulating_supply_used holds no row" | the same + BLOCKED, clears by 2026-12-08 | free_float names the read circulating waits on (`SERIES_PENDING[("Pyth","circulating_supply_used")]`) |
| Confidence (share green) (repo build) | n/a "No number on this row." | + BLOCKED, clears by 2026-12-08 | `CONFIDENCE_PENDING["Pyth"]` |

## E — S13 (four cells)

World Mobile's pattern, `NOT_YET_SPLIT_PENDING["Pyth"]`: "n/a — BLOCKED, clears by 2027-01-31 (review date): Pyth's three
revenue lines (fees, revenue, holder revenue) are not split — no REVENUE_SPLIT is declared for Pyth …". No REVENUE_SPLIT
route exists in config for Pyth (nothing unwired). The series exist (DefiLlama parent `pyth` fees and revenue; the held
buyback in tokens); the revenue line is the adapter's 60/40 gross-up, not checked against Douro's reports (LaaS 90/10),
and holder revenue waits on the holder-value wiring.

## Shared code (each keyed by project; no other project's cell moves)

- `build_workbook._circ_change_gap_text`: a `CIRC_CHANGE_DECLARED_GAP` entry with `when_no_series` also shows where no
  circulating series is held (only Pyth's has it).
- `build_workbook._outflow_views`: an empty leg reads its `SERIES_PENDING` text for projects in `OUTFLOW_LEG_PENDING`
  (only Pyth).
- `build_workbook._coverage_guard` / `_coverage_pending_text`: `COVERAGE_PENDING[(project, metric)]` (only Pyth's (e)
  legs), its own string constant.
- `free_float.views`: "circulating_supply_used holds no row" names `SERIES_PENDING[(project, "circulating_supply_used")]`
  (only Pyth has that key).
- `reader` Confidence cell: `CONFIDENCE_PENDING[project]` (only Pyth).

## Before -> after

Repo-dump build: see the report's counts (r8build + done_check). Pyth-only builds from the dump: as-of 2026-10-13
34 blockers -> 0 (READY); a live-LIKE Pyth build (synthetic CoinGecko / DefiLlama / pyth_chain rows on the real dump,
test only) at 2026-12-01: 26 -> 0, and at 2026-12-15: READY.

## For Jake (laptop, PowerShell, repo root)

1. What Pyth's store holds (first / last day per series; paste the output back):

```powershell
python -c "import sqlite3; c=sqlite3.connect('file:metrics.db?mode=ro', uri=True); [print(r) for r in c.execute('SELECT metric, substr(source,1,24), MIN(date), MAX(date), COUNT(*) FROM metrics WHERE project=? AND metric IN (?,?,?,?,?,?,?,?,?) GROUP BY metric, substr(source,1,24) ORDER BY metric', ('Pyth','total_supply','pyth_unvested_tokens','circulating_supply','locked_tokens','actual_buyback_tokens','revenue_usd','price_usd','pyth_mint_supply_tokens','pyth_unvested_genesis_tokens'))]"
```

   It prints one line per series and source: `('total_supply', 'pyth_chain:...', '<first>', '<last>', n)`. The first
   day of `total_supply` / `pyth_unvested_tokens` from `pyth_chain` sets the real quarter date (first day + 90); if it
   is later than 2026-12-02, PYTH_QUARTER_BY moves with it.

2. The re-dump (clears the repo-build artefacts):

```powershell
python dump_fixture.py --project Pyth
python exempt_dump.py --project Pyth
git add fixtures/real_pyth.json
git commit -m "R39: Pyth dump with the R22 series (as-of exempt, vintage run id)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01QjjkAGRRivLFCp5XzjAxYs"
```

3. After the next run: `python done_check.py --verbose > logs\done.txt` and paste the Pyth lines.

## Decisions for Jake

- Confirm the three review dates and the two declarations (UNIFORMITY; revenue growth lumpy by design).
- Whether to map the D7-1 lines since 2026-10-27 onto `total_supply` / `pyth_unvested_tokens` (D1 and D2 would clear by
  2027-01-25).
- Holder value: wire the held buyback in $ (each day's bought PYTH × that day's price), and how to credit the OP-PIP-87
  months (treasury-funded) against OP-PIP-136 (revenue-funded).
- PPR (b): whether to read the distribution wallet's transfers.
- The insider list for the stake.
