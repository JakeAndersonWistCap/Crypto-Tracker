# R42 lane HE: Hyperliquid, Ether.fi, Leaderboard prep

DefiLlama was read without a key on 2026-12-03 from api.llama.fi with the User-Agent `token-metrics-check/1.0`. defillama.com/robots.txt says `Allow: /`, and api.llama.fi serves no robots.txt. The routes read were `/protocol/hyperliquid`, `/protocols`, `/v2/chains`, `/v2/historicalChainTvl/Hyperliquid L1`, `/overview/fees` and `/summary/fees/{slug}?dataType=…` for the Ether.fi parent and its four children.

The builds use `project_freeze._build` on all dumps at the 2026-10-13 as-of. One build ran on HEAD b056cbc and one on this change. The config is one block at the end of config.py: `ROUND 42 — LANE HE`.

## Task 5: Hyperliquid TVL ($2.34B against $7.31B)

**Cause.** The two figures measure different things.

- **The $2.34B is `tvl_usd`.** It is DefiLlama's chain TVL for "Hyperliquid L1" (config `defillama_chain`). It read $2.370B on 12-01 and $2.385B on 12-02.
  - It counts DeFi deposited in apps on HyperCore and HyperEVM, in DefiLlama's default view. That view leaves out bridges, CEXs and liquid staking.
  - It includes Hyperliquid's own Earn (about $1.48B), HLP (about $0.16B) and spot book (about $0.11B). It also includes third-party apps such as HyperLend and Morpho.
  - It does **not** include the Hyperliquid Bridge. The bridge holds about $5.6B of USDC that traders deposit from Arbitrum as margin.
- **The $7.31B is `protocol_tvl_usd`.** It is DefiLlama's parent listing "Hyperliquid" (`/protocol/hyperliquid`). That listing is Bridge $5.63B + Earn $1.48B + HLP $0.16B + Spot Orderbook $0.11B, on Arbitrum and Hyperliquid L1. It read $7.36B on 12-02. This is the exchange's own TVL.

**Which figure is right.** For this cell, $2.34B is right. Business "TVL" copies Master's "TVL ($) — chain for A1 names, protocol otherwise". Under G11 C4 that column shows the chain TVL for an A1 name that is a chain. Hyperliquid is A1 and `is_chain`. The protocol TVL is already shown beside it on A1 as "Detail — Protocol TVL".

**Defect found.** On Business, the cells next to "TVL" chose their series by the **primary** archetype (`reader._tvl_metric`). Hyperliquid's primary archetype is A3, so these cells read `protocol_tvl_usd` while "TVL" itself showed the chain TVL. The affected cells were "TVL change, selected period" and Summary's "What changed". Hyperliquid was the only project where the two rules differ.

**What changed.**
1. `reader._tvl_metric` now uses Master's rule: `tvl_usd` for an A1 name that is a chain, `protocol_tvl_usd` otherwise. The constant-price and start-of-window cells say "by design" under the same rule.
2. Hyperliquid's `metric_labels` now label both series:
   - `tvl_usd` says what the chain TVL counts and that it leaves out the Bridge.
   - `protocol_tvl_usd` says it is the parent listing, made of Bridge, Earn, HLP and Spot.
3. Master's TVL column has a `note_fn` that puts the project's TVL label on the cell. Business copies that comment.

So the Business "TVL" cell now says on hover what $2.34B measures. Before this change the comment only said "Chain TVL for an A1 chain, protocol TVL otherwise". No other project has a TVL label, so no other cell's comment changes.

**Before and after.** The build at the 2026-10-13 as-of moved four cells, all Hyperliquid. No other frozen project moved a cell.

| cell | before | after |
|---|---|---|
| reader\|Business\|TVL change, selected period | 0.413338645 (protocol) | 0.802189116 (chain, = A1 "TVL change, selected period") |
| reader\|Business\|TVL change at constant prices | not wired | by design |
| reader\|Business\|TVL change, start-of-window prices | not wired | by design |
| reader\|Summary\|What changed | … TVL +41% · | … TVL +80% · |

**Declared moves.** All four are declared with `declare_later_move("Hyperliquid", …, "2026-12-03")` in the R42 block (`_R42_HL_TVL_WHY`). Against the baselines, the only undeclared move left is a Pyth cell, and it is **not from this lane**. It already fails on HEAD b056cbc without this change. The cell is `audit|A3 Revenue Buyback|Actual buyback Q0 (tokens) — observed`. Its text changed from "n/a — Data: review — …" to "n/a — Data: no value in this window — …".

## Task 6: Ether.fi fees over 90 days ($34.38M against $39.87M, −14%)

**Cause.** DefiLlama's figure is the gross parent `ether.fi` over 90 days, 09-04..12-02. Ours differs in two ways, and together they explain the gap to the dollar:

1. **The cashback is taken out (by definition).** Ours is the S13 FEES line `fees_net_cashback_usd`, set by R14 decision 7 and R15 (`FEES_NET`, `MASTER_FEES_OVERRIDE`). It is the parent's `dailyFees` **less** the Cash cashback paid to card users. That cashback is `etherfi-cash-liquid` `dailySupplySideRevenue`. DefiLlama books it as fees, but it is a payment to card users.
2. **The window is one day shorter (design).** The build's Q0 is (as-of − 90, as-of]. On the 2026-12-03 build, today's row is not stored because it is a partial day. So ours covers 89 days, 09-05..12-02, and DefiLlama's 90 days include 09-04.

