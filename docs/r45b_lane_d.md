# R45b lane D: the data decisions, items 1, 8a, 8b, 8c and 8d (2026-12-10)

Branch `worktree-agent-ab8b8a43d6e4ce31a`, from `claude/post-freeze` at 170ac02. Not pushed.

Jake said yes to each item on 2026-12-10. Each item is its own commit with its own fixture of declared moves.

## What this was measured on

Every figure here is from the build of the committed dumps, as-of 2026-10-13 plus the append fixtures.

It is not Jake's live store. Where the live store differs, section 7 gives one read-only laptop block.

Each item's moves were found the same way. The dumps were built with the item's code. The freeze compare was run with
that item's fixture hidden. Every cell it then rejected is the item's move. The fixture declares each one at the value
the build reads.

## The commits

| Commit | Item | Fixture | Moves |
|---|---|---|---|
| f4ff510 | 1: lane A-FIX's 84cc3ef brought in | (A-FIX's file, replaced in the next commit) | |
| a529840 | 1: World Mobile's fees leg removed, the Aave pins repinned | `frozen_moves_r45b_a5.json` | 34 |
| 29b9bdb | 8b: an empty share never reads 0 | `frozen_moves_r45b_8b.json` | 44 |
| f010ba3 | 8c: the lumpy rule in the 30-day revenue change | `frozen_moves_r45b_8c.json` | 1 |
| d425a02 | 8a: the weaker band on the dilution cells and the A2 and A4 keys | `frozen_moves_r45b_8a.json` | 11 |
| cc2c6b6 | 8d: Hyperliquid's circulating exception ends | `frozen_moves_r45b_8d.json` | 77 |

One loader reads the five files: `config._load_r45b_moves(item)`. Each item's call sits with its item, in build order.
A cell two items move takes the later value as a later step under "then". The only such cell is Hyperliquid's
confidence, moved by 8a and then by 8d.

## 1. A5: the three revenue lines

The cherry-pick of 84cc3ef had one conflict, in `config.py`. Both blocks were kept: lane B's handover block, then
A-FIX's wiring.

World Mobile's fees leg is removed. Its fees, revenue and holder share each read a "NOT WIRED" text with its reason. The
reader shows that code as "not built yet". The fees reason says chain gas is not what customers pay World Mobile. The
holder revenue line is kept.

A-FIX declared 35 moves. The build now makes 34. World Mobile's two reader fees cells no longer move: they read
"not built yet" before and after. World Mobile's audit fees cell still moves, from the BLOCKED text to the "not wired"
text. Its holder share cell moves to a new text that names the missing revenue line.

| Project | Cell | Before | After |
|---|---|---|---|
| Aave | CP fees, revenue, holder revenue, holder share | n/a, BLOCKED text | 102,416,016; 14,611,583; 0; 0 |
| Aave | reader Compare fees, revenue, holder revenue, holder share | n/a | 102,416,016; 14,611,583; 0; 0 |
| Aave | reader Business holder revenue, holder share | n/a | 0; 0 |
| Solana | CP fees, revenue, holder revenue, holder share | n/a, BLOCKED text | 67,322,683; 7,330,969; 7,330,969; 1 |
| Solana | reader Compare fees, revenue, holder revenue, holder share | n/a | 67,322,683; 7,330,969; 7,330,969; 1 |
| Solana | reader Business holder revenue, holder share | n/a | 7,330,969; 1 |
| Pyth | CP fees, revenue | n/a, BLOCKED text | 2,183,507.25; 1,321,965.81 |
| Pyth | CP holder revenue | n/a, BLOCKED text | "n/a — Data: no value in this window" |
| Pyth | CP holder share | n/a, BLOCKED text | "BLOCKED — unequal coverage" |
| Pyth | reader Compare fees, revenue | n/a | 2,183,507.25; 1,321,965.81 |
| Pyth | reader Compare and Business holder share | n/a | waiting on data |
| World Mobile | CP fees | n/a, BLOCKED text | "n/a — NOT WIRED: no fee series is held ..." |
| World Mobile | CP revenue | n/a, BLOCKED text | "n/a — NOT WIRED: no revenue series is held ..." |
| World Mobile | CP holder share | n/a, BLOCKED text | "n/a — NOT WIRED: the holder share needs the revenue line ..." |
| World Mobile | CP holder revenue | n/a, BLOCKED text | 0 |
| World Mobile | reader Compare and Business holder revenue | not built yet | 0 |

