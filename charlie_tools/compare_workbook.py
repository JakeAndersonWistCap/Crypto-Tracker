"""compare_workbook.py: compare the second calculation with the workbook's stored values (weekend round, lane 1 b).

    python charlie_tools/compare_workbook.py <metrics.db> <folder holding both workbooks> [--asof YYYY-MM-DD]
        [--basis coingecko|fec5861] [--out recompute_compare.csv] [--tol 0.001]

It runs recompute.py on the store, reads the workbook's stored values (workbook_values.py) and writes one row per
project and headline: the workbook's value, the recomputed value, the gap, whether the recomputation is independent,
and a class. Any gap over 0.1% is listed. The class says where to look:
    match                    within the tolerance
    differs                  over the tolerance, both sides hold a number
    workbook only            the workbook holds a number and the recomputation could not form one
    recompute only           the recomputation holds a number and the workbook holds a code or a dash
    neither                  both hold no number
The causes are written by hand in docs/weekend_audit_prep.md from this file's output: this script never guesses one.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recompute as rc                                   # noqa: E402
from workbook_values import Workbooks, headline_values, is_number, find_files   # noqa: E402

COMPARED = [h for h in rc.HEADLINES]
KNOWN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "known_differences.json")


def gap(ours, theirs):
    if not is_number(ours) or not is_number(theirs):
        return None
    if ours == theirs:
        return 0.0
    base = max(abs(ours), abs(theirs))
    return (theirs - ours) / base if base else 0.0


def compare(db: str, folder: str, asof: str | None, basis: str, tol: float = 0.001) -> list[dict]:
    reader, audit = find_files(folder)
    wb = Workbooks(reader, audit, formulas=True)
    names = rc.project_names()
    book = headline_values(reader, audit, wb, names)
    res = rc.recompute(db, asof, basis, names)
    known = {}
    if os.path.exists(KNOWN):
        with open(KNOWN, encoding="utf-8") as fh:
            known = {(k["project"], k["headline"]): k for k in json.load(fh)["differences"]}
    rows = []
    for p in names:
        for h in COMPARED:
            ours = book[p].get(h, {}).get("value")
            mine = res["projects"][p][h]
            g = gap(ours, mine["value"])
            circ = book[p].get("circulating", {}).get("value")
            small = (h.startswith("float_") and is_number(ours) and is_number(mine["value"]) and is_number(circ)
                     and abs(ours - mine["value"]) <= 1e-6 * circ)       # under a millionth of circulating
            if is_number(ours) and is_number(mine["value"]):
                cls = "match" if abs(g) <= tol or small else "differs"
            elif ours is None and mine["value"] == 0 and h.startswith("float_"):
                cls = "match"                                # an empty component cell is a component of 0
            elif is_number(ours):
                cls = "workbook only"
            elif is_number(mine["value"]):
                cls = "recompute only"
            else:
                cls = "neither"
            k = known.get((p, h), {})
            rows.append({"project": p, "headline": h, "workbook_value": ours, "recomputed_value": mine["value"],
                         "gap_pct": None if g is None else round(100 * g, 4), "class": cls,
                         "independence": mine["independence"], "days": mine["days"],
                         "why_not_independent": mine["why"], "recompute_inputs": mine["inputs"],
                         "basis": basis, "asof": res["asof"],
                         "side": k.get("side", ""), "cause": k.get("cause", "")})
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("db")
    ap.add_argument("folder")
    ap.add_argument("--asof", default=None)
    ap.add_argument("--basis", default="fec5861", choices=("coingecko", "fec5861"))
    ap.add_argument("--out", default="recompute_compare.csv")
    ap.add_argument("--tol", type=float, default=0.001)
    a = ap.parse_args(argv)
    rows = compare(a.db, a.folder, a.asof, a.basis, a.tol)
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    counts = {}
    for r in rows:
        counts[r["class"]] = counts.get(r["class"], 0) + 1
    print(f"basis {a.basis}, as-of {rows[0]['asof']}: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    for r in rows:
        if r["class"] == "differs":
            print(f"  DIFFERS {r['project']:<13} {r['headline']:<26} workbook {r['workbook_value']!r:>24} "
                  f"recomputed {r['recomputed_value']!r:>24} gap {r['gap_pct']:+.3f}% [{r['independence']}]"
                  + (f" cause: {r['cause']}" if r["cause"] else ""))
    for r in rows:
        if r["class"] in ("workbook only", "recompute only"):
            print(f"  {r['class'].upper():<14} {r['project']:<13} {r['headline']:<26} workbook "
                  f"{str(r['workbook_value'])[:40]!r} recomputed {r['recomputed_value']!r} "
                  f"[{r['independence']}] {r['why_not_independent'][:90]}")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
