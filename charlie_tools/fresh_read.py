"""fresh_read.py: re-read the last 7 stored days of every headline series from its source (weekend round, lane 1 c).

    python charlie_tools/fresh_read.py <metrics.db> [--asof YYYY-MM-DD] [--out-dir DIR] [--only defillama,chain,...]

For every stored series that feeds a Charlie-list headline (the series the rules in recompute.py read), it takes the
last 7 stored days, asks the source for the same days now, and lists every stored day more than 2% from what the
source says. It reads public, keyless sources only:
    DefiLlama         /summary/fees/<slug>?dataType=...      fees, revenue, holders revenue and the component listings
    Block Analitica   Sky's profit and loss by month         the three latest stored months, not days
    Blockscout        stats-service lines/txnsFee            Ethereum and Plume gas, in the native coin
    Ethereum state    eth_call at a past block               totalSupply() and balanceOf() of the configured contracts
It never calls CoinGecko. Series whose source needs a key are listed as "laptop" and are re-read on Jake's laptop by
fresh_read_keyed.py. Every other series is listed with the reason it was not re-read, so nothing is dropped silently.

This step checks the store against the source, not the build. It reads the repo's config for the DefiLlama slugs and
the contract addresses, which is the same list the fetchers read. It writes nothing to any store.

An on-chain reading is filed under the day it was read, at any hour of that day. So a stored balance is compared
with the chain at the day's first block and at the next day's first block. It is listed only when it is more than 2%
from both.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import recompute as rc                                   # noqa: E402
import trace as tr                                       # noqa: E402

UA = {"User-Agent": "token-metrics-check/1.0"}
TOL = 0.02
LAST_N = 7
KEYED = {"coingecko": "CoinGecko (never called from a container)", "explorer": "Etherscan-family explorer key",
         "explorer_l2": "Etherscan-family explorer key", "etherscan": "Etherscan key",
         "near_bigquery": "BigQuery (and no billed BigQuery this round)", "nearblocks": "NearBlocks key",
         "supply_rebuild": "a CoinGecko day rebuilt by the build; re-read with CoinGecko's own",
         "pyth_chain": "the keyed Solana endpoint", "solana_rpc": "the keyed Solana endpoint",
         "aethir_chain": "Alchemy (Arbitrum logs)", "wm_chain": "Alchemy (Base and BNB Chain logs)",
         "aave_chain": "Alchemy (Ethereum logs)", "chainlink_fees": "Etherscan-family explorer key",
         "pendle_buyback_chain": "Alchemy (Ethereum logs)", "ef_wallets": "Alchemy (beacon and balance reads)",
         "beacon_node": "a beacon node endpoint", "hyperevm": "HyperEVM RPC reads at past blocks"}
NOT_REREAD = {
    "hypercore_info": "Hyperliquid's info API serves the current state only; a past day's ledger delta cannot be asked again",
    "near_rpc": "NEAR RPC view calls need an archival node for a past day; the public endpoint serves recent blocks only",
    "near_issuance": "as near_rpc",
    "maple_page": "Maple's transparency page is a rendered page (browser capture); monthly figures, checked in step d",
    "aethir_page": "Aethir's dashboard pages are read by browser capture; weekly figures, checked in step d",
    "pendle_api": "Pendle's statistics API, per epoch; the DefiLlama pendle-v2 cross-check is re-read here instead",
    "derived": "formed at fetch time from another stored series, which is re-read under its own name",
    "manual": "entered by hand",
    "schedule": "a declared schedule, not a read",
    "ultrasound": "ultrasound.money's supply-over-time; superseded by Etherscan from 2026-09-29",
    "validatorqueue": "validatorqueue.com page; superseded by the beacon node read from 2026-11-04",
    "trillium": "Trillium's epoch_data API; superseded by the Solana RPC read",
    "aero_v3": "Aerodrome's contracts on Base, read by log scan (Alchemy)",
    "ve_managed": "Aerodrome's managed locks on Base, read by log scan (Alchemy)",
    "plume_staking": "Plume RPC reads at past blocks",
    "plume_claims": "Plume RPC log scan",
    "nest_fees": "Plume's vault API serves a running history; not wired here",
    "merkl_campaigns": "Merkl's campaign API; allocations are restated as campaigns are edited",
    "othub": "othub's API; superseded by the on-chain read",
    "origintrail_chain": "Base and Gnosis RPC reads at past blocks",
    "rewardvault": "a rate x time figure from the RewardVault's buckets, formed at fetch time",
    "wm_supply": "Base RPC and Koios reads; the current state only",
    "scrape": "the project's own supply page; the current figure only",
    "sky_mkr": "Ethereum reads of the MKR contracts; not wired here",
}


def get_json(url: str, params: dict | None = None, data: dict | None = None, tries: int = 3):
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    body = json.dumps(data).encode() if data is not None else None
    hdr = dict(UA, **({"Content-Type": "application/json"} if body else {}))
    err = ""
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=hdr), timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            err = f"HTTP {e.code}"
            if e.code in (400, 404):
                break
        except Exception as e:                       # noqa: BLE001
            err = type(e).__name__
        time.sleep(1.5 + 2 * i)
    return {"error": err}


def host(url: str) -> str:
    return urllib.parse.urlparse(url).netloc


# ---------------------------------------------------------------------------------------------------------------
def headline_series(names: list[str]) -> dict:
    """{(project, metric)} of every stored series a headline rule reads, plus price, circulating and total supply."""
    out = {}
    keys = ["circ", "total_supply", "float", "fees", "revenue", "holder_revenue", "holder_value", "outflows", None]
    for p in names:
        for k in keys:
            for m in tr.rule_series(p, k)[0]:
                out[(p, m)] = True
        for m in ("market_cap_usd", "fdv_usd", "total_supply", "max_supply"):
            out[(p, m)] = True
    return out


def last_stored(rows: rc.Rows, p: str, m: str, asof: str, n: int = LAST_N) -> list[tuple]:
    raw = rows.raw(p, m)
    days = sorted(d for d in raw if raw[d][0] is not None and d <= asof)
    return [(d, raw[d][0], raw[d][1]) for d in days[-n:]]


def family(source: str) -> str:
    return re.split(r"[:\[]", source or "", maxsplit=1)[0].lower()


# ------------------------------------------------- DefiLlama ---------------------------------------------------
LLAMA_TYPE = {"fees_usd": "dailyFees", "revenue_usd": "dailyRevenue", "holders_revenue_usd": "dailyHoldersRevenue"}


def llama_routes(cfg) -> dict:
    """{(project, metric): (slug, dataType)} from the repo's own config."""
    out = {}
    for p in cfg.PROJECTS:
        name, slug = p["name"], p.get("defillama_fees_slug")
        alias = p.get("defillama_metric_as") or {}
        skip = p.get("defillama_skip_types") or {}
        if slug:
            for m, t in LLAMA_TYPE.items():
                if t not in skip:
                    out[(name, alias.get(m, m))] = (slug, t)
        for c in p.get("defillama_component_slugs") or ():
            out[(name, c["metric"])] = (c["slug"], c["data_type"])
    return out


