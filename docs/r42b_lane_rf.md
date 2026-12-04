# R42b — lane RF: review flags per dump

Jake 2026-12-04, approved: "Build the fix so a re-dump of one project can't drop another project's review flags.
Declare any text moves it causes."

Branch from `claude/post-freeze` aac41a9. Nothing was pushed. No fixture was edited. No laptop step is needed.

## 1. The defect

The fixture build loads every `fixtures/real_*.json` dump into one store. `store.Store.review_queue()` returns the
review rows of ONE run: the run of the newest row in the table. In Jake's store that is one run for every project. A
store built from dumps holds runs of different days:

| dumps | last run in the dump |
|---|---|
| 15 dumps of the 2026-10-13 vintage | 2026-10-13 16:19 or 21:12 |
| Aave, Pyth, World Mobile | 2026-12-02 20:54 |
| Solana, OriginTrail | 2026-12-03 05:30 |

So the build read the review rows of the newest dump's last run and nothing else: 3 rows (OriginTrail 2, Solana 1).
Every other project's flags were out of the build. Re-dumping one project changed the cells of another. That is what
happened to Pyth on 2026-12-03: its flag on `actual_buyback_tokens` dropped out when Solana and OriginTrail were
re-dumped, and a frozen Pyth cell's n/a reason changed from "Data: review" to "Data: no value in this window".

`exempt_dump.py` already rewrites the `gap_report` / `run_log` run ids of an as-of-exempt dump for the same reason. It
left `review_queue` alone.

## 2. The design

**The build reads, for each project, the review rows of that dump's own latest run.**

It lives in the loader, `tests/real_dump.py`:

- `to_store(payload, db)` writes the dump's rows verbatim, as before. Every run keeps its own run id and timestamp.
- It then writes the review rows of that dump's own latest run **once more**, under one run id and one timestamp that
  every dump shares: `LATEST_REVIEW_RUN = "DUMP-LATEST-RUN"`, `LATEST_REVIEW_TS = "2199-12-31T23:59:59Z"`.
- `store.review_queue()` then finds that shared run as the newest and returns it. It holds each project's own last
  flags, whenever any other project was dumped.
- `latest_run_review(payload)` picks the rows. It is a pure function of ONE dump, so no other dump can change its
  answer.

Which rows `latest_run_review` picks:

1. The dump's newest review run: the run id of its newest review row. On a tie the later row wins, as
   `store.latest_run_id` breaks it.
2. Only if that run is the dump's latest run. If the dump's run log holds a line stamped later than those review
   rows, a later run happened and it raised no review row for this project. The project then contributes **none**. A
   flag from an older run that the latest run did not raise is dealt with. It is never brought back.

Why the comparison is by timestamp. An as-of-exempt dump's run-log ids are rewritten to the vintage id by
`exempt_dump.py`. Its timestamps are kept. A run writes its log lines immediately before its review rows
(`token_metrics.py`: `record_fetch` for every line, then `record_review`). So no line of the same run is stamped after
its review rows. Measured on the 15 dumps that keep their own run ids: 1,365 review runs with their own log lines, 0
with a log line stamped after the review rows.

Why a copy and not a restamp of the rows themselves. `store.morning_reads_frame` reads a run's day and hour from its
run id, over the whole review history. 11 rows of the dumps' latest runs are in that frame today. Changing their run
id would take them out of it. With a copy, the history is exactly as dumped. The copy's id is not a date on purpose,
so the frame leaves the copy out and counts each flag once. `low_read_days` is the same before and after (6 series, 1
day each).

Why the shared timestamp is a constant. It must be newer than every row any dump can hold, and it must not depend on
any dump. Each dump's own timestamp would not do: a dump whose newest review run is stale could be the newest row in
the store, and the store would read that stale run alone.

What is untouched:

- `store.py` and the live path. Jake's store never holds `DUMP-LATEST-RUN`. `token_metrics` passes its own run id.
- Every fixture. `tests/fixtures/guard_baseline.json`. Every frozen baseline. `leaderboard.py`, Highlights.
- `exempt_dump.py`: its docstring now says where the review rows are handled. No code change.

