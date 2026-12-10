"""
tests/real_dump.py — load a dump_fixture.py file (fixtures/real_<project>.json, exported from Jake's metrics.db) into
a fresh store and run credibility_report on it, so a fix is tested against the REAL rows.

    from real_dump import evaluate_real
    o = evaluate_real(tmp_path, monkeypatch, "Pendle")         # skips while fixtures/real_pendle.json is absent

The rows go in verbatim (date, value, source, tier, fetched_at; review-queue flags too), with no validation, so the
store the build reads is the one Jake's run read. The as-of date is the dump's. One addition (R42b, LATEST_REVIEW_RUN
below; R42c, the gap rows the same way): the review rows and the gap rows of the dump's own latest run go in once more
under a run id every dump shares, so a store built from dumps of different days reads each project's own last flags and
its own last gap report.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"


# A DATED VINTAGE (fix round 3, 2026-10-13): Jake's 10-13 dumps replaced six of 2026-10-09 (Aerodrome, Chainlink,
# Ethereum, Maple, Pendle, Plume). Tests built around a 10-09 case (a release appended as "the next day", a pinned
# Q0 figure, a dated gap) read that vintage through the `dumps_20261009` fixture (tests/conftest.py); every other test
# reads the latest dump. A project with no file in the vintage reads the latest (its dump did not change).
VINTAGE: str | None = None


def dump_path(project: str, vintage: str | None = None) -> Path:
    name = f"real_{project.lower().replace('.', '').replace(' ', '_')}.json"
    v = vintage or VINTAGE
    if v and (FIXTURES / f"vintage_{v}" / name).exists():
        return FIXTURES / f"vintage_{v}" / name
    return FIXTURES / name


def build_asof(payloads) -> str:
    """The as-of day of a build of `payloads`: the newest dump's, leaving out a dump whose meta carries `asof_exempt`
    (R24: Solana's dump is a LATER read than the 2026-10-13 vintage the frozen projects are pinned to — letting it set the
    build's as-of would age every frozen cell; its own rows dated after the as-of are read by `solo` builds, see
    docs/r24_sol_section.md). With only exempt dumps the newest of them is used."""
    pls = list(payloads)
    use = [pl for pl in pls if not (pl.get("meta") or {}).get("asof_exempt")] or pls
    return max(str(pl["meta"]["asof"]) for pl in use)


def load(project: str, vintage: str | None = None) -> dict:
    p = dump_path(project, vintage)
    if not p.exists():
        # PR1B.12 (Jake 2026-11-09): pytest only where a test skips — project_freeze / measuring_guard import this module
        # on a machine without pytest
        import pytest
        pytest.skip(f"{p.name} not on file yet — run `python dump_fixture.py --project {project}` and commit it")
    return json.loads(p.read_text(encoding="utf-8"))


# R42b LANE RF (Jake 2026-12-04: "Build the fix so a re-dump of one project can't drop another project's review flags").
# THE REVIEW QUEUE OF A STORE BUILT FROM DUMPS IS EACH DUMP'S OWN LATEST RUN. store.Store.review_queue() returns the rows
# of ONE run, the newest in the table. In Jake's store that is one run for every project. A store built from dumps holds
# runs of different days (the 2026-10-13 vintage; Aave / Pyth / World Mobile after a run of 2026-12-02; Solana /
# OriginTrail after one of 2026-12-03), so the newest dump's last run was the only one read: every other project's review
# flags fell out of the build, and a re-dump of one project changed the cells of another (Pyth's n/a reason, 2026-12-03).
# The loader now writes, after a dump's rows (which still go in verbatim, every run under its own id), a COPY of the rows
# of THAT DUMP'S OWN LATEST RUN under one run id and one timestamp shared by every dump — so store.review_queue() reads,
# for each project, the flags its own last run raised, whenever any other project was dumped. The store's code and the
# live path are untouched: Jake's store never holds this run id.
#   WHICH ROWS: those of the dump's newest review run — and only when that run is the dump's LATEST run: a run-log line
#   stamped later than those rows is a later run that raised no review row for the project, and the project then
#   contributes none (a flag an older run raised and the latest did not is dealt with; it is never brought back). The
#   comparison is by timestamp because an as-of-exempt dump's run-log ids are rewritten (exempt_dump.py) while its
#   timestamps are kept; a run writes its log lines immediately BEFORE its review rows (token_metrics: record_fetch,
#   then record_review), so no line of the same run is stamped later (0 of the 1,365 review runs in the 15 dumps that
#   keep their own run ids, measured 2026-12-04).
#   THE ID is not a date on purpose: store.morning_reads_frame reads a run's day from its id, so it leaves the copies out
#   and counts each flag once, on its own run's row.
LATEST_REVIEW_RUN = "DUMP-LATEST-RUN"
LATEST_REVIEW_TS = "2199-12-31T23:59:59Z"                  # after any run a dump can hold: the store reads the newest


# R42c LANE GR (Jake 2026-12-04: "Gap reports per dump: APPROVED. Apply the same fix as the review flags"). THE GAP
# REPORT OF A STORE BUILT FROM DUMPS IS EACH DUMP'S OWN LATEST RUN, by the same rule and under the same shared run id and
# timestamp as the review rows above. store.Store.gap_report() returns the rows of ONE run id, the newest. A dump holds
# the project's gap rows of the latest run that wrote any (dump_fixture.py); exempt_dump.py gave the later dumps' rows
# the vintage's run id so they would share the newest id, but 7 dumps of the vintage hold rows of the 12:13 and 16:19
# runs (Aethir, Ether.fi, Fluid, Hyperliquid, Morpho, Sky, Uniswap) and none of them was read. Now each dump contributes
# its own latest run's gap rows, whatever any other dump holds. A run writes its gap rows last (token_metrics: record_fetch
# for every line, record_review, then record_gaps), so a run-log line stamped later than the gap rows is a later run that
# wrote none for the project: it then contributes none (Fluid and Morpho: their 16:19 run logged their lines and wrote no
# gap row). Nothing outside a dump's own run history reads a gap row's run id as a date (store.py reads the gap report
# of one run only; run_triage / check_offline_items read Jake's store), so a copy is used as for the review rows: the
# dumped rows stay verbatim.
LATEST_GAP_RUN, LATEST_GAP_TS = LATEST_REVIEW_RUN, LATEST_REVIEW_TS


def latest_run_rows(payload: dict, table: str) -> list[dict]:
    """The rows of `table` (review_queue or gap_report) of the dump's own latest run, as dumped ([] when its latest run
    wrote none)."""
    rows = [r for r in payload.get(table) or [] if r.get("run_id") and r.get("ts")]
    if not rows:
        return []
    # the newest row; the later one in the dump on a tie, as store.latest_run_id breaks it (insert order)
    _i, newest = max(enumerate(rows), key=lambda ir: (str(ir[1]["ts"]), ir[0]))
    if any(str(r.get("ts") or "") > str(newest["ts"]) for r in payload.get("run_log") or []):
        return []
    return [r for r in rows if r["run_id"] == newest["run_id"]]


def latest_run_review(payload: dict) -> list[dict]:
    """The review rows of the dump's own latest run, as dumped ([] when its latest run raised none)."""
    return latest_run_rows(payload, "review_queue")


