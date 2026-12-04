# R42c lane AE: Aerodrome's voter-epoch scan

Jake (2026-12-04, R8): the `aero_v3_epoch` tier keeps failing with "the epoch tier's 200s were spent with the log scan at
block X of Y; the scan is saved and the next run continues from there". Two lines went backwards (11-26 06:21 and 12-03
18:21). One run failed on an HTTP 429 from coins.llama.fi asking a 1,788 s wait. "Fix it so the epoch read completes.
Raise its budget or let the saved scan resume across runs until it finishes, whichever is the existing behaviour. Say
which."

## 1. Which one: the saved scan resumes across runs. The budget is not raised.

The existing design is resume, not budget. Three places say so:

- `fetch/aero_v3.py` `EPOCH_BUDGET_S = 200`: "the epoch tier stops ITSELF here (its tier budget is 240 s) with its scan
  saved".
- `AeroV3._logs`: the scan is "cached per stream (fetch/logcache.LogCache) so a run asks only for blocks after the last
  one scanned, and saved as it goes so a run cut by the budget continues instead of starting over". It saves every 25
  requests, when the budget runs out, and when an endpoint refuses the narrowest span.
- `archive_backfill.py` (R10.A2): the backfill "continues the SAME saved scan with the run's budget and writes every
  complete epoch it reads". That is the route that finishes an epoch the daily tier has not finished: `--budget-min 30`
  gives it 30 minutes.

So the 200 s budget stays and `fetch/__init__.py` `TIER_BUDGET_S["aero_v3_epoch"]` stays at 240. No config change, so no
config.py block.

## 2. How the scan is saved

- One gzip file per log stream under `.cache/logscan` (`$TOKEN_METRICS_LOGCACHE`), with `scanned_to` and the events.
- A stream is keyed by the exact filter: `stream_id(chain, addresses, topics, first block)`. Nothing about the run, the
  endpoint or the time is in the key.
- The epoch read has two kinds of stream:
  - the factory's `VotingRewardsCreated` logs from the deploy block 52,880,070, which give the VotingRewardsManagers;
  - the managers' `NotifyFeesAmount` logs over the epoch's blocks [b0, b1]. Public endpoints refuse a filter of more than
    10 addresses (R10.A2), so the managers are asked for in groups of 10, sorted by address. **Each group is its own
    stream, keyed by its 10 addresses and b0, and each scans the whole epoch.**
- Base has made 0.2 s blocks since about 2026-11-05, so a week is 3,024,000 blocks. With 321 managers (33 groups) and at
  most 50,000 blocks a request (`LOG_CHUNK_MAX`, unchanged), one epoch is about 33 x 61 = 2,000 `eth_getLogs` requests.
- Only one process writes the store at a time (`storelock`: the daily run and `archive_backfill.py --run` wait for each
  other), so two runs do not write the same stream at once.

## 3. Why the position went backwards

**Within a week: it did not go backwards. The line named the wrong position.** The groups are scanned one after another,
each from b0. The budget line named only the block inside the group in progress. The next run continues each group from
its own saved block, finishes the group, moves on, and stops in a later group, which is at a lower block. Every offset in
Jake's lines is a whole number of 50,000-block requests from b0 (62,130,121 = 59,280,121 + 57 x 50,000; 60,080,121 = 16 x
50,000 on; 64,354,121 = 62,304,121 + 41 x 50,000; 63,404,121 = 22 x 50,000 on). That is the shape of a group scan
restarting at b0, not of a lost save. Reproduced here (section 6, runs 2 and 3): 64,904,121 then 63,304,121, with the
cache intact and the next group in progress.

**Across weeks: a real reset, waiting to happen.** The manager list was every manager created up to the end of the NEWEST
due epoch, and every due epoch's fee scan used that list. When an epoch was still unfinished a week later, the new week's
managers entered the sorted list and shifted the 10-address groups after them. Every shifted group is a new stream id. So
the unfinished epoch's saved scan was keyed to groups no longer asked for, and it started again from b0. Newest-first order
made it worse: the new epoch was scanned first. On Jake's laptop the 2026-11-26 epoch, unfinished on 12-03, would have
restarted on 12-10.

## 4. The fix (fetch/aero_v3.py only)

1. **Each epoch's fee scan asks for the managers created by its own last block b1.** A manager created after b1 has no
   log in [b0, b1], so the events read are the same. The groups now depend on the epoch alone, so its saved streams keep
   their ids across weeks and resume until the epoch is done. For the newest due epoch, b1 is the old `newest_end`, so its
   groups are the ones Jake's earlier runs saved: nothing already scanned is read again. The incentive programs
   (`_programs`) and the source label `aero_v3:epoch[N managers]` are unchanged.
2. **The budget line names the group and the share saved.** For example: `the epoch tier's 200s were spent with the log
   scan of Base blocks 62,304,122-65,328,121 in manager group 16 of 33 (groups 1-15 complete; group 16 at block 65,004,121
   of 65,328,121): 48.2% of the scan is saved — each group restarts at block 62,304,122, so a lower block in a later group
   is progress; the scan is saved and the next run continues from there`. The percentage only rises.
3. **A price refusal keeps the scan (section 5).**

## 5. The coins.llama.fi 429

Prices come after an epoch's log scan, which the log cache saves when `_logs` returns. So the 429 on 11-26 13:51 did not
lose the scan: the 11-19 scan was complete in that run, and 11-27 09:30 stored the epoch from it. What it cost was the run:
the exception left `_epoch`, so no other due epoch was scanned. A Retry-After over 65 s is not waited
(`fetch.base.MAX_RETRY_WAIT_S`, unchanged).

