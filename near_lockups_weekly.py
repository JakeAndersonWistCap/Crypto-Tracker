#!/usr/bin/env python3
"""
near_lockups_weekly.py — NEAR's lockup contracts (LOCKED, its staked part, still unvested), refreshed weekly (Jake,
2026-10-11, C on 5b87610; the rule as final, 2026-11-17/18).

JAKE'S RULE (final): locked NEAR that its lockup has STAKED is earning — it counts as CIRCULATING, off the free float
(it is inside the validators' stake). Only IDLE locked NEAR (locked, not staked, earning nothing) is OUT of circulating.
So the circulating the ratios use for NEAR is total supply − (LOCKED − LOCKED and STAKED), all from ONE read of every
live *.lockup.near at one block (check_offline_items.near_lockups: the contracts' own getters,
near/core-contracts@1b0436c9 lockup/src/getters.rs; build_workbook._near_lockup_views applies it — R10.B3b; a read
without the staked part leaves all of LOCKED out and says so). Released-not-withdrawn stays in. It runs once a week:

    python near_lockups_weekly.py                  read and store when the last stored read is 7+ days old (else says so)
    python near_lockups_weekly.py --force          read and store now
    python near_lockups_weekly.py --every-days 8   daily_run.ps1's FALLBACK (D3-2): only when the last read is 8+ days
                                                   old — the "Crypto-Tracker NEAR lockups" task runs it each Sunday

ONE READ AT A TIME (D3-2): a lock file (LogCache root near-lockups.lock: PID and start time) — a second copy finds a live
lock and exits 0 saying so; a lock older than LOCK_MAX_H hours, or whose process is gone, is taken over.

Stores near_lockup_unvested_tokens, near_lockup_locked_tokens and near_lockup_locked_staked_tokens (the staked part,
only when every lockup of the read carried it) at the PINNED BLOCK's UTC date (source names the block). NOTHING IS
STORED when a lockup could not be READ (a network or RPC failure) — never a partial total.

RESUMABLE (Round D2-8, Jake 2026-10-26 — the 10-26 run read 1,367 of 1,956 in ~2.5 h, 673 unreadable after HTTP 429s
and near.org errors, and stored nothing): every lockup is read at ONE pinned block and its result kept (LogCache root
near-lockups-read.json); a rerun within NEAR_LOCKUP_PIN_MAX_H (48 h) — while the RPC still serves that block — reads
only the lockups still missing, at the same block. R45e lane F: after that, and up to NEAR_LOCKUP_PIN_ARCHIVAL_MAX_H
(7 days), it continues at the same block on the archival endpoints, so the daily fallback's 60-minute slices add up. Calls go through one pacer over rpc.mainnet.fastnear.com and
rpc.mainnet.near.org that honours HTTP 429 / Retry-After (check_offline_items.NEAR_PACER); 4 lockups in flight.
Expected (measured 2026-10-26, D2-8a): ~12,700 calls, ~80 min when neither endpoint throttles, plus ~7 min for the
NearBlocks list (cached a day). Its progress lines (every 100 lockups) reach the daily log as printed. A lockup whose
OWN getter fails inside the contract ("wasm execution failed": the same answer every time, 1 of 1,960 on Jake's
2026-10-11 run) is not a read failure: it is counted, named by count in the log, and left out. A read entered by hand
(manual_overrides.csv, e.g. Jake's 2026-10-11 15:50 totals) counts as the last read. Aggregates only; no account named.
windows/daily_run.ps1 calls it after the run; build_workbook._near_lockup_views applies it. NearBlocks' total −
circulating (fetch/nearblocks.py, daily) is the cross-check.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys

import pandas as pd

METRICS = ("near_lockup_unvested_tokens", "near_lockup_locked_tokens")
STAKED_METRIC = "near_lockup_locked_staked_tokens"   # R10.B3b: Σ min(locked, staked) per lockup — the same read
EVERY_DAYS = 7
LOCK_MAX_H = 6


CONTRACT_FAULT = "wasm execution failed"


def last_read(db: str, overrides_csv: str | None = None) -> pd.Timestamp | None:
    """The newest stored read — the metrics table, the manual_overrides table, or manual_overrides.csv (loaded into the
    store on the next run)."""
    dates = []
    try:
        con = sqlite3.connect(db)
        try:
            for q in ("SELECT MAX(date) FROM metrics WHERE project='Near' AND metric=?",
                      "SELECT MAX(date) FROM manual_overrides WHERE project='Near' AND metric=?"):
                try:
                    row = con.execute(q, (METRICS[0],)).fetchone()
                    if row and row[0]:
                        dates.append(pd.Timestamp(row[0]))
                except sqlite3.Error:
                    pass
        finally:
            con.close()
    except sqlite3.Error:
        pass
    if overrides_csv:
        try:
            df = pd.read_csv(overrides_csv, dtype=str, comment="#").fillna("")
            hit = df[(df["project"].str.strip() == "Near") & (df["metric"].str.strip() == METRICS[0])]
            dates += [pd.Timestamp(d) for d in hit["date"] if d]
        except (OSError, ValueError, KeyError):
            pass
    return max(dates) if dates else None


def read_failures(got: dict) -> int:
    """Lockups that could not be READ (not those whose own getter fails inside the contract)."""
    errs = got.get("errors") or {}
    if not errs:
        return int(got.get("unreadable") or 0)
    return sum(n for why, n in errs.items() if CONTRACT_FAULT not in why)


def rows_for(got: dict, day: pd.Timestamp) -> pd.DataFrame:
    """The two stored rows for one read (got: check_offline_items.near_lockups' totals)."""
    src = f"near_rpc:lockups@{got['height']}"
    from fetch.base import tidy
    rows = [tidy([(day, float(got["unvested"]))], "Near", METRICS[0], src, 2),
            tidy([(day, float(got["locked"]))], "Near", METRICS[1], src, 2)]
    # R10.B3b: the staked part of LOCKED, only when every lockup of the read carried it (never a partial sum, never 0
    # for unknown) and never above LOCKED
    stk = got.get("locked_staked")
    if stk is not None and 0 <= float(stk) <= float(got["locked"]):
        rows.append(tidy([(day, float(stk))], "Near", STAKED_METRIC, src, 2))
    return pd.concat(rows, ignore_index=True)


def read_day(got: dict, fallback: pd.Timestamp) -> pd.Timestamp:
    """The UTC date of the pinned block (a resumed read is dated at its block, not at the day it finished)."""
    ts = int(got.get("block_ts") or 0)
    return pd.Timestamp(ts, unit="ns").normalize() if ts else fallback


def pin_expiry(got: dict) -> str:
    import check_offline_items as coi
    try:
        # R45e lane F: was NEAR_LOCKUP_PIN_MAX_H (48 h); a pin past the live nodes continues on the archival ones
        t = coi.lockup_pin_utc(got["pinned_at"]) + pd.Timedelta(
            hours=coi.NEAR_LOCKUP_PIN_ARCHIVAL_MAX_H)
        return f"{t:%Y-%m-%d %H:%M} UTC"
    except (KeyError, ValueError, TypeError):
        return f"{coi.NEAR_LOCKUP_PIN_ARCHIVAL_MAX_H} h from the pin"


def _pid_alive(pid: int) -> bool:
    import os
    if pid <= 0:
        return False
    if os.name == "nt":                                   # Windows: os.kill(pid, 0) would terminate it
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)     # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(h)
        return bool(ok) and code.value == 259             # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def take_lock(path, now=None) -> str:
    """'' when this process holds the read lock, else why another read holds it (D3-2)."""
    import json
    import os
    now = now or pd.Timestamp.now(tz="UTC").tz_localize(None)
    try:
        held = json.loads(path.read_text())
        since = pd.Timestamp(held["since"])
        if _pid_alive(int(held["pid"])) and (now - since) < pd.Timedelta(hours=LOCK_MAX_H) and int(held["pid"]) != os.getpid():
            return f"another lockup read (PID {held['pid']}) has held the lock since {since:%Y-%m-%d %H:%M} UTC"
    except (OSError, ValueError, KeyError, TypeError):
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"pid": os.getpid(), "since": str(now.floor("s"))}))
    return ""


