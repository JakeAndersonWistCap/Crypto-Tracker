#!/usr/bin/env python3
"""near_p2p_history.py - NEAR's P2P settlement history BEFORE the stored year, one calendar month a run-month (R18).

    python near_p2p_history.py plan     [--chunks-per-month 1]   the plan table from the state and config. No network.
    python near_p2p_history.py dry-run                           the NEXT chunk's BigQuery dry run: bytes only, free
    python near_p2p_history.py run                               the NEXT chunk - only under this month's dated approval;
                                                                 R38: with `chunks: "fit"` in it, the next older chunks
                                                                 one after another while each fits the month's room
    python near_p2p_history.py plan --fit [--used-gb 119.4]      R38: newest first back to the floor, as many chunks a
                                                                 month as fit after the daily reads and the reserves
    python near_p2p_history.py gaps [--db metrics.db] [--dry-run]  R23, READ-ONLY: the missing P2P days since 2025-12-29,
                                                                 what they cost, the dry-run commands, settlement ranges
    python near_p2p_history.py probe --days 2026-02-14..2026-02-18  R30, DRY RUNS ONLY (free): per day, plus one control
                                                                 day each side, the bytes the native-NEAR leg and the
                                                                 whole P2P query would scan, and a hole-or-quirk verdict
    python near_p2p_history.py probe --sample DAY --control DAY [--yes] [--no-detail]  R31/R32: ONE billed read a day of
                                                                 the native rows by deposit format (yocto / display),
                                                                 old vs new totals, plus a whole-row dump (its own read)
    python near_p2p_history.py probe --scan DAY,DAY,... [--yes]   R32: ONE billed read a day, yocto vs display sums
    python near_p2p_history.py ledger                            R41, READ-ONLY: the ONE shared BigQuery ledger (NEAR +
                                                                 Ethereum + every other reader of near-bq.json) by month,
                                                                 with the dated corrections; writes nothing
    python near_p2p_history.py coverage [--db metrics.db]        R41, READ-ONLY: p2p_transfer_volume_usd, dex_volume_usd,
                                                                 price_usd and the settlement days (both legs) - first,
                                                                 last, count, holes - and the forms-on dates
    python near_p2p_history.py restate --from 2026-02-06 --to 2026-02-28 [--yes]  R33: ONE guarded billed read a day
                                                                 of the whole P2P query; with --yes the state and the
                                                                 store (a hole stored, a changed day RESTATED, declared
                                                                 on its source); without, dry runs only (FITS or not)

JAKE, 2026-11-24: "the archetype key and rank must not wait until late 2027 ... a backfill that runs in monthly chunks
from 2026-12-01 within the 900 GB budget (stage 2 never automatic)". A1's key is the 1-year change of the trailing-365-day
settlement volume per circulating token: the daily series must be hole-free for 730 days, so held from r0 it forms on
r0 + 729. The daily run stops at the trailing 365 days; each month of history read here moves r0 back a month.

NEVER AUTOMATIC. `run` is the only thing that bills, and it starts only when ALL hold: it was typed by name; today is
in or after 2026-12; config.NEAR_P2P_HISTORY_APPROVAL is approved True with approved_by, an approved_on date in THIS
calendar month (an approval covers its own month only, as R14 decided for stage 2) and max_gb; the chunk's estimate is
within max_gb; this month has not already taken the chunk(s) the approval covers; the daily run's own 365-day window has
no day left to read; the store holds NEAR's price and the DEX leg on every day of the chunk (else the chunk would bill
and form no settlement day). A refusal makes NO BigQuery call and says what to approve and how many GB it will scan.
Then the adapter (fetch/near_bigquery.NearBigQuery.history_chunk) dry-runs it and applies the standing rules: the
400 GB per-query cap, the month's 900 GB budget, the top-up reserve, maximum_bytes_billed - and max_gb.

RESUMABLE, NO DAY TWICE, NO PARTIAL DAY. The state is the days held (<logcache>/near-bq.json): the next chunk is always
the days just before the hole-free run that ends at the newest held day, back to the first of that calendar month
(a stub under 7 days is taken with the month before; never before the floor 2024-12-10, where the DEX leg starts). A
chunk naming a held day is refused; a chunk is kept only whole - every day with its native-NEAR row - or not at all.
Nothing here writes metrics.db (except `restate --yes`, R33): the next `python token_metrics.py --project Near` values and stores the days.
"""
from __future__ import annotations

import argparse
import calendar
import datetime as dt
import math
import re
import sqlite3
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parent


# ----- dates ----------------------------------------------------------------------------------------------------------
def _day(x) -> dt.date | None:
    if isinstance(x, dt.datetime):
        return x.date()
    if isinstance(x, dt.date):
        return x
    try:
        return dt.date.fromisoformat(str(x)[:10]) if x is not None and len(str(x)) >= 10 else None
    except ValueError:
        return None


def _month_start(d: dt.date) -> dt.date:
    return d.replace(day=1)


def _next_month(d: dt.date) -> dt.date:
    return (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)


def _days(d0: dt.date, d1: dt.date) -> list:
    return [d0 + dt.timedelta(days=i) for i in range((d1 - d0).days + 1)]


# ----- the planner (pure: no network, no state) -----------------------------------------------------------------------
def run_start(held) -> dt.date | None:
    """r0: the first day of the hole-free run of held days that ends at the newest held day. None when nothing is held."""
    days = sorted({_day(d) for d in held} - {None})
    if not days:
        return None
    r0 = days[-1]
    for prev in reversed(days[:-1]):
        if (r0 - prev).days != 1:
            break
        r0 = prev
    return r0


def key_forms_on(held, key_days: int = 729) -> dt.date | None:
    """The day A1's key first forms from a daily series held as `held`: r0 + 729 (the 365-day sum needs r0..r0+364, its
    1-year change the sum of a year earlier) - the same arithmetic as reader._settlement_forms_on."""
    r0 = run_start(held)
    return None if r0 is None else r0 + dt.timedelta(days=int(key_days))


def window_holes(held, today, window_days: int = 365) -> list:
    """Days the DAILY RUN still owes inside its own trailing window: [yesterday - 364, the newest held day] not held.
    Its backfill is automatic and comes first; history never takes a day the daily run would."""
    have = {_day(d) for d in held} - {None}
    now = _day(today)
    if not have or now is None:
        return []
    lo = now - dt.timedelta(days=int(window_days))
    return [d for d in _days(lo, max(have)) if d not in have] if lo <= max(have) else []


def chunk_before(r0: dt.date, floor: dt.date, min_days: int = 7, not_before: dt.date | None = None):
    """(d0, d1) the chunk that ends the day before r0: back to the first of that calendar month; a stub of fewer than
    `min_days` days is taken with the month before it; never before `floor`, never onto `not_before` or earlier (a day
    already held). None when r0 is at or before the floor - the history is complete."""
    end = r0 - dt.timedelta(days=1)
    if end < floor:
        return None
    start = _month_start(end)
    if (end - start).days + 1 < int(min_days):
        start = _month_start(start - dt.timedelta(days=1))
    start = max(start, floor)
    if not_before is not None:
        start = max(start, not_before + dt.timedelta(days=1))
    return (start, end) if start <= end else None


def next_chunk(held, floor, min_days: int = 7):
    """The next chunk from the days held: the days just before the stored run, never one already held."""
    r0 = run_start(held)
    if r0 is None:
        return None
    older = [d for d in ({_day(x) for x in held} - {None}) if d < r0]
    return chunk_before(r0, _day(floor), min_days, max(older) if older else None)


def est_gb(d0: dt.date, d1: dt.date, gb_per_day: float) -> float:
    return ((d1 - d0).days + 1) * float(gb_per_day)


def reserve_gb(today: dt.date, topup_gb_per_day: float, margin: float) -> float:
    """The month's top-up reserve as fetch/near_bigquery._reserve computes it: days left after today x GB a day x margin."""
    last = calendar.monthrange(today.year, today.month)[1]
    return (last - today.day) * float(topup_gb_per_day) * float(margin)


def daily_reads_gb_per_day(cfg: dict) -> float:
    """R38: what the daily run reads on the same ledger besides NEAR's P2P top-up (which _reserve already holds), GB a
    day: Ethereum's weekly P2P read spread over its week, plus NEAR's small daily reads. 0 when not declared."""
    d = cfg.get("daily_reads") or {}
    every = float(d.get("eth_every_days") or 7)
    return float(d.get("eth_weekly_gb") or 0.0) / every + float(d.get("near_small_gb_per_day") or 0.0)


def daily_reads_reserve_gb(today, cfg: dict, margin: float) -> float:
    """R38: the room a history chunk leaves for the rest of the month's OTHER daily reads (beside NEAR's top-up
    reserve): days left after today x daily_reads_gb_per_day x the margin — the same shape as the top-up reserve."""
    d = _day(today)
    last = calendar.monthrange(d.year, d.month)[1]
    return (last - d.day) * daily_reads_gb_per_day(cfg) * float(margin)


def next_history_chunk(held, today, floor, min_days: int = 7, window_days: int = 365):
    """R38: (chunk, after_window) — the chunk the history command takes next. While the daily run still owes days
    inside its own trailing window (window_holes), those days are the DAILY run's, never history's: the history chunk
    is then the one before the window's first day, and after_window is True (`run` still waits for the daily run).
    Otherwise it is next_chunk(held)."""
    if window_holes(held, today, window_days):
        lo = _day(today) - dt.timedelta(days=int(window_days))
        older = [d for d in ({_day(x) for x in held} - {None}) if d < lo]
        return chunk_before(lo, _day(floor), min_days, max(older) if older else None), True
    return next_chunk(held, floor, min_days), False


def refusal(explicit_command: bool, today, approval: dict, chunk, gb: float, done_this_month: int,
            cfg: dict) -> str | None:
    """None when the chunk may start, else why not (one line, with what to approve and the GB). `explicit_command` is
    True only for `python near_p2p_history.py run`; `gb` is the chunk's estimate (or its dry run); `done_this_month`
    the chunks this calendar month has already taken."""
    cmd = cfg["command"]
    now = _day(today)
    if chunk is None:
        return "nothing to read: the history is held back to the floor " + str(cfg["floor"])
    d0, d1 = chunk
    what = f"{d0}..{d1} ({(d1 - d0).days + 1} days, about {gb:,.1f} GB)"
    ask = (f"to approve: in config.NEAR_P2P_HISTORY_APPROVAL set approved True, approved_by, approved_on (a date in "
           f"{now:%Y-%m}) and max_gb (at least {int(gb) + 1}), then `{cmd}`") if now else ""
    if not explicit_command:
        return f"the chunk {what} starts only from its own command `{cmd}` — never from a scheduled or daily run"
    if now is None:
        return "today's date is not known"
    if f"{now:%Y-%m}" < str(cfg["first_run_month"]):
        return f"the first chunk runs in {cfg['first_run_month']}; today is {now} — the chunk {what} waits"
    a = approval or {}
    if a.get("approved") is not True:
        return f"NOT APPROVED — the chunk {what} waits for Jake's dated approval; {ask}"
    on = _day(a.get("approved_on"))
    if not str(a.get("approved_by") or "").strip() or on is None:
        return f"the approval is not complete (approved_by and approved_on, a YYYY-MM-DD date) — the chunk {what}; {ask}"
    if on > now:
        return f"the approval is dated {on}, after today ({now})"
    # R21b (Jake 2026-11-25): an approval may be given ahead for ONE named month (`for_month`, 'YYYY-MM', not before
    # the month it is dated in); without it, the approval covers the month it is dated in
    month = str(a.get("for_month") or f"{on:%Y-%m}")
    if month < f"{on:%Y-%m}":
        return f"the approval is dated {on} but names {month}, a month before it — not an approval for {now:%Y-%m}"
    if month != f"{now:%Y-%m}":
        return (f"the approval (dated {on}) covers {month} only, and today is {now} — the chunk {what} needs a "
                f"new dated approval; {ask}")
    cap = a.get("max_gb")
    if not isinstance(cap, (int, float)) or isinstance(cap, bool) or cap <= 0:
        return f"the approval carries no max_gb — the chunk {what} is not run without a byte condition; {ask}"
    if gb > float(cap):
        return (f"the chunk {what} is over the {float(cap):,.1f} GB the approval allows (max_gb) — a new decision "
                f"for Jake; {ask}")
    allowed = a.get("chunks", cfg.get("chunks_per_month", 1))
    if allowed == "fit":
        # R38: the approval covers as many chunks as fit this month: each one's own dry run is held to the month's room
        # (budget - used - NEAR's top-up reserve - the other daily reads' reserve) and to max_gb by the adapter
        return None
    if allowed is None:
        # R20 (Jake 2026-11-24): an approval that names no count covers the COMBINED SCHEDULE's count for its month
        # (config.BIGQUERY_SCHEDULE: 1, 2, 2, 3 ...); a month outside the schedule keeps chunks_per_month
        allowed = scheduled_chunks(f"{now:%Y-%m}", cfg)
    allowed = int(allowed) if isinstance(allowed, int) and not isinstance(allowed, bool) and allowed > 0 else 1
    if int(done_this_month) >= allowed:
        return (f"{now:%Y-%m} has already taken {int(done_this_month)} chunk(s) and its approval covers {allowed} — the "
                f"chunk {what} waits for next month's approval (or `chunks` raised by Jake)")
    return None


