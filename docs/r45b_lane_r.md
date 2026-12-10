# R45b lane R: renders and proof (2026-12-10)

Worktree branch from `claude/post-freeze` at cb7c4df, which holds lanes P-home, P-pages and D. Not pushed.
Every figure is from one fresh build of the committed dumps, as of 2026-10-13, made with `project_freeze._build`.

## 1. Build time

- Full build: 167.4 s.
- Reader step: 15.9 s.
- A second build ran the dev server that rebuilt the reader after each presentation fix. It took 181 s, reader 16 s.

## 2. Value equivalence

`python r45_equivalence.py`, old = the shared baseline reader at 8889fa3, new = this lane's reader. The output is
`docs/r45_equivalence.txt`. It replaces `docs/r45_equivalence_core.txt` and `docs/r45_equivalence_ppages.txt`, which
were earlier runs of the same proof and are deleted.

The proof now has two more classes.

- Declared value move. The old cell belongs to a frozen project, and its new value is the value `config.FROZEN_MOVES`
  declares for it. The declaration is read as `project_freeze.undeclared` reads it: the latest step under the baseline
  key, with a why and a date, judged by `reader_handover.judge`. The old Leaderboard tab's columns were copies of
  Summary's, so their declarations are read under the Summary key. A Highlights cell that quoted a table cell is judged
  on the quoted cell. The listing names the fixture that declares each move.
- Moved on a project not frozen. The project is not in `config.FROZEN_PROJECTS`, so it takes no per-cell declaration.
  The same column's move is declared on the frozen projects in an R45 fixture. These cells are listed on their own.

| Class | Cells |
|---|---|
| Old cells | 5,968 |
| Cells equal | 4,405 |
| Codes relabelled | 1,114 |
| of which shown short, in full in the hover | 61 |
| Found under an alternate key | 44 |
| Quoted cell found under its new key | 80 |
| Found by value | 83 |
| Stated in a sentence | 42 |
| Declared value move | 97 |
| Moved on a project not frozen, column declared | 7 |
| Not mapping | 96 |

The 96 not mapping are the same 96 cells as before Part B's later lanes. World Mobile's Utilisation is a declared move
in `frozen_moves_r45_ppages.json`, so it now counts as a declared value move, not as the 97th cell.

The 97 declared value moves, by fixture: lane D's a5 18, 8a 20, 8b 22, 8c 1, 8d 35, and P-pages 1. They include 13
old Leaderboard cells and one old Highlights cell that carry the same moves.

The 7 cells on projects not frozen are lane D's 8b rule. PancakeSwap, Render and Venice AI read 100% share of buyback
burned, from 0. Injective, PancakeSwap, Render and Venice AI read "not declared" for the share burned, from 0.

## 3. Audit against the baseline, by content

The Data tab was compared as a set of rows. Every other sheet was compared cell by cell, on the formula or value and
the comment. The A1 to A4, CP and Master cells were also compared as evaluated, as `project_freeze` reads them.

- 91 evaluated cells moved. 84 are declared: a5 16, 8b 22, 8d 46.
- 7 are on projects not frozen, the same 8b columns as above: A3 destination split and A4 documented share burned.
- The other differences follow from those moves. None is outside lane D.
  - Data: 6 Hyperliquid rows differ, from 8d: circulating_supply_used, market_cap_usd, free float and its staked and
    issuer components, network_reserve_ratio_throughput.
  - Flows: 103 cells, all Hyperliquid's rows, from 8d.
  - Trajectory: 138 cells, all Hyperliquid's rows, from 8d. The series break moves from 2026-09-24 to 2026-09-12.
  - Coverage and the Run Log scoreboard: the per-project counts of verified, unverified, n/a and missing cells follow
    the moved values and bands.
  - On the headline tabs, comments and formulas that do not move a value: the hover notes of the 8a cells, the 8d
    formulas on Hyperliquid (the staking rate and lock rate on our own figure), and the band counts at each tab's foot.
- Left out as asked: the Run Log build time and three Gap Report "days since" cells, 71 to 72 and 78 to 79.

## 4. recalc_check

Plain `python recalc_check.py` on the reader with the fixes: 5,848 formulas, 0 mismatches, 0 errors. The same on the
reader before the fixes.

## 5. Fixes

Each is presentation only. The equivalence proof was run again on the reader with all of them and gives the same
counts. recalc_check stays clean.

1. Start here, the coverage table. The count headers were left-aligned over right-aligned numbers. "Key reads: n/a"
   ran into the header beside it and each header sat over its neighbour's number. The count headers now stand right.
   `reader._write_coverage`.
2. Compare, the three revenue-line columns. "$185m · holder revenue" was shrunk to small print in a column 17 wide.
   A column whose number carries words now gets the room for its longest words. Fees and Revenue are 17, Holder revenue
   is 23. `reader_look`.
3. Compare, the line under the title ran past the page's last column. "Only like-for-like figures." left it, since the
   sentence before it says the same. `reader.py`.
4. Project page and Project notes, the definition column. The first sentence was cut at a semicolon inside brackets:
   "Execution part (relay-delivered value + non-relay priority fees ÷ the same." The cut now skips any point inside
   brackets. `reader._short_definition`.
5. Project page, Waiting on. "Dilution, % of market cap" and "Dilution % of market cap" were listed as two items. They
   are the same number under the Compare and All projects headers. The list now drops a repeat that differs only by a
   comma. `reader_project._waiting`.

Hyperliquid's market cap reads $18.0bn on every page that shows it: Compare, Chains (A1), Pays holders (A3), Burns
tokens (A4) and the Project page.

## 6. Seen and not fixed

- "Total dilution % of float a year" on Networks (A2) and Pays holders (A3) is the audit's emissions plus unlocks. "Total
  dilution, % of float" on Compare and Leaderboards is CP's outflows a to f. Hyperliquid reads 32.7% on the first and
  27.1% on the second. Both values are frozen and both are as built. A clearer header is a rename, and a rename needs an
  entry in `tests/fixtures/r45_rename_b7.json`, which this lane may not touch.
- Charts, which is not on the lane's list: the "1b. A1 key" chart title is cut at the right edge, and the Uniswap bar in
  chart 4 covers its own label.
- A violet tint marks a cell flagged in the Review Queue: Pyth's fees and revenue on Compare, GEODNET's and
  Hyperliquid's A4 key. The tint legend names only the three confidence tints. The hover says "flagged".
- An empty chart still draws its axes in LibreOffice, as lane P-pages noted.

## 7. Renders

`docs/r45_renders/`, through LibreOffice from the reader with the fixes. The Project pages have the dropdown set and the
workbook recalculated before the export. The category pages are rendered with every group closed.

home, leaderboards, all_projects, start_here, compare, chains_a1, networks_a2, pays_holders_a3, burns_tokens_a4, charts,
glossary (the first 60 rows), project_ethereum, project_hyperliquid (new), project_aerodrome, project_world_mobile,
project_maple, project_aethir, project_sky, project_uniswap, project_origintrail.

No render was stale: every page rendered before still exists, so none was removed.
