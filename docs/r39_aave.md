# R39 — Aave (C1 FDV measuring point, C2 blocked holder yield, C3 stake read, C4 / E n/a cells)

Branch: the R39 Aave worktree, from `claude/post-freeze` (79ca741). Aave is **not** frozen. Every on-chain figure
below was read on 2026-12-01 through keyless `ethereum-rpc.publicnode.com`, with User-Agent `token-metrics-check/1.0`.
Config is in the `ROUND 39 — AAVE` block at the end of `config.py`.

Two small changes to shared code. Each one is keyed by project and changes nothing for a project that has no entry:
- `free_float.py`: when a free-float component has no row, the text now uses `config.SERIES_PENDING[(project, m)]`
  where one exists. Otherwise it still says "no rows stored".
- `build_workbook._leg_pending_text`: a "BLOCKED — unequal coverage" text now adds
  `config.COVERAGE_LEG_PENDING[(project, leg)]` after that leg's coverage. The new dict has Aave entries only.

**Review dates.** Every clear-by date below is a review date proposed for Jake to confirm:
- **2026-12-08** (`AAVE_LAPTOP_BY`): Jake's next run with the R22 reader storing, the store checks in §6, the
  total-supply history step if he approves it, and a re-dump of `fixtures/real_aave.json`. This matches World Mobile's
  laptop date.
- **2027-01-31** (`AAVE_REVIEW_BY`): the decisions that need research or Jake's choice (Merit $ series, staker-yield
  route, insider list, S13 split). This is the shared R39 date.

## C1 — FDV BROKEN (measuring_point_changed)

**Cause.** In R22 Aave became on-chain first (`TOTAL_SUPPLY_ONCHAIN_FIRST["Aave"]`, Jake 2026-11-25). From the first
run with R22:
- `total_supply` is AAVE.totalSupply() on Ethereum, source `chain:ethereum:token`.
- CoinGecko's total is stored only as `total_supply_coingecko`.

Before that run, the stored total is CoinGecko's. FDV is price x that total (`build_workbook._fdv_views`), with
CoinGecko's own FDV used before our first total. Aave had **no declared handover** for either series:
- R22 did not add Aave to the A4 loop that declares `coingecko -> chain:<chain>:token`.
- So the two points read as an undeclared change of measuring point.

FDV can also read BROKEN under the global fdv handover if a CoinGecko FDV row falls on a day after our first total
and that day has no total of ours. That happens when the chain tier times out; the dump's run log shows "chain TIER
TIMED OUT after 240s" on 11-06, 11-11 and 11-12. The guard reads it as the two legs OVERLAPPING. This is World Mobile's
R38b case (9).

**Reproduction.**
- From the repo dump alone, it cannot be reproduced. `fixtures/real_aave.json` holds no Aave row after 2026-10-15 and
  no chain total.
