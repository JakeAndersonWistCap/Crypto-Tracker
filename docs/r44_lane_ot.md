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
word (R44 D12; replaced in § 8, item 3): "Subscriptions bought through Trace Labs for named clients; the client payments are off chain. 12-month terms from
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
- Confidence (share green) falls from 1.0 to 0.8. Section 7 traces it.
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

## 7. Follow-up: confidence 1.0 -> 0.8, and the owed compare

**Which number turned non-green.** The Summary row now holds five numbers: market cap, FDV, protocol revenue
annualised, and the two net supply change cells. Before, it held four, all green. The new number, protocol revenue
annualised, reads Master's Revenue Q0. That cell is filled lavender, "FLAGGED — flagged in the Review Queue". So 4 of
5 numbers are green: 0.8. The PARTIAL days play no part. Master's Fees Q0 carries the same flag.

**Why it is flagged.** OriginTrail's dump holds open Review Queue rows on `fees_usd` and `revenue_usd`. They are
`change_threshold` and `level_break` flags from the daily runs of 2026-12-02..12-04. The direct fees fell from about
$0.05 a day to $0.00 on 12-01..12-03. The build flags any series that holds an open review row (keyed by project and
metric). Before R44 the two cells read n/a, so no number carried the flag.

**Correct, not a bug.** The flags are real open rows on a component of the new series, the direct fees. They are not
answered. Clearing them needs a decision in `config.REVIEW_ANSWERED`, which is Jake's call. On the evidence, ACCEPT
fits: othub's direct fees on those days are 0 too (R43: our stored days equal othub less its flat block to 1.4e-10).
Nothing was changed. No further cell moves.

**The owed compare.** The full `python project_freeze.py --compare all` on d0b9cbf was killed for memory (exit 137)
while the cells were being read. Other lanes' test runs were holding the machine's memory. I then built the
workbooks once from d0b9cbf (`project_freeze._build`) and ran `project_freeze.cells` and `report` on that build, for
all 20 frozen projects. The result is below.

- Result on d0b9cbf: all 20 frozen projects read 0 undeclared. OriginTrail's 64 moves are declared; the other 19
  projects read 0 moves.

## 8. The follow-up (Jake 2026-12-08: the merge approved on these changes)

### Item 1: holder revenue is the pool inflow less the operator fee

- **What it is now.** It is what the subscriptions pay into the staking pool, less the operator fee, times the day's
  price. The pool inflow is the stored schedule `trac_pca_schedule_tokens`: each settlement's TokensAddedToEpochRange
  spread over its epochs, each epoch over its 30 days. The fee is each account's primary node's operator fee on that
  day. The view is `trac_pca_staker_share_usd` in `build_workbook._pca_subscription_views`. `HOLDER_VALUE` credits it
  in full. Before, holder revenue was the staker claims.
- **The operator fee.** It is read from ProfileStorage, the contract the node names come from. The read uses
  `getOperatorFeesLength` and `getOperatorFeeByIndex` per node, the whole fee history with its effective dates.
  `fetch/origintrail.py` has `operator_fees`, `fee_at` and `node_name`. ProfileStorage joins the Hub-resolved
  contracts on both chains. These are the same Hub lookup and `eth_call` the reader already makes for
  ParametersStorage. It is not a new method.
- **What the chain says.** I read the fees keyless on 2026-12-08. ProfileStorage is at 0x98b045da…75ef on both chains,
  version 10.0.4. Each of the 15 primary nodes has one fee entry: 0%, effective when its profile was created
  (2026-06-22..23), before its account. The fee histories are in the register (`pca_r44.accounts[*].operator_fees`).
- **Unknown fees.** A fee that is unread, or not yet in force on a day, leaves that day unknown. It is never read as 0.
- **A limit, stated.** The pool pays every node by its score, not only the account's own node. I applied each
  account's primary node fee, as Jake asked. That fee is the subscriptions' own nodes' fee, not a network average. It
  matters only once a primary node sets a fee above 0.
- **Base.** Where a schedule row lacks Base, the holder row is marked PARTIAL with `[base PCA schedule not read:
  Gnosis only]`. The dump's rows lack Base until the laptop block runs.
- **The handover.** The input to holder value moves from the claims (`origintrail_chain:trac_staker_rewards_tokens*price`)
  to `derived:pca_schedule_less_operator_fee`. It is declared in `series_handover["holder_value_revenue_usd"]`. The view's
  own basis, `derived:holder_value`, does not change.

