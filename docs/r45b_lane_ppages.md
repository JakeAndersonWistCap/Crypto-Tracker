# R45b lane P-pages: the Project page and the category pages

Worktree branch from `claude/post-freeze` at 170ac02. Not pushed. Presentation only. The audit workbook does not change.

## 1. Project page (`reader_project.py`)

### Change lines

- A card whose 30-day and 90-day changes are both missing shows no change line. A card with one of the two shows a dash for the other.
- The ratio cards now take changes from the stored daily series of their inputs. They are Holder value yield, Dilution % of market cap, Net holder yield and Payout ratio.

### Where the ratio changes come from

- Neither the store nor the audit's Data tab holds a daily series of any of the four ratios.
- The Data tab holds one row per input series with its 90-day window sums. The store holds the daily inputs.
- So the page applies the audit's own formula to the same 90-day window moved back 30 or 90 days.
- The inputs are read from the audit cell's formula itself: every `Data` reference it makes. The page cannot pick another input.
- The formula, as in `build_workbook`:
  - holder value yield = holder value a year ÷ the window's average market cap
  - dilution = the outflows (a to f) a year ÷ the window's average market cap
  - net holder yield = (holder value − outflows) a year ÷ the window's average market cap
  - payout ratio = holder value per covered day ÷ revenue per covered day
- A flow is annualised over the days it covers (`_annualise_flow`): its sum × 365 ÷ covered days. A lumpy series is annualised over the window's 90 days.
- Covered days follow the audit's rule. A daily row covers its day, and a day with no row is a hole, never a 0. A log scan read from the chain's start covers the whole span since its first row.
- The market cap is the mean of the rows held in the window, as the Data tab's stock window is.
- The audit's guards apply: a leg covering fewer than 7 days blocks, and legs whose covered days differ by more than 9 days block.
- A change shows only where all three hold:
  1. every leg is a plain daily input: no monthly series, no event series, no month window (`@2026-08`), no publish-lag series (`_lagm`), no burn-since series and no ending-schedule leg;
  2. the formula forms over each window;
  3. the formula over the current window reproduces the audit cell's level to 1e-9.
- Otherwise the card shows the level only, or the change it already had.
- The 90-day change keeps the audit's Trajectory row where it is formed: the same formula one quarter back. The new rule fills the 90-day change only where the Trajectory row is not formed.
- Cross-check: on all 21 cards where both exist, the new rule's 90-day change equals the Trajectory row's to 6 decimals.
- A yield's change is in percentage points. The payout ratio's change is in x, as the level is.

### Ratio changes now shown

30d means a new 30-day change. 90d means a new 90-day change where the Trajectory row is not formed.

| Project | Holder value yield | Dilution | Net holder yield | Payout ratio |
|---|---|---|---|---|
| Solana | 30d | 30d | 30d | 30d, 90d |
| Near | 30d | | | 30d, 90d |
| Plume | 30d | 30d | 30d | 30d, 90d |
| Chainlink | 30d | 30d | 30d | 30d, 90d |
| GEODNET | 30d | 30d | 30d | 30d, 90d |
| OriginTrail | 30d | | | |
| Morpho | 30d | | | |
| Hyperliquid | | | | 30d, 90d |
| Uniswap | | 30d | | |
| Aerodrome | 30d | | | 30d, 90d |
| Pendle | 30d | | | |
| Fluid | 30d | | | 30d, 90d |
| Aave | 30d | 30d | 30d | 30d, 90d |
| Ether.fi | 30d | | | 30d, 90d |

Not computed, and why:

- Ethereum, all four; Uniswap holder value yield, net holder yield and payout; Hyperliquid dilution and net holder yield: the stored daily inputs do not reproduce the audit's level exactly. The holder value of Ethereum and Uniswap holds 87 rows and the audit counts 90 covered days by a rule the page does not repeat.
- Maple, Sky and Pendle payout: the formula reads a month window or a publish-lag series.
- Maple holder value yield 30d, Aerodrome dilution and net holder yield 30d: the formula does not form from the daily inputs over the current window (a monthly or weekly leg).
- World Mobile, Sky, Hyperliquid holder value yield, OriginTrail payout, Plume dilution and net holder yield 90d: an input is not held, or too short, in the earlier window.
- Pyth, Aethir, and every card with no level: no level, so no change.

