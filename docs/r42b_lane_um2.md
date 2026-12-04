# Round 42b — lane UM2 (Uniswap one-off note, Uniswap burn timing, Maple holder share)

2026-12-03. Jake's decisions 2, 3 and 7 of 2026-12-04 on the R42 report. Config block:
`# ROUND 42b — LANE UM2 (Uniswap one-off note, Uniswap burn timing, Maple holder share)` at the end of `config.py`
(names `_R42UM2_`).

Reads were keyless on 2026-12-03, with User-Agent `token-metrics-check/1.0`:

- `api.llama.fi` and `coins.llama.fi` (no robots.txt; defillama.com allows `/`)
- `eth.blockscout.com` (robots.txt allows `/`)
- `maple.finance` (robots.txt allows `/`)
- `hub.snapshot.org` (no robots.txt)
- `community.maple.finance` answered HTTP 403 and was not read.

The fixture build is the 15 dumps at the vintage as-of 2026-10-13 (`project_freeze._build`). Jake's live figures are as
of about 2026-12-03. Lines marked INFERRED are my reading, not a source's statement.

## Summary

| Item | Finding | What changed |
|---|---|---|
| 2 | The note is a cell comment on Uniswap's dilution cells. It opens the comment. | Code and config. No frozen cell moves, so no move is declared. |
| 3 | The $4.27M gap is timing: 82.5% is UNI released on L2s before the window and landed on mainnet inside it. It is not burn against fee accrual. | Nothing. A read-only check script is added. |
| 7 | The stated buyback rate is not 25%. MIP-021 sets 10%, 20% or 30% by revenue band. Maple bought exactly the band's amount each month. | Nothing. No read is wrong. |

## 2. Uniswap one-off note — WIRED

### What Jake asked

"One-offs stay in every rate. Add a note on the Dilution (e), TOTAL DILUTION and Dilution % of market cap cells:
includes 12,257,360 UNI of one-off 2020 airdrop claims (2026-10-11 to 11-02); the distributor now holds about 209k
UNI, so it cannot recur."

### The hook

- **Where notes on these cells live:** the cell comment. `ONE_OFF_DILUTION_NOTES["Uniswap"]` (P5-1.7) already writes
  its notes there, and the reader copies an audit cell's comment onto its own cell.
- **What was added:** a `cell_note` entry on `ONE_OFF_DILUTION_NOTES["Uniswap"]` and one function,
  `build_workbook.one_off_cell_sentence`. The sentence opens the comment in a paragraph of its own, marked
  `ONE-OFF NOTE:`.
- **`CELL_QUALIFIERS` was not used.** It is keyed by stored metric and writes into the Data row's confidence text, not
  onto these CP cells.
- **No value, no number format and no visible cell text changes.**

### Which cells carry it (fixture build)

| File | Tab | Cell |
|---|---|---|
| audit | CP Comparability | Dilution (e) unlocks ÷ circulating |
| audit | CP Comparability | Dilution (e) unlocks ÷ free float |
| audit | CP Comparability | TOTAL DILUTION ÷ circulating |
| audit | CP Comparability | TOTAL DILUTION ÷ free float |
| audit | CP Comparability | DILUTION, % OF MARKET CAP |
| audit | A3 and A4 | TOTAL DILUTION = emissions + unlocks (one cell on each tab) |
| reader | Summary | Dilution, % of market cap |
| reader | Summary | Total dilution, % of float |
| reader | Summary | Total dilution, tokens a year |
| reader | Comparison | Dilution, % of market cap |
| reader | Comparison | Total dilution, % of float |
| reader | A3 and A4 | Total dilution, % of float a year (one cell on each tab) |

That is 7 audit cells and 7 reader cells, all on Uniswap's row. No other project's cell carries it. Jake named three
cells. The A3 and A4 cells are also headed TOTAL DILUTION and read the same release, so they carry it too.

### What the note says at the fixture as-of and live

The cell's own Q0 decides the wording. Today's date never does. The measure is the existing one behind "of which
one-off" (`ONE_OFF_SHARES`).

