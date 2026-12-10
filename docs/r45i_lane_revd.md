# R45i lane REVD: Chainlink's note, Plume's revenue, Uniswap's holder revenue, Sky's revenue (2026-12-10)

Branch `worktree-agent-a5d9975339f062f73`, from `claude/post-freeze` at 1af4899. Not pushed.

Jake said yes to each item on 2026-12-10 (his sixth message). Each item is its own commit with its own fixture of declared moves. Reasons read "Jake 2026-12-10 R45i <item>".

## What this was measured on

- The build of the committed dumps, as-of 2026-10-13 plus the append fixtures. It is not Jake's live store.
- Each item's moves were found as lane D found them. The dumps were built with all four items. The freeze compare was run with no R45i fixture. Every cell it then rejected is a move. The four items touch different projects, so each rejected cell belongs to one item. No other frozen project moved.
- Public reads made today, keyless, with the User-Agent token-metrics-check/1.0: Block Analitica (robots.txt 404), Plume's vault API `api.nest.credit` (robots.txt 404), Ethereum state through `mainnet.gateway.tenderly.co`, and `eth.blockscout.com` (robots allow `/`). CoinGecko was not called.

## Commits

| Commit | Item | Fixture | Moves |
|---|---|---|---|
| f78bbe0 | Chainlink route note | `frozen_moves_r45i_chainlink.json` (empty) | 0 |
| 8f41a24 | 2. Plume revenue | `frozen_moves_r45i_plume.json` | 17 |
| 8901b93 | 3. Uniswap holder revenue | `frozen_moves_r45i_uniswap.json` | 10 |
| c2c9ad8 | 4. Sky revenue | `frozen_moves_r45i_sky.json` | 5 |

One loader reads the four files: `config._load_r45i_moves(item)`, called where each item's block sits. No cell is moved by two R45i items.

## 1. Sky: November traced first

Read on 2026-12-10, keyless, with the User-Agent token-metrics-check/1.0:

- Block Analitica's P&L items by month and by day (`sky.data.blockanalitica.com/v1/accounting/profit-and-loss/items/history/`). Its robots.txt answers 404.
- Ethereum state through `mainnet.gateway.tenderly.co`, the repo's `config.LOG_RPC`: sUSDS 0xa3931d71… (`ssr()`, `totalAssets()`, its `File(ssr)` events and its `Withdraw` events), stUSDS 0x99cd4ec3… (`totalAssets()`), and the Vat and the Jug for the vault LSEV2-SKY-A, all at the first block of each day named.
- Address names from `eth.blockscout.com/api/v2` (its robots.txt allows `/`).

### Why the SSR item fell from $15.12m to $9.86m

The rate did not change. The deposits fell.

- The savings rate was 3.80% all November. Its last change was on 2026-10-07, from 3.60% to 3.80%. No `File(ssr)` event came after it.
- sUSDS held 4.52bn USDS on 2026-11-06, 3.69bn on 11-19, 1.97bn on 11-21 and 1.86bn on 12-01.
- Block Analitica's daily SSR cost follows the deposits at 3.80% to within a few thousand dollars a day: about $460k on 11-01 to 11-05, about $385k on 11-09 to 11-18, about $200k from 11-20.
- 3.38bn USDS was withdrawn from sUSDS between 11-06 and 11-19, against 0.83bn deposited.
- Three holders took out 2.60bn of it:
  - 0x176f3dab…a132, a plain wallet with no published label: 1.39bn (200m on 11-08, 1.19bn on 11-19).
  - 0xd00e0079…a5fc, a plain wallet with no published label: 676m on 11-06.
  - 0x1601843c…347e, a contract Blockscout names "ALMProxy" (Spark's liquidity layer, one of Sky's Primes): 537m in four withdrawals from 11-06 to 11-16.
- So the fall is real. Fewer USDS earned the savings rate, so Sky paid less. It is not a booking change.

### Is the rise in SKY-backed vault income interest accrued and not yet paid?

Yes, in the way all vault interest is. And it is passed straight on to stUSDS holders.

