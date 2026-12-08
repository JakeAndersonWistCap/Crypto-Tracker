# R44 lane CS2: the industry circulating rule, approved and declared (Jake 2026-12-08)

The R43 lane CS prototype (commit 92cc96a, `docs/r43_lane_cs.md`) is merged and finished here.
Jake's answers of 2026-12-08 are implemented item by item below.
The frozen moves are declared in config, so `python project_freeze.py --compare all` reads 0 undeclared on all 20.

## What changed, item by item

1. **A1, the rule.** The rule as built is approved. `config.INDUSTRY_CIRCULATING["decided"]` cites R44 A1. The `series_handover` declarations on `circulating_supply_used` and `market_cap_usd` now cite "approved Jake 2026-12-08 R44 A1" and are dated 2026-12-08. The frozen moves are declared with `declare_later_move` in the R44 CS2 block at the end of `config.py`, each with a why that starts "R44 lane CS2" and cites the item.
2. **A2, GEODNET.** The split stands: our own view to 2026-10-29, CoinGecko from 2026-10-30. No GEODNET frozen cell moves, because its dump stops on 2026-10-13.
3. **A3, Aerodrome's float.** Checked against the reads we hold. The sums are in their own section below. The float on the new token was 37.81M too high. It is fixed under "A2-float" below (Jake 2026-12-08 R44 A2-float).
4. **A4, Aerodrome dilution.** The issuer wallets' spending is now outflow (d), `issuer_spend_release_tokens`. It mirrors Uniswap's growth budget. Details below.
5. **A5, our own view where it stays.** Confirmed in the code. The net supply change (`_circulating_change_views`) and the token-flow statement (`flow_statements`) read `circulating_supply_own_view` through `_supply_accounting_circ`. The lock rate and the whole-token yields divide by our own view through `_circ_own_view`. None of these cells moved on the 20 frozen projects.
6. **A6, Aave.** Aave is in `config.INDUSTRY_CIRCULATING["switched"]` with the same handover declaration. Its market cap reads $1,487,732,080 at the dump's as-of (2026-12-02), down from $1,541,181,270. FDV stays $1,541,181,270. So market cap no longer equals FDV.
7. **A7, the hardening list.** No hardening list existed in the repo: "hardening" matched nothing in config.py, docs or any other file. I started one as `config.HARDENING_LIST`, with one item: "CoinMarketCap circulating reader so CMC can be the second check". No reader was written.
8. **A8, discretionary supply ÷ circulating.** The prototype had moved it to CoinGecko's figure. It now divides by our own view where circulating is the industry figure (`build_workbook._cp_cols`, `disc_pct`, through `_circ_own_view`). Its six cells no longer move.
9. **A9, free-float market cap on Master and Summary.** Nothing done, as asked.

## A4: how Aerodrome's issuer spending is counted

Uniswap's growth budget is wired like this. `config.UNLOCK_RELEASE_SUBSETS["Uniswap"]["growth_budget_release_tokens"]` names the Timelock's stock. `build_workbook._unlock_release_view` turns the falls of that stock into a daily release series. `config.OUTFLOW_CATEGORIES["Uniswap"]["d"]` puts that series in outflow (d).

Aerodrome now has the same three pieces.

- `UNLOCK_RELEASE_SUBSETS["Aerodrome"]["issuer_spend_release_tokens"]` = `noncirculating_holding_tokens` − `aero_velo_reserve_tokens` + `filing_managed_lock_tokens`. That is the issuer wallets' liquid AERO, less the unclaimed Velodrome allocation, plus their stakes. These are the reads the unlock leg used before R9.3. No new reader.
- `METRICS["issuer_spend_release_tokens"]`, view only, Aerodrome only.
- `OUTFLOW_CATEGORIES["Aerodrome"]["d"]` = that series. The basis text says so.

Why it is counted once.

- A move between the liquid AERO and the stakes nets to zero, because both legs are in the stock.
- A rise releases nothing: a purchase into the Fund or a rebase into the stakes.
- The migration's legacy falls are cut, as before (`UNLOCK_LEGACY_CUT`).
- The Velodrome allocation did not exist before the 2026-10-22 cutover. `_unlock_release_view` now reads a leg declared in `DIFFERENCE_ZERO_BEFORE` as a measured 0 before that day, under its own source. So the first real row is a seam, never a release. Without this the leg would be missing on every day before the cutover and the whole series would be blank.
- (b) is the Minter's emissions and (c) is the veAERO rebase. Neither is paid from these wallets.
- (e) stays the declared zero of R9.3, because there is still no vesting schedule.
- The token-flow statement keeps the rule's legs. Our own view counts these wallets in, so their spending does not move it.

The override is recorded as `config.DILUTION_OVERRIDES[("Aerodrome", "R9.3")]` with the why "Jake 2026-12-08 R44 A4". `UNLOCK_DECLARED_ZERO["Aerodrome"]["overridden_for_spending"]` points to it.

