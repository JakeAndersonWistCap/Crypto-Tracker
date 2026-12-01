"""wm_bnb_usdt_trace.py — WHO FUNDED WORLD MOBILE'S BUYBACK CONTRACT ON BNB CHAIN (R37 follow-up, Jake 2026-12-01).

    python wm_bnb_usdt_trace.py                 # BNB Chain (chainid 56), USDT into 0xDFb707d7…335BEb
    python wm_bnb_usdt_trace.py --chain base    # the same for Base (chainid 8453), USDC
    python wm_bnb_usdt_trace.py --hops-days 60  # look 60 days back from each funding tx for the funder's own sources

Standalone and READ-ONLY: it writes nothing and never opens the store. It reads ETHERSCAN_API_KEY from .env (or the
environment) and calls Etherscan's v2 multichain API (api.etherscan.io/v2/api?chainid=56). The key is never printed:
every message that could carry a URL has the key replaced by <key>, and URLs are shown only up to /v2/.

WHAT IT PRINTS
  1. Every stablecoin transfer INTO the buyback contract 0xDFb707d783D31C8E91114dE7Af55552e20335BEb (from, amount,
     tx hash, UTC date) and their sum; the transfers OUT (the purchases) summed; the balance now. The R37 implied
     funding is balance + spent ≈ 13,001.5 USDT on BNB (docs/r37_world_mobile.md, check (c)) — the script prints the
     difference.
  2. For each distinct funder, ONE HOP BACK: the funder's own inbound transfers of the same stablecoin in the
     --hops-days before its first funding tx (from, total, count, first / last date), the largest first, and whether
     the funder and each upstream address is a contract (eth_getCode).
  Nothing is labelled by guess: an address is printed as an address. Matching an upstream to World Mobile's revenue
  (an exchange, a known World Mobile wallet) is for the reader, with the explorer link printed beside it.

If Etherscan answers that the free plan does not cover chainid 56, the script says so and stops (BNB on the free
tier was withdrawn in 2025 for some keys; a paid key or BscScan's own key is then needed). User-Agent
token-metrics-check/1.0.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
API = "https://api.etherscan.io/v2/api"
UA = "token-metrics-check/1.0"
BUYBACK = "0xDFb707d783D31C8E91114dE7Af55552e20335BEb"
CHAINS = {
    "bsc": {"chainid": 56, "coin": "USDT", "token": "0x55d398326f99059fF775485246999027B3197955", "decimals": 18,
            "explorer": "https://bscscan.com", "implied_funding": 13_001.5},
    "base": {"chainid": 8453, "coin": "USDC", "token": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913", "decimals": 6,
             "explorer": "https://basescan.org", "implied_funding": 13_101.0},
}
MIN_INTERVAL_S = 0.35                       # under the free tier's 3 calls a second


def load_key() -> str:
    key = os.environ.get("ETHERSCAN_API_KEY", "").strip()
    env = ROOT / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("ETHERSCAN_API_KEY") and "=" in line:
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    return key


class Scan:
    def __init__(self, key: str, chainid: int):
        self.key, self.chainid, self._last = key, chainid, 0.0

    def mask(self, text) -> str:
        """The key replaced, and everything after /v2/ in any URL cut (up to the next space)."""
        import re
        t = str(text)
        if self.key:
            t = t.replace(self.key, "<key>")
        return re.sub(r"/v2/\S*", "/v2/…", t)

    def call(self, **params):
        wait = MIN_INTERVAL_S - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        q = urllib.parse.urlencode({"chainid": self.chainid, **params, "apikey": self.key})
        req = urllib.request.Request(f"{API}?{q}", headers={"User-Agent": UA})
        for attempt in range(4):
            try:
                self._last = time.time()
                body = json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8"))
            except Exception as e:  # noqa: BLE001
                if attempt == 3:
                    raise RuntimeError(self.mask(e)) from None
                time.sleep(2 * (attempt + 1))
                continue
            res = body.get("result")
            if body.get("status") == "1" or (isinstance(res, list)) or params.get("module") == "proxy":
                return res
            msg = f"{body.get('message')}: {res}"
            if "rate limit" in msg.lower() and attempt < 3:
                time.sleep(2 * (attempt + 1))
                continue
            if "no transactions found" in msg.lower():
                return []
            raise RuntimeError(self.mask(msg))
        return None

    def token_transfers(self, token: str, address: str, start_ts: int | None = None, end_ts: int | None = None) -> list:
        out, page = [], 1
        while True:
            rows = self.call(module="account", action="tokentx", contractaddress=token, address=address,
                             page=page, offset=1000, sort="asc") or []
            out += rows
            if len(rows) < 1000 or page >= 10:
                break
            page += 1
        if start_ts is not None:
            out = [r for r in out if int(r["timeStamp"]) >= start_ts]
        if end_ts is not None:
            out = [r for r in out if int(r["timeStamp"]) <= end_ts]
        return out

    def balance(self, token: str, address: str) -> int:
        return int(self.call(module="account", action="tokenbalance", contractaddress=token, address=address,
                             tag="latest") or 0)

    def kind(self, address: str) -> str:
        """'contract', 'EOA', or 'unknown' when the read failed (never guessed)."""
        try:
            code = self.call(module="proxy", action="eth_getCode", address=address, tag="latest")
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
        print("ETHERSCAN_API_KEY is not set (.env or environment) — nothing read.")
        return 2
    c = CHAINS[a.chain]
    s = Scan(key, c["chainid"])
    scale = 10 ** c["decimals"]
    print(f"World Mobile buyback contract {BUYBACK} on {a.chain} (chainid {c['chainid']}), {c['coin']} "
          f"{c['token']} — Etherscan v2, key from .env (not shown)\n")
    try:
        rows = s.token_transfers(c["token"], BUYBACK)
    except RuntimeError as e:
        print(f"Etherscan refused the read: {e}")
        if "chain" in str(e).lower() or "plan" in str(e).lower():
            print("The key's plan does not cover this chain: a paid Etherscan plan (or a BscScan key) is needed.")
        return 1
    me = BUYBACK.lower()
    ins = [r for r in rows if r["to"].lower() == me]
    outs = [r for r in rows if r["from"].lower() == me]
    print(f"1. FUNDING — {c['coin']} INTO the buyback contract: {len(ins)} transfer(s)")
    print(f"   {'date':<21} {'from':<44} {'amount':>16}  tx")
    for r in ins:
        print(f"   {day(r['timeStamp']):<21} {r['from']:<44} {int(r['value']) / scale:>16,.2f}  "
              f"{c['explorer']}/tx/{r['hash']}")
    funded = sum(int(r["value"]) for r in ins) / scale
    spent = sum(int(r["value"]) for r in outs) / scale
    bal = s.balance(c["token"], BUYBACK) / scale
    print(f"   funded {funded:,.2f} | spent on purchases (out) {spent:,.2f} in {len(outs)} transfer(s) | "
          f"balance now {bal:,.2f}")
    print(f"   check: funded − spent − balance = {funded - spent - bal:,.2f} (0 when every flow is a token transfer); "
          f"R37 implied funding {c['implied_funding']:,.1f}, difference {funded - c['implied_funding']:,.2f}\n")
    funders = defaultdict(list)
    for r in ins:
        funders[r["from"].lower()].append(r)
    print(f"2. ONE HOP BACK — each funder's own {c['coin']} inflows in the {a.hops_days} days before its first "
          f"funding tx")
    for f, frs in sorted(funders.items(), key=lambda kv: -sum(int(r["value"]) for r in kv[1])):
        first = min(int(r["timeStamp"]) for r in frs)
        kind = s.kind(f)
        tot = sum(int(r["value"]) for r in frs) / scale
        print(f"\n   funder {f} ({kind}) sent {tot:,.2f} in {len(frs)} tx — {c['explorer']}/address/{f}")
        up = [r for r in s.token_transfers(c["token"], f, first - a.hops_days * 86400, first)
              if r["to"].lower() == f]
        if not up:
            print(f"     no {c['coin']} inflow to it in that window (funded from an older balance, or by another "
                  f"route — widen --hops-days)")
            continue
        src = defaultdict(lambda: [0, 0, None, None])
        for r in up:
            x = src[r["from"].lower()]
            x[0] += int(r["value"])
            x[1] += 1
            t = int(r["timeStamp"])
            x[2] = t if x[2] is None else min(x[2], t)
            x[3] = t if x[3] is None else max(x[3], t)
        print(f"     {'upstream':<44} {'kind':<9} {'total':>16} {'n':>4}  first .. last")
        for u, (v, n, t1, t2) in sorted(src.items(), key=lambda kv: -kv[1][0])[:15]:
            uk = s.kind(u)
            print(f"     {u:<44} {uk:<9} {v / scale:>16,.2f} {n:>4}  {day(t1)[:10]} .. {day(t2)[:10]}  "
                  f"{c['explorer']}/address/{u}")
        if len(src) > 15:
            print(f"     … and {len(src) - 15} more upstream address(es)")
    print("\nPaste this output back. Nothing was written.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
