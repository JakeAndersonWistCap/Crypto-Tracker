"""
fetch/llama.py — tier 1: DefiLlama free endpoints.

Free and unauthenticated: fees, revenue, holders revenue, protocol TVL, chain TVL, stablecoin
supply by chain, and the RWA category aggregated per chain. That is the demand side.

NOT available free, and deliberately not attempted here:
  * emissions / unlocks         — Pro tier, separate API plan
  * per-protocol-version fees   — Pro tier (Uniswap needs fees split by version)
Both are written to the Gap Report rather than approximated.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

import pandas as pd

from .logcache import DailyChecks
from .base import Http, LogEntry, point, tidy, today, window

log = logging.getLogger("token_metrics.fetch.llama")

SOURCE = "defillama"
TVL_STOP_FLOOR_S = 40.0           # the tvl tier stops before a project when less than this (or its slowest) is left
TVL_CURSOR_KEY = "defillama_tvl:cursor"
FEES_CURSOR_KEY = "defillama:cursor"     # R30 item 1: the fees tier resumes where it stopped, as the TVL tier does
# R43 lane RV: a series whose newest served day is within this many days before yesterday is LAGGING (its project is not
# marked read for the day); further back it is taken as ended. Also the reach of the stalest-first order.
SERIES_ENDED_DAYS = 14
# Named here so the skip message and store.ABSENT_RECHECK_DAYS cannot drift apart in prose.
ABSENT_RECHECK_NOTE = "14 days without an attempt (store.ABSENT_RECHECK_DAYS)"
TIER = 1
API = "https://api.llama.fi"
STABLES = "https://stablecoins.llama.fi"
YIELDS = "https://yields.llama.fi"

# How the parent/child restructure check reads "recently", and how far the daily level must
# have fallen below what the reported total implies. Blunt on purpose: this is not a sensitivity
# dial for ordinary variation — a listing does not report a month's fees and a near-empty week at
# the same time unless something structural has happened to it.
RESTRUCTURE_RECENT_DAYS = 7
RESTRUCTURE_FACTOR = 10.0

PRO_ONLY = {
    "emissions_tokens": "DefiLlama emissions/unlocks is Pro tier (separate API plan) — not fetched",
    "fees_by_version": "DefiLlama per-version fee breakdown is Pro tier — Uniswap implied burn needs it",
}



def constant_price_tvl(j: dict) -> tuple[list, str]:
    """C15 (round 3 W1): the protocol's daily token amounts (`tokens`) x each token's price ON THE LATEST DAY
    (`tokensInUsd` ÷ `tokens` that day) — the TVL in native units, valued at one date's prices. A token absent on the
    latest day has no price and is left out; the note gives the share of the first day's TVL so covered."""
    amts, usds = j.get("tokens") or [], j.get("tokensInUsd") or []
    if not amts or not usds:
        return [], "no tokens / tokensInUsd in the response"
    last_a, last_u = amts[-1].get("tokens") or {}, (usds[-1].get("tokens") or {}) if usds[-1].get("date") == \
        amts[-1].get("date") else {}
    if not last_u:
        return [], "the latest tokens and tokensInUsd rows are not the same day"
    price = {t: last_u[t] / a for t, a in last_a.items() if a and t in last_u and last_u[t] is not None}
    by_usd = {u["date"]: u.get("tokens") or {} for u in usds}
    rows, cover = [], None
    year_ago = amts[-1]["date"] - 365 * 86_400
    for row in amts:
        tk = row.get("tokens") or {}
        val = sum(a * price[t] for t, a in tk.items() if t in price and a is not None)
        rows.append((datetime.fromtimestamp(row["date"], tz=timezone.utc), val))
        if cover is None and row["date"] >= year_ago and (u := by_usd.get(row["date"])):
            tot = sum(v for v in u.values() if v)
            cover = (sum(v for t, v in u.items() if v and t in price) / tot, row["date"]) if tot else None
    return rows, (f"{len(price)} token(s) priced at {datetime.fromtimestamp(amts[-1]['date'], tz=timezone.utc).date()}"
                  + (f"; {cover[0]:.1%} of the TVL a year earlier "
                     f"({datetime.fromtimestamp(cover[1], tz=timezone.utc).date()}) is in tokens so priced"
                     if cover else ""))

def window_start_price_tvl(j: dict) -> tuple[list, list, str]:
    """P3-3c: the TVL change at START-OF-WINDOW prices, for every window that ends on the latest day E.

    For a window starting on day S: Σ_t amount_t(E) × price_t(S) ÷ Σ_t amount_t(S) × price_t(S) — both days' token
    amounts at S's prices, so a price move cancels and only the amounts count. price_t(S) = tokensInUsd ÷ tokens on S;
    a token with no price on S (no USD value, or no amount) is EXCLUDED from both sides, never valued at 0.
    Returns (ratio rows [(S, R(S))], coverage rows [(S, C(S))], note):
      R(S) = Σ_{t priced on S} amount_t(E) × price_t(S) ÷ Σ_{t priced on S} tokensInUsd_t(S)   (change = R − 1)
      C(S) = the share of the latest day's TVL (tokensInUsd on E) held in tokens priced on S.
    A day with no priced TVL has no row (unknown, never 0). Every row is relative to E: the whole history is rewritten
    by each read and carries E in its source, so a reader can take one basket only."""
    amts, usds = j.get("tokens") or [], j.get("tokensInUsd") or []
    if not amts or not usds:
        return [], [], "no tokens / tokensInUsd in the response"
    # ONE ROW A UTC DAY, the day's last (DefiLlama appends an intraday row for today, e.g. 08:09:47 beside 00:00)
    a_by = {int(r["date"]) // 86_400 * 86_400: r.get("tokens") or {}
            for r in sorted(amts, key=lambda r: r.get("date") or 0) if r.get("date") is not None}
    u_by = {int(r["date"]) // 86_400 * 86_400: r.get("tokens") or {}
            for r in sorted(usds, key=lambda r: r.get("date") or 0) if r.get("date") is not None}
    both = sorted(set(a_by) & set(u_by))
    if not both:
        return [], [], "tokens and tokensInUsd share no day"
    e = both[-1]
    a_e = {t: float(a) for t, a in a_by[e].items() if a is not None}
    u_e = {t: float(u) for t, u in u_by[e].items() if u is not None and u > 0}
    tvl_e = sum(u_e.values())
    if tvl_e <= 0:
        return [], [], f"no priced TVL on the latest day {datetime.fromtimestamp(e, tz=timezone.utc).date()}"
    ratio, cover = [], []
    for d in both:
        a_d, u_d = a_by[d], u_by[d]
        px = {t: float(u_d[t]) / float(a) for t, a in a_d.items()
              if a is not None and float(a) > 0 and u_d.get(t) is not None and float(u_d[t]) > 0}
        v = sum(float(u_d[t]) for t in px)
        if v <= 0:
            continue
        x = sum(a_e.get(t, 0.0) * p for t, p in px.items())
        when = datetime.fromtimestamp(d, tz=timezone.utc)
        ratio.append((when, x / v))
        cover.append((when, sum(u for t, u in u_e.items() if t in px) / tvl_e))
    e_day = datetime.fromtimestamp(e, tz=timezone.utc).date()
    return ratio, cover, (f"{len(ratio)} start day(s) against the basket of {e_day} ({len(a_e)} token(s), TVL "
                          f"{tvl_e:,.0f})")


def _sum_children(per: dict) -> tuple[list, list]:
    """[(day, sum)] over named children's {day: value}: a child counts from its first day (before it, it was not
    listed); a day inside a child's span that it does not report is refused, never filled with 0. And the refused."""
    spans = {k: min(v) for k, v in per.items()}
    rows, refused = [], []
    for d in sorted(set().union(*per.values())):
        live = [k for k in per if spans[k] <= d]
        short = [k for k in live if d not in per[k]]
        if short:
            refused.append(f"{d.date()} ({', '.join(short)})")
            continue
        rows.append((d, sum(per[k][d] for k in live)))
    return rows, refused


def _day_map(rows) -> dict:
    """{UTC day: value} from [(datetime|ts, value)] — a repeated day is an error, never added (Morpho 2026-09-23)."""
    out = {}
    for d, v in rows:
        if v is None:
            continue
        ts = pd.Timestamp(int(d), unit="s") if isinstance(d, (int, float)) else pd.Timestamp(d)
        day = (ts.tz_convert(None) if ts.tzinfo is not None else ts).normalize()
        if day in out:
            raise ValueError(f"two points on {day.date()} ({out[day]} and {v}) — not a daily series")
        out[day] = float(v)
    return out


def children_reconcile(parent: dict, children: dict, split_on=None, tol: float = 0.02, recent_days: int = 30,
                       min_days: int = 14) -> dict:
    """P3-3a: does a DefiLlama parent still carry its children, and if a split is declared, may the history be restated?

    parent: {day: value} (the parent slug's own chart); children: {slug: {day: value}}. Σ children per day by
    _sum_children (a child counts from its first day; a day a live child misses is refused, never a 0).
      carries   — over the last `recent_days` days both hold, Σ parent and Σ children agree within `tol`.
      overlap   — the days BEFORE `split_on` (every common day when no split is declared) both hold: their count,
                  Σ parent, Σ children and |Σ children − Σ parent| ÷ Σ parent.
      verdict   — "carries" (no split declared and the parent carries them); "split" (no split declared, the parent no
                  longer carries them — a human dates it); with a split declared: "restate" when the overlap has at
                  least `min_days` days and reconciles within `tol` (the children's sum replaces the whole history),
                  else "break" (the parent's history is kept to the split, the children's sum from it: rule 10).
    """
    rows, refused = _sum_children(children) if children and all(children.values()) else ([], [])
    kids = dict(rows)
    common = sorted(set(parent) & set(kids))
    if not common:
        return {"verdict": "no_overlap", "carries": False, "children_rows": rows, "refused": refused,
                "recent": None, "overlap": {"days": 0, "parent_sum": 0.0, "children_sum": 0.0, "pct_diff": None,
                                            "first": None, "last": None}}
    end = common[-1]
    rec = [d for d in common if (end - d).days < recent_days]
    rp, rc = sum(parent[d] for d in rec), sum(kids[d] for d in rec)
    carries = abs(rc - rp) <= tol * max(abs(rp), abs(rc)) if (rp or rc) else True
    split = pd.Timestamp(split_on).normalize() if split_on else None
    ov = [d for d in common if split is None or d < split]
    op, oc = sum(parent[d] for d in ov), sum(kids[d] for d in ov)
    pct = (abs(oc - op) / abs(op)) if op else (0.0 if not oc else None)
    if split is None:
        verdict = "carries" if carries else "split"
    else:
        verdict = "restate" if (len(ov) >= min_days and pct is not None and pct <= tol) else "break"
    return {"verdict": verdict, "carries": carries, "children_rows": rows, "refused": refused,
            "recent": {"days": len(rec), "parent_sum": rp, "children_sum": rc},
            "overlap": {"days": len(ov), "parent_sum": op, "children_sum": oc, "pct_diff": pct,
                        "first": ov[0] if ov else None, "last": ov[-1] if ov else None}}


def reconcile_text(r: dict, tol: float = 0.02) -> str:
    o, rc = r["overlap"], r.get("recent") or {}
    pct = "n/a" if o["pct_diff"] is None else f"{o['pct_diff']:.3%}"
    span = f"{o['first'].date()}..{o['last'].date()}" if o["first"] is not None else "no common day"
    return (f"overlap {o['days']} day(s) {span}: parent {o['parent_sum']:,.2f} vs Σ children {o['children_sum']:,.2f} "
            f"({pct}, tolerance {tol:.0%}); last {rc.get('days', 0)} common day(s): parent "
            f"{rc.get('parent_sum', 0):,.2f} vs Σ children {rc.get('children_sum', 0):,.2f}")


