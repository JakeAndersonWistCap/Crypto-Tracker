"""Headline values per project from a reader file's stored values: python extract2.py <reader.xlsx> <portfolio> <json out>"""
import json, sys, openpyxl
rd, port, dst = sys.argv[1:4]
wb = openpyxl.load_workbook(rd, data_only=True, read_only=True)
names = [l.strip() for l in open(port) if l.strip()]
def table(tab):
    rows = list(wb[tab].iter_rows(values_only=True))
    hr = next(i for i, r in enumerate(rows[:15]) if r and str(r[0] or "").strip() == "Project")
    heads = [str(h).strip() if h is not None else "" for h in rows[hr]]
    out = {}
    for r in rows[hr + 1:]:
        if r and r[0] in names and r[0] not in out:
            out[r[0]] = {h: v for h, v in zip(heads, r) if h}
    return out
ap, cp = table("All projects"), table("Compare")
H = {"price": (ap, "Price"), "market_cap": (cp, "Market cap"), "fdv": (ap, "FDV"), "fees_90d": (cp, "Fees, 90 days"),
     "revenue_ann": (ap, "Revenue (annualised)"), "holder_revenue_ann": (ap, "Holder revenue (annualised)"),
     "fdv_revenue": (ap, "FDV ÷ revenue"), "ffcap_holder_rev": (ap, "Free-float cap ÷ holder revenue"),
     "dilution_mcap": (ap, "Dilution % of market cap"), "net_holder_yield": (ap, "Net holder yield"), "data_label": (ap, "Data")}
res = {}
for n in names:
    r = {k: (t.get(n) or {}).get(h) for k, (t, h) in H.items()}
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
    r["fees_ann"] = r["fees_90d"] * 365 / 90 if num(r["fees_90d"]) else r["fees_90d"]
    r["ffcap"] = r["ffcap_holder_rev"] * r["holder_revenue_ann"] if num(r["ffcap_holder_rev"]) and num(r["holder_revenue_ann"]) else None
    res[n] = r
json.dump(res, open(dst, "w"), indent=1, default=str)
print("ok", len(res), sum(1 for r in res.values() if r["price"] is not None), "with price")
