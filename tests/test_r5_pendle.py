"""Project round 5 — Pendle (Jake 2026-11-13). Pendle cells only. No network."""
import pandas as pd
import pytest

import build_workbook as bw
import config


def _rows(metric, days, values, source="chain:x", project="Pendle"):
    return pd.DataFrame({"date": days, "project": project, "metric": metric, "value": values, "source": source,
                         "tier": 2})


# ============================================================================================== 1: circulating
def test_1_the_released_wallets_are_added_back_once_held_and_the_reserves_stay_out():
    spec = config.CIRCULATING_ONCHAIN["Pendle"]
    assert tuple(spec["subtract"]) == ("treasury_holding_tokens", "noncirculating_holding_tokens")
    swc = spec["subtract_when_complete"]
    assert (swc["metric"], swc["sign"], swc["whole_series"], swc["unlock_legs"]) == (
        "pendle_released_held_tokens", 1, True, True)
    assert config.current_set_point("Pendle", "pendle_released_held_tokens") == {
        "ethereum:rel_team_multisig", "ethereum:rel_fee_wallet"}
    c = config.PROJECT_BY_NAME["Pendle"]["contracts"]
    assert c["rel_team_multisig"]["address"] == c["noncirc_team_multisig"]["address"]
    assert c["rel_fee_wallet"]["address"] == c["treasury"]["address"]
    # the reserves stay out of circulating: the Ecosystem Fund and the Governance multisig are not in the add-back
    assert c["noncirc_ecosystem_fund"]["metric_override"] == "noncirculating_holding_tokens"
    assert "pendle-docs/ProtocolMechanics/Mechanisms/Tokenomics.md" in c["rel_team_multisig"]["source_url"]
    # pending: as before; in force: + the two wallets (Maple's pattern)
    days = pd.date_range("2026-01-01", periods=5)
    s = pd.Series(237_886_870.0, index=days)
    sw = dict(swc)
    part = {("Pendle", "pendle_released_held_tokens"): _rows("pendle_released_held_tokens", days[2:], 7.7e6,
                                                            "chain:sum(ethereum:rel_fee_wallet+ethereum:rel_team_multisig)")}
    out, _t = bw._subtract_when_complete(part, "Pendle", s, "t", sw)
    assert sw["in_force"] is False and out.equals(s)
    full = {("Pendle", "pendle_released_held_tokens"): _rows("pendle_released_held_tokens", days, 7.7e6,
                                                            "chain:sum(ethereum:rel_fee_wallet+ethereum:rel_team_multisig)")}
    out, _t = bw._subtract_when_complete(full, "Pendle", s, "t", sw)
    assert sw["in_force"] is True and (out == 237_886_870.0 + 7.7e6).all()


def test_1_the_float_takes_the_released_wallets_out_only_in_force_and_their_payouts_are_no_release(monkeypatch):
    swc = config.CIRCULATING_ONCHAIN["Pendle"]["subtract_when_complete"]
    days = pd.date_range("2026-01-01", periods=4)
    tot = _rows("total_supply", days, 281_527_448.0)
    rel = _rows("pendle_released_held_tokens", days, [7.80e6, 7.80e6, 7.70e6, 7.70e6],
                "chain:sum(ethereum:rel_fee_wallet+ethereum:rel_team_multisig)")
    g = {("Pendle", "total_supply"): tot, ("Pendle", "pendle_released_held_tokens"): rel}
    bw._released_held_view(g, "Pendle", {"in_force": False}, tot.columns)
    v = g[("Pendle", "issuer_held_released_tokens")]
    assert (v["value"] == 0.0).all() and "PENDING" in v["source"].iloc[0]          # nothing more off the float
    sw = dict(swc, in_force=True)
    bw._released_held_view(g, "Pendle", sw, tot.columns)
    assert list(g[("Pendle", "issuer_held_released_tokens")]["value"]) == [7.80e6, 7.80e6, 7.70e6, 7.70e6]
    # in force the team's 100,000 payout is not a release: only the reserves' falls are (e)
    monkeypatch.setitem(swc, "in_force", True)
    legs = config.unlock_stock_metrics("Pendle")
    assert legs == ("treasury_holding_tokens", "noncirculating_holding_tokens", "-pendle_released_held_tokens")
    g2 = {("Pendle", "treasury_holding_tokens"): _rows("treasury_holding_tokens", days, [11_000.0] * 4),
          ("Pendle", "noncirculating_holding_tokens"): _rows("noncirculating_holding_tokens", days,
                                                            [43.6e6, 43.6e6, 43.5e6, 43.3e6]),
          ("Pendle", "pendle_released_held_tokens"): _rows("pendle_released_held_tokens", days,
                                                          [7.811e6, 7.811e6, 7.711e6, 7.711e6])}
    bw._unlock_release_view(g2, "Pendle", "unlock_release_tokens", legs)
    rel_e = g2[("Pendle", "unlock_release_tokens")].set_index("date")["value"].round(6)
    assert list(rel_e) == [0.0, 0.0, 200_000.0]          # day 3: the team paid 100k (no release), day 4: Gov 200k