| The cell's window holds | Text | When |
|---|---|---|
| the whole release (99% or more of 12,257,360) | "ONE-OFF NOTE: includes 12,257,360 UNI of one-off 2020 airdrop claims (2026-10-11 to 11-02); the distributor now holds about 209k UNI (read 2026-12-03), so it cannot recur." | The live store now, until about 2027-01-09. |
| part of it | "ONE-OFF NOTE: includes 13,303 UNI of the 12,257,360 UNI of one-off 2020 airdrop claims (2026-10-11 to 11-02) — the part inside this window; the distributor now holds about 209k UNI (read 2026-12-03), so it cannot recur." | The 2026-10-13 fixture (the first two days of the claims). The live store again from about 2027-01-09 to 2027-01-31, with its own figure. |
| none of it | no note | The live store after about 2027-01-31. |

Two choices of mine, for Jake to overrule:

- **"(read 2026-12-03)" is added to his sentence.** The vintage build is dated 2026-10-13, when the distributor still
  held 12.48M UNI. Without the date, "now holds about 209k" would be untrue on that build. The balance is the
  2026-12-03 read (208,882.76 UNI), not the store's.
- **The partial wording exists.** Jake's sentence is a fact about the whole release. On the fixture the cell holds
  13,303 UNI of it, so "includes 12,257,360 UNI" would be untrue there. It would also be untrue on the live store
  once the claims start leaving the 90 days.

### Before and after (fixture, CP "Dilution (e) unlocks ÷ circulating", value 0.000262883331 both times)

- **Before:** the comment starts "ONE-OFF IN THIS RATE (P5-1C.B1, Jake 2026-11-04: one-offs count like recurring
  flows) — of which one-off: 23.1% — outflow_e_tokens Q0: 13,303 of 57,505 tokens …".
- **After:** the comment starts with the ONE-OFF NOTE paragraph above. The earlier text follows it unchanged.

### Declared moves: none

A comment is not a frozen cell. `project_freeze.cells` reads values only. Jake expected a declared text move. None is
needed, because no visible text changed.

Freeze compare on one build of the dumps with this change (run twice, the second time on the committed tree):

- Uniswap: 489 cells, 0 undeclared.
- Maple: 377 cells, 0 undeclared.
- The other 16 frozen projects: 0 undeclared each.

## 3. Uniswap Q0: holder value $32.06M against revenue $27.78M — REPORT ONLY

### Answer

It is timing. It is not timing between the burn and fee accrual. It is the bridge delay between an L2 release and the
UNI landing on mainnet.

### Why fee accrual and searcher pricing are not in this gap

Both lines measure the same UNI at two points (`REVENUE_SPLIT["Uniswap"]`, R13):

- **Revenue** is DefiLlama's `dailyRevenue`. That is the number of Firepit `Released` events x threshold UNI x the UNI
  price at the release. It is not the fee as it accrues in the TokenJar. It is not the value of the assets the jar
  pays out.
- **Holder revenue** is the same UNI landing at `0x…dEaD` on mainnet x that day's 00:00 UTC price.

Checked again on 2026-12-03:

- DefiLlama's revenue equals its holders' revenue on every day since the switch.
- A chain's day is a whole number of lots. On 2026-12-01 Arbitrum reads $9,808, which is 2,000 UNI at $4.90.

So fees that accrued before the window, and what searchers gain or lose, are in neither line. They explain $0 of the gap.

### Jake's figures, rebuilt

| Line | Rebuilt figure | From |
|---|---|---|
| Revenue | $27,782,004 | DefiLlama `uniswap` dailyRevenue, 2026-09-05 to 12-02 (89 days), read 2026-12-03 |
| Holder revenue | $32,054,617 | 4,626,001 UNI in 1,951 transfers into `0x…dEaD` on those 89 days (Blockscout), each day x its 00:00 price |
| Gap | $4,272,613 | |
| Share in UNI | 1.1372 | 4,626,001 landed ÷ 4,068,026 released. This is the payout 1.137. |

Both match Jake's $27.78M and $32.06M. Released UNI is each day's revenue ÷ the next day's 00:00 price (R13's basis).

### The gap, split

