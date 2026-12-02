# R41 laptop block

Run this in PowerShell 5.1 from the repo root. The order is: the quota fix, read-only checks, the approved store write, then the long run, done_check, and the re-dumps the freeze needs.

**STOP after step 4 if the `ledger` output shows NEAR's held days do NOT include 2025-12-02..2025-12-28.** Paste it back instead of going on. If R40's ledger bug made the Ethereum tier overwrite NEAR's held days, the daily run would bill about 202 GB again. For one run, `$env:TOKEN_METRICS_SKIP_NEAR_BQ = "1"` skips NEAR's BigQuery tier.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze
gcloud auth application-default set-quota-project near-data-510309
New-Item -ItemType Directory -Force logs | Out-Null
python near_p2p_history.py ledger
python near_p2p_history.py coverage
python near_p2p_history.py plan --fit
python wm_r41_store_check.py | Out-File -Encoding utf8 logs\r41_wm_check.txt
type logs\r41_wm_check.txt
python -c "import sqlite3; c=sqlite3.connect('file:metrics.db?mode=ro', uri=True); [print(r) for r in c.execute('SELECT source, MIN(date), MAX(date), COUNT(*) FROM metrics WHERE project=? AND metric=? GROUP BY source', ('Solana','gross_issuance_tokens'))]"
python solana_issuance_history.py --days 400
python solana_issuance_history.py --days 400 --write
python token_metrics.py
python r40_frozen_check.py
Select-String -Path .\coverage_audit.csv -Pattern 'sethfi_vault_assets|g6_sethfi'
python done_check.py --verbose > logs\done.txt
type logs\done.txt
python dump_fixture.py --project "World Mobile"
python exempt_dump.py --project "World Mobile"
python dump_fixture.py --project Solana
python exempt_dump.py --project Solana
python dump_fixture.py --project OriginTrail
python exempt_dump.py --project OriginTrail
python dump_fixture.py --project Aave
python exempt_dump.py --project Aave
python dump_fixture.py --project Pyth
python exempt_dump.py --project Pyth
git add fixtures/real_world_mobile.json fixtures/real_solana.json fixtures/real_origintrail.json fixtures/real_aave.json fixtures/real_pyth.json
git commit -m "R41: World Mobile, Solana, OriginTrail, Aave, Pyth dumps after the R41 run (as-of exempt, vintage run id)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01QjjkAGRRivLFCp5XzjAxYs"
git push origin claude/post-freeze
```

## What each line should print

1. **`gcloud auth application-default set-quota-project near-data-510309`** (item 14): `Credentials saved to file: [...\application_default_credentials.json]`, then `Quota project "near-data-510309" was added to ADC which can be used by Google client libraries for billing and quota.`
   - The "ADC has no quota project" warnings should stop on the next BigQuery call.
   - If it says the project lacks `serviceusage.services.use`, paste it back. The jobs still run, pinned to the same project.
2. **`near_p2p_history.py ledger`** (read-only): the shared BigQuery ledger by month and the December correction `r41-2026-12`: 119.4 + 201.99 + 5.16 + 18.11 = **344.66 GB**. Then NEAR's and Ethereum's held days, and December's room (about 501.5 GB).
   - NEAR's held days must include 2025-12-02..2025-12-28 (see STOP above).
3. **`near_p2p_history.py coverage`** (read-only): first day, last day, count and holes for `p2p_transfer_volume_usd`, `dex_volume_usd`, `price_usd`, `circulating_supply` and the settlement days, plus the run's start date and its forms-on dates.
   - The settlement run should start 2025-12-02.
   - NRR's forms-on date should be 2026-12-02 or 2026-12-03 (item 11).
4. **`near_p2p_history.py plan --fit`** (reads nothing): the plan on the corrected ledger.
   - December: 2 chunks (Nov and Oct 2025, about 467.5 GB).
   - Then Jan 3, Feb 3, Mar 4.
   - The floor 2024-12-10 and the A1 key both land at the March 2027 run.
5. **`wm_r41_store_check.py`** (read-only; a few minutes, it builds World Mobile twice from a temp copy):
   - The guard's inputs, including **`days missing: 0`** for `wm_recovery_mint_tokens` from 2026-09-20.
   - Whether `total_supply_gross` or option C ever formed.
   - How long circulating has been flat.
   - The before (R40) and after (R41) cells: Dilution (e), TOTAL DILUTION, Outflow (e), net holder yield, dilution % of market cap, with `*` on each that moved.
6. **The Solana issuance query** (read-only): one row, `solana_rpc:EpochRewards.total_rewards/epoch_days` from 2026-12-01.
   - If it reads otherwise, stop before the `--write` and paste it back.
7. **`solana_issuance_history.py --days 400`** (read-only) prints:
   - `epochs read 401 (702..1102+), holes []`
   - `days formed ~399: 2025-10-2x..2026-11-30, ~26.0M SOL`
8. **`--write`** (approved, decision 6): the same two lines, then `stored ~399 day(s) before 2026-12-01`.
9. **`token_metrics.py`** (LONG; today's portfolio run and rebuild):
   - NEAR's ledger lines now agree with each other.
   - `origintrail_chain` finishes under 360 s.
   - There is no "ADC has no quota project" warning.
10. **`r40_frozen_check.py`**: section 1 shows NEAR's built Subsidy cover and Leakage (ii) on the new (b) basis, which was 0.2046x and 0.7954 per the R40 check.
11. **The Ether.fi `Select-String`**: three VERIFIED reference rows, about −0.6%, −0.1% and −0.1%.
    - A `MISSING ... NOT ON THE REFERENCE'S BASIS` row means a day's lock is still mainnet-only. Paste it back.
12. **`done_check.py`**: NEAR, OriginTrail and Ether.fi should read READY.
    - NEAR's NRR may show "history filling - forms on 2026-12-0x" (grey, not counted).
    - OriginTrail's revenue growth reads BLOCKED, 2027-05-01.
    - Ether.fi's References are VERIFIED.
13. **The five re-dumps**: each prints `... marked asof_exempt; N run id(s) -> 20261013T211210Z-072f49`.
    - The World Mobile re-dump carries the new "LISTED BY DEFILLAMA, NOT USED — checked: ..." gap text. That clears `tests/test_round_g9::test_n3`, which the freeze's full gate runs.
    - If any prints REFUSED, don't commit; paste it back.

Kill any process by its PID only.
