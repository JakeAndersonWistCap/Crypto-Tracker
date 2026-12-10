# R45g lane CG: the bad CoinGecko days of January to March 2026 (2026-12-10)

Worktree branch from `claude/post-freeze` at 19a357a. Not pushed. Item 1 of Jake's fourth message of 2026-12-10.

**Deadline: CoinGecko's free tier serves 365 days. 2026-01-10 leaves it on 2027-01-10.** Jake's laptop block must run
before then. The script and the block print this line every time.

No call to CoinGecko was made from this container. No figure lane SEAM read from CoinGecko is used here. The bad days
are chosen from stored rows only, on a read-only copy of the dump store (as-of 2026-10-13 plus the append fixtures).

## 1. The bad days, from stored rows only

### 1.1 The rule

A (project, day) is bad when all of these hold:

- the day lies in 2026-01-01..2026-03-31;
- the stored CoinGecko `price_usd` (source `coingecko`) is more than 2% from the stored `price_usd_llama` (DefiLlama)
  of the same day;
- the project has at least 10 such days in that window;
- it is not one of Pendle's three timestamp days, 2026-01-19, 2026-02-23 and 2026-02-28. Those are left out by name.

Why 2% and not 10%: lane SEAM counted days more than 2% off. At 10% the rule finds only 172 of the rule projects'
312 days. Chainlink's error is mostly 2% to 10%, and Maple's never passes 6.4%.

Why at least 10 days: the CoinGecko error is sustained over weeks. A one-day gap is a timestamp difference. At 2% the
window holds such single days for Near (4: 01-19, 02-06, 02-07, 02-23) and for Ethereum, Hyperliquid and Sky (02-23
each). Lane SEAM found these projects clean against CoinGecko. The smallest project the rule keeps has 29 days.

The fetch date was not used. On the dumps the bad rows carry `fetched_at` 2026-09-11 only for GEODNET, Plume and
Aethir. The others carry 2026-10-12, because the 2026-10-12 read stored the same values again with a new read time.

The flat implied supply signature was checked, not used. On a bad day the stored implied supply (market cap ÷ price)
should equal the last good day's, because CoinGecko moved price and market cap together. Within 1%, it does on all
selected days of Aerodrome (72), Chainlink (72) and Maple (29), and on 45 of GEODNET's 47. It does on 12 of Pendle's 25
and 32 of Plume's 70, whose CoinGecko supply moves on its own. So it confirms the error is in the price. It cannot pick
the days.

### 1.2 Against lane SEAM's counts

| Project | Lane SEAM | This rule | Difference |
| --- | --- | --- | --- |
| Aerodrome | 72, 01-10..03-27 | 72, 01-10..03-27 | none |
| Chainlink | 72, 01-10..03-27 | 72, 01-10..03-27 | none |
| Plume | 70, 01-10..03-27 | 70, 01-10..03-27 | none |
| Pendle | 25, 01-10..02-08 | 25, 01-10..02-08 | none |
| GEODNET | 47, 02-04..03-27 | 47, 02-05..03-27 | same count, not the same days: SEAM's span starts 02-04, this rule's 02-05, so at least one day differs each way |
| Maple | 26, 02-16..03-27 | 29, 02-13..03-27 | 3 more days; Maple's gaps are 2% to 6%, near the line on both comparisons |
| Aethir | 72 | 0 | no stored DefiLlama price in the window |
| Uniswap | 63 | 0 | no stored DefiLlama price in the window |
| Morpho | 45 | 0 | no stored DefiLlama price in the window |
| Fluid | 42 | 0 | no stored DefiLlama price in the window |
| Ether.fi | 20 | 0 | no stored DefiLlama price in the window |
| World Mobile | 17 | 0 | no stored DefiLlama price in the window |
| Ethereum | 2, 04-04..04-06 | 0 | outside January to March, and 2 days is not sustained |
| All | 573 | 315 | 258 days the rule cannot see |

### 1.3 What the rule cannot see

DefiLlama prices are stored for only ten projects across January to March: Aerodrome, Chainlink, Ethereum, GEODNET,
Hyperliquid, Maple, Near, Pendle, Plume and Sky. Aethir, Ether.fi, Fluid, Morpho and Uniswap hold DefiLlama prices
only from 2026-09-05. Aave, OriginTrail, Pyth, Solana and World Mobile hold none.

So six of lane SEAM's twelve projects, 259 days, cannot be chosen from stored rows. The script lists them as "not
judged" and touches nothing of theirs. **For Jake, a decision.** Two ways to reach them, neither built:

1. On the laptop, choose their days by comparing the stored CoinGecko price with the fresh re-read (CoinGecko's
   corrected history), more than 2%, in the same window. That is a read Jake's machine may make.
