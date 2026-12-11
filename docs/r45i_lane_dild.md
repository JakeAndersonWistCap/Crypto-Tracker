# R45i lane DILD: Hyperliquid's payout rule, Uniswap's airdrop cap, Pyth's unvested backfill (Jake 2026-12-10, items 5, 6 and 7)

Branch from `claude/post-freeze` at 1af4899. Not pushed. Jake said yes to each item on 2026-12-10.

Each item is its own commit with its own fixture of declared moves, `tests/fixtures/frozen_moves_r45i_<item>.json`.
The reason on every move is "Jake 2026-12-10 R45i <item>". One loader reads the three files: `config._load_r45i_moves`.

## What this was measured on

Every figure is from builds of the committed dumps, as-of 2026-10-13 plus the append fixtures. It is not Jake's live
store. The moves were found as in R45b lane D: the dumps were built with all three items' code and no R45i fixture of
moves, and every cell the freeze compare then rejected is a move. Each is declared at the value the build reads.

The Pyth replay read the public Solana RPC (`api.mainnet-beta.solana.com`, the RPC `fetch/pyth_chain.py` already uses)
on 2026-12-10, with the User-Agent `token-metrics-check/1.0`. Nothing was read from CoinGecko.

## 1. Item 5: Hyperliquid, payout is the measuring point

Jake: "Payout is the measuring point, declared as my rule with today's date: a team token counts as released when it
leaves the team wallet. Tokens held there, staked or not, stay out. Change only the note on the outflow-basis cell."

### What changed

- `config.OUTFLOW_BASIS_NOTE["Hyperliquid"]` carries Jake's rule in his words, dated 2026-12-10. It is the note, the
  hover, of the CP cell "Outflow categories — basis and what has no series yet". The cell's text is unchanged.
  `build_workbook` reads the note through the column's `note_fn`. No other project has a note.
- `config.HYPERLIQUID_CIRC_R7["team_schedule"]` keeps its DERIVED reading and now ends with the declared rule.
- No value moved. (e) already read the team wallet's falls (`UNLOCK_STOCKS`, R7.C1).

### The Project page: tokens the team could still release

- The Project page has an eighth mechanism fact, "Tokens the team could still release".
- It reads `config.TEAM_WALLET_RELEASABLE`. Only Hyperliquid is declared there, with the stored series
  `team_wallet_tokens`. The value is that series on its latest day divided by `circulating_supply_used` on the same day.
  Both come from the build's own series. Nothing is typed.
- On the dumps it reads "237.9M HYPE still in the team wallet, 107.0% of circulating (13 Oct 2026)". The circulating
  figure there is CoinGecko's stale 222.45M. On Jake's live store it will read about 238.5M against about 237.6M, so
  about 100%.
- Every other project reads "— no team wallet declared". A project gets the line only by a declaration in config.
- The Project page is not a frozen tab. The label cells now wrap, so the longer label fits on two lines.

### The 366,775 HYPE of (e) in neither subset series

Traced on lane DIL's dump build (19a357a), by running the build's own `aggregate` for Hyperliquid on a copy of its
store. Q0 is 2026-07-16 to 2026-10-13.

| Series | Q0 sum (HYPE) |
|---|---|
| `unlock_release_tokens`, (e) | 5,476,191.84 |
| `unlock_release_outside_tokens`, the team wallet's falls | 4,573,388.83 |
| `unlock_release_counted_tokens`, the Foundation's and Grants' spot falls | 536,028.00 |
| Residual | 366,775.01 |

**What it is.** It is the issuer-side staking rewards that `_unlock_release_view` adds back to the whole set's release
every day. `config.ISSUER_MINTS["Hyperliquid"]` declares `issuer_side_rewards_tokens_replay`, the team's, the
Foundation's and Grants' delegator rewards, with `exact_dates: True`. So each day's rewards are added back in full
("A MINT INTO THE SET IS NOT A RETURN"). The two subset series get no add-back. The rewards read about 17,950 HYPE a day.

- **312,412.90 HYPE on the 86 ordinary days, about 3,766 a day.** These are the Foundation's and Grants' delegator
  rewards. On these days the team wallet rises by its own rewards, and the add-back cancels that rise exactly. The
  Foundation's and Grants' rewards accrue to their stake. Since R7.C1 that stake is inside circulating, so the rewards
  never land in either stock. The add-back makes a release with no fall behind it.
