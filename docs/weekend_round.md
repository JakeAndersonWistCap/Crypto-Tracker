# Weekend round, 2026-12-12 and 12-13 (R46)

This is the one running doc for the round. It is updated after each lane lands.

## Decisions for Jake

Each lane adds its own here, with options and a recommendation.

### From lane 1, the accuracy audit (options and sizes are in `docs/weekend_audit_prep.md`)

These came from the outside checks on the "before" build. Three plain bugs found by the same checks need no decision. They are fixed in lane 1's final run and each move is declared.

1. **A row that holds several days.** Ethereum's burn of 12-04 to 12-06 is one row, valued at the 12-06 price. It reads $4.63m. DefiLlama reads $6.96m for the same days. Revenue (annualised) reads $87.3m and would read about $97m. Options: a) value such a row at the mean price of its days, b) fill a missed Ethereum day from DefiLlama's daily burned fees as before 11-30, c) leave it until 2027-03-06. Recommended: b for Ethereum's burn and a as the rule for every other several-day row.
2. **Pyth's holder value yield.** It reads 2.2% from 41 days while the holder revenue beside it is held back. Options: a) hold the yield back too, b) keep it and say 41 days on the cell. Recommended: a. If Monday's store holds your 375-day Council scan, this closes by itself.
3. **Aethir's holder revenue (annualised).** It reads $0.29m because 39 days of burn are divided by 89 days. Its yield is measured since the burn went live on 2026-11-02. Options: a) annualise holder revenue since 2026-11-02 too, reading $0.66m with the label, b) leave it and label the cell. Recommended: a.
4. **Aerodrome's CoinGecko circulating during the token migration.** Twelve stored days read 273M to 363M against a real figure near 770M. Market cap reads 0 on 16 days. Holder value yield, dilution and net holder yield are each about 7% too large in size. Options: a) accept the rows, b) re-read CoinGecko's history on the laptop and overwrite if it now serves sane figures, c) declare the span and read our own view. Recommended: b first, then c if CoinGecko still serves the low figures. Monday's laptop block shows what it serves now.
5. **Uniswap revenue.** The input is DefiLlama's $105.0m. The UNI arriving at the dead address reads $120.7m at each day's price. The 12.9% is not reconciled. No option yet. Lane 1's final run looks for the cause first.

Two wording points go to lane 2 with no decision needed unless you object. The Glossary will say FDV is price times the total supply, which is what the build does. The fees row of `docs/charlie_check.csv` will be annualised by covered days like revenue.

### From lane 5, the dashboard plan (none is urgent; the plan is `docs/dashboard_plan.md`)

1. **Approach.** A: the daily build also writes a snapshot and one self-contained page. B: a server with a copy of the store. C: the reader through a spreadsheet viewer. Recommended: A.
2. **Hosted, or a file only.** Recommended: a file first, shared like the reader today. Host it after a week of use.
3. **Host and sign-in.** Recommended: Cloudflare Pages with Access and a one-time code by email, on an account in the firm's name. Azure Static Web Apps is an equal choice if the firm is on Microsoft 365.
4. **Who can see it.** Recommended: a named list of emails, held in the host's settings and never in the repo.
5. **Prices during the day.** Recommended: no. A live price would move market cap, FDV and every yield away from the reader and the frozen compare.
6. **Pages on the web.** Recommended: Home, Leaderboards and Project only. The workbook stays the full file.

## The ten numbers trusted least

This list is from the "before" build: fec5861 on your 2026-12-11 store. Lane 1's final run redoes it after the supply rule and the bug fixes.

| # | Number | Reads | Why |
|---|---|---|---|
| 1 | Aerodrome dilution % of market cap, holder value yield, net holder yield | 36.7%, 19.6%, -17.2% | The average market cap rests on CoinGecko's circulating during the token migration. Decision 4 above. |
| 2 | Aethir holder value yield, dilution, net holder yield | 0.9%, 21.0%, -20.1% | A bug: 39 days of burn over a 90-day average market cap. Circulating also moves under the supply rule. |
| 3 | Ethereum revenue (annualised) and FDV ÷ revenue | $87.3m, 2,025x | One three-day burn row valued at its last day's price. DefiLlama reads $95.9m. Decision 1 above. |
| 4 | Aerodrome revenue (annualised) and FDV ÷ revenue | $93.9m, 7.5x | A bug: 84 days of weekly epochs annualised over 90. On 84 days it reads $100.6m. DefiLlama reads $100.0m. |
| 5 | Aethir revenue (annualised) and FDV ÷ revenue | $7.4m, 15.1x | The same bug. The line is also inferred from a fee rate. |
| 6 | Chainlink revenue (annualised) and FDV ÷ revenue | $59.2m, 119x | A bug: revenue holds 13 weekly payments and fees 12, so revenue reads above fees. On the same days they read $55.1m and 128x. |
| 7 | Pyth holder value yield and dilution % of market cap | 2.2%, 5.0% | 41 days of buybacks over an 11-day average market cap. On the supply rule's 90-day market cap they read 1.5% and 3.3%. |
| 8 | Uniswap revenue (annualised) | $105.0m | Decision 5 above. |
| 9 | GEODNET holder value yield and dilution | 4.7%, 10.6% | They depend on which circulating is read before 2026-10-30. The supply rule lane settles it. |
| 10 | Sky revenue (annualised) and FDV ÷ revenue | $230.0m, 4.1x | Block Analitica's three complete months. DefiLlama's trailing 90 days read $168.7m and 5.6x. Two definitions and no third source. |

