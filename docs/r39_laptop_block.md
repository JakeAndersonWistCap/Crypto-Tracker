# R39 laptop block

Run this in PowerShell 5.1 from the repo root. The quick read-only checks come first and the long fetch comes last. Paste the whole output back.

Two Aave scripts are too long to repeat here. They live in docs/r39_aave.md section 6: the store check and the stkAAVE read.

**Not included (it needs your approval first).** Aave's step that moves CoinGecko's `total_supply` rows to `total_supply_coingecko`, followed by `archive_backfill.py --run --project Aave`. Both are in docs/r39_aave.md section 6.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze
New-Item -ItemType Directory -Force logs | Out-Null
python r38_review_rows.py --days 3
python wm_selfmint_recipients.py
python r39_solana_store_check.py | Out-File -Encoding utf8 logs\r39_solana_check.txt
type logs\r39_solana_check.txt
python r39_trac_store_check.py
python -c "import sqlite3; c=sqlite3.connect('file:metrics.db?mode=ro', uri=True); [print(r) for r in c.execute('SELECT metric, substr(source,1,24), MIN(date), MAX(date), COUNT(*) FROM metrics WHERE project=? AND metric IN (?,?,?,?,?,?,?,?,?) GROUP BY metric, substr(source,1,24) ORDER BY metric', ('Pyth','total_supply','pyth_unvested_tokens','circulating_supply','locked_tokens','actual_buyback_tokens','revenue_usd','price_usd','pyth_mint_supply_tokens','pyth_unvested_genesis_tokens'))]"
python archive_backfill.py --project Aave
python dump_fixture.py --project Pyth
python exempt_dump.py --project Pyth
python dump_fixture.py --project Aave
python exempt_dump.py --project Aave
git add fixtures/real_pyth.json fixtures/real_aave.json
git commit -m "R39: Pyth and Aave dumps (as-of exempt, vintage run id)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01QjjkAGRRivLFCp5XzjAxYs"
git push origin claude/post-freeze
$env:TOKEN_METRICS_BUDGET_ORIGINTRAIL_CHAIN = "900"; python token_metrics.py --project OriginTrail
python r39_trac_store_check.py
python token_metrics.py --no-fetch --all
python done_check.py --verbose > logs\done.txt
type logs\done.txt
```

## What each line should print

1. **`r38_review_rows.py --days 3`**: the stored rows behind the twelve expired review answers (docs/r39_show_me.md F1).
   - Paste any GEODNET, Near or Uniswap lines.
   - Aethir circulating must still read 20,128,764,593 before row 3 can be renewed.
   - It renews nothing.
2. **`wm_selfmint_recipients.py`** (Alchemy, key never printed):
   - every Base self-mint by 0x03fb…0254;
   - each recipient in full, marked MATCHES or NOT FOUND against docs/r39_show_me.md F4;
   - the minter's balance.
   - It wires nothing.
3. **`r39_solana_store_check.py`**: Solana's series by source range, the audit Data rows, and the reader's holder-value, burns-on-float, dilution and float-pressure cells with their comments.
   - This answers A1 (why the live holder value stops at 2025-11-26) and A2 (the source of the live BLOCKED on burns on float).
4. **`r39_trac_store_check.py`** (first run): each OriginTrail series' row count and first and last date, or NO ROWS, then the tier's fetch status and its last 8 run-log lines.
   - Expected: NO ROWS, and a run-log line showing the `origintrail_chain` tier timed out (its budget is 240 s; it took 507 s from the cloud).
5. **The Pyth one-liner**: one tuple per (metric, source prefix, first day, last day, count).
   - The first `pyth_chain` day of `total_supply` and `pyth_unvested_tokens`, plus 90 days, is the real clear-by date for D1 and D2.
   - If that day is later than 2026-12-02, the 2027-03-02 date moves with it.
6. **`archive_backfill.py --project Aave`** (plan only, reads nothing): the Aave days held out of 455.
7. **The dumps**: each prints `... marked asof_exempt; N run id(s) -> 20261013T211210Z-072f49`.
   - If either prints REFUSED, do not commit. Paste the output instead.
8. **OriginTrail fetch** (LONG, about 9 minutes): the run log should show `origintrail_chain` ok, `locked_tokens` about 95.5M TRAC, and about 4 days of fees.
   - If it still runs out of time at 900 s, paste the message. Raising the 240 s budget in code is your decision.
9. **`r39_trac_store_check.py`** (second run): 1 `locked_tokens` row for today and about 4 rows of each flow series.
10. **`token_metrics.py --no-fetch --all`** (LONG), then **`done_check.py`**: READY or NOT READY per project.
    - Solana, OriginTrail, Aave and Pyth should read READY, or show only BLOCKED cells with dates from 2026-12-08 on.
    - The stale warnings are not blockers.
