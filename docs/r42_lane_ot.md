# R42 lane OT: OriginTrail's two fills (2026-12-03)

Jake's decision (2026-12-03): hold OriginTrail, fill the data, freeze it next round.

The measuring-point guard still reports four lost OriginTrail headlines at the vintage as-of 2026-10-13. They are A2
FREE FLOAT, A2 FREE FLOAT ÷ ARR, A2 SUPPLY TRAJECTORY and CP FREE FLOAT. The cause is data. Your live-store dump
(b056cbc) holds no circulating reading and no locked-token reading near 2026-10-13. Both are recoverable.

This lane does three things:

1. It works out the circulating catch-up. No code changes.
2. It wires the locked-token history into the archive backfill. This is the approved change.
3. It gives the laptop lines for both fills and the re-dump.

Code: `fetch/origintrail.py` (section "R42: the stake at past blocks"), `archive_backfill.py` (one pass, one plan
line), config block "ROUND 42 — LANE OT" at the end of `config.py`, `tests/test_r42_origintrail_stake.py`.

## 1. Circulating supply: the catch-up owes 37 days

The dump's circulating series has three parts:

- `coingecko:mcap/price` up to 2026-09-10.
- Twelve sparse `coingecko` rows from 2026-09-11 to 2026-12-03.
- `coingecko[past day: …]` rows from 2026-10-27 to 2026-11-30. Your earlier catch-up runs wrote these, seven days a run.

The hole is 37 days: 2026-09-13, 2026-09-19..09-20, 2026-09-22..10-14 and 2026-10-16..10-26.

Checked on a scratch store loaded from the dump (`fetch.archive.api_catch_up_gaps`, no network):

- The catch-up owes exactly those 37 days for `circulating_supply`. It owes nothing for price, market cap, volume or the
  implied supply.
- Nothing refuses them. The `basis` exclusion is empty, because the newest stored row (2026-12-03) is CoinGecko's own.
  Every missing day has a `coingecko` row on both sides, so `neighbours_agree` passes. The declared handover
  (`coingecko:mcap/price`, then `coingecko`) is not interleaved.
- The catch-up reads the newest days first and at most `--catch-up-days` days a run. So 37 is the smallest number that
  fills the hole in one run. `--catch-up-days 60` is the same line you ran for Solana and leaves a margin.

I then ran the catch-up itself on the scratch store (`fetch.archive.catch_up`, the code `token_metrics.py --catch-up`
calls). CoinGecko's `market_chart` was stood in for by the dump's own market cap and price rows. It wrote 37
`circulating_supply` rows and nothing else. The line it printed is in the laptop section below.

**CoinGecko was not called from this container.** `api.coingecko.com/robots.txt` disallows `/api/v3`, so the check
was made offline. On the laptop the catch-up makes one `market_chart` call for 82 days.

## 2. Locked tokens: what is wired

`python archive_backfill.py --run` now ends with an OriginTrail pass, `fetch.origintrail.stake_backfill`.

- **The same read as the live tier.** It is `TRAC.balanceOf` of the V8 `StakingStorage` and the V10
  `ConvictionStakingStorage`, on Base and on Gnosis. The archive makes it at the first block of each past UTC day. That is
  the boundary every archive read uses.
- **One measuring point.** The rows carry the live rows' source text plus the `archive` marker:
  `origintrail_chain:balanceOf[base StakingStorage …; base ConvictionStakingStorage …; gnosis StakingStorage …; gnosis
  ConvictionStakingStorage …]:PARTIAL[NeuroWeb V8 stake not read]:archive`. The basis is `origintrail_chain:balanceOf`,
  which is the guard baseline's basis for `OriginTrail|locked_tokens`. No handover is declared, because nothing changes
  point. The live read, the dumper and the archive now form the text in one function (`stake_source`).
- **No second row from the daily chain tier.** OriginTrail's `contracts` still hold the token only. The daily chain tier
  and the generic archive read nothing new for it. The pass is OriginTrail's own, like the Sky, Aerodrome and Velodrome
  passes in the same script.
- **The address valid then.** Each storage contract is resolved through the chain's Hub at the day's block, not at
  today's block.
- **Whole or not at all, never 0.** A day is stored only when all four legs answer a 32-byte number. The endpoint must
  first pass a state control at that block: the token's `totalSupply()` there must be a positive number. An empty answer,
  an error or a pruned block leaves the day without a row. The day is named in the output.
- **Before V10.** Where the Hub at a day's block names no `ConvictionStakingStorage`, the four-leg sum does not exist
  yet. Nothing is stored for that day or any earlier day. The pass records the series' start, as the generic archive
  does for a contract with no code.
