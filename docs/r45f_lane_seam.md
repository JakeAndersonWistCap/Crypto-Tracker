# R45f lane SEAM: the price seam window, Aerodrome's DefiLlama source, and card C2 (2026-12-10)

Worktree branch from `claude/post-freeze` at 8c44a83. Not pushed. Items 1 and 3 of Jake's third message of 2026-12-10.

Every build number below is from one build of the dumps (as-of 2026-10-13, plus the append fixtures). "Before" is
lane S's build of the same code at 398c42b. Nothing between 398c42b and 8c44a83 changed code, only two renders.

Live reads used coins.llama.fi and CoinGecko's public API, keyless, with the User-Agent `token-metrics-check/1.0`.

## 1. The 66% Aerodrome gap and the 48% Pendle gap

### 1.1 The finding

Neither gap is a wrong contract or a chain mismatch. In both, the DefiLlama leg is right and the stored CoinGecko leg is
wrong.

- The stored CoinGecko rows of `price_usd` between 2026-01-10 and 2026-03-27 disagree with CoinGecko's own history as
  CoinGecko serves it today. DefiLlama agrees with today's CoinGecko on those days.
- Those rows were first read on 2026-09-11 (the 2026-10-09 dump holds the same values with that read time). The
  2026-10-12 read stored the same values again.
- On the same days CoinGecko's stored market cap moved with the price. The implied supply (market cap ÷ price) stayed
  flat. So CoinGecko served a bad price and market cap for those days at the time. It has since corrected them.
- All of this is before the 2026-10-22 cutover. The contract switch does not explain it.

### 1.2 Aerodrome on 2026-03-22

| Source | Price |
| --- | --- |
| Stored CoinGecko (`aerodrome-finance`, read 2026-09-11) | $0.5180 |
| CoinGecko today, `aerodrome-finance` history | $0.3089 |
| Stored DefiLlama (`base:0x940181a9…8631`) | $0.3113 |
| DefiLlama today, the legacy contract and `coingecko:aerodrome-finance` | $0.3113 |
| DefiLlama today, the new token `base:0x3f5b…a4ee` and `coingecko:aero` | no price (the token did not exist) |

The stored CoinGecko price is wrong by +67.7%. The DefiLlama leg is right. Before the cutover the legacy contract was
the only AERO, and DefiLlama prices it the same as CoinGecko's legacy listing.

Aerodrome's 73 days outside ±2% in lane S's check: 72 are this CoinGecko error (2026-01-10 to 2026-03-27). One is
2026-02-23 (see 1.3).

### 1.3 Pendle, per bad day

Pendle's DefiLlama key is `ethereum:0x8085…d827`, PENDLE's Ethereum contract. It is the right token on the right chain.

- 25 days, 2026-01-10 to 2026-02-08: the stored CoinGecko price is 10% to 48% above both today's CoinGecko and
  DefiLlama. The 48% day is 2026-02-08: stored CoinGecko $1.7939, CoinGecko today $1.2141, DefiLlama $1.2157. Cause:
  the CoinGecko error of 1.1.
- 2026-01-19 (-2.5%), 2026-02-23 (-5.8%) and 2026-02-28 (+5.2%): stored CoinGecko equals CoinGecko today. DefiLlama
  differs. CoinGecko's hourly prices show PENDLE moving 4% to 8% within the hour around midnight on each of these days
  (for example 02-22 23:00 $1.1803, 02-23 00:00 $1.1275). The two sources stamp a fast market at slightly different
  instants. This is not a broken print and not a wrong contract.

2026-02-23 is also the worst day of Ethereum, Hyperliquid and Sky in lane S's check, for the same reason.

### 1.4 The same CoinGecko error on other projects

Stored CoinGecko `price_usd` against CoinGecko's history today, 2025-12-12 to 2026-10-12 (305 common days each):

