# R45 lane B7: the four category pages

Worktree branch from `claude/post-freeze` at 48899e8. Not pushed.

## 1. What a category page looks like now

- Row 1 is the page name and the tint legend.
- Row 2 is a box labelled "What we look for". It holds the category's three lines from the brief, word for word.
- Row 3 is one hint line: "Ranked by the first column. Click + above the columns for the rest. Changes follow the
  period picked on Compare (B2)."
- Row 4 is the header row. Project and Token come first. The key columns follow in the brief's order.
- Every other column sits in a collapsed group to the right. Nothing was deleted.
- The main projects come first. A divider row reads "Also has this mechanism". The other projects follow it.
- Networks (A2) has no other projects today, so it has no divider row.
- A parked project stays greyed. It sorts last inside its own block.

The three lines and the key columns live in `config.CATEGORY_PAGES`, next to `config.PROJECT_BRIEF`. Each key column is
a pair: the header Jake wants, then the column the build already makes. Jake can edit the words or the order there.

## 2. Key columns and where each comes from

### Chains (A1)

| Shown header | Column it was before | Audit source |
| --- | --- | --- |
| Settlement per token 1-yr change | Settlement per token, 1-yr change | the A1 rank key |
| FDV | FDV | Master, FDV ($) |
| Fees ÷ FDV | Fees ÷ FDV, a year | Master, Fees ÷ FDV (annualised) |
| Net issuance after burn % a year | Net issuance after burn, % a year | NET ISSUANCE AFTER BURN, annualised % |
| Stakers' yield minus T-bill | Stakers' yield minus T-bill | Spread over the 3-month T-bill: Total yield — stakers |
| Stablecoins on chain | Stablecoins on chain | Stablecoin supply on chain ($) |
| Stablecoins change | Stablecoins, selected period | the selected-period formula on stablecoin_supply_usd |

### Networks (A2)

| Shown header | Column it was before | Audit source |
| --- | --- | --- |
| Revenue ÷ emissions | Network economics: rev ÷ emissions | the A2 rank key |
| Customer revenue 90 days | Customer revenue, 90 days | Customer revenue Q0 ($) |
| Customer revenue growth | Customer revenue growth, period | the selected-period formula on customer_revenue_usd |
| Free float ÷ ARR | Free float ÷ ARR (x) | FREE FLOAT ÷ ARR (x) |
| Total dilution % of float a year | Total dilution, % of float a year | TOTAL DILUTION = emissions + unlocks |
| Utilisation | Utilisation | Capacity utilisation (latest) |

### Pays holders (A3)

| Shown header | Column it was before | Audit source |
| --- | --- | --- |
| Revenue to holders ÷ new supply | Revenue to holders ÷ new supply (x) | the A3 rank key |
| Holder value yield | Holder value yield | HOLDER VALUE YIELD |
| Net holder yield | not on this page before | NET HOLDER YIELD |
| Payout ratio | Payout ratio | Payout ratio — the project's own net basis |
| Revenue growth | Revenue growth, selected period | the selected-period formula on revenue |
| Total dilution % of float a year | Total dilution, % of float a year | TOTAL DILUTION = emissions + unlocks |
| Buyback status | Buyback status | Buyback status |

### Burns tokens (A4)

| Shown header | Column it was before | Audit source |
| --- | --- | --- |
| Burn ÷ issuance | Burn ÷ issuance (x) | BURN ÷ ISSUANCE (x), the A4 rank key |
| Issuance − burn % a year | Issuance − burn, % a year | ISSUANCE − BURN, annualised % of circulating |
| Burn share of fees | Burn share of fees | Burn as share of fees (measured) |
| Fees ÷ FDV | Fees ÷ FDV, a year | Master, Fees ÷ FDV (annualised) |
| Burn growth | Burn growth, selected period | the selected-period formula on burn |

### What Jake named that was not on the page

- Net holder yield was not a column on Pays holders (A3). Nothing was computed for it.
- The page now shows the audit cell NET HOLDER YIELD. Compare and All projects already show that same cell.
- All 21 rows match Compare in value and in tint.
- It is declared as an added column in `r45_rename_b7.json`. It adds 21 new reader cells.
- To take it out, remove one line in `reader.tab_specs`, one pair in `config.CATEGORY_PAGES` and the "added" entry.

