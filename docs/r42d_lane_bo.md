# R42d lane BO — Pendle Boros through an append file

Jake's decision, 2026-12-04: "Pendle: option A. Restore fixtures/real_pendle.json from 37eaa9a. Wire Boros as an append file cut to the frozen dump's date range (Boros rows plus the V2-only fees rows), built here from Jake's 12-04 dump. Only Boros's own cells move, each declared. Hyperliquid's rank must return to 2."

## The short answer

- **Builds from the dumps can now read append files.** A frozen dump stays exactly as dumped. Rows are added beside it, inside its own date range. A dumped series changes only through a replacement that the file names and config declares.
- **Pendle's fees line is now Pendle V2 + Boros on every fee cell.** The frozen dump's `fees_usd` is DefiLlama's parent `pendle`, which already holds Boros. The append replaces it with the V2 child `pendle-v2` from Jake's 12-04 dump. Parent − V2 − Boros = 0 on all 348 shared days, to the dollar.
- **No Q0 fee cell moves.** V2 + Boros equals the parent on every day from 2025-10-30. Fees Q0 stays $1,767,313. Boros fees Q0 stays $101,805.
- **Three Pendle cells move, all in Q-3.** Jake's dump starts on 2025-10-30. The 11 days before it in Q-3 have no V2 read, so they read unknown on the line. Fees Δ9m becomes BLOCKED (unequal coverage) and two fee trends lose Q-3. All three are declared. Section 4 has the alternative for Jake.
- **Revenue is not replaced.** The frozen `revenue_usd` is the parent too. Replacing it would move Pendle's revenue headline, which is not a Boros cell. It stays as frozen (section 5).
- **Hyperliquid's A3 rank reads 2.** All 18 frozen projects read 0 undeclared moves.

## 1. The append convention

The loader is `tests/real_dump.with_appends`. `to_store` calls it, so every build from the dumps reads it: `project_freeze._build`, `measuring_guard`, `tests/shared_build`, `evaluate_real`. The live path (`store.py`, `token_metrics`) never reads an append file.

**Config.** `config.FIXTURE_APPENDS = {project: (file, ...)}` names the files for each project. `config.FIXTURE_APPEND_REPLACES[(project, metric)] = {file, why, decided, date}` declares each replacement.

**The file.** One file may serve several projects:

```json
{"meta": {"...provenance, check..."},
 "projects": {"<project>": {"dump": {"asof": "...", "dumped_at": "..."},
                            "replaces": ["<metric>"],
                            "metrics": [{"date", "metric", "value", "source", "tier", "fetched_at"}]}}}
```

**The rules.** Each break is a refusal (`AppendRefused`) and stops the build. Nothing changes silently.

