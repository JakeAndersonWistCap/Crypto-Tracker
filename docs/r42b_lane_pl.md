# R42b lane PL — Plume: the vaults

Read 2026-12-03, keyless, user agent `token-metrics-check/1.0`. Plume is not frozen by this lane.

## The short answer

- **Jake's DefiLlama figures are right to the dollar.** `plume-vaults` fees: $2,988,265 over the 90 complete days to 2026-12-02, $1,004,571 over 30 days, $5,826,151 over a year. Revenue is 0 on every day.
- **The vault fees are in Plume's fees line.** FEES is now gas plus vault yield, one summed line with the two legs kept as their own series. All of the vault leg goes to depositors.
- **Revenue is unchanged.** It is still the chain's gas. The vault leg of revenue is 0 until a Plume take rate is sourced. Holder revenue is still the declared 0.
- **Plume's own cut is not given by any primary source.** It is an open question to Plume. The vaults did accrue $266,359 of fees in the same 90 days. Nobody says who owns the wallets that receive them.
- **Vault deposits are Plume's unit of demand.** Plume's own vault API gives $216.9M on every chain. It is wired as a daily snapshot from the first run. It has no history yet.
- **No frozen project moves.** All 18 read 0 undeclared moves, and none of their 8,525 cells differs from the build at head.
- **Three things need Jake.** A reader for the deposits history. The question to Plume. A check of two readings of the brief (the TVL column and "protocol revenue 0").

## 1. What was read

Robots first on every host: `api.llama.fi/robots.txt` 404, `yields.llama.fi/robots.txt` 404, `api.nest.credit/robots.txt` 404, `app.plume.org/robots.txt` "Allow: /", `docs.plume.org/plume/robots.txt` "Allow: /", `defillama.com/robots.txt` "Allow: /". A 404 on robots.txt disallows nothing (RFC 9309).

### DefiLlama `plume-vaults` (api.llama.fi/summary/fees/plume-vaults)

DefiLlama id 5284, "Plume Vaults", adapter module `nest-credit`. The series runs daily from 2025-05-19.

| dataType | 90 days to 2026-12-02 | 30 days | 365 days | Note |
|---|---|---|---|---|
| dailyFees | $2,988,265 | $1,004,571 | $5,826,151 | 364 of 365 days held. 2025-12-12 is not served. |
| dailySupplySideRevenue | $2,988,265 | $1,004,571 | $5,826,151 | Equal to fees on every day. |
| dailyRevenue | $0 | $0 | $0 | 0 on every day. dailyProtocolRevenue is the same. |
| dailyHoldersRevenue | none | none | none | HTTP 400, "Fees for plume-vaults not found". No such series. |

The chains the adapter covers, with the 90-day fees on each:

| Chain | Fees, 90 days | Share |
|---|---|---|
| Ethereum | $1,272,655 | 42.6% |
| Plume Mainnet | $990,964 | 33.2% |
| BNB Chain | $724,639 | 24.2% |
| Plasma | $7 | 0.0% |
| World Chain | $3 | 0.0% |
| Arbitrum | $0 | 0.0% |
| Monad | $0 | 0.0% |

**What the series is.** DefiLlama's adapter is `fees/nest-credit.ts` in its dimension-adapters repo. For each vault on each EVM chain it takes the share supply times the change in the accountant's exchange rate. That is the yield that reached the depositor's share price, after the vault's own fees. DefiLlama books it as fees and as supply-side revenue.

Three things follow.

- **A marked-down day is negative.** 38 days since 2025-05-19 are below zero. The lowest is −$63,861 on 2026-02-05. The last is −$16,037 on 2026-07-21. The stored series keeps them, so its floor is below zero.
- **Solana is not in it.** About $40M of deposits sit in Solana shares. They earn the same rate. The DefiLlama figure is a floor.
- **Its revenue of 0 is a reported figure, not a finding.** The adapter adds a management fee only where the accountant's `platformFee` slot is above zero. That slot reads 0, so revenue reads 0. It does not show that nobody takes a fee (section 3).

### The TVL endpoint

`api.llama.fi/protocol/plume-vaults` answers with `module: dummy.js`, `tvl: []` and 22 `rwaAssetIds`. There is no TVL series. DefiLlama moved the tokenised-asset issuers into its RWA product (Round 18). That product's API is on the paid plan.

## 2. Where vault deposits can be read