`reader_project.LAST["ratio_changes"]` and `LAST["ratio_xcheck"]` list them after a build.

### Charts

- Each chart's title is a cell above it, so it follows the dropdown. The revenue chart reads "Revenue per week, last 12 months", or "Revenue per month, last 12 months" where the series is monthly (Maple, Sky).
- The revenue bars are weekly: a week of a daily series where all 7 days are held, one bar per stored week of an epoch series, one bar per month of a monthly series.
- A chart whose series holds fewer than 10 points in the 12 months is left empty for that project, and a one-line note shows in its place.
- How: the chart and plot areas are see-through. A formula cell behind the middle of each chart holds the note, or nothing. The project's helper columns for that chart are emptied, so nothing is drawn.
- The helper no longer holds `#N/A`. After the last held point a series repeats that point, the same day and value, so the line ends there. No value is put on a day that holds none. An emptied series holds one date and no value.
- So any project can be the stored selection. The default stays Ethereum.
- Excel would make a title from a single series, so the charts carry `autoTitleDeleted`. LibreOffice does not support a chart title linked to a cell, which is why the titles are cells.

### Project notes

- A row that reads n/a is not shown.
- "Moved from <tab>." is dropped from each definition on the page. The Project notes tab keeps it.
- The block's rows are 28 pt high instead of 40.

## 2. Category pages

### Buyback status and Burn status

- Each shows one short status. The full sentence opens the hover note as `In full: <sentence>.`
- `reader_look._short_mech_status` does it in the look pass, for any reader table column headed "Buyback status" or "Burn status". Today those are Pays holders (A3) and Burns tokens (A4).
- `_asbuilt` keeps the sentence as the cell's value as built.
- `reader_handover.full_label` reads the sentence back from the hover. `project_freeze` and `r45_equivalence.py` therefore compare the full text.
- The Project page's mechanism facts use the same rule. The page follows a dropdown, so no hover can carry the sentence there. The status line under the brief already shows it.
- The rule is `reader_words.status_short`, in this order:
  1. starts with "n/a": none
  2. "halted since <day>" or "paused since <day>": paused since <day>
  3. "(declared paused)": the project's declared status (`config.archetype_status`) where it reads "paused since <day>", else paused
  4. "declared: 0% of revenue to buyback": off
  5. any other "declared: 0%": none
  6. starts with "active", or "buyback active" or "burn active": active
  7. starts with "unconfirmed", or "none measured" with "(declared active)": unconfirmed
  8. starts with "none": none

| Full sentence | Short status | Where |
|---|---|---|
| active (measured last 90 days) | active | many |
| active (declared; no buyback series measured) | active | Pyth, PancakeSwap |
| active (declared; no burn series measured) | active | PancakeSwap, Injective, Render, Venice AI |
| wallet buyback silent since 2026-09-02; programmatic buyback active (…) | active | Ether.fi |
| none measured in last 90 days (declared paused) | paused since 19 Apr 2026 | Aave |
| halted since 2026-05-11 | paused since 11 May 2026 | Fluid |
| none (declared: 0% of revenue to buyback) | off | Morpho |
| none (declared: 0% of fees burned) | none | Maple, Project page only |
| n/a — no buyback programme declared | none | Plume, Ethereum, OriginTrail, Render |
| n/a — no burn programme declared | none | many, Project page only |
| n/a — Aethir has no buy-then-burn programme. (…) | none | Aethir |
| unconfirmed (declared; no buyback series measured) | unconfirmed | World Mobile, Venice AI |
| none measured in last 90 days (declared active) | unconfirmed | Aethir (burn) |
| none measured in last 90 days | none | Aerodrome (burn) |

- The Buyback status key column is 24 wide instead of 40.

### World Mobile's Utilisation

