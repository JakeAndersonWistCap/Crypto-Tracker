# Weekend round, lane AUDIT-PREP: the accuracy audit's tools, run on the "before" build (2026-12-12)

Worktree branch `worktree-agent-a4c1a343002412b07`, from `claude/post-freeze` at fec5861. Not pushed.

This lane built everything lane 1 needs that does not depend on the supply rule. It changed no build code.
The follow-up lane reruns the tools on the build after the SUPPLY merge and on Monday's store.

## 1. Decisions for Jake

Each has options and a recommendation. Bugs that need no decision are in section 4.

**D1. How to value a row that holds several days.**
Ethereum's fee burn of 2026-12-04 to 12-06 is one stored row, dated 12-06. The run did not read on 12-04 and 12-05.
The build values its 3,485 ETH at the 12-06 price of $1,328. ETH was $1,614 on 12-04.
DefiLlama values the same three days at $6.96m. Ours reads $4.63m.
That one row is the whole gap to DefiLlama: revenue for 90 days reads $21.3m against $23.6m.
Revenue (annualised) reads $87.3m and FDV ÷ revenue 2,025x. With the three days at DefiLlama's value they read about $97m and 1,830x.
- Option a. Value a several-day row at the mean price of the days it holds. It moves Ethereum's 90-day revenue by 2.0%. It closes a fifth of the gap. Hyperliquid, GEODNET and Sky move by under 1.2%.
- Option b. Where the run missed a day, fill Ethereum's burn from DefiLlama's daily burned fees, as the series did before 2026-11-30. It closes the gap.
- Option c. Leave it. The gap heals only when the three days leave the window on 2027-03-06.
- Recommendation: b for Ethereum's burn, and a as the rule for every other several-day row.

**D2. Pyth's holder value yield reads 2.2% from a part window.**
The cell annualises 41 days of Council buybacks. The holder revenue beside it is held back as "waiting on data" under your R45l rule. Net holder yield is held back too.
- Option a. Hold the yield back as well, until a full window forms on about 2027-01-27.
- Option b. Keep the yield and say on the cell that it covers 41 days.
- Recommendation: a. One row should follow one rule.
On the supply rule's 90-day market cap the yield would read 1.5%, not 2.2%.
Your Council scan of 2026-12-11 covers 375 days. If Monday's store holds it, the window is full and this question closes by itself. The store copy used here holds 41 days.

**D3. Aethir's holder revenue (annualised) and its yield use two windows.**
Holder revenue (annualised) reads $0.29m. It divides 39 days of burn by 89 days, because the 50 days before the burn went live count as zeros.
Holder value yield is measured since the burn went live on 2026-11-02.
- Option a. Annualise holder revenue since 2026-11-02 too. It would read $0.66m, and the cell would say "since 2026-11-02".
- Option b. Leave it and label the cell.
- Recommendation: a.

**D4. Aerodrome's CoinGecko circulating during the token migration.**
After the merger of 2026-10-22 CoinGecko's circulating for AERO fell from 1,004M to 273M and came back to about 770M by 2026-11-19.
Twelve stored days from 11-04 to 11-17 read between 273M and 363M. CoinGecko's market cap reads 0 on 16 stored days. Twenty days of the window hold no CoinGecko row at all.
The build's market cap is price times this circulating, so the average market cap of the window reads $514m.
With 770M on the migration days it would read about $551m. Holder value yield of 19.6%, dilution of 36.7% and net holder yield of -17.2% are each about 7% too large in size.
- Option a. Accept CoinGecko's rows as they are.
- Option b. Re-read CoinGecko's history for those days on the laptop and overwrite them if CoinGecko now serves sane figures, as R45g did for January to March.
- Option c. Declare the span and read our own view on those days, as GEODNET's static span is declared.
- Recommendation: b first. Monday's laptop block shows what CoinGecko serves now. If it still serves the low figures, c.

**D5. GEODNET under "CoinGecko for every project".**
CoinGecko held a static 462M for GEODNET until 2026-10-29. The build reads our own figure on those 47 days under a span you approved on 2026-12-08.
If the supply rule drops that span, the average market cap falls and the ratios jump by 36%: holder value yield 4.7% to 6.5%, dilution 10.6% to 14.5%.
- Option a. Keep the declared span. The Review Queue flag you asked for covers it.
- Option b. Read CoinGecko's 462M on those days.
- Recommendation: a. This is the SUPPLY lane's call. I flag it because the recomputation shows the size.

**D6. The Glossary says FDV is "price times every token that will ever exist". The build uses the total supply.**
The column note says "price × the total supply". Hyperliquid's FDV is price times 948M, not the 1bn cap. Ethereum and Aerodrome have no cap.
- Recommendation: reword the Glossary line to "price times the total supply". A wording change for lane 2.

