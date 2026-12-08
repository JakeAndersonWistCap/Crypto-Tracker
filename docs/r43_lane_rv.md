# R43 lane RV: stale DefiLlama revenue, and Pyth's restated day

Jake's items 2 and 4 of 2026-12-07. Investigated on the dumps in fixtures/ and on DefiLlama's keyless summary endpoints, read 2026-12-07 at 18:54 UTC. The laptop block is docs/r43_laptop_block_rv.md.

## Item 2: why this morning's run stored nothing after 12-03

It was not a refusal, a guard or a failed call. DefiLlama's fees tier stopped itself before its budget ran out, and the same projects were left out again.

The fees tier has 300 s. It stops before a project when less time is left than its slowest project so far. This morning that was 137 s. So the tier reads about 150 s of projects and leaves the rest for the next run.

The Run Log row of this morning's run (stamped 09:17 UTC; the run started 05:31 UTC) says it: "defillama: STOPPED before its budget — 8 project(s) left for the next run, which starts at Ether.fi: Ether.fi, Aethir, Plume, Fluid, Aave, Pyth, Solana, OriginTrail". The defillama_tvl tier left the same eight.

The tier keeps a cursor, so the next run starts at the first project left out. That cursor did not hold. A run that finishes without stopping clears it. Plume's own run at 10:43 UTC read only Plume, finished, and cleared it. The same happened on 12-04: the 09:33 run left OriginTrail, and Plume's 12:01 run cleared the cursor. So each daily run started at the head of the scope again, and the tail ran out of budget again. There was no run on 12-05 or 12-06.

The last time the tail was read was 12-04 at 09:33 UTC. That read stored every day to 12-03. That is where Aave, Aethir, Ether.fi, Pyth and Solana stop.

Fluid stops at 12-02. Fluid was read in the same 12-04 run. DefiLlama's Fluid adapter had not served 12-03 yet at that hour, which is adapter lag. Fluid was not read again after that, for the reason above.

Near is read near the head of the scope. Its intents_revenue_usd comes from DefiLlama's near-intents listing, which is fed from Dune and runs late. Round D1 recorded it three days late in October. Today it serves 12-06, but it has no 12-07 row while the other listings have one. The dumps hold no Near rows from today, so I cannot see what it served at 09:17. The likely cause is adapter lag at 09:17. There is a second fault on top of it. The tier marked a project "read today" when any one of its series reached yesterday. Near's gas fees reached yesterday, so Near was marked, even with the Intents series stopping at 12-01. A later run that day would not read it again. Step R2 of the block shows which it was.

Aave's 12-04 to 12-06 revenue on DefiLlama is $9,627,582 (2,675,950 + 3,899,927 + 3,051,705).

## The fix (fetch/llama.py, existing readers only)

1. The fees and tvl tiers read the most-behind project first. The order comes from the store: the oldest newest-day among the DefiLlama series each project stored last time. A project with nothing held goes first. Ties keep the cursor's order. A project left out today is behind the ones that were read, so it goes first tomorrow. No scoped run can undo that.
2. A run clears the cursor only when its scope holds the cursor's project. A --project Plume run no longer wipes it.
3. A project is marked "read today" only when every series it read reaches yesterday. This is business.py's "NOT marked read today" rule, per series. A series that stops short leaves the project due, and the Run Log says which series and its last day. A series more than 14 days behind is taken as ended, so a retired listing cannot keep a project due forever.

Nothing about what is stored changed. No bound was loosened. The budget is unchanged. Tests: tests/test_r43_rv.py, plus the existing DefiLlama tier tests.

## Where each headline revenue comes from, and what on-chain reads can check it

| Project | Headline revenue | On-chain reads we already hold that can cross-check it |
|---|---|---|
| Aave | DefiLlama 'aave' dailyRevenue (fees less what suppliers keep). Not checked against Aave's own payouts. | aave_chain: buybacks bought (actual_buyback_tokens), the buyback Safe's holding, the DAO wallets (treasury_holding_tokens), the ecosystem reserve. None of them reads the Collector's income. They check where revenue goes, not its size. |
| Aethir | DefiLlama 'aethir' revenue, 20% of fees. The primary fees line is Aethir's own weekly network revenue (dashboard, first party). | The ATH burn to 0x...dEaD on Arbitrum (gross_burn_tokens, holder revenue since 2026-11-03), checked against the dashboard's cumulative burn. DefiLlama has booked $0 fees for Aethir every day since at least 12-02. |
| Ether.fi | DefiLlama 'ether.fi' parent dailyRevenue: Stake + Cash (an estimate, 1.38% of card spend) + Liquid + Borrowing. | The buyback reads (actual_buyback_tokens, programmatic_buyback_tokens), the treasury holding, and the Labs USDC sent to the buyback programme. |
| Pyth | DefiLlama parent 'pyth' revenue, the DAO's share: Pyth Pro, Entropy and Core. | The DAO and Council USDC token accounts (pyth_treasury_usdc, pyth_council_usdc, pyth_douro_usdc), the Council's buybacks from its vault (actual_buyback_tokens), the open DCA order. The monthly lump should show as USDC arriving in those accounts. |
| Solana | DefiLlama 'solana' dailyRevenue. gross_burn_tokens is derived from it (burned fee revenue / price), so it went stale with it. | getSupply.total each run (solana_burn_observed_tokens_per_day), the EpochRewards issuance, and r40_solana_burn_xcheck.py (burned = issuance less the change in supply). Artemis' burn CSV beside them. |
| Fluid | DefiLlama 'fluid' dailyRevenue, the treasury's part of fees. Secondary, aggregator only. | Fluid's buyback list matched to the buyback proxy's fills (halted since 2026-03-21), and the treasury holding. Nothing on chain reads the Liquidity layer's revenue. |
| Near | revenue_total_usd = gas revenue + Intents revenue + NEAR Perps revenue. Gas revenue is the chain's own burn from the block headers (BigQuery) x price. Intents and Perps are DefiLlama. | Gas: NearBlocks' fee total (in_fees) and DefiLlama's revenue beside the header burn. Intents: the three revenue wallets' daily intake on NearBlocks (buyback_fund_balance_eod, in_buyback). |