On the fixture the (d) line is small. It reads 0.054% of circulating a year, $329,264 a year. The stock fell by 41.1M over 2025-07..2026-10, mostly liquid AERO. The A3 key (revenue to holders ÷ new supply) moves from 0.8508 to 0.8487. Its earlier quarters move more, for example −3 qtrs from 0.758 to 0.574. Aerodrome's rank does not move.

## A3: Aerodrome, what CoinGecko leaves out

I used two dates. On each one we hold every lock and wallet read and CoinGecko's figure for the same day.

- 2026-10-13: the fixture dump, the old token, before the merger.
- 2026-11-17: `config.AERO_RULE_READ`, the R8.1 reconciliation read on the new token.

No later date holds the lock and wallet reads. Jake's 2026-12-07 figures (ours about 2,164M, CoinGecko about 793M, a gap of about 1,371M) cannot be split by component from the reads we hold.

### 2026-10-13 (old token, the fixture dump)

Our own view is 1,997,645,621.87 (the whole supply). CoinGecko is 1,000,197,079.07. The gap is 997,448,542.80.

| Component | Tokens | Inside or outside CoinGecko's figure |
|---|---|---|
| All veAERO locks, `locked_tokens` | 997,448,544.45 | Outside. It equals the gap to 1.65 tokens. So CoinGecko = total − every veAERO lock. |
| of which: the filing wallets' managed locks, `filing_managed_lock_tokens` (read 2026-10-11) | 444,276,994.97 | Outside (part of the locks) |
| of which: every other lock | 553,171,549.48 | Outside (part of the locks) |
| The issuer wallets' liquid AERO, `noncirculating_holding_tokens` | 36,559,855.13 | Inside |
| What our lock component reads above `locked_tokens` (`ve_locked_supply_tokens` 1,058,042,675.72 − 997,448,544.45) | 60,594,131.27 | Inside. CoinGecko does not leave it out. |

Our off-float stock on our own view is 1,094,602,531 (the lock component 613,765,681 plus the issuer component 480,836,850).
The gap takes 997,448,543 of it off first. The rest, 97,153,988, sits inside CoinGecko's figure and comes off the float.
That rest is the issuer liquid 36,559,855 plus the 60,594,131 above.
The float is 903,043,091 before and after. Nothing is taken off twice.
The build files the 97.15M under "issuer" because the order is lock, then issuer. Its true make-up is the issuer liquid plus the lock difference.

### 2026-11-17 (new token, `config.AERO_RULE_READ`)

Our own view is 2,141,501,028.60. CoinGecko (`aero`) is 724,166,549.93. The gap is 1,417,334,478.67.

| Component | Tokens | Inside or outside CoinGecko's figure |
|---|---|---|
| sAERO, every stake (the issuer wallets' 503,094,190.55 among them) | 1,078,003,471.89 | Outside |
| The migration's AERO reserve, new AERO held for unswapped legacy AERO | 312,940,289.06 | Outside. It stands for the legacy veAERO locks, 38,501,469.56, which are off our float, and for 274.4M of other unswapped AERO, which is not. |
| The migration's VELO reserve | 20,467,891.56 | Outside. It stands for the legacy veVELO locks × 0.044, 3,779,663.65, which are off our float, and for 16.7M that is not. |
| Ours above CoinGecko's total (CoinGecko's total 2,135,578,125 is stale) | 5,922,903.60 | Outside |
| Sum outside | 1,417,334,556.11 | Against the gap 1,417,334,478.67: 77 tokens apart, CoinGecko's own rounding. |
| The issuer wallets' liquid AERO | 37,810,154.01 | **Inside** |
| The buyer Safe's liquid AERO | 0 (dust) | Inside |

So the answer to Jake's question is this.
CoinGecko leaves out all the vote-locked stock: every sAERO and, through the reserves, the legacy locks.
It does not leave out the protocol's liquid AERO, 37.81M on 2026-11-17. That stock is inside its figure.

Nothing is taken off the float twice. The offset logic takes the gap off our components first, so the 1,120.28M of locks outside CoinGecko's figure is not subtracted again.

**But the float misses the protocol's liquid AERO on the new token.** The gap, 1,417.33M, is larger than all our off-float components together, 1,158.09M. That is because the gap also holds 297.05M that is not a float component at all: the reserves' share for unswapped tokens other than the legacy locks, and our figure above CoinGecko's stale total. The offset logic cannot tell that part apart, so it uses the excess to zero the issuer component too.
The float then reads CoinGecko's whole 724.17M. On the rule it should be 724.17M − 37.81M = 686.36M.
The float is 37.81M too high, 5.5%, on Jake's store from the merger on.
The fixture dumps stop before the merger, so no frozen cell shows it.

A fix needed a decision. Jake approved one on 2026-12-08; see the next section. One way is to name the reserves as a part of the gap that is not a float component, so only the rest of the gap comes off the components. That reads the reserve and legacy-lock series we already store. An alternative is to put Aerodrome's issuer component last and never take the gap off it on the new token, because CoinGecko's formula leaves no issuer stock out.

## A2-float: the fix (Jake 2026-12-08 R44 A2-float)

