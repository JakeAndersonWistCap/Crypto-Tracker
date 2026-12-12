# charlie_tools: the accuracy audit

These tools check the Charlie-list headlines of the 20 projects from outside the build. They were written in the
weekend round of 2026-12-12 (lane 1). None of them builds a workbook. None of them writes to a store.

## Before you start

- Copy the store first. Pass the copy. Jake's live store is never opened in place.
- The workbooks are `token_metrics.xlsx` (the reader file) and `token_metrics_audit.xlsx` (the audit file). Pass the
  folder that holds both.
- The 20 project names are read from `docs/charlie_check.csv`.
- Give `--asof` when the build's as-of day is not the last day the store holds a price.
- The circulating basis is one switch. `--basis coingecko` is the supply rule of 2026-12-12. `--basis fec5861` is
  the per-project basis the build used at commit fec5861. Use `coingecko` on every build after the SUPPLY merge.

## One command for everything

```
python charlie_tools/run_all.py <store copy> <workbook folder> --out-dir <scratch folder> --basis coingecko --cg-markets <logs/charlie_cg_markets.json>
```

It runs steps 1 to 7 below in order and stops at the first failure. Each step writes a log in the scratch folder.
Add `--skip-network` to leave out steps 5 and 6.

## One command per step

| Step | Command | What it does | Output |
|---|---|---|---|
| 1 | `python charlie_tools/compare_workbook.py <db> <folder> --basis coingecko --out <csv>` | Runs the second calculation and compares it with the workbook's cells. It lists every gap over 0.1%. | a CSV, one row per project and headline |
| 1a | `python charlie_tools/recompute.py <db> --basis both --out <json>` | The second calculation alone. It reads the store only. | a JSON |
| 2 | `python charlie_tools/trace.py <db> <folder>` | Writes the chain behind each headline: cell, formula, Data rows, stored series, sources, first and last day, days of 90. | `docs/accuracy_trace.csv` |
| 3 | `python charlie_tools/sense_checks.py <db> <folder> --basis coingecko --out <csv>` | The sense checks on every project-day of the window. | a CSV of breaches |
| 4 | `python charlie_tools/series_health.py <db> --out <csv>` | Jumps, flat runs, gaps and stale series. | a CSV of findings |
| 5 | `python charlie_tools/fresh_read.py <db> --out-dir <folder>` | Re-reads the last 7 stored days from the public sources. Never CoinGecko. | `fresh_read_summary.csv`, `fresh_read_days.csv`, `fresh_read.json` |
| 6 | `python charlie_tools/outside_sources.py <db> --cg-markets <json>` | Refreshes the second outside source of each headline. | `charlie_tools/outside_sources.json` |
| 7 | `python charlie_tools/accuracy_audit.py <db> <folder> --basis coingecko` | Assembles the verdict table from steps 1 and 6 and the written causes. | `docs/accuracy_audit.csv` |

On Jake's laptop only, with his key:

| Step | Command | What it does |
|---|---|---|
| L1 | `python charlie_cg_markets.py` | One read of CoinGecko's markets. It writes `logs/charlie_cg_markets.json`, the file step 6 takes. |
| L2 | `python charlie_tools\fresh_read_keyed.py` | Re-reads the last 7 stored days of the CoinGecko series. It prints counts and the days more than 2% off. |

The laptop lines are in `docs/weekend_laptop_fresh_read.md`.

## The files

| File | What it is |
|---|---|
| `recompute.py` | The second calculation. Standard library and sqlite3 only. The project rules are the `RULES` table: data, with a one-line source on each rule. |
| `compare_workbook.py` | Step 1. The only place the second calculation meets the workbook. |
| `workbook_values.py` | Reads the headline cells of the two workbooks with openpyxl. |
| `trace.py` | Step 2. |
| `sense_checks.py` | Step 3. |
| `series_health.py` | Step 4. It reads the cadence of each series from `series_cadence.json`. |
| `fresh_read.py` | Step 5. It reads the repo's config for the DefiLlama slugs and the contract addresses. |
| `fresh_read_keyed.py` | Step L2. |
| `outside_sources.py` | Step 6. |
| `accuracy_audit.py` | Step 7. |
| `run_all.py` | The driver. |
| `make_series_cadence.py` | Copies the cadence facts from config into `series_cadence.json`. Rerun it when a cadence declaration changes. |
| `known_differences.json` | The written causes of the differences steps 1 and 7 list. Written by hand. |
| `sense_check_causes.json`, `series_health_causes.json` | The written causes of the breaches and findings of steps 3 and 4. Written by hand. |
| `outside_sources.json` | The outside figures, refreshed by step 6. Public figures only. |
| `series_cadence.json` | The cadence of each headline series, copied from config. |
| `build_csv.py`, `extract2.py`, `llama.py` | The scripts behind the first `docs/charlie_check.csv` of 2026-12-11. Kept as they were. |

## After every rerun, by hand

- Read step 1's `DIFFERS` lines. A line with no cause is new. Decide whether the build or the recomputation is wrong.
  Fix the rule in `recompute.py` where it is the recomputation. Write the cause in `known_differences.json` where it is
  the build or a declared rule.
- Remove any entry of `known_differences.json` that no longer applies. An entry with side `build` makes the verdict
  `wrong`, so a fixed bug must leave the file.
- Read the `unexplained` rows of steps 3 and 4 and write a cause where the repo's docs give one.

## What the second calculation does not rebuild

Some views are formed by the build from many stored legs. `recompute.py` marks those rows `partly independent` or
`not recomputed` and says why on the row. `docs/weekend_audit_prep.md` lists them.

After the SUPPLY merge the free-float rules in `RULES` must be read against `docs/supply_audit.md`. The `float`
entries hold the components as the build formed them at fec5861.
