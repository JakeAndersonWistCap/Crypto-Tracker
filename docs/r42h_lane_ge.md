# R42h lane GE: GEODNET emissions_tokens vs pool_release_tokens (Jake 2026-12-07)

## What Jake saw

- pool_release_tokens ends 2026-12-07 and misses one day of the last 100 (12-05).
- emissions_tokens ends 2026-12-02 and misses 12 days (11-11..11-12, 11-20..11-21, 11-27..11-28, 11-30..12-01, 12-03..12-06).
- Today's Run Log says "emissions_tokens: it IS pool_release_tokens, which produced nothing this run". pool_release_tokens stored rows in the same run.

## Cause

There are two parts.

1. The restatement only copied the run's own rows. `fetch._restate_metrics` writes emissions_tokens as a copy of pool_release_tokens. It looked only at rows read in the same run, and only at rows from the measured mining-wallet read (`balance_flow:mining_wallets_release`). A measured day that reached the store any other way never got its copy. That covers a run where the balance_flow tier stopped at its budget, the catch-up's balance_flow replay, and `--seed geodnet`, which stores rows with no derivation step at all. The workbook was not affected. `build_workbook._restatement_views` rebuilds the copy at read time from every stored day. The store was affected, and so is anything that reads it directly.
2. The derived fallback stored a part day. When the balance_flow read puts nothing in a run's frame, `_derive_pool_release` writes `derived:d_circulating-d_total` dated today. That is the 2026-12-07 row read at 09:17. It is a change between two CoinGecko readings. It is not a closed UTC day, and it carries unlocks, so emissions_tokens is right never to copy it. Two things follow. The "pool_release_tokens stored rows" in today's run were that derived row. And while a derived row is the series' newest row, the catch-up gives pool_release_tokens' holes the "derived" route instead of the balance_flow replay, so the measured days are not read back.

Without the store I cannot tell, day by day, which of Jake's 12 days hold a measured row with no copy (part 1) and which hold only a derived part-day row (part 2). Step R1 in the laptop block prints the source of each day.

## Fix (fetch/__init__.py, existing derivations only)

- `_restate_metrics` now also reads the store (`ctx["stored_long"]`, which the run and the catch-up already pass to `derive_written`). It copies every stored source day whose copy is missing or differs. It keeps the same `from_date` and `source_prefix`, so the derived fallback is still never copied. If the target column holds any stored row from another source, the store copy stands down. That is the build view's rule, and this run's rows are still copied as before. Days this run copies are not copied twice. When nothing is left to copy, the "produced nothing this run" line adds "Every stored pool_release_tokens day from balance_flow:mining_wallets_release is already restated."
- `_derive_pool_release` follows the partial-day rule the daily flows use (`config.drop_current_day`, `fetch/validate.py`). For a project whose pool_release_tokens is a measured UTC-day read (a `balance_flows` entry, which only GEODNET has), the derived row dated today is not stored. The skip line says so. The measured read stores the day once it has closed. A closed day is derived as before. Projects with no measured read (Chainlink, Hyperliquid, Aethir) are unchanged.
- No bound, tolerance or rule was loosened. Nothing is carried forward or guessed. No new reader or method was added.

Tests: `tests/test_r42h_geodnet_emissions.py` (5 new). These related tests also pass: the restatement, pool-release, derivation and catch-up tests in test_adapters, test_round_g4, test_round_g5, test_round_p3_4, test_review_ef6dc86 and test_r17_geodnet_aethir_plume (63 in all).

## Frozen cells

- The fixture `fixtures/real_geodnet.json` stops at 2026-10-13. It holds 379 emissions_tokens rows (`derived:=pool_release_tokens`, 2025-09-29..2026-10-12). It also holds 380 pool_release_tokens rows: 379 measured and one derived part day, 2026-10-13, read at 08:54. That is the same shape as Jake's 12-07 row.
- The build does not run either changed function. It derives emissions_tokens at read time (`_restatement_views`). So the fixture build is not affected.
- `python project_freeze.py --compare GEODNET` prints "GEODNET: 584 cells, 0 undeclared move(s)" (exit 0). No frozen cell moves, so none is declared.
- On Jake's store, the fill only adds emissions_tokens rows for days pool_release_tokens already measures. The workbook already showed those through the read-time view. The 12-07 derived row is replaced by the measured 12-07 once balance_flow reads that day.

## Laptop

`docs/r42h_laptop_block.md`: a lock check, a read-only check before, one GEODNET run (`--wait 60`) that fills the copies, and a read-only check after.