class Llama:
    def __init__(self):
        self.memo = {}

    def chart(self, slug: str, data_type: str) -> dict | str:
        key = (slug, data_type)
        if key not in self.memo:
            j = get_json(f"https://api.llama.fi/summary/fees/{urllib.parse.quote(slug)}", {"dataType": data_type})
            if "error" in j:
                self.memo[key] = j["error"]
            else:
                self.memo[key] = {dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%d"): v
                                  for t, v in j.get("totalDataChart") or []}
            time.sleep(0.4)
        return self.memo[key]


# ------------------------------------------------- Block Analitica ---------------------------------------------
def sky_months(first_month: str) -> dict | str:
    j = get_json("https://sky.data.blockanalitica.com/v1/accounting/profit-and-loss/items/history/",
                 {"group_by": "month", "date_from": first_month + "-01"})
    if "error" in j:
        return j["error"]
    rev, sav, stk = {}, {}, {}
    for r in j.get("data") or []:
        m, amt = r["date"][:7], float(r["amount"])
        if r["type"] == "revenue":
            rev[m] = rev.get(m, 0.0) + amt
        elif r["type"] == "expense" and r.get("subcategory") == "Savings":
            sav[m] = sav.get(m, 0.0) + amt
        elif r["type"] == "expense" and r.get("subcategory") == "Staking":
            stk[m] = stk.get(m, 0.0) + amt
    return {"revenue_usd_ba": rev,
            "sky_revenue_after_savings_staking_usd_ba": {m: rev[m] - sav.get(m, 0.0) - stk.get(m, 0.0) for m in rev}}


