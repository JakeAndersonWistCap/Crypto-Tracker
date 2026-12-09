# R45 lane A-R: Part A report, items A1, A6, A7 and the report half of A4 (2026-12-09)

This is a report lane. It changes no code, no config and no value. Its only output is this file.

## What this was measured on

- Every figure here comes from the shared baseline build of the committed dumps.
- The baseline is as-of 2026-10-13 plus the append fixtures. It is not Jake's live store.
- Jake's figures in the brief come from his live build of 2026-12-09. They differ from the dump figures in places.
- Where the two differ, this report says so.
- Where an answer needs the live store, section 5 gives one read-only laptop block.
- Each cell was traced three ways: the reader cell, the audit cell it names, and the audit Data row behind it.

## 1. A1: every Summary number that counts toward confidence and is not green

### 1.1 How the reader counts it

- The code is `reader._summary_row` and `reader._green`.
- A Summary row has 14 slots that can count. They are: Market cap, FDV, Protocol revenue annualised, Archetype key,
  Holder value yield, Dilution % of market cap, Net holder yield, Net float pressure, Buying pressure on float,
  Total dilution % of float, Total dilution tokens a year, Net supply change % a year, Net supply change 90 days,
  Payout ratio.
- A slot counts only when its source cell holds a number.
- A slot that reads blocked, n/a, by design or parked is left out of both sides of the share.
- A counted slot is green only when the audit source cell's fill is exactly D6E9CE.
- The band colours are: amber FDE9D0, red F4CCCC, review E4DFEC, stale FCE4D6.
- The reader's Summary cell shows the band colour where the source has one. Where the source has no band it shows no fill, or the row stripe F7F8FA.
- "Total dilution, tokens a year" has no source cell of its own. It takes the fill of "Total dilution, % of float".
  So one dilution cell counts twice.

### 1.2 Three findings that change how the list reads

**Finding 1. A missing number raises confidence.** A blocked slot is not counted at all. OriginTrail, Near and Fluid
read 100% while 6 or 7 of their 14 slots are blocked or n/a. Pyth reads 66.7% on 3 numbers. The share says how good the
numbers shown are. It does not say how much of the row is there.

**Finding 2. Some cells can never be green.** These source cells carry no confidence band at all, so `_green` reads
them as not green whatever their inputs are:

- CP "DILUTION, % OF MARKET CAP". It feeds one Summary slot.
- CP "TOTAL DILUTION ÷ free float". It feeds two Summary slots.
- The A2 key and the A4 key. They carry the headline-key fill FFF2CC, not a band. The A3 key does carry a band.
- CP "BUYING PRESSURE ON FLOAT" where it is a declared 0 because the project has no buyback. The cell is grey F2F2F2.

This is neither a shape caveat nor a data caveat. It is a counting rule. It costs up to 4 slots on a row.
Uniswap's four non-green numbers are all of this kind. So are all three of Sky's.
R44 lane PB fixed the same thing for the payout cells by giving them the weaker band of their two inputs.
The same rule on the dilution cells and the two keys would fix this. It would move Summary confidence on frozen
projects, so it needs Jake's yes. This lane did not do it.

**Finding 3. For a cell with no band, this report derives the class from its inputs.** It reads the Data row of each
series the cell's formula names. If every caveated input is CONCENTRATED, the cell is listed as shape. If any input
has a data caveat, it is listed as data. If no input has a caveat, it is listed as "no caveat".

### 1.3 The two classes

**Shape caveats.** The number is measured and complete. The flow behind it falls on few days.

- CONCENTRATED. This is the only shape label that appears on a Summary source cell in this build.
- LUMPY and one-off do not turn a Summary cell amber in this build. A one-off shows as a note on the cell.
  The lumpy rule shows as a code on growth columns, which do not count toward confidence.
- Nothing fills a shape caveat. The flow is real. It clears only when the flow spreads out.

**Data caveats.** Something is missing, stitched, modelled, stale or unchecked. Each can in principle be cleared.

| Data caveat | Where it appears | Can it be filled, and from what |
|---|---|---|
| Coverage hole | Hyperliquid unlock leg misses 2026-10-12. Plume staking emissions miss 2026-08-16. Ethereum issuance misses 2026-09-29. | Yes. Each is one missing day. Reread that day from the same source. The live store may already hold it. |
| Stitched series | Aerodrome holder value has four legs with no overlap. Aethir customer revenue hands over from monthly to weekly. Aethir emissions hand over from the schedule to its page. | Partly. An overlap needs days read on both legs. Otherwise it clears when the 90-day window sits wholly on the last leg. For Aerodrome that is 2027-01-20. |
| Reference check not passed | Hyperliquid market cap. Our circulating differs from CoinGecko's by 35.7% on the dump. | Not by data. It stands for as long as the circulating exception stands. That is Jake's A4 decision. |
| Reference check not run | Uniswap burn. No dead-address balance is stored before the first burn row of 2025-09-08. | Yes. One archive balance read at a block before 2025-09-08. |
| Partly modelled | Morpho circulating subtracts a 67M relock computed from the published schedule. Aethir emissions carry a schedule leg to 2026-10-06. | Morpho: only if the vesting contract or wallet is found on chain. It was searched on 2026-11-25 and not found. Aethir: clears by itself once the window is past the schedule leg, about 2027-01-05. |
| Partial | Chainlink customer revenue sums the known components only. | Only by reading the missing legacy CCIP, VRF and Automation components. |
| Stale | Pendle buyback series ends 2026-09-21 on the dump. Aerodrome revenue-funded buying ends 2026-08-19. | Pendle: yes, from the buyback contract reader, see section 3.4. Aerodrome: check on the live store whether a purchase has been read since. |
| Flagged for review | Pyth revenue. 99.9% of its last 30 days fell on two days. | Yes. Check the two days against Pyth's own record, then resolve the Review Queue row. |
| Blocked or n/a | See 1.5. These slots are not counted. | Each names its own missing input in 1.5. |

### 1.4 The list, worst project first

Status is the audit source cell's band. "No band" means finding 2. Values are the dump build's.

**Aerodrome. Confidence 15.4%. 2 green of 13 counted. 1 slot not counted. The row is parked.**

- Protocol revenue annualised $101.6m. Amber. Shape. 34.1% of the 90 days fell on two days.
- Archetype key 0.85x. Amber. Data. Holder value is a stitched series of four legs with no overlap. Also concentrated.
- Holder value yield 20.8%. Amber. Data. The same stitched holder value series.
- Net holder yield -3.7%. Amber. Data. The same stitched holder value series.
- Dilution % of market cap 24.6%. No band. Its formula checks coverage against the stitched holder value series.
  Its own legs carry only a concentrated unlock leg.
