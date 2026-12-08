"""
tests/test_phase2.py — Phase 2, the comparability layer (Jake 2026-10-12: A3/A4 items 1-5, amendments 1-5, LITMUS A-F),
judged on the REAL dumps (fixtures/real_*.json, asof 2026-10-09) — never on a hand-built fixture.
"""
from __future__ import annotations

# R16: the header was "TOTAL DILUTION = outflows a+b+c+d+e (annualised)" (now names (f))

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config  # noqa: E402
from test_trajectory import _built  # noqa: E402

CP = "CP Comparability"


def _row(wb, X, sheet, project):
    """{header: evaluated value} for one project's row on a tab."""
    ws = wb[sheet]
    hr = next(r for r in range(1, 12) if ws.cell(r, 1).value == "Project")
    r = next(r for r in range(hr + 1, ws.max_row + 1) if ws.cell(r, 1).value == project)
    return {str(ws.cell(hr, c).value): X.value(sheet, r, c) for c in range(1, ws.max_column + 1)
            if ws.cell(hr, c).value}


def _get(row, prefix):
    return next(v for h, v in row.items() if h.startswith(prefix))


def _data(wb, X, key, col):
    import build_workbook as bw
    ws = wb["Data"]
    r = next(i for i in range(2, ws.max_row + 1) if ws.cell(i, 1).value == key)
    return X.value("Data", r, bw.DATA_COLS.index(col) + 1)


def _rate(wb, X, key):
    """A flow's Q0 total per covered day — _flow_rate's definition."""
    cov = _data(wb, X, key, "q0_covered_days")
    return _data(wb, X, key, "q0") / (cov if isinstance(cov, (int, float)) else 90)


def test_cp_on_the_real_aerodrome_dump(tmp_path, monkeypatch, dumps_20261009):
    """Float = circulating − locked; voter fees are credited holder value and the Foundation's buys are recorded but
    never credited (its voting rewards are already inside the credited fees); subsidy cover = revenue ÷ $ (b) per day."""
    import xlcalc
    wb, _rows = _built(tmp_path, monkeypatch, "Aerodrome")
    X = xlcalc.Workbook(wb)
    o = _row(wb, X, CP, "Aerodrome")
    circ, lock, flt = (_get(o, "Circulating supply (tokens)"), _get(o, "Staked / locked inside"),
                       _get(o, "FREE FLOAT (tokens)"))
    # R9.2 (the rule): the issuer-side stock is inside circulating and comes off the float beside the lock
    # R44 CS2 (Jake 2026-12-08 R44 A1): circulating is CoinGecko's; only the part of each component INSIDE it comes off
    # (was: held = the Data row rule_in_off_float_tokens, our own view's whole issuer stock)
    assert _data(wb, X, "Aerodrome|rule_in_off_float_tokens", "now") > 0
    held = _get(o, "Issuer, foundation and treasury holdings inside circulating")
    assert flt == pytest.approx(circ - lock - held) and 0 < flt < circ and held > 0
    assert _get(o, "Free float ÷ circulating") == pytest.approx(flt / circ)
    # every retirement and dilution rate on both bases: same numerator, two denominators
    # alignment round C1: the veAERO rebase is its own line in (c) (PROPOSED), the gauge emissions (b); no (a)
    assert _get(o, "Dilution (a) security emissions (annualised) ÷ circ") in (None, "")
    # R20.F9: the second base is headed "÷ free float" (was "÷ tradeable float")
    a_c, a_f = _get(o, "Dilution (c) demand-side incentives (annualised) ÷ circ"), _get(o, "Dilution (c) demand-side incentives (annualised) ÷ free")
    assert a_c * circ == pytest.approx(a_f * flt) and a_c > 0
    r_c, r_f = _get(o, "Retirement rate (RETIRED buyback tokens, burned + held, annualised) ÷ circ"), \
        _get(o, "Retirement rate (RETIRED buyback tokens, burned + held, annualised) ÷ free")
    assert r_c * circ == pytest.approx(r_f * flt)
    # LITMUS A: credited = the voter fees; the Foundation's buys are recorded beside it, equal to the flow demand
    assert config.holder_funding("Aerodrome", "2026-09-01")[0] == "treasury"
    # fees only (liquid bribes are holder income, not revenue — decision 4), less the illiquid fee leg: ~1
    assert _get(o, "Payout ratio — the project's own net basis") == pytest.approx(1.0, rel=1e-3)
    # R17.A3: the recorded value divides by the window's AVERAGE market cap; flow demand still by today's — the same $
    mc_now, mc_avg = (_data(wb, X, "Aerodrome|market_cap_usd", "now"), _data(wb, X, "Aerodrome|market_cap_usd", "q0"))
    assert _get(o, "Holder value RECORDED, NOT CREDITED") * mc_avg == pytest.approx(_get(o, "Flow demand") * mc_now) \
        and _get(o, "Holder value RECORDED, NOT CREDITED") > 0
    assert _get(o, "SUBSIDY COVER") == pytest.approx(_rate(wb, X, "Aerodrome|fees_usd")
                                                     / _rate(wb, X, "Aerodrome|outflow_b_usd"))
    # the rebase (c) joins the denominator of (b + c)
    assert _get(o, "Subsidy cover incl. demand-side") == pytest.approx(
        _rate(wb, X, "Aerodrome|fees_usd") / (_rate(wb, X, "Aerodrome|outflow_b_usd") + _rate(wb, X, "Aerodrome|outflow_c_usd")))
    # supplier payout (C4): (fees − revenue + incentive $ (b)) ÷ fees ≈ 1.1-1.2; the fee-only ratio beside it
    sp, sp_fee = _get(o, "Supplier payout per $ of fees"), _get(o, "Supplier payout, fees only")
    assert sp == pytest.approx(sp_fee + _rate(wb, X, "Aerodrome|outflow_b_usd") / _rate(wb, X, "Aerodrome|fees_usd"))
    assert 1.0 < sp < 1.4 and 0 < sp_fee < 0.5
    # R9.3 (Jake 2026-11-17): Aerodrome's unlock leg is a DECLARED zero (no vesting schedule in its docs) on every day
    # the total is held — no longer a young series that blocks total dilution; a genuine zero reads 0
    td = _get(o, "TOTAL DILUTION = outflows a+b+c+d+e+f (annualised) ÷ circ")
    assert isinstance(td, float) and td > 0, td
    assert _get(o, "Unlocks Q0 (tokens)") == 0.0
    # net holder yield still waits on equal coverage (this dump holds the total, and so the zero, on 21 days of Q0)
    assert str(_get(o, "NET HOLDER YIELD")).startswith("BLOCKED")
    # attributes, never penalties: text from phase2_attributes.json
    assert _get(o, "CAPTURE STATUS").startswith("Live")
    assert "veAERO" in _get(o, "Lock terms per yield")


