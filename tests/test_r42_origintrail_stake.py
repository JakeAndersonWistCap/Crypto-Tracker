"""R42 LANE OT (Jake 2026-12-03): OriginTrail's staked TRAC at past blocks, through the archive backfill
(fetch.origintrail.stake_backfill). No network: a stand-in JSON-RPC answers by block."""
import pandas as pd
import pytest

import config
from fetch import archive as ar
from fetch import origintrail as ot
from fetch.base import _measuring_point

P = config.PROJECT_BY_NAME["OriginTrail"]
SPEC = P["origintrail_chain"]
V8 = {"base": "0x" + "a1" * 20, "gnosis": "0x" + "a2" * 20}
V10 = {"base": "0x" + "b1" * 20, "gnosis": "0x" + "b2" * 20}
REVERT = {"error": {"code": 3, "message": "execution reverted", "data": "0x79673efa"}}


def word(n: int) -> str:
    return "0x" + hex(int(n))[2:].rjust(64, "0")


class Node:
    """One endpoint of one chain. `hub(name, block)` -> address or None (reverts); `bal(holder, block)` -> TRAC."""

    def __init__(self, chain, hub=None, bal=None, supply=1_000, broken=None):
        self.c = SPEC["chains"][chain]
        self.chain, self.hub, self.bal, self.supply, self.broken = chain, hub, bal, supply, broken or (lambda *_: None)
        self.calls = []

    def post(self, url, body):
        call, tag = body["params"]
        block = int(tag, 16)
        data = call["data"]
        self.calls.append((data[:10], block))
        bad = self.broken(data[:10], block)
        if bad is not None:
            return bad
        if data[:10] == ot.sel("totalSupply()"):
            return {"result": word(self.supply * 10**18)}
        if data[:10] == ot.sel("balanceOf(address)"):
            return {"result": word(round(self.bal("0x" + data[-40:], block) * 10**18))}
        n = int(data[10 + 64:10 + 128], 16)
        name = bytes.fromhex(data[10 + 128:10 + 128 + 2 * n]).decode()
        a = self.hub(name, block) if data[:10] == ot.sel("getContractAddress(string)") else None
        return {"result": word(int(a, 16))} if a else REVERT

    def rpc(self):
        return ot.Rpc(f"https://{self.chain}.example", post=self.post)


def hub_from(v10_from=0, chain="base"):
    return lambda name, block: (V8[chain] if name == "StakingStorage" else V10[chain] if block >= v10_from else None)


def nodes(v10_from=0, **kw):
    return {ch: Node(ch, hub=hub_from(v10_from, ch), bal=lambda h, b, ch=ch: (100.5 if h == V8[ch] else 2_000.25) + b, **kw)
            for ch in SPEC["chains"]}


def history(ns, have=(), first="2026-10-10", last="2026-10-13", write=None, **kw):
    eps = {ch: [(f"{ch}.example", n.rpc())] for ch, n in ns.items()} if not isinstance(ns, list) else ns[0]
    return ot.stake_history(P, set(have), first, last, eps, lambda ch, day: pd.Timestamp(day).day, write=write, **kw)


@pytest.fixture(autouse=True)
def _no_waits(monkeypatch):
    monkeypatch.setattr(ot.time, "sleep", lambda _s: None)


def test_one_measuring_point_the_live_rows_text_plus_archive():
    res = history(nodes())
    assert [str(pd.Timestamp(r["date"]).date()) for r in res["rows"]] == ["2026-10-13", "2026-10-12", "2026-10-11",
                                                                          "2026-10-10"]               # newest first
    r = res["rows"][0]                                           # block 13 on both chains: 2 x (100.5 + 2,000.25 + 2 x 13)
    assert r["value"] == pytest.approx(2 * (100.5 + 13 + 2_000.25 + 13))
    assert r["source"] == ("origintrail_chain:balanceOf[base StakingStorage 113.50; base ConvictionStakingStorage "
                           "2,013.25; gnosis StakingStorage 113.50; gnosis ConvictionStakingStorage 2,013.25]"
                           ":PARTIAL[NeuroWeb V8 stake not read]:archive")
    live = ot.stake_source({"base": {"StakingStorage": 1.0}})
    assert _measuring_point(r["source"]) == _measuring_point(live) == "origintrail_chain:balanceOf"
    assert ar.first_block_reading(r["source"]) and not ar.first_block_reading(live)
    assert res["why"] == "reached 2026-10-10" and not res["unread"] and res["start"] is None


