# Next projects scoping: Pump.fun (PUMP), Injective (INJ), Solana P2P after 2026-08-25

Overnight lane 7, 2026-11-30. **Research only: nothing built, nothing wired, no config changed.** Every live read below was
keyless, sent with `User-Agent: token-metrics-check/1.0`, and is dated 2026-11-30 (UTC) unless stated. No key was used
and nothing billed was called. Where a figure was not read from a primary source it says so. Explorer labels were not
used to identify any wallet; every address below rests on the project's own page, the chain itself, or both.

Archetypes as in `reader.ARCHETYPE_KEYS` / SPEC.md: A1 Infrastructure (key: settlement per token, 1-year change),
A3 Revenue to holders (key: revenue sent to holders $ ÷ value of new supply $), A4 Permanent burn (key: burn ÷
issuance, or burn ÷ pool release for a pre-minted supply).

---

## (a1) Pump.fun — PUMP

### Archetype

**A3 primary, A4 secondary.** A documented programme turns protocol revenue into market buybacks of PUMP; since
2026-04-28 every bought token is burned. PUMP is pre-minted (mint authority null, see below), so there is no issuance:
the A4 key is burn ÷ pool release (the Uniswap precedent), and A3's "new supply" is unlocks only.

Evidence (primary, read 2026-11-30):

- pump.fun/pump-token (the old `fees.pump.fun` and `fees.pump.fun/api/buybacks` now 301 to it): "Half of every dollar
  Pump.fun earns buys $PUMP on the open market, then burns it forever." Methodology: "From 24 Oct 2025, "Revenue"
  includes all Pump.fun bonding curve, PumpSwap, and Terminal revenue (Solana, Base, Ethereum L1, BNB) net of referral
  fees and cash backs, exclusive of Mayhem Mode. As of 28 Apr 2026, 50% of revenue is programmatically locked and
  allocated to be burned for one year." Headline on the page: "Total bought back and burnt $515.55M / 180.24B $PUMP
  burned".
- pump.fun/docs/april-28-announcement (disclaimer-only page): purchases are not an obligation "except to the extent that
  purchases, if any, are executed automatically by smart contract code deployed on-chain prior to April 28, 2026 (UTC)".
- Same page, a notice the reader must carry: "Since the introduction of the custom pairs, the fee dashboard does not
  correctly reflect the revenue and buyback amount. This will be fixed soon."
- History (DefiLlama adapter header `fees/pumpdotfun.ts`, used only for dates, each checked against the page's daily
  series): buyback began 2025-07-14 at ~100% of pump's slice; 50% from 2026-04-28. The page's daily series shows
  `buybackPercentage` 100.5% on 2026-04-27 and 52.65% on 2026-04-29, which matches.

### Supply (chain read)

| Item | Value | Source |
|---|---|---|
| Mint | `pumpCmXqMfrsAkQ5r49WcJnRayYRqmXz6ae8H7H9Dfn` (SPL Token-2022, 6 decimals) | Solana RPC `getAccountInfo`; also linked on pump.fun/pump-token |
| Mint authority / freeze authority | **null / null** (no issuance possible) | same read |
| Transfer hook | present, authority `DMdBa812dBW1CHVhmTyUyVcrBnSbZbfoFC7U14k4riH1` | same read (purpose not investigated) |
| Total supply | **819,492,619,469.43** PUMP at slot 475,912,617 | RPC `getTokenSupply` |
| Implied burned | 1T − 819.49B = 180.51B, vs the page's 180.24B bought-and-burned (the 0.27B gap is not explained; likely other burns) | derived |
| Circulating | 351,651,331,016 (CoinGecko `pump-fun`, cross-check only, not first-party) | CoinGecko free API |

### Buyback and burn wallets (with evidence)

