"""make_series_cadence.py: copy the cadence facts of the headline series into series_cadence.json.

    python charlie_tools/make_series_cadence.py

series_health.py must not import build code, so the cadence of each series is kept as data. This helper is the one
place that reads config: it asks config.series_cadence for every stored series a headline rule reads and writes the
answers down. Rerun it when a cadence declaration changes. It is a copy of facts, not a check.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(HERE, ".."))
import recompute as rc                                   # noqa: E402
import fresh_read as fr                                  # noqa: E402


def main() -> int:
    import config                                        # noqa: PLC0415
    names = rc.project_names()
    out = {}
    for (p, m) in sorted(fr.headline_series(names)):
        cad, why = config.series_cadence(p, m)
        out[f"{p}|{m}"] = {"cadence": cad, "why": why}
    path = os.path.join(HERE, "series_cadence.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"copied_on": dt.date.today().isoformat(), "from": "config.series_cadence",
                   "rule": {"daily": "current when the last day held is the as-of day or the day before",
                            "weekly": "current when the last day held is at most 13 days before the as-of day",
                            "weekly read": "at most 7 days", "monthly": "the last complete month, or the one before it",
                            "declared Nd": "at most N days", "hand entry": "at most 100 days",
                            "event-driven and retired": "never behind"},
                   "series": out}, fh, indent=1, ensure_ascii=False)
    kinds = {}
    for v in out.values():
        kinds[v["cadence"]] = kinds.get(v["cadence"], 0) + 1
    print(f"wrote {path}: {len(out)} series; " + ", ".join(f"{k} {n}" for k, n in sorted(kinds.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
