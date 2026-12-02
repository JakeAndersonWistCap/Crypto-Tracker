# R40 - lane MISC (items 2, 7, 8, 9), 2026-12-02

Code: `token_metrics.no_fetch_asof` (item 2); config block "ROUND 40 — MISC" at the end of `config.py` (items 7, 8, 9);
`fetch/origintrail.py` and one budget line in `fetch/__init__.py` (item 9). No frozen project is touched. The
repo-dump build is unchanged: it passes its own pinned as-of (`real_dump.build_asof`) to `build_workbook`.

Scratch evidence: `/tmp/claude-0/-home-user-Crypto-Tracker/e84ff2c6-8546-5133-82ff-742643596bbf/scratchpad/r40/misc/`
(scripts and `done.txt` files named below).

## Clear-by dates (review dates)

| Date | Where | Why |
|---|---|---|
| 2027-03-01 | Pyth D1 net supply change (`CIRC_CHANGE_DECLARED_GAP["Pyth"]`), D2 outflow (e) (`SERIES_PENDING` unlock_release_tokens / pyth_unvested_tokens, `COVERAGE_PENDING`) | Jake: no derived on-chain backfill. So the clear-by is fetch/pyth_chain.py's first stored day (2026-12-01) + 90 days. This replaces R39's 2027-03-02. |
| 2027-01-31 | Pyth Payout ratio, Dilution % of market cap (`COVERAGE_LEG_PENDING[("Pyth","holder_value_revenue_usd")]`) | The same date as R39's holder-value reason (`PYTH_DECISION_BY`). |
| 2027-03-01 | Aave net supply change (`CIRC_CHANGE_DECLARED_GAP["Aave"]`, **proposed R40, Jake to confirm**) | This is a consequence of item 7 (below). It is Aave's first day with every on-chain circulating leg (2026-12-01) + 90 days. If the backfill is not run, the first day is the first run after this round, and the date moves with it. |

## Item 2 - the as-of artefact

**Cause.** `python token_metrics.py --no-fetch --all` ran on 2026-12-02 UTC, before any 12-02 fetch. A build's as-of
was the wall clock (`build_workbook`: `asof or pd.Timestamp.now('UTC')`). So the 90-day window ended on a day that had
no circulating reading. `_net_supply_circ` needs `q0_covered_days == 90`, but only 89 days were covered. The CIRC
gaps list is empty (it names holes, not the missing last day), so the reason fell through to the generic text: "the
circulating change does not cover every day of the window".

**Fix.** It uses existing behaviour: the `asof` argument `build_workbook` already takes, and the "newest stored date"
default that `a1_break_check` uses. A `--no-fetch` build now dates its as-of to **the newest day on which ANY
in-scope project has a `circulating_supply` row**, capped at today (UTC). The log line says which rule applied:
`--no-fetch: as-of 2026-12-01 — the newest day any in-scope project has a circulating reading (today, 2026-12-02, has
none yet: this rebuild ran before today's fetch)`.

- I used the newest day of any project, not the oldest day common to all of them. So a project whose circulating
  really stopped still shows its own gap, and one stale project cannot drag everyone's as-of back.
- A fetching run is unchanged. It stores today's rows, and its build is still dated today.
- The repo-dump build is unchanged. `project_freeze._build` passes `asof=build_asof(payloads)`, and I did not touch
  `real_dump.build_asof`.
- Side effect: a `--no-fetch` build run before the day's fetch now carries yesterday's as-of. So `friday_check`
  ("the workbook's as-of equals today") would flag that workbook. This is correct: the data is yesterday's.
- `done_check --asof` alone could not fix this. It only re-judges dates; the n/a is formed at build time.

**Shown on a scratch store** (Aave + Pyth from their 12-02 dumps, circulating to 12-01; `asof_test.py`):

