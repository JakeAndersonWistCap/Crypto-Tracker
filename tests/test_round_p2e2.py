"""ROUND P2e-2 (Jake 2026-10-28): THE TRAJECTORY BLOCK TRACKS THE KEY.

Block (c) of each reader archetype tab followed a series other than the rank key (A2 customer revenue $ per token
emitted while the key is customer revenue $ ÷ emissions $; A3 retired ÷ (emissions + unlocks) while the key is retired
÷ emissions; A4 net supply change while the key is burn ÷ issuance; A1 fees ÷ issuance while the key is settlement per
token, 1-year change). Now its first columns are THE KEY ITSELF for the latest quarter and 1, 2, 3 quarters back, plus
the change vs the previous quarter — the key's own formula (A2/A4: the key cell's existing Trajectory row; A3: its new
row a3_burned_vs_new_supply since P4-Q5a; A1: reader.settlement_key with its end moved back). A quarter the key cannot
form reads the key's own code and reason. The other series follow, each header saying what it is. Built once on the
committed real dumps (fixtures/real_*.json). No network.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import reader  # noqa: E402
from shared_build import plain_build  # noqa: E402
import reader_handover  # noqa: E402

# R45b lane T (Jake 2026-12-10, decision 4): layout-only tests are retired with RETIRED; the kept tests read the reader
# through the handover (the cells as written, reader_handover.as_built; the tabs by their new names, find_tab).
RETIRED = pytest.mark.skip(reason="R45 retired: pinned the old reader layout (Jake 2026-12-10, decision 4)")


def _open(path):
    wb = openpyxl.load_workbook(path)
    reader_handover.as_built(wb)
    return wb

TABS = ("A1 Infrastructure", "A2 Coordination", "A3 Revenue Buyback", "A4 Permanent Burn")
KEY_STEM = {"A1 Infrastructure": "Settlement/token 1-yr chg", "A2 Coordination": "Revenue ÷ emissions (x)",
            "A3 Revenue Buyback": "To holders ÷ new supply", "A4 Permanent Burn": "Burn ÷ issuance (x)"}   # R20
OTHER_STEM = {"A1 Infrastructure": "Fees ÷ issuance", "A2 Coordination": "$ per token emitted",
              "A3 Revenue Buyback": "Retired ÷ (emis + unlocks)", "A4 Permanent Burn": "Issuance − burn (tokens)"}   # PR1.S8: A4's figure is mint − burn
KEY_ID = {"A2 Coordination": "a2_rev_vs_emissions_value", "A3 Revenue Buyback": "a3_revenue_vs_new_supply",
          "A4 Permanent Burn": "a4_crossover"}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """The shared plain build of the 15 real dumps (tests/shared_build.py)."""
    rec = plain_build(tmp_path_factory, "p2e2")
    assert "error" not in rec["stats"], rec["stats"]
    return {"reader": _open(rec["reader"]), "audit": rec["audit"], "traj": rec["trajectory"]}


def _value(wb, cell):
    """A reader cell's number (its `_data` reference resolved), or its code."""
    v = cell.value
    m = re.fullmatch(r"=_data!\$?([A-Z]+)\$?(\d+)", str(v)) if isinstance(v, str) else None
    return wb["_data"][f"{m.group(1)}{m.group(2)}"].value if m else v


def _is_code(v) -> bool:
    """R20: "history filling - forms on <date>" is the code 'history filling' with its forming day."""
    # R44 lane PL: "blocked until <date>" is the code 'blocked' with the day it clears (Plume only)
    return v in reader.CODES or (isinstance(v, str) and v.startswith(("history filling - ", reader.BLOCKED_UNTIL)))


def _heads(ws):
    return {ws.cell(4, c).value: c for c in range(1, ws.max_column + 1) if ws.cell(4, c).value}


def _rows(ws):
    return {ws.cell(r, 1).value: r for r in range(5, ws.max_row + 1) if ws.cell(r, 2).value is not None}


