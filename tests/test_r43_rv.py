"""
tests/test_r43_rv.py — R43 lane RV (Jake 2026-12-07, item 2): DefiLlama revenue stopped at 12-02/12-03 on the tail of the
scope while DefiLlama served 12-06. The fees tier now reads the most-behind project first, a scoped run no longer clears
the full run's cursor, and a series that stops short keeps its project due.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fetch.base import FetchOutput, tidy  # noqa: E402

TODAY = pd.Timestamp("2026-12-07")


class _Daily:
    def __init__(self, kv=None, due=True):
        self._due, self.marked, self.kv = due, [], dict(kv or {})

    def due(self, key, day):
        return self._due and key not in self.marked

    def done(self, key, day):
        self.marked.append(key)
        self.kv[key] = day

    def get(self, key):
        return self.kv.get(key)

    def set(self, key, value):
        self.kv[key] = value


def _dl(monkeypatch, daily, stored=None, part="fees"):
    from fetch import llama
    monkeypatch.setattr(llama, "today", lambda: TODAY)
    d = llama.DefiLlama.__new__(llama.DefiLlama)
    d.part, d.daily, d._today, d.stored_long, d._memo = part, daily, str(TODAY.date()), stored, {}
    d.rwa = lambda projects, w, out: None
    d.rwa_share = lambda projects, out, deadline=None: None
    return d


def _stored(last: dict) -> pd.DataFrame:
    rows = []
    for name, day in last.items():
        for d in pd.date_range(pd.Timestamp(day) - pd.Timedelta(days=5), day):
            rows.append({"date": d, "project": name, "metric": "revenue_usd", "value": 1.0, "source": "defillama"})
    return pd.DataFrame(rows)


def test_the_most_behind_project_is_read_first_whatever_the_cursor(monkeypatch):
    # 12-07 09:17: the head (A, B) had 12-06 held, the tail (C) stopped at 12-03; the cursor had been cleared
    kv = {f"defillama:project:{n}:metrics": "revenue_usd" for n in "ABC"}
    daily = _Daily(kv)
    d = _dl(monkeypatch, daily, _stored({"A": "2026-12-06", "B": "2026-12-06", "C": "2026-12-03"}))
    seen = []
    d._project = lambda p, w, out: seen.append(p["name"])
    d.run([{"name": "A"}, {"name": "B"}, {"name": "C"}], 30, FetchOutput())
    assert seen[0] == "C" and sorted(seen) == ["A", "B", "C"]


def test_a_project_with_nothing_held_goes_first_and_ties_keep_the_cursor_order(monkeypatch):
    from fetch import llama
    kv = {f"defillama:project:{n}:metrics": "revenue_usd" for n in "ABC"}
    kv[llama.FEES_CURSOR_KEY] = "B"
    d = _dl(monkeypatch, _Daily(kv), _stored({"A": "2026-12-06", "B": "2026-12-06", "C": "2026-12-06"}))
    order = d._stalest_first([{"name": "B"}, {"name": "C"}, {"name": "A"}, {"name": "N"}], "")
    assert [p["name"] for p in order] == ["N", "B", "C", "A"]


def test_an_ended_series_does_not_put_its_project_first(monkeypatch):
    st = pd.concat([_stored({"A": "2026-12-06", "B": "2026-12-05"}),
                    _stored({"A": "2026-09-01"}).assign(metric="old_usd")])
    kv = {"defillama:project:A:metrics": "old_usd,revenue_usd", "defillama:project:B:metrics": "revenue_usd"}
    d = _dl(monkeypatch, _Daily(kv), st)
    assert [p["name"] for p in d._stalest_first([{"name": "A"}, {"name": "B"}], "")] == ["B", "A"]


def test_a_scoped_run_does_not_clear_the_full_runs_cursor(monkeypatch):
    from fetch import llama
    daily = _Daily({llama.FEES_CURSOR_KEY: "Ether.fi"})
    d = _dl(monkeypatch, daily)
    d._project = lambda p, w, out: None
    d.run([{"name": "Plume"}], 30, FetchOutput())                 # --project Plume: finishes, never stops
    assert daily.kv[llama.FEES_CURSOR_KEY] == "Ether.fi"
    d.run([{"name": "Plume"}, {"name": "Ether.fi"}], 30, FetchOutput())   # a scope holding it: cleared as before
    assert daily.kv[llama.FEES_CURSOR_KEY] == ""


def _reads(series: dict):
    def project(p, w, out):
        for metric, last in series.items():
            rows = [(d, 1.0) for d in pd.date_range(pd.Timestamp(last) - pd.Timedelta(days=3), last)]
            out.add(tidy(rows, p["name"], metric, "defillama", 1), "defillama", p["name"], metric, 1)
    return project


def test_a_series_that_stops_short_keeps_its_project_due(monkeypatch):
    # Near 12-07: fees to today's part day, NEAR Intents' revenue served to 12-01 only (its adapter lags)
    daily = _Daily()
    d = _dl(monkeypatch, daily)
    d._project = _reads({"fees_usd": "2026-12-07", "intents_revenue_usd": "2026-12-01"})
    out = FetchOutput()
    d.run([{"name": "Near"}], 30, out)
    assert "defillama:project:Near" not in daily.marked
    assert any("NOT marked read today" in e.message and "intents_revenue_usd (2026-12-01)" in e.message for e in out.log)


def test_every_series_to_yesterday_or_ended_marks_the_project(monkeypatch):
    daily = _Daily()
    d = _dl(monkeypatch, daily)
    d._project = _reads({"fees_usd": "2026-12-06", "revenue_usd": "2026-12-07", "retired_usd": "2026-10-01"})
    out = FetchOutput()
    d.run([{"name": "Aave"}], 30, out)
    assert "defillama:project:Aave" in daily.marked
    assert not any("NOT marked read today" in e.message for e in out.log)
