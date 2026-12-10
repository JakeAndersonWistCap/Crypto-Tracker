"""
fetch/xref.py — INDEPENDENT REFERENCES for the Credibility tab (Jake, 2026-10-05).

Figures from sources OTHER than the one each headline is read from, stored under their own metrics
so build_workbook.write_credibility can set them beside our figure. None of them feeds a headline.

  price_usd_coinbase   Coinbase Exchange public market data, one daily candle per UTC day:
                         GET https://api.exchange.coinbase.com/products/{SYMBOL}-USD/candles
                             ?granularity=86400&start=<ISO>&end=<ISO>
                         -> [[time, low, high, open, close, volume], ...]   (time = the day's start, unix s)
                       The OPEN of day D is the price at D 00:00 UTC — the instant CoinGecko's daily
                       market_chart point for D is stamped — so the two compare on the same instant.
                       An exchange price: independent of CoinGecko's aggregate. A product that does not
                       exist answers HTTP 404; it is remembered as NOT LISTED and re-tried weekly.
  price_usd_llama      DefiLlama's coins API, one point per UTC day at 00:00, for the token's VERIFIED
                       chain:address (config contracts) — the second price source for every project, and the
                       only one where no Coinbase product is declared:
                         GET https://coins.llama.fi/chart/{keys}?start=<unix>&span=<days>&period=1d&searchWidth=600
                         -> {"coins": {"<key>": {"prices": [{"timestamp", "price"}], "symbol", "confidence"}}}
                       A point more than 10 minutes from 00:00 is dropped (searchWidth 600 s). Where no
                       address is on file (native coins) the key is coingecko:<id> — CoinGecko's own price
                       relayed, so that row is FRESH-only, never a PASS.
  price_usd_coinbase_at / price_usd_llama_at   (PR1.S7, Jake 2026-11-05) THE REFERENCE AT THE INSTANT OF OUR SPOT:
                       a price_usd row read during its own day is the run's spot at its fetch time (18:42 UTC, say),
                       not a 00:00 point, and compared with a daily OPEN it showed false gaps up to 13%. For each such
                       row of the last week, the reference read AT that instant: the OPEN of Coinbase's 1-minute
                       candle holding it (granularity=60) and DefiLlama's historical price within 600 s
                       (coins.llama.fi/prices/historical/<unix>/<key>?searchWidth=600), stamped "@<UTC instant>" in
                       the source (credibility.same_instant matches on it). Read once per instant.
  staking_apr_lido     Lido's stETH APR, 7-day simple moving average, as a FRACTION:
                         GET https://eth-api.lido.fi/v1/protocol/steth/apr/sma
                         -> {"data": {"aprs": [{"timeUnix", "apr"}, ...], "smaApr": <percent>}, "meta": {...}}
                       NET of Lido's 10% protocol fee — labelled as Lido's, and grossed up (/0.9) only
                       on the Credibility row that compares it with the network's staking yield.

POLITE: robots.txt per host (the pipeline's RFC 9309 reader), once a day per reference (DailyChecks),
an honest User-Agent, ~1 request a second. The first read takes `days` of candles, later runs a week.
"""
from __future__ import annotations

import logging

import pandas as pd

import config
from .base import Http, catch_up_owed, tidy, today

log = logging.getLogger("token_metrics.fetch.xref")


def owed_days(name: str, metric: str) -> set:
    """P5-1.11: the catch-up's owed days for the series as day Timestamps (fetch.base.catch_up_owed)."""
    return {pd.Timestamp(d) for d in catch_up_owed(name, metric)}

SOURCE = "xref"
TIER = 1
COINBASE = "https://api.exchange.coinbase.com/products/{product}/candles"
LLAMA_CHART = "https://coins.llama.fi/chart/{keys}"
LLAMA_MAX_POINTS = 500          # coins.llama.fi refuses a chart request over 500 points (coins x days), HTTP 400
COINBASE_MAX_CANDLES = 300      # Coinbase Exchange serves up to 300 candles per request
LIDO_SMA = "https://eth-api.lido.fi/v1/protocol/steth/apr/sma"
LLAMA_HIST = "https://coins.llama.fi/prices/historical/{ts}/{key}"
AT_DAYS = 7                     # PR1.S7: the spots of the last week are read at their instant