**At the 2026-10-13 as-of these four cells do not get a number yet.** The dump's schedule rows start on 2026-11-02,
like its claims. So holder value covers 0 days of Q0. The laptop block now writes the schedule from its first day,
2026-07-08, on both chains (`refresh_flows`, `pca_day0`). After it, Q0 holds the schedule on all 90 days.

| Cell (as-of 2026-10-13) | Before (d0b9cbf) | After (this build) | After the laptop fill (computed here) |
|---|---|---|---|
| HOLDER REVENUE Q0 (S13) | n/a, covers 0 of 30 days | unchanged | about $188,439 |
| Payout ratio, gross | blocked: holder value 0 days | unchanged | about 0.154 |
| Payout ratio, net basis | blocked: holder value 0 days | unchanged | about 0.154 |
| HOLDER VALUE YIELD | blocked: holder value 0 days | unchanged | about 0.52% a year |
| NET HOLDER YIELD | n/a, BLOCKED: the unlock leg | unchanged | stays blocked: the unlock leg |

- How the last column was computed: I read the 15 settlement transactions keyless, through the reader's own functions
  (Gnosis 10,999,942.81 TRAC scheduled, Base 3,999,957.71). That gives 541,505 TRAC over Q0. I priced it with the
  dump's prices and applied a 0% fee.
- The yield uses Q0's average market cap from the dump, $146.05M. The build may average a different market-cap basis,
  so read it as approximate.
- On 2026-11-15 this schedule gives 15,507.43 TRAC. The stored Gnosis part is 11,390.68 to the cent.
- Only `Holder value funding by period` changes its text at this build.

### Item 2: the A2 key reads "no emissions" and ranks first

- I looked for existing zero-emission handling first. A3's "no new supply" code ranks first through
  `reader.key_number`. Its key value is `NO_NEW_SUPPLY_KEY`, which sorts above every number. I reused that route.
- For OriginTrail, `config.A2_NO_EMISSIONS` now makes every A2 key cell read `no emissions` where customer revenue is
  held and above 0. Those cells are the key ratio, the "Customer revenue ÷ emissions value" rank key and the
  Rev ÷ emission quarters. Where revenue is not held, the coverage guard blocks with its reason.
- The reader maps `no emissions` to the same first-place key. For A2 this overrides the R24 route, which showed net
  holder yield as OriginTrail's key.
- Q1 reads `no emissions` too. Its revenue covers 24 days of 90, enough for the guard's minimum. Q2 and Q3 have no
  revenue: they stay blocked.

| OriginTrail cell | Before | After |
|---|---|---|
| A2: CUSTOMER REVENUE PER TOKEN EMITTED, key ratio | n/a, revenue gap | no emissions |
| A2: Customer revenue ÷ emissions value (x) | (empty) | no emissions |
| A2: Rev ÷ emission at Q1 | n/a, revenue gap | no emissions |
| A2: Rev ÷ emission at Q2 / Q3 | n/a, revenue gap | BLOCKED: customer revenue covers 0 days |
| A2: Trend a2_rev_vs_emissions_value | n/a, no trajectory row | – · 4Q n/a · QoQ n/a — Q-1 is part-held |
| Reader A2: Network economics: rev ÷ emissions | n/a | no emissions |
| Reader A2: Revenue ÷ emissions (x), latest | n/a | no emissions |
| Reader A2: Revenue per token emitted ($) | n/a | no emissions |
| Reader A2: $ per token emitted, latest / −1 qtr | n/a | no emissions |
| Reader A2: $ per token emitted, −2 / −3 qtrs | blocked (since R44) | unchanged |
| Reader A2: Rank in A2 | unranked | 1 |
| Reader Summary: Archetype key | n/a | no emissions |
| Reader Summary: Rank in archetype | unranked | 1 |

**Other frozen projects: six cells move, all rank cells.** Every A2 project with a finite key drops one place. They
are declared with the why "Jake 2026-12-08 R44 D-follow-up 2".

| Project | Reader A2: Rank in A2 | Reader Summary: Rank in archetype |
|---|---|---|
| Aethir | 1 -> 2 | 1 -> 2 |
| Chainlink | 2 -> 3 | 2 -> 3 |
| GEODNET | 3 -> 4 | 3 -> 4 |

