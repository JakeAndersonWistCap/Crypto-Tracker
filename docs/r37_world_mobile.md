# R37 — World Mobile (WMTX) unparked: A2 Coordination with an A3 element

## R38 — the Alchemy route and Jake's two decisions (Jake 2026-12-01)

**Why.** Jake's laptop run `python -m fetch.wm_chain --history 2026-09-08 --history-eth 2026-09-30` stored the stocks
(`wm_staking_base_tokens`, `wm_buyback_held_tokens`, `wm_multisig_2of3_tokens`, `wm_signer_family_tokens`) and
`wm_recovery_burn_tokens` (66 rows) but failed `wm_buyback_base`, `wm_buyback_bsc`, `wm_reward_*` and `wm_recovery`
(Base): HTTP 429 from mainnet.base.org / base-rpc.publicnode.com, HTTP 525 from eth.llamarpc.com, BNB chunks beyond the
free RPC's log horizon. `wm_bnb_usdt_trace.py` failed too: Etherscan v2's free plan refused BNB Chain.

**The route (code: `fetch/wm_chain.py`, config block "ROUND 38").** Every Base / BNB Chain / Ethereum history read now
goes to Alchemy (`base-mainnet`, `bnb-mainnet`, `eth-mainnet` `.g.alchemy.com/v2/<key>`), the key being
`ALCHEMY_API_KEY` from `.env` through the repo's one loader (`fetch.chain.alchemy_endpoint` / `alchemy_key_problem`;
`python -m fetch.wm_chain` now loads `.env` itself, as `token_metrics.py` does). Alchemy's Free tier serves `eth_getLogs`
over 10 blocks a call (`config.ALCHEMY_GETLOGS_MAX_RANGE`, from Alchemy's own error body) — about 400,000 calls for
the Base history — so every Transfer read uses `alchemy_getAssetTransfers` instead (category `erc20`, one token, from /
to one address, 1,000 a page, paged by `pageKey`; Base, BNB and Ethereum are on Alchemy's Transfers API list,
`config.TRANSFER_FIRST_CHAINS`). Shape checked on 2026-12-01 against Alchemy's public demo key on Base (USDC into the
buyback contract: `uniqueId …:log:N`, `rawContract.value`, `metadata.blockTimestamp`); the demo key answered 429 to
everything else, so no figure below was read through it. The zero address is not a Transfers-API filter (it is the
API's default for an unset side), so the mint read (Base) and the burn read (Ethereum) take every transfer of the token
in the range and keep those from / to 0x0. Core's Stake check reads the top-up's receipt instead of a log scan. 429s are
retried with backoff and each call is paced to the plan's compute units (`fetch.base.Http`). The BNB canary is gone
(Alchemy serves BNB history), and `--history` now applies to BNB too. Messages pass `fetch.chain.redact_urls`; no URL
is printed past `/v2/`; User-Agent `token-metrics-check/1.0`.

* **No `ALCHEMY_API_KEY`:** every flow logs `NOT READ — ALCHEMY_API_KEY is not set …` (never 0); the latest-state
  stocks still try the keyless list.
* **BNB Chain not enabled on the key's app:** Alchemy answers that the network is not enabled; the run logs
  `wm_buyback_bsc: … NOT READ — Alchemy answered that bnb-mainnet is not enabled for this key's app (…): the bsc leg
  stays UNTRACED`, the BNB cursor does not move, and the days are read once the network is on.

**Decision 1 — the 104.5M.** The two 2-of-3 multisigs (104,465,834.47) sit inside the 265,370,453.99 signer group, and
the group is already the ~266M gap between Tokenomist's released (1,118,000,000) and the circulating in use
(851,874,782 = 266,125,218). They stay OFF the free float and are NOT subtracted again (`WM_CHAIN["family_in_circulating"]
= False`, unchanged). Labelled **inferred** on the free float and issuer-held cells (`config.FREE_FLOAT_CAVEAT["World
Mobile"]`, said by `build_workbook._free_float_note`) and on both series' labels, "until World Mobile's feed says
whether their circulating figure includes the group". No figure changes.

**Decision 2 — the reward-source rule, sharpened.** Only tokens the buyback Safe 0x0b6e6E040dB8b03BFd82ec7B1b2F9A23A03ad8e3
or the buyback contract 0xDFb707d783D31C8E91114dE7Af55552e20335BEb BOUGHT with a stablecoin count as revenue-funded; the
Safe's 4,769,198.00 recovery self-mint (2026-11-26) never does, and nothing else does either. Implemented in
`WmChain.rewards`: each revenue source and each pull treasury keeps its own FIFO lot ledger, every event of all of them
is booked in one chain order, and a transfer between two of them carries the sender's drawn lots to the receiver (so a
reward paid from tokens the Safe passed to a treasury is split by what the Safe held). A lot entering a revenue source is
`revenue` only when the same transaction moves a stablecoin OUT of that source (`_purchases`; Base: USDC,
`WM_CHAIN["purchase_stablecoins"]` — no other Base stablecoin address is on file, none is guessed); everything else —
the self-mint, the 0x5b4d… transfers without a stablecoin leg, a mint, the node / staking pool, another treasury — is
`new_supply`. Core top-ups are split the same way. A revenue source's own sends to a wallet outside the issuer side are
drawn from its ledger but are not counted as rewards (none is identified as one). The ledger state carries
`"rule": "r38"`; a state from the R37b rule is reopened from `scan_from_block`. Checked on a synthetic ledger (a
self-mint lot of 100 and a bought lot of 50 in the Safe, 120 sent to the Premier treasury, 110 paid out, 30 Safe → Core
top-up): 100 new supply + 40 revenue-funded.