- The SKY-backed vault is LSEV2-SKY-A. Its income rose from $865k in October to $2.72m in November.
- Its debt was flat at about 161m USDS through 11-21. Its stability fee rose: 5.96% on 10-01, 11.84% on 11-01, 20.09% on 11-19, 34.74% on 11-21, 50.00% on 12-01, then back to 14.23% on 12-10.
- That interest is booked as it accrues. Each `jug.drip` adds it to the vaults' debt and credits Sky's surplus. The borrower pays it in cash only when he repays. At each day's first block the part not yet dripped was under $18k, so the booking is current. But the November interest was added to the borrowers' debt, not paid.
- Some of it was then paid. The vault's debt fell from 161.6m on 11-21 to 89.9m on 12-01. A repayment pays the interest added to that debt.
- stUSDS is the lender to this vault. Its assets were 161.6m on 11-21 against the vault's 161.6m of debt, so it was fully lent out. Block Analitica's daily stUSDS cost ("Staking", STR) equals the vault's daily income almost to the dollar from 10-31 on (for example $176k each day 11-24 to 11-28).
- In November the vault earned $2,723,634 and stUSDS was paid $2,675,096. The difference is $48,538.

So the rise came from a rate spike while stUSDS was fully lent, not from new lending. It is interest added to the borrowers' debt as it accrued, partly repaid by 12-01. Under Jake's new rule the stUSDS rate is deducted, so it nets out of revenue. Net of the stUSDS rate, the vault earned $48.5k in November. Its $1.86m rise in income is matched by a $1.82m rise in the stUSDS rate.

### What else moved in November

- Primes rose: Spark $8.22m to $10.76m, Grove $5.77m to $6.82m. Each is booked once a month, on its settlement day.
- The Lite-PSM rose from $10.73m to $12.31m, booked on 11-11.
- HVB booked $2.20m in October and nothing in November.
- Revenue less Savings less Staking for November: $37.21m income, less $10.05m Savings, less $2.68m Staking = $24.48m. September to November then sum to $57.35m, $230.0m a year, against $247.5m before.

### Sky: the build

- `fetch/sky_accounting.py` now also stores the "Staking" expense items (STR) as `sky_staking_cost_usd_ba`. It stores revenue less Savings less Staking as `sky_revenue_after_savings_staking_usd_ba`. Both come from the answers the run already reads. A month with no Staking row is not written. Block Analitica has an STR row from 2025-10.
- `REVENUE_SPLIT["Sky"]["revenue"]` reads the new series. R6.1's revenue less Savings stays stored beside it.
- The dump holds neither series. `fixtures/r45i_sky_staking.json` appends both for the months inside the dump's own range, 2025-10 to 2026-09. They were read today through `SkyAccounting.run`, with its day set to the dump's as-of. Every month equals the dump's own revenue less Savings, less Staking, to the cent. So Block Analitica has not restated those months.

| Project | Cell | Before | After |
|---|---|---|---|
| Sky | audit CP "REVENUE Q0 ($) — S13 line 2, THE HEADLINE" | 56,698,931.3 | 53,871,559.6 |
| Sky | audit CP "HOLDER SHARE ... (S13)" | 0.153181144 | 0.161220637 |
| Sky | reader Compare "Revenue, 90 days" (baseline key Comparison "Revenue (S13), 90 days") | 56,698,931.3 | 53,871,559.6 |
| Sky | reader Compare "Holder share of revenue" (baseline Comparison "Holder share (S13)") | 0.153181144 | 0.161220637 |
| Sky | reader Business "Holder share of revenue" (baseline "Holder share (S13)") | 0.153181144 | 0.161220637 |

Lane REV estimated 7. The two supplier payout cells do not move. They read Block Analitica's fees and net revenue, not the S13 revenue line.

Not frozen: All projects revenue $224.95m to $213.73m a year. FDV ÷ revenue 7.90x to 8.31x. On Jake's live months, September to November, revenue would read $230.0m a year instead of $247.5m.

## 2. Chainlink

`REVENUE_SPLIT["Chainlink"]["revenue"]["route"]` now says that DefiLlama lists the cross-check under its child "Chainlink Staking", listing 3905. It says that is DefiLlama's name for the listing and not staking yield. Its adapter counts the LINK the Payment Abstraction contract sends to the Reserve, the same transfers our line reads. Staking rewards are paid from released supply and are outflow (a).

No series changes. Holder revenue stays decision 4 (a). No frozen cell moves. The fixture is empty.

## 3. Plume: revenue is gas plus the traced vault fees

### What changed

