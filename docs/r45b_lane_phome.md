# R45b lane P-home: Home, done_check, the long headers and the stitched price (2026-12-10)

Worktree branch from `claude/post-freeze` at 170ac02. Not pushed. Presentation only. No audit cell changes and no
frozen reader value changes. Every number below is from the dump build, as of 2026-10-13.

## 1. Home

### 1.1 The five number cards cover one set of projects

- The five cards now add up the same projects. A project is in the set when it has all four numbers the cards need:
  revenue and holder revenue (the S13 lines, annualised), new supply in $ a year, and net holder yield.
- The set is 8 of 20: Aerodrome, Chainlink, Ethereum, GEODNET, Hyperliquid, Plume, Sky and Uniswap.
- One line above the cards says "These five cards cover 8 of 20 projects". Its hover names the 12 left out and what
  each lacks.
- Left out: Aave, Solana and World Mobile have no revenue or holder revenue line. Pyth has neither line and no new
  supply or net holder yield. Aethir, Ether.fi, Fluid, Maple, Morpho, Near, OriginTrail and Pendle have no new supply in
  $ and no net holder yield.
- The levels on the 8: revenue $1.3bn, paid to holders $1.1bn, share reaching holders 87.0%, new supply $6.1bn a year,
  and 1 of 8 paying holders more than they dilute (Sky).
- Under "Share of revenue reaching holders" the card says "median project: 100.0%". It is the middle of the 8
  projects' own shares. Five of the 8 sit at 100% or a little above: Aerodrome, Chainlink and Ethereum read exactly
  100%, then Hyperliquid 100.8% and Uniswap 107.1%. The others are Plume 0%,
  Sky 19.2% and GEODNET 80.0%. With 8 projects the median is the mean of the 4th and 5th, both 100%.
- The median is a value written at build time. The evaluator has no MEDIAN function, so it cannot be a formula.
- "Paying holders more than they dilute" now counts inside the set. The helper sheet `_home` marks the set in column W
  and the count is a COUNTIFS.

### 1.2 The rule for the 30-day and 90-day changes

A change is worked out on the card set only. A project of the set that does not hold every day of both windows is left
out of the change. It is never estimated and nothing is carried forward. The card's foot says over how many of the 8
the change is. The change's hover names the projects left out.

On this build:

| Card | Changes over | Left out of the change |
| --- | --- | --- |
| Revenue | 5 of 8 | Aerodrome, Ethereum, Sky |
| Paid to holders | 5 of 8 | Aerodrome, Ethereum, Uniswap |
| Share reaching holders | 4 of 8 | Aerodrome, Ethereum, Sky, Uniswap |
| New supply | 5 of 8 | Aerodrome, Hyperliquid, Plume |

Aerodrome's lines are weekly epochs and Sky's revenue is monthly. Ethereum misses three days. The strict
alternative, a dash whenever any project of the set lacks a window, would leave every change on the row a dash on
this build. The 12-month charts are drawn from the projects of the set that hold every day of the 52 weeks. The foot
says how many.

### 1.3 Insights

- "Dilution league" and "Fairness league" left Home. The three cards that remain fill one row of three.
- The rule for any count: two cards a row, and one row of three when the count is odd. A single card takes the whole
  row. No slot is left empty and no card is invented.
- The card rules and the floor of 5 are unchanged. The floor still counts every card `highlights.build_cards` makes.
- Nothing is deleted from the reader. The two league cards are drawn whole at the foot of Leaderboards, under
  "League cards, moved from Home", above the By category table. Their caveat is read back from that tab.

### 1.4 Data health

- One line a project that is not Good: project, Data label, what its key number waits on, and the date.
  16 projects are listed. Thin first, then OK.
- "Waiting on" is read by rule from the reason the cell carries. It is six words at most. The rules, in order: an
  outflow that is not formed ("drips rewards not stored"); unequal coverage, the input with the fewest days
  ("revenue to holders: 68/90 days held"); a blocked cell's stated cause after its clear-by date ("P2P source
  pending"); a missing trailing series ("no 365-day settlement volume series"). Where the key is not waiting, the first
  headline number that is not sound is named with its caveat ("price: stitched, seam not checked").
- The date is the clear-by date where the audit gives one. Otherwise it reads "no date given".
- The full waiting list moved to Start here, under "What each project is waiting on". One line a project, every
  waiting number with its date. Home's last line links there.

## 2. Decision 3: done_check

- `done_check.new_columns(tab)` reads the presentation handover. It takes the "added" columns of All projects and
  every header the map renames to one of them. `judge_reader` skips exactly those on All projects.
- The 14 names skipped: Category, Price, Price 30d, Price 90d, Price trend, Revenue (annualised), Revenue 30d, Revenue
  trend, Holder revenue (annualised), FDV ÷ revenue, Free-float market cap ÷ holder revenue (as built) and its shown
  name Free-float cap ÷ holder revenue, Data, Updated.
- No bound, tolerance or rule was changed. No check refused anything as a loosening.

