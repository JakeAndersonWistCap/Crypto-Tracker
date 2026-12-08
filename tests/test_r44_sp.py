"""R44 lane SP (Jake 2026-12-08): "the daily run takes 3-5 hours and holds the store half the day. Make it faster with no
change to any stored value or workbook cell."

  item 2  the rerun after NETWORK-WIDE TROUBLE reads again only the tiers that had the trouble (and the ones a same-day
          rerun would read again: timed out, failed, a mark not kept), replays every other tier's output of the run,
          and builds once - storing what a full rerun stores;
  item 3  the closing steps' full build is evaluated once (primed beside the run's own build) and shared by the
          Credibility reports, history_gaps.py and export_snapshot.py, under a key naming every input of the build;
  item 6  a laptop that slept mid-run is named in the daily summary: "LAPTOP SLEPT for N min".
docs/r44_lane_sp.md has the findings, the proof and the timings.
"""
from __future__ import annotations

import pickle
import shutil
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config  # noqa: E402

PS = (ROOT / "windows" / "daily_run.ps1").read_text(encoding="utf-8")


# ================================================================================================ item 6: LAPTOP SLEPT
LOG_1207 = """[05:31:54] daily run start (repo C:\\ct, python python)
[05:31:54] === token_metrics : python token_metrics.py (limit 240 min)
2026-12-07 05:35:54,100 INFO token_metrics:   [heartbeat] token_metrics run — catch-up 3/4 (75%), elapsed 4m00s
2026-12-07 05:36:54,100 INFO token_metrics: CATCH-UP: 100%
2026-12-07 08:52:43,000 INFO token_metrics:   [heartbeat] token_metrics run — fetch tiers settled 3/115
2026-12-07 08:53:43,000 INFO token_metrics:   [heartbeat] token_metrics run — fetch tiers settled 90/115
2026-12-07 08:54:43,000 INFO token_metrics: run summary: 1000 rows | 3 FAILED | 2 WARN | 5 SKIPPED-by-design | 0
[09:20:01] === token_metrics exited 0 (13087s)
[09:20:02] === credibility roots : python credibility_report.py --roots (limit 10 min)
2026-12-07 09:20:10,000 INFO no heartbeat in this step: a quiet 8-minute build is not a sleep
2026-12-07 09:28:10,000 INFO done
[09:28:11] === credibility roots exited 0 (489s)
"""


def test_6_a_heartbeat_gap_inside_token_metrics_is_named_with_its_clock_times():
    import daily_summary as ds
    got = ds.sleep_lines(LOG_1207)
    assert len(got) == 1, got
    assert got[0].startswith("LAPTOP SLEPT for 196 min (05:36:54 -> 08:52:43, during token_metrics")
    assert "not a slow run" in got[0]


def test_6_a_quiet_step_without_heartbeats_is_not_called_a_sleep():
    import daily_summary as ds
    quiet = (LOG_1207.replace("2026-12-07 08:52:43,000", "2026-12-07 05:37:43,000")
             .replace("2026-12-07 08:53:43,000", "2026-12-07 05:38:43,000")
             .replace("2026-12-07 08:54:43,000", "2026-12-07 05:39:43,000"))
    assert ds.sleep_lines(quiet) == [], "the 8-minute credibility build prints no heartbeat - not a sleep"


def test_6_the_daily_runs_own_poll_gap_is_listed_once_not_twice():
    import daily_summary as ds
    ps_line = ("[08:52:44] LAPTOP SLEPT for 196 min (no poll from 05:36:56 to 08:52:44, during token_metrics) - the "
               "clock moved while the laptop slept; not a slow run")
    log = LOG_1207.replace("2026-12-07 08:52:43,000 INFO", ps_line + "\n2026-12-07 08:52:43,000 INFO", 1)
    got = ds.sleep_lines(log)
    assert got == ["LAPTOP SLEPT for 196 min (05:36:56 -> 08:52:44, during token_metrics) - the clock moved while the "
                   "laptop slept; not a slow run"], got
    # a gap in the rerun pause (no heartbeat there) comes only from the PowerShell's line
    pause = "[11:30:00] LAPTOP SLEPT for 12 min (no poll from 11:10:00 to 11:22:00, during the rerun pause) - x"
    assert ds.sleep_lines(pause) == ["LAPTOP SLEPT for 12 min (11:10:00 -> 11:22:00, during the rerun pause) - the "
                                     "clock moved while the laptop slept; not a slow run"]


