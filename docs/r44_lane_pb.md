# R44 lane PB: the payout ratio takes the weaker band of its two inputs (2026-12-09)

This lane carries out Jake's decision of 2026-12-09 on lane OT5b's payout diagnosis (`docs/r44_lane_ot.md` section 12).
It is committed on the lane's branch and not pushed or merged.

Jake's words: "The payout cell takes the weaker band of its two inputs (holder_value_revenue_usd and revenue_usd), on
every project that shows a payout. If revenue is 0 or blank, the payout reads n/a and has no band. It doesn't count
toward confidence either way."

## Short answer

- Both CP payout columns now carry a band. One is "Payout ratio — gross" and the other is "Payout ratio — the project's
  own net basis".
- Each payout cell that reads a number takes the weaker band of the two series it divides. RED is weaker than AMBER.
  AMBER is weaker than GREEN.
- A payout that reads n/a or BLOCKED has no band. It is not counted toward confidence, as before.
- The reader's Payout ratio cells on Summary, Comparison and A3 copy the new fill from CP. No reader code changed.
- 12 frozen cells move. Each is the Summary "Confidence (share green)" of a frozen project. All 12 are declared.
- No project shows a payout number over a revenue that is 0 or blank.
- `python project_freeze.py --compare all` reads 0 undeclared moves on all 20 frozen projects. The guard reads 0
  violations.

## 1. The rule as built

The code is `build_workbook._weaker_input_band`, `_reads_number` and `payout_inputs`. The payout columns name the two
series in a new column key, `band_of_fn`. The table writer applies it only where the column names no single metric.

The inputs are the series the payout formula reads. `payout_inputs` gives them, and the payout formula now uses the
same function, so the two cannot drift apart. The holder value is `holder_value_revenue_usd`. On Aerodrome it is
`holder_value_fees_only_usd`, because liquid bribes are credited there. The net basis divides by the project's revenue
basis. The gross basis divides by the project's fees headline. Each name passes through the project's metric alias, as a
one-series cell's does.

Some projects read other series than the plain two.

- Uniswap's net payout reads the S13 share series `holder_value_revenue_s13_share_tokens` and
  `revenue_s13_share_tokens`. Both are GREEN.
- Pendle reads the lag-matched bases `revenue_usd_lagm` and `fees_total_usd_lagm`.
- Near and Hyperliquid divide by `revenue_total_usd` on the net basis and `fees_total_usd` on the gross basis.
- Sky's net basis is `net_revenue_pre_distribution_usd`.
- Ethereum's gross basis is `fees_usd_blockscout`, through its metric alias.
- Chainlink's gross basis is `customer_revenue_usd`.

No project's payout reads a `_s13d` series on this build.

The band is the weaker of the two Data-row bands. The cell's comment opens with it, for example "AMBER — a real number,
qualified: the weaker band of the two series this ratio divides (holder_value_revenue_usd AMBER, revenue_usd AMBER)".
The reason of each input at that band follows, as a one-series cell carries its AMBER reason. A GREEN cell names both
GREEN inputs.

The inputs' status notes carry over as they do on a one-series cell. A manual input gives the manual fill and its note.
A stale input gives the stale fill and its note. A review flag gives the review fill and its note. Pendle's two
lag-matched bases are stale, so both of Pendle's payout cells take the stale fill. The reader does not count that fill
as green.

An input with no Data row, or with the N/A band, gives the cell no band. The rule does not assume GREEN for it. No
payout that reads a number hit this case on the build of the dumps.

The existing flow-block rule still applies after this one. It turns a GREEN cell AMBER where a blocked token-flow
statement reads its series. No payout cell was affected on this build.

## 2. When the payout is n/a

A payout cell is banded only when it reads a number. The build evaluates the cell's formula with xlcalc as it writes it.
This is the evaluator that writes the file's stored values. The Data tab is written before any table, so the result is
the value the file shows. A cell that reads n/a, BLOCKED or blank gets no band.

A revenue of 0 or blank already reads n/a. The holder value is divided by revenue per covered day. A 0 divides by zero
and a blank Data cell holds an n/a text, so both fall to the n/a branch. On a project whose holder value is declared
absent, the formula reads n/a when the revenue is not above 0.

I checked every payout cell against its revenue on the build of the dumps. No payout shows a number over a 0 or blank
revenue. Morpho's revenue_usd is 0 in Q0, and its net payout reads "n/a — 0 ÷ 0". It has no band.

These payout cells read no number and have no band: World Mobile and Pyth on both bases, which are BLOCKED by unequal
coverage. Aethir's net basis is BLOCKED too. Ether.fi's gross basis reads n/a, because `fees_net_cashback_usd` is
blocked. Tron, Canton, Injective, Render and Venice AI read n/a on both bases, because no holder value is stored.

## 3. The reader's confidence

The reader's rule is unchanged. A Summary number counts as green when its source cell has the green fill. A cell that
reads n/a has no number, so it is counted neither as a number nor as green. That was already true of n/a payouts.

The Summary payout cell reads the net basis only. The gross basis feeds the payout note, not the count. So the gross
cell's band changes no confidence figure.

## 4. The moved cells on the frozen projects

