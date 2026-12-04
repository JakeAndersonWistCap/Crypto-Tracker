"""R42b lane UM2 — READ-ONLY store checks for Jake's decisions 3 and 7 (docs/r42b_lane_um2.md).

Never writes. It opens metrics.db read-only (sqlite URI mode=ro) and prints:

  uniswap   Q0 holder revenue (UNI landed at 0x…dEaD x that day's price) against revenue (DefiLlama's released value),
            on the days both lines hold: the gap in $ and in UNI, split into (a) UNI landed − UNI released at revenue's
            average price, (b) the price between release and landing, (c) the price point of the burn's day; and the
            UNI in flight (released − burned since the switch) at the window's two ends. With --chains (keyless
            network: api.llama.fi and eth.blockscout.com, robots.txt checked first, User-Agent token-metrics-check/1.0)
            it adds the same split by bridge: DefiLlama's releases by chain against the UNI each L1 bridge delivered.
  maple     the monthly lines: Maple's revenue, its buyback ($ and SYRUP), the buyback's share of that month's revenue
            beside MIP-021's band for it, DefiLlama's revenue and holders' revenue by month, and the 90-day sums.

    python r42b_um2_store_check.py uniswap                     # metrics.db here, as-of = the newest price day
    python r42b_um2_store_check.py uniswap --chains --asof 2026-12-03
    python r42b_um2_store_check.py maple --db path\\to\\metrics.db
"""
import argparse
import datetime as dt
import json
import re
import sqlite3
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
UA = "token-metrics-check/1.0"
DAY = dt.timedelta(days=1)


def _series(con, project: str, metric: str) -> dict:
    """{date: (value, source)} of one stored series."""
    return {dt.date.fromisoformat(d[:10]): (float(v), s) for d, v, s in con.execute(
        "SELECT date, value, source FROM metrics WHERE project=? AND metric=? AND value IS NOT NULL ORDER BY date",
        (project, metric))}


def _asof(con, project: str, given: str | None) -> dt.date:
    if given:
        return dt.date.fromisoformat(given)
    (d,) = con.execute("SELECT MAX(date) FROM metrics WHERE project=? AND metric='price_usd'", (project,)).fetchone()
    return dt.date.fromisoformat(d[:10])


def _get(url: str):
    sys.path.insert(0, str(HERE))
    from fetch.scrape import robots_verdict          # the repo's own robots.txt check: a refusal stops the read
    ok, why = robots_verdict(url)
    if not ok:
        raise SystemExit(f"robots.txt refuses {url.split('?')[0]}: {why} — not read")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def _split(burn: dict, rel_usd: dict, price: dict, days: list) -> dict:
    """The three terms over `days`: burn {day: UNI}, rel_usd {day: $ released}, price {day: the 00:00 UTC price}."""
    hv = sum(burn[d] * price[d] for d in days)
    rev = sum(rel_usd[d] for d in days)
    s_b = sum(burn[d] for d in days)
    s_r = sum(rel_usd[d] / price[d + DAY] for d in days)
    p_rel, p_end, p_start = rev / s_r, sum(burn[d] * price[d + DAY] for d in days) / s_b, hv / s_b
    return {"hv": hv, "rev": rev, "burned": s_b, "released": s_r, "p_rel": p_rel, "p_end": p_end, "p_start": p_start,
            "a": (s_b - s_r) * p_rel, "b": s_b * (p_end - p_rel), "c": s_b * (p_start - p_end)}


