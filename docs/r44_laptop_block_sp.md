# R44 laptop block (lane SP): the 12-08 rerun, the tier that settles last, and the before/after proof

Run these in PowerShell 5.1 from the repo root. There are two blocks. Block A is read-only: it prints what fired the
12-08 rerun and when each tier settled on 12-07 and 12-08. Block B builds the workbook twice from a copy of your store,
once with the code before this round and once after, and compares every cell. Block B never writes to `metrics.db`:
it reads it once to copy it, and each build runs on its own copy. If a line prints something other than what is listed
below, stop and paste the whole output back.

## Block A: what fired the rerun, and which tier settled last (read-only)

What to expect:

- The store-lock line comes first. Block A writes nothing, so it carries on either way.
- Per log: every step line (`=== ... :` and `=== ... exited N (Ns)`), the catch-up line, the `NETWORK-WIDE TROUBLE`
  line with the sources it names, the `TIMED OUT, NOT THE NETWORK` line if there is one, and the run summary.
- `LAST TO SETTLE`: the last eight tiers to finish, with their clock times. A tier cut at its budget prints
  `TIMED OUT after 900s` and never moves the `fetch tiers settled n/115` counter. That is why the 12-08 rerun sat at
  114/115.
- `SLOWEST TIERS`: the per-tier table each run prints after `fetch took`, the eight slowest.
- `RUN LOG`: from the store, read-only, every failed entry of the 12-08 runs that counts towards the banner.
- `GAPS OVER 5 MIN`: every gap between two timestamped lines of a token_metrics step. The 12-07 log should show one
  gap of about 196 minutes from 05:36:54.
- `WINDOWS SLEEP`: the System log's sleep and wake events of 12-07 and 12-08, to confirm the sleep from Windows itself.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze

& {
# A0. the store lock (nothing below writes)
if (Test-Path logs\store.lock) { "store.lock is held (block A only reads):"; Get-Content logs\store.lock } else { "store free (no logs\store.lock)" }

foreach ($d in @("2026-12-07", "2026-12-08")) {
    $f = "logs\run_$d.log"
    if (-not (Test-Path $f)) { "no $f"; continue }
    "=================== $f"
    # A1. steps, catch-up, the banner and the run summary
    Select-String -Path $f -Pattern '=== |CATCH-UP: |NETWORK-WIDE TROUBLE|TIMED OUT, NOT THE NETWORK|run summary: |fetch took |upserted |wrote .*token_metrics|daily run (start|end|FINAL)|PREVIOUS RUN|STORE LOCK' |
        ForEach-Object { $_.Line.Substring(0, [Math]::Min(400, $_.Line.Length)) }
    # A2. the last eight tiers to settle, in clock order
    "--- LAST TO SETTLE ($d)"
    Select-String -Path $f -Pattern 'tier \S+ done in \d+s|tier \S+ TIMED OUT after \d+s' | Select-Object -Last 8 |
        ForEach-Object { $_.Line.Substring(0, [Math]::Min(200, $_.Line.Length)) }
    # A3. the slowest eight tiers of each run, from the table printed after "fetch took"
    "--- SLOWEST TIERS ($d)"
    Select-String -Path $f -Pattern 'INFO token_metrics:     tier ' | ForEach-Object {
        $m = [regex]::Match($_.Line, 'tier (\S+)\s+(\S+)\s+([\d.]+)s')
        if ($m.Success) { [pscustomobject]@{ when = $_.Line.Substring(0, 19); tier = $m.Groups[1].Value; source = $m.Groups[2].Value; seconds = [double]$m.Groups[3].Value } }
    } | Sort-Object seconds -Descending | Select-Object -First 8 | Format-Table -AutoSize | Out-String -Width 200
}

# A4. the store's Run Log for 12-08: every failed entry that counts towards NETWORK-WIDE TROUBLE (read-only)
@'
import re, sqlite3
SIGNS = ("timed out", "timeout", "connection", "could not connect", "couldn't connect", "refused", "reset by peer",
         "temporarily unavailable", "max retries", "nameresolution", "name resolution", "failed to resolve", "502",
         "503", "504", "remote end closed", "remotedisconnected")
c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
runs = [r[0] for r in c.execute("SELECT DISTINCT run_id FROM run_log WHERE ts >= '2026-12-08' AND ts < '2026-12-09' ORDER BY run_id")]
print("RUN LOG: runs of 12-08:", runs)
for run in runs:
    net = {}
    for src, tier, proj, msg in c.execute("SELECT source, tier, project, message FROM run_log WHERE run_id=? AND status='failed'", (run,)):
        m = (msg or "").lower()
        if "tier timed out" in m and ("cause: code" in m or "cause: throttled" in m):
            continue
        if "tier timed out" in m or any(k in m for k in SIGNS):
            net.setdefault(src, re.sub(r"/v2/\S+", "/v2/***", (msg or "")[:220]))
    print(f"  {run}: {len(net)} source(s) count towards the banner (4 or more fire it)")
    for s, msg in sorted(net.items()):
        print(f"    {s}: {msg}")
'@ | python -

# A5. gaps over 5 minutes between two timestamped lines of a token_metrics step (the heartbeat prints every minute)
@'
import re
from datetime import datetime
for day in ("2026-12-07", "2026-12-08"):
    try:
        text = open(f"logs/run_{day}.log", encoding="utf-8", errors="replace").read()
    except OSError:
        continue
    step, prev = None, None
    print(f"GAPS OVER 5 MIN ({day}):")
    for ln in text.splitlines():
        m = re.match(r"\[\d\d:\d\d:\d\d\] === (.+?) (?::|exited)", ln)
        if m:
            step, prev = m.group(1).strip(), None
            continue
        m = re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)[,.]\d+ ", ln)
        if not m or not (step or "").startswith("token_metrics"):
            continue
        t = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
        if prev is not None and (t - prev).total_seconds() > 300:
            print(f"  {step}: no line from {prev:%H:%M:%S} to {t:%H:%M:%S} = {(t - prev).total_seconds() / 60:.1f} min")
        prev = t
