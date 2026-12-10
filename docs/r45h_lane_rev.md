# R45h lane REV: Chainlink, Uniswap and Sky revenue against DefiLlama (2026-12-10)

This is a report lane. It changes no code, no config and no value. Its only output is this file.

Jake's items 1, 2 and 3 of his fifth message of 2026-12-10.

## What this was measured on

- The dump build of the current code (19a357a), built once with `project_freeze._build`. It is as-of 2026-10-13
  plus the append fixtures.
- The S13 code is the same at e3045a5, the commit of Jake's live build. Nothing after e3045a5 changes an S13 value.
  The only S13 change since is the cadence wording of `_s13d` views.
- Jake's figures come from his live build of 12:28 today. The dump windows end 2026-10-12. The live windows end about
  2026-12-09. Where the two differ, this report says so.
- Public reads made today, all keyless with User-Agent token-metrics-check/1.0:
  - DefiLlama's API (`api.llama.fi/summary/fees/<slug>` and `overview/fees`) and its adapter source on GitHub.
  - Ethereum logs through `mainnet.gateway.tenderly.co`, the repo's `config.LOG_RPC` endpoint.
  - Block Analitica's Sky P&L (`sky.data.blockanalitica.com`, the host `fetch/sky_accounting.py` reads). Its
    robots.txt answers 404.
- CoinGecko was not called. Dollar figures on days the dump does not hold need Jake's stored prices. Section 4 prints
  them.

## 1. Chainlink

### What the two S13 lines read

- `config.REVENUE_SPLIT["Chainlink"]` (R18, Jake 2026-11-24, decisions 4 (a) and 7 (b)):
  - fees: `customer_revenue_usd`. That is A2's customer revenue.
  - revenue: `actual_buyback_usd`. That is the LINK the Payment Abstraction contract 0x5680681E… pays into the
    Reserve 0x9A709B7B…, times that day's stored price. The tokens are `actual_buyback_tokens`, read by the
    `reserve_inflow` log scan.
  - holder revenue: `holder_value_revenue_usd`. That is the revenue-funded buyback credited by `HOLDER_VALUE`. For
    Chainlink it is the same Reserve inflow, held and not distributed (decision 4 (a)).
- `build_workbook._revenue_line_cols` reads each line through `s13_metric`. Chainlink has no same-covered-days view, so
  each line reads its own series. No metric alias touches them. `METRIC_ALIASES[("Chainlink", "fees_usd")]` only maps
  fees.
- `reader.s13_annualised` takes the CP 90-day cell x 365 ÷ the days the series covers.
- So revenue and holder revenue are one series. Both read $54.5m a year on the live build for that reason.
- On the dump both read $14,369,426 over 89 covered days, $58.93m a year.
- Staking rewards are in neither line. They are paid from the RewardVault, which is funded from released supply. They
  are outflow (a), on the dilution side.

### DefiLlama's "Chainlink Staking" line is not staking rewards

Jake's premise needs correcting.

- DefiLlama's parent `chainlink` has two children: "Chainlink Requests" and "Chainlink Staking".
- "Chainlink Staking" is DefiLlama listing 3905. Its `module` is `chainlink`. Its methodology URL is
  `dimension-adapters/fees/chainlink`.
- That adapter (read today) counts Revenue as "All the LINK tokens transferred from the PaymentAbstractionLayer to the
  Reserve contract". It names the same two addresses our scan reads. HoldersRevenue is the same transfers, tagged
  token buyback. Fees are the tokens the fee aggregator 0xd6e39d42… receives.
- The name "Chainlink Staking" is DefiLlama's label for the listing. The figure is the Reserve inflow, not staking yield.
- "Chainlink Requests" shows $0 revenue. It is node-operator payments, booked as supply-side revenue.
- DefiLlama today: revenue 30 days $4,500,063, 1 year $58.64m. Over 2026-09-12..12-10 it is $13,130,609.
- Our live $54.5m and DefiLlama's $54.0m (30 days x 12) agree because they count the same transfers.

The $4.50m Jake read as revenue_usd over 90 days is DefiLlama's 30-day figure to the dollar. It is most likely the Data
row's "Now" (30-day) cell, not its Q0 (90-day) cell. Section 4, line C1, prints both from the live audit.