def _handover_ok(old: dict, new: dict, ho: dict) -> tuple[bool, str]:
    """A declared change of the children summed (G9 A2) takes effect from ho['on'] only when the OLD set's sum and the
    NEW set's sum agree before that day: >= min_days common days (default 14), median |new − old| ÷ old <= max_median_diff
    (default 0.5%) — FDV_TOTAL_HISTORY's rule. A child migrating INTO the set holds ~nothing before the switch, so a real
    migration passes; a child that adds unrelated TVL fails, and the old set stands."""
    on = pd.Timestamp(ho["on"])
    a, _ = _sum_children(old)
    b, _ = _sum_children(new)
    a, b = dict(a), dict(b)
    common = sorted(d for d in set(a) & set(b) if d < on and a[d] > 0)
    need, tol = int(ho.get("min_days", 14)), float(ho.get("max_median_diff", 0.005))
    if len(common) < need:
        return False, f"overlap check NOT passed — {len(common)} common day(s) before {on.date()} (< {need}); old set stands"
    diffs = sorted(abs(b[d] - a[d]) / a[d] for d in common)
    med = diffs[len(diffs) // 2]
    if med > tol:
        return False, f"overlap check NOT passed — median diff {med:.3%} > {tol:.1%} over {len(common)} day(s); old set stands"
    return True, f"overlap check passed — median diff {med:.3%} over {len(common)} day(s)"


class DefiLlama:
    # TWO TIERS (Round G5 item 3, Jake's 06:30 run: "defillama" timed out at 150 s doing real work — 69 calls, 136 s in
    # requests, slowest /protocol/morpho 21.5 s). part="fees": the daily fees / revenue summaries and the restructure
    # check (the headline reads); part="tvl": the multi-MB /protocol, chain TVL, stablecoin, DEX-volume and RWA reads,
    # tier "defillama_tvl". They run concurrently, each inside its own budget, and keep separate once-a-day marks.
    PARTS = ("fees", "tvl")
    # R30 item 1: EVERY FRAME THIS ADAPTER ADDS IS WHOLE WHEN ADDED — one series read in full from its call(s), or a sum
    # added only once every leg was read (_protocol_tvl_parts, rwa, rwa_share store complete days only). A stock in it is
    # never a partial scan, so a timed-out DefiLlama tier keeps every frame it produced, stocks included, and the marks
    # it set before the cut-off (fetch._abandon); G11 E's stock drop is for scans summed as they go.
    WHOLE_FRAMES = True

    def __init__(self, known_absent: set | None = None, stored_long=None, part: str = "all"):
        self.part = part
        self.http = Http(min_interval=0.25)
        # The store as of the run's start — read only to find summed days stored PARTIAL before
        # 2026-10-05 (source "[missing: …]"), which the next complete run re-stores (_sum_slugs).
        self.stored_long = stored_long
        self._rwa_by_chain: pd.DataFrame | None = None
        self._memo: dict = {}
        self.daily = DailyChecks()
        self._today = str(today().date())
        # (source, project) pairs whose endpoint 404'd and has never worked — see
        # store.known_absent. DERIVED FROM THE STORE, not declared in config: the list is
        # whatever has actually been observed, so it cannot go stale against reality and there
        # is no hand-maintained register to disagree with the run log.
        self.known_absent = known_absent or set()

    def _stored(self, name: str, metric: str) -> bool:
        """Any row of (name, metric) in the store as of the run's start."""
        st = self.stored_long
        if st is None or getattr(st, "empty", True):
            return False
        return bool(((st["project"] == name) & (st["metric"] == metric)).any())

    @staticmethod
    def _history_days() -> int:
        import config                                      # noqa: PLC0415
        return int(config.TRAJECTORY["history_days"])

    def _absent(self, name: str, what: str, out) -> bool:
        """True when this pair is a known-absent resource, and the skip is logged as one."""
        if (SOURCE, name) not in self.known_absent:
            return False
        # skipped, NOT failed and NOT unconfigured. It produced no error because no call was
        # made, and it is not a missing config entry — the entry is right and the resource is
        # not there. The Run Log's SKIPPED column is what surfaces it.
        out.skipped(SOURCE, name, f"{what}: KNOWN ABSENT — this endpoint 404'd and has never "
                                  f"returned anything for this project. Not called. It is "
                                  f"retried automatically after "
                                  f"{ABSENT_RECHECK_NOTE}.", TIER)
        return True

    # ------------------------------------------------------------------ fees & revenue
    def _summary(self, slug: str, data_type: str) -> dict:
        # MEMOISED FOR THE RUN (2026-09-28): check_restructure and the Morpho guard re-read
        # payloads fees() had just fetched — ~20 duplicate calls a run. A failure is not cached.
        key = (slug, data_type)
        if key not in self._memo:
            self._memo[key] = self.http.get(f"{API}/summary/fees/{slug}", params={"dataType": data_type})
        return self._memo[key]

    def _chain_breakdown(self, project: dict, slug: str, spec: dict, window_days, out) -> None:
        """R7.A2a (Jake 2026-11-16, Pendle's revenue row like for like): the named chains' share of a DefiLlama series,
        per day, from the same payload's totalDataChartBreakdown ({chain: {listing: $}}) — stored under its own metric.
        A chain absent on a day is DefiLlama booking nothing there that day (its own 0)."""
        name = project["name"]
        chains = tuple(spec["chains"])
        try:
            j = self._summary(slug, spec.get("data_type", "dailyRevenue"))
            br = j.get("totalDataChartBreakdown") or []
            if not br:
                raise ValueError("no totalDataChartBreakdown in the payload")
            rows = [(datetime.fromtimestamp(ts, tz=timezone.utc),
                     sum(float(v) for c in chains for v in ((day or {}).get(c) or {}).values()))
                    for ts, day in br]
            out.add(window(tidy(rows, name, spec["metric"], f"{SOURCE}:{slug}:{spec.get('data_type', 'dailyRevenue')}"
                                f"[{'+'.join(chains)}]", TIER), window_days), SOURCE, name,
                    f"{spec['metric']} = {slug}:{spec.get('data_type', 'dailyRevenue')} breakdown, {' + '.join(chains)}",
                    TIER)
        except Exception as e:  # noqa: BLE001 — a failed source must not kill the run
            out.fail(SOURCE, name, f"{spec['metric']}: {slug} breakdown: {e}", TIER)

    @staticmethod
    def _chart(j: dict):
        return [(datetime.fromtimestamp(ts, tz=timezone.utc), v)
                for ts, v in (j.get("totalDataChart") or [])]

    def _protocol(self, slug: str) -> dict:
        """/protocol/{slug}, MEMOISED FOR THE RUN (A, 2026-10-05): protocol_tvl and lending_supply
        each downloaded the same multi-MB payload."""
        key = ("protocol", slug)
        if key not in self._memo:
            self._memo[key] = self.http.get(f"{API}/protocol/{slug}")
        return self._memo[key]

    def _fees_listing(self) -> list:
        """/overview/fees — every protocol DefiLlama lists with fees, with its `slug` and
        `parentProtocol`. Memoised for the run; charts excluded (the listing only)."""
        key = ("overview", "fees")
        if key not in self._memo:
            j = self.http.get(f"{API}/overview/fees", params={"excludeTotalDataChart": "true",
                                                             "excludeTotalDataChartBreakdown": "true"})
            rows = j.get("protocols") if isinstance(j, dict) else None
            if not isinstance(rows, list):
                raise ValueError(f"no `protocols` list (keys {sorted(j)[:10] if isinstance(j, dict) else type(j).__name__})")
            self._memo[key] = rows
        return self._memo[key]

    def _summary_chart(self, slug: str, data_type: str):
        return self._chart(self._summary(slug, data_type))

    # ===== A CHILD ENTRY IS NOT A SLUG. Fixed 2026-09-22 after it cost 11 run-log failures. =====
    #
    # `childProtocols` is a list of OBJECTS carrying `name` and `defillamaId` — not the strings
    # the first version assumed. `str(k)` on one of them yields the dict's repr, which then went
    # into the URL verbatim: GET /summary/fees/{'name': 'Chainlink Requests', ...} -> HTTP 404,
    # for every child of every parent, on every run.
    #
    # DefiLlama's own slug for a listing is its name lowercased with spaces hyphenated, which is
    # how "Morpho Blue" is morpho-blue and "ether.fi Stake" is ether.fi-stake — note that the dot
    # is kept, because the slug is not sanitised beyond the space. The rule is APPLIED, NOT
    # TRUSTED: a derived slug that does not resolve is logged and the child dropped (see the
    # caller), and the totals_agree test means a slug that resolved to the WRONG listing cannot
    # produce a false restructure report — its 30-day figure simply will not sum to the parent's.
    # `slug` is preferred whenever the payload carries one, so the derivation is the fallback and
    # not the mechanism.
    @staticmethod
    def _child_slug(entry) -> str | None:
        if isinstance(entry, str):
            return entry.strip() or None
        if not isinstance(entry, dict):
            return None
        for key in ("slug", "name"):
            v = entry.get(key)
            if isinstance(v, str) and v.strip():
                return v.strip().lower().replace(" ", "-")
        return None

    # ===== A PARENT WHOSE CHILDREN CARRY THE FEES. Added 2026-09-23. =====
    #
    # ** THE FAILURE THIS CATCHES LEAVES NO ERROR ANYWHERE. ** DefiLlama restructured Morpho on
    # 2026-09-12 into a parent with two children. The parent's slug kept working, kept returning
    # 200, and kept returning a daily series — but that series was no longer the protocol's fees.
    # It became morpho-midnight's alone, to the cent, while morpho-blue's ~$600K/day went to the
    # child. Stored fees fell from ~$575K/day to $2.13, and the only thing that noticed was a
    # human reading the sheet eleven days later.
    #
    # THE ARITHMETIC THAT EXPOSES IT: the parent's own total30d still equals the SUM of its
    # children's — DefiLlama has not lost the money, it has moved where it is reported. So a
    # parent whose DAILY chart no longer sums to its children's daily charts, while its TOTAL
    # still does, has been restructured. Both halves are needed: the totals agreeing is what
    # rules out "the protocol genuinely collapsed", and the dailies disagreeing is what rules out
    # "nothing happened".
    #
    # IT REPORTS, IT DOES NOT REWIRE. Which child to take, and whether to declare a handover, is
    # a decision about what a column MEANS — and a slug swapped automatically would silently
    # redefine a series that already has a year of history under the old definition. The row
    # names the children and their totals so the decision is made against numbers.
    def check_restructure(self, project: dict, out) -> None:
        slug, name = project.get("defillama_fees_slug"), project["name"]
        if not slug or (SOURCE, name) in self.known_absent or (f"{SOURCE}:fees", name) in self.known_absent:
            # A pair the store has already seen 404 and never succeed is not called again here
            # either — the politeness rule is about the endpoint, not about which check wants it.
            # Nor one declared absent (Plume's fees 400, 2026-09-28: this check still called it).
            return
        # ONCE A DAY (2026-09-28). A listing restructure is not an intraday event.
        if not self.daily.due(f"defillama:restructure:{slug}", self._today):
            return
        if project.get("defillama_restructure"):
            # ALREADY DIAGNOSED. This generic check exists to catch an UNDECLARED restructure —
            # Morpho was the case it was built for. Once one has been investigated and recorded
            # in config, _fees_with_restructure_guard is the specific mechanism that reports and
            # auto-recovers it; running this generic check alongside it would raise a second,
            # redundant flag for the same fact every run.
            return
        try:
            parent = self._summary(slug, "dailyFees")
            self.daily.done(f"defillama:restructure:{slug}", self._today)
        except Exception as e:  # noqa: BLE001 — a failed check must not kill the run
            # ONE CAUSE, ONE ROW. fees() has just called the same endpoint and reported the same
            # failure; a second Run Log entry for it would make one dead slug look like two
            # problems. Logged so the check's own silence is explicable, not re-reported.
            log.info("%s: restructure check skipped, %s did not answer (%s)", name, slug, e)
            return

        kids, unnamed = [], 0
        for entry in (parent.get("childProtocols") or []):
            k = self._child_slug(entry)
            if k:
                kids.append(k)
            else:
                unnamed += 1
        if unnamed:
            log.info("%s: %d child entr(ies) of %s carry no name to resolve a slug from",
                     name, unnamed, slug)
        if not kids:
            return
        # A slug that is ITSELF a child is not a restructure — it is the state after one, and
        # config says so. Recorded rather than warned about.
        if parent.get("parentProtocol"):
            log.info("%s: slug %r is a CHILD of %s", name, slug, parent["parentProtocol"])

        # ===== THE DISCRIMINATOR, AND THE FIRST VERSION OF IT WAS TOO SLOW. =====
        # Comparing the parent's 30-day CHART SUM against its 30-day TOTAL cannot fire until 30
        # days after the break: while the pre-break days are still inside the window the chart
        # sums to ~84% of the total, which is unremarkable. A check that needs a month to notice
        # a month-long problem is not a check. (Its own test caught that.)
        #
        # WHAT IS TRUE FROM THE FIRST DAY is that the parent's RECENT DAILY LEVEL has collapsed
        # while its REPORTED TOTAL has not. Morpho's parent reports $13.05m over 30 days —
        # $434,871/day — and its last seven days sum to about $743, which is $106/day. Those two
        # numbers come from the same listing and cannot both describe it.
        #
        # AND A GENUINE COLLAPSE PASSES THIS, which is the point. If the fees really stopped, the
        # TOTAL falls with the dailies and the two agree again: a protocol at $4,859/30d and
        # $106/day is consistent, unremarkable, and correctly left to level_break.
        #
        # ** IT IS COMPUTED BEFORE ANY CHILD IS CALLED, and that ordering is the second fix here.
        # ** Having children is ORDINARY — most of the sixteen slugs that are parents have nothing
        # wrong with them — and the first version read every child of every parent on every run to
        # reach a conclusion the parent's own listing already settles. That doubled the tier's wall
        # clock (63s -> 125s) and turned every unreadable child into a run-log failure against a
        # healthy protocol. The children are corroboration for a collapse already seen, not a survey.
        parent_30d = float(parent.get("total30d") or 0.0)
        pchart = self._chart(parent)
        if not pchart or parent_30d <= 0:
            return
        newest = pchart[-1][0]
        recent = sum(v for d, v in pchart if (newest - d).days < RESTRUCTURE_RECENT_DAYS)
        implied = parent_30d / 30.0 * RESTRUCTURE_RECENT_DAYS
        if recent * RESTRUCTURE_FACTOR >= implied:
            return
        parent_recent = recent

        child_30d, child_rows, failed, child_charts = 0.0, [], [], {}
        for kid in kids:
            try:
                k = self._summary(kid, "dailyFees")
            except Exception as e:  # noqa: BLE001
                failed.append(f"{kid} ({e})")
                continue
            v = float(k.get("total30d") or 0.0)
            child_30d += v
            chart = self._chart(k)
            child_charts[kid] = chart
            child_rows.append((kid, v, chart[-1][0].date().isoformat() if chart else None))
        if failed:
            # SKIPPED, NOT FAILED, and that distinction is the first fix here. A child listing
            # that will not answer is not a failure of this project's fetch — fees_usd has
            # already been read from the parent by fees(). What it does do is make the sum below
            # an UNDER-count, so totals_agree can come out false and the check stay silent on a
            # real restructure. This line puts that incompleteness on the record even when the
            # conclusion cannot be reached.
            out.skipped(SOURCE, name,
                        f"{slug}: restructure check INCOMPLETE — {len(failed)} of {len(kids)} "
                        f"child listing(s) unreadable ({', '.join(failed)}). The children's "
                        f"30-day sum is a lower bound, so the check may stay silent.", TIER)
        if not child_rows:
            return

        # THE CHILDREN ARE WHERE THE MONEY WENT, and the totals agreeing is what proves it did
        # not simply stop. Without this a listing whose chart lags its total would be reported as
        # a restructure.
        totals_agree = abs(parent_30d - child_30d) <= max(parent_30d, child_30d) * 0.01
        if not totals_agree:
            return
        # P3-3a: A PARENT WHOSE DAILY CHART IS STILL ITS CHILDREN'S SUM HAS NOT BEEN RESTRUCTURED. Chainlink's
        # `chainlink-staking` child reports one lump a week (Thursdays, ~$1.07m); on a day whose chart ends before
        # that week's lump is indexed, the last 7 days hold none, the recent level reads ~1/30 of the total and this
        # check reported a restructure (Jake's Gap Report, P2) while the parent still equals Σ children on every day.
        # The children's own daily charts settle it before any row is written.
        if not failed and child_charts and all(child_charts.values()):
            try:
                pmap = _day_map(pchart)
                kmap = dict(_sum_children({k: _day_map(c) for k, c in child_charts.items()})[0])
                rec = [d for d in pmap if (max(pmap) - d).days < RESTRUCTURE_RECENT_DAYS and d in kmap]
                ps, ks = sum(pmap[d] for d in rec), sum(kmap[d] for d in rec)
                if rec and abs(ps - ks) <= 0.02 * max(abs(ps), abs(ks), 1.0):
                    log.info("%s: %r's recent level is low but its daily chart still equals Σ children on %d recent "
                             "day(s) (%.2f vs %.2f) — lumpy children, not a restructure", name, slug, len(rec), ps, ks)
                    return
            except ValueError as e:
                log.info("%s: restructure check: children's daily charts not comparable (%s)", name, e)

        listing = "; ".join(f"{k} 30d={v:,.0f}"
                            + (f", last point {d}" if d else ", NO DAILY POINTS")
                            for k, v, d in sorted(child_rows, key=lambda r: -r[1]))
        out.review_item(
            name, "fees_usd", "source_restructured", "stored_flagged",
            value=parent_recent, prior_value=child_30d,
            date=pchart[-1][0].date().isoformat() if pchart else None,
            basis=(f"{slug!r} is a PARENT with {len(kids)} child listing(s) and has been "
                   f"RESTRUCTURED. Its own total30d ({parent_30d:,.0f}) still equals its "
                   f"children's ({child_30d:,.0f}) — the money has not gone — but its last "
                   f"{RESTRUCTURE_RECENT_DAYS} days of daily chart sum to {parent_recent:,.2f}, "
                   f"against the {implied:,.0f} that total implies. The fees are being reported "
                   f"under the children and the parent's series has become a residual. "
                   f"Children: {listing}. NOT REWIRED AUTOMATICALLY: which child to "
                   f"take, and whether the switch needs a declared handover, decides what this "
                   f"column MEANS, and a slug swapped on a guess silently redefines a series "
                   f"that has history under the old definition."),
            source=f"{SOURCE}:{slug}", tier=TIER)
        out.gap(name, "[data] fees_usd — the DefiLlama listing has been restructured",
                reason=(f"{slug!r} has {len(kids)} children and its daily chart no longer carries "
                        f"their fees, while its 30-day total still matches their sum. "
                        f"Children: {listing}"),
                tiers_attempted="1",
                suggestion=("Run `python llama_probe.py <child> --days 45` on each child and "
                            "compare the daily series across the restructure date. If a child is "
                            "backfilled across it, switch the slug and re-pull the full history. "
                            "If it only begins at the restructure, declare a series_handover with "
                            "no overlap. Do NOT leave the parent feeding the series either way."))

    def fees(self, project: dict, window_days, out):
        slug, name = project.get("defillama_fees_slug"), project["name"]
        if not slug:
            out.unconfigured(SOURCE, name, "no defillama_fees_slug — not tracked by DefiLlama", TIER)
            return
        if self._absent(name, f"summary/fees/{slug}", out):
            return
        d = next((d for d in project.get("known_absent_calls") or []
                  if d.get("source") == SOURCE and d.get("key") == "fees"), None)
        # THE ADAPTER REMEMBERS ITS OWN REFUSALS (Jake, 2026-10-05: Plume's "Fees for plume not
        # found" still came back every run — the store-side check reads the Run Log by message
        # prefix, which another line can satisfy). A declared known-absent call that fails records
        # the day here; it is not called again until recheck_days have passed, and a success clears it.
        absent_key = f"defillama:absent:{name}:fees"
        failed_on = (self.daily.get(absent_key) or "") if d else ""
        self_absent = bool(failed_on) and (pd.Timestamp(self._today) - pd.Timestamp(failed_on)).days < int(d.get("recheck_days", 7))
        if (f"{SOURCE}:fees", name) in self.known_absent or self_absent:
            d = d or {}
            out.skipped(SOURCE, name, f"summary/fees/{slug}: KNOWN ABSENT (declared) — "
                                      f"{d.get('evidence', 'failed on every run')}. Not called; "
                                      f"re-checked {d.get('recheck_days', 7)} days after the "
                                      f"last failed attempt"
                                      + (f" ({failed_on})" if failed_on else "")
                                      + ", and any success ends the skip.", TIER)
            return

        # ===== A CONFIRMED, UNRESOLVED RESTRUCTURE ROUTES fees_usd DIFFERENTLY. Added 2026-09-23.
        # Morpho's `morpho` slug kept answering 200 after DefiLlama split it into a parent with
        # two children — it just stopped being the protocol's fees. See defillama_restructure and
        # _fees_with_restructure_guard for what changes: the parent's post-break residual is
        # never stored, every run re-checks the child that matters, and the fix applies itself
        # the day that child reports again. revenue_usd and holders_revenue_usd are NOT affected
        # by this — Morpho's revenue is hardcoded to 0 by protocol design on both the parent and
        # the child adapters, unrelated to which listing carries the fees — so they keep the
        # ordinary path below.
        restructure = project.get("defillama_restructure")
        if restructure and restructure.get("status") == "confirmed_gap":
            self._fees_with_restructure_guard(project, slug, restructure, window_days, out)
        else:
            try:
                rows = self._summary_chart(slug, "dailyFees")
                if d:
                    self.daily.set(absent_key, "")
                # Plume (G7 item 10): DefiLlama's chain-gas fees are a cross-check beside our own explorer read
                fm = (project.get("defillama_metric_as") or {}).get("fees_usd", "fees_usd")
                route = project.get("defillama_children_route") or {}
                parts = (self._children_route(project, slug, fm, rows, window_days, out)
                         if route.get("metric", "fees_usd") == fm and route.get("children") else
                         [(rows, SOURCE, window_days, "")])
                for prow, psrc, pwd, pnote in parts:
                    out.add(window(tidy(prow, name, fm, psrc, TIER), pwd), SOURCE,
                            name, f"{slug}:dailyFees" + (f" -> {fm}" if fm != "fees_usd" else "") + pnote, TIER)
            except Exception as e:  # noqa: BLE001 — a failed source must not kill the run
                out.fail(SOURCE, name, f"{slug}:dailyFees: {e}", TIER)
                if d:                       # declared absent: remembered, and its revenue legs not tried
                    self.daily.set(absent_key, self._today)
                    return

        # A PROJECT'S OWN FIGURE IS PRIMARY WHERE IT PUBLISHES ONE (Maple, Jake 2026-09-30): the
        # project then declares `defillama_metric_as`, and DefiLlama's series is stored under that
        # cross-check name — never beside the first-party one in the same metric.
        rename = project.get("defillama_metric_as") or {}
        # A METRIC A LISTING-SUM PRODUCES IS NOT ALSO WRITTEN FROM THE MAIN SLUG (Ether.fi, 2026-10-05:
        # DefiLlama split its adapter on 2026-08-04 and holders revenue now lives in the Stake child only).
        summed = {sp["metric"] for sp in project.get("defillama_sum_slugs") or ()}
        skip = project.get("defillama_skip_types") or {}
        for data_type, metric in (("dailyRevenue", "revenue_usd"),
                                  ("dailyHoldersRevenue", "holders_revenue_usd")):
            metric = rename.get(metric, metric)
            if metric in summed:
                continue
            if data_type in skip:            # declared: the adapter serves no such series (Plume, G7 item 10)
                out.skipped(SOURCE, name, f"{slug}:{data_type}: not called — {skip[data_type]}", TIER)
                continue
            try:
                rows = self._summary_chart(slug, data_type)
                out.add(window(tidy(rows, name, metric, SOURCE, TIER), window_days), SOURCE, name,
                        f"{slug}:{data_type}", TIER)
            except Exception as e:  # noqa: BLE001 — a failed source must not kill the run
                out.fail(SOURCE, name, f"{slug}:{data_type}: {e}", TIER)
        for spec in project.get("defillama_sum_slugs") or ():
            self._sum_slugs(project, spec, window_days, out)
        for spec in project.get("defillama_chain_breakdown") or ():
            self._chain_breakdown(project, slug, spec, window_days, out)
        # ONE SLUG, ONE COMPONENT METRIC (Chainlink requests, 2026-10-05): a line of a read-time sum,
        # stored under its own name so the sum can refuse a day it is missing.
        got_rows: dict = {}
        for c in project.get("defillama_component_slugs") or ():
            try:
                rows = self._summary_chart(c["slug"], c.get("data_type", "dailyFees"))
                got_rows[c["metric"]] = rows
                # D1-1: GROSS FEES CAN NEVER BE BELOW THE REVENUE TAKEN FROM THEM — a fees day under its revenue day is a
                # partial read (NEAR Intents 2026-10-22: fees 11,925 vs revenue 58,819, restated to 160,221 the same day):
                # refused, never stored
                floor = got_rows.get(c.get("not_below") or "")
                if floor:
                    fl = {pd.Timestamp(d).normalize(): float(v) for d, v in floor}
                    bad = [d for d, v in rows if pd.Timestamp(d).normalize() in fl
                           and float(v) < fl[pd.Timestamp(d).normalize()]]
                    if bad:
                        rows = [(d, v) for d, v in rows if d not in bad]
                        out.log.append(LogEntry(SOURCE, name, 0, "ok", f"{c['metric']}: REFUSED {len(bad)} day(s) where "
                                                f"{c['metric']} < {c['not_below']} (a partial day): "
                                                f"{', '.join(str(pd.Timestamp(d).date()) for d in bad[-5:])}", TIER))
                # A FIRST READ STORES THE HISTORY (Jake's fix round 2, R1: NEAR Intents revenue had to be backfilled
                # 455 days): a component series with no stored row takes config.TRAJECTORY history_days, not the
                # routine window
                wd = self._history_days() if not self._stored(name, c["metric"]) else window_days
                out.add(window(tidy(rows, name, c["metric"], f"{SOURCE}:{c['slug']}", TIER), wd),
                        SOURCE, name, f"{c['metric']} = {c['slug']}:{c.get('data_type', 'dailyFees')}", TIER)
            except Exception as e:  # noqa: BLE001 — a failed source must not kill the run
                out.fail(SOURCE, name, f"{c['metric']}: {c['slug']}: {e}", TIER)

    def _children_route(self, project: dict, slug: str, metric: str, rows: list, window_days, out) -> list:
        """P3-3a: a parent slug whose fees are its children's (config defillama_children_route — Chainlink). Every run
        reads the children (memoised; one is often a component slug already read) and checks the parent still carries
        them. [(rows, source, window_days, note)] to store:
          carries          the parent, as before (logged with the numbers);
          split (undated)  the parent, as before, and a P2 [data] row: a human dates the split (split_on);
          restate          split dated, overlap reconciles within tolerance: Σ children over the WHOLE history, under
                           defillama:sum(<children>) — one measuring point, the parent's rows replaced day for day;
          break            split dated, overlap does not reconcile: the parent's history kept before the split, Σ
                           children from it — two measuring points, a SERIES BREAK (rule 10), and a P2 row says so.
        A child that does not answer: the parent is stored as before and the check is said not made."""
        spec, name = project["defillama_children_route"], project["name"]
        tol, kids = float(spec.get("tolerance", 0.02)), list(spec["children"])
        keep = [(rows, SOURCE, window_days, "")]
        try:
            parent = _day_map(rows)
            per = {k: _day_map(self._summary_chart(k, spec.get("data_type", "dailyFees"))) for k in kids}
        except Exception as e:  # noqa: BLE001 — the parent stays the series; the check is said not made
            out.skipped(SOURCE, name, f"{metric}: children check NOT MADE — {e}; {slug!r} stored as before", TIER)
            return keep
        r = children_reconcile(parent, per, spec.get("split_on"), tol, int(spec.get("recent_days", 30)),
                               int(spec.get("min_days", 14)))
        text, v = reconcile_text(r, tol), r["verdict"]
        src_sum = f"{SOURCE}:sum({'+'.join(kids)})"
        if v == "carries":
            log.info("%s: %s: %r still carries its children (%s) — %s", name, metric, slug, ", ".join(kids), text)
            out.log.append(LogEntry(SOURCE, name, 0, "ok", f"{metric}: {slug!r} carries its children "
                                    f"({', '.join(kids)}) — {text}", TIER))
            return keep
        if v in ("split", "no_overlap"):
            out.gap(name, f"[data] {metric} — DefiLlama's {slug!r} no longer carries its children",
                    reason=f"{slug!r} vs Σ({', '.join(kids)}): {text}. The parent is stored as before until the split "
                           f"is dated.",
                    tiers_attempted="1",
                    suggestion="Date the split (config defillama_children_route.split_on, from the daily charts): "
                               f"the overlap then decides — within {tol:.0%} the children's sum restates the history, "
                               "otherwise the parent's history is kept and the switch is a series break (rule 10).")
            return keep
        if v == "restate":
            log.info("%s: %s RESTATED on Σ(%s) — %s", name, metric, ", ".join(kids), text)
            return [(r["children_rows"], src_sum, None,
                     f" — RESTATED on Σ({', '.join(kids)}) (split {spec['split_on']}; {text})")]
        split = pd.Timestamp(spec["split_on"]).normalize()
        before = [(d, x) for d, x in parent.items() if d < split]
        after = [(d, x) for d, x in r["children_rows"] if d >= split]
        out.gap(name, f"[data] {metric} — SERIES BREAK on {split.date()}: DefiLlama's {slug!r} stopped carrying its "
                      f"children",
                reason=f"{text}. The overlap does not reconcile within {tol:.0%}, so the parent's history is KEPT "
                       f"before {split.date()} and Σ({', '.join(kids)}) is stored from it: two measuring points, a "
                       f"series break (rule 10) — no window spans it.",
                tiers_attempted="1",
                suggestion="Nothing to restate. If the children's earlier history is later shown to be the same "
                           "measure, declare a series_handover instead.")
        return [(before, SOURCE, window_days, f" — before the split {split.date()}"),
                (after, src_sum, None, f" — Σ({', '.join(kids)}) from {split.date()} (SERIES BREAK)")]

    def _sum_slugs(self, project: dict, spec: dict, window_days, out) -> None:
        """One metric = the SUM of a parent's service adapters (Chainlink's customer revenue,
        Jake 2026-09-30: every service's payments, all chains).

        SLUGS ARE RESOLVED, NOT HARD-CODED (Jake's run 2026-09-30 14:54: "Fees for
        chainlink-keepers not found" — Keepers was renamed Chainlink Automation and the whole sum
        went empty). Each service is matched by its keywords against the PARENT's own
        childProtocols (the listing names DefiLlama serves today), then its fallback slugs.
        A service with no data for `retired_after_days` before the newest day is RETIRED — counted
        as 0 after its last reported day, which is logged.

        A PARTIAL SUM IS NEVER STORED (Jake, 2026-10-05). It used to be stored and flagged
        ("[missing: …]"); a run whose DefiLlama calls timed out left services UNRESOLVED, every day
        in the window was stored as the one or two services that answered, and Q0 customer revenue
        fell from ~$15.26M to $692,288 (A2 free float / ARR 3,562x). Now a day on which any ACTIVE
        service has no point — or any service is unresolved — is refused: a gap naming the day(s)
        and the missing service(s), and the stored value (if any) is left alone. Days stored
        partial by the old rule are RE-STORED by the next complete run, whatever the window."""
        name, metric, dt = project["name"], spec["metric"], spec.get("data_type", "dailyFees")
        # THE SERVICES ARE DEFILLAMA'S OWN LISTING, NOT GUESSED SLUGS (Jake, 2026-10-05: only
        # chainlink-requests ever resolved; "chainlink-automation", "-keepers", "-vrf-v1/v2", "-ccip"
        # all answered HTTP 400 "not found"). /overview/fees lists every protocol with fees and its
        # `parentProtocol`; the services summed are exactly the entries whose parent is
        # spec["parent_id"], each by the `slug` DefiLlama serves — minus exclude_slugs (the
        # parent's own fee aggregator, kept as fees_usd). Logged in full on every read.
        try:
            listing = self._fees_listing()
        except Exception as e:  # noqa: BLE001
            out.fail(SOURCE, name, f"{metric}: /overview/fees listing unreadable ({e}) — NOTHING STORED; "
                                   f"no slug is guessed", TIER)
            return
        pid = str(spec["parent_id"]).lower()
        excluded = {x.lower() for x in spec.get("exclude_slugs", ())}
        kids = [k for k in listing if str(k.get("parentProtocol") or "").lower() == pid]
        # THE PARENT ID AS THE LISTING SPELLS IT (Jake's run 2026-10-06: "lists no protocol whose
        # parentProtocol is parent#ether.fi"). Read, not guessed: where the configured id matches nothing,
        # the ONE parentProtocol shared by listings named like the parent (dots and spaces ignored) is used,
        # and said; none, or more than one, and nothing is stored.
        if not kids:
            norm = lambda x: re.sub(r"[^a-z0-9]", "", str(x).lower())  # noqa: E731
            want = norm(spec.get("parent") or pid.replace("parent#", ""))
            ids = sorted({str(k.get("parentProtocol")) for k in listing
                          if k.get("parentProtocol") and (norm(k.get("name")).startswith(want)
                                                          or norm(k.get("parentProtocol")).endswith(want))})
            if len(ids) == 1:
                out.skipped(SOURCE, name, f"{metric}: no child under {spec['parent_id']}; the listing's own "
                                          f"parentProtocol for {spec.get('parent')} is {ids[0]} — used (fix "
                                          f"parent_id in config)", TIER)
                pid = ids[0].lower()
                kids = [k for k in listing if str(k.get("parentProtocol") or "").lower() == pid]
            elif ids:
                out.fail(SOURCE, name, f"{metric}: no child under {spec['parent_id']}, and {len(ids)} candidate "
                                       f"parent ids in the listing ({', '.join(ids)}) — NOTHING STORED", TIER)
                return
        # ONLY THE NAMED CHILDREN where the spec says so (include_names: substrings of the listing name,
        # case-insensitive) — the children that do not carry the series are not asked for it.
        inc = [x.lower() for x in spec.get("include_names", ())]
        before_inc = list(kids)
        if inc:
            kids = [k for k in kids if any(x in str(k.get("name") or "").lower() for x in inc)]
        listed = "; ".join(f"{k.get('name')} = {k.get('slug') or '(no slug)'}"
                           + (" [EXCLUDED]" if str(k.get("slug") or "").lower() in excluded else "")
                           for k in kids)
        log.info("%s: /overview/fees children of %s: %s", name, spec["parent_id"], listed or "none")
        per, unresolved, resolved = {}, [], {}
        for k in kids:
            slug, label = str(k.get("slug") or ""), str(k.get("name") or k.get("slug"))
            if not slug:
                unresolved.append(f"{label} (listed with no slug)")
                continue
            if slug.lower() in excluded:
                continue
            try:
                chart = self._summary_chart(slug, dt)
            except Exception as e:  # noqa: BLE001
                unresolved.append(f"{label} (listed slug {slug}: {e})")
                continue
            resolved[label] = slug
            seen: dict = {}
            for d, v in chart:
                day = pd.Timestamp(d.date())
                if day not in seen:          # a repeated date: the first kept, never added
                    seen[day] = float(v)
            per[label] = seen
        if not kids:
            # SAY WHAT THE LISTING DOES HOLD (2026-10-06), so the next run answers the question: the
            # entries named like the parent, each with the parentProtocol and slug DefiLlama gives it.
            norm = lambda x: re.sub(r"[^a-z0-9]", "", str(x).lower())  # noqa: E731
            want = norm(spec.get("parent") or pid.replace("parent#", ""))
            alike = [k for k in listing if want and want in norm(k.get("name"))]
            seen_as = "; ".join(f"{k.get('name')} (parentProtocol={k.get('parentProtocol')!r}, slug={k.get('slug')!r})"
                                for k in alike[:12]) or "none"
            why = (f"{len(before_inc)} child(ren) under {pid} but none named with {list(inc)}: "
                   + ", ".join(str(k.get("name")) for k in before_inc) if before_inc
                   else f"/overview/fees lists no protocol whose parentProtocol is {pid}")
            out.fail(SOURCE, name, f"{metric}: {why} — NOTHING STORED. The listing's entries named like "
                                   f"{spec.get('parent') or pid}: {seen_as}", TIER)
            return
        if not per:
            out.fail(SOURCE, name, f"{metric}: no service adapter answered — " + "; ".join(unresolved), TIER)
            return
        newest = max(max(v) for v in per.values() if v)
        retire_after = pd.Timedelta(days=int(spec.get("retired_after_days", 30)))
        span = {k: (min(v), max(v)) for k, v in per.items() if v}
        retired = {k: e for k, (_, e) in span.items() if newest - e > retire_after}
        days = sorted(set().union(*(set(v) for v in per.values())))
        src = f"{SOURCE}:sum({spec['parent']} services)"
        rows, refused = [], {}
        for d in days:
            # An ACTIVE service is due on every day from its first point on — including days after
            # its own newest one (a lagging adapter is missing, not zero). Only a RETIRED service
            # counts 0 after its last day.
            missing = [k for k, (b0, e0) in span.items()
                       if d not in per[k] and b0 <= d and (k not in retired or d <= e0)]
            missing += [u.split(" (")[0] for u in unresolved]
            if missing:
                refused[d] = missing
                continue
            rows.append((d, sum(v.get(d, 0.0) for v in per.values())))
        head = (f"{metric} = sum of {dt} over {len(per)} service(s): "
                + ", ".join(f"{k}={v}" for k, v in resolved.items())
                + self._since_report(spec, per, resolved, dt)
                + (f"; RETIRED (0 after): " + ", ".join(f"{k} last reported {e.date()}" for k, e in retired.items())
                   if retired else ""))
        if refused:
            cut = window(pd.DataFrame({"date": list(refused)}), window_days)
            recent = sorted(cut["date"]) if not cut.empty else []
            why = ("; ".join(sorted({", ".join(m) for m in refused.values()})))
            if unresolved:
                why += " — UNRESOLVED this run: " + "; ".join(unresolved)
            if recent:
                out.gap(name, metric,
                        f"PARTIAL SUM REFUSED on {len(recent)} day(s) in the window "
                        f"({recent[0].date()}..{recent[-1].date()}): an active service had no point "
                        f"({why}). Nothing stored for those days — a partial sum reads low and is "
                        f"never stored; the stored value, if any, stands until a complete run.",
                        tiers_attempted=str(TIER))
        if not rows:
            out.fail(SOURCE, name, f"{head}; NOTHING STORED — every day is missing a service", TIER)
            return
        frame = pd.concat([tidy([(d, v)], name, metric, src, TIER) for d, v in rows], ignore_index=True)
        keep = window(frame, window_days)
        # REPAIR: days stored partial by the pre-2026-10-05 rule, now complete — re-stored
        # wherever they fall, not only inside this run's window.
        bad = self._partial_days(name, metric)
        repair = frame[frame["date"].isin(bad) & ~frame["date"].isin(keep["date"])]
        if not repair.empty:
            keep = pd.concat([keep, repair], ignore_index=True)
        out.add(keep, SOURCE, name,
                head + f"; {len(refused)} of {len(days)} day(s) REFUSED as partial"
                + (f"; REPAIRED {len(repair)} day(s) stored partial earlier "
                   f"({repair['date'].min().date()}..{repair['date'].max().date()})" if not repair.empty else "")
                + (f"; {len(bad) - len(repair)} earlier partial day(s) still missing a service"
                   if len(bad) > len(repair) else "")
                + " — " + spec.get("why", ""), TIER)

    def _since_report(self, spec: dict, per: dict, resolved: dict, dt: str) -> str:
        """`report_since` (Ether.fi, Jake 2026-10-05): per child, what it shows since that date — total,
        non-zero days, last non-zero day — and DefiLlama's own methodology text for the series (WHERE it
        says the money goes), so a run log answers it without opening the adapter."""
        since = spec.get("report_since")
        if not since:
            return ""
        t0, parts = pd.Timestamp(since), []
        for label, pts in per.items():
            sel = {d: v for d, v in pts.items() if d >= t0}
            nz = sorted(d for d, v in sel.items() if v)
            meth = ""
            try:
                body = self._summary(resolved[label], dt)
                m = body.get("methodology") if isinstance(body, dict) else None
                key = {"dailyHoldersRevenue": "HoldersRevenue", "dailyRevenue": "Revenue",
                       "dailyFees": "Fees"}.get(dt, "")
                if isinstance(m, dict):
                    meth = str(m.get(key) or "")
                bm = body.get("breakdownMethodology") if isinstance(body, dict) else None
                if isinstance(bm, dict) and isinstance(bm.get(key), dict):
                    meth += " | by component: " + "; ".join(f"{k}: {v}" for k, v in bm[key].items())
            except Exception as e:  # noqa: BLE001
                meth = f"(methodology unreadable: {e})"
            parts.append(f"{label} since {t0.date()}: ${sum(sel.values()):,.0f} over {len(nz)} non-zero day(s) "
                         f"of {len(sel)}" + (f", last {nz[-1].date()}" if nz else "")
                         + (f"; DefiLlama says: {meth[:400]}" if meth else "; no methodology text published"))
        return " [REPORT " + " || ".join(parts) + "]"

    def _partial_days(self, name: str, metric: str) -> set:
        """Stored days of this summed metric whose source says a service was missing."""
        st = self.stored_long
        if st is None or getattr(st, "empty", True) or "source" not in st.columns:
            return set()
        s = st[(st["project"] == name) & (st["metric"] == metric)
               & st["source"].astype(str).str.contains("[missing:", regex=False)]
        return set(pd.to_datetime(s["date"]).dt.normalize())

    def _fees_with_restructure_guard(self, project: dict, slug: str, restructure: dict,
                                     window_days, out) -> None:
        """fees_usd for a project whose DefiLlama listing has a CONFIRMED, unresolved restructure.

        THREE THINGS HAPPEN, every run, and none of them need a human:

        (1) THE PARENT'S POST-BREAK RESIDUAL IS NEVER STORED. Morpho's parent slug answers 200
            and returns a daily chart after the break — it is morpho-midnight's fees wearing
            Morpho's name, to the cent. Storing it would put a wrong-but-plausible number in a
            column a daily check no longer distinguishes from a real one. Only the PRE-BREAK
            history, which is genuinely the protocol's fees, is kept.

        (2) THE WATCH CHILD IS RE-CHECKED. Every run reads its chart and logs whether it has
            reported anything on or after the break date, so a human reading the Run Log sees the
            live state without re-running the probe by hand.

        (3) RECOVERY APPLIES ITSELF. The day the watch child reports again, fees_usd switches to
            the sum of the declared children, the FULL history is re-pulled (never window_days —
            a trimmed re-pull would rewrite only the recent month and leave everything before the
            switch at the old, broken value), and it is stored — replacing every prior fees_usd
            row via the ordinary upsert. Nothing here is a slug swapped on a guess: it is exactly
            the sum(blue, midnight) the probe evidence already showed reconstructs the series
            (pre-break parent tracked blue to within a few dollars a day, so the join is
            continuous), applied the moment the evidence for it exists rather than on suspicion.

        THE LEVEL-BREAK FLAG NEEDS NO EXPLICIT CLEAR. It is computed fresh from the stored
        numbers on every run (fetch.validate.check_level_breaks), so once recovery has stored a
        real series again, the flag simply stops firing — there is no separate acknowledgement
        step to remember.
        """
        name = project["name"]
        watch = restructure["watch_child"]
        break_date = pd.Timestamp(restructure["break_date"])
        # ONCE A DAY (2026-09-28). The pre-break history it stores is fixed, and whether the
        # watch child has reported again is a daily question.
        if not self.daily.due(f"defillama:recovery:{slug}", self._today):
            out.mark_current(SOURCE, name, "fees_usd",
                             f"fees_usd: restructure recovery check already ran today "
                             f"({self._today}) — the pre-break history it stores does not change "
                             f"and {watch} is re-checked tomorrow.", TIER)
            return

        try:
            watch_chart = self._chart(self._summary(watch, "dailyFees"))
        except Exception as e:  # noqa: BLE001
            out.fail(SOURCE, name, f"{watch}: restructure recovery check failed: {e}", TIER)
            watch_chart = None

        recovered_from = None
        if watch_chart is not None:
            after = [d for d, v in watch_chart if pd.Timestamp(d.date()) >= break_date]
            if after:
                recovered_from = min(after).date().isoformat()
        if watch_chart is not None:
            self.daily.done(f"defillama:recovery:{slug}", self._today)
        log.info("%s: restructure recovery check on %s — %s", name, watch,
                 f"RECOVERED, reporting again from {recovered_from}" if recovered_from
                 else f"still no data on or after {break_date.date()}")

        if recovered_from is None:
            try:
                full = self._chart(self._summary(slug, "dailyFees"))
            except Exception as e:  # noqa: BLE001
                out.fail(SOURCE, name, f"{slug}:dailyFees: {e}", TIER)
                return
            pre_break = [(d, v) for d, v in full if pd.Timestamp(d.date()) < break_date]
            if pre_break:
                out.add(window(tidy(pre_break, name, "fees_usd", SOURCE, TIER), window_days),
                        SOURCE, name, f"{slug}:dailyFees (pre-break history only)", TIER)
            out.gap(name, "fees_usd", reason=restructure["gap_reason"], tiers_attempted="1",
                    suggestion=f"Re-checked automatically every run against {watch}'s own "
                              f"listing — no manual probe needed unless this persists for "
                              f"months, at which point the DefiLlama listing itself, not just "
                              f"this project's slug, should be re-examined.")
            return

        # RECOVERED. Sum the declared children over their FULL history and store it — replacing
        # every stored fees_usd row for this project via the ordinary (date, project, metric)
        # upsert, so the series is continuous rather than having a gap at the switch.
        sum_slugs = restructure["recovery"]["sum_slugs"]
        by_date: dict = {}
        watch_days: set = set()
        ok = True
        for kid in sum_slugs:
            # ===== ** SUMMING ACROSS SLUGS IS THE JOB. SUMMING WITHIN ONE IS A BUG. ** =====
            # This accumulated straight into by_date, so two points from the SAME slug on one UTC
            # date merged silently into a number that looks like a day and is not. Summing the
            # children is the whole point of recovery, so the two cases have to be told apart:
            # each slug is read into its own dict, a repeated date there is REPORTED rather than
            # added, and only then is the slug folded into the total.
            #
            # NOT CURRENTLY TRIGGERED — the 2026-09-23 store has no duplicate dates. It is fixed
            # anyway: a latent fault that happened not to fire is not a fixed one, and this
            # branch runs on every future restructure recovery, when a re-indexing provider is
            # exactly the thing most likely to emit a date twice.
            per_slug: dict = {}
            dupes: list = []
            try:
                for d, v in self._chart(self._summary(kid, "dailyFees")):
                    day = pd.Timestamp(d.date())
                    if day in per_slug:
                        dupes.append((day, per_slug[day], float(v)))
                        continue        # KEEP THE FIRST, never the sum — see below
                    per_slug[day] = float(v)
            except Exception as e:  # noqa: BLE001
                out.fail(SOURCE, name, f"{kid}: recovery re-pull failed: {e}", TIER)
                ok = False
                continue
            if dupes:
                # ** REPORTED AND REFUSED, NOT REPAIRED. ** Which of the two points is the day's
                # figure is not knowable from here — the provider may be mid-reindex, or may have
                # split one day across two stamps — and picking one is a guess that ships as a
                # number. The run fails for this project so nothing is stored on a series whose
                # shape is not understood, and the message carries the dates and both values so
                # the next step is a reading rather than another run.
                shown = "; ".join(f"{d.date()}: {a:,.2f} and {b:,.2f}" for d, a, b in dupes[:5])
                out.fail(SOURCE, name,
                         f"{kid}: {len(dupes)} DUPLICATE DATE(S) in the recovery re-pull — "
                         f"{shown}"
                         + (f" (and {len(dupes) - 5} more)" if len(dupes) > 5 else "")
                         + ". NOT summed and NOT stored: two points on one UTC date is a "
                           "provider-shape change, and adding them would put an aggregate in a "
                           "daily column. Read the slug's chart before re-running.", TIER)
                ok = False
                continue
            for day, val in per_slug.items():
                by_date[day] = by_date.get(day, 0.0) + val
                if kid == watch:
                    watch_days.add(day)
        if not ok or not by_date:
            return

        # ===== ** RECOVERY DOES NOT MEAN BACKFILL, AND THE TWO WERE BEING CONFLATED. ** =====
        # This line used to store every day of the summed history and say in the review row that
        # the series "has no gap at the switch". That was ASSERTED, never checked — and for the
        # days between the break and the recovery it is most likely FALSE. If DefiLlama's
        # indexing failure simply ended on the recovery date without filling in what it missed,
        # the watch child has no points for 09-12..09-20, and the sum for those days is the OTHER
        # child alone: Morpho Midnight's ~$2/day standing in for Morpho Blue's ~$600,000/day.
        #
        # ** THAT IS THE EXACT FAILURE THE PRE-RECOVERY BRANCH ABOVE REFUSES **, arriving through
        # the back door. Point (1) of this method's contract is that the parent's post-break
        # residual is never stored because it is a wrong-but-plausible number in a column no
        # daily check distinguishes from a real one. A recovery that writes the same residual
        # under a new label, and declares continuity while doing it, is worse than the gap: the
        # gap was visible.
        #
        # SO THE DAYS THE WATCH CHILD DOES NOT COVER ARE HELD OUT, AND NAMED. An absent day is a
        # hole a reader can see. A $2.13 day is a number they will believe.
        # ===== ** THE WINDOW IS THE WHOLE BREAK, NOT JUST UP TO THE FIRST RECOVERED DAY. ** =====
        # This read `d < pd.Timestamp(recovered_from)`, and recovered_from is the EARLIEST day the
        # watch child reports on or after the break. A PARTIAL backfill therefore shrank the
        # protected window to nothing: if DefiLlama filled 09-15 alone, recovered_from moved from
        # 09-21 back to 09-15, and 09-16..09-20 — still missing — fell OUTSIDE the hold-out and
        # were stored as Morpho Midnight's ~$2/day standing in for Blue's ~$600,000.
        #
        # ** AND THE TRIGGER IS THE EVENT THIS WATCH EXISTS TO WAIT FOR. ** A backfill arriving
        # out of order is not an edge case here; it is the expected shape of the thing being
        # watched for. Verified by driving this function with a stubbed chart: the old form
        # stored five residual rows, this one stores none.
        #
        # The rule is simply the contract stated in point (1) of this method's docstring: a day
        # the WATCH CHILD does not cover is not this protocol's fees, whenever it falls. That
        # deliberately extends past the original break too — if the watch child ever lags a day
        # behind the other child, that day is the other child alone and must not be stored either.
        uncovered = sorted(d for d in by_date if d >= break_date and d not in watch_days)
        rows = sorted((d, v) for d, v in by_date.items() if d not in set(uncovered))
        if not rows:
            return
        # The fully-covered case says so EXPLICITLY rather than falling silent. It is the case
        # that raises no review item (see below), so the Run Log is where it has to be legible —
        # otherwise "no flag" and "the check did not run" look identical from the outside.
        held = (f"; {len(uncovered)} day(s) HELD OUT "
                f"({uncovered[0].date()}..{uncovered[-1].date()}) — {watch} has no point on "
                f"them, so the sum there would be the other child alone"
                if uncovered else
                f"; WINDOW COMPLETE — {watch} covers every day from {break_date.date()}, so "
                f"nothing is held out and no review flag is raised")
        out.add(tidy(rows, name, "fees_usd", SOURCE, TIER), SOURCE, name,
                f"RECOVERED — {' + '.join(sum_slugs)}, full history re-pulled, {len(rows)} "
                f"day(s){held}", TIER)
        if uncovered:
            # THE HOLE IS REPORTED AS A GAP IN ITS OWN RIGHT, not folded into the recovery row.
            # A reader scanning the Gap Report for "why does fees_usd stop here" must find this.
            out.gap(name, "fees_usd",
                    reason=(f"{len(uncovered)} day(s) between the break ({break_date.date()}) "
                            f"and the recovery ({recovered_from}) are NOT STORED: {watch} "
                            f"reported nothing on them, so sum({', '.join(sum_slugs)}) would be "
                            f"the other child alone — a small, plausible number standing in for "
                            f"the protocol's fees. Left absent deliberately: a hole is visible "
                            f"and a wrong number is not."),
                    tiers_attempted="1",
                    suggestion=(f"Nothing to do unless DefiLlama backfills {watch} for "
                                f"{uncovered[0].date()}..{uncovered[-1].date()}, which this "
                                f"check picks up on its own the next run. Do NOT fill them by "
                                f"interpolation or by carrying the neighbouring days."))
        # ===== ** THE FLAG IS SCOPED TO THE HOLE, AND THIS IS DELIBERATE. Narrowed 2026-09-23.
        # DO NOT WIDEN IT BACK. ** =====
        # This fired unconditionally, so once a restructure had recovered, fees_usd read `review`
        # on EVERY subsequent run — for ever, including when the break window was fully
        # backfilled and there was nothing whatever to look at. That is not signal. A row that is
        # permanently flagged is a permanent stain, and the cost is not on this row: it is that a
        # reader who learns the review column contains rows needing nothing learns to skim it,
        # and the review column is the one place a real problem has to be seen.
        #
        # ** THE INFORMATION IS NOT LOST, WHICH IS WHY THIS IS SAFE. ** "This series went through
        # a restructure" is already carried by the hold-out for exactly as long as it matters:
        # the absent days, the gap row raised beside them, and the basis text below all say so.
        # Once every day is covered there is no hole, no gap row, and nothing to review — the
        # series is simply sum(children), continuous, and correct.
        #
        # SO THE FLAG TRACKS THE HOLE, NOT THE HISTORY. It clears the run after the last uncovered
        # day is backfilled, which is the run on which the series stops being incomplete. The
        # restructure itself stays on the record in config's defillama_restructure block, where a
        # permanent fact belongs — not in a column meant for things that need doing.
        if uncovered:
            out.review_item(
                name, "fees_usd", "source_restructure_recovered", "stored_flagged",
                value=rows[-1][1], date=rows[-1][0].date().isoformat(),
                basis=(f"{slug!r}'s restructure has RECOVERED: {watch} is reporting again from "
                      f"{recovered_from}. fees_usd is now sum({', '.join(sum_slugs)}), full "
                      f"history re-pulled. "
                      f"** THE BREAK WINDOW IS NOT BACKFILLED: {len(uncovered)} day(s) "
                      f"({uncovered[0].date()}..{uncovered[-1].date()}) are absent because "
                      f"{watch} has no point on them. The series is continuous either side and "
                      f"the hole is VISIBLE, which is the intended state — storing the other "
                      f"child alone there would have hidden it behind a plausible number. ** "
                      f"THIS FLAG IS THE HOLE, NOT THE RESTRUCTURE: it clears by itself on the "
                      f"run after the last of those days is backfilled, and a recovered series "
                      f"with no hole raises nothing. No human step was needed for the switch, "
                      f"the re-pull, or clearing the level-break flag — that flag is computed "
                      f"from the stored numbers on every run, so a correct series simply stops "
                      f"tripping it."),
                source=f"{SOURCE}:recovered", tier=TIER)
        else:
            # Not silence: the Run Log still records that the switch happened and that the window
            # is whole. It is just not a REVIEW item, because nothing needs reviewing.
            log.info("%s: restructure recovered and fully covered — %s reports every day from "
                     "%s, so sum(%s) is continuous and no review flag is raised",
                     name, watch, recovered_from, ", ".join(sum_slugs))

    # ------------------------------------------------------------------ TVL
    def protocol_tvl(self, project: dict, window_days, out):
        slug, name = project.get("defillama_protocol"), project["name"]
        if not slug:
            return
        if project.get("defillama_protocol_parts"):
            self._protocol_tvl_parts(project, window_days, out)
            return
        try:
            j = self._protocol(slug)
            rows = [(datetime.fromtimestamp(p["date"], tz=timezone.utc), p["totalLiquidityUSD"]) for p in j.get("tvl", [])]
            out.add(window(tidy(rows, name, "protocol_tvl_usd", SOURCE, TIER), window_days), SOURCE, name, f"{slug}:tvl", TIER)
        except Exception as e:  # noqa: BLE001
            out.fail(SOURCE, name, f"{slug}:protocol tvl: {e}", TIER)
            return
        import config                                      # noqa: PLC0415
        if "protocol_tvl_constant_price_usd" in config.metrics_for_project(project):
            try:
                rows, note = constant_price_tvl(j)
            except Exception as e:  # noqa: BLE001
                out.fail(SOURCE, name, f"{slug}:protocol_tvl_constant_price_usd: {e}", TIER)
                return
            if rows:
                out.add(window(tidy(rows, name, "protocol_tvl_constant_price_usd", f"{SOURCE}:tokens_at_latest_prices",
                                    TIER), window_days), SOURCE, name,
                        f"{slug}:protocol_tvl_constant_price_usd — {note}", TIER)
        self._window_start_price_tvl(project, slug, j, out)

    def _window_start_price_tvl(self, project: dict, slug: str, j: dict, out) -> None:
        """P3-3c: the start-of-window constant-price ratio and its price coverage (window_start_price_tvl), the WHOLE
        history each read (every row is relative to the latest day, whose date the source carries in brackets)."""
        import config                                      # noqa: PLC0415
        name, have = project["name"], config.metrics_for_project(project)
        if not {"protocol_tvl_cp_window_ratio", "protocol_tvl_cp_window_coverage"} <= set(have):
            return
        try:
            ratio, cover, note = window_start_price_tvl(j)
        except Exception as e:  # noqa: BLE001 — the rest of the project's TVL stands
            out.fail(SOURCE, name, f"{slug}:protocol_tvl_cp_window_ratio: {e}", TIER)
            return
        if not ratio:
            out.skipped(SOURCE, name, f"{slug}:protocol_tvl_cp_window_ratio: nothing stored — {note}", TIER)
            return
        src = f"{SOURCE}:tokens_at_window_start[basket {ratio[-1][0].date()}]"
        for metric, rows in (("protocol_tvl_cp_window_ratio", ratio), ("protocol_tvl_cp_window_coverage", cover)):
            out.add(tidy(rows, name, metric, src, TIER), SOURCE, name, f"{slug}:{metric} — {note}", TIER)

    def _protocols_listing(self) -> list:
        """/protocols — every listing with its `slug`, `name` and `parentProtocol`. Memoised for the run."""
        key = ("listing", "protocols")
        if key not in self._memo:
            rows = self.http.get(f"{API}/protocols")
            if not isinstance(rows, list):
                raise ValueError(f"/protocols is not a list ({type(rows).__name__})")
            self._memo[key] = rows
        return self._memo[key]

    def _protocol_tvl_parts(self, project: dict, window_days, out) -> None:
        """protocol_tvl_usd = the SUM of the declared children of a DefiLlama parent (Round G8 item 3a; G9 A2).

        G8: DefiLlama moved Aerodrome under `parent#aero-protocol`; the old parent was Aerodrome V1 + Slipstream + Aero
        Lite, so the same three children summed keep the measuring point. G9 A2 (Jake's run 2026-10-20: "/protocols
        lists no Aero Lite under parent#aero-protocol — NOTHING STORED"): DefiLlama RENAMED that child — "Aero Lite" is
        now "Aero", slug `aero` (id 8691, module aero-lite, read 2026-10-20). A name is not an identity, so children are
        matched by DefiLlama's numeric `id`, and the run quotes the names the live listing gives them.
          - A declared child the listing does not carry: the others are summed and stored PARTIAL, naming it.
          - A child under the parent that is neither declared nor excluded (a new listing — Aero launches 2026-10-22):
            logged, NOT summed. It joins only through a declared `handover` with an overlap check (_handover_ok).
          - A child counts from its first reported day; a hole inside its span refuses the day (never a 0)."""
        spec, name = project["defillama_protocol_parts"], project["name"]
        try:
            listing = self._protocols_listing()
        except Exception as e:  # noqa: BLE001
            out.fail(SOURCE, name, f"protocol tvl: /protocols listing unreadable ({e}) — NOTHING STORED; no slug "
                                   f"is guessed", TIER)
            return
        under = {str(k.get("id")): k for k in listing
                 if str(k.get("parentProtocol") or "").lower() == spec["parent_id"].lower()}
        declared = {str(k): v for k, v in spec["children"].items()}
        excluded = {str(k) for k in spec.get("excluded") or {}}
        ho = spec.get("handover") or {}
        new_ids = {str(k): v for k, v in (ho.get("add") or {}).items()}
        unknown = [f"{k.get('name')} (id {i})" for i, k in under.items()
                   if i not in declared and i not in excluded and i not in new_ids]
        if unknown:
            log.warning("%s: protocol tvl: %s listed under %s and NOT summed — a new child joins only through a declared "
                        "handover with an overlap check (config defillama_protocol_parts.handover)", name,
                        ", ".join(unknown), spec["parent_id"])
            out.skipped(SOURCE, name, f"protocol tvl: NEW child(ren) under {spec['parent_id']} not summed: "
                                      f"{', '.join(unknown)} — declare a handover (overlap check) to add", TIER)
        present = {i: under[i] for i in declared if i in under}
        absent = [f"{declared[i]} (id {i})" for i in declared if i not in under]
        if not present:
            out.fail(SOURCE, name, f"protocol tvl: /protocols lists none of {', '.join(absent)} under "
                                   f"{spec['parent_id']} — NOTHING STORED", TIER)
            return
        payloads = {}
        for i, k in {**present, **{i: under[i] for i in new_ids if i in under}}.items():
            try:
                payloads[i] = self._protocol(str(k.get("slug")))
            except Exception as e:  # noqa: BLE001
                out.fail(SOURCE, name, f"protocol tvl: /protocol/{k.get('slug')} ({k.get('name')}): {e} — NOTHING "
                                       f"STORED", TIER)
                return
        live = " + ".join(f"{present[i].get('name')}" + (f" (was {declared[i]})" if present[i].get("name") != declared[i]
                                                          else "") for i in present)
        import config                                      # noqa: PLC0415
        legs = [("protocol_tvl_usd", SOURCE,
                 lambda j: [(pt["date"], pt["totalLiquidityUSD"]) for pt in j.get("tvl") or []], "tvl")]
        if "protocol_tvl_constant_price_usd" in config.metrics_for_project(project):
            # the BUSINESS column (tokens at the latest day's prices): each child's own, summed under the same rule
            legs.append(("protocol_tvl_constant_price_usd", f"{SOURCE}:tokens_at_latest_prices",
                         lambda j: [(int(d.timestamp()), v) for d, v in constant_price_tvl(j)[0]],
                         "tokens at latest prices"))
        for metric, src, read, what in legs:
            per = {}
            for i in payloads:
                seen = {}
                for ts, v in read(payloads[i]):
                    if v is not None:
                        seen[pd.Timestamp(int(ts), unit="s").normalize()] = float(v)
                per[i] = seen
            empty = [i for i in present if not per[i]]
            if empty:
                out.fail(SOURCE, name, f"{metric}: {', '.join(present[i].get('name') for i in empty)} carried no "
                                       f"{what} series — NOTHING STORED", TIER)
                continue
            rows, refused = _sum_children({i: per[i] for i in present})
            note = ""
            if ho and new_ids and all(i in per and per[i] for i in new_ids):
                ok, why = _handover_ok({i: per[i] for i in present}, {i: per[i] for i in list(present) + list(new_ids)},
                                       ho)
                if ok:
                    rows2, _r = _sum_children({i: per[i] for i in list(present) + list(new_ids)})
                    on = pd.Timestamp(ho["on"])
                    rows = [r for r in rows if r[0] < on] + [r for r in rows2 if r[0] >= on]
                note = f"; handover {ho['on']} ({', '.join(new_ids.values())}): {why}"
            if refused:
                log.info("%s: %s: %d day(s) refused, a child did not report: %s", name, metric, len(refused),
                         "; ".join(refused[-5:]))
            s = src if not absent else (config.mark_source(src, "PARTIAL")
                                        + f"[absent from /protocols: {', '.join(absent)}]")
            out.add(window(tidy(rows, name, metric, s, TIER), window_days), SOURCE, name,
                    f"{metric} = sum({live}) under {spec['parent_id']} ({what}) — {len(rows)} day(s), "
                    f"{len(refused)} refused" + (f"; PARTIAL — absent: {', '.join(absent)}" if absent else "") + note,
                    TIER)

    # ===== A LENDING PROTOCOL'S SUPPLY SIDE, AND THE CAVEAT THAT TRAVELS WITH IT. =====
    #
    # supply_units and utilisation_pct are archetype 2's two capacity columns, and for a lending
    # protocol they come from the same pair of DefiLlama series:
    #     supply_units    = tvl + borrowed          (total supplied, in USD)
    #     utilisation_pct = borrowed / supply_units
    #
    # ** THE DENOMINATOR CARRIES COLLATERAL, AND THAT IS NOT A DETAIL. ** Read from
    # DefiLlama-Adapters/projects/morpho-blue/index.js on 2026-09-23, the tvl function builds its
    # token list from BOTH loanToken AND collateralToken of every market and sums the Morpho Blue
    # singleton's balance of each. Morpho Blue custodies collateral, so it is in there.
    #
    # Total SUPPLIED is idle loan tokens plus borrowed. tvl + borrowed is idle loan tokens plus
    # COLLATERAL plus borrowed. So this denominator is too large by the collateral, and the
    # utilisation it produces is too SMALL — a known direction, which is the only thing that
    # makes it usable at all. It is stored with that on the label rather than left blank, and
    # config.non_comparable carries the reason to the cell.
    #
    # The exact figure — sum(totalBorrowAssets) / sum(totalSupplyAssets) across markets — is one
    # contract read away and zero aggregator calls away, because the same adapter reads
    # totalSupplyAssets and exports only the borrow side. See utilisation_pct_blocked.
    def lending_supply(self, project: dict, window_days, out):
        spec = project.get("lending_supply") or {}
        slug, name = project.get("defillama_protocol"), project["name"]
        if not spec or not slug:
            return
        # ===== THE UNBIASED ROUTE WINS, AND THE TWO NEVER ALTERNATE. Added 2026-09-23. =====
        # Once the protocol's own API is confirmed, it writes these columns and this route stands
        # down COMPLETELY — not "unless it fails". A run where the API is down must leave the
        # column empty rather than filling it from here, because two sources taking turns is a
        # measuring-point change and blanks the whole series. That is the failure this file has
        # now recorded three times.
        api = project.get("lending_api") or {}
        if api.get("status") == "confirmed":
            # THE SWEEP (2026-10-07, Morpho in_supply): DefiLlama's borrowed side, stored under its OWN metric as a
            # cross-check for blue-api's borrow (utilisation x supply) — a reference beside the API, never a column
            # the two routes share, so it cannot alternate with it.
            if spec.get("borrowed_reference_metric"):
                self._borrowed_reference(project, spec, slug, window_days, out)
            out.skipped(SOURCE, name,
                        f"supply_units and utilisation_pct: NOT taken from DefiLlama — "
                        f"{api.get('endpoint')} is confirmed and serves them without the "
                        f"collateral in the denominator. The two routes must not alternate.",
                        TIER)
            return
        try:
            j = self._protocol(slug)
        except Exception as e:  # noqa: BLE001 — a failed source must not kill the run
            out.fail(SOURCE, name, f"{slug}:lending supply: {e}", TIER)
            return

        chain_tvls = j.get("chainTvls") or {}
        borrowed = (chain_tvls.get(spec.get("borrowed_key", "borrowed")) or {}).get("tvl")
        if not isinstance(borrowed, list) or not borrowed:
            # THE KEYS THE RESPONSE DID CARRY ARE NAMED, so the next run's log says what shape
            # arrived rather than only that the expected one did not.
            out.fail(SOURCE, name,
                     f"{slug}: no {spec.get('borrowed_key', 'borrowed')!r} series in chainTvls. "
                     f"Keys present: {', '.join(sorted(chain_tvls)[:12]) or 'none'}", TIER)
            out.gap(name, "utilisation_pct",
                    reason=(f"DefiLlama's /protocol/{slug} carries no "
                            f"{spec.get('borrowed_key', 'borrowed')!r} series, so there is no "
                            f"borrow side to divide by. Keys present: "
                            f"{', '.join(sorted(chain_tvls)[:12]) or 'none'}."),
                    tiers_attempted="1",
                    suggestion=("Check the key name against the live response before changing "
                                "anything — this is read from chainTvls, not from the headline "
                                "tvl series."))
            return

        supplied_side = {int(r["date"]): float(r["totalLiquidityUSD"])
                         for r in (j.get("tvl") or []) if r.get("totalLiquidityUSD") is not None}
        rows_units, rows_util = [], []
        for r in borrowed:
            ts = int(r["date"])
            b = float(r.get("totalLiquidityUSD") or 0.0)
            tvl = supplied_side.get(ts)
            if tvl is None:
                continue
            total = tvl + b
            if total <= 0:
                continue
            when = datetime.fromtimestamp(ts, tz=timezone.utc)
            rows_units.append((when, total))
            rows_util.append((when, b / total))

        if not rows_units:
            out.fail(SOURCE, name,
                     f"{slug}: the borrowed series and the tvl series share no dates, so neither "
                     f"figure can be formed. Nothing was stored rather than pairing them by "
                     f"position, which would align two series on their INDEX and not their DATE.",
                     TIER)
            return
        for metric, rows in (("supply_units", rows_units), ("utilisation_pct", rows_util)):
            out.add(window(tidy(rows, name, metric, SOURCE, TIER), window_days), SOURCE, name,
                    f"{slug}:{metric} = " + ("tvl + borrowed" if metric == "supply_units"
                                             else "borrowed / (tvl + borrowed)")
                    + " — DENOMINATOR INCLUDES COLLATERAL, see non_comparable", TIER)

    def _borrowed_reference(self, project: dict, spec: dict, slug: str, window_days, out):
        name, metric = project["name"], spec["borrowed_reference_metric"]
        try:
            j = self._protocol(slug)
        except Exception as e:  # noqa: BLE001 — a failed source must not kill the run
            out.fail(SOURCE, name, f"{slug}:{metric}: {e}", TIER)
            return
        chain_tvls = j.get("chainTvls") or {}
        borrowed = (chain_tvls.get(spec.get("borrowed_key", "borrowed")) or {}).get("tvl")
        if not isinstance(borrowed, list) or not borrowed:
            out.fail(SOURCE, name, f"{slug}:{metric}: no {spec.get('borrowed_key', 'borrowed')!r} series in chainTvls. "
                                   f"Keys present: {', '.join(sorted(chain_tvls)[:12]) or 'none'}", TIER)
            return
        rows = [(datetime.fromtimestamp(int(r["date"]), tz=timezone.utc), float(r["totalLiquidityUSD"]))
                for r in borrowed if r.get("totalLiquidityUSD") is not None]
        out.add(window(tidy(rows, name, metric, SOURCE, TIER), window_days), SOURCE, name,
                f"{slug}:{metric} = chainTvls.borrowed (reference for blue-api's borrow)", TIER)

    def chain_tvl(self, project: dict, window_days, out):
        chain, name = project.get("defillama_chain"), project["name"]
        if not chain:
            return
        try:
            j = self.http.get(f"{API}/v2/historicalChainTvl/{chain}")
            rows = [(datetime.fromtimestamp(p["date"], tz=timezone.utc), p["tvl"]) for p in j]
            out.add(window(tidy(rows, name, "tvl_usd", SOURCE, TIER), window_days), SOURCE, name, f"{chain}:chain tvl", TIER)
        except Exception as e:  # noqa: BLE001
            out.fail(SOURCE, name, f"{chain}:chain tvl: {e}", TIER)

    def stablecoins(self, project: dict, window_days, out):
        chain, name = project.get("defillama_chain"), project["name"]
        if not chain:
            return
        try:
            j = self.http.get(f"{STABLES}/stablecoincharts/{chain}")
            rows = []
            for p in j:
                circ = p.get("totalCirculatingUSD") or {}
                rows.append((datetime.fromtimestamp(int(p["date"]), tz=timezone.utc),
                             sum(v for v in circ.values() if v)))
            out.add(window(tidy(rows, name, "stablecoin_supply_usd", SOURCE, TIER), window_days), SOURCE, name,
                    f"{chain}:stablecoins", TIER)
        except Exception as e:  # noqa: BLE001
            out.fail(SOURCE, name, f"{chain}:stablecoins: {e}", TIER)

    # ------------------------------------------------------------------ RWA category by chain
    @staticmethod
    def _daily_tvl(pts, before=None) -> dict:
        """ONE VALUE PER UTC DAY from a /protocol chainTvls[...]['tvl'] list (R17, Jake 2026-11-23): DefiLlama's list
        is one point per day at 00:00 UTC PLUS a last 'current' point stamped at the hour it was computed (read
        2026-11-23: harvest-flow on Plume Mainnet 2026-11-22 00:00 514,217 and 2026-11-22 21:03 514,109). Summing every
        point of a day counted that protocol twice on its last day (Plume's RWA figure read 1,503,373 against 989,156:
        +52%). The day's value is its EARLIEST point (the 00:00 daily point; the current point only where the day has
        no other); `before`: days on or after it are left out (today is not over)."""
        first: dict = {}
        for pt in pts or []:
            try:
                ts = int(pt["date"])
                v = float(pt.get("totalLiquidityUSD") or 0.0)
            except (KeyError, TypeError, ValueError):
                continue
            d = pd.Timestamp(ts, unit="s").normalize()
            if before is not None and d >= before:
                continue
            if d not in first or ts < first[d][0]:
                first[d] = (ts, v)
        return {d: v for d, (_ts, v) in first.items()}

    def _build_rwa_by_chain(self, wanted: set[str]) -> pd.DataFrame:
        """Sum per chain and COMPLETE day of every RWA-category protocol's TVL on it. R17: one value per protocol and
        day (_daily_tvl), today left out (the one-call sum of /protocols serves today), and a chain with a protocol that
        could not be read is left out whole and named in self._rwa_unread (unknown is never 0)."""
        protocols = getattr(self, "_protocols_read", None)     # the list rwa() read this run (one /protocols call)
        if protocols is None:
            protocols = self.http.get(f"{API}/protocols")
        rwa = [p for p in protocols if str(p.get("category", "")).lower() in ("rwa", "rwa lending")]
        now = pd.Timestamp(self._today)
        frames = []
        self._rwa_unread = {}
        for p in rwa:
            on = set(p.get("chains") or []) & wanted
            if not on:
                continue
            try:
                j = self.http.get(f"{API}/protocol/{p['slug']}")
            except Exception as e:  # noqa: BLE001
                log.warning("RWA protocol %s failed: %s", p["slug"], e)
                for chain in on:
                    self._rwa_unread.setdefault(chain, []).append(str(p["slug"]))
                continue
            for chain, block in (j.get("chainTvls") or {}).items():
                if chain not in wanted:
                    continue
                daily = self._daily_tvl(block.get("tvl") or [], before=now)
                if not daily:
                    continue
                df = pd.DataFrame({"date": list(daily), "value": list(daily.values())})
                df["chain"] = chain
                frames.append(df)
        frames = [f for f in frames if f["chain"].iloc[0] not in self._rwa_unread]
        if not frames:
            return pd.DataFrame(columns=["date", "chain", "value"])
        return pd.concat(frames).groupby(["chain", "date"], as_index=False)["value"].sum()

    # ------------------------------------------------------------------ RWA by a DECLARED ISSUER LIST (R18, Plume)
    @staticmethod
    def _daily_pool_tvl(pts, before=None) -> dict:
        """ONE VALUE PER UTC DAY from a yields.llama.fi /chart/{pool} list: the pool's LAST snapshot of the day (the
        list is one snapshot a day near 23:00 UTC, some days two; read 2026-11-23). `before`: days on or after it are
        left out (today is not over). A point with no tvlUsd is no value (the day is then a hole, never 0)."""
        last: dict = {}
        for pt in pts or []:
            try:
                t = pd.Timestamp(pt["timestamp"])
                v = pt.get("tvlUsd")
                if v is None:
                    continue
                v = float(v)
            except (KeyError, TypeError, ValueError):
                continue
            if t.tzinfo is not None:
                t = t.tz_convert("UTC").tz_localize(None)
            d = t.normalize()
            if before is not None and d >= before:
                continue
            if d not in last or t >= last[d][0]:
                last[d] = (t, v)
        return {d: v for d, (_t, v) in last.items()}

    def _build_rwa_issuers(self, chain: str, spec: dict, plan: list) -> tuple[dict, str | None]:
        """{day: Σ over the DECLARED issuers of each one's value on `chain`} for every COMPLETE day from spec['from'],
        or ({}, why) when an issuer could not be read. One value per issuer-pool (or protocol) and day. A day is formed
        only where EVERY issuer has a value: a pool with no snapshot on a day inside its life, an issuer not served yet,
        a protocol with no point — the day is left out whole (never a short sum). `plan`: [(issuer spec, pool ids or
        None for a /protocol read)], from _rwa_issuers."""
        now = pd.Timestamp(self._today)
        yday = now - pd.Timedelta(days=1)
        start = pd.Timestamp(spec["from"])
        per = []
        for it, ids in plan:
            slug = it["slug"]
            try:
                if ids is None:
                    j = self.http.get(f"{API}/protocol/{slug}")
                    series = [self._daily_tvl(((j.get("chainTvls") or {}).get(chain) or {}).get("tvl") or [], before=now)]
                else:
                    series = [self._daily_pool_tvl((self.http.get(f"{YIELDS}/chart/{i}") or {}).get("data") or [],
                                                   before=now) for i in ids]
            except Exception as e:  # noqa: BLE001
                log.warning("RWA issuer %s failed: %s", slug, e)
                return {}, f"{slug} could not be read ({str(e)[:80]})"
            if any(not x for x in series):
                return {}, f"{slug}: a pool or protocol history came back empty"
            tot, d = {}, max(min(min(x) for x in series), start)
            while d <= yday:
                v, ok = 0.0, True
                for x in series:
                    if d < min(x):
                        continue                    # this pool was not listed yet (the issuer's other pools were)
                    if d not in x:
                        ok = False                  # a hole inside the pool's life: the issuer's day is not formed
                        break
                    v += x[d]
                if ok:
                    tot[d] = v
                d += pd.Timedelta(days=1)
            per.append(tot)
        if not per:
            return {}, "no issuer on the list"
        days = set(per[0])
        for tot in per[1:]:
            days &= set(tot)
        return {d: sum(tot[d] for tot in per) for d in sorted(days)}, None

    def _rwa_issuers(self, chain: str, name: str, protocols: list, window_days, out) -> bool:
        """R18 (Jake 2026-11-24): rwa_defillama_usd of a chain with a DECLARED ISSUER LIST (config.RWA_ISSUERS) = Σ of
        the same issuers wherever DefiLlama now serves them — an issuer moved to its RWA product (module dummy.js: no
        TVL on /protocols) is read from its yields.llama.fi pools on the chain, one still on /protocols from its
        chainTvls. Today's row: one /pools call + the /protocols list already read. History: /chart/{pool} and
        /protocol/{slug}, ONCE over the whole served span from spec['from'] (the declared handover), afterwards only
        for owed days. An issuer that cannot be read — no pool listed, a declared pool gone, no chain figure — stores
        NOTHING for the day and says so. Returns False when the read must be made again."""
        import config                                      # noqa: PLC0415
        from .base import catch_up_owed
        spec = config.RWA_ISSUERS[name]
        lab = f"{SOURCE}_rwa_issuers"         # its own measuring point (not "defillama:…": the clean-up of the
        #                                       earlier leg matches that prefix)
        try:
            pools = (self.http.get(f"{YIELDS}/pools") or {}).get("data") or []
        except Exception as e:  # noqa: BLE001
            out.fail(SOURCE, name, f"{chain}: RWA issuer list — yields.llama.fi/pools could not be read ({str(e)[:80]}): "
                                   f"NOTHING STORED (the next run reads it again)", TIER)
            return False
        by_slug: dict = {}
        for q in pools:
            if q.get("chain") == chain:
                by_slug.setdefault(str(q.get("project")), []).append(q)
        prot = {str(q.get("slug")): q for q in protocols or []}
        total, unread, plan, parts = 0.0, [], [], []
        for it in spec["issuers"]:
            slug = it["slug"]
            if it.get("read") == "yields":
                ps = by_slug.get(slug) or []
                ids = sorted(str(q.get("pool")) for q in ps)
                gone = [i for i in it.get("pools", ()) if i not in ids]
                if not ps or gone or any(q.get("tvlUsd") is None for q in ps):
                    unread.append(f"{slug} (" + (f"declared pool {gone[0][:8]} not listed" if gone
                                                 else f"no pool with a TVL on {chain}") + ")")
                    continue
                v = sum(float(q["tvlUsd"]) for q in ps)
                plan.append((it, ids))
            else:
                v = ((prot.get(slug) or {}).get("chainTvls") or {}).get(chain)
                if v is None:
                    unread.append(f"{slug} (no {chain} figure on /protocols)")
                    continue
                v = float(v)
                plan.append((it, None))
            total += v
            parts.append(f"{slug} {v:,.0f}")
        if unread:
            out.fail(SOURCE, name, f"{chain}: RWA issuer list — {'; '.join(unread)[:300]}: the sum is incomplete, NOTHING "
                                   f"STORED (unknown is never 0; the next run reads them again)", TIER)
            return False
        out.add(tidy([(pd.Timestamp(self._today), total)], name, "rwa_defillama_usd", lab, TIER), SOURCE, name,
                f"{chain}:rwa issuer list = Σ {len(plan)} declared issuer(s) ({'; '.join(parts)}) — yields /pools + "
                f"/protocols", TIER)
        key = f"defillama:rwa:issuers:{name}"
        once = self.daily.due(key, "once")
        stored = self._stored(name, "rwa_defillama_usd")
        if stored and not once and not catch_up_owed(name, "rwa_defillama_usd"):
            return True
        hist, why = self._build_rwa_issuers(chain, spec, plan)
        if why:
            out.fail(SOURCE, name, f"{chain}: RWA issuer list history — {why}: NOTHING STORED for the past days (the next "
                                   f"run reads them again)", TIER)
            return False
        rows = tidy(list(hist.items()), name, "rwa_defillama_usd", lab, TIER)
        if rows.empty:
            out.fail(SOURCE, name, f"{chain}: RWA issuer list history — no complete day from {spec['from']}", TIER)
            return False
        if not (once or not stored):
            rows = window(rows, window_days)        # the routine window plus the owed days
        out.add(rows, SOURCE, name,
                f"{chain}:rwa issuer list history, {len(rows)} day(s) {rows['date'].min():%Y-%m-%d}.."
                f"{rows['date'].max():%Y-%m-%d}" + (f" — the ONE rebuild of the declared handover from {spec['from']}"
                                                    if once else ""), TIER)
        if once:
            self.daily.done(key, "once")
        return True

    # ------------------------------------------------------------------ RWA share (G17-5), a weekly turn
    # chainTvls keys that are not a chain's own TVL (DefiLlama's default TVL leaves them out)
    _NOT_CHAIN_TVL = {"borrowed", "staking", "pool2", "treasury", "vesting", "offers", "doublecounted", "liquidstaking",
                      "dcandlsoverlap"}

    def _rwa_share_file(self):
        return self.daily.f.parent / "rwa-share.json"

    def rwa_share(self, projects: list[dict], out, deadline=None) -> None:
        """PLUME'S SHARE OF DEFILLAMA'S RWA CATEGORY (G17-5; config.RWA_SHARE_TURN, MARKET_SHARE['Plume']): the RWA
        rebuild WITHOUT the chain filter — /protocols, then every RWA / RWA Lending protocol's /protocol/{slug} history
        (the reads _build_rwa_by_chain makes) — on a WEEKLY turn, at most `calls_per_run` protocol calls a run, resumed
        from a cache until every protocol is read (the BigQuery P2P turn's pattern). Then, per complete day:
        market_share_category_usd = Σ each protocol's TVL on every chain, market_share_pct = Σ its TVL on the project's
        chain ÷ that. A protocol that could not be read leaves the total incomplete: nothing is stored, and it says so."""
        import json
        import time as _time
        import config                                      # noqa: PLC0415
        spec = getattr(config, "RWA_SHARE_TURN", None) or {}
        name = spec.get("project")
        if not name or name not in {p["name"] for p in projects}:
            return
        f = self._rwa_share_file()
        try:
            st = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        except (OSError, ValueError):
            st = {}
        now = pd.Timestamp(self._today)
        if not st.get("slugs"):
            last = st.get("turn_on")
            if last and (now - pd.Timestamp(last)).days < int(spec["cadence_days"]):
                out.mark_current(SOURCE, name, "market_share_pct", f"market_share_pct: the RWA turn is weekly — last "
                                                                   f"turn {last}", TIER)
                return
            try:
                protocols = self.http.get(f"{API}/protocols")
            except Exception as e:  # noqa: BLE001
                out.fail(SOURCE, name, f"market_share_pct: RWA turn — /protocols: {e}", TIER)
                return
            slugs = sorted({str(q["slug"]) for q in protocols
                            if str(q.get("category", "")).lower() in ("rwa", "rwa lending") and q.get("slug")})
            st = {"turn_on": st.get("turn_on"), "started": self._today, "slugs": slugs, "done": {}, "failed": {}}
        keep_from = now - pd.Timedelta(days=int(spec.get("keep_days", 455)))
        pending = [x for x in st["slugs"] if x not in st["done"]]
        calls = 0
        for slug in pending:
            if calls >= int(spec["calls_per_run"]) or (deadline is not None and deadline - _time.monotonic() < 5):
                break
            calls += 1
            try:
                j = self.http.get(f"{API}/protocol/{slug}")
            except Exception as e:  # noqa: BLE001
                tries = int((st["failed"].get(slug) or {}).get("tries", 0)) + 1
                st["failed"][slug] = {"tries": tries, "error": str(e)[:160]}
                if tries >= 2:
                    st["done"][slug] = {"t": {}, "o": {}, "failed": str(e)[:160]}
                continue
            tot: dict = {}
            own: dict = {}
            for ch, block in (j.get("chainTvls") or {}).items():
                if "-" in ch or ch.lower() in self._NOT_CHAIN_TVL:
                    continue
                for d, v in self._daily_tvl(block.get("tvl") or [], before=now).items():   # R17: one value a day
                    if d < keep_from:
                        continue                      # older than the window (today is left out by _daily_tvl)
                    k = str(d.date())
                    tot[k] = tot.get(k, 0.0) + v
                    if ch == spec["chain"]:
                        own[k] = own.get(k, 0.0) + v
            st["done"][slug] = {"t": tot, "o": own, "on": self._today}
        left = [x for x in st["slugs"] if x not in st["done"]]
        if left:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(st), encoding="utf-8")
            out.log.append(LogEntry(SOURCE, name, 0, "ok", f"market_share_pct: RWA turn IN PROGRESS — {len(st['done'])} "
                                                           f"of {len(st['slugs'])} RWA protocol(s) read ({calls} this "
                                                           f"run); resumes next run", TIER))
            return
        failed = sorted(x for x, v in st["done"].items() if v.get("failed"))
        st_done, n = st["done"], len(st["slugs"])
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"turn_on": self._today, "slugs": [], "done": {}, "failed": {}}), encoding="utf-8")
        if failed:
            out.fail(SOURCE, name, f"market_share_pct: RWA turn read {n - len(failed)} of {n} protocol(s) — "
                                   f"{', '.join(failed[:6])} could not be read: the category total is incomplete, "
                                   f"NOTHING STORED (the next weekly turn reads them again)", TIER)
            return
        # a turn that spans runs read its protocols on different days: a protocol read on day X holds nothing after X-1,
        # so a later day would be summed WITHOUT it (understated). Only the days every protocol covers are stored; the
        # days after are owed to the next turn (never a partial sum).
        reads = [v["on"] for v in st_done.values() if v.get("on")]
        last_ok = (pd.Timestamp(min(reads)) - pd.Timedelta(days=1)) if reads else None
        days = sorted({d for v in st_done.values() for d in v["t"] if last_ok is None or pd.Timestamp(d) <= last_ok})
        rows_t, rows_s = [], []
        for d in days:
            t = sum(v["t"].get(d, 0.0) for v in st_done.values())
            o = sum(v["o"].get(d, 0.0) for v in st_done.values())
            if t > 0:
                rows_t.append((pd.Timestamp(d), t))
                rows_s.append((pd.Timestamp(d), o / t))
        if not rows_t:
            out.fail(SOURCE, name, f"market_share_pct: RWA turn read {n} protocol(s) and no day holds a total", TIER)
            return
        src = f"{SOURCE}:rwa_turn:RWA[{n}]"
        out.add(tidy(rows_t, name, "market_share_category_usd", src, TIER), SOURCE, name,
                f"market_share_category_usd: Σ TVL on every chain of {n} RWA-category protocol(s), {len(rows_t)} day(s) "
                f"{rows_t[0][0]:%Y-%m-%d}..{rows_t[-1][0]:%Y-%m-%d}", TIER)
        out.add(tidy(rows_s, name, "market_share_pct", src, TIER), SOURCE, name,
                f"market_share_pct: Σ chainTvls['{spec['chain']}'] ÷ that, latest {rows_s[-1][1]:.2%} "
                f"({rows_s[-1][0]:%Y-%m-%d}) — weekly RWA turn complete", TIER)

    def rwa(self, projects: list[dict], window_days, out):
        # R44 lane PL: the tags the project's SERIES are read under (metric_archetypes, config.apply_archetypes_r20: a
        # re-tag moves no series). Plume left A1 for A3 (Jake 2026-12-08) and keeps its chain's RWA series.
        wanted = {p["defillama_chain"]: p["name"] for p in projects
                  if p.get("defillama_chain") and 1 in (p.get("metric_archetypes") or p["archetypes"])}
        if not wanted:
            return
        # ONCE A DAY (2026-09-28): /protocols plus one full-history /protocol/{slug} per RWA
        # protocol on any wanted chain — the costliest call set here, for a daily figure.
        # R18: not while a chain's issuer-list handover is still owed its ONE rebuild — the run's clean-up has already
        # removed the earlier leg's rows from the handover day, so the read must not wait for tomorrow
        import config as _cfg                              # noqa: PLC0415
        owed_once = any(n in getattr(_cfg, "RWA_ISSUERS", {}) and self.daily.due(f"defillama:rwa:issuers:{n}", "once")
                        for n in wanted.values())
        if not self.daily.due("defillama:rwa", self._today) and not owed_once:
            for chain, name in wanted.items():
                out.mark_current(SOURCE, name, "rwa_defillama_usd",
                                 f"{chain}: RWA category already rebuilt today ({self._today}); "
                                 f"a daily TVL series, rebuilt tomorrow.", TIER)
            return
        # ONE CALL A DAY ONCE THE HISTORY IS STORED (Round G7 item 4a, Jake 2026-10-19: defillama_tvl timed out with 62
        # calls — the slowest /protocol/theo-network-thusd 14.2 s — and rwa_defillama_usd for Near and Plume went 11 days
        # stale). The RWA figure is a SUM over every RWA-category protocol on the chain — 60 on Ethereum, which is why the
        # tier called protocols outside the portfolio. DefiLlama has no free category-by-chain route (/categories answers
        # 402, paid), but /protocols — ONE call — carries each protocol's CURRENT TVL per chain (chainTvls), so today's sum
        # needs no per-protocol call: every portfolio chain gets a fresh read EVERY run. The per-protocol history build
        # runs only for a chain with no stored history yet.
        # P5-1.11: a chain with days the catch-up asked to read back (fetch.base.catch_up_owed) also gets the history
        # build — today's one-call sum cannot serve a past day (Jake's run 2026-11-04: rwa_defillama_usd holes were
        # never read back once any history was stored); window() keeps the owed days, never an overwrite
        from .base import catch_up_owed
        need_history = {c: n for c, n in wanted.items()
                        if not self._stored(n, "rwa_defillama_usd") or catch_up_owed(n, "rwa_defillama_usd")}
        # R17: a chain whose rows of the routine window were stored by the history build while it summed a protocol's
        # 'current' point onto its daily point (config.RWA_REREAD_ONCE) is rebuilt ONCE, so those days are restated
        import config                                      # noqa: PLC0415
        reread = {c: n for c, n in wanted.items() if n in getattr(config, "RWA_REREAD_ONCE", {})
                  and self.daily.due(f"defillama:rwa:daily-points:{n}", "once")}
        need_history.update(reread)
        # R18: a chain with a DECLARED ISSUER LIST (config.RWA_ISSUERS) is summed by issuer, not by DefiLlama's category
        issuers = {c: n for c, n in wanted.items() if n in getattr(config, "RWA_ISSUERS", {})}
        for c in issuers:
            need_history.pop(c, None)
        issuers_ok = True
        today_rows = {}
        try:
            protocols = self.http.get(f"{API}/protocols")
            self._protocols_read = protocols
            rwa = [q for q in protocols if str(q.get("category", "")).lower() in ("rwa", "rwa lending")]
            for chain in wanted:
                on = [q for q in rwa if chain in (q.get("chains") or [])]
                today_rows[chain] = (sum(float((q.get("chainTvls") or {}).get(chain) or 0) for q in on), len(on))
        except Exception as e:  # noqa: BLE001
            out.fail(SOURCE, None, f"RWA category (/protocols): {e}", TIER)
            return
        for chain, name in wanted.items():
            v, n = today_rows[chain]              # R17: today's one-call sum for EVERY chain (the history build stops
            #                                       at yesterday: today is not over there)
            if chain in issuers:
                # the pure category figure stays on file as a cross-check row; the series is the issuer list's
                if n:
                    out.add(tidy([(pd.Timestamp(self._today), v)], name, "rwa_defillama_category_usd", SOURCE, TIER),
                            SOURCE, name, f"{chain}:rwa CATEGORY cross-check = Σ chainTvls[{chain}] over {n} RWA-category "
                                          f"protocol(s) still on /protocols", TIER)
                issuers_ok = self._rwa_issuers(chain, name, protocols, window_days, out) and issuers_ok
                continue
            if chain in need_history and not n:
                continue
            if not n:
                out.add(None, SOURCE, name, f"{chain}: no RWA-category protocols on chain", TIER)
                continue
            # the same source label as the history rows: the same quantity from the same provider — ONE measuring point
            out.add(tidy([(pd.Timestamp(self._today), v)], name, "rwa_defillama_usd", SOURCE, TIER), SOURCE, name,
                    f"{chain}:rwa category = Σ chainTvls[{chain}] over {n} RWA protocol(s) from /protocols (one call)", TIER)
        if not need_history:
            if issuers_ok:
                self.daily.done("defillama:rwa", self._today)
            return
        wanted = need_history
        try:
            if self._rwa_by_chain is None:
                self._rwa_by_chain = self._build_rwa_by_chain(set(wanted))
                if issuers_ok:
                    self.daily.done("defillama:rwa", self._today)
        except Exception as e:  # noqa: BLE001
            out.fail(SOURCE, None, f"RWA category: {e}", TIER)
            return
        unread = getattr(self, "_rwa_unread", None) or {}
        for chain, name in wanted.items():
            if chain in unread:
                out.fail(SOURCE, name, f"{chain}: RWA category history — {', '.join(unread[chain][:6])} could not be "
                                       f"read: the sum is incomplete, NOTHING STORED for the past days (the next run "
                                       f"reads them again)", TIER)
                continue
            sub = self._rwa_by_chain[self._rwa_by_chain["chain"] == chain]
            if chain in reread and not sub.empty:
                self.daily.done(f"defillama:rwa:daily-points:{name}", "once")
            if sub.empty:
                out.add(None, SOURCE, name, f"{chain}: no RWA-category protocols on chain", TIER)
                continue
            out.add(window(tidy(zip(sub["date"], sub["value"]), name, "rwa_defillama_usd", SOURCE, TIER), window_days),
                    SOURCE, name, f"{chain}:rwa category", TIER)

    def run(self, projects: list[dict], window_days, out):
        # ===== HISTORY ONCE, THEN ONCE A DAY (Jake, 2026-10-05, A). =====
        # DefiLlama's fees/protocol/chain/stablecoin endpoints take NO date parameter — every call
        # downloads the series since inception (a /protocol payload runs to MBs), and two of Jake's
        # runs hit the 150s budget doing it. The request cannot be narrowed, so it is made at most
        # once a day per project: a project whose read today stored a complete day for yesterday
        # with no failure is not called again until tomorrow (its metrics are marked current, not
        # gaps). Storing is unchanged: the window (30 days, 365 for a backfill pair) of what came.
        yday = today().normalize() - pd.Timedelta(days=1)
        if self.part == "rwa_share":
            # G18-6: the weekly RWA turn alone, on its own budget (fetch.TIER_ORDER defillama_rwa_share)
            import time as _time
            from . import _budget                                       # noqa: PLC0415
            self.rwa_share(projects, out, None if getattr(self, "unbounded", False)
                           else _time.monotonic() + _budget("defillama_rwa_share") - 10.0)
            return
        if self.part == "rwa":
            # R30 item 1: THE RWA SUM IN ITS OWN TIER (defillama_rwa). It ran first inside defillama_tvl (G7 4a) and its
            # two listing calls (yields /pools 43 s, /protocols 37 s on Jake's R30 run) took 80 s of that tier's 140 s
            # before the first per-project download: the per-project TVL reads (Pendle's protocol TVL, Near's DEX
            # volume) got what was left. Now neither can cost the other its frames.
            self.rwa(projects, window_days, out)
            return
        # THE TVL TIER STOPS ITSELF AND KEEPS WHAT IT READ (Round G6 item 0d, Jake's G5 run 12:24: defillama_tvl timed
        # out at 150 s over 28 calls — /protocol/aerodrome 35.3 s, /protocol/uniswap 32.9 s — and an abandoned tier's
        # 26 daily marks were dropped, so every run started again from the first project). Before each project it
        # stops when less than the slowest project so far (at least TVL_STOP_FLOOR_S) is left; the projects done
        # keep their marks, and a saved cursor starts the next run at the first project not reached.
        # R30 item 1 (Jake's full run: "defillama" TIMED OUT after 150 s, 43 calls, 65 s in requests — CAUSE: CODE): the
        # FEES tier had no deadline and no cursor, so it was cut mid-project, its marks were dropped, and the next run
        # started again at Bitcoin — the projects late in config order (Pendle is 27th of 30) were never reached. It
        # now stops itself and resumes from its own cursor exactly as the TVL tier does.
        import time as _time
        deadline, tier_name = None, ("defillama" if self.part == "fees" else "defillama_tvl")
        cursor_key = FEES_CURSOR_KEY if self.part == "fees" else TVL_CURSOR_KEY
        if self.part in ("fees", "tvl") and not getattr(self, "unbounded", False):
            from . import _budget                                       # noqa: PLC0415
            deadline = _time.monotonic() + _budget(tier_name) - 10.0     # 10 s to hand back what it read
            cur = self.daily.get(cursor_key) or ""
            names = [p["name"] for p in projects]
            if cur in names:
                i = names.index(cur)
                projects = list(projects[i:]) + list(projects[:i])
            # R43 lane RV (Jake 2026-12-07: Aave, Aethir, Ether.fi, Pyth, Solana, Fluid stopped at 12-02/12-03 while
            # DefiLlama served 12-06): THE MOST-BEHIND PROJECT IS READ FIRST. The cursor alone did not hold: a scoped
            # run (--project Plume, 12-04 12:01 and 12-07 10:43) finished without stopping and cleared it, so the next
            # daily run started at the head of the scope again and the same tail ran out of budget (12-07 09:17: 8 left
            # out). The order now comes from the store (stable on the cursor's rotation): no run can reset it, and a
            # project left out today is behind the ones read, so it goes first tomorrow.
            projects = self._stalest_first(projects, "" if self.part == "fees" else "_" + self.part)
        # THE RWA SUM FIRST (Round G7 item 4a): one /protocols call once every chain has history — the per-project TVL
        # downloads after it can no longer starve it (Near / Plume rwa_defillama_usd went 11 days stale behind them).
        # A chain still without history keeps the costly per-protocol build at the end, where it always was.
        # R30: only part="all" (an unbounded read) still does it here; the daily run has it in tier defillama_rwa.
        rwa_after = True
        if self.part == "all":
            wanted = [p for p in projects if p.get("defillama_chain")
                      and 1 in (p.get("metric_archetypes") or p["archetypes"])]     # R44 lane PL, as rwa()
            if wanted and all(self._stored(p["name"], "rwa_defillama_usd") for p in wanted):
                self.rwa(projects, window_days, out)
                rwa_after = False
        slowest, left_out = TVL_STOP_FLOOR_S, []
        for p in projects:
            name, key = p["name"], f"defillama{'' if self.part in ('all', 'fees') else '_' + self.part}:project:{p['name']}"
            if deadline is not None and self.daily.due(key, self._today) \
                    and deadline - _time.monotonic() < slowest:
                left_out.append(name)
                continue
            # A SERIES NEVER STORED IS READ TODAY, WHATEVER RAN EARLIER (Jake's fix round 2, R1 / R6: NEAR's Intents
            # revenue and Pendle's Boros fees were added mid-day and skipped as "read complete earlier today")
            unread = ([c["metric"] for c in p.get("defillama_component_slugs") or () if not self._stored(name, c["metric"])]
                      if self.part != "tvl" else [])
            if unread and not self.daily.due(key, self._today):
                log.info("defillama %s: read again today — never stored: %s", name, ", ".join(unread))
            elif not self.daily.due(key, self._today):
                done = (self.daily.get(key + ":metrics") or "").split(",")
                for m in (m for m in done if m):
                    out.mark_current(SOURCE, name, m, f"{m}: DefiLlama read complete through {yday.date()} "
                                                      f"earlier today ({self._today}) — its endpoints serve "
                                                      f"full history only, so not re-downloaded until tomorrow",
                                     TIER)
                continue
            n_log, n_frames = len(out.log), len(out.frames)
            t0 = _time.monotonic()
            self._project(p, window_days, out)
            slowest = max(slowest, _time.monotonic() - t0)
            mine = [e for e in out.log[n_log:] if e.source == SOURCE and e.project == name]
            frames = [f for f in out.frames[n_frames:] if not f.empty and (f["project"] == name).all()]
            complete = frames and max(pd.Timestamp(f["date"].max()) for f in frames) >= yday
            if complete and self.part in ("all", "fees"):
                # R43 lane RV: A SERIES THAT STOPS SHORT KEEPS ITS PROJECT DUE (business.py's "NOT marked read today"
                # rule, per series). One series reaching yesterday used to mark the project read for the day while
                # another (an adapter that lags, e.g. NEAR Intents' Dune-backed one) stopped days earlier; the next
                # run that day skipped it. A series more than SERIES_ENDED_DAYS behind is taken as ended, not lagging.
                newest: dict = {}
                for f in frames:
                    for m, g in f.groupby("metric"):
                        d = pd.Timestamp(g["date"].max()).normalize()
                        newest[m] = max(newest.get(m, d), d)
                short = sorted(m for m, d in newest.items() if yday - pd.Timedelta(days=SERIES_ENDED_DAYS) <= d < yday)
                if short:
                    complete = False
                    out.log.append(LogEntry(SOURCE, name, 0, "ok", "newest day served before "
                                            f"{yday.date()} for {', '.join(f'{m} ({newest[m].date()})' for m in short)}"
                                            " — NOT marked read today; the next run reads it again", TIER))
            if complete and not any(e.status == "failed" for e in mine):
                self.daily.set(key + ":metrics", ",".join(sorted({m for f in frames for m in f["metric"].unique()})))
                self.daily.done(key, self._today)
        if left_out:
            self.daily.set(cursor_key, left_out[0])
            out.log.append(LogEntry(SOURCE, None, 0, "ok",
                                    f"{tier_name}: STOPPED before its budget — {len(left_out)} project(s) left for "
                                    f"the next run, which starts at {left_out[0]}: {', '.join(left_out)} (slowest "
                                    f"project this run {slowest:.0f}s); the projects read keep their marks", TIER))
        elif deadline is not None and (self.daily.get(cursor_key) or "") in {p["name"] for p in projects}:
            # R43 lane RV: cleared only by a run whose scope held the cursor's project — a scoped run (--project Plume)
            # does not wipe what the full run left for its tail
            self.daily.set(cursor_key, "")
        if self.part == "all" and rwa_after and (deadline is None
                                                         or deadline - _time.monotonic() >= TVL_STOP_FLOOR_S):
            self.rwa(projects, window_days, out)
        if self.part == "all":
            self.rwa_share(projects, out, deadline)

    def _stalest_first(self, projects: list, part_tag: str) -> list:
        """R43 lane RV: the projects ordered by how far behind their stored DefiLlama series are, the most-behind first
        (a stable sort: ties keep the cursor's rotation). A project's lag is the OLDEST newest-stored day among the
        metrics its last complete read stored (daily mark `defillama{part}:project:<name>:metrics`), DefiLlama rows only;
        a series more than SERIES_ENDED_DAYS behind the project's own newest is taken as ended and not counted. A
        project with no mark or no stored row goes first (nothing held: read it)."""
        st = getattr(self, "stored_long", None)
        if st is None or getattr(st, "empty", True) or len(projects) < 2:
            return list(projects)
        try:
            src = st["source"].astype(str)
            dl = st[src.str.startswith(SOURCE)]
            newest = dl.groupby(["project", "metric"])["date"].max()
        except Exception as e:  # noqa: BLE001 — the order is a preference: never a reason to read nothing
            log.warning("defillama: stalest-first order not made (%s); the cursor's order kept", e)
            return list(projects)
        floor = pd.Timestamp.min

        def lag(p):
            ms = [m for m in (self.daily.get(f"defillama{part_tag}:project:{p['name']}:metrics") or "").split(",") if m]
            days = [pd.Timestamp(newest.get((p["name"], m), floor)) for m in ms]
            if not days:
                return floor
            top = max(days)
            if top == floor:
                return floor
            live = [d for d in days if d >= top - pd.Timedelta(days=SERIES_ENDED_DAYS)]
            return min(live) if live else top
        return sorted(projects, key=lag)

    def _project(self, p: dict, window_days, out) -> None:
        if self.part in ("all", "fees"):
            self.fees(p, window_days, out)
            # AFTER the fetch, so the check costs nothing when the fetch already failed — and
            # runs on every project with a slug rather than only where somebody suspects one.
            # Morpho's restructure sat unnoticed for eleven days precisely because nothing looked
            # unless a human went looking.
            self.check_restructure(p, out)
        if self.part == "fees":
            return
        self.protocol_tvl(p, window_days, out)
        self.lending_supply(p, window_days, out)
        self.chain_tvl(p, window_days, out)
        self.stablecoins(p, window_days, out)
        self.trading_volume(p, out)

    def trading_volume(self, project: dict, out) -> None:
        """DEX and perps volume BY CHAIN (config.TRADING_THROUGHPUT; Jake, 2026-09-30) — the whole
        daily chart each time (two calls a chain), complete days only. The response's `chain` must
        be the declared label: two slugs are unverified live, and a slug that resolved to another
        chain would store its volume under this one. A leg the chain is not covered for is not
        called; a refusal (the derivatives route is pro-only in today's docs) is logged with what
        came back and stores nothing."""
        import config
        name = project["name"]
        spec = config.TRADING_THROUGHPUT["chains"].get(name)
        if not spec:
            return
        for metric in spec["covered"]:
            if metric not in config.TRADING_THROUGHPUT["endpoints"]:
                continue                    # served elsewhere (Hyperliquid perps: fetch/hl_candles.py)
            path = config.TRADING_THROUGHPUT["endpoints"][metric].format(slug=spec["slug"])
            # D1-1: a chain whose total is dominated by one protocol reads the per-protocol breakdown too (same call)
            required = tuple((spec.get("required_in_breakdown") or {}).get(metric) or ())
            hold = (spec.get("hold_after_drop") or {}).get(metric)          # D6-5
            params = dict(config.TRADING_THROUGHPUT["params"])
            if required or hold:
                params["excludeTotalDataChartBreakdown"] = "false"
            try:
                j = self.http.get(f"{API}{path}", params=params)
            except Exception as e:  # noqa: BLE001 — a failed source must not kill the run
                out.fail(SOURCE, name, f"{metric}: {path}: {e}"
                         + (" — the derivatives route is PRO-ONLY in DefiLlama's current docs" if
                            "derivatives" in path else ""), 1)
                continue
            got = str((j or {}).get("chain") or "") if isinstance(j, dict) else ""
            if got.lower() != spec["label"].lower():
                out.fail(SOURCE, name, f"{metric}: {path} answered for chain {got!r}, not {spec['label']!r} — "
                                       f"NOTHING STORED ({spec.get('slug_status', 'slug from the sdk')})", 1)
                continue
            rows = [(pd.Timestamp(int(t), unit="s").normalize(), float(v)) for t, v in (j.get("totalDataChart") or [])
                    if v is not None]
            rows = [(d, v) for d, v in rows if d < today()]
            refused = []
            bd = ({pd.Timestamp(int(t), unit="s").normalize(): (b or {})
                   for t, b in (j.get("totalDataChartBreakdown") or [])} if (required or hold) else {})
            if hold:
                # D6-5 (Jake, APPROVED 2026-10-27): A LEG THAT DROPS TO 0 IS HELD, NOT FORMED. A day whose
                # hold["protocol"] leg reads 0 (or is absent) inside a run that began right after a day it was non-zero
                # is not stored until a re-read shows the leg, or the day is hold["days"] old (then stored as served);
                # each held day goes on the provisional list (config.provisional_series) with the reason.
                held, prev, in_run = [], None, False
                for d, _v in sorted(rows):
                    lv = float((bd.get(d) or {}).get(hold["protocol"]) or 0)
                    in_run = (lv <= 0) and (in_run or (prev is not None and prev > 0))
                    if in_run and (today() - d).days < int(hold["days"]):
                        held.append(d)
                    prev = lv
                rows = [(d, v) for d, v in rows if d not in set(held)]
                why_h = (f"{hold['protocol']}'s leg reads 0 after a non-zero day — not formed until re-read non-zero or "
                         f"{hold['days']} days old (SPEC D6-5)")
                config.set_provisional_held(name, metric, [str(d.date()) for d in held], why_h)
                if held:
                    out.log.append(LogEntry(SOURCE, name, 0, "ok", f"{metric}: HELD {len(held)} day(s) "
                                            f"{', '.join(str(d.date()) for d in held)} — {why_h}", 1))
            if required:
                # A DAY WITHOUT THE PROTOCOL THAT MAKES MOST OF IT IS PARTIAL, NOT LOW (D1-1, Jake's 10-26 run: NEAR
                # Intents — 85-95% of Near's DEX volume, read from a Dune dataset — was absent from the breakdown on
                # 10-23..10-25 until DefiLlama backfilled it the same afternoon; the chain total read 4.4M-9.4M against
                # ~90M-140M). Such a day is NOT STORED, so every window over it refuses it rather than summing it.
                keep = []
                for d, v in rows:
                    miss = [r for r in required if not float((bd.get(d) or {}).get(r) or 0) > 0]
                    (refused if miss else keep).append((d, miss))
                ok_days = {d for d, _m in keep}
                rows = [(d, v) for d, v in rows if d in ok_days]
                if refused:
                    out.log.append(LogEntry(SOURCE, name, 0, "ok", f"{metric}: REFUSED {len(refused)} day(s) — "
                                            f"{', '.join(sorted(set(m for _d, ms in refused for m in ms)))} absent "
                                            f"from DefiLlama's breakdown on {', '.join(str(d.date()) for d, _m in refused[-5:])}"
                                            f" (a partial day, not stored; re-read next run)", 1))
            if not rows:
                out.fail(SOURCE, name, f"{metric}: {path} carried no daily chart", 1)
                continue
            frame = tidy(rows, name, metric, f"{SOURCE}:{path.split('/')[2]}:{spec['slug']}", 1)
            out.add(frame, SOURCE, name, f"{metric} = DefiLlama {path}: {len(frame)} day(s) "
                                         f"{rows[0][0].date()}..{rows[-1][0].date()} (chain {got!r}) — "
                                         f"NOT settlement volume", 1)


