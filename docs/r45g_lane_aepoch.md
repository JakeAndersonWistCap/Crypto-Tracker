# R45g lane AEPOCH: Aerodrome's Base epoch reader (aero_v3_epoch), Jake's item 3

Jake's run_log, 2026-12-10 15:03: "voter epoch: the epoch tier's 200s were spent with the log scan of Base blocks 65,328,122-68,352,121 in manager group 12 of 33 (groups 1-11 complete; group 12 at block 67,428,121 of 68,352,121): 35.4% of the scan is saved — each group restarts at block 65,328,122". `voter_rewards_onchain_usd` and the S13 lines stop at 2026-11-26.

## 1. What measured this

- The code of `fetch/aero_v3.py`, `fetch/logcache.py`, `fetch/aero_voter.py`, `fetch/validate.py`, `store.py` and `token_metrics.py` on 19a357a.
- Live reads from this container with the repo's own reader, `AeroV3(part="epoch").run`, as the daily tier calls it. The User-Agent was `token-metrics-check/1.0`. No CoinGecko call was made. Prices came from DefiLlama's coins API, as the reader always prices.
- The Base endpoints were the repo's own: `base-rpc.publicnode.com` and `mainnet.base.org` (`config.DEFAULT_RPC["base"]`).
- One exception, for the cold start only. publicnode refuses logs older than about 30 days without a token, and mainnet.base.org answered "request limit reached" to every `eth_getLogs`. So the factory's `VotingRewardsCreated` stream from the deploy block 52,880,070 to block 55,600,000 was read through the same `AeroV3._logs`, with `RPC_BASE` set to `base.gateway.tenderly.co`, a keyless endpoint the repo already lists for Base (config.py, the Aero leaf table). It serves 1,000-block spans. That took 2,722 requests and 556 s and found 310 managers. Every read after it used the default endpoints and continued that same saved stream. Jake's laptop holds this stream already.
- The store was stood in by the epochs Jake holds. The container has no live store.

## 2. The cause in the code

**No group's saved scan was thrown away.** Each manager group is its own saved stream in `.cache/logscan`, keyed by its 10 addresses and the epoch's first block. `AeroV3._logs` starts each group at `max(lo, saved block + 1)`. So group 12 continued from 67,428,121 on the next run. The words "each group restarts at block 65,328,122" described where each group's range begins. They read as lost progress. Reproduced here: run A stopped in group 1 at block 65,378,121; run B asked group 1 only for the blocks after it and stopped in group 4 (218 log requests, the count of the blocks left).

**What kept the epoch from catching up.**

1. **The work.** An epoch is 33 groups x 61 requests of 50,000 blocks, about 2,000 `eth_getLogs`. Measured here: 2,031 requests and about 460 s per cold epoch on publicnode, about 0.23 s a request. That is more than two 200 s slices at the container's pace and many slices at the pace of Jake's 11-27 timing line (54 requests in a 240 s tier).
2. **The backlog rolls.** Lane F's pre-scan of the epoch in progress runs only once no epoch is due. While 12-03 was unfinished, the 12-10 epoch got nothing, so it would start cold on 12-17.
3. **About 30 header reads a run before the first log request.** Every run found the epoch boundaries again with a halving search over the block timestamps. Measured here: 32 header reads in the first run. Lane AE's note puts Jake's requests at about 1.7 s each, so this was close to a minute of each 200 s slice.
4. **Lane F's regrouping restarted 12-03 once.** The groups changed from address order to creation order on 12-10. Saved streams keyed to the old groups were not asked for again. This was a one-off.
5. **A killed run lost up to 24 requests a group.** The scan was saved every 25 requests.
6. **The last, partial group restarted when a manager joined it.** Its address list changed, so its stream was new and started at the epoch's first block.
7. **A kill during compaction could count events twice.** `LogCache.save` renamed the compacted file into place and only then deleted the delta files. A run killed between the two left both, and the next load added the deltas' events again: a fee log counted twice.

## 3. The fix

All in `fetch/aero_v3.py` and `fetch/logcache.py`. No bound, budget or tolerance was loosened. Nothing is stored before an epoch is complete and every group has covered it. No value is carried forward.