| Address | Role | Evidence |
|---|---|---|
| `2ifjKjqtETDeHXKsrRxeKWUuwUtXxNS4HepT6eftj6Qz` | current buy-and-burn wallet (pump.fun + PumpSwap), from 2026-11-04 | listed under "Burn addresses" on pump.fun/pump-token; on chain: tx `5yE3fVov…dtdP` (2026-11-30 21:03 UTC) is a `burnChecked` of 13,135,223.26 PUMP from its token account `7rGfGqbx…Zuu`, authority 2ifjKj; its other recent txs are Jupiter-routed SOL→PUMP swaps into the same token account |
| `78hoB7emUo7zF5kdNf9TFxzpLRKCy8Jgft5cu69Byuax` | buy-and-burn wallet (Trading Terminal), from 2026-11-04 | listed under "Burn addresses" on pump.fun/pump-token; PUMP balance 0 now (consistent with burn-after-buy); no burn tx sampled |
| `G8CcfRffqZWHSAQJXLDfwbAkGE95SddUqVXnTrL4kqjm` | holding wallet for bought PUMP until 2026-04-28 | on chain: tx `5yc86uJe…u3P2` (2026-04-28 20:52 UTC) `burn` of **123,100,000,000** PUMP, and `5S2tpm7q…m8CT` (21:16 UTC) `burnChecked` of 941,340,809.82; balance now 0. Named in DefiLlama's adapter, not on the pump.fun page |
| `99mRw3Ez…m4F3c`, `9jHrTCwp…KCXM`, `3YNxfRAE…rqx`, `88uq8JNL…iE`, `3vkpy5YH…WTi` | earlier buyback wallets (2025-07 to 2026-11-04) | DefiLlama adapter only (it says "wallets supplied by the pump.fun team" for the 2026-11-04 pair). Balances read 0 to 0.31 PUMP. **Not on a pump.fun page: treat as unverified until a historical burn/buy tx is sampled for each.** |
| `pfeeUxB6jkeY1Hxd7CsFCAjcbHA9rWtchMGdZ6VojVZ` | pump fee program (SweepBuyback) that funds the wallets since 2026-11-04 | DefiLlama adapter only; not verified on chain this round |

Consequence for the build: before 2026-04-28 the bought PUMP was **held** (A3 "retired = held"), then 124.04B were
burned in one day (a lumpy, declared one-off: the rolling-T12M rule applies). From 2026-04-28 buys are burned within
the day, so burned ≈ bought.

### Unlock schedule

- First-party: the weekly newsletter on pump.fun/pump-token says (Newsletter #3, week of 2026-07-13 to 19) "the first
  major $PUMP unlocks happened for investors & team members last week", and (#4, 2026-07-27) "~84.5% of the unlocked
  tokens have never left the recipient wallets". That dates the cliff to mid-July 2026 (one year after the July 2025
  token sale).
- **NOT VERIFIED from a primary source:** the allocation table and the post-cliff vesting curve. pump.fun/ico,
  /tokenomics and /docs/pump-token return the app shell with no tokenomics. DefiLlama's unlocks API
  (`api.llama.fi/emission/pump`) answers HTTP 402 (Pro only). Next step: identify the vesting/escrow accounts from
  `getTokenLargestAccounts` (public RPC answered 429 three times; a keyed RPC or a slower retry is needed) and read the
  vesting program's schedule accounts directly. Until then "new supply" is the repo's `unlock_release_tokens` method
  (fall in the summed non-circulating stock), which needs that wallet set.

### Metrics the repo builds for A3/A4 (Hyperliquid is the template) and their sources

