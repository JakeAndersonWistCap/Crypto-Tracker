"""docs/charlie_check.csv: python build_csv.py <after.json> <llama.json> <out.csv> [<charlie_cg_markets.json>]"""
import json, sys, csv
ours, llama, dst = json.load(open(sys.argv[1])), json.load(open(sys.argv[2])), sys.argv[3]
cg = json.load(open(sys.argv[4]))["projects"] if len(sys.argv) > 4 else {}
num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
REASON = {
 ("Near","fees, annualised"): "Ours adds NEAR Intents to the chain's own fees; DefiLlama's 'near' listing is the chain only.",
 ("Near","revenue, annualised"): "Ours adds NEAR Intents' revenue to the chain; DefiLlama's 'near' listing is the chain only.",
 ("Near","holder revenue, annualised"): "Ours adds NEAR Intents' buybacks to the chain's burn; DefiLlama's 'near' listing is the chain only.",
 ("Plume","fees, annualised"): "Ours is gas plus vault yield plus vault fees charged (your rule); DefiLlama's plume-mainnet is chain gas only.",
 ("Sky","fees, annualised"): "Ours is Block Analitica's monthly P&L (three complete months); DefiLlama takes daily run-rate snapshots.",
 ("Sky","revenue, annualised"): "Ours is Block Analitica's P&L less Savings less Staking over Sep-Nov; DefiLlama books income daily and lower (R45h: +$17.6m on income).",
 ("Pendle","fees, annualised"): "Ours adds Boros to Pendle v2; DefiLlama's pendle-v2 listing leaves Boros out.",
 ("Pendle","revenue, annualised"): "Ours adds Boros to Pendle v2; DefiLlama's pendle-v2 listing leaves Boros out.",
 ("Ether.fi","fees, annualised"): "Ours is fees net of the card's cashback; DefiLlama counts them gross.",
 ("Aethir","fees, annualised"): "Verified: DefiLlama's aethir fees are AethirCore prepayment deposits net of withdrawals; ours is Aethir's own reported network revenue.",
 ("Aethir","market cap"): "Aethir is the one project still on its own circulating rule (the exception): ours counts 25.5bn ATH circulating, CoinGecko 20.1bn.",
 ("Ethereum","FDV ÷ revenue"): "Follows our revenue (the fee burn on the S13 covered days) sitting 9.7% below DefiLlama's.",
 ("Near","FDV ÷ revenue"): "Follows the revenue gap: ours adds NEAR Intents to the chain; DefiLlama's 'near' listing is the chain only.",
 ("Sky","FDV ÷ revenue"): "Follows the revenue gap: ours is Block Analitica's P&L less Savings less Staking; DefiLlama books income daily and lower.",
 ("Pendle","FDV ÷ revenue"): "Follows the revenue gap: ours adds Boros to Pendle v2; DefiLlama's pendle-v2 listing leaves Boros out.",
 ("Maple","holder revenue, annualised"): "Verified: DefiLlama models holder revenue as a fixed share of revenue; ours is the SYRUP actually bought back, to the last complete month.",
}
rows = []
def add(p, head, ov, src, xv, xsrc, note=""):
    gap = (ov / xv - 1) * 100 if num(ov) and num(xv) and xv else None
    rows.append({"project": p, "headline": head, "our_value": ov if ov is not None else "", "our_source": src,
                 "outside_value": xv if xv is not None else "", "outside_source": xsrc,
                 "gap_pct": f"{gap:+.1f}" if gap is not None else "",
                 "reason_if_over_10pct": REASON.get((p, head), "") if gap is not None and abs(gap) > 10 else note})
for p, o in ours.items():
    L = llama.get(p, {}); C = cg.get(p, {})
    lp = (L.get("price") or {}).get("price")
    add(p, "price", o["price"], "All projects", C.get("current_price", lp), "CoinGecko /coins/markets" if C else "DefiLlama coins (CoinGecko id), until the CoinGecko read")
    add(p, "market cap", o["market_cap"], "Compare", C.get("market_cap"), "CoinGecko /coins/markets" if C else "pending: charlie_cg_markets.py on Jake's laptop")
    add(p, "FDV", o["fdv"], "All projects", C.get("fully_diluted_valuation"), "CoinGecko /coins/markets" if C else "pending: charlie_cg_markets.py on Jake's laptop")
    add(p, "free-float market cap", o["ffcap"], "All projects (ratio x holder revenue)", None, "no outside source publishes a free float")
    for head, k, dt in (("fees, annualised", "fees_ann", "dailyFees"), ("revenue, annualised", "revenue_ann", "dailyRevenue"),
                        ("holder revenue, annualised", "holder_revenue_ann", "dailyHoldersRevenue")):
        d = L.get(dt)
        add(p, head, o[k], "Compare 90 days x365/90" if k == "fees_ann" else "All projects",
            (d or {}).get("annualised"), f"DefiLlama {dt}, 90 days to {(d or {}).get('last_day')} x365/days" if d else "DefiLlama lists no such series")
    rv = L.get("dailyRevenue") or {}
    fdv_x = C.get("fully_diluted_valuation")
    add(p, "FDV ÷ revenue", o["fdv_revenue"], "All projects", fdv_x / rv["annualised"] if num(fdv_x) and num(rv.get("annualised")) and rv["annualised"] else None,
        "CoinGecko FDV ÷ DefiLlama revenue" if C else "pending CoinGecko FDV")
    add(p, "dilution % of market cap", o["dilution_mcap"], "All projects", None, "no outside source")
    add(p, "net holder yield", o["net_holder_yield"], "All projects", None, "no outside source")
    add(p, "Data label", o["data_label"], "All projects", None, "ours only")
with open(dst, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
over = [r for r in rows if r["gap_pct"] and abs(float(r["gap_pct"])) > 10]
print("rows", len(rows), "over 10%:", len(over))
for r in over: print(f"  {r['project']:13s} {r['headline']:28s} ours {r['our_value']!s:>16.14} outside {r['outside_value']!s:>16.14} gap {r['gap_pct']}%")
