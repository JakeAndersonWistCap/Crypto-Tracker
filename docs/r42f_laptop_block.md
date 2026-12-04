# R42f laptop block: Plume's Coinbase price reference, then the Plume re-dump

Jake's item 4 (2026-12-04): "Plume subsidy cover CHECK: name exactly what is missing and which existing source can fill it. No new methods. If one exists, put the fix in the next laptop block so Plume doesn't freeze with a hole we can fill."

Run this in PowerShell 5.1 from the repo root, in order, after lane FF (R42f) is merged into `claude/post-freeze`. If a line prints something other than what is listed below, stop and paste it back.

**What it does.** Plume's SUBSIDY COVER is CHECK (inputs) on the fixture build. Its price reference has no completed day on or before the build's as-of (2026-10-13). The on-chain pool rows (`price_usd_onchain`) start 2026-11-18. R42f declares Coinbase's `PLUME-USD` for Plume (`config.CREDIBILITY_XREF["coinbase_product"]`). The existing Coinbase reader (`fetch/xref.py`, tier `xref`) then reads 100 days of daily candles on its first read for that product, which reaches back past 2026-10-13. No new reader and no new method. Plume is not frozen.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze
New-Item -ItemType Directory -Force logs | Out-Null

# S0. READ-ONLY: no scheduled run holds the store. Prints the lock holder if one does; then the scheduled task's state.
if (Test-Path logs\store.lock) { "LOCK HELD:"; Get-Content logs\store.lock } else { "store free (no logs\store.lock)" }
Get-ScheduledTask | Where-Object { $_.TaskName -like "*daily*" -or $_.TaskName -like "*token*" } | Select-Object TaskName, State | Format-Table -AutoSize

# F1. One Plume run. Its xref tier reads PLUME-USD's first 100 days of Coinbase candles.
python token_metrics.py --project Plume --wait 60 2>&1 | Tee-Object logs\r42f_plume_run.txt | Select-Object -Last 15
Select-String -Path logs\r42f_plume_run.txt -Pattern 'price_usd_coinbase'

# F2. READ-ONLY: the Coinbase rows, and the build's as-of day against CoinGecko's price.
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
print(c.execute("SELECT MIN(substr(date,1,10)), MAX(substr(date,1,10)), COUNT(*) FROM metrics WHERE project='Plume' AND metric='price_usd_coinbase'").fetchone())
for d in ("2026-10-12", "2026-10-13"):
    r = dict(c.execute("SELECT metric, value FROM metrics WHERE project='Plume' AND metric IN ('price_usd','price_usd_coinbase') AND substr(date,1,10)=?", (d,)).fetchall())
    cb, cg = r.get("price_usd_coinbase"), r.get("price_usd")
    print(d, "coinbase", cb, "coingecko", cg, "gap %", None if not (cb and cg) else round((cb / cg - 1) * 100, 3))
'@ | python -

# F3. The Plume re-dump (Plume is not frozen, so exempt_dump allows it), then commit and push.
python dump_fixture.py --project Plume
python exempt_dump.py --project Plume
git add fixtures/real_plume.json
git commit -m "R42f: Plume dump after the PLUME-USD Coinbase read (as-of exempt, vintage run id); SUBSIDY COVER's price reference reaches 2026-10-13" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01QjjkAGRRivLFCp5XzjAxYs"
git push origin claude/post-freeze
```

## What each line should print

1. **S0**: `store free (no logs\store.lock)`. If it prints `LOCK HELD`, F1's `--wait 60` waits up to an hour for that run.
2. **F1**: the run's last lines, then a line like `price_usd_coinbase: 100 day(s) of PLUME-USD daily OPEN; HISTORY: asked from 2026-08-2x, first candle 2026-08-2x — the whole range is served`.
   - If it says `not listed on Coinbase Exchange (HTTP 404)`, stop and paste it back. On 2026-12-04 the product read `status: online`.
3. **F2**:
   - Line 1: about `('2026-08-2x', '2026-12-0x', ~100)`.
   - 2026-10-12: Coinbase about 0.02272, CoinGecko 0.0226965, gap about +0.10%.
   - 2026-10-13: Coinbase about 0.02114, CoinGecko 0.0211164, gap about +0.11%.
   - A gap over 2% on either day: stop and paste it back. The row's tolerance is 2%.
4. **F3**: the re-dump prints `... marked asof_exempt; N run id(s) -> 20261013T211210Z-072f49`.
   - If it prints REFUSED, don't commit. Paste it back.

After the re-dump, the fixture build's Credibility judges Plume's price on Coinbase on 2026-10-13. That is `in_price`, which `@price` takes before `in_price_onchain`. SUBSIDY COVER's inputs then all have a reference. The on-chain row stays beside it, as information.

Kill any process by its PID only.