**Option taken: option 1**, which names the part of the gap that is not a float component. It is built from the component side. The part of the gap taken off our components is capped at the components CoinGecko provably leaves out. For Aerodrome that is every veAERO / sAERO lock, read as `ve_locked_supply_tokens`. Our lock component is `ve_locked_supply_tokens` less the issuer stakes. Our issuer component holds the issuer stakes, `filing_managed_lock_tokens`. So the cap is the vote-locked part of both components.

The rest of the gap is not a float component and comes off nothing. On 2026-11-17 that rest is 297.05M: the reserves' unswapped tokens and CoinGecko's stale total.

The cap does not name the reserves. Naming them would need the legacy-lock split and CoinGecko's own total, and CoinGecko's total is not a lock or wallet sum. The cap reaches the same float from one stored lock read.

The code:

- `config.INDUSTRY_CIRCULATING["switched"]["Aerodrome"]["outside_cap"] = ("ve_locked_supply_tokens",)`, read through `config.float_outside_cap`.
- In `free_float.views`: the part taken off is min(our own view − CoinGecko, the cap), lock first, then issuer.
- A day without the lock read holds no float (unknown, never 0).
- No other project declares a cap, so every other float is unchanged.
- The tests are in `tests/test_r44_aero_float.py`.

**Option 2 fails test (b).** Option 2 never took the gap off the issuer component on the new token. But that component holds the issuer's 503,094,190.55 sAERO, and CoinGecko already leaves that stake out. Option 2 would have taken it off a second time: the float would read about 183M.

How option 1 passes Jake's three tests:

- **(a) The float is never above CoinGecko's circulating.** The float is CoinGecko's figure less components that never go below 0.
- **(b) Nothing CoinGecko already leaves out is subtracted a second time.** The cap is taken off first, and in full where the gap allows. So every lock in our components is offset. On 2026-11-17 all 1,078,003,471.89 of sAERO is offset, the issuer's stakes among it. What still comes off is the issuer's liquid AERO, 37,810,154.01, plus the buyer Safe's liquid AERO. Both are inside CoinGecko's figure. The issuer component holds no reserve: `aero_issuer_held_tokens` is `noncirculating_holding_tokens` less `aero_velo_reserve_tokens`.
- **(c) Only lock and wallet sums already measured.** The only new input is `ve_locked_supply_tokens`. It is already stored, and the lock component already reads it. There is no CoinGecko total and no reserve split.

The float is now 686,356,395.92 on 2026-11-17, from `config.AERO_RULE_READ`. It was 724,166,549.93: 37.81M lower, as A3 found.

### Aerodrome at its dump date, 2026-10-13 (fixture dump)

The gap, 997,448,542.80, is under the cap, `ve_locked_supply_tokens` 1,058,042,675.72. So nothing changes on the dump.

| Figure | Value | Moved? |
|---|---|---|
| Free float | 903,043,091 | No |
| Free-float market cap | $813,313,211 (the float × the spot price, market cap $900,813,601 ÷ circulating 1,000,197,080 = $0.90064) | No |
| Lock rate | 0.307244525 ((1,058,042,675.72 − 444,276,994.97) ÷ our own view 1,997,645,621.87) | No; the lock rate reads our own view (A5) |

`python project_freeze.py --compare all` reads 0 undeclared on all 20 frozen projects, so the fix moves no frozen cell. No move needed declaring: the fixture dumps stop before the merger, and on every dump day the gap is under the cap.

### 2026-12-07 on Jake's store

The store here holds no lock or wallet read after 2026-11-17, so the 12-07 figures are not worked out here. The read-only block in `docs/r44_laptop_block_cs2.md` prints the free float, its market cap and the lock rate on Jake's store for 2026-12-07. It prints both the old (R43) and the new (R44) float.


## Frozen cells that move, per project

| Project | Approved R43 cells (A1) | A8 put back | A1 cells A4 moves again | Cells only A4 moves | A6 | Total declared |
|---|---|---|---|---|---|---|
| Aave | 0 | 0 | 0 | 0 | 57 | 57 |
| Aerodrome | 50 | −1 | 7 (inside the 49) | 15 | 0 | 64 |
| Fluid | 19 | −1 | 0 | 0 | 0 | 18 |
| Maple | 36 | −1 | 0 | 0 | 0 | 35 |
| Morpho | 24 | −1 | 0 | 0 | 0 | 23 |
| Pendle | 39 | −1 | 0 | 0 | 0 | 38 |
| Uniswap | 57 | −1 | 0 | 0 | 0 | 56 |
| The other 13 | 0 | 0 | 0 | 0 | 0 | 0 |
| **All 20** | **225** | **−6** | **7** | **15** | **57** | **291** |

219 of the approved 225 move as the prototype listed. 212 of them move to the prototype's value. The 7 Aerodrome cells that A4 moves again are declared at their new value.
The cells beyond the approved 225 are the 15 Aerodrome A4 cells, the 7 Aerodrome cells whose value A4 changes again, and Aave's 57.

## Every move beyond the approved 225, cell by cell

### Item 8: the six cells put back (they no longer move)

