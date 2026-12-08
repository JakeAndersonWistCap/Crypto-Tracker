# R44 lane PL: Plume off A1, onto A3 "vault revenue not reaching holders" (2026-12-08)

Jake 2026-12-08 (R44 B10): "Move Plume to A3 'vault revenue not reaching holders', and remove its FROZEN_REVISABLE
entry. Before committing: wire Plume's stored vault_deposits_usd as its protocol TVL so Master and Business don't go
blank; and fix the odd A3 cells you flagged."

This doc shows Plume's cells after the move. It is committed on the lane's branch and not merged. The parent session
holds the merge until Jake has seen the cells.

## Short answer

- Plume reads A3 "vault revenue not reaching holders". Its key reads 0.0 with the label. It is unranked, as before.
- Plume has 339 cells before and 370 after. 317 cells move: 135 A1 cells go, 166 A3 cells come, 16 cells change.
- Every move is declared in `tests/fixtures/frozen_moves_r44_pl.json`, loaded by `config._load_r44_pl_moves`. Each why
  cites "Jake 2026-12-08 R44 B10".
- `python project_freeze.py --compare all` reads 0 undeclared moves on all 20 frozen projects. The other 19 move 0
  cells.
- Plume's TVL now reads its Nest vault deposits: **$234,456,914** on 2026-12-07, its last stored day. Before, it read
  the chain's TVL, $583,463. This is a declared handover.
- The four odd A3 cells are fixed for Plume (section 3). The −1/−2/−3 qtr cells still read "blocked", and now say what
  blocks and until when.
- One generic problem is reported and not changed. "Programmed or discretionary" reads "yes" or "no" on every A3
  project. Relabelling it would move 15 other frozen projects.

## 1. The move

The prototype from docs/r43_lane_os.md section 5 is committed as it was built, at the end of `config.py` (block "ROUND
44 — LANE PL").

- `ARCHETYPES_R20["Plume"] = [3]`. `ARCHETYPES_NO_CHANGE_R20` no longer holds Plume.
- `ARCHETYPE_STATUS["Plume"] = {3: "vault revenue not reaching holders"}`.
- `ARCHETYPE_STATUS_WHY[("Plume", 3)]` cites Jake 2026-12-07 and 2026-12-08.
- `FROZEN_REVISABLE.pop("Plume")`. Left in, its Summary pattern would let the A3 key and rank move undeclared until
  2027-05-31.
- `apply_archetypes_r20()` runs again. Plume reads `archetypes` [3] and `metric_archetypes` [1]. No series is dropped.

One more line was needed outside config. The DefiLlama RWA read (`fetch/llama.py`, `rwa()` and its `part="all"` call)
chose its chains by the display tags. Off A1, Plume's `rwa_defillama_usd` would have stopped being read on the live run.
It is Business slot 2. The read now uses `metric_archetypes`, the tags the series are read under. `preflight.py` lists
the route the same way. Only Plume differs between the two tag sets among projects with a chain, so no other project's
reads change. `tests/test_r18_plume.py` caught this.

## 2. Plume's TVL: the vault deposits

- Master's TVL column is "chain for A1 names, protocol otherwise". Off A1, Plume reads `protocol_tvl_usd`. Plume has no
  DefiLlama protocol listing, so it went blank.
- The route is the existing one definition per project rule (G13 2): `METRIC_ALIASES[("Plume", "protocol_tvl_usd")] =
  "vault_deposits_usd"`. Every cell of Plume's row that reads protocol TVL reads the stored vault deposits. No new
  reader.
- The reader's TVL cells chose their series by `reader._tvl_metric`, which did not apply the alias. It now does, as
  `Refs.D` does on Master's row. No other project has a TVL alias, so nothing else moves.
- Plume's TVL at its as-of: **$234,456,914** (vault_deposits_usd, 2026-12-07). Plume's dump is as-of exempt and read to
  2026-12-07.
- TVL change over the selected period (90 days): **+57.0%**. Summary "What changed" now reads "TVL +57%". Before it
  read "TVL −77%", the chain's TVL.
- TVL change at constant prices and at start-of-window prices read "not wired". No token breakdown exists for the
  vaults.

### The declared handover

Plume had a TVL source before: the chain's TVL (`tvl_usd`, DefiLlama chain "Plume Mainnet"). So this is a change of
measuring point. It is declared in `config.R44_PLUME_TVL_HANDOVER` and in Plume's `metric_labels["protocol_tvl_usd"]`,
which Master's TVL cell carries as its note.

- From: `tvl_usd`, DeFi deposited in apps on Plume's chain. $583,463 on 2026-12-07.
- To: `vault_deposits_usd`, deposits in Plume's own Nest vaults on every chain. $234,456,914 on 2026-12-07.
- These are different quantities. No row is rewritten. The chain series stays stored.
- The vault figure counts a vault holding another vault's shares in both (R42b).

## 3. The four odd A3 cells

### 3.1 "Programmed or discretionary": yes → n/a — not documented

**After:** "n/a — not documented (no fee split on file says whether it is contract-enforced)".

- Why it read "yes": Plume's fee split (2026-09-14) carried `programmed: True` beside a 0.0 share with status n/a.
- No source says any split is contract-enforced. Plume's docs describe revenue sharing as being explored. There is no
  programme to enforce.
- Unknown is never guessed. So it now reads as Ethereum's and Uniswap's do where nothing documents it.
- The fix is Plume's config only: `PROJECT_BY_NAME["Plume"]["fee_split"]["programmed"] = None`.

**Not fixed, reported:** the header asks "programmed or discretionary" and every A3 project answers "yes" or "no". That
is the audit's "Programmed?" answer copied under a reworded header. A generic relabel (yes to programmed, no to
discretionary) would move this cell on 15 other frozen projects: Aave, Aerodrome, Aethir, Hyperliquid, Morpho, Near and
Pendle read "yes"; Chainlink, Ether.fi, Fluid, GEODNET, Maple, Pyth, Sky and World Mobile read "no". Per the brief I
stopped there. It needs Jake's word and 15 declared moves.

### 3.2 "To holders ÷ new supply, −1/−2/−3 qtrs": blocked, now with what blocks and until when

**After:** the three cells still read "blocked". Each comment now ends with an "Until when" line.

