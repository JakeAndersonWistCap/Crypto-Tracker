"""wm_bnb_usdt_trace.py — WHO FUNDED WORLD MOBILE'S BUYBACK CONTRACT ON BNB CHAIN (R37 follow-up; R38: Alchemy).

    python wm_bnb_usdt_trace.py                 # BNB Chain (bnb-mainnet), USDT into 0xDFb707d7…335BEb
    python wm_bnb_usdt_trace.py --chain base    # the same for Base (base-mainnet), USDC
    python wm_bnb_usdt_trace.py --hops-days 60  # look 60 days back from each funding tx for the funder's own sources

Standalone and READ-ONLY: it writes nothing and never opens the store. It reads ALCHEMY_API_KEY from .env (or the
environment) and calls Alchemy's JSON-RPC (https://<network>.g.alchemy.com/v2/<key>): alchemy_getAssetTransfers
(category erc20, contractAddresses = the stablecoin, toAddress / fromAddress = the address, paged by pageKey) for the
transfers, eth_call balanceOf for the balance, eth_getCode for contract-or-EOA, eth_getBlockByNumber for the dates. R38
(Jake 2026-12-01): Etherscan v2's free plan refused chainid 56, so the trace moved to Alchemy. The key is never printed:
every message has the key replaced by <key> and anything after /v2/ in a URL cut. User-Agent token-metrics-check/1.0.

WHAT IT PRINTS
  1. Every stablecoin transfer INTO the buyback contract 0xDFb707d783D31C8E91114dE7Af55552e20335BEb (UTC date, from,
     amount, tx link) and their sum; the transfers OUT (the purchases) summed; the balance now. The R37 implied
     funding is balance + spent ≈ 13,001.5 USDT on BNB (docs/r37_world_mobile.md, check (c)) — the script prints the
     difference.
  2. For each distinct funder, ONE HOP BACK: the funder's own inbound transfers of the same stablecoin in the
     --hops-days before its first funding tx (from, total, count, first / last date), the largest first, and whether
     the funder and each upstream address is a contract (eth_getCode).
  Nothing is labelled by guess: an address is printed as an address. Matching an upstream to World Mobile's revenue
  (an exchange, a known World Mobile wallet) is for the reader, with the explorer link printed beside it.

If Alchemy answers that the network is not enabled for the key's app, the script says so plainly and stops: that leg
stays untraced.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UA = "token-metrics-check/1.0"
BUYBACK = "0xDFb707d783D31C8E91114dE7Af55552e20335BEb"
CHAINS = {
    "bsc": {"network": "bnb-mainnet", "coin": "USDT", "token": "0x55d398326f99059fF775485246999027B3197955",
            "decimals": 18, "explorer": "https://bscscan.com", "implied_funding": 13_001.5},
    "base": {"network": "base-mainnet", "coin": "USDC", "token": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
             "decimals": 6, "explorer": "https://basescan.org", "implied_funding": 13_101.0},
}
MIN_INTERVAL_S = 0.4                        # alchemy_getAssetTransfers costs 120 CU: ~2.5 a second on the free plan
PAGES_MAX = 500
KEY_OK = re.compile(r"[A-Za-z0-9_\-]{16,64}")


def load_key() -> str:
    key = os.environ.get("ALCHEMY_API_KEY", "").strip()
    env = ROOT / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("ALCHEMY_API_KEY") and "=" in line:
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    return key


class NetworkOff(RuntimeError):
    """Alchemy answered that the network is not enabled for this key's app."""


