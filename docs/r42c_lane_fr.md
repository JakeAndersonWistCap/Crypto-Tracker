# R42c lane FR — fees: all business legs

Jake's rule, 2026-12-04: "a project's fees are all the fees its businesses collect, even when it runs more than one business." Every fees cell reads the sum of all legs. Each leg stays its own series, the way Plume is built (R42b lane PL).

Read 2026-12-04, keyless, user agent `token-metrics-check/1.0`. `api.llama.fi/robots.txt` answers 404, so nothing is disallowed (RFC 9309).

## The short answer

- **NEAR's fees line is now gas plus NEAR Intents on every fee cell.** On the dumps (as of 2026-10-13) Business "Fees, last 90 days" goes from $283,099 to $15,716,155. Live it should read about $21.7M to $21.9M, not $397.7k.
- **Chainlink had the same gap.** Its Master and A-tab fee cells read the fee aggregator alone. They now read every service: the aggregator, CCIP 1.2/1.5, VRF v2.5 and the Automation premium. On the dumps that is $15,083,573 to $15,229,630.
- **Pendle has the gap too, but it is not wired.** Boros fees are stored and left out of the live line. The committed Pendle dump still holds DefiLlama's parent series, which already includes Boros. Summing Boros there would count it twice in every frozen Pendle cell. Pendle needs a re-dump first.
- **Five legs have no stored series.** NEAR Perps, HyperEVM gas, Unichain, Ethereum blob fees and World Mobile's telecom revenue. Each is listed with its likely source. No reader was built.
- **Three cells stay on the gas, by definition.** NEAR's fee per transaction and A4's burn mechanism (measured burn share, fees required for crossover, governance lever). Subsidy cover was never a fee cell on NEAR. It reads revenue.
- **Frozen projects.** NEAR moves 51 cells and Chainlink 16. Every one is declared. The other 16 frozen projects do not move by one cell. No rank moves.
- **Revenue and holder revenue are unchanged.** Section 4 lists where a leg's revenue is missing in the same way.

## 1. NEAR

### What was wired

The template is Plume's. One summed line, its legs kept as their own series, and every fee cell of the row reading the line.

| Piece | Hook | What it does |
|---|---|---|
| The line | `FEES_TOTAL["Near"]` (since R1, unchanged) | `fees_total_usd` = `fees_usd` (gas, DefiLlama `near`) + `intents_fees_usd` (DefiLlama `near-intents`). A day counts only where both legs hold a row. |
| One fees definition | `MASTER_FEES_OVERRIDE["Near"]`, `METRIC_ALIASES[("Near", "fees_usd")]` | Fees Q0 on Master and the A-tabs, Fees ÷ FDV, Fees ÷ issuance, the Fees Δ columns and the fee trends read the line. The number is labelled "gas + NEAR Intents". |
| The legs on the S13 line and Flows | `S13_COMPONENTS["Near"]`, `VALUE_FLOW_COMPONENTS` (since R11, unchanged) | Gas and Intents each show as their own line. |
| Cells kept on the gas | `FEE_CELLS_OWN_SERIES["Near"]` (new), `build_workbook._own_series` | Fee per transaction and A4's burn mechanism read `fees_usd` under its own name. |

R1's precedent kept Fees Q0, Fees ÷ FDV and the Fees Δ columns on gas and showed the total only on the S13 line, the gross payout ratio and Flows. Jake's rule overrides it.

### Which cells stay on the gas, and why

| Cell | Kept on | Why |
|---|---|---|
| Fee per transaction | gas | It divides fees and transactions of one layer (D, Jake 2026-10-05). An Intents fee is charged on a swap's notional by the protocol and the front ends. It is not gas paid by a NEAR transaction. |
| A4 Burn as share of fees (measured) | gas | NEAR's burn is a rule on gas. The config says "GAS BURN ONLY, and nothing to do with Intents". The documented share beside it is a share of the gas, and so is the implied burn. On the line the measured share would read 1.4% beside a documented 100%. |
| A4 Fees required for crossover, Governance lever | gas | Both are priced at the measured burn share on the same row. On the line they would read $7.07B and 1.36 at a share the row does not show. |
| Subsidy cover | revenue (unchanged) | Its numerator on NEAR is revenue from every stream (`SUBSIDY_REVENUE_METRIC`, R11.5). It is not a fee cell. |
| Market share, second basis (chain fees vs 13 chains) | gas (unchanged) | A peer comparison of chain gas. Intents are not chain fees. |