2. Leave them. Their frozen cells keep the bad prices (section 4.2 lists which cells).

## 2. The script: `coingecko_reread.py`

- Dry run by default. `--write` writes. `--restore <csv>` writes an export back.
- Takes the store lock first in every mode: `storelock.hold` (logs/store.lock), then `runlock.RunLock`, as
  `archive_backfill.py` does. A live holder prints one `STORE LOCKED` line and exits 76. `--wait N` waits N minutes.
- Chooses the bad days by the rule of section 1.1, from the store it writes to.
- Re-reads through `fetch.coingecko.CoinGecko.market_chart`, the history read the daily run and the catch-up use, with
  `COINGECKO_API_KEY` from `.env` and the adapter's own pacing. One call per project. Aerodrome's days are read from
  `aerodrome-finance`, the listing they were stored from (config `coingecko_id_handover`: `aero` only from 2026-10-22).
- Overwrites only `price_usd`, `market_cap_usd` (source `coingecko`) and `circulating_supply_implied` (source
  `coingecko:mcap/price`), formed by `market_chart` itself as market cap ÷ price. A day is written only when the
  re-read serves all three. A row whose re-read equals the stored value is left alone.
- Refuses a day older than CoinGecko's 365-day limit (`FREE_MAX_DAYS`). Never carries a value from another day. A day
  the re-read does not serve keeps its stored rows and is listed as `NOT SERVED`.
- Before any write, exports every row it will overwrite to `logs/coingecko_reread_<stamp>_export.csv` (project, metric,
  date, value, source, tier, fetched_at). Writes in one transaction with a new `fetched_at`. Reads every row back and
  prints before and after. Writes `logs/coingecko_reread_<stamp>_overwritten.json`, every overwritten row with old and
  new values.
- Prints one `SUMMARY` line per project, and `STILL OFF` for a re-read day still more than 2% from DefiLlama.
- Not touched: `volume_usd`, and the `circulating_supply` rows the catch-up formed from market cap ÷ price. Jake's
  message names price, market cap and implied supply only.

### 2.1 The dry run here, on a copy of the dump store, CoinGecko stubbed

The stub served the stored values back. `requests.Session.request` was replaced by a refusal, so no network call
was possible. Output, shortened where marked:

```
DEADLINE: CoinGecko's free tier serves 365 days of history. 2026-01-10 leaves it on 2027-01-10. Run the write before then.
THE RULE: stored CoinGecko price_usd more than 2% from stored price_usd_llama on the same day, 2026-01-01..2026-03-31, at least 10 such days per project; Pendle's three timestamp days excluded by name
  not selected: Ethereum 2026-02-23 (-3.63%): fewer than 10 such days in the window: not a sustained error
  not selected: Hyperliquid 2026-02-23 (-3.07%): fewer than 10 such days in the window: not a sustained error
  not selected: Near 2026-01-19 (-3.74%): fewer than 10 such days in the window: not a sustained error
  not selected: Near 2026-02-06 (+8.45%): fewer than 10 such days in the window: not a sustained error
  not selected: Near 2026-02-07 (+7.33%): fewer than 10 such days in the window: not a sustained error
  not selected: Near 2026-02-23 (-3.54%): fewer than 10 such days in the window: not a sustained error
  not selected: Pendle 2026-01-19 (-2.49%): excluded by name: a timestamp difference between the two sources, not a CoinGecko error (docs/r45f_lane_seam.md 1.3)
  not selected: Pendle 2026-02-23 (-5.83%): excluded by name: ...
  not selected: Pendle 2026-02-28 (+5.16%): excluded by name: ...
  not selected: Sky 2026-02-23 (-3.14%): fewer than 10 such days in the window: not a sustained error
  not judged: Aave: no stored DefiLlama price in the window, so the rule cannot select a day; nothing of it is touched
  (the same line for Aethir, Ether.fi, Fluid, Morpho, OriginTrail, Pyth, Solana, Uniswap, World Mobile)
  Aerodrome: market_chart of aerodrome-finance for 72 day(s) 2026-01-10..2026-03-27
  (one such line per project; then STILL OFF lines: the stub served the stored, bad values back)
SUMMARY Aerodrome: 72 bad day(s) 2026-01-10..2026-03-27; 0 day(s) would be overwritten (0 rows); 72 unchanged; 0 not served; 0 refused (older than 365 days); 72 re-read day(s) still more than 2% from DefiLlama
SUMMARY Chainlink: 72 bad day(s) 2026-01-10..2026-03-27; 0 day(s) would be overwritten (0 rows); 72 unchanged; ...
SUMMARY GEODNET: 47 bad day(s) 2026-02-05..2026-03-27; 0 day(s) would be overwritten (0 rows); 47 unchanged; ...
SUMMARY Maple: 29 bad day(s) 2026-02-13..2026-03-27; 0 day(s) would be overwritten (0 rows); 29 unchanged; ...
SUMMARY Pendle: 25 bad day(s) 2026-01-10..2026-02-08; 0 day(s) would be overwritten (0 rows); 25 unchanged; ...
SUMMARY Plume: 70 bad day(s) 2026-01-10..2026-03-27; 0 day(s) would be overwritten (0 rows); 70 unchanged; ...
DRY RUN: 0 row(s) would be overwritten; nothing written. Add --write to write.
STUB CALLS (cid, project, days): [('aerodrome-finance', 'Aerodrome', 335), ('chainlink', 'Chainlink', 335), ('geodnet', 'GEODNET', 309), ('syrup', 'Maple', 301), ('pendle', 'Pendle', 335), ('plume', 'Plume', 335)]
```