- **Never an overwrite.** Only days with no row are written. Your live rows of 2026-12-02 and 12-03 stay as they are.
- **Resumable.** Newest day first, each day written as it lands, a time budget per run. A re-run skips stored days.

### Endpoints

| Chain | Endpoint used, in order |
|---|---|
| Base | `BASE_RPC_URL` from `.env`, else the Alchemy key's Base URL (`base-mainnet.g.alchemy.com`). Then the keyless public ones: `base-rpc.publicnode.com`, `mainnet.base.org`, `base.gateway.tenderly.co`, `base-pokt.nodies.app`, `base-mainnet.public.blastapi.io`. |
| Gnosis | **`https://rpc.gnosischain.com`**, keyless. `GNOSIS_RPC_URL` is tried first if you ever set one. |

- Alchemy is not wired for Gnosis in this repo (`fetch.chain.ALCHEMY_HOSTS` has no Gnosis entry), so the key is not
  used there.
- Every Alchemy request is counted towards the month and paced to its limit (`fetch.alchemy_usage`). The pass costs
  about 300 compute units a day of history, so the whole window is far below 1% of the monthly allowance.
- Only host names are printed. No URL and no key appears in any line.
- The RPC hosts used here (`rpc.gnosischain.com`, `mainnet.base.org`, `base-rpc.publicnode.com`) serve no robots.txt
  (404 or 405). They are JSON-RPC endpoints the live tier already reads.

### What the public endpoints served today (keyless, from this container)

There is no `.env` here, so every read below was keyless.

| Endpoint | 2025-09-05 | 2026-01-15 | 2026-07-15 | 2026-09-08 | 2026-10-13 | 2026-12-02 |
|---|---|---|---|---|---|---|
| `rpc.gnosischain.com` | served | served | served | served | served | served |
| `mainnet.base.org` | served | served | served | served | served | served |
| `base-pokt.nodies.app` | served | served | served | served | served | served |
| `base.gateway.tenderly.co` | served | served | served | one 429 | served | served |
| `base-rpc.publicnode.com` | 403 | 403 | 403 | 403 | served | served |

Every endpoint that answered gave the same balances. `base-rpc.publicnode.com` refused state older than 53 days today:
the pass dropped it at 2026-10-10 (HTTP 403) and `mainnet.base.org` served the rest.

### The Hub's addresses over the window

Read at six blocks per chain from 2025-09-05 to 2026-12-02:

- `StakingStorage` was the same address at every block: `0x5730…739d` on Base and `0x03db…6386` on Gnosis.
- `ConvictionStakingStorage` is `0xdc4c…7b1d` on both chains from its registration. Before it, the Hub answers
  "execution reverted" for the name and the address has no code.

The pass does not rely on this. It asks the Hub at every day's block.

## 3. The window

- **The four headlines** read the free float "now". At as-of 2026-10-13 that needs a circulating reading and a
  locked-token reading no older than the staleness limit, seven days. So the as-of day and the week before it.
- **Their trend cells** read the free float at each earlier quarter's end: 2026-07-15, 2026-04-16, 2026-01-16 and
  2025-10-18 at the vintage as-of. At your live as-of they are 2026-09-04, 2026-06-06, 2026-03-08 and 2025-12-08.
- **The Flows sheet** reads the float day by day.

The pass covers every day from the series' start to yesterday, so the series has no hole up to your live rows. The
archive's own window is 455 days. The series' start is inside it:

- **The series starts on 2026-06-23.** On 2026-06-22, at Base block 47,648,527, the Base Hub named no
  `ConvictionStakingStorage`. From 2026-06-23 all four contracts are in both Hubs.
- **The run here wrote 162 archive days, 2026-06-23..2026-12-01.** With your two live rows the series holds 164 days,
  2026-06-23..2026-12-03, with no hole. No day was left unread.
- **Quarter ends.** 2026-07-15 holds a reading (92,307,008.26) and so does 2026-09-04 (95,281,764.35). The quarter ends
  before 2026-06-23 are before V10. They read n/a.
- **The first week is the V10 migration.** The sum reads 71.7M on 2026-06-23 and 90.4M on 2026-06-28. It then moves
  between 90M and 96M. The rise is stake arriving in the V10 storage, not new staking by the market.

## 4. Verification

**The backfill against the earlier fixture.** The earlier fixture (`git show 7d3bbbc~1:fixtures/real_origintrail.json`)
was read by the public-chain dumper on 2026-11-26, at each day's close. The archive reads each day's first block. So
the dumper's figure for day d should equal the archive's figure for day d+1.

