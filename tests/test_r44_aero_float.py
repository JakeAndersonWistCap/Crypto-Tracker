"""R44 lane CS2, A2-float (Jake 2026-12-08): Aerodrome's free float takes off only what of our components CoinGecko
provably leaves out — the measured veAERO / sAERO locks (the lock component and the issuer stakes) — never the whole
gap.

Jake's three tests: (a) the float is never above CoinGecko's circulating; (b) nothing CoinGecko already leaves out is
subtracted a second time; (c) only lock and wallet sums already measured are used.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_workbook as bw  # noqa: E402
import config  # noqa: E402
import free_float  # noqa: E402

A = "Aerodrome"


def _rows(metric, day, value):
    return pd.DataFrame({"date": [pd.Timestamp(day)], "project": A, "metric": metric, "value": [float(value)],
                         "source": "test:read", "tier": 1, "fetched_at": "2026-12-08T00:00:00Z"})


def _float(monkeypatch, day, reads):
    monkeypatch.setattr(bw, "scoped_projects", lambda: [config.PROJECT_BY_NAME[A]])
    monkeypatch.setattr(config, "RULE_IN_PENDING", {})
    sp = free_float.parts(config.PROJECT_BY_NAME[A])
    groups = {(A, m): _rows(m, day, v) for m, v in reads.items()}
    for m in (*sp["issuer"], *sp["lock"]["add"], *sp["lock"]["less"], *sp["held"]["add"], *sp["held"]["less"]):
        groups.setdefault((A, m), _rows(m, day, 0.0))
    free_float.views(groups, pd.Timestamp(day))
    get = lambda m: float(groups[(A, m)]["value"].iloc[-1])            # noqa: E731
    return get(free_float.FF), get(free_float.C_LOCK), get(free_float.C_ISSUER)


def test_the_cap_is_declared_from_measured_lock_and_wallet_reads_only():
    assert config.float_outside_cap(A) == ("ve_locked_supply_tokens",)                               # (c)
    # the issuer component holds the wallets' liquid AERO less the Velodrome allocation: no reserve inside it
    assert "aero_issuer_held_tokens" in config.RULE_IN[A]["off_float"]
    assert config.DIFFERENCE_VIEWS[(A, "aero_issuer_held_tokens")] == ("noncirculating_holding_tokens",
                                                                       "aero_velo_reserve_tokens")
    assert config.float_outside_order(A) == ("lock", "issuer", "held")
    assert free_float.parts(config.PROJECT_BY_NAME[A])["issuer"] == ("rule_in_off_float_tokens",)
    assert all(not config.float_outside_cap(p) for p in config.INDUSTRY_SWITCHED if p != A)


def test_new_token_2026_11_17_the_issuer_liquid_comes_off(monkeypatch):
    """AERO_RULE_READ: CoinGecko 724,166,549.93; ours 2,141,501,028.60. sAERO 1,078,003,471.89 (veAERO.supply() on the
    new token; the issuer's 503,094,190.55 among them); the issuer's liquid 37,810,154.01. The legacy locks sit in the
    reserves, in none of our components. The float is CoinGecko less the issuer's liquid: 686,356,395.92 (was
    724,166,549.93)."""
    R = config.AERO_RULE_READ
    locks = 1_078_003_471.89
    issuer_stake = 503_094_190.55
    liquid = R["off_float"]["issuer liquid"]
    cg = R["references"]["coingecko_aero"][0]
    ff, lock, issuer = _float(monkeypatch, "2026-11-17", {
        "circulating_supply_used": cg, config.own_view_metric(A): R["circulating"],
        "ve_locked_supply_tokens": locks, "filing_managed_lock_tokens": issuer_stake,
        "rule_in_off_float_tokens": liquid + issuer_stake})
    assert ff == pytest.approx(cg - liquid, abs=0.01) == pytest.approx(686_356_395.92, abs=0.01)
    assert lock == pytest.approx(0.0, abs=0.01) and issuer == pytest.approx(liquid, abs=0.01)
    assert ff <= cg                                                                                   # (a)
    # (b): what comes off as outside is exactly the measured locks, never more
    assert (locks - issuer_stake) + (liquid + issuer_stake) - lock - issuer == pytest.approx(locks)


def test_old_token_2026_10_13_unchanged(monkeypatch):
    """The fixture dump: the gap (997,448,542.80, every veAERO lock) is under the cap (veAERO.supply(),
    1,058,042,675.72), so the float is 903,043,091 as before."""
    own, cg = 1_997_645_621.87, 1_000_197_079.07
    ve, managed, noncirc = 1_058_042_675.72, 444_276_994.97, 36_559_855.13
    ff, lock, issuer = _float(monkeypatch, "2026-10-13", {
        "circulating_supply_used": cg, config.own_view_metric(A): own, "ve_locked_supply_tokens": ve,
        "filing_managed_lock_tokens": managed, "rule_in_off_float_tokens": noncirc + managed})
    assert ff == pytest.approx(own - ve - noncirc, abs=1.0) == pytest.approx(903_043_091, abs=1.0)
    assert ff <= cg



def test_a_missing_lock_read_holds_no_float(monkeypatch):
    """The cap is a measured read: without it there is no float (unknown, never 0)."""
    R = config.AERO_RULE_READ
    monkeypatch.setattr(bw, "scoped_projects", lambda: [config.PROJECT_BY_NAME[A]])
    monkeypatch.setattr(config, "RULE_IN_PENDING", {})
    reads = {"circulating_supply_used": 724e6, config.own_view_metric(A): R["circulating"],
             "filing_managed_lock_tokens": 503e6, "rule_in_off_float_tokens": 541e6}
    groups = {(A, m): _rows(m, "2026-11-17", v) for m, v in reads.items()}
    free_float.views(groups, pd.Timestamp("2026-11-17"))
    assert (A, free_float.FF) not in groups