| Metric (config key) | Primary source | Check source | Keyless? |
|---|---|---|---|
| `price_usd`, `market_cap_usd`, `circulating_supply`, `total_supply`, `max_supply` | price: CoinGecko `pump-fun` (repo convention); total supply: RPC `getTokenSupply` (first-party chain read); max 1T | DefiLlama coins `solana:pumpCm…Dfn`; CoinGecko total 819.51B vs chain 819.49B | yes |
| `fees_usd` | DefiLlama `summary/fees/pump` (parent `parent#pump`; children `pump.fun`, `pumpswap`, `terminal`, `pump.fun-mobile-app`, `pump.fun-perps`). Live: 1,004 days 2024-03-01..2026-11-29; 90-day fees $427.9M | pump.fun/pump-token embedded daily series (`revenueUsd`) | yes |
| `revenue_usd` | DefiLlama `parent#pump` dailyRevenue (90 d $148.8M) | pump-token `revenueUsd` (90 d $139.1M, −7%; the page's own custom-pairs caveat applies) | yes |
| `holders_revenue_usd` / `actual_buyback_usd` | pump.fun/pump-token embedded daily JSON: `buybacksUsd`, `buybacksSol`, `pumpTokensBought`, `buybackPercentage`, `cumulativeBuybackUsd`, 505 rows 2025-07-14..2026-11-30 (last row `isPartial`). 90 d (from 2026-09-02): $69.48M, 16.56B PUMP | DefiLlama `pump.fun` dailyHoldersRevenue (counts PUMP received by the buyback wallets via Allium): 90 d $68.78M (−1%) | yes, but a rendered-page scrape (tier 3): the JSON API was retired |
| `actual_buyback_tokens` | same series, `pumpTokensBought` | chain: daily fall in `getTokenSupply` (all burns, forward-only; RPC has no historical supply) | yes |
| `gross_burn_tokens`, `burn_address_balance` | daily `getTokenSupply` delta (no burn address: SPL `burnChecked` destroys); plus the one-off 2026-04-28 burn | page `pumpTokensBought` after 2026-04-28 | yes (forward); history needs an indexer (Allium/Dune) |
| `treasury_holding_tokens` | not identified (Pump Foundation / team wallets not published) | — | **gap** |
| `emissions_tokens`, `gross_issuance_tokens` | declared zero: mint authority null | chain | yes |
| `unlock_release_tokens` (outflows a–f) | needs the vesting wallet set — see above | DefiLlama emissions (paid) | **gap / paid** |
| `buyback_fund_balance` | the two burn wallets' SOL/USDC balances (RPC `getBalance`, `getTokenAccountsByOwner`) | — | yes |
| `locked_tokens` / staking | no PUMP staking programme found | — | n/a |
| `protocol_tvl_usd` | DefiLlama `pumpswap` TVL ($246.0M) | — | yes |

Rough A3 read (not a stored number): 90-day revenue to holders ≈ $69.5M against new supply = unlocks (unmeasured). The
A4 key needs the pool-release denominator, which is the same unmeasured unlock series.

---

## (a2) Injective — INJ

Already in `config.PROJECTS` as `[1, 4]` with `burn_read_method: protocol_level`, no burn series (RUNBOOK R-gap list,
"Injective / Render burn series"). The config's notes are partly stale, see below.

### Archetype

**A1 primary (native chain asset: gas, staking), A4 secondary (auction burn).** An A3 case exists in substance (the
auction basket is exchange-fee revenue paid out to whoever burns INJ), but the repo treats a burn as A4 and the
programme is small against issuance; keep `[1, 4]`.

### Burn auction (chain read, LCD `sentry.lcd.injective.network`)

- Module docs (docs.injective.network/developers-native/injective/auction): "The auction module periodically obtains a
  basket of tokens accumulated from trading fees from the exchange module and auctions the basket to the highest bidder
  in an open English auction for INJ. The winner of this auction receives the basket of tokens and the winning INJ bid
  amount from this auction is burned."
- **Not weekly any more.** `auction/v1beta1/params`: `auction_period` 2,419,200 s = **28 days**; `bidders_whitelist` =
  [`inj1ez42atafr3ujpudsuk666jpjj9t53sehcynh3a`, `inj10n78w79xhxmytnuhjcck633nj4e7hrqaglgnfz`]. Gov proposal **563**
  (passed 2025-09-30) "Update Community Burn Auction Cadence and Whitelist Contribution Contract": 30 → 28 days and
  whitelists "the smart contract that will collect all community contributions". Proposal **571** (passed 2025-10-20)
  raised basket caps. `inj10n78…nfz` is a CosmWasm contract labelled "Auction" (code 2098), admin `inj1ez42…h3a`: this
  is the **Community BuyBack** contribution contract and has won every round since 223.
- Burn destination: none. The `auction` module account `inj1j4yzhgjm00ch3h0p9kel7g8sp6g045qf32pzlj` holds the
  `burner` permission and destroys the bid (bank `BurnCoins`). The config's warning stands: do not read 0x1111…1111.
- Per-round series: indexer `sentry.exchange.grpc-web.injective.network/api/exchange/auction/v2/auctions` (20 rounds,
  keyless). Last rounds (INJ burned): 232 (2026-08-05) 27,399.94; 233 25,199.62; 234 29,245.99; 235 24,006.78;
  **236 (2026-11-25) 21,375.00** = LCD `last_auction_result` exactly. 90 days (rounds 234-236) ≈ 74,628 INJ; last 13
  rounds ≈ 450,225 INJ. The indexer returns only the last 20 rounds; older rounds need an archive node or block events.
- Running total, first-party: injective.com/inj "INJ Burned to Date 7,000,000+"; gov proposal 617 (Jan 2026) "To date,
  approximately 6.85 million INJ have been permanently removed from circulation." (injective.com/burn answers 404.)
- The config's "Monthly Community BuyBack plus the weekly burn auction" is **one 28-day mechanism** now (as RUNBOOK
  already noted).

