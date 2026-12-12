"""accuracy_audit.py: assemble docs/accuracy_audit.csv from the pieces of the accuracy audit (weekend round, lane 1 g).

    python charlie_tools/accuracy_audit.py <metrics.db> <folder holding both workbooks> [--asof YYYY-MM-DD]
        [--basis coingecko|fec5861] [--outside charlie_tools/outside_sources.json] [--out docs/accuracy_audit.csv]

One row per project and headline: our value (the workbook's stored cell), the recomputed value (recompute.py), the
outside source and its value (outside_sources.json), the gap, the days covered, a verdict and the reason.

The verdicts:
    two sources agree   an outside source that is not the headline's input is within the tolerance, and the
                        recomputation does not contradict the cell
    one source only     no outside source exists; the recomputation reproduces the cell from the stored rows
    unverified          the cell holds no number, or nothing outside the build could check it, or the outside source
                        is beyond the tolerance and no cause is written down
    wrong               a difference whose written cause is a bug in the build or a breach of the reader's own
                        definition (known_differences.json, side "build")
The tolerances: 5% for price, market cap and FDV against a read of another hour; 2% for supply figures; 10% for
fees, revenue and holder revenue against another provider's definition. A gap beyond the tolerance with a written
cause on the "definition" side keeps "two sources agree" only if the cause says the two measure the same thing.
The script never invents a cause: causes come from known_differences.json, written by hand.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import recompute as rc                                   # noqa: E402
import trace as tr                                       # noqa: E402
import compare_workbook as cw                            # noqa: E402
from workbook_values import is_number                    # noqa: E402

HEADLINES = ["price", "market_cap", "fdv", "free_float_market_cap", "fees_annualised", "revenue_annualised",
             "holder_revenue_annualised", "fdv_over_revenue", "holder_value_yield", "dilution_pct_market_cap",
             "net_holder_yield", "fees_90d", "revenue_90d", "holder_revenue_90d", "circulating", "total_supply",
             "free_float", "outflow_a_usd_year", "outflow_b_usd_year", "outflow_c_usd_year", "outflow_d_usd_year",
             "outflow_e_usd_year", "outflow_f_usd_year"]
TOL = {"price": 0.05, "market_cap": 0.05, "fdv": 0.05, "circulating": 0.02, "total_supply": 0.02}
LINE_TOL = 0.10
RULE_KEY = {"fees": "fees", "revenue": "revenue", "holder_revenue": "holder_revenue"}


def family_of(rows: rc.Rows, project: str, metric: str, asof: str) -> str:
    raw = rows.raw(project, metric)
    days = [d for d in raw if d <= asof]
    return tr.NAME_RE.match(raw[max(days)][1] or "").group(0) if days and tr.NAME_RE.match(raw[max(days)][1] or "") else ""


def input_families(rows: rc.Rows, project: str, headline: str, basis: str, asof: str) -> set:
    """The source families the headline's own inputs are stored from."""
    rule = rc.RULES[project]
    fams = set()
    if headline in ("price", "market_cap", "fdv", "free_float_market_cap"):
        fams.add(family_of(rows, project, "price_usd", asof))
    if headline in ("market_cap", "circulating", "free_float", "free_float_market_cap"):
        if basis == "coingecko" or not (rule["circ_fec5861"].get("own") or rule["circ_fec5861"].get("own_until")
                                        or rule["circ_fec5861"].get("indep") == "not recomputed"):
            fams.add("coingecko")
        else:
            for m in tr.rule_series(project, "circ")[0][1:]:
                fams.add(family_of(rows, project, m, asof))
    if headline in ("fdv", "total_supply"):
        for m in tr.leaves(rule["total_supply"]["e"]):
            fams.add(family_of(rows, project, m, asof))
    for line in RULE_KEY:
        if headline.startswith(line + "_") or (headline == "fdv_over_revenue" and line == "revenue"):
            for m in tr.rule_series(project, line)[0]:
                fams.add(family_of(rows, project, m, asof))
    return {f for f in fams if f}


def independent(cand: dict, fams: set, rule_leaves: list[str], own_basis: bool = False) -> bool:
    fam = cand["family"]
    if fam == "own_view":
        return not own_basis                 # our own figure checks CoinGecko's, never itself
    if fam.startswith("stored:"):
        return not any(leaf in fam for leaf in rule_leaves)
    if fam == "defillama_coins:coingecko-keyed":
        return "coingecko" not in fams
    base = fam.split(" x ")[0].split(":")[0]
    if base == "defillama_coins":
        return True
    return base not in fams


