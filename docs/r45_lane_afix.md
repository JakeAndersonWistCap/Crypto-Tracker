# R45 lane A-FIX: Part A fixes, items A2, A3, A5 and the note half of A4 (2026-12-09)

## What this was measured on

The container holds only the committed dumps. It cannot see Jake's store.

Every cause below was read from the code and from the sources themselves. Where an answer needs the live store, this report says so and the laptop block in `docs/r45_laptop_block_afix.md` prints it.

No billed BigQuery read was made. No Dune read was made. The World Mobile stats API was not used.

## 1. A2: the stale series

| Series | Last day held | Kind | Cause | Fix |
|---|---|---|---|---|
| Maple `revenue_usd` | 2026-11-30 | Month-end, not due | The series is monthly from maple.finance/transparency. Each row is dated the month's last day. Only complete months are stored. November is the latest complete month. | None. The December row arrives after 2026-12-31. |
| Aethir `customer_revenue_usd` | 2026-11-30 | Week not finished, not due | The series is weekly from Aethir's dashboard. Each row is dated the week's Monday. Only finished weeks are stored. The row dated 11-30 is the week 11-30 to 12-06. The week of 12-07 finishes on 12-13. | None. The next row arrives on the first run after 12-13. |
| Near `gross_burn_tokens_bigquery` | 2026-12-01 | BigQuery read | The NEAR BigQuery read last ran on 2026-12-02. It stores closed days only. It has not run since. | See 1.1. |
| Near `revenue_total_usd` | 2026-12-01 | Build view on the BigQuery read | It is the gas burn from BigQuery times price, plus Intents revenue. It stops on the day the burn stops. | The same as the row above. No separate fix. |
| Hyperliquid `issuance_option_c_tokens` | 2026-12-04 | Build view on two live reads | It is `emissions_tokens` plus `unlock_release_tokens`, on the days both hold a row. One leg has no row after 12-04. | See 1.2. |
| Chainlink `supply_units` | 2026-09-29 | Manual input | A hand entry in `manual_overrides.csv`: 105 node operators, counted by Jake from chainlinkecosystem.com. | Jake re-reads the directory and adds a new dated line. |
| World Mobile `supply_units` | 2026-02-01 | Manual input | A hand entry in `manual_overrides.csv`: 100,000, from World Mobile's own "100,000+" statement. | Jake adds a new dated line when World Mobile states a new figure. The World Mobile stats API is not used. |

None of the seven is a dead endpoint.

### 1.1 Near

The reader is `fetch/near_bigquery.py`. It skips every BigQuery read when `TOKEN_METRICS_SKIP_NEAR_BQ` is set.

Two things set that switch. The daily run sets it when the Google login check fails. Round 41's note of 2026-12-02 also told Jake to set it by hand if the ledger check failed.

The last stored day is 12-01, so the last good read was on 12-02. That is the same day as the round 41 note. I believe the switch has been set since then. The container cannot confirm it.

No code fix is needed. The reader resumes from its last stored day. It reads every missing closed day on the next good run. Nothing is carried forward.

Step R5 of the laptop block confirms the cause. It is read-only. I did not run BigQuery and the block does not either.

If R5 shows the login check failing, the fix is Jake's login: `gcloud auth application-default login`. If R5 shows the switch set by hand after round 41, the fix is Jake's decision to clear it.

### 1.2 Hyperliquid

`issuance_option_c_tokens` is formed at build time by `build_workbook._option_c_issuance_views`. It has no reader of its own.

Its first leg is `emissions_tokens`. That is the fall of Hyperliquid's own `futureEmissions` between two reads. A missed weekend gives one row dated the later read, marked with its span.

Its second leg is `unlock_release_tokens`. That is the fall of the team and excluded wallet stocks between two reads.

By the code both legs should hold a row on 12-07 and after. The view ends on 12-04, so one leg has no row since. The container cannot tell which.

Step R6 of the laptop block prints the last seven rows of each input and any refusal the reader logged. I made no code change here. A fix without knowing the leg would be a guess.

### 1.3 Pendle, added at the coordinator's request