def test_6_the_daily_summary_says_it_near_the_top():
    import daily_summary as ds
    lines = ds.summarise({"Aave|r1": "PASS"}, None, None, LOG_1207)
    i = next(i for i, ln in enumerate(lines) if ln.startswith("LAPTOP SLEPT for 196 min"))
    assert i < next(i for i, ln in enumerate(lines) if ln.startswith("RUN:")), lines[:6]
    assert not any("LAPTOP SLEPT" in ln for ln in ds.summarise({"Aave|r1": "PASS"}, None, None, "no gap\n"))


def _fn(name):
    i = PS.index(f"function {name}")
    return PS[i:PS.index("\n}\n", i)]


def test_6_the_powershell_polls_for_the_gap_in_every_step_and_in_the_pause():
    assert PS.isascii(), "windows/daily_run.ps1 stays ASCII"
    assert "[int]$SleepGapMinutes = 5" in PS
    gap = _fn("Test-SleepGap(")
    assert "if ($gap -le $SleepGapMinutes) { return \"\" }" in gap and "[Math]::Round($gap)" in gap
    assert "LAPTOP SLEPT for $n min (no poll from $a to $b, during $where)" in gap
    step = _fn("Invoke-Step(")
    loop = step[step.index("while (-not $p.WaitForExit(2000))"):step.index("if ($timedOut) {")]
    assert "Test-SleepGap $lastPoll $now $label" in loop and "$lastPoll = $now" in loop
    assert "LAPTOP SLEPT for $slept min of it" in step, "the step's exit line says how much of it was asleep"
    pause = PS[PS.index("$pauseEnd = (Get-Date).AddMinutes($RerunPauseMinutes)"):]
    pause = pause[:pause.index("$rerunArgs")]
    assert "Start-Sleep -Seconds 5" in pause and 'Test-SleepGap $lastPoll $now "the rerun pause"' in pause
    assert "Start-Sleep -Seconds ($RerunPauseMinutes * 60)" not in PS
    assert '$summary = "LAPTOP SLEPT for $(Get-SleptMinutes) min in $($SleepGaps.Count) gap(s) | $summary"' in PS
    # the summary step runs after every step that can sleep before it, and reads the log those lines are in
    assert PS.index("Test-SleepGap") < PS.index('Invoke-Step "daily summary" @("daily_summary.py", "--log", $Log)')


# ============================================================================================ item 1: what fires it
def _e(source, status, message):
    from fetch.base import LogEntry
    return LogEntry(source, None, 0, status, message, 1)


def test_1_network_trouble_is_the_banners_own_rule():
    import token_metrics as tm
    entries = [_e("a", "failed", "TIER TIMED OUT after 900s ... CAUSE: NETWORK — 5 call(s)"),
               _e("b", "failed", "HTTPSConnectionPool: Max retries exceeded"),
               _e("c", "failed", "TIER TIMED OUT after 900s ... CAUSE: CODE — every call answered"),
               _e("d", "failed", "HTTP 503 from the API"),
               _e("e", "warn", "connection reset (stored anyway)"),
               _e("f", "failed", "TIER TIMED OUT after 120s ... CAUSE: UNCLASSIFIED — no call record"),
               _e("g", "failed", "404 not found")]
    assert [tm.network_trouble(e) for e in entries] == [True, True, False, True, False, True, False]
    banner = "\n".join(tm.run_banner(entries))
    assert "NETWORK-WIDE TROUBLE — 4 sources timed out or could not connect this run: a, b, d, f." in banner
    assert "TIMED OUT, NOT THE NETWORK — 1 source(s) whose calls all answered: c (CODE)." in banner
    assert "NETWORK-WIDE TROUBLE" not in "\n".join(tm.run_banner(entries[:3]))   # 2 sources: under the 4 needed


def test_1_the_daily_run_reruns_on_the_banner_line_only():
    import token_metrics as tm
    assert tm.NETWORK_WIDE_MIN_SOURCES == 4
    assert 'if ($run[1] -match "NETWORK-WIDE TROUBLE") {' in PS
    src = (ROOT / "token_metrics.py").read_text(encoding="utf-8")
    deferred = src[src.index('log.warning("BUILD DEFERRED'):]
    deferred = deferred[:deferred.index(")\n")]
    assert "NETWORK-WIDE TROUBLE" not in deferred, "the deferral line must not read as the banner (daily_summary)"


# ================================================================================ item 2: the scoped rerun, end to end
DAY = None


