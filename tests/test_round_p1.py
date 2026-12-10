"""ROUND P1 STAGE 1 (Jake 2026-10-27): the reader workbook — no data changes.

token_metrics_audit.xlsx is the full build; token_metrics.xlsx (reader.py) shows About, Summary, A3 and Definitions,
every number a formula on a hidden `_data` sheet. Built once here on the committed real dumps (fixtures/real_*.json).
"""
from __future__ import annotations

import csv
import json
import re
import shutil
import sys
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import config  # noqa: E402
import reader  # noqa: E402
import reader_look  # noqa: E402
from shared_build import plain_build  # noqa: E402

CODES = set(reader.CODES)
# P4-Q8: the one reader - Highlights first, then the tabs in the look's order (About after Charts), hidden sheets last
# R17.D: the Leaderboard is the first sheet (was: READER_TABS began with "Highlights")
READER_TABS = ["Leaderboard", "Highlights", "Summary", "A1 Infrastructure", "A2 Coordination", "A3 Revenue Buyback",
               "A4 Permanent Burn", "Comparison", "Business", "Project notes", "Charts", "About", "Definitions",
               "_data", "_series"]

# ============================================================== R45b lane T (Jake 2026-12-10, decision 4)
# A test that only pinned the old reader layout is retired with RETIRED. A test that checks a value is kept: it reads
# the new reader through the presentation handover. _open puts the cells back as the reader wrote them (the old code
# text and notes, reader_handover.as_built); _tab finds a tab by its old name; _place finds a column asked for by its old
# tab and header, also where it moved to another tab (reader_handover.resolve).
import reader_handover  # noqa: E402
from openpyxl.utils import quote_sheetname  # noqa: E402

RETIRED = pytest.mark.skip(reason="R45 retired: pinned the old reader layout (Jake 2026-12-10, decision 4)")


def _open(path):
    wb = openpyxl.load_workbook(path)
    reader_handover.as_built(wb)
    return wb


def _tab(wb, old: str):
    return wb[reader_handover.find_tab(wb, old)]


def _hcol(ws, header):
    return next((c for c in range(1, ws.max_column + 1) if ws.cell(4, c).value == header), None)


def _place(wb, tab: str, header: str):
    """(sheet, column) of the column the old reader had at (tab, header), on the new reader."""
    def have(t, h):
        return t in wb.sheetnames and _hcol(wb[t], h) is not None
    t, h = reader_handover.resolve(reader_handover.find_tab(wb, tab), header, have)
    if not have(t, h) and have(t, header):         # as_built put the old header back on the moved column
        h = header
    return wb[t], _hcol(wb[t], h)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """The shared plain build of the 15 real dumps (tests/shared_build.py)."""
    rec = plain_build(tmp_path_factory, "p1")
    assert "error" not in rec["stats"], rec["stats"]
    return {"dir": rec["dir"], "audit": rec["audit"], "reader": rec["reader"], "stats": rec["stats"],
            "headlines": rec["headlines"], "locations": rec["locations"], "asof": rec["asof"]}


# ================================================================================================== P1-1 / P1-3
def test_p1_1_two_files_the_reader_tabs_in_order_and_the_audit_file_whole(built):
    # R45 lane T: the reader's tab list and order are retired (LAYOUT). The audit file's tabs and the build are kept.
    # r = openpyxl.load_workbook(built["reader"])
    # assert r.sheetnames == READER_TABS
    # assert r["_data"].sheet_state == "hidden"
    a = openpyxl.load_workbook(built["audit"], read_only=True)
    for tab in ("Master", "A1 Infrastructure", "A2 Coordination", "A3 Revenue Buyback", "A4 Permanent Burn",
                "CP Comparability", "Flows", "Credibility", "Trajectory", "Charts", "Config & Sources", "Gap Report",
                "Review Queue", "Staging", "Run Log", "Data", "Monthly", "Coverage"):
        assert tab in a.sheetnames, tab
    assert built["stats"]["failed"] == 0