def release_lock(path) -> None:
    import json
    import os
    try:
        if int(json.loads(path.read_text())["pid"]) == os.getpid():
            path.unlink()
    except (OSError, ValueError, KeyError, TypeError):
        pass


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--every-days", type=int, default=EVERY_DAYS,
                    help="read only when the last stored read is at least this many days old (default 7; daily_run's "
                         "fallback passes 8)")
    a = ap.parse_args(argv)
    import store as store_mod
    from pathlib import Path
    prev = last_read(store_mod.DB_PATH, str(Path(__file__).resolve().parent / "manual_overrides.csv"))
    today = pd.Timestamp.now(tz="UTC").normalize().tz_localize(None)
    every = max(1, int(a.every_days))
    import check_offline_items as coi
    # D4-1a: AN UNFINISHED READ IS RESUMED BY ANY RUN — the Sunday task or daily_run's step 2b — at its pin while the pin
    # is valid, whatever the age of the last stored read (Jake's run of 2026-10-26: a read cut short and the next Sunday
    # pinning anew would never complete)
    pending = coi.lockup_resumable()
    if pending:
        print(f"NEAR lockups: an unfinished read pinned at block {int(pending['height']):,} ({pending['pinned_at']}; "
              f"{len(pending.get('results') or {}):,} lockup(s) read there) — resuming it at the same block")
    elif prev is not None and not a.force and (today - prev).days < every:
        print(f"NEAR lockups: last read {prev.date()} ({(today - prev).days} day(s) ago) — next due "
              f"{(prev + pd.Timedelta(days=every)).date()}; nothing read")
        return 0
    from fetch.logcache import LogCache
    lock = LogCache().root / "near-lockups.lock"
    held = take_lock(lock)
    if held:
        print(f"NEAR lockups: {held} — nothing read by this copy")
        return 0
    try:
        return _read_and_store(store_mod, today)
    finally:
        release_lock(lock)


