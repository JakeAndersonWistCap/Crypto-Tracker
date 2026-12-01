# Solana history — R36 lane 2 (Jake 2026-11-30)

Settlement, burns and issuance get their history; the circulating and stake cells get a cross-check. Config:
`config.ARTEMIS_SERIES`, `SOLANA_ISSUANCE_HISTORY`, `SOLANA_STAKE_XCHECK`, `SOLANA_CIRC_XCHECK`, Solana's
`settlement_rebuild`, `settlement_gap` and `series_handover` (the R36 lane 2 block at the end of config.py). Dump:
`fixtures/real_solana.json` (still `asof_exempt`; run ids kept on the 2026-10-13 vintage, as in R24; `meta.r36_note`).

## Sources

| Series | Source | Days stored | Status |
|---|---|---|---|
| `p2p_transfer_volume_usd` | Artemis "Solana - P2P Transfer Volume" CSV (`data/artemis/`), `artemis:p2p_transfer_volume (CSV export, Jake 2026-11-30)` | 2,149, 2020-10-07..2026-08-25, no hole | measured; **stops 2026-08-25** |
| `dex_volume_usd` | DefiLlama `/overview/dexs/solana` totalDataChart, re-read in full 2026-11-30 | 1,878, 2021-10-02..2026-11-25 (holes 2021-10-03, 10-04, 12-09: not served) | measured (NOT Artemis spot) |
| `settlement_volume_usd` | DEX + P2P on the days both hold (`_rebuilt_settlement_view`, NEAR's view); NFT not read | 1,786, 2021-10-02..2026-08-25 | derived |
| `gross_burn_tokens` | Artemis "Burns Native" CSV before 2025-11-27, then our own read (DefiLlama burned-fee revenue ÷ price, R24) — a declared handover, never on one day | 1,878 Artemis (2020-03-16, then 2020-10-07..2025-11-26) + 364 ours | measured / derived |
| `solana_burn_artemis_tokens` | the whole Artemis burn file — the cross-check of our read; never summed | 2,246 (2020-03-16, then 2020-10-07..2026-11-29) | cross-check |
| `gross_issuance_tokens` | Trillium `epoch_data/{epoch}` (keyless, CC BY 4.0, "Fueled By Trillium"): validator + delegator inflation rewards paid per epoch, spread over the epoch's block-time span, summed per UTC day — then our own EpochRewards read from 2026-11-26 | 415 days 2025-10-07..2026-11-25 (epochs 860..1100) + 1 own | measured (paid rewards), per-day allocation by time |

Not used anywhere: the Chain Spot Volume and Total Economic Activity exports (Jake).

The Artemis burn file reads 0 on 204 days, 2020-03-17..2020-10-06. Every Solana block burns half its base fees,
vote transactions included, so a 0 there means the day was not indexed. It is unknown, never 0, and is not stored.
Artemis's other Solana series start 2020-10-07.

## Key numbers (Solana-only build, as of 2026-11-30)

- **Settlement, trailing 365 days to 2026-08-25: $3.987T** (P2P 67.6%, DEX 32.4%). The 365-day sum first forms on
  2022-12-09, after DefiLlama's last missing DEX day (2021-12-09). It forms on every day from then to 2026-08-25.
  NRR on settlement is 1.45% at 2026-08-25.
- **After 2026-08-25 the P2P leg is a labelled gap: "P2P source pending: Artemis stopped 2026-08-25".** It is never 0
  and never carried forward. The A1 key (settlement per token, 1-year change) reads that gap. Even at 2026-08-25 it
  could not form: circulating supply starts 2025-11-27 (CoinGecko's 365 days), so 2025-08-25 has no circulating figure.
- **Burns cross-check** over the 364 days both hold (2025-11-27..2026-11-25): our read 254,206 SOL against Artemis's
  266,838 SOL, a ratio of **0.953** (ours 4.7% lower). Over the last 90 days the ratio is 0.967. Per day it runs from
  0.78 to 1.08 (median 0.95). The build's overlap check uses a ±10% tolerance per day and says NOT PASSED. The two
  are different measuring points of one burn: Artemis counts SOL burned, while ours converts DefiLlama's USD at the
  day's price. They are never summed.
- **Issuance**: 23,656,042 SOL over the 365 days 2025-11-26..2026-11-25. Per day it went from about 71,700 SOL
  (October 2025, 2-day epochs) to 57,440 SOL (November 2026). Our own EpochRewards read for epoch 1096 (61,874.88 SOL)
  is 0.23% above Trillium's paid total for that epoch (61,735.39 SOL). The difference is reward budget that was not
  paid out, so it was never minted.
- **Net supply change, 365 days (issuance − burns), 2025-11-26..2026-11-25: +23,401,141 SOL** (23,656,042 −
  254,901). Both legs cover all 365 days. The burn leg holds 364 days of our own read plus 1 Artemis day (2025-11-26),
  so it is the stitched series.
- **Circulating**: getSupply.circulating on 2026-11-30 is 592,540,379 SOL. CoinGecko shows 592.54M, which matches.
  This is a cross-check only, and the cell keeps the issuer's figure.
- **Total Staked (Native)** is a cross-check only and is not stored. Artemis on 2026-11-26 shows 423,701,485 SOL
  against our getVoteAccounts read of 423,675,927 (−0.006%). On 2026-11-29 Artemis shows 424,553,872 against a
  live read of 424,590,317 on 2026-11-30 (+0.009%).

## Why Trillium for issuance (the RPC routes weighed)

- `getInflationReward` works per account, so a year of the network total means every stake account in every epoch.
- The EpochRewards sysvar holds only the latest epoch, which is our forward read.
- Since partitioned rewards (SIMD-0118), an epoch's stake rewards are paid over hundreds of blocks, and `getBlock`
  returns each block in full: tens of thousands of large calls a year.
- `getSupply` serves no past values.
- Trillium serves one record per epoch, keyless. A year takes about 240 calls.

Backfill or refresh: `python solana_issuance_history.py --days 400 [--write]`. It writes only days before our own
first stored read.

## Decisions for Jake

1. **P2P after 2026-08-25.** Recommend asking Artemis whether the P2P series was retired: Ethereum's P2P stopped on
   the same day. Until then the gap stays. The alternative, a BigQuery rebuild of Solana P2P, was priced as unverified
   in docs/r24_solana_settlement.md.
2. **A1 key history.** Recommend no action until P2P resumes. Circulating history before 2025-11-27 can be read
   keyless (CoinGecko `/coins/solana/history`, market cap ÷ price, one call a day). That would let the key form at a
   past end date, but it would still be stale.
3. **Burn handover tolerance.** Recommend keeping ±10% per day and NOT PASSED as the honest description. Our read
   runs 4.7% below Artemis over the year.

## R37 — why the burns overlap reads NOT PASSED at a 0.953 sum ratio (Jake 2026-12-01)

The check (`build_workbook.handover_overlap`, the same one every declared handover uses) is **per day, worst day**:
it passes only if at least `min_days` (30) common days exist AND **every** common day's gap is within ±10%. The 0.953
is the ratio of the two 364-day SUMS, which the check never tests. On the 364 common days (2025-11-27..2026-11-25):
mean daily gap −4.77% (sd 3.65 pts), **20 days outside ±10%**, worst −22.16% on 2026-02-05 (others: 01-31 −17.2%,
10-26 −14.7%, 02-22 −14.5%, 01-18 −13.7%). The outliers cluster on volatile-price days, which fits our leg's basis
(DefiLlama's USD ÷ the day's price) against Artemis's SOL count.

Not a bug. Checked: (1) the dates line up. Same-day comparison gives the tightest fit (worst 22.2%, 20 days out);
shifting ours a day either way makes it much worse (worst 49.7% / 76.2%, 77–78 days out). (2) By month our sum is
0.928–0.991 of Artemis's, rising over time (Nov-2026 0.991). (3) The worst 7-day window is −12.0%.

Fix made: only the cell text. The Solana spec sets `report_sums`, so the cell now also says the sum ratio, the mean
daily gap and how many days broke ±10%, and that the test is per day. The ±10% bound, the per-day rule and the
NOT PASSED verdict are unchanged.
