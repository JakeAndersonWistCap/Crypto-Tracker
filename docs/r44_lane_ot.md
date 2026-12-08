# R44 lane OT: OriginTrail's revenue measured at the subscriptions (2026-12-08)

Jake's item D (2026-12-08), points 12, 13 and 14. OriginTrail is frozen. Its moves are declared below and listed in
full. Nothing is merged or pushed: the parent holds the merge until Jake has seen the moves.

Code: config block "ROUND 44 — LANE OT" at the end of `config.py`; `build_workbook._pca_subscription_views`;
`fetch/origintrail.py` (`pca_recognition`, `pca_accounts`, `refresh_flows`, `fee_and_pca`, `flow_rows`);
`tests/test_r44_origintrail_pca.py`. Laptop block: `docs/r44_laptop_block_ot.md`.

## 1. How revenue is now measured

**Fees, revenue and A2 customer revenue are one figure.** Per day it is:

- each conviction account's committed TRAC ÷ 360, over its 12 billing windows of 30 days from its creation;
- plus the direct publishing fees read that day;
- times that day's TRAC price.

The recognition runs to the second. An account's creation day carries only the part of the day after it was created.
The last day of its term carries only the part before it ends. Over its term an account recognises exactly its
committed TRAC.

**Why committed ÷ 360.** The contract books it so. Each mint transaction logs 13 per-epoch allowances: part of an epoch
at each end and 11 full epochs of 83,333.34 TRAC. They sum to the committed TRAC. That is the commitment spread evenly
by time. othub's "Network earnings" books the same: committed ÷ 360 a day. Our full-day figure equals othub's flat
block to 1e-6 TRAC (Gnosis 30,555.557860, Base 11,111.111295). On the creation days othub counts whole hours, so it
reads a little higher there (06-23: 19,329 against our 18,757).

**Price.** The day's `price_usd`. A day with no price has no value. It is never 0 and never carried.

**Direct fees.** These are the publishing fees outside the conviction transactions (`trac_publish_fees_tokens`). The
dump holds them from 2026-11-02. On a day without a direct-fee row the figure is the subscriptions alone. Its source
is marked PARTIAL with the words `[direct publishing fees not read]`. They are small: 31 TRAC over 90 days on othub
(R43). The laptop block fills 2026-09-07..11-01. 2026-09-05 and 09-06 stay labelled as unread.

**Holder revenue.** It is what reaches stakers: StakingV10 `RewardsClaimed`, Base and Gnosis. A claim is already net of
the node operator fee. The protocol treasury fee is dormant at 0%. The reward pool holds only the subscriptions'
schedule and the direct fees. Both are now customer revenue. So every claim is credited. The credited share was
0.00148% (R41). It is now 1.

**What was reversed.** The R36-R42c reading of the conviction TRAC as issuer-funded or related was removed wherever it
fed these cells. Each change cites Jake 2026-12-08 R44 D12:

- `HOLDER_VALUE["OriginTrail"]` credited share: 0.00148% to 1.
- `NOT_YET_SPLIT_PENDING["OriginTrail"]` removed. `REVENUE_SPLIT["OriginTrail"]` added: fees, revenue, holder revenue.
- `REVENUE_TIER["OriginTrail"]` now names the subscriptions route. The DefiLlama default it carried was wrong.
- `UNLOCK_LEG_PENDING["OriginTrail"]` now holds only the unlock leg. That is the R39 text: 52.7M TRAC outside
  CoinGecko's circulating, in wallets no list names. The R41 clause "staker rewards paid from the PCA schedule are
  supply" is gone.
- `CP_PENDING_TEXT` SUBSIDY COVER removed. The R36 declaration "no supply-side incentive (b)" is restored. R41 had
  dropped it.
- Labels updated: `trac_pca_schedule_tokens`, `trac_publish_fees_tokens`, `trac_staker_rewards_usd`,
  `PAYOUT_ABOVE_ONE`, `ZERO_NEW_SUPPLY`, `PERIOD_GROWTH_PENDING`, `SERIES_PENDING` holder value.
- `pca_r41` is marked superseded by `pca_r44`. The R37/R38 funding traces stay as the record.

**A declared handover.** `fees_usd` and `revenue_usd` change measuring point. The old point is
`origintrail_chain:trac_publish_fees_tokens*price`. The new one is `derived:pca_subscriptions+publish_fees`. Both are
declared in `series_handover`. The view forms every day of the series, so the two points never share a day.
`customer_revenue_usd` is declared too, from the guard's placeholder to the same point.