**A decision for Jake.** The three A4 cells could follow the line instead. On the dumps that reads 1.4%, $7.07B and 1.36. Then the governance lever would say NEAR must burn 136% of all its fees to reach crossover. That is a real lever, because the Intents fees are bought back and held, not burned. It was not wired, because the measured share would then sit beside a documented share of a different base.

**Fees ÷ issuance follows the line.** G13 2 names it among the cells one definition covers, as for World Mobile. It goes from 0.0132 to 0.734. If Jake reads it as a chain-security ratio (do the chain's own fees pay for its validators?), it would stay on the gas instead.

### Before and after, NEAR's headline cells (dumps, as of 2026-10-13)

| Cell | Before (gas) | After (gas + Intents) |
|---|---|---|
| Business: Fees, last 90 days | $283,099 | **$15,716,155** |
| Master: Fees Q0 | $283,099 | $15,716,155 |
| Master: Fees ÷ FDV (annualised) | 0.0175% | 0.974% |
| Master: Fees ÷ issuance | 0.0132 | 0.734 |
| Master: Fees Δ30d / Δ3m / Δ6m / Δ9m | +264% / +95% / +12% / −45% | +72% / +68% / +33% / +0.1% |
| CP: FEES Q0 (S13 line 1) | $15,716,155 | $15,716,155 (unchanged) |
| Fee per transaction | $0.00421 | $0.00421 (unchanged) |
| A4: Burn share of fees | 78.6% | 78.6% (unchanged) |

The 89-day window holds $283,099 of gas and $15,433,056 of Intents fees.

**What the dumps show and what live should show.** The fixture is dated 2026-10-13. Jake's $397.7k and $21.32M are from his live store. DefiLlama read on 2026-12-04 gives, over the 89 days to 2026-12-02 (the workbook's window for an as-of of 2026-12-03):

| Leg | DefiLlama, 89 days to 2026-12-02 | Jake's store |
|---|---|---|
| Gas (`near`) | $397,677 | $397.7k |
| NEAR Intents (`near-intents`) | $21,500,464 | $21.32M |
| Fees line | $21,898,141 | about $21.72M |

So live, Business "Fees, last 90 days" should read about $21.7M to $21.9M. The Intents difference is DefiLlama restating recent days after Jake's run, or his run reading them early. R13's morning-reads note saw the Intents series at 4–8% of final on some mornings.

Every NEAR cell that moves is in section 3.

## 2. The 20-project survey

**In scope.** The 20 projects with a committed dump: the 18 frozen ones, Plume and OriginTrail. The other 11 in `config.PROJECTS` (Bitcoin, Tron, Canton, Injective, Zcash, peaq, Render, Bittensor, Venice AI, Virtuals, PancakeSwap) have no dump and are out of the tracker's current phase. Their cells did not move either (checked on the same builds). World Mobile is parked for credibility but frozen, so it is in.

**How the legs were found.** DefiLlama's own listing (`/overview/fees`, read 2026-12-04) for every child under each project's parent, then each project's config: component slugs, `FEES_TOTAL`, `FEES_NET`, `customer_revenue_components`, `S13_COMPONENTS`, `REVENUE_TOTAL`, and every fee-like series in each dump.

**Double counting.** A parent slug that already includes a child must not be summed with it. That rules out three sums: Chainlink's Requests (inside the `chainlink` parent, P3-3a), CCIP 1.6/2.0 (inside the aggregator core) and Pendle's Boros on the dumps (inside the `pendle` parent the dump was read from).

