# R44 laptop block (lane OT): OriginTrail's conviction schedule on both chains (second run)

Jake's items 13 and the follow-up (2026-12-08). Run this in PowerShell 5.1 from the repo root, as one paste. Run it
only after the R44 OT lane, with its laptop fix, is merged on `claude/post-freeze`. Step C0 checks that. If a line
prints something other than what is listed below, stop and paste it back.

**What happened on the first run.** The block stopped at W1. `refresh_flows` asked Base for 50,000 blocks of logs at a
time, and no Base endpoint served that range:
- Alchemy answered HTTP 400.
- publicnode answered 403.
- mainnet.base.org answered 429.
- tenderly answered "maximum 1000 blocks".
- nodies answered "maximum allowed is 50 blocks".
- blastapi answered HTTP 400.

Nothing was written to the store, and `fixtures\real_origintrail.json` was not touched.

**What changed in the code.**
- Each endpoint's log range is now learned from its own answer.
  - A stated maximum becomes that endpoint's step.
  - A bare HTTP 400 halves the step, down to 10 blocks. Below that, the endpoint is passed over.
  - A 403, a 429 or any other refusal moves to the next endpoint.
  - A range no endpoint serves stops the read, and nothing is written.
- `refresh_flows` now reads only the conviction settlements, in their own block windows:
  - Gnosis 47,105,800..47,106,000: 11 settle transactions.
  - Base 48,382,900..48,383,400: 4 settle transactions.
- It rewrites only the schedule rows (`trac_pca_schedule_tokens`), from the schedule's first day (2026-07-08) to the
  dump's as-of, on both chains. Holder revenue is that schedule less the operator fee, so these rows give it the
  frozen quarter.
- I ran this read keyless here on 2026-12-08, on a copy of the dump.
  - The windows are small (Base 500 blocks), so on the keyless list the read went through as asked.
  - It wrote 150 schedule rows. Every other row was unchanged.
- The block's own figures are below.

**The direct publishing fees of 2026-09-07..11-01 are not filled.** They are about 25 TRAC, about $10. Base
2026-09-07..11-01 is about 2.4M blocks. On the keyed endpoint, the Alchemy free plan allows 10 blocks a call. That is
about 476,000 calls, not a reasonable time. We hold no explorer logs key for Base. Those days stay labelled unread in
the workbook, as do 2026-09-05 and 09-06.

**The store.** Nothing here writes the store, and `refresh_flows` has no `--wait` option. The block still checks
`logs\store.lock` first and stops if a run holds it.

**The key.** No line prints the key or a URL. The read prints host names only.

**The leftover copy from the first run.** `fixtures\r44_ot_flows_refresh.json` is still on your laptop, uncommitted. It
is a plain copy of the dump: the first run stopped before writing to it. Step W0 deletes it, and W1 makes a fresh copy.
Never commit it.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze

& {
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

# C0. READ-ONLY: the laptop fix is here, and which endpoints the read will ask (host names only, never a key)
@'
import os
from pathlib import Path
from urllib.parse import urlsplit
from dotenv import load_dotenv
load_dotenv(Path(".env"))
import config
from fetch import origintrail as ot
spec = config.PROJECT_BY_NAME["OriginTrail"]["origintrail_chain"]["chains"]
print("laptop fix:", hasattr(ot, "log_range_verdict"), "| windows:", spec["gnosis"].get("pca_settlement_blocks"),
      spec["base"].get("pca_settlement_blocks"))
print("BASE_RPC_URL set:", bool(os.environ.get("BASE_RPC_URL", "").strip()),
      "| ALCHEMY_API_KEY set:", bool(os.environ.get("ALCHEMY_API_KEY", "").strip()))
for ch in ("base", "gnosis"):
    print(ch, "endpoints:", ", ".join(urlsplit(u).netloc for u in ot.archive_urls(ch, spec[ch])))
'@ | python -

# R1. READ-ONLY: the dump before
$check = @'
import hashlib, json, sys
path = sys.argv[1]
d = json.load(open(path, encoding="utf-8"))
rows = d["metrics"]
def days(m, lo, hi):
    return sorted(r["date"][:10] for r in rows if r["metric"] == m and lo <= r["date"][:10] <= hi)
def total(m, lo, hi):
    return sum(r["value"] for r in rows if r["metric"] == m and lo <= r["date"][:10] <= hi)
print(path, "as of", d["meta"]["asof"], "| rows", len(rows))
for lo, hi in (("2026-09-05", "2026-09-06"), ("2026-09-07", "2026-11-01"), ("2026-11-02", "2026-12-04")):
    k = days("trac_publish_fees_tokens", lo, hi)
    print(f"{lo}..{hi}: fee days {len(k)} {k[0] if k else '-'}..{k[-1] if k else '-'} | TRAC "
          f"{total('trac_publish_fees_tokens', lo, hi):.6f} | fees_usd {total('fees_usd', lo, hi):.4f} | "
          f"revenue_usd days {len(days('revenue_usd', lo, hi))}")
p = sorted((r["date"][:10], r["value"], r["source"]) for r in rows if r["metric"] == "trac_pca_schedule_tokens")
print("trac_pca_schedule_tokens:", len(p), p[0][0] if p else "-", "..", p[-1][0] if p else "-",
      "| 2026-11-15:", next((round(v, 2) for dd, v, s in p if dd == "2026-11-15"), None),
      "| Q0 2026-07-16..10-13:", round(sum(v for dd, v, s in p if "2026-07-16" <= dd <= "2026-10-13"), 2),
      "| PARTIAL:", any(":PARTIAL" in s for _dd, _v, s in p))
other = sorted((r["metric"], r["date"][:10], r["value"]) for r in rows if r["metric"] != "trac_pca_schedule_tokens")
print("other rows:", len(other), "| fingerprint:", hashlib.sha256(json.dumps(other).encode()).hexdigest()[:12])
'@
$check | python - fixtures\real_origintrail.json

# W0. A FILE DELETE (not the store): the first run's leftover copy, never committed
if (Test-Path fixtures\r44_ot_flows_refresh.json) { Remove-Item fixtures\r44_ot_flows_refresh.json; "removed the first run's copy" } else { "no leftover copy" }

# W1. A FILE WRITE (not the store): the existing refresh_flows read, on a fresh copy of the dump
if (Test-Path logs\store.lock) { "STOP: logs\store.lock appeared - nothing written"; return }
Copy-Item fixtures\real_origintrail.json fixtures\r44_ot_flows_refresh.json -Force
$w1 = python -m fetch.origintrail --refresh-flows --dump fixtures\r44_ot_flows_refresh.json 2>&1 | Tee-Object logs\r44_ot_refresh.txt
$w1 | Select-Object -Last 8
if ($LASTEXITCODE -ne 0) { "STOP: refresh_flows did not finish - paste logs\r44_ot_refresh.txt back"; return }

# R2. READ-ONLY: the copy after - the same check
$check | python - fixtures\r44_ot_flows_refresh.json
}
```

## What each step should print

- **S0.** `store free (no logs\store.lock)`. If it shows `LOCK HELD`, the block stops. Wait for that run to finish.
- **C0.**
  - `laptop fix: True | windows: (47105800, 47106000) (48382900, 48383400)`. If it prints `False` or `None`, the fix is
    not on this branch yet: stop.
  - `BASE_RPC_URL set: True | ALCHEMY_API_KEY set: True`.
  - `base endpoints:` begins with `base-mainnet.g.alchemy.com`, then the keyless hosts. `gnosis endpoints:
    rpc.gnosischain.com`.
- **R1 (before).** As of `2026-12-04`, rows 3202.
  - Fee days: 0 on 09-05..09-06, 0 on 09-07..11-01, and 32 on 11-02..12-04 (to 12-03), with TRAC 5.462081 and fees_usd
    1.7320.
  - `trac_pca_schedule_tokens: 32 2026-11-02 .. 2026-12-03 | 2026-11-15: 11390.68 | Q0 2026-07-16..10-13: 0 |
    PARTIAL: True`.
  - `other rows: 3170 | fingerprint: 6877690cb8dc`. R2 must print the same two.
- **W0.** `removed the first run's copy`, or `no leftover copy`.
- **W1.** It prints these lines:
  - two `endpoints` lines, host names only;
  - `base: blocks 48,382,900..48,383,400: 4 settlement tx(s), 3,999,957.71 TRAC scheduled; log range used …`. The
    log-range part names the host and range each endpoint settled on. If Alchemy serves the range, it may say `as
    asked`;
  - `gnosis: blocks 47,105,800..47,106,000: 11 settlement tx(s), 10,999,942.81 TRAC scheduled; …`;
  - `schedule rows 2026-07-08..2026-12-04 (150 days); direct fee rows kept as stored`;
  - `fixtures\r44_ot_flows_refresh.json {'metrics': 3320, ...}`.

  Two cases mean stop and paste:
  - `STOP: a chain's settlement window held no settlement` means nothing was written.
  - An `eth_getLogs … :` error names every host's last answer, and means no endpoint served the window.
- **R2 (after).** Rows 3320.
  - The fee lines are the same as R1. The direct fees are not rewritten.
  - `trac_pca_schedule_tokens: 150 2026-07-08 .. 2026-12-04 | 2026-11-15: 15507.43 | Q0 2026-07-16..10-13: 541505.48 |
    PARTIAL: False`. That is Gnosis 11,390.68 plus Base 4,116.75 on 11-15.
  - `other rows:` the same count and fingerprint as R1.

## After the block

- Do not commit `fixtures\r44_ot_flows_refresh.json` and do not push from this block. Paste W1's lines and R2 back.
  The next OriginTrail lane moves the 150 schedule rows into `fixtures\real_origintrail.json` and declares the moves.
  Holder revenue, payout and holder value yield then form for the frozen quarter. Here they came to about $188,439,
  0.154 and 0.52% a year.
- Delete the copy once it has been pasted back: `Remove-Item fixtures\r44_ot_flows_refresh.json`.
- Kill any process by its PID only.