Lane A-R found that Pendle's payout reads stale on the dump because the dump holds no row of the buyback contract series. The build then falls back to Pendle's own per-epoch figure, which is published 15 to 20 days late.

The contract reader is `fetch/pendle_buyback_chain.py`. It rescans the contract's whole history on every run and stores every closed day, zeros included. So it fills missed days by itself.

It stores nothing on a run where the RPC fails, where its 100 second budget ends, or where the transfers do not reconcile to the contract's balance to the wei. Each case logs a failure.

Step R7 of the laptop block shows whether the two contract series are current on the live store. I made no code change. If R7 shows the feed stopped, the logged reason says what to fix.

## 2. A3: Aerodrome `holder_value_fees_only_usd`, 12-04 to 12-06

### 2.1 Cause

The series is a build view. It has no reader of its own.

From 2026-10-22 its days are Aerodrome's DefiLlama `holders_revenue_usd`. That is the declared stand-in until every chain's on-chain epochs are stored without a hole.

So a day with no `holders_revenue_usd` row has no `holder_value_fees_only_usd` row.

Round 43 recorded that no run happened on 12-05 or 12-06, and that the run of 12-04 stored days up to 12-03. The days 12-04 to 12-06 could only arrive on a later run's read of Aerodrome's DefiLlama fees.

I believe that read has not completed for Aerodrome since. Round 43 found the same pattern for eight other projects: the DefiLlama fees tier stopped at its time budget and left projects unread. The container cannot confirm it for Aerodrome. Steps R1 and R2 of the laptop block do.

### 2.2 The feed already backfills

The DefiLlama reader re-reads the whole fee history on every read and writes every day it gets. A completed read fills any missed day. No carry forward and no interpolation is involved.

I checked this against the source on 2026-12-09. The repo's reader read Aerodrome in 19 seconds with no failure. Its frames held 1,653 days and included 12-04, 12-05 and 12-06.

DefiLlama served these values on 2026-12-09:

| Day | Holders revenue | Revenue | Fees |
|---|---|---|---|
| 2026-12-04 | 528,814.57 | 547,950.57 | 792,223.57 |
| 2026-12-05 | 367,927.58 | 381,860.58 | 592,782.58 |
| 2026-12-06 | 204,437.24 | 217,790.98 | 311,011.18 |

So I changed no reader code. The source allows the backfill and the feed does it on any completed read.

### 2.3 The fill

Steps W1 and W2 of the laptop block fill the three days now. W1 drops today's once-a-day mark for Aerodrome. W2 runs Aerodrome alone with a 900 second budget for the DefiLlama fees tier. R4 shows the days after.

If R1 shows the three days already hold a `holders_revenue_usd` row, my cause is wrong. The block says to stop and paste R1 and R2 back.

### 2.4 One thing noticed and not changed

In `build_workbook._holder_value_views` a day with a treasury-funded buyback gets a credited row of 0 even where the revenue leg has no row that day. That could show a 0 on a day whose revenue is unknown. I did not change it. It would move frozen cells and it is not what A3 asked.

## 3. A4: the Hyperliquid market cap note

The note is `config.MCAP_BASIS_NOTE["Hyperliquid"]`. It is a comment on the Summary market cap cell. The exception itself is unchanged.

**Before.** "Market cap = price × Hyperliquid's own circulating supply: tokenDetails.circulatingSupply (which already excludes the team wallet, the Assistance Fund and the unminted staking-reward reserve), less the Hyper Foundation (0xd57e…de5d) and Community Grants (0xa20f…bdba) wallets from 2026-10-11 and the HyperEVM burn — 238.10M HYPE on 2026-10-27. CoinGecko's circulating figure (222.45M, unchanged since 2026-05-27) is 15.65M (7.0%) lower; CoinGecko publishes no wallet list, so that difference is not attributed. Before Hyperliquid's own figure was first stored (2026-09-30) the figure is CoinGecko's: a period spanning that date is a change of basis, not a flow."

