# R42d lane FL — fee legs, and Flows' fees

## Jake's decisions

Jake, 2026-12-04, on docs/r42c_lane_fr.md:

- **Decision 3, Flows.** "Fees paid by customers": apply the one-line fix so every project reads its own fees definition.
- **Decision 4, the four DefiLlama fee legs: approved.** NEAR Perps, HyperEVM gas, Unichain sequencer fees and Ethereum blob fees, as DefiLlama components on the existing adapter, with no new reader. Their revenue legs are wired the same way where DefiLlama gives one.

Jake, 2026-12-04, on this lane's first report:

1. **Route B.** The summing lands only together with the legs' rows appended to the frozen dumps, so no frozen cell ever reads BLOCKED.
2. **Ethereum blob fees** stay a named gap ($29,236 over 90 days, about 0.06% of its fees). No new read.
3. **The HyperEVM gas burn counts as Hyperliquid holder revenue,** the same as NEAR's and Ethereum's burns.
4. **Unichain's revenue stays unwired.** It is already inside Uniswap's revenue.

Jake, 2026-12-04, on part (B):

5. **The cut rule is agreed.** Each dump is cut to the last day of its own fees, so Hyperliquid's runs to 2026-10-13.
6. **The HyperEVM gas goes into revenue.** "Put the HyperEVM gas into revenue as well ... none goes to suppliers ... the payout should come back to 1 or below." Hyperliquid's payout ratios now divide by the revenue line that holds the HyperEVM leg (section 3).
7. **The payout above 1 is accepted as timing.** "Accept it above 1 with the existing CHECK flag. Add a note that it's timing ... Same treatment as Uniswap's 114%. No lag." See section 4.

## How the branch is split

The lane is split into two commits, using the config tail-block method. (A) was built on 1dd641b, after lane BO's append loader was merged, and is merged on `claude/post-freeze` as 0adb584. (B) is one commit on d8decba, after Jake's append file has landed.

- **(A) Fetch only. Lands now.**
  - The three DefiLlama component slugs, and the METRICS of the five series they store. Nothing is summed.
  - The Flows fix.
  - One test pin (`tests/test_adapters.py`).
  - These two documents.
- **(B) The summing. Lands with the append, next round.**
  - FEES_TOTAL, REVENUE_TOTAL, MASTER_FEES_OVERRIDE / METRIC_ALIASES, REVENUE_SPLIT, the S13 parts and Flows lines, and A4's own-series cells.
  - The HyperEVM burn in holder value: `HOLDER_VALUE["Hyperliquid"]` `burn_credited`, plus a small `usd_direct` branch in `build_workbook._holder_value_views`.
  - The declared moves, computed on a build with the rows appended.
  - Its test pins.

All reads were keyless on 2026-12-04, with user agent `token-metrics-check/1.0`. `api.llama.fi/robots.txt` answers 404, so nothing is disallowed.

## 1. The legs

Sums are over the 90 days to 2026-12-02 and over the dumps' Q0 (the 89 days to 2026-10-12).

| Leg | DefiLlama slug, data type → stored metric | 90 days | Dumps' Q0 | What it measures |
|---|---|---|---|---|
| NEAR Perps fees | `near-perps` dailyFees → `near_perps_fees_usd` | $280,116 | $106,761 | "Builder code revenue from Hyperliquid Perps Trades". Listing id 7995, under `parent#near-protocol`, chain Hyperliquid L1, from 2026-06-08 ($102 on its first day). |
| NEAR Perps revenue | `near-perps` dailyRevenue → `near_perps_revenue_usd` | = fees | = fees | The builder fee, kept whole. Holders revenue is 0 and is not read. |
| HyperEVM gas | `hyperliquid-l1` dailyFees → `hyperevm_gas_fees_usd` | $2,249,288 | $2,709,193 | EIP-1559 base + priority fees. `chain#hyperevm`, not under `parent#hyperliquid`, from 2025-02-22. |
| HyperEVM gas burned | `hyperliquid-l1` dailyRevenue → `hyperevm_gas_burned_usd` | = fees | = fees | "All HyperEVM gas fees are burned." Holders revenue equals revenue. |
| Unichain sequencer fees | `unichain` dailyFees → `unichain_fees_usd` | $30,251 | $30,621 | User transaction fees, L1 data fees included. `chain#unichain`, not under `parent#uniswap`. |

**Double count (fees): none.**

- `hyperliquid` equals perps + spot + HLP + outcomes, and `uniswap` equals v1 + v2 + v3 + v4. Each holds to the dollar on every one of the 90 days ($278,165,998 and $320,360,351), and neither lists the new leg.
- NEAR's gas (`near`) and Intents (`near-intents`) are other modules on another chain than Perps.
- Uniswap's parent fees on the Unichain chain are LP swap fees in pools, not the chain's sequencer gas.
- NEAR Perps' builder fees are also inside Hyperliquid's perps fees ("builder fees included"). That is two projects with one payment each, and no project counts it twice.