Close behind: Morpho's dilution of 18.7%, which has one modelled leg and no outside source. OriginTrail's revenue of $5.1m, which is a schedule with no outside source.

The verdict table is `docs/accuracy_audit.csv`. On the ten Charlie headlines it reads 44 "two sources agree", 123 "one source only", 21 "unverified" and 12 "wrong" out of 200. Market cap is "one source only" for all 20, because its only outside figure is CoinGecko, which is its input.

## What changed on your live headline cells

Nothing is merged yet. "Before" for the round is the code at fec5861 built on your 2026-12-11 store.

## Status of each lane

| Lane | Status |
|---|---|
| The supply rule | running |
| Lane 1, accuracy audit | the tools are built and run on the "before" build; the final run and the bug fixes follow the supply rule |
| Lane 2, the Charlie version | waits for lane 1 |
| Lane 3, speed | waits for the supply rule |
| Lane 4, testing and hardening | waits for the supply rule |
| Lane 5, live dashboard plan | done: `docs/dashboard_plan.md` |

## Laptop lines for Monday

Run these in Windows PowerShell from the repo root, after the weekend merge and after the day's daily run. Nothing here writes to the store and no step takes the store lock. Detail is in `docs/weekend_laptop_fresh_read.md`.

```powershell
python charlie_cg_markets.py 2>&1 | Tee-Object -FilePath logs\weekend_cg_markets.txt
python charlie_tools\fresh_read_keyed.py 2>&1 | Tee-Object -FilePath logs\weekend_fresh_read_keyed.txt
```

- The first line reads CoinGecko's markets once for the 20 projects. It prints `projects read: 20 of 20`.
- The second line re-reads the last 7 stored days of CoinGecko's price, market cap and circulating. It takes about a minute. A healthy store prints `more than 2% off: 0`.
- Send back the store as usual, with `logs\charlie_cg_markets.json`, `logs\fresh_read_keyed.json` and the two `.txt` logs.

More lines are added here as the other lanes land.

## What each lane did

### Lane 1, the accuracy audit: the tools and the first run

This part built the outside checks and ran them on the "before" build. It changed no build code and no stored row. The full account is `docs/weekend_audit_prep.md`.

- **The second calculation.** `charlie_tools/recompute.py` imports no build code and reads only the store. Of 520 cells, 383 match within 0.1% and 23 differ. Four of the 23 are build bugs, in two groups. The other 19 are legs the build forms at build time that the store does not hold. Each is named in the doc.
- **The trace.** `docs/accuracy_trace.csv` has 1,356 rows: cell, formula, stored series, source, first and last day, days of 90.
- **The fresh read.** 64 series were re-read from public sources in the container, 440 stored days. Two days were more than 2% off, both Fluid on 2026-12-09, a part day read early. The build already holds that day back. The CoinGecko half is the Monday block above. Explorer and Alchemy scans are not re-read anywhere, and the doc says why.
- **A second outside source.** Price agrees within 1.2% for all 20. Total supply agrees for 15. FDV agrees for 10. Market cap has one source only. Never the same source as input and check.
- **Sense checks.** Free float never reads above circulating on any project-day. Circulating never reads above total. Market cap never reads above FDV in the workbook. No negative flows and no duplicate days. Two workbook breaches were found: Chainlink revenue above fees, and Aethir's dilution against its legs. Both are bugs below.
- **Series health.** 493 findings on 169 series. Flat runs, gaps and stale series are all explained by class. Of 262 jumps, 159 are unexplained, in 36 series. The largest cluster is 2026-12-03 to 12-05 across unrelated series.
- **Bugs found, fixed in the final run.** A weekly line is annualised over 90 days though its rows hold 84, which makes Aerodrome's and Aethir's revenue 6.7% low. Aethir's yields divide 39 days of burn by a 90-day average market cap. Chainlink's revenue counts one more weekly payment than its fees.
- **Not done.** Token Terminal's page carries no figure in its HTML. Blockworks answered with a security checkpoint, which was not routed around.

### Lane 5, the live dashboard plan

- The plan recommends option A in three stages. The daily build also writes `dashboard.json` and one self-contained `dashboard.html`. Later the laptop pushes them to a private static host.
- The export copies stored cells from the finished reader file and does no arithmetic. A check compares every value with the reader file before anything is published. So the page shows the reader's numbers.
- About 1 MB of display data leaves the laptop. The keys, logins, store, fetch and both workbooks stay.
- The cost is about $0 a month for fewer than 50 viewers. Three prices in the plan came from search summaries and need checking on the providers' own pages before a decision. The plan lists them.
- A missed daily run leaves yesterday's page up, with its date on it.
- A server that rebuilds from the store would cost roughly $25 to $90 a month. It would have to run the same Python build, because the pages read the audit workbook, not the store.
- No option gives prices during the day. The store holds one row a day.
- Nothing was built or tested. The plan says so.

Later lanes are added below as they land.
