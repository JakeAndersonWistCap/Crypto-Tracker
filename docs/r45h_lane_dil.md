# R45h lane DIL: dilution on Hyperliquid, Uniswap and Pyth (items 4, 5 and 6, 2026-12-10)

Report lane. No code, config or value changed. Branch from `claude/post-freeze` at 19a357a. Not pushed.

## 0. Basis

- Current code: one build of the dumps with `project_freeze._build` at 19a357a, in
  `/tmp/claude-0/s/013016555984/scratchpad/dil/build/` (as-of 2026-10-13).
- The shared baseline at 8889fa3 is older code. It predates 8d. Hyperliquid's market cap there reads our own
  circulating (301.83M), so its dilution reads 8.48% of market cap. The current code reads CoinGecko's
  circulating (222.45M on the dump), so the same outflows read 13.53%. Uniswap reads 5.39% on both. Pyth is blocked on both.
- Jake's figures come from his live build of 2026-12-10. The dumps stop at 2026-10-13. Where the live window needs
  numbers, I read public on-chain data: Hyperliquid's info API (`api.hyperliquid.xyz/info`), Blockscout for UNI
  and Solana's public RPC for Pyth. Nothing came from CoinGecko. These readings are reconstructions to explain the
  live cells. They are not the live cells. The laptop block in section 4 prints the live cells.
- Every dilution figure on CP is a 90-day window (Q0) annualised. A continuous flow is divided by its covered days
  and multiplied by 365. It is not a 365-day sum.

## 1. Item 4: Hyperliquid, dilution 12.1% of market cap

### What our dilution counts

`config.OUTFLOW_CATEGORIES["Hyperliquid"]` names two outflow categories. No other category is on file.