- **Each group resumes from its own saved block, and a complete group never rescans.** This was already the stream logic. It is kept, and the budget line now says it: "manager group 12 of 33 (groups 1-11 complete to block 68,352,121; group 12 saved to block 67,428,121; groups 13-33 not started): 35.4% of the scan is saved. Each group continues from its own saved block on the next run; a complete group is not scanned again".
- **A complete group only scans new blocks.** For a closed epoch it asks for nothing. For the epoch in progress (the pre-scan) it asks only for the blocks after its saved block, up to an hour before now.
- **Saved after every request** (was every 25th). Each save is a temp file renamed into place.
- **Compaction is crash-safe.** The new file is written to its own temp, the deltas and marks are removed, and only then is the temp renamed into place. A kill at any point leaves the old file without its deltas or the new file, never both.
- **A grown last group keeps its scan** (`_seed_grown_group`). A group with no saved scan takes over the scan of its longest saved prefix, the same managers without the newest ones, when every added manager was created after the block that scan reached. Such a manager has no log in those blocks, so the events are the same.
- **Epoch boundaries are saved** (`_boundary`, file `aero-v3-epoch-blocks.json` beside the log scans, written then renamed). The two headers of each boundary are kept once the boundary is an hour old. The search over block timestamps now interpolates between the two nearest headers, with a halving step after any probe that did not halve the range. It is still a search on the timestamps read from the headers, never a block time. Header reads a run: 32 on the cold run, 1 to 6 after.
- **The deploy header** is read only when no saved boundary bounds the search from below.
- **One long run can finish an epoch.** With `TOKEN_METRICS_BUDGET_AERO_V3_EPOCH` set (the dispatcher's own per-tier override), the reader stops itself 40 s before that budget instead of at 200 s. Unset, nothing changes: 240 s tier, 200 s self-stop.

## 4. The 12-03 epoch, read here

Base blocks 65,328,122-68,352,121, 322 managers, priced at the epoch end.

| | 2026-12-03 |
|---|---|
| Fees (NotifyFeesAmount) | $1,912,708.94 |
| Incentives (streams x overlap) | $8,265.22 |
| **voter_rewards_onchain_usd** | **$1,920,974.16** |
| Incentives an issuer wallet created | $0.00 |
| Tokens unpriced | 3 |
| Voter APR | 27.95% |

A second run read the same epoch again from the saved scan with no new log request and gave the same figures.

**The S13 lines it forms.** These use `build_workbook`'s arithmetic. The DefiLlama legs are `api.llama.fi/summary/fees/aerodrome` (dailyFees, dailyRevenue, dailyHoldersRevenue), read here on 2026-12-10 over the epoch's 7 days. Jake's stored DefiLlama rows can differ slightly from today's read.

| Epoch | Holder revenue | Revenue | Fees |
|---|---|---|---|
| 2026-11-19 | $1,622,875.91 | $1,657,121.36 | $2,144,308.84 |
| 2026-11-26 | $1,342,823.87 | $1,359,343.09 | $1,730,656.07 |
| 2026-12-03 | $1,920,974.16 | $1,995,419.06 | $2,991,162.47 |

DefiLlama over 12-03 to 12-09: fees $3,393,718.92, revenue $2,397,975.51, holders revenue $2,323,530.61. The insider line was not formed here, because it needs the store's stake rows.

**The reader agrees with Jake's stored figures.** The same run read 11-19 and 11-26 cold:

| Epoch | Read here | Jake's store | Difference |
|---|---|---|---|
| 2026-11-19 | $1,622,875.91 (fees $1,591,831.38 + incentives $31,044.52) | $1,622,876 | under $1 |
| 2026-11-26 | $1,342,823.87 (fees $1,327,463.73 + incentives $15,360.14) | $1,342,823 | $0.87 |

The 11-26 gap is in the fees leg's prices. Lane AE read $1,342,823.40 on 12-04. DefiLlama's price of a token at the epoch end moved by a few cents between reads. The log events are the same.

## 5. How long a normal week's scan takes after the fix

Measured from this container on publicnode.

| Case | Log requests | Header reads | Time |
|---|---|---|---|
| First full read of a closed epoch (12-03, cold) | about 2,013 | 22 | about 470 s, over runs A, B and C |
| Two cold epochs in one run (11-19, 11-26) | 4,062 | 74 | 955 s |
| A closed epoch already scanned, priced again | 0 | 0 to 4 | seconds |
| Steady state, 15.5 hours of new blocks for all 33 groups | 201 | 4 | 47 s |
| Steady state, one hour of new blocks | 34 | 4 | 8 s |

- A day of new blocks is 432,000 blocks, 9 requests a group, about 300 requests. At the measured pace that is about 70 s.
- With daily runs, the pre-scan spreads the week's 2,000 requests over the week, about 70 s a run, inside the 200 s tier. On the Thursday the epoch closes, only its last hour or so is left, about 34 requests. So the epoch is stored on the first run after it closes.
- A cold epoch alone (the case of 12-03 on Jake's laptop) is about 470 s here: three daily runs of the 200 s tier, or one run with the budget raised.
- **On Jake's laptop the answer depends on his request pace, which the container cannot see.** At the container's pace one epoch fits in the 200 s tier across 7 daily runs with room to spare. At the pace of his 11-27 line (54 requests a tier) a week's 2,000 requests do not fit in 7 daily runs. Then the laptop block's longer budget, or more runs a day, is needed. The laptop block prints the tier's run_log lines so the pace can be read.

## 6. aero_voter's "$3,956 paid to voters (fees $0 + bribes $3,956) over 949 pools"

**What it measures.** `fetch/aero_voter.py` runs `check_offline_items.aerodrome_voter_epochs`. It reads the LEGACY Voter, found as `veAERO.voter()` on the legacy escrow 0xebf418fe2512e7e6bd9b87a8f0f294acdc67e6b4. Its pool set is the 949 legacy pools with votes now (`Voter.pools(i)` with `weights(pool) > 0`). For each it reads the pool's FeesVotingReward and BribeVotingReward (`gaugeToFees`, `gaugeToBribe`) and their state `tokenRewardsPerEpoch[token][epoch]`. It reads state, not events. Tokens are priced at the epoch end.

- Fees read $0 because nothing was notified to the legacy FeesVotingReward contracts for the epoch. Those fees are booked when a legacy gauge's fees are claimed at the legacy Voter's distribution, and the migration moved emissions and voting to the v3 contracts. Fees left in the legacy pools stay there. They are the "fees locked in dead legacy gauges" leg that S13 REVENUE adds from DefiLlama.
- Bribes read $3,956 because a few incentives were still deposited into legacy BribeVotingReward contracts for that epoch.
- aero_v3's $1,920,974 is a different set of contracts: the 322 v3 VotingRewardsManagers from the v3 VotingRewardsFactory, their NotifyFeesAmount events, and their IncentiveStreaming programmes x their overlap with the epoch. Since 2026-10-22 that is where Aerodrome's voters are paid.

**Could it write over aero_v3's figure? Before this lane, on one route, yes.**

- The store keys a row by (date, project, metric). `Store.upsert` is last writer wins. No source decides between two writers.
- The daily run was guarded. `fetch/__init__.py` calls `validate.check_migration_cutover(out)` before the store write. With the switch file launched, it drops every row of a `v3_replaces` metric dated on or after 2026-10-22 whose source is not `aero_v3`. That is why the 12-03 line was not stored. With the switch file not launched, it refuses the legacy metrics, `voter_rewards_onchain_usd` among them.
- `python token_metrics.py --seed aero_epochs` was not guarded. `seed_aero_epochs` ran `AeroVoter(max_backfill=0)` over every Q0 epoch and upserted its frames with no cutover check. Its Q0 epochs include 10-22 to 12-03. So that seed could have written aero_voter's legacy figure over aero_v3's for every post-migration epoch.

**Now it cannot, on any route.**

- `AeroVoter` itself emits no row of a `v3_replaces` metric dated on or after the cutover (`aero_voter.v3_owned`). The epoch's figure is logged with "NOT stored: from the Aero migration (2026-10-22) aero_v3:epoch writes voter_rewards_onchain_usd". The archive start-of-epoch weight row is held back the same way.
- `seed_aero_epochs` now also calls `check_migration_cutover(out)` before its write.
- The daily guard is unchanged.

R1 of the laptop block prints each stored epoch's source. Any epoch since 10-22 whose source is `aero_voter:tokenRewardsPerEpoch` was written by that seed and should be read again.

## 7. Tests

No pin stated the old resume behaviour in a way the fix changes, so nothing was repinned. No test was added.

- `tests/test_r8_aero_reads.py`: 21 passed, including the boundary search pin (at most 40 header reads; the cold search now takes 28 to 30).
- Aerodrome reader and log cache tests (`test_r10_aero`, `test_r18_aerodrome`, `test_r20_decisions`, `test_round_f`, `test_round_p2a_d2`, `test_round_p2b1`, `test_r12_aero_buyback`, `test_r13_aero_buyback`, `test_round_g2`, `test_round_g6`, `test_signoff_fixtures`, and the cache tests of `test_pr4d`, `test_fix_round_3`, `test_round_d2`, `test_round_d3`, `test_round_g3`, `test_round_g7`): all pass but one.
- `test_signoff_fixtures.py::test_aerodrome_revenue_compares_defillamas_week_before_fees_with_the_epochs_credit` fails with and without this lane's changes. It was checked on a clean HEAD and not chased.

## 8. Checks

Run once at the end, with every change in place. `free -g` showed 9 GB available first.

- `python project_freeze.py --compare all`: 0 undeclared moves on all 20 frozen projects.
- `python measuring_guard.py --compare tests/fixtures/guard_baseline.json`: 0 violations, 0 accepted losses, 0 lost headlines.
- `python -m pytest -q tests/test_r44_aero_float.py tests/test_r44_origintrail_pca.py tests/test_r42_origintrail_stake.py`: 31 passed.

## 9. Frozen cells

None move. The change is in the live epoch read, the log cache and the legacy voter read. The build reads the committed dumps, which hold no `aero_v3_epoch` row and no post-cutover aero_voter row.

## 10. The laptop block

`docs/r45g_laptop_block_aepoch.md`. One PowerShell 5.1 paste. The lock check comes first. W1 is the one write: `python token_metrics.py --project Aerodrome --wait 60` with `TOKEN_METRICS_BUDGET_AERO_V3_EPOCH=3600` for that run only. It stops on STORE LOCKED. R1 and R2 only read: the last epochs of `voter_rewards_onchain_usd` with their source and the S13 lines they form, the audit Data tab's last day of `s13_revenue_usd`, and the epoch tier's latest run_log lines. Expected duration of W1: about 6 to 10 minutes at the container's pace, up to the hour at the pace of the 11-27 line.
