# R42 laptop block

Run this in PowerShell 5.1 from the repo root, in order. It is one block: the OriginTrail fills that finish the freeze, the R42 checks, and the R42b steps added on 2026-12-04 (U1, U2 and Plume's PL1 to PL6), then the R42c steps (Plume's PH1 to PH3, at the very end). The read-only checks come first (R1 to R11); the fills and long steps follow (L1 to L6). If you already ran R1 to L6, pull and run from the R42b marker; if you already ran PL6, pull and run from the R42c marker. If a line prints something other than what is listed below, stop and paste it back. Every write step carries `--wait 60`: if the scheduled daily run holds the store, the step waits up to 60 minutes for it instead of exiting 76 (STORE LOCKED). If a write step still prints STORE LOCKED, stop: do not dump or commit, because the dump would be taken without the fill (as 1dbfeb4 and 29b4c63 were on 2026-12-04).

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze
New-Item -ItemType Directory -Force logs | Out-Null
# ---- READ-ONLY CHECKS ----
# R1-R3. Hyperliquid TVL rows; Ether.fi fees and cashback; CoinGecko market cap per project
python -c "import sqlite3; c=sqlite3.connect('file:metrics.db?mode=ro', uri=True); [print(r) for r in c.execute('SELECT metric, date, ROUND(value), source FROM metrics WHERE project=? AND metric IN (?,?) AND date>=? ORDER BY metric, date', ('Hyperliquid','tvl_usd','protocol_tvl_usd','2026-11-30'))]"
python -c "import sqlite3; c=sqlite3.connect('file:metrics.db?mode=ro', uri=True); [print(r) for r in c.execute('SELECT metric, COUNT(*), MIN(date), MAX(date), ROUND(SUM(value)) FROM metrics WHERE project=? AND metric IN (?,?) AND date>? AND date<=? GROUP BY metric', ('Ether.fi','fees_usd','cash_cashback_usd_defillama','2026-09-04','2026-12-03'))]"
python -c "import sqlite3; c=sqlite3.connect('file:metrics.db?mode=ro', uri=True); [print(r) for r in c.execute('SELECT project, MAX(date), COUNT(*) FROM metrics WHERE metric=? AND source=? GROUP BY project ORDER BY project', ('market_cap_usd','coingecko'))]"
# 1. Uniswap: the (e) set and the distributor, daily, from 2026-10-01 (read-only)
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for r in c.execute("""SELECT date, metric, ROUND(value, 2), source FROM metrics WHERE project='Uniswap'
    AND metric IN ('noncirculating_holding_tokens','noncirc_merkle_distributor_tokens') AND date >= '2026-10-01'
    ORDER BY metric, date"""):
    print(r)
'@ | python -
# 2. Maple: total supply flat since the 10-09 mint; gross issuance 0 after 10-10 (read-only)
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for r in c.execute("""SELECT metric, MIN(value), MAX(value), MIN(date), MAX(date), COUNT(*) FROM metrics
    WHERE project='Maple' AND metric IN ('total_supply','gross_issuance_tokens') AND date >= '2026-10-10'
    GROUP BY metric"""):
    print(r)
print(c.execute("SELECT date, ROUND(value,2) FROM metrics WHERE project='Maple' AND metric='noncirculating_holding_tokens' AND date BETWEEN '2026-10-08' AND '2026-10-14' ORDER BY date").fetchall())
'@ | python -
# 3. Maple: every SYRUP mint and its path, and currentIssuanceRate() (read-only; uses the explorer key from .env, never printed)
python check_offline_items.py maple_syrup_mints
# R7. GEODNET Q0 reconciliation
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
# R8. Aerodrome: the stored epochs and the epoch tier's run-log lines since 11-19
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for r in c.execute("SELECT date, value, source FROM metrics WHERE project='Aerodrome' AND metric='voter_rewards_onchain_usd' AND date >= '2026-10-01' ORDER BY date"):
    print(r)
for r in c.execute("SELECT ts, status, substr(message, 1, 300) FROM run_log WHERE source='aero_v3_epoch' AND ts >= '2026-11-19' ORDER BY ts"):
    print(r)