The write path was also run on that copy only, with a stub serving half the stored price and market cap. It exported
630 rows, overwrote them, and read all 630 back OK. `--restore` of the export then gave a store identical to the
original, row for row (219,868 rows). A held lock gave the `STORE LOCKED` line and nothing ran. The copy and its logs
stay in the scratch folder. Nothing of it is in the repo.

## 3. The check for next time: `cg_vs_llama`

Jake: "any stored CoinGecko history day more than 10% from DefiLlama on the same day goes to the review queue."

- `fetch.validate.check_cg_vs_llama`, called in `fetch.fetch_all` beside `check_level_breaks` and `check_flat_series`.
  Like them it reads the store's whole history plus the run's rows, on every live run.
- One review row per (project, day): metric `price_usd`, reason `cg_vs_llama`, action `stored_flagged`, the CoinGecko
  price as value, DefiLlama's as prior value, both sources named. `config.CG_VS_LLAMA_TOL` = 0.10.
- `reader_words.REVIEW_REASON_WORDS["cg_vs_llama"]` gives the hover words.
- On Jake's store a row on `price_usd` marks the project's price status `review` until the day is fixed, as any open
  review row does.

**Which days it can cover.** Only days where both prices are stored. DefiLlama prices have not been read daily since
R21 (2026-11-25), so no day after the last stored DefiLlama row is covered. On the dumps: Aerodrome, Chainlink,
Ethereum, GEODNET, Maple, Near and Pendle from 2025-09-12, Hyperliquid and Sky from 2025-07-15, Plume from 2025-11-02,
to the dump's last day. Aethir, Ether.fi, Fluid, Morpho and Uniswap 2026-09-05..2026-10-12 only. Aave, OriginTrail,
Pyth, Solana and World Mobile not at all.

**On the dump store it finds 172 days:** Aerodrome 52, Chainlink 17, GEODNET 8, Pendle 25 and Plume 70. Pendle's three
timestamp days are under 10% and raise nothing.

**Frozen moves from the check: none.** A build of the dumps never runs `fetch_all`. Its review rows are each dump's own
latest run's, reloaded as dumped (`tests/real_dump.latest_run_review`). So the check adds no review row there and no
frozen cell moves. `project_freeze.py --compare all` confirms it (section 6).

## 4. Frozen moves from the overwrite: two steps

The corrected values exist only after Jake's run. They cannot be declared from here.

1. **Jake's block** writes `logs/coingecko_reread_<stamp>_overwritten.json`: every overwritten row with old and new
   value, source and `fetched_at`.
2. **A follow-up lane** turns that file into `fixtures/r45g_cg_reread.json`, an append file whose project sections carry
   `"dump"` (the dump it is cut to) and `"overwrites"`. The dump build then reproduces the overwrite. That lane declares
   every frozen move with before and after, and they wait on Jake's yes.

### 4.1 The loader, built now

