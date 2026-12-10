#!/usr/bin/env python3
"""coingecko_reread.py: re-read CoinGecko's history for the bad stored days of January to March 2026 and overwrite them.

R45g lane CG (Jake 2026-12-10, item 1): "Bad CoinGecko history, January to March 2026: yes, re-read and overwrite."
R45i lane CG2 (Jake 2026-12-10, sixth message, item 1): "also judge the six projects with no stored DefiLlama price
(Aethir, Ether.fi, Fluid, Morpho, Uniswap, World Mobile, plus any others with bad days), by comparing the stored
CoinGecko price with the fresh re-read. Same window, more than 2%, at least 10 days. [...] I review D1 before anything
is written." docs/r45g_lane_cg.md and docs/r45i_lane_cg2.md have the rules and their counts.

TWO RULES PICK THE BAD DAYS. Both use the window 2026-01-01..2026-03-31 (SELECT_WINDOW), more than 2% (SELECT_TOL) and
at least 10 such days per project (MIN_DAYS), and both leave out Pendle's three timestamp days 2026-01-19, 2026-02-23 and
2026-02-28 by name (EXCLUDED).
  * the stored-DefiLlama rule (R45g): the stored CoinGecko price_usd (source "coingecko") is more than 2% from the
    stored price_usd_llama of the same day. It needs no CoinGecko read (select_bad_days).
  * the re-read rule (R45i): for every frozen project and every project the first rule picks, the stored CoinGecko
    price_usd is more than 2% from CoinGecko's fresh market_chart re-read of the same day.
The days written are the union of the two.

WHAT IT DOES
    python coingecko_reread.py --wait 60        THE DRY RUN (D1): re-reads the window, applies both rules, prints per
                                                project the days, first and last day, worst gap and the rule(s) that
                                                picked them, and writes the plan to logs/coingecko_reread_<stamp>_plan.json.
                                                It writes nothing to the store.
    python coingecko_reread.py --write --wait 60 [--plan logs/coingecko_reread_<stamp>_plan.json]
                                                THE WRITE (W1): writes exactly the plan's rows and nothing else. It
                                                refuses when there is no plan file, when the plan is not the newest
                                                dry run's, when the plan is incomplete or was made on another store,
                                                when a planned row's stored value changed since the dry run, or when a
                                                re-read now disagrees with a planned new value. Then export, overwrite,
                                                read back.
    python coingecko_reread.py --restore logs/coingecko_reread_<stamp>_export.csv --wait 60
                                                write the exported rows back as they were
  * It takes the store lock first (storelock.hold, then runlock.RunLock, as archive_backfill.py does), in every mode.
    A live holder prints one STORE LOCKED line and exits 76; --wait N waits up to N minutes first.
  * The re-read is CoinGecko's market_chart through fetch.coingecko.CoinGecko.market_chart, the one history read the
    daily run and the catch-up use, with COINGECKO_API_KEY from .env and the adapter's own pacing. One call per
    project and listing. It runs only on Jake's laptop: CoinGecko is never called from a build container.
  * Only three series are overwritten: price_usd and market_cap_usd (source "coingecko") and circulating_supply_implied
    (source "coingecko:mcap/price", market cap / price, formed by market_chart itself). A day is written only when the
    re-read serves all three. A day the re-read does not serve keeps its stored rows and is listed: never a value
    carried from another day, never a deletion.
  * A day older than CoinGecko's 365-day limit (fetch.coingecko.FREE_MAX_DAYS) is refused, not written.
  * A row whose re-read equals the stored value is left as it is (no new fetched_at).
  * --write, before any write: every row it will overwrite goes to logs/coingecko_reread_<stamp>_export.csv
    (project, metric, date, value, source, tier, fetched_at). After the write it reads every row back, prints before and
    after, and writes logs/coingecko_reread_<stamp>_overwritten.json (every overwritten row, old and new) for the
    follow-up lane's append fixture (fixtures/r45g_cg_reread.json, config R45g block).
DEADLINE: CoinGecko's free tier serves 365 days. 2026-01-10 leaves it on 2027-01-10. Run before then.
"""
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

