# R45e lane S: the price seam check (item 3) and Updated by cadence (item 2), 2026-12-10

Worktree branch from `claude/post-freeze` at 5d51d06. Not pushed. Every number below is from one build of the dumps
(as-of 2026-10-13, plus the append fixtures). "Before" is a build of 5d51d06 unchanged. "After" is this branch.

## 1. Item 3: the stitched-price seam check

### 1.1 What was built

- No new mechanism. The price handover (`config` series_handover `price_usd`, DefiLlama history then CoinGecko) now
  carries an `overlap` spec. The existing `build_workbook.handover_overlap` runs it on every build. The result goes
  into `build_workbook.HANDOVER_OVERLAP`, and `confidence_for` writes it on the cell as before:
  "DECLARED HANDOVER (2026-10-12): OVERLAP CHECK PASSED" or "NOT PASSED".
- The two legs as stored series. Leg a is `price_usd_llama`: DefiLlama's coins API, the same API the older leg is read
  from. Leg b is CoinGecko's own rows of `price_usd` (measuring point `coingecko`).
- The rule. At least 5 days that both legs hold. On every one of those days the two agree within 2%. It is every day,
  not the mean. This is the stricter reading. Every common day is compared. No window was chosen.
- One small addition to the machinery: `only_if_stitched`. The check runs only where the build's `price_usd` holds
  more than one measuring point. A CoinGecko-only price has no seam. Without this, a failed check would have turned
  a green price amber on a project that has no stitch.
- The seam date is CoinGecko's first stored day of `price_usd`.

### 1.2 The result per project

| Project | Seam | Common days | Worst gap | Days outside ±2% | Result |
| --- | --- | --- | --- | --- | --- |
| Aerodrome | 2025-09-12 | 397 | +66.39% on 2026-03-22 | 73 | NOT PASSED |
| Chainlink | 2025-09-12 | 397 | +16.79% on 2026-03-08 | 73 | NOT PASSED |
| Ethereum | 2025-09-12 | 397 | -3.63% on 2026-02-23 | 4 | NOT PASSED |
| GEODNET | 2025-09-12 | 396 | +15.11% on 2026-03-05 | 48 | NOT PASSED |
| Hyperliquid | 2025-09-12 | 397 | -3.07% on 2026-02-23 | 1 | NOT PASSED |
| Maple | 2025-09-12 | 397 | +6.40% on 2026-03-23 | 29 | NOT PASSED |
| Near | 2025-09-12 | 397 | +8.45% on 2026-02-06 | 4 | NOT PASSED |
| Pendle | 2025-09-12 | 396 | +47.56% on 2026-02-08 | 28 | NOT PASSED |
| Sky | 2025-09-12 | 397 | -3.14% on 2026-02-23 | 1 | NOT PASSED |
| Pyth | 2025-12-02 | 0 | none | none | UNCHECKED: no DefiLlama coins price is stored on the dumps |
| Solana | 2025-09-12 | 0 | none | none | UNCHECKED: no DefiLlama coins price is stored on the dumps |

The other nine have no seam on the dumps. Their price is CoinGecko alone, green, and no check is written on it.

- Aave, OriginTrail and World Mobile hold no `price_usd_llama` at all.
- Aethir, Ether.fi, Fluid, Morpho and Uniswap hold `price_usd_llama` only from 2026-09-05. That is after CoinGecko's
  first day, so nothing is stitched. For the record, their 38 common days all agree within 0.6%.
- Plume's `price_usd_llama` starts on CoinGecko's first day, so nothing is stitched either.

Hyperliquid and Sky miss by one day each, and Ethereum by four. The worst day of all three is 2026-02-23. That looks
like a volatile day read at two different times of day. It is not proven.

### 1.3 Which labels move

None. A check not passed is a data caveat, and so was the unchecked stitch before it. No band fill changed. No
frozen cell moved, so `tests/fixtures/frozen_moves_r45e_seam.json` is not needed and was not written.

Jake named Aave, Ethereum, Hyperliquid, Morpho and OriginTrail. On the dumps only Ethereum and Hyperliquid have a
stitched price. Aave, Morpho and OriginTrail's prices are green there. Their live stitch cannot be judged from the
dumps.

For Jake, a decision. If the seam is judged only near the seam, the result changes. On the 30 days from the seam, all
nine pass, with a worst gap of 1.61% (GEODNET). If the price then counted as sound, these labels would move:
Hyperliquid OK to Good, Chainlink OK to Good, Aerodrome Thin to OK. Ethereum would stay OK at 6 of 8. Near would stay
OK. That reading was not built, because choosing a window after seeing it pass would loosen the check.

## 2. Item 2: Updated respects cadence

### 2.1 The rule

- Each series behind the row's headline numbers is judged against its own cadence by `config.cadence_state`. That is
  lane F's function, the same one Jake's laptop block prints (docs/r45e_laptop_block_f.md). So the reader and the block
  cannot disagree.
- Daily: current when it holds the as-of day or the day before.
- Weekly: current when it holds the latest complete week. The last day held is at most 13 days before the as-of.
- Monthly: current when it holds the previous calendar month.
- A series with a declared staleness window, a hand entry, an event-driven series and a retired one follow lane F's
  rules for them.
- Updated is the oldest last day held among the series that are behind their cadence.
- With none behind it is the as-of date. Where the oldest series is a current monthly one it reads "<month>, monthly".
  Sky reads "Sep, monthly" on the dumps. On Jake's live store it would read "Nov, monthly".
