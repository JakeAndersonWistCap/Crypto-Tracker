# R45 lane B-core: the reader redesign's core (2026-12-09)

This lane owns the look, the words, the tab names, All projects, the Data label, Compare, Business, Charts, the
Glossary, Start here and the presentation handover. It is presentation only. No audit cell changes.

Every number below is from the dump build, as of 2026-10-13.

## 1. What was built

### 1.1 The look (B0)

- `reader_look.apply_look(wb, ctx=None)` is rewritten. It runs once, just before the reader is saved.
- Every visible tab is dark. The background comes from column styles, so the sheet is dark past the last used cell.
- Gridlines are off. The font is Segoe UI.
- The three confidence tints are remapped: verified 12352A, has a caveat 3B2E12, not usable 3B1518.
- A number computed in the reader has no tint.
- The other audit-era fills have dark shades that do not collide with the three tints. They are greys and one violet.
  The list is `FILL_MAP` in `reader_look.py`.
- A stale, hand-entered or modelled number takes the caveat tint. Its note says which it is.
- The audit's yellow "headline figure" highlight is not a confidence band. It shows no tint.
- Every page carries a one-line tint legend in row 1. Start here explains the tints in its own lines instead.
- Green and red text show the sign of a change only. The rule applies to columns whose header says growth, change, 30d
  or 90d.
- The old in-cell bars on Compare are removed. Colour now means confidence and the sign of a change, nothing else.
- Numbers read $1.2bn, $345m, $12.3k, 12.3%, 12.3x and 1.2bn. A format's own words, such as " · revenue", are kept.
- A price reads to the cent from $1 and to four decimals below it.
- A project row shrinks its text to fit, so a narrow column never shows ###.
- Charts are dark: chart and plot area filled, light grey axis text, no borders, thin gridlines.
- Formats changed. No stored value changed.
- `reader_look.SELF_STYLED = {"Home", "Leaderboards", "Project"}`. A tab in it is placed in the tab order and is
  otherwise left alone. Any other tab is styled, known or not.

### 1.2 Codes and wording (B1)

- `reader_words.py` is new. The reader is still built with its old codes. One pass at the end relabels them.
- The code map: "by design" reads as a grey dash with the reason on hover. "blocked" reads "waiting on data".
  "blocked until <day>" reads "waiting on data until <day>". "not wired" reads "not built yet". "secondary" reads
  "also has this". "history filling - forms on <day>" reads "history still loading, ready <day>".
  "interim 6m on 6m: <figure>" reads "6-month change, interim: <figure>".
- "unranked" reads a short reason. The rule is `reader_words.unranked_label`. It reads the programme's own status and
  the key cell. The reasons are: buyback paused, buyback not running, fee switch off, nothing reaches holders, key
  waiting on data, key history still loading, key not built yet, no key by design, interim key only, no key yet.
- These codes were already plain and stay: n/a, lumpy, no new supply, no emissions, not yet split, not verified,
  parked.
- The four archetype names read as categories where a cell holds one: Chains, Networks, Pays holders, Burns tokens.
- A raw series or config name is rewritten in plain words. `reader_words.PLAIN_NAMES` holds the declared names. One
  rule covers the rest.
- Every hover note is cut to the house form: up to two plain sentences, one caveat sentence, then
  "Full working: audit file, <cell>". Round ids, "Jake <date>" and rule numbers are dropped from the notes.
- The audit file's comments are not touched. The comment diff against the baseline is 0.
- Code that reads a finished reader and needs the old code calls `reader_words.old_code`.

What is left after the sweep of the built reader:

- 14 notes still name a file, such as a fixture file or a doc.
- 8 cells hold a value whose own text carries "Jake <date>" or a round id. They are audit text shown as a value.
  Changing them would change a value, so they stay. They are on Chains (A1) AN13, Pays holders (A3) AO5 and AL20,
  Project notes B41 and four Glossary source cells.
- 11 cells on Burns tokens (A4) column AV read "not applicable to this project's archetypes". It is a value. It stays.

### 1.3 Tab names and order

Home, Leaderboards, Project, All projects, Chains (A1), Networks (A2), Pays holders (A3), Burns tokens (A4), Compare,
Business, Charts, Glossary, Start here, Project notes.

- Home is first when it exists. The order works with or without Home, Leaderboards and Project.
- Project notes keeps all its content. It is the last visible tab.
- The period picker moved from Summary B2 to Compare B2.
- The old Highlights and Leaderboard tabs are no longer built. Lane B-home's pages replace them.
- The audit file's tab names did not change. `reader.AUDIT_A1` to `reader.AUDIT_A4` hold them.

