"""fetch/nest_history.py — Plume's vault deposits, day by day, from Plume's own vault API (R42c lane PH).

Jake 2026-12-04, approved: "Read Plume's own /v1/vaults/tvl-history into vault_deposits_usd, keyless, robots checked, so
the unit of demand has rows on and before 2026-10-13." archive_backfill.py --run runs it (plan mode prints what it owes).

THE SAME MEASURING POINT AS THE DAILY SNAPSHOT. The live read (sources.yaml, method json) stores
api.nest.credit/v1/vaults/stats data.totalTvl, the active vaults on every chain, as `scrape:api.nest.credit`.
/v1/vaults/tvl-history?startDate=<unix>&endDate=<unix> answers {"data": [{"vaultAddress", "history": [{"day": <unix
midnight UTC>, "tvl": <usd>}, ...]}, ...]} for the SAME active vaults; the sum over vaults of one day's tvl is that day's
total. The pass proves the vault set on every read: the history's sum for the current (live) day must equal stats'
totalTvl, read in the same pass, within config.PLUME_DEPOSITS_HISTORY["same_set_tolerance_pct"]; otherwise it writes
nothing. Each stored row carries the live source plus the registered `archive` marker (a past day read later; the same
measuring point, fetch.base._measuring_point).

NEVER A GUESS. Only complete UTC days before today are written; a day on which any vault's own history has a hole
inside its span, or a tvl that is not a number, is not written; a day outside the metric's declared bounds is not
written; a (date, project, metric) key that holds anything is never overwritten (fetch.archive._write_new), so the
snapshot rows stay as read. Nothing is ever 0 for missing.
"""
from __future__ import annotations

import math
import urllib.parse

import pandas as pd

import config

from .base import LONG_COLUMNS, point, today

DAY = 86400


def _cfg() -> dict:
    return config.PLUME_DEPOSITS_HISTORY


def _get(url: str, params: dict | None = None):
    import requests
    r = requests.get(url, params=params, headers={"User-Agent": _cfg()["user_agent"]}, timeout=(10, 60))
    r.raise_for_status()
    return r.json()


def robots_ok(url: str) -> tuple[bool, str]:
    """robots.txt read by the pipeline's RFC 9309 reader (fetch/scrape.py), asked for this pass's user agent. No
    environment switch skips it."""
    from .scrape import _robots_for
    parts = urllib.parse.urlparse(url)
    rp, how = _robots_for(f"{parts.scheme}://{parts.netloc}")
    if rp is None:
        return True, how
    try:
        return bool(rp.can_fetch(_cfg()["user_agent"], url)), how
    except Exception as e:  # noqa: BLE001
        return False, f"{how}; can_fetch raised {e} — not read"


def daily_totals(payload) -> tuple[dict, dict, int]:
    """({unix day: (sum, vaults)}, {unix day: why not}, vaults). A day is unknown when a vault whose history spans it
    has no number for it."""
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, list) or not data:
        raise ValueError(f"no `data` list in the payload (keys {sorted(payload)[:10] if isinstance(payload, dict) else type(payload).__name__})")
    tot: dict = {}
    n: dict = {}
    bad: dict = {}
    for v in data:
        hist = v.get("history") if isinstance(v, dict) else None
        addr = str(v.get("vaultAddress") if isinstance(v, dict) else "?")[:10]
        if not isinstance(hist, list):
            raise ValueError(f"vault {addr}: no `history` list")
        days = {}
        for x in hist:
            d = x.get("day") if isinstance(x, dict) else None
            if not isinstance(d, (int, float)) or int(d) % DAY:
                raise ValueError(f"vault {addr}: a day that is not a UTC midnight ({d!r})")
            t = x.get("tvl")
            ok = isinstance(t, (int, float)) and not isinstance(t, bool) and math.isfinite(t) and t >= 0
            days[int(d)] = float(t) if ok else None
        if not days:
            continue
        for d in range(min(days), max(days) + DAY, DAY):
            t = days.get(d)
            if t is None:
                bad[d] = f"vault {addr}… has {'no row' if d not in days else 'no number'} that day"
                continue
            tot[d] = tot.get(d, 0.0) + t
            n[d] = n.get(d, 0) + 1
    return {d: (tot[d], n[d]) for d in tot if d not in bad}, bad, len(data)