def latest_run_gaps(payload: dict) -> list[dict]:
    """The gap rows of the dump's own latest run, as dumped ([] when its latest run wrote none) — R42c lane GR."""
    return latest_run_rows(payload, "gap_report")


# R42d LANE BO (Jake 2026-12-04: "Wire Boros as an append file cut to the frozen dump's date range"). APPEND FILES: rows
# added to a FROZEN dump without touching it (fixtures/real_*.json stay exactly as dumped). config.FIXTURE_APPENDS
# {project: (file, ...)} names the files; each file is
#     {"meta": {...provenance...},
#      "projects": {"<project>": {"dump": {"asof": ..., "dumped_at": ...},   # the dump it is cut to
#                                 "replaces": ["<metric>", ...],           # optional; each declared in config
#                                 "metrics": [{date, metric, value, source, tier, fetched_at}, ...]}}}
# so one file may serve several projects (lane FL's fixtures/r42d_fee_legs.json). The rules, each a refusal
# (AppendRefused, the build stops) — never a silent change:
#   (i)   every row lies inside the dump's own range: (as-of − meta.days) .. meta.asof (the first day the dump read ..
#         its as-of; the minimum stored date where meta.days is absent);
#   (ii)  a row of a series the dump does NOT hold is ADDED;
#   (iii) a row of a series the dump holds is refused — unless the file names the series under "replaces" AND
#         config.FIXTURE_APPEND_REPLACES[(project, metric)] declares that replacement for this file, with its reason,
#         who decided and when (a declared re-source of the same measuring point). A replaced series is the file's rows
#         only: every dump row of it goes, so a day the file does not hold reads unknown (never the old read, never 0).
#         The file's "replaces" and config's declarations must name the same series, both ways; a replacement with no
#         row is refused (it would delete a series). Two rows of one (date, metric) in a file are refused.
#   A file cut to ANOTHER dump of the project (its "dump" differs from the payload's meta: a dated vintage) is not
#   applied, and the record says so. The record of what was applied is meta["appends_applied"] on the payload and
#   APPENDS_APPLIED[project] after to_store — the build's record. Applied once: a payload already carrying the record
#   is left as it is. Only builds from the dumps read this (the live path, store.py / token_metrics, never does).
class AppendRefused(ValueError):
    """An append file breaks a rule above — the build stops."""