# ===== MORPHO'S OWN API: THE SAME FIGURES THE TVL ADAPTER READS AND DISCARDS. 2026-09-23. =====
#
# ** THE DEFILLAMA ROUTE CAN ONLY APPROXIMATE THIS. ** morpho-blue's tvl function sums the Morpho
# Blue singleton's balance of every market's collateralToken as well as its loanToken, so
# tvl + borrowed is supplied PLUS collateral and the utilisation it yields reads too small.
#
# Morpho publishes the per-market state — supplyAssetsUsd and borrowAssetsUsd — through a free
# GraphQL endpoint. Summed across markets that is utilisation with no collateral in the
# denominator: the figure itself rather than a labelled approximation of it.
#
# ** IT WRITES NOTHING WHILE status IS unconfirmed. ** The endpoint is egress-blocked from the
# environment this was written in, so it has not been shown to answer. A source is not promoted
# to primary until it fetches on a live run — this book has been burned by the other order. The
# adapter runs, reports exactly what came back, and refuses to store until somebody flips the
# flag on the strength of a run that worked.
MORPHO_SKIP_CAP = 10_000                # blue-api's largest accepted skip (2026-12-11)


def _collateral_usd(asset: dict):
    """The collateral's USD price from blue-api's Asset (P3-A5): `price` is an AssetPrice object {usd, timestamp} since
    blue-api renamed `priceUsd` (2026-11-02 error: 'Cannot query field "priceUsd" on type "Asset". Did you mean
    "price"?'). None when Morpho gives no price (price: null) — never 0."""
    p = (asset or {}).get("price")
    usd = p.get("usd") if isinstance(p, dict) else None
    return None if usd is None else float(usd)


