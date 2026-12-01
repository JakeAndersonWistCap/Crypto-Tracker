# R38: the nine Review Queue answers that expired on 2026-11-30

On 2026-11-30, nine `config.REVIEW_ANSWERED` entries passed their `until` date. `config.review_answered` (config.py
~24901) skips an entry once `day > until`, so since 2026-12-01 each of these rows counts as OPEN on Jake's live store.
This note sets out the evidence for each row and proposes an answer. **Nothing is renewed here**:
`config.REVIEW_ANSWERED` is unchanged, and Jake approves each renewal.

**Where the values come from.** Each figure below comes from one of three sources, and the note says which:

- **dump**: the repo fixtures `fixtures/real_<project>.json`. Ether.fi, Aethir, Hyperliquid and Maple are the 2026-10-13
  vintage. World Mobile was re-dumped as of 2026-11-30/12-01 (R37b).
- **fresh**: my own keyless reads on 2026-12-01 at about 13:35 UTC, using User-Agent `token-metrics-check/1.0`. The
  sources were public JSON-RPC endpoints: Ethereum `ethereum-rpc.publicnode.com` (head 26,535,592), Arbitrum
  `arbitrum-one-rpc.publicnode.com`, Base, Optimism and BSC publicnode, `rpc.scroll.io`, `api.mainnet-beta.solana.com`
  and `rpc.hyperliquid.xyz/evm`.
- **config**: figures already recorded in config.py or docs/, with the date each was read.

**CoinGecko was not read today.** `api.coingecko.com/robots.txt` (read 2026-12-01) says `User-agent: *` /
`Disallow: /api/v3`. The repo never routes around robots.txt, so I have no fresh CoinGecko figure. For CoinGecko, the
live value is whatever Jake's store holds. `r38_review_rows.py` (repo root, read-only) prints it, together with every
store value quoted below:

    python r38_review_rows.py            # opens metrics.db with mode=ro; --db <path>, --days N

**The flag rules that raise these rows:**