APPENDS_APPLIED: dict[str, list[dict]] = {}


def append_files(project: str) -> tuple[str, ...]:
    import config                                          # noqa: PLC0415
    return tuple((getattr(config, "FIXTURE_APPENDS", {}) or {}).get(project) or ())


def dump_range(payload: dict) -> tuple[str, str]:
    """(first day, last day) the dump covers: (as-of − meta.days) .. as-of; the minimum stored date without meta.days."""
    meta = payload["meta"]
    hi = str(meta["asof"])[:10]
    if meta.get("days"):
        lo = (pd.Timestamp(hi) - pd.Timedelta(days=int(meta["days"]))).date().isoformat()
    else:
        lo = min(str(r["date"])[:10] for r in payload["metrics"])
    return lo, hi


def with_appends(payload: dict) -> dict:
    """The payload with its declared append files applied (the rules above); the payload itself when none applies."""
    import config                                          # noqa: PLC0415
    meta = payload["meta"]
    project = meta["project"]
    if "appends_applied" in meta:
        return payload
    files = append_files(project)
    if not files:
        return payload
    declared_all = getattr(config, "FIXTURE_APPEND_REPLACES", {}) or {}
    metrics, record = list(payload["metrics"]), []
    lo = hi = None                                         # the dump's range, read once an append applies
    for f in files:
        path = ROOT / f
        doc = json.loads(path.read_text(encoding="utf-8"))
        sec = (doc.get("projects") or {}).get(project)
        if sec is None:
            raise AppendRefused(f"{f}: config.FIXTURE_APPENDS names it for {project}, which it holds no section for")
        cut_to = sec.get("dump") or {}
        if (str(cut_to.get("asof")), str(cut_to.get("dumped_at"))) != (str(meta.get("asof")), str(meta.get("dumped_at"))):
            record.append({"file": f, "applied": False,
                           "why": f"cut to the dump of {cut_to.get('asof')} (dumped_at {cut_to.get('dumped_at')}), "
                                  f"not this one ({meta.get('asof')}, {meta.get('dumped_at')})"})
            continue
        if lo is None:
            lo, hi = dump_range(payload)
        rows = list(sec.get("metrics") or [])
        need = ("date", "metric", "value", "source", "tier", "fetched_at")
        bad = [r for r in rows if any(k not in r for k in need)]
        if bad:
            raise AppendRefused(f"{f} ({project}): {len(bad)} row(s) lack one of {need}, e.g. {bad[0]}")
        out = sorted({str(r["date"])[:10] for r in rows if not lo <= str(r["date"])[:10] <= hi})
        if out:
            raise AppendRefused(f"{f} ({project}): {len(out)} day(s) outside the dump's own range {lo}..{hi} "
                                f"({out[0]}..{out[-1]}) — an append is cut to the frozen dump's range")
        keys = [(str(r["date"])[:10], r["metric"]) for r in rows]
        if len(set(keys)) != len(keys):
            dup = next(k for k in keys if keys.count(k) > 1)
            raise AppendRefused(f"{f} ({project}): two rows of {dup}")
        replaces = set(sec.get("replaces") or ())
        declared = {m for (p, m), d in declared_all.items()
                    if p == project and d.get("file") == f and not d.get("overwrite")}
        if replaces != declared:
            raise AppendRefused(
                f"{f} ({project}): the file replaces {sorted(replaces)}, config.FIXTURE_APPEND_REPLACES declares "
                f"{sorted(declared)} for it — a replacement is made only where both name it")
        for m in sorted(replaces):
            d = declared_all[(project, m)]
            if not all(d.get(k) for k in ("why", "decided", "date")):
                raise AppendRefused(f"config.FIXTURE_APPEND_REPLACES[({project!r}, {m!r})] lacks why / decided / date")
        in_file = {r["metric"] for r in rows}
        empty = sorted(replaces - in_file)
        if empty:
            raise AppendRefused(f"{f} ({project}): replaces {empty} with no row — that would delete the series")
        have = {r["metric"] for r in metrics}
        clash = sorted((in_file - replaces) & have)
        if clash:
            raise AppendRefused(f"{f} ({project}): rows of {clash}, which the dump holds — only a declared "
                                f"replacement may change a dumped series")
        dropped = {m: sorted(str(r["date"])[:10] for r in metrics if r["metric"] == m) for m in sorted(replaces)}
        metrics = [r for r in metrics if r["metric"] not in replaces] + [dict(r) for r in rows]
        new_days = {m: {str(r["date"])[:10] for r in rows if r["metric"] == m} for m in replaces}
        metrics, overwritten = _apply_overwrites(f, project, sec, metrics, declared_all, lo, hi, in_file | replaces)
        record.append({
            "file": f, "applied": True,
            "added": {m: sum(1 for r in rows if r["metric"] == m) for m in sorted(in_file - replaces)},
            "replaced": {m: {"dump_rows": len(dropped[m]), "file_rows": len(new_days[m]),
                             "dump_days_now_unknown": len(set(dropped[m]) - new_days[m])} for m in sorted(replaces)},
            **({"overwritten": overwritten} if overwritten else {})})
    return dict(payload, metrics=metrics, meta=dict(meta, appends_applied=record))