class CrossRefs:
    SOURCE = SOURCE
    TIER = TIER

    def __init__(self, http: Http | None = None, daily=None, robots=None, stored_long=None, **_ignored):
        self.http = http or Http(min_interval=1.0, retries=2)
        self.stored_long = stored_long
        if daily is None:
            from .logcache import DailyChecks
            daily = DailyChecks()
        self.daily = daily
        if robots is None:
            from .scrape import robots_verdict
            robots = robots_verdict
        self.robots = robots

    def run(self, projects: list[dict], window_days, out):
        spec = config.CREDIBILITY_XREF
        day = str(today().date())
        names = set(config.CREDIBILITY_PROJECTS)
        mine = [p for p in projects if p["name"] in names]
        for p in mine:
            # ONLY A DECLARED PRODUCT (Jake's credibility run, 2026-10-05): "<SYMBOL>-USD" can be another
            # asset with the same ticker — Fluid read 22% off CoinGecko on the guessed FLUID-USD.
            if (spec.get("coinbase_product") or {}).get(p["name"]):
                self._coinbase(p, spec, day, out)
            if p["name"] in spec.get("lido_apr_projects", ()):
                self._lido(p, day, out)
        if mine:
            # R21 (Jake 2026-11-25: "coins.llama.fi: remove it from the price cross-check; it asks for 50-minute
            # waits"): DefiLlama's coins API (price_usd_llama / price_usd_llama_at) is no longer read here; the second
            # price source is on chain (fetch/price_onchain.py, tier xref_onchain) or Coinbase. The stored rows stay
            # (price_usd's declared older leg reads them: build_workbook._price_history_views).
            self._at_spot(mine, spec, out)

    # ------------------------------------------------------------------ PR1.S7: the reference at our spot's instant
    def spot_instants(self, name: str) -> list[tuple]:
        """[(day, UTC instant)] of our price_usd rows of the last AT_DAYS read DURING their own day (a spot), that hold
        no reference at that instant yet."""
        sl = self.stored_long
        if sl is None or getattr(sl, "empty", True) or "fetched_at" not in sl:
            return []
        g = sl[(sl["project"] == name) & (sl["metric"] == "price_usd")]
        have = sl[(sl["project"] == name) & sl["metric"].isin(("price_usd_coinbase_at", "price_usd_llama_at"))]
        done = {(str(d)[:10], m) for d, m, src in zip(have["date"], have["metric"], have["source"].astype(str))
                if "@" in src}
        lo = today().normalize() - pd.Timedelta(days=AT_DAYS)
        out = []
        for d, f in zip(pd.to_datetime(g["date"]).dt.normalize(),
                        pd.to_datetime(g["fetched_at"], errors="coerce", utc=True).dt.tz_localize(None)):
            if f is pd.NaT or f != f or f.normalize() != d or d < lo:
                continue
            if (str(d.date()), "price_usd_coinbase_at") in done:
                continue
            out.append((d, f))
        return sorted(out)

    def _at_spot(self, projects: list[dict], spec: dict, out) -> None:
        for p in projects:
            name = p["name"]
            product = (spec.get("coinbase_product") or {}).get(name)
            if not product:
                continue                    # R21: no DefiLlama read at the instant; the on-chain tier reads its own
            for d, inst in self.spot_instants(name):
                self._coinbase_at(p, product, d, inst, out)

    def _coinbase_at(self, p: dict, product: str, day, inst, out) -> None:
        name = p["name"]
        url = COINBASE.format(product=product)
        ok, why = self.robots(url)
        if not ok:
            out.fail(SOURCE, name, f"price_usd_coinbase_at: robots.txt disallows {url} ({why})", TIER)
            return
        minute = inst.floor("min")
        try:
            body = self.http.get(url, params={"granularity": 60, "start": minute.isoformat(),
                                              "end": (minute + pd.Timedelta(seconds=60)).isoformat()})
        except Exception as e:  # noqa: BLE001
            out.fail(SOURCE, name, f"price_usd_coinbase_at: {product} at {minute}: {e}", TIER)
            return
        t0 = int(minute.timestamp())
        hit = [c for c in body if isinstance(c, (list, tuple)) and len(c) >= 6 and int(c[0]) == t0] \
            if isinstance(body, list) else []
        if not hit:
            out.fail(SOURCE, name, f"price_usd_coinbase_at: no 1-minute candle of {product} at {minute} UTC", TIER)
            return
        stamp = minute.strftime("%Y-%m-%dT%H:%M:%SZ")
        frame = tidy([(day, float(hit[0][3]))], name, "price_usd_coinbase_at", f"coinbase_exchange:{product}:open@{stamp}",
                     TIER)
        out.add(frame, SOURCE, name, f"price_usd_coinbase_at: {product} 1-minute OPEN at {stamp} (our spot's instant)",
                TIER)

    def _llama_at(self, p: dict, day, inst, out) -> None:
        name = p["name"]
        key = self.llama_key(p)[0]
        ts = int(inst.timestamp())
        url = LLAMA_HIST.format(ts=ts, key=key)
        ok, why = self.robots(url)
        if not ok:
            out.fail(SOURCE, name, f"price_usd_llama_at: robots.txt disallows coins.llama.fi ({why})", TIER)
            return
        try:
            body = self.http.get(url, params={"searchWidth": 600})
        except Exception as e:  # noqa: BLE001
            out.fail(SOURCE, name, f"price_usd_llama_at: {key} at {inst}: {e}", TIER)
            return
        c = ((body or {}).get("coins") or {}).get(key) if isinstance(body, dict) else None
        if not isinstance(c, dict) or c.get("price") is None or abs(int(c.get("timestamp") or 0) - ts) > 600:
            out.fail(SOURCE, name, f"price_usd_llama_at: no DefiLlama price for {key} within 600 s of {inst} UTC", TIER)
            return
        stamp = pd.Timestamp(int(c["timestamp"]), unit="s").strftime("%Y-%m-%dT%H:%M:%SZ")
        frame = tidy([(day, float(c["price"]))], name, "price_usd_llama_at", f"defillama_coins:{key}@{stamp}", TIER)
        out.add(frame, SOURCE, name, f"price_usd_llama_at: {key} at {stamp} (our spot's instant)", TIER)

    # ------------------------------------------------------------------ Coinbase candles
    def _coinbase(self, p: dict, spec: dict, day: str, out) -> None:
        name = p["name"]
        product = spec["coinbase_product"][name]
        key = f"xref:coinbase:{product}"
        absent = self.daily.get(f"{key}:absent")
        if absent and (pd.Timestamp(day) - pd.Timestamp(absent)).days < 7:
            out.skipped(SOURCE, name, f"price_usd_coinbase: {product} not listed on Coinbase Exchange "
                                      f"(HTTP 404 on {absent}; re-tried weekly)", TIER)
            return
        if not self.daily.due(key, day):
            out.mark_current(SOURCE, name, "price_usd_coinbase", f"price_usd_coinbase: {product} read today already",
                             TIER)
            return
        url = COINBASE.format(product=product)
        ok, why = self.robots(url)
        if not ok:
            out.fail(SOURCE, name, f"price_usd_coinbase: robots.txt disallows {url} ({why})", TIER)
            return
        days = int(spec.get("days", 30)) if not self.daily.ever(key) else 7
        # Q0 ONCE (Jake's run 2026-10-09 11:41, 3a: Coinbase had AERO only from 2026-09-06 — the first read asked 30
        # days). One request of `history_days` candles (Coinbase serves up to 300 per request); a first candle later than
        # asked means the product did not trade before it, and the log says so.
        hist_key = f"{key}:history"
        hist = int(spec.get("history_days", 100))
        backfill = not self.daily.ever(hist_key)
        if backfill:
            days = max(days, hist)
        end = today().normalize() + pd.Timedelta(days=1)
        routine_start = end - pd.Timedelta(days=days)
        # P5-1.11: the catch-up's owed days (fetch.base.catch_up_owed) widen the one request — Coinbase serves up to
        # 300 daily candles per request — and only the routine days and the owed days are kept (never an overwrite)
        owed = owed_days(name, "price_usd_coinbase")
        if owed and not backfill:
            days = min(COINBASE_MAX_CANDLES, max(days, (end - min(owed)).days))
        start = end - pd.Timedelta(days=days)
        try:
            body = self.http.get(url, params={"granularity": 86400, "start": start.isoformat(),
                                              "end": end.isoformat()})
        except Exception as e:  # noqa: BLE001 — a 404 is an answer: not listed
            if "404" in str(e) or "NotFound" in str(e):
                self.daily.set(f"{key}:absent", day)
                out.skipped(SOURCE, name, f"price_usd_coinbase: {product} not listed on Coinbase Exchange "
                                          f"(HTTP 404) — the price row uses its fallback reference", TIER)
                return
            out.fail(SOURCE, name, f"price_usd_coinbase: {product}: {e}", TIER)
            return
        rows = self.parse_candles(body)
        if isinstance(rows, str):
            out.fail(SOURCE, name, f"price_usd_coinbase: {product}: {rows}", TIER)
            return
        # R42g (Jake 2026-12-07): Coinbase answers a request whose `end` is in the future with PLACEHOLDER candles for the
        # buckets that have not started — volume 0 and open = high = low = close = the last close (read 2026-12-07 11:53
        # UTC: PLUME-USD 2026-12-08 and 12-09, each 0.00841, volume 0). A day that has not begun has no open; its row was
        # stored under tomorrow's date and, never overwritten, would have stood for that day's real open. Only buckets
        # that have started (on or before today, UTC) are kept.
        future = [d for d, _v in rows if d > today().normalize()]
        rows = [(d, v) for d, v in rows if d <= today().normalize()]
        if owed and not backfill:
            rows = [(d, v) for d, v in rows if d >= routine_start or d in owed]
        frame = tidy(rows, name, "price_usd_coinbase", f"coinbase_exchange:{product}:open", TIER)
        listed = ""
        if backfill and rows:
            first = rows[0][0]
            listed = (f"; HISTORY: asked from {start.date()}, first candle {first.date()}"
                      + (f" — {product} did not trade on Coinbase Exchange before {first.date()}"
                         if first > start + pd.Timedelta(days=1) else " — the whole range is served"))
        dropped = (f"; {len(future)} future placeholder candle(s) not stored ({', '.join(str(d.date()) for d in future)})"
                   if future else "")
        out.add(frame, SOURCE, name, f"price_usd_coinbase: {len(rows)} day(s) of {product} daily OPEN{listed}{dropped}",
                TIER)
        self.daily.done(key, day)
        if backfill:
            self.daily.done(hist_key, day)

    @staticmethod
    def parse_candles(body) -> list[tuple] | str:
        """[(day, open)] from Coinbase Exchange daily candles, or why they are refused."""
        if not isinstance(body, list):
            return f"not a list of candles ({type(body).__name__}: {str(body)[:120]})"
        rows = []
        for c in body:
            if not isinstance(c, (list, tuple)) or len(c) < 6:
                return f"a candle that is not [time, low, high, open, close, volume]: {str(c)[:80]}"
            t, opn = int(c[0]), float(c[3])
            if t % 86400:
                return f"a candle that does not start at 00:00 UTC (time {t})"
            rows.append((pd.Timestamp(t, unit="s"), opn))
        return sorted(rows)

    # ------------------------------------------------------------------ DefiLlama coins
    @staticmethod
    def llama_key(p: dict) -> tuple[str, bool]:
        """(coins key, independent?) — the token's verified chain:address where config has one, else
        coingecko:<id> (CoinGecko's own price relayed: not independent). R45f: a declared llama_key_handover
        (Aerodrome's merged token from the 2026-10-22 cutover; config series_handover price_usd_llama) gives its
        later key."""
        ho = p.get("llama_key_handover") or {}
        if ho.get("to"):
            return ho["to"], True
        cs = p.get("contracts") or {}
        for c in (cs.values() if isinstance(cs, dict) else cs):
            if isinstance(c, dict) and c.get("kind") == "erc20_total_supply" and c.get("verified") \
                    and c.get("expected_symbol", p.get("symbol")) == p.get("symbol") and c.get("address"):
                return f"{c.get('chain', 'ethereum')}:{c['address'].lower()}", True
        return f"coingecko:{p['coingecko_id']}", False

    @staticmethod
    def parse_chart(pts: list) -> list[tuple]:
        """[(day, price)] from a coins.llama.fi chart's points: only those within 10 minutes of 00:00 UTC (never
        compared with CoinGecko's 00:00 otherwise)."""
        rows = []
        for pt in pts:
            t = int(pt.get("timestamp") or 0)
            d = pd.Timestamp(t, unit="s")
            mid = d.normalize()
            off = min(abs((d - mid).total_seconds()), abs((mid + pd.Timedelta(days=1) - d).total_seconds()))
            if off > 600 or pt.get("price") is None:
                continue
            rows.append((mid if (d - mid).total_seconds() <= 600 else mid + pd.Timedelta(days=1), float(pt["price"])))
        return rows

    def _llama(self, projects: list[dict], spec: dict, day: str, out) -> None:
        key = "xref:llama_prices"
        if not self.daily.due(key, day):
            for p in projects:
                out.mark_current(SOURCE, p["name"], "price_usd_llama", "price_usd_llama: read today already", TIER)
            return
        ok, why = self.robots(LLAMA_CHART.format(keys="x"))
        if not ok:
            for p in projects:
                out.fail(SOURCE, p["name"], f"price_usd_llama: robots.txt disallows coins.llama.fi ({why})", TIER)
            return
        keys = {self.llama_key(p)[0]: p for p in projects}
        days = int(spec.get("days", 30)) if not self.daily.ever(key) else 7
        # THE FIVE-QUARTER WINDOW ONCE (Jake's Phase 1 review 2026-10-12, item 8b): Q-4 prices come from here
        # (build_workbook._price_history_views); asked again only when the window grows
        hist_key = f"xref:llama_prices_history_{int(config.TRAJECTORY['history_days'])}d"
        history = not self.daily.ever(hist_key)
        if history:
            days = int(config.TRAJECTORY["history_days"])
        routine_start = today().normalize() - pd.Timedelta(days=days)
        # P5-1.11: the catch-up's owed days widen the read (bounded by the five-quarter window); only the routine days
        # and each coin's owed days are kept (never an overwrite)
        owed = {p["name"]: owed_days(p["name"], "price_usd_llama") for p in projects}
        if not history and any(owed.values()):
            first = min(min(v) for v in owed.values() if v)
            days = min(int(config.TRAJECTORY["history_days"]), max(days, (today().normalize() - first).days + 1))
        start = int((today().normalize() - pd.Timedelta(days=days)).timestamp())
        # BATCHED UNDER THE 500-POINT CAP (fix round 2, R7: every coin in one URL for the 456-day history answered HTTP
        # 400 "Requested 6840 data points exceeds the maximum of 500" for all 15 projects — the cross-check was blind):
        # coins.llama.fi counts coins x days, so each call asks for at most LLAMA_MAX_POINTS // (days + 1) coins
        per_call = max(1, LLAMA_MAX_POINTS // (days + 1))
        ks = list(keys)
        coins: dict = {}
        failed: dict = {}
        for i in range(0, len(ks), per_call):
            batch = ks[i:i + per_call]
            try:
                body = self.http.get(LLAMA_CHART.format(keys=",".join(batch)),
                                     params={"start": start, "span": days + 1, "period": "1d", "searchWidth": 600})
            except Exception as e:  # noqa: BLE001
                failed.update({k: str(e) for k in batch})
                continue
            got = (body or {}).get("coins") if isinstance(body, dict) else None
            if not isinstance(got, dict):
                failed.update({k: "no `coins` in the answer" for k in batch})
                continue
            coins.update(got)
        for k, err in failed.items():
            out.fail(SOURCE, keys[k]["name"], f"price_usd_llama: {err}", TIER)
        if failed and not coins:
            return
        for k, p in keys.items():
            if k in failed:
                continue
            rows = self.parse_chart((coins.get(k) or {}).get("prices") or [])
            if not history and any(owed.values()):
                rows = [(d, v) for d, v in rows if d >= routine_start or d in owed.get(p["name"], set())]
            if not rows:
                out.fail(SOURCE, p["name"], f"price_usd_llama: no 00:00 point for {k}", TIER)
                continue
            indep = self.llama_key(p)[1]
            frame = tidy(rows, p["name"], "price_usd_llama", f"defillama_coins:{k}", TIER)
            out.add(frame, SOURCE, p["name"], f"price_usd_llama: {len(rows)} day(s) for {k}"
                                              + ("" if indep else " (coingecko key: CoinGecko's own price, relayed)"), TIER)
        if not failed:                 # a batch that failed is asked again on the next run
            self.daily.done(key, day)
            if history:
                self.daily.done(hist_key, day)

    # ------------------------------------------------------------------ Lido APR
    def _lido(self, p: dict, day: str, out) -> None:
        name, key = p["name"], "xref:lido_apr"
        if not self.daily.due(key, day):
            out.mark_current(SOURCE, name, "staking_apr_lido", "staking_apr_lido: read today already", TIER)
            return
        ok, why = self.robots(LIDO_SMA)
        if not ok:
            out.fail(SOURCE, name, f"staking_apr_lido: robots.txt disallows {LIDO_SMA} ({why})", TIER)
            return
        try:
            body = self.http.get(LIDO_SMA)
        except Exception as e:  # noqa: BLE001
            out.fail(SOURCE, name, f"staking_apr_lido: {e}", TIER)
            return
        sma = ((body or {}).get("data") or {}).get("smaApr") if isinstance(body, dict) else None
        try:
            frac = float(sma) / 100.0
        except (TypeError, ValueError):
            out.fail(SOURCE, name, f"staking_apr_lido: no data.smaApr in the answer "
                                   f"(keys {sorted((body or {}).get('data') or {})[:8] if isinstance(body, dict) else '?'})",
                     TIER)
            return
        if not 0 < frac < 0.2:
            out.fail(SOURCE, name, f"staking_apr_lido: {sma}% is outside 0-20% — refused (a unit change?)", TIER)
            return
        frame = tidy([(today(), frac)], name, "staking_apr_lido", "lido_api:steth/apr/sma", TIER)
        out.add(frame, SOURCE, name, f"staking_apr_lido: {frac:.4%} (Lido stETH 7-day SMA, net of Lido's fee)", TIER)
        self.daily.done(key, day)
