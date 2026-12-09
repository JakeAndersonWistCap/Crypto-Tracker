# R45 lane B-home: Home and Leaderboards (2026-12-09)

Presentation only. The audit workbook does not change. No frozen cell moves.

## What was built

- `reader_home.py`. The Home tab, the hidden helper sheet `_home`, and the Model both tabs read.
- `reader_boards.py`. The Leaderboards tab and `provisional_lines(ctx)`.
- `reader_layout.apply_layout` now calls these two. It no longer calls `highlights.add_highlights` or
  `leaderboard.add_leaderboard`. After the look it puts Home first and Leaderboards second.
- `highlights.py` and `leaderboard.py` are not edited. Home's Insights uses `highlights.build_cards`,
  `highlights.floor_lines` and `highlights.report_lines`. The card rules and the floor of 5 are untouched.
  `leaderboard.py` is no longer called by the build. Its tests still import it.
- Renders: `docs/r45_renders/home.png` and `docs/r45_renders/leaderboards.png`.
- Rename map: `tests/fixtures/r45_rename_home.json`.

## How a number gets onto the pages

- A number that a reader table tab already shows is a formula on that cell.
  The cell is found by the audit column it reproduces, then by header text. See `reader_home.CONCEPTS`.
- A number worked out here is a formula on `_home`. `_home` has one row a project.
- A 30-day or 90-day change is worked out at build time from the stored daily series and written as a value.
- A flow's change is the last N days held against the N days before. It needs every day of both windows.
  Each project's window ends on its own last complete day.
- Where a day is missing the page shows the level and a grey dash for the change. The reason is on hover.
- A change whose earlier window sums to 0 shows the level only. It never shows 0%.
- Revenue is the S13 revenue line only. Holder revenue is the S13 holder revenue line only.
- Annualised means the Comparison 90-day cell × 365 ÷ the days its series covers.
  The days come from the audit Data tab, "Q0: days of the 90 the series existed for". Summary annualises the same way.

## The five number cards

| Card | Level | 30-day and 90-day change | 12-month chart |
|---|---|---|---|
| Revenue, all projects, annualised | Sum of `_home!D`: Comparison "Revenue (S13), 90 days" × 365 ÷ covered days. 16 of 20. | Sum of each project's S13 revenue series over the last N days ÷ the N days before. 11 projects at 30 days, 10 at 90. | Weekly sums, 10 projects with every day held. |
| Paid to holders, annualised | Sum of `_home!G`: Comparison "Holder revenue (S13), 90 days" × 365 ÷ covered days. 16 of 20. | Same rule on the S13 holder revenue series. 12 projects at 30 days, 11 at 90. | Weekly sums, 11 projects. |
| Share of revenue reaching holders | Sum of `_home!G` ÷ sum of `_home!D`, over the projects with both lines. 16 of 20. | Share over the last N days minus share over the N days before, in percentage points. 10 projects at 30 days, 9 at 90. | Weekly share, 8 projects. |
| New supply, $ a year | Sum of `_home!N`: the audit CP tab's six "Outflow (a) to (f), $ a year" cells. A project counts when its "Dilution, % of market cap" is a number. 11 of 20. | Sum of the stored `outflow_a..f_usd` daily series. 13 projects. | Weekly sums, 6 projects. |
| Paying holders more than they dilute | `COUNTIF` of net holder yield above 0 on `_home!Q`. It reads "1 of 20". | Level only. | None. The card lists the names. |

- Card 5 treats a project with no net holder yield as not counted. It is not counted as paying and not as diluting.
  The card says "9 have no number" and the hover names them.
- Card 5 is level only because net holder yield is worked out on one 90-day window in the audit file.
  It is not stored as a daily series.
- Aave, Pyth, Solana and World Mobile have no S13 line on this build. They show a dash and are left out of the totals.
- Maple and Sky revenue are monthly. Aerodrome's lines are weekly epochs. They are in the level and not in the change.
- For Ethereum and Chainlink the revenue and holder revenue lines are one series. The share card's hover says so.

## The eight boards

| Board | Value | 30-day change |
|---|---|---|
| Biggest businesses | `_home!D`, revenue annualised. Carries the tint of the Comparison cell. | Revenue, last 30 days ÷ the 30 before. 10 of 16. |
| Fastest growing | `_home!T`. S13 revenue series, last 90 days ÷ the 90 before. Computed here. Tagged "lumpy" by `config.LUMPY_SHARE`. | Growth today minus growth 30 days earlier, in points. 8 of 9. |
| Pays holders most | `_home!O`, the "Holder value yield" cell. | Level only. |
| Fairest after dilution | `_home!Q`, the "Net holder yield" cell. | Level only. |
| Least dilution | `_home!R`, the "Total dilution, % of float" cell. | Level only. |
| Cheapest on revenue | `_home!I` = Summary FDV ÷ revenue annualised. Computed here, no tint. | From `fdv_usd` and the revenue series. 9 of 15. |
| Cheapest on what holders get | `_home!M` = audit CP free float × CP spot price ÷ holder revenue annualised. Computed here, no tint. | From `free_float_tokens`, `price_usd` and the holder revenue series. 3 of 9. |
| Price movers | `_home!U`. `price_usd`, last day held ÷ 30 days earlier. | The column shows the 90-day price change. 20 of 20. |