**The cell note.** Jake's text is in the route of the fees and revenue lines and in the revenue tier note, word for
word: "Subscriptions bought through Trace Labs for named clients; the client payments are off chain. 12-month terms from
June 2026; renewals due June 2027."

**Emissions.** Unchanged. TRAC mints nothing. `emissions_tokens` has no rows, as before.

## 2. The accounts

The register is `config.PROJECT_BY_NAME["OriginTrail"]["pca_r44"]`. Each row is the account's own creation event,
logged by PublishingConviction in the mint transaction that R37 (Gnosis) and R38 (Base) recorded. I read the 15
receipts keyless on 2026-12-08: `rpc.gnosischain.com` and `base.gateway.tenderly.co`. The event's topics are the account
id and the creator. Its data are the committed TRAC, the discount (7,500 bps), the created epoch (18) and the expiry
epoch (31). Node names are othub's labels; the node id is the chain's.

| Account | Node (othub) | Committed TRAC | Created (UTC) | Recognised a day (TRAC) |
|---|---|---:|---|---:|
| Gnosis 1 | Oliwav (63) | 1,000,000.040135 | 2026-06-22 23:25:50 | 2,777.777889 |
| Gnosis 2 | Anacreon (62) | 1,000,000.000000 | 2026-06-22 23:54:50 | 2,777.777778 |
| Gnosis 3 | Rhodia (65) | 1,000,000.000000 | 2026-06-23 00:33:40 | 2,777.777778 |
| Gnosis 4 | luna_lander (66) | 1,000,000.000000 | 2026-06-23 00:35:25 | 2,777.777778 |
| Gnosis 5 | Helicon (67) | 1,000,000.049513 | 2026-06-23 15:26:00 | 2,777.777915 |
| Gnosis 6 | Terminus (64) | 1,000,000.021789 | 2026-06-23 15:28:00 | 2,777.777838 |
| Gnosis 7 | Trace Labs Node 7 (71) | 1,000,000.000000 | 2026-06-23 17:19:25 | 2,777.777778 |
| Gnosis 8 | Decentralized Science (70) | 1,000,000.000000 | 2026-06-23 17:20:40 | 2,777.777778 |
| Gnosis 9 | cosmo_cluster (68) | 1,000,000.000000 | 2026-06-23 17:22:05 | 2,777.777778 |
| Gnosis 10 | saturn_station (69) | 1,000,000.000000 | 2026-06-23 17:23:45 | 2,777.777778 |
| Gnosis 11 | Cinna (72) | 1,000,000.718330 | 2026-06-27 13:06:15 | 2,777.779773 |
| Base 1 | DMaaST (61) | 1,000,000.056165 | 2026-06-23 15:30:21 | 2,777.777934 |
| Base 2 | EG - Luigi (63) | 1,000,000.009996 | 2026-06-23 15:31:51 | 2,777.777806 |
| Base 3 | umanitek (62) | 1,000,000.000000 | 2026-06-23 17:25:25 | 2,777.777778 |
| Base 4 | SBB (60) | 1,000,000.000000 | 2026-06-27 10:25:39 | 2,777.777778 |
| **All 15** | | **15,000,000.895928** | 2026-06-22..27 | **41,666.669155** |

- Gnosis 11,000,000.829767 (30,555.557860 a day). Base 4,000,000.066161 (11,111.111295 a day).
- The terms end 360 days after each creation, 2027-06-17..22. The first full day of all 15 is 2026-06-28.

### The check on Jake's figures

- **15,000,001.9 TRAC.** The accounts commit 15,000,000.895928 TRAC. That equals othub's total to 1e-6. Jake's
  15,000,001.90 is the sum of the R37/R38 funding traces in config. They are 1.004 TRAC higher: Gnosis traces
  11,000,000.93 against 11,000,000.83 committed, Base 4,000,000.97 against 4,000,000.07. The largest single gap is
  Base 3: traced 1,000,000.90, committed 1,000,000.00. The recognition uses the committed TRAC. The difference is
  0.003 TRAC a day.
- **About 41,667 TRAC a day.** It is 41,666.669 a day on every full day. Over 12 windows of 30 days that is the
  committed total.