The Aave pins in `tests/test_pr1_revenue.py` are repinned, each with its old value in a comment. Line 70 now expects
Aave's revenue label. Lines 74 to 77 now expect Aave to be split with no pending text. Lines 271 to 272 now expect
14,611,583 on the Compare tab.

## 2. 8b: an empty share never reads 0

The 0 came from an empty Config cell pulled through INDEX. The Config cells are unchanged, because the implied-burn
formulas test them with ISNUMBER. The two audit columns no longer pull an empty one.

- A3 "Destination split (share burned)" reads 1 where the buyback destination is burn. The cell tests the Config
  destination. It reads the declared split where the destination is split. Otherwise it reads a by-design text with
  the reason, which the reader shows as a grey dash.
- A4 "Documented share burned (config)" reads the declared share where there is one. Otherwise it reads "not declared"
  with the reason. `reader.code_of` knows the code. `reader.CODES` and `reader_words.CODES_KEPT` list it.
- No share was declared for anyone. Hyperliquid has no burn split on file and reads "not declared".

44 cells move on 19 projects. Each project's audit cell and its reader cell move together.

| Project | Share of buyback burned (A3) | Share burned, of revenue or fees (A4) |
|---|---|---|
| Ethereum | 0 -> 100% | 0 -> not declared |
| GEODNET | 0 -> 100% | (declared 80%, unchanged) |
| Hyperliquid | 0 -> 100% | 0 -> not declared |
| Uniswap | 0 -> 100% | (declared 100%, unchanged) |
| Aave, Aerodrome, Ether.fi, Pendle, World Mobile | 0 -> dash: paid out to holders, not burned | not on A4 or unchanged |
| Chainlink, Fluid, Maple, Near, Pyth | 0 -> dash: held, not burned | not on A4 or unchanged |
| Aethir | 0 -> dash: no buyback programme | 0 -> not declared |
| Morpho | 0 -> dash: no buyback programme | not on A4 |
| Plume | 0 -> dash: no buyback programme | not on A4 |
| Sky | (the split 55%, unchanged) | 0 -> not declared |
| Solana | not on A3 | 0 -> not declared |

## 3. 8c: the lumpy rule in the 30-day revenue change

`reader._thirty_day_change` tests `config.LUMPY_SHARE` for "Revenue change, 30d vs prior 30d". It uses
`build_workbook._lumpy_of` on the Data tab's own 'now' and 'm1' windows. That is the test the other growth columns use.
A lumpy pair of windows reads "lumpy". The change it would read, and the days that carry the window, are on hover.

The burn change column calls the same function. It is not changed, because Jake's yes named the revenue change.

One frozen cell moves on the dumps.

| Project | Cell | Before | After |
|---|---|---|---|
| Pyth | reader Business, Revenue change, 30d vs prior 30d | +27.6% | lumpy (99.8% of the latest 30 days on 2026-10-05) |

Aethir does not move on the dumps. Its cell reads n/a there, because its prior window holds 20 of 30 days. On a store
with the full window, the same rule judges it. The container cannot say whether Aethir's live windows meet the rule:
two days must carry 80% or more of one window.

No provisional project moves either.

## 4. 8a: the weaker band of the inputs

Each cell now takes the weaker band of the series it reads, through `build_workbook._weaker_input_band`, as the payout
cells do. Each series passes through the project's metric alias. An input with no band gives the cell no band.

| Cell | The series it reads |
|---|---|
| CP "DILUTION, % OF MARKET CAP" | each outflow's $ series as the cell reads it (`outflow_<c>_usd`, since the burn and lag-matched where cut), and `market_cap_usd` |
| CP "TOTAL DILUTION ... ÷ free float" | each outflow's tokens (`outflow_<c>_tokens`) and `free_float_tokens` |
| A2 key "Customer revenue ÷ emissions value (x)" | `customer_revenue_usd`, `emissions_day_priced_usd` |
| A4 key "BURN ÷ ISSUANCE (x)" | the burn and the issuance it divides, since the burn where cut |