**D7. Fees (annualised) in docs/charlie_check.csv is the 90-day cell × 365 ÷ 90.**
Revenue and holder revenue are annualised by the days the line covers. Fees should be too.
- Recommendation: lane 2 builds the fees row from `docs/accuracy_audit.csv`, which uses the covered days.

## 2. Effect on the live headline cells

None. This lane changes no build code, no config and no stored row. Every figure below is read from the "before" build.

## 3. The ten numbers I trust least

All on the "before" build: fec5861 on your store of 2026-12-11.

| # | Number | Reads | Why |
|---|---|---|---|
| 1 | Aerodrome dilution % of market cap, holder value yield, net holder yield | 36.7%, 19.6%, -17.2% | The average market cap rests on CoinGecko's circulating during the token migration: 12 days at a third of the real figure and 20 days missing. See D4. The largest leg, (b), is not recomputed. |
| 2 | Aethir holder value yield, dilution, net holder yield | 0.9%, 21.0%, -20.1% | Bug W2: a 39-day numerator over a 90-day average market cap. Circulating also moves from 25.5bn to 20.1bn under the supply rule, and CoinGecko's figure has not moved for 90 days. |
| 3 | Ethereum revenue (annualised) and FDV ÷ revenue | $87.3m, 2,025x | D1: one three-day burn row valued at its last day's price. DefiLlama reads $95.9m. |
| 4 | Aerodrome revenue (annualised) and FDV ÷ revenue | $93.9m, 7.5x | Bug W1: 84 days of weekly epochs annualised over 90. On 84 days it reads $100.6m. DefiLlama reads $100.0m. |
| 5 | Aethir revenue (annualised) and FDV ÷ revenue | $7.4m, 15.1x | Bug W1 again. The line is also inferred from a fee rate, and its last week ends 2026-11-30. |
| 6 | Chainlink revenue (annualised) and FDV ÷ revenue | $59.2m, 119x | The Reserve is paid once a week. Revenue holds 13 payments in 89 days and the fees line 12. Bug W4. On the same days as fees they read $55.1m and 128x. DefiLlama's own 90 days read $57.8m. |
| 7 | Pyth holder value yield and dilution % of market cap | 2.2%, 5.0% | 41 days of buybacks over an 11-day average market cap. On the supply rule's 90-day market cap they read 1.5% and 3.3%. See D2. |
| 8 | Uniswap revenue (annualised) | $105.0m | The input is DefiLlama's. The UNI arriving at the dead address, at each day's price, reads $120.7m. The 12.9% is not reconciled. |
| 9 | GEODNET holder value yield and dilution | 4.7%, 10.6% | They depend on which circulating is read before 2026-10-30. See D5. |
| 10 | Sky revenue (annualised) and FDV ÷ revenue | $230.0m, 4.1x | Block Analitica's three complete months, less Savings and Staking. DefiLlama's trailing 90 days read $168.7m and 5.6x. Two definitions, 36% apart. No third source. |

Close behind: Morpho's dilution of 18.7%, one modelled leg with no outside source. OriginTrail's revenue of $5.1m, a schedule with no outside source.

## 4. Bugs found in the build

This lane fixed none of them. The follow-up lane fixes them after the SUPPLY merge and declares the moves.

**W1. A weekly line is annualised over 90 days though its rows hold 84.**
- Evidence. Aerodrome's three S13 lines hold 12 epoch rows in the window, dated 2026-09-17 to 12-03. Each row is 7 days. The audit Data tab gives them 90 covered days. Aethir's weekly network revenue is the same: 12 rows, 90 covered days.
- The reader says revenue is "scaled to a year by the days the series covers". A daily line is annualised over its own days since PR1.S1. A weekly line still uses the span rule in `build_workbook._window_coverage`.
- Size. Each annualised figure is 6.7% low. Aerodrome revenue $93.9m should read $100.6m. Aethir revenue $7.42m should read $7.95m.
- Proposed fix. For a series whose declared granularity is weekly, read the last 13 whole epochs, 91 days, as a monthly line reads three whole months. Lane 2 already labels Aerodrome's 30-day change as "28 days in whole epochs". The smaller fix is to count 7 days a row.
- Frozen cells it would move. Aerodrome: All projects "Revenue (annualised)", "Holder revenue (annualised)", "FDV ÷ revenue", "Free-float cap ÷ holder revenue". Aethir: All projects "Revenue (annualised)" and "FDV ÷ revenue", and every cell that divides Aethir's weekly customer revenue by its covered days, the Networks rank key among them. The freeze compare will give the full list.