### What the Reserve took in over the last 90 days, on chain

Every LINK Transfer into the Reserve 0x9A709B7B69EA42D5eeb1ceBC48674C69E1569eC6, read today from blocks 25,950,431 to
26,600,925:

| Day | LINK | From |
|---|---|---|
| 2026-09-17 | 97,459.26 | Payment Abstraction 0x5680681E… |
| 2026-09-24 | 88,105.46 | the same |
| 2026-10-01 | 74,703.04 | the same |
| 2026-10-08 | 82,480.36 | the same |
| 2026-10-15 | 89,161.56 | the same |
| 2026-10-22 | 88,443.78 | the same |
| 2026-10-29 | 92,789.02 | the same |
| 2026-11-05 | 94,523.58 | the same |
| 2026-11-12 | 106,252.81 | the same |
| 2026-11-19 | 128,907.56 | the same |
| 2026-11-26 | 122,450.36 | the same |
| 2026-12-03 | 134,682.47 | the same |
| **Total** | **1,199,959.25** | 12 weekly inflows, all from the Payment Abstraction contract |

- The four days the dump holds match our stored rows to the token. At the stored prices they are $4,336,639.
- The other 857,211 LINK fall after the dump's last day. Their dollars need Jake's stored prices. Section 4, line C2,
  prints each day at its stored price and the total.
- DefiLlama values the same 12 inflows at $13,130,609. That is about $53.3m a year.

Where the Payment Abstraction contract's LINK came from over 2026-09-12..12-10:

- 1,352,096.64 LINK from 0x8f3b89e0…, "GPV2CompatibleAuction v1.0.0". That is the converter that sells the fee tokens
  for LINK (docs/r15_chainlink_pack.md). This is customer money.
- 1,340,953.36 LINK from the RBACTimelock 0x08558d8b…. It is fed from released supply.
- The contract paid out 1,199,959.25 LINK to the Reserve and 1,340,953.36 LINK to 44 other addresses, the node
  operators of decision 6. The node-operator payout equals the timelock's inflow to the token.
- So none of the released-supply LINK reached the Reserve. The Reserve's inflow is covered by the converter's output.
  About 152,137 LINK of converter output was still in the contract at the window's end.

So the Reserve inflow is customer payments, converted to LINK, reaching the Reserve. That is Jake's rule.

### Which series the two lines should use under Jake's rule

- Revenue: keep `actual_buyback_usd`, the Reserve inflow. It is already customer payments reaching the Reserve.
- A2's customer revenue ($15.23m on the dump, about $14m live) is what customers were billed on chain. It is higher
  than the Reserve inflow by fees not yet converted and by timing. It stays the fees line.
- Holder revenue: keep the Reserve inflow, as decision 4 (a) holds it. The strict reading of decision 4 (b) puts it at
  $0, because the Reserve pays nothing out. That is Jake's call, already made once on 2026-11-24.
- No emissions-funded yield is in either line, so nothing nets against emissions here.

### The fix proposed

No series change. The cause was the reading of DefiLlama's label, not our figure.

The only proposed change is words. `REVENUE_SPLIT["Chainlink"]["revenue"]["route"]` names DefiLlama's cross-check as
"DefiLlama's 'chainlink' dailyRevenue". It could add that DefiLlama lists it under "Chainlink Staking", so nobody reads
the label as staking yield. That moves no value. Frozen cells moved: none.

### FDV ÷ revenue and the rankings

On the dump, none of these move under the proposal:

| Board | Measure | Chainlink |
|---|---|---|
| Biggest businesses | Revenue, annualised | $58.93m, 6th of 19 |
| Cheapest on revenue | FDV ÷ revenue | 219.2x, 14th of 18 |
| Cheapest on what holders get | Free-float market cap ÷ holder revenue | 157.4x, 8th of 9 |
| Value league table | FDV ÷ revenue | 14th |

The two alternatives, for comparison only, estimated on the dump:

