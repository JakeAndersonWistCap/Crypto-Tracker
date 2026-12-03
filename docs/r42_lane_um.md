# Round 42 — lane UM (Uniswap, Maple)

2026-12-03. Config block: `# ROUND 42 — LANE UM (Uniswap, Maple)` at the end of `config.py` (names `_R42UM_`).
Chain reads were keyless on 2026-12-03: `ethereum-rpc.publicnode.com` (eth_call) and `eth.blockscout.com/api/v2`
(robots.txt allows it), with User-Agent `token-metrics-check/1.0`. The fixture build is the 15 dumps at the vintage
as-of 2026-10-13 (`project_freeze._build`). Jake's live figures are as of about 2026-12-03 and are quoted, not
recomputed.

## Summary

| Item | Cause | Which figure is right | What changed |
|---|---|---|---|
| 1a | The 12.3M UNI of (e) is the 2020 airdrop merkle distributor's claims. | The 12.3M is a real release. | Nothing. |
| 1b | P5-1C.B1 (Jake 2026-11-04) keeps one-offs in every rate and annualises them. That is how the 100M burn is treated too. | 70.17M a year is right under P5-1C.B1. Counted once it would be about 32.7M. | Nothing. Jake decides (options below). |
| 1c | Burns are priced at each day's price, which is not what the Firepit released. | Proposal only. | Nothing. |
| 2a/2b | The mints go to the Maple treasury. Dilution counts them when they are released, in (e). | The dilution figures are right. | Maple's outflow basis cell now says this. One declared move. |
| 2c | Nothing goes to stakers or anyone else. | — | Nothing. |
| 2d | Minting stopped (the issuance rate is 0). The read did not break: `issuer_mint_tokens` is a declared event list, not a fetch. | The 10-09 row is the last mint. | Nothing. No days to refill. |

## 1. Uniswap — a one-off annualised

### 1a. What the 12.3M release was

- **What it is:** claims of the 2020 UNI airdrop out of the merkle distributor
  `0x090D4613473dEE047c3f2706764f49E0821D256e`. The P4-Q9 trace found 12,257,360 UNI paid to 30,202 eligible addresses
  from 2026-10-11 to 2026-11-02. Each claim has the contract's own `Claimed` event. Each claimant receives the UNI at
  their own address. None of it goes to the Timelock (`OUTFLOW_LEG_CHECKS["Uniswap"]`).
- **Distributor balance:**
  - 12,497,965.69 at block 26,172,387 (2026-10-11)
  - 12,009,352.51 on 10-21
  - 9,188,518.79 on 10-25
  - 3,160,341.31 on 10-28
  - 241,005.30 on 11-02
  - **208,882.76 UNI on 2026-12-03** (`balanceOf` at the latest block, about 26,551,070, read in this round)
- **Which series produced it:** `unlock_release_vesting_tokens` = the falls of `noncirculating_holding_tokens`
  (`UNLOCK_RELEASE_SUBSETS["Uniswap"]`). That series is the sum of the four treasury vesting contracts (0 UNI since
  2022) and the merkle distributor (`noncirc_merkle_distributor`). This is outflow (e) (`OUTFLOW_CATEGORIES["Uniswap"]`).
- **Live figures:** Q0 = 12,303,286 is the 12,257,360 of claims plus about 45,926 of ordinary claims (around 1,200 UNI
  a day, as all year). Q1 = 31,606.
- **Fixture:** Q0 (e) = 57,505 UNI. Of that, 13,303 falls on 10-12 and 10-13, the start of the wave.
- **Already declared:** `ONE_OFF_DILUTION_NOTES["Uniswap"]` (P5-1.7, Jake 2026-11-04) declares it as a dated one-off
  (2026-10-11..11-02). The notes say "of which one-off: x%". Project notes show net holder yield without the distributor
  as text (RUNBOOK 11dz).

### 1b. Counted once, dated, not annualised? — NOT CHANGED: it conflicts with P5-1C.B1

The premise does not hold on this code. **The existing dated one-off burn events are themselves annualised.**

**What P5-1C.B1 (Jake 2026-11-04, `config.ONE_OFFS_IN_RATES` on) says:** "one-off releases AND one-off burns stay in the
run rates and count toward every supply/demand figure and trend, the same as recurring flows."

