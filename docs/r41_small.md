# R41 lane SMALL: decisions 4, 5, 6, 8, 10 and fix 12

Jake approved or confirmed all of these on 2026-12-02. The config change is one block, "ROUND 41 — SMALL", at the end of
`config.py`; its private names start with `_R41SM_`. No earlier config line is edited. Outside config:

- `independent_references.csv`: Ether.fi's three sETHFI rows (decision 10).
- `references.py`: `REFERENCE_ROW_BASIS` and `row_off_basis()`, keyed by (project, reference). Only Ether.fi's three rows
  are in it (decision 10).
- `reader.py`: one keyed hook, `config.PERIOD_GROWTH_PENDING[(project, metric)]`, read into the period-growth cell's
  comment. Only OriginTrail's revenue_usd is in it (fix 12).
- `fetch/__init__.py`: a comment line on the OriginTrail tier budget (decision 5).

Facts marked "per Jake's R41 prompt" come from Jake's prompt. His two R41 uploads did not reach this session.

---

## Decision 10. Ether.fi: the three sETHFI references re-based to the five-chain basis

**Where the references live.** They are rows in `independent_references.csv`. `references.ROUTES` maps each one to a
stored series with route `("last", metric)`: the row of the reference's own day, else the latest row up to a day after
it. `references.check` grades each one. A primary reference reads VERIFIED within tolerance and BROKEN outside it. The
results land on the Coverage tab (Tab "References"). done_check counts a BROKEN row there as a blocker.