def _block_c(ws):
    """Block (c)'s headers in order (the block label is on row 3 of its first column only)."""
    out, cur = [], None
    for c in range(1, ws.max_column + 1):
        cur = ws.cell(3, c).value or cur
        if cur == "(c) Trajectory":
            out.append(ws.cell(4, c).value)
    return out


@pytest.mark.parametrize("tab", TABS)
@RETIRED
def test_block_c_is_the_key_first_then_the_other_series_each_named(built, tab):
    ws = built["reader"][tab]
    labels = [f", {x}" for x in reader.TRAJ_LABELS]
    want = ([KEY_STEM[tab] + x for x in labels] + [reader.KEY_CHANGE_HEADER]
            + [OTHER_STEM[tab] + x for x in labels])
    got = _block_c(ws)
    assert got[:len(want)] == want, got
    assert len(got) == len(want) + 1 and "change" in got[-1], got
    assert all(len(h) <= reader.MAX_HEADER for h in got), [h for h in got if len(h) > reader.MAX_HEADER]
    assert len(set(_heads(ws))) == len(_heads(ws))
    defs = {(row[0].value, row[2].value) for row in built["reader"]["Definitions"].iter_rows(min_row=4) if row[0].value}
    assert all((tab, h) in defs for h in got), [h for h in got if (tab, h) not in defs]


@pytest.mark.parametrize("tab", TABS)
def test_the_latest_quarter_is_the_key_cell(built, tab):
    """THE TEST (P2e-2): every project with a numeric key — its latest-quarter key trajectory value equals the key cell;
    a key that is a code reads the same code in the latest quarter."""
    wb = built["reader"]
    ws = wb[reader_handover.find_tab(wb, tab)]                   # R45: the tab by its new name
    h = _heads(ws)
    kc, qc = 3, h[f"{KEY_STEM[tab]}, {reader.TRAJ_LABELS[0]}"]
    numeric = 0
    for name, r in _rows(ws).items():
        k, q = _value(wb, ws.cell(r, kc)), _value(wb, ws.cell(r, qc))
        if isinstance(k, (int, float)):
            numeric += 1
            assert isinstance(q, (int, float)), (tab, name, k, q)
            assert q == pytest.approx(k, rel=1e-9, abs=1e-12), (tab, name, k, q)
        else:
            assert q == k and _is_code(q), (tab, name, k, q)       # R20: was `q in reader.CODES`
    assert numeric or tab == "A1 Infrastructure", tab       # A1's key needs two years of settlement history


def test_each_key_has_its_own_trajectory_row_and_q0_is_the_key_cell(built):
    """A2 and A4 read the key cell's existing Trajectory row (its Q0 PASSes against the cell); A3's key has its own row
    now (a3_burned_vs_new_supply, P4-Q5a), with a trend cell beside the key on the audit A3 tab."""
    rows = {(t["tab"], t["project"], t["hid"]): t for t in built["traj"]}
    for tab, hid in KEY_ID.items():
        mine = [t for (tb, _p, hd), t in rows.items() if tb == tab[:2] and hd == hid]
        assert mine, (tab, hid)
        assert all(t["verdict"].startswith("PASS") for t in mine), [(t["key"], t["verdict"]) for t in mine
                                                                   if not t["verdict"].startswith("PASS")]
        # R20: A3's key row is REVENUE TO HOLDERS ÷ NEW SUPPLY (was BURNED ÷ (EMISSIONS + UNLOCKS))
        assert all(str(t["header"]).startswith(("Customer revenue ÷ emissions value", "REVENUE TO HOLDERS ÷ NEW SUPPLY",
                                                "BURN ÷ ISSUANCE")) for t in mine)
    a = openpyxl.load_workbook(built["audit"], read_only=True)
    ws = a["A3 Revenue Buyback"]
    hdr = next(r for r in ws.iter_rows(min_row=1, max_row=12, values_only=True) if r and r[0] == "Project")
    i = next(j for j, v in enumerate(hdr) if str(v or "").startswith("BURNED ÷ (EMISSIONS + UNLOCKS)"))
    assert str(hdr[i + 1]).startswith("Trend — a3_burned_vs_new_supply ")