- **54,362.10 HYPE on the three team payout days, 2026-08-06, 09-06 and 10-07.** On a payout day the team wallet's fall
  is the payout less that day's rewards. The subset counts the net fall. The whole set adds the day's rewards back.
  About 43,460 of it is the team's own rewards, which restores the payout in full. The rest, about 3,770 a day, is again
  the Foundation's and Grants' rewards.

**Is it right?** The team part is right: the payout is what left the wallet. The Foundation and Grants part is not a
release. Their stake is inside circulating, so their rewards are already in (a): `emissions_circulating_stake_tokens`
counts the rewards paid to stake inside circulating. So about 3,770 HYPE a day is counted twice, in (a) and in (e).
That is about 1.37M HYPE a year, about 0.6% of circulating. The fix is to add back only rewards that land in a wallet of
the set. It needs Jake's yes and is not done here. On the dumps it would move (e) and every cell built on it.

### What to look for in Jake's dilution block output (12.1% against lane DIL's 9.6%)

Lane DIL's laptop block (docs/r45h_lane_dil.md, section 4) prints each series' Q0 sum and covered days. In it:

1. `unlock_release_tokens` Q0 against `unlock_release_outside_tokens` plus `unlock_release_counted_tokens`. The gap
   should be about 3,770 HYPE for each day of the window plus about 18,000 on each payout day. Lane DIL's 9.6% counted
   payouts only. This adds about 0.34M HYPE to the quarter: at about $78, about $0.1B a year, about 0.6 points.
2. The covered days of `unlock_release_tokens`, `outflow_e_tokens` and `outflow_e_usd`. A Q0 under 90 days is divided
   by its own days. At 75 days (e) would rise by a fifth, about $0.28B a year.
3. Whether the 2026-10-07 payout of 3,750,000 HYPE is inside his Q0, and its $ on that day. It is most of the window's
   $. If his Q0 starts before 2026-09-07 it also holds the 09-06 payout.
4. The STORE lines for `team_wallet_tokens`: a missing day near a payout, or a change of source, moves a fall to another
   day or drops it.
5. `emissions_circulating_stake_tokens` and `outflow_a_usd`: their Q0 sums and covered days. Lane DIL reconstructed (a)
   at about $0.35B a year.
6. `market_cap_usd` Q0, the average market cap, and its covered days. Lane DIL used about $18.5B.

The gap to explain is about $0.47B a year. Points 1 and 2 together could explain most of it.

## 2. Item 6: Uniswap, the airdrop distributor on the R15 ending-schedule rule

Jake: "cap the distributor leg with the R15 ending-schedule rule, as Ether.fi and Morpho. This narrows my P5-1C.B1
call: the claims stay in the 90-day figures as a one-off, but the yearly figure can't exceed what's left to claim."

### How the cap is applied

- R15's rule is `config.ENDING_SCHEDULES` with `build_workbook._ending_schedule_views` and `_annualise`. A yearly (e)
  figure becomes the annualised 90-day figure, less the leg's annualised trailing falls, plus MIN(those falls, what the
  leg can release in the next 365 days). The $ figure scales the leg's trailing $ by the same token ratio (R16).
- Ether.fi and Morpho have a modelled schedule (`fn`). The distributor has none. Its leg is a STOCK leg (`fn: None`).
  Its release on a day is its measured fall. What the year ahead can hold is its balance on the day, because the 2020
  distributor has no claim deadline.
- The leg is Uniswap's (e) stock, `noncirculating_holding_tokens`. It is the distributor plus four treasury vesting
  contracts that hold 0 UNI, so its balance is what is left to claim. The stock's own series is used, not the
  distributor's component series. The component series is only stored from P5-1.7 (2026-11-04), so on Jake's store it
  would miss the claims of 2026-10-11 to 11-02.
- The cap applies to `unlock_release_tokens`, `unlock_release_vesting_tokens`, `outflow_e_tokens` and `outflow_e_usd`.
  The 90-day figures do not change.
- `config.ONE_OFFS_IN_RATES["narrowed"]` records that this narrows Jake's P5-1C.B1 decision of 2026-11-04.

### The dumps

No frozen cell moves, as lane DIL said. Checked on the build: the leg's trailing falls in Q0 are 57,505.06 UNI, the
same as (e). They annualise to about 0.23M. The balance on 2026-10-13 is 12,484,662.61. The MIN keeps the trailing
figure.

