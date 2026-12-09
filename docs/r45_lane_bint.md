# R45 lane B-int: the three reader lanes as one reader

Branch `worktree-agent-af5a285672d2c3700`, from `claude/post-freeze` at dcbe3e8. Not pushed.

## 1. What was merged

- B-core 2fc2ed9, B-home d2d4bff and B-project 6aeb800, in that order, each as a merge commit.
- `reader.py`, `_mcap_basis` and `config.MCAP_BASIS_NOTE` from 19f6133 are kept. `config.py` keeps both blocks.
- `reader_layout.PAGE_HOOKS` now runs `reader_home.add_front` and `reader_project.add_project`. The siblings' own
  edits to `apply_layout` are gone.
- Tab order: Home, Leaderboards, Project, All projects, Chains (A1), Networks (A2), Pays holders (A3),
  Burns tokens (A4), Compare, Business, Charts, Glossary, Start here, Project notes. Home opens first.
- B7, the regrouping of the category pages, was not done.

## 2. What was reconciled

- The temporary Data labels in `reader_home.py` and `reader_project.py` are gone. Both read `reader_labels`.
- The local word maps are gone: `CODE_WORDS`, `DESTINATION_WORDS` and `WAIT_WORDS` in `reader_project.py`, and the dash
  codes in `reader_home.py` and in `r45_rename_home.json`. The missing wording moved into `reader_words.py`, section 4.
- One annualised revenue: `reader.s13_annualised`. One fixed change: `reader.fixed_change`. Home, Leaderboards, Project
  and All projects all read them.
- `reader_home.CONCEPTS` and the Leaderboards "By category" table find moved columns through `reader_handover.resolve`.
- Start here carries `reader_boards.provisional_lines(ctx)`: one line per freeze date, then the provisional projects.
- Links name the new tabs: "Open Compare", "Open All projects".
- The Project header shows the plain category name from `reader.CATEGORY`.
- The two thin white lines on the Home render were page breaks of the stitched PDF, not cells. The render tool now
  exports one page sized to the content, and the lines are gone.

### Where two pages disagreed before they were unified

Measured on the lanes' own builds, for the 20 projects.

- Annualised revenue and annualised holder revenue: Project and Home agreed on every project where both had a number.
- Price change over 30 and 90 days: Project and Home disagreed on six projects. They are Solana, Plume, World Mobile,
  OriginTrail, Aave and Pyth. Project measured to the series' own last day, which the append fixtures put in
  December. Home measured to the as-of day. Example, Solana 30 days: Project -25.3%, Home +3.8%. All pages now measure
  to the as-of day.
- Revenue change for a monthly series: Home gave none, Project compared 30-day sums, All projects compared the last
  whole month with the month before. All pages now use the All projects rule.

## 3. Parent review of All projects

1. The Token column is wider on every table tab. MORPHO and VIRTUAL no longer run into the next column.
2. A number that carries a status in its format now shows the short number where the column is narrow. The status is
   the first line of the hover note. Example: Fluid's holder value yield shows 0.0%, and the hover opens with
   "Status: halted since 2026-05-11."
3. A dated label shows short where the column is narrow. "waiting on data until 2027-01-31" shows "waiting on data".
   The hover opens with the full label. 27 cells of the old reader are shown this way.
4. A change that cannot be worked out is a grey dash on All projects, Home, Leaderboards and Project. The reason is on
   hover on the three table pages. The Project page is driven by one dropdown, so a hover note cannot follow the
   project there. Its footer says what the dash means.
5. The 11 provisional projects on All projects sit in a row group under the divider, closed by default. The filter
   covers the 20.
6. Multiples such as 6530.9x fit their column.
7. "Updated" shows dates after the as-of day for Solana, OriginTrail, Aave, Pyth and World Mobile. That is the Data
   tab's own last day, from the append fixtures.

## 4. The handover proof

`python r45_equivalence.py --old <baseline reader> --new <merged reader>`. Output: `docs/r45_equivalence.txt`.

- Old cells: 5,968. Keys renamed: 5,294.
- Equal: 4,539. Codes relabelled: 1,083, of which 27 show the label short with the full label in the hover.
- Found under an alternate key: 44. Old Highlights cells that quote a table cell, found under the new key: 81.
- Old Highlights cells found by value on Home or Start here: 83. Stated in a Start here sentence: 42.
- Not equal: 96. Every one is listed in the output file. The groups:
  - 31 "In one line" sentences of the old Leaderboard. They are rewritten in plain words.
  - 11 "As-of date" cells of the provisional projects. Leaderboards lists only the 20.
  - 1 rank: Aerodrome read "unranked" on the old Leaderboard and reads "parked" now.
  - 53 old Highlights cells: the title, the as-of line, two lines quoted from About, five "Open ..." links,
    one caveat that said "see Comparison", the coverage table's 15 labels, the heading and two column labels of the
    table of projects without a rank, its 24 reason texts, and the footer.
