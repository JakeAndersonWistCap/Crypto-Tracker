# Solana — R39 done-check cells (Jake 2026-12-01)

Config: the "ROUND 39 — SOLANA" block at the end of `config.py`. Shared code: one keyed hook in `free_float.py`
(`config.FLOAT_PENDING[(project, component)]`; no entry for any other project, so no other cell moves). Laptop check:
`r39_solana_store_check.py` (read-only). Nothing was fetched, billed or run on BigQuery. Every clear-by date is a
REVIEW date proposed here for Jake to confirm.

## Result on the repo-dump build (as-of 2026-10-13; one scratch build, `r8build.py`)

- **Before** (r39/before_Solana.txt): NOT READY, 20 blocker lines — 1 unranked, 5 rule-3 (the subsidy-cover reason
  stands for 9 cells), 1 not wired, 9 n/a with no allowed reason, 4 S13 "not yet split".
- **After: `Solana | READY |`** — 0 blockers. `DONE CHECK: 3 READY, 27 NOT READY, 1 PARKED` over all dumps (the other
  projects are the other lanes'). Freeze compare: every frozen project 0 undeclared (Aerodrome 499, Aethir 614,
  Chainlink 496, Ether.fi 390, Ethereum 614, Fluid 370, GEODNET 584, Hyperliquid 633, Maple 377, Morpho 362, Near 632,
  Pendle 390, Sky 499, Uniswap 489 cells).
- Numbers that now form (dump, Q0 to 2026-10-13): Subsidy cover 0.131x, Leakage (ii) 0.869, Dilution 3.74% of market
  cap, Net holder yield −3.69%, Holder value yield 0.054%, Buying pressure 0, Payout ratio 1.0x (unchanged).

## Per cell (before -> after)

