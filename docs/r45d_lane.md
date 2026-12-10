# R45d: Jake's decisions of 2026-12-10, the C4 break, and the scope addition

Worktree branch from `claude/post-freeze` at 5d51d06. Not pushed.

Every figure here is from builds of the committed dumps, as of 2026-10-13 plus the append fixtures. It is not Jake's
live store.

## Commits

| Commit | What |
|---|---|
| b75cca0 | Items 1 to 4 and the C4 fix |
| 6054d7a | The scope addition: items 4, 5, 6 and 8 of Jake's second message |
| this one | This document |

## 1. "Total dilution" on the category pages

Compare and Leaderboards keep "Total dilution, % of float". That column is the outflows (a) to (f), and net holder yield
uses it.

The category pages' column is the audit's TOTAL DILUTION = emissions + unlocks. It now reads "Emissions and unlocks, % of
float" everywhere it shows.

- Networks (A2) and Pays holders (A3): the key column. The words are in `config.CATEGORY_PAGES`.
- Burns tokens (A4): a column in a closed group. The look renames it through `reader_words.HEADER_LABELS`.
- The Glossary's list of headers and the Project page's "Waiting on" names follow the same words.

The handover is declared in `tests/fixtures/r45_rename_r45d.json`. Each entry maps the baseline key straight to the
final key. A later rename file may not contradict an earlier one, so `r45_rename_b7.json`'s two entries for A2 and A3
now name the final key too. This is what lane P-home did for "Buying pressure". The old baseline keys resolve.

Home, Leaderboards and the Project page do not read the category pages' header by its text. Home and Leaderboards read
Compare's "Total dilution, % of float", which keeps its name.

## 2. The violet tint is gone

A cell whose audit cell is flagged to the Review Queue now takes the caveat shade. Its hover opens with
"under review: <why>". The legend keeps its three shades and "computed here".

The why is the open Review Queue row of the series the audit cell reads, in plain words. The reader follows the cell's
"Working" reference into the audit file, reads the series its formula names, and matches the open rows of the Review
Queue tab. `reader_look._review_notes` does this. The plain words for each reason code are in
`reader_words.REVIEW_REASON_WORDS`. The audit's own "FLAGGED" caveat line gives way to the new line. The note as built
is kept in `_asbuilt` for the read-only checks.

18 cells take the new note on the dumps. Two examples:

- Compare, Pyth, Fees, 90 days: "under review: fees: its level broke away from its recent median (7.395 on 2026-12-01
  against 2,432 on 2026-11-25)".
- Burns tokens (A4), GEODNET, Issuance or release, 90 days: "under review: tokens released from the pre-minted pool: it
  moved more than its change limit in one step (85,775 on 2026-10-12 against 1.1m on 2026-10-05)".

The Data label reads the audit cell's fill and note, not the reader's. A review-flagged number still counts as a data
caveat. The Data labels on Home and All projects did not change.

## 3. Charts

- The "1b. A1 key" line stood at R4, right of chart 1, and ran off the page. It now sits in row 3, under the subtitle.
  Chart 1 starts one row lower.
- Chart 4's project names now sit at the chart's left edge. Uniswap's negative bar no longer covers its name.

## 4. The lumpy rule on the 30-day burn change

`reader._thirty_day_change` now tests `config.LUMPY_SHARE` for "Burn change, 30d vs prior 30d", as lane D's 8c did for
the revenue change. A window carried by two days or fewer reads "lumpy". The change it would read is on hover.

One frozen cell moves on the dumps. It is declared in `tests/fixtures/frozen_moves_r45d_burn.json`, loaded by
`config._load_r45d_moves`, reason "Jake 2026-12-10 R45d lumpy burn".

| Project | Cell | Before | After |
|---|---|---|---|
| Sky | reader Business, Burn change, 30d vs prior 30d | +157.7% (1.5769) | lumpy (100.0% of its latest 30 days of stage-2 burn on 2026-10-12) |

This move waits on Jake's yes. The audit does not move: the audit workbook compared by content with the build before
this lane shows 0 differences.

## 5. C4: why the card dropped, and the fix

The cards are built while the reader is still being built. The look writes Jake's header words last. The handover map
names a column by its final words. C4 asks for "Rank in archetype" on the old Summary. The handover sends that to
"Compare|Rank in category". At that moment the column on Compare still reads "Rank in archetype", so the lookup missed.
The same lookup on the finished reader finds it.

The fix is in `reader_handover.resolve`. Where the final header is not yet on the tab, it uses the same column under its
built words: the header the look turns into the final one, or the header asked for. Every card still asks through the
handover, so a later rename cannot break it. No new string is hard-coded. The card rules and the floor of 5 are
unchanged.