### 1.4 All projects (B4)

- One table with an autofilter over the 20 frozen projects, sorted by FDV.
- The 19 columns are exactly Jake's list, in his order.
- Projects that are not frozen follow below a divider, outside the filter. They are provisional and not ranked.
- Price 30d and Price 90d are fixed changes of the stored daily price.
- Revenue (annualised) and Holder revenue (annualised) read the S13 lines only. Each is the CP cell's 90-day figure
  times 365, divided by the days its series covers.
- Revenue 30d needs every day of both 30-day windows. A monthly series shows its latest complete month against the
  month before, and its note says so.
- The two trend columns are 13 weekly blocks, built at build time.
- FDV ÷ revenue and Free-float market cap ÷ holder revenue are computed in the reader. They carry no tint.
- FDV, Holder value yield, Dilution % of market cap and Net holder yield are the old Summary's own cells, moved whole.
- Every other Summary column moved to Compare, in one group on the right that opens closed. Nothing was deleted.
- `reader.s13_annualised(ctx, name, role)` is the helper the sibling lanes can call for the same two numbers.

### 1.5 The Data label (B5)

`reader_labels.py`, with the agreed contract:

- `data_label(ctx, project) -> dict` with keys `label`, `sound`, `total`, `tags`, `updated`, `waiting`.
- `label` is "Good", "OK" or "Thin". `tags` is `["lumpy"]` or empty. `waiting` is a list of
  `{"what": ..., "until": ...}`.
- `label_counts(ctx) -> {"Good": n, "OK": n, "Thin": n}` over the frozen projects.
- Extra keys for a caller that wants them: `numbers`, `series`, `key_waiting`.

The headline numbers are the eight numbers on the row that come from an audit cell: Price, FDV, Revenue, Holder
revenue, Holder value yield, Dilution % of market cap, Net holder yield and the category key.

The denominator is the headline numbers that apply to the project. A missing number is in the denominator and is not
sound. So a row cannot read Good by having few numbers. This differs from the old confidence share, which left a
missing number out of both sides.

How a number is classed:

- Green in the audit file: sound.
- Amber with only a shape caveat: sound, with the tag "lumpy". The shape caveats are CONCENTRATED, LUMPY and one-off.
- Amber with any data caveat, red, or any other band: not sound.
- A code in place of the number: not sound. "by design" and a key whose old history is still loading are not counted
  either way.
- A cell the audit file gives no band is classed by its input series, as lane A-R's finding 3 does. The inputs are the
  series the cell's formula names. All green: sound. Only shape caveats: sound and lumpy. Any data caveat or red
  input: not sound.
- A reason that no rule matches counts as a data caveat. An unknown reason never reads sound.

The label: Good when every headline number is sound or all but one. OK when more than half are. Thin when half or
fewer are, or when the category's key number is waiting on data.

Updated is the oldest last day held among the series behind the headline numbers. Those series are the price, the
circulating supply, the two S13 revenue lines and the holder value series.

The 20 frozen projects on the dump build:

| Project | Label | Sound of total |
|---|---|---|
| Ethereum | OK | 5 of 8 |
| Hyperliquid | OK, lumpy | 6 of 8 |
| Solana | Thin | 4 of 8. The key is waiting on data. |
| Chainlink | OK, lumpy | 6 of 8 |
| Uniswap | Good, lumpy | 7 of 8 |
| Near | OK | 4 of 7 |
| Morpho | Thin | 5 of 8. The key is waiting on data. |
| Aerodrome | Thin | 3 of 8 |
| Sky | Good, lumpy | 7 of 8 |
| Aave | OK | 6 of 8 |
| Ether.fi | Thin | 5 of 8. The key is waiting on data. |
| Pendle | Thin, lumpy | 4 of 8. The key is waiting on data. |
| Pyth | Thin | 1 of 8. The key is waiting on data. |
| Maple | Thin | 4 of 8. The key is waiting on data. |
| Aethir | Thin | 4 of 8 |
| GEODNET | Good, lumpy | 7 of 8 |
| Fluid | Thin | 5 of 8. The key is waiting on data. |
| OriginTrail | OK | 6 of 8 |
| Plume | Good | 7 of 8 |
| World Mobile | Thin, lumpy | 5 of 8. The key is waiting on data. |

That is 4 Good, 6 OK and 10 Thin.

Reasons the rules do not classify, each counted as a data caveat:

- "~70% ONE APP'S PAYOUTS before 2026-04-01"
- "INCENTIVE-INFLATED before 2026-04-01"
- "first epoch closes 2026-11-03"
- "read from address"

