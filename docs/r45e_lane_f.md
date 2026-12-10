# R45e lane F: stale feeds (item 1), Plume's vault fees (item 7) and the cadence laptop block (2026-12-10)

## What this was measured on

The container holds only the committed dumps (as-of 2026-10-13) and the append fixtures. It cannot see Jake's store or his logs.

Every cause below was read from the fetch code, config, the budget logic and the sources themselves. Live reads used the public endpoints the repo already uses, with the User-Agent `token-metrics-check/1.0`. robots.txt was checked where a page was read. No billed BigQuery read, no Dune read and no World Mobile stats API call was made.

Where only the store or the logs can confirm a cause, the laptop block in `docs/r45e_laptop_block_f.md` prints it. Every step of it only reads.

## 1. Item 1: the stale series

| Series | Last day held (Jake) | Cause | By design or feed | Fix |
|---|---|---|---|---|
| Aerodrome `aero_leaf_*_elysium` | 11-26 | Elysium's log span was 5,000 blocks. Elysium now makes 0.115 s blocks, so one epoch was 1,052 log calls, more than the leaf tier's whole 540 s. Elysium is read last, so on the Thursday every chain is due it is cut by the budget. | Feed | Span raised to 1,000,000 blocks. Commit c8a6bd9. |
| Aerodrome `voter_rewards_onchain_*` (Base) | 11-26 | Base is not in the leaf tier. Its epoch tier has its own 200 s. Since Base's 0.2 s blocks an epoch's fee scan is about 2,000 log calls, so a closed epoch takes several daily slices and lands days after it closes. | Feed | The epoch tier now pre-scans the epoch in progress with the budget it does not use. Commit 3a51ba2. |
| Aerodrome `s13_*` | 11-26 | Formed per on-chain epoch from Base and every leaf chain. They wait for both rows above. | Follows the two rows above | None of its own. |
| Near `near_rpc:lockups` | 11-19 | The read needs about 5 hours at Jake's pace and gets 60 minutes a day as the daily fallback. A pin lived 48 hours, so each new pin threw the earlier slices away. | Feed | A pin past what the live nodes keep continues at the same block on the archival nodes, for up to 7 days. Commit 32b4375. |
| Near BigQuery series | 12-01 | The scope bug, fixed in R45c. | Fixed in R45c | Nothing more here. |
| Maple `locked_tokens` (chain:ethereum:stsyrup) | 10-07 | Staking ended under MIP-019. On 2026-10-07 Jake declared `locked_tokens` not applicable, and the same stSYRUP read now stores `stsyrup_legacy_tokens`. | By design | None. |
| Maple `issuer_mint_tokens` | 10-09 | It is the declared mint list `ISSUER_MINTS["Maple"]`, not a fetch. The last mint was 2026-10-09. | By design | None. |
| `price_usd_llama`, `price_usd_llama_at` | 11-24, 11-25 | Retired on 2026-11-25 (R21): Jake took coins.llama.fi out of the price cross-check. The stored rows stay, because price_usd's older leg reads them. | By design | None. |
| Aethir weekly page series | 11-29, 11-30 | Each is the latest finished week. No newer week is published. | By design | None. |

### 1.1 Aerodrome: was Base cut by the leaf tier's budget?

No. Base is not one of the leaf chains. `fetch/aero_leaf.py` reads the seven other chains (`config.AERO_LEAF_CHAINS`). Base's epochs are read by the `aero_v3_epoch` tier (`fetch/aero_v3.py`), which has its own 240 s tier budget and stops itself at 200 s. The dispatcher runs every tier at once, each under its own budget, so the leaf tier's 540 s cannot take time from Base.

Both readers were cut, each by its own budget.

**The epoch that is missing.** Each epoch runs Thursday 00:00 UTC to the next Thursday and is dated its start. The epoch dated 12-03 closed at 2026-12-10 00:00 UTC, the morning of Jake's build. So one epoch is missing on Base and on Elysium, the one dated 12-03. The epoch dated 12-10 is still in progress.

