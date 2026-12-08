# R44 laptop block (lane CS2): Aerodrome's float, market cap of the float and lock rate on 2026-12-07

Run this in PowerShell 5.1 from the repo root, as one paste. If a line prints something other than what is listed below, stop and paste it back.

**Every step is READ-ONLY.** The block opens `metrics.db` read-only and writes nothing. It changes no code and needs no branch change: the lane's code is not pushed yet, so the sums are written out inline below.

**Why.** Jake's three tests for Aerodrome's float (Jake 2026-12-08 R44 A2-float) were checked on the reads this repo holds, which stop on 2026-11-17. This block prints the same three figures on your store for 2026-12-07:

- the free float;
- the free float's market cap;
- the lock rate.

It prints the float two ways. "R43" is the old way: the whole gap comes off our components. "R44" is the fix: only the measured locks come off as outside CoinGecko.

```powershell
& {
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

# R1. READ-ONLY: the reads on or before 2026-12-07, and the three figures
@'
import sqlite3
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
DAY = "2026-12-07"

def read(metric, source_like="%"):
    r = c.execute("""SELECT substr(date,1,10), value, source FROM metrics WHERE project='Aerodrome' AND metric=?
                     AND source LIKE ? AND substr(date,1,10) <= ? ORDER BY substr(date,1,10) DESC, fetched_at DESC
                     LIMIT 1""", (metric, source_like, DAY)).fetchone()
    flag = "" if r and r[0] == DAY else "   <-- NOT READ ON 12-07"
    print(f"{metric:32s} {r[0] if r else None}  {r[1] if r else None!s:>22}  {(r[2] if r else '')[:60]}{flag}")
    return float(r[1]) if r else None

cg      = read("circulating_supply")                    # CoinGecko's circulating: circulating in use (source printed)
own     = read("circulating_supply_onchain")            # our own view: the float's basis
ve      = read("ve_locked_supply_tokens")               # every sAERO / veAERO lock
managed = read("filing_managed_lock_tokens")            # the issuer wallets' stakes (inside ve)
noncirc = read("noncirculating_holding_tokens")         # the issuer wallets' liquid AERO + the Velodrome allocation
velo    = read("aero_velo_reserve_tokens")              # the Velodrome allocation (outside our issuer component)
buyer   = read("aero_buyer_liquid_tokens")              # the buyer Safe's liquid AERO
price   = read("price_usd")
need = dict(cg=cg, own=own, ve=ve, managed=managed, noncirc=noncirc, velo=velo, price=price)
miss = [k for k, v in need.items() if v is None]
if miss:
    print("MISSING READS - stop here:", miss)
    raise SystemExit
buyer = buyer or 0.0

lock = max(0.0, ve - managed)
issuer = (noncirc - velo) + managed + buyer
gap = max(0.0, own - cg)

def float_with(outside):
    left = {"lock": lock, "issuer": issuer}
    for k in ("lock", "issuer"):
        take = min(left[k], outside)
        left[k] -= take
        outside -= take
    return cg - left["lock"] - left["issuer"], left

ff_old, left_old = float_with(gap)
ff_new, left_new = float_with(min(gap, ve))
print()
print(f"gap (own - CoinGecko)          {gap:>20,.2f}")
print(f"cap (measured locks, ve)       {ve:>20,.2f}")
print(f"issuer liquid inside CoinGecko {noncirc - velo + buyer:>20,.2f}")
print(f"R43 float (whole gap off)      {ff_old:>20,.2f}   left: {left_old}")
print(f"R44 float (locks off only)     {ff_new:>20,.2f}   left: {left_new}")
print(f"R44 float <= CoinGecko          {ff_new <= cg}")
print(f"free float market cap ($)      {ff_new * price:>20,.2f}   (R43: {ff_old * price:,.2f})")
print(f"lock rate (ve - managed) / own {lock / own:>20.6f}")
'@ | python -
}
```

## What each step should print

- **S0.** `store free (no logs\store.lock)`. If it shows `LOCK HELD`, the block stops. Wait for that run to finish.
- **R1, the reads.** Eight lines, one per series, each with its date, value and source.
  - Each should be dated `2026-12-07`. A line that ends `<-- NOT READ ON 12-07` names a series whose last read is earlier. The figures then use that older read. Paste the block back either way.
  - `circulating_supply` should be about 793M, with a CoinGecko source (as Jake read on 12-07).
  - `circulating_supply_onchain` should be about 2,164M.
  - If a line prints `None`, the block prints `MISSING READS` and stops. Paste it back.
- **R1, the figures.**
  - `gap` is about 1,371M, the gap Jake read on 12-07.
  - `cap` is the sAERO total. It was 1,078.0M on 11-17.
  - The `R44 float` is CoinGecko's figure less the issuer's liquid AERO and the buyer Safe's liquid AERO. On 11-17 that was 724.17M − 37.81M = 686.36M. Both `left` amounts on the R44 line should be about the liquid figure for `issuer` and 0 for `lock`.
  - The `R43 float` equals CoinGecko's figure, because the old way zeroed the issuer's liquid AERO.
  - `R44 float <= CoinGecko` prints `True`.
  - The lock rate was 0.307 on the 2026-10-13 dump. On the new token it reads sAERO less the issuer's stakes, over our own view.

The rule's issuer series in the build also rolls forward between reads (`RULE_IN["Aerodrome"]["flow_in"]`). If every read above is dated 12-07, the block's figures and the build's agree.

Kill any process by its PID only. Don't push anything from this block. It changes no code.
