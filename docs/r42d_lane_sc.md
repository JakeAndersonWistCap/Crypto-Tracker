# R42d lane SC — Plume: why the guard loses SUBSIDY COVER

Read 2026-12-04 at f5aa653. Plume is not frozen. No code, config, test, fixture or baseline was changed by this lane. This file is the only change.

## The short answer

- **The 52.0546 was never data.** It is a guard probe divided by a guard probe. Both the numerator and the denominator were one week of placeholder rows. This is case (a), the same as the six BASIS lines in decision 4.
- **The cell is lost for a second reason, also in the guard.** The guard probes `fees_usd` and `revenue_usd` for Plume. Neither is stored. The build forms both from stored rows. The probe rows stop it from forming them. This is case (d).
- **Since the live re-dump the probe week sits outside the window.** `probe_rows` dates it from the dump's own as-of, 2026-12-04. The build's as-of is 2026-10-13. So revenue covers 0 days and (b) covers 90. The cell reads BLOCKED for unequal coverage.
- **The R42b and R42c wiring is not the cause.** The numerator hook works. Case (c) is ruled out.
- **On Jake's store the cell forms.** At as-of 2026-12-04 it reads 0.1010. At as-of 2026-10-13 on the same rows it reads 0.0707.
- **What it needs is a guard change, and that needs Jake.** No fill, no clear-by and no new read is needed. The real series already hold every day.

## 1. What the cell reads now

Scoped builds of Plume, `build_workbook.build_workbook(only=["Plume"])` on `tests/real_dump.to_store` of `fixtures/real_plume.json`, with the guard's own `probe_rows`. Scratch only.

The guard-like build at as-of 2026-10-13 reads, on CP Comparability AX5:

> BLOCKED — unequal coverage: revenue (revenue_usd, q0) covers 0 days of a 90-day window; outflow b (outflow_b_usd, q0) covers 90 days of a 90-day window

The inputs in that build:

| Series | Rows | Q0 days (2026-07-15, 2026-10-13] | Q0 sum | Source |
|---|---|---|---|---|
| `revenue_usd` (the numerator, `SUBSIDY_REVENUE_METRIC["Plume"]`) | 7, dated 2026-11-27..12-03 | 0 | 0 | `probe:revenue_usd` |
| `fees_usd` | 7, dated 2026-11-27..12-03 | 0 | 0 | `probe:fees_usd` |
| `fees_native_tokens` | 400 | 90 | 447,236 PLUME | `blockscout_stats:txnsFee` |
| `merkl_campaigns_plume_tokens` | 400 | 90 | 6,677,460 PLUME | `merkl_campaigns:allocated` |
| `outflow_b_usd` (the denominator) | 398 | 90 | $89,143.89 | `derived:outflow_b[merkl_campaigns_plume_tokens]*price` |

The full guard build (`measuring_guard.build`, all 20 dumps) reads the same text. Compared with the baseline, this is its only violation.

## 2. Why the baseline read 52.0546

The baseline was built on the 2026-10-13 dump (the parent of 29b4c63). That dump held no Merkl series, no `fees_usd` and no `revenue_usd`. The guard gave all three one week of probe rows, value 1, dated 2026-10-06..10-12. Those days are inside the 2026-10-13 window.

- Numerator: `revenue_usd` = $1 a day for 7 days.
- Denominator: `outflow_b_usd` = 1 PLUME a day x that day's price, for the same 7 days.
- 7 ÷ (sum of the seven prices) = **52.05459100960823**. That is the baseline to every digit.

A rebuild of the old dump at head gives the same 52.05459100960822. The baseline itself says so too. Its bases read `Plume|revenue_usd: probe:revenue_usd` and `Plume|fees_usd: probe:fees_usd`. Its probed list for Plume still names `fees_usd` and `revenue_usd`. Decision 4 turned `merkl_campaigns_plume_tokens` from probe to real. It did not touch these two.

So the value was never data. It is case (a).

## 3. Why it reads no value now

Two things changed with the live re-dump.

1. **The denominator became real.** The re-dump holds 400 days of Merkl. The guard no longer probes it. (b) now covers all 90 days.
2. **The numerator stayed a probe, and the probe moved out of the window.** The re-dump is `asof_exempt` with as-of 2026-12-04. `measuring_guard.probe_rows` dates the probe week from the dump's as-of, not the build's. So the week is 2026-11-27..12-03. The build is at 2026-10-13. Revenue covers 0 days.

The probe also hides real data. Plume does not store `fees_usd` or `revenue_usd`. The build forms both.

