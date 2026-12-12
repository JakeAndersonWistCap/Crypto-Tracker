# Weekend round, laptop block: the keyed fresh read (lane 1 c)

Run this in Windows PowerShell from the repo root on Monday, after the weekend merge and after your daily run of the day.
Paste the two lines one at a time or together. Nothing here writes to the store. No step takes the store lock.

## What each line does

- L1 reads CoinGecko's markets once for the 20 projects. It writes `logs\charlie_cg_markets.json`. That file is the
  CoinGecko side of the accuracy audit's outside sources. It takes a few seconds.
- L2 re-reads the last 7 stored days of the CoinGecko series behind the headlines: price, market cap and circulating
  supply, one history call per project through the adapter the daily run uses. It also checks today's circulating
  supply, total supply and FDV against the markets read. It takes about one minute. It prints counts and the days more
  than 2% off, and writes `logs\fresh_read_keyed.json`.

## What to expect

- L1 prints `projects read: 20 of 20`.
- L2 prints one line of counts. With a healthy store the line reads `more than 2% off: 0`.
- A stored day that is listed as OFF and marked "the newest stored day" can be honest. That row was a live read at
  run time and the re-read is the 00:00 UTC point of the same day. It heals on the next daily run.
- Aerodrome can list days between 2026-10-22 and 2026-11-24. CoinGecko's figures for AERO swung after the token
  migration. The audit doc names them.

## The lines

```powershell
python charlie_cg_markets.py 2>&1 | Tee-Object -FilePath logs\weekend_cg_markets.txt
python charlie_tools\fresh_read_keyed.py 2>&1 | Tee-Object -FilePath logs\weekend_fresh_read_keyed.txt
```

## What to send back

Upload the store as usual, with `logs\charlie_cg_markets.json`, `logs\fresh_read_keyed.json` and the two `.txt` logs.

## What this block does not re-read, and why

These keyed series are scans the daily run repeats over its own trailing window on every run. A second full scan
would spend the same quota again and prove little, so they are not in this block.

- Etherscan-family explorer scans: 27 series. Chainlink's Reserve inflow, node payments and three fee lines, Sky's
  Flapper buys and staking rewards, Pendle's gauge emissions, Morpho's and Fluid's reward claims, Ether.fi's cashback
  and buyback, Maple's Drips, Aethir's staker faucet.
- Alchemy log scans and keyed chain reads: 16 series. World Mobile on Base and BNB Chain, Aave's buy scan and stake,
  Aethir's burn and issuer wallets, the Ethereum Foundation wallets, Pendle's buyback contract.
- The keyed Solana endpoint: 9 series for Pyth and Solana. The beacon node read and the HyperEVM balance: 1 each.
- Etherscan's supply call: 2 series. It serves today's figure only. A past day cannot be asked again.
- NearBlocks: 1 series of NEAR balances. BigQuery: 2 series. No billed BigQuery this round.
