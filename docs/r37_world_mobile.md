# R37 — World Mobile (WMTX) unparked: A2 Coordination with an A3 element

Jake, 2026-11-30 (overnight lane 4). Read 2026-11-30 ~21:15–22:00 UTC, keyless only: World Mobile's statistics API
(`stats.worldmobilechain.com/api/v1`), Koios (Cardano), public RPCs (Base `base-rpc.publicnode.com`, BNB
`bsc-rpc.publicnode.com`, Ethereum `ethereum-rpc.publicnode.com` / `eth.drpc.org`, Arbitrum), User-Agent
`token-metrics-check/1.0`. Code: `fetch/wm_stats.py` (tier `wm_stats`), config block "ROUND 37 — WORLD MOBILE UNPARKED".
Dump: `fixtures/real_world_mobile.json` (`asof_exempt`).

## Sources: the stats API, endpoint by endpoint

| Endpoint | Answers | Used for | Chain check |
|---|---|---|---|
| `/supply` | 200 | `wm_onchain_supply_tokens` 960,666,302.36 (Base 257,078,206.23 + BNB 50,199,361.79 + Arbitrum 93,778.56 + Solana 2,486,253.19 + Cardano 650,808,702.58); staking legs | Base / BNB / Arbitrum `totalSupply` and Koios `asset_info` equal the API to the token |
| `/supply` `.locked` | 200 | `wm_staking_other_tokens` 369,506,366.28 = Core 54,382,457.28 + Premier 13,335,785.98 + Vested 1,206,564.22 + Network Builders 1,339,737.79 + Cardano staking 299,241,821 (the two Locked Staking legs 8,917,063.48 + 32,872,831.26 are `locked_tokens`, wm_supply) | Base legs = `balanceOf` / `totalSupply` on Base exactly; Cardano staking 299.2M has no single address (not checked, labelled) |
| `/staking` | 200 | `wm_staking_reward_outflow_tokens` (Cardano epochs + Core ended periods), `wm_staking_rewards_paid_cum_tokens` 25,807,112 (Cardano 22,945,664 + Core 2,688,770 + Premier 172,678) | payer not found on chain (check b) |
| `/buyback/monthly` | 200 | `wm_buyback_tokens` / `wm_buyback_usd` per day: 167 buys 2026-11-11..11-30, 540,386.25 WMTX for $8,330.43 (Base 87 / 270,280.65 / $4,191.20 USDC; BNB 80 / 270,105.60 / $4,139.23 USDT) | all-time WMTX = what the buyback contract holds on Base + BNB (270,280.65 + 270,105.60), to 6 dp |
| `/buyback/purchases` | 200 (7 pages) | every purchase's receipt read (check c) | 167/167 receipts: stablecoin leaves 0xDFb7, WMTX returns to it |
| `/buyback/wallet` | 200 | address of the Base buyback wallet 0x0b6e6E04…3ad8e3 (15 inflows of 3,568,776 on 2026-11-25 from 0x5b4d69eb…237b) | `balanceOf` = 8,337,974.00 (more than the listed inflows) |
| `/buyback` | 200 | the older buyback account 0x202dB9EE…81cf2 (24 swaps to 2026-07, 101,999 WMTX) | `balanceOf` Base 30,590.18, BNB 38,307.88 |
| `/airnode-payouts` | 200 | `wm_airnode_payouts_usd` monthly, 2024-06..2026-10, total $4,551,666.51; 2026-09 $329,160.22, 2026-10 $341,610.04 | none possible (stablecoin route not published) |
| `/holders` | 200 | `wm_holders_count` 78,791 (Solana's read failed — PARTIAL, named) | — |
| `/bridges` | 200 | not stored (CCIP mint/burn counters; the recovery `mint()` of 2026-11-30, 338,403.02, appears there as a Base "mint") | used only as a cross-check |
| `/chain` | 200 | not stored (World Mobile Chain tx counts are already read from Blockscout, `own_chain_tx_count`) | — |

**robots.txt** of the host (read 2026-11-30): `User-agent: * Allow: /` … `Disallow: /api/` (comment: "Machine surfaces, not
pages: no value in an index"). The register's rule is that a robots-disallowed path is not used; the brief names the API.
The tier reads it behind `config.WM_STATS_API_ALLOWED = True` (decision 1). Off, only the chain series are read.

## What is wired (as of 2026-11-30)

| Line | Value | Treatment |
|---|---|---|
| Circulating (in use) | 851,874,782 (CoinGecko; World Mobile and its API publish no circulating figure) | unchanged |
| Staked / locked | Locked Staking read on chain (`locked_tokens`, wm_supply): Base 8,917,063.48 + Cardano script 35,055,074.31 = 43,972,137.79 (the API says 32,872,831.26 for the Cardano leg: the script holds 2,182,243 more) + 369,506,366.28 other programmes = 413,478,504.07 | off the float (`free_float_lock_extra`) |
| Held buybacks (issuer-held) | 8,947,258.31 = buyback contract 540,386.25 (Base + BNB) + buyback wallet 8,337,974.00 + old account 68,898.06 | circulating, OFF the float (`HELD_BUYBACK_FLOAT`, subtract) |
| **Free float** | **429,449,019.62** on 2026-11-30 (WM-only build of the dump; free float market cap $6.64M) | `free_float.py`, one series |
| Staking reward outflow | Cardano epoch 18 (2026-11-07) 1,246,641; Core 2026-10 1,747,192; paid to date 25.81M | outflow from issuer holdings = float pressure, **not issuance** |
| Recovery mints net of burns | since 2026-09-30: Base `mint()` 44,959,054.41 − Ethereum burns 1,082,542.79 = **43,876,511.62** new supply | new supply unless matched (check a) |
| AirNode payouts | ~$330K/month (2026-09 $329,160; 2026-10 $341,610) | A2 demand-line CANDIDATE, labelled, no cell (decision 2) |

## Check (a) — the Base recovery mints against Ethereum recovery burns

Base WMTX 0x3e31…E98D, every `Transfer` from 0x0 in blocks 51,968,527 (2026-09-30 00:00) .. 64,418,244 (2026-11-30 21:26):
314 mint logs, of which **23 are direct `mint()` calls** (tx sent to the token, selector 0x40c10f19), the rest CCIP pool
mints. Ethereum 0xDBB5…39D7 (deprecated), every `Transfer` to 0x0 in blocks 26,016,000..26,530,782: 1,987 burns, of which
70 after 2026-09-30.

| Base mint (UTC) | WMTX | To | Minter | Matched Ethereum burn |
|---|---|---|---|---|
| 10-05 05:18 | 10 | 0x03fb…0254 (itself) | 0x03fb…0254 | none |
| 10-07 09:33 | 4,998,601 | 0x0c78…4969 | 0x03fb | none |
| 10-23 09:52 | 12,840,322.35 | 0x03fb | 0x03fb | none |
| 10-27 13:58 | 111.909 | **0x58f4…84a2 (claim contract)** | 0xf4e5…c161 | **YES**: 111.909, 10-27 13:42 via 0xfb66…1a78 (tx 0x00720df3…) |
| 10-28 06:52 | 120.19551 | 0x58f4 | 0xf4e5 | **YES**: 48.91818 + 71.27733 on 10-28 06:32 / 06:41 |
| 10-30 07:17 | 11,142,105.59 | 0x03fb | 0x03fb | none |
| 11-03 06:17 | 2,092.711003 | 0x58f4 | 0x03fb | **YES**: 15.236985 (10-29) + 2,077.474018 (10-30) |
| 11-05 06:32 | 55,241.297962 | 0x58f4 | 0x03fb | PARTIAL: 15 burns 11-03..11-05 total 78,899.01 |
| 11-09 10:41 | 1,039,794.73 | 0x03fb | 0x03fb | none |
| 11-10 06:02 / 10:06 | 59,024.95 / 1,158,916.92 | 0x03fb | 0x03fb | none |
| 11-12 07:24 / 07:49 | 2,496,023.13 / 133,634.41 | 0x03fb | 0x03fb | none |
| 11-17 08:52 / 13:20 | 28,972.84 / 19,153.48 | 0x03fb | 0x03fb | none |
| 11-20 10:25 | 262,950.43 | 0x03fb | 0x03fb | none |
| 11-24 07:48 / 09:19 | 202,557.28 / 1,000 | 0x03fb | 0x03fb | none |
| 11-25 07:05, 11-26 03:03, 11-27 05:42 | 1,803,606.726 ×2, 1,803,606.725 | 0x03fb | 0x03fb | none |
| 11-26 03:30 | 4,769,198 | 0x03fb | 0x03fb | none |
| 11-30 06:14 | 338,403.02 | 0x03fb | 0x03fb | none |

The "18 recovery mints, 39.9M": the 18 self-mints by 0x03fb…0254 total **39,902,887.30** (10-05 + the 17 from 10-23). They
are NOT matched by Ethereum burns: Ethereum burns since 2026-09-30 total **1,082,542.79** (68 through the migration
contract 0xfb6626917a2ea7cc68ee6ed567cb5232ecb71a78, selector 0xa05e1f52, 2026-10-27..11-29 = 1,081,694.21; 2 through the
ERC-4337 EntryPoint = 848.58). Tx-level match: 3 claim-contract mints exactly (2,324.82), one partly (55,241.30 against
78,899.01); 1,000,470.38 burned after 11-05 has no matching mint (the claim contract is presumably paid from the
self-minted stock: it holds 0 now). Ethereum's deprecated supply still reads 1,493,853,278.83 less these burns.
Treatment (brief): new supply unless matched by burns → **net 43,876,511.62 since 09-30** (39,902,887.30 − 1,082,542.79 =
38,820,344.51 on the 18 alone). Evidence: `basescan.org/tx/<hash>`, `etherscan.io/tx/<hash>` for each hash above
(full hashes in the run log of `wm_recovery_*` and the scan files of the session).

## Check (b) — the Cardano wallet that pays staking rewards (Koios)

| Probe | Result |
|---|---|
| API epoch 18 timestamp 2026-11-07 07:19:00 (first = last date): every tx in blocks 14,168,850..14,168,860 (325 txs, `tx_info` with assets) | **no tx moves WMTx** in that window |
| 5 blocks 14,168,853..857 (175 txs): any tx paying WMTx to ≥ 5 outputs | none |
| 40 sampled key-address holders (5k–500k WMTx), their txs 2026-11-05..11-08 | none received WMTx |
| the 30 largest key-address holders, tx counts since 2026-10-23 | no monthly burst; busiest addr1qy7jvvm3…(3.69M, 131 txs) and addr1q8yc34a0…(2.00M, 47 txs on 10-23/10-31) do not coincide with epoch 17/18 dates |

**NOT FOUND.** The epoch payouts are not pushed on chain at the oracle's epoch time; the most likely mechanism is
claim-based (rewards credited, paid when claimed). Without an asset-tx history query (Koios `asset_txs` timed out at
100 s, twice) the payer cannot be named keylessly. The outflow series stays the API's figure, labelled.

## Check (c) — the buyback contract 0xDFb707d783D31C8E91114dE7Af55552e20335BEb and its USDT funding

| Item | Base | BNB Chain |
|---|---|---|
| Contract (`buyback/purchases.contracts`) | 0xDFb7…5BEb | same address |
| owner() | 0x4f696c3edfc3568a46269e18cab26a1baddd2277 | same |
| Executor (every purchase tx sender) | 0x431E57aC…1af69 (scheduler) | same |
| Purchases (receipts read, 167/167) | 87, USDC 4,191.20 out of 0xDFb7 → adapter 0x39073a46… → pool 0x18c772b1… | 80, USDT 4,139.23 out of 0xDFb7 → 0x4b04fc86… (+0.5 via 0x37885f1e…) |
| WMTX bought, held | 270,280.65 (all still in 0xDFb7) | 270,105.60 (all still in 0xDFb7) |
| Stablecoin balance now | USDC 8,909.81 | USDT 8,861.77 |
| Implied funding (balance + spent) | ≈ 13,101.0 USDC | ≈ **13,001.5 USDT** |
| Funding tx | not read | **NOT TRACED**: no USDT `Transfer` into 0xDFb7 in the window the keyless RPC serves (publicnode keeps ~1 day of BNB logs; the other public BNB RPCs answer "limit exceeded"; BscScan / Etherscan v2 refuse keyless BNB; no archive node for `eth_getCode` bisection) |

Evidence: `bscscan.com/address/0xDFb707d783D31C8E91114dE7Af55552e20335BEb`, `basescan.org/address/0xDFb7…5BEb`. The
contract buys and HOLDS: nothing has left it, so every WMTX bought is issuer-held (off the float).

## Check (d) — the ~104.5M WMTx in Cardano script addresses (Koios)

Every WMTx holder (Koios `asset_addresses`, 16,040 addresses, 650,284,198.34), bech32-decoded: **307,857,374.02 at
script-payment addresses, 50 scripts**. Types from Koios `script_info`.

| Script hash (payment) | WMTx | Type | What it is |
|---|---|---|---|
| bfe884df…a780 | 55,012,501.00 | native multisig, 2 of 3 (keys fc6b9ee4, **1439074e**, d23f7f80) | **the 104.5M** (with the next) — one signer set, INFERRED issuer treasury |
| a959ae72…9ec6 | 49,453,333.47 | native multisig, 2 of 3 (**1439074e**, f2fd48cc, fb078683) | **the 104.5M** (55,012,501 + 49,453,333 = 104,465,834) |
| f531d9f1…0790 | 31,040,821.57 | native multisig, 2 of 3 (fb078683, **1439074e**, bfb40e6d) | same signer family |
| dc144da5…ce05 | 8,525,108.21 | native multisig, 2 of 3 (fb078683, **1439074e**, a1f53ca1) | same signer family |
| a765c006…bea4, 1df477ff…4f5b, 52540c24…ee6c, d4106472…4d50 | 50,000,000 + 50,000,000 + 20,000,000 + 1,338,689.74 | never spent (script not revealed) | share the STAKE credential of f531 / dc14 (…x9pu8ggcz6nhxwe32lxnmc2dpxr2hdlarnd9wv4kellul…) — same family |
| 7f457b5a…2027 | 35,055,074.31 | Plutus V3 | Cardano Locked Staking addr1w9l52766… (wm_supply's `locked_tokens_cardano`) |
| 21 other Plutus scripts | ~7.2M | Plutus V1–V3 | DEX pools / small contracts (largest ea07b733… 2,443,180.60, c3e28c36… 1,335,097 over 58 addresses) |

Attribution: the 104.5M are **two 2-of-3 native multisigs sharing signer key 1439074e…**; the same key signs two more
(39.57M), and four never-spent scripts (121.34M) share their stake credential — **265.37M in one signer family, 40.8% of
Cardano WMTx, INFERRED World Mobile (no primary source labels it)**. Not a staking lock or vesting contract (no Plutus
logic, no time lock). Not taken out of circulating or the float here (decision 3). Evidence:
`cardanoscan.io/address/<address>`, Koios `script_info` for each hash.

## Decisions for Jake (with recommendations)

1. **The stats API is robots-disallowed (`/api/`)** — recommend keep it ON (it is the issuer's own figures, every stored
   value is chain-checked, ~6 calls a day) and ask World Mobile for written permission; switch: `WM_STATS_API_ALLOWED`.
2. **AirNode payouts (~$330K/month)** — recommend an **A2 supplier payment**, not customer revenue: it is World Mobile
   paying operators who supply coverage (the whitepaper's AirNode role is paid in fiat), so it is the network's
   supply-side cost; as a demand line it is only a floor proxy for the customer revenue that funds it. Keep it a labelled
   candidate until the company's revenue figure is published.
3. **The 265.37M multisig family on Cardano (incl. the 104.5M)** — recommend tagging INFERRED issuer-held and taking it
   OFF the free float (Jake's rule: issuer / treasury holdings), but not out of circulating until a primary source names it.
4. **Recovery mints** — treated as new supply net of burns (43.88M since 09-30). Recommend asking World Mobile for the
   re-issue ledger; until then the counted re-issue stays 0 (G7 0a) and the mints stay new supply.
5. **Staking rewards** — outflow from issuer holdings (float pressure), never issuance — as briefed; the Cardano payer is
   unknown (check b), so the series is the API's, labelled.

## done_check on the WM-only build (fixtures/real_world_mobile.json, as-of 2026-11-30)

World Mobile is judged (no longer PARKED) and reads **NOT READY, 29 blockers**: unranked (no measured key); the A2 key
(customer revenue per token emitted) is n/a — `customer_revenue_usd` is an empty stub (the AirNode payouts are only a
labelled candidate, decision 2); holder value / net holder yield / payout ratio n/a (the buyback is held, so nothing is
`retired_buyback_tokens` / `holder_value_revenue_usd` yet: the wm_buyback series are not mapped into the A3 cells);
total dilution and net float pressure n/a (no outflow category declared: the staking-reward outflow is wired as a
series, not as a category); rule-3 suspects (subsidy cover, leakage, unlocks, uniformity); S13 lines "not yet split";
insider share of stake (no issuer wallet list — check d's INFERRED family is the candidate). `total_supply_gross` was
refused on the run (out_of_bounds; its allowance ended 2026-11-30). free_float `check_workbook` / `check_nets` /
`check_burns` on the same build: 0 / 0 / 0 violations.
