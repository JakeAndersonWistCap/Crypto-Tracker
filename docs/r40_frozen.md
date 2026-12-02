# R40 frozen lane: items 4 (NEAR window), 5 (Ether.fi five-chain stake) and 10 (review answers)

All three items were approved by Jake on 2026-12-02. The config change is one block, "ROUND 40 — FROZEN", at the end of
config.py. Every module-level name in it starts with `_R40FZ_`. No earlier config line is edited. There is one keyed
shared-code edit (`build_workbook._multichain_stake_views`, described in item 5) and one read-only laptop script
(`r40_frozen_check.py`).

Sources:
- **Repo-dump build** = `r8build.py` on this commit. It is pinned to the 2026-10-13 vintage.
- **Laptop** = Jake's `r38_review_rows.py --days 3` output of 2026-12-02 (`r40in/laptop.txt`, lines 41-199).
- **F1 / F2 / F5** = docs/r39_show_me.md.

**The one scratch build** (`r8build.py`, all repo dumps, 2026-12-02):

- **Freeze compare: every frozen project 0 undeclared.** Ether.fi 390 cells, Near 632 and Ethereum 614 are all 0, as
  are Aerodrome, Aethir, Chainlink, Fluid, GEODNET, Hyperliquid, Maple, Morpho, Pendle, Sky and Uniswap.
- Against the R39 build (`r39z`), **no frozen project's cells moved at all**: 0 differences on each of the 14.
- done_check's lines for Ether.fi, Near, Ethereum, GEODNET, Aethir and Uniswap are identical to R39's. The totals are 5
  READY, 25 NOT READY and 1 PARKED on the dump build.

---

## Item 4. NEAR: `FROZEN_REVISABLE["Near"]` extended to 2027-04-30 with the 21-cell pattern

**What changed.** The entry was:

    pattern (?i)p2p|settlement|\bNRR\b                                       until 2026-12-31

It is now:

    pattern (?i)^(?!.*throughput)(?!.*DEX volume).*(p2p|settlement|\bNRR\b)
            |^reader\|Summary\|Archetype key$|^reader\|A1 Infrastructure\|Key: change vs previous quarter$
    until   2027-04-30

The old pattern is kept on the entry as `was`.

**The cells it covers on the baseline** (`tests/fixtures/frozen_near.json`, 632 cells). The old pattern covered 25 and
the new one covers 21:

- **Dropped (6)**, because the P2P backfill never touches them. They are DefiLlama DEX and perps cells:
  - audit: Detail — Settlement leg: DEX volume Q0; NRR HEADROOM (trading throughput); NRR ON TRADING THROUGHPUT;
    Trading throughput, trailing 365d
  - reader: NRR headroom (throughput); NRR on trading throughput
- **Added (2)**, because the backfill moves them:
  - reader|Summary|Archetype key (baseline "history filling - forms on 2028-03-30")
  - reader|A1 Infrastructure|Key: change vs previous quarter (baseline "n/a")
- **Kept (19):**
  - audit (11): Detail — Settlement leg: P2P transfer volume Q0; NRR HEADROOM (settlement); NRR ON SETTLEMENT VOLUME;
    Settlement volume, trailing 365d; Settlement volume: last date of the NRR inputs; Trend — a1_nrr_settlement /
    a1_nrr_settlement_headroom / a1_settlement_volume; Which NRR is meaningful here
  - reader (10, including the two keys above): NRR headroom (settlement); NRR on settlement; Settlement inputs: last
    date; Settlement per token, 1-yr change; Settlement volume, 365 days; Settlement/token 1-yr chg, latest / −1 / −2 /
    −3 qtrs; Which NRR is meaningful

