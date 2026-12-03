"""
fetch/wm_chain.py — tier wm_chain: WORLD MOBILE BUILT FROM THE CHAIN (R37b, Jake 2026-12-01; R38 Alchemy route).

World Mobile's statistics API (stats.worldmobilechain.com/api/) is DISALLOWED by its robots.txt, so it stays off
(config.WM_STATS_API_ALLOWED = False) and EVERY World Mobile series is built here from the chains themselves (Koios for
Cardano; Base / BNB Chain / Ethereum through ALCHEMY since R38), the path that is ACTIVE for World Mobile. The rules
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
                                  USDC Transfer OUT of it (the purchase).
  wm_buyback_bsc_tokens / _usd    the same on BNB Chain (USDT). If the Alchemy app has BNB Chain switched off (Alchemy
                                  answers that the network is not enabled) the BNB leg is NOT READ and stays UNTRACED.
  wm_reward_revenue_funded_tokens THE REWARD-SOURCE RULE (Jake 2026-12-01, sharpened R38), measured per transfer: each
  wm_reward_new_supply_tokens     staking reward paid on Base is split by what funded the WMTX that paid it — FIFO over
                                  the inflows of every wallet the tokens passed through on the issuer side (the two
                                  revenue sources and the reward treasuries; each keeps its own lot ledger, and a
                                  transfer between two of them carries its lots across). A lot is REVENUE-FUNDED only
                                  where a revenue source (the buyback contract or the buyback Safe, config.WM_CHAIN
                                  revenue_sources) BOUGHT it with a stablecoin: the WMTX arrived in a transaction that
                                  moved USDC (USDT on BNB) OUT of that same source (R38, Jake's decision 2). Everything
                                  else — the Safe's recovery self-mint (4,769,198.00 on 2026-11-26), a mint, the 29% node
                                  / staking pool, another treasury, a transfer without a stablecoin leg — is NEW SUPPLY
                                  ON THE FLOAT. A ledger's balance at the scan start is one opening lot, NEW SUPPLY when
                                  the scan starts before the revenue sources' first transfer (nothing from them can be in
                                  it), else NOT TRACED (wm_reward_untraced_tokens). Premier and Locked Staking pay from
                                  their reward treasuries (pull via allowance): every treasury outflow to a staker is a
                                  reward. Core pays from its own balance above stake: its reward-pool TOP-UPS (an inflow
                                  whose transaction carries no Stake event from Core, read from the receipt) are the
                                  measured flow, dated the day they land, split by the sender's lots.
  wm_recovery_mint_tokens / _burn the direct Base mint() calls and the Ethereum burns.
  wm_recovery_new_supply_tokens   the recovery minter's SELF-MINTS (direct mint() to itself, the "18 mints, 39.9M" from
                                  2026-10-05) are NEW SUPPLY on their day — the snapshot re-issue of 2026-09-22/23
                                  (41,228,706.69, config recovery_restatement_until) stays the declared restatement
                                  (G6) — LESS what it sends on to the claim contract 0x58f4… that day:
                                  the claim contract's inflows equal the Ethereum migration burns to the token
                                  (1,082,542.79 = 1,082,542.79 to 2026-11-30), so those tokens are matched by burns.

THE ROUTE (R38, Jake 2026-12-01): every history read on Base, BNB Chain and Ethereum goes to Alchemy, keyed by
ALCHEMY_API_KEY from .env (fetch.chain.alchemy_endpoint: base-mainnet / bnb-mainnet / eth-mainnet .g.alchemy.com/v2/
<key>; the key is never printed — every message passes fetch.chain.redact_urls, every URL is masked after /v2/). Jake's
keyless run of 2026-12-01 failed on the public RPCs (HTTP 429 from mainnet.base.org and base-rpc.publicnode.com, 525 from
eth.llamarpc.com, BNB chunks past the free RPC's log horizon). Alchemy's Free tier serves eth_getLogs over at most 10
blocks a call (config.ALCHEMY_GETLOGS_MAX_RANGE, from its own error body) — a 3-month scan would be ~400k calls — so
every Transfer-shaped read uses alchemy_getAssetTransfers instead (category erc20, one token, from / to one address,
1,000 a page, paged by pageKey; listed for Base, BNB and Ethereum in Alchemy's feature matrix, config TRANSFER_FIRST_
CHAINS). The zero address is not a Transfers-API filter (it is the API's default for an unset side), so the mint and
burn reads take every transfer of the token in the range and keep those from / to 0x0. The Core Stake check reads the
top-up's receipt (eth_getTransactionReceipt) instead of a log scan. 429s are retried with backoff and every Alchemy call
is paced to the plan's compute units (fetch.base.Http, fetch.alchemy_usage). No ALCHEMY_API_KEY: every flow is NOT READ
with that reason (never 0); the latest-state stocks (balanceOf) still try the keyless RPC list.

Cursors (last complete UTC day / block) and the reward lots live in daily-checks.json. `python -m fetch.wm_chain
--history 2026-09-08` fills from config.WM_CHAIN["scan_from_block"] once. User-Agent token-metrics-check/1.0.
"""
from __future__ import annotations