DefiLlama's figures by slug, read 2026-12-03:

| slug | dailyFees 09-04..12-02 | 09-05..12-02 |
|---|---|---|
| ether.fi (parent) | 39,873,654 | 39,270,661 |
| ether.fi-stake | 28,676,267 | 28,281,411 |
| etherfi-cash-liquid | 10,775,040 | 10,572,046 |
| ether.fi-liquid | 246,871 | 242,419 |
| etherfi-borrowing-market | 175,476 | 174,785 |
| cash cashback (cash-liquid dailySupplySideRevenue) | 5,018,177 | 4,887,566 |

The four children sum to the parent on every day, with no leg missing and no leg counted twice.

- Ours = 39,270,661 − 4,887,566 = **34,383,095**. This matches Jake's $34.38M.
- The gap to $39.87M is 5,490,559. That is the cashback (4,887,566) plus the day 09-04 (602,993).

**Which figure is right.** Ours is right by the project's definition. FEES excludes the card cashback, as Jake decided in R14 decision 7. The 89-of-90-day coverage is the build-wide read lag for today's unstored partial day (PR1.S1), and it is not specific to Ether.fi.

**What changed.** Nothing. No defect was found, so there are no declared moves. A comment in the R42 block records the numbers.

## Task 7: Leaderboard prep (report only)

**Where CoinGecko's market cap lives.**
- It is stored under `market_cap_usd` with source `coingecko`.
- At read time, `build_workbook._market_cap_views` moves those rows to `market_cap_usd_coingecko`. It then recomputes `market_cap_usd` as price × our circulating (`derived:price_x_circulating[…]`).
- Master already shows both columns: "Market cap ($)" and "Market cap — CoinGecko ($, cross-check: price x CoinGecko's circulating)".
- `metrics_dictionary` names it "Market cap — CoinGecko".
- No other series holds CoinGecko's market cap.

**Coverage.** All 20 dumps hold CoinGecko `market_cap_usd` rows up to their own as-of. All 17 frozen projects show a number in both Master columns on the build:

| project | ours ÷ CoinGecko |
|---|---|
| Aerodrome | 2.00 |
| GEODNET | 1.81 |
| Pendle | 1.62 |
| Uniswap | 1.42 |
| Morpho | 1.38 |
| Hyperliquid | 1.36 |
| Fluid | 1.20 |
| Aethir | 1.20 |
| Maple | 1.09 |
| Aave | 1.04 |
| Chainlink, Ethereum, World Mobile | 1.00 |
| Near | 0.998 |
| Ether.fi | 0.997 |
| Sky | 0.997 |
| Pyth | 0.97 |

OriginTrail, Plume and Solana are not frozen, but they also hold the CoinGecko rows.

So the two can sit side by side. The note should not claim that ours is always higher: four projects read 0.97–0.998. For those the gap is CoinGecko counting tokens our circulating excludes, or a one-day timing difference between price and supply.

**Draft note (one line):** "CoinGecko's market cap is price × CoinGecko's circulating supply; ours is price × our circulating, which counts locked, staked and treasury tokens as circulating, so ours is usually higher (up to 2x for Aerodrome)."

## Laptop (PowerShell 5.1, repo root, read-only)

```powershell
python -c "import sqlite3; c=sqlite3.connect('file:metrics.db?mode=ro', uri=True); [print(r) for r in c.execute('SELECT metric, date, ROUND(value), source FROM metrics WHERE project=? AND metric IN (?,?) AND date>=? ORDER BY metric, date', ('Hyperliquid','tvl_usd','protocol_tvl_usd','2026-11-30'))]"
python -c "import sqlite3; c=sqlite3.connect('file:metrics.db?mode=ro', uri=True); [print(r) for r in c.execute('SELECT metric, COUNT(*), MIN(date), MAX(date), ROUND(SUM(value)) FROM metrics WHERE project=? AND metric IN (?,?) AND date>? AND date<=? GROUP BY metric', ('Ether.fi','fees_usd','cash_cashback_usd_defillama','2026-09-04','2026-12-03'))]"
python -c "import sqlite3; c=sqlite3.connect('file:metrics.db?mode=ro', uri=True); [print(r) for r in c.execute('SELECT project, MAX(date), COUNT(*) FROM metrics WHERE metric=? AND source=? GROUP BY project ORDER BY project', ('market_cap_usd','coingecko'))]"
```

What each line should print:

1. **Hyperliquid TVL.** `protocol_tvl_usd` about 7.3e9 and `tvl_usd` about 2.3–2.4e9 on 2026-11-30..12-02, both from `defillama`. The 12-02 values should be about 7,360,000,000 and 2,384,516,611.
2. **Ether.fi fees.**
   - `cash_cashback_usd_defillama`: 89 rows, 2026-09-05..2026-12-02, sum about 4,887,566.
   - `fees_usd`: 89 rows, same dates, sum about 39,270,661.
   - The difference should be $34,383,095, give or take a few thousand dollars if DefiLlama restated a day after it was read. If `fees_usd` shows 90 rows with a 2026-12-03 row, today's partial day was stored. Paste that output back.
3. **CoinGecko market cap.** One row per project, each with MAX(date) of 2026-12-02 or 2026-12-03. Any project missing, or ending earlier, does not have CoinGecko's market cap for the leaderboard.