What this changes in the stored figures: nothing yet. R37b measured revenue-funded rewards 0 (no reward treasury ever
received from the buyback contract or the Safe, and the Safe has made no outflow), and the rule only narrows what can
be revenue-funded. The fixture is unchanged: no value read keyless changed.

**Laptop, in order** (each prints one `alchemy <network>: key from .env (not shown)` line per network first):

1. `python -m fetch.wm_chain --history 2026-09-08 --history-eth 2026-09-30` — `ok` lines for `wm_buyback_base_tokens` /
   `_usd` (Base, 2026-09-08..yesterday; 270,280.65 WMTX for $4,191.20 over 11-16..11-30 per R37b), `wm_buyback_bsc_*`
   (or the plain `bnb-mainnet is not enabled` NOT READ), the three `wm_reward_*` series (R37b keyless: 0 / 2,090,068.10 /
   0 over 09-08..11-30), `wm_recovery_mint_tokens` and `wm_recovery_new_supply_tokens` (R37b: 38,877,910.63 net), the
   burns again, then `rows stored: N`.
2. `python wm_bnb_usdt_trace.py` — USDT into 0xDFb7…5BEb on BNB, line by line (date, from, amount, bscscan tx link), then
   `funded … | spent on purchases (out) … | balance now …` and the difference against the implied ~13,001.5, then each
   funder's own USDT sources one hop back. Or the plain not-enabled message and stop.

## R38b — World Mobile's done-check cells (Jake 2026-12-01)

Jake's live done_check (1 Dec): World Mobile the only NOT READY project, 41 cells. Each is now computed, or reads a code
whose reason carries an allowed class and a clear-by date (`done_check.classify`: BLOCKED + a date on or after the
as-of). Config block "ROUND 38b". The two dates are REVIEW DATES set here for Jake to confirm — not promises from World
Mobile: `WM_LAPTOP_BY` = 2026-12-08 (the laptop's Alchemy history run and re-dump), `WM_FEED_BY` = 2027-01-31 (Jake's
request to World Mobile for an official feed). Every text puts the date first, so a cut comment still carries it.

