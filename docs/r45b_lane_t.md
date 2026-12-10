# R45b lane T: the old reader tests after the redesign (2026-12-10)

Jake's decision 4, verbatim: "The 74 old-reader tests: retire the ones that only pin the old layout. Keep any that
check a value, reading through the handover map. No new tests now. Hardening comes later."

**Short answer.** Of the 74 tests B-int listed, 29 are retired and 45 are kept. 43 of the kept tests pass. 2 fail, one
on a config value and one on old module code, and are listed below. A grep found 9 more files that read the old reader. They had 39
failing tests. 7 are retired and 32 are kept. 28 of those pass, 1 fails on its value, and 3 fail on audit or config
values that have nothing to do with the reader. No expected value, tolerance or bound was changed. No module was
changed. The audit workbook was not touched.

## 1. How a test was judged

- **Retired.** The test only pinned the old layout. That means tab names, tab order, the first tab, colours, fonts,
  number formats, column positions, block labels, header text, the old Highlights or Leaderboard tab, the About or
  Definitions text, or the old code text. It carries
  `pytest.mark.skip(reason="R45 retired: pinned the old reader layout (Jake 2026-12-10, decision 4)")`. Its code is
  kept as it was.
- **Kept.** The test checks a value: a number, a rank, a sign, a code with its reason, or a count of cards that met a
  rule. It now reads the new reader through the handover.
- **Mixed.** A kept test that also held layout asserts. The value asserts stay. Each layout assert is commented out
  with a one-line reason that says LAYOUT.

## 2. How a kept test reads the new reader

- `reader_handover.as_built(wb)` puts each table cell back as the reader wrote it. That brings back the old code
  text, the full notes and the old header of a moved column. friday_check.main reads the reader the same way.
- `reader_handover.find_tab` and `new_tab` find a tab by its old name.
- `reader_handover.resolve` finds a column that moved to another tab. For example, Summary's rank, key, payout ratio,
  period columns and What changed are now on Compare.
- `reader_handover.new_key` and `judge` read a frozen key and a code through the code-label map.
- The small helper `tests/r45_read.py` holds these reads for the shared-build files. It is not a test.
- Compare is one list sorted by net holder yield and has no archetype group rows. Two tests read a group as the old
  Summary showed it. They take the projects of one primary archetype by `reader._primary`, the rule the group rows
  were written from. friday_check already reads it this way.
- In `test_highlights.py` the old Highlights writer (`highlights.add_highlights`) still quotes `=Summary!A<row>` in its
  coverage block. That block is retired with the tab. So that the cards can be built at all, the synthetic workbook
  gets a hidden sheet named Summary. It holds the project names in column A and nothing else. No card can read a value
  from it.

## 3. The 74 tests B-int listed

| File | Failing before | Retired | Kept, passing | Kept, failing |
|---|---|---|---|---|
| test_highlights.py | 29 | 9 | 20 | 0 |
| test_round_p1.py | 25 | 7 | 18 | 0 |
| test_reader_look.py | 12 | 11 | 1 | 0 |
| test_round_p4_q8.py | 5 | 2 | 3 | 0 |
| test_r17_round.py | 3 | 0 | 1 | 2 |
| Total | 74 | 29 | 43 | 2 |

The total table counts test_r17_round's third test as kept and passing. Its tab-order assert is commented out.

Retired, by file:
- test_highlights.py: every number a formula with the source format; the only fills; chip comments and links; no
  dating word on the tab; the coverage block copies About; apply_layout puts Highlights first (two tests); a second
  Highlights sheet is refused; the fixture tab's formulas and text.
- test_round_p1.py: headers short, plain and defined; a value cell is a number or one short code (the old code text
  and the look of a code); the A3 blocks and collapsed groups; the archetype tabs built like A3; About describes the
  file; A1 interim fees beside the rank key (column positions and Definitions); the About coverage counts.
- test_reader_look.py: every test but the invariance test. They pin the old look's fills, tab colours, panes, fonts,
  bands, sign colours, data bars, code styling, token format and idempotence.
- test_round_p4_q8.py: the tab order; the look is applied.

Mixed, with layout asserts commented out:
- test_highlights.py: all nine cards (the tab's place, colour, page and title); a failed card reflows (the card
  places); C2's chip (its place and format); C9 and C8 tables (the format); the floor statement (the tab's text);
  found by header (the chip format); parked projects (the coverage block's rows); the fixture cards (the first tabs,
  the colour, the Charts count); the production floor (the removal of the Highlights tab).
- test_round_p1.py: two files (the reader's tab list); nothing blank (the tab list); unranked and parked (the parked
  grey); a status-driven zero (the status label in the number format); What changed (the selector's address in the
  formula text).
