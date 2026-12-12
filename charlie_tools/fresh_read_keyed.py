#!/usr/bin/env python3
"""fresh_read_keyed.py: the keyed half of the fresh source read. It runs on Jake's laptop only (weekend round, lane 1 c).

    python charlie_tools\\fresh_read_keyed.py [--db metrics.db] [--days 7]

It re-reads the last 7 stored days of the CoinGecko series behind the headlines and prints only counts and the days
that are more than 2% off. It reads the store read-only and writes nothing to it. It writes
logs/fresh_read_keyed.json (figures only, no key).

What it reads, with the key from .env (COINGECKO_API_KEY), sent only as a header by the repo's own adapter:
    /coins/{id}/market_chart   one call per project, through fetch.coingecko.CoinGecko.market_chart, the same history
                               read the daily run uses. It gives the 00:00 UTC price and market cap of each past day,
                               and the supply they imply (market cap / price).
    /coins/markets             one call for all projects: today's circulating supply, total supply and FDV.
It compares:
    price_usd, market_cap_usd          each of the last 7 stored days before today, against the re-read day
    circulating_supply                 the same days, against market cap / price of the re-read
    circulating_supply, total_supply, fdv_usd   the stored row of today, if the store holds one, against /coins/markets
A stored day the re-read does not serve is counted and named, never judged.
The other keyed series (Etherscan-family explorer scans, Alchemy log scans, NearBlocks, BigQuery) are not re-read
here: each is a scan the daily run itself repeats over its trailing window, and a second full scan would spend the
same quota again. docs/weekend_audit_prep.md lists them.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sqlite3
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOL = 0.02


def stored(con, project: str, metric: str, since: str) -> dict:
    return {d[:10]: (v, s or "") for d, v, s in con.execute(
        "SELECT date, value, source FROM metrics WHERE project=? AND metric=? AND date>=? AND value IS NOT NULL "
        "ORDER BY date", (project, metric, since))}


def gap(a: float, b: float) -> float:
    base = max(abs(a), abs(b))
    return (a - b) / base if base else 0.0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="the keyed fresh read: CoinGecko, last stored days")
    ap.add_argument("--db", default=None, help="the store (default: TOKEN_METRICS_DB or metrics.db in the repo root)")
    ap.add_argument("--days", type=int, default=7)
    a = ap.parse_args(argv)
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except Exception:  # noqa: BLE001
        pass
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "charlie_tools"))
    import pandas as pd
    import config
    from fetch.base import install_redaction
    from fetch.coingecko import CoinGecko
    import recompute as rc
    install_redaction()
    db = a.db or os.environ.get("TOKEN_METRICS_DB") or str(ROOT / "metrics.db")
    if not Path(db).exists():
        print(f"NO STORE at {db} - nothing read")
        return 2
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True)
    names = rc.project_names(str(ROOT / "docs" / "charlie_check.csv"))
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    since = (dt.date.fromisoformat(today) - dt.timedelta(days=a.days + 20)).isoformat()
    api = CoinGecko()
    off, compared, unserved, failed = [], 0, [], []
    out = {"read_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "tolerance": TOL, "rows": []}

    def judge(project, series, day, have, fresh, how):
        nonlocal compared
        compared += 1
        g = gap(have, fresh)
        row = {"project": project, "series": series, "day": day, "stored": have, "source": fresh,
               "gap_pct": round(100 * g, 3), "how": how}
        out["rows"].append(row)
        if abs(g) > TOL:
            off.append(row)

    # 1. the history read, one call per project
    for name in names:
        p = config.PROJECT_BY_NAME[name]
        cid = p.get("coingecko_id")
        if not cid:
            continue
        try:
            frames = dict(api.market_chart(cid, name, a.days + 6))
        except Exception as e:  # noqa: BLE001
            failed.append(f"{name}: market_chart {type(e).__name__}")
            continue
        fresh = {}
        for what, key in (("price", "price_usd"), ("market cap", "market_cap_usd"), ("implied supply", "circulating_supply")):
            f = frames.get(what)
            if f is None or f.empty:
                continue
            fresh[key] = {pd.Timestamp(d).strftime("%Y-%m-%d"): float(v) for d, v in zip(f["date"], f["value"])}
        for series in ("price_usd", "market_cap_usd", "circulating_supply"):
            have = stored(con, name, series, since)
            days = [d for d in sorted(have) if d < today and have[d][1].startswith("coingecko")][-a.days:]
            for d in days:
                if d not in fresh.get(series, {}):
                    unserved.append(f"{name} {series} {d}")
                    continue
                if have[d][0] == 0 or fresh[series][d] == 0:
                    off.append({"project": name, "series": series, "day": d, "stored": have[d][0],
                                "source": fresh[series][d], "gap_pct": None, "how": "one side is 0"})
                    compared += 1
                    continue
                how = "market_chart 00:00 UTC point" if series != "circulating_supply" else "market cap / price of the re-read"
                if d == days[-1]:
                    how += "; the newest stored day, a live read unless a later run refreshed it"
                judge(name, series, d, have[d][0], fresh[series][d], how)

    # 2. today's supply figures, one call for all
    ids = {config.PROJECT_BY_NAME[n]["coingecko_id"]: n for n in names if config.PROJECT_BY_NAME[n].get("coingecko_id")}
    headers = {"User-Agent": "token-metrics-check/1.0"}
    key = os.environ.get("COINGECKO_API_KEY", "").strip()
    if key:
        headers["x-cg-demo-api-key"] = key
    try:
        url = "https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&per_page=250&ids=" + ",".join(sorted(ids))
        rows = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60))
    except Exception as e:  # noqa: BLE001
        rows = []
        failed.append(f"/coins/markets {type(e).__name__}")
    not_today = 0
    for r in rows:
        name = ids.get(r.get("id"))
        if not name:
            continue
        for series, k in (("circulating_supply", "circulating_supply"), ("total_supply", "total_supply"),
                          ("fdv_usd", "fully_diluted_valuation")):
            have = stored(con, name, series, today)
            if today not in have or not have[today][1].startswith("coingecko") or r.get(k) in (None, 0):
                not_today += 1
                continue
            judge(name, series, today, have[today][0], float(r[k]), "/coins/markets now")
    con.close()
    (ROOT / "logs").mkdir(exist_ok=True)
    out.update(compared=compared, off=len(off), unserved=unserved, failed=failed)
    (ROOT / "logs" / "fresh_read_keyed.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"store: {Path(db).name}; today (UTC) {today}; projects {len(names)}")
    print(f"days compared: {compared}; more than 2% off: {len(off)}; stored days the re-read did not serve: {len(unserved)}; "
          f"today's rows not in the store yet: {not_today}; reads that failed: {len(failed)}")
    for r in off:
        g = "n/a" if r["gap_pct"] is None else f"{r['gap_pct']:+.2f}%"
        print(f"  OFF {r['project']:<13} {r['series']:<20} {r['day']} stored {r['stored']:.8g} source {r['source']:.8g} ({g}) [{r['how']}]")
    for u in unserved[:40]:
        print(f"  NOT SERVED {u}")
    for f in failed:
        print(f"  FAILED {f}")
    print("written: logs/fresh_read_keyed.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
