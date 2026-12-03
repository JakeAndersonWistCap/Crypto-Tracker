# R42 lane GA: GEODNET (task 3) and Aerodrome (task 4)

Both projects are frozen. The config change is one block at the end of `config.py`, "ROUND 42 — LANE GA (GEODNET,
Aerodrome)". Its private names start with `_R42GA_`. No earlier config line is edited. Outside config there is one code
change, in `fetch/aero_v3.py` (`AeroV3._epoch`).

Every on-chain read below was made on 2026-12-03 with no key:

- Polygon logs from polygon.gateway.tenderly.co. State came from polygon-bor-rpc.publicnode.com, which refuses old logs
  without a token.
- Solana from api.mainnet-beta.solana.com.
- Base from base-rpc.publicnode.com and mainnet.base.org.

The HTTP User-Agent was `token-metrics-check/1.0`. No explorer page was read.

Jake's live figures come from his 2026-12-03 workbook, as given in the R42 prompt. That workbook is not available here.
Any store fact here is either computed from `fixtures/real_*.json` (as-of 2026-10-13) or left to the read-only laptop
checks at the end, with what each should print.

---

## Task 3a. GEODNET: the supply legs do not add up to the net supply change

**The live figures.** Q0 emissions_tokens is 10.77M, unlock_release_tokens 9.45M and gross_burn_tokens 9.35M. That sums
to about +10.9M. Net supply change 90 days reads +2.13M.

**Cause: the sum adds a leg that is not a circulating change.** GEODNET's circulating basis since R22 (2026-11-25) is:

> total (GEOD totalSupply() on Polygon) − burned (the Polygon dead address + the Solana burn account) − the Mining pot
> (the Mining Safe 0xfa5fEd5c… + the Mining distribution wallet 0x8FB9dd00…)

You can see this in `CIRCULATING_ONCHAIN["GEODNET"]`: it subtracts `treasury_holding_tokens` and adds back
`ecosystem_holding_tokens`, and `handover_r22` records the change. The other five wallets on GEODNET's tokenomics page
are IN circulating and off the float. Those are Ecosystem, Team, Investor, Vendor / Marketing and Public sale.

Each leg relates to circulating as follows:

| Leg | Wallets it reads | Inside circulating? | Moves Net supply change? |
|---|---|---|---|
| emissions_tokens (= pool_release_tokens) | the Mining pot's sends to anyone but a burn address | the pot is OUT of circulating | yes, + |
| gross_burn_tokens | Polygon 0x…dEaD + the Solana burn account | burned is out | yes, − |
| unlock_release_tokens (leg e) | Ecosystem + Team + Investor + Vendor/Marketing + Public sale (`UNLOCK_STOCKS["GEODNET"]`) | IN since R17/R22, off the float | **no**: it moves the free float |

So the change in circulating is:

> Net supply change = the Mining pot's fall − the burn = emissions_tokens − gross_burn_tokens + an edge term

The edge term arises because the release is stamped on the day it is paid (block time). The stock is read at the day's
end, and the release's last day lags the stock read. The Flows tab already shows this:

- The Token flow statement has two lines: "+ mining rewards paid out of the Mining wallets" and "− burned".
- The unlock is on the Free float statement ("+ unlocks"), not on the Token flow one.

**Reconciled on the dumps (as-of 2026-10-13, from `fixtures/real_geodnet.json` and the Flows tab of the build):**

| Line | Q0 tokens |
|---|---|
| Opening circulating (2026-07-15) | 832,821,606.13 |
| + mining release (pool_release_tokens) | 11,785,498.67 |
| − burned (gross_burn_tokens) | 9,805,000.00 |
| Expected closing | 834,802,104.80 |
| Closing circulating (2026-10-13) | 834,982,730.11 |
| Net supply change (closing − opening) | **2,161,123.98** |
| Residual (edge term) | 180,625.31 (+0.02% of opening: "OK — balances within ±0.5%") |
| Unlock leg (e), NOT in the identity | 3,900,000 (the Free float statement) |