The reader copies each source cell's fill as before. "Total dilution, tokens a year" no longer counts toward the
Summary confidence share. It has no source of its own and reuses the fill of "Total dilution, % of float", which is
counted once. The change is in `reader._summary_row`. No change is needed in `reader_labels.py`: its Data label does not
count total dilution at all.

The 11 confidence cells that move, before 8a and after it:

| Project | Before | After |
|---|---|---|
| Aave | 0.875 (7 of 8) | 1.0 (8 of 8) |
| Aerodrome | 0.153846154 (2 of 13) | 0.166666667 (2 of 12) |
| Aethir | 0.3 (3 of 10) | 0.333333333 (3 of 9) |
| Chainlink | 0.214285714 (3 of 14) | 0.230769231 (3 of 13) |
| Ethereum | 0.692307692 (9 of 13) | 0.75 (9 of 12) |
| GEODNET | 0.571428571 (8 of 14) | 0.615384615 (8 of 13) |
| Hyperliquid | 0.333333333 (4 of 12) | 0.363636364 (4 of 11) |
| Plume | 0.571428571 (8 of 14) | 0.615384615 (8 of 13) |
| Sky | 0.75 (9 of 12) | 0.818181818 (9 of 11) |
| Solana | 0.7 (7 of 10) | 0.8 (8 of 10) |
| Uniswap | 0.714285714 (10 of 14) | 0.769230769 (10 of 13) |

Ether.fi, Fluid, Maple, Morpho, Near, OriginTrail, Pendle, Pyth and World Mobile do not move.

The bands that changed on the frozen projects. Every cell had no band before, or the key fill FFF2CC.

| Project | Dilution % of market cap | Total dilution ÷ free float | A2 key | A4 key |
|---|---|---|---|---|
| Aave | GREEN | | | |
| Aerodrome | AMBER | AMBER | | GREEN |
| Aethir | | AMBER | AMBER | |
| Chainlink | AMBER | AMBER | AMBER | |
| Ethereum | AMBER | AMBER | | AMBER |
| GEODNET | AMBER | AMBER | AMBER | review |
| Hyperliquid | AMBER | AMBER | | AMBER |
| Near | | | | AMBER |
| Plume | AMBER | AMBER | | |
| Sky | AMBER | AMBER | | |
| Solana | GREEN | | | AMBER |
| Uniswap | AMBER | AMBER | | AMBER |
| World Mobile | AMBER | | | |

A blank means no change. A key only counts toward Summary confidence on the project's primary category.

## 5. 8d: Hyperliquid's circulating exception ends

Hyperliquid joins `config.INDUSTRY_CIRCULATING["switched"]` the way the R43 lane CS rule built the other eight.
Circulating and market cap read CoinGecko's figure. Our own figure, `circulating_supply_first_party`, goes only into the
free float, the net supply change, the token-flow statement, the lock rate and the whole-token yields.