All nine cards' quoted headers were checked on the dump build, as the cards read them mid-build. Every quoted header now
resolves.

| | Rendered | Omitted |
|---|---|---|
| Before the fix | C3, C5, C7, C8, C9 | C1 condition; C2 not on the reader (no Morpho row on Networks); C4 not on the reader (no header 'Rank in category'); C6 condition |
| After the fix | C3, C5, C7, C8, C9 | C1 condition; C2 not on the reader (no Morpho row on Networks); C4 condition (rank 2, key 0.34); C6 condition |

On the dumps C4 does not render after the fix either: Hyperliquid ranks 2 in A3 with a key of 0.34. On Jake's live store
it renders where its condition holds.

No other card dropped for this reason. C2 is omitted as "not on the reader", but for a row: Morpho is not on Networks
(A2). It was not on the old A2 tab either, so C2 has not rendered since before R45.

Why nothing caught it. `highlights.build_cards` catches a missing cell and treats it like a condition not met. The build
only logs "omitted". The floor of 5 was still met. The read-only checks read the finished reader, where the header
resolves, so they cannot see a miss that exists only mid-build. What would catch it: treat an omission for "a cell it
quotes is not on the reader" as a build error, or as a FAIL line in the Run Log, apart from a condition not met. C2's
standing Morpho miss would need an answer first.

## 6. The scope addition

### 4. Small numbers

A percentage under 1% either way, and not 0, shows two decimals. Ethereum's holder value yield reads 0.02%, not 0.0%.

- Cells: a number format alone cannot do it in both Excel and LibreOffice. A conditioned section drops the minus sign of
  a small negative in LibreOffice. Each percentage cell keeps its format. One conditional format per run of cells gives
  a value under 1% the same format with two decimals. `reader_look._small_percent` does this on every visible tab, Home,
  Leaderboards and the Project page included.
- Sentences: `reader_words.pct` replaces `reader_theme.pct` on Home, Leaderboards and the Project page.
- No value changes.

### 5. "What changed"

THE RULE: a project's revenue move and its holder revenue move are one line when both read the same stored series, or
when both 30-day changes are the same number to one part in a billion. The line names both: "revenue and holder revenue
up 36.5% on the 30 days before". On the dumps the rule merges Chainlink, GEODNET and Solana. Solana's two lines read
different series with the same change, as Jake saw. Ethereum reads one series for both, and has no 30-day change on the
dumps. None of the three is in the top eight on the dumps, so the feed shown does not change. Near's revenue and holder revenue read 122.3% and 120.5% and stay two lines.

### 6. Price, 30 days

Home's price card is titled "Price, 30 days". It shows the top three and the bottom three. Leaderboards keeps the full
list under "Price movers".

### 8. Ethereum's project notes

The Definition column of the Project notes tab and the Project page. The hover on each name keeps the full build
definition. These cells are not frozen.

| Column | Before | After |
|---|---|---|
| Consensus part of yield | Consensus part (d Eth2Staking ÷ ETH on the beacon chain). | Consensus part of yield: the part of a staker's yield that the protocol pays as new ETH for validating. It is paid on the beacon chain. |
| Execution part of yield | Execution part (relay-delivered value + non-relay priority fees ÷ the same; MEV INCLUDED where held). | Execution part of yield: the part of a staker's yield that users pay, as priority fees and MEV, to the validator that proposes their block. |
| Issuance ÷ protocol maximum | Issuance ÷ protocol maximum 166.32·√staked (consensus-specs; <1 = missed duties). | Issuance ÷ protocol maximum: how close staking rewards are to the most the protocol allows. Below 1 means some validators missed duties. |

Each still ends "Moved from Chains (A1)."

## 7. Presentation fixes seen in the renders

- Pays holders (A3): "Emissions and unlocks, % of float" took three lines and ran into "Buyback status". A key column's
  header now takes two lines at most. `reader_look._style_data_tab`.

## 8. Checks

- `project_freeze.py --compare all`: 0 undeclared moves on all 20 projects, run after each commit.
- `measuring_guard.py --compare tests/fixtures/guard_baseline.json`: 0 violations.
- The three named test files: 31 passed.
- `recalc_check.py` on the final reader: 5,849 formulas, 0 mismatches, 0 errors.
- `r45_equivalence.py` against the shared baseline reader, saved in `docs/r45_equivalence.txt`: not mapping 96, the same
  96. Declared value moves 98: lane D's 97 and Sky's burn change.
- Audit workbook against the build before this lane, by content: 0 differences.

## 9. Renders

`docs/r45_renders/`: home, leaderboards, compare, charts, chains_a1, networks_a2, pays_holders_a3, burns_tokens_a4,
project_hyperliquid, project_ethereum. Through LibreOffice from the final reader.