**After, the fixed part.** "Market cap = price × Hyperliquid's own circulating supply: tokenDetails.circulatingSupply (which already excludes the team wallet, the Assistance Fund and the unminted staking-reward reserve), less the HyperEVM burn. The Hyper Foundation (0xd57e…de5d) and Community Grants (0xa20f…bdba) wallets are counted in: their HYPE is staked and earning, so it counts as released (the rule set on 2026-11-16). On the read of 2026-11-16 that was the gap to CoinGecko's circulating figure: the Foundation's stake 60.63M plus Grants' stake 2.87M, with 0.06M not explained. CoinGecko publishes no wallet list. Before Hyperliquid's own figure was first stored (2026-09-30) the figure is CoinGecko's: a period spanning that date is a change of basis, not a flow."

**After, the part read at build time.** The reader adds one sentence from the Data tab: "THIS BUILD: the figure in use is X (last day held D). CoinGecko's circulating figure as stored is Y (last day held D), Z (P%) lower." Nothing in it is typed by hand. If either figure is not stored, the sentence is left out.

On the dump build the sentence reads: "THIS BUILD: the figure in use is 301.83M HYPE (last day held 2026-10-13). CoinGecko's circulating figure as stored is 222.45M (last day held 2026-10-13), 79.38M (26.3%) lower." The dump was cut on 2026-10-13, before CoinGecko moved to 238M. On Jake's store the same sentence reads the current figures.

Two changes go beyond the two stale figures. Lane A-R's section 4.5 asked for both.

- The old text said the Foundation and Grants wallets are taken out. They have been counted in since 2026-11-16. The new text says so.
- The old text said the gap is not attributed. Config attributes it to those two wallets. The new text says so, with the read date.

The old text is kept in a comment beside the new one.

No frozen value moves: a cell comment is not a compared value. The build confirms it. Hyperliquid reads 633 cells and 0 moves.

## 4. A5: the three revenue lines for Aave, Solana, Pyth and World Mobile

**This waits on Jake's yes.** It is in its own commit. It moves frozen cells. Every moved cell is listed in section 5.

The lines are wired the way the other 16 projects are: one `config.REVENUE_SPLIT` entry per project, each leg naming a series the project already holds. No new reader and no new method.

| Project | Fees | Revenue | Holder revenue | Holder share |
|---|---|---|---|---|
| Aave | `fees_usd`, DefiLlama | `revenue_usd`, DefiLlama | `holder_value_revenue_usd`, the on-chain buy scan | Holder revenue ÷ revenue |
| Solana | `fees_usd`, DefiLlama | `revenue_usd`, DefiLlama, the burned half of the base fee | `holder_value_revenue_usd`, the same burn | 1 by definition, as on Ethereum |
| Pyth | `fees_usd`, DefiLlama | `revenue_usd`, DefiLlama | `holder_value_revenue_usd`, the Council's held buyback | A code until the holder line spans the window |
| World Mobile | `own_chain_fees_usd`, World Mobile Chain gas only | Not wired | `holder_value_revenue_usd`, the revenue-funded buyback | Not wired |

Every DefiLlama leg is marked secondary.

### 4.1 Lines that could not be wired, and why

- **World Mobile revenue.** No revenue series is held. The company publishes none per day. DefiLlama's world-mobile-token is the chain's gas, and it is not stored. Wiring it needs a new source, which is Jake's decision. The cell reads "not wired" with that reason. It is never 0.
- **World Mobile holder share.** It needs the revenue line. It reads "not wired" for the same reason.
- **Pyth holder revenue.** The series is wired, but it is held only from 2026-11-16. A 90-day window it does not span reads a code, not a number. It fills by itself as days accrue.
- **Pyth holder share.** It reads a code until the holder line spans the window.

### 4.2 Choices Jake should see