'@ | python - | Out-File -Encoding utf8 logs\r42_aero_epochs.txt
type logs\r42_aero_epochs.txt
# R9. Aerodrome: which Q0 epochs form the S13 line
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
# R10. OriginTrail: the store before the fills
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
# R11. OriginTrail: the backfill plan (reads nothing from the network)
python archive_backfill.py --project OriginTrail
# ---- FILLS AND LONG STEPS ----
# L1. OriginTrail circulating catch-up (one CoinGecko call)
python token_metrics.py --catch-up --project OriginTrail --catch-up-days 60 --wait 60
# L2. OriginTrail locked-token backfill (LONG, up to ~30 minutes)
python archive_backfill.py --run --project OriginTrail --budget-min 40 --wait 60
# L3. OriginTrail: the check after both fills (read-only)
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
# L4. Aerodrome: fill the 2026-11-26 epoch (LONG)
python archive_backfill.py --run --project Aerodrome --budget-min 30 --wait 60 | Out-File -Encoding utf8 logs\r42_aero_backfill.txt
Select-String -Path logs\r42_aero_backfill.txt -Pattern 'voter epochs|voter epoch'
# L5. the daily run and rebuild (LONG), then done_check
python token_metrics.py --wait 60
python done_check.py --verbose > logs\done.txt
type logs\done.txt
# L6. OriginTrail re-dump, its check, commit and push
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
# ---- R42b (added 2026-12-04; if you already ran R1-L6, pull and run from here) ----
# U1-U2. READ-ONLY: Uniswap burn vs revenue, and Maple buyback vs revenue, on your store
python r42b_um2_store_check.py uniswap --asof 2026-12-03
python r42b_um2_store_check.py maple --asof 2026-12-03
# PL1. READ-ONLY: Plume's rows before the run
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for m in ("fees_native_tokens", "tvl_usd", "rwa_defillama_usd", "vault_fees_usd", "vault_supply_side_usd",
          "vault_revenue_usd_defillama", "vault_deposits_usd"):
    print(m, c.execute("SELECT COUNT(*), MIN(substr(date,1,10)), MAX(substr(date,1,10)) FROM metrics "
                       "WHERE project='Plume' AND metric=?", (m,)).fetchone())
'@ | python -

# PL2. THE RUN: Plume only. The first read of the three plume-vaults series stores 455 days of history.
python token_metrics.py --project Plume --wait 60 2>&1 | Tee-Object logs\r42b_plume_run.txt | Select-Object -Last 15

# PL3. READ-ONLY: what the run stored
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for m in ("vault_fees_usd", "vault_supply_side_usd", "vault_revenue_usd_defillama", "vault_deposits_usd"):
    print(m, c.execute("SELECT COUNT(*), MIN(substr(date,1,10)), MAX(substr(date,1,10)), ROUND(SUM(value)), "
                       "MIN(source) FROM metrics WHERE project='Plume' AND metric=?", (m,)).fetchone())
print("90 days to 2026-12-02:", c.execute(
    "SELECT COUNT(*), ROUND(SUM(value)) FROM metrics WHERE project='Plume' AND metric='vault_fees_usd' "
    "AND substr(date,1,10) BETWEEN '2026-09-04' AND '2026-12-02'").fetchone())
for r in c.execute("SELECT ts, status, substr(message,1,150) FROM run_log WHERE project='Plume' AND "
                   "(message LIKE '%plume-vaults%' OR message LIKE '%vault_deposits_usd%') ORDER BY ts DESC LIMIT 8"):
    print(r)
for r in c.execute("SELECT metric, reason, action, COUNT(*) FROM review_queue WHERE project='Plume' AND "
                   "metric LIKE 'vault_%' GROUP BY metric, reason, action"):
    print("review:", r)
'@ | python -

# PL4. READ-ONLY: Plume's rows in the workbook the run built
@'
import openpyxl
wb = openpyxl.load_workbook("token_metrics_audit.xlsx", read_only=True)
want = ("Plume|fees_usd", "Plume|vault_fees_usd", "Plume|fees_total_usd", "Plume|revenue_usd",
        "Plume|vault_revenue_usd_defillama", "Plume|vault_deposits_usd", "Plume|tvl_usd")
for row in wb["Data"].iter_rows(values_only=True):
    if row[0] in want:
        print(row[0], "| latest", row[8], "| now", row[9], "| Q0", row[11], "| source", str(row[6])[:50])
'@ | python -

# PL5. READ-ONLY: the done-check, Plume's lines
python done_check.py --verbose 2>&1 | Out-File -Encoding utf8 logs\r42b_done_check.txt
Select-String -Path logs\r42b_done_check.txt -Pattern "^done check|^Plume|^DONE CHECK" -Context 0,16

# PL6. THE RE-DUMP, its check, commit and push
python dump_fixture.py --project Plume
python exempt_dump.py --project Plume
python -c "import json; p=json.load(open('fixtures/real_plume.json', encoding='utf-8')); m=[r for r in p['metrics'] if r['metric'].startswith('vault_')]; print(p['meta']['asof'], bool(p['meta'].get('asof_exempt')), len(m), sorted({r['metric'] for r in m}))"
git add fixtures/real_plume.json
git commit -m "R42b: Plume re-dumped live after the vault wiring (plume-vaults fees, vault deposits)" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01QjjkAGRRivLFCp5XzjAxYs"
git push origin claude/post-freeze

