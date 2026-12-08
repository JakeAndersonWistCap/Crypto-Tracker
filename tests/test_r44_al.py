"""
tests/test_r44_al.py — R44 lane AL (Jake 2026-12-08, item E.15): Solana's P2P transfer volume from Allium's Explorer API
(solana.assets.transfers). Mocked HTTP only: no test reaches Allium, and no test uses a real key.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from fetch import allium  # noqa: E402
from fetch.base import FetchOutput, redact  # noqa: E402

FAKE_KEY = "allium-test-key-0123456789abcdef"


class _Http:
    """Answers the Explorer API's calls from a script; records every call (url, body, headers)."""

    def __init__(self, rows=None, statuses=("queued", "running", "success"), query_id="q-123"):
        self.rows = rows or []
        self.statuses = list(statuses)
        self.query_id = query_id
        self.calls = []

    def post(self, url, json_body=None, headers=None, deadline=None):
        self.calls.append(("POST", url, json_body, dict(headers or {})))
        if url.endswith("/queries"):
            return {"query_id": self.query_id}
        if url.endswith("/run-async"):
            return {"run_id": "run-9"}
        if url.endswith("/cancel"):
            return {}
        raise AssertionError(url)

    def get(self, url, params=None, headers=None, deadline=None):
        self.calls.append(("GET", url, params, dict(headers or {})))
        if url.endswith("/status"):
            return self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        if url.endswith("/results"):
            return {"sql": "...", "data": self.rows, "meta": {"columns": []}}
        raise AssertionError(url)


def _row(day, sol=1.0e9, spl=2.5e9, last="23:59:59.400", unpriced=0):
    return {"DAY": day, "SOL_USD": sol, "SPL_USD": spl, "N_SOL": 10, "N_SPL": 20, "N_SOL_UNPRICED": unpriced,
            "N_SPL_LEFT_OUT": 5, "LAST_TS": f"{day}T{last}"}


def _reader(tmp_path, http, key=FAKE_KEY, stored=None):
    return allium.AlliumSolanaP2P(stored_long=stored, http=http, key=key, state_path=tmp_path / "state.json",
                                  sleep=lambda s: None)


@pytest.fixture(autouse=True)
def _no_env_query_id(monkeypatch):
    monkeypatch.delenv("ALLIUM_P2P_QUERY_ID", raising=False)


# --- the route --------------------------------------------------------------------------------------------------------
def test_the_explorer_workflow_create_run_poll_results_with_the_header_and_user_agent(tmp_path):
    http = _Http(rows=[_row("2026-12-01"), _row("2026-12-02")])
    values, detail, unknown, n = _reader(tmp_path, http).read("2026-12-01", "2026-12-02")
    urls = [(c[0], c[1].replace(config.ALLIUM_SOLANA_P2P["api"], "")) for c in http.calls]
    assert urls == [("POST", "/queries"), ("POST", "/queries/q-123/run-async"),
                    ("GET", "/query-runs/run-9/status"), ("GET", "/query-runs/run-9/status"),
                    ("GET", "/query-runs/run-9/status"), ("GET", "/query-runs/run-9/results")]
    assert config.ALLIUM_SOLANA_P2P["api"] == "https://api.allium.so/api/v1/explorer"
    for c in http.calls:
        assert c[3]["X-API-KEY"] == FAKE_KEY and c[3]["User-Agent"] == "token-metrics-check/1.0"
    create = http.calls[0][2]
    assert "solana.assets.transfers" in create["config"]["sql"] and "{{d0}}" in create["config"]["sql"]
    assert http.calls[1][2]["parameters"] == {"d0": "2026-12-01", "d1": "2026-12-02"}
    assert n == 2 and values == {"2026-12-01": 3.5e9, "2026-12-02": 3.5e9} and not unknown
    assert detail["2026-12-01"]["sol_usd"] == 1.0e9


def test_the_saved_query_is_created_once_for_the_same_sql(tmp_path):
    http = _Http(rows=[_row("2026-12-01")])
    r = _reader(tmp_path, http)
    r.read("2026-12-01", "2026-12-01")
    r.read("2026-12-01", "2026-12-01")
    assert sum(1 for c in http.calls if c[1].endswith("/queries")) == 1