- Holder revenue on the strict reading ($0). Four frozen cells move: CP "HOLDER REVENUE Q0 ($) — S13 line 3"
  14,369,425.6 -> 0; CP "HOLDER SHARE ... (S13)" 1.0 -> 0; reader Compare "Holder revenue, 90 days" and Business
  "Holder revenue, 90 days" 14,369,425.6 -> 0; Compare and Business "Holder share of revenue" 1.0 -> 0. Free-float
  market cap ÷ holder revenue becomes n/a and Chainlink leaves the "cheapest on what holders get" board. Holder value
  yield and the payout ratio read `holder_value_revenue_usd` through `HOLDER_VALUE`, not the S13 line. They would not
  move unless that decision changed too.
- Revenue on billed customer revenue (`customer_revenue_usd`). This does not meet Jake's rule, because it is not what
  reached the Reserve. CP revenue 14,369,425.6 -> 15,229,630.1. The holder share 1.0 -> about 0.94. Revenue a year
  $58.93m -> $62.46m. FDV ÷ revenue 219.2x -> 206.8x, still 14th. Biggest businesses 6th -> 5th, past Aave ($59.26m).

On the live build Jake's revenue is $54.5m. Section 4, line A1, prints the live FDV ÷ revenue and the three ranks.

## 2. Uniswap: holder revenue above revenue

### The two lines

| | Revenue | Holder revenue |
|---|---|---|
| Series the cell reads | `revenue_usd_s13d` | `holder_value_revenue_usd_s13d` |
| What it is | DefiLlama's dailyRevenue: Firepit `Released` events x threshold() UNI x the UNI price | UNI landing at 0x…dEaD (`gross_burn_tokens`, mainnet) x the price |
| Price point | the end of the release day (the next day's 00:00 UTC) | the start of the landing day (that day's 00:00 UTC) |
| Window | Q0, cut to the last day both lines hold (`S13_SAME_DAYS`) | the same days |
| Covered days, dump | 89 (2026-07-16..10-12) | 89 (the same) |
| Annualised | x 365 ÷ 89 | x 365 ÷ 89 |
| Dump, 90 days | $29,795,323 | $31,925,180 |
| Dump, a year | $122.19m | $130.93m |

- Neither line is valued at today's price. Both are UNI valued on their own day.
- Neither is fees in dollars as earned. DefiLlama's revenue is the UNI burned for each release, priced at the release.
  Holder revenue is the same UNI priced when it lands at 0x…dEaD.
- The windows and the annualisation are the same on both lines. That is not the cause.

### Which was off, and by how much

The two lines measure the same burns at two points. An L2 release lands at 0x…dEaD only after its bridge, about seven
days later. A mainnet release lands at once.

On the dump the $ ratio is 1.0715. It splits exactly into two parts:

- Tokens: 5,556,001 UNI burned against 5,345,335 UNI released on the same days. That is 1.0394. UNI released before
  the window landed inside it.
- Price: $5.746 per UNI burned against $5.574 per UNI released. That is 1.0309. The UNI price doubled over the
  window, and the later landing was priced higher.

Valued at the revenue line's own price per UNI, holder revenue would be $30,969,591. That is still 3.9% above revenue,
because of the UNI in flight.

So holder revenue is the line that departs from "fees reaching holders in this window". It counts UNI released before
the window, and it prices that UNI later. Revenue is right for what it measures.

On the live build the ratio is 121.7 ÷ 106.4 = 1.144. The container cannot split it, because the live price rows are
not here. On chain, 4,694,000 UNI landed at 0x…dEaD over 2026-09-11..12-09. September alone held 2,480,001, the
heaviest month since the switch, so the live window opens with a large amount in flight. Section 4, line U2, prints the
live split into a UNI ratio and a price ratio.

### The fix proposed

Holder revenue reads the revenue line's series, `revenue_usd_s13d`. The fee switch sends every protocol fee to the
burn, so the holder share is 1 by mechanism. DefiLlama books it the same way: its holdersRevenue equals its revenue on
every day. The burn as it lands stays beside it as the cross-check. It keeps the payout ratio, which already divides
UNI burned by UNI released on one basis (R13).

This changes R13's decision, which kept the burn as the holder revenue line. It needs Jake's yes.