**Why 2027-04-30** (as F5). The history chunks land over the Jan-Mar 2027 runs, or reach the April run if December takes
one chunk (docs/r38_near_backfill.md). The April run falls on the 1st-2nd, so 04-30 covers it with a margin. After the
last chunk, the NEAR baseline is rewritten (`python project_freeze.py --write Near`, Jake's call) and the entry lapses.
If Ethereum's R20 pieces push NEAR's floor to May 2027, extend once more in April with that reason.

**Undeclared on NEAR.** The repo-dump build shows **0** undeclared moves, before and after the change. The dump is the
2026-10-13 vintage and holds no P2P restatement or backfill, so no pattern cell moves on it. Neither the old window nor
the new one is exercised on the dump. On Jake's live store, the 1 Dec restatement moves the covered cells, but the
freeze compare runs on the dumps only. Nothing on NEAR needed declaring here.

### Ethereum's window (shown, NOT changed)

    "Ethereum": [{"pattern": r"(?i)settlement|\bNRR\b",
                  "series": "settlement_volume_usd after 2026-08-25",
                  "why": "Ethereum's settlement after 2026-08-25 is the EthP2PBigQuery fill landing 1 Dec, joined to
                          Artemis at the R20 labelled seam, never scaled",
                  "until": "2026-12-31"}]

- **When and why it was set.** It was set at THE FREEZE (Jake 2026-11-30, config.py ~52720). Ethereum's settlement
  series is Artemis's export to 2026-08-25, then our BigQuery rebuild (`fetch/eth_settlement.EthP2PBigQuery`,
  13 weekly pieces) from 2026-08-26. The R20 labelled seam is +6.77% against Artemis over 05-28..08-25, and the rebuild
  is never scaled. The fill was to land from 1 Dec, so the cells built on it move as it lands, without a declaration
  per move.
- **What it covers.** It covers 26 of the 614 cells in `tests/fixtures/frozen_ethereum.json`, all on A1 Infrastructure:
  - audit (14): Detail — Settlement leg: DEX / NFT / P2P transfer volume Q0; NRR HEADROOM (settlement); NRR HEADROOM
    (trading throughput) 1.333; NRR ON SETTLEMENT VOLUME; NRR ON TRADING THROUGHPUT 0.5327; Settlement volume,
    trailing 365d; Settlement volume: last date of the NRR inputs; Trading throughput, trailing 365d 581.09B; Trend —
    a1_nrr_settlement / a1_nrr_settlement_headroom / a1_settlement_volume; Which NRR is meaningful here
  - reader (12): NRR headroom (settlement / throughput); NRR on settlement / on trading throughput; Settlement inputs:
    last date; Settlement per token, 1-yr change; Settlement volume, 365 days; Settlement/token 1-yr chg, latest / −1 /
    −2 / −3 qtrs; Which NRR is meaningful
- **Its pattern has NEAR's old gaps.**
  - **Too wide.** It frees the same six DefiLlama throughput / DEX cells, which here hold live numbers (NRR on trading
    throughput 0.5327, Trading throughput 581.09B, DEX volume Q0 107.59B, headroom 1.333). They can move undeclared
    until 12-31.
  - **Too narrow.** It misses `reader|Summary|Archetype key` and `reader|A1 Infrastructure|Key: change vs previous
    quarter`. Both read "n/a" on the baseline. If the fill makes Ethereum's A1 key form, those two move undeclared.
- **On 2027-01-01** it lapses on its own. If the fill has landed by then, nothing is needed. If it has not, Jake needs
  the NEAR-style decision: extend with a narrowed pattern, or declare per run. Not changed here.

### NEAR's Subsidy cover consistency (shown, NOT changed)

- **Ethereum and Solana** put issuance in (b): `outflow_metrics(p, "b") = ("gross_issuance_tokens",)`, and (a) is
  empty.
- **NEAR** puts validator rewards in (a): `near_validator_rewards_tokens`, the epoch mint less the treasury's 1/10,
  G9 L3. Its (b) is the HSP-007 MPC operator payouts, `near_mpc_operator_payouts_tokens`.
- `SUBSIDY_REVENUE_METRIC["Near"] = revenue_total_usd`, which is gas revenue from the chain's own burn plus the Intents
  fee switch.

**The formula** (`build_workbook` CP `subsidy(("b",))`, `leakage_ii`):

- Subsidy cover = revenue per covered day ÷ (b) $ per covered day. Each side's rate is its Q0 total ÷ its Q0 covered
  days (`_flow_rate`), and both sides go through `_coverage_guard`.
- LEAKAGE (ii) = max(0, 1 − cover).

**Inputs on the repo-dump build** (Data tab, Q0 = 90 days to 2026-10-13):

