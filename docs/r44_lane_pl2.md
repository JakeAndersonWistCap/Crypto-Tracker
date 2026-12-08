# R44 lane PL2: Plume's guard headlines, its staking yield on A3, and the dated key quarters (2026-12-08)

This lane carries out Jake's decisions of 2026-12-08 on lane PL (`docs/r44_lane_pl.md`). It is committed on the lane's
branch and not pushed or merged.

## Short answer

- The deletion of Plume's six A1 guard keys stands, as Jake approved.
- Plume's A3 headlines are added to the guard baseline in their place. They come from one `measuring_guard.py --write`
  on this lane's code. The change is add-only: 43 lines added and none removed.
- Plume's A3 "Staking yield (tokens)" reads 4.50% (0.0449692). It is the stored series the old A1 validator yield read.
  The cell says the yield is funded by emissions.
- The staking yield nets against emissions by R22's route for Aethir (`config.STAKER_EMISSION_VALUE`). Plume's holder
  value yield moves from 0 to 0.0167%. Its net holder yield moves from −40.284% to −40.268%.
- The 15 key-quarter cells of Sky, Aave, Pyth, World Mobile and Aethir now read "blocked until <date>". The wording is
  general, so `config.KEY_QUARTER_BLOCKED_DATED` is gone.
- 32 frozen cells move, all declared in `tests/fixtures/frozen_moves_r44_pl2.json`. Plume moves 17 cells and the other
  five projects move exactly the 15 named cells. Nothing else moves.
- `python project_freeze.py --compare all` reads 0 undeclared moves on all 20 frozen projects. The guard reads 0
  violations.

## 1. The guard baseline

The guard's headlines are the bold A1 to A4 and CP cells that hold a number (`build_workbook._HEADLINE_CELLS`). That
is how every earlier round added headlines. The R42e round added Aave, Pyth and World Mobile this way. So this lane ran
`python measuring_guard.py --write` to a scratch file and copied in Plume's entries that the baseline lacked. No value
was typed by hand. No other project's line changed. The record is `GUARD_REBASELINE_RECORD[("Plume", "A3 headlines
added")]` in config.

### Headlines added (4)

| Key | Value |
|---|---|
| A3 \| PROTOCOL STAKING YIELD (tokens) | 0.0449691991871184 |
| A3 \| BUYBACK AS % OF SUPPLY (annualised, implied) | 0.0 |
| CP \| NET HOLDER YIELD | −0.4026778687235563 |
| CP \| BUSINESS 3 — core usage | 73,029,208.11 |

Plume's other CP headlines were already in the baseline and stay there. They are BUSINESS 1, BUSINESS 2, FREE FLOAT,
HOLDER VALUE YIELD, MARKET SHARE, NET FLOAT PRESSURE and SUBSIDY COVER. BUSINESS 1 is now the vault deposits TVL,
$234,456,914 on this build. The guard checks that a headline keeps a value, not the value itself, so their stored values
were left as they were.

### Bases added (13)

The guard also checks each series' measuring point. These are the series behind TVL from vault deposits, the staking
value, and the payout and holder lines. Each was new to the baseline.

| Series | Basis |
|---|---|
| vault_deposits_usd | scrape:api.nest.credit |
| vault_fees_usd | defillama:plume-vaults |
| vault_revenue_usd_defillama | defillama:plume-vaults |
| vault_supply_side_usd | defillama:plume-vaults |
| holder_value_staking_usd | derived:staker_value |
| fees_total_usd | derived:fees_total |
| fees_total_usd_s13d | derived:fees_total |
| revenue_usd_s13d | derived:revenue_from_fees |
| holder_value_revenue_usd_s13d | declared:zero |
| s13c_pl_fees_gas_usd | derived:s13_component |
| s13c_pl_fees_vaults_usd | derived:s13_component |
| s13x_pl_vaults_revenue_defillama_usd | derived:s13_crosscheck |
| s13x_pl_vaults_supply_side_usd | derived:s13_crosscheck |

Five other new Plume series were left out. They are the three price-timestamp series, the on-chain price and the RWA
category total. None of them backs an A3 headline, and the timestamp series carry one basis per reading.

### What the guard cannot hold

A3's emissions, unlocks and total dilution cells are not bold headline cells on any project. Neither are the payout
ratios on CP. So the guard has no key for them, and adding one would need a change to the headline set for every
project. This lane did not make that change. Dilution reaches the guard through NET HOLDER YIELD and NET FLOAT
PRESSURE, and the holder line through HOLDER VALUE YIELD.

