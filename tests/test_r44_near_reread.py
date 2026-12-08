"""
tests/test_r44_near_reread.py — R44 C11 (Jake 2026-12-08): Near Intents and Perps are re-read whole on every read, like
the DefiLlama fee family (D5-0), so a day DefiLlama restates is written over. No network.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from fetch.base import tidy, today, window  # noqa: E402

NEAR_SERIES = ("intents_revenue_usd", "intents_fees_usd", "near_perps_revenue_usd", "near_perps_fees_usd")


def _days(n):
    end = today()
    return [(end - pd.Timedelta(days=i), 1000.0 + i) for i in range(n)]


def test_near_series_are_named():
    assert {("Near", m) for m in NEAR_SERIES} == set(config.DEFILLAMA_REREAD_SERIES)


def test_window_keeps_every_day_for_near_intents_and_perps():
    for m, slug in zip(NEAR_SERIES, ("near-intents", "near-intents", "near-perps", "near-perps")):
        df = tidy(_days(200), "Near", m, f"defillama:{slug}", 1)
        assert len(window(df, 30)) == 200, m


def test_other_component_series_still_trimmed():
    # a component series not named (Pendle Boros) keeps the 30-day window: the change is scoped to Near
    df = tidy(_days(200), "Pendle", "boros_fees_usd", "defillama:boros", 1)
    assert len(window(df, 30)) < 200
    # the same metric name under another project is not swept in
    df = tidy(_days(200), "Ether.fi", "intents_revenue_usd", "defillama:x", 1)
    assert not config.defillama_reread("Ether.fi", "intents_revenue_usd", "defillama:x")


def test_fee_family_unchanged():
    assert config.defillama_reread("Pyth", "revenue_usd", "defillama")
    assert not config.defillama_reread("Pyth", "revenue_usd", "defillama:pyth")   # as before: source exactly defillama
    assert not config.defillama_reread("Near", "intents_revenue_usd", "nearblocks")


def test_restatement_logged_for_near_intents():
    import token_metrics
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE metrics (date TEXT, project TEXT, metric TEXT, value REAL, source TEXT)")
    conn.execute("INSERT INTO metrics VALUES ('2026-10-01', 'Near', 'intents_revenue_usd', 100000, 'defillama:near-intents')")

    class _St:
        pass
    st = _St()
    st.conn = conn
    frame = pd.DataFrame({"date": [pd.Timestamp("2026-10-01")], "project": ["Near"], "metric": ["intents_revenue_usd"],
                          "value": [150000.0], "source": ["defillama:near-intents"]})
    lines = token_metrics.restatement_lines(st, frame)
    assert len(lines) == 1 and "intents_revenue_usd 2026Q4" in lines[0][1] and "+50.0%" in lines[0][1]
