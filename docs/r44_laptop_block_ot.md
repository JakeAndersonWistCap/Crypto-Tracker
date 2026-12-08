# R44 laptop block (lane OT): OriginTrail's direct publishing fees for 2026-09-07..2026-11-01

Jake's item 13 (2026-12-08). Run this in PowerShell 5.1 from the repo root, as one paste. Run it only after the R44 OT
lane is merged on `claude/post-freeze`. Step C0 checks that. If a line prints something other than what is listed below,
stop and paste it back.

**Why.** The daily read stores OriginTrail's direct publishing fees for about the last 30 days. Base's keyless endpoints
serve no older logs. So `fees_usd` holds no direct fees before 2026-11-02. The existing `refresh_flows` read fills the
days back to Base's first readable block, 2026-09-07. In R44 it asks the keyed Base endpoint first. That is the same
route the R42 stake backfill uses: `archive_urls("base")`, which is `BASE_RPC_URL` or else the Alchemy key's Base URL,
both from `.env`. 2026-09-05 and 2026-09-06 are before that block. They stay unread and labelled so.

**What it writes.** `refresh_flows` writes a dump file, not the store. The block runs it on a copy of OriginTrail's dump,
`fixtures\r44_ot_flows_refresh.json`. That file is inert: it is not named `real_*.json` and no append list names it, so
no build reads it. `fixtures\real_origintrail.json` is not touched. OriginTrail is frozen, so its new rows move cells.
They join the dump in a later lane, with the moves declared.

**The store.** Nothing here writes the store. `refresh_flows` has no `--wait` option, so no step carries one. The block
still checks `logs\store.lock` first and stops if a run holds it, so nothing runs beside a daily run.

**The key.** No line prints the key or a URL. The read prints endpoint host names only.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze

& {
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

# C0. READ-ONLY: the R44 code is here, and which Base endpoints the read will ask (host names only, never a key)
@'
import os
from pathlib import Path
from urllib.parse import urlsplit
from dotenv import load_dotenv
load_dotenv(Path(".env"))
import config
from fetch.origintrail import archive_urls
spec = config.PROJECT_BY_NAME["OriginTrail"]["origintrail_chain"]["chains"]
print("R44 code:", "pca_r44" in config.PROJECT_BY_NAME["OriginTrail"], "| base pca_archive_from_block:",
      spec["base"].get("pca_archive_from_block"))
print("BASE_RPC_URL set:", bool(os.environ.get("BASE_RPC_URL", "").strip()),
      "| ALCHEMY_API_KEY set:", bool(os.environ.get("ALCHEMY_API_KEY", "").strip()))
for ch in ("base", "gnosis"):
    print(ch, "endpoints:", ", ".join(urlsplit(u).netloc for u in archive_urls(ch, spec[ch])))
'@ | python -

# R1. READ-ONLY: the dump before - the direct fee rows by window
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
      "| PARTIAL:", any(":PARTIAL" in s for _dd, _v, s in p))
other = sorted((r["metric"], r["date"][:10], r["value"]) for r in rows if r["metric"] not in
               ("trac_publish_fees_tokens", "fees_usd", "revenue_usd", "trac_pca_schedule_tokens"))
print("other rows:", len(other), "| fingerprint:", hashlib.sha256(json.dumps(other).encode()).hexdigest()[:12])
'@
$check | python - fixtures\real_origintrail.json

# W1. A FILE WRITE (not the store): the existing refresh_flows read, on a copy of the dump
if (Test-Path logs\store.lock) { "STOP: logs\store.lock appeared - nothing written"; return }
Copy-Item fixtures\real_origintrail.json fixtures\r44_ot_flows_refresh.json -Force
$w1 = python -m fetch.origintrail --refresh-flows --dump fixtures\r44_ot_flows_refresh.json 2>&1 | Tee-Object logs\r44_ot_refresh.txt
$w1 | Select-Object -Last 12
if ($LASTEXITCODE -ne 0) { "STOP: refresh_flows did not finish - paste logs\r44_ot_refresh.txt back"; return }

