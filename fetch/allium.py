"""
fetch/allium.py — Solana's P2P transfer volume per UTC day from Allium (R44 lane AL, Jake 2026-12-08, item E.15).

WHY. Solana's A1 key is blocked: its P2P leg (p2p_transfer_volume_usd) is Artemis's CSV to 2026-08-25, and Artemis's
series stopped at the source. Jake opened an Allium account (Solana Foundation free institutional access applied for).

THE ROUTE (docs.allium.so, read 2026-12-08):
  * Explorer API, programmatic query workflow (/api/explorer/query-workflow): a saved query (POST /queries, which
    returns a query_id), then POST /queries/{query_id}/run-async {"parameters": {...}} -> {"run_id"}, poll
    GET /query-runs/{run_id}/status until success | failed | canceled, then GET /query-runs/{run_id}/results ->
    {"sql", "data": [rows], "meta"}. Header X-API-KEY. At most 250,000 rows a run (ours: one row a day).
  * The table: solana.assets.transfers (native SOL + SPL legacy + Token-2022, usd_amount per row; history backfilled
    from December 2020). The SQL and how it meets our P2P definition: sql/solana/allium_p2p_daily.sql.

THE KEY is ALLIUM_API_KEY from .env (token_metrics.py loads .env; the CLI below loads it too). It is never printed:
it travels only in the X-API-KEY header, and fetch.base.redact masks every *_KEY value at every sink. A missing key is
a SKIPPED line, never an error and never a 0.

THE GATE (Jake: "Don't move any frozen Solana cell until I've seen the test"). config.ALLIUM_SOLANA_P2P['approved'] is
None: the daily tier stores NOTHING and logs one SKIPPED line. The CLI's --dry-run is the test: it reads a window, prints
each day beside Artemis's stored value (the store opened read-only) and writes nothing to the store. The only file it
writes is .cache/allium/state.json (the saved query's id, so a rerun does not create another saved query).

UNKNOWN STAYS UNKNOWN. A day Allium returns no row for, a day whose last transfer is before 23:50 UTC (still landing),
a day with an unpriced native SOL transfer, or a day whose sums are not numbers is left out and named — never 0, never
carried from another day.

    python -m fetch.allium --check-key
    python -m fetch.allium --dry-run --from 2026-12-01 --to 2026-12-07 [--db metrics.db]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
import time
from pathlib import Path

import pandas as pd

import config

from .base import Http, HttpError, redact, tidy, today

log = logging.getLogger("token_metrics.fetch.allium")

SOURCE = "allium"
ROOT = Path(__file__).resolve().parent.parent
SQL_DIR = ROOT / "sql"
STATE = Path(os.environ.get("TOKEN_METRICS_ALLIUM_STATE", ROOT / ".cache" / "allium" / "state.json"))
TERMINAL = ("success", "failed", "canceled")
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def spec() -> dict:
    return config.ALLIUM_SOLANA_P2P


def api_key() -> str:
    return (os.environ.get(spec()["key_env"]) or "").strip()


def key_line(present: bool | None = None) -> str:
    """Whether the key is set (in the environment, or `present`) — never the key, its length or any part of it."""
    present = bool(api_key()) if present is None else present
    return (f"{spec()['key_env']} is set" if present
            else f"{spec()['key_env']} is NOT set (add it to .env; the reader skips until then)")


def sql_text() -> str:
    return (SQL_DIR / spec()["sql"]).read_text(encoding="utf-8")


def _num(v):
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f else None


def parse_days(rows: list[dict], d0: str, d1: str, complete_after: str | None = None) -> tuple[dict, dict, dict]:
    """(values {day: usd}, detail {day: row as read}, unknown {day: why}) for every day d0..d1.

    A day is a value only when its row is there, its native SOL leg is fully priced, both legs are numbers and its last
    transfer is at or after `complete_after` (UTC) — otherwise it is unknown, with the reason."""
    complete_after = complete_after or spec()["complete_after"]
    got: dict = {}
    for r in rows or ():
        r = {str(k).lower(): v for k, v in (r or {}).items()}
        day = str(r.get("day") or "")[:10]
        if _ISO.match(day):
            got[day] = r
    values, detail, unknown = {}, {}, {}
    for d in pd.date_range(d0, d1, freq="D"):
        day = str(d.date())
        r = got.get(day)
        if r is None:
            unknown[day] = "no row from Allium for the day"
            continue
        sol, spl = _num(r.get("sol_usd")), _num(r.get("spl_usd"))
        n_sol_unpriced = _num(r.get("n_sol_unpriced")) or 0
        last = str(r.get("last_ts") or "")
        detail[day] = {"sol_usd": sol, "spl_usd": spl, "n_sol": _num(r.get("n_sol")), "n_spl": _num(r.get("n_spl")),
                       "n_sol_unpriced": n_sol_unpriced, "n_spl_left_out": _num(r.get("n_spl_left_out")),
                       "last_ts": last}
        if sol is None or spl is None:
            unknown[day] = f"a leg is not a number (sol_usd={r.get('sol_usd')!r}, spl_usd={r.get('spl_usd')!r})"
        elif n_sol_unpriced:
            unknown[day] = f"{int(n_sol_unpriced)} native SOL transfer(s) without a USD price"
        elif not last or last.replace("T", " ")[11:19] < complete_after or last[:10] != day:
            unknown[day] = f"incomplete: last transfer {last or 'none'} is before {complete_after} UTC"
        elif sol < 0 or spl < 0:
            unknown[day] = "a negative sum"
        else:
            values[day] = sol + spl
    return values, detail, unknown


def pieces(days: list[str], chunk_days: int) -> list[tuple[str, str]]:
    """Consecutive runs of the given days (sorted), each cut to at most chunk_days days, oldest first."""
    out: list = []
    for d in sorted(pd.Timestamp(x) for x in set(days)):
        if out and d - out[-1][1] == pd.Timedelta(days=1) and (out[-1][1] - out[-1][0]).days + 1 < chunk_days:
            out[-1] = (out[-1][0], d)
        else:
            out.append((d, d))
    return [(str(a.date()), str(b.date())) for a, b in out]


class AlliumError(RuntimeError):
    pass


class AlliumSolanaP2P:
    """The reader. run() is the daily tier (gated); read() is one window, used by run() and by the CLI's dry run."""

    def __init__(self, stored_long=None, http: Http | None = None, key: str | None = None,
                 state_path: Path | None = None, sleep=time.sleep, clock=time.monotonic):
        self.stored_long = stored_long
        self.http = http or Http(min_interval=0.5, retries=3)
        self.key = api_key() if key is None else key.strip()
        self.state_path = Path(state_path) if state_path else STATE
        self._sleep, self._clock = sleep, clock

    # --- the HTTP calls ------------------------------------------------------------------------
    def _headers(self) -> dict:
        return {"X-API-KEY": self.key, "User-Agent": spec()["user_agent"], "Content-Type": "application/json"}

    def _load(self) -> dict:
        try:
            return json.loads(self.state_path.read_text())
        except (OSError, ValueError):
            return {}

    def _save(self, st: dict) -> None:
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            self.state_path.write_text(json.dumps(st, indent=2, sort_keys=True))
        except OSError as e:
            log.warning("allium: could not save %s: %s", self.state_path, e)

    def query_id(self) -> str:
        """The saved query holding sql/solana/allium_p2p_daily.sql: ALLIUM_P2P_QUERY_ID from .env, else the one this
        reader created for the SAME SQL text (.cache/allium/state.json), else created now (POST /queries)."""
        env = (os.environ.get(spec()["query_id_env"]) or "").strip()
        if env:
            return env
        sql = sql_text()
        digest = hashlib.sha256(sql.encode("utf-8")).hexdigest()
        st = self._load()
        if st.get("sql_sha256") == digest and st.get("query_id"):
            return str(st["query_id"])
        j = self.http.post(f"{spec()['api']}/queries", {
            "title": spec()["query_title"],
            "config": {"sql": sql, "limit": spec()["row_limit"], "parameters": {"d0": "2026-08-26", "d1": "2026-08-26"}}},
            headers=self._headers())
        qid = (j.get("query_id") or j.get("id")) if isinstance(j, dict) else None
        if not qid:
            raise AlliumError(f"create query: no query_id in the answer ({redact(str(j)[:200])})")
        self._save({**st, "query_id": str(qid), "sql_sha256": digest, "created_on": str(today().date())})
        return str(qid)

    def run_sql(self, d0: str, d1: str) -> list[dict]:
        """One run of the saved query for d0..d1 (inclusive); the result rows. Raises AlliumError on a failed,
        cancelled or overlong run (an overlong run is cancelled)."""
        if not (_ISO.match(d0) and _ISO.match(d1)) or d0 > d1:
            raise AlliumError(f"bad window {d0!r}..{d1!r}")
        base, qid = spec()["api"], self.query_id()
        j = self.http.post(f"{base}/queries/{qid}/run-async",
                           {"parameters": {"d0": d0, "d1": d1}, "run_config": {"limit": spec()["row_limit"]}},
                           headers=self._headers())
        run_id = (j or {}).get("run_id") if isinstance(j, dict) else None
        if not run_id:
            raise AlliumError(f"run-async: no run_id in the answer ({redact(str(j)[:200])})")
        t0, status = self._clock(), None
        while True:
            s = self.http.get(f"{base}/query-runs/{run_id}/status", headers=self._headers())
            status = (s.get("status") if isinstance(s, dict) else s)
            status = str(status or "").lower()
            if status in TERMINAL:
                break
            if self._clock() - t0 > float(spec()["run_timeout_s"]):
                try:
                    self.http.post(f"{base}/query-runs/{run_id}/cancel", {}, headers=self._headers())
                except Exception as e:  # noqa: BLE001 — the run is abandoned either way
                    log.warning("allium: cancel of an overlong run failed: %s", e)
                raise AlliumError(f"run for {d0}..{d1} not finished after {spec()['run_timeout_s']:.0f}s "
                                  f"(last status {status or 'none'}) — cancelled; the days stay unknown")
            self._sleep(float(spec()["poll_s"]))
        if status != "success":
            raise AlliumError(f"run for {d0}..{d1} ended {status}; the days stay unknown")
        res = self.http.get(f"{base}/query-runs/{run_id}/results", headers=self._headers())
        data = res.get("data") if isinstance(res, dict) else None
        if not isinstance(data, list):
            raise AlliumError(f"results for {d0}..{d1}: no data list in the answer")
        return data

    def read(self, d0: str, d1: str) -> tuple[dict, dict, dict, int]:
        """(values, detail, unknown, rows returned) for d0..d1 — one query run."""
        rows = self.run_sql(d0, d1)
        values, detail, unknown = parse_days(rows, d0, d1)
        return values, detail, unknown, len(rows)

    # --- the daily tier ------------------------------------------------------------------------
    def held_days(self) -> set:
        """Days the store already holds from THIS source (by its measuring point)."""
        df = self.stored_long
        if df is None or getattr(df, "empty", True):
            return set()
        s = spec()
        g = df[(df["project"] == s["project"]) & (df["metric"] == s["metric"])]
        g = g[g["source"].astype(str).str.startswith("allium:")]
        return {str(d)[:10] for d in pd.to_datetime(g["date"]).dt.normalize()}

    def due_days(self, now: pd.Timestamp | None = None) -> list[str]:
        now = (now or today()).normalize()
        last = now - pd.Timedelta(days=1)
        held = self.held_days()
        return [str(d.date()) for d in pd.date_range(spec()["handover_on"], last, freq="D")
                if str(d.date()) not in held]

    def run(self, projects: list[dict], window_days, out, now: pd.Timestamp | None = None):
        s = spec()
        name, metric, tier = s["project"], s["metric"], s["tier"]
        if not any(p.get("name") == name for p in projects):
            return
        if not s.get("approved"):
            out.skipped(SOURCE, name, f"{metric}: Allium reader GATED — not approved by Jake yet "
                                      f"(config.ALLIUM_SOLANA_P2P['approved'] is None); nothing read, nothing stored; "
                                      f"{key_line(bool(self.key))}", tier)
            return
        if not self.key:
            out.skipped(SOURCE, name, f"{metric}: SKIPPED — {key_line(False)}; Solana P2P after 2026-08-25 stays unknown",
                        tier)
            return
        todo = pieces(self.due_days(now), int(s["chunk_days"]))
        if not todo:
            out.mark_current(SOURCE, name, metric, f"{metric}: every day from {s['handover_on']} is stored", tier)
            return
        rows, notes = [], []
        for d0, d1 in todo[:int(s["max_pieces_per_run"])]:
            try:
                values, _detail, unknown, _n = self.read(d0, d1)
            except (AlliumError, HttpError, RuntimeError) as e:
                out.fail(SOURCE, name, f"{metric} {d0}..{d1}: {e}", tier)
                continue
            rows += sorted(values.items())
            if unknown:
                notes.append(f"{d0}..{d1}: {len(unknown)} day(s) unknown (" +
                             "; ".join(f"{d} {w}" for d, w in sorted(unknown.items())[:3]) + ")")
        left = max(0, len(todo) - int(s["max_pieces_per_run"]))
        out.add(tidy(rows, name, metric, s["source_label"], tier), SOURCE, name,
                f"{metric}: {len(rows)} day(s) from Allium" + (f"; {'; '.join(notes)}" if notes else "")
                + (f"; {left} piece(s) left for the next runs" if left else ""), tier)