| Case | as-of | Aave net supply change (both cells) |
|---|---|---|
| old: wall clock | 2026-12-02 | `n/a: no allowed reason — the circulating change does not cover every day of th…` (the live failure, reproduced) |
| new: `no_fetch_asof` | 2026-12-01 | numbers (gone from the blocker list) |
| real gap: Aave's circulating cut after 2026-11-20, Pyth intact | 2026-12-01 (from Pyth) | still `n/a: no allowed reason — the circulating change does not cover every day…` plus the STALE / free-float lines |

## Item 7 - Aave

**Decided wording.** In the R40 block, `series_handover["total_supply"]["decided"]` and
`series_handover["fdv_usd"]["decided"]` now read **"Jake 2026-12-02 (R40)"**. They were "proposed R39 (Jake to
confirm)".

**Why live FDV stops at 2026-10-18.**

1. Jake's re-dump at 8210301 (`fixtures/real_aave.json`) holds **no `chain:ethereum:token` total_supply row at
   all**. The rows it holds:
   - total_supply: coingecko, 9 rows, 2026-09-11..2026-10-15
   - total_supply_coingecko: 2026-12-01
   - fdv_usd: coingecko, 2026-09-11..2026-12-01 (10 rows)
   - price_usd: coingecko daily to 2026-12-01
2. The dump's run log says why: on 2026-12-01, `chain / Aave: "token: address unverified, read skipped"`. This is
   `fetch/chain.py`'s verification gate: `contracts["token"]["verified"]` was None.
3. R22 made Aave on-chain first, so CoinGecko's total has gone to `total_supply_coingecko` since then. The last
   `total_supply` row is therefore CoinGecko's 2026-10-15.
4. FDV = price x total, and the total is carried forward within its age limit (3 days), so the last FDV point is
   **2026-10-18**.
5. CoinGecko's own FDV fills only the days before our first total (`FDV_COINGECKO_BEFORE_ONLY`, R39), so nothing
   fills after that.

**The approved backfill alone would NOT clear it.** `archive_backfill` reads through the same gate:
`fetch/archive.py` builds a `fetch.chain.Chain` per day, and `Chain.run` calls `_gate`. So every day would be skipped
as "address unverified".

**Fix (wired, config only).** I checked the address against Aave's own docs. aave.com/docs/resources/addresses
lists **AAVE = 0x7Fc66500c84A76Ad7e9c93437bFc5Ac33E2DDaE9**, which is the address on file. I read it 2026-12-02,
keyless; robots.txt allows /docs. So `contracts["token"]` now has `verified="2026-12-02"`, provenance "protocol
docs", and that URL.

Run keyless here (`aave_chain_test.py`): the chain tier now stores
`2026-12-02 total_supply 16,000,000.0 chain:ethereum:token`. The staking read is still refused, by design ("lock read
method not established"); `locked_tokens` comes from `fetch/aave_chain.py`.

**What else follows (and is handled).** Aave's circulating on its decided basis (`CIRCULATING_ONCHAIN["Aave"]`, R22,
ratios_use "onchain") forms on every day that total_supply AND aave_chain's stocks (burn_address_balance,
treasury_holding_tokens) are all stored. Those stocks start on 2026-12-01. From that day CoinGecko's circulating never
stands in (P2d-3b). So the net supply change has no opening reading on our basis, which is Pyth's R39 D1 case. On a
scratch store it read `n/a — closing − opening circulating is not measured on one basis over the window (2026-09-03:
no circulating reading on 2026-09-02 (the opening))`, with no allowed reason. I added a dated reason through the
existing Hyperliquid / Pyth route: `CIRC_CHANGE_DECLARED_GAP["Aave"]`, clear-by 2027-03-01, **proposed R40, Jake to
confirm**.

**Scratch stores (`aave_sim.py`, as-of 2026-12-01):**

| Store | total_supply | done_check |
|---|---|---|
| Jake's dump as is | coingecko 09-11..10-15 | NOT READY: `FDV — STALE: last point 2026-10-18` (live failure reproduced) |
| + the next run's chain total (12-01 row) | + chain:ethereum:token 12-01 | **READY**. FDV is a number; net supply change is BLOCKED, 2027-03-01 |
| + the approved steps (row move, then backfill **simulated** at 16,000,000 a day; AaveToken has no mint function, R22) | chain archive 2025-09-03..11-30 + 12-01 | **READY**. FDV $1,566,480,072 dated 12-01; net supply change BLOCKED, 2027-03-01 |