The residual is the day-stamp offset. The pot's daily fall equals the previous day's release, row for row. The
exceptions are the edges, the days with no stock read (09-19, 09-22..25, 09-29..10-01, 10-07..10-12) and a derived 0
release on 10-13 (see the note below).

**Live (Jake's figures).** 10.77M − 9.35M = 1.42M against +2.13M, a residual of about +0.71M. That is about 0.085% of
circulating, the same edge term and within the ±0.5% check. Check A1 below prints it from the store.

**Which figure is right.** Net supply change **+2.13M** is right: it is the change in circulating on the R22 basis. The
+10.9M sum is wrong because the 9.45M unlock moved between wallets that are both inside circulating. It is dilution of
the free float, and the CP / Free float lines already count it there. Adding it to the supply change counts a float move
as a supply move.

**What changed.** Nothing. The reconciliation is recorded as `GEODNET_R42_SUPPLY_RECONCILIATION`, which no code reads.

Two findings for Jake, neither of which changes a figure:

- **The Mining Safe sent 4,000,000 GEOD to 0x61257c07… in Q0.** That address is one of the owners of the Safes, per
  `GEODNET_RULE_READ`. pool_release_tokens counts every non-burn send out of the pot, so these 4M sit inside "emissions"
  (mining rewards). The owner sent GEOD on over Wormhole to Solana (see 3b), which plausibly funds GEODNET's Solana mining
  rewards (`issuance_feed_solana_tokens`). The label "mining rewards paid out of the Mining wallets" is right for
  circulating, because the pot is out and the EOA is in. It is not proof that each token reached a miner.
- **Not changed: a derived 0 on the dump's last day.** The dump holds a `pool_release_tokens` row of 0.0 on 2026-10-13
  from `derived:d_circulating-d_total`, the fallback route, on a day the pot fell 95,177.67. emissions_tokens has no row
  that day, so no cell reads the 0. The fallback writing 0 on an unread day is still a case of "unknown is never 0". It
  is outside this lane and goes to Jake as a follow-up.

---

## Task 3b. GEODNET: is the buyback-burn bought with revenue, or moved from the treasury?

**The question.** The Q0 unlock (9,449,999.99) is almost exactly the Q0 burn (9,350,001). If the treasury feeds the burn,
then the burn is not revenue-funded holder value.

**Traced on chain over Q0** (2026-09-04..2026-12-03; Polygon blocks 93,149,744..98,416,898; Solana from 2026-09-04
00:00 UTC). The two flows do not meet. Their near-equality is a coincidence.

### Where the 9.45M unlock went

| From | Amount | Block / tx | To |
|---|---|---|---|
| Ecosystem Safe 0x3A6906E4… | 7,500,000 | 97,039,580 / 0x83e3c400c3b425f19a13d51bf2a6dbd3cc684ea296f2c2443459902aba8647ba | 0x61257c07… |
| Vendor / Marketing 0x82146CF0… | 1,950,000 | 95,032,675 / 0xe8fd59f8cfe8fa87d49a1e09982917c72cee26f2bd7c88b4e22658c37f7d7431 | 0x61257c07… |

Team, Investor and Public sale sent nothing in Q0.

0x61257c07… is an owner of the 2-of-3 Safes and holds a key. In Q0 it sent 20.5M GEOD into Wormhole NTT: the helper
0x6762157b…, then custody 0x2006B446…. The NTT `TransferSent` recipients on Solana include:

- BXsYXwka… (5,000,000, tx 0x41eac386…)
- GopdKjKg… (6,000,000, tx 0xe8234041…)

Those wallets pay on to other wallets:

- BXsYXwka… pays 20,000 every 2–3 days to 5sgFJxh1… and 7,500,000 (via Gvm1F12g…) to 44P5Ct5J….
- GopdKjKg… pays 761,035 twice to 25okPKwi….

None of these is a burner. The rest is address-poisoning dust.

### Where the burned GEOD came from

**Solana: 6,335,001 GEOD (66%), 102 transfers into the burn account 5SBfxBdq….**

- 6,065,000 came from Dp3vwCtB… in 90 transfers of 35–65K, for example tx 31hkuUmm… on 2026-09-04: 65,000.
- 270,000 came from 464qRNoJ… in 11 transfers. That wallet's funding is not traced.
- 1 came from CZXBPWeU….

GEOD reaches Dp3vwCtB… about every 4 hours, in swaps signed by gasBidSWW5zm…. Each swap takes the GEOD out of DEX pool
vaults:

- Raydium CLMM pools (program CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK; vault owners 3RA4PDZA… and BkX9RSHo…)
- Orca Whirlpool pools (whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc; ig9EkJ63… and FsPFkRRT…)

I sampled 30 of its 1,000 transactions dated 2026-11-26..12-03. Every one was a pool-to-Dp3vwCtB… swap of 600–1,130
GEOD, for example tx 2pz78YZg… (2026-12-03 21:38): +657.25 from the Raydium vaults 3RA4PDZA… / BkX9RSHo…. The GEOD is
bought on the DEXes.

**Polygon: 3,225,000.11 GEOD (34%), 85 transfers of 20–65K to 0x…dEaD.**

All 85 came from 0x51e3d441…, for example the first (tx 0x3d8a2488…, 35,000) and the last (tx 0x714f571d…, 30,000).

0x51e3d441… is an EOA with nonce 3,888,762: a high-volume hot wallet with 150 senders and 192 recipients in Q0. Its Q0
inflows total 27.05M and come from exchange routes:

- Gate.io's hot wallet 0x0D070796… sent to 0x20f5d964…, which sent 4.19M on.
- A wallet holding 7.9M POL, 0x1157a207…, sent to 0xe4f22bb2…, which sent 3.54M on.
- A loop: 0xe92e6504… → 0x0d4d4296… → 0x576b81f0….

None came from the seven tokenomics wallets, the staking wallet or the NTT custody.

**Verdict.** The burned GEOD is bought on the market:

- On Solana, by DEX swaps.
- On Polygon, through exchange routes.

No treasury-funded burn was found. The USD that paid for it cannot be read on chain, because the purchase was made on an
exchange or from the swapper's own balance. It is therefore revenue-funded **as company-stated**: GEODNET says "80% of
data revenue going toward buying and burning GEOD". Holder value (LITMUS A) stays credited.

**Which figure is right.** Holder value yield and the payout ratio stand as they are. Holder value is not recast as
treasury-funded.

**What changed (the existing hook, as World Mobile's R40 'revenue' period):**

- `HOLDER_VALUE["GEODNET"]["funding"] = [("2026-09-04", "2026-12-03", "revenue", <the finding>)]`.
  - `config.holder_funding` already defaults to 'revenue', so no figure moves.
  - The finding is now named on CP "Holder value funding by period (config HOLDER_VALUE)".
- `GEODNET_R42_BURN_TRACE` holds the addresses, amounts and example transactions as data.
- **Declared move** (`declare_later_move`, 2026-12-03): `audit|CP Comparability|Holder value funding by period (config
  HOLDER_VALUE)`.
  - Before: `revenue (default: the programme's documented base)`.
  - After: `2026-09-04..2026-12-03: revenue — R42 on-chain trace of Q0 …`.

**If Jake ever finds a treasury-funded stretch:** the same list takes `(from, to, "treasury", why)`. Holder value then
moves that stretch to `holder_value_other_usd`, recorded but not credited, as Ether.fi's periods do.

---

## Task 4. Aerodrome: the v3 voter-epoch read stalled after 2026-11-19

**The reader.** It is `fetch/aero_v3.py`, class `AeroV3`, part "epoch". It is the `aero_v3_epoch` tier in
`fetch/__init__.py` and has a 200-second budget (`EPOCH_BUDGET_S`) inside the tier's 240 seconds. It writes
`voter_rewards_onchain_fees_usd / _bribes_usd / _usd / _bribes_issuer_usd / voter_rewards_unpriced_count / _apr`, one
row per complete epoch, dated the epoch's start (Thursday 00:00 UTC). `build_workbook._s13_views` builds the S13 lines
(`s13_*`) from those rows, one epoch at a time. The 2026-11-19 row covers 11-19..11-25. The epoch 11-26..12-02 is
complete from 12-03 00:00 UTC.

The dumps (as-of 2026-10-13) predate the v3 launch (2026-10-22), so `fixtures/real_aerodrome.json` holds no
`aero_v3_epoch` run-log rows. Their 5 failed `aero_voter` rows are the legacy reader's. I ran the reader here keyless
instead, as the daily tier runs it, with the store holding epochs through 11-19:

| Run | Result |
|---|---|
| 1 (cold cache, 200 s) | budget spent: the factory scan from the deploy block plus the 33 manager groups' scans of a 3.0M-block week (Base has made 0.2 s blocks since about 11-05); the scan is saved |
| 2 (300 s) | budget spent, the saved scan continued |
| 3 | **FAILED after 73 s: `voter epoch: mainnet.base.org: gave up after 5 attempts: HTTP 429 from https://mainnet.base.org`**; `_refused = {('eth_getBlockByNumber', 'base-rpc.publicnode.com'): 2}` |

**Cause.** `_block_at` finds an epoch boundary by a binary search on block timestamps from block 0 to the head (R8 item
2). The first probes are far below the v3 deploy block, at heads/2 and similar. base-rpc.publicnode.com refuses those
headers without a token: HTTP 403 "Archive requests require a personal token". I read it for blocks 1,000, 20M,
32.66M and 45M; 52.88M and above are served.

mainnet.base.org served the same headers, so R10.A2's `_first_answer` counted two refusals against publicnode. It then
stopped asking publicnode for `eth_getBlockByNumber` for the rest of the run. From then on every boundary header went
to mainnet.base.org alone, and its HTTP 429 failed the epoch.

On a store whose runs have no keyed Base endpoint first, this happens on every run that has a new epoch due. The read
stops at the last epoch that happened to get through.

**Fix (existing machinery: the same headers and the same search, with a known lower bound).** `_epoch` reads the v3
deploy block's header (`aero_migration.json` `deploy_block`, 52,880,070) before the first boundary search. `_block_at`
already narrows by every header it has read. Every epoch starts after the cutover, so the search never asks for a
pre-deploy header. publicnode then serves them all and nothing is dropped. No new source, method or endpoint is added,
and no budget, bound or tolerance is changed.

**Before / after, here (keyless):**

- Before: run 3 failed as above.
- After, with the saved scan: the epoch read in 116 s, `refused {}`, no HTTP 429.

| Metric (epoch 2026-11-26, Base blocks 62,304,122–65,328,121, 321 managers) | Value |
|---|---|
| voter_rewards_onchain_fees_usd | 1,327,463.26 |
| voter_rewards_onchain_bribes_usd | 15,360.14 |
| voter_rewards_onchain_usd | 1,342,823.40 |
| voter_rewards_onchain_bribes_issuer_usd | 0.00 |
| voter_rewards_unpriced_count | 7 |
| voter_rewards_onchain_apr | 17.20% |

After the fix, with a cold cache and two epochs due, three daily-size runs (200 s each) each ended "budget spent, scan
saved" with `refused {}`. The third reached block 65,304,121 of 65,328,121. That is the slow, saved progress the tier is
built for, not a failure. On Jake's store the factory scan is already cached, so most of each run goes to the epoch.

**Which figure is right for Q0.** Neither S13 figure is complete:

- S13 holder revenue $18.59M is the sum over the epochs stored inside Q0, "not 90 days unless every epoch is stored"
  (`s13_note`).
- holder_value_revenue_usd ($29.67M) and DefiLlama ($30.29M) are 90-day figures.

Filling the 11-26 epoch adds about $1.34M. That alone does not close an $11M gap. The rest is epochs in Q0 that the S13
line skips, because an epoch needs:

- its fees and incentives read,
- its issuer read (v3 epochs only), and
- all 7 days held by DefiLlama.

Check A3 prints which epochs in Q0 the store holds and which of them form a line. The cell to compare like with like is
`s13_holder_revenue_defillama_usd`, which is DefiLlama on the same epochs.

**Declared moves.** None. No frozen Aerodrome cell reads a v3 epoch on the dumps. The comparison build confirms 0
Aerodrome moves.

---

## Before / after on the dumps (one build of all dumps at the vintage as-of, `project_freeze._build`)

| Project | Cells | Moved | Declared |
|---|---|---|---|
| GEODNET | 584 | 1 (the funding note); 0 undeclared against tests/fixtures/frozen_geodnet.json | the funding note (above) |
| Aerodrome | 499 | 0; 0 undeclared against tests/fixtures/frozen_aerodrome.json | — |

Tests run: the aero_v3 / epoch files (test_r10_aero, test_r12_round, test_r20_decisions, test_r8_aero_reads,
test_r9_round, test_round_f, test_round_g, test_round_g6, test_round_p2a_d2: 244 passed). Also the holder-funding tests
(test_phase2 funding periods, test_pr1b_burn, test_alignment funding: passed). No pin tripped.

---

## Laptop block (PowerShell 5.1, repo root). Read-only checks first, the long step last.

```powershell
git fetch origin
git checkout <this lane's branch, once merged: claude/post-freeze>
New-Item -ItemType Directory -Force logs | Out-Null
```

**A1. GEODNET Q0 reconciliation (read-only).**

```powershell
@'
import sqlite3, pandas as pd
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
ms = ("pool_release_tokens", "emissions_tokens", "gross_burn_tokens", "unlock_release_tokens", "total_supply_gross",
      "burn_address_balance", "treasury_holding_tokens", "ecosystem_holding_tokens", "noncirculating_holding_tokens")
df = pd.read_sql_query("SELECT date, metric, value FROM metrics WHERE project='GEODNET' AND metric IN (%s)"
                       % ",".join("'%s'" % m for m in ms), c)
df["date"] = pd.to_datetime(df["date"]).dt.normalize()
P = df.pivot_table(index="date", columns="metric", values="value", aggfunc="last")
end = P["burn_address_balance"].dropna().index.max(); start = end - pd.Timedelta(days=90)
w = P[(P.index > start) & (P.index <= end)]
print("as-of", end.date(), "last rows:", {m: str(P[m].dropna().index.max().date()) for m in ms if m in P})
for m in ("pool_release_tokens", "emissions_tokens", "gross_burn_tokens"):
    print(m, round(w[m].sum(), 2) if m in w else "n/a")
circ = P["total_supply_gross"] - P["burn_address_balance"] - P["treasury_holding_tokens"] + P["ecosystem_holding_tokens"]
o = circ.loc[:start].dropna(); cl = circ.loc[:end].dropna()
print("opening", o.index.max().date(), round(o.iloc[-1], 2), "closing", cl.index.max().date(), round(cl.iloc[-1], 2))
nsc = cl.iloc[-1] - o.iloc[-1]; em = w["emissions_tokens"].sum(); b = w["gross_burn_tokens"].sum()
print("net supply change", round(nsc, 2), "emissions - burn", round(em - b, 2), "edge term", round(nsc - em + b, 2))
pot = (P["treasury_holding_tokens"] - P["ecosystem_holding_tokens"]).dropna()
print("Mining pot fall over Q0", round(pot.loc[:start].iloc[-1] - pot.loc[:end].iloc[-1], 2))
for m in ("ecosystem_holding_tokens", "noncirculating_holding_tokens"):
    s = P[m].dropna(); print(m, "fall over Q0", round(s.loc[:start].iloc[-1] - s.loc[:end].iloc[-1], 2))
'@ | python - | Out-File -Encoding utf8 logs\r42_geod_reconcile.txt
type logs\r42_geod_reconcile.txt
```

It should print:

- The as-of (2026-12-02 or 12-03) and each series' last row.
- emissions_tokens ≈ 10.77M, gross_burn_tokens ≈ 9.35M, net supply change ≈ +2.13M.
- An edge term ≈ +0.71M. Its size is what the last rows show: emissions_tokens ending a day or more before the stock
  reads.
- The Mining pot fall ≈ emissions + the edge (≈ 11.48M).
- ecosystem_holding_tokens falling 7,500,000 and noncirculating_holding_tokens falling 1,950,000 (the 9.45M unlock).

If the edge term is beyond about ±1M, paste it back.

**A2. Aerodrome: why the epoch read stopped on your store (read-only).**

```powershell
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for r in c.execute("SELECT date, value, source FROM metrics WHERE project='Aerodrome' AND metric='voter_rewards_onchain_usd' AND date >= '2026-10-01' ORDER BY date"):
    print(r)
for r in c.execute("SELECT ts, status, substr(message, 1, 300) FROM run_log WHERE source='aero_v3_epoch' AND ts >= '2026-11-19' ORDER BY ts"):
    print(r)
'@ | python - | Out-File -Encoding utf8 logs\r42_aero_epochs.txt
type logs\r42_aero_epochs.txt
```

It should print:

- Epoch rows 2026-10-22, 10-29, 11-05, 11-12 and 11-19 (source `aero_v3:epoch[N managers]`).
- The tier's run-log lines since 11-19. Expected: `failed … voter epoch: mainnet.base.org: gave up after 5 attempts:
  HTTP 429` (the cause above), or "the epoch tier's 200s were spent … the scan is saved".
- If BASE_RPC_URL is set on the laptop, the failure may instead name that host. Paste it back if it is neither.

**A3. Aerodrome: which Q0 epochs form the S13 line (read-only).**

```powershell
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
q = ("SELECT date, metric, round(value, 2), source FROM metrics WHERE project='Aerodrome' AND metric IN "
     "('voter_rewards_onchain_fees_usd','voter_rewards_onchain_bribes_usd','voter_rewards_onchain_bribes_issuer_usd') "
     "AND date >= '2026-08-28' ORDER BY date, metric")
for r in c.execute(q):
    print(r)
print("DefiLlama last day:", c.execute("SELECT max(date) FROM metrics WHERE project='Aerodrome' AND metric='holders_revenue_usd'").fetchone())
'@ | python - | Out-File -Encoding utf8 logs\r42_aero_s13.txt
type logs\r42_aero_s13.txt
```

It lists each epoch start in Q0 with its three reads.

- An epoch forms the S13 line when it has fees and incentives. A v3 epoch (from 10-22) also needs its issuer row. All
  7 of its days must be held by DefiLlama.
- The epochs missing a read are the rest of the $18.59M vs $29.67M gap.
- Paste the output back if a legacy epoch (source `aero_voter…`) between 09-04 and 10-15 is missing.

**L1. LONG: fill the 11-26 epoch (and any later complete one) through the same saved scan.**

```powershell
python archive_backfill.py --run --project Aerodrome --budget-min 30 | Out-File -Encoding utf8 logs\r42_aero_backfill.txt
Select-String -Path logs\r42_aero_backfill.txt -Pattern 'voter epochs|voter epoch'
```

It should print `Aerodrome voter epochs Aerodrome: 6 row(s) written over 1 epoch(s)` for the 2026-11-26 epoch. If run
on or after 2026-12-10, it reads 2 epochs. Re-run A2's first query: the new row is

`('2026-11-26', ≈1342823.4, 'aero_v3:epoch[321 managers]')`

with fees ≈ 1,327,463 and bribes ≈ 15,360. The price is DefiLlama's at the epoch end, the same timestamp as here.

- 12-03 itself is an incomplete epoch (12-03..12-09). It is read from 2026-12-10, and no row is written before then.
- From the next daily run the tier reads each new epoch itself.

Then run the usual rebuild (`python token_metrics.py`) and `python done_check.py --verbose`. Kill any process by its
PID only.
