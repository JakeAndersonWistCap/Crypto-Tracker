# R42c lane PH — Plume: the deposits history

Read 2026-12-04, keyless, user agent `token-metrics-check/1.0`. Plume is not frozen by this lane.

## The short answer

- **The reader is built.** It reads Plume's own `/v1/vaults/tvl-history` into `vault_deposits_usd`. It is one pass of `archive_backfill.py`. The laptop line is `python archive_backfill.py --run --project Plume --deposits-only`.
- **It is the same measuring point as the daily snapshot.** On the live day the history's sum equals `stats.totalTvl` to the cent. The pass checks this on every read and writes nothing if the two differ by more than 0.5%. No handover is needed.
- **The unit of demand now has rows on and before 2026-10-13.** The value on 2026-10-13 is $190,800,550.30. R42b saw the same figure.
- **The stored series starts 2025-05-14.** Before that day the vaults held under $10M. That is below the metric's declared floor. Those 147 days are not stored, and the bound is not loosened.
- **No frozen project moves.** All 18 read 0 undeclared moves. None of their 8,525 cells differs from the build at head.
- **Five Plume cells move.** BUSINESS 1 and the unit of demand go from n/a to $190,800,550. The other three are revenue per unit of demand, the BUSINESS 1 trend and the source note.
- **The done-check loses one Plume blocker.** BUSINESS 1 is no longer MISSING. Thirteen blockers are left. None of them is about deposits.

## 1. The endpoint

`GET https://api.nest.credit/v1/vaults/tvl-history?startDate=<unix>&endDate=<unix>`

- **Robots.** `api.nest.credit/robots.txt` answers 404, so nothing is disallowed (RFC 9309). The pass asks the pipeline's robots reader (`fetch/scrape._robots_for`) on every run, for its own user agent. No environment switch skips that check.
- **Parameters.** Both are required and are unix seconds. An ISO date answers HTTP 400 ("expected number, received NaN"). Both ends are inclusive. A three-day window answers the same values as the full read.
- **Shape.** `{"data": [{"vaultAddress": "0x…", "history": [{"day": <unix midnight UTC>, "tvl": <US dollars>}, …newest first]}, …]}`. It is per vault, so the pass sums the vaults for each day.
- **Vault set.** There are 15 vaults, the active set. `?status=all` answers 43, which adds closed and partner vaults. It is not used, just as R42b does not use it for `stats`.
- **Chains.** These are the same vaults as `stats.totalTvl`, which covers every chain their shares are issued on. The proof is in section 2.
- **Granularity and range.** Daily UTC days from 2024-12-18 (one vault, $0) to today. Today's figure is live and moves during the day. No vault has a missing day inside its own span. Some days hold a real $0 tvl for a vault, and a $0 is summed as $0.

| Day | Σ tvl | Vaults |
|---|---|---|
| 2024-12-18 | $0 | 1 |
| 2025-05-14 | $12,054,414 | first day at or above the $10M floor |
| 2025-09-08 | $46,810,544 | |
| 2026-10-12 | $190,823,211 | 14 |
| **2026-10-13** | **$190,800,550.30** | 14 |
| 2026-12-02 | $214,185,596.33 | 15 |
| 2026-12-03 | $217,064,420.75 | 15 |
| 2026-12-04 (live) | $236,975,003.97 | 15 |

## 2. The overlap check: the same quantity as the snapshot

| Check | History Σ | `stats` totalTvl | Apart |
|---|---|---|---|
| 2026-12-04, live day, first read | 236,975,003.97 | 236,975,003.96568692 | 0.0000% |
| 2026-12-04, the pass in a scratch store | 236,990,035.97 | 236,975,003.97 | 0.0063%. The API ticked between the two GETs. |
| 2026-12-04, the pass run through `archive_backfill.py` | 236,990,035.97 | 236,990,035.97 | 0.0000% |
| 2026-12-03, R42b's snapshot read during that day | 217,064,420.75 (the day's close) | 216,857,760.61 | 0.095%. That is movement within the day. |

So `stats.totalTvl` is the sum of the same 15 vaults' current tvl. A history row is that same sum at the close of a past day.

**The stated tolerance.** 0.5% on the live day (`config.PLUME_DEPOSITS_HISTORY["same_set_tolerance_pct"]`), for two GETs a few seconds apart. One vault more or less moves the total by far more than that. A stored snapshot day that the history also covers is printed as an `overlap` line. It is never rewritten.

**One caveat, stated on the cell.** The history is the current active set back in time. A vault closed since then is not in it. On a past day the history can therefore read below what `stats` answered that day. The source note of BUSINESS 1 (`METRICS["vault_deposits_usd"]["source_kind"]`) says so. This is not a different measuring point. `stats` drops a closed vault the same way the day it closes.

## 3. What is wired