SELECT_WINDOW = ("2026-01-01", "2026-03-31")
SELECT_TOL = 0.02
MIN_DAYS = 10
EXCLUDED = {("Pendle", "2026-01-19"), ("Pendle", "2026-02-23"), ("Pendle", "2026-02-28")}
EXCLUDED_WHY = "a timestamp difference between the two sources, not a CoinGecko error (docs/r45f_lane_seam.md 1.3)"
DEADLINE = ("DEADLINE: CoinGecko's free tier serves 365 days of history. 2026-01-10 leaves it on 2027-01-10. "
            "Run the write before then.")
SERIES = {"price_usd": "coingecko", "market_cap_usd": "coingecko", "circulating_supply_implied": "coingecko:mcap/price"}
EXPORT_COLS = ("project", "metric", "date", "value", "source", "tier", "fetched_at")
SAME_REL = 1e-12


def _utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


RULE_LLAMA = "stored-DefiLlama"
RULE_REREAD = "re-read"
AGREE_REL = 1e-6     # W1: a re-read now "disagrees" with the plan when it differs by more than one part in a million
PLAN_GLOB = "coingecko_reread_*_plan.json"
EXIT_REFUSED = 3


def _qualify(project: str, over: list, rule: str) -> tuple[list, list]:
    """Apply MIN_DAYS and EXCLUDED to one project's days over the tolerance [(day, gap)]: ([(day, gap) picked],
    [(day, gap, why) not picked])."""
    if len(over) < MIN_DAYS:
        return [], [(d, g, f"{rule} rule: fewer than {MIN_DAYS} such days in the window: not a sustained error")
                    for d, g in over]
    keep = [(d, g) for d, g in over if (project, d) not in EXCLUDED]
    excl = [(d, g, f"{rule} rule: excluded by name: " + EXCLUDED_WHY) for d, g in over if (project, d) in EXCLUDED]
    return keep, excl


def select_bad_days(conn: sqlite3.Connection) -> tuple[dict, dict, list]:
    """THE STORED-DEFILLAMA RULE, from stored rows only. ({project: [bad days]}, {project: [(day, gap, why) of days
    over the tolerance that do not qualify]}, [projects with stored CoinGecko prices in the window and no stored
    DefiLlama price there])."""
    lo, hi = SELECT_WINDOW
    rows = conn.execute(
        "SELECT p.project, p.date, p.value, l.value FROM metrics p "
        "JOIN metrics l ON l.project = p.project AND l.date = p.date AND l.metric = 'price_usd_llama' "
        "WHERE p.metric = 'price_usd' AND p.source = 'coingecko' AND p.date BETWEEN ? AND ? "
        "ORDER BY p.project, p.date", (lo, hi)).fetchall()
    over = defaultdict(list)
    for project, day, cg, llama in rows:
        if cg is None or llama is None or llama == 0:
            continue
        gap = cg / llama - 1
        if abs(gap) > SELECT_TOL:
            over[project].append((str(day)[:10], gap))
    bad, not_bad = {}, {}
    for project, days in over.items():
        keep, other = _qualify(project, days, RULE_LLAMA)
        if keep:
            bad[project] = [d for d, _g in keep]
        if other:
            not_bad[project] = other
    with_cg = {r[0] for r in conn.execute(
        "SELECT DISTINCT project FROM metrics WHERE metric = 'price_usd' AND source = 'coingecko' "
        "AND date BETWEEN ? AND ?", (lo, hi))}
    with_llama = {r[0] for r in conn.execute(
        "SELECT DISTINCT project FROM metrics WHERE metric = 'price_usd_llama' AND date BETWEEN ? AND ?", (lo, hi))}
    return bad, not_bad, sorted(with_cg - with_llama)


def window_days() -> list[str]:
    return [t.date().isoformat() for t in pd.date_range(SELECT_WINDOW[0], SELECT_WINDOW[1], freq="D")]


def stored_prices(conn, project: str) -> dict:
    """{day: stored CoinGecko price_usd} in the window."""
    return {str(d)[:10]: v for d, v in conn.execute(
        "SELECT date, value FROM metrics WHERE project = ? AND metric = 'price_usd' AND source = 'coingecko' "
        "AND date BETWEEN ? AND ?", (project, *SELECT_WINDOW)) if v is not None}