import json
import logging
from datetime import timedelta

import pandas as pd

import check_offline_items as _coi   # the keccak-checked selectors (tests/test_adapters.py)
from .base import Http, HttpError, point, tidy, today
from .wm_stats import DECIMALS, MINT_SELECTOR, TOKEN, WmStats

log = logging.getLogger("token_metrics.fetch.wm_chain")

SOURCE = "wm_chain"
TIER = 2
NAME = "World Mobile"
UA = "token-metrics-check/1.0"
KOIOS = "https://api.koios.rest/api/v1"
WMTX_UNIT = "e5a42a1a1d3d1da71b0449663c32798725888d2eb0843c4dabeca05a"
WMTX_NAME = "576f726c644d6f62696c65546f6b656e58"
# Core: the event a stake emits (87 of 88 inflows, 2026-09-07..12-01): Staked(address,uint256), keccak-checked prefix
STAKE_TOPICS = (_coi.TOPIC4_STAKED,)
ZERO = "0x" + "0" * 40
ALCHEMY_CHAINS = ("base", "bsc", "ethereum")    # fetch.chain.ALCHEMY_HOSTS: base-mainnet, bnb-mainnet, eth-mainnet
PAGE = 1000                                     # alchemy_getAssetTransfers maxCount (its maximum)
MAX_PAGES = 3000                                # a runaway guard: a range not exhausted by then is not returned
RULE = "r38"                                    # the reward-ledger state's rule: a state from another rule is reopened
MAX_DAYS = 3
METRICS = ("wm_staking_base_tokens", "wm_buyback_held_tokens", "wm_multisig_2of3_tokens", "wm_signer_family_tokens",
           "wm_buyback_base_tokens", "wm_buyback_base_usd", "wm_buyback_bsc_tokens", "wm_buyback_bsc_usd",
           "wm_reward_revenue_funded_tokens", "wm_reward_new_supply_tokens", "wm_reward_untraced_tokens",
           "wm_recovery_mint_tokens", "wm_recovery_burn_tokens", "wm_recovery_new_supply_tokens")


class NotRead(RuntimeError):
    """A read that cannot be made (no Alchemy key, or the network is not enabled on the key's app). Never a 0."""


def _topic(addr: str) -> str:
    return "0x" + addr.lower()[2:].rjust(64, "0")


def _addr(topic: str) -> str:
    return "0x" + topic[26:].lower()


def _n(x) -> int:
    """A block number / log index as an int, from the RPC's hex string or the Transfers API's int."""
    return int(x, 16) if isinstance(x, str) and x.startswith("0x") else int(x)


def _network_off(text: str) -> bool:
    t = str(text).lower()
    return "not enabled" in t or "isn't enabled" in t or ("not supported" in t and "network" in t)