# R45g LANE CG (Jake 2026-12-10, item 1): OVERWRITES. A section may carry
#     "overwrites": [{date, metric, value, source, tier, fetched_at, "was": {"value", "source", ...}}, ...]
# each replacing ONE dump row, the (date, metric) it names, and nothing else: the re-read of a day Jake overwrote in his
# store (coingecko_reread.py --write; config R45G_CG_FIXTURE). The rules, each a refusal (AppendRefused):
#   every overwritten series is declared in config.FIXTURE_APPEND_REPLACES[(project, metric)] for this file with
#   "overwrite": True, why, decided and date, and every such declaration has rows (both ways); the day lies in the
#   dump's range; one row per (date, metric); the dump holds that row, and its value and source are the row's "was"
#   (so a file cut to another state of the store is refused, never half-applied); an overwritten series is not also
#   added or replaced by the same file. The dump's other rows of the series stay as dumped.
def _apply_overwrites(f: str, project: str, sec: dict, metrics: list, declared_all: dict, lo: str, hi: str,
                      touched: set) -> tuple[list, dict]:
    ow = list(sec.get("overwrites") or [])
    declared = {m for (p, m), d in declared_all.items() if p == project and d.get("file") == f and d.get("overwrite")}
    named = {r.get("metric") for r in ow}
    if named != declared:
        raise AppendRefused(f"{f} ({project}): the file overwrites {sorted(named)}, config.FIXTURE_APPEND_REPLACES "
                            f"declares overwrites of {sorted(declared)} for it — an overwrite is made only where both "
                            f"name it")
    if not ow:
        return metrics, {}
    for m in sorted(declared):
        d = declared_all[(project, m)]
        if not all(d.get(k) for k in ("why", "decided", "date")):
            raise AppendRefused(f"config.FIXTURE_APPEND_REPLACES[({project!r}, {m!r})] lacks why / decided / date")
    both = sorted(named & touched)
    if both:
        raise AppendRefused(f"{f} ({project}): {both} both overwritten and added or replaced by the same file")
    need = ("date", "metric", "value", "source", "tier", "fetched_at", "was")
    bad = [r for r in ow if any(k not in r for k in need) or not isinstance(r["was"], dict)
           or any(k not in r["was"] for k in ("value", "source"))]
    if bad:
        raise AppendRefused(f"{f} ({project}): {len(bad)} overwrite(s) lack one of {need} (was: value, source), "
                            f"e.g. {bad[0]}")
    out = sorted({str(r["date"])[:10] for r in ow if not lo <= str(r["date"])[:10] <= hi})
    if out:
        raise AppendRefused(f"{f} ({project}): {len(out)} overwrite day(s) outside the dump's own range {lo}..{hi}")
    keys = [(str(r["date"])[:10], r["metric"]) for r in ow]
    if len(set(keys)) != len(keys):
        dup = next(k for k in keys if keys.count(k) > 1)
        raise AppendRefused(f"{f} ({project}): two overwrites of {dup}")
    at = {(str(r["date"])[:10], r["metric"]): i for i, r in enumerate(metrics)}
    metrics = list(metrics)
    count: dict[str, int] = {}
    for r, k in zip(ow, keys):
        i = at.get(k)
        if i is None:
            raise AppendRefused(f"{f} ({project}): overwrites {k}, which the dump does not hold — an overwrite never "
                                f"adds a day")
        cur, was = metrics[i], r["was"]
        same_v = (cur.get("value") is not None and was["value"] is not None
                  and abs(float(cur["value"]) - float(was["value"])) <= 1e-12 * max(abs(float(cur["value"])),
                                                                                     abs(float(was["value"]))))
        if not same_v or str(cur.get("source")) != str(was["source"]):
            raise AppendRefused(f"{f} ({project}): {k} holds {cur.get('value')!r} ({cur.get('source')}) in the dump, "
                                f"the file says it held {was['value']!r} ({was['source']}) — cut to another state of "
                                f"the store")
        metrics[i] = dict(cur, value=r["value"], source=r["source"], tier=r["tier"], fetched_at=r["fetched_at"])
        count[k[1]] = count.get(k[1], 0) + 1
    return metrics, dict(sorted(count.items()))