**W2. Aethir's since-burn yields divide by the wrong average market cap.**
- Evidence. Audit CP "HOLDER VALUE YIELD", "DILUTION, % OF MARKET CAP" and "NET HOLDER YIELD" on Aethir's row read the `_sinceburn` series, 39 days from 2026-11-02, and divide by `Data.q0[market_cap_usd]`, the average of all 90 days.
- The reader says "the average market cap over the same days". Over the 39 days the market cap averages $97.4m. Over the 90 days it averages $120.6m.
- Size. Holder value yield 0.91% should read 1.12%. Dilution 21.0% should read about 26.0%. Net holder yield -20.1% should read about -24.9%.
- Proposed fix. Form the average market cap over the since-burn days and divide by it.
- Frozen cells it would move. Aethir: All projects and Compare "Holder value yield", "Dilution % of market cap", "Net holder yield", the three audit CP cells and their two spreads over the T-bill.

**W3. A several-day row is valued at the price of its last day.** This is D1. It needs your choice before a fix.
- Frozen cells it would move for Ethereum: Compare "Revenue, 90 days" and "Holder revenue, 90 days", All projects "Revenue (annualised)", "Holder revenue (annualised)", "FDV ÷ revenue", "Free-float cap ÷ holder revenue", "Holder value yield", "Net holder yield".

**W4. Chainlink's fees read below its revenue.**
- Evidence. Compare "Fees, 90 days" reads $13.59m and "Revenue, 90 days" $14.43m. The reader defines revenue as a part of fees.
- Cause. Both lines are the weekly payment into the Reserve. Fees is DefiLlama's figure and ends 2026-12-09 with 12 payments. Revenue is the on-chain inflow and ends 2026-12-10 with 13 payments. A payment of $1.15m falls between the two last days.
- Proposed fix. Add Chainlink to the same-days rule that Hyperliquid, Uniswap, Near, Ether.fi and Plume already use. All three lines then end on 2026-12-09.
- Frozen cells it would move. Chainlink: Compare "Revenue, 90 days" $14.43m to $13.28m and "Holder revenue, 90 days" the same. All projects "Revenue (annualised)" and "Holder revenue (annualised)" $59.2m to $55.1m. "FDV ÷ revenue" 119x to 128x. "Free-float cap ÷ holder revenue".

**Smaller things, no headline moves.**
- Fluid's stored fees and revenue for 2026-12-09 are a part day: $55,039 against $123,828 at the source now. The build already holds that day back as provisional. The next run heals it.
- NEAR's weekly lockup read last finished on 2026-11-19. It is 22 days old where 7 are allowed. Under the supply rule it only feeds the free float.
- Aerodrome's stored max supply is the 2.127bn declared at the upgrade. The on-chain total passed it on 2026-10-30. No headline reads it.
- openpyxl reads Aethir's three audit CP yield cells as times. Their number format holds a semicolon inside its quoted text. Excel shows them correctly. A script that reads those audit cells gets a time. The tools here read the reader file's cells, which are plain numbers.

## 5. What each tool does

All are in `charlie_tools/`. `charlie_tools/README.md` has the commands. One driver runs them in order:

```
python charlie_tools/run_all.py <store copy> <workbook folder> --out-dir <scratch folder> --basis coingecko --cg-markets <logs/charlie_cg_markets.json>
```

| Tool | What it does |
|---|---|
| `recompute.py` | The second calculation. It reads the stored rows and recomputes each headline from the plain definition. Standard library and sqlite3 only. It imports no build code. The project rules are a data table with a one-line source on each rule. |
| `compare_workbook.py` | Compares the second calculation with the workbook's cells and lists every gap over 0.1%. |
| `trace.py` | Writes `docs/accuracy_trace.csv`: cell, formula, Data rows, stored series, source strings, first and last day held, days of the 90. |
| `sense_checks.py` | The sense checks on every project-day of the window. |
| `series_health.py` | Jumps, flat runs, gaps and stale series, for every series behind a headline. |
| `fresh_read.py` | Re-reads the last 7 stored days from the public sources. |
| `fresh_read_keyed.py` | The CoinGecko half of the fresh read, for your laptop. |
| `outside_sources.py` | Refreshes `charlie_tools/outside_sources.json`, the second outside source of each headline. |
| `accuracy_audit.py` | Assembles `docs/accuracy_audit.csv` with a verdict and a reason on each row. |

The circulating basis is one switch. `--basis coingecko` is the supply rule. `--basis fec5861` is the per-project basis of the "before" build.

Causes are never guessed by a script. They are written by hand in three JSON files beside the tools. Any row without a written cause reads "unexplained" or "unverified".

## 6. The second calculation against the "before" build

Run on `store.db`, a copy of `after_final.db`, against `out_m`, as-of 2026-12-11, basis fec5861.
There are 26 headline figures for each of 20 projects: 520 cells.

| Result | Cells |
|---|---|
| The recomputation matches the cell within 0.1% | 383 |
| of which fully independent | 336 |
| of which partly independent | 47 |
| It differs by more than 0.1% | 23 |
| The workbook holds a number the recomputation could not form | 28 |
| Neither holds a number | 86 |

