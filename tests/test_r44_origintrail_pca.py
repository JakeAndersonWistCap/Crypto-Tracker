"""R44 LANE OT (Jake 2026-12-08, D12/D13): OriginTrail's revenue measured at the Publishing Conviction subscriptions.
No network: the register is config's, the chain is a stand-in."""
import pandas as pd

import config
from fetch import origintrail as ot

P = config.PROJECT_BY_NAME["OriginTrail"]
REG = P["pca_r44"]
SPEC = P["origintrail_chain"]


def test_register_is_the_fifteen_accounts_on_chain():
    a = REG["accounts"]
    assert len(a) == 15
    assert sorted((x["chain"], x["id"]) for x in a) == sorted(
        [("gnosis", i) for i in range(1, 12)] + [("base", i) for i in range(1, 5)])
    # the PublishingConviction creation events' committed TRAC (othub's total to 1e-6), not the funding traces' 15,000,001.90
    assert abs(REG["committed_total"] - 15_000_000.895928) < 1e-5
    assert abs(REG["committed_by_chain"]["gnosis"] - 11_000_000.829767) < 1e-5
    assert abs(REG["committed_by_chain"]["base"] - 4_000_000.066161) < 1e-5
    # every mint tx is the one the R37 / R38 traces recorded
    assert {x["mint_tx"] for x in a if x["chain"] == "gnosis"} == {x["mint_tx"] for x in P["pca_r37"]["accounts"]}
    assert {x["mint_tx"] for x in a if x["chain"] == "base"} == {x["mint_tx"] for x in P["pca_r38"]["base_accounts"]}


def test_recognition_is_committed_over_360_days_to_the_second():
    rec = ot.pca_recognition(REG["accounts"], "2026-06-01", "2027-08-01")
    # a full day of all 15: committed / 360 (othub's flat block, Gnosis 30,555.557860 + Base 11,111.111295)
    assert abs(rec["2026-07-15"] - REG["committed_total"] / 360) < 1e-6
    gno = ot.pca_recognition([x for x in REG["accounts"] if x["chain"] == "gnosis"], "2026-07-15", "2026-07-15")
    base = ot.pca_recognition([x for x in REG["accounts"] if x["chain"] == "base"], "2026-07-15", "2026-07-15")
    assert abs(gno["2026-07-15"] - 30_555.557860) < 1e-5 and abs(base["2026-07-15"] - 11_111.111295) < 1e-5
    # the whole term sums to the commitments; nothing before the first creation or after the last term's end
    assert abs(sum(rec.values()) - REG["committed_total"]) < 1e-4
    assert min(rec) == "2026-06-22" and max(rec) == "2027-06-22"
    # the creation day carries only its part: Gnosis #1 from 23:25:50, #2 from 23:54:50
    one = [x for x in REG["accounts"] if x["chain"] == "gnosis" and x["id"] in (1, 2)]
    part = ot.pca_recognition(one, "2026-06-22", "2026-06-22")["2026-06-22"]
    assert abs(part - sum(x["committed"] / 360 / 86400 * (86400 - x["created_ts"] % 86400) for x in one)) < 1e-6


def test_recognition_never_fills_a_day_outside_a_term():
    a = [{"committed": 360.0, "created_ts": int(pd.Timestamp("2026-01-01 12:00").timestamp())}]
    rec = ot.pca_recognition(a, "2025-12-01", "2027-02-01")
    assert "2025-12-31" not in rec and "2026-12-28" not in rec
    assert rec["2026-01-01"] == 0.5 and rec["2026-12-27"] == 0.5 and rec["2026-06-01"] == 1.0
    assert abs(sum(rec.values()) - 360.0) < 1e-9


class FakeRpc:
    """logs(address, topics, lo, hi, step) from a fixed list; the PCA account topic filters as a node would."""

    def __init__(self, logs):
        self._logs = logs

    def logs(self, address, topics, lo, hi, step):
        return [x for x in self._logs if lo <= int(x["blockNumber"], 16) <= hi
                and all(t is None or x["topics"][k] == t for k, t in enumerate(topics))]