### Inflation (dynamic supply) and staking (chain read)

| Item | Value | Source |
|---|---|---|
| Mint params | `inflation_min` 2.2%, `inflation_max` 4.4%, `goal_bonded` 60%, `inflation_rate_change` 0.5, `blocks_per_year` 63,072,000 | `cosmos/mint/v1beta1/params`; set by gov **617 "The INJ Supply Squeeze"** (passed 2026-01-19); before it, INJ 3.0 steps (392 → 409 → 429 → 443 → 472: max 10% → 8.875%) |
| Current inflation | **4.4%** (at the cap: bonded ratio 45.7% < 60% goal) | `cosmos/mint/v1beta1/inflation` |
| Annual provisions | **5,450,961 INJ/yr** (≈ 1.34M INJ per 90 days) | `cosmos/mint/v1beta1/annual_provisions` |
| Bank supply | **123,885,475 INJ** | `cosmos/bank/v1beta1/supply/by_denom?denom=inj`; Injective explorer stats `inj_supply` 123,885,358 agrees |
| Bonded / not bonded | 56,563,298 / 2,083,764 INJ | `cosmos/staking/v1beta1/pool` |
| Community tax | 5% | `cosmos/distribution/v1beta1/params` |
| Derived nominal staking APR | 4.4% × 0.95 ÷ 0.4566 ≈ **9.2%** (before commission) | computed from the four reads above |
| Exchange fee share to relayers | 40% (`relayer_fee_share_rate`); the rest of exchange fees feeds the auction basket | `injective/exchange/v1beta1/exchangeParams` |

**Headline:** 90-day burn ≈ 74.6k INJ against ≈ 1.34M INJ issued: **burn ÷ issuance ≈ 0.06x**, i.e. INJ is net
inflationary by about 4%/yr at today's parameters, whatever the marketing says ("deflationary by design"). Unverified:
whether any other burn path exists outside the auction (none found).

### Supply and unlocks

- First-party (injective.com/inj): "100% of INJ is already in circulation. There are no future unlocks, no vesting
  schedules, and no insider token releases." So A1/A4 new supply = issuance only.
- **Supply reconciliation NOT established.** Three figures disagree: bank supply 123.89M; CoinGecko circulating = total
  = 100,000,000 (stale, do not use); the ERC-20 INJ on Ethereum `0xe28b3B32…ca30` has totalSupply 100,000,000 of which
  94,934,443 sit in the Peggy bridge `0xF955C57f…D6f3` (address from LCD `peggy/v1/params`), leaving ~5.07M ERC-20 INJ
  outside the bridge. Whether that 5.07M is in addition to the 123.89M native supply was not settled. Recommend
  `total_supply` = bank supply (chain, first-party) with the ERC-20 float as a named reference until resolved.

