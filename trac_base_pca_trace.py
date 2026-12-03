"""trac_base_pca_trace.py — WHO FUNDED ORIGINTRAIL'S FOUR BASE PUBLISHING CONVICTION ACCOUNTS (R38, Jake 2026-12-01).

    python trac_base_pca_trace.py                    # Alchemy Base (ALCHEMY_API_KEY from .env), the default
    python trac_base_pca_trace.py --keyless          # no key: base.gateway.tenderly.co, eth_getLogs in 1,000-block windows
    python trac_base_pca_trace.py --hops 3           # how far back each funder is followed (default 3)

Standalone and READ-ONLY: it writes nothing and never opens the store. With a key it reads ALCHEMY_API_KEY from .env
(or the environment) through fetch.chain.alchemy_url("base") — the repo's one Alchemy loader — and uses
alchemy_getAssetTransfers (no block-range cap); without one (--keyless) it uses the public Base endpoint already in
config (OriginTrail.origintrail_chain) in 1,000-block log windows (slower: ~4,400 calls for the default range). The key
is never printed: every message has it replaced by <key>, and anything after /v2/ in a URL is cut. User-Agent
token-metrics-check/1.0.

WHAT IT DOES, per Base PCA (DKGPublishingConvictionNFT 0xe07f3eed…ce24 on Base, ids 1-4, resolved through the Base Hub):
  1. The MINTER (the Transfer from 0x0 of the NFT id: mint tx, block, UTC time) and the OWNER NOW (ownerOf).
  2. The minter's TRAC inflows and outflows on Base from --from-block to the mint block, its balance the block before the
     mint (the 1,000,000 committed) and a reconciliation (inflows - outflows + opening balance = balance before mint).
  3. Each funder, followed back --hops levels: its own TRAC inflows before it paid the minter (largest first). An
     inflow from 0x0 is a bridge mint: the L2StandardBridge DepositFinalized log of the same tx names the Ethereum
     sender. A transfer from the Base V8 StakingStorage (resolved through the Hub) is a V8 withdrawal (transferStake).
  4. A CLASSIFICATION SUGGESTION per PCA under docs/r37_origintrail_pca.md section 5:
       (iii) issuer-funded   TRAC from the Trace Labs treasury chain: 0x23f07327…48a2, MultiSigWallet 0x5624de5c…9283,
                             0x801e8f44…c100, MultiSigWallet 0x38681473…bbd4 (or an Ethereum bridge sender among them)
       (ii)  related-party   TRAC that 0x599c59081d…3ee1 withdrew from the V8 StakingStorage (the V8 Base publishing
                             allocation, as Gnosis source A) and the same publisher's own TRAC (wallets funded by it)
       (i)   migrated        a bridge-in or V8 allocation not routed through a Trace Labs wallet (publisher unnamed)
       pending               anything the hops did not reach a rule for — printed as PENDING, never as a class
     The suggestion is a suggestion: config OriginTrail.pca_r38 holds the wired split.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
UA = "token-metrics-check/1.0"
KEYLESS_URL = "https://base.gateway.tenderly.co"
HUB = "0x99Aa571fD5e681c2D27ee08A7b7989DB02541d13"
NFT_NAME = "DKGPublishingConvictionNFT"
TRAC = "0xa81a52b4dda010896cdd386c7fbdc5cdc835ba23"
L2_BRIDGE = "0x4200000000000000000000000000000000000010"
ZERO = "0x" + "0" * 40
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
FROM_BLOCK = 44_100_000          # Base, 2026-04-01 (the V10 migration plan's snapshot was 2026-04-09)
TREASURY = {  # docs/r37_origintrail_pca.md section 3 D — the Trace Labs treasury chain
    "0x23f07327ed7fe426daa85beee7f3dc8f770e48a2": "0x23f0 (owner of MultiSigWallet 0x5624; Gnosis top-ups)",
    "0x5624de5ccde31a5de34eba0eddca961eb7509283": "MultiSigWallet 0x5624 (2-of-4)",
    "0x801e8f44f01ee5cf0318593715391a465cedc100": "0x801e (owner of MultiSigWallet 0x3868)",
    "0x386814732655e06ceabdb1aa6014bac9cf5ebbd4": "MultiSigWallet 0x3868 (7-of-12)",
}
HUB_SIGNER = "0x599c59081d9b673bbddafbc933b669aa84ea3ee1"     # Hub-owner multisig signer; Gnosis source A
RELATED = {HUB_SIGNER: "0x599c (Hub-owner multisig signer)",
           "0x83256b5188c52214a4892433fe324d69b7a3a37b": "0x83256b51 (passed 0x599c's V8 allocation on, Gnosis A)",
           "0x02cc95b317ffff75878a8508885ae4842c6d2694": "0x02cc (signer of MultiSigWallet 0x3868)"}
SNOWBRIDGE = "0xd803472c47a87d7b63e888de53f03b4191b846a8"


def _keccak_topic(sig: str) -> str:
    from web3 import Web3
    return "0x" + bytes(Web3.keccak(text=sig)).hex()


def _sel(sig: str) -> str:
    return _keccak_topic(sig)[:10]


class Base:
    def __init__(self, url: str, keyed: bool, key: str = ""):
        self.url, self.keyed, self.key = url, keyed, key

    def mask(self, text) -> str:
        t = str(text)
        if self.key:
            t = t.replace(self.key, "<key>")
        return re.sub(r"/v2/\S*", "/v2/…", t)

    def call(self, method: str, params: list):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
        last = None
        for i in range(8):
            req = urllib.request.Request(self.url, data=body, headers={"content-type": "application/json",
                                                                         "User-Agent": UA})
            try:
                r = json.load(urllib.request.urlopen(req, timeout=60))
                if "error" in r:
                    raise RuntimeError(str(r["error"])[:200])
                return r["result"]
            except Exception as e:  # noqa: BLE001 — retried, then raised (masked)
                last = e
                if "revert" in str(e).lower():
                    break
                time.sleep((5.0 if "429" in str(e) else 1.5) * (i + 1))     # 429: the provider's rate limit
        raise RuntimeError(self.mask(f"{method}: {last}"))

    # ---- reads
    def head(self) -> int:
        return int(self.call("eth_blockNumber", []), 16)

    def ts(self, block: int) -> int:
        return int(self.call("eth_getBlockByNumber", [hex(block), False])["timestamp"], 16)

    def eth_call(self, to: str, data: str, block="latest") -> str:
        return self.call("eth_call", [{"to": to, "data": data}, block if isinstance(block, str) else hex(block)])

    def hub(self, name: str) -> str:
        data = (hex(32)[2:].rjust(64, "0") + hex(len(name))[2:].rjust(64, "0")
                + name.encode().hex().ljust(((len(name) + 31) // 32) * 64, "0"))
        for fn in ("getContractAddress(string)", "getAssetStorageAddress(string)"):
            try:
                a = "0x" + self.eth_call(HUB, _sel(fn) + data)[-40:]
                if int(a, 16):
                    return a.lower()
            except RuntimeError as e:
                if "revert" not in str(e).lower():
                    raise                                   # a transport error (429, 5xx) is not "no such contract"
                continue
        raise LookupError(f"Base Hub has no {name}")

    def balance(self, who: str, block) -> float:
        r = self.eth_call(TRAC, _sel("balanceOf(address)") + who[2:].rjust(64, "0"), block)
        return int(r, 16) / 1e18 if r not in ("0x", "") else 0.0          # before the token's deploy: nothing

    def logs(self, address, topics, lo: int, hi: int) -> list:
        """eth_getLogs in fixed windows (1,000 blocks keyless; 2,000 keyed), 4 in flight keyless, 8 keyed."""
        from concurrent.futures import ThreadPoolExecutor
        step = 1000 if not self.keyed else 2000

        def one(a):
            q = {"topics": topics, "fromBlock": hex(a), "toBlock": hex(min(a + step - 1, hi))}
            if address:
                q["address"] = address
            return self.call("eth_getLogs", [q])
        out = []
        with ThreadPoolExecutor(4 if not self.keyed else 8) as ex:
            for part in ex.map(one, range(lo, hi + 1, step)):
                out += part
        return out

    def first_funded(self, who: str, lo: int, hi: int) -> int:
        """The first block in lo..hi at which `who` holds TRAC (archive balanceOf, bisection)."""
        while hi - lo > 1:
            m = (lo + hi) // 2
            if self.balance(who, m) >= 1.0:
                hi = m
            else:
                lo = m
        return hi

    def transfers(self, who: str, direction: str, lo: int, hi: int) -> list:
        """[(block, tx, from, to, TRAC)] of TRAC into (direction 'in') or out of ('out') `who`, lo..hi."""
        who = who.lower()
        if self.keyed:
            out, page = [], None
            while True:
                p = {"fromBlock": hex(lo), "toBlock": hex(hi), "contractAddresses": [TRAC], "category": ["erc20"],
                     "withMetadata": False, "excludeZeroValue": True, "maxCount": "0x3e8"}
                p["toAddress" if direction == "in" else "fromAddress"] = who
                if page:
                    p["pageKey"] = page
                r = self.call("alchemy_getAssetTransfers", [p])
                for t in r.get("transfers", []):
                    raw = int(t["rawContract"]["value"], 16)
                    out.append((int(t["blockNum"], 16), t["hash"], (t["from"] or ZERO).lower(),
                                (t["to"] or ZERO).lower(), raw / 1e18))
                page = r.get("pageKey")
                if not page:
                    return sorted(out)
        pad = "0x" + who[2:].rjust(64, "0")
        topics = [TRANSFER, None, pad] if direction == "in" else [TRANSFER, pad]
        return sorted((int(x["blockNumber"], 16), x["transactionHash"], "0x" + x["topics"][1][-40:],
                       "0x" + x["topics"][2][-40:], int(x["data"], 16) / 1e18)
                      for x in self.logs(TRAC, topics, lo, hi))

    def bridge_sender(self, tx: str) -> str:
        """The Ethereum sender of a Base bridge mint: the L2StandardBridge DepositFinalized log in the same tx."""
        rc = self.call("eth_getTransactionReceipt", [tx])
        t0 = _keccak_topic("DepositFinalized(address,address,address,address,uint256,bytes)")
        for lg in rc.get("logs", []):
            if lg["address"].lower() == L2_BRIDGE and lg["topics"] and lg["topics"][0] == t0:
                return "0x" + lg["topics"][3][-40:]
        return ""

    def is_contract(self, who: str) -> str:
        try:
            return "contract" if self.call("eth_getCode", [who, "latest"]) not in ("0x", "0x0") else "EOA"
        except RuntimeError:
            return "unknown"


def utc(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


OP_WALLETS: dict = {}       # {address: nonce} — EOAs with a V8-publishing-scale nonce (>= 1,000), filled in main()


def rule(src: str, upstream: dict, v8_storage: str, _seen: frozenset = frozenset()) -> tuple[str, str]:
    """(class, why) for TRAC that arrived from `src`; `upstream` is {address: [(from, TRAC)]} of the hops read."""
    src = src.lower()
    if src in _seen:                                        # a funding loop: no rule reached
        return "pending", f"{src}: funding loop"
    if src in OP_WALLETS:
        return "ii", (f"{src}: operational wallet, nonce {OP_WALLETS[src]:,} — the publisher's own TRAC (Gnosis source B); "
                      f"confirm it pays the V8 StakingStorage")
    if src in TREASURY:
        return "iii", TREASURY[src]
    if src == v8_storage:
        return "ii", "Base V8 StakingStorage withdrawal (V8 allocation)"
    if src == HUB_SIGNER or src in RELATED:
        ups = upstream.get(src, [])
        if any(u == v8_storage for u, _ in ups):
            return "ii", f"{RELATED.get(src, src)}: out of a V8 StakingStorage withdrawal (V8 Base allocation)"
        if any(u in TREASURY for u, _ in ups):
            return "iii", f"{RELATED.get(src, src)}: out of the treasury chain"
        return "ii", f"{RELATED.get(src, src)}: related-party, its own source not reached"
    if src.startswith("bridge:"):
        l1 = src.split(":", 1)[1]
        if l1 in TREASURY:
            return "iii", f"bridged in by {TREASURY[l1]}"
        if l1 == SNOWBRIDGE:
            return "i", "bridged in from the Snowbridge Agent (NeuroWeb)"
        return "pending", f"bridged in from Ethereum {l1 or '(sender not read)'}"
    ups = upstream.get(src, [])
    if ups:
        cls = {rule(u, upstream, v8_storage, _seen | {src})[0] for u, _ in ups}
        if len(cls) == 1:
            c = cls.pop()
            return c, f"via {src} (all its traced inflows {c})"
    return "pending", f"{src}: source not reached"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):      # R40: utf-8 on Windows PowerShell 5.1 (cp1252 crashed on '\u2212')
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keyless", action="store_true", help=f"use {KEYLESS_URL} (no key) instead of Alchemy")
    ap.add_argument("--hops", type=int, default=3)
    ap.add_argument("--from-block", type=int, default=FROM_BLOCK)
    ap.add_argument("--pca", type=int, nargs="*", help="only these Base PCA ids (default: all)")
    ap.add_argument("--rpc-url", help="any Base JSON-RPC URL that serves alchemy_getAssetTransfers (smoke tests: the "
                                      "public Alchemy demo URL); masked after /v2/ when printed")
    a = ap.parse_args()

    if a.rpc_url:
        rpc = Base(a.rpc_url, keyed=True, key=a.rpc_url.split("/v2/", 1)[-1] if "/v2/" in a.rpc_url else "")
    elif a.keyless:
        rpc = Base(KEYLESS_URL, keyed=False)
    else:
        try:
            from dotenv import load_dotenv
            load_dotenv(ROOT / ".env")
        except ImportError:
            pass
        from fetch.chain import (
            alchemy_api_key,
            alchemy_url,
        )
        url = alchemy_url("base")
        if not url:
            print("ALCHEMY_API_KEY is not set (or not valid) in .env — run with --keyless, or add the key. "
                  "The value is never printed.")
            return 2
        rpc = Base(url, keyed=True, key=alchemy_api_key())
    print(f"Base endpoint: {rpc.mask(rpc.url)}  (UA {UA})")
    nft, v8 = rpc.hub(NFT_NAME), rpc.hub("StakingStorage")
    print(f"{NFT_NAME} {nft}; V8 StakingStorage {v8}; TRAC {TRAC}")
    n = int(rpc.eth_call(nft, _sel("totalSupply()")), 16)
    head = rpc.head()
    mints = {}                                  # {NFT id: (mint block, mint tx, minter)}
    if not rpc.keyed:                           # the mints were 2026-06-23..27: blocks 47.4M-48.5M hold them
        for lg in rpc.logs(nft, [TRANSFER, "0x" + "0" * 64], max(a.from_block, 47_400_000), min(head, 48_500_000)):
            mints[int(lg["topics"][3], 16)] = (int(lg["blockNumber"], 16), lg["transactionHash"],
                                               "0x" + lg["topics"][2][-40:])
    else:
        p = {"fromBlock": hex(a.from_block), "toBlock": "latest", "contractAddresses": [nft], "category": ["erc721"],
             "fromAddress": ZERO, "withMetadata": False}
        for t in rpc.call("alchemy_getAssetTransfers", [p]).get("transfers", []):
            tid = int(t.get("erc721TokenId") or t.get("tokenId") or "0x0", 16)
            mints[tid] = (int(t["blockNum"], 16), t["hash"], t["to"].lower())
    print(f"Base PCAs: totalSupply {n}; mints found {sorted(mints)}")
    totals = defaultdict(float)
    hop_cache: dict = {}
    last_mint = max((m[0] for m in mints.values()), default=a.from_block)
    for pid in range(1, n + 1):
        if a.pca and pid not in a.pca:
            continue
        if pid not in mints:
            print(f"\nBase PCA #{pid}: mint not found from block {a.from_block} — PENDING (raise --from-block range)")
            totals["pending"] += 1_000_000
            continue
        blk, tx, minter = mints[pid]
        owner = "0x" + rpc.eth_call(nft, _sel("ownerOf(uint256)") + hex(pid)[2:].rjust(64, "0"))[-40:]
        before = rpc.balance(minter, blk - 1)
        opening = rpc.balance(minter, a.from_block)
        print(f"\nBase PCA #{pid}: minter {minter} ({rpc.is_contract(minter)}), mint tx {tx} block {blk} "
              f"({utc(rpc.ts(blk))}); owner now {owner}")
        ins = rpc.transfers(minter, "in", a.from_block, blk - 1)
        outs = rpc.transfers(minter, "out", a.from_block, blk - 1)
        print(f"  TRAC balance at block {a.from_block}: {opening:,.2f}; the block before the mint: {before:,.2f}")
        print(f"  reconciliation: opening {opening:,.2f} + in {sum(x[4] for x in ins):,.2f} - out "
              f"{sum(x[4] for x in outs):,.2f} = {opening + sum(x[4] for x in ins) - sum(x[4] for x in outs):,.2f}")
        upstream, frontier, seen = {}, [], set()
        srcs = defaultdict(float)
        for f in {x[2] for x in ins if x[2] != ZERO}:
            try:
                nonce = int(rpc.call("eth_getTransactionCount", [f, "latest"]), 16)
            except RuntimeError:
                nonce = 0
            if nonce >= 1000 and rpc.is_contract(f) == "EOA":
                OP_WALLETS[f] = nonce
        for b, h, f, _t, v in ins:
            key = f
            if f == ZERO:
                key = "bridge:" + rpc.bridge_sender(h).lower()
            srcs[key] += v
            print(f"  IN  {v:>16,.2f} from {key}  block {b} tx {h}")
            if f != ZERO and f not in OP_WALLETS:
                frontier.append((f, b))
        for b, h, _f, t, v in outs:
            print(f"  OUT {v:>16,.2f} to   {t}  block {b} tx {h}")
        for hop in range(a.hops):
            nxt = []
            for who, b in frontier:
                if who in seen or who in TREASURY:
                    continue
                seen.add(who)
                if who not in hop_cache:                    # one scan per address for all four PCAs
                    hop_cache[who] = rpc.transfers(who, "in", max(a.from_block - 2_000_000, 1), last_mint)
                ups = [x for x in hop_cache[who] if x[0] <= b]
                agg = defaultdict(float)
                for _b, h, f, _t, v in ups:
                    agg["bridge:" + rpc.bridge_sender(h).lower() if f == ZERO else f] += v
                upstream[who] = sorted(agg.items(), key=lambda kv: -kv[1])
                for f in agg:                               # an upstream operational wallet is the publisher's own too
                    if f.startswith("bridge:") or f in OP_WALLETS or f in TREASURY or f in RELATED:
                        continue
                    try:
                        nonce = int(rpc.call("eth_getTransactionCount", [f, "latest"]), 16)
                    except RuntimeError:
                        nonce = 0
                    if nonce >= 1000 and rpc.is_contract(f) == "EOA":
                        OP_WALLETS[f] = nonce
                print(f"  hop {hop + 1}: {who} ({rpc.is_contract(who)}) TRAC in before block {b}: " +
                      "; ".join(f"{k} {v:,.2f}" for k, v in upstream[who][:6]))
                nxt += [(f, b) for f, _v in upstream[who] if not f.startswith("bridge:")]
            frontier = nxt
        # the opening balance is a source of its own (held before --from-block): the first funding is found by bisection
        if opening > 0.5:
            fb = rpc.first_funded(minter, 1, a.from_block)
            first = [x for x in rpc.transfers(minter, "in", fb, fb)]
            for _b, h, f, _t, v in first:
                print(f"  OPENING: first TRAC at block {fb} ({utc(rpc.ts(fb))}): {v:,.2f} from {f} tx {h}")
            src0 = first[0][2] if first else ""
            srcs[f"opening:{src0}"] += opening
            if src0 and src0 not in upstream:
                upstream[src0] = []
        out_total = sum(x[4] for x in outs)
        by_cls = defaultdict(float)
        for s, v in sorted(srcs.items(), key=lambda kv: -kv[1]):
            if s.startswith("opening:"):
                o = s.split(":", 1)[1]
                c, why = (("ii", f"opening balance, first funded by {RELATED[o]}: the publisher's own TRAC (Gnosis B)")
                          if o in RELATED else ("pending", f"opening balance, first funded by {o or '(not read)'}"))
            else:
                c, why = rule(s, upstream, v8)
            by_cls[c] += v
            print(f"  SOURCE {v:>16,.2f}  -> {c:<7} {why}")
        gross = sum(by_cls.values())
        if out_total and gross > 0:                 # TRAC is fungible: what left the minter leaves every class pro rata
            print(f"  outflows {out_total:,.2f} taken out of every class pro rata (gross {gross:,.2f} -> "
                  f"{gross - out_total:,.2f} = the balance before the mint)")
            by_cls = defaultdict(float, {k: v * (gross - out_total) / gross for k, v in by_cls.items()})
        print(f"  SUGGESTION #{pid}: " + ", ".join(f"({k}) {v:,.2f}" for k, v in sorted(by_cls.items())))
        for k, v in by_cls.items():
            totals[k] += v
    print("\nALL BASE PCAs (net of outflows): " + ", ".join(f"({k}) {v:,.2f}" for k, v in sorted(totals.items())))
    print("config OriginTrail.pca_r38 (R38, wired): (ii) 2,043,137.87, (iii) 1,956,863.10 — a different split here is "
          "a finding for docs/r37_origintrail_pca.md R38, not a wiring")
    return 0


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    sys.exit(main())