| Component | Series | Window | Dump: tokens a year | Dump: $ a year |
|---|---|---|---|---|
| (a) security emissions | `emissions_circulating_stake_tokens` = the daily fall of `futureEmissions` × (total stake − the team wallet's stake) ÷ total stake | Q0, 90 of 90 days | 4.54M (1,119,743 in Q0) | $339.9M |
| (e) unlocks | `unlock_release_tokens` = the falls of `team_wallet_tokens` + `excluded_wallets_spot_tokens` (`UNLOCK_STOCKS`) | Q0, 89 of 90 days | 22.46M (5,476,192 in Q0) | $1,894.6M |
| Total | | | 27.00M | $2,234.5M ÷ average market cap $16.51B = 13.53% |

On the dump, (e) splits into the team wallet's falls of 4,573,389 HYPE (`unlock_release_outside_tokens`) and the
Foundation and Grants spot falls of 536,028 (`unlock_release_counted_tokens`). The remaining 366,775 sits in neither
subset series. 123,333 of it falls in the last 30 days, near the 2026-10-12 seam between the replayed ledger and the
live read. I did not trace it further.

### Live window, reconstructed from Hyperliquid's API (90 days to 2026-12-10)

- The team wallet 0x43e9abea paid out 3,750,000 HYPE on 2026-10-07, 179,706 on 2026-11-06 and 60,000 on 2026-12-06.
  That is 3,989,706 in the window and about 16.2M HYPE a year.
- The Foundation sent 50,000 on 2026-11-13. Grants sent 6,498 in the window.
- At the HYPE close on each payout day, the team's payouts were worth about $350M. That is about $1.42B a year.
- `futureEmissions` fell from 409,635,985.37 (2026-11-25, `config.HYPERLIQUID_R22`) to 409,229,001.79 today. That is
  about 27,100 HYPE a day and about 9.9M a year. The team holds 238.51M of 435.53M staked, so 45.2% of emissions
  reach stake inside circulating. (a) is therefore about 4.5M HYPE a year, or about $0.35B.
- At CoinGecko's 237.6M and the 90-day mean close of $77.74, the average market cap is about $18.5B. My
  reconstruction gives about 9.6%. Jake reads 12.1%. The gap is about $0.47B a year. The laptop block prints the
  live Q0 sums and covered days that explain it.

### The team's unlock schedule against public sources

- No primary source publishes the schedule. The Block (2025-12-29) says "the full Hyperliquid Labs vesting timetable
  does not appear to be publicly available". Hyperliquid's docs export (llms-full.txt) carries no vesting text.
  The Hyper Foundation site carries none either.
- The 9.92M HYPE a month is a tracker's model: 238M over 24 months after the 2025-11-29 cliff. It is not a payout.
- The wallet's own ledger shows a different picture. From 2025-11-29 to 2026-12-06 it paid out 9,782,176 HYPE in all
  (2025-11 1,745,745; 2026-01 1,125,766; 02 140,333; 03 173,217; 04 333,335; 05 421,879; 06 533,752; 07 452,000;
  08 433,024; 09 433,419; 10 3,750,000; 11 179,706; 12 60,000). It has received no HYPE.
- The wallet still holds 238,514,938 HYPE, all delegated. That is more than the 238M it started with, because staking
  rewards stay in it.
- In the last 365 days the wallet paid out 8,036,431 HYPE. A linear schedule would have released about 119M.

### Are vested team tokens kept staked left out?

Yes. Tokens that may have vested but stay staked in the team wallet are not counted, either in circulating or in
dilution. Only a payout out of the wallet counts as a release.

This is a gap, not Jake's declared rule. Jake's rule says the opposite:

- R7.C1 (config, 2026-11-16): "team 0x43e9abea… … (unvested: out until each tranche vests, even staked — Jake)".
- R22 (Jake 2026-11-25, item 1): "(a) tokens NOT YET VESTED under a published vesting / release schedule are OUT of
  circulating until they vest, whoever holds the key and whether or not they are staked".

Both say the test is vesting, not payout. Equating "not yet paid out" with "not yet vested" was the implementation's
reading. `config.HYPERLIQUID_CIRC_R7["team_schedule"]` records it: "Vested-but-undistributed HYPE cannot be told
apart on chain: the wallet stays out whole; each distribution is the vested tranche entering circulation — an
unlock (e). Labelled DERIVED." `config.HYPERLIQUID_R22["team"]` repeats it: "the API carries no vested / unvested
split". No Jake quote declares payout as the measuring point.

### What the unlock component would read if vested tokens counted

This uses the tracker's linear 9,917,000 HYPE a month on the 29th from 2025-11-29. It is a model, not a published
schedule.

- On the dump: the Q0 window holds three tranches (07-29, 08-29, 09-29), 29.75M in all, in place of the 4.57M of
  payouts. (e) becomes about 125.7M HYPE a year, which is 56.5% of circulating. At the dump's prices that is
  about $9.33B a year.
- Live: three tranches (09-29, 10-29, 11-29) in place of 3.99M of payouts. That is about 120M HYPE a year, which is
  50% of CoinGecko's 237.6M. Jake's "near 40%" is the same 119M a year over our own 301M.
- Under R22's wording, about 99.5M vested HYPE would also enter our own circulating by 2026-10-13. It would be staked,
  so it would sit off the float. The float would not move. The lock rate and the staking rate would.

### Proposed fix (not done)

The rule cannot be measured as written. The chain carries no vesting state and no primary schedule exists. Using the
tracker's model would be an estimate, which the rules forbid unless Jake declares a modelled leg. I propose:

1. Jake decides the measuring point. Either payout is the release, declared as his rule with today's date. Or a
   modelled schedule leg is declared, as Ether.fi's team leg was (`ETHERFI_TEAM_SCHEDULE`).
2. Either way, ask Hyperliquid Labs or the Foundation for the core-contributor schedule.
3. Option 1 changes only the note on the outflow-basis cell. No frozen value moves.

Option 2 on the dump moves these frozen cells. The figures are estimates from the dump build.

| Cell | Now | With the modelled schedule |
|---|---|---|
| CP Unlocks Q0 (tokens); A3 and A4 UNLOCK DILUTION Q0; reader Unlocks last 90 days (A3, A4) | 5,476,192 | about 30,653,803 |
| CP Dilution (e) ÷ circulating | 10.10% | about 56.5% |
| CP Dilution (e) ÷ free float; A3/A4 Unlock dilution % of float; reader Unlocks % of free float | 22.58% | about 126.4% |
| CP Outflow (e) $ a year | $1,894.6M | about $9,333M |
| CP TOTAL DILUTION ÷ circulating | 12.14% | about 58.6% |
| CP TOTAL DILUTION ÷ free float; reader Compare Total dilution % of float (and "moved") | 27.15% | about 131.0% |
| reader Compare Total dilution, tokens a year | 27.00M | about 130.3M |
| A3/A4 TOTAL DILUTION emissions + unlocks % of float; reader Emissions and unlocks % of float | 32.72% | about 136.5% |
| CP DILUTION % OF MARKET CAP; reader All projects and Compare | 13.53% | about 58.6% |
| CP NET HOLDER YIELD; reader All projects, Compare, Pays holders | −8.99% | about −54.0% |
| CP NET FLOAT PRESSURE; reader Compare (and "moved") | −17.06% | about −120.9% |
| A3 RETIREMENT ÷ DILUTION, BURNED ÷ (EMISSIONS + UNLOCKS); reader Retired ÷ (emis + unlocks), latest | 0.2966x | about 0.071x |
| A3 Net absorption incl. unlocks Q0; reader Net absorption incl. unlocks | −5,583,616 | about −30,761,227 |
| The A3 trajectory quarters (−1 to −3 qtrs) | | move too, for each quarter after 2025-11-29 |
| Circulating (first party), lock rate, staking rate | | move if R22's wording is applied to circulating as well |

## 2. Item 5: Uniswap, dilution 12.9% of market cap, about 78M UNI a year

### What our dilution counts

`config.OUTFLOW_CATEGORIES["Uniswap"]` names two outflow categories. There are no emissions.

| Component | Series and source | Dump (Q0 to 2026-10-13) | Live window, reconstructed (90 days to 2026-12-10) |
|---|---|---|---|
| (d) ecosystem / grant spend | `growth_budget_release_tokens` = the falls of `treasury_holding_tokens`, the governance Timelock 0x1a9C8182 (`UNLOCK_RELEASE_SUBSETS`). On-chain treasury outflows. | 5,000,000 (the 2026-10-01 UNIVesting claim) = 20.28M a year, $182.0M | 5,000,000 (the same 10-01 claim) = 20.28M a year |
| (e) unlocks | `unlock_release_vesting_tokens` = the falls of `noncirculating_holding_tokens`: four treasury vesting contracts, all at 0 UNI since 2024-12-25, and the 2020 airdrop merkle distributor 0x090D4613 | 57,505 = 0.23M a year, $1.4M | about 12.29M (12,497,966 on 10-11 per config, 208,120 today on Blockscout) = about 49.8M a year |
| Total | | 20.51M a year, 5.39% of market cap | about 70.1M a year |

My reconstruction gives about 70M UNI a year. Jake reads about 78M. The gap is about 8M a year, or about 2M in the
window. One candidate is that a leg covers fewer than 90 days on his store, so it is divided by fewer days. The
laptop block prints each leg's Q0 sum and covered days.

### Is each a real outflow to the float in the window?

- The (d) growth budget: yes. It is a declared budget (proposal 93: 20M UNI a year, 5M a quarter, through UNIVesting
  0xCa046A83). It is measured as an on-chain treasury outflow. The 10-01 claim went to Uniswap Labs' recipient
  0xaBA63748. That wallet is inside our circulating (PR1B.4). Labs sent 17M on to unlabelled wallets on
  2026-10-06. The claim is counted once, on the Timelock's fall. It is not counted again when Labs moves it on.
- DAO grants and operating spend: none in the window. The last 2025 outflows (#90 DUNI 1.58M on 2025-09-10 and
  34,615 to 0x3B59C6d0 on 2025-12-26) are outside it. The 100M burn of 2025-12-27 is taken out on its day. The
  Franchiser recall on 2026-06-01 and the 113,138 on 2026-07-30 are inflows, so they release nothing.
- Team or investor unlocks: none. Vesting ended in 2024, and the four vesting contracts hold 0.
- The (e) airdrop claims: real releases into circulating. 30,202 addresses claimed 12,257,360 UNI from 2026-10-11 to
  2026-11-02, each with the contract's own Claimed event (P4-Q9). The distributor now holds 208,120 UNI.

### What is counted that should not be

Nothing is counted that is not a real release. One figure misleads, though. The airdrop claims are a one-off.
Annualised ×4.06 they make about 49.8M of the 70M UNI a year, which is about 71% of the dilution. Only 208,120 UNI is
left to claim, so the "a year" figure cannot recur. Jake decided the one-off stays in dilution (P5-1C.B1, 2026-11-04:
"it STAYS in dilution, net holder yield and the A4 key"). The cells already say "of which one-off: x%".

### Proposed fix (not done; needs Jake's yes, as it changes P5-1C.B1)

Cap the distributor's leg with the R15 ending-schedule rule (`config.ENDING_SCHEDULES`, as Ether.fi and Morpho use).
The rule keeps the trailing release and caps the "a year" figure at what can still be released in the next 365 days,
which is the distributor's balance.

- Live: (e) would fall from about 49.8M to about 0.21M a year. Dilution would fall from 12.9% to roughly 3.5% to 4%
  of market cap.
- Dump: no frozen cell moves. The Q0 to 2026-10-13 holds only 57,505 of claims. The cap (12.44M left on 10-13) is
  above the annualised 0.23M.

## 3. Item 6: Pyth, dilution reads "waiting on data"

### What the cell waits on

- The cell is CP "DILUTION, % OF MARKET CAP", shown on All projects and Compare. `build_workbook._cp_cols.dil_mc`
  sends it through `_coverage_guard` with the same legs as net holder yield: holder value
  (`holder_value_revenue_usd`) and outflow (e) (`outflow_e_usd`). A leg under 7 covered days blocks the cell. The
  reader shows "blocked" as "waiting on data" (`reader_labels`).
- On the current-code dump the reason text is: "BLOCKED — unequal coverage: holder value (holder_value_revenue_usd,
  q0) covers 0 days of a 90-day window — BLOCKED, clears by 2027-01-31 (review date): Pyth holder value has only the
  days fetch/pyth_chain.py's Council-vault scan has stored (from 2026-11-23); its earlier days and its $ credit by
  funding wait on Jake's holder-value decision (R39); outflow e (outflow_e_usd, q0) covers 0 days of a 90-day window —
  BLOCKED, clears by 2027-03-01 (review date): (e) is read from 2026-12-01 (fetch/pyth_chain.py), so its quarter fills
  then; open question to Pyth: last genesis tranche 2,154,583,334 PYTH on chain vs 2.125B in its docs".