| Project | Days off by more than 2% | Span | Worst |
| --- | --- | --- | --- |
| Aerodrome | 72 | 01-10..03-27 | +67.7% on 03-22 |
| Aethir | 72 | 01-10..03-27 | +33.6% on 02-22 |
| Chainlink | 72 | 01-10..03-27 | +16.7% on 03-08 |
| Plume | 70 | 01-10..03-27 | +604.9% on 02-25 |
| Uniswap | 63 | 01-10..03-27 | +10.0% on 02-09 |
| GEODNET | 47 | 02-04..03-27 | +14.8% on 03-05 |
| Morpho | 45 | 01-10..03-27 | +19.9% on 01-25 |
| Fluid | 42 | 01-11..03-27 | +5.6% on 03-08 |
| Maple | 26 | 02-16..03-27 | +7.1% on 03-22 |
| Pendle | 25 | 01-10..02-08 | +47.8% on 02-08 |
| Ether.fi | 20 | 01-14..03-17 | +31.3% on 03-14 |
| World Mobile | 17 | 01-11..03-09 | +66.3% on 01-13 |
| Ethereum | 2 | 04-04..04-06 | -2.7% on 04-06 |

Aave, Hyperliquid, Near, OriginTrail, Pyth, Sky and Solana: 0 days. 573 days in all.

### 1.5 What was changed, and what was not

- **Aerodrome's DefiLlama price source (done, as Jake asked).** `fetch.xref.llama_key` now gives the merged token
  `base:0x3f5bf3edac59d650d8fdf9657a71f2f904a3a4ee` for Aerodrome. It is declared as a handover the way the repo
  records one: `config.PROJECT_BY_NAME["Aerodrome"]["llama_key_handover"]` (from, to, at 2026-10-22), and
  `series_handover["price_usd_llama"]` with the two points in order, as Aethir's DefiLlama key change was declared.
- Read on coins.llama.fi on 2026-12-10: the new token's history starts 2026-10-23. From then the legacy and new
  contracts' 00:00 prices agree within 1% on every day to 11-27.
- Since R21 (2026-11-25) xref does not read coins.llama.fi. So the switch changes no read today. It is the key any
  later read uses. On the dumps it changes nothing: they end 2026-10-13, before the cutover, and hold only the legacy
  contract's rows. The measuring guard reads 0 violations.
- **The CoinGecko error is not fixed. It needs a choice Jake has not made.** The fix is to re-read CoinGecko's
  market_chart for 2026-01-10 to 2026-03-27 for the 12 projects above, and replace the stored `price_usd` and
  `market_cap_usd` rows (and `circulating_supply_implied`, which is formed from them). The catch-up never overwrites a
  stored row, so this is a deliberate overwrite in Jake's store. It moves frozen values: every cell that prices tokens
  on those days, such as Q-2 trajectory values and emissions in dollars. Volume was not checked.
- A deadline: CoinGecko's free and demo plans serve 365 days of history. 2026-01-10 leaves that window on 2027-01-10.

## 2. The seam window (item 1c)

### 2.1 The rule as built

- Jake: "A stitched price passes when the 5 days either side of the seam agree within 2%."
- The seam is CoinGecko's first stored day of `price_usd`, as in R45e.
- The window is the 5 days before the seam, the seam day and the 5 days after it. That is 11 days. The seam day is
  in the window and in the test. It counts on neither side.
- Every day in the window where both legs hold a value is compared. Every one must be within 2%.
- Fewer than 5 common days before the seam, or fewer than 5 after it, reads UNCHECKED, never PASSED.
- It replaces R45e's every-overlapping-day reading in the price overlap spec (config, R45f block:
  `seam_window_days`, `min_each_side`). `build_workbook.handover_overlap` hands a spec with a seam window to
  `_seam_window_overlap`. Nothing else in the machinery changed. `only_if_stitched`, the legs and the 2% are as before.
- The text opens "OVERLAP CHECK PASSED", "OVERLAP CHECK NOT PASSED" or "OVERLAP CHECK UNCHECKED", so reader_labels
  reads a passed seam as sound and the other two as a data caveat, as before.

### 2.2 The result: every stitched price is UNCHECKED

The before side can never hold a common day. The later leg is CoinGecko, and the seam is CoinGecko's first stored day,
so CoinGecko holds no day before it. On the 5 days after the seam every stitched project agrees well within 2%.