| Reason | Where | What it tests |
|---|---|---|
| `supply_partial` (chain reads) | `fetch/chain.py` ~2950-2959 (`_emit_parts`) | The stored figure's contract carries `supply_is_partial=True` (it joins `partial_metrics`, ~2326), or a component was refused. The value is stored with a `:PARTIAL` source and goes to the queue as `stored_flagged` on every run. It is a standing label, not a change. |
| `supply_partial` (Hyperliquid burn) | `fetch/hypercore.py` ~305-318 | `node_api.burn_partial` is set, so the Assistance-Fund delta `gross_burn_tokens` is flagged as one burn among several. |
| `onchain_vs_coingecko` | `fetch/circulating.py` ~231-243 (`check`) | The latest same-day pair (ours, which for Aethir is the first-party `circulating_supply_first_party`, against CoinGecko's `circulating_supply`) has \|ours / CG − 1\| > `config.CIRCULATING_TOLERANCE` = 2%. |
| `out_of_bounds` | `fetch/validate.py` ~103-110 | The value falls outside `config.sanity_bounds`. For World Mobile `total_supply_gross` that is min 1,420,000,000 / max 2,000,000,000 (config.py ~7213, the curve's own ends). Such a value is **REJECTED** and not stored. |

## Summary

| Row | Old answer (until 2026-11-30) | Current values | Still holds? | Proposed text | Proposed until |
|---|---|---|---|---|---|
| 1 Ether.fi · locked_tokens · supply_partial | ACCEPT: standing PARTIAL label. sETHFI.totalSupply() on Ethereum only (87,478,043 on 10-18). "Re-check when the L2 sETHFI share legs are wired." | dump 10-13: 88,054,756. fresh 12-01: mainnet 84,042,037 shares; L2 Arb 2,194,631 + Base 297,526 + OP 27,075,233 + Scroll 5,756; all five 113,615,183 × Accountant 1.207158 = 137,151,478 ETHFI | Yes, but its re-check condition is now met. The L2 legs were wired in R14.4 (2026-11-19, `MULTICHAIN_STAKE`). The figure the float uses is `sethfi_staked_all_chains_tokens`. `locked_tokens` is now its mainnet-shares leg. | ACCEPT: "a standing PARTIAL label on a LEG. sETHFI.totalSupply() on Ethereum only (84,042,037 on 2026-12-01). Since R14.4 (2026-11-19) the stake shown and used is sethfi_staked_all_chains_tokens: the five chains' shares × the Accountant rate (113,615,183 × 1.207158 = 137,151,478 ETHFI, read 2026-12-01). This leg is partial by construction. Retire the label when sethfi_shares stops carrying supply_is_partial." | 2026-12-31. Fix due: drop `supply_is_partial` on `contracts.sethfi_shares`, since it is a declared leg now. The row then stops and needs no renewal. |
| 2 Ether.fi · locked_tokens_underlying · supply_partial | ACCEPT: the same standing PARTIAL label on the underlying ETHFI (109,245,301 on 10-18) | dump 10-13: 109,950,019. fresh 12-01: ETHFI.balanceOf(sETHFI) on Ethereum 106,517,317 (1.2674 per mainnet share, against the Accountant's 1.2072; the L2 vaults' assets are not in it) | Yes. It is still mainnet assets only, and the L2 assets are not summed (E4: their backing is undocumented). | ACCEPT: "the same standing PARTIAL label on the underlying: ETHFI.balanceOf(sETHFI) on Ethereum only (106,517,317 on 2026-12-01). The L2 vaults' ETHFI is not summed, because their backing is undocumented (E4). The whole stake is sethfi_staked_all_chains_tokens (R14.4)." | 2026-12-31 |
| 3 Aethir · circulating_supply · onchain_vs_coingecko | ACCEPT: both figures are Aethir's published schedule five months apart. Ours 24,053,550,151 = Oct 2026; CoinGecko's 20,128,764,593 = May 2026 exactly. CoinGecko has not moved since May. | dump 10-13: ours 24,053,550,151 against CG 20,128,764,593 (+19.50%). Schedule (config.CIRCULATING_SCHEDULE): Nov 24,798,862,034 (+23.20% on CG's figure), Dec 25,544,173,917 (+26.90%). **CoinGecko: NOT READ today** (robots.txt). The dashboard was not read either. | Holds **only if** the live store still shows CG = 20,128,764,593 and ours on a schedule month. Run `r38_review_rows.py` first. | ACCEPT (conditional on that check): "both are Aethir's published EMISSION SCHEDULE: ours <X> = the <month> row of docs.aethir.com ath-circulating-supply (athCirculatingSupply); CoinGecko's 20,128,764,593 = the May 2026 row, unchanged since May. Neither is an on-chain measurement. Ours stands. If CoinGecko leaves that row, the answer lapses." | 2026-12-31. Do NOT renew if CG has moved off 20,128,764,593 or ours is off the schedule. |
| 4 Aethir · locked_tokens_wrapper · supply_partial | ACCEPT: standing PARTIAL label. The Ethereum staking wrapper only (816.7M); "Arbitrum staking is not in it". | dump 10-13: 815,139,274. fresh 12-01: ATH.balanceOf(wrapper 0x3f69…) 826,104,594.18 = veAethir.totalSupply() to the wei. EigenLayer vault 0x3cFc…: totalDeposited 766,214,393 = eATH Ethereum 550,367,652 + eATH Arbitrum 215,846,618 (+123). Strategy 0x8cc8… holds 773,290,082 ATH. | Yes, but the old text names the wrong exclusion. The contract's `partial_reason` names the **EigenLayer ATH Vault**, which is not wired. "Arbitrum staking" is at most its Arbitrum eATH (215.8M). | ACCEPT: "a standing PARTIAL label: ATH in the Ethereum staking wrapper only (826,104,594 on 2026-12-01, equal to veAethir.totalSupply()). It EXCLUDES the EigenLayer ATH Vault 0x3cFc… (totalDeposited 766,214,393 = eATH 550.4M on Ethereum + 215.8M on Arbitrum; strategy 773.3M ATH, read 2026-12-01). The vault is still NOT WIRED, because which of its figures is 'staked' is not established." | 2026-12-31 |
| 5 Aethir · total_supply · supply_partial | ACCEPT: standing PARTIAL label on the 42,000,000,000 cap read on Ethereum | dump 10-13: the flagged value is 3,186,985,488.52 (chain:arbitrum, the pre-E2 read). After E2 (10-14) the read is Ethereum. fresh 12-01: Ethereum totalSupply 42,000,000,000; Axelar escrow 2,926,966,322.84 backs Arbitrum 2,926,955,935.18 (gap 10,387.66, the same as on 10-14); Solana mint 18,438,555,444.81, still not reconciled | Yes. Solana is still not reconciled to an Ethereum escrow. | ACCEPT: "a standing PARTIAL label on the 42,000,000,000 read on Ethereum (2026-12-01). Arbitrum's 2,926,955,935 is backed by the Axelar escrow (2,926,966,323). Solana's 18,438,555,445 has no identified Ethereum escrow, so 42bn is the Ethereum figure, not a proven all-chain total." | 2026-12-31 |
| 6 World Mobile · total_supply_gross · out_of_bounds | REJECT: Ethereum deprecated; the re-issue was not on Base 0x3e31 ("flat at 214,679,066"); the sum 269,379,305 < floor 1.42bn. "Withheld until World Mobile names where the re-issue went; never a lower floor." | dump (run 20261130T215847Z): 309,857,599.78 rejected. fresh 12-01: Arb 93,778.56 + BNB 50,213,923.05 + Base 257,063,644.97 + Sol 2,486,253.19 = 309,857,599.78 (unchanged to the cent). Cardano 650,808,702.58 (dump 11-30, Koios; not re-read). EVM + Cardano 960,666,302 < 1.42bn | Yes, the rejection is still correct. The numbers are stale: Base is no longer flat (+42.4M of recovery self-mints, R37b). The missing ~1bn is the un-reissued legitimate Ethereum supply (G6-1a, PROPOSED). | REJECT: "rejected correctly: the Arbitrum + BNB + Base + Solana sum 309,857,600 (2026-12-01), even with Cardano's 650,808,703, is 960.7M, below the curve floor 1.42bn. The un-reissued legitimate Ethereum supply (G6-1a: 1,013,930,149 before the exploit less the re-issue) sits outside every leg. Withheld until World Mobile publishes its re-issue ledger / official feed (R37b). Never a lower floor." | 2026-12-31. The fix is Jake's G6-1a measuring-point decision. |
| 7 World Mobile · total_supply_gross · supply_partial | ACCEPT: standing PARTIAL label. Cardano-native WMTX is outside the EVM sum. | Same value 309,857,599.78, but this row says `stored_flagged` on a value row 6 REJECTS in the same run. No `total_supply_gross` row is stored (the dump holds none). | Yes, but incomplete. The sum also lacks the un-reissued Ethereum supply, and the flagged value never reaches the store. | ACCEPT: "a standing PARTIAL label: Arbitrum + BNB + Base + Solana only (309,857,600 on 2026-12-01). Cardano-native WMTx (650,808,703, read separately as wmtx_cardano_supply_tokens) and the un-reissued legitimate Ethereum supply (G6-1a) are outside it. The figure is REJECTED by its bound (row 6) and not stored." | 2026-12-31 |
| 8 Hyperliquid · gross_burn_tokens · supply_partial | ACCEPT: standing PARTIAL label. The Assistance Fund is one of several HYPE burns (EVM base and priority fees, order priority fees, HIP-3). | dump 10-13: 27,693.59/day (Fund), core_burn 2,893.98, EVM priority 144.80. config/docs: R21b (Jake 2026-11-25) declared the Fund burned. `total_burn_tokens` = Fund + Core burns + HyperEVM priority. Fund 49,291,705 held on 11-24 (docs/r21). fresh 12-01: HyperEVM zero address 323,333.32 HYPE (321,141 on 11-24). Fund **not read today** (HyperCore info API not used). | Yes. The column is still the Fund alone, and the whole burn is `total_burn_tokens`. Only the HyperEVM base-fee burn is unread (INFERRED ~96k lifetime). | ACCEPT: "a standing PARTIAL label on a LEG: the Assistance Fund's buy-and-burn only (burned, R21b). The whole burn is total_burn_tokens = this + the Core burns + the HyperEVM zero-address priority fees (323,333 HYPE cumulative on 2026-12-01). The HyperEVM base-fee burn has no address and is not read." | 2026-12-31 |
| 9 Maple · treasury_holding_tokens_chain · supply_partial | ACCEPT: standing PARTIAL label. The daoMultisig chain read (42,290,111 SYRUP); the transparency page is primary for the treasury. | dump 10-13: chain 42,290,111.33; page 77,660,000. fresh 12-01: SYRUP.balanceOf(0xd6d4…a196) 42,290,111.33, unchanged to the cent since 10-13. Page not read today. | Yes, exactly. | ACCEPT: "a standing PARTIAL label: SYRUP at the daoMultisig 0xd6d4…a196 only (42,290,111 on 2026-12-01, unchanged since 2026-10-13). Maple's transparency page is the primary treasury figure (77,660,000 on the 10-13 dump). The page counts wallets Maple does not name, so this one address is a labelled reference." | 2026-12-31 |

## Evidence by row

### 1. Ether.fi · locked_tokens · supply_partial
- **Rule:** `fetch/chain.py` `_emit_parts`. `contracts.sethfi_shares` (config.py ~18541) has `supply_is_partial=True`
  and `partial_reason` "MAINNET ONLY … + _SETHFI_L2_E4".
- **Old entry** (config.py 24733): ACCEPT, until 2026-11-30. "a standing PARTIAL label, not a change:
  sETHFI.totalSupply() on Ethereum only (87,478,043 on 10-18, -246 on the day); the sheet labels the figure partial.
  Re-check when the L2 sETHFI share legs are wired."
- **Dump (2026-10-13):** RQ run 20261013T161909Z, value 88,054,755.82, prior 88,030,676.63,
  source `chain:ethereum:sethfi_shares:PARTIAL`. The Accountant rate on that dump is 1.2056.
- **Fresh (2026-12-01):**
  - sETHFI.totalSupply() (0x86B5…0161) is 84,042,036.70 on Ethereum, 2,194,631.31 on Arbitrum, 297,526.24 on Base,
    27,075,233.09 on Optimism and 5,756.15 on Scroll. That is 113,615,183.49 in all.
  - Accountant 0x05A1…a32b getRate() is 1.207158, which gives 137,151,478 ETHFI.
  - Config's R14.4 read (2026-11-19) was 114,884,867.84 shares → 138,640,319.
- **Assessment:** the label is still true. The condition the answer named is met: the L2 legs are wired (config.py
  ~46484-46545, `LOCK_DISPLAY_METRIC["Ether.fi"] = "sethfi_staked_all_chains_tokens"`). `locked_tokens` is now one leg,
  partial by design. I propose renewing with the new wording. The real fix is to stop flagging a declared leg, and that
  is Jake's call.

### 2. Ether.fi · locked_tokens_underlying · supply_partial
- **Rule:** the same as row 1. It comes from `contracts.sethfi` (stake_underlying), whose `partial_reason` is
  "MAINNET ONLY. " + E4.
- **Old entry** (24737): ACCEPT. "the same standing PARTIAL label on the underlying ETHFI (109,245,301 on 10-18, -297 on
  the day)".
- **Dump:** 109,950,019.31 (10-13), source `chain:ethereum:sethfi:PARTIAL`.
- **Fresh:** ETHFI (0xFe0c…eB).balanceOf(sETHFI) is 106,517,317.50.
- **Assessment:** holds. The L2 vaults' assets are still not summed (E4: assets per share differ by chain, and Scroll's
  shares hold no ETHFI). Renew.

### 3. Aethir · circulating_supply · onchain_vs_coingecko
- **Rule:** `fetch/circulating.py` `check`. Aethir has status `first_party`, so ours is
  `circulating_supply_first_party` (the dashboard's athCirculatingSupply) against CoinGecko `circulating_supply`. The
  row is raised when the gap exceeds ±2%.
- **Old entry** (24817): ACCEPT. "both are Aethir's published EMISSION SCHEDULE, five months apart:
  docs.aethir.com ath-circulating-supply lists 24,053,550,151 for Oct 2026 (the dashboard's athCirculatingSupply, ours)
  and 20,128,764,593 for May 2026 (CoinGecko's figure, exactly). CoinGecko has not moved its row since May; ours
  stands. Neither is an on-chain measurement (read 2026-10-19)".
- **Dump (10-13):** RQ basis "first_party on-chain circulating 24,053,550,151 vs CoinGecko 20,128,764,593 on
  2026-10-13: +19.50%". docs/r22_circulating.md (2026-11-23) shows the same pair.
- **Schedule** (`config.CIRCULATING_SCHEDULE["Aethir"]`, Jake's copy 2026-10-07):
  - 2026-10: 24,053,550,151
  - 2026-11: 24,798,862,034
  - 2026-12: 25,544,173,917
- **Fresh:** none. CoinGecko is robots-disallowed for `/api/v3`. The dashboard is not a permitted keyless source here.
- **Assessment:** the reasoning still holds, but the values cannot be confirmed from here. If the live store shows
  CoinGecko at 20,128,764,593 and ours equal to a schedule month, renew with the month filled in. If CoinGecko has moved
  (for example to a later schedule row), the answer no longer describes the pair. In that case do NOT renew: re-read and
  answer afresh.

### 4. Aethir · locked_tokens_wrapper · supply_partial
- **Rule:** `fetch/chain.py`. `contracts.staking_wrapper` (config.py ~9356) has `supply_is_partial=True`, and its
  `partial_reason` is "EXCLUDES the EigenLayer ATH Vault (0x3cFc…98Ab0) … NOT WIRED".
- **Old entry** (24829): ACCEPT. "a standing PARTIAL label: the Ethereum staking wrapper only (816.7M ATH); Arbitrum
  staking is not in it".
- **Dump (10-13):** 815,139,273.61, source `chain:ethereum:staking_wrapper:PARTIAL`. The dashboard's totalStaked
  (`locked_tokens`) was 1,793,716,468.43.
- **Fresh (2026-12-01, Ethereum):**
  - ATH.balanceOf(0x3f69…eE) is 826,104,594.177030, the same to the wei as veAethir (0x1B49…7490).totalSupply().
  - On the EigenLayer vault 0x3cFc…: totalATH() is 17,924.06, totalDeposited() is 766,214,393.34 and
    totalEscrowed() is 215,846,741.19.
  - aethirStrategy() is 0x8cc88d61…c25f, which holds 773,290,082.50 ATH.
  - eATH totalSupply is 550,367,652.15 on Ethereum and 215,846,617.73 on Arbitrum.
- **Assessment:** holds. The text should name the EigenLayer vault, which is what the code says is excluded, rather
  than "Arbitrum staking". Renew with the corrected wording.

### 5. Aethir · total_supply · supply_partial
- **Rule:** `fetch/chain.py`, for `total_supply` with `supply_is_partial` (`contracts.token_supply_ethereum`, E2
  2026-10-14, `partial_reason` "SOLANA NOT RECONCILED").
- **Old entry** (24829): ACCEPT. "a standing PARTIAL label on the 42,000,000,000 cap read on Ethereum".
- **Dump (10-13):** the flagged row is from before E2. It is value 3,186,985,488.52 from `chain:arbitrum:token_arbitrum`,
  prior 42bn. The old answer (written 10-19) describes the post-E2 read, which is what the live store raises.
- **Fresh:**
  - ATH on Ethereum: totalSupply() is 42,000,000,000.
  - The Axelar escrow 0x148F… holds 2,926,966,322.84 against Arbitrum's totalSupply of 2,926,955,935.18. The gap is
    10,387.66, identical to the gap on 10-14.
  - The Solana mint Dm5B…cVk7 reads 18,438,555,444.81 (getTokenSupply); it was 18,438,580,143.76 on 10-14.
- **Assessment:** holds. Renew.

### 6. World Mobile · total_supply_gross · out_of_bounds
- **Rule:** `fetch/validate.py` with `config.sanity_bounds`: min 1,420,000,000 / max 2,000,000,000 (config.py ~7213). A
  value outside it is REJECTED.
- **Old entry** (24823): REJECT. "rejected correctly: with Ethereum WMTx deprecated from 2026-09-25 (1,493,853,279
  still minted there) and the holders' re-issue not on Base 0x3e31 (its totalSupply is flat at 214,679,066, read
  2026-10-19), the Arbitrum + BNB + Base + Solana sum 269,379,305 is below the curve floor 1.42bn — most of the supply is
  outside it. Withheld until World Mobile names where the re-issue went; never a lower floor".
- **Dump (R37b, run 20261130T215847Z-322954):** value 309,857,599.776923, action rejected, source
  `chain:sum(arbitrum+bsc+base+solana):PARTIAL`. `wmtx_cardano_supply_tokens` is 650,808,702.58 (2026-11-30, Koios).
- **Fresh (2026-12-01):** WMTX totalSupply (6 decimals):
  - Arbitrum 0xDBB5…39D7: 93,778.563955
  - BNB 0xDBB5…39D7: 50,213,923.048438
  - Base 0x3e31…E98D: 257,063,644.973257
  - Solana WMTXy…puRH: 2,486,253.191273
  - Sum: **309,857,599.776923**, the same as the rejected value.
  - Cardano was not re-read: Koios is outside this round's source list.
- **Assessment:** the rejection is still correct. The old text's figures (Base flat at 214.7M, sum 269.4M) and its
  framing are out of date. Base grew by the recovery minter's self-mints (R37b: 39.9M self-minted, 38.9M unmatched new
  supply). Even with Cardano, the sum is 960.7M. The gap to the curve is the un-reissued legitimate Ethereum supply
  (config `supply_components.ethereum_legitimate_unreissued`, PROPOSED, G6-1a). Renew the REJECT with the new numbers.
  The row ends only when Jake decides G6-1a, or when World Mobile publishes the re-issue ledger or feed.

### 7. World Mobile · total_supply_gross · supply_partial
- **Rule:** `fetch/chain.py` `_emit_parts`. The sum is PARTIAL, and the row is raised at fetch, before `validate_frame`
  rejects the same value as row 6. So the queue says `stored_flagged` for a figure that is not stored: the dump holds
  no `total_supply_gross` row.
- **Old entry** (24829): ACCEPT. "a standing PARTIAL label: Cardano-native WMTX is outside the EVM sum".
- **Values:** the same as row 6.
- **Assessment:** holds, and two things are missing from the old text. The un-reissued Ethereum supply is also outside
  the sum, and row 6 rejects the value. Renew with both named. A code nicety would be to skip `supply_partial` for a
  value that validate rejects; that is not proposed here.

### 8. Hyperliquid · gross_burn_tokens · supply_partial
- **Rule:** `fetch/hypercore.py` ~313. `node_api.burn_partial` is set (config.py ~12257), so the Fund delta is flagged.
- **Old entry** (24829): ACCEPT. "a standing PARTIAL label: the Assistance Fund is one of several HYPE burns
  (Hyperliquid's docs: HyperEVM base and priority fees, order priority fees, HIP-3 slashing)".
- **Dump (10-13):** gross_burn_tokens 27,693.59, core_burn_tokens 2,893.98, hyperevm_priority_burn_tokens 144.80.
- **Config:** R21b (Jake 2026-11-25, config.py ~51163-51245) recognises the Fund as burned.
  `burn_total` = Fund + Core burns + `hyperevm_priority_burn_tokens` (optional component, config.py ~32713).
  docs/r21_hyperliquid_burns.md (2026-11-24) has the Fund holding 49,291,705, Core lifetime 1,319,521 and the EVM zero
  address at 321,141.
- **Fresh:** HyperEVM `eth_getBalance(0x0)` is 323,333.319685 HYPE (head 52,739,602). The Fund was not read today.
- **Assessment:** holds. The column is still the Fund leg alone. Renew with wording that points at `total_burn_tokens`.

### 9. Maple · treasury_holding_tokens_chain · supply_partial
- **Rule:** `fetch/chain.py`. `contracts.treasury` (config.py ~10358) has `supply_is_partial=True`.
- **Old entry** (24829): ACCEPT. "a standing PARTIAL label: the daoMultisig chain read (42,290,111 SYRUP); the
  transparency page is primary for the treasury".
- **Dump (10-13):** chain 42,290,111.33 (after a +19.2M step that day, tx 0xd628a262); page
  `treasury_holding_tokens` 77,660,000.
- **Fresh:** SYRUP (0x643C…2d66).balanceOf(0xd6d4…a196) is 42,290,111.325729, identical to 10-13. The page was not read.
- **Assessment:** holds exactly. Renew.

## Notes for Jake
- These are proposals only. No `REVIEW_ANSWERED` entry, bound or allowance is changed in this commit, and no expired
  entry is renewed by it.
- **Row 3 needs a store check first.** Run `python r38_review_rows.py` and read the Aethir line before approving.
- **Two fixes would stop rows needing monthly renewals:**
  - Row 1: `sethfi_shares` is now a declared leg of the five-chain stake and need not carry `supply_is_partial`.
  - Rows 6 and 7: decide the G6-1a measuring point.
