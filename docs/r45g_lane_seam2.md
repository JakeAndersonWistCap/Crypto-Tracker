# R45g lane SEAM2: Jake's seam rule for stitched prices (2026-12-10)

Worktree branch from `claude/post-freeze` at 19a357a. Not pushed. Item 2 of Jake's fourth message of 2026-12-10.

Every number below is from one build of the dumps (as-of 2026-10-13, plus the append fixtures). "Before" is R45f's build
of the same tree (docs/r45f_lane_seam.md). 19a357a only merges R45f, so its code is R45f's code. No CoinGecko or
DefiLlama read was made from this container.

## 1. The rule

Jake: "A stitched price passes when the 5 days after the seam agree within 2% AND the move from the old source's last
day to the new source's first day is under 10%. Pyth and Solana have no overlap, so they stay unchecked."

The definitions, from the code:

- The seam day is CoinGecko's first stored day of `price_usd`. That is the later leg, `price_usd` rows whose measuring
  point is `coingecko`. This is unchanged from R45e and R45f.
- The 5 days after the seam are the calendar days seam+1 to seam+5. The seam day is not one of them. Each day is
  compared where both legs hold a value: `price_usd_llama` (DefiLlama coins) and CoinGecko's `price_usd`. Fewer than 5
  such days reads UNCHECKED. Every one of the 5 must be within 2%.
- The old source's last day is the last day before the seam that the stitched `price_usd` takes from DefiLlama. These
  are its `defillama_coins:history` rows, written by `build_workbook._price_history_views`.
- The new source's first day is the seam day, CoinGecko's first row.
- The move is abs(new first ÷ old last − 1). It passes when it is under 10%. No old-leg day reads UNCHECKED.
- PASSED needs both parts. NOT PASSED is when both are measured and either fails. UNCHECKED is when either part cannot
  be measured.

## 2. What changed

- `build_workbook._seam_window_overlap` now applies the rule above in place of R45f's 5-days-either-side window.
- `build_workbook.handover_overlap` hands it one more series: the stitched series' old leg, named by the spec.
  That is a one-line change to the call. Nothing else in `handover_overlap` changed.
- The overlap spec gets `jump_pct` 10, `old` `price_usd` and `old_point` `defillama_coins:history`. `min_each_side`
  is removed. The block is at the tail of `config.py` (R45g LANE SEAM2).
- `only_if_stitched`, the legs, the 2%, `HANDOVER_OVERLAP` and `reader_labels` are as before.
- The text still opens "OVERLAP CHECK PASSED", "NOT PASSED" or "UNCHECKED".

## 3. The result per project

| Project | Seam day | 5 days after: worst gap | Old last day and price | New first day and price | Move | Result |
| --- | --- | --- | --- | --- | --- | --- |
| Aerodrome | 2025-09-12 | 5 of 5, +0.39% on 09-15 | 09-11 $1.15 | 09-12 $1.2630 | +9.82% | PASSED |
| Chainlink | 2025-09-12 | 5 of 5, −0.06% on 09-15 | 09-11 $23.56 | 09-12 $24.4684 | +3.86% | PASSED |
| Ethereum | 2025-09-12 | 5 of 5, −0.14% on 09-13 | 09-11 $4,349 | 09-12 $4,455.91 | +2.46% | PASSED |
| GEODNET | 2025-09-12 | 5 of 5, −0.29% on 09-13 | 09-11 $0.161645 | 09-12 $0.178774 | +10.60% | NOT PASSED |
| Hyperliquid | 2025-09-12 | 5 of 5, +0.11% on 09-13 | 09-11 $55.41 | 09-12 $57.0943 | +3.04% | PASSED |
| Maple | 2025-09-12 | 5 of 5, −0.07% on 09-16 | 09-11 $0.443285 | 09-12 $0.465287 | +4.96% | PASSED |
| Near | 2025-09-12 | 5 of 5, −0.14% on 09-15 | 09-11 $2.73 | 09-12 $2.74606 | +0.59% | PASSED |
| Pendle | 2025-09-12 | 5 of 5, +0.08% on 09-16 | 09-11 $4.79 | 09-12 $5.33659 | +11.41% | NOT PASSED |
| Sky | 2025-09-12 | 5 of 5, +0.13% on 09-13 | 09-11 $0.072338 | 09-12 $0.072183 | −0.21% | PASSED |
| Pyth | 2025-12-02 | 0 of 5, no common day | 12-01 $0.0735706 | 12-02 $0.0676560 | −8.04% | UNCHECKED |
| Solana | 2025-09-12 | 0 of 5, no common day | 09-11 $224.04 | 09-12 $228.688 | +2.07% | UNCHECKED |

Seven pass. GEODNET and Pendle do not pass, on the move alone. Their 5 days after the seam agree within 0.3%.

The move compares two days, so it holds one day of market movement as well as any source difference. R45f measured the
two sources on the seam day itself: GEODNET and Pendle agreed there within 0.3%. So their 10.6% and 11.4% are the
market moving between 2025-09-11 and 2025-09-12, as both sources saw it. The rule was not loosened for that. Aerodrome
passes at 9.82%, close to the bound.