def scheduled_chunks(month: str, cfg: dict) -> int:
    """R20: the NEAR history chunks the combined schedule gives the run month 'YYYY-MM' (config.BIGQUERY_SCHEDULE),
    else cfg's chunks_per_month."""
    import config                                              # noqa: PLC0415
    n = (getattr(config, "BIGQUERY_SCHEDULE", {}).get("months") or {}).get(month, {}).get("near_chunks")
    return int(n) if isinstance(n, int) and n > 0 else int(cfg.get("chunks_per_month", 1))


def combined_plan(r0, cfg: dict, margin: float = 1.2, max_query_gb: float = 400.0) -> dict:
    """R20 (Jake 2026-11-24): THE COMBINED SCHEDULE of docs/r19_bigquery_plan.md as plan() computes it — the budget
    config.BIGQUERY_SCHEDULE declares (1,000 GB), each month's NEAR chunk count from the schedule, and Ethereum's
    scheduled history GB taken out of the month's room beside what the ledger already carries (cfg.other_gb)."""
    import config                                              # noqa: PLC0415
    sched = config.BIGQUERY_SCHEDULE
    other = dict(cfg.get("other_gb") or {})
    for m, row in sched["months"].items():
        other[m] = float(other.get(m, 0.0)) + float(row.get("eth_gb") or 0.0)
    by_month = {m: int(row["near_chunks"]) for m, row in sched["months"].items()}
    return plan(r0, {**cfg, "other_gb": other, "chunks_by_month": by_month}, float(sched["budget_gb"]), margin,
                max_query_gb)


def plan(r0, cfg: dict, budget_gb: float = 900.0, margin: float = 1.2, max_query_gb: float = 400.0,
         chunks_per_month: int | None = None, months_cap: int = 60, to_floor: bool = False) -> dict:
    """The schedule from a stored run that starts at r0: one row a run-month from cfg.first_run_month, the run on the 1st.
    A month takes up to `chunks_per_month` chunks while each fits what the month has left: budget - the top-up reserve -
    cfg.other_gb (what else the ledger is known to carry: every month, and named months) - the chunks already taken, and the per-query cap. It
    stops once the key has formed (R38: `to_floor` keeps going to the floor). Returns {"rows", "formed_on", "without", "total_gb"}; a row is {"run_month", "run_on",
    "chunks": [(d0, d1, days, gb)], "gb", "room_gb", "left_gb", "r0", "key_on"}."""
    r0 = _day(r0)
    floor, kd = _day(cfg["floor"]), int(cfg["key_days"])
    per = int(cfg["chunks_per_month"] if chunks_per_month is None else chunks_per_month)
    R = dt.date.fromisoformat(str(cfg["first_run_month"]) + "-01")
    without = r0 + dt.timedelta(days=kd)
    formed, rows = without, []
    for _ in range(int(months_cap)):
        if not to_floor and r0 + dt.timedelta(days=kd) <= R - dt.timedelta(days=1):
            break                                              # formed on the data the run of R already holds
        other = cfg.get("other_gb") or {}
        room = (float(budget_gb) - reserve_gb(R, cfg["topup_gb_per_day"], margin) - float(other.get("every_month", 0))
                - float(other.get(f"{R:%Y-%m}", 0)))
        took, spent = [], 0.0
        # R20: a month's count from the combined schedule (cfg.chunks_by_month) unless the caller fixed one
        per_m = per if chunks_per_month is not None else int((cfg.get("chunks_by_month") or {}).get(f"{R:%Y-%m}", per))
        while len(took) < per_m and (to_floor or r0 + dt.timedelta(days=kd) > R - dt.timedelta(days=1)):
            c = chunk_before(r0, floor, int(cfg["min_chunk_days"]))
            if c is None:
                break
            gb = est_gb(c[0], c[1], cfg["est_gb_per_day"])
            if gb > room - spent or gb > float(max_query_gb):
                break
            took.append((c[0], c[1], (c[1] - c[0]).days + 1, gb))
            spent += gb
            r0 = c[0]
        key_on = max(r0 + dt.timedelta(days=kd), R - dt.timedelta(days=1))
        formed = min(formed, key_on)
        rows.append({"run_month": f"{R:%Y-%m}", "run_on": R, "chunks": took, "gb": spent, "room_gb": room,
                     "left_gb": room - spent, "r0": r0, "key_on": key_on})
        if not took and chunk_before(r0, floor, int(cfg["min_chunk_days"])) is None:
            break                                              # the floor is reached: nothing more can be read
        R = _next_month(R)
    while rows and not rows[-1]["chunks"]:
        rows.pop()                                             # trailing months that read nothing
    return {"rows": rows, "formed_on": formed, "without": without, "total_gb": sum(r["gb"] for r in rows)}


def fit_plan(r0, cfg: dict, budget_gb: float, margin: float = 1.2, max_query_gb: float = 400.0,
             first_month: str | None = None, used_gb: float = 0.0, window_owed_gb: float = 0.0) -> dict:
    """R38: NEAR's history newest first back to the floor, AS MANY whole chunks a month as fit. A month's room =
    budget - NEAR's top-up reserve (days left after the 1st x topup_gb_per_day x margin) - the other daily reads
    (days left x daily_reads_gb_per_day x margin) - in the first month, what the ledger has already used and what the
    daily run still owes inside its own window. Ethereum's HISTORY pieces are not in it (they are their own command,
    run by hand; a month that runs them has that much less room — the ledger decides at run time)."""
    first = str(first_month or cfg["first_run_month"])
    R, other = dt.date.fromisoformat(first + "-01"), {}
    for _ in range(60):                                          # each month's own length
        other[f"{R:%Y-%m}"] = daily_reads_reserve_gb(R, cfg, margin)
        R = _next_month(R)
    other[first] += float(used_gb) + float(window_owed_gb)
    return plan(r0, {**cfg, "first_run_month": first, "other_gb": other, "chunks_by_month": {}}, budget_gb, margin,
                max_query_gb, chunks_per_month=99, to_floor=True)


def plan_lines(p: dict) -> list:
    out = ["  run month   history fetched                 days     GB   month's room   left   stored run from   key forms"]
    for r in p["rows"]:
        span = ", ".join(f"{a}..{b}" for a, b, _n, _g in r["chunks"]) or "-"
        out.append(f"  {r['run_month']}     {span:<30} {sum(c[2] for c in r['chunks']):>4} {r['gb']:>7,.1f} "
                   f"{r['room_gb']:>10,.1f} {r['left_gb']:>8,.1f}   {r['r0']}        {r['key_on']}")
    out.append(f"  TOTAL {p['total_gb']:,.1f} GB over {sum(len(r['chunks']) for r in p['rows'])} chunk(s); the key forms "
               f"on {p['formed_on']} (without the backfill: {p['without']})")
    return out


# ----- the state and the store (read-only) ----------------------------------------------------------------------------
def _near():
    import config
    from fetch.near_bigquery import NearBigQuery
    p = config.PROJECT_BY_NAME["Near"]
    return config, NearBigQuery(), p, p["near_bigquery"]


def done_in_month(st: dict, today) -> int:
    m = f"{_day(today):%Y-%m}"
    # R22: a chunk the one-shot billed history read (bigquery_backfill.py) is not one of the month's approved chunks
    return sum(1 for r in ((st.get("history") or {}).get("runs") or []) if r.get("month") == m and not r.get("oneshot"))


def store_gaps(db: Path, d0: dt.date, d1: dt.date, metrics=("price_usd", "dex_volume_usd"), project: str = "Near") -> dict:
    """{metric: [days of the chunk the store holds no value on]} - read-only. A P2P day is valued at the store's
    same-day NEAR price and a settlement day forms only with the DEX leg, so a chunk over days without them would bill
    and form nothing."""
    want = _days(d0, d1)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        out = {}
        for m in metrics:
            have = {r[0] for r in con.execute(
                "SELECT substr(date,1,10) FROM metrics WHERE project=? AND metric=? AND value IS NOT NULL "
                "AND substr(date,1,10) BETWEEN ? AND ?", (project, m, str(d0), str(d1)))}
            miss = [d for d in want if str(d) not in have]
            if miss:
                out[m] = miss
        return out
    finally:
        con.close()


def _today() -> dt.date:
    return dt.datetime.now(dt.timezone.utc).date()


def _status(cfg: dict, st: dict, today: dt.date) -> tuple:
    held = list((st.get("days") or {}))
    c = next_chunk(held, cfg["floor"], int(cfg["min_chunk_days"]))
    gb = est_gb(c[0], c[1], cfg["est_gb_per_day"]) if c else 0.0
    return held, c, gb


# ----- commands -------------------------------------------------------------------------------------------------------
def _ledger_gb(st: dict, today: dt.date) -> float:
    return int((st.get("ledger") or {}).get(f"{today:%Y-%m}", 0)) / 1e9


def _history_room(nb, spec: dict, st: dict, cfg: dict, today: dt.date) -> tuple:
    """R38: (room_gb or None, reserve_gb, other_gb, how) — what a history chunk may take this month by the ledger in the
    state: budget - used - NEAR's top-up reserve (the adapter's own _reserve) - the other daily reads' reserve.
    room None when the top-up reserve is not known yet (the adapter then holds every backfill)."""
    nb._sync_ledger(st)                                # R41: the shared ledger, every writer's bytes
    reserve, how = nb._reserve(spec, st)
    other = daily_reads_reserve_gb(today, cfg, float(spec["topup_reserve_margin"]))
    if reserve is None:
        return None, None, other, how
    room = int(spec["monthly_budget_bytes"]) / 1e9 - _ledger_gb(st, today) - reserve / 1e9 - other
    return room, reserve / 1e9, other, how