| Cell | Prototype from | Prototype to (now not moving) |
|---|---|---|
| Aerodrome › audit/CP Comparability/Discretionary supply ÷ circulating | 0.0183014719 | 0.0365526514 |
| Fluid › audit/CP Comparability/Discretionary supply ÷ circulating | 0.163030032 | 0.194785999 |
| Maple › audit/CP Comparability/Discretionary supply ÷ circulating | 0.0718380829 | 0.0780295531 |
| Morpho › audit/CP Comparability/Discretionary supply ÷ circulating | 0.470181703 | 0.646293724 |
| Pendle › audit/CP Comparability/Discretionary supply ÷ circulating | 1.15997099e-06 | 1.87859983e-06 |
| Uniswap › audit/CP Comparability/Discretionary supply ÷ circulating | 0.295609804 | 0.419665 |

### Aerodrome: A4 moves a cell the approved list also moves (7 cells; the declared value is the A1 + A4 one)

| Cell | From | To |
|---|---|---|
| audit/CP Comparability/DILUTION, % OF MARKET CAP = outflows a+b+c+d+e+f at each day's price (annualised) ÷ average market cap over the window — what net hold… | 0.118332287 (A1 alone: 0.244942705) | 0.245558626 |
| audit/CP Comparability/NET HOLDER YIELD = holder value yield − dilution (outflows a+b+c+d+e+f at each day's price, annualised) ÷ average market cap over the … | -0.0176533027 (A1 alone: -0.0365415714) | -0.0371574924 |
| audit/CP Comparability/TOTAL DILUTION = outflows a+b+c+d+e+f (annualised) ÷ circulating | 0.121626901 (A1 alone: 0.242919572) | 0.243459624 |
| reader/Comparison/Dilution, % of market cap | 0.118332287 (A1 alone: 0.244942705) | 0.245558626 |
| reader/Comparison/Net holder yield | -0.0176533027 (A1 alone: -0.0365415714) | -0.0371574924 |
| reader/Summary/Dilution, % of market cap | 0.118332287 (A1 alone: 0.244942705) | 0.245558626 |
| reader/Summary/Net holder yield | -0.0176533027 (A1 alone: -0.0365415714) | -0.0371574924 |

### Aerodrome: cells only A4 moves (15 cells)

| Cell | From | To |
|---|---|---|
| audit/A3 Revenue Buyback/REVENUE TO HOLDERS ÷ NEW SUPPLY (x) = revenue sent to holders ($) ÷ value of new supply ($), same window, per covered day — A3's ran… | 0.850815841 | 0.848681787 |
| audit/CP Comparability/Dilution (d) ecosystem / grant spend (annualised) ÷ circulating | <absent> | 0.000540051842 |
| audit/CP Comparability/Dilution (d) ecosystem / grant spend (annualised) ÷ free float | <absent> | 0.000598153377 |
| audit/CP Comparability/Outflow (d) ecosystem / grant spend — $ a year (each day's tokens x that day's price, annualised) | <absent> | 329264.302 |
| audit/CP Comparability/Outflow categories — basis and what has no series yet (config OUTFLOW_CATEGORIES) | (b) gross_issuance_accrued_tokens, (c) emissions_tokens, (e) unlock_release_tokens; the Minter's gauge emissions pay LPs (supply side, b); the veAERO anti-di… | (b) gross_issuance_accrued_tokens, (c) emissions_tokens, (d) issuer_spend_release_tokens, (e) unlock_release_tokens; the Minter's gauge emissions pay LPs (su… |
| audit/CP Comparability/TOTAL DILUTION = outflows a+b+c+d+e+f (annualised) ÷ free float | 0.269054101 | 0.269652254 |
| reader/A3 Revenue Buyback/Revenue to holders ÷ new supply (x) | 0.850815841 | 0.848681787 |
| reader/A3 Revenue Buyback/To holders ÷ new supply, latest | 0.850815841 | 0.848681787 |
| reader/A3 Revenue Buyback/To holders ÷ new supply, −1 qtr | 0.69344916 | 0.624924316 |
| reader/A3 Revenue Buyback/To holders ÷ new supply, −2 qtrs | 0.73777963 | 0.593331632 |
| reader/A3 Revenue Buyback/To holders ÷ new supply, −3 qtrs | 0.758441324 | 0.573821155 |
| reader/Comparison/Total dilution, % of float | 0.269054101 | 0.269652254 |
| reader/Summary/Archetype key | 0.850815841 | 0.848681787 |
| reader/Summary/Total dilution, % of float | 0.269054101 | 0.269652254 |
| reader/Summary/Total dilution, tokens a year | 242967447.0 | 243507605.0 |

### Aave: A6 (57 cells)

| Cell | From | To |
|---|---|---|
| audit/A3 Revenue Buyback/BUYBACK AS % OF SUPPLY (annualised, implied) | 0.03032522 | 0.0314147027 |
| audit/A3 Revenue Buyback/BUYING PRESSURE ON FLOAT, % a year = revenue-funded buying, held or paid out (tokens, annualised) ÷ free float — the demand side of … | n/a — free float: circulating_supply_used holds no row | n/a — free float: a component is not read — circulating_supply_used (circulating): last read 2026-12-02, not within its limit on 2026-10-13; locked_tokens (s… |
| audit/A3 Revenue Buyback/Buyback % supply at Q1 (−3m window, split as at Q1) | 0.0598520728 | 0.0620023556 |
| audit/A3 Revenue Buyback/Buyback % supply at Q2 (−6m, split as at Q2) | 0.0591541945 | 0.061279405 |
| audit/A3 Revenue Buyback/Buyback % supply at Q3 (−9m, split as at Q3) | 0.0380605145 | 0.0394279003 |
| audit/A3 Revenue Buyback/Circulating supply | 15999999.7 | 15445109.1 |
| audit/A3 Revenue Buyback/FREE FLOAT (tokens) = circulating − staked/locked/earning − issuer/foundation/treasury holdings − held buybacks — the one series eve… | n/a — free float: circulating_supply_used holds no row | n/a — free float: a component is not read — circulating_supply_used (circulating): last read 2026-12-02, not within its limit on 2026-10-13; locked_tokens (s… |
| audit/A3 Revenue Buyback/Market cap ($) | 1541181270.0 | 1487732080.0 |
| audit/A3 Revenue Buyback/TOTAL DILUTION = emissions + unlocks, annualised % of free float | n/a — free float: circulating_supply_used holds no row | n/a — free float: a component is not read — circulating_supply_used (circulating): last read 2026-12-02, not within its limit on 2026-10-13; locked_tokens (s… |
| audit/A3 Revenue Buyback/Trend — a3_implied_buyback_pct (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▼ · -38%/yr (4Q) · 1/3 improved · QoQ -49.3% | – · NEW since Q-3 · 0/2 improved · QoQ -47.5% |
| audit/A3 Revenue Buyback/Unlock dilution, annualised % of free float | n/a — free float: circulating_supply_used holds no row | n/a — free float: a component is not read — circulating_supply_used (circulating): last read 2026-12-02, not within its limit on 2026-10-13; locked_tokens (s… |
| audit/CP Comparability/BUYING PRESSURE ON FLOAT, % a year = revenue-funded buying, held or paid out (tokens, annualised) ÷ free float — the demand side of ne… | n/a — free float: circulating_supply_used holds no row | n/a — free float: a component is not read — circulating_supply_used (circulating): last read 2026-12-02, not within its limit on 2026-10-13; locked_tokens (s… |
| audit/CP Comparability/Circulating supply (tokens) — our convention, the figure in use | 15999999.7 | 15445109.1 |
| audit/CP Comparability/DILUTION, % OF MARKET CAP = outflows a+b+c+d+e+f at each day's price (annualised) ÷ average market cap over the window — what net hold… | n/a — NEEDS HISTORY: market_cap_usd is held from 2026-12-01, after the Q0 window opens (2026-07-15) — valid from 2027-03-01 | 0.0040239472 |
| audit/CP Comparability/Dilution (a) security emissions (annualised) ÷ circulating | 0.00342187507 | 0.00354481148 |
| audit/CP Comparability/Dilution (a) security emissions (annualised) ÷ free float | n/a — free float: circulating_supply_used holds no row | n/a — free float: a component is not read — circulating_supply_used (circulating): last read 2026-12-02, not within its limit on 2026-10-13; locked_tokens (s… |
| audit/CP Comparability/Dilution (e) unlocks (annualised) ÷ free float | n/a — free float: circulating_supply_used holds no row | n/a — free float: a component is not read — circulating_supply_used (circulating): last read 2026-12-02, not within its limit on 2026-10-13; locked_tokens (s… |
| audit/CP Comparability/FREE FLOAT (tokens) = circulating − staked/locked/earning − issuer/foundation/treasury holdings − held buybacks — the one series every… | n/a — free float: circulating_supply_used holds no row | n/a — free float: a component is not read — circulating_supply_used (circulating): last read 2026-12-02, not within its limit on 2026-10-13; locked_tokens (s… |
| audit/CP Comparability/Free float ÷ circulating | n/a — free float: circulating_supply_used holds no row | n/a — free float: a component is not read — circulating_supply_used (circulating): last read 2026-12-02, not within its limit on 2026-10-13; locked_tokens (s… |
| audit/CP Comparability/HOLDER VALUE YIELD = revenue-funded $ retired + $ distributed + liquid bribes to voters (annualised) ÷ average market cap over the win… | n/a — NEEDS HISTORY: market_cap_usd is held from 2026-12-01, after the Q0 window opens (2026-07-15) — valid from 2027-03-01 | 0.0 |
| audit/CP Comparability/Insider share of circulating = insider-held tokens counted inside circulating ÷ circulating | 0.0350972866 | n/a — free_float_issuer_treasury_tokens (now): no rows stored |
| audit/CP Comparability/Market cap ($) | 1541181270.0 | 1487732080.0 |
| audit/CP Comparability/NET FLOAT PRESSURE, % a year = buying pressure on float + burns on float − total dilution ÷ free float − bought tokens returned to the… | n/a — free float: circulating_supply_used holds no row | n/a — free float: a component is not read — circulating_supply_used (circulating): last read 2026-12-02, not within its limit on 2026-10-13; locked_tokens (s… |
| audit/CP Comparability/NET HOLDER YIELD = holder value yield − dilution (outflows a+b+c+d+e+f at each day's price, annualised) ÷ average market cap over the … | n/a — NEEDS HISTORY: market_cap_usd is held from 2026-12-01, after the Q0 window opens (2026-07-15) — valid from 2027-03-01 | -0.0040239472 |
| audit/CP Comparability/Retirement rate (RETIRED buyback tokens, burned + held, annualised) ÷ free float | n/a — free float: circulating_supply_used holds no row | n/a — free float: a component is not read — circulating_supply_used (circulating): last read 2026-12-02, not within its limit on 2026-10-13; locked_tokens (s… |
| audit/CP Comparability/Spread over the 3-month T-bill: Holder value yield | n/a — NEEDS HISTORY: market_cap_usd is held from 2026-12-01, after the Q0 window opens (2026-07-15) — valid from 2027-03-01 | n/a — tbill_3m_yield (now): no rows stored |
| audit/CP Comparability/Spread over the 3-month T-bill: Net holder yield | n/a — NEEDS HISTORY: market_cap_usd is held from 2026-12-01, after the Q0 window opens (2026-07-15) — valid from 2027-03-01 | n/a — tbill_3m_yield (now): no rows stored |
| audit/CP Comparability/TOTAL DILUTION = outflows a+b+c+d+e+f (annualised) ÷ circulating | 0.00342187507 | 0.00354481148 |
| audit/CP Comparability/TOTAL DILUTION = outflows a+b+c+d+e+f (annualised) ÷ free float | n/a — free float: circulating_supply_used holds no row | n/a — free float: a component is not read — circulating_supply_used (circulating): last read 2026-12-02, not within its limit on 2026-10-13; locked_tokens (s… |
| audit/CP Comparability/Trend — cp_hvy (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a | – · 4Q n/a · 0/1 improved · QoQ -100.0% |
| audit/CP Comparability/Trend — cp_nhy (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a | – · 4Q n/a · 0/1 improved · QoQ -0.0 pp |
| audit/Master/Buyback % of supply (annualised, implied, split as at this window) | 0.03032522 | 0.0314147027 |
| audit/Master/Circulating supply (used) | 15999999.7 | 15445109.1 |
| audit/Master/Issuance − burn, annualised % of circulating — a component, NOT the net supply change | 0.00342187507 | 0.00354481148 |
| audit/Master/Market cap ($) | 1541181270.0 | 1487732080.0 |
| audit/Master/Trend — master_buyback_of_supply_annualised_implied_split_as_at_this_window (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ▼ · -38%/yr (4Q) · 1/3 improved · QoQ -49.3% | – · NEW since Q-3 · 0/2 improved · QoQ -47.5% |
| audit/Master/Trend — master_circulating_supply_used (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | ↑ · +9%/yr (4Q) · QoQ -0.0% | – · NEW since Q-3 · QoQ -3.5% |
| audit/Master/Trend — master_market_cap (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a | – · NEW since Q-3 · 0/2 improved · QoQ -6.0% |
| audit/Master/Turnover = 30d volume ÷ market cap (x) | 6.51641176 | 6.75052443 |
| reader/A3 Revenue Buyback/Circulating supply | 15999999.7 | 15445109.1 |
| reader/A3 Revenue Buyback/Holder value yield | n/a | 0.0 |
| reader/A3 Revenue Buyback/Implied buyback %, 3 months ago | 0.0598520728 | 0.0620023556 |
| reader/A3 Revenue Buyback/Implied buyback %, 6 months ago | 0.0591541945 | 0.061279405 |
| reader/A3 Revenue Buyback/Implied buyback %, 9 months ago | 0.0380605145 | 0.0394279003 |
| reader/A3 Revenue Buyback/Implied buyback, % of supply a year | 0.03032522 | 0.0314147027 |
| reader/A3 Revenue Buyback/Market cap | 1541181270.0 | 1487732080.0 |
| reader/A3 Revenue Buyback/Quarter change: implied buyback | -0.493330487 | -0.475127562 |
| reader/Comparison/Dilution, % of market cap | n/a | 0.0040239472 |
| reader/Comparison/Holder value yield | n/a | 0.0 |
| reader/Comparison/Net holder yield | n/a | -0.0040239472 |
| reader/Comparison/Revenue ÷ market cap, a year | 0.0384497837 | 0.0398311546 |
| reader/Summary/Confidence (share green) | 0.8 | 0.75 |
| reader/Summary/Dilution, % of market cap | n/a | 0.0040239472 |
| reader/Summary/Holder value yield | n/a | 0.0 |
| reader/Summary/Market cap | 1541181270.0 | 1487732080.0 |
| reader/Summary/Net holder yield | n/a | -0.0040239472 |
| reader/Summary/What changed | over 90D: Price +59% · Revenue -29% · Fees -26% · TVL +27% ·  | over 90D: Price +59% · Market cap +90% · Revenue -29% · Fees -26% · TVL +27% ·  |

### What the Aave moves are

- Circulating 15,999,999.7 → 15,445,109.1 and market cap $1,541,181,270 → $1,487,732,080 on Master, A3, CP and Summary.
- Every "÷ circulating" and "÷ market cap" ratio rises by 16.0M ÷ 15.4M, about 3.6%.
- CoinGecko's stored history (from 2025-10-28) now gives circulating and market cap a past. Before, our own view was stored only from 2026-12-01. So holder value yield (0.0, buybacks paused since 2026-04-19), dilution % of market cap (0.40%) and net holder yield (−0.40%) now form. They read "NEEDS HISTORY" before. Trend texts now start at Q-3.
- The free float and its ratios stay n/a. Their reason text changed: it now names the blocked stake read instead of "circulating_supply_used holds no row".
- Insider share of circulating goes from 3.5% to n/a. Under the rule it reads the float's issuer and held components inside CoinGecko's figure, and Aave's float does not form while its stake read is blocked. Maple's insider share went the same way in the approved list.
- Summary "Confidence (share green)" goes from 0.80 to 0.75, because the newly formed cells are graded.

## The three size figures, all 20, at each dump's as-of

Before = the frozen baselines. After = this commit. Free-float market cap = market cap ÷ circulating × free float.
OriginTrail's free float differs between the two columns by an earlier declared move (R42f lane FF), not by this round.

| Project | As of | FDV before → after | Circulating before → after | Market cap before → after | Free float before → after | Free-float market cap before → after |
|---|---|---|---|---|---|---|
| Aave | 2026-12-02 | $1.54bn → $1.54bn | 16.0M → 15.4M | $1.54bn → $1.49bn | n/a → n/a | n/a → n/a |
| Aerodrome | 2026-10-13 | $1.80bn → $1.80bn | 2.00bn → 1.00bn | $1.80bn → $900.8M | 903.0M → 903.0M | $813.3M → $813.3M |
| Aethir | 2026-10-13 | $249.9M → $249.9M | 24.05bn → 24.05bn | $143.1M → $143.1M | 22.26bn → 22.26bn | $132.4M → $132.4M |
| Chainlink | 2026-10-13 | $12.92bn → $12.92bn | 766.9M → 766.9M | $9.91bn → $9.91bn | 718.1M → 718.1M | $9.28bn → $9.28bn |
| Ether.fi | 2026-10-13 | $687.4M → $687.4M | 962.8M → 962.8M | $662.7M → $662.7M | 686.9M → 686.9M | $472.8M → $472.8M |
| Ethereum | 2026-10-13 | $306.32bn → $306.32bn | 122.1M → 122.1M | $306.32bn → $306.32bn | 78.5M → 78.5M | $196.77bn → $196.77bn |
| Fluid | 2026-10-13 | $224.5M → $224.5M | 100.0M → 83.7M | $224.5M → $187.9M | 78.0M → 78.0M | $175.0M → $175.0M |
| GEODNET | 2026-10-13 | $248.0M → $248.0M | 835.0M → 835.0M | $222.6M → $222.6M | 513.4M → 513.4M | $136.9M → $136.9M |
| Hyperliquid | 2026-10-13 | $76.96bn → $76.96bn | 301.8M → 301.8M | $24.44bn → $24.44bn | 99.5M → 99.5M | $8.05bn → $8.05bn |
| Maple | 2026-10-13 | $306.1M → $306.1M | 1.27bn → 1.17bn | $306.1M → $281.8M | n/a → n/a | n/a → n/a |
| Morpho | 2026-10-13 | $2.39bn → $2.39bn | 962.9M → 700.5M | $2.30bn → $1.67bn | 510.2M → 510.2M | $1.22bn → $1.22bn |
| Near | 2026-10-13 | $6.62bn → $6.62bn | 1.31bn → 1.31bn | $6.61bn → $6.61bn | n/a → n/a | n/a → n/a |
| OriginTrail | 2026-12-04 | $108.4M → $108.4M | 447.3M → 447.3M | $96.9M → $96.9M | 352.5M → 351.8M | $76.4M → $76.3M |
| Pendle | 2026-10-13 | $598.3M → $598.3M | 281.5M → 173.8M | $598.3M → $369.4M | 143.1M → 143.1M | $304.1M → $304.1M |
| Plume | 2026-12-07 | $90.9M → $90.9M | 7.03bn → 7.03bn | $63.9M → $63.9M | 6.91bn → 6.91bn | $62.8M → $62.8M |
| Pyth | 2026-12-02 | $489.5M → $489.5M | 7.66bn → 7.66bn | $374.9M → $374.9M | n/a → n/a | n/a → n/a |
| Sky | 2026-10-13 | $1.78bn → $1.78bn | 23.35bn → 23.35bn | $1.77bn → $1.77bn | 5.88bn → 5.88bn | $445.5M → $445.5M |
| Solana | 2026-12-03 | $43.84bn → $43.84bn | 592.9M → 592.9M | $40.70bn → $40.70bn | n/a → n/a | n/a → n/a |
| Uniswap | 2026-10-13 | $6.73bn → $6.73bn | 887.1M → 624.9M | $6.73bn → $4.74bn | 612.4M → 612.4M | $4.65bn → $4.65bn |
| World Mobile | 2026-12-02 | $30.7M → $30.7M | 851.9M → 851.9M | $13.1M → $13.1M | n/a → n/a | n/a → n/a |

## Checks run

### After the A2-float fix

- `python project_freeze.py --compare all`: 0 undeclared on all 20 frozen projects. The fix moves no frozen cell, so nothing new is declared.
- `python measuring_guard.py --compare tests/fixtures/guard_baseline.json`: 0 violations, 0 accepted losses, 0 sanity hits.
- `python generate_metrics_doc.py --check`: METRICS.md is current.
- ruff F/E9: 79.
- `tests/test_r44_aero_float.py`, `tests/test_r21b_morpho.py` and `tests/test_r22_morpho.py`: 19 passed.

### The CS2 commit (8fc4f1d)

- `python project_freeze.py --compare all`: 0 undeclared moves on all 20 frozen projects, from one build of the dumps on this commit's code. Before the declarations the same build listed 291 moves on 7 projects: Aave 57, Aerodrome 64, Fluid 18, Maple 35, Morpho 23, Pendle 38, Uniswap 56. All 291 are declared.
- `python measuring_guard.py --compare tests/fixtures/guard_baseline.json`: 0 violations, 0 accepted losses, 0 sanity hits. The baseline was not rewritten.
- `python generate_metrics_doc.py --check` read METRICS.md as stale (Aerodrome's (d) line, the eight switched projects' circulating series). METRICS.md is regenerated, as earlier rounds did.
- `ruff check --select F,E9`: 79, under the gate's 81.
- The full gate was not run, as Jake asked.

### Tests

The machine was shared with other lanes. Memory ran out once (a compare was killed and rerun) and the disk ran down to about 0.1 GB free near the end, so the last runs could not start. Each test file ran on its own, one file at a time, with a 30-minute limit.

- `tests/test_a1_break_check*.py` and `tests/test_adapters.py`: 677 tests, 665 passed and 12 failed. The 12 are the prototype's 12 old-policy pins. They are updated to the new policy with the old value in a comment, and all 12 pass on a rerun.
- The other 158 files that touch circulating, market cap, free float, credibility, dilution, Aerodrome, Aave or supply: 139 ran to the end, 2,232 tests passed, 47 failed and 1 errored.
  - 38 failures were pins on the old policy, in 22 files. Each is updated, with the old value in a comment. The kinds: a test that asserted circulating_supply_onchain or ratios_use "onchain" for a switched project; a synthetic token-flow or net-supply-change test that gave only circulating_supply_used, where the supply accounting now reads our own view (`bw.OWN_VIEW_SERIES`), so the test gives the same rows as our own view; a free-float unit test for Morpho that gave no own-view series; numbers over the new denominator (Uniswap's one-off notes, Aerodrome's retirement rate, Morpho's CP circulating); the R13 / PR4 / PR4C record pins, which now read the step in force at the 2026-11-30 rewrite, as R42b did; Aerodrome's A3 key categories (now b, c, d, e).
  - One was a real gap in SPEC: the coverage audit's MATCHES-SPEC row failed for the lock rate and whole-token yield, which now read our own view. SPEC.md's concept inputs for `lock_rate` and `whole_token_yield` now name `circulating_supply_onchain`, and a short R44 section records the rule.
  - 2 fail on the head too and are not this lane's: `test_r17_round::test_b_no_frozen_project_has_a_not_verified_cell` and `test_r22_plume::test_plume_is_off_hold_and_judged`. Both assert Plume is not frozen; R42h froze Plume.
  - 2 in `test_round_p2e_ranks` failed once and pass on a rerun (5 passed). The first run read a shared build made while files were being edited.
  - 4 in `test_round_p3_4` and the 1 error in `test_round_p3_5` are the disk guard ("only 0.7 GB free ... need 1.0 GB"). They are about the store lock and the archive backfill, not this change.
- Reruns after the fixes, passed: the 12 in test_adapters; test_alignment's coverage test; test_decisions_6f8c86c (2); test_final_round (2); test_fix_round_3 (2); test_review_ef6dc86; test_round_g4; test_r5_pendle; test_r9_round; test_round_p2d (8); test_round_p2e_ranks (5); test_pr4e, test_r10_aero, test_r13_aero_buyback, test_r13_round, test_r18_aerodrome, test_r20_decisions, test_r21b_morpho, test_r22_morpho (139 passed together).
- **Not rerun after their fixes, because the disk was full:** test_pr1_revenue, test_pr1b_labels, test_pr4_morpho, test_pr4c, test_phase2, test_r20_arch. Their fixes follow the numbers the failing runs printed.
- **Not run at all, because the disk was full:** test_round_p3_6, p3_7, p3_a2, p4_q2, p4_q3, p4_q4, p4_q5, p4_q6, p4_q7, p5_1_13, p5_1_catchup, p5_1_hl, p5_1_uniswap, p5_1c_ev2, p5_1c_flows, p5_1c_supply, test_sanity, test_signoff_fixtures, test_trajectory (19 files).