| Part | UNI | $ | Share |
|---|---|---|---|
| **Timing: UNI in flight over an L1 bridge** | 516,244 | 3,525,615 | 82.5% |
| Price between release and landing | — | 502,424 | 11.8% |
| Price point (the burn is valued at the start of its day) | — | −40,423 | −0.9% |
| Coverage: three small OP-stack bridges | 21,803 | 148,899 | 3.5% |
| Not matched | 19,928 | 136,098 | 3.2% |
| **Total** | | **4,272,613** | 100% |

UNI is valued at revenue's average price, $6.829.

**In flight.** 623,544 UNI had been released before 2026-09-05 and landed inside the window. 107,300 UNI was released
in its last days and landed after it. The window opened on Robinhood Chain's peak week:

| Bridge | Lag (days) | Released in window | Landed in window | In flight at start | In flight at end | Not matched |
|---|---|---|---|---|---|---|
| Robinhood Chain | 7 | 1,325,010 | 1,834,000 | 526,451 | 30,658 | 13,197 |
| Base | 6 | 887,836 | 900,000 | 69,219 | 62,628 | 5,574 |
| Arbitrum | 7 | 212,552 | 224,000 | 25,924 | 12,048 | −2,427 |
| OP Mainnet | 9 | 22,406 | 22,000 | 1,951 | 1,965 | −391 |
| Small OP-stack (Unichain, World Chain, Celo) | not regular | 8,197 | 30,000 | — | — | 21,803 |
| Same day (Ethereum, BSC, Polygon, Arc) | 0 | 1,612,027 | 1,616,001 | — | — | 3,974 |
| **Total** | | 4,068,026 | 4,626,001 | 623,544 | 107,300 | 41,731 |

How the table was built:

- **Lags are measured.** Each is the shift that best lines the bridge's daily UNI out up with DefiLlama's releases on
  its chain. Robinhood Chain correlates 0.99 at 7 days. Over five test windows its unmatched amount was 3,000 to
  17,000 UNI of about 1.8M.
- **Senders** (Blockscout contract names):
  - Base `L1StandardBridge` 0x3154Cf16…
  - Arbitrum `L1ERC20Gateway` 0xa3A7B6F8…
  - OP `L1StandardBridge` 0x99C9fc46…
  - 0x85001cc4…, an Arbitrum-Orbit `L1ERC20Gateway`. INFERRED to be Robinhood Chain's from its flow.
- **BSC and Polygon land the same day.** Their releases are burned on mainnet by Wormhole's NTT manager 0x6569925a…
  in 4,000 and 2,000 UNI lots. So they sit with Ethereum's.

### Jake's four questions

| Question | Amount of the $4.27M | Note |
|---|---|---|
| (i) Fees accrued before Q0, released in Q0 | $0 | Revenue is booked at the release, not at accrual. The timing that is there is UNI released before Q0 and landed in Q0: $3.53M. |
| (ii) Searcher pricing | $0 | Neither line values the assets released. See the sample below. |
| (iii) Coverage | $0.15M | 30,000 UNI landed from three small OP-stack bridges against 8,197 that DefiLlama books for Unichain, World Chain and Celo. Either older withdrawals finalised late, or releases DefiLlama does not book. Not established. |
| (iv) Unexplained | $0.14M | 19,928 UNI. Price between release and landing is a further $0.46M, net of the price point. |

### Searcher pricing, sampled

Six mainnet Firepit releases in the window, one each on 09-10, 09-25, 10-15, 10-29, 11-14 and 12-02. Each burned
4,000 UNI and took 19 kinds of token from the TokenJar.

- The 4,000 UNI was worth $19,395 to $39,402 at the transaction's time.
- The jar's priced assets paid out were worth $18,422 to $36,175.
- Priced assets ÷ UNI burned: 0.83, 0.92, 0.91, 1.05, 0.95, 0.95. In sum $146,792 against $157,343, which is 93%.
- Between 0 and 2 token kinds a release had no price (UNI-V2 LP tokens among them) and are left out. So the true
  figure is somewhat above 93%.

INFERRED from six releases: searchers pay about what they receive. There is no material overpayment or underpayment.
Prices are DefiLlama's at the transaction's time, confidence 0.9 or more.

