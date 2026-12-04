"""
tests/real_dump.py — load a dump_fixture.py file (fixtures/real_<project>.json, exported from Jake's metrics.db) into
a fresh store and run credibility_report on it, so a fix is tested against the REAL rows.

    from real_dump import evaluate_real
    o = evaluate_real(tmp_path, monkeypatch, "Pendle")         # skips while fixtures/real_pendle.json is absent

The rows go in verbatim (date, value, source, tier, fetched_at; review-queue flags too), with no validation, so the
store the build reads is the one Jake's run read. The as-of date is the dump's. One addition (R42b, LATEST_REVIEW_RUN
below): the review rows of the dump's own latest run go in once more under a run id every dump shares, so a store built
from dumps of different days reads each project's own last flags.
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


def latest_run_review(payload: dict) -> list[dict]:
    """The review rows of the dump's own latest run, as dumped ([] when its latest run raised none)."""
    rq = [r for r in payload.get("review_queue") or [] if r.get("run_id") and r.get("ts")]
    if not rq:
        return []
    # the newest row; the later one in the dump on a tie, as store.latest_run_id breaks it (insert order)
    _i, newest = max(enumerate(rq), key=lambda ir: (str(ir[1]["ts"]), ir[0]))
    if any(str(r.get("ts") or "") > str(newest["ts"]) for r in payload.get("run_log") or []):
        return []
    return [r for r in rq if r["run_id"] == newest["run_id"]]


def to_store(payload: dict, db: Path) -> None:
    """Write the dump's rows into a fresh metrics.db at `db`, verbatim — and the review rows of the dump's own latest
    run once more under LATEST_REVIEW_RUN (R42b, above), the run store.review_queue() then reads."""
    import store as sm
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