**Unichain revenue: not wired (decision 4).** Uniswap's revenue is DefiLlama's `uniswap` dailyRevenue: TokenJar releases against UNI burns. On the Unichain chain that is $26,208 over the 90 days, against Unichain's net fees of $25,133. From 2026-01 it is $126,181 against $140,776. The Net Fee Splitter's 85% lands in the Unichain TokenJar.

**Ethereum blob fees: a named gap (decision 2).** DefiLlama has no slug for them. They are a label inside `ethereum` ("Transaction Blob Fees"), served only by the v2 label-breakdown chart and read by DefiLlama from Dune. They are recorded in (B)'s `R42D_FL_NOT_WIRED`.

**Named gaps, unchanged:** Hyperliquid's USDH reserve yield and World Mobile's telecom revenue.

## 2. Part (A): fetch only, and the Flows fix

**The config.** One block at the end of `config.py`, banner "ROUND 42d — LANE FL (fee legs, Flows fees)":

- The component slugs on NEAR (2), Hyperliquid (2) and Uniswap (1).
- The five METRICS (`only_projects` set; archetypes none).
- For NEAR Perps and HyperEVM, revenue is read first, so the fees leg can refuse a partial day below it (`not_below`, D1-1).
- Nothing reads the five series.

**The Flows fix.** `build_workbook.flow_statements` reads `config.metric_alias(name, config.fees_headline_metric(name))`, and the supplier line's label follows it. On the dumps:

| Project | Flows fees before | After (Q0) |
|---|---|---|
| Chainlink | `fees_usd` (aggregator core) $15,083,573 | `customer_revenue_usd` $15,229,630, as its fee cells |
| Ethereum | `fees_usd` (DefiLlama) $37,390,255 | `fees_usd_blockscout` $37,971,771, as its fee cells |
| World Mobile | `fees_usd`, n/a | `own_chain_fees_usd` $43,215 |
| Ether.fi | `fees_usd` (gross) $36,828,096 | `fees_net_cashback_usd`: n/a on the dumps, as Ether.fi's own fee cells there |

**(A)'s frozen impact: 0.** Two builds were made with `project_freeze._build`'s path (`tests/real_dump.to_store` on the committed dumps, `pin_frozen_probe`, as of 2026-10-13). One is at 1dd641b and one at 1dd641b + (A). Cells were read with `project_freeze.cells` for all 31 projects.

- **0 cells differ, on any project.** All 18 frozen projects read 0 undeclared, both at head and with (A).
- **No `project_freeze.cells` key reads Flows.** Its tabs are A1–A4, CP and Master, and the reader's Summary, A-tabs, Comparison and Business.
- **What (A) does show, on tabs that are not frozen:**
  - The Data tab gains 155 rows: the five series × 31 projects, the same convention as `intents_fees_usd` and `vault_fees_usd`.
  - The owning project's row reads "n/a — Data: no rows stored" until the laptop run stores it. Every other project's row reads "not applicable to this project's archetypes".
  - The Coverage tab has no row for them.
  - Flows changes as in the table above.
- **The guard on (A):** section 5.

## 3. Part (B): the summing, with the append

- **NEAR.**
  - `FEES_TOTAL` = gas + Intents + Perps. `REVENUE_TOTAL` adds the Perps revenue.
  - `REVENUE_LEG_FROM` 2026-06-08 for both Perps legs: a leg that had not started is 0 before its start, as AQAv2's is. Without it, NEAR's back quarters would go blank.
  - The S13 FEES and REVENUE lines gain a Perps part, and so do the Flows lines.
  - Fee per transaction and A4's burn stay on the gas (R42c).
  - Holder revenue is unchanged: the builder fee is kept, not burned or bought back.
- **Hyperliquid.**
  - `FEES_TOTAL` = trading + HyperEVM gas, on every fee cell through the alias. S13 FEES reads it.
  - `REVENUE_TOTAL` adds the HyperEVM burn.
  - A4's burn mechanism stays on the trading fees (`FEE_CELLS_OWN_SERIES`). A4's burn leaves out the HyperEVM burn (G7 0c).
  - **The payout ratios' base is the revenue line with the HyperEVM leg** (Jake 2026-12-04: "put the HyperEVM gas into revenue as well ... none goes to suppliers"). The change uses the existing hook, `revenue_base.ratio_metric` (as Sky's pre-distribution base): `revenue_ratio_base_metric("Hyperliquid")` = `revenue_total_usd`.
    - The net payout ratio, both supplier payouts, the A3 coverage ratio and the Flows value statement divide by it.
    - The documented buyback share's own base (`revenue_base_metric`) stays `revenue_usd`.
