# R42c — lane GR: gap reports per dump

Jake 2026-12-04, approved: "Gap reports per dump: APPROVED. Apply the same fix as the review flags. Declare each text
move it causes on the frozen projects."

Branch from `claude/post-freeze` 8d72c75. Nothing was pushed. No fixture was edited. No laptop step is needed.

## 1. The defect

The same as R42b lane RF found for the review flags (docs/r42b_lane_rf.md, open item 3). `store.Store.gap_report()`
returns the gap rows of ONE run id: the run of the newest row in the table. A store built from the dumps holds gap rows
of different runs. Each dump holds the project's gap rows of the latest run that wrote any (`dump_fixture.py`), and every
dump holds exactly one gap run:

| run id of the dump's gap rows | dumps |
|---|---|
| 20261013T211210Z-072f49 (the vintage's last run, or an exempt dump rewritten to it by `exempt_dump.py`) | Aave, Aerodrome, Chainlink, Ethereum, GEODNET, Maple, Near, OriginTrail, Pendle, Plume, Pyth, Solana, World Mobile |
| 20261013T161909Z-6924da | Aethir, Ether.fi, Hyperliquid, Sky, Uniswap |
| 20261013T121326Z-186d5e | Fluid, Morpho |

The build read the 072f49 rows only: 81 rows from 13 dumps. The 40 rows of the other 7 dumps were never read. And a
dump with a newer run id that was not rewritten would drop every other dump's gap rows. `exempt_dump.py` avoided that by
giving an exempt dump's gap rows the vintage's run id; it did nothing for the 7.

## 2. The design

The same fix as RF, in the loader `tests/real_dump.py`, under the same shared run id and timestamp:

- `to_store(payload, db)` writes the dump's gap rows verbatim, as before.
- It then writes the gap rows of that dump's own latest run once more under `LATEST_GAP_RUN` / `LATEST_GAP_TS`. These
  are `LATEST_REVIEW_RUN` / `LATEST_REVIEW_TS` (`"DUMP-LATEST-RUN"`, `"2199-12-31T23:59:59Z"`): one id for both
  per-run tables. `latest_run_id` is read per table, so sharing the id is safe.
- `store.gap_report()` then finds that run as the newest and returns each project's own last gap report.
- `latest_run_gaps(payload)` picks the rows. RF's rule is now one function, `latest_run_rows(payload, table)`, used for
  both tables (`latest_run_review` is unchanged in what it returns).

Which rows: the dump's newest gap run, compared by timestamp (an exempt dump's run ids are rewritten, its timestamps
are kept). Only if that run is the dump's latest run. A run writes its gap rows last (`token_metrics.py`:
`record_fetch` for every line, then `record_review`, then `record_gaps`), so a run-log line stamped later than the gap
rows is a later run that wrote none for the project. The project then contributes none. Older rows are never brought
back. Fluid and Morpho are this case: their 16:19 run logged 39 and 51 lines and wrote no gap row, so their 12:13 rows
are not read.

Why a copy and not a restamp. Nothing in the build reads a gap row's run id as a date (the only readers of the table's
run ids are `store.gap_report` and the store-only tools `run_triage.py` / `check_offline_items.py`, on Jake's store). A
copy is used anyway, as for the review rows: the dumped rows stay verbatim, and both per-run tables work the same way.

Untouched: `store.py` and the live path (Jake's store never holds `DUMP-LATEST-RUN`; `token_metrics` passes its own run
id). Every fixture, `tests/fixtures/guard_baseline.json`, every frozen baseline, `leaderboard.py`, Highlights.
`exempt_dump.py`: docstring only (its rewrite is no longer needed by the loader; it is kept).

Every loader goes through `to_store` (RF section 2): `tests/shared_build.py`, `project_freeze._build`,
`measuring_guard.build`, each test's own build, `real_dump.evaluate_real`. `friday_check.py` runs `measuring_guard.py`.

### What each dump contributes