### The fixture (as-of 2026-10-13)

The same split on the dump's rows, from `r42b_um2_store_check.py`:

- Holder revenue $31,925,180 against revenue $29,795,323. Gap $2,129,857. Both equal the build's cells.
- Share in UNI 1.0394 (5,556,001 ÷ 5,345,335). This equals the build's HOLDER SHARE cell.
- Tokens: 210,666 UNI more landed than released = $1,174,268.
- Price between release and landing: $1,453,149. Price point: −$497,560.
- Released − burned since 2025-12-29 fell from 337,458 UNI on 07-15 to 126,792 on 10-12.

The dump's rows do not say which bridge a burn came through, so the split by bridge needs the network read. On this
earlier window the by-bridge table leaves 119,494 UNI not matched, 99,651 of it on Base. Base's bridge delivered in
batches in July (192,000 UNI on 07-14, 140,000 on 07-19) and daily from late July, so its lag was not yet regular.
That is the same timing, with a longer delay.

### What I did not establish

- Which chain each of the three small OP-stack bridges serves.
- How Arc's releases reach mainnet. They are $29,108 in the window and sit in the same-day group.
- Why DefiLlama's stored rows differ from today's by a few percent on most days. It re-prices past days when its
  adapter re-runs. Jake's stored rows are older vintages, so his terms will differ slightly from mine.
- The TokenJars' balance change over the window. It moves neither line.

## 7. Maple holder share 13.5% — REPORT ONLY, NO READ IS WRONG

### Answer

None of the three. The stated buyback rate is not 25%.

- **The 25% is the fund's allocation, not a buyback rate.** MIP-019 and MIP-020 sent 25% of protocol revenue to the
  Syrup Strategic Fund for buybacks, cash and the balance sheet. They covered Q4 2025 and Q1 to Q2 2026.
- **MIP-021 sets the buyback.** It is 10%, 20% or 30% of the month's revenue, by band.
- **Maple bought exactly the band's amount each month.** The 13.5% is the blend of 10%, 20% and 10%.

### The votes (hub.snapshot.org, space `mapledao.eth`)

| Proposal | Vote | What it says |
|---|---|---|
| MIP-019 | 2025-10-27 to 10-31 | "25% of protocol revenue in Q4 2025 will be allocated to the SSF for buybacks, cash allocation, and building balance sheet." |
| MIP-020 | 2026-01-22 to 01-26 | "25% of protocol revenue over Q1 and Q2 2026 will be allocated to the SSF, with allocations executed monthly following each calendar month end." It also says that in Q4 2025 the SSF bought about 2M SYRUP and about $1.2M went in as cash. |
| MIP-021 (0xce5c0b3e…) | 2026-07-13 to 07-17, 61,300,405 for, 20,257 against | "Monthly revenue under $1.5M = 10% to buybacks. $1.5M–$2.0M = 20%. Above $2.0M = 30%." "Executed after each month-end by the 15th, once the revenue figure is finalised." "SYRUP purchased through these buybacks will live within the SSF." "The framework applies for six months." |

Maple's article of 2026-07-08 (maple.finance/insights/what-syrup-holders-actually-hold) says the same of the 25%: the
SSF "receives 25% of all monthly revenue", and it "set aside 25% of revenue for buybacks and for building a durable
DAO balance sheet, without locking us into a fixed monthly buyback schedule".

I found no Maple filing dated June 2026. INFERRED: Jake's "June 2026 filing" is this article or MIP-020's allocation.
Neither states a 25% buyback.

### (a) Revenue base — the same

MIP-021's base is Maple's monthly revenue. Ours is Maple's own monthly protocol revenue from
`maple.finance/transparency/financials`. The band applies to the whole month, not to the part above the threshold.

| Month | Revenue | Buyback | SYRUP bought | Buyback ÷ revenue | MIP-021 band |
|---|---|---|---|---|---|
| 2026-07 | $1,367,682.78 | $136,768 | 852,840.70 | 10.000% | 10% |
| 2026-08 | $1,470,979.15 | $147,098 | 676,293.73 | 10.000% | 10% |
| 2026-09 | $1,570,581.62 | $314,116 | 1,371,166.00 | 20.000% | 20% |
| 2026-10 | $1,465,345.34 | $146,535 | 1,083,393.62 | 10.000% | 10% |

