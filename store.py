"""
store.py — the local historical store.

SQLite (metrics.db). The store is the durable artefact; the workbook is disposable output.

Tables
  metrics           date, project, metric, value, source, tier, fetched_at   PK(date, project, metric)
  manual_overrides  date, project, metric, value, source_note, entered_on    PK(date, project, metric)
  fetch_status      source, project, last_attempt_at, last_success_at, last_error, last_rows
  run_log           run_id, ts, source, tier, project, rows, status, message
  review_queue      run_id, ts, project, metric, date, value, prior_value, prior_date, basis,
                    reason, action, source, tier
  gap_report        run_id, ts, project, metric, tiers_attempted, reason, suggestion

Overrides live in their own table so a later fetch can never clobber them; they win at read
time and are flagged is_manual with entered_on.

review_queue and gap_report are rebuilt per run (rows carry run_id); the workbook shows the
current run's rows.
"""
from __future__ import annotations

import numbers
import re
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

DB_PATH = Path(os.environ.get("TOKEN_METRICS_DB", "metrics.db"))


def _int_or_none(value, column: str, context: str = ""):
    """Coerce an integer-ish value to a Python int, or None. RAISE on anything else.

    ** WHY THIS EXISTS: sqlite3 SILENTLY STORES A numpy INTEGER AS A BLOB. **
    numpy.float64 subclasses Python float, so it binds as REAL and nobody notices. numpy.int64
    does NOT subclass int — it falls through sqlite3's type dispatch to the buffer protocol, and
    an 8-byte little-endian BLOB goes into an INTEGER column without a word of complaint:

        np.int64(2)  ->  typeof() = 'blob',  b'\x02\x00\x00\x00\x00\x00\x00\x00'

    It surfaces much later and somewhere else. On 2026-09-22 it surfaced as
    `int(b'\x02\x00...')` in build_workbook.write_review_queue, three layers from the write that
    caused it and after a clean fetch of 6,967 rows — the run died at the last step, with the
    workbook unwritten and a traceback pointing at the reader.

    np.int32 and np.bool_ have the same shape. np.float64 and np.str_ do not.

    RAISING RATHER THAN COERCING ANYTHING NUMERIC-LOOKING is the point. A str, a bytes, a list —
    those are not "an int that needs converting", they are a caller passing the wrong thing, and
    this project has been burned before by accepting a malformed value quietly instead of tracing
    why it exists. Integral (which numpy's integer types register as) and a float that is exactly
    an integer are conversions; everything else is a bug that should stop the run at the write.
    """
    if value is None:
        return None
    # UNWRAP A numpy SCALAR WITHOUT IMPORTING numpy. Every numpy scalar exposes .item(), which
    # returns the equivalent Python builtin. Doing it by duck-type keeps store.py free of a
    # numpy import for a problem that is really "something array-shaped got this far", and it
    # catches np.bool_ too — which subclasses neither bool nor Integral and would otherwise fall
    # through to the raise despite being a perfectly convertible value.
    if type(value).__module__ == "numpy" and hasattr(value, "item"):
        value = value.item()
    if value is None:
        return None
    if isinstance(value, bool) or isinstance(value, numbers.Integral):
        return int(value)
    if isinstance(value, float):
        if value != value:                      # NaN — pandas' missing-integer stand-in
            return None
        if value.is_integer():
            return int(value)
    raise TypeError(
        f"{column} must be an integer or None before it reaches the database, got "
        f"{type(value).__name__} {value!r}{(' (' + context + ')') if context else ''}. "
        f"A numpy integer is the usual cause and is NOT harmless: sqlite3 stores it as a BLOB "
        f"in an INTEGER column without error, and the failure surfaces later somewhere else. "
        f"Cast at the source — int(x) — rather than relaxing this check.")

