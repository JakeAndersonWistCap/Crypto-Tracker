#!/usr/bin/env python3
"""charlie_cg_markets.py - ONE read of CoinGecko's /coins/markets for the projects in portfolio.txt, run on Jake's
machine with his key (Jake 2026-12-11, A3: the outside value for price, market cap and FDV). It writes
logs/charlie_cg_markets.json and prints counts only. It writes nothing to the store.

    python charlie_cg_markets.py

The key is read from .env (COINGECKO_API_KEY) and sent only as a header; it is never printed or written.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> int:
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except Exception:  # noqa: BLE001
        pass
    sys.path.insert(0, str(ROOT))
    import config
    names = [n.strip() for n in (ROOT / "portfolio.txt").read_text(encoding="utf-8").splitlines() if n.strip()] \
        if (ROOT / "portfolio.txt").exists() else sorted(config.FROZEN_PROJECTS)
    ids = {config.PROJECT_BY_NAME[n]["coingecko_id"]: n for n in names if config.PROJECT_BY_NAME[n].get("coingecko_id")}
    headers = {"User-Agent": "token-metrics-check/1.0"}
    key = os.environ.get("COINGECKO_API_KEY", "").strip()
    if key:
        headers["x-cg-demo-api-key"] = key
    url = ("https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&per_page=250&ids=" + ",".join(sorted(ids)))
    rows = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60))
    out = {"read_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "projects": {}}
    for r in rows:
        name = ids.get(r.get("id"))
        if name:
            out["projects"][name] = {k: r.get(k) for k in ("id", "current_price", "market_cap", "fully_diluted_valuation",
                                                           "circulating_supply", "total_supply", "last_updated")}
    (ROOT / "logs").mkdir(exist_ok=True)
    (ROOT / "logs" / "charlie_cg_markets.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    missing = sorted(set(ids.values()) - set(out["projects"]))
    print(f"projects read: {len(out['projects'])} of {len(ids)}" + (f"; not returned: {', '.join(missing)}" if missing else ""))
    print("written: logs/charlie_cg_markets.json")
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main())
