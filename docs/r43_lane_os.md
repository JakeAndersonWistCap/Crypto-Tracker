# R43 lane OS: OriginTrail fees, Plume off A1, Solana's A1 key (2026-12-07)

Jake's items 3, 5 and 6 (2026-12-07). This is a report. Nothing frozen changes here.

- Item 3 is report only. No code or config changed.
- Item 5 was prototyped in the worktree and built. The prototype is **not committed** ("Don't commit until I say").
  The exact block is in section 5 below.
- Item 6 is report only.

## 3. OriginTrail fees_usd: which chains the $1.73 covers

**Short answer.** The read already covers Base and Gnosis. It does not miss DKG publishing on either chain. What it
misses is time: the stored series holds 32 days, not 90. The full 90-day figure is **31.03 TRAC, about $11.45**, all on
Base. NeuroWeb is 0.

### What the reader reads

- Reader: `fetch/origintrail.py`, tier `origintrail_chain` (class `OriginTrailChain`, `_flows` and `fee_split`).
- Config: `PROJECT_BY_NAME["OriginTrail"]["origintrail_chain"]` (config block "ROUND 24 — ORIGINTRAIL").
- Chains: `chains.base` and `chains.gnosis`. Each Hub resolves the contracts. NeuroWeb is only in `copies` (the
  lock-and-mint check). Its fees are not read.
- Event: EpochStorageV8 `TokensAddedToEpochRange`, the `tokenAmount` word, summed per UTC day.
- Excluded: any transaction in which the chain's PublishingConviction contract logged anything. Those are the
  conviction accounts (PCA) paying into the pool from committed TRAC. They go to `trac_pca_schedule_tokens` instead.
- `fees_usd` = `trac_publish_fees_tokens` × the day's DefiLlama price. The source text on every row says
  `[base,gnosis]`.

### What the $1.73 is

- `fixtures/real_origintrail.json` holds `fees_usd` for 32 days only: 2026-11-02 to 2026-12-03.
- Those 32 days sum to 5.462081 TRAC and $1.7320. That is Jake's $1.73.
- Gnosis is 0 on every day. All of it is Base.
- The daily read only looks back about 30 days (`window_blocks`). Base's keyless RPCs serve about a month of logs.
  So the days before 2026-11-02 were never stored. The 90-day cell sums the 32 days it has.

### The full 90 days, 2026-09-05 to 2026-12-03

Read keyless on 2026-12-07, User-Agent `token-metrics-check/1.0`:

- **Gnosis, on chain.** The reader's own functions (`Rpc`, `Clock`, `pca_txs`, `fee_split`) on `rpc.gnosischain.com`.
  Blocks 48,084,799 to 49,605,927. 52,768 PCA transactions. **0 TRAC** of publisher fees outside them.
- **Base, from othub.** Base's keyless RPCs do not serve logs that old (the R40 note in `fetch/origintrail.py`). So
  Base came from othub's public Metabase dashboard, card "Network earnings (TRAC)" by day and chain. That card is the
  direct fees plus a flat block of 11,111.111294891 TRAC a day on Base (the conviction accounts' allowance).
  - On our 32 stored days, othub less its flat block equals our stored fees. The largest difference is 1.4e-10 TRAC.
  - Over 90 days it gives **31.026341 TRAC** on Base.
- **NeuroWeb.** othub's Neuro column is 0 on all 90 days. The docs say no nodes run on NeuroWeb (freeze_origintrail.md
  section a).

| Window | Base TRAC | Gnosis TRAC | NeuroWeb TRAC | $ at the day's price |
|---|---:|---:|---:|---:|
| 2026-11-02..12-03 (stored) | 5.462081 | 0 | 0 | 1.73 |
| 2026-09-05..11-01 (not stored) | 25.564260 | 0 | 0 | 9.72 |
| **90 days** | **31.026341** | **0** | **0** | **11.45** |

- The dollar figure uses the dump's `price_usd` rows. On the stored days these give exactly the stored $1.7320.
- By month: September 4.03 TRAC (from the 5th), October 21.50, November 5.37, December 0.13.

### What it is not

othub's "TRAC spent on asset publishing" counts publishing paid from the conviction accounts' allowances. Over the same
90 days that is 20,673.55 TRAC on Base and 1,691.64 on Gnosis: 22,365.20 TRAC, about $6,804.

- This is use of TRAC already committed in June 2026. It moves no new TRAC to the pool.
- R42b (freeze_origintrail.md, "othub reconcile") showed the accounts were funded by Trace Labs and related parties.
- So it is not publisher revenue. Counting it would double count the PCA schedule.

### The existing source that can read the missing days

- The same reader and config: `fetch/origintrail.py` (`fee_split`, or `refresh_flows` for the dump) on
  `PROJECT_BY_NAME["OriginTrail"]["origintrail_chain"]["chains"]`.
  - `refresh_flows` already reads from `first_readable_block`: Base 51,000,000 (about 2026-09-07) and Gnosis
    46,800,000.
