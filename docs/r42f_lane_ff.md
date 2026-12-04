# R42f lane FF: the float on each dump's own day

Branched from d8decba (`claude/post-freeze` head). Jake's items 2, 3 and 4 (2026-12-04).

## The short answer

- **Item 2 (committed).** The float is now carried past the build's as-of only where it already forms on the as-of. It
  is carried to circulating's own last day, the day CP circulating reads. The cells move on exactly two projects:
  Plume (16 cells, not frozen) and OriginTrail (5 cells, frozen, declared). All 19 frozen projects read 0 undeclared.
- **Item 3 (report only).** Solana's float is n/a at 2026-10-13 because staked SOL is first stored on 2026-12-01.
  World Mobile's float is n/a at 2026-10-13 because all three of its lock and held legs are first stored after that
  day. World Mobile's 727,970,156 is **not** a correct float by Jake's definition. Its base is CoinGecko's stale
  851,874,782. No existing series gives a correct base on the dump.
- **Item 4 (config + laptop block).** The missing piece is a price reference on a completed day on or before
  2026-10-13. The on-chain pool rows start 2026-11-18. Coinbase Exchange's `PLUME-USD` fills the gap, through the
  existing Coinbase reader. The product is declared in config. The laptop block is `docs/r42f_laptop_block.md`.

## 1. Item 2: the narrow rule

**Where.** `free_float.views`, the one place the float is formed. The float is first formed on
`days = circulating's first day .. as-of`, as before. If it then holds a value on the as-of, and circulating's last row
is later than the as-of, it is formed once more on `circulating's first day .. circulating's last day`. All three
components are formed on the same days. A float that does not form on the as-of keeps its old range and its
missing-component text. On a live store the as-of is the run's day, so nothing changes there. No config change.

**Builds.** `project_freeze._build` plus `pf.cells` for all 31 projects. The first build ran on a copy of d8decba. The
second ran on the same copy with only `free_float.py` changed. Script and outputs:
`/tmp/claude-0/-home-user-Crypto-Tracker/e84ff2c6-8546-5133-82ff-742643596bbf/scratchpad/ff42f/`
(`before.json`, `after.json`, `cmp.py`).

**Every cell that moved: 21, on 2 projects. The other 29 projects: 0.**

OriginTrail (frozen; 5, declared in the ROUND 42f block):

| Cell | Before | After |
|---|---|---|
| audit, CP, FREE FLOAT (tokens) | 352,506,729 | 351,800,785 |
| audit, CP, Free float ÷ circulating | 0.78812235 | 0.786544025 |
| audit, CP, Staked / locked inside circulating (tokens) | 94,767,389.2 | 95,473,332.7 |
| reader, A2 Coordination, Free float (tokens) | 352,506,729 | 351,800,785 |
| reader, A2 Coordination, Free float market cap | 76,406,313.5 | 76,253,299.3 |

Plume (not frozen; 16):

| Cell | Before | After |
|---|---|---|
| audit, A1, FREE FLOAT (tokens) | 6,471,180,750 | 6,913,493,870 |
| audit, CP, FREE FLOAT (tokens) | 6,471,180,750 | 6,913,493,870 |
| audit, CP, Free float ÷ circulating | 0.920460332 | 0.983374921 |
| audit, CP, Staked / locked inside circulating (tokens) | 134,961,415 | 116,880,526 |
| audit, CP, Dilution (a) ÷ free float | 0.000156097787 | 0.000146110926 |
| audit, CP, Dilution (b) ÷ free float | 0.0041848324 | 0.00391709422 |
| audit, CP, Dilution (c) ÷ free float | 6.34283185e-05 | 5.93702868e-05 |
| audit, CP, Dilution (e) ÷ free float | 0.393068903 | 0.367921049 |
| audit, CP, TOTAL DILUTION ÷ free float | 0.397473261 | 0.372043624 |
| audit, CP, NET FLOAT PRESSURE | −0.397473261 | −0.372043624 |
| audit, CP, Trend (cp_float) | … QoQ +10.7% | … QoQ +18.3% |
| reader, A1, Free float (tokens) | 6,471,180,750 | 6,913,493,870 |
| reader, Comparison, Net float pressure | −0.397473261 | −0.372043624 |
| reader, Comparison, Total dilution, % of float | 0.397473261 | 0.372043624 |
| reader, Summary, Net float pressure | −0.397473261 | −0.372043624 |
| reader, Summary, Total dilution, % of float | 0.397473261 | 0.372043624 |