- **Hyperliquid holder revenue (decision 3).** `HOLDER_VALUE["Hyperliquid"]["burn_credited"]` credits `hyperevm_gas_burned_usd`.
  - **The same machinery as NEAR's burn.** It is credited beside the Fund's buyback (`with_buyback`): a burn day after the buyback's last stored day waits for it.
  - **The series is DefiLlama's $ figure.** `usd_direct` is a new branch in `_holder_value_views`: no tokens × price step, because no token series of the whole burn is stored.
  - **It also enters A3's key numerator.** Through R21b it counts as "revenue sent to holders", as NEAR's and Ethereum's burns do.
  - **Two text tweaks.** `_holder_value_note_base` and the CP funding text say "in $ as stored" for it.
- **Uniswap.** `FEES_TOTAL` = swap fees + Unichain sequencer fees, on every fee cell through the alias. S13 FEES reads it too. A4's burn share keeps the line, because Unichain's net fees feed the same UNI burn. Revenue is unchanged.

## 4. (B)'s declared moves, built with Jake's append file

**The file.** `fixtures/r42d_fee_legs.json` is Jake's FL6 output, landed on `claude/post-freeze` in 35b15d8.

- **Format.** Lane BO's append format: one section per frozen dump, with its own as-of and dumped_at; new series only, nothing replaced.
- **The cut.** Each section runs from the dump's first day (as-of − `meta.days` = 2025-09-08) to the last day the dump's own `fees_usd` holds. That is 2026-10-12 for NEAR and Uniswap. It is 2026-10-13 for Hyperliquid, whose dump was refreshed from a later export. Jake agreed this rule on 2026-12-04.
- **The rows.** NEAR 127 + 127, Hyperliquid 401 + 401, Uniswap 400. The Q0 sums are 106,761, 2,721,384 and 30,621, exactly the expected values.
- **The loader.** (B) names the file in `config.FIXTURE_APPENDS` for the three projects, so `tests/real_dump.with_appends` applies it in every build from the dumps.
- **The comparison.** The build was made with (B) and compared with `claude/post-freeze` d8decba (Jake's file in 35b15d8, plus the R42e Pendle append). Pendle matches its frozen baseline in all 390 cells on the same build.
- **The simulation matched.** The earlier simulation (DefiLlama read 2026-12-04, the same cut) gave the same 168 moves to the same values. Jake's rows equal DefiLlama's on every day that matters.

**Why the cut stops at the dump's own last fee day, and not at 2026-10-12 for every project.** A first try stopped Hyperliquid's legs at 2026-10-12. That dropped 2026-10-13 from Hyperliquid's summed line: Fees Q0 read $229,015,957, below the trading fees alone. Through the S13 same-days rule it also cut the holder-revenue line by a day. A leg must end where the line's base leg ends.

| | Cells that move | Declared |
|---|---|---|
| Hyperliquid | 70 of 633 | all |
| NEAR | 70 of 629 | all |
| Uniswap | 28 of 489 | all |
| The other 16 frozen projects (OriginTrail now among them), Plume and the 11 without a dump | 0 | — |
| Cells that read BLOCKED or n/a and held a value before | **0** | — |
| Rank cells | **0** (Hyperliquid's A3 key moves; its rank does not) | — |
| Frozen projects with an undeclared move (with (B)'s declarations) | **0 of 19** | — |

The headline moves:

| Cell | d8decba ((A) merged) | (B) with the append |
|---|---|---|
| NEAR Fees Q0 (every fee cell) | $15,716,155 | $15,822,916 |
| NEAR Revenue Q0 | $3,980,350 | $4,087,111 |
| NEAR fees ÷ issuance | 0.73395 | 0.73894 |
| NEAR holder share and net payout (S13) | 0.97906 | 0.95348 |
| Hyperliquid Fees Q0 | $229,062,929 | $231,784,313 |
| Hyperliquid Revenue Q0 | $180,837,120 | $183,558,504 |
| **Hyperliquid HOLDER REVENUE Q0 (S13)** | $182,237,166 | **$184,958,550** (+$2,721,384, the HyperEVM burn) |
| **Hyperliquid holder value yield** | 0.028050 | **0.028469** |
| **Hyperliquid net holder yield** | −0.056755 | **−0.056336** |
| **Hyperliquid A3 key (revenue to holders ÷ new supply)** | 0.33076 | **0.33570** (−1 to −3 quarters: 0.5679 → 0.5769, 1.2869 → 1.3014, 1.1476 → 1.1638) |
| Hyperliquid holder share (S13) | 1.00774 | 1.00763 |
| **Hyperliquid net payout** (holder value ÷ the ratio base) | 1.00774 (÷ `revenue_usd`) | **1.00763** (÷ `revenue_total_usd`; it read 1.02279 before the base change) |
| Hyperliquid A3 coverage ratio (actual buyback ÷ revenue) | 1.00774 | 0.99280 |
| Hyperliquid supplier payout, fees only | 0.21054 | 0.20806 |
| Hyperliquid gross payout (holder value ÷ fees) | 0.79558 | 0.79798 |
| Uniswap Fees Q0 | $400,876,743 | $400,907,364 |
| Uniswap A4 burn share of fees | 0.079465 | 0.079459 |

**The rest is in config.** The full list is `_R42FL_MOVES` in (B)'s block. Each cell is recorded through `declare_later_move(project, key, to, why, "2026-12-04")`.

**The append step is one config line in (B):**

```python
FIXTURE_APPENDS.update({_p: ("fixtures/r42d_fee_legs.json",) for _p in ("Near", "Hyperliquid", "Uniswap")})
```

The five series are new to the three dumps, so no `FIXTURE_APPEND_REPLACES` entry is needed. Each applied record reads `'replaced': {}`.

**Hyperliquid's net payout above 1 is accepted as timing** (Jake 2026-12-04: "accept it above 1 with the existing CHECK flag ... Same treatment as Uniswap's 114%. No lag").

- **It reads 1.00763.** It was 1.00774 at head, before this lane.
- **The cause.** In Q0 the Assistance Fund's credited buyback, $182,237,166, exceeds the Fund's revenue (`revenue_usd` + AQAv2, $180,837,120) by $1,400,046 (0.8%). The Fund buys after the fees land, so a 90-day window can hold a little more buying than revenue.
- **The burn cannot close it.** It adds $2,721,384 to holder value and to the base alike.
- **The note.** It uses the same hook as Uniswap's, `PAYOUT_ABOVE_ONE["Hyperliquid"]` (B5). That replaces the R7 text about a 1.14 ratio. The note sits on the payout and holder-share cells (`_payout_note`, `share_note`).
- **No frozen cell changes.** Notes are not cell values: the moved set with the note equals the set without it.
- **The Flows CHECK stays.** No lag is applied.

## 5. The measuring-point guard

`python measuring_guard.py --compare tests/fixtures/guard_baseline.json`:

| Code | Result |
|---|---|
| 1dd641b (head, then) | 1 violation, Plume CP SUBSIDY COVER, from before this lane. Lane GP has since cleared it. |
| 1dd641b + (A) | the same single line, character for character: no new line from (A) |
| d8decba + (B), with Jake's append file through `FIXTURE_APPENDS` | **0 violations** |

- **No `DECLARED_COMPONENTS` entry is needed.** The five series are new metrics with one source each. The burn credited in holder value printed no BASIS line.
- `tests/fixtures/guard_baseline.json` was not touched.

## 6. Re-dumping frozen projects

- **It is refused by design.** `dump_fixture.py --from-export` refuses a frozen project. `exempt_dump.py` refuses one too (f5aa653) unless `--replace-frozen-dump` is given.
- **The route taken: export, then append.**
  - The laptop exported only the five new series, cut to each frozen dump's range, in lane BO's append format: `fixtures/r42d_fee_legs.json`, 35b15d8.
  - (B) names that file in `FIXTURE_APPENDS`.
  - The frozen dumps are untouched.

## 7. Laptop steps

docs/r42d_laptop_block.md holds steps FL1 to FL7, and they have been run. Jake's FL6 and FL7 output matched the expected values: 127 / 401 / 400 rows, and Q0 sums of 106,761 / 2,721,384 / 30,621.

## 8. Tests

- **(A).** `tests/test_adapters.py`. The one pin: the "read at most once a day" example moves from Uniswap, which now has a component never stored, to Fluid.
- **(B).** The pins of the summing:
  - `test_r10_near`, `test_r11_near`, `test_round_g2`: the synthetic NEAR / Hyperliquid groups gain the new legs, and the sums are updated.
  - `test_round_p2e34`, `test_round_g2`: `REVENUE_TOTAL`.
  - `test_r20_eth`, `test_r15_round`: the "unaliased project" example moves from Uniswap to Fluid.
  - One new assertion: Perps is 0 before its start.
- **The frozen gate** (`tests/test_pr1_freeze.py`) was not run. Its check was made directly on the build with the append: `project_freeze.undeclared` gives 0 for all 19 frozen projects.

## 9. Open

1. **Flows sums each line over its own covered days.** This predates the lane, and the fix makes it visible. Chainlink's Q-4 "→ to suppliers" reads −$3,866,173 on the dumps (fees cover fewer days than revenue).
2. **The first read stores 455 days,** from about 2025-09-05. That covers each dump's range, from 2025-09-08.
