# R37 - OriginTrail (TRAC): who funded the eleven Gnosis PCAs of 2026-07-09

Jake (2026-12-01): HOLD the R36 conclusion ("issuer-funded, out of fees"). The V10 launch plan says a 9 Apr 2026
snapshot took each publisher's accrued V8 publishing TRAC (committed, not yet emitted) and sent it to publisher wallets
to re-commit under V10. This note traces each of the 11 Publishing Conviction Accounts (PCAs) again.

Read 2026-12-01, keyless only: rpc.gnosischain.com (logs, eth_call), Ethereum and Base publicnode (eth_call),
eth.blockscout.com (token transfers). gnosis.blockscout.com now redirects to a Cloudflare-gated gnosisscan (not used);
base.blockscout.com answers 403; keyless Ethereum `eth_getLogs` is refused (publicnode: archive needs a token; drpc 400).
Code: config block "ROUND 37 - ORIGINTRAIL" (`PROJECT_BY_NAME["OriginTrail"]["pca_r37"]`), `build_workbook._holder_value_views`
(`extra_credit_share`). Earlier lanes: docs/r24_trac_section.md (R24, R36).

## 1. The launch plan (the source Jake cites)

docs.origintrail.io/archive/v10-mainnet-release-timeline ("Historical launch plan", read 2026-12-01):

- "Epoch snapshot | 9 April 2026 00:00:01 UTC | ... V8 publishing allocation frozen at epoch boundary. Defines each
  publisher's TRAC balance eligible for V10 conviction migration."
- "Updating V8 publishing allocation to V10 Publisher Conviction | 10 April 2026 | Tokens sent to publisher wallets so
  they can republish under the V10 conviction system ... Publishers have time to bridge to networks of their choice."
- "each publisher brings their accrued V8 publishing TRAC - TRAC committed but not yet emitted as staking rewards - to
  DKG V10 ... emits programmatically to stakers over up to 2 years ... The total amount does not change - only the
  schedule does."

## 2. The contracts (Gnosis, through Hub 0x882D0BF07F956b1b94BBfe9E77F47c6fc7D4EC8f)