def test_cp_net_holder_yield_and_whole_token_yield_on_the_real_pendle_dump(tmp_path, monkeypatch, dumps_20261009):
    import xlcalc
    from probe_unpinned import unpinned
    unpinned(monkeypatch)                     # never the wiring a shared build pinned earlier on this worker
    wb, rows = _built(tmp_path, monkeypatch, "Pendle")
    X = xlcalc.Workbook(wb)
    o = _row(wb, X, CP, "Pendle")
    mc, hvy = _get(o, "Market cap ($)"), _get(o, "HOLDER VALUE YIELD")
    dil = sum(_get(o, f"Outflow ({c})") for c in ("b", "e"))
    # PR1.S1 (Jake 2026-11-05): holder value (the epoch distributions) covers fewer days than the outflows once the days
    # after its last row are not counted as covered — the two sides cover different days, so BLOCKED (rule 9); was
    # hvy − dil ÷ mc
    # R5.3 (Jake 2026-11-13): the publish lag is DECLARED — the outflows are cut at the distributions' last day, so both
    # sides cover the same days and the yield is a number (the window on the cell note)
    nhy = _get(o, "NET HOLDER YIELD")
    assert isinstance(nhy, float) and -1 < nhy < 1, (nhy, hvy, dil, mc)
    assert _get(o, "Whole-token yield — protocol") < _get(o, "Staker yield — protocol")
    # V1 (Jake's round-2 run): Pendle's gauge emissions are read on 3 of its 9 chains — the denominator is known to be
    # incomplete, so the ratio is BLOCKED (unequal coverage), never a number
    assert str(_get(o, "SUBSIDY COVER")).startswith("BLOCKED — unequal coverage")
    # the four CP headlines are Credibility rows and Trajectory rows with declared directions
    hids = {r["hid"] for r in rows if r["key"].startswith("CP")}
    assert {"cp_float", "cp_hvy", "cp_nhy", "cp_subsidy_cover"} <= hids
    assert all(h in config.TRAJECTORY["rows"] for h in hids)
    cw = wb["Credibility"]
    whats = [str(cw.cell(i, 4).value or "") for i in range(1, cw.max_row + 1) if cw.cell(i, 1).value == "Pendle"]
    assert any(w.startswith("HOLDER VALUE YIELD") for w in whats) and any(w.startswith("FREE FLOAT (tokens)") for w in whats)