def uniswap(con, asof: dt.date, chains: bool) -> None:
    sys.path.insert(0, str(HERE))
    import config
    P = "Uniswap"
    ev = config.UNISWAP_R42B_GAP
    price = {d: v for d, (v, _s) in _series(con, P, "price_usd").items()}
    rev_rows = _series(con, P, "revenue_usd")
    burn_rows = _series(con, P, "gross_burn_tokens")
    lo = asof - dt.timedelta(days=90)
    span = {}                                            # a `[span=Nd]` burn row covers the N days ending on it
    for d, (_v, s) in burn_rows.items():
        m = re.search(r"\[span=(\d+)d\]", s or "")
        for k in range(int(m.group(1)) if m else 1):
            span[d - k * DAY] = d
    win = [lo + k * DAY for k in range(1, 91)]
    days = [d for d in win if d in rev_rows and d in span and d in price and d + DAY in price and span[d] in price
            and span[d] <= asof]
    if not days:
        raise SystemExit("no day of the window is held by both lines with both prices")
    burn = {d: 0.0 for d in days}
    for d in sorted({span[d] for d in days}):            # a span row's UNI sits on its own day
        if d in burn:
            burn[d] = burn_rows[d][0]
    rel = {d: rev_rows[d][0] for d in days}
    src = {}
    for d in days:
        k = (rev_rows[d][1] or "").split("[")[0]
        src[k] = src.get(k, 0) + 1
    t = _split(burn, rel, price, days)
    print(f"UNISWAP — as-of {asof}, window ({lo}, {asof}]; days both lines hold with both prices: {len(days)} "
          f"({days[0]} to {days[-1]})")
    print(f"  revenue_usd rows by source: {src}  "
          + ("(DefiLlama's released value: Firepit Released x threshold x the UNI price)" if "defillama" in src else ""))
    print(f"  HOLDER REVENUE {t['hv']:,.0f} $ = {t['burned']:,.0f} UNI landed at 0x…dEaD x that day's 00:00 UTC price")
    print(f"  REVENUE        {t['rev']:,.0f} $ = {t['released']:,.0f} UNI released (each day's $ ÷ the next day's 00:00 price)")
    print(f"  GAP {t['hv'] - t['rev']:,.0f} $;  $ quotient {t['hv'] / t['rev']:.4f};  UNI quotient {t['burned'] / t['released']:.4f}")
    print(f"    (a) tokens: {t['burned'] - t['released']:,.0f} UNI more landed than released x revenue's average price "
          f"{t['p_rel']:.3f} = {t['a']:,.0f} $")
    print(f"    (b) price, release -> landing: the burned UNI's average end-of-day price {t['p_end']:.3f} against "
          f"{t['p_rel']:.3f} = {t['b']:,.0f} $")
    print(f"    (c) price point: the burn is valued at the start of its day ({t['p_start']:.3f}), not the end = {t['c']:,.0f} $")
    since = dt.date.fromisoformat(config.VALUE_TIMING[P]["since"])
    cum, at = 0.0, {}
    d = since
    while d <= asof:
        if d in rev_rows and d + DAY in price:
            cum += rev_rows[d][0] / price[d + DAY]
        if d in burn_rows:
            cum -= burn_rows[d][0]
        at[d] = cum
        d += DAY
    print(f"  UNI IN FLIGHT (released − burned since {since}, the stored series): {at.get(days[0] - DAY, float('nan')):,.0f} "
          f"on {days[0] - DAY}, {at[days[-1]]:,.0f} on {days[-1]} — the fall is (a)")
    for m, lab in (("tokenjar_inflow_usd", "TokenJar inflows (accrued), same days"),
                   ("revenue_usd_defillama", "DefiLlama's released value, same days")):
        s = _series(con, P, m)
        got = [d for d in days if d in s]
        print(f"  {lab}: " + (f"{sum(s[d][0] for d in got):,.0f} $ over {len(got)} of {len(days)} days" if got else
                             "no row stored in the window"))
    bal = _series(con, P, "tokenjar_balance_usd")
    b0 = [d for d in bal if d < days[0]]
    b1 = [d for d in bal if d <= days[-1]]
    print("  TokenJars' undistributed balance: " + (
        f"{bal[b0[-1]][0]:,.0f} $ on {b0[-1]} -> {bal[b1[-1]][0]:,.0f} $ on {b1[-1]} (accrued, not yet released: it moves "
        "neither line — both are booked at the release)" if b0 and b1 else "not stored at both ends of the window"))
    if not chains:
        print("  (--chains adds the split by bridge: keyless, api.llama.fi + eth.blockscout.com)")
        return
    # ---- BY BRIDGE (network): DefiLlama's releases by chain against the UNI each L1 bridge delivered to 0x…dEaD
    dl = _get("https://api.llama.fi/summary/fees/uniswap?dataType=dailyRevenue")
    by = {}
    for ts, b in dl["totalDataChartBreakdown"]:
        d = dt.datetime.fromtimestamp(ts, dt.timezone.utc).date()
        for ch, vers in b.items():
            by.setdefault(ev["chain_group"].get(ch, ev["same_day"]), {})
            g = by[ev["chain_group"].get(ch, ev["same_day"])]
            g[d] = g.get(d, 0.0) + sum(vers.values())
    first = days[0] - 12 * DAY
    block0 = ev["block_at"][1] - int((dt.date.fromisoformat(ev["block_at"][0]) - first).days * 7200 * 1.02)
    landed, start, seen = {}, block0, set()
    while True:
        j = _get("https://eth.blockscout.com/api?module=account&action=tokentx&address=" + ev["dead"]
                 + "&contractaddress=" + config.PROJECT_BY_NAME[P]["contracts"]["token"]["address"]
                 + f"&startblock={start}&endblock=99999999&sort=asc&page=1&offset=1000")
        res = j.get("result") or []
        for x in res if isinstance(res, list) else []:
            k = (x["hash"], x.get("logIndex"), x["value"])
            if k in seen or x["to"].lower() != ev["dead"].lower():
                continue
            seen.add(k)
            d = dt.datetime.fromtimestamp(int(x["timeStamp"]), dt.timezone.utc).date()
            g = ev["sender_group"].get(x["from"].lower(), ev["same_day"])
            landed.setdefault(g, {})
            landed[g][d] = landed[g].get(d, 0.0) + int(x["value"]) / 1e18
        if not isinstance(res, list) or len(res) < 1000:
            break
        start = int(res[-1]["blockNumber"])
    print(f"  BY BRIDGE, {days[0]} to {days[-1]} (UNI; released = DefiLlama's $ of the day ÷ the next day's 00:00 price):")
    print(f"    {'group':44s} {'lag':>3s} {'released':>11s} {'landed':>11s} {'flight start':>12s} {'flight end':>11s} "
          f"{'not matched':>11s}")
    tot = [0.0] * 5
    for g in list(dict.fromkeys(list(ev["lag_days"]) + [ev["same_day"]])):
        k = ev["lag_days"].get(g, 0)
        r = {d: v / price[d + DAY] for d, v in by.get(g, {}).items() if d + DAY in price}
        rel_w = sum(r.get(d, 0.0) for d in days)
        land_w = sum(landed.get(g, {}).get(d, 0.0) for d in days)
        f0 = sum(r.get(days[0] - i * DAY, 0.0) for i in range(1, k + 1))
        f1 = sum(r.get(days[-1] - i * DAY, 0.0) for i in range(0, k))
        row = (rel_w, land_w, f0, f1, land_w - rel_w - (f0 - f1))
        tot = [a + b for a, b in zip(tot, row)]
        print(f"    {g:44s} {k:>3d} " + " ".join(f"{v:>11,.0f}" for v in row))
    print(f"    {'TOTAL':44s}     " + " ".join(f"{v:>11,.0f}" for v in tot))
    print(f"    in flight fell by {tot[2] - tot[3]:,.0f} UNI = {(tot[2] - tot[3]) * t['p_rel']:,.0f} $ at revenue's average "
          f"price; not matched {tot[4]:,.0f} UNI = {tot[4] * t['p_rel']:,.0f} $")