On Jake's store the Q0 to 2026-12-10 holds about 12.29M of claims. They annualise to about 49.8M. The balance is about
0.21M, so the leg's yearly figure falls to about 0.21M. Lane DIL put dilution at about 12.9% of market cap before and
roughly 3.5% to 4% after.

## 3. Item 7: Pyth, the unvested stock backfilled from the schedule replay

Jake: "Yes: backfill pyth_unvested_tokens from the schedule replay. Genesis leg exactly; the other locks only from each
account's creation date. This is an exception to R40 (8) for a replay of the contract's own fixed schedule. Put the
genesis leg on ENDING_SCHEDULES. Dilution % of market cap guards only its own outflow legs; net holder yield keeps
both."

### The replay

- `fetch/pyth_chain.py` reads every StakeAccountMetadataV2 account of the staking program `pytS9TjG…`: 379 genesis
  accounts and 912 other locks. Three of the other locks are malformed and are skipped, as the daily read skips them.
  Read 2026-12-10 at slot 479,905,269.
- Genesis: the program's own rule (`pyth_stocks.unvested`) over each account, at every moment. Exact.
- Other locks: each account counts only from its creation. Its creation is the block time of the oldest successful
  transaction that names it (`getSignaturesForAddress`, paged to the end). All 912 were read. None was assumed.
- A day's row is the stock at 23:59:59 UTC.
- The rows carry the daily read's source with the replay in the bracket and the `archive` marker. So they are one
  measuring point with the daily reads, by archive_backfill's own rule. There is no seam at 2026-12-01.
- `archive_backfill.py --run --project Pyth --pyth-unvested-only` writes the days before the store's first stored day.
  It never overwrites. Creation dates are cached in `.cache/pyth_chain/vesting_created.json`.
- The public RPC sometimes answers "Failed to query long-term storage; please try again". The replay asks again, up to
  five times.

**Checked against the chain's own daily reads.** The dump holds the daily D7-1 lines `pyth_unvested_genesis_tokens` and
`pyth_unvested_other_tokens` on 28 days from 2026-10-27 to 2026-12-02. Replayed at each read's own time, both legs
match to the last raw unit on every day. That includes the days new accounts appeared (882, then 910, then 911).

**Limit.** An account closed before 2026-12-10 is not on chain and cannot be replayed. On the 28 checked days nothing was
missing. Earlier days could miss a closed account.

**What it reads on the dumps.**

| Day | pyth_unvested_tokens |
|---|---|
| 2025-10-28, the dump's first day | 4,377,291,779.63 |
| 2026-05-18 | 4,555,558,751.78 |
| 2026-05-19 | 2,400,725,417.78: the genesis tranche of 2,154,583,334.00 and 250,000.00 of other locks fell |
| 2026-07-15 | 2,374,138,841.69 |
| 2026-10-13, the build's as-of | 2,348,021,879.32 |
| 2026-11-30 | 2,342,167,055.90 |
| 2026-12-01, the daily read | 2,342,167,055.90 |

The stock rises on days new locks are created. A rise is not a negative release.

### The dump fixture

`fixtures/r45i_pyth_unvested_replay.json` (`config.FIXTURE_APPENDS["Pyth"]`) holds the replay from 2025-10-28, the dump's
first day, to 2026-11-30, then the dump's own two rows (2026-12-01 and 12-02) as dumped. It replaces the dump's
`pyth_unvested_tokens`, declared in `config.FIXTURE_APPEND_REPLACES` with its reason, who decided and when. So the
dump's two rows come back unchanged.

### The exception to R40 (8), in Jake's words

`config.R40_EXCEPTIONS[("Pyth", "pyth_unvested_tokens")]`: "This is an exception to R40 (8) for a replay of the
contract's own fixed schedule." Nothing else of R40 (8) changes. `total_supply` is not backfilled, so circulating on our
basis still starts 2026-12-01, and `CIRC_CHANGE_DECLARED_GAP["Pyth"]` stands. The R40 coverage text "(e) is read from
2026-12-01" is taken off the (e) legs, because the replay fills (e)'s quarter.

### The genesis leg on ENDING_SCHEDULES