- The five old Highlights cards are all on Home as Insights, with the same quoted cells: Sky, Uniswap, Near, the
  Dilution league and the Fairness league.

## 5. The audit workbook

Compared with the shared baseline `audit.xlsx`, values and comments, 1,293,616 filled cells.

- 0 moves. Compared in place, 366 cells differ. One is the Run Log line with the build time. The other 365 are on the
  Data tab, on 93 rows that sit in a different order. Compared as a set of rows the Data tab is identical: 0 rows only
  in the baseline, 0 rows only in the new build. Every other sheet has 0 differences.
- The cause of the unstable order is `build_workbook.py`, `_burn_since_views`, line 2107:
  `for m in set(legs) | {"pool_release_tokens"} | extra | set(config.BURN_SINCE_OUTFLOWS.get(name, ())):`.
  It walks a set of strings. Python orders such a set differently in each process. Lines 2114 to 2116 add
  `groups[(name, f"{m}_sinceburn")]` in that order, and line 2963 writes the Data tab in the order of `groups`.
  Not fixed here: it is audit code.

## 6. The daily run and the read-only checks

- `windows/daily_run.ps1` runs adc_check, token_metrics, near_lockups_weekly, check_offline_items,
  credibility_report, credibility_history, daily_summary, history_gaps and export_snapshot. None of them opens the
  reader workbook. `token_metrics.py` only calls `reader_layout.print_report`.
- `done_check.py`, `friday_check.py`, `headline_check.py` and `contradictions.py` are not on the daily path. They are run
  by hand. They were ported all the same, because the next freeze needs them.
- The port. The look now writes a hidden sheet `_asbuilt`. It holds, for every table cell the look reworded, the code
  and the note as the reader wrote them. `reader_handover.as_built(wb)` puts them back in memory. The checks call it
  after they load the reader, so they judge the codes and the reasons they judged before. Moved columns are found by
  header on Compare. No bound, tolerance or rule changed.
- `done_check.py`: ported. On the baseline with the old code it prints 503 detail lines. On the merged build it prints
  those same 503 lines and 82 more. The 82 are all on All projects columns the old Summary did not have: the two
  multiples, Price, Revenue, Holder revenue and Updated. Solana and Aave turn from READY to NOT READY because their two
  multiples read n/a with a reason the check does not accept. The result is 2 READY, 28 NOT READY, 1 PARKED against
  4, 26, 1. The check was left strict. Jake decides whether the new columns count.
- `headline_check.py`: ported. 434 lines on both builds. 44 lines differ, each only by a relabelled code.
- `contradictions.py`: ported. It finds 0 on both builds. Before the port it read no tab of the new reader at all.
- `friday_check.py`: ranks, blank cells, parked rows and comments are ported and pass. Two findings stand. The header
  check finds two headers over 35 characters: "Free-float market cap ÷ holder revenue" on All projects and "Buying
  pressure on float, % a year (moved)" on Compare. The About coverage check is not ported: the coverage block on Start
  here has a new shape and the check needs to be rewritten for it.
- `measuring_guard.py` and `project_freeze.py` were adapted by B-core. `project_freeze.py` now freezes a short label as
  its full label, so the date is still compared.

## 7. Stored values and NA()

- `workbook_values._CELL` now accepts `<v></v>` as well as `<v/>`. It is a strict widening.
- With the standard-library writer, the old and the new matcher both store 5,796 of 5,796 values and the two files are
  identical in every part.
- This machine has lxml 6.1.3, which writes `<v></v>`. The repo's requirements do not list lxml. Jake's laptop most
  likely writes `<v />` through the standard library, unless lxml came with another package.
- Plain `python recalc_check.py` on the merged reader: 5,796 formulas, 0 mismatches, 0 errors.
- NA(): `recalc_check.py` was not changed. The Project page stores Ethereum as the dropdown default when its three
  line series are full, and otherwise the first project whose series are full. The saved file then holds no error
  value. A chart gap still appears when the reader picks a project with a shorter series. Nothing unstored is drawn.

## 8. Checks

- `python project_freeze.py --compare all`: 0 undeclared moves on all 20 projects. A first run found 3 on Plume.
  They were three dated labels shown short. The freeze compare now reads the full label, and the rerun is clean.
- The three float test files: 31 passed.
- `python measuring_guard.py --compare tests/fixtures/guard_baseline.json`: 0 violations.
- Build time on this shared machine. Baseline code: 480 s, reader step 15 s. Merged code: 240 s, reader step 19 s.
  An earlier merged run took 480 s. The machine was shared with other lanes, so only the reader step is comparable.
  The parent's figure before was 555 s and 11 s.