def test_cp_ethereum_float_takes_the_beacon_stake_and_a4_additions_evaluate(tmp_path, monkeypatch):
    """Ethereum has no lock contract, but its stake is measured (beacon_chain_eth, config.CP_STAKE_METRIC). The A4
    additions are checked on the same real dump with Ethereum put back on A4 for the build (no A4 project is dumped)."""
    import xlcalc
    monkeypatch.setitem(config.PROJECT_BY_NAME["Ethereum"], "archetypes", [1, 4])
    wb, _rows = _built(tmp_path, monkeypatch, "Ethereum")
    X = xlcalc.Workbook(wb)
    o = _row(wb, X, CP, "Ethereum")
    circ, stake = _get(o, "Circulating supply (tokens)"), _data(wb, X, "Ethereum|beacon_chain_eth", "now")
    assert _get(o, "FREE FLOAT (tokens)") == pytest.approx(circ - stake)
    assert _get(o, "Whole-token yield — validator") == pytest.approx(_get(o, "Staker yield — validator") * stake / circ)
    # P3-1c, DEFINITION R2 (Jake 2026-11-02): Ethereum's protocol revenue is its fee burn and IS holder value (was:
    # "n/a — a fee-market burn is not holder value")
    hvy = _get(o, "HOLDER VALUE YIELD")
    assert isinstance(hvy, float) and hvy > 0, hvy
    a4 = _row(wb, X, "A4 Permanent Burn", "Ethereum")
    # R20 (Jake 2026-11-24): Ethereum's fee cells read Blockscout's series (config.metric_alias) — the crossover moved
    # 8,484,196,567 -> 8,616,148,052 on this dump (was: _rate(wb, X, "Ethereum|fees_usd"), DefiLlama's)
    fees = _rate(wb, X, f"Ethereum|{config.metric_alias('Ethereum', 'fees_usd')}")
    iss = _rate(wb, X, "Ethereum|gross_issuance_tokens")
    burn = _rate(wb, X, f"Ethereum|{config.a4_burn_metric('Ethereum')}")
    assert _get(a4, "Fees required for crossover") == pytest.approx(fees * iss / burn * 365)
    # PR1B.3 (lead 2026-11-09): the lever's issuance $ is each day's issuance x that day's price (was x the Q0 average)
    assert _get(a4, "Governance lever") == pytest.approx(_rate(wb, X, "Ethereum|gross_issuance_day_priced_usd") / fees)
    assert _get(a4, "Burn split Q0") in (None, "")                    # one burn series: nothing to split


def test_cp_plume_has_no_measured_outflow_and_says_why(tmp_path, monkeypatch):
    """Plume's staking rewards come out of pre-minted supply (gross issuance is 0 on every stored day): no series
    measures them, so no dilution is shown — never a 0 that reads as 'no dilution'."""
    import xlcalc
    payload = json.loads(Path(__file__).resolve().parents[1].joinpath("fixtures/real_plume.json").read_text())
    iss = [m["value"] for m in payload["metrics"] if m["metric"] == "gross_issuance_tokens"]
    assert iss and not any(iss)
    # G9 D3: the staking rewards PAID (RewardDistributed claims, emissions_claimed_tokens) are (a); G9 N: (b) the Merkl
    # campaigns (merkl_campaigns_plume_tokens), (e) the insider unlocks from the published schedule (EVIDENCE_LADDER)
    assert {c: config.outflow_metrics("Plume", c) for c in config.OUTFLOW_CATEGORY_NAMES
            if config.outflow_metrics("Plume", c)} == {"a": ("emissions_claimed_tokens",),
                                                         "b": ("merkl_campaigns_plume_tokens",),
                                                         # G17-1f: (c) the airdrop claims out of the Hedgey contract
                                                         "c": ("plume_airdrop_claims_tokens",),
                                                         # R22 (Jake 2026-11-25): + the ecosystem / foundation
                                                         # legs (was ("insider_unlock_tokens",))
                                                         "e": ("insider_unlock_tokens",
                                                               "plume_ecosystem_foundation_unlock_tokens")}
    wb, _rows = _built(tmp_path, monkeypatch, "Plume")
    X = xlcalc.Workbook(wb)
    o = _row(wb, X, CP, "Plume")
    td = _get(o, "TOTAL DILUTION = outflows a+b+c+d+e+f (annualised) ÷ circ")
    # never a 0 while a leg holds nothing: blank, or the text naming the leg that has no rows
    # R42b/R42c (Jake's live Plume re-dumps): legs (a), (b) and (c) now hold rows (emissions_claimed_tokens and
    # merkl_campaigns_plume_tokens from 2025-10-30, plume_airdrop_claims_tokens from 2026-05-11), so the dilution is
    # measured: a positive number (about 0.37 on the re-dump), never 0 (was: blank, or the text naming the missing leg)
    held = {m["metric"] for m in payload["metrics"]}
    assert {"emissions_claimed_tokens", "merkl_campaigns_plume_tokens", "plume_airdrop_claims_tokens"} <= held
    assert isinstance(td, float) and td > 0, td
    assert "pre-minted" in _get(o, "Outflow categories").lower()