The free float is unchanged. It is circulating less three components, each read on our own view. The part CoinGecko
already leaves out is taken off the components first, from the issuer component (Grants' spot), then from the staked
component (which holds the Foundation's and Grants' stakes). So the float is our own figure less the same components
as before. Both wallets stay off it. On the dumps it reads 99,462,451.62 before and after.

The A1 "Staking rate" now divides by our own view where circulating is the industry figure. That is the lock rate's rule
of R44 A5. Hyperliquid is the first A1 chain on the industry figure, so no other project is affected. Without this the
cell would have divided our stake by CoinGecko's figure and read 90.9%. It stays 67.0%.

The note `config.MCAP_BASIS_NOTE["Hyperliquid"]` is rewritten:

> Market cap = price × CoinGecko's circulating supply, as for the other projects on the industry rule. CoinGecko leaves
> out the Hyper Foundation wallet (0xd57e…de5d) and the Community Grants wallet (0xa20f…bdba), and both stay off the
> free float, which is unchanged. Hyperliquid's own figure counts both wallets in, because their HYPE is staked and
> earning. Our own figure is still the basis of the free float, the staking rate, the net supply change and the
> token-flow statement. Until 2026-12-10 this cell read Hyperliquid's own figure. The whole stored history now reads
> CoinGecko's figure, so the series has no seam.

The build-time sentence of `reader._mcap_basis_figures` now says, for a project on the industry rule: "THIS BUILD: the
figure in use is CoinGecko's, 222.45M HYPE (last day held 2026-10-13). Hyperliquid's own figure, which the free float
starts from, is 301.83M (last day held 2026-10-13), 79.38M (35.7%) higher." Those are the dump's figures.

### The handover

A change of measuring point is a declared handover. It is recorded as R43 lane CS recorded it: `series_handover` on
`circulating_supply_used` and `market_cap_usd`, the whole stored series restated on the new basis, one point, no seam.
The ordered points are `derived:circulating_used[circulating_supply_first_party]` then
`derived:circulating_used[circulating_supply]`, and the same for `price_x_circulating`. It is dated 2026-12-10 and
replaces the G11 B8 handover of 2026-10-21. The exception's old text is kept in the switched entry under "was".

### The market cap cell's band

Before: AMBER. Its handover overlap check compared our figure with CoinGecko's and failed at 35.7%.

After: GREEN. There is no seam left to check.

### Before and after, Hyperliquid, on the dumps

| Cell | Before | After |
|---|---|---|
| Market cap (Master, CP, A3, A4; reader Compare, A1, A3, A4) | 24,438,057,800 | 18,010,674,600 |
| Circulating supply (Master, CP, A3, A4; reader A1, A3, A4) | 301,828,851 | 222,445,714 |
| Free float (tokens) | 99,462,451.62 | 99,462,451.62 |
| Market cap band | AMBER | GREEN |
| Holder value yield (CP; reader Summary, Compare, A3) | 2.847% | 4.542% |
| Dilution, % of market cap (CP; reader Summary, Compare) | 8.481% | 13.531% |
| Net holder yield (CP; reader Summary, Compare) | -5.634% | -8.989% |
| Revenue ÷ market cap, a year (reader Compare) | 3.046% | 4.133% |
| Confidence (reader Summary) | 0.363636364 (4 of 11) | 0.454545455 (5 of 11) |
| Free float ÷ circulating (CP) | 32.95% | 44.71% |
| Staked / locked inside circulating (CP) | 202,210,899 | 122,983,262 |
| Issuer holdings inside circulating (CP) | 155,501 | 0 |
| Insider share of circulating (CP) | 21.05% | 0 |
| Retirement rate ÷ circulating (CP, A3; reader A3) | 3.198% | 4.340% |
| Retirement rate ($) ÷ market cap (A3; reader A3) | 3.024% | 4.104% |
| Flow demand, buyback $ ÷ market cap (CP) | 3.024% | 4.104% |
| Buyback % of supply, implied (Master, A3; reader A3) | 3.240% | 4.397% |
| Buyback % of supply at Q1 and Q2 (A3; reader A3) | 3.436%, 6.437% | 4.662%, 8.734% |
| Burn rate ÷ circulating (CP) | 3.325% | 4.511% |
| Permanent burn yield (A4; reader A4) | 3.325% | 4.511% |
| Issuance − burn, % of circulating (A1, A4, Master; reader A1, A4) | -3.325% | -4.511% |
| Dilution (a) ÷ circulating, (e) ÷ circulating (CP) | 1.505%, 7.441% | 2.041%, 10.096% |
| TOTAL DILUTION ÷ circulating (CP) | 8.945% | 12.138% |
| ETF / ETP holdings ÷ circulating (CP) | 1.831% | 2.485% |
| DAT holdings ÷ circulating (CP) | 13.515% | 18.338% |
| NRR on trading throughput (A1; reader A1) | 0.00872 | 0.00643 |
| NRR headroom (A1; reader A1) | 81.43 | 110.49 |
| Turnover, 30d volume ÷ market cap (Master) | 1.127 | 1.529 |
| Total yield, stakers (reader A1) | -3.328% | -5.334% |
| Total yield, non-stakers (reader A1) | -5.621% | -7.626% |
| Quarter change: implied buyback (reader A3) | waiting on data | -5.68% |
| What changed (reader Compare) | ... Price +24% · Revenue +24% ... | ... Price +24% · Market cap +24% · Revenue +24% ... |
| Ten trend cells (Master, CP, A3) | SERIES BREAK 2026-09-24 | a trend, or a break dated 2026-09-12 |

Total dilution ÷ free float, the free-float market cap and every float ratio do not move. FDV does not move.

On the dumps the market cap falls 26.3%. The dump holds CoinGecko's stale 222.45M. On Jake's live store CoinGecko
reads about 237.6M against our 300.3M, so the fall there is about 21%. Section 7 prints the live figures.

On the dumps the gap to CoinGecko (79.38M) is larger than the two wallets (about 63.6M on 2026-11-25), because the
dump's CoinGecko figure is the stale one. The extra 15.7M is taken off the staked component. The float is unchanged
either way.

## 6. Checks

All were run once, in this worktree, with every item in place.

- `python project_freeze.py --compare all`: 0 undeclared moves on all 20 frozen projects.
- `python measuring_guard.py --compare tests/fixtures/guard_baseline.json`: 0 violations, 0 accepted losses, 0 lost
  headlines. 8d moves no guarded headline into a loss. Its new basis on `circulating_supply_used` and `market_cap_usd`
  is a declared handover point, so the guard accepts it. The guard baseline was not rewritten.
- `python -m pytest -q tests/test_r44_aero_float.py tests/test_r44_origintrail_pca.py tests/test_r42_origintrail_stake.py`:
  31 passed.
- `tests/test_pr1_revenue.py`: 14 passed, 3 failed. The three fail on reader headers the R45 redesign renamed:
  "Fees (S13), 90 days" on Compare, and "Net supply change, 90 days" and "Net supply change, % a year" on the old
  Summary. They fail before any line this lane touched. The repinned Aave value was read on the same build: Compare
  "Revenue, 90 days" for Aave reads 14,611,583. The other repinned lines are in a test that passes.
- Plain `python recalc_check.py` on the reader of that build: 5,839 formulas, 0 mismatches, 0 errors.

No bound, tolerance or rule was loosened. No allowlist entry was added. No baseline file was rewritten.

## 7. Laptop block: 8d on the live store

Read-only. It opens the current audit workbook and `metrics.db` read-only and writes nothing. Run it before the merge:
the workbook is then the "before" build. The "after" market cap is price × CoinGecko's circulating on the same day. A
ratio whose denominator alone changes is shown with the new denominator. The next build is the figure of record.

It was dry-run on the dump build and its after-figures match the build's own.

```powershell
& {
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

@'
import sqlite3
from datetime import date, timedelta
import openpyxl

P = "Hyperliquid"
wb = openpyxl.load_workbook("token_metrics_audit.xlsx", read_only=True, data_only=True)

def data_row(metric):
    ws = wb["Data"]
    rows = ws.iter_rows(values_only=True)
    head = next(rows)
    for r in rows:
        if r[0] == P + "|" + metric:
            return dict(zip(head, r))
    return {}

def col(row, start):
    return next((v for k, v in row.items() if k and str(k).startswith(start)), None)

NOW, Q0, LATEST = "Now (flow", "Q0 (flow", "Latest date"
used, cg, fp = data_row("circulating_supply_used"), data_row("circulating_supply"), data_row("circulating_supply_first_party")
mcap, ff = data_row("market_cap_usd"), data_row("free_float_tokens")
lock, iss = data_row("free_float_staked_locked_tokens"), data_row("free_float_issuer_treasury_tokens")
px = data_row("price_usd")
print("D0. THIS WORKBOOK (BEFORE 8d): circulating in use", col(used, NOW), "source", col(used, "Source"), "day", col(used, LATEST))
print("    CoinGecko circulating", col(cg, NOW), "day", col(cg, LATEST), "| our own figure", col(fp, NOW), "day", col(fp, LATEST))
print("    price", col(px, NOW), "day", col(px, LATEST))
print("    market cap", col(mcap, NOW), "band", col(mcap, "Confidence"), "|", str(col(mcap, "Why not green") or "")[:120])
c_before, c_after = float(col(used, NOW)), float(col(cg, NOW))
m_before = float(col(mcap, NOW))
m_after = float(col(px, NOW)) * c_after
print("D1. MARKET CAP before %.0f  after %.0f  (price x CoinGecko's circulating, the same day)  change %+.1f%%"
      % (m_before, m_after, (m_after / m_before - 1) * 100))
print("D2. CIRCULATING before %.0f  after %.0f" % (c_before, c_after))

# the Q0 average market cap after: each stored day's price x CoinGecko's circulating, over the same 90 days
db = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
def daily(metric):
    return dict(db.execute("SELECT substr(date,1,10), value FROM metrics WHERE project=? AND metric=? ORDER BY date",
                           (P, metric)).fetchall())
end = date.fromisoformat(str(col(mcap, LATEST))[:10])
days = [(end - timedelta(days=i)).isoformat() for i in range(90)]
p_, c_ = daily("price_usd"), daily("circulating_supply")
both = [p_[d] * c_[d] for d in days if d in p_ and d in c_]
avg_before = float(col(mcap, Q0))
avg_after = sum(both) / len(both) if both else None
print("D3. Q0 AVERAGE MARKET CAP before %.0f  after %s over %d of 90 days" % (
      avg_before, ("%.0f" % avg_after) if avg_after else "n/a", len(both)))

# D4. every CP ratio on circulating or market cap, before and after (the denominator alone changes)
ws = wb["CP Comparability"]
rows = list(ws.iter_rows(min_row=1, max_row=12, values_only=True))
hr = next(i for i, r in enumerate(rows) if r and r[0] == "Project")
heads = rows[hr]
print("D4. CP RATIOS (before -> after; 'next build' where a component, not only the denominator, changes)")
for r in ws.iter_rows(min_row=hr + 2, values_only=True):
    if r[0] != P:
        continue
    for h, v in zip(heads, r):
        h = str(h or "")
        low = h.lower()
        if not isinstance(v, (int, float)) or ("circulating" not in low and "market cap" not in low):
            continue
        if h.startswith(("Market cap", "Circulating supply", "Unlocks", "Detail", "Whole-token", "Holding demand",
                         "Lock rate", "Discretionary")):
            continue                 # a level, or a ratio that stays on our own figure (R44 A5, A8)
        if "average market cap" in low and avg_after:
            after = v * avg_before / avg_after
        elif "market cap" in low:
            after = v * m_before / m_after
        elif low.startswith(("free float", "insider share", "staked / locked", "issuer,")):
            after = None
        else:
            after = v * c_before / c_after
        print("   ", h[:70].encode("ascii", "replace").decode(), "|", round(v, 6), "->", round(after, 6) if after is not None else "next build")

# D5. the free float: unchanged when CoinGecko's gap to our own figure fits inside the float's components
gap = float(col(fp, NOW)) - c_after
comp = float(col(lock, NOW) or 0) + float(col(iss, NOW) or 0)
print("D5. FREE FLOAT before %.0f | gap (our own figure - CoinGecko) %.0f | staked + issuer components %.0f | %s"
      % (float(col(ff, NOW)), gap, comp,
         "after = before (the gap is taken off the components, the float is unchanged)" if 0 <= gap <= comp
         else "CHECK: the gap does not fit inside the components - paste this back"))
'@ | python -
}
```

## 8. Not done as written

- 8c: Aethir does not move on the dumps. Its cell reads n/a there for want of a full prior window.
- 8d: the A1 "Staking rate" was changed to divide by our own view, so it does not move. This applies the lock rate's
  rule of R44 A5 to the one A1 chain now on the industry figure.
- 8d: on the dumps the staked component shown on CP falls by more than the two wallets, because the dump's CoinGecko
  figure is stale. The float is unchanged.