Plume's float is now 7,030,374,396 circulating less 116,880,526 staked on 2026-12-04, the same figure lane GF found.
Solana and World Mobile do not move: their floats do not form on 2026-10-13, so they are untouched. No project's
"formed" status or missing-component text changed.

**Freeze.** Against the committed baselines with the new declarations, all 19 frozen projects read 0 undeclared moves.
The second build also re-checks Plume's config (section 3): 0 frozen moves. See section 5.

## 2. Item 3: Solana and World Mobile at 2026-10-13 (report only, nothing filled)

The legs come from a two-project build of the dumps at the as-of 2026-10-13 (`legs.py`, `legs.json` in the scratchpad).

**Solana.** Float = circulating − `solana_staked_circulating_tokens`. There is no issuer or held leg.

| Leg | First row | Last row | On 2026-10-13 |
|---|---|---|---|
| circulating_supply_used (CoinGecko) | 2025-09-12 | 2026-12-03 | 589,163,311 |
| solana_staked_circulating_tokens (solana_rpc) | **2026-12-01** | 2026-12-03 | none: missing |

The RPC serves no past stake (`FLOAT_PENDING`: BLOCKED, clears by 2027-01-31). The float formed on 2026-12-03 would
be 592,890,901 − 380,022,739 = 212,868,162.

**World Mobile.** Float = circulating − (`locked_tokens` + `wm_staking_base_tokens`) − issuer (none declared) −
`wm_buyback_held_tokens`.

| Leg | Source | First row | Last row (value) | On 2026-10-13 |
|---|---|---|---|---|
| circulating_supply_used | CoinGecko `circulating_supply` | 2025-10-28 | 2026-12-02 (851,874,782) | 851,874,782 |
| locked_tokens (Locked Staking, Base 9,535,837 + Cardano 35,155,074) | wm_supply, Base balanceOf + Koios | **2026-10-19** | 2026-12-02 (44,690,911) | none: missing |
| wm_staking_base_tokens (Core + Premier + Network Builders + Vested) | wm_chain, Base | **2026-12-01** | 2026-12-02 (70,194,508) | none: missing |
| issuer / treasury | none declared (`family_in_circulating` False) | n/a | 0 | 0 |
| wm_buyback_held_tokens (buyback contract + Safe) | wm_chain, Base + BNB | **2026-12-01** | 2026-12-02 (9,019,207) | none: missing |

**727,970,156, decomposed (2026-12-02):** 851,874,782 − 114,885,419 staked (44,690,911 + 70,194,508) − 0 issuer −
9,019,207 held = 727,970,156.

**Is it a correct float by Jake's definition? No.**

- **The base is the stale CoinGecko figure.** 851,874,782 is CoinGecko's `circulating_supply`. It has not changed
  since 2026-04-22. R41 decision 3 labels it a STALE ISSUER FIGURE. Jake's definition excludes it as the base.
- **Hack mints.** CoinGecko's figure was set before the exploit, so it holds no hack mints. That is only because it is
  stale. It is not a measurement that excludes them. It also does not drop the CCIP hack-origin 20,541,984.31. That is
  subtracted only in option B / C.
- **Treasury.** The issuer leg is 0. That rests on R37b's inference that the signer family (265,370,454, which holds
  the two 2-of-3 multisigs' 104,465,834) is already outside CoinGecko's figure. The inference compares the family with
  the gap between released supply and that same stale figure.
- **Mixed days.** The legs are read on 2026-12-01/02. They are subtracted from a base set on 2026-04-22.

**The correct base from existing series: none forms on the dump.** The only hack-clean supply in the code is option
B / C. Option B is `total_supply_with_cardano_tokens`: the chains' sum net of the 20,541,984.31 hack-origin. Option C
is B plus the Ethereum snapshot leg, 1,013,930,149.415209, less the running Base re-issues
(`wm_recovery_reissued_cum_tokens`, 81,189,160.11 by 2026-12-01). Both are built from `total_supply_gross`, and that
is stored only inside its bound [1.42bn, 2bn]. Today it is about 0.31bn, so it is never stored. The dump holds no
`total_supply_gross`, so neither B nor C forms. Even formed, C is a total supply, about 1.87bn on R39's illustration.
Less the signer family (265.37M) it would still be about 1.6bn. That is about 0.76bn above CoinGecko's figure, and no
series names those holdings. So no correct circulating base exists from existing series. The correct float stays n/a
until an official circulating figure arrives (the feed Jake requested, review 2027-01-31), or until a chain-based
circulating set with the issuer wallets named exists.

## 3. Item 4: Plume's SUBSIDY COVER CHECK (inputs)

