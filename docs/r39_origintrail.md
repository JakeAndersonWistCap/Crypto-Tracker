# R39 - OriginTrail (TRAC): the done-check cells (2026-12-01)

Code: config block "ROUND 39 - ORIGINTRAIL" (end of config.py); three keyed lines of shared code (below); laptop
check `r39_trac_store_check.py`. Dates are REVIEW dates proposed in R39 for Jake to confirm:

| Constant | Date | Why this date |
|---|---|---|
| TRAC_LAPTOP_BY | 2026-12-08 | one laptop fetch stores the chain series; a week, as World Mobile's WM_LAPTOP_BY |
| TRAC_LIST_BY | 2027-01-31 | Jake's call on an OriginTrail issuer wallet list (unlocks, insiders) and on the S13 split; the shared R39 date |

## Why Jake's live list differs from the repo dump

The repo dump (fixtures/real_origintrail.json, as-of 2026-10-13) holds every OriginTrail chain series: fees_usd /
revenue_usd / trac_staker_rewards_usd 2026-06-23..2026-10-13, locked_tokens 2026-09-08..2026-10-13. On it, B1, B2
and B3 were never blockers. Jake's live store (as-of 2026-12-01) holds none of them: the cells read "no rows stored".
The route that fills them already exists: `fetch/origintrail.py`, tier `origintrail_chain` (R24), keyless Base + Gnosis.

**Likely cause (to confirm with the store check):** run here keyless on 2026-12-01, the tier took **507 s**, and
its budget is 240 s (`fetch/__init__.TIER_BUDGET_S["origintrail_chain"]`). The run stored locked_tokens (1 row) and
4 days (2026-11-27..2026-11-30) of each flow series: the Base window is 1,800,000 blocks, about 4 days.
The budget is unchanged in code: raising it is Jake's call. The command below raises it for one run through the
existing `TOKEN_METRICS_BUDGET_<TIER>` environment override.

## Per cell

Before = the repo-dump list (r39/before_OriginTrail.txt) or Jake's live list ("live"). After = the scratch build on the
repo dumps (as-of 2026-10-13), or, for live-only cells, what the cell reads on a store with no rows.

| Cell | Before | After | Class / clear-by | Why |
|---|---|---|---|---|
| B1 Summary Revenue / Protocol revenue annualised (live) | n/a "no revenue figure" | n/a, BLOCKED (series status from SERIES_PENDING revenue_usd) | blocked, 2026-12-08 | the route exists (chain fees x price); the laptop run stores rows, which clears it. DefiLlama has no OriginTrail adapter (below) |
| B1 Revenue growth (live) | n/a "no daily revenue series" | n/a, BLOCKED text first (`_period_formula_cell` reads SERIES_PENDING) | blocked, 2026-12-08 | same. After the laptop run, growth needs two full windows of daily rows. The live store cannot be back-filled by an existing route (the `--dump` route writes the fixture only), so growth may stay n/a "history" after the rows land |
| B1 Fees ÷ FDV, Revenue ÷ market cap (live) | n/a | n/a, BLOCKED (fees_usd / revenue_usd SERIES_PENDING; @rev_mcap reads it) | blocked, 2026-12-08 | same |
| B2 Holder value yield, Net holder yield (live) | n/a "holder_value_revenue_usd (q0): no rows stored" | n/a, BLOCKED (SERIES_PENDING holder_value_revenue_usd names the view and its missing input) | blocked, 2026-12-08 | already wired as a view (below); no row is invented |
| B3 Free float (live) | n/a "a component is not read: locked_tokens" | n/a, "locked_tokens (staked / locked): BLOCKED, clears by 2026-12-08 ..." | blocked, 2026-12-08 | free_float names the leg with its SERIES_PENDING text (keyed) |
| Lock rate (live) | n/a | reads locked_tokens's status (BLOCKED, SERIES_PENDING) | blocked, 2026-12-08 | same leg |
| Rank in archetype (live) | unranked | follows the key (net holder yield, B2) | 2026-12-08 via the key | on the repo build it reads "4 in A2 Coordination" |
| A2 Total dilution, % of float a year | rule-3 "no non-circulating wallet set" | n/a "Not formed on this tab ... the unlock leg is not measured ... BLOCKED, clears by 2027-01-31" | blocked, 2027-01-31 | UNLOCK_LEG_PENDING (R38b hook) |
| CP Unlocks Q0 (tokens) | rule-3 "no non-circulating wallet set" | n/a — BLOCKED, clears by 2027-01-31 — OriginTrail's unlock leg ... | blocked, 2027-01-31 | same |
| Summary Total dilution, % of float / tokens a year; Comparison Total dilution % | n/a "No outflow ... has a series" | n/a "BLOCKED, clears by 2027-01-31 ... so OriginTrail's total dilution is not formed: its only outflow is the unlock leg ..." | blocked, 2027-01-31 | reader.blank_reason, keyed by UNLOCK_LEG_PENDING |
| Summary / Comparison Net float pressure | n/a "no outflow category" | n/a — net float pressure: BLOCKED, clears by 2027-01-31 ... | blocked, 2027-01-31 | build_workbook nfp, keyed by UNLOCK_LEG_PENDING |
| Comparison Insider share of stake (+ CP) | not wired | MISSING E — needs issuer wallet list (Jake): BLOCKED, clears by 2027-01-31 ... | blocked, 2027-01-31 | shared insider pattern |
| E: Fees / Revenue / Holder revenue (S13) 90 days, Holder share (S13) (+ CP four) | "not yet split" (not an allowed code) | n/a — BLOCKED, clears by 2027-01-31: ... | blocked, 2027-01-31 | shared S13 pattern; no REVENUE_SPLIT route on file |