- On a scratch store, I used the dump plus the real 2026-12-01 reads: CoinGecko price 98.47, FDV 1,575,445,279,
  total 16,000,000, and totalSupply() 16,000,000.000000 as `chain:ethereum:token`. On that store:
  - Coverage `CP Comparability | Total supply (tokens)` reads **BROKEN — measuring_point_changed** ("read from 2
    different places … (chain:ethereum:token, coingecko)").
  - FDV's trend reads `SERIES BREAK 2026-12-01 · STEP CHANGE at Q0`.
- Jake's exact FDV text comes from his live store. The read-only check in §6 prints which legs it holds.

**Which sources write the series, and when (repo dump):**
- `total_supply`: coingecko, 9 rows, 2026-09-11..09-21 and 10-15.
- `fdv_usd`: coingecko, the same 9 days.
- `price_usd`: coingecko daily, 2025-10-27..2026-10-15.
- From R22 onwards (live store): `total_supply` comes from `chain:ethereum:token` daily, and CoinGecko's total goes
  to `total_supply_coingecko`.

**OLD and NEW definitions:**

| | OLD leg | NEW leg |
|---|---|---|
| Source | CoinGecko `/coins` total_supply (and CoinGecko's own FDV before our first total) | AAVE.totalSupply() on Ethereum, 0x7Fc6…DaE9 (contracts["token"], the chain tier) |
| Formula | price_usd x CoinGecko total_supply; CoinGecko's FDV = its price x its total at its timestamp | price_usd x totalSupply() |
| Total supply basis | 16,000,000 (every stored row, 2026-09-11..10-15) | 16,000,000.000000 (block 26,537,447, 2026-12-01; R22 read the same at 26,492,057; no mint function) |
| Seam size | last OLD day in the dump 2026-10-15: 148.748 x 16M = $2,379,974,509 | 2026-12-01 (today's read): 98.47 x 16M = $1,575,520,000 |

- **Supply-basis jump at the seam: 0.000%.**
- The FDV change from 10-15 to 12-01 is −33.8%. All of it is the AAVE price over 47 days, not the basis.
- On the same day (2026-12-01), CoinGecko's own FDV of $1,575,445,279 is 0.005% below ours.
- Jake's live seam (the last CoinGecko day against the first chain day) is printed by §6 step 1.

**Declared:**
- `PROJECT_BY_NAME["Aave"]["series_handover"]["total_supply"]`:
  - ordered_points: `("coingecko", "chain:ethereum:token")`
  - declared: "2026-11-25" (the switch date, so the archive's pre-handover label does not move)
  - composition_change: "none in quantity …"
  - decided: "proposed R39 (Jake to confirm)"
- `PROJECT_BY_NAME["Aave"]["series_handover"]["fdv_usd"]`:
  - ordered_points: `("coingecko", "derived:price_x_total_supply[coingecko]", "derived:price_x_total_supply[chain:ethereum:token]")`
  - why: on-chain-first switch, CoinGecko's FDV first
  - composition_change: "none in quantity: both totals are 16,000,000 AAVE …"
  - declared: "2026-12-01"
  - decided: "proposed R39 (Jake to confirm)"
- `FDV_COINGECKO_BEFORE_ONLY.add("Aave")` (R38b's hook): CoinGecko's FDV fills only the days before our first total,
  so a later hole stays a hole and is never an overlapping leg.

**How it shows after the fix** (same scratch store, rebuilt):
- The Coverage row `CP Comparability | Total supply (tokens)` is no longer BROKEN. It reads **16,000,000, status
  LIVE-UNVERIFIED, band AMBER — "STITCHED SERIES: coingecko then chain:ethereum:token, handed over with no overlap.
  none in quantity: …"**.
- FDV reads $1,575,520,000 VERIFIED, and its trend has no SERIES BREAK, because the composition is "none".
- The Coverage tab's BROKEN count for Aave is 0.
- The handover is declared, not hidden. Each value carries the stitched-series label.

## C2 — Net holder yield, Dilution % of market cap, Archetype key: blocked (latest point 2026-09-22)

**What feeds them.** The short legs are the **outflows, not holder value**:

```
NET HOLDER YIELD = BLOCKED — unequal coverage: holder value (holder_value_revenue_usd, q0) covers 90 days;
  outflow a (outflow_a_usd, q0) covers 43 days; outflow e (outflow_e_usd, q0) covers 9 days — holes: 2026-09-13,
  2026-09-19..09-20, 2026-09-22..10-14
```

The holder value leg reads 90 days because it has no rows: the guard falls back to the window length. Its own cells
say "no rows stored"; see C4.

- **Outflow (e), unlocks.** This is the declared zero `UNLOCK_DECLARED_ZERO["Aave"]` (AaveToken.sol: 13M migration +
  3M reserve, minted once, no vesting).
  - `build_workbook._unlock_declared_zero_view` forms it only on days when `total_supply` is held ("never where the
    total itself is unread").
  - Aave's total was CoinGecko's, stored on run days only: 09-11..09-21, then 10-15.
  - So the leg has holes from **2026-09-22**, which is the "latest 2026-09-22" on Jake's list. From R22 onwards the
    chain total is daily.
- **Outflow (a), the stkAAVE emissions.** These are `schedule:config` rows. This store's rows start 2026-08-28: they
  were written before R22 restated the schedule from 2025-06-05 (531 → 390 → 300 → 220 → 150 AAVE/day). The schedule
  tier rewrites its whole window on every run (`fetch/schedule.py`), so the next run fixes it.
- **Holder value.** The buyback programme was AAVE bought by the Collector through CoW fills of the Swap Steward's
  TWAP orders, swept to the AFC Safe. It is read by `fetch/aave_chain.py` (`actual_buyback_tokens`, source
  `aave_chain:buys[…]`): paused since 19 Apr 2026, a measured 0 on scanned days. DefiLlama `holders_revenue_usd` is $0
  after 2026-06-24. Holder value is not what stops at 09-22.

**Can an existing source extend it?** Yes, for (e): the archive backfill of `total_supply`
(`archive_backfill.py --run --project Aave`) reads totalSupply() at each day's first block. Its plan on a scratch
store lists Aave `total_supply` as backfillable, 10 of 455 days stored. It needs:
1. an Ethereum archive endpoint (the laptop's `ETHEREUM_RPC_URL`, Alchemy);
2. Jake's decision on CoinGecko's stored pre-switch `total_supply` rows. While they sit in `total_supply`, a chain
   read dated between them interleaves the declared legs, and the archive refuses it. This is the same choice
   orphan_cleanup CJ made for the A4 seven: move them to `total_supply_coingecko`.

**Not wired here:** it is a store change and needs Jake's approval. The command is in §6.

**Cell text.** `COVERAGE_LEG_PENDING` puts the date after the short leg:
- (e): "— BLOCKED, clears by 2026-12-08 (review date): no AAVE unlocks (a declared 0, AaveToken.sol), formed only on
  days total_supply is held (CoinGecko run days, then the chain read); the laptop's archive_backfill of total_supply
  fills the window".
- (a): "— BLOCKED, clears by 2026-12-08 (review date): the stkAAVE emissions are R22's measured schedule from
  2025-06-05; the stored schedule:config rows start 2026-08-28 (written before R22) — the next run rewrites the
  window".

Without the backfill, (e) forms by itself 90 days after the first daily chain total.

## C3 — locked_tokens (the "Staked AAVE" dashboard scrape FAILED)

The figure is readable on chain, and **it is already wired**. Since R22, `fetch/aave_chain.py` stores `locked_tokens`
as AAVE.balanceOf(stkAAVE) plus the AAVE inside the BPT staked in stkABPT and in stkAAVE/wstETH BPTv2. That is what
config says locked_tokens is: stkAAVE is "THE AAVE lock rate". Umbrella stakes aTokens and GHO, not AAVE, so it is
excluded (`umbrella_staked_usd` is $ only). The dashboard scrape is only the cross-check (`locked_tokens_dashboard`).
Its failure does not stop locked_tokens.

Read keyless on 2026-12-01 at Ethereum block **26,537,447** (latest, 19:47:11 UTC):

| Contract | Call | Figure |
|---|---|---|
| stkAAVE 0x4da27a545c0c5B758a6BA100e3a049001de870f5 | totalSupply() | **2,468,129.172864** stkAAVE |
| AAVE 0x7Fc6…DaE9 | balanceOf(stkAAVE) | 2,468,130.740039 AAVE |
| stkABPT 0xa1116930326D21fB917d5A27F1E9943A9595fb47 | totalSupply() | 2,794,386.586658 |
| stkAAVE/wstETH BPTv2 0x9eDA81C21C273a82BE9Bbc19B6A6182212068101 | totalSupply() | 10,837.994899 |
| AAVE | totalSupply() | 16,000,000.000000 |

`python -m fetch.aave_chain` (the reader's live look; it stores nothing) at finalized block **26,537,386**:

| Line | AAVE |
|---|---|
| stkAAVE | 2,468,130.74 |
| stkABPT's share of the pool | 3,140.07 (2,794,425.12 of 3,381,494.30 BPT x 3,799.76 AAVE) |
| BPTv2's share of the pool | 13,538.35 (10,837.99 of 12,020.50 BPT x 15,015.48 AAVE) |
| **locked_tokens** | **2,484,809.16** |
| emissions (assets(self) x 86,400) | 150.0 AAVE/day |

The DAO's AAVE was 561,599.12, the Ecosystem Reserve 554,934.59, and the AFC Safe 240,502.34.

stkAAVE's totalSupply (shares) and AAVE.balanceOf(stkAAVE) differ by 1.57. The reader uses the AAVE balance.

Why the repo build reads "locked_tokens: no rows stored": the 2026-10-13 dump predates R22. A
`SERIES_PENDING[("Aave", "locked_tokens")]` with 2026-12-08 now says so, and a stored row clears it by itself. If
Jake's live store has no `aave_chain` locked_tokens row, §6 step 1 shows the reader's run-log line.

**Laptop / Alchemy route (for Jake to approve; not wired).** This is the same read through the laptop's Alchemy URL.
The URL is masked after `/v2/`.

```powershell
@'
import json, re, urllib.request
from pathlib import Path
url = next(l.split("=", 1)[1].strip().strip('"') for l in Path(".env").read_text().splitlines()
           if l.startswith("ETHEREUM_RPC_URL="))
def rpc(m, p):
    req = urllib.request.Request(url, json.dumps({"jsonrpc": "2.0", "id": 1, "method": m, "params": p}).encode(),
                                 {"content-type": "application/json", "User-Agent": "token-metrics-check/1.0"})
    return json.load(urllib.request.urlopen(req, timeout=30))["result"]
STK, AAVE = "0x4da27a545c0c5B758a6BA100e3a049001de870f5", "0x7Fc66500c84A76Ad7e9c93437bFc5Ac33E2DDaE9"
b = rpc("eth_blockNumber", [])
ts = int(rpc("eth_call", [{"to": STK, "data": "0x18160ddd"}, b]), 16) / 1e18
bal = int(rpc("eth_call", [{"to": AAVE, "data": "0x70a08231" + STK[2:].lower().rjust(64, "0")}, b]), 16) / 1e18
print(re.sub(r"/v2/.*", "/v2/***", url), "block", int(b, 16), "stkAAVE.totalSupply", f"{ts:,.6f}",
      "AAVE.balanceOf(stkAAVE)", f"{bal:,.6f}")
'@ | python -
```

It prints the masked URL, the block, and the two figures. They should be within a few AAVE of 2,468,129 and
2,468,131. Paste the line back. If it fails, `python -m fetch.aave_chain` is the keyless fallback.

## C4 and E — the other cells on the before list

| Cell (Summary / Comparison) | Before | After (repo build) | Class, clear-by, why |
|---|---|---|---|
| Subsidy cover (x), Subsidy cover incl. demand-side, Leakage (ii) | rule-3: "no supply-side incentive (b) series on file" | n/a — `CP_PENDING_TEXT[("Aave","SUBSIDY COVER")]` | BLOCKED, 2027-01-31. Aave **does** pay (b): Merit (ACI, from Collector allowances to the Merit Ahab Safe 0xAA24…594e, AIP 492), ALC (~$125k per 30 days, forum t/25597), and Merkl campaigns. They are paid in GHO, stablecoins and aTokens, not AAVE (research/aave/dossier.md §1.10). No $ series is stored; the route is Jake's decision |
| UNIFORMITY (audit CP) | rule-3: "nothing is paid to stakers" | n/a — `CP_PENDING_TEXT[("Aave","UNIFORMITY")]` | BLOCKED, 2027-01-31. Aave **pays** stakers 150 AAVE/day of stkAAVE emissions from the Ecosystem Reserve (on chain 2026-12-01). These are emissions-funded. There is no VALIDATOR_YIELD / PROTOCOL_YIELD route for Aave, so the ratio is not formed |
| Holder value yield, Payout ratio | n/a: holder_value_revenue_usd no rows | blocked — `SERIES_PENDING` | BLOCKED, 2026-12-08. Holder value comes from R22's buy scan, which is not in the 10-13 dump |
| Net float pressure, Buying pressure, Total dilution % of float, Total dilution tokens a year | n/a: free float component not read | n/a, with the component's pending text (free_float hook) | BLOCKED, 2026-12-08. locked_tokens, treasury_holding_tokens and aave_held_buyback_tokens are R22 stocks, not in the dump |
| Lock rate | n/a: locked_tokens no rows | blocked — `SERIES_PENDING` | BLOCKED, 2026-12-08 (C3) |
| Net holder yield, Dilution % of market cap, Archetype key | blocked, no clear-by date | blocked, with the leg's pending text | BLOCKED, 2026-12-08 (C2) |
| Insider share of stake | not wired | `INSIDER_LIST_NEEDED` + BLOCKED 2027-01-31 | No first-party list of Aave Labs, founder or service-provider staker addresses. The DAO wallets and the Aave Labs grant recipient hold 0 stkAAVE. A holder breakdown needs a stkAAVE Transfer-log scan (Alchemy, laptop) |
| Fees / Revenue / Holder revenue / Holder share (S13) | 'not yet split' | n/a — `NOT_YET_SPLIT_PENDING["Aave"]` | BLOCKED, 2027-01-31. DefiLlama 'aave' serves all three lines and they are stored, but **no REVENUE_SPLIT route exists for Aave**. Which line each is, and the holder line's basis (DefiLlama holders revenue vs the buy scan), is Aave's S13 round. No new split method was built |

## Counts on my build

On the full repo-dump build (r8build, as-of 2026-10-13), Aave went from **NOT READY, 23 blocker lines** (the before list;
one rule-3 line covers 9 cells) to **Aave | READY**, with 0 blockers. The freeze compare reads 0 undeclared for all 14
frozen projects. The solo Aave build at as-of 2026-10-13 also reads READY. On the 12-01 scratch store, the remaining blockers come from building data that ends on 10-15 at a 12-01
as-of: STALE, plus revenue_usd short in Payout ratio. On the live store, revenue is daily.

## 6. Laptop commands (PowerShell, repo root)

**Step 1, read-only** (prints the store facts behind C1, C2 and C3):

```powershell
@'
import sqlite3
c = sqlite3.connect("metrics.db"); P = "Aave"
print("== Aave series by measuring point")
for r in c.execute("""SELECT metric, CASE WHEN instr(source,'[')>0 THEN substr(source,1,instr(source,'[')-1) ELSE source
    END pt, MIN(date), MAX(date), COUNT(*) FROM metrics WHERE project=? AND metric IN ('total_supply',
    'total_supply_coingecko','fdv_usd','price_usd','locked_tokens','locked_tokens_dashboard','emissions_tokens',
    'actual_buyback_tokens','treasury_holding_tokens','aave_held_buyback_tokens') GROUP BY metric, pt
    ORDER BY metric, MIN(date)""", (P,)):
    print(r)
rows = c.execute("SELECT date, value, source FROM metrics WHERE project=? AND metric='total_supply' ORDER BY date",
                 (P,)).fetchall()
old = [r for r in rows if not str(r[2]).startswith("chain:")]; new = [r for r in rows if str(r[2]).startswith("chain:")]
px = dict(c.execute("SELECT date, value FROM metrics WHERE project=? AND metric='price_usd'", (P,)).fetchall())
print("== FDV seam")
if old and new:
    a, b = old[-1], new[0]; fa, fb = px.get(a[0]), px.get(b[0])
    print("OLD last", a, "price", fa, "FDV", fa and fa * a[1]); print("NEW first", b, "price", fb, "FDV", fb and fb * b[1])
    if fa and fb:
        print("FDV %+.2f%%, supply basis %+.4f%%" % ((fb * b[1] / (fa * a[1]) - 1) * 100, (b[1] / a[1] - 1) * 100))
    print("== CoinGecko FDV days on/after the first chain total with no total of ours")
    for r in c.execute("""SELECT f.date, f.value FROM metrics f WHERE f.project=? AND f.metric='fdv_usd' AND f.date>=?
        AND NOT EXISTS (SELECT 1 FROM metrics t WHERE t.project=f.project AND t.metric='total_supply' AND t.date=f.date)
        ORDER BY f.date""", (P, b[0])):
        print(r)
print("== run log since 2026-11-25 (aave_chain, chain)")
for r in c.execute("""SELECT ts, source, status, substr(message,1,160) FROM run_log WHERE ts>='2026-11-25'
    AND source IN ('aave_chain','chain') AND (project=? OR project IS NULL) ORDER BY ts""", (P,)):
    print(r)
'@ | python -
```

What it prints, and what to paste back (all of it):
- each Aave series by measuring point with its first and last date;
- the FDV seam: the last CoinGecko total day against the first chain day, both FDVs, the % change, and a supply-basis
  change that should be +0.0000%;
- any CoinGecko FDV day after the first chain total that has no total of ours (each one is an overlap the R39 hook
  now turns into a hole);
- the reader's run-log lines.

**Step 2, archive plan, read-only** (no network): `python archive_backfill.py --project Aave`. It prints how many days
of `total_supply` and `locked_tokens` are held, out of 455. Paste it back.

**Step 3, ONLY IF JAKE APPROVES** (a store change, C2): move CoinGecko's pre-switch total rows aside, as orphan_cleanup
CJ did for the A4 seven, then backfill the chain total through the laptop's archive endpoint:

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

Expected output: `copied N deleted N`, then the archive's report with Aave total_supply filled toward 455 days and no
refusals. Paste it back. After that, the declared `total_supply` handover has one leg, which is fine: a declared leg may
be absent.

**Step 4:**

```powershell
python dump_fixture.py --project Aave
python exempt_dump.py --project Aave
```

Commit `fixtures/real_aave.json` only if neither prints `REFUSED`. This re-dump carries the R22 rows (stocks, buys,
chain total) into the repo build and clears the 2026-12-08 texts by itself.