def assemble(db: str, folder: str, asof: str | None, basis: str, outside_path: str) -> list[dict]:
    comp = {(r["project"], r["headline"]): r for r in cw.compare(db, folder, asof, basis)}
    names = rc.project_names()
    rows = rc.Rows(db, names)
    asof = asof or rows.last_day(names)
    with open(outside_path, encoding="utf-8") as fh:
        outside = json.load(fh)
    known = {}
    if os.path.exists(cw.KNOWN):
        with open(cw.KNOWN, encoding="utf-8") as fh:
            for k in json.load(fh)["differences"]:
                known[(k["project"], k["headline"])] = k
    out = []
    for p in names:
        fdv_out = rev_out = None
        staged = {}
        for h in HEADLINES:
            c = comp[(p, h)]
            ours, mine = c["workbook_value"], c["recomputed_value"]
            fams = input_families(rows, p, h, basis, asof)
            line = next((l for l in RULE_KEY if h.startswith(l + "_")), None)
            leaves = tr.rule_series(p, line)[0] if line else []
            cands = [x for x in (outside["projects"].get(p, {}).get(h) or []) if x.get("value") is not None]
            # price and FDV: an independent provider before CoinGecko's own. Supply: CoinGecko's first, where it is
            # not the input
            cands.sort(key=lambda x: (x["family"] == "coingecko") == (h not in ("circulating", "total_supply")))
            own_basis = basis == "fec5861" and "coingecko" not in fams
            pick = next((x for x in cands if independent(x, fams, leaves, own_basis)), None)
            same = next((x for x in cands if not independent(x, fams, leaves, own_basis)), None)
            if h == "fdv_over_revenue":
                f = staged.get("fdv", {}).get("_pick")
                r = staged.get("revenue_annualised", {}).get("_pick")
                if f and r and r["value"]:
                    pick = {"source": f"{f['source']} / {r['source']}", "family": "derived", "value": f["value"] / r["value"],
                            "date": r["date"], "how": "outside FDV / outside revenue (annualised)"}
            k = known.get((p, h), {})
            context = None
            if pick is not None and k.get("comparable") is False:
                context, pick = pick, None           # it measures something else: shown in the reason, not used as a check
            gap = None
            if pick is not None and is_number(ours) and pick["value"]:
                gap = (ours - pick["value"]) / abs(pick["value"])
            tol = TOL.get(h, LINE_TOL)
            parts = []
            # the recomputation's word
            if c["class"] == "match":
                parts.append(f"recomputed from stored rows: matches ({c['independence']})")
            elif c["class"] == "differs":
                parts.append(f"recomputed from stored rows: differs by {c['gap_pct']:+.2f}% ({c['independence']})")
            elif c["class"] == "workbook only":
                parts.append("not recomputed: " + (c["why_not_independent"] or "no rule")[:160])
            elif c["class"] == "recompute only":
                parts.append(f"the cell holds no number ({str(ours)[:40]}); the stored rows give {mine:.6g}")
            else:
                parts.append("the cell holds no number" + (f" ({str(ours)[:60]})" if ours not in (None, "") else ""))
            if pick is not None and gap is not None:
                parts.append(f"outside source gap {100 * gap:+.1f}% (tolerance {100 * tol:.0f}%)")
            elif context is not None:
                parts.append(f"an outside figure exists but measures something else ({context['source'][:60]}: {context['value']:.6g})")
            elif pick is None and same is not None:
                parts.append(f"the only outside figure on file is from the headline's own input ({same['source'][:50]}); it is not used as a check")
            elif pick is None:
                parts.append("no outside source publishes this figure")
            if k.get("cause"):
                parts.append(f"cause ({k.get('side', '')}): {k['cause']}")
            # the verdict
            if k.get("side") == "build":
                verdict = "wrong"
            elif not is_number(ours):
                verdict = "unverified"
            elif pick is not None and gap is not None:
                if abs(gap) <= tol and c["class"] != "differs":
                    verdict = "two sources agree"
                elif abs(gap) <= tol and c["class"] == "differs" and k.get("side") in ("recompute", "rule", "definition"):
                    verdict = "two sources agree"
                elif abs(gap) > tol and k.get("side") == "definition" and k.get("agrees"):
                    verdict = "two sources agree"
                else:
                    verdict = "unverified"
            elif c["class"] == "match":
                verdict = "one source only"
            elif c["class"] == "differs" and k.get("side") in ("recompute", "rule"):
                verdict = "one source only"
            else:
                verdict = "unverified"
            row = {"project": p, "headline": h, "our_value": ours, "recomputed_value": mine,
                   "recompute_gap_pct": c["gap_pct"], "recompute_independence": c["independence"],
                   "outside_source": pick["source"] if pick else "", "outside_value": pick["value"] if pick else "",
                   "outside_date": pick["date"] if pick else "", "gap_pct": "" if gap is None else round(100 * gap, 2),
                   "days_covered": c["days"] if c["days"] is not None else "", "verdict": verdict,
                   "reason": "; ".join(parts), "input_sources": " + ".join(sorted(fams)), "basis": basis, "asof": asof,
                   "_pick": pick}
            staged[h] = row
            out.append(row)
    for r in out:
        r.pop("_pick", None)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("db")
    ap.add_argument("folder")
    ap.add_argument("--asof", default=None)
    ap.add_argument("--basis", default="fec5861", choices=("coingecko", "fec5861"))
    ap.add_argument("--outside", default=os.path.join(HERE, "outside_sources.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "..", "docs", "accuracy_audit.csv"))
    a = ap.parse_args(argv)
    rows = assemble(a.db, a.folder, a.asof, a.basis, a.outside)
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    counts = {}
    for r in rows:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    print(f"{len(rows)} rows (basis {a.basis}): " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    for r in rows:
        if r["verdict"] == "wrong":
            print(f"  WRONG {r['project']:<13} {r['headline']:<26} ours {r['our_value']!s:.22} | {r['reason'][:150]}")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