| Source | Figure, 2026-12-03 | Kind | History | Existing machinery |
|---|---|---|---|---|
| Plume's vault API, `api.nest.credit/v1/vaults/stats`, field `data.totalTvl` | $216,857,760.61 | First-party | No. One number, today's. | Yes. The sources.yaml JSON read. **Wired.** |
| The same API, `/v1/vaults/tvl-history?startDate=&endDate=` | 15 vaults, every day from 2025 | First-party | Yes. Daily, no holes. | No. It needs a reader that sums a list per vault per day. Not built. |
| DefiLlama yields, `yields.llama.fi/pools`, project `plume-vaults` | $216,108,415 in 28 pools | Secondary | Yes, `/chart/{pool}` | Partly. The Round 18 reader takes these pools on Plume Mainnet only. All chains under a new series is a new read. Not built. |
| DefiLlama RWA product (`defillama.com/rwa/asset/nopal`) | nOPAL about $149M | Secondary | Yes | No. Paid API. |
| On chain: each vault token's totalSupply times its accountant's rate, on every chain | not read | Primary | By archive | No. A new multi-chain read, Solana included. Not built. |

The two totals agree within 0.3%. nOPAL is $150,533,689 in Plume's API and $149,591,892 in DefiLlama's yields feed.

Deposits by chain, from DefiLlama's yields feed:

| Chain where the shares sit | Deposits | Share |
|---|---|---|
| Ethereum | $66,467,874 | 30.8% |
| BNB Chain | $63,434,120 | 29.4% |
| Solana | $40,452,525 | 18.7% |
| Plume Mainnet | $40,254,161 | 18.6% |
| Avalanche | $5,217,699 | 2.4% |
| Base | $282,036 | 0.1% |

So 81% of deposits sit outside Plume's own chain.

Two cautions on the figure.

- **Vaults hold other vaults.** nALPHA holds nOPAL. nOPAL holds nTBILL. Plume's total and DefiLlama's both count those dollars twice. The Round 19 brief measured $62.3M of $226.5M on 2026-11-23. The figure is not adjusted, as in Round 18.
- **`?status=all` is not used.** It reads $261,472,252. It adds closed and partner vaults.

## 3. Plume's own cut of vault fees

**No primary source gives it. It is an open question to Plume.**

What was searched, 2026-12-03:

- `docs.plume.org/plume/llms-full.txt`, the whole docs export. "Fee" appears only as "NO protocol fees" on pUSD minting and bridging.
- `app.plume.org/docs`, thirteen pages. The architecture page says the accountant "accrues management fees over time based on assets under management". The redemptions page says fees "vary by vault and redemption asset". There is no fee schedule, no fee recipient and no revenue share.
- The Round 19 brief found the same on 2026-11-23, and found no governance site.

What is known:

- **The vaults charge fees.** Plume's own vault API (`/v1/vaults/fees`) shows $266,359 accrued over the 90 days to 2026-12-02. Management $165,346. Performance $36,212. Redemption $56,898. Instant redemption $7,903. $196,380 was claimed in the same days. Over 30 days the accrual is $83,981.
- **That is about 9% of the yield paid to depositors** over the same days ($266,359 against $2,988,265).
- **The recipients are not labelled.** Each vault pays its own payout address. Five of the seven read in Round 19 are plain wallets with no name. No Plume source says whether a fee goes to Plume, the asset manager or a distribution partner.

So the vault leg of revenue stays 0. The accrued fees are counted as nobody's until Plume answers. The question is on file in `config.OPEN_QUESTIONS`.

## 4. What is wired

One block at the end of `config.py`, banner "ROUND 42b — LANE PL (Plume: the vaults)". One entry at the end of `sources.yaml`. No new reader and no change to any fetch or build code.