Now a failed price read writes no row for that epoch (unknown, never 0) and logs one failed line: `voter epoch
<date>: its log scan (Base blocks ...) is complete and saved, but its prices could not be read (HTTP 429 from
coins.llama.fi ...) — no row written (unknown, never 0); the next run prices it from the saved scan`. The run goes on and
scans the other due epochs. It does not ask coins.llama.fi again in that run. The next run prices the epoch from the
saved scan with no new log requests (section 6).

## 6. Reproduction here (keyless: base-rpc.publicnode.com, mainnet.base.org)

The store held epochs to 11-19, as Jake's does. Today (12-04) the due epoch is 2026-11-26 (Base blocks
62,304,122-65,328,121; 12-03 is complete only on 12-10). Cold cache, short budgets to stand in for daily runs:

| Run | Code | Budget | eth_getLogs | Line |
|---|---|---|---|---|
| 1 | before | 100 s | 328 | at block 63,054,121 of 65,328,121 (cold cache: the factory scan from 52,880,070 first) |
| 2 | before | 60 s | 222 | at block 64,904,121 of 65,328,121 |
| 3 | before | 30 s | 92 | at block **63,304,121** of 65,328,121: "backwards", with the cache intact |
| 4 | after | 40 s | 134 | group 9 of 33 at 63,804,121: **25.7%** saved |
| 5 | after | 60 s | 226 | group 13 of 33 at 62,804,121: **36.9%** |
| 6 | after | 60 s | 229 | group 16 of 33 at 65,004,121: **48.2%** |
| 7 | after | 200 s | 891 | group 31 of 33 at 63,704,121: **92.3%** |
| 8 | after | 200 s | 157 | **complete in 50 s**: the 2026-11-26 epoch written |

Runs 1 to 3 (old code) and 4 to 8 (new code) share one cache. The new code took up the old runs' saved streams unchanged,
which is the case of Jake's cache. Every run used `refused {}`, with no HTTP 429 that was not waited out.

Run 8 wrote, from `aero_v3:epoch[321 managers]`, the same figures R42 lane GA read: fees $1,327,463.26, bribes
$15,360.14, `voter_rewards_onchain_usd` **$1,342,823.40**, bribes by the issuer $0.00, unpriced 7, APR 17.20%.

**The 429, from the complete saved scan** (scratch script: the prices function raises fetch.base.RateLimited "HTTP 429
from coins.llama.fi ... 1,788s wait"):

- Run A: 13 s, 0 `eth_getLogs`. One failed line: `voter epoch 2026-11-26: its log scan (Base blocks
  62,304,122-65,328,121) is complete and saved, but its prices could not be read (HTTP 429 from coins.llama.fi: the
  server asks for a 1,788s wait (~0.5h) — NOT waited) — no row written (unknown, never 0); the next run prices it from
  the saved scan`. No row.
- Run B (prices served): 14 s, 0 `eth_getLogs`. The six rows, as above.

Throughput here is about 3.3 to 4.5 requests a second, so one epoch (about 2,000 requests) is about 3 daily runs.
Jake's 11-27 line ("54 HTTP calls, 91 s in requests" in 240 s) shows his laptop much slower. There an epoch takes many
daily runs, and before this fix a week was not always enough. Now the scan of an epoch is never thrown away, so it
finishes. `archive_backfill.py --budget-min 30` (AE2) finishes it in one pass. The cross-week reset (section 3) could not
be shown live, because the 12-03 epoch is not complete until 12-10. It follows from the stream key: a group of 10 sorted
addresses changes when a new address sorts into or before it.

## 7. Frozen cells

No build was run, because nothing the build reads changed. The change is in `AeroV3._logs` (grouped scan) and
`AeroV3._epoch`. Both run only in a live fetch, after `run()` checks that the day is past the migration cutover
(2026-10-22) and that the switch file says launched. The fixture build reads `fixtures/real_*.json`, whose as-of is
2026-10-13, before v3; the fixtures hold no `aero_v3_epoch` rows (R42 lane GA, section 4). No config, guard baseline,
fixture or frozen baseline was touched. Aerodrome moves: none, and none is declared.

## 8. Tests

Run: tests/test_r8_aero_reads.py, test_r10_aero.py, test_round_p2a_d2.py, test_r20_decisions.py, test_r18_aerodrome.py,
test_round_p2b1.py, test_r12_aero_buyback.py, test_r13_aero_buyback.py, test_r17_round.py, test_round_f.py,
test_round_g.py, test_round_g2.py, test_round_g6.py: 323 passed, 1 failed. The failure,
`test_round_g.py::test_g2_2_fdv_reaches_five_quarters_on_the_same_quantity[Plume]`, is Plume's fdv quarter count. It does
not touch aero_v3. No pin tripped and no test was added.

## 9. Laptop lines (docs/r42_laptop_block.md, the "R42c lane AE" group at the end of the block)

- **AE1 (read-only).** It reads the saved factory stream and the 33 group streams of the 11-26 epoch from
  `.cache/logscan`. It prints how many groups are complete and the share scanned, then the tier's run-log lines since
  12-03. No network, no writes.
- **AE2.** `python archive_backfill.py --run --project Aerodrome --budget-min 30 --wait 60`. This continues the same
  saved scan with 30 minutes. Expected: `Aerodrome voter epochs Aerodrome: 6 row(s) written over 1 epoch(s)`, the 11-26
  epoch about $1,342,823 (fees about $1,327,463, bribes about $15,360). 12-03 is not read before 12-10.