- Boards 3, 4 and 5 are level only. The audit works each out on one 90-day window and stores no daily series of it.
- A project with revenue of 0 has no FDV ÷ revenue. A project with holder revenue of 0 has no board 7 ratio.
- Home shows the top five of each board. Boards 4 and 5 also show the bottom three.

## The feed

- The 8 biggest 30-day moves across revenue, holder revenue, new supply in $ and price. At most two a project.
- A flow whose 30-day window is lumpy by `config.LUMPY_SHARE` is left out.
- Holder revenue is skipped where it is the same series as revenue.
- A buyback status dated inside the last 30 days comes first. None is on the dump build.
- ACTION NEEDED lines are read from the top of the audit Run Log. None is on the dump build.
- Each project name links to its row on its category tab.

## How the old tabs map

Old Leaderboard. Every column is in the "By category" table at the foot of Leaderboards.

- Rank → Category rank. Unchanged.
- Project → Project. Unchanged.
- Key metric → Key number. A number is unchanged. A code reads a grey dash with the reason on hover.
  "no emissions" stays. "history filling - forms on 2028-03-30" reads "history filling".
- Holder value yield, Total dilution, Net holder yield → the same headers. Numbers unchanged. Codes read a dash.
- Confidence (share green) → Data. The value changes from a decimal to the Data label. All 20 cells.
- Freeze date → Start here, through `reader_boards.provisional_lines(ctx)`.
- As-of date → Price as of. Unchanged.
- In one line → In one line. Rewritten in plain words. All 20 sentences change.
- The 11 provisional rows leave the tab. `provisional_lines` names them in one line.

Old Highlights.

- Cards → Home, Insights. Same cards, same formulas, same Reading and Caveat text.
  A chip that held a code now reads a dash. Near's "Net holder yield" chip is the one case.
  A chip's number format is the theme's. The "· revenue" suffix is gone from the Uniswap revenue chip.
- Title, as-of line and the two lines quoted from About → not carried. They were formulas on About.
- Coverage table → not carried. It was a formula copy of About's block.
- "Projects without a rank" table → the reason is the hover note of the Category rank cell on Leaderboards.
  The rows of the 11 provisional projects are not carried. Their codes and notes stay on Summary.
- Footer line → replaced by the tint legend.

## Not built as written

- In-cell bars are block characters written at build time. Conditional-format data bars were not used.
- A change is level only for a monthly or weekly-epoch series. Lane A-R's table says Aerodrome can form a 30-day
  change from the audit's own 30-day sums. This page does not use them: 30 days is not a whole number of epochs.
- The fallback Data label in `reader_home.Model._fallback_label` is temporary. It reads the Summary row's tints.
- Tab order and tab names are left to lane B-core. The look still lists the old order.
- The stored-value step writes nothing in this container. The baseline reader has the same gap: 2,630 of 2,630.
  `workbook_values` matches `<v/>` and this openpyxl writes `<v></v>`. Not touched here.

## Checks

- Audit workbook against the shared baseline: 0 differing cells and comments.
  The Run Log's build-time stamp differs. Some Data rows sit in a different order with the same content by key.
- recalc_check on the reader with its stored values written: 3,157 formulas, 0 mismatches, 0 errors.
  The evaluator against LibreOffice on Home, Leaderboards and `_home`: 846 formulas, 0 mismatches, 0 errors.
- Frozen compare of all 20 projects on this build's audit and reader: 0 undeclared moves.
  It was run through `project_freeze.cells` and `project_freeze.report`, not by a second full build.
  No frozen key names Leaderboard, Highlights, Home or Leaderboards.
- The three float tests: see the lane's final report.

## For the parent at merge

- Drop the fallback Data label once `reader_labels` is on the branch. The import is at the top of `reader_home.py`.
- `reader_home.CONCEPTS` holds three header texts with no audit column: "Archetype key", "Rank in archetype",
  "Confidence (share green)". Update them if B-core renames or moves those columns.
- `highlights.py` card rules name headers as text. They need B-core's new header names.
- Category links use `reader.A1_TAB` to `reader.A4_TAB`. The By category group rows show the same names.
- Put `reader_boards.provisional_lines(ctx)` on Start here.
- `reader_look.TAB_ORDER` and the tests that pin the old first tabs are B-core's to repin:
  `tests/test_round_p4_q8.py`, `tests/test_r17_round.py`, `tests/test_highlights.py`.