def test_an_empty_or_failed_answer_is_a_day_with_no_row_never_zero():
    ns = nodes()
    # Gnosis answers NOTHING ("0x") for the V10 balance at block 12, and an RPC error for the V8 balance at block 11
    ns["gnosis"].broken = lambda sel_, b: ({"result": "0x"} if (sel_, b) == (ot.sel("balanceOf(address)"), 12) else
                                           {"error": {"message": "missing trie node"}}
                                           if (sel_, b) == (ot.sel("balanceOf(address)"), 11) else None)
    res = history(ns)
    assert [str(pd.Timestamp(r["date"]).date()) for r in res["rows"]] == ["2026-10-13", "2026-10-10"]
    assert sorted(res["unread"]) == ["2026-10-11", "2026-10-12"]
    assert "never read as 0" in res["unread"]["2026-10-12"] and "missing trie node" in res["unread"]["2026-10-11"]
    assert all(r["value"] > 4_000 for r in res["rows"])          # no row is a sum without a leg


def test_the_storage_address_is_the_one_the_hub_held_at_that_block():
    old = "0x" + "c3" * 20                                       # the Hub named another StakingStorage up to block 11
    ns = nodes()
    ns["base"].hub = lambda name, b: ((old if b <= 11 else V8["base"]) if name == "StakingStorage" else V10["base"])
    ns["base"].bal = lambda h, b: {old: 7.0, V8["base"]: 100.0, V10["base"]: 1.0}[h]
    res = history(ns)
    legs = {str(pd.Timestamp(r["date"]).date()): r["source"] for r in res["rows"]}
    assert "base StakingStorage 100.00" in legs["2026-10-12"] and "base StakingStorage 7.00" in legs["2026-10-11"]


def test_before_a_storage_contract_existed_nothing_is_stored_and_the_start_is_named():
    res = history(nodes(v10_from=12))                            # ConvictionStakingStorage in the Hub from block 12
    assert [str(pd.Timestamp(r["date"]).date()) for r in res["rows"]] == ["2026-10-13", "2026-10-12"]
    begin, why = res["start"]
    assert begin == "2026-10-12" and "ConvictionStakingStorage is not in the Hub" in why and "block 11" in why
    assert res["why"] == "not available before 2026-10-12" and not res["unread"]      # 10-10 is not read at all
    # a Hub lookup that neither answers nor reverts (a timeout) is UNKNOWN, not "absent": the day is unread
    ns = nodes()
    ns["base"].broken = lambda sel_, b: ({"error": {"message": "execution aborted (timeout = 5s)"}}
                                         if sel_ == ot.sel("getContractAddress(string)") and b == 12 else None)
    res = history(ns)
    assert res["start"] is None and sorted(res["unread"]) == ["2026-10-12"] and len(res["rows"]) == 3


def test_an_endpoint_that_fails_the_state_control_is_dropped_and_the_next_serves():
    pruned = Node("base", hub=hub_from(0, "base"), bal=lambda h, b: 0.0,
                  broken=lambda sel_, b: {"result": "0x"} if b <= 12 else None)      # serves block 13 only, as zeros
    full = nodes()
    eps = {"base": [("pruned.example", pruned.rpc()), ("full.example", full["base"].rpc())],
           "gnosis": [("gnosis.example", full["gnosis"].rpc())]}
    res = history([eps])
    assert res["served"]["base"] == ["pruned.example", "full.example"] and list(res["dropped"]["base"]) == ["pruned.example"]
    assert "no state at block 12" in res["dropped"]["base"]["pruned.example"] and len(res["rows"]) == 4
    assert not any(c[1] < 12 for c in pruned.calls)              # dropped: not asked again for older blocks
    # no endpoint left for a chain: the pass stops there, saying which block
    only = {"base": [("pruned.example", pruned.rpc())], "gnosis": eps["gnosis"]}
    res = history([only])
    assert len(res["rows"]) == 1 and res["why"].startswith("stopped at 2026-10-12: no endpoint serves base state at block 12")
    # a node answering 0 for the token's supply at the block is not serving its state
    zero = nodes(supply=0)
    assert history(zero)["why"].startswith("stopped at 2026-10-13: no endpoint serves base state")


