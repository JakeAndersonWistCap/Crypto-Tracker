"""run_all.py: rerun the accuracy audit's tools in order on one store and one build (weekend round, lane 1).

    python charlie_tools/run_all.py <metrics.db> <folder holding both workbooks> --out-dir <a scratch folder>
        [--asof YYYY-MM-DD] [--basis coingecko|fec5861] [--cg-markets logs/charlie_cg_markets.json] [--skip-network]

The steps, each also a command of its own (charlie_tools/README.md):
    1 compare_workbook.py   the second calculation against the workbook, for the basis asked
    2 trace.py              docs/accuracy_trace.csv
    3 sense_checks.py       the sense checks
    4 series_health.py      jumps, flat runs, gaps and stale series
    5 fresh_read.py         the last 7 stored days against the public sources (network)
    6 outside_sources.py    refresh charlie_tools/outside_sources.json (network)
    7 accuracy_audit.py     docs/accuracy_audit.csv
COPY THE STORE FIRST and pass the copy: these tools only read, but Jake's live store is never opened in place.
The run stops at the first step that fails. Nothing here builds a workbook or writes to a store.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("db")
    ap.add_argument("folder")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--asof", default=None)
    ap.add_argument("--basis", default="coingecko", choices=("coingecko", "fec5861"))
    ap.add_argument("--cg-markets", default=None)
    ap.add_argument("--skip-network", action="store_true")
    a = ap.parse_args(argv)
    os.makedirs(a.out_dir, exist_ok=True)
    asof = ["--asof", a.asof] if a.asof else []
    py = sys.executable
    steps = [
        ("1 compare", [py, os.path.join(HERE, "compare_workbook.py"), a.db, a.folder, "--basis", a.basis,
                       "--out", os.path.join(a.out_dir, f"recompute_compare_{a.basis}.csv")] + asof),
        ("2 trace", [py, os.path.join(HERE, "trace.py"), a.db, a.folder] + asof),
        ("3 sense checks", [py, os.path.join(HERE, "sense_checks.py"), a.db, a.folder, "--basis", a.basis,
                            "--out", os.path.join(a.out_dir, f"sense_checks_{a.basis}.csv")] + asof),
        ("4 series health", [py, os.path.join(HERE, "series_health.py"), a.db,
                             "--out", os.path.join(a.out_dir, "series_health.csv")] + asof),
    ]
    if not a.skip_network:
        steps.append(("5 fresh read", [py, os.path.join(HERE, "fresh_read.py"), a.db, "--out-dir", a.out_dir] + asof))
        steps.append(("6 outside sources", [py, os.path.join(HERE, "outside_sources.py"), a.db] + asof +
                      (["--cg-markets", a.cg_markets] if a.cg_markets else [])))
    steps.append(("7 accuracy audit", [py, os.path.join(HERE, "accuracy_audit.py"), a.db, a.folder, "--basis", a.basis] + asof))
    for name, cmd in steps:
        log = os.path.join(a.out_dir, name.replace(" ", "_") + ".log")
        print(f"== step {name} -> {log}", flush=True)
        with open(log, "w", encoding="utf-8") as fh:
            rc_ = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT).returncode
        with open(log, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        for ln in [x for x in lines if not x.startswith("  ")][-4:]:
            print("   " + ln[:200])
        if rc_ != 0:
            print(f"STOPPED: step {name} exited {rc_}; see {log}")
            return rc_
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
