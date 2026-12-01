"""
fetch/wm_chain.py — tier wm_chain: WORLD MOBILE BUILT FROM THE CHAIN (R37b, Jake 2026-12-01).

World Mobile's statistics API (stats.worldmobilechain.com/api/) is DISALLOWED by its robots.txt, so it stays off
(config.WM_STATS_API_ALLOWED = False) and EVERY World Mobile series is built here from the chains themselves (keyless
public RPCs for Base / BNB / Ethereum, Koios for Cardano), the path that is ACTIVE for World Mobile. The rules
(config.WM_CHAIN, docs/r37_world_mobile.md):

  wm_staking_base_tokens          WMTX in the Base staking programmes other than Locked Staking: Core + Premier + Network
                                  Builders (balanceOf the contract) + Vested (its totalSupply). A lock leg of the float.
                                  The CARDANO staking programme (a monthly snapshot of wallets that stay liquid, no
                                  contract) has NO chain address: it is not read, and the free float names it missing.
  wm_buyback_held_tokens          WMTX held by the buyback contract (Base + BNB), the buyback Safe and the old buyback
                                  account (balanceOf) — issuer-held, off the float.
  wm_multisig_2of3_tokens         WMTx at the two Cardano 2-of-3 native multisigs (the 104.5M; Koios credential_utxos).
  wm_signer_family_tokens         WMTx at every Cardano script of the signer family the two share (4 multisigs on key
                                  1439074e… + 4 never-spent scripts on their stake credential; 265.37M on 2026-11-30).
  wm_buyback_base_tokens / _usd   WMTX bought per complete UTC day on Base: WMTX Transfer INTO the buyback contract and
                                  USDC Transfer OUT of it (the purchase), from the logs.
  wm_buyback_bsc_tokens / _usd    the same on BNB Chain (USDT). The keyless BNB RPC serves about a day of logs and
                                  answers an empty list beyond it, so a day is read only when every chunk of it holds at
                                  least one WMTX Transfer (the canary); otherwise the day is NOT READ (never 0).
  wm_reward_revenue_funded_tokens THE REWARD-SOURCE RULE (Jake 2026-12-01), measured per transfer: each staking reward
  wm_reward_new_supply_tokens     paid on Base is split by what funded the treasury that paid it — FIFO over the
                                  treasury's own inflows. A lot sent by the buyback contract or the buyback Safe
                                  (config.WM_CHAIN revenue_sources) is REVENUE-FUNDED HOLDER VALUE; a lot from anything
                                  else (a mint, the 29% node / staking pool, another treasury) is NEW SUPPLY ON THE FLOAT.
                                  The treasury's balance at the scan start is one opening lot, NEW SUPPLY when the scan
                                  starts before the revenue sources' first transfer (nothing from them can be in it),
                                  else NOT TRACED (wm_reward_untraced_tokens). Premier and Locked Staking pay from their
                                  reward treasuries (pull via allowance): every treasury outflow to a staker is a reward.
                                  Core pays from its own balance above stake: its reward-pool TOP-UPS (an inflow with no
                                  Stake event in the tx) are the measured flow, dated the day they land.
  wm_recovery_mint_tokens / _burn the direct Base mint() calls and the Ethereum burns (as wm_stats measured them).
  wm_recovery_new_supply_tokens   the recovery minter's SELF-MINTS (direct mint() to itself, the "18 mints, 39.9M" from
                                  2026-10-05) are NEW SUPPLY on their day — the snapshot re-issue of 2026-09-22/23
                                  (41,228,706.69, config recovery_restatement_until) stays the declared restatement
                                  (G6) — LESS what it sends on to the claim contract 0x58f4… that day:
                                  the claim contract's inflows equal the Ethereum migration burns to the token
                                  (1,082,542.79 = 1,082,542.79 to 2026-11-30), so those tokens are matched by burns.

Cursors (last complete UTC day / block) and the reward lots live in daily-checks.json. `python -m fetch.wm_chain
--history` fills from config.WM_CHAIN["scan_from_block"] (the keyless Base RPC's log horizon, 2026-09-07) once.
User-Agent token-metrics-check/1.0 (fetch.base.Http).
"""
from __future__ import annotations

import json
import logging
from datetime import timedelta

import pandas as pd

