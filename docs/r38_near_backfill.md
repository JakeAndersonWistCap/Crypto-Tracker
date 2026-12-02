# Round 38 — NEAR's P2P history, backwards from 2025-12-28 to 2024-12-10

No BigQuery query or dry run was made here (no login). Every GB figure is either one the repo already records,
with its source, or marked ESTIMATE. Written 2026-12-01.

## Answer first

- **How it works.** The command already existed: `near_p2p_history.py run` reads the calendar month just before
  the stored run, newest first, down to the floor 2024-12-10. R38 keeps it as it was: explicit, never automatic,
  with a dated approval each month (R18). It adds three things:
  1. A history chunk now also leaves room for the rest of the month's **other daily reads**: Ethereum's weekly P2P
     read and NEAR's small reads. This sits beside NEAR's top-up reserve, so history can no longer take the room
     those reads need later in the month.
  2. A month's approval may say `chunks: "fit"`. `run` then reads the next older chunk, and the next, while each
     chunk's own free dry run fits the month's room and `max_gb`.
  3. `plan --fit` prints the month-by-month estimate to the floor. `dry-run` names the right chunk (the one after
     the daily run's own window) and says whether it fits.
- **The estimate.** 2,895 GB in all (ESTIMATE). The daily run takes 211 GB of it in December; the history command
  takes the other 2,684 GB. About 846-862 GB a month is free for history after the reserves (ESTIMATE). On that,
  **the history reaches the floor at the March 2027 run.**
- **The key.** NEAR's A1 key forms at the **March 2027 run (data to 2027-02-28)**. Today's store gives 2027-12-28;
  the daily run alone would give 2027-11-30. Once history reaches 2024-12-10, the 365-day sum's first day is
  2025-12-09 and the key's is **2026-12-09**. Both are in the past by then, so both read at the first build after
  the chunks are stored.
- **The NRR (365-day sum) forms in December 2026**, not 2026-12-28. This is already true once the daily run reads
  its own window (2025-12-01..28).
- **Jake's decisions needed:** (a) each month's dated approval. `chunks: "fit"` is needed to take more than the
  schedule's count. (b) NEAR's freeze: see "Frozen cells" below.

## Facts used (Jake's live store, 2026-12-01; given by the lead, not seen here)

| Fact | Value |
|---|---|
| NEAR P2P (`near_bigquery`) held | every day 2025-12-29..2026-11-29 (the February restate landed) |
| Forms on, as stands | NRR 2026-12-28, key 2027-12-28, so r0 = 2025-12-29 (`reader._settlement_forms_on`: sum on r0 + 364, key on r0 + 729) |
| December BigQuery used so far | 119.4 of 1,000 GB |
| NEAR's DEX leg starts | 2024-12-10 (the floor, `NEAR_P2P_HISTORY["floor"]`) |

## The rule for "forms on"

`reader._settlement_forms_on`: r0 is the first day of the settlement series' unbroken run back from its newest day.
A settlement day forms only where DEX and P2P both hold.

- The 365-day sum forms on r0 + 364.
- The key (the sum's 1-year change, so two full years) forms on r0 + 729.
- `near_p2p_history.key_forms_on` and `plan` use the same arithmetic. In a plan row, the key forms on
  max(r0 + 729, the day before the run): the run of month R holds data to R − 1.

If history reaches 2024-12-10, r0 = 2024-12-10. The sum then forms 2025-12-09 and the key **2026-12-09**. Both dates
are past by the time the floor is reached, so they read at the first build after the last chunk is stored (ESTIMATE:
the March 2027 run). The key needs r0 ≤ newest day − 729, not the whole floor. On 2027-02-28 that is r0 ≤ 2025-03-01,
so the March 2025 chunk alone makes it form. The three older chunks fill its trajectory quarters.

## What it costs (ESTIMATE)

The only recorded figure for these days is **7.54 GB a day**. Jake dry-ran 233.7 GB for 2025-11-28..2025-12-28
(31 days) on 2026-11-17 (`NEAR_P2P_HISTORY.est_gb_per_day`). Every day before 2025-11-28 is an ESTIMATE at that
rate. The 2026-10-01 dry run of a year, 1,909.8 GB (5.23 a day on average), fits it only back to October 2025
(docs/r19_bigquery_plan.md, "Could not verify"). The 2024 third-party table sizes say receipt_actions was heavier
then (about 16 GB a day, all columns), so late-2024 days may cost more than 7.54. Each chunk's own free dry run
replaces the estimate before anything bills.

| Span | Days | GB (7.54 a day) | Read by |
|---|---|---|---|
| 2024-12-10..2025-12-28 | 384 | **2,895.4** | all |
| 2025-12-01..2025-12-28 | 28 | 211.1 | the **daily run**: its own trailing-365-day window on 2026-12-01 (`window_holes`); history never takes these days |
| 2024-12-10..2025-11-30 | 356 | **2,684.2** | `near_p2p_history.py run`, 12 calendar-month chunks (the floor's 2024-12-10..31 is the 12th) |

## GB available per month (ESTIMATE)

Room for history = 1,000 GB budget
− NEAR's top-up reserve (days left after the 1st × 2.84 GB × 1.2)
− the other daily reads (days left × 1.434 GB × 1.2)
− in December, what is already used and the daily run's window.

The 1.434 GB a day is Ethereum's weekly piece of 9.48 GB ÷ 7 (measured), plus 0.08 GB for NEAR's circulating and
ex-Kai-Ching reads (an expectation, not a bill). The 2.84 GB top-up is Jake's dry run of 2026-11-17; at run time the
reserve uses the state's latest measured top-up. The 99.5 GB between the budget and the 1,099.5 GB free tier is not
used.

| Run month | Budget | Used / owed first | Top-up reserve | Other daily reads | **Room for history** |
|---|---|---|---|---|---|
| 2026-12 | 1,000 | 119.4 used + 211.1 the daily run's window | 102.2 | 51.6 | **515.6** |
| 31-day month | 1,000 | — | 102.2 | 51.6 | **846.1** |
| 30-day month | 1,000 | — | 98.8 | 49.9 | **851.3** |
| February 2027 | 1,000 | — | 92.0 | 46.5 | **861.5** |

## The schedule, as many whole chunks a month as fit (`plan --fit`; ESTIMATE)

| Run month | History read (newest first) | Days | GB | Room | Left | Held from (r0) | Key forms |
|---|---|---|---|---|---|---|---|
| 2026-12 | 2025-11, 2025-10 | 61 | 459.9 | 515.6 | 55.7 | 2025-10-01 | 2027-09-30 |
| 2027-01 | 2025-09, 2025-08, 2025-07 | 92 | 693.7 | 846.1 | 152.4 | 2025-07-01 | 2027-06-30 |
| 2027-02 | 2025-06, 2025-05, 2025-04 | 91 | 686.1 | 861.5 | 175.4 | 2025-04-01 | 2027-03-31 |
| 2027-03 | 2025-03, 2025-02, 2025-01, 2024-12-10..31 | 112 | 844.5 | 846.1 | 1.6 | **2024-12-10** | **at the run (data to 2027-02-28)** |

Total: 2,684.2 GB over 12 chunks. **The history is done at the March 2027 run.** Nothing in it is measured.

Notes:

- March is tight (1.6 GB spare). If the dry runs come in higher, the floor's stub (2024-12-10..31, about 166 GB)
  moves to April 2027. The key date does not move, because only the March 2025 chunk is needed for it. If late 2024
  turns out much heavier (see above), the last one or two chunks slip a month.
- December's two chunks need Jake to set `chunks: "fit"` (or 2) in the December approval. The approval as it stands
  covers the schedule's one chunk (2025-11, ~226 GB within `max_gb` 337). With one chunk in December the chunks go
  1, 3, 3, 3, 2. The floor is then reached at the **April 2027** run, and the key still forms at the March 2027 run
  (data to 2027-02-28), because the March run brings r0 to 2025-02-01 (ESTIMATE).
- **If Ethereum's R20 history pieces run first** (`BIGQUERY_SCHEDULE`: 293.7 / 274.8 / 208.5 GB in Dec / Jan / Feb,
  `settlement_extend.py backfill`): whether they have run is not on file here. December then has 221.9 GB of room,
  less than one NEAR chunk. NEAR's chunks become 0, 2, 2, 3, 3, 2, the floor is reached at the **May 2027** run and
  the key forms **2027-03-31**. The ledger decides at run time: whichever command runs first takes the room.

## Commands on Jake's laptop (in this order)

1. `python near_p2p_history.py plan --fit` reads no network. It prints the table above from the state's ledger and
   held days, so December's "used" is the real figure. Add `--used-gb 119.4` to plan on the lead's number instead.
2. `python token_metrics.py --project Near` is the daily run. It reads its own window first: 2025-12-01..12-28 on the
   1st (2025-12-02..12-28 on the 2nd), one chunk of up to 31 days, about 211 GB (ESTIMATE). `run` refuses until
   that is done.
3. **The dry run (free, nothing billed):** `python near_p2p_history.py dry-run`. Run on 2026-12-01 before step 2,
   it should print:

   ```
   DRY RUN (free, nothing billed) p2p HISTORY 2025-11-01..2025-11-30: <N> GB (the estimate was 226.2 GB)
     first: the daily run owes 28 day(s) of its own window (2025-12-01..2025-12-28, about 211.1 GB, an estimate) — `python token_metrics.py --project Near` reads them; `run` waits for that
     QUOTA 2026-12: 0.00 GB billed this run (backfill 0.00 GB); month used 119.4 GB; remaining 880.6 GB of the 1,000 GB budget (free tier 1 TB); top-up reserve 102.2 GB (30 day(s) left x 2.84 GB/day (...) x 1.2); left for backfill 778.4 GB
     R38 room for history this month: 515.6 GB (after the other daily reads' reserve 51.6 GB and the daily run's window, about 211.1 GB) — this chunk FITS
     to run it: approve at least <N+1> GB (config.NEAR_P2P_HISTORY_APPROVAL max_gb), then `python near_p2p_history.py run`
   ```

   Run after step 2 on the same day, there is no "first:" line, the room no longer subtracts the window, and the
   ledger shows the window's bytes. Run on 2026-12-02 or later, the chunk is **2025-11-01..2025-12-01** (31 days,
   estimate 233.7 GB): 2025-12-01 has left the daily run's window, and a 1-day stub joins the month before it. The
   top-up figure is the state's latest measured one (2.84 GB if that is still the latest). The two reserves fall by
   about 5.1 GB for each day later in the month ((2.84 + 1.434) × 1.2). <N> is the figure that matters: it is an upper bound (BigQuery's
   dry run on the clustered ft_events), and it replaces 226.2.
4. **Jake's approval** (config.py, `NEAR_P2P_HISTORY_APPROVAL`): for December it already reads approved, dated
   2026-11-25, `for_month` 2026-12, `max_gb` 337.0, `chunks` None, which is one chunk. To take what fits, set
   `chunks` to `"fit"`. For January onward, a new dated approval is needed each month: `approved_on` in the month,
   `for_month` that month, `max_gb` at least one chunk's dry run (e.g. 240), and `chunks` `"fit"`.
5. `python near_p2p_history.py run` reads the next older chunk under the approval, then the next while each fits.
   It stops at the first refusal or held chunk and prints KEPT / the stored run / the new key date for each. No day
   is read twice, and a chunk is kept whole or not at all.
6. `python token_metrics.py --project Near` values and stores the new days. Then build.

## Frozen cells (needs Jake)

NEAR is frozen. `FROZEN_REVISABLE["Near"]` (pattern `p2p|settlement|NRR`, until **2026-12-31**) lets the P2P series
and the cells built on it move. Storing older P2P days moves more than "Settlement leg: P2P transfer volume Q0 ($)":
the stored settlement run starts earlier, so NEAR's NRR / 365-day settlement sum cells form, and the key's n/a
reason (its "forms on" dates) changes. In December the pattern covers all of these. **From 2027-01-01 the
declaration has lapsed**, and January–March's chunks would move frozen NEAR cells with no declaration. Before the
January run, Jake needs to extend `until` (e.g. to the finish month) or declare the moves. Nothing here changes it.

## Code (R38)

- `fetch/near_bigquery.py`: `_run(..., extra_reserve, extra_why)` holds a BACKFILL to
  budget − used − top-up reserve − `extra_reserve`. `history_chunk(..., extra_reserve, extra_why)` passes it (never
  for the billed one-shot). The daily run is unchanged.
- `near_p2p_history.py`:
  - `daily_reads_gb_per_day`, `daily_reads_reserve_gb`, `next_history_chunk`, `fit_plan`;
  - `plan(..., to_floor=True)`;
  - `refusal` accepts `chunks: "fit"`;
  - `run` loops chunk by chunk;
  - `dry-run` names the chunk after the daily run's window and prints the room;
  - `plan --fit [--used-gb]`.
- `config.py`: `NEAR_P2P_HISTORY["daily_reads"]` (9.48 GB a week for Ethereum, 0.08 GB a day for NEAR's small
  reads) and `["r38"]`.

## Could not verify

- The laptop state (`<logcache>/near-bq.json`): what it holds before 2025-12-29, and its latest measured top-up.
- What the 119.4 GB used in December is made of. Whether the daily run of 2026-12-01 has already read its window.
- Whether Ethereum's R20 history pieces (`settlement_extend.py backfill`) have run or will run this winter.
- NEAR's GB a day before 2025-11-28: every figure in the tables is 7.54 a day, an ESTIMATE.
- Whether the store holds NEAR's `price_usd` and `dex_volume_usd` on every day back to 2024-12-10. `run` checks this
  and refuses a chunk without them, so nothing bills for days that would form no settlement.

## R41 (2026-12-02): the plan from the new starting point

Facts are per Jake's R41 prompt (output not uploaded). After the gcloud re-auth, the daily run stored the P2P days
2025-12-02..2025-12-28 (201.99 GB) and a top-up (5.16 GB). The top-up is taken here to bring the held days to
2026-12-01. That is an inference: `python near_p2p_history.py coverage` prints the real first and last days. December's
true use is **344.66 GB** (see "The ledger" below). It is not the 326.6 GB that NEAR's quota line printed.

**Held now (state and store):** 2025-12-02..2026-12-01, hole-free (365 days). This gives r0 = 2025-12-02:

- The daily run's own window is full. On 2026-12-02 it is 2025-12-02..2026-12-01, so `window_holes` = none.
- The 365-day sum's data day is 2026-12-01 (r0 + 364). The NRR forms as soon as the store holds that day (fix 11 below).
- The key, without history, would form on 2027-12-01 (r0 + 729).
- **The next history chunk is 2025-11-01..2025-12-01** (31 days, 233.7 GB ESTIMATE). 2025-12-01 has left the daily
  window, and `chunk_before` adds that 1-day stub to November.

**The month's room.** The code computes it as budget − used − NEAR's top-up reserve − the other daily reads' reserve.
`fit_plan` counts the reserves from the 1st of the month:

- December: 1,000 − 344.66 − 102.2 − 51.6 = **501.5 GB**.
- On 2026-12-02 itself the reserves are 29 days × 2.84 × 1.2 = 98.8 GB and 29 × 1.434 × 1.2 = 49.9 GB, which gives
  506.4 GB.
- January to March are unchanged from R38: 846.1, 861.5 and 846.1 GB.

**`plan --fit` from here** (the code's own `fit_plan` on these facts; every GB is an ESTIMATE at 7.54 GB a day; each
chunk's free dry run replaces it):

| Run month | Chunks (newest first) | Days | GB | Room | Left | Held from (r0) | Key forms |
|---|---|---|---|---|---|---|---|
| 2026-12 | 2025-11-01..2025-12-01 (233.7), 2025-10 (233.7) | 62 | 467.5 | 501.5 | 34.0 | 2025-10-01 | 2027-09-30 |
| 2027-01 | 2025-09 (226.2), 2025-08 (233.7), 2025-07 (233.7) | 92 | 693.7 | 846.1 | 152.4 | 2025-07-01 | 2027-06-30 |
| 2027-02 | 2025-06 (226.2), 2025-05 (233.7), 2025-04 (226.2) | 91 | 686.1 | 861.5 | 175.4 | 2025-04-01 | 2027-03-31 |
| 2027-03 | 2025-03 (233.7), 2025-02 (211.1), 2025-01 (233.7), 2024-12-10..31 (165.9) | 112 | 844.5 | 846.1 | 1.6 | **2024-12-10** | **at the run (data to 2027-02-28)** |

The total is 2,691.8 GB over 12 chunks. The floor is reached at the **March 2027** run, and the key forms at that run.

- **If December takes one chunk.** This is the approval as it stands: `chunks` None, which is the schedule's 1, with
  `max_gb` 337. The split is then 1, 3, 3, 3, 2. Jan: 2025-10/09/08. Feb: 2025-07/06/05. Mar: 2025-04/03/02 (671.1 GB).
  Apr: 2025-01 + 2024-12-10..31 (399.6 GB). The key still forms at the March 2027 run, because r0 reaches 2025-02-01,
  which is on or before 2027-02-28 − 729. The floor is then reached at the April run. FROZEN_REVISABLE["Near"]
  (until 2027-04-30) covers both cases.
- **What the wrong ledger would have done.** On NEAR's 137.5 GB line (Ethereum's lost-update copy), December's room
  would read 708.6 GB, and `plan --fit` would schedule three chunks (693.7 GB). That would take December to about
  1,038 GB, over the 1,000 GB budget. This is why the planner now reads the shared, corrected ledger.

**The ledger (fix 13).** There is one ledger, `near-bq.json` `ledger`, and every reader books into it. NEAR's tiers,
Ethereum's tier, `settlement_extend.py`, `staked_eth_rebuild.py` and `near_p2p_history.py` all go through
`NearBigQuery._run` or the state's ledger.

- **The cause of the two figures.** The NEAR and Ethereum tiers run concurrently. Each wrote its own whole copy of the
  state. NEAR's copy said 119.4 + 201.99 + 5.16 = 326.6 GB. Ethereum's said 119.4 + 18.11 = 137.5 GB.
- **The fix.** A save now merges into the file as it stands. The ledger merges by delta, and other keys merge 3-way,
  so a stale copy no longer overwrites another tier's held days either. Budget decisions sync the ledger first.
- **The December correction.** It is a dated entry, `config.BQ_LEDGER_CORRECTIONS` r41-2026-12: 119.4 + 201.99 + 5.16
  + 18.11 = 344.66 GB. It is applied once, at the next load, and recorded in the state's `ledger_corrections`.
  `python near_p2p_history.py ledger` prints it (read-only).

**Jake's commands (read-only, in this order):**
1. `python near_p2p_history.py ledger`: prints the shared ledger and the correction record (paste back).
2. `python near_p2p_history.py coverage`: prints P2P, DEX, price and settlement coverage, with r0 and the forms-on dates
   (paste back).
3. `python near_p2p_history.py plan --fit`: prints the table above from the state, planned on the corrected ledger.
4. `python near_p2p_history.py dry-run`: the free dry run of 2025-11-01..2025-12-01.
5. Then, as R38: Jake's dated December approval. Set `chunks: "fit"` to take the second chunk, with `max_gb` ≥ that
   chunk's dry run. Then run `run`.