Pyth and Solana stay UNCHECKED, as Jake said. Their stitched price does take its older days from DefiLlama, so the move
is measured. But no DefiLlama coins price is stored after the seam, so the 5 days after it cannot be compared.

The other nine frozen projects have no seam on the dumps, and no check is written: Aave, Aethir, Ether.fi, Fluid,
Morpho, OriginTrail, Plume, Uniswap and World Mobile.

Before (R45f): all nine with both legs read UNCHECKED, and Pyth and Solana read UNCHECKED.

### 3.1 Lane CG's bad CoinGecko days

Lane CG re-reads CoinGecko rows dated 2026-01-10 to 2026-03-27. Every day this rule reads is far from them:

- the nine 2025-09-12 seams read 2025-09-11 to 2025-09-17;
- Solana reads 2025-09-11 and 2025-09-12;
- Pyth reads 2025-12-01 to 2025-12-07.

The latest is 2025-12-07, 34 days before 2026-01-10. So lane CG's overwrite cannot change any result above.

## 4. Data labels, before and after

A stitched price counts as sound only when a passed check sits on the same cell (docs/r45b_lane_phome.md). Three labels
move. Four more projects gain one sound number without a label change.

| Project | Before | After | Moves |
| --- | --- | --- | --- |
| Aave | Good 8/8 | Good 8/8 | |
| Aerodrome | Thin, lumpy 4/8 | OK, lumpy 5/8 | label |
| Aethir | Thin 4/8 | Thin 4/8 | |
| Chainlink | OK, lumpy 6/8 | Good, lumpy 7/8 | label |
| Ether.fi | Thin 5/8 | Thin 5/8 | |
| Ethereum | OK 5/8 | OK 6/8 | count only |
| Fluid | Thin 5/8 | Thin 5/8 | |
| GEODNET | Good, lumpy 7/8 | Good, lumpy 7/8 | price not passed |
| Hyperliquid | OK, lumpy 6/8 | Good, lumpy 7/8 | label |
| Maple | Thin 4/8 | Thin 5/8 | count only: the key number still waits on data |
| Morpho | Thin 5/8 | Thin 5/8 | |
| Near | OK 4/7 | OK 5/7 | count only |
| OriginTrail | OK 6/8 | OK 6/8 | |
| Pendle | Thin, lumpy 4/8 | Thin, lumpy 4/8 | price not passed |
| Plume | Good 7/8 | Good 7/8 | |
| Pyth | Thin 1/8 | Thin 1/8 | unchecked |
| Sky | Good, lumpy 7/8 | Good, lumpy 8/8 | count only |
| Solana | Thin 6/8 | Thin 6/8 | unchecked |
| Uniswap | Good, lumpy 7/8 | Good, lumpy 7/8 | |
| World Mobile | Thin, lumpy 6/8 | Thin, lumpy 6/8 | |

## 5. Frozen cells

The three label moves are on `reader|All projects|Data`. That column is new in the R45 presentation handover, so
`project_freeze` does not compare it against a baseline. They are declared all the same, as Jake asked, in
`tests/fixtures/frozen_moves_r45f_seam.json`, loaded by R45f's `config._load_r45f_seam_moves`:

| Project | Cell | Before | After |
| --- | --- | --- | --- |
| Aerodrome | reader\|All projects\|Data | Thin · lumpy | OK · lumpy |
| Chainlink | reader\|All projects\|Data | OK · lumpy | Good · lumpy |
| Hyperliquid | reader\|All projects\|Data | OK · lumpy | Good · lumpy |

The reason on each is "Jake 2026-12-10 R45g seam rule". They wait on Jake's yes.

No other frozen cell moved. `project_freeze --compare all` read 0 undeclared moves on all 20 before the declarations
were written, and again after.

Confidence decimals do not move. A band fill cannot change here. `confidence_for` already writes the STITCHED SERIES
reason on every stitched price, so the cell is amber either way, and a passed check only adds its text to that reason.
The hover counts of sound numbers change on the seven projects above. Comments are not frozen.

## 6. Checks

| Check | Result |
| --- | --- |
| `free -g` before each build | 7 to 10 GB available |
| `python project_freeze.py --compare all` | 0 undeclared moves on all 20 projects |
| `python measuring_guard.py --compare tests/fixtures/guard_baseline.json` | 0 violations, 0 accepted losses |
| The three float test files | 31 passed |
| `python recalc_check.py` on the reader | 5,847 formulas, 0 mismatches, 0 errors |

No bound or tolerance was loosened. No allowlist entry was added. No new test was written.

## 7. Files

- Changed: `build_workbook.py` (`_seam_window_overlap`, and the one call to it in `handover_overlap`), `config.py`
  (the R45g block at the tail), `tests/fixtures/frozen_moves_r45f_seam.json` (three declarations).
- New: this file.
- Not touched: the CoinGecko re-read script and the review queue (lane CG), Aerodrome's epoch reader (lane AEPOCH).