class FakeClock:
    @staticmethod
    def at(block):
        return 1_782_000_000 + block

    @staticmethod
    def day(block):
        return "2026-07-01"


def _w(n):
    return hex(int(n))[2:].rjust(64, "0")


def test_pca_accounts_reads_the_creation_event():
    ev = {"blockNumber": hex(100), "transactionHash": "0xabc",
          "topics": [ot.PCA_ACCOUNT_TOPIC, "0x" + _w(12), "0x" + _w(0xBEEF)],
          "data": "0x" + _w(1_000_000 * 10**18) + _w(7500) + _w(18) + _w(31)}
    other = {"blockNumber": hex(101), "transactionHash": "0xdef", "topics": ["0x" + "11" * 32], "data": "0x"}
    rpcs = {"gnosis": FakeRpc([ev, other])}
    addrs = {"gnosis": {"PublishingConviction": "0xpc"}}
    got = ot.pca_accounts(SPEC, rpcs, addrs, "gnosis", 0, 1_000, FakeClock)
    assert got == [{"chain": "gnosis", "id": 12, "committed": 1_000_000.0, "created_ts": 1_782_000_100, "block": 100,
                    "tx": "0xabc", "node_id": None}]        # no node event in this stand-in: not read, not guessed


def test_fee_and_pca_reads_base_settlements_before_the_fee_window(monkeypatch):
    """refresh_flows (R44): Base's PCA settlements (before its fee window) are booked on the schedule; the fees stay those
    of the window."""
    seen = []

    def fake_txs(spec, rpcs, addrs, ch, lo, hi):
        seen.append(("txs", ch, lo, hi))
        return {"0xpca"}

    def fake_split(spec, rpcs, addrs, ch, lo, hi, clock, pca=()):
        seen.append(("split", ch, lo, hi))
        if ch == "base" and hi < 51_000_000:
            return {"": 99.0}, [(19, 30, 120.0, "0xpca")]
        return {"2026-09-08": 1.0}, []

    monkeypatch.setattr(ot, "pca_txs", fake_txs)
    monkeypatch.setattr(ot, "fee_split", fake_split)
    monkeypatch.setattr(ot, "chronos", lambda *a: (int(pd.Timestamp("2025-01-14").timestamp()), 30 * 86400))
    bounds = {"gnosis": (46_800_000, 47_000_000), "base": (51_000_000, 52_000_000)}
    fees, pca = ot.fee_and_pca(SPEC, {}, {}, bounds, {"gnosis": None, "base": None}, {"base": 48_380_000})
    assert ("txs", "base", 48_380_000, 52_000_000) in seen and ("split", "base", 48_380_000, 50_999_999) in seen
    assert fees["base"] == {"2026-09-08": 1.0}                 # the early scan's non-PCA events are not fees
    assert abs(sum(pca["base"].values()) - 120.0) < 1e-9 and pca["gnosis"] == {}
    assert SPEC["chains"]["base"]["pca_archive_from_block"] < 48_382_944   # before Base's 2026-07-09 settlements


def test_flow_rows_pca_label_whole_when_every_chain_is_read():
    rows = ot.flow_rows(SPEC, {"gnosis": {}, "base": {}}, {"gnosis": {}, "base": {}}, {"gnosis": {"2026-09-08": 5.0}},
                        {"gnosis": "2026-06-23", "base": "2026-09-07"}, {}, "2026-09-08", "2026-09-08", pca_why=None)
    src = next(s for m, _d, _v, s in rows if m == "trac_pca_schedule_tokens")
    assert ":PARTIAL" not in src
    rows = ot.flow_rows(SPEC, {"gnosis": {}, "base": {}}, {"gnosis": {}, "base": {}}, {"gnosis": {"2026-09-08": 5.0}},
                        {"gnosis": "2026-06-23", "base": "2026-09-07"}, {}, "2026-09-08", "2026-09-08")
    assert ":PARTIAL" in next(s for m, _d, _v, s in rows if m == "trac_pca_schedule_tokens")


