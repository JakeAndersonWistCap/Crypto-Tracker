"""
measuring_guard.py — THE MEASURING-POINT GUARD (Round G8 item 0, Jake 2026-10-20).

Two rounds in a row a change of basis shipped without a declared handover — NEAR's issuance in G6, Hyperliquid's burn
total in G7 — and each blanked headline cells. The fixtures could not show it: the series that moved (NEAR's measured
epoch mint, Hyperliquid's HyperEVM priority burn) were stored after the fixtures were dumped (2026-10-13).

The guard builds the workbook on the fixture store WITH PROBE ROWS — one week of synthetic rows, source "probe:<metric>",
for every series the project reads that the fixtures do not hold — so a view that changes when a newer series arrives is
exercised too. It records, per (project, series), the set of distinct source BASES (trajectory.basis_of, the basis the
series-break and measuring-point rules read) and every headline cell that holds a value. `compare` fails on:
  - a series whose set of bases gained a basis that is neither a declared handover point (config series_handover
    ordered_points) nor a declared component (config.DECLARED_COMPONENTS);
  - a headline that held a value before and holds none after (config.REGRESSION_ALLOWLIST answers it, as the build's
    own continuity guard does — and an answered loss is PRINTED, "ACCEPTED: <project> <headline> — <reason> (accepted
    <date>)", never silent, never counted: P2e-4, the same list sanity_hits.json carries under "accepted");
  - a headline whose text names measuring_point_changed, even one blank in the baseline too (G9 C3) — no allowance.
"Before" is the baseline committed beside the tests (tests/fixtures/guard_baseline.json), written by the last accepted
code; "after" is the code under test. A legitimate change of basis is declared in config, then the baseline rewritten:

    python measuring_guard.py --write tests/fixtures/guard_baseline.json
    python measuring_guard.py --compare tests/fixtures/guard_baseline.json
    python measuring_guard.py --newer metrics.db        # the checks on the live store (a copy): violations or OK
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROBE_DAYS = 7
MPC = "measuring_point_changed"


def _payloads() -> list[dict]:
    return [json.loads(f.read_text()) for f in sorted((ROOT / "fixtures").glob("real_*.json"))]


def formed_from_dump(p: dict, have: set) -> set:
    """R42d lane GP (Jake 2026-12-04): the series the build FORMS from the dump's own rows, which a probe would block —
    the build's derivations step aside when the series already holds rows. Read from the same config the build uses:
    the project's `fees_usd_from_native` target (build_workbook._native_fee_usd_views: native coin x same-day price),
    when the dump holds the native series and price_usd; and its config.REVENUE_FROM_FEES revenue target
    (build_workbook._revenue_from_fees_views: revenue = fees), when the fee series is held or itself formed."""
    import config
    formed = set()
    spec = p.get("fees_usd_from_native") or {}
    if spec and spec.get("native_metric") in have and "price_usd" in have:
        formed.add(spec.get("usd_metric", "fees_usd"))
    rf = config.REVENUE_FROM_FEES.get(p["name"])
    if rf and (rf["fees"] in have or rf["fees"] in formed):
        formed.add(rf["revenue"])
    return formed - have


def probe_rows(payload: dict) -> list[dict]:
    """One week of probe rows for every stored (not view-only) series of the project the dump does not hold."""
    import pandas as pd
    import config
    name, asof = payload["meta"]["project"], pd.Timestamp(payload["meta"]["asof"])
    p = config.PROJECT_BY_NAME.get(name)
    if p is None:
        return []
    # R42d lane BO: a series an append file adds (tests/real_dump.with_appends) is held — no probe row beside its rows
    sys.path.insert(0, str(ROOT / "tests"))
    from real_dump import with_appends
    have = {r["metric"] for r in with_appends(payload)["metrics"]}
    formed = formed_from_dump(p, have)     # R42d lane GP: a series the build forms from the dump's own rows
    out = []
    for m in sorted(config.metrics_for_project(p)):
        d = config.METRICS.get(m) or {}
        if m in have or d.get("view_only") or m in formed:
            continue
        for k in range(PROBE_DAYS, 0, -1):
            out.append({"date": str((asof - pd.Timedelta(days=k)).date()), "metric": m, "value": 1.0,
                        "source": f"probe:{m}", "tier": 3, "fetched_at": f"{asof.date()}T00:00:00Z"})
    return out


def headline_reader(wb, X, reader_path: Path):
    """P1-9 (Jake 2026-10-27): a headline the reader shows is read AT ITS NEW LOCATION (reader.HEADLINE_LOCATIONS);
    every other headline on the audit file, as before. Returns value(hc) for a _HEADLINE_CELLS entry."""
    import openpyxl
    import reader
    import xlcalc
    rwb = openpyxl.load_workbook(reader_path) if Path(reader_path).exists() and reader.HEADLINE_LOCATIONS else None
    RX = xlcalc.Workbook(rwb) if rwb is not None else None

    def value(hc):
        loc = reader.HEADLINE_LOCATIONS.get((hc["sheet"], hc["project"], hc["header"])) if rwb is not None else None
        sheet, ref, book, calc = (loc[0], loc[1], rwb, RX) if loc else (hc["sheet"], hc["cell"], wb, X)
        cell = book[sheet][ref]
        try:
            v = calc.value(sheet, cell.row, cell.column)
        except Exception:  # noqa: BLE001
            return None
        if loc:                                            # R45: the reader shows a code under its plain label; the
            import reader_words                            # guard judges the code as the baseline was written
            v = reader_words.old_code(v)
        return v
    return value


def build(out_dir: Path, probes: bool = True, previous: dict | None = None) -> dict:
    """Build on the fixture store (+ probes); the snapshot: bases per series, headline values, probed series — and, given
    a previous snapshot's headlines, sanity's own lost-headline guard (sanity.lost_headlines) on this build."""
    import pandas as pd
    sys.path.insert(0, str(ROOT / "tests"))
    sys.modules.setdefault("recalc", None)                 # no LibreOffice recalculation in a guard build
    import openpyxl
    import build_workbook as bw
    import store as sm
    import trajectory
    import xlcalc
    from real_dump import to_store
    import sanity
    out_dir = Path(out_dir)
    db = out_dir / "metrics.db"
    if db.exists():
        db.unlink()
    asofs, probed = [], {}
    for pl in _payloads():
        rows = probe_rows(pl) if probes else []
        if rows:
            probed[pl["meta"]["project"]] = sorted({r["metric"] for r in rows})
        to_store(dict(pl, metrics=pl["metrics"] + rows), db)
        asofs.append(pl["meta"]["asof"])
    from real_dump import build_asof
    asofs = [build_asof(_payloads())]
    sm.DB_PATH = str(db)
    st = sm.Store(str(db))
    path = out_dir / "wb.xlsx"
    try:
        bw.build_workbook(st, path, asof=pd.Timestamp(max(asofs)), reader_path=out_dir / "reader.xlsx")
    finally:
        st.close()
    bases = {}
    for (proj, metric), g in bw._LAST_GROUPS.items():
        if g is None or getattr(g, "empty", True) or "source" not in g:
            continue
        bases[f"{proj}|{metric}"] = sorted({trajectory.basis_of(metric, s) for s in g["source"].astype(str).unique()})
    wb = openpyxl.load_workbook(path)
    X = xlcalc.Workbook(wb)
    heads: dict = {}
    mpc: list = []
    head_value = headline_reader(wb, X, out_dir / "reader.xlsx")
    for hc in bw._HEADLINE_CELLS:
        v = head_value(hc)
        n = sanity.stated_number(v)
        if n is not None:
            heads.setdefault(hc["project"], {})[f"{hc['sheet'][:2]} | {hc['header']}"] = float(n)
        elif MPC in str(v or ""):
            mpc.append([hc["project"], f"{hc['sheet'][:2]} | {hc['header']}", str(v)[:200]])
    snap = {"asof": str(max(asofs)), "bases": bases, "headlines": heads, "probed": probed, "mpc_headlines": mpc}
    if previous is not None:
        snap["sanity_lost"] = [list(h) for h in sanity.lost_headlines(wb, previous, bw._HEADLINE_CELLS, "baseline")]
    return snap


def newer_series(db_path: str) -> list[tuple[str, str, str, str]]:
    """(project, metric, newest stored, newest in the fixtures or "none") for every series a store holds past the
    fixtures' cut — the series a fixture build can only exercise through probe rows (Round G8 item 0)."""
    import sqlite3
    fx = {}
    for pl in _payloads():
        name = pl["meta"]["project"]
        for r in pl["metrics"]:
            k = (name, r["metric"])
            fx[k] = max(fx.get(k, ""), str(r["date"])[:10])
    sys.path.insert(0, str(ROOT / "tests"))
    from real_dump import build_asof
    cut = build_asof(_payloads())[:10]
    con = sqlite3.connect(db_path)
    try:
        got = con.execute("SELECT project, metric, MAX(date) FROM metrics GROUP BY project, metric").fetchall()
    finally:
        con.close()
    names = {pl["meta"]["project"] for pl in _payloads()}
    return sorted((p, m, str(d)[:10], fx.get((p, m), "none")) for p, m, d in got
                  if p in names and str(d)[:10] > max(cut, fx.get((p, m), "")))


