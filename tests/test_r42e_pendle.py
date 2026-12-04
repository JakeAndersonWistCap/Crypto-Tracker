"""R42e lane PE (Jake 2026-12-04): C16 amended — Pendle's revenue line is V2 + Boros, holder revenue V2 only; the
frozen dump's revenue_usd (DefiLlama's parent, which holds Boros) is read as it stands (config.REVENUE_LEG_INSIDE)."""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import config  # noqa: E402
import real_dump as rd  # noqa: E402


def _frame(metric, rows, fetched_at="2026-12-04T00:00:00Z", source="defillama"):
    return pd.DataFrame({"date": [d for d, _ in rows], "project": "Pendle", "metric": metric,
                         "value": [float(v) for _, v in rows], "source": source, "tier": 1, "fetched_at": fetched_at})


def _days(a, b, v):
    return [(str(d.date()), v) for d in pd.date_range(a, b)]


def _line(monkeypatch, g):
    import build_workbook as bw
    monkeypatch.setattr(bw, "scoped_projects", lambda: [config.PROJECT_BY_NAME["Pendle"]])
    bw._VIEW_BLOCKS.pop(("Pendle", "revenue_total_usd"), None)
    bw._revenue_total_views(g)
    t = g.get(("Pendle", "revenue_total_usd"))
    return (None if t is None else t.assign(date=pd.to_datetime(t["date"])).set_index("date"),
            bw._VIEW_BLOCKS.get(("Pendle", "revenue_total_usd")))


def test_c16_amended_wiring():
    assert config.REVENUE_TOTAL["Pendle"] == ("revenue_usd", "boros_revenue_usd")
    assert config.revenue_headline_metric("Pendle") == "revenue_total_usd"
    assert {"slug": "boros", "data_type": "dailyRevenue", "metric": "boros_revenue_usd"} in \
        config.PROJECT_BY_NAME["Pendle"]["defillama_component_slugs"]
    assert {"slug": "boros", "data_type": "dailyFees", "metric": "boros_fees_usd"} in \
        config.PROJECT_BY_NAME["Pendle"]["defillama_component_slugs"]      # the fee leg is untouched
    rs = config.REVENUE_SPLIT["Pendle"]
    assert rs["revenue"]["metric"] == "revenue_total_usd" and rs["revenue"]["primary"] is False
    assert "BOROS" in rs["revenue"]["route"] and "C16 amended" in rs["revenue"]["route"]
    # holder revenue: V2 only — the holder line and the buyback's base are unchanged
    assert rs["holder_revenue"]["metric"] == "holder_value_revenue_usd"
    assert config.revenue_base_metric("Pendle") == "revenue_usd"
    assert config.revenue_ratio_base_metric("Pendle") == "revenue_usd"
    assert "boros_revenue_usd" not in json.dumps(config.HOLDER_VALUE.get("Pendle") or {})
    assert config.REVENUE_TIER["Pendle"][0] == "revenue" and "Boros" in config.REVENUE_TIER["Pendle"][1]
    assert "revenue_total_usd" in config.LAG_MATCHED["Pendle"]["follow"]
    spec = config.REVENUE_LEG_INSIDE[("Pendle", "boros_revenue_usd")]
    assert (spec["in"], spec["source"], spec["fetched_before"]) == ("revenue_usd", "defillama", "2026-10-27")
    assert all(spec.get(k) for k in ("why", "decided", "date", "basis"))
    assert config.C16_AMENDED["holder_revenue"].startswith("Pendle V2 only")


def test_a_parent_read_holds_boros_and_is_read_as_it_stands(monkeypatch):
    """The frozen dump: revenue_usd is the parent (read before D3-5a) and no Boros revenue is stored — the line is the
    parent on every day, never parent + Boros, never BLOCKED."""
    g = {("Pendle", "revenue_usd"): _frame("revenue_usd", _days("2026-07-01", "2026-07-10", 100.0),
                                           fetched_at="2026-10-13T21:15:38Z")}
    t, block = _line(monkeypatch, g)
    assert block is None and len(t) == 10 and (t["value"] == 100.0).all()
    assert "which holds boros_revenue_usd" in t["source"].iloc[0]
    # a Boros row on such a day is not added: it is inside the parent already
    g[("Pendle", "boros_revenue_usd")] = _frame("boros_revenue_usd", _days("2026-07-01", "2026-07-10", 7.0),
                                               source="defillama:boros")
    t, _ = _line(monkeypatch, g)
    assert (t["value"] == 100.0).all()


def test_the_v2_child_and_the_epoch_view_are_summed_with_boros(monkeypatch):
    v2 = _frame("revenue_usd", _days("2026-11-01", "2026-11-05", 90.0), fetched_at="2026-10-27T08:51:14Z")
    g = {("Pendle", "revenue_usd"): v2,
         ("Pendle", "boros_revenue_usd"): _frame("boros_revenue_usd", _days("2026-11-01", "2026-11-04", 10.0),
                                                 source="defillama:boros")}
    t, block = _line(monkeypatch, g)
    assert block is None and (t["value"] == 100.0).all()
    assert len(t) == 4                       # 11-05 has no Boros row: a gap, never the V2 leg alone
    assert t["source"].iloc[0] == "derived:revenue_total[revenue_usd+boros_revenue_usd]"
    # a read-time view (D4-5's epoch spread) has no read time: it is never the parent
    g = {("Pendle", "revenue_usd"): _frame("revenue_usd", _days("2026-11-01", "2026-11-03", 90.0), fetched_at="",
                                           source="pendle_api:epoch_spread[epoch 2026-11-01]"),
         ("Pendle", "boros_revenue_usd"): _frame("boros_revenue_usd", _days("2026-11-01", "2026-11-03", 10.0),
                                                 source="defillama:boros")}
    t, _ = _line(monkeypatch, g)
    assert (t["value"] == 100.0).all()


def test_no_boros_revenue_stored_on_a_v2_store_is_blocked_not_zero(monkeypatch):
    g = {("Pendle", "revenue_usd"): _frame("revenue_usd", _days("2026-11-01", "2026-11-05", 90.0),
                                           fetched_at="2026-12-04T00:00:00Z")}
    t, block = _line(monkeypatch, g)
    assert t is None and block == "BLOCKED — no rows stored for boros_revenue_usd"


def test_on_the_frozen_dump_the_revenue_line_is_the_dumped_revenue_on_every_day(monkeypatch):
    """The committed frozen dump (with its append): the line equals the dumped revenue_usd, day for day — so no frozen
    revenue cell can move."""
    import build_workbook as bw
    pl = rd.with_appends(rd.load("Pendle"))
    rows = [r for r in pl["metrics"] if r["metric"] in ("revenue_usd", "boros_revenue_usd")]
    assert {r["metric"] for r in rows} == {"revenue_usd"}            # the dump holds no Boros revenue
    df = pd.DataFrame(rows).assign(project="Pendle")
    g = {("Pendle", "revenue_usd"): bw._as_stored(df, df.columns)}
    t, block = _line(monkeypatch, g)
    dumped = {pd.Timestamp(r["date"]): float(r["value"]) for r in rows}
    assert block is None and len(t) == len(dumped) == 400
    assert all(t.loc[d, "value"] == v for d, v in dumped.items())