`config.PYTH_GENESIS_SCHEDULE` holds the four steps read on chain. The lock is 8,618,333,336.009971 PYTH until
2024-05-19 14:00 UTC, then 6,463,750,002.007467, then 4,309,166,668.004972, then 2,154,583,334.002472, and 0 from
2027-05-19 14:00 UTC. `config.pyth_genesis_unvested_on` gives the leg at 23:59:59 UTC on any day. `ENDING_SCHEDULES["Pyth"]`
uses it on every stored day of `pyth_unvested_tokens`. From 2027-05-19 the last tranche is in Q0, but the schedule
releases nothing in the year ahead, so the yearly figures leave it out instead of annualising it to about 8.7B. The
other locks are not capped. On the dumps the genesis leg releases nothing in Q0, so the cap moves nothing.

### The guard split

`build_workbook._cp_cols.dil_mc`: "DILUTION, % OF MARKET CAP" now guards only its outflow legs. It reads them as a
project without holder value reads them: each leg needs 7 covered days and is annualised over its own days. "NET HOLDER
YIELD" keeps holder value and the outflows, unchanged. The rule is the cell's, so it applies to every project. Two other
frozen projects move. They are listed in section 4.

### What each Pyth cell reads after, on the dumps

| Cell | Reads |
|---|---|
| CP Unlocks Q0; A3 UNLOCK DILUTION Q0; reader Unlocks, last 90 days | 53,863,957.4 PYTH |
| CP Dilution (e) ÷ circulating; CP TOTAL DILUTION ÷ circulating | 2.853% (about 218.4M a year ÷ 7,657.8M) |
| CP Outflow (e) $ a year | $15,506,976 (each day's falls at that day's price) |
| CP DILUTION, % OF MARKET CAP | n/a: the dump holds market cap only from 2026-12-01, valid from 2027-03-01. It no longer waits on holder value. On Jake's store, with a quarter of market cap, it reads a number |
| CP NET HOLDER YIELD | still blocked on holder value (clears by 2027-01-31). Its (e) leg now covers 90 days |
| A3 ratios on unlocks (retirement ÷ dilution, burned ÷ (emissions + unlocks), net absorption, revenue to holders ÷ new supply) | still blocked on the buyback or holder value leg. The unlocks leg now covers 90 days |
| Free-float cells | n/a as before: the dump has no free float for Pyth |

## 4. Every frozen move, before and after (dumps)

Item 5 moves nothing (`frozen_moves_r45i_hyperliquid.json` is empty). Item 6 moves nothing
(`frozen_moves_r45i_uniswap.json` is empty). Item 7 moves 24 cells (`frozen_moves_r45i_pyth.json`).

**Pyth (20)**

| Cell | Before | After |
|---|---|---|
| audit CP Unlocks Q0 (tokens) | n/a, covers 0 of 30 days | 53,863,957.4 |
| audit A3 UNLOCK DILUTION Q0 (tokens) | n/a, covers 0 of 30 days | 53,863,957.4 |
| reader Pays holders (A3) Unlocks, last 90 days | n/a | 53,863,957.4 |
| audit CP Dilution (e) unlocks ÷ circulating | BLOCKED, (e) covers 0 days | 0.0285262787 |
| audit CP TOTAL DILUTION ÷ circulating | BLOCKED, (e) covers 0 days | 0.0285262787 |
| audit CP Outflow (e) $ a year | BLOCKED, (e) covers 0 days | 15,506,976.1 |
| audit CP DILUTION, % OF MARKET CAP | BLOCKED, holder value covers 0 days | n/a — NEEDS HISTORY: market_cap_usd is held from 2026-12-01 … valid from 2027-03-01 |
| reader All projects and Compare, Dilution % of market cap (2) | blocked | n/a |
| audit CP NET HOLDER YIELD | n/a, outflow (e) has no value in this window | BLOCKED, holder value covers 0 days (clears by 2027-01-31); outflow e covers 90 days |
| reader All projects and Compare, Net holder yield (2) | n/a | waiting on data |
| audit CP Spread over the T-bill: Net holder yield | n/a — NEEDS HISTORY: outflow_e_usd held from 2026-12-02 … valid from 2027-03-02 | n/a — NEEDS HISTORY: holder_value_revenue_usd held from 2026-11-16 … valid from 2027-02-14 |
| audit A3 BURNED ÷ (EMISSIONS + UNLOCKS) | BLOCKED, unlocks cover 0 days, with the R40 text | BLOCKED, burned buyback covers 0 days; unlocks cover 90 days |
| audit A3 Net absorption incl. unlocks Q0 | BLOCKED, unlocks cover 0 days, with the R40 text | BLOCKED, buyback covers 0 days; unlocks cover 90 days |
| audit A3 RETIREMENT ÷ DILUTION | BLOCKED, unlocks cover 0 days, with the R40 text | BLOCKED, buyback covers 0 days; unlocks cover 90 days |
| audit A3 REVENUE TO HOLDERS ÷ NEW SUPPLY | BLOCKED, holder value and (e) cover 0 days | BLOCKED, holder value covers 0 days; (e) covers 90 days |
| reader Pays holders (A3) To holders ÷ new supply, −1, −2 and −3 qtrs (3) | blocked until 2027-05-30, 2027-08-28, 2027-11-26 | waiting on data until 2027-05-14, 2027-08-12, 2027-11-10 |