- Gnosis works keyless today (read above).
- Base needs an endpoint that serves older logs. The keyless list does not. The keyed Base endpoint the R42
  `stake_backfill` uses (`archive_urls("base")`: `BASE_RPC_URL`, else the Alchemy key's Base URL, from `.env`) is the
  existing route. Its log-range limits were not tested here: there is no `.env` in this container.
- Note: `first_readable_block` 51,000,000 starts about 2026-09-07. 2026-09-05 and 09-06 hold 0.23 TRAC on othub.
  Those two days would stay unread.
- OriginTrail is frozen. Nothing was changed.

## 5. Plume off A1, onto A3 "vault revenue not reaching holders"

**Short answer.** The move is config only, on the hooks Morpho uses. It moves 312 of Plume's cells and no cell of any
other frozen project. Plume's key reads 0.0 with the label, and its rank stays "unranked". The prototype is not
committed.

### How Morpho's "fee switch off" is done

- `ARCHETYPES_R20["Morpho"] = [3]` sets the tag.
- `ARCHETYPE_STATUS["Morpho"] = {3: "off"}` sets the label. `ARCHETYPE_STATUS_WHY[("Morpho", 3)]` gives the reason.
- `config.archetype_status` feeds the reader (`status_label_cells`, the Summary "Archetypes" text) and the A3 key note
  (`build_workbook.a3_key_note`).
- A labelled programme reads its key with the label beside it and is never ranked (`reader` rank rows, R21
  decision 5).
- `apply_archetypes_r20` keeps `metric_archetypes` at the old tags, so no series is dropped.

### The prototype (worktree only, not committed)

Appended to the end of `config.py`, built, then reverted:

```python
ARCHETYPES_R20["Plume"] = [3]
ARCHETYPES_NO_CHANGE_R20.pop("Plume", None)
ARCHETYPE_STATUS["Plume"] = {3: "vault revenue not reaching holders"}
ARCHETYPE_STATUS_WHY[("Plume", 3)] = (
    "Plume is no longer a chain business (Jake 2026-12-07): its revenue is the Nest vaults' fees, and none of it "
    "reaches PLUME holders (no buyback, no burn, no fee paid to stakers)")
FROZEN_REVISABLE.pop("Plume", None)      # the A1 key's revisable window is moot once Plume is off A1
apply_archetypes_r20()
```

After it, Plume reads `archetypes` [3], `metric_archetypes` [1]. A1 then holds Ethereum, Solana and Near among the
dumped projects.

### The build

`python project_freeze.py --compare all` on a5be221 plus the prototype. One build of the dumps serves every frozen
project, Plume included.

| Project | Cells | Undeclared moves |
|---|---:|---:|
| Plume | 339 → 366 | **312** |
| Each of the other 19 frozen projects | unchanged | **0** |

- No A1 or A3 rank cell moved on any other project. Plume was unranked on A1, and it is unranked on A3. So no one
  moves up or down.
- Every other frozen project read 0 moves. That includes Ethereum, Solana and Near on A1 and every frozen A3 project.

### Plume's 312 moves, in groups

| Group | Cells | What |
|---|---:|---|
| Values that change | 15 | Summary, Business, Comparison and Master (table below) |
| A1 cells that disappear | 135 | 74 audit A1 + 61 reader A1. Plume has no A1 row any more |
| A3 cells that appear | 162 | 77 audit A3 + 85 reader A3. Plume's new A3 row |

The full list of the 135 and the 162, key and value, is in the appendix at the end of this doc.

### The 15 cells that change value

| Cell | From | To |
|---|---|---|
| reader Summary: Archetypes | A1 | A3 vault revenue not reaching holders |
| reader Summary: Archetype key | history filling - forms on 2027-04-30 | 0.0 (the label rides on the cell as a number-format suffix, as Morpho's "off" does) |
| reader Summary: Confidence (share green) | 0.461538462 | 0.5 |
| reader Summary: What changed | "... Fees +137% · TVL -77% · Circulating supply +11% ·" | the same without "TVL -77%" |
| reader Comparison: Primary archetype | A1 Infrastructure | A3 Revenue to holders |
| reader Comparison: Staking yield minus T-bill | n/a | by design |
| reader Business: Primary archetype | A1 Infrastructure | A3 Revenue to holders |
| reader Business: TVL | 583463.0 | by design |
| reader Business: TVL change, selected period | -0.771897693 | n/a |
| reader Business: TVL change at constant prices | by design | not wired |
| reader Business: TVL change, start-of-window prices | by design | not wired |
| audit Master: Archetypes (primary first) | 1 | 3 |
| audit Master: TVL ($) — chain for A1 names, protocol otherwise | 583463.0 | n/a — not applicable to this project's archetypes |
| audit Master: Trend — master_tvl_chain_for_a1_names_protocol_otherwise | SERIES BREAK 2026-07-30 · – · STEP CHANGE at Q0 · QoQ n/a | – · 4Q n/a · QoQ n/a |
| audit Master: Trend — master_buyback_of_supply_annualised_implied_split... | – · 4Q n/a · 0/2 improved · QoQ n/a | SERIES BREAK 2026-01-01 · – · STEP CHANGE at Q-3 · 0/2 improved · QoQ n/a |

"Rank in archetype" on Summary does not move. It reads "unranked" before and after.

### Plume's key cells after the move

- A3 key (audit "REVENUE TO HOLDERS ÷ NEW SUPPLY"): 0.0. Reader "Revenue to holders ÷ new supply (x)": 0.0.
- Rank in A3: unranked. Key change vs previous quarter: n/a.
- Holder value yield 0.0. Payout ratio 0.0. Revenue base, 90 days: $6,298.78. Fees, 90 days: $2,505,750.78.
- The 0 is measured: Plume's holder revenue is a declared 0 (`HOLDER_VALUE["Plume"]["none"]`).

### FROZEN_REVISABLE["Plume"] becomes moot

- It lets the Summary key and rank and the A1 settlement-per-token cells move until 2027-05-31, while the A1 key fills
  its organic year.
- Off A1, those A1 cells no longer exist. The Summary key is now the A3 key, which does not fill.
- So the entry should be **removed** with the move. Left in, its Summary pattern would let the A3 key and rank move
  without a declaration until 2027-05-31. That would loosen the freeze. The prototype removes it.

### Points for Jake before a commit

1. **Plume loses its TVL figure.** Master's TVL is "chain for A1 names, protocol otherwise". Off A1, Plume has no
   protocol TVL wired, so Master and Business TVL read n/a / by design. The vault deposits (`vault_deposits_usd`,
   Business slot 1) are not used there. Whether to wire them as Plume's protocol TVL is a separate decision.
2. **Some new A3 cells look odd and were not reviewed:**
   - "Programmed or discretionary" reads "yes".
   - "To holders ÷ new supply, −1/−2/−3 qtrs" read "blocked" with no date.
   - "Total dilution, % of float a year" reads n/a on A3, while Summary still reads 0.372.
   - "Emissions, last 90 days" and "Unlocks, last 90 days" read "by design", though Plume's outflow categories (a)
     and (e) are wired.
3. **Not run:** done_check, the full gate and the test suite. A commit would also need the 312 moves declared in
   `FROZEN_MOVES["Plume"]` or a new Plume baseline written with `project_freeze.py --write Plume`.

## 6. Solana's A1 key reads n/a

**Short answer.** The key is settlement per token, 1-year change. Settlement needs a P2P leg, and Solana's P2P stops on
2026-08-25. A stopped leg is a labelled gap. It is never 0 and never carried forward. So the key reads n/a, BLOCKED to
2027-01-31, and the rank reads unranked.

### How the key is formed

- `reader.settlement_key`: (365-day settlement ÷ circulating, now) ÷ (the same a year earlier) − 1.
- Solana's settlement is rebuilt per day (`PROJECT_BY_NAME["Solana"]["settlement_rebuild"]`,
  `build_workbook._settlement_rebuild_views`). It is DefiLlama DEX plus Artemis P2P on the days both hold. NFT is not
  read.

### What is stored (fixtures/real_solana.json, as-of 2026-12-03)

| Input | Stored from | Stored to | Source |
|---|---|---|---|
| `dex_volume_usd` | 2021-10-02 | 2026-12-01 | DefiLlama `dexs:solana` |
| `p2p_transfer_volume_usd` | 2020-10-07 | **2026-08-25** | Artemis CSV (Jake 2026-11-30) |
| `circulating_supply` | 2025-09-12 | 2026-12-03 | CoinGecko |
| NFT volume | not stored | | no free series |

### Why it reads n/a

1. **P2P after 2026-08-25 is missing.** Artemis stopped publishing it. The rebuilt settlement series therefore ends on
   2026-08-25. That is more than 7 days (`SETTLEMENT_LIVE_DAYS`) before circulating's last day.
2. Solana declares a `settlement_gap`. So `settlement_key` returns the gap text, not a value:
   "BLOCKED, clears by 2027-01-31 (review date) — P2P source pending (Allium free programme, applied 2026-12-02,
   pending); Artemis stopped 2026-08-25; BigQuery dropped (R39)".