- Total dilution % of float 27.0%. No band. Inputs shape only. The unlock leg fell on two days.
- Total dilution tokens a year 243.5m. No band. The same cell counted again.
- Buying pressure on float 0.0%. Stale. Data. The revenue-funded buying series ends 2026-08-19.
- Net supply change % a year 12.6%. Amber. Shape. 50.1% of the last 30 days fell on two days.
- Net supply change 90 days 61.9m tokens. Amber. Shape. The same.
- Payout ratio 1.00x. Amber. Shape. Both inputs are concentrated.

**Chainlink. Confidence 21.4%. 3 green of 14 counted. Nothing blocked.**

- Protocol revenue annualised $59.4m. Amber. Shape. 52.1% of the last 30 days fell on two days.
- Archetype key 2.82x. No band. Data by input. Customer revenue is partial and understates. Also concentrated.
- Holder value yield 0.7%. Amber. Shape. 50.4% of the last 30 days fell on two days.
- Net holder yield -11.4%. Amber. Shape. The same.
- Buying pressure on float 0.8%. Amber. Shape. 54.1% on two days.
- Dilution % of market cap 12.2%. No band. Inputs shape only.
- Total dilution % of float 10.9%. No band. Inputs shape only. The unlock leg is two tranches.
- Total dilution tokens a year 78.1m. No band. The same cell counted again.
- Net supply change % a year 9.9%. Amber. Shape. All of it fell on two days.
- Net supply change 90 days 18.8m tokens. Amber. Shape. The same.
- Payout ratio 0.99x. Amber. Shape. Both inputs are concentrated.
- Chainlink has one data caveat only, the partial customer revenue. Everything else is shape or no band.

**Aethir. Confidence 30.0%. 3 green of 10 counted. 4 slots not counted.**

- Protocol revenue annualised $11.9m. Amber. Shape. 98.1% of the last 30 days fell on two days. The series also
  covers only 48 of the 90 days, which the cell's own band does not name.
- Archetype key 8.26x. No band. Data by input. Customer revenue is stitched. Emissions are stitched and part schedule.
- Total dilution % of float 28.6%. No band. Data by input. The supply-incentive leg is a schedule to 2026-10-06.
- Total dilution tokens a year 6.36bn. No band. The same cell counted again.
- Buying pressure on float 0.0%. Grey. No caveat. A declared 0. Aethir has no buyback.
- Net supply change % a year 38.4%. Amber. Shape. All of the last 30 days fell on two days.
- Net supply change 90 days 2.28bn tokens. Amber. Shape. The same.

**Hyperliquid. Confidence 33.3%. 4 green of 12 counted. 2 slots not counted.**

- Market cap $24.44bn. Amber. Data. Reference check not passed. See section 4.
- Archetype key 0.34x. Amber. Shape. 39.0% of the last 30 days fell on two days.
- Holder value yield 2.9%. Amber. Shape. The same.
- Net holder yield -5.6%. Amber. Shape. The same.
- Payout ratio 1.01x. Amber. Shape. The same.
- Dilution % of market cap 8.5%. No band. Data by input. The unlock leg has a hole on 2026-10-12. Market cap is amber.
- Total dilution % of float 27.2%. No band. Data by input. The same hole. Also concentrated.
- Total dilution tokens a year 27.0m. No band. The same cell counted again.

**Morpho. Confidence 42.9%. 3 green of 7 counted. 7 slots not counted.**

- Market cap $1.67bn. Amber. Data. Circulating subtracts a 67M relock computed from the published schedule.
- Net supply change % a year 3.5%. Amber. Data. The same modelled leg.
- Net supply change 90 days 8.3m tokens. Amber. Data. The same.
- Buying pressure on float 0.0%. Grey. No caveat. A declared 0. The fee switch is off.

**GEODNET. Confidence 57.1%. 8 green of 14 counted. Nothing blocked.**

- Archetype key 1.00x. No band. Inputs shape only. Emissions are concentrated.
- Dilution % of market cap 8.1%. No band. Inputs shape only.
- Total dilution % of float 12.5%. No band. Inputs shape only.
- Total dilution tokens a year 64.2m. No band. The same cell counted again.
- Net supply change % a year 1.1%. Amber. Shape. 50.9% of the last 30 days fell on two days.
- Net supply change 90 days 2.2m tokens. Amber. Shape. The same.
- GEODNET has no data caveat at all.

**Plume. Confidence 57.1%. 8 green of 14 counted. Nothing blocked.**

- Dilution % of market cap 40.3%. No band. Data by input. Staking emissions miss 2026-08-16.
- Total dilution % of float 37.2%. No band. Data by input. The same one-day hole.
- Total dilution tokens a year 2.57bn. No band. The same cell counted again.
- Buying pressure on float 0.0%. Grey. No caveat. A declared 0. No Plume revenue reaches holders.
- Net supply change % a year 36.7%. Amber. Shape. All of the last 30 days fell on two days.
- Net supply change 90 days 636.3m tokens. Amber. Shape. The same.

**World Mobile. Confidence 57.1%. 4 green of 7 counted. 7 slots not counted.**

- Dilution % of market cap 2.9%. No band. Inputs shape only.
- Net supply change % a year 0.0%. Amber. Shape. 33.3% of the 90 days fell on two days.
- Net supply change 90 days 0 tokens. Amber. Shape. The same.

**Pendle. Confidence 62.5%. 5 green of 8 counted. 6 slots not counted.**

- Protocol revenue annualised $7.1m. Amber. Shape. 31.5% of the last 30 days fell on two days.
- Buying pressure on float 2.4%. Stale. Data. The buyback series ends 2026-09-21.
- Payout ratio 0.71x. Stale. Data. Revenue is cut at the buyback's last day, 2026-09-21. Also concentrated.

**Pyth. Confidence 66.7%. 2 green of 3 counted. 11 slots not counted.**

- Protocol revenue annualised $5.4m. Review. Data. Flagged to the Review Queue. Also 99.9% on two days.

**Ethereum. Confidence 69.2%. 9 green of 13 counted. 1 slot not counted.**

- Dilution % of market cap 0.9%. No band. Data by input. Issuance misses 2026-09-29.
- Total dilution % of float 1.4%. No band. Data by input. The same one-day hole.
- Total dilution tokens a year 1.1m. No band. The same cell counted again.
- Buying pressure on float 0.0%. Grey. No caveat. A declared 0. Ethereum has no buyback.