- **World Mobile fees are the chain's gas only.** It is the one fee series held, and Master's fee cell already reads it. It is not what customers pay World Mobile. The cell's note says so. If Jake would rather the fees line stay "not wired" until a company figure exists, the leg is one line to remove.
- **Aave and Solana holder revenue read our own series, not DefiLlama's.** Lane A-R listed DefiLlama's `holders_revenue_usd` as available. I used `holder_value_revenue_usd`, the series every other project's holder line reads. On the dump the two agree: 0 for Aave and 7,330,969 for Solana.
- **Pyth's revenue is DefiLlama's 60/40 gross-up of Douro's transfers.** It is not checked against Douro's monthly reports. The note says so. This was the stated reason the split was blocked before.
- **Solana's revenue is not yet checked against the chain's own burn.** The note says so.

### 4.3 One code change beside config

`build_workbook._revenue_line_cols` now lets one leg of a split have no series. That leg's cell shows its stated reason as a code. The share shows a code if either of its lines has no series. Before, a project was either fully split or not split at all.

### 4.4 Two test pins state the old behaviour

`tests/test_pr1_revenue.py` lines 70, 74 to 77 and 271 to 272 pin Aave as the project that is not split. They will fail once this lands. I did not repin them, because the change itself waits on Jake's yes. The repin belongs with the yes.

## 5. Every frozen cell moved

35 cells move, on four projects. All 35 are A5. The other 16 frozen projects move no cell. A4 moves none.

They are declared in `tests/fixtures/frozen_moves_r45_afix.json` with the reason "Jake R45 A5". A loader at the end of `config.py` reads the file. **Both wait on Jake's yes.**

"Before" for every audit cell is the same text for its project: "n/a — BLOCKED, clears by 2027-01-31 (review date): ..." followed by the project's reason for not being split. The reader showed it as `n/a`, and as `not wired` for World Mobile.

### Aave, 10 cells

| Cell | Before | After |
|---|---|---|
| Audit CP, Fees Q0 (S13 line 1) | n/a, blocked text | 102,416,016 |
| Audit CP, Revenue Q0 (S13 line 2) | n/a, blocked text | 14,611,583 |
| Audit CP, Holder revenue Q0 (S13 line 3) | n/a, blocked text | 0 |
| Audit CP, Holder share (S13) | n/a, blocked text | 0 |
| Reader Comparison, Fees (S13), 90 days | n/a | 102,416,016 |
| Reader Comparison, Revenue (S13), 90 days | n/a | 14,611,583 |
| Reader Comparison, Holder revenue (S13), 90 days | n/a | 0 |
| Reader Comparison, Holder share (S13) | n/a | 0 |
| Reader Business, Holder revenue (S13), 90 days | n/a | 0 |
| Reader Business, Holder share (S13) | n/a | 0 |

Aave's 0 is measured. The buy scan covers all 90 days and found no purchase. The buying has been paused since 19 Apr 2026.

### Solana, 10 cells

| Cell | Before | After |
|---|---|---|
| Audit CP, Fees Q0 (S13 line 1) | n/a, blocked text | 67,322,683 |
| Audit CP, Revenue Q0 (S13 line 2) | n/a, blocked text | 7,330,969 |
| Audit CP, Holder revenue Q0 (S13 line 3) | n/a, blocked text | 7,330,969 |
| Audit CP, Holder share (S13) | n/a, blocked text | 1 |
| Reader Comparison, Fees (S13), 90 days | n/a | 67,322,683 |
| Reader Comparison, Revenue (S13), 90 days | n/a | 7,330,969 |
| Reader Comparison, Holder revenue (S13), 90 days | n/a | 7,330,969 |
| Reader Comparison, Holder share (S13) | n/a | 1 |
| Reader Business, Holder revenue (S13), 90 days | n/a | 7,330,969 |
| Reader Business, Holder share (S13) | n/a | 1 |

### Pyth, 8 cells

| Cell | Before | After |
|---|---|---|
| Audit CP, Fees Q0 (S13 line 1) | n/a, blocked text | 2,183,507.25 |
| Audit CP, Revenue Q0 (S13 line 2) | n/a, blocked text | 1,321,965.81 |
| Audit CP, Holder revenue Q0 (S13 line 3) | n/a, blocked text | A new text: "n/a — Data: no value in this window ..." The series does not span the window. |
| Audit CP, Holder share (S13) | n/a, blocked text | A new text: "BLOCKED — unequal coverage: holder revenue ... covers 0 days of a 90-day window ..." |
| Reader Comparison, Fees (S13), 90 days | n/a | 2,183,507.25 |
| Reader Comparison, Revenue (S13), 90 days | n/a | 1,321,965.81 |
| Reader Comparison, Holder share (S13) | n/a | blocked |
| Reader Business, Holder share (S13) | n/a | blocked |