### Every place that loads dumps

All of them call `real_dump.to_store`, so one change covers them:

- `tests/shared_build.py` (the shared build of the gate) and its stale build
- `project_freeze._build`
- `measuring_guard.build`
- each test file's own build (`test_friday_check`, `test_highlights`, `test_round_p3_5`, `test_round_p4_q3`,
  `test_round_p4_q8`, and every single-project build)
- `real_dump.evaluate_real`

`friday_check.py` loads no dump itself. It runs `measuring_guard.py` as a subprocess (`--compare` on the fixtures,
`--newer` on a store).

### What each dump contributes

| dump | newest review run | rows | newest run-log line | read by the build |
|---|---|---|---|---|
| Aave | 2026-12-02 20:54 | 1 | same run | 1 |
| Aerodrome | 2026-10-12 21:16 | 1 | 2026-10-13 21:15 (later runs) | 0 |
| Aethir | 2026-10-13 16:19 | 4 | same run | 4 |
| Chainlink | 2026-10-13 21:12 | 3 | same run | 3 |
| Ethereum | 2026-10-13 21:12 | 1 | same run | 1 |
| Ether.fi | 2026-10-13 16:19 | 6 | same run | 6 |
| Fluid | 2026-10-13 16:19 | 3 | same run | 3 |
| GEODNET | 2026-10-13 21:12 | 4 | same run | 4 |
| Hyperliquid | 2026-10-13 21:12 | 2 | 16:22 (run log kept from the older dump, R7C) | 2 |
| Maple | 2026-10-13 21:12 | 2 | same run | 2 |
| Morpho | 2026-10-13 16:19 | 8 | same run | 8 |
| Near | 2026-10-13 21:12 | 2 | same run | 2 |
| OriginTrail | 2026-12-03 05:30 | 2 | same run | 2 |
| Pendle | 2026-10-13 21:12 | 5 | same run | 5 |
| Plume | 2026-10-13 21:12 | 2 | same run | 2 |
| Pyth | 2026-12-02 20:54 | 5 | same run | 5 |
| Sky | 2026-10-13 21:12 | 1 | 16:22 (run log kept from the older dump, R7C) | 1 |
| Solana | 2026-12-03 05:30 | 1 | same run | 1 |
| Uniswap | 2026-10-13 11:38 | 1 | 2026-10-13 16:22 (two later runs) | 0 |
| World Mobile | 2026-12-02 20:54 | 2 | same run | 2 |

Before the fix the build read 3 rows. After it reads 54.

## 3. Before and after: the 18 frozen projects

One build of `claude/post-freeze` aac41a9 and one build with the fix, both through `project_freeze._build`. Every
project's cells were read with the code of `project_freeze.cells` and compared with its baseline by
`project_freeze.undeclared(base, now, config.FROZEN_MOVES.get(p, {}), config.frozen_revisable(p))`.

| project | cells | cells changed by the fix | undeclared before | undeclared after |
|---|---|---|---|---|
| Aave | 352 | 0 | 0 | 0 |
| Aerodrome | 499 | 0 | 0 | 0 |
| Aethir | 614 | 0 | 0 | 0 |
| Chainlink | 496 | 0 | 0 | 0 |
| Ether.fi | 390 | 0 | 0 | 0 |
| Ethereum | 614 | 0 | 0 | 0 |
| Fluid | 370 | 0 | 0 | 0 |
| GEODNET | 584 | 0 | 0 | 0 |
| Hyperliquid | 633 | 0 | 0 | 0 |
| Maple | 377 | 0 | 0 | 0 |
| Morpho | 362 | 0 | 0 | 0 |
| Near | 629 | 0 | 0 | 0 |
| Pendle | 390 | 0 | 0 | 0 |
| Pyth | 350 | **1, text** | 0 | 0 |
| Sky | 499 | 0 | 0 | 0 |
| Solana | 423 | 0 | 0 | 0 |
| Uniswap | 489 | 0 | 0 | 0 |
| World Mobile | 454 | 0 | 0 | 0 |