- The hover names every series with its last day, its cadence, and "current" or "BEHIND its cadence".

### 2.2 Where the cadence comes from, and the merge with lane F

My first version derived cadence itself. After lane F merged, `reader_labels` calls `config.cadence_state` and keeps
no derivation of its own. On the 20 projects of the dump build the two rules agreed on every series but one:

- Pendle's holder value (`holder_value_revenue_usd`, held to 2026-09-21). My rule read it daily, so behind. Lane F
  reads its declared 30-day staleness window (`stale_after_days`), so current. Lane F's is kept. Pendle's Updated now
  reads the as-of date, 2026-10-13, instead of 2026-09-21.

`data_label` keeps "updated" as a date. The new keys are "updated_text", "behind" and "cadence". All projects, the
Project page (`reader_project.py`) and the Leaderboards hover (`reader_boards.py`) all show "updated_text" where
there is one, so Sky reads "Sep, monthly" on each.

### 2.3 Updated per project, before and after

| Project | Before | After | Behind its cadence |
| --- | --- | --- | --- |
| Aave | 2026-12-01 | 2026-10-13 | none |
| Aerodrome | 2026-10-01 | 2026-10-11 | holder value, daily, held to 10-11 |
| Aethir | 2026-10-05 | 2026-10-13 | none |
| Chainlink | 2026-10-12 | 2026-10-13 | none |
| Ether.fi | 2026-10-11 | 2026-10-11 | revenue, daily |
| Ethereum | 2026-10-13 | 2026-10-13 | none |
| Fluid | 2026-10-10 | 2026-10-10 | revenue, daily |
| GEODNET | 2026-10-13 | 2026-10-13 | none |
| Hyperliquid | 2026-10-13 | 2026-10-13 | none |
| Maple | 2026-08-31 | 2026-08-31 | holder value, monthly, holds August, not September |
| Morpho | 2026-10-12 | 2026-10-13 | none |
| Near | 2026-10-12 | 2026-10-13 | none |
| OriginTrail | 2026-12-03 | 2026-10-13 | none |
| Pendle | 2026-09-21 | 2026-10-13 | none: holder value is on a declared 30-day window (lane F) |
| Plume | 2026-10-13 | 2026-10-13 | none |
| Pyth | 2026-12-01 | 2026-10-13 | none |
| Sky | 2026-09-30 | Sep, monthly | none |
| Solana | 2026-12-02 | 2026-10-13 | none |
| Uniswap | 2026-10-12 | 2026-10-13 | none |
| World Mobile | 2026-12-01 | 2026-10-13 | none |

Aave, OriginTrail, Pyth, Solana and World Mobile hold rows past the build's as-of from their append fixtures. With
none behind they read the as-of date.

## 3. Data labels, before and after

No label moved.

| Project | Before | After |
| --- | --- | --- |
| Aave | Good 8/8 | Good 8/8 |
| Aerodrome | Thin, lumpy 4/8 | Thin, lumpy 4/8 |
| Aethir | Thin 4/8 | Thin 4/8 |
| Chainlink | OK, lumpy 6/8 | OK, lumpy 6/8 |
| Ether.fi | Thin 5/8 | Thin 5/8 |
| Ethereum | OK 5/8 | OK 5/8 |
| Fluid | Thin 5/8 | Thin 5/8 |
| GEODNET | Good, lumpy 7/8 | Good, lumpy 7/8 |
| Hyperliquid | OK, lumpy 6/8 | OK, lumpy 6/8 |
| Maple | Thin 4/8 | Thin 4/8 |
| Morpho | Thin 5/8 | Thin 5/8 |
| Near | OK 4/7 | OK 4/7 |
| OriginTrail | OK 6/8 | OK 6/8 |
| Pendle | Thin, lumpy 4/8 | Thin, lumpy 4/8 |
| Plume | Good 7/8 | Good 7/8 |
| Pyth | Thin 1/8 | Thin 1/8 |
| Sky | Good, lumpy 7/8 | Good, lumpy 7/8 |
| Solana | Thin 6/8 | Thin 6/8 |
| Uniswap | Good, lumpy 7/8 | Good, lumpy 7/8 |
| World Mobile | Thin, lumpy 6/8 | Thin, lumpy 6/8 |

## 4. Frozen cells

Between the two builds only `reader|All projects|Updated` moved, on 12 projects. It is a column the R45 handover
declares as new, so it is not frozen. No audit cell and no Summary confidence moved.

## 5. Checks

| Check | Result |
| --- | --- |
| `python project_freeze.py --compare all` | 0 undeclared moves on all 20 projects. Exit code 0. |
| `python measuring_guard.py --compare tests/fixtures/guard_baseline.json` | 0 violations. 0 accepted losses. |
| The three float test files | 31 passed |
| `python recalc_check.py` on the reader | 5,848 formulas, 0 mismatches, 0 errors |

## 6. Files

- Changed: `config.py` (the price overlap spec), `build_workbook.py` (`only_if_stitched`), `reader_labels.py`
  (`series_state`, `_updated`, `updated_note`, `UPDATED_RULE`), `reader.py` (the Updated cell, its header note and the
  glossary line), `reader_project.py` and `reader_boards.py` (Updated shows `updated_text`).
- New: this file.
- Not touched: `reader_home.py`, `highlights.py`, `reader_look.py`, fetch code.
