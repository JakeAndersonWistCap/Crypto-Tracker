"""trace.py: the chain behind every Charlie-list headline (weekend round, lane 1 a).

    python charlie_tools/trace.py <metrics.db> <folder holding both workbooks> [--asof YYYY-MM-DD]
        [--out docs/accuracy_trace.csv]

For each project and headline it writes the reader cell, the audit cell behind it, the audit cell's formula as stored
(shortened so it can be read), the audit Data rows the formula reads, and under each Data row the stored series it
is formed from: the series' source strings, first and last day held, and how many of the 90 days hold a row.
It is documentation, not a check. It imports no build code.

The stored series behind a derived Data row come from two places: the names inside the Data row's own source string
that are stored series of the project, and the stored series the rule in recompute.py reads for that headline.
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recompute as rc                                   # noqa: E402
from workbook_values import Workbooks, CELLS, READER, AUDIT, find_files   # noqa: E402

# headline -> (the reader cell, the audit cell that holds the formula, the recompute rule it maps to)
CHAIN = {
    "price": ("price", "price_cell", None),
    "market_cap": ("market_cap", "market_cap_cell", "circ"),
    "fdv": ("fdv", "fdv_cell", "total_supply"),
    "circulating": (None, "circulating", "circ"),
    "total_supply": (None, "total_supply", "total_supply"),
    "free_float": (None, "free_float", "float"),
    "free_float_market_cap": ("ff_cap_over_holder_revenue", "free_float", "float"),
    "float_staked_locked": (None, "float_staked_locked", "float"),
    "float_issuer_treasury": (None, "float_issuer_treasury", "float"),
    "float_held_buybacks": (None, "float_held_buybacks", "float"),
    "fees_90d": ("fees_90d", "s13_fees_cell", "fees"),
    "fees_annualised": ("fees_90d", "s13_fees_cell", "fees"),
    "revenue_90d": ("revenue_90d", "s13_revenue_cell", "revenue"),
    "revenue_annualised": ("revenue_annualised", "s13_revenue_cell", "revenue"),
    "holder_revenue_90d": ("holder_revenue_90d", "s13_holder_revenue_cell", "holder_revenue"),
    "holder_revenue_annualised": ("holder_revenue_annualised", "s13_holder_revenue_cell", "holder_revenue"),
    "fdv_over_revenue": ("fdv_over_revenue", "s13_revenue_cell", "revenue"),
    "holder_value_yield": ("holder_value_yield", "holder_value_yield_cell", "holder_value"),
    "dilution_pct_market_cap": ("dilution_pct_market_cap", "dilution_cell", "outflows"),
    "net_holder_yield": ("net_holder_yield", "net_holder_yield_cell", "outflows"),
    "outflow_a_usd_year": (None, "outflow_a_usd_year", "outflows:a"),
    "outflow_b_usd_year": (None, "outflow_b_usd_year", "outflows:b"),
    "outflow_c_usd_year": (None, "outflow_c_usd_year", "outflows:c"),
    "outflow_d_usd_year": (None, "outflow_d_usd_year", "outflows:d"),
    "outflow_e_usd_year": (None, "outflow_e_usd_year", "outflows:e"),
    "outflow_f_usd_year": (None, "outflow_f_usd_year", "outflows:f"),
}
CELLS.setdefault("dilution_cell", (AUDIT, "CP Comparability", "DILUTION, % OF MARKET CAP"))
CELLS.setdefault("net_holder_yield_cell", (AUDIT, "CP Comparability", "NET HOLDER YIELD"))

DATA_COLS = {"J": "now", "L": "q0", "X": "q0_days", "W": "note", "K": "prior30", "AF": "now_days", "AG": "prior30_days"}
IDX_RE = re.compile(r"INDEX\(Data!\$([A-Z]+)\$2:\$[A-Z]+\$\d+,MATCH\((?:\$A\d+&)?\"\|?([^\"]+)\",Data!\$A\$2:\$A\$\d+,0\)\)")
NAME_RE = re.compile(r"[a-z][a-z0-9_]{3,}")


def short_formula(fm, limit: int = 360) -> str:
    """The audit formula with each Data lookup written as Data.<column>[metric] and the two constants as numbers."""
    if not isinstance(fm, str):
        return "" if fm is None else str(fm)[:limit]
    if not fm.startswith("="):
        return "(text, no formula) " + fm[:limit]
    s = IDX_RE.sub(lambda m: f"Data.{DATA_COLS.get(m.group(1), m.group(1))}[{m.group(2)}]", fm)
    s = s.replace("'Config & Sources'!$B$5", "365").replace("'Config & Sources'!$B$3", "90")
    s = re.sub(r'"(BLOCKED|n/a)[^"]*"', lambda m: f'"{m.group(1)} ..."', s)
    return s if len(s) <= limit else s[:limit] + f" ... ({len(s)} characters)"


def leaves(e) -> list[str]:
    """The stored series an expression reads."""
    if e is None:
        return []
    if isinstance(e, str):
        return [e]
    out = []
    for x in e[1:]:
        if isinstance(x, (str, tuple)):
            for name in leaves(x):
                if name not in out and NAME_RE.fullmatch(name):
                    out.append(name)
    return out


def rule_series(project: str, key) -> tuple[list[str], str, str]:
    """(the stored series the recompute rule reads, the rule's source line, its independence)."""
    rule = rc.RULES[project]
    if key is None:
        return ["price_usd"], "the stored daily price", "independent"
    if key == "circ":
        spec = rule["circ_fec5861"]
        own = spec.get("own") or (spec.get("own_until") or (None, None))[1]
        return ["circulating_supply"] + leaves(own), spec["src"], spec.get("indep", "independent")
    if key == "float":
        fl = rule["float"]
        names = ["circulating_supply"]
        for part in ("lock", "lock_alt", "lock_less", "issuer", "held", "held_less", "outside_cap"):
            for m, _sg in fl.get(part, ()):
                names += [n for n in leaves(m) if n not in names]
        names += [n for n in leaves(fl.get("own_view")) if n not in names]
        return names, fl["src"], fl.get("indep", "independent")
    if key == "outflows":
        names, srcs, ind = [], [], "independent"
        for cat, r in rule["outflows"].items():
            names += [n for n in leaves(r["e"]) if n not in names]
            srcs.append(r["src"])
            ind = r["indep"] if r["indep"] != "independent" else ind
        return names + ["price_usd"], " | ".join(srcs), ind
    if key.startswith("outflows:"):
        r = rule["outflows"].get(key.split(":")[1])
        if r is None:
            return [], "no leg declared", "no leg declared"
        return leaves(r["e"]) + ["price_usd"], r["src"], r["indep"]
    r = rule.get(key)
    if r is None:
        return [], "no series is held", "not recomputed"
    return leaves(r["e"]), r["src"], r["indep"]


def trace(db: str, folder: str, asof: str | None) -> list[dict]:
    reader, audit = find_files(folder)
    wb = Workbooks(reader, audit, formulas=True)
    names = rc.project_names()
    rows = rc.Rows(db, names)
    asof = asof or rows.last_day(names)
    win = rc.window(asof)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    stored = {}
    for p, m in con.execute("SELECT DISTINCT project, metric FROM metrics"):
        stored.setdefault(p, set()).add(m)
    con.close()

    def series_row(p, m):
        raw = rows.raw(p, m)
        if not raw:
            return None
        days = sorted(raw)
        inwin = [d for d in win if d in raw and raw[d][0] is not None]
        srcs = []
        for d in (inwin or days[-1:]):
            s = raw[d][1].split("[")[0][:80]
            if s not in srcs:
                srcs.append(s)
        return {"series": m, "series_source": " ; ".join(srcs[:4]), "first_day_held": days[0], "last_day_held": days[-1],
                "days_of_90": len(inwin)}

    out = []
    for p in names:
        for h, (reader_h, audit_h, key) in CHAIN.items():
            rcell = ""
            if reader_h:
                f, tab, start = CELLS[reader_h]
                _v, (f, tab, head) = wb.cell(p, reader_h)
                rcell = f"{tab} / {head}"
            av, (af, atab, ahead) = wb.cell(p, audit_h)
            fm = wb.formula(p, audit_h)
            keys = wb.data_keys(p, audit_h)
            names_rule, rule_src, indep = rule_series(p, key)
            base = {"project": p, "headline": h, "reader_cell": rcell, "audit_cell": f"{atab} / {ahead[:90]}",
                    "audit_value": av if not isinstance(av, str) else av[:120], "audit_formula": short_formula(fm),
                    "recompute_rule_source": rule_src, "recompute_independence": indep}
            seen = set()
            if not keys and not names_rule:
                out.append({**base, "data_row": "", "data_row_source": "", "data_row_first": "", "data_row_last": "",
                            "data_row_days_of_90": "", "series": "", "series_source": "", "first_day_held": "",
                            "last_day_held": "", "days_of_90": "", "series_kind": "no series: the cell holds text"})
                continue
            for k in keys or [""]:
                d = wb.data_row(p, k) if k else None
                drow = {"data_row": k, "data_row_source": str((d or {}).get("Source (of latest point)") or "")[:200],
                        "data_row_first": str((d or {}).get("First date held") or "")[:10],
                        "data_row_last": str((d or {}).get("Latest date") or "")[:10],
                        "data_row_days_of_90": (d or {}).get("Q0: days of the 90 the series existed for")}
                cands = []
                if k and k in stored.get(p, ()):
                    cands.append((k, "stored under the same name; the build's view replaces or extends it"
                                  if drow["data_row_source"].startswith("derived:") else
                                  "stored under the Data row's own name"))
                for n in NAME_RE.findall(drow["data_row_source"]):
                    if n in stored.get(p, ()) and n != k:
                        cands.append((n, "named in the Data row's source"))
                if not k or k == keys[0]:
                    for n in names_rule:
                        cands.append((n, "read by the recompute rule"))
                wrote = False
                for n, kind in cands:
                    if (k, n) in seen:
                        continue
                    seen.add((k, n))
                    sr = series_row(p, n)
                    if sr is None:
                        continue
                    out.append({**base, **drow, **sr, "series_kind": kind})
                    wrote = True
                if not wrote:
                    out.append({**base, **drow, "series": "", "series_source": "", "first_day_held": "",
                                "last_day_held": "", "days_of_90": "",
                                "series_kind": "a view formed at build time; no stored series is named"})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("db")
    ap.add_argument("folder")
    ap.add_argument("--asof", default=None)
    ap.add_argument("--out", default=os.path.join(rc.HERE, "..", "docs", "accuracy_trace.csv"))
    a = ap.parse_args(argv)
    rows = trace(a.db, a.folder, a.asof)
    cols = ["project", "headline", "reader_cell", "audit_cell", "audit_value", "audit_formula", "data_row",
            "data_row_source", "data_row_first", "data_row_last", "data_row_days_of_90", "series", "series_source",
            "first_day_held", "last_day_held", "days_of_90", "series_kind", "recompute_rule_source",
            "recompute_independence"]
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {a.out}: {len(rows)} rows, {len({(r['project'], r['headline']) for r in rows})} project-headlines, "
          f"{len({(r['project'], r['series']) for r in rows if r['series']})} stored series")
    return 0


if __name__ == "__main__":
    sys.exit(main())