| Row | Q0 total | Covered days | Per day |
|---|---|---|---|
| Near · revenue_total_usd | 3,980,350.21 | 89 | 44,723.04 |
| Near · outflow_a_usd (validator rewards × each day's price) | 19,271,719.18 | 89 | 216,536.17 |
| Near · outflow_a_tokens | 7,129,770.15 | 89 | 80,109.78 |
| Near · outflow_b_usd (MPC payouts) | BLOCKED — `near_mpc_operator_payouts_tokens`: no rows stored | — | — |

**Both ways, on the dump:**

| Basis | SUBSIDY COVER | LEAKAGE (ii) |
|---|---|---|
| As now: (b) = MPC payouts | **n/a** — "near_mpc_operator_payouts_tokens (the supply-side incentive (b) series): no rows stored — its reader stores the whole published history on its first run" | **n/a** (same text) |
| Alternative: (b) = validator rewards + MPC payouts | **n/a** — the MPC leg holds no row, and unknown is never 0 | **n/a** |
| For scale only: validator rewards alone | 44,723.04 ÷ 216,536.17 = **0.2065x** | **0.7935** |

The validator-only line is a ceiling on the alternative cover, because MPC payouts can only add to the denominator.
It is not a cell. On the same dump, Ethereum's SUBSIDY COVER is 0.0636x and its LEAKAGE (ii) is 0.9364 (fees ÷
issuance).

Jake's live store holds the MPC rows. `python r40_frozen_check.py` prints both ways from his workbook (see the laptop
section).

---

## Item 5. Ether.fi: the five chains' sETHFI shares go into locked_tokens and locked_tokens_underlying

**Evidence** (F2). sETHFI moves cross-chain by burn-and-mint through the vault's LayerZero Teller. F2 traced one
transfer: 9,879.0951 shares burned on Ethereum with no ETHFI out, then minted on Optimism 13 minutes later with no
ETHFI in. The mainnet lockbox and the Teller hold 0 sETHFI. A share is therefore counted on exactly one chain, and the
five chains' shares add up.

**What changed:**

1. `MULTICHAIN_STAKE["Ether.fi"]["into"]` names two targets:
   - `locked_tokens` = Ethereum + Arbitrum + Base + Optimism + Scroll shares, point `derived:sethfi_shares_five_chains`
   - `locked_tokens_underlying` = those shares × `sethfi_accountant_rate`, point
     `derived:sethfi_stake_five_chains_x_rate`. This is the same point and the same figure as R14.4's
     `sethfi_staked_all_chains_tokens`.
2. **`build_workbook._multichain_stake_views`** (the existing R14.4 view, 17 lines added) does the writing. When a spec
   carries `into`, the view writes the targets from the legs it has already read, on the days every leg and the rate
   are held: all chains or no row. The stored rows dated before the first such day stand. The legs are read before
   anything is replaced, so the stake is never summed twice. No other project has `into`.