| Cell | Before | After | Class | Clear-by | Why |
|---|---|---|---|---|---|
| Summary: Archetype key; Rank in archetype | n/a / unranked "No measured settlement per token ... P2P source pending" (no date) | n/a / unranked, reason starts "BLOCKED, clears by 2027-01-31 (review date) — P2P source pending (Allium free programme, not applied yet); Artemis stopped 2026-08-25; BigQuery dropped (R39)" | blocked / unranked with date | 2027-01-31 | the key needs P2P after 2026-08-25; the only candidate is Allium's free programme, which Jake has not applied to. Two months to apply and hear back. Once a free P2P source is wired the key forms from 2026-11-27 (circulating a year back starts 2025-11-27) |
| Comparison: Subsidy cover (x) (+ the other cells with "no supply-side incentive (b) series on file"); Leakage (ii) | n/a rule-3 "no supply-side incentive (b) series on file" | NUMBER: fees ÷ $ issuance; leakage (ii) from the same series | number | — | `OUTFLOW_CATEGORIES["Solana"]["b"] = gross_issuance_tokens` — the inflation rewards series already stored (Trillium + EpochRewards, R36). Category (b) follows Ethereum's R20 decision for an A1 PoS chain; PROPOSED, Jake to confirm |
| Summary / Comparison: Total dilution (tokens a year, % of float) | n/a "No outflow (security emissions, incentives, grants or unlocks) has a series" | both are read through the free float: NUMBERS on a build whose as-of has a stake read; on the repo dump (as-of 2026-10-13) the float's BLOCKED text below. Dilution % of market cap (no float) is a number: 3.74% | number / blocked | 2027-01-31 (dump only) | Solana HAS inflation emissions and they are stored — "no outflow" was false |
| A4: Total dilution, % of float a year | n/a rule-3 "Not formed on this tab ... no non-circulating wallet set" | n/a — "BLOCKED, clears by 2027-01-31 (review date) — Solana's unlock leg: stake accounts with a lockup in force (738, 16.49M SOL on 2026-11-26, monthly to 2028+) release out of getSupply.nonCirculating ..." | blocked | 2027-01-31 | the unlock leg exists (lockups release monthly) but is not measured: the non-circulating stock is read only from 2026-11-26 and its falls net the locked stake's rewards — Jake decides the route |
| CP: Unlocks Q0 | n/a rule-3 "no non-circulating wallet set on this project" | n/a — the same BLOCKED unlock text | blocked | 2027-01-31 | as above (`UNLOCK_LEG_PENDING["Solana"]`) |
| CP: UNIFORMITY | n/a rule-3 "no staker yield on this project (nothing is paid to stakers)" — FALSE | n/a — "BLOCKED, clears by 2027-01-31 (review date): Solana pays stakers (inflation rewards ...) but the staker yield is not formed — no VALIDATOR_YIELD route is declared; PROPOSED: the existing issuance_share method ..." | blocked | 2027-01-31 | Solana pays stakers; the yield's route is a Jake decision (it adds the A1 validator-yield cells). `config.SOL_VALIDATOR_YIELD_PROPOSED` holds the proposal, not wired |
| Summary / Comparison: Buying pressure on float | n/a "no market buyback is measured for this project" | 0 (a declared zero, `BUYING_ZERO_DECLARED["Solana"]`) | number | — | nothing is bought: Solana burns 50% of each base fee by protocol rule; the burn is on BURNS ON FLOAT. As Ethereum (R21) |
| Summary / Comparison: Net float pressure | n/a "no outflow category on this project" | NUMBER where the float forms; on the repo dump the float row below | number / blocked | 2027-01-31 (dump only) | its sides now exist (buying 0, burns, dilution (b), returned 0) |
| Comparison: Burns on float (repo dump) | n/a "free float: a component is not read — solana_staked_circulating_tokens ..." | n/a — "BLOCKED, clears by 2027-01-31 (review date): staked SOL is read only from 2026-11-26 (the RPC serves no past stake); an earlier day needs a stake history (Artemis's, cross-check only, R36) — Jake decides — free float: ..." | blocked | 2027-01-31 | the dumps are pinned to 2026-10-13; staked SOL exists in the store only from 2026-11-26 |
| Comparison: Insider share of stake | not wired "NOT WIRED — no issuer / insider wallet is identified" | "MISSING E — needs issuer wallet list (Jake): BLOCKED, clears by 2027-01-31 (review date) — no first-party list of the Solana Foundation's, Solana Labs' or insiders' stake / withdraw authorities (Foundation page 2020, no wallets)" | blocked | 2027-01-31 | the shared pattern; no published insider list or route in config |
| Comparison: Fees / Revenue / Holder revenue (S13), 90 days; Holder share (S13) | "not yet split" (not an allowed code) | n/a — "BLOCKED, clears by 2027-01-31 (review date): Solana's three revenue lines ... stored from DefiLlama ... not yet checked against the protocol's own split ...; no REVENUE_SPLIT route is declared" | blocked | 2027-01-31 | the shared pattern; no REVENUE_SPLIT route exists for Solana |

## A1 — holder value yield, net holder yield, payout ratio, buying pressure (live latest point 2025-11-26)

What feeds `holder_value_revenue_usd` for Solana:

- Route: `buyback_route("Solana")` is `burn` (`buyback_destination: burn`). `build_workbook._relabel_views` reads the
  whole `gross_burn_tokens` series as `actual_buyback_tokens` (as-buyback), and `actual_buyback_usd` = that x the
  same-day `price_usd`. `_holder_value_views` credits each day (funding default: revenue). So holder value = the fee
  burn x price.
- `gross_burn_tokens` is two legs (declared handover, R36): Artemis Burns Native to 2025-11-26, then our own read
  (DefiLlama burned-fee revenue ÷ price, R24) from 2025-11-27.