Frozen cells it would move, estimated on the dump:

| Cell | Before | After |
|---|---|---|
| audit CP "HOLDER REVENUE Q0 ($) — S13 line 3" | 31,925,180.4 | 29,795,323 |
| audit CP "HOLDER SHARE = holder revenue ÷ revenue, per covered day (S13)" | 1.03941117 | 1.0 |
| reader Comparison "Holder revenue (S13), 90 days" (now Compare "Holder revenue, 90 days") | 31,925,180.4 | 29,795,323 |
| reader Comparison "Holder share (S13)" (now Compare "Holder share of revenue") | 1.03941117 | 1.0 |
| reader Business "Holder revenue (S13), 90 days" | 31,925,180.4 | 29,795,323 |
| reader Business "Holder share (S13)" | 1.03941117 | 1.0 |

Six frozen cells. The payout ratio cells (CP, Compare, Pays holders) stay at 1.03941117 under this proposal. If Jake
wants the payout ratio to follow the share again, as PR1.U7 had it, those cells move to 1.0 as well.

Not frozen, and not compared by the freeze (they are R45's added columns):

- All projects "Holder revenue (annualised)": $130.93m -> $122.19m. On the live build $121.7m -> about $106.4m.
- All projects "Free-float cap ÷ holder revenue": 35.5x -> 38.0x. Uniswap stays 5th on "cheapest on what holders get".
  Pendle is next at 54.0x.
- Holder value yield does not move. It reads `holder_value_revenue_usd`, not the S13 line.

## 3. Sky

### Is our S13 revenue after the savings cost

Yes. It already meets Jake's rule.

- The CP revenue line reads `sky_revenue_after_savings_usd_ba` (R6.1, Jake 2026-11-16).
- `fetch/sky_accounting.py` forms it each month as Block Analitica's P&L revenue (every income item) less the P&L
  expense items of subcategory "Savings".
- In 2026 the Savings items are SSR "USDS Savings (sUSDS)" and DSR "DAI Savings". Earlier months also held small
  "integration-boost" and "gnosis" items.
- It does not deduct the "Staking" subcategory. That is the stUSDS rate. R6.1 counted it as another expense.

### The window and the annualisation

- The series is monthly, dated to month-end. Q0 is the last three complete months. The annualisation divides by the
  days those months hold.
- Dump: July to September 2026. $21,463,743 + $17,830,379 + $17,404,810 = $56,698,931. x 365 ÷ 92 = $224.95m.
- Live: September to November 2026, read today from Block Analitica. $17,404,810 + $17,151,739 + $27,160,060 =
  $61,716,609. x 365 ÷ 91 = $247.54m. That is Jake's $247.5m.

### Why it reads $247.5m against DefiLlama's $179m

The window is not the cause. On the same three months DefiLlama is lower still.

| DefiLlama Sky Lending revenue | Amount | A year |
|---|---|---|
| September to November 2026, the same months as ours | $41,422,283 | $166.1m |
| 2026-09-11..12-09, trailing 90 days | $41,431,968 | $168.0m |
| last 30 days x 12 | $14,735,133 | $176.8m |
| last 365 days | $183,006,823 | $183.0m |

Jake's $179m sits between DefiLlama's 30-day and 1-year figures. Ours is $61.72m against DefiLlama's $41.42m on the same
months. The $20.29m gap has two parts:

| Month | Ours | DefiLlama | Gross income, ours less DefiLlama's | Savings deducted, DefiLlama's less ours |
|---|---|---|---|---|
| September | $17.40m | $13.44m | +$3.97m | $0.00m |
| October | $17.15m | $13.79m | +$3.25m | +$0.11m |
| November | $27.16m | $14.18m | +$10.39m | +$2.59m |
| **Total** | **$61.72m** | **$41.42m** | **+$17.61m** | **+$2.69m** |

The two columns add up to the gap: $17.61m + $2.69m = $20.30m.

- Gross income: Block Analitica's booked P&L income was $100.49m. DefiLlama's fees were $82.88m. DefiLlama's adapter
  (`fees/makerdao.ts`) takes a daily snapshot of annual run-rates from info-sky (stability fee, PSM fees, liquidation
  income) and divides each by 365. Block Analitica books every income item by month: the Primes, PSM, RWA and crypto
  vaults.
- Savings: we deducted $38.77m. DefiLlama deducted $41.47m. DefiLlama also deducts the stUSDS rate.
- November drives most of it. Block Analitica's November income rose to $37.21m, from $32.48m in October. Primes rose
  $3.6m, PSM $1.6m and the SKY-backed vaults $1.9m. Its November Savings fell to $10.05m, from $15.33m. The SSR item
  fell from $15.12m to $9.86m. DefiLlama's November savings cost fell less, to $12.64m. The cause of the SSR fall was
  not checked here. It is worth a look before November is relied on.

### The fix proposed

None is needed for Jake's rule. Our line is already after the savings rate paid to USDS holders.

One open question for Jake. stUSDS holders are also USDS holders paid a rate. DefiLlama deducts it. We do not. If Jake
counts it as part of the savings cost, the line becomes revenue less Savings less Staking.

| stUSDS rate (Block Analitica "Staking") | Jul | Aug | Sep | Oct | Nov |
|---|---|---|---|---|---|
| $ | 1,021,039 | 967,260 | 839,073 | 854,775 | 2,675,096 |

Frozen cells that choice would move, estimated on the dump (Q0 less $2,827,372):

| Cell | Before | After |
|---|---|---|
| audit CP "REVENUE Q0 ($) — S13 line 2, THE HEADLINE" | 56,698,931.3 | 53,871,559 |
| audit CP "HOLDER SHARE ... (S13)" | 0.153181144 | 0.1612 |
| audit CP "Supplier payout, fees only = (fees − revenue) ÷ fees" | 0.461393435 | 0.4883 |
| audit CP "Supplier payout per $ of fees ..." | 0.461393435 | 0.4883 |
| reader Comparison "Revenue (S13), 90 days" (now Compare "Revenue, 90 days") | 56,698,931.3 | 53,871,559 |
| reader Comparison "Holder share (S13)" (now Compare "Holder share of revenue") | 0.153181144 | 0.1612 |
| reader Business "Holder share (S13)" | 0.153181144 | 0.1612 |

Not frozen: All projects revenue $224.95m -> $213.73m, and FDV ÷ revenue 7.90x -> 8.31x. Sky stays 2nd on biggest
businesses and 1st on cheapest on revenue. On the live build revenue would read $230.0m a year instead of $247.5m.

Master revenue, Summary revenue and the payout ratio read other series (DefiLlama's revenue and Block Analitica's net
revenue before distributions). They do not move.

## 4. Laptop block: the live figures

Run it in PowerShell 5.1 from the repo root, as one paste. Every step is read-only. It opens the audit workbook, the
reader workbook and `metrics.db` read-only and writes nothing. If the first line prints LOCK HELD, stop there.

It was dry-run on the dump build. Its figures match the build's own cells and the Leaderboards tab.

- C1 prints Chainlink's five series, with the 30-day and 90-day cells side by side.
- C2 prints every stored Reserve inflow in the last 90 days at that day's stored price, and the total in LINK and $.
  It should total 1,199,959.25 LINK over the 12 days in section 1.
- U1 and U2 print Uniswap's two lines on their covered days and split the live $ ratio into UNI and price.
- S1 prints Sky's three Block Analitica series and their last four months.
- A1 evaluates the reader's All projects formulas and prints revenue, holder revenue, FDV ÷ revenue and the three
  ranks for the three projects and their neighbours.

```powershell
& {
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

@'
import os, re, sqlite3
from datetime import date, timedelta
from openpyxl import load_workbook

AUDIT = os.environ.get("REV_AUDIT", "token_metrics_audit.xlsx")
READER = os.environ.get("REV_READER", "token_metrics.xlsx")
DB = os.environ.get("REV_DB", "metrics.db")

def out(*a):
    print(" ".join(str(x) for x in a).encode("ascii", "replace").decode())

# the audit Data rows (values, not formulas)
wa = load_workbook(AUDIT, read_only=True, data_only=True)
rows = wa["Data"].iter_rows(values_only=True)
head = [str(h or "") for h in next(rows)]
def col(start):
    return next(i for i, h in enumerate(head) if h.startswith(start))
iNOW, iQ0, iDAYS, iLAST, iSRC = col("Now (flow"), col("Q0 (flow"), col("Q0: days of the 90"), col("Latest date"), col("Source")
want = {
    "Chainlink": ("actual_buyback_usd", "actual_buyback_tokens", "holder_value_revenue_usd", "revenue_usd",
                  "customer_revenue_usd"),
    "Uniswap": ("revenue_usd", "revenue_usd_s13d", "holder_value_revenue_usd", "holder_value_revenue_usd_s13d",
                "revenue_s13_share_tokens", "holder_value_revenue_s13_share_tokens", "gross_burn_tokens"),
    "Sky": ("sky_revenue_after_savings_usd_ba", "revenue_usd_ba", "sky_savings_cost_usd_ba", "revenue_usd"),
}
keys = {p + "|" + m for p, ms in want.items() for m in ms}
D = {}
for r in rows:
    if r and r[0] in keys:
        D[r[0]] = r
def show(p, m):
    r = D.get(p + "|" + m)
    if r is None:
        out("    %-40s no Data row" % m); return None
    out("    %-40s now %-16s Q0 %-16s days %-4s last %s  %s" % (m, r[iNOW], r[iQ0], r[iDAYS], str(r[iLAST])[:10], str(r[iSRC])[:40]))
    return r
def q0(p, m):
    r = D.get(p + "|" + m)
    try:
        return float(r[iQ0]), float(r[iDAYS])
    except (TypeError, ValueError):
        return None, None

db = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
def daily(p, m):
    return dict(db.execute("SELECT substr(date,1,10), value FROM metrics WHERE project=? AND metric=?", (p, m)).fetchall())

# C. CHAINLINK
out("C1. CHAINLINK: the series behind the S13 revenue and holder revenue lines (both should be the Reserve inflow)")
for m in want["Chainlink"]:
    show("Chainlink", m)
out("C2. CHAINLINK: every stored Reserve inflow in the last 90 days, at that day's stored price")
tk, px, us = daily("Chainlink", "actual_buyback_tokens"), daily("Chainlink", "price_usd"), daily("Chainlink", "actual_buyback_usd")
end = date.today()
st, su, sp = 0.0, 0.0, 0.0
for d in sorted(tk):
    if d >= (end - timedelta(days=90)).isoformat() and tk[d]:
        p = px.get(d)
        out("    %s  %14.2f LINK  price %s  x price %s  stored usd %s" % (d, tk[d], p, round(tk[d] * p) if p else "NO PRICE", us.get(d)))
        st += tk[d]; su += tk[d] * p if p else 0.0; sp += 1 if p is None else 0
out("    TOTAL %.2f LINK = $%.0f at each day's stored price (%d day(s) with no stored price)" % (st, su, sp))
out("    on chain, read 2026-12-10: 12 inflows 2026-09-17..12-03 = 1,199,959.25 LINK, all from 0x5680681E (Payment Abstraction)")

# U. UNISWAP
out("U1. UNISWAP: both S13 lines on the same covered days, each with its own price point")
for m in want["Uniswap"]:
    show("Uniswap", m)
(hu, hd), (ru, rd) = q0("Uniswap", "holder_value_revenue_usd_s13d"), q0("Uniswap", "revenue_usd_s13d")
(ht, htd), (rt, rtd) = q0("Uniswap", "holder_value_revenue_s13_share_tokens"), q0("Uniswap", "revenue_s13_share_tokens")
if None not in (hu, ru, ht, rt):
    out("U2. $ ratio %.4f = UNI ratio %.4f (burned %.0f / released %.0f) x price ratio %.4f ($%.3f per UNI burned / $%.3f per UNI released)"
        % (hu / ru, ht / rt, ht, rt, (hu / ht) / (ru / rt), hu / ht, ru / rt))
    out("    annualised: holder revenue %.0f (x365/%s)  revenue %.0f (x365/%s)" % (hu * 365 / hd, hd, ru * 365 / rd, rd))
    out("    holder revenue valued at the revenue line's price per UNI: %.0f" % (ht * ru / rt))
else:
    out("U2. a share-basis view is missing on this build: the one-basis split cannot be printed")

# S. SKY
out("S1. SKY: S13 revenue = Block Analitica revenue - the savings rate, last three complete months")
for m in want["Sky"]:
    show("Sky", m)
for m in ("revenue_usd_ba", "sky_savings_cost_usd_ba", "sky_revenue_after_savings_usd_ba"):
    s = daily("Sky", m)
    out("    %-36s %s" % (m, "  ".join("%s %.0f" % (d[:7], s[d]) for d in sorted(s)[-4:])))

# A. ALL PROJECTS, evaluated from the reader's own formulas over _data
out("A1. ALL PROJECTS: revenue, holder revenue and the two value ratios, with each board's rank")
wr = load_workbook(READER, data_only=False)
ws, dat = wr["All projects"], wr["_data"]
hr = next(r for r in range(1, 12) if ws.cell(r, 1).value == "Project")
heads = {ws.cell(hr, c).value: c for c in range(1, ws.max_column + 1) if ws.cell(hr, c).value}
def hcol(test):
    return next(c for h, c in heads.items() if test(str(h)))
cR = hcol(lambda h: h.startswith("Revenue (annualised)"))
cH = hcol(lambda h: h.startswith("Holder revenue (annualised)"))
cF = hcol(lambda h: h == "FDV")
cFR = hcol(lambda h: h.startswith("FDV") and h.endswith("revenue"))
cFH = hcol(lambda h: h.startswith("Free-float") and "holder revenue" in h)
def ev(r, c, depth=0):
    v = ws.cell(r, c).value
    if not (isinstance(v, str) and v.startswith("=")):
        return v if isinstance(v, (int, float)) else None
    e = v[1:]
    e = re.sub(r"_data!\$?([A-Z]+)\$?(\d+)", lambda m: repr(dat[m.group(1) + m.group(2)].value), e)
    def same_row(m):
        from openpyxl.utils import column_index_from_string
        return repr(ev(int(m.group(2)), column_index_from_string(m.group(1)), depth + 1))
    e = re.sub(r"\b([A-Z]{1,3})(\d+)\b", same_row, e)
    if not re.fullmatch(r"[0-9eE.+\-*/() ]+", e):
        return None
    try:
        return eval(e)
    except Exception:
        return None
tab = []
r = hr + 1
while ws.cell(r, 1).value:
    tab.append((ws.cell(r, 1).value, ev(r, cR), ev(r, cH), ev(r, cF), ev(r, cFR), ev(r, cFH)))
    r += 1
def rank(i, high_first):
    ok = sorted([t for t in tab if isinstance(t[i], (int, float)) and (t[i] > 0 or i == 1)], key=lambda t: t[i], reverse=high_first)
    return {t[0]: n + 1 for n, t in enumerate(ok)}
rb, rc, rh = rank(1, True), rank(4, False), rank(5, False)
for t in tab:
    if t[0] in ("Chainlink", "Uniswap", "Sky", "Aave", "Aerodrome", "Ether.fi", "Hyperliquid", "Near", "Pendle", "Pyth"):
        out("    %-12s revenue %-14s holder %-14s FDV %-16s FDV/rev %-10s ff/holder %-10s | rank biggest %s, cheapest on revenue %s, cheapest on holders %s"
            % (t[0], t[1] and round(t[1]), t[2] and round(t[2]), t[3] and round(t[3]), t[4] and round(t[4], 1),
               t[5] and round(t[5], 1), rb.get(t[0], "-"), rc.get(t[0], "-"), rh.get(t[0], "-")))
'@ | python -
}
```

## 5. What this lane did not do

- No code, config or value was changed. No test was added.
- CoinGecko was not called. The dollars of the eight Reserve inflows after 2026-10-13 need Jake's stored prices
  (line C2).
- The live Uniswap split into UNI and price is not computed here. It needs the live share-basis views (line U2).
- The cause of Block Analitica's November SSR fall was not traced.
- The moves listed are estimates from the dump build. None was built. Each waits on Jake's yes.