3. **Declared handovers** (`series_handover`):
   - `locked_tokens`: chain:ethereum:sethfi_shares → derived:sethfi_shares_five_chains
   - `locked_tokens_underlying`: chain:ethereum:sethfi → derived:sethfi_stake_five_chains_x_rate
   A synthetic check (the dump plus the laptop's 12-01 legs on three added days) gives `handover_refusal` = None for
   both.
4. **`contracts.sethfi_shares.supply_is_partial = False`.** The old `partial_reason` is kept as `partial_reason_was`.
   The fetch stops raising `supply_partial` on locked_tokens, and the lock cells lose the PARTIAL label from
   `lock_partial_reason`.
   - `contracts.sethfi` keeps its flag. It is the stored ETHFI.balanceOf(sETHFI) on Ethereum, which is still
     mainnet-only, so its review row stays and is renewed in item 10.

**Before and after.** The free float and the lock rate do not move, on the dump or live. Since R14.4 the float and the
lock rate subtract `lock_display_metric("Ether.fi") = sethfi_staked_all_chains_tokens`, which is already the
five-chain stake (from the seam; mainnet shares before it). Item 5 puts the same legs into the two raw series that
other cells read.

**Repo-dump build (as of 2026-10-13).** The dump holds no L2 legs: they post-date it. The seam is never reached, so the
values are unchanged:

| Cell | Before | After |
|---|---|---|
| FREE FLOAT (tokens) | 686,857,950 | 686,857,950 |
| Lock rate | 0.0914614511 | 0.0914614511 |
| Tokens locked (stake shown) | 88,054,755.8 (mainnet shares, the pre-seam point) | 88,054,755.8 |

**Live, from the laptop's 2026-12-01 rows:**

- Mainnet 84,042,036.6956 + Arbitrum 2,194,784.5715 + Base 297,526.2351 + Optimism 27,086,040.7803 + Scroll 5,756.1537
  = **113,626,144.44 shares**. The L2s are 29,584,107.74 of that.
- Rate 1.2072, as the laptop prints it to 4 dp. F2's full read was 1.2071578.

| Series | Before | After |
|---|---|---|
| locked_tokens | 84,042,036.70 (mainnet, PARTIAL) | **113,626,144.44** |
| locked_tokens_underlying | 106,517,317.50 (ETHFI held by the mainnet vault) | **137,169,482** (113,626,144.44 × 1.2072; 137,164,687 at 1.2071578) |
| Stake the float and lock rate subtract (sethfi_staked_all_chains_tokens) | 137,169,482 | 137,169,482 (unchanged) |
| Free float | unchanged | unchanged |
| Lock rate | unchanged | unchanged |

- **Lock rate.** On 12-01 it is 137.17M ÷ the circulating in use. The laptop output does not include that
  circulating. At the 998,535,999 total that R14.1 read on 2026-11-19, it would be about 13.74%. That figure is
  illustrative, not a store value: `r40_frozen_check.py` prints the real one.
- **Live cells that do move.** These cells read raw `locked_tokens` or `locked_tokens_underlying`, so they move from the
  first seam day:
  - the A3 staking yield, whose `PROTOCOL_YIELD["Ether.fi"]["lock"] = locked_tokens_underlying` (mainnet ETHFI
    106.5M → 137.2M);
  - the A2 / A1 "Staked tokens" columns;
  - the insider share's stake denominator (`_INSIDER_STAKE["Ether.fi"]` reads locked_tokens).
  These cells are not frozen-compared on the live store.

**Declared moves on the frozen baseline: none were needed.** No `declare_later_move` was added, because none of the 390
Ether.fi cells moves on the repo-dump build:

- The five-chain view needs the L2 legs, and the dump has none, so the stored mainnet rows stand.
- Dropping `supply_is_partial` only removes the PARTIAL↑ number format from the lock cells (`partial_fmt`). That is a
  format change; the freeze compare reads values, not formats. No text cell carries the label.

So Ether.fi reads 0 undeclared with nothing declared. A `declare_later_move` needs the cell's exact new value on the
dump build, and declaring a move that does not happen there would be a false record. The moves happen only on stores
that hold the L2 legs (Jake's live store), and the freeze compare does not run on those.

**One thing to know about the dump history.** Before the seam, the lock cells now show the mainnet figure without the
PARTIAL format. On the dump that is every day. On the live store it is only the days before the L2 legs were first
stored. The figure is still mainnet-only there, and the handover's `composition_change` names it.

---

## Item 10. The expired REVIEW_ANSWERED entries

`r38_review_rows.py` hard-codes the nine R38 keys (its `ROWS`), and it does not query GEODNET, Near or Uniswap at all.
So its silence on those three says nothing about whether they were raised. What it prints for each key is the last 3
review_queue rows, whichever run they came from; it does not restrict them to the latest run.

**Renewed: ten entries**, appended to `REVIEW_ANSWERED` with `decided` = "Jake 2026-12-02 (R40 item 10)". The expired
entries stay on record.

| Old idx | Row | Decision | New until | What the wording corrects (F1 / R38) |
|---|---|---|---|---|
| 2 | Ether.fi · locked_tokens_underlying · supply_partial | ACCEPT | 2027-03-31 | 106,517,317 on 12-01. The L2 vaults' 25,973,266 ETHFI is left out of the stored read. From R40 the workbook series is five chains × rate. |
| 31 | Aethir · circulating_supply · onchain_vs_coingecko | ACCEPT | **2027-01-31** | Confirmed in the laptop output: CoinGecko 20,128,764,593 on 11-29..12-01; ours 25,544,173,917 = the Dec row; +26.90%. |
| 33 | Aethir · locked_tokens_wrapper · supply_partial | ACCEPT | 2027-03-31 | Names the EigenLayer ATH Vault, not "Arbitrum staking". 826,103,366 (store, 12-01). |
| 34 | Aethir · total_supply · supply_partial | ACCEPT | 2027-03-31 | Axelar escrow backs Arbitrum; Solana is unreconciled. |
| 32 | World Mobile · total_supply_gross · out_of_bounds | REJECT | 2027-03-31 | 309,857,600 + Cardano 650,808,703 = 960.7M < 1.42bn; G6-1a. |
| 37 | World Mobile · total_supply_gross · supply_partial | ACCEPT | 2027-03-31 | Names the un-reissued Ethereum supply too; the value is rejected and not stored. |
| 35 | Hyperliquid · gross_burn_tokens · supply_partial | ACCEPT | 2027-03-31 | A leg of total_burn_tokens. 12-01 store: Fund 24,074.95, Core 3,299.17, EVM priority 375.33. |
| 36 | Maple · treasury_holding_tokens_chain · supply_partial | ACCEPT | 2027-03-31 | 42,290,111 unchanged; the page is primary. |
| 29 | GEODNET · circulating_supply · flat_supply | ACCEPT | 2027-03-31 | See below. |
| 30 | Near · circulating_supply · impossible_relation | ACCEPT | 2027-03-31 | See below. |

**Not renewed: two.**

- **1 Ether.fi · locked_tokens · supply_partial.** Item 5 is its root fix. `sethfi_shares` is no longer
  `supply_is_partial`, so `fetch/chain.py _emit_parts` no longer raises this row: it is a single-component read, with
  no refused components. The fix and the renewal would land in the same commit, so a renewal is not needed.
- **50 Uniswap · circulating_supply · onchain_vs_coingecko.** The old entry asked for "re-check by 11-30". That
  re-check needs CoinGecko's live figure, which robots.txt disallows here, and Jake's store row for the key; neither is
  available here. The 10-13 dump's rows (−2.00%) predate PR1B.4's like-for-like from 11-02. Renew only after Jake's
  paste-back (section 3 of `r40_frozen_check.py`).

**GEODNET (29): holds.** The claim is structural.

- config.MOVES_DAILY says GEODNET's circulating moves daily (~100K GEOD from the mining wallets), so every day
  CoinGecko's figure does not move raises `flat_supply`.
- GEODNET's circulating is judged on-chain (CIRCULATING_ONCHAIN status established, reference bridge_reconciliation,
  ratios_use onchain). CoinGecko's figure is recorded only.
- On the dump: 462,370,402.62 flat from 10-05 to 10-11, then 460,548,399.54 from 10-12. The old text's
  "462,548,399.54" misprinted it; the new text corrects it.

**Near (30): holds, with new magnitudes.**

- CoinGecko's own circulating and total cross by a few dozen NEAR. On the dump: +22 on 10-10 (1,308,578,114 against
  1,308,578,092). The 10-12 queue row reads 1,308,756,943 against 1,308,756,891 (+52, 4.0e-8). The pair is the other
  way round on 10-12 and 10-13. The old text said 2 NEAR.
