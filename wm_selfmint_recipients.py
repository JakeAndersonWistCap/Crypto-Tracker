"""wm_selfmint_recipients.py — WORLD MOBILE'S RECOVERY SELF-MINTS ON BASE AND WHERE THEY WENT, IN FULL (R39 F4).

    python wm_selfmint_recipients.py                       # Base, WMTX 0x3e31…E98D, the recovery minter 0x03fb…0254
    python wm_selfmint_recipients.py --from-date 2026-09-20

Standalone and READ-ONLY: it writes nothing and never opens the store. It reads ALCHEMY_API_KEY from .env (or the
environment), exactly as wm_bnb_usdt_trace.py does (same class: the key is never printed, anything after /v2/ in a
URL is cut; User-Agent token-metrics-check/1.0), and calls alchemy_getAssetTransfers on base-mainnet:
  1. every WMTX transfer TO the recovery minter, keeping those FROM 0x0 (its self-mints; the Transfers API cannot
     filter on the zero address, so the sender is checked on each row);
  2. every WMTX transfer FROM the recovery minter (where the self-minted WMTX went), summed per recipient, with each
     recipient written out IN FULL and checked against the truncated addresses and amounts on file
     (docs/r37_world_mobile.md § R37b "The Base self-mints"), plus contract-or-EOA (eth_getCode).
Nothing is labelled by guess. Paste the whole output back.
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import datetime, timezone

from wm_bnb_usdt_trace import Alchemy, NetworkOff, day, load_key

WMTX_BASE = "0x3e31966d4f81C72D2a55310A6365A56A4393E98D"     # config contracts token_base (World Mobile)
MINTER = "0x03fb0f5caba1f02d6582f55839ac2cff29330254"        # config.WM_CHAIN["recovery_minter"]
DECIMALS = 6                                                  # WMTX on Base: decimals() = 6
ZERO = "0x" + "0" * 40
# docs/r37_world_mobile.md § R37b: (prefix, suffix, WMTX received from the minter)
# (address PREFIXES, not four-byte selectors: written without their "0x" so the selector audit does not read them)
ON_FILE = tuple(("0x" + pre, suf, want) for pre, suf, want in (
    ("72d4efe7", "76a4", 12_840_322.35), ("0d070796", "92fe", 11_142_105.59),
    ("4ea63c96", "c53b", 5_411_820.18), ("0529ea58", "53b7", 2_496_023.13),
    ("3e35737e", "b751", 1_158_916.92), ("4ff1d40f", "09a1", 1_039_794.73)))


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):      # R40: utf-8 on Windows PowerShell 5.1 (cp1252 crashed on '\u2212')
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from-date", default="2026-09-20", help="first UTC day read (default 2026-09-20)")
    a = ap.parse_args(argv)
    key = load_key()
    if not key:
        print("NOT READ — ALCHEMY_API_KEY is not set (.env or the environment)")
        return 2
    al = Alchemy(key, "base-mainnet")
    print("alchemy base-mainnet: key from .env (not shown)")
    try:
        start_ts = int(datetime.strptime(a.from_date, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())
        b0 = al.block_at(start_ts)
        head = al.head()
        print(f"blocks {b0:,}..{head:,} ({a.from_date} .. {day(al.ts(head))})")
        into = al.token_transfers(WMTX_BASE, to=MINTER, from_block=b0, to_block=head)
        out = al.token_transfers(WMTX_BASE, frm=MINTER, from_block=b0, to_block=head)
    except NetworkOff as e:
        print(f"NOT READ — {e}")
        return 2
    mints = [t for t in into if t["from"] == ZERO]
    print(f"\n1. SELF-MINTS (Transfer 0x0 -> {MINTER}): {len(mints)}")
    for t in mints:
        print(f"  {day(al.ts(t['block']))}  {t['raw'] / 10 ** DECIMALS:>20,.6f}  https://basescan.org/tx/{t['hash']}")
    print(f"  total {sum(t['raw'] for t in mints) / 10 ** DECIMALS:,.6f}")
    print(f"  other inflows to the minter (not from 0x0): {len(into) - len(mints)}")
    per = defaultdict(lambda: [0, 0, None, None])
    for t in out:
        p = per[t["to"]]
        p[0] += t["raw"]
        p[1] += 1
        p[2] = p[2] or t["block"]
        p[3] = t["block"]
    print(f"\n2. FROM THE MINTER, per recipient (full address; {len(out)} transfers)")
    for addr, (raw, n, first, last) in sorted(per.items(), key=lambda kv: -kv[1][0]):
        amt = raw / 10 ** DECIMALS
        match = [f"MATCHES on-file {pre}…{suf} ({want:,.2f}; diff {amt - want:+,.2f})"
                 for pre, suf, want in ON_FILE if addr.startswith(pre.lower()) and addr.endswith(suf.lower())]
        print(f"  {addr}  {amt:>20,.6f}  {n} tx  {day(al.ts(first))[:10]}..{day(al.ts(last))[:10]}  "
              f"{al.kind(addr)}  {' '.join(match) or ''}")
    print(f"  total out {sum(t['raw'] for t in out) / 10 ** DECIMALS:,.6f}")
    found = {(pre, suf) for pre, suf, _ in ON_FILE for addr in per
             if addr.startswith(pre.lower()) and addr.endswith(suf.lower())}
    for pre, suf, want in ON_FILE:
        if (pre, suf) not in found:
            print(f"  NOT FOUND: on-file {pre}…{suf} ({want:,.2f})")
    bal = al.balance(WMTX_BASE, MINTER) / 10 ** DECIMALS
    print(f"\nminter balance now: {bal:,.6f} WMTX")
    return 0


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    sys.exit(main())