def test_quarters_the_key_cannot_form_read_its_code_and_reason_never_zero(built):
    wb = built["reader"]
    traj = {t["key"]: t for t in built["traj"]}
    for tab in TABS:
        ws = wb[reader_handover.find_tab(wb, tab)]           # R45: the tab by its new name
        h = _heads(ws)
        for name, r in _rows(ws).items():
            for i, lab in enumerate(reader.TRAJ_LABELS):
                cell = ws.cell(r, h[f"{KEY_STEM[tab]}, {lab}"])
                v = _value(wb, cell)
                if isinstance(v, (int, float)):
                    t = traj.get(f"{tab[:2]}|{name}|{KEY_ID[tab]}") if tab in KEY_ID else None
                    if t is not None:      # a number only where the key's own formula gives one, never 0 for unknown
                        assert t[("Q0", "Q-1", "Q-2", "Q-3")[i]] == pytest.approx(v), (tab, name, lab)
                    continue
                assert _is_code(v), (tab, name, lab, v)                # R20: was `v in reader.CODES`
                assert cell.comment is not None and len(cell.comment.text) > 40, (tab, name, lab)
    # the fixture's own cases: Near's A3 key two quarters back is BLOCKED by unequal coverage (rule 9), said so
    ws = wb[reader_handover.find_tab(wb, "A3 Revenue Buyback")]
    # R20: A3's key is revenue to holders ÷ new supply; the fixture's unequal-coverage case is on the figure beside it,
    # retired ÷ (emissions + unlocks) (was: the key's own column, burned ÷ (emissions + unlocks))
    c = ws.cell(_rows(ws)["Near"], _heads(ws)[f"{OTHER_STEM['A3 Revenue Buyback']}, {reader.TRAJ_LABELS[2]}"])
    assert c.value == "blocked" and "unequal coverage" in c.comment.text
    # R44 lane PL (Jake 2026-12-08): Plume left A1 for A3 "vault revenue not reaching holders", so it has no A1 row and
    # its A1 key quarters are gone. Its A3 key's earlier quarters are blocked by unequal coverage and say until when.
    # Was (the A1 pin, kept below for the record): Plume's A1 key quarters read their own reason in every quarter.
    assert "Plume" not in _rows(wb[reader_handover.find_tab(wb, "A1 Infrastructure")])
    ws3 = wb[reader_handover.find_tab(wb, "A3 Revenue Buyback")]
    for i, lab in enumerate(reader.TRAJ_LABELS[1:], start=1):
        c = ws3.cell(_rows(ws3)["Plume"], _heads(ws3)[f"{KEY_STEM['A3 Revenue Buyback']}, {lab}"])
        # R44 (Jake 2026-12-08, condition 3): the value carries the date. Was: c.value == "blocked"
        want = {1: "2026-11-06", 2: "2027-02-04", 3: "2027-05-05"}[i]
        assert c.value == f"blocked until {want}" and "unequal coverage" in c.comment.text \
            and f"from the as-of {want}" in c.comment.text, (lab, c.value, c.comment.text)
    # Plume's A1 key (settlement held from 2026-05-01): the key's own reason in every quarter — two years of history
    # wanting while the quarter's end is held, the quarter's end itself not held before that
    # ws = wb["A1 Infrastructure"]
    # for i, lab in enumerate(reader.TRAJ_LABELS):
    #     c = ws.cell(_rows(ws)["Plume"], _heads(ws)[f"{KEY_STEM['A1 Infrastructure']}, {lab}"])
    #     # R42c (Jake's live Plume re-dump, read to 2026-12-03): the quarter ending 180 days back (2026-06-06) is held, so
    #     # it too wants two years of history; only the oldest (2026-03-08) wants the quarter's end (was: i < 2)
    #     want = "two years of history" if i < 3 else "the quarter's end"
    #     # R20.A7: the latest quarter waits only on old history, so it reads "history filling - forms on <date>" (was
    #     # "n/a" in every quarter); the reason is unchanged
    #     # R42c lane PH / Jake's live Plume re-dumps (asof_exempt, read to 2026-12-03): the P2P leg is read on the organic
    #     # window from 2026-04-01 (FROZEN_REVISABLE["Plume"], R42c), so the 365-day sum is held from 2026-04-30 and the key
    #     # forms on 2027-04-30 (was: "held from 2026-05-01", the 2026-10-13 dump's P2P read from 2026-04-02)
    #     assert (c.value == "n/a" or (i == 0 and str(c.value).startswith("history filling - "))) \
    #         and want in c.comment.text and "held from 2026-04-30" in c.comment.text, (lab, c.value, c.comment.text)


