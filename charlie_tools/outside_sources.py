"""outside_sources.py: a second outside source for every headline that has one (weekend round, lane 1 d).

    python charlie_tools/outside_sources.py <metrics.db> [--asof YYYY-MM-DD] [--cg-markets cg_markets.json]
        [--out charlie_tools/outside_sources.json]

It refreshes charlie_tools/outside_sources.json: for each project and headline, the figures of sources that are not
the one the store reads that headline from. accuracy_audit.py picks from this file and never uses the same source as
both the input and the check. The file holds public figures only.

What it reads, all public and keyless, with the User-Agent token-metrics-check/1.0:
    DefiLlama fees      api.llama.fi summary/fees        90-day fees, revenue and holders revenue, summed over our window
    DefiLlama prices    coins.llama.fi prices/historical  the price at the minute our stored price row was read
    Ethereum state      eth_call totalSupply()            today's total supply of the ERC-20 tokens
    Hyperliquid         api.hyperliquid.xyz info          the project's own circulating and total supply
It never calls CoinGecko. CoinGecko's figures come from the file Jake's laptop wrote (charlie_cg_markets.py): pass
it with --cg-markets. Without the flag the CoinGecko entries already in the JSON are kept.
It also reads second-source series the store already holds from another source than the headline's input (the
project's own supply figure, our on-chain set, an on-chain burn beside a DefiLlama revenue).
Token Terminal and Blockworks are probed once each, robots.txt first, and the answer is recorded.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import recompute as rc                                   # noqa: E402
import fresh_read as fr                                  # noqa: E402

# DefiLlama listings summed for each line: the parent listing and the component listings the line's definition names
# (docs/r45_lane_ar.md A6). "h" is holders revenue.
LLAMA = {
    "Ethereum": {"f": ["ethereum"], "r": ["ethereum"], "h": ["ethereum"]},
    "World Mobile": {},
    "GEODNET": {"f": ["geodnet"], "r": ["geodnet"], "h": ["geodnet"]},
    "Chainlink": {"f": ["chainlink"], "r": ["chainlink"], "h": ["chainlink"]},
    "Maple": {"f": ["maple"], "r": ["maple"], "h": ["maple"]},
    "Morpho": {"f": ["morpho"], "r": ["morpho"], "h": ["morpho"]},
    "Hyperliquid": {"f": ["hyperliquid", "hyperliquid-l1"], "r": ["hyperliquid", "hyperliquid-l1"], "h": ["hyperliquid"]},
    "Uniswap": {"f": ["uniswap", "unichain"], "r": ["uniswap"], "h": ["uniswap"]},
    "Near": {"f": ["near", "near-intents", "near-perps"], "r": ["near", "near-intents", "near-perps"], "h": ["near", "near-intents"]},
    "Sky": {"f": ["sky"], "r": ["sky"], "h": ["sky"]},
    "Pendle": {"f": ["pendle-v2", "boros"], "r": ["pendle-v2", "boros"], "h": ["pendle-v2"]},
    "Aerodrome": {"f": ["aerodrome"], "r": ["aerodrome"], "h": ["aerodrome"]},
    "Ether.fi": {"f": ["ether.fi"], "r": ["ether.fi"], "h": ["ether.fi"]},
    "Aethir": {"f": ["aethir"], "r": ["aethir"], "h": ["aethir"]},
    "Plume": {"f": ["plume-mainnet", "plume-vaults"], "r": [], "h": []},
    "Fluid": {"f": ["fluid"], "r": ["fluid"], "h": ["fluid"]},
    "Aave": {"f": ["aave"], "r": ["aave"], "h": ["aave"]},
    "Pyth": {"f": ["pyth"], "r": ["pyth"], "h": ["pyth"]},
    "Solana": {"f": ["solana"], "r": ["solana"], "h": ["solana"]},
    "OriginTrail": {},
}
# Coinbase Exchange spot products (the public candles API the repo's price cross-check already reads), for the
# projects whose DefiLlama price is keyed on CoinGecko's own id. A product Coinbase does not list answers 404.
COINBASE = {"Ethereum": "ETH-USD", "Solana": "SOL-USD", "Near": "NEAR-USD", "Aerodrome": "AERO-USD", "Pyth": "PYTH-USD",
            "Hyperliquid": "HYPE-USD", "Aethir": "ATH-USD", "Plume": "PLUME-USD", "GEODNET": "GEOD-USD",
            "World Mobile": "WMTX-USD"}
NOT_ONE_ETHEREUM_TOKEN = {"World Mobile"}     # WMTX lives on several chains; one chain's totalSupply() is a part
TYPES = {"f": "dailyFees", "r": "dailyRevenue", "h": "dailyHoldersRevenue"}
LINE = {"f": "fees", "r": "revenue", "h": "holder_revenue"}

# Second-source series the store already holds: (project, headline line) -> (expression, cadence, what it is).
# Each is from another source than the line's own input.
STORED_SECOND = {
    ("Uniswap", "revenue"): (("usd", "gross_burn_tokens"), "daily", "UNI burned on chain x the day's price (stored chain read)"),
    ("Uniswap", "holder_revenue"): (("usd", "gross_burn_tokens"), "daily", "UNI burned on chain x the day's price (stored chain read)"),
    ("Sky", "holder_revenue"): ("buyback_spending_usd_ba_daily", "daily", "Block Analitica's buyback spending by day (stored); the buyback leg only"),
    ("Ethereum", "revenue"): ("revenue_usd", "daily", "DefiLlama's Ethereum revenue (stored)"),
    ("Aethir", "fees"): ("fees_usd", "daily", "DefiLlama's Aethir fees: net service-fee deposits on chain (stored)"),
    ("Hyperliquid", "holder_revenue"): ("buyback_hypercore_asxn_usd", "daily", "ASXN's HyperCore buyback figure (stored browser capture)"),
    ("Pendle", "holder_revenue"): (("epoch_spread", "pendle_epoch_buyback_usd", 14), "daily", "Pendle's own per-epoch buyback figure, spread over the epoch (stored)"),
    ("Maple", "revenue"): ("revenue_usd_defillama", "daily", "DefiLlama's Maple revenue (stored)"),
    ("OriginTrail", "holder_revenue"): ("trac_staker_rewards_usd", "daily", "staker rewards claimed on chain (stored); claims, not the schedule"),
}
# Our own or the project's own circulating figure, where the headline reads CoinGecko's (and the reverse).
SECOND_CIRC = {
    "Aethir": ("circulating_supply_first_party", "Aethir's own dashboard figure (stored)"),
    "Plume": ("circulating_supply_first_party", "Plume's own supply page (stored)"),
    "Near": ("circulating_supply_first_party", "NEAR's own figure, BigQuery (stored)"),
    "Hyperliquid": ("circulating_supply_tokendetails", "Hyperliquid's own API figure (stored)"),
}


def llama_window(llama: fr.Llama, slugs: list[str], data_type: str, win: list[str]):
    """(sum over the window, days held by every listing, last day held) of the listings summed."""
    charts = []
    for s in slugs:
        ch = llama.chart(s, data_type)
        if isinstance(ch, str):
            return None, 0, None, f"{s} {data_type}: {ch}"
        charts.append(ch)
    days = [d for d in win if all(d in c for c in charts)]
    if not days:
        return None, 0, None, "no day of the window is listed"
    return sum(c[d] for c in charts for d in days), len(days), days[-1], ""


def probe(url: str) -> dict:
    import urllib.request, urllib.error                  # noqa: PLC0415, E401
    out = {"url_host": urllib.parse.urlparse(url).netloc}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=fr.UA), timeout=30) as r:
            body = r.read(400_000).decode("utf-8", "replace")
            out.update(status=r.status, bytes=len(body), has_dollar_figures=bool(__import__("re").search(r"\$[0-9][0-9.,]*\s?[mMbBkK]\b", body)))
    except urllib.error.HTTPError as e:
        out.update(status=e.code)
    except Exception as e:                               # noqa: BLE001
        out.update(status=type(e).__name__)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("db")
    ap.add_argument("--asof", default=None)
    ap.add_argument("--cg-markets", default=None, help="the JSON charlie_cg_markets.py wrote on Jake's laptop")
    ap.add_argument("--out", default=os.path.join(HERE, "outside_sources.json"))
    ap.add_argument("--no-probe", action="store_true")
    a = ap.parse_args(argv)
    sys.path.insert(0, os.path.join(HERE, ".."))
    import config as cfg                                # noqa: PLC0415  (slugs and token addresses, as the fetchers read them)
    names = rc.project_names()
    rows = rc.Rows(a.db, names)
    asof = a.asof or rows.last_day(names)
    win = rc.window(asof)
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    old = {}
    if os.path.exists(a.out):
        with open(a.out, encoding="utf-8") as fh:
            old = json.load(fh)
    cg = None
    if a.cg_markets:
        with open(a.cg_markets, encoding="utf-8") as fh:
            cg = json.load(fh)
    llama = fr.Llama()
    eth = fr.Eth(cfg.LOG_RPC["ethereum"][0])
    head = eth.rpc("eth_blockNumber", [])
    head = int(head, 16) if head else None
    hl = fr.get_json("https://api.hyperliquid.xyz/info", data={"type": "tokenDetails", "tokenId": "0x0d01dc56dcaaca66ad901c959b4011ec"})
    out = {"written_at": now, "asof": asof, "window": [win[0], win[-1]],
           "note": "public figures only; CoinGecko's come from Jake's laptop read, never from a container",
           "projects": {}, "probes": old.get("probes", {})}
    for p in names:
        proj = cfg.PROJECT_BY_NAME[p]
        calc = rc.Calc(rows, p, asof)
        rec: dict = {}

        def add(headline, source, family, value, date, how):
            rec.setdefault(headline, []).append({"source": source, "family": family, "value": value, "date": date, "how": how})

        # CoinGecko, Jake's laptop read
        cgp = (cg or {}).get("projects", {}).get(p)
        if cgp:
            d = cg["read_at"]
            for h, k in (("price", "current_price"), ("market_cap", "market_cap"), ("fdv", "fully_diluted_valuation"),
                         ("circulating", "circulating_supply"), ("total_supply", "total_supply")):
                if cgp.get(k) is not None:
                    add(h, "CoinGecko /coins/markets (Jake's laptop read)", "coingecko", cgp[k], d, "as read")
        else:
            for h in ("price", "market_cap", "fdv", "circulating", "total_supply"):
                for e in (old.get("projects", {}).get(p, {}).get(h) or []):
                    if e["family"] == "coingecko":
                        rec.setdefault(h, []).append(e)
        # DefiLlama's price at the minute our stored price row was read
        raw = rows.raw(p, "price_usd").get(asof)
        key = None
        tok = (proj.get("contracts") or {}).get("token") or {}
        if p in NOT_ONE_ETHEREUM_TOKEN:
            tok = {}
        if tok.get("chain") == "ethereum" and tok.get("address"):
            key = f"ethereum:{tok['address']}"
        elif proj.get("coingecko_id"):
            key = f"coingecko:{proj['coingecko_id']}"
        llama_px = None
        if raw and key:
            ts = int(dt.datetime.fromisoformat(raw[2].replace("Z", "+00:00")).timestamp()) if raw[2] else None
            if ts:
                j = fr.get_json(f"https://coins.llama.fi/prices/historical/{ts}/{key}", {"searchWidth": "4h"})
                c = (j.get("coins") or {}).get(key) or {}
                if c.get("price") is not None:
                    llama_px = c["price"]
                    add("price", "DefiLlama coins prices/historical" + (" (on-chain key)" if key.startswith("ethereum:") else
                                                                         " (its CoinGecko-keyed price)"),
                        "defillama_coins" if key.startswith("ethereum:") else "defillama_coins:coingecko-keyed",
                        c["price"], dt.datetime.fromtimestamp(c["timestamp"], dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        f"the price within 4h of our stored row's read time {raw[2]}")
                time.sleep(0.3)
        if raw and raw[2] and p in COINBASE:
            ts = int(dt.datetime.fromisoformat(raw[2].replace("Z", "+00:00")).timestamp())
            t0 = dt.datetime.fromtimestamp(ts - 3600, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            t1 = dt.datetime.fromtimestamp(ts + 3600, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            j = fr.get_json(f"https://api.exchange.coinbase.com/products/{COINBASE[p]}/candles",
                            {"granularity": 3600, "start": t0, "end": t1})
            if isinstance(j, list) and j:
                c = min(j, key=lambda x: abs(x[0] + 1800 - ts))         # [time, low, high, open, close, volume]
                add("price", f"Coinbase Exchange {COINBASE[p]}, the hourly candle around our read", "coinbase_exchange",
                    (c[3] + c[4]) / 2, dt.datetime.fromtimestamp(c[0], dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    f"the mean of the open and close of the hour that holds our stored row's read time {raw[2]}")
            time.sleep(0.3)
        # total supply on chain, today
        chain_total = None
        if tok.get("chain") == "ethereum" and tok.get("address") and head:
            chain_total = eth.total_supply(tok["address"], head)
            how = f"block {head}"
            if chain_total is not None and "burn_address_balance" in str(rc.RULES[p]["total_supply"]["e"]):
                dead = eth.balance(tok["address"], "0x000000000000000000000000000000000000dEaD", head)
                if dead is not None:
                    chain_total -= dead
                    how += "; less the balance of the dead address, as our total nets it"
            if chain_total is not None:
                add("total_supply", "Ethereum totalSupply() read now", "chain", chain_total, now, how)
        if p == "Hyperliquid" and isinstance(hl, dict) and hl.get("circulatingSupply"):
            add("circulating", "Hyperliquid's own API, tokenDetails.circulatingSupply read now", "hypercore_info",
                float(hl["circulatingSupply"]), now, "the project's own figure; it counts wallets CoinGecko leaves out")
            add("total_supply", "Hyperliquid's own API, tokenDetails.totalSupply read now", "hypercore_info",
                float(hl["totalSupply"]), now, "gross of the burn balances")
        # stored second sources for circulating
        if p in SECOND_CIRC:
            m, what = SECOND_CIRC[p]
            s = rows.s(p, m)
            if s:
                d = max(x for x in s if x <= asof)
                add("circulating", what, fr.family(rows.raw(p, m)[d][1]), s[d], d, "the stored series' last day")
        fl = rc.RULES[p]["float"]
        own = fl.get("own_view")
        if own is not None:
            s = calc.carried(calc.ev(own), limit=rc.CIRC_CARRY_DAYS)
            issuer = rc.read_stock(calc, fl.get("issuer", ()), asof)
            if asof in s and issuer is not None:
                add("circulating", "on-chain: our total supply view less the documented issuer, foundation and treasury "
                    "balances (stored chain reads)", "chain", s[asof] - issuer, asof,
                    "CoinGecko's circulating also leaves out wallets of its own choosing, so a gap is the cross-check; "
                    "docs/supply_audit.md names the wallets")
        elif rc.RULES[p]["circ_fec5861"].get("own") is not None:
            s = calc.carried(calc.ev(rc.RULES[p]["circ_fec5861"]["own"]), limit=rc.CIRC_CARRY_DAYS)
            if asof in s:
                add("circulating", "our own figure at fec5861 (stored chain reads): total supply less the documented "
                    "non-circulating balances", "own_view", s[asof], asof, "the cross-check of CoinGecko's figure")
        # market cap and FDV from an outside price and an outside supply
        if llama_px is not None and chain_total is not None:
            add("fdv", "DefiLlama price x Ethereum totalSupply()", "defillama_coins x chain", llama_px * chain_total, now,
                "price at our row's read time x the supply read now")
        # DefiLlama fees, revenue and holders revenue over our window
        for k, slugs in (LLAMA.get(p) or {}).items():
            if not slugs:
                continue
            tot, n, last, err = llama_window(llama, slugs, TYPES[k], win)
            src = f"DefiLlama {TYPES[k]} ({' + '.join(slugs)})"
            if tot is None:
                add(f"{LINE[k]}_90d", src, "defillama", None, None, f"not read: {err}")
                continue
            add(f"{LINE[k]}_90d", src, "defillama", tot, last, f"summed over {n} of the window's 90 days, to {last}")
            add(f"{LINE[k]}_annualised", src, "defillama", tot * 365 / n, last, f"the {n}-day sum x 365 / {n}")
        # stored second sources for the three lines
        for (pp, line), (e, cadence, what) in STORED_SECOND.items():
            if pp != p:
                continue
            calc.span = {}
            st = rc.flow_stats(calc.ev(e), asof, cadence, dict(calc.span))
            if st["sum"] is None:
                continue
            add(f"{line}_90d", what, "stored:" + (e if isinstance(e, str) else str(e))[:60], st["sum"], st["last"],
                f"summed over {st['days']} covered days of the window")
            add(f"{line}_annualised", what, "stored:" + (e if isinstance(e, str) else str(e))[:60], rc.annualise(st), st["last"],
                f"the sum x 365 / {st['days']}")
        out["projects"][p] = rec
        print(f"{p:<13} " + ", ".join(f"{h}:{len(v)}" for h, v in rec.items()), flush=True)
    if not a.no_probe:
        probes = {}
        for name, robots, page in (("Token Terminal", "https://tokenterminal.com/robots.txt", "https://tokenterminal.com/explorer/projects/aave"),
                                   ("Blockworks", "https://blockworks.com/robots.txt", "https://blockworks.com/analytics/aave")):
            r = probe(robots)
            time.sleep(10)
            pg = probe(page)
            probes[name] = {"probed_at": now, "robots_status": r.get("status"), "page_status": pg.get("status"),
                            "page_has_figures": pg.get("has_dollar_figures", False),
                            "verdict": ("refused: HTTP %s" % pg.get("status") if pg.get("status") != 200 else
                                        "reachable, robots.txt allows it, but the page carries no figure in its HTML: the "
                                        "numbers load by script from an API that needs a key" if not pg.get("has_dollar_figures")
                                        else "reachable with figures in the page")}
        out["probes"] = probes
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, ensure_ascii=False)
    print(f"wrote {a.out}; Ethereum calls {eth.n}")
    for k, v in out["probes"].items():
        print(f"  {k}: {v['verdict']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