### The 23 differences over 0.1%

| Project | Headline | Workbook | Recomputed | Gap | Where the fault is |
|---|---|---|---|---|---|
| Aethir | fees (annualised) | $42.79m | $45.85m | +6.67% | The build. Bug W1. |
| Aethir | revenue (annualised) | $7.42m | $7.95m | +6.67% | The build. Bug W1. |
| Aethir | FDV ÷ revenue | 15.12x | 14.11x | -6.67% | The build. Bug W1. |
| Aethir | holder value yield | 0.907% | 1.122% | +19.18% | The build. Bug W2. |
| Hyperliquid | free float and its market cap | 103.12M | 103.22M | +0.10% | The recomputation. It leaves out the Grants wallet's 105,001 HYPE, an issuer leg the build forms at build time. |
| Hyperliquid | outflow (a) $ a year | $357.5m | $347.0m | -2.95% | The recomputation. The build fills 15 days with no measured reward from a yield curve it calibrates. The recomputation holds the 57 measured days. |
| Hyperliquid | dilution % of market cap | 10.42% | 10.36% | -0.57% | As outflow (a). |
| Hyperliquid | net holder yield | -5.10% | -5.04% | +1.16% | As outflow (a). |
| Near | holder value yield | 0.5137% | 0.5147% | +0.20% | The recomputation. The buyback leg is the change of a stored end-of-day balance. The build's reading differs on one day. Not traced further. |
| Sky | circulating and market cap | 23.327bn | 23.256bn | -0.30% | The recomputation. Sky's own on-chain circulating has two legs formed at build time. CoinGecko's figure stands in. |
| Sky | free float and its market cap | 5.648bn | 5.657bn | +0.15% | The recomputation. Three issuer legs worth 79.8M SKY are not stored. |
| Sky | float, issuer and treasury | 79.8M | 0 | -100% | As above. |
| Sky | holder value yield, dilution, net holder yield | | | -0.20% | They follow the market cap. |
| Ether.fi | free float and its market cap | 659.3M | 795.8M | +17.15% | The recomputation. The staked leg of 136.5M is sETHFI on five chains times its rate, formed at build time. |
| Ether.fi | float, staked and locked | 136.5M | 0 | -100% | As above. |
| Aerodrome | outflow (c) $ a year | $10.29m | $9.54m | -7.29% | The recomputation counts 84 days for a weekly leg. The build counts 90 and holds one more row. |
| Aerodrome | outflow (d) $ a year | $15.72m | $25.15m | +37.52% | The recomputation. The build reads legacy wallet legs under a declared cut at 2026-10-19. The cut is not rebuilt. |

So four differences are the build's. The other nineteen are limits of the recomputation, each named.

### What the recomputation does not rebuild

These rows read "not recomputed" with the reason on the row.

| Project | Headlines | Why |
|---|---|---|
| Aerodrome | fees, revenue, holder revenue, FDV ÷ revenue, holder value yield, outflow (b), dilution, net holder yield | Each epoch joins the on-chain read of eight chains to three DefiLlama series. The (b) leg is an accrual with a handover. Too involved for the time. |
| OriginTrail | fees, revenue, holder revenue, FDV ÷ revenue, holder value yield | The subscriptions are recognised evenly over their term from the contract's schedule at build time. The store holds the direct fees only. |
| Morpho | outflow (e), dilution, net holder yield | The release is the fall of four stocks, two of them modelled schedules, less the vesting and reward claims. |
| Ether.fi | outflow (e), dilution, net holder yield | The release joins two wallet stocks to a modelled team schedule and a top-up rule. |
| Aethir | outflow (b), dilution, net holder yield | The leg is the daily rise of three dashboard counters with a schedule before them. |

These rows read "partly independent". The recomputation matches the cell, but one input is not a stored row.

- World Mobile outflow (e), Aethir outflow (e): a published vesting schedule, written into the rule table from its published terms.
- Plume outflow (e): the daily rates are copied from the build's leg. They are DefiLlama's emissions dataset as the build read it.
- Morpho free float, Ether.fi circulating at fec5861: a modelled schedule, rebuilt from its published terms.
- Ether.fi and Plume holder revenue of 0: the recomputation takes the build's classification as given.
- Hyperliquid, Chainlink, Aerodrome legs: named in the table above.

### What moves under the supply rule

The recomputation on the CoinGecko basis, against the recomputation on the fec5861 basis. Both from the same stored rows.