- The 100M burn sits in `gross_burn_tokens`. In every Q window that holds it, the burn is annualised like any burn:
  Data Q-3 100,244,003 (of which one-off 99.76%), A4's quarter cells and Trajectory (SPEC PR1.U3).
- `ONE_OFF_DILUTION_NOTES` applies the same rule to this release. Its own comment says "it STAYS in dilution, net holder
  yield and the A4 key".
- The `one_off_flows` / `ONE_OFF_BURN_EVENTS` mechanism only dates the event and writes the "of which one-off" notes.

**No existing hook counts a one-off once inside a yearly figure:**

- `ONE_OFFS_IN_RATES` `on: False` is global (every project). It takes a `one_off_flows` burn out of every rate entirely,
  so the burn is not counted at all rather than counted once. It never touches a release. Turning it off would move
  Uniswap's 100M burn figures and leave (e) as it is.
- `ENDING_SCHEDULES` (R15) caps a release at what a modelled schedule releases in the year ahead. The distributor has no
  schedule, and claims are at each claimant's discretion. Using it would mean modelling future claims.
- `LUMPY_SHARE` only replaces change cells (QoQ, growth). It does not touch levels.

So "counted once, not annualised" would be a new reading rule, which this round may not add. It would also reverse
P5-1C.B1 for releases. **Jake decides.** Nothing was changed, so no frozen Uniswap cell moves.

**The options, with their figures:**