'@ | python -

# A6. Windows' own sleep and wake events on 12-07 and 12-08 (read-only)
"WINDOWS SLEEP:"
try {
    Get-WinEvent -FilterHashtable @{ LogName = "System"; StartTime = [datetime]"2026-12-07"; EndTime = [datetime]"2026-12-09" } -ErrorAction Stop |
        Where-Object { ($_.ProviderName -eq "Microsoft-Windows-Kernel-Power" -and $_.Id -in 42, 107, 506, 507) -or ($_.ProviderName -eq "Microsoft-Windows-Power-Troubleshooter" -and $_.Id -eq 1) } |
        Sort-Object TimeCreated | ForEach-Object { "  {0:yyyy-MM-dd HH:mm:ss}  {1} {2}" -f $_.TimeCreated, $_.ProviderName, $_.Id }
} catch { "  (the System log could not be read: $($_.Exception.Message))" }
}
```

## Block B: the before/after proof on your store

What it does:

1. Stops if a run holds the store (`logs\store.lock`).
2. Copies `metrics.db` twice into a folder under `%TEMP%`. Your store is only read.
3. Exports the code at `c002434` (before this round) and at your current commit (after it) into that folder, with
   your local files the build reads (`portfolio.txt`, `explorer_routes.json`, `.cache\logscan\provisional-held.json`).
4. Builds the reader and the audit file with each, from its own copy (`--no-fetch --all --wait 60`). The after-build
   also primes the closing steps' build beside it (`--prime-tail`).
5. Runs the closing steps with each (Credibility roots, report and history, history gaps, export snapshot).
6. Compares every cell of every sheet of the reader and the audit file, formula and value, and the closing steps'
   outputs. The one cell that differs between any two builds is the Run Log title's build time; it is named apart.
7. Prints each step's time before and after.

What to expect: `projects on Master: 31`, `reader ... 0 differ`, `audit ... 0 differ`, `history_gaps.csv identical`, `snapshot identical`,
`credibility report identical`, and the after-timings shorter on the closing steps. If a build prints STORE LOCKED,
stop.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze

& {
# B0. the store lock
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }
$Repo = (Get-Location).Path
$Py = "python"
if (Test-Path ".venv\Scripts\python.exe") { $Py = (Resolve-Path ".venv\Scripts\python.exe").Path }
$T = Join-Path $env:TEMP ("r44sp_" + (Get-Date -Format "yyyyMMdd_HHmmss"))
New-Item -ItemType Directory -Force $T | Out-Null
"work folder: $T"
# B1. two copies of the store (read-only on metrics.db)
Copy-Item metrics.db (Join-Path $T "before.db")
Copy-Item metrics.db (Join-Path $T "after.db")
# B2. the two code versions, with the local files the build reads
$after = (git rev-parse HEAD).Trim()
"before = c002434, after = $after"
foreach ($v in @(@("before", "c002434"), @("after", $after))) {
    $dir = Join-Path $T $v[0]
    New-Item -ItemType Directory -Force $dir | Out-Null
    git archive --format=zip -o (Join-Path $T ($v[0] + ".zip")) $v[1]
    Expand-Archive -Path (Join-Path $T ($v[0] + ".zip")) -DestinationPath $dir -Force
    foreach ($f in @("portfolio.txt", "explorer_routes.json")) { if (Test-Path $f) { Copy-Item $f (Join-Path $dir $f) } }
    if (Test-Path ".cache\logscan\provisional-held.json") {
        New-Item -ItemType Directory -Force (Join-Path $dir ".cache\logscan") | Out-Null
        Copy-Item ".cache\logscan\provisional-held.json" (Join-Path $dir ".cache\logscan\provisional-held.json")
    }
}
# B3. build and run the closing steps with each version, timed. One hash seed for both: config orders a few view
#     metrics (the `_sinceburn` ones) from a set of strings, so the Data sheet's row order follows Python's hash seed
#     in any two builds, before this round as after it
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONHASHSEED = "0"
$times = @()
foreach ($v in @("before", "after")) {
    $dir = Join-Path $T $v
    $env:TOKEN_METRICS_DB = Join-Path $T "$v.db"
    Set-Location $dir
    $steps = @(@("build", @("token_metrics.py", "--no-fetch", "--all", "--wait", "60")),
               @("credibility roots", @("credibility_report.py", "--roots")),
               @("credibility report", @("credibility_report.py")),
               @("credibility history", @("credibility_history.py", "--record", "--db", (Join-Path $T "$v.hist.sqlite"))),
               @("history gaps", @("history_gaps.py", "--out", (Join-Path $T "$v.history_gaps.csv"))),
               @("export snapshot", @("export_snapshot.py", "--out", (Join-Path $T "$v.snapshots"))))
    if ($v -eq "after") { $steps[0][1] += "--prime-tail" }
    foreach ($s in $steps) {
        $t0 = Get-Date
        $out = & $Py @($s[1]) 2>&1 | Out-String
        $secs = ((Get-Date) - $t0).TotalSeconds
        $out | Out-File -Encoding utf8 (Join-Path $T ("$v." + ($s[0] -replace ' ', '_') + ".txt"))
        if ($out -match "STORE LOCKED") { "STORE LOCKED in $v / $($s[0]) - stop here"; Set-Location $Repo; return }
        $times += [pscustomobject]@{ version = $v; step = $s[0]; seconds = [Math]::Round($secs) }
        "{0,-7} {1,-20} {2,6:N0}s" -f $v, $s[0], $secs
    }
    Set-Location $Repo
}
Remove-Item Env:\TOKEN_METRICS_DB
Remove-Item Env:\PYTHONHASHSEED
$times | Format-Table -AutoSize | Out-String -Width 200
# B4. every cell of every sheet, and the closing steps' outputs
$env:R44SP_T = $T
@'
import filecmp, glob, os, re
import openpyxl
T = os.environ["R44SP_T"]
def cells(path):
    f = openpyxl.load_workbook(path)
    v = openpyxl.load_workbook(path, data_only=True)
    out = {}
    for ws in f.worksheets:
        wv = v[ws.title]
        for row in ws.iter_rows():
            for c in row:
                val = wv[c.coordinate].value
                if c.value is None and val is None:
                    continue
                out[(ws.title, c.coordinate)] = (c.value, val)
    return out, [ws.title for ws in f.worksheets]
for name in ("token_metrics.xlsx", "token_metrics_audit.xlsx"):
    a, sa = cells(os.path.join(T, "before", name))
    b, sb = cells(os.path.join(T, "after", name))
    keys = set(a) | set(b)
    diff = [k for k in sorted(keys) if a.get(k) != b.get(k)]
    clock = [k for k in diff if k[0] == "Run Log" and "workbook built" in str((a.get(k) or b.get(k))[0])]
    real = [k for k in diff if k not in clock]
    if name == "token_metrics_audit.xlsx":
        ws = openpyxl.load_workbook(os.path.join(T, "after", name), read_only=True)["Master"]
        col = [r[0] for r in ws.iter_rows(min_col=1, max_col=1, values_only=True)]
        i = col.index("Project")
        n = next((j for j, v in enumerate(col[i + 1:]) if not v), len(col) - i - 1)
        print(f"projects on Master: {n}")
    print(f"{name}: sheets {'same' if sa == sb else 'DIFFER'} ({len(sa)}); {len(keys):,} cells compared; "
          f"{len(real)} differ; {len(clock)} Run Log build-time title cell(s) named apart")
    for k in real[:20]:
        print("   ", k, a.get(k), "|", b.get(k))
print("history_gaps.csv", "identical" if filecmp.cmp(os.path.join(T, "before.history_gaps.csv"), os.path.join(T, "after.history_gaps.csv"), shallow=False) else "DIFFER")
sb = sorted(glob.glob(os.path.join(T, "before.snapshots", "*.csv"))); sa = sorted(glob.glob(os.path.join(T, "after.snapshots", "*.csv")))
print("snapshot", "identical" if sb and sa and filecmp.cmp(sb[-1], sa[-1], shallow=False) else "DIFFER")
def body(p):
    # the report from its first CREDIBILITY line: a step that builds also prints the build's own notes before it
    lines = open(p, encoding="utf-8", errors="replace").read().splitlines()
    return lines[next((i for i, ln in enumerate(lines) if ln.startswith("CREDIBILITY")), 0):]
for s in ("credibility_roots", "credibility_report"):
    print(s.replace("_", " "), "identical" if body(os.path.join(T, f"before.{s}.txt")) == body(os.path.join(T, f"after.{s}.txt")) else "DIFFER")
'@ | & $Py -
Remove-Item Env:\R44SP_T
}
```

When it has printed, paste the whole output back. The work folder under `%TEMP%` can be deleted afterwards; nothing
in it is read again.
