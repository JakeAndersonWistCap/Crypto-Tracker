# R36 — Ethereum and Solana settlement after Artemis (stalled 2026-08-25)

Read 2026-11-30 from the cloud session. No store writes, no BigQuery call (no login here), no Dune.

## Step 0 — what the repo's dumps hold (NOT the live store: it is on Jake's machine)
| Chain | Series | Source | First | Last |
|---|---|---|---|---|
| Ethereum | settlement_volume_usd | artemis:settlement_volume (CSV export) | 2025-09-08 (dump cut) | 2026-08-25 |
| Ethereum | dex_volume_usd | defillama:dexs:ethereum | 2025-09-08 | 2026-10-12 |
| Solana | dex_volume_usd | defillama:dexs:solana | 2025-10-22 | 2026-11-25 |
| Solana | settlement / P2P | none stored (R24: labelled gap) | — | — |

Ethereum after 2026-08-25 is already decided (G10-4, confirmed R20): BigQuery rebuild (fetch/eth_settlement.EthP2PBigQuery,
tier eth_p2p_bigquery) joined to Artemis with a labelled seam, "+6.77% vs Artemis over 2026-05-28..2026-08-25", never
scaled. Its pieces are 9.48 GB a week on Jake's dry runs; 2026-08-26..2026-11-29 is 14 weekly pieces, about 133 GB.

## Step 1 — free sources
| Source | Works | Coverage | Granularity | Terms for a published leaderboard | Limits |
|---|---|---|---|---|---|
| Coin Metrics Community (TxTfrValAdjUSD / TxTfrValUSD) | NO | eth: only TxTfrCnt in the community tier ("not available with supplied credentials" for TxTfrValAdjUSD); sol: no transfer metric; usdc_eth, usdt_eth, pyusd_eth, dai: TxTfrCnt only; usdc_sol, usdt_sol: no transfer metric | daily | community tier is non-commercial (CC BY-NC); not usable for a published product without a licence | none hit |
| DefiLlama DEX by chain | YES | Solana 2021-10-02..2026-11-30 (1,883 days); Ethereum 2018-11-02..2026-11-30 (2,951 days) | daily | free API, attribution | none hit |
| BigQuery crypto_ethereum | not tested here | — | — | Google public dataset | dry runs need Jake's login |
| Flipside free tier / Coinbase CDP SQL | not tested here | — | — | need a free key (Jake's sign-up) | — |
| BigQuery crypto_solana_mainnet_us | not tested here | — | — | Google public dataset | dry runs need Jake's login |

DefiLlama Solana DEX on the Artemis odd days ($B): 02-15 3.961, 02-16 3.311, 02-17 3.163; 02-24 3.303, 02-25 3.222,
02-26 2.836; 05-04 2.269, 05-05 2.075, 05-06 2.217; 06-16 2.258, 06-17 2.454, 06-18 2.175; 09-16 2.827, 09-17 2.618,
09-18 3.571. No step down at 02-16, no zero on 02-25 or 09-17, no spike on 05-05 or 06-17: those Artemis features are
Artemis's own, not the market's. The Artemis spot series itself is not in the repo, so the ratio is not computed here.

## Step 2 — calibration: NOT RUN
The Artemis P2P CSVs are in Jake's Downloads folder, which this session cannot read, and no free P2P value source works
from here. Nothing passed, so nothing is wired (step 3 skipped).

## Update (Jake's uploads, 2026-11-30): Solana Artemis CSVs
Read from the five uploaded Solana exports (not committed: Artemis data stays on Jake's machine).
- **P2P Transfer Volume:** 2020-10-07..2026-08-25, 2,149 days, no zero or empty day, nothing after 08-25. Last five days
  10.574 / 5.928 / 4.569 / 9.458 / 8.502 $B.
- **TEA vs P2P + Chain Spot Adjusted:** NOT equal to the cent on this export. On all 215 overlap days
  (2026-01-23..08-25) TEA exceeds P2P + spot by $0.6M-$7.9M (a small third component, probably NFT), and on 2026-08-25
  TEA is $361.3M BELOW the sum (that day's TEA looks partial).
- **Spot: DefiLlama vs Artemis Chain Spot Adjusted** (median ratio by month): Jan 1.41, Feb 1.75, Mar 2.14, Apr 0.69,
  May 0.65, Jun 2.39, Jul 2.58, Aug 2.27, Sep 2.06, Oct 1.94, Nov 1.78. Not a steady scale: the two series measure spot
  differently, so DefiLlama is used for the whole history (Jake's rule), never joined to Artemis spot.
- **Solana settlement history available now:** Artemis P2P + DefiLlama DEX share 2021-10-02..2026-08-25. After 08-25 the
  P2P leg needs a new source (CDP, then Flipside, then BigQuery from December); none is reachable from this session yet.