def test_1_the_gauge_funding_netted_out_of_the_release_is_its_own_flows_line(monkeypatch):
    monkeypatch.setitem(bw.GLOBALS, "period_days", 90)
    monkeypatch.setattr(bw, "_SCOPE", [config.PROJECT_BY_NAME["Pendle"]])
    days = pd.date_range("2025-09-01", "2026-11-12")
    n = len(days)
    fund = pd.Series(0.0, index=days)
    fund[days.day == 3] = 150_000.0                       # the Governance multisig funds the gauges monthly
    gov = 60e6 - fund.cumsum().values - (days.day == 15) * 0 - pd.Series((days.day == 20) * 50_000.0).cumsum().values
    g = {("Pendle", "total_supply"): _rows("total_supply", days, 281_527_448.0),
         ("Pendle", "treasury_holding_tokens"): _rows("treasury_holding_tokens", days, 300.0),
         ("Pendle", "noncirculating_holding_tokens"): _rows("noncirculating_holding_tokens", days, gov),
         ("Pendle", "issuer_to_gauges_tokens"): _rows("issuer_to_gauges_tokens", days, fund.values)}
    # R9.2 (the rule, Jake 2026-11-17): the multisigs are IN circulating (off the float), so circulating is the total and
    # their funding of the gauges is a movement inside it — the statement carries no funding line (R5.1's) and no
    # issuer-release line, and balances; the funding is still netted out of the unlock leg (e), which did not change
    circ = 281_527_448.0 + 0.0 * gov
    g[("Pendle", "circulating_supply_used")] = _rows("circulating_supply_used", days, circ,
                                                     "derived:circulating_used[circulating_supply_onchain]")
    # R44 CS2 (Jake 2026-12-08 R44 A1/A5): Pendle's circulating is CoinGecko's; the token-flow statement reads OUR OWN
    # VIEW, the series _market_cap_views keeps beside it (bw.OWN_VIEW_SERIES) — here the same on-chain rows (was: the
    # statement read circulating_supply_used itself)
    g[("Pendle", bw.OWN_VIEW_SERIES)] = _rows(bw.OWN_VIEW_SERIES, days, circ,
                                              "derived:circulating_used[circulating_supply_onchain]")
    bw._unlock_views(g)
    tf = {r["Line"]: r for r in bw.flow_statements(g, pd.Timestamp("2026-11-12"))
          if r["Project"] == "Pendle" and r["Statement"] == "Token flow"}
    assert config.FLOW_LESS_LINE["Pendle"]["label"] not in tf and "+ released from issuer wallets" not in tf
    assert config.release_less("Pendle") == (("issuer_to_gauges_tokens",), False)
    rel = g[("Pendle", "unlock_release_tokens")]["value"]
    assert rel.sum() == pytest.approx(50_000.0 * int((days.day == 20).sum()), rel=1e-6)   # (e): the falls less the funding
    for lab in bw.trajectory.LABELS[:4]:
        assert abs(tf["Residual (closing − expected)"][lab]) < 1e-3, lab
        assert tf["Status"][lab].startswith("OK"), tf["Status"][lab]
    assert n > 400 and bw.FLOW_RESIDUAL_LIMIT == 0.005


# ======================================================================================= 2: emissions, one figure
def test_2_cp_reads_the_gauge_payouts_and_the_check_is_like_for_like():
    assert "Nothing is minted" in config.EMISSIONS_ARE_INCENTIVE_SPEND["Pendle"]
    cr = config.CREDIBILITY["Pendle"]
    assert cr["in_emissions"]["ours"]["py"] == "scans_q0"
    assert cr["in_emissions"]["ours"]["args"]["metrics"] == ("emissions_tokens_gauge_mainnet",
                                                             "emissions_tokens_gauge_arbitrum",
                                                             "emissions_tokens_gauge_optimism")
    assert cr["in_emissions"]["ref"]["args"]["metrics"] == ("emissions_tokens_gauge_mainnet_direct",
                                                            "emissions_tokens_gauge_arbitrum_direct",
                                                            "emissions_tokens_gauge_optimism_direct")
    assert "in_emissions_unrouted" not in cr and "none is unrouted" in cr["in_emissions_other_chains"]["ref"]["why"]
    other = set(cr["in_emissions_other_chains"]["ours"]["args"]["metrics"])
    direct = set(cr["in_emissions"]["ours"]["args"]["metrics"])
    # the two rows together are the headline's legs, each once (read from config — no wiring call: it would wire other
    # projects' scans for every later test in the worker)
    p = config.PROJECT_BY_NAME["Pendle"]
    assert direct <= set(p["emissions_from_metric"]) and not (other & direct)
    # the six are the probe-wired chains (the wiring appends them to emissions_from_metric where the probe serves them)
    assert {m for cid, proj, *_r in config.EXPLORER_PROBED_SCANS if proj == "Pendle" for m in [_r[2]]} == other
    assert cr["a3_net_absorption"]["inputs"] == ("in_buyback", "in_emissions", "in_emissions_other_chains")