def stored_rows(conn: sqlite3.Connection, project: str, days: list[str]) -> dict:
    """{(metric, day): row dict} of the three series on those days, at their CoinGecko source only."""
    out = {}
    if not days:
        return out
    q = ",".join("?" * len(days))
    for metric, source in SERIES.items():
        for r in conn.execute(f"SELECT project, metric, date, value, source, tier, fetched_at FROM metrics "
                              f"WHERE project = ? AND metric = ? AND source = ? AND date IN ({q})",
                              (project, metric, source, *days)):
            out[(metric, str(r[2])[:10])] = dict(zip(EXPORT_COLS, r))
    return out


def coingecko_id_on(project: str, day: str) -> str | None:
    """The CoinGecko listing the project's price was read from on that day: config coingecko_id, or, before a declared
    coingecko_id_handover (Aerodrome: `aerodrome-finance` before 2026-10-22, `aero` after), the listing it hands over
    from. The stored rows of the bad days were read from that listing, so they are re-read from it."""
    import config
    p = config.PROJECT_BY_NAME.get(project) or {}
    h = p.get("coingecko_id_handover") or {}
    if h.get("from") and h.get("at") and day < str(h["at"])[:10]:
        return h["from"]
    return p.get("coingecko_id")


def reread(api, project: str, cid: str, days: list[str], now: pd.Timestamp) -> dict:
    """{(metric, day): value} served by market_chart for those days (only those days)."""
    from fetch.coingecko import FREE_MAX_DAYS
    first = pd.Timestamp(min(days))
    span = min(FREE_MAX_DAYS, (now - first).days + 1)
    want = set(days)
    got = {}
    for _what, f in api.market_chart(cid, project, span):
        for r in f.itertuples(index=False):
            d = str(pd.Timestamp(r.date).date())
            if d in want and r.metric in SERIES and r.value is not None and not pd.isna(r.value):
                got[(r.metric, d)] = float(r.value)
    return got


def reread_days(api, project: str, days: list[str], now: pd.Timestamp, say=print, verb="for") -> tuple[dict, list]:
    """Re-read those days, one market_chart call per listing. ({(metric, day): value}, [failure lines])."""
    by_cid = defaultdict(list)
    for d in days:
        by_cid[coingecko_id_on(project, d)].append(d)
    new, failed = {}, []
    if None in by_cid:
        say(f"  {project}: no coingecko_id in config for {len(by_cid.pop(None))} day(s); nothing read for them")
    for cid, cdays in sorted(by_cid.items()):
        say(f"  {project}: market_chart of {cid} {verb} {len(cdays)} day(s) {cdays[0]}..{cdays[-1]}")
        try:
            new.update(reread(api, project, cid, cdays, now))
        except Exception as e:  # noqa: BLE001 - a failed read leaves those days as stored (listed: not served)
            from fetch.base import redact
            msg = (f"  {project}: the market_chart read of {cid} failed ({redact(str(e))[:200]}); its days stay "
                   f"as stored")
            say(msg)
            failed.append(msg.strip())
    return new, failed


def _same(a, b, rel=SAME_REL) -> bool:
    if a is None or b is None:
        return False
    return abs(a - b) <= rel * max(abs(a), abs(b))


def _worst(gaps: list):
    return max(gaps, key=lambda x: abs(x[1])) if gaps else None