class _Flaky:
    """Network trouble on the first run; reads tx_count on the rerun."""
    calls = {"n": 0}

    def run(self, projects, window_days, out):
        _Flaky.calls["n"] += 1
        if _Flaky.calls["n"] == 1:
            out.fail("flaky", "Ethereum", "HTTPSConnectionPool(host='x'): Max retries exceeded (connection reset)", 1)
            return
        from fetch.base import point
        out.add(point("Ethereum", "tx_count", 9.0, "flaky", 2, DAY), "flaky", "Ethereum", "read", 2)


class _Gated:
    """A once-a-day read: due() on the first run only (its mark is committed after the store write)."""
    reads = {"n": 0}

    def run(self, projects, window_days, out):
        from fetch.base import point, today
        from fetch.logcache import DailyChecks
        d = DailyChecks()
        key, t = "gated:Ethereum:fees_usd", today().date().isoformat()
        if not d.due(key, t):
            out.mark_current("gated", "Ethereum", "fees_usd", "read today already", 1)
            return
        _Gated.reads["n"] += 1
        out.add(point("Ethereum", "fees_usd", 100.0, "gated", 1, DAY), "gated", "Ethereum", "read", 1)
        d.done(key, t)


class _Every:
    """Read on every run, the same answer each time (its source did not move): tx_count on the same day as _Flaky's (a
    tier-2 read), declared FIRST in tier order, so it wins that collision in a full rerun (the collision guard)."""

    def run(self, projects, window_days, out):
        from fetch.base import point
        out.add(point("Ethereum", "tx_count", 7.0, "every", 1, DAY), "every", "Ethereum", "read", 1)
        out.add(point("Ethereum", "active_addresses", 55.0, "every", 1, DAY), "every", "Ethereum", "read", 1)


def _world(monkeypatch, tmp_path):
    global DAY
    import fetch
    from fetch.base import today
    DAY = today() - pd.Timedelta(days=1)
    monkeypatch.setenv("TOKEN_METRICS_LOGCACHE", str(tmp_path / "logscan"))
    monkeypatch.delenv("TOKEN_METRICS_DAILY_CHECKS", raising=False)     # conftest runs every check: here, as live
    monkeypatch.setattr(fetch, "TIER_ORDER", [("every", 1, lambda c: _Every()), ("flaky", 2, lambda c: _Flaky()),
                                              ("gated", 1, lambda c: _Gated()),
                                              ("noise1", 1, lambda c: _Fails("noise1")),
                                              ("noise2", 1, lambda c: _Fails("noise2")),
                                              ("noise3", 1, lambda c: _Fails("noise3"))])
    _Flaky.calls["n"] = 0
    _Gated.reads["n"] = 0


class _Fails:
    """Three more sources with network trouble on the first run (the banner needs four), fine on the rerun."""
    seen: dict = {}

    def __init__(self, name):
        self.name = name

    def run(self, projects, window_days, out):
        n = _Fails.seen[self.name] = _Fails.seen.get(self.name, 0) + 1
        if n == 1:
            out.fail(self.name, "Ethereum", "Read timed out (connection)", 1)


def _one_run(db, plan=None, keep=True):
    """token_metrics' own sequence around fetch_all: defer marks, fetch, upsert, commit (marks after the store)."""
    import fetch
    import store as sm
    from fetch.logcache import DailyChecks
    import token_metrics as tm
    st = sm.Store(db)
    DailyChecks.defer()
    out = fetch.fetch_all([config.PROJECT_BY_NAME["Ethereum"]], 30, prior_values=st.latest_values(),
                          stored_long=st.load_long(), sources=plan["rerun"] if plan else None,
                          replay=plan["replay"] if plan else None, keep_tier_outputs=keep)
    st.upsert(out.frame())
    marks = DailyChecks.pending()
    DailyChecks.commit(verify=tm._mark_stored(out.frame()))
    rows = st.conn.execute("SELECT date, project, metric, value, source, tier FROM metrics ORDER BY 1, 2, 3").fetchall()
    st.close()
    return out, marks, rows


