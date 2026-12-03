# Freeze laptop block

Run this in PowerShell 5.1 from the repo root, in order. It has three parts:

1. **Ethereum P2P** (item 5): rebuilds the held days from the rows already in your store. No BigQuery client is created and nothing is queried.
2. **OriginTrail** (decision 2, option C): moves CoinGecko's stored totals aside, backfills the chain total supply, then re-dumps.
3. **Solana**: fills the 44 missing circulating days from CoinGecko, then re-dumps with the full history.

If any line prints something other than what is listed below, stop and paste it back.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze
python eth_p2p_state_rebuild.py
python eth_p2p_state_rebuild.py --write
python eth_p2p_state_rebuild.py
python near_p2p_history.py ledger
@'
import sqlite3
c = sqlite3.connect("metrics.db")
n = c.execute("""INSERT OR IGNORE INTO metrics (date, project, metric, value, source, tier, fetched_at)
    SELECT date, project, 'total_supply_coingecko', value, source, tier, fetched_at FROM metrics
    WHERE project='OriginTrail' AND metric='total_supply' AND source='coingecko'""").rowcount
d = c.execute("DELETE FROM metrics WHERE project='OriginTrail' AND metric='total_supply' AND source='coingecko'").rowcount
c.commit(); print("copied", n, "deleted", d)
'@ | python -
python archive_backfill.py --run --project OriginTrail --budget-min 30
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
for r in c.execute("""SELECT metric, source, MIN(date), MAX(date), COUNT(*) FROM metrics WHERE project='OriginTrail'
    AND metric IN ('total_supply','total_supply_coingecko') GROUP BY metric, source ORDER BY metric, 3"""):
    print(r)
'@ | python -
python dump_fixture.py --project OriginTrail
python exempt_dump.py --project OriginTrail
python token_metrics.py --catch-up --project Solana --catch-up-days 60
python dump_fixture.py --project Solana --days 2460
python exempt_dump.py --project Solana
@'
import json, collections
d = json.load(open("fixtures/real_solana.json", encoding="utf-8"))
first = collections.defaultdict(lambda: "9999")
for r in d["metrics"]:
    first[r["metric"]] = min(first[r["metric"]], r["date"][:10])
print("rows", len(d["metrics"]))
for m in ("dex_volume_usd", "p2p_transfer_volume_usd", "gross_burn_tokens"):
    print(m, "from", first[m])
days = sorted({r["date"][:10] for r in d["metrics"] if r["metric"] == "circulating_supply"
               and "2026-07-15" <= r["date"][:10] <= "2026-10-13"})
print("circulating 2026-07-15..10-13:", len(days), "of 91 days")
'@ | python -
git add fixtures/real_origintrail.json fixtures/real_solana.json
git commit -m "FREEZE: OriginTrail dump with the chain total supply; Solana dump with the catch-up circulating and full history (as-of exempt, vintage run id)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01QjjkAGRRivLFCp5XzjAxYs"
git push origin claude/post-freeze
```

## What each line should print

**Ethereum P2P (item 5)**

1. **`eth_p2p_state_rebuild.py`** (read-only) prints three lines:
   - `store: N day(s) of Ethereum p2p_transfer_volume_usd from eth_settlement:bigquery:p2p, 2026-05-28..2026-12-01`. In R38 your store held 186 of 186 days for 2026-05-28..11-29, and the 12-02 run added days up to 12-01.
   - `state: M held day(s), last 2026-11-25`: the gap you saw.
   - `to add (stored but not held): K — 2026-11-24, 2026-11-26, 2026-11-27, ..., 2026-12-01`.
   - A day is added only when the store holds a row from this tier's own BigQuery read. A day the store holds only from Artemis's CSV is never added.
2. **`--write`**: the same three lines, then `saved: K day(s) added to eth_p2p.store_held; held now N, last 2026-12-01`.
3. **The read-only line again**: `to add (stored but not held): 0`.
4. **`near_p2p_history.py ledger`**: Ethereum's held days now end on 2026-12-01, with no hole on 11-24. The month's billed total is unchanged, because the rebuild books no bytes.

**Why this happened.** Before R41, the NEAR and Ethereum tiers each saved their whole copy of the shared state file, so the last writer won. The 12-02 run stored the rows, but NEAR's save then wrote back a copy without Ethereum's new days. R41's merge-on-save prevents this from now on; the rebuild only restores what that bug lost.

**What the added days do.** They count as read, so the next weekly turn won't bill them again. They are never re-valued, because the state holds no token answer for them, so each stored row stands exactly as it was read.

**OriginTrail (decision 2, option C)**

5. **The row move** (a store write, the same move as Aave's in R40): `copied 11 deleted 11`.
   - These are CoinGecko's daily totals, 2026-09-11..12-02. Your dump holds exactly these 11 rows; a later run may have added one more.
   - They stay in the store as `total_supply_coingecko`, CoinGecko's figure kept beside ours as the cross-check, as for the 14 on-chain-first projects.
   - `copied 10 deleted 11` would mean one day already had a `total_supply_coingecko` row. That is harmless: the copy is INSERT OR IGNORE.
6. **`archive_backfill.py`** prints:
   - the PLAN, with `OriginTrail total_supply 0 of 455 days stored`;
   - `archive ethereum -> USING <host>`: your keyed Ethereum endpoint, the one Aave's backfill used;
   - `RAN ...s. Days stored in the last 455, before -> after:` with `OriginTrail total_supply 0 -> ~455`.
   - It must NOT print `address unverified`. That was the refusal; this round verifies the address.
7. **The read-only check** prints two lines:
   - `('total_supply', 'chain:ethereum:token:archive', '2025-09-0x', '2026-12-0x', ~455)`. Every value should be 500,000,000.
   - `('total_supply_coingecko', 'coingecko', '2026-09-11', '2026-12-02', 11)`.
   - There should be no `total_supply` line with source `coingecko`.
8. **The OriginTrail re-dump** prints `wrote dumps\real_origintrail.json ...`, then `... marked asof_exempt; N run id(s) -> 20261013T211210Z-072f49`. If it prints REFUSED, don't commit; paste it back.

**Solana**

9. **`token_metrics.py --catch-up --project Solana --catch-up-days 60`** prints this line:
   `CATCH-UP Solana/circulating_supply: 44 day(s) filled (2026-09-13, 2026-09-19..09-20, 2026-09-22..10-14, 2026-10-16..11-02), 0 left`.
   - Each filled day is CoinGecko's market cap divided by its price, the series' own measuring point.
   - It may also print a `volume_usd` line for a recent day, and archive lines for the chain series.
   - Any `HOLE` or `NOT FILLED` means a day was not filled; paste it back.
10. **The Solana re-dump** uses `--days 2460`, back to 2020-03-16, because the R36 history is older than the default 400 days. It prints `wrote dumps\real_solana.json — metrics N, ...` with N at least 15,773 (the old dump's count), then the `asof_exempt` line.
11. **The Solana check** prints:
    - `rows` of at least 15,773;
    - `dex_volume_usd from 2021-10-02`, `p2p_transfer_volume_usd from 2020-10-07` and `gross_burn_tokens from 2020-03-16`;
    - `circulating 2026-07-15..10-13: 91 of 91 days`.

    If any of these reads differently, don't commit; paste the output back.

Kill any process by its PID only.