# ===== THE CLI: the key check and the dry run (read-only on the store) =====
def artemis_stored(db: str, d0: str, d1: str) -> dict:
    """Artemis's stored Solana p2p_transfer_volume_usd for d0..d1, the store opened READ-ONLY. {} if no store."""
    import sqlite3
    p = Path(db)
    if not p.exists():
        return {}
    con = sqlite3.connect(f"file:{p.resolve().as_posix()}?mode=ro", uri=True)
    try:
        q = ("SELECT substr(date,1,10), value FROM metrics WHERE project=? AND metric=? AND source LIKE 'artemis:%' "
             "AND substr(date,1,10) BETWEEN ? AND ?")
        return {d: float(v) for d, v in con.execute(q, (spec()["project"], spec()["metric"], d0, d1))}
    finally:
        con.close()


def dry_run(d0: str, d1: str, db: str = "metrics.db", reader: AlliumSolanaP2P | None = None, echo=print) -> int:
    """Read d0..d1 from Allium and print each day beside Artemis's stored value. Writes nothing to the store."""
    r = reader or AlliumSolanaP2P()
    echo(key_line(bool(r.key)))
    if not r.key:
        echo("SKIPPED: no key, nothing read")
        return 0
    values, detail, unknown, n = r.read(d0, d1)
    art = artemis_stored(db, d0, d1)
    echo(f"Allium {spec()['table']} {d0}..{d1}: {n} row(s) returned, {len(values)} day(s) with a value, "
         f"{len(unknown)} unknown")
    echo(f"{'day':<10}  {'allium_usd':>18}  {'sol_usd':>18}  {'spl_usd':>18}  {'artemis_usd':>18}  {'ratio':>6}")
    for d in pd.date_range(d0, d1, freq="D"):
        day = str(d.date())
        v, a, x = values.get(day), art.get(day), detail.get(day) or {}
        f = lambda z: f"{z:>18,.0f}" if z is not None else f"{'-':>18}"     # noqa: E731
        ratio = f"{v / a:>6.3f}" if v is not None and a else f"{'-':>6}"
        echo(f"{day:<10}  {f(v)}  {f(x.get('sol_usd'))}  {f(x.get('spl_usd'))}  {f(a)}  {ratio}"
             + (f"  UNKNOWN: {unknown[day]}" if day in unknown else ""))
    echo("written to the store: nothing (dry run)")
    return len(values)


def main(argv=None) -> int:
    from dotenv import load_dotenv
    from .base import install_redaction
    load_dotenv(ROOT / ".env")
    install_redaction()
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check-key", action="store_true", help="say whether ALLIUM_API_KEY is set (never prints it)")
    ap.add_argument("--dry-run", action="store_true", help="read a window and print it; writes nothing to the store")
    ap.add_argument("--from", dest="d0")
    ap.add_argument("--to", dest="d1")
    ap.add_argument("--db", default=str(ROOT / "metrics.db"))
    a = ap.parse_args(argv)
    if a.check_key or not a.dry_run:
        print(key_line())
        if not a.dry_run:
            return 0
    if not (a.d0 and a.d1):
        ap.error("--dry-run needs --from and --to (YYYY-MM-DD)")
    try:
        dry_run(a.d0, a.d1, a.db)
    except (AlliumError, HttpError, RuntimeError) as e:
        print(f"FAILED: {redact(e)}")
        return 1
    return 0


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    raise SystemExit(main())