def test_2_the_scoped_rerun_stores_what_a_full_rerun_stores(monkeypatch, tmp_path):
    import token_metrics as tm
    _world(monkeypatch, tmp_path)
    _Fails.seen.clear()
    db0 = tmp_path / "first.db"
    out, marks, _rows = _one_run(db0)
    assert any("NETWORK-WIDE TROUBLE" in ln for ln in tm.run_banner(out.log))
    plan, why = tm.rerun_plan(out, "RUN1", [config.PROJECT_BY_NAME["Ethereum"]], marks, DailyChecks_dropped())
    assert why == "" and plan["rerun"] == ["flaky", "noise1", "noise2", "noise3"], plan["rerun"]
    assert set(plan["replay"]) == {"every", "gated"}
    # the gated tier's rows are covered by its committed mark (a same-day rerun skips them): nothing of it is replayed
    assert plan["replay"]["gated"][1].frames == []
    assert sum(len(f) for f in plan["replay"]["every"][1].frames) == 2
    logs = tmp_path / "logscan"
    shutil.copytree(logs, tmp_path / "logscan_first")
    # (a) the FULL rerun: every tier again, on a copy of the store and of the marks
    shutil.copy(db0, tmp_path / "full.db")
    _out_full, _m, full_rows = _one_run(tmp_path / "full.db", keep=False)
    assert _Gated.reads["n"] == 1, "the full rerun's gated tier read nothing (its mark)"
    # (b) the SCOPED rerun, from the same store and marks
    shutil.rmtree(logs)
    shutil.copytree(tmp_path / "logscan_first", logs)
    _Fails.seen = {k: 1 for k in _Fails.seen}
    _Flaky.calls["n"] = 1
    shutil.copy(db0, tmp_path / "scoped.db")
    plan2 = pickle.loads(pickle.dumps(plan))                 # as the rerun reads it back from logs/rerun/<run id>.pkl
    out_s, _m2, scoped_rows = _one_run(tmp_path / "scoped.db", plan=plan2, keep=False)
    assert scoped_rows == full_rows, (scoped_rows, full_rows)
    tx = [r for r in scoped_rows if r[2] == "tx_count"]
    assert [r[3] for r in tx] == [7.0], "the replayed tier keeps its tier-order win, as in the full rerun"
    assert any("[replayed from run RUN1" in e.message for e in out_s.log if e.source == "every")


def DailyChecks_dropped():
    from fetch.logcache import DailyChecks
    return DailyChecks.last_dropped


def test_2_without_the_replay_the_collision_would_differ(monkeypatch, tmp_path):
    """Why the untroubled every-run tiers are replayed rather than left out: _Every wins tx_count over _Flaky in a full
    rerun (tier order); a rerun of _Flaky alone would store _Flaky's figure."""
    import token_metrics as tm
    _world(monkeypatch, tmp_path)
    _Fails.seen.clear()
    db0 = tmp_path / "first.db"
    out, marks, _rows = _one_run(db0)
    plan, _why = tm.rerun_plan(out, "RUN1", [config.PROJECT_BY_NAME["Ethereum"]], marks, [])
    _Fails.seen = {k: 1 for k in _Fails.seen}
    _Flaky.calls["n"] = 1
    shutil.copy(db0, tmp_path / "bare.db")
    bare = dict(plan, replay={})
    _o, _m, rows = _one_run(tmp_path / "bare.db", plan=bare, keep=False)
    assert [r[3] for r in rows if r[2] == "tx_count"] == [9.0]


def test_2_timed_out_failed_and_unkept_mark_tiers_are_read_again_and_a_foreign_banner_source_leaves_no_plan():
    import token_metrics as tm
    from fetch.base import FetchOutput, LogEntry
    def sub(*entries):
        return FetchOutput(log=list(entries))
    out = FetchOutput(log=[])
    out.tier_outputs = [("t_net", 1, sub(_e("t_net", "failed", "connection refused")), 1.0, False),
                        ("t_to", 1, sub(_e("t_to", "failed", "TIER TIMED OUT after 9s CAUSE: CODE")), 9.0, True),
                        ("t_fail", 1, sub(_e("t_fail", "failed", "HTTP 404")), 1.0, False),
                        ("t_mark", 1, sub(_e("t_mark", "ok", "read")), 1.0, False),
                        ("t_ok", 1, sub(_e("t_ok", "ok", "read")), 1.0, False)]
    out.log = [e for _n, _t, s, _x, _y in out.tier_outputs for e in s.log]
    marks = [(Path("f"), "t_mark:Ethereum:fees_usd", "2026-12-08", "t_mark")]
    plan, why = tm.rerun_plan(out, "R", [config.PROJECT_BY_NAME["Ethereum"]], marks, ["t_mark:Ethereum:fees_usd"])
    assert plan["why"] == {"t_net": "network trouble", "t_to": "timed out", "t_fail": "a failed read",
                           "t_mark": "a daily mark not kept"}
    assert list(plan["replay"]) == ["t_ok"]
    out.log.append(LogEntry("alchemy_usage", None, 0, "failed", "connection to the usage API refused", 2))
    plan, why = tm.rerun_plan(out, "R", [config.PROJECT_BY_NAME["Ethereum"]], marks, [])
    assert plan is None and "alchemy_usage" in why


