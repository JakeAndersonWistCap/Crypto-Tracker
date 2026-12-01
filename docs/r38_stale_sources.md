# R38b task 9: the 50 stale-source warnings (Jake's done.txt, 2026-12-01). Diagnosis only, nothing changed.

`done_check.stale_sources` warns when a series is more than 7 days past its expected cadence. A series with no
declared cadence is judged **daily** (`done_check.py:506-512`). The fetch tiers run in parallel, each with its own
budget (`fetch/__init__.py:2337-2344`), so no step goes unreached because of its place in the order (no cause (b)).

**Split of the 50:**
- 40 are correct by design (d): wrong cadence assumed, or a closure done_check doesn't see.
- 3 are a run that doesn't finish (c): the NEAR lockups.
- 4 are a source that broke (a).
- 3 are World Mobile hand entries that are genuinely overdue.

| Source / step | Series | Last | Cause | Proposed fix (not made) |
|---|---|---|---|---|
| aero_leaf tier | `aero_leaf_{fees,incentives,unpriced_count}_*` × 7 chains (21) | 11-19 | (d) weekly epoch rows, stored when an epoch completes; the 11-26 epoch ends 12-03. The epoch rule (`config.py:22395`) doesn't list them, so they are judged daily | apply the epoch cadence (16 d) to the `AERO_LEAF_CHAINS` metrics |
| aero_v3_epoch | `voter_rewards_onchain_bribes_issuer_usd` | 11-19 | (d) the same; `issuer_bribes_metric` is missing from the epoch key set | add it to the key set |
| foundation buyback trace | `foundation_buyback_trace_{tokens,usd}` | 08-19 | (d) a fixed hand trace (`trace:` source) | skip `trace:` sources. Separately: the chain scan has never stored the 08-24 lock day |
| subsidy_targeting | `subsidy_fee_cover_pools`, `subsidy_emissions_to_covered_share` (10-08), `subsidy_emissions_usd` (10-15) | 10-08/15 | (a) the AERO migration (10-22) ended the legacy-Voter route; the v3 route is not wired | wire the v3 Voter route, or retire with "route ended 2026-10-22" |
| velo_history (archive_backfill only) | 12 `velo_*` | 10-21 | (d) the history ends the day before the merger by definition | declare it closed |
| aethir_pages `protocol/ecosystem` `totalStaked` | `stath_sophon_pool_tokens` | 11-02 | (a) probable: the page's other four fields still store, so one key stopped (unconfirmed, no run log here) | re-pin the key; retire it if the Sophon pool closed |
| Maple ISSUER_MINTS events | `issuer_mint_tokens` | 10-09 | (d) four mint events; the issuance rate has been 0 since 10-01 | exempt event lists / mark the programme ended |
| Maple | `pool_release_tokens` | 08-31 | (d) declared CLOSED, but old rows remain and `_closed` doesn't read `*_blocked` | add to `RETIRED_SERIES`, or honour the CLOSED status |
| near_lockups_weekly (Sunday task; daily fallback step 2b, **60-min cap**) | `near_lockup_{locked_staked,locked,unvested}_tokens` | 11-19 | (c) see below; plus a cadence bug: the series are documented weekly but judged daily | see below |
| NearBlocks `/v3/stats` (retired 10-13) | `noncirculating_nearblocks_tokens` | 10-13 | (d) a retired route; `_closed` doesn't see it | add to `RETIRED_SERIES` |
| Uniswap `--seed uni_retro_burn` | `one_off_burn_tokens` | 2025-12-27 | (d) a one-off event with a `tx:` source; only `one_off:` sources are skipped | skip when `config.one_off_event_note` matches |
| World Mobile `manual_overrides.csv` | `active_addresses`, `supply_units`, `utilisation_pct` | Feb/Mar | genuinely overdue hand entries (120-day bound) | Jake re-enters them from WM's latest public reporting, or moves them to a dated reference |

**NEAR lockups.**
- At the observed pace (362 lockups in 54 min) all 1,963 take about **4.9 h**, which is about six 60-minute daily
  slices.
- A pin is resumed for only 48 h (`check_offline_items.py:5639`, `:5795`), so each new pin discards the progress and
  the fallback never finishes.
- Today's run died at 54 minutes of this step, which fits the 60-minute cap.
- Neither Sunday task (11-22, 11-29) stored a read. The cause is unconfirmed; one candidate is a lock taken over after
  6 h while the task may run 8 h (RUNBOOK:3270).
- The "~1.5 h more" estimate is probably optimistic: about 4 h remain at the observed pace.
- The lockup reads hit the NEAR RPC (fastnear/near.org), not NearBlocks; NearBlocks only serves the cached list.

Proposed fixes:
- Run it by hand outside the daily run: `python near_lockups_weekly.py --force`.
- Keep progress across a new pin.
- Raise the step's cap, or let it use what's left of the run budget.
- Set `LOCK_MAX_H` to at least the 8 h `LimitHours`.
- Declare the series weekly in done_check.

**One done_check change clears most of the 40 (d):**
- epoch cadence for `aero_leaf_*` and `issuer_bribes_metric`;
- skip `tx:` / `trace:` sources;
- honour the closures already declared in config;
- declare the NEAR lockups weekly.

That would leave NEAR lockups (3), subsidy targeting (3), Aethir Sophon (1) and World Mobile (3).
