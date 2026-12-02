# R41, NEAR lane: decisions 7 and 9, fixes 11 and 13

The config change is one block, "ROUND 41 — NEAR", at the end of config.py. Every new module-level name in it starts
with `_R41NEAR_`, except the hook `BQ_LEDGER_CORRECTIONS`, which is the name the code reads. No earlier config line is
edited; NEAR's values are overridden inside the block.

The shared-code edits are all keyed to NEAR or to the BigQuery state:
- `reader.forms_on_when_read`, called from `reader._settlement_forms_on` and
  `build_workbook._settlement_history_marker`. It does anything only for the projects in
  `HISTORY_FILLING["read_lag_projects"]`, which is just NEAR.
- `fetch/near_bigquery.py`: the shared ledger.
- `near_p2p_history.py`: two new read-only commands, `ledger` and `coverage`.
- `staked_eth_rebuild.py`: one line (`month_used`).
- `r40_frozen_check.py`: its labels.

Live figures are **per Jake's R41 prompt (output not uploaded)**. The repo-dump build is `r8build.py` on this commit,
pinned to 2026-10-13.

## Decision 9 (approved): NEAR (b) = validator rewards + HSP-007 MPC payouts

`OUTFLOW_CATEGORIES["Near"]` is now:
- **b** = `near_validator_rewards_tokens` + `near_mpc_operator_payouts_tokens`;
- **e** unchanged;
- **a** has no series.

This matches Ethereum (R20) and Solana (R40): validator rewards are the protocol paying the suppliers of block space,
moved and counted once. Other config follows from it:
- `METRICS outflow_a_*` drops Near, and `outflow_b_*` keeps it.
- `FLOW_LINE_EVIDENCE` (Near, a) reads "included_in (b)".
- The `OUTFLOW_INCOMPLETE` and `OUTFLOW_AS_PUBLISHED` "why" texts now say (b) has two legs. (b) forms on the days both
  legs hold, so it still ends at the last Payout Execution Report and still counts as published.

**Before and after.**