def plan(conn, api, now: pd.Timestamp, only: set | None = None, say=print) -> dict:
    """THE DRY RUN: re-read the window for every frozen project (and every project the stored-DefiLlama rule picks),
    apply both rules, and say what would change. Returns {"writes": [...], "summary": {...}, "failed": [...]}."""
    import config
    from fetch.coingecko import FREE_MAX_DAYS
    bad_a, not_a, uncovered = select_bad_days(conn)
    say(f"RULE 1 ({RULE_LLAMA}): stored CoinGecko price_usd more than {SELECT_TOL:.0%} from stored price_usd_llama on "
        f"the same day, {SELECT_WINDOW[0]}..{SELECT_WINDOW[1]}, at least {MIN_DAYS} such days per project")
    say(f"RULE 2 ({RULE_REREAD}): stored CoinGecko price_usd more than {SELECT_TOL:.0%} from CoinGecko's fresh "
        f"market_chart re-read of the same day, same window, at least {MIN_DAYS} such days per project")
    say("BOTH: Pendle's three timestamp days 2026-01-19, 2026-02-23 and 2026-02-28 excluded by name; the days written "
        "are the union of the two rules")
    projects = sorted(set(config.FROZEN_PROJECTS) | set(bad_a))
    if only:
        projects = [p for p in projects if p in only]
    wdays = window_days()
    writes, summary, failed = [], {}, []
    for project in projects:
        for d, g, why in not_a.get(project, ()):
            say(f"  not selected: {project} {d} ({g:+.2%} from DefiLlama): {why}")
        if project in uncovered:
            say(f"  {project}: no stored DefiLlama price in the window; only the {RULE_REREAD} rule can pick its days")
        servable = [d for d in wdays if (now - pd.Timestamp(d)).days < FREE_MAX_DAYS]
        if servable:
            new, fail = reread_days(api, project, servable, now, say=say, verb="for the window,")
        else:
            new, fail = {}, []
        failed.extend(fail)
        px = stored_prices(conn, project)
        over_b = []
        for d in wdays:
            s, r = px.get(d), new.get(("price_usd", d))
            if s is None or r is None or r == 0:
                continue
            g = s / r - 1
            if abs(g) > SELECT_TOL:
                over_b.append((d, g))
        picked_b, not_b = _qualify(project, over_b, RULE_REREAD)
        for d, g, why in not_b:
            say(f"  not selected: {project} {d} ({g:+.2%} from the re-read): {why}")
        a_days = set(bad_a.get(project, ()))
        b_days = {d for d, _g in picked_b}
        union = sorted(a_days | b_days)
        rules_of = {d: [r for r, inside in ((RULE_LLAMA, d in a_days), (RULE_REREAD, d in b_days)) if inside]
                    for d in union}
        reread_gaps = [(d, px[d] / new[("price_usd", d)] - 1) for d in union
                       if d in px and new.get(("price_usd", d))]
        llama = {str(d)[:10]: v for d, v in conn.execute(
            "SELECT date, value FROM metrics WHERE project = ? AND metric = 'price_usd_llama' AND date BETWEEN ? AND ?",
            (project, *SELECT_WINDOW)) if v}
        llama_gaps = [(d, px[d] / llama[d] - 1) for d in union if d in px and d in llama]
        s = summary[project] = {
            "selected": len(union), "first": union[0] if union else None, "last": union[-1] if union else None,
            "by_llama": len(a_days), "by_reread": len(b_days), "by_both": len(a_days & b_days),
            "reread_over": len(over_b), "llama_judged": project not in uncovered,
            "worst_reread": _worst(reread_gaps), "worst_llama": _worst(llama_gaps),
            "refused_365": 0, "not_served": 0, "unchanged_days": 0, "days_written": 0, "rows_written": 0,
            "still_off": 0, "read_failed": bool(fail)}
        if not union:
            continue
        for d in union:
            if d not in servable:
                s["refused_365"] += 1
                say(f"  REFUSED {project} {d}: older than CoinGecko's {FREE_MAX_DAYS}-day limit; not written")
        days = [d for d in union if d in servable and coingecko_id_on(project, d)]
        old = stored_rows(conn, project, days)
        for d in days:
            served = {m: new.get((m, d)) for m in SERIES}
            if any(v is None for v in served.values()):
                s["not_served"] += 1
                miss = ", ".join(m for m, v in served.items() if v is None)
                say(f"  NOT SERVED {project} {d}: the re-read has no {miss}; the stored rows stay as they are")
                continue
            if d in llama:
                g = served["price_usd"] / llama[d] - 1
                if abs(g) > SELECT_TOL:
                    s["still_off"] += 1
                    say(f"  STILL OFF {project} {d}: the re-read price is {g:+.2%} from stored DefiLlama")
            day_rows = []
            for m, v in served.items():
                o = old.get((m, d))
                if o is None:
                    say(f"  {project} {d} {m}: no stored row at source {SERIES[m]!r}; nothing to overwrite")
                    continue
                if _same(o["value"], v):
                    continue
                day_rows.append({"old": o, "new": dict(o, value=v, source=SERIES[m], tier=1), "rules": rules_of[d]})
            if not day_rows:
                s["unchanged_days"] += 1
                continue
            s["days_written"] += 1
            s["rows_written"] += len(day_rows)
            for w in day_rows:
                o, n = w["old"], w["new"]
                say(f"  {project} {d} {o['metric']}: {o['value']:.10g} -> {n['value']:.10g} "
                    f"({n['value'] / o['value'] - 1 if o['value'] else float('nan'):+.2%}); stored {o['fetched_at']}; "
                    f"picked by {' + '.join(rules_of[d])}")
            writes.extend(day_rows)
    return {"writes": writes, "summary": summary, "failed": failed}


