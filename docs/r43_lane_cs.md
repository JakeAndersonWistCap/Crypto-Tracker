# R43 lane CS: circulating supply and the three size figures (Jake 2026-12-07, item 1)

Status (2026-12-08): Jake approved the rule in R44. R44 lane CS2 declared the moves, with changes: the six "Discretionary supply ÷ circulating" cells stay on our own view, Aave is switched too, and Aerodrome's issuer spending is dilution. See `docs/r44_lane_cs2.md`.

Status when written (2026-12-07): a prototype in a worktree. Nothing here is approved. No frozen cell move is declared in config.
The proposed declarations are in `docs/r43_lane_cs_moves_proposed.json`. That file is not loaded by anything.

## What Jake asked

- FDV = price × total supply, net of burns. It does not move.
- Market cap = price × the industry circulating figure.
- Free-float market cap = price × free float.
- Circulating is the industry figure. That is the project's own published figure where it matches CoinGecko and CoinMarketCap. Otherwise it is CoinGecko, with CoinMarketCap as the check.
- Our own view goes only into the free float. A staked, locked, treasury, foundation or held-buyback token comes off the float only where it sits inside the industry figure.
- Exceptions are named. Aethir and Hyperliquid keep our figure.

## How it works today (the 2026-11-17 rule)

The rule is `config.CIRCULATING_RULE` and `classify_position()`. A position is out of circulating only when it is unreleased, immovable and idle, all three. Everything else is in. Issuer, foundation, treasury, staked and held-buyback stock is in circulating and off the float. R9.2 applied it with `config.RULE_IN`: the issuer legs that used to be subtracted are counted in, and `rule_in_off_float_tokens` takes them off the float.

The build forms the three figures like this.

- Circulating in use: `circulating_supply_used`, built in `build_workbook._market_cap_views` from `config.circulating_primary_metric()`. Its measuring point is the source `derived:circulating_used[<series>]`.
- Market cap: `market_cap_usd` = price × `circulating_supply_used`, the same function. CoinGecko's own market cap is kept beside it as `market_cap_usd_coingecko`.
- FDV: `fdv_usd` = price × our total supply.
- Free float: `free_float_tokens`, formed only in `free_float.views`: circulating − staked / locked − issuer / treasury − held buybacks.
- CoinGecko's circulating is stored for all 20 as `circulating_supply` (source `coingecko`). Master shows it as "Circulating supply — CoinGecko (cross-check)". Market cap ÷ price gives the same figure.

| Project | Circulating series in use today | What it is |
|---|---|---|
| Aave | circulating_supply_onchain | on-chain: total − burn address; the treasury counted in by the rule |
| Aerodrome | circulating_supply_onchain | the whole supply (R8.1): vote-locked and issuer stock in |
| Aethir | circulating_supply_first_party | Aethir's own page |
| Chainlink | circulating_supply_onchain | total − the 33 non-circulating wallets; the Reserve counted in |
| Ether.fi | circulating_supply_onchain | on-chain set; treasury legs counted in |
| Ethereum | circulating_supply_onchain | the total supply |
| Fluid | circulating_supply_onchain | the whole supply (R9.2) |
| GEODNET | circulating_supply_onchain | total − burned − the two Mining wallets (R22) |
| Hyperliquid | circulating_supply_first_party | tokenDetails net of the declared exclusions |
| Maple | circulating_supply_onchain | the whole supply (R9.2) |
| Morpho | circulating_supply_onchain | total − the modelled relock (110.7M); the DAO and Safes counted in |
| Near | circulating_supply_lockup_rule | NEAR's own lockup method |
| OriginTrail | circulating_supply | CoinGecko |
| Pendle | circulating_supply_onchain | the whole supply (R9.2) |
| Plume | circulating_supply_first_party | Plume's own figure |
| Pyth | circulating_supply_onchain | total − unvested; issuer legs counted in |
| Sky | circulating_supply_onchain | total − the converter's unreleased fee (R9.2) |
| Solana | circulating_supply | CoinGecko |
| Uniswap | circulating_supply_onchain | total − burned; the Timelock and the UF counted in |
| World Mobile | circulating_supply | CoinGecko |

## The rule as built (prototype)

Code: `config.INDUSTRY_CIRCULATING` (end of config.py), `free_float.views`, `build_workbook._market_cap_views`, `build_workbook._circulating_change_views`, `build_workbook.flow_statements`, `credibility.circulating_input`.

1. Seven projects switch circulating to CoinGecko's `circulating_supply`: Aerodrome, Pendle, Uniswap, Morpho, Fluid, Maple and GEODNET. No new reader is used. `ratios_use` becomes `coingecko`. The old series stays as "our own view" (`config.own_view_metric`).
2. FDV does not move. It reads the same `fdv_usd` as before. All 20 FDV cells are unchanged.
3. The free float is built on matching bases. Each component is read on our own view as before. Then the part CoinGecko already leaves out is taken off the components first. That part is our own view − CoinGecko, per day, never below 0. The order is declared per project. So nothing CoinGecko leaves out is subtracted twice. If the gap is larger than all the components, the float is CoinGecko's figure itself. A day without our own view has no float.
4. The supply accounting stays on our own view. The net supply change and the token-flow statement reconcile measured mints, releases and burns. CoinGecko's figure has steps that are not flows: Maple +131.9M on 2026-07-10 and −77.5M on 2026-08-12, Morpho +39.1M on 2026-09-01, Fluid +5.0M on 2026-08-08. On CoinGecko the Uniswap flow residual broke its ±0.5% block and Uniswap went unranked. On our own view nothing changes.
5. Stake ratios stay on one basis. The lock rate and the whole-token yields divide the stake by our own view. Read against CoinGecko's figure, Aerodrome's lock rate doubled to 61% and two uniformity ratios went above 1.
6. Insider share of circulating = the issuer and held-buyback components inside CoinGecko's figure ÷ CoinGecko's figure.
7. The credibility row `in_circ` still checks CoinGecko against our own view, wallet by wallet, as before. No CoinMarketCap series is stored, so CoinMarketCap cannot be the check yet.
8. The change of measuring point is declared as a `series_handover` on `circulating_supply_used` and `market_cap_usd` for the seven. For six of them the whole stored series is restated. GEODNET has a seam on 2026-10-30.

## Exceptions (our figure stands)

| Project | Ours | CoinGecko | Why |
|---|---|---|---|
| Aethir | 25.54bn (own page) | 20.13bn | CoinGecko and CoinMarketCap have sat at 20.13bn since June 2026 while unlocks continued. CoinGecko read 20,128,764,593 on 2026-10-13 and again on 2026-12-07. |
| Hyperliquid | 300.5M (tokenDetails 300.8M) | 237.6M | CoinGecko sat flat at 222M from June to October and reads 238M now. CoinMarketCap reads 251M. |
| GEODNET, to 2026-10-29 only | 835M | 462.4M | CoinGecko held the static 462M (= Blockworks = Kraken; config calls it "frozen since about mid-2025") until 2026-10-29. It read 745.3M from 2026-10-30 and 754.7M from 2026-11-10. |