def maple(con, asof: dt.date) -> None:
    sys.path.insert(0, str(HERE))
    import config
    P = "Maple"
    tiers = config.PROJECT_BY_NAME[P]["fee_tiers"]["tiers"]
    rev, bb, tok = (_series(con, P, m) for m in ("revenue_usd", "actual_buyback_usd", "actual_buyback_tokens"))
    dl_r, dl_h = _series(con, P, "revenue_usd_defillama"), _series(con, P, "holders_revenue_usd")

    def band(x):
        return next(t_["share_to_buyback"] for t_ in tiers if x >= t_["from_usd"] and (t_["to_usd"] is None or x < t_["to_usd"]))

    def month(s, d):
        return sum(v for k, (v, _s) in s.items() if (k.year, k.month) == (d.year, d.month))

    print(f"MAPLE — as-of {asof}. Monthly rows, dated month-end (Maple's own page), from 2026-06:")
    print(f"  {'month':8s} {'revenue $':>13s} {'buyback $':>11s} {'SYRUP':>14s} {'share':>7s} {'MIP-021 band':>12s} "
          f"{'band x revenue':>14s} {'DL revenue':>11s} {'DL holders':>10s} {'DL share':>8s}")
    for d in sorted(k for k in rev if k >= dt.date(2026, 6, 1)):
        r = rev[d][0]
        b = bb.get(d, (None,))[0]
        dr, dh = month(dl_r, d), month(dl_h, d)
        mip = band(r) if d >= dt.date(2026, 7, 1) else None
        print(f"  {d.strftime('%Y-%m'):8s} {r:>13,.0f} " + (f"{b:>11,.0f} {tok.get(d, (0.0,))[0]:>14,.2f} {b / r:>7.2%}"
                                                          if b is not None else f"{'no row':>11s} {'':>14s} {'':>7s}")
              + (f" {mip:>12.0%} {mip * r:>14,.0f}" if mip is not None else f" {'MIP-019/020':>12s} {'':>14s}")
              + f" {dr:>11,.0f} {dh:>10,.0f} " + (f"{dh / dr:>8.2%}" if dr else ""))
    last = max(bb) if bb else None
    if last:
        m3 = sorted(k for k in bb if k <= last)[-3:]
        hb, hr = sum(bb[k][0] for k in m3), sum(rev[k][0] for k in m3 if k in rev)
        print(f"  Last three buyback months ({m3[0].strftime('%Y-%m')}..{m3[-1].strftime('%Y-%m')}): buyback {hb:,.0f} $ ÷ "
              f"revenue {hr:,.0f} $ = {hb / hr:.2%}")
    lo = asof - dt.timedelta(days=90)
    w = [k for k in dl_r if lo < k <= asof]
    sr, sh = sum(dl_r[k][0] for k in w), sum(dl_h[k][0] for k in w if k in dl_h)
    print(f"  DefiLlama, ({lo}, {asof}]: revenue {sr:,.0f} $, holders' revenue {sh:,.0f} $ = {sh / sr:.2%} over {len(w)} days "
          f"({min(w)} to {max(w)}) — an estimate: a MIP-021 band x DefiLlama's own daily revenue, not Maple's buyback")
    dv = _series(con, P, "ssf_safe_buyback_inflow_tokens")
    got = [(k, v) for k, (v, _s) in dv.items() if v > 0 and k >= dt.date(2026, 6, 1)]
    print("  SYRUP into Safe 0x58BE… from the buyback delivery wallet (on chain, stored): "
          + (", ".join(f"{k} {v:,.2f}" for k, v in got) or "no row above 0 since 2026-06"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("uniswap", "maple"))
    ap.add_argument("--db", default="metrics.db")
    ap.add_argument("--asof")
    ap.add_argument("--chains", action="store_true", help="uniswap: add the split by bridge (keyless network reads)")
    a = ap.parse_args(argv)
    con = sqlite3.connect(f"file:{Path(a.db).resolve().as_posix()}?mode=ro", uri=True)
    try:
        if a.what == "uniswap":
            uniswap(con, _asof(con, "Uniswap", a.asof), a.chains)
        else:
            maple(con, _asof(con, "Maple", a.asof))
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    raise SystemExit(main())