| Project | Circulating | Market cap | Free float | Ratios |
|---|---|---|---|---|
| Aethir | 25.54bn to 20.13bn | $68.3m to $53.8m | 16.01bn, unchanged | holder value yield since the burn 1.12% to 1.39% |
| Pyth | 7.658bn to 7.875bn | $311.4m to $320.2m | 6.987bn, unchanged | holder value yield 2.23% to 1.47%. Dilution 5.03% to 3.30% |
| Ether.fi | 974.7M to 998.5M | $330.0m to $338.0m | unchanged | none over 0.1% |
| Near | 1,312.2M to 1,314.0M | $3,396.8m to $3,401.7m | 691.2M, unchanged | under 0.2% |
| Sky | 23.327bn to 23.256bn | $931.9m to $929.1m | not rebuilt | about -0.2% |
| GEODNET | unchanged on the last day | unchanged | unchanged | +36% if the static span is dropped. See D5. |

The free float stays where it was for Aethir, Pyth, Ether.fi and Near. The recomputation takes off the tokens CoinGecko counts that are unvested or locked, and takes the issuer stock off only where it sits inside CoinGecko's figure. This is my reading of points 2 and 3 of your supply rule. The follow-up lane must check it against `docs/supply_audit.md`.

## 7. The fresh source read

Run 2026-12-12 on the stored days to 2026-12-11. The tool lists 279 stored series behind the headlines.

| Status | Series | Detail |
|---|---|---|
| Re-read from the public source | 64 | 440 stored days compared |
| For the laptop | 158 | 99 CoinGecko, 27 explorer scans, 16 Alchemy reads, 9 keyed Solana, 7 others |
| Not re-read, with the reason on each row | 56 | sources that serve today's state only, rendered pages, other chains' past blocks |
| Stale | 1 | Ethereum's validatorqueue leg, superseded on 2026-11-04 |

| Source | Series | Days compared | More than 2% off |
|---|---|---|---|
| DefiLlama fees, revenue and component listings | 32 | 224 | 2 |
| Ethereum state at past blocks: total supply and wallet balances | 28 | 196 | 0 |
| Blockscout gas: Ethereum and Plume | 2 | 14 | 0 |
| Block Analitica: Sky's last three stored months | 2 | 6 | 0 |

**Stored days more than 2% off: two.**
- Fluid `fees_usd` 2026-12-09: stored $55,039, source $123,828. 55.6% low.
- Fluid `revenue_usd` 2026-12-09: stored $12,266, source $24,397. 49.7% low.
Both are a part day read early. The build holds that day back, so no headline counted it.

An on-chain balance is filed under the day it was read, at any hour. So a stored balance is compared with the chain at the day's first block and at the next day's first block. It is listed only when it is more than 2% from both.

Scratch files: `/tmp/claude-0/s/013016555984/scratchpad/auditprep/final/fresh_read_summary.csv`, `/tmp/claude-0/s/013016555984/scratchpad/auditprep/final/fresh_read_days.csv` and `/tmp/claude-0/s/013016555984/scratchpad/auditprep/final/fresh_read.json`.

The laptop block is `docs/weekend_laptop_fresh_read.md`. Two lines. It re-reads CoinGecko's price, market cap and circulating for the last 7 stored days and prints only counts and the days off. The script was exercised here with the network stubbed. It has not met CoinGecko.

Not covered anywhere: the explorer and Alchemy scans. The daily run repeats each over its own trailing window. A second full scan would spend the same quota. The Ethereum balances behind 28 of the on-chain series were re-read here from the public endpoint instead.

## 8. The second outside source

`charlie_tools/outside_sources.json`, refreshed 2026-12-12. It holds public figures only.

| Headline | Our input | The outside check | Result |
|---|---|---|---|
| Price | CoinGecko | DefiLlama's on-chain-keyed price at the minute of our read for 10 tokens. Coinbase's hourly candle for the other 10. | All 20 within 1.2%. |
| Total supply | chain or CoinGecko | The other of the two: CoinGecko's markets read of 2026-12-11, or `totalSupply()` read now. | 15 within 0.2%. Aerodrome 1.5%: CoinGecko trails the chain. 5 have one source. |
| FDV | price × total supply | DefiLlama's price × `totalSupply()` now, for 10 Ethereum tokens. | All 10 within 1.2%. |
| Market cap | price × circulating | None independent. CoinGecko's market cap is the input's own source. | One source only, all 20. |
| Circulating | CoinGecko, or our own at fec5861 | CoinGecko's read for the five that did not use it. Our on-chain total less the documented issuer wallets for the rest. Hyperliquid's own API. | See below. |
| Fees, revenue, holder revenue | varies | DefiLlama's 90 days where our line is not DefiLlama's. A stored second series otherwise. | See below. |

**Token Terminal.** Its robots.txt allows the page. The page carries no figure in its HTML. The numbers load by script from an API that needs a key. No value read.
**Blockworks.** The analytics page answered HTTP 429 with a security checkpoint. Refused. Not routed around.