## Item 4: Pyth's revenue and DefiLlama restating it

DefiLlama restated one day: 2026-12-03. It did not restate the older days.

Our Pyth dump was read on 12-02 and holds revenue to 12-01. Over 2026-09-05 to 2026-12-01 it sums $1,611,139. DefiLlama's answer today for the same days sums $1,611,089. Two days moved: 10-05 by +$94 and 11-03 by −$145. Every other day matches to the dollar.

Your store sums $1,912,053 to 12-03. So it holds about $300,964 for 12-02 and 12-03 together. DefiLlama now gives $2.93 for 12-02 and $734,768 for 12-03. So your 12-03 is about $300,961, read on 12-04 at 09:33 UTC. That is the start of Pyth's monthly payment, which DefiLlama was still booking when we read it. It has since filled in the rest, $433,807 more. That is the whole gap: $2,345,861 less $1,912,053 is $433,808.

The fees line moved the same way: our 90 days to 12-01 are $2,689,088 against $2,689,004 now, and DefiLlama's 12-03 fees are now $1,224,614.

Does the store keep first-read values for restated DefiLlama days? For the fee family, no. Since round D5-0, fees_usd, revenue_usd and holders_revenue_usd (and their _defillama names) are re-read whole on every read. Every day the call returns is written over the stored one (ON CONFLICT DO UPDATE). The dumps show it: every Pyth and Aave fee-family row carries the 12-02 read time, every Solana row 12-03, every Plume fees_usd_defillama row 12-07. A restatement is also logged as "RESTATED BY THE SOURCE" in the Run Log. So a restated day keeps its old value only until the project is read again. Pyth's 12-03 is still the part day only because Pyth has not been read since 12-04.

Other DefiLlama series do keep old values. They are trimmed to the 30-day window, so a day older than that keeps the last value read inside the window. They are: Near intents_revenue_usd, intents_fees_usd, near_perps_revenue_usd and near_perps_fees_usd; Ether.fi cash_revenue_usd_defillama and cash_cashback_usd_defillama; Ether.fi holders_revenue_usd_defillama (a sum, source defillama:sum); Chainlink customer_revenue_requests_usd; Pendle boros_fees_usd, boros_revenue_usd and revenue_usd_defillama_unpriced; Plume vault_fees_usd, vault_revenue_usd_defillama and vault_supply_side_usd; Uniswap unichain_fees_usd; Hyperliquid hyperevm_gas_fees_usd and hyperevm_gas_burned_usd. Aerodrome's velo_* series keep their whole history, so they follow the source. Plume's dump shows it: 369 vault_fees_usd rows read on 12-04 and 30 read on 12-07. The Near Intents series is part of a headline. I have not changed this. Say if you want those series re-read whole like the fee family.

## Frozen cells

The change is in the fetch path only. It changes no build input, so no frozen cell moves from the code: `python project_freeze.py --compare all` on this branch prints 0 undeclared moves for all 20 frozen projects. The laptop fill will change stored values Jake's next dumps carry: Aave, Aethir, Ether.fi, Pyth, Solana and Fluid revenue and fees to 12-06, Pyth's 12-03, and Near's Intents days. Those reach frozen cells only through a re-dump, which needs Jake's yes.

## R44 C11 (Jake 2026-12-08): Near Intents and Perps re-read whole

Jake said yes. Near's intents_revenue_usd, intents_fees_usd, near_perps_revenue_usd and near_perps_fees_usd are now kept
whole on every read, like the fee family. They are named in config.DEFILLAMA_REREAD_SERIES, because their source is
`defillama:<slug>` and the fee family's test matches only `defillama`. A restated day is written over on the next read,
and token_metrics.restatement_lines logs each quarter that moves. Other component series keep the 30-day window.
Tests: tests/test_r44_near_reread.py.