## 9. Tests

The six files were run once: 49 passed, 74 failed, in 23 minutes. `test_own_checks.py` passed whole. No pin was
repinned. The 74 are not single values to repin. Each asserts the old Highlights tab, the old light look, the old tab
names or the old Summary layout, and needs to be rewritten for the new reader. The list is at the end of this file.

## 10. Not built as written

- Project notes stays as a tab, after Start here. Nothing is deleted from the reader.
- The 11 provisional projects stay on All projects, in a closed row group. The brief says 20 rows.
- A hidden sheet `_asbuilt` is added for the read-only checks.
- Start here groups the freeze dates on one line per date.
- The confidence decimal stays in Compare's closed group. It was never in the audit file.
- Revenue 30d is a dash for Ethereum, Aerodrome and Aethir. Ethereum misses 3 days. The other two are stored per
  epoch or per week.
- In-cell bars are block characters, not data bars.
- A yield, a monthly series and an epoch series show a level with a dash for the change.
- On the Project page: levels are text with a numeric twin on the helper. Yield cards take a 90-day change from the
  audit's Trajectory rows. The tint sits on the number row only. Notes show at most 6 rows. Waiting on shows at most
  6 lines and a count. The page has no hyperlinks. The revenue chart says "per bar". A dash on a change has no hover.
- Aerodrome's rank reads "parked" on Leaderboards.
- B-core's commit stages 1 and 2 are one commit.
- Two headers are longer than 35 characters.
- The About coverage check of `friday_check.py` is not ported.
- `token_metrics.py` still prints the word "Highlights" in one log line.

## 11. Tests that still fail