# ---- R42c (added 2026-12-04; if you already ran PL1-PL6, pull and run from here) ----
git pull origin claude/post-freeze
# PH1. THE DEPOSITS HISTORY: Plume's own vault API, keyless, robots checked. Plume's deposits pass only, no archive read.
python archive_backfill.py --run --project Plume --deposits-only --wait 60 2>&1 | Tee-Object logs\r42c_plume_deposits.txt

# PH2. READ-ONLY: what PH1 stored
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
q = "FROM metrics WHERE project='Plume' AND metric='vault_deposits_usd'"
print("all", c.execute("SELECT COUNT(*), MIN(substr(date,1,10)), MAX(substr(date,1,10)) " + q).fetchone())
for r in c.execute("SELECT source, COUNT(*), MIN(substr(date,1,10)), MAX(substr(date,1,10)) " + q + " GROUP BY source"):
    print("by source", r)
print("2026-10-13", c.execute("SELECT ROUND(value, 2), source " + q + " AND substr(date,1,10)='2026-10-13'").fetchone())
'@ | python -

# PH3. THE SECOND RE-DUMP, its check, commit and push
python dump_fixture.py --project Plume
python exempt_dump.py --project Plume
python -c "import json; p=json.load(open('fixtures/real_plume.json', encoding='utf-8')); m=sorted((r['date'][:10], r['value']) for r in p['metrics'] if r['metric']=='vault_deposits_usd'); print(p['meta']['asof'], bool(p['meta'].get('asof_exempt')), len(m), m[0][0], m[-1][0], [round(v, 2) for d, v in m if d=='2026-10-13'])"
git add fixtures/real_plume.json
git commit -m "R42c: Plume re-dumped live after the deposits history (api.nest.credit tvl-history)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01QjjkAGRRivLFCp5XzjAxYs"
git push origin claude/post-freeze

# ---- R42c lane AE: Aerodrome's epoch scan (added 2026-12-04; pull first) ----
git pull origin claude/post-freeze
# AE1. READ-ONLY: how much of the 2026-11-26 epoch's saved log scan your cache holds, and the tier's run-log lines since 12-03
@'
import json, sqlite3
from fetch import aero_v3
from fetch.logcache import LogCache, stream_id
st = json.load(open("aero_migration.json", encoding="utf-8"))
f, dep, cr = st["voting_rewards_factory"].lower(), int(st["deploy_block"]), aero_v3.topic0("VotingRewardsCreated")
lc = LogCache()
fac = lc.load(stream_id("base", f, [cr], dep))
print("factory scan to", fac["scanned_to"], "managers", len(fac["events"]))
b0, b1 = 62_304_122, 65_328_121          # the 2026-11-26 epoch (Base blocks, from the run_log)
m = sorted({"0x" + e["topics"][2][-40:] for e in fac["events"] if e["blockNumber"] <= b1})
g = [m[i:i + 10] for i in range(0, len(m), 10)]
nf = aero_v3.topic0("NotifyFeesAmount")
done, full = 0, 0
for grp in g:
    s = lc.load(stream_id("base", ",".join(grp), [nf], b0))["scanned_to"]
    done += 0 if s is None else max(0, min(s, b1) - b0 + 1)
    full += s is not None and s >= b1
print(f"epoch 2026-11-26: {len(m)} managers, {len(g)} groups, {full} complete, {done / max(1, len(g) * (b1 - b0 + 1)):.1%} scanned")
try:
    c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
    for r in c.execute("SELECT ts, status, substr(message, 1, 260) FROM run_log WHERE source='aero_v3_epoch' AND ts >= '2026-12-03' ORDER BY ts"):
        print(r)
except sqlite3.Error as e:
    print("store:", e)