The two projects that are not frozen: OriginTrail 275 cells, 0 changed. Plume 337 cells, 0 changed.

**No value moved on any project.** One cell changed, text only:

- Pyth, `audit|A3 Revenue Buyback|Actual buyback Q0 (tokens) — observed`
  - before: `n/a — Data: no value in this window — COVERS 0 OF 30 DAYS — …`
  - after: `n/a — Data: review — COVERS 0 OF 30 DAYS — …`

The text after the fix is the text in Pyth's frozen baseline. The cell is n/a before and after.

## 4. Declared moves

One, in the block `# ROUND 42b — LANE RF (review flags per dump)` at the end of `config.py`:

- **Pyth**, the cell above, back to its baseline text, date 2026-12-04, why = this fix.

How `project_freeze.undeclared` treats it. A cell that equals its baseline is never a move, whatever is declared. So
the check passes with or without the new step. The step is appended with `declare_later_move` so the record ends on
what the cell reads: the declaration of 2026-12-03 ("no value in this window") stays as declared, and the step of
2026-12-04 follows it under `then`. Nothing was deleted.

No other frozen project needed a declaration.

## 5. What else changed in the workbook

These are not frozen cells and not values. They are the flags themselves, now shown on the tabs that list them. The
reader workbook is unchanged in every cell.

- **Review Queue tab**: 3 rows before, 54 after. 17 of the 54 are listed as answered (`config.REVIEW_ANSWERED`).
- **Data tab**: 30 series go from status `ok` to `review`, 12 projects (Aave 1, Aethir 1, Chainlink 2, Ether.fi 5,
  Fluid 3, GEODNET 3, Hyperliquid 1, Morpho 3, Near 2, Pendle 2, Pyth 5, Sky 2). 10 of them go from GREEN to AMBER
  ("flagged to the Review Queue"). Their empty windows read "n/a — Data: review" where they read "n/a — Data: no value
  in this window". No figure on the tab changed.
- **Cells that read those series**: 29 cells on the A-tabs, CP and Master carry the review colour and the "FLAGGED"
  comment (1 before). Their values and texts are the same (section 3).
- **The band counts under the A-tabs**: A1 GREEN 75 to 74 and AMBER 41 to 42 (of 211). A3 GREEN 291 to 288 and AMBER
  161 to 164 (of 574). CP GREEN 296 to 295 and AMBER 76 to 77 (of 581).
- **Coverage tab**: 66 cells go to LIVE-UNVERIFIED. 59 were VERIFIED (derived), 7 were VERIFIED.

| project | VERIFIED | VERIFIED (derived) | LIVE-UNVERIFIED | Review Queue |
|---|---|---|---|---|
| ALL | 666 -> 659 | 775 -> 716 | 4215 -> 4281 | 9 -> 43 |
| Aave | 30 -> 29 | 28 | 127 -> 128 | 0 -> 1 |
| Aethir | 57 | 48 | 209 | 0 -> 1 |
| Chainlink | 36 | 64 | 202 | 0 -> 2 |
| Ether.fi | 26 -> 25 | 23 -> 21 | 130 -> 133 | 0 -> 5 |
| Fluid | 29 | 32 -> 21 | 154 -> 165 | 0 -> 3 |
| GEODNET | 47 | 103 -> 69 | 197 -> 231 | 0 -> 2 |
| Hyperliquid | 34 | 47 -> 45 | 240 -> 242 | 0 -> 1 |
| Morpho | 15 | 4 | 133 | 0 -> 8 |
| Near | 48 -> 47 | 60 -> 59 | 245 -> 247 | 0 -> 2 |
| Pendle | 37 -> 35 | 13 -> 12 | 173 -> 176 | 0 -> 2 |
| Plume | 16 | 22 | 161 | 0 -> 1 |
| Pyth | 10 -> 9 | 9 -> 1 | 110 -> 119 | 1 -> 6 |
| Sky | 66 -> 65 | 70 | 166 -> 167 | 0 -> 1 |