def _ranges(days: list[str]) -> str:
    if not days:
        return ""
    ds = sorted(pd.Timestamp(d) for d in days)
    out, a, b = [], ds[0], ds[0]
    for d in ds[1:]:
        if d - b == pd.Timedelta(days=1):
            b = d
            continue
        out.append(str(a.date()) if a == b else f"{a.date()}..{b.date()}")
        a = b = d
    out.append(str(a.date()) if a == b else f"{a.date()}..{b.date()}")
    return ", ".join(out[:6]) + (f", … ({len(out)} ranges)" if len(out) > 6 else "")


def deposits_backfill(store, project: dict, run: bool = True, get=None, end: pd.Timestamp | None = None) -> list[str]:
    """archive_backfill.py's Plume deposits pass: the lines to print. run=False is the PLAN (the store only, no
    network). run=True reads the history once, proves the vault set against stats, and writes the days the store
    does not hold."""
    from . import archive as ar
    cfg = _cfg()
    name, metric = project["name"], cfg["metric"]
    live_src = cfg["source"]
    src = config.mark_source(live_src, "archive")
    end = (end or today()).normalize()
    first = pd.Timestamp(cfg["from"])
    last = end - pd.Timedelta(days=1)
    stored = pd.read_sql_query("SELECT date, value, source FROM metrics WHERE project=? AND metric=? ORDER BY date",
                               store.conn, params=(name, metric))
    stored["date"] = pd.to_datetime(stored["date"]).dt.normalize()
    have = {str(d.date()) for d in stored["date"]}
    window = [str(d.date()) for d in pd.date_range(first, last)] if first <= last else []
    owed = [d for d in window if d not in have]
    label = f"Plume vault deposits {name}/{metric}"
    lines = [f"{label}: {len(window) - len(owed)} of {len(window)} day(s) stored in {first.date()}..{last.date()}; "
             f"{len(owed)} day(s) to read — Σ tvl of the active vaults per UTC day, {cfg['url']}"]
    if not run:
        return lines
    ok, how = robots_ok(cfg["url"])
    if not ok:
        return lines + [f"NOT READ {name}/{metric}: robots.txt disallows {cfg['url']} — {how}"]
    get = get or _get
    try:
        body = get(cfg["url"], {"startDate": int(first.timestamp()), "endDate": int(end.timestamp())})
        totals, bad, nv = daily_totals(body)
        stats = get(cfg["stats_url"])
        live = float(stats["data"]["totalTvl"])
    except Exception as e:  # noqa: BLE001
        return lines + [f"NOT READ {name}/{metric}: {str(e)[:240]} (nothing written; re-run to retry)"]
    # THE SAME VAULT SET AS THE SNAPSHOT: today's (live) history total against stats' totalTvl, read seconds apart
    e0 = int(end.timestamp())
    if e0 not in totals:
        return lines + [f"NOT WRITTEN {name}/{metric}: the history holds no total for {end.date()} to set against "
                        f"stats' totalTvl {live:,.2f} — the vault set is unproven (nothing written)"]
    h0, k0 = totals[e0]
    gap = abs(h0 - live) / live * 100 if live else float("inf")
    same = (f"same vault set: {end.date()} history Σ {h0:,.2f} over {k0} vault(s) vs stats totalTvl {live:,.2f} "
            f"({gap:.4f}% apart; tolerance {cfg['same_set_tolerance_pct']}%)")
    if not gap <= cfg["same_set_tolerance_pct"]:
        return lines + [f"NOT WRITTEN {name}/{metric}: {same} — not the snapshot's measuring point (nothing written)"]
    lines.append(f"{label}: {nv} vault(s); {same}")
    # the stored snapshot days the history also answers: reported (intraday read vs the day's close), never rewritten
    by_day = {str(pd.Timestamp(d, unit="s").date()): v for d, v in totals.items()}
    ov = [(str(r.date.date()), float(r.value), by_day[str(r.date.date())][0]) for r in stored.itertuples()
          if str(r.source) == live_src and str(r.date.date()) in by_day and r.date < end]
    for d, v, h in ov[-5:]:
        lines.append(f"{label}: overlap {d}: stored snapshot {v:,.2f} vs history {h:,.2f} ({(h - v) / v * 100:+.3f}%) "
                     f"— the stored row stays")
    rows, out_bounds, refused = [], [], []
    for d in owed:
        if d not in by_day:
            continue
        when = pd.Timestamp(d)
        val = by_day[d][0]
        lo, hi = config.sanity_bounds(name, metric, when)
        if (lo is not None and val < lo) or (hi is not None and val > hi):
            out_bounds.append(d)
            continue
        okn, why = ar.neighbours_agree(stored, when, src)
        why = why if not okn else ar.breaks_handover_order(name, metric, stored, when, src)
        if why:
            refused.append((d, why))
            continue
        # each day is checked against the rows stored BEFORE this pass (stricter than counting its own new rows)
        rows.append(point(name, metric, val, src, int(cfg.get("tier", 3)), when)[LONG_COLUMNS])
    n = ar._write_new(store, pd.concat(rows, ignore_index=True)) if rows else 0
    got = [str(pd.Timestamp(r["date"].iloc[0]).date()) for r in rows]
    lines.append(f"{label}: {n} row(s) written over {len(got)} day(s)" + (f" ({_ranges(got)})" if got else "")
                 + f" — source {src}")
    unanswered = [d for d in owed if d not in by_day]
    holes = sorted({str(pd.Timestamp(d, unit="s").date()) for d in bad} & set(owed))
    if holes:
        lines.append(f"NOT WRITTEN {name}/{metric}: {len(holes)} day(s) ({_ranges(holes)}) — a vault's own history "
                     f"has no number that day (never 0, never carried)")
    rest = sorted(set(unanswered) - set(holes))
    if rest:
        lines.append(f"NOT WRITTEN {name}/{metric}: {len(rest)} day(s) ({_ranges(rest)}) — the history does not "
                     f"answer them")
    if out_bounds:
        lo, hi = config.sanity_bounds(name, metric, pd.Timestamp(out_bounds[-1]))
        lines.append(f"NOT WRITTEN {name}/{metric}: {len(out_bounds)} day(s) ({_ranges(out_bounds)}) — outside the "
                     f"declared bound [{lo}, {hi}]")
    for d, why in refused[:5]:
        lines.append(f"REFUSED {name}/{metric} {d}: {why}")
    if len(refused) > 5:
        lines.append(f"REFUSED {name}/{metric}: {len(refused) - 5} more day(s)")
    return lines