- So it waits on two things. The first is Jake's holder-value decision (`config.SERIES_PENDING[("Pyth",
  "holder_value_revenue_usd")]`, `COVERAGE_LEG_PENDING`, clears by 2027-01-31). The second is the (e) quarter.
  (e) is the daily falls of `pyth_unvested_tokens`, read by `fetch/pyth_chain.py` only from 2026-12-01
  (`COVERAGE_PENDING`, clears by 2027-03-01). On Jake's live store (e) covers about 9 days. The holder value leg
  blocks the cell even once (e) is full. That is by design: dilution and net holder yield block together.
- The dilution cell would not hold the May 2026 unlock even when filled. The window is 90 days, from 2026-09-11. The
  May unlock falls inside the last 365 days but not inside Q0.

### Can it be filled from the vesting contract?

- The contract is Pyth's staking program pytS9TjG1qyAZypk7n8rw8gfW9sUaqqYyMhJQ4E7JCQ on Solana mainnet. The vesting
  sits in StakeAccountMetadataV2 accounts. There are 379 genesis lockup accounts (PeriodicVestingAfterListing, tag 2)
  and 909 other periodic locks (tag 1). The repo already reads them through the public RPC it uses,
  `api.mainnet-beta.solana.com` (`fetch/pyth_stocks.py`, `config.PYTH_STOCKS["rpc"]`).
- Each account stores its schedule: initial balance, start, period and number of periods. The genesis start is the
  staking config's list time, 2023-05-20 14:00 UTC. `fetch.pyth_stocks.unvested()` is a pure function of those and a
  time. So the stock can be evaluated at any past moment. I did this read-only today (slot 479,867,568).
- The May 2026 unlock: the genesis lockup fell from 4,309,166,668.00 to 2,154,583,334.00 PYTH at 2026-05-19 14:00
  UTC. That is 2,154,583,334 PYTH. Pyth's docs imply 2,125,000,000. The 29,583,334 gap is the open question already
  on file. The last tranche of the same size releases on 2027-05-19 14:00 UTC.
- The genesis replay is exact, because its accounts and schedule are fixed.
- The other locks are not exact in the past. Their starts run from 2023-12-10 to 2026-12-01, so accounts created
  later would count as unvested before they held anything, and closed accounts are missing. Read as they stand:
  349.61M (2025-12-10), 252.92M (2026-07-15), 242.81M (2026-09-11), 199.06M (2026-10-13), 187.24M (2026-12-10).
  Making them exact would need each account's creation date (getSignaturesForAddress, 909 calls).
- Jake decided on 2026-12-02 that there is no derived on-chain backfill (`config` R40 (8): "no derived on-chain
  backfill"). A schedule replay is also a new method. So filling it needs his yes.

### Proposed fix (not done)

1. With Jake's yes, backfill `pyth_unvested_tokens` from the schedule replay. Use the genesis leg exactly, and the
   other locks only from each account's creation date. Live, (e) over Q0 would be about 55.6M PYTH (242.81M to
   187.24M), or about 225M a year, which is 2.9% of our 7.66B circulating. Over 365 days it would be 2,154.6M from
   genesis plus about 162M from the other locks.
2. Put the genesis leg on `ENDING_SCHEDULES`. From 2027-05-19 the last 2.15B tranche enters Q0. Without the cap it
   would annualise to about 8.7B PYTH a year, though nothing follows it.
3. Dilution % of market cap still waits on the holder-value decision. Jake can decide that, or let the cell guard
   only its outflow legs.

On the dump, fix 1 moves these frozen cells. The dump has no `pyth_chain` rows, so the replay would supply Q0 from
2026-07-15 to 2026-10-13: about 53.86M PYTH, all from the other locks.

| Cell | Now | With the replay |
|---|---|---|
| CP Unlocks Q0 (tokens) | n/a, covers 0 days | about 53.86M |
| CP Dilution (e) ÷ circulating; CP TOTAL DILUTION ÷ circulating | BLOCKED | about 2.85% (218.4M a year ÷ 7,657.8M) |
| CP Outflow (e) $ a year | BLOCKED | about $10.7M at the dump's price of $0.049 |
| CP NET HOLDER YIELD; CP and reader DILUTION % OF MARKET CAP | blocked | stay blocked on the holder value leg |
| Every ÷ free float cell; reader Compare Total dilution, tokens a year | n/a | free float cells stay n/a, because the dump has no circulating_supply_used row; the tokens-a-year cell likely reads about 218M |

## 4. Laptop block (read-only)

It checks the store lock first. It opens the audit workbook and `metrics.db` read-only and writes nothing. It prints,
for each project, every dilution series' Q0 sum, covered days and first and latest day. It also prints the CP
dilution cells and each release stock's daily falls in the store over the last 91 days. I dry-ran it on the dump
build.

```powershell
& {
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

@'
import sqlite3
import sys
from datetime import date, timedelta
import openpyxl

AUDIT = sys.argv[1] if len(sys.argv) > 1 else "token_metrics_audit.xlsx"
DB = sys.argv[2] if len(sys.argv) > 2 else "metrics.db"
wb = openpyxl.load_workbook(AUDIT, read_only=True, data_only=True)
data = {}
rows = wb["Data"].iter_rows(values_only=True)
head = next(rows)
for r in rows:
    if r[0] and str(r[0]).split("|")[0] in ("Hyperliquid", "Uniswap", "Pyth"):
        data[r[0]] = dict(zip(head, r))

def col(row, start):
    return next((v for k, v in row.items() if k and str(k).startswith(start)), None)

SERIES = {
    "Hyperliquid": ("emissions_tokens", "emissions_circulating_stake_tokens", "unlock_release_tokens",
                    "unlock_release_outside_tokens", "unlock_release_counted_tokens", "outflow_a_tokens",
                    "outflow_e_tokens", "outflow_a_usd", "outflow_e_usd", "team_wallet_tokens",
                    "excluded_wallets_spot_tokens", "market_cap_usd", "circulating_supply_used", "price_usd"),
    "Uniswap": ("growth_budget_release_tokens", "unlock_release_vesting_tokens", "outflow_d_tokens", "outflow_e_tokens",
                "outflow_d_usd", "outflow_e_usd", "treasury_holding_tokens", "noncirc_merkle_distributor_tokens",
                "noncirculating_holding_tokens", "market_cap_usd", "price_usd"),
    "Pyth": ("unlock_release_tokens", "pyth_unvested_tokens", "outflow_e_tokens", "outflow_e_usd",
             "holder_value_revenue_usd", "actual_buyback_tokens", "market_cap_usd"),
}
for p, ms in SERIES.items():
    print("=" * 20, p)
    for m in ms:
        r = data.get(p + "|" + m) or {}
        print("  %-38s Q0 %-16s Q0 days %-6s first %-10s latest %-10s now %s" % (
            m, str(col(r, "Q0 (flow"))[:16], str(col(r, "Q0: days of the 90"))[:6], str(col(r, "First date held"))[:10],
            str(col(r, "Latest date"))[:10], str(col(r, "Now (flow"))[:60]))

ws = wb["CP Comparability"]
cp = list(ws.iter_rows(min_row=1, max_row=60, values_only=True))
hr = next(i for i, r in enumerate(cp) if r and r[0] == "Project")
heads = cp[hr]
WANT = ("DILUTION, % OF MARKET CAP", "Dilution (", "TOTAL DILUTION = outflows", "Outflow (", "NET HOLDER YIELD",
        "HOLDER VALUE YIELD", "Market cap", "Unlocks Q0", "Emissions Q0", "Circulating supply (tokens)")
for r in cp[hr + 1:]:
    if r and r[0] in ("Hyperliquid", "Uniswap", "Pyth"):
        print("=" * 20, "CP", r[0])
        for h, v in zip(heads, r):
            if h and any(str(h).startswith(w) for w in WANT):
                print("  %-70s %s" % (str(h)[:70], str(v)[:300]))

db = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
def falls(p, m, start):
    s = db.execute("SELECT substr(date,1,10), value FROM metrics WHERE project=? AND metric=? AND date>=? ORDER BY date",
                   (p, m, start)).fetchall()
    out = [(d, prev - v) for (d0, prev), (d, v) in zip(s, s[1:]) if v < prev]
    return s, out
end = date.today()
start = (end - timedelta(days=91)).isoformat()
for p, m in (("Hyperliquid", "team_wallet_tokens"), ("Hyperliquid", "excluded_wallets_spot_tokens"),
             ("Uniswap", "treasury_holding_tokens"), ("Uniswap", "noncirculating_holding_tokens"),
             ("Pyth", "pyth_unvested_tokens")):
    s, out = falls(p, m, start)
    print("STORE %s %s: %d rows from %s; falls %s; sum %.2f" % (
        p, m, len(s), start, [(d, round(x, 2)) for d, x in out][:40], sum(x for _, x in out)))
'@ | python -
}
```

## 5. Sources

- Hyperliquid info API, read 2026-12-10: `delegatorSummary`, `userNonFundingLedgerUpdates` (team 0x43e9abea,
  Foundation 0xd57ecca4, Grants 0xa20fcfa0), `tokenDetails`, `validatorSummaries` and `candleSnapshot` HYPE 1d.
- The Block, 2025-12-29: https://www.theblock.co/post/383880/hyperliquid-labs-first-allocation
- Hyperliquid docs export: https://hyperliquid.gitbook.io/hyperliquid-docs/llms-full.txt (no vesting text).
- Blockscout: UNI transfers of the Timelock 0x1a9C8182 and balances of the Timelock and the distributor 0x090D4613,
  read 2026-12-10.
- Solana public RPC: Pyth staking config 6RYqefZN and the StakeAccountMetadataV2 accounts of pytS9TjG, read
  2026-12-10 (slot 479,867,568).
- Scratch: `/tmp/claude-0/s/013016555984/scratchpad/dil/` (build, cell dumps, scripts).