| Name | Address |
|---|---|
| PublishingConviction | 0x9a2501d902789f04ad69d435e667d22a1ec838f1 |
| DKGPublishingConvictionNFT (totalSupply 11) | 0xe07f3eed0b5c56dff27588bdcbb5c0efca1ace24 |
| ConvictionStakingStorage (receives each PCA's 1,000,000 at the mint) | 0xdc4c66f906a054e0dddfee1cef7bd3b26a677b1d |
| V8 StakingStorage (name() "StakingStorage", version 1.0.0, hub() = the Hub) | 0x03dbabd10c2e99c9f4cb5f18a6635545ef526386 |
| Hub owner: 2-of-3 MultiSigWallet (same owners on Base 0x4cd6467b797846e63a27c92350d040c428394068) | 0xbf92638301f5d4c98c0b06750181b99e20f87f17 |

Hub-owner signers (getOwners, Gnosis and Base, threshold 2): 0x599c59081d9b673bbddafbc933b669aa84ea3ee1,
0x30be8edf5ee202660af0814a3f3fc341a11ecd75, 0x17f5ad6192e24f5c7cd888742532124780a42a38. OriginTrail/dkg
docs/ARCHITECTURE.md: "Hub.owner = TracLabs multisig".

## 3. Where the 11,000,000 TRAC came from

Every minter EOA held exactly 1,000,000 TRAC (+ dust) the block before its mint, and the mint moved 1,000,000 to
ConvictionStakingStorage. Its inflows since Gnosis block 44,000,000 split into five sources; they sum to 11,000,000.93.

**A. V8 Gnosis allocation - 2,467,346.42 TRAC.** On 2026-04-11 08:04 UTC (the day after the plan's "tokens sent"
step) 0x599c... called V8 StakingStorage `transferStake(0x599c..., 2,467,346.42)` (selector 0xdedac1ae; tx
0xc81483c6ae5b6f4b01f4ecb005c67c81a0621a24468d52bee89460a4c68719bf, block 45,616,072). On 2026-04-20 13:09-13:12 it paid
out exactly that amount: #1 1,071,950.5 (tx 0x0d3f04b3...), #5 525,687.09 (0xd5c9723a...), #6 519,402.05 (0xcca7c6aa...),
0x83256b51... 275,507.9 (forwarded to #4 at 13:51, 0xccb2502f...), #9 48,977.34 (0xa28d3527...), #10 25,744.68
(0x28032d40...), #11 76.85 (2026-05-08, 0xafb5d8a3...). #1 passed its surplus 73,381.5 to #2 (0x971392e6...).
A withdrawal of that size from the V8 stake/reward contract to one wallet, split into uneven per-wallet amounts and
paid to publisher wallets, is what the plan describes. (The V10 EpochStorageV8 is a new deploy: the V8 epoch pools at
the snapshot could not be read, so the 2,467,346.42 is not reconciled to the snapshot's unemitted total.)

**B. The publisher's own TRAC - 139,267.0.** Minters #1 #4 #5 #6 #9 #10 swept 130-2,000 TRAC from ~25 operational
wallets on 2026-04-18/20 (e.g. 0xb8e9bb58... 184.03 to #1, tx 0x1344b83e...), and #6 already held 130,220.23 (from
0xc317969a... in 2025). Those operational wallets are V8 publishing wallets: 0xb8e9bb58... has nonce 737,994 and paid
309,563 TRAC to V8 StakingStorage in 499,238 transfers. They were funded by 0xd660489eaa56f6820cb1ea166454a9a572935eaa,
which received TRAC from minters #5 #6 #9 and from **0x02cc95b317ffff75878a8508885ae4842c6d2694 (352,152 TRAC)** and
**0x599c... (24,600)**. So minters #1 #4 #5 #6 #9 #10 and their op wallets are ONE V8 Gnosis publisher, and it was funded
in part by two Trace Labs-linked wallets (0x02cc is a signer of the 7-of-12 MultiSigWallet in D; 0x599c a Hub-owner signer).

**C. V8 NeuroWeb allocation (probable) - 2,146,249.44.** The Snowbridge Agent (NeuroWeb -> Ethereum)
0xd803472c47a87D7B63E888DE53f03B4191B846a8 released on Ethereum on 2026-04-22: #2 842,793.56 (tx 0x6dad011c...), #3
706,144.03 and #11 597,311.85 (both in tx 0x19d8bfff...). Each minter bridged it to Gnosis through the Omnibridge (#2
0x43b87e67..., #3 0x289df9a5..., #11 0xa91902c7... on 2026-05-08). Timing and route match the plan (NeuroWeb carried
most V8 publishing; "publishers have time to bridge"); the NeuroWeb-side sender is not read (no keyless NeuroWeb
explorer used), so the publisher is unnamed.

**D. Trace Labs treasury top-up - 6,157,394.9.** On 2026-05-08 20:04 Ethereum MultiSigWallet
0x5624de5ccde31a5de34eba0eddca961eb7509283 (2-of-4; owners 0xa20c42b8..., 0x81dbc219..., 0x23f07327..., 0x7051a411...)
sent 8,114,259 TRAC to its own owner 0x23f07327ed7fe426daa85beee7f3dc8f770e48a2 (tx 0x7bb9dd32...), which bridged
6,157,394.9 to Gnosis (Omnibridge, 0xd74773b8...) and 1,956,863.1 to Base (L1StandardBridge, 0x23fba473...) within three
minutes, then on Gnosis topped minters #2-#11 up to exactly 1,000,000 (nine transfers 20:50-21:12, e.g. #7 and #8
1,000,000 each, 0x845695aa... and 0xe26541bd...). 0x5624's only inflow is 25,000,000 TRAC on 2024-12-30 from EOA
0x801e8f44f01ee5cf0318593715391a465cedc100 (0x2557014a...), part of 85,000,000 it took that day from MultiSigWallet
0x386814732655e06ceabdb1aa6014bac9cf5ebbd4 (7-of-12; 0x801e and 0x02cc are among its 12 owners), whose
100,000,000 TRAC came from **0x599c... on 2020-05-03** (0x8496ab22...). Since 2025-06 0x5624 has paid regular
500k-3M tranches to its own owners (0x23f0, 0x7051, 0x81db): a treasury pattern. This is the issuer's own TRAC.

**E. Untraced - 89,743.17.** Two later Omnibridge arrivals to #11 (16,033.5 on 2026-05-08 21:45, Gnosis tx
0xa46d0f12...; 73,709.67 on 2026-06-27 12:32, 0xecb83a59...). The Ethereum sender needs a mediator log read by message
id, which keyless Ethereum RPCs refused. Not guessed.