- `REVENUE_TOTAL["Plume"] = ("fees_usd", "vault_charged_fees_traced_usd")`. The S13 revenue line reads `revenue_total_usd`, so it no longer waits on data.
- The gas leg is `fees_usd`. Plume's `revenue_usd` equals it (REVENUE_FROM_FEES), but the build forms `revenue_usd` after it sums the totals. The first build read "no rows stored for revenue_usd", so the leg names the gas series directly.
- `vault_charged_fees_traced_usd` is a new series. `fetch/nest_history.vault_fee_rows` sums the same API answer over the vaults whose payout wallet `config.PLUME_PAYOUT_TRACE` classes "plume". The daily tier and the backfill pass store it beside the total.
- Left out: nBASIS, nCREDIT, nONRE, nREAH1, and nUSDGO+, whose payout is not found. Any vault the trace does not list is left out too. In the 90 days to 2026-12-09 they charged $235.29 of $277,448.82. The traced vaults charged $277,213.53. On the dumps' window the left-out vaults charged $433.58 of $179,711.91.
- The reason is on the cell. The revenue route note says it. The cell's confidence note says it, word for word.
- The re-check is automatic. `fetch/nest_history.payout_flags` reads each vault's `feesClaimed` rows on every daily read. A left-out vault's first fee claim goes to the Review Queue with reason `plume_payout_untraced_claim`. So does any vault the trace does not list. The note asks for the claim to be traced and the trace updated. Until then its fees stay out. Tried on today's answer: no flag. Tried with a claim added to nBASIS and an unknown vault added: both flagged.
- Holder revenue stays a measured 0. The holder share reads 0 again.
- `S13_SAME_DAYS["Plume"]` is back to fees, revenue and holder revenue.
- `fixtures/r45i_plume_traced_fees.json` appends the traced series to the frozen dump, 2026-06-03 to 2026-12-06, the same days as R45f's append. It was read today by the same code. The total it reads equals R45f's appended total on all 186 days. 2026-06-12 is not a stored day, as before.

### Confidence

The revenue cell is AMBER, not GREEN. I added a plain reason through `config.CELL_QUALIFIERS`, the R41 mechanism for a declared qualifier said on the figure. The reason reads "RESTS ON AN ON-CHAIN WALLET TRACE, NO PUBLISHED LABEL". It says most of the revenue is vault fees paid to wallets traced on chain to Plume or Nest, and that six are plain wallets no published label names. It then names the left-out vaults. It sits on `revenue_total_usd`, its same-days view and `vault_charged_fees_traced_usd`.

The repo's other amber reasons did not fit. "Read from address(es) never verified against protocol docs" is about the addresses a series is read from, not where the money goes. "PARTIAL" would say the figure understates, and the left-out $235 is a choice with a reason, not a missing part.

Plume's confidence share falls from 8 of 13 to 7 of 13. The revenue cells were green on gas alone.

### FDV ÷ revenue, Plume

| | Revenue a year | FDV ÷ revenue |
|---|---|---|
| Before R45f (gas only) | $25,545 | 3,557.6x |
| Before this lane (R45f) | waiting on data | waiting on data |
| After, on the dumps | $752,618 (185,577.12 × 365 ÷ 90) | 120.75x |

FDV is unchanged at $90,879,899.82. On Jake's store, once the traced series is stored, his 90 days to 2026-12-09 hold about $277.2k of traced vault fees plus gas.

### The 17 moves

| Cell | Before | After |
|---|---|---|
| audit CP "REVENUE Q0 ($) — S13 line 2, THE HEADLINE" | BLOCKED — waiting on data (R45f) | 185,577.118 |
| audit CP "HOLDER SHARE ... (S13)" | BLOCKED — waiting on data (R45f) | 0 |
| audit Master "Revenue Q0 ($)" | 6,298.78 | 185,577.118 |
| audit Master "Trend — master_revenue_q0" | – · NEW since Q-3 · 0/2 improved · QoQ -2.0% | – · NEW since Q0 · QoQ n/a — NEW since Q0 |
| reader Compare "Revenue, 90 days" (baseline Comparison "Revenue (S13), 90 days") | waiting on data (R45f) | 185,577.118 |
| reader Compare "Holder share of revenue" (baseline Comparison "Holder share (S13)") | waiting on data (R45f) | 0 |
| reader Business "Holder share of revenue" (baseline "Holder share (S13)") | waiting on data (R45f) | 0 |
| reader Compare "Revenue ÷ market cap, a year" | 0.000399816 | 0.0117795443 |
| reader Compare "Protocol revenue, annualised" (baseline Summary) | 25,545.05 | 752,618.31 |
| reader Compare "Revenue growth, selected period" (baseline Summary) | -2.76% | n/a |
| reader Compare "Confidence (share green)" (baseline Summary) | 0.615384615 (R45f) | 0.538461538 |
| reader Business "Protocol revenue, annualised" | 25,545.05 | 752,618.31 |
| reader Business "Protocol revenue, last 90 days" | 6,298.78 | 185,577.118 |
| reader Business "Revenue change, 30d vs prior 30d" | 29.8% | 83.1% |
| reader Business "Revenue growth, selected period" | -2.76% | n/a |
| reader Business "Revenue per unit of demand" | 0.000108954 | 0.00321005 |
| reader Pays holders (A3) "Revenue growth" (baseline A3 "Revenue growth, selected period") | absent | n/a |