from .base import point, tidy, today
from .wm_stats import DECIMALS, MINT_SELECTOR, TOKEN, TRANSFER, ZERO_TOPIC, WmStats

log = logging.getLogger("token_metrics.fetch.wm_chain")

SOURCE = "wm_chain"
TIER = 2
NAME = "World Mobile"
KOIOS = "https://api.koios.rest/api/v1"
WMTX_UNIT = "e5a42a1a1d3d1da71b0449663c32798725888d2eb0843c4dabeca05a"
WMTX_NAME = "576f726c644d6f62696c65546f6b656e58"
STAKE_TOPICS = ("0x9e71bc8e",)                  # Core: the event a stake emits (87 of 88 inflows, 2026-09-07..12-01)
MAX_DAYS = 3
METRICS = ("wm_staking_base_tokens", "wm_buyback_held_tokens", "wm_multisig_2of3_tokens", "wm_signer_family_tokens",
           "wm_buyback_base_tokens", "wm_buyback_base_usd", "wm_buyback_bsc_tokens", "wm_buyback_bsc_usd",
           "wm_reward_revenue_funded_tokens", "wm_reward_new_supply_tokens", "wm_reward_untraced_tokens",
           "wm_recovery_mint_tokens", "wm_recovery_burn_tokens", "wm_recovery_new_supply_tokens")


def _topic(addr: str) -> str:
    return "0x" + addr.lower()[2:].rjust(64, "0")


def _addr(topic: str) -> str:
    return "0x" + topic[26:].lower()


def classify(sender: str, spec: dict) -> str:
    """THE REWARD-SOURCE RULE: 'revenue' when the tokens came from the buyback contract or the buyback Safe, else
    'new_supply' (a mint, the 29% node / staking pool, any other treasury)."""
    return "revenue" if sender.lower() in {a.lower() for a in spec["revenue_sources"]} else "new_supply"


def fifo_draw(lots: list, amount: float) -> dict:
    """Take `amount` from the oldest lots first ([[class, tokens], ...], changed in place); {class: tokens} drawn. A
    draw beyond the lots (the ledger short of the payment) is 'untraced' — never assigned to a class."""
    out: dict = {}
    left = amount
    while left > 1e-9 and lots:
        cls, v = lots[0]
        take = min(v, left)
        out[cls] = out.get(cls, 0.0) + take
        left -= take
        if v - take <= 1e-9:
            lots.pop(0)
        else:
            lots[0][1] = v - take
    if left > 1e-9:
        out["untraced"] = out.get("untraced", 0.0) + left
    return out