The reader keys are written under the baseline's old tab names (Summary, Comparison, A3 Revenue Buyback), as the freeze
compare reads them.

**Aethir (3), from the guard split**

| Cell | Before | After |
|---|---|---|
| audit CP DILUTION, % OF MARKET CAP | BLOCKED: holder value covers 90 days; value to stakers, outflow (a) 61 days; (b), (e) 90 days | 0.277174713 |
| reader All projects, Dilution % of market cap | blocked | 27.7% |
| reader Compare, Dilution % of market cap | blocked | 27.7% |

Aethir's outflow legs are each annualised over their own covered days: (a) over 61, (b) and (e) over 90. That is how
every project without holder value already reads them. Its net holder yield is unchanged and still blocked.

**Pendle (1), from the guard split**

| Cell | Before | After |
|---|---|---|
| audit CP DILUTION, % OF MARKET CAP | BLOCKED: holder value 68 days; outflow (b) 90 days; outflow (e) 68 days | n/a — outflow_b_usd (q0): BLOCKED — outflow (b) is not formed: emissions_tokens … |

Pendle's reader cells do not move: they read "blocked" before and after.

## 5. Checks

All run once, at the end, in this worktree, with every item in place. `free -g` showed 15 GB available before each build.

- `python project_freeze.py --compare all`: 0 undeclared moves on all 20 frozen projects.
- `python measuring_guard.py --compare tests/fixtures/guard_baseline.json`: 0 violations, 0 accepted losses, 0 renames,
  0 lost headlines.
- `python -m pytest -q tests/test_r44_aero_float.py tests/test_r44_origintrail_pca.py tests/test_r42_origintrail_stake.py`:
  31 passed.
- Plain `python recalc_check.py` on the reader of the final build: 5,841 formulas, 0 mismatches, 0 errors.

No bound, tolerance or rule was loosened. No allowlist entry was added. No baseline file was rewritten. One pin was
repinned: `tests/test_r15_round.py` test 6 lists the ending schedules, now with Uniswap and Pyth, the old set in a
comment. That test passes.

## 6. Not done, and open

- The Hyperliquid double count of the Foundation's and Grants' rewards in (a) and (e) (section 1) is fixed by R45j
  item 2 (section 7): (e) now reads the wallets' ledgers.
- The Project page was not rendered to PNG in this lane. The new line is a text cell in the existing facts box.
- Jake's laptop block for the Pyth backfill is docs/r45i_laptop_block_pyth.md.
- Scratch: `/tmp/claude-0/s/013016555984/scratchpad/dild/` (the trace, the replay read, the builds and the move lists).

## 7. R45j item 2 (Jake's live follow-up): Hyperliquid's (e) is what left the wallets

Jake's live figures, 90 days to 2026-12-10: DILUTION % OF MARKET CAP 12.06%. `outflow_e_usd` Q0 $399,373,659 over 81
covered days, x365/81 = $1.80bn. `outflow_a_usd` $357.4m a year. Average market cap $17.88bn. `unlock_release_tokens`
4,458,694.55 over 81 days. `unlock_release_outside_tokens` 3,872,837.71. `unlock_release_counted_tokens` 231,204.00.
354,652.84 sits in neither subset.

### What the stock falls measured, and why they differ from the payouts

(e) was the fall of a summed stock: the team wallet (`team_wallet_tokens`) plus the Foundation's and Grants' spot
(`excluded_wallets_spot_tokens`). That spot is a build view: their total less their stake, where their stake is the
three wallets' stake less the team wallet. It has no stored rows because it is not fetched. Four things made the falls
differ from what left the wallets.