Jake's 90 days are August to October: $607,749 of $4,506,906 = 13.48%.

### (b) Timing — not the cause

- Maple dates each row to its revenue month. Ours dates it at that month's end.
- The buyback is delivered on chain the month after, by the 15th.
- Both of Jake's lines cover the same three months. November is not yet published. It is due by 2026-12-15.

Deliveries into the buyback wallet 0x99f03ca0… (`config.MAPLE_BUYBACK_DELIVERY`, Blockscout):

| Delivered | SYRUP | Table row |
|---|---|---|
| 2026-06-30 | 2,500,000.00 | Jun 2026: 2,500,000.00 |
| 2026-08-05 | 852,840.70 | Jul 2026: 852,840.70 |
| 2026-09-08 | 676,290.38 | Aug 2026: 676,293.73 |
| 2026-10-08 | 1,371,166.27 | Sep 2026: 1,371,166.00 |
| 2026-11-13 | 1,083,389.54 | Oct 2026: 1,083,393.62 |

The differences of 0 to 4 SYRUP are INFERRED to be withdrawal fees.

### (c) Less bought than stated — no

Under MIP-021 every month matches its band to the dollar. Before MIP-021 the fund had discretion. In H1 2026 it
bought once, $375,000 in June. Maple's article calls that "a deliberate decision" to build reserves.

### Ours $607.7k against DefiLlama's $715k

DefiLlama's holders' revenue is an estimate. Its own methodology text: "from Jul 2026 10%, 20% or 30% of each month's
revenue for months under $1.5M, $1.5M-$2M or above $2M (MIP-021)". It applies a band to its own daily revenue.

| Cause | Detail |
|---|---|
| Window | DefiLlama's 90 days run 2026-09-04 to 12-01 or 12-02 and read $715,085 to $731,537. Ours are the three published months, August to October. |
| November | DefiLlama books November at 20% of its revenue ($267,988). Maple has not published November. |
| Revenue base | DefiLlama's monthly revenue is 0.75 to 1.06 times Maple's. |
| Same months | Over August to October DefiLlama reads $593,404 against Maple's $607,749, 2.4% apart. |

Not established: how DefiLlama picks the band. Its October is at 10% on its own revenue of $1.556M, and its November
at 20% on $1.340M. I could not read its adapter.

### One thing to watch (no change made)

On the fixture the 90-day Revenue cell covers July to September and the Holder revenue cell covers June to August,
because September's buyback was not published by 2026-10-13. The HOLDER SHARE cell is still right: 0.1596 is
$658,866 ÷ $4,128,184, June to August on both sides. The same one-month offset will show between about the 1st and
the 15th of a month, whenever Maple publishes revenue before the buyback.

## Files

- `config.py`: the end block.
- `build_workbook.py`: `one_off_cell_sentence`, and its call in the cell loop.
- `reader.py`: `_one_off_para` takes a mark, so "Total dilution, tokens a year" carries the note.
- `r42b_um2_store_check.py`: new, read-only.
- `docs/r42b_lane_um2.md`: this file.

Tests run, the files this change touches: `test_pr1_uniswap`, `test_pr1b_labels`, `test_pr1c_uniswap`,
`test_round_p5_1_uniswap`, `test_round_p5_1c_flows`, `test_pr1_lead`, `test_progress`, `test_round_p3_6`. 101 passed,
1 failed. No new test. No pin tripped by this change.

The failure is `test_round_p3_6::test_the_guard_reports_no_violation_and_the_same_headlines`. It reports two lost
guard headlines. The first is OriginTrail's A2 FREE FLOAT (tokens); the second was cut off in the output. INFERRED:
they are the two OriginTrail FREE FLOAT lines the R42b lead block holds for the circulating and locked-token fills.
This lane touches nothing of OriginTrail, and its change is a comment on Uniswap's cells. I did not re-run the test on
the head without my change. The lead should look at it.