| Project | Business legs with fees | In the fees line before | After | Declared moves | Gap, with likely source |
|---|---|---|---|---|---|
| Aave | V2, V3, V4, Arc (children of `parent#aave`) | yes (`aave` parent) | yes | 0 | Aave Labs' front-end swap fees (DefiLlama `aave-labs`: "All revenue is collected by Aave Labs. No revenue share to AAVE token holders"). A company's fee, not the protocol's. Listed for Jake. Not wired. |
| Aerodrome | V1, Slipstream (`parent#aero-protocol`) | yes | yes | 0 | none. The on-chain voter rewards are the same fees measured on chain, not a second leg. |
| Aethir | GPU compute | yes (DefiLlama `aethir` on Master; first-party customer revenue on S13) | unchanged | 0 | none. Two sources for one leg, not two legs. |
| Chainlink | aggregator core (Staking/aggregator + Requests), CCIP 1.2/1.5, VRF v2.5, Automation v2.3 premium | **core only** | **all four** (`customer_revenue_usd`) | 16 | Data Streams, SVR, Functions and off-chain enterprise revenue are not measured (already named in config). |
| Ether.fi | Stake, Liquid, Borrowing Market, Cash (`parent#ether-fi`) | yes, net of the Cash cashback | unchanged | 0 | none. The cashback netting is Jake's decision (R14 decision 3, R15). It is not a leg left out. Not changed. |
| Ethereum | gas (Blockscout base + priority) | yes | yes | 0 | **Blob fees.** No blob-fee series is stored. Likely source: Blockscout or blobscan blob-fee stats. DefiLlama `ethereum` includes blobs. |
| Fluid | Lending, Lite, DEX, DEX Lite (`parent#fluid`) | yes | yes | 0 | none |
| GEODNET | data subscriptions | yes | yes | 0 | none |
| Hyperliquid | Perps, Spot, HLP, Outcomes (`parent#hyperliquid`) | yes | yes | 0 | **HyperEVM gas.** DefiLlama lists `hyperliquid-l1` outside the parent ($2.25M over the 90 days to 2026-12-02). It is stored only in HYPE, as ASXN's tier-3 cross-check. Likely source: DefiLlama `hyperliquid-l1` as a component slug. The AQAv2 reserve yield is a revenue leg, not a user-paid fee. See section 4. |
| Maple | Maple (`parent#maple-finance`, one child) | yes | yes | 0 | none |
| Morpho | Blue, Midnight (`parent#morpho`) | yes | yes | 0 | none |
| NEAR | gas, NEAR Intents | **gas only** | **gas + Intents** | 51 | **NEAR Perps** (DefiLlama `near-perps`, under `parent#near-protocol`, from 2026-06-08). Builder-code fees on Hyperliquid perps, $280k over the 90 days to 2026-12-02. Likely source: DefiLlama `near-perps` as a component slug. |
| OriginTrail | publishing fees | yes | yes | 0 (not frozen) | none |
| Pendle | Pendle V2, Boros (`parent#pendle`) | V2 only, live | **not wired** | 0 | **Boros is stored (`boros_fees_usd`) and found.** Not wired: the dump double-counts it (below). $141,558 over the 90 days to 2026-12-02. |
| Plume | gas, Nest vaults | yes since R42b | yes | 0 (not frozen) | none new. On the dumps the line reads BLOCKED until Plume is re-dumped (R42b). |
| Pyth | Core, Pro, Entropy, Express Relay (`parent#pyth`) | yes | yes | 0 | none |
| Sky | Sky's accounting (Block Analitica gross revenue) | yes | yes | 0 | Not checked: whether Block Analitica's figure holds the Spark Star's own revenue (`parent#spark` on DefiLlama). |
| Solana | gas (base + priority) | yes | yes | 0 | Jito MEV tips go to validators and stakers through Jito, not to the protocol. Not counted as a Solana leg. Listed only. |
| Uniswap | V1–V4 (`parent#uniswap`) | yes | yes | 0 | **Unichain sequencer fees** (DefiLlama `unichain`, $30,251 over the 90 days to 2026-12-02). Under UNIfication 85% go to the Net Fee Splitter and on to the UNI burn. Uniswap Labs' interface fee is a company's (config: "in NONE of the three lines"). About $0 since 2026-01. |
| World Mobile | own-chain gas | yes | yes | 0 | **Telecom revenue.** No daily source (R41 lead). DefiLlama `world-mobile-token` is the same chain gas, not a second leg. |

### Pendle: why Boros is not wired

- **Live, Boros is left out.** Since D3-5a, `fees_usd` is read from the `pendle-v2` child, and since D4-5 it is Pendle's own epoch fees. Boros is on its own line (`boros_fees_usd`, the CP cell "Boros fees Q0").
- **On the dumps, Boros is already in.** `fixtures/real_pendle.json` was dumped on 2026-10-13, before D3-5a (2026-10-26). Its `fees_usd` is DefiLlama's parent `pendle`, which is V2 + Boros on every day (D3-5a: parent − V2 − Boros = 0).
- **Wiring it now would freeze a double count.** Every frozen Pendle fee cell would be declared at a value with Boros counted twice, about $100k on $1.78M.
- **The lines are ready** (config, the R42c lane FR block, item 3). The order is: re-dump Pendle, declare its fee moves from the re-dump, then apply the Boros line and declare again. Pendle's Fees Δ columns read `fees_usd_defillama` (P2c-6 one basis). That basis needs the Boros leg too. That is part of the same decision.