| Piece | Existing hook | What it does |
|---|---|---|
| Three DefiLlama series | `defillama_component_slugs` of the fees adapter | Stores `vault_fees_usd`, `vault_supply_side_usd` and `vault_revenue_usd_defillama` from `plume-vaults`. The first read stores 455 days. |
| The fees line | `FEES_TOTAL` | `fees_total_usd` = `fees_usd` + `vault_fees_usd`. A day counts only where both legs hold a row. |
| One fees definition | `MASTER_FEES_OVERRIDE`, `METRIC_ALIASES` | Fees Q0, Fees ÷ FDV, the Fees Δ columns and the fee trend all read the line. The number carries the label "gas + vault yield to depositors". |
| Fee per transaction | `fee_per_tx` | Divides the gas by the chain's transactions. It reads the gas as `revenue_usd`, which is the gas day for day, so the cell never waits on DefiLlama's vault series. The value does not move. |
| Subsidy cover's numerator | `SUBSIDY_REVENUE_METRIC` | Reads `revenue_usd`, the gas. It is the same series as before under a new name. |
| The three revenue lines | `REVENUE_SPLIT`, `S13_SAME_DAYS` | FEES reads the total. REVENUE and HOLDER REVENUE are unchanged. |
| The legs as numbers | `S13_COMPONENTS`, `VALUE_FLOW_COMPONENTS` | Gas and vault yield each show on Flows, with DefiLlama's supply-side figure and its reported revenue beside the vault leg. |
| Unit of demand | `BUSINESS_SLOTS`, sources.yaml `method: json` | `vault_deposits_usd` is BUSINESS 1. RWA on Plume and transactions move to slots 2 and 3. |
| The slot shift | `HEADLINE_RENAMES` | Declares that Plume's RWA-on-chain headline moved from BUSINESS 1 to BUSINESS 2. It is the same quantity, $231,866,640 before and after on the dumps. |
| The TVL cell's note | `metric_labels` | Says the chain TVL is not the vaults. |
| The open question | `OPEN_QUESTIONS` | Plume's own cut. It shows in the Gap Report. |
| The source | `SOURCE_REGISTER` | `api.nest.credit`, terms not read. |

**How the two fee series combine.** One summed line with legs. The chain's gas series is not changed. It stays stored as `fees_usd`, it is the gas leg of the line, and it is still what revenue and fee per transaction read.

**Why revenue does not sum DefiLlama's vault revenue.** It is stored beside the line and shown on Flows. If DefiLlama one day books the vaults' management fees as revenue, that figure would be the payout wallets' intake. Whose wallets they are is the open question. So it must not flow into Plume's revenue on its own.

**Why the floor of the two yield series is below zero.** DefiLlama's own series has negative days. A floor of 0 would refuse real days. These are new series and the bound is set from what the source serves.

Two readings of the brief that Jake should confirm:

1. **"Protocol revenue 0" is read as the vault leg.** The chain's gas is still Plume's revenue ($6.2k on the dump). If Jake meant all of Plume's revenue should read 0, that is a different change.
2. **"Unit of demand / TVL" is wired as the unit of demand.** The TVL column still shows the chain's TVL. Putting all-chain vault deposits under "TVL" would change the measuring point of every A1 cell that reads chain TVL. That needs a declared handover and is Jake's call.

## 5. Before and after

**How the after was built.** `fixtures/real_plume.json` is still the 2026-10-13 dump and holds no `plume-vaults` rows. The fifteen dumps were loaded into a scratch store. The DefiLlama daily rows read on 2026-12-03 were added with the adapter's exact source string, `defillama:plume-vaults`, for 2025-09-08 to 2026-10-12. The workbook was then built as `project_freeze` builds it, as of 2026-10-13. Nothing was written to the repo or to a live store.

**The deposits row is a demonstration row.** The wired endpoint serves today's figure only. To show the cell with a value, one row dated 2026-10-13 was added to the scratch store: $190,800,550, the sum of Plume's own `/v1/vaults/tvl-history` for that day. The same build without that row was also made. There BUSINESS 1 reads "n/a — Data: no rows stored", and Business "Unit of demand, value" and "Revenue per unit of demand" read n/a. That is what a build as of 2026-10-13 reads until a deposits history exists (section 8).

### Plume's Business row, as of 2026-10-13

| Column | Before | After |
|---|---|---|
| Primary archetype | A1 Infrastructure | A1 Infrastructure |
| Fees, last 90 days | $6,204.63 | **$2,455,228.63** |
| Protocol revenue, last 90 days | $6,204.63 | $6,204.63 |
| Protocol revenue, annualised | $25,445.97 | $25,445.97 |
| Revenue change, 30d vs prior 30d | +29.5% | +29.5% |
| Burn change, 30d vs prior 30d | by design | by design |
| Holder revenue (S13), 90 days | $0 | $0 |
| Holder share (S13) | 0% | 0% |
| Revenue growth, selected period | −2.8% | −2.8% |
| TVL | $2,698,815 | $2,698,815 |
| TVL change, selected period | −77.2% | −77.2% |
| TVL change, start-of-window prices | by design | by design |
| TVL change at constant prices | by design | by design |
| Price change, selected period | +113.3% | +113.3% |
| Unit of demand | RWA on chain ($) | **Vault deposits, all chains ($)** |
| Unit of demand, value | $231,866,640 | **$190,800,550** (demonstration row) |
| Revenue per unit of demand | 0.000109744 | **0.000133364** |