class MorphoBlueApi:
    """Per-market supply and borrow, summed, from Morpho's own GraphQL API."""

    SOURCE = "morpho_api"
    TIER = 1

    def __init__(self, **_ignored):
        self.http = Http(min_interval=0.5)

    def _query(self, endpoint: str, query: str, variables: dict | None = None):
        return self.http.post(endpoint, json_body={"query": query,
                                                   "variables": variables or {}})

    def run(self, projects: list[dict], window_days, out):
        when = today()
        for p in projects:
            api = p.get("lending_api") or {}
            if not api.get("endpoint"):
                continue
            name = p["name"]
            try:
                chains = self._query(api["endpoint"], api["chains_query"])
                ids = [c["id"] for c in (((chains or {}).get("data") or {}).get("chains") or [])]
            except Exception as e:  # noqa: BLE001 — a failed source must not kill the run
                out.fail(self.SOURCE, name, f"{api['endpoint']}: chains query failed: {e}",
                         self.TIER)
                continue
            if not ids:
                out.fail(self.SOURCE, name,
                         f"{api['endpoint']} answered but listed no chains. Response keys: "
                         f"{', '.join(sorted(chains or {})) or 'none'}", self.TIER)
                continue

            supply, borrow, seen, skip = 0.0, 0.0, 0, 0
            empty, lopsided, unfiltered = 0, [], 0
            verify = api.get("verify_field")
            try:
                while True:
                    page = self._query(api["endpoint"], api["markets_query"],
                                       {"c": ids, "skip": skip,
                                        "first": int(api.get("page_size", 1000))})
                    node = (((page or {}).get("data") or {}).get("markets") or {})
                    items = node.get("items") or []
                    for it in items:
                        seen += 1
                        # ===== ** THE FILTER IS VERIFIED, NOT TRUSTED. ** A where-clause the
                        # server does not understand is not an error — it comes back 200 with
                        # the WHOLE permissionless population, which is $39.47bn of mostly
                        # fabricated supply at 98% utilisation. Asking each row to confirm it is
                        # listed is the only thing standing between a dropped filter and that
                        # number being written to the sheet.
                        if verify and it.get(verify) is not True:
                            unfiltered += 1
                        st = it.get("state") or {}
                        sv, bv = st.get(api["supply_field"]), st.get(api["borrow_field"])
                        # ===== TWO KINDS OF ABSENCE, AND ONLY ONE OF THEM IS A PROBLEM. =====
                        # ** BOTH FIELDS ABSENT: an empty market. ** It contributes nothing to
                        # either side, so dropping it and summing it as zero are the same
                        # arithmetic — the difference is only whether anyone is alarmed. The
                        # 2026-09-23 probe settled this on the real population: of 1,117 markets
                        # with no borrowAssetsUsd, ZERO carried a supply figure.
                        #
                        # ** ONE PRESENT AND THE OTHER ABSENT: refuse the whole read. ** That is
                        # a market with supply and an unreadable borrow side, and there is no
                        # safe default — summing the missing side as 0 understates utilisation,
                        # and dropping the market understates supply. It has not been observed,
                        # and the guard stays for the day it is.
                        if sv is None and bv is None:
                            empty += 1
                            continue
                        if sv is None or bv is None:
                            lopsided.append(str(it.get("marketId"))[:18])
                            continue
                        supply += float(sv)
                        borrow += float(bv)
                    total = (node.get("pageInfo") or {}).get("countTotal")
                    if not items or (total is not None and seen >= int(total)):
                        break
                    skip += int(api.get("page_size", 1000))
            except Exception as e:  # noqa: BLE001
                out.fail(self.SOURCE, name, f"{api['endpoint']}: markets query failed: {e}",
                         self.TIER)
                continue

            detail = (f"{seen} listed market(s) across {len(ids)} chain(s): "
                      f"{api['supply_field']}={supply:,.0f}, {api['borrow_field']}={borrow:,.0f}"
                      + (f"; {empty} empty market(s) carried neither field and were dropped"
                         if empty else ""))
            if unfiltered:
                out.fail(self.SOURCE, name,
                         f"{api['endpoint']}: THE LISTED FILTER DID NOT APPLY — {unfiltered} "
                         f"of {seen} market(s) came back with {verify} not true, although the "
                         f"query asks for where:{{{api.get('filter_field')}:true}}. A filter the "
                         f"server ignores returns the WHOLE permissionless population, which is "
                         f"~$39.5bn at ~98% utilisation and mostly fabricated oracle prices. "
                         f"NOTHING STORED. Re-check the filter's field name against the schema "
                         f"before changing anything here.", self.TIER)
                continue
            if lopsided:
                # ** ONE SIDE PRESENT WITHOUT THE OTHER. ** Not observed on the real population,
                # and kept because the day it happens there is no safe default — see above.
                out.fail(self.SOURCE, name,
                         f"{api['endpoint']}: {len(lopsided)} market(s) carry ONE of "
                         f"{api['supply_field']}/{api['borrow_field']} and not the other "
                         f"({', '.join(lopsided[:5])}{'...' if len(lopsided) > 5 else ''}). "
                         f"{detail}. NOTHING SUMMED INTO A FIGURE — summing the missing side as "
                         f"0 understates utilisation and dropping the market understates supply, "
                         f"and which is right is not knowable from the absence itself.",
                         self.TIER)
                continue
            if supply <= 0:
                out.fail(self.SOURCE, name, f"{api['endpoint']}: supply summed to 0. {detail}",
                         self.TIER)
                continue

            if api.get("status") != "confirmed":
                # THE WHOLE POINT OF THE UNCONFIRMED STATE: it reports what it would have
                # written, so one run settles whether the route works — and writes nothing.
                #
                # ===== ** "IT WORKED" IS WHAT THIS LINE USED TO SAY, AND IT WAS WRONG. ** =====
                # The first live run fetched cleanly and reported $39.47bn supplied against
                # $38.73bn borrowed — 98.1% utilisation, which no lending protocol runs at. The
                # message called that a success and invited a human to flip the flag, because
                # the only thing it had actually established was that the FIELD NAMES were
                # right. A route is confirmed when its number is EXPLAINED, not when it parses.
                # So the line now says what it really showed, and when the implied utilisation
                # is outside the band it says plainly that this is not ready to confirm.
                band = api.get("plausible_utilisation")
                util = borrow / supply
                bad = bool(band) and not (float(band[0]) <= util <= float(band[1]))
                out.skipped(self.SOURCE, name,
                            f"supply_units and utilisation_pct NOT stored — lending_api.status "
                            f"is {api.get('status')!r}. THE FETCH PARSED: {detail}, which would "
                            f"give supply_units={supply:,.0f} and utilisation_pct={util:.4f}."
                            + (f" *** DO NOT CONFIRM ON THIS. *** {util:.4f} is outside the "
                               f"plausible {float(band[0]):.2f}-{float(band[1]):.2f} band for an "
                               f"aggregate lending utilisation, so the sum does not mean what "
                               f"the field name says and the route would swap a labelled bias "
                               f"for an unlabelled one. Run check_offline_items.py "
                               f"morpho_blue_api for the listed/unlisted split and the "
                               f"DefiLlama TVL cross-check before touching status."
                               if bad else
                               f" Parsing is NOT the bar: confirm only once the total has been "
                               f"cross-checked against DefiLlama's TVL for the same protocol. "
                               f"Then status 'confirmed' takes this route and stands "
                               f"DefiLlama's down."),
                            self.TIER)
                continue

            for metric, value in (("supply_units", supply),
                                  ("utilisation_pct", borrow / supply)):
                out.add(point(name, metric, value, f"{self.SOURCE}:markets", self.TIER, when),
                        self.SOURCE, name,
                        f"{metric} from Morpho's own API — {detail}. NO COLLATERAL in the "
                        f"denominator, unlike the DefiLlama route this replaces.", self.TIER)
            if api.get("interest"):
                self._interest(api, ids, name, when, out)
            if api.get("liquidations"):
                self._liquidations(api, ids, name, when, out)

    def _liquidations(self, api: dict, ids: list, name: str, when, out) -> None:
        """LIQUIDATION BONUSES PER DAY, LISTED MARKETS (Jake 2026-10-11, decision A7 on 5b87610: bonuses explained 97.6%
        of the in_interest_day gap, $443,550 of $454,331 over 2026-10-04..10). DefiLlama's fees count them (dimension-
        adapters fees/morpho: bonus = seized - seized / LIF, LIF = min(1.15, 1 / (0.3 x LLTV + 0.7))), our API reference
        did not. Each of the last `days` complete UTC days is read (marketTransactions, type Liquidation) and stored at
        its date — re-read every run, so a missed day fills itself. Priced at the collateral's price{usd} (P3-A5:
        was priceUsd) as Morpho's API gives it at the read (a day or a week stale: noted); a listed liquidation with no price is counted and said."""
        spec = api["liquidations"]
        metric, days = spec["metric"], int(spec.get("days", 7))
        end = pd.Timestamp(when).normalize()
        for k in range(days, 0, -1):
            d0 = end - pd.Timedelta(days=k)
            t0, t1 = int(d0.timestamp()), int(d0.timestamp()) + 86399
            bonus, n, unpriced = 0.0, 0, 0
            # R45k (Jake 2026-12-11): Morpho's API now refuses skip above 10,000 ("Input validation failed": skip must
            # not be greater than 10000), and a busy day holds more liquidations than that (15,441 on 2026-12-09). The
            # day is read in time slices: a slice whose countTotal is above the cap is split in two until each one can
            # be paged within it. Every second of the day is read once; nothing is sampled.
            slices, skip, s0, s1 = [(t0, t1)], 0, None, None
            try:
                while slices or s0 is not None:
                    if s0 is None:
                        s0, s1 = slices.pop(0)
                        skip = 0
                    page = self._query(api["endpoint"], spec["query"],
                                       {"skip": skip, "w": {"type_in": ["Liquidation"], "chainId_in": ids,
                                                            "timestamp_gte": s0, "timestamp_lte": s1}})
                    if (page or {}).get("errors"):
                        raise ValueError("GraphQL: " + "; ".join(str(e.get("message", e))[:160]
                                                                 for e in page["errors"][:3]))
                    node = (((page or {}).get("data") or {}).get("marketTransactions") or {})
                    total = (node.get("pageInfo") or {}).get("countTotal")
                    if skip == 0 and total is not None and int(total) > MORPHO_SKIP_CAP and s1 > s0:
                        mid = (s0 + s1) // 2
                        slices[:0] = [(s0, mid), (mid + 1, s1)]
                        s0 = None
                        continue
                    items = node.get("items") or []
                    for it in items:
                        m = it.get("market") or {}
                        if m.get("listed") is not True:
                            continue                  # the interest reference is listed markets: the same population
                        seized = (it.get("data") or {}).get("seizedAssets")
                        ca = m.get("collateralAsset") or {}
                        if seized is None or m.get("lltv") is None:
                            raise ValueError(f"liquidation in {str(m.get('marketId'))[:18]} carries no seizedAssets/lltv")
                        n += 1
                        usd = _collateral_usd(ca)
                        if usd is None:
                            unpriced += 1
                            continue
                        lltv = int(m["lltv"]) / 1e18
                        lif = min(1.15, 1.0 / (0.3 * lltv + 0.7))
                        tok = int(seized) / 10 ** int(ca.get("decimals") or 18)
                        bonus += tok * (1.0 - 1.0 / lif) * usd
                    skip += len(items)
                    if not items or (total is not None and skip >= int(total)):
                        s0 = None                     # this slice is read; the next one, if any
            except Exception as e:  # noqa: BLE001 — a failed reference must not kill the run
                out.fail(self.SOURCE, name, f"{metric} {d0.date()}: liquidation query failed: {e}", self.TIER)
                return
            out.add(point(name, metric, bonus, f"{self.SOURCE}:marketTransactions.Liquidation", self.TIER, d0),
                    self.SOURCE, name,
                    f"{metric} {d0.date()} = ${bonus:,.0f} from {n} listed-market liquidation(s) (seized x (1 - 1/LIF) "
                    f"x the collateral's price.usd now)" + (f"; {unpriced} with no collateral price left out"
                                                         if unpriced else ""), self.TIER)

    def _interest(self, api: dict, ids: list, name: str, when, out) -> None:
        """Borrower interest per day at the read: sum over LISTED markets of borrowAssetsUsd x the daily
        rate implied by borrowApy. Its own query — a failure here never touches supply_units."""
        spec = api["interest"]
        apy_f, bf, verify = spec["apy_field"], api["borrow_field"], api.get("verify_field")
        per_day, seen, skip, no_apy, unfiltered, priced = 0.0, 0, 0, [], 0, 0
        borrow_all, borrow_unrated = 0.0, 0.0
        try:
            while True:
                page = self._query(api["endpoint"], spec["query"],
                                   {"c": ids, "skip": skip, "first": int(api.get("page_size", 1000))})
                if (page or {}).get("errors"):
                    raise ValueError("GraphQL: " + "; ".join(str(e.get("message", e))[:160]
                                                             for e in page["errors"][:3]))
                node = (((page or {}).get("data") or {}).get("markets") or {})
                items = node.get("items") or []
                for it in items:
                    seen += 1
                    if verify and it.get(verify) is not True:
                        unfiltered += 1
                    st = it.get("state") or {}
                    bv, apy = st.get(bf), st.get(apy_f)
                    if not bv:
                        continue                      # nothing borrowed: no interest either way
                    borrow_all += float(bv)
                    if apy is None:
                        no_apy.append(str(it.get("marketId"))[:18])
                        borrow_unrated += float(bv)
                        continue
                    per_day += float(bv) * ((1.0 + float(apy)) ** (1.0 / 365.0) - 1.0)
                    priced += 1
                total = (node.get("pageInfo") or {}).get("countTotal")
                if not items or (total is not None and seen >= int(total)):
                    break
                skip += int(api.get("page_size", 1000))
        except Exception as e:  # noqa: BLE001 — a failed reference must not kill the run
            out.fail(self.SOURCE, name, f"{spec['metric']}: interest query failed: {e}", self.TIER)
            return
        if unfiltered:
            out.fail(self.SOURCE, name, f"{spec['metric']}: THE LISTED FILTER DID NOT APPLY ({unfiltered} of "
                                        f"{seen} market(s) not listed) — NOTHING STORED", self.TIER)
            return
        # UNRATED MARKETS (overnight 2026-10-06, A4: the reference stored nothing on Jake's run): a market with a
        # borrow and no borrowApy is LEFT OUT and said, as long as such markets hold at most 1% of the listed borrow
        # — the figure then reads low by at most that share. Beyond 1% nothing is stored.
        share = borrow_unrated / borrow_all if borrow_all else 0.0
        if no_apy and share > float(spec.get("max_unrated_share", 0.01)):
            out.fail(self.SOURCE, name, f"{spec['metric']}: {len(no_apy)} market(s) holding {share:.2%} of the listed "
                                        f"borrow carry {bf} but no {apy_f} ({', '.join(no_apy[:5])}) — NOTHING STORED "
                                        f"(above the 1% that may be left out)", self.TIER)
            return
        if priced == 0:
            out.fail(self.SOURCE, name, f"{spec['metric']}: no listed market carried a borrow — nothing to sum",
                     self.TIER)
            return
        out.add(point(name, spec["metric"], per_day, f"{self.SOURCE}:markets.{apy_f}", self.TIER, when),
                self.SOURCE, name,
                f"{spec['metric']} = ${per_day:,.0f}/day from {priced} listed market(s) with a borrow "
                f"(sum {bf} x ((1 + {apy_f})^(1/365) - 1)) — the credibility reference for DefiLlama's fees"
                + (f"; {len(no_apy)} market(s) with no {apy_f} left out ({share:.2%} of the borrow: the figure reads "
                   f"LOW by at most that)" if no_apy else ""),
                self.TIER)