| Piece | Where | What it does |
|---|---|---|
| The reader | `fetch/nest_history.py` (new, about 200 lines) | One GET of the history and one of `stats`. It sums per UTC day and proves the vault set on the live day. Then it writes the days the store does not hold. |
| The pass | `archive_backfill.py` | Plan mode prints what is owed. `--run` runs the pass first; it needs no archive endpoint and no budget. The new `--deposits-only` flag stops after this pass, so no other Plume archive series is read. Without the flag, a Plume run would also archive-read `total_supply_protocol`. |
| Config | One block at the end of `config.py`, "ROUND 42c — LANE PH (Plume deposit history)" | `PLUME_DEPOSITS_HISTORY` holds the URLs, the snapshot's source, the first day, the tolerance and the user agent. It updates the source note and `SOURCE_REGISTER["api.nest.credit"]`, and adds `FROZEN_REVISABLE["Plume"]` and the `R42C_PLUME` record. |
| sources.yaml | Two comment lines | They say the history is now read. The entry itself is unchanged. |
| Test | `tests/test_r42c_plume_deposits.py`, 2 tests | Vaults are summed per day. A day with a hole is not written. The live day is not written. A day under the floor is not written. A snapshot row is never overwritten. A different vault set from `stats` writes nothing. |

**The rules the reader keeps:**

- **Source and measuring point.** The source string is `scrape:api.nest.credit:archive`. That is the snapshot's own source plus the registered `archive` marker, so `fetch.base._measuring_point` reads the same point as the snapshot.
- **Bounds.** The value is checked against `config.sanity_bounds` (1e7 to 5e10). Each day is also checked with `fetch.archive.neighbours_agree` and `breaks_handover_order`, as the OriginTrail pass does.
- **Never a guess.** A day the endpoint does not answer is not stored. Neither is a day on which any vault inside its span has no number. Nothing is stored as 0 for missing, and no value is carried forward.
- **Never an overwrite.** Rows are written with `fetch.archive._write_new`, so a key that already holds a row keeps it. A re-run writes nothing new.

**The first live read into an empty scratch store:** 569 rows over 2025-05-14..2026-12-03, all with source `scrape:api.nest.credit:archive`. The 147 days from 2024-12-18 to 2025-05-13 are NOT WRITTEN because they are outside the bound. A second run wrote 0 rows.

## 4. Jake's other R42c answers on Plume: verified as built, nothing changed

- **"Protocol revenue 0" is the vault leg only.** `REVENUE_SPLIT["Plume"]["revenue"]` is `revenue_usd`, the chain's gas, and the vault leg is "0 until a Plume take rate is sourced". The holder revenue of 0 is unchanged.
- **The TVL column.** `tvl_usd` is still DefiLlama's "Plume Mainnet" chain TVL, and its label says it is not the vaults. `BUSINESS_SLOTS["Plume"]` is (`vault_deposits_usd`, `rwa_defillama_usd`, `tx_count`). No handover is declared for either series.
- **Fees.** `FEES_TOTAL["Plume"]` = (`fees_usd`, `vault_fees_usd`). `MASTER_FEES_OVERRIDE` is `fees_total_usd`, labelled "gas + vault yield to depositors", and `METRIC_ALIASES` maps (Plume, `fees_usd`) to `fees_total_usd`. So Fees ÷ FDV and the Fees Δ columns read the total.
- **FROZEN_REVISABLE["Plume"].** The entry is added exactly as proposed in `docs/r42b_lane_pl.md` section 7: eight cells, until 2027-05-31. Plume is **not** in `FROZEN_PROJECTS` (18 entries, unchanged), so the entry is inert until the freeze.
- **The slot and Plume's cut.** Unchanged. The open question to Plume stays in `OPEN_QUESTIONS`.

## 5. The scratch builds, as of 2026-10-13

The fifteen dumps were loaded into scratch stores and built as `project_freeze._build` builds them. The history rows were written by the reader itself from the payload read on 2026-12-04, so the source strings are exact.

There were three builds:

1. **Head:** the dumps only.
2. **After, cut at the as-of day:** the history rows to 2026-10-13. This is what a store holding the history reads on that day.
3. **After, all rows:** the history rows to 2026-12-03, which is what the re-dump will carry. See section 7, item 1.

### Plume cells that move, head against build 2

| Cell | Head | After |
|---|---|---|
| audit CP: BUSINESS 1 — core usage | n/a — Data: no rows stored | **190,800,550** |
| audit CP: Business 1 — series, unit, source | "… NO HISTORY wired — a daily snapshot from the first read" | "… a daily snapshot; the days before the first snapshot from the same API's /v1/vaults/tvl-history …" |
| audit CP: Trend — cp_business_1 | – · 4Q n/a · QoQ n/a | ▲ · +1971%/yr (4Q) · 3/4 improved · QoQ +57.0% |
| reader Business: Unit of demand, value | n/a | **190,800,550** |
| reader Business: Revenue per unit of demand | n/a | 0.000133364259 |

These are R42b's demonstration figures, now from real rows. The four-quarter trend is large because the vaults held about $12M in May 2025. No other Plume cell moves (5 of 339).