def to_store(payload: dict, db: Path) -> None:
    """Write the dump's rows into a fresh metrics.db at `db`, verbatim — with its declared append files (R42d lane BO,
    with_appends above) — and the review rows and the gap rows of the dump's own latest run once more under
    LATEST_REVIEW_RUN (R42b, R42c above), the run store.review_queue() and store.gap_report() then read."""
    import store as sm
    payload = with_appends(payload)
    if "appends_applied" in payload["meta"]:
        APPENDS_APPLIED[payload["meta"]["project"]] = payload["meta"]["appends_applied"]
    sm.Store(db).close()                                   # the schema
    project = payload["meta"]["project"]
    con = sqlite3.connect(db)
    try:
        con.executemany("INSERT OR REPLACE INTO metrics (date, project, metric, value, source, tier, fetched_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        [(r["date"], project, r["metric"], r["value"], r["source"], r["tier"], r["fetched_at"])
                         for r in payload["metrics"]])
        if payload.get("macro_metrics"):                  # R7D.B: a store export's macro rows (the T-bill), their project
            import config                                  # noqa: PLC0415
            con.executemany("INSERT OR REPLACE INTO metrics (date, project, metric, value, source, tier, fetched_at) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?)",
                            [(r["date"], config.MACRO_PROJECT, r["metric"], r["value"], r["source"], r["tier"],
                              r["fetched_at"]) for r in payload["macro_metrics"]])
        for table in ("review_queue", "manual_overrides", "gap_report", "run_log"):
            rows = list(payload.get(table) or [])
            if table == "review_queue":
                rows += [dict(r, run_id=LATEST_REVIEW_RUN, ts=LATEST_REVIEW_TS) for r in latest_run_review(payload)]
            if table == "gap_report":
                rows += [dict(r, run_id=LATEST_GAP_RUN, ts=LATEST_GAP_TS) for r in latest_run_gaps(payload)]
            if not rows:
                continue
            cols = [c[1] for c in con.execute(f"PRAGMA table_info({table})").fetchall()]
            keep = [c for c in cols if c in rows[0]]
            con.executemany(f"INSERT INTO {table} ({', '.join(keep)}) VALUES ({', '.join('?' * len(keep))})",
                            [tuple(r.get(c) for c in keep) for r in rows])
        con.commit()
    finally:
        con.close()


def long_frame(payload: dict) -> pd.DataFrame:
    """The dump's metric rows as the long frame credibility's formulas read (date as Timestamp), fetched_at included as
    store.load_long gives it."""
    df = pd.DataFrame(payload["metrics"])
    df["project"] = payload["meta"]["project"]
    df["date"] = pd.to_datetime(df["date"])
    return df[["date", "project", "metric", "value", "source", "tier", "fetched_at"]]


def evaluate_real(tmp_path, monkeypatch, project: str, payload: dict | None = None, asof: str | None = None) -> dict:
    """{row id: {verdict, ours, ref, note}} from credibility_report on the real dump, as of the dump's date. `payload`:
    the dump as loaded, with rows added from a committed source (manual_overrides.csv) — never hand-built values."""
    payload = payload or load(project)
    import credibility_report as cr
    import store as sm
    db = tmp_path / "metrics.db"
    to_store(payload, db)
    monkeypatch.setattr(sm, "DB_PATH", str(db))
    monkeypatch.setitem(sys.modules, "recalc", None)
    rws, tab = cr.evaluate(project, asof=pd.Timestamp(asof or payload["meta"]["asof"]), narrow=True)
    assert rws is not None, "credibility_report built nothing from the dump"
    return {r["id"]: {"verdict": t[10], "ours": t[4], "ref": t[6], "note": t[11]}
            for r, t in zip(rws, tab) if r["project"] == project}