The 7 cells that were VERIFIED:

- Near, A1: Detail — Settlement leg: P2P transfer volume Q0 ($)
- Aave, A3: Umbrella staked $
- Pendle, A3: Share of staker distributions to VIRTUAL balances
- Pendle, A3: Tokens locked — cross-check (protocol dashboard)
- Ether.fi, Pyth and Sky, Master: Turnover = 30d volume ÷ market cap (x)

This is the fixture build only. `done_check` on Jake's store reads his store's own queue, which did not change.

## 6. The measuring-point guard

`python measuring_guard.py --compare tests/fixtures/guard_baseline.json`, before and after: the output is identical.
2 violations, both OriginTrail's FREE FLOAT (tokens) headline lines (A2 and CP), as expected. Sanity's lost headlines
on the same build: the same 2 hits. `tests/fixtures/guard_baseline.json` was not edited.

## 7. Proof of (a): a re-dump of X never changes what Y contributes

**At the store, every project, two kinds of later run.** For each of the 20 dumps Z, in memory, Z's dump gains a later
run of 2026-12-05 05:30. Two kinds:

- *again*: the later run logged Z's lines again and raised the same review rows again.
- *quiet*: the later run logged Z's lines again and raised no review row.

Then every dump is loaded and `store.review_queue()` is compared per project with the store as dumped.

| loader | later run | other projects whose review rows changed (worst of the 20) | Z's own rows |
|---|---|---|---|
| with the fix | again | **0** | the same rows (Aerodrome and Uniswap: 0 to 1, their own flag raised again) |
| with the fix | quiet | **0** | none (the latest run raised none) |
| aac41a9 | again | 2 (OriginTrail and Solana lose their rows) | Z's rows appear |
| aac41a9 | quiet | 0 | unchanged: the older run's rows stay |

40 simulations with the fix: 0 other projects changed in every one.

**At the workbook, two full builds with the fix**, each compared with the build of section 3:

| simulated re-dump | cells changed, all 20 projects | Data tab | Coverage tab | Review Queue tab |
|---|---|---|---|---|
| Chainlink, later run with the same flags | 0 | same rows | same rows | same rows |
| Solana, later run with no flags | 0 | Solana's 1 row (`review` back to `ok`) | Solana's line and ALL | Solana's row gone |

In the Solana case no other project's row changed on any tab. The rows listed after Solana's on the Review Queue tab
moved up one line, so the row number inside their Change formula changed; their content is the same.

**Each dump alone.** Each of the 20 dumps and the 6 dumps of `fixtures/vintage_20261009` was loaded alone with both
loaders. `store.review_queue()` returns the same rows before and after for all 26. So no single-project build changes.

(b) Older runs are not brought back: the *quiet* rows above, and Aerodrome and Uniswap in the full build (0 rows; their
newest flag is from a run that later runs did not repeat).

(c) The live path: `store.py` is not changed, and the shared run id exists only in a store written by the loader.

## 8. Tests

New, only what the fix needs: `tests/test_r42b_review_per_dump.py`, 2 tests, hand-built dumps, no workbook build.

- a later dump of one project never changes the review rows another contributes (later run with other flags, later
  run with none, an exempt dump with rewritten run-log ids, load order)
- the dump's rows stay verbatim, the shared run is the dump's latest run only, and a flag counts once as a morning read

Run (`pytest -p no:cacheprovider -n 2 --dist loadgroup`), the files that build from several dumps:

| batch | files | result |
|---|---|---|
| 1 | test_r42b_review_per_dump, test_r7d_round, test_pr1_freeze, test_pr1_status, test_pr1_revenue, test_pr1b_circ, test_pr3b_maple_fluid | 89 passed, 1 failed |
| 2 | test_pr4_morpho, test_pr4c, test_r20_arch, test_r20_float, test_r7c_round, test_round_p1, test_round_p2e2 | 135 passed, 1 skipped |
| 3 | test_round_p2e34, test_round_p2e_ranks, test_round_p3_1, test_round_p3_2, test_round_p3_a2, test_round_p4_q5, test_round_p5_1c_flows, test_shared_build | 88 passed, 3 failed |
| 4 | test_friday_check, test_highlights, test_round_p3_5, test_round_p4_q3 | 103 passed, 1 failed |
| 5 | test_round_p4_q8, test_round_g8, test_round_g9, test_round_p3_6 | 88 passed, 2 failed |

503 passed, 1 skipped, 7 failed. `test_pr1_freeze` passes for all 18 frozen projects. No pin tripped because of this
change, so no pin was updated. The 7 failures, none from this change:

- **3 are the guard's two standing OriginTrail lines** (section 6, the same before the fix):
  `test_friday_check::test_integration_fixture_build_runs_every_check`,
  `test_round_g8::test_0_measuring_point_guard_on_the_fixture_store`,
  `test_round_p3_6::test_the_guard_reports_no_violation_and_the_same_headlines`.
- **1 is Hyperliquid's record of R42 lane HE**: `test_r7d_round::test_b_sky_and_hyperliquid_are_frozen_with_their_rounds_moves_on_record`.
  Two Hyperliquid cells (`reader|Business|TVL change, selected period`, `reader|Summary|What changed`) carry a later
  declared step of 2026-12-03 while the baseline holds the earlier value. This lane changed nothing of Hyperliquid's.
- **3 came from how I ran the batches, not from the code**: `test_round_p2e_ranks` (2) and `test_round_p4_q5` (1) in
  batch 3 read the shared build from the disk copy batch 1 had made. In a process that did not make the build,
  `reader.parked_reason("Aerodrome")` reads today's date instead of the build's as-of, and Aerodrome is parked on
  2026-10-13 but not today. Run again with the build made in the same process: both files pass, 18 passed.

`test_round_g9` (the guard build without probes) passes. `test_highlights` passes.

No full gate was run.

## 9. Open

1. **A store that holds only a dump whose latest run raised nothing.** Aerodrome alone, or Uniswap alone, still reads
   that dump's newest older run (1 row each). The store has no way to return an empty queue without a row to carry the
   run id, and I did not invent one. This is as it was at aac41a9, and no single-project build changed. The full build
   is right: 0 rows for both.
2. **A run that is not a full run, after the last full run.** The rule reads any later run-log line as a later run. If
   Jake ran a single command with its own run id (a backfill, for example) after the last full run and then dumped, the
   project would contribute no review rows, where his store would still show the full run's. The dump does not say
   which kind of run wrote a line. None of the 20 dumps is in this case.
3. **The gap report has the same shape, and it is not touched here.** `store.gap_report()` also reads one run. The
   exempt dumps are handled at dump time (`exempt_dump.py`). But 7 dumps of the vintage were taken before its last run
   (Aethir, Ether.fi, Fluid, Hyperliquid, Morpho, Sky, Uniswap: run ids of 12:13 and 16:19). Their 40 gap rows are not
   read by the build, today and at aac41a9. The frozen baselines were written in that state. The same loader fix
   would work, but it would move gap-driven texts on frozen projects. Jake decides.
4. **The Coverage numbers of the fixture build fall** (section 5: VERIFIED 666 to 659, VERIFIED (derived) 775 to 716).
   They are the flags Jake's runs raised. Nothing is loosened to hide them.
5. **Three tests depend on which process made the shared build** (section 8, the last bullet). Not from this change.
   On a later day than the build's, a worker that reads the disk copy fails `test_round_p2e_ranks` (2) and
   `test_round_p4_q5` (1).
6. **Hyperliquid's record test fails** (section 8). It belongs to R42 lane HE's two declared moves, which this lane
   did not touch. I did not run it at aac41a9; the two declarations and the baseline are the same there.