1. **Why 81 days, not 90.** A day counts only where both stocks hold a row that day and a previous row at most 3 days
   before, on one measuring point. Since the first live read (2026-10-12) the team wallet is read only on run days: 46
   rows in 91 days on Jake's store. A gap over 3 days is dropped. The seam from the replayed ledger to the live read on
   2026-10-12 is dropped too. The (e) $ is then divided by 81 days, not 90.
2. **Payouts netted against rewards.** The team wallet earns about 14,200 HYPE a day of staking rewards, and they land in
   the wallet. A fall over a k-day gap is the payout less k days of rewards. So the 179,706 paid on 2026-11-06 showed as
   a fall of 137,070 on 11-09, and the 60,000 paid on 12-06 showed as 2,872 on 12-08. The 3,750,000 of 2026-10-07 is
   before the seam, on the replayed daily stock, so it showed as 3,735,768: one day of rewards less. The dumps read the
   same.
3. **The 354,653 in neither subset.** `config.ISSUER_MINTS["Hyperliquid"]` adds the three wallets' staking rewards
   (`issuer_side_rewards_tokens_replay`) back to the whole set's release every day, in full. The team's part cancels the
   wallet's rise on an ordinary day. The Foundation's and Grants' part, about 3,770 HYPE a day, accrues to their stake.
   That stake is inside circulating since R7.C1, so the rewards land in no stock and become a release with no fall behind
   them. They are already in (a). On the dumps this is the 366,775 of section 1: 323,721 of Foundation and Grants
   rewards and 43,054 of the team's own rewards on payout days. Live it is about 3,770 a day plus the payout days.
4. **The 231,204 in the counted subset.** The API shows 51,499 HYPE leaving the Foundation and Grants on the window's
   complete days: the Foundation's 50,000 on 11-13, and Grants' 999 on 10-01, 1 on 11-01 and 499 on 11-05. Grants' 4,999
   on 12-10 is today and not yet a complete day. 231,204 − 51,499 = 179,705, the team's 11-06 payout seen a second time.
   The team unstakes before it pays. While the unstaked HYPE waits in the team wallet, the three wallets' stake falls but
   the team wallet does not. So the view's Foundation and Grants stake falls and their spot rises. When the team pays,
   the team wallet falls, their stake comes back, and their spot falls by the payout. The rise was clipped as a return
   and the fall was counted as a release. On the dumps the same happened on 2026-08-06: 435,024 in the counted subset
   against 2,000 that left Grants that day. Where the team unstakes and pays on one day (09-06, 10-07) it does not.

### The fix, built

Jake's payout rule (R45i item 5) decided the measuring point, so the fix is approved.
`config.UNLOCK_FROM_LEDGER["Hyperliquid"]` with `build_workbook._unlock_from_ledger_views`: `unlock_release_tokens` is
`issuer_release_replay_tokens`. That series is the gross HYPE leaving the team, Foundation and Grants wallets for any
address outside the three, transfers out and HYPE sold, replayed from the wallets' own ledgers by `fetch/hl_ledger.py`.
It is written every run for every complete day, so its quarter is always covered. The stock falls move to a memo
series, `unlock_release_stock_falls_tokens`. The basis note says so.

The two subset series are unchanged. They now sum to more than (e): 5,109,417 against 4,719,444 on the dumps. They are
read by Total Yield's issuer-release leg, the Flows statement and one CP detail column. Making them per-wallet ledger
series needs two new stored series from `fetch/hl_ledger.py`, which the dumps do not hold. That is left for a decision.

On the dumps the ledger gives (e) Q0 = 4,719,444.00: the team's 433,024 (08-06), 433,419 (09-06) and 3,750,000
(10-07), and the Foundation's and Grants' 103,001. The stock falls read 5,476,191.84. The difference is the team's
08-06 payout seen again (433,027) and the Foundation's and Grants' rewards added back (323,721). The team's rewards net
to nothing: 43,054 netted against payouts and 43,054 added back.

### Before and after, live (reconstructed from the API, not the store)