def test_p1_1_a_reader_that_cannot_be_built_says_so_and_is_never_left_stale(tmp_path, monkeypatch):
    import build_workbook as bw
    monkeypatch.setattr(reader, "build_reader", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    bw.READER_STATS.clear()
    out = bw.write_reader(openpyxl.Workbook(), tmp_path / "r.xlsx", tmp_path / "audit.xlsx", pd.Timestamp("2026-10-27"))
    assert out["error"] == "RuntimeError: boom"
    ws = openpyxl.load_workbook(tmp_path / "r.xlsx").active
    assert ws.title == "READER NOT BUILT" and "every figure is on audit.xlsx" in ws["A1"].value


def test_p1_1_the_run_writes_the_reader_and_the_audit_file():
    import token_metrics as tm
    assert tm.WORKBOOK.name == "token_metrics.xlsx" and tm.AUDIT_WORKBOOK.name == "token_metrics_audit.xlsx"
    src = (ROOT / "token_metrics.py").read_text(encoding="utf-8")
    # R44 lane SP (Jake 2026-12-08, speed item 2): a third call, --build-run, builds a rerun's deferred workbook once
    # (was == 2 and == 2)
    assert src.count("build_workbook(st, AUDIT_WORKBOOK") == 3 and src.count("reader_path=WORKBOOK") == 3


# ================================================================================================== P1-2
def _value_cells(ws, first_row=5):
    """(cell, header) for every body cell of a reader tab (group rows skipped)."""
    heads = {c: ws.cell(4, c).value for c in range(1, ws.max_column + 1)}
    for r in range(first_row, ws.max_row + 1):
        if ws.cell(r, 2).value is None:                  # an archetype group row
            continue
        for c in range(3, ws.max_column + 1):
            yield ws.cell(r, c), heads[c]


@RETIRED
def test_p1_2_headers_are_short_plain_and_defined(built):
    r = openpyxl.load_workbook(built["reader"])
    defs = {(row[0].value, row[2].value) for row in r["Definitions"].iter_rows(min_row=4) if row[0].value}
    for tab in ("Summary", "A3 Revenue Buyback"):
        ws = r[tab]
        for c in range(1, ws.max_column + 1):
            h = ws.cell(4, c).value
            assert h and len(h) <= 35, (tab, h)
            assert not re.search(r"\bQ-?\d\b|\b[GDP]\d+\b|config|_usd|_tokens", h), (tab, h)
            assert ws.cell(4, c).comment is not None, (tab, h)
            assert (tab, h) in defs, (tab, h)


@RETIRED
def test_p1_2_a_value_cell_is_a_number_or_one_short_code(built):
    r = openpyxl.load_workbook(built["reader"])
    text_cols = {"What changed"}
    for tab in ("Summary", "A3 Revenue Buyback"):
        ws = r[tab]
        for c, h in _value_cells(ws):
            v = c.value
            if v is None or h in text_cols or c.number_format == "@":
                continue
            if isinstance(v, str) and v.startswith("="):
                assert "_data!" in v or "_series!" in v, (tab, c.coordinate, v)
                continue
            if isinstance(v, (int, float)):
                continue
            # R20: "history filling - forms on <date>" is the code with its forming day (was: v in CODES)
            # R44 lane PL (Jake 2026-12-08): "blocked until <date>" is the code with the day it clears (Plume's key
            # quarters, config.KEY_QUARTER_BLOCKED_DATED). Was: v in CODES or history filling only
            assert v in CODES or v.startswith(("history filling - ", reader.BLOCKED_UNTIL)), (tab, c.coordinate, h, v)
            assert c.comment is not None and c.comment.text, (tab, c.coordinate)
            # P4-Q8: the reader carries the look - a code is grey italic centred (P2g-4), not its P1 colour
            assert c.font.color.rgb.endswith(reader_look.GREY) and c.font.i, (tab, c.coordinate)
            # R20: "history filling - forms on <date>" is a sentence, not a short code: it keeps its column's alignment
            assert c.alignment.horizontal == "center" or v.startswith("history filling - "), (tab, c.coordinate)


def test_p1_2_codes_and_plain_words():
    assert reader.code_of("BLOCKED — NEAR'S LOCKUP RULE CANNOT FORM") == "blocked"
    assert reader.code_of("MISSING [D — ROUTE NOT FILLED]") == "not wired"
    assert reader.code_of("none available") == "by design"
    assert reader.code_of("n/a") == "n/a" and reader.code_of("") == "n/a"
    s = reader.plain("Revenue Q0 (G13 6, Jake 2026-10-21) beside (config.CURRENT_EMISSION_RATE) the Q-1 figure")
    assert "Q0" not in s and "G13" not in s and "config" not in s
    assert "last 90 days" in s and "the 90 days before" in s


# ================================================================================================== P1-5
def test_p1_5_periods_are_like_for_like_windows_and_a_short_history_is_said():
    d = pd.date_range("2026-01-01", "2026-10-26")
    s = pd.Series(1.0, index=d)
    s.loc["2026-10-20":] = 2.0
    v, why = reader.revenue_growth(s, 7, pd.Timestamp("2026-10-27"))
    assert v == pytest.approx(14 / 7 - 1) and "2026-10-20..2026-10-26 against 2026-10-13..2026-10-19" in why
    v, why = reader.revenue_growth(s, 365, pd.Timestamp("2026-10-27"))
    assert v is None and "730 days" in why and "held from 2026-01-01" in why
    p = pd.Series([1.0, 1.5], index=pd.to_datetime(["2026-09-27", "2026-10-27"]))
    assert reader.price_change(p, 30, pd.Timestamp("2026-10-27"))[0] == pytest.approx(0.5)
    assert reader.price_change(p, 7, pd.Timestamp("2026-10-27"))[0] is None


def test_p1_5_the_selector_drives_the_period_columns_live_custom_included(built):
    """P2a (Jake 2026-10-27): the selector (1D … 3Y, custom) drives every growth and price-change column from the one
    cell — each a formula on the daily series in `_series`, equal to the Python definition for every period."""
    import xlcalc
    import store as sm
    r = _open(built["reader"])
    # R45 lane T: the two period columns moved from Summary to Compare, with the selector (B2, D2) (the handover)
    ws, pcol = _place(r, "Summary", "Price change, selected period")
    gws, gcol = _place(r, "Summary", "Revenue growth, selected period")
    assert gws.title == ws.title
    tab = ws.title
    assert ws["B2"].value == "90D" and ws.data_validations.dataValidation
    assert "custom" in ws.data_validations.dataValidation[0].formula1
    rows ={ws.cell(rr, 1).value: rr for rr in range(5, ws.max_row + 1) if ws.cell(rr, 2).value}
    st = sm.Store(str(built["dir"] / "metrics.db")) if (built["dir"] / "metrics.db").exists() else None
    long = None
    if st is None:
        import measuring_guard as mg
        from real_dump import to_store
        db = built["dir"] / "series.db"
        for pl in mg._payloads():
            to_store(pl, db)
        st = sm.Store(str(db))
    try:
        long = st.load_long()
    finally:
        st.close()
    seen = 0
    for period, days in (("30D", 30), ("1Y", 365), ("custom", 45)):
        ws["B2"] = period
        ws["D2"] = 45
        X = xlcalc.Workbook(r)
        for name, rr in rows.items():
            s = long[(long.project == name) & (long.metric == "price_usd")]
            s = s.assign(date=pd.to_datetime(s.date).dt.normalize()).groupby("date")["value"].last().sort_index()
            want, _why = reader.price_change(s, days, built["asof"])
            got = X.value(tab, rr, pcol)
            if want is None:
                assert got == "n/a", (period, name, got)
            else:
                assert got == pytest.approx(want, rel=1e-9), (period, name, got, want)
                seen += 1
            g = X.value(tab, rr, gcol)
            # PR1B.10a: a window carried by a few days reads "lumpy" (config.LUMPY_SHARE)
            assert isinstance(g, float) or g in ("n/a", "lumpy"), (period, name, g)
    assert seen > 0


def test_p1_6_the_a1_key_needs_two_years_and_says_so():
    d = pd.date_range("2025-10-27", "2026-10-27")
    g = {("X", "settlement_volume_365d_usd"): pd.DataFrame({"date": d, "value": 100.0}),
         ("X", "circulating_supply_used"): pd.DataFrame({"date": d, "value": 10.0})}
    v, why = reader.settlement_key(g, "X")
    assert v == pytest.approx(0.0) and "2025-10-27 to 2026-10-27" in why
    g[("X", "settlement_volume_365d_usd")] = pd.DataFrame({"date": d[100:], "value": 100.0})
    v, why = reader.settlement_key(g, "X")
    assert v is None and "two years of history" in why


# ================================================================================================== P1-6
def test_p1_6_each_group_is_ranked_by_its_key_and_the_unmeasured_rank_last(built):
    import xlcalc
    r = _open(built["reader"])
    # R45 lane T: the key and the rank moved from Summary to Compare (the handover). Compare is one list sorted by net
    # holder yield, with no archetype group rows, so each group is read as the old Summary showed it: the projects of
    # one primary archetype, in the order of their rank (a numbered rank first, then the rest as listed).
    ws, kc = _place(r, "Summary", "Archetype key")
    rws, rc = _place(r, "Summary", "Rank in archetype")
    assert rws.title == ws.title
    X = xlcalc.Workbook(r)
    by_arch: dict = {}
    for rr in range(5, ws.max_row + 1):
        if ws.cell(rr, 2).value:
            prim = reader._primary(config.PROJECT_BY_NAME[ws.cell(rr, 1).value])
            by_arch.setdefault(prim, []).append((X.value(ws.title, rr, kc), X.value(ws.title, rr, rc),
                                                 ws.cell(rr, rc).comment.text, ws.cell(rr, 1).value, prim))
    groups = [sorted(g, key=lambda x: (0, x[1]) if isinstance(x[1], (int, float)) else (1, 0))
              for _a, g in sorted(by_arch.items())]
    # (was: the four archetype group rows of Summary)
    # groups, cur = [], None
    # for rr in range(5, ws.max_row + 1):
    #     if ws.cell(rr, 2).value is None and ws.cell(rr, 1).value:
    #         cur = []
    #         groups.append(cur)
    #         continue
    #     if ws.cell(rr, 2).value:
    #         cur.append((X.value("Summary", rr, kc), X.value("Summary", rr, rc), ws.cell(rr, rc).comment.text,
    #                     ws.cell(rr, 1).value, reader._primary(config.PROJECT_BY_NAME[ws.cell(rr, 1).value])))
    assert len(groups) == 4
    for g in groups:
        g = [x for x in g if x[1] != "parked"]
        # R21 (Jake 2026-11-25, decision 5): a programme labelled paused / off (config.ARCHETYPE_STATUS) is not ranked
        # on its key — "unranked" with its label, even where the key is a number (Aave, R22: "paused since 19 Apr 2026")
        labelled = [x for x in g if x[1] == "unranked" and x[2].startswith("Unranked — ")]
        assert all(x[2].startswith(f"Unranked — {config.archetype_status(x[3], x[4])}:") for x in labelled), labelled
        g = [x for x in g if x not in labelled]
        # P4-Q5a / R44 (Jake 2026-11-03, 2026-12-08): "no new supply" (A3) and "no emissions" (A2) are measured
        # answers that rank FIRST, above every number; every other text is unmeasured and sorts last
        top = (reader.NO_NEW_SUPPLY, reader.NO_EMISSIONS)
        lead = next((i for i, x in enumerate(g) if x[0] not in top), len(g))
        assert all(x[0] not in top for x in g[lead:]), "a rank-first key sorts above every number"
        keys = [x[0] for x in g]
        nums = [k for k in keys if isinstance(k, float)]
        assert nums == sorted(nums, reverse=True)
        first_text = next((i for i, k in enumerate(keys) if i >= lead and not isinstance(k, float)), len(keys))
        assert [x[1] for x in g[:first_text]] == list(range(1, first_text + 1))
        assert all(not isinstance(k, float) for k in keys[first_text:]), "the unmeasured sort last"
        # P2a A1: no measured key reads "unranked", the reason in the comment
        assert all(x[1] == "unranked" and "Unranked" in x[2] for x in g[first_text:])


def test_p1_6_the_a3_key_is_the_dilution_ratio_on_the_burned_buyback(built):
    """P4-Q5a (was: the key is the dilution ratio without its unlock leg, P1-6): the key is BURNED ÷ (emissions +
    unlocks), so it never exceeds RETIREMENT ÷ DILUTION (retired = burned + held over the same denominator, at the rate
    in force where declared) and equals it where everything bought is burned."""
    import build_workbook as bw
    import xlcalc
    a = openpyxl.load_workbook(built["audit"])
    X = xlcalc.Workbook(a)
    ws = a["A3 Revenue Buyback"]
    hdr = {ws.cell(4, c).value: c for c in range(1, ws.max_column + 1)}
    # R20: A3's key is revenue to holders ÷ new supply ($); the burned ÷ (emissions + unlocks) figure this test holds
    # against retirement ÷ dilution is kept as a reference column (bw.A3_BURNED_HEAD; was bw.A3_KEY_HEAD)
    kc, dc, nc = hdr[bw.A3_BURNED_HEAD], hdr[bw.RETIRE_VS_DILUTION_HEAD], hdr[bw.RETIRE_VS_DILUTION_NOW_HEAD]
    checked = equal = 0
    for rr in range(5, ws.max_row + 1):
        name = ws.cell(rr, 1).value
        if name not in config.PROJECT_BY_NAME:
            continue
        k = X.value("A3 Revenue Buyback", rr, kc)
        ref = X.value("A3 Revenue Buyback", rr, nc if name in config.CURRENT_EMISSION_RATE else dc)
        if not isinstance(k, float) or not isinstance(ref, float):
            continue
        assert k <= ref * (1 + 1e-9) + 1e-12, (name, k, ref)        # held buybacks only add to the retired side
        rows = config.BUYBACK_DESTINATION_SHARES.get(name) or []
        if rows and all(r.get("burn", 0.0) == 1.0 for r in rows):
            assert k == pytest.approx(ref, rel=1e-9), name
            equal += 1
        checked += 1
    assert checked >= 3 and equal >= 1


# ================================================================================================== P1-9
def test_p1_9_every_headline_shown_on_the_reader_equals_its_audit_value(built):
    import sanity
    import xlcalc
    a, r = openpyxl.load_workbook(built["audit"]), _open(built["reader"])     # R45: the reader cells as written
    XA, XR = xlcalc.Workbook(a), xlcalc.Workbook(r)
    a3 = [h for h in built["headlines"] if h["sheet"] == "A3 Revenue Buyback"]
    assert a3 and all((h["sheet"], h["project"], h["header"]) in built["locations"] for h in a3)
    numbers = 0
    for h in a3:
        sheet, ref = built["locations"][(h["sheet"], h["project"], h["header"])]
        sheet = reader_handover.find_tab(r, sheet)                              # R45: the tab by its new name
        ca, cr = a[h["sheet"]][h["cell"]], r[sheet][ref]
        va = sanity.stated_number(XA.value(h["sheet"], ca.row, ca.column))
        vr = XR.value(sheet, cr.row, cr.column)
        if va is None:
            # P2a A2: an EMPTY audit cell reads a code too (by design / n/a with its reason), never a blank
            assert vr in CODES, (h["project"], h["header"], vr)
        else:
            assert vr == pytest.approx(float(va), rel=1e-12), (h["project"], h["header"])
            numbers += 1
    assert numbers >= 20
    # every other headline stays on the audit file at its own cell
    rest = [h for h in built["headlines"] if h["sheet"] != "A3 Revenue Buyback"]
    assert rest
    for h in rest:
        c = a[h["sheet"]][h["cell"]]
        assert a[h["sheet"]].cell(4, c.column).value == h["header"] and a[h["sheet"]].cell(c.row, 1).value == h["project"]


def test_p1_9_the_column_map_names_every_master_and_a3_column(built):
    import build_workbook as bw
    rows = list(csv.DictReader(open(built["dir"] / "reader_column_map.csv", encoding="utf-8")))
    a = openpyxl.load_workbook(built["audit"], read_only=True)
    for tab in ("Master", "A3 Revenue Buyback"):
        ws = a[tab]
        heads = [c.value for c in next(ws.iter_rows(min_row=4, max_row=4)) if isinstance(c.value, str)]
        mapped = {x["audit_header"] for x in rows if x["audit_tab"] == tab}
        assert set(heads) <= mapped, set(heads) - mapped
    key = [x for x in rows if x["audit_header"] == bw.A3_KEY_HEAD]
    assert key and key[0]["reader_tab"] == reader_handover.new_tab("A3 Revenue Buyback") and \
        key[0]["reader_header"] == reader.ARCHETYPE_KEYS[3][0]            # R20: revenue to holders ÷ new supply
    others = {x["audit_tab"] for x in rows if x["audit_column"] == "(all)"}
    assert {"Data", "Run Log", "Coverage", "Credibility"} <= others


def test_p1_9_the_guard_reads_a_headline_at_its_new_location(tmp_path, monkeypatch):
    import measuring_guard as mg
    import xlcalc
    a, r = openpyxl.Workbook(), openpyxl.Workbook()
    a.active.title = r.active.title = "A3 Revenue Buyback"
    a.active["C5"], r.active["F9"] = 1.0, 2.0
    r.save(tmp_path / "reader.xlsx")
    monkeypatch.setattr(reader, "HEADLINE_LOCATIONS", {("A3 Revenue Buyback", "P", "H"): ("A3 Revenue Buyback", "F9")})
    value = mg.headline_reader(a, xlcalc.Workbook(a), tmp_path / "reader.xlsx")
    assert value({"sheet": "A3 Revenue Buyback", "project": "P", "header": "H", "cell": "C5"}) == 2.0
    assert value({"sheet": "A3 Revenue Buyback", "project": "Q", "header": "H", "cell": "C5"}) == 1.0


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice not installed")
def test_p1_1_libreoffice_agrees_with_every_stored_reader_value(built, tmp_path):
    import recalc_check
    shutil.copy(built["reader"], tmp_path / "reader.xlsx")
    out = recalc_check.check(tmp_path / "reader.xlsx", 300)
    assert out.get("formulas", 0) > 100 and out["mismatches"] == 0 and out["errors"] == 0, json.dumps(out)[:800]


@RETIRED
def test_p1_8_a3_blocks_in_order_and_the_rest_in_four_collapsed_groups(built):
    from openpyxl.utils import get_column_letter
    ws = openpyxl.load_workbook(built["reader"])["A3 Revenue Buyback"]
    labels = [ws.cell(3, c).value for c in range(1, ws.max_column + 1) if ws.cell(3, c).value]
    assert labels[:4] == ["(a) Rank key", "(b) Valuation", "(c) Trajectory", "(d) Drivers"]
    assert labels[4:] == ["(e) More: capture", "(e) More: supply and dilution", "(e) More: business",
                          "(e) More: context"][:len(labels) - 4] and len(labels) == len(set(labels))
    e0 = next(c for c in range(1, ws.max_column + 1) if str(ws.cell(3, c).value or "").startswith("(e)"))
    for c in range(1, ws.max_column + 1):
        hidden = ws.column_dimensions[get_column_letter(c)].hidden
        assert hidden == (c >= e0), (c, ws.cell(4, c).value)
    assert not any(str(ws.cell(4, c).value).startswith("Detail") for c in range(1, ws.max_column + 1))


# ============================================================================================= P2a (the walkthrough build)
def _rows_of(ws):
    return {ws.cell(r, 1).value: r for r in range(5, ws.max_row + 1) if ws.cell(r, 2).value is not None}


def _col_of(ws, header):
    return next(c for c in range(1, ws.max_column + 1) if ws.cell(4, c).value == header)


def test_p2a_tabs_in_order_and_nothing_blank(built):
    r = _open(built["reader"])
    # R45 lane T: the tab list and order are retired (LAYOUT). Nothing blank is kept, on the tabs by their new names.
    # assert r.sheetnames == READER_TABS
    # assert r["_data"].sheet_state == r["_series"].sheet_state == "hidden"
    assert built["stats"]["blank_unexplained"] == 0, built["stats"]["blank_cells"]
    for tab in ("Summary", "A1 Infrastructure", "A2 Coordination", "A3 Revenue Buyback", "A4 Permanent Burn",
                "Comparison", "Business"):
        ws = _tab(r, tab)
        for rr in _rows_of(ws).values():
            for c in range(1, ws.max_column + 1):
                assert ws.cell(rr, c).value not in (None, ""), (tab, ws.cell(rr, c).coordinate, ws.cell(4, c).value)


def test_p2a_a1_no_measured_key_reads_unranked_and_a_parked_project_is_outside_the_ranks(built, monkeypatch):
    # the build's as-of day for reader.parked_reason (Aerodrome), not the process's leftover cache (as R13 below)
    monkeypatch.setattr(reader, "_AERO_PARK", {"day": built["asof"]})
    r = _open(built["reader"])
    # R45 lane T: the rank and the key moved from Summary to Compare (the handover)
    ws, rc = _place(r, "Summary", "Rank in archetype")
    kws, kc = _place(r, "Summary", "Archetype key")
    assert kws.title == ws.title
    rows = _rows_of(ws)
    for name, rr in rows.items():
        rank, key = ws.cell(rr, rc).value, ws.cell(rr, kc).value
        if reader.parked_reason(name):
            assert rank == "parked" and ws.cell(rr, rc).comment.text.startswith("PARKED"), name
            # assert ws.cell(rr, 4).fill.fgColor.rgb.endswith("EDEDED"), "a parked row is greyed"   # R45: LAYOUT
        elif key in (reader.NO_NEW_SUPPLY, reader.NO_EMISSIONS):   # R44 (Jake 2026-12-08): measured, ranked first
            assert rank != "unranked", (name, key, rank)
        elif isinstance(key, str) and not key.startswith("="):
            assert rank == "unranked" and "Unranked" in ws.cell(rr, rc).comment.text, (name, key, rank)
    wm = rows.get("World Mobile")      # R37 / R38b (Jake 2026-11-30): unparked — judged and ranked like the rest
    assert wm and not reader.parked_reason("World Mobile") and ws.cell(wm, rc).value != "parked"


def test_p2a_a2_a_blank_audit_cell_reads_a_code_with_its_reason(built):
    r = _open(built["reader"])
    ws, pc = _place(r, "Summary", "Payout ratio")          # R45: moved to Compare (the handover)
    rows = _rows_of(ws)
    # P3-1 (R1 / R2, Jake 2026-11-02): Plume, Morpho and Aethir now credit a MEASURED 0 (no payout mechanism) and
    # Ethereum its fee burn, so their payout cells are no longer empty audit cells — projects with no holder value
    # declared at all keep the by-design code
    seen = 0
    for name in ("Bitcoin", "Zcash", "Bittensor", "Virtuals", "peaq"):
        if name in rows:
            c = ws.cell(rows[name], pc)
            assert c.value == "by design" and "no revenue-funded value to holders" in c.comment.text, (name, c.value)
            seen += 1
    assert seen >= 1


def test_p2a_a3_a_payout_above_one_says_what_funds_the_excess(built):
    import xlcalc
    r = _open(built["reader"])
    X = xlcalc.Workbook(r)
    ws, pc = _place(r, "Summary", "Payout ratio")          # R45: moved to Compare (the handover)
    seen = 0
    for name, rr in _rows_of(ws).items():
        v = X.value(ws.title, rr, pc)
        if isinstance(v, float) and v > 1:
            bc = (config.HOLDER_VALUE.get(name) or {}).get("burn_credited")
            # R10.B2b: a burn credited BESIDE a buyback (Near; Hyperliquid from R42d) is a payout, read as one
            if bc and not bc.get("with_buyback"):
                # P3-1c (R2): the fee burn IS the revenue — 1.0 by definition; the cell says so, not "Above 1.0x"
                assert "by definition" in ws.cell(rr, pc).comment.text, name
                continue
            assert "Above 1.0x" in ws.cell(rr, pc).comment.text and "gross fees" in ws.cell(rr, pc).comment.text, name
            seen += 1
    assert seen >= 1


def test_p2a_a4_a_status_driven_zero_keeps_its_zero_and_shows_the_status(built):
    import xlcalc
    r = _open(built["reader"])
    X = xlcalc.Workbook(r)
    for head in ("Holder value yield", "Archetype key"):
        # R45 lane T: each column where the new reader has it (the key moved to Compare; the handover)
        ws, col = _place(r, "Summary", head)
        rr = _rows_of(ws)["Fluid"]
        c = ws.cell(rr, col)
        if head == "Archetype key":
            # R21 (decision 5): the key reads what the data reads (0 only where the data says 0), with the label;
            # the rank is "unranked"
            v = X.value(ws.title, rr, c.column)
            assert v == 0.0 or isinstance(v, str), v
            assert "paused" in (c.number_format + (c.comment.text if c.comment else "")), head
            rws, rc = _place(r, "Summary", "Rank in archetype")
            assert rws.cell(_rows_of(rws)["Fluid"], rc).value == "unranked"
            continue
        assert X.value(ws.title, rr, c.column) == 0.0, head
        # R20: the key's label is the programme's status ("paused"); the halt's date stays in the comment
        # R45 lane T: the status label in the number format is retired (LAYOUT: the look shows it its own way)
        # assert ("halted since 2026-05-11" in c.number_format or "paused" in c.number_format) and \
        #     "2026-05-11" in c.comment.text, head
        assert "2026-05-11" in c.comment.text, head
    assert reader.status_note(config.PROJECT_BY_NAME["Maple"], "staking").startswith("ended since 2025-11")


def test_p2a_a5_a_pre_minted_zero_net_supply_change_says_releases_are_dilution(built):
    """PR1.S8 (Jake 2026-11-05) moved this pin: Summary's net supply change is the change in CIRCULATING supply (releases
    included), so a pre-minted supply no longer reads a mint − burn 0 there; every number says what it is."""
    import xlcalc
    r = _open(built["reader"])
    X = xlcalc.Workbook(r)
    ws, nc = _place(r, "Summary", "Net supply change, % a year")         # R45: moved to Compare (the handover)
    seen = 0
    for name, rr in _rows_of(ws).items():
        if isinstance(X.value(ws.title, rr, nc), float) and reader.is_premint(config.PROJECT_BY_NAME[name]):
            assert "change in CIRCULATING supply" in ws.cell(rr, nc).comment.text, name
            seen += 1
    assert seen >= 3


def test_p2a_a6_a_quarter_change_inherits_the_state_of_what_it_compares():
    asof = pd.Timestamp("2026-10-13")
    t = {"vals": [2.0, 1.0, None, None], "row": 9, "break": "", "modelled": "", "trend": "", "t12m": None,
         "t12m_prev": None}
    assert reader._quarter_change(t, asof)[:2] == ("ok", 1.0)
    assert reader._quarter_change(dict(t, **{"break": "SERIES BREAK 2026-10-12 — x"}), asof)[0] == "blocked"
    assert reader._quarter_change(dict(t, **{"break": "SERIES BREAK 2025-01-12 — x"}), asof)[0] == "ok"
    k, v, why = reader._quarter_change(dict(t, trend="▲ · T12M +17% (rolling T12M)", t12m=12.0, t12m_prev=10.0), asof)
    # PR1.S3 (Jake 2026-11-05): a lumpy series' change is read on the quarters shown (latest vs −1 qtr), the T12M named
    assert k == "ok" and v == pytest.approx(1.0) and "trailing-12-month" in why
    k, v, why = reader._quarter_change(dict(t, modelled="Q-1"), asof)
    assert k == "modelled" and "MODELLED" in why


def test_p2a_a7_what_changed_follows_the_selector(built):
    import xlcalc
    r = _open(built["reader"])
    ws, wc = _place(r, "Summary", "What changed")          # R45: moved to Compare with the selector (the handover)
    rows = _rows_of(ws)
    # R45 lane T: the selector's address in the formula text is retired (LAYOUT). The texts following the selector,
    # below, are kept.
    # assert all("Summary!$B$2" in str(ws.cell(rr, wc).value) for n, rr in rows.items()
    #            if str(ws.cell(rr, wc).value).startswith("="))
    texts = {}
    for period in ("7D", "1Y"):
        ws["B2"] = period
        X = xlcalc.Workbook(r)
        texts[period] = {n: X.value(ws.title, rr, wc) for n, rr in rows.items()}
    assert any(str(v).startswith(("over 7D", "no figure moved")) for v in texts["7D"].values())
    assert any(texts["7D"][n] != texts["1Y"][n] for n in rows)


@RETIRED
def test_p2a_b_archetype_tabs_are_built_like_a3_with_their_keys(built):
    r = openpyxl.load_workbook(built["reader"])
    defs = {(row[0].value, row[2].value) for row in r["Definitions"].iter_rows(min_row=4) if row[0].value}
    keys = {"A1 Infrastructure": "Settlement per token, 1-yr change", "A2 Coordination": reader.ARCHETYPE_KEYS[2][0],
            "A3 Revenue Buyback": reader.ARCHETYPE_KEYS[3][0], "A4 Permanent Burn": "Burn ÷ issuance (x)"}   # R20
    for tab, key in keys.items():
        ws = r[tab]
        labels = [ws.cell(3, c).value for c in range(1, ws.max_column + 1) if ws.cell(3, c).value]
        assert labels[:4] == ["(a) Rank key", "(b) Valuation", "(c) Trajectory", "(d) Drivers"], (tab, labels)
        assert ws.cell(4, 3).value == key and "Higher is better" in ws.cell(4, 3).comment.text, tab
        for c in range(1, ws.max_column + 1):
            h = ws.cell(4, c).value
            assert h and len(h) <= 35 and (tab, h) in defs, (tab, h)
        assert not any(re.search(r"Δ(30d|3m|6m|9m)$", str(ws.cell(4, c).value)) for c in range(1, ws.max_column + 1))


def test_p2a_b_comparison_is_sorted_by_net_holder_yield_and_marks_the_archetype(built, monkeypatch):
    # the build's as-of day for reader.parked_reason (Aerodrome), not the process's leftover cache (as R13 below)
    monkeypatch.setattr(reader, "_AERO_PARK", {"day": built["asof"]})
    import xlcalc
    r = _open(built["reader"])                              # R45: Comparison is now Compare (the handover)
    X = xlcalc.Workbook(r)
    ws, nc = _place(r, "Comparison", "Net holder yield")
    _aws, ac = _place(r, "Comparison", "Primary archetype")
    vals = [(n, X.value(ws.title, rr, nc)) for n, rr in _rows_of(ws).items() if not reader.parked_reason(n)]
    nums = [v for _n, v in vals if isinstance(v, float)]
    assert nums == sorted(nums, reverse=True) and nums
    first_text = next((i for i, (_n, v) in enumerate(vals) if not isinstance(v, float)), len(vals))
    assert all(not isinstance(v, float) for _n, v in vals[first_text:])
    assert all(str(ws.cell(rr, ac).value).startswith("A") for rr in _rows_of(ws).values())


def test_p2a_b_business_shows_constant_price_growth_for_protocols(built):
    r = _open(built["reader"])                              # R45: the codes as the reader wrote them (handover)
    ws = _tab(r, "Business")
    cc, rows = _col_of(ws, "TVL change at constant prices"), _rows_of(ws)
    for name, rr in rows.items():
        p = config.PROJECT_BY_NAME[name]
        v = ws.cell(rr, cc).value
        if reader._primary(p) == 1:
            assert v == "by design", name
        elif "protocol_tvl_constant_price_usd" in config.metrics_for_project(p):
            ok = str(v).startswith("=") and "_series!" in v
            assert ok or (v == "n/a" and "No daily" in ws.cell(rr, cc).comment.text), (name, v)
    unit = _col_of(ws, "Unit of demand")
    assert not any("_usd" in str(ws.cell(rr, unit).value) for rr in rows.values()), "plain words, not series keys"


def test_p2a_b_charts_read_data_and_leave_out_the_parked(built):
    r = openpyxl.load_workbook(built["reader"])
    ws = r["Charts"]
    assert len(ws._charts) >= 4
    notes = [ws.cell(rr, 1).value for rr in (29, 61, 93, 125)]
    parked = [p["name"] for p in config.PROJECTS if reader.parked_reason(p["name"])]
    assert all(n and n.startswith("Not shown:") for n in notes)
    assert all(all(f"{x} (parked)" in n for x in parked) for n in notes)


@RETIRED
def test_p2a_c_about_describes_the_file_as_it_is(built, monkeypatch):
    r = openpyxl.load_workbook(built["reader"])
    text = "\n".join(str(c.value) for c in r["About"]["A"] if c.value)
    assert "Coming next" not in text and "Stage" not in text
    # R20: A3's display name is "A3 Revenue to holders" (was "A3 Revenue buyback")
    for k in ("A1 Infrastructure", "A2 Coordination", reader.ARCHETYPE_NAMES[3], "A4 Permanent burn", "Summary!B2",
              "custom", "parked", "token_metrics_audit.xlsx", "Data as of"):
        assert k in text, k
    # R13: the count is taken ON THE BUILD'S AS-OF DAY. reader.parked_reason caches Aerodrome's park reason for the build
    # made in this process; when the shared build is loaded from its disk copy (another worker built it) no build ran
    # here, and the reason was computed for today instead — "2 == 1" once Aerodrome is parked on the dump's as-of day
    # and not today (was: no as-of set before the count)
    monkeypatch.setattr(reader, "_AERO_PARK", {"day": built["asof"]})
    assert sum(1 for line in text.splitlines() if line.startswith("Parked: ")) == sum(
        1 for p in config.PROJECTS if reader.parked_reason(p["name"]))


def test_p2a_e_the_column_map_places_every_new_tab_column_and_every_number_names_its_source(built):
    rows = list(csv.DictReader(open(built["dir"] / "reader_column_map.csv", encoding="utf-8")))
    a = openpyxl.load_workbook(built["audit"], read_only=True)
    for tab in ("A1 Infrastructure", "A2 Coordination", "A4 Permanent Burn", "CP Comparability"):
        heads = [c.value for c in next(a[tab].iter_rows(min_row=4, max_row=4)) if isinstance(c.value, str)]
        mapped = {x["audit_header"] for x in rows if x["audit_tab"] == tab}
        assert set(heads) <= mapped, (tab, set(heads) - mapped)
    r = _open(built["reader"])                              # R45: the notes as the reader wrote them (handover)
    for tab in ("Summary", "A1 Infrastructure", "A2 Coordination", "A3 Revenue Buyback", "A4 Permanent Burn",
                "Comparison", "Business"):
        ws = _tab(r, tab)
        for rr in _rows_of(ws).values():
            for c in range(3, ws.max_column + 1):
                cell = ws.cell(rr, c)
                if isinstance(cell.value, str) and cell.value.startswith("=") and cell.number_format != "General":
                    assert cell.comment and ("Working:" in cell.comment.text or "audit file" in cell.comment.text), \
                        (tab, cell.coordinate, ws.cell(4, c).value)


# ================================================================================================== P2b
def test_p2b_3_hyperliquid_a4_key_is_blocked_with_each_legs_covered_days(built):
    # P2b-3 (Jake 2026-10-27): the common-days ratio is NOT built; the cell says blocked and counts the covered days.
    ws = _tab(_open(built["reader"]), "A4 Permanent Burn")         # R45: the tab by its new name (handover)
    rows, kc = _rows_of(ws), _col_of(ws, "Burn ÷ issuance (x)")
    if "Hyperliquid" not in rows:
        # R20 (Jake's tags): Hyperliquid is off A4 (its conditional +A4 tag is OFF), so it has no A4 key cell to judge;
        # the check below stands for the day the tag is switched on
        assert 4 not in config.PROJECT_BY_NAME["Hyperliquid"]["archetypes"]
        return
    cell = ws.cell(rows["Hyperliquid"], kc)
    # R7.C2: with option C in force the issuance leg is option C's, which waits on the unlock release the dumps do not
    # hold — still never a ratio over a common window: blocked, naming the leg(s) short of the window
    # R7C.A1: on the dump refreshed from Jake's export both legs cover the window, so the key is a number — a number
    # only then (the audit cell's own coverage guard), else blocked with each leg's covered days
    if cell.value in ("blocked", "n/a"):
        covered = re.findall(r"covers (\d+) days of a 90-day window", cell.comment.text)
        assert len(covered) == 2 or "no rows for" in cell.comment.text, cell.comment.text
    else:
        assert isinstance(cell.value, str) and cell.value.startswith("=_data!"), cell.value
        a = openpyxl.load_workbook(built["audit"])
        data = a["Data"]
        hdr = {str(data.cell(1, c).value): c for c in range(1, data.max_column + 1)}
        cov_c = next(c for h, c in hdr.items() if h.startswith("Q0: days of the 90"))
        import xlcalc
        X = xlcalc.Workbook(a)
        days = [X.value("Data", r, cov_c) for r in range(2, data.max_row + 1)
                if data.cell(r, 1).value in ("Hyperliquid|gross_burn_tokens", "Hyperliquid|issuance_option_c_tokens")]
        assert len(days) == 2 and all(isinstance(d, (int, float)) for d in days) and abs(days[0] - days[1]) <= 9, days
    assert "COMMON" not in cell.comment.text.upper()


@RETIRED
def test_p2b_4_a1_interim_fees_over_issuance_beside_the_unchanged_rank_key(built):
    r = openpyxl.load_workbook(built["reader"])
    ws = r["A1 Infrastructure"]
    hdr = [ws.cell(4, c).value for c in range(1, ws.max_column + 1)]
    i = hdr.index("Fees ÷ issuance, Q0 (interim)")
    # the key stays the rank key. R20: the "6 months on 6 (interim)" column sits between the rank and this one (was:
    # hdr[i - 2:i] == [key, rank]) — the order kept: key, rank, then the interim columns
    k = hdr.index("Settlement per token, 1-yr change")
    assert hdr[k + 1] == "Rank in A1" and k + 1 < i
    rows = _rows_of(ws)
    assert rows
    for name, rr in rows.items():
        c = ws.cell(rr, i + 1)
        assert c.value not in (None, "") and c.comment is not None, name
        if not (isinstance(c.value, str) and not c.value.startswith("=")):
            assert "INTERIM — not the rank key" in c.comment.text and "Working: audit file, A1 Infrastructure!" \
                in c.comment.text, name
    assert ws.cell(4, i + 1).comment is not None and "INTERIM" in ws.cell(4, i + 1).comment.text
    defs = r["Definitions"]
    assert any(defs.cell(rr, 1).value == "A1 Infrastructure" and defs.cell(rr, 3).value ==
               "Fees ÷ issuance, Q0 (interim)" and "INTERIM" in defs.cell(rr, 4).value
               for rr in range(4, defs.max_row + 1))


# ================================================================================================== P2c
VALUE_TABS = ("Summary", "A1 Infrastructure", "A2 Coordination", "A3 Revenue Buyback", "A4 Permanent Burn",
              "Comparison", "Business")


def test_p2c_7_every_value_cell_comment_opens_with_a_plain_sentence(built):
    r = _open(built["reader"])                              # R45: the notes as the reader wrote them (handover)
    bad = []
    for tab in VALUE_TABS:
        ws = _tab(r, tab)
        for rr in _rows_of(ws).values():
            for c in range(3, ws.max_column + 1):
                cell = ws.cell(rr, c)
                if cell.comment is None:
                    continue
                t = cell.comment.text.strip()
                if t.startswith("Working:") or ("Working:" in t and not t.split("Working:")[0].strip()):
                    bad.append(f"{tab}!{cell.coordinate}")
    assert not bad, bad[:20]
    # A2's Trajectory cells (block (c)) say what, for whom and over which quarter before the reference
    ws = _tab(r, "A2 Coordination")
    rows = _rows_of(ws)
    c = ws.cell(rows["Aethir"], _col_of(ws, next(ws.cell(4, j).value for j in range(1, ws.max_column + 1)
                                                if str(ws.cell(4, j).value or "").endswith(", latest"))))
    head = c.comment.text.split("\n\n")[0]
    assert "for Aethir" in head and "90 days" in head and not head.startswith("Working:")


@RETIRED
def test_p2c_8_about_coverage_counts_equal_the_summary(built):
    import xlcalc
    wb = openpyxl.load_workbook(built["reader"])
    X = xlcalc.Workbook(wb)
    s, a = wb["Summary"], wb["About"]
    top = next(rr for rr in range(1, a.max_row + 1) if str(a.cell(rr, 1).value or "").startswith("Honest coverage"))
    heads = [a.cell(top + 1, j).value for j in range(1, a.max_column + 1)]
    assert heads[:5] == ["Archetype", "Projects", "Ranked", "Unranked", "Parked"]
    rk = _col_of(s, "Rank in archetype")
    kk = _col_of(s, "Archetype key")
    sections = reader._summary_sections(s)
    # R20: the display names ("A3 Revenue to holders", "A4 Permanent burn"; were the sheet titles)
    assert [x[0] for x in sections] == [reader.ARCHETYPE_NAMES[i] for i in (1, 2, 3, 4)]
    totals = [0] * 4
    for i, (label, lo, hi) in enumerate(sections):
        ranks = [X.value("Summary", rr, rk) for rr in range(lo, hi + 1)]
        keys = [X.value("Summary", rr, kk) for rr in range(lo, hi + 1)]
        want = [hi - lo + 1, sum(isinstance(v, float) and v > 0 for v in ranks), ranks.count("unranked"),
                ranks.count("parked")]
        got = [X.value("About", top + 2 + i, j) for j in range(2, 6)]
        assert a.cell(top + 2 + i, 1).value == label and got == [float(x) for x in want], (label, got, want)
        assert want[0] == want[1] + want[2] + want[3], label
        by_code = [X.value("About", top + 2 + i, j) for j in range(6, 6 + len(reader.COVERAGE_CODES))]
        assert by_code == [float(sum(1 for k, rv in zip(keys, ranks) if rv == "unranked" and (
            k == code or (code.endswith("*") and isinstance(k, str) and k.startswith(code[:-1])))))
                           for code, _w in reader.COVERAGE_CODES]             # R20: history filling* / interim*
        totals = [t + w for t, w in zip(totals, want)]
    assert [X.value("About", top + 2 + len(sections), j) for j in range(2, 6)] == [float(t) for t in totals]
    # the text is fixed: a formula in every figure cell, never a typed number
    for rr in range(top + 2, top + 3 + len(sections)):
        for j in range(2, len(heads) + 1):
            assert str(a.cell(rr, j).value).startswith("="), a.cell(rr, j).coordinate


def test_p2c_3_4_aerodrome_park_statement_audit_only_and_parked_headlines(built):
    r = _open(built["reader"])                              # R45: the cells and notes as written (handover)
    audit = openpyxl.load_workbook(built["audit"], read_only=True)
    if not reader.parked_reason("Aerodrome"):
        pytest.skip("Aerodrome is not parked on this build")
    # the audit file carries the full statement with its figures, on Aerodrome's Notes
    ws = audit["A3 Revenue Buyback"]
    hdr = {c.value: c.column for c in next(ws.iter_rows(min_row=4, max_row=4))}
    note = next(row[hdr["Notes"] - 1].value for row in ws.iter_rows(min_row=5) if row[0].value == "Aerodrome")
    # (the build's as-of predates the switch file's verified date, so it is parked; R8.1 closed the "primary source"
    # blocker, so its figures are no longer in the statement — the open condition is)
    assert note.startswith("PARKED — migration:") and "verified is not a date on or before today" in note
    # the reader's plain sentence names the same open condition (the switch is not verified on this build's date)
    assert reader.parked_reason("Aerodrome").startswith("PARKED — migration:") and \
        "not verified on this build's date" in reader.parked_reason("Aerodrome")
    # the reader says it in one plain sentence, without the audit figures
    a3 = _tab(r, "A3 Revenue Buyback")
    rows = _rows_of(a3)
    name_comment = a3.cell(rows["Aerodrome"], 1).comment.text
    assert config.AERODROME_PARK_PLAIN in name_comment and "497.7M" not in name_comment and "1,150M" not in name_comment
    # P2c-4: the three A3 cells are a number (the 10-13 fixture predates the migration) or the code 'parked'
    for head in ("Net absorption, 90 days (tokens)", "Net absorption incl. unlocks", "Retired ÷ (emissions + unlocks)"):
        v = a3.cell(rows["Aerodrome"], _col_of(a3, head)).value
        assert (isinstance(v, str) and v.startswith("=")) or v == "parked", (head, v)


def test_p2c_4_a_parked_headline_without_a_number_reads_parked(monkeypatch):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "A3 Revenue Buyback"
    sh = reader.Sheet(ws)
    col = reader.Col("Net absorption", "Net absorption Q0 (tokens).", reader.FMT_TOK)
    sh.cols += [reader.Col("Project", "The project.", reader.FMT_TOK), col]
    ws.cell(5, 1, "Aerodrome")
    ref = reader.put_code(sh, 5, col, "n/a", "n/a — no emissions row after the cutover")
    src = reader.Src("A3 Revenue Buyback", "AB7", "n/a", None, "n/a", None, "",
                     "Net absorption Q0 (tokens) = RETIRED buyback (burned + held) − emissions")
    ctx = reader.Ctx(None, None, None, {}, [], None, config, None,
                     {("A3 Revenue Buyback", "Aerodrome", src.header): {}}, {"A3 Revenue Buyback": sh})
    monkeypatch.setattr(reader, "parked_reason", lambda n: config.AERODROME_PARK_PLAIN if n == "Aerodrome" else "")
    ctx.record(src, "A3 Revenue Buyback", ref, "Aerodrome")
    assert ws[ref].value == "parked"
    assert ws[ref].comment.text.startswith(config.AERODROME_PARK_PLAIN) and "no emissions row" in ws[ref].comment.text
    # the accepted loss holds exactly while the project is parked (R8.1: unparked 2026-11-17, so it has lapsed)
    monkeypatch.setattr(config, "project_parked", lambda project, day=None: True)
    assert config.regression_allowance("Aerodrome", "A3 | " + src.header, on="2026-10-28")
    monkeypatch.setattr(config, "project_parked", lambda project, day=None: False)
    assert config.regression_allowance("Aerodrome", "A3 | " + src.header, on="2026-10-28") is None


# ================================================================================================== P5-1.7
def test_p5_1_7_uniswap_one_off_note_on_the_cells_and_in_project_notes(built):
    """The distributor's claims stay in dilution (e) and net holder yield; the CP cells carry the ONE-OFF note; Project
    notes holds the note and net holder yield without the distributor as TEXT (never a number a rank reads)."""
    a = openpyxl.load_workbook(built["audit"])
    ws = a["CP Comparability"]
    heads = {str(ws.cell(4, c).value or ""): c for c in range(1, ws.max_column + 1)}
    row = next(r for r in range(5, ws.max_row + 1) if ws.cell(r, 1).value == "Uniswap")
    for prefix in ("NET HOLDER YIELD", "Outflow (e)"):
        c = next(c for h, c in heads.items() if h.startswith(prefix))
        cm = ws.cell(row, c).comment
        assert cm and "ONE-OFF (outflow (e)" in cm.text and "cannot repeat at that scale" in cm.text, prefix
    r = openpyxl.load_workbook(built["reader"])
    pn = r["Project notes"]
    labels = {pn.cell(i, 1).value: i for i in range(5, pn.max_row + 1)}
    assert reader.TEXT_NOTE_ONE_OFF in labels and reader.TEXT_NOTE_NHY_WITHOUT in labels
    v = pn.cell(labels[reader.TEXT_NOTE_NHY_WITHOUT], 2).value
    assert isinstance(v, str) and v.endswith("stays the one with the claims counted.") and "%" in v, v
    owner = max(i for i in range(5, labels[reader.TEXT_NOTE_ONE_OFF]) if pn.cell(i, 1).value == "Uniswap")
    assert owner < labels[reader.TEXT_NOTE_NHY_WITHOUT], "the rows sit in Uniswap's block"


# ================================================================================================== P5-1.8
def test_p5_1_8_uniswap_buying_pressure_reads_by_design(built):
    """R21 (Jake 2026-11-25): Uniswap buys no UNI on the market — the buying-pressure cell is a declared 0 (was the
    by-design code); its burn-to-claim is the BURNS ON FLOAT line of net float pressure, never labelled buying."""
    import build_workbook as bw
    a = openpyxl.load_workbook(built["audit"])
    ws = a["CP Comparability"]
    c = next(c for c in range(1, ws.max_column + 1) if str(ws.cell(4, c).value or "") == bw.BUYING_PRESSURE_HEAD)
    row = next(r for r in range(5, ws.max_row + 1) if ws.cell(r, 1).value == "Uniswap")
    assert ws.cell(row, c).value == "=0"
    cb = next(c for c in range(1, ws.max_column + 1) if str(ws.cell(4, c).value or "") == bw.BURNS_HEAD)
    assert '|gross_burn_tokens"' in str(ws.cell(row, cb).value)