- The audit cell is A2 Coordination, "Capacity utilisation (latest)", X6. It reads the Data tab's latest value of `World Mobile|utilisation_pct`.
- That value is 600. It comes from one row of `manual_overrides.csv`, dated 2026-02-01 and entered 2026-09-22: "600+ TB/day processed", World Mobile's own reporting for Feb 2026.
- It is a throughput: terabytes of data a day. It is not a share of capacity.
- `config.py` stores it under `utilisation_pct` with three overrides for World Mobile: a label ("Daily data processed (TB)"), a unit ("units") and a non-comparable caveat that turns the cell amber.
- The unit override does not reach this audit column. The column's format is `0.0%`, so 600 shows as 600 × 100 = 60000.0%.
- A real utilisation needs the network's capacity as the denominator. Nothing on file gives it.
- The reader now shows "not built yet" with that reason on hover. The reader writes the code "not wired", which the R45 code-label map shows as "not built yet". `reader.READER_NOT_BUILT` holds the one entry.
- The audit cell does not change.
- It is a declared presentation move of a frozen reader cell: `tests/fixtures/frozen_moves_r45_ppages.json`, loaded by `config._load_r45_ppages_moves`. The move is from 600 to "not wired", and it waits on Jake's yes.
- In the equivalence proof it is the one cell added to the list: 97, the 96 before plus this one.

### Projects not yet frozen (decision 5)

- On each category page the projects not in `config.FROZEN_PROJECTS` sit in a closed row group at the foot. Above them is a divider row: "Not yet frozen: provisional, not counted in the frozen projects above (N projects; open the group at the left to see them)".
- Their order: the category's own frozen projects, then "Also has this mechanism" with the frozen others, then the divider and the group.
- Only the order of rows changes. Every value, the rank included, is as built.
- The row 3 hint and the rank column stay where they were. Networks (A2) has no "Also has this mechanism" divider, as before.

## 3. Checks

- `python r45_equivalence.py`, old = the shared baseline reader: old cells 5,968. Cells equal 4,504. Codes relabelled 1,117. Not equal 97. The 97 are the 96 of `docs/r45_equivalence.txt` and World Mobile's Utilisation. Output: `docs/r45_equivalence_ppages.txt`.
- The 34 status cells shown short are counted under "label shown short, in full in the hover": 61, was 27.
- Audit against the shared baseline `audit.xlsx`, by content: 0 differences from this lane. 1,293,588 filled cells. Data rows 23,843 on both sides, none only on one side. Three cells of the Gap Report differ, by one each: World Mobile supply_units and utilisation_pct 78 to 79, Chainlink supply_units 71 to 72. They count the days from the row's date to the build day, and the baseline was built on 2026-12-09, this build on 2026-12-10.
- `python project_freeze.py --compare all`: 0 undeclared moves on all 20 projects. World Mobile's Utilisation passes through its declared move. The 34 short statuses pass through `full_label`.
- Plain `python recalc_check.py` on the reader: 5,817 formulas, 0 mismatches, 0 errors.
- With the dropdown set to World Mobile, and again to OriginTrail: the cell set with openpyxl, every value stored by the Python evaluator, then plain `recalc_check.py`: 0 mismatches and 0 errors each.
- In LibreOffice headless, the dropdown set to Ethereum, World Mobile, OriginTrail, Maple and Aerodrome in turn and the workbook recalculated: 0 error values on any sheet each time.
- The three float test files: 31 passed.
- Build time on this shared machine: full build 170 to 195 s, reader step 16 to 20 s.

## 4. Renders

`docs/r45_renders/`: `project_ethereum.png`, `project_aerodrome.png`, `project_world_mobile.png`, `project_maple.png`, `project_origintrail.png`, `chains_a1.png`, `networks_a2.png`, `pays_holders_a3.png`, `burns_tokens_a4.png`.

- The render sets the dropdown cell through LibreOffice and recalculates before the export. Each Project render shows the chosen project's name, cards and charts.
- The category pages are rendered with every group closed.

## 5. Not done as written

- The Project page cannot carry a hover for the mechanism facts. The full status sentence stays in the status line under the brief.
- An empty chart still draws its axes in LibreOffice. The note sits in the middle of the plot.
- The 30-day change of a ratio is the 90-day formula moved back 30 days, not a 30-day ratio. The level the card shows is the 90-day formula, so the change compares like with like.
- Files touched outside `reader_project.py` and the category-page code: `reader_look.py` (the status pass), `reader_handover.py` (`full_label`), `reader_words.py` (section 5), `config.py` (the move loader).
