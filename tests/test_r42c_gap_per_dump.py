"""R42c lane GR (Jake 2026-12-04: "Gap reports per dump: APPROVED. Apply the same fix as the review flags"). A store
built from dumps of different days reads, for each project, the gap rows of THAT dump's own latest run
(tests/real_dump.LATEST_GAP_RUN). No network, no workbook build: hand-built dumps into a fresh store."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import real_dump  # noqa: E402
import store as sm  # noqa: E402


def _gap(run: str, ts: str, project: str, metric: str) -> dict:
    return {"run_id": run, "ts": ts, "project": project, "metric": metric, "tiers_attempted": "1",
            "reason": "no source", "suggestion": "", "priority": 6, "priority_label": "P6 no source"}


def _log(run: str, ts: str, project: str) -> dict:
    return {"run_id": run, "ts": ts, "source": "coingecko", "tier": 1, "project": project, "rows": 1, "status": "ok",
            "message": ""}


def _dump(project: str, gaps: list, run_log: list) -> dict:
    return {"meta": {"project": project, "asof": "2026-10-13"},
            "metrics": [{"date": "2026-10-12", "metric": "volume_usd", "value": 1.0, "source": "coingecko", "tier": 1,
                         "fetched_at": "2026-10-13T00:00:00Z"}],
            "review_queue": [], "manual_overrides": [], "run_log": run_log, "gap_report": gaps}


EARLY, VINTAGE, LATER = "20261013T161909Z-6924da", "20261013T211210Z-072f49", "20261203T053000Z-cccccc"
# X: its gap rows are of an earlier run of the vintage day (as Aethir's); Y: of the vintage's last run
X = _dump("X", [_gap(EARLY, "2026-10-13T16:22:42Z", "X", "fees_usd")], [_log(EARLY, "2026-10-13T16:22:42Z", "X")])
Y = _dump("Y", [_gap(VINTAGE, "2026-10-13T21:15:42Z", "Y", "revenue_usd")],
          [_log(VINTAGE, "2026-10-13T21:15:42Z", "Y")])


def _gaps(tmp_path, name: str, *dumps) -> list:
    db = tmp_path / f"{name}.db"
    for pl in dumps:
        real_dump.to_store(pl, db)
    st = sm.Store(str(db))
    try:
        return sorted((r["project"], r["metric"]) for r in st.gap_report().to_dict("records"))
    finally:
        st.close()


def test_each_dump_contributes_its_own_latest_gap_run_whatever_another_holds(tmp_path):
    both = [("X", "fees_usd"), ("Y", "revenue_usd")]
    assert _gaps(tmp_path, "vintage", X, Y) == both          # before R42c: Y's rows only (the newest run id)
    # Y re-dumped after a later run with other gaps, its ids rewritten to the vintage's (exempt_dump.py) or not: X keeps
    for rid in (LATER, VINTAGE):
        y_later = _dump("Y", [_gap(rid, "2026-12-03T05:56:55Z", "Y", "supply")],
                        Y["run_log"] + [_log(rid, "2026-12-03T05:56:55Z", "Y")])
        assert _gaps(tmp_path, f"later_{rid[-6:]}", X, y_later) == [both[0], ("Y", "supply")]
        assert _gaps(tmp_path, f"order_{rid[-6:]}", y_later, X) == [both[0], ("Y", "supply")]
    # Y's latest run wrote no gap row (its log is later than its gap rows): Y contributes none, X is unchanged
    y_quiet = _dump("Y", Y["gap_report"], Y["run_log"] + [_log(LATER, "2026-12-03T05:56:54Z", "Y")])
    assert real_dump.latest_run_gaps(y_quiet) == []
    assert _gaps(tmp_path, "quiet", X, y_quiet) == [both[0]]


def test_the_dumped_gap_rows_stay_verbatim(tmp_path):
    db = tmp_path / "v.db"
    real_dump.to_store(X, db)
    st = sm.Store(str(db))
    try:
        assert list(st.gap_report(EARLY)["metric"]) == ["fees_usd"]
        own = st.conn.execute("SELECT COUNT(*) FROM gap_report WHERE run_id != ?",
                              (real_dump.LATEST_GAP_RUN,)).fetchone()[0]
        assert own == len(X["gap_report"])
        assert st.latest_run_id("gap_report") == real_dump.LATEST_GAP_RUN
    finally:
        st.close()