| Project | Seam | Common days before / after | Worst gap in the window | Result |
| --- | --- | --- | --- | --- |
| Aerodrome | 2025-09-12 | 0 / 5 | +0.39% on 09-15 | UNCHECKED |
| Chainlink | 2025-09-12 | 0 / 5 | -0.06% on 09-15 | UNCHECKED |
| Ethereum | 2025-09-12 | 0 / 5 | -0.14% on 09-13 | UNCHECKED |
| GEODNET | 2025-09-12 | 0 / 5 | -0.29% on 09-13 | UNCHECKED |
| Hyperliquid | 2025-09-12 | 0 / 5 | +0.22% on 09-12 | UNCHECKED |
| Maple | 2025-09-12 | 0 / 5 | -0.17% on 09-12 | UNCHECKED |
| Near | 2025-09-12 | 0 / 5 | +0.22% on 09-12 | UNCHECKED |
| Pendle | 2025-09-12 | 0 / 5 | +0.12% on 09-12 | UNCHECKED |
| Sky | 2025-09-12 | 0 / 5 | +0.13% on 09-13 | UNCHECKED |
| Pyth | 2025-12-02 | 0 / 0 | none | UNCHECKED: no DefiLlama coins price on the dumps |
| Solana | 2025-09-12 | 0 / 0 | none | UNCHECKED: no DefiLlama coins price on the dumps |

The worst gap counts the seam day. The other nine frozen projects have no seam on the dumps: their price is CoinGecko
alone, and no check is written (Aave, Aethir, Ether.fi, Fluid, Morpho, OriginTrail, Plume, Uniswap, World Mobile).

Before (R45e): the nine with both legs read NOT PASSED; Pyth and Solana read UNCHECKED.

**For Jake, a decision.** As written the rule cannot pass any stitched price, because CoinGecko has no day before its
own first day. Three ways out, none built:

1. Judge the 5 days after the seam only. All nine would pass, worst 0.39%.
2. Compare the 5 days before the seam against another stored price. None is stored that early on the dumps.
3. Read CoinGecko for the days before the seam. Those days are more than 365 days back, so a paid plan is needed.

### 2.3 Data labels, before and after

No label moved. NOT PASSED and UNCHECKED are both data caveats.

| Project | Before | After |
| --- | --- | --- |
| Aave | Good 8/8 | Good 8/8 |
| Aerodrome | Thin, lumpy 4/8 | Thin, lumpy 4/8 |
| Aethir | Thin 4/8 | Thin 4/8 |
| Chainlink | OK, lumpy 6/8 | OK, lumpy 6/8 |
| Ether.fi | Thin 5/8 | Thin 5/8 |
| Ethereum | OK 5/8 | OK 5/8 |
| Fluid | Thin 5/8 | Thin 5/8 |
| GEODNET | Good, lumpy 7/8 | Good, lumpy 7/8 |
| Hyperliquid | OK, lumpy 6/8 | OK, lumpy 6/8 |
| Maple | Thin 4/8 | Thin 4/8 |
| Morpho | Thin 5/8 | Thin 5/8 |
| Near | OK 4/7 | OK 4/7 |
| OriginTrail | OK 6/8 | OK 6/8 |
| Pendle | Thin, lumpy 4/8 | Thin, lumpy 4/8 |
| Plume | Good 7/8 | Good 7/8 |
| Pyth | Thin 1/8 | Thin 1/8 |
| Sky | Good, lumpy 7/8 | Good, lumpy 7/8 |
| Solana | Thin 6/8 | Thin 6/8 |
| Uniswap | Good, lumpy 7/8 | Good, lumpy 7/8 |
| World Mobile | Thin, lumpy 6/8 | Thin, lumpy 6/8 |

### 2.4 Frozen cells

None moved. `project_freeze --compare all` reads 0 undeclared moves on all 20. The text of the price check on the
cell's comment changes from NOT PASSED to UNCHECKED; comments are not frozen. `tests/fixtures/frozen_moves_r45f_seam.json`
is written empty (`{}`), with its loader `config._load_r45f_seam_moves` (reason "Jake 2026-12-10 R45f seam window"
when a move is declared), so a later reading of the rule that moves cells declares them there.

## 3. Item 3: C2 is retired

C2 reads Networks (A2). Its rule, its title and its first two chips are the A2 key, customer revenue ÷ emissions. On
Pays holders (A3) the key is revenue sent to holders ÷ new supply, a different quantity, and the card's own point is
that Morpho's revenue does not reach the token, which would make that key zero. So the card only makes sense on A2,
and Morpho is not on A2.

`highlights.CARD_BUILDERS` no longer holds `card_c2`. `highlights.RETIRED_CARDS` records why. The function and its
condition stay defined. The other card rules and the floor of 5 are unchanged.