The fees figure is $6,204.63 of gas plus $2,449,024 of vault yield. The tracker's 90-day window holds 89 days because the as-of day is not stored.

### Every other Plume cell that moves

| Workbook and tab | Cell | Before | After |
|---|---|---|---|
| audit A1 Infrastructure | Fee per transaction — what it divides | fees_usd ÷ tx_count, Q0 per covered day | the chain's GAS (explorer txnsFee x that day's price — the gas leg of FEES, read as revenue_usd, which is the gas day for day) ÷ tx_count, Q0 per c… |
| audit A1 Infrastructure | Fees Q0 ($) | 6,204.63 | 2,455,228.63 |
| audit A1 Infrastructure | Fees Δ30d | 0.294578 | 0.164962 |
| audit A1 Infrastructure | Fees Δ3m | -0.0235211 | 1.36885 |
| audit A1 Infrastructure | Fees Δ6m | -0.886135 | 5.55634 |
| audit A1 Infrastructure | Fees Δ9m | -0.939948 | 3.25953 |
| audit CP Comparability | BUSINESS 1 — core usage (a stock: now; a flow: Q0 annualised over its covered days) | 231,866,640 | 190,800,550 |
| audit CP Comparability | BUSINESS 2 — core usage (a stock: now; a flow: Q0 annualised over its covered days) | 73,142,001.4 | 231,866,640 |
| audit CP Comparability | BUSINESS 3 — core usage (a stock: now; a flow: Q0 annualised over its covered days) | (no cell) | 73,142,001.4 |
| audit CP Comparability | Business 1 — series, unit, source | rwa_defillama_usd ($) | vault_deposits_usd ($); source: first-party API (Plume's vault API, api.nest.credit/v1/vaults/stats totalTvl; NO HISTORY wired — a daily snapshot f… |
| audit CP Comparability | Business 2 — series, unit, source | tx_count (count a year) | rwa_defillama_usd ($) |
| audit CP Comparability | Business 3 — series, unit, source | (no cell) | tx_count (count a year) |
| audit CP Comparability | FEES Q0 ($) — S13 line 1: all fees paid by users of the protocol | 6,204.63 | 2,455,228.63 |
| audit CP Comparability | Subsidy cover — revenue basis | fees_usd | revenue_usd |
| audit CP Comparability | Supplier payout, fees only = (fees − revenue) ÷ fees, per covered day | 0 | 0.997473 |
| audit CP Comparability | Trend — cp_business_1 (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▲ · +93%/yr (4Q) · 2/4 improved · QoQ +74.0% | – · 4Q n/a · QoQ n/a — Q0 is part-held |
| audit CP Comparability | Trend — cp_business_2 (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▲ · +45%/yr (4Q) · 2/4 improved · QoQ -6.7% | ▲ · +93%/yr (4Q) · 2/4 improved · QoQ +74.0% |
| audit CP Comparability | Trend — cp_business_3 (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | n/a — no trajectory row | ▲ · +45%/yr (4Q) · 2/4 improved · QoQ -6.7% |
| audit Master | Fees Q0 ($) | 6,204.63 | 2,455,228.63 |
| audit Master | Fees ÷ FDV (annualised) | 0.000119986 | 0.0474795 |
| audit Master | Fees Δ30d | 0.294578 | 0.164962 |
| audit Master | Fees Δ3m | -0.0235211 | 1.36885 |
| audit Master | Fees Δ6m | -0.886135 | 5.55634 |
| audit Master | Fees Δ9m | -0.939948 | 3.25953 |
| audit Master | Trend — master_fees_fdv_annualised (arrow · QoQ · 4Q growth/yr · quarters improved; Tra… | – · NEW since Q-1 · 0/1 improved · QoQ -54.2% | – · NEW since Q-2 · 2/2 improved · QoQ +11.0% |
| audit Master | Trend — master_fees_q0 (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · NEW since Q-2 · 0/2 improved · QoQ -3.4% | ▲ · +763%/yr (4Q) · 3/4 improved · QoQ +134.3% |
| reader A1 Infrastructure | Fee per transaction: basis | fees_usd ÷ tx_count, last 90 days per covered day | the chain's GAS (explorer txnsFee x that day's price — the gas leg of FEES, read as revenue_usd, which is the gas day fo |
| reader A1 Infrastructure | Fees growth, selected period | -0.0275896 | 1.37169 |
| reader A1 Infrastructure | Fees ÷ FDV, a year | 0.000119986 | 0.0474795 |
| reader A1 Infrastructure | Fees, last 90 days | 6,204.63 | 2,455,228.63 |
| reader Comparison | Fees (S13), 90 days | 6,204.63 | 2,455,228.63 |
| reader Comparison | Fees ÷ FDV, a year | 0.000119986 | 0.0474795 |
| reader Summary | What changed | over 90D: Price +113% · Market cap +136% · TVL -77% · Circulating supply +11% ·  | over 90D: Price +113% · Market cap +136% · Fees +137% · TVL -77% · Circulating supply +11% ·  |

Cells that do **not** move: Fee per transaction ($0.000347898), FEES ÷ ISSUANCE (n/a, no issuance), every revenue cell, holder revenue, holder share, payout ratio (0), the Archetype key, the rank, TVL, and every Summary cell except "What changed".

### What the live workbook should read after Jake's run

These follow from DefiLlama's figures read on 2026-12-03. They are not a reading of the live store.

- **Fees, last 90 days:** the gas ($6.8k on Jake's workbook) plus about $2.96M to $2.97M of vault yield. The window holds 89 days, so it is about $18k to $29k under DefiLlama's 90-day $2,988,265.
- **Unit of demand:** about $217M, Plume's own total on the day of the run.
- **Protocol revenue, TVL, holder revenue:** unchanged.

## 6. Frozen projects

The same build was read for every frozen project with `project_freeze.cells` and judged with `project_freeze.undeclared` against its committed baseline and declared moves.

| Check | Result |
|---|---|
| Frozen projects with an undeclared move, at head | 0 of 18 |
| Frozen projects with an undeclared move, after this lane | 0 of 18 |
| Frozen cells that differ between the two builds | 0 of 8,525 |
| OriginTrail cells that differ (not frozen) | 0 of 275 |
| Plume cells that differ | 37 of 339 |

The 18 are Aave, Aerodrome, Aethir, Chainlink, Ether.fi, Ethereum, Fluid, GEODNET, Hyperliquid, Maple, Morpho, Near, Pendle, Pyth, Sky, Solana, Uniswap and World Mobile.

**No rank moves.** Plume's Archetype key is still "history filling" and its rank is still "unranked", before and after. So no frozen A1 project's rank cell depends on this lane. The rank question comes back on the day Plume's key forms (section 7).

**One edit came after this check.** Fee per transaction was pointed at `revenue_usd`. The hook is read for Plume's own row only. Plume's cells were rebuilt after it and the frozen projects were not.

**Nothing reads across projects.** Every hook used is keyed on Plume. The Comparison tab's Plume row moves in two cells, Fees (S13) and Fees ÷ FDV. No other project's Comparison cell moves.

## 7. The proposed FROZEN_REVISABLE entry

Not applied. Plume is not in `FROZEN_PROJECTS`, so the entry would do nothing today. It goes in with the freeze.

```python
FROZEN_REVISABLE["Plume"] = [{
    "pattern": r"^reader\|Summary\|(Archetype key|Rank in archetype)$"
               r"|^reader\|A1 Infrastructure\|(Key: change vs previous quarter|Rank in A1"
               r"|Settlement per token, 1-yr change|Settlement/token 1-yr chg, (latest|−[123] qtrs?))$",
    "series": "settlement_volume_usd on the organic window from 2026-04-01 (Plume's A1 key: settlement per token, "
              "1-year change)",
    "why": "Plume's A1 key needs a full year of organic settlement: the series is read from 2026-04-01, the day after "
           "Plume Points Season 2 ended (config.INCENTIVE_PERIODS), so the key reads 'history filling' until it forms "
           "on 2027-04-30; the day it forms the key, the rank and the settlement-per-token cells take a value",
    "until": "2027-05-31",
    "decided": "PROPOSED in R42b lane PL — Jake to approve with the freeze"}]
```

Notes for the decision:

- **The pattern covers eight cells** on the 2026-10-13 build: the Summary key and rank, the A1 key change and rank, and the four settlement-per-token cells.
- **`until` is a month after the forming day.** An entry lapses the day after its `until`. With 2027-04-30 it would lapse the day the key forms, before the baseline can be rewritten. Jake may prefer 2027-04-30.
- **The forming date reads 2027-05-01 on the dump build and 2027-04-30 on Jake's live workbook.** The pattern covers the cell whatever date it prints.
- **When the key forms, Plume takes a rank in A1.** That can move the rank cells of the frozen A1 projects. Each such move needs its own declared decision on that day. The entry above does not cover other projects.

## 8. What else blocks a freeze

1. **The dump holds no vault rows.** `fixtures/real_plume.json` must be re-dumped after the run below. Until then a build on the committed dumps reads every Plume fee cell as blocked, with the reason "BLOCKED — no rows stored for vault_fees_usd". A missing leg is a gap, never a smaller total. That build was made: 38 Plume cells differ from head. They are Fees Q0 on Master and A1, Fees ÷ FDV, the four Fees Δ columns, the S13 FEES line, the two supplier-payout cells, the gross payout ratio (it reads "0 ÷ 0"), the two fee trends, the reader's fee cells on A1, Business and Comparison, and the business slots. Fee per transaction, revenue and every Summary cell keep their values. Any gate test that reads one of those Plume cells from the dumps will trip until the re-dump is committed.
2. **Vault deposits have no history.** The snapshot starts on the day of the first run. A frozen baseline is built as of 2026-10-13, and no row exists on or before that day. BUSINESS 1 would freeze as "n/a — Data: no rows stored", and an empty CP headline is a done-check blocker. The fix is a reader for Plume's own daily history (`/v1/vaults/tvl-history`). That is a new reader, so it was not built. It needs Jake's approval.
3. **Plume's own cut is unanswered.** The revenue line is right as far as sources go. It would change if Plume names the payout wallets.
4. **The fees headline rests on one source for 99.7% of it.** The Credibility check on fees (`in_fees`) compares the gas leg with growthepie. The vault leg is DefiLlama alone. A second source for it would be Plume's own share prices times supply, which is a new read.
5. **The done-check on the dump lists the same cells before and after this lane.** They come from the 2026-10-13 dump and the live store may already fill them:
   - CP headlines MISSING: SUBSIDY COVER, NET HOLDER YIELD, NET FLOAT PRESSURE (outflows (a) and (b) not formed: `emissions_claimed_tokens` and `merkl_campaigns_plume_tokens` hold no rows on the dump), MARKET SHARE.
   - Blocked with no clear-by date: Dilution % of market cap, Total dilution % of float, Total dilution tokens a year, Subsidy cover, Leakage (ii).
   - n/a with no allowed reason: Staking yield minus T-bill (`tbill_3m_yield` holds no rows on the dump).
   - Archetype key: history filling, shown grey, not counted.
   The live done-check after the run is the real list (laptop line PL5).
6. **The measuring-point guard.** The guard was run on the changed code (`python measuring_guard.py --compare tests/fixtures/guard_baseline.json`). It prints 2 violations, both OriginTrail's FREE FLOAT headlines. Those are the two the R42b lead block leaves open until the OriginTrail fills land. Plume adds none. Plume's slot shift prints as a declared rename: "Plume CP | BUSINESS 1 -> CP | BUSINESS 2: 231,866,640 before, 231,866,640 after (like for like)". The guard's sanity list still names Plume's BUSINESS 1 as a headline that held a value and now holds none on the dumps. That line is true. It clears when a deposits history on or before 2026-10-13 exists (blocker 2). It was not put on any allowlist. If Jake prefers no open line, the other choice is to leave RWA on chain in BUSINESS 1 and add vault deposits as a third slot until the history is wired. That is a one-line change to `BUSINESS_SLOTS`.

## 9. Laptop lines

PowerShell 5.1, from the repo root, in order. PL1 and PL3 to PL5 read only. If a line prints something else, stop and paste it back.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze
New-Item -ItemType Directory -Force logs | Out-Null

# PL1. READ-ONLY: Plume's rows before the run
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for m in ("fees_native_tokens", "tvl_usd", "rwa_defillama_usd", "vault_fees_usd", "vault_supply_side_usd",
          "vault_revenue_usd_defillama", "vault_deposits_usd"):
    print(m, c.execute("SELECT COUNT(*), MIN(substr(date,1,10)), MAX(substr(date,1,10)) FROM metrics "
                       "WHERE project='Plume' AND metric=?", (m,)).fetchone())
'@ | python -

# PL2. THE RUN: Plume only. The first read of the three plume-vaults series stores 455 days of history.
python token_metrics.py --project Plume 2>&1 | Tee-Object logs\r42b_plume_run.txt | Select-Object -Last 15

# PL3. READ-ONLY: what the run stored
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for m in ("vault_fees_usd", "vault_supply_side_usd", "vault_revenue_usd_defillama", "vault_deposits_usd"):
    print(m, c.execute("SELECT COUNT(*), MIN(substr(date,1,10)), MAX(substr(date,1,10)), ROUND(SUM(value)), "
                       "MIN(source) FROM metrics WHERE project='Plume' AND metric=?", (m,)).fetchone())
print("90 days to 2026-12-02:", c.execute(
    "SELECT COUNT(*), ROUND(SUM(value)) FROM metrics WHERE project='Plume' AND metric='vault_fees_usd' "
    "AND substr(date,1,10) BETWEEN '2026-09-04' AND '2026-12-02'").fetchone())
for r in c.execute("SELECT ts, status, substr(message,1,150) FROM run_log WHERE project='Plume' AND "
                   "(message LIKE '%plume-vaults%' OR message LIKE '%vault_deposits_usd%') ORDER BY ts DESC LIMIT 8"):
    print(r)
for r in c.execute("SELECT metric, reason, action, COUNT(*) FROM review_queue WHERE project='Plume' AND "
                   "metric LIKE 'vault_%' GROUP BY metric, reason, action"):
    print("review:", r)
'@ | python -

# PL4. READ-ONLY: Plume's rows in the workbook the run built
@'
import openpyxl
wb = openpyxl.load_workbook("token_metrics_audit.xlsx", read_only=True)
want = ("Plume|fees_usd", "Plume|vault_fees_usd", "Plume|fees_total_usd", "Plume|revenue_usd",
        "Plume|vault_revenue_usd_defillama", "Plume|vault_deposits_usd", "Plume|tvl_usd")
for row in wb["Data"].iter_rows(values_only=True):
    if row[0] in want:
        print(row[0], "| latest", row[8], "| now", row[9], "| Q0", row[11], "| source", str(row[6])[:50])
'@ | python -

# PL5. READ-ONLY: the done-check, Plume's lines
python done_check.py --verbose 2>&1 | Out-File -Encoding utf8 logs\r42b_done_check.txt
Select-String -Path logs\r42b_done_check.txt -Pattern "^done check|^Plume|^DONE CHECK" -Context 0,16

# PL6. THE RE-DUMP, its check, commit and push
python dump_fixture.py --project Plume
python exempt_dump.py --project Plume
python -c "import json; p=json.load(open('fixtures/real_plume.json', encoding='utf-8')); m=[r for r in p['metrics'] if r['metric'].startswith('vault_')]; print(p['meta']['asof'], bool(p['meta'].get('asof_exempt')), len(m), sorted({r['metric'] for r in m}))"
git add fixtures/real_plume.json
git commit -m "R42b: Plume re-dumped live after the vault wiring (plume-vaults fees, vault deposits)"
git push origin claude/post-freeze
```

What each line should print:

- **PL1.** `fees_native_tokens`, `tvl_usd` and `rwa_defillama_usd` each with a count above 300 and a last date of yesterday or today. The four `vault_` lines print `(0, None, None)`.
- **PL2.** The run's usual closing lines. No traceback. If another run holds the store it prints one line and exits with code 76. Run it again when that run ends.
- **PL3.**
  - `vault_fees_usd (454, '2025-09-05', '2026-12-03', about 6430000.0, 'defillama:plume-vaults')` if the run is on 2026-12-04 UTC. A day later both dates shift by a day. The count is 454 because DefiLlama does not serve 2025-12-12. The row dated the day of the run is not stored.
  - `vault_supply_side_usd` with the same count, dates and sum.
  - `vault_revenue_usd_defillama` with the same count and dates and a sum of `0.0`.
  - `vault_deposits_usd (1, <today>, <today>, about 217000000.0, 'scrape:api.nest.credit')`.
  - `90 days to 2026-12-02: (90, 2988265.0)`. A small difference means DefiLlama restated a day. Paste it back.
  - Run-log lines with status `ok` naming `vault_fees_usd = plume-vaults:dailyFees`, `vault_supply_side_usd = plume-vaults:dailySupplySideRevenue`, `vault_revenue_usd_defillama = plume-vaults:dailyRevenue` and `vault_deposits_usd=217,...`.
  - No `review:` line with `out_of_bounds`. A `change_threshold` line is a flag on a stored row, not a refusal.
- **PL4.** Seven lines. `fees_total_usd` Q0 equals `fees_usd` Q0 plus `vault_fees_usd` Q0, about $2.97M. `revenue_usd` Q0 equals `fees_usd` Q0. `vault_revenue_usd_defillama` Q0 is 0. `vault_deposits_usd` now is about 217,000,000. `tvl_usd` now is the chain TVL, about 0.8M.
- **PL5.** The first line names the as-of day. Then Plume's line and its cells. Paste the Plume block back: it is the list of what still blocks a freeze.
- **PL6.**
  - `wrote dumps\real_plume.json — metrics <n>, review_queue <n>, ...; as of <today> on <commit>`.
  - `dumps\real_plume.json -> fixtures\real_plume.json: asof <today> marked asof_exempt; <n> run id(s) -> <id>; <n> metric rows unchanged`. If it prints REFUSED, do not commit. Paste it back.
  - The check prints `<today> True <about 1200> ['vault_deposits_usd', 'vault_fees_usd', 'vault_revenue_usd_defillama', 'vault_supply_side_usd']`. The dump keeps 400 days, so each DefiLlama series holds about 399 rows and deposits holds 1.
  - The commit carries `fixtures/real_plume.json` only.

**No backfill command is needed for the fees.** The DefiLlama adapter stores 455 days the first time it reads a component series. **No backfill exists for the deposits.** That is blocker 2 in section 8.

## 10. Decisions for Jake

1. **Deposits history.** Approve a small reader for Plume's own `/v1/vaults/tvl-history`, or accept a unit of demand that starts on the day of the first run. Recommendation: approve it. Without it the cell cannot be frozen with a value.
2. **Plume's own cut.** Ask Plume who owns each vault's fee payout address and what share of each fee is Plume's.
3. **"Protocol revenue 0".** Confirm it means the vault leg. Gas revenue is kept.
4. **The TVL column.** Keep the chain's TVL with vault deposits as the unit of demand, or put deposits under TVL as a declared handover.
5. **One fees definition.** Fees ÷ FDV and the Fees Δ columns now read gas plus vault yield, so Plume's Fees ÷ FDV goes from 0.012% to 4.7% on the dump. The other choice is NEAR's: keep those cells on gas and show the total only on the S13 line. Then Business "Fees, last 90 days" would stay at $6k.
6. **The FROZEN_REVISABLE date.** 2027-05-31 as proposed, or 2027-04-30.
7. **The slot.** Vault deposits sit in BUSINESS 1 now, so the live workbook shows them as the unit of demand from the first run. On the dumps the cell is empty until the history exists. The other choice is a third slot until then (section 8, item 6).

## 11. Tests and checks run

- `tests/test_adapters.py`, `tests/test_r11_near.py`, `tests/test_r22_plume.py`, `tests/test_r18_plume.py` and `tests/test_r17_geodnet_aethir_plume.py`, two workers: 725 passed.
- Three pins were updated because of this change. `test_r22_plume.py`: Plume's FEES line reads `fees_total_usd`. `test_r11_near.py`: Plume is the third project with S13 components. `test_adapters.py`: the fee-per-transaction test uses Near as the generic case and checks Plume's declared legs.
- The DefiLlama fees adapter was run dry for Plume against the live API, storing nothing. It returned the three series with 455 rows each, source `defillama:plume-vaults`. Validation dropped only the three rows dated that day. No row was refused.
- The sources.yaml JSON reader was run once against `api.nest.credit/v1/vaults/stats`. It read `data.totalTvl`.
- Workbook builds on the fifteen dumps: at head and after with the scratch rows, each read for all 18 frozen projects; then Plume alone without the deposits row and on the committed dumps.
- One edit came after the frozen check: fee per transaction reads the gas as `revenue_usd`. It is keyed on Plume. Plume was rebuilt after it, with the scratch rows and on the committed dumps. Only the two texts that name what the cell divides differ, and the value is $0.000347898 in every build.
- The measuring-point guard on the changed code (section 8, item 6). It was run before the last edit, which only changed how fee per transaction names the gas. Fee per transaction is not a guard headline.
- `METRICS.md` is stale at head. `generate_metrics_doc.py --check` fails on text from the R42 GEODNET and Maple lanes. This lane changes nothing in it and did not regenerate it.

## Could not verify

- **Who owns the fee payout wallets.** Unlabelled. Unknown.
- **Why DefiLlama's fee slot reads 0.** The adapter's source was read. The accountants' state was not read on chain in this lane.
- **Plume's terms for its API.** Not found on the API host and not read.
- **The live store.** Nothing here reads it. The laptop lines do.
- **The guard at head.** The guard was run to the end on the changed code only. That OriginTrail's two lines are already open at head is taken from the R42b lead block in `config.py`, not from a run.
- **The full gate.** Not run, as instructed. Only the touched test files were run (section 11).
