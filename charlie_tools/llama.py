import json, urllib.request, time, sys
slugs = json.loads(sys.argv[1]); out = {}
H = {"User-Agent": "token-metrics-check/1.0"}
def get(u):
    for i in range(3):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=60))
        except Exception as e:
            err = str(e); time.sleep(2 + 3 * i)
    return {"error": err[:120]}
for proj, (slug, cgid) in slugs.items():
    rec = {}
    if slug:
        for dt in ("dailyFees", "dailyRevenue", "dailyHoldersRevenue"):
            j = get(f"https://api.llama.fi/summary/fees/{slug}?dataType={dt}")
            if "error" in j or not j.get("totalDataChart"):
                rec[dt] = None; continue
            chart = sorted(j["totalDataChart"])
            last = chart[-1][0]
            win = [v for t, v in chart if last - 89 * 86400 <= t <= last]
            rec[dt] = {"last_day": time.strftime("%Y-%m-%d", time.gmtime(last)), "days": len(win), "sum90": sum(win),
                       "annualised": sum(win) * 365 / len(win) if win else None, "total30d": j.get("total30d")}
    p = get(f"https://coins.llama.fi/prices/current/coingecko:{cgid}")
    c = (p.get("coins") or {}).get(f"coingecko:{cgid}") or {}
    rec["price"] = {"price": c.get("price"), "timestamp": c.get("timestamp")}
    out[proj] = rec
    print(proj, {k: (v.get("annualised") if isinstance(v, dict) and "annualised" in v else v) for k, v in rec.items()}, flush=True)
json.dump(out, open(sys.argv[2], "w"), indent=1)