The compare tracks values, not fills. So the only frozen moves are the 12 confidence cells below. Each is declared in
`tests/fixtures/frozen_moves_r44_pb.json` with why "Jake 2026-12-09 R44 PB". `config._load_r44_pb_moves` loads the file.
A cell declared before takes the new value as a later step under "then".

| Project | Cell | Before | After |
|---|---|---|---|
| Aave | reader Summary: Confidence (share green) | 0.75 (6 of 8) | 0.875 (7 of 8) |
| Ether.fi | reader Summary: Confidence (share green) | 0.625 (5 of 8) | 0.75 (6 of 8) |
| Ethereum | reader Summary: Confidence (share green) | 0.615384615 (8 of 13) | 0.692307692 (9 of 13) |
| Fluid | reader Summary: Confidence (share green) | 0.875 (7 of 8) | 1.0 (8 of 8) |
| GEODNET | reader Summary: Confidence (share green) | 0.5 (7 of 14) | 0.571428571 (8 of 14) |
| Maple | reader Summary: Confidence (share green) | 0.571428571 (4 of 7) | 0.714285714 (5 of 7) |
| Near | reader Summary: Confidence (share green) | 0.857142857 (6 of 7) | 1.0 (7 of 7) |
| OriginTrail | reader Summary: Confidence (share green) | 0.857142857 (6 of 7) | 1.0 (7 of 7) |
| Plume | reader Summary: Confidence (share green) | 0.5 (7 of 14) | 0.571428571 (8 of 14) |
| Sky | reader Summary: Confidence (share green) | 0.666666667 (8 of 12) | 0.75 (9 of 12) |
| Solana | reader Summary: Confidence (share green) | 0.6 (6 of 10) | 0.7 (7 of 10) |
| Uniswap | reader Summary: Confidence (share green) | 0.642857143 (9 of 14) | 0.714285714 (10 of 14) |

No project outside the frozen 20 changes its confidence. None of them shows a payout number on this build.

### The fills that change

Every payout cell had no fill before. Values do not change.

| Project | Gross payout | Gross band | Net payout | Net band |
|---|---|---|---|---|
| Aave | 0.0 | GREEN | 0.0 | GREEN |
| Aerodrome | 0.760 | AMBER | 1.000 | AMBER |
| Aethir | 0.0 | AMBER | BLOCKED | none |
| Chainlink | 0.944 | AMBER | 0.992 | AMBER |
| Ether.fi | n/a | none | 0.0 | GREEN |
| Ethereum | 0.301 | GREEN | 1.045 | GREEN |
| Fluid | 0.0 | GREEN | 0.0 | GREEN |
| GEODNET | 0.811 | GREEN | 0.811 | GREEN |
| Hyperliquid | 0.798 | AMBER | 1.008 | AMBER |
| Maple | 0.0246 | AMBER | 0.160 | GREEN |
| Morpho | 0.0 | AMBER | n/a (0 ÷ 0) | none |
| Near | 0.246 | GREEN | 0.953 | GREEN |
| OriginTrail | 0.154 | GREEN | 0.154 | GREEN |
| Pendle | 0.697 | stale | 0.706 | stale |
| Plume | 0.0 | GREEN | 0.0 | GREEN |
| Sky | 0.129 | GREEN | 0.190 | GREEN |
| Solana | 0.109 | GREEN | 1.0 | GREEN |
| Uniswap | 0.0795 | GREEN | 1.039 | GREEN |

The reasons behind the AMBER cells are these.

- Aerodrome: both inputs are CONCENTRATED in Q0.
- Aethir: fees_usd is CONCENTRATED.
- Chainlink: both inputs are CONCENTRATED. customer_revenue_usd is also PARTIAL.
- Hyperliquid: holder_value_revenue_usd is CONCENTRATED.
- Maple: fees_usd is CONCENTRATED, so only the gross cell is AMBER.
- Morpho: fees_usd covers 21 of the 30 days in the short window.

The reader's Payout ratio cells copy the net cell's fill. They change on Summary, Comparison and A3 for the projects
with a banded net cell. Aerodrome's reader row is grey because the project is parked, so only its comment changes.

Plume and Morpho declare their holder value absent. Their payout formula reads only the denominator. The cell still
takes the weaker of the two bands, because holder_value_revenue_usd has a Data row, a measured 0, and it is GREEN.

### What else moved

Nothing outside the payout cells and the confidence cells moved. I compared every fill and every comment on every
table tab of the audit file and the reader, before and after. The only fill changes are payout cells. The only comment
changes are payout cells and the Summary confidence cells.

Three side files beside the workbook change for the payout cells alone. `coverage_audit.csv` grades 21 payout cells
VERIFIED where it read "VERIFIED (derived)", because they now carry a green fill. The scoreboard counts move with them.
`wiring.json` names the new builder in the "why" text of the input series. No class changes.

The Leaderboard and Highlights code is untouched. The Leaderboard copies the Summary confidence figure, so it will show
the new figures. Highlights copies a source cell's fill, so a payout card would show the new band.

## 5. Checks

- `python project_freeze.py --compare all`: 0 undeclared moves on all 20 frozen projects.
- `python measuring_guard.py --compare tests/fixtures/guard_baseline.json`: 0 violations.
- `tests/test_r44_aero_float.py` and `tests/test_r44_origintrail_pca.py`: 23 passed.
- No test was added. No pin was repinned, because no pin states the old payout behaviour.