def live_check(db_path: str, baseline: dict) -> tuple[list[str], dict]:
    """ROUND G10 5d (Jake: `--newer metrics.db` printed 570 series and no verdict): the basis and lost-headline checks ON
    THE LIVE STORE. The workbook is built on a COPY of the store (the store itself is never written) at its newest day;
    then, per series, a basis outside the fixture baseline's real bases and the declared handover points / components,
    on a series that now holds more than one basis, is a violation (a series the fixtures held only as probe rows has
    no fixture basis: its bases must all be declared once there are two); a headline the PREVIOUS RUN'S SNAPSHOT held
    that this build does not (config.regression_allowance answers it), and a headline blanked by
    measuring_point_changed, are violations. Returns (violations, snapshot)."""
    import shutil
    import sqlite3
    import pandas as pd
    sys.path.insert(0, str(ROOT / "tests"))
    sys.modules.setdefault("recalc", None)
    import openpyxl
    import build_workbook as bw
    import config
    import sanity
    import store as sm
    import trajectory
    import xlcalc
    with tempfile.TemporaryDirectory() as d:
        db = Path(d) / "metrics.db"
        shutil.copyfile(db_path, db)
        # G11 A2: the as-of is the store's newest day NOT AFTER TODAY — a schedule or evidence row dated ahead (Plume's
        # unlock schedule) set it in the future, every window was empty and every headline read "lost"
        today = pd.Timestamp.now("UTC").tz_localize(None).normalize()
        con = sqlite3.connect(str(db))
        newest = con.execute("SELECT MAX(date) FROM metrics WHERE date <= ?", (str(today.date()) + "T23:59:59",)
                             ).fetchone()[0]
        con.close()
        asof = min(pd.Timestamp(newest).normalize(), today) if newest else today
        # ... and the run's own scope (portfolio.txt), as token_metrics builds: a parked project is not compared
        scope, _unknown = config.read_portfolio(ROOT / config.PORTFOLIO_FILE)
        sm.DB_PATH = str(db)
        st = sm.Store(str(db))
        path = Path(d) / "wb.xlsx"
        try:
            bw.build_workbook(st, path, asof=asof, only=scope or None, reader_path=Path(d) / "reader.xlsx")
        finally:
            st.close()
        bases = {}
        for (proj, metric), g in bw._LAST_GROUPS.items():
            if g is None or getattr(g, "empty", True) or "source" not in g:
                continue
            bases[f"{proj}|{metric}"] = sorted({trajectory.basis_of(metric, s) for s in g["source"].astype(str).unique()})
        wb = openpyxl.load_workbook(path)
        X = xlcalc.Workbook(wb)
        import export_snapshot as _es

        def value(sheet, row, col):
            try:
                return X.value(sheet, row, col)
            except Exception:  # noqa: BLE001
                return None
        # G12 C1: the live headlines by the SNAPSHOT'S OWN KEYS (Master columns included) — the previous snapshot is
        # compared key for key
        heads = _es.snapshot_heads(wb, value, bw._HEADLINE_CELLS, asof)
        # P1-9: a headline the reader shows is read there
        import reader as _rd
        head_value = headline_reader(wb, X, Path(d) / "reader.xlsx")
        for hc in bw._HEADLINE_CELLS:
            if (hc["sheet"], hc["project"], hc["header"]) in _rd.HEADLINE_LOCATIONS:
                n = sanity.stated_number(head_value(hc))
                k = f"{hc['sheet'][:2]} | {hc['header']}"
                if n is None:
                    (heads.get(hc["project"]) or {}).pop(k, None)
                else:
                    heads.setdefault(hc["project"], {})[k] = float(n)
        mpc = []
        for hc in bw._HEADLINE_CELLS:
            v = head_value(hc)
            if sanity.stated_number(v) is None and MPC in str(v or ""):
                mpc.append([hc["project"], f"{hc['sheet'][:2]} | {hc['header']}", str(v)[:200]])
    bad = live_basis_violations(bases, baseline)
    # LOST HEADLINES against the PREVIOUS RUN'S SNAPSHOT (export_snapshot, written at the end of every run) — the fixture
    # baseline's headlines are built with probe rows (a probed BUSINESS slot reads 1), so they are no "before" for a
    # live store
    import export_snapshot as _es
    prev_date, prev = _es.load_previous(asof - pd.Timedelta(days=1))
    declared: list = []
    lost, accepted = lost_against_previous(prev, heads, scope, prev_date, declared=declared)
    bad.extend(lost)
    for proj, head, text in mpc:
        bad.append(f"HEADLINE BLANKED BY {MPC} {proj} {head}: {text}")
    return bad, {"asof": str(asof.date()), "bases": bases, "headlines": heads, "mpc_headlines": mpc,
                 "previous": prev_date, "scope": scope, "accepted": accepted, "declared": declared}