def cmd_plan(per: int | None, fit: bool = False, used_gb: float | None = None) -> int:
    config, nb, _p, spec = _near()
    cfg = config.NEAR_P2P_HISTORY
    st = nb._load()
    today = _today()
    held, c, gb = _status(cfg, st, today)
    r0 = run_start(held)
    print("NEAR P2P HISTORY — the plan (no network, nothing billed)")
    if r0 is None:
        r0 = dt.date(2025, 12, 1)
        print(f"  no P2P day is held in the state here: planned from {r0}, where the daily run of 2026-12-01 leaves it")
    else:
        print(f"  held: {len(held)} day(s); the hole-free run starts {r0}; the key forms on {key_forms_on(held)} as it stands")
    budget = int(spec["monthly_budget_bytes"]) / 1e9
    margin, maxq = float(spec["topup_reserve_margin"]), int(spec["max_bytes_per_query"]) / 1e9
    if fit:
        # R38: from this month (or the first run month), the daily run's own window first, then as many whole chunks
        # a month as fit — newest first to the floor
        first = max(f"{today:%Y-%m}", str(cfg["first_run_month"]))
        used = _ledger_gb(st, today) if used_gb is None else float(used_gb)
        owed = window_holes(held, today, int(spec["days"])) if held else []
        lo = today - dt.timedelta(days=int(spec["days"]))
        start = min(r0, lo) if owed else r0
        owed_gb = len(owed) * float(cfg["est_gb_per_day"])
        if not held:                                   # no state here: the window chunk the plan already names
            owed_gb = float((cfg.get("other_gb") or {}).get(first, 0.0))
        print(f"\n  R38 — AS MANY CHUNKS A MONTH AS FIT, newest first to the floor {cfg['floor']} (budget {budget:,.0f} GB; "
              f"{first} has used {used:,.1f} GB"
              + (f"; the daily run still owes {len(owed)} day(s) of its own window, about {owed_gb:,.1f} GB, "
                 f"so history starts before {start}" if owed else "") + ")")
        print(f"  each month's room = {budget:,.0f} - NEAR's top-up reserve ({cfg['topup_gb_per_day']} GB a day x "
              f"{margin:g} x days left) - the other daily reads ({daily_reads_gb_per_day(cfg):.3f} GB a day x {margin:g} "
              f"x days left: Ethereum's weekly P2P read, NEAR's small reads); history at {cfg['est_gb_per_day']} GB a "
              f"day — an ESTIMATE before 2025-11-28, each chunk's own free dry run replaces it")
        for line in plan_lines(fit_plan(start, cfg, budget, margin, maxq, first, used, owed_gb)):
            print(line)
        return 0
    if not per:
        print(f"\n  THE COMBINED SCHEDULE (R20, config.BIGQUERY_SCHEDULE; budget "
              f"{config.BIGQUERY_SCHEDULE['budget_gb']:,.0f} GB, Ethereum's scheduled history taken out of each month):")
        for line in plan_lines(combined_plan(r0, cfg, margin, maxq)):
            print(line)
    for n in ([per] if per else [1, 2, 3]):
        print(f"\n  {n} chunk(s) a month — {cfg['est_gb_per_day']} GB a day of history ({cfg['est_source']}); top-up "
              f"{cfg['topup_gb_per_day']} GB a day x {spec['topup_reserve_margin']}; budget {budget:,.0f} GB:")
        for line in plan_lines(plan(r0, cfg, budget, margin, maxq, n)):
            print(line)
    if not held:
        print("\n  NEXT: the daily run's own P2P read comes first (`python token_metrics.py --project Near`)")
        return 0
    why = refusal(True, today, config.NEAR_P2P_HISTORY_APPROVAL, c, gb, done_in_month(st, today), cfg)
    print(f"\n  NEXT: {'the chunk ' + str(c[0]) + '..' + str(c[1]) + f' (about {gb:,.1f} GB) may start' if why is None else why}")
    return 0


def cmd_dry_run() -> int:
    config, nb, _p, spec = _near()
    cfg = config.NEAR_P2P_HISTORY
    st = nb._load()
    today = _today()
    held = list((st.get("days") or {}))
    c, after_window = (next_history_chunk(held, today, cfg["floor"], int(cfg["min_chunk_days"]), int(spec["days"]))
                       if held else (None, False))
    if c is None:
        print("NOTHING TO DRY-RUN — no P2P day is held yet, or the history is held back to the floor " + cfg["floor"])
        return 0
    gb = est_gb(c[0], c[1], cfg["est_gb_per_day"])
    client, why = nb._client(spec)
    if client is None:
        print(f"NOT RUN — {why}")
        return 2
    from fetch.near_bigquery import _sql
    toks = (st.get("tokens") or {}).get("list") or list(spec["seed_tokens"])
    n = nb._dry(client, _sql(cfg["sql"]), {"d0": c[0], "d1": c[1], "tokens": toks}, spec)
    print(f"DRY RUN (free, nothing billed) p2p HISTORY {c[0]}..{c[1]}: {n / 1e9:,.2f} GB (the estimate was {gb:,.1f} GB)")
    owed_gb = 0.0
    if after_window:
        holes = window_holes(held, today, int(spec["days"]))
        owed_gb = len(holes) * float(cfg["est_gb_per_day"])
        print(f"  first: the daily run owes {len(holes)} day(s) of its own window ({holes[0]}..{holes[-1]}, about "
              f"{owed_gb:,.1f} GB, an estimate) — `python token_metrics.py --project Near` reads them; `run` waits "
              f"for that")
    print("  " + nb._quota_line(spec, st))
    room, _res, other, _how = _history_room(nb, spec, st, cfg, today)
    if room is not None:
        room -= owed_gb
        print(f"  R38 room for history this month: {max(room, 0):,.1f} GB (after the other daily reads' reserve "
              f"{other:,.1f} GB" + (f" and the daily run's window, about {owed_gb:,.1f} GB" if owed_gb else "")
              + f") — this chunk {'FITS' if n / 1e9 <= room else 'DOES NOT FIT: it waits for next month'}")
    print(f"  to run it: approve at least {int(n / 1e9) + 1} GB (config.NEAR_P2P_HISTORY_APPROVAL max_gb), then `{cfg['command']}`")
    return 0


def cmd_run(db: Path, explicit: bool = True) -> int:
    config, nb, p, spec = _near()
    cfg = config.NEAR_P2P_HISTORY
    st = nb._load()
    st.setdefault("ledger", {})
    st.setdefault("days", {})
    today = _today()
    kept = 0
    while True:                                   # R38: the next older chunk while the approval covers it and it fits
        held, c, gb = _status(cfg, st, today)
        if not held:
            print("NEAR P2P HISTORY NOT RUN — no P2P day is held in the state: the daily run's own read comes first "
                  "(`python token_metrics.py --project Near`). Nothing billed.")
            return 0
        why = refusal(explicit, today, config.NEAR_P2P_HISTORY_APPROVAL, c, gb, done_in_month(st, today), cfg)
        if why is not None:
            print(f"NEAR P2P HISTORY {'STOPS' if kept else 'NOT RUN'} — {why}. "
                  f"{'No further BigQuery call.' if kept else 'Nothing billed; no BigQuery call was made.'}")
            return 0
        holes = window_holes(held, today, int(spec["days"]))
        if holes:
            print(f"NEAR P2P HISTORY NOT RUN — the daily run still owes {len(holes)} day(s) inside its own 365-day "
                  f"window ({holes[0]}..{holes[-1]}); it reads them first (`python token_metrics.py --project Near`). "
                  f"Nothing billed.")
            return 0
        try:
            gaps = store_gaps(db, c[0], c[1])
        except sqlite3.Error as e:
            print(f"NEAR P2P HISTORY NOT RUN — the store {db} could not be read ({e}): the chunk's days cannot be "
                  f"checked for NEAR's price and the DEX leg. Nothing billed.")
            return 0
        if gaps:
            print("NEAR P2P HISTORY NOT RUN — the store holds no "
                  + " and no ".join(f"{m} on {len(v)} of the chunk's days ({v[0]}..{v[-1]})" for m, v in gaps.items())
                  + f": the chunk {c[0]}..{c[1]} would bill about {gb:,.1f} GB and form no settlement day there. Run "
                    "`python token_metrics.py --project Near` and look again. Nothing billed.")
            return 0
        a = config.NEAR_P2P_HISTORY_APPROVAL
        print(f"APPROVED by {a['approved_by']} on {a['approved_on']} up to {float(a['max_gb']):,.1f} GB a chunk "
              f"(config.NEAR_P2P_HISTORY_APPROVAL) and started by its command: p2p HISTORY {c[0]}..{c[1]}")
        client, why = nb._client(spec)
        if client is None:
            print(f"NOT RUN — {why}")
            return 2
        from fetch.base import FetchOutput
        out = FetchOutput()
        # R38: beside NEAR's top-up reserve, the rest of the month's OTHER daily reads stay reserved
        other = daily_reads_reserve_gb(today, cfg, float(spec["topup_reserve_margin"]))
        res = nb.history_chunk(client, spec, st, out, p["name"], c[0], c[1], int(float(a["max_gb"]) * 1e9),
                               extra_reserve=int(other * 1e9),
                               extra_why=f"days left x {daily_reads_gb_per_day(cfg):.3f} GB a day x "
                                         f"{float(spec['topup_reserve_margin']):g} (config.NEAR_P2P_HISTORY daily_reads)")
        for e in out.log:
            print(f"  {e.status}: {e.message}")
        print("  " + nb._quota_line(spec, st))
        if res is None:
            return 0 if kept else 1
        kept += 1
        held2 = list(st["days"])
        print(f"KEPT {res['days']} day(s) {res['d0']}..{res['d1']}, {res['billed'] / 1e9:,.2f} GB billed. The stored "
              f"run now starts {run_start(held2)}; the key forms on {key_forms_on(held2, cfg['key_days'])} once "
              f"`python token_metrics.py --project Near` has valued and stored these days.")


# ----- R41: the shared ledger and the store's coverage (read-only) -----------------------------------------------------
def cmd_ledger() -> int:
    """R41 (fix 13), READ-ONLY: the one shared ledger in <logcache>/near-bq.json, month by month. The state is loaded
    as every reader loads it (the dated corrections of config.BQ_LEDGER_CORRECTIONS applied in memory) and NEVER saved:
    the file is written by the next BigQuery run, not by this command."""
    config, nb, _p, spec = _near()
    from fetch.near_bigquery import ledger_corrections
    raw = nb._disk() or {}
    st = nb._load()
    budget = int(spec["monthly_budget_bytes"]) / 1e9
    print(f"BIGQUERY LEDGER (one shared ledger: NEAR P2P / top-ups / history, Ethereum P2P, every reader of the state) "
          f"- {nb._path()} - READ-ONLY, nothing written")
    print(f"  budget {budget:,.0f} GB a month (free tier 1,099.5 GB)")
    led, raw_led = st.get("ledger") or {}, raw.get("ledger") or {}
    for m in sorted(set(led) | set(raw_led)):
        a, b = int(raw_led.get(m, 0)) / 1e9, int(led.get(m, 0)) / 1e9
        print(f"  {m}: {b:,.2f} GB used" + (f"  (the file reads {a:,.2f} GB; corrected on the next run's load)"
                                          if abs(a - b) > 1e-9 else "") + f"; left {budget - b:,.2f} GB")
    billed = raw.get("ledger_billed") or {}
    for m in sorted(billed):
        print(f"  {m}: {int(billed[m]) / 1e9:,.2f} GB on the one-shot BILLED history (outside the free-tier ledger)")
    for c in ledger_corrections():
        rec = (st.get("ledger_corrections") or {}).get(str(c["id"]))
        on_file = str(c["id"]) in (raw.get("ledger_corrections") or {})
        print(f"\n  CORRECTION {c['id']} ({c.get('decided')}): {c['month']} set to {float(c['set_gb']):,.2f} GB as of "
              f"{c.get('as_of')}\n    = {c.get('parts')}\n    why: {c.get('why')}")
        if rec is None:
            print(f"    NOT APPLIED: the file's {c['month']} figure, "
                  f"{int(raw_led.get(c['month'], 0)) / 1e9:,.2f} GB, is below every line the runs printed "
                  f"({', '.join(f'{x:g}' for x in c.get('lines_gb') or ())} GB) - nothing is guessed; paste this back")
            continue
        print(f"    {'RECORDED in the file' if on_file else 'applied in memory (recorded by the next BigQuery run)'}: "
              f"the file read {rec['state_was_gb']:,.2f} GB = the {rec['matched_line_gb']:g} GB line + "
              f"{rec['after_line_gb']:,.2f} GB billed after it -> {rec['set_gb']:,.2f} + {rec['after_line_gb']:,.2f} = "
              f"{(rec['set_gb'] + rec['after_line_gb']):,.2f} GB")
    # the held days the two tiers keep in the same file: before R41 a stale whole-state write by one tier could drop the
    # other's (NEAR's 2025-12-02..12-28 if Ethereum's copy was written last) - the next daily run would read them again
    print("\n  HELD DAYS IN THE STATE (what the next run treats as read):")
    for lab, days in (("NEAR P2P (days)", (raw.get("days") or {})),
                      ("Ethereum P2P (eth_p2p.days)", ((raw.get("eth_p2p") or {}).get("days") or {}))):
        for line in _coverage_lines(lab, [d for d in (_day(x) for x in days) if d is not None]):
            print("  " + line)
    month = f"{_today():%Y-%m}"
    reserve, how = nb._reserve(spec, st)
    used = int(led.get(month, 0)) / 1e9
    if reserve is not None:
        cfg = config.NEAR_P2P_HISTORY
        other = daily_reads_reserve_gb(_today(), cfg, float(spec["topup_reserve_margin"]))
        print(f"\n  {month}: used {used:,.2f} GB; NEAR top-up reserve {reserve / 1e9:,.1f} GB ({how}); the other daily "
              f"reads {other:,.1f} GB -> room for NEAR history {max(budget - used - reserve / 1e9 - other, 0):,.1f} GB")
    else:
        print(f"\n  {month}: used {used:,.2f} GB; top-up reserve UNKNOWN ({how})")
    return 0


