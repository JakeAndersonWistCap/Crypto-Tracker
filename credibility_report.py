#!/usr/bin/env python3
"""
credibility_report.py — the Credibility tab, printed (Jake, 2026-10-05).

    python credibility_report.py                 every row, the counts per project, then every CHECK and
                                                 UNVERIFIABLE with what would resolve it
    python credibility_report.py --project Sky   one project
    python credibility_report.py --open-only     only the CHECK / UNVERIFIABLE list
    python credibility_report.py --roots         only the ROOT-CAUSE MAP: every open row traced to the root
                                                 input(s) holding it open, ranked by headline rows blocked

Builds the workbook from metrics.db into a temporary file and works out the Credibility tab's formulas
(the verdicts are formulas over the headline cells) IN PYTHON, with xlcalc.py — no LibreOffice or
Excel needed, so it runs as-is on Windows. xlcalc covers exactly the functions build_workbook.py
writes and names any it does not know instead of guessing; it agrees with LibreOffice on every formula
of a full workbook (tests/test_adapters.py). `--libreoffice` recalculates with LibreOffice instead.
Writes nothing to the store and leaves token_metrics.xlsx alone. Output is ASCII, for any console.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ASCII = str.maketrans({"—": "-", "–": "-", "…": "...", "→": "->", "±": "+/-",
                       "÷": "/", "×": "x", "“": '"', "”": '"', "‘": "'", "’": "'"})


def a(text) -> str:
    return str("" if text is None else text).translate(ASCII).encode("ascii", "replace").decode("ascii")


def fmt(v) -> str:
    if isinstance(v, (int, float)):
        x = abs(v)
        if x >= 1e9:
            return f"{v / 1e9:,.3f}bn"
        if x >= 1e6:
            return f"{v / 1e6:,.3f}M"
        if x >= 1e3:
            return f"{v:,.0f}"
        return f"{v:.4g}"
    return a(v or "")


def read_tab(path: Path, evaluate: bool = True) -> tuple[list, list]:
    """(summary rows, data rows) of the Credibility tab. evaluate=True works every formula out in
    Python; False reads the values a recalculation (LibreOffice / Excel) saved in the file."""
    import openpyxl
    if evaluate:
        import xlcalc
        wb = openpyxl.load_workbook(path)
        missing = xlcalc.unsupported(wb)
        if missing:
            raise SystemExit("the workbook uses formula functions xlcalc.py does not evaluate: "
                             + "; ".join(f"{k} (e.g. {', '.join(v)})" for k, v in missing.items())
                             + " - run with --libreoffice, or extend xlcalc.py")
        X = xlcalc.Workbook(wb)

        def get(r, c):
            return xlcalc.display(X.value("Credibility", r, c))
        ws = wb["Credibility"]
    else:
        ws = openpyxl.load_workbook(path, data_only=True)["Credibility"]

        def get(r, c):
            return ws.cell(r, c).value
    head = next(r for r in range(1, 60) if ws.cell(r, 1).value == "Project" and ws.cell(r, 2).value == "Tab")
    summary = [[get(r, c) for c in range(1, 13)] for r in range(5, head - 1) if ws.cell(r, 1).value]
    rows = [[get(r, c) for c in range(1, 13)] for r in range(head + 1, ws.max_row + 1) if ws.cell(r, 1).value]
    return summary, rows


# ONE EVALUATION PER STORE STATE (external audit 2026-10-09, item 8: credibility_report showed Morpho SIGNED OFF —
# in_interest_day PASS, 5.341M vs 4.888M — while completeness_report, run straight after, showed it "CHECK (no figure)"
# and Morpho OPEN 5). Each report built and evaluated the workbook ON ITS OWN, at its own `now`: in_interest_day sums
# DefiLlama's fees over the 7 complete days ending yesterday (UTC), so a second evaluation that starts after 00:00 UTC
# takes in a day DefiLlama has not published (6 of 7 days -> no figure). Now the first evaluation is kept beside the
# store (metrics.db.credibility.pkl) with the asof it used, keyed by the store's CONTENT (not its mtime), the
# narrowing, the evaluator and the code; any report run on the same store within EVAL_TTL_H reads that one result.
# TOKEN_METRICS_FRESH_EVAL=1 forces a new evaluation.
#
# R44 SP (Jake 2026-12-08: "don't build anything twice; skip work whose inputs didn't change"): the daily run's tail built
# the same full workbook (every project, as of today, no run id) three times - here, in history_gaps.py and in
# export_snapshot.py. The evaluated workbook is now kept in the same cache entry (its bytes, with the headline cells),
# and those two read it when the entry's key matches theirs (shared_build). THE KEY NAMES EVERY INPUT OF THE BUILD, so a
# changed input always rebuilds: the store file's bytes (sha256), every code / config / data file of the repo (outputs,
# logs, caches and the test suite aside; tests/fixtures/*.json are read by config and kept in), the provisional-held file
# the build reads, the TOKEN_METRICS_* settings and the presence of the read keys, the previous snapshot the continuity
# guard reads, the narrowing and the evaluator. An entry written while the store moved under the build is not kept.
EVAL_TTL_H = 12
# never inputs of a build: its own outputs, logs, caches, the store and the test suite (its fixtures stay in)
_SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "logs", "snapshots", "exports", "dumps", ".cache", ".venv", "venv",
              "_scratch", ".claude", "node_modules"}
_SKIP_FILES = {"token_metrics.xlsx", "token_metrics_audit.xlsx", "coverage_audit.csv", "wiring.json", "scoreboard.json",
               "sanity_hits.json", "measured_vs_modelled.csv", "reader_column_map.csv"}
_INPUT_SUFFIXES = {".py", ".json", ".csv", ".yaml", ".yml", ".txt", ".md", ".toml", ".sql", ".cfg", ".ini"}


def _today():
    import pandas as pd
    return pd.Timestamp.now("UTC").tz_localize(None).normalize()


def _store_fingerprint(db: str) -> str:
    """The store's content: the file's bytes (sha256). Any write to the store changes it."""
    import hashlib
    h = hashlib.sha256()
    try:
        with open(db, "rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
    except OSError:
        h.update(b"-")
    return h.hexdigest()


def _input_files(root: Path) -> list[Path]:
    """Every file a build can read from the repo: code, config, the hand-kept CSVs and JSONs, SPEC.md (the coverage
    audit reads it), data/, projects/, and tests/fixtures/*.json (config reads the frozen-move records there)."""
    import os
    out = []
    for d, dirs, files in os.walk(root):
        rel = Path(d).relative_to(root).parts
        dirs[:] = sorted(x for x in dirs if x not in _SKIP_DIRS)
        for f in files:
            p = Path(d) / f
            if p.suffix.lower() not in _INPUT_SUFFIXES or f in _SKIP_FILES or f.startswith("metrics.db"):
                continue
            if rel[:1] == ("tests",) and not (rel[1:2] == ("fixtures",) and p.suffix == ".json"):
                continue
            out.append(p)
    # read by config.provisional_series() during the build
    held = Path(os.environ.get("TOKEN_METRICS_LOGCACHE", ".cache/logscan")) / "provisional-held.json"
    if held.is_file():
        out.append(held.resolve())
    return sorted(out)


_CODE_FP: dict = {}


def _code_fingerprint() -> str:
    """Every code, config and data input of a build (see above), and the settings that steer one. Taken once per process:
    a process runs the code it imported, whatever changes on disk after."""
    if "fp" not in _CODE_FP:
        _CODE_FP["fp"] = _code_fingerprint_now()
    return _CODE_FP["fp"]


def _code_fingerprint_now() -> str:
    import hashlib
    import os
    h = hashlib.sha256()
    root = Path(__file__).resolve().parent
    for fp in _input_files(root):
        try:
            name = str(fp.relative_to(root))
        except ValueError:
            name = str(fp)
        h.update(name.encode() + b"\0")
        h.update(fp.read_bytes())
        h.update(b"\0")
    for k in sorted(os.environ):
        if k.startswith("TOKEN_METRICS_") and k not in ("TOKEN_METRICS_STORE_LOCK_HELD", "TOKEN_METRICS_FRESH_EVAL"):
            h.update(f"{k}={os.environ[k]}\0".encode())
    try:
        import config                                      # noqa: PLC0415 — the read keys' PRESENCE, never a value
        h.update(repr([(e[0], bool((os.environ.get(e[0]) or "").strip())) for e in config.ENV_KEYS]).encode())
    except Exception:  # noqa: BLE001
        h.update(b"no-config")
    return h.hexdigest()


def _previous_snapshot_fingerprint(db: str, asof) -> str:
    """The snapshot the build's continuity guard reads (only for the real store, as build_workbook does)."""
    import hashlib
    if Path(db).resolve() != (Path(__file__).resolve().parent / "metrics.db"):
        return "-"
    import export_snapshot as es                           # noqa: PLC0415
    d = es.SNAPSHOT_DIR
    cut = str(asof.date())
    files = sorted(f for f in d.glob("snapshot_*.csv") if f.stem[len("snapshot_"):] <= cut) if d.is_dir() else []
    return files[-1].name + ":" + hashlib.sha256(files[-1].read_bytes()).hexdigest() if files else "none"


def _cache_key(db: str, project, libreoffice: bool, asof, narrow: bool, day=None) -> str:
    """`day`: the date the evaluation is (or was) made as of, for the previous snapshot it reads - today unless given (a
    kept evaluation is checked against ITS day, so it still serves after midnight UTC, as before)."""
    import pandas as pd
    day = (pd.Timestamp(day).normalize() if day is not None
           else _today() if asof is None else pd.Timestamp(asof).normalize())
    return "|".join(str(x) for x in (Path(db).resolve(), _store_fingerprint(db), project if narrow else "*", narrow,
                                     libreoffice, "" if asof is None else pd.Timestamp(asof).date(),
                                     _code_fingerprint(), _previous_snapshot_fingerprint(db, day)))


def _read_cache(db: str, project, libreoffice: bool, asof, narrow: bool):
    """The kept evaluation when its key is the key of the same evaluation now (as of its own day), else None."""
    import pickle
    import time as _time
    cache = Path(db + ".credibility.pkl")
    if not cache.exists():
        return None
    try:
        got = pickle.loads(cache.read_bytes())
        if _time.time() - got["at"] < EVAL_TTL_H * 3600 and got.get("key") == _cache_key(
                db, project, libreoffice, asof, narrow, day=got.get("asof")):
            return got
    except Exception:  # noqa: BLE001 — an unreadable cache is a cache miss
        pass
    return None


SANITY: list = []               # (project, rule, detail) from the evaluated build (sanity.py, 2026-10-11)


def evaluated(project: str | None = None, libreoffice: bool = False, asof=None, narrow: bool = False):
    """(credibility rows, summary rows, evaluated tab rows, asof used) — ONE evaluation per store state, shared by
    credibility_report and completeness_report (see above); (None, None, None, None) when there is no store."""
    import os
    import pickle
    import time as _time
    import pandas as pd
    import store as store_mod
    from build_workbook import CREDIBILITY_ROWS, build_workbook
    db = str(store_mod.DB_PATH)
    if not Path(db).exists():
        print(f"no {db} — run token_metrics.py first")
        return None, None, None, None
    cache = Path(db + ".credibility.pkl")
    got = None if os.environ.get("TOKEN_METRICS_FRESH_EVAL") == "1" else _read_cache(db, project, libreoffice, asof,
                                                                                    narrow)
    if got is not None:
        CREDIBILITY_ROWS[:] = got["rows"]
        SANITY[:] = got.get("sanity") or []
        return got["rows"], got["summary"], got["tab"], got["asof"]
    used = pd.Timestamp(asof) if asof is not None else _today()
    key = _cache_key(db, project, libreoffice, asof, narrow, day=used)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "credibility.xlsx"
        st = store_mod.Store(db)
        try:
            build_workbook(st, path, asof=used, only=[project] if (narrow and project) else None)
        finally:
            st.close()
        if libreoffice:
            from recalc import recalc
            res = recalc(str(path), timeout=180)
            if isinstance(res, dict) and res.get("error"):
                raise SystemExit(f"recalculation failed: {a(res['error'])} - run without --libreoffice to evaluate "
                                 f"in Python")
        summary, tab = read_tab(path, evaluate=not libreoffice)
        # R44 SP: the evaluated workbook itself, for history_gaps.py and export_snapshot.py (shared_build)
        xlsx = path.read_bytes() if not (libreoffice or narrow) else None
    rows = list(CREDIBILITY_ROWS)
    import build_workbook as _bw
    SANITY[:] = list(_bw.SANITY_HITS)
    # A STORE THAT MOVED UNDER THE BUILD IS NOT CACHED (R44 SP): the key is taken again after the build
    if _cache_key(db, project, libreoffice, asof, narrow, day=used) == key:
        try:
            cache.write_bytes(pickle.dumps({"key": key, "at": _time.time(), "rows": rows, "summary": summary,
                                            "tab": tab, "asof": used, "sanity": list(SANITY), "xlsx": xlsx,
                                            "headline_cells": list(_bw._HEADLINE_CELLS)}))
        except Exception:  # noqa: BLE001 — a read-only directory: no cache, same answer
            pass
    return rows, summary, tab, used


def shared_build(asof) -> dict | None:
    """R44 SP: the daily run's evaluated full build (every project, as of `asof`, no run id) when the cache entry's key
    is the key of that build NOW and it was built as of `asof`; else None and the caller builds its own. Returns
    {"xlsx": bytes, "rows", "tab", "headline_cells", "sanity", "asof", ...}. TOKEN_METRICS_FRESH_EVAL=1: always None."""
    import os
    import pandas as pd
    import store as store_mod
    if os.environ.get("TOKEN_METRICS_FRESH_EVAL") == "1":
        return None
    db = str(store_mod.DB_PATH)
    if not Path(db).exists():
        return None
    got = _read_cache(db, None, False, None, False)
    if got is None or not got.get("xlsx") or pd.Timestamp(got["asof"]).normalize() != pd.Timestamp(asof).normalize():
        return None
    return got


def prime() -> int:
    """R44 SP: evaluate the daily run's full build now and keep it (credibility_report.py --prime). token_metrics runs it
    BESIDE its own build, so the tail's build is ready when the tail starts. Prints one line."""
    import time as _time
    t0 = _time.time()
    rows, _s, _tab, used = evaluated(None)
    if rows is None:
        return 1
    print(f"credibility evaluation primed as of {used.date()}: {len(rows)} row(s) in {_time.time() - t0:.0f}s")
    return 0


def evaluate(project: str | None = None, libreoffice: bool = False, asof=None, narrow: bool = False):
    """(credibility rows, evaluated tab rows) from metrics.db — or (None, None) when there is no store.
    `narrow` builds only `project` (fast; the fixture tests drive the real path this way), `asof` pins the date.
    The evaluation is shared per store state (evaluated())."""
    rows, _summary, tab, _asof = evaluated(project, libreoffice, asof, narrow)
    if rows is None:
        return None, None
    if len(rows) != len(tab):
        print(f"the build kept {len(rows)} rows, the tab has {len(tab)} — cannot pair them")
        return None, None
    if project:
        keep = [i for i, r in enumerate(rows) if r["project"].lower() == project.lower()]
        tab = [t if i in keep else t[:10] + [""] + t[11:] for i, t in enumerate(tab)]
    return rows, tab


def signoff_block(only: str | None = None) -> list[str]:
    """THE SIGN-OFF BLOCK, ONE FUNCTION FOR BOTH REPORTS (audit item 8): each project NO OPEN CHECKS or OPEN from the
    Credibility verdicts — open = CHECK / FRESH-only / an uncoded row / UNVERIFIABLE or N/A with no reason (PR1C.3) — with every open
    row and its reason, from the shared evaluation, headed by the asof it was evaluated at."""
    import pandas as pd
    import credibility
    rows, _summary, tab, used = evaluated(only)
    if rows is None or len(rows) != len(tab):
        return ["\nSIGN-OFF: unavailable (no store, or the tab could not be paired)"]
    so = credibility.signoff(rows, [t[10] for t in tab])
    out = [f"\nSIGN-OFF (Credibility, evaluated as of {pd.Timestamp(used).date()}) — " + ", ".join(
        f"{k} {v}" for k, v in sorted(pd.Series([d["status"] for d in so.values()]).value_counts().items()))]
    for name, d in so.items():
        if only and name != only:
            continue
        cnt = ", ".join(f"{k} {v}" for k, v in sorted(d["counts"].items()))
        out.append(f"  {d['status']:<10} {name:<12} {cnt}")
        for rid, v, note in d["open"]:
            out.append(f"      OPEN {rid}: {v} — {note[:200]}")
    return out


def print_roots(roots: list[dict]) -> None:
    """The root-cause map: each root, the headline rows it holds open, why, and the fix class; then the
    same roots grouped by input type across projects (one code fix often clears a type everywhere)."""
    print("\nROOT-CAUSE MAP - every CHECK / UNVERIFIABLE traced to the root input(s) holding it open")
    print("  (headline = A1-A4 rows blocked; rows = every open row incl. inputs; ranked by headline)")
    print(f"  {'#':>3} {'hdl':>4} {'rows':>4}  root | verdict | why | fix")
    for k, d in enumerate(roots, 1):
        print(f"  {k:>3} {d['headline_rows']:>4} {d['rows']:>4}  {a(d['root'])[:90]} | {a(d['verdict'])}\n"
              f"             why: {a(d['why'])[:200]}\n             fix: {a(d['fix'])[:200]}\n"
              f"             blocks: {a(', '.join(d['blocks']))[:400]}")
    by: dict = {}
    for d in roots:
        parts = d["root"].split(" | ")
        kind = parts[1] if len(parts) > 2 else parts[-1]
        e = by.setdefault((kind, d["fix"].split(":")[0]), [0, 0, set()])
        e[0] += d["headline_rows"]
        e[1] += 1
        e[2].add(parts[0])
    print("\nROOT-CAUSE MAP - grouped by input type across projects (headline rows blocked | roots | fix class)")
    for (kind, fix), (h, n, projs) in sorted(by.items(), key=lambda x: -x[1][0]):
        print(f"  {h:>4} {n:>3}  {a(kind)[:44]:<44} {a(fix)[:28]:<28} {a(', '.join(sorted(projs)))[:120]}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project")
    ap.add_argument("--open-only", action="store_true")
    ap.add_argument("--roots", action="store_true", help="only the counts and the root-cause map")
    ap.add_argument("--libreoffice", action="store_true",
                    help="recalculate with LibreOffice instead of evaluating the formulas in Python")
    ap.add_argument("--prime", action="store_true",
                    help="only evaluate and keep the evaluation (token_metrics runs it beside its own build)")
    args = ap.parse_args(argv)
    if args.prime:
        return prime()
    from build_workbook import CREDIBILITY_ROWS
    _r, summary, rows, _used = evaluated(None, args.libreoffice)
    if summary is None:
        return 1
    import credibility
    if len(CREDIBILITY_ROWS) != len(rows):
        print(f"root-cause map unavailable: the build kept {len(CREDIBILITY_ROWS)} rows, the tab has {len(rows)}")
        roots = None
    else:
        keep = [i for i, r in enumerate(rows) if not args.project or str(r[0]).lower() == args.project.lower()]
        roots = credibility.root_causes(CREDIBILITY_ROWS, [r[10] if i in keep else "" for i, r in enumerate(rows)])
    if args.project:
        rows = [r for r in rows if str(r[0]).lower() == args.project.lower()]
        summary = [s for s in summary if str(s[0]).lower() in (args.project.lower(), "all")]
    print("CREDIBILITY - counts by verdict, and SIGN-OFF (PASS / N/A / LIMITATION / MATURING / FINDING = signed)")
    print(f"  {'Project':<13}{'PASS':>6}{'CHECK':>7}{'FRESH':>7}{'UNVER':>7}{'N/A':>6}{'Rows':>6}"
          f"{'LIMIT':>7}{'MATUR':>7}{'FIND':>6}{'OPEN':>6}  SIGN-OFF")
    for s in summary:
        s = list(s) + [None] * (12 - len(s))
        print(f"  {a(s[0]):<13}" + "".join(f"{int(x or 0):>{w}}" for x, w in
                                            zip(s[1:11], (6, 7, 7, 7, 6, 6, 7, 7, 6, 6))) + f"  {a(s[11])}")
    for line in signoff_block(args.project):             # the same block completeness_report prints
        print(a(line))
    if roots is not None:
        print_roots(roots)
    if args.roots:
        return 0
    if not args.open_only:
        print("\nCREDIBILITY - every row (project | cell | what | ours | reference | gap | tol | verdict)")
        for r in rows:
            gap = f"{r[8] * 100:+.1f}%" if isinstance(r[8], (int, float)) else ""
            tol = f"+/-{r[9] * 100:g}%" if isinstance(r[9], (int, float)) else ""
            print(f"  {a(r[0]):<12}| {a(r[2])[:28]:<28}| {a(r[3])[:58]:<58}| {fmt(r[4]):>14} | "
                  f"{fmt(r[6]):>14} {a(r[7] or '')[:10]:<10}| {gap:>8} | {tol:>7} | {a(r[10])}")
    # SANITY RULES (Jake's review of 97b29ae, item 17): every hit on the built numbers, by project
    hits = [tuple(h) for h in SANITY if not args.project or str(h[0]).lower() == args.project.lower()]
    # P2e-4: an accepted loss (config.REGRESSION_ALLOWLIST, the list measuring_guard reads) is listed apart, not counted
    import config                                          # noqa: PLC0415
    import sanity as _sanity                               # noqa: PLC0415
    hits, answered = _sanity.split_answered(hits)
    print(f"\nSANITY RULES - {len(hits)} hit(s) on the built numbers (sanity.py)")
    for proj, rule, detail in hits:
        print(f"  {a(proj):<12} [{rule}] {a(detail)[:220]}")
    for proj, _rule, detail in answered:
        print("  " + a(config.accepted_loss_line(proj, _sanity.headline_of(detail),
                                                config.regression_allowance(proj, detail))))
    # NEAR LIMIT (Jake, 2026-10-11): judged rows whose |gap| is at least 80% of their tolerance — still passing
    near = [r for r in rows if "NEAR LIMIT" in str(r[10] or "")]
    print(f"\nCREDIBILITY - NEAR LIMIT: {len(near)} judged row(s) with |gap| >= 80% of the tolerance (still PASS)")
    for r in near:
        gap = f"{r[8] * 100:+.1f}%" if isinstance(r[8], (int, float)) else "?"
        tol = f"{r[9] * 100:g}%" if isinstance(r[9], (int, float)) else "?"
        share = (f" = {abs(r[8]) / r[9]:.0%} of it" if isinstance(r[8], (int, float)) and isinstance(r[9], (int, float))
                 and r[9] else "")
        print(f"  {a(r[0]):<12} {a(r[3])[:70]:<70} gap {gap} vs tol +/-{tol}{share}")
    print("\nCREDIBILITY - every OPEN row (CHECK, FRESH-only, uncoded, or UNVERIFIABLE / N/A with no reason - PR1C.3), "
          "with what would resolve it")
    for r in rows:
        v = a(r[10])
        if not credibility.signed(v, a(r[11])):
            print(f"  [{v}] {a(r[0])} - {a(r[3])[:90]}\n      source: {a(r[5])[:160]}\n      {a(r[11])[:600]}")
    return 0


if __name__ == "__main__":
    from fetch.base import install_redaction as _install_redaction   # R45k: no key reaches the run's log
    _install_redaction()
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    sys.exit(main())