def lost_against_previous(prev: dict | None, heads: dict, scope=None, prev_date: str = "",
                          on=None, declared: list | None = None) -> tuple[list[str], list[str]]:
    """live_check's LOST-HEADLINE check, on its own so it can be fed directly (P2e-4): (violations, ACCEPTED lines).
    A headline the previous snapshot held as a value and the live build does not is a violation — unless
    config.REGRESSION_ALLOWLIST accepts it, when it is PRINTED as an accepted loss, never silent, never counted."""
    import config
    import export_snapshot as _es
    bad, accepted = [], []
    for proj, cells in (prev or {}).items():
        if scope and proj not in scope:
            continue                                      # outside the run's scope: not this run's headline
        for head, v in cells.items():
            if not isinstance(v, float) or head in (heads.get(proj) or {}) or _es.is_attribute(head):
                continue                                  # G13 5: an attribute (identity / notes) is not a headline
            succ = renamed(proj, head, v, heads.get(proj) or {}, declared)
            if succ is True:
                continue                                  # PR1B.12: a declared rename / change, read at its new key
            allow = config.regression_allowance(proj, head, on=on)
            if allow:
                accepted.append(config.accepted_loss_line(proj, head, allow))
                continue
            bad.append(f"HEADLINE LOST {proj} {head}: {v:,.6g} in the {prev_date} snapshot, no value on the live store"
                       + lost_suffix(succ))
    return bad, accepted