SCHEMA = """
CREATE TABLE IF NOT EXISTS metrics (
    date        TEXT NOT NULL,
    project     TEXT NOT NULL,
    metric      TEXT NOT NULL,
    value       REAL,
    source      TEXT NOT NULL,
    tier        INTEGER,
    fetched_at  TEXT NOT NULL,
    PRIMARY KEY (date, project, metric)
);
CREATE INDEX IF NOT EXISTS ix_metrics_pm ON metrics(project, metric, date);

CREATE TABLE IF NOT EXISTS manual_overrides (
    date        TEXT NOT NULL,
    project     TEXT NOT NULL,
    metric      TEXT NOT NULL,
    value       REAL,
    source_note TEXT,
    entered_on  TEXT,
    PRIMARY KEY (date, project, metric)
);

CREATE TABLE IF NOT EXISTS fetch_status (
    source          TEXT NOT NULL,
    project         TEXT NOT NULL,
    last_attempt_at TEXT,
    last_success_at TEXT,
    last_error      TEXT,
    last_rows       INTEGER,
    -- WHEN THIS PAIR FIRST 404'd WITHOUT EVER HAVING SUCCEEDED. Set by record_fetch, cleared by
    -- any success. It is the only state known_absent() needs: a 404 on a pair with no history
    -- of working is a resource that is not there, not a resource that is down.
    absent_since    TEXT,
    PRIMARY KEY (source, project)
);

CREATE TABLE IF NOT EXISTS run_log (
    run_id   TEXT NOT NULL,
    ts       TEXT NOT NULL,
    source   TEXT NOT NULL,
    tier     INTEGER,
    project  TEXT,
    rows     INTEGER,
    status   TEXT NOT NULL,      -- ok | failed | skipped | unconfigured
    message  TEXT
);

CREATE TABLE IF NOT EXISTS review_queue (
    run_id      TEXT NOT NULL,
    ts          TEXT NOT NULL,
    project     TEXT NOT NULL,
    metric      TEXT NOT NULL,
    date        TEXT,
    value       REAL,
    prior_value REAL,
    reason      TEXT NOT NULL,   -- out_of_bounds | change_threshold | address_unverified
    action      TEXT NOT NULL,   -- rejected | stored_flagged
    source      TEXT,
    tier        INTEGER,
    -- WHICH TWO THINGS WERE COMPARED. A change_threshold flag says a value moved; without these
    -- it does not say against WHAT, and twelve of them on one run turned out to be Sunday
    -- against Friday. prior_date is the date of the number in prior_value; basis names the rule
    -- that picked it, in words, so the row is readable without re-deriving the comparison.
    prior_date  TEXT,
    basis       TEXT
);

-- Figures a source returned that are deliberately NOT metrics: captured so they are not lost
-- and can be evaluated, but read by nothing. Never joined to `metrics`, never in a calculation.
CREATE TABLE IF NOT EXISTS staging (
    run_id   TEXT NOT NULL,
    ts       TEXT NOT NULL,
    date     TEXT,
    project  TEXT NOT NULL,
    name     TEXT NOT NULL,      -- the raw column/field name, not a metric key
    value    REAL,
    source   TEXT,
    tier     INTEGER,
    note     TEXT
);

CREATE TABLE IF NOT EXISTS gap_report (
    run_id          TEXT NOT NULL,
    ts              TEXT NOT NULL,
    project         TEXT NOT NULL,
    metric          TEXT NOT NULL,
    tiers_attempted TEXT,
    reason          TEXT NOT NULL,
    suggestion      TEXT,
    priority        INTEGER,
    priority_label  TEXT
);

-- A REVIEW QUEUE ROW CAN BE RESOLVED (P5-1.6). review_queue stays append-only; a decision about one of its rows is a
-- row here, matched on (project, metric, date, reason) and the run that raised it (run_id NULL = every run).
-- resolution: RESOLVED-ARTEFACT (review_resolve.py --rejudge proved the flag came from comparing a [span=Nd] row or a
-- same-date re-read, and the per-day move is within the threshold) or RESOLVED-ACCEPTED (a person's decision).
CREATE TABLE IF NOT EXISTS review_resolutions (
    project      TEXT NOT NULL,
    metric       TEXT NOT NULL,
    date         TEXT,
    reason       TEXT NOT NULL,
    run_id       TEXT,
    resolution   TEXT NOT NULL,
    note         TEXT NOT NULL,
    resolved_on  TEXT NOT NULL,
    resolved_by  TEXT NOT NULL
);
"""

LONG_COLUMNS = ["date", "project", "metric", "value", "source", "tier"]

REVIEW_RESOLUTIONS = ("RESOLVED-ARTEFACT", "RESOLVED-ACCEPTED")


def attach_resolutions(review: pd.DataFrame, conn: sqlite3.Connection) -> pd.DataFrame:
    """The review rows with `resolution` and `resolution_note` from review_resolutions (P5-1.6): a resolution matches a
    row on project, metric, date (first 10 characters), reason, and its run (or every run when its run_id is NULL);
    the newest one wins. A store without the table (older, opened read-only) resolves nothing."""
    review = review.copy()
    review["resolution"] = pd.Series([None] * len(review), index=review.index, dtype=object)
    review["resolution_note"] = pd.Series([None] * len(review), index=review.index, dtype=object)
    if review.empty:
        return review
    try:
        res = pd.read_sql_query("SELECT * FROM review_resolutions ORDER BY resolved_on, rowid", conn)
    except Exception:                                  # noqa: BLE001 — no table yet: nothing resolved
        return review
    for r in res.to_dict("records"):
        hit = ((review["project"] == r["project"]) & (review["metric"] == r["metric"])
               & (review["reason"] == r["reason"])
               & (review["date"].astype(str).str[:10] == str(r["date"] or "")[:10]))
        rid = r.get("run_id")
        if rid is not None and not (isinstance(rid, float) and pd.isna(rid)) and str(rid).strip():
            hit &= review["run_id"] == rid
        review.loc[hit, "resolution"] = r["resolution"]
        review.loc[hit, "resolution_note"] = r["note"]
    return review