def test_holder_funding_periods_are_dated_and_sourced():
    """LITMUS A (research 2026-10-12): Ether.fi's April 2025 withdrawal-fee buyback is not established as revenue, the October 2025
    treasury programme is not, and the 2026-09-02 inflow is an LP withdrawal; Uniswap's 100M burn was the treasury's."""
    f = config.holder_funding
    # item 18 (2026-10-12 night): the 2025 WETH buyback is not established as revenue-funded -> treasury
    assert f("Ether.fi", "2025-06-01")[0] == "treasury"
    assert f("Ether.fi", "2025-12-01")[0] == "treasury"
    assert f("Ether.fi", "2026-09-02")[0] == "not a purchase"
    # Uniswap's 100M treasury burn: P5-1C.B1 keeps it in the burn series and the buyback copy; its own funding
    # (one_off_flows, treasury) records it as holder value not credited — no dated funding period is needed for the day
    assert f("Uniswap", "2025-12-28")[0] == "revenue"
    # R37/R41 (approved, freeze round, Jake's rule 2026-12-03): OriginTrail's staker claims credit only the fees-funded
    # share; the schedule-paid rest is RECORDED in holder_value_other_usd, never credited — so OriginTrail holds it too
    assert set(config.METRICS["holder_value_other_usd"]["only_projects"]) == {"Aerodrome", "Ether.fi", "Uniswap",
                                                                              "OriginTrail"}
    # no outflow metric for a category nobody holds, and no gap row on a project without the category
    # alignment round C1: Uniswap's growth budget is (d) — the only project holding a (d) series
    assert config.METRICS["outflow_d_tokens"]["only_projects"] == ("Uniswap",)
    assert "Uniswap" not in config.METRICS["outflow_a_tokens"]["only_projects"]


def test_attributes_are_sourced_and_store_no_near_account():
    raw = json.loads(Path(__file__).resolve().parents[1].joinpath("phase2_attributes.json").read_text())
    assert raw["_meta"]["entered_by"] == "Claude Code, pending Jake's review" and raw["_meta"]["read_on"] == "2026-10-12"
    port, _ = config.read_portfolio(config.PORTFOLIO_FILE)
    want = set(port or config.PROJECT_BY_NAME)
    missing = [n for n in want if n in config.PROJECT_BY_NAME and n not in config.PHASE2_ATTRIBUTES]
    assert not missing or not port, missing
    for n, a in config.PHASE2_ATTRIBUTES.items():
        for k in ("destination", "certainty", "capture_status"):
            assert a[k].get("source"), (n, k)
        for e in a.get("mechanism_log") or []:
            # a future date only where the log says it is scheduled (Aerodrome's Aero launch, 2026-10-21)
            # GEODNET's log was read 2026-10-13 (alignment round C2), the day of the read
            assert (e["date"][:10] <= "2026-10-13" or "scheduled" in e["date"]) and e.get("source"), (n, e)
    assert "sputnik-dao.near" not in json.dumps(raw) and "multisignature.near" not in json.dumps(raw)
    # GEODNET filled 2026-10-13 (alignment round C2): Live, switch with the Foundation, off-chain policy
    assert config.phase2_attribute_text("GEODNET", "capture").startswith("Live")
    assert config.phase2_attribute_text("Fluid", "capture").startswith("Halted")


def test_metrics_doc_has_the_flow_statements_and_flags_flows_with_no_series():
    text = Path(__file__).resolve().parents[1].joinpath("METRICS.md").read_text(encoding="utf-8")
    assert "## Token flow and value flow statements" in text and "## CP — Comparability" in text
    uni = text.split("### Uniswap")[-1].split("### ")[0]
    assert "(d) ecosystem / grant spend | `growth_budget_release_tokens`" in uni
    assert "FREE FLOAT (tokens)" in text and "SUBSIDY COVER" in text