**Leaderboard and Highlights.** No code changed. Their output changes because they read Summary's ranks.
- Leaderboard: the A2 group now reads OriginTrail 1, Aethir 2, Chainlink 3, GEODNET 4. Before it read Aethir 1,
  Chainlink 2, GEODNET 3, OriginTrail unranked. The rows after that point one Summary row later, for example Bittensor
  to Summary row 20.
- Highlights: OriginTrail leaves the "no measured key" list, which is one row shorter (76 to 75 rows). The other rows
  of that list point one Summary row later.

### Item 3: the cell note

It is replaced everywhere `_R44OT_NOTE` is read: the revenue tier note, the fees, revenue and holder-revenue routes,
the holder value text and the register. The new text is: "Subscriptions bought through Trace Labs; 3 of the 15 accounts
sit behind client-named nodes (SBB, DMaaST, umanitek). Client payments are off chain. 12-month terms from June 2026;
renewals due June 2027." Notes are comments, not frozen values. The one frozen cell that quotes the note, `Holder value
funding by period`, is declared in item 1's moves.

### Item 4: a new account is ACTION NEEDED in the daily summary

- The daily read finds an account the register lacks from its creation event. It reads the primary node from
  PublishingConviction's node event in the same transaction, and the node's name from ProfileStorage.
- It logs a WARN: `ACTION NEEDED — NEW CONVICTION ACCOUNT: <node name>, <chain> account #<id>, <committed> TRAC
  committed, created <date> UTC (tx …) — not in config OriginTrail.pca_r44 ...`. Before, it was a Run Log skip.
- `daily_summary.py` already lists every log line holding "ACTION NEEDED" under section 3. It needed no change.
- Tests: `test_new_account_is_action_needed_in_the_daily_summary`, `test_pca_accounts_reads_the_primary_node`.

### Item 5: confidence 1.0 -> 0.8

This is section 7. Summary counts five numbers on OriginTrail's row now. Protocol revenue annualised is the new fifth.
It reads Master's Revenue Q0, which is FLAGGED: the dump holds open Review Queue rows on `fees_usd` and `revenue_usd`
(change_threshold and level_break, 2026-12-01..12-03: the direct fees fell from about $0.05 a day to 0). It is not a
bug. An ACCEPT in `config.REVIEW_ANSWERED` would clear it, and that is Jake's call. The follow-up does not change it:
the key now reads the code `no emissions`, which is not counted as a number.

### The laptop block

`docs/r44_laptop_block_ot.md` still fits the merged code. One change: W1 now prints `schedule rows from 2026-07-08`,
and R2's schedule line starts on 2026-07-08 instead of 2026-09-07. The schedule rows start before the fee rows, so
holder revenue covers Q0 after the fill.

## 9. The laptop fix (Jake 2026-12-08: the block stopped at W1)

**What stopped it.** `refresh_flows` asked Base for 50,000 blocks of logs a call. Every Base endpoint refused:
- Alchemy answered HTTP 400.
- publicnode answered 403.
- mainnet.base.org answered 429.
- tenderly answered "maximum 1000 blocks".
- nodies answered "maximum allowed is 50 blocks".
- blastapi answered HTTP 400.

Nothing was written.

**Each endpoint's log range is now learned from its answer** (`fetch/origintrail.py`: `log_range_verdict`,
`Rpc._logs_chunk`):
- A stated maximum becomes that endpoint's step. Three forms are read: "maximum 1000 blocks", "maximum allowed is 50
  blocks", and Alchemy's "up to a 10 block range".
- A bare HTTP 400 halves the step, down to 10 blocks. At 10 the endpoint is passed over.
- A 403, a 429 or any other refusal moves to the next endpoint. A refuser is asked last from then on.
- The widest endpoint serves first.
- HTTP errors now carry the start of the provider's body, where a limit is usually stated. Nothing after `/v2/` is kept.
- A range no endpoint serves raises. The read then stores nothing for it, never a 0 or a carried value.
- This applies to every log scan of the reader, the daily read included.

**Item 1: Base's conviction settlements.**
- `refresh_flows` now reads only the settlement windows declared in config (`pca_settlement_blocks`): Gnosis
  47,105,800..47,106,000 and Base 48,382,900..48,383,400.
- It rewrites only the schedule rows, from the schedule's first day (2026-07-08) to the dump's as-of. Every other row
  is kept.
- I ran it keyless here on a copy of the dump. Base's 500-block window is inside every stated cap, so the line
  reads `log range used as asked`. The read does not print which keyless host served it.
  - It found 4 Base and 11 Gnosis settlements, scheduling 3,999,957.71 and 10,999,942.81 TRAC.
  - It wrote 150 schedule rows. 2026-11-15 reads 15,507.43. Q0 holds 541,505.48 TRAC.
  - Every other row was unchanged.
- A settlement outside the windows is not read. That would be a new account or a top-up. The daily read names a new
  account as ACTION NEEDED.

**Item 2: the direct fees of 2026-09-07..11-01 stay unread.**
- Base over those days is about 2.4M blocks.
- The keyed route is Alchemy, and its free plan allows 10 blocks a call: about 476,000 calls.
- We hold no explorer logs key for Base. Tenderly is keyless, and Jake asked for a keyed source.
- So the days keep their `[direct publishing fees not read]` label. They are about 25 TRAC, about $10.

**Tests** (`tests/test_r44_origintrail_pca.py`):
- each endpoint's fixture error text is classified as on Jake's run;
- a scan over the six stand-in endpoints reads every block once, on the widest endpoint that serves;
- a stated Alchemy free-plan range is used at that range;
- a bare 400 halves down to what the endpoint accepts;
- no endpoint serving raises, with no key or `/v2/` in the error;
- `refresh_flows` rewrites the schedule only.

**The laptop block** (`docs/r44_laptop_block_ot.md`) is rewritten for the second run.
- W0 deletes the first run's leftover copy, `fixtures\r44_ot_flows_refresh.json`. It is a plain copy that was never
  written to.
- W1 makes a fresh copy and runs the read on it.
- The copy is never committed. The next lane moves the schedule rows into the dump and declares the moves.

## 10. Lane OT4 (Jake 2026-12-08, items 1 and 3)

Code and data: config block "ROUND 44 — LANE OT4" at the end of `config.py`; `build_workbook._pca_subscription_views`
(the published note); `fixtures/real_origintrail.json` (the schedule rows); `fixtures/r44_ot_direct_fees.json` (the
append file); `docs/r44_ot4_othub_read.json` (othub's day figures). Laptop block: `docs/r44_laptop_block_ot_fees.md`.

### Item 1: the schedule rows are in the dump

Jake's uploaded copy of `fixtures\r44_ot_flows_refresh.json` was not reachable here. So I ran the same route again on
2026-12-08: `python -m fetch.origintrail --refresh-flows --dump <a copy of fixtures/real_origintrail.json>`, keyless.
There is no `.env` here, so Base was read through the keyless list, not Alchemy. The windows are small, so every
endpoint served them as asked.

Every figure matched Jake's R2 exactly:

| Check | Jake's R2 | Here |
|---|---|---|
| Schedule rows | 150, 2026-07-08..12-04 | 150, 2026-07-08..12-04 |
| 2026-11-15 | 15,507.43 | 15,507.43 |
| Q0 2026-07-16..10-13 | 541,505.48 TRAC | 541,505.48 TRAC |
| PARTIAL | False | False |
| Base settlements | 4, 3,999,957.71 TRAC | 4, 3,999,957.71 TRAC |
| Gnosis settlements | 11, 10,999,942.81 TRAC | 11, 10,999,942.81 TRAC |
| Other rows | 3,170, fingerprint 6877690cb8dc | 3,170, fingerprint 6877690cb8dc |

The 150 rows replace the dump's 32 Gnosis-only PARTIAL rows. Every other row is byte for byte as before, in the same
order. The review, run log and gap tables are unchanged. The meta changes in two places, both written by
`refresh_flows`: `counts.metrics` is 3,320, and `r36_flows_refreshed_at` records the run. The file keeps its own
encoding: `refresh_flows` writes non-ASCII characters escaped, so I wrote its payload back in the file's existing format.

### Does the daily run write the schedule rows? No

The daily read (`OriginTrailChain._flows`) writes `trac_pca_schedule_tokens` for the days of its own window only, about
the last 30 days. It reads Gnosis's settlements every day, because Gnosis keeps its `pca_from_block` 46,800,000. Base's
`pca_from_block` was removed in R40, because Base's keyless endpoints serve about a month of logs. So each daily row is
Gnosis only and marked PARTIAL `[base PCA settlements before the read window not read ...]`. The dump's 32 rows show
this: 2026-11-15 read 11,390.68, Gnosis alone.

So the 150 schedule rows go into the laptop block (W2). One consequence for Jake: the daily run upserts its window's
days. From the next daily run, the last 30 days of the schedule read Gnosis only again, marked PARTIAL. Days before the
window keep the full rows. I did not change the reader: that was not asked, and it would need a stored Base schedule
or a keyed read every day.

### Item 3: othub's figures, reconciled

**robots.txt.** `othub.io/robots.txt` serves the Metabase HTML shell. It has no robots rules, as R42b found. So
nothing disallows the path.

**The URL.** `GET https://othub.io/api/public/dashboard/b933de89-fc08-4dc5-824f-d53e8c8f94c3/dashcard/199/card/39`, with
`parameters` set to the dashboard's own filters: time grouping `1102c80c` = `day` and date `c5c625a8` =
`2026-07-01~2026-12-07`. User-Agent `token-metrics-check/1.0`. Without the parameters the card groups by month. The
read covers 07-01..12-07 for Base, Gnosis and Neuro, every day. Neuro is 0 on every day. The figures are kept in
`docs/r44_ot4_othub_read.json`, as R42b kept its read: day, chain and totalTracSpent, verbatim.