# =====================================================================================================================
# R45f lane PLUME (Jake 2026-12-10, item 2): THE FEES THE VAULTS CHARGE, per UTC day — vault_charged_fees_usd.
# Plume's own vault API, GET /v1/vaults/fees (keyless, robots checked), answers {"data": [{"slug", "managementFee",
# "performanceFee", "redemptionFee", "instantRedemptionFee", "depositFee", "feesClaimed"}]}, each a list of {"date":
# "YYYY-MM-DD", "value": <usd>}: the vault's accruals per UTC day from its first. The series is the sum over every vault
# and the five CHARGE types of a day's rows. feesClaimed is a payout of what accrued and is never added. One read
# answers the whole history, so the daily tier re-reads it all (config.FULL_HISTORY_SERIES) and the store follows the
# source. NEVER A GUESS: a row that is not a number, or one vault-day above config.PLUME_VAULT_FEES["row_max_usd"],
# makes its day unknown (not written). A day before config.PLUME_VAULT_FEES["from"] is not written. Inside the span a
# day with no row is a MEASURED 0: the API is the accountants' accrual log (an accountant accrues only at a rate update,
# and every update day that accrued holds a row, checked on chain in docs/r45f_lane_plume.md), and a redemption fee is
# a row on the day it is charged.
# =====================================================================================================================
FEE_TYPES = ("managementFee", "performanceFee", "redemptionFee", "instantRedemptionFee", "depositFee")


def _fees_cfg() -> dict:
    return config.PLUME_VAULT_FEES