- **About 16% of the ~95M staked.** 41,666.67 x 365 = 15.21M TRAC a year. Against the stake on 2026-09-04,
  95,281,764 TRAC, that is 15.96%. Note that the 15M committed sits inside that stake read: ConvictionStakingStorage
  holds the accounts' TRAC beside the positions.
- **The contract's own schedule.** The pool is paid on a different, back-loaded schedule (`trac_pca_schedule_tokens`).
  Gnosis's settlements scheduled 10,999,942.81 TRAC. Base's four settlements, read keyless here through the reader's own
  functions over blocks 48,382,900..48,383,400, scheduled 3,999,957.71 TRAC over epochs 19-42. That is 4,116.75 a day
  in epoch 23. othub reads 4,117.66.

### New accounts and top-ups

- **A new account.** The daily read scans PublishingConviction's logs already. It now picks out the creation event
  (`pca_accounts`). An account that is not in the register is named on the Run Log: `NEW CONVICTION ACCOUNT <chain> #<id>
  ... not in config OriginTrail.pca_r44`. It is not recognised in revenue until it is added to the register. Adding it is
  one line. Automatic recognition would need the reader to store an account series. That would be a new series, so I did
  not build it.
- **A top-up.** Not built. No account has been topped up: othub's top-up sum is 0 on all 15, and so is R36's read. The
  top-up event is not identified. The contract's ABI is not in the repo, and the event has never been logged. Building a
  decoder for it would be a guess. It needs the ABI or a first top-up on chain.
- **Base's schedule.** The daily keyless read cannot reach Base's settlements. They were on 2026-07-09, before the
  keyless horizon. `refresh_flows` now reads Base's settlements from block 48,380,000 on the keyed endpoint. This
  extends the existing PCA scan to Base the way it covers Gnosis. The recognition itself does not use the schedule.

## 3. The moved cells

One build of the dumps, as `project_freeze.py --compare all` makes it. The build's as-of is 2026-10-13. Q0 is the 90
days to it. In Q0 the subscriptions cover all 90 days. The direct fees cover none: the dump holds them from 2026-11-02.
The staker claims cover none: the dump holds them from 2026-11-02 too.

**64 cells move, all OriginTrail. Every other frozen project reads 0.**

### The cells Jake named

| Cell | Before | After |
|---|---|---|
| Master: Fees Q0 ($) | n/a — COVERS 0 OF 30 DAYS | **1,224,519.44** |
| Master: Revenue Q0 ($) | n/a — COVERS 0 OF 30 DAYS | **1,224,519.44** |
| CP: FEES Q0 ($), S13 line 1 | n/a — BLOCKED: not split | **1,224,519.44** |
| CP: REVENUE Q0 ($), S13 line 2 | n/a — BLOCKED: not split | **1,224,519.44** |
| CP: HOLDER REVENUE Q0 ($), S13 line 3 | n/a — BLOCKED: not split | n/a — no value in this window, COVERS 0 OF 30 DAYS (claims held from 2026-11-02) |
| CP: HOLDER SHARE (S13) | n/a — BLOCKED: not split | BLOCKED — unequal coverage: holder revenue 0 days, revenue 90 days |
| CP: Payout ratio, gross | BLOCKED — holder value 0 days, fees 0 days | BLOCKED — holder value 0 days, fees 90 days |
| CP: Payout ratio, net basis | BLOCKED — holder value 0 days, revenue 0 days | BLOCKED — holder value 0 days, revenue 90 days |
| CP: HOLDER VALUE YIELD | BLOCKED — holder value covers 0 days | unchanged |
| CP: NET HOLDER YIELD | n/a — BLOCKED 2027-01-31: dilution not measured (PCA-paid rewards are supply, and the unlock leg) | n/a — BLOCKED 2027-01-31: the unlock leg only; "the staker rewards are no longer read as supply" |
| A2: CUSTOMER REVENUE PER TOKEN EMITTED, key ratio | n/a — customer_revenue_usd: gap, EMPTY STUB | n/a — emissions_tokens (q0): no rows stored |
| A2: Rev ÷ emission at Q1 | n/a — customer_revenue_usd (q1): gap | BLOCKED — unequal coverage: customer revenue 24 days, emissions 90 days |
| A2: Rev ÷ emission at Q2 | n/a — customer_revenue_usd (q2): gap | BLOCKED — unequal coverage: customer revenue 0 days, emissions 90 days |
| A2: Rev ÷ emission at Q3 | n/a — customer_revenue_usd (q3): gap | BLOCKED — unequal coverage: customer revenue 0 days, emissions 90 days |
| A2: Customer revenue Q0 ($) | n/a — gap, EMPTY STUB | **1,224,519.44** |
| Reader A2: $ per token emitted, −1 / −2 / −3 qtrs | n/a | blocked |
| Reader Summary: Archetype key | n/a | unchanged (n/a) |