3. The last measurable value is not carried forward. It would not form anyway: on 2026-08-25 the key needs circulating
   on 2025-08-25, and circulating is stored from 2025-09-12.
4. The Summary key and rank also carry `FLOW_BLOCK_PENDING["Solana"]`: the burn and issuance legs short of Q0. The
   2026-12-03 dump holds both legs (burn to 2026-12-02, issuance from 2025-10-28). Whether that block has cleared on
   the build was not checked here. Either way P2P is the input the key itself still lacks.

### What would form it

- Only P2P from 2026-08-26 to the as-of is missing. DEX and circulating are current.
- Once P2P is read to now, the key forms for as-of days from 2026-11-27. That is the first day with circulating a year
  back (`SOLANA_P2P_ROUTES["allium"]`).
- **No wired, free reader reads Solana P2P after 2026-08-25.**
  - `fetch/artemis.py` (`ARTEMIS_SERIES`) would store it, but Artemis's series stops at the source.
  - BigQuery `crypto_solana_mainnet_us` is the existing route in the repo. `solana_bq_freshness.py` checks it, and the
    Ethereum (`fetch/eth_settlement.EthP2PBigQuery`) and NEAR (`fetch/near_bigquery.py`) P2P readers show the pattern.
    Jake dropped it in R39 on cost: about 314 GB a day, or 19.27 GB a day for SPL token transfers only
    (`SOLANA_P2P_ROUTES["bigquery"]`). No Solana P2P SQL is wired.
  - Allium's free programme is the candidate. Jake applied on 2026-12-02. It is pending and not wired.
- Dune is not used. A public RPC read of every block is not feasible (about 216,000 blocks a day).

### Note on Ethereum and Near

- On the frozen dump, Ethereum's A1 key also reads n/a and unranked. Its "Settlement inputs" cell says no settlement
  series is stored. Ethereum ranks only where its settlement series is stored (Jake's live store, from the
  `eth_nft_volume` and `eth_p2p_bigquery` tiers). That was not checked here.
- Near's key reads "history filling - forms on 2028-03-30".

## Appendix: Plume's A1 cells that go and A3 cells that come (item 5 prototype)

### Cells that disappear: Plume's A1 rows (135)