def fee_days(payload, first: pd.Timestamp, last: pd.Timestamp, row_max: float,
             keep=None) -> tuple[dict, dict, int]:
    """({"YYYY-MM-DD": total}, {"YYYY-MM-DD": why not}, vaults) for every UTC day first..last. A day is unknown when
    any vault's row of it is not a number or is above row_max. With `keep` (R45i), only the vaults whose slug it
    accepts are summed, and only their rows can make a day unknown."""
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, list) or not data:
        raise ValueError("no `data` list in the payload")
    tot: dict = {}
    bad: dict = {}
    for v in data:
        if not isinstance(v, dict):
            raise ValueError(f"a vault entry that is not an object ({type(v).__name__})")
        slug = str(v.get("slug") or "?")
        if keep is not None and not keep(slug):
            continue
        for kind in FEE_TYPES:
            rows = v.get(kind)
            if rows is None:
                continue
            if not isinstance(rows, list):
                raise ValueError(f"vault {slug}: `{kind}` is not a list")
            for x in rows:
                d = str((x or {}).get("date") or "")[:10]
                try:
                    d = str(pd.Timestamp(d).date())
                except (ValueError, TypeError):
                    raise ValueError(f"vault {slug}: a {kind} row with no date ({x!r})") from None
                val = (x or {}).get("value")
                ok = isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val) and val >= 0
                if not ok:
                    bad[d] = f"{slug} {kind} is not a number ({val!r})"
                    continue
                if val > row_max:
                    bad[d] = f"{slug} {kind} {val:,.2f} is above the declared bound {row_max:,.0f} for one vault-day"
                    continue
                tot[d] = tot.get(d, 0.0) + float(val)
    days = [str(d.date()) for d in pd.date_range(first, last)] if first <= last else []
    return {d: tot.get(d, 0.0) for d in days if d not in bad}, {d: bad[d] for d in days if d in bad}, len(data)


def payout_classes() -> dict:
    """R45i: {vault slug: class} from config.PLUME_PAYOUT_TRACE ("plume": the payout wallet is Plume's or Nest's;
    "untraced": nothing ties it to anyone yet). A vault the trace does not list is not in this dict."""
    out = {}
    for _addr, t in (getattr(config, "PLUME_PAYOUT_TRACE", {}) or {}).items():
        for slug in t.get("vaults") or ():
            out[str(slug)] = str(t.get("class") or "")
    return out


def payout_flags(payload) -> list[tuple]:
    """R45i (Jake 2026-12-10: "re-check them when they're first paid"): [(slug, date, value, why)] for every vault whose
    fees are left out of revenue and that has now recorded a fee claim, and for every vault the trace does not list.
    Each is a Review Queue item: the vault's payout wallet is traced by hand, then the trace is updated."""
    cls = payout_classes()
    out = []
    for v in (payload.get("data") if isinstance(payload, dict) else None) or ():
        if not isinstance(v, dict):
            continue
        slug = str(v.get("slug") or "?")
        if slug not in cls:
            out.append((slug, None, None, "a vault the payout trace does not list: its fees are left out of revenue "
                                          "until its payout wallet is traced (config.PLUME_PAYOUT_TRACE)"))
            continue
        if cls[slug] == "plume":
            continue
        claims = [x for x in (v.get("feesClaimed") or ()) if isinstance(x, dict)]
        if claims:
            first = min(claims, key=lambda x: str(x.get("date") or ""))
            out.append((slug, str(first.get("date") or "")[:10] or None, first.get("value"),
                        f"FIRST FEE CLAIM of a vault whose payout wallet is not yet traced ({len(claims)} claim(s)): "
                        f"trace where the claim was paid, then update config.PLUME_PAYOUT_TRACE. Until then its fees "
                        f"stay out of Plume's revenue"))
    return out