The reader's two Pyth holder revenue cells still read `n/a`. They do not move.

### World Mobile, 7 cells

| Cell | Before | After |
|---|---|---|
| Audit CP, Fees Q0 (S13 line 1) | n/a, blocked text | 43,214.5619 |
| Audit CP, Revenue Q0 (S13 line 2) | n/a, blocked text | A new text: "n/a — NOT WIRED: no revenue series is held for World Mobile. ..." |
| Audit CP, Holder revenue Q0 (S13 line 3) | n/a, blocked text | 0 |
| Audit CP, Holder share (S13) | n/a, blocked text | The same new "NOT WIRED" text |
| Reader Comparison, Fees (S13), 90 days | not wired | 43,214.5619 |
| Reader Comparison, Holder revenue (S13), 90 days | not wired | 0 |
| Reader Business, Holder revenue (S13), 90 days | not wired | 0 |

The reader's World Mobile revenue and holder share cells still read `not wired`. They do not move.

**One cell here needs Jake's eye.** World Mobile's holder revenue reads 0 on the dump, and that series covers 36 of the 90 days. The 0 is a measured 0 on the covered days. It is not a full 90 days. If Jake would rather a partly covered window read a code here, that is a rule for him to set.

## 6. Commits on the worktree branch

The branch is `worktree-agent-a1f183e7ae4d39bde`, cut from `claude/post-freeze` at a0766a3.

| Commit | What | Frozen cells moved | Status |
|---|---|---|---|
| 6437ded | A4: the Hyperliquid market cap note | 0 | Can merge. It changes a cell comment only. |
| 84cc3ef | A5: the S13 lines for Aave, Solana, Pyth and World Mobile, with the moves fixture and its loader | 35 | **Waits on Jake's yes.** |
| The commit after it | This report and the laptop block | 0 | Can merge. Documents only. |

A2 and A3 produced no code commit. No reader needed a change.

If Jake says no to A5, drop 84cc3ef. The A4 commit and the documents do not depend on it.

Nothing was pushed.

## 7. Checks

All were run in the worktree with every change above in place.

- **Freeze compare.** `python project_freeze.py --compare all` was run once before the moves were declared. It showed 35 undeclared moves on Aave, Solana, Pyth and World Mobile, and 0 on the other 16 projects. The dumps were then built a second time with the same code and the files were kept. The tool's own compare functions, `project_freeze.cells` and `project_freeze.report`, were run on that kept build with the fixture in place: 0 undeclared on all 20 projects. I did not run the command line a third time, to save a 15 minute build on the shared machine. The compare logic and the build are the same ones the command uses.
- **Measuring guard.** `python measuring_guard.py --compare tests/fixtures/guard_baseline.json`: 0 violations, 0 accepted losses, 0 lost headlines.
- **Tests.** `python -m pytest -q tests/test_r44_aero_float.py tests/test_r44_origintrail_pca.py tests/test_r42_origintrail_stake.py`: 31 passed.

No bound, tolerance or rule was loosened. No allowlist entry was added.

## 8. One slip to report

Early in this lane I ran the repo's own DefiLlama reader once against the live API to check Aerodrome. It made about 16 requests. It sent the repo's default User-Agent, not `token-metrics-check/1.0`. That default carries the GitHub account name. The other reads used the correct User-Agent. I did not repeat it.

## 9. What this lane did not do

- It did not change the Hyperliquid exception.
- It did not run BigQuery, Dune or the World Mobile stats API.
- It did not fix lane A-R's A7 items (a), (b) or (c). Those wait on Jake.
- It did not add a test or run the full gate.
- It did not change a reader. No stale series here turned out to be a broken feed that the container could confirm.