**Solana. Confidence 70.0%. 7 green of 10 counted. 4 slots not counted.**

- Dilution % of market cap 3.7%. No band. No caveat on any input.
- Net supply change % a year 4.6%. Amber. Shape. 30.9% of the last 30 days fell on two days.
- Net supply change 90 days 6.8m tokens. Amber. Shape. The same.

**Maple. Confidence 71.4%. 5 green of 7 counted. 7 slots not counted.**

- Net supply change % a year 7.4%. Amber. Shape. All of it fell on two days.
- Net supply change 90 days 23.2m tokens. Amber. Shape. The same.

**Uniswap. Confidence 71.4%. 10 green of 14 counted. Nothing blocked.**

- Archetype key 1.11x. No band. Data by input. The burn's reference check did not run. The unlock leg is concentrated.
- Dilution % of market cap 5.4%. No band. Inputs shape only.
- Total dilution % of float 3.4%. No band. Inputs shape only. It also carries a one-off note of 13,303 UNI.
- Total dilution tokens a year 20.5m. No band. The same cell counted again.

**Ether.fi. Confidence 75.0%. 6 green of 8 counted. 6 slots not counted.**

- Net supply change % a year 7.5%. Amber. Shape. All of the last 30 days fell on two days.
- Net supply change 90 days 17.9m tokens. Amber. Shape. The same.

**Sky. Confidence 75.0%. 9 green of 12 counted. 2 slots not counted.**

- Dilution % of market cap 1.6%. No band. Inputs shape only.
- Total dilution % of float 8.6%. No band. Inputs shape only.
- Total dilution tokens a year 504.6m. No band. The same cell counted again.

**Aave. Confidence 87.5%. 7 green of 8 counted. 6 slots not counted.**

- Dilution % of market cap 0.4%. No band. No caveat on any input.

**Fluid. Confidence 100%. 8 green of 8 counted. 6 slots not counted.** Nothing counted is non-green.

**Near. Confidence 100%. 7 green of 7 counted. 7 slots not counted.** Nothing counted is non-green.

**OriginTrail. Confidence 100%. 7 green of 7 counted. 7 slots not counted.** Nothing counted is non-green.

### 1.5 The slots that are not counted, and what each waits on

These are the blocked and n/a slots on the dump build. Several wait on rows that the dumps lack and the live store
may hold. Section 5 prints the live list.

| Project | Slots not counted | What they wait on |
|---|---|---|
| Pyth | 11: key, holder value yield, both dilutions, dilution tokens, net holder yield, net float pressure, buying pressure, both net supply changes, payout | Holder value covers 0 of 90 days, review date 2027-01-31. No circulating row in the dump. Circulating history too short until 2027-03-01. |
| Morpho | 7: key, both dilutions, dilution tokens, net holder yield, net float pressure, payout | The emissions leg is blocked: the claims series on several chains do not form. Payout is 0 ÷ 0 because revenue is 0. |
| World Mobile | 7: revenue, key, net float pressure, buying pressure, total dilution, dilution tokens, payout | Revenue is not published per day, review date 2027-01-31. The staked and locked legs were first read 2026-12-02, after the dump's date. |
| Maple | 7: key, both dilutions, dilution tokens, net holder yield, net float pressure, buying pressure | drips_rewards_tokens has no rows. maple_ssf_safe_tokens has no rows. |
| Near | 7: key, both dilutions, dilution tokens, net holder yield, net float pressure, buying pressure | The 1-year key needs settlement history and forms on 2028-03-30. MPC operator payouts have no rows. An issuer-side float leg has no row. |
| OriginTrail | 7: key, both dilutions, dilution tokens, net holder yield, net float pressure, buying pressure | The key reads "no emissions", which is a code. The unlock leg is blocked to 2027-01-31: 52.7M TRAC sit in wallets no first-party list names. |
| Pendle | 6: key, both dilutions, dilution tokens, net holder yield, net float pressure | Holder value covers 68 of 90 days. The gauge emissions sum does not form. |
| Fluid | 6: key, both dilutions, dilution tokens, net holder yield, net float pressure | emissions_tokens_base and emissions_tokens_plasma have no rows. |
| Ether.fi | 6: key, both dilutions, dilution tokens, net holder yield, net float pressure | cashback_unfunded_tokens has no rows. |
| Aave | 6: net float pressure, buying pressure, total dilution, dilution tokens, both net supply changes | Circulating and the locked leg were first read 2026-12-02. Circulating history too short until 2027-03-01. |
| Aethir | 4: holder value yield, dilution % of market cap, net holder yield, payout | Unequal coverage. Staking value covers 61 of 90 days. DefiLlama revenue covers 48 of 90 days. |
| Solana | 4: key, net float pressure, total dilution, dilution tokens | The settlement source is pending to 2027-01-31. Staked SOL is read only from 2026-11-26. |
| Hyperliquid | 2: both net supply changes | Our circulating on the rule's basis is stored from 2026-10-13 only. Declared too short by Jake on 2026-11-19. |
| Sky | 2: both net supply changes | No circulating reading on the window's opening day, 2026-07-15. |
| Ethereum | 1: key | No trailing 365-day settlement volume series. |
| Aerodrome | 1: net float pressure | Parked for the migration. Behind it one Foundation burn leg has no rows. |
| Chainlink, GEODNET, Plume, Uniswap | 0 | Nothing. |

## 2. A6: one revenue vocabulary

### 2.1 What each of the four columns reads

- **Summary "Protocol revenue, annualised".** It reads audit Master "Revenue Q0 ($)". That is the 90-day sum of
  `config.revenue_headline_metric`: `revenue_total_usd` for Near, Hyperliquid and Pendle, `revenue_usd` for everyone
  else. The reader multiplies by 365 and divides by the days the series covers in the window.
- **Business "Protocol revenue, last 90 days".** It reads the same Master cell. It is the 90-day sum, not annualised.
- **Comparison "Revenue (S13), 90 days".** It reads CP "REVENUE Q0 ($) — S13". That is the project's declared S13
  revenue line. It is often a different series from the headline.
- **A3 page "Revenue base, last 90 days".** It reads A3 "Base for the implied buyback ($)". That is `revenue_usd`
  for most projects, `revenue_total_usd` for Near and `net_protocol_surplus_usd` for Sky.

So the four columns read three different things. Summary and Business agree by construction. The other two can
differ from them and from each other.

### 2.2 The table, on the dump build

