"""R42h (Jake 2026-12-07): GEODNET's emissions_tokens restates EVERY stored measured pool_release_tokens day, and the
derived pool-release fallback never stores today's part day in a measured UTC-day series."""
import pandas as pd

import config
from fetch import _derive_pool_release, _restate_metrics
from fetch.base import FetchOutput, point, today

BF = "balance_flow:mining_wallets_release"


def _row(d, m, v, s):
    return {"date": pd.Timestamp(d), "project": "GEODNET", "metric": m, "value": v, "source": s, "tier": 2}


def _stored():
    return pd.DataFrame([
        _row("2026-11-10", "pool_release_tokens", 100.0, BF),
        _row("2026-11-11", "pool_release_tokens", 110.0, BF),
        _row("2026-11-12", "pool_release_tokens", 120.0, BF),
        _row("2026-11-13", "pool_release_tokens", 5.0, "derived:d_circulating-d_total"),
        _row("2026-11-10", "emissions_tokens", 100.0, "derived:=pool_release_tokens"),
        _row("2026-11-11", "emissions_tokens", 999.0, "derived:=pool_release_tokens"),   # differs: re-copied
    ]).assign(is_manual=False)


def test_every_stored_measured_day_is_restated_even_when_this_run_has_none():
    out = FetchOutput()
    out.add(point("GEODNET", "price_usd", 0.1, "coingecko", 1, pd.Timestamp("2026-12-07")), "coingecko", "GEODNET")
    _restate_metrics(out, [config.PROJECT_BY_NAME["GEODNET"]], _stored())
    em = out.frame().query("metric == 'emissions_tokens'").sort_values("date")
    # 11-10 already held with the same value: not written again; 11-11 differs and 11-12 is missing: written;
    # 11-13 is the derived fallback (it carries unlocks): never copied
    assert [str(d)[:10] for d in em.date] == ["2026-11-11", "2026-11-12"], em
    assert list(em.value) == [110.0, 120.0] and set(em.source) == {"derived:=pool_release_tokens"}
    msg = [e.message for e in out.log if e.message.startswith("emissions_tokens = pool_release_tokens")]
    assert msg and "2 of them stored pool_release_tokens day(s) not yet restated" in msg[0], msg


def test_this_run_and_the_store_together_never_twice():
    out = FetchOutput()
    out.add(point("GEODNET", "pool_release_tokens", 130.0, BF, 2, pd.Timestamp("2026-11-12")), "balance_flow",
            "GEODNET")
    _restate_metrics(out, [config.PROJECT_BY_NAME["GEODNET"]], _stored())
    em = out.frame().query("metric == 'emissions_tokens'").sort_values("date")
    assert [(str(d)[:10], v) for d, v in zip(em.date, em.value)] == [("2026-11-11", 110.0), ("2026-11-12", 130.0)]


def test_a_stored_measurement_in_the_target_stops_the_store_copy():
    st = pd.concat([_stored(), pd.DataFrame([_row("2026-11-09", "emissions_tokens", 1.0, "scrape:x")])
                    .assign(is_manual=False)], ignore_index=True)
    out = FetchOutput()
    out.add(point("GEODNET", "price_usd", 0.1, "coingecko", 1, pd.Timestamp("2026-12-07")), "coingecko", "GEODNET")
    _restate_metrics(out, [config.PROJECT_BY_NAME["GEODNET"]], st)
    assert out.frame().query("metric == 'emissions_tokens'").empty
    assert any("which produced nothing this run" in e.message for e in out.log if e.status == "skipped")


def test_no_store_keeps_the_old_behaviour():
    out = FetchOutput()
    out.add(point("GEODNET", "price_usd", 0.1, "coingecko", 1, pd.Timestamp("2026-12-07")), "coingecko", "GEODNET")
    _restate_metrics(out, [config.PROJECT_BY_NAME["GEODNET"]])
    assert out.frame().query("metric == 'emissions_tokens'").empty


def _release(name, tm, day):
    out = FetchOutput()
    out.add(point(name, "circulating_supply", 605.0, "coingecko", 1, day), "coingecko", name)
    out.add(point(name, tm, 1000.0, "coingecko", 1, day), "coingecko", name)
    prior = {(name, "circulating_supply"): 600.0, (name, tm): 1000.0}
    dates = {k: day - pd.Timedelta(days=1) for k in prior}
    _derive_pool_release(out, [config.PROJECT_BY_NAME[name]], prior, dates)
    return out


def test_the_derived_fallback_never_stores_todays_part_day_in_a_measured_series():
    tm = "total_supply_coingecko" if "GEODNET" in config.TOTAL_SUPPLY_NET else "total_supply"
    out = _release("GEODNET", tm, today())
    assert out.frame().query("metric == 'pool_release_tokens'").empty
    assert any("is TODAY and was NOT STORED" in e.message for e in out.log if e.status == "skipped")
    # a closed day is derived as before
    out = _release("GEODNET", tm, today() - pd.Timedelta(days=1))
    assert len(out.frame().query("metric == 'pool_release_tokens'")) == 1
    # a project with no measured release keeps its derived row dated today (unchanged)
    tm2 = "total_supply_coingecko" if "Chainlink" in config.TOTAL_SUPPLY_NET else "total_supply"
    out = _release("Chainlink", tm2, today())
    assert len(out.frame().query("metric == 'pool_release_tokens'")) == 1