- `tests/real_dump.with_appends` takes a section's `"overwrites"`: rows `{date, metric, value, source, tier,
  fetched_at, was: {value, source}}`. Each replaces the one dump row it names and nothing else.
- Each is refused unless config declares the overwrite (`FIXTURE_APPEND_REPLACES[(project, metric)]` with
  `"overwrite": True`, why, decided and date), the day lies in the dump's range, the dump holds that row, and its value
  and source are the row's `was`. A file cut to another state of the store is refused, never half-applied.
- `config._wire_r45g_cg_reread` names the file for every project it holds and declares its overwrites. The file is
  absent, so today it wires nothing.
- Tried end to end in scratch (section 4.2): it applied 72, 77, 72, 77, 77, 47, 29, 77, 25, 70, 77 and 77 days of
  three rows each, and refused a wrong `was` value and an undeclared metric.

### 4.2 The frozen cells the overwrite will move

Found by one build with a scratch fixture of synthetic values in place: price and market cap halved, implied supply
times 0.9, on the bad days. The values are not data and are not shown. The file was removed after the build. The
build only shows which cells read those days. The real changes are smaller, so a listed cell may in the end not move.
A cell not listed should not move, since the probe's change was far larger than the real one.

Projects the rule covers (their days of section 1.2), 44 cells:

- **Aerodrome (8):** Master trends of price, market cap, FDV, fees ÷ FDV, and fees − issuance at each day's price; CP
  trend of subsidy cover; reader A3 "To holders ÷ new supply" −2 and −3 qtrs.
- **Chainlink (11):** Master trends of price, market cap, FDV and fees ÷ FDV; A2 trend of revenue ÷ emissions value; CP
  trends hvy and nhy; reader A2 "Revenue ÷ emissions (x)" −2 and −3 qtrs; reader A3 "To holders ÷ new supply" −2 and
  −3 qtrs.
- **GEODNET (11):** A2 trend of revenue ÷ emissions value; A3 "Buyback % supply at Q2 (−6m)"; A3 trends of implied
  buyback % and revenue ÷ new supply; CP trends hvy and subsidy cover; Master trends of actual buyback Q0 and buyback of
  supply; reader A2 "Revenue ÷ emissions (x)" −2 qtrs; reader A3 "Implied buyback %, 6 months ago" and "To holders ÷
  new supply" −2 qtrs.
- **Maple (2):** A3 "Buyback % supply at Q2 (−6m)"; reader A3 "Implied buyback %, 6 months ago".
- **Pendle (10):** A3 "Buyback % supply at Q2 (−6m)" and "at Q3 (−9m)"; A3 trend of implied buyback %; Master trends of
  buyback of supply, price, market cap, FDV and fees ÷ FDV; reader A3 "Implied buyback %, 6 months ago" and "9 months
  ago".
- **Plume (2):** Master "Fees Δ6m"; A3 "Revenue Δ6m" (Plume's fees and revenue are priced from tokens).

Projects only Jake's decision of section 1.3 would reach (every day 2026-01-10..03-27 tried), 25 cells:

- **Aethir (5):** Master trends of price and market cap; A2 trend of revenue ÷ emissions value; reader A2 "Revenue ÷
  emissions (x)" −2 and −3 qtrs.
- **Ether.fi (3):** Master trends of price, market cap and FDV.
- **Fluid (4):** Master trends of price, market cap, FDV and fees ÷ FDV.
- **Morpho (4):** Master trends of price, market cap, FDV and fees ÷ FDV.
- **Uniswap (7):** Master trends of price, market cap, FDV and fees ÷ FDV; CP trend nhy; reader A3 "To holders ÷ new
  supply" −2 and −3 qtrs.
- **World Mobile (2):** Master "Fees Δ6m"; Master trend of fees Q0.

No other frozen project moved: Aave, Ethereum, Hyperliquid, Near, OriginTrail, Pyth, Sky and Solana read 0.

Why these cells: the as-of is 2026-10-13, so Q-2 is about 2026-01-16..04-15 and Q-3 about 2025-10-18..01-15. The
trend cells read the quarterly trajectory, which holds Q-2 and Q-3. The "6 months ago" and "9 months ago" cells read
their day, 2026-04 and 2026-01. The Δ6m cells compare with a quarter that holds the bad days. Spot price, market cap
and every Q0 or Q-1 headline does not read them, and did not move.

## 5. The laptop block

`docs/r45g_laptop_block_cg.md`: one PowerShell 5.1 block. S0 store.lock check; R1 the selected days per project,
read-only; D1 the dry run with `--wait 60`, stopping on `STORE LOCKED` or a failed read; W1 a second lock check, then
`--write --wait 60`, stopping on `STORE LOCKED`; R2 an independent read-back of every overwritten row against the
record; then the export file's path and the undo command. Python is in here-strings. The deadline is the first line.

## 6. Checks

Run once at the end, after the scratch fixture was removed (fixtures/r45g_cg_reread.json is absent):

- `python project_freeze.py --compare all`: 20 projects, 0 undeclared moves.
- `python measuring_guard.py --compare tests/fixtures/guard_baseline.json`: 0 violations.
- `python -m pytest -q tests/test_r44_aero_float.py tests/test_r44_origintrail_pca.py tests/test_r42_origintrail_stake.py`:
  31 passed.

No new tests, as the round rules say. Two builds were made: the probe of section 4.2 and the compare above.