class Alchemy:
    def __init__(self, key: str, network: str):
        self.key, self.network, self._last = key, network, 0.0
        self.url = f"https://{network}.g.alchemy.com/v2/{key}"
        self._ts: dict = {}

    def mask(self, text) -> str:
        """The key replaced, and everything after /v2/ in any URL cut (up to the next space)."""
        t = str(text)
        if self.key:
            t = t.replace(self.key, "<key>")
        return re.sub(r"/v2/\S*", "/v2/***", t)

    def call(self, method: str, params: list):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
        backoff = 2.0
        for attempt in range(7):
            wait = MIN_INTERVAL_S - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            req = urllib.request.Request(self.url, data=body, headers={"User-Agent": UA,
                                                                       "Content-Type": "application/json"})
            self._last = time.time()
            try:
                res = json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                text = ""
                try:
                    text = e.read().decode("utf-8", "replace")[:400]
                except Exception:  # noqa: BLE001
                    pass
                if e.code == 429 or e.code >= 500:
                    if attempt < 6:
                        time.sleep(backoff)
                        backoff *= 2
                        continue
                msg = self.mask(f"HTTP {e.code}: {text}")
                if "not enabled" in msg.lower():
                    raise NetworkOff(msg) from None
                raise RuntimeError(msg) from None
            except Exception as e:  # noqa: BLE001
                if attempt == 6:
                    raise RuntimeError(self.mask(e)) from None
                time.sleep(backoff)
                backoff *= 2
                continue
            if isinstance(res, dict) and res.get("error"):
                err = res["error"]
                msg = self.mask(err.get("message") if isinstance(err, dict) else err)
                if "not enabled" in msg.lower():
                    raise NetworkOff(msg)
                if "rate" in msg.lower() and attempt < 6:
                    time.sleep(backoff)
                    backoff *= 2
                    continue
                raise RuntimeError(msg)
            return res.get("result") if isinstance(res, dict) else None
        raise RuntimeError("still rate limited after 7 tries")

    def token_transfers(self, token: str, to: str | None = None, frm: str | None = None, from_block: int = 0,
                        to_block: int | str = "latest") -> list:
        """Every ERC-20 transfer of `token` to / from the address in the block range, oldest first: dicts with from,
        to, raw (int), hash, block (int)."""
        p = {"fromBlock": hex(from_block), "toBlock": to_block if isinstance(to_block, str) else hex(to_block),
             "contractAddresses": [token], "category": ["erc20"], "excludeZeroValue": False, "order": "asc",
             "maxCount": hex(1000)}
        if to:
            p["toAddress"] = to
        if frm:
            p["fromAddress"] = frm
        out, key, seen = [], None, set()
        for _ in range(PAGES_MAX):
            res = self.call("alchemy_getAssetTransfers", [{**p, **({"pageKey": key} if key else {})}]) or {}
            for t in res.get("transfers") or []:
                raw = (t.get("rawContract") or {}).get("value")
                if raw is None or not t.get("hash") or not t.get("blockNum"):
                    raise RuntimeError(f"a transfer without its raw value / hash / block: {str(t.get('uniqueId'))[:80]}")
                uid = str(t.get("uniqueId") or t["hash"])
                if uid in seen:
                    continue
                seen.add(uid)
                out.append({"from": str(t.get("from") or "").lower(), "to": str(t.get("to") or "").lower(),
                            "raw": int(raw, 16), "hash": t["hash"], "block": int(t["blockNum"], 16)})
            key = res.get("pageKey")
            if not key:
                return out
        raise RuntimeError(f"stopped at {PAGES_MAX} pages without exhausting the range — not returned as complete")

    def ts(self, block: int) -> int:
        if block not in self._ts:
            self._ts[block] = int(self.call("eth_getBlockByNumber", [hex(block), False])["timestamp"], 16)
        return self._ts[block]

    def head(self) -> int:
        return int(self.call("eth_blockNumber", []), 16)

    def block_at(self, ts: int) -> int:
        """The first block with timestamp >= ts (bisection on the chain's own block times)."""
        lo, hi = 1, self.head()
        if self.ts(hi) < ts:
            return hi
        while hi - lo > 1:
            m = (lo + hi) // 2
            if self.ts(m) < ts:
                lo = m
            else:
                hi = m
        return hi

    def balance(self, token: str, address: str) -> int:
        from check_offline_items import (
            SEL_BALANCE_OF,
        )
        data = SEL_BALANCE_OF + address.lower()[2:].rjust(64, "0")
        return int(self.call("eth_call", [{"to": token, "data": data}, "latest"]) or "0x0", 16)

    def kind(self, address: str) -> str:
        """'contract', 'EOA', or 'unknown' when the read failed (never guessed)."""
        try:
            code = self.call("eth_getCode", [address, "latest"])
        except RuntimeError:
            return "unknown"
        if not isinstance(code, str):
            return "unknown"
        return "EOA" if code in ("0x", "0x0", "") else "contract"