- All 36 fixture days match, to the token (2026-09-08..10-13 against 2026-09-09..10-14).
- Example: the dumper's 2026-10-13 close is 94,767,673.166010. The archive's 2026-10-14 first block is
  94,767,673.166010.

**A re-read gives the same rows.** I deleted 2026-08-15 and 2026-10-13 from a scratch copy and ran
`python archive_backfill.py --run --project OriginTrail`. It read those two days only. All 164 rows were identical to
the first run.

**The guard, with both fills.** I ran the guard's own build and compare (`measuring_guard.build` and `compare`, as-of
2026-10-13, all 20 dumps). The only substitution was OriginTrail's payload: the dump plus the 37 circulating rows the
catch-up wrote and the 162 locked-token rows the pass wrote. Nothing in `fixtures/` or in the baseline was touched.

| Headline | Baseline | With both fills |
|---|---:|---:|
| A2 FREE FLOAT (tokens) | 352,506,444.83 | **352,506,728.79** |
| CP FREE FLOAT (tokens) | 352,506,444.83 | **352,506,728.79** |
| A2 FREE FLOAT ÷ ARR | 370,175.44 | n/a |
| A2 SUPPLY TRAJECTORY | 1.035442e-06 | n/a |

- The guard went from 4 lost lines to 2. There is no BASIS line. `locked_tokens` is on
  `origintrail_chain:balanceOf`, as in the baseline.
- **Why the free float is 283.96 TRAC above the baseline.** Circulating is the same, 447,274,118. The baseline's
  locked figure was read at the close of 2026-10-13 (94,767,673.17). The archive's is the first block of 2026-10-13
  (94,767,389.21). The difference is 283.96 TRAC staked on Base during that day.

**Why two headlines stay n/a. This is not the float.** Their cells now read:

- FREE FLOAT ÷ ARR: "n/a — NEEDS HISTORY: customer_revenue_usd is held from 2026-11-26, after the Q0 window opens
  (2026-07-15)".
- SUPPLY TRAJECTORY: "n/a — NEEDS HISTORY: emissions_tokens is held from 2026-11-26, after the Q0 window opens
  (2026-07-15)".

OriginTrail stores no `customer_revenue_usd` and no `emissions_tokens`. In the guard both are probe series: one week of
rows of value 1. The baseline's two values were built from those probes: 365 ÷ free float, and free float x price ÷ 365.
`measuring_guard.probe_rows` dates the probe week from the dump's own as-of. The earlier fixture's as-of was 2026-10-13.
Your dump's is 2026-12-03, so the probes now sit on 2026-11-26..12-02, after the build's as-of. The missing float had
hidden this second cause. The same two probe series feed A2 Customer revenue Q0 and A2 Emissions to suppliers Q0, which
the freeze finish re-baselined as lost.

**Shown on a scratch run, not in the repo.** With OriginTrail's probe week dated from the build's as-of, the guard
reports 0 violations and all four headlines hold:

| Headline | Baseline | Fills + probes at the build's as-of |
|---|---:|---:|
| A2 FREE FLOAT (tokens) | 352,506,444.83 | 352,506,728.79 |
| CP FREE FLOAT (tokens) | 352,506,444.83 | 352,506,728.79 |
| A2 SUPPLY TRAJECTORY | 1.035442e-06 | 1.035441e-06 |
| A2 FREE FLOAT ÷ ARR | 370,175.44 | 233,949.42 |

- SUPPLY TRAJECTORY moves only with the float.
- FREE FLOAT ÷ ARR moves with the price. The build reads the spot price from the dump's newest row, 2026-12-03 (0.2422).
  The earlier fixture ended on 2026-10-13 (0.3833). I did not change that.

**This needs a decision. I did not change the guard.** Two routes:

1. Date an as-of-exempt dump's probe week from the build's as-of in `measuring_guard.probe_rows`. That is a guard change
   and it would also move the probes of the four other exempt dumps (Aave, Pyth, Solana, World Mobile). It needs its own
   guard run.
2. Re-baseline the two headlines as lost with their reason, as the two flow headlines were. The reason would be "the
   second input is a guard probe, not data".

**Tests.** `tests/test_r42_origintrail_stake.py` holds 8 offline tests of the pass. The repo's own-check selection for
this diff (`python own_checks.py --base f42b530 --dry-run`) is that file, `test_r15_daily_run.py`, `test_round_p3_4.py`,
`test_alignment.py` and `test_adapters.py`. All five pass (52 tests in the three small files, 8 in `test_alignment.py`,
666 in `test_adapters.py`). No pin tripped. No full gate was run.

