"""sense_checks.py: the sense checks of the accuracy audit (weekend round, lane 1 e).

    python charlie_tools/sense_checks.py <metrics.db> <folder holding both workbooks> [--asof YYYY-MM-DD]
        [--basis coingecko|fec5861] [--out sense_checks.csv]

It runs on the stored rows and on the workbook's stored values, for every project-day in the 90-day window. It
imports no build code. The checks:
    1  holder revenue <= revenue <= fees           the three lines day by day, the workbook's 90-day cells, and
                                                   DefiLlama's stored trio day by day
    2  free float <= circulating <= total supply <= max supply     day by day and in the workbook's cells
    3  market cap <= FDV, and price x circulating = market cap     day by day (CoinGecko's stored trio) and in the cells
    4  legs sum to their totals                    the free float's components, the outflow legs against dilution,
                                                   holder value yield less dilution against net holder yield
    5  no negative flows                           every stored flow a headline reads
    6  no duplicate days                           every stored series a headline reads
Each breach is one row: the check, the project, the day, the two sides and the size. A cause is filled from
sense_check_causes.json where one has been written down. Any other breach reads "unexplained".
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import recompute as rc                                   # noqa: E402
import trace as tr                                       # noqa: E402
from workbook_values import Workbooks, headline_values, is_number, find_files   # noqa: E402

EPS = 1e-9
REL = 0.005          # two figures that should be equal may differ by half a percent (two reads at different hours)
CAUSES = os.path.join(HERE, "sense_check_causes.json")


def over(a, b, rel=REL) -> bool:
    """a is above b by more than the tolerance."""
    return a - b > rel * max(abs(a), abs(b), EPS)


def differs(a, b, rel=REL) -> bool:
    return abs(a - b) > rel * max(abs(a), abs(b), EPS)


def run(db: str, folder: str, asof: str | None, basis: str) -> list[dict]:
    names = rc.project_names()
    rows = rc.Rows(db, names)
    asof = asof or rows.last_day(names)
    win = rc.window(asof)
    reader, audit = find_files(folder)
    book = headline_values(reader, audit, Workbooks(reader, audit, formulas=True), names)
    out: list[dict] = []

    def breach(check, project, day, what, left, right, note=""):
        size = None
        if is_number(left) and is_number(right) and max(abs(left), abs(right)) > 0:
            size = round(100 * (left - right) / max(abs(left), abs(right)), 3)
        out.append({"check": check, "project": project, "day": day, "what": what, "left": left, "right": right,
                    "size_pct": size, "note": note})

    for p in names:
        rule = rc.RULES[p]
        calc = rc.Calc(rows, p, asof)
        b = book[p]

        # 1. holder revenue <= revenue <= fees
        lines = {}
        for k in ("fees", "revenue", "holder_revenue"):
            r = rule.get(k)
            lines[k] = calc.ev(r["e"]) if r and r["e"] is not None else None
        for lo, hi in (("holder_revenue", "revenue"), ("revenue", "fees")):
            if lines[lo] is None or lines[hi] is None:
                continue
            if rule[lo]["cadence"] != rule[hi]["cadence"]:
                continue                                     # a monthly line against a daily one: the 90-day cells below
            for d in win:
                if d in lines[lo] and d in lines[hi] and over(lines[lo][d], lines[hi][d]) and lines[lo][d] > 1.0:
                    breach("1 holder revenue <= revenue <= fees", p, d, f"{lo} above {hi} (the lines' stored days)",
                           lines[lo][d], lines[hi][d])
        for lo, hi in (("holder_revenue_90d", "revenue_90d"), ("revenue_90d", "fees_90d")):
            x, y = b[lo]["value"], b[hi]["value"]
            if is_number(x) and is_number(y) and over(x, y):
                breach("1 holder revenue <= revenue <= fees", p, asof, f"workbook {lo} above {hi}", x, y)
        dl = {m: rows.s(p, m) for m in ("holders_revenue_usd", "revenue_usd", "fees_usd")}
        srcs = {m: rows.raw(p, m) for m in dl}
        for lo, hi in (("holders_revenue_usd", "revenue_usd"), ("revenue_usd", "fees_usd")):
            for d in win:
                if d in dl[lo] and d in dl[hi] and srcs[lo][d][1].startswith("defillama") and \
                        srcs[hi][d][1].startswith("defillama") and over(dl[lo][d], dl[hi][d]) and dl[lo][d] > 1.0:
                    breach("1 holder revenue <= revenue <= fees", p, d, f"stored DefiLlama {lo} above {hi}",
                           dl[lo][d], dl[hi][d])

        # 2. free float <= circulating <= total supply <= max supply
        circ, _w, _i, _y = rc.circulating_series(calc, rule, basis)
        circ = calc.carried(circ, limit=rc.CIRC_CARRY_DAYS) if basis == "fec5861" else circ
        total = calc.carried(calc.ev(rule["total_supply"]["e"]))
        mx = calc.carried(rows.s(p, "max_supply"))
        for d in win:
            c, t, m = circ.get(d), total.get(d), mx.get(d)
            if c is not None:
                _comp, ff = rc.free_float_on(calc, rule["float"], c, d)
                if ff is not None and over(ff, c, EPS):
                    breach("2 free float <= circulating", p, d, "free float above circulating", ff, c)
                if ff is not None and ff < 0:
                    breach("2 free float <= circulating", p, d, "free float below 0", ff, 0.0)
            if c is not None and t is not None and over(c, t, 1e-4):
                breach("2 circulating <= total supply", p, d, f"circulating ({basis} basis) above total supply", c, t)
            if t is not None and m is not None and m > 0 and over(t, m, 1e-4):
                breach("2 total supply <= max supply", p, d, "total supply above max supply", t, m)
        cg_c, cg_t = rows.s(p, "circulating_supply"), rows.s(p, "total_supply_coingecko") or rows.s(p, "total_supply")
        for d in win:
            if d in cg_c and d in cg_t and over(cg_c[d], cg_t[d], 1e-4):
                breach("2 circulating <= total supply", p, d, "CoinGecko's stored circulating above its stored total",
                       cg_c[d], cg_t[d])
        w = {k: b[k]["value"] for k in ("free_float", "circulating", "total_supply", "max_supply", "market_cap", "fdv", "price")}
        for lo, hi in (("free_float", "circulating"), ("circulating", "total_supply"), ("total_supply", "max_supply")):
            if is_number(w[lo]) and is_number(w[hi]) and over(w[lo], w[hi], 1e-4):
                breach(f"2 {lo.replace('_', ' ')} <= {hi.replace('_', ' ')}", p, asof, f"workbook {lo} above {hi}", w[lo], w[hi])

        # 3. market cap <= FDV; price x circulating = market cap
        px, mc, fdv = rows.price(p), rows.s(p, "market_cap_usd"), rows.s(p, "fdv_usd")
        for d in win:
            if d in mc and d in fdv and over(mc[d], fdv[d], 1e-3):
                breach("3 market cap <= FDV", p, d, "CoinGecko's stored market cap above its stored FDV", mc[d], fdv[d])
            if d in mc and d in px and d in cg_c and differs(px[d] * cg_c[d], mc[d]):
                breach("3 price x circulating = market cap", p, d,
                       "stored price x CoinGecko's circulating against CoinGecko's stored market cap", px[d] * cg_c[d], mc[d])
        if is_number(w["market_cap"]) and is_number(w["fdv"]) and over(w["market_cap"], w["fdv"], 1e-4):
            breach("3 market cap <= FDV", p, asof, "workbook market cap above FDV", w["market_cap"], w["fdv"])
        if all(is_number(w[k]) for k in ("price", "circulating", "market_cap")) and \
                differs(w["price"] * w["circulating"], w["market_cap"], 1e-6):
            breach("3 price x circulating = market cap", p, asof, "workbook price x circulating against its market cap",
                   w["price"] * w["circulating"], w["market_cap"])
        if all(is_number(w[k]) for k in ("price", "total_supply", "fdv")) and differs(w["price"] * w["total_supply"], w["fdv"], 1e-6):
            breach("3 price x total supply = FDV", p, asof, "workbook price x total supply against its FDV",
                   w["price"] * w["total_supply"], w["fdv"])

        # 4. legs sum to their totals (the workbook's cells)
        parts = [b[k]["value"] for k in ("float_staked_locked", "float_issuer_treasury", "float_held_buybacks")]
        if is_number(w["free_float"]) and is_number(w["circulating"]):
            s = w["circulating"] - sum(x for x in parts if is_number(x))
            if differs(s, w["free_float"], 1e-6):
                breach("4 legs sum to totals", p, asof, "circulating less the three components against the free float", s, w["free_float"])
        hvy, dil, nhy = (b[k]["value"] for k in ("holder_value_yield", "dilution_pct_market_cap", "net_holder_yield"))
        if all(is_number(x) for x in (hvy, dil, nhy)) and abs((hvy - dil) - nhy) > 0.0005:
            breach("4 legs sum to totals", p, asof, "holder value yield less dilution against net holder yield (half a "
                   "tenth of a point or more)", hvy - dil, nhy)
        legs = [b[f"outflow_{c}_usd_year"]["value"] for c in "abcdef"]
        mine = rc.recompute_project(rows, p, asof, basis)
        avg = mine["_market_cap_avg"]["value"]
        if is_number(dil) and avg and any(is_number(x) for x in legs):
            s = sum(x for x in legs if is_number(x)) / avg
            if differs(s, dil, 0.02):
                breach("4 legs sum to totals", p, asof, "the six outflow cells / the recomputed average market cap "
                       "against the dilution cell", s, dil)
        fdv_rev, rev_ann = b["fdv_over_revenue"]["value"], b["revenue_annualised"]["value"]
        if all(is_number(x) for x in (fdv_rev, rev_ann, w["fdv"])) and rev_ann and differs(w["fdv"] / rev_ann, fdv_rev, 1e-6):
            breach("4 legs sum to totals", p, asof, "FDV / revenue (annualised) against the FDV / revenue cell",
                   w["fdv"] / rev_ann, fdv_rev)

        # 5 and 6. negative flows and duplicate days, on every stored series a headline reads
        series = set()
        for k in ("circ", "total_supply", "float", "fees", "revenue", "holder_revenue", "holder_value", "outflows"):
            series.update(tr.rule_series(p, k)[0])
        for m in sorted(series):
            raw = rows.raw(p, m)
            flowish = m.endswith(("_usd", "_tokens")) and not any(x in m for x in (
                "supply", "balance", "holding", "locked", "held", "staked", "unvested", "market_cap", "fdv", "price",
                "liquid", "stake"))
            if flowish:
                for d in win:
                    if d in raw and raw[d][0] is not None and raw[d][0] < 0:
                        breach("5 no negative flows", p, d, f"{m} is negative", raw[d][0], 0.0)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    marks = ",".join("?" for _ in names)
    for p, m, day, n in con.execute(
            f"SELECT project, metric, substr(date,1,10) AS day, COUNT(*) FROM metrics WHERE project IN ({marks}) "
            "AND substr(date,1,10) >= ? GROUP BY project, metric, day HAVING COUNT(*) > 1", names + [win[0]]):
        breach("6 no duplicate days", p, day, f"{m} holds {n} rows for one day", n, 1)
    odd = con.execute(f"SELECT COUNT(*) FROM metrics WHERE project IN ({marks}) AND length(date) <> 10", names).fetchone()[0]
    if odd:
        breach("6 no duplicate days", "(all)", asof, "rows whose date is not a plain YYYY-MM-DD day", odd, 0)
    con.close()
    causes = []
    if os.path.exists(CAUSES):
        with open(CAUSES, encoding="utf-8") as fh:
            causes = json.load(fh)["causes"]
    for r in out:
        r["cause"] = "unexplained"
        for c in causes:
            if c["check"] in r["check"] and c["project"] in (r["project"], "*") and c.get("what", "") in r["what"]:
                r["cause"] = c["cause"]
                break
        r["basis"], r["asof"] = basis, asof
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("db")
    ap.add_argument("folder")
    ap.add_argument("--asof", default=None)
    ap.add_argument("--basis", default="fec5861", choices=("coingecko", "fec5861"))
    ap.add_argument("--out", default="sense_checks.csv")
    a = ap.parse_args(argv)
    rows = run(a.db, a.folder, a.asof, a.basis)
    cols = ["check", "project", "day", "what", "left", "right", "size_pct", "cause", "note", "basis", "asof"]
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    groups: dict = {}
    for r in rows:
        k = (r["check"], r["project"], r["what"])
        g = groups.setdefault(k, {"n": 0, "first": r["day"], "last": r["day"], "worst": 0.0, "cause": r["cause"]})
        g["n"] += 1
        g["first"], g["last"] = min(g["first"], r["day"]), max(g["last"], r["day"])
        g["worst"] = max(g["worst"], abs(r["size_pct"] or 0.0))
    print(f"{len(rows)} breach rows in {len(groups)} groups (basis {a.basis})")
    for (check, p, what), g in sorted(groups.items()):
        print(f"  [{check}] {p}: {what}: {g['n']} day(s) {g['first']}..{g['last']}, worst {g['worst']:.2f}% | {g['cause'][:110]}")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