For Jake to check: a stitched price series counts as a data caveat, so Price is not sound on Ethereum, Near and
GEODNET. The price there is DefiLlama's history handed over to CoinGecko with no overlap.

### 1.6 Compare, Business, Charts, Glossary, Start here (B8)

- Compare and Business hold the same content in the new look.
- Four Compare headers read in plain words: Main category, Categories, Category key, Rank in category.
- The revenue-line headers drop "(S13)": Fees, 90 days. Revenue, 90 days. Holder revenue, 90 days. Holder share of
  revenue.
- Charts are dark. The first chart's title reads "Category key against the 1.0x line".
- The Glossary leads with 30 front-page terms, one sentence each. Every column's full definition follows. The longer
  rules that stood on the old About tab follow that.
- Start here is one screen: what the tracker measures in three sentences, how to read a card, the tints, the Data
  label, the four categories, then the freeze dates and the provisional projects. The coverage counts sit below.

### 1.7 The presentation handover

- `config.R45_PRESENTATION_HANDOVER` is the one declared record: the date, Jake's decision and the fixture files.
- `tests/fixtures/r45_rename_core.json` holds this lane's maps: 8 tab renames, 26 header moves and renames, the code
  labels, the 13 columns that are new on All projects, and the two tabs that wait on lane B-home.
- `reader_handover.py` loads and merges every `tests/fixtures/r45_rename_*.json`. A missing file is fine. Two files
  may not contradict each other.
- `project_freeze.undeclared` applies the handover when it compares. A baseline key is read under its new key. A code
  is equal to its new label. The 20 baselines are not rewritten.
- Value equality is exact. The rules are: equal, code, dated, unranked and names. Anything else is a move.
- A declaration made before the handover still names its cell the old way. It is found through the inverse map.
- Two old columns never land on one key. The four Summary columns that Compare already had carry " (moved)".
- Audit keys are untouched.
- `r45_equivalence.py --old <reader before> --new <reader now>` prints the proof.

## 2. Checks

| Check | Result |
|---|---|
| Value equivalence, `docs/r45_equivalence_core.txt` | 5,968 old cells. 4,987 keys renamed. 4,422 equal. 1,039 codes relabelled. 0 differ or absent. 507 wait on lane B-home. |
| Audit workbook against the baseline | 0 comment differences. 0 fill differences. 0 rows differ by content, apart from the Run Log's build time. See 2.1. |
| `python project_freeze.py --compare all` | 0 undeclared moves on all 20 frozen projects. Exit code 0. |
| `python measuring_guard.py --compare tests/fixtures/guard_baseline.json` | 0 violations. 0 accepted losses. 0 lost headlines. |
| `python recalc_check.py` on the reader | 2,439 formulas, 0 mismatches, 0 errors. Lookups are INDEX and MATCH only. See section 3 on how it was run. |
| The three named test files | 31 passed |
| Reader build time | 11 s before, 11 s after |

### 2.1 The audit diff is not 0 cell by cell, and why

Compared cell by cell, 642 cells differ in place between the baseline audit file and this lane's build.

- 1 is the Run Log line that holds the time of the build.
- 641 are on the Data tab, on 157 rows. They are the same rows in a different order.
- Compared row by row, every Data row of one file has an identical row in the other. 0 rows differ.
- The order is not caused by this lane. A build of the unchanged code, made before any edit, differs from the baseline
  in the same way: 186 cells on 62 rows, and again 0 rows by content.
- The rows are derived "since the burn began" series. The build writes them in an order that changes from one
  process to the next.
- No other sheet differs in any cell. Formulas find Data rows by key, so the order changes no value.

### 2.2 The equivalence result

- Every old cell on every old table tab was looked up: Summary, the four archetype tabs, Comparison, Business,
  Project notes, the old Leaderboard and the old Highlights.
- 0 cells differ. 0 cells are absent under their new key.
- 1,039 cells are codes under new words. Each is listed in the file with its rule.
- 507 old cells wait on lane B-home: 279 on the old Leaderboard and 228 on the old Highlights. Their new places are
  on Home and Leaderboards. That lane's rename file will map them. Each is listed in the file under
  "WAITS ON LANE B-home".
- 13 columns are new on All projects. They are declared as added.

## 3. Not built as written

- **The confidence decimal.** The brief says the decimal stays in the audit file. It was never in the audit file. The
  reader computed it. Adding it to the audit file would be an audit move. So "Confidence (share green)" stays in the
  reader, in Compare's closed group, and the front pages show the Data label instead.