def _read_and_store(store_mod, today) -> int:
    import check_offline_items as coi
    import progress
    with progress.Heartbeat("near_lockups_weekly"):
        got = coi.near_lockups()
    if not got:
        print("NEAR lockups: no list or no block — nothing stored")
        return 1
    if read_failures(got):
        print(f"NEAR lockups: {read_failures(got):,} of {got['accounts']:,} lockup(s) not yet read at block "
              f"{got['height']:,} — NOTHING STORED (never a partial total). Progress is kept at that block: a rerun "
              f"(python near_lockups_weekly.py --force) before {pin_expiry(got)} reads only the rest; after that a new "
              f"block is pinned and the read starts over")
        return 1
    faults = int(got.get("unreadable") or 0)
    day = read_day(got, today)
    st = store_mod.Store(store_mod.DB_PATH)
    n = st.upsert(rows_for(got, day))
    print(f"NEAR lockups stored for {day.date()} at block {got['height']:,}: unvested {got['unvested']:,.0f}, "
          f"locked {got['locked']:,.0f} NEAR"
          + (f", of which staked by its lockup {got['locked_staked']:,.0f} (earning: in circulating, off the float); "
             f"idle {got['locked'] - got['locked_staked']:,.0f} (out of circulating)"
             if got.get("locked_staked") is not None
             else ", the staked part NOT formed (a lockup read without its staked deposit: all of LOCKED stays out "
                  "of circulating until a read carries it)")
          + f" ({got['read']:,} live lockups read; {n} row(s))"
          + (f"; {faults} lockup(s) whose own getter fails ({CONTRACT_FAULT}) left out" if faults else ""))
    return 0


if __name__ == "__main__":
    from fetch.base import install_redaction as _install_redaction   # R45k: no key reaches the run's log
    _install_redaction()
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    sys.exit(main())