def _gap_txt(w) -> str:
    return f"{w[1]:+.2%} on {w[0]}" if w else "none"


def print_plan(summary: dict, say=print) -> None:
    """One PLAN line per project: the day count, first and last day, worst gap and the rule(s) that picked them."""
    for project, s in sorted(summary.items()):
        if not s["selected"]:
            why = (f"{RULE_LLAMA} rule: " + ("0 days" if s["llama_judged"] else "no stored DefiLlama price")
                   + f"; {RULE_REREAD} rule: {s['reread_over']} day(s) over {SELECT_TOL:.0%}")
            if s["read_failed"]:
                why += "; THE RE-READ FAILED, so the re-read rule could not judge it"
            say(f"PLAN {project}: 0 days picked ({why})")
            continue
        rules = []
        if s["by_llama"]:
            rules.append(f"{RULE_LLAMA} {s['by_llama']}")
        if s["by_reread"]:
            rules.append(f"{RULE_REREAD} {s['by_reread']}")
        say(f"PLAN {project}: {s['selected']} day(s) {s['first']}..{s['last']}; worst gap stored vs re-read "
            f"{_gap_txt(s['worst_reread'])}; worst stored vs DefiLlama {_gap_txt(s['worst_llama'])}; picked by "
            f"{', '.join(rules)} (both {s['by_both']}); {s['rows_written']} row(s) on {s['days_written']} day(s) to "
            f"write; {s['unchanged_days']} unchanged; {s['not_served']} not served; {s['refused_365']} refused "
            f"(older than 365 days); {s['still_off']} still more than {SELECT_TOL:.0%} from DefiLlama")


def export_rows(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=EXPORT_COLS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in EXPORT_COLS})


def write_rows(conn, rows: list[dict]) -> None:
    """Overwrite each (date, project, metric) row in one transaction; every row must exist exactly once."""
    with conn:
        for r in rows:
            cur = conn.execute("UPDATE metrics SET value = ?, source = ?, tier = ?, fetched_at = ? "
                               "WHERE date = ? AND project = ? AND metric = ?",
                               (r["value"], r["source"], r["tier"], r["fetched_at"], r["date"], r["project"],
                                r["metric"]))
            if cur.rowcount != 1:
                raise RuntimeError(f"{r['project']} {r['date']} {r['metric']}: {cur.rowcount} rows matched; "
                                   f"nothing written (the transaction is rolled back)")


def read_back(conn, pairs: list[tuple[dict, dict]], say=print) -> int:
    """Print before and after for every written row; the number of rows that do not read what was written."""
    bad = 0
    for before, want in pairs:
        r = conn.execute("SELECT value, source, fetched_at FROM metrics WHERE date = ? AND project = ? AND metric = ?",
                         (want["date"], want["project"], want["metric"])).fetchone()
        ok = r is not None and _same(r[0], want["value"]) and r[1] == want["source"] and r[2] == want["fetched_at"]
        bad += 0 if ok else 1
        say(f"  READ BACK {want['project']} {want['date']} {want['metric']}: before {before['value']!r} "
            f"({before['source']}, {before['fetched_at']}) after {r[0] if r else None!r} "
            f"({r[1] if r else None}, {r[2] if r else None}) {'OK' if ok else 'MISMATCH'}")
    return bad


