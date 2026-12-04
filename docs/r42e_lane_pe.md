# R42e lane PE — Pendle: C16 amended, V2 re-read

Jake's decisions, 2026-12-04 (binding):

1. "Pendle V2 re-read for 2025-09-08..2025-10-29: YES. … a short follow-on laptop block for it: store-lock check first, --wait 60 on writes, into the same append file, so the three Q-3 cells get their values back."
2. "Pendle frozen revenue: do NOT replace it with the V2 child. Amend C16 instead: Revenue: Boros counts (treasury-kept fees are revenue; matches the fees rule and NEAR's Intents). Holder revenue: Boros stays out (not in the sPENDLE buyback base: 80% of V2 yield and swap fees). So the frozen revenue line (the parent, V2 + Boros) is correct as it stands and doesn't move."

## The short answer

- **C16 is amended.** Pendle's fees are V2 + Boros (R42d). Its revenue is now V2 + Boros too. Its holder revenue stays V2 only.
- **Boros revenue exists on DefiLlama.** `api.llama.fi/summary/fees/boros?dataType=dailyRevenue` answers 200, daily from 2025-07-29. It is wired as a component on the existing DefiLlama adapter: `boros_revenue_usd`. No new reader.
- **The revenue line is `revenue_total_usd` = `revenue_usd` + `boros_revenue_usd`.** It is built the way NEAR's Intents revenue is built (`REVENUE_TOTAL`).
- **No frozen cell moves for item 2.** On the frozen dump, `revenue_usd` is DefiLlama's parent, which already holds Boros. The line reads it as it stands. All 18 frozen projects read 0 undeclared moves.
- **Item 1 is a laptop block.** It exports the 52 V2 days from Jake's store into `fixtures/append_pendle.json`: `docs/r42e_laptop_block.md`. Simulated here with DefiLlama's keyless rows, the three Q-3 cells return exactly to their frozen values. No declaration is needed for the return.

## 1. What DefiLlama serves (read keyless, 2026-12-04)

User-Agent `token-metrics-check/1.0`. No key.

| Slug, data type | Answer | Days | Note |
|---|---|---|---|
| `boros` dailyRevenue | 200 | 492, from 2025-07-29 | id 6536, parent#pendle. Methodology: "Include open/close fees and settlement fees going to the protocol". About 0.999 of its fees. |
| `boros` dailyHoldersRevenue | 200 | 6 non-zero days, $30 in all | Not read: holder revenue stays V2. |
| `boros` dailyFees / dailyRevenue on 2025-10-17, 10-18 | no row | | DefiLlama serves no Boros on those two days. The parent equals the V2 child there. |
| `pendle-v2` dailyFees | 200 | 1,246, from 2023-07-07 | All 52 days 2025-09-08..10-29 held. Sum $7,056,181. |

**Checks against the frozen dump (2026-10-13):**

- **Fees, the 52 days.** Frozen parent − V2 (now) − frozen Boros = **0** on every day. On 10-17 and 10-18 the parent equals V2.
- **The 348 appended days.** The append's V2 rows equal DefiLlama's `pendle-v2` today on every day. Nothing was restated.
- **Revenue.** Frozen parent `revenue_usd` − `pendle-v2` dailyRevenue − `boros` dailyRevenue = 0 (to $1) on all 398 days with a Boros row. On the 2 days without one, the parent equals V2. The frozen parent also equals DefiLlama's parent today on all 400 days.
- **Boros revenue Q0** (2026-07-16..10-12): $101,582. The frozen Revenue Q0 ($1,742,878) already includes it.

## 2. Item 2: the revenue line (C16 amended)

### The wiring (config, R42e lane PE block)

- `PROJECT_BY_NAME["Pendle"]["defillama_component_slugs"]` gains `{"slug": "boros", "data_type": "dailyRevenue", "metric": "boros_revenue_usd"}`. The fee leg (`boros_fees_usd`) is untouched. On its first read, the adapter stores 455 days of history.
- `METRICS["boros_revenue_usd"]` is added.
- `REVENUE_TOTAL["Pendle"] = ("revenue_usd", "boros_revenue_usd")`. So `revenue_headline_metric("Pendle")` is `revenue_total_usd`. It is read by Master "Revenue Q0", the reader's Summary and Business protocol revenue, and the Flows revenue line.
- `REVENUE_SPLIT["Pendle"]["revenue"]` is `revenue_total_usd`. This is S13's REVENUE line. It is marked secondary, because the Boros leg is DefiLlama's. Holder share is now holder revenue ÷ all revenue.
- `REVENUE_TIER["Pendle"]` says what the line is.
- `LAG_MATCHED["Pendle"]["follow"]` gains `revenue_total_usd` (with its `_lagm` metric), as lane BO did for `fees_total_usd`. It is the same rule, nothing loosened.
- **Holder revenue is unchanged.** It is `holder_value_revenue_usd`, and the HOLDER_VALUE spec is untouched. `revenue_base_metric` / `revenue_ratio_base_metric` stay `revenue_usd`, the V2 leg. That is the sPENDLE buyback's documented base, and it feeds A3's implied buyback, the coverage ratio and the payout ratios. Boros is not in the buyback base.
- **C16 is restated** (`config.C16_AMENDED`, the block banner) in the Boros labels (`boros_fees_usd`, `s13c_pe_fees_boros_usd`, `VALUE_FLOW_COMPONENTS`), in `SPEC.md` (the boros row) and in `METRICS.md` (the "Revenue Q0 ($)" entry, regenerated through `metrics_dictionary` and `generate_metrics_doc.py`). Older dated comments (alignment round, D3-5a, R42c/R42d) are left as the record of their time.