**Elysium, measured 2026-12-10.**

- Block times read from each chain's own headers: Elysium 0.115 s, Robinhood 0.11 s, Arbitrum 0.272 s, Arc 0.5 s, Ink 1.0 s, Optimism 2.0 s, Ethereum 12.0 s.
- Log calls one epoch needs at the configured spans: Elysium 1,052, Ink 68, and 3 to 7 on the others.
- At about half a second a call, Elysium alone needed more than the tier's 540 s. It is the last chain in the read order, so it starts only after the six others.
- `rpc.elysium.kinetiq.xyz` serves a topic-only `eth_getLogs` of 5,300,000 blocks in 0.7 s. One 1,000,000-block call returned the same 194 logs as ten 100,000-block calls.
- With the span at 1,000,000, Elysium's 12-03 epoch read in 21 s: fees $30,743.56 from 514 fee logs, 1 token unpriced.
- All seven chains' 12-03 epoch then read in 307 s, inside the 540 s. Values read: Ethereum $208,965.66, Optimism $27,372.70 + $2,729.69 incentives, Arbitrum $29,821.41, Ink $8,376.30, Robinhood $201,616.74, Arc $9,518.97, Elysium $30,743.56.
- These values were read here, not stored. Jake's next run stores them.

The tier's budget is unchanged. The halving of a refused or capped span is unchanged.

**Base, measured 2026-12-10.**

- Base makes 0.2 s blocks, so one epoch is 3,024,000 blocks.
- `base-rpc.publicnode.com` allows 10 addresses and 50,000 blocks a log call. So 321 managers are 33 groups of 61 calls each, about 2,000 calls an epoch.
- One group of 10 managers over the 12-03 epoch took 61 calls and 14.2 s on publicnode. So one epoch is about 470 s of scanning, more than two daily 200 s slices, before any throttling.
- Lane AE (R42c) measured Jake's laptop at about 54 calls in a 240 s tier. On that pace an epoch takes many daily runs.
- The tier already resumes a cut scan from its saved streams. So the epoch is not lost. It lands some days after it closes.
- Between landing and the next close, the tier read nothing at all: "every epoch is stored, NO chain read".
- publicnode refuses blocks older than about 30 days without a token, and mainnet.base.org answers HTTP 429 to most log calls. So from the container the whole reader cannot run from a cold cache. Jake's laptop has a warm cache and his keyed endpoint first.

**The Base fix (commit 3a51ba2).**

- After every due epoch is done, the tier spends what is left of its 200 s scanning the epoch in progress, up to one hour before now (`PRESCAN_LAG_S`).
- The scan goes into the same saved streams the closed epoch reads. So on the Thursday it closes, only its last hours remain.
- Nothing is stored before an epoch is complete. No value is carried and nothing is estimated.
- The 10-manager groups are now cut in creation order, not sorted by address. A manager created later only joins the last group. So the groups of an epoch scanned while in progress are the groups it is read with once closed. Only the last, partial group can differ and restart.
- One cost: the 12-03 epoch's saved streams on Jake's laptop are keyed to the old sorted groups. Its scan starts again from its first block once. From the 12-10 epoch on, the work is spread over the week.
- Budgets are unchanged: 240 s tier, 200 s self-stop.

Two test pins in `tests/test_r8_aero_reads.py` stated the old behaviour (no log read once every epoch is stored, and the factory scan ending at the newest due epoch). They are repinned, with the old asserts in comments. 169 Aerodrome tests pass.

### 1.2 Near: the weekly lockups step that never finishes

The speed-lane item is the R38b finding (`docs/r38_stale_sources.md`): "a pin is resumed for only 48 h, so each new pin discards the progress and the fallback never finishes."

How the read is run:

- A Sunday task reads every live lockup at one pinned block. It stores nothing until every lockup is read, so a partial total is never stored.
- If the last stored read is 8 or more days old, the daily run's step 2b continues the read for up to 60 minutes.
- At Jake's measured pace (362 lockups in 54 minutes) the 1,963 lockups take about 5 hours. That is about six daily slices.
- The pin was kept only 48 hours (`NEAR_LOCKUP_PIN_MAX_H`). So after two slices a new pin started from nothing.
- Checked on 2026-12-10: `rpc.mainnet.fastnear.com` no longer served block 228,000,000, 2.8 days old (UNKNOWN_BLOCK). `archival-rpc.mainnet.fastnear.com` served blocks 11 days old, keyless.

**The fix (commit 32b4375).** A pin the live nodes no longer serve continues at the same block on the archival endpoints. Those are the endpoints `near_lockups_at_block` already reads (`fetch.archive.near_archival_endpoints`). The pin lasts up to 7 days (`NEAR_LOCKUP_PIN_ARCHIVAL_MAX_H`), the weekly cadence. The block, the questions and the figures are unchanged. Only the endpoint changes.

Tested live: a pin 66 hours old at block 228,000,000 resumed on the archival nodes. It read 12 lockups there in 12 s with no failure.

One test pin in `tests/test_round_d2.py` stated the 48-hour end. It is repinned, with the old assert in a comment.

**Not confirmed from here.**

- Why Jake's pace is about seven times slower than here: 16 lockups read in 19 s here, 46 calls and none throttled. F3 of the laptop block prints the pin and the lockup logs.
- Why the Sunday tasks of 11-22, 11-29 and 12-06 stored nothing. The task needs Jake logged on. It does not start while the daily run holds the store. If the Sunday task now gets a few hours, the read finishes within the week.
- Not changed: the 6-hour `LOCK_MAX_H`. Jake set the 6-hour caps.

### 1.3 Maple: by design

**`locked_tokens` (chain:ethereum:stsyrup).** Staking ended under MIP-019. On 2026-10-07 Jake declared `locked_tokens` not applicable: `PROJECT_BY_NAME["Maple"]["not_applicable"]`. The stSYRUP contract read now stores the same balance as `stsyrup_legacy_tokens` (`metric_override`). Read on chain on 2026-12-10: SYRUP.balanceOf(stSYRUP) = 143,572,425.95.

**`issuer_mint_tokens`.** It is not a reader. It is the declared event list `ISSUER_MINTS["Maple"]`, and its last event is the 2026-10-09 mint of 23,197,507.49.

Read on chain on 2026-12-10, at Ethereum block 26,599,974:

- `RecapitalizationModule.currentIssuanceRate()` = 0.
- SYRUP `totalSupply()` = 1,267,875,000.00, unchanged since 2026-10-10 (config's R42 lane UM read of 12-03).
- So no SYRUP has been minted since 10-09. An event-driven series that writes only on a mint is current.

### 1.4 DefiLlama price cross-check: retired

`fetch/xref.py` stopped reading coins.llama.fi on 2026-11-25 (R21). Jake: "coins.llama.fi: remove it from the price cross-check; it asks for 50-minute waits." The second price source is now the on-chain pool (tier `xref_onchain`) or Coinbase.

The last 00:00 point stored was 11-24. The last at-the-instant point was 11-25.

The stored rows stay because `build_workbook._price_history_views` reads them as price_usd's older leg. Nothing else to do. In `config.SERIES_CADENCE` both are "retired 2026-11-25", so they are never flagged.

### 1.5 Aethir: no newer week is published

Read keyless on 2026-12-10 13:05 UTC. `dashboard.aethir.com/robots.txt` is a 404, so nothing is disallowed.

| Page array | Weeks start on | Latest week served | Stored as |
|---|---|---|---|
| demand-metric `weeklyNetworkRevenue` | Monday | 30/11 (11-30 to 12-06): $181,911.64 | `customer_revenue_usd` 11-30 |
| supply-metric `weeklyData` | Sunday | 29/11 (11-29 to 12-05): reward 18,364,931.51, service 158,864,913.98 | `compute_rewards_tokens`, `compute_service_fee_tokens` 11-29 |
| demand-metric `weeklyComputeHoursDelivered` | Monday | 23/11: 22,357,920.55 | `compute_hours_weekly` 11-23 |
| demand-metric `monthlyNetworkRevenue` | month | November 2026: $3,055,626.81 | `customer_revenue_monthly_usd` |

The week starting 12-07 finishes on 12-13 and the week starting 12-06 on 12-12. Neither is published yet, and the reader stores finished weeks only. So both series are current.

**One figure to watch, not a feed fault.** The week of 11-30 reads $181,912. The four weeks before it read $648,951 to $793,149. The page also serves no compute hours for that week yet.

This is the page's own figure. The reader stores what is served and replaces it on the next read. So if Aethir revises the week, the store follows.

On the dumps (to 10-13) the page served only finished weeks, so whether this week is partial cannot be told from here. F4 of the laptop block prints the stored figure.

## 2. Item 7: Plume's S13 revenue and the vault fees (report only; nothing changed)

**Does the S13 line include vault fees?** No.

- **The fees rule.** Jake, 2026-12-04: "a project's fees are all the fees its businesses collect." It is in config.py, ROUND 42c LANE FR, which names Plume's build as the template.
- **FEES** (`fees_total_usd`) is gas plus the vault yield to depositors: DefiLlama `plume-vaults` dailyFees (config.py ROUND 42b LANE PL). That series is the yield that reached depositors' share price after the vaults' own fees. Source: DefiLlama dimension-adapters `fees/nest-credit.ts`, read in R42b.
- **REVENUE** (`revenue_usd`) is the chain's gas alone. That is the $27.5k a year Jake read.
- **The vaults' own fees are not in FEES or REVENUE.** Those are the management, performance and redemption fees. They are left out because no Plume source says who receives them. This is `docs/r19_plume_brief.md` decision 1, option A, held open as a question to Plume.
- DefiLlama's `plume-vaults` dailyRevenue reads 0. Its adapter reads the standard BoringVault accountant's `platformFee` slot. On chain that slot is 0 (see below). The Nest accountants hold the fees.

**What the vaults charge.** Read on chain on 2026-12-10 from each vault's Nest accountant on Plume (rpc.plume.org): `getAccountantState()` and `getPerformanceFeeConfig()`, rates in parts per million. Deposits are from Plume's vault API `api.nest.credit/v1/vaults` (`tvl`, read 2026-12-10).

| Vault | Nest accountant (Plume) | Deposits | Management fee a year | Performance fee | Payout address |
|---|---|---|---|---|---|
| nOPAL (BlackOpal) | 0x2afa49257c960db6d9d7114eeb085c2db1ccd98e | $165.7M | 0.50% (5,000) | 5% above an 8% hurdle (50,000 / 80,000) | 0x36192f0703b8c0829bda63925161da8342f1b8e4 |
| FACTOR | 0x4ed68489b01f48fc80de153d24365a4e5bfcd484 | $14.0M | 0 | 0 | 0xaf200ebb8bbe718899d99cdbe9d58a2249797901 |
| nALPHA | 0xfbf12ad3a117379ec8d9ef449e6b7827337dff1a | $11.6M | 0.50% (5,000) | 0, with an 8% hurdle set (0 / 80,000) | 0x88bc848039d521403cc2b10850cecc1c40c9c253 |
| nPRIME | 0x463741ce278321e6f9f6d4508421a5fe7a3a7018 | $9.2M | 0.20% (2,000) | 0 | 0xd7f8d99bbe14e745410233511781977d315a5807 |

- Redemption fees, from Plume's API `/vaults/{slug}/redemption-fees` as read in `docs/r19_plume_brief.md` on 2026-11-23: nOPAL 0.015% standard and 0.15% instant; FACTOR 0.5% or 1.5% standard and 2.0% instant; nALPHA and nPRIME 0.15% instant. The rates were not re-read on chain here.
- No deposit fee: `depositFee` is empty for every vault in `api.nest.credit/v1/vaults/fees`.
- nOPAL's standard BoringVault accountant 0x2ed2f77a961fc92f73d1087786099c39c894ed1d reads `platformFee` 0 in `accountantState()`, with payout 0x1d73129a…7715 and nothing owed. That is the slot DefiLlama's adapter reads.

**How much.** Source: Plume's own vault API `api.nest.credit/v1/vaults/fees`, read 2026-12-10. The API's robots.txt is a 404. The figures are USD, summed over the 22 vaults it lists.

| Type | 30 days to 12-09 | 90 days to 12-09 |
|---|---|---|
| Management | $60,377 | $173,895 |
| Performance | $10,313 | $37,833 |
| Redemption | $12,910 | $56,288 |
| Instant redemption | $4,654 | $9,432 |
| Deposit | $0 | $0 |
| **Accrued** | **$88,254** | **$277,448** |
| Claimed (paid out) | $63,531 | $196,380 |

- By vault, 90 days: nOPAL $194,000 (70%), FACTOR $41,437, nALPHA $17,191, nest-reah2 $13,012, nPRIME $6,084, the rest under $5,000 each.
- The API's 365-day management total is not usable. It holds one row of 28,345,500 for nest-treasury-vault on 2026-06-12, which is far out of line with every other row.
- As arithmetic only, if all of the 90-day accrued fees were Plume's, they would be about 41 times the 90-day gas. Whose they are is the open question.

**Who receives them.**

- Each accountant pays its own payout address, listed above.
- All four payout addresses are plain wallets (no contract code) on Plume and on Ethereum, read 2026-12-10.
- explorer.plume.org gives 0x36192f07…b8e4 no name and no public tag, read 2026-12-10.
- No Plume source names the owners: `docs/r19_plume_brief.md` section b, and the docs pages app.plume.org/docs, architecture and redemptions.
- Whether the fee goes to Plume, the asset manager or a distribution partner is not established. It is question 1 to Plume in that brief.

**Where to read it on chain.**

- **Rates and the amount owed now.** `getAccountantState()` on each Nest accountant returns, in order: payout address, fees owed in the base asset, shares at the last update, exchange rate, upper and lower bounds, last update time, paused, minimum update delay, management fee (ppm), high-water mark. Performance fee and hurdle come from `getPerformanceFeeConfig()`. nOPAL owed 21,351.86 USDC at the read. The base asset is 0x222365ef19f7947e5484218551b56bb3965aa7af, symbol USDC, 6 decimals.
- **Each claim.** `FeesClaimed(address indexed feeAsset, uint256 amount)` on the accountant. topic0 is 0x9493e5bbe4e8e0ac67284469a2d677403d0378a85a59e341d3abc433d0d9a209. Over the 35 days to 2026-12-10 nOPAL's accountant emitted one: 58,137.28 USDC.
- **The transfer.** The same amount moves as an ERC-20 Transfer from the vault 0x119dd7daff816f29d7ee47596ae5e4bdc4299165 to the payout wallet.
- **Rate updates.** `ExchangeRateUpdated(uint96,uint96,uint64)`, topic0 0xa95bc6aba40bbc4d95fc35f118c4cd8b53fc5d5b89ed264002af03503a7a9439, on each rate update (43 for nOPAL in the 35 days).
- Each vault's Nest accountant is a hub on Plume with spokes on the other chains. `api.nest.credit/v1/vaults` lists, per chain, the start block and whether that chain's accountant is the hub or a spoke. The claims read here are Plume's hub only.

So a vault-fee leg is readable on chain: rates from the accountants, claims from `FeesClaimed`. What no source gives is whose the payout wallets are. Counting them as Plume's revenue is Jake's decision. Nothing was changed.

## 3. The laptop block and the cadence table

**The table.**

- It is `config.SERIES_CADENCE`, with `config.series_cadence(project, metric)` and `config.cadence_state(project, metric, last, asof)`.
- The table names only the series whose cadence the reader's own declarations do not give. Every other series falls back to `series_granularity` and `stale_after_days`, the declarations the stale-source check already uses. An S13 same-days view (`*_s13d`) takes its series' cadence.
- Lane S can import the two functions for the reader's "Updated".

**The cadences and when each is current.**

- daily: the last day held is the as-of or the day before.
- weekly: the latest complete week is held. A week is dated its first day, so the last day held is at most 13 days before the as-of, whatever weekday the week starts on.
- weekly read: at most 7 days old (NEAR's lockups).
- monthly: the previous calendar month is held.
- event-driven, retired: never behind.
- hand entry: 120 days.
- declared Nd: N days.

**The block.** `docs/r45e_laptop_block_f.md`. It is one PowerShell 5.1 paste. The lock check comes first, every python is in a here-string, and every step only reads.

- F1 prints, for every frozen project, the series behind its headline numbers. It uses `reader_labels._series_behind`, the list the reader's Data label uses: price, circulating supply, the two S13 revenue lines and holder value.
- For each series F1 prints the last day held (audit Data tab), its cadence, the earliest last day that is current, and ok, BEHIND or NONE. Part 2 adds the series of item 1, and Part 3 gives one line per project.
- F2 to F4 print the run-log lines, the lockup pin and Aethir's stored weeks that confirm sections 1.1, 1.2 and 1.5.

**Dry run here.** Run on the shared baseline audit and a read-only copy of its store, with the as-of 2026-10-13. Part 3 printed 15 projects current by cadence. Five were flagged:

- Aerodrome: `holder_value_revenue_usd`, 10-11.
- Ether.fi: `revenue_usd`, 10-11.
- Fluid: `revenue_usd`, 10-10.
- Maple: `holder_value_revenue_usd`, monthly buybacks, last August.
- World Mobile: no revenue series held.

Maple `locked_tokens` read "retired 2026-10-07", `issuer_mint_tokens` "event-driven", and `price_usd_llama` "retired". None was flagged. The full output is in the block's document.

## 4. Commits on the worktree branch

| Commit | What | Frozen cells moved |
|---|---|---|
| c8a6bd9 | Aerodrome: Elysium's log span 1,000,000 | 0: a live read only |
| 3a51ba2 | Aerodrome: Base epoch pre-scan, groups in creation order; two repins | 0: a live read only |
| 32b4375 | Near: the lockup pin continues on the archival nodes; one repin | 0: a live read only |
| 9379472 | `config.SERIES_CADENCE`, `series_cadence`, `cadence_state` | 0: no cell reads them |
| the commit after | This report and the laptop block | 0 |

Nothing was pushed.

## 5. Checks

All three were run once, at the end, with every commit above in place.

- `python project_freeze.py --compare all`: 0 undeclared moves on all 20 frozen projects.
- `python measuring_guard.py --compare tests/fixtures/guard_baseline.json`: 0 violations, 0 accepted losses, 0 lost headlines.
- `python -m pytest -q tests/test_r44_aero_float.py tests/test_r44_origintrail_pca.py tests/test_r42_origintrail_stake.py`: 31 passed.
- The Aerodrome reader tests (169) and the NEAR lockup tests (82) pass with the three repins.

No bound, tolerance or budget was loosened. No allowlist entry was added.

Eight tests in `tests/test_r11_round.py`, `tests/test_r12_round.py` and `tests/test_r17_round.py` fail with or without this lane's changes. I checked them on a clean HEAD and did not chase them.
