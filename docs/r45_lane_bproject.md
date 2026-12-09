# R45 lane B-project: the Project tab and the project brief

Date: 2026-12-09. Branch: worktree-agent-a056a5ba388200bee. Not pushed.

## What was built

- `reader_project.py` is a new module. It adds the visible sheet `Project` and the hidden helper sheet `_project` to the reader.
- `config.PROJECT_BRIEF` is one dict at the end of `config.py`. It holds Jake's 20 briefs word for word. A comment says it is Jake's to edit.
- `reader_layout.apply_layout` has one hook. It calls `reader_project.add_project(wb, ctx)` just before the look pass.
- Six renders are in `docs/r45_renders/`. They are Ethereum, Aerodrome, World Mobile, Sky, Uniswap and Aethir.
- No audit code changed. No reader table changed. Nothing moved, so there is no rename file.

## How the page works

- The dropdown is cell `Project!H2`. It is a data validation list of the 20 projects. The stored default is Ethereum.
- `_project!B1` holds `IFERROR(MATCH(Project!$H$2,$A$5:$A$24,0),1)`.
- `_project` rows 5 to 24 hold one row per project with every field as a stored value.
- `_project` row 2 holds the selected project. Each cell is `IF(INDEX(col,$B$1)="","",INDEX(col,$B$1))`.
- Every cell on the page points at `_project` row 2.
- From row 30 down the helper holds four series blocks per project. They are price, circulating supply, free float and revenue bars. Two selected columns per block follow the dropdown with INDEX. The charts read those fixed ranges.
- The formulas use INDEX, MATCH, IF and IFERROR only.
- Levels are stored as ready text such as `$345m`, with the raw number beside it on the helper. Changes are numbers with a number format.
- Headings and gridlines are off. The whole sheet is dark. The charts are dark with series colours 2ED3A0, 8B7CF6 and 4DA3FF.

## What each card reads

All levels are audit cells read through `ctx.A.cell`. Stock changes use the stored daily series through `reader._series`.

| Card | Level | 30d and 90d change |
|---|---|---|
| Price | Master, `Price — spot ($)` | series `price_usd` |
| FDV | Master, `FDV ($)` | series `fdv_usd` |
| Market cap | Master, `Market cap ($)` | series `market_cap_usd` |
| Free-float market cap | CP `FREE FLOAT (tokens)` times Master price | series `free_float_tokens` times `price_usd` |
| Revenue (annualised) | CP `REVENUE Q0 ($) — S13` times 365, divided by the Data tab field `Q0: days of the 90 the series existed for` | Data tab sums of the same series |
| Holder revenue (annualised) | CP `HOLDER REVENUE Q0 ($) — S13`, annualised the same way | Data tab sums of the same series |
| Holder value yield | CP `HOLDER VALUE YIELD` | 90d from the Trajectory row `cp_hvy` |
| Dilution | CP `DILUTION, % OF MARKET CAP` | 90d from Trajectory `cp_hvy` less `cp_nhy` |
| Net holder yield | CP `NET HOLDER YIELD` | 90d from the Trajectory row `cp_nhy` |
| Payout ratio | CP `Payout ratio — the project's own net basis`, shown as a multiple like the tables | none |

- A stock change is the series' own last day against the value 30 or 90 days before it, through `reader.price_change`.
- The revenue series is the one `build_workbook.s13_metric(project, role)` names.
- The revenue 30d change is Data tab `Now` divided by `Prior 30d`, less 1. Both windows must cover 30 days. The series must not be monthly. The prior sum must not be 0.
- The revenue 90d change is `Q0` per covered day divided by `Q1` per covered day, less 1. `Q1` must cover at least 89 days and must not be 0.
- A yield change is in percentage points. It is the latest quarter less the one before.
- A card with no level shows a grey dash and the audit's own reason in plain words. It never shows 0.

## What each fact reads

| Fact | Source |
|---|---|
| Buyback status | Master, `Buyback status` |
| Burn status | Master, `Burn status` |
| Where bought tokens go | A3 tab, `Buyback destination` |
| Share of revenue applied | A3 tab, `Share applied to this window` with `Status of that window's split`. The fallback is A4 `Documented share burned`. |
| Programmed or discretionary | A3 tab, `Programmed?` |
| Lock rate | CP, `Holding demand — lock rate` |
| Unlocks, % of float a year | CP, `Dilution (e) unlocks (annualised) ÷ free float` |

- The status line under the brief reads `config.archetype_status` with the Master buyback and burn status.
- The category key reads `ctx.data` key `keytraj|<tab>|<id>|<i>` for four quarters. The fallback is the reader's own category tab cell.
- The price chart reads series `price_usd` for the last 12 months.
- The revenue chart reads the S13 revenue series. A bar is one week when all 7 days are held. A weekly or monthly series gets one bar per stored point. The caption under the charts says which.
- The supply chart reads `circulating_supply_used` and `free_float_tokens`.
- Project notes read the block for the project on the reader's Notes sheet, through `reader.NOTES`.
- Waiting on lists the blocked cells of the project on the reader tabs and on the card sources. The names are put in plain words by the local `WAIT_WORDS` map. A date shows only when the audit reason gives one.
- Data label and Updated come from `reader_labels.data_label` when that module exists.