Labels: no ENS name and no public tag on eth.blockscout for 0x599c, 0x801e (the address pages for 0x5624 / 0x3868
returned HTTP 500); no Umanitek-labelled address was found anywhere in the trace (no link to Umanitek is asserted).

## 4. The eleven PCAs

All minters are EOAs and minted from themselves; mints 2026-06-22 23:25 .. 2026-06-27 13:06 UTC; settled 2026-07-09 by
keeper 0xbb31f31480cf4bcf70d0e1ff0df7f09218f8d2a3 (R36). PCAs #1-6 were moved by their minters on 2026-07-05
(safeTransferFrom, e.g. 0xb1b0dc09...) to fresh EOAs with no TRAC history (nonce 5-16); #7-11 are still held by the
minter. No PCA owner is a contract, so no Safe signers apply to the PCAs themselves; the signers above are those of the
funding multisigs.

Columns: TRAC by source (A = V8 Gnosis allocation, B = publisher's own, C = V8 NeuroWeb allocation, E = untraced,
D = treasury top-up). Class: (i) migrated publisher balance, (ii) related-party publishing, (iii) issuer-funded.

| PCA | Minter (funded wallet) | Owner now | Mint tx | A (ii) | B (ii) | C (i) | E (i, pending) | D (iii) | Class |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 0x874d218e...5b18 | 0x2b81a823...db8a | 0x834f25b5... | 998,569.00 | 1,431.04 | | | | 100% (ii) |
| 2 | 0x60293a2d...a9b2 | 0xbb772e0a...08ea | 0xb988fdba... | 73,381.50 | | 842,793.56 | | 83,824.95 | 84% (i), 7% (ii), 8% (iii) |
| 3 | 0xf8499cea...c985 | 0x44991221...38bc | 0xfaeb4bc8... | | | 706,144.03 | | 293,856.00 | 71% (i), 29% (iii) |
| 4 | 0x112c553d...f08b | 0x49c3d3fd...4bc5 | 0xc18c9272... | 275,507.90 | 377.94 | | | 724,114.20 | 28% (ii), 72% (iii) |
| 5 | 0x48ed67c3...e3a0 | 0x9db9f1cb...5948 | 0xf25c9989... | 525,687.09 | 409.86 | | | 473,903.10 | 53% (ii), 47% (iii) |
| 6 | 0xf19fdc79...6f7b | 0xeb94d71f...4d90 | 0x89edc91b... | 519,402.05 | 130,730.17 | | | 349,867.80 | 65% (ii), 35% (iii) |
| 7 | 0x22602fd3...0527 | same | 0xff49d8ec... | | | | | 1,000,000.00 | 100% (iii) |
| 8 | 0xc84590e6...3738 | same | 0xa369ece5... | | | | | 1,000,000.00 | 100% (iii) |
| 9 | 0x3077f103...2317 | same | 0x13fd8332... | 48,977.34 | 2,000.02 | | | 949,022.65 | 5% (ii), 95% (iii) |
| 10 | 0xaf82f4eb...89c5 | same | 0x1c568db7... | 25,744.68 | 4,317.98 | | | 969,937.35 | 3% (ii), 97% (iii) |
| 11 | 0xb29ba005...0833 | same | 0x96dbfd17... | 76.85 | | 597,311.85 | 89,743.17 | 312,868.85 | 69% (i), 31% (iii) |
| **Gnosis** | | | | **2,467,346.42** | **139,267.00** | **2,146,249.44** | **89,743.17** | **6,157,394.90** | 23.7% (ii), 19.5% (i), 0.8% (i pending), 56.0% (iii) |