def _coverage_lines(name: str, days: list) -> list:
    if not days:
        return [f"  {name}: NO ROWS"]
    ds = sorted(days)
    holes = [d for d in _days(ds[0], ds[-1]) if d not in set(ds)]
    out = [f"  {name}: first {ds[0]}, last {ds[-1]}, {len(ds)} day(s) held, {len(holes)} hole(s)"]
    if holes:
        runs, a = [], holes[0]
        for x, y in zip(holes, holes[1:] + [None]):
            if y is None or (y - x).days != 1:
                runs.append(f"{a}..{x}" if a != x else f"{a}")
                a = y
        out.append("    holes: " + ", ".join(runs[:40]) + (" ..." if len(runs) > 40 else ""))
    return out


def cmd_coverage(db: Path, project: str = "Near") -> int:
    """R41 (fix 11), READ-ONLY (metrics.db opened mode=ro): the two settlement legs, the price and the settlement days
    (a day only where DEX and P2P both hold), with r0 (the hole-free run back from the newest settlement day) and the
    forms-on dates as the build computes them (reader._settlement_forms_on / build_workbook._settlement_history_marker,
    R41's read lag included)."""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        got = {}
        for m in ("p2p_transfer_volume_usd", "dex_volume_usd", "price_usd", "circulating_supply"):
            got[m] = sorted({dt.date.fromisoformat(r[0]) for r in con.execute(
                "SELECT DISTINCT substr(date,1,10) FROM metrics WHERE project=? AND metric=? AND value IS NOT NULL",
                (project, m))})
    finally:
        con.close()
    print(f"{project} SETTLEMENT COVERAGE - {db} (read-only)")
    for m in ("p2p_transfer_volume_usd", "dex_volume_usd", "price_usd", "circulating_supply"):
        for line in _coverage_lines(m, got[m]):
            print(line)
    both = sorted(set(got["p2p_transfer_volume_usd"]) & set(got["dex_volume_usd"]))
    for line in _coverage_lines("settlement days (DEX and P2P both held)", both):
        print(line)
    if not both:
        return 0
    r0, last = run_start(both), both[-1]
    s_day, k_day = r0 + dt.timedelta(days=364), r0 + dt.timedelta(days=729)
    print(f"  hole-free run back from {last}: r0 {r0} ({(last - r0).days + 1} days)")
    w0 = last - dt.timedelta(days=364)
    missing = [d for d in _days(w0, last) if d not in set(both)]
    print(f"  the 365-day window ending {last} ({w0}..{last}) misses {len(missing)} day(s)"
          + (f": {', '.join(str(d) for d in missing[:10])}" + (" ..." if len(missing) > 10 else "") if missing else
             " - the sum forms"))
    import pandas as pd
    import reader
    px = got["price_usd"][-1] if got["price_usd"] else None
    ci = got["circulating_supply"][-1] if got["circulating_supply"] else None
    for lab, f_day, ref, rl in (("365-day sum (NRR on settlement)", s_day, px, "price_usd"),
                                ("1-year key", k_day, ci, "circulating_supply")):
        if ref is None:
            print(f"  {lab}: data day {f_day}; no {rl} row - no date")
            continue
        on = pd.Timestamp(reader.forms_on_when_read(project, pd.Timestamp(f_day), pd.Timestamp(last),
                                                    pd.Timestamp(ref))).date()
        print(f"  {lab}: its data day is {f_day}; {rl} is held to {ref}; it forms on {on}"
              + (f" (read lag {(ref - last).days} day(s): R41)" if on != f_day else ""))
    return 0


# ----- gaps (R23, read-only) ------------------------------------------------------------------------------------------
def _store_days(con, project: str, metric: str) -> dict:
    """{day: (value, source)} of the store's rows for project/metric, value not null. Read-only."""
    return {r[0]: (r[1], r[2]) for r in con.execute(
        "SELECT substr(date,1,10), value, source FROM metrics WHERE project=? AND metric=? AND value IS NOT NULL",
        (project, metric))}


def _ranges(days: list, max_len: int = 31) -> list:
    """Contiguous runs of `days` (sorted dates), split at max_len days: [(d0, d1)]."""
    out = []
    for d in sorted(days):
        if out and (d - out[-1][1]).days == 1 and (out[-1][1] - out[-1][0]).days + 1 < max_len:
            out[-1] = (out[-1][0], d)
        else:
            out.append((d, d))
    return out


def bq_dry_run_line(project: str, d0, d1, tokens) -> str:
    """The `bq` command that dry-runs the daily P2P query over d0..d1 (free: --dry_run bills nothing). Run from the repo
    root; the SQL file is read on stdin. The project is the BigQuery project that runs the job, never a secret."""
    toks = ",".join(tokens)
    return (f"bq query --project_id={project} --use_legacy_sql=false --dry_run --parameter=d0:DATE:{d0} "
            f"--parameter=d1:DATE:{d1} --parameter='tokens:ARRAY<STRING>:{toks}' < sql/near/bigquery_p2p_daily.sql")


def gaps_report(db: Path, cfg: dict, spec: dict, state: dict | None, today: dt.date, project: str,
                gap_from: str | None = None) -> dict:
    """Everything `gaps` prints, as data (pure given the store and the state; no network). Keys: holes, ranges,
    not_in_state, in_state, gb, p2p, dex, settle_stored, derived, r0, before_r0, eth."""
    f0 = _day(gap_from or cfg.get("gap_from") or "2025-12-29")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        p2p = _store_days(con, "Near", "p2p_transfer_volume_usd")
        dex = _store_days(con, "Near", "dex_volume_usd")
        px = _store_days(con, "Near", "price_usd")
        nset = _store_days(con, "Near", "settlement_volume_usd")
        eth = _store_days(con, "Ethereum", "settlement_volume_usd")
    finally:
        con.close()
    P = {_day(k) for k in p2p} - {None}
    D = {_day(k) for k in dex} - {None}
    newest = max(P) if P else None
    holes = [d for d in _days(f0, newest) if d not in P] if newest and newest >= f0 else []
    held_state = {_day(k) for k in ((state or {}).get("days") or {})} - {None}
    not_in_state = [d for d in holes if d not in held_state] if state is not None else list(holes)
    in_state = [d for d in holes if d in held_state]
    derived = sorted(P & D)
    r0 = run_start(derived)
    before = None
    if r0 is not None:
        b = r0 - dt.timedelta(days=1)
        before = {"day": b, "p2p": b in P, "dex": b in D, "price_usd": str(b) in px}
    first = min(P) if P else None
    return {"from": f0, "newest": newest, "holes": holes,
            "lead": [d for d in holes if first and d < first], "inside": [d for d in holes if first and d > first],
            "first": first, "ranges": _ranges(not_in_state), "not_in_state": not_in_state,
            "in_state": in_state, "gb": len(not_in_state) * float(cfg["est_gb_per_day"]),
            "p2p": (min(P), max(P), len(P)) if P else None, "dex": (min(D), max(D), len(D)) if D else None,
            "settle_stored": (_day(min(nset)), _day(max(nset)), len(nset)) if nset else None,
            "derived": (derived[0], derived[-1], len(derived)) if derived else None, "r0": r0, "before_r0": before,
            "eth": (_day(min(eth)), _day(max(eth)), len(eth), eth[min(eth)][1]) if eth else None,
            "have_state": state is not None}