| Cell | From (to: absent) |
|---|---|
| audit \| A1 Infrastructure \| 3-MONTH T-BILL — risk-free benchmark (US Treasury 13-week coupon equivalent; the reading at the quarter's end on a shifted quarter) | n/a — Data: no rows stored |
| audit \| A1 Infrastructure \| Active addresses (latest, low weight) | 335.0 |
| audit \| A1 Infrastructure \| Circulating supply (used, tokens) | n/a |
| audit \| A1 Infrastructure \| Detail — Community staking pool rate (communityBase emission ÷ community principal; the blend's community leg) | n/a |
| audit \| A1 Infrastructure \| Detail — NEAR still UNVESTED in lockup contracts (tokens, latest; out of circulating where idle, off the float where staked) | n/a |
| audit \| A1 Infrastructure \| Detail — Settlement leg: DEX volume Q0 ($) | 4145230.39 |
| audit \| A1 Infrastructure \| Detail — Settlement leg: P2P transfer volume Q0 ($) | 219536442.0 |
| audit \| A1 Infrastructure \| Detail — Validator commission, stake-weighted (latest) | 0.1 |
| audit \| A1 Infrastructure \| FEES ÷ ISSUANCE (x) — key ratio | n/a — no issuance to divide by: 10,000,000,000 PLUME minted at genesis; gross_issuance_tokens is 0 on every... |
| audit \| A1 Infrastructure \| FREE FLOAT (tokens) = circulating − staked/locked/earning − issuer/foundation/treasury holdings − held buybacks — the one series every tab reads (free_float_tokens, R20) | 6913832880.0 |
| audit \| A1 Infrastructure \| Fee per transaction ($) | 0.000349792303 |
| audit \| A1 Infrastructure \| Fee per transaction — what it divides | the chain's GAS (explorer txnsFee x that day's price — the gas leg of FEES, read as revenue_usd, which is t... |
| audit \| A1 Infrastructure \| Fees Q0 ($) | 2505750.78 |
| audit \| A1 Infrastructure \| Fees ÷ issuance at Q1 (−3m window) | n/a — no issuance to divide by: 10,000,000,000 PLUME minted at genesis; gross_issuance_tokens is 0 on every... |
| audit \| A1 Infrastructure \| Fees ÷ issuance at Q2 (−6m) | n/a — no issuance to divide by: 10,000,000,000 PLUME minted at genesis; gross_issuance_tokens is 0 on every... |
| audit \| A1 Infrastructure \| Fees ÷ issuance at Q3 (−9m) | n/a — no issuance to divide by: 10,000,000,000 PLUME minted at genesis; gross_issuance_tokens is 0 on every... |
| audit \| A1 Infrastructure \| Fees Δ30d | 0.187215027 |
| audit \| A1 Infrastructure \| Fees Δ3m | 1.39072925 |
| audit \| A1 Infrastructure \| Fees Δ6m | 5.61690229 |
| audit \| A1 Infrastructure \| Fees Δ9m | BLOCKED — unequal coverage: Q0 (fees_usd, q0) covers 90 days of a 90-day window; Q3 (fees_usd, q3) covers 7... |
| audit \| A1 Infrastructure \| Gross burn Q0 (tokens) — every burn, fee-market included | n/a — Data: not applicable to this project — PLUME IS NOT BURNED. Plume's own mainnet registry (assets.plum... |
| audit \| A1 Infrastructure \| Gross issuance Q0 ($, each day's issuance × that day's price) | 0 — fixed supply: 10,000,000,000 PLUME minted at genesis; gross_issuance_tokens is 0 on every stored day |
| audit \| A1 Infrastructure \| Gross issuance Q0 (tokens) | 0 — fixed supply: 10,000,000,000 PLUME minted at genesis; gross_issuance_tokens is 0 on every stored day |
| audit \| A1 Infrastructure \| Issuance as % of supply (annualised) | 0.0 |
| audit \| A1 Infrastructure \| Market cap ($) | n/a |
| audit \| A1 Infrastructure \| NET ISSUANCE AFTER BURN Q0 (tokens) — issuance − every burn, on the basis A4 uses | 0.0 |
| audit \| A1 Infrastructure \| NET ISSUANCE AFTER BURN, annualised % of circulating (+ is net inflation; fee-market burns included) | 0.0 |
| audit \| A1 Infrastructure \| NRR HEADROOM (settlement) = M2/GDP ÷ NRR — valuation headroom, not a target | 10.093668 |
| audit \| A1 Infrastructure \| NRR HEADROOM (trading throughput) = M2/GDP ÷ NRR — valuation headroom, not a target | 0.376693639 |
| audit \| A1 Infrastructure \| NRR ON SETTLEMENT VOLUME — FULL YEAR, incentive-inflated (includes the incentive period; Plume: Points Season 2 farming to 2026-03-31) | n/a — Data: BLOCKED — NOT AVAILABLE — the full year needs 365 days of settlement_volume_usd and 266 are hel... |
| audit \| A1 Infrastructure \| NRR ON SETTLEMENT VOLUME — market cap ÷ trailing-365d settlement volume (Artemis definition: DEX + NFT + P2P), same end date | 0.0703411286 |
| audit \| A1 Infrastructure \| NRR ON TRADING THROUGHPUT — market cap ÷ trailing-365d DEX + perps volume (DefiLlama) | 1.88482078 |
| audit \| A1 Infrastructure \| Notes | ARCHETYPE 1 ONLY — archetype 3 removed 2026-09-14: Plume's own staking docs describe revenue sharing as BEI... |
| audit \| A1 Infrastructure \| Price — 90d average ($) | 0.0140287237 |
| audit \| A1 Infrastructure \| Price — spot ($) | n/a |
| audit \| A1 Infrastructure \| RWA on chain — DefiLlama RWA category ($) | 61339993.4 |
| audit \| A1 Infrastructure \| Settlement volume, trailing 365d ($) — Artemis: DEX + NFT + P2P transfers | 839566132.0 |
| audit \| A1 Infrastructure \| Settlement volume: last date of the NRR inputs (both end here) — the Artemis export, then any declared rebuild | 2026-12-06 |
| audit \| A1 Infrastructure \| Sky Savings Rate — the on-chain dollar savings rate (sUSDS ssr(), fetch/sky_ssr.py), beside the T-bill | n/a — Data: no rows stored |
| audit \| A1 Infrastructure \| Stablecoin supply on chain ($) | 14622687.1 |
| audit \| A1 Infrastructure \| Stablecoins Δ30d | 0.584256454 |
| audit \| A1 Infrastructure \| Stablecoins Δ3m | -0.944036296 |
| audit \| A1 Infrastructure \| Stablecoins Δ6m | -0.933166147 |
| audit \| A1 Infrastructure \| Stablecoins Δ9m | -0.829901338 |
| audit \| A1 Infrastructure \| Staked tokens (locked_tokens) | 116541518.0 |
| audit \| A1 Infrastructure \| Staking rate = staked inside circulating ÷ circulating | 0.016576858 |
| audit \| A1 Infrastructure \| Symbol | n/a |
| audit \| A1 Infrastructure \| TOTAL YIELD — stakers = validator staking yield − net inflation − issuer releases (annual; rewards and foundation releases paid from issuer reserves count) | n/a |
| audit \| A1 Infrastructure \| TVL Δ30d | -0.897907112 |
| audit \| A1 Infrastructure \| TVL Δ3m | n/a — SERIES BREAK 2026-07-30: DefiLlama reclassification: $11.5M -> $6.8M in a day (inside this comparison) |
| audit \| A1 Infrastructure \| TVL Δ6m | n/a — SERIES BREAK 2026-03-11: DefiLlama reclassification: $44.8M -> $14.8M in a day (inside this comparison) |
| audit \| A1 Infrastructure \| TVL Δ9m | n/a — SERIES BREAK 2025-12-30: DefiLlama moved RWA vaults out of Plume Mainnet's chain TVL: $166.8M -> $20.... |
| audit \| A1 Infrastructure \| TVL — chain ($) [primary demand metric] | 583463.0 |
| audit \| A1 Infrastructure \| Total yield — non-stakers = − (net inflation + issuer releases) (annual) | n/a |
| audit \| A1 Infrastructure \| Trading throughput, trailing 365d ($) — DefiLlama DEX + perps; NOT settlement volume | 31332437.4 |
| audit \| A1 Infrastructure \| Transactions Q0 | 18007202.0 |
| audit \| A1 Infrastructure \| Trend — a1_fees_issuance (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A1 Infrastructure \| Trend — a1_gross_burn (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A1 Infrastructure \| Trend — a1_gross_issuance (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A1 Infrastructure \| Trend — a1_net_issuance (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · 0/2 improved · QoQ n/a |
| audit \| A1 Infrastructure \| Trend — a1_net_issuance_pct (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | SERIES BREAK 2026-01-01 · – · STEP CHANGE at Q-3 · 0/2 improved · QoQ +0.0 pp |
| audit \| A1 Infrastructure \| Trend — a1_nrr_settlement (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a — Q-1 is part-held |
| audit \| A1 Infrastructure \| Trend — a1_nrr_settlement_headroom (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a — Q-1 is part-held |
| audit \| A1 Infrastructure \| Trend — a1_nrr_throughput (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A1 Infrastructure \| Trend — a1_nrr_throughput_headroom (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A1 Infrastructure \| Trend — a1_settlement_volume (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a — Q-1 is part-held |
| audit \| A1 Infrastructure \| Trend — a1_throughput_volume (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A1 Infrastructure \| Trend — a1_total_yield_holders (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | n/a |
| audit \| A1 Infrastructure \| Trend — a1_total_yield_stakers (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | n/a |
| audit \| A1 Infrastructure \| Trend — a1_tvl (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | SERIES BREAK 2026-07-30 · – · STEP CHANGE at Q0 · QoQ n/a |
| audit \| A1 Infrastructure \| Trend — a1_validator_yield (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | n/a |
| audit \| A1 Infrastructure \| VALIDATOR STAKING YIELD (annual) — securing the chain, NOT a protocol revenue share | n/a |
| audit \| A1 Infrastructure \| Validator yield GROSS of commission (where the headline is net) | 0.0499657769 |
| audit \| A1 Infrastructure \| Which NRR is meaningful here | both, read apart: settlement is REBUILT by Artemis's method (UNVALIDATED until checked on Ethereum; P2P exp... |
| reader \| A1 Infrastructure \| 3-month T-bill | n/a |
| reader \| A1 Infrastructure \| 6 months on 6 (interim) | by design |
| reader \| A1 Infrastructure \| Active addresses | 335.0 |
| reader \| A1 Infrastructure \| Chain TVL | 583463.0 |
| reader \| A1 Infrastructure \| Circulating supply | 7030374400.0 |
| reader \| A1 Infrastructure \| FDV | 90879899.8 |
| reader \| A1 Infrastructure \| Fee per transaction | 0.000349792303 |
| reader \| A1 Infrastructure \| Fee per transaction: basis | the chain's GAS (explorer txnsFee x that day's price — the gas leg of FEES, read as revenue_usd, which is t... |
| reader \| A1 Infrastructure \| Fees growth, selected period | 1.37169222 |
| reader \| A1 Infrastructure \| Fees ÷ FDV, a year | 0.111820232 |
| reader \| A1 Infrastructure \| Fees ÷ issuance, Q0 (interim) | n/a |
| reader \| A1 Infrastructure \| Fees ÷ issuance, latest | n/a |
| reader \| A1 Infrastructure \| Fees ÷ issuance, qtr change | n/a |
| reader \| A1 Infrastructure \| Fees ÷ issuance, −1 qtr | n/a |
| reader \| A1 Infrastructure \| Fees ÷ issuance, −2 qtrs | n/a |
| reader \| A1 Infrastructure \| Fees ÷ issuance, −3 qtrs | n/a |
| reader \| A1 Infrastructure \| Fees, last 90 days | 2505750.78 |
| reader \| A1 Infrastructure \| Free float (tokens) | 6913832880.0 |
| reader \| A1 Infrastructure \| Gross burn, 90 days (tokens) | by design |
| reader \| A1 Infrastructure \| Gross issuance, 90 days ($) | 0.0 |
| reader \| A1 Infrastructure \| Gross issuance, 90 days (tokens) | 0.0 |
| reader \| A1 Infrastructure \| Issuance, % of supply a year | 0.0 |
| reader \| A1 Infrastructure \| Issuer releases, 90 days (tokens) | by design |
| reader \| A1 Infrastructure \| Key: change vs previous quarter | n/a |
| reader \| A1 Infrastructure \| Market cap | 63891972.1 |
| reader \| A1 Infrastructure \| NRR headroom (settlement) | 10.093668 |
| reader \| A1 Infrastructure \| NRR headroom (throughput) | 0.376693639 |
| reader \| A1 Infrastructure \| NRR on settlement | 0.0703411286 |
| reader \| A1 Infrastructure \| NRR on trading throughput | 1.88482078 |
| reader \| A1 Infrastructure \| Net issuance after burn (tokens) | 0.0 |
| reader \| A1 Infrastructure \| Net issuance after burn, % a year | 0.0 |
| reader \| A1 Infrastructure \| Non-stakers' yield minus T-bill | by design |
| reader \| A1 Infrastructure \| Price | 0.00908798998 |
| reader \| A1 Infrastructure \| Price, 90-day average | 0.0140287237 |
| reader \| A1 Infrastructure \| Quarter change [45] | n/a |
| reader \| A1 Infrastructure \| Quarter change [48] | n/a |
| reader \| A1 Infrastructure \| Quarter change [57] | n/a |
| reader \| A1 Infrastructure \| RWA on chain | 61339993.4 |
| reader \| A1 Infrastructure \| Rank in A1 | unranked |
| reader \| A1 Infrastructure \| Settlement inputs: last date | 2026-12-06 |
| reader \| A1 Infrastructure \| Settlement per token, 1-yr change | history filling - forms on 2027-04-30 |
| reader \| A1 Infrastructure \| Settlement volume, 365 days | 839566132.0 |
| reader \| A1 Infrastructure \| Settlement/token 1-yr chg, latest | history filling - forms on 2027-04-30 |
| reader \| A1 Infrastructure \| Settlement/token 1-yr chg, −1 qtr | n/a |
| reader \| A1 Infrastructure \| Settlement/token 1-yr chg, −2 qtrs | n/a |
| reader \| A1 Infrastructure \| Settlement/token 1-yr chg, −3 qtrs | n/a |
| reader \| A1 Infrastructure \| Stablecoins on chain | 14622687.1 |
| reader \| A1 Infrastructure \| Stablecoins, selected period | -0.29824939 |
| reader \| A1 Infrastructure \| Staked tokens | 116541518.0 |
| reader \| A1 Infrastructure \| Stakers' yield minus T-bill | by design |
| reader \| A1 Infrastructure \| Staking rate | 0.016576858 |
| reader \| A1 Infrastructure \| TVL change, selected period | -0.771897693 |
| reader \| A1 Infrastructure \| Token | PLUME |
| reader \| A1 Infrastructure \| Total yield, non-stakers | n/a |
| reader \| A1 Infrastructure \| Total yield, stakers | n/a |
| reader \| A1 Infrastructure \| Trading throughput, 365 days | 31332437.4 |
| reader \| A1 Infrastructure \| Transactions, last 90 days | 18007202.0 |
| reader \| A1 Infrastructure \| Validator yield | 0.0449691992 |
| reader \| A1 Infrastructure \| Validator yield caveat | — |
| reader \| A1 Infrastructure \| Validator yield, gross | 0.0499657769 |
| reader \| A1 Infrastructure \| Which NRR is meaningful | both, read apart: settlement is REBUILT by Artemis's method (UNVALIDATED until checked on Ethereum; P2P exp... |

### Cells that appear: Plume's A3 rows (162)

| Cell | To (from: absent) |
|---|---|
| audit \| A3 Revenue Buyback \| 3-MONTH T-BILL — risk-free benchmark (US Treasury 13-week coupon equivalent; the reading at the quarter's end on a shifted quarter) | n/a — Data: no rows stored |
| audit \| A3 Revenue Buyback \| Actual buyback Q0 ($) — observed | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Actual buyback Q0 (tokens) — observed | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Actual buyback Q0 BURNED (tokens) | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Actual buyback Q0 DISTRIBUTED to stakers (tokens) — staking yield, not retirement | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Actual buyback Q0 HELD (tokens) — treasury, reserve, foundation-locked | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Actual buyback Q0 RETIRED (tokens) = burned + held | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Actual buyback as % of supply (annualised) — RETIRED (burned + held) only | n/a — retired_buyback_tokens (q0): not applicable to this project — not applicable to this project's archet... |
| audit \| A3 Revenue Buyback \| Average lock duration (days) | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| BURNED ÷ (EMISSIONS + UNLOCKS) (x) = BURNED buyback ÷ (emissions + unlocks), per covered day, at the emission rate IN FORCE — a reference (A3's rank key until Round 20) | n/a — emissions_tokens (q0): not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| BUYBACK AS % OF SUPPLY (annualised, implied) | 0.0 |
| audit \| A3 Revenue Buyback \| BUYING PRESSURE ON FLOAT, % a year = revenue-funded buying, held or paid out (tokens, annualised) ÷ free float — the demand side of net float pressure; a burned buyback is a burn (R21) | 0.0 |
| audit \| A3 Revenue Buyback \| Base for the implied buyback ($) — revenue, or the metric the protocol's share names | 6298.78066 |
| audit \| A3 Revenue Buyback \| Buyback % supply at Q1 (−3m window, split as at Q1) | 0.0 |
| audit \| A3 Revenue Buyback \| Buyback % supply at Q2 (−6m, split as at Q2) | 0.0 |
| audit \| A3 Revenue Buyback \| Buyback % supply at Q3 (−9m, split as at Q3) | 0.0 |
| audit \| A3 Revenue Buyback \| Buyback destination | n/a |
| audit \| A3 Revenue Buyback \| Buyback status | n/a — no buyback programme declared (config fee_split) |
| audit \| A3 Revenue Buyback \| Buyback to LOCKED supply (destination = hold) — off the free float while held | n/a — buyback_fund_balance (now): not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Buyback to YIELD PAYOUT (destination = distribute) — re-enters float, never netted against burn | n/a — buyback_distributed_tokens (q0): not applicable to this project — not applicable to this project's ar... |
| audit \| A3 Revenue Buyback \| CIRCULATING RETIREMENT RATE (tokens) = RETIRED buyback tokens (burned + held, annualised) ÷ circulating — primary | n/a — retired_buyback_tokens (q0): not applicable to this project — not applicable to this project's archet... |
| audit \| A3 Revenue Buyback \| Circulating retirement rate ($) = RETIRED buyback $ (burned + held, annualised) ÷ market cap — alongside | n/a — retired_buyback_usd (q0): not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Circulating supply | 7030374400.0 |
| audit \| A3 Revenue Buyback \| Contract vs dashboard divergence (flagged when beyond tolerance) | n/a — buyback_fund_balance (now): not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Coverage ratio = actual buyback ÷ revenue (>1 ⇒ treasury-funded) | n/a — actual_buyback_usd (q0): not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Current documented share (may differ from the window above) | 0.0 |
| audit \| A3 Revenue Buyback \| Destination effect on float | none |
| audit \| A3 Revenue Buyback \| Destination split (share burned) | 0.0 |
| audit \| A3 Revenue Buyback \| Emissions Q0 (tokens) — same period | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| FDV ($) | 90879899.8 |
| audit \| A3 Revenue Buyback \| FDV RETIREMENT RATE (tokens) = RETIRED buyback tokens (burned + held, annualised) ÷ FDV supply (the total supply FDV uses) — always read with the rate to its left | n/a — retired_buyback_tokens (q0): not applicable to this project — not applicable to this project's archet... |
| audit \| A3 Revenue Buyback \| FDV retirement rate ($) = RETIRED buyback $ (burned + held, annualised) ÷ FDV — alongside | n/a — retired_buyback_usd (q0): not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| FREE FLOAT (tokens) = circulating − staked/locked/earning − issuer/foundation/treasury holdings − held buybacks — the one series every tab reads (free_float_tokens, R20) | 6913832880.0 |
| audit \| A3 Revenue Buyback \| Fees Q0 ($) | 2505750.78 |
| audit \| A3 Revenue Buyback \| Fees ÷ FDV (annualised) | 0.111820232 |
| audit \| A3 Revenue Buyback \| Implied buyback Q0 ($) = revenue × share | 0.0 |
| audit \| A3 Revenue Buyback \| Implied buyback Q0 (tokens) = $ ÷ avg price | 0.0 |
| audit \| A3 Revenue Buyback \| Implied − actual ($) | n/a — actual_buyback_usd (q0): not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Lock rate = locked inside circulating ÷ circulating (stake held by wallets outside circulating excluded) | 0.016576858 |
| audit \| A3 Revenue Buyback \| Lock: contract vs dashboard divergence (flagged beyond tolerance) | n/a — locked_tokens_dashboard (now): not applicable to this project — not applicable to this project's arch... |
| audit \| A3 Revenue Buyback \| Market cap ($) | 63891972.1 |
| audit \| A3 Revenue Buyback \| Materiality | medium |
| audit \| A3 Revenue Buyback \| Net absorption Q0 (tokens) = RETIRED buyback (burned + held) − emissions | n/a — retired_buyback_tokens (q0): not applicable to this project — not applicable to this project's archet... |
| audit \| A3 Revenue Buyback \| Net absorption, implied basis (tokens) | 0.0 |
| audit \| A3 Revenue Buyback \| Notes | ARCHETYPE 1 ONLY — archetype 3 removed 2026-09-14: Plume's own staking docs describe revenue sharing as BEI... |
| audit \| A3 Revenue Buyback \| PENDLE still in the OLD vePENDLE contract (deprecated, unmigrated) — NEVER summed into locked_tokens | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Per-product split (never collapsed into one number) | n/a — one split for every product (no per-product shares) |
| audit \| A3 Revenue Buyback \| Price — 90d average ($) | 0.0140287237 |
| audit \| A3 Revenue Buyback \| Price — spot ($) | 0.00908798998 |
| audit \| A3 Revenue Buyback \| Programmed? (contract-enforced vs revisable by governance) | yes |
| audit \| A3 Revenue Buyback \| RETIREMENT ÷ DILUTION (x) = RETIRED buyback ÷ (emissions + unlocks), per covered day — 1.0 is the crossover | n/a — nothing is emitted or unlocked: fixed supply: 10,000,000,000 PLUME minted at genesis; gross_issuance_... |
| audit \| A3 Revenue Buyback \| REVENUE TO HOLDERS ÷ NEW SUPPLY (x) = revenue sent to holders ($) ÷ value of new supply ($), same window, per covered day — A3's rank key (R20) | 0.0 |
| audit \| A3 Revenue Buyback \| Reserve balance — cross-check (protocol dashboard) | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Revenue Δ30d | 0.298134979 |
| audit \| A3 Revenue Buyback \| Revenue Δ3m | -0.0197189578 |
| audit \| A3 Revenue Buyback \| Revenue Δ6m | -0.885691283 |
| audit \| A3 Revenue Buyback \| Revenue Δ9m | BLOCKED — unequal coverage: Q0 (revenue_usd, q0) covers 90 days of a 90-day window; Q3 (revenue_usd, q3) co... |
| audit \| A3 Revenue Buyback \| Share applied to this window (not necessarily today's) | 0.0 |
| audit \| A3 Revenue Buyback \| Sky Savings Rate — the on-chain dollar savings rate (sUSDS ssr(), fetch/sky_ssr.py), beside the T-bill | n/a — Data: no rows stored |
| audit \| A3 Revenue Buyback \| Status of that window's split | n/a — no split documented for this window |
| audit \| A3 Revenue Buyback \| Symbol | PLUME |
| audit \| A3 Revenue Buyback \| Tokens locked (ve) | 116541518.0 |
| audit \| A3 Revenue Buyback \| Tokens locked — cross-check (protocol dashboard) | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Trend — a3_actual_buyback_pct (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | SERIES BREAK 2026-01-01 · – · STEP CHANGE at Q-3 · QoQ n/a |
| audit \| A3 Revenue Buyback \| Trend — a3_burned_vs_new_supply (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A3 Revenue Buyback \| Trend — a3_buyback_locked (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A3 Revenue Buyback \| Trend — a3_circ_retirement (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | SERIES BREAK 2026-01-01 · – · STEP CHANGE at Q-3 · QoQ n/a |
| audit \| A3 Revenue Buyback \| Trend — a3_fdv_retirement (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a — Q0 is part-held |
| audit \| A3 Revenue Buyback \| Trend — a3_implied_buyback_pct (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | SERIES BREAK 2026-01-01 · – · STEP CHANGE at Q-3 · 0/2 improved · QoQ n/a |
| audit \| A3 Revenue Buyback \| Trend — a3_net_absorption (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A3 Revenue Buyback \| Trend — a3_protocol_yield (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | n/a — no trajectory row |
| audit \| A3 Revenue Buyback \| Trend — a3_retire_vs_dilution (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A3 Revenue Buyback \| Trend — a3_retire_vs_dilution_now (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | n/a — no trajectory row |
| audit \| A3 Revenue Buyback \| Trend — a3_retired_tokens (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A3 Revenue Buyback \| Trend — a3_revenue_vs_new_supply (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a — Q-1 is part-held |
| audit \| A3 Revenue Buyback \| Umbrella staked $ (Aave only) — protocol risk cover, NOT AAVE supply, excluded from every float figure | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| sPENDLE + old vePENDLE (tokens) — sanity check against the press's >100M figures | n/a — locked_tokens_legacy_vependle (now): not applicable to this project — not applicable to this project'... |
| reader \| A3 Revenue Buyback \| 3-month T-bill | n/a |
| reader \| A3 Revenue Buyback \| Actual buyback, 90 days (tokens) | by design |
| reader \| A3 Revenue Buyback \| Actual buyback, last 90 days | by design |
| reader \| A3 Revenue Buyback \| Average lock duration (days) | by design |
| reader \| A3 Revenue Buyback \| Bought back and burned (tokens) | by design |
| reader \| A3 Revenue Buyback \| Bought back and held (tokens) | by design |
| reader \| A3 Revenue Buyback \| Bought back, paid to stakers | by design |
| reader \| A3 Revenue Buyback \| Burned ÷ (emissions + unlocks) | by design |
| reader \| A3 Revenue Buyback \| Buyback destination | n/a |
| reader \| A3 Revenue Buyback \| Buyback paid out as yield | by design |
| reader \| A3 Revenue Buyback \| Buyback status | n/a — no buyback programme declared |
| reader \| A3 Revenue Buyback \| Buyback to locked supply | by design |
| reader \| A3 Revenue Buyback \| Buyback ÷ revenue (x) | by design |
| reader \| A3 Revenue Buyback \| Buying pressure on float, % a year | 0.0 |
| reader \| A3 Revenue Buyback \| Circulating supply | 7030374400.0 |
| reader \| A3 Revenue Buyback \| Current documented share | 0.0 |
| reader \| A3 Revenue Buyback \| Effect on float | none |
| reader \| A3 Revenue Buyback \| Emissions in force, a year (tokens) | by design |
| reader \| A3 Revenue Buyback \| Emissions, last 90 days (tokens) | by design |
| reader \| A3 Revenue Buyback \| FDV | 90879899.8 |
| reader \| A3 Revenue Buyback \| Fees ÷ FDV, a year | 0.111820232 |
| reader \| A3 Revenue Buyback \| Fees, last 90 days | 2505750.78 |
| reader \| A3 Revenue Buyback \| Free float (tokens) | 6913832880.0 |
| reader \| A3 Revenue Buyback \| Holder value yield | 0.0 |
| reader \| A3 Revenue Buyback \| Implied buyback %, 3 months ago | 0.0 |
| reader \| A3 Revenue Buyback \| Implied buyback %, 6 months ago | 0.0 |
| reader \| A3 Revenue Buyback \| Implied buyback %, 9 months ago | 0.0 |
| reader \| A3 Revenue Buyback \| Implied buyback, % of supply a year | 0.0 |
| reader \| A3 Revenue Buyback \| Implied buyback, 90 days (tokens) | 0.0 |
| reader \| A3 Revenue Buyback \| Implied buyback, last 90 days | 0.0 |
| reader \| A3 Revenue Buyback \| Implied minus actual buyback ($) | by design |
| reader \| A3 Revenue Buyback \| Key: change vs previous quarter | n/a |
| reader \| A3 Revenue Buyback \| Lock rate, % of circulating | 0.016576858 |
| reader \| A3 Revenue Buyback \| Locked: chain vs dashboard gap | by design |
| reader \| A3 Revenue Buyback \| Market cap | 63891972.1 |
| reader \| A3 Revenue Buyback \| Materiality | medium |
| reader \| A3 Revenue Buyback \| Net absorption incl. unlocks | by design |
| reader \| A3 Revenue Buyback \| Net absorption, 90 days (tokens) | by design |
| reader \| A3 Revenue Buyback \| Net absorption, implied (tokens) | 0.0 |
| reader \| A3 Revenue Buyback \| Payout ratio | 0.0 |
| reader \| A3 Revenue Buyback \| Per-product split | n/a — one split for every product (no per-product shares) |
| reader \| A3 Revenue Buyback \| Price | 0.00908798998 |
| reader \| A3 Revenue Buyback \| Price, 90-day average | 0.0140287237 |
| reader \| A3 Revenue Buyback \| Programmed or discretionary | yes |
| reader \| A3 Revenue Buyback \| Quarter change: FDV retirement | n/a |
| reader \| A3 Revenue Buyback \| Quarter change: buyback locked | n/a |
| reader \| A3 Revenue Buyback \| Quarter change: implied buyback | n/a |
| reader \| A3 Revenue Buyback \| Quarter change: net absorption | n/a |
| reader \| A3 Revenue Buyback \| Quarter change: retired % | n/a |
| reader \| A3 Revenue Buyback \| Rank in A3 | unranked |
| reader \| A3 Revenue Buyback \| Reserve balance, dashboard | by design |
| reader \| A3 Revenue Buyback \| Reserve: chain vs dashboard gap | by design |
| reader \| A3 Revenue Buyback \| Retired ÷ (emis + unlocks), change | n/a |
| reader \| A3 Revenue Buyback \| Retired ÷ (emis + unlocks), latest | n/a |
| reader \| A3 Revenue Buyback \| Retired ÷ (emis + unlocks), −1 qtr | n/a |
| reader \| A3 Revenue Buyback \| Retired ÷ (emis + unlocks), −2 qtrs | n/a |
| reader \| A3 Revenue Buyback \| Retired ÷ (emis + unlocks), −3 qtrs | n/a |
| reader \| A3 Revenue Buyback \| Retired ÷ (emissions + unlocks) | n/a |
| reader \| A3 Revenue Buyback \| Retired, % of supply a year | by design |
| reader \| A3 Revenue Buyback \| Retired: burned + held (tokens) | by design |
| reader \| A3 Revenue Buyback \| Retirement rate ($), % of FDV | by design |
| reader \| A3 Revenue Buyback \| Retirement rate ($), % of mkt cap | by design |
| reader \| A3 Revenue Buyback \| Retirement rate, % of FDV supply | by design |
| reader \| A3 Revenue Buyback \| Retirement rate, % of circulating | by design |
| reader \| A3 Revenue Buyback \| Revenue base, last 90 days | 6298.78066 |
| reader \| A3 Revenue Buyback \| Revenue growth, selected period | -0.0275895917 |
| reader \| A3 Revenue Buyback \| Revenue share applied, 90 days | 0.0 |
| reader \| A3 Revenue Buyback \| Revenue to holders ÷ new supply (x) | 0.0 |
| reader \| A3 Revenue Buyback \| Share of buyback burned | 0.0 |
| reader \| A3 Revenue Buyback \| Staking APR, as published | by design |
| reader \| A3 Revenue Buyback \| Staking yield ($) | by design |
| reader \| A3 Revenue Buyback \| Staking yield (tokens) | by design |
| reader \| A3 Revenue Buyback \| Staking yield minus T-bill | by design |
| reader \| A3 Revenue Buyback \| Status of that share | n/a — no split documented for this window |
| reader \| A3 Revenue Buyback \| Supply figure complete? | — |
| reader \| A3 Revenue Buyback \| To holders ÷ new supply, latest | 0.0 |
| reader \| A3 Revenue Buyback \| To holders ÷ new supply, −1 qtr | blocked |
| reader \| A3 Revenue Buyback \| To holders ÷ new supply, −2 qtrs | blocked |
| reader \| A3 Revenue Buyback \| To holders ÷ new supply, −3 qtrs | blocked |
| reader \| A3 Revenue Buyback \| Token | PLUME |
| reader \| A3 Revenue Buyback \| Tokens locked or staked | 116541518.0 |
| reader \| A3 Revenue Buyback \| Tokens locked, protocol dashboard | by design |
| reader \| A3 Revenue Buyback \| Total dilution, % of float a year | n/a |
| reader \| A3 Revenue Buyback \| Unlocks, % of free float a year | by design |
| reader \| A3 Revenue Buyback \| Unlocks, last 90 days (tokens) | by design |