## 2. Plume's staking yield on A3

Plume has a stored staking-yield series that the dumps carry: `staking_yield_net_pct`, the staking diamond's reward
rate net of validator commission. It is what the old A1 validator staking yield read (`VALIDATOR_YIELD["Plume"]`).

### The rate

- `build_workbook._token_yield` now reads that series for a project whose staking reward is declared as paid from
  emissions and that has no revenue-funded protocol yield. The test is `config.emissions_funded_staking_rate`. Only
  Plume passes it.
- The audit cell's number carries " · emissions-funded". Its comment opens "STAKING YIELD FUNDED BY EMISSIONS" and
  says the yield is paid from the pre-minted supply, not from revenue. The reader cell carries the same comment.
- A3 "Staking APR as the protocol publishes it" reads the app's own net APY, `staking_apy_published`. That is Jake's
  manual reading of staking.plume.org, 4.5%. It was the A1 validator yield's cross-check. The dump carries it as a
  manual override row.

### The netting

- The route is R22's for Aethir, `config.STAKER_EMISSION_VALUE`. No new formula was written.
- `STAKER_EMISSION_VALUE["Plume"]` names outflow (a), `emissions_claimed_tokens`, the staking rewards claimed.
- Those tokens times that day's price form `holder_value_staking_usd`, the value to stakers. CP's holder value yield
  counts it beside the credited figure.
- The same tokens are already outflow (a) in dilution. So the staking value nets out in net holder yield.
- It is not credited holder value. A3's key, the payout ratios and the S13 holder revenue line still read
  `holder_value_revenue_usd`, a declared 0 for Plume.

### Plume's staking cells after the change

| Cell | Before | After |
|---|---|---|
| A3 Staking yield (tokens) | by design | 0.0449692 |
| A3 Staking APR, as published | by design | 0.045 |
| A3 Staking yield minus T-bill | by design | n/a (no T-bill in the dumps) |
| A3 Staking yield ($) | by design | by design (unchanged) |
| A3 Holder value yield | 0.0 | 0.000166552 |
| Summary and Comparison Holder value yield | 0.0 | 0.000166552 |
| Summary and Comparison Net holder yield | −0.402844421 | −0.402677869 |
| Comparison Staking yield minus T-bill | by design | by design (unchanged) |

"Staking yield ($)" stays "by design". Its definition is holders revenue over the locked value, a revenue share. Plume
pays no revenue share, so the cell does not apply.

## 3. The dated key quarters

- `reader._put_key_quarter` now writes "blocked until <date>" on every project where the date can be computed. Before,
  it did so only for the projects in `config.KEY_QUARTER_BLOCKED_DATED`, which held Plume alone. That list is removed.
- The date and its rule are unchanged from lane PL (`reader._key_quarter_until`). The code is still "blocked", as
  `reader.code_of` and `done_check` read it.
- On the frozen projects it moves exactly the 15 cells lane PL listed, plus Plume's three, which were already declared.

## 4. Every moved cell (32)

Each move is declared through `declare_later_move`, loaded from `tests/fixtures/frozen_moves_r44_pl2.json` by
`config._load_r44_pl2_moves`. Plume's cite "Jake 2026-12-08 R44 PL2-1". The other 15 cite "Jake 2026-12-08 R44 PL2-2".
Where a Plume cell was already declared by lane PL, "Before" is lane PL's declared value. Long keys are cut with "...".