- **Uncomputable changes.** The brief says they show nothing. They show "n/a" with the reason on hover. A blank cell
  would have no reason.
- **Revenue 30d on three projects.** Ethereum, Aerodrome and Aethir read n/a. Ethereum's revenue line misses 3 days in
  the two windows. Aerodrome's and Aethir's revenue lines are stored per epoch or per week, not per day. Lane A-R's
  table says a 30-day change can be formed for them from the audit's own window sums. This lane did not use those
  sums, because their covered-day counts could let a window with a missing day through.
- **Commit stages.** Stages 1 and 2 are one commit, because both live in `reader.py`.
- **The stored values of this machine.** `workbook_values.store_values` writes no cached value here, on the baseline
  reader as well. openpyxl writes `<v></v>` when lxml is installed, and the code looks for `<v/>`. So
  `recalc_check.py` was run on a copy of the reader saved without lxml. This lane did not change `workbook_values.py`.
- **Four read-only checks are not ported.** `done_check.py`, `friday_check.py`, `headline_check.py` and
  `contradictions.py` still read the old Summary layout, the old codes and the old long notes. They need their own
  follow-up. `done_check.py` runs but judges the new notes wrongly. `headline_check.py` stops on the first project.
- **Tests that pin the old reader.** 26 test files name the old tabs, the old Highlights or the old look. This lane
  adapted the four freeze tests to the handover and ran the three named files. It did not repin the rest.
  A run of nine of those files was stopped at its 45-minute cap. The 21 freeze tests in `test_pr1_freeze.py` passed.
  Of the next 100 or so tests, about 70 failed. They are in `test_reader_look.py`, `test_highlights.py`,
  `test_round_p4_q8.py`, `test_r17_round.py`, `test_own_checks.py` and `test_round_p1.py`. They pin the old tab
  names, the old light look, the old Highlights and Leaderboard tabs and the old codes. The run ended before it
  printed which test is which, so the split by file is not known.

## 4. For the sibling lanes

Tab-name constants in `reader.py`:

```
HOME, LEADERBOARDS, PROJECT = "Home", "Leaderboards", "Project"
SUMMARY = "All projects"
A1_TAB, A2_TAB, A3_TAB, A4_TAB = "Chains (A1)", "Networks (A2)", "Pays holders (A3)", "Burns tokens (A4)"
COMPARISON, BUSINESS, CHARTS = "Compare", "Business", "Charts"
DEFS, ABOUT, NOTES = "Glossary", "Start here", "Project notes"
AUDIT_A1 .. AUDIT_A4, AUDIT_TAB      the audit file's own tab names, unchanged
CATEGORY = {1: "Chains", 2: "Networks", 3: "Pays holders", 4: "Burns tokens"}
```

The hook, one line per lane, in `reader_layout.py`:

```
PAGE_HOOKS: list = []        # append ("reader_home", "add_home"), ("reader_boards", "add_leaderboards"), ...
```

Each function is called as `fn(wb, ctx)` before the look is applied. A module that is not on the branch is skipped.
A page named in `reader_look.SELF_STYLED` styles itself.

The label:

```
reader_labels.data_label(ctx, project) -> {"label", "sound", "total", "tags", "updated", "waiting", ...}
reader_labels.label_counts(ctx)        -> {"Good": n, "OK": n, "Thin": n}
reader_labels.label_note(lab)          -> the hover text
```

Other helpers: `reader.s13_annualised(ctx, name, role)`, `reader.fixed_change(ctx, name, metric, kind, days)`,
`reader.weekly_points(series, asof, kind)`, `reader_theme.spark(points)`, `reader_words.relabel`,
`reader_words.plain_note`, `reader_handover.resolve(tab, header)`.

A lane's own renames go in `tests/fixtures/r45_rename_<lane>.json`. To map the old Leaderboard and Highlights cells,
lane B-home adds "headers" entries such as `"Leaderboard|Holder value yield": "Leaderboards|Holder value yield"`.

## 5. Files

- New: `reader_words.py`, `reader_labels.py`, `reader_handover.py`, `r45_equivalence.py`,
  `tests/fixtures/r45_rename_core.json`, `docs/r45_equivalence_core.txt`, `docs/r45_renders/`.
- Changed: `reader.py`, `reader_look.py`, `reader_layout.py`, `highlights.py`, `project_freeze.py`,
  `measuring_guard.py`, `free_float.py`, `config.py`, and four freeze tests.
- Not changed: `reader_theme.py`, `build_workbook.py`, `workbook_values.py`, every baseline.