'@ | python -
# AE2. THE FILL: the same saved scan, continued with the backfill's 30 minutes (waits up to 60 min for a run holding the store)
python archive_backfill.py --run --project Aerodrome --budget-min 30 --wait 60 2>&1 | Tee-Object logs\r42c_aero_epoch.txt
Select-String -Path logs\r42c_aero_epoch.txt -Pattern 'voter epoch'
```

## What each step should print

Each lane's document has the full expected output. The short version:

**Read-only checks**

- **R1 Hyperliquid TVL.** `protocol_tvl_usd` about 7.3e9 and `tvl_usd` about 2.3 to 2.4e9 on 2026-11-30..12-02, both from `defillama`. Detail: `docs/r42_lane_he.md`.
- **R2 Ether.fi fees.** `cash_cashback_usd_defillama`: 89 rows, 2026-09-05..12-02, sum about 4,887,566. `fees_usd`: 89 rows, sum about 39,270,661. The difference is about $34,383,095.
- **R3 CoinGecko market cap.** One row per project, each ending 2026-12-02 or 12-03.
- **R4 Uniswap (e).** `noncirculating_holding_tokens` about 12.50M on 10-10, falling over 10-21..11-02 to about 0.24M, and about 0.21M by 12-03. Detail: `docs/r42_lane_um.md`.
- **R5 Maple supply.** `total_supply` min = max = 1267875000.0 since 10-10. `gross_issuance_tokens` max 0.0 or no rows.
- **R6 Maple mints.** The last MINT is 2026-10-09, 23,197,507.49 SYRUP, to the treasury. `currentIssuanceRate 0.000000 SYRUP/s`. This uses the explorer key from `.env`; it is never printed.
- **R7 GEODNET.** emissions about 10.77M, burn about 9.35M, net supply change about +2.13M, edge term about +0.71M. If the edge term is beyond about 1M either way, paste it back. Detail: `docs/r42_lane_ga.md`.
- **R8 Aerodrome epochs.** Epoch rows 2026-10-22 to 11-19, then the tier's run-log lines since 11-19. Expected: a failure naming `mainnet.base.org ... HTTP 429`, or "the epoch tier's 200s were spent".
- **R9 Aerodrome S13.** Each Q0 epoch with its three reads. Paste it back: the epochs missing a read are the rest of the $18.59M vs $29.67M gap.
- **R10 OriginTrail store.** `locked_tokens (2, '2026-12-02', '2026-12-03')` and `circulating days missing 2026-09-11..10-26: 37`. Detail: `docs/r42_lane_ot.md`.
- **R11 OriginTrail plan.** Ends with `OriginTrail staked TRAC OriginTrail/locked_tokens: 1 of 455 day(s) stored ...; 454 day(s) to read`.

**Fills and long steps**

- **L1 OriginTrail circulating.** `CATCH-UP OriginTrail/circulating_supply: 37 day(s) filled (2026-09-13, 2026-09-19..09-20, 2026-09-22..10-14, 2026-10-16..10-26), 0 left`. `NOT FILLED` or `HOLE` means stop.
- **L2 OriginTrail locked tokens.**
  - `162 row(s) written over 162 day(s) (2026-06-23..2026-12-01)`.
  - `base served by base-mainnet.g.alchemy.com` (your `.env` key; it is never printed).
  - `gnosis served by rpc.gnosischain.com` (keyless; Alchemy is not wired for Gnosis).
  - `COMPLETE FROM 2026-06-23`: the V10 storage did not exist before that day, so no earlier day is stored.
  - `time budget spent ...; re-run to continue` is harmless: run the same line again.
- **L3 OriginTrail check.** `locked_tokens 164 2026-06-23 2026-12-03 ['origintrail_chain:balanceOf']`, `holes []`, and `2026-10-13 locked 94767389.21 circulating 447274118.0 free float 352506728.79`.
- **L4 Aerodrome fill.** `Aerodrome voter epochs Aerodrome: 6 row(s) written over 1 epoch(s)`: the 2026-11-26 epoch, about $1,342,823. Run on or after 2026-12-10 it reads 2 epochs.
- **L5 the run and done_check.** The usual daily run. OriginTrail stays NOT READY on the regression guard until its new dump is in and the two placeholder headlines are decided.
- **L6 OriginTrail re-dump.** The dump check prints `circulating_supply 401 ... True` and `locked_tokens 164 2026-06-23 2026-12-03 True`. The commit carries `fixtures/real_origintrail.json` only. If `exempt_dump.py` prints REFUSED, don't commit; paste it back.

**R42b steps (added 2026-12-04)**

- **U1 Uniswap.** The decomposition of burned $ against revenue $ on your store: revenue about $27,782,004, holder value about $32,054,617, and about 82% of the gap as UNI in transit over the L1 bridges. Detail: `docs/r42b_lane_um2.md`.
- **U2 Maple.** Buyback ÷ revenue by month: 10% for July, 10% for August, 20% for September, 10% for October.
- **PL1.** The four `vault_` lines print `(0, None, None)` before the run.
- **PL2.** The Plume-only run. No traceback. Exit code 76 means another run holds the store; run it again when that ends.
- **PL3.** `vault_fees_usd` with about 454 rows from 2025-09-05 and `90 days to 2026-12-02: (90, 2988265.0)`; `vault_revenue_usd_defillama` sums to 0.0; `vault_deposits_usd (1, <today>, <today>, about 217000000.0, 'scrape:api.nest.credit')`.
- **PL4.** `fees_total_usd` Q0 = `fees_usd` Q0 + `vault_fees_usd` Q0, about $2.97M. `tvl_usd` stays the chain TVL, about 0.8M.
- **PL5.** Paste the Plume block of done_check back: it lists what still blocks a Plume freeze.
- **PL6.** The dump check prints `<today> True <about 1200> ['vault_deposits_usd', 'vault_fees_usd', 'vault_revenue_usd_defillama', 'vault_supply_side_usd']`. If `exempt_dump.py` prints REFUSED, don't commit; paste it back. Full expected output: `docs/r42b_lane_pl.md` section 9.

**R42c steps (added 2026-12-04)**

- **PH1.** Four lines, if PL2 and PH1 both run on 2026-12-04 UTC (PL2's snapshot is dated that day, so the history's window to 12-03 holds nothing yet; a later day moves every count and end date by a day each):
  - `Plume vault deposits Plume/vault_deposits_usd: 0 of 716 day(s) stored in 2024-12-18..2026-12-03; 716 day(s) to read — Σ tvl of the active vaults per UTC day, https://api.nest.credit/v1/vaults/tvl-history`.
  - `... 15 vault(s); same vault set: <today> history Σ <about 237,000,000> over 15 vault(s) vs stats totalTvl <the same> (0.0000% apart; tolerance 0.5%)`. A few thousandths of a percent is the API ticking between the two GETs.
  - `... 569 row(s) written over 569 day(s) (2025-05-14..2026-12-03) — source scrape:api.nest.credit:archive`. One fewer, with a hole in the range, for each day a snapshot already holds.
  - `NOT WRITTEN Plume/vault_deposits_usd: 147 day(s) (2024-12-18..2025-05-13) — outside the declared bound [10000000.0, 50000000000.0]`. Those are the days the vaults held under $10M. They are not stored, and the bound is not loosened.
  - Stop and paste it back on `NOT READ`, `not the snapshot's measuring point`, `REFUSED`, or any other `NOT WRITTEN` line. An `overlap <day>: stored snapshot ... vs history ...` line is information: the snapshot row stays as read.
