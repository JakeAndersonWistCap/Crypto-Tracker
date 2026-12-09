"""
fetch/origintrail.py — R24: OriginTrail (TRAC) from its own contracts. Keyless public RPCs only (no key, no login).

WHAT TRAC IS ON CHAIN (read 2026-11-26; docs/r24_trac_section.md):
  * ONE supply. The Ethereum ERC-20 (TracToken, Sourcify full match) has totalSupply 500,000,000 and mintingFinished() =
    true: nothing more can ever be minted. Base TRAC is an OptimismMintableERC20 (remoteToken() = the Ethereum token,
    bridge() = the L2 standard bridge), Gnosis TRAC is an Omnibridge token, NeuroWeb TRAC is a Snowbridge asset: all
    LOCK-AND-MINT. The Ethereum escrow (L1StandardBridge, Omnibridge mediator, the Snowbridge Agent) holds at least the
    supply of each copy, so the copies are claims on tokens already inside the 500,000,000 — never added to it.
  * DKG V10 on Base and Gnosis: the Hub (config) resolves every contract. Staked TRAC sits in the V8 StakingStorage and
    the V10 ConvictionStakingStorage (positions are ERC-721 NFTs with lock tiers). Publishers' fees reach the stakers'
    reward pool as EpochStorageV8 TokensAddedToEpochRange(shardId, startEpoch, endEpoch, tokenAmount, remainder); the
    rewards that reach a staker, net of the node operator fee and the protocol treasury fee, are StakingV10
    RewardsClaimed(tokenId, amount) (compounded into the position). The treasury fee is skimmed only when
    ParametersStorage.protocolTreasury() is set; it reads the zero address (fee dormant).

STORED (tier 2, project OriginTrail), per UTC day:
    locked_tokens                  TRAC held by the V8 StakingStorage + V10 ConvictionStakingStorage, Base + Gnosis (a day
                                   is stored only when every leg was read; NeuroWeb's V8 stake is NOT read — said in the
                                   source text, never counted as 0)
    trac_publish_fees_tokens       publishers' TRAC credited to the staker reward pool (sum of tokenAmount)
    fees_usd / revenue_usd         that x the day's price (DefiLlama's relay of CoinGecko's price)
    trac_staker_rewards_tokens     rewards that reached stakers (RewardsClaimed)
    trac_staker_rewards_usd        that x the day's price — paid to stakers out of the reward pool; HOLDER VALUE credits
                                   the share funded by publishers (config.HOLDER_VALUE extra_credit_share, R37)
The same reads build fixtures/real_origintrail.json (`python -m fetch.origintrail --dump`), as of the build's common
as-of date.

R42 (Jake 2026-12-03): locked_tokens' HISTORY is read by archive_backfill.py (stake_backfill below) — the same four
balances at each past day's first block, the same source text marked `archive`. That pass alone asks a keyed endpoint
first where .env holds one (BASE_RPC_URL / the Alchemy key; GNOSIS_RPC_URL if set), then the keyless ones.
"""
from __future__ import annotations

import json
import logging
import time
import urllib.request
from datetime import datetime, timezone

import pandas as pd

import config

from .base import point, tidy, today

log = logging.getLogger("token_metrics.fetch.origintrail")

SOURCE = "origintrail_chain"
TIER = 2
# R36: what the two fee series read (the source text says it on every row)
FEE_WHAT = "EpochStorageV8.TokensAddedToEpochRange[excl. PCA settlements]"
PCA_WHAT = ("PublishingConviction settlement -> EpochStorageV8.TokensAddedToEpochRange, spread evenly over each event's "
            "epoch range then over the epoch's 30 days:PCA COMMITMENTS, MIXED (migrated V8 publisher balance + issuer "
            "top-up, R37), NOT OUTSIDE DEMAND")
PCA_PARTIAL_WHY = "[base PCA settlements before 2026-09-07 not readable on keyless RPCs]"
# R40: the daily read's Base scan covers its window only (publicnode, the one keyless Base endpoint that serves 50,000-block
# log ranges, now refuses blocks older than about a month as archive requests: 51,503,906 = 2026-09-19 was its oldest on
# 2026-12-02). No Base PCA settlement was found from 2026-09-19 to 2026-12-02 (26,716 PCA transactions, none with a
# TokensAddedToEpochRange event), so the schedule read is the same today; the label says what is read
PCA_WINDOW_WHY = "[base PCA settlements before the read window not read: keyless Base RPCs serve about a month of logs]"
UA = "token-metrics-check/1.0"
RETRIES = 6


# ============================================================================================== selectors (keccak)
def _keccak(text: str) -> bytes:
    from web3 import Web3                                   # noqa: PLC0415 — the repo's dependency
    return bytes(Web3.keccak(text=text))


def sel(sig: str) -> str:
    return "0x" + _keccak(sig)[:4].hex()


def topic(sig: str) -> str:
    return "0x" + _keccak(sig).hex()


# ============================================================================================== RPC
HUB_LOOKUPS = ("getContractAddress(string)", "getAssetStorageAddress(string)")