Four key columns are the frozen selected-period columns, shown as they are: Stablecoins change, Customer revenue
growth, Revenue growth and Burn growth. They follow the period picked on Compare.

## 3. The groups

- The outline has two levels. Excel merges two neighbouring groups of the same level into one, so one level could
  not keep the blocks apart.
- Level 1 holds the rest of "Rank and key", then "Valuation", "Last four quarters" and "Drivers".
- Level 2 holds the "More" blocks: "More: value to holders" and the other three.
- All groups are closed when the file opens. The band labels in row 3 name each block when it is open.
- The rank column, "Rank in A1" and its siblings, is in the first group. The page is already sorted by it.

## 4. Handover

- `tests/fixtures/r45_rename_b7.json` holds 23 header entries. Each maps the baseline key straight to the final key.
- 16 are key columns that took Jake's wording.
- 7 are the columns that all read "Quarter change" on A1, A2 and A4. They were frozen under their column number.
  A moved column would have changed that number. Each now has its own header, such as "Quarter change: net issuance".
- `reader_handover.new_key` now looks up a header with its column number first, so those seven old keys resolve.
- The divider row has text only in column A. The box is in row 2, above the header row. No check reads either as a
  project row.
- The hidden `_asbuilt` sheet still restores the built headers and band labels for the read-only checks.

## 5. Checks on the final build

- Audit workbook against the baseline, by content: 0 differences. 1,293,588 filled cells compared. Data rows 23,843
  on both sides.
- Equivalence, saved in `docs/r45_equivalence.txt`: old cells 5,968. Keys renamed 5,294. Cells equal 4,539. Codes
  relabelled 1,083. Not equal 96. The list of 96 is the same list as before this lane.
- New cells with no old cell: Pays holders (A3), Net holder yield, 21.
- Category pages against the reader built at 48899e8: 3,614 project cells. 0 values differ. 0 tints differ. 0 number
  formats differ. 35 hovers differ, because a hover now opens with the shown header or carries the full Buyback
  status text.
- `project_freeze.py --compare all`: 0 undeclared moves on all 20 projects.
- `measuring_guard.py --compare tests/fixtures/guard_baseline.json`: 0 violations.
- `recalc_check.py` on the reader: 0 mismatches, 0 errors.
- `headline_check`: 434 lines, identical to the 48899e8 build.
- `contradictions`: 0, as before.
- `done_check`: 625 lines. Every project has the same READY or NOT READY as before. Three lines differ, all on
  PancakeSwap. One count rose by one because of the added Net holder yield cell. One line moved because the column
  moved.
- Links from Home, Leaderboards and Project into the category pages: 293 references, 0 land on a wrong row.
- The three named test files pass.

## 6. Side effects outside the four pages

- Home, Data health: the "Waiting on" lists name key columns by the shown header. Seven projects count one more
  waiting cell, from the added column. The order of names follows the new column order.
- Project, "Waiting on": same naming.
- Project notes, one cell: its reference points at a different helper column with the same value.
- No value on any other page changed.

## 7. Not built as written, and things to know

- The outline has two levels, not one group per block. See section 3.
- Row 3 carries a hint line. The brief did not ask for it. It is the constant `reader.CATEGORY_HINT`.
- The Project page still titles the category key in the built wording, for example "Settlement per token, 1-year
  change". `reader_column_map.csv` also keeps the built headers.
- World Mobile shows Utilisation 60000.0% on Networks (A2). The audit cell holds that value. It was there before
  this lane and it is now in a key column. It was not touched.
- This lane edited `reader_look.py`, `reader_words.py`, `reader_handover.py`, `reader_labels.py` and
  `reader_project.py` as well as `reader.py` and `config.py`. `reader_theme.py` was not touched.

## 8. Renders

`docs/r45_renders/chains_a1.png`, `networks_a2.png`, `pays_holders_a3.png`, `burns_tokens_a4.png`. Groups closed.