def test_a_query_id_in_env_is_used_and_nothing_is_created(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLIUM_P2P_QUERY_ID", "q-env")
    http = _Http(rows=[_row("2026-12-01")])
    _reader(tmp_path, http).read("2026-12-01", "2026-12-01")
    assert not any(c[1].endswith("/queries") for c in http.calls)
    assert any(c[1].endswith("/queries/q-env/run-async") for c in http.calls)


def test_a_bad_window_is_refused_before_any_call(tmp_path):
    http = _Http()
    with pytest.raises(allium.AlliumError):
        _reader(tmp_path, http).run_sql("2026-12-01'; drop", "2026-12-02")
    assert not http.calls


def test_a_failed_run_and_an_overlong_run_raise_and_the_overlong_one_is_cancelled(tmp_path, monkeypatch):
    with pytest.raises(allium.AlliumError, match="ended failed"):
        _reader(tmp_path, _Http(statuses=("failed",))).run_sql("2026-12-01", "2026-12-01")
    t = [0.0]
    http = _Http(statuses=("running",))
    r = allium.AlliumSolanaP2P(http=http, key=FAKE_KEY, state_path=tmp_path / "s.json",
                               sleep=lambda s: t.__setitem__(0, t[0] + s), clock=lambda: t[0])
    with pytest.raises(allium.AlliumError, match="cancelled"):
        r.run_sql("2026-12-01", "2026-12-01")
    assert http.calls[-1][1].endswith("/query-runs/run-9/cancel")


# --- unknown stays unknown --------------------------------------------------------------------------------------------
def test_unknown_days_stay_unknown_never_zero():
    rows = [_row("2026-12-01"),
            _row("2026-12-02", last="21:10:00"),                     # still landing
            _row("2026-12-03", unpriced=4),                          # native SOL without a price
            _row("2026-12-04", spl=None)]                            # a leg that is not a number
    values, detail, unknown = allium.parse_days(rows, "2026-12-01", "2026-12-05")
    assert values == {"2026-12-01": 3.5e9}
    assert set(unknown) == {"2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05"}
    assert "incomplete" in unknown["2026-12-02"] and "without a USD price" in unknown["2026-12-03"]
    assert "no row" in unknown["2026-12-05"]
    assert 0 not in values.values() and "2026-12-05" not in values


def test_pieces_are_consecutive_and_cut_to_the_chunk():
    days = [str(d.date()) for d in pd.date_range("2026-08-26", "2026-09-12")] + ["2026-09-20"]
    assert allium.pieces(days, 7) == [("2026-08-26", "2026-09-01"), ("2026-09-02", "2026-09-08"),
                                      ("2026-09-09", "2026-09-12"), ("2026-09-20", "2026-09-20")]


# --- the gate and the missing key ------------------------------------------------------------------------------------
def test_the_tier_is_gated_until_jake_approves_nothing_called_nothing_stored(tmp_path):
    assert config.ALLIUM_SOLANA_P2P["approved"] is None
    assert "Solana" in config.PROJECT_BY_NAME and "p2p_transfer_volume_usd" not in \
        config.PROJECT_BY_NAME["Solana"].get("series_handover", {})
    http, out = _Http(rows=[_row("2026-12-01")]), FetchOutput()
    _reader(tmp_path, http).run([{"name": "Solana"}], None, out)
    assert not http.calls and out.frame().empty
    (e,) = out.log
    assert e.status == "skipped" and "GATED" in e.message and "ALLIUM_API_KEY is set" in e.message
    assert FAKE_KEY not in e.message


def test_approved_but_no_key_skips_with_a_clear_line_not_an_error_not_a_zero(tmp_path, monkeypatch):
    monkeypatch.setitem(config.ALLIUM_SOLANA_P2P, "approved", {"by": "test", "on": "2026-12-09"})
    http, out = _Http(), FetchOutput()
    _reader(tmp_path, http, key="").run([{"name": "Solana"}], None, out)
    assert not http.calls and out.frame().empty
    (e,) = out.log
    assert e.status == "skipped" and "ALLIUM_API_KEY is NOT set" in e.message


def test_approved_the_tier_reads_the_oldest_missing_days_from_the_handover_and_stores_only_known_days(tmp_path,
                                                                                                       monkeypatch):
    monkeypatch.setitem(config.ALLIUM_SOLANA_P2P, "approved", {"by": "test", "on": "2026-12-09"})
    stored = pd.DataFrame({"date": pd.to_datetime(["2026-08-25", "2026-08-26"]), "project": "Solana",
                           "metric": "p2p_transfer_volume_usd", "value": [1.0, 2.0],
                           "source": ["artemis:p2p_transfer_volume (CSV export, Jake 2026-11-30)",
                                      config.ALLIUM_SOLANA_P2P["source_label"]], "tier": [5, 1]})
    http = _Http(rows=[_row("2026-08-27"), _row("2026-08-28", last="12:00:00")])
    out = FetchOutput()
    _reader(tmp_path, http, stored=stored).run([{"name": "Solana"}], None, out, now=pd.Timestamp("2026-09-10"))
    runs = [c for c in http.calls if c[1].endswith("/run-async")]
    assert [c[2]["parameters"] for c in runs] == [{"d0": "2026-08-27", "d1": "2026-09-02"},
                                                  {"d0": "2026-09-03", "d1": "2026-09-09"}]
    f = out.frame()
    assert list(f["date"].dt.strftime("%Y-%m-%d").unique()) == ["2026-08-27"]
    assert set(f["metric"]) == {"p2p_transfer_volume_usd"} and set(f["source"]) == {
        config.ALLIUM_SOLANA_P2P["source_label"]}
    assert (f["value"] == 3.5e9).all()


def test_the_handover_is_declared_only_on_approval(monkeypatch):
    monkeypatch.setitem(config.ALLIUM_SOLANA_P2P, "approved", None)
    assert config.apply_allium_p2p_handover() is False
    sh = config.PROJECT_BY_NAME["Solana"]["series_handover"]
    monkeypatch.setitem(config.ALLIUM_SOLANA_P2P, "approved", {"by": "Jake, test", "on": "2026-12-09"})
    monkeypatch.delitem(sh, "p2p_transfer_volume_usd", raising=False)
    try:
        assert config.apply_allium_p2p_handover() is True
        h = sh["p2p_transfer_volume_usd"]
        assert h["handover_on"] == "2026-08-26" and h["ordered_points"][0].startswith("artemis:")
        assert h["ordered_points"][1] == config.ALLIUM_SOLANA_P2P["source_label"]
    finally:
        sh.pop("p2p_transfer_volume_usd", None)


def test_the_handover_day_follows_artemis_last_day():
    last = pd.Timestamp(config.ARTEMIS_SERIES[("Solana", "p2p")]["last_day"])
    assert pd.Timestamp(config.ALLIUM_SOLANA_P2P["handover_on"]) == last + pd.Timedelta(days=1)


# --- the key is never printed -----------------------------------------------------------------------------------------
def test_the_key_never_reaches_a_line(monkeypatch, capsys):
    monkeypatch.setenv("ALLIUM_API_KEY", FAKE_KEY)
    assert FAKE_KEY not in allium.key_line() and "is set" in allium.key_line()
    assert FAKE_KEY not in redact(f"header X-API-KEY: {FAKE_KEY}")
    monkeypatch.delenv("ALLIUM_API_KEY")
    assert "NOT set" in allium.key_line()


# --- the dry run: read-only on the store ------------------------------------------------------------------------------
def test_the_dry_run_prints_allium_beside_artemis_and_writes_nothing(tmp_path):
    db = tmp_path / "metrics.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE metrics (date TEXT, project TEXT, metric TEXT, value REAL, source TEXT, tier INT)")
    con.execute("INSERT INTO metrics VALUES ('2026-08-25', 'Solana', 'p2p_transfer_volume_usd', 3.0e9, "
                "'artemis:p2p_transfer_volume (CSV export, Jake 2026-11-30)', 5)")
    con.commit()
    con.close()
    before = db.read_bytes()
    lines = []
    http = _Http(rows=[_row("2026-08-24"), _row("2026-08-25")])
    n = allium.dry_run("2026-08-24", "2026-08-25", str(db), reader=_reader(tmp_path, http), echo=lines.append)
    text = "\n".join(lines)
    assert n == 2 and db.read_bytes() == before
    assert "2 row(s) returned" in text and "3,000,000,000" in text and "1.167" in text
    assert "written to the store: nothing" in text and FAKE_KEY not in text


def test_the_dry_run_without_a_key_skips(tmp_path):
    lines = []
    assert allium.dry_run("2026-08-24", "2026-08-25", str(tmp_path / "none.db"),
                          reader=_reader(tmp_path, _Http(), key=""), echo=lines.append) == 0
    assert any("SKIPPED" in x for x in lines)


# --- the SQL holds the definition -------------------------------------------------------------------------------------
def test_the_sql_keeps_to_the_p2p_definition():
    sql = allium.sql_text()
    for must in ("FROM solana.assets.transfers", "inner_instruction_index IS NULL",
                 "transfer_type IN ('sol_transfer', 'spl_token_transfer')",
                 "type IN ('transfer', 'transferChecked', 'transferWithSeed')", "from_address <> to_address",
                 "from_address IS NOT NULL", "to_address IS NOT NULL", "is_dex_price = FALSE", "MAX(block_timestamp)"):
        assert must in sql, must


def test_the_tier_is_registered_with_a_budget():
    import fetch
    assert "allium_solana_p2p" in [t[0] for t in fetch.TIER_ORDER]
    assert fetch.TIER_BUDGET_S["allium_solana_p2p"] >= 2 * config.ALLIUM_SOLANA_P2P["run_timeout_s"]
