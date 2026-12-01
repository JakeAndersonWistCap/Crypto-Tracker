# R37 laptop block (PowerShell 5.1, repo root). Quick steps first, long steps last. Paste the whole output back.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze
python r37_store_check.py --eth-p2p-csv "$env:USERPROFILE\Downloads\Ethereum - P2P Transfer Volume.csv"
python near_p2p_history.py gaps
python solana_bq_freshness.py
python wm_bnb_usdt_trace.py
python -m fetch.wm_chain --history 2026-09-08 --history-eth 2026-09-30
python dump_fixture.py --project Aave
python exempt_dump.py --project Aave
python dump_fixture.py --project Pyth
python exempt_dump.py --project Pyth
git add fixtures/real_aave.json fixtures/real_pyth.json
git commit -m "R37: Aave and Pyth dumps (as-of exempt, vintage run id)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01QjjkAGRRivLFCp5XzjAxYs"
git push origin claude/post-freeze
python token_metrics.py --seed eth_p2p_validation
python token_metrics.py --no-fetch
New-Item -ItemType Directory -Force logs | Out-Null
python done_check.py --verbose > logs\done.txt
type logs\done.txt
```