def cmd_gaps(db: Path, dry: bool = False) -> int:
    """R23: READ-ONLY. NEAR's missing P2P days since gap_from, what filling them costs, the exact dry-run commands,
    Ethereum's and NEAR's stored settlement ranges, and where NEAR's unbroken settlement run starts and why. No network
    unless --dry-run (then BigQuery DRY RUNS only: free, nothing billed)."""
    config, nb, p, spec = _near()
    cfg = config.NEAR_P2P_HISTORY
    today = _today()
    try:
        st = nb._load()
        st = st if (st.get("days") or st.get("ledger")) else None
    except Exception:                                          # noqa: BLE001 - the state is optional here
        st = None
    try:
        g = gaps_report(db, cfg, spec, st, today, spec["project"])
    except sqlite3.Error as e:
        print(f"NEAR GAPS NOT READ - the store {db} could not be opened read-only ({e}). Nothing changed.")
        return 2
    gb_day = float(cfg["est_gb_per_day"])
    print(f"NEAR P2P GAPS - read-only (store {db}; BigQuery not called{'' if not dry else ' except free dry runs'})")
    print(f"  (a) MISSING DAYS of Near p2p_transfer_volume_usd, {g['from']} .. newest stored day {g['newest']}:")
    if g["p2p"] is None:
        print("      the store holds no p2p_transfer_volume_usd for Near at all")
    elif not g["holes"]:
        print("      none - every day from " + str(g["from"]) + " to " + str(g["newest"]) + " is stored")
    else:
        print(f"      {len(g['holes'])} day(s): " + ", ".join(str(d) for d in g["holes"][:60])
              + (f" ... (+{len(g['holes']) - 60} more)" if len(g["holes"]) > 60 else ""))
        lead = (f"{len(g['lead'])} of these day(s) lie BEFORE it ({g['lead'][0]}..{g['lead'][-1]}: the series simply "
                f"starts later than {g['from']} - the newest-first backfill's frontier, not a hole inside a run) and "
                if g["lead"] else "none lies before it; ")
        print(f"      SEEN: the stored series' first day is {g['first']}; {lead}{len(g['inside'])} are holes INSIDE the run.")
        if g["have_state"]:
            print(f"      of them {len(g['not_in_state'])} were never read from BigQuery (cost GB) and "
                  f"{len(g['in_state'])} are held in the BigQuery state but not valued/stored (waiting on NEAR's "
                  f"price_usd: cost 0 GB, `python token_metrics.py --project Near` stores them)")
            un = (st or {}).get("unvalued") or {}
            for d in g["in_state"]:
                if str(d) in un:
                    print(f"        {d}: NOT valued by the last run - {un[str(d)]}")
            ps = (st or {}).get("price_src") or {}
            if ps:
                print("      price source per valued day (R26: DefiLlama, store, Coinbase daily open, CoinGecko history):")
                for d, m in sorted(ps.items())[-8:]:
                    print(f"        {d}: " + "; ".join(f"{k}={v}" for k, v in m.items()))
        else:
            print("      (no BigQuery state file here: every missing day is counted as unread)")
    budget = int(spec["monthly_budget_bytes"]) / 1e9
    print(f"  (b) COST TO FILL JUST THESE DAYS: {len(g['not_in_state'])} unread day(s) x {gb_day} GB = {g['gb']:,.1f} GB "
          f"(ESTIMATE, Jake's dry run of 2026-11-17: 233.7 GB / 31 days; the ledger budget is {budget:,.0f} GB a month, one top-up day "
          f"{cfg['topup_gb_per_day']} GB). Billed equivalent at ${config.BIGQUERY_ONESHOT['price_usd_per_tib']}/TiB, "
          f"for comparison only: ${g['gb'] * 1e9 / 1024 ** 4 * float(config.BIGQUERY_ONESHOT['price_usd_per_tib']):,.2f} "
          f"(the free tier covers it).")
    print(f"      The daily run reads them itself (`python token_metrics.py --project Near`: up to "
          f"{cfg.get('hole_chunks_per_run', 3)} hole chunk(s) of <= {spec['chunk_days']} days a run, newest first, under "
          f"the 400 GB per-query cap, the month's budget and the top-up reserve).")
    if g["ranges"]:
        toks = list(((st or {}).get("tokens") or {}).get("list") or spec["seed_tokens"])
        print("      DRY-RUN COMMANDS (free; one per range the daily run would read; tokens = "
              + ("the census list in the state" if (st or {}).get("tokens") else "the seed tokens - the census list is not in this state") + "):")
        for d0, d1 in g["ranges"]:
            print(f"        # {d0}..{d1}: {(d1 - d0).days + 1} day(s), ~{((d1 - d0).days + 1) * gb_day:,.1f} GB (estimate)")
            print("        " + bq_dry_run_line(spec["project"], d0, d1, toks))
        print("      or with the repo's own adapter (same SQL, same guard): python near_p2p_history.py gaps --dry-run")
    if dry and g["ranges"]:
        client, why = nb._client(spec)
        if client is None:
            print(f"      --dry-run NOT RUN - {why}")
        else:
            from fetch.near_bigquery import _sql
            toks = list(((st or {}).get("tokens") or {}).get("list") or spec["seed_tokens"])
            tot = 0
            for d0, d1 in g["ranges"]:
                n = nb._dry(client, _sql(cfg["sql"]), {"d0": d0, "d1": d1, "tokens": toks}, spec)
                tot += n
                print(f"      DRY RUN {d0}..{d1}: {n / 1e9:,.2f} GB")
            print(f"      DRY RUN TOTAL {tot / 1e9:,.2f} GB (estimate was {g['gb']:,.1f} GB)")
    # (c) settlement ranges
    print("  (c) STORED SETTLEMENT RANGES (MIN, MAX, COUNT of settlement_volume_usd):")
    e = g["eth"]
    if e is None:
        print("      Ethereum: none stored")
    else:
        need = e[1] - dt.timedelta(days=int(cfg["key_days"]))
        ok = e[0] <= need
        print(f"      Ethereum: {e[0]} .. {e[1]}, {e[2]} day(s) (first day's source: {e[3]})")
        print(f"        A1's key needs 730 days to the newest day: first day needed {need}. "
              + ("The store already reaches back that far -> NO Ethereum fill is needed."
                 if ok else f"The store starts {(e[0] - need).days} day(s) later -> Ethereum would need a fill back to {need}."))
        print("        The repo records only that the Artemis CSV (config.ARTEMIS_SETTLEMENT) reaches back to 2025-08-26 "
              "at least (check: 365-day sum to 2026-08-25) and that the fixture dump holds it from 2025-09-08 (a 400-day "
              "cut); its first day is NOT recorded. Whether it covers 2024-11-25 is settled by the MIN above.")
    n = g["settle_stored"]
    print("      NEAR stored settlement_volume_usd: " + (f"{n[0]} .. {n[1]}, {n[2]} day(s)" if n else
                                                       "none stored (NEAR's settlement is derived at read time, DEX + P2P)"))
    for lab, k in (("NEAR p2p_transfer_volume_usd", "p2p"), ("NEAR dex_volume_usd", "dex"),
                   ("NEAR derived settlement (days with BOTH legs)", "derived")):
        v = g[k]
        print(f"      {lab}: " + (f"{v[0]} .. {v[1]}, {v[2]} day(s)" if v else "none"))
    r0, b = g["r0"], g["before_r0"]
    if r0 is not None:
        print(f"  THE BREAK: the unbroken run of NEAR's derived settlement starts {r0} (r0): 365-day sum forms "
              f"{r0 + dt.timedelta(days=364)}, key forms {r0 + dt.timedelta(days=int(cfg['key_days']))} (reader._settlement_forms_on).")
        print(f"      The day before ({b['day']}) holds: p2p {'yes' if b['p2p'] else 'NO'}, DEX {'yes' if b['dex'] else 'NO'}, "
              f"NEAR price_usd {'yes' if b['price_usd'] else 'NO'}  [SEEN on this store].")
        why = [m for m, k in (("p2p_transfer_volume_usd", "p2p"), ("dex_volume_usd", "dex")) if not b[k]]
        starts = g["first"] == r0 and "p2p_transfer_volume_usd" in why
        print("      -> " + (("the P2P series STARTS on r0 (nothing stored before it): the break is the backfill's "
                              "frontier. The daily backfill reads newest first, one <=31-day chunk a run, and holds a "
                              "chunk the month's room after the top-up reserve cannot take (INFERRED as the cause; "
                              "SEEN: the series' first stored day).") if starts else
                             ("the leg(s) missing on that day: " + ", ".join(why) + ". A hole in a leg, not a rule.")
                             if why else "both legs are held that day, so the run is not broken there: the break is "
                                          "elsewhere (see the derived range above)."))
    print("  RULES (from the code): settlement = DEX leg (DefiLlama, from 2024-12-10) + P2P leg (BigQuery), a day only where "
          "BOTH hold (build_workbook._rebuilt_settlement_view); a P2P day is stored only with NEAR's same-day price_usd "
          "(NearBigQuery._value); no break rule in reader._settlement_forms_on beyond a missing day.")
    return 0


# ----- probe (R30, dry runs only) -------------------------------------------------------------------------------------
PARTITION_SQL = ("SELECT action_kind FROM `bigquery-public-data.crypto_near_mainnet_us.receipt_actions` "
                 "WHERE block_date BETWEEN @d0 AND @d1")


def native_leg_sql(sql: str) -> str:
    """The P2P query cut to its `contracts` and `native` CTEs, selecting the native leg alone (same filters and tables,
    so its dry run prices exactly the native leg). ValueError if the query no longer has that shape."""
    lines = sql.splitlines()
    cut = next((i for i, ln in enumerate(lines) if ln.strip().startswith("ft AS (")), None)
    if cut is None or not any(ln.strip().startswith("native AS (") for ln in lines[:cut]):
        raise ValueError("bigquery_p2p_daily.sql has no `native AS (` CTE before `ft AS (` - the probe cannot cut it")
    head = "\n".join(lines[:cut]).rstrip()
    if not head.endswith(","):
        raise ValueError("bigquery_p2p_daily.sql: the native CTE is not followed by `,` before `ft AS (`")
    return head[:-1] + "\nSELECT day, token, amount, n FROM native\n"


def native_null_analysis(sql: str) -> dict:
    """From the query TEXT alone: what a day with zero matched native rows gives, and when the amount can be NULL. Pure."""
    code = [ln.split("--", 1)[0] for ln in sql.splitlines()]
    s0 = next(i for i, ln in enumerate(code) if ln.strip().startswith("native AS ("))
    s1 = next(i for i, ln in enumerate(code) if ln.strip().startswith("ft AS ("))
    body = " ".join(" ".join(code[s0:s1]).upper().split())
    flat = body.replace(" ", "")
    sum_line = next((i + 1 for i in range(s0, s1) if "SUM(" in code[i].upper()), None)
    grouped = "GROUP BY" in body
    spine = "CROSS JOIN" in body or "GENERATE_DATE_ARRAY" in body or not grouped
    guarded = "HAVING" in body and ("ISNULL)=0" in flat or "NOTBELOW_0001)=0" in flat)
    dual = "NATIVE_FMTAS(" in flat or "SHOWN_NEAR" in flat                # R32: both deposit formats parsed
    coalesced = "COALESCE(SUM" in flat or "IFNULL(SUM" in flat
    zero = ("NO native row (GROUP BY over zero matched rows gives zero groups: an empty partition can never yield a "
            "NULL amount)" if not spine else "a row from a date spine / literal (an empty partition WOULD give NULL)")
    if dual and guarded:
        null = ("never NULL (R32): a deposit is parsed as a yocto string or a display string ('X NEAR', '<0.001 NEAR' "
                "= 0 counted); HAVING drops a day with any deposit in NEITHER format (it reads 'no native-NEAR row', a "
                "named hole); the IFNULL(SUM(..), 0)s only cover a format with no rows that day")
    elif coalesced:
        null = "never NULL: the SUM is coalesced (an unknown read as 0 - against the rules)"
    elif guarded:
        null = (f"never NULL now: HAVING drops a day with any unparsed deposit (it reads 'no native-NEAR row', a named "
                f"hole); before that guard, line {sum_line} SUM(SAFE_CAST(JSON_VALUE(ra.args, '$.deposit') AS "
                f"BIGNUMERIC)) was NULL when the day had matched TRANSFER rows and none of their deposits parsed")
    else:
        null = (f"NULL when the day has >= 1 matched TRANSFER row but no deposit parses: line {sum_line} "
                "SUM(SAFE_CAST(JSON_VALUE(ra.args, '$.deposit') AS BIGNUMERIC)) skips NULLs and a SUM of only NULLs "
                "is NULL")
    return {"sum_line": sum_line, "zero_rows": zero, "null": null, "guarded": guarded, "grouped": grouped}


def probe_days(spec_days: str) -> list:
    """'2026-02-14..2026-02-18' (or one day) -> [control day before, the days..., control day after]."""
    a, _, b = spec_days.partition("..")
    d0, d1 = _day(a), _day(b or a)
    if d0 is None or d1 is None or d1 < d0:
        raise ValueError(f"--days {spec_days!r}: expected YYYY-MM-DD..YYYY-MM-DD")
    return _days(d0 - dt.timedelta(days=1), d1 + dt.timedelta(days=1))


