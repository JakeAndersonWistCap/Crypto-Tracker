"""
fetch/wm_stats.py — tier wm_stats: WORLD MOBILE'S OWN STATISTICS API, EACH SERIES CHECKED AGAINST THE CHAIN (R37, Jake
2026-11-30: World Mobile unparked, A2 with an A3 element).

Source: https://stats.worldmobilechain.com/api/v1/ — keyless JSON, every endpoint answered on 2026-11-30 (supply, staking,
buyback, buyback/monthly, buyback/purchases, buyback/wallet, bridges, airnode-payouts, holders, chain). What is stored,
and the chain check each value must pass before it is stored (a failed check stores NOTHING for that series — the
series' day is unknown, never 0, and never the API's figure carried over):

  wm_onchain_supply_tokens        supply.totalOnChains (Base + BNB + Arbitrum + Solana + Cardano WMTx). Base, BNB and
                                  Arbitrum totalSupply (public RPC eth_call) and Cardano asset_info (Koios) must each
                                  equal the API's per-chain figure within CHECK_TOL; Solana is the API's own read.
  wm_staking_other_tokens         supply.locked.totalWmtxLocked = Core + Premier + Vested + Network Builders + Cardano
                                  staking — every WMTx staking programme EXCEPT the two Locked Staking contracts, which
                                  are already locked_tokens (fetch/wm_supply.py). The Base legs are checked against
                                  balanceOf / totalSupply on Base; the Cardano staking leg (~299M, the oracle's
                                  delegation total) has no single address to read and is the API's figure, labelled.
  wm_buyback_held_tokens          WMTX HELD by the issuer's buyback addresses, read ON CHAIN (balanceOf): the buyback
                                  contract 0xDFb7…5BEb on Base and BNB (the API's buyback/purchases contracts — the
                                  bought WMTX stays in it), the buyback wallet 0x0b6e…d8e3 on Base (buyback/wallet) and
                                  the older buyback account 0x202d…1cf2 on Base and BNB (buyback). Circulating, OFF the
                                  free float (issuer-held, config.HELD_BUYBACK_FLOAT).
  wm_buyback_tokens / _usd        WMTX bought per day and its stablecoin cost (buyback/monthly byDay, the buyback
                                  oracle). Checked: the oracle's all-time WMTX equals what the buyback contract holds on
                                  Base + BNB (nothing has left it) within CHECK_TOL.
  wm_staking_reward_outflow_tokens  staking rewards PAID per day: Cardano staking epochs (rewards_amount on the epoch's
                                  payout day) + Core staking periods (the rise of total_paid_rewards_amount over each
                                  ENDED period, dated its last day). Paid from World Mobile treasury wallets — an
                                  OUTFLOW FROM ISSUER HOLDINGS (float pressure), never new issuance.
  wm_staking_rewards_paid_cum_tokens  every staking reward paid to date (Cardano + Core + Premier), a stock.
  wm_airnode_payouts_usd          AirNode operator payouts per month (USD stablecoin, airnode-payouts; the company's own
                                  public API), dated the month's last day, ended months only. The A2 DEMAND-LINE
                                  CANDIDATE — labelled, not wired into any cell (docs/r37_world_mobile.md).
  wm_holders_count                holders.total — the sum of per-network address counts (PARTIAL where a network's read
                                  failed; the failed network is named in the source).
  wm_recovery_mint_tokens         direct mint() calls on Base WMTX (tx sent TO the token, selector 0x40c10f19 — not the
                                  CCIP pool's mints), per complete UTC day scanned; a day scanned with none is a
                                  measured 0. New supply unless matched by burns.
  wm_recovery_burn_tokens         WMTX burned on the deprecated Ethereum contract (Transfer to 0x0) per complete UTC day
                                  scanned — since 2026-10-27 the migration contract 0xfb66…1a78 (holders burn Ethereum
                                  WMTX; Base mints the same amount to the claim contract 0x58f4…84a2).

The recovery scan keeps a cursor (the last complete day scanned) in daily-checks.json; a run scans every complete day
after it (at most RECOVERY_MAX_DAYS a run). `python -m fetch.wm_stats --history 2026-09-30` fills the days from a date
into the store once (the dump's history). User-Agent token-metrics-check/1.0 (fetch.base.Http). Once a day.
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pandas as pd

import check_offline_items as _coi   # the keccak-checked selectors (tests/test_adapters.py)
from .base import Http, point, tidy, today

log = logging.getLogger("token_metrics.fetch.wm_stats")

SOURCE = "wm_stats"
TIER = 2
API = "https://stats.worldmobilechain.com/api/v1"
KOIOS = "https://api.koios.rest/api/v1"
NAME = "World Mobile"
CHECK_TOL = 0.001                    # 0.1%: the API caches for up to 30 min, so a chain read may be a few blocks newer
WMTX_POLICY, WMTX_HEX = "e5a42a1a1d3d1da71b0449663c32798725888d2eb0843c4dabeca05a", "576f726c644d6f62696c65546f6b656e58"
TOKEN = {"base": "0x3e31966d4f81C72D2a55310A6365A56A4393E98D", "bsc": "0xDBB5Cf12408a3Ac17d668037Ce289f9eA75439D7",
         "arbitrum": "0xDBB5Cf12408a3Ac17d668037Ce289f9eA75439D7", "ethereum": "0xDBB5Cf12408a3Ac17d668037Ce289f9eA75439D7"}
API_CHAIN = {"base": "base", "bnb": "bsc", "arbitrum": "arbitrum"}
BUYBACK_CONTRACT = "0xDFb707d783D31C8E91114dE7Af55552e20335BEb"
HELD_ADDRESSES = (("base", BUYBACK_CONTRACT), ("bsc", BUYBACK_CONTRACT),
                  ("base", "0x0b6e6E040dB8b03BFd82ec7B1b2F9A23A03ad8e3"),
                  ("base", "0x202dB9EE2d891E85880AB3e6eaEf5Ba6DaB81cf2"),
                  ("bsc", "0x202dB9EE2d891E85880AB3e6eaEf5Ba6DaB81cf2"))
# the Base legs of totalWmtxLocked: (API key, how to read it on Base)
STAKING_BASE_LEGS = (("coreStaking", "balance", "0x19705b7ef300ee4fe8da322038ca3e7871d66b8c"),
                     ("premierStaking", "balance", "0xD06977E1DBf5642C74C297ECd3AF2B9b0d5e6795"),
                     ("networkBuilders", "balance", "0x4cA424ca4D58AE133c3Bc35fe5d4FA06e2857962"),
                     ("vestedStaking", "supply", "0x54a04A316E2b74E7fcD562546b7D03D576F6FEF8"))
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO_TOPIC = "0x" + "0" * 64
MINT_SELECTOR = _coi.SEL_MINT_ADDRESS_UINT          # mint(address,uint256), keccak-checked in check_offline_items
LOG_STEP = {"base": 50_000, "ethereum": 10_000}    # the public RPCs' getLogs block-range limits (publicnode)
RECOVERY_MAX_DAYS = 3
DECIMALS = 6
METRICS = ("wm_onchain_supply_tokens", "wm_staking_other_tokens", "wm_buyback_held_tokens", "wm_buyback_tokens",
           "wm_buyback_usd", "wm_staking_reward_outflow_tokens", "wm_staking_rewards_paid_cum_tokens",
           "wm_airnode_payouts_usd", "wm_holders_count", "wm_recovery_mint_tokens", "wm_recovery_burn_tokens")


def _within(a: float, b: float) -> bool:
    return abs(a - b) <= CHECK_TOL * max(abs(a), abs(b), 1.0)


class WmStats:
    def __init__(self, http: Http | None = None, daily=None, rpc=None, budget_s: float = 110.0):
        self.http = http or Http(min_interval=0.5, timeout=60)
        if daily is None:
            from .logcache import DailyChecks
            daily = DailyChecks()
        self.daily = daily
        self._rpc = rpc                                    # (chain, method, params) -> result; tests inject one
        self._rpc_http = None
        self.budget_s = budget_s

    # ---------------------------------------------------------------- reads
    def api(self, path: str) -> dict:
        d = self.http.get(f"{API}/{path}")
        if not isinstance(d, dict):
            raise RuntimeError(f"{path}: not a JSON object")
        return d

    def rpc(self, chain: str, method: str, params: list):
        if self._rpc is not None:
            return self._rpc(chain, method, params)
        from .chain import redact_urls, rpc_endpoints  # noqa: PLC0415
        if self._rpc_http is None:                   # one quick try per endpoint, then the next (no long backoffs)
            self._rpc_http = Http(retries=1, timeout=45)
        errs = []
        for url in rpc_endpoints(chain):
            try:
                r = self._rpc_http.post(url, json_body={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
                if isinstance(r, dict) and "result" in r:
                    return r["result"]
                errs.append(str((r or {}).get("error"))[:80])
            except Exception as e:  # noqa: BLE001
                errs.append(redact_urls(e)[:80])
        raise RuntimeError(f"{chain} {method}: " + "; ".join(errs))

    def erc20(self, chain: str, token: str, holder: str | None = None) -> float:
        data = (_coi.SEL_BALANCE_OF + holder.lower()[2:].rjust(64, "0")) if holder else _coi.SEL_TOTAL_SUPPLY
        return int(self.rpc(chain, "eth_call", [{"to": token, "data": data}, "latest"]), 16) / 10 ** DECIMALS

    def cardano_supply(self) -> float:
        rows = self.http.post(f"{KOIOS}/asset_info", json_body={"_asset_list": [[WMTX_POLICY, WMTX_HEX]]})
        if not rows:
            raise RuntimeError("Koios asset_info answered nothing")
        return int(rows[0]["total_supply"]) / 10 ** DECIMALS

    # ---------------------------------------------------------------- series
    def supply(self) -> tuple[float, str]:
        d = self.api("supply")
        chains = {c["key"]: c for c in d.get("chains") or []}
        bad, checked = [], []
        for key, chain in API_CHAIN.items():
            c = chains.get(key) or {}
            if c.get("status") != "ok" or c.get("supply") is None:
                bad.append(f"{key}: API status {c.get('status')}")
                continue
            v = self.erc20(chain, TOKEN[chain])
            (checked if _within(v, float(c["supply"])) else bad).append(f"{key} API {float(c['supply']):,.2f} chain {v:,.2f}")
        c = chains.get("cardano") or {}
        v = self.cardano_supply()
        (checked if c.get("supply") is not None and _within(v, float(c["supply"])) else bad).append(
            f"cardano API {c.get('supply')} Koios {v:,.2f}")
        if (chains.get("solana") or {}).get("status") != "ok":
            bad.append("solana: API status not ok")
        if bad:
            raise RuntimeError("chain check failed: " + "; ".join(bad))
        return float(d["totalOnChains"]), "checked: " + "; ".join(checked) + "; solana = the API's own read"

    def staking_other(self, d: dict | None = None) -> tuple[float, str]:
        lk = (d or self.api("supply")).get("locked") or {}
        legs = ("coreStaking", "premierStaking", "networkBuilders", "vestedStaking", "cardanoStaking")
        if any(lk.get(k) is None for k in legs) or lk.get("totalWmtxLocked") is None:
            raise RuntimeError("supply.locked: a staking leg is missing")
        tot = float(lk["totalWmtxLocked"])
        if not _within(tot, sum(float(lk[k]) for k in legs)):
            raise RuntimeError(f"totalWmtxLocked {tot:,.2f} is not the sum of its legs")
        bad, ok = [], []
        for key, how, addr in STAKING_BASE_LEGS:
            v = self.erc20("base", addr) if how == "supply" else self.erc20("base", TOKEN["base"], addr)
            (ok if _within(v, float(lk[key])) else bad).append(f"{key} API {float(lk[key]):,.2f} chain {v:,.2f}")
        if bad:
            raise RuntimeError("chain check failed: " + "; ".join(bad))
        return tot, ("checked on Base: " + "; ".join(ok) + f"; cardanoStaking {float(lk['cardanoStaking']):,.2f} = the "
                     "oracle's Cardano delegation total, not chain-checked (no single address)")

    def held(self) -> tuple[float, str]:
        parts = []
        for chain, addr in HELD_ADDRESSES:
            parts.append((chain, addr, self.erc20(chain, TOKEN[chain], addr)))
        return sum(v for _c, _a, v in parts), "; ".join(f"{c}:{a[:6]}…{a[-4:]} {v:,.2f}" for c, a, v in parts)

    def buybacks(self) -> tuple[list, list, str]:
        d = self.api("buyback/monthly")
        if d.get("status") not in ("confirmed", "ok"):
            raise RuntimeError(f"buyback/monthly status {d.get('status')}")
        days = d.get("byDay") or []
        tok = [(r["day"], float(r["wmtx"])) for r in days if r.get("wmtx") is not None]
        usd = [(r["day"], float(r["usd"])) for r in days if r.get("usd") is not None]
        total = float((d.get("total") or {}).get("wmtx") or 0.0)
        inside = self.erc20("base", TOKEN["base"], BUYBACK_CONTRACT) + self.erc20("bsc", TOKEN["bsc"], BUYBACK_CONTRACT)
        if not _within(sum(v for _d, v in tok), total):
            raise RuntimeError("buyback/monthly byDay does not sum to its total")
        if not _within(inside, total):
            raise RuntimeError(f"chain check failed: oracle all-time {total:,.2f} WMTX, buyback contract holds "
                               f"{inside:,.2f} on Base + BNB")
        return tok, usd, f"checked: oracle all-time {total:,.6f} = held in 0xDFb7…5BEb on Base + BNB {inside:,.6f}"

    def rewards(self) -> tuple[list, float, str]:
        d = self.api("staking")
        ev: dict = {}
        for e in (d.get("cardano") or {}).get("epochs") or []:
            if e.get("rewards_amount") and e.get("first_date"):
                day = str(e["first_date"])[:10]
                ev[day] = ev.get(day, 0.0) + float(e["rewards_amount"])
        prev = 0.0
        for p in sorted((d.get("core") or {}).get("periods") or [], key=lambda p: p["period_index"]):
            cum = float(p.get("total_paid_rewards_amount") or 0.0)
            if p.get("is_period_ended"):
                day = str(datetime.fromtimestamp(int(p["period_end"]), tz=timezone.utc).date())
                ev[day] = ev.get(day, 0.0) + (cum - prev)
                prev = cum
        cum = sum(float((d.get(k) or {}).get("total_paid_rewards") or 0.0) for k in ("cardano", "core", "premier"))
        return sorted(ev.items()), cum, ("Cardano staking epochs (rewards_amount, payout day) + Core staking ended "
                                         "periods (rise of total_paid_rewards_amount); Premier has only a cumulative")

    def airnode(self) -> list:
        d = self.api("airnode-payouts")
        if d.get("status") != "ok":
            raise RuntimeError(f"airnode-payouts status {d.get('status')}")
        this_month = str(today().date())[:7]
        out = []
        for m in d.get("months") or []:
            if m.get("usd") is None or m["month"] >= this_month:
                continue
            end = (pd.Timestamp(m["month"] + "-01") + pd.offsets.MonthEnd(0)).date()
            out.append((str(end), float(m["usd"])))
        return out

    def holders(self) -> tuple[float, str]:
        d = self.api("holders")
        failed = [n["chain"] for n in d.get("byNetwork") or [] if n.get("status") != "ok"]
        return float(d["total"]), ("PARTIAL — not counted: " + ", ".join(failed)) if failed else "all networks"

    # ---------------------------------------------------------------- recovery mints and burns
    def _ts(self, chain: str, n: int) -> int:
        return int(self.rpc(chain, "eth_getBlockByNumber", [hex(n), False])["timestamp"], 16)

    def _block_at(self, chain: str, ts: int) -> int:
        """The first block with timestamp >= ts: interpolation on the block times (Base's block time changed in
        2026-11, so no constant is assumed), then bisection inside the bracket it finds."""
        hi = int(self.rpc(chain, "eth_blockNumber", []), 16)
        t_hi = self._ts(chain, hi)
        if t_hi < ts:
            return hi + 1
        lo = max(1, hi - 200_000)
        t_lo = self._ts(chain, lo)
        while t_lo >= ts and lo > 1:                     # widen down until the bracket holds ts
            lo, hi, t_hi = max(1, lo - 2 * (hi - lo)), lo, t_lo
            t_lo = self._ts(chain, lo)
        for k in range(80):
            if hi - lo <= 1:
                break
            m = (lo + int((ts - t_lo) * (hi - lo) / max(1, t_hi - t_lo))) if k % 2 == 0 else (lo + hi) // 2
            m = min(hi - 1, max(lo + 1, m))
            t_m = self._ts(chain, m)
            if t_m < ts:
                lo, t_lo = m, t_m
            else:
                hi, t_hi = m, t_m
        return hi

    def _logs(self, chain: str, addr: str, topics: list, a: int, b: int) -> list:
        step = LOG_STEP[chain]
        spans = [(x, min(b, x + step - 1)) for x in range(a, b + 1, step)]

        def one(s):
            return self.rpc(chain, "eth_getLogs", [{"address": addr, "topics": topics, "fromBlock": hex(s[0]),
                                                    "toBlock": hex(s[1])}])
        with ThreadPoolExecutor(6) as ex:
            return [x for r in ex.map(one, spans) for x in r]

    def recovery_days(self, days: list[str]) -> tuple[dict, dict, str]:
        """({day: Base direct mints}, {day: Ethereum burns}, detail) for complete UTC days (one contiguous range,
        scanned once; every day in it is measured — a day with no event is 0)."""
        t0 = int(pd.Timestamp(days[0], tz="UTC").timestamp())
        t1 = int(pd.Timestamp(days[-1], tz="UTC").timestamp()) + 86400
        mints, burns = {d: 0.0 for d in days}, {d: 0.0 for d in days}

        def day_of(chain, blk):
            ts = int(self.rpc(chain, "eth_getBlockByNumber", [blk, False])["timestamp"], 16)
            return str(datetime.fromtimestamp(ts, tz=timezone.utc).date())

        a, b = self._block_at("base", t0), self._block_at("base", t1) - 1
        for lg in self._logs("base", TOKEN["base"], [TRANSFER, ZERO_TOPIC], a, b):
            tx = self.rpc("base", "eth_getTransactionByHash", [lg["transactionHash"]])
            if (tx.get("to") or "").lower() == TOKEN["base"].lower() and tx.get("input", "")[:10] == MINT_SELECTOR:
                mints[day_of("base", lg["blockNumber"])] += int(lg["data"], 16) / 10 ** DECIMALS
        ea, eb = self._block_at("ethereum", t0), self._block_at("ethereum", t1) - 1
        for lg in self._logs("ethereum", TOKEN["ethereum"], [TRANSFER, None, ZERO_TOPIC], ea, eb):
            burns[day_of("ethereum", lg["blockNumber"])] += int(lg["data"], 16) / 10 ** DECIMALS
        return mints, burns, f"base blocks {a}-{b}, ethereum blocks {ea}-{eb}"

    # ---------------------------------------------------------------- the tier
    def run(self, projects: list[dict], window_days, out):
        if not any(p["name"] == NAME for p in projects):
            return
        day, key = str(today().date()), f"{SOURCE}:{NAME}"
        if not self.daily.due(key, day):
            for m in METRICS:
                out.mark_current(SOURCE, NAME, m, f"{m}: read today already", TIER)
            return
        failed = False

        def stock(metric, fn, label):
            nonlocal failed
            try:
                v, how = fn()
            except Exception as e:  # noqa: BLE001
                from .chain import redact_urls  # noqa: PLC0415
                out.fail(SOURCE, NAME, f"{metric}: {redact_urls(e)[:300]}", TIER)
                failed = True
                return
            out.add(point(NAME, metric, v, f"{SOURCE}:{label}", TIER), SOURCE, NAME, f"{metric}: {v:,.2f} ({how})"[:480],
                    TIER)

        def series(metric, rows, label, msg=""):
            df = tidy(rows, NAME, metric, f"{SOURCE}:{label}", TIER)
            out.add(df, SOURCE, NAME, f"{metric}: {len(df)} rows {msg}"[:480], TIER)

        import config  # noqa: PLC0415
        api_ok = bool(getattr(config, "WM_STATS_API_ALLOWED", False))
        if not api_ok:
            # R37b (Jake 2026-12-01): the API stays off (robots.txt disallows /api/) and World Mobile is built from the
            # chain by fetch/wm_chain.py (tier wm_chain) — the active path; this tier reads nothing while the switch is off
            for m in METRICS:
                out.mark_current(SOURCE, NAME, m, f"{m}: not read here — config.WM_STATS_API_ALLOWED is off "
                                                  "(robots.txt disallows /api/); World Mobile is built from the chain "
                                                  "(tier wm_chain)", TIER)
            return
        stock("wm_buyback_held_tokens", self.held, "chain:balanceOf(buyback contract 0xDFb7 base+bsc, wallet 0x0b6e, "
                                                   "account 0x202d base+bsc)")
        if not api_ok:     # robots.txt disallows /api/ — the switch is Jake's (config.WM_STATS_API_ALLOWED)
            for m in METRICS:
                if m not in ("wm_buyback_held_tokens", "wm_recovery_mint_tokens", "wm_recovery_burn_tokens"):
                    out.mark_current(SOURCE, NAME, m, f"{m}: not read — config.WM_STATS_API_ALLOWED is off "
                                                      "(robots.txt disallows /api/)", TIER)
        else:
            stock("wm_onchain_supply_tokens", self.supply, "supply.totalOnChains[chain-checked]")
            stock("wm_staking_other_tokens", self.staking_other, "supply.locked.totalWmtxLocked[Base legs chain-checked]")
            stock("wm_holders_count", self.holders, "holders.total")
        for metric, fn in ((("buyback", self.buybacks), ("rewards", self.rewards), ("airnode", self.airnode))
                           if api_ok else ()):
            try:
                r = fn()
            except Exception as e:  # noqa: BLE001
                from .chain import redact_urls  # noqa: PLC0415
                out.fail(SOURCE, NAME, f"{metric}: {redact_urls(e)[:300]}", TIER)
                failed = True
                continue
            if metric == "buyback":
                tok, usd, how = r
                series("wm_buyback_tokens", tok, "buyback/monthly.byDay.wmtx[chain-checked]", how)
                series("wm_buyback_usd", usd, "buyback/monthly.byDay.usd", how)
            elif metric == "rewards":
                ev, cum, how = r
                series("wm_staking_reward_outflow_tokens", ev, "staking[cardano.epochs+core.periods]", how)
                out.add(point(NAME, "wm_staking_rewards_paid_cum_tokens", cum, f"{SOURCE}:staking.total_paid_rewards"
                              "[cardano+core+premier]", TIER), SOURCE, NAME, f"wm_staking_rewards_paid_cum_tokens: "
                        f"{cum:,.2f}", TIER)
            else:
                series("wm_airnode_payouts_usd", r, "airnode-payouts.months[ended]", "A2 demand-line candidate")
        failed = self.recovery(out) or failed
        if not failed:
            self.daily.done(key, day)

    def recovery(self, out, since: str | None = None, max_days: int = RECOVERY_MAX_DAYS) -> bool:
        """Scan every complete UTC day after the cursor (or from `since`); True when a day failed."""
        ckey = f"{SOURCE}:{NAME}:recovery_scanned_to"
        last = since and str((pd.Timestamp(since) - timedelta(days=1)).date()) or self.daily.get(ckey)
        yday = str((today() - timedelta(days=1)).date())
        if not last:
            last = str((today() - timedelta(days=2)).date())
        days = [str(d.date()) for d in pd.date_range(pd.Timestamp(last) + timedelta(days=1), yday)][:max_days]
        if not days:
            for m in ("wm_recovery_mint_tokens", "wm_recovery_burn_tokens"):
                out.mark_current(SOURCE, NAME, m, f"{m}: every complete day scanned (to {last})", TIER)
            return False
        try:
            m, b, how = self.recovery_days(days)
        except Exception as e:  # noqa: BLE001 — no day of the range is stored: unknown, never 0
            from .chain import redact_urls  # noqa: PLC0415
            out.fail(SOURCE, NAME, f"wm_recovery_*: {days[0]}..{days[-1]}: {redact_urls(e)[:300]}", TIER)
            return True
        out.add(tidy(sorted(m.items()), NAME, "wm_recovery_mint_tokens", f"{SOURCE}:chain:base:mint()[tx to token, "
                     f"{MINT_SELECTOR}]", TIER), SOURCE, NAME,
                f"wm_recovery_mint_tokens: {len(m)} days, {sum(m.values()):,.2f} ({how})", TIER)
        out.add(tidy(sorted(b.items()), NAME, "wm_recovery_burn_tokens", f"{SOURCE}:chain:ethereum:Transfer(to 0x0)",
                     TIER), SOURCE, NAME, f"wm_recovery_burn_tokens: {len(b)} days, {sum(b.values()):,.2f}", TIER)
        self.daily.set(ckey, days[-1])
        return False


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    # One read into the store the run uses ($TOKEN_METRICS_DB), through the run's own collector and upsert:
    #   python -m fetch.wm_stats --history 2026-09-30     (recovery mints / burns from that day, once)
    import argparse

    import store
    from .base import FetchOutput

    ap = argparse.ArgumentParser(description="World Mobile stats API + chain checks: one read into the store")
    ap.add_argument("--history", metavar="YYYY-MM-DD", help="scan recovery mints / burns from this day (once)")
    a = ap.parse_args()
    res = FetchOutput()
    w = WmStats()
    if a.history:
        w.recovery(res, since=a.history, max_days=400)
    w.run([{"name": NAME}], None, res)
    for e in res.log:
        print(e.status, e.message[:200])
    print("rows stored:", store.Store().upsert(res.frame()))