The GEODNET span is my proposal. Jake did not name it. CoinGecko's daily history comes from a keyless `market_chart` read (market cap ÷ price per day). Without the span, GEODNET's fixture market cap would sit on the stale 460.5M. That gave about 119 GEODNET cell moves (an earlier build of this prototype) and a float equal to circulating. With the span, GEODNET moves no frozen cell, because the dumps stop on 2026-10-13. On Jake's store GEODNET switches to CoinGecko from 2026-10-30.

GEODNET's own 777M is not sourced first-hand. geodnet.com/geod loads its token figures from a Dune-backed worker. docs.geodnet.com/geod-token/tokenomics publishes no circulating figure. Reading GEODNET's own figure would need a new reader, so the prototype uses CoinGecko, as the rule says. Ours counts about 58M more than GEODNET's 777M. Ours is total − burned − the two Mining wallets. It counts the Ecosystem, Team, Investor, Vendor / Marketing and Public-sale wallets of GEODNET's tokenomics page. GEODNET publishes no method, so I cannot split the 58M by wallet.

## The three size figures, all 20, at each dump's as-of

Before = the branch head (a5be221). After = the prototype. FDV does not move, so it has one column. Free-float market cap = price × free float, with price = market cap ÷ circulating.

| Project | As of | Circulating before → after | Free float before → after | FDV | Market cap before → after | Free-float market cap before → after |
|---|---|---|---|---|---|---|
| Aave | 2026-12-02 | 16.0M → 16.0M | n/a → n/a | $1.54bn | $1.54bn → $1.54bn | n/a → n/a |
| Aerodrome | 2026-10-13 | 2.00bn → 1.00bn | 903.0M → 903.0M | $1.80bn | $1.80bn → $900.8M | $813.3M → $813.3M |
| Aethir | 2026-10-13 | 24.05bn → 24.05bn | 22.26bn → 22.26bn | $249.9M | $143.1M → $143.1M | $132.4M → $132.4M |
| Chainlink | 2026-10-13 | 766.9M → 766.9M | 718.1M → 718.1M | $12.92bn | $9.91bn → $9.91bn | $9.28bn → $9.28bn |
| Ether.fi | 2026-10-13 | 962.8M → 962.8M | 686.9M → 686.9M | $687.4M | $662.7M → $662.7M | $472.8M → $472.8M |
| Ethereum | 2026-10-13 | 122.1M → 122.1M | 78.5M → 78.5M | $306.32bn | $306.32bn → $306.32bn | $196.77bn → $196.77bn |
| Fluid | 2026-10-13 | 100.0M → 83.7M | 78.0M → 78.0M | $224.5M | $224.5M → $187.9M | $175.0M → $175.0M |
| GEODNET | 2026-10-13 | 835.0M → 835.0M | 513.4M → 513.4M | $248.0M | $222.6M → $222.6M | $136.9M → $136.9M |
| Hyperliquid | 2026-10-13 | 301.8M → 301.8M | 99.5M → 99.5M | $76.96bn | $24.44bn → $24.44bn | $8.05bn → $8.05bn |
| Maple | 2026-10-13 | 1.27bn → 1.17bn | n/a → n/a | $306.1M | $306.1M → $281.8M | n/a → n/a |
| Morpho | 2026-10-13 | 962.9M → 700.5M | 510.2M → 510.2M | $2.39bn | $2.30bn → $1.67bn | $1.22bn → $1.22bn |
| Near | 2026-10-13 | 1.31bn → 1.31bn | n/a → n/a | $6.62bn | $6.61bn → $6.61bn | n/a → n/a |
| OriginTrail | 2026-12-04 | 447.3M → 447.3M | 351.8M → 351.8M | $108.4M | $96.9M → $96.9M | $76.3M → $76.3M |
| Pendle | 2026-10-13 | 281.5M → 173.8M | 143.1M → 143.1M | $598.3M | $598.3M → $369.4M | $304.1M → $304.1M |
| Plume | 2026-12-07 | 7.03bn → 7.03bn | 6.91bn → 6.91bn | $90.9M | $63.9M → $63.9M | $62.8M → $62.8M |
| Pyth | 2026-12-02 | 7.66bn → 7.66bn | n/a → n/a | $489.5M | $374.9M → $374.9M | n/a → n/a |
| Sky | 2026-10-13 | 23.35bn → 23.35bn | 5.88bn → 5.88bn | $1.78bn | $1.77bn → $1.77bn | $445.5M → $445.5M |
| Solana | 2026-12-03 | 592.9M → 592.9M | n/a → n/a | $43.84bn | $40.70bn → $40.70bn | n/a → n/a |
| Uniswap | 2026-10-13 | 887.1M → 624.9M | 612.4M → 612.4M | $6.73bn | $6.73bn → $4.74bn | $4.65bn → $4.65bn |
| World Mobile | 2026-12-02 | 851.9M → 851.9M | n/a → n/a | $30.7M | $13.1M → $13.1M | n/a → n/a |

What this shows.

- Market cap no longer equals FDV for Aerodrome, Pendle, Uniswap, Fluid and Maple.
- No free float moves at the dumps' as-of. On every switched project CoinGecko leaves out only stock we already take off the float. The float is the same number, now read inside CoinGecko's figure.
- Aave's market cap still equals its FDV. Our figure is the whole 16.0M, CoinGecko's is 15.4M (+3.6%). That is inside 5%, so the rule keeps ours. Jake may want Aave switched too (open question 6).
- n/a floats (Aave, Maple, Near, Pyth, Solana, World Mobile) are n/a before and after. A component is not read on the dump, or the float is blocked. Nothing was filled in.

The dumps stop on 2026-10-13 for 14 of the 20. Aave, Pyth and World Mobile stop on 2026-12-02, Solana on 12-03, OriginTrail on 12-04 and Plume on 12-07. Aerodrome's dump is before the Velodrome merger (2026-10-22), so its 2.00bn and 1.00bn are on the old token.

### The same seven on 2026-12-07 (CoinGecko keyless read, 19:01 UTC)

These numbers are for orientation only. No dump holds 2026-12-07 for these seven. "Ours" is Jake's figure.

| Project | Price | Ours | CoinGecko circulating | Market cap on ours | Market cap on CoinGecko | CoinGecko total |
|---|---|---|---|---|---|---|
| Aerodrome | $0.3165 | 2,164M | 793M | $684.9M | $251.0M | 2,136M |
| Pendle | $0.9441 | 282M | 174M | $265.8M | $164.4M | 282M |
| Uniswap | $3.94 | 885M | 606M | $3,486.9M | $2,387.1M | 885M |
| Morpho | $1.26 | 968M | 707M | $1,219.7M | $892.0M | 1,000M |
| Fluid | $1.052 | 100M | 84M | $105.2M | $88.0M | 100M |
| Maple | $0.06632 | 1,268M | 1,167M | $84.1M | $77.4M | 1,268M |
| GEODNET | $0.1788 | 835M | 754M | $149.3M | $134.9M | 924M |

