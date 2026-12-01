"""R37 (Jake 2026-12-01): mark a fresh dump as AS-OF EXEMPT, the way Solana's dump was marked in R24.

A dump read today is a later vintage than the 2026-10-13 dumps the frozen projects are pinned to. Two things follow:
  * its meta gets `asof_exempt`, so tests/real_dump.build_asof leaves it out and it cannot age every frozen cell;
  * its gap_report / run_log rows take the run id of the newest non-exempt dump, because the store reads the gap report
    of the LATEST run id: a newer id would drop every other dump's gap rows from the build. The original ids are kept
    in meta.run_id_note.
Nothing else in the dump changes: no value, date or source is touched.

    python exempt_dump.py --project Aave
    python exempt_dump.py --project Pyth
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
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True)
    ap.add_argument("--path", default=None, help="default: tests/real_dump.dump_path(project)")
    a = ap.parse_args()
    if a.path:
        path = Path(a.path)
    else:
        from real_dump import dump_path
        path = dump_path(a.project, None)
    if not path.exists():
        raise SystemExit(f"{path} not found - run `python dump_fixture.py --project {a.project}` first")
    pl = json.loads(path.read_text(encoding="utf-8"))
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
                           f"{old[:3]}{' ...' if len(old) > 3 else ''}): the store reads the gap report of the LATEST run id, so a newer id would drop "
                           f"every other dump's gap rows from the build")
    path.write_text(json.dumps(pl, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{path.name}: asof {meta.get('asof')} marked asof_exempt; {len(old)} run id(s) -> {vid}; "
          f"{len(pl.get('metrics') or [])} metric rows unchanged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