### Frozen projects

| Build | Undeclared moves (`project_freeze.undeclared`) | Frozen cells that differ from head (`project_freeze.cells`) |
|---|---|---|
| Head | 0 of 18 | — |
| Build 2 | 0 of 18 | 0 of 8,525 |
| Build 3 | 0 of 18 | 0 of 8,525 |

## 6. The done-check, and what still blocks a Plume freeze

`done_check.py --verbose` was run on each build's two workbooks. The total is 3 READY, 27 NOT READY, 1 PARKED in all three builds.

**Build 2 against head:** the only change is that `[MISSING] audit CP: BUSINESS 1 — vault_deposits_usd` is gone.

Plume's blockers left on build 2:

1. **Four CP headlines are MISSING:** SUBSIDY COVER, NET HOLDER YIELD, NET FLOAT PRESSURE and MARKET SHARE. The outflow (a) and (b) inputs are not formed on the dump: `emissions_claimed_tokens` and `merkl_campaigns_plume_tokens` hold no rows, and `market_share_pct` holds none either.
2. **Seven cells are blocked with no clear-by date:**
   - Summary: Dilution % of market cap, Total dilution % of float, Total dilution tokens a year.
   - Comparison: Dilution % of market cap, Total dilution % of float, Subsidy cover, Leakage (ii).
3. **Comparison: Fees ÷ FDV is blocked.** The cause is "no rows stored for vault_fees_usd". The committed Plume dump predates PL2, and the PL6 re-dump clears it.
4. **Staking yield minus T-bill reads n/a with no allowed reason.** `tbill_3m_yield` holds no rows on the dump.
5. **The Archetype key reads "history filling", forming 2027-05-01.** It is grey, not counted and not a blocker. `FROZEN_REVISABLE["Plume"]` covers it once Plume is frozen.

On the live store after PL2 and PH1 the list may be shorter. The real list is PL5's output, re-run after PH1.

## 7. Open issues

1. **A dump that reaches past its as-of day changes what the build reads.**
   - **What build 3 showed.** With the history rows to 2026-12-03 in the store, the as-of-2026-10-13 build reads BUSINESS 1 as $217,064,421 (2026-12-03's value), not $190,800,550. That build also adds one done-check blocker: `[BROKEN] References: g6_total_staked_diamond — ours 134,961,415 vs reference 128,200,000 PLUME (2026-10-19)`.
   - **Why the reference appears.** `references.check` judges a reference once any of the project's series reaches its date, and `vault_deposits_usd` now reaches past 2026-10-19. Plume's staked figure on the dump is still the 2026-10-13 read, so a 10-19 reference is held against a six-day-old stock.
   - **What PH3 will do.** The PH3 dump (exempt, read 2026-12-04) carries every series to 12-04. So the Plume cells built from it will read the dump day's values, and the reference will be judged against the dump's own staked figure. The R42b PL6 dump already does this for the vault fees.
   - **What needs a decision.** This is how exempt dumps build today. It is not caused by this lane. It needs a decision before Plume's baseline is written: which day the baseline should show for Plume, and whether the g6 reference then passes on the re-dumped staked figure.
2. **The history is the current vault set.** A vault closed in the past is missing from its past days (section 2). Only `?status=all` would show what was lost. That parameter mixes in partner vaults, so it is not used.
3. **The plan always lists 147 days "to read".** These are the days under the floor. They are printed as NOT WRITTEN on every run, by design. The floor is not loosened.
4. **Plume's own cut is still unanswered** (R42b).
5. **The terms of api.nest.credit are still not read** (`SOURCE_REGISTER`).

## 8. Laptop lines

PH1 to PH3 are appended inside the one PowerShell block of `docs/r42_laptop_block.md`, after PL6. Their expected output is listed after the R42b bullets.

- **PH1.** The pass. If PL2 and PH1 both run on 2026-12-04, it writes 569 rows (2025-05-14..2026-12-03).
- **PH2.** A read-only check. It shows 570 rows, two sources, and $190,800,550.30 on 2026-10-13.
- **PH3.** The second re-dump of Plume, with the exemption, the check, then commit and push.

## 9. Tests and checks run

- `tests/test_r42c_plume_deposits.py`, `tests/test_r15_daily_run.py`, `tests/test_disk_guard.py` and `tests/test_r42_origintrail_stake.py`, two workers: 41 passed. `tests/test_round_g4.py::test_g4_6_seed_runs_report_and_add_their_alchemy_usage`, which checks `archive_backfill.py`'s text: passed. No pin tripped.
- `archive_backfill.py --project Plume`, in plan mode and with `--deposits-only`, and `--run --project Plume --deposits-only` against a scratch store. It writes nothing on a second run.
- Three scratch builds and three done-checks (sections 5 and 6). The scratch stores were deleted afterwards.
- Not run: the full gate (as instructed), the measuring-point guard and `generate_metrics_doc.py`. `METRICS.md` was already stale at head (R42b).