### Avoiding a double count on the frozen dump

On the frozen dump, `revenue_usd` is the parent (V2 + Boros). Adding a Boros leg there would count Boros twice. Without a Boros leg, the line would read BLOCKED. Neither is allowed.

**The rule** (`config.REVENUE_LEG_INSIDE`, `build_workbook._leg_inside_days`): on a day whose `revenue_usd` row is a DefiLlama-parent read, Boros is inside that row. The Boros leg is then 0 that day and needs no row. A parent read means source `defillama`, read (`fetched_at`) before 2026-10-27.

This holds for a declared reason. D3-5a re-sourced the series to the V2 child. RUN_CLEANUPS D3-5 deleted every parent row on 2026-10-27 and re-read the child, so no row read since then is the parent. The frozen rows were read 2026-09-11..10-13.

Every other row is V2 only, and the Boros leg is summed with it: the V2 child (read 10-27 or later), the D4-5 epoch view, or any row with no read time. On those days a missing Boros day is a gap, never V2 alone. If the live store holds no Boros revenue at all, the line reads "BLOCKED — no rows stored for boros_revenue_usd", never V2 alone.

On those days the line's source says so: `derived:revenue_total[revenue_usd, which holds boros_revenue_usd: DefiLlama's parent 'pendle' = Pendle V2 + Boros, read before D3-5a]`.

**On the live store**, `revenue_usd` is the D4-5 view: Pendle's epoch revenue, with DefiLlama `pendle-v2` (`revenue_usd_defillama`) before the first epoch and for the epoch in progress. So the line is V2 + `boros_revenue_usd`.

### Proof: no frozen Pendle cell moves

This is one build of the repo dumps (`project_freeze._build`, as of 2026-10-13) with this change and the committed append file, compared with `project_freeze.report` on all 18 frozen projects.

- **Every frozen project reads 0 undeclared moves:** Aave, Aerodrome, Aethir, Chainlink, Ether.fi, Ethereum, Fluid, GEODNET, Hyperliquid, Maple, Morpho, Near, Pendle, Pyth, Sky, Solana, Uniswap and World Mobile.
- **Pendle differs from its baseline in 3 cells,** the R42d lane BO declared ones (Fees Δ9m and the two fee trends, item 1). Nothing else moves. Master Revenue Q0 is $1,742,878. CP REVENUE Q0 (S13) is $1,742,878. CP HOLDER REVENUE Q0 is $1,050,105.64. Both A3 BLOCKED texts still name `revenue_usd`.
- **Data tab:** `Pendle|revenue_total_usd` equals `Pendle|revenue_usd` in every column. That is 30d 407,932, 3m 615,298, Q0 1,742,878, Q-1 3,782,190, Q-2 2,838,264, Q-3 6,238,140, and 16,381,164 over all days. `Pendle|boros_revenue_usd` reads "no rows stored" on the dump, as it should.

**Moves declared for item 2: none.**

## 3. Item 1: the V2 re-read (laptop block)

**Does Jake's store hold the rows?** Almost certainly yes, so no re-read is needed.

- Since D5-0, every run keeps every day DefiLlama returns for the fee family (`fetch.base.window`, `DEFILLAMA_REREAD_METRICS`). So `fees_usd_defillama` (the `pendle-v2` child, under D4-5's `defillama_metric_as`) holds the child's whole history.
- The D3-5 re-read of 2026-10-27 also stored `fees_usd` from the child, the series the append's other 348 rows came from.
- The 12-04 dump started on 2025-10-30 only because a dump keeps 400 days.

**The block** is `docs/r42e_laptop_block.md`:

| Step | What it does |
|---|---|
| S0 | Store-lock check. |
| PE1 | Read-only: both series' 52 days. It exits 3 if neither holds all 52. |
| PE2 | Only on exit 3: `python token_metrics.py --project Pendle --wait 60`. This is an existing command; the run stores the whole `pendle-v2` history. |
| PE3 | A python here-string that adds the 52 rows, verbatim, to Pendle's section of `fixtures/append_pendle.json`. It writes nothing unless parent − V2 − Boros = 0 on every day. It refuses rows already there. |
| PE4 | Dry run of `real_dump.with_appends` with the Q-3 fees sum. |
| PE5 | `git status` on fixtures, the two test files, commit (two footer lines) and push. |

The file keeps the same format and the same `replaces: ["fees_usd"]` declaration. The loader replaces a series with the file's rows whatever their days; it requires only that every row lie inside the dump's range (2025-09-08..2026-10-13). The 52 days do.

**The block was tested here** on a scratch store holding the keyless rows:

- PE1 prints 52 of 52, sum 7,056,181.
- PE3 writes 400 `fees_usd` rows. Its re-run refuses ("already appended?").
- PE4 prints `file_rows 400, dump_days_now_unknown 0` and `Q-3 line days 90 sum 6414252 | parent Q-3 days 90 sum 6414252`.

## 4. The simulation: the three Q-3 cells return

The same build, with a scratch copy of `fixtures/append_pendle.json` plus the 52 keyless V2 rows, and config pointed at it.

| Cell | Committed state (R42d, declared) | Simulated with the 52 rows | Baseline |
|---|---|---|---|
| Master · Fees Δ9m | BLOCKED — unequal coverage (Q0 89 days, Q3 79) | −0.72137508 | −0.72137508 |
| Master · Trend master_fees_q0 | – · NEW since Q-3 · 1/2 improved · QoQ −53.9% | ▼ · −76%/yr (4Q) · 2/4 improved · QoQ −53.9% | the same |
| Master · Trend master_fees_fdv_annualised | – · NEW since Q-3 · 0/2 improved · QoQ −65.5% | ▼ · −73%/yr (4Q) · 1/4 improved · QoQ −65.5% | the same |

- **Pendle:** 0 of 390 cells differ from `tests/fixtures/frozen_pendle.json`.
- **All 18 frozen projects:** 0 undeclared.
- **Fees line Q-3:** 6,414,252, equal to the frozen parent's Q-3. All-days 16,621,169.

**The declarations: nothing to step back.** I chose not to add a step back.

- `project_freeze.undeclared` passes a cell that equals its baseline before it reads any declaration, and the baseline was never rewritten to the BLOCKED text. So the three R42d declarations need no step back once the rows land. They stay as the record of the interval.
- A `declare_later_move` back to the baseline value would actually be wrong in the committed state. The latest step is the one judged, so the cells, which still read BLOCKED until the laptop push, would then be undeclared.
- **What is committed:** the code and config for item 2, and the laptop block for item 1. The append file is unchanged; Jake's push fills it from his store. In both states, before and after the push, all 18 read 0 undeclared (both builds above).

## 5. Tests

Only the touched files were run, with `-p no:cacheprovider` and at most 2 workers.

- **New: `tests/test_r42e_pendle.py`,** 5 tests.
  - The C16-amended wiring.
  - A parent read holds Boros and is read as it stands, a Boros row included.
  - The V2 child and the epoch view are summed with Boros, and a missing Boros day is a gap.
  - No Boros revenue on a V2 store reads BLOCKED, not 0.
  - On the committed frozen dump, the line equals the dumped `revenue_usd` on all 400 days.
- **Pins updated for this approved change:**
  - `tests/test_r42d_appends.py`. The S13 revenue metric is `revenue_total_usd`. The Pendle append record, the V2 day count and the parent = V2 + Boros check now accept both named states, before and after the laptop rows. On 2025-10-17/18 DefiLlama has no Boros, so the parent is V2 there. Both states were run: 15 passed each.
  - `tests/test_r5_pendle.py`. `LAG_MATCHED` follow gains `revenue_total_usd`. The S13 revenue metric is `revenue_total_usd`, now secondary.
- **Also run, passing:** `tests/test_r10_near.py` (the `_revenue_total_views` code), `tests/test_final_round.py -k metrics_doc` (METRICS.md current), `tests/test_alignment.py` (SPEC.md row).

## 6. Open items for Jake

1. **A3's Revenue Δ columns, the implied buyback, the coverage ratio and the payout ratios** read `revenue_usd`. On the live store that is the V2 leg, the buyback's documented base. This is deliberate for the buyback cells (Boros is not in the sPENDLE base). For the four Revenue Δ columns it is a choice: they show V2's trend, not the line's. NEAR's Revenue Δ also read its own `revenue_usd` leg. Say if the Δs should read the line.
2. **On the frozen dump, A3's implied-buyback base is the parent** (V2 + Boros), as it always was. That is $1,742,878 × 0.8. It is frozen and not moved, per decision 2. On the live store it is V2.
3. **No Boros revenue leg on S13 / Flows components.** `S13_COMPONENTS` and `VALUE_FLOW_COMPONENTS` show fee legs only. A revenue leg would add cells and mislabel the dump's parent as "V2". It was not added.
4. **Holder revenue** stays `holder_value_revenue_usd` (the sPENDLE buyback). DefiLlama's Boros dailyHoldersRevenue ($30 over 6 days) is not read.