Full addresses and hashes: config `PROJECT_BY_NAME["OriginTrail"]["pca_r37"]["accounts"]`.

Base PCA #1-4 (4 x 1,000,000; owners now 0x2409d90c..., 0xbbe5ef8e..., 0x08bacb6d..., 0x2e1eedce...): NOT traced
(Base logs before 2026-09-07 and base.blockscout are not reachable keyless). 0x23f0's 1,956,863.1 bridged to Base on
2026-05-08 suggests top-ups there too (stated, not asserted).

## 5. Classification

- **(ii) related-party publishing - 2,606,613.42 (Gnosis A + B).** Migrated V8 Gnosis publishing TRAC of one publisher
  whose publishing was funded in part by Trace Labs-linked wallets (0x02cc..., 0x599c...). It was paid by a publisher,
  streams to stakers over the term, and is labelled related-party.
- **(i) migrated publisher balance - 2,146,249.44 (C).** Probable V8 NeuroWeb allocation; publisher unnamed.
- **(i) classification pending - 4,089,743.17 (E + Base #1-4).** Not traced; wired as (i) and labelled pending.
- **(iii) issuer-funded - 6,157,394.90 (D).** Treasury TRAC (the 0x599c -> 0x3868 -> 0x801e -> 0x5624 -> 0x23f0 chain)
  used to round each account to 1,000,000. Not holder value.

**Double-count check for (i)/(ii).** The migrated TRAC was a V8 publishing fee, paid into V8 StakingStorage before
9 Apr 2026. Our fee history does not hold it: `trac_publish_fees_tokens` / `fees_usd` / `revenue_usd` start 2026-06-23
(Gnosis V10) and 2026-09-07 (Base) in fixtures/real_origintrail.json, no V8 fee series or DefiLlama fee series is stored
for OriginTrail, and every PCA transaction is excluded from the fee read (`fetch.origintrail.fee_split`). It is
therefore counted once: as the stakers' claims it funds. A V8 fee backfill would have to drop these 4,613,595.86 TRAC
(A + C) from either the V8 fees or the PCA schedule, never count both.

## 6. The key (A2 = net holder yield) under each classification

How it is computed now: NET HOLDER YIELD = holder value yield - dilution; OriginTrail has no dilution (fixed supply,
ZERO_NEW_SUPPLY), so it equals HOLDER VALUE YIELD = credited holder value in Q0 (2026-07-16..2026-10-13, annualised
x 365/90) / the average market cap over the window. Credited holder value = `trac_staker_rewards_usd` (StakingV10
RewardsClaimed x the day's price): 404,975.8 TRAC = $158,365 in Q0; average market cap $146.05M.

Claims are paid from one reward pool and cannot be told apart, so the credited share of the claims is the share of the
pool's PCA TRAC (15,000,000.93: Gnosis 11,000,000.93 + Base 4,000,000) that is not issuer-funded. Outside fees (41.38 TRAC
in Q0) are ignored in the share.

| Classification | Credited share | Credited holder value Q0 | Key |
|---|---|---|---|
| all (i) | 100% | $158,365 | **0.440%** (the R36 cell, 0.0043957) |
| all (ii) | 100%, labelled related-party | $158,365 | **0.440%** |
| all (iii) | outside fees only: 41.38 / (41.38 + 398,774) = 0.01% | $16 | **0.00005%** |
| **evidence mix (WIRED)**: (ii) + (i) + (i pending) credited, (iii) recorded | 58.95% | $93,357 | **0.259%** |
| mix, Base #1-4 not credited (traced only) | 32.28% | $51,127 | 0.142% |
| mix, Base assumed like Gnosis | 44.02% | $69,718 | 0.194% |

The wired row is confirmed by rebuilding the workbook from the repo dumps (section 8).

### Why 0.44% (and now 0.26%) reads low

1. **The schedule is triangular and Q0 is its start.** The eleven settles booked all 12 windows at once, each window's
   1/12 spread over the 12 epochs after it, so the pool receives ~36k, 113k, 189k TRAC in epochs 19-21 (Q0) and peaks at
   ~880k an epoch in epochs 30-31 (mid-2027). Q0's PCA schedule is 398,774 TRAC of 11.0M (3.6%) on Gnosis. Over the whole
   2-year term the 15M TRAC pays ~7.6M TRAC a year: ~1.7% of today's market cap at Q0's average price if all credited,
   ~1.0% at the wired 59%; ~3.3% / ~1.9% at the peak.
2. **Claims, not accrual.** RewardsClaimed books a reward only when a position is touched, so Q0 lags the pool: claims
   ran 36k (Aug), 112k (Sep), 256k (the 13 days of Oct).
3. **Base is partly unread.** Base RewardsClaimed is read only from 2026-09-08 (the keyless horizon); Base's PCA schedule
   is not read at all.
4. **The denominator is the whole market cap.** Per staked TRAC the same claims are ~1.7% a year (405k x 365/90 over
   94.8M staked + committed).
5. **Outside demand is nil.** 41 TRAC ($12) of non-PCA fees in Q0.

## 7. What is wired

- config `PROJECT_BY_NAME["OriginTrail"]["pca_r37"]`: the per-PCA table, the totals by class and `credited_share`
  (computed from the table: 0.5895). `pca_r36["verdict"]` is marked superseded.
- `HOLDER_VALUE["OriginTrail"]["extra_credit_share"] = {"trac_staker_rewards_usd": 0.5895}`; build_workbook
  `_holder_value_views` credits that share of a declared payout and records the rest in `holder_value_other_usd`
  ("recorded, NOT credited"). `extra_why` says the split.
- `trac_pca_schedule_tokens` relabelled "PCA COMMITMENTS, MIXED" (no longer "issuer-funded"); it stays out of fees and
  revenue (the migrated part was a V8-era fee, not new V10 outside demand; the rest is related-party or issuer TRAC).
  `fetch/origintrail.PCA_WHAT` carries the new wording for future reads; the dump's existing rows keep the R36 source
  text until `python -m fetch.origintrail --refresh-flows` is run against the live chain (values unchanged).
- The staked leg (`locked_tokens`) is labelled "Staked + PCA commitments": the PCAs' committed TRAC sits in
  ConvictionStakingStorage beside the staking positions.
- UNIFORMITY no longer says "nothing is paid to stakers": it says stakers are paid and that the staker-yield series
  the ratio needs is not wired (still a done-check blocker - a real gap).
- Circulating stays 447,274,118 (CIRC_CAVEAT names CMC ~401M and the GitBook ~402M); unchanged.

## 8. Open

- The NeuroWeb-side sender of C and the Ethereum sender of E (needs a NeuroWeb explorer / an Ethereum log read).
- Base PCA #1-4 funding (needs Base logs before 2026-09-07).
- Reconcile A to the V8 Gnosis epoch pools at the snapshot (the V8 EpochStorage address on Gnosis).
- Whether the PCAs' current owners (#1-6 moved on 2026-07-05) are the publishers or Trace Labs wallets.