On the dump build C2 does not render, as before (it was omitted because Morpho has no row on Networks). The cards that
render are C3, C5, C7, C8 and C9, five, so the floor is met. C1, C4 and C6 are omitted for their conditions.

Seven pins in `tests/test_highlights.py` stated C2's old behaviour. They are repinned, with the old values in
comments. 34 passed, 9 skipped.

## 4. Checks

| Check | Result |
| --- | --- |
| `free -g` before each build | 14 to 15 GB available |
| `python project_freeze.py --compare all` | 0 undeclared moves on all 20 projects |
| `python measuring_guard.py --compare tests/fixtures/guard_baseline.json` | 0 violations, 0 accepted losses |
| The three float test files | 31 passed |
| `python recalc_check.py` on the reader | 5,849 formulas, 0 mismatches, 0 errors |

No bound or tolerance was loosened. No allowlist entry was added.

## 5. Laptop block (read-only)

Run in Windows PowerShell 5.1 from the repo root, as one paste, after the R45f merge. Every step only reads. A1 prints
Aerodrome's DefiLlama price rows around the cutover beside CoinGecko's. A2 prints each frozen project's seam under the
new rule from the store. The build writes the check only where `price_usd` is stitched; A2 prints it for every project
and lists the stored measuring points of `price_usd` beside it.

```powershell
& {
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

# A1. READ-ONLY: Aerodrome's DefiLlama price rows around the 2026-10-22 cutover, beside CoinGecko's
@'
import sqlite3
con = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
q = ("SELECT substr(date,1,10), metric, value, source, fetched_at FROM metrics WHERE project = 'Aerodrome' "
     "AND metric IN ('price_usd_llama', 'price_usd_llama_at', 'price_usd') "
     "AND substr(date,1,10) BETWEEN '2026-10-15' AND '2026-11-01' ORDER BY 1, 2")
print("A1  Aerodrome price rows 2026-10-15..2026-11-01 (store opened read-only)")
for d, m, v, s, f in con.execute(q):
    print(f"  {d}  {m:20s} {v if v is None else round(v, 6)!s:>10s}  {s[:70]:70s}  read {f}")
'@ | python -

# A2. READ-ONLY: each frozen project's price seam under Jake's 5-days-either-side rule (config + build_workbook only read)
@'
import os, sys, sqlite3
sys.path.insert(0, os.getcwd())
import pandas as pd
import config
import build_workbook as bw
from fetch.base import _measuring_point
con = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
df = pd.read_sql("SELECT date, project, metric, value, source FROM metrics "
                 "WHERE metric IN ('price_usd', 'price_usd_llama')", con)
groups = {k: g for k, g in df.groupby(["project", "metric"])}
print("A2  price seam per frozen project: window = 5 days before, the seam day, 5 days after; every common day within 2%")
for name in sorted(config.FROZEN_PROJECTS):
    spec = ((config.PROJECT_BY_NAME[name].get("series_handover") or {}).get("price_usd") or {}).get("overlap")
    if not spec or not spec.get("seam_window_days"):
        print(f"  {name:13s} no seam-window spec in config (is the R45f merge in?)")
        continue
    g = groups.get((name, "price_usd"))
    pts = sorted(set(g["source"].astype(str).map(_measuring_point))) if g is not None else []
    r = bw.handover_overlap(groups, name, spec)
    res = "UNCHECKED" if r.get("unchecked") else ("PASSED" if r["passed"] else "NOT PASSED")
    worst = "none" if r.get("worst_gap") is None else f"{r['worst_gap']:+.2f}% on {r['worst_day']}"
    print(f"  {name:13s} seam {r.get('seam', '-'):10s} before {r['before']} after {r['after']} worst {worst:22s} "
          f"{res:10s} price_usd points: {', '.join(pts)[:80]}")
'@ | python -
}
```

## 6. Files

- Changed: `build_workbook.py` (`_seam_window_overlap`), `config.py` (the R45f block at the tail), `fetch/xref.py`
  (`llama_key` reads `llama_key_handover`), `highlights.py` (C2 retired), `tests/test_highlights.py` (seven repins).
- New: `tests/fixtures/frozen_moves_r45f_seam.json` (empty), this file.
- Not touched: Plume's block and the revenue split code (lane PLUME).