### Metrics the repo builds for A1/A4 (Ethereum/Solana are the template) and their sources

| Metric | Primary | Check | Keyless? |
|---|---|---|---|
| `price_usd`, `market_cap_usd` | CoinGecko `injective-protocol` ($5.90) | DefiLlama coins | yes |
| `total_supply`, `circulating_supply` | LCD bank supply (daily read; RPC has history only via archive) | explorer `api/explorer/v1/stats.inj_supply` | yes |
| `gross_issuance_tokens` | daily bank-supply delta + that day's auction burn (exact), or `annual_provisions`/365 (rate in force) | mint inflation × supply | yes |
| `gross_burn_tokens` | auction indexer per round (lumpy, 28-day cadence: declared discrete flow) | LCD `last_auction_result` | yes (last 20 rounds only) |
| `staking_yield_pct` | computed from mint + staking pool + distribution params | — | yes |
| `locked_tokens` | staking pool bonded + not-bonded | — | yes |
| `fees_usd` | DefiLlama `summary/fees/injective` (1,952 days from 2021-07-17; methodology "Transaction Fees"; Revenue = "Transaction Fees + Auction Fees (INJ burned in auctions)"; 90 d $750,912) | auction burn × price | yes |
| `tvl_usd` | DefiLlama `v2/historicalChainTvl/Injective` (1,483 rows, latest $13.98M) | — | yes |
| `stablecoin_supply_usd` | DefiLlama `stablecoincharts/Injective` (847 rows, $79.3M) | — | yes |
| `dex_volume_usd` | DefiLlama `overview/dexs/injective` (1,952 rows) | — | yes |
| `tx_count` | explorer stats `txs_total` (cumulative, forward-only diff; 24 h 2,052,737) | — | yes |
| `active_addresses` | not found as a daily series | — | gap |
| `settlement_volume_usd` (A1 key) | **no source**: Artemis has no Injective series in the repo and its keyless endpoint now 307-redirects; P2P leg not available | — | **gap: A1 key stays unmeasured** |

---

## (b) Solana daily P2P transfer volume in USD after 2026-08-25 (Dune and Artemis excluded)

Requirement: wallet-to-wallet (P2P) transfer value in USD per day, native SOL plus SPL, from 2026-08-25 forward,
publishable as a derived metric. No route below was queried with a key; "live" means a keyless check made today.