| Reference | Route | Was (mainnet basis) | Live (per Jake's R41 prompt) |
|---|---|---|---|
| sethfi_vault_assets (2026-10-13) | last locked_tokens_underlying | 109,950,000 ETHFI (ETHFI.balanceOf(sETHFI) on Ethereum) | ours 136,543,513 BROKEN |
| g6_sethfi_vault_ethfi (2026-10-19) | last locked_tokens_underlying | 109,236,786.888 ETHFI (same read, block 26,225,997) | ours 136,934,278 BROKEN |
| g6_sethfi_shares (2026-10-19) | last locked_tokens | 87,471,038.39 sETHFI (sETHFI.totalSupply() on Ethereum) | ours 113,569,871 BROKEN |

R40 item 5 put the five chains' shares into locked_tokens, and those shares × the Accountant rate into
locked_tokens_underlying. The references still measured mainnet only.

**The new figures are primary reads at the reference dates' blocks.** They were read keyless with archive `eth_call`
on 2026-12-02, using mainnet.gateway.tenderly.co (Ethereum), arbitrum.gateway.tenderly.co, base-rpc.publicnode.com,
optimism.gateway.tenderly.co and scroll-rpc.publicnode.com. Each L2 block is the last one at or before the mainnet
block's timestamp. The script is `sethfi_at.py` in the scratchpad (r41/small).

- sETHFI = 0x86B5780b606940Eb59A062aA85a07959518c0161, the same address on all five chains.
- `totalSupply()` is selector 0x18160ddd.
- The Accountant is 0x05A1552c5e18F5A0BB9571b5F2D6a4765ebdA32b; `getRate()` is selector 0x679aefce, read on Ethereum.

**2026-10-13, 16:22:35 UTC.** This is the instant of the dump's 10-13 read. At it, the mainnet legs equal the dump's to
every digit: 88,054,755.816917 shares and 109,950,019.313619 ETHFI.

| Chain | Block | sETHFI.totalSupply() |
|---|---|---|
| Ethereum | 26,184,736 | 88,054,755.816917 |
| Arbitrum | 514,482,821 | 3,076,639.786509 |
| Base | 52,559,604 | 367,749.421908 |
| Optimism | 158,154,889 | 22,412,283.283241 |
| Scroll | 35,362,439 | 5,756.153702 |
| **Five chains** | | **113,917,184.462276** |

The rate is 1.205563706166, so the stake is **137,334,423.096 ETHFI**.

**2026-10-19, 10:22:35 UTC.** This is the G6 block, 26,225,997. Re-reading the old figures there gives 87,471,038.393492
shares and 109,236,786.888221 ETHFI, both the old references exactly.

| Chain | Block | sETHFI.totalSupply() |
|---|---|---|
| Ethereum | 26,225,997 | 87,471,038.393492 |
| Arbitrum | 516,256,865 | 3,069,096.862476 |
| Base | 52,808,004 | 367,238.576118 |
| Optimism | 158,403,289 | 22,739,160.533999 |
| Scroll | 35,428,045 | 5,756.153702 |
| **Five chains** | | **113,652,290.519788** |

The rate is 1.205759517133, so the stake is **137,037,330.938 ETHFI**.

**The rows now read** as follows. The dates, the tolerance (1%) and the routes are unchanged. Each old value is kept in
its row's note.

| Reference | New value | Unit | Date |
|---|---|---|---|
| sethfi_vault_assets | 137334423.096 | ETHFI | 2026-10-13 |
| g6_sethfi_vault_ethfi | 137037330.938 | ETHFI | 2026-10-19 |
| g6_sethfi_shares | 113652290.52 | sETHFI | 2026-10-19 |

**Graded with Jake's live figures** (synthetic check through `references.check`):

| Reference | Ours | Reference | Gap | Status |
|---|---|---|---|---|
| sethfi_vault_assets | 136,543,513 | 137,334,423 | −0.58% | VERIFIED |
| g6_sethfi_vault_ethfi | 136,934,278 | 137,037,331 | −0.08% | VERIFIED |
| g6_sethfi_shares | 113,569,871 | 113,652,291 | −0.07% | VERIFIED |

The 10-13 gap is wider because our live row for that day comes from the backfill's day-start legs. The reference is a
16:22 read.

**The repo dump (as-of 2026-10-13) holds no L2 legs.** Its 10-13 rows are mainnet only (`chain:ethereum:sethfi:PARTIAL`,
from before the seam). Graded against a five-chain figure, that row would read BROKEN at −19.9%. That would be false,
because it measures something else, and it would trip `test_alignment`'s KNOWN_REFERENCE_BROKEN pin.

`references.REFERENCE_ROW_BASIS` closes this gap. For these three references only, a "last" route is graded only
against a row stored from the reference's own basis:

- `derived:sethfi_stake_five_chains_x_rate` for the two ETHFI rows;
- `derived:sethfi_shares_five_chains` for the shares.

Any other row reads **MISSING [D — ROUTE NOT FILLED] — NOT ON THE REFERENCE'S BASIS**. The text names the row's source
and says that `archive_backfill.py --run --project Ether.fi` moves the seam back.

Nothing is loosened:

- The live store's rows on the basis are graded at 1% as before.
- A MISSING References row is not a done_check blocker (only BROKEN rows and MISSING headline rows are). It is also not
  VERIFIED.

**Frozen cells.** None of Ether.fi's 392 baseline cells (`tests/fixtures/frozen_etherfi.json`) is a References row, so
nothing needs declaring. The References rows that move:

| Build | sethfi_vault_assets | The two g6 rows |
|---|---|---|
| Dump | VERIFIED (109,950,019 vs 109,950,000) → MISSING (not on the five-chain basis) | stay N/A BY DESIGN (dated after the dump's data) |
| Live | BROKEN → VERIFIED | BROKEN → VERIFIED |

---

## Decision 8. Uniswap: the circulating_supply · onchain_vs_coingecko answer renewed until 2027-03-31

An entry is appended to `REVIEW_ANSWERED`; the expired one stays on record. Its decided field reads "Jake 2026-12-02
(R41) (decision 8: renew, no flags since 2026-11-25)". The corrected wording:

- It drops the "re-check by 11-30".
- It states CoinGecko's real basis: the Timelock plus the Foundation wallet 11,564,112.20 plus the Aera vault
  2,698,414.40, which is 14,262,527 UNI (PR1B.4).
- It states that the check is like-for-like from 2026-11-02 at the unchanged 2% tolerance.
- It states that no row has been raised since 2026-11-25 (per Jake's R41 prompt).
- It tells the reader to re-read, not renew blind, if a row returns.

**Why 2027-03-31:** the same quarter as R40's standing answers.

## Decision 4. Aave: confirmed

- `CIRC_CHANGE_DECLARED_GAP["Aave"]["decided"]` changes from "proposed R40 (Jake to confirm)" to **"Jake 2026-12-02
  (R41)"**. Its clear-by stays 2027-03-01.
- `contracts["token"]["decided"]` = "Jake 2026-12-02 (R41): the verification of R40 item 7 confirmed".

No cell text changes: the decided field is not printed in the cell.

## Decision 5. OriginTrail tier budget: 360 s confirmed

The comment on `TIER_BUDGET_S["origintrail_chain"]` in `fetch/__init__.py` now reads "R41: 360 s CONFIRMED by Jake
2026-12-02 (decision 5) — his live run that day took 302 s". The value is unchanged.

## Decision 6. Solana: the Trillium issuance history (store write approved; Jake runs it)

**What the write fills.** I ran the same read keyless here on 2026-12-02 (`solana_issuance_history.py`'s own functions,
no store):

    epochs read 401 (702..1102), holes []
    days formed 399: 2025-10-28..2026-11-30, 25,982,160 SOL

- The current epoch is 1103. Epoch 1102 began 2026-12-01 06:25:59 UTC, so 2026-11-30 is fully covered.
- No day is missing inside the span.
- 89 of the 89 days in 2026-09-03..2026-11-30 are formed.
- The last days are about 57,400 to 57,800 SOL a day: 11-30 is 57,603.30.

`--write` stores only the days before the first stored `solana_rpc:EpochRewards.total_rewards/epoch_days` row, which is
2026-12-01 on Jake's store (R40). So it writes **2025-10-28..2026-11-30, 399 days**, and the Trillium leg and our leg
never share a day. On a later day the count shifts by the days the `--days` cutoff moves.

**Do the cells compute right after the write?** Yes, on the next build. Trillium to 11-30 plus our own reads from 12-01
cover the whole 90-day window, so (b) covers the quarter. The coverage guard blocks only where two legs differ by more
than 9 days. After `--write` and `python token_metrics.py --no-fetch` (or the next daily run):

- **Compute at once:** Dilution % of market cap, Net float pressure, Total dilution (tokens a year and % of float), and
  Leakage (ii).
- **Need the burn fill too:** Net holder yield also needs the holder-value leg, which is R40's burn fill (its own
  2026-12-08 text).

So the **2026-12-08 review date stays**. Only the wording changes. `COVERAGE_LEG_PENDING` on outflow_b_usd,
outflow_b_tokens, gross_issuance_tokens and gross_issuance_day_priced_usd now reads:

> BLOCKED, clears by 2026-12-08 (review date): (b) = gross_issuance_tokens, read by us from 2026-12-01 (EpochRewards);
> the days before are Trillium's per-epoch history (solana_issuance_history.py, R36), whose store write Jake approved
> 2026-12-02 (R41) — after it and the next build (b) holds the quarter and this computes

`FLOW_BLOCK_PENDING["Solana"]`'s issuance clause now reads "the Trillium history before it, write approved R41, by
2026-12-08". Its own date stays 2027-01-31 (P2P).

## Fix 12. OriginTrail "Revenue growth, selected period"

**Before (live):** "n/a: history, no clear-by date (latest 2026-12-01 < as-of)".

The cell is `reader._period_formula_cell`'s flow growth: revenue over the selected period (Summary B2, default 90D) up to
the last day held, ÷ the same number of days before it, − 1. Every day of both windows must be held. revenue_usd is
`fetch/origintrail.py`'s 30-day keyless read, and Base logs are served only about 31 days back, so no earlier day can be
read. It is stored 2026-11-02..2026-12-01 (per Jake's R41 prompt). Each daily run adds a day and rewrites its 30-day
window, so a missed run is healed within 30 days.

Two full 90-day periods are 180 days: 2026-11-02 + 179 = 2027-04-30, which the 2027-05-01 run reads.

**After:** the code stays n/a, from the formula. The comment now carries `PERIOD_GROWTH_PENDING[("OriginTrail",
"revenue_usd")]`:

> history too short — BLOCKED, clears by 2027-05-01 (review date): OriginTrail's revenue_usd is stored from 2026-11-02 ...
> two full 90-day periods (the default selected period) are held on 2027-04-30, the 2027-05-01 run

done_check classifies it as (True, blocked, clears by 2027-05-01): allowed. rule3 does not flag it. The hook is keyed,
and no other project has an entry.

**Is a zero a real zero?** I ran OriginTrail's own read path here, `OriginTrailChain().run(window=30)`, at 2026-12-02
18:04 UTC. It was keyless: Base through publicnode within its ~31-day horizon, Gnosis through rpc.gnosischain.com. It
captured each chain's day totals. Results:

- The run took 161 s. Every series was stored for 30 days, 2026-11-02..2026-12-01.
- The scans ran to the chain heads at 2026-12-02 18:04 (Base blocks 53,394,127..65,221,502; Gnosis
  46,800,000..49,584,682).
- Every day matches R40's separate 12-02 read to every digit (max |diff| 0).

| Series | 30-day sum | Exact-zero days |
|---|---|---|
| trac_publish_fees_tokens | 5.334197 TRAC (all Base; Gnosis 0) | 11-15, 11-16, 11-18, 11-21, 11-25, 11-27, 11-28, 11-29, 11-30, 12-01 |
| fees_usd | $1.701252 | the same 10 days |
| revenue_usd | $1.701252 | the same 10 days |
| trac_staker_rewards_tokens | 360,328.398741 TRAC, one day only: 2026-11-05 (Gnosis 265,284.09 + Base 95,044.31) | the other 29 days |

**The zero days are real.**

- No fee event (TokensAddedToEpochRange outside PCA settlements) and no RewardsClaimed was logged on those days.
- The adapter cannot write a 0 for a failed read: a failed chunk raises, and the chains are "both or nothing".
- Two independent reads agree to every digit.

**2026-12-01 was complete when Jake read it.** His run log stamps the tier at 2026-12-02 09:14 UTC, so the day had ended
9 hours earlier. The adapter's window ends at yesterday (`end = today − 1`) and scans to the head, so 12-01 was read in
full. Its zeros are a run of no-publish days from 11-27, not a partial day.

Fees are tiny: about 0.18 TRAC a day, from Base publishes only, with none on Gnosis in the window.

---

## Clear-by dates (all REVIEW dates)

| Date | Cell(s) | Why |
|---|---|---|
| 2026-12-08 | Solana (b)-leg cells: Net holder yield, Dilution % mcap, Net float pressure, Total dilution (tokens, %), Leakage (ii) | unchanged from R40. The approved write plus the next build give (b) the full quarter at once. One week for Jake to run it |
| 2027-01-31 | Solana A1 key / rank (FLOW_BLOCK_PENDING) | unchanged (P2P, Allium) |
| 2027-03-01 | Aave net supply change | unchanged, now decided by Jake (R41) |
| 2027-05-01 | OriginTrail Revenue growth, selected period | 180 days stored from 2026-11-02 complete on 2027-04-30, read by the 05-01 run |

`until` 2027-03-31 for Uniswap's review answer (not a clear-by).

## Laptop (PowerShell, repo folder, on the merged commit)

**1. Solana: a read-only check, then the approved write.**

    python -c "import sqlite3; c=sqlite3.connect('file:metrics.db?mode=ro', uri=True); [print(r) for r in c.execute('SELECT source, MIN(date), MAX(date), COUNT(*) FROM metrics WHERE project=? AND metric=? GROUP BY source', ('Solana','gross_issuance_tokens'))]"

Expect one row: `('solana_rpc:EpochRewards.total_rewards/epoch_days', '2026-12-01', '2026-12-0x', n)`. If that source
reads differently or there are no rows, **stop and paste back**: the write's cut-off looks for exactly that source.

    python solana_issuance_history.py --days 400
    python solana_issuance_history.py --days 400 --write
    python token_metrics.py --no-fetch

- The first prints `epochs read 401 (702..1102 or later), holes []` and `days formed ~399: 2025-10-2x..2026-11-30 or
  later, ~26.0M SOL`.
- The second prints the same two lines, then `stored ~399 day(s) before 2026-12-01`.
- **Paste back** all three lines. Then paste back the Solana section of
  `python done_check.py --verbose | Out-File -Encoding utf8 logs\r41_done.txt`.

**2. Ether.fi references (read-only, after the rebuild).**

    Select-String -Path .\coverage_audit.csv -Pattern 'sethfi_vault_assets|g6_sethfi'

Expect three VERIFIED lines, with gaps of about −0.6%, −0.1% and −0.1%. If a line reads MISSING "NOT ON THE REFERENCE'S
BASIS", that day's row is from before the seam: paste it back.

## Freeze blockers (Aave, Pyth, Solana, OriginTrail)

- **Aave:** none from this lane. Decision 4 changes a decided field only.
- **Pyth:** none from this lane. It is not touched.
- **Solana:**
  - The (b) cells and the burn cells stay BLOCKED (dated 2026-12-08) until Jake's write, the burn fill and a rebuild.
    The 6 STALE holder-value notes clear only with the burn fill.
  - If either has not landed by 12-08, the dates lapse and become blockers.
  - The A1 key / rank waits on P2P (2027-01-31).
- **OriginTrail:**
  - Revenue growth is dated (2027-05-01). It stays n/a until then and is allowed.
  - Day-to-day values are deterministic (two reads identical).
  - Its window depends on publicnode's ~31-day Base horizon; if that shrinks, the run fails loudly (R40).
- **Ether.fi (frozen):** the dump's sethfi_vault_assets References row moves VERIFIED → MISSING. It is not a fixture
  cell, not a done_check blocker and not a test_alignment pin.

## The one scratch build (r8build.py, all repo dumps, as-of 2026-10-13)

- **Freeze compare:** all 14 frozen projects read 0 undeclared. Ether.fi has 390 cells, Near 632 and Ethereum 614.
- **done_check:** identical to R40's dump build (r40z) line for line: 6 READY and 25 NOT READY. Solana, OriginTrail,
  Aave and Pyth are READY; Ether.fi's line is unchanged.
- **Coverage References:**
  - sethfi_vault_assets reads MISSING "NOT ON THE REFERENCE'S BASIS (… chain:ethereum:sethfi:PARTIAL …)".
  - The two g6 rows read N/A BY DESIGN.
  - No new BROKEN row.

## Could not do

- Read Jake's store: the live figures above are per his R41 prompt.
- The Solana write is Jake's to run. The (b) cells compute only after it and a rebuild.