**What is missing, exactly.** `credibility.price_inputs` gives Plume one price row: `in_price_onchain`. Plume had no
Coinbase product. That row compares `price_usd` with `price_usd_onchain` (the PLUME/WETH 1% pool on Ethereum,
`fetch/price_onchain.py`). It is compared at the instant of the price used. Otherwise it is compared at 00:00 UTC of
the latest completed day both hold, on or before the build's as-of (`_price_at_use`, `_common_day`). On the fixture
build the as-of is 2026-10-13, and the price used is `price_usd` 2026-10-13 (a 00:00 point, read 10-16). The Plume
dump's `price_usd_onchain` holds 16 rows, **2026-11-18..12-03**. `price_usd_onchain_at` holds 8 rows from 2026-11-25.
So no day on or before 2026-10-13 holds both: "no completed day on which both price_usd and price_usd_onchain have a
00:00 point". `cp_subsidy_cover` = (`@fees`, `@emissions`, `@price`), and `@price` resolves to that row, so the cell is
CHECK (inputs).

**Why the existing on-chain reader cannot fill it.** It reads the last 30 days on a first read (`FIRST_DAYS`), then a
week (`AT_DAYS`). 2026-10-13 is 52 days back. No backfill or archive route stores `price_usd_onchain` (grep:
`fetch/archive.py` has none).

**The existing source that fills it: Coinbase Exchange, PLUME-USD, through the existing Coinbase reader.**

- `fetch/xref.py` (tier `xref`) reads only declared products. On a product's first read it takes `history_days` (100)
  of daily candles, then a week. 100 days back from 2026-12-05 is 2026-08-27, which is before 2026-10-13.
- PLUME-USD is listed. `GET api.exchange.coinbase.com/products/PLUME-USD`, read 2026-12-04: `status: online`.
- **Same token.** Coinbase's daily OPEN against CoinGecko's `price_usd` on the Plume dump, 106 days, 2026-08-20..12-03:
  median gap 0.09%, worst 0.61%, no day over the row's 2% tolerance. On 2026-10-13: 0.02114 against 0.0211164
  (+0.11%).
- **Checked against the comparison itself.** `credibility._price_at_use` on the dump's rows plus those candles, as-of
  2026-10-13. On-chain: none (the hole above). Coinbase: ours 0.0211164 against 0.02114 on 2026-10-13 00:00 UTC.
- With the product declared, `@price` resolves to `in_price` (Coinbase) before `in_price_onchain`. The FDV row's price
  input becomes `in_price` too. The on-chain row stays, as information.

**Wired.** `config.CREDIBILITY_XREF["coinbase_product"]["Plume"] = "PLUME-USD"`, in the ROUND 42f block.
`price_usd_coinbase` already lists Plume in `only_projects`. Plume is not frozen. A third build of all 31 projects
(float change + this config) moved 0 cells on any project against the float-only build (section 5). The dump holds
no Coinbase rows yet, so nothing on the built file changes until the re-dump.

**Laptop block:** `docs/r42f_laptop_block.md`. It runs the store-lock check, one Plume run with `--wait 60` (the xref
tier stores the 100 days), a read-only check of the rows and the 2026-10-12/13 gaps, then the Plume re-dump
(`dump_fixture.py` + `exempt_dump.py`), commit with the two footer lines, and push.

## 4. Files

- `free_float.py`: the narrow rule (item 2).
- `config.py`: one block at the end, "ROUND 42f — LANE FF". It holds Plume's Coinbase product (item 4) and OriginTrail's
  5 declared moves (`declare_later_move`, "2026-12-04").
- `docs/r42f_lane_ff.md`, `docs/r42f_laptop_block.md`.
- No test, fixture, baseline, guard baseline or allowlist change. No pin needed a change (section 5).

## 5. Checks

- **Three builds of all 31 projects** (`project_freeze._build` + `pf.cells`):
  - d8decba against the float change: 21 cells moved, Plume 16 and OriginTrail 5 (section 1).
  - The float change against the float change + Plume's Coinbase config: 0 cells moved on any project.
- **Freeze.** Against the committed baselines with `config.FROZEN_MOVES` (`project_freeze.undeclared`), all 19 frozen
  projects read 0 undeclared on d8decba, on the float change and on the float change + config.
- **Tests.** `tests/test_r20_float.py` (including
  `test_the_series_holds_what_the_tabs_show_and_its_components_add_up`), `test_pr1_status.py`, `test_pr1d_fdv.py` and
  `test_r21_runfix.py`: 55 passed. `test_round_g8::test_0_measuring_point_guard_on_the_fixture_store`: passed.
- `ruff check --select F,E9 free_float.py`: clean.
- **Not run:** the full gate.