- What blocks: the key's new-supply side sums outflows (a), (b), (c) and (e). Outflow (c), the points airdrops' claims
  (`plume_airdrop_claims_tokens`, read from Hedgey's ClaimCampaigns), is held from 2026-05-11. Each earlier quarter's
  window starts before that day, so its coverage is unequal. The −3 qtr window also starts before outflow (e)'s first
  day (2026-01-21, the insider cliffs).
- Until when, on the build's as-of (2026-10-13):

| Cell | Blocked by | Forms from the as-of |
|---|---|---|
| To holders ÷ new supply, −1 qtr | outflow c held from 2026-05-11 (66 of 90 days) | 2026-11-06 |
| To holders ÷ new supply, −2 qtrs | outflow c (0 of 90 days) | 2027-02-04 |
| To holders ÷ new supply, −3 qtrs | outflow c (0 of 90 days), outflow e (0 of 90 days) | 2027-05-05 |

- The date is the as-of from which the whole window lies on the youngest input's held days. Window start = as-of −
  (k + 1) × 90 + 1. Each cell forms then if the series is still read.
- The fix is generic: `reader._key_quarter_until` adds the line to any past key quarter blocked by unequal coverage
  whose youngest input starts after the window opens. It changes comments only. No frozen cell value moved on any
  project. The same line now also appears in the comments of such cells on Sky, Aave, Pyth, World Mobile and Aethir
  (A3), and Aethir (A4).
- The value stays the code "blocked". The reader's dated code, "history filling - forms on", is kept for windows of a
  year or more (`config.HISTORY_FILLING`). A 90-day window does not qualify, and that rule was not loosened.
- On Jake's live store the as-of is past 2026-11-06. So the −1 qtr cell should form there, if outflow (c) is held from
  2026-05-11 on the store as on the dump.

### 3.3 "Total dilution, % of float a year": n/a → 0.372, now equal to Summary's

**After:** A3 **0.372025382**. Summary "Total dilution, % of float": **0.372025382**. They agree on the same series.

- Why A3 read n/a: A3's total dilution is emissions + unlocks. Its unlock leg is the fall of a declared non-circulating
  wallet set, and Plume declares none. So the leg was unknown and the cell was not formed.
- Summary's is every outflow, (a) + (b) + (c) + (e), annualised, ÷ the free float. (d) and (f) are not declared for
  Plume.
- Which is right: Summary's. Plume's supply is pre-minted, so everything entering its float is a release from the 10bn,
  and the outflows measure all of it. A3's n/a was not a different answer. It was an unformed one.
- Now A3 reads its emissions and unlocks from the same outflow series (3.4), so its total is the same sum.

### 3.4 "Emissions, last 90 days" and "Unlocks, last 90 days": by design → the wired outflows

**After:**

| Cell | Before | After |
|---|---|---|
| Emissions, last 90 days (tokens) | by design | 7,024,974.97 |
| Unlocks, last 90 days (tokens) | by design | 627,193,952 |
| Unlocks, % of free float a year | by design | 0.367903009 |
| Emissions in force, a year (tokens) | by design | n/a |

- Why they read "by design": A3's emissions default to `emissions_tokens`, which Plume does not carry and its fixed
  supply declares 0. Its unlock leg needs a wallet set (3.3).
- Emissions now read Plume's outflows (a) staking rewards + (b) Merkl incentives + (c) airdrop claims:
  246,307 + 6,677,459 + 101,208 tokens over 90 days. The hook is `ABSORPTION_EMISSIONS["Plume"]`, Aerodrome's. Pendle's,
  Morpho's and Fluid's A3 emissions are their incentive emissions (b) the same way, and Sky's its (c).
- Unlocks now read outflow (e), the insider and ecosystem / foundation releases. The hook is
  `METRIC_ALIASES[("Plume", "unlock_release_tokens")] = "outflow_e_tokens"`. `config.has_unlock_leg` now also counts a
  project that declares its own unlock series that way. Only Plume does.
- Emissions in force reads n/a with the house reason: no scheduled rate is declared, so the rate in force is the
  measured one.

Cells that move with these, all on Plume's row:

- Net absorption, implied (tokens): 0.0 → −7,024,974.97 (implied buyback 0 less the emissions).
- Retired ÷ (emissions + unlocks): n/a → by design. Its −1/−2/−3 qtrs: n/a → blocked.
- CP "Unlocks Q0 (tokens)": n/a → 627,193,952.
- Audit A3: UNLOCK DILUTION Q0, Unlock dilution %, TOTAL DILUTION and Net absorption incl. unlocks now exist.

## 4. Plume's key cells after the move

- Summary Archetypes: "A3 vault revenue not reaching holders". Archetype key: 0.0, with the label. Rank: unranked.
- A3 key (Revenue to holders ÷ new supply): 0.0. Holder value yield 0.0. Payout ratio 0.0.
- Revenue base, 90 days: $6,298.78. Fees, 90 days: $2,505,750.78.
- The 0 is measured: Plume's holder revenue is a declared 0 (`HOLDER_VALUE["Plume"]["none"]`).
- Master and Business TVL: $234,456,914 (vault deposits).
- Summary total dilution 0.372 and A3 total dilution 0.372.

## 5. What the tests asked for

- `tests/test_r18_plume.py`: the RWA read had dropped Plume off A1. Fixed in `fetch/llama.py` and `preflight.py`
  (section 1).
- `tests/test_alignment.py`: Plume's A3 "Buyback destination" read a bare "n/a". It now reads "n/a — no buyback
  programme declared: no Plume revenue reaches holders" (`config.ATTRIBUTE_TEXT`, as Morpho's in R20). The two cells,
  audit and reader, are among the 166 added A3 cells and are declared with this text.
- `tests/test_alignment.py`: the coverage audit judged Plume's TVL and unlock cells "MATCHES-SPEC no", because they read
  the aliased series. `coverage_audit.py` now counts a project's declared alias of a SPEC input as that input. Only
  Plume's matches change. The Coverage tab is not frozen.

## 6. Checks

- `python project_freeze.py --compare all`: all 20 frozen projects 0 undeclared. Plume 370 cells. The other 19 read the
  same cell counts as before and move 0 cells.
- Tests ran file by file on this branch. Disk and memory were shared with other lanes.
  - Passed: test_pr1_freeze 21, test_alignment 8, test_final_round 40, test_real_dumps 18, test_signoff_fixtures 76,
    test_round_p2e2 13, test_overnight_ab5f2a9 16, test_pr1_status 18, test_r18_plume 17, test_r22_plume 8,
    test_r42c_plume_deposits 2, test_r17_geodnet_aethir_plume 16, test_round_g17 17, test_round_g18 15, test_phase2 7,
    test_trajectory 12, test_decisions_6f8c86c 17, test_fix_round_2 15, test_fix_round_3 55.
  - test_r20_arch: 33 passed and 2 failed on Plume's old A1 tags and labels. Both repinned. The repinned tests pass when
    called directly; pytest then refused to start for lack of disk space.
  - test_highlights: 40 passed, 3 errors "No space left on device". Not a code failure. Not rerun.
  - test_adapters: not run. Its 666 tests need 3 GB free under the suite's disk guard, and the disk held 2 GB or less.
  - The other files that name Plume, A3 or archetypes were not run in this lane. A first parallel run lost its workers to
    the shared memory limit.
- Repinned only where a pin asserted Plume's old A1 placement, each with the old value in a comment:
  `tests/test_r20_arch.py`, `tests/test_r22_plume.py`, `tests/test_round_p2e2.py`, `tests/test_overnight_ab5f2a9.py`.
- `METRICS.md` regenerated: Plume's tags and its A3 emissions series.

## 7. Points for Jake

1. "Programmed or discretionary" reads "yes" or "no" on every A3 project. Relabelling it would move 15 frozen
   projects. Not done.
2. Plume's A3 "Notes" cell still reads "ARCHETYPE 1 ONLY — archetype 3 removed 2026-09-14 ...". That is Plume's config
   `notes` text. It now contradicts the A3 placement. Not changed here.
3. Plume's A3 staking cells read "by design", and Comparison "Staking yield minus T-bill" moved from n/a to by design.
   Plume has a validator staking yield (staking_yield_net_pct), but it is paid from pre-minted supply, not revenue.
4. The Trajectory row calls outflow (c)'s short history "HISTORY BUG (a route exists and has not filled it)". The
   claims scan reads Hedgey's contract from its deploy block. Plume's earlier airdrop claims (April 2026, per the
   outflow basis note) are not in that series. Whether a route to them exists is not established.
5. `tests/test_r22_plume.py` asserted Plume was not frozen. That pin was already stale at ac469c0 (Plume froze in R42h).
   It now asserts the freeze and the removed revisable entry.

## Appendix: every moved cell (317)

Long values are cut at 110 characters with "...".

### Changed (16)

| Cell | Before | After |
|---|---|---|
| audit \| CP Comparability \| Unlocks Q0 (tokens) — releases from the non-circulating wallets | n/a — no non-circulating wallet set on this project (config.unlock_stock_metrics) | 627193952.0 |
| audit \| Master \| Archetypes (primary first) | 1 | 3 |
| audit \| Master \| TVL ($) — chain for A1 names, protocol otherwise | 583463.0 | 234456914.0 |
| audit \| Master \| Trend — master_buyback_of_supply_annualised_implied_split_as_at_this_window (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · 0/2 improved · QoQ n/a | SERIES BREAK 2026-01-01 · – · STEP CHANGE at Q-3 · 0/2 improved · QoQ n/a |
| audit \| Master \| Trend — master_tvl_chain_for_a1_names_protocol_otherwise (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | SERIES BREAK 2026-07-30 · – · STEP CHANGE at Q0 · QoQ n/a | – · NEW since Q-3 · 2/2 improved · QoQ +92.9% |
| reader \| Business \| Primary archetype | A1 Infrastructure | A3 Revenue to holders |
| reader \| Business \| TVL | 583463.0 | 234456914.0 |
| reader \| Business \| TVL change at constant prices | by design | not wired |
| reader \| Business \| TVL change, selected period | -0.771897693 | 0.569933106 |
| reader \| Business \| TVL change, start-of-window prices | by design | not wired |
| reader \| Comparison \| Primary archetype | A1 Infrastructure | A3 Revenue to holders |
| reader \| Comparison \| Staking yield minus T-bill | n/a | by design |
| reader \| Summary \| Archetype key | history filling - forms on 2027-04-30 | 0.0 |
| reader \| Summary \| Archetypes | A1 | A3 vault revenue not reaching holders |
| reader \| Summary \| Confidence (share green) | 0.461538462 | 0.5 |
| reader \| Summary \| What changed | over 90D: Price +112% · Market cap +135% · Fees +137% · TVL -77% · Circulating supply +11% ·  | over 90D: Price +112% · Market cap +135% · Fees +137% · TVL +57% · Circulating supply +11% ·  |

### A3 cells added (166)

Plume's new A3 row. The four fixed cells are in bold.

| Cell | After (before: absent) |
|---|---|
| audit \| A3 Revenue Buyback \| 3-MONTH T-BILL — risk-free benchmark (US Treasury 13-week coupon equivalent; the reading at the quarter's end on a shifted quarter) | n/a — Data: no rows stored |
| audit \| A3 Revenue Buyback \| Actual buyback Q0 ($) — observed | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Actual buyback Q0 (tokens) — observed | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Actual buyback Q0 BURNED (tokens) | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Actual buyback Q0 DISTRIBUTED to stakers (tokens) — staking yield, not retirement | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Actual buyback Q0 HELD (tokens) — treasury, reserve, foundation-locked | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Actual buyback Q0 RETIRED (tokens) = burned + held | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Actual buyback as % of supply (annualised) — RETIRED (burned + held) only | n/a — retired_buyback_tokens (q0): not applicable to this project — not applicable to this project's archet... |
| audit \| A3 Revenue Buyback \| Average lock duration (days) | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| BURNED ÷ (EMISSIONS + UNLOCKS) (x) = BURNED buyback ÷ (emissions + unlocks), per covered day, at the emission rate IN FORCE — a reference (A3's rank key until Round 20) | n/a — buyback_burned_tokens (q0): not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| BUYBACK AS % OF SUPPLY (annualised, implied) | 0.0 |
| audit \| A3 Revenue Buyback \| BUYING PRESSURE ON FLOAT, % a year = revenue-funded buying, held or paid out (tokens, annualised) ÷ free float — the demand side of net float pressure; a burned buyback is a burn (R21) | 0.0 |
| audit \| A3 Revenue Buyback \| Base for the implied buyback ($) — revenue, or the metric the protocol's share names | 6298.78066 |
| audit \| A3 Revenue Buyback \| Buyback % supply at Q1 (−3m window, split as at Q1) | 0.0 |
| audit \| A3 Revenue Buyback \| Buyback % supply at Q2 (−6m, split as at Q2) | 0.0 |
| audit \| A3 Revenue Buyback \| Buyback % supply at Q3 (−9m, split as at Q3) | 0.0 |
| audit \| A3 Revenue Buyback \| Buyback destination | n/a — no buyback programme declared: no Plume revenue reaches holders |
| audit \| A3 Revenue Buyback \| Buyback status | n/a — no buyback programme declared (config fee_split) |
| audit \| A3 Revenue Buyback \| Buyback to LOCKED supply (destination = hold) — off the free float while held | n/a — buyback_fund_balance (now): not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Buyback to YIELD PAYOUT (destination = distribute) — re-enters float, never netted against burn | n/a — buyback_distributed_tokens (q0): not applicable to this project — not applicable to this project's ar... |
| audit \| A3 Revenue Buyback \| CIRCULATING RETIREMENT RATE (tokens) = RETIRED buyback tokens (burned + held, annualised) ÷ circulating — primary | n/a — retired_buyback_tokens (q0): not applicable to this project — not applicable to this project's archet... |
| audit \| A3 Revenue Buyback \| Circulating retirement rate ($) = RETIRED buyback $ (burned + held, annualised) ÷ market cap — alongside | n/a — retired_buyback_usd (q0): not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Circulating supply | 7030374400.0 |
| audit \| A3 Revenue Buyback \| Contract vs dashboard divergence (flagged when beyond tolerance) | n/a — buyback_fund_balance (now): not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Coverage ratio = actual buyback ÷ revenue (>1 ⇒ treasury-funded) | n/a — actual_buyback_usd (q0): not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Current documented share (may differ from the window above) | 0.0 |
| audit \| A3 Revenue Buyback \| Destination effect on float | none |
| audit \| A3 Revenue Buyback \| Destination split (share burned) | 0.0 |
| audit \| A3 Revenue Buyback \| Emissions Q0 (tokens) — same period | 7024974.97 |
| audit \| A3 Revenue Buyback \| FDV ($) | 90879899.8 |
| audit \| A3 Revenue Buyback \| FDV RETIREMENT RATE (tokens) = RETIRED buyback tokens (burned + held, annualised) ÷ FDV supply (the total supply FDV uses) — always read with the rate to its left | n/a — retired_buyback_tokens (q0): not applicable to this project — not applicable to this project's archet... |
| audit \| A3 Revenue Buyback \| FDV retirement rate ($) = RETIRED buyback $ (burned + held, annualised) ÷ FDV — alongside | n/a — retired_buyback_usd (q0): not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| FREE FLOAT (tokens) = circulating − staked/locked/earning − issuer/foundation/treasury holdings − held buybacks — the one series every tab reads (free_float_tokens, R20) | 6913832880.0 |
| audit \| A3 Revenue Buyback \| Fees Q0 ($) | 2505750.78 |
| audit \| A3 Revenue Buyback \| Fees ÷ FDV (annualised) | 0.111820232 |
| audit \| A3 Revenue Buyback \| Implied buyback Q0 ($) = revenue × share | 0.0 |
| audit \| A3 Revenue Buyback \| Implied buyback Q0 (tokens) = $ ÷ avg price | 0.0 |
| audit \| A3 Revenue Buyback \| Implied − actual ($) | n/a — actual_buyback_usd (q0): not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Lock rate = locked inside circulating ÷ circulating (stake held by wallets outside circulating excluded) | 0.016576858 |
| audit \| A3 Revenue Buyback \| Lock: contract vs dashboard divergence (flagged beyond tolerance) | n/a — locked_tokens_dashboard (now): not applicable to this project — not applicable to this project's arch... |
| audit \| A3 Revenue Buyback \| Market cap ($) | 63891972.1 |
| audit \| A3 Revenue Buyback \| Materiality | medium |
| audit \| A3 Revenue Buyback \| Net absorption Q0 (tokens) = RETIRED buyback (burned + held) − emissions | n/a — retired_buyback_tokens (q0): not applicable to this project — not applicable to this project's archet... |
| audit \| A3 Revenue Buyback \| Net absorption incl. unlocks Q0 (tokens) = RETIRED buyback − emissions − unlocks | n/a — retired_buyback_tokens (q0): not applicable to this project — not applicable to this project's archet... |
| audit \| A3 Revenue Buyback \| Net absorption, implied basis (tokens) | -7024974.97 |
| audit \| A3 Revenue Buyback \| Notes | ARCHETYPE 1 ONLY — archetype 3 removed 2026-09-14: Plume's own staking docs describe revenue sharing as BEI... |
| audit \| A3 Revenue Buyback \| PENDLE still in the OLD vePENDLE contract (deprecated, unmigrated) — NEVER summed into locked_tokens | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Per-product split (never collapsed into one number) | n/a — one split for every product (no per-product shares) |
| audit \| A3 Revenue Buyback \| Price — 90d average ($) | 0.0140287237 |
| audit \| A3 Revenue Buyback \| Price — spot ($) | 0.00908798998 |
| audit \| A3 Revenue Buyback \| Programmed? (contract-enforced vs revisable by governance) | n/a — not documented (no fee split on file says whether it is contract-enforced) |
| audit \| A3 Revenue Buyback \| RETIREMENT ÷ DILUTION (x) = RETIRED buyback ÷ (emissions + unlocks), per covered day — 1.0 is the crossover | n/a — retired_buyback_tokens (q0): not applicable to this project — not applicable to this project's archet... |
| audit \| A3 Revenue Buyback \| REVENUE TO HOLDERS ÷ NEW SUPPLY (x) = revenue sent to holders ($) ÷ value of new supply ($), same window, per covered day — A3's rank key (R20) | 0.0 |
| audit \| A3 Revenue Buyback \| Reserve balance — cross-check (protocol dashboard) | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Revenue Δ30d | 0.298134979 |
| audit \| A3 Revenue Buyback \| Revenue Δ3m | -0.0197189578 |
| audit \| A3 Revenue Buyback \| Revenue Δ6m | -0.885691283 |
| audit \| A3 Revenue Buyback \| Revenue Δ9m | BLOCKED — unequal coverage: Q0 (revenue_usd, q0) covers 90 days of a 90-day window; Q3 (revenue_usd, q3) co... |
| audit \| A3 Revenue Buyback \| Share applied to this window (not necessarily today's) | 0.0 |
| audit \| A3 Revenue Buyback \| Sky Savings Rate — the on-chain dollar savings rate (sUSDS ssr(), fetch/sky_ssr.py), beside the T-bill | n/a — Data: no rows stored |
| audit \| A3 Revenue Buyback \| Status of that window's split | n/a — no split documented for this window |
| audit \| A3 Revenue Buyback \| Symbol | PLUME |
| audit \| A3 Revenue Buyback \| TOTAL DILUTION = emissions + unlocks, annualised % of free float | 0.372025382 |
| audit \| A3 Revenue Buyback \| Tokens locked (ve) | 116541518.0 |
| audit \| A3 Revenue Buyback \| Tokens locked — cross-check (protocol dashboard) | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Trend — a3_actual_buyback_pct (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | SERIES BREAK 2026-01-01 · – · STEP CHANGE at Q-3 · QoQ n/a |
| audit \| A3 Revenue Buyback \| Trend — a3_burned_vs_new_supply (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · T12M n/a · growth n/a |
| audit \| A3 Revenue Buyback \| Trend — a3_buyback_locked (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A3 Revenue Buyback \| Trend — a3_circ_retirement (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | SERIES BREAK 2026-01-01 · – · STEP CHANGE at Q-3 · QoQ n/a |
| audit \| A3 Revenue Buyback \| Trend — a3_fdv_retirement (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a — Q0 is part-held |
| audit \| A3 Revenue Buyback \| Trend — a3_implied_buyback_pct (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | SERIES BREAK 2026-01-01 · – · STEP CHANGE at Q-3 · 0/2 improved · QoQ n/a |
| audit \| A3 Revenue Buyback \| Trend — a3_net_absorption (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · T12M n/a · growth n/a |
| audit \| A3 Revenue Buyback \| Trend — a3_protocol_yield (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | n/a — no trajectory row |
| audit \| A3 Revenue Buyback \| Trend — a3_retire_vs_dilution (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · T12M n/a · growth n/a |
| audit \| A3 Revenue Buyback \| Trend — a3_retire_vs_dilution_now (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | n/a — no trajectory row |
| audit \| A3 Revenue Buyback \| Trend — a3_retired_tokens (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A3 Revenue Buyback \| Trend — a3_revenue_vs_new_supply (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a — Q-1 is part-held |
| audit \| A3 Revenue Buyback \| UNLOCK DILUTION Q0 (tokens) — released from the non-circulating wallets, NOT emissions | 627193952.0 |
| audit \| A3 Revenue Buyback \| Umbrella staked $ (Aave only) — protocol risk cover, NOT AAVE supply, excluded from every float figure | n/a — Data: not applicable to this project — not applicable to this project's archetypes |
| audit \| A3 Revenue Buyback \| Unlock dilution, annualised % of free float | 0.367903009 |
| audit \| A3 Revenue Buyback \| sPENDLE + old vePENDLE (tokens) — sanity check against the press's >100M figures | n/a — locked_tokens_legacy_vependle (now): not applicable to this project — not applicable to this project'... |
| reader \| A3 Revenue Buyback \| 3-month T-bill | n/a |
| reader \| A3 Revenue Buyback \| Actual buyback, 90 days (tokens) | by design |
| reader \| A3 Revenue Buyback \| Actual buyback, last 90 days | by design |
| reader \| A3 Revenue Buyback \| Average lock duration (days) | by design |
| reader \| A3 Revenue Buyback \| Bought back and burned (tokens) | by design |
| reader \| A3 Revenue Buyback \| Bought back and held (tokens) | by design |
| reader \| A3 Revenue Buyback \| Bought back, paid to stakers | by design |
| reader \| A3 Revenue Buyback \| Burned ÷ (emissions + unlocks) | by design |
| reader \| A3 Revenue Buyback \| Buyback destination | n/a — no buyback programme declared: no Plume revenue reaches holders |
| reader \| A3 Revenue Buyback \| Buyback paid out as yield | by design |
| reader \| A3 Revenue Buyback \| Buyback status | n/a — no buyback programme declared |
| reader \| A3 Revenue Buyback \| Buyback to locked supply | by design |
| reader \| A3 Revenue Buyback \| Buyback ÷ revenue (x) | by design |
| reader \| A3 Revenue Buyback \| Buying pressure on float, % a year | 0.0 |
| reader \| A3 Revenue Buyback \| Circulating supply | 7030374400.0 |
| reader \| A3 Revenue Buyback \| Current documented share | 0.0 |
| reader \| A3 Revenue Buyback \| Effect on float | none |
| reader \| A3 Revenue Buyback \| Emissions in force, a year (tokens) | n/a |
| **reader \| A3 Revenue Buyback \| Emissions, last 90 days (tokens)** | **7024974.97** |
| reader \| A3 Revenue Buyback \| FDV | 90879899.8 |
| reader \| A3 Revenue Buyback \| Fees ÷ FDV, a year | 0.111820232 |
| reader \| A3 Revenue Buyback \| Fees, last 90 days | 2505750.78 |
| reader \| A3 Revenue Buyback \| Free float (tokens) | 6913832880.0 |
| reader \| A3 Revenue Buyback \| Holder value yield | 0.0 |
| reader \| A3 Revenue Buyback \| Implied buyback %, 3 months ago | 0.0 |
| reader \| A3 Revenue Buyback \| Implied buyback %, 6 months ago | 0.0 |
| reader \| A3 Revenue Buyback \| Implied buyback %, 9 months ago | 0.0 |
| reader \| A3 Revenue Buyback \| Implied buyback, % of supply a year | 0.0 |
| reader \| A3 Revenue Buyback \| Implied buyback, 90 days (tokens) | 0.0 |
| reader \| A3 Revenue Buyback \| Implied buyback, last 90 days | 0.0 |
| reader \| A3 Revenue Buyback \| Implied minus actual buyback ($) | by design |
| reader \| A3 Revenue Buyback \| Key: change vs previous quarter | n/a |
| reader \| A3 Revenue Buyback \| Lock rate, % of circulating | 0.016576858 |
| reader \| A3 Revenue Buyback \| Locked: chain vs dashboard gap | by design |
| reader \| A3 Revenue Buyback \| Market cap | 63891972.1 |
| reader \| A3 Revenue Buyback \| Materiality | medium |
| reader \| A3 Revenue Buyback \| Net absorption incl. unlocks | by design |
| reader \| A3 Revenue Buyback \| Net absorption, 90 days (tokens) | by design |
| reader \| A3 Revenue Buyback \| Net absorption, implied (tokens) | -7024974.97 |
| reader \| A3 Revenue Buyback \| Payout ratio | 0.0 |
| reader \| A3 Revenue Buyback \| Per-product split | n/a — one split for every product (no per-product shares) |
| reader \| A3 Revenue Buyback \| Price | 0.00908798998 |
| reader \| A3 Revenue Buyback \| Price, 90-day average | 0.0140287237 |
| **reader \| A3 Revenue Buyback \| Programmed or discretionary** | **n/a — not documented (no fee split on file says whether it is contract-enforced)** |
| reader \| A3 Revenue Buyback \| Quarter change: FDV retirement | n/a |
| reader \| A3 Revenue Buyback \| Quarter change: buyback locked | n/a |
| reader \| A3 Revenue Buyback \| Quarter change: implied buyback | n/a |
| reader \| A3 Revenue Buyback \| Quarter change: net absorption | n/a |
| reader \| A3 Revenue Buyback \| Quarter change: retired % | n/a |
| reader \| A3 Revenue Buyback \| Rank in A3 | unranked |
| reader \| A3 Revenue Buyback \| Reserve balance, dashboard | by design |
| reader \| A3 Revenue Buyback \| Reserve: chain vs dashboard gap | by design |
| reader \| A3 Revenue Buyback \| Retired ÷ (emis + unlocks), change | n/a |
| reader \| A3 Revenue Buyback \| Retired ÷ (emis + unlocks), latest | n/a |
| reader \| A3 Revenue Buyback \| Retired ÷ (emis + unlocks), −1 qtr | blocked |
| reader \| A3 Revenue Buyback \| Retired ÷ (emis + unlocks), −2 qtrs | blocked |
| reader \| A3 Revenue Buyback \| Retired ÷ (emis + unlocks), −3 qtrs | blocked |
| reader \| A3 Revenue Buyback \| Retired ÷ (emissions + unlocks) | by design |
| reader \| A3 Revenue Buyback \| Retired, % of supply a year | by design |
| reader \| A3 Revenue Buyback \| Retired: burned + held (tokens) | by design |
| reader \| A3 Revenue Buyback \| Retirement rate ($), % of FDV | by design |
| reader \| A3 Revenue Buyback \| Retirement rate ($), % of mkt cap | by design |
| reader \| A3 Revenue Buyback \| Retirement rate, % of FDV supply | by design |
| reader \| A3 Revenue Buyback \| Retirement rate, % of circulating | by design |
| reader \| A3 Revenue Buyback \| Revenue base, last 90 days | 6298.78066 |
| reader \| A3 Revenue Buyback \| Revenue growth, selected period | -0.0275895917 |
| reader \| A3 Revenue Buyback \| Revenue share applied, 90 days | 0.0 |
| reader \| A3 Revenue Buyback \| Revenue to holders ÷ new supply (x) | 0.0 |
| reader \| A3 Revenue Buyback \| Share of buyback burned | 0.0 |
| reader \| A3 Revenue Buyback \| Staking APR, as published | by design |
| reader \| A3 Revenue Buyback \| Staking yield ($) | by design |
| reader \| A3 Revenue Buyback \| Staking yield (tokens) | by design |
| reader \| A3 Revenue Buyback \| Staking yield minus T-bill | by design |
| reader \| A3 Revenue Buyback \| Status of that share | n/a — no split documented for this window |
| reader \| A3 Revenue Buyback \| Supply figure complete? | — |
| reader \| A3 Revenue Buyback \| To holders ÷ new supply, latest | 0.0 |
| **reader \| A3 Revenue Buyback \| To holders ÷ new supply, −1 qtr** | **blocked** |
| **reader \| A3 Revenue Buyback \| To holders ÷ new supply, −2 qtrs** | **blocked** |
| **reader \| A3 Revenue Buyback \| To holders ÷ new supply, −3 qtrs** | **blocked** |
| reader \| A3 Revenue Buyback \| Token | PLUME |
| reader \| A3 Revenue Buyback \| Tokens locked or staked | 116541518.0 |
| reader \| A3 Revenue Buyback \| Tokens locked, protocol dashboard | by design |
| **reader \| A3 Revenue Buyback \| Total dilution, % of float a year** | **0.372025382** |
| reader \| A3 Revenue Buyback \| Unlocks, % of free float a year | 0.367903009 |
| **reader \| A3 Revenue Buyback \| Unlocks, last 90 days (tokens)** | **627193952.0** |

### A1 cells gone (135)

Plume has no A1 row any more.

| Cell | Before (after: absent) |
|---|---|
| audit \| A1 Infrastructure \| 3-MONTH T-BILL — risk-free benchmark (US Treasury 13-week coupon equivalent; the reading at the quarter's end on a shifted quarter) | n/a — Data: no rows stored |
| audit \| A1 Infrastructure \| Active addresses (latest, low weight) | 335.0 |
| audit \| A1 Infrastructure \| Circulating supply (used, tokens) | n/a |
| audit \| A1 Infrastructure \| Detail — Community staking pool rate (communityBase emission ÷ community principal; the blend's community leg) | n/a |
| audit \| A1 Infrastructure \| Detail — NEAR still UNVESTED in lockup contracts (tokens, latest; out of circulating where idle, off the float where staked) | n/a |
| audit \| A1 Infrastructure \| Detail — Settlement leg: DEX volume Q0 ($) | 4145230.39 |
| audit \| A1 Infrastructure \| Detail — Settlement leg: P2P transfer volume Q0 ($) | 219536442.0 |
| audit \| A1 Infrastructure \| Detail — Validator commission, stake-weighted (latest) | 0.1 |
| audit \| A1 Infrastructure \| FEES ÷ ISSUANCE (x) — key ratio | n/a — no issuance to divide by: 10,000,000,000 PLUME minted at genesis; gross_issuance_tokens is 0 on every... |
| audit \| A1 Infrastructure \| FREE FLOAT (tokens) = circulating − staked/locked/earning − issuer/foundation/treasury holdings − held buybacks — the one series every tab reads (free_float_tokens, R20) | 6913832880.0 |
| audit \| A1 Infrastructure \| Fee per transaction ($) | 0.000349792303 |
| audit \| A1 Infrastructure \| Fee per transaction — what it divides | the chain's GAS (explorer txnsFee x that day's price — the gas leg of FEES, read as revenue_usd, which is t... |
| audit \| A1 Infrastructure \| Fees Q0 ($) | 2505750.78 |
| audit \| A1 Infrastructure \| Fees ÷ issuance at Q1 (−3m window) | n/a — no issuance to divide by: 10,000,000,000 PLUME minted at genesis; gross_issuance_tokens is 0 on every... |
| audit \| A1 Infrastructure \| Fees ÷ issuance at Q2 (−6m) | n/a — no issuance to divide by: 10,000,000,000 PLUME minted at genesis; gross_issuance_tokens is 0 on every... |
| audit \| A1 Infrastructure \| Fees ÷ issuance at Q3 (−9m) | n/a — no issuance to divide by: 10,000,000,000 PLUME minted at genesis; gross_issuance_tokens is 0 on every... |
| audit \| A1 Infrastructure \| Fees Δ30d | 0.187215027 |
| audit \| A1 Infrastructure \| Fees Δ3m | 1.39072925 |
| audit \| A1 Infrastructure \| Fees Δ6m | 5.61690229 |
| audit \| A1 Infrastructure \| Fees Δ9m | BLOCKED — unequal coverage: Q0 (fees_usd, q0) covers 90 days of a 90-day window; Q3 (fees_usd, q3) covers 7... |
| audit \| A1 Infrastructure \| Gross burn Q0 (tokens) — every burn, fee-market included | n/a — Data: not applicable to this project — PLUME IS NOT BURNED. Plume's own mainnet registry (assets.plum... |
| audit \| A1 Infrastructure \| Gross issuance Q0 ($, each day's issuance × that day's price) | 0 — fixed supply: 10,000,000,000 PLUME minted at genesis; gross_issuance_tokens is 0 on every stored day |
| audit \| A1 Infrastructure \| Gross issuance Q0 (tokens) | 0 — fixed supply: 10,000,000,000 PLUME minted at genesis; gross_issuance_tokens is 0 on every stored day |
| audit \| A1 Infrastructure \| Issuance as % of supply (annualised) | 0.0 |
| audit \| A1 Infrastructure \| Market cap ($) | n/a |
| audit \| A1 Infrastructure \| NET ISSUANCE AFTER BURN Q0 (tokens) — issuance − every burn, on the basis A4 uses | 0.0 |
| audit \| A1 Infrastructure \| NET ISSUANCE AFTER BURN, annualised % of circulating (+ is net inflation; fee-market burns included) | 0.0 |
| audit \| A1 Infrastructure \| NRR HEADROOM (settlement) = M2/GDP ÷ NRR — valuation headroom, not a target | 10.093668 |
| audit \| A1 Infrastructure \| NRR HEADROOM (trading throughput) = M2/GDP ÷ NRR — valuation headroom, not a target | 0.376693639 |
| audit \| A1 Infrastructure \| NRR ON SETTLEMENT VOLUME — FULL YEAR, incentive-inflated (includes the incentive period; Plume: Points Season 2 farming to 2026-03-31) | n/a — Data: BLOCKED — NOT AVAILABLE — the full year needs 365 days of settlement_volume_usd and 266 are hel... |
| audit \| A1 Infrastructure \| NRR ON SETTLEMENT VOLUME — market cap ÷ trailing-365d settlement volume (Artemis definition: DEX + NFT + P2P), same end date | 0.0703411286 |
| audit \| A1 Infrastructure \| NRR ON TRADING THROUGHPUT — market cap ÷ trailing-365d DEX + perps volume (DefiLlama) | 1.88482078 |
| audit \| A1 Infrastructure \| Notes | ARCHETYPE 1 ONLY — archetype 3 removed 2026-09-14: Plume's own staking docs describe revenue sharing as BEI... |
| audit \| A1 Infrastructure \| Price — 90d average ($) | 0.0140287237 |
| audit \| A1 Infrastructure \| Price — spot ($) | n/a |
| audit \| A1 Infrastructure \| RWA on chain — DefiLlama RWA category ($) | 61339993.4 |
| audit \| A1 Infrastructure \| Settlement volume, trailing 365d ($) — Artemis: DEX + NFT + P2P transfers | 839566132.0 |
| audit \| A1 Infrastructure \| Settlement volume: last date of the NRR inputs (both end here) — the Artemis export, then any declared rebuild | 2026-12-06 |
| audit \| A1 Infrastructure \| Sky Savings Rate — the on-chain dollar savings rate (sUSDS ssr(), fetch/sky_ssr.py), beside the T-bill | n/a — Data: no rows stored |
| audit \| A1 Infrastructure \| Stablecoin supply on chain ($) | 14622687.1 |
| audit \| A1 Infrastructure \| Stablecoins Δ30d | 0.584256454 |
| audit \| A1 Infrastructure \| Stablecoins Δ3m | -0.944036296 |
| audit \| A1 Infrastructure \| Stablecoins Δ6m | -0.933166147 |
| audit \| A1 Infrastructure \| Stablecoins Δ9m | -0.829901338 |
| audit \| A1 Infrastructure \| Staked tokens (locked_tokens) | 116541518.0 |
| audit \| A1 Infrastructure \| Staking rate = staked inside circulating ÷ circulating | 0.016576858 |
| audit \| A1 Infrastructure \| Symbol | n/a |
| audit \| A1 Infrastructure \| TOTAL YIELD — stakers = validator staking yield − net inflation − issuer releases (annual; rewards and foundation releases paid from issuer reserves count) | n/a |
| audit \| A1 Infrastructure \| TVL Δ30d | -0.897907112 |
| audit \| A1 Infrastructure \| TVL Δ3m | n/a — SERIES BREAK 2026-07-30: DefiLlama reclassification: $11.5M -> $6.8M in a day (inside this comparison) |
| audit \| A1 Infrastructure \| TVL Δ6m | n/a — SERIES BREAK 2026-03-11: DefiLlama reclassification: $44.8M -> $14.8M in a day (inside this comparison) |
| audit \| A1 Infrastructure \| TVL Δ9m | n/a — SERIES BREAK 2025-12-30: DefiLlama moved RWA vaults out of Plume Mainnet's chain TVL: $166.8M -> $20.... |
| audit \| A1 Infrastructure \| TVL — chain ($) [primary demand metric] | 583463.0 |
| audit \| A1 Infrastructure \| Total yield — non-stakers = − (net inflation + issuer releases) (annual) | n/a |
| audit \| A1 Infrastructure \| Trading throughput, trailing 365d ($) — DefiLlama DEX + perps; NOT settlement volume | 31332437.4 |
| audit \| A1 Infrastructure \| Transactions Q0 | 18007202.0 |
| audit \| A1 Infrastructure \| Trend — a1_fees_issuance (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A1 Infrastructure \| Trend — a1_gross_burn (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A1 Infrastructure \| Trend — a1_gross_issuance (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A1 Infrastructure \| Trend — a1_net_issuance (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · 0/2 improved · QoQ n/a |
| audit \| A1 Infrastructure \| Trend — a1_net_issuance_pct (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | SERIES BREAK 2026-01-01 · – · STEP CHANGE at Q-3 · 0/2 improved · QoQ +0.0 pp |
| audit \| A1 Infrastructure \| Trend — a1_nrr_settlement (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a — Q-1 is part-held |
| audit \| A1 Infrastructure \| Trend — a1_nrr_settlement_headroom (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a — Q-1 is part-held |
| audit \| A1 Infrastructure \| Trend — a1_nrr_throughput (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A1 Infrastructure \| Trend — a1_nrr_throughput_headroom (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A1 Infrastructure \| Trend — a1_settlement_volume (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a — Q-1 is part-held |
| audit \| A1 Infrastructure \| Trend — a1_throughput_volume (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | – · 4Q n/a · QoQ n/a |
| audit \| A1 Infrastructure \| Trend — a1_total_yield_holders (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | n/a |
| audit \| A1 Infrastructure \| Trend — a1_total_yield_stakers (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | n/a |
| audit \| A1 Infrastructure \| Trend — a1_tvl (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | SERIES BREAK 2026-07-30 · – · STEP CHANGE at Q0 · QoQ n/a |
| audit \| A1 Infrastructure \| Trend — a1_validator_yield (arrow · QoQ · 4Q growth/yr · quarters improved; Trajectory tab) | n/a |
| audit \| A1 Infrastructure \| VALIDATOR STAKING YIELD (annual) — securing the chain, NOT a protocol revenue share | n/a |
| audit \| A1 Infrastructure \| Validator yield GROSS of commission (where the headline is net) | 0.0499657769 |
| audit \| A1 Infrastructure \| Which NRR is meaningful here | both, read apart: settlement is REBUILT by Artemis's method (UNVALIDATED until checked on Ethereum; P2P exp... |
| reader \| A1 Infrastructure \| 3-month T-bill | n/a |
| reader \| A1 Infrastructure \| 6 months on 6 (interim) | by design |
| reader \| A1 Infrastructure \| Active addresses | 335.0 |
| reader \| A1 Infrastructure \| Chain TVL | 583463.0 |
| reader \| A1 Infrastructure \| Circulating supply | 7030374400.0 |
| reader \| A1 Infrastructure \| FDV | 90879899.8 |
| reader \| A1 Infrastructure \| Fee per transaction | 0.000349792303 |
| reader \| A1 Infrastructure \| Fee per transaction: basis | the chain's GAS (explorer txnsFee x that day's price — the gas leg of FEES, read as revenue_usd, which is t... |
| reader \| A1 Infrastructure \| Fees growth, selected period | 1.37169222 |
| reader \| A1 Infrastructure \| Fees ÷ FDV, a year | 0.111820232 |
| reader \| A1 Infrastructure \| Fees ÷ issuance, Q0 (interim) | n/a |
| reader \| A1 Infrastructure \| Fees ÷ issuance, latest | n/a |
| reader \| A1 Infrastructure \| Fees ÷ issuance, qtr change | n/a |
| reader \| A1 Infrastructure \| Fees ÷ issuance, −1 qtr | n/a |
| reader \| A1 Infrastructure \| Fees ÷ issuance, −2 qtrs | n/a |
| reader \| A1 Infrastructure \| Fees ÷ issuance, −3 qtrs | n/a |
| reader \| A1 Infrastructure \| Fees, last 90 days | 2505750.78 |
| reader \| A1 Infrastructure \| Free float (tokens) | 6913832880.0 |
| reader \| A1 Infrastructure \| Gross burn, 90 days (tokens) | by design |
| reader \| A1 Infrastructure \| Gross issuance, 90 days ($) | 0.0 |
| reader \| A1 Infrastructure \| Gross issuance, 90 days (tokens) | 0.0 |
| reader \| A1 Infrastructure \| Issuance, % of supply a year | 0.0 |
| reader \| A1 Infrastructure \| Issuer releases, 90 days (tokens) | by design |
| reader \| A1 Infrastructure \| Key: change vs previous quarter | n/a |
| reader \| A1 Infrastructure \| Market cap | 63891972.1 |
| reader \| A1 Infrastructure \| NRR headroom (settlement) | 10.093668 |
| reader \| A1 Infrastructure \| NRR headroom (throughput) | 0.376693639 |
| reader \| A1 Infrastructure \| NRR on settlement | 0.0703411286 |
| reader \| A1 Infrastructure \| NRR on trading throughput | 1.88482078 |
| reader \| A1 Infrastructure \| Net issuance after burn (tokens) | 0.0 |
| reader \| A1 Infrastructure \| Net issuance after burn, % a year | 0.0 |
| reader \| A1 Infrastructure \| Non-stakers' yield minus T-bill | by design |
| reader \| A1 Infrastructure \| Price | 0.00908798998 |
| reader \| A1 Infrastructure \| Price, 90-day average | 0.0140287237 |
| reader \| A1 Infrastructure \| Quarter change [45] | n/a |
| reader \| A1 Infrastructure \| Quarter change [48] | n/a |
| reader \| A1 Infrastructure \| Quarter change [57] | n/a |
| reader \| A1 Infrastructure \| RWA on chain | 61339993.4 |
| reader \| A1 Infrastructure \| Rank in A1 | unranked |
| reader \| A1 Infrastructure \| Settlement inputs: last date | 2026-12-06 |
| reader \| A1 Infrastructure \| Settlement per token, 1-yr change | history filling - forms on 2027-04-30 |
| reader \| A1 Infrastructure \| Settlement volume, 365 days | 839566132.0 |
| reader \| A1 Infrastructure \| Settlement/token 1-yr chg, latest | history filling - forms on 2027-04-30 |
| reader \| A1 Infrastructure \| Settlement/token 1-yr chg, −1 qtr | n/a |
| reader \| A1 Infrastructure \| Settlement/token 1-yr chg, −2 qtrs | n/a |
| reader \| A1 Infrastructure \| Settlement/token 1-yr chg, −3 qtrs | n/a |
| reader \| A1 Infrastructure \| Stablecoins on chain | 14622687.1 |
| reader \| A1 Infrastructure \| Stablecoins, selected period | -0.29824939 |
| reader \| A1 Infrastructure \| Staked tokens | 116541518.0 |
| reader \| A1 Infrastructure \| Stakers' yield minus T-bill | by design |
| reader \| A1 Infrastructure \| Staking rate | 0.016576858 |
| reader \| A1 Infrastructure \| TVL change, selected period | -0.771897693 |
| reader \| A1 Infrastructure \| Token | PLUME |
| reader \| A1 Infrastructure \| Total yield, non-stakers | n/a |
| reader \| A1 Infrastructure \| Total yield, stakers | n/a |
| reader \| A1 Infrastructure \| Trading throughput, 365 days | 31332437.4 |
| reader \| A1 Infrastructure \| Transactions, last 90 days | 18007202.0 |
| reader \| A1 Infrastructure \| Validator yield | 0.0449691992 |
| reader \| A1 Infrastructure \| Validator yield caveat | — |
| reader \| A1 Infrastructure \| Validator yield, gross | 0.0499657769 |
| reader \| A1 Infrastructure \| Which NRR is meaningful | both, read apart: settlement is REBUILT by Artemis's method (UNVALIDATED until checked on Ethereum; P2P exp... |