| Cell(s) | Cause | Fix | What Jake must supply |
|---|---|---|---|
| Master / A3 / Trajectory FDV ($), Master / A3 Fees ÷ FDV — BROKEN measuring_point_changed | FDV = price x total_supply (option C from the first day total_supply_gross and Cardano are both held; CoinGecko's 2B before), and CoinGecko's own FDV filled any LATER day ours did not form (a hole in either leg, or the as-of day before its price) — CoinGecko after ours, which the guard reads as the declared legs overlapping. Reproduced on the dump plus a synthetic option-C history with a 7-day Cardano hole: exactly these five cells BROKEN | `FDV_COINGECKO_BEFORE_ONLY`: CoinGecko's FDV only before our first total (the declared order); `series_handover` total_supply (coingecko → derived:option_c) and fdv_usd declared 2026-12-01, composition change = the 2B cap → option C (a SERIES BREAK on the Trajectory). On the same synthetic store: FDV ok | nothing (confirm on the live build) |
| Summary FDV / Comparison Fees ÷ FDV — history, no clear-by date | the same FDV row, through its history note | same fix (the value forms) | nothing |
| Regression guard: A2 FREE FLOAT, A2 SUPPLY TRAJECTORY, CP FREE FLOAT | a value last run (the stats-API float), n/a now: the float waited on `wm_cardano_staking_tokens` (not readable) | the cause fixed, the guard untouched: Cardano staking is an EXPLICIT 0 deduction (below), so the float forms (728,647,811.66 on the dump build = circulating 851,874,782 − Locked Staking 43,972,137.79 − Base programmes 70,278,155.34 − held buybacks 8,976,677.21) | nothing |
| Summary / Comparison Net float pressure, Buying pressure on float | the float; then `float_buying_tokens` no rows | `FLOAT_BUYING_BOUGHT`: buying = `wm_buyback_bought_tokens` (WMTX the buyback contract bought with a stablecoin, Base + BNB, on the days both are read); until BNB is read: BLOCKED, clears by 2026-12-08 | the laptop run (Alchemy, BNB enabled on the app) |
| Summary / Comparison Total dilution % of float, Total dilution tokens a year | the float | computed (25.42% of the float a year on the dump build: rewards (a) + vesting + recovery self-mints (e)) | nothing |
| Summary / Comparison Dilution % of market cap, Net holder yield — blocked (wm_reward_new_supply_tokens no value) | the laptop's reward read failed (429s) | the Alchemy route (R38); until stored: `SERIES_PENDING`, BLOCKED, clears by 2026-12-08 (on the dump build, which holds the R37b keyless read, dilution % of market cap is computed) | the laptop run |
| Summary / Comparison Holder value yield, Payout ratio, Net holder yield | `holder_value_revenue_usd` no rows | `HOLDER_VALUE["World Mobile"]`: credited = `wm_buyback_revenue_usd` = USDC (Base) + USDT (BNB) the buyback contract spent on WMTX, on the days both chains are read — bought with a stablecoin only; the Safe's 4.77M self-mint never counts; until BNB is read: BLOCKED, clears by 2026-12-08 | the laptop run |
| Summary Protocol revenue, Revenue growth; Comparison Revenue ÷ market cap; Summary Archetype key (customer_revenue_usd gap); Summary Rank "unranked, no date" | no revenue series: DefiLlama has no World Mobile adapter; the AirNode payouts are a supplier payment, not revenue | `SERIES_PENDING` revenue_usd / fees_usd / customer_revenue_usd: BLOCKED, clears by 2027-01-31 (the feed); the rank carries the key's date | World Mobile's official revenue feed (or a primary revenue figure) |
| Comparison Fees / Revenue / Holder revenue (S13), Holder share — "not yet split" (not an allowed code) | no REVENUE_SPLIT for World Mobile | `NOT_YET_SPLIT_PENDING`: code n/a, BLOCKED, clears by 2027-01-31 | the feed |
| Comparison Subsidy cover (x) (+8 audit cells), Leakage (ii) — rule-3 "no supply-side incentive (b)" | the default text names an absent mechanism; World Mobile does pay suppliers — in stablecoin | `CP_PENDING_TEXT` SUBSIDY COVER: the AirNode payouts ($329,160.22 Sep, $341,610.04 Oct, company-stated) are stablecoin, an A2 supplier payment, NOT a WMTX outflow, so they do not fit (b); whether WMTX from the 29% pool reaches AirNode / EarthNode operators is for the feed — BLOCKED, clears by 2027-01-31 | the feed (operator rewards in WMTX, if any) |
| A2 / A3 Total dilution % of float a year, A3 Burned ÷ (emissions + unlocks), CP Unlocks Q0 — rule-3 "no non-circulating wallet set" | the unlock leg exists (a published vesting) but no wallet set is measured | `UNLOCK_LEG_PENDING`: the non-circulating wallets are not settled (the signer group INFERRED); only the Community Fund vesting is published (wm_vesting_release_tokens, outflow e) — BLOCKED, clears by 2027-01-31 | the issuer wallet list (proposal below) |
| CP UNIFORMITY — rule-3 "nothing is paid to stakers" (wrong: World Mobile pays staking rewards) | default text | `CP_PENDING_TEXT` UNIFORMITY: stakers are paid (Core / Premier / Locked on Base, Cardano holding rewards); the staker yield is not formed — Base rewards after the laptop run, the Cardano payer not on chain — BLOCKED, clears by 2027-01-31 | the laptop run; the feed (Cardano rewards) |
| Comparison Insider share — "MISSING E - needs issuer wallet list (Jake)" | no wallet list decided | the list is PROPOSED below (not wired); the cell: BLOCKED, clears by 2027-01-31 | Jake's decision on the list |
| Summary Net supply change, % a year and 90 days (dump build only; not on Jake's list) | the dump's circulating ends 2026-11-30 and the build's as-of is 12-01 (the as-of day holds no reading); a build at 11-30 forms both | none: a dump-vintage artefact; the live store reads the as-of day | nothing |

**Cardano staking, an explicit 0 (Jake R38b).** World Mobile's Cardano holding rewards are a monthly snapshot of WMTx
held in the holder's own wallet; nothing is locked. On file: `staking_terms` (World Mobile's MiCA whitepaper,
https://worldmobiletoken.com/mica_whitepaper_wmtx.pdf, read 2026-09-15: Cardano "monthly snapshot", no lock period) and
check (d) of R37b (Koios: the programme's WMTx sit in no Cardano script). The "verified wallet" wording is Jake's; the
worldmobiletoken.com staking pages answered HTTP 403 to this tool on 2026-12-01 and were not read. The float's lock leg
is `locked_tokens` + `wm_staking_base_tokens`; the reason is on the free float / issuer-held cell notes
(`FREE_FLOAT_CAVEAT`), beside decision 1 (the signer group: inferred, not subtracted).

**Proposed issuer wallet list (NOT wired; for Jake's decision).**

| Wallet | Chain | Evidence |
|---|---|---|
| script bfe884dfc9ba88137a0cbce73a6ccdebb7d39a2d5ff204e70dc1a780 | Cardano | 2-of-3 native multisig, signer key 1439074e…; 55,012,501.00 WMTx (Koios, 2026-12-01) |
| script a959ae721471c97aa44cd75a4c8770138424699f03cd8547be579ec6 | Cardano | 2-of-3 native multisig, same signer key; 49,453,333.47 |
| scripts f531d9f1c93b601f6721e3eacdd7e1016c38f22cf634ece26fe70790, dc144da53e6a51eaec04fbda95e526b4d724188af12a901f9cb2ce05 | Cardano | the two other 2-of-3 multisigs on key 1439074e…; 31,040,821.57 and 8,525,108.21 |
| scripts a765c006da9a90b0ea7f530ec50003b84a99842f55bc10dea7e8bea4, 1df477ff53bd42cf213c1d96a5de06059ab59b0e2660030379934f5b, 52540c2424368950b32933be205298e51d1b32662e7aced52916ee6c, d4106472671d7e76f27b243d37276ee15fb2949932324f00be454d50 | Cardano | never-spent scripts on the multisigs' stake credential; 50M, 50M, 20M, 1,338,689.74 (the group: 265,370,453.99 = the released-but-not-circulating gap within 0.3%) |
| buyback Safe 0x0b6e6E040dB8b03BFd82ec7B1b2F9A23A03ad8e3 | Base | holds 8,337,974.00: 4,769,198.00 recovery self-mint (2026-11-26) + 3,568,776.00 from 0x5b4d69ebe3597d047fca56b2c0cf99af7d96237b |
| buyback contract 0xDFb707d783D31C8E91114dE7Af55552e20335BEb | Base + BNB | the purchases (stablecoin out, WMTX in); owner 0x4f696c3e…2277 |
| old buyback account 0x202dB9EE2d891E85880AB3e6eaEf5Ba6DaB81cf2 | Base + BNB | held WMTX (R37b held buybacks) |
| recovery minter 0x03fb0f5caba1f02d6582f55839ac2cff29330254 | Base | the direct mint() caller; 18 self-mints, 39,902,887.30; holds 0 |
| self-mint recipients 0x72d4efe7…76a4 (12,840,322.35), 0x0d070796…92fe (11,142,105.59), 0x4ea63c96…c53b (5,411,820.18), 0x0529ea58…53b7 (2,496,023.13), 0x3e35737e…b751 (1,158,916.92), 0x4ff1d40f…09a1 (1,039,794.73), 0x5b4d69ebe3597d047fca56b2c0cf99af7d96237b (19,153.48) | Base | received the minter's self-mints (R37b; the truncated addresses are not on file in full — to be written out from the chain before wiring) |
| reward hub 0x0c78911473bfc3cca7e048a87497aefcf78b4969; reward treasuries 0x882a7408383200426b9a75992663d365a507dfec, 0x1178ba99eea0f605f854a3726be1879a6ba15a5d; claim contract 0x58f46f0e4ac2abc5715c58700ebd5e3d67c184a2 | Base | issuer-side (`WM_CHAIN["issuer_side"]`): the hub received the 4,998,601 mint and funds the treasuries |

Rebuilt from the repo dump (fixtures/real_world_mobile.json, as-of 2026-12-01): 31 blockers before R38b, 2 after (the
two net-supply cells above, a dump-vintage artefact). The live store has rows the dump does not (total_supply_gross,
the as-of day's circulating), so the live done_check is the confirmation.

## R37b — World Mobile built from the chain (Jake 2026-12-01)

Jake's decisions, 2026-12-01: the stats API stays OFF (`config.WM_STATS_API_ALLOWED = False`; robots.txt disallows
`/api/`, and the repo never routes around robots.txt) and EVERY series is built from the chain or another permitted
public source. "Turning the switch on" = World Mobile is built and judged on that chain path: `fetch/wm_chain.py` (tier
`wm_chain`, config block "ROUND 37b", `config.WM_CHAIN`) is the active path; `fetch/wm_stats.py` reads nothing while
the API switch is off. Jake will ask World Mobile for an official feed. Read 2026-12-01 ~09:30–12:30 UTC, keyless:
public RPCs (Base `base-rpc.publicnode.com`, BNB `bsc-rpc.publicnode.com`, Ethereum `ethereum-rpc.publicnode.com`),
Koios (Cardano), Tokenomist and Kraken public pages; User-Agent `token-metrics-check/1.0`. Nothing from the API is used
except the AirNode figures, kept as a labelled company-stated manual entry (below). The dump
`fixtures/real_world_mobile.json` is rewritten: the 198 `wm_stats` rows are dropped, 654 `wm_chain` rows added, as-of
2026-12-01 (`asof_exempt`).

**Keyless horizons (read 2026-12-01):** Base logs are served from block ~51,000,000 (2026-09-07; earlier answers
"Archive requests require a personal token"), so Base flows start 2026-09-08. Ethereum logs from 2026-09-30 (block
26,086,570). BNB logs about a day back — and beyond that the RPC answers an EMPTY LIST, not an error, so a BNB day is
read only when every 10k-block chunk holds at least one WMTX Transfer (the canary); otherwise NOT READ. BNB archive state
(`eth_call` at an old block) is refused too. base.blockscout.com sits behind a Cloudflare challenge (not used).

### What each series is built from

| Series | Built from | Value | Treatment |
|---|---|---|---|
| Circulating | CoinGecko (unchanged; World Mobile publishes none) | 851,874,782 (2026-11-30) | the circulating in use |
| Total / max supply | `total_supply_gross` (Base + BNB + Arbitrum + Solana on chain) + `wmtx_cardano_supply_tokens` (Koios) — the option-B view replaces the API's `totalOnChains`; cap 2,000,000,000 | — | cap: Ethereum ERC20Capped, Kraken ("852M of 2B", kraken.com/prices/world-mobile-token), Tokenomist (total = max = 2B); third-party 2.58B inflation claims ignored |
| Locked Staking | `locked_tokens` (wm_supply: Base 0xBD4f…02Ae + Cardano script, unchanged) | 43,972,137.79 | off the float |
| Base staking programmes | `wm_staking_base_tokens` = Core 54,396,067.34 + Premier 13,335,785.98 + Network Builders 1,339,737.79 (balanceOf) + Vested 1,206,564.22 (totalSupply) | 70,278,155.34 | off the float |
| Cardano staking | `wm_cardano_staking_tokens` — NOT READ: a monthly snapshot of wallets that stay liquid (MiCA whitepaper: no lock, Cardano "monthly snapshot"); no contract, no address (check (d): it is not in any Cardano script) | unknown | off the float by rule — so the free float is **n/a** with this leg named, never formed without it |
| Held buybacks | `wm_buyback_held_tokens` = balanceOf: buyback contract 0xDFb707d783D31C8E91114dE7Af55552e20335BEb Base 291,286.98 + BNB 278,518.17, buyback Safe 0x0b6e6E040dB8b03BFd82ec7B1b2F9A23A03ad8e3 8,337,974.00, old account 0x202d…1cf2 Base 30,590.18 + BNB 38,307.88 | 8,976,677.21 (12-01) | off the float (HELD_BUYBACK_FLOAT) |
| Buybacks per day, Base | `wm_buyback_base_tokens` / `_usd`: WMTX Transfer INTO 0xDFb7, USDC Transfer OUT of it, per complete UTC day | 270,280.65 WMTX for $4,191.20, 2026-11-16..11-30 (= the contract's purchases; the first WMTX it moved on Base is block 58,219,948, 2026-11-16 13:06 UTC) | stored per day |
| Buybacks per day, BNB | `wm_buyback_bsc_tokens` / `_usd` (USDT) | history 2026-11-11..11-30 NOT READ (beyond the keyless horizon); forward from the first daily run | the stock (278,518.17 held) is read |
| Cardano 2-of-3 multisigs | `wm_multisig_2of3_tokens` (Koios `credential_utxos`, scripts bfe884dfc9ba…1a780 + a959ae721471…79ec6) | 104,465,834.47 | outside the circulating in use (below) |
| Signer family | `wm_signer_family_tokens` (8 scripts, `config.WM_CHAIN["cardano_signer_family"]`) | 265,370,453.99 | outside the circulating in use (below) |
| Staking rewards (Base), split | `wm_reward_revenue_funded_tokens` / `wm_reward_new_supply_tokens` / `wm_reward_untraced_tokens` — the reward-source rule (below) | 0 / 2,090,068.10 / 0 (2026-09-08..11-30) | new supply → outflow (a); revenue-funded → holder value |
| Staking rewards (Cardano) | not read — no payer on chain (check (b)) | unknown | named in outflow (a)'s `pending` |
| Recovery mints | `wm_recovery_mint_tokens` (every direct `mint()` on Base), `wm_recovery_new_supply_tokens` (self-mints − matched) | self-mints 39,902,887.30 − matched 1,024,976.67 = **38,877,910.63** | new supply, outflow (e) |
| Ethereum burns | `wm_recovery_burn_tokens` (Transfer to 0x0 on the deprecated contract, 2026-09-30..11-30) | 1,082,542.79 | the matching test |
| Vesting | `wm_vesting_release_tokens` (EVIDENCE_LADDER: published schedule, PARTIAL) | 833,333.33 on the 7th of each month | new supply when released, outflow (e) |
| AirNode payouts | `wm_airnode_payouts_usd` — manual_overrides.csv, company-stated | 2026-09 $329,160.22, 2026-10 $341,610.04 | A2 SUPPLIER PAYMENT, labelled; not customer revenue, not in any key |
| Holders | none (the API's count is not read; no keyless all-chain count) | — | — |

### The reward-source rule — implemented and measured

Rule (Jake): a staking reward funded from the buyback contract or the buyback Safe is revenue-funded holder value; a
reward from the 29% node / staking pool or another treasury is new supply on the float. Code: `fetch/wm_chain.py`
`classify` (revenue iff the tokens came from `WM_CHAIN["revenue_sources"]` = 0xDFb7…5BEb, 0x0b6e…d8e3) and `fifo_draw`
(each reward is drawn oldest-first from its treasury's own inflow lots; a treasury's balance at the scan start is one
opening lot — new supply when the scan starts before the revenue sources' first transfer, block 58,219,948, so nothing
from them can be in it; otherwise "untraced", never put in either class).

The reward treasuries, found on chain (Base, 2026-09-07..12-01):

| Programme | Pays from | Evidence | Inflows traced | Rewards measured |
|---|---|---|---|---|
| Premier Staking 0xD069…6795 | treasury 0x882a7408383200426b9a75992663d365a507dfec (pull by allowance) | 60 of the 93 Approvals to Premier are from it | opening 160,839.98 (before block 58.2M: new supply) + 200,000 from 0x0c78…4969 | 85,854.82 paid to 60 stakers |
| Locked Staking 0xBD4f…02Ae | treasury 0x1178ba99eea0f605f854a3726be1879a6ba15a5d (pull) | the contract's treasury event (topic 0x21eb5487) names it | 10 from 0x882a, 100,000 from 0x3e35…b751 (09-13), 2,000,000 from 0x0c78 | 5,136.24 paid |
| Core Staking 0x1970…6b8c | its own balance above stake | a withdrawal event carries one amount (principal + reward together) | top-ups = inflows with no Stake event: 2,000,000 from 0x0c78 on 2026-10-09 | the top-ups (2,000,000) |

**Upstream:** 0x0c78911473bfc3cca7e048a87497aefcf78b4969 (the reward hub) has ONE inflow — the direct `mint()` of
4,998,601 WMTX on 2026-10-07 by the recovery minter — and paid it on: Core 2,000,000, Locked treasury 2,000,000, 0x3957…3222
768,481 (→ 0x46ee…, a programme not identified), Premier treasury 200,000, Vested Staking 30,000. **Measured split
2026-09-08..11-30: revenue-funded 0; new supply 2,090,068.10; untraced 0.** No reward treasury received a single token
from the buyback contract or the Safe (the Safe has made NO outflow at all). The 4,998,601 mint is not counted again in
(e): it reaches holders through (a) when paid.

**Flag for Jake:** the buyback Safe 0x0b6e…d8e3 is not purely bought tokens — of its 8,337,974.00, 4,769,198.00 came
from a recovery self-mint (2026-11-26, from 0x03fb…0254) and 3,568,776.00 in 15 transfers from 0x5b4d69ebe3597d047fca56b2c0cf99af7d96237b
(itself funded 3,568,776 by 0x63d9e5db… on 2026-11-24 and 19,153.48 by the recovery minter). Under the rule as given, a
reward the Safe paid would count as revenue-funded although 57% of its stock is newly minted. It has paid nothing, so
nothing is mis-credited today; one more hop (classify the Safe's own inflows) would close it — a decision for Jake.
**Decided in R38 (above):** only tokens the Safe / the buyback contract bought with a stablecoin are revenue-funded;
the self-mint portion never is.

### The Base self-mints (the "18 mints, 39.9M") against Ethereum burns

The recovery minter 0x03fb0f5caba1f02d6582f55839ac2cff29330254 minted itself 18 times (2026-10-05..11-30) =
39,902,887.30 WMTX, and holds 0 now. Where it went (every transfer read): 0x72d4efe7…76a4 12,840,322.35; 0x0d070796…92fe
11,142,105.59; 0x4ea63c96…c53b 5,411,820.18; the buyback Safe 0x0b6e… 4,769,198.00; 0x0529ea58…53b7 2,496,023.13;
0x3e35737e…b751 1,158,916.92; 0x4ff1d40f…09a1 1,039,794.73; **the claim contract 0x58f46f0e4ac2abc5715c58700ebd5e3d67c184a2
1,024,976.67** (6 transfers, 11-10..11-30, each the same amount as a self-mint of that day); 0x5b4d… 19,153.48; two dust
transfers (address-poisoning zero-value transfers ignored).

**Matching burns, looked for:** every Ethereum burn 2026-09-30..11-30 (Transfer to 0x0 on 0xDBB5…39D7, the migration
contract 0xfb66…1a78 and the ERC-4337 EntryPoint) totals **1,082,542.79**, and the claim contract's inflows total
**1,082,542.79** to the cent: 57,566.12 by direct `mint()` to it (10-27..11-05) + 1,024,976.67 from the minter. So the
claim contract pays out exactly what Ethereum holders burned. **Matched: 1,024,976.67 of the 18 self-mints. Unmatched,
new supply: 38,877,910.63.** No other Ethereum burn exists to match the rest (Ethereum's deprecated supply is not burned).
The self-mints of 2026-09-22/23 (41,228,706.69, the snapshot re-issue) stay the declared restatement (G6,
`recovery_restatement_until`), not new supply. Treatment: `wm_recovery_new_supply_tokens` = self-mints − the minter's
transfers to the claim contract, per day (outflow (e)); a later burn-matched transfer lowers it on its day.

### The 2-of-3 multisigs, the signer family and the released-but-not-circulating gap

Koios (every WMTx holder bech32-decoded, 16,039 addresses, read 2026-12-01): unchanged from 2026-11-30 — the two 2-of-3
multisigs hold 104,465,834.47; the signer family (the two + f531d9f1… 31,040,821.57 + dc144da5… 8,525,108.21 + the four
never-spent scripts a765c006… 50,000,000, 1df477ff… 50,000,000, 52540c24… 20,000,000, d4106472… 1,338,689.74) holds
**265,370,453.99**.

Tokenomist (tokenomist.ai/world-mobile-token, read 2026-12-01): released 1,118,000,000 (55.90% of 2B); CoinGecko's
circulating 851,874,782; **released − circulating = 266,125,218. The family = 265,370,453.99: it matches within 754,764
(0.28%).** So the family is the part of the released supply that the circulating in use already leaves out: ALL of it
(the 104.5M included) is off the float — and it must not be subtracted again from CoinGecko's figure (that would take it
off twice). `WM_CHAIN["family_in_circulating"] = False`; if World Mobile's feed shows the family inside its circulating,
flip it to True and the family comes off the float through RULE_IN (`wm_signer_family_tokens`). Attribution stays
INFERRED (no primary source labels the scripts).

### Vesting — the published schedule

Sources: World Mobile's tokenomics (faq.worldmobiletoken.com, "Token metrics and distribution"; the allocation table on
file, `allocation_table`): WM Community Fund 2.0% (40,000,000), 24-month lockup then 48 monthly unlocks = 833,333.33 a
month; WM Operations Fund 18% (6-month lockup, 72 monthly); Advisors 5.9% (12 + 24); Co-founders & Team 19.25%.
Tokenomist (read 2026-12-01, data "version 0, last updated 2026-10-06", "listed by PlumAI — estimated"): next unlock
**2026-12-07, 833,333.33 WMTX to the WM Community Fund** (the page's FAQ text; its schema text names the WM Operations Fund —
a conflict on the page), released 1,118,000,000, scheduled-locked 95,000,000 (4.75%), TBD 39.35% (= Node
Operators/Staking 29% + Partnerships 7.85% + Early Staking 2.5%), "the full unlock schedule extends into 2028". The
per-date schedule is not on the public page (Tokenomist's API/CSV is gated by its terms §7.3 — not used).

Wired (`EVIDENCE_LADDER[("World Mobile", "wm_vesting_release_tokens")]`, PARTIAL): the Community Fund's 833,333.33 on
the 7th of each month over the span that is certain under the published terms for either start anchor on file (TGE
2021-07..08, World Mobile's TGE archive; genesis 2021-12-23, Tokenomist): 2024-01-07..2027-07-07, 0 between. Future days
are not flows until they pass. NOT included: the other ~84–95M scheduled (Operations Fund remainder and any 2028 cliffs) —
dates not public; named on the series. Released tokens go to the WM Community Fund (an issuer wallet): new supply when
released, still off the float until they leave it.

### The free float and new supply (as of 2026-12-01)

| | Tokens |
|---|---|
| Circulating in use (CoinGecko, 2026-11-30) | 851,874,782 |
| − Locked Staking | 43,972,137.79 |
| − Base staking programmes | 70,278,155.34 |
| − Cardano staking | **not read** |
| − held buybacks | 8,976,677.21 |
| − signer family (incl. the 104.5M) | 0 — already outside the circulating in use |
| **Free float** | **n/a** (Cardano staking leg); without that leg the figure would be ≤ 728,647,811.66 — an upper bound, not shown in any cell |

New supply 2026-09-08..11-30 (the readable span; Q0 is 09-02..11-30 / 12-01): (a) staking rewards that are new supply
2,090,068.10; (e) recovery self-mints net 38,877,910.63 + Community Fund vesting 1,666,666.67 (10-07, 11-07; the 09-07
release falls before the Base horizon) = 40,544,577.30. Revenue-funded rewards: 0.

### The BNB buyback funding trace (needs Jake's Etherscan key)

`wm_bnb_usdt_trace.py` (repo root, standalone, read-only): reads ETHERSCAN_API_KEY from `.env`, calls Etherscan v2
(`api.etherscan.io/v2/api`, chainid 56), never prints the key (any URL is cut after `/v2/`), and prints (1) every USDT
transfer INTO 0xDFb7…5BEb (date, from, amount, bscscan tx link), the sum, the purchases out, the balance and the
difference from the implied 13,001.5 USDT; (2) for each funder, its own USDT inflows in the 30 days before its first
funding tx, largest first, with contract/EOA. Run on the laptop:

    python wm_bnb_usdt_trace.py
    python wm_bnb_usdt_trace.py --hops-days 90      # if a funder shows no inflow in 30 days
    python wm_bnb_usdt_trace.py --chain base        # the same for Base (USDC, implied ≈ 13,101.0)

If Etherscan answers that the key's plan does not cover chainid 56, the script says so and stops.

### Commands (Jake's store)

    python -m fetch.wm_chain --history 2026-09-08 --history-eth 2026-09-30   # once: the chain series from the horizons
    python token_metrics.py                                                    # daily: tier wm_chain reads the new days

The daily tier keeps its cursors (buybacks per chain, rewards with the FIFO lots, recovery, burns) in daily-checks.json;
a BNB day the keyless RPC no longer serves is logged NOT READ and skipped (never 0), so BNB buyback days are measured
only when the run reads them within about a day.

### done_check on the WM-only build of the rewritten dump (as-of 2026-12-01)

Built from `fixtures/real_world_mobile.json` alone (the shared-build recipe: fresh store, `TOKEN_METRICS_STORE_VALUES=1`,
no recalculation, `config.pin_frozen_probe()`), then `python done_check.py --reader … --audit … --verbose`. World Mobile
is judged (not parked) and reads **NOT READY, 31 blockers** (29 on the R37 dump):

| Blocker | Why | What clears it |
|---|---|---|
| Rank / archetype key (A2: customer revenue per token emitted) n/a, Protocol revenue, Revenue growth, Revenue ÷ market cap | no customer revenue series — the AirNode payouts are a SUPPLIER payment (Jake), not revenue | World Mobile's revenue figure (the official feed) |
| Free float and everything on it — Net float pressure, Buying pressure on float, Total dilution % of float / tokens a year (Summary + Comparison) | `wm_cardano_staking_tokens` not read: Cardano staking has no chain address | the official feed (Cardano staking total), or a chain route if World Mobile names one |
| Holder value yield, Net holder yield, Payout ratio | `holder_value_revenue_usd` not formed: the buyback is measured per day on Base only (BNB history beyond the keyless horizon), so the buyback $ is not wired into holder value yet; revenue-funded rewards measured 0 | BNB buyback days from the daily run (or Jake's Etherscan trace), then wire `actual_buyback_*` |
| Net supply change, % a year / 90 days | the dump's as-of is 2026-12-01 and CoinGecko's last circulating row is 2026-11-30 — a dump-boundary effect (0.0 on the 11-30 dump); the daily run reads CoinGecko on the day | the next daily run |
| rule-3: Subsidy cover / Leakage (no (b) series), A2 total dilution not formed on its tab, Burned ÷ (emissions + unlocks), CP Unlocks Q0 (no non-circulating wallet set), UNIFORMITY (no staker yield) | the mechanisms' series are not declared for World Mobile | (b): the AirNode supplier payment is fiat, not tokens — a declared n/a for Jake |
| Insider share of stake | no issuer wallet list (the signer family is INFERRED) | World Mobile naming its wallets |
| S13 Fees / Revenue / Holder revenue / Holder share "not yet split" | the S13 split is not built for any project | (all projects) |

What the build now shows for World Mobile (CP Comparability): Dilution (a) 1.07% of circulating a year, (e) 20.68%,
TOTAL DILUTION 21.75% of circulating, 17.52% of market cap; Outflow (a) $219,833 a year, (e) $3,120,968 a year; held
buybacks 8,976,677.21; free float n/a (the Cardano staking leg named). free_float `check_workbook` / `check_nets` /
`check_burns` on the build: 0 / 0 / 0; sanity hits for World Mobile: none.

## R37 (2026-11-30) — the first lane, kept for the record

Everything below was read on 2026-11-30 with the stats API on. Since R37b (above) the API is OFF and none of its
figures is used, except the AirNode payouts (a labelled company-stated manual entry). The chain checks below (a)-(d)
stand as evidence.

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