def vault_fee_rows(get=None, end: pd.Timestamp | None = None, flags: list | None = None) -> tuple[pd.DataFrame, list[str]]:
    """(the rows to store, the lines to print): one GET of /v1/vaults/fees, every complete UTC day from
    PLUME_VAULT_FEES["from"] to the day before `end` (default today). R45i: where PLUME_VAULT_FEES names a
    "traced_metric", the same days are also stored summed over the vaults whose payout wallet is traced to Plume or Nest
    (the revenue leg), and `flags`, when given, receives payout_flags of the same answer."""
    from .base import tidy
    cfg = _fees_cfg()
    name, metric = cfg["project"], cfg["metric"]
    ok, how = robots_ok(cfg["url"])
    if not ok:
        return (pd.DataFrame(columns=LONG_COLUMNS),
                [f"NOT READ {name}/{metric}: robots.txt disallows {cfg['url']} — {how}"])
    end = (end or today()).normalize()
    first, last = pd.Timestamp(cfg["from"]), end - pd.Timedelta(days=1)
    body = (get or _get)(cfg["url"])
    vals, bad, nv = fee_days(body, first, last, float(cfg["row_max_usd"]))
    rows = tidy(sorted(vals.items()), name, metric, cfg["source"], int(cfg["tier"]))
    lines = [f"Plume vault fees {name}/{metric}: {nv} vault(s); {len(vals)} day(s) {first.date()}..{last.date()}, "
             f"sum {sum(vals.values()):,.2f}: the five charge types per UTC day, {cfg['url']}"]
    for d, why in sorted(bad.items()):
        lines.append(f"NOT WRITTEN {name}/{metric} {d}: {why} (never 0, never carried)")
    lo = str((last - pd.Timedelta(days=90)).date())
    q = [v for d, v in vals.items() if d > lo]
    lines.append(f"Plume vault fees {name}/{metric}: the 90 days to {last.date()}: sum {sum(q):,.2f} over {len(q)} "
                 f"day(s)")
    tm = cfg.get("traced_metric")
    if tm:
        cls = payout_classes()
        tv, tbad, _n = fee_days(body, first, last, float(cfg["row_max_usd"]), keep=lambda s: cls.get(s) == "plume")
        rows = pd.concat([rows, tidy(sorted(tv.items()), name, tm, cfg["traced_source"], int(cfg["tier"]))],
                         ignore_index=True)
        tq = [v for d, v in tv.items() if d > lo]
        lines.append(f"Plume vault fees {name}/{tm}: the vaults whose payout wallet is Plume's or Nest's; the 90 days "
                     f"to {last.date()}: sum {sum(tq):,.2f} over {len(tq)} day(s); left out (payout not traced): "
                     f"{sum(q) - sum(tq):,.2f}")
        for d, why in sorted(tbad.items()):
            lines.append(f"NOT WRITTEN {name}/{tm} {d}: {why} (never 0, never carried)")
        fl = payout_flags(body)
        for slug, d, v, why in fl:
            lines.append(f"REVIEW {name}/{tm} {slug}" + (f" {d}" if d else "") + f": {why}")
        if flags is not None:
            flags.extend(fl)
    return rows, lines


def fees_backfill(store, project: dict, run: bool = True, get=None, end: pd.Timestamp | None = None) -> list[str]:
    """archive_backfill.py's Plume vault-fees pass: the lines to print. run=False is the PLAN (the store only). run=True
    reads the history once and writes every complete day, following the source, as the daily tier does."""
    cfg = _fees_cfg()
    name, metric = project["name"], cfg["metric"]
    held = store.conn.execute("SELECT COUNT(*), MIN(date), MAX(date) FROM metrics WHERE project=? AND metric=?",
                              (name, metric)).fetchone()
    lines = [f"Plume vault fees {name}/{metric}: {held[0]} day(s) stored ({held[1]}..{held[2]})"]
    if not run:
        return lines
    try:
        rows, more = vault_fee_rows(get, end)
    except Exception as e:  # noqa: BLE001
        return lines + [f"NOT READ {name}/{metric}: {str(e)[:240]} (nothing written; re-run to retry)"]
    lines += more
    n = store.upsert(rows) if not rows.empty else 0
    return lines + [f"Plume vault fees {name}/{metric}: {n} row(s) written, source {cfg['source']}"]


class NestVaultFees:
    """The daily tier (fetch.TIER_ORDER `nest_fees`): the whole history every run, so a restated day is followed."""
    SOURCE = "nest_fees"

    def __init__(self, get=None, **_ignored):
        self.get = get

    def run(self, projects: list[dict], window_days, out):
        cfg = _fees_cfg()
        name, metric, tier = cfg["project"], cfg["metric"], int(cfg["tier"])
        if name not in {p["name"] for p in projects}:
            return
        flags: list = []
        try:
            rows, lines = vault_fee_rows(self.get, flags=flags)
        except Exception as e:  # noqa: BLE001 — a failed source must not kill the run
            out.fail(self.SOURCE, name, f"{metric}: {type(e).__name__}: {str(e)[:240]} — NOTHING STORED", tier)
            out.gap(name, metric, reason=f"api.nest.credit /v1/vaults/fees read failed: {str(e)[:200]}",
                    tiers_attempted=str(tier), suggestion="Re-run; one GET answers the whole history.")
            return
        if rows.empty:
            out.fail(self.SOURCE, name, "; ".join(lines)[:400], tier)
            return
        out.add(rows, self.SOURCE, name, "; ".join(lines)[:600], tier)
        # R45i: an untraced vault's first fee claim (or a vault the trace does not list) goes to the Review Queue
        for slug, d, v, why in flags:
            out.review_item(name, cfg.get("traced_metric") or metric, "plume_payout_untraced_claim", "review",
                            value=v, date=d, source=cfg["url"], tier=tier, basis=f"vault {slug}: {why}")