**The direct fee** is othub's day figure less the flat block: 11,111.111294891 TRAC on Base and 30,555.557860465 on
Gnosis. On a day with no direct fee the difference is about 1e-10 TRAC, which is the dashboard's float noise. I rounded
each day to 1e-9 TRAC, the flat block's own precision. No day is negative.

Every figure of Jake's reconciliation reproduced to six decimals:

| Check | Jake | Here |
|---|---|---|
| Base 2026-09-05..12-03 | 31.026341 | 31.026341 |
| The 32 stored days | 5.462081 | 5.462081 (largest day gap to our stored read 4.7e-11 TRAC) |
| 2026-09-05 Base / 09-06 Base | 0.231300 / 0 | 0.231300 / 0 |
| Gnosis 09-05, 09-06 | 0 | 0 |
| Base 2026-07-16..09-04 | 247.225779 on 40 of 51 days | 247.225779 on 40 of 51 days |
| Base 07-20 / 08-17 | 107.16 / 118.35 | 107.16 / 118.35 |
| Gnosis 2026-07-16..09-04 | 34.909068 (07-17 0.026, 08-05 34.883) | 34.909068 (07-17 0.026022656, 08-05 34.883045312) |
| Q0 Base / Gnosis | 253.982529 / 34.909068 | 253.982529 / 34.909068 |
| July, against R42b's monthly read | equal | Base 344,574.461188 and Gnosis 947,230.011505, equal |
| August, against R42b's monthly read | equal | Base 344,579.645479 and Gnosis 947,257.176720, equal |