- test_reader_look.py: invariance. The fills, formats and new cells the look sets are retired. The tab title in A1 is
  skipped, since the new look writes each tab's title there. Values and notes are compared after as_built.
- test_round_p4_q8.py: the floor statement (the Highlights tab's text; the unmet cards are read from the run instead);
  the reader tabs hold the same values (the added sheets, the formats, the title rows and the Glossary and Start here
  text); the Friday checks (the About coverage block and the 35-character header rule).
- test_r17_round.py: the frozen leaderboard (the old Leaderboard tab's cells); the leaderboard is first (the tab order).

Kept and failing:
- `test_r17_round.py::test_b_no_frozen_project_has_a_not_verified_cell`. It checks config, not the reader. Plume is
  frozen and has a NOT_VERIFIED entry.
- `test_r17_round.py::test_d_frozen_projects_are_ranked_in_their_archetype_and_the_rest_are_provisional`. The ranks are
  never read. `leaderboard.rows_for` reads the literal tab "Summary" through xlcalc and gets #REF!. leaderboard.py is the
  old Leaderboard tab's module and is no longer built into the reader.

## 4. Other files that read the old reader

`grep` for the old tab names in `tests/` found 9 more files that read the built reader. Every other hit was on the
audit workbook, whose tab names did not change. `test_own_checks.py` passed in B-int's run.

| File | Failing before | Retired | Kept, passing | Kept, failing |
|---|---|---|---|---|
| test_friday_check.py | 13 | 2 | 11 | 0 |
| test_round_p2e2.py | 9 | 4 | 5 | 0 |
| test_round_p4_q5.py | 6 | 0 | 3 | 3, not reader |
| test_round_p2e34.py | 3 | 0 | 3 | 0 |
| test_round_p2e_ranks.py | 3 | 0 | 3 | 0 |
| test_round_p3_2.py | 3 | 0 | 2 | 1 |
| test_pr1_status.py | 3 | 1 | 2 | 0 |
| test_pr3b_maple_fluid.py | 2 | 0 | 2 | 0 |
| test_pr1b_circ.py | 1 | 0 | 1 | 0 |

- test_friday_check.py: retired the About-count negative and the 40-character-header negative. The two integration
  runs and the as-of run stand the About coverage check and the header check in as clean, as they already do for the
  guard and the scoreboard. The reader is read with as_built, as `friday_check.main` reads it. Expected messages name
  the tabs by their new names.
- test_round_p2e2.py: retired the block (c) test for the four tabs (block labels, header text, Definitions).
- test_pr1_status.py: retired the Summary formats test.
- test_round_p2e_ranks.py: the secondary test lost its font, row-order and About and Definitions asserts. On the new
  tabs there are no block labels, so the parked test reads the key in column C, the rank and the key's change.
- test_round_p4_q5.py: the Definitions asserts are commented out.
- test_pr3b_maple_fluid.py: the frozen key is read under its new key, and "blocked" through the code-label map.

Kept and failing in these files:
- `test_round_p3_2.py::test_p3_2d_chainlink_primary_a2_ranked_there_secondary_on_a1_and_a3`. It now reaches the value.
  A2's key holds the text "no emissions" with a numeric rank (R44), and the test sorts keys as numbers.
- `test_round_p4_q5.py::test_tradeable_float_leaves_out_the_held_buyback_and_takes_it_back_when_it_moves_out`. A unit
  test with no reader. The float reads None. Not touched.
- `test_round_p4_q5.py::test_fixture_float_buying_pressure_and_holder_value_unchanged`. The audit file only: Maple's
  holder value yield cell. Not touched.
- `test_round_p4_q5.py::test_the_a3_key_column_maps_to_its_own_concept_with_every_input_it_reads`. Config only:
  Plume's A3 key inputs. Not touched.

## 5. Runs and test time

Each build-heavy file was run twice at most.
- Run 1, two processes side by side: the nine shared-build files (663 s), and friday_check, r17 and the synthetic
  highlights tests (438 s).
- Run 2, three processes side by side: the nine shared-build files (727 s), friday_check, r17 and all of highlights
  (630 s), and test_round_p4_q8 (488 s, its one run).
- After run 2, five highlights tests and one p4_q8 test still failed on layout. They were fixed. The four synthetic
  highlights tests were rerun alone, in 1 s. `test_d` of highlights and the p4_q8 value test were run as plain function
  calls on the files their run 2 built and left in pytest's temp folder. Both pass. No build was repeated for them.
- test_reader_look.py builds nothing. It ran four times, about 3 s each.
- The summed test time is about 49 minutes. The wall time is about 24 minutes, since the runs went side by side.
  Memory stayed above 10 GB available.