### Circulating: our figure against the other figure

| Project | Ours at fec5861 | Other figure | Gap | Note |
|---|---|---|---|---|
| Aethir | 25.544bn | CoinGecko 20.129bn | +26.9% | Moves to CoinGecko's. CoinGecko's has not moved in 90 days. |
| Pyth | 7.658bn | CoinGecko 7.875bn | -2.8% | Moves to CoinGecko's. |
| Ether.fi | 974.7M | CoinGecko 998.5M | -2.4% | Moves to CoinGecko's. |
| Sky | 23.327bn | CoinGecko 23.254bn | +0.3% | Moves to CoinGecko's. |
| Near | 1,312.2M | CoinGecko 1,314.1M | -0.1% | Moves to CoinGecko's. |
| Hyperliquid | 237.6M | its own API 300.6M | -21.0% | CoinGecko leaves out the Foundation and Grants wallets. |
| Aerodrome | 797.4M | on-chain less issuer wallets 1,624M | -50.9% | CoinGecko also leaves out the vote locks. |
| Pendle | 174.2M | on-chain less issuer wallets 237.9M | -26.8% | CoinGecko also leaves out vePENDLE. |
| Morpho | 706.8M | on-chain less issuer wallets 639.2M | +10.6% | CoinGecko counts wallets we call issuer-held. |
| Fluid | 83.7M | on-chain less issuer wallets 78.0M | +7.4% | CoinGecko leaves out the Treasury only. |
| Maple | 1,167.3M | on-chain less issuer wallets 1,225.4M | -4.7% | CoinGecko also leaves out the SSF Safe. |
| Uniswap | 606.1M | on-chain less issuer wallets 621.9M | -2.5% | CoinGecko also leaves out the Foundation wallet. |
| GEODNET | 753.8M | on-chain less issuer wallets 524.1M | +43.8% | CoinGecko counts wallets we call issuer-held. |
| Chainlink, Ethereum, Plume | | CoinGecko | under 0.1% | Two sources agree. |
| Aave | 15.446M | on-chain less issuer wallets 15.446M | 0.0% | Two sources agree. |
| World Mobile, Solana, OriginTrail | | none | | CoinGecko is the input. One source only. |

These gaps are definitions, not errors. The SUPPLY lane's `docs/supply_audit.md` names the wallets.

### Fees, revenue and holder revenue against a source that is not the input

| Project | Line | Ours, 90 days | Outside | Gap | Reading |
|---|---|---|---|---|---|
| Ethereum | fees | $53.8m | DefiLlama $55.0m | -2.1% | Agree. |
| Ethereum | revenue | $21.3m | DefiLlama $23.6m | -9.9% | Wrong. D1. |
| Chainlink | revenue | $14.43m | DefiLlama $14.24m | +1.3% | The valuation agrees. The breach is against the fees line. W4. |
| Maple | revenue | $4.36m | DefiLlama $4.51m | -3.3% | Agree. |
| Maple | holder revenue | $0.59m | DefiLlama $0.75m | -20.6% | DefiLlama models it as a fixed share. Not the same measure. |
| Hyperliquid | holder revenue | $228.6m | ASXN $211.6m | +8.0% | Agree within 10%. |
| Sky | fees | $100.5m | DefiLlama $82.4m | +21.9% | Two definitions and two windows. |
| Sky | revenue | $57.3m | DefiLlama $41.6m | +37.9% | As fees. |
| Sky | holder revenue | $22.6m | DefiLlama $23.1m | -2.2% | Agree. |
| Pendle | holder revenue | $1.04m | DefiLlama $1.01m | +2.9% | Agree. |
| Aerodrome | fees, revenue, holder revenue | $31.3m, $23.2m, $22.7m | DefiLlama $33.4m, $24.6m, $24.2m | -6.2% | Within 10%. The annualised figures are wrong by W1. |
| Aethir | fees | $10.55m | DefiLlama $8.80m | +19.9% | DefiLlama counts prepayments. Not the same measure. |
| Aethir | revenue | $1.83m | DefiLlama $1.76m | +4.0% | Agree. |
| Aethir | holder revenue | | DefiLlama, annualised | +2.2% | Agree. |
| Uniswap | revenue and holder revenue | $25.6m | on-chain burn $29.4m | -12.9% | Not reconciled. |
| Pyth | holder revenue | $0.83m | DefiLlama $1.91m | -56.6% | DefiLlama models it. Ours is 41 days of scanned buybacks. Not the same measure. |
| OriginTrail | holder revenue | $0.37m | claims on chain $0.22m | | Claims lag the schedule. Not the same measure. |
| GEODNET | fees, revenue, holder revenue | $2.72m, $2.72m, $2.18m | DefiLlama | -1.4% | Agree. |
| Near | holder revenue | $6.42m | DefiLlama $6.50m | -1.2% | Agree. |