def test_2_a_plan_is_refused_on_another_day_scope_or_adapter_code(monkeypatch, tmp_path):
    import logging
    import token_metrics as tm
    import fetch
    proj = [config.PROJECT_BY_NAME["Ethereum"]]
    good = {"version": 1, "date": fetch.today().date().isoformat(), "run_id": "R", "projects": ["Ethereum"],
            "rerun": ["a"], "why": {"a": "network trouble"}, "replay": {}, "adapters": tm._adapter_hashes(), "tiers": 2}
    log = logging.getLogger("t")
    for change, expect in (({}, True), ({"date": "2026-01-01"}, False), ({"projects": ["Aave"]}, False),
                           ({"adapters": {"x": "y"}}, False), ({"version": 2}, False)):
        f = tmp_path / "p.pkl"
        f.write_bytes(pickle.dumps({**good, **change}))
        assert (tm.load_rerun_plan(f, proj, log) is not None) is expect, change
    assert tm.load_rerun_plan(tmp_path / "missing.pkl", proj, log) is None


def test_2_the_plan_is_kept_and_named_for_the_daily_run(monkeypatch, tmp_path):
    import token_metrics as tm
    from fetch.base import FetchOutput
    monkeypatch.setattr(tm, "RERUN_DIR", tmp_path / "rerun")
    out = FetchOutput()
    out.tier_outputs = [("t_net", 1, FetchOutput(log=[_e("t_net", "failed", "connection refused")]), 1.0, False),
                        ("t_ok", 1, FetchOutput(log=[_e("t_ok", "ok", "read")]), 1.0, False)]
    out.log = [_e("t_net", "failed", "connection refused")]
    lines = tm.write_rerun_plan(out, "20261208T104500Z", [config.PROJECT_BY_NAME["Ethereum"]], [], [], None)
    assert lines[0].startswith("RERUN SCOPE: 1 of 2 tier(s) read again on a rerun (network trouble: t_net)")
    assert lines[1] == f"RERUN PLAN: {tmp_path / 'rerun' / '20261208T104500Z.pkl'}"
    assert pickle.loads((tmp_path / "rerun" / "20261208T104500Z.pkl").read_bytes())["rerun"] == ["t_net"]


def test_2_the_daily_run_passes_the_plan_defers_the_build_and_builds_once():
    run = PS[PS.index("# 2. The run, rerun ONCE"):PS.index("# 2b. NEAR's still-unvested lockups")]
    assert '$run = Invoke-Step "token_metrics" @("token_metrics.py", "--prime-tail", "--defer-build-on-trouble")' in run
    assert '[regex]::Match($run[1], "BUILD DEFERRED for run (\\S+):")' in run
    assert '[regex]::Match($run[1], "RERUN PLAN: ([^\\r\\n]+)")' in run
    assert 'if ($RerunPlan) { $rerunArgs += @("--rerun-plan", $RerunPlan) }' in run
    assert '$rerunArgs = @("token_metrics.py", "--prime-tail")' in run, "the rerun never defers: it builds"
    assert run.index("$run = Invoke-Step \"token_metrics (rerun)\" $rerunArgs") < run.index("if (-not $Built) {")
    assert '[void](Invoke-Step "workbook build" @("token_metrics.py", "--build-run", $DeferredRun, "--prime-tail"))' in run
    assert '"workbook build" = 45' in PS
    lim = _fn("Get-StepLimit(")
    assert '($label -ne "workbook build")' in lim, "the deferred build may use the closing steps' reserve"


def test_2_build_run_and_the_new_flags_parse():
    import token_metrics as tm
    a = tm.parse_args(["--build-run", "20261208T104500Z", "--prime-tail"])
    assert a.build_run == "20261208T104500Z" and a.prime_tail and not a.rerun_plan
    a = tm.parse_args(["--rerun-plan", "logs/rerun/x.pkl", "--prime-tail"])
    assert a.rerun_plan == "logs/rerun/x.pkl" and not a.defer_build_on_trouble
    with pytest.raises(SystemExit):
        tm.parse_args(["--build-run", "R", "--no-fetch"])