- `_native_fee_usd_views` makes `fees_usd` = `fees_native_tokens` x that day's price (`fees_usd_from_native`). It steps aside when `fees_usd` already holds a row from another source. A probe row is such a row.
- `_revenue_from_fees_views` makes `revenue_usd` = `fees_usd` (`REVENUE_FROM_FEES`, G9 N). It steps aside when `revenue_usd` already holds a row. The probe is such a row.

`probe_rows` skips only metrics the dump holds and `view_only` metrics. These two are neither, so it probes them.

So this is case (d): a guard artefact. It is not case (b). No real series was lost or retired, and the 400-day window is not the cause. Every real input covers the whole 2026-10-13 window.

Fixing the probe date alone would not bring the cell back. The probe week would sit on 2026-10-06..10-12. Revenue would cover 7 days against 90 for (b), and the cell would still read BLOCKED.

## 4. The wiring (case c) is not the cause

R42b set `SUBSIDY_REVENUE_METRIC["Plume"] = "revenue_usd"`. Without it the numerator would be `fees_usd`, which R42b aliases to the gas + vault line. The hook keeps the numerator on the gas. It works. In the build without the two probes the numerator is `derived:revenue_from_fees[fees_usd ...]` on 90 days, $6,298.78. That is the gas.

Before R42b the numerator was `fees_usd`. That was a probe as well. So the hook changed nothing in the guard. R42c's deposit history (`vault_deposits_usd`) does not feed this cell.

## 5. The live-store answer

Built on the re-dump with no probes, the way Jake's store holds it:

| As-of | Revenue (gas), Q0 | (b) Merkl $, Q0 | Covered days | SUBSIDY COVER |
|---|---|---|---|---|
| 2026-12-04 (Jake's store) | $6,808.70 | $67,439.10 | 89 and 89 | **0.1010** |
| 2026-10-13 (the guard's as-of), probes for `fees_usd` and `revenue_usd` left out | $6,298.78 | $89,143.89 | 90 and 90 | **0.0707** |

So on Jake's store the cell forms. Plume's gas covers about a tenth of what Merkl pays to Plume lenders. The guard's 52.05 said revenue was 52 times the incentives. That was the probe.

The 89 days at 2026-12-04 are because the explorer's last day is 2026-12-03. The coverage guard allows that.

## 6. What it needs to form at the 2026-10-13 build

**A guard change, decided by Jake.** Nothing else is missing.

- **Not a fill.** Every real input already holds all 90 days in the fixture.
- **Not a clear-by.** Nothing is pending. The (b) series is real and complete.
- **Not a new read.** The gas comes from `fees_native_tokens`, already read.

The change: `measuring_guard.probe_rows` should not probe a series the build forms from the dump's own rows. For Plume those are `fees_usd` (from `fees_usd_from_native`) and `revenue_usd` (from `REVENUE_FROM_FEES`). Checked over all 20 dumps, Plume is the only project this touches. No frozen project's probes move.

After that change the guard would read Plume's SUBSIDY COVER as 0.0707. The guard does not compare values, so the headline would not be lost.

The baseline would show two new BASIS lines:

- `Plume fees_usd`: `derived:blockscout_stats:txnsFee*price` added to `probe:fees_usd`.
- `Plume revenue_usd`: `derived:revenue_from_fees[...]` added to `probe:revenue_usd`.

They are the same kind of line as decision 4: placeholder to real. Only Jake can turn them in the baseline. I did not edit `guard_baseline.json`. I did not change the guard.

**The open choice for Jake.**

1. Change `probe_rows` as above, and turn the two placeholder bases to real (as decision 4). The headline stays and reads real data.
2. Or leave the guard. The line stays as HEADLINE LOST until then. Re-baselining it as lost is ruled out by Jake's note.

A related point, not decided here. R42 lane OT found that `probe_rows` dates an as-of-exempt dump's probes from the dump's own as-of. That still stands for Plume's other two probed series (`settlement_volume_usd`, `staking_apy_published`). It does not affect this cell.

## 7. How this was checked

Scratch directory `/tmp/claude-0/-home-user-Crypto-Tracker/e84ff2c6-8546-5133-82ff-742643596bbf/scratchpad/sc42d/`.

| Build | Dump | As-of | Probes | Cell |
|---|---|---|---|---|
| b0 | 2026-10-13 dump (parent of 29b4c63) | 2026-10-13 | all, as the guard | 52.05459100960822 |
| b1 | live re-dump (2b40a51) | 2026-10-13 | all, as the guard | BLOCKED, unequal coverage (0 vs 90 days) |
| b2 | live re-dump | 2026-10-13 | all but `fees_usd`, `revenue_usd` | 0.07065857829135903 |
| b3 | live re-dump | 2026-12-04 | none | 0.1009607191666217 |
| full | all 20 dumps, `measuring_guard.build` | 2026-10-13 | all | same as b1 |

No full gate and no new tests were run, as the brief says.