## 3. Every cell that moves (dumps, as of 2026-10-13)

The builds: `project_freeze._build`'s path on the 15 committed dumps (`tests/real_dump.to_store`, `pin_frozen_probe`), at head 8d72c75 and after this lane. Each project's cells were read with `project_freeze.cells`, and each frozen project was judged with `project_freeze.undeclared`.

| Project group | Cells that differ, head vs after |
|---|---|
| NEAR (frozen) | 51 of 629, all declared |
| Chainlink (frozen) | 16 of 496, all declared |
| The other 16 frozen projects | 0 of 7,400 |
| Plume, OriginTrail (not frozen) | 0 of 339, 0 of 275 |
| The 11 projects without a dump | 0 |

**How to read NEAR's A1 rows keyed "Symbol", "Circulating supply (used, tokens)" and the like.** NEAR has two rows on the A1 tab. The second is the monthly block "Fees ÷ issuance by month" under the main table. `project_freeze.cells` keys its cells by the main table's column headers, so those 12 keys (including three keyed "Trend — a1_…") are Fees ÷ issuance for one month each. They move with the line, like the quarterly Fees ÷ issuance cells.

**No rank moves.** No "Rank in" or Archetype key cell differs for any project. NEAR is unranked (its Archetype key reads "history filling - forms on 2028-03-30"; secondary on A3 and A4). Chainlink is ranked on A2 (rank 2, key 2.82) by customer revenue ÷ emissions, which already read every service; its A3 key and rank (secondary) do not move.

**Cells kept on their own series, built and checked.** An intermediate build without the hook moved six more NEAR cells: A4's burn share (78.6% to 1.4%), fees required for crossover ($127,298,739 to $7,066,950,860) and the governance lever (75.6 to 1.36), each on audit and reader. It also moved two Chainlink A2 leg cells that must show their leg, not the line: "of which payments collected at the fee aggregator" ($15,083,573 to $15,229,630) and "Reserve inflow ÷ payments collected at the aggregator" (0.9527 to 0.9435). The final build keeps all eight at their head values. The final build's moved set is exactly the intermediate one less these eight.

### Chainlink (16 cells)