- Q0 is 3,750,000.2 TRAC of subscriptions at an average of $0.32654. Annualised the reader shows $4,966,107.
- **The A2 key.** TRAC emits nothing, so revenue per token emitted divides by zero. It reads n/a either way. Only its
  reason moves, from the missing revenue to the missing emissions. OriginTrail's Summary key is net holder yield
  (ZERO_NEW_SUPPLY), and that stays n/a: the unlock leg is still not measured.
- **Holder revenue, payout and holder value yield** stay blocked at this build. The claims in the dump start on
  2026-11-02, after Q0. They form once a dump covers Q0 with claims.

### Every other moved cell

| Cell | Before | After |
|---|---|---|
| A2: Customer revenue Δ30d | n/a — gap | 0.194660592 |
| A2: Customer revenue Δ3m | n/a — gap | BLOCKED — Q0 90 days, Q1 24 days |
| A2: Customer revenue Δ6m | n/a — gap | BLOCKED — Q0 90 days, Q2 0 days |
| A2: Customer revenue Δ9m | n/a — gap | BLOCKED — Q0 90 days, Q3 0 days |
| A2: Customer share of supplier earnings | n/a — customer_revenue_usd: gap | n/a — emissions_tokens (q0): no rows stored |
| A2: Revenue per supply unit Q0 | n/a — customer_revenue_usd: gap | n/a — supply_units: gap |
| A2: Supplier earnings from customers ($) | n/a — gap | 1,224,519.44 |
| A2: Trend — a2_customer_revenue | – · 4Q n/a · QoQ n/a | the same + " — Q-1 is part-held" |
| A2: Trend — a2_rev_per_token | – · 4Q n/a · QoQ n/a | the same + " — Q-1 is part-held" |
| CP: DILUTION, % of market cap | n/a — BLOCKED: PCA-paid rewards are supply + unlock leg | n/a — BLOCKED: unlock leg only |
| CP: NET FLOAT PRESSURE | n/a — BLOCKED: as dilution | n/a — BLOCKED: unlock leg only |
| CP: Unlocks Q0 (tokens) | n/a — BLOCKED: as dilution | n/a — BLOCKED: unlock leg only |
| CP: SUBSIDY COVER | n/a — BLOCKED: PCA-paid rewards are supply, no category | n/a — no supply-side incentive (b) series on file |
| CP: Subsidy cover incl. demand-side | as SUBSIDY COVER | as SUBSIDY COVER |
| CP: LEAKAGE (ii) | as SUBSIDY COVER | as SUBSIDY COVER |
| CP: Supplier payout, fees only | BLOCKED — fees 0 days | 0.0 |
| CP: Supplier payout per $ of fees | BLOCKED — fees 0 days | 0.0 |
| CP: Holder value funding by period | R41 text: credited 0.00148% | R44 text: every claim credited, with Jake's note |
| Master: Fees ÷ FDV (annualised) | n/a — NEEDS HISTORY | 0.0458230719 |
| Master: Fees ÷ issuance | BLOCKED — fees 0 days | n/a — a ratio over zero (issuance is 0) |
| Master: Fees Δ30d | BLOCKED — 0 days | 0.194660592 |
| Master: Fees Δ3m / Δ6m / Δ9m | BLOCKED — 0 days each side | BLOCKED — Q0 90 days; Q1 24, Q2 0, Q3 0 days |
| Master: Implied buyback Q0 | n/a — NEEDS HISTORY | n/a — no share of revenue to buyback documented |
| Master: Buyback % of supply | n/a — NEEDS HISTORY | n/a — no share of revenue to buyback documented |
| Master: Trend — fees_q0, revenue_q0, fees_fdv, fees_issuance, implied_buyback, buyback_of_supply (6) | – · 4Q n/a · QoQ n/a | the same + " — Q-1 is part-held" |
| Reader A2: Customer revenue, 90 days | n/a | 1,224,519.44 |
| Reader A2: Supplier earnings: customers | n/a | 1,224,519.44 |
| Reader A2: Free float ÷ ARR (x) | n/a | 15.3547447 |
| Reader Business: Fees, last 90 days | n/a | 1,224,519.44 |
| Reader Business: Protocol revenue, last 90 days | n/a | 1,224,519.44 |
| Reader Business: Protocol revenue, annualised | n/a | 4,966,106.62 |
| Reader Business: Revenue change, 30d vs prior 30d | n/a | 0.194660592 |
| Reader Business: Holder share (S13) | n/a | blocked |
| Reader Comparison: Fees (S13), 90 days | n/a | 1,224,519.44 |
| Reader Comparison: Revenue (S13), 90 days | n/a | 1,224,519.44 |
| Reader Comparison: Fees ÷ FDV, a year | n/a | 0.0458230719 |
| Reader Comparison: Revenue ÷ market cap, a year | n/a | 0.0512248195 |
| Reader Comparison: Holder share (S13) | n/a | blocked |
| Reader Summary: Protocol revenue, annualised | n/a | 4,966,106.62 |
| Reader Summary: Confidence (share green) | 1.0 | 0.8 |