| Cell | Repo-dump before | Repo-dump after | Live before (Jake) | Live after (Jake's r40_frozen_check alternative) |
|---|---|---|---|---|
| SUBSIDY COVER (audit CP) / Subsidy cover (x) (Comparison) | n/a: MPC leg "no rows stored" | unchanged (the MPC leg holds no row on the dump) | **7.8519x** | **0.2046x** |
| LEAKAGE (ii) / Leakage (ii) | n/a (same text) | unchanged | 0 (max(0, 1 − 7.85)) | **0.7954** |
| Dilution (a) security emissions ÷ circulating | 0.0223748117 | **absent** | number | absent |
| Dilution (a) ÷ free float | n/a (free float not read) | **absent** | n/a | absent |
| Outflow (a) security emissions, $ a year | 79,035,702.3 | **absent** | number | absent |
| NET HOLDER YIELD | n/a — outflow (b) = near_mpc_operator_payouts_tokens has no value… | n/a — outflow (b) = near_validator_rewards_tokens+near_mpc_operator_payouts_tokens has no value… | as built | (b) now carries the rewards: same total dilution, in (b) instead of (a) |
| Outflow categories (basis text) | "(a) …, (b) …, (e) …; …" | "(b) near_validator_rewards_tokens+near_mpc_operator_payouts_tokens, (e) …; (b) = the validator rewards … + the HSP-007 payouts …" | | |

Two notes on the live figures:
- The live 0.2046x is r40_frozen_check's sum of the two per-day rates, each over its own covered days. The build forms
  (b) on the days both legs hold, so its own figure can differ slightly. After this commit, `python r40_frozen_check.py`
  prints the built figure on its first line, "as built".
- On the dump, NEAR's done_check reads the same 16 cells before and after. Only the NET HOLDER YIELD text names both
  (b) legs. The totals are 6 READY, 24 NOT READY and 1 PARKED, both before (r40z) and after.

**Declared moves (FROZEN_MOVES["Near"], `declare_later_move`, dated 2026-12-02, why: R41 decision 9):**
1. audit|CP Comparability|Dilution (a) security emissions (annualised) ÷ circulating → `<absent>`
2. audit|CP Comparability|Dilution (a) security emissions (annualised) ÷ free float → `<absent>`
3. audit|CP Comparability|Outflow (a) security emissions — $ a year (each day's tokens x that day's price, annualised) → `<absent>`
4. audit|CP Comparability|NET HOLDER YIELD = … → "n/a — outflow (b) = near_validator_rewards_tokens+near_mpc_operator_payouts_tokens has no value in this window: BLOCKED — outflow (b) is not formed: near_mpc_operator_payouts_tokens: no rows stored"
5. audit|CP Comparability|Outflow categories — basis and what has no series yet (config OUTFLOW_CATEGORIES) → the new basis text (built from the config basis)

**Freeze compare on the scratch build.** Every frozen project has 0 undeclared, Near included (629 cells; 632 before,
with 3 absent). Against the R40 build (`r40z`), no other project's cells moved.

**Pin updated.** The two pins in tests/test_r12_near.py tripped on this change and now match it:
- `_cp_cats(NEAR)` is ["b", "e"];
- (b)'s 78-day window sums the rewards plus the two payouts.

## Decision 7: Ethereum's FROZEN_REVISABLE window is left to lapse on 2026-12-31

Nothing restates Ethereum's settlement history after 2026-08-25 any more:
- **The fill has landed.** The EthP2PBigQuery fill of 2026-08-26.. is complete: 186 of 186 days 2026-05-28..2026-11-29
  were held on 2026-12-01 (docs/r37_ethereum_seam.md, R38). `EthP2PBigQuery.pieces` therefore finds no week with an
  unread day.
- **The daily tier only adds the newest complete week.** Those are new days, not a restatement. A day re-read for a
  missing ETH row is a hole filled, and there are none.
- **The seed is redundant.** `--seed eth_p2p_validation` was ruled redundant in R38: it would read 0 GB.
- **The history backfill doesn't reach the cells.** `settlement_extend.py backfill` reads weeks **before** 2026-05-28.
  There the settlement series is Artemis's CSV by the declared handover (the rebuild starts 2026-08-26), so no
  settlement or NRR cell moves.
- **The compare can't see live data.** The freeze compare runs on the repo dumps, and Ethereum's dump holds no P2P row.

The 18.11 GB Ethereum billed on 2026-12-02 was a read by the daily tier. Which weeks it read is not on file here. By
the code it can only be weeks with an unread day or the newest complete week, so it is new days, never restated ones.
Lapsing also ends the window's "too wide" pattern (R40 doc). Nothing was changed.

## Fix 11: NRR ON SETTLEMENT VOLUME read MISSING after the backfill

**What the cell needs.** The 365-day settlement sum: settlement = DEX + P2P on a day where both hold
(`_rebuilt_settlement_view`). The window is the 365 days ending on the series' last day.

**What the store holds** (inferred from Jake's facts):
- P2P: 2025-12-02..2025-12-28 from the backfill, plus the daily series from 2025-12-29 (hole-free, as R38 recorded),
  topped up on 2026-12-02.
- DEX: from the floor.

**Why the label went.**
1. The marker (`build_workbook._settlement_history_marker`) takes r0, the first day of the hole-free run back from the
   newest settlement day. Its forms-on date is r0 + 364.
2. Before the backfill, r0 = 2025-12-29, so the date was 2026-12-28.
3. After it, r0 = 2025-12-02, so the date is **2026-12-01**.
4. `reader.history_filling` (done_check) drops a marker whose forms-on date is before the as-of, and the as-of was
   2026-12-02. So the cell lost "history filling" and read MISSING [D].
5. Yet the sum had not formed. The series was read only to a day before 2026-12-01, and the window ending on its last
   day still needs 2025-12-01, which is not held. The only state that fits both "MISSING" and "not formed" is a data
   day that has passed on the calendar but has not been read yet.

**The fix, keyed to NEAR** (`HISTORY_FILLING["read_lag_projects"] = ("Near",)`):
- `reader.forms_on_when_read` applies when the data day r0 + 364 (or r0 + 729 for the key) is after the series' last
  day but not after the reference series' last day (price, or circulating).
- In that case the date is the day that data day is **read**: r0 + 364 + (reference last day − series last day). For
  example, read to 2026-11-30 with price to 2026-12-01 gives 2026-12-02. With price to 2026-12-02 it gives 2026-12-03.
- Otherwise the date is unchanged.

The rule is not loosened:
- the window is still ≥ 12 months;
- the series must still be read within 7 days, so a stopped series gets no date;
- the forms-on date must still be on or after the as-of.

Every other project is unchanged. On the repo dump NEAR's date is unchanged (2027-03-31 is after the price's last day),
so no frozen cell moves. Expected live result: "history filling - forms on 2026-12-02" or "…12-03". The cell forms on
the run that stores data day 2026-12-01.

**Laptop check (read-only):** `python near_p2p_history.py coverage`. See the laptop section.

## Fix 13: one BigQuery ledger, with December corrected

**Where each line summed "month used".** Both tiers use `fetch/near_bigquery.NearBigQuery._quota_line`, which is
`st["ledger"][month]` of **its own copy** of `<logcache>/near-bq.json`. `EthP2PBigQuery` subclasses `NearBigQuery`, so
it is the same file and the same ledger.

- **The race.** The NEAR and Ethereum tiers run concurrently. Each loaded the whole state at its start and wrote the
  whole state back.
- **What each line showed.** NEAR's line: 119.4 + 201.99 + 5.16 = 326.6 GB. Ethereum's line: 119.4 + 18.11 = 137.5 GB.
  Neither saw the other's bytes. The file keeps whichever copy was written last.
- **The held days too.** If Ethereum's copy was written last, the file can also have lost NEAR's held days
  2025-12-02..12-28, and the next daily run would read them again (about 202 GB). `ledger` prints the held days so Jake
  can check before the next run.

**The fix.**
- **Save merges.** Every state a reader loads is registered with the version it was loaded or last saved as. A save
  merges into the file as it stands then:
  - the ledger **by delta**: the file's month plus this copy's own bookings, so no writer's bytes are lost;
  - every other top-level key **3-way**: a key this copy did not change takes the file's value, so a stale copy no
    longer overwrites another tier's days.
- **Budget decisions read the shared figure.** `month_used` syncs the copy with the file first. That covers `_run`'s
  budget and backfill room, `_quota_line`, the hole-chunk room, `near_p2p_history` `_guarded_read` / `_history_room`,
  and `staked_eth_rebuild`. NEAR's planner (`plan --fit`, `dry-run`, `run`) therefore plans against the true remaining
  budget.
- **Synthetic check.** Two tiers load, NEAR books 201.99 + 5.16 and adds its days, then Ethereum books 18.11 and adds
  its day. The file reads 344.66 GB with both tiers' days.

**The December correction.** It is a dated manual entry in `config.BQ_LEDGER_CORRECTIONS`, id r41-2026-12:

    119.4  GB  used before the 2026-12-02 evening runs (326.6 − 201.99 − 5.16 = 119.45; 137.5 − 18.11 = 119.39)
  + 201.99 GB  NEAR P2P 2025-12-02..2025-12-28
  +   5.16 GB  NEAR top-up
  +  18.11 GB  Ethereum P2P
  = 344.66 GB

- **When it applies.** Once, at the first load after this commit. It is recorded in the state's `ledger_corrections`,
  with the figure it found, the line it matched and what was billed after.
- **How it sets the month.** The file's December figure must match one of the two printed lines (to 0.05 GB) or exceed
  it. The month becomes 344.66 + (file figure − that line), so bytes billed after the evening runs are kept.
- **When it does not apply.** A figure below both lines is not touched, and `ledger` prints NOT APPLIED. Nothing is
  guessed.

**The plan against the true budget.** It is in docs/r38_near_backfill.md, section R41:
- December's room is 501.5 GB: two chunks, 2025-11-01..2025-12-01 and 2025-10.
- On the 137.5 GB figure the planner would have scheduled three chunks and gone about 38 GB over budget.

## Laptop (Jake): read-only commands, in this order

1. `python near_p2p_history.py ledger`
   - Prints the one shared ledger by month, any figure the file reads differently, and the correction record r41-2026-12
     (applied in memory or recorded, with the arithmetic). It also prints the HELD DAYS of NEAR and Ethereum in the
     state, and December's room for NEAR history. It writes nothing.
   - **Paste back** the whole output.
   - **If "NEAR P2P (days)" does not include 2025-12-02..2025-12-28**, do not run NEAR's BigQuery until we have looked:
     set `TOKEN_METRICS_SKIP_NEAR_BQ=1` for the daily run. The next run would otherwise read those days again.
2. `python near_p2p_history.py coverage`
   - Prints, read-only from metrics.db (mode=ro), `p2p_transfer_volume_usd`, `dex_volume_usd`, `price_usd`,
     `circulating_supply` and the settlement days (both legs): first and last day, count, and holes.
   - It also prints r0, the days the 365-day window ending on the last day misses, and the forms-on dates under R41's
     rule.
   - **Paste back** the whole output. It confirms or corrects Fix 11's inference: r0 2025-12-02, the last day before
     2026-12-01, and 2025-12-01 missing.
3. `python near_p2p_history.py plan --fit`
   - Prints the month-by-month plan from the state's held days on the corrected ledger. **Paste back.**
4. `python r40_frozen_check.py`, after the next build
   - Its first line is now NEAR's built Subsidy cover and Leakage (ii) with (b) = validator rewards + MPC. **Paste back
     section 1.**

## Clear-by dates

None was added. Fix 11's forms-on date is computed from the store, not proposed.

## Freeze blockers (for the full gate)

- **Tests.** None caused here. tests/test_r12_near.py was updated for decision 9 and passes (15 of 15). In the BigQuery
  and NEAR test files run here (307 tests), the other two failures do not touch this lane's code:
  - `test_round_g9::test_n3` fails on World Mobile's Master revenue text;
  - `test_round_p5_1_12::test_no_request_is_sent_to_a_host_in_cooldown` is an HTTP cooldown test.
- **Determinism.** No non-deterministic cell. Fix 11's date depends only on the stored series' last days.
- **Dates.** No undated n/a was added.
- **One date-driven change.** `frozen_revisable` judges `until` against today, so Ethereum's window lapses by itself on
  2027-01-01 (decision 7). No Ethereum cell is covered by it on the dump.