### Item 3b: Gnosis on chain agrees with othub

I read Gnosis with the reader's own functions (`Rpc`, `Clock`, `pca_txs`, `fee_split`) on `rpc.gnosischain.com`, keyless,
as R43 did. The blocks are 47,223,452 (2026-07-16 00:00:00 UTC) to 49,062,479 (2026-11-01 23:59:55 UTC). 62,832
conviction transactions were left out. The direct fees are 0.026022656 TRAC on 07-17 and 34.883045312 on 08-05, and
nothing on any other day. othub less its block gives the same two days to 1e-9. No day disagrees.

### Item 3a and 3c: the fill

- **The rows.** For each day 2026-07-16..11-01, 109 days: `trac_publish_fees_tokens` = Base from othub plus Gnosis on
  chain. `fees_usd` and `revenue_usd` = that x the day's DefiLlama price (`llama_prices`). That is the route of the
  stored days: it reproduces their 32 stored `fees_usd` rows exactly. Every day has a price. The fill is 307.699107
  TRAC and $89.98.
- **The label.** The source is `othub:published[Base: othub's published day figure ... a published figure (othub) ...][Gnosis:
  on chain ...]`. That is its own measuring point, `othub:published`. It is declared as a handover in `series_handover`:
  `othub:published`, then the chain read. The `fees_usd` and `revenue_usd` handovers gain the point
  `othub:published*price` first.
- **The cell notes.** The fees and revenue routes now say: "Base's direct fees on 2026-07-16..11-01 are othub's
  published figure (othub: its day figure less the flat conviction block); Gnosis's were read on chain". The view also
  adds a note to each filled day's source.