The three holder share cells read their baseline 0 again, so the compare would pass them anyway. They are declared so the record shows the step from R45f's "waiting on data".

Master and the reader's "Protocol revenue" read the headline revenue series. With REVENUE_TOTAL that is gas plus the traced vault fees, so they move with the S13 line. The growth cells read n/a because the vault fee series starts 2026-06-03, so the earlier quarters do not hold it.

## 4. Uniswap: holder revenue is the revenue series

### What changed

- `REVENUE_SPLIT["Uniswap"]["holder_revenue"]` reads `revenue_usd`, through its same-days view `revenue_usd_s13d`. R13's line is kept under "was".
- The burn as it lands is a new entry, `holder_revenue_crosscheck`. `S13_SAME_DAYS["Uniswap"]` pairs revenue with it. So `holder_value_revenue_usd_s13d` is still built and stays on the Data tab where it was, labelled the cross-check in the route note. Revenue keeps its days.
- R13's one-basis share, `S13_SHARE_BASIS["Uniswap"]`, is retired. It is kept as `R45I_UNI_SHARE_BASIS_WAS`. The two lines are one series, so there is no price point to undo. Its two token views now read "no rows stored" on the Data tab.
- The net payout ratio is the holder share (PR1.U7). `build_workbook.payout_inputs` reads the two S13 lines where `config.PAYOUT_READS_S13_HOLDER` names the project. It reads 1.0.
- `build_workbook._payout_live` prints the burn against revenue by month where a cross-check is declared. The payout and share notes now say 1.0 by construction, and print the burn's monthly ratio as the cross-check: 0.85 to 1.19 by month, 1.010 over Jan to Sep 2026 on the dumps.
- The gross payout ratio and holder value yield still read the burn through HOLDER_VALUE. They do not move.

### The 10 moves

| Cell | Before | After |
|---|---|---|
| audit CP "HOLDER REVENUE Q0 ($) — S13 line 3" | 31,925,180.4 | 29,795,323.0 |
| audit CP "HOLDER SHARE ... (S13)" | 1.03941117 | 1.0 |
| audit CP "Payout ratio — the project's own net basis" | 1.03941117 | 1.0 |
| reader Pays holders (A3) "Payout ratio" | 1.03941117 | 1.0 |
| reader Business "Holder revenue, 90 days" | 31,925,180.4 | 29,795,323.0 |
| reader Business "Holder share of revenue" | 1.03941117 | 1.0 |
| reader Compare "Holder revenue, 90 days" | 31,925,180.4 | 29,795,323.0 |
| reader Compare "Holder share of revenue" | 1.03941117 | 1.0 |
| reader Compare "Payout ratio" | 1.03941117 | 1.0 |
| reader Compare "Payout ratio (moved)" (baseline Summary "Payout ratio") | 1.03941117 | 1.0 |

Lane REV estimated 6 plus the payout cells. The payout ratio is on four cells.

Not frozen: All projects holder revenue $130.93m to $122.19m a year. Free-float cap ÷ holder revenue 35.5x to 38.0x.

## 5. Checks

Run once at the end, on the final code (c2c9ad8).

| Check | Result |
|---|---|
| `python project_freeze.py --compare all` | 20 projects, 0 undeclared |
| `python measuring_guard.py --compare tests/fixtures/guard_baseline.json` | 0 violations, 0 accepted losses, 0 lost headlines |
| `python -m pytest -q tests/test_r44_aero_float.py tests/test_r44_origintrail_pca.py tests/test_r42_origintrail_stake.py` | 31 passed |
| `python recalc_check.py` on the reader of the final build | 5,847 formulas, 0 mismatches, 0 errors. Plain, with no file, it prints its usage. |

No new tests. No pin was repinned. No bound, tolerance or rule was loosened. No allowlist entry was added.

## 6. Not done, or done differently

- Plume's left-out amount on the cell is the figure read today ($235.29). It is words, not a series. The Review Queue flag is what catches a change.
- Sky's new series is not written for months before Block Analitica's first STR row (2025-10). Those months are not counted as 0.
- Uniswap's two R13 token views stay declared in METRICS and read "no rows stored". They are no longer used.
- Plume's revenue cells read the S13 line's band. The Summary confidence share counts them as amber.