# ======================================================================== item 3: one evaluated build for the tail
def _tiny_store(path):
    import store as sm
    st = sm.Store(path)
    st.upsert(pd.DataFrame([{"date": "2026-12-01", "project": "Aave", "metric": "price_usd", "value": 1.0,
                             "source": "x", "tier": 1}]))
    st.close()


def test_3_the_cache_key_moves_with_every_input(monkeypatch, tmp_path):
    import credibility_report as cr
    db = tmp_path / "metrics.db"
    _tiny_store(db)
    k0 = cr._cache_key(str(db), None, False, None, False)
    assert cr._cache_key(str(db), None, False, None, False) == k0
    import store as sm
    st = sm.Store(db)
    st.upsert(pd.DataFrame([{"date": "2026-12-02", "project": "Aave", "metric": "price_usd", "value": 1.0,
                             "source": "x", "tier": 1}]))
    st.close()
    k1 = cr._cache_key(str(db), None, False, None, False)
    assert k1 != k0, "a write to the store"
    monkeypatch.setitem(cr._CODE_FP, "fp", "another code")
    assert cr._cache_key(str(db), None, False, None, False) != k1, "a change of code or config"
    monkeypatch.setitem(cr._CODE_FP, "fp", cr._code_fingerprint_now())
    assert cr._cache_key(str(db), None, False, pd.Timestamp("2026-12-01"), False) != k1, "another as-of"
    assert cr._cache_key(str(db), None, True, None, False) != k1, "another evaluator"


def test_3_every_input_file_is_in_the_code_fingerprint(monkeypatch):
    import credibility_report as cr
    names = {str(p.relative_to(ROOT)) for p in cr._input_files(ROOT) if ROOT in p.parents}
    for must in ("config.py", "build_workbook.py", "reader.py", "xlcalc.py", "credibility.py", "SPEC.md",
                 "manual_overrides.csv", "manual_references.csv", "independent_references.csv", "sources.yaml",
                 "fetch/__init__.py", "projects/aave.yaml", "tests/fixtures/frozen_moves_r22.json",
                 "etf_dat_holdings.json", "phase2_attributes.json"):
        assert must in names, must
    assert not any(n.startswith(("logs/", "snapshots/", ".cache/")) or n.startswith("metrics.db")
                   or n in ("token_metrics.xlsx", "coverage_audit.csv", "wiring.json") for n in names)
    assert not any(n.startswith("tests/") and not n.startswith("tests/fixtures/") for n in names)
    monkeypatch.setenv("TOKEN_METRICS_STORE_VALUES", "0")
    assert cr._code_fingerprint_now() != cr._code_fingerprint(), "a TOKEN_METRICS_ setting steers the build"


def _fake_build(calls, mutate=None):
    def build(st, path, asof=None, only=None, **k):
        calls.append(str(path))
        import openpyxl
        import build_workbook as bw
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Credibility"
        ws.cell(5, 1, "ALL")
        ws.cell(7, 1, "Project")
        ws.cell(7, 2, "Tab")
        ws.cell(8, 1, "Aave")
        ws.cell(8, 11, "PASS")
        wb.save(path)
        bw.CREDIBILITY_ROWS[:] = [{"project": "Aave", "id": "r1"}]
        bw._HEADLINE_CELLS[:] = [("Aave", "A1 Infrastructure", "B5")]
        if mutate:
            mutate()
        return path
    return build


def test_3_one_build_serves_the_reports_history_gaps_and_the_snapshot(monkeypatch, tmp_path):
    import build_workbook as bw
    import credibility_report as cr
    import store as sm
    db = tmp_path / "metrics.db"
    _tiny_store(db)
    monkeypatch.setattr(sm, "DB_PATH", db)
    calls = []
    monkeypatch.setattr(bw, "build_workbook", _fake_build(calls))
    monkeypatch.delenv("TOKEN_METRICS_FRESH_EVAL", raising=False)
    rows, summary, tab, used = cr.evaluated(None)
    assert len(calls) == 1 and rows == [{"project": "Aave", "id": "r1"}] and tab[0][10] == "PASS"
    assert cr.evaluated(None)[2] == tab and len(calls) == 1, "the second report reads the first's evaluation"
    got = cr.shared_build(used)
    assert got is not None and got["headline_cells"] == [("Aave", "A1 Infrastructure", "B5")]
    assert got["xlsx"][:2] == b"PK" and got["tab"] == tab
    assert cr.shared_build(used - pd.Timedelta(days=1)) is None, "another day's build is not this day's"
    import history_gaps as hg
    wb, asof = hg._build(None)
    assert len(calls) == 1 and wb["Credibility"].cell(8, 11).value == "PASS" and asof == used
    # a write to the store after the evaluation: nobody reuses it
    st = sm.Store(db)
    st.upsert(pd.DataFrame([{"date": "2026-12-03", "project": "Aave", "metric": "price_usd", "value": 2.0,
                             "source": "x", "tier": 1}]))
    st.close()
    assert cr.shared_build(used) is None
    monkeypatch.setenv("TOKEN_METRICS_FRESH_EVAL", "1")
    assert cr.shared_build(used) is None