# ========================================================================== 3: a declared publish lag is matched
def test_3_the_follow_series_are_cut_at_the_buybacks_last_published_day():
    days = pd.date_range("2026-08-15", "2026-11-12")
    last = pd.Timestamp("2026-11-01")                                     # 11 days of publish lag
    buy = _rows("actual_buyback_tokens", days[days <= last], 7_000.0, "pendle_api:x")
    em = _rows("emissions_tokens", days, 700.0, "derived:sum(x)")
    ob = _rows("outflow_b_usd", days, 2_000.0, "derived:outflow")
    g = {("Pendle", "actual_buyback_tokens"): buy, ("Pendle", "emissions_tokens"): em, ("Pendle", "outflow_b_usd"): ob}
    bw._lag_matched_views(g, pd.Timestamp("2026-11-12"))
    cut = g[("Pendle", "emissions_tokens_lagm")]
    assert pd.to_datetime(cut["date"]).max() == last and len(cut) == (days <= last).sum()
    assert ("Pendle", "outflow_e_usd_lagm") not in g                       # no rows: not cut, the cell keeps its own
    p = config.PROJECT_BY_NAME["Pendle"]
    assert bw.lag_matched(p, "emissions_tokens") == "emissions_tokens_lagm"
    assert bw.lag_matched(p, "outflow_e_usd") == "outflow_e_usd"
    note = bw.lag_matched_note(p)
    assert note.startswith("MATCHED WINDOW (R5.3") and "2026-11-01" in note and "never filled or estimated" in note
    # a lag beyond two epochs + two days is not the declared lag: nothing is cut
    g2 = {("Pendle", "actual_buyback_tokens"): buy, ("Pendle", "emissions_tokens"): em}
    bw._lag_matched_views(g2, pd.Timestamp("2026-12-31"))
    assert ("Pendle", "emissions_tokens_lagm") not in g2 and bw.lag_matched(p, "emissions_tokens") == "emissions_tokens"
    assert bw.lag_matched_note(p).startswith("NOT LAG-MATCHED")
    # the cells Jake's 11-13 build blocked for the lag read the matched series: net absorption and net holder yield,
    # A3's key (emissions + unlocks) and the payout ratios (revenue / fees)
    assert set(config.LAG_MATCHED["Pendle"]["follow"]) == {"emissions_tokens", "outflow_b_usd", "outflow_e_usd",
                                                           "unlock_release_tokens", "revenue_usd", "fees_usd",
                                                           "fees_total_usd",    # R42d lane BO: the fees line
                                                           "revenue_total_usd"}  # R42e lane PE: the revenue line
    src = open("build_workbook.py", encoding="utf-8").read()
    assert "rv = lag_matched(p, rv)" in src and "unlocks=[lag_matched(p, m) for m in lg[\"unlocks\"]]" in src
    assert "_absorption_emissions(R, r, p, lag=True)" in src and 'om = lambda c: lag_matched(p, f"outflow_{c}_usd")' in src


# ================================================================================================= 4: S13 lines
def test_4_pendles_three_revenue_lines_are_its_own_basis():
    rs = config.REVENUE_SPLIT["Pendle"]
    assert (rs["fees"]["metric"], rs["revenue"]["metric"], rs["holder_revenue"]["metric"]) == (
        "fees_total_usd", "revenue_total_usd", "holder_value_revenue_usd")  # R42d BO: FEES, R42e PE: REVENUE = V2 + Boros
    assert rs["holder_revenue"]["primary"] and rs["revenue"]["primary"] is False   # R42e: the Boros leg is DefiLlama's
    assert rs["fees"]["primary"] is False and "BOROS" in rs["fees"]["route"]  # the Boros leg is DefiLlama's
    assert "statistics/market-fees" in rs["revenue"]["route"] and "spendle/data" in rs["holder_revenue"]["route"]
    assert "rv = lag_matched(p, rv)          # R5.3: the holder revenue" in open("build_workbook.py", encoding="utf-8").read()
    assert config.EPOCH_PRIMARY["Pendle"]["series"]["holders_revenue_usd"]["epoch"] == "pendle_epoch_buyback_usd"
    tol = config.CREDIBILITY["Pendle"]["in_revenue"]["ref"]["tol"]
    assert tol == 10.0                                                     # not widened