Aerodrome's float today is 1.03bn, which is above CoinGecko's whole 793M. The prototype fixes this. CoinGecko leaves out the vote-locked stock and the protocol holdings. Our own view − CoinGecko is about 1.37bn. That is more than our off-float stock of about 1.13bn. So nothing is taken off inside CoinGecko's figure, and the float becomes 793M. It is a float equal to circulating. That is correct under the rule only if nothing inside CoinGecko's 793M is staked or issuer-held. On the old token CoinGecko counted non-permanent locks. Whether it still does on the new token is not established (open question 3).

## What each switched project's figure counted extra

| Project | Ours vs CoinGecko / CMC (12-07) | What ours counts that CoinGecko leaves out |
|---|---|---|
| Aerodrome | 2,164M vs 793M / 832M | the whole supply incl. ~1.13bn vote-locked and the protocol holdings |
| Pendle | 282M vs 174M / 174M | vePENDLE (63.2M on 11-17), the Ecosystem Fund 16.1M, the Governance multisig 19.8M, the Team multisig and fee wallet 7.7M |
| Uniswap | 885M vs 606M / 622M | the Timelock 262.2M; from late October also the Uniswap Foundation's 13.3M (on 10-13 CoinGecko still counted the UF) |
| Morpho | 968M vs 707M / 635M | the DAO 0xcBa28b38… 283.7M, the Grants and Rewards Safes, the distributors (TokenOps 707M agrees with CoinGecko) |
| Fluid | 100M vs 84M / 84M | the Treasury DSA 16.3M. The Team multisig and the IGP-137 wallet sit inside CoinGecko's figure, so they stay off the float. |
| Maple | 1,268M vs 1,167M / 1,177M | the DAO multisig 42.3M, the SSF held buybacks 48.6M, syrupDrip 0.2M, 9.5M not named |
| GEODNET | 835M vs 754M / 484M | about 58M more than GEODNET's own 777M; not split by wallet |

## The other 11

All 11 sit within 5% of CoinGecko on their dump's own day. None is beyond 5%. Each comparison is on one day for both figures.

| Project | Dump as of | Ours (in use) | CoinGecko same day | Gap | CoinGecko 2026-12-07 |
|---|---|---|---|---|---|
| Aave | 2026-12-02 | 16.0M | 15.4M | +3.6% | 15.4M |
| Chainlink | 2026-10-13 | 766.9M | 766.8M | +0.0% | 766.8M |
| Ether.fi | 2026-10-13 | 962.8M | 965.4M | −0.3% | 998.5M |
| Ethereum | 2026-10-13 | 122.1M | 122.1M | +0.0% | 122.3M |
| Near | 2026-10-13 | 1.31bn | 1.31bn | −0.2% | 1.31bn |
| OriginTrail | 2026-12-04 | 447.3M | 447.3M | +0.0% | 447.3M |
| Plume | 2026-12-07 | 7.03bn | 7.03bn | +0.0% | 7.03bn |
| Pyth | 2026-12-02 | 7.66bn | 7.87bn | −2.8% | 7.87bn |
| Sky | 2026-10-13 | 23.35bn | 23.43bn | −0.3% | 23.27bn |
| Solana | 2026-12-03 | 592.9M | 592.9M | +0.0% | 593.8M |
| World Mobile | 2026-12-02 | 851.9M | 851.9M | +0.0% | 851.9M |

One watch item. Ether.fi's CoinGecko figure now reads 998.5M, the whole supply. Ours was 962.8M on 10-13. If ours is still about 963M, the gap is −3.6%. That is inside 5%, but it should be checked on Jake's store.

## Dilution: releases that now cross into circulating

Dilution counts the falls of the issuer stocks. It did that before and it still does. Only the denominators change. I checked Uniswap's (d) in tokens: 2.286% × 887.1M = 20.28M a year before, and 3.245% × 624.9M = 20.28M after. Each release is counted once, on the day it leaves the issuer wallet.

| Project | Release that now crosses into circulating | Leg | Counted once? |
|---|---|---|---|
| Uniswap | the growth budget: 5M a quarter, Timelock → UNIVesting → Labs' recipient | (d) `growth_budget_release_tokens` | Yes. It is counted at the Timelock's fall. CoinGecko also leaves out Labs' recipient (PR1B.4), so CoinGecko sees the tokens later, when Labs moves them on. Dilution does not count them again. |
| Uniswap | merkle-distributor claims | (e) `unlock_release_vesting_tokens` | Yes. The wallet sets are disjoint (OUTFLOW_LEG_CHECKS, P3-2a). |
| Pendle | the four issuer wallets' falls | (e) `unlock_release_tokens` | Yes. The known overlap with gauge emissions on days the Governance multisig funds the gauge is still pending, as before. |
| Morpho | the DAO and Safes' falls, and the relock schedule | (e) | Yes |
| Fluid | the Treasury DSA's falls | (e) | Yes. The Team multisig and IGP-137 falls stay inside circulating, so they are float moves, still (e). |
| Maple | the DAO multisig's releases | (e) | Yes. A mint to the DAO multisig no longer enters circulating when minted. It enters when released, in (e). The mint is in no dilution leg, so there is no double count. |
| GEODNET | the treasury and non-circulating wallets | (e) | Yes, as before |
| Aerodrome | the issuer wallets' spending (the fall of `aero_issuer_held_tokens`) | none | No. R9.3 declared Aerodrome's unlock leg a zero because the docs publish no vesting schedule. Under the new rule this spending crosses into circulating. Counting it needs a decision (open question 4). |

## Frozen cells that move (2026-10-13 dumps, mostly)

225 cells move on 5 projects. The other 15 move nothing. GEODNET moves nothing because of the stale span. Without the span it would move 119 cells.

| Project | Cells that move |
|---|---|
| Aerodrome | 50 |
| Fluid | 19 |
| Maple | 36 |
| Morpho | 24 |
| Pendle | 39 |
| Uniswap | 57 |
| The other 14 | 0 |
| **All 20** | **225** |

The kinds of move are these.

- Circulating and market cap: the new figures.
- Every "÷ circulating" and "÷ market cap" ratio rises by ours ÷ CoinGecko. Holder value yield, dilution % of market cap, revenue ÷ market cap, burn and retirement rates and turnover are examples. Aerodrome's holder value yield goes from 10.1% to 20.8%, and Uniswap's from 2.55% to 3.84%.
- Free float ÷ circulating rises. Uniswap goes from 0.69 to 0.98.
- The float components now read the part inside CoinGecko's figure. Aerodrome's staked inside goes from 613.8M to 0. Uniswap's issuer inside goes from 274.7M to 12.5M.
- Insider share of circulating falls. Uniswap goes from 31.0% to 2.0%. Maple's becomes n/a because its held-buyback component is not read on the dump.
- Trend texts move on the quarters built on the new figure.
- Net supply change, the token-flow statement, lock rates, whole-token yields, ranks and confidence do not move.

The full list is the appendix below. The same list, ready to declare, is `docs/r43_lane_cs_moves_proposed.json`.

## Checks run