# ------------------------------------------------- Blockscout --------------------------------------------------
def blockscout_fees(base: str, first: str, last: str) -> dict | str:
    j = get_json(base.rstrip("/") + "/api/v1/lines/txnsFee", {"from": first, "to": last, "resolution": "DAY"})
    if "error" in j:
        return j["error"]
    return {r["date"]: float(r["value"]) for r in j.get("chart") or []}


# ------------------------------------------------- Ethereum state ----------------------------------------------
class Eth:
    def __init__(self, url: str):
        self.url, self.n, self.blocks, self.dec = url, 0, {}, {}

    def rpc(self, method: str, params: list):
        self.n += 1
        j = get_json(self.url, data={"jsonrpc": "2.0", "id": self.n, "method": method, "params": params})
        time.sleep(0.05)
        if "error" in j:
            return None
        return j.get("result")

    def ts(self, n: int) -> int | None:
        b = self.rpc("eth_getBlockByNumber", [hex(n), False])
        return int(b["timestamp"], 16) if b else None

    def first_block(self, day: str) -> int | None:
        """The first block at or after 00:00 UTC of the day."""
        if day in self.blocks:
            return self.blocks[day]
        target = int(dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc).timestamp())
        head = self.rpc("eth_blockNumber", [])
        if head is None:
            return None
        hi = int(head, 16)
        t_hi = self.ts(hi)
        if t_hi is None or t_hi < target:
            return None
        lo = max(0, hi - int((t_hi - target) / 12) - 50_000)
        while lo < hi:
            mid = (lo + hi) // 2
            t = self.ts(mid)
            if t is None:
                return None
            if t < target:
                lo = mid + 1
            else:
                hi = mid
        self.blocks[day] = lo
        return lo

    def call(self, to: str, data: str, block: int) -> int | None:
        r = self.rpc("eth_call", [{"to": to, "data": data}, hex(block)])
        return int(r, 16) if r and r != "0x" else None

    def decimals(self, token: str, block: int) -> int | None:
        if token not in self.dec:
            self.dec[token] = self.call(token, "0x313ce567", block)
        return self.dec[token]

    def total_supply(self, token: str, block: int) -> float | None:
        d, v = self.decimals(token, block), self.call(token, "0x18160ddd", block)
        return None if d is None or v is None else v / 10 ** d

    def balance(self, token: str, holder: str, block: int) -> float | None:
        d = self.decimals(token, block)
        v = self.call(token, "0x70a08231" + holder.lower().replace("0x", "").rjust(64, "0"), block)
        return None if d is None or v is None else v / 10 ** d


ROLE_RE = re.compile(r"(ethereum):([a-z0-9_]+)")
SUPPLY_KINDS = {"erc20_total_supply", "ve_total_supply"}
BALANCE_KINDS = {"treasury_holding", "buyback_fund_balance", "burn_address_balance"}


def chain_reader(eth: Eth, contracts: dict, source: str):
    """A function day -> value for a 'chain:...' source made only of Ethereum roles this script can read, else a
    reason (text)."""
    body = source.split("[")[0]
    if "sum(" in body:
        inner = body.split("sum(", 1)[1].split(")", 1)[0]
        parts = [x.strip() for x in inner.split("+")]
    else:
        parts = [":".join(body.split(":")[1:3])]
    roles = []
    for part in parts:
        m = ROLE_RE.fullmatch(part)
        if not m:
            return f"a role on another chain or of another shape ({part[:40]})"
        spec = contracts.get(m.group(2))
        if not spec:
            return f"role {m.group(2)} is not in the project's contracts"
        kind = spec.get("read_method") or spec.get("kind")
        if spec.get("kind") in SUPPLY_KINDS and (spec.get("read_method") in (None, "erc20_total_supply")):
            roles.append(("supply", spec["address"], None))
        elif spec.get("kind") in BALANCE_KINDS and not spec.get("read_method"):
            tok = contracts.get(spec.get("underlying") or "token") or {}
            if tok.get("chain") != "ethereum" or not tok.get("address"):
                return "the role's token is not an Ethereum contract in the project's contracts"
            roles.append(("balance", tok["address"], spec["address"]))
        else:
            return f"contract kind {kind} is not a plain supply or balance read"

    def read(block: int):
        tot = 0.0
        for what, token, holder in roles:
            v = eth.total_supply(token, block) if what == "supply" else eth.balance(token, holder, block)
            if v is None:
                return None
            tot += v
        return tot
    return read