Counts on the repo-dump build: **before 12 blockers (NOT READY) -> after 0 (OriginTrail | READY)**. Freeze compare:
all 14 frozen projects 0 undeclared.

## B1 - is there a revenue route?

- **Chain (existing, wired).** revenue_usd = fees_usd = `trac_publish_fees_tokens` (EpochStorageV8
  TokensAddedToEpochRange, Base + Gnosis, PCA settlements kept out) x the day's price; in `extra_metrics` since R24.
  This is the only route. The PCA schedule (`trac_pca_schedule_tokens`) stays out of revenue (R36/R37).
- **DefiLlama (checked 2026-12-01, keyless).** api.llama.fi has no robots.txt (it answers "Route not found").
  `/protocols` (9,147 entries) and `/overview/fees` (3,359) hold no OriginTrail / TRAC / DKG entry, so the existing
  DefiLlama route has nothing to wire for it, and `defillama_fees_slug` stays None.

## B2 - the holder value view and its Q0 rows

The pattern already exists: `HOLDER_VALUE["OriginTrail"] = {"distributed_extra": ("trac_staker_rewards_usd",),
"extra_credit_share": {"trac_staker_rewards_usd": 0.45205}}` (R24 + R38). `build_workbook._holder_value_views` forms
each day: holder_value_revenue_usd = trac_staker_rewards_usd x 0.45205 (credited), and holder_value_other_usd = the
rest (recorded, NOT credited). It is a view over the stored claims. No row is stored or invented. There is nothing to
wire; the live gap is the missing input (B1/B3's laptop run).

The rows below are the build's own: captured from `_holder_value_views` during the R39 scratch build on the repo
dumps (source `derived:holder_value[revenue-funded]`), Q0 = 2026-07-16..2026-10-13, 90 of 90 days held. Sum
**$71,588.74** credited of $158,364.65 claims, which equals R38's $71,589. Every row is the claim x 0.45204998887528924
exactly (max deviation 0.0). Net holder yield on the build = holder value yield (no dilution term: ZERO_NEW_SUPPLY) =
0.199% (R38).

| Date | trac_staker_rewards_usd (stored) | holder_value_revenue_usd (view, credited) | holder_value_other_usd (view, recorded) |
|---|---:|---:|---:|
| 2026-07-16 | 0.00 | 0.00 | 0.00 |
| 2026-07-17 | 0.00 | 0.00 | 0.00 |
| 2026-07-18 | 0.00 | 0.00 | 0.00 |
| 2026-07-19 | 0.00 | 0.00 | 0.00 |
| 2026-07-20 | 0.00 | 0.00 | 0.00 |
| 2026-07-21 | 0.00 | 0.00 | 0.00 |
| 2026-07-22 | 0.00 | 0.00 | 0.00 |
| 2026-07-23 | 0.00 | 0.00 | 0.00 |
| 2026-07-24 | 0.00 | 0.00 | 0.00 |
| 2026-07-25 | 0.00 | 0.00 | 0.00 |
| 2026-07-26 | 0.00 | 0.00 | 0.00 |
| 2026-07-27 | 0.00 | 0.00 | 0.00 |
| 2026-07-28 | 0.00 | 0.00 | 0.00 |
| 2026-07-29 | 0.00 | 0.00 | 0.00 |
| 2026-07-30 | 0.00 | 0.00 | 0.00 |
| 2026-07-31 | 0.00 | 0.00 | 0.00 |
| 2026-08-01 | 0.00 | 0.00 | 0.00 |
| 2026-08-02 | 0.00 | 0.00 | 0.00 |
| 2026-08-03 | 0.00 | 0.00 | 0.00 |
| 2026-08-04 | 0.00 | 0.00 | 0.00 |
| 2026-08-05 | 0.00 | 0.00 | 0.00 |
| 2026-08-06 | 0.00 | 0.00 | 0.00 |
| 2026-08-07 | 9,919.16 | 4,483.96 | 5,435.20 |
| 2026-08-08 | 0.00 | 0.00 | 0.00 |
| 2026-08-09 | 0.00 | 0.00 | 0.00 |
| 2026-08-10 | 0.00 | 0.00 | 0.00 |
| 2026-08-11 | 0.00 | 0.00 | 0.00 |
| 2026-08-12 | 0.00 | 0.00 | 0.00 |
| 2026-08-13 | 0.00 | 0.00 | 0.00 |
| 2026-08-14 | 0.00 | 0.00 | 0.00 |
| 2026-08-15 | 0.00 | 0.00 | 0.00 |
| 2026-08-16 | 0.00 | 0.00 | 0.00 |
| 2026-08-17 | 0.00 | 0.00 | 0.00 |
| 2026-08-18 | 0.00 | 0.00 | 0.00 |
| 2026-08-19 | 0.00 | 0.00 | 0.00 |
| 2026-08-20 | 0.00 | 0.00 | 0.00 |
| 2026-08-21 | 0.00 | 0.00 | 0.00 |
| 2026-08-22 | 0.00 | 0.00 | 0.00 |
| 2026-08-23 | 0.00 | 0.00 | 0.00 |
| 2026-08-24 | 0.00 | 0.00 | 0.00 |
| 2026-08-25 | 0.00 | 0.00 | 0.00 |
| 2026-08-26 | 0.00 | 0.00 | 0.00 |
| 2026-08-27 | 0.00 | 0.00 | 0.00 |
| 2026-08-28 | 0.00 | 0.00 | 0.00 |
| 2026-08-29 | 0.00 | 0.00 | 0.00 |
| 2026-08-30 | 0.00 | 0.00 | 0.00 |
| 2026-08-31 | 0.00 | 0.00 | 0.00 |
| 2026-09-01 | 0.00 | 0.00 | 0.00 |
| 2026-09-02 | 0.00 | 0.00 | 0.00 |
| 2026-09-03 | 0.00 | 0.00 | 0.00 |
| 2026-09-04 | 0.00 | 0.00 | 0.00 |
| 2026-09-05 | 0.00 | 0.00 | 0.00 |
| 2026-09-06 | 36,948.03 | 16,702.36 | 20,245.67 |
| 2026-09-07 | 0.00 | 0.00 | 0.00 |
| 2026-09-08 | 0.00 | 0.00 | 0.00 |
| 2026-09-09 | 0.00 | 0.00 | 0.00 |
| 2026-09-10 | 0.00 | 0.00 | 0.00 |
| 2026-09-11 | 0.00 | 0.00 | 0.00 |
| 2026-09-12 | 0.00 | 0.00 | 0.00 |
| 2026-09-13 | 0.00 | 0.00 | 0.00 |
| 2026-09-14 | 0.00 | 0.00 | 0.00 |
| 2026-09-15 | 0.00 | 0.00 | 0.00 |
| 2026-09-16 | 0.00 | 0.00 | 0.00 |
| 2026-09-17 | 0.00 | 0.00 | 0.00 |
| 2026-09-18 | 0.00 | 0.00 | 0.00 |
| 2026-09-19 | 0.00 | 0.00 | 0.00 |
| 2026-09-20 | 0.00 | 0.00 | 0.00 |
| 2026-09-21 | 0.00 | 0.00 | 0.00 |
| 2026-09-22 | 0.00 | 0.00 | 0.00 |
| 2026-09-23 | 0.00 | 0.00 | 0.00 |
| 2026-09-24 | 0.00 | 0.00 | 0.00 |
| 2026-09-25 | 0.00 | 0.00 | 0.00 |
| 2026-09-26 | 0.00 | 0.00 | 0.00 |
| 2026-09-27 | 0.00 | 0.00 | 0.00 |
| 2026-09-28 | 0.00 | 0.00 | 0.00 |
| 2026-09-29 | 0.00 | 0.00 | 0.00 |
| 2026-09-30 | 0.00 | 0.00 | 0.00 |
| 2026-10-01 | 0.00 | 0.00 | 0.00 |
| 2026-10-02 | 0.00 | 0.00 | 0.00 |
| 2026-10-03 | 0.00 | 0.00 | 0.00 |
| 2026-10-04 | 0.00 | 0.00 | 0.00 |
| 2026-10-05 | 0.00 | 0.00 | 0.00 |
| 2026-10-06 | 88,109.69 | 39,829.98 | 48,279.70 |
| 2026-10-07 | 23,387.78 | 10,572.44 | 12,815.33 |
| 2026-10-08 | 0.00 | 0.00 | 0.00 |
| 2026-10-09 | 0.00 | 0.00 | 0.00 |
| 2026-10-10 | 0.00 | 0.00 | 0.00 |
| 2026-10-11 | 0.00 | 0.00 | 0.00 |
| 2026-10-12 | 0.00 | 0.00 | 0.00 |
| 2026-10-13 | 0.00 | 0.00 | 0.00 |
| **Q0 sum (90 rows)** | **158,364.65** | **71,588.74** | **86,775.91** |

## B3 - the free-float component

`locked_tokens` = TRAC `balanceOf` of the stake contracts, resolved through each V10 Hub:

| Chain | Contract | Address | TRAC, 2026-12-01 19:47 UTC |
|---|---|---|---:|
| Base (block 64,820,360) | V8 StakingStorage | 0x57307c87e95a372c5d94bcc372bb7304505a739d | 67,858.05 |
| Base | V10 ConvictionStakingStorage | 0xdc4c66f906a054e0dddfee1cef7bd3b26a677b1d | 30,467,542.90 |
| Gnosis (block 49,568,973) | V8 StakingStorage | 0x03dbabd10c2e99c9f4cb5f18a6635545ef526386 | 288,558.78 |
| Gnosis | V10 ConvictionStakingStorage | 0xdc4c66f906a054e0dddfee1cef7bd3b26a677b1d | 64,644,785.51 |
| **Total** | | | **95,468,745.23** |

The read is keyless (Base through the config list, which includes base.gateway.tenderly.co, and rpc.gnosischain.com).
It is not on Ethereum and does not need Alchemy. NeuroWeb's V8 stake is not read: no StakingStorage address is
confirmed, and the source text says so. For comparison, the dump's last row was 94,767,673.17 (2026-10-13).
Indicative float on CoinGecko's 447,274,118 circulating: 351,805,373 TRAC (no issuer or held-buyback leg is declared).
This is not stored. Storing it needs the laptop run below.

## B4 - the unlock leg (was rule 3)

TRAC's supply is fixed, so unlocks are its only possible outflow, and they happen. The R37 Trace Labs treasury chain
(MultiSigWallet 0x386814732655e06ceabdb1aa6014bac9cf5ebbd4 -> 0x801e8f44f01ee5cf0318593715391a465cedc100 ->
MultiSigWallet 0x5624de5ccde31a5de34eba0eddca961eb7509283 -> 0x23f07327ed7fe426daa85beee7f3dc8f770e48a2) released
8,114,259 TRAC on 2026-05-08. CoinGecko's circulating leaves 52,725,882 TRAC outside, and no first-party list says
where they are. On 2026-12-01 (Ethereum block 26,537,455, keyless eth_call) the traced chain holds only 2,147,143
TRAC: 0x5624 2,025,741, 0x23f0 121,402, and 0x3868, 0x801e and 0x599c 0. The set behind the 52.7M is not found.
UNLOCK_LEG_PENDING says this, with Jake's decision on the issuer wallet set as the clear-by (2027-01-31). The same
missing list blocks the insider share.

## Shared code touched (each keyed by a config hook, so the frozen projects cannot move)

- `reader.blank_reason`: a blank Summary/Comparison total dilution of a project in UNLOCK_LEG_PENDING (with no unlock
  leg) reads the BLOCKED text. This was World Mobile's A-tab branch, extended to the "outflows" headers.
- `build_workbook` nfp: the "no total dilution" text of net float pressure is the UNLOCK_LEG_PENDING text, where one is
  declared.
- `free_float.views`: a missing or stale leg that has a SERIES_PENDING entry names it (date first). No World Mobile
  float leg is in SERIES_PENDING.

## Laptop (PowerShell, in the repo folder)

    git pull
    python r39_trac_store_check.py
    $env:TOKEN_METRICS_BUDGET_ORIGINTRAIL_CHAIN = "900"; python token_metrics.py --project OriginTrail
    python r39_trac_store_check.py
    python done_check.py --verbose | Select-String "OriginTrail" -Context 0,40

What each prints and what to paste back:

1. First `r39_trac_store_check.py`: [1] per series a row count and date range, or `NO ROWS`; [2] fetch_status
   for origintrail_chain; [3] the last 8 run_log lines of the tier. Paste all of it. Expected: NO ROWS for the chain
   series, and a run_log line saying the tier timed out or failed.
2. The fetch: about 9 minutes for this tier (507 s here). The Run Log should show origintrail_chain `ok`, with
   `locked_tokens = ~95.5M TRAC` and `trac_publish_fees_tokens: 4 days to <yesterday>`.
3. Second `r39_trac_store_check.py`: paste it. Expected: locked_tokens 1 row dated today, and about 4 rows of each
   flow series to yesterday.
4. done_check: paste the OriginTrail block. B1/B2/B3/Lock rate should then read numbers (Q0 covers only the days
   stored). Revenue growth may read n/a (history) until two windows are held.

If the run log says the tier still timed out at 900 s, paste its message. Raising the budget in code
(`TIER_BUDGET_S["origintrail_chain"]`) is then Jake's decision.

## Not done

- No backfill of the live store's Q0: no existing route writes past chain reads into metrics.db for OriginTrail (the
  `--dump` route builds the fixture only). Revenue growth and the Q0 coverage of the live cells depend on daily runs.
- The 240 s tier budget is not changed. One live run was measured at 507 s here.
- The live-only cells (B1, B2, B3, Lock rate, Rank) were not rebuilt on a store with no rows (one build allowed).
  Their BLOCKED texts come from the same SERIES_PENDING hook World Mobile uses (R38b).