**`FDV_COINGECKO_BEFORE_ONLY` and holes.**
- After the row move and the backfill, our total starts on the archive's first day (455 days back). CoinGecko's FDV
  rows are all later than that, so they become the cross-check only (`fdv_usd_coingecko`).
- Any day the archive cannot read, and any later day whose chain tier times out, is a **hole** in FDV. Neither is
  ever CoinGecko's FDV. A hole older than the 3-day carry shows on the trend only. A hole at the end makes the FDV
  cell STALE only if the chain total misses 7+ days.

## Item 8 - Pyth

| Cell | Before (live 2026-12-02) | After (scratch, Pyth 12-02 dump, as-of 12-01) |
|---|---|---|
| Summary / Comparison Payout ratio | `blocked: no clear-by date — BLOCKED — unequal coverage: holder value (holder_value_reve…` | blocked, **BLOCKED, clears by 2027-01-31**: "…holder value … covers 8 days … — BLOCKED, clears by 2027-01-31 (review date): Pyth holder value has only the days fetch/pyth_chain.py's Council-vault scan has stored (from 2026-11-23); its earlier days and its $ credit by funding wait on Jake's holder-value decision (R39); revenue … covers 89 days" |
| Dilution % of market cap | (already passing) | The same holder-value text, then outflow (e)'s "BLOCKED, clears by 2027-03-01 …; open question to Pyth: …" |
| Net supply change, % a year / 90 days (D1) | R39 text, 2027-03-02 | "history too short — BLOCKED, clears by **2027-03-01** (review date): … read by fetch/pyth_chain.py from its first stored day, 2026-12-01 …" |
| Total dilution % of float / tokens a year, Net float pressure (D2, outflow (e)) | R39 text, 2027-03-02 | "unlock_release_tokens: BLOCKED, clears by **2027-03-01** (review date) — open question to Pyth: last genesis tranche 2,154,583,334 PYTH on chain vs 2.125B in its docs (29.58M apart, no figure chosen) — …" |

Result: **Pyth | READY** on the scratch store (`new2/done.txt`). It was NOT READY on the two Payout ratio cells.

**The open question.** The genesis lockup's last tranche reads 2,154,583,334.00 PYTH on chain, against the 2.125B in
Pyth's docs: 29,583,334 more on chain. It is noted on the unlock / dilution texts as an open question to Pyth, and
in the outflow (e) coverage text. The note carries no date and chooses no figure. Jake's decision ("no derived on-chain
backfill") is recorded in `CIRC_CHANGE_DECLARED_GAP["Pyth"]["decided"]`.

## Item 9 - OriginTrail fee / reward logs

**The 429 was a symptom; the cause was different.** `Rpc.call` reported only the LAST endpoint's error. Each Base
endpoint answered as follows (probe of 2026-12-02, blocks 51,000,000..51,049,999):

| Endpoint | Answer |
|---|---|
| base-rpc.publicnode.com | 403 "Archive requests require a personal token". Its oldest served block was 51,503,906 (2026-09-19) on 2026-12-02, about 31 days back at 0.2 s blocks, and the horizon moves forward with the head. |
| base.gateway.tenderly.co | "Block range too large: maximum 1000 blocks without an access key" |
| base-pokt.nodies.app | 429 |
| base-mainnet.public.blastapi.io (now Alchemy) | 400 "up to a 10 block range" |
| mainnet.base.org | 429 ← the error that was reported |

The Base PCA scan began at `pca_from_block` 51,000,000 (2026-09-07). No keyless endpoint serves that range any
more.