def _logs(db: Path) -> Path:
    return db.resolve().parent / "logs"


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def run_dry(db: Path, api, now: pd.Timestamp | None = None, only=None, say=print) -> int:
    """D1: plan, print, and write the plan file the write step reads. Writes nothing to the store."""
    now = now if now is not None else pd.Timestamp.now("UTC").tz_localize(None).normalize()
    conn = sqlite3.connect(f"file:{db.resolve().as_posix()}?mode=ro", uri=True)
    try:
        say(DEADLINE)
        p = plan(conn, api, now, set(only) if only else None, say=say)
    finally:
        conn.close()
    print_plan(p["summary"], say=say)
    made = _utcnow()
    path = _logs(db) / f"coingecko_reread_{_stamp()}_plan.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "meta": {"what": "R45i lane CG2: the dry run's plan; coingecko_reread.py --write writes exactly these rows",
                 "made_at": made, "as_of_day": str(now.date()), "db": str(db.resolve()),
                 "complete": not p["failed"], "failed": p["failed"], "only": sorted(only) if only else None,
                 "rule": {"window": SELECT_WINDOW, "tolerance": SELECT_TOL, "min_days": MIN_DAYS,
                          "excluded": sorted(EXCLUDED), "rules": [RULE_LLAMA, RULE_REREAD]},
                 "summary": p["summary"]},
        "rows": [{"project": w["old"]["project"], "metric": w["old"]["metric"], "date": w["old"]["date"],
                  "rules": w["rules"], "old": {k: w["old"][k] for k in ("value", "source", "tier", "fetched_at")},
                  "new": {k: w["new"][k] for k in ("value", "source", "tier")}} for w in p["writes"]]},
        indent=1), encoding="utf-8")
    if p["failed"]:
        say(f"PLAN INCOMPLETE: {len(p['failed'])} re-read(s) failed; the write step will refuse this plan")
    say(f"PLAN FILE: {path}")
    say(f"DRY RUN: {len(p['writes'])} row(s) would be overwritten; nothing written. Review this, then run the write "
        f"(--write), which writes exactly these rows.")
    return 1 if p["failed"] else 0


def load_plan(db: Path, plan_path: Path | None, say=print) -> tuple:
    """The plan the write step may use, or (None, None) after a WRITE REFUSED line."""
    plans = sorted(_logs(db).glob(PLAN_GLOB))
    newest = plans[-1] if plans else None
    if plan_path is None:
        plan_path = newest
    if plan_path is None or not Path(plan_path).exists():
        say(f"WRITE REFUSED: no plan file ({plan_path or _logs(db) / PLAN_GLOB}). Run the dry run first; nothing "
            f"written")
        return None, None
    plan_path = Path(plan_path)
    if newest is not None and plan_path.resolve() != newest.resolve():
        say(f"WRITE REFUSED: {plan_path.name} is older than the newest dry run's plan ({newest.name}); nothing written")
        return None, None
    doc = json.loads(plan_path.read_text(encoding="utf-8"))
    meta = doc.get("meta") or {}
    if not meta.get("complete"):
        say(f"WRITE REFUSED: {plan_path.name} is incomplete (a re-read failed in the dry run); nothing written")
        return None, None
    if meta.get("db") != str(db.resolve()):
        say(f"WRITE REFUSED: {plan_path.name} was made on {meta.get('db')}, not {db.resolve()}; nothing written")
        return None, None
    return doc, plan_path