# R2. READ-ONLY: the copy after - the same check
$check | python - fixtures\r44_ot_flows_refresh.json
}
```

## What each step should print

- **S0.** `store free (no logs\store.lock)`. If it shows `LOCK HELD`, the block stops. Wait for that run to finish.
- **C0.** `R44 code: True | base pca_archive_from_block: 48380000`. If it prints `False`, the R44 merge is not on this
  branch yet: stop. `ALCHEMY_API_KEY set: True` (or `BASE_RPC_URL set: True`). Then `base endpoints:` starts with
  `base-mainnet.g.alchemy.com` (or your `BASE_RPC_URL` host), then the keyless hosts. `gnosis endpoints:` lists
  `rpc.gnosischain.com`. No key and no URL is printed.
- **R1 (before).** As of `2026-12-04`.
  - `2026-09-05..2026-09-06: fee days 0`.
  - `2026-09-07..2026-11-01: fee days 0`.
  - `2026-11-02..2026-12-04: fee days 32 2026-11-02..2026-12-03 | TRAC 5.462081 | fees_usd 1.7320`.
  - `trac_pca_schedule_tokens: 32 2026-11-02 .. 2026-12-03 | 2026-11-15: 11390.68 | PARTIAL: True`.
  - `other rows:` a count and a fingerprint. R2 must print the same two numbers.
- **W1.** It prints two `endpoints` lines (host names only), then
  `fee rows from 2026-09-07 (gnosis read from 2026-06-2x, base read from 2026-09-07); PCA settlements read from gnosis
  block 46,800,000, base block 48,380,000; schedule rows from 2026-07-08`. It ends with
  `fixtures\r44_ot_flows_refresh.json {'metrics': N, ...}`.
  - It reads Gnosis from block 46,800,000 and Base from block 51,000,000 to the dump's as-of. It also reads Base's
    conviction settlements from block 48,380,000. Expect several minutes.
  - If it stops with an error that names `base-mainnet.g.alchemy.com` and a block range, Alchemy refused the log range
    of 50,000 blocks. Paste the line. The read is not changed here to work around it.
  - If it stops with an error that names only keyless hosts, the key was not found. Check C0.
- **R2 (after).**
  - `2026-09-05..2026-09-06: fee days 0`. These two days stay unread. Their 0.23 TRAC on othub (R43) is not stored.
  - `2026-09-07..2026-11-01: fee days 56 2026-09-07..2026-11-01`. Expect about 25.3 TRAC and about $9.6. That is
    R43's othub figure for 09-05..11-01 (25.56 TRAC, $9.72) less the two unread days. All of it is Base. Gnosis read
    0 TRAC outside the conviction transactions in R43.
  - `2026-11-02..2026-12-04:` now 33 days, to 12-04. The TRAC on 11-02..12-03 should equal R1's to the 1e-9. The
    dollar figure moves a little: refresh_flows prices each day with the dump's own CoinGecko price, where the daily
    read used DefiLlama's relay.
  - `revenue_usd days` equals the fee days on every line.
  - `trac_pca_schedule_tokens:` now from 2026-07-08 (the schedule's first day, epoch 19) to 2026-12-04,
    `PARTIAL: False`. The schedule rows start before the fee rows: holder revenue is the schedule less the operator
    fee, so these rows let it cover the build's 90-day window. On 2026-11-15 it reads about
    15,507.43: Gnosis 11,390.68 plus Base 4,116.75. The Base part was checked keyless on 2026-12-08 through
    base.gateway.tenderly.co, with the same reader functions over blocks 48,382,900..48,383,400: 4 settlement
    transactions, 3,999,957.71 TRAC scheduled over epochs 19-42. othub's epoch-23 Base budget is 4,117.66 a day. If it
    still reads 11,390.68, Base's settlements were not found: paste it.
  - `other rows:` the same count and fingerprint as R1. Nothing else in the dump changed.

## After the block

- Do not commit `fixtures\r44_ot_flows_refresh.json` and do not push from this block. Paste W1's last lines and R2 back.
  The next OriginTrail lane moves these rows into `fixtures\real_origintrail.json` and declares OriginTrail's moves.
- With these rows, OriginTrail's `fees_usd` on 2026-09-07..2026-11-01 is the subscriptions plus the direct fees read.
  Before 2026-09-07 it stays the subscriptions alone, labelled `[direct publishing fees not read]`.
- Kill any process by its PID only.