def test_the_pass_on_a_store_never_overwrites_and_reads_only_missing_days(tmp_path, monkeypatch):
    import store as sm
    from fetch.base import point
    monkeypatch.setenv("TOKEN_METRICS_LOGCACHE", str(tmp_path / "logscan"))
    monkeypatch.setattr(ot, "today", lambda: pd.Timestamp("2026-10-14"))
    st = sm.Store(tmp_path / "metrics.db")
    live = ot.stake_source({"base": {"StakingStorage": 5.0}})
    st.upsert(point("OriginTrail", "locked_tokens", 5.0, live, 2, pd.Timestamp("2026-10-12")))
    plan = ot.stake_backfill(st, P, 60.0, run=False, days=4)
    assert plan == ["OriginTrail staked TRAC OriginTrail/locked_tokens: 1 of 4 day(s) stored in 2026-10-10..2026-10-13; "
                    "3 day(s) to read (2026-10-10..2026-10-11, 2026-10-13) — TRAC in StakingStorage + "
                    "ConvictionStakingStorage on Base + Gnosis at each day's first block"]
    ns = nodes(v10_from=11)
    eps = {ch: [(f"{ch}.example", n.rpc())] for ch, n in ns.items()}
    lines = ot.stake_backfill(st, P, 60.0, days=4, endpoints=eps, block_of=lambda ch, day: pd.Timestamp(day).day)
    rows = dict((d[:10], (v, s)) for d, v, s in st.conn.execute(
        "SELECT date, value, source FROM metrics WHERE project='OriginTrail' AND metric='locked_tokens'"))
    assert sorted(rows) == ["2026-10-11", "2026-10-12", "2026-10-13"]
    assert rows["2026-10-12"] == (5.0, live)                     # the stored day is neither read nor rewritten
    assert not any(c[1] == 12 for n in ns.values() for c in n.calls)
    assert "2 row(s) written over 2 day(s) (2026-10-11, 2026-10-13)" in lines[1] and "not available before 2026-10-11" in lines[1]
    assert lines[-1].startswith("COMPLETE FROM 2026-10-11: OriginTrail/locked_tokens — base ConvictionStakingStorage is "
                                "not in the Hub")
    assert ar.series_starts()[("OriginTrail", "locked_tokens")]["from"] == "2026-10-11"     # recorded, as the archive does
    # the next pass owes nothing before the recorded start
    assert "0 day(s) to read" in ot.stake_backfill(st, P, 60.0, run=False, days=4)[0]
    st.close()


def test_the_daily_chain_tier_gets_no_second_locked_tokens_read():
    # the pass is OriginTrail's own (archive_backfill.py); `contracts` holds the token only, so fetch/chain.py and the
    # generic archive never read locked_tokens for it
    assert set(P["contracts"]) == {"token"} and "locked_tokens" not in ar.state_metrics(P)
    assert config.ORIGINTRAIL_STAKE_ARCHIVE["decided"].startswith("Jake 2026-12-03") and ot.STAKE_METRIC == "locked_tokens"
    assert config.declared_handover("OriginTrail", "locked_tokens") is None            # one point: nothing to hand over


def test_the_first_block_of_a_day_is_exact_and_found_in_few_header_reads():
    # a chain whose block time changes inside the window (Base: 2 s blocks, then 0.2 s): block n is stamped ts(n)
    switch, t0 = 5_000_000, 1_700_000_000

    def ts(n):
        return t0 + (2 * n if n <= switch else 2 * switch + (n - switch) // 5)
    head = switch + 20_000_000
    hi, asked = head, []

    def ts_of(n):
        asked.append(n)
        return ts(n)
    for day in range(60):                                        # newest first, each day from the day found before it
        target = (ts(head) // 86_400 - day) * 86_400
        asked.clear()
        b = ot.first_block_at(ts_of, target, hi, ts(hi))
        assert ts(b) >= target > ts(b - 1), (day, b)
        assert len(asked) <= 14, (day, len(asked))
        hi = b
    with pytest.raises(ValueError):
        ot.first_block_at(ts_of, ts(head) + 1, head, ts(head))   # the bound must be at or after the day's start