def live_basis_violations(bases: dict, baseline: dict) -> list[str]:
    """live_check's BASIS check (G10 5d), on its own so it can be fed bases directly (P2c-1): per series holding more
    than one basis, a basis outside the fixture baseline's real bases and the declared handover points / components."""
    bad = []
    for key, now in sorted(bases.items()):
        if len(now) < 2:
            continue
        proj, metric = key.split("|", 1)
        was = {b for b in (baseline.get("bases") or {}).get(key) or () if not str(b).startswith("probe:")}
        new = set(now) - was - _declared(proj, metric)
        if new and not _nested_growth(proj, metric, set(now) | was):
            bad.append(f"BASIS {proj} {metric}: {sorted(new)} beside {sorted(set(now) - new)} with no declared handover "
                       f"or component")
    return bad


def _nested_growth(project: str, metric: str, bases: set) -> bool:
    """A declared wallet-set growth (series_handover nested_sums, G11 C1): every basis a summed point whose component
    sets form one chain under inclusion — the set grew, nothing was swapped."""
    import build_workbook as bw
    import config
    # P2b-2: a declared restatement's pending handover is a declared growth whether or not this process built the store
    decl = config.declared_handover(project, metric) or (config.restatement(project, metric) or {}).get("pending_handover")
    if not (decl or {}).get("nested_sums"):
        return False
    sets = sorted((bw.sum_components(b) for b in bases), key=len)
    return all(a <= b for a, b in zip(sets, sets[1:]))


