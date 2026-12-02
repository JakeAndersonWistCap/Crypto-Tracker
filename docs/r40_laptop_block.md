# R40 laptop block

Run this in PowerShell 5.1 from the repo root. The read-only checks come first, then the store writes you approved, and the long runs last. Paste the whole output back.

## Notes before you run it

- **Which workbook done_check judges.** `done_check.py` judges whichever projects are in the workbook. This round, today's run is the plain daily run, `python token_metrics.py`. It fetches the projects in your `portfolio.txt` and rebuilds the workbook from them. done_check then judges your portfolio rather than all 31 projects. `--all` is what pulled Bitcoin, Canton, Render and the rest into this morning's done.txt, all of them STALE.
- **The as-of fix (item 2).** A `--no-fetch` build now dates itself to the newest day any in-scope project has a circulating reading, and logs `--no-fetch: as-of <date> — <why>`. A fetching run keeps today's date.
- **No Alchemy script for the World Mobile pre-exploit balances.** The public Ethereum archive answered from the cloud (snapshot block 26,016,081), so the mint-by-mint match is already in docs/r40_world_mobile_hack.md. `wm_r40_store_check.py` reads only your store: what World Mobile's recovery and total-supply series hold.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze
New-Item -ItemType Directory -Force logs | Out-Null
python r39_solana_store_check.py | Out-File -Encoding utf8 logs\r40_solana_check_before.txt
type logs\r40_solana_check_before.txt
python wm_r40_store_check.py
python r40_frozen_check.py
python solana_issuance_history.py --days 400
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
python token_metrics.py --project Solana
python -c "import sqlite3; c=sqlite3.connect('file:metrics.db?mode=ro', uri=True); [print(r) for r in c.execute('SELECT ts, source, status, substr(message,1,300) FROM run_log WHERE project=? AND message LIKE ? ORDER BY ts DESC LIMIT 6', ('Solana','%gross_burn_tokens%'))]"
python r39_solana_store_check.py | Out-File -Encoding utf8 logs\r40_solana_check_after.txt
type logs\r40_solana_check_after.txt
python r40_solana_burn_xcheck.py | Out-File -Encoding utf8 logs\r40_solana_xcheck.txt
type logs\r40_solana_xcheck.txt
python token_metrics.py
python r39_trac_store_check.py
python -c "import sqlite3; c=sqlite3.connect('file:metrics.db?mode=ro', uri=True); [print(r) for r in c.execute('SELECT metric, source, MIN(date), MAX(date), COUNT(*) FROM metrics WHERE project=? AND metric IN (?,?) GROUP BY metric, source ORDER BY metric, 3', ('Aave','total_supply','total_supply_coingecko'))]"
python r40_frozen_check.py
python done_check.py --verbose > logs\done.txt
type logs\done.txt
```

## What each line should print

1. **`r39_solana_store_check.py`** (before; it no longer crashes on Windows): Solana's series by source, then the audit Data rows.
   - `gross_burn_tokens` should still show only `artemis:burns_native`, 2020-03-16..2025-11-26. That is the baseline.
2. **`wm_r40_store_check.py`** (read-only, no network): World Mobile's row counts, sums and date ranges for these series:
   - the recovery series;
   - the buyback series;
   - `total_supply_gross`;
   - `total_supply`.

   It then lists the non-zero days of `wm_recovery_new_supply_tokens` and which sources `total_supply` comes from, which shows whether option C ever formed. This sizes item 1's "migration, not new supply" change on your store.
3. **`r40_frozen_check.py`** (read-only), three sections:
   1. NEAR's Subsidy cover and Leakage (ii), both as now and with (b) = validator rewards + MPC payouts.
   2. Ether.fi's lock and float rows. These show the old basis now; the daily run below stores the five-chain basis.
   3. The review-queue rows since 11-25 for GEODNET, Near and Uniswap. The Uniswap line decides its renewal.
4. **`solana_issuance_history.py --days 400`** (read-only): `epochs read …` and `days formed …`.
   - Its `--write` step is NOT in this block. Whether to store the Trillium issuance history is your decision; without it, Solana's outflow (b) fills from daily reads only, around 2027-03-01.
5. **The Aave row move** (approved write) prints `copied 9 deleted 9`.
   - `copied 8 deleted 9` is harmless: one day already had a `total_supply_coingecko` row.
6. **`archive_backfill.py --run --project Aave`** (approved, about 5 to 30 minutes):
   - first the PLAN, `Aave total_supply 0 of 455 days stored`;
   - then `archive ethereum -> USING <host>`;
   - then `RAN ...`, with `Aave total_supply 0 -> ~455`.

   A `REFUSED Aave/locked_tokens` line is expected (the stake is read by `fetch/aave_chain.py`). It must NOT say "address unverified": the token address is now verified against aave.com's address page.
7. **`token_metrics.py --project Solana`** (the burn fill; the guard fix makes the run store our leg):
   - The run-log query should show:
     - a `derive_history` line, `gross_burn_tokens: ~369 row(s) 2025-11-27..2026-11-30 re-derived ...`;
     - a `derived` line ending `the declared handover's later leg, from 2025-11-27 only`;
     - the artemis line `... only before 2025-11-27 ...`.
   - There must be no `NOT derived from revenue` line.
   - The store check afterwards should show two burn sources: artemis to 2025-11-26 (1,878 rows), then `derived:defillama_burned_fee_revenue/price` from 2025-11-27 to 2026-11-30.
   - **`r40_solana_burn_xcheck.py`:** the issuance − Δsupply cross-check, which prints from 2 stored days. Judge it from 8 days (about 2026-12-08); paste it again then.
8. **`token_metrics.py`** (LONG; today's fetch for your portfolio, then the rebuild):
   - `origintrail_chain (window=30, budget 360s)`, done in under 360 s, with **no** `FAILED origintrail_chain / OriginTrail: OriginTrail fee / reward logs` line.
   - Aave stores today's on-chain total (`chain:ethereum:token`).
   - Ether.fi stores `locked_tokens` on the five-chain basis.
9. **`r39_trac_store_check.py`**: `trac_publish_fees_tokens`, `fees_usd`, `revenue_usd`, `trac_staker_rewards_tokens`, `trac_staker_rewards_usd` and `trac_pca_schedule_tokens` show 30 rows each.
   - If it fails, the error now names each endpoint's own answer. Paste that line.
10. **The Aave query**: `total_supply` from `chain:ethereum:token:archive` (~455 rows from about 2025-09-03) and from `chain:ethereum:token` (from today), plus `total_supply_coingecko`.
11. **`r40_frozen_check.py`** (after the run): Ether.fi's `locked_tokens` should be about 113.6M shares and `locked_tokens_underlying` about 137.2M. Free float and lock rate should not move.
12. **`done_check.py`**:
    - The "circulating change does not cover every day" lines should be gone.
    - Aave should no longer show `FDV — STALE`; its net supply change reads BLOCKED, 2027-03-01.
    - Pyth's Payout ratio reads BLOCKED, 2027-01-31.
    - Solana's six STALE lines clear once its burn leg lands. Its unequal-coverage cells read BLOCKED with 2026-12-08 or 2027-01-31.

Kill any process by its PID only.