- The tolerance stays zero: the relation is an identity.
- Neither figure judges a NEAR cell. NEAR's circulating is the lockup rule (first_party, no CoinGecko fallback).
- The new text says that a gap beyond a few hundred NEAR is not this issue.

**Why these `until` dates:**

- **2027-03-31 for the standing labels.** Their cause is structural (a contract flag, an unwired leg, a pending
  decision), and its evidence does not move month to month. One quarter replaces monthly renewal churn. The entries
  still lapse, and still get re-checked before NEAR's window ends.
- **2027-01-31 for Aethir's circulating.** Ours moves to a new schedule row every month (Jan 2027 next). The answer
  holds only while CoinGecko stays on the May 2026 row, so it gets a shorter leash and a re-check after the January row.
- No allowlist entry (`REGRESSION_ALLOWLIST` / `ACCEPTED_NAMED_GAPS`) is touched.

---

## Laptop (Jake): one read-only command

    python r40_frozen_check.py

It opens `token_metrics_audit.xlsx` (read-only) and `metrics.db` (mode=ro). It writes, fetches and bills nothing. It
prints:

1. **NEAR's Subsidy cover and Leakage (ii), both ways:** as now, and with (b) = validator rewards + MPC payouts. It
   also prints the Data-tab inputs: revenue_total_usd, outflow_a_usd and outflow_b_usd, each Q0 with its covered days.
2. **Ether.fi's lock and float rows:** circulating_supply_used, sethfi_staked_all_chains_tokens, locked_tokens,
   locked_tokens_underlying, the rate and free_float_tokens, plus the lock rate. Run it once before pulling this
   commit's build and once after: locked_tokens and locked_tokens_underlying should move, and the float and lock rate
   should not.
3. **The review_queue rows since 2026-11-25** for GEODNET flat_supply, Near impossible_relation and Uniswap
   onchain_vs_coingecko, with their basis.

**Paste back** all three sections. Section 3's Uniswap basis line (ours against CoinGecko, %) decides the Uniswap
renewal. If a Near row shows a gap beyond a few hundred NEAR, the Near answer does not describe it.
