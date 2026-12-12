"""series_health.py: the health of every series behind a headline (weekend round, lane 1 f).

    python charlie_tools/series_health.py <metrics.db> [--asof YYYY-MM-DD] [--out series_health.csv]

It reads the stored rows only and imports no build code. For every stored series a headline rule reads, over the
90-day window, it lists:
    jump      a day-on-day move far outside the series' usual move.
              A stock: its change from the stored day before is more than 20% and more than 6 median absolute
              deviations from the series' median change.
              A daily flow: the day is more than 6 median absolute deviations from the series' median day and more
              than 5 times the median (or, for a series that is negative on no other day, below 0).
              A flow that is 0 on more than half its days is lumpy by nature: its days are not judged as jumps.
    flat run  7 or more stored days in a row with the same value (a stock, or a flow that is not 0).
    gap       a day with no row between the series' first and last stored day in the window, for a daily series.
              A row tagged [span=Nd] holds the N days ending on its date.
    stale     the last day held is older than the series' cadence allows (series_cadence.json, copied from config).
Each finding carries a cause where series_health_causes.json holds one. Any other finding reads "unexplained".
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import recompute as rc                                   # noqa: E402
import trace as tr                                       # noqa: E402

CADENCE = os.path.join(HERE, "series_cadence.json")
CAUSES = os.path.join(HERE, "series_health_causes.json")
STOCK_WORDS = ("supply", "balance", "holding", "locked", "held", "staked", "unvested", "market_cap", "fdv", "price",
               "liquid", "beacon", "share_pct", "stake", "ssf_holdings", "rate")


FLOW_WORDS = ("reward", "release", "outflow", "claims", "emissions", "bought", "issuance", "burn_tokens", "payments",
              "payouts", "mint_tokens", "paid_tokens", "buyback_tokens", "_usd")


def is_stock(metric: str) -> bool:
    if metric in ("market_cap_usd", "fdv_usd", "price_usd"):
        return True
    if any(w in metric for w in FLOW_WORDS):
        return False
    return any(w in metric for w in STOCK_WORDS)


def headline_series(names):
    out = {}
    for p in names:
        for k in ("circ", "total_supply", "float", "fees", "revenue", "holder_revenue", "holder_value", "outflows", None):
            for m in tr.rule_series(p, k)[0]:
                out[(p, m)] = True
        for m in ("market_cap_usd", "total_supply", "max_supply"):
            out[(p, m)] = True
    return sorted(out)


def due_day(cadence: str, asof: str) -> str | None:
    a = dt.date.fromisoformat(asof)
    if cadence.startswith("retired") or cadence == "event-driven":
        return None
    if cadence == "weekly":
        return (a - dt.timedelta(days=13)).isoformat()
    if cadence == "weekly read":
        return (a - dt.timedelta(days=7)).isoformat()
    if cadence == "monthly":
        return (a.replace(day=1) - dt.timedelta(days=1)).replace(day=1).isoformat()
    if cadence == "hand entry":
        return (a - dt.timedelta(days=120)).isoformat()
    if cadence.startswith("declared "):
        return (a - dt.timedelta(days=int(cadence.split()[1].rstrip("d")))).isoformat()
    return (a - dt.timedelta(days=1)).isoformat()


def ranges(days: list[str]) -> str:
    out, run = [], []
    for d in sorted(days):
        if run and rc.shift(run[-1], 1) == d:
            run.append(d)
            continue
        if run:
            out.append(run)
        run = [d]
    if run:
        out.append(run)
    return ", ".join(r[0] if len(r) == 1 else f"{r[0]}..{r[-1][5:]}" for r in out)


def run(db: str, asof: str | None) -> list[dict]:
    names = rc.project_names()
    rows = rc.Rows(db, names)
    asof = asof or rows.last_day(names)
    win = rc.window(asof)
    with open(CADENCE, encoding="utf-8") as fh:
        cad = json.load(fh)["series"]
    causes = []
    if os.path.exists(CAUSES):
        with open(CAUSES, encoding="utf-8") as fh:
            causes = json.load(fh)["causes"]
    out = []

    def add(p, m, kind, days, detail, n=None):
        cause = "unexplained"
        for c in causes:
            if c["kind"] == kind and c["project"] in (p, "*") and (c.get("series", "*") in (m, "*") or
                                                                    m.startswith(c.get("series", "\0").rstrip("*"))):
                if not c.get("days") or any(d in c["days"] for d in (days if isinstance(days, list) else [days])):
                    cause = c["cause"]
                    break
        out.append({"project": p, "series": m, "finding": kind, "days": ranges(days) if isinstance(days, list) else days,
                    "count": n if n is not None else (len(days) if isinstance(days, list) else 1), "detail": detail,
                    "cause": cause, "cadence": (cad.get(f"{p}|{m}") or {}).get("cadence", "daily"), "asof": asof})

    for p, m in headline_series(names):
        s = rows.s(p, m)
        if not s:
            continue
        cadence = (cad.get(f"{p}|{m}") or {}).get("cadence", "daily")
        held = [d for d in win if d in s]
        last = max(s)
        due = due_day(cadence, asof)
        if due is not None and last < due:
            add(p, m, "stale", last, f"last day held {last}; the {cadence} cadence asks for {due} or later")
        if len(held) < 2:
            continue
        vals = [s[d] for d in held]
        stock = is_stock(m)
        # gaps (daily series only)
        if cadence == "daily":
            span = rows.spans(p, m)
            covered = set()
            for d in held:
                for i in range(span.get(d, 1)):
                    covered.add(rc.shift(d, -i))
            missing = [d for d in rc.day_range(held[0], held[-1]) if d not in covered]
            if missing:
                add(p, m, "gap", missing, f"{len(missing)} day(s) with no row between {held[0]} and {held[-1]}")
        # flat runs
        run_days = [held[0]]
        for a, b in zip(held, held[1:]):
            if s[a] == s[b]:
                run_days.append(b)
                continue
            if len(run_days) >= 7 and (stock or s[run_days[0]] != 0):
                add(p, m, "flat run", f"{run_days[0]}..{run_days[-1][5:]}", f"{len(run_days)} stored days at {s[run_days[0]]:,.6g}",
                    len(run_days))
            run_days = [b]
        if len(run_days) >= 7 and (stock or s[run_days[0]] != 0):
            add(p, m, "flat run", f"{run_days[0]}..{run_days[-1][5:]}", f"{len(run_days)} stored days at {s[run_days[0]]:,.6g}",
                len(run_days))
        # jumps
        if len(held) < 15 or cadence != "daily":
            continue
        if stock:
            ch = [(b, s[b] / s[a] - 1) for a, b in zip(held, held[1:]) if s[a]]
            if len(ch) < 10:
                continue
            xs = [c for _d, c in ch]
            med = statistics.median(xs)
            mad = 1.4826 * statistics.median(abs(x - med) for x in xs)
            for d, c in ch:
                if abs(c) > 0.20 and abs(c - med) > 6 * mad:
                    add(p, m, "jump", d, f"{c:+.1%} on the day before's value ({s[d]:,.6g}); usual daily move {mad:.2%}")
        else:
            zeros = sum(1 for v in vals if v == 0)
            if zeros > len(vals) / 2:
                continue
            med = statistics.median(vals)
            mad = 1.4826 * statistics.median(abs(v - med) for v in vals)
            neg = sum(1 for v in vals if v < 0)
            for d in held:
                v = s[d]
                if mad > 0 and abs(v - med) > 6 * mad and (abs(v) > 5 * abs(med) or (v < 0 and neg <= 1)):
                    add(p, m, "jump", d, f"{v:,.6g} against a median day of {med:,.6g} (usual spread {mad:,.4g})")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("db")
    ap.add_argument("--asof", default=None)
    ap.add_argument("--out", default="series_health.csv")
    a = ap.parse_args(argv)
    rows = run(a.db, a.asof)
    cols = ["project", "series", "finding", "days", "count", "detail", "cause", "cadence", "asof"]
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    kinds = {}
    for r in rows:
        kinds.setdefault(r["finding"], [0, 0])
        kinds[r["finding"]][0] += 1
        kinds[r["finding"]][1] += r["cause"] == "unexplained"
    print(f"{len(rows)} findings: " + ", ".join(f"{k} {n} ({u} unexplained)" for k, (n, u) in sorted(kinds.items())))
    for r in rows:
        print(f"  {r['finding']:<8} {r['project']:<13} {r['series']:<40} {r['days'][:44]:<44} {r['detail'][:80]} | {r['cause'][:70]}")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