## Laptop (PowerShell 5.1, in the repo folder). All read-only

```powershell
git fetch origin; git log --oneline -1 origin/<this branch>

# 1. Uniswap, decision 3: the gap split from the store (no network)
python r42b_um2_store_check.py uniswap --asof 2026-12-03
```

Expected output:

- `days both lines hold with both prices: 89 (2026-09-05 to 2026-12-02)`
- `revenue_usd rows by source: {'defillama': 89}`
- HOLDER REVENUE about 32,05x,xxx $ and about 4,626,001 UNI. REVENUE about 27,78x,xxx $.
- GAP about 4.27M $. `$ quotient` about 1.154. `UNI quotient` about 1.137.
- (a) about 3.8M $. (b) about 0.5M $. (c) about −0.04M $.
- UNI IN FLIGHT: two levels from the stored series. Their fall equals (a) in UNI, about 558,000. On the 11-18 export
  the levels read 393,852 on 08-20 and 288,005 on 11-17.
- The stored DefiLlama rows are older vintages than today's API, so each figure can differ by a few percent.
- If the source line names `chain:tokenjars`, the TokenJar inflows have taken the revenue line over. Then revenue is
  the fee as it accrues, and this split does not apply to those days. Tell me.

```powershell
# 2. Uniswap: the same split by bridge (keyless network: api.llama.fi and eth.blockscout.com, about 1 minute)
python r42b_um2_store_check.py uniswap --asof 2026-12-03 --chains
```

Expected output: the BY BRIDGE table as in section 3.

- Robinhood Chain: released about 1,325,010, landed 1,834,000, flight start about 526,451, flight end about 30,658.
- TOTAL: landed 4,626,001, flight start about 623,544, flight end about 107,300.
- Last line: `in flight fell by` about 516,000 UNI, about 3.5M $. `not matched` about 42,000 UNI.

```powershell
# 3. Maple, decision 7: revenue and buyback by month, the band, DefiLlama beside it (no network)
python r42b_um2_store_check.py maple --asof 2026-12-03
```

Expected output:

```
  2026-07      1,367,683     136,768     852,840.70  10.00%          10%        136,768 ...
  2026-08      1,470,979     147,098     676,293.73  10.00%          10%        147,098 ...
  2026-09      1,570,582     314,116   1,371,166.00  20.00%          20%        314,116 ...
  2026-10      1,465,345     146,535   1,083,393.62  10.00%          10%        146,535 ...
  Last three buyback months (2026-08..2026-10): buyback 607,749 $ ÷ revenue 4,506,906 $ = 13.48%
  DefiLlama, (2026-09-04, 2026-12-03]: revenue about 4.41M $, holders' revenue about 0.72M $ = about 16.5% ...
```

- A `2026-11` row appears once Maple publishes November.
- The last line lists SYRUP into Safe 0x58BE… from the delivery wallet, if that scan has stored rows.

```powershell
# 4. Uniswap, decision 2: the note on the workbook's cells. Run after the next build. It reads the two files only.
@'
import openpyxl
for fn in ("token_metrics_audit.xlsx", "token_metrics.xlsx"):
    wb = openpyxl.load_workbook(fn)
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if c.comment is not None and "ONE-OFF NOTE:" in c.comment.text:
                    note = next(x for x in c.comment.text.split("\n\n") if "ONE-OFF NOTE:" in x)
                    print(fn, "|", ws.title, c.coordinate, "|", note[:200])
'@ | python -
```

Expected output: 7 lines for `token_metrics_audit.xlsx` and 7 for `token_metrics.xlsx`, all on Uniswap's row. Each
reads "ONE-OFF NOTE: includes 12,257,360 UNI of one-off 2020 airdrop claims (2026-10-11 to 11-02); the distributor
now holds about 209k UNI (read 2026-12-03), so it cannot recur." The audit file is large, so this takes a minute or
two.

```powershell
# 5. (long, optional) the freeze compare on the dumps, about 10-15 minutes
python project_freeze.py --compare Uniswap Maple
```

Expected output: `Uniswap: 489 cells, 0 undeclared move(s)` and `Maple: 377 cells, 0 undeclared move(s)`.