def inflow_class(sender: str, tx: str, holder: str, spec: dict, purchases: dict) -> str:
    """THE REWARD-SOURCE RULE (R38) for a lot from an address whose own lots are not tracked: 'revenue' only when
    `holder` is a revenue source (the buyback contract or the buyback Safe) and the tokens came in a transaction that
    moved a stablecoin OUT of it (a purchase, `purchases[holder]` = those tx hashes); everything else — a self-mint,
    a mint, the node / staking pool, another treasury, a transfer with no stablecoin leg — is 'new_supply'."""
    srcs = {a.lower() for a in spec["revenue_sources"]}
    return "revenue" if holder.lower() in srcs and tx.lower() in purchases.get(holder.lower(), set()) else "new_supply"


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
    """The block search and the stocks are WmStats' own; the history (Transfers) goes to Alchemy; nothing here calls the
    stats API."""

    def __init__(self, http=None, daily=None, rpc=None, budget_s: float = 200.0, spec: dict | None = None,
                 transfers=None):
        super().__init__(http=http, daily=daily, rpc=rpc, budget_s=budget_s)
        if http is None:
            self.http.s.headers["User-Agent"] = UA
        if spec is None:
            import config
            spec = config.WM_CHAIN
        self.spec = spec
        self._transfers = transfers          # tests: (chain, params) -> [transfer log, ...] (the Transfers API stand-in)
        self._ahttp = None
        self.alchemy_off: dict = {}          # chain -> why Alchemy cannot serve it this run (network not enabled)

    def api(self, path: str) -> dict:          # never: robots.txt disallows /api/
        raise RuntimeError("wm_chain never calls the stats API (robots.txt disallows /api/)")

    # ---------------------------------------------------------------- the Alchemy route (R38)
    def alchemy_why_not(self, chain: str) -> str | None:
        """Why `chain` cannot be read through Alchemy this run (None when it can). Never contains the key."""
        if self._rpc is not None or self._transfers is not None:
            return None                                              # tests inject the chain
        if chain in self.alchemy_off:
            return self.alchemy_off[chain]
        from .chain import (
            ALCHEMY_HOSTS,
            alchemy_endpoint,
            alchemy_key_problem,
        )
        problem = alchemy_key_problem()
        if problem:
            return problem
        if not alchemy_endpoint(chain):
            return (f"ALCHEMY_API_KEY is not set (.env or the environment) — the {chain} history is read only through "
                    f"Alchemy ({ALCHEMY_HOSTS.get(chain)}); the keyless RPCs answered 429 / 525 / an empty list past "
                    "their log horizon")
        return None

    def need_alchemy(self, chain: str) -> None:
        why = self.alchemy_why_not(chain)
        if why:
            raise NotRead(why)

    def acall(self, chain: str, method: str, params: list):
        """One JSON-RPC call to the chain's keyed Alchemy endpoint: 429 / 5xx retried with backoff, paced to the plan's
        compute units (fetch.base.Http). A network the key's app has not enabled marks the chain off for the run."""
        if self._rpc is not None:
            return self._rpc(chain, method, params)
        self.need_alchemy(chain)
        from .chain import ALCHEMY_HOSTS, alchemy_endpoint, redact_urls
        if self._ahttp is None:
            self._ahttp = Http(retries=6, timeout=60)
            self._ahttp.s.headers["User-Agent"] = UA

        def off(msg: str) -> NotRead:
            self.alchemy_off[chain] = (f"Alchemy answered that {ALCHEMY_HOSTS.get(chain)} is not enabled for this "
                                       f"key's app ({msg[:160]}): the {chain} leg stays UNTRACED")
            return NotRead(self.alchemy_off[chain])
        try:
            r = self._ahttp.post(alchemy_endpoint(chain), json_body={"jsonrpc": "2.0", "id": 1, "method": method,
                                                                     "params": params})
        except HttpError as e:
            msg = redact_urls(e)
            raise (off(msg) if _network_off(msg) else RuntimeError(f"alchemy {chain} {method}: {msg[:240]}")) from None
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"alchemy {chain} {method}: {redact_urls(e)[:240]}") from None
        if not isinstance(r, dict):
            raise RuntimeError(f"alchemy {chain} {method}: not a JSON object")
        if r.get("error"):
            msg = redact_urls(r["error"].get("message") if isinstance(r["error"], dict) else r["error"])
            raise (off(msg) if _network_off(msg) else RuntimeError(f"alchemy {chain} {method}: {msg[:240]}"))
        return r.get("result")

    def rpc(self, chain: str, method: str, params: list):
        """Alchemy first on Base / BNB / Ethereum; the keyless list (WmStats.rpc) only where Alchemy cannot serve the
        chain — used for the latest-state stocks; the flows call need_alchemy before they start."""
        if self._rpc is not None:
            return self._rpc(chain, method, params)
        if chain in ALCHEMY_CHAINS and self.alchemy_why_not(chain) is None:
            try:
                return self.acall(chain, method, params)
            except NotRead:
                pass
        return super().rpc(chain, method, params)

    def transfers(self, chain: str, token: str, a: int, b: int, frm: str | None = None, to: str | None = None) -> list:
        """Every ERC-20 Transfer of `token` in blocks [a, b] (from `frm` / to `to` where given), oldest first, through
        alchemy_getAssetTransfers paged by pageKey — each as its Transfer log (blockNumber / logIndex ints, data the
        raw value, topics from / to)."""
        p = {"fromBlock": hex(a), "toBlock": hex(b), "contractAddresses": [token], "category": ["erc20"],
             "excludeZeroValue": False, "order": "asc", "maxCount": hex(PAGE)}
        if frm:
            p["fromAddress"] = frm
        if to:
            p["toAddress"] = to
        if self._transfers is not None:
            return self._transfers(chain, p)
        self.need_alchemy(chain)
        from .explorer import alchemy_transfer_log
        out, seen, key = [], set(), None
        for _ in range(MAX_PAGES):
            res = self.acall(chain, "alchemy_getAssetTransfers", [{**p, **({"pageKey": key} if key else {})}]) or {}
            if not isinstance(res, dict) or not isinstance(res.get("transfers"), list):
                raise RuntimeError(f"alchemy {chain} alchemy_getAssetTransfers: no transfers list in the answer")
            for t in res["transfers"]:
                e = alchemy_transfer_log(t, token)
                k = (e["transactionHash"], e["logIndex"])
                if k in seen or str(e["address"]).lower() != token.lower():
                    continue
                seen.add(k)
                out.append(e)
            key = res.get("pageKey")
            if not key:
                return sorted(out, key=lambda x: (x["blockNumber"], x["logIndex"]))
        raise RuntimeError(f"alchemy {chain}: {MAX_PAGES} pages without exhausting blocks {a}-{b} — a truncated history "
                           "is not returned as a complete one")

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
        range measured (0 where no purchase)."""
        self.need_alchemy(chain)
        bb = self.spec["buyback_contract"]
        _coin, stable, sdec = self.spec["stablecoin"][chain]
        a, b, spans = self._day_blocks(chain, days)
        tok = {d: 0.0 for d in days}
        usd = {d: 0.0 for d in days}
        for lg in self.transfers(chain, TOKEN[chain], a, b, to=bb):
            if _addr(lg["topics"][1]) in (bb.lower(), ZERO) or _addr(lg["topics"][2]) != bb.lower():
                continue
            d = self._day_of(spans, _n(lg["blockNumber"]))
            if d:
                tok[d] += int(lg["data"], 16) / 10 ** DECIMALS
        for lg in self.transfers(chain, stable, a, b, frm=bb):
            if _addr(lg["topics"][1]) != bb.lower():
                continue
            d = self._day_of(spans, _n(lg["blockNumber"]))
            if d:
                usd[d] += int(lg["data"], 16) / 10 ** sdec
        return tok, usd, f"{chain} blocks {a}-{b} (Alchemy Transfers API)"

    # ---------------------------------------------------------------- the reward-source rule
    def _flows(self, addr: str, a: int, b: int) -> list:
        """Every WMTX transfer in or out of `addr` on Base in [a, b], oldest first: (block, log index, sign, other,
        tokens, tx, addr). A transfer out sorts before the same log's transfer in (sign −1 < 1)."""
        rows = []
        addr = addr.lower()
        for sign, kw in ((1, {"to": addr}), (-1, {"frm": addr})):
            for lg in self.transfers("base", TOKEN["base"], a, b, **kw):
                f, t = _addr(lg["topics"][1]), _addr(lg["topics"][2])
                if (t if sign > 0 else f) != addr or f == t:
                    continue
                v = int(lg["data"], 16) / 10 ** DECIMALS
                if v <= 0:
                    continue                                    # zero-value transfers (address poisoning)
                rows.append((_n(lg["blockNumber"]), _n(lg["logIndex"]), sign, f if sign > 0 else t, v,
                             str(lg["transactionHash"]).lower(), addr))
        return sorted(rows)

    def _purchases(self, src: str, a: int, b: int) -> set:
        """The transactions in [a, b] that moved a stablecoin OUT of `src` on Base: a WMTX inflow in one of them was
        BOUGHT (R38: only bought tokens are revenue-funded)."""
        coins = self.spec.get("purchase_stablecoins", {}).get("base") or (self.spec["stablecoin"]["base"][1],)
        out = set()
        for coin in coins:
            for lg in self.transfers("base", coin, a, b, frm=src):
                if _addr(lg["topics"][1]) == src.lower():
                    out.add(str(lg["transactionHash"]).lower())
        return out

    def _stake_tx(self, core: str, tx: str, cache: dict) -> bool:
        """True when the transaction carries a Stake event from Core (the inflow is principal, not a reward top-up)."""
        if tx not in cache:
            rc = self.rpc("base", "eth_getTransactionReceipt", [tx]) or {}
            if not isinstance(rc, dict) or not isinstance(rc.get("logs"), list):
                raise RuntimeError(f"base eth_getTransactionReceipt {tx[:12]}…: no receipt — a top-up is not guessed")
            cache[tx] = any(str(lg.get("address", "")).lower() == core and lg.get("topics")
                            and str(lg["topics"][0])[:10] in STAKE_TOPICS for lg in rc["logs"])
        return cache[tx]

    def rewards(self, state: dict, end_block: int, spans: dict, head_balance_block: int | None = None) -> tuple:
        """Advance the reward ledgers to `end_block`: ({day: {class: tokens}}, new state, detail). `state` is
        {"rule": RULE, "block": last block booked, "lots": {address: [[class, tokens], ...]}} with a ledger for each
        revenue source and each pull treasury; an empty state (or one from another rule) opens every ledger at spec
        scan_from_block with its opening balance as one lot. Every event of every tracked address is booked in one
        chain order, so a transfer between two of them carries the sender's drawn lots to the receiver."""
        sp = self.spec
        if state.get("rule") != RULE:
            state = {}
        start = int(state.get("block") or (sp["scan_from_block"] - 1)) + 1
        lots = {k: [list(x) for x in v] for k, v in (state.get("lots") or {}).items()}
        per_day: dict = {}
        issuer = {x.lower() for x in sp["issuer_side"]}
        sources = [a.lower() for a in sp["revenue_sources"]]
        pulls = [t["address"].lower() for t in sp["reward_treasuries"] if t["pays"] != "topup"]
        cores = [t["address"].lower() for t in sp["reward_treasuries"] if t["pays"] == "topup"]
        names = {t["address"].lower(): t["name"] for t in sp["reward_treasuries"]}
        detail = []
        events = []
        hb = None
        for addr in sources + pulls:
            if addr in lots:
                events += self._flows(addr, start, end_block)
                continue
            # open the ledger: balance now − flows since start
            hb = hb or head_balance_block or int(self.rpc("base", "eth_blockNumber", []), 16)
            fl = self._flows(addr, start, hb)
            now = self.erc20("base", TOKEN["base"], addr)
            opening = now - sum(s * v for _b, _i, s, _o, v, _t, _a in fl)
            cls = "untraced" if addr in sources else ("new_supply" if start < sp["revenue_sources_first_block"]
                                                      else "untraced")
            lots[addr] = [[cls, max(0.0, opening)]] if opening > 1e-6 else []
            detail.append(f"{names.get(addr, 'revenue source ' + addr[:6] + '…' + addr[-4:])} opened at block "
                          f"{start}: {opening:,.2f} ({cls})")
            events += [f for f in fl if f[0] <= end_block]
        for addr in cores:
            events += self._flows(addr, start, end_block)
        purchases = {s: self._purchases(s, start, end_block) for s in sources}
        detail.append("bought with a stablecoin: " + ", ".join(f"{s[:6]}…{s[-4:]} {len(purchases[s])} tx"
                                                                 for s in sources))
        stake_cache: dict = {}
        carried: dict = {}                                       # (tx, log index) -> the lots drawn by the sender
        for blk, li, sign, other, v, tx, addr in sorted(events, key=lambda e: (e[0], e[1], e[2], e[6])):
            d = self._day_of(spans, blk)
            if addr in cores:
                if sign < 0 or self._stake_tx(addr, tx, stake_cache):
                    continue                                    # Core: a stake is principal, not a reward
                split = carried.pop((tx, li), None) or {inflow_class(other, tx, addr, sp, purchases): v}
                if d:
                    for c, x in split.items():
                        per_day.setdefault(d, {})[c] = per_day.setdefault(d, {}).get(c, 0.0) + x
                continue
            if sign > 0:
                split = carried.pop((tx, li), None)
                if split is None:
                    lots[addr].append([inflow_class(other, tx, addr, sp, purchases), v])
                else:
                    lots[addr] += [[c, x] for c, x in split.items() if x > 1e-9]
                continue
            drawn = fifo_draw(lots[addr], v)
            if other in sources or other in pulls or other in cores:
                carried[(tx, li)] = drawn                       # travels to the tracked receiver, in this same order
                continue
            if other in issuer or not d or addr in sources:
                continue                                        # a move between issuer wallets / a source's own spend
            for c, x in drawn.items():
                per_day.setdefault(d, {})[c] = per_day.setdefault(d, {}).get(c, 0.0) + x
        return per_day, {"rule": RULE, "block": end_block, "lots": lots}, "; ".join(detail)

    # ---------------------------------------------------------------- recovery: self-mints net of matched burns
    def recovery_base_days(self, days: list[str]) -> tuple[dict, dict, str]:
        """({day: every direct mint() on Base}, {day: the recovery minter's self-mints − its transfers to the claim
        contract}, detail) for complete UTC days; every day of the range measured (0 where nothing happened). The zero
        address is no Transfers-API filter: every WMTX transfer of the range is read and the mints (from 0x0) kept."""
        self.need_alchemy("base")
        sp = self.spec
        minter, claim = sp["recovery_minter"].lower(), sp["claim_contract"].lower()
        a, b, spans = self._day_blocks("base", days)
        mints, net = {d: 0.0 for d in days}, {d: 0.0 for d in days}
        for lg in self.transfers("base", TOKEN["base"], a, b):
            if _addr(lg["topics"][1]) != ZERO:
                continue
            tx = self.rpc("base", "eth_getTransactionByHash", [lg["transactionHash"]]) or {}
            if (tx.get("to") or "").lower() != TOKEN["base"].lower() or tx.get("input", "")[:10] != MINT_SELECTOR:
                continue                                         # a CCIP pool mint, not the recovery minting
            d = self._day_of(spans, _n(lg["blockNumber"]))
            if not d:
                continue
            v = int(lg["data"], 16) / 10 ** DECIMALS
            mints[d] += v
            if _addr(lg["topics"][2]) == minter and d > sp["recovery_restatement_until"]:
                net[d] += v                                      # a SELF-mint: new supply until matched
        for lg in self.transfers("base", TOKEN["base"], a, b, frm=minter, to=claim):
            if _addr(lg["topics"][1]) != minter or _addr(lg["topics"][2]) != claim:
                continue
            d = self._day_of(spans, _n(lg["blockNumber"]))
            if d:
                net[d] -= int(lg["data"], 16) / 10 ** DECIMALS
        return mints, net, f"base blocks {a}-{b} (Alchemy Transfers API)"

    def burn_days(self, days: list[str]) -> tuple[dict, str]:
        """{day: WMTX burned on the deprecated Ethereum contract (Transfer to 0x0)} for complete UTC days: every
        transfer of the token in the range, those to 0x0 kept (the zero address is no Transfers-API filter)."""
        self.need_alchemy("ethereum")
        a, b, spans = self._day_blocks("ethereum", days)
        burns = {d: 0.0 for d in days}
        for lg in self.transfers("ethereum", TOKEN["ethereum"], a, b):
            if _addr(lg["topics"][2]) != ZERO:
                continue
            d = self._day_of(spans, _n(lg["blockNumber"]))
            if d:
                burns[d] += int(lg["data"], 16) / 10 ** DECIMALS
        return burns, f"ethereum blocks {a}-{b} (Alchemy Transfers API)"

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

        def why(e: Exception) -> str:
            return ("NOT READ — " if isinstance(e, NotRead) else "") + redact_urls(e)

        def stock(metric, fn, label):
            nonlocal failed
            try:
                v, how = fn()
            except Exception as e:  # noqa: BLE001 — unknown, never 0
                out.fail(SOURCE, NAME, f"{metric}: {why(e)[:300]}", TIER)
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
            days = self._days_after(ck, since, max_days)
            if not days:
                continue
            try:
                tok, usd, how = self.buyback_days(chain, days)
            except Exception as e:  # noqa: BLE001 — unknown, never 0; the cursor stays so the days are read later
                out.fail(SOURCE, NAME, f"wm_buyback_{chain}: {days[0]}..{days[-1]} {why(e)[:280]}", TIER)
                failed = failed or chain == "base"
                continue
            coin = sp["stablecoin"][chain][0]
            flows(f"wm_buyback_{chain}_tokens", tok, f"chain:{chain}:Transfer(WMTX into 0xDFb7)", how)
            flows(f"wm_buyback_{chain}_usd", usd, f"chain:{chain}:Transfer({coin} out of 0xDFb7)", how)
            self.daily.set(ck, days[-1])
        rk = f"{key}:rewards"
        days = self._days_after(f"{rk}_to", since, max_days)
        if days:
            try:
                self.need_alchemy("base")
                state = json.loads(self.daily.get(rk) or "{}") if since is None else {}
                if state.get("rule") != RULE:
                    state = {}
                a, b, spans = self._day_blocks("base", days)
                if state.get("block") and int(state["block"]) + 1 < a:
                    spans = {"(before)": (int(state["block"]) + 1, a - 1), **spans}
                pdays, new_state, how = self.rewards(state, b, spans)
                pdays.pop("(before)", None)
                for cls, metric in (("revenue", "wm_reward_revenue_funded_tokens"),
                                    ("new_supply", "wm_reward_new_supply_tokens"),
                                    ("untraced", "wm_reward_untraced_tokens")):
                    rows = {d: (pdays.get(d) or {}).get(cls, 0.0) for d in days}
                    flows(metric, rows, f"chain:base:rewards[{cls}; FIFO over the issuer-side ledgers, revenue = "
                                        "bought with a stablecoin by the buyback contract / Safe, config.WM_CHAIN]", how)
                self.daily.set(rk, json.dumps(new_state))
                self.daily.set(f"{rk}_to", days[-1])
            except Exception as e:  # noqa: BLE001
                out.fail(SOURCE, NAME, f"wm_reward_*: {days[0]}..{days[-1]}: {why(e)[:300]}", TIER)
                failed = True
        ck = f"{key}:recovery_to"
        days = self._days_after(ck, since, max_days)
        if days:
            try:
                m, net, how = self.recovery_base_days(days)
            except Exception as e:  # noqa: BLE001
                out.fail(SOURCE, NAME, f"wm_recovery (Base): {days[0]}..{days[-1]}: {why(e)[:300]}", TIER)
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
                out.fail(SOURCE, NAME, f"wm_recovery_burn_tokens: {days[0]}..{days[-1]}: {why(e)[:300]}", TIER)
                failed = True
            else:
                flows("wm_recovery_burn_tokens", bu, "chain:ethereum:Transfer(to 0x0)", how)
                self.daily.set(ck, days[-1])
        if not failed:
            self.daily.done(key, day)


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    # One read into the store the run uses ($TOKEN_METRICS_DB), through the run's own collector and upsert:
    #   python -m fetch.wm_chain --history 2026-09-08 --history-eth 2026-09-30
    # ALCHEMY_API_KEY comes from .env (the repo root), as for token_metrics.py; it is never printed.
    import argparse
    from pathlib import Path

    from dotenv import load_dotenv

    import store

    from .base import FetchOutput
    from .chain import ALCHEMY_HOSTS, alchemy_endpoint, alchemy_key_problem, redact_urls

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    ap = argparse.ArgumentParser(description="World Mobile from the chain: one read into the store")
    ap.add_argument("--history", metavar="YYYY-MM-DD", help="read every complete day from this day (once)")
    ap.add_argument("--history-eth", metavar="YYYY-MM-DD", help="the Ethereum burns from this day (default: --history)")
    a = ap.parse_args()
    for c in ALCHEMY_CHAINS:
        print(f"alchemy {ALCHEMY_HOSTS[c]}: " + (alchemy_key_problem() or ("key from .env (not shown)"
                                                                         if alchemy_endpoint(c) else
                                                                         "NO KEY — ALCHEMY_API_KEY is not set")))
    res = FetchOutput()
    WmChain().run([{"name": NAME}], None, res, since=a.history, max_days=400 if a.history else MAX_DAYS,
                  since_eth=a.history_eth)
    for e in res.log:
        print(e.status, redact_urls(e.message)[:240])
    print("rows stored:", store.Store().upsert(res.frame()))