def _hub_arg(name: str) -> str:
    """The ABI encoding of one string argument (the Hub's lookups take the contract's name)."""
    return (hex(32)[2:].rjust(64, "0") + hex(len(name))[2:].rjust(64, "0")
            + name.encode().hex().ljust(((len(name) + 31) // 32) * 64, "0"))


# R44 lane OT, laptop fix (Jake 2026-12-08: the block stopped at W1 on Base eth_getLogs): EACH ENDPOINT'S LOG RANGE IS
# LEARNED FROM ITS OWN ANSWER. Jake's run: Alchemy "HTTP 400 Bad Request" (its free plan caps the block range), publicnode
# 403, mainnet.base.org 429, tenderly "Block range too large: maximum 1000 blocks", nodies "maximum allowed is 50 blocks
# on your current plan", blastapi HTTP 400. A stated cap is taken as that endpoint's step; a bare 400 halves the step
# down to LOG_STEP_FLOOR (then the endpoint is passed over); a 403, a 429 or any other refusal moves to the next endpoint
# (the refusing one is asked last from then on). A range no endpoint serves raises: the read stores nothing for it —
# never a 0, never a carried value.
LOG_STEP_FLOOR = 10
_CAP_PATTERNS = (r"maximum(?: allowed)?(?: is)?[^0-9]{0,20}([0-9][0-9,]*) blocks?",
                 r"up to an? ([0-9][0-9,]*)[- ]block range",
                 r"block range[^0-9]{0,40}([0-9][0-9,]*)")


class RpcHTTPError(ConnectionError):
    """An endpoint's HTTP error with its status and the start of its body (where a provider states its limit). The URL
    is never in it (a keyed URL holds the key)."""

    def __init__(self, code: int, reason: str, body: str, headers=None):
        super().__init__(f"HTTP Error {code}: {reason} {body}".strip())
        self.code, self.headers = code, headers or {}


def log_range_verdict(message: str, span: int) -> tuple:
    """('cap', n) when the endpoint states its block-range limit; ('halve', n) for a bare HTTP 400 (half the span, not
    below LOG_STEP_FLOOR; ('next', None) once at the floor); ('next', None) for anything else (403, 429, timeouts)."""
    import re  # noqa: PLC0415
    t = str(message or "")
    low = t.lower()
    if re.search(r"\b(403|429)\b", low) or "too many requests" in low or "forbidden" in low:
        return "next", None
    for pat in _CAP_PATTERNS:
        m = re.search(pat, low)
        if m:
            n = int(m.group(1).replace(",", ""))
            if 0 < n < span:
                return "cap", n
            break
    if re.search(r"\b400\b", low) or "bad request" in low:
        n = max(LOG_STEP_FLOOR, span // 2)
        return ("halve", n) if n < span else ("next", None)
    return "next", None


class Rpc:
    """JSON-RPC over HTTPS with retries. `urls` are tried in order; no key is ever added or printed."""

    def __init__(self, urls, pace: float = 0.0, post=None):
        self.urls = [urls] if isinstance(urls, str) else list(urls)
        self.pace = pace
        self._post = post or self._http_post
        self._pre: list = []          # R40: (addresses, lo, hi, logs) read once by prefetch(), served by logs()
        self.log_cap: dict = {}       # R44: {url: the block range it stated or accepted} (learned per run)
        self._refused: set = set()    # R44: endpoints that refused a log range (403, 429, a 400 at the floor ...)

    @staticmethod
    def _http_post(url: str, body: dict):
        import urllib.error  # noqa: PLC0415
        req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                     headers={"content-type": "application/json", "User-Agent": UA})
        try:
            return json.load(urllib.request.urlopen(req, timeout=60))
        except urllib.error.HTTPError as e:
            try:
                txt = e.read(400).decode(errors="replace")
            except Exception:  # noqa: BLE001
                txt = ""
            txt = txt.split("/v2/")[0]                      # never a key: nothing after /v2/ of any URL in a body
            raise RpcHTTPError(e.code, str(e.reason), " ".join(txt.split())[:300], getattr(e, "headers", None)) from None

    def call(self, method: str, params: list):
        # R40 (Jake's 2026-12-02 run: "eth_getLogs: HTTP Error 429"): the error raised names EVERY endpoint's own last
        # answer (host only) — that 429 was the last fallback's (mainnet.base.org); publicnode had refused the range as
        # an archive request (403), tenderly's keyless cap is 1,000 blocks, Blast's 10. A round in which an endpoint
        # answered a rate limit waits as the repo's other readers do (fetch.base: AdaptivePacer.limited classifies it;
        # the server's Retry-After where it sends one, never past MAX_RETRY_WAIT_S), else the 1.5 s x round as before.
        from urllib.parse import urlsplit  # noqa: PLC0415

        from .base import MAX_RETRY_WAIT_S, AdaptivePacer, retry_after  # noqa: PLC0415
        errs: dict = {}
        for i in range(RETRIES):
            asked = 0.0
            for url in self.urls:
                try:
                    r = self._post(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
                    if "error" in r:
                        msg = str(r["error"])
                        if "revert" in msg.lower() or "execution" in msg.lower():
                            raise RuntimeError("reverted: " + msg[:120])
                        raise ConnectionError(msg[:120])
                    if r.get("result") is None and method == "eth_getBlockByNumber":
                        # R40: publicnode answers null for a block older than its ~31 days (pruned); the next endpoint
                        # (tenderly serves old headers) is asked instead of failing the window's first-day search
                        raise ConnectionError(f"block {params[0]} not served (null)")
                    if self.pace:
                        time.sleep(self.pace)
                    return r["result"]
                except RuntimeError:
                    raise
                except Exception as e:  # noqa: BLE001 — retried, then raised
                    errs[url] = e
                    if AdaptivePacer.limited(e):
                        asked = max(asked, retry_after((getattr(e, "headers", None) or {}).get("Retry-After")) or 0.0)
            time.sleep(min(max(1.5 * (i + 1), asked), MAX_RETRY_WAIT_S))
        raise ConnectionError(f"{method}: " + "; ".join(f"{urlsplit(u).netloc}: {str(e)[:110]}" for u, e in errs.items()))

    def head(self) -> int:
        return int(self.call("eth_blockNumber", []), 16)

    def ts(self, block: int) -> int:
        return int(self.call("eth_getBlockByNumber", [hex(block), False])["timestamp"], 16)

    def eth_call(self, to: str, sig: str, args=(), block=None) -> str:
        data = sel(sig)
        for a in args:
            data += (a.lower().replace("0x", "").rjust(64, "0") if isinstance(a, str) else hex(a)[2:].rjust(64, "0"))
        return self.call("eth_call", [{"to": to, "data": data}, hex(block) if block is not None else "latest"])

    def balance_of(self, token: str, holder: str, block=None) -> float:
        return int(self.eth_call(token, "balanceOf(address)", [holder], block), 16) / 1e18

    def prefetch(self, addresses: list, lo: int, hi: int, step: int) -> None:
        """R40: ONE eth_getLogs pass over [lo, hi] for several contracts at once (an address list, no topic filter);
        logs() then serves any of them inside that range from it. The same logs as one scan per contract, in a third of
        the calls: on Base a 30-day window is ~230 calls of 50,000 blocks, and three scans of it did not fit in 240 s."""
        self._pre.append(({a.lower() for a in addresses}, lo, hi, self._scan(list(addresses), [], lo, hi, step)))

    def logs(self, address: str, topics: list, lo: int, hi: int, step: int) -> list:
        for addrs, plo, phi, got in self._pre:
            if address.lower() in addrs and plo <= lo and hi <= phi:
                return [x for x in got if x["address"].lower() == address.lower()
                        and lo <= int(x["blockNumber"], 16) <= hi
                        and all(t is None or (len(x["topics"]) > k and x["topics"][k].lower() == t.lower())
                                for k, t in enumerate(topics))]
        return self._scan(address, topics, lo, hi, step)

    def _scan(self, address, topics: list, lo: int, hi: int, step: int) -> list:
        out, a = [], lo
        while a <= hi:
            got, b = self._logs_chunk(address, topics, a, min(a + step - 1, hi))
            out += got
            a = b + 1
        return out

    def _logs_chunk(self, address, topics: list, a: int, b: int) -> tuple:
        """(logs, the last block read) for [a, b] or its first part: the endpoints in order, each at the block range
        it accepts (log_range_verdict). Rounds with a pause as call() does; every endpoint refusing raises — nothing
        is read for the range, never an empty answer taken as no logs."""
        from urllib.parse import urlsplit  # noqa: PLC0415

        from .base import MAX_RETRY_WAIT_S  # noqa: PLC0415
        errs: dict = {}
        for i in range(RETRIES):
            # the widest endpoint first (an unlearned one counts as widest, so each is tried once); a refuser last
            order = sorted(self.urls, key=lambda u: (u in self._refused, -(self.log_cap.get(u) or float("inf"))))
            for url in order:
                while True:
                    cap = self.log_cap.get(url)
                    hi = b if cap is None else min(b, a + cap - 1)
                    try:
                        r = self._post(url, {"jsonrpc": "2.0", "id": 1, "method": "eth_getLogs",
                                             "params": [{"address": address, "topics": topics,
                                                         "fromBlock": hex(a), "toBlock": hex(hi)}]})
                        if "error" in r:
                            raise ConnectionError(str(r["error"])[:300])
                        if r.get("result") is None:
                            raise ConnectionError("no result")
                        if self.pace:
                            time.sleep(self.pace)
                        self._refused.discard(url)
                        return r["result"], hi
                    except Exception as e:  # noqa: BLE001 — classified, then the next step or endpoint
                        kind, n = log_range_verdict(str(e), hi - a + 1)
                        if kind in ("cap", "halve"):
                            self.log_cap[url] = n
                            continue
                        errs[url] = e
                        self._refused.add(url)                     # asked last from now on
                        break
            time.sleep(min(1.5 * (i + 1), MAX_RETRY_WAIT_S))
        raise ConnectionError(f"eth_getLogs {a}..{b}: " + "; ".join(
            f"{urlsplit(u).netloc}: {str(e)[:110]}" for u, e in errs.items()))

    def hub(self, hub: str, name: str) -> str:
        """The Hub's address for a contract name: getContractAddress, else getAssetStorageAddress (the storages)."""
        data = _hub_arg(name)
        for fn in HUB_LOOKUPS:
            try:
                r = self.call("eth_call", [{"to": hub, "data": sel(fn) + data}, "latest"])
                a = "0x" + r[-40:]
                if int(a, 16):
                    return a
            except RuntimeError:
                continue
        raise LookupError(f"Hub {hub[:10]}… has no {name}")


class Clock:
    """Block <-> UTC time for a chain whose block time changes (Base moved from 2 s to 0.2 s blocks in 2026): timestamps
    are read at anchor blocks every `every` blocks and interpolated between them (error well under a minute)."""

    def __init__(self, rpc: Rpc, lo: int, hi: int, every: int):
        self.rpc, self.anchors = rpc, {}
        for b in list(range(lo, hi, every)) + [hi]:
            self.anchors[b] = rpc.ts(b)
        self.keys = sorted(self.anchors)

    def at(self, block: int) -> int:
        ks = self.keys
        lo = max((k for k in ks if k <= block), default=ks[0])
        hi = min((k for k in ks if k >= block), default=ks[-1])
        if lo == hi:
            return self.anchors[lo]
        return int(self.anchors[lo] + (self.anchors[hi] - self.anchors[lo]) * (block - lo) / (hi - lo))

    def day(self, block: int) -> str:
        return datetime.fromtimestamp(self.at(block), tz=timezone.utc).strftime("%Y-%m-%d")

    def block_at(self, ts: int) -> int:
        """The first block at or after `ts` (UTC seconds): the anchors bracket it, then bisection on the real chain."""
        ks = self.keys
        lo = max((k for k in ks if self.anchors[k] < ts), default=ks[0])
        hi = min((k for k in ks if self.anchors[k] >= ts), default=ks[-1])
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if self.rpc.ts(mid) < ts:
                lo = mid
            else:
                hi = mid
        return hi


# ============================================================================================== price
def llama_prices(coin: str, start: str, end: str) -> dict:
    """{YYYY-MM-DD: usd} — DefiLlama's relay of CoinGecko's daily price (the 00:00 UTC stamp), as fetch.price_history."""
    t0 = int(datetime.strptime(start, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())
    days = (datetime.strptime(end, "%Y-%m-%d") - datetime.strptime(start, "%Y-%m-%d")).days + 1
    url = f"https://coins.llama.fi/chart/coingecko:{coin}?start={t0}&span={min(days, 499)}&period=1d&searchWidth=600"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    body = json.load(urllib.request.urlopen(req, timeout=60))
    out = {}
    for p in body["coins"][f"coingecko:{coin}"]["prices"]:
        if abs(p["timestamp"] % 86400) <= 600 or abs(p["timestamp"] % 86400 - 86400) <= 600:
            d = datetime.fromtimestamp(round(p["timestamp"] / 86400) * 86400, tz=timezone.utc).strftime("%Y-%m-%d")
            out[d] = float(p["price"])
    return out


# ============================================================================================== the reads
def spec_of(project: dict) -> dict | None:
    return project.get("origintrail_chain")


def resolve(spec: dict, rpcs: dict) -> dict:
    """{chain: {contract name: address}} through each chain's Hub — nothing is hard-coded but the Hub."""
    out = {}
    for ch, c in spec["chains"].items():
        out[ch] = {n: rpcs[ch].hub(c["hub"], n) for n in c["contracts"]}
    return out


TOKENS_ADDED = "TokensAddedToEpochRange(uint256,uint256,uint256,uint96,uint96)"   # shardId indexed; data = start, end, amount, rem


def pca_txs(spec: dict, rpcs: dict, addrs: dict, ch: str, lo: int, hi: int) -> set:
    """Transactions in which the chain's PublishingConviction contract logged anything (a settlement, a sweep, a
    PCA-covered publish): the TokensAddedToEpochRange events in them are a Publishing Conviction Account's committed
    TRAC reaching the staker pool, not a publisher paying at the time. Gnosis logs thousands of CostCovered events, so
    the scan uses the chain's smaller `pca_log_step`."""
    c = spec["chains"][ch]
    if not c.get("pca"):
        return set()
    step = c.get("pca_log_step", c["log_step"])
    return {x["transactionHash"] for x in rpcs[ch].logs(addrs[ch][c["pca"]], [], lo, hi, step)}


def fee_split(spec: dict, rpcs: dict, addrs: dict, ch: str, lo: int, hi: int, clock: Clock, pca=()) -> tuple:
    """({day: TRAC paid by publishers, on the day paid}, [(startEpoch, endEpoch, TRAC, tx)] of the PCA transactions)
    from one scan of EpochStorageV8 TokensAddedToEpochRange (shardId indexed; data = start, end, tokenAmount, rem)."""
    c = spec["chains"][ch]
    ev = rpcs[ch].logs(addrs[ch][c["fee_storage"]], [topic(TOKENS_ADDED)], lo, hi, c["log_step"])
    days: dict = {}
    ranges: list = []
    for x in ev:
        d = x["data"][2:]
        amount = int(d[128:192], 16) / 1e18                  # tokenAmount (third data word)
        if x["transactionHash"] in pca:
            ranges.append((int(d[0:64], 16), int(d[64:128], 16), amount, x["transactionHash"]))
            continue
        day = clock.day(int(x["blockNumber"], 16))
        days[day] = days.get(day, 0.0) + amount
    return days, ranges


def fee_events(spec: dict, rpcs: dict, addrs: dict, ch: str, lo: int, hi: int, clock: Clock, exclude=()) -> dict:
    """{day: TRAC credited to the staker reward pool by publishers} — fee_split's first part."""
    return fee_split(spec, rpcs, addrs, ch, lo, hi, clock, exclude)[0]


def chronos(spec: dict, rpcs: dict, addrs: dict, ch: str) -> tuple:
    """(startTime, epochLength) of the chain's Chronos: epoch e covers [start + (e-1)·L, start + e·L) (getCurrentEpoch
    = 23 on 2026-11-30 with start 2025-01-14 00:00 UTC and L = 30 days: the 1-based reading checks)."""
    c = addrs[ch][spec["chains"][ch]["chronos"]]
    return int(rpcs[ch].eth_call(c, "startTime()"), 16), int(rpcs[ch].eth_call(c, "epochLength()"), 16)


def pca_schedule(ranges: list, start: int, length: int) -> dict:
    """{day: TRAC} — each PCA credit spread as the protocol books it: evenly over the epochs of its range, and each
    epoch's share evenly over that epoch's days (an epoch is 30 whole UTC days from a midnight start). The whole term
    is returned, future days included; a caller keeps the days it may store."""
    out: dict = {}
    per_day = 86400
    for s, e, amount, _h in ranges:
        n = e - s + 1
        for ep in range(s, e + 1):
            t0 = start + (ep - 1) * length
            days = length // per_day
            for k in range(days):
                d = datetime.fromtimestamp(t0 + k * per_day, tz=timezone.utc).strftime("%Y-%m-%d")
                out[d] = out.get(d, 0.0) + amount / n / days
    return out


# R44 (Jake 2026-12-08, D12): THE SUBSCRIPTIONS ARE CUSTOMER REVENUE. Each Publishing Conviction Account commits TRAC for
# 12 billing windows of 30 days from its creation; the contract books the allowance per epoch pro rata to the second
# (the mint tx's per-epoch allowance events: 13 of them, a part epoch at each end, summing to the committed TRAC), and
# othub's "Network earnings" books committed / 360 a day. Recognised here the same way: committed / 360 a day, to the
# second from the account's creation, over 360 days. The account's creation is PublishingConviction's own event in
# the mint tx (topic below: indexed accountId and creator; data committed TRAC, discount bps, created epoch, expiry
# epoch) — read on the 15 recorded mint txs on 2026-12-08 (config OriginTrail.pca_r44). The event's name is not in the
# repo (no ABI is vendored); its topic hash is what the chain logged.
PCA_TERM_DAYS = 360                     # 12 billing windows x 30 days
PCA_ACCOUNT_TOPIC = "0xd6aeadcb80a88c7129bee080941cb3bb0c8cfd42b1b861db7fd8d146c561d2a1"
PCA_NODE_TOPIC = "0x20fb9c107845bf5d3b2f0581d8183b003a0794ed635238948588d9441047d839"     # (accountId, 0, identityId)


def pca_recognition(accounts, first: str, last: str) -> dict:
    """{YYYY-MM-DD: TRAC} — each account's committed TRAC recognised evenly over its term (committed / 360 a day), to
    the second from `created_ts`: the creation day and the term's last day carry their share of the day only. Days
    first..last (UTC) inclusive; a day no account covers is absent (nothing is recognised there), never 0-filled."""
    out: dict = {}
    term = PCA_TERM_DAYS * 86400
    d0 = pd.Timestamp(first).normalize()
    d1 = pd.Timestamp(last).normalize()
    for a in accounts:
        t0 = int(a["created_ts"])
        t1 = t0 + term
        rate = float(a["committed"]) / term
        s0 = pd.Timestamp(t0, unit="s").normalize()
        s1 = pd.Timestamp(t1, unit="s").normalize()
        for d in pd.date_range(max(d0, s0), min(d1, s1)):
            s = int(d.timestamp())
            sec = min(s + 86400, t1) - max(s, t0)
            if sec > 0:
                k = str(d.date())
                out[k] = out.get(k, 0.0) + rate * sec
    return out


def pca_accounts(spec: dict, rpcs: dict, addrs: dict, ch: str, lo: int, hi: int, clock: Clock) -> list:
    """[{chain, id, committed, created_ts, block, tx}] — the account-creation events among the PublishingConviction logs
    the PCA scan already reads (pca_txs: the same address, the same range; served from the prefetch where there is
    one). Used to name an account the config register (OriginTrail.pca_r44) does not hold yet."""
    c = spec["chains"][ch]
    if not c.get("pca"):
        return []
    step = c.get("pca_log_step", c["log_step"])
    pc = addrs[ch][c["pca"]]
    # R44 follow-up: the account's primary node is PublishingConviction's node event in the same mint tx (indexed
    # accountId, 0, identityId — read on the 15 mint txs); its name is ProfileStorage.getName(identityId)
    node = {x["transactionHash"]: int(x["topics"][3], 16) for x in rpcs[ch].logs(pc, [PCA_NODE_TOPIC], lo, hi, step)
            if len(x.get("topics") or ()) > 3}
    out = []
    for x in rpcs[ch].logs(pc, [PCA_ACCOUNT_TOPIC], lo, hi, step):
        b = int(x["blockNumber"], 16)
        out.append({"chain": ch, "id": int(x["topics"][1], 16), "committed": int(x["data"][2:66], 16) / 1e18,
                    "created_ts": clock.at(b), "block": b, "tx": x["transactionHash"],
                    "node_id": node.get(x["transactionHash"])})
    return out


def node_name(rpcs: dict, addrs: dict, ch: str, node_id) -> str | None:
    """ProfileStorage.getName(identityId) — the node name an operator set (a label, not proof of who paid); None when
    the chain has no ProfileStorage resolved or the call fails."""
    ps = (addrs.get(ch) or {}).get("ProfileStorage")
    if ps is None or node_id is None:
        return None
    try:
        r = rpcs[ch].eth_call(ps, "getName(uint72)", [int(node_id)])
        n = int(r[66:130], 16)
        return bytes.fromhex(r[130:130 + 2 * n]).decode(errors="replace")
    except Exception:  # noqa: BLE001 — a name is a label; its absence never costs the read
        return None


def operator_fees(rpcs: dict, addrs: dict, ch: str, node_id) -> list | None:
    """[(feePercentage, effectiveDate UTC seconds)] — ProfileStorage's whole operator-fee history of a node
    (getOperatorFeesLength + getOperatorFeeByIndex, the same contract getName is read from). None = not read, never
    an empty or 0 history."""
    ps = (addrs.get(ch) or {}).get("ProfileStorage")
    if ps is None or node_id is None:
        return None
    try:
        n = int(rpcs[ch].eth_call(ps, "getOperatorFeesLength(uint72)", [int(node_id)]), 16)
        out = []
        for i in range(n):
            r = rpcs[ch].eth_call(ps, "getOperatorFeeByIndex(uint72,uint256)", [int(node_id), i])
            out.append((int(r[2:66], 16), int(r[66:130], 16)))
        return out
    except Exception:  # noqa: BLE001 — unread, said by the caller
        return None


def fee_at(history, ts: int):
    """The operator fee (feePercentage) in force at `ts` from a fee history: the last entry whose effectiveDate is at
    or before ts. None when the history is unread or no entry is in force yet (unknown, never 0)."""
    if not history:
        return None
    got = [f for f, t in sorted(history, key=lambda x: x[1]) if t <= ts]
    return got[-1] if got else None


def new_account_line(a: dict) -> str:
    """R44 follow-up (Jake 2026-12-08, item 4): the ACTION NEEDED line for a conviction account the register lacks —
    in the run log as a WARN, so daily_summary.py lists it under ACTION NEEDED."""
    when = datetime.fromtimestamp(a["created_ts"], tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
    nm = a.get("node_name") or (f"node {a['node_id']}" if a.get("node_id") is not None else "node not read")
    return (f"ACTION NEEDED — NEW CONVICTION ACCOUNT: {nm}, {a['chain']} account #{a['id']}, {a['committed']:,.2f} TRAC "
            f"committed, created {when} UTC (tx {a['tx']}) — not in config OriginTrail.pca_r44, so not yet in "
            f"OriginTrail's fees / revenue: add it there (R44)")


def reward_events(spec: dict, rpcs: dict, addrs: dict, ch: str, lo: int, hi: int, clock: Clock) -> dict:
    """{day: TRAC that reached stakers} from StakingV10 RewardsClaimed(tokenId, amount)."""
    c = spec["chains"][ch]
    t = topic("RewardsClaimed(uint256,uint96)")
    days: dict = {}
    for x in rpcs[ch].logs(addrs[ch][c["staking"]], [t], lo, hi, c["log_step"]):
        day = clock.day(int(x["blockNumber"], 16))
        days[day] = days.get(day, 0.0) + int(x["data"], 16) / 1e18
    return days


def staked_at(spec: dict, rpcs: dict, addrs: dict, blocks: dict) -> dict:
    """{chain: {contract: TRAC}} at each chain's block (None = latest)."""
    out = {}
    for ch, c in spec["chains"].items():
        out[ch] = {n: rpcs[ch].balance_of(c["token"], addrs[ch][n], blocks.get(ch)) for n in c["stake_contracts"]}
    return out


STAKE_METRIC = "locked_tokens"
STAKE_PARTIAL_WHY = "[NeuroWeb V8 stake not read]"


def stake_legs(stk: dict) -> str:
    return "; ".join(f"{ch} {n} {v:,.2f}" for ch, c in stk.items() for n, v in c.items())


def stake_source(stk: dict, archive: bool = False) -> str:
    """locked_tokens' source text, formed HERE for the live read, the dumper and the archive backfill (R42) alike: the
    legs in the bracket, PARTIAL and its reason. One measuring point, origintrail_chain:balanceOf (the bracket and the
    markers are stripped by fetch.base._measuring_point); a reading at a past day's first block carries `archive`."""
    src = config.mark_source(f"{SOURCE}:balanceOf[{stake_legs(stk)}]", "PARTIAL") + STAKE_PARTIAL_WHY
    return config.mark_source(src, "archive") if archive else src


def treasury(spec: dict, rpcs: dict, addrs: dict) -> dict:
    out = {}
    for ch, c in spec["chains"].items():
        ps = addrs[ch][c["parameters"]]
        out[ch] = {"recipient": "0x" + rpcs[ch].eth_call(ps, "protocolTreasury()")[-40:],
                   "fee_bps": int(rpcs[ch].eth_call(ps, "protocolTreasuryFee()"), 16)}
    return out


def supply_model(spec: dict, rpcs: dict) -> dict:
    """The lock-and-mint check: each copy's totalSupply against the Ethereum escrow that backs it."""
    eth = rpcs["ethereum"]
    tok = spec["ethereum"]["token"]
    out = {"ethereum_total_supply": int(eth.eth_call(tok, "totalSupply()"), 16) / 1e18,
           "minting_finished": bool(int(eth.eth_call(tok, "mintingFinished()"), 16)), "copies": {}}
    for ch, c in spec["copies"].items():
        sup = int(rpcs[ch].eth_call(c["token"], "totalSupply()"), 16) / 1e18
        esc = eth.balance_of(tok, c["escrow"])
        out["copies"][ch] = {"supply": sup, "escrow": esc, "escrow_minus_supply": esc - sup, "escrow_is": c["escrow_is"]}
    return out


def settlement_schedule(spec: dict, rpcs: dict, addrs: dict, ch: str, c: dict, injected: bool = False) -> tuple:
    """({day: TRAC} or None, what was read) — the PCA schedule from the chain's declared settlement window
    (`pca_settlement_blocks`), read with refresh_flows' functions (pca_txs, fee_split, pca_schedule) on its own Rpc over
    archive_urls, each endpoint at the log range it accepts (Rpc._logs_chunk). The window gets its own Rpc so that an
    endpoint refusing these old blocks is not pushed last for the daily window's scans. None when the window is not
    declared, not read, or held no settlement (a read that found none is not taken as none)."""
    from urllib.parse import urlsplit  # noqa: PLC0415
    if not c.get("pca") or not c.get("pca_settlement_blocks"):
        return None, "no settlement window declared"
    lo, hi = c["pca_settlement_blocks"]
    try:
        win = dict(rpcs) if injected else {**rpcs, ch: Rpc(archive_urls(ch, c))}
        txs = pca_txs(spec, win, addrs, ch, lo, hi)
        ranges = fee_split(spec, win, addrs, ch, lo, hi, _NoDay, txs)[1]
    except Exception as e:  # noqa: BLE001 — that chain's part is unknown
        return None, f"blocks {lo:,}..{hi:,} NOT READ ({str(e)[:160]})"
    n = len({x[3] for x in ranges})
    if not n:
        return None, f"blocks {lo:,}..{hi:,} NOT READ (no settlement found in the declared window)"
    caps = ", ".join(f"{urlsplit(u).netloc} {k:,}" for u, k in win[ch].log_cap.items()) or "as asked"
    return (pca_schedule(ranges, *chronos(spec, rpcs, addrs, ch)),
            f"blocks {lo:,}..{hi:,}: {n} settlement tx(s), {sum(x[2] for x in ranges):,.2f} TRAC; log range used {caps}")


# ============================================================================================== the adapter
class OriginTrailChain:
    SOURCE = SOURCE
    TIER = TIER

    def __init__(self, rpcs=None, prices=None, window=None, **_ignored):
        self._rpcs, self._prices, self._window = rpcs, prices, window

    def _rpc_map(self, spec: dict) -> dict:
        if self._rpcs:
            return self._rpcs
        m = {"ethereum": Rpc(spec["ethereum"]["rpc"])}
        for ch, c in spec["chains"].items():
            m[ch] = Rpc(c["rpc"])
        for ch, c in spec["copies"].items():
            m.setdefault(ch, Rpc(c["rpc"]))
        return m

    def run(self, projects: list[dict], window_days, out):
        for p in projects:
            spec = spec_of(p)
            if spec:
                try:
                    self._project(p["name"], spec, int(self._window or min(window_days or 14, 30)), out)
                except Exception as e:  # noqa: BLE001 — said on the Run Log, never kills the run
                    out.fail(SOURCE, p["name"], f"OriginTrail chain read: NOTHING STORED — {str(e)[:300]}", TIER)

    def _project(self, name: str, spec: dict, window: int, out) -> None:
        rpcs = self._rpc_map(spec)
        addrs = resolve(spec, rpcs)
        day0 = today()
        # 1. THE STAKE: one read of four balances; stored only when every leg answered
        stk = staked_at(spec, rpcs, addrs, {})
        total = sum(v for c in stk.values() for v in c.values())
        legs = stake_legs(stk)
        out.add(point(name, STAKE_METRIC, total, stake_source(stk), TIER, day0), SOURCE, name,
                f"locked_tokens = {total:,.2f} TRAC ({legs}); NeuroWeb V8 stake not read", TIER)
        # 2. THE FEES AND THE STAKERS' REWARDS: both chains or nothing (a day with one chain missing is not a day read)
        try:
            self._flows(name, spec, rpcs, addrs, window, out)
        except Exception as e:  # noqa: BLE001 — the stake above is kept
            out.fail(SOURCE, name, f"OriginTrail fee / reward logs: NOT STORED — {str(e)[:300]}", TIER)
        # 3. THE FACTS BESIDE THEM, on the Run Log: the treasury recipient and the lock-and-mint check
        try:
            tr = treasury(spec, rpcs, addrs)
            sm = supply_model(spec, rpcs)
            out.skipped(SOURCE, name, "protocol treasury " + "; ".join(
                f"{ch}: {v['recipient']} fee {v['fee_bps']} bps" for ch, v in tr.items()) + " | supply " + json.dumps(sm), TIER)
        except Exception as e:  # noqa: BLE001
            out.skipped(SOURCE, name, f"treasury / supply check not read: {str(e)[:200]}", TIER)

    def _flows(self, name: str, spec: dict, rpcs: dict, addrs: dict, window: int, out) -> None:
        day0 = today()
        end = str((day0 - pd.Timedelta(days=1)).date())
        start = str((day0 - pd.Timedelta(days=window)).date())
        prices = self._prices if self._prices is not None else llama_prices(spec["coingecko_id"], start, end)
        rows = {"fees": {}, "rewards": {}, "pca": {}}
        first = None

        def one(ch, c):
            """(the chain's first day, {day: fees}, {day: PCA schedule} or None, {day: rewards}, new accounts, what the
            settlement window read) — one chain's reads."""
            r = rpcs[ch]
            head = r.head()
            lo = max(head - int(c["window_blocks"]), c.get("first_readable_block", 1))
            # R40: THE WINDOW STARTS AT THE FIRST BLOCK OF ITS FIRST DAY (00:00 UTC), found on the chain (Clock.block_at)
            # — window_blocks is only how far back to look. Was: head − window_blocks, which on Base's 0.2 s blocks was
            # ~4 days, its first day read from mid-day
            t0 = int(pd.Timestamp(start, tz="UTC").timestamp())
            if r.ts(lo) < t0:
                lo = Clock(r, lo, head, max(1, (head - lo) // 16)).block_at(t0)
            clock = Clock(r, lo, head, c["anchor_every"])
            # PCA transactions since the chain's first readable PCA block: left out of the fees, and scanned for new accounts
            p0 = min(lo, c.get("pca_from_block", lo))         # a settlement long before the window still pays into it
            if p0 == lo:
                # R40: every scan of this chain covers the window only (Base: config ROUND 40 — MISC drops its
                # pca_from_block) — one pass over the three contracts, on the window's clock
                r.prefetch([addrs[ch][n] for n in (c.get("pca"), c["fee_storage"], c["staking"]) if n], lo, head,
                           c["log_step"])
            txs = pca_txs(spec, rpcs, addrs, ch, p0, head)
            pclock = clock if p0 == lo else Clock(r, p0, head, c["anchor_every"] * 4)
            fees, _ranges = fee_split(spec, rpcs, addrs, ch, p0, head, pclock, txs)
            # R44: an account created in the scanned range that the register (config OriginTrail.pca_r44) lacks is
            # NAMED on the Run Log — its subscription is not in fees / revenue until it is added there
            try:
                known = {(a["chain"], a["id"]) for a in (config.PROJECT_BY_NAME[name].get("pca_r44") or {}).get(
                    "accounts", ())}
                unknown = [a for a in pca_accounts(spec, rpcs, addrs, ch, p0, head, pclock)
                           if (ch, a["id"]) not in known]
                for a in unknown:
                    a["node_name"] = node_name(rpcs, addrs, ch, a.get("node_id"))
            except Exception as e:  # noqa: BLE001 — the check never costs the read
                unknown = [{"error": str(e)[:120]}]
            # R44 OT5a (Jake 2026-12-09): THE SCHEDULE IS READ FROM THE DECLARED SETTLEMENT WINDOWS on every chain
            # (pca_settlement_blocks), as refresh_flows reads it; the scan above still names a new account. A window
            # not read leaves that chain's part unknown (None): never a 0, never a carried value.
            sched, how = settlement_schedule(spec, rpcs, addrs, ch, c, injected=bool(self._rpcs))
            return (clock.day(lo), fees, sched, reward_events(spec, rpcs, addrs, ch, lo, head, clock), unknown, how)

        # R40: THE CHAINS ARE READ SIDE BY SIDE (each has its own endpoints and clock): Base's 30-day window alone is
        # ~230 log calls and ~470 block-time reads; one chain after the other took 230-255 s of the tier's 240 s
        from concurrent.futures import ThreadPoolExecutor  # noqa: PLC0415
        with ThreadPoolExecutor(max_workers=len(spec["chains"])) as ex:
            futs = [ex.submit(one, ch, c) for ch, c in spec["chains"].items()]
            got = [f.result() for f in futs]           # a chain that failed raises here: both chains or nothing
        unread = []
        for (ch, _c), (day1, fees, pca, rewards, unknown, how) in zip(spec["chains"].items(), got):
            first = max(first or day1, day1)
            out.skipped(SOURCE, name, f"conviction settlement window, {ch}: {how}", TIER)
            if pca is None:
                unread.append(ch)
                pca = {}
            for a in unknown:
                if "error" in a:
                    out.skipped(SOURCE, name, f"conviction account check not read: {a['error']}", TIER)
                    continue
                out.warn(SOURCE, name, new_account_line(a), TIER)
            for key, part in (("fees", fees), ("pca", pca), ("rewards", rewards)):
                for d, v in part.items():
                    rows[key][d] = rows[key].get(d, 0.0) + v
        cal = pd.date_range(max(first, start), end)         # the days every chain's window covers
        pv = [(d, rows["pca"].get(str(d.date()), 0.0)) for d in cal]
        if pv and len(unread) < len(spec["chains"]):     # every window unread: nothing is known, nothing is stored
            # every window read: the source refresh_flows writes (both chains, not PARTIAL); else the chain read is
            # the day's part only, marked PARTIAL as the Gnosis-only rows were (Base: the same words as before)
            src = (f"{SOURCE}:{PCA_WHAT}[base,gnosis]" if not unread else
                   config.mark_source(f"{SOURCE}:{PCA_WHAT}", "PARTIAL") + "".join(
                       PCA_WINDOW_WHY if ch == "base" else f"[{ch} PCA settlement window not read]" for ch in unread))
            out.add(tidy(pv, name, "trac_pca_schedule_tokens", src, TIER), SOURCE, name,
                    f"trac_pca_schedule_tokens: {len(pv)} days to {end} (PCA commitments"
                    + (f"; NOT READ: {', '.join(unread)}" if unread else "; base and gnosis") + ")", TIER)
        for key, metric, what in (("fees", "trac_publish_fees_tokens", FEE_WHAT),
                                  ("rewards", "trac_staker_rewards_tokens", "StakingV10.RewardsClaimed")):
            vals = [(d, rows[key].get(str(d.date()), 0.0)) for d in cal]
            if not vals:
                continue
            out.add(tidy(vals, name, metric, f"{SOURCE}:{what}[base,gnosis]", TIER), SOURCE, name,
                    f"{metric}: {len(vals)} days to {end}", TIER)
            for um in (("fees_usd", "revenue_usd") if key == "fees" else ("trac_staker_rewards_usd",)):
                uv = [(d, v * prices[str(d.date())]) for d, v in vals if str(d.date()) in prices]
                if uv:
                    out.add(tidy(uv, name, um, f"{SOURCE}:{metric}*price[defillama_coins coingecko:{spec['coingecko_id']}]",
                                 TIER), SOURCE, name, f"{um}: {len(uv)} days", TIER)


# ============================================================================================== R42: the stake at past blocks
# ARCHIVE BACKFILL OF locked_tokens (Jake 2026-12-03, approved: "the same balance-at-block read the backfill already
# does for Aave, pointed at new contracts, not a new method"). archive_backfill.py calls stake_backfill: the live read
# above (TRAC.balanceOf of the V8 StakingStorage and the V10 ConvictionStakingStorage, Base + Gnosis) made at the FIRST
# BLOCK OF EACH PAST UTC DAY (fetch.archive.DayBlocks, the boundary every archive read uses), newest day first, with
# the live rows' source text + `archive`.
#   * ONE MEASURING POINT. The same four legs and the same text (stake_source): origintrail_chain:balanceOf.
#   * THE ADDRESS VALID THEN. Each storage contract is resolved through the chain's Hub AT THE DAY'S BLOCK (hub_at) —
#     never today's address read back in time.
#   * WHOLE OR NOT AT ALL, NEVER 0. A day is stored only when all four legs answered a 32-byte number through an
#     endpoint that passed the STATE CONTROL at that block (the token's totalSupply() there is a positive number). An
#     empty answer ("0x"), an error, a pruned block: the day keeps no row and is named.
#   * BEFORE A LEG EXISTED. Where the Hub at a day's block names no such contract (ConvictionStakingStorage before V10)
#     the four-leg sum does not exist yet: nothing is stored for that day or any earlier one — a narrower sum would be
#     another composition — and the series' start is recorded (fetch.archive.record_series_start), as the generic
#     backfill does for a contract with no code.
#   * NEVER AN OVERWRITE; refused where the stored neighbours were read from another measuring point.
# ENDPOINTS (archive_urls), per chain, in this order: <CHAIN>_RPC_URL from .env (Base: BASE_RPC_URL, else the Alchemy
# key's Base URL — fetch.chain.rpc_endpoints; Gnosis: GNOSIS_RPC_URL if one is set — Alchemy is not wired for Gnosis,
# fetch.chain.ALCHEMY_HOSTS), then the keyless public endpoints (config.DEFAULT_RPC, then this reader's own list). Each
# chain's day is read whole from ONE endpoint. Only hosts are ever printed.
class StateNotServed(ConnectionError):
    """The endpoint does not serve the chain's STATE at the block asked (pruned, refused, or answering nothing)."""


def _word(x, what: str) -> int:
    """A 32-byte eth_call answer as an integer. An empty or malformed answer ("0x", None — what a node without the
    state may give) is NOT a number: ConnectionError, so the day keeps no row. Never read as 0."""
    if not (isinstance(x, str) and x.startswith("0x") and len(x) == 66):
        raise ConnectionError(f"{what}: empty or malformed answer {str(x)[:24]!r} (not a number, never read as 0)")
    return int(x, 16)


def hub_at(rpc: Rpc, hub: str, name: str, block: int) -> str | None:
    """The address the Hub held for `name` AT `block` — or None where the Hub ANSWERED that it holds none: each lookup
    reverts ("execution reverted", the Hub's own error for an unknown name) or returns the zero address. Anything else
    (empty data, a timeout, an RPC error) raises ConnectionError: unknown, not absent."""
    data = _hub_arg(name)
    for fn in HUB_LOOKUPS:
        try:
            r = rpc.call("eth_call", [{"to": hub, "data": sel(fn) + data}, hex(block)])
        except RuntimeError as e:
            if "revert" not in str(e).lower().replace("reverted: ", "", 1):
                raise ConnectionError(f"Hub {fn} at block {block}: {str(e)[:100]}") from None
            continue
        if _word(r, f"Hub {fn} at block {block}"):
            return "0x" + r[-40:]
    return None


def stake_at_block(c: dict, rpc: Rpc, block: int) -> tuple:
    """One chain's staked TRAC at `block`, read whole through ONE endpoint: ({contract: TRAC}, "") with each storage
    contract at the address the Hub held at that block, or (None, why) where the Hub named no such contract there.
    StateNotServed: the endpoint failed the control (the token's totalSupply() at the block is not a positive number).
    ConnectionError: a leg did not answer a number."""
    try:
        supply = _word(rpc.eth_call(c["token"], "totalSupply()", block=block), "totalSupply()")
    except (ConnectionError, RuntimeError) as e:
        raise StateNotServed(str(e)[:160]) from None
    if supply <= 0:
        raise StateNotServed(f"the token's totalSupply() reads 0 at block {block}")
    out = {}
    for n in c["stake_contracts"]:
        a = hub_at(rpc, c["hub"], n, block)
        if a is None:
            return None, f"{n} is not in the Hub ({c['hub'][:10]}…) at block {block:,}"
        try:
            out[n] = _word(rpc.eth_call(c["token"], "balanceOf(address)", [a], block), f"balanceOf({n})") / 1e18
        except RuntimeError as e:
            raise ConnectionError(f"balanceOf({n}) at block {block}: {str(e)[:100]}") from None
    return out, ""


def stake_history(project: dict, have, first_day, last_day, endpoints: dict, block_of, deadline: float | None = None,
                  write=None, clock=time.monotonic) -> dict:
    """locked_tokens at the first block of each UTC day from `last_day` back to `first_day`, newest first (the rules
    above). `have`: the days already stored — never read again. `endpoints`: {chain: [(host, Rpc), ...]}, each Rpc ONE
    endpoint, in order of preference; one that fails the state control is dropped for the rest of the pass (older
    blocks are older still). `block_of(chain, day)`: the day's first block. `write(frame)`: called with each day's
    one-row frame as it lands; returns why it refused the row, else "".
    Returns {"rows", "why", "start": (the series' first day, why) | None, "unread": {day: why}, "served": {chain:
    [hosts]}, "dropped": {chain: {host: why}}}."""
    from .chain import redact_urls                         # noqa: PLC0415
    name, spec = project["name"], spec_of(project)
    first_day, day = pd.Timestamp(first_day).normalize(), pd.Timestamp(last_day).normalize()
    res = {"rows": [], "why": f"reached {first_day.date()}", "start": None, "unread": {},
           "served": {ch: [] for ch in spec["chains"]}, "dropped": {ch: {} for ch in spec["chains"]}}
    one_day = pd.Timedelta(days=1)
    while day >= first_day:
        key = str(day.date())
        if key in have:
            day -= one_day
            continue
        if deadline is not None and clock() > deadline:
            res["why"] = f"time budget spent at {key}; re-run to continue (stored days are skipped)"
            break
        stk, absent, bad, stop = {}, "", "", ""
        for ch, c in spec["chains"].items():
            try:
                blk = int(block_of(ch, day))
            except Exception as e:  # noqa: BLE001 — unknown, never 0: the day keeps no row
                bad = f"{ch}: the day's first block was not found ({str(redact_urls(e))[:140]})"
                break
            got, last = None, ""
            for host, rpc in endpoints[ch]:
                if host in res["dropped"][ch]:
                    continue
                try:
                    got = stake_at_block(c, rpc, blk)
                except StateNotServed as e:
                    res["dropped"][ch][host] = f"no state at block {blk:,} ({key}): {str(redact_urls(e))[:120]}"
                    continue
                except (ConnectionError, RuntimeError) as e:
                    last = f"{host}: {str(redact_urls(e))[:140]}"
                    continue
                if host not in res["served"][ch]:
                    res["served"][ch].append(host)
                break
            if got is None:
                if all(h in res["dropped"][ch] for h, _ in endpoints[ch]):
                    stop = (f"stopped at {key}: no endpoint serves {ch} state at block {blk:,} — "
                            + "; ".join(f"{h}: {w}" for h, w in res["dropped"][ch].items()))
                else:
                    bad = f"{ch} at block {blk:,}: {last or 'not read'}"
                break
            if got[0] is None:
                absent = f"{ch} {got[1]}"
                break
            stk[ch] = got[0]
        if stop:
            res["why"] = stop
            break
        if absent:
            begin = str((day + one_day).date())
            res["start"] = (begin, f"{absent} ({key}) — not deployed before {begin}")
            res["why"] = f"not available before {begin}"
            break
        if bad:
            res["unread"][key] = bad
        else:
            total = sum(v for c in stk.values() for v in c.values())
            frame = point(name, STAKE_METRIC, total, stake_source(stk, archive=True), TIER, day)
            refused = write(frame) if write is not None else ""
            if refused:
                res["why"] = f"REFUSED at {key}: {refused}"
                break
            res["rows"].append(frame.iloc[0])
        day -= one_day
    return res


def archive_urls(chain: str, c: dict) -> list:
    """The endpoints a chain's past blocks are asked of, most preferred first: fetch.chain.rpc_endpoints (the keyed
    <CHAIN>_RPC_URL / the Alchemy key's URL from .env, then config.DEFAULT_RPC), then this reader's own keyless list.
    RPC_<CHAIN> in the environment means exactly those and nothing else, as everywhere."""
    import os                                              # noqa: PLC0415

    from .chain import rpc_endpoints                       # noqa: PLC0415
    urls = rpc_endpoints(chain)
    if not os.environ.get(f"RPC_{chain.upper()}", "").strip():
        urls += list(c["rpc"])
    return list(dict.fromkeys(urls))


def _counted_post(url: str, body: dict):
    """Rpc's HTTP post with every Alchemy request counted towards the month and paced to its limit (alchemy_usage)."""
    from . import alchemy_usage                            # noqa: PLC0415
    alchemy_usage.record(url, body.get("method"))
    alchemy_usage.pace(url, body.get("method"))
    return Rpc._http_post(url, body)


class _Headers:
    """What fetch.archive.DayBlocks asks of a web3 — eth.get_block(n)["timestamp"] — answered by this reader's Rpc."""

    def __init__(self, rpc: Rpc):
        self.eth, self._rpc = self, rpc

    def get_block(self, n) -> dict:
        return {"timestamp": self._rpc.ts(int(n))}


def first_block_at(ts_of, target: int, hi: int, hi_ts: int) -> int:
    """The first block stamped at or after `target` (UTC seconds), searched DOWN from block `hi` (stamped hi_ts >=
    target: the next day's first block, or the head). Bracketed from the block time just below `hi`, then narrowed by
    interpolation with a bisection every third step — every step a header read, the answer exact. The same block
    fetch.archive.DayBlocks.at finds; it brackets from the block time at the HEAD, which on Base (2 s blocks until
    November 2026, 0.2 s since) starts ten times too far back and cost ~40 header reads a day on a keyless endpoint."""
    if hi_ts < target:
        raise ValueError(f"block {hi} is stamped before {target}: not an upper bound")
    lo, lo_ts, span = hi, hi_ts, 2_000
    while lo_ts >= target:
        if lo <= 1:
            return 1
        nxt = max(lo - span, 1)
        t = ts_of(nxt)
        per_block = max((lo_ts - t) / (lo - nxt), 1e-3)
        hi, hi_ts = (nxt, t) if t >= target else (hi, hi_ts)
        lo, lo_ts = nxt, t
        span = max(int((lo_ts - target) / per_block * 1.05) + 16, span * 2)
    n = 0
    while hi - lo > 1:
        n += 1
        guess = (lo + int((target - lo_ts) * (hi - lo) / (hi_ts - lo_ts)) if n % 3 and hi_ts > lo_ts
                 else (lo + hi) // 2)
        guess = min(max(guess, lo + 1), hi - 1)
        t = ts_of(guess)
        lo, lo_ts, hi, hi_ts = (guess, t, hi, hi_ts) if t < target else (lo, lo_ts, guess, t)
    return hi


def _day_ranges(days) -> str:
    """'2026-06-27..2026-12-01, 2026-12-03' — consecutive days folded, both ends in full (a window can cross a year)."""
    out, run = [], []
    for d in sorted({pd.Timestamp(x).normalize() for x in days}):
        if run and d - run[-1] == pd.Timedelta(days=1):
            run.append(d)
            continue
        if run:
            out.append(run)
        run = [d]
    if run:
        out.append(run)
    return ", ".join(str(r[0].date()) if len(r) == 1 else f"{r[0].date()}..{r[-1].date()}" for r in out)


def stake_backfill(store, project: dict, budget_s: float, run: bool = True, days: int | None = None,
                   endpoints: dict | None = None, block_of=None, clock=time.monotonic) -> list:
    """archive_backfill.py's OriginTrail pass: the lines to print. run=False is the PLAN (the store only, no network):
    how many days of the window hold a locked_tokens row and which are still to read. run=True reads them
    (stake_history) within `budget_s`, writing each day as it lands — only keys that hold nothing."""
    from . import archive as ar                            # noqa: PLC0415
    from .alchemy_usage import is_alchemy                  # noqa: PLC0415
    from .base import LONG_COLUMNS                         # noqa: PLC0415
    from .chain import redact_urls, rpc_host               # noqa: PLC0415
    name, spec = project["name"], spec_of(project)
    cfg = config.ORIGINTRAIL_STAKE_ARCHIVE
    days = int(days or cfg.get("days") or ar.ARCHIVE_DAYS)
    end = today()
    last, first = end - pd.Timedelta(days=1), end - pd.Timedelta(days=days)
    s0 = ar.series_starts().get((name, STAKE_METRIC))
    if s0:
        first = max(first, pd.Timestamp(s0["from"]))
    stored = pd.read_sql_query("SELECT date, source FROM metrics WHERE project=? AND metric=? ORDER BY date",
                               store.conn, params=(name, STAKE_METRIC))
    stored["date"] = pd.to_datetime(stored["date"]).dt.normalize()
    have = {str(d.date()) for d in stored["date"]}
    window = [str(d.date()) for d in pd.date_range(first, last)] if first <= last else []
    owed = [d for d in window if d not in have]
    label = f"OriginTrail staked TRAC {name}/{STAKE_METRIC}"
    lines = [f"{label}: {len(window) - len(owed)} of {len(window)} day(s) stored in {first.date()}..{last.date()}"
             + (f" (the series starts {s0['from']}: {s0.get('why', '')})" if s0 else "")
             + f"; {len(owed)} day(s) to read" + (f" ({_day_ranges(owed)})" if owed else "")
             + " — TRAC in StakingStorage + ConvictionStakingStorage on Base + Gnosis at each day's first block"]
    if not run or not owed:
        return lines

    def wait(u: str) -> float:                             # Alchemy is paced by its compute units (alchemy_usage)
        return 0.0 if is_alchemy(u) else float(cfg["keyless_wait_s"])
    urls = {ch: archive_urls(ch, c) for ch, c in spec["chains"].items()} if None in (endpoints, block_of) else {}
    if endpoints is None:
        endpoints = {ch: [(rpc_host(u), Rpc(u, pace=wait(u), post=_counted_post)) for u in urls[ch]] for ch in urls}
    clocks = {}
    if block_of is None:
        heads: dict = {}
        for ch in urls:                                    # a header is no state: any of the chain's endpoints
            headers = Rpc(urls[ch], pace=wait(urls[ch][0]), post=_counted_post)
            clocks[ch] = (ar.DayBlocks(_Headers(headers), ch), headers)

        def block_of(ch, day):
            # the archive's own cache of day boundaries (archive-blocks-<chain>.json: a day found by any archive read
            # costs no call); a day it does not hold is searched down from the next day's boundary (first_block_at)
            db, headers = clocks[ch]
            day = pd.Timestamp(day).normalize()
            key = str(day.date())
            if key not in db.known:
                hi = db.known.get(str((day + pd.Timedelta(days=1)).date()))
                if hi is None:
                    if ch not in heads:
                        heads[ch] = headers.head()
                    hi = heads[ch]
                db.known[key] = first_block_at(headers.ts, int(day.tz_localize("UTC").timestamp()), hi, headers.ts(hi))
            return db.known[key]

    def land(frame) -> str:
        nonlocal stored
        r = frame.iloc[0]
        when = pd.Timestamp(r["date"]).normalize()
        lo, hi = config.sanity_bounds(name, STAKE_METRIC, when)
        if (lo is not None and r["value"] < lo) or (hi is not None and r["value"] > hi):
            return f"{r['value']:,.4f} is outside the declared bound [{lo}, {hi}]"
        ok, why = ar.neighbours_agree(stored, when, r["source"])
        why = why if not ok else ar.breaks_handover_order(name, STAKE_METRIC, stored, when, r["source"])
        if why:
            return why
        ar._write_new(store, frame[LONG_COLUMNS])
        stored = pd.concat([stored, pd.DataFrame([{"date": when, "source": r["source"]}])]).sort_values("date")
        return ""

    t0 = clock()
    try:
        res = stake_history(project, have, first, last, endpoints, block_of, deadline=t0 + budget_s, write=land,
                            clock=clock)
    finally:
        for db, _h in clocks.values():
            db.save()
    got = [str(pd.Timestamp(r["date"]).date()) for r in res["rows"]]
    lines.append(f"{label}: {len(got)} row(s) written over {len(got)} day(s)"
                 + (f" ({_day_ranges(got)})" if got else "") + f" in {clock() - t0:.0f}s — {res['why']}")
    for ch in spec["chains"]:
        lines.append(f"{label}: {ch} served by {', '.join(res['served'][ch]) or 'no endpoint'}"
                     + "".join(f"; {h} dropped — {w}" for h, w in res["dropped"][ch].items()))
    if res["unread"]:
        k = sorted(res["unread"])
        lines.append(f"NOT WRITTEN {name}/{STAKE_METRIC}: {len(k)} day(s) ({_day_ranges(k)}) — "
                     f"{str(redact_urls(res['unread'][k[-1]]))[:240]} (never 0, never carried; re-run to retry)")
    if res["start"]:
        begin, why = res["start"]
        dec = config.ARCHIVE_SERIES_START.get((name, STAKE_METRIC)) or {}
        if dec.get("from") != begin:
            ar.record_series_start(name, STAKE_METRIC, begin, why)
        lines.append(f"COMPLETE FROM {begin}: {name}/{STAKE_METRIC} — {why} (a pre-deployment absence, not a failure; "
                     f"earlier days are not read, never a narrower sum)")
    return lines


# ============================================================================================== the dump
def _cg(path: str, tries: int = 6):
    """CoinGecko's keyless API (api.coingecko.com, no key, no login), with the long waits its rate limit needs."""
    url = "https://api.coingecko.com/api/v3/" + path
    for i in range(tries):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60))
        except Exception as e:  # noqa: BLE001
            log.info("coingecko %s: %s", path.split("?")[0], str(e)[:80])
            time.sleep(25 + 15 * i)
    return None


def _eth_block_at(rpc: Rpc, ts: int) -> int:
    """Ethereum: 12 s blocks — an estimate from the head, then exact reads to the first block at or after ts."""
    head = rpc.head()
    t_head = rpc.ts(head)
    b = max(1, head - int((t_head - ts) / 12))
    for _ in range(30):
        t = rpc.ts(b)
        if t < ts:
            b += max(1, int((ts - t) / 12))
        elif rpc.ts(b - 1) >= ts:
            b -= max(1, int((t - ts) / 12))
        else:
            return b
    return b


class _NoDay:
    """The clock of a PCA-only scan (R44): its non-PCA events are outside the fee window and are not booked."""

    @staticmethod
    def day(_block: int) -> str:
        return ""


def fee_and_pca(spec: dict, rpcs: dict, addrs: dict, bounds: dict, clocks: dict, pca_lo: dict | None = None) -> tuple:
    """({chain: {day: outside fees}}, {chain: {day: PCA schedule}}) over each chain's (lo, hi) block bounds. A PCA
    transaction's TokensAddedToEpochRange events are left out of the fees and booked on the protocol's epoch schedule
    instead (the 15 conviction accounts, ~1,000,000 TRAC each, settled 2026-07-09). R44: `pca_lo` {chain: block} reads
    the chain's PCA settlements from that earlier block too (Base's four settled at 48,382,944-48,383,288, before its
    fee window) — the same scan, PCA transactions only; the fees stay those of (lo, hi)."""
    fees, pca = {}, {}
    for ch in spec["chains"]:
        lo, hi = bounds[ch]
        plo = min(lo, (pca_lo or {}).get(ch, lo))
        txs = pca_txs(spec, rpcs, addrs, ch, plo, hi)
        fees[ch], ranges = fee_split(spec, rpcs, addrs, ch, lo, hi, clocks[ch], txs)
        if plo < lo:
            ranges += fee_split(spec, rpcs, addrs, ch, plo, lo - 1, _NoDay, txs)[1]
        pca[ch] = pca_schedule(ranges, *chronos(spec, rpcs, addrs, ch))
    return fees, pca


def flow_rows(spec: dict, fees: dict, rewards: dict, pca: dict, start_day: dict, prices: dict, day0: str,
              asof: str, pca_why: str | None = PCA_PARTIAL_WHY, pca_day0: str | None = None) -> list:
    """[(metric, day, value, source)] — the daily fee, PCA-schedule and reward rows of the dump, day0..asof (no day
    after the as-of is stored, the PCA schedule's later days included). R44: `pca_why` None = every chain's PCA
    settlements were read (refresh_flows with Base's pca_archive_from_block), so the schedule rows are not PARTIAL.
    R44 follow-up: `pca_day0` starts the schedule rows earlier than the fee rows (from the schedule's first day, so the
    holder line — the schedule less the operator fee — covers the days before the fee read starts)."""
    rows = []
    px_src = "price[defillama_coins coingecko:origintrail]"
    for key, metric, ev in (("fees", "trac_publish_fees_tokens", fees), ("pca", "trac_pca_schedule_tokens", pca),
                            ("rewards", "trac_staker_rewards_tokens", rewards)):
        what = {"fees": FEE_WHAT, "pca": PCA_WHAT, "rewards": "StakingV10.RewardsClaimed"}[key]
        for d in pd.date_range(min(day0, pca_day0) if key == "pca" and pca_day0 else day0, asof):
            ds = str(d.date())
            part = [ch for ch in ("gnosis", "base") if start_day[ch] > ds]
            if "gnosis" in part and not (key == "pca" and pca_day0):
                continue                                   # before V10's first event on Gnosis: nothing was read
            v = sum(ev.get(ch, {}).get(ds, 0.0) for ch in spec["chains"])
            src = f"{SOURCE}:{what}[base,gnosis]"
            if key == "pca" and pca_why:
                src = config.mark_source(src, "PARTIAL") + pca_why
            elif part:
                src = config.mark_source(src, "PARTIAL") + f"[base not read before {start_day['base']}]"
            rows.append((metric, ds, v, src))
            if ds in prices and key != "pca":
                if key == "fees":
                    rows.append(("fees_usd", ds, v * prices[ds], f"{SOURCE}:{metric}*{px_src}"))
                    rows.append(("revenue_usd", ds, v * prices[ds], f"{SOURCE}:{metric}*{px_src}"))
                else:
                    rows.append(("trac_staker_rewards_usd", ds, v * prices[ds], f"{SOURCE}:{metric}*{px_src}"))
    return rows


def refresh_flows(path: str) -> dict:
    """R36: rewrite ONLY the flow rows of an existing dump (fixtures/real_origintrail.json); every other row (rewards,
    supply, stake, market data, prices, and since R44 the direct fees) stays exactly as it was.
    R44 laptop fix (Jake 2026-12-08, after the block stopped at W1 on Base eth_getLogs): IT REWRITES THE PCA SCHEDULE
    ONLY, from the conviction settlements read in their declared block windows on both chains (config OriginTrail
    origintrail_chain.chains.<chain>.pca_settlement_blocks: Gnosis 47,105,800..47,106,000, Base 48,382,900..48,383,400
    — the 15 settle() transactions of 2026-07-09). Each chain is asked through archive_urls (the keyed endpoint first;
    only hosts are printed), each endpoint at the log range it accepts (Rpc._logs_chunk). The schedule rows run from
    the schedule's first day to the dump's as-of, both chains, not PARTIAL. A settlement outside the windows (a new
    account, a top-up) is not in them: the daily read names a new account as ACTION NEEDED.
    THE DIRECT FEES ARE NOT REWRITTEN. Base's 2026-09-07..11-01 would need ~2.4M blocks of logs: about 476,000 calls
    at the Alchemy free plan's 10-block range, no keyed route in reasonable time. Those days stay unread (labelled
    by the build); the dump's stored fee rows are kept as they are."""
    from pathlib import Path
    from urllib.parse import urlsplit  # noqa: PLC0415
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    asof = payload["meta"]["asof"]
    spec = config.PROJECT_BY_NAME["OriginTrail"]["origintrail_chain"]
    rpcs = {ch: Rpc(archive_urls(ch, c), post=_counted_post) for ch, c in spec["chains"].items()}
    for ch, r in rpcs.items():
        print(f"{ch}: endpoints " + ", ".join(urlsplit(u).netloc for u in r.urls))
    addrs = resolve(spec, rpcs)
    pca, read = {}, {}
    for ch, c in spec["chains"].items():
        lo, hi = c["pca_settlement_blocks"]
        txs = pca_txs(spec, rpcs, addrs, ch, lo, hi)
        ranges = fee_split(spec, rpcs, addrs, ch, lo, hi, _NoDay, txs)[1]
        pca[ch] = pca_schedule(ranges, *chronos(spec, rpcs, addrs, ch))
        read[ch] = (len({x[3] for x in ranges}), sum(x[2] for x in ranges))
        print(f"{ch}: blocks {lo:,}..{hi:,}: {read[ch][0]} settlement tx(s), {read[ch][1]:,.2f} TRAC scheduled; "
              f"log range used " + (", ".join(f"{urlsplit(u).netloc} {n:,}" for u, n in rpcs[ch].log_cap.items())
                                    or "as asked"))
    if any(n == 0 for n, _t in read.values()):
        raise SystemExit("STOP: a chain's settlement window held no settlement — nothing written (" +
                         ", ".join(f"{ch} {n}" for ch, (n, _t) in read.items()) + ")")
    first = min(d for part in pca.values() for d, v in part.items() if v)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    src = f"{SOURCE}:{PCA_WHAT}[base,gnosis]"
    new = {(str(d.date()), "trac_pca_schedule_tokens"): {
        "date": str(d.date()), "metric": "trac_pca_schedule_tokens",
        "value": float(sum(pca[ch].get(str(d.date()), 0.0) for ch in spec["chains"])), "source": src, "tier": TIER,
        "fetched_at": stamp} for d in pd.date_range(first, asof)}
    print(f"schedule rows {first}..{asof} ({len(new)} days); direct fee rows kept as stored")
    out = []
    for r in payload["metrics"]:
        k = (r["date"], r["metric"])
        if r["metric"] != "trac_pca_schedule_tokens":
            out.append(r)
        elif k in new:
            n = new.pop(k)
            out.append(r if (abs(n["value"] - r["value"]) <= 1e-9 * max(1.0, abs(r["value"]))
                             and n["source"] == r["source"]) else n)
        else:
            out.append(r)                                  # a stored row this read does not cover is kept, never dropped
    payload["metrics"] = out + sorted(new.values(), key=lambda r: r["date"])
    payload["meta"]["counts"]["metrics"] = len(payload["metrics"])
    payload["meta"]["r36_flows_refreshed_at"] = stamp
    Path(path).write_text(json.dumps(payload, indent=1, default=str), encoding="utf-8")
    return payload


def build_dump(asof: str, path: str, base_first_day: str = "2026-09-08") -> dict:
    """fixtures/real_origintrail.json from reads made NOW: every row is dated on or before `asof` (the 15 dumps' common
    as-of — a later row would move every frozen project's cells), read from the chain at that day's close, or from the
    event logs, or from DefiLlama's price relay. Values for the day of the read (today) go in meta.live, not in rows."""
    p = config.PROJECT_BY_NAME["OriginTrail"]
    spec = p["origintrail_chain"]
    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    rpcs = {"ethereum": Rpc(spec["ethereum"]["rpc"])}
    for ch, c in spec["chains"].items():
        rpcs[ch] = Rpc(c["rpc"])
    for ch, c in spec["copies"].items():
        rpcs.setdefault(ch, Rpc(c["rpc"]))
    addrs = resolve(spec, rpcs)
    end = int(datetime.strptime(asof, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()) + 86399
    rows: list = []

    def add(metric, day, value, source, tier=TIER):
        rows.append({"date": str(day), "metric": metric, "value": float(value), "source": source, "tier": tier,
                     "fetched_at": stamp})

    # ---- clocks, event windows
    clocks, bounds = {}, {}
    for ch, c in spec["chains"].items():
        r = rpcs[ch]
        head = r.head()
        first = c["first_readable_block"] if ch == "base" else 46_800_000
        clk = Clock(r, first, head, c["anchor_every"] * 2)
        clocks[ch] = clk
        bounds[ch] = (first, clk.block_at(end))
    # ---- fees and rewards
    import os
    from pathlib import Path
    cache = Path(os.environ.get("TOKEN_METRICS_OT_CACHE", "")) if os.environ.get("TOKEN_METRICS_OT_CACHE") else None
    if cache and cache.exists():                           # a re-run after a failed phase reuses the event reads
        c = json.loads(cache.read_text())
        fees, rewards, start_day, pca = c["fees"], c["rewards"], c["start_day"], c.get("pca", {})
    else:
        fees, pca = fee_and_pca(spec, rpcs, addrs, bounds, clocks)
        rewards = {ch: reward_events(spec, rpcs, addrs, ch, *bounds[ch], clocks[ch]) for ch in spec["chains"]}
        start_day = {ch: clocks[ch].day(bounds[ch][0]) for ch in spec["chains"]}
        if cache:
            cache.write_text(json.dumps({"fees": fees, "rewards": rewards, "start_day": start_day, "pca": pca}))
    prices = llama_prices(spec["coingecko_id"], "2025-10-14", asof)
    day0 = min(min(d) for d in list(fees.values()) + list(rewards.values()) if d)
    for r in flow_rows(spec, fees, rewards, pca, start_day, prices, day0, asof):
        add(*r)
    # ---- staked, at each day's close, only where every leg is readable
    for d in pd.date_range(base_first_day, asof):
        ds = str(d.date())
        t = int(datetime.strptime(ds, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()) + 86399
        try:
            blocks = {ch: clocks[ch].block_at(t) for ch in spec["chains"]}
            stk = staked_at(spec, rpcs, addrs, blocks)
        except ConnectionError as e:                       # a day any leg could not be read is not stored (a gap, never 0)
            log.info("locked_tokens %s not read: %s", ds, str(e)[:100])
            continue
        total = sum(v for c in stk.values() for v in c.values())
        add(STAKE_METRIC, ds, total, stake_source(stk))
    # ---- supply: the Ethereum token at each day's close (fixed: constant, but each day is its own read)
    eth = rpcs["ethereum"]
    tok = spec["ethereum"]["token"]
    for d in pd.date_range(pd.Timestamp(asof) - pd.Timedelta(days=29), asof):
        ds = str(d.date())
        t = int(datetime.strptime(ds, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()) + 86399
        b = _eth_block_at(eth, t)
        add("total_supply", ds, int(eth.eth_call(tok, "totalSupply()", block=b), 16) / 1e18, "chain:ethereum:token")
    add("max_supply", asof, int(eth.eth_call(tok, "TOTAL_NUM_TOKENS()"), 16) / 1e18,
        "chain:ethereum:TracToken.TOTAL_NUM_TOKENS()", 1)
    for ds, px in prices.items():
        if ds <= asof:
            add("price_usd", ds, px, "defillama_coins:coingecko:origintrail (CoinGecko's price, relayed)", 1)
    # ---- market data from CoinGecko where it answers
    chart = _cg("coins/origintrail/market_chart?vs_currency=usd&days=365&interval=daily")
    got_cg = False
    if chart:
        got_cg = True

        def day_of(t):
            return datetime.fromtimestamp(t / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
        mc = {day_of(t): v for t, v in chart["market_caps"]}
        vol = {day_of(t): v for t, v in chart["total_volumes"]}
        px = {day_of(t): v for t, v in chart["prices"]}
        for ds in sorted(mc):
            if ds <= asof and px.get(ds):
                add("market_cap_usd", ds, mc[ds], "coingecko", 1)
                add("circulating_supply_implied", ds, mc[ds] / px[ds], "coingecko:mcap/price", 1)
                # CoinGecko serves its reported circulating figure for today only; a past day's is its market cap
                # over its price, labelled as that
                add("circulating_supply", ds, mc[ds] / px[ds],
                    "coingecko:mcap/price (implied: the reported figure is not served for past days)", 1)
        for ds in sorted(vol):
            if ds <= asof:
                add("volume_usd", ds, vol[ds], "coingecko", 1)
    live = {"read_at": stamp}
    cur = _cg("coins/markets?vs_currency=usd&ids=origintrail")
    if cur:
        c0 = cur[0]
        live["coingecko"] = {k: c0.get(k) for k in ("circulating_supply", "total_supply", "max_supply",
                                                      "fully_diluted_valuation", "market_cap", "current_price",
                                                      "last_updated")}
    live["staked"] = staked_at(spec, rpcs, addrs, {})
    live["treasury"] = treasury(spec, rpcs, addrs)
    live["supply_model"] = supply_model(spec, rpcs)
    live["hub_addresses"] = addrs
    payload = {"meta": {"project": "OriginTrail", "asof": asof, "dumped_at": now.isoformat(), "git_commit": "",
                        "db": "none: built from public-chain reads by fetch/origintrail.py --dump",
                        "days": 400, "metrics_filter": [], "coingecko_market_chart": got_cg, "live": live,
                        "counts": {"metrics": len(rows), "review_queue": 0, "manual_overrides": 0, "run_log": 0,
                                   "gap_report": 0, "manual_references": 0}},
               "metrics": rows, "review_queue": [], "manual_overrides": [], "run_log": [], "gap_report": [],
               "manual_references": []}
    from pathlib import Path
    Path(path).write_text(json.dumps(payload, indent=1, default=str), encoding="utf-8")
    return payload


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    import argparse
    ap = argparse.ArgumentParser(description="OriginTrail (TRAC): write fixtures/real_origintrail.json from public-chain reads")
    ap.add_argument("--dump", metavar="PATH", default="fixtures/real_origintrail.json")
    ap.add_argument("--asof", default="2026-10-13", help="the 15 dumps' common as-of date")
    ap.add_argument("--refresh-flows", action="store_true",
                    help="R36: rewrite only the fee / PCA-schedule rows of the existing dump at --dump")
    a = ap.parse_args()
    if a.refresh_flows:
        # R44: the keyed endpoint (archive_urls) needs .env loaded, as token_metrics.py and trac_base_pca_trace.py do
        from pathlib import Path as _P
        from dotenv import load_dotenv
        load_dotenv(_P(__file__).resolve().parent.parent / ".env")
        out = refresh_flows(a.dump)
        print(a.dump, out["meta"]["counts"])
        raise SystemExit(0)
    out = build_dump(a.asof, a.dump)
    print(a.dump, out["meta"]["counts"])