# ---------------------------------------------------------------------------------------------------------------
def gap(stored: float, fresh: float) -> float:
    if stored == fresh:
        return 0.0
    base = max(abs(stored), abs(fresh))
    return (stored - fresh) / base if base else 0.0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("db")
    ap.add_argument("--asof", default=None)
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--only", default="defillama,sky_accounting,blockscout_stats,chain")
    ap.add_argument("--max-chain-calls", type=int, default=6000)
    a = ap.parse_args(argv)
    only = set(a.only.split(","))
    sys.path.insert(0, os.path.join(HERE, ".."))
    import config as cfg                                # noqa: PLC0415  (slugs and addresses, as the fetchers read them)
    names = rc.project_names()
    rows = rc.Rows(a.db, names)
    asof = a.asof or rows.last_day(names)
    routes = llama_routes(cfg)
    llama = Llama()
    eth = Eth(cfg.LOG_RPC["ethereum"][0])
    detail, summary = [], []
    sky = None
    for (p, m) in sorted(headline_series(names)):
        last = last_stored(rows, p, m, asof)
        if not last:
            continue
        src = last[-1][2]
        fam = family(src)
        rec = {"project": p, "series": m, "source_family": fam, "last_stored_day": last[-1][0], "days_compared": 0,
               "days_off": 0, "status": "", "note": ""}
        if (dt.date.fromisoformat(asof) - dt.date.fromisoformat(last[-1][0])).days > 45:
            rec.update(status="stale", note="the last stored day is more than 45 days old; series_health.py lists it")
            summary.append(rec)
            continue
        fresh: dict = {}
        if fam == "defillama" and fam in only:
            slug_from_src = src.split(":")[1].split("[")[0] if ":" in src and not src.startswith("defillama_") else None
            route = routes.get((p, m))
            if slug_from_src and route and route[0] != slug_from_src and not slug_from_src.startswith(("in_progress", "dexs", "overview")):
                route = (slug_from_src, route[1])
            if not route:
                rec.update(status="not re-read", note="no DefiLlama route in config for this series")
            else:
                ch = llama.chart(*route)
                if isinstance(ch, str):
                    rec.update(status="read failed", note=f"{host('https://api.llama.fi')} {route[0]} {route[1]}: {ch}")
                else:
                    fresh = {d: (ch[d], None) for d, _v, _s in last if d in ch}
                    rec["note"] = f"api.llama.fi summary/fees/{route[0]} {route[1]}"
        elif fam == "sky_accounting" and fam in only:
            last = last_stored(rows, p, m, asof, 3)
            if sky is None:
                sky = sky_months(last[0][0][:7])
            if isinstance(sky, str) or m not in sky:
                rec.update(status="read failed" if isinstance(sky, str) else "not re-read", note=str(sky)[:80] if isinstance(sky, str) else "")
            else:
                fresh = {d: (sky[m][d[:7]], None) for d, _v, _s in last if d[:7] in sky[m]}
                rec["note"] = "sky.data.blockanalitica.com profit-and-loss items by month"
        elif fam == "blockscout_stats" and fam in only:
            base = _find_base(cfg.PROJECT_BY_NAME[p])
            if not base:
                rec.update(status="not re-read", note="no stats-service base in config")
            else:
                ch = blockscout_fees(base, last[0][0], last[-1][0])
                if isinstance(ch, str):
                    rec.update(status="read failed", note=f"{host(base)}: {ch}")
                else:
                    fresh = {d: (ch[d], None) for d, _v, _s in last if d in ch}
                    rec["note"] = f"{host(base)} stats-service lines/txnsFee"
        elif fam == "chain" and fam in only:
            rd = ("the day's change of a balance; the balance itself is re-read under its own name"
                  if ":delta" in src else chain_reader(eth, cfg.PROJECT_BY_NAME[p].get("contracts") or {}, src))
            if isinstance(rd, str):
                rec.update(status="not re-read", note=rd)
            elif eth.n > a.max_chain_calls:
                rec.update(status="not re-read", note="the call budget of this run was spent")
            else:
                for d, _v, _s in last:
                    b0, b1 = eth.first_block(d), eth.first_block(rc.shift(d, 1))
                    v0 = rd(b0) if b0 else None
                    v1 = rd(b1) if b1 else None
                    if v0 is not None:
                        fresh[d] = (v0, v1)
                rec["note"] = f"{host(eth.url)} eth_call at the day's first block and the next day's"
        elif fam in KEYED:
            rec.update(status="laptop", note=KEYED[fam])
        else:
            rec.update(status="not re-read", note=NOT_REREAD.get(fam, f"no reader for source family {fam!r}"))
        if fresh:
            off = 0
            for d, v, s in last:
                if d not in fresh:
                    detail.append({"project": p, "series": m, "day": d, "stored": v, "fresh": "", "fresh_next_day": "",
                                   "gap_pct": "", "verdict": "the source holds no value for this day"})
                    continue
                f0, f1 = fresh[d]
                g = gap(v, f0)
                g1 = gap(v, f1) if f1 is not None else None
                bad = abs(g) > TOL and (g1 is None or abs(g1) > TOL)
                between = f1 is not None and min(f0, f1) <= v <= max(f0, f1)
                bad = bad and not between
                off += bad
                detail.append({"project": p, "series": m, "day": d, "stored": v, "fresh": f0,
                               "fresh_next_day": "" if f1 is None else f1, "gap_pct": round(100 * g, 3),
                               "verdict": "OFF by more than 2%" if bad else "within 2%"})
            rec.update(days_compared=sum(1 for d, _v, _s in last if d in fresh), days_off=off,
                       status="re-read" if rec["status"] == "" else rec["status"])
        elif rec["status"] == "":
            rec["status"] = "read returned no day"
        summary.append(rec)
        print(f"{p:<13} {m:<42} {rec['status']:<12} compared {rec['days_compared']} off {rec['days_off']} {rec['note'][:70]}",
              flush=True)
    os.makedirs(a.out_dir, exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(os.path.join(a.out_dir, "fresh_read_summary.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(summary[0]))
        w.writeheader()
        w.writerows(summary)
    with open(os.path.join(a.out_dir, "fresh_read_days.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["project", "series", "day", "stored", "fresh", "fresh_next_day", "gap_pct", "verdict"])
        w.writeheader()
        w.writerows(detail)
    with open(os.path.join(a.out_dir, "fresh_read.json"), "w", encoding="utf-8") as fh:
        json.dump({"read_at": stamp, "asof": asof, "tolerance": TOL, "summary": summary, "days": detail}, fh, indent=1)
    counts = {}
    for r in summary:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print("series: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    print(f"days compared {sum(r['days_compared'] for r in summary)}, days off by more than 2%: "
          f"{sum(r['days_off'] for r in summary)}; Ethereum calls {eth.n}")
    for r in detail:
        if r["verdict"].startswith("OFF"):
            print(f"  OFF {r['project']:<13} {r['series']:<40} {r['day']} stored {r['stored']} source {r['fresh']} ({r['gap_pct']:+.2f}%)")
    return 0


def _find_base(p: dict) -> str | None:
    """The Blockscout stats-service base of a project, wherever its config block sits."""
    stack = [p]
    while stack:
        x = stack.pop()
        if isinstance(x, dict):
            b = x.get("blockscout_stats")
            if isinstance(b, dict) and b.get("base"):
                return b["base"]
            stack.extend(v for v in x.values() if isinstance(v, (dict, list, tuple)))
        elif isinstance(x, (list, tuple)):
            stack.extend(v for v in x if isinstance(v, (dict, list, tuple)))
    return None


if __name__ == "__main__":
    sys.exit(main())