def probe_verdict(native_b: int, controls: list, held: bool, amount) -> str:
    """One line from a day's native-leg dry-run bytes against the control days', and what the state holds."""
    ref = sorted(c for c in controls if c)
    med = ref[len(ref) // 2] if ref else 0
    if native_b == 0 or (med and native_b < 0.05 * med):
        return ("zero or near-zero bytes next to its neighbours => the partition is empty in the public dataset (a "
                "HOLE); note an empty partition gives NO native row by construction, never a NULL amount")
    if held and (amount is None or str(amount).strip().lower() in ("none", "null", "nan", "")):
        return ("normal bytes but NULL amount => QUERY QUIRK: the partition holds TRANSFER rows and the leg matched "
                "them, but no deposit parsed (SUM over only-NULL SAFE_CASTs after the filters), not a dataset hole")
    return "normal bytes" + (" and a held amount: nothing wrong on this day" if held else "; the day is not in the state")


def cmd_probe(spec_days: str) -> int:
    """R30: FREE BigQuery DRY RUNS ONLY - every job config is asserted dry_run=True, use_query_cache=False before it is
    sent; nothing here can bill. Per day: the receipt_actions partition, the native leg alone, the whole P2P query."""
    config, nb, _p, spec = _near()
    cfg = config.NEAR_P2P_HISTORY
    from fetch.near_bigquery import _sql
    full = _sql(cfg["sql"])
    leg = native_leg_sql(full)
    an = native_null_analysis(full)
    days = probe_days(spec_days)
    try:
        st = nb._load()
    except Exception:                                          # noqa: BLE001 - the state is optional here
        st = {}
    held = st.get("days") or {}
    toks = list((st.get("tokens") or {}).get("list") or spec["seed_tokens"])
    print(f"NEAR P2P PROBE - BigQuery DRY RUNS ONLY (free, nothing billed), {days[0]}..{days[-1]} "
          f"({days[0]} and {days[-1]} are control days)")
    print(f"  QUERY TEXT ({cfg['sql']}): a day with zero matched native rows gives {an['zero_rows']}.")
    print(f"  NATIVE AMOUNT: {an['null']}.")
    client, why = nb._client(spec)
    if client is None:
        print(f"  DRY RUNS NOT RUN - {why}")
        return 2
    bq = nb._bq

    def dry(sql: str, d) -> int:
        nb._guard_sql(sql, spec)
        params = {"d0": d, "d1": d, "tokens": toks} if "@tokens" in sql else {"d0": d, "d1": d}
        jc = bq.QueryJobConfig(dry_run=True, use_query_cache=False, query_parameters=nb._params(params))
        assert jc.dry_run is True and jc.use_query_cache is False, "probe: only dry runs may be sent"
        return int(client.query(sql, job_config=jc).total_bytes_processed or 0)

    rows = [(d, dry(PARTITION_SQL, d), dry(leg, d), dry(full, d)) for d in days]
    print(f"  {'day':<12}{'partition GB':>14}{'native leg GB':>15}{'whole query GB':>16}  held NEAR amount")
    for d, pb, nbt, fb in rows:
        h = held.get(str(d))
        print(f"  {str(d):<12}{pb / 1e9:>14,.3f}{nbt / 1e9:>15,.3f}{fb / 1e9:>16,.3f}  "
              + ("(day not in state)" if h is None else repr(h["NEAR"]) if "NEAR" in h else "(no native-NEAR row)"))
    controls = [rows[0][2], rows[-1][2]]
    for d, pb, nbt, fb in rows[1:-1]:
        h = held.get(str(d))
        print(f"  {d}: dry-run scans {nbt / 1e9:,.3f} GB for the native leg; "
              + probe_verdict(nbt, controls, h is not None and "NEAR" in h, (h or {}).get("NEAR")))
    return 0


# ----- probe --sample / --scan (R31, R32: ONE billed read per day, inside the month's free-tier budget) ------------
def _prefix(full: str, upto: str = "native AS (") -> str:
    """The P2P query's CTEs before the line starting `upto` (by default: contracts, native_rows, native_fmt), ending in
    `,`. ValueError if the query no longer has that shape."""
    lines = full.splitlines()
    i0 = next((i for i, ln in enumerate(lines) if ln.strip().startswith("WITH contracts AS (")), None)
    i1 = next((i for i, ln in enumerate(lines) if ln.strip().startswith(upto)), None)
    if i0 is None or i1 is None or i1 <= i0:
        raise ValueError(f"bigquery_p2p_daily.sql: no `WITH contracts AS (` before `{upto}` - the probe cannot cut it")
    head = "\n".join(lines[i0:i1]).rstrip()
    if not head.endswith(","):
        raise ValueError(f"bigquery_p2p_daily.sql: the CTE before `{upto}` is not followed by `,`")
    if "native_fmt AS (" not in head and upto == "native AS (":
        raise ValueError("bigquery_p2p_daily.sql has no `native_fmt AS (` CTE (the R32 parse) before `native AS (`")
    return head


_I, _S = "CAST(NULL AS INT64)", "CAST(NULL AS STRING)"
_YOCTO = "BIGNUMERIC '1000000000000000000000000'"
_SUMMARY_COLS = ("n", "n_yocto", "n_display", "n_zero_display", "n_below_0001", "n_unparsed")
_SUMMARY_STR = ("near_yocto", "near_display", "round_max")


def sample_sql(full: str, lists: bool = True) -> str:
    """R31, rebuilt R32: the native leg's OWN CTEs (contracts, native_rows, native_fmt - so the probe reads exactly the
    production parse), returning per day ONE 'summary' row: matched rows by format (yocto / display / of which '0 NEAR'
    / '<0.001 NEAR' / neither), NEAR from yocto rows, NEAR from display rows and their rounding bound. With `lists`: also
    the 10 largest display strings ('display_top', with counts) and the 25 most common strings in neither format
    ('unparsed'). `probe --scan` uses lists=False. Run on ONE day at a time (no day column)."""
    sel = lambda kind, raw, n, rest_int=(_I,) * 5, rest_str=(_S,) * 3: (           # noqa: E731
        f"SELECT '{kind}' AS kind, {raw} AS raw, {n} AS n, "
        + ", ".join(f"{v} AS {k}" for k, v in zip(_SUMMARY_COLS[1:], rest_int)) + ", "
        + ", ".join(f"{v} AS {k}" for k, v in zip(_SUMMARY_STR, rest_str)))
    s_summary = sel("summary", _S, "n", ("n_yocto", "n_display", "n_zero_display", "n_below_0001", "n_unparsed"),
                    ("near_yocto", "near_display", "round_max"))
    s_top = sel("display_top", "dep", "n")
    s_bad = sel("unparsed", "IFNULL(dep, '<NULL deposit>')", "n")
    q = _prefix(full) + f"""
summ AS (
  SELECT COUNT(*) AS n, COUNTIF(yocto IS NOT NULL) AS n_yocto, COUNTIF(shown_near IS NOT NULL) AS n_display,
         COUNTIF(yocto IS NULL AND dep = '0 NEAR') AS n_zero_display, COUNTIF(below_0001) AS n_below_0001,
         COUNTIF(yocto IS NULL AND shown_near IS NULL AND NOT below_0001) AS n_unparsed,
         CAST(IFNULL(SUM(yocto), 0) / {_YOCTO} AS STRING) AS near_yocto,
         CAST(IFNULL(SUM(shown_near), 0) AS STRING) AS near_display,
         CAST(IFNULL(SUM(round_max), 0) AS STRING) AS round_max
    FROM native_fmt
)
{s_summary} FROM summ
"""
    if lists:
        q += f"""UNION ALL
{s_top} FROM (
  SELECT dep, COUNT(*) AS n, MAX(shown_near) AS v FROM native_fmt WHERE shown_near IS NOT NULL
   GROUP BY dep ORDER BY v DESC LIMIT 10)
UNION ALL
{s_bad} FROM (
  SELECT dep, COUNT(*) AS n FROM native_fmt WHERE yocto IS NULL AND shown_near IS NULL AND NOT below_0001
   GROUP BY dep ORDER BY n DESC LIMIT 25)
"""
    return q


DETAIL_CHARS = 1500


def detail_sql(full: str) -> str:
    """R32: up to 10 yocto rows, 5 '0 NEAR' rows, 10 other display rows ('<0.001 NEAR' included) and 5 rows in neither
    format, picked by a fingerprint of the row (repeatable, not the first rows), each with its deposit, the FULL args
    and the whole receipt_actions row as JSON (TO_JSON_STRING(ra), first 1,500 characters) - to see whether an EXACT
    yocto value sits elsewhere in the row (another args key, a column). It reads EVERY column of the day's partition,
    so it has its own dry run and cap (DETAIL_CAP_BYTES). No other table is joined (each would add its own bytes)."""
    head = _prefix(full)
    lines = head.splitlines()
    hit = [i for i, ln in enumerate(lines) if "-- @native_deposit_expr" in ln and " AS dep" in ln.split("--", 1)[0]]
    if len(hit) != 1:
        raise ValueError("bigquery_p2p_daily.sql: expected one `<expr> AS dep  -- @native_deposit_expr` line")
    code = lines[hit[0]].split("--", 1)[0].rstrip()
    lines[hit[0]] = (f"{code}, TO_JSON_STRING(ra.args) AS args_full, SUBSTR(TO_JSON_STRING(ra), 1, {DETAIL_CHARS}) "
                     f"AS row_json  -- @native_deposit_expr")
    return "\n".join(lines) + r"""
picked AS (
  SELECT dep, args_full, row_json,
         CASE WHEN SAFE_CAST(dep AS BIGNUMERIC) IS NOT NULL THEN 'yocto'
              WHEN dep = '0 NEAR' THEN 'display 0 NEAR'
              WHEN REGEXP_CONTAINS(dep, r'^([0-9][0-9,]*(?:\.[0-9]+)?) NEAR$') OR dep = '<0.001 NEAR' THEN 'display'
              ELSE 'neither' END AS fmt
    FROM native_rows
)
SELECT fmt, dep, args_full, row_json FROM picked
 WHERE TRUE
QUALIFY ROW_NUMBER() OVER (PARTITION BY fmt ORDER BY FARM_FINGERPRINT(row_json))
        <= IF(fmt IN ('yocto', 'display'), 10, 5)
 ORDER BY fmt
"""


# ----- the parse, mirrored in Python (R32): what the SQL does to each raw deposit string, for the offline check -------
_DISPLAY_RE = re.compile(r"([0-9][0-9,]*(?:\.[0-9]+)?) NEAR")                      # SQL: ^...$ (RE2), here fullmatch
_BIGNUM_RE = re.compile(r"\s*[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\s*")   # what SAFE_CAST accepts
_E24 = Decimal(10) ** 24


def parse_deposit(dep) -> tuple:
    """(format, NEAR as Decimal or None, rounding bound in NEAR) for one raw deposit string, as native_fmt does it:
    'yocto' (exact, / 1e24), 'display' ('0 NEAR' exact; else rounded, bound = one unit of the last digit shown),
    'below' ('<0.001 NEAR': 0, counted), 'neither' (None: the day gets no native row)."""
    if dep is not None and _BIGNUM_RE.fullmatch(dep):
        return "yocto", Decimal(dep.strip()) / _E24, Decimal(0)
    m = _DISPLAY_RE.fullmatch(dep) if dep is not None else None
    if m:
        shown = m.group(1)
        dec = len(shown) - shown.index(".") - 1 if "." in shown else 0
        return "display", Decimal(shown.replace(",", "")), (Decimal(0) if shown == "0" else Decimal(10) ** -dec)
    if dep == "<0.001 NEAR":
        return "below", Decimal(0), Decimal(0)
    return "neither", None, Decimal(0)


def native_day(deps) -> dict | None:
    """The native row the query emits for one day's raw deposit strings, or None (no row: zero rows, or any row in
    neither format)."""
    parsed = [parse_deposit(d) for d in deps]
    if not parsed or any(f == "neither" for f, _v, _r in parsed):
        return None
    y = sum((v for f, v, _r in parsed if f == "yocto"), Decimal(0))
    s = sum((v for f, v, _r in parsed if f == "display"), Decimal(0))
    nb = sum(1 for f, *_ in parsed if f == "below")
    return {"amount": y + s, "n": len(parsed), "n_yocto": sum(1 for f, *_ in parsed if f == "yocto"),
            "n_display": sum(1 for f, *_ in parsed if f == "display"), "n_below_0001": nb, "near_yocto": y,
            "near_display": s, "display_round_max_near": sum((r for *_x, r in parsed), Decimal(0)),
            "below_0001_max_near": nb * Decimal("0.001"),
            # what the pre-R32 query stored: SUM(SAFE_CAST) over the yocto rows only (NULL when none parsed)
            "old_amount": y if any(f == "yocto" for f, *_ in parsed) else None}


class _Say:
    """The tier's `out` for a command line: every skipped / failed message is printed, never swallowed."""
    def __init__(self):
        self.lines = []

    def _p(self, kind, *a):
        msg = f"  {kind}: {a[2] if len(a) > 2 else a}"
        self.lines.append(msg)
        print(msg)

    def skipped(self, *a):
        # the tier reports a finished read through `skipped` too ("N row(s); X GB billed (dry run ...")
        self._p("READ" if len(a) > 2 and " billed (dry run" in str(a[2]) else "NOT RUN", *a)

    def fail(self, *a):
        self._p("FAILED", *a)

    def add(self, *a):
        pass


def _guarded_read(nb, client, sql, params, spec, st, say, what, cap, yes, out_lines, info: dict | None = None):
    """ONE read through the tier's guarded path: dry run; refused unless it fits what the month's budget leaves after
    the top-up reserve AND `cap`; without `yes` the dry run only. Then NearBigQuery._run (backfill=True, hard_cap=cap:
    the per-query cap, the budget and the reserve are judged again, the job is capped at its dry run, the bytes go on
    the ledger). Rows, or None with the reason printed."""
    def say_line(t):
        out_lines.append(t)
        print(t)
    est = nb._dry(client, sql, params, spec)
    month = str(dt.date.today())[:7]
    used = nb.month_used(st, month)                   # R41: the shared ledger (every writer's bytes)
    reserve, _rwhy = nb._reserve(spec, st)
    room = int(spec["monthly_budget_bytes"]) - used - (reserve or 0)
    fits = reserve is not None and est <= room and est <= cap
    if info is not None:                              # R33: the restate table's size and FITS column
        info.update(est=est, fits=fits)
    say_line(f"  {what}: dry run {est / 1e9:,.2f} GB (cap {cap / 1e9:,.0f} GB); {month} used {used / 1e9:,.1f} GB of "
             f"{int(spec['monthly_budget_bytes']) / 1e9:,.0f}, top-up reserve "
             + (f"{reserve / 1e9:,.1f} GB" if reserve is not None else "UNKNOWN (no top-up measured: refused)")
             + f", room {max(room, 0) / 1e9:,.1f} GB -> " + ("FITS" if fits else "DOES NOT FIT - refused"))
    if not yes:
        say_line("    (dry run only: add --yes to make the billed read)")
        return None
    if not fits:
        return None
    n0 = len(say.lines)
    rows = nb._run(client, what, sql, params, spec, st, say, "Near", backfill=True, hard_cap=cap)
    nb._save(st)                                      # the ledger carries the bytes billed
    out_lines.extend(say.lines[n0:])
    return rows


def _n(x) -> str:
    return "?" if x is None else f"{int(x):,}"


def _q(x) -> str:
    """A NEAR string from BigQuery, readable (thousands separators, 6 decimals)."""
    try:
        return f"{Decimal(str(x)):,.6f}"
    except (InvalidOperation, ValueError):
        return repr(x)


def summary_lines(summ: dict, held) -> list:
    """The day's figures from a 'summary' row: counts by format, NEAR by format, the new total the R32 query stores and
    the total the OLD query stored (SUM over yocto-parsable rows only), beside what the state holds."""
    n_u = int(summ.get("n_unparsed") or 0)
    y, s = Decimal(str(summ.get("near_yocto") or 0)), Decimal(str(summ.get("near_display") or 0))
    nb = int(summ.get("n_below_0001") or 0)
    new = (f"{y + s:,.6f} NEAR" if n_u == 0 else
           f"NO native row ({n_u:,} row(s) in neither format: a named hole, never 0)")
    old = (f"{y:,.6f} NEAR (yocto rows only)" if int(summ.get("n_yocto") or 0) else
           "NULL (no yocto row: stored 'None' before R30; no row at all under R30's guard)")
    if int(summ.get("n_yocto") or 0) and int(summ.get("n_display") or 0) + nb + n_u:
        old += " - under R30's guard the day had NO row (display rows count as unparsed)"
    return [
        f"    rows {_n(summ.get('n'))}: yocto {_n(summ.get('n_yocto'))}, display {_n(summ.get('n_display'))} (of which "
        f"'0 NEAR' {_n(summ.get('n_zero_display'))}), '<0.001 NEAR' {nb:,}, neither {n_u:,}",
        f"    NEAR from yocto rows   {_q(y)}",
        f"    NEAR from display rows {_q(s)}  (rounded as shown: at most {_q(summ.get('round_max'))} NEAR off in all)",
        f"    '<0.001 NEAR' rows counted 0: at most {nb:,} x 0.001 = {Decimal(nb) * Decimal('0.001'):,.3f} NEAR more",
        f"    NEW day total (R32): {new}",
        f"    OLD query's total:   {old}",
        f"    held in the state:   {held}"]


def _held(st: dict, d) -> str:
    h = (st.get("days") or {}).get(str(d))
    return "(day not in state)" if h is None else (repr(h["NEAR"]) if "NEAR" in h else "(no native-NEAR row)")


SAMPLE_CAP_BYTES = 10_000_000_000          # a day's native leg dry-runs at about 6.6 GB; anything over 10 GB is refused
DETAIL_CAP_BYTES = 30_000_000_000          # R32 row dump: every column of the day's receipt_actions partition


def cmd_probe_sample(sample: str, control: str, yes: bool, detail: bool = True) -> int:
    """R31, extended R32: per day ONE BILLED read of the native leg's matched rows through the production parse
    (counts and NEAR by format, the old and new day totals, the 10 largest display strings, the strings in neither
    format) and - unless --no-detail - ONE more read dumping sample rows whole (DETAIL_CAP_BYTES). Both through the
    tier's guarded path (_guarded_read). Without --yes only the dry runs are made. Printed and written to
    logs/near_probe_sample.txt."""
    config, nb, _p, spec = _near()
    from fetch.near_bigquery import _sql
    full = _sql(config.NEAR_P2P_HISTORY["sql"])
    sql, dsql = sample_sql(full), detail_sql(full)
    days = [_day(sample), _day(control)]
    if None in days:
        print("probe --sample / --control: expected YYYY-MM-DD")
        return 2
    out_lines = [f"NEAR P2P PROBE SAMPLE - {days[0]} (sample) and {days[1]} (control): the native leg's matched TRANSFER "
                 f"rows by deposit format (R32 parse), old vs new day totals"
                 + ("; sample rows dumped whole" if detail else "")]
    print(out_lines[0])
    client, why = nb._client(spec)
    if client is None:
        print(f"  NOT RUN - {why}")
        return 2
    nb._guard_sql(sql, spec)
    nb._guard_sql(dsql, spec)
    st = nb._load()
    st.setdefault("ledger", {})
    say = _Say()

    def put(t):
        out_lines.append(t)
        print(t)
    for d in days:
        params = {"d0": d, "d1": d}
        rows = _guarded_read(nb, client, sql, params, spec, st, say, f"probe sample {d}", SAMPLE_CAP_BYTES, yes,
                             out_lines)
        if rows is not None:
            summ = next((r for r in rows if r.get("kind") == "summary"), {})
            for t in summary_lines(summ, _held(st, d)):
                put(t)
            top = [r for r in rows if r.get("kind") == "display_top"]
            if top:
                put(f"    the {len(top)} largest display strings (count, raw):")
                for r in top:
                    put(f"      {int(r['n']):>9,}  {r['raw']!r}")
            bad = [r for r in rows if r.get("kind") == "unparsed"]
            if bad:
                put(f"    the {len(bad)} most common strings in NEITHER format (count, raw) - each makes the day a hole:")
                for r in bad:
                    put(f"      {int(r['n']):>9,}  {r['raw']!r}")
        if not detail:
            continue
        drows = _guarded_read(nb, client, dsql, params, spec, st, say, f"probe sample rows {d}", DETAIL_CAP_BYTES,
                              yes, out_lines)
        for r in drows or []:
            put(f"    [{r.get('fmt')}] deposit {r.get('dep')!r}")
            put(f"      args: {r.get('args_full')}")
            put(f"      row:  {r.get('row_json')}")
    path = ROOT / "logs" / "near_probe_sample.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    print(f"  written to {path}")
    return 0


def scan_days(spec: str) -> list:
    """'2026-01-15,2026-02-05' -> dates, sorted, no repeats. ValueError on a bad day."""
    out = []
    for x in (s.strip() for s in spec.split(",") if s.strip()):
        d = _day(x)
        if d is None:
            raise ValueError(f"--scan: {x!r} is not YYYY-MM-DD")
        out.append(d)
    return sorted(set(out))


def cmd_probe_scan(spec_days: str, yes: bool) -> int:
    """R32: per listed day ONE guarded billed read (the 'summary' row of sample_sql, lists=False; SAMPLE_CAP_BYTES, the
    month's room after the top-up reserve) - rows and NEAR by format, the new and the old day total beside what the
    state holds. Without --yes only the dry runs. Printed and written to logs/near_probe_scan.txt. Writes no stored
    data (the ledger only)."""
    config, nb, _p, spec = _near()
    from fetch.near_bigquery import _sql
    sql = sample_sql(_sql(config.NEAR_P2P_HISTORY["sql"]), lists=False)
    try:
        days = scan_days(spec_days)
    except ValueError as e:
        print(str(e))
        return 2
    out_lines = [f"NEAR P2P PROBE SCAN - {len(days)} day(s): native TRANSFER rows and NEAR by deposit format (R32 "
                 f"parse); the new day total, the old query's, the state's"]
    print(out_lines[0])
    client, why = nb._client(spec)
    if client is None:
        print(f"  NOT RUN - {why}")
        return 2
    nb._guard_sql(sql, spec)
    st = nb._load()
    st.setdefault("ledger", {})
    say = _Say()
    table = []
    for d in days:
        rows = _guarded_read(nb, client, sql, {"d0": d, "d1": d}, spec, st, say, f"probe scan {d}", SAMPLE_CAP_BYTES,
                             yes, out_lines)
        if rows is None:
            continue
        summ = next((r for r in rows if r.get("kind") == "summary"), {})
        for t in summary_lines(summ, _held(st, d)):
            out_lines.append(t)
            print(t)
        y, s = Decimal(str(summ.get("near_yocto") or 0)), Decimal(str(summ.get("near_display") or 0))
        table.append((d, summ, y, s))
    if table:
        hdr = (f"  {'day':<12}{'rows':>10}{'yocto':>9}{'display':>9}{'<0.001':>8}{'neither':>8}{'NEAR yocto':>18}"
               f"{'NEAR display':>18}{'display share':>14}")
        out_lines += ["", hdr]
        print("\n" + hdr)
        for d, summ, y, s in table:
            share = f"{s / (y + s):.1%}" if (y + s) else "-"
            t = (f"  {str(d):<12}{_n(summ.get('n')):>10}{_n(summ.get('n_yocto')):>9}{_n(summ.get('n_display')):>9}"
                 f"{_n(summ.get('n_below_0001')):>8}{_n(summ.get('n_unparsed')):>8}{y:>18,.3f}{s:>18,.3f}{share:>14}")
            out_lines.append(t)
            print(t)
    path = ROOT / "logs" / "near_probe_scan.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    print(f"  written to {path}")
    return 0


# ----- restate (R33: display-format deposits re-read) -----------------------------------------------------------------
RESTATE_ID = "R33"
RESTATE_CAP_BYTES = SAMPLE_CAP_BYTES       # the whole P2P query for ONE day dry-runs at about 7.5 GB; over 10 GB refused
RESTATE_REL_TOL = Decimal("1e-9")


def _dec(x):
    """A held amount as a finite Decimal, or None (the string 'None', a missing or unreadable amount)."""
    try:
        v = Decimal(str(x))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return v if v.is_finite() else None


def same_read(old: dict | None, new: dict) -> bool:
    """The re-read day equals what the state holds: the same token set, native NEAR within RESTATE_REL_TOL (relative)
    and every other token's raw amount exactly. An unreadable or missing native amount is never 'the same'."""
    from fetch.near_bigquery import NATIVE
    if not old or NATIVE not in old or NATIVE not in new or set(old) != set(new):
        return False
    o, n = _dec(old[NATIVE]), _dec(new[NATIVE])
    if o is None or n is None or abs(n - o) > RESTATE_REL_TOL * max(abs(o), abs(n)):
        return False
    return all(_dec(old[t]) is not None and _dec(old[t]) == _dec(new[t]) for t in new if t != NATIVE)


def restate_action(old: dict | None, new: dict, stored_row) -> str:
    """hole: the re-read has no native-NEAR row (unknown, never 0: nothing changes). unchanged: the same read and the
    store holds the day. stored: the store holds no value for the day. restated: the store holds one and the read
    differs (a declared revision)."""
    from fetch.near_bigquery import NATIVE
    if NATIVE not in new:
        return "hole"
    if stored_row is not None and same_read(old, new):
        return "unchanged"
    return "restated" if stored_row is not None else "stored"


def _near_txt(x) -> str:
    v = _dec(x)
    return "none held" if v is None else f"{v:,.2f}"


def _gb(b) -> str:
    return "?" if b is None else f"{b / 1e9:,.2f}"


def restate_label(old: dict | None, new: dict, fmt: dict | None) -> str:
    """The source-label tag of a restated day (NearBigQuery._value adds it in brackets from st['restated'])."""
    from fetch.near_bigquery import NATIVE
    why = ("display-format deposits" if fmt and (fmt.get("n_display") or fmt.get("n_below_0001"))
           else "re-read, no display-format deposit")
    return (f"restated {RESTATE_ID}: old {_near_txt((old or {}).get(NATIVE))} -> new {_near_txt(new.get(NATIVE))} "
            f"NEAR; {why}")


def _share(fmt: dict | None) -> str:
    if not fmt:
        return "-"
    y, s = _dec(fmt.get("near_yocto")) or Decimal(0), _dec(fmt.get("near_display")) or Decimal(0)
    return f"{s / (y + s):.1%}" if (y + s) else "-"


def write_restated(con, project: str, metric: str, frame, days: dict, run_id: str) -> list:
    """ONE transaction: for every valued day of `frame` in `days` ({day: action}), every stored row of project/metric
    dated that day (whatever its time part or source) is deleted and logged (console, Run Log), then the new row is
    inserted - one value per day remains. Returns the lines logged."""
    from store import utcnow
    from fetch.base import safe_source, safe_text
    lines, now = [], utcnow()

    def log_line(line):
        lines.append(line)
        con.execute("INSERT INTO run_log(run_id, ts, source, tier, project, rows, status, message) "
                    "VALUES (?,?,?,?,?,?,?,?)", (run_id, now, f"restate:{RESTATE_ID}", None, project, 1, "ok",
                                                 safe_text(line)[:2000]))
    with con:
        for r in frame.itertuples(index=False):
            d = str(r.date)[:10]
            if d not in days:
                continue
            for od, ov, osrc in con.execute("SELECT date, value, source FROM metrics WHERE project=? AND metric=? "
                                            "AND substr(date, 1, 10)=?", (project, metric, d)).fetchall():
                log_line(f"RESTATE {RESTATE_ID}: removed {project} / {metric} {od} "
                         f"{'NULL' if ov is None else f'{float(ov):,.2f}'} ({osrc}) - replaced by the re-read")
            con.execute("DELETE FROM metrics WHERE project=? AND metric=? AND substr(date, 1, 10)=?",
                        (project, metric, d))
            tier = None if r.tier is None or (isinstance(r.tier, float) and math.isnan(r.tier)) else int(r.tier)
            con.execute("INSERT INTO metrics(date, project, metric, value, source, tier, fetched_at) "
                        "VALUES (?,?,?,?,?,?,?)", (d, project, metric, float(r.value), safe_source(str(r.source)), tier, now))
            log_line(f"RESTATE {RESTATE_ID}: {days[d]} {project} / {metric} {d} {float(r.value):,.2f} ({r.source})")
    return lines


def cmd_restate(db: Path, d_from: str, d_to: str, yes: bool, ctx=None) -> int:
    """R33: re-read NEAR's P2P days d_from..d_to with the R32 dual-format parse. Per day ONE guarded billed read of the
    whole P2P query (native + the state's token list; dry run first; NearBigQuery._run with backfill=True, so the
    month's room after the top-up reserve applies, and hard_cap RESTATE_CAP_BYTES; refused if it does not fit; bytes
    on the ledger). Without --yes: the dry runs only, per day size and FITS / DOES NOT FIT. With --yes, in the same
    pass: the state's day (st['days'] + st['native_fmt']) and the store's p2p_transfer_volume_usd, valued by the tier's
    own path (NearBigQuery.value_only over those days only): a hole is stored fresh; a stored day whose re-read differs
    is RESTATED (st['restated'], the register NearBigQuery._value tags every later valuation from; the old row deleted,
    logged, in the same transaction as the new one); an unchanged day is left alone. A day whose re-read has no
    native-NEAR row stays a hole (unknown, never 0). Table printed and written to logs/near_restate.txt.
    `ctx` = (config, nb, project, spec, client) for an offline check; else the real adapter and Jake's login."""
    config, nb, p, spec = ctx[:4] if ctx else _near()
    from fetch.base import FetchOutput
    from fetch.near_bigquery import NATIVE, _sql, native_fmt
    d0, d1 = _day(d_from), _day(d_to)
    if d0 is None or d1 is None or d1 < d0:
        print("restate: expected --from YYYY-MM-DD --to YYYY-MM-DD (from <= to)")
        return 2
    days = _days(d0, d1)
    metric = config.NEAR_P2P_HISTORY["metric"]
    out_lines = [f"NEAR P2P RESTATE {RESTATE_ID} - {d0}..{d1} ({len(days)} day(s)): ONE guarded read a day of the whole "
                 f"P2P query (R32 dual-format parse); " + ("state and store updated" if yes else "DRY RUNS ONLY")]
    print(out_lines[0])
    client, why = (ctx[4], None) if ctx else nb._client(spec)
    if client is None:
        print(f"  NOT RUN - {why}")
        return 2
    sql = _sql(config.NEAR_P2P_HISTORY["sql"])
    nb._guard_sql(sql, spec)
    st = nb._load()
    st.setdefault("ledger", {})
    st.setdefault("days", {})
    toks = list((st.get("tokens") or {}).get("list") or [])
    if not toks:
        print("  NOT RUN - no token census in the state (the daily run's P2P read makes it): the ft leg needs it")
        return 2
    import contextlib
    with contextlib.ExitStack() as es:
        if yes:                                        # a writer of the store: one at a time (storelock, runlock)
            import storelock
            from runlock import RunLock
            es.enter_context(storelock.hold(f"near_p2p_history restate {d0}..{d1}", path=storelock.lock_path(db)))
            es.enter_context(RunLock(db, f"near_p2p_history restate {d0}..{d1}"))
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            stored = _store_days(con, "Near", metric)
        finally:
            con.close()
        say, table, touched = _Say(), [], {}
        for d in days:
            k = str(d)
            info: dict = {}
            old = st["days"].get(k)
            old = dict(old) if old is not None else None
            rows = _guarded_read(nb, client, sql, {"d0": d, "d1": d, "tokens": toks}, spec, st, say,
                                 f"p2p restate {d}", RESTATE_CAP_BYTES, yes, out_lines, info)
            rec = {"day": k, "est": info.get("est"), "old": (old or {}).get(NATIVE)}
            if rows is None:
                rec["action"] = (("dry run: " + ("FITS" if info.get("fits") else "DOES NOT FIT")) if not yes else
                                 "refused: does not fit" if not info.get("fits") else "refused: the read failed or was held")
                table.append(rec)
                continue
            got, fmt, outside = {}, None, []
            for r in rows:
                rd = str(_day(str(r["day"])[:10]))
                if rd != k:
                    outside.append(rd)
                    continue
                got[r["token"]] = str(r["amount"])
                fmt = native_fmt(r) or fmt
            rec.update(new=got.get(NATIVE), n=(fmt or {}).get("n"), share=_share(fmt))
            if outside:
                rec["action"] = f"refused: {len(outside)} row(s) outside the day, nothing kept"
                table.append(rec)
                continue
            act = restate_action(old, got, stored.get(k))
            rec["action"] = act if act != "hole" else "hole: no native-NEAR row (unknown, never 0), nothing changed"
            if act in ("stored", "restated"):
                st["days"][k] = got
                if fmt is not None:
                    st.setdefault("native_fmt", {})[k] = fmt
                else:
                    st.setdefault("native_fmt", {}).pop(k, None)
                if act == "restated":
                    st.setdefault("restated", {})[k] = {
                        "id": RESTATE_ID, "on": str(_today()), "old_near": (old or {}).get(NATIVE),
                        "new_near": got.get(NATIVE), "old_stored_usd": stored[k][0], "old_source": stored[k][1],
                        "label": restate_label(old, got, fmt)}
                nb._save(st)
                touched[k] = act
            table.append(rec)
        # the valuation: the tier's own path (value_only -> _value) over the touched days only, then ONE transaction
        log_lines = []
        if touched:
            from store import Store
            store = Store(db)
            try:
                nb.stored_long = store.load_long()
                out = FetchOutput()
                nb.value_only([p], out, days=set(touched))
                frame = out.frame()
                run_id = f"restate-{RESTATE_ID}-{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}"
                log_lines = write_restated(store.conn, "Near", metric, frame, touched, run_id)
                valued = {str(x)[:10] for x in frame["date"]} if not frame.empty else set()
            finally:
                store.conn.close()
            unv = nb._load().get("unvalued") or {}
            for rec in table:
                if rec["day"] in touched and rec["day"] not in valued:
                    rec["action"] += " - state updated, NOT stored: " + str(unv.get(rec["day"], "not valued"))[:90]
    for t in log_lines:
        out_lines.append("  " + t)
        print("  " + t)
    hdr = f"  {'day':<12}{'GB':>7}{'rows':>10}{'display':>9}{'old NEAR':>20}{'new NEAR':>20}  action"
    out_lines += ["", hdr]
    print("\n" + hdr)
    for r in table:
        t = (f"  {r['day']:<12}{_gb(r['est']):>7}{_n(r.get('n')):>10}{r.get('share', '-'):>9}{_near_txt(r['old']):>20}"
             f"{(_near_txt(r['new']) if 'new' in r else '-'):>20}  {r['action']}")
        out_lines.append(t)
        print(t)
    path = ROOT / "logs" / "near_restate.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    print(f"  written to {path}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=("plan", "dry-run", "run", "gaps", "probe", "restate", "ledger", "coverage"))
    ap.add_argument("--from", dest="d_from", default="2026-02-06", help="restate: first day (R33)")
    ap.add_argument("--to", dest="d_to", default="2026-02-28", help="restate: last day (R33)")
    ap.add_argument("--days", default="2026-02-14..2026-02-18", help="probe: YYYY-MM-DD..YYYY-MM-DD (dry runs only)")
    ap.add_argument("--sample", default=None, help="probe: ONE billed read of this day's native rows (R31)")
    ap.add_argument("--control", default="2026-02-19", help="probe --sample: the control day read the same way")
    ap.add_argument("--yes", action="store_true", help="probe --sample / --scan, restate: make the billed reads (else dry runs only)")
    ap.add_argument("--no-detail", action="store_true", help="probe --sample: skip the whole-row dump (its own read)")
    ap.add_argument("--scan", default=None, help="probe: DAY,DAY,... ONE guarded billed read per day (R32): rows and "
                                                 "NEAR by deposit format, old vs new day total")
    ap.add_argument("--chunks-per-month", type=int, default=None, help="plan: show this schedule only")
    ap.add_argument("--fit", action="store_true", help="plan: R38, as many chunks a month as fit, back to the floor")
    ap.add_argument("--used-gb", type=float, default=None,
                    help="plan --fit: this month's ledger use so far (default: the state's ledger)")
    ap.add_argument("--db", default=str(ROOT / "metrics.db"))
    ap.add_argument("--dry-run", action="store_true", dest="gaps_dry",
                    help="gaps: also BigQuery-dry-run each missing range (free; needs Jake's login)")
    a = ap.parse_args(argv)
    if a.mode == "probe":
        if a.scan:
            return cmd_probe_scan(a.scan, a.yes)
        if a.sample:
            return cmd_probe_sample(a.sample, a.control, a.yes, detail=not a.no_detail)
        return cmd_probe(a.days)
    if a.mode == "restate":
        return cmd_restate(Path(a.db), a.d_from, a.d_to, a.yes)
    if a.mode == "gaps":
        return cmd_gaps(Path(a.db), a.gaps_dry)
    if a.mode == "ledger":
        return cmd_ledger()
    if a.mode == "coverage":
        return cmd_coverage(Path(a.db))
    if a.mode == "plan":
        return cmd_plan(a.chunks_per_month, fit=a.fit, used_gb=a.used_gb)
    if a.mode == "dry-run":
        return cmd_dry_run()
    return cmd_run(Path(a.db), explicit=True)


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    sys.exit(main())