| Rule | What the loader does |
|---|---|
| Range | Every row must lie inside the dump's own range, (as-of − `meta.days`) .. `meta.asof`. For Pendle that is 2025-09-08 .. 2026-10-13. A row outside it is refused. |
| New series | A row of a series the dump does not hold is added. |
| Dumped series | A row of a series the dump holds is refused, unless the file lists the series under `replaces` and config declares that replacement for that file with why, decided and date. Both sides must name the same series. |
| Replacement | The replaced series becomes the file's rows only. Every dump row of it goes. A day the file does not hold reads unknown, never the old read and never 0. A replacement with no rows is refused. |
| Duplicates | Two rows of one (date, metric) in a file are refused. |
| Another dump | A file cut to a different dump of the project (its `dump` differs from the payload's meta, such as the 2026-10-09 vintage) is not applied. The record says so. |
| Record | `payload["meta"]["appends_applied"]` and `real_dump.APPENDS_APPLIED[project]` list each file, what it added and what it replaced (dump rows, file rows, dump days now unknown). `project_freeze` prints it after its build. It applies once. |

`measuring_guard.probe_rows` reads the appended series as held, so a series an append adds never gets probe rows beside it. `long_frame` and `load` still return the dump as dumped.

## 2. The Pendle append

File: `fixtures/append_pendle.json`, 348 rows.

| | |
|---|---|
| Made from | `fixtures/real_pendle.json` at 2b40a51, Jake's live dump of 2026-12-04 |
| Rows | its stored `fees_usd` (DefiLlama `pendle-v2`, re-read 2026-10-27 by `RUN_CLEANUPS` D3-5), verbatim. They equal its `fees_usd_defillama` on every day. |
| Range | 2025-10-30 .. 2026-10-12. Jake's dump starts on 2025-10-30. It stops at the frozen `fees_usd`'s last day, 2026-10-12. The as-of day 2026-10-13 was not complete when the frozen dump was read, so it is left out. |
| Replaces | `fees_usd` (declared in `FIXTURE_APPEND_REPLACES`: the same measuring point, DefiLlama's fees summary, D3-5a) |
| Adds | nothing |

**Boros rows.** None is appended. The frozen dump already holds `boros_fees_usd` (DefiLlama `boros`) from 2025-09-08. Its rows equal the 12-04 dump's on all 348 shared days.

**The check.** On the 348 days 2025-10-30 .. 2026-10-12:

| | Sum |
|---|---|
| Parent `pendle` (frozen `fees_usd`) | 13,509,726 |
| V2 child `pendle-v2` (appended) | 12,881,038 |
| Boros (frozen `boros_fees_usd`) | 628,688 |
| Parent − V2 − Boros, worst day | 0 |

**Days now unknown.** The frozen dump holds 52 parent rows from 2025-09-08 to 2025-10-29 with no V2 read in the repository. They read unknown on the line. Keeping the parent there would count Boros twice. Using parent − Boros would be a figure no source gives.

## 3. The wiring

These are lane FR's staged lines (R42c block, item 3), checked and applied in the R42d lane BO block at the end of `config.py`:

- `FEES_TOTAL["Pendle"] = ("fees_usd", "boros_fees_usd")`. `fees_total_usd` holds a day only where both legs hold a row.
- `MASTER_FEES_OVERRIDE["Pendle"] = ("fees_total_usd", "Pendle V2 + Boros")` and `METRIC_ALIASES[("Pendle", "fees_usd")]`. Every fee cell reads the line.
- `REVENUE_SPLIT["Pendle"]["fees"]` is `fees_total_usd`. It is marked secondary, because the Boros leg is DefiLlama's. Revenue and holder revenue are unchanged (C16).
- `S13_COMPONENTS["Pendle"]` and `VALUE_FLOW_COMPONENTS["Pendle"]` show the two legs, V2 and Boros.
- **One addition.** `LAG_MATCHED["Pendle"]["follow"]` gains `fees_total_usd`. The gross payout ratio compares the buyback with fees cut at the buyback's last published day (R5.3). It read `fees_usd_lagm`. Without the cut on the line it read BLOCKED (holder value 68 days, fees 89). With it, it reads 0.696764512 as before. It is the same rule, lead and maximum lag.
- `R42C_FR_NOT_WIRED` drops Pendle Boros.

## 4. What moved

One build at head f5aa653 and one after, with `project_freeze.cells`, as of 2026-10-13.

| Cell | Before | After |
|---|---|---|
| Master · Fees Δ9m | −0.72137508 | BLOCKED — unequal coverage: Q0 covers 89 days, Q3 79 |
| Master · Trend master_fees_q0 | ▼ · −76%/yr (4Q) · 2/4 improved · QoQ −53.9% | – · NEW since Q-3 · 1/2 improved · QoQ −53.9% |
| Master · Trend master_fees_fdv_annualised | ▼ · −73%/yr (4Q) · 1/4 improved · QoQ −65.5% | – · NEW since Q-3 · 0/2 improved · QoQ −65.5% |

All three are declared in `FROZEN_MOVES["Pendle"]` with `declare_later_move`. No other cell of Pendle's 390 moves. No other project's cell moves.

**Why Q-3 moves.** Q-3 is 2025-10-19 .. 2026-01-16. Its first 11 days come before Jake's dump. Before this change they held the parent, which counts Boros once. Now they hold no V2 read, so the line covers 79 of 90 days.

**The alternative, for Jake.** A V2 read of 2025-09-08 .. 2025-10-29 would restore all three cells to a number. DefiLlama's `pendle-v2` serves it. A re-read from Jake's laptop, appended with the same file, would close it. No reader is needed. It was not fetched here.

## 5. Revenue: not replaced

The frozen dump's `revenue_usd` is the parent too. It is 603,030 above the V2 child over the 348 shared days. Under C16, Boros is never summed into revenue, so the frozen revenue headline holds Boros revenue that the live path no longer counts.

Replacing it would move Pendle's REVENUE Q0 ($1,742,878) and every cell built on it. Those are not Boros cells, so it was not done. Holder revenue is the same in parent and child on every day.

**For Jake:** replace the frozen `revenue_usd` with the V2 child through the same append file, with those moves declared, or leave it frozen.

## 6. Frozen projects and the guard

- `project_freeze` compare-all: 0 undeclared on all 18 frozen projects (result in section 7).
- Hyperliquid: `reader|A3 Revenue Buyback|Rank in A3` = 2 and `reader|Summary|Rank in archetype` = 2.
- `measuring_guard.py --compare tests/fixtures/guard_baseline.json`: see section 7.

## 7. Results

Two builds after this block, against the head build of f5aa653. The first was before the `LAG_MATCHED` line and the declarations; the second is the final one.

- **The head build (f5aa653).** It reads 0 undeclared on all 18 frozen projects, and Hyperliquid's rank is 2. Restoring the frozen dump had already brought the rank back.
- **The first build after.** Pendle moved 4 cells: the three in section 4, plus the gross payout ratio, which went to BLOCKED. The `LAG_MATCHED` line fixes the payout ratio.
- **The final build.** Pendle moves exactly the three declared cells. Every frozen project reads 0 undeclared: Aave, Aerodrome, Aethir, Chainlink, Ether.fi, Ethereum, Fluid, GEODNET, Hyperliquid, Maple, Morpho, Near, Pendle, Pyth, Sky, Solana, Uniswap and World Mobile. The gross payout ratio reads 0.696764512. Hyperliquid's A3 rank and archetype rank both read 2.
- **The applied record.** `{"Pendle": [{"file": "fixtures/append_pendle.json", "applied": true, "added": {}, "replaced": {"fees_usd": {"dump_rows": 400, "file_rows": 348, "dump_days_now_unknown": 52}}}]}`.
- **The guard.** It reports 1 violation, the expected head line: HEADLINE LOST Plume CP SUBSIDY COVER, 52.0546 before. Lane SC owns it. There is no Pendle BASIS line, so nothing is declared in `DECLARED_COMPONENTS` and the baseline is untouched.

## 8. Tests

- New: `tests/test_r42d_appends.py`, 10 tests. Seven cover the loader rules on a synthetic dump: add, range, undeclared replacement both ways, replacement, missing reason, empty replacement, duplicates, another dump, and `to_store` with its record. Three cover Pendle: the record, the parent = V2 + Boros check, and the wiring.
- Pins updated for this change:
  - `tests/test_r5_pendle.py`: the S13 fees metric is `fees_total_usd`, secondary; `LAG_MATCHED` follow gains `fees_total_usd`.
  - `tests/test_round_p2c6.py`: the headline Δ formula reads `fees_total_usd`. The real-dump P2c-6 test runs on the dump as Jake's store held it before Boros (no append, no Boros leg), because it pins that one-basis Δ equals the DefiLlama-only Δ.
- Also run, unchanged and passing: `test_round_p2c0`, `test_r22_lead`, `test_pr1_trends`, `test_round_d4`, `test_r22_plume`.

## 9. Open items

1. **Q-3's 11 days (section 4).** A V2 re-read of 2025-09-08 .. 2025-10-29 would restore Fees Δ9m and the two trends.
2. **Frozen revenue (section 5).** Jake decides.
3. **Live Δ columns.** On Jake's store, Pendle's Fees Δ columns that cross the D4-5 stitch compare on `COMPARISON_BASIS` `fees_usd_defillama`, which is V2 only. The other Δs read the line, V2 + Boros. Lane FR named this. The one-basis series needs a Boros leg (for example a `fees_total` of `fees_usd_defillama` + `boros_fees_usd`). That is a Jake decision. It does not show on the dumps, which have no stitch.
4. **Boros volume.** `boros_volume_usd` is in Jake's 12-04 dump from 2025-10-30 and not in the frozen dump. CP "Boros volume Q0" reads "no rows stored". It could be appended as a new series. It was not, because Jake named fees only.

### For lane FL (fee legs, `fixtures/r42d_fee_legs.json`)

- Put each project under `projects`, with `dump` copied from that project's frozen dump meta (`asof`, `dumped_at`).
- New leg series (for example a NEAR Perps or HyperEVM fees metric) go in as plain rows. They need no declaration.
- Cut rows to (as-of − `meta.days`) .. `meta.asof`. For the 2026-10-13 vintage, also stop at the last complete day the frozen dump read, normally 2026-10-12, or Q0 gains a day no frozen cell read.
- Add the file to `config.FIXTURE_APPENDS[project]` for each project in the file.
- Only a series the dump already holds needs `replaces` plus a `FIXTURE_APPEND_REPLACES` entry with why, decided and date.
- After the build, `project_freeze` prints what was applied. Declare every move.