- **The dump route.** The rows reach the frozen dump through an append file, `fixtures/r44_ot_direct_fees.json`, as the
  R42d fee legs did. The dump already holds the three series, so the file is a declared replacement
  (`FIXTURE_APPEND_REPLACES`). It carries the dump's 32 stored rows of each series verbatim, so no stored day changes.
  The loader reports `dump_days_now_unknown: 0` for each.

### The moves: 38 OriginTrail cells, every other frozen project 0

Items 1 and 3 move together in one build. Item 1 forms the holder line for Q0. Item 3 adds $82.50 of direct fees to Q0.

| Cell | Before | After |
|---|---|---|
| Master, CP, A2: Fees Q0, Revenue Q0, Customer revenue Q0, Supplier earnings (and the reader's 90-day copies) | 1,224,519.44 | 1,224,601.94 |
| Reader: Protocol revenue, annualised (Business, Summary) | 4,966,106.62 | 4,966,441.19 |
| Master: Fees Δ30d; A2: Customer revenue Δ30d; reader: Revenue change, 30d | 0.194660592 | 0.194559633 |
| Master: Fees ÷ FDV; reader: Fees ÷ FDV, a year | 0.0458230719 | 0.0458261591 |
| Reader: Revenue ÷ market cap, a year | 0.0512248195 | 0.0512282706 |
| Reader A2: Free float ÷ ARR (x) | 15.3547447 | 15.3537103 |
| CP: HOLDER REVENUE Q0; reader: Holder revenue (S13), 90 days | n/a, covers 0 of 30 days | 188,439.169 |
| CP: HOLDER SHARE (S13); reader: Holder share | blocked: unequal coverage | 0.153877895 |
| CP: Payout ratio, gross and net basis; reader: Payout ratio (Comparison, Summary) | blocked: holder value 0 days | 0.153877895 |
| CP: HOLDER VALUE YIELD; reader: Holder value yield (Comparison, Summary) | blocked: holder value 0 days | 0.00523254987 |
| CP: Leakage (i) | n/a, needs history | MISSING E: needs issuer wallet list (the R37/R38 traces are not one) |
| CP: Spread over the T-bill, holder value yield | n/a, needs history | n/a: tbill_3m_yield has no rows |
| CP: Trend cp_hvy | – · 4Q n/a · QoQ n/a | the same + " — Q-1 is part-held" |
| Reader Summary: Confidence (share green) | 0.8 | 0.714285714 |

- Q0 direct fees are 288.891597 TRAC, $82.50. The holder figures equal § 8's forecast: about $188,439, 0.154 and 0.52%
  a year.
- The declarations are `_R44OT4_MOVES` in config, why "Jake 2026-12-08 R44 OT4". A cell declared before takes the new
  value as a later step under "then".

### Confidence does not reach 1.0: it reads 5 of 7

No Q0 day is PARTIAL any more. Every day 2026-07-16..10-13 holds a direct-fee row. Confidence still reads 0.714. Two of
the row's seven numbers are not green:

- **Protocol revenue, annualised.** It reads Master's Revenue Q0, which is AMBER: "PARTIAL — summed over known components
  only". The cell's status reads the source of the series' latest row, not of the Q0 days. The series runs to the dump's
  last price day, 2026-12-04. That day has no direct-fee row: the dump was taken at 14:40 UTC on 12-04, so its fees
  were not read. So the 12-04 revenue row is the subscriptions alone, marked PARTIAL. It lies outside Q0 and outside
  Jake's fill window (2026-07-16..11-01). The days 2026-06-22..07-15 are PARTIAL too, for the same reason, also outside
  Q0. I did not fill 12-04 or change the status rule: neither was asked.
- **Payout ratio.** It holds a number now (0.154) for the first time. Its source cell, CP's net-basis payout ratio, is
  a formula cell with no green fill. Before, the row held five numbers, and this one was blocked.

The section 7 Review Queue flags on `fees_usd` and `revenue_usd` (2026-12-01..12-03) are still open. They are Jake's
call in `config.REVIEW_ANSWERED`.

### Item 3d: the laptop block

`docs/r44_laptop_block_ot_fees.md`. It writes the 327 direct-fee rows (W1) and the 150 schedule rows (W2) to the live
store. The rows come from the committed files, so the store gets what the dump reads.

- No command imports rows from a file into the store. The R42d fee legs reached the store through a `token_metrics.py`
  run reading DefiLlama, and the OriginTrail reader cannot read these days. So each write step uses the pieces every
  writer uses: `storelock.hold` with `--wait 60`, then `store.Store().upsert`.
- The block checks `logs\store.lock` before each write. It stops on `STORE LOCKED`. W1 stops by itself if any of its
  days is already held. Each write is followed by a read-back with the expected figures.
- I ran every here-string of the block against a scratch store built from the dump. The read-backs printed the expected
  lines. A held lock printed `STORE LOCKED` and wrote nothing.

### Checks

- `python project_freeze.py --compare all`: 0 undeclared on all 20 frozen projects.
- `python measuring_guard.py --compare tests/fixtures/guard_baseline.json`: 0 violations.
- `tests/test_r44_origintrail_pca.py`: 19 passed. One pin was repinned: the fees and revenue handovers now hold three
  points. The test asserts the full tuple; the old pin, `ordered_points[1]`, is kept in a comment.

## 11. Lane OT5a (Jake 2026-12-09: the daily read reads Base's settlement windows)

**What changed.** The daily read (`OriginTrailChain._flows`) now builds the PCA schedule from the declared settlement
windows on both chains. These are the windows `refresh_flows` reads: Gnosis 47,105,800..47,106,000 and Base
48,382,900..48,383,400. The read uses refresh_flows' own functions: `pca_txs`, `fee_split` and `pca_schedule`. The new
helper `settlement_schedule` holds those calls. Each window is asked through `archive_urls` on its own `Rpc`. So an
endpoint that refuses these old blocks is not pushed to the back for the daily window's scans. Each endpoint is asked
at the log range it accepts.

**The rows.** Each daily schedule row is Base and Gnosis together. Its source is the one `refresh_flows` writes, so it
is not PARTIAL. The Run Log names each chain's window read: the settlements found, the TRAC scheduled and the log range
used.

**Unknown stays unknown.** A window that cannot be read leaves that chain's part of the day unknown. A window that
answers with no settlement counts as not read. The row then holds the other chain's part and is marked PARTIAL. If
Base is the chain not read, the row is exactly today's Gnosis-only row with today's words. If no window is read, no
schedule row is stored. No 0 is written and no value is carried forward. I checked the Base case by forcing its window
unread: 2026-11-15 read 11,390.68, PARTIAL, as before.

**Unchanged.** The 30-day window scan is as it was. Gnosis keeps its scan from 46,800,000. A new account in that scan
is still named ACTION NEEDED. The fees and rewards are read as before.

**Config.** A comment beside the PCA account register says that a new account's settlement window goes into
`pca_settlement_blocks` with it. Without it, the account would drop out of the schedule once it ages past the 30-day
window. A schedule read only from the windows also misses a top-up settled outside them.

**The timing, keyless here, with no `.env`.** I timed the whole daily OriginTrail read (`OriginTrailChain.run`).
- Before: 127.1 s, 755 calls, 354 of them `eth_getLogs`.
- After: 126.7 s, 761 calls, 360 of them `eth_getLogs`.
- The difference is within run-to-run noise. The windows add six log calls and a few seconds at most.
- Base's window was served by `base.gateway.tenderly.co` at the step asked, 501 blocks, one call for each scan.
  `base-rpc.publicnode.com` refused it first with 403, an archive request. `mainnet.base.org` answered 429.
- Gnosis's window was served by `rpc.gnosischain.com` at the step asked, 201 blocks.
- On Jake's laptop the Alchemy URL is asked first. At its 10 blocks a call, Base's window is about 50 calls per scan.

**The overlap check.** The read covered 2026-11-09..12-08. The fixture's 150 rows run 2026-07-08..12-04. On the 26
overlapping days every value and every source matches exactly. The largest difference is 0.0. 2026-11-15 reads
15,507.43 in both. Before the change the daily read gave 11,390.68 there, Gnosis alone.

**Checks.**
- `python project_freeze.py --compare all`: 0 undeclared on all 20 frozen projects. OriginTrail has 277 cells, none
  moved. No move was declared. The dump already holds the full rows, and the dump is not built by the daily read.
- `tests/test_r44_origintrail_pca.py` and `tests/test_r42_origintrail_stake.py`: 27 passed. No pin needed a repin, and
  no test was added.

## 12

Lane OT5b, Jake 2026-12-09, items 2 and 3. Code: `build_workbook._pca_subscription_views` and `_read_before_close`.
Config: the block "ROUND 44 — LANE OT5b" at the end of `config.py`.

### Item 2: the dump's 12-04 is a day not yet read

The dump's run read 12-04 at 09:33 UTC. The dump was taken at 14:40 UTC the same day. So 12-04 had not closed when it
was read.

The reader reads direct fees on closed days only. So the run held no direct-fee row for 12-04. The price is a stock, and
it was stored for 12-04. The view formed a revenue day for every day with a price. So 12-04 got a row of the
subscriptions alone, marked PARTIAL. That row was the series' latest, so it set the status of Master's Fees Q0 and
Revenue Q0 to AMBER.

The build already has a rule for a day not yet read. `config.drop_current_day` does not store today's row of a flow from
a provider that publishes early. The as-of day not yet read has no row, and a window counts only the days its rows
cover (PR1.S1). `_provisional_views` holds back a listed series' latest day until a later run re-reads it. In each case
the day has no row. It is not filled and not carried forward.

The view now follows that rule. A day whose price row was read before the day closed is a day not yet read. The view
forms no row for it. That covers fees, revenue, A2 customer revenue and the holder value from the conviction schedule.
On the dump this is 12-04 alone. It is the only price row of the 401 read before its day closed. The latest graded row
of each series is now 12-03, which holds its direct fees. Nothing is filled from othub. No value is carried forward.

On the live store the rule does the same thing every day. A run reads that day's price before the day closes. That day
gets no revenue row until the next daily run, which reads its price again and its direct fees in full.

### Why the rule is scoped to OriginTrail

Jake preferred a general rule: a dump's cut day is not yet read. That rule would move other frozen projects' cells.
Every one of the 20 dumps holds rows dated its cut day and read before that day closed. Twelve of the other 19 hold
flows among them. Examples are Uniswap's 10-13 buyback of 38,000 UNI, GEODNET's 85,000 GEOD and Hyperliquid's 10-13
burns. Those days lie inside Q0 of the 10-13 as-of, so dropping them would move Q0 sums. So the rule is a key on
OriginTrail's view spec, `PCA_SUBSCRIPTION_REVENUE["OriginTrail"]["not_yet_read"]`. The view serves OriginTrail only.

### The moved cells

One cell moved on the one build of the dumps. Every other frozen project reads 0 moves.

| Cell | Before | After |
|---|---|---|
| Reader Summary: Confidence (share green) | 0.714285714 (5 of 7) | 0.857142857 (6 of 7) |

Master's Fees Q0 and Revenue Q0 keep their values, 1,224,601.94. Their fill turns from AMBER to GREEN. 12-04 lies
outside Q0, so no sum changes. The move is declared in `_R44OT5B_MOVES` with why "Jake 2026-12-09 R44 OT5b". The cell
was declared before, so the new value is a later step under "then".

### Item 3: why CP's net payout cell is not green

The cell is CP Comparability, column "Payout ratio — the project's own net basis", on OriginTrail's row. It reads
0.153877895. It has no fill at all. It has no status reason, because no band is set on it. Its comment is the
PAYOUT ABOVE 1 note: "Reads below 1 now and above 1 from mid-2027 — timing. Holder value is what the subscriptions pay
into the staking pool on the protocol's own schedule ...".

The cause is not 12-04. The cell had no fill before item 2 and has none after it. A CP cell gets a band only when its
column names one metric. The build then copies that metric's Data-row band onto the cell. The payout columns name no
metric, because they divide two series. So the build never grades them. No project's net payout cell carries a fill.
Every project row of the column reads no fill on this build.

The reader counts a number as green only when its source cell has the green fill. So the payout ratio is counted as a
number and never as green, for every project that shows one.

This is a real gap and it could be filled by a rule. The payout cell could take the weaker band of its two inputs.
These are `holder_value_revenue_usd` and `revenue_usd`. On OriginTrail both are now GREEN, so the cell would read GREEN.
That rule would change every project's payout cell and many confidence figures. It is Jake's decision. I changed
nothing for it. So OriginTrail's confidence stays at 6 of 7.

### Checks

- `python project_freeze.py --compare all`: 0 undeclared on all 20 frozen projects.
- `python measuring_guard.py --compare tests/fixtures/guard_baseline.json`: 0 violations.
- `tests/test_r44_origintrail_pca.py`: 19 passed. No pin was repinned.