Days in the Summary column are the covered days the annualisation divides by.

| Project | Summary, annualised | Business, 90 days | Comparison, S13 revenue, 90 days | A3 page, revenue base, 90 days |
|---|---|---|---|---|
| Uniswap | $122.19m. `revenue_usd`, DefiLlama. 89 days. | $29.80m. `revenue_usd`. | $29.80m. `revenue_usd_s13d`, the same series over the days every S13 line holds. | $29.80m. `revenue_usd`. |
| Fluid | $6.47m. `revenue_usd`, DefiLlama. 87 days. | $1.54m. `revenue_usd`. | $1.54m. `revenue_usd`. | $1.54m. `revenue_usd`. |
| Maple | $17.49m. `revenue_usd`, Maple's own page, monthly. 92 days. | $4.41m. `revenue_usd`. | $4.41m. `revenue_usd`. | $4.41m. `revenue_usd`. |
| Morpho | $0. `revenue_usd`, DefiLlama. 89 days. | $0. `revenue_usd`. | $0. `revenue_usd`. | $0. `revenue_usd`. |
| Pendle | $7.15m. `revenue_total_usd`, V2 plus Boros. 89 days. | $1.74m. `revenue_total_usd`. | $1.74m. `revenue_total_usd`. | $1.74m. `revenue_usd`. Equal on the dump. |
| Sky | $165.55m. `revenue_usd`, DefiLlama. 90 days. | $40.82m. `revenue_usd`. | $56.70m. `sky_revenue_after_savings_usd_ba`, Block Analitica, three complete months. | $28.47m. `net_protocol_surplus_usd`, Block Analitica, three complete months. |
| Hyperliquid | $744.43m. `revenue_total_usd`. 90 days. | $183.56m. `revenue_total_usd`. | $183.56m. `revenue_total_usd_s13d`. | $180.84m. `revenue_usd`. It leaves out the AQA reserve yield. |
| Aerodrome | $101.55m. `revenue_usd`, DefiLlama. 88 days. Tagged "holder revenue". | $24.48m. `revenue_usd`. Tagged "holder revenue". | $24.33m. `s13_revenue_usd`, per on-chain epoch. | $24.48m. `revenue_usd`. |
| Ether.fi | $41.57m. `revenue_usd`, DefiLlama. 88 days. | $10.02m. `revenue_usd`. | $10.02m. `revenue_usd`. | $10.02m. `revenue_usd`. |
| Chainlink | $59.42m. `revenue_usd`, DefiLlama. 89 days. | $14.49m. `revenue_usd`. | $14.37m. `actual_buyback_usd`, the Reserve's purchases. | $14.49m. `revenue_usd`. |
| GEODNET | $11.05m. `revenue_usd`, DefiLlama. 89 days. | $2.69m. `revenue_usd`. | $2.76m. `s13_revenue_inferred_usd`, the measured burn ÷ 0.8. | $2.69m. `revenue_usd`. |
| Ethereum | $44.87m. `revenue_usd`, DefiLlama. 89 days. | $10.94m. `revenue_usd`. | $11.57m. `holder_value_revenue_usd`, the fee burn. | $10.94m. `revenue_usd`. |
| Near | $16.76m. `revenue_total_usd`, gas burn plus Intents. 89 days. | $4.09m. `revenue_total_usd`. | $4.09m. `revenue_total_usd_s13d`. | $4.09m. `revenue_total_usd`. |
| Aethir | $11.90m. `revenue_usd`, DefiLlama. 48 days. | $1.57m. `revenue_usd`. | $2.39m. `s13_protocol_fee_usd`, weekly network revenue × the fee rate. | $1.57m. `revenue_usd`. |
| World Mobile | blocked. `revenue_usd` has no rows. | blocked. | "not wired". No revenue series. | blocked. |
| Pyth | $5.36m. `revenue_usd`, DefiLlama. 90 days. | $1.32m. `revenue_usd`. | n/a. No split is declared. | $1.32m. `revenue_usd`. |
| Aave | $59.26m. `revenue_usd`, DefiLlama. 90 days. | $14.61m. `revenue_usd`. | n/a. No split is declared. | $14.61m. `revenue_usd`. |
| Solana | $29.73m. `revenue_usd`, DefiLlama. 90 days. | $7.33m. `revenue_usd`. | n/a. Not yet checked against the protocol's own split. | Solana has no row on the A3 page. |
| OriginTrail | $4.97m. `revenue_usd`, subscriptions plus publishing fees. 90 days. | $1.22m. `revenue_usd`. | $1.22m. `revenue_usd`. | OriginTrail has no row on the A3 page. |
| Plume | $25,545. `revenue_usd`. 90 days. | $6,299. `revenue_usd`. | $6,299. `revenue_usd_s13d`. | $6,299. `revenue_usd`. |

The four columns agree on 9 of the 20: Uniswap, Fluid, Maple, Morpho, Pendle, Ether.fi, Near, OriginTrail, Plume.
They differ on 7: Sky, Hyperliquid, Aerodrome, Chainlink, GEODNET, Ethereum, Aethir.
On 4 the S13 line is missing: World Mobile, Pyth, Aave, Solana. Item A5 wires those.

### 2.3 Sky's three figures

Jake reads 40.9m, 61.7m and 21.7m on the live build. The dump build reads 40.8m, 56.7m and 28.5m in the same cells.
The live figures are later windows of the same three series.

- **40.9m is Business "Protocol revenue, last 90 days".** It reads `revenue_usd`. That is DefiLlama's Sky revenue:
  interest earned less the savings rate paid, a trailing 90-day sum of a daily series.
  Summary shows the same figure annualised, about 166m.
- **61.7m is Comparison "Revenue (S13), 90 days".** It reads `sky_revenue_after_savings_usd_ba`. That is Block
  Analitica's P&L revenue less the savings rate. It is a monthly series. Its 90-day figure is the last three
  complete calendar months, not a trailing 90 days.
- **21.7m is the A3 page's "Revenue base, last 90 days".** It reads `net_protocol_surplus_usd`. That is Sky's own
  Net Protocol Surplus from Block Analitica: revenue after expenses, less Security and Maintenance. It is also
  monthly and over three complete months. It is the base Sky's buyback share is applied to, which is why A3 uses it.

So the three differ for two reasons. They are three definitions: DefiLlama's revenue, Block Analitica's revenue
after savings, and surplus after costs. And they sit on two window bases: trailing 90 days against three calendar
months. None is wrong for its own column. One name, "revenue", covers all three.

### 2.4 Aerodrome

