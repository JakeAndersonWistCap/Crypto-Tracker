# R37: Ethereum settlement, the R20 seam and Artemis's P2P CSV (Jake 2026-12-01)

Inputs:
- Artemis "Ethereum - P2P Transfer Volume" CSV, uploaded by Jake. It runs 2015-08-07..**2026-08-25**, 4,036 days, and
  is not committed. Last five days, in $bn: 08-21 28.63, 08-22 10.29, 08-23 7.72, 08-24 24.28, 08-25 5.09.
- Artemis Settlement Volume (fixtures/real_ethereum.json).
- DefiLlama DEX and NFT for Ethereum, read 2026-12-01.

## What the seam will show once the fill runs

The seam's overlap is fixed at **2026-05-28..2026-08-25** (`SETTLEMENT_REBUILD["ethereum_rebuild"]["handover"]`).
Those days are already in Jake's store as the rebuild, and the gap is recorded there as **+6.77%** (rebuild above
Artemis, R20). The EthP2PBigQuery fill only adds days **after** the seam (2026-08-26 to yesterday). It doesn't touch
the overlap, so the label stays "rebuild +6.77% vs Artemis over the 90-day overlap 2026-05-28..2026-08-25", never
scaled. If the store's overlap rows differ from what R20 read, the store decides. The read-only store check in the
laptop block prints the overlap sums so this can be confirmed.

## The gap, split by leg from the CSV (overlap 2026-05-28..2026-08-25, 90 days each)

| Leg | Artemis | Ours (rebuild) | Gap |
|---|---|---|---|
| Settlement, total | $1,439.2bn | $1,536.6bn (implied by +6.77%) | **+6.77%** (store, R20) |
| P2P | **$1,339.4bn** (CSV; 93.1% of Artemis's settlement) | $1,436.3bn implied | **+7.2%, implied** |
| Non-P2P (Artemis settlement − P2P) vs DefiLlama DEX + NFT | $99.8bn | $100.3bn ($100.2bn DEX + $0.05bn NFT) | +0.5% |

So nearly all of the +6.77% comes from the P2P leg: our BigQuery P2P runs about 7% above Artemis's P2P. The DEX leg
agrees to 0.5%. The 7.2% is **implied** (store total minus the legs read here), not measured, because our BigQuery
P2P rows for the overlap are only in Jake's store. The laptop block reads them and prints the direct P2P-vs-P2P gap.

Drift, for the record: Artemis's P2P share of its own settlement rose from 0.80–0.89 (Sep 2025–Apr 2026) to 0.93
(Jun–Aug 2026). The 90-day overlap therefore sits on the high-P2P end, and a key formed across the seam compares a
rebuild year with an Artemis year (r19 plan, already said on the cell).

Artemis P2P, 365 days to 2026-08-25: $6,088.2bn.

## R38 (Jake's store, 2026-12-01)

- **Confirmed:** our BigQuery P2P (`eth_settlement:bigquery:p2p`, Artemis method rebuilt) is stored for every day
  2026-05-28..2026-11-29 (186 of 186). On the 90 common days with Artemis's P2P CSV it reads **$1,436.7bn vs
  $1,339.4bn = +7.27%**, as implied above (+7.2%). Artemis's `settlement_volume_usd` ends 2026-08-25.
- **`python token_metrics.py --seed eth_p2p_validation` is redundant now. It is dropped from the laptop block.**
  - It reads only the weeks with an unheld day (`EthP2PBigQuery.pieces`: complete Monday..Sunday weeks from
    2026-05-28 holding a day without an ETH row). With 186 of 186 days held there are none, and the validation
    window is already done.
  - So it would run two dry runs (free), read nothing (0 GB), and print the store-only weekly validation of the
    rebuild against Artemis's settlement to 2026-08-25 (every complete week within ±10%).
  - The routine daily run keeps doing the weekly top-up (the newest complete week).