## 5. What could not be read, and why

- **Days before 2026-06-23.** Not read, by rule. The four-leg sum does not exist before V10. On 2026-01-15 the two V8
  storages alone held 57.2M (Base 15.4M, Gnosis 41.8M). Storing that would be a narrower composition. It would need a
  declared change of composition and your decision.
- **NeuroWeb's V8 stake.** Not read, as on the live rows. The label `PARTIAL[NeuroWeb V8 stake not read]` stays on every
  row.
- **CoinGecko.** Not called from here (robots.txt). The catch-up was checked offline with the dump's own rows.
- **Alchemy.** Not used from here. There is no `.env` in this container, so I could not test the keyed Base route. The
  URL comes from `fetch.chain.rpc_endpoints`, as for every other reader. The request is this reader's plain JSON-RPC
  POST. If Alchemy refuses a block on the laptop, the pass drops that endpoint, says so, and the public ones serve.
- **A missed daily run.** The daily catch-up does not cover this series, because it is not in `contracts`. A day the
  daily run misses is filled by the next `python archive_backfill.py --run --project OriginTrail`. The plan line names
  the days owed.
- **The series' start is not declared in config.** The pass records it in the local cache
  (`.cache/logscan/archive-series-start.json`), as the generic archive does. A declared start
  (`config.ARCHIVE_SERIES_START`) would put "not available before 2026-06-23" on the row's note. I left that for the
  freeze round.

## 6. Laptop block

Run this in PowerShell 5.1 from the repo root, in order. The first two commands are read-only. If a line prints
something other than what is listed below, stop and paste it back.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze
@'
import sqlite3, datetime as dt
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for m in ("circulating_supply", "locked_tokens"):
    print(m, c.execute("SELECT COUNT(*), MIN(substr(date,1,10)), MAX(substr(date,1,10)) FROM metrics "
                       "WHERE project='OriginTrail' AND metric=?", (m,)).fetchone())
have = {d for (d,) in c.execute("SELECT substr(date,1,10) FROM metrics WHERE project='OriginTrail' "
                                "AND metric='circulating_supply'")}
d, miss = dt.date(2026, 9, 11), []
while d <= dt.date(2026, 10, 26):
    if d.isoformat() not in have:
        miss.append(d.isoformat())
    d += dt.timedelta(days=1)
print("circulating days missing 2026-09-11..10-26:", len(miss))
'@ | python -
python archive_backfill.py --project OriginTrail
python token_metrics.py --catch-up --project OriginTrail --catch-up-days 60
python archive_backfill.py --run --project OriginTrail --budget-min 40
@'
import sqlite3, datetime as dt
from fetch.base import _measuring_point
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
rows = c.execute("SELECT substr(date,1,10), value, source FROM metrics WHERE project='OriginTrail' "
                 "AND metric='locked_tokens' ORDER BY date").fetchall()
print("locked_tokens", len(rows), rows[0][0], rows[-1][0], sorted({_measuring_point(s) for _, _, s in rows}))
have = {r[0] for r in rows}
d, miss = dt.date.fromisoformat(rows[0][0]), []
while d.isoformat() <= rows[-1][0]:
    if d.isoformat() not in have:
        miss.append(d.isoformat())
    d += dt.timedelta(days=1)
print("holes", miss)
lk = {r[0]: r[1] for r in rows}
ci = dict(c.execute("SELECT substr(date,1,10), value FROM metrics WHERE project='OriginTrail' "
                    "AND metric='circulating_supply'"))
print("2026-10-13 locked", round(lk["2026-10-13"], 2), "circulating", round(ci["2026-10-13"], 2),
      "free float", round(ci["2026-10-13"] - lk["2026-10-13"], 2))
'@ | python -
python dump_fixture.py --project OriginTrail
python exempt_dump.py --project OriginTrail
@'
import json
d = json.load(open("fixtures/real_origintrail.json", encoding="utf-8"))
print(d["meta"]["asof"], bool(d["meta"].get("asof_exempt")))
for m in ("circulating_supply", "locked_tokens"):
    days = sorted({r["date"][:10] for r in d["metrics"] if r["metric"] == m})
    print(m, len(days), days[0], days[-1], "2026-10-13" in days)
