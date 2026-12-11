# R45k round (Jake 2026-12-11)

Every change was built on the dumps and on a copy of the live store uploaded on 2026-12-11. The live comparison is the pushed code before this round (b7b6089) on the store as uploaded, against this round's code on the same store with the three loads below applied.

## Laptop lines (PowerShell, from the repo folder)

Run them in this order. Quick reads come first and the long steps last. Each write takes the store lock with --wait 60 and stops with STORE LOCKED if the store is held.

```
git pull
Get-Content logs\store.lock -ErrorAction SilentlyContinue
python redact_store.py --wait 60
python redact_store.py --write --wait 60
python load_rows.py fixtures/r45k_pyth_unvested_rows.json --wait 60
python archive_backfill.py --run --project Plume --vault-fees-only --wait 60
python charlie_cg_markets.py
python token_metrics.py --wait 60
python key_check.py
```

- redact_store.py rewrites stored text to host names only. Line 3 is the dry run, line 4 the write, and the write exports the old text first. docs/r45k_keys.md explains it.
- load_rows.py adds Pyth's 445 replayed days, 2025-09-12 to 2026-11-30. It never overwrites a stored row.
- The Plume backfill writes the traced vault-fee series, which the revenue line now reads.
- charlie_cg_markets.py is the one read that needs your key: CoinGecko's markets for the 20 projects, written to logs/charlie_cg_markets.json. Send that file back and the CoinGecko columns of docs/charlie_check.csv get filled.
- The full run reads Sky's accounting, which holds the new revenue-less-savings-less-staking series. Until that read runs, a build without fetching shows Sky's revenue as n/a.
- key_check.py should end "KEY CHECK: CLEAN", apart from one line counting redact_store's export file. Delete that file afterwards.

## Live headline cells that moved (before to after, on the live store)

| Project | Cell | Before | After |
|---|---|---|---|
| Hyperliquid | Dilution % of market cap | 12.2% | 10.4% |
| Hyperliquid | Net holder yield | -6.9% | -5.1% |
| Uniswap | Holder revenue, annualised | $120.7m | $105.0m |
| Uniswap | Dilution % of market cap | 12.9% | 4.4% |
| Uniswap | Net holder yield | -10.0% | -1.5% |
| Sky | Revenue, annualised | $247.5m | $230.0m |
| Sky | FDV ÷ revenue | 3.8x | 4.1x |
| Plume | Revenue, annualised | waiting on data | $1.16m |
| Plume | FDV ÷ revenue | waiting on data | 71.5x |
| Pyth | Dilution % of market cap | waiting on data | 5.0% |
| Pyth | Data label | Thin | Thin, lumpy |
| Maple | Dilution % of market cap | 2.05% | 2.07% |

Price, market cap, FDV and free-float market cap move on no project. No other Data label moves.

## Frozen moves declared this round (on the dumps)

- tests/fixtures/frozen_moves_r45k_cg.json, 49 cells. 47 are the CoinGecko re-read on 8 projects: quarter trends, cells from 6 or 9 months ago, and the A2 and A3 keys one to three quarters back. 2 are Chainlink gap texts whose URL is now its host name.
- The lanes merged this round declared their own: Plume 17, Uniswap 10, Sky 5, Pyth 24, Hyperliquid 52, the part-quarter guard 28. Their docs list each with before and after: docs/r45i_lane_revd.md and docs/r45i_lane_dild.md.

## Answers

- **B1, CoinGecko.** Every one of the 1,043 rows in your plan held, in the dump, the old value your plan names. Your store now holds every new value. The fixture fixtures/r45g_cg_reread.json reproduces the write on the dumps.
- **B1, the four clean projects.** Maple, Pendle, Fluid and World Mobile were clean on your store because later reads, from 11-18 to 12-11, had already replaced their bad January to March rows. The dumps still hold the bad copies: Maple 26 days, Pendle 25, Fluid 42 and World Mobile 17. The re-read could not fix those copies, because it only writes where your store needs it.
- **B2, Plume.** Neither store holds Plume's gas as a stored series. The build forms it, and the revenue line reads it there. Over the 90 days to 12-09 on your store, fees are gas $6.75k, plus vault yield $3.13m, plus vault fees charged $277.4k. Revenue is gas plus the traced $277.2k, about $1.16m a year. It leaves out $235 from nBASIS, nCREDIT, nONRE, nREAH1 and nUSDGO+, named on the cell.
- **B3, Aerodrome.** The legacy voter's figures after the cutover are now logged with status "skipped" and the words "NOT stored". Your store holds 7 legacy rows of each illiquid series dated on or after 2026-10-22. Both series are now in v3_replaces, and the rows already stored are left as they are.
- **B4.** Six accepted losses, dated 2026-12-11. Each holds only while that project's dilution is blocked on a part quarter in the build being judged. The build records why it blocked each cell, and the allowance checks that record.
- **B5.** The line now reads "Team tokens still to release, as a share of circulating", with your hover note.
- **B6.** On your store neither Aethir nor World Mobile is blocked. Aethir's dilution reads 21.0% of market cap and World Mobile's 2.4%. The block came from the dumps' shorter history, so no backfill is needed.
- **B8.** The replay ran here against Solana's public RPC. It took about 50 minutes, mostly reading 912 account creation dates. You load the result with one command.