- Last rows in `fixtures/real_solana.json`: `gross_burn_tokens` and `actual_buyback_tokens` 2026-11-25 (Artemis leg
  2020-03-16..2025-11-26, own leg 2025-11-27..2026-11-25); `actual_buyback_usd` 2025-11-27..2026-11-25 (price is held
  only from 2025-11-27: CoinGecko's 365 days); `price_usd` 2025-11-27..2026-11-26.
- On the repo dump, on this code, holder value runs to 2026-11-25 and none of the four cells is a blocker. The live
  store stops at 2025-11-26 — exactly the Artemis leg's last day — so the live store differs from the dump in the own
  leg's rows (its as-buyback copy, its price, or the gross_burn_tokens rows themselves). Which one is a store fact; it
  is not guessed here.
- Source to extend it: our own burn read IS the real, permitted, already-wired source (DefiLlama burned-fee revenue ÷
  price, R24, 2025-11-27 onward). Nothing new to wire. The laptop check below says why the live store does not carry
  it into holder value. Proposed review date for the live cells: **2026-12-08** (the laptop check and, if needed, a
  re-derive). Until then the live cells stay as they are: a STALE note is a store fact, not something a code may cover.

## A3 — P2P after 2026-08-25: the BigQuery route is DROPPED; Allium pending

The gap text (settlement cells, the A1 key and its rank): "BLOCKED, clears by 2027-01-31 (review date) — P2P source
pending (Allium free programme, not applied yet); Artemis stopped 2026-08-25; BigQuery dropped (R39)". It sits inside
an Excel formula string on the NRR date column, so it is kept short (157 characters). `config.SOLANA_P2P_ROUTES` holds
the two routes. Nothing was run.

**Cost only: the Token Transfers-only variant (SPL transfers, no native SOL leg), 19.27 GB a day.** The 187 days are
2026-05-28..2026-11-30: the 90-day calibration against the Artemis CSV (2026-05-28..2026-08-25) plus the gap
2026-08-26..2026-11-30 (97 days). **Total 187 x 19.27 = 3,603.5 GB** (3.6 months of the whole 1,000 GB ledger).

Month table — what fits in each month's room AFTER NEAR (NEAR's daily reads first, then its backfill chunks per
docs/r38_near_backfill.md: 2 chunks Dec, 3 Jan, 3 Feb, 4 Mar at ~7.54 GB per day of history). "Room" is that doc's
"Left" column for Dec-Mar and its "Room for history" for a month with no NEAR chunk (Apr on). Days are whole days.

| Run month | Ledger | Used / owed first (NEAR) | Room left for Solana | Solana days | Solana GB | Spare | Days left of 187 | Cumulative GB |
|---|---|---|---|---|---|---|---|---|
| 2026-12 | 1,000 | 119.4 used + 211.1 NEAR daily window + 102.2 top-up + 51.6 other daily + 459.9 NEAR 2 chunks | 55.7 | 2 | 38.5 | 17.2 | 185 | 38.5 |
| 2027-01 | 1,000 | 153.9 reserves + 693.7 NEAR 3 chunks | 152.4 | 7 | 134.9 | 17.5 | 178 | 173.4 |
| 2027-02 | 1,000 | 138.5 reserves + 686.1 NEAR 3 chunks | 175.4 | 9 | 173.4 | 2.0 | 169 | 346.9 |
| 2027-03 | 1,000 | 153.9 reserves + 844.5 NEAR 4 chunks | 1.6 | 0 | 0.0 | 1.6 | 169 | 346.9 |
| 2027-04 | 1,000 | 148.7 reserves | 851.3 | 44 | 847.9 | 3.4 | 125 | 1,194.7 |
| 2027-05 | 1,000 | 153.9 reserves | 846.1 | 43 | 828.6 | 17.5 | 82 | 2,023.4 |
| 2027-06 | 1,000 | 148.7 reserves | 851.3 | 44 | 847.9 | 3.4 | 38 | 2,871.2 |
| 2027-07 | 1,000 | 153.9 reserves | 846.1 | 38 | 732.3 | 113.8 | 0 | 3,603.5 |