| Option | What happens | Dilution (e) ÷ circulating | TOTAL DILUTION (tokens a year) | Dilution % of mcap | Net holder yield |
|---|---|---|---|---|---|
| **A. Keep (P5-1C.B1, current)** | One-off annualised x365/90 | live 5.64% · fixture 0.02629% | live 70.17M · fixture 2.312% of circ | live 8.63% · fixture 3.587% | fixture −1.032% (live: Jake's cell) |
| **B. Counted once** (new rule: (e) = one-off once + the rest annualised) | 12,257,360 once + 45,926 x 365/90 = 12.44M a year | live ≈1.41% · fixture ≈0.0217% | live ≈32.7M · fixture ≈2.307% | live ≈4.0% · fixture ≈3.583% | live ≈ +4.6 pp on Jake's cell · fixture ≈ −1.028% |
| **C. Out of every rate** (the pre-B1 treatment, for this release only) | Only the ordinary 45,926 x 365/90 = 0.19M a year | live ≈0.02% | live ≈20.5M | live ≈2.5% | live ≈ +6.1 pp |

How the live figures in B and C were worked out:

- **Divisors:** taken from Jake's cells. Circulating = 49.90M ÷ 5.64% ≈ 884.7M. The market-cap equivalent = 70.17M ÷
  8.63% ≈ 813M.
- **(d):** = 70.17M − 49.90M = 20.27M. This is the growth budget, 5M a quarter.
- **Dilution % of mcap:** scaled by tokens. The cell is priced at each day's price, so the exact figure needs the build
  on the live store.
- **Net holder yield:** moves by the same amount as Dilution % of mcap, with the opposite sign.
- **Fixture:** B moves (e) by only −40,648 UNI a year, because the wave starts two days before the fixture's as-of.

**My recommendation:** keep A for the ranked cells (Jake's rule). The year-ahead reading is already given as text: Project
notes show net holder yield without the distributor (P5-1.7). The distributor now holds 208,883 UNI, so the claims
cannot repeat at that scale. The (e) wave leaves Q0 on 2027-01-31, which is 90 days after 11-02.

**Declared moves:** none (nothing changed).

### 1c. Should credited holder value be capped at the revenue that funded it? — PROPOSAL ONLY

**Jake's figures:** S13 holder value $32.06M (burns priced at each day's price) against protocol revenue $27.78M. Payout
1.137. On the fixture, the net-basis payout is 1.039.

**Why it is above 1:** Firepit searchers burn UNI to release what has built up in the TokenJar. The burned UNI is priced
at that day's price. The revenue is the TokenJar's inflows on the days they arrive. The two can differ for three
reasons:

- **Timing.** A release takes fees that came into the jar before the window.
- **Overpaying.** A searcher can burn UNI worth more than what it releases. That is a loss on their side, not protocol
  revenue.
- **Pricing.** Some jar tokens are priced differently or not at all.

**Proposal (for Jake):** credit min(burned $ at each day's price, revenue over the same window). Show the excess on the
existing "Holder value RECORDED, NOT CREDITED" line, named as "burned value above the revenue released". This follows
the existing funding rule: value that revenue did not fund is recorded, not credited (`_holder_value_views`). The burn
tokens stay in burn yield and on A4 in full, because the supply really fell.

**Check before deciding:** compare each Firepit release's burned UNI $ with the $ the jar paid out in that same
transaction, not with the window's inflows. If the excess is only timing, it nets to about 0 over a year, and a cap would
understate the holder value of a quarter. If it is overpaying, the cap is right.

Nothing was changed.

## 2. Maple — mints not in dilution

### 2a. Where the mints go (on chain, read 2026-12-03)

Every SYRUP mint since 2024-09 is a Transfer from 0x0 to **MapleTreasury `0xa9466EaBd096449d650D5AEB0dD3dA6F52FD0B19`**.
It is in the registry's non-circulating set (`noncirc_treasury_registry`). Days later it moves on to the **daoMultisig
`0xd6d4Bcde6c816F17889f1Dd3000aF0261B03a196`** (`contracts.treasury`, also out of circulating). Source:
eth.blockscout.com `/api/v2/addresses/<wallet>/token-transfers`, SYRUP token `0x643C4E15…2d66`.

| Mint (0x0 -> treasury) | SYRUP | Treasury -> daoMultisig |
|---|---|---|
| 2025-07-10 | 10,642,708.49 | 2025-07-14 |
| 2025-10-15 | 15,851,439.45 | 2025-10-18 |
| 2026-04-22 | 28,550,344.51 | 2026-06-26 |
| **2026-10-09** (tx 0x3bab89ef…, block 26,155,422) | **23,197,507.49** | **2026-10-13** (tx 0xd628a262…) |

In the same transaction on 2026-10-13, the daoMultisig sent **4,000,000 SYRUP to 0x9e786E5E…**, which is outside the set.
That 4.0M is the (e) release of 2026-10-13, the one `FLOW_RELEASE_LEGS["Maple"]` already names. No mint went to stSYRUP
or to a distributor. Earlier daoMultisig transfers to Staked Syrup (2024-11..2025-10) were releases from the treasury,
counted as (e) when they left. The MIP-019 sunset ended them.

The fixture shows the same thing. `noncirculating_holding_tokens` was 48,791,598 on 10-09 and 71,989,106 on 10-10, which
is +23,197,507.49 (the mint landing in the set). It was back to 48,791,598 on 10-13: the treasury moved the tokens to the
daoMultisig, an internal move, both wallets out of circulating.

### 2b. Treasury: said in the dilution notes — CHANGED (text only)

- **Hook used:** `OUTFLOW_CATEGORIES["Maple"]["basis"]`, the existing label hook. It is read by the CP cell "Outflow
  categories — basis and what has no series yet".
- **Text added:** the recapitalization mints are not dilution when minted. They land in MapleTreasury and then the
  daoMultisig, both out of circulating. They count only on release, in (e) `unlock_release_tokens`. The 10-09 example is
  given, with the issuance rate (0) and the unchanged totalSupply.
- **Figures:** no figure moves. Dilution (e) ÷ circulating stays 0.0383844359 on the fixture, and TOTAL DILUTION stays as
  it was.
- **Declared move:** one, on frozen Maple: `audit|CP Comparability|Outflow categories — basis and what has no series yet
  (config OUTFLOW_CATEGORIES)`, to the old text + the new sentence (`declare_later_move`, 2026-12-03,
  `_R42UM_MAPLE_WHY`).
- **Freeze compare** on one build of the dumps:
  - Maple: 0 undeclared moves.
  - Uniswap: 0 undeclared moves.
  - Before the declaration: Maple 1 undeclared (this cell alone), Uniswap 0. No other cell of either project moved.
  - `tests/test_pr1_freeze.py -k "Maple or Uniswap or declaration"` on this commit: 17 passed (Maple, Uniswap and the declaration test among them), 1 failed. The failure is **Pyth**, which this lane does not touch. The diff changes only Maple's basis text and adds one Maple move, so the Pyth failure is not caused by it. The lead should look at it.

### 2c. Stakers / anyone else

Not applicable: no mint goes to stakers or to anyone outside the treasury wallets. Nothing to wire. Adding the mints to
an outflow category would count them twice: once on mint and again on release in (e).

### 2d. Did minting stop on 10-09, or did the read break? — It stopped

- **No read can break.** `issuer_mint_tokens` is not fetched. `build_workbook._issuer_mint_views` writes it from the
  declared events `config.ISSUER_MINTS["Maple"]["events"]`, whose last entry is 2026-10-09. It reads as "54 days late"
  only because a sparse event series has had no new event.
- **The daily measurement is a different series.** `gross_issuance_tokens` comes from the daily rise of the stored
  on-chain `total_supply` (`ISSUANCE_FROM_TOTAL_SUPPLY["Maple"]`).
- **On chain, 2026-12-03:**
  - RecapitalizationModule `0x5dfe0460…f69D` `currentIssuanceRate()` = 0.
  - SYRUP `totalSupply()` = 1,267,875,000.0000002. That is the same as every stored day from 2026-10-10.
  - Blockscout lists no mint into the treasury after 2026-10-09.
  - MIP-009's schedule ended 2026-10-01 04:00 UTC with nothing left to claim (config, research 2026-10-13).
- **Refill:** no days are missing. Any later mint has to be added as a new ISSUER_MINTS event from its transaction. The
  totalSupply-rise series would show it first.
- **Proposal (not changed: it would widen a staleness rule):** Jake may want the Data row to say "schedule ended (rate 0,
  read <date>)" instead of "stale". Today the row stays honestly stale. No hook other than `stale_after_days` exists for
  this, and widening it is a loosened rule.

## Laptop (PowerShell 5.1, in the repo folder). Read-only checks first, the long step last

```powershell
git fetch origin; git log --oneline -1 origin/<this branch>
# 1. Uniswap: the (e) set and the distributor, daily, from 2026-10-01 (read-only)
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for r in c.execute("""SELECT date, metric, ROUND(value, 2), source FROM metrics WHERE project='Uniswap'
    AND metric IN ('noncirculating_holding_tokens','noncirc_merkle_distributor_tokens') AND date >= '2026-10-01'
    ORDER BY metric, date"""):
    print(r)
'@ | python -
```
Expected output:

- `noncirculating_holding_tokens` about 12.50M on 10-10, falling over 10-21..11-02 to about 0.24M, and about 0.21M
  (208,883) by 12-03.
- If the distributor's own series has rows, they match.
- The sum of the falls from 2026-09-04 to 12-03 is about 12,303,286 (Jake's Q0).

```powershell
# 2. Maple: total supply flat since the 10-09 mint; gross issuance 0 after 10-10 (read-only)
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for r in c.execute("""SELECT metric, MIN(value), MAX(value), MIN(date), MAX(date), COUNT(*) FROM metrics
    WHERE project='Maple' AND metric IN ('total_supply','gross_issuance_tokens') AND date >= '2026-10-10'
    GROUP BY metric"""):
    print(r)
print(c.execute("SELECT date, ROUND(value,2) FROM metrics WHERE project='Maple' AND metric='noncirculating_holding_tokens' AND date BETWEEN '2026-10-08' AND '2026-10-14' ORDER BY date").fetchall())
'@ | python -
```
Expected output:

- `total_supply`: min = max = 1267875000.0, through the latest day.
- `gross_issuance_tokens`: max 0.0 (or no rows) after 10-10.
- The set: about 48.79M on 10-09, about 71.99M on 10-10..10-12, and about 48.79M on 10-13.

```powershell
# 3. Maple: every SYRUP mint and its path, and currentIssuanceRate() (read-only; uses the explorer key from .env, never printed)
python check_offline_items.py maple_syrup_mints
```
Expected output:

- The last MINT is 2026-10-09, 23,197,507.4900 SYRUP, to 0xa9466eab… (treasury). The Safe executed claim() on the
  RecapitalizationModule.
- `currentIssuanceRate 0.000000 SYRUP/s = 0 a year`.
- totalSupply change = mints alone.

```powershell
# 4. (long) the freeze compare for the two lanes' projects on the dumps, about 10-15 minutes
python project_freeze.py --compare Maple Uniswap
```
Expected output: `Maple: … cells, 0 undeclared move(s)` and `Uniswap: … cells, 0 undeclared move(s)`.

No refill command: Maple has no missed day, and no mint happened after 2026-10-09.