def _declared(project: str, metric: str) -> set:
    """Bases a series may gain: its declared handover points and declared components."""
    import config
    import trajectory
    out = set()
    for pt in ((config.declared_handover(project, metric) or {}).get("ordered_points") or ()):
        out.add(trajectory.basis_of(metric, pt))
    for c in (getattr(config, "DECLARED_COMPONENTS", {}) or {}).get((project, metric), ()):
        out.add(trajectory.basis_of(metric, c.get("source", "")))
    # a DECLARED ZERO (config.DECLARED_ZERO, G10 3b: Sky's Stage 2 burn before its first row) is the series' own
    # declaration — the build never counts it as a measuring point (aggregate drops declared:zero from the points)
    if (project, metric) in (getattr(config, "DECLARED_ZERO", {}) or {}):
        out.add(trajectory.basis_of(metric, "declared:zero[x]"))
    # a DECLARED REPLACEMENT (config.MEASURED_BUYBACK, G11 B9: Pendle's buyback = its own per-epoch distribution) — the
    # measured series and its priced twin are the declared points of the buyback columns
    mb = (getattr(config, "MEASURED_BUYBACK", {}) or {}).get(project)
    if mb and metric in mb.get("points", {}):
        out.add(trajectory.basis_of(metric, mb["points"][metric]))
    # R21 (item 5, Jake 2026-11-25): the buyback read from the contract (MEASURED_BUYBACK chain_metric) carries its own
    # rows' source — on the guard's probe store that is the probe of the chain metric, never another measuring point
    if mb and mb.get("chain_metric") and metric in ("actual_buyback_tokens", "actual_buyback_usd"):
        out.add(trajectory.basis_of(metric, f"probe:{mb['chain_metric']}"))
    return out


def compare(before: dict, after: dict, accepted: list | None = None, on=None, declared: list | None = None) -> list[str]:
    """Every undeclared new basis of an existing series, and every headline lost. A lost headline
    config.REGRESSION_ALLOWLIST accepts is not a violation: its ACCEPTED line goes to `accepted` (P2e-4). A headline
    whose key has a declared successor (config.HEADLINE_RENAMES) holding a value is not lost: its RENAMED / CHANGE OF
    QUANTITY line goes to `declared` (PR1B.12)."""
    import config
    bad = []
    for key, now in after["bases"].items():
        was = before["bases"].get(key)
        if was is None:
            continue                                      # a new series is not a change of basis
        proj, metric = key.split("|", 1)
        new = set(now) - set(was) - _declared(proj, metric)
        if new and not _nested_growth(proj, metric, set(now) | set(was)):
            bad.append(f"BASIS {proj} {metric}: {sorted(new)} added to {was} with no declared handover or component")
    for proj, cells in before["headlines"].items():
        for head, v in cells.items():
            if head in (after["headlines"].get(proj) or {}):
                continue
            succ = renamed(proj, head, v, after["headlines"].get(proj) or {}, declared)
            if succ is True:
                continue                                  # PR1B.12: a declared rename / change, read at its new key
            allow = config.regression_allowance(proj, head, on=on)
            if allow:
                if accepted is not None:
                    accepted.append(config.accepted_loss_line(proj, head, allow))
                continue
            bad.append(f"HEADLINE LOST {proj} {head}: {v:,.6g} before, no value after" + lost_suffix(succ))
    # G9 C3: a headline blanked by a change of measuring point fails whatever the baseline held — blank before too
    for proj, head, text in after.get("mpc_headlines") or ():
        bad.append(f"HEADLINE BLANKED BY {MPC} {proj} {head}: {text}")
    return bad


def renamed(project: str, head: str, was: float, now: dict, declared: list | None):
    """PR1B.12: a headline key absent now, read through config.HEADLINE_RENAMES. True when its declared successor holds
    a value now (the RENAMED / CHANGE OF QUANTITY line appended to `declared`: listed, never counted); the successor
    record when one is declared but reads no value (still a HEADLINE LOST, said so); None when nothing is declared."""
    import config
    succ = config.headline_successor(project, head)
    if succ is None or not isinstance(now.get(succ["to"]), float):
        return succ
    if declared is not None:
        sq = succ.get("same_quantity_at")
        declared.append(config.declared_rename_line(project, head, was, succ, now[succ["to"]],
                                                    now.get(sq) if sq else None))
    return True


def lost_suffix(succ) -> str:
    """The HEADLINE LOST line's tail when the lost key has a declared successor that reads no value either."""
    if not isinstance(succ, dict):
        return ""
    return (f" (declared {'renamed' if succ['kind'] == 'rename' else 'changed'} to {succ['to']} ({succ['ref']}, "
            f"{succ['date']}): no value there either)")