Confirmed. Aerodrome's Summary revenue is its holder revenue line.

- The Summary and Business cells read `revenue_usd`, DefiLlama's Aerodrome "Revenue".
- `config.REVENUE_TIER["Aerodrome"]` declares that series as the holder revenue line. DefiLlama's figure is the
  trading fees of staked liquidity providers, all of which go to veAERO voters.
- The cell says so itself. Its number format ends " · holder revenue", where every other project's ends " · revenue".
- The Comparison S13 revenue reads a different series, `s13_revenue_usd`, built per on-chain epoch. On the dump it
  equals the S13 holder revenue, $24.33m each.
- So Aerodrome's Summary revenue of $24.48m and its S13 revenue of $24.33m are two measures of the same money.

### 2.5 The three S13 lines per project, and whether 30-day and 90-day changes can be computed

Each line below is a row on the audit Data tab with a 30-day sum, a prior 30-day sum, a 90-day sum and a prior
90-day sum. "Daily" means one value a day. Many of these series are built at build time from stored legs. They are
in the build's series, not in `metrics.db` under that name.

| Project | Fees line | Revenue line | Holder revenue line | 30-day change | 90-day change |
|---|---|---|---|---|---|
| Uniswap | `fees_total_usd`, daily | `revenue_usd_s13d`, daily | `holder_value_revenue_usd_s13d`, daily | Yes | Yes |
| Fluid | `fees_usd`, daily | `revenue_usd`, daily | `holder_value_revenue_usd`, daily, all 0 since the halt | Yes for fees and revenue. Holder revenue is 0 ÷ 0. | Yes for fees and revenue |
| Maple | `fees_usd`, daily | `revenue_usd`, monthly, 13 points | `holder_value_revenue_usd`, monthly | Fees yes. Revenue and holder revenue only as month on month. | Fees and revenue yes. Holder revenue no on the dump: the prior quarter is 0. |
| Morpho | `fees_usd`, daily | `revenue_usd`, daily, all 0 | `holder_value_revenue_usd`, declared 0 | Fees yes. The other two are 0 ÷ 0. | Fees yes |
| Pendle | `fees_total_usd`, daily | `revenue_total_usd`, daily | `holder_value_revenue_usd`, daily but ends at the last paid epoch | Fees and revenue yes. Holder revenue no on the dump: 8 of 30 days. | Fees and revenue yes. Holder revenue no: 68 of 90 days. |
| Sky | `revenue_usd_ba`, monthly | `sky_revenue_after_savings_usd_ba`, monthly | `holder_value_revenue_usd`, daily | Holder revenue yes. Fees and revenue only as month on month. | Yes, on three complete months for fees and revenue |
| Hyperliquid | `fees_total_usd`, daily | `revenue_total_usd_s13d`, daily | `holder_value_revenue_usd_s13d`, daily | Yes | Yes |
| Aerodrome | `s13_fees_usd`, per weekly epoch | `s13_revenue_usd`, per weekly epoch | `s13_holder_revenue_usd`, per weekly epoch | Yes | No. The series starts 2026-07-02. A prior 90 days is complete from about 2026-12-29. |
| Ether.fi | `fees_net_cashback_usd`, blocked on the dump | `revenue_usd`, daily | `holder_value_revenue_usd`, daily, all 0 | Revenue yes. Fees no on the dump. | Revenue yes |
| Chainlink | `customer_revenue_usd`, daily, partial | `actual_buyback_usd`, daily | `holder_value_revenue_usd`, daily | Yes | Yes |
| GEODNET | `s13_fees_inferred_usd`, daily | `s13_revenue_inferred_usd`, daily | `actual_buyback_usd`, daily | Yes | Yes |
| Ethereum | `fees_usd_blockscout`, daily | `holder_value_revenue_usd`, daily | `holder_value_revenue_usd`, daily | Yes | Yes |
| Near | `fees_total_usd_s13d`, daily | `revenue_total_usd_s13d`, daily | `holder_value_revenue_usd_s13d`, daily | Yes | Yes |
| Aethir | `customer_revenue_usd`, weekly spread to days | `s13_protocol_fee_usd`, weekly spread to days | `holder_value_revenue_usd`, daily, 0 before the burn began 2026-11-02 | Fees and revenue yes. Holder revenue is 0 ÷ 0 on the dump. | Fees and revenue yes |
| World Mobile | none | none | none | No | No |
| Pyth | none wired. `fees_usd` is stored daily. | none wired. `revenue_usd` is stored daily. | none wired. `actual_buyback_usd` holds 16 rows from 2026-11-16. | After A5: fees and revenue yes. Holder revenue no. | After A5: fees and revenue yes. Holder revenue no. |
| Aave | none wired. `fees_usd` is stored daily. | none wired. `revenue_usd` is stored daily. | none wired. `holders_revenue_usd` is stored daily. | After A5: yes | After A5: yes |
| Solana | none wired. `fees_usd` is stored daily. | none wired. `revenue_usd` is stored daily. | none wired. `holders_revenue_usd` is stored daily. | After A5: yes | After A5: yes |
| OriginTrail | `fees_usd`, daily from 2026-06-22 | `revenue_usd`, daily from 2026-06-22 | `holder_value_revenue_usd`, daily from 2026-07-08 | Yes | No on the dump. Fees and revenue from about 2026-12-19. Holder revenue from about 2027-01-04. |
| Plume | `fees_total_usd_s13d`, daily | `revenue_usd_s13d`, daily | `holder_value_revenue_usd_s13d`, daily, all 0 | Fees and revenue yes | Fees and revenue yes |

Three things for Part B's front pages to know:

- Fees and revenue are the same series for GEODNET and for OriginTrail. Revenue and holder revenue are the same
  series for Ethereum and Chainlink. A "share reaching holders" of 100% there is by definition, not a measurement.
- A monthly series has no true 30-day change. Maple and Sky revenue can show month on month only.
- Where a line is 0 in both windows, a change is 0 ÷ 0. It must show the level only, never 0%.

## 3. A7: four checks

### 3.1 "Share of buyback burned" reads 0 for Hyperliquid, Uniswap and GEODNET while "Buyback destination" reads burn

**Verdict: a definition mismatch, made visible by a blank that reads as 0.**

- The reader column reads audit A3 "Destination split (share burned)".
- That cell pulls the Config tab column "Destination split (share burned, where destination = split)".
- The config field is `destination_split`. `config.py` line 27 defines it as the share going to burn where the
  destination is "split".