def test_3_an_evaluation_whose_store_moved_under_it_is_not_kept(monkeypatch, tmp_path):
    import build_workbook as bw
    import credibility_report as cr
    import store as sm
    db = tmp_path / "metrics.db"
    _tiny_store(db)
    monkeypatch.setattr(sm, "DB_PATH", db)
    monkeypatch.delenv("TOKEN_METRICS_FRESH_EVAL", raising=False)

    def write():
        con = sqlite3.connect(db)
        con.execute("INSERT INTO metrics(date, project, metric, value, source, tier, fetched_at) VALUES "
                    "('2026-12-04', 'Aave', 'price_usd', 3.0, 'x', 1, 'now')")
        con.commit()
        con.close()
    calls = []
    monkeypatch.setattr(bw, "build_workbook", _fake_build(calls, mutate=write))
    cr.evaluated(None)
    assert not Path(str(db) + ".credibility.pkl").exists()


def test_3_export_snapshot_uses_the_shared_evaluation(monkeypatch, tmp_path):
    import export_snapshot as es
    import credibility_report as cr
    import store as sm
    db = tmp_path / "metrics.db"
    _tiny_store(db)
    monkeypatch.setattr(sm, "DB_PATH", db)
    seen = {}

    def shared(asof):
        import openpyxl
        wb = openpyxl.Workbook()
        wb.active.title = "Data"
        f = tmp_path / "w.xlsx"
        wb.save(f)
        return {"xlsx": f.read_bytes(), "rows": [{"project": "Aave"}], "tab": [["Aave"] + [""] * 9 + ["PASS", ""]],
                "headline_cells": [("Aave", "A1", "B5")], "asof": asof}
    monkeypatch.setattr(cr, "shared_build", shared)
    import build_workbook as bw
    monkeypatch.setattr(bw, "build_workbook", lambda *a, **k: pytest.fail("built again"))
    monkeypatch.setattr(es, "snapshot_rows", lambda wb, v, rows, tab, heads, asof: seen.update(
        rows=rows, tab=tab, heads=heads) or [{"project": "Aave", "asof": str(asof.date())}])
    assert es.main(["--out", str(tmp_path / "snaps")]) == 0
    assert seen == {"rows": [{"project": "Aave"}], "tab": [["Aave"] + [""] * 9 + ["PASS", ""]],
                    "heads": [("Aave", "A1", "B5")]}


def test_3_the_run_primes_the_tail_beside_its_own_build():
    src = (ROOT / "token_metrics.py").read_text(encoding="utf-8")
    for at in ("        prime = _start_prime(args, log)\n        build_workbook(st, AUDIT_WORKBOOK, asof=asof",
               "    prime = _start_prime(args, log)\n    build_workbook(st, AUDIT_WORKBOOK, run_id=run_id"):
        assert at in src, at
    assert '[sys.executable, str(ROOT / "credibility_report.py"), "--prime"]' in src and "env=_START_ENV" in src
    assert src.count("_finish_prime(prime, log)") == 3