def test_treatment_is_customer_revenue():
    spec = config.PCA_SUBSCRIPTION_REVENUE["OriginTrail"]
    assert spec["targets"] == ("fees_usd", "revenue_usd", "customer_revenue_usd")
    assert spec["note"] == ("Subscriptions bought through Trace Labs; 3 of the 15 accounts sit behind client-named "
                            "nodes (SBB, DMaaST, umanitek). Client payments are off chain. 12-month terms from June "
                            "2026; renewals due June 2027.")
    assert config.HOLDER_VALUE["OriginTrail"]["extra_credit_share"] == {"trac_pca_staker_share_usd": 1.0}
    assert config.revenue_split("OriginTrail")["fees"]["metric"] == "fees_usd"
    for m in ("fees_usd", "revenue_usd"):
        h = P["series_handover"][m]
        assert h["ordered_points"][1] == spec["source"] and "R44 D12" in h["why"]
    assert "OriginTrail" not in config.NOT_YET_SPLIT_PENDING
    assert ("OriginTrail", "SUBSIDY COVER") not in config.CP_PENDING_TEXT


def test_view_forms_fees_revenue_and_customer_revenue(monkeypatch):
    import build_workbook as bw
    days = pd.date_range("2026-10-30", "2026-11-03")
    px = pd.DataFrame({"date": days, "project": "OriginTrail", "metric": "price_usd", "value": 0.5, "source": "coingecko",
                       "tier": 1})
    px = px[px["date"] != pd.Timestamp("2026-11-01")]            # a day with no price is no value
    fees = pd.DataFrame({"date": [pd.Timestamp("2026-11-02")], "project": "OriginTrail",
                         "metric": "trac_publish_fees_tokens", "value": 10.0, "source": "x", "tier": 2})
    groups = {("OriginTrail", "price_usd"): px, ("OriginTrail", "trac_publish_fees_tokens"): fees}
    monkeypatch.setattr(bw, "scoped_projects", lambda: [P])
    bw._pca_subscription_views(groups)
    full = REG["committed_total"] / 360
    for m in ("fees_usd", "revenue_usd", "customer_revenue_usd"):
        g = groups[("OriginTrail", m)].set_index("date")
        assert pd.Timestamp("2026-11-01") not in g.index
        assert abs(g.loc[pd.Timestamp("2026-11-02"), "value"] - (full + 10.0) * 0.5) < 1e-6
        assert g.loc[pd.Timestamp("2026-11-02"), "source"] == "derived:pca_subscriptions+publish_fees"
        assert abs(g.loc[pd.Timestamp("2026-11-03"), "value"] - full * 0.5) < 1e-6
        assert g.loc[pd.Timestamp("2026-11-03"), "source"].endswith("[direct publishing fees not read]")
        assert ":PARTIAL" in g.loc[pd.Timestamp("2026-11-03"), "source"]


# ===================================================================== R44 follow-up (Jake 2026-12-08, items 1, 2, 4)
def test_operator_fee_in_force_and_unknown():
    assert ot.fee_at([(0, 100), (5, 200)], 150) == 0 and ot.fee_at([(0, 100), (5, 200)], 250) == 5
    assert ot.fee_at([(0, 100)], 50) is None            # not yet in force: unknown, never 0
    assert ot.fee_at(None, 50) is None and ot.fee_at([], 50) is None
    for a in REG["accounts"]:                             # the register's read: 0% on every primary node, in force
        assert ot.fee_at(a["operator_fees"], a["created_ts"]) == 0