| Route | Still updating? | Coverage start | Granularity | Terms (quoted where read) | Cost | P2P USD query shape |
|---|---|---|---|---|---|---|
| **Coinbase CDP SQL API** `solana.transfers` (+ `solana.instructions`) | Yes per docs ("< 250ms end-to-end from tip of chain"); public beta. Not run (needs a CDP key) | "Approximately 3 months of historical data available as of 12-Aug-2026 launch"; "About 3 months of history is retained" (rolling) | per transfer: `block_time, tx_id, source_owner, destination_owner, mint, amount, action, instruction_id`; native SOL rows have empty `mint` | CDP Terms page (coinbase.com/legal/cloud/terms-of-service) answered 403; **commercial / publishing clause NOT read** | "1,000 free queries every month", then $0.0083/query; limits: 30 s timeout, 50,000 rows, 2 qps | one query per day per mint group: `SELECT mint, SUM(amount) FROM solana.transfers WHERE block_time >= D AND block_time < D+1 AND action = 1 AND source_owner <> destination_owner AND mint IN (…) GROUP BY mint`, × DefiLlama daily price; P2P filter (drop program-owned owners / DEX-routed transfers) via `instruction_id` join to `solana.instructions.executing_account`. No USD in the table. Whether 2026-08-25 is still inside the rolling window today is **unverified**; start capture now |
| **Bitquery** Solana V1 archive | Yes (commercial product); not queried | "Transfers & Txns via the V1 API, from March 2020" | per transfer, GraphQL aggregates by date | bitquery.io/pricing: Personal "Personal-use license … no commercial use"; Pro/Scale "Commercial-use license"; redistribution not addressed | Pro $69-99/mo + Solana archive pack $350/mo yearly ($500 monthly); free trial is real-time only, "Archive history is not included in the trial" | `Solana { Transfers(date: …) { sum(of: Transfer_AmountInUSD?) } }` grouped by day; USD field and P2P filters **unverified** |
| Allium (`solana.assets.transfers`, used by DefiLlama's Pump adapter) | Yes (DefiLlama runs it daily) | not read (docs behind login) | per transfer | terms not read | 20,000 free developer credits (signup page); Explorer query run $0.01 (machine-payments page); otherwise sales | Explorer SQL `SUM(usd_amount)` by day with owner filters — schema **unverified** (login-gated) |
| Flipside `solana.core.ez_transfers` | **No longer reachable**: flipsidecrypto.xyz redirects to `/lander`, docs return 503/403. Flipside sold its data business to SonarX (press release 2026-05-19; secondary source) | — | — | — | SonarX: enterprise, unpriced | ruled out as a free route |
| BigQuery `bigquery-public-data.crypto_solana_mainnet_us` | **Stale per user reports**: Google community thread "stopped updating on March 31, 2025", still stale late Nov 2025; Solana absent from Google's Blockchain Analytics schema page. Could not check `MAX(block_timestamp)` (bq: no credentials) | — | — | — | $6.25/TiB after 1 TiB free | ruled out unless a dry-run shows fresh data |
| Token Terminal `facts.token_transfers` | Yes per docs (Solana rows) | not stated | per transfer, no USD column | not read | raw tables only on "Datashare: Custom pricing" (BigQuery/Snowflake); Free/Pro plans have no raw data | SQL in own BigQuery project, join their Prices dataset |
| Goldsky Turbo / Mirror | Yes | not stated | per transfer (`solana.token_transfers` schema; stablecoin-only source has no USD) | not read | $100 one-time credit; Turbo $0.10/worker-hr + $1 per 100k events after 1M → Solana-wide transfers (tens of millions/day) cost hundreds of $/day | stream all transfers, aggregate yourself; impractical |
| SQD Portal | **Live** (keyless): `portal.sqd.dev/datasets/solana-mainnet/metadata` `start_block: 0`, `real_time: true`, head slot 475,914,716 | genesis | raw instructions / token balances, no transfer view, no USD | "Commercial use requires a paid plan; Public and Testing are for development and evaluation." | Starter $99/mo (25 GB/mo), Growth $499 (400 GB) | decode every System/SPL transfer instruction yourself; data caps far below a full Solana day: impractical |
| The Graph / Substreams | Solana supported ("Extract data from several blockchains (Solana, …)") | not read | raw blocks | not read | provider pricing not read | custom Substreams module + sink; a build, not a query |
| Helius | Yes | — | **per address only** (`getTransfersByAddress`, `getTransactionsForAddress`) | — | free 1M credits/mo; $49-$999 | no network-wide feed: ruled out |
| Solscan Pro | Yes | — | per account / per token (`v2-account-transfer`, `v2-token-transfer`); `chaininfo` has tx count only | — | not read | ruled out for network-wide P2P |
| Covalent / GoldRush | not established (Solana network doc 404) | — | wallet-level API | — | — | ruled out pending docs |
| Coin Metrics community | R36: no transfer values in the community tier | — | — | — | — | ruled out |

### Recommendation

1. **Coinbase CDP SQL API, starting immediately, forward capture.** Cheapest route that is live and covers native SOL +
   SPL with owner columns: a daily job of ~10-30 queries (one per day per mint group, inside the 30-second limit) fits
   the 1,000 free queries a month. Price with the DefiLlama coins history the repo already reads. Its rolling ~3-month
   window means the days near 2026-08-25 may already be gone; whatever is still retained should be pulled first.
   Blockers: a CDP key (Jake), and reading the CDP terms clause on publishing derived data (the page answered 403 here).
2. **Bitquery Pro + Solana archive pack** as the backfill and the second source (the 2026-08-25 → start-of-CDP gap,
   and a check on CDP's totals): published prices (≈ $420-600 a month), an explicit "Commercial-use license" on Pro,
   history from March 2020. Confirm that a USD amount field exists on Solana V1 transfers before buying. Allium is the
   alternative to price if Bitquery's USD field or P2P filter falls short: DefiLlama already relies on it for Solana,
   but its terms, schema and price could not be read here.

Whichever is chosen, the P2P definition must match the Artemis series it replaces (transfers between non-program
wallets, excluding DEX/NFT legs). Validate on an overlap window: the repo's Artemis export for Solana must be compared
on days before 2026-08-25, which CDP can no longer reach, so the overlap check falls to Bitquery or Allium.

## What could not be verified

- PUMP allocation table and vesting curve; the vesting/escrow wallets (public RPC 429 on `getTokenLargestAccounts`;
  unlocks API is paid).
- The five pre-2026-11-04 PUMP buyback wallets and the fee program `pfee…` rest on DefiLlama's adapter only.
- The 0.27B PUMP difference between chain-implied burns and the page's buy-and-burn total.
- INJ supply reconciliation (native 123.89M vs ERC-20 100M with 5.07M outside the Peggy bridge); INJ auction rounds
  before round 218 (indexer keeps 20).
- CDP: terms on derived/published data, whether 2026-08-25 is still retained, whether a network-wide daily aggregate
  fits the 30-second limit. Bitquery: the USD field on Solana transfers. Allium: schema, coverage, terms, price.
  BigQuery Solana freshness (no credentials). Token Terminal, Goldsky, Substreams terms.

## R37 (Jake 2026-12-01): Solana P2P after 2026-08-25

**For now.** After 2026-08-25 the P2P leg stays a labelled gap: "P2P source pending: Artemis stopped 2026-08-25".
Coinbase CDP is out because Jake has no credentials.

**BigQuery freshness check (laptop): `python solana_bq_freshness.py`.** This is the cheapest possible check: free
metadata reads, then one capped query. The script finds the blocks table by name and avoids PowerShell's quoting
of `bq` arguments. The equivalent `bq` steps:
1. `bq show --format=prettyjson bigquery-public-data:crypto_solana_mainnet_us.Blocks` reads metadata only and is
   free. It returns `lastModifiedTime` (ms since epoch), `numRows` and `timePartitioning`.
2. `SELECT MAX(block_timestamp) AS last_ts, COUNT(*) AS n FROM bigquery-public-data.crypto_solana_mainnet_us.Blocks
   WHERE block_timestamp >= TIMESTAMP('2026-11-28')`. The partition filter keeps it to four days of one 8-byte
   column, about 10–20 MB if current and 0 B if stale. It runs `--dry_run` first, then for real with
   `--maximum_bytes_billed=50000000`, so it fails rather than bill more than 50 MB.
   - **Current**: `last_ts` is within a day of the run. The next step is a dry run of the P2P query from
     2026-06-01 to yesterday, sized against the 1 TiB free tier. Nothing paid beyond that without Jake's yes.
   - **Stale**: `last_ts` is NULL and `n` = 0. That confirms the community reports that the dataset stopped updating
     on 2025-03-31, so we rule it out.

**Likely long-term source: Allium's free Solana institutional programme** (allium.so/solana). Jake may apply. If
access lands we would use:
- `stablecoins.metrics.volume_daily` for the stablecoin leg. It is daily, in USD and per chain; filter `chain =
  'solana'`.
- Solana token transfers (`solana.assets.transfers`, the table DefiLlama's Pump adapter reads) for the non-stablecoin
  leg plus native SOL: `SUM(usd_amount)` by day, dropping program-owned senders/receivers and DEX-routed transfers so
  that it is P2P and not swaps.

What it would need:
- the schema and column names checked once logged in;
- an overlap calibration against the Artemis P2P CSV over 2026-06-01..2026-08-25: a labelled seam, never scaled; if
  the gap is large or drifts month to month, don't join;
- the programme's terms read for publishing/redistribution;
- the query cost in credits.

rwa.xyz's Solana stablecoin CSV is a stablecoin-only backup.