- Only Sky has destination "split". Its value is 0.55.
- For every other project the field is None, so the Config cell is empty.
- An INDEX of an empty cell evaluates to 0. The reader shows 0.0%.
- The reader's short header dropped the words "where destination = split". So the column now reads as a general
  share, and 0 beside "burn" looks like a contradiction.
- The column reads 0 on every A3 row except Sky, not only on these three.
- The measured figures agree with "burn". Hyperliquid bought 2,380,273 HYPE in the 90 days and burned 2,380,273.
  Uniswap burned all 5,594,001 UNI. GEODNET burned all 9,805,000 GEOD.

**The fix.** In the reader, show the share from the destination: 100% where the destination is burn, the config
split where it is split, and a grey dash with the reason where it is hold, distribute or n/a. An empty config cell
must never read 0. The same guard belongs on the audit pull. Either change moves frozen reader or audit cells for
frozen projects, so it needs Jake's yes.

### 3.2 "Share burned, of revenue or fees" reads 0 for Hyperliquid on the A4 page

**Verdict: the same blank-reads-as-0 bug. The share is not declared, it is not zero.**

- The reader column reads audit A4 "Documented share burned (config)".
- That cell pulls the Config tab column "Share of fees burned", which is `burn_split.share_of_fees_burned`.
- Hyperliquid has no `share_of_fees_burned` on file. The Config cell is empty. The INDEX reads 0.
- The same 0 shows for Ethereum, Solana, Sky and Aethir, whose share is also None in config.
- Where a share is declared it shows correctly: Uniswap 100%, GEODNET 80%, Near 100%.
- Hyperliquid's burn is real and measured. Its "Burn status" on the same row reads "active (measured last 90 days)".

**The fix.** Two parts. First the display: an empty share reads a code such as "not declared", never 0. Second the
content, which is Jake's to decide: whether to declare a documented share for Hyperliquid. Its fee split sends
about 99% of fees to the Assistance Fund, whose purchases are burned. Declaring it changes a frozen cell.

### 3.3 Aethir's "Revenue change, 30d vs prior 30d" reads -96.6%

**Verdict: the arithmetic is correct. The column lacks the lumpy rule, and it reads a prepayment series.**

- The column is `reader._thirty_day_change` on `Aethir|revenue_usd`.
- On the dump build the cell reads n/a, because the prior window holds only 20 of 30 days. The live store has more
  history, so the pair of windows forms there.
- `revenue_usd` for Aethir is DefiLlama's "aethir" revenue. `config.REVENUE_TIER["Aethir"]` describes it as 20% of
  service-fee deposits net of withdrawals into AethirCore, a prepayment measure.
- The series is a handful of large days. The dump holds 48 days from 2026-08-25 and only 7 are above 0.
  Two days carry most of it: $650,688 on 2026-08-25 and $557,603 on 2026-09-24.
- So a 30-day change measures whether a large deposit day fell inside the window. -96.6% means the latest 30 days
  held no large deposit day and the prior 30 held one.
- `config.LUMPY_SHARE` exists for exactly this case. It replaces a percentage with the code "lumpy" where two days
  carry 80% or more of a window. It is applied to the selected-period growth columns, the A-tab change columns and
  the Trajectory quarter changes. It is not applied in `_thirty_day_change`.
- Aethir's S13 revenue line reads a different and smoother series, `s13_protocol_fee_usd`. That is Aethir's own
  weekly network revenue times the published fee rate. On the dump its latest 30 days are up 29% on the prior 30.

**The fix.** Apply the `LUMPY_SHARE` test inside `_thirty_day_change`, so the cell reads "lumpy" with the days in
its note. That is the rule Jake already approved, extended to one more column. It changes a reader cell on a frozen
project, so it needs Jake's yes. Part B's front pages read the S13 lines only, so they will show the smoother series.

### 3.4 Pendle's payouts read stale: which input stopped, and when

**Verdict on the dump build: by construction, not a broken feed. On the live build it needs one read to confirm.**

- On the dump build three Pendle cells are stale: buying pressure on float, the payout ratio, and the A3 key is
  blocked for unequal coverage.
- The input behind all three is `pendle_distributed_tokens`. It is Pendle's own per-epoch buyback amount from its
  `spendle/data` endpoint, field `sPendleHistoricalData.buybackAmounts`.
- The build spreads each epoch's amount over that epoch's 14 days.
- The last epoch with an amount starts 2026-09-08 and holds 82,545 PENDLE. So the spread series ends 2026-09-21.
- The row for the epoch starting 2026-09-22 reads 0 as fetched on 2026-10-13.
- Pendle publishes an epoch's amount only when it pays it, 15 to 20 days after the epoch starts. So this series is
  always 2 to 20 days behind. Its stale limit is 7 days. It reads stale most of the time.
- The payout ratio then cuts revenue at the same day, so `revenue_usd_lagm` is stale with it.
- Round 21 already diagnosed this and wired the fix: Pendle's buyback contract on Ethereum, read daily as
  `pendle_buyback_bought_tokens` and `pendle_buyback_paid_tokens`. The build uses the contract series wherever it
  is stored and falls back to the epoch spread only where it is not.
- The committed dumps hold no row of either contract series. So the dump build falls back.

**What this means for the live build.** If Pendle still reads stale on the 2026-12-09 build, one of two things is
true. Either the contract series stopped being stored, in which case the build fell back to the epoch spread. Or
the contract series is stored and it is the series that is stale. The dumps cannot tell which. Block R2 in section 5
prints the last day and the last non-zero day of every candidate input. The input whose last day is oldest is the
one that stopped.

**The fix.** If `pendle_buyback_bought_tokens` stopped: it is a feed fix in `fetch/pendle_buyback_chain.py`, and it
belongs to the A2 lane. If it never stopped and the cell is stale only because purchases happen on 4 days in 14: the
stale limit for this series should follow its cadence, which is a rule change for Jake.

## 4. A4, report half: Hyperliquid circulating

### 4.1 The gap

| Figure | Tokens |
|---|---|
| Our cell on the live build | 300,343,896 |
| CoinGecko now | 237,565,627 |
| Gap | 62,778,269 |
| Gap as a share of CoinGecko's figure | 26.4% |
| Gap as a share of our figure | 20.9% |

### 4.2 What our figure includes and excludes

Our figure is Hyperliquid's own `tokenDetails.circulatingSupply` less the HyperEVM zero-address balance.
The rule is `config.HYPERLIQUID_R22`, decided in round 22.

It excludes:

- The team wallet 0x43e9abea. It held 238.36M HYPE on 2026-11-25, all of it staked. It is the unvested
  core-contributor allocation. It is out until each tranche vests.
- The Assistance Fund 0xfefe. It held 49.31M HYPE on 2026-11-25. It is treated as burned.
- The future emissions pot, 409.6M HYPE.
- The HyperEVM zero address, 0.32M HYPE of burned gas.

It includes:

- The Hyper Foundation wallet 0xd57ecca4. It staked 60.66M HYPE on 2026-11-25.
- The Community Grants wallet 0xa20fcfa0. It held 2.88M staked and 0.105M spot.
- All HYPE staked by ordinary holders, and everything else in circulation.

The Foundation and Grants tokens count in circulating and come off the free float. So the free float does not
depend on this choice. The market cap does.

### 4.3 What CoinGecko's figure includes and excludes

CoinGecko publishes no wallet list. The composition below is inferred from the arithmetic on 2026-11-25, recorded
in `config.HYPERLIQUID_RULE_REFERENCES`.

| Step | Tokens on 2026-11-25 |
|---|---|
| CoinGecko | 237,661,044 |
| plus the Hyper Foundation stake | 60,663,960 |
| plus Community Grants, stake and spot | 2,980,905 |
| less an unnamed residual | 258,082 |
| equals ours | 301,047,827 |

So CoinGecko leaves out the Foundation and the Grants wallets, and we count them in. That one difference of rule
is the whole gap to within 0.3M HYPE. On that day the two wallets came to 63,644,865 HYPE.

Today's gap is 62,778,269. That is 866,596 less than the two wallets held on 2026-11-25. The container cannot
attribute that change. Block R3 in section 5 prints the two wallets and the other legs on the live store.

CoinMarketCap reads about 252M. Config records that it takes the Assistance Fund out of a figure that already
leaves it out.

### 4.4 The exception as config holds it

`config.INDUSTRY_CIRCULATING["exceptions"]["Hyperliquid"]` keeps our first-party figure. Its stated reason is:
"Hyperliquid's own tokenDetails reads 300.8M; CoinGecko sat flat at 222M from June to October and reads 238M now
(237,577,640 on 2026-12-07); CoinMarketCap 251M".

The rule's own test for an exception is that the industry figure is provably stale. The record now shows:

- CoinGecko was flat at 222.45M from 2026-05-27 to late October. That was stale.
- CoinGecko moved to 238M and has tracked since. It read 237,661,044 on 2026-11-25, 237,577,640 on 2026-12-07 and
  237,565,627 on 2026-12-09.
- So CoinGecko is no longer stale. The remaining gap is a difference of rule about two issuer wallets.

That is the decision for Jake. If the exception stands, market cap stays about 26% above CoinGecko's for a stated
reason. If it ends, Hyperliquid switches like the other eight, market cap falls by about 21%, and the free float
does not move.

### 4.5 The note is wrong on more than its two figures

The note is `config.MCAP_BASIS_NOTE["Hyperliquid"]`. It shows on the Summary market cap cell.

- It quotes our figure as 238.10M HYPE on 2026-10-27. The cell reads 300,343,896.
- It quotes CoinGecko as 222.45M, unchanged since 2026-05-27. CoinGecko reads 237,565,627.
- It gives the gap as 15.65M, or 7.0%. The gap is 62.78M, or 26.4%.
- It says our figure is tokenDetails "less the Hyper Foundation and Community Grants wallets from 2026-10-11".
  That was the rule of 2026-10-11. Round 7 and round 22 reversed it. Those two wallets are now counted in.
- It says "that difference is not attributed". It is attributed, to those same two wallets.
- So the note describes the opposite of what the cell does. The lane that corrects it should rewrite the
  composition sentence, not only the numbers.

The Summary market cap cell is amber for the same reason. Its handover overlap check compares our figure with
CoinGecko's and fails at 35.7% on the dump. That amber stays for as long as the exception does.

## 5. Laptop block: the same answers on the live store

Run this in PowerShell 5.1 from the repo root, as one paste. **Every step is read-only.** It opens `metrics.db`
read-only and the reader workbook read-only, and writes nothing. If the first line prints LOCK HELD, stop there.

- R1 prints the A1 list from the live reader: every Summary number of a frozen project that is not green.
- R2 prints the last day and last non-zero day of each Pendle buyback input.
- R3 prints the legs of Hyperliquid's circulating.
- R4 prints Aethir's revenue days over the last 70 days.

```powershell
& {
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

@'
import sqlite3, re
from openpyxl import load_workbook
import config

# R1. the Summary numbers that count toward confidence and are not green
wb = load_workbook("token_metrics.xlsx")
ws, dat = wb["Summary"], wb["_data"]
heads = {c.column_letter: c.value for c in ws[4] if c.value}
want = ("Market cap", "FDV", "Protocol revenue, annualised", "Archetype key", "Holder value yield",
        "Dilution, % of market cap", "Net holder yield", "Net float pressure", "Buying pressure on float, % a year",
        "Total dilution, % of float", "Total dilution, tokens a year", "Net supply change, % a year",
        "Net supply change, 90 days", "Payout ratio")
conf = [k for k, v in heads.items() if v == "Confidence (share green)"][0]
def number(cell):
    v = cell.value
    if isinstance(v, (int, float)):
        return True
    if isinstance(v, str) and v.startswith("="):
        m = re.fullmatch(r"=_data!\$?([A-Z]+)\$?(\d+)", v)
        return (not m) or isinstance(dat[m.group(1) + m.group(2)].value, (int, float))
    return False
def fill(cell):
    return str(cell.fill.fgColor.rgb)[-6:] if cell.fill and cell.fill.fill_type else "none"
print("R1. SUMMARY, NOT GREEN")
for row in ws.iter_rows(min_row=5):
    name = row[0].value
    if name not in config.FROZEN_PROJECTS:
        continue
    r = row[0].row
    note = (ws[conf + str(r)].comment.text.split("\n")[0] if ws[conf + str(r)].comment else "")
    print("==", name, "|", note)
    for col, head in heads.items():
        if head not in want:
            continue
        c = ws[col + str(r)]
        if number(c) and fill(c) == "D6E9CE":
            continue
        kind = "NUMBER" if number(c) else "not counted: " + str(c.value)
        why = (c.comment.text if c.comment else "").replace("\n", " ")
        i = why.find("AMBER")
        print("   ", head, "|", kind, "| fill", fill(c), "|", (why[i:i + 170] if i >= 0 else why[:170]))

db = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
def last(project, metric):
    a = db.execute("SELECT count(*), min(substr(date,1,10)), max(substr(date,1,10)) FROM metrics WHERE project=? AND metric=?",
                   (project, metric)).fetchone()
    b = db.execute("SELECT max(substr(date,1,10)) FROM metrics WHERE project=? AND metric=? AND value<>0",
                   (project, metric)).fetchone()
    c = db.execute("SELECT value, source FROM metrics WHERE project=? AND metric=? ORDER BY date DESC LIMIT 1",
                   (project, metric)).fetchone()
    print("   %-34s rows %5d  %s..%s  last non-zero %s  latest %s  %s" % (
        metric, a[0], a[1], a[2], b[0], c[0] if c else None, (c[1] if c else "")[:50]))

# R2. Pendle: which buyback input stopped
print("R2. PENDLE BUYBACK INPUTS")
for m in ("pendle_buyback_bought_tokens", "pendle_buyback_paid_tokens", "pendle_distributed_tokens",
          "holders_revenue_usd_defillama", "holders_revenue_usd", "revenue_usd"):
    last("Pendle", m)
for r in db.execute("SELECT * FROM fetch_status WHERE project='Pendle'"):
    print("    fetch_status:", " | ".join(str(x)[:60] for x in r))

# R3. Hyperliquid: the legs of circulating
print("R3. HYPERLIQUID CIRCULATING LEGS")
for m in ("circulating_supply_tokendetails", "circulating_supply_first_party", "excluded_wallets_tokens",
          "staked_noncirculating_tokens", "team_wallet_tokens", "hyperevm_zero_address_balance",
          "burn_address_balance", "circulating_supply"):
    last("Hyperliquid", m)

# R4. Aethir: the revenue days behind the 30-day change
print("R4. AETHIR revenue_usd, DAYS ABOVE 0 IN THE LAST 70 DAYS")
last("Aethir", "revenue_usd")
for r in db.execute("SELECT substr(date,1,10), value FROM metrics WHERE project='Aethir' AND metric='revenue_usd' "
                    "AND value<>0 AND date >= date('now','-70 days') ORDER BY date"):
    print("   ", r[0], round(r[1]))
'@ | python -
}
```