def test_holder_view_is_the_schedule_less_the_operator_fee(monkeypatch):
    import build_workbook as bw
    days = pd.date_range("2026-11-02", "2026-11-04")
    px = pd.DataFrame({"date": days, "project": "OriginTrail", "metric": "price_usd", "value": 0.25, "source": "cg",
                       "tier": 1})
    sch = pd.DataFrame({"date": days, "project": "OriginTrail", "metric": "trac_pca_schedule_tokens",
                        "value": [100.0, 200.0, 300.0], "source": ["x:PARTIAL[base]", "x", "x"], "tier": 2})

    def run(project):
        monkeypatch.setattr(bw, "scoped_projects", lambda: [project])
        groups = {("OriginTrail", "price_usd"): px, ("OriginTrail", "trac_pca_schedule_tokens"): sch}
        bw._pca_subscription_views(groups)
        return groups.get(("OriginTrail", "trac_pca_staker_share_usd"))

    g = run(P)
    assert list(g["value"]) == [25.0, 50.0, 75.0]       # fee 0% on every node: the whole schedule x price
    assert ":PARTIAL" in g["source"].iloc[0] and ":PARTIAL" not in g["source"].iloc[1]
    # an unread fee makes the day unknown, never a 0 fee
    acc = [dict(a) for a in REG["accounts"]]
    acc[0]["operator_fees"] = None
    assert run({**P, "pca_r44": {**REG, "accounts": acc}}) is None
    # a 10% fee on every other account keeps that share of the schedule
    acc = [dict(a, operator_fees=[(10 if i % 2 else 0, 0)]) for i, a in enumerate(REG["accounts"])]
    tot = sum(a["committed"] for a in acc)
    want = sum(a["committed"] * (0.9 if i % 2 else 1.0) for i, a in enumerate(acc)) / tot
    g = run({**P, "pca_r44": {**REG, "accounts": acc}})
    assert abs(g["value"].iloc[1] - 200 * want * 0.25) < 1e-9
    assert config.HOLDER_VALUE["OriginTrail"]["distributed_extra"] == ("trac_pca_staker_share_usd",)


def test_new_account_is_action_needed_in_the_daily_summary():
    import daily_summary as ds
    a = {"chain": "base", "id": 5, "committed": 2_000_000.0, "created_ts": 1_790_000_000, "tx": "0xfeed",
         "node_id": 64, "node_name": "NewClient"}
    line = ot.new_account_line(a)
    assert line.startswith("ACTION NEEDED — NEW CONVICTION ACCOUNT: NewClient, base account #5, 2,000,000.00 TRAC")
    log = f"2027-01-12 09:01 WARNING WARN origintrail_chain / OriginTrail: {line}\n"
    out = ds.summarise({}, None, None, log)
    i = out.index("3. ACTION NEEDED")
    assert "NEW CONVICTION ACCOUNT: NewClient, base account #5, 2,000,000.00 TRAC" in out[i + 1]
    assert "node 64" in ot.new_account_line({**a, "node_name": None})
    # the daily read raises it as a WARN (the run-log line daily_summary scans), not a quiet skip
    assert "out.warn(SOURCE, name, new_account_line(a), TIER)" in open(ot.__file__, encoding="utf-8").read()


def test_pca_accounts_reads_the_primary_node():
    ev = {"blockNumber": hex(100), "transactionHash": "0xabc",
          "topics": [ot.PCA_ACCOUNT_TOPIC, "0x" + _w(12), "0x" + _w(0xBEEF)],
          "data": "0x" + _w(1_000_000 * 10**18) + _w(7500) + _w(18) + _w(31)}
    nd = {"blockNumber": hex(100), "transactionHash": "0xabc",
          "topics": [ot.PCA_NODE_TOPIC, "0x" + _w(12), "0x" + _w(0), "0x" + _w(64)], "data": "0x" + _w(18)}
    got = ot.pca_accounts(SPEC, {"base": FakeRpc([ev, nd])}, {"base": {"PublishingConviction": "0xpc"}}, "base", 0,
                          1_000, FakeClock)
    assert got[0]["node_id"] == 64 and got[0]["id"] == 12


def test_a2_no_emissions_ranks_first():
    import reader as rd
    assert config.a2_no_emissions("OriginTrail") and not config.a2_no_emissions("GEODNET")
    assert rd.code_of("no emissions") == "no emissions"
    src = type("S", (), {"num": None, "text": "no emissions"})()
    assert rd.key_number(src) == rd.NO_NEW_SUPPLY_KEY
    order = rd._rank_rows({"OriginTrail": rd.key_number(src), "A": 3.0, "B": None}, tiebreak={})
    assert order[0][:2] == ("OriginTrail", 1) and order[1][:2] == ("A", 2) and order[2] == ("B", None, None)
