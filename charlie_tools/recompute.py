"""recompute.py: the second calculation of the accuracy audit (weekend round, lane 1 b).

It reads the stored rows of a metrics.db and recomputes every Charlie-list headline for the 20 projects from the plain
definition. It imports no build code. It uses the standard library and sqlite3 only. The comparison with the
workbook's stored values is in compare_workbook.py, which is the only place a workbook is opened.

    python charlie_tools/recompute.py <metrics.db> [--asof YYYY-MM-DD] [--basis coingecko|fec5861|both] [--out FILE]

The circulating basis is one switch.
"coingecko" is the rule of 2026-12-12: CoinGecko's circulating for every project.
"fec5861" is the per-project basis the build used at commit fec5861. It is kept so the tool can be checked against the
build of that commit.

Plain definitions, taken from the reader's Glossary and column notes:
    price                  the price on the last day held
    market cap             price x circulating supply
    FDV                    price x total supply
    free float             circulating - staked or locked - issuer, foundation and treasury holdings - held buybacks
    free-float market cap  price x free float
    fees, revenue, holder revenue (90 days)   the sum of the line's stored days in the last 90 days
    ... (annualised)       the 90-day sum x 365 / the days the line covers
    FDV / revenue          FDV / revenue (annualised)
    holder value yield     credited holder value (annualised) / the average market cap over the same 90 days
    dilution % of market cap   every outflow leg at each day's price (annualised) / the average market cap
    net holder yield       holder value yield - dilution % of market cap

The project rules are data (RULES below). Each rule names the stored series it reads and gives a one-line source.
Where a view the build derives is too involved to rebuild from stored rows, the rule reads the nearest stored series
and the row is marked "partly independent". Where nothing stored can form it, the row is "not recomputed".
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WINDOW_DAYS = 90
DAYS_PER_YEAR = 365
CARRY_DAYS = 7          # a stock is read as its latest row on or before the day, at most this many days old
CIRC_CARRY_DAYS = 3     # our own circulating figure is carried this many days before CoinGecko's stands in
BAD_PRINT = {"jump": 0.25, "agree": 0.05, "max_gap_days": 7}
SPAN_RE = __import__("re").compile(r"\[span=(\d+)d\]")


def project_names(path: str | None = None) -> list[str]:
    """The 20 names, in the order of docs/charlie_check.csv (portfolio.txt is committed nowhere)."""
    path = path or os.path.join(HERE, "..", "docs", "charlie_check.csv")
    names: list[str] = []
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if row.get("project") in RULES and row["project"] not in names:
                    names.append(row["project"])
    except OSError:
        pass
    # the rule table holds the same 20; it stands in if the file is missing or was rebuilt in another shape
    return names if len(names) == len(RULES) else list(RULES)


def day_range(first: str, last: str) -> list[str]:
    a, b = dt.date.fromisoformat(first), dt.date.fromisoformat(last)
    return [(a + dt.timedelta(days=i)).isoformat() for i in range((b - a).days + 1)]


def shift(day: str, n: int) -> str:
    return (dt.date.fromisoformat(day) + dt.timedelta(days=n)).isoformat()


class Rows:
    """The stored rows of one metrics.db, manual overrides applied last (as the store's own reader applies them)."""

    def __init__(self, db: str, projects: list[str]):
        self.db = db
        self.data: dict = {}
        self.dupes: list = []
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        marks = ",".join("?" for _ in projects)
        for d, p, m, v, s, f in con.execute(
                f"SELECT date, project, metric, value, source, fetched_at FROM metrics WHERE project IN ({marks}) "
                "ORDER BY date", projects):
            self.data.setdefault((p, m), {})[d[:10]] = (v, s or "", f or "")
        try:
            for d, p, m, v, note in con.execute(
                    f"SELECT date, project, metric, value, source_note FROM manual_overrides WHERE project IN ({marks})",
                    projects):
                self.data.setdefault((p, m), {})[d[:10]] = (v, "manual", "")
        except sqlite3.Error:
            pass
        con.close()

    def s(self, project: str, metric: str) -> dict:
        """{day: value} of one stored series. A row with no value is not a row."""
        return {d: v[0] for d, v in self.data.get((project, metric), {}).items() if v[0] is not None}

    def raw(self, project: str, metric: str) -> dict:
        return self.data.get((project, metric), {})

    def spans(self, project: str, metric: str) -> dict:
        """{day: n} for the rows that hold more than their own day: a source tagged [span=Nd] holds the n days ending
        on its date, and so does a row that is the change of a stock since its previous reading."""
        out, prev = {}, None
        for d in sorted(self.data.get((project, metric), {})):
            v = self.data[(project, metric)][d]
            m = SPAN_RE.search(v[1])
            if m:
                out[d] = int(m.group(1))
            elif prev and v[1].startswith(("derived:d_", "derived:d(")):
                # a row that is the change of a stock between two readings holds every day since the reading before
                gap = (dt.date.fromisoformat(d) - dt.date.fromisoformat(prev)).days
                if 1 < gap <= CARRY_DAYS:
                    out[d] = gap
            prev = d
        return out

    def price(self, project: str) -> dict:
        """The stored price with the one-day bad prints left out: a day more than 25% off both neighbouring stored
        days, which agree with each other within 5% (the reader's Glossary: the bad-print guard for stock series)."""
        s = self.s(project, "price_usd")
        days = sorted(s)
        out = dict(s)
        for a, d, b in zip(days, days[1:], days[2:]):
            if (dt.date.fromisoformat(d) - dt.date.fromisoformat(a)).days > BAD_PRINT["max_gap_days"] or \
                    (dt.date.fromisoformat(b) - dt.date.fromisoformat(d)).days > BAD_PRINT["max_gap_days"]:
                continue
            pa, pd_, pb = s[a], s[d], s[b]
            if min(pa, pb) <= 0:
                continue
            if abs(pd_ / pa - 1) > BAD_PRINT["jump"] and abs(pd_ / pb - 1) > BAD_PRINT["jump"] \
                    and abs(pa / pb - 1) <= BAD_PRINT["agree"]:
                out.pop(d)
        return out

    def last_day(self, projects: list[str], metric: str = "price_usd") -> str:
        return max(max(self.s(p, metric), default="0000-00-00") for p in projects)


# ----------------------------------------------------------------------------------------------------------------
# The small expression language the rules are written in. An expression evaluates to {day: value}.
#   "name"                       a stored series
#   ("add", e1, e2, ...)         day by day, on the days every leg holds a row
#   ("addany", e1, e2, ...)      day by day, on the days any leg holds a row (a missing leg adds nothing)
#   ("sub", e1, e2)              e1 - e2 on the days both hold a row
#   ("mul", e, k)                e x a constant
#   ("usd", e)                   tokens x that day's price
#   ("stock", (m, sign), ...)    a signed sum of stock series, each read as its latest row within CARRY_DAYS
#   ("falls", e)                 the day-on-day fall of a stock (a rise releases 0)
#   ("diff", e)                  the day-on-day change of a stock
#   ("clip0", e)                 max(0, e)
#   ("first", e1, e2)            e1 where it holds a row, else e2
#   ("from", day, e)             e on and after the day
#   ("until", day, e)            e before the day
#   ("zero", day)                a declared 0 on every day from the day
#   ("unfunded", a, b, day)      the daily rise of max(0, cumulative a - cumulative b) counted from the day
#   ("linear", total, start, end)  the unvested stock of a straight-line schedule
#   ("monthly_step", amount, dom, start)  a fixed amount on one day of each month from the start month
#   ("prorata", e, num, den)     e x num / den, each stock read as its latest row
#   ("epoch_spread", e, n)       each row spread evenly over the n days starting on its date
# ----------------------------------------------------------------------------------------------------------------
class Calc:
    def __init__(self, rows: Rows, project: str, asof: str):
        self.rows, self.p, self.asof = rows, project, asof
        self.price = rows.price(project)
        self.span: dict = {}        # {day: n} gathered from the stored flows an expression reads

    def carried(self, s: dict, first: str | None = None, limit: int = CARRY_DAYS) -> dict:
        if not s:
            return {}
        out, last_v, age = {}, None, 0
        for d in day_range(first or min(s), self.asof):
            if d in s:
                last_v, age = s[d], 0
            else:
                age += 1
            if last_v is not None and age <= limit:
                out[d] = last_v
        return out

    def ev(self, e) -> dict:
        if isinstance(e, str):
            for d, n in self.rows.spans(self.p, e).items():
                self.span[d] = max(n, self.span.get(d, 1))
            return dict(self.rows.s(self.p, e))
        op = e[0]
        if op == "add":
            legs = [self.ev(x) for x in e[1:]]
            days = set(legs[0]).intersection(*legs[1:]) if legs else set()
            return {d: sum(s[d] for s in legs) for d in days}
        if op == "addany":
            legs = [self.ev(x) for x in e[1:]]
            days = set().union(*legs) if legs else set()
            return {d: sum(s.get(d, 0.0) for s in legs) for d in days}
        if op == "sub":
            a, b = self.ev(e[1]), self.ev(e[2])
            return {d: a[d] - b[d] for d in a if d in b}
        if op == "mul":
            return {d: v * e[2] for d, v in self.ev(e[1]).items()}
        if op == "usd":
            return {d: v * self.price[d] for d, v in self.ev(e[1]).items() if d in self.price}
        if op == "stock":
            raw = [(self.ev(m), sg) for m, sg in e[1:]]
            if not raw or any(not s for s, _ in raw):
                return {}
            last = min(max(s) for s, _ in raw)          # nothing is carried past the last reading of any leg
            legs = [(self.carried(s), sg) for s, sg in raw]
            days = set(legs[0][0]).intersection(*[s for s, _ in legs[1:]])
            return {d: sum(sg * s[d] for s, sg in legs) for d in days if d <= last}
        if op == "carry":
            return self.carried(self.ev(e[1]), limit=e[2])
        if op == "floor":
            return {d: (v if v >= e[2] else 0.0) for d, v in self.ev(e[1]).items()}
        if op == "fill0":
            x = self.ev(e[1])
            if not x:
                return x
            out = {d: 0.0 for d in day_range(max(e[2], shift(self.asof, -400)), max(x))}
            out.update(x)
            return out
        if op == "since":
            return {d: v for d, v in self.ev(e[2]).items() if d >= e[1]}
        if op == "falls":
            s = self.ev(e[1])
            return {d: max(0.0, s[shift(d, -1)] - v) for d, v in s.items() if shift(d, -1) in s}
        if op == "diff":
            s = self.ev(e[1])
            return {d: v - s[shift(d, -1)] for d, v in s.items() if shift(d, -1) in s}
        if op == "clip0":
            return {d: max(0.0, v) for d, v in self.ev(e[1]).items()}
        if op == "first":
            out = self.ev(e[2])
            out.update(self.ev(e[1]))
            return out
        if op == "from":
            return {d: v for d, v in self.ev(e[2]).items() if d >= e[1]}
        if op == "until":
            return {d: v for d, v in self.ev(e[2]).items() if d < e[1]}
        if op == "zero":
            return {d: 0.0 for d in day_range(e[1], self.asof)} if e[1] <= self.asof else {}
        if op == "unfunded":
            a, b, since = self.ev(e[1]), self.ev(e[2]), e[3]
            days = sorted(d for d in set(a) & set(b) if d >= since)
            out, ca, cb, prev = {}, 0.0, 0.0, 0.0
            for d in days:
                ca, cb = ca + a.get(d, 0.0), cb + b.get(d, 0.0)
                gap = max(0.0, ca - cb)
                out[d] = max(0.0, gap - prev)
                prev = max(prev, gap)
            return out
        if op == "linear":
            total, start, end = e[1], dt.date.fromisoformat(e[2]), dt.date.fromisoformat(e[3])
            out = {}
            for d in day_range(shift(self.asof, -400), self.asof):
                x = dt.date.fromisoformat(d)
                out[d] = total * min(1.0, max(0.0, (end - x).days / (end - start).days))
            return out
        if op == "monthly_step":
            amount, dom, start = e[1], e[2], e[3]
            return {d: (amount if int(d[8:10]) == dom else 0.0) for d in day_range(start, self.asof)}
        if op == "prorata":
            x = self.ev(e[1])
            num, den = self.ev(e[2]), self.ev(e[3])
            return {d: v * num[d] / den[d] for d, v in x.items() if d in num and d in den and den[d]}
        if op == "epoch_spread":
            n, out = e[2], {}
            for d, v in self.ev(e[1]).items():
                for i in range(n):
                    out[shift(d, i)] = v / n
            return out
        if op == "shift":
            return {shift(d, e[2]): v for d, v in self.ev(e[1]).items()}
        if op == "fifo_less":
            a, b = self.ev(e[1]), self.ev(e[2])
            out, pool = {}, []                       # [day, amount] still unmatched; a credit lapses after 7 days
            for d in sorted(set(a) | set(b)):
                if b.get(d):
                    pool.append([d, b[d]])
                pool = [x for x in pool if x[0] >= shift(d, -7) and x[1] > 0]
                if d in a:
                    left = a[d]
                    for x in pool:
                        take = min(left, x[1])
                        left, x[1] = left - take, x[1] - take
                    out[d] = left
            return out
        if op == "monthly_vest":
            total, months, end, dom = e[1], e[2], dt.date.fromisoformat(e[3]), e[4]
            out = {}
            for d in day_range(shift(self.asof, -400), self.asof):
                x = dt.date.fromisoformat(d)
                left = (end.year - x.year) * 12 + (end.month - x.month) + (0 if x.day >= dom else 1)
                out[d] = total * max(0, min(months, left)) / months
            return out
        if op == "const_daily":
            return {d: e[1] for d in day_range(e[2], self.asof)}
        if op == "rate_steps":
            base, steps = self.ev(e[1]), e[2]
            out = {}
            for d, v in base.items():
                rate = None
                for frm, r in steps:
                    if d >= frm:
                        rate = r
                if rate is None:
                    continue
                if isinstance(rate, str):
                    share = self.carried(self.rows.s(self.p, rate), limit=14).get(d)
                    if share is None:
                        continue
                    rate = 1.0 - share / 100.0
                out[d] = v * rate
            return out
        raise ValueError(f"unknown expression {op!r}")


# ----------------------------------------------------------------------------------------------------------------
# THE RULE TABLE. One entry per project. Every rule carries the stored series it reads and a one-line source.
# A line is {"e": expression, "cadence": "daily" | "weekly" | "monthly", "indep": "independent" | "partly independent"
# | "not recomputed", "why": text when not fully independent, "src": the source of the rule}.
# "drop_latest" lists DefiLlama flows whose latest stored day the build holds back as provisional (config.provisional
# on Jake's store of 2026-12-11). The recomputation leaves the same day out and says so.
# ----------------------------------------------------------------------------------------------------------------
def L(e, src, cadence="daily", indep="independent", why="", drop_latest=(), cap_year=None):
    return {"e": e, "src": src, "cadence": cadence, "indep": indep, "why": why, "drop_latest": tuple(drop_latest),
            "cap_year": cap_year}


HV_BUYBACK = ("usd", "actual_buyback_tokens")
HL_TEAM = ("first", "team_wallet_tokens", "team_wallet_tokens_replay")
ETHERFI_TEAM = ("monthly_vest", 214_700_000.0, 36, "2027-03-18", 18)
ETH_SUPPLY = ("first", "total_supply_protocol", ("until", "2026-09-29", ("shift", "total_supply_ultrasound", -1)))
A6 = "docs/r45_lane_ar.md A6 (2.5)"
OUT = "audit CP 'Outflow categories' note (config OUTFLOW_CATEGORIES)"
FF = "audit CP free-float columns (free_float.py PARTS; config RULE_IN off_float legs)"

RULES: dict = {
    "Ethereum": {
        "circ_fec5861": {"own": ETH_SUPPLY, "fallback": None,
                         "src": "config CIRCULATING_ONCHAIN: the protocol's total supply, nothing subtracted (Etherscan "
                                "from 2026-09-29, ultrasound.money's next-day reading before it)"},
        "total_supply": L("total_supply", "CoinGecko total supply (Data row total_supply)"),
        "float": {"lock": (("beacon_chain_eth_primary", 1),), "lock_alt": (("beacon_chain_eth", 1),),
                  "issuer": (("ef_held_tokens", 1), ("ef_inferred_held_tokens", 1)), "held": (), "src": FF},
        "fees": L(("usd", "fees_native_tokens"), A6 + ": Blockscout txnsFee x that day's price"),
        "revenue": L(("usd", "gross_burn_tokens"), A6 + ": the base fee burned x that day's price"),
        "holder_revenue": L(("usd", "gross_burn_tokens"), A6 + ": the same burn"),
        "holder_value": L(("usd", "gross_burn_tokens"), "CP holder value funding note: the fee burn credited"),
        "outflows": {"b": L(("usd", ("first", "gross_issuance_tokens",
                                     ("until", "2026-09-29", ("add", ("diff", ("shift", "total_supply_ultrasound", -1)), "gross_burn_tokens")))),
                            OUT + ": (b) gross issuance = the day's change of the total supply plus the day's burn")},
    },
    "World Mobile": {
        "circ_fec5861": {"own": None, "src": "CoinGecko"},
        "total_supply": L("total_supply", "CoinGecko total supply"),
        "float": {"lock": (("locked_tokens", 1), ("wm_staking_base_tokens", 1)), "issuer": (),
                  "held": (("wm_buyback_held_tokens", 1),), "src": FF},
        "fees": None, "revenue": None,
        "holder_revenue": L(("add", "wm_buyback_base_usd", "wm_buyback_bsc_usd"), "docs/r45b_lane_d.md: WMTX bought with a "
                            "stablecoin on Base and BNB Chain, the stablecoin paid"),
        "holder_value": L(("add", "wm_buyback_base_usd", "wm_buyback_bsc_usd"), "CP holder value funding note"),
        "outflows": {"a": L(("usd", "wm_reward_new_supply_tokens"), OUT + ": (a) wm_reward_new_supply_tokens"),
                     "e": L(("usd", ("add", ("monthly_step", 833333.3333333334, 7, "2026-02-07"),
                                     ("mul", "wm_recovery_mint_tokens", 0.0))), OUT + ": (e) the published "
                            "vesting, WM Community Fund 833,333.33 WMTX on the 7th of each month (World Mobile "
                            "tokenomics)", indep="partly independent",
                            why="a published schedule, not a stored series; the re-issue guard leg reads 0 on its stored days")},
    },
    "GEODNET": {
        "circ_fec5861": {"own": None, "own_until": ("2026-10-30", ("stock", ("total_supply_gross", 1),
                                                                 ("burn_address_balance", -1),
                                                                 ("treasury_holding_tokens", -1),
                                                                 ("ecosystem_holding_tokens", 1))),
                         "src": "config industry_from: our on-chain figure before 2026-10-30, CoinGecko's from it"},
        "total_supply": L(("stock", ("total_supply_gross", 1), ("burn_address_balance", -1)),
                          "Data row total_supply: gross supply less the burn address balance"),
        "float": {"lock": (("locked_tokens", 1),), "issuer": (("ecosystem_holding_tokens", 1),
                                                              ("noncirculating_holding_tokens", 1)), "held": (),
                  "own_view": ("stock", ("total_supply_gross", 1), ("burn_address_balance", -1),
                               ("treasury_holding_tokens", -1), ("ecosystem_holding_tokens", 1)),
                  "outside_order": ("issuer", "lock", "held"), "src": FF},
        "fees": L(("mul", ("usd", "gross_burn_tokens"), 1.25), A6 + ": the measured burn / 0.8"),
        "revenue": L(("mul", ("usd", "gross_burn_tokens"), 1.25), A6 + ": the measured burn / 0.8"),
        "holder_revenue": L(("usd", "gross_burn_tokens"), A6 + ": GEOD burned x that day's price"),
        "holder_value": L(("usd", "gross_burn_tokens"), "CP holder value funding note: the burn is bought with revenue"),
        "outflows": {"b": L(("usd", "emissions_tokens"), OUT + ": (b) emissions_tokens"),
                     "e": L(("usd", ("falls", ("stock", ("noncirculating_holding_tokens", 1), ("ecosystem_holding_tokens", 1)))),
                            OUT + ": (e) the falls of the non-circulating and ecosystem wallets")},
    },
    "Chainlink": {
        "circ_fec5861": {"own": ("stock", ("total_supply", 1), ("noncirculating_holding_tokens", -1)), "fallback": None,
                         "src": "config CIRCULATING_ONCHAIN: total supply less the non-circulating wallets"},
        "total_supply": L("total_supply", "on-chain totalSupply"),
        "float": {"lock": (("locked_tokens", 1),),
                  "issuer": (("reward_vault_balance_tokens", 1), ("issuer_path_holding_tokens", 1)),
                  "held": (("buyback_fund_balance", 1),), "src": FF},
        "fees": L(("add", "fees_usd", "customer_revenue_ccip_legacy_usd", "customer_revenue_vrf_usd",
                   "customer_revenue_automation_premium_usd"), A6 + ": customer_revenue_usd, the sum of four stored legs"),
        "revenue": L(HV_BUYBACK, A6 + ": LINK paid into the Reserve x that day's price"),
        "holder_revenue": L(HV_BUYBACK, A6 + ": the same Reserve inflow"),
        "holder_value": L(HV_BUYBACK, "CP holder value funding note: revenue"),
        "outflows": {"a": L(("usd", "emissions_tokens"), OUT + ": (a) emissions_tokens"),
                     "b": L(("usd", ("add", "node_operator_payments_tokens", "node_operator_payments_safe_tokens")),
                            OUT + ": (b) node operator payments"),
                     "e": L(("usd", ("fifo_less", ("falls", ("stock", ("noncirculating_holding_tokens", 1))),
                                     "issuer_exchange_outflow_tokens")),
                            OUT + ": (e) the fall of the non-circulating wallets less what they sent to exchanges, "
                            "matched first in, first out", indep="partly independent",
                            why="the build also takes out the staking-funding part by the same match; that part was 0 "
                                "in this window and is not rebuilt"),
                     "f": L(("usd", "issuer_exchange_outflow_tokens"), OUT + ": (f) issuer_exchange_outflow_tokens")},
    },
    "Maple": {
        "circ_fec5861": {"own": None, "src": "CoinGecko"},
        "total_supply": L("total_supply", "on-chain totalSupply"),
        "float": {"lock": (), "issuer": (("treasury_holding_tokens_chain", 1), ("noncirculating_holding_tokens", 1),
                                         ("maple_ssf_safe_tokens", -1)),
                  "held": (("ssf_holdings_tokens", 1),),
                  "own_view": ("stock", ("total_supply", 1)), "outside_order": ("issuer", "held", "lock"), "src": FF},
        "fees": L("fees_usd", A6 + ": DefiLlama fees"),
        "revenue": L("revenue_usd", A6 + ": Maple's own page, monthly", cadence="monthly"),
        "holder_revenue": L("actual_buyback_usd", A6 + ": the SYRUP buyback, Maple's own page, monthly", cadence="monthly"),
        "holder_value": L("actual_buyback_usd", "CP holder value funding note: revenue", cadence="monthly"),
        "outflows": {"a": L(("zero", "2026-01-01"), OUT + ": (a) staker inflation ended by MIP-019, a declared 0"),
                     "b": L(("usd", "drips_rewards_tokens"), OUT + ": (b) drips_rewards_tokens"),
                     "e": L(("usd", ("falls", ("stock", ("treasury_holding_tokens_chain", 1),
                                               ("noncirculating_holding_tokens", 1), ("maple_ssf_safe_tokens", -1)))),
                            OUT + ": (e) the falls of the treasury and non-circulating wallets, the SSF Safe left out")},
    },
    "Morpho": {
        "circ_fec5861": {"own": None, "src": "CoinGecko"},
        "total_supply": L("total_supply", "on-chain totalSupply"),
        "float": {"lock": (), "issuer": (("morpho_released_held_tokens", 1), ("noncirculating_holding_tokens", 1),
                                         ("morpho_undistributed_tokens", 1)),
                  "held": (), "own_view": ("sub", "total_supply", ("linear", 67_000_000.0, "2025-11-21", "2027-11-21")),
                  "outside_order": ("issuer", "held", "lock"), "src": FF, "indep": "partly independent",
                  "why": "our own view takes out the Strategic Partners relock, a modelled straight line of 67m MORPHO "
                         "from 2025-11-21 to 2027-11-21 (docs.morpho.org), rebuilt here from the published terms"},
        "fees": L("fees_usd", A6 + ": DefiLlama fees"),
        "revenue": L("revenue_usd", A6 + ": DefiLlama revenue, a measured 0 while the fee switch is off"),
        "holder_revenue": L(("zero", "2026-01-01"), A6 + ": a declared 0, no payout mechanism"),
        "holder_value": L(("zero", "2026-01-01"), "CP holder value funding note: none"),
        "outflows": {"b": L(("usd", ("add", "emissions_tokens_claims_ethereum", "emissions_tokens_claims_arbitrum",
                                     "emissions_tokens_claims_base", "emissions_tokens_claims_katana",
                                     "emissions_tokens_claims_ethereum_legacy")), OUT + ": (b) the Merkl claims on five legs"),
                     "e": L(None, OUT + ": (e) unlock_release_tokens", indep="not recomputed",
                            why="the release is the fall of four stocks, two of them modelled schedules, less the vesting "
                                "and reward claims; the modelled legs are not stored")},
    },
    "Hyperliquid": {
        "circ_fec5861": {"own": None, "src": "CoinGecko"},
        "total_supply": L(("stock", ("total_supply_gross", 1), ("burn_address_balance", -1),
                           ("hyperevm_zero_address_balance", -1)), "Data row total_supply: gross less the two burn balances"),
        "float": {"lock": (("locked_tokens", 1),), "lock_less": (("team_wallet_tokens", 1),),
                  "issuer": (), "held": (),
                  "own_view": ("sub", "circulating_supply_tokendetails", "hyperevm_zero_address_balance"),
                  "outside_order": ("issuer", "lock", "held"), "src": FF, "indep": "partly independent",
                  "why": "the issuer leg (the Grants wallet's spot balance, 105,001 HYPE) is formed at build time and "
                         "is left out"},
        "fees": L(("add", "fees_usd", "hyperevm_gas_fees_usd"), A6 + ": DefiLlama fees plus HyperEVM gas fees",
                  drop_latest=("fees_usd",)),
        "revenue": L(("add", "revenue_usd", "hyperevm_gas_burned_usd"), A6 + ": DefiLlama revenue plus the HyperEVM gas "
                     "burn; the AQA yield sits inside DefiLlama's revenue from 2026-08-27", drop_latest=("revenue_usd",)),
        "holder_revenue": L(("addany", ("usd", "gross_burn_tokens"), "hyperevm_gas_burned_usd"), A6 + ": the "
                            "Assistance Fund's HYPE intake x the day's price, plus the HyperEVM gas burn"),
        "holder_value": L(("addany", ("usd", "gross_burn_tokens"), "hyperevm_gas_burned_usd"),
                          "CP holder value funding note: the buyback and the HyperEVM gas burn are both credited"),
        "outflows": {"a": L(("usd", ("prorata", "emissions_tokens",
                                     ("stock", ("locked_tokens", 1), (HL_TEAM, -1)), ("stock", ("locked_tokens", 1)))), OUT + ": (a) staking rewards x the share of "
                            "stake inside circulating", indep="partly independent",
                            why="the build fills the days before 2026-09-28, which hold no measured reward, from a "
                                "yield curve it calibrates; those 15 days are not rebuilt"),
                     "e": L(("usd", "issuer_release_replay_tokens"), OUT + ": (e) HYPE that left the team, Foundation and "
                            "Grants wallets, replayed from their ledgers")},
        "same_days": True,
    },
    "Uniswap": {
        "circ_fec5861": {"own": None, "src": "CoinGecko"},
        "total_supply": L(("stock", ("total_supply_gross", 1), ("burn_address_balance", -1)),
                          "Data row total_supply: gross less the burn address balance"),
        "float": {"lock": (), "issuer": (("treasury_holding_tokens", 1), ("noncirculating_holding_tokens", 1)), "held": (),
                  "own_view": ("stock", ("total_supply_gross", 1), ("burn_address_balance", -1)),
                  "outside_order": ("issuer", "held", "lock"), "src": FF},
        "fees": L(("add", "fees_usd", "unichain_fees_usd"), A6 + ": DefiLlama fees plus Unichain fees"),
        "revenue": L("revenue_usd", A6 + ": DefiLlama revenue"),
        "holder_revenue": L("revenue_usd", "docs/r45i_lane_revd.md item 3: holder revenue is the revenue series"),
        "holder_value": L(("usd", "gross_burn_tokens"), "CP holder value funding note: UNI burned x the day's price",
                          indep="partly independent", why="the build credits the burn from the fee switch date and "
                          "handles multi-day rows; the recomputation reads the stored burn on its own days"),
        "outflows": {"d": L(("usd", ("falls", ("stock", ("treasury_holding_tokens", 1)))), OUT + ": (d) every fall of the treasury"),
                     "e": L(("usd", ("falls", ("stock", ("noncirculating_holding_tokens", 1)))), OUT + ": (e) the falls of "
                            "the vesting wallets and the airdrop distributor; the yearly figure cannot exceed what is "
                            "left to claim (docs/r45i_lane_dild.md item 6)",
                            cap_year={"tokens": ("falls", ("stock", ("noncirculating_holding_tokens", 1))),
                                      "left": ("stock", ("noncirculating_holding_tokens", 1))})},
        "same_days": True,
    },
    "Near": {
        "circ_fec5861": {"own": ("first", ("since", "2026-10-11", ("sub", "total_supply", ("carry", "near_lockup_locked_tokens", 60))),
                                 ("until", "2026-10-11", ("add", "circulating_supply_first_party", "near_foundation_accounts_tokens"))),
                         "fallback": None,
                         "src": "the lockup rule (docs/r22_circulating.md): total supply less the lockups' LOCKED, the "
                                "latest lockup read carried; before 2026-10-11 NEAR's own figure plus lockup.near and "
                                "contributors.near"},
        "total_supply": L("total_supply", "CoinGecko total supply"),
        "float": {"lock": (("locked_tokens", 1),),
                  "issuer": (("near_foundation_accounts_tokens", 1), ("near_treasury_tokens", 1),
                             ("near_foundation_liquid_tokens", 1)),
                  "held": (("buyback_fund_balance", 1),),
                  "own_view": ("sub", "total_supply", ("carry", "near_lockup_locked_tokens", 60)),
                  "outside_order": ("issuer", "lock", "held"), "src": FF},
        "fees": L(("add", "fees_usd", "intents_fees_usd", "near_perps_fees_usd"), A6 + ": gas, Intents and perps fees"),
        "revenue": L(("add", ("usd", "gross_burn_tokens_bigquery"), "intents_revenue_usd", "near_perps_revenue_usd"),
                     A6 + ": the chain's own burn x price plus Intents and perps revenue"),
        "holder_revenue": L(("add", ("usd", "gross_burn_tokens_bigquery"),
                             ("usd", ("diff", "buyback_fund_balance_eod"))),
                            A6 + ": the gas burn x price plus the Intents buyback", indep="partly independent",
                            why="the buyback is the day's change of the three revenue wallets' stored end-of-day "
                                "balance; the build's reading of the as-of day's change is not rebuilt"),
        "holder_value": L(("add", ("usd", "gross_burn_tokens_bigquery"),
                           ("usd", ("diff", "buyback_fund_balance_eod"))),
                          "CP holder value funding note", indep="partly independent", why="as holder revenue"),
        "outflows": {"b": L(("usd", ("add", ("sub", "gross_issuance_tokens", "near_treasury_mint_tokens"),
                                     "near_mpc_operator_payouts_tokens")), OUT + ": (b) validator rewards plus MPC "
                            "operator payouts"),
                     "e": L(("usd", ("floor", ("falls", ("stock", ("near_foundation_accounts_tokens", 1))), 1.0)), OUT + ": (e) "
                            "the falls of the Foundation accounts; a fall under 1 NEAR is the accounts' own fees")},
        "same_days": True,
    },
    "Sky": {
        "circ_fec5861": {"own": None, "src": "config CIRCULATING_ONCHAIN: total supply less the converters' reserve, "
                         "plus the MKR-backed SKY", "indep": "not recomputed",
                         "why": "two of the three legs are formed at build time from MKR contract reads; CoinGecko's "
                                "figure stands in and the row says so"},
        "total_supply": L("total_supply", "on-chain totalSupply"),
        "float": {"lock": (("locked_tokens", 1),), "issuer": (), "held": (("treasury_holding_tokens", 1),), "src": FF,
                  "indep": "partly independent",
                  "why": "the issuer legs (the converters' take, the MKR backing, the liquid endowment) are formed at "
                         "build time and are not stored; they are left out, so the float reads about 80m SKY high"},
        "fees": L("revenue_usd_ba", A6 + ": Block Analitica P&L revenue, monthly", cadence="monthly"),
        "revenue": L("sky_revenue_after_savings_staking_usd_ba", "docs/r45i_lane_revd.md item 4: revenue less Savings "
                     "less Staking, monthly", cadence="monthly"),
        "holder_revenue": L(("add", HV_BUYBACK, "staking_rewards_usds_usd"), A6 + ": the Flapper's buyback plus the "
                            "USDS paid to SKY stakers"),
        "holder_value": L(("add", HV_BUYBACK, "staking_rewards_usds_usd"), "CP holder value funding note"),
        "outflows": {"c": L(("usd", ("unfunded", "emissions_tokens_scan", ("mul", "actual_buyback_tokens", 22.5 / 27.5),
                                     "2026-08-17")), OUT + ": (c) SKY staking rewards not covered by the SKY bought for "
                            "stakers (22.5 of every 27.5 bought, from 2026-08-17), cumulated since 2026-08-17"),
                     "d": L(("usd", "sky_ecosystem_out_tokens"), OUT + ": (d) sky_ecosystem_out_tokens")},
    },
    "Pendle": {
        "circ_fec5861": {"own": None, "src": "CoinGecko"},
        "total_supply": L("total_supply", "on-chain totalSupply"),
        "float": {"lock": (("locked_tokens", 1), ("locked_tokens_legacy_vependle", 1)),
                  "issuer": (("treasury_holding_tokens", 1), ("noncirculating_holding_tokens", 1)), "held": (),
                  "own_view": ("stock", ("total_supply", 1)), "outside_order": ("issuer", "held", "lock"), "src": FF},
        "fees": L(("add", ("first", ("epoch_spread", ("add", "pendle_epoch_market_fees_usd", "pendle_pt_looping_fees_usd"), 14),
                             "fees_usd_defillama"),
                   "boros_fees_usd"), A6 + ": Pendle's own epoch fees plus the PT-looping fee, spread over the epoch's 14 "
                  "days, DefiLlama for the epoch in progress, plus Boros"),
        "revenue": L(("add", ("first", ("epoch_spread", ("add", "pendle_epoch_market_revenue_usd", "pendle_pt_looping_fees_usd"), 14),
                                "revenue_usd_defillama"),
                      "boros_revenue_usd"), A6 + ": as fees, on the revenue series"),
        "holder_revenue": L(("usd", "pendle_buyback_bought_tokens"), A6 + ": PENDLE bought by the buyback contract, "
                            "dated the day bought, x that day's price"),
        "holder_value": L(("usd", "pendle_buyback_bought_tokens"), "CP holder value funding note"),
        "outflows": {"b": L(("usd", ("add", "emissions_tokens_gauge_mainnet", "emissions_tokens_gauge_arbitrum",
                                     "emissions_tokens_gauge_optimism")), OUT + ": (b) gauge emissions on three chains"),
                     "e": L(("usd", ("clip0", ("sub", ("falls", ("stock", ("treasury_holding_tokens", 1),
                                                                 ("noncirculating_holding_tokens", 1),
                                                                 ("pendle_released_held_tokens", -1))),
                                               ("first", "issuer_to_gauges_tokens", ("zero", "2026-01-01"))))),
                            OUT + ": (e) the falls of four issuer wallets less what they sent to the gauges")},
    },
    "Aerodrome": {
        "circ_fec5861": {"own": None, "src": "CoinGecko"},
        "total_supply": L("total_supply", "aero_v3 supply read"),
        "float": {"lock": (("ve_locked_supply_tokens", 1),), "lock_less": (("filing_managed_lock_tokens", 1),),
                  "issuer": (("aero_issuer_liquid_tokens", 1), ("filing_managed_lock_tokens", 1),
                             ("aero_buyer_liquid_tokens", 1)), "held": (),
                  "own_view": ("stock", ("total_supply", 1)), "outside_order": ("lock", "issuer", "held"),
                  "outside_cap": (("ve_locked_supply_tokens", 1),), "src": FF, "indep": "partly independent",
                  "why": "the issuer leg aero_issuer_held_tokens is formed at build time; the stored liquid balance of "
                         "the issuer wallets stands in for it"},
        "fees": L(None, A6 + ": per on-chain epoch", indep="not recomputed", cadence="weekly",
                  why="each epoch joins the on-chain read of eight chains to three DefiLlama series; too involved"),
        "revenue": L(None, A6 + ": per on-chain epoch", indep="not recomputed", cadence="weekly", why="as fees"),
        "holder_revenue": L(None, A6 + ": per on-chain epoch", indep="not recomputed", cadence="weekly", why="as fees"),
        "holder_value": L(None, "CP holder value funding note", indep="not recomputed", why="as fees"),
        "outflows": {"b": L(None, OUT + ": (b) gross_issuance_accrued_tokens", indep="not recomputed",
                            why="the accrual is the emission rate less the change of the gauge caps' surplus, with a "
                                "handover; too involved"),
                     "c": L(("usd", "emissions_tokens"), OUT + ": (c) the lockers' rebase", cadence="weekly",
                            indep="partly independent", why="the build values a row that spans several days over its span"),
                     "d": L(("usd", ("falls", ("stock", ("noncirculating_holding_tokens", 1), ("aero_velo_reserve_tokens", -1),
                                               ("filing_managed_lock_tokens", 1)))), OUT + ": (d) the falls of the "
                            "issuer wallets", indep="partly independent",
                            why="the build reads legacy legs to 2026-10-19 under a declared cut; the cut is not rebuilt"),
                     "e": L(("zero", "2026-01-01"), OUT + ": (e) no vesting or release schedule, a declared 0")},
    },
    "Ether.fi": {
        "circ_fec5861": {"own": ("sub", ("stock", ("total_supply", 1)), ETHERFI_TEAM), "fallback": None,
                         "src": "config CIRCULATING_ONCHAIN: total supply less the unvested team tokens (modelled)",
                         "indep": "partly independent",
                         "why": "the unvested team leg is a modelled schedule (214.7m ETHFI, a third at the 2025-03-18 "
                                "cliff, then 1/36 a month to 2027-03-18), rebuilt here from the published terms"},
        "total_supply": L("total_supply", "on-chain totalSupply"),
        "float": {"lock": (), "issuer": (("treasury_holding_tokens", 1), ("noncirculating_holding_tokens", 1)), "held": (),
                  "own_view": ("sub", ("stock", ("total_supply", 1)), ETHERFI_TEAM),
                  "outside_order": ("issuer", "lock", "held"),
                  "src": FF, "indep": "partly independent",
                  "why": "the staked leg (sETHFI on five chains x its rate) is formed at build time and is not stored"},
        "fees": L(("sub", "fees_usd", "cash_cashback_usd_defillama"), A6 + ": DefiLlama fees less the Cash cashback"),
        "revenue": L("revenue_usd", A6 + ": DefiLlama revenue"),
        "holder_revenue": L(("zero", "2026-01-01"), A6 + ": a measured 0, nothing revenue-funded reaches holders",
                            indep="partly independent", why="the 0 is the build's classification of the buyback as "
                            "treasury-funded; the recomputation takes the classification as given"),
        "holder_value": L(("zero", "2026-01-01"), "CP holder value funding note", indep="partly independent",
                          why="as holder revenue"),
        "outflows": {"c": L(("usd", ("unfunded", "cashback_paid_tokens", "programmatic_buyback_tokens", "2026-09-03")),
                            OUT + ": (c) cashback paid beyond what the programme bought, since 2026-09-03"),
                     "e": L(None, OUT + ": (e) unlock_release_tokens", indep="not recomputed",
                            why="the release joins two wallet stocks to a modelled team schedule and a top-up rule"),
                     "f": L(("usd", "etherfi_named_float_outflow_tokens"), OUT + ": (f) etherfi_named_float_outflow_tokens")},
        "same_days": True,
    },
    "Aethir": {
        "circ_fec5861": {"own": "circulating_supply_first_party", "fallback": "circulating_supply",
                         "src": "Aethir's own dashboard figure"},
        "total_supply": L("total_supply", "on-chain totalSupply"),
        "float": {"lock": (("locked_tokens", 1),),
                  "issuer": (("ath_issuer_held_tokens", 1), ("ath_issuer_inferred_held_tokens", 1)), "held": (),
                  "own_view": "circulating_supply_first_party", "outside_order": ("issuer", "lock", "held"), "src": FF},
        "fees": L("customer_revenue_usd", A6 + ": Aethir's weekly network revenue", cadence="weekly"),
        "revenue": L(("rate_steps", "customer_revenue_usd", (("2000-01-01", 0.20), ("2026-11-02", "cloud_host_revenue_share_pct"))),
                     A6 + ": the fees line x the protocol fee rate of the week: 20% to 2026-11-01, then 100% less the "
                     "published Cloud Host share", cadence="weekly"),
        "holder_revenue": L(("fill0", ("usd", "gross_burn_tokens"), "2026-01-01"), A6 + ": ATH burned x that "
                            "day's price; 0 before the burn began on 2026-11-02"),
        "holder_value": L(("since", "2026-11-02", ("add", ("usd", "gross_burn_tokens"), ("usd", "staker_rewards_faucet_tokens"))),
                          "CP holder value funding note and docs/r22 (value to stakers): the fee burn plus the ATH paid "
                          "to stakers, measured since the burn began on 2026-11-02"),
        "hv_since": "2026-11-02",
        "outflows": {"a": L(("usd", "staker_rewards_faucet_tokens"), OUT + ": (a) ATH paid to stakers, the measured "
                            "faucet payouts"),
                     "b": L(None, OUT + ": (b) supplier_rewards_b_tokens", indep="not recomputed",
                            why="the day-on-day rise of three dashboard counters with a schedule fallback before them"),
                     "e": L(("usd", ("const_daily", 4_830_000_000.0 / 730 + 5_250_000_000.0 / 1096, "2025-12-12")),
                            OUT + ": (e) the published vesting x the published allocation: investors 11.5% of 42bn over "
                            "24 months from 2025-06-12, team 12.5% over 36 months from 2025-12-12 (docs.aethir.com)",
                            indep="partly independent", why="a published schedule, not a stored series")},
    },
    "Plume": {
        "circ_fec5861": {"own": "circulating_supply_first_party", "fallback": "circulating_supply",
                         "src": "Plume's own supply page"},
        "total_supply": L("total_supply", "CoinGecko total supply"),
        "float": {"lock": (("locked_tokens", 1),), "issuer": (), "held": (), "src": FF},
        "fees": L(("add", ("usd", "fees_native_tokens"), "vault_fees_usd", "vault_charged_fees_usd"),
                  "docs/r45i_lane_revd.md item 2: gas plus vault yield plus vault fees charged"),
        "revenue": L(("add", ("usd", "fees_native_tokens"), "vault_charged_fees_traced_usd"),
                     "docs/r45i_lane_revd.md item 2: gas plus the traced vault fees"),
        "holder_revenue": L(("zero", "2026-01-01"), A6 + ": a declared 0, no payout to PLUME holders"),
        "holder_value": L(("usd", "emissions_claimed_tokens"), "CP holder value yield cell: the PLUME paid to stakers x "
                          "the day's price (value to stakers); the credited holder revenue is 0"),
        "outflows": {"a": L(("usd", "emissions_claimed_tokens"), OUT + ": (a) emissions_claimed_tokens"),
                     "b": L(("usd", "merkl_campaigns_plume_tokens"), OUT + ": (b) merkl_campaigns_plume_tokens"),
                     "c": L(("usd", "plume_airdrop_claims_tokens"), OUT + ": (c) plume_airdrop_claims_tokens"),
                     "e": L(("usd", ("const_daily", 26_300_000.0 / 7 + 289_051_094.8912 / 90, "2026-09-01")),
                            OUT + ": (e) insider unlocks at 26.3m PLUME a week plus the ecosystem and foundation legs",
                            indep="partly independent",
                            why="the daily rates are DefiLlama's emissions dataset as the build read it on 2026-10-20 "
                                "and 2026-11-23; they are copied from the build's leg, not read from the store")},
        "same_days": True,
    },
    "Fluid": {
        "circ_fec5861": {"own": None, "src": "CoinGecko"},
        "total_supply": L("total_supply", "on-chain totalSupply"),
        "float": {"lock": (), "issuer": (("treasury_holding_tokens", 1), ("noncirculating_holding_tokens", 1),
                                         ("noncirculating_igp137_tokens", 1)), "held": (),
                  "own_view": ("stock", ("total_supply", 1)), "outside_order": ("issuer", "lock", "held"), "src": FF,
                  "indep": "partly independent", "why": "our own on-chain view is taken as the total supply"},
        "fees": L("fees_usd", A6 + ": DefiLlama fees", drop_latest=("fees_usd",)),
        "revenue": L("revenue_usd", A6 + ": DefiLlama revenue", drop_latest=("revenue_usd",)),
        "holder_revenue": L(("zero", "2026-03-21"), A6 + ": 0 since the buyback halted"),
        "holder_value": L(("zero", "2026-03-21"), "CP holder value funding note"),
        "outflows": {"b": L(("usd", ("add", "emissions_tokens", "emissions_tokens_arbitrum")), OUT + ": (b) Merkle rewards"),
                     "e": L(("usd", ("falls", ("stock", ("treasury_holding_tokens", 1), ("noncirculating_holding_tokens", 1),
                                               ("noncirculating_igp137_tokens", 1)))), OUT + ": (e) the falls of three wallets")},
    },
    "Aave": {
        "circ_fec5861": {"own": None, "src": "CoinGecko"},
        "total_supply": L("total_supply", "on-chain totalSupply"),
        "float": {"lock": (("locked_tokens", 1),), "issuer": (("treasury_holding_tokens", 1),),
                  "held": (("aave_held_buyback_tokens", 1),),
                  "own_view": ("stock", ("total_supply", 1)), "outside_order": ("issuer", "lock", "held"), "src": FF,
                  "indep": "partly independent", "why": "our own on-chain view is taken as the total supply"},
        "fees": L("fees_usd", A6 + ": DefiLlama fees"),
        "revenue": L("revenue_usd", A6 + ": DefiLlama revenue"),
        "holder_revenue": L(HV_BUYBACK, A6 + ": the on-chain buy scan x the day's price"),
        "holder_value": L(HV_BUYBACK, "CP holder value funding note"),
        "outflows": {"a": L(("usd", "emissions_tokens"), OUT + ": (a) stkAAVE rewards, the measured schedule"),
                     "e": L(("zero", "2026-01-01"), OUT + ": (e) no vesting or release schedule, a declared 0")},
    },
    "Pyth": {
        "circ_fec5861": {"own": ("stock", ("total_supply", 1), ("pyth_unvested_tokens", -1)), "fallback": None,
                         "src": "docs/r22_pyth.md: the mint's supply less every unvested PYTH"},
        "total_supply": L("total_supply", "the mint's supply on Solana"),
        "float": {"lock": (("locked_tokens", 1),), "carry": {"locked_tokens": 9},
                  "issuer": (("treasury_holding_tokens", 1), ("pyth_operator_tokens", 1), ("pyth_issuer_inferred_tokens", 1)),
                  "held": (("pyth_held_buyback_tokens", 1),),
                  "own_view": ("stock", ("total_supply", 1), ("pyth_unvested_tokens", -1)),
                  "outside_order": ("issuer", "lock", "held"),
                  "src": FF + "; the staked positions scan is declared current for 9 days"},
        "fees": L("fees_usd", A6 + ": DefiLlama fees"),
        "revenue": L("revenue_usd", A6 + ": DefiLlama revenue"),
        "holder_revenue": L(HV_BUYBACK, A6 + ": the Council's held buyback x the day's price"),
        "holder_value": L(HV_BUYBACK, "CP holder value funding note"),
        "full_window_only": ("holder_revenue",),
        "outflows": {"e": L(("usd", ("falls", ("stock", ("pyth_unvested_tokens", 1)))), OUT + ": (e) the fall of the "
                            "unvested stock")},
    },
    "Solana": {
        "circ_fec5861": {"own": None, "src": "CoinGecko"},
        "total_supply": L("total_supply", "CoinGecko total supply"),
        "float": {"lock": (("solana_staked_circulating_tokens", 1),), "issuer": (), "held": (), "src": FF},
        "fees": L("fees_usd", A6 + ": DefiLlama fees"),
        "revenue": L("revenue_usd", A6 + ": DefiLlama revenue, the burned half of the base fee"),
        "holder_revenue": L("revenue_usd", A6 + ": the same burn"),
        "holder_value": L("revenue_usd", "CP holder value funding note"),
        "outflows": {"b": L(("usd", "gross_issuance_tokens"), OUT + ": (b) inflation rewards")},
    },
    "OriginTrail": {
        "circ_fec5861": {"own": None, "src": "CoinGecko"},
        "total_supply": L("total_supply", "on-chain totalSupply"),
        "float": {"lock": (("locked_tokens", 1),), "issuer": (), "held": (), "src": FF},
        "fees": L(None, A6 + ": subscriptions plus publishing fees", indep="not recomputed",
                  why="the subscriptions are recognised evenly over their term at build time from the contract's "
                      "schedule; the stored fees_usd holds the direct publishing fees only"),
        "revenue": L(None, A6 + ": = fees", indep="not recomputed", why="as fees"),
        "holder_revenue": L(None, A6 + ": what the subscriptions pay into the staking pool", indep="not recomputed",
                            why="the staker share of the schedule is formed at build time"),
        "holder_value": L(None, "CP holder value funding note", indep="not recomputed", why="as holder revenue"),
        "outflows": {},
    },
}

HEADLINES = ("price", "circulating", "total_supply", "market_cap", "fdv", "free_float", "free_float_market_cap",
             "fees_90d", "fees_annualised", "revenue_90d", "revenue_annualised", "holder_revenue_90d",
             "holder_revenue_annualised", "fdv_over_revenue", "holder_value_yield", "dilution_pct_market_cap",
             "net_holder_yield", "outflow_a_usd_year", "outflow_b_usd_year", "outflow_c_usd_year", "outflow_d_usd_year",
             "outflow_e_usd_year", "outflow_f_usd_year", "float_staked_locked", "float_issuer_treasury",
             "float_held_buybacks")


def window(asof: str) -> list[str]:
    return day_range(shift(asof, -(WINDOW_DAYS - 1)), asof)


def complete_months(asof: str, n: int = 3) -> list[str]:
    """The month-end days of the last n complete calendar months before or at the as-of day."""
    d = dt.date.fromisoformat(asof)
    out = []
    cur = d if (d + dt.timedelta(days=1)).month != d.month else d.replace(day=1) - dt.timedelta(days=1)
    if cur != d:
        cur = d.replace(day=1) - dt.timedelta(days=1)
    while len(out) < n:
        out.append(cur.isoformat())
        cur = cur.replace(day=1) - dt.timedelta(days=1)
    return sorted(out)


def flow_stats(series: dict, asof: str, cadence: str, span: dict | None = None) -> dict:
    """The 90-day sum of a flow line and the days it covers.
    daily: the days in the window that hold a row. A row tagged [span=Nd] holds the N days ending on its date. A day
    with no row is not covered: unknown is never 0.
    weekly: each row covers seven days. monthly: the last three complete calendar months."""
    win = window(asof)
    if cadence == "monthly":
        ends = complete_months(asof)
        held = [d for d in ends if d in series]
        days = sum(int(d[8:10]) for d in held)
        return {"sum": sum(series[d] for d in held) if held else None, "days": days, "rows": len(held),
                "first": held[0] if held else None, "last": held[-1] if held else None,
                "basis": f"{len(held)} complete months to {ends[-1]}"}
    held = [d for d in win if d in series]
    if not held:
        return {"sum": None, "days": 0, "rows": 0, "first": None, "last": None, "basis": "no row in the window"}
    if cadence == "weekly":
        days = 7 * len(held)
    else:
        covered = set()
        for d in held:
            for i in range((span or {}).get(d, 1)):
                if shift(d, -i) >= win[0]:
                    covered.add(shift(d, -i))
        days = len(covered)
    return {"sum": sum(series[d] for d in held), "days": days, "rows": len(held), "first": held[0], "last": held[-1],
            "basis": f"trailing {WINDOW_DAYS} days to {asof}"}


def annualise(st: dict):
    if st["sum"] is None or not st["days"]:
        return None
    return st["sum"] * DAYS_PER_YEAR / st["days"]


def circulating_series(calc: Calc, rule: dict, basis: str) -> tuple[dict, str, str, str]:
    """({day: circulating}, the basis in words, independence, why)."""
    cg = calc.rows.s(calc.p, "circulating_supply")
    if basis == "coingecko":
        return cg, "CoinGecko's circulating (stored circulating_supply)", "independent", ""
    spec = rule["circ_fec5861"]
    indep, why = spec.get("indep", "independent"), spec.get("why", "")
    if indep == "not recomputed":
        return cg, "CoinGecko's circulating stands in: " + spec["src"], indep, why
    own = spec.get("own")
    if own is None and "own_until" not in spec:
        return cg, "CoinGecko's circulating (stored circulating_supply)", "independent", ""
    if "own_until" in spec:
        cut, e = spec["own_until"]
        s = {d: v for d, v in calc.carried(calc.ev(e), limit=CIRC_CARRY_DAYS).items() if d < cut}
        s.update({d: v for d, v in cg.items() if d >= cut})
        return s, spec["src"], indep, why
    s = calc.carried(calc.ev(own), limit=CIRC_CARRY_DAYS)
    fb = spec.get("fallback")
    if fb:
        merged = dict(calc.rows.s(calc.p, fb))
        merged.update(s)
        s = merged
    return s, spec["src"], indep, why


def read_stock(calc: Calc, legs, asof: str, carry: dict | None = None):
    """A signed sum of stock series on the as-of day, each read as its latest row within CARRY_DAYS (or the leg's own
    limit where the rule declares one). None if a leg holds no reading (unknown is never 0)."""
    if not legs:
        return 0.0
    tot = 0.0
    for m, sg in legs:
        s = calc.carried(calc.ev(m), limit=(carry or {}).get(m, CARRY_DAYS))
        if asof not in s:
            return None
        tot += sg * s[asof]
    return tot


def free_float_on(calc: Calc, fl: dict, circ_now, day: str) -> tuple[dict, float | None]:
    """({"lock", "issuer", "held"[, "counted_not_circulating"]}, free float) on one day: circulating less the three
    components, each read as its latest row. Where the rule names our own wider view of circulating, only the part of a component that sits inside
    the circulating figure in use comes off: what that figure already leaves out is taken off the components first,
    in the declared order, so no token comes off twice."""
    lock = read_stock(calc, fl.get("lock", ()), day, fl.get("carry"))
    if lock is None and fl.get("lock_alt"):
        lock = read_stock(calc, fl["lock_alt"], day)
    if lock is not None and fl.get("lock_less"):
        less = read_stock(calc, fl["lock_less"], day)
        lock = None if less is None else max(0.0, lock - less)
    issuer = read_stock(calc, fl.get("issuer", ()), day)
    heldb = read_stock(calc, fl.get("held", ()), day)
    if heldb is not None and fl.get("held_less"):
        less = read_stock(calc, fl["held_less"], day)
        heldb = None if less is None else max(0.0, heldb - less)
    comp = {"lock": lock, "issuer": issuer, "held": heldb}
    if fl.get("own_view") and circ_now is not None and None not in comp.values():
        own = calc.carried(calc.ev(fl["own_view"]), limit=CIRC_CARRY_DAYS).get(day)
        if own is not None:
            # Jake's supply rule of 2026-12-12, points 2 and 3: tokens the circulating figure counts that our own view
            # leaves out (unvested or still locked: Ether.fi's team tokens, Pyth's other vesting locks, NEAR's locked
            # lockups) come off the free float
            comp["counted_not_circulating"] = max(0.0, circ_now - own)
            rem = max(0.0, own - circ_now)        # what the circulating figure already leaves out comes off once
            if fl.get("outside_cap"):
                capv = read_stock(calc, fl["outside_cap"], day)
                rem = min(rem, capv) if capv is not None else rem
            for k in fl.get("outside_order", ("issuer", "lock", "held")):
                take = min(comp[k], rem)
                comp[k], rem = comp[k] - take, rem - take
    ff = None
    if circ_now is not None and None not in comp.values():
        ff = circ_now - comp["lock"] - comp["issuer"] - comp["held"] - comp.get("counted_not_circulating", 0.0)
    return comp, ff


def recompute_project(rows: Rows, project: str, asof: str, basis: str) -> dict:
    rule = RULES[project]
    calc = Calc(rows, project, asof)
    win = window(asof)
    out: dict = {}

    def put(key, value, days=None, indep="independent", why="", inputs="", note=""):
        out[key] = {"value": value, "days": days, "independence": indep if value is not None else
                    ("not recomputed" if indep != "independent" or why else "no value"), "why": why,
                    "inputs": inputs, "note": note}

    # price
    held = [d for d in win if d in calc.price]
    price = calc.price.get(asof)
    put("price", price, len(held), inputs="price_usd", note=f"last day held {held[-1] if held else None}")

    # circulating and market cap
    circ, circ_words, c_ind, c_why = circulating_series(calc, rule, basis)
    circ_c = calc.carried(circ, limit=CIRC_CARRY_DAYS) if basis == "fec5861" else circ
    circ_now = circ_c.get(asof)
    put("circulating", circ_now, len([d for d in win if d in circ_c]), c_ind, c_why, inputs=circ_words)
    mcap_days = {d: calc.price[d] * circ_c[d] for d in win if d in calc.price and d in circ_c}
    mcap_now = price * circ_now if price is not None and circ_now is not None else None
    mcap_avg = sum(mcap_days.values()) / len(mcap_days) if mcap_days else None
    put("market_cap", mcap_now, len(mcap_days), c_ind, c_why, inputs="price_usd x circulating")
    out["_market_cap_avg"] = {"value": mcap_avg, "days": len(mcap_days), "independence": c_ind, "why": c_why,
                              "inputs": "the mean of price x circulating over the days both hold", "note": ""}

    # total supply and FDV
    ts_rule = rule["total_supply"]
    ts = calc.carried(calc.ev(ts_rule["e"]))
    ts_now = ts.get(asof)
    put("total_supply", ts_now, len([d for d in win if d in ts]), inputs=str(ts_rule["e"]))
    put("fdv", price * ts_now if price is not None and ts_now is not None else None, len([d for d in win if d in ts]),
        inputs="price_usd x total supply")

    # free float
    fl = rule["float"]
    f_ind, f_why = fl.get("indep", "independent"), fl.get("why", "")
    comp, ff = free_float_on(calc, fl, circ_now, asof)
    if c_ind != "independent" and f_ind == "independent":
        f_ind, f_why = c_ind if c_ind != "not recomputed" else "partly independent", c_why
    put("float_staked_locked", comp["lock"], None, f_ind, f_why, inputs=str(fl.get("lock", ())))
    put("float_issuer_treasury", comp["issuer"], None, f_ind, f_why, inputs=str(fl.get("issuer", ())))
    put("float_held_buybacks", comp["held"], None, f_ind, f_why, inputs=str(fl.get("held", ())))
    out["_float_counted_not_circulating"] = {
        "value": comp.get("counted_not_circulating"), "days": None, "independence": f_ind, "why": f_why,
        "inputs": "circulating in use less our own view, where the figure in use is the larger", "note": ""}
    put("free_float", ff, None, f_ind, f_why, inputs="circulating - staked/locked - issuer/treasury - held buybacks")
    put("free_float_market_cap", price * ff if price is not None and ff is not None else None, None, f_ind, f_why,
        inputs="price_usd x free float")

    # the three revenue lines and the credited holder value
    lines, spans = {}, {}
    for key in ("fees", "revenue", "holder_revenue", "holder_value"):
        r = rule.get(key)
        if r is None or r["e"] is None:
            lines[key] = (None, r)
            continue
        calc.span = {}
        s = calc.ev(r["e"])
        spans[key] = dict(calc.span)
        for m in r["drop_latest"]:
            leg = calc.rows.s(project, m)
            if leg and max(leg) in s and max(leg) >= shift(asof, -3):
                s.pop(max(leg))                     # the provisional latest day, held back as the build holds it back
        lines[key] = (s, r)
    if rule.get("same_days"):
        # the three lines are compared on the same days: each is cut at the earliest last day among them
        lasts = [max((d for d in win if d in s), default=None) for k, (s, r) in lines.items()
                 if k != "holder_value" and s is not None]
        if lasts and None not in lasts:
            cut = min(lasts)
            for k in ("fees", "revenue", "holder_revenue"):
                s, r = lines[k]
                if s is not None:
                    lines[k] = ({d: v for d, v in s.items() if d <= cut}, r)
    stats = {}
    for key, (s, r) in lines.items():
        if s is None:
            stats[key] = None
            if key != "holder_value":
                why = (r or {}).get("why") or "no series is held"
                ind = (r or {}).get("indep", "not recomputed")
                put(f"{key}_90d", None, 0, ind, why)
                put(f"{key}_annualised", None, 0, ind, why)
            continue
        st = flow_stats(s, asof, r["cadence"], spans.get(key))
        stats[key] = st
        if key != "holder_value":
            put(f"{key}_90d", st["sum"], st["days"], r["indep"], r["why"], inputs=str(r["e"]), note=st["basis"])
            if key in rule.get("full_window_only", ()) and st["days"] < WINDOW_DAYS - 7:
                put(f"{key}_annualised", None, st["days"], "independent",
                    f"the line covers {st['days']} of {WINDOW_DAYS} days; it is not annualised from a part window "
                    "(the reader reads 'waiting on data', docs/r45k_round.md R45l)", inputs=str(r["e"]), note=st["basis"])
                out[f"{key}_annualised"]["independence"] = "held back by rule"
                continue
            put(f"{key}_annualised", annualise(st), st["days"], r["indep"], r["why"], inputs=str(r["e"]), note=st["basis"])
    rev_ann = out["revenue_annualised"]["value"]
    fdv = out["fdv"]["value"]
    put("fdv_over_revenue", fdv / rev_ann if fdv is not None and rev_ann else None, out["revenue_annualised"]["days"],
        out["revenue_annualised"]["independence"] if rev_ann else "not recomputed", out["revenue_annualised"]["why"],
        inputs="FDV / revenue (annualised)")

    # holder value yield
    hv_rule = rule.get("holder_value")
    hv = stats.get("holder_value")
    hv_mcap = mcap_avg
    if rule.get("hv_since"):
        sub = [v for d, v in mcap_days.items() if d >= rule["hv_since"]]
        hv_mcap = sum(sub) / len(sub) if sub else None
    hvy = annualise(hv) / hv_mcap if hv and annualise(hv) is not None and hv_mcap else None
    hv_ind = (hv_rule or {}).get("indep", "not recomputed")
    hv_why = (hv_rule or {}).get("why", "")
    if hvy is not None and c_ind != "independent" and hv_ind == "independent":
        hv_ind, hv_why = "partly independent", c_why
    put("holder_value_yield", hvy, hv["days"] if hv else 0, hv_ind, hv_why,
        inputs="credited holder value (annualised) / average market cap")

    # the outflow legs and dilution
    total_usd_year, legs_ok, legs_ind, legs_why, days_min = 0.0, True, "independent", [], None
    for cat in "abcdef":
        r = rule["outflows"].get(cat)
        key = f"outflow_{cat}_usd_year"
        if r is None:
            put(key, None, None, "independent", "", note="no leg declared")
            out[key]["independence"] = "no leg declared"
            continue
        if r["e"] is None:
            put(key, None, 0, r["indep"], r["why"])
            legs_ok = False
            legs_why.append(f"({cat}) {r['why']}")
            continue
        calc.span = {}
        s = calc.ev(r["e"])
        st = flow_stats(s, asof, r["cadence"], dict(calc.span))
        v = annualise(st)
        cap = r.get("cap_year")
        if v is not None and cap:
            # the ending-schedule rule (docs/r45i_lane_dild.md item 6): a leg that is running out cannot release more
            # in the year ahead than it still holds; the $ figure is scaled by the same token ratio
            calc.span = {}
            tok = flow_stats(calc.ev(cap["tokens"]), asof, r["cadence"], dict(calc.span))
            left = calc.carried(calc.ev(cap["left"])).get(asof)
            tok_year = annualise(tok)
            if tok_year and left is not None and tok_year > max(left, 0.0):
                v = v * max(left, 0.0) / tok_year
        put(key, v, st["days"], r["indep"], r["why"], inputs=str(r["e"]), note=st["basis"])
        if v is None:
            legs_ok = False
            legs_why.append(f"({cat}) no row in the window")
            continue
        total_usd_year += v
        days_min = st["days"] if days_min is None else min(days_min, st["days"])
        if r["indep"] != "independent":
            legs_ind = "partly independent"
            legs_why.append(f"({cat}) {r['why']}")
    if not rule["outflows"]:
        put("dilution_pct_market_cap", None, 0, "not recomputed", "no outflow category is assigned to this project")
    elif legs_ok and mcap_avg:
        ind = legs_ind if c_ind == "independent" else "partly independent"
        put("dilution_pct_market_cap", total_usd_year / mcap_avg, days_min, ind,
            "; ".join(legs_why + ([c_why] if c_ind != "independent" else [])),
            inputs="the outflow legs at each day's price (annualised) / average market cap")
    else:
        put("dilution_pct_market_cap", None, 0, "not recomputed", "; ".join(legs_why))
    dil = out["dilution_pct_market_cap"]["value"]
    nhy_note = ""
    if dil is not None and hv_rule and hv_rule["cadence"] == "monthly" and mcap_avg:
        # the reader's rule 9 (audit Data rows "@<month>"): where holder value is monthly, net holder yield nets the
        # outflows over the same three complete months
        ends = complete_months(asof)
        lo = ends[0][:8] + "01"
        tot = 0.0
        for cat in "abcdef":
            r = rule["outflows"].get(cat)
            if r is None or r["e"] is None:
                continue
            calc.span = {}
            sm = {d: v for d, v in calc.ev(r["e"]).items() if lo <= d <= ends[-1]}
            if sm:
                tot += sum(sm.values()) * DAYS_PER_YEAR / len(sm)
        dil = tot / mcap_avg
        nhy_note = "the outflows are netted over the holder value's own three complete months"
    if "holder_revenue" in rule.get("full_window_only", ()) and out["holder_revenue_annualised"]["value"] is None:
        put("net_holder_yield", None, 0, "independent", out["holder_revenue_annualised"]["why"])
        out["net_holder_yield"]["independence"] = "held back by rule"
    elif hvy is not None and dil is not None:
        ind = "independent" if (hv_ind == "independent" and out["dilution_pct_market_cap"]["independence"] == "independent") \
            else "partly independent"
        put("net_holder_yield", hvy - dil, days_min, ind, "; ".join(x for x in (hv_why, out["dilution_pct_market_cap"]["why"]) if x),
            inputs="holder value yield - dilution % of market cap", note=nhy_note)
    else:
        put("net_holder_yield", None, 0, "not recomputed",
            "; ".join(x for x in (hv_why, out["dilution_pct_market_cap"]["why"]) if x))
    return out


def recompute(db: str, asof: str | None = None, basis: str = "coingecko", projects: list[str] | None = None) -> dict:
    projects = projects or project_names()
    rows = Rows(db, projects)
    asof = asof or rows.last_day(projects)
    return {"asof": asof, "basis": basis, "db": os.path.basename(db),
            "projects": {p: recompute_project(rows, p, asof, basis) for p in projects}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("db")
    ap.add_argument("--asof", default=None, help="the as-of day; default: the last day a price is held")
    ap.add_argument("--basis", default="both", choices=("coingecko", "fec5861", "both"))
    ap.add_argument("--out", default=None, help="write the result as JSON")
    a = ap.parse_args(argv)
    res = {b: recompute(a.db, a.asof, b) for b in (("coingecko", "fec5861") if a.basis == "both" else (a.basis,))}
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=1)
    for b, r in res.items():
        print(f"basis {b}, as-of {r['asof']}")
        n = sum(1 for p in r["projects"].values() for k, v in p.items() if not k.startswith("_") and v["value"] is not None)
        t = sum(1 for p in r["projects"].values() for k in p if not k.startswith("_"))
        print(f"  {n} of {t} headline values recomputed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