**Alchemy does not help here.** The laptop's Alchemy key is on the Free tier, which serves eth_getLogs in **10-block**
ranges (`config.ALCHEMY_GETLOGS_MAX_RANGE`; Blast's identical message). And `fetch.chain.ALCHEMY_HOSTS` has no
Gnosis. Gnosis's rpc.gnosischain.com serves the logs.

**A second problem.** The Base `window_blocks` of 1,800,000 is about **4 days** at Base's 0.2 s blocks (since about
2026-11-08), not 30.

**Fix.**
- **`fetch/origintrail.py`:**
  - The window starts at the first block of its first day (00:00 UTC), found on the chain with the existing
    `Clock.block_at`. `window_blocks` is now only how far back to look.
  - Where a chain's scans all cover the window (Base), they are read in ONE multi-address `eth_getLogs` pass
    (`Rpc.prefetch`), on the window's clock.
  - Base and Gnosis are read side by side, in two threads. The fees, rewards and PCA schedule are computed exactly as
    before.
  - `Rpc.call` names every endpoint's own error.
  - A round with a rate-limited answer waits the server's Retry-After where one is sent, classified by
    `fetch.base.AdaptivePacer.limited` and capped at `MAX_RETRY_WAIT_S`. Otherwise it waits 1.5 s x the round, as
    before.
  - A null block header (publicnode's pruned or lagging nodes) goes to the next endpoint.
- **Config (R40 block):**
  - Base: `pca_from_block` is dropped, so the Base scans cover the window. No Base PCA settlement exists since
    2026-09-19 (26,716 PCA transactions read, none with a TokensAddedToEpochRange event), and R36 found the four Base
    PCAs settled before 2026-09-07. So the schedule read is the same today. The label now says what is read:
    `[base PCA settlements before the read window not read: …]`; the measuring point is unchanged.
  - Base: `window_blocks` 13,400,000 and `anchor_every` 50,000. With anchors at 50,000 and at 25,000, the day totals
    were identical to the token.
  - Gnosis: `window_blocks` 560,000. Gnosis keeps its PCA scan from 46,800,000.
- **Budget:** `TIER_BUDGET_S["origintrail_chain"]` goes **240 → 360**. The fixed run measured 165, 204 and 236 s here
  (the slower runs waited out publicnode 429s that my repeated test runs caused), which leaves no margin under 240.
  Before the fix the tier read ~4 Base days; R39's keyless run took 507 s.

**Keyless test here (`trac_test.py`, the adapter's `run()`, window 30).** No 429 failure; every series is read for
**30 days, 2026-11-02..2026-12-01**:

| Series | Days |
|---|---|
| trac_publish_fees_tokens | 30 |
| fees_usd | 30 |
| revenue_usd | 30 |
| trac_staker_rewards_tokens | 30 |
| trac_staker_rewards_usd | 30 |
| trac_pca_schedule_tokens | 30 |
| locked_tokens | today |

Every run returned identical values. Before the fix, the same test reproduced Jake's failure in 54 s: "NOT STORED —
eth_getLogs: HTTP Error 429".

**Known limit (stated, not hidden).** publicnode's Base depth is ~13.5M blocks, about 31 days at 0.2 s. The 30-day
window plus the time of day fits inside it, with at least ~0.3 days to spare. If publicnode shortens its depth, the
oldest chunk fails, and the error now names publicnode's own 403.

## Laptop commands (PowerShell, repo root, after `git pull`)

**1. Aave: row move (APPROVED store write), then the backfill (APPROVED).** Run these after pulling this round: the
backfill needs the token's verification.

```powershell
@'
import sqlite3
c = sqlite3.connect("metrics.db")
n = c.execute("""INSERT OR IGNORE INTO metrics (date, project, metric, value, source, tier, fetched_at)
    SELECT date, project, 'total_supply_coingecko', value, source, tier, fetched_at FROM metrics
    WHERE project='Aave' AND metric='total_supply' AND source='coingecko'""").rowcount
d = c.execute("DELETE FROM metrics WHERE project='Aave' AND metric='total_supply' AND source='coingecko'").rowcount
c.commit(); print("copied", n, "deleted", d)
'@ | python -
python archive_backfill.py --run --project Aave --budget-min 30
```

What each prints:
- **The row move:** `copied 9 deleted 9`. Those are the 9 CoinGecko rows, 2026-09-11..10-15; Jake's dump holds
  exactly these. `copied 8 deleted 9` would mean one day already had a `total_supply_coingecko` row. That is harmless:
  the copy is INSERT OR IGNORE.
- **The backfill** prints:
  - the PLAN, with `Aave total_supply 0 of 455 days stored` (it was 9; the row move moved them);
  - `archive ethereum -> USING <host>` (the laptop's keyed Ethereum endpoint);
  - then `RAN …s. Days stored in the last 455, before -> after:` with `Aave total_supply 0 -> ~455`.
  - It may print `REFUSED Aave/locked_tokens: … lock read method not established`. That is expected: Aave's stake
    is read by fetch/aave_chain.py, not by the archive.
  - It must NOT print "address unverified" for total_supply.

**Paste back:** the whole output.

**2. Aave: read-only check after the next normal run** (the run stores today's chain total):

```powershell
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for r in c.execute("""SELECT metric, CASE WHEN instr(source,'[')>0 THEN substr(source,1,instr(source,'[')-1) ELSE source
    END pt, MIN(date), MAX(date), COUNT(*) FROM metrics WHERE project='Aave' AND metric IN ('total_supply',
    'total_supply_coingecko','burn_address_balance','treasury_holding_tokens') GROUP BY metric, pt ORDER BY metric, 3"""):
    print(r)
'@ | python -
```

What it prints: one line per series and measuring point. Expected:
- total_supply `chain:ethereum:token:archive`, from ~2025-09-03, ~455 rows;
- total_supply `chain:ethereum:token`, from the run day;
- total_supply_coingecko: 9 + daily rows;
- the two stocks from 2026-12-01.

**Paste back:** the lines.

**3. OriginTrail (read only, no override needed now):**

```powershell
python token_metrics.py --project OriginTrail
python r39_trac_store_check.py
```

What it prints:
- **The run:** `tier 2 — origintrail_chain (window=30, budget 360s)`, then `tier origintrail_chain done in N s` with N
  under 360, and **no** `FAILED origintrail_chain / OriginTrail: OriginTrail fee / reward logs` line.
- **The store check:** `trac_publish_fees_tokens`, `fees_usd`, `revenue_usd`, `trac_staker_rewards_tokens`,
  `trac_staker_rewards_usd` and `trac_pca_schedule_tokens` each show 30 rows, run day − 30 .. run day − 1.

**Paste back:** both. If it fails, the error now names each endpoint's own answer; paste that line.

**4. Rebuild and check:**

```powershell
python token_metrics.py --no-fetch --all
python done_check.py --verbose > logs\done.txt
```

- **The build** logs `--no-fetch: as-of <date> — <why>`. If it runs before the day's fetch, the date is yesterday.
- **done.txt** should be free of the "the circulating change does not cover every day of the window" lines.
- **Aave** should no longer show `FDV — STALE`. Its net supply change reads BLOCKED, 2027-03-01.
- **Pyth's** Payout ratio reads BLOCKED, 2027-01-31.

**Paste back:** `logs\done.txt`.

## Repo-dump build (r8build, as-of 2026-10-13)

- **Freeze compare:** all 14 frozen projects have 0 undeclared changes.
- **done_check:** Aave, Pyth and OriginTrail all read READY.
- **Tests:** tests/test_r22_aave.py and tests/test_r22_pyth.py pass (26 tests).

## Not done / open

- **Aave's net supply change** date (2027-03-01) is a proposal: `CIRC_CHANGE_DECLARED_GAP["Aave"]`, proposed R40.
  It is right only if the backfill fills total_supply on 2026-12-01.
- **Pyth's 29.58M** is an open question to Pyth, unanswered.
- **The repo build's Aave** still reads its dump (no chain total). A re-dump after steps 1-2 carries the chain total
  into it.
- **OriginTrail's Base history** before publicnode's horizon (~31 days) cannot be read keyless. No keyed or paid
  source was added.