Where the input is DefiLlama's and no second source exists, the row reads "one source only": Aave, Fluid, Morpho, Pyth, Solana and Ether.fi fees and revenue. Solana's stored burn is itself derived from DefiLlama's revenue, so it is not a second source.

## 9. The sense checks

Run on every project-day of the window, basis fec5861: 381 breach rows in 26 groups. Every group has a written cause. None is unexplained.

| Check | Result |
|---|---|
| Free float at or below circulating | No breach on any project-day, on either basis. |
| Circulating at or below total supply | No breach. |
| Total supply at or below max supply | Aerodrome, 36 days. The stored max is the supply declared at the upgrade, not a cap. |
| Market cap at or below FDV, workbook cells | No breach. |
| Price × circulating = market cap, workbook cells | No breach. |
| Legs sum to totals, workbook cells | One: Aethir's dilution cell against its six outflow cells, 22.7% apart. Two windows on one row. Bug W2 and D3. |
| No negative flows | None in a headline series. |
| No duplicate days | None. |
| Holder revenue at or below revenue at or below fees, workbook 90-day cells | One: Chainlink revenue above fees by 5.8%. Bug W4. |

The day-by-day breaches, each explained:

| Group | Days | Cause |
|---|---|---|
| Holder revenue above revenue on single days: Hyperliquid 26, Pendle 21, Pyth 28, Near 16 | 91 | Timing. Buybacks land on their own days. Over the 90 days holder revenue is below revenue for all four. |
| Ethereum revenue above fees on 2026-12-06 | 1 | The three-day burn row against one day of fees. D1. |
| Chainlink revenue above fees on payment days | 6 | The weekly payment valued at two prices. |
| DefiLlama's own trio out of order: Aethir 25 days, Sky 8, Chainlink 5 | 38 | DefiLlama's figures. Cross-check series, not headline inputs. Sky's are 2026-11-20 to 11-27, when the Flapper bought ten times its usual amount. The reason is not in the repo's docs. |
| CoinGecko's stored market cap above its stored FDV: Near 45, Ether.fi 41, Ethereum 34, Sky 34, Maple 5, Aave 3 | 162 | Two CoinGecko reads of different hours. The market cap is the 00:00 point, the FDV the run-time figure. The workbook's FDV is price × total supply, not this row. |
| Stored price × CoinGecko's circulating against its market cap: Aerodrome 24, Uniswap 12, six others 9 | 45 | Aerodrome: CoinGecko's figures after the migration. D4. The rest: days CoinGecko changed its circulating. |

On the CoinGecko basis two more rows appear, for GEODNET and Pyth. They are the basis change itself against the "before" workbook. They go when the build is the supply-rule build.

## 10. Series health

Rule for a jump. A stock: a change of more than 20% on the stored day before, and more than 6 median absolute deviations from the series' median change. A daily flow: a day more than 6 median absolute deviations from the median day and more than 5 times the median. A flow that is 0 on more than half its days is lumpy by nature and is not judged.
A flat run is 7 or more stored days at one value. A gap is a day with no row between a daily series' first and last day in the window. Stale is a last day older than the series' cadence allows.

493 findings on 169 of the 287 series.

| Finding | Count | Explained | The causes |
|---|---|---|---|
| Flat run | 135 | 135 | Wallet balances that move only on a transfer. Fixed supplies and caps. Declared rates. CoinGecko's circulating, which moves only when CoinGecko updates it. |
| Gap | 45 | 45 | The same 12 to 19 days in every current-state series: days with no daily run. A current-state read cannot be asked again. |
| Stale | 51 | 51 | 47 are one to three days behind the 06:52 UTC run. Four are real, below. |
| Jump | 262 | 103 | Below. |

**The stale series that matter.**
- NEAR's lockup read: last 2026-11-19, 22 days old.
- GEODNET's mining-wallet release: last 2026-12-07.
- Ethereum's `beacon_chain_eth`: ended 2026-10-25. The beacon node read took over on 2026-11-04. Nine days between them hold no reading.
- Aerodrome's max supply: a declared figure, stored to 2026-11-27. Nothing reads it.

**Flat runs your supply rule flags.** CoinGecko's circulating has not moved for 60 days or more while we hold supply events:
- Aethir: 20.13bn for all 90 days. Aethir's own figure rose from 24.05bn to 25.54bn.
- Chainlink: 766.85M for 63 days, since the release of 2026-10-10. No release has happened since, so this one is honest.
- Ether.fi: 998.54M for 34 days. Not yet 60.