# ============================================================================================ 5: insider share
def test_5_the_published_issuer_wallets_make_a_measured_zero_the_insider_share():
    mon = config.INSIDER_SHARE_MONITOR["Pendle"]
    assert "Tokenomics.md L29-31" in mon["wallets_published"] and "Fees.md" in mon["wallets_published"]
    assert not mon["not_wired"].startswith("MISSING E — needs issuer wallet list")
    assert mon["numerator"] == "insider_stake_shares"


# ================================================================================= ROUND 5B (Jake 2026-11-16)
def test_5b1_a_lag_matched_series_keeps_one_basis(monkeypatch):
    """Jake's 11-16 run: HOLDER SHARE and both payout ratios read "measuring_point_changed (defillama,
    pendle_api:epoch_spread)" — the matched revenue / fees keep only the point in force at the cut."""
    days = pd.date_range("2026-07-01", "2026-11-12")
    last = pd.Timestamp("2026-11-02")
    src = ["defillama" if d < pd.Timestamp("2026-08-01") or d > last else "pendle_api:epoch_spread[x]" for d in days]
    rev = pd.DataFrame({"date": days, "project": "Pendle", "metric": "revenue_usd", "value": 10_000.0, "source": src,
                        "tier": 1})
    g = {("Pendle", "actual_buyback_tokens"): _rows("actual_buyback_tokens", days[days <= last], 1.0, "pendle_api:x"),
         ("Pendle", "revenue_usd"): rev}
    bw._lag_matched_views(g, pd.Timestamp("2026-11-12"))
    cut = g[("Pendle", "revenue_usd_lagm")]
    assert set(cut["source"].str.split("[").str[0]) == {"pendle_api:epoch_spread"}
    assert pd.to_datetime(cut["date"]).min() == pd.Timestamp("2026-08-01") and pd.to_datetime(cut["date"]).max() == last
    assert bw.LAG_MATCH["Pendle"]["basis"]["revenue_usd"].startswith("pendle_api")


def test_5b2_a_partial_day_of_the_insider_sum_is_a_hole_not_a_second_point():
    full = "chain:sum(ethereum:a+ethereum:b)"
    g = {("Pendle", "insider_stake_shares"): _rows("insider_stake_shares", pd.date_range("2026-11-07", periods=4), 0.0,
                                                   [full + ":archive", full, "chain:sum(ethereum:a):PARTIAL", full])}
    bw._whole_set_views(g)
    left = g[("Pendle", "insider_stake_shares")]
    assert len(left) == 3 and not left["source"].str.contains("PARTIAL").any()
    assert bw.WHOLE_SET_DROPPED[("Pendle", "insider_stake_shares")] == ["2026-11-09"]
    assert ("Pendle", "insider_stake_shares") in config.WHOLE_SET_SERIES


def test_5b3_the_coingecko_row_takes_the_released_wallets_out_like_for_like():
    import credibility as cr
    # R9.2 (the rule): circulating is the total (the two multisigs in, 35,872,062, off the float as the rule's stock) —
    # the float CoinGecko's figure is compared with is unchanged
    rows = {"Pendle|circulating_supply_onchain": {"now": 281_527_448.0, "latest_date": "2026-11-15"},
            "Pendle|rule_in_off_float_tokens": {"now": 35_872_062.0},
            "Pendle|locked_tokens": {"now": 30_626_250.0}, "Pendle|locked_tokens_legacy_vependle": {"now": 63_177_152.0},
            "Pendle|issuer_held_released_tokens": {"now": 7_744_419.0}}
    import build_workbook
    orig = build_workbook.chosen_circulating_metric
    build_workbook.chosen_circulating_metric = lambda p: "circulating_supply_onchain"
    try:
        v, _d, how = cr._free_float_now("Pendle", rows, None, pd.Timestamp("2026-11-16"), add_back=("locked_tokens",),
                                        minus_released=True)
        row = cr.circulating_input("Pendle")
    finally:
        build_workbook.chosen_circulating_metric = orig
    assert v == pytest.approx(245_655_386 - 63_177_152 - 7_744_419) and "released, held" in how
    assert row["ours"]["args"] == {"add_back": ("locked_tokens",), "minus_released": True}
    assert "Team multisig" in row["what"]


def test_5b4_the_revenue_gap_is_numbered_and_the_tolerance_stands():
    g = config.PENDLE_REVENUE_GAP
    assert abs(sum(c[3] for c in g["components"]) - g["gap"]) <= 5 and g["ours"] - g["defillama"] == g["gap"] - 1
    assert "+5.77%" in g["like_for_like"] and "205,260" in g["unattributed"]
    assert config.CREDIBILITY["Pendle"]["in_revenue"]["ref"]["tol"] == 10.0
    assert "R5B.4 — THE GAP NUMBERED" in config.CREDIBILITY["Pendle"]["in_revenue"]["ref"]["note"]