- The +19.5% 30-day change is the price, not the accounts. The subscriptions are flat at 41,666.67 TRAC a day.
- Confidence (share green) falls from 1.0 to 0.8. I did not trace which cells it counts. The likely cause is the new
  numbers built on days marked PARTIAL (the direct fees not read). That is inferred, not checked.
- The declarations are in config, `_R44OT_MOVES`, why "Jake 2026-12-08 R44 D14". `project_freeze.py --compare all`
  then reads 0 undeclared for every frozen project.

## 4. Item 13: the laptop block

`docs/r44_laptop_block_ot.md`. It runs the existing `python -m fetch.origintrail --refresh-flows --dump <path>` on a copy
of OriginTrail's dump. There is no new flag. Three things changed inside `refresh_flows`, with no new option:

- It asks each chain through `archive_urls`: the keyed Base endpoint first (`BASE_RPC_URL`, else the Alchemy key's Base
  URL), every Alchemy request counted. The CLI now loads `.env` for that, as `trac_base_pca_trace.py` does.
- Its fee rows start at the first day every chain reads (Base's block 51,000,000, 2026-09-07). Before, they started at
  the dump's first stored fee row (2026-11-02), so the read could not fill the gap.
- It reads Base's PCA settlements from block 48,380,000.

The copy is `fixtures\r44_ot_flows_refresh.json`. No build reads it. 2026-09-05 and 09-06 stay unread and labelled.

**Not tested here.** There is no `.env` in this container. Alchemy's log-range limit on Base was not tested: the read
asks 50,000 blocks a call. If Alchemy refuses that, the block says to stop and paste.

## 5. Tests and checks

- `tests/test_r44_origintrail_pca.py`: 8 offline tests. They cover the register against R37/R38, the recognition (full
  day, partial days, the term's sum and ends), the creation-event decode, the Base PCA scan before the fee window, the
  PCA label, the config treatment and the view (a day with no price, a day with no direct fees).
- The OriginTrail tests in `test_r42_origintrail_stake.py` and `test_adapters.py` pass. The other test files that touch
  OriginTrail are listed in the lane report.
- `project_freeze.py --compare all`: OriginTrail 64 moves, all declared. The other 19 frozen projects read 0.

## 6. Points for Jake

- **Node names.** Only three of the 15 accounts sit behind the client-named nodes (SBB, DMaaST, umanitek). othub names
  one Gnosis account's node "Trace Labs Node 7". The other eleven carry neutral names.
- **The node operator fee is not read.** Holder revenue uses the claims, which already net it. A holder line on the
  recognition basis (recognised x (1 − operator fee)) would need the fee per node. No stored read has it (R24).
- **Holder revenue lags revenue.** The contract pays the pool on a back-loaded schedule. Gnosis epoch 19 received 36,183
  TRAC; epoch 31 will receive 880,495. Claims land in lumps. So the payout ratio will read well below 1 in 2026 and above
  1 in mid-2027.
- **Renewals.** The terms end 2027-06-17..22. From then revenue falls to the direct fees unless the accounts renew. A
  renewal is a new account or a top-up. The first is named on the Run Log; the second is not built.
