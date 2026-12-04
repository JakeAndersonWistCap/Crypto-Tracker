# R42e lane GF — gate fixes on a0b7760

The full gate on a0b7760 failed 11 tests. Worked on 9d01a8e (claude/post-freeze head). Nine follow approved changes and
are pins. One is a real defect, fixed in code. One is a real defect whose fix moves frozen cells: STOPPED, not
committed (item 2, section 3). No config change, so no config block.

## The short answer

- **Most failures come from Jake's live Plume re-dumps.** The dump is `asof_exempt`. It runs to 2026-12-04 and starts
  2025-10-30. The other dumps stop at 2026-10-13. The pins were written on the old 2026-10-13 Plume dump.
- **Real defect 1: two verdicts on one cell.** Plume's SUBSIDY COVER read LIVE-UNVERIFIED on Coverage while the
  Credibility tab judged it CHECK (inputs). The evidence ladder (`coverage_audit.mark_evidence`) ran after the
  one-verdict rule and lifted the CHECK. Fixed: a Credibility CHECK now stands over the ladder.
- **Real defect 2, STOPPED: the free float row does not add up.** CP shows Plume's circulating supply of 2026-12-04
  (7,030,374,396). Beside it is a free float formed only to the build's as-of, 2026-10-13 (6,471,180,752). The fix
  that makes the row add up moves 43 frozen cells (Solana 17, World Mobile 26). It was reverted. Test 2 still fails.
  Jake decides (section 3).
- **NEAR's fee label does not leak.** Each Fees Q0 cell takes the label of its own row's project. On the built Master
  the labels are Ethereum, Near, Plume, Chainlink, World Mobile, Pendle and Ether.fi, each on its own row.

## 1. The eleven

| # | Test | Cause | Class | Change |
|---|---|---|---|---|
| 1 | test_pr1_status::test_s6_on_the_built_file_coverage_and_credibility_agree | Plume CP SUBSIDY COVER is 0.0707 on the re-dump. Credibility gives CHECK (inputs), because `in_price_onchain` is CHECK (no reference). `one_verdict` moved the Coverage row to CHECK. Then `mark_evidence` reset it to LIVE-UNVERIFIED from the ladder step on `revenue_usd`, the numerator from R42b `SUBSIDY_REVENUE_METRIC`. | b | `coverage_audit.py`: `one_verdict` records every cell the Credibility tab judges CHECK. `mark_evidence` keeps CHECK on those cells and puts the ladder step in the reason. Only Plume's cell changes status. The test passed for every other cell, so no other cell had both verdicts. |
| 2 | test_r20_float::test_the_series_holds_what_the_tabs_show_and_its_components_add_up | CP circulating reads the latest row (2026-12-04), as every "now" cell does. `free_float.views` forms the float to the as-of only (2026-10-13). So circulating minus the components is not the float: 6,895,412,981 against 6,471,180,752. | b, STOPPED | None committed. See section 3. |
| 3 | test_round_p2e2::test_quarters_the_key_cannot_form_read_its_code_and_reason_never_zero | The re-dump's P2P leg runs on the organic window from 2026-04-01 (R42c `FROZEN_REVISABLE["Plume"]`). The comment now reads "held from 2026-04-30" (was 2026-05-01). The series runs to 2026-12-03, so the quarter ending 180 days back (2026-06-06) is held and wants two years of history. Only the oldest quarter wants the quarter's end. | a | Pin: "held from 2026-04-30". Two years of history for `i < 3` (was `i < 2`). |
| 4 | test_final_round::test_plume_circulating_live_and_cached_reads_are_one_measuring_point | The re-dump's own cached first-party rows run to 2026-12-04, at 7,030,374,396 since 2026-11-21. They are later than the rows the test adds at 2026-10-10..12. "now" is the latest row, as for the frozen exempt dumps. The verdict is PASS and ours equals the reference. | a | Pin: ours equals the payload's latest first-party value and the reference (was 6,606,142,167). |
| 5 | test_overnight_ab5f2a9::test_business_and_market_share_are_na_with_the_reason_where_unsourced | The re-dump holds the weekly RWA turn's `market_share_pct` from 2025-10-30. The share is measured: 0.000157, the 90-day mean. | a | Pin: a positive number equal to Data `Plume|market_share_pct` Q0, as Aerodrome's (was "n/a — Data: no rows stored"). The basis assertion is unchanged. |
| 6 | test_phase2::test_cp_plume_has_no_measured_outflow_and_says_why | The re-dump holds outflow legs (a), (b) and (c): `emissions_claimed_tokens`, `merkl_campaigns_plume_tokens` and `plume_airdrop_claims_tokens`. The old dump held none. TOTAL DILUTION is measured, about 0.37. That agrees with circulating rising by about 212M PLUME a month on a 7.0bn base. | a | Pin: the three legs are in the dump and the cell is a positive number. "Pre-minted" is unchanged. |
| 7 | test_r13_uniswap::test_declared_uniswap_only_and_nothing_is_capped_or_loosened | R42b lane PL's `S13_SAME_DAYS["Plume"]` adds Plume to `revenue_usd_s13d.only_projects`. Nothing is capped. `S13_SHARE_BASIS` is still Uniswap's alone. | a | Pin: `(Uniswap, Ether.fi, Plume)`. |
| 8 | test_round_g::test_g2_2_fdv_reaches_five_quarters_on_the_same_quantity[Plume] | The test counted quarters back from 2026-10-13. Plume's rows after that date were counted as quarter "-1", which gave 2 for CoinGecko. The re-dump's history starts 2025-10-30, which is 4 quarters back from 10-13. | a | Pin: count back from each dump's own as-of (10-13 for the vintage dumps, 12-04 for Plume), quarters 0..4. Plume gives 1 and 5 again. The other three parameters are unchanged. |
| 9 | test_round_g12::test_b2_world_mobile_fees_reach_the_cell_master_references | R42c lane FR added `MASTER_FEES_OVERRIDE["Near"]` = (fees_total_usd, "gas + NEAR Intents"). `fmt_fn` is keyed on the row's own project. No leak: on the build, each of the 7 labels sits on its own project's row. | a | Pin: Near's label is its own; the project without a label is now Fluid. |
| 10 | test_round_g7::test_10_plume_fees_slug_is_plume_mainnet_stored_as_a_cross_check | R42b lane PL's `plume-vaults` component slugs are read on the same adapter. | a | Pin: the three vault metrics and calls. The plume-mainnet call and "not called" ×2 are unchanged. |
| 11 | test_round_p2a::test_d8_the_fixture_builds_queue_rows_are_answered_with_their_own_numbers | The test skipped every row of an `asof_exempt` dump. Plume's re-dump is exempt, so its 2026-10-13 run row (volume_usd, change_threshold) was lost. | a | Pin: an exempt dump still sets no "last run", but its rows of that run are read. Plume's row is answered again. |

