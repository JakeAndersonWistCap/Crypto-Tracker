"""R42d lane BO (Jake 2026-12-04): APPEND FILES beside a frozen dump (tests/real_dump.with_appends; config
FIXTURE_APPENDS / FIXTURE_APPEND_REPLACES) — and Pendle's, which wires Boros on the frozen 2026-10-13 dump."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import config  # noqa: E402
import real_dump as rd  # noqa: E402

META = {"project": "Demo", "asof": "2026-10-13", "dumped_at": "2026-10-13T21:00:00+00:00", "days": 10}


def _row(date, metric, value, source="s"):
    return {"date": date, "metric": metric, "value": value, "source": source, "tier": 1,
            "fetched_at": "2026-10-13T00:00:00Z"}


def _payload():
    return {"meta": dict(META), "metrics": [_row(f"2026-10-{d:02d}", "fees_usd", 10.0) for d in range(3, 13)]}


def _setup(tmp_path, monkeypatch, rows, replaces=(), declare=(), dump=None):
    f = "fixtures/append_demo.json"
    (tmp_path / "fixtures").mkdir(exist_ok=True)
    sec = {"dump": dump or {"asof": META["asof"], "dumped_at": META["dumped_at"]}, "metrics": rows}
    if replaces:
        sec["replaces"] = list(replaces)
    (tmp_path / f).write_text(json.dumps({"meta": {}, "projects": {"Demo": sec}}), encoding="utf-8")
    monkeypatch.setattr(rd, "ROOT", tmp_path)
    monkeypatch.setattr(config, "FIXTURE_APPENDS", {"Demo": (f,)}, raising=False)
    monkeypatch.setattr(config, "FIXTURE_APPEND_REPLACES",
                        {("Demo", m): {"file": f, "why": "w", "decided": "Jake", "date": "2026-12-04"} for m in declare},
                        raising=False)
    return f


def test_an_append_adds_a_new_series_and_records_it(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, [_row("2026-10-05", "leg_usd", 1.0), _row("2026-10-13", "leg_usd", 2.0)])
    out = rd.with_appends(_payload())
    assert sum(r["metric"] == "leg_usd" for r in out["metrics"]) == 2
    assert sum(r["metric"] == "fees_usd" for r in out["metrics"]) == 10
    assert out["meta"]["appends_applied"] == [{"file": "fixtures/append_demo.json", "applied": True,
                                               "added": {"leg_usd": 2}, "replaced": {}}]
    assert rd.with_appends(out) is out                    # applied once


def test_a_row_outside_the_dumps_own_range_is_refused(tmp_path, monkeypatch):
    for day in ("2026-10-02", "2026-10-14"):              # range: as-of - 10 days .. as-of = 2026-10-03..2026-10-13
        _setup(tmp_path, monkeypatch, [_row(day, "leg_usd", 1.0)])
        with pytest.raises(rd.AppendRefused, match="outside the dump's own range 2026-10-03..2026-10-13"):
            rd.with_appends(_payload())


def test_rows_of_a_dumped_series_need_a_declared_replacement(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, [_row("2026-10-05", "fees_usd", 1.0)])
    with pytest.raises(rd.AppendRefused, match="only a declared replacement"):
        rd.with_appends(_payload())
    # named by the file but not declared in config — refused; declared in config but not named by the file — refused
    _setup(tmp_path, monkeypatch, [_row("2026-10-05", "fees_usd", 1.0)], replaces=("fees_usd",))
    with pytest.raises(rd.AppendRefused, match="only where both name it"):
        rd.with_appends(_payload())
    _setup(tmp_path, monkeypatch, [_row("2026-10-05", "fees_usd", 1.0)], declare=("fees_usd",))
    with pytest.raises(rd.AppendRefused, match="only where both name it"):
        rd.with_appends(_payload())


def test_a_declared_replacement_is_the_files_rows_only(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, [_row(f"2026-10-{d:02d}", "fees_usd", 7.0, "child") for d in range(6, 13)],
           replaces=("fees_usd",), declare=("fees_usd",))
    out = rd.with_appends(_payload())
    fees = {r["date"]: (r["value"], r["source"]) for r in out["metrics"] if r["metric"] == "fees_usd"}
    assert fees == {f"2026-10-{d:02d}": (7.0, "child") for d in range(6, 13)}   # 10-03..10-05: unknown, not the old read
    assert out["meta"]["appends_applied"][0]["replaced"] == {
        "fees_usd": {"dump_rows": 10, "file_rows": 7, "dump_days_now_unknown": 3}}


def test_a_declaration_needs_its_reason_and_a_replacement_needs_rows(tmp_path, monkeypatch):
    f = _setup(tmp_path, monkeypatch, [_row("2026-10-05", "fees_usd", 1.0)], replaces=("fees_usd",),
               declare=("fees_usd",))
    monkeypatch.setitem(config.FIXTURE_APPEND_REPLACES, ("Demo", "fees_usd"), {"file": f, "why": "", "decided": "J",
                                                                              "date": "2026-12-04"})
    with pytest.raises(rd.AppendRefused, match="lacks why"):
        rd.with_appends(_payload())
    _setup(tmp_path, monkeypatch, [_row("2026-10-05", "leg_usd", 1.0)], replaces=("fees_usd",), declare=("fees_usd",))
    with pytest.raises(rd.AppendRefused, match="with no row"):
        rd.with_appends(_payload())
    _setup(tmp_path, monkeypatch, [_row("2026-10-05", "leg_usd", 1.0), _row("2026-10-05", "leg_usd", 2.0)])
    with pytest.raises(rd.AppendRefused, match="two rows of"):
        rd.with_appends(_payload())


def test_a_file_cut_to_another_dump_is_not_applied_and_says_so(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, [_row("2026-10-05", "leg_usd", 1.0)],
           dump={"asof": "2026-10-09", "dumped_at": "2026-10-09T10:00:00+00:00"})
    out = rd.with_appends(_payload())
    assert [r for r in out["metrics"] if r["metric"] == "leg_usd"] == []
    assert out["meta"]["appends_applied"][0]["applied"] is False


def test_to_store_writes_the_appended_rows_and_keeps_the_record(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, [_row("2026-10-05", "leg_usd", 1.5)])
    db = tmp_path / "metrics.db"
    rd.to_store(_payload(), db)
    con = sqlite3.connect(db)
    try:
        got = con.execute("SELECT date, value FROM metrics WHERE project='Demo' AND metric='leg_usd'").fetchall()
    finally:
        con.close()
    assert got == [("2026-10-05", 1.5)]
    assert rd.APPENDS_APPLIED["Demo"][0]["added"] == {"leg_usd": 1}


# ----- PENDLE (the committed append) -----

def test_pendle_append_is_applied_to_the_committed_frozen_dump():
    pl = rd.load("Pendle")
    assert pl["meta"]["asof"] == "2026-10-13" and "asof_exempt" not in pl["meta"]   # the frozen dump, untouched
    out = rd.with_appends(pl)
    # R42e lane PE: Jake's laptop block (docs/r42e_laptop_block.md) adds the V2 rows of 2025-09-08..10-29 — then the
    # file covers every dumped day and none reads unknown. Both states are named; nothing in between passes.
    file_rows, unknown = (400, 0) if _r42e_rows_landed() else (348, 52)
    assert out["meta"]["appends_applied"] == [{
        "file": "fixtures/append_pendle.json", "applied": True, "added": {},
        "replaced": {"fees_usd": {"dump_rows": 400, "file_rows": file_rows, "dump_days_now_unknown": unknown}}}]


def _r42e_rows_landed() -> bool:
    """True once fixtures/append_pendle.json holds the R42e re-read (its first fees_usd day is the dump's first day)."""
    doc = json.loads((ROOT / "fixtures/append_pendle.json").read_text(encoding="utf-8"))
    days = sorted(r["date"][:10] for r in doc["projects"]["Pendle"]["metrics"] if r["metric"] == "fees_usd")
    assert days[0] in ("2025-10-30", "2025-09-08"), days[0]
    return days[0] == "2025-09-08"


def test_pendle_parent_is_v2_plus_boros_on_every_appended_day():
    """The check that makes the replacement safe: the dump's parent fees = the appended V2 child + the dump's Boros, to
    the dollar, on every one of the 348 shared days — so the line (V2 + Boros) reads the parent's total there."""
    pl = rd.load("Pendle")
    ser = lambda rows, m: {r["date"]: float(r["value"]) for r in rows if r["metric"] == m}  # noqa: E731
    parent, boros = ser(pl["metrics"], "fees_usd"), ser(pl["metrics"], "boros_fees_usd")
    v2 = ser(rd.with_appends(pl)["metrics"], "fees_usd")
    landed = _r42e_rows_landed()
    assert min(v2) == ("2025-09-08" if landed else "2025-10-30") and max(v2) == "2026-10-12"
    assert len(v2) == (400 if landed else 348)
    # DefiLlama serves no Boros day on 2025-10-17 / 10-18 (re-read 2026-12-04): there the parent IS the V2 child
    no_boros = {"2025-10-17", "2025-10-18"}
    assert all(d in parent and (d in boros or d in no_boros) for d in v2)
    assert max(abs(parent[d] - v2[d] - boros.get(d, 0.0)) for d in v2) == 0.0
    # revenue is NOT replaced (C16 / non-Boros cells): the dump's own parent rows stay
    assert ser(rd.with_appends(pl)["metrics"], "revenue_usd") == ser(pl["metrics"], "revenue_usd")


def test_pendle_fees_line_is_v2_plus_boros_and_revenue_is_unchanged():
    assert config.FEES_TOTAL["Pendle"] == ("fees_usd", "boros_fees_usd")
    assert config.METRIC_ALIASES[("Pendle", "fees_usd")] == "fees_total_usd"
    assert config.REVENUE_SPLIT["Pendle"]["fees"]["metric"] == "fees_total_usd"
    # R42e lane PE (C16 amended): the revenue line is V2 + Boros; on the frozen dump revenue_usd (the parent) holds both
    assert config.REVENUE_SPLIT["Pendle"]["revenue"]["metric"] == "revenue_total_usd"
    assert config.REVENUE_SPLIT["Pendle"]["holder_revenue"]["metric"] == "holder_value_revenue_usd"
    assert ("Pendle", "boros_fees_usd") not in config.R42C_FR_NOT_WIRED