| Project | Cell | Before | After |
|---|---|---|---|
| Sky | reader \| A3 Revenue Buyback \| To holders ÷ new supply, −3 qtrs | blocked | blocked until 2026-10-28 |
| Aave | reader \| A3 Revenue Buyback \| To holders ÷ new supply, −2 qtrs | blocked | blocked until 2027-01-05 |
| Aave | reader \| A3 Revenue Buyback \| To holders ÷ new supply, −3 qtrs | blocked | blocked until 2027-04-05 |
| Pyth | reader \| A3 Revenue Buyback \| To holders ÷ new supply, −1 qtr | blocked | blocked until 2027-05-30 |
| Pyth | reader \| A3 Revenue Buyback \| To holders ÷ new supply, −2 qtrs | blocked | blocked until 2027-08-28 |
| Pyth | reader \| A3 Revenue Buyback \| To holders ÷ new supply, −3 qtrs | blocked | blocked until 2027-11-26 |
| World Mobile | reader \| A3 Revenue Buyback \| To holders ÷ new supply, −1 qtr | blocked | blocked until 2027-03-06 |
| World Mobile | reader \| A3 Revenue Buyback \| To holders ÷ new supply, −2 qtrs | blocked | blocked until 2027-06-04 |
| World Mobile | reader \| A3 Revenue Buyback \| To holders ÷ new supply, −3 qtrs | blocked | blocked until 2027-09-02 |
| Aethir | reader \| A3 Revenue Buyback \| To holders ÷ new supply, −1 qtr | blocked | blocked until 2027-02-08 |
| Aethir | reader \| A3 Revenue Buyback \| To holders ÷ new supply, −2 qtrs | blocked | blocked until 2027-05-09 |
| Aethir | reader \| A3 Revenue Buyback \| To holders ÷ new supply, −3 qtrs | blocked | blocked until 2027-08-07 |
| Aethir | reader \| A4 Permanent Burn \| Burn ÷ issuance (x), −1 qtr | blocked | blocked until 2027-04-04 |
| Aethir | reader \| A4 Permanent Burn \| Burn ÷ issuance (x), −2 qtrs | blocked | blocked until 2027-07-03 |
| Aethir | reader \| A4 Permanent Burn \| Burn ÷ issuance (x), −3 qtrs | blocked | blocked until 2027-10-01 |
| Plume | audit \| A3 Revenue Buyback \| PROTOCOL STAKING YIELD (tokens) — primary: ... | <absent> | 0.0449691992 |
| Plume | audit \| A3 Revenue Buyback \| Spread over the 3-month T-bill: Protocol staking yield (tokens) | <absent> | n/a — tbill_3m_yield (now): no rows stored |
| Plume | audit \| A3 Revenue Buyback \| Staking APR as the protocol publishes it (Pendle lastEpochApr) — cross-check | <absent> | 0.045 |
| Plume | audit \| A3 Revenue Buyback \| Trend — a3_protocol_yield (...) | n/a — no trajectory row | – · NEW since Q-3 · 0/2 improved · QoQ +0.0% |
| Plume | audit \| CP Comparability \| HOLDER VALUE YIELD = ... | 0.0 | 0.000166552189 |
| Plume | audit \| CP Comparability \| NET HOLDER YIELD = ... | −0.402844421 | −0.402677869 |
| Plume | audit \| CP Comparability \| Spread over the 3-month T-bill: Staker yield — protocol, tokens | <absent> | n/a — tbill_3m_yield (now): no rows stored |
| Plume | audit \| CP Comparability \| Staker yield — protocol, tokens (A3) | <absent> | 0.0449691992 |
| Plume | audit \| CP Comparability \| Trend — cp_hvy (...) | – · 4Q n/a · 0/2 improved · QoQ n/a | – · NEW since Q-3 · 1/2 improved · QoQ −42.4% |
| Plume | reader \| A3 Revenue Buyback \| Holder value yield | 0.0 | 0.000166552189 |
| Plume | reader \| A3 Revenue Buyback \| Staking APR, as published | by design | 0.045 |
| Plume | reader \| A3 Revenue Buyback \| Staking yield (tokens) | by design | 0.0449691992 |
| Plume | reader \| A3 Revenue Buyback \| Staking yield minus T-bill | by design | n/a |
| Plume | reader \| Comparison \| Holder value yield | 0.0 | 0.000166552189 |
| Plume | reader \| Comparison \| Net holder yield | −0.402844421 | −0.402677869 |
| Plume | reader \| Summary \| Holder value yield | 0.0 | 0.000166552189 |
| Plume | reader \| Summary \| Net holder yield | −0.402844421 | −0.402677869 |

## 5. Checks

- `python project_freeze.py --compare all`: 0 undeclared moves on all 20 frozen projects. Plume has 375 cells.
- `python measuring_guard.py --compare tests/fixtures/guard_baseline.json`: 0 violations, 0 accepted losses, 0
  declared renames. Sanity's lost-headline check on the same build: 0 hits.
- `python generate_metrics_doc.py --check`: METRICS.md is current.
- Tests, run with `TOKEN_METRICS_MIN_FREE_GB=0.5`, all passed:
  - test_round_p1 and test_highlights: 81 passed.
  - test_round_p2e2 and test_r20_arch: 49 passed. test_round_p2e2 still pins Plume's three dated cells.
  - test_pr1_freeze: 21 passed.
  - test_r22_plume, test_r18_plume and test_r22_aethir: 31 passed.
  - test_reader_look: 13 passed.
- No test pinned any of the 15 cells' old "blocked" value, so none was repinned for them.
- One pin was repinned: `tests/test_r22_aethir.py` asserted that `STAKER_EMISSION_VALUE` held Aethir alone. It now
  holds Aethir and Plume. The old value is kept in a comment.