| | Before (Jake's build) | After (ledger) |
|---|---|---|
| (e) tokens in Q0 | 4,458,694.55 over 81 days | 4,041,205 over 90 days (team 3,989,706; Foundation and Grants 51,499) |
| (e) tokens a year | 20.09M | 16.39M |
| (e) $ a year | $1.80bn | about $1.43bn (each payout at that day's close: $353.3M in Q0) |
| DILUTION % OF MARKET CAP, with (a) $357.4m and the average market cap $17.88bn | 12.06% | about 10.0% |

This matches Jake's estimate of about 10% on payouts alone. His next build is the figure of record.

### Every frozen move, before and after (dumps): Hyperliquid, 52 cells

`tests/fixtures/frozen_moves_r45j_hyperliquid.json`.

| Cell | Before | After |
|---|---|---|
| CP Unlocks Q0; A3 and A4 UNLOCK DILUTION Q0; reader A3 Unlocks, last 90 days; reader A4 UNLOCK DILUTION last 90 days | 5,476,191.84 | 4,719,444.00 |
| CP Dilution (e) ÷ circulating | 10.096% | 8.604% |
| CP Dilution (e) ÷ free float; A3 and A4 Unlock dilution % of free float; reader A3 and A4 Unlocks, % of free float a year | 22.580% | 19.243% |
| CP Outflow (e) $ a year | 1,894,597,020 | 1,675,940,360 |
| CP TOTAL DILUTION ÷ circulating | 12.138% | 10.646% |
| CP TOTAL DILUTION ÷ free float; reader All projects and Compare Total dilution, % of float | 27.146% | 23.809% |
| A3 and A4 TOTAL DILUTION emissions + unlocks % of free float; reader A3 and A4 Total dilution, % of float a year | 32.723% | 29.387% |
| CP DILUTION, % OF MARKET CAP; reader All projects and Compare | 13.531% | 12.207% |
| CP NET HOLDER YIELD; reader All projects and Compare | −8.989% | −7.665% |
| CP NET FLOAT PRESSURE; reader All projects and Compare | −17.056% | −13.720% |
| reader All projects, Total dilution, tokens a year | 26,999,718.9 | 23,681,146.7 |
| A3 RETIREMENT ÷ DILUTION and BURNED ÷ (EMISSIONS + UNLOCKS); the reader A3 cells that copy them | 0.2966x | 0.3303x |
| reader A3 Retired ÷ (emis + unlocks), −1, −2 and −3 qtrs | 0.459, 0.977, 0.856 | 0.656, 1.205, 1.106 |
| A3 REVENUE TO HOLDERS ÷ NEW SUPPLY; reader A3 key cells; reader All projects Archetype key | 0.3357x | 0.3721x |
| reader A3 To holders ÷ new supply, −1, −2 and −3 qtrs | 0.577, 1.301, 1.164 | 0.944, 1.769, 1.565 |
| reader A3 Key: change vs previous quarter | −41.8% | −60.6% |
| A3 trend of the key | ▼ · −84%/yr (4Q) · 1/4 improved · QoQ −41.8% | ▼ · −86%/yr (4Q) · 1/4 improved · QoQ −60.6% |
| CP trend of net holder yield | – · 4Q n/a · 1/4 improved · QoQ −5.6 pp | – · 4Q n/a · 1/4 improved · QoQ −7.4 pp |
| A3 Net absorption incl. unlocks Q0; reader A3 Net absorption incl. unlocks | −5,583,616.08 | −4,826,868.24 |
| reader A1 Total yield, stakers | −5.334% | −3.842% |
| reader A1 Total yield, non-stakers | −7.626% | −6.135% |

## 8. R45j item 3 (Jake's live follow-up): dilution cells block on a part quarter, for every project

Jake: "These cells should block on the same coverage rule as the market cap cell, and a blocked or part-covered project
should stay off the highlight leagues ... the guard has to hold for any project."

### What changed

- `build_workbook._cp_cols.part_quarter`: DILUTION % OF MARKET CAP and every dilution ÷ circulating and ÷ free float
  cell, each category (a) to (f) and the total, read "BLOCKED — part quarter, clears by <date> (review date)" where an
  outflow leg's stored history starts after the window opens. The text names the leg, its first day and the day a full
  quarter forms. It is one rule and one text on all three bases, for every project.
- A window whose history spans it but has holes is not a part quarter. Its covered days annualise as before.
- With item 7's guard split, the market cap cell guards only its outflow legs, so it too would have read Pyth's 8 days.
  The part-quarter rule now blocks all three bases.
- The leagues and boards rank only numbers. Highlights C8 (Dilution league) and C9 (Fairness league) use `num()`. The
  Home and Leaderboards boards use `reader_home._num`. A blocked cell is text, so its project stays off every league
  and board. No league code changed.
- Cells built on the blocked ones follow: NET FLOAT PRESSURE, which subtracts the ÷ free float cell, and the reader's
  Total dilution, tokens a year.
- On Jake's store Pyth's dilution cells block until item 7's replay fills its (e) quarter. Then they read numbers.

### Every frozen move, before and after (dumps): 28 cells

`tests/fixtures/frozen_moves_r45j_guard.json`. Two projects have a part quarter on the dumps. Aethir's (a) is held from
2026-08-13. World Mobile's (a) and (e) are held from 2026-09-08. Every other project's outflow legs span the window.

**Aethir (12)**

| Cell | Before | After |
|---|---|---|
| CP DILUTION, % OF MARKET CAP | 0.277174713 (item 7) | BLOCKED — part quarter, clears by 2026-11-11: outflow_a_tokens is held from 2026-08-13 |
| CP Dilution (a) ÷ circulating; ÷ free float | 0.448%; 0.484% | BLOCKED — part quarter |
| CP TOTAL DILUTION ÷ circulating; ÷ free float | 26.439%; 28.570% | BLOCKED — part quarter |
| CP NET FLOAT PRESSURE | −28.570% | BLOCKED — part quarter |
| reader All projects and Compare, Total dilution % of float | 28.570% | waiting on data |
| reader All projects and Compare, Net float pressure | −28.570% | waiting on data |
| reader All projects, Total dilution, tokens a year | 6,359,612,540 | waiting on data |
| reader All projects, Confidence (share green) | 0.333333333 | 0.285714286 |

Aethir's reader Dilution % of market cap went to 27.7% in item 7 and is back to "blocked", as in the baseline.

**World Mobile (16)**

| Cell | Before | After |
|---|---|---|
| CP DILUTION, % OF MARKET CAP | 2.845% | BLOCKED — part quarter, clears by 2026-12-07: outflow_a_tokens is held from 2026-09-08 |
| CP Dilution (a) ÷ circulating | 2.398% | BLOCKED — part quarter |
| CP Dilution (e) ÷ circulating | 0.992% | BLOCKED — part quarter (outflow_e_tokens) |
| CP TOTAL DILUTION ÷ circulating | 3.389% | BLOCKED — part quarter |
| CP Dilution (a) and (e) ÷ free float; TOTAL DILUTION ÷ free float; NET FLOAT PRESSURE | n/a — free float: a component is not read | BLOCKED — part quarter |
| reader All projects and Compare, Dilution % of market cap | 2.845% | waiting on data |
| reader All projects and Compare, Total dilution % of float; Net float pressure | n/a | waiting on data |
| reader All projects, Total dilution, tokens a year | n/a | waiting on data |
| reader All projects, Confidence (share green) | 0.571428571 | 0.666666667 |

## 9. Checks after R45j items 2 and 3

Run once, with items 5, 6, 7 and R45j items 2 and 3 in place.

- `python project_freeze.py --compare all`: 0 undeclared moves on all 20 frozen projects.
- `python measuring_guard.py --compare tests/fixtures/guard_baseline.json`: **6 violations, all from R45j item 3.**
  Hyperliquid's change of basis on `unlock_release_tokens` is a declared handover, so the guard accepts it. The six are
  "HEADLINE LOST" on CP NET FLOAT PRESSURE for Aethir, Chainlink, Ether.fi, Maple, Morpho and Near in the guard's probe
  build. That build adds one week of synthetic rows for every series a dump does not hold. A week-old outflow leg is a
  part quarter, so the new rule blocks the dilution ÷ free float cell and the net float pressure built on it. That is
  the rule doing what Jake asked: Pyth's 8 days are the same case. Accepting them needs Jake's yes: either six
  `REGRESSION_ALLOWLIST` entries or a rewrite of the guard baseline. Neither was done. Item 3 waits on that yes.
- `python -m pytest -q tests/test_r44_aero_float.py tests/test_r44_origintrail_pca.py tests/test_r42_origintrail_stake.py`:
  31 passed.
- Plain `python recalc_check.py` on the reader of the build with both items: 5,824 formulas, 0 mismatches, 0 errors.