**Jumps with a cause from the repo's docs or the stored rows: 103.**
- GEODNET circulating +61% on 2026-10-29: CoinGecko replaced its static 462M.
- Aerodrome circulating -54% on 11-04 and +166% on 11-18, market cap 0 on 16 days: the token migration. D4.
- Aethir staked tokens +121% on 2026-09-30: a change of measuring point, from the on-chain wrapper to the dashboard.
- World Mobile price -47% on 2026-09-21 and the days after: the September hack. The 10-19 print is the one the build leaves out.
- Chainlink fees, 12 weekly spikes of about $1.1m: the Reserve is paid once a week.
- Chainlink path wallets +20% on 2026-10-10: the quarterly release of 18.75M LINK.
- Uniswap vesting wallets, four falls from 10-27 to 11-02: the airdrop distributor's claims.
- Maple's wallets on 10-10 and 10-13: 23.2M SYRUP entered the non-circulating set and left. 19.2M reached the treasury. The net 4.0M is Maple's whole unlock leg of the window.
- Pyth fees and revenue: a few transfer days a month, lumpy by nature.
- Sky's Pause Proxy balance: weekly payouts.
- Dust balances: Pendle's treasury of 6 PENDLE, Aerodrome's buyer Safe, Morpho's Katana claims.

**Jumps left unexplained: 159 rows in 36 series.** The larger ones:
- 2026-12-03 to 12-05, across many unrelated series: Ethereum gas fees ten times the median, Aave fees and revenue ten to twenty times, Morpho fees, Near Intents fees, Unichain fees, Hyperliquid gas. Aethir's price fell 24% on 12-05. They coincide with the market-wide fall in every price series. No source in the repo confirms the cause.
- 2026-10-29 and 10-30: Ethereum gas fees and burn, Hyperliquid gas, Near perps fees, Uniswap revenue.
- Sky's Flapper purchases of 2026-11-20 to 11-27, ten times the usual.
- GEODNET's staked tokens -39% on 2026-10-29, between a live read and an archive read.
- NEAR's Foundation liquid balance +483% on 2026-11-28.
- The Ethereum Foundation's inferred wallets +64% on 2026-11-09.
- Reward and claim series that are spiky by nature: Fluid's Merkle claims, Morpho's claims, Plume's staking rewards, World Mobile's rewards, Chainlink's VRF line. 80 of the 159 rows.

Scratch file: `/tmp/claude-0/s/013016555984/scratchpad/auditprep/final/series_health.csv`.

## 11. The verdict table

`docs/accuracy_audit.csv`, 23 headline figures for 20 projects, 460 rows, on the "before" build.

| Verdict | Rows |
|---|---|
| Two sources agree | 79 |
| One source only | 249 |
| Unverified | 113 |
| Wrong | 19 |

The 19 wrong rows are the four bugs and D1: Ethereum 6, Chainlink 3, Aerodrome 4, Aethir 6.
The 113 unverified rows are mostly outflow legs a project does not have, which hold no number.
On the ten Charlie headlines, 200 rows: 44 agree with a second source, 123 have one source, 21 are unverified and 12 are wrong.
The 21 unverified: World Mobile's three unpublished cells, Pyth's two held-back cells, Uniswap's three, OriginTrail's six, Morpho's FDV ÷ revenue of n/a, and the dilution and net holder yield of Morpho, Aerodrome and Ether.fi, which are not recomputed.
Every price is checked by a second source. No market cap is: its only outside source is CoinGecko, which is its input.

## 12. For the follow-up lane

1. After the SUPPLY merge, make the live build. Run `run_all.py` with `--basis coingecko` on a copy of the store.
2. Read `RULES[...]["float"]` in `recompute.py` against `docs/supply_audit.md`. The `float` entries hold the components as fec5861 formed them. The term `counted_not_circulating` is my reading of the supply rule.
3. Go through `known_differences.json`. Remove the entries that name fec5861's own circulating. Remove a bug's entries when the bug is fixed.
4. Fix W1, W2 and W4. Fix W3 after Jake's answer to D1. Declare the moves.
5. On Monday: the laptop block, then `outside_sources.py --cg-markets logs/charlie_cg_markets.json`, then `run_all.py` on the new store.
6. Lane 2 rebuilds `docs/charlie_check.csv` from `docs/accuracy_audit.csv`.

## 13. Checks run at the end of this lane

Run once, on this worktree, on 2026-12-12. This lane changes no build code.

- `python project_freeze.py --compare all`: 0 undeclared moves on all 20 projects. Exit 0.
- `python measuring_guard.py --compare tests/fixtures/guard_baseline.json`: 0 violations. Exit 0.
- `python -m pytest -q tests/test_r44_aero_float.py tests/test_r44_origintrail_pca.py tests/test_r42_origintrail_stake.py`: 31 passed.

One scratch aid was used and is not committed. To find the cause of each difference I dumped the build's own daily views once, with the build's `aggregate` step, and compared them day by day with the recomputation. The recomputation itself imports no build code.