def day(ts) -> str:
    return datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--chain", choices=sorted(CHAINS), default="bsc")
    ap.add_argument("--hops-days", type=int, default=30, help="days before a funder's first funding tx to scan")
    a = ap.parse_args()
    key = load_key()
    if not key:
        print("ALCHEMY_API_KEY is not set (.env or environment) — NOT READ, nothing read.")
        return 2
    if not KEY_OK.fullmatch(key):
        print("ALCHEMY_API_KEY in .env is not a key's shape (16-64 of A-Z a-z 0-9 _ -) — NOT READ. The value is not "
              "printed.")
        return 2
    c = CHAINS[a.chain]
    s = Alchemy(key, c["network"])
    scale = 10 ** c["decimals"]
    print(f"World Mobile buyback contract {BUYBACK} on {a.chain} ({c['network']}), {c['coin']} {c['token']} — "
          f"Alchemy alchemy_getAssetTransfers, key from .env (not shown)\n")
    me = BUYBACK.lower()
    try:
        ins = [r for r in s.token_transfers(c["token"], to=BUYBACK) if r["to"] == me]
        outs = [r for r in s.token_transfers(c["token"], frm=BUYBACK) if r["from"] == me]
    except NetworkOff as e:
        print(f"Alchemy answered that {c['network']} is not enabled for this key's app: {e}")
        print(f"The {a.chain} leg stays UNTRACED. Nothing was written.")
        return 1
    except RuntimeError as e:
        print(f"Alchemy refused the read: {s.mask(e)} — NOT READ. Nothing was written.")
        return 1
    print(f"1. FUNDING — {c['coin']} INTO the buyback contract: {len(ins)} transfer(s)")
    print(f"   {'date':<21} {'from':<44} {'amount':>16}  tx")
    for r in ins:
        print(f"   {day(s.ts(r['block'])):<21} {r['from']:<44} {r['raw'] / scale:>16,.2f}  "
              f"{c['explorer']}/tx/{r['hash']}")
    funded = sum(r["raw"] for r in ins) / scale
    spent = sum(r["raw"] for r in outs) / scale
    bal = s.balance(c["token"], BUYBACK) / scale
    print(f"   funded {funded:,.2f} | spent on purchases (out) {spent:,.2f} in {len(outs)} transfer(s) | "
          f"balance now {bal:,.2f}")
    print(f"   check: funded − spent − balance = {funded - spent - bal:,.2f} (0 when every flow is a token transfer); "
          f"R37 implied funding {c['implied_funding']:,.1f}, difference {funded - c['implied_funding']:,.2f}\n")
    funders = defaultdict(list)
    for r in ins:
        funders[r["from"]].append(r)
    print(f"2. ONE HOP BACK — each funder's own {c['coin']} inflows in the {a.hops_days} days before its first "
          f"funding tx")
    for f, frs in sorted(funders.items(), key=lambda kv: -sum(r["raw"] for r in kv[1])):
        first_blk = min(r["block"] for r in frs)
        first = s.ts(first_blk)
        kind = s.kind(f)
        tot = sum(r["raw"] for r in frs) / scale
        print(f"\n   funder {f} ({kind}) sent {tot:,.2f} in {len(frs)} tx — {c['explorer']}/address/{f}")
        try:
            lo = s.block_at(first - a.hops_days * 86400)
            up = [r for r in s.token_transfers(c["token"], to=f, from_block=lo, to_block=first_blk) if r["to"] == f]
        except RuntimeError as e:
            print(f"     NOT READ: {s.mask(e)}")
            continue
        if not up:
            print(f"     no {c['coin']} inflow to it in that window (funded from an older balance, or by another "
                  f"route — widen --hops-days)")
            continue
        src = defaultdict(lambda: [0, 0, None, None])
        for r in up:
            x = src[r["from"]]
            x[0] += r["raw"]
            x[1] += 1
            x[2] = r["block"] if x[2] is None else min(x[2], r["block"])
            x[3] = r["block"] if x[3] is None else max(x[3], r["block"])
        print(f"     {'upstream':<44} {'kind':<9} {'total':>16} {'n':>4}  first .. last")
        for u, (v, n, b1, b2) in sorted(src.items(), key=lambda kv: -kv[1][0])[:15]:
            uk = s.kind(u)
            print(f"     {u:<44} {uk:<9} {v / scale:>16,.2f} {n:>4}  {day(s.ts(b1))[:10]} .. {day(s.ts(b2))[:10]}  "
                  f"{c['explorer']}/address/{u}")
        if len(src) > 15:
            print(f"     … and {len(src) - 15} more upstream address(es)")
    print("\nPaste this output back. Nothing was written.")
    return 0


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    sys.exit(main())