- `python project_freeze.py --compare all` on the prototype: 225 undeclared moves on the 5 projects above. That is expected, because none is declared. The head was 0.
- `python measuring_guard.py --compare tests/fixtures/guard_baseline.json`: 0 violations. The baseline was not rewritten.
- `tests/test_a1_break_check.py` and `tests/test_adapters.py`: 665 pass and 12 fail. All 12 assert the old policy, for example `ratios_use == "onchain"`, the chosen series being `circulating_supply_onchain`, or `_circ`'s formula naming the on-chain set. They pass on the head. If Jake approves, they get rewritten to the new rule. They are not changed here. The 12 are:
  - test_headline_diff_runs_on_a_store_circulating
  - test_headline_diff_runs_on_a_store_circulating_policy
  - test_geodnet_supply_denominators_net_out_the_burn_coingecko_does_not
  - test_onchain_circulating_excludes_only_documented_sourced_addresses_and_reviews_a_gap
  - test_free_float_subtracts_locked_tokens_already_out_of_circulating_only_once
  - test_market_cap_is_price_times_the_circulating_the_ratios_use
  - test_circulating_decisions_are_applied_consistently_and_coingecko_free_float_is_compared_as_such
  - test_free_float_never_subtracts_the_lock_twice_from_coingeckos_free_float_basis
  - test_circulating_policy_project_figure_first_with_the_onchain_set_as_cross_check
  - test_geod_residual_counts_the_solana_side_once
  - test_probes16_records_and_probes
  - test_signoff_round_rows_cite_their_evidence
- The frozen-cell gate tests fail on the 225 undeclared moves, as expected.
- I did not finish the other targeted files: test_final_round, test_fix_round_3, test_pr1_uniswap, test_r17_round, test_r20_float, test_r21b_morpho, test_r22_morpho, test_r5_pendle, test_r6_sky, test_review_ef6dc86, test_round_g18, test_round_p2d and test_round_p4_q5. One combined run hit the 30-minute limit at 39%. It had 6 failures by then. That run was mostly test_adapters, but I did not match the 6 to names. These files need a full run before merging.

## Open questions for Jake

1. Approve the rule as built, the 225 moves and the `series_handover` declarations.
2. GEODNET: accept the named stale span to 2026-10-29, with our figure before it and CoinGecko's from 2026-10-30? Or use CoinGecko throughout (119 more moves, with market cap on the stale 460.5M)? GEODNET's own 777M needs a first-hand reader that does not exist.
3. Aerodrome's float on the new token. CoinGecko now leaves out more than our off-float stock. So the float becomes CoinGecko's figure, with nothing inside it taken off. Does CoinGecko still count any veAERO / sAERO or protocol stock inside its 793M? If so, that stock should come off the float, and we need wallet evidence.
4. Aerodrome dilution. Should the issuer wallets' spending now count as new supply in dilution? R9.3 says no, because there is no vesting schedule. Jake's new rule says a release that crosses into circulating counts.
5. Supply accounting basis. The prototype keeps the net supply change and the token-flow statement on our own view. CoinGecko's re-basings are not flows. Is that right, or should these read CoinGecko's change?
6. Aave's market cap still equals its FDV. Ours is the whole 16.0M and CoinGecko's is 15.4M, inside 5%. Switch Aave too?
7. CoinMarketCap is named as the check, but no CMC series is stored. The `in_circ` credibility row still checks CoinGecko against our own view. Add a CMC reader later?
8. "Discretionary supply ÷ circulating" now divides an issuer stock that sits mostly outside CoinGecko's figure. Uniswap goes from 0.30 to 0.42. Keep it on the industry figure, or move it to our own view like the lock rate?
9. A free-float market cap cell exists only on A2's reader tab. Add it to Master and Summary beside market cap and FDV? That would be new cells on frozen projects.

## Appendix: every cell that moves (key, from, to)


### Aerodrome (50 cells)