- `test_highlights.py::test_synthetic_all_nine_cards_render_in_order_and_the_tab_is_first`
- `test_highlights.py::test_synthetic_the_printed_card_shows_label_and_the_value_as_displayed`
- `test_highlights.py::test_synthetic_a_failed_card_is_omitted_and_the_rest_reflow`
- `test_highlights.py::test_synthetic_card_three_is_about_the_highest_project_whoever_it_is_and_says_so`
- `test_highlights.py::test_synthetic_conditional_clauses_follow_the_quoted_cells`
- `test_highlights.py::test_p3_8_the_clauses_follow_the_quoted_cells_on_the_synthetic_reader`
- `test_highlights.py::test_p3_8_c2_reads_a_holder_value_yield_of_zero_and_shows_net_holder_yield_as_a_chip`
- `test_highlights.py::test_p3_8_c9_lists_every_numeric_net_holder_yield_sorted_as_formulas_parked_left_out`
- `test_highlights.py::test_p3_8_c9_caveat_names_a_few_codes_and_counts_many_by_formula`
- `test_highlights.py::test_p3_8_c9_is_omitted_with_fewer_than_three_numbers_and_listed`
- `test_highlights.py::test_synthetic_card_conditions_decide_each_card`
- `test_highlights.py::test_synthetic_fewer_than_five_cards_writes_the_floor_statement_listing_each_failed_condition_with_values`
- `test_highlights.py::test_synthetic_a_missing_cell_omits_its_card_with_the_reason`
- `test_highlights.py::test_synthetic_every_number_is_a_formula_with_the_source_cells_format_and_no_typed_number`
- `test_highlights.py::test_synthetic_found_by_header_and_row_not_by_address`
- `test_highlights.py::test_synthetic_the_only_fills_are_the_source_cells_confidence_fills`
- `test_highlights.py::test_synthetic_each_chip_carries_a_comment_naming_its_source_and_the_card_a_link`
- `test_highlights.py::test_synthetic_no_string_on_the_tab_dates_it_or_refers_to_an_earlier_build`
- `test_highlights.py::test_synthetic_parked_projects_are_in_no_card_and_no_table_only_in_the_coverage_block`
- `test_highlights.py::test_synthetic_coverage_block_copies_abouts_table_by_formula`
- `test_highlights.py::test_synthetic_c8_sorts_at_build_time_and_leaves_parked_out`
- `test_highlights.py::test_synthetic_a_chip_that_evaluates_to_an_error_or_blank_fails_the_build`
- `test_highlights.py::test_synthetic_a_code_in_a_chip_is_shown_as_the_code_not_as_a_number`
- `test_highlights.py::test_apply_layout_adds_highlights_first_then_the_look`
- `test_highlights.py::test_apply_layout_below_the_floor_keeps_the_tab_with_the_statement`
- `test_highlights.py::test_a_second_highlights_sheet_is_refused`
- `test_highlights.py::test_b_the_reader_has_highlights_first_and_the_fixture_cards`
- `test_highlights.py::test_fixture_cards_every_number_is_a_formula_and_the_text_is_clean`
- `test_highlights.py::test_d_the_production_floor_of_five_is_not_met_on_the_fixture_numbers_and_lists_the_conditions`
- `test_round_p4_q8.py::test_highlights_first_then_the_tabs_in_the_layout_order_and_project_notes_present`
- `test_round_p4_q8.py::test_the_look_is_applied`
- `test_round_p4_q8.py::test_the_floor_statement_when_fewer_than_five_cards_render`
- `test_round_p4_q8.py::test_the_reader_tabs_hold_the_same_values_as_without_the_layout`
- `test_round_p4_q8.py::test_friday_checks_pass_on_the_one_reader`
- `test_round_p1.py::test_p1_1_two_files_the_reader_tabs_in_order_and_the_audit_file_whole`
- `test_round_p1.py::test_p1_2_headers_are_short_plain_and_defined`
- `test_round_p1.py::test_p1_2_a_value_cell_is_a_number_or_one_short_code`
- `test_round_p1.py::test_p1_5_the_selector_drives_the_period_columns_live_custom_included`
- `test_round_p1.py::test_p1_6_each_group_is_ranked_by_its_key_and_the_unmeasured_rank_last`
- `test_round_p1.py::test_p1_9_every_headline_shown_on_the_reader_equals_its_audit_value`
- `test_round_p1.py::test_p1_9_the_column_map_names_every_master_and_a3_column`
- `test_round_p1.py::test_p1_8_a3_blocks_in_order_and_the_rest_in_four_collapsed_groups`
- `test_round_p1.py::test_p2a_tabs_in_order_and_nothing_blank`
- `test_round_p1.py::test_p2a_a1_no_measured_key_reads_unranked_and_a_parked_project_is_outside_the_ranks`
- `test_round_p1.py::test_p2a_a2_a_blank_audit_cell_reads_a_code_with_its_reason`
- `test_round_p1.py::test_p2a_a3_a_payout_above_one_says_what_funds_the_excess`
- `test_round_p1.py::test_p2a_a4_a_status_driven_zero_keeps_its_zero_and_shows_the_status`
- `test_round_p1.py::test_p2a_a5_a_pre_minted_zero_net_supply_change_says_releases_are_dilution`
- `test_round_p1.py::test_p2a_a7_what_changed_follows_the_selector`
- `test_round_p1.py::test_p2a_b_archetype_tabs_are_built_like_a3_with_their_keys`
- `test_round_p1.py::test_p2a_b_comparison_is_sorted_by_net_holder_yield_and_marks_the_archetype`
- `test_round_p1.py::test_p2a_b_business_shows_constant_price_growth_for_protocols`
- `test_round_p1.py::test_p2a_c_about_describes_the_file_as_it_is`
- `test_round_p1.py::test_p2a_e_the_column_map_places_every_new_tab_column_and_every_number_names_its_source`
- `test_round_p1.py::test_p2b_3_hyperliquid_a4_key_is_blocked_with_each_legs_covered_days`
- `test_round_p1.py::test_p2b_4_a1_interim_fees_over_issuance_beside_the_unchanged_rank_key`
- `test_round_p1.py::test_p2c_7_every_value_cell_comment_opens_with_a_plain_sentence`
- `test_round_p1.py::test_p2c_8_about_coverage_counts_equal_the_summary`
- `test_round_p1.py::test_p2c_3_4_aerodrome_park_statement_audit_only_and_parked_headlines`
- `test_reader_look.py::test_invariance_values_comments_formats_and_existing_fills`
- `test_reader_look.py::test_only_allowed_fills_were_added`
- `test_reader_look.py::test_tab_order_colours_and_hidden_last`
- `test_reader_look.py::test_highlights_goes_first_and_gets_teal_without_content_change`
- `test_reader_look.py::test_frozen_panes_gridlines_zoom`
- `test_reader_look.py::test_header_title_bands_and_body_font`
- `test_reader_look.py::test_sign_colour_rules_on_matching_columns_only_and_no_fill`
- `test_reader_look.py::test_data_bars_only_on_the_three_comparison_columns`
- `test_reader_look.py::test_missing_bar_header_is_reported`
- `test_reader_look.py::test_codes_grey_italic_centred_and_numbers_untouched`
- `test_reader_look.py::test_token_format_only_where_it_was_plain_thousands`
- `test_reader_look.py::test_idempotent`
- `test_r17_round.py::test_b_no_frozen_project_has_a_not_verified_cell`
- `test_r17_round.py::test_d_frozen_projects_are_ranked_in_their_archetype_and_the_rest_are_provisional`
- `test_r17_round.py::test_d_the_leaderboard_is_first_in_the_look_and_no_tab_the_freeze_reads`