What to read off it:

- R1. It is the live version of section 1.4. A NUMBER with fill none, F7F8FA, FFF2CC or F2F2F2 is finding 2.
  The block was dry-run against the baseline reader and store, and its counts match each row's confidence note.
- R2. If `pendle_buyback_bought_tokens` has rows to yesterday, the feed is alive and the stale flag is the cadence.
  If its last day is old or it has no rows, that is the input that stopped, and its last day is when.
- R3. `circulating_supply_tokendetails` less `hyperevm_zero_address_balance` should equal our cell, 300,343,896.
  `excluded_wallets_tokens` is the Foundation and Grants holding. Against 62,778,269 it shows what CoinGecko's gap
  leaves unexplained today.
- R4. The -96.6% is right if the latest 30 days hold no large day and the 30 before hold one.

## 6. For lane B-core: the Data label counts

One row per frozen project, on the dump build. Columns:

- `slots` is 14 for every project.
- `counted` is the slots that hold a number. `not_counted` is the blocked, n/a and parked slots.
- `green` is the counted slots whose source cell is green.
- `shape_only` is the counted slots whose band names only shape caveats.
- `data_caveat` is the counted slots whose band names any data caveat.
- `noband_sound`, `noband_shape`, `noband_data` are the counted slots whose source cell has no band, split by
  what their inputs carry. See finding 2 and finding 3.
- `sound_strict` = green + shape_only. It treats every no-band slot as not sound.
- `sound` = green + shape_only + noband_sound + noband_shape. It is the count Jake's B5 rule describes: a number
  with only a shape caveat counts as sound. Use this one.
- `key_waiting` is 1 where the category key slot is not a number.

```
project,slots,counted,not_counted,green,shape_only,data_caveat,noband_sound,noband_shape,noband_data,sound_strict,sound,key_waiting
Aerodrome,14,13,1,2,4,4,0,2,1,6,8,0
Chainlink,14,14,0,3,7,0,0,3,1,10,13,0
Aethir,14,10,4,3,3,0,1,0,3,6,7,0
Hyperliquid,14,12,2,4,4,1,0,0,3,8,8,0
Morpho,14,7,7,3,0,3,1,0,0,3,4,1
GEODNET,14,14,0,8,2,0,0,4,0,10,14,0
Plume,14,14,0,8,2,0,1,0,3,10,11,0
World Mobile,14,7,7,4,2,0,0,1,0,6,7,1
Pendle,14,8,6,5,1,2,0,0,0,6,6,1
Pyth,14,3,11,2,0,1,0,0,0,2,2,1
Ethereum,14,13,1,9,0,0,1,0,3,9,10,1
Solana,14,10,4,7,2,0,1,0,0,9,10,1
Maple,14,7,7,5,2,0,0,0,0,7,7,1
Uniswap,14,14,0,10,0,0,0,3,1,10,13,0
Ether.fi,14,8,6,6,2,0,0,0,0,8,8,1
Sky,14,12,2,9,0,0,0,3,0,9,12,0
Aave,14,8,6,7,0,0,1,0,0,7,8,0
Fluid,14,8,6,8,0,0,0,0,0,8,8,1
Near,14,7,7,7,0,0,0,0,0,7,7,1
OriginTrail,14,7,7,7,0,0,0,0,0,7,7,1
```

Notes for B5:

- The denominator matters. `sound ÷ counted` repeats today's weakness: Near and OriginTrail read 7 of 7.
  `sound ÷ slots` does not: they read 7 of 14. Jake's rule says "Thin: half or fewer, or the category's key number
  is waiting on data". Both tests point the same way for those two. B-core should say which denominator it used.
- "Total dilution, tokens a year" is the same source cell as "Total dilution, % of float". If B5 counts headline
  numbers, it should count that cell once. Then `slots` is 13 and each dilution entry above drops by one.
- OriginTrail's key reads "no emissions". That is a code, so `key_waiting` is 1 here, but it is a ranked answer and
  not a wait. Aerodrome's key is a number on a parked row.
- These counts are the dump's. The live build has more rows, so fewer slots wait there. Block R1 gives the live list.

## 7. What this lane did not do

- It changed no code, no config and no value.
- It ran no full build. It read the shared baseline only.
- It read nothing from the network.
- It did not correct the Hyperliquid note. Another lane owns that.
- It did not fix any A7 item. Each fix above would move a frozen reader or audit cell and waits on Jake's yes.