def print_declared(lines: list) -> None:
    """PR1B.12: every declared rename / change of quantity the comparison crossed — listed, not counted."""
    print(f"DECLARED RENAMES / CHANGES OF QUANTITY (config.HEADLINE_RENAMES) — {len(lines)}, listed, not counted")
    for line in lines:
        print("  " + line)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", help="build and write the baseline snapshot to this path")
    g.add_argument("--compare", help="build and compare with this baseline snapshot")
    g.add_argument("--newer", metavar="DB", help="the basis and lost-headline checks on this (live) store, built on a "
                                                 "copy; with --list, the series it holds past the fixtures' cut")
    ap.add_argument("--list", action="store_true", help="with --newer: list every series newer than the fixtures")
    a = ap.parse_args(argv)
    if a.newer:
        rows = newer_series(a.newer)
        print(f"SERIES NEWER THAN THE FIXTURES — {len(rows)} (the count only; the checks below are the verdict)")
        if a.list:
            for p, m, d, f in rows:
                print(f"  {p:<14} {m:<48} stored to {d}  fixtures to {f}")
        # G10 5d: the verdict — the basis and lost-headline checks run on (a copy of) the live store
        base = json.loads((ROOT / "tests" / "fixtures" / "guard_baseline.json").read_text(encoding="utf-8"))
        bad, snap = live_check(a.newer, base)
        print(f"LIVE STORE (built on a copy, as of {snap['asof']}): {len(snap['bases'])} series, "
              f"{sum(len(v) for v in snap['headlines'].values())} headlines with a value; scope "
              f"{len(snap['scope']) or 'every'} project(s) (portfolio.txt); lost headlines judged "
              + (f"against the {snap['previous']} snapshot" if snap["previous"] else
                 "against NO snapshot (none on file before the store's last day — export_snapshot writes one at the end "
                 "of every run): only the basis and measuring_point_changed checks ran"))
        print(f"MEASURING-POINT GUARD ON THE LIVE STORE — {len(bad)} violation(s)")
        for b in bad:
            print("  " + b)
        print_accepted(snap.get("accepted") or [])
        print_declared(snap.get("declared") or [])
        print("VERDICT: " + ("OK — no undeclared basis, no lost headline" if not bad else
                             f"{len(bad)} VIOLATION(S) — each line above"))
        return 1 if bad else 0
    base = json.loads(Path(a.compare).read_text(encoding="utf-8")) if a.compare else None
    with tempfile.TemporaryDirectory() as d:
        snap = build(Path(d), previous=(base or {}).get("headlines"))
    if a.write:
        Path(a.write).write_text(json.dumps(snap, indent=1, sort_keys=True), encoding="utf-8")
        print(f"baseline written: {len(snap['bases'])} series, "
              f"{sum(len(v) for v in snap['headlines'].values())} headlines with a value, "
              f"{sum(len(v) for v in snap['probed'].values())} probed series")
        return 0
    accepted: list = []
    declared: list = []
    bad = compare(base, snap, accepted, declared=declared)
    print(f"MEASURING-POINT GUARD — {len(bad)} violation(s)")
    for b in bad:
        print("  " + b)
    print_accepted(accepted)
    print_declared(declared)
    # P2e-4: sanity's own lost-headline rule on the same build, split by the same list (sanity.hits_payload — the body
    # of sanity_hits.json): open hits counted, accepted losses listed apart
    body = sanity_split(snap.get("sanity_lost") or [])
    print(f"SANITY lost_headlines on the same build — {len(body['hits'])} hit(s), {len(body['accepted'])} accepted")
    for p, _rule, msg in body["hits"]:
        print(f"  {p}: {msg[:200]}")
    for r in body["accepted"]:
        print(f"  {r['line']}")
    return 1 if bad else 0


def sanity_split(lost: list) -> dict:
    """sanity's lost-headline hits as sanity_hits.json carries them: {"hits": open, "accepted": records}."""
    import sanity
    return sanity.hits_payload("", "", [tuple(h) for h in lost])


def print_accepted(lines: list) -> None:
    """P2e-4: every accepted loss, one line each — listed, not counted as a violation."""
    print(f"ACCEPTED LOSSES (config.REGRESSION_ALLOWLIST) — {len(lines)}, listed, not counted")
    for line in lines:
        print("  " + line)


if __name__ == "__main__":
    import progress
    progress.line_buffered()
    sys.exit(main())