| | READY | NOT READY | PARKED |
| --- | --- | --- | --- |
| Baseline code on the baseline reader (B-int) | 4 | 26 | 1 |
| Before this lane, on the B7 build | 2 | 28 | 1 |
| After this lane | 4 | 26 | 1 |

All 31 verdicts equal the baseline project by project. READY: Solana, Hyperliquid, Aave, Uniswap. PARKED: Aerodrome.
Solana and Aave were the two that had turned NOT READY on the new columns. The blocker lines differ from the
baseline only by tab names (Summary to All projects or Compare, Comparison to Compare).

## 3. Decision 6: the two long headers

| Tab | Before | After |
| --- | --- | --- |
| All projects | Free-float market cap ÷ holder revenue | Free-float cap ÷ holder revenue |
| Compare | Buying pressure on float, % a year (moved) | Buying pressure, % a year (moved) |

- The look relabels them through `reader_words.HEADER_LABELS`. The hidden `_asbuilt` sheet keeps the built header for
  the read-only checks.
- `tests/fixtures/r45_rename_r45b_home.json` records both. The Compare column's baseline key is
  `Summary|Buying pressure on float, % a year`. Its entry in `r45_rename_core.json` was changed to the same final key,
  so the two files agree. The All projects column is new in R45. Its "added" entry in the core file now names the new
  header, and the new file declares it too.
- No header on All projects or Compare is longer than 35 characters now.

## 4. Decision 7: a stitched price in the Data label

How the audit records it. `build_workbook.confidence_for` writes "STITCHED SERIES: <legs>, handed over with no
overlap" on a cell whose series is stitched. Where the handover has an overlap check or a reference check
(`config` series_handover "overlap" or "reference_check"), it adds "DECLARED HANDOVER (<date>): OVERLAP CHECK PASSED"
or "NOT PASSED", or "REFERENCE CHECK PASSED" or "NOT PASSED". The results are in `build_workbook.HANDOVER_OVERLAP`.

The rule in `reader_labels.classify`: a stitch counts as sound, with no tag, when the same cell carries a passed check.
A check not passed, a seam unchecked, or a stitch with no check recorded stays a data caveat.

What it changes on this build: nothing. The price stitch, DefiLlama's history then CoinGecko, is declared in `config.py`
for every project with no overlap and no reference check. So no stitched price has a check that passed. No headline
cell of the 20 carries a passed check of any kind. Across the audit file, checks marked NOT PASSED appear and none
marked PASSED.

| Project | Before | After |
| --- | --- | --- |
| Ethereum | OK | OK |
| Hyperliquid | OK, lumpy | OK, lumpy |
| Solana | Thin | Thin |
| Chainlink | OK, lumpy | OK, lumpy |
| Uniswap | Good, lumpy | Good, lumpy |
| Near | OK | OK |
| Morpho | Thin | Thin |
| Aerodrome | Thin | Thin |
| Sky | Good, lumpy | Good, lumpy |
| Aave | OK | OK |
| Ether.fi | Thin | Thin |
| Pendle | Thin, lumpy | Thin, lumpy |
| Pyth | Thin | Thin |
| Maple | Thin | Thin |
| Aethir | Thin | Thin |
| GEODNET | Good, lumpy | Good, lumpy |
| Fluid | Thin | Thin |
| OriginTrail | OK | OK |
| Plume | Good | Good |
| World Mobile | Thin | Thin |

For Jake: the price stitch has no handover check to pass. Giving it one, an overlap check of the two price sources on
the days both hold, is an audit change. It belongs to lane D or a later round. Until then the stitched price is a data
caveat on Ethereum, Solana, Near, Chainlink, GEODNET, Maple, Hyperliquid, Aerodrome, Sky, Pendle and Pyth.

## 5. Decision 5

The 11 unfrozen projects already sit in a closed row group on All projects. Nothing was changed. The category pages
were not touched.

## 6. Checks

| Check | Result |
| --- | --- |
| `python r45_equivalence.py`, old = the shared baseline reader | 96 cells not equal, the same 96 as before. Saved in `docs/r45_equivalence.txt`. |
| Audit against the baseline, by content | Data tab 0 rows differ. 3 Gap Report cells differ: the days since a series' last point, which count from the build day (2026-12-09 then, 2026-12-10 now). The Run Log build time differs. Nothing else. |
| `python project_freeze.py --compare all` | 0 undeclared moves on all 20 projects. Exit code 0. |
| `python recalc_check.py` on the reader | 5,805 formulas, 0 mismatches, 0 errors |
| The three float test files | 31 passed |

Renders: `docs/r45_renders/home.png`, `leaderboards.png` and `start_here.png`, through LibreOffice. Looked at. The card
row, the Insights row of three, Data health and the moved league cards show no clipping or overlap.

## 7. Files

- Changed: `reader_home.py`, `reader_boards.py`, `reader_labels.py`, `reader_words.py`, `done_check.py`,
  `tests/fixtures/r45_rename_core.json`, `docs/r45_equivalence.txt`, three renders.
- New: `tests/fixtures/r45_rename_r45b_home.json`, this file.
- Not touched: `reader_project.py`, the category-page code in `reader.py`, `build_workbook.py`, `config.py`.