What it would do: the 187 days are only finished at the **July 2027 run**, with every spare GB of the ledger used and no
forward read. Over those eight months the gap grows by about 240 more days (2026-12-01..2027-07-31), another ~4,600 GB
at the same rate. A forward daily read alone is 19.27 x 30-31 = **578-597 GB a month**, more than the room in any month
before April 2027 and 68-70% of it after. Either way it does not fit the 1,000 GB a month ledger. ESTIMATE: the 19.27 GB
a day is the variant's figure as given; each month's real room comes from the ledger at run time. Dropping the route
stands.

## Every clear-by date (all REVIEW dates, proposed R39)

| Date | Cells | Why this date |
|---|---|---|
| 2027-01-31 | A1 key, rank, settlement gap | two months for Jake to apply to Allium's free programme and hear back (same review date as the shared R39 dates) |
| 2027-01-31 | A4 total dilution (tab), CP Unlocks Q0 | the unlock route (falls of getSupply.nonCirculating, read from 2026-11-26, net of the locked stake's rewards) is a Jake decision; two months of daily reads by then to judge it |
| 2027-01-31 | UNIFORMITY | the staker-yield route (`issuance_share`, proposed) is a Jake decision |
| 2027-01-31 | free float before 2026-11-26 (repo dump: burns on float, dilution % of float, net float pressure) | whether Artemis's Total Staked (Native) history may be stored (Jake made it cross-check only in R36); the non-circulating stake has no history either |
| 2027-01-31 | Insider share of stake | shared R39 date: a first-party insider list is needed |
| 2027-01-31 | the four S13 cells | shared R39 date |
| 2026-12-08 | live: holder value yield, net holder yield, payout ratio, buying pressure | the laptop check below, then the fix it points to (one week) |

## Laptop command (Jake)

PowerShell, in the repo folder, on the merged commit:

    python r39_solana_store_check.py | Out-File -Encoding utf8 r39_solana_check.txt

It opens `metrics.db`, `token_metrics_audit.xlsx` and `token_metrics.xlsx` read-only and prints: per Solana series
(gross_burn_tokens, actual_buyback_tokens, actual_buyback_usd, price_usd, revenue, staked, issuance) each source's
first / last date and row count; the audit Data rows (Latest date, Source, Status, Note) of holder value, the buyback,
the burn, the float and outflow (b); and the reader's Solana cells for holder value yield, net holder yield, payout
ratio, buying pressure, burns on float, total dilution and net float pressure with their full comments. **Paste back
the whole of `r39_solana_check.txt`.** It answers: (A1) where the own burn leg's rows stop or lose their as-buyback
copy / price; (A2) the exact live text of Burns on float (if its BLOCKED comes from the coverage guard rather than the
float, its date needs that text — see below).

## Could not do

- A1 on the live store: the cause of the 2025-11-26 stop is a live-store fact. On the dump the same code carries
  holder value to 2026-11-25. No code was changed for it; a STALE cell cannot be given a code honestly.
- A2 on the live store: the live "BLOCKED ... latest 2026-11-25" text was not seen. On the dump the blocking component
  is the float's `solana_staked_circulating_tokens` (no stake read before 2026-11-26), now BLOCKED with 2027-01-31. If
  the live float is missing for the same component (a stake read out of its limit), the same text applies there. If
  the live BLOCKED is the burn leg's coverage guard ("BLOCKED — unequal coverage: burn gross_burn_tokens ... covers N
  days"), it needs the laptop output first: no config hook dates that formula, and no date is guessed.
- No staker-yield, unlock or P2P series was invented or wired; each is proposed for Jake.
- Not judged by done_check, seen on the build: the A1 tab's Validator yield / Total yield, stakers / Validator yield,
  gross read "by design — does not apply to Solana". Solana does pay stakers; those cells clear with the same
  staker-yield decision (UNIFORMITY). Not changed here (shared default text).
