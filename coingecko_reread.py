#!/usr/bin/env python3
"""coingecko_reread.py: re-read CoinGecko's history for the bad stored days of January to March 2026 and overwrite them.

R45g lane CG (Jake 2026-12-10, item 1): "Bad CoinGecko history, January to March 2026: yes, re-read and overwrite."
Lane SEAM (docs/r45f_lane_seam.md section 1) found that the stored CoinGecko price_usd rows of 2026-01-10..2026-03-27,
first read on 2026-09-11, disagree with DefiLlama on the same days, and that CoinGecko has since corrected them.

THE BAD DAYS ARE CHOSEN FROM STORED ROWS ONLY (docs/r45g_lane_cg.md has the rule and its counts):
    a (project, day) is bad when
      - the day lies in 2026-01-01..2026-03-31 (SELECT_WINDOW), and
      - the stored CoinGecko price_usd (source "coingecko") is more than 2% from the stored price_usd_llama
        (DefiLlama) of the same day (SELECT_TOL), and
      - the project has at least 10 such days in the window (MIN_DAYS): a sustained error, not a one-day timestamp
        difference, and
      - it is not one of Pendle's three timestamp days 2026-01-19, 2026-02-23 and 2026-02-28 (EXCLUDED, by name).
A project with no stored DefiLlama price in the window cannot be judged by this rule. It is listed, never touched.

WHAT IT DOES
    python coingecko_reread.py                  dry run: the bad days, the re-read, before and after; writes nothing
    python coingecko_reread.py --write --wait 60
                                                the same, then: export, overwrite, read back
    python coingecko_reread.py --restore logs/coingecko_reread_<stamp>_export.csv --wait 60
                                                write the exported rows back as they were
  * It takes the store lock first (storelock.hold, then runlock.RunLock, as archive_backfill.py does), in every mode.
    A live holder prints one STORE LOCKED line and exits 76; --wait N waits up to N minutes first.
  * The re-read is CoinGecko's market_chart through fetch.coingecko.CoinGecko.market_chart, the one history read the
    daily run and the catch-up use, with COINGECKO_API_KEY from .env and the adapter's own pacing. One call per
    project.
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
  * One summary line per project.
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


def select_bad_days(conn: sqlite3.Connection) -> tuple[dict, dict, list]:
    """({project: [bad days]}, {project: [(day, gap) of days over the tolerance that do not qualify]}, [projects with
    stored CoinGecko prices in the window and no stored DefiLlama price there])."""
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
        if len(days) >= MIN_DAYS:
            keep = [d for d, _g in days if (project, d) not in EXCLUDED]
            if keep:
                bad[project] = keep
            excl = [(d, g) for d, g in days if (project, d) in EXCLUDED]
            if excl:
                not_bad[project] = [(d, g, "excluded by name: " + EXCLUDED_WHY) for d, g in excl]
        else:
            not_bad[project] = [(d, g, f"fewer than {MIN_DAYS} such days in the window: not a sustained error")
                                for d, g in days]
    with_cg = {r[0] for r in conn.execute(
        "SELECT DISTINCT project FROM metrics WHERE metric = 'price_usd' AND source = 'coingecko' "
        "AND date BETWEEN ? AND ?", (lo, hi))}
    with_llama = {r[0] for r in conn.execute(
        "SELECT DISTINCT project FROM metrics WHERE metric = 'price_usd_llama' AND date BETWEEN ? AND ?", (lo, hi))}
    return bad, not_bad, sorted(with_cg - with_llama)


def stored_rows(conn: sqlite3.Connection, project: str, days: list[str]) -> dict:
    """{(metric, day): row dict} of the three series on those days, at their CoinGecko source only."""
    out = {}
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


def _same(a, b) -> bool:
    if a is None or b is None:
        return False
    return abs(a - b) <= SAME_REL * max(abs(a), abs(b))


def plan(conn, api, now: pd.Timestamp, only: set | None = None, say=print) -> dict:
    """Choose the days, re-read them, and say what would change. Returns the plan: {"writes": [...], "summary": {...}}."""
    import config
    from fetch.coingecko import FREE_MAX_DAYS
    bad, not_bad, uncovered = select_bad_days(conn)
    say(f"THE RULE: stored CoinGecko price_usd more than {SELECT_TOL:.0%} from stored price_usd_llama on the same day, "
        f"{SELECT_WINDOW[0]}..{SELECT_WINDOW[1]}, at least {MIN_DAYS} such days per project; Pendle's three timestamp "
        f"days excluded by name")
    for project in sorted(not_bad):
        if only and project not in only:
            continue
        for d, g, why in not_bad[project]:
            say(f"  not selected: {project} {d} ({g:+.2%}): {why}")
    for project in uncovered:
        if only and project not in only:
            continue
        say(f"  not judged: {project}: no stored DefiLlama price in the window, so the rule cannot select a day; "
            f"nothing of it is touched")
    writes, summary = [], {}
    for project in sorted(bad):
        if only and project not in only:
            continue
        days = bad[project]
        s = summary[project] = {"selected": len(days), "refused_365": 0, "not_served": 0, "unchanged_days": 0,
                                "days_written": 0, "rows_written": 0, "still_off": 0, "first": days[0],
                                "last": days[-1]}
        servable = [d for d in days if (now - pd.Timestamp(d)).days < FREE_MAX_DAYS]
        for d in days:
            if d not in servable:
                s["refused_365"] += 1
                say(f"  REFUSED {project} {d}: older than CoinGecko's {FREE_MAX_DAYS}-day limit; not written")
        if not servable:
            continue
        by_cid = defaultdict(list)
        for d in servable:
            by_cid[coingecko_id_on(project, d)].append(d)
        if None in by_cid:
            s["not_served"] += len(by_cid[None])
            say(f"  {project}: no coingecko_id in config for {len(by_cid.pop(None))} day(s); nothing read for them")
        old = stored_rows(conn, project, servable)
        new = {}
        for cid, cdays in sorted(by_cid.items()):
            say(f"  {project}: market_chart of {cid} for {len(cdays)} day(s) {cdays[0]}..{cdays[-1]}")
            try:
                new.update(reread(api, project, cid, cdays, now))
            except Exception as e:  # noqa: BLE001 - a failed read leaves those days as stored (listed: not served)
                from fetch.base import redact
                say(f"  {project}: the market_chart read of {cid} failed ({redact(str(e))[:200]}); its days stay "
                    f"as stored")
        servable = [d for d in servable if coingecko_id_on(project, d)]
        for d in servable:
            served = {m: new.get((m, d)) for m in SERIES}
            if any(v is None for v in served.values()):
                s["not_served"] += 1
                miss = ", ".join(m for m, v in served.items() if v is None)
                say(f"  NOT SERVED {project} {d}: the re-read has no {miss}; the stored rows stay as they are")
                continue
            ll = conn.execute("SELECT value FROM metrics WHERE project = ? AND metric = 'price_usd_llama' AND date = ?",
                              (project, d)).fetchone()
            if ll and ll[0]:
                g = served["price_usd"] / ll[0] - 1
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
                day_rows.append({"old": o, "new": dict(o, value=v, source=SERIES[m], tier=1)})
            if not day_rows:
                s["unchanged_days"] += 1
                continue
            s["days_written"] += 1
            s["rows_written"] += len(day_rows)
            for w in day_rows:
                o, n = w["old"], w["new"]
                say(f"  {project} {d} {o['metric']}: {o['value']:.10g} -> {n['value']:.10g} "
                    f"({n['value'] / o['value'] - 1 if o['value'] else float('nan'):+.2%}); stored {o['fetched_at']}")
            writes.extend(day_rows)
    return {"writes": writes, "summary": summary}


def print_summary(summary: dict, wrote: bool, say=print) -> None:
    verb = "overwritten" if wrote else "would be overwritten"
    for project, s in sorted(summary.items()):
        say(f"SUMMARY {project}: {s['selected']} bad day(s) {s['first']}..{s['last']}; {s['days_written']} day(s) "
            f"{verb} ({s['rows_written']} rows); {s['unchanged_days']} unchanged; {s['not_served']} not served; "
            f"{s['refused_365']} refused (older than 365 days); {s['still_off']} re-read day(s) still more than "
            f"{SELECT_TOL:.0%} from DefiLlama")
    if not summary:
        say("SUMMARY: no bad day selected")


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


def run_reread(db: Path, api, write: bool, now: pd.Timestamp | None = None, only=None, say=print) -> int:
    now = now if now is not None else pd.Timestamp.now("UTC").tz_localize(None).normalize()
    conn = sqlite3.connect(str(db))
    try:
        say(DEADLINE)
        p = plan(conn, api, now, set(only) if only else None, say=say)
        if not write:
            print_summary(p["summary"], wrote=False, say=say)
            say(f"DRY RUN: {len(p['writes'])} row(s) would be overwritten; nothing written. Add --write to write.")
            return 0
        if not p["writes"]:
            print_summary(p["summary"], wrote=True, say=say)
            say("WRITE: nothing to overwrite")
            return 0
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        logs = db.resolve().parent / "logs"
        export = logs / f"coingecko_reread_{stamp}_export.csv"
        export_rows([w["old"] for w in p["writes"]], export)
        say(f"EXPORTED {len(p['writes'])} row(s) before the write: {export}")
        fetched = _utcnow()
        new_rows = [dict(w["new"], fetched_at=fetched) for w in p["writes"]]
        write_rows(conn, new_rows)
        say(f"WROTE {len(new_rows)} row(s), fetched_at {fetched}")
        bad = read_back(conn, [(w["old"], n) for w, n in zip(p["writes"], new_rows)], say=say)
        record = logs / f"coingecko_reread_{stamp}_overwritten.json"
        record.write_text(json.dumps({
            "meta": {"what": "R45g lane CG: CoinGecko market_chart re-read of the bad stored days, overwritten",
                     "rule": {"window": SELECT_WINDOW, "tolerance": SELECT_TOL, "min_days": MIN_DAYS,
                              "excluded": sorted(EXCLUDED)},
                     "written_at": fetched, "export": export.name, "read_back_mismatches": bad},
            "rows": [{"project": n["project"], "metric": n["metric"], "date": n["date"],
                      "old": {k: w["old"][k] for k in ("value", "source", "tier", "fetched_at")},
                      "new": {k: n[k] for k in ("value", "source", "tier", "fetched_at")}}
                     for w, n in zip(p["writes"], new_rows)]}, indent=1), encoding="utf-8")
        print_summary(p["summary"], wrote=True, say=say)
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
    g.add_argument("--write", action="store_true", help="export, overwrite and read back (default: dry run)")
    g.add_argument("--restore", metavar="CSV", help="write an export file's rows back")
    ap.add_argument("--wait", type=float, default=0.0, metavar="N",
                    help="when another writer holds the store (logs/store.lock), wait up to N minutes")
    ap.add_argument("--project", nargs="+", help="only these projects")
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
                    return run_reread(db, CoinGecko(), a.write, only=a.project)
            except RunLocked as e:
                print(e.code)
                return EXIT_LOCKED
    except storelock.StoreHeld as e:
        print(e.code)
        return storelock.EXIT_HELD


if __name__ == "__main__":
    sys.exit(main())
