"""R37 (Jake 2026-12-01): mark a fresh dump as AS-OF EXEMPT, the way Solana's dump was marked in R24.

A dump read today is a later vintage than the 2026-10-13 dumps the frozen projects are pinned to. Two things follow:
  * its meta gets `asof_exempt`, so tests/real_dump.build_asof leaves it out and it cannot age every frozen cell;
  * its gap_report / run_log rows take the run id of the newest non-exempt dump, because the store reads the gap report
    of the LATEST run id: a newer id would drop every other dump's gap rows from the build. The original ids are kept
    in meta.run_id_note. Since R42c lane GR the loader no longer depends on it: it gives every dump's own latest gap
    run one shared run id at load time (tests/real_dump.LATEST_GAP_RUN), comparing by timestamp, which this keeps.
The review_queue rows are NOT rewritten here (R42b lane RF): the loader gives every dump's own latest review run one
shared run id at load time (tests/real_dump.LATEST_REVIEW_RUN), exempt or not, so no dump's review flags depend on when
another was dumped. Their timestamps (and the run log's, kept above) are what the loader compares.
Nothing else in the dump changes: no value, date or source is touched.

    python dump_fixture.py --project Aave     # writes dumps/real_aave.json (git-ignored)
    python exempt_dump.py --project Aave      # reads dumps/real_aave.json, writes fixtures/real_aave.json (exempt)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tests"))


def vintage_run_id(skip: Path) -> str:
    """The newest run id in the gap reports of the non-exempt dumps in fixtures/ (the 2026-10-13 vintage)."""
    ids = []
    for f in sorted((ROOT / "fixtures").glob("real_*.json")):
        if f.resolve() == skip.resolve():
            continue
        pl = json.loads(f.read_text(encoding="utf-8"))
        if (pl.get("meta") or {}).get("asof_exempt"):
            continue
        ids += [r["run_id"] for r in pl.get("gap_report") or [] if r.get("run_id")]
    if not ids:
        raise SystemExit("no non-exempt dump with a gap report in fixtures/ - nothing to take the run id from")
    return max(ids)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):      # R40: utf-8 on Windows PowerShell 5.1 (cp1252 crashed on '\u2212')
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True)
    ap.add_argument("--src", default=None, help="the dump to read (default: dumps/real_<project>.json, where "
                                                "dump_fixture.py writes; else the fixture itself)")
    ap.add_argument("--path", default=None, help="the fixture to write (default: tests/real_dump.dump_path(project), "
                                                 "i.e. fixtures/real_<project>.json)")
    ap.add_argument("--replace-frozen-dump", action="store_true",
                    help="replace a FROZEN project's dump anyway (every frozen cell of the project then moves and must be "
                         "declared); without it a frozen project is refused")
    a = ap.parse_args()
    # R42d (Jake 2026-12-04): a frozen project's dump is never replaced wholesale by accident — 2b40a51 replaced Pendle's
    # 2026-10-13 dump with a live one and moved 238 frozen cells (and Hyperliquid's A3 rank). The same refusal as
    # dump_fixture.py's, with an explicit override for a deliberate, declared re-freeze. New series for a frozen project
    # go in through an append file cut to the frozen dump's range (fixtures/r42d_*.json), not a re-dump.
    sys.path.insert(0, str(ROOT))
    import config
    if a.project in getattr(config, "FROZEN_PROJECTS", {}) and not a.replace_frozen_dump:
        print(f"REFUSED: {a.project} is frozen — its dump stays exactly as it is (Jake 2026-11-16; R42d 2026-12-04). "
              f"Add new series through an append file, or pass --replace-frozen-dump for a deliberate re-freeze whose "
              f"moves are declared.")
        return 2
    from real_dump import dump_path
    path = Path(a.path) if a.path else dump_path(a.project, None)
    if a.src:
        src = Path(a.src)
    else:                    # R38: dump_fixture.py writes dumps/ (git-ignored); the build reads fixtures/
        src = ROOT / "dumps" / path.name
        if not src.exists():
            src = path
    if not src.exists():
        raise SystemExit(f"{src} not found - run `python dump_fixture.py --project {a.project}` first")
    pl = json.loads(src.read_text(encoding="utf-8"))
    meta = pl.setdefault("meta", {})
    vid = vintage_run_id(path)
    old = sorted({r.get("run_id") for t in ("gap_report", "run_log") for r in pl.get(t) or [] if r.get("run_id")})
    for t in ("gap_report", "run_log"):
        for r in pl.get(t) or []:
            if r.get("run_id"):
                r["run_id"] = vid
    meta["asof_exempt"] = (f"R37: read {meta.get('asof')}, later than the 2026-10-13 vintage of the other dumps; it must "
                           f"not set the build's as-of (tests/real_dump.build_asof). Same treatment as Solana's (R24).")
    meta["run_id_note"] = (f"gap_report / run_log rows carry the run id {vid} of the newest 2026-10-13 vintage (was "
                           f"{old[:3]}{' ...' if len(old) > 3 else ''}): the store reads the gap report of the LATEST "
                           f"run id, so a newer id would drop every other dump's gap rows from the build")
    # R38: never leave a non-exempt dump in fixtures/ — write beside it, read it back, check, then replace
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(pl, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    back = json.loads(tmp.read_text(encoding="utf-8"))
    bad = [r.get("run_id") for t in ("gap_report", "run_log") for r in back.get(t) or []
           if r.get("run_id") and r["run_id"] != vid]
    if not (back.get("meta") or {}).get("asof_exempt") or bad:
        tmp.unlink()
        raise SystemExit(f"REFUSED: the rewritten dump is not exempt ({len(bad)} run id(s) not {vid}); "
                         f"{path.name} left as it was")
    tmp.replace(path)
    print(f"{src} -> {path}: asof {meta.get('asof')} marked asof_exempt; {len(old)} run id(s) -> {vid}; "
          f"{len(pl.get('metrics') or [])} metric rows unchanged")
    return 0


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    raise SystemExit(main())