def run_write(db: Path, api, plan_path: Path | None = None, now: pd.Timestamp | None = None, say=print) -> int:
    """W1: write exactly the plan's rows, after checking the store and a fresh re-read still agree with it."""
    from fetch.coingecko import FREE_MAX_DAYS
    now = now if now is not None else pd.Timestamp.now("UTC").tz_localize(None).normalize()
    say(DEADLINE)
    doc, plan_path = load_plan(db, plan_path, say=say)
    if doc is None:
        return EXIT_REFUSED
    rows = doc["rows"]
    say(f"PLAN FILE: {plan_path} (made {doc['meta']['made_at']}): {len(rows)} row(s)")
    if not rows:
        say("WRITE: the plan has nothing to overwrite")
        return 0
    conn = sqlite3.connect(str(db))
    try:
        # (1) the stored rows are still the ones the dry run saw
        olds, changed = [], []
        for r in rows:
            got = conn.execute("SELECT project, metric, date, value, source, tier, fetched_at FROM metrics "
                               "WHERE date = ? AND project = ? AND metric = ?",
                               (r["date"], r["project"], r["metric"])).fetchone()
            o = dict(zip(EXPORT_COLS, got)) if got else None
            if (o is None or not _same(o["value"], r["old"]["value"]) or o["source"] != r["old"]["source"]
                    or o["fetched_at"] != r["old"]["fetched_at"]):
                changed.append(f"{r['project']} {r['date']} {r['metric']}: the plan saw {r['old']}, the store has {o}")
            olds.append(o)
        if changed:
            for c in changed[:20]:
                say(f"  CHANGED SINCE THE DRY RUN {c}")
            say(f"WRITE REFUSED: {len(changed)} planned row(s) changed in the store since the dry run; run the dry "
                f"run again; nothing written")
            return EXIT_REFUSED
        # (2) a re-read now agrees with every planned new value
        by_project = defaultdict(set)
        for r in rows:
            by_project[r["project"]].add(r["date"])
        fresh, failed = {}, []
        for project, days in sorted(by_project.items()):
            days = sorted(days)
            too_old = [d for d in days if (now - pd.Timestamp(d)).days >= FREE_MAX_DAYS]
            if too_old:
                failed.append(f"{project}: {len(too_old)} planned day(s) now older than CoinGecko's "
                              f"{FREE_MAX_DAYS}-day limit")
                continue
            got, fail = reread_days(api, project, days, now, say=say, verb="again for")
            failed.extend(fail)
            fresh.update({(project,) + k: v for k, v in got.items()})
        if failed:
            for f in failed:
                say(f"  {f}")
            say("WRITE REFUSED: the re-read could not be repeated for every planned day; nothing written")
            return EXIT_REFUSED
        disagree = []
        for r in rows:
            v = fresh.get((r["project"], r["metric"], r["date"]))
            if not _same(v, r["new"]["value"], AGREE_REL):
                disagree.append(f"{r['project']} {r['date']} {r['metric']}: planned {r['new']['value']!r}, "
                                f"re-read now {v!r}")
        if disagree:
            for c in disagree[:20]:
                say(f"  DISAGREES {c}")
            say(f"WRITE REFUSED: the re-read now disagrees with {len(disagree)} planned new value(s); run the dry run "
                f"again and review it; nothing written")
            return EXIT_REFUSED
        say(f"CHECKED: all {len(rows)} planned row(s) are as the dry run saw them, and the re-read now agrees with "
            f"every planned new value")
        # (3) export, write exactly the plan's rows, read back
        stamp = _stamp()
        export = _logs(db) / f"coingecko_reread_{stamp}_export.csv"
        export_rows(olds, export)
        say(f"EXPORTED {len(olds)} row(s) before the write: {export}")
        fetched = _utcnow()
        new_rows = [dict(o, value=r["new"]["value"], source=r["new"]["source"], tier=r["new"]["tier"],
                         fetched_at=fetched) for o, r in zip(olds, rows)]
        write_rows(conn, new_rows)
        say(f"WROTE {len(new_rows)} row(s), fetched_at {fetched}")
        bad = read_back(conn, list(zip(olds, new_rows)), say=say)
        record = _logs(db) / f"coingecko_reread_{stamp}_overwritten.json"
        record.write_text(json.dumps({
            "meta": {"what": "R45g lane CG and R45i lane CG2: CoinGecko market_chart re-read of the bad stored days, "
                             "overwritten exactly as the dry run's plan listed",
                     "rule": doc["meta"]["rule"], "plan": plan_path.name, "written_at": fetched,
                     "export": export.name, "read_back_mismatches": bad},
            "rows": [{"project": n["project"], "metric": n["metric"], "date": n["date"], "rules": r["rules"],
                      "old": {k: o[k] for k in ("value", "source", "tier", "fetched_at")},
                      "new": {k: n[k] for k in ("value", "source", "tier", "fetched_at")}}
                     for o, n, r in zip(olds, new_rows, rows)]}, indent=1), encoding="utf-8")
        per = defaultdict(lambda: [0, set()])
        for n in new_rows:
            per[n["project"]][0] += 1
            per[n["project"]][1].add(n["date"])
        for project, (n, days) in sorted(per.items()):
            say(f"SUMMARY {project}: {n} row(s) overwritten on {len(days)} day(s) {min(days)}..{max(days)}")
        say(f"OVERWRITTEN ROWS (old and new): {record}")
        say(f"EXPORT FILE (for --restore): {export}")
        if bad:
            say(f"READ BACK FAILED on {bad} row(s)")
            return 1
        return 0
    finally:
        conn.close()