def morning_reads_frame(conn: sqlite3.Connection, providers) -> pd.DataFrame:
    """G15 5 / G16 1: every change flag in the Review Queue history on YESTERDAY's row (relative to the flagged run) from
    an early-publishing provider, with the value that run READ beside the value finally stored (`final`), the run's
    UTC hour and their ratio `r`. One function for morning_reads and the provisional list, so they cannot disagree."""
    try:
        rq = pd.read_sql("SELECT run_id, project, metric, date, value, source FROM review_queue WHERE "
                         "reason='change_threshold'", conn)
        fin = pd.read_sql("SELECT project, metric, substr(date, 1, 10) AS d, value AS final FROM metrics", conn)
    except Exception:                                  # noqa: BLE001 — no table yet: no evidence
        return pd.DataFrame(columns=["run_id", "project", "metric", "d", "value", "final", "hour", "r"])
    providers = {str(p).lower() for p in providers}
    rq = rq[rq["source"].astype(str).str.split(":").str[0].str.lower().isin(providers)]
    rq = rq.assign(d=rq["date"].astype(str).str[:10])
    x = rq.merge(fin, on=["project", "metric", "d"])
    run_day = pd.to_datetime(x["run_id"].astype(str).str[:8], format="%Y%m%d", errors="coerce")
    x = x[(run_day - pd.Timedelta(days=1) == pd.to_datetime(x["d"])) & (x["final"] > 0)].copy()
    x["hour"] = pd.to_numeric(x["run_id"].astype(str).str[9:11], errors="coerce").fillna(-1).astype(int)
    x["r"] = x["value"] / x["final"]
    return x


def low_read_days(conn: sqlite3.Connection, providers, ratio: float = 0.9) -> dict:
    """{(project, metric): distinct days} on which a run read yesterday's row below `ratio` of its final value (G16 1)."""
    x = morning_reads_frame(conn, providers)
    low = x[x["r"] < ratio]
    return {k: int(g["d"].nunique()) for k, g in low.groupby(["project", "metric"])} if not low.empty else {}


def provider_runs(conn: sqlite3.Connection, providers) -> dict:
    """{(provider, project): sorted start times (naive UTC) of the runs with a successful read of it} (G16 1)."""
    try:
        rl = pd.read_sql("SELECT DISTINCT run_id, source, project FROM run_log WHERE status='ok'", conn)
    except Exception:                                  # noqa: BLE001
        return {}
    providers = {str(p).lower() for p in providers}
    rl = rl[rl["source"].astype(str).str.lower().isin(providers)]
    rl = rl.assign(t=pd.to_datetime(rl["run_id"].astype(str).str[:15], format="%Y%m%dT%H%M%S", errors="coerce")).dropna(
        subset=["t"])
    return {(str(s).lower(), p): sorted(set(g["t"])) for (s, p), g in rl.groupby(["source", "project"])}


RWA_TURN_PROGRESS = re.compile(r"RWA turn IN PROGRESS — (\d+) of (\d+) RWA protocol\(s\) read \((\d+) this run\)")


def rwa_turn_progress(conn: sqlite3.Connection, project: str) -> dict | None:
    """The weekly RWA turn's latest state from the run log (G18-6): {run_on, done, total, this_run} when its latest line
    says IN PROGRESS, else None (complete, never run, or a store without the line)."""
    try:
        rl = pd.read_sql("SELECT run_id, message FROM run_log WHERE project=? AND message LIKE 'market_share_pct: RWA turn%'"
                         " ORDER BY run_id", conn, params=(project,))
    except Exception:                                  # noqa: BLE001
        return None
    if rl.empty:
        return None
    m = RWA_TURN_PROGRESS.search(str(rl["message"].iloc[-1]))
    if not m:
        return None
    t = pd.to_datetime(str(rl["run_id"].iloc[-1])[:15], format="%Y%m%dT%H%M%S", errors="coerce")
    return None if pd.isna(t) else {"run_on": t.normalize(), "done": int(m.group(1)), "total": int(m.group(2)),
                                    "this_run": int(m.group(3))}


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _migrate(conn: sqlite3.Connection):
    """Add columns introduced after the first release, so an existing metrics.db keeps its history."""
    for table, col, decl in (("metrics", "tier", "INTEGER"), ("run_log", "tier", "INTEGER"),
                             ("gap_report", "priority", "INTEGER"), ("gap_report", "priority_label", "TEXT"),
                             ("review_queue", "prior_date", "TEXT"), ("review_queue", "basis", "TEXT"),
                             ("fetch_status", "absent_since", "TEXT")):
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        if cols and col not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
    conn.commit()



