# R42d lane GP — the guard no longer probes series the build forms from the dump

Jake 2026-12-04 (approved): "Change the guard so it doesn't put placeholder rows into a series the build forms from the
dump's own rows. Accept the two new BASIS lines for Plume's fees_usd and revenue_usd (placeholder to real), the same way
as the six in decision 4. Subsidy cover should then read 0.0707 on the guard build. Confirm no frozen project's
placeholders or cells move."

Follows lane SC (`docs/r42d_lane_sc.md`). Based on claude/post-freeze 1dd641b (lane BO's append-file skip kept).

## The change

`measuring_guard.formed_from_dump(p, have)` names the series the build forms from the dump's own rows, read from the
same config the build uses:

- the project's `fees_usd_from_native` target (`usd_metric`, default `fees_usd`; `build_workbook._native_fee_usd_views`),
  only when the dump holds the native series and `price_usd`;
- its `config.REVENUE_FROM_FEES` revenue target (`build_workbook._revenue_from_fees_views`), only when the fee series
  is held or itself formed.

`probe_rows` skips those, as it skips held (now including appended, lane BO) and view-only series. Nothing is hard-coded
to Plume. The build path is unchanged.

## Probe sets

Over all 20 guard dumps, `probe_rows` with and without the skip differ for one project only:

| Project | Removed from probes | Added |
|---|---|---|
| Plume | `fees_usd`, `revenue_usd` | none |

`formed_from_dump` also names Ethereum's `fees_usd_blockscout` and World Mobile's `own_chain_fees_usd`; neither was
probed (not in the project's stored metric list), so neither probe set moves. No frozen project's probe set changes.

## The baseline

`tests/fixtures/guard_baseline.json`, three hunks only (format kept: `json.dumps(indent=1, sort_keys=True)`, no trailing
newline):

- `bases["Plume|fees_usd"]`: `probe:fees_usd` → `derived:blockscout_stats:txnsFee*price`
- `bases["Plume|revenue_usd"]`: `probe:revenue_usd` → `derived:revenue_from_fees`
- `probed["Plume"]`: `fees_usd`, `revenue_usd` removed (`settlement_volume_usd`, `staking_apy_published` stay)

The bases are what the scratch `--write` showed. Recorded in config (block "ROUND 42d — LANE GP (guard probes)"):
`GUARD_REBASELINE_RECORD[("Plume", "bases: fees/revenue placeholder -> real (derived)")]`.

## Results

- Scratch `--write` (2026-10-13 build): Plume `CP | SUBSIDY COVER` = **0.07065857829135903** (lane SC's b2 to every digit).
- `measuring_guard.py --compare tests/fixtures/guard_baseline.json`: **0 violations**; 0 accepted losses; 0 declared
  renames; sanity lost_headlines 0 hits.
- `project_freeze.py --compare all`: **0 undeclared moves on all 18 frozen projects** (Aave 352 cells, Aerodrome 499,
  Aethir 614, Chainlink 496, Ether.fi 390, Ethereum 614, Fluid 370, GEODNET 584, Hyperliquid 633, Maple 377, Morpho 362,
  Near 629, Pendle 390, Pyth 350, Sky 499, Solana 423, Uniswap 489, World Mobile 454). Sanity check only; the build
  path is unchanged.
- Tests run: `test_round_g8::test_0_probe_rows_cover_every_stored_series_the_dump_lacks`,
  `test_pr1b_circ::test_round_1_renames_against_the_committed_guard_baseline`, `test_round_p2c0.py` — 13 passed.
  The guard test itself (`test_round_g8::test_0_measuring_point_guard_on_the_fixture_store`) is the `--compare` above.
  No pin tripped.

Scratch: `/tmp/claude-0/-home-user-Crypto-Tracker/e84ff2c6-8546-5133-82ff-742643596bbf/scratchpad/gp42d/`.