## Changes that show the level only

Counts are over the 20 projects in the last build.

- Payout ratio shows no change for any project. No daily series and no quarter history of the ratio is stored.
- The three yield cards show no 30d change for any project. The audit forms them a quarter at a time and no daily series is stored.
- Holder value yield has no 90d change for World Mobile, Aethir, Hyperliquid, Sky and Pyth. The quarter before is not formed.
- Dilution and net holder yield have no 90d change for 13 projects. 9 of them have no level. The other 4 have no earlier quarter.
- Revenue has no 30d change for 13 projects. 4 have no S13 line. Maple and Sky are monthly. The rest do not cover both 30-day windows.
- Revenue has no 90d change for 7 projects. 4 have no S13 line. OriginTrail, Morpho and Aerodrome do not have a full earlier 90 days or have 0 there.
- Holder revenue has no 30d change for 14 projects and no 90d change for 12. The reasons are the same kinds.
- Market cap has no 30d change for 10 projects and no 90d change for 3. The stored `market_cap_usd` series has no point 30 or 90 days before its last day.
- FDV has no 30d change for Solana and Pyth. It has no 90d change for Solana, World Mobile, Aethir, Hyperliquid and Pyth.
- Free-float market cap has no change for 8 projects. 6 have no level. Hyperliquid and Sky hold too short a free float series.
- Aave, Solana, Pyth and World Mobile have no S13 line yet. Their two revenue cards show a dash that says waiting on data until 31 Jan 2027. They fill by themselves once lane A-FIX wires the lines.
- `reader_project.LAST["level_only"]` lists every such card with its reason after a build.

## What differs from the brief as written

- Levels are text with a numeric twin on the helper. One cell cannot switch between $, % and x formats by formula in both Excel and LibreOffice.
- The yield cards take a 90d change from the audit's Trajectory rows. No daily series of them is stored.
- The verification tint sits on the number row of a card only. LibreOffice applies only the first matching rule of a range.
- The revenue chart title reads Revenue per bar. Maple and Sky are monthly and Aerodrome is weekly epochs, so the bar is not always a week.
- The revenue chart has 53 weekly slots. Every fourth slot carries a dated label with its year, so the first and the last week are labelled and each bar sits on its own date.
- A line chart series shorter than its fixed range leaves the rest empty. Those rows carry a date and `NA()` as the value, so neither Excel nor LibreOffice draws anything there. The date stays because one text x makes Excel number every point 1, 2, 3.
- A week with no bar holds an empty text. A bar chart draws nothing for it.
- Notes show at most 6 rows and 260 characters each.
- Waiting on shows at most 6 lines and then a count of the rest.
- The page carries no hyperlinks.

## Temporary parts to drop at merge

- `_fallback_data_label` in `reader_project.py`. It runs only when `reader_labels.data_label` cannot be imported. Every render in this lane shows the fallback label.
- `CODE_WORDS`, `DESTINATION_WORDS` and `WAIT_WORDS` in `reader_project.py`. They are local plain-words maps until B-core's label module lands.

## Checks

- Card check: for all 20 projects the dropdown was switched in LibreOffice headless. 200 card cells were compared with the table sources. 0 mismatches.
- `recalc_check` logic on the new reader with stored values: 5132 formulas, 0 mismatches, 0 errors.
- That result holds for the stored default, Ethereum, whose three line series fill all 366 rows. A project with a shorter series puts `#N/A` in the helper's selected value column when it is picked. That is the intended chart gap. If Ethereum's own series ever gets shorter, `recalc_check` will count those cells as errors.
- Audit workbook against the baseline `audit.xlsx`: 2,150,630 cells compared for value and comment. A strict cell by cell diff counts 642. One is the Run Log line that carries the build time. The other 641 are on the Data tab, where 157 `_sinceburn` rows sit in a different order. Compared as a set of rows the Data tab is identical: 0 rows only in the baseline and 0 rows only in the new build. Every other sheet has 0 differences.
- The Data tab row order is not stable between builds. A second build of the same code differs from the baseline on 93 rows instead of 157, again with identical row content. This lane does not touch the audit build.
- The four parent review fixes came after the full build. They change only `reader_project.py`, so the audit diff and the freeze compare were not run again. The card check, the recalc check and the renders were.
- Freeze compare for all 20 frozen projects on one full build, through `project_freeze._build`, `cells` and `report`: 0 undeclared moves for every project.
- `python -m pytest -q tests/test_r44_aero_float.py tests/test_r44_origintrail_pca.py tests/test_r42_origintrail_stake.py`: 31 passed.
- Full build time: 500 seconds. It was 513 seconds before the reader change on the same machine under load.

## Known issues that are not in this lane's files

- In this container openpyxl writes an empty value tag as `<v></v>`. `workbook_values._CELL` matches only `<v/>`. So `store_values` stores nothing and plain `recalc_check.py` reports every formula as a mismatch. The baseline reader shows 2630 of 2630 the same way. The clean result above patches the pattern in memory on a copy.
- The reader step took 14 seconds before and takes about 40 seconds now. `store_values` takes 26 of them on the 2500 new helper formulas.