'@ | python -
git add fixtures/real_origintrail.json
git commit -m "R42: OriginTrail dump with the circulating catch-up and the locked-token archive backfill (as-of exempt, vintage run id)" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01QjjkAGRRivLFCp5XzjAxYs"
git push origin claude/post-freeze
```

### What each line should print

The dates below assume you run this on 2026-12-03 or 12-04. A later day adds one live row per daily run.

**Read-only checks**

1. **The store check** prints three lines:
   - `circulating_supply (N, '…', '2026-12-03')`. Your dump held 364 rows from 2025-10-29. The store may hold more,
     because the dump keeps 400 days.
   - `locked_tokens (2, '2026-12-02', '2026-12-03')`.
   - `circulating days missing 2026-09-11..10-26: 37`.
2. **`python archive_backfill.py --project OriginTrail`** is the plan. It reads nothing from the network. It ends with:
   - `ORIGINTRAIL'S OWN PASS (--run reads it):`
   - `OriginTrail staked TRAC OriginTrail/locked_tokens: 1 of 455 day(s) stored in 2025-09-04..2026-12-02; 454 day(s)
     to read (2025-09-04..2026-12-01) — TRAC in StakingStorage + ConvictionStakingStorage on Base + Gnosis at each
     day's first block`. On 2026-12-04 it reads `2 of 455` and the window is one day later.

**The circulating catch-up**

3. **`python token_metrics.py --catch-up --project OriginTrail --catch-up-days 60`** makes one CoinGecko call. The line
   that matters:
   - `CATCH-UP OriginTrail/circulating_supply: 37 day(s) filled (2026-09-13, 2026-09-19..09-20, 2026-09-22..10-14,
     2026-10-16..10-26), 0 left — CoinGecko market_chart for origintrail, the series' own read (coingecko)`.
   - Three lines say about `72 day(s) not recoverable` for `fdv_usd`, `max_supply` and `total_supply_coingecko`. That
     is expected: CoinGecko serves today's value only for those.
   - The summary ends `37 day(s) filled, 0 left, 0 hole(s) named (CoinGecko market_chart)`.
   - If it says `NOT FILLED` or names a `HOLE`, stop and paste it.

**The locked-token backfill**

4. **`python archive_backfill.py --run --project OriginTrail --budget-min 40`** first resolves Ethereum for the total
   supply, as in the freeze block. Then the pass prints, each line starting
   `OriginTrail staked TRAC OriginTrail/locked_tokens:`
   - `1 of 455 day(s) stored in …; 454 day(s) to read (…)`. The plan line again.
   - `162 row(s) written over 162 day(s) (2026-06-23..2026-12-01) in …s — not available before 2026-06-23`.
   - `base served by base-mainnet.g.alchemy.com`. A public host is named beside it only if Alchemy refused a block.
   - `gnosis served by rpc.gnosischain.com`.
   - `COMPLETE FROM 2026-06-23: OriginTrail/locked_tokens — base ConvictionStakingStorage is not in the Hub
     (0x99Aa571f…) at block 47,648,527 (2026-06-22) — not deployed before 2026-06-23 (a pre-deployment absence, not a
     failure; earlier days are not read, never a narrower sum)`.
   - Keyless it took 27 minutes here, about 10 seconds a day. With Alchemy on Base it should be faster.
   - `time budget spent at <date>; re-run to continue` is harmless. Run the same line again. Stored days are skipped.
   - `NOT WRITTEN OriginTrail/locked_tokens: N day(s)` names days a leg could not be read. Run the line again. If the
     same days stay unread, paste the line.
   - `stopped at <date>: no endpoint serves <chain> state` means every endpoint refused that block. Paste it.
5. **The check after both fills** prints:
   - `locked_tokens 164 2026-06-23 2026-12-03 ['origintrail_chain:balanceOf']`. One basis only.
   - `holes []`.
   - `2026-10-13 locked 94767389.21 circulating 447274118.0 free float 352506728.79`. The chain fixes the locked
     figure, so it should match to the cent. The circulating figure is CoinGecko's.

**The re-dump**

6. **`python dump_fixture.py --project OriginTrail`** prints `wrote …\dumps\real_origintrail.json — metrics N, …; as of
   2026-12-0x on <commit>`.
7. **`python exempt_dump.py --project OriginTrail`** prints `…\dumps\real_origintrail.json ->
   …\fixtures\real_origintrail.json: asof 2026-12-0x marked asof_exempt; N run id(s) -> 20261013T211210Z-072f49; N metric
   rows unchanged`.
8. **The dump check** prints:
   - `2026-12-0x True`.
   - `circulating_supply 401 … True`. It was 364: the 37 days are in.
   - `locked_tokens 164 2026-06-23 2026-12-03 True`.
9. **The commit and push** carry `fixtures/real_origintrail.json` only.

After the push, the guard should show the two FREE FLOAT (tokens) lines gone. The FREE FLOAT ÷ ARR and SUPPLY TRAJECTORY
lines stay until the probe point in section 4 is decided.