def _redact(text):
    from fetch.base import redact
    return redact(text)


_SAFE_SOURCE_MEMO: dict = {}


def _safe_source(source):
    """A stored source string with any key or URL cut to its host (R45k, Jake 2026-12-11). Memoised: a build
    upserts the same few thousand source strings many times."""
    if source is None or (isinstance(source, float) and source != source):
        return source
    s = str(source)
    got = _SAFE_SOURCE_MEMO.get(s)
    if got is None:
        from fetch.base import safe_source
        got = _SAFE_SOURCE_MEMO[s] = safe_source(s)
    return got

class Store:
    def __init__(self, path: Path | str = DB_PATH):
        self.path = Path(path)
        self.conn = sqlite3.connect(self.path)
        self.conn.executescript(SCHEMA)
        _migrate(self.conn)

    # ---------------------------------------------------------------- state
    def is_empty(self) -> bool:
        return self.conn.execute("SELECT COUNT(*) FROM metrics").fetchone()[0] == 0

    def has_series(self, project: str, metric: str) -> bool:
        return self.conn.execute(
            "SELECT 1 FROM metrics WHERE project=? AND metric=? LIMIT 1", (project, metric)
        ).fetchone() is not None

    def last_date(self, project: str, metric: str) -> str | None:
        row = self.conn.execute(
            "SELECT MAX(date) FROM metrics WHERE project=? AND metric=?", (project, metric)
        ).fetchone()
        return row[0] if row else None

    def latest_value(self, project: str, metric: str) -> float | None:
        """Most recent stored value — the prior value a change-threshold check compares against."""
        row = self.conn.execute(
            "SELECT value FROM metrics WHERE project=? AND metric=? ORDER BY date DESC LIMIT 1",
            (project, metric),
        ).fetchone()
        return float(row[0]) if row and row[0] is not None else None

    def latest_values(self) -> dict[tuple[str, str], float]:
        """All (project, metric) -> most recent value, in one query."""
        rows = self.conn.execute(
            """SELECT m.project, m.metric, m.value FROM metrics m
               JOIN (SELECT project, metric, MAX(date) AS d FROM metrics GROUP BY project, metric) t
                 ON m.project=t.project AND m.metric=t.metric AND m.date=t.d"""
        ).fetchall()
        return {(p, k): float(v) for p, k, v in rows if v is not None}

    def latest_rows(self) -> dict[tuple[str, str], tuple]:
        """All (project, metric) -> (value, date, source) of the newest stored row: the row latest_values() reads its
        number from (P5-1.6). The change check needs its DATE (a same-date prior is a re-read, not a change) and its
        SOURCE (a [span=Nd] row holds N days and is compared per day)."""
        rows = self.conn.execute(
            """SELECT m.project, m.metric, m.value, m.date, m.source FROM metrics m
               JOIN (SELECT project, metric, MAX(date) AS d FROM metrics GROUP BY project, metric) t
                 ON m.project=t.project AND m.metric=t.metric AND m.date=t.d"""
        ).fetchall()
        return {(p, k): (float(v), d, s) for p, k, v, d, s in rows if v is not None}

    def first_dates(self) -> dict[tuple[str, str], str]:
        """All (project, metric) -> OLDEST stored DATE. For the history-depth backfill."""
        rows = self.conn.execute(
            "SELECT project, metric, MIN(date) FROM metrics GROUP BY project, metric").fetchall()
        return {(p, k): d for p, k, d in rows if d}

    def last_dates(self) -> dict[tuple[str, str], str]:
        """All (project, metric) -> most recent stored DATE.

        The companion to latest_values. A differenced flow needs both: the prior value to
        subtract, and the date it was observed on — because a delta between two readings that
        land on the same date spans no interval the store can represent.
        """
        rows = self.conn.execute(
            "SELECT project, metric, MAX(date) FROM metrics GROUP BY project, metric").fetchall()
        return {(p, k): d for p, k, d in rows if d}

    def values_before(self, date: str) -> dict[tuple[str, str], tuple[float, str, str]]:
        """(project, metric) -> (value, date, source) of the last row STRICTLY BEFORE `date`.

        The differencing inputs must come from an EARLIER DAY, never from today. Differencing
        against a same-day reading is what turned PancakeSwap's real 59,857,159.01 burn into
        0.0123: an earlier run that day had already written a 09-14 row, the next run differenced
        against THAT instead of against 09-12, and — because the store keys on
        (date, project, metric) — the dust delta overwrote the correct flow on the same key.

        Anchoring on the last earlier-dated row makes a same-day re-run IDEMPOTENT: it recomputes
        the identical delta from the identical starting point, so re-running is free rather than
        destructive.
        """
        rows = self.conn.execute(
            """SELECT m.project, m.metric, m.value, m.date, m.source FROM metrics m
               JOIN (SELECT project, metric, MAX(date) AS d FROM metrics
                     WHERE date < ? GROUP BY project, metric) t
                 ON m.project=t.project AND m.metric=t.metric AND m.date=t.d""", (date,)).fetchall()
        return {(p, k): (float(v), d, src) for p, k, v, d, src in rows if v is not None}

    def last_sources(self) -> dict[tuple[str, str], str]:
        """All (project, metric) -> the source string of the most recent stored row.

        A delta is only a flow if BOTH readings measured the same thing. When a contract is
        re-pointed — Uniswap's burn moving from the Firepit executor to the dead address — the
        change of measuring point shows up as an enormous one-day move that is not a burn.
        """
        rows = self.conn.execute(
            """SELECT m.project, m.metric, m.source FROM metrics m
               JOIN (SELECT project, metric, MAX(date) AS d FROM metrics GROUP BY project, metric) t
                 ON m.project=t.project AND m.metric=t.metric AND m.date=t.d""").fetchall()
        return {(p, k): src for p, k, src in rows if src}

    def observation_counts(self) -> dict[tuple[str, str], int]:
        """All (project, metric) -> number of stored observations."""
        rows = self.conn.execute(
            "SELECT project, metric, COUNT(*) FROM metrics GROUP BY project, metric").fetchall()
        return {(p, k): int(n) for p, k, n in rows}

    # ---------------------------------------------------------------- writes
    def upsert(self, df: pd.DataFrame) -> int:
        """Upsert a tidy long frame (date, project, metric, value, source, tier)."""
        if df is None or df.empty:
            return 0
        df = df.copy()
        if "tier" not in df.columns:
            df["tier"] = None
        df = df[LONG_COLUMNS].dropna(subset=["date", "project", "metric"])
        df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
        df["value"] = pd.to_numeric(df["value"], errors="coerce")
        df = df.dropna(subset=["value"]).drop_duplicates(subset=["date", "project", "metric"], keep="last")
        now = utcnow()
        rows = [
            (r.date, r.project, r.metric, float(r.value), _safe_source(r.source),
             # Already safe via int(), and routed through the same helper anyway so there is ONE
             # rule for integer columns rather than one site that happens to be careful.
             _int_or_none(None if not pd.notna(r.tier) else r.tier, "metrics.tier",
                          f"{r.project}/{r.metric}"), now)
            for r in df.itertuples(index=False)
        ]
        self.conn.executemany(
            """INSERT INTO metrics(date, project, metric, value, source, tier, fetched_at)
               VALUES (?,?,?,?,?,?,?)
               ON CONFLICT(date, project, metric) DO UPDATE SET
                 value=excluded.value, source=excluded.source, tier=excluded.tier,
                 fetched_at=excluded.fetched_at""",
            rows,
        )
        self.conn.commit()
        return len(rows)

    def load_overrides_csv(self, csv_path: Path | str) -> int:
        """Replace manual_overrides from manual_overrides.csv."""
        csv_path = Path(csv_path)
        self.conn.execute("DELETE FROM manual_overrides")
        if not csv_path.exists():
            self.conn.commit()
            return 0
        df = pd.read_csv(csv_path, dtype=str, comment="#").fillna("")
        df.columns = [c.strip() for c in df.columns]
        required = ["date", "project", "metric", "value", "source_note", "entered_on"]
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"manual_overrides.csv missing columns: {missing}")
        df = df[df["project"].str.strip() != ""]
        rows = []
        for r in df.itertuples(index=False):
            try:
                value = float(str(r.value).replace(",", ""))
            except ValueError:
                continue
            rows.append((pd.to_datetime(r.date).strftime("%Y-%m-%d"), r.project.strip(),
                         r.metric.strip(), value, r.source_note.strip(), r.entered_on.strip()))
        self.conn.executemany(
            "INSERT OR REPLACE INTO manual_overrides(date, project, metric, value, source_note, entered_on) VALUES (?,?,?,?,?,?)",
            rows,
        )
        self.conn.commit()
        return len(rows)

    def record_fetch(self, run_id: str, source: str, project: str | None, rows: int, status: str,
                     message: str = "", tier: int | None = None):
        ts = utcnow()
        # COERCED ONCE, at the top, because this method writes to TWO tables. Guarding only the
        # run_log insert would have left fetch_status.last_rows exposed to exactly the same
        # numpy-integer-as-BLOB failure — the audit that found it is the reason it is here rather
        # than inline at each insert.
        tier = _int_or_none(tier, "run_log.tier", f"{source}/{project}")
        rows = _int_or_none(rows, "run_log.rows / fetch_status.last_rows", f"{source}/{project}")
        # REDACTED AT THE STORE TOO (2026-09-29): whatever reached here from any path.
        from fetch.base import redact
        message = redact(message or "")
        self.conn.execute(
            "INSERT INTO run_log(run_id, ts, source, tier, project, rows, status, message) VALUES (?,?,?,?,?,?,?,?)",
            (run_id, ts, source, tier, project, rows, status, (message or "")[:2000]),
        )
        if project is not None and status in ("ok", "failed"):
            existing = self.conn.execute(
                "SELECT last_success_at, absent_since FROM fetch_status WHERE source=? AND project=?",
                (source, project)
            ).fetchone()
            last_success = ts if status == "ok" else (existing[0] if existing else None)
            # ===== A 404 ON A PAIR THAT HAS NEVER WORKED IS AN ABSENT RESOURCE. =====
            # Distinguished from every other failure on two conditions, both required:
            #   404 SPECIFICALLY   a timeout, a 429 or a 5xx is a source that is down or busy,
            #                      and retrying it tomorrow is the right thing. A 404 is the
            #                      server saying the thing is not there, which is a definite
            #                      answer — HttpError exists precisely to keep them apart.
            #   NEVER SUCCEEDED    a pair that worked once and 404s now is a source that MOVED,
            #                      which is a finding worth seeing every run, not something to
            #                      stop asking about.
            # Any success clears it, so a resource that appears later is picked straight back up.
            absent = existing[1] if existing else None
            if status == "ok":
                absent = None
            elif absent is None and last_success is None and "HTTP 404" in (message or ""):
                absent = ts
            self.conn.execute(
                """INSERT INTO fetch_status(source, project, last_attempt_at, last_success_at,
                                            last_error, last_rows, absent_since)
                   VALUES (?,?,?,?,?,?,?)
                   ON CONFLICT(source, project) DO UPDATE SET
                     last_attempt_at=excluded.last_attempt_at, last_success_at=excluded.last_success_at,
                     last_error=excluded.last_error, last_rows=excluded.last_rows,
                     absent_since=excluded.absent_since""",
                (source, project, ts, last_success, "" if status == "ok" else (message or "")[:500],
                 rows, absent),
            )
        self.conn.commit()

    # HOW LONG A KNOWN-ABSENT PAIR STAYS UNASKED. Fourteen days, not for ever: a protocol that
    # gets a DefiLlama adapter, or a dashboard that gains an endpoint, should be picked up
    # without anyone remembering to clear a flag. Short enough that the gap closes within a
    # fortnight of the resource appearing; long enough that the call is not made 14 times for
    # nothing in between.
    ABSENT_RECHECK_DAYS = 14

    def known_absent(self, recheck_days: int | None = None) -> set[tuple[str, str]]:
        """(source, project) pairs whose resource 404'd, never worked, and are not due a recheck.

        DERIVED, NEVER DECLARED. Nothing in config lists these: the list is whatever the store
        has observed, so it cannot go stale against reality and there is no hand-maintained
        register to disagree with the run log. A pair drops out the moment it succeeds, and comes
        back up for a retry once the recheck interval has passed since the last ATTEMPT — which
        is why a skip must not touch last_attempt_at.
        """
        days = self.ABSENT_RECHECK_DAYS if recheck_days is None else recheck_days
        # ZERO MEANS RECHECK NOW, and it has to be handled rather than left to the comparison:
        # timestamps are second-resolution, so a cutoff of exactly now still matches an attempt
        # recorded this second and would park the pair it was meant to release.
        if days <= 0:
            return set()
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        rows = self.conn.execute(
            """SELECT source, project FROM fetch_status
                WHERE absent_since IS NOT NULL AND last_success_at IS NULL
                  AND last_attempt_at >= ?""", (cutoff,)).fetchall()
        return {(s, p) for s, p in rows}

    def declared_absent(self, projects: list[dict]) -> set[tuple[str, str]]:
        """(f"{source}:{key}", project) for each config `known_absent_calls` entry not due a
        recheck: its last ATTEMPT (run_log, message starting log_prefix, ok or failed — a skip
        is not an attempt) failed less than recheck_days ago. Plume's DefiLlama fees, 2026-09-28:
        a 400, not a 404, on a project whose other DefiLlama reads succeed, so known_absent()
        cannot see it. A success, or no attempt on record, means call it."""
        out = set()
        now = datetime.now(timezone.utc)
        for p in projects:
            for d in p.get("known_absent_calls") or []:
                row = self.conn.execute(
                    """SELECT ts, status FROM run_log
                        WHERE source=? AND project=? AND message LIKE ? AND status IN ('ok','failed')
                        ORDER BY ts DESC LIMIT 1""",
                    (d["source"], p["name"], d["log_prefix"] + "%")).fetchone()
                if not row or row[1] != "failed":
                    continue
                last = datetime.strptime(row[0], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                if now - last < timedelta(days=int(d.get("recheck_days", 7))):
                    out.add((f"{d['source']}:{d['key']}", p["name"]))
        return out

    def record_review(self, run_id: str, items: list[dict]):
        if not items:
            return 0
        ts = utcnow()
        self.conn.executemany(
            """INSERT INTO review_queue(run_id, ts, project, metric, date, value, prior_value, reason,
                                        action, source, tier, prior_date, basis)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            [(run_id, ts, i["project"], i["metric"], i.get("date"), i.get("value"), i.get("prior_value"),
              _redact(i["reason"]), i["action"], _safe_source(i.get("source")),
              _int_or_none(i.get("tier"), "review_queue.tier",
                           f"{i.get('project')}/{i.get('metric')} via {i.get('reason')}"),
              i.get("prior_date"), _redact(i.get("basis")) if i.get("basis") else i.get("basis"))
             for i in items],
        )
        self.conn.commit()
        return len(items)

    def record_gaps(self, run_id: str, items: list[dict]):
        if not items:
            return 0
        ts = utcnow()
        self.conn.executemany(
            """INSERT INTO gap_report(run_id, ts, project, metric, tiers_attempted, reason, suggestion,
                                     priority, priority_label)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            [(run_id, ts, i["project"], i["metric"], i.get("tiers_attempted", ""), _redact(i["reason"]),
              _redact(i.get("suggestion", "")),
              _int_or_none(i.get("priority", 5), "gap_report.priority",
                           f"{i.get('project')}/{i.get('metric')}"),
              i.get("priority_label", "P5 uncovered"))
             for i in items],
        )
        self.conn.commit()
        return len(items)

    # ---------------------------------------------------------------- reads
    def record_staging(self, run_id: str, items: list[dict]) -> int:
        """Overwrite this run's staged figures. Nothing else in the codebase reads this table."""
        if items is None:
            return 0
        ts = utcnow()
        self.conn.execute("DELETE FROM staging WHERE run_id=?", (run_id,))
        self.conn.executemany(
            "INSERT INTO staging (run_id, ts, date, project, name, value, source, tier, note) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            [(run_id, ts, i.get("date"), i["project"], i["name"], i.get("value"),
              _safe_source(i.get("source")),
              _int_or_none(i.get("tier"), "staging.tier", f"{i.get('project')}/{i.get('name')}"),
              _redact(i.get("note", "") or "")) for i in items],
        )
        self.conn.commit()
        return len(items)

    def load_long(self) -> pd.DataFrame:
        """All rows with manual overrides applied last.
        Columns: date, project, metric, value, source, tier, fetched_at, is_manual, entered_on, source_note."""
        fetched = pd.read_sql_query(
            "SELECT date, project, metric, value, source, tier, fetched_at FROM metrics", self.conn
        )
        fetched["is_manual"] = False
        fetched["entered_on"] = ""
        fetched["source_note"] = ""
        manual = pd.read_sql_query(
            "SELECT date, project, metric, value, source_note, entered_on FROM manual_overrides", self.conn
        )
        if not manual.empty:
            manual["source"] = "manual"
            manual["tier"] = None
            manual["fetched_at"] = manual["entered_on"]
            manual["is_manual"] = True
            manual = manual[fetched.columns]
            fetched = pd.concat([fetched, manual], ignore_index=True)
            fetched = fetched.drop_duplicates(subset=["date", "project", "metric"], keep="last")
        fetched["date"] = pd.to_datetime(fetched["date"])
        return fetched.sort_values(["project", "metric", "date"]).reset_index(drop=True)

    def fetch_status(self) -> pd.DataFrame:
        return pd.read_sql_query("SELECT * FROM fetch_status", self.conn)

    def run_log(self, run_id: str | None = None) -> pd.DataFrame:
        if run_id:
            return pd.read_sql_query("SELECT * FROM run_log WHERE run_id=? ORDER BY ts", self.conn, params=(run_id,))
        return pd.read_sql_query("SELECT * FROM run_log ORDER BY ts", self.conn)

    def review_queue(self, run_id: str | None = None) -> pd.DataFrame:
        """The review queue for ONE run — the given one, or the most recent.

        Same contract and same fix as gap_report above: rebuilt per run, so the union across runs
        is every flag ever raised, including every one already dealt with.

        P5-1.6: each row carries its resolution (columns `resolution`, `resolution_note`; empty while it is open) from
        review_resolutions — config.review_answered reads them, so a resolved row is answered wherever it is counted.
        """
        run_id = run_id or self.latest_run_id("review_queue")
        if run_id is None:
            return attach_resolutions(pd.read_sql_query("SELECT * FROM review_queue WHERE 0", self.conn), self.conn)
        return attach_resolutions(pd.read_sql_query(
            "SELECT * FROM review_queue WHERE run_id=? ORDER BY project, metric",
            self.conn, params=(run_id,)), self.conn)

    def resolve_review(self, project: str, metric: str, date: str | None, reason: str, resolution: str, note: str,
                       resolved_by: str, run_id: str | None = None) -> None:
        """Record a decision about a Review Queue row (P5-1.6). Never touches review_queue itself."""
        if resolution not in REVIEW_RESOLUTIONS:
            raise ValueError(f"resolution must be one of {', '.join(REVIEW_RESOLUTIONS)}: {resolution!r}")
        if not str(note or "").strip():
            raise ValueError("a resolution needs a note: what was decided and why")
        self.conn.execute(
            "INSERT INTO review_resolutions(project, metric, date, reason, run_id, resolution, note, resolved_on, "
            "resolved_by) VALUES (?,?,?,?,?,?,?,?,?)",
            (project, metric, (str(date)[:10] if date else None), reason, run_id, resolution, note, utcnow(),
             resolved_by))
        self.conn.commit()

    def staging(self, run_id: str | None = None) -> pd.DataFrame:
        if run_id:
            return pd.read_sql_query(
                "SELECT * FROM staging WHERE run_id=? ORDER BY project, name, date", self.conn, params=(run_id,))
        return pd.read_sql_query("SELECT * FROM staging ORDER BY ts DESC, project, name", self.conn)

    def latest_run_id(self, table: str) -> str | None:
        """The run_id of the most recent run that wrote to `table`, or None if it is empty."""
        if table not in ("gap_report", "review_queue", "staging", "run_log"):
            raise ValueError(f"not a per-run table: {table!r}")
        # rowid BREAKS THE TIE, and it is not a test-only concern: ts has one-second resolution,
        # so two runs inside the same second leave SQLite free to return either, and "either" here
        # means the report can silently come from the older run. Insert order is the real order.
        row = self.conn.execute(
            f"SELECT run_id FROM {table} ORDER BY ts DESC, rowid DESC LIMIT 1").fetchone()
        return row[0] if row else None

    def gap_report(self, run_id: str | None = None) -> pd.DataFrame:
        """The gap report for ONE run — the given one, or the most recent.

        ** WITHOUT run_id THIS USED TO RETURN EVERY GAP ROW EVER WRITTEN. ** gap_report is
        rebuilt per run and its rows carry run_id, so the union across runs is not a longer
        report, it is the same report repeated once per run WITH EVERY CLOSED ROW STILL IN IT.
        A question settled a week ago kept appearing because the run that first recorded it is
        still in the table, and there is no way for a later run to retract a row it never wrote.
        That is the second distinct mechanism by which closures failed to reach the report; the
        first was closure recorded in prose while the structural `status` field stayed open.

        It bit on the recalc path specifically. build_workbook takes run_id when it follows a
        fetch and None when it is re-run over an existing store — so the standalone rebuild, the
        one used precisely to check that a fix landed, was the one showing the stalest report.
        GEODNET's buyback_fund_balance was the visible case: declared not_applicable, no longer
        generated by fetch.gaps.detect at all, and still on the sheet.

        Defaulting to the latest run keeps the "rebuilt per run" contract the schema comment
        already claims. History is not lost — it is still in the table, keyed by run_id, for
        anyone who asks for a specific run.
        """
        run_id = run_id or self.latest_run_id("gap_report")
        if run_id is None:
            return pd.read_sql_query("SELECT * FROM gap_report WHERE 0", self.conn)
        return pd.read_sql_query(
            "SELECT * FROM gap_report WHERE run_id=? ORDER BY COALESCE(priority,5), project, metric",
            self.conn, params=(run_id,))

    def close(self):
        self.conn.close()