def test_2_the_run_defers_its_build_keeps_the_plan_and_the_rerun_reads_only_the_plan(monkeypatch, tmp_path):
    """token_metrics._main end to end, the fetch and the build faked: the troubled run defers its build and names its
    plan; the rerun hands fetch_all the plan's tiers and replay and builds once; --build-run builds with the run's id."""
    import logging
    import fetch
    import store as sm
    import token_metrics as tm
    from fetch.base import FetchOutput, LogEntry
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOKEN_METRICS_LOGCACHE", str(tmp_path / "logscan"))
    monkeypatch.setattr(sm, "DB_PATH", tmp_path / "metrics.db")
    monkeypatch.setattr(tm, "RERUN_DIR", tmp_path / "rerun")
    monkeypatch.setattr(tm, "run_catch_up", lambda *a, **k: None)
    monkeypatch.setattr(tm, "read_pyth_stocks", lambda *a, **k: 0)
    monkeypatch.setattr(tm, "_alchemy_report", lambda *a, **k: ("", None))
    monkeypatch.setattr(tm, "apply_run_cleanups", lambda *a, **k: [])
    monkeypatch.setattr(tm, "_highlights_report", lambda log: None)
    monkeypatch.setattr(fetch, "refresh_changed_adapters", lambda **k: [])
    builds, calls = [], []
    monkeypatch.setattr(tm, "build_workbook", lambda st, path, **k: builds.append(k))
    trouble = [LogEntry(f"t{i}", "Ethereum", 0, "failed", "Read timed out (connection)", 1) for i in range(4)]

    def fake_fetch_all(projects, window, **k):
        calls.append(k)
        out = FetchOutput()
        if len(calls) == 1:
            out.log = list(trouble) + [LogEntry("t_ok", "Ethereum", 1, "ok", "read", 1)]
            out.tier_outputs = [(f"t{i}", 1, FetchOutput(log=[trouble[i]]), 1.0, False) for i in range(4)] + [
                ("t_ok", 1, FetchOutput(log=[out.log[-1]]), 1.0, False)]
        return out
    monkeypatch.setattr(fetch, "fetch_all", fake_fetch_all)
    log = logging.getLogger("t")
    lines = []
    monkeypatch.setattr(log, "warning", lambda msg, *a: lines.append(msg % a if a else msg))
    sm.Store(tmp_path / "metrics.db").close()
    assert tm._main(tm.parse_args(["--all", "--defer-build-on-trouble"]), log) == 0
    assert builds == [], "the troubled run left its build to the rerun"
    assert calls[0]["keep_tier_outputs"] is True and calls[0]["sources"] is None
    deferred = next(ln for ln in lines if ln.startswith("BUILD DEFERRED for run "))
    plan_line = next(ln for ln in lines if ln.startswith("RERUN PLAN: "))
    assert "RERUN SCOPE: 4 of 5 tier(s) read again on a rerun (network trouble: t0, t1, t2, t3)" in "\n".join(lines)
    assert tm._main(tm.parse_args(["--all", "--rerun-plan", plan_line[len("RERUN PLAN: "):]]), log) == 0
    assert calls[1]["sources"] == ["t0", "t1", "t2", "t3"] and list(calls[1]["replay"]) == ["t_ok"]
    assert len(builds) == 1 and builds[0]["run_id"], "the rerun builds once"
    run_id = deferred.split()[4].rstrip(":")
    assert tm._main(tm.parse_args(["--build-run", run_id]), log) == 0
    assert builds[-1]["run_id"] == run_id and len(calls) == 2, "--build-run fetches nothing"


# ================================================================ item 3: the two hot spots of a build, worked out once
def test_3_the_measuring_point_memo_gives_the_same_answer_and_follows_configs_markers(monkeypatch):
    from fetch import base
    srcs = ["chain:ethereum:burn_dead:PARTIAL", "chain:base:minter[tail@21bps]", "pendle_latent:claim()@21345678",
            "defillama:fees [dropped: 2 days]", "derived:utc-day:burn", "chain:ethereum:burn_dead:delta[span=3d]", ""]
    for s in srcs * 2:
        assert base._measuring_point(s) == base._measuring_point_now(s), s
    assert base._measuring_point("chain:x:PARTIAL") == "chain:x"
    monkeypatch.setattr(config, "SOURCE_MARKERS", tuple(m for m in config.SOURCE_MARKERS if m != "PARTIAL"))
    assert base._measuring_point("chain:x:PARTIAL") == "chain:x:PARTIAL", "a rebound marker list is honoured at once"


def test_3_the_secret_list_follows_every_change_to_the_environment(monkeypatch):
    from fetch import base
    monkeypatch.setenv("R44SP_API_KEY", "abcdefghijkl")
    assert base.redact("x abcdefghijkl y") == "x *** y"
    monkeypatch.setenv("R44SP_API_KEY", "zzzzzzzzzzzz")
    assert base.redact("x abcdefghijkl y") == "x abcdefghijkl y" and base.redact("zzzzzzzzzzzz") == "***"
    monkeypatch.delenv("R44SP_API_KEY")
    assert base.redact("zzzzzzzzzzzz") == "zzzzzzzzzzzz"
    assert base._env_secrets() == base._env_secrets_now()