class WmChain(WmStats):
    """The chain reads (rpc / erc20 / logs / block search) are WmStats' own; nothing here calls the stats API."""

    def __init__(self, http=None, daily=None, rpc=None, budget_s: float = 200.0, spec: dict | None = None):
        super().__init__(http=http, daily=daily, rpc=rpc, budget_s=budget_s)
        if spec is None:
            import config
            spec = config.WM_CHAIN
        self.spec = spec

    def api(self, path: str) -> dict:          # never: robots.txt disallows /api/
        raise RuntimeError("wm_chain never calls the stats API (robots.txt disallows /api/)")

    # ---------------------------------------------------------------- stocks
    def staking_base(self) -> tuple[float, str]:
        parts = [(key, self.erc20("base", addr) if how == "supply" else self.erc20("base", TOKEN["base"], addr))
                 for key, how, addr in self.spec["staking_base_legs"]]
        return (sum(v for _k, v in parts), "; ".join(f"{k} {v:,.2f}" for k, v in parts)
                + " (Cardano staking: no chain address — not read)")

    def held_now(self) -> tuple[float, str]:
        parts = [(c, a, self.erc20(c, TOKEN[c], a)) for c, a in self.spec["held_addresses"]]
        return sum(v for _c, _a, v in parts), "; ".join(f"{c}:{a[:6]}…{a[-4:]} {v:,.2f}" for c, a, v in parts)

    def cardano_scripts(self, creds) -> tuple[float, str]:
        rows = self.http.post(f"{KOIOS}/credential_utxos", json_body={"_payment_credentials": list(creds),
                                                                       "_extended": True})
        if not isinstance(rows, list):
            raise RuntimeError("Koios credential_utxos answered no list")
        per: dict = {}
        for u in rows:
            for a in u.get("asset_list") or ():
                if a.get("policy_id") == WMTX_UNIT and a.get("asset_name") == WMTX_NAME:
                    k = str(u.get("address"))
                    per[k] = per.get(k, 0.0) + int(a["quantity"]) / 10 ** DECIMALS
        if not per:
            raise RuntimeError("no WMTx found at the declared scripts (Koios answered nothing usable)")
        return sum(per.values()), f"{len(per)} address(es), {len(rows)} UTxO(s) at {len(creds)} script(s)"

    # ---------------------------------------------------------------- days and blocks
    def _day_blocks(self, chain: str, days: list[str]) -> tuple[int, int, dict]:
        """(first block, last block, {day: (first, last)}) for complete UTC days."""
        edges = [self._block_at(chain, int(pd.Timestamp(d, tz="UTC").timestamp())) for d in days]
        edges.append(self._block_at(chain, int(pd.Timestamp(days[-1], tz="UTC").timestamp()) + 86400))
        return edges[0], edges[-1] - 1, {d: (edges[i], edges[i + 1] - 1) for i, d in enumerate(days)}

    def _day_of(self, spans: dict, blk: int) -> str | None:
        return next((d for d, (a, b) in spans.items() if a <= blk <= b), None)

    def buyback_days(self, chain: str, days: list[str]) -> tuple[dict, dict, str]:
        """({day: WMTX into the buyback contract}, {day: stablecoin out of it}) for complete days; every day of the
        range measured (0 where no purchase). BNB: each 10k-block chunk must hold a WMTX Transfer (the canary)."""
        bb = self.spec["buyback_contract"]
        _coin, stable, sdec = self.spec["stablecoin"][chain]
        a, b, spans = self._day_blocks(chain, days)
        if chain == "bsc":
            step = 10_000
            for x in range(a, b + 1, step):
                y = min(b, x + step - 1)
                if not self.rpc(chain, "eth_getLogs", [{"address": TOKEN[chain], "topics": [TRANSFER],
                                                        "fromBlock": hex(x), "toBlock": hex(min(y, x + 200))}]):
                    raise RuntimeError(f"bsc blocks {x}-{y}: no WMTX Transfer in the chunk's first 200 blocks — beyond "
                                       "the keyless RPC's log horizon (an empty answer is not a measured 0)")
        tok = {d: 0.0 for d in days}
        usd = {d: 0.0 for d in days}
        for lg in self._logs_any(chain, TOKEN[chain], [TRANSFER, None, _topic(bb)], a, b):
            if _addr(lg["topics"][1]) in (bb.lower(), "0x" + "0" * 40):
                continue
            d = self._day_of(spans, int(lg["blockNumber"], 16))
            if d:
                tok[d] += int(lg["data"], 16) / 10 ** DECIMALS
        for lg in self._logs_any(chain, stable, [TRANSFER, _topic(bb), None], a, b):
            d = self._day_of(spans, int(lg["blockNumber"], 16))
            if d:
                usd[d] += int(lg["data"], 16) / 10 ** sdec
        return tok, usd, f"{chain} blocks {a}-{b}"

    def _logs_any(self, chain: str, addr: str, topics: list, a: int, b: int) -> list:
        if chain in ("base", "ethereum"):
            return self._logs(chain, addr, topics, a, b)
        out = []
        for x in range(a, b + 1, 5_000):
            out += self.rpc(chain, "eth_getLogs", [{"address": addr, "topics": topics, "fromBlock": hex(x),
                                                    "toBlock": hex(min(b, x + 4_999))}])
        return out

    # ---------------------------------------------------------------- the reward-source rule
    def _flows(self, addr: str, a: int, b: int) -> list:
        """Every WMTX transfer in or out of `addr` on Base in [a, b], oldest first: (block, log index, sign, other,
        tokens, tx)."""
        rows = []
        for sign, tp in ((1, [TRANSFER, None, _topic(addr)]), (-1, [TRANSFER, _topic(addr), None])):
            for lg in self._logs("base", TOKEN["base"], tp, a, b):
                v = int(lg["data"], 16) / 10 ** DECIMALS
                if v <= 0:
                    continue                                    # zero-value transfers (address poisoning)
                other = _addr(lg["topics"][1] if sign > 0 else lg["topics"][2])
                rows.append((int(lg["blockNumber"], 16), int(lg["logIndex"], 16), sign, other, v,
                             lg["transactionHash"]))
        return sorted(rows)

    def rewards(self, state: dict, end_block: int, spans: dict, head_balance_block: int | None = None) -> tuple:
        """Advance the reward ledgers to `end_block`: ({day: {class: tokens}}, new state, detail). `state` is
        {"block": last block booked, "lots": {treasury: [[class, tokens], ...]}}; an empty state opens the ledgers at
        spec scan_from_block with the opening balance as one lot."""
        sp = self.spec
        start = int(state.get("block") or (sp["scan_from_block"] - 1)) + 1
        lots = {k: [list(x) for x in v] for k, v in (state.get("lots") or {}).items()}
        per_day: dict = {}
        issuer = {x.lower() for x in sp["issuer_side"]}
        detail = []
        for t in sp["reward_treasuries"]:
            addr = t["address"].lower()
            if t["pays"] == "topup":
                fl = self._flows(addr, start, end_block)
            elif addr not in lots:                                # open the ledger: balance now − flows since start
                hb = head_balance_block or int(self.rpc("base", "eth_blockNumber", []), 16)
                fl = self._flows(addr, start, hb)
                now = self.erc20("base", TOKEN["base"], addr)
                opening = now - sum(s * v for _b, _i, s, _o, v, _t in fl)
                cls = ("new_supply" if start < sp["revenue_sources_first_block"] else "untraced")
                lots[addr] = [[cls, max(0.0, opening)]] if opening > 1e-6 else []
                detail.append(f"{t['name']} opened at block {start}: {opening:,.2f} ({cls})")
                fl = [f for f in fl if f[0] <= end_block]
            else:
                fl = self._flows(addr, start, end_block)
            stake_txs = set()
            if t["pays"] == "topup":
                for lg in self._logs("base", addr, [], start, end_block):
                    if lg["topics"][0][:10] in STAKE_TOPICS:
                        stake_txs.add(lg["transactionHash"])
            for blk, _i, sign, other, v, tx in fl:
                d = self._day_of(spans, blk)
                if t["pays"] == "topup":
                    # Core: a top-up is an inflow with no Stake event (a stake is principal, not reward)
                    if sign > 0 and tx not in stake_txs and d:
                        c = classify(other, sp)
                        per_day.setdefault(d, {})[c] = per_day.setdefault(d, {}).get(c, 0.0) + v
                    continue
                if sign > 0:
                    lots[addr].append([classify(other, sp), v])
                    continue
                drawn = fifo_draw(lots[addr], v)
                if other in issuer or other == addr or not d:
                    continue                                    # a move between issuer wallets is not a reward
                for c, x in drawn.items():
                    per_day.setdefault(d, {})[c] = per_day.setdefault(d, {}).get(c, 0.0) + x
        return per_day, {"block": end_block, "lots": lots}, "; ".join(detail)

    # ---------------------------------------------------------------- recovery: self-mints net of matched burns
    def recovery_base_days(self, days: list[str]) -> tuple[dict, dict, str]:
        """({day: every direct mint() on Base}, {day: the recovery minter's self-mints − its transfers to the claim
        contract}, detail) for complete UTC days; every day of the range measured (0 where nothing happened)."""
        sp = self.spec
        minter, claim = sp["recovery_minter"].lower(), sp["claim_contract"].lower()
        a, b, spans = self._day_blocks("base", days)
        mints, net = {d: 0.0 for d in days}, {d: 0.0 for d in days}
        for lg in self._logs("base", TOKEN["base"], [TRANSFER, ZERO_TOPIC], a, b):
            tx = self.rpc("base", "eth_getTransactionByHash", [lg["transactionHash"]])
            if (tx.get("to") or "").lower() != TOKEN["base"].lower() or tx.get("input", "")[:10] != MINT_SELECTOR:
                continue                                         # a CCIP pool mint, not the recovery minting
            d = self._day_of(spans, int(lg["blockNumber"], 16))
            if not d:
                continue
            v = int(lg["data"], 16) / 10 ** DECIMALS
            mints[d] += v
            if _addr(lg["topics"][2]) == minter and d > sp["recovery_restatement_until"]:
                net[d] += v                                      # a SELF-mint: new supply until matched
        for lg in self._logs("base", TOKEN["base"], [TRANSFER, _topic(minter), _topic(claim)], a, b):
            d = self._day_of(spans, int(lg["blockNumber"], 16))
            if d:
                net[d] -= int(lg["data"], 16) / 10 ** DECIMALS
        return mints, net, f"base blocks {a}-{b}"

    def burn_days(self, days: list[str]) -> tuple[dict, str]:
        """{day: WMTX burned on the deprecated Ethereum contract (Transfer to 0x0)} for complete UTC days."""
        a, b, spans = self._day_blocks("ethereum", days)
        burns = {d: 0.0 for d in days}
        for lg in self._logs("ethereum", TOKEN["ethereum"], [TRANSFER, None, ZERO_TOPIC], a, b):
            d = self._day_of(spans, int(lg["blockNumber"], 16))
            if d:
                burns[d] += int(lg["data"], 16) / 10 ** DECIMALS
        return burns, f"ethereum blocks {a}-{b}"

    # ---------------------------------------------------------------- the tier
    def _days_after(self, key: str, since: str | None, max_days: int) -> list[str]:
        last = since and str((pd.Timestamp(since) - timedelta(days=1)).date()) or self.daily.get(key)
        yday = str((today() - timedelta(days=1)).date())
        if not last:
            last = str((today() - timedelta(days=2)).date())
        return [str(d.date()) for d in pd.date_range(pd.Timestamp(last) + timedelta(days=1), yday)][:max_days]

    def run(self, projects: list[dict], window_days, out, since: str | None = None, max_days: int = MAX_DAYS,
            since_eth: str | None = None):
        if not any(p["name"] == NAME for p in projects):
            return
        day, key = str(today().date()), f"{SOURCE}:{NAME}"
        if not self.daily.due(key, day) and since is None:
            for m in METRICS:
                out.mark_current(SOURCE, NAME, m, f"{m}: read today already", TIER)
            return
        from .chain import redact_urls
        failed = False

        def stock(metric, fn, label):
            nonlocal failed
            try:
                v, how = fn()
            except Exception as e:  # noqa: BLE001 — unknown, never 0
                out.fail(SOURCE, NAME, f"{metric}: {redact_urls(e)[:300]}", TIER)
                failed = True
                return
            out.add(point(NAME, metric, v, f"{SOURCE}:{label}", TIER), SOURCE, NAME,
                    f"{metric}: {v:,.2f} ({how})"[:480], TIER)

        def flows(metric, rows: dict, label, msg=""):
            df = tidy(sorted(rows.items()), NAME, metric, f"{SOURCE}:{label}", TIER)
            out.add(df, SOURCE, NAME, f"{metric}: {len(df)} day(s), {sum(rows.values()):,.2f} {msg}"[:480], TIER)

        sp = self.spec
        stock("wm_staking_base_tokens", self.staking_base, "chain:base[core+premier+network_builders balanceOf, "
                                                           "vested totalSupply]")
        stock("wm_buyback_held_tokens", self.held_now, "chain:balanceOf(buyback contract 0xDFb7 base+bsc, buyback "
                                                       "Safe 0x0b6e, account 0x202d base+bsc)")
        stock("wm_multisig_2of3_tokens", lambda: self.cardano_scripts(sp["cardano_multisig_2of3"]),
              "koios:credential_utxos[the two 2-of-3 multisigs]")
        stock("wm_signer_family_tokens", lambda: self.cardano_scripts(sp["cardano_signer_family"]),
              "koios:credential_utxos[the signer family, 8 scripts]")
        # per complete day, each with its own cursor: buybacks (Base, BNB), rewards, recovery
        for chain in ("base", "bsc"):
            ck = f"{key}:buyback_{chain}_to"
            days = self._days_after(ck, since if chain == "base" else None, max_days)
            if not days:
                continue
            try:
                tok, usd, how = self.buyback_days(chain, days)
            except Exception as e:  # noqa: BLE001
                out.fail(SOURCE, NAME, f"wm_buyback_{chain}: {days[0]}..{days[-1]} NOT READ: {redact_urls(e)[:240]}",
                         TIER)
                failed = failed or chain == "base"
                if chain == "bsc":                         # past the horizon a day can never be read: say so, move on
                    self.daily.set(ck, days[-1])
                continue
            coin = sp["stablecoin"][chain][0]
            flows(f"wm_buyback_{chain}_tokens", tok, f"chain:{chain}:Transfer(WMTX into 0xDFb7)", how)
            flows(f"wm_buyback_{chain}_usd", usd, f"chain:{chain}:Transfer({coin} out of 0xDFb7)", how)
            self.daily.set(ck, days[-1])
        rk = f"{key}:rewards"
        days = self._days_after(f"{rk}_to", since, max_days)
        if days:
            try:
                state = json.loads(self.daily.get(rk) or "{}") if since is None else {}
                a, b, spans = self._day_blocks("base", days)
                if state.get("block") and int(state["block"]) + 1 < a:
                    spans = {"(before)": (int(state["block"]) + 1, a - 1), **spans}
                pdays, new_state, how = self.rewards(state, b, spans)
                pdays.pop("(before)", None)
                for cls, metric in (("revenue", "wm_reward_revenue_funded_tokens"),
                                    ("new_supply", "wm_reward_new_supply_tokens"),
                                    ("untraced", "wm_reward_untraced_tokens")):
                    rows = {d: (pdays.get(d) or {}).get(cls, 0.0) for d in days}
                    flows(metric, rows, f"chain:base:rewards[{cls}; FIFO over each reward treasury's inflows, "
                                        "config.WM_CHAIN]", how)
                self.daily.set(rk, json.dumps(new_state))
                self.daily.set(f"{rk}_to", days[-1])
            except Exception as e:  # noqa: BLE001
                out.fail(SOURCE, NAME, f"wm_reward_*: {days[0]}..{days[-1]}: {redact_urls(e)[:300]}", TIER)
                failed = True
        ck = f"{key}:recovery_to"
        days = self._days_after(ck, since, max_days)
        if days:
            try:
                m, net, how = self.recovery_base_days(days)
            except Exception as e:  # noqa: BLE001
                out.fail(SOURCE, NAME, f"wm_recovery (Base): {days[0]}..{days[-1]}: {redact_urls(e)[:300]}", TIER)
                failed = True
            else:
                flows("wm_recovery_mint_tokens", m, f"chain:base:mint()[tx to token, {MINT_SELECTOR}]", how)
                flows("wm_recovery_new_supply_tokens", net, "chain:base[self-mints by the recovery minter − its "
                                                            "transfers to the claim contract (matched by Ethereum "
                                                            "migration burns)]", how)
                self.daily.set(ck, days[-1])
        ck = f"{key}:burns_to"
        days = self._days_after(ck, since_eth or since, max_days)
        if days:
            try:
                bu, how = self.burn_days(days)
            except Exception as e:  # noqa: BLE001
                out.fail(SOURCE, NAME, f"wm_recovery_burn_tokens: {days[0]}..{days[-1]}: {redact_urls(e)[:300]}", TIER)
                failed = True
            else:
                flows("wm_recovery_burn_tokens", bu, "chain:ethereum:Transfer(to 0x0)", how)
                self.daily.set(ck, days[-1])
        if not failed:
            self.daily.done(key, day)


if __name__ == "__main__":
    # One read into the store the run uses ($TOKEN_METRICS_DB), through the run's own collector and upsert:
    #   python -m fetch.wm_chain --history 2026-09-08     (every complete day from that day, once)
    import argparse

    import store

    from .base import FetchOutput

    ap = argparse.ArgumentParser(description="World Mobile from the chain: one read into the store")
    ap.add_argument("--history", metavar="YYYY-MM-DD", help="read every complete day from this day (once)")
    ap.add_argument("--history-eth", metavar="YYYY-MM-DD", help="the Ethereum burns from this day (the keyless RPC's "
                                                                "log horizon is later than Base's)")
    a = ap.parse_args()
    res = FetchOutput()
    WmChain().run([{"name": NAME}], None, res, since=a.history, max_days=400 if a.history else MAX_DAYS,
                  since_eth=a.history_eth)
    for e in res.log:
        print(e.status, e.message[:200])
    print("rows stored:", store.Store().upsert(res.frame()))