# ---- A1: the key's own function, its end moved back (no build) ----------------------------------------------------
def _groups(days: int, end: str = "2026-10-12", s0: float = 1e9, growth: float = 0.001, circ: float = 1e6):
    idx = pd.date_range(end=pd.Timestamp(end), periods=days)
    s = pd.DataFrame({"date": idx, "value": [s0 * (1 + growth) ** i for i in range(days)], "source": "artemis:x"})
    c = pd.DataFrame({"date": idx, "value": [circ] * days, "source": "chain:x"})
    return {("X", "settlement_volume_365d_usd"): s, ("X", "circulating_supply_used"): c}


def test_a1_key_quarters_are_the_key_at_each_quarter_end():
    g = _groups(365 + 3 * 90 + 10)
    t = reader.settlement_key_trajectory(g, "X", pd.Timestamp("2026-10-13"), 90)
    assert t["vals"][0] == reader.settlement_key(g, "X")[0]            # Q0 IS the key cell
    end = pd.Timestamp("2026-10-12")
    for k in range(4):
        e, b = end - pd.Timedelta(days=90 * k), end - pd.Timedelta(days=90 * k + 365)
        s = g[("X", "settlement_volume_365d_usd")].set_index("date")["value"]
        assert t["vals"][k] == pytest.approx(s[e] / s[b] - 1), k
        assert t["why"][k] == f"{b.date()} to {e.date()}"
    kind, v, _why = reader._quarter_change(t, pd.Timestamp("2026-10-13"))
    assert kind == "ok" and v == pytest.approx((t["vals"][0] - t["vals"][1]) / abs(t["vals"][1]))


def test_a1_a_quarter_history_does_not_reach_reads_n_a_with_the_reason():
    g = _groups(365 + 100)                                              # Q0 and Q-1 form; Q-2, Q-3 do not
    t = reader.settlement_key_trajectory(g, "X", pd.Timestamp("2026-10-13"), 90)
    assert t["vals"][0] is not None and t["vals"][1] is not None
    assert t["vals"][2] is None and t["vals"][3] is None
    assert "two years of history" in t["why"][2]
    # never a 0 for unknown, and no change where a quarter is missing
    t2 = dict(t, vals=[t["vals"][0], None, None, None])
    assert reader._quarter_change(t2, pd.Timestamp("2026-10-13"))[0] == "n/a"


def test_a1_a_change_of_measuring_point_inside_the_span_blocks_the_change():
    g = _groups(365 + 3 * 90 + 10)
    s = g[("X", "settlement_volume_365d_usd")]
    s.loc[s["date"] >= pd.Timestamp("2026-06-01"), "source"] = "artemis:y"   # a new measuring point, undeclared
    t = reader.settlement_key_trajectory(g, "X", pd.Timestamp("2026-10-13"), 90)
    assert "2026-06-01" in t["break"]
    assert reader._quarter_change(t, pd.Timestamp("2026-10-13"))[0] == "blocked"