- **PH2.** `all (570, '2025-05-14', '<today>')`. Two `by source` lines: `('scrape:api.nest.credit', 1, <PL2's day>, <PL2's day>)` and `('scrape:api.nest.credit:archive', 569, '2025-05-14', '2026-12-03')`. Then `2026-10-13 (190800550.3, 'scrape:api.nest.credit:archive')`.
- **PH3.** `wrote dumps\real_plume.json ...` and `... marked asof_exempt ...` as in PL6. The check prints `2026-12-04 True 401 2025-10-30 2026-12-04 [190800550.3]` if dumped on 2026-12-04: the dump keeps 400 days, so the deposits start 400 days before the dump (400 history rows plus the snapshot). The commit carries `fixtures/real_plume.json` only. If `exempt_dump.py` prints REFUSED, don't commit; paste it back. Detail: `docs/r42c_lane_ph.md`.


**R42c lane AE (added 2026-12-04)**

- **AE1.** `factory scan to <a block of 12-03 or later> managers 321` (or a few more), then `epoch 2026-11-26: 321 managers, 33 groups, <k> complete, <p>% scanned`, then the run-log lines. A failed line now reads `... in manager group <g> of 33 (groups 1-<g-1> complete; group <g> at block X of 65,328,121): <p>% of the scan is saved ...`. A later line at a lower block in a later group is progress. `factory scan to None` means this cache never ran the epoch tier; AE2 then starts the scan from the beginning. AE1 reads nothing from the network and writes nothing.
- **AE2.** `Aerodrome voter epochs Aerodrome: 6 row(s) written over 1 epoch(s)`: the 2026-11-26 epoch, `voter_rewards_onchain_usd` about $1,342,823 (fees about $1,327,463, bribes about $15,360). The 2026-12-03 epoch is not complete before 2026-12-10, so it is not read today. If a daily run already stored 11-26, AE2 prints `0 row(s) written over 0 epoch(s)` and AE1's run-log shows the `ok` line instead. Exit 75 or 76 after the wait means a run still holds the store: run AE2 again when it ends. A line `voter epoch 2026-11-26: its log scan ... is complete and saved, but its prices could not be read (...)` means coins.llama.fi refused: nothing is lost, run AE2 again after the wait it names. Detail: `docs/r42c_lane_ae.md`.

Kill any process by its PID only.
