"""R42b lane RF (Jake 2026-12-04: "Build the fix so a re-dump of one project can't drop another project's review
flags"). A store built from dumps of different days reads, for each project, the review rows of THAT dump's own latest
run (tests/real_dump.LATEST_REVIEW_RUN). No network, no workbook build: hand-built dumps into a fresh store."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import real_dump  # noqa: E402
import store as sm  # noqa: E402


def _flag(run: str, ts: str, project: str, metric: str, day: str, value: float = 1.0) -> dict:
    return {"run_id": run, "ts": ts, "project": project, "metric": metric, "date": day, "value": value,
            "prior_value": 2.0, "reason": "change_threshold", "action": "stored_flagged", "source": "coingecko",
            "tier": 1, "prior_date": None, "basis": None}


def _log(run: str, ts: str, project: str) -> dict:
    return {"run_id": run, "ts": ts, "source": "coingecko", "tier": 1, "project": project, "rows": 1, "status": "ok",
            "message": ""}


def _dump(project: str, review: list, run_log: list) -> dict:
    return {"meta": {"project": project, "asof": "2026-10-13"},
            "metrics": [{"date": "2026-10-12", "metric": "volume_usd", "value": 1.0, "source": "coingecko", "tier": 1,
                         "fetched_at": "2026-10-13T00:00:00Z"}],
            "review_queue": review, "manual_overrides": [], "run_log": run_log, "gap_report": []}


OLD, NEW = "20261012T060000Z-aaaaaa", "20261013T060000Z-bbbbbb"
# X: an older run flagged fees_usd, its latest run flagged volume_usd; Y likewise, dumped at the same vintage
X = _dump("X", [_flag(OLD, "2026-10-12T06:05:00Z", "X", "fees_usd", "2026-10-11"),
                _flag(NEW, "2026-10-13T06:05:00Z", "X", "volume_usd", "2026-10-12")],
          [_log(OLD, "2026-10-12T06:04:59Z", "X"), _log(NEW, "2026-10-13T06:04:59Z", "X")])
Y = _dump("Y", [_flag(OLD, "2026-10-12T06:05:00Z", "Y", "fees_usd", "2026-10-11"),
                _flag(NEW, "2026-10-13T06:05:00Z", "Y", "volume_usd", "2026-10-12")],
          [_log(OLD, "2026-10-12T06:04:59Z", "Y"), _log(NEW, "2026-10-13T06:04:59Z", "Y")])
LATER = "20261203T053000Z-cccccc"


def _queue(tmp_path, name: str, *dumps) -> list:
    db = tmp_path / f"{name}.db"
    for pl in dumps:
        real_dump.to_store(pl, db)
    st = sm.Store(str(db))
    try:
        return sorted((r["project"], r["metric"], r["date"]) for r in st.review_queue().to_dict("records"))
    finally:
        st.close()


def test_a_later_dump_of_one_project_never_changes_the_review_rows_another_contributes(tmp_path):
    both = [("X", "volume_usd", "2026-10-12"), ("Y", "volume_usd", "2026-10-12")]
    assert _queue(tmp_path, "same_day", X, Y) == both
    # X re-dumped after a later run that raised a different flag: Y's rows are the ones it had
    x_again = _dump("X", X["review_queue"] + [_flag(LATER, "2026-12-03T05:56:55Z", "X", "revenue_usd", "2026-12-02")],
                    X["run_log"] + [_log(LATER, "2026-12-03T05:56:54Z", "X")])
    later = [("X", "revenue_usd", "2026-12-02"), both[1]]
    assert _queue(tmp_path, "x_later", x_again, Y) == later
    # ... and after a later run that raised nothing for X: X contributes none (its older flags are not brought back)
    x_quiet = _dump("X", X["review_queue"], X["run_log"] + [_log(LATER, "2026-12-03T05:56:54Z", "X")])
    assert real_dump.latest_run_review(x_quiet) == []
    assert _queue(tmp_path, "x_quiet", x_quiet, Y) == [both[1]]
    # an as-of-exempt dump: its run-log ids are rewritten to the vintage's (exempt_dump.py), its timestamps kept
    x_exempt = _dump("X", x_again["review_queue"], [dict(r, run_id=NEW) for r in x_again["run_log"]])
    assert _queue(tmp_path, "x_exempt", x_exempt, Y) == later
    # the order the dumps are loaded in changes nothing
    assert _queue(tmp_path, "order", Y, x_again) == later


def test_the_dumps_rows_stay_verbatim_and_a_flag_counts_once_as_a_morning_read(tmp_path):
    db = tmp_path / "v.db"
    real_dump.to_store(X, db)
    st = sm.Store(str(db))
    try:
        # every dumped row under its own run id and timestamp, as dumped
        for run, metric in ((OLD, "fees_usd"), (NEW, "volume_usd")):
            assert list(st.review_queue(run)["metric"]) == [metric]
        own = st.conn.execute("SELECT COUNT(*) FROM review_queue WHERE run_id != ?",
                              (real_dump.LATEST_REVIEW_RUN,)).fetchone()[0]
        assert own == len(X["review_queue"])
        # the shared run is the dump's latest run only
        assert st.latest_run_id("review_queue") == real_dump.LATEST_REVIEW_RUN
        assert list(st.review_queue()["metric"]) == ["volume_usd"]
        # store.morning_reads_frame reads a run's day from its id: the copy (no date in its id) is left out
        frame = sm.morning_reads_frame(st.conn, ("coingecko",))
        assert list(frame["run_id"]) == [NEW]
    finally:
        st.close()