| dump | gap rows of its latest gap run | read before | read after |
|---|---|---|---|
| Aave | 4 | 4 | 4 |
| Aerodrome | 14 | 14 | 14 |
| Aethir | 13 | 0 | **13** |
| Chainlink | 3 | 3 | 3 |
| Ether.fi | 1 | 0 | **1** |
| Ethereum | 1 | 1 | 1 |
| Fluid | 3 (12:13; the 16:19 run wrote none) | 0 | 0 |
| GEODNET | 2 | 2 | 2 |
| Hyperliquid | 18 | 0 | **18** |
| Maple | 4 | 4 | 4 |
| Morpho | 2 (12:13; the 16:19 run wrote none) | 0 | 0 |
| Near | 7 | 7 | 7 |
| OriginTrail | 12 | 12 | 12 |
| Pendle | 8 | 8 | 8 |
| Plume | 2 | 2 | 2 |
| Pyth | 5 | 5 | 5 |
| Sky | 2 | 0 | **2** |
| Solana | 7 | 7 | 7 |
| Uniswap | 1 | 0 | **1** |
| World Mobile | 12 | 12 | 12 |
| total | | 81 | 116 |

## 3. Before and after: the 18 frozen projects

One build with the code of 8d72c75's loader and one with the fix, both through `project_freeze._build` (the "before"
build ran the fixed checkout with `real_dump.latest_run_gaps` returning `[]`, which is exactly the loader of 8d72c75:
the gap copy is this lane's only code change). Every project's cells were read with `project_freeze.cells` and compared
with its baseline by `project_freeze.undeclared(base, now, config.FROZEN_MOVES.get(p, {}), config.frozen_revisable(p))`.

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
| Pyth | 350 | 0 | 0 | 0 |
| Sky | 499 | 0 | 0 | 0 |
| Solana | 423 | 0 | 0 | 0 |
| Uniswap | 489 | 0 | 0 | 0 |
| World Mobile | 454 | 0 | 0 | 0 |

Not frozen: OriginTrail 275 cells, 0 changed. Plume 339 cells, 0 changed.

**No cell moved on any project, value or text.** The reader workbook is unchanged in every cell.

## 4. Declared moves

None: there is no move to declare. The block `# ROUND 42c — LANE GR (gap reports per dump)` at the end of `config.py`
records the fix and this measurement as comments only.

RF expected the fix to move gap-driven texts on frozen projects. It does not: of the 35 rows now read, 28 are dropped
from the Gap Report because a current series is stored for them (`_gap_answered_by_store`), and the 7 that are listed
reach only the audit tabs below, none of which `project_freeze.cells` reads.

## 5. What else changed in the audit workbook

- **Gap Report tab**: 77 rows to 84. "gap row(s) dropped: a current series is stored": 21 to 49. 7 rows listed:
  - P2 decision, Ether.fi, `[open] OPEN NOTE (Jake, 2026-10-06) — was the 5,000,000 ETHFI into the top-up Safe BOUGHT
    ON A CEX?`
  - P2 decision, Hyperliquid, `[open] AQAv2 revenue accruing but not yet paid`
  - P6 uncovered, Hyperliquid: `burn_auction_tokens`, `burn_hyperevm_tokens`, `buyback_hypercore_asxn_tokens` (no
    sources.yaml entry)
  - P5 answered, Sky, `locked_tokens_dashboard` (entry deliberately disabled)
  - P5 answered, Uniswap, `[config] share-of-fees-burned`
- **Data tab**: 4 rows, the 4 P6/P5 series above (Hyperliquid 3, Sky 1). None holds a value. Their windows read
  "n/a — Data: gap — <reason>" where they read "n/a — Data: no rows stored"; status `missing` to `gap`; "Why not green"
  "no value in the store" to "unresolved — see the Gap Report"; the Note carries the gap's reason and fix. (The tab's
  other changed cells are two `*_sinceburn` rows per project in swapped order, the same rows; build-to-build order, not
  from this change.)
- **Coverage tab**: the gap columns only. ALL: Gap P5 12 to 14, Gap P6 38 to 41. Hyperliquid Gap P6 0 to 3. Sky Gap P5
  0 to 1. Uniswap Gap P5 0 to 1. No status count moved (VERIFIED, MISSING and the rest are the same).