def run_restore(db: Path, csv_path: Path, say=print) -> int:
    rows = []
    with Path(csv_path).open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            rows.append({"project": r["project"], "metric": r["metric"], "date": r["date"][:10],
                         "value": float(r["value"]) if r["value"] not in ("", None) else None, "source": r["source"],
                         "tier": int(r["tier"]) if r["tier"] not in ("", None) else None,
                         "fetched_at": r["fetched_at"]})
    bad_metric = [r for r in rows if r["metric"] not in SERIES]
    if bad_metric:
        say(f"RESTORE REFUSED: {len(bad_metric)} row(s) of a series this script never writes, e.g. {bad_metric[0]}")
        return 2
    conn = sqlite3.connect(str(db))
    try:
        before = []
        for r in rows:
            cur = conn.execute("SELECT project, metric, date, value, source, tier, fetched_at FROM metrics "
                               "WHERE date = ? AND project = ? AND metric = ?", (r["date"], r["project"], r["metric"]))
            got = cur.fetchone()
            if got is None:
                say(f"RESTORE REFUSED: {r['project']} {r['date']} {r['metric']} is not in the store")
                return 2
            before.append(dict(zip(EXPORT_COLS, got)))
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        export = db.resolve().parent / "logs" / f"coingecko_reread_{stamp}_before_restore.csv"
        export_rows(before, export)
        say(f"EXPORTED the {len(before)} row(s) as they are now, before the restore: {export}")
        write_rows(conn, rows)
        bad = read_back(conn, list(zip(before, rows)), say=say)
        say(f"RESTORED {len(rows)} row(s) from {csv_path}; {bad} mismatch(es)")
        return 1 if bad else 0
    finally:
        conn.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default=None, help="the store (default: store.DB_PATH, metrics.db)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--write", action="store_true",
                   help="write exactly the dry run's plan: check, export, overwrite, read back (default: dry run)")
    g.add_argument("--restore", metavar="CSV", help="write an export file's rows back")
    ap.add_argument("--wait", type=float, default=0.0, metavar="N",
                    help="when another writer holds the store (logs/store.lock), wait up to N minutes")
    ap.add_argument("--plan", default=None, metavar="JSON",
                    help="--write: the dry run's plan file (default: the newest logs/coingecko_reread_*_plan.json)")
    ap.add_argument("--project", nargs="+", help="dry run: only these projects")
    a = ap.parse_args(argv)
    import logging
    logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger("coingecko_reread")
    if a.db is None:
        import store as store_mod
        a.db = str(store_mod.DB_PATH)
    db = Path(a.db)
    if not db.exists():
        print(f"no store at {db}")
        return 2
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except Exception:  # noqa: BLE001
        pass
    from fetch.base import install_redaction
    install_redaction()
    import storelock
    from runlock import EXIT_LOCKED, RunLock, RunLocked
    what = "coingecko_reread " + ("--restore" if a.restore else "--write" if a.write else "dry run")
    try:
        with storelock.hold(what, wait_min=a.wait, say=log.warning, path=storelock.lock_path(db)):
            try:
                with RunLock(db, what, say=log.warning):
                    if a.restore:
                        return run_restore(db, Path(a.restore))
                    from fetch.coingecko import CoinGecko
                    if a.write:
                        if a.project:
                            print("--project belongs to the dry run; the write takes the plan as it is")
                            return 2
                        return run_write(db, CoinGecko(), Path(a.plan) if a.plan else None)
                    return run_dry(db, CoinGecko(), only=a.project)
            except RunLocked as e:
                print(e.code)
                return EXIT_LOCKED
    except storelock.StoreHeld as e:
        print(e.code)
        return storelock.EXIT_HELD


if __name__ == "__main__":
    sys.exit(main())