## 2. Checks

- All 11 (14 with parametrize) and the whole `tests/test_r20_float.py`, run together on 2 workers with the float fix
  in: all passed. The float fix was then reverted. The final run of the 11 without it is in section 5.
- `ruff check --select F,E9`: 79, unchanged.

## 3. Item 2: the fix moves frozen cells — STOPPED

**The defect.** The fixture build's as-of is 2026-10-13. An `asof_exempt` dump runs later (Plume and OriginTrail to
2026-12-04; Aave, Pyth and World Mobile to 12-02; Solana to 12-03). A "now" cell reads the series' latest row, even
when that row is after the as-of. `free_float.views` forms the float only to the as-of
(`days = pd.date_range(first, asof)`). So on Plume's CP row, circulating is 2026-12-04's and the float is 2026-10-13's.

**The fix tried.** Form the float to `max(as-of, circulating's last day)`. On a live store the as-of is the run's day,
so nothing changes there. On the fixture build, Plume's float becomes 6,913,493,870. That is 7,030,374,396 minus
116,880,526 staked on 2026-12-04. The row adds up, and the 11 tests and `test_r20_float.py` pass.

**Why it was stopped.** `project_freeze.py --compare all` with the fix: 16 projects 0, **Solana 17** and **World
Mobile 26** undeclared moves. Their float was n/a at the as-of, because a component ("locked_tokens … last read
2026-12-02, not within its limit on 2026-10-13") is read only after it. Formed to circulating's last day, it forms:

- World Mobile: FREE FLOAT 727,970,156, staked 114,885,419, held buyback 9,019,207, net float pressure −0.0397, total
  dilution % of float 0.0397, the reader's float, Summary and Comparison cells. Confidence goes 0.571 to 0.545.
- Solana: staked 380,022,739, net float pressure −0.1017, total dilution % of float 0.1032, burns on float 0.0014, the
  reader's A1 float 212,868,162. Confidence goes 0.600 to 0.538.

**Jake's choice.**

1. Take the fix and declare the 43 moves (`FROZEN_MOVES`). The float then reads on the same day as circulating for every
   exempt dump. World Mobile and Solana gain a float that was n/a on the fixture.
2. Narrow it: carry the float past the as-of only where it already forms on the as-of. That would move Plume and
   OriginTrail and no frozen cell. It is not built and not run against the freeze. It is a narrower rule than the
   defect.
3. Or take the other side: "now" cells of an exempt dump stop at the build's as-of. That moves many frozen cells on
   all four frozen exempt dumps.

Until then `test_r20_float::test_the_series_holds_what_the_tabs_show_and_its_components_add_up` fails on Plume.

## 4. Not done

- The full gate and the measuring-point guard were not run. The guard compares presence, not values. The Coverage
  change adds or removes no cell.
- Plume's SUBSIDY COVER is CHECK because `in_price_onchain` has no reference on the dump: no completed day on which
  both `price_usd` and `price_usd_onchain` hold a 00:00 point. That is a data question for Plume's on-chain price read,
  not this lane's.

## 5. The committed state

- The 11 (14 with parametrize), run together on 2 workers: 13 passed and 1 failed. The failure is item 2,
  `test_r20_float::test_the_series_holds_what_the_tabs_show_and_its_components_add_up`, which was stopped.
- `python project_freeze.py --compare all`: all 18 frozen projects read 0 undeclared moves.
- Code: `coverage_audit.py` (item 1). Tests: the nine pins above. No config, fixture, baseline or allowlist change.