## 6. Points for Jake

1. The same 4.50% now reads in two CP columns for Plume: "Staker yield — validator (A1)", as before, and "Staker yield
   — protocol, tokens (A3)", which reads the A3 cell. No CP figure adds the two. Whether the A3 column should stay
   blank for an emissions-funded yield is Jake's call.
2. The staking value counted in holder value yield is the rewards claimed in the window, 246,307 PLUME over 90 days.
   That is less than the rate implies on the stake, because rewards accrue before they are claimed. Dilution (a) reads
   the same claims, so the two sides still net exactly.
3. The guard holds no key for A3's emissions, unlocks, total dilution or the payout ratios (section 1). Making them
   headlines would change the headline set for every project.

## 7. Lane PL3: Plume off CP's validator column (Jake 2026-12-08, item 5a)

Jake asked for the 4.50% to read in one CP column only. Plume is off A1, so "Staker yield — validator (A1)" is now blank for it. The 4.50% stays in "Staker yield — protocol, tokens (A3)".

### What changed

- `config.validator_yield_off_cp` names the projects the validator column does not apply to. A project qualifies when it is off archetype 1 and its stored staking rate reads on A3 as an emissions-funded yield. Only Plume qualifies.
- CP's validator column returns an empty cell for such a project. That is the house blank for a column that does not apply, as on every A2, A3 and A4 project without a validator yield. The reader shows an empty cell as "by design".
- The T-bill spread and the whole-token yield on the validator side read the same yield, so they are blank with it.
- Chainlink and Aethir keep the validator column. It is their declared nearest fit since R22, and they are not emissions-funded A3 rates.
- CP's "Staker yield — protocol, tokens (A3)" now carries the A3 cell's " · emissions-funded" mark and its comment. The figure is unchanged at 0.0449692.
- The whole-token yield moves to the protocol side with the 4.50%. It uses the same stake the validator side used. So UNIFORMITY keeps its value, 0.0166. Without this it would have read "nothing is paid to stakers", which is false.
- No reader cell mirrored the validator column for Plume. The reader's T-bill spread already reads the protocol column for a non-A1 project.

### What stays

- `VALIDATOR_YIELD["Plume"]` stays. A3's emissions-funded rate reads its metric.
- CREDIBILITY `a1_validator_yield` keeps the published-APY cross-check on A3's "Staking APR as the protocol publishes it" cell.
- No guard key reads the CP validator column, because it is not a bold headline. No guard key was deleted.
- Jake's items 5b and 5c needed no change. Claimed rewards stay as they are, and there are no new headlines.

### Moved cells (4)

Each is declared through `declare_later_move` from `tests/fixtures/frozen_moves_r44_pl3.json`, loaded by `config._load_r44_pl3_moves`. Each cites "Jake 2026-12-08 R44 PL3".

| Project | Cell | Before | After |
|---|---|---|---|
| Plume | audit \| CP Comparability \| Staker yield — validator (A1) | 0.0449691992 | <absent> |
| Plume | audit \| CP Comparability \| Spread over the 3-month T-bill: Staker yield — validator | n/a — tbill_3m_yield (now): no rows stored | <absent> |
| Plume | audit \| CP Comparability \| Whole-token yield — validator = ... | 0.000745448027 | <absent> |
| Plume | audit \| CP Comparability \| Whole-token yield — protocol = ... | <absent> | 0.000745448027 |

### The CS2 laptop block (Jake 2026-12-08, item 4)

`docs/r44_laptop_block_cs2.md` read "own" from `circulating_supply_onchain`, which the build makes at read time and the store never holds. Under Aerodrome's switched rule both subtract legs are rule-in legs, so own equals `total_supply` on the day. The block now reads `total_supply`. The doc lists the 12-07 figures that follow from Jake's reads and gives own and the lock rate as formulas in `total_supply`.

### PL3 checks

- `python project_freeze.py --compare all` reads 0 undeclared moves on all 20 frozen projects. Plume has 373 cells.
- `python measuring_guard.py --compare tests/fixtures/guard_baseline.json` reads 0 violations, 0 accepted losses and 0 declared renames. Sanity's lost-headline check reads 0 hits.
- test_r22_plume, test_r22_aethir and test_r44_aero_float: 18 passed, run with `TOKEN_METRICS_MIN_FREE_GB=0.5`.
- No test pinned the moved cells, so nothing was repinned. No new tests were added.