- **Run Log tab**: the same scoreboard lines carry those gap counts.

This is the fixture build only. Jake's store reads its own latest run's gap report, which did not change.

## 6. The measuring-point guard

`python measuring_guard.py --compare tests/fixtures/guard_baseline.json`, before and after: the output is identical.
2 violations, both OriginTrail's FREE FLOAT (tokens) headline lines (A2 and CP), as expected. Sanity's lost headlines:
the same 3 hits both times (the 2 OriginTrail lines, and Plume's BUSINESS 1, declared renamed by R42b lane PL).
`tests/fixtures/guard_baseline.json` was not edited.

## 7. Proof: a re-dump of one project never changes another's gap rows

**At the store, every project, two kinds of later run.** For each of the 20 dumps Z, in memory, Z's dump gains a later
run of 2026-12-05 05:30 under a NEW run id (not the vintage's):

- *again*: the later run logged Z's lines again and wrote the same gap rows again.
- *quiet*: the later run logged Z's lines again and wrote no gap row.

Every dump is loaded and `store.gap_report()` compared per project with the store as dumped.

| loader | later run | other projects whose gap rows changed (worst of the 20) | Z's own rows |
|---|---|---|---|
| with the fix | again | **0** | the same (Fluid 0 to 3, Morpho 0 to 2: their rows written again by the latest run) |
| with the fix | quiet | **0** | none |
| 8d72c75 | again | 12 or 13 (every other dump's rows drop out) | Z's rows only |
| 8d72c75 | quiet | 0 | unchanged: the older run's rows stay |

40 simulations with the fix: 0 other projects changed in every one.

**At the workbook, one full build with the fix**: Solana's dump given a later run under a new run id, which logged its
lines again and wrote a different gap report (its first row gone, one new row). Compared with the build of section 3:

- `project_freeze.cells`: 0 cells changed on all 20 projects.
- gap rows read: 116 both; every project's rows the same except Solana's.
- Gap Report tab: Solana's one row only. Coverage tab: Solana's line and ALL only. Data tab: Solana's 2 rows only.
- Review Queue tab: Solana's one flag gone (RF's rule: the later run raised no review row). The rows after it moved up
  one line; their content is the same.

## 8. Tests

New, only what the fix needs: `tests/test_r42c_gap_per_dump.py`, 2 tests, hand-built dumps, no workbook build.

- each dump contributes its own latest gap run whatever another holds (a later dump under a new id and under the
  vintage id, load order, a later run that wrote no gap row)
- the dumped gap rows stay verbatim, and the shared run is the store's latest

Run (`pytest -p no:cacheprovider -n 2 --dist loadgroup`), the loader tests, the freeze check and the files whose
dump builds read the gap report:

| batch | files | result |
|---|---|---|
| 1 | test_r42c_gap_per_dump, test_r42b_review_per_dump, test_pr1_freeze, test_round_f, test_round_g, test_r7c_round, test_overnight_ab5f2a9 | 123 passed |
| 2 | test_r21_burns, test_review_3500042, test_round_p1, test_round_p3_7, test_real_dumps, test_shared_build | 108 passed |

231 passed, 0 failed. `test_pr1_freeze` passes for all 18 frozen projects. No pin tripped, so no pin was updated. No
full gate was run.

## 9. Open

1. **RF's open items 1 and 2 hold for the gap rows too.** A store holding only Fluid's or Morpho's dump reads that dump's
   older gap rows (the store cannot return an empty report without a row to carry the run id); the full build is right
   (0 rows for both). And a later run-log line from a run that was not a full run would make a project contribute no
   gap rows. None of the 20 dumps is in that case.
2. **Hyperliquid's and Sky's gap rows are of their 16:19 run.** Their dumps' run logs and gap rows were kept from the
   older dump (R7C); their review rows run to 21:12. The build reads the latest gap run each dump holds. A re-dump would
   bring the 21:12 run's rows.
3. **`exempt_dump.py` still rewrites the gap / run-log run ids** of an exempt dump. The loader no longer needs it. It is
   harmless and was left as it is (the rewritten fixtures are frozen inputs).