| Workbook and tab | Cell | Before | After |
|---|---|---|---|
| audit A3 Revenue Buyback | Fees Q0 ($) | 15,083,573 | 15,229,630 |
| audit A3 Revenue Buyback | Fees ÷ FDV (annualised) | 0.00478821 | 0.00483457 |
| audit CP Comparability | Payout ratio — gross = credited holder value ÷ fees | 0.952654 | 0.943518 |
| audit CP Comparability | Supplier payout, fees only = (fees − revenue) ÷ fees, per covered day | 0.0394205 | 0.0486328 |
| audit Master | Fees Q0 ($) | 15,083,573 | 15,229,630 |
| audit Master | Fees ÷ FDV (annualised) | 0.00478821 | 0.00483457 |
| audit Master | Fees Δ30d | -0.0184102 | -0.0163072 |
| audit Master | Fees Δ3m | 0.0475395 | 0.0555641 |
| audit Master | Fees Δ6m | -0.0359518 | -0.0283714 |
| audit Master | Fees Δ9m | -0.0475602 | -0.040149 |
| audit Master | Trend — master_fees_fdv_annualised (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▲ · +6%/yr (4Q) · 3/4 improved · QoQ -32.4% | ▲ · +7%/yr (4Q) · 3/4 improved · QoQ -31.9% |
| audit Master | Trend — master_fees_q0 (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▼ · -10%/yr (4Q) · 2/4 improved · QoQ +3.6% | ▼ · -9%/yr (4Q) · 2/4 improved · QoQ +4.4% |
| reader A3 Revenue Buyback | Fees ÷ FDV, a year | 0.00478821 | 0.00483457 |
| reader A3 Revenue Buyback | Fees, last 90 days | 15,083,573 | 15,229,630 |
| reader Business | Fees, last 90 days | 15,083,573 | 15,229,630 |
| reader Comparison | Fees ÷ FDV, a year | 0.00478821 | 0.00483457 |

### Near (51 cells)

| Workbook and tab | Cell | Before | After |
|---|---|---|---|
| audit A1 Infrastructure | Circulating supply (used, tokens) | 0.0295668 | 1.60654 |
| audit A1 Infrastructure | Detail — Community staking pool rate (communityBase emission ÷ community principal; the blend's community leg) | 0.0105056 | 0.562902 |
| audit A1 Infrastructure | Detail — NEAR still UNVESTED in lockup contracts (tokens, latest; out of circulating where idle, off the float where staked) | 0.0291671 | 1.05215 |
| audit A1 Infrastructure | FEES ÷ ISSUANCE (x) — key ratio | 0.0132209 | 0.733953 |
| audit A1 Infrastructure | Fees Q0 ($) | 283,099 | 15,716,155 |
| audit A1 Infrastructure | Fees ÷ issuance at Q1 (−3m window) | 0.00992314 | 0.638359 |
| audit A1 Infrastructure | Fees ÷ issuance at Q2 (−6m) | 0.0256238 | 1.20402 |
| audit A1 Infrastructure | Fees ÷ issuance at Q3 (−9m) | 0.0302609 | 0.921919 |
| audit A1 Infrastructure | Fees Δ30d | 2.64411 | 0.721394 |
| audit A1 Infrastructure | Fees Δ3m | 0.95092 | 0.683571 |
| audit A1 Infrastructure | Fees Δ6m | 0.123644 | 0.327533 |
| audit A1 Infrastructure | Fees Δ9m | -0.450461 | 0.00137049 |
| audit A1 Infrastructure | Market cap ($) | 0.0294447 | 1.02986 |
| audit A1 Infrastructure | Price — spot ($) | 0.0319122 | 0.977015 |
| audit A1 Infrastructure | Symbol | 0.0373708 | 1.38662 |
| audit A1 Infrastructure | TOTAL YIELD — stakers = validator staking yield − net inflation − issuer releases (annual; rewards and foundation releases paid from issu… | 0.00910331 | 0.641862 |
| audit A1 Infrastructure | Total yield — non-stakers = − (net inflation + issuer releases) (annual) | 0.0134892 | 0.869765 |
| audit A1 Infrastructure | Trend — a1_fees_issuance (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▼ · -75%/yr (4Q) · 2/4 improved · QoQ +33.2% | ▼ · -41%/yr (4Q) · 3/4 improved · QoQ +15.0% |
| audit A1 Infrastructure | Trend — a1_total_yield_holders (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | 0.0179502 | 0.526915 |
| audit A1 Infrastructure | Trend — a1_total_yield_stakers (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | 0.00961602 | 0.81297 |
| audit A1 Infrastructure | Trend — a1_validator_yield (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | 0.0101829 | 0.626756 |
| audit A1 Infrastructure | VALIDATOR STAKING YIELD (annual) — securing the chain, NOT a protocol revenue share | 0.00894315 | 0.914798 |
| audit A3 Revenue Buyback | Fees Q0 ($) | 283,099 | 15,716,155 |
| audit A3 Revenue Buyback | Fees ÷ FDV (annualised) | 0.000175407 | 0.00973768 |
| audit A4 Permanent Burn | Fees Q0 ($) | 283,099 | 15,716,155 |
| audit CP Comparability | BUSINESS 3 — core usage (a stock: now; a flow: Q0 annualised over its covered days) | 1,161,024 | 64,453,894 |
| audit CP Comparability | Trend — cp_business_3 (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▼ · -61%/yr (4Q) · 1/4 improved · QoQ +95.1% | ▼ · -9%/yr (4Q) · 2/4 improved · QoQ +68.4% |
| audit Master | Fees Q0 ($) | 283,099 | 15,716,155 |
| audit Master | Fees ÷ FDV (annualised) | 0.000175407 | 0.00973768 |
| audit Master | Fees ÷ issuance ($, Q0; issuance at each day's price) | 0.0132209 | 0.733953 |
| audit Master | Fees Δ30d | 2.64411 | 0.721394 |
| audit Master | Fees Δ3m | 0.95092 | 0.683571 |
| audit Master | Fees Δ6m | 0.123644 | 0.327533 |
| audit Master | Fees Δ9m | -0.450461 | 0.00137049 |
| audit Master | Trend — master_fees_fdv_annualised (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▼ · -91%/yr (4Q) · 0/4 improved · QoQ -22.9% | ▼ · -79%/yr (4Q) · 1/4 improved · QoQ -33.5% |
| audit Master | Trend — master_fees_issuance_q0_issuance_at_each_day_s_price (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▼ · -75%/yr (4Q) · 2/4 improved · QoQ +33.2% | ▼ · -41%/yr (4Q) · 3/4 improved · QoQ +15.0% |
| audit Master | Trend — master_fees_q0 (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▼ · -61%/yr (4Q) · 2/4 improved · QoQ +92.9% | ▼ · -10%/yr (4Q) · 2/4 improved · QoQ +66.5% |
| reader A1 Infrastructure | Fees ÷ FDV, a year | 0.000175407 | 0.00973768 |
| reader A1 Infrastructure | Fees ÷ issuance, Q0 (interim) | 0.0132209 | 0.733953 |
| reader A1 Infrastructure | Fees ÷ issuance, latest | 0.0132209 | 0.733953 |
| reader A1 Infrastructure | Fees ÷ issuance, qtr change | 0.332328 | 0.149749 |
| reader A1 Infrastructure | Fees ÷ issuance, −1 qtr | 0.00992314 | 0.638359 |
| reader A1 Infrastructure | Fees ÷ issuance, −2 qtrs | 0.0256238 | 1.20402 |
| reader A1 Infrastructure | Fees ÷ issuance, −3 qtrs | 0.0302609 | 0.921919 |
| reader A1 Infrastructure | Fees, last 90 days | 283,099 | 15,716,155 |
| reader A3 Revenue Buyback | Fees ÷ FDV, a year | 0.000175407 | 0.00973768 |
| reader A3 Revenue Buyback | Fees, last 90 days | 283,099 | 15,716,155 |
| reader A4 Permanent Burn | Fees ÷ FDV, a year | 0.000175407 | 0.00973768 |
| reader A4 Permanent Burn | Fees, last 90 days | 283,099 | 15,716,155 |
| reader Business | Fees, last 90 days | 283,099 | 15,716,155 |
| reader Comparison | Fees ÷ FDV, a year | 0.000175407 | 0.00973768 |

## 4. Revenue and holder revenue: legs missing in the same way

Nothing was changed. Where a leg's revenue is missing:

| Project | Leg | Revenue line | Note |
|---|---|---|---|
| NEAR | NEAR Perps | missing | DefiLlama books the builder-code fees as revenue ("Builder code revenue"). No stored series. |
| Hyperliquid | HyperEVM gas | missing from revenue and holder revenue | DefiLlama: "All HyperEVM gas fees are burned". The priority-fee burn is measured in tokens on A1's burn (`hyperevm_priority_burn_tokens`). The base-fee burn has no address. |
| Hyperliquid | USDH reserve yield | missing | Already named in config (R7B.C2): no on-chain route or published series. |
| Uniswap | Unichain net fees | missing from revenue | DefiLlama `uniswap` revenue does not hold them. The UNI they buy and burn lands at 0x…dEaD and so may already be in holder revenue. |
| Pendle | Boros | out by Jake's decision (C16: "never summed into revenue") | Not a gap. |
| Plume | the vaults | 0 until a Plume take rate is sourced (R42b open question) | Not a gap of this kind. |
| Chainlink | CCIP 1.2/1.5, VRF, Automation | not revenue by design | They pay node operators, not the Reserve. A3's revenue is the Reserve inflow. |
| Aave | Aave Labs front-end fees | not the protocol's | Aave Labs keeps them (DefiLlama). |
| Ethereum | blob fees | not checked | The burn-based revenue holds the blob burn if the burn is read from supply. Not verified here. |

## 5. Frozen projects and the guard

| Check | Result |
|---|---|
| Frozen projects with an undeclared move, at head | 0 of 18 |
| Frozen projects with an undeclared move, after this lane (final build, declarations in) | **0 of 18** |
| Frozen cells that differ, head vs after | 67 of 8,525: NEAR 51, Chainlink 16, all declared |
| A frozen VALUE that moved and is not a fee cell or a ratio reading fees | none |
| Rank or Archetype key cells that moved | none |
| Non-frozen projects' cells that differ | 0 (Plume, OriginTrail and the 11 without a dump) |

**What moved, by kind** (all fee cells or ratios that read fees):

- **NEAR:** Fees Q0 (Master, A1, A3, A4; reader A1, A3, A4, Business), Fees ÷ FDV (Master, A3; reader A1, A3, A4, Comparison), Fees ÷ issuance (Master, A1 key ratio, its three back quarters, the reader's six cells, the twelve months of the A1 monthly block), the Fees Δ columns (Master and A1), the reader's fees growth, the three fee trends, the A1 fees ÷ issuance trend, CP BUSINESS 3 (fees annualised) and its trend. The A1 detail rows keyed "Total yield", "Validator staking yield" and the like are the monthly fees ÷ issuance block (section 3).
- **Chainlink:** Fees Q0 (Master, A3; reader A3, Business), Fees ÷ FDV (Master, A3; reader A3, Comparison), the Fees Δ columns, the two fee trends, the gross payout ratio (credited holder value ÷ fees) and the fees-only supplier payout ((fees − revenue) ÷ fees).

**The declarations.** One block at the end of `config.py`, banner "ROUND 42c — LANE FR (fees: all business legs)". `_R42FR_MOVES` holds every moved cell with the value it now reads. `declare_later_move(project, key, to, why, "2026-12-04")` records each, so a cell declared earlier keeps its earlier step on record. The baselines (`tests/fixtures/frozen_*.json`) are not rewritten. That is `project_freeze.py --write` after Jake approves.

**The measuring-point guard.** `python measuring_guard.py --compare tests/fixtures/guard_baseline.json` on the final code:

- 2 violations: OriginTrail's two FREE FLOAT headlines (A2 and CP). Those are the two the R42b lead block leaves open. Nothing new.
- No BASIS line. The lane stores no new series and changes no source; it changes which series a cell reads. So `config.DECLARED_COMPONENTS` needs no entry.
- Listed, not counted: Plume's declared BUSINESS 1 → 2 rename (R42b). The sanity list's three lost headlines are OriginTrail's two and Plume's BUSINESS 1, all from before this lane.
- `tests/fixtures/guard_baseline.json` was not touched.

## 6. Open issues

1. **Flows' "Fees paid by customers" does not follow `MASTER_FEES_OVERRIDE`.** `build_workbook.flow_statements` reads `config.fees_headline_metric`, which knows `FEES_TOTAL` but not the aliases. NEAR's and Plume's Flows read their lines. Chainlink's Flows still reads the aggregator core ($15,083,573 on the dumps). The same is true at head for Ether.fi (gross, while R15 says net), Ethereum (DefiLlama, while R20 says Blockscout) and World Mobile. A one-line fix is `series["fees"] = config.metric_alias(name, config.fees_headline_metric(name))`. It was not made: it moves four projects' Flows lines, three of them outside this rule. Flows is not a frozen tab. Jake to decide.
2. **NEAR's BUSINESS 3 is fees.** `BUSINESS_SLOTS["Near"]` names `fees_usd`, so the slot now reads the line ($1.16M a year to $64.45M a year on the dumps). Its "series, unit, source" text still says `fees_usd ($ a year)`. The value is declared. The text did not move.
3. **Pendle needs a re-dump** before Boros can be wired (section 2).
4. **Five gaps need a read.** Each would be a DefiLlama component slug through the existing fees adapter (`defillama_component_slugs`) except Ethereum's blob fees and World Mobile's telecom revenue. The component slugs are no new reader. But on the committed dumps the new leg holds no rows, so every fee cell of that project would read BLOCKED until it is re-dumped, as Plume's do. On a frozen project that is a declared move of every fee cell to BLOCKED. Not done without Jake.
5. **Decisions for Jake** (section 1): the three A4 burn cells on gas or on the line; Fees ÷ issuance on the line or on gas.

## 7. Tests

- **Run, two workers:** `tests/test_adapters.py`, `tests/test_r20_eth.py`, `tests/test_r15_round.py`, `tests/test_round_g11.py`, `tests/test_r18_chainlink.py`, `tests/test_r10_near.py` and `tests/test_r11_near.py`. 816 passed and 1 failed. The failure was a pin of this change. After the pin update `tests/test_r20_eth.py` passed in full (45).
- **Two pins updated, both in `tests/test_r20_eth.py`.** Each used NEAR as the "a project whose fee cell is not aliased" example. They now use Uniswap. Each also asserts NEAR's new reading: `metric_alias("Near", "fees_usd")` and the Fees Q0 cell read `fees_total_usd`.
- **The frozen gate.** `tests/test_pr1_freeze.py` was not run. Its check was made directly: the final build reads every frozen project's cells with `project_freeze.cells` and judges them with `project_freeze.undeclared` against the committed baselines and `config.FROZEN_MOVES`. All 18 read 0 undeclared (section 5).
- **The measuring-point guard** (section 5). The full gate was not run, as instructed.
- **Code change.** `build_workbook.py` has one small hook, `_own_series`, and its switch `_ALIAS_OFF`. `Refs.D`, `_holes_text` and `_monthly_window_legs` read aliases through it. It is used by NEAR's fee per transaction and A4 burn cells (`config.FEE_CELLS_OWN_SERIES`), and by the A2 leg cells that show one leg of customer revenue ("of which …" and the Reserve-inflow ratio): those always read their own leg. No reader, fetch or store code changed.

## 8. Laptop lines

PowerShell 5.1, from the repo root, after pulling the branch. FR1 and FR3 only read. If a line prints something else, stop and paste it back.

```powershell
# FR1. READ-ONLY: each fee leg's Q0 in the store (the workbook's window: the 89 days to yesterday)
@'
import sqlite3, datetime as dt
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
end = dt.date.today() - dt.timedelta(days=1)
start = end - dt.timedelta(days=88)
q = ("SELECT COUNT(DISTINCT substr(date,1,10)), ROUND(SUM(value)) FROM metrics WHERE project=? AND metric=? "
     "AND substr(date,1,10) BETWEEN ? AND ?")
for p, m in (("Near", "fees_usd"), ("Near", "intents_fees_usd"),
             ("Chainlink", "fees_usd"), ("Chainlink", "customer_revenue_requests_usd"),
             ("Chainlink", "customer_revenue_ccip_legacy_usd"), ("Chainlink", "customer_revenue_vrf_usd"),
             ("Chainlink", "customer_revenue_automation_premium_usd"),
             ("Pendle", "fees_usd_defillama"), ("Pendle", "boros_fees_usd")):
    print(start, end, p, m, c.execute(q, (p, m, str(start), str(end))).fetchone())
'@ | python -

# FR2. Rebuild the workbook from the store (no fetch)
python token_metrics.py --no-fetch 2>&1 | Select-Object -Last 5

# FR3. READ-ONLY: the summed lines the fee cells now read
@'
import openpyxl
wb = openpyxl.load_workbook("token_metrics_audit.xlsx", read_only=True)
want = ("Near|fees_usd", "Near|intents_fees_usd", "Near|fees_total_usd",
        "Chainlink|fees_usd", "Chainlink|customer_revenue_usd")
for row in wb["Data"].iter_rows(values_only=True):
    if row[0] in want:
        print(row[0], "| Q0", row[11], "| source", str(row[6])[:60])
'@ | python -
```

What each line should print:

- **FR1.** Nine lines, each with a count of 89. A short count means a hole: paste it back.
  - Near `fees_usd`: about 400,000. Jake's figure was $397.7k for the window to 2026-12-02.
  - Near `intents_fees_usd`: about 21,300,000 to 21,500,000. DefiLlama read on 2026-12-04 gives $21,500,464 for the 89 days to 2026-12-02. Jake's store held $21.32M.
  - Chainlink `fees_usd`: about 13,500,000 (DefiLlama `chainlink`, $13,493,067 over the 89 days to 2026-12-02). `customer_revenue_requests_usd` about 416,000. It is inside `fees_usd` and is not added again.
  - Chainlink CCIP legacy, VRF and Automation: together about 150,000 (on the dumps: $6,694, $139,363 and about $0).
  - Pendle `boros_fees_usd`: about 141,000. That is the leg found and not wired.
- **FR2.** The run's usual closing lines, no traceback.
- **FR3.** Five lines.
  - `Near|fees_total_usd` Q0 equals `Near|fees_usd` Q0 plus `Near|intents_fees_usd` Q0, about 21,700,000 to 21,900,000. That is what Business "Fees, last 90 days", Master "Fees Q0 ($) (gas + NEAR Intents)" and the CP S13 FEES line now read.
  - `Chainlink|customer_revenue_usd` Q0 is `Chainlink|fees_usd` Q0 plus the three bypass lines, about 13,600,000 to 13,700,000. Chainlink's fee cells now read it.