| Cell | From | To |
|---|---|---|
| audit › A3 Revenue Buyback › Actual buyback as % of supply (annualised) — RETIRED (burned + held) only | 0.003435424 | 0.00686140748 |
| audit › A3 Revenue Buyback › CIRCULATING RETIREMENT RATE (tokens) = RETIRED buyback tokens (burned + held, annualised) ÷ circulating — primary | 0.003435424 | 0.00686140748 |
| audit › A3 Revenue Buyback › Circulating retirement rate ($) = RETIRED buyback $ (burned + held, annualised) ÷ market cap — alongside | 0.0016197884 | 0.00323512563 |
| audit › A3 Revenue Buyback › Circulating supply | 1.99764562e+09 | 1.00019708e+09 |
| audit › A3 Revenue Buyback › Market cap ($) | 1.79915177e+09 | 900813601 |
| audit › A4 Permanent Burn › Circulating supply (used, tokens) | 1.99764562e+09 | 1.00019708e+09 |
| audit › A4 Permanent Burn › ISSUANCE − BURN, annualised % of circulating (signed; + is net inflation; the cell says 'burn only' where nothing is minted) | 0.108863122 | 0.217427089 |
| audit › A4 Permanent Burn › Market cap ($) | 1.79915177e+09 | 900813601 |
| audit › A4 Permanent Burn › Trend — a4_net_change_pct (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▲ · -4%/yr (4Q) · 3/4 improved · QoQ +0.8 pp | ▲ · -4%/yr (4Q) · 2/4 improved · QoQ +1.6 pp |
| audit › CP Comparability › Circulating supply (tokens) — our convention, the figure in use | 1.99764562e+09 | 1.00019708e+09 |
| audit › CP Comparability › DILUTION, % OF MARKET CAP = outflows a+b+c+d+e+f at each day's price (annualised) ÷ average market cap over the window — what net holder yield subtracts (R20) | 0.118332287 | 0.244942705 |
| audit › CP Comparability › Dilution (b) supply-side incentives (annualised) ÷ circulating | 0.109127038 | 0.217954195 |
| audit › CP Comparability › Dilution (c) demand-side incentives (annualised) ÷ circulating | 0.0124998634 | 0.0249653773 |
| audit › CP Comparability › Discretionary supply ÷ circulating | 0.0183014719 | 0.0365526514 |
| audit › CP Comparability › Flow demand — buyback $ (every funding source, annualised) ÷ market cap | 0.0016197884 | 0.00323512563 |
| audit › CP Comparability › Free float ÷ circulating | 0.452053698 | 0.902865155 |
| audit › CP Comparability › HOLDER VALUE YIELD = revenue-funded $ retired + $ distributed + liquid bribes to voters (annualised) ÷ average market cap over the window — treasury- or emissions-funded buybacks are NOT credited (LITMUS A); fee-market burns are on A1 net issuance | 0.100678985 | 0.208401134 |
| audit › CP Comparability › Holder value RECORDED, NOT CREDITED (treasury / emissions-funded) ÷ average market cap over the window | 0.00263357195 | 0.00545137976 |
| audit › CP Comparability › Holder value yield — fees only (where liquid bribes are credited: Aerodrome, decision 4) | 0.0917663631 | 0.189952393 |
| audit › CP Comparability › Insider share of circulating = insider-held tokens counted inside circulating ÷ circulating | 0.240701777 | 0.0971348448 |
| audit › CP Comparability › Issuer, foundation and treasury holdings inside circulating (tokens) — off the free float (R20) | 480836850 | 97153988.1 |
| audit › CP Comparability › Market cap ($) | 1.79915177e+09 | 900813601 |
| audit › CP Comparability › NET HOLDER YIELD = holder value yield − dilution (outflows a+b+c+d+e+f at each day's price, annualised) ÷ average market cap over the window | -0.0176533027 | -0.0365415714 |
| audit › CP Comparability › Retirement rate (RETIRED buyback tokens, burned + held, annualised) ÷ circulating | 0.003435424 | 0.00686140748 |
| audit › CP Comparability › Staked / locked inside circulating (tokens) | 613765681 | 0 |
| audit › CP Comparability › TOTAL DILUTION = outflows a+b+c+d+e+f (annualised) ÷ circulating | 0.121626901 | 0.242919572 |
| audit › Master › Circulating supply (used) | 1.99764562e+09 | 1.00019708e+09 |
| audit › Master › Issuance − burn, annualised % of circulating — a component, NOT the net supply change | 0.108863122 | 0.217427089 |
| audit › Master › Market cap ($) | 1.79915177e+09 | 900813601 |
| audit › Master › Trend — master_circulating_supply_used (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ↑ · +13%/yr (4Q) · QoQ +3.2% | ↑ · +13%/yr (4Q) · QoQ +3.7% |
| audit › Master › Trend — master_market_cap (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▲ · +113%/yr (4Q) · 2/4 improved · QoQ +83.6% | ▲ · +114%/yr (4Q) · 2/4 improved · QoQ +84.5% |
| audit › Master › Turnover = 30d volume ÷ market cap (x) | 1.03457545 | 2.0663079 |
| reader › A3 Revenue Buyback › Circulating supply | 1.99764562e+09 | 1.00019708e+09 |
| reader › A3 Revenue Buyback › Holder value yield | 0.100678985 | 0.208401134 |
| reader › A3 Revenue Buyback › Market cap | 1.79915177e+09 | 900813601 |
| reader › A3 Revenue Buyback › Retired, % of supply a year | 0.003435424 | 0.00686140748 |
| reader › A3 Revenue Buyback › Retirement rate ($), % of mkt cap | 0.0016197884 | 0.00323512563 |
| reader › A3 Revenue Buyback › Retirement rate, % of circulating | 0.003435424 | 0.00686140748 |
| reader › A4 Permanent Burn › Circulating supply | 1.99764562e+09 | 1.00019708e+09 |
| reader › A4 Permanent Burn › Issuance − burn, % a year | 0.108863122 | 0.217427089 |
| reader › A4 Permanent Burn › Market cap | 1.79915177e+09 | 900813601 |
| reader › A4 Permanent Burn › Quarter change [43] | 0.825627263 | 1.55452874 |
| reader › Comparison › Dilution, % of market cap | 0.118332287 | 0.244942705 |
| reader › Comparison › Holder value yield | 0.100678985 | 0.208401134 |
| reader › Comparison › Net holder yield | -0.0176533027 | -0.0365415714 |
| reader › Comparison › Revenue ÷ market cap, a year | 0.056444144 | 0.11273318 |
| reader › Summary › Dilution, % of market cap | 0.118332287 | 0.244942705 |
| reader › Summary › Holder value yield | 0.100678985 | 0.208401134 |
| reader › Summary › Market cap | 1.79915177e+09 | 900813601 |
| reader › Summary › Net holder yield | -0.0176533027 | -0.0365415714 |

### Fluid (19 cells)

| Cell | From | To |
|---|---|---|
| audit › A3 Revenue Buyback › Circulating supply | 100000000 | 83696996.8 |
| audit › A3 Revenue Buyback › Market cap ($) | 224463249 | 187868998 |
| audit › CP Comparability › Circulating supply (tokens) — our convention, the figure in use | 100000000 | 83696996.8 |
| audit › CP Comparability › Dilution (e) unlocks (annualised) ÷ circulating | 0.00571177286 | 0.00682434624 |
| audit › CP Comparability › Discretionary supply ÷ circulating | 0.163030032 | 0.194785999 |
| audit › CP Comparability › Free float ÷ circulating | 0.779711949 | 0.931588921 |
| audit › CP Comparability › Insider share of circulating = insider-held tokens counted inside circulating ÷ circulating | 0.220288051 | 0.0684110795 |
| audit › CP Comparability › Issuer, foundation and treasury holdings inside circulating (tokens) — off the free float (R20) | 22028805.1 | 5725801.9 |
| audit › CP Comparability › Market cap ($) | 224463249 | 187868998 |
| audit › Master › Circulating supply (used) | 100000000 | 83696996.8 |
| audit › Master › Market cap ($) | 224463249 | 187868998 |
| audit › Master › Trend — master_circulating_supply_used (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | → · +0%/yr (4Q) · QoQ +0.0% | ↑ · +11%/yr (4Q) · QoQ +6.4% |
| audit › Master › Trend — master_market_cap (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▼ · -48%/yr (4Q) · 1/4 improved · QoQ +117.6% | ▼ · -42%/yr (4Q) · 1/4 improved · QoQ +131.4% |
| audit › Master › Turnover = 30d volume ÷ market cap (x) | 0.467082803 | 0.558063994 |
| reader › A3 Revenue Buyback › Circulating supply | 100000000 | 83696996.8 |
| reader › A3 Revenue Buyback › Market cap | 224463249 | 187868998 |
| reader › Comparison › Revenue ÷ market cap, a year | 0.0288184024 | 0.0344318237 |
| reader › Summary › Market cap | 224463249 | 187868998 |
| reader › Summary › What changed | over 90D: Price +118% · Market cap +118% · TVL +20% ·  | over 90D: Price +118% · Market cap +131% · TVL +20% ·  |

### Maple (36 cells)

| Cell | From | To |
|---|---|---|
| audit › A3 Revenue Buyback › Actual buyback as % of supply (annualised) — RETIRED (burned + held) only | 0.0127114564 | 0.0138070118 |
| audit › A3 Revenue Buyback › Buyback % supply at Q1 (−3m window, split as at Q1) | 0.0187248229 | 0.0203386491 |
| audit › A3 Revenue Buyback › Buyback % supply at Q2 (−6m, split as at Q2) | 0.0199762248 | 0.0216979049 |
| audit › A3 Revenue Buyback › Buyback % supply at Q3 (−9m, split as at Q3) | 0.0157798803 | 0.0171398924 |
| audit › A3 Revenue Buyback › CIRCULATING RETIREMENT RATE (tokens) = RETIRED buyback tokens (burned + held, annualised) ÷ circulating — primary | 0.0127114564 | 0.0138070118 |
| audit › A3 Revenue Buyback › Circulating retirement rate ($) = RETIRED buyback $ (burned + held, annualised) ÷ market cap — alongside | 0.00861120682 | 0.00935337628 |
| audit › A3 Revenue Buyback › Circulating supply | 1.267875e+09 | 1.16727196e+09 |
| audit › A3 Revenue Buyback › Market cap ($) | 306050482 | 281766062 |
| audit › CP Comparability › Circulating supply (tokens) — our convention, the figure in use | 1.267875e+09 | 1.16727196e+09 |
| audit › CP Comparability › Dilution (e) unlocks (annualised) ÷ circulating | 0.0383844359 | 0.0416926546 |
| audit › CP Comparability › Discretionary supply ÷ circulating | 0.0718380829 | 0.0780295531 |
| audit › CP Comparability › ETF / ETP holdings ÷ circulating | 0.00370897493 | 0.00402863836 |
| audit › CP Comparability › Flow demand — buyback $ (every funding source, annualised) ÷ market cap | 0.00861120682 | 0.00935337628 |
| audit › CP Comparability › HOLDER VALUE YIELD = revenue-funded $ retired + $ distributed + liquid bribes to voters (annualised) ÷ average market cap over the window — treasury- or emissions-funded buybacks are NOT credited (LITMUS A); fee-market burns are on A1 net issuance | 0.0107205979 | 0.0114292285 |
| audit › CP Comparability › Insider share of circulating = insider-held tokens counted inside circulating ÷ circulating | 0.0718380829 | n/a — free_float_held_buybacks_tokens (now): no rows stored |
| audit › CP Comparability › Market cap ($) | 306050482 | 281766062 |
| audit › CP Comparability › Retirement rate (RETIRED buyback tokens, burned + held, annualised) ÷ circulating | 0.0126078303 | 0.0136944546 |
| audit › Master › Circulating supply (used) | 1.267875e+09 | 1.16727196e+09 |
| audit › Master › Market cap ($) | 306050482 | 281766062 |
| audit › Master › Trend — master_circulating_supply_used (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ↑ · +6%/yr (4Q) · QoQ +1.9% | ↑ · +17%/yr (4Q) · QoQ -6.2% |
| audit › Master › Trend — master_market_cap (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▼ · -42%/yr (4Q) · 2/4 improved · QoQ +28.5% | ▼ · -37%/yr (4Q) · 1/4 improved · QoQ +18.3% |
| audit › Master › Turnover = 30d volume ÷ market cap (x) | 0.966967016 | 1.05030648 |
| reader › A3 Revenue Buyback › Circulating supply | 1.267875e+09 | 1.16727196e+09 |
| reader › A3 Revenue Buyback › Holder value yield | 0.0107205979 | 0.0114292285 |
| reader › A3 Revenue Buyback › Implied buyback %, 3 months ago | 0.0187248229 | 0.0203386491 |
| reader › A3 Revenue Buyback › Implied buyback %, 6 months ago | 0.0199762248 | 0.0216979049 |
| reader › A3 Revenue Buyback › Implied buyback %, 9 months ago | 0.0157798803 | 0.0171398924 |
| reader › A3 Revenue Buyback › Market cap | 306050482 | 281766062 |
| reader › A3 Revenue Buyback › Retired, % of supply a year | 0.0127114564 | 0.0138070118 |
| reader › A3 Revenue Buyback › Retirement rate ($), % of mkt cap | 0.00861120682 | 0.00935337628 |
| reader › A3 Revenue Buyback › Retirement rate, % of circulating | 0.0127114564 | 0.0138070118 |
| reader › Comparison › Holder value yield | 0.0107205979 | 0.0114292285 |
| reader › Comparison › Revenue ÷ market cap, a year | 0.0571578728 | 0.0620841076 |
| reader › Summary › Holder value yield | 0.0107205979 | 0.0114292285 |
| reader › Summary › Market cap | 306050482 | 281766062 |
| reader › Summary › What changed | over 90D: Price +26% · Market cap +29% · Fees +11% · TVL +27% ·  | over 90D: Price +26% · Market cap +18% · Fees +11% · TVL +27% ·  |

### Morpho (24 cells)

| Cell | From | To |
|---|---|---|
| audit › A3 Revenue Buyback › Circulating supply | 962920548 | 700529195 |
| audit › A3 Revenue Buyback › Market cap ($) | 2.29919231e+09 | 1.67267314e+09 |
| audit › A3 Revenue Buyback › Trend — a3_actual_buyback_pct (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | MODELLED Q0, Q-1, Q-2, Q-3, Q-4 · – · 4Q n/a · QoQ n/a | – · 4Q n/a · QoQ n/a |
| audit › A3 Revenue Buyback › Trend — a3_circ_retirement (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | MODELLED Q0, Q-1, Q-2, Q-3, Q-4 · – · 4Q n/a · QoQ n/a | – · 4Q n/a · QoQ n/a |
| audit › A3 Revenue Buyback › Trend — a3_implied_buyback_pct (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | MODELLED Q0, Q-1, Q-2, Q-3, Q-4 · – · 4Q n/a · 0/3 improved · QoQ n/a | – · 4Q n/a · 0/3 improved · QoQ n/a |
| audit › CP Comparability › Circulating supply (tokens) — our convention, the figure in use | 962920548 | 700529195 |
| audit › CP Comparability › Dilution (e) unlocks (annualised) ÷ circulating | 0.0373883241 | 0.0513925555 |
| audit › CP Comparability › Discretionary supply ÷ circulating | 0.470181703 | 0.646293724 |
| audit › CP Comparability › ETF / ETP holdings ÷ circulating | 0.000555756862 | 0.000763922054 |
| audit › CP Comparability › Free float ÷ circulating | 0.529818297 | 0.728267898 |
| audit › CP Comparability › Insider share of circulating = insider-held tokens counted inside circulating ÷ circulating | 0.470181703 | 0.271732102 |
| audit › CP Comparability › Issuer, foundation and treasury holdings inside circulating (tokens) — off the free float (R20) | 452747623 | 190356271 |
| audit › CP Comparability › Market cap ($) | 2.29919231e+09 | 1.67267314e+09 |
| audit › CP Comparability › Trend — cp_float (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | MODELLED Q0, Q-1, Q-2, Q-3, Q-4 · ↑ · +82%/yr (4Q) · QoQ +5.6% | ↑ · +82%/yr (4Q) · QoQ +5.6% |
| audit › Master › Circulating supply (used) | 962920548 | 700529195 |
| audit › Master › Market cap ($) | 2.29919231e+09 | 1.67267314e+09 |
| audit › Master › Trend — master_buyback_of_supply_annualised_implied_split_as_at_this_window (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | MODELLED Q0, Q-1, Q-2, Q-3, Q-4 · – · 4Q n/a · 0/3 improved · QoQ n/a | – · 4Q n/a · 0/3 improved · QoQ n/a |
| audit › Master › Trend — master_circulating_supply_used (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | MODELLED Q0, Q-1, Q-2, Q-3, Q-4 · ↑ · +4%/yr (4Q) · QoQ +0.9% | ↑ · +46%/yr (4Q) · QoQ +7.0% |
| audit › Master › Trend — master_market_cap (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▲ · +96%/yr (4Q) · 3/4 improved · QoQ +16.8% | ▲ · +175%/yr (4Q) · 3/4 improved · QoQ +24.0% |
| audit › Master › Turnover = 30d volume ÷ market cap (x) | 0.391422526 | 0.538034383 |
| reader › A3 Revenue Buyback › Circulating supply | 962920548 | 700529195 |
| reader › A3 Revenue Buyback › Market cap | 2.29919231e+09 | 1.67267314e+09 |
| reader › Summary › Market cap | 2.29919231e+09 | 1.67267314e+09 |
| reader › Summary › What changed | over 90D: Price +16% · Market cap +17% · Fees +14% · TVL +55% ·  | over 90D: Price +16% · Market cap +24% · Fees +14% · TVL +55% ·  |

### Pendle (39 cells)

| Cell | From | To |
|---|---|---|
| audit › A3 Revenue Buyback › BUYBACK AS % OF SUPPLY (annualised, implied) | 0.0108716334 | 0.0176068616 |
| audit › A3 Revenue Buyback › Buyback % supply at Q1 (−3m window, split as at Q1) | 0.0288136627 | 0.0466643928 |
| audit › A3 Revenue Buyback › Buyback % supply at Q2 (−6m, split as at Q2) | 0.0227142211 | 0.0367862061 |
| audit › A3 Revenue Buyback › Buyback % supply at Q3 (−9m, split as at Q3) | 0.0291695846 | 0.0472408166 |
| audit › A3 Revenue Buyback › Circulating supply | 281527448 | 173833547 |
| audit › A3 Revenue Buyback › Market cap ($) | 598324108 | 369444624 |
| audit › A3 Revenue Buyback › Trend — a3_implied_buyback_pct (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▼ · -66%/yr (4Q) · 1/3 improved · QoQ -62.3% | ▼ · -68%/yr (4Q) · 1/3 improved · QoQ -62.9% |
| audit › CP Comparability › Circulating supply (tokens) — our convention, the figure in use | 281527448 | 173833547 |
| audit › CP Comparability › Dilution (e) unlocks (annualised) ÷ circulating | 0.0241336096 | 0.0390849387 |
| audit › CP Comparability › Discretionary supply ÷ circulating | 1.15997099e-06 | 1.87859983e-06 |
| audit › CP Comparability › ETF / ETP holdings ÷ circulating | 0.00122321219 | 0.00198102042 |
| audit › CP Comparability › Flow demand — buyback $ (every funding source, annualised) ÷ market cap | 0.00711781743 | 0.0115274699 |
| audit › CP Comparability › Free float ÷ circulating | 0.508329854 | 0.82325195 |
| audit › CP Comparability › HOLDER VALUE YIELD = revenue-funded $ retired + $ distributed + liquid bribes to voters (annualised) ÷ average market cap over the window — treasury- or emissions-funded buybacks are NOT credited (LITMUS A); fee-market burns are on A1 net issuance | 0.0107164739 | 0.0180284044 |
| audit › CP Comparability › Insider share of circulating = insider-held tokens counted inside circulating ÷ circulating | 0.155013584 | 0 |
| audit › CP Comparability › Issuer, foundation and treasury holdings inside circulating (tokens) — off the free float (R20) | 43640578.6 | 0 |
| audit › CP Comparability › Market cap ($) | 598324108 | 369444624 |
| audit › CP Comparability › Staked / locked inside circulating (tokens) | 94778063 | 30724740.6 |
| audit › CP Comparability › Trend — cp_hvy (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · NEW since Q-2 · 0/1 improved · QoQ -31.8% | – · NEW since Q-2 · 0/1 improved · QoQ -30.7% |
| audit › Master › Buyback % of supply (annualised, implied, split as at this window) | 0.0108716334 | 0.0176068616 |
| audit › Master › Circulating supply (used) | 281527448 | 173833547 |
| audit › Master › Market cap ($) | 598324108 | 369444624 |
| audit › Master › Trend — master_buyback_of_supply_annualised_implied_split_as_at_this_window (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▼ · -66%/yr (4Q) · 1/3 improved · QoQ -62.3% | ▼ · -68%/yr (4Q) · 1/3 improved · QoQ -62.9% |
| audit › Master › Trend — master_circulating_supply_used (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | → · +0%/yr (4Q) · QoQ +0.0% | ↑ · +4%/yr (4Q) · QoQ +1.6% |
| audit › Master › Trend — master_market_cap (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▼ · -11%/yr (4Q) · 2/4 improved · QoQ +34.9% | ▼ · -7%/yr (4Q) · 2/4 improved · QoQ +37.0% |
| audit › Master › Turnover = 30d volume ÷ market cap (x) | 3.29923403 | 5.34318579 |
| reader › A3 Revenue Buyback › Circulating supply | 281527448 | 173833547 |
| reader › A3 Revenue Buyback › Holder value yield | 0.0107164739 | 0.0180284044 |
| reader › A3 Revenue Buyback › Implied buyback %, 3 months ago | 0.0288136627 | 0.0466643928 |
| reader › A3 Revenue Buyback › Implied buyback %, 6 months ago | 0.0227142211 | 0.0367862061 |
| reader › A3 Revenue Buyback › Implied buyback %, 9 months ago | 0.0291695846 | 0.0472408166 |
| reader › A3 Revenue Buyback › Implied buyback, % of supply a year | 0.0108716334 | 0.0176068616 |
| reader › A3 Revenue Buyback › Market cap | 598324108 | 369444624 |
| reader › A3 Revenue Buyback › Quarter change: implied buyback | -0.622691724 | -0.628526486 |
| reader › Comparison › Holder value yield | 0.0107164739 | 0.0180284044 |
| reader › Comparison › Revenue ÷ market cap, a year | 0.011946298 | 0.0193473057 |
| reader › Summary › Holder value yield | 0.0107164739 | 0.0180284044 |
| reader › Summary › Market cap | 598324108 | 369444624 |
| reader › Summary › What changed | over 90D: Price +35% · Market cap +35% · Revenue -54% · Fees -54% · TVL +15% ·  | over 90D: Price +35% · Market cap +37% · Revenue -54% · Fees -54% · TVL +15% ·  |

### Uniswap (57 cells)

| Cell | From | To |
|---|---|---|
| audit › A3 Revenue Buyback › Actual buyback as % of supply (annualised) — RETIRED (burned + held) only | 0.0255728757 | 0.0363047529 |
| audit › A3 Revenue Buyback › CIRCULATING RETIREMENT RATE (tokens) = RETIRED buyback tokens (burned + held, annualised) ÷ circulating — primary | 0.0255728757 | 0.0363047529 |
| audit › A3 Revenue Buyback › Circulating retirement rate ($) = RETIRED buyback $ (burned + held, annualised) ÷ market cap — alongside | 0.0193992602 | 0.0275403265 |
| audit › A3 Revenue Buyback › Circulating supply | 887142419 | 624898422 |
| audit › A3 Revenue Buyback › Market cap ($) | 6.73449571e+09 | 4.74374312e+09 |
| audit › A3 Revenue Buyback › Trend — a3_actual_buyback_pct (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · NEW since Q-3 (fee switch executed 2025-12-27) · 2/2 improved · QoQ +35.6% | – · NEW since Q-3 (fee switch executed 2025-12-27) · 2/2 improved · QoQ +34.9% |
| audit › A3 Revenue Buyback › Trend — a3_circ_retirement (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · NEW since Q-3 (fee switch executed 2025-12-27) · 2/2 improved · QoQ +35.6% | – · NEW since Q-3 (fee switch executed 2025-12-27) · 2/2 improved · QoQ +34.9% |
| audit › A4 Permanent Burn › Circulating supply (used, tokens) | 887142419 | 624898422 |
| audit › A4 Permanent Burn › ISSUANCE − BURN, annualised % of circulating (signed; + is net inflation; the cell says 'burn only' where nothing is minted) | -0.0255728757 | -0.0363047529 |
| audit › A4 Permanent Burn › Market cap ($) | 6.73449571e+09 | 4.74374312e+09 |
| audit › A4 Permanent Burn › PERMANENT BURN YIELD = burn as % of supply (annualised, tokens) | 0.0255728757 | 0.0363047529 |
| audit › A4 Permanent Burn › Trend — a4_burn_yield (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · NEW since Q-3 (fee switch executed 2025-12-27) · 2/2 improved · QoQ +35.6% | – · NEW since Q-3 (fee switch executed 2025-12-27) · 2/2 improved · QoQ +34.9% |
| audit › A4 Permanent Burn › Trend — a4_net_change_pct (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · 2/2 improved · QoQ -0.7 pp | – · 4Q n/a · 2/2 improved · QoQ -0.9 pp |
| audit › CP Comparability › Burn rate (every burn, fee-market included — A1's basis, annualised) ÷ circulating | 0.0255728757 | 0.0363047529 |
| audit › CP Comparability › Circulating supply (tokens) — our convention, the figure in use | 887142419 | 624898422 |
| audit › CP Comparability › DILUTION, % OF MARKET CAP = outflows a+b+c+d+e+f at each day's price (annualised) ÷ average market cap over the window — what net holder yield subtracts (R20) | 0.0358705258 | 0.0539412914 |
| audit › CP Comparability › Dilution (d) ecosystem / grant spend (annualised) ÷ circulating | 0.0228574098 | 0.0324497183 |
| audit › CP Comparability › Dilution (e) unlocks (annualised) ÷ circulating | 0.000262883331 | 0.000373204581 |
| audit › CP Comparability › Discretionary supply ÷ circulating | 0.295609804 | 0.419665 |
| audit › CP Comparability › ETF / ETP holdings ÷ circulating | 0.00222847218 | 0.00316366969 |
| audit › CP Comparability › Free float ÷ circulating | 0.690317301 | 0.980014892 |
| audit › CP Comparability › HOLDER VALUE YIELD = revenue-funded $ retired + $ distributed + liquid bribes to voters (annualised) ÷ average market cap over the window — treasury- or emissions-funded buybacks are NOT credited (LITMUS A); fee-market burns are on A1 net issuance | 0.0255455856 | 0.0384148781 |
| audit › CP Comparability › Insider share of circulating = insider-held tokens counted inside circulating ÷ circulating | 0.309682699 | 0.0199851082 |
| audit › CP Comparability › Issuer, foundation and treasury holdings inside circulating (tokens) — off the free float (R20) | 274732659 | 12488662.6 |
| audit › CP Comparability › Market cap ($) | 6.73449571e+09 | 4.74374312e+09 |
| audit › CP Comparability › NET HOLDER YIELD = holder value yield − dilution (outflows a+b+c+d+e+f at each day's price, annualised) ÷ average market cap over the window | -0.0103249402 | -0.0155264133 |
| audit › CP Comparability › TOTAL DILUTION = outflows a+b+c+d+e+f (annualised) ÷ circulating | 0.0231202931 | 0.0328229229 |
| audit › CP Comparability › Trend — cp_float (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ↓ · -3%/yr (4Q) · QoQ -0.1% | ↓ · -2%/yr (4Q) · QoQ -0.1% |
| audit › CP Comparability › Trend — cp_hvy (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · NEW since Q-3 (fee switch executed 2025-12-27) · 2/2 improved · QoQ +37.9% | – · NEW since Q-3 (fee switch executed 2025-12-27) · 2/2 improved · QoQ +44.0% |
| audit › CP Comparability › Trend — cp_nhy (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · 0/2 improved · QoQ -0.3 pp | – · 4Q n/a · 0/2 improved · QoQ -0.5 pp |
| audit › Master › Circulating supply (used) | 887142419 | 624898422 |
| audit › Master › Issuance − burn, annualised % of circulating — a component, NOT the net supply change | -0.0255728757 | -0.0363047529 |
| audit › Master › Market cap ($) | 6.73449571e+09 | 4.74374312e+09 |
| audit › Master › Trend — master_circulating_supply_used (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ↓ · -2%/yr (4Q) · QoQ -0.6% | ↑ · +2%/yr (4Q) · QoQ -0.1% |
| audit › Master › Trend — master_market_cap (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▲ · +53%/yr (4Q) · 2/4 improved · QoQ +105.9% | ▲ · +59%/yr (4Q) · 2/4 improved · QoQ +107.0% |
| audit › Master › Turnover = 30d volume ÷ market cap (x) | 3.67304925 | 5.21447594 |
| reader › A3 Revenue Buyback › Circulating supply | 887142419 | 624898422 |
| reader › A3 Revenue Buyback › Holder value yield | 0.0255455856 | 0.0384148781 |
| reader › A3 Revenue Buyback › Market cap | 6.73449571e+09 | 4.74374312e+09 |
| reader › A3 Revenue Buyback › Quarter change: retired % | 0.356451808 | 0.349468829 |
| reader › A3 Revenue Buyback › Retired, % of supply a year | 0.0255728757 | 0.0363047529 |
| reader › A3 Revenue Buyback › Retirement rate ($), % of mkt cap | 0.0193992602 | 0.0275403265 |
| reader › A3 Revenue Buyback › Retirement rate, % of circulating | 0.0255728757 | 0.0363047529 |
| reader › A4 Permanent Burn › Circulating supply | 887142419 | 624898422 |
| reader › A4 Permanent Burn › Issuance − burn, % a year | -0.0255728757 | -0.0363047529 |
| reader › A4 Permanent Burn › Market cap | 6.73449571e+09 | 4.74374312e+09 |
| reader › A4 Permanent Burn › Permanent burn yield | 0.0255728757 | 0.0363047529 |
| reader › A4 Permanent Burn › Quarter change [43] | -0.672010442 | -0.94017581 |
| reader › Comparison › Dilution, % of market cap | 0.0358705258 | 0.0539412914 |
| reader › Comparison › Holder value yield | 0.0255455856 | 0.0384148781 |
| reader › Comparison › Net holder yield | -0.0103249402 | -0.0155264133 |
| reader › Comparison › Revenue ÷ market cap, a year | 0.0181445364 | 0.0257590471 |
| reader › Summary › Dilution, % of market cap | 0.0358705258 | 0.0539412914 |
| reader › Summary › Holder value yield | 0.0255455856 | 0.0384148781 |
| reader › Summary › Market cap | 6.73449571e+09 | 4.74374312e+09 |
| reader › Summary › Net holder yield | -0.0103249402 | -0.0155264133 |
| reader › Summary › What changed | over 90D: Price +107% · Market cap +106% · Revenue +128% · Fees +162% · TVL +23% ·  | over 90D: Price +107% · Market cap +107% · Revenue +128% · Fees +162% · TVL +23% ·  |
