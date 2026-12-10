# windows/daily_run.ps1 - the daily run, for Windows Task Scheduler (register_task.ps1 sets it up).
#
#   1. adc_check.py      - NEAR BigQuery, before any step: a real one-row query on Jake's user ADC; run by hand it
#                          logs in itself on failure, scheduled it skips the BigQuery reads and says so first
#   2. token_metrics.py  - the run; RERUN ONCE, after a pause, if its summary shows NETWORK-WIDE TROUBLE
#   3. credibility_report.py --roots, then the full report; credibility_history.py --record (verdicts kept per run)
#   4. daily_summary.py  - the PLAIN SUMMARY the log ends with: counts vs the previous day, NETWORK-WIDE TROUBLE,
#                          ACTION NEEDED, new CHECKs (overnight 2026-10-06, E2)
#
# Windows PowerShell 5.1 compatible (no pipeline-chain operators, no ?? or ternaries). Reviewed overnight 2026-10-06 (E1): Python's
# output is decoded as UTF-8 (5.1 otherwise uses the OEM code page and mangles non-ASCII text); the interpreter
# is .venv, then venv, then the py launcher, then python on PATH; a missing interpreter is logged, not thrown.
#
# R15 (Jake 2026-11-20: 11-11 and 11-18 killed during token_metrics, 11-19 open at "BigQuery check", no 11-20 run):
# the run NEVER HANGS (every step has a wall-clock limit inside a run budget under the task's time limit; a step past
# its limit is stopped by PID and the run carries on), NEVER PROMPTS (no login when scheduled; gcloud / git / pip told
# not to ask; every step's stdin is empty) and NEVER BLOCKS THE NEXT DAY (a previous run still open after -StaleHours
# is stopped by PID and recorded KILLED; register_task.ps1 sets MultipleInstances StopExisting).
#
# Everything goes to logs\run_YYYY-MM-DD.log (appended if the task runs twice in a day).
# Run by hand to test:  powershell -ExecutionPolicy Bypass -File windows\daily_run.ps1

param(
    [string]$Python = "",                 # default: .venv\Scripts\python.exe if present, else python on PATH
    [int]$RerunPauseMinutes = 15,
    [int]$LoginWaitMinutes = 5,           # the most an interactive Google login may hold the run (Round G 1.7)
    [switch]$Scheduled,                   # set by register_task.ps1: never stop for a login prompt
    [switch]$Reconcile,                   # only close out a previous run that was killed (D2-8a), then exit
    [int]$RunBudgetMinutes = 330,         # R15: the whole run stays under the task's 6 h ExecutionTimeLimit
    [int]$TailReserveMinutes = 60,        # R15: kept back for the closing steps (credibility .. snapshot)
    [int]$StaleHours = 6,                 # R15: a previous run still open after this many hours is recorded KILLED
    [int]$LockWaitScheduledMinutes = 90,  # R15.11: wait this long for ANOTHER SCHEDULED holder (the Sunday lockup read)
    [int]$SleepGapMinutes = 5             # R44 SP: a clock gap over this between two polls = the laptop slept
)

$ErrorActionPreference = "Continue"
$Repo = Split-Path -Parent $PSScriptRoot
Set-Location $Repo
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"
$env:PYTHONUNBUFFERED = "1"               # every printed line reaches the log as it is printed (D2-8a)
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }   # no console: nothing to set
# NOTHING MAY PROMPT (R15 (b), Jake 2026-11-20): gcloud, git, pip and google-auth never ask; every step's stdin is an
# empty file (Invoke-Step), so a Python input() reads end-of-file at once instead of waiting for a key.
$env:CLOUDSDK_CORE_DISABLE_PROMPTS = "1"
$env:GIT_TERMINAL_PROMPT = "0"
$env:GCM_INTERACTIVE = "never"
$env:PIP_NO_INPUT = "1"
$env:PIP_DISABLE_PIP_VERSION_CHECK = "1"
$env:NO_GCE_CHECK = "True"
# KEEP THE LAPTOP AWAKE WHILE THE RUN RUNS (R15): woken by the task's wake timer with nobody at the keyboard, Windows
# goes back to sleep after its unattended-sleep timeout (2 minutes by default) - mid-step. ES_CONTINUOUS |
# ES_SYSTEM_REQUIRED holds the system awake until this PowerShell exits; the display may still turn off. A closed lid or
# a chosen Sleep still sleeps.
try {
    Add-Type -Namespace CryptoTracker -Name Power -MemberDefinition `
        '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint esFlags);'
    [void][CryptoTracker.Power]::SetThreadExecutionState([uint32]2147483649)     # 0x80000001
} catch { }
$RunT0 = Get-Date
$StepTimedOut = 124                       # R15: the exit code recorded for a step killed at its wall-clock limit
$StepNotRun = 125                         # R15: the exit code recorded for a step the run budget left no time for
$StoreHeld = 76                           # R15.11: storelock.py's "a live writer holds the store" (a missed day)
$StoreLockTaken = $false
# R15: each step's wall-clock limit in minutes; Get-StepLimit also caps it by what is left of $RunBudgetMinutes
# (the steps before the closing ones leave $TailReserveMinutes), so the run ends before the task's time limit.
$StepMinutes = @{ "BigQuery check" = 3; "BigQuery check (after login)" = 3; "token_metrics" = 240;
                  "token_metrics (rerun)" = 90; "workbook build" = 45; "NEAR lockups (weekly)" = 60; "NEAR stage 1 (November)" = 30;
                  "credibility roots" = 10; "credibility report" = 15; "credibility history" = 10;
                  "daily summary" = 5; "history gaps" = 10; "export snapshot" = 10 }
$TailSteps = @("credibility roots", "credibility report", "credibility history", "daily summary", "history gaps",
               "export snapshot")

$PyArgs = @()                             # extra leading arguments (the py launcher's -3)
if (-not $Python) {
    $Python = "python"
    foreach ($cand in @((Join-Path $Repo ".venv\Scripts\python.exe"), (Join-Path $Repo "venv\Scripts\python.exe"))) {
        if (Test-Path $cand) { $Python = $cand; break }
    }
    if ($Python -eq "python" -and -not (Get-Command python -ErrorAction SilentlyContinue) -and
        (Get-Command py -ErrorAction SilentlyContinue)) {
        $Python = "py"
        $PyArgs = @("-3")
    }
}
$LogDir = Join-Path $Repo "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Log = Join-Path $LogDir ("run_{0}.log" -f (Get-Date -Format "yyyy-MM-dd"))

function Write-Log([string]$text) {
    $line = "[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $text
    Add-Content -Path $Log -Value $line -Encoding UTF8
}

# LAPTOP SLEPT (R44 SP, Jake 2026-12-08: the 12-07 log had no line for 195.8 minutes; the heartbeats stopped because the
# laptop slept mid-run). A step is polled every 2 seconds and the rerun pause every 5 seconds; a gap over
# $SleepGapMinutes between two polls means this PowerShell did not run at all - the laptop slept (or was suspended). Each
# gap is logged at once as one "LAPTOP SLEPT for N min" line with its clock times and the step it fell in; daily_summary.py
# puts those lines at the top of the daily summary, and the console line names the total, so a slept run is never read
# as a slow one.
$SleepGaps = @()                          # (minutes, from, to, step) of every gap this run
function Test-SleepGap([datetime]$before, [datetime]$after, [string]$where) {
    # Returns the log line for a gap over $SleepGapMinutes (recorded in $SleepGaps), else "". The caller writes it (a
    # step's own log writer holds the file while the step runs).
    $gap = ($after - $before).TotalMinutes
    if ($gap -le $SleepGapMinutes) { return "" }
    $n = [int][Math]::Round($gap)
    $a = $before.ToString("HH:mm:ss")
    $b = $after.ToString("HH:mm:ss")
    $script:SleepGaps += ,@($n, $a, $b, $where)
    return "[$b] LAPTOP SLEPT for $n min (no poll from $a to $b, during $where) - the clock moved while the laptop slept; not a slow run"
}

function Get-SleptMinutes {
    $t = 0
    foreach ($g in $script:SleepGaps) { $t += [int]$g[0] }
    return $t
}

function Show-Toast([string]$title, [string]$body) {
    # Windows PowerShell 5.1's WinRT toast; falls back to msg.exe. Never fails the run.
    try {
        [void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
        [void][Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
        $esc = [System.Security.SecurityElement]
        $xml = New-Object Windows.Data.Xml.Dom.XmlDocument
        $xml.LoadXml("<toast><visual><binding template='ToastGeneric'><text>$($esc::Escape($title))</text>" +
                     "<text>$($esc::Escape($body))</text></binding></visual></toast>")
        $appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
        [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show(
            [Windows.UI.Notifications.ToastNotification]::new($xml))
    } catch {
        try { & msg.exe $env:USERNAME "$title - $body" } catch { }
    }
    Write-Log "NOTIFIED: $title - $body"
}

# A FINAL LINE FOR EVERY STEP, EVEN WHEN KILLED (Round D2-8a, Jake 2026-10-26): the scheduled runs died silently on
# 10-22 (log ends at adc_check.py), 10-23 (after token_metrics started) and 10-25 (1 minute into the lockup step). A
# process stopped from outside (Task Scheduler's stop or time limit, battery, sleep, shutdown) runs no finally block, and
# each step's output used to reach the log only after the step exited. Now:
#   * a step's output is written to the log LINE BY LINE as it arrives, so a killed step keeps what it printed;
#   * every step's start and end is recorded in logs\daily_run_state.json (this run's log, PID, the open step);
#   * the NEXT run (or -Reconcile by hand) finds a run that never finished, whose PowerShell is gone, and appends its
#     FINAL lines to THAT run's log: the step it was killed in, the steps that ran with their exit codes, the steps
#     that never ran. It never guesses the cause.
$StateFile = Join-Path $LogDir "daily_run_state.json"
$RunStarted = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
$Plan = @("BigQuery check", "token_metrics", "NEAR lockups (weekly)", "NEAR stage 1 (November)", "credibility roots",
          "credibility report", "credibility history", "daily summary", "history gaps", "export snapshot")

function Save-State([string]$open, [int]$stepPid = 0) {
    $since = ""
    if ($open) { $since = Get-Date -Format "yyyy-MM-dd HH:mm:ss" }
    if ($open -and $open -eq $script:OpenLabel -and $script:OpenSince) { $since = $script:OpenSince }
    $script:OpenLabel = $open
    $script:OpenSince = $since
    $done = @($script:Steps | ForEach-Object { "$($_[0])=$($_[1])" })
    $st = [ordered]@{ log = $Log; pid = $PID; started = $RunStarted; open = $open; open_since = $since;
                      step_pid = $stepPid; final = [bool]$script:FinalWritten; steps = $done }
    try { ($st | ConvertTo-Json -Depth 3) | Set-Content -Path $StateFile -Encoding UTF8 } catch { }
}

function Stop-StepProcess([int]$id) {
    # BY PID ONLY (R15): taskkill /T ends that PID and the processes it started (a python step's own children);
    # nothing is ever matched by name.
    if ($id -le 0) { return }
    try { & taskkill.exe /PID $id /T /F 2>&1 | Out-Null } catch { }
    try {
        $left = Get-Process -Id $id -ErrorAction SilentlyContinue
        if ($left) { $left.Kill() }
    } catch { }
}

function Resolve-PreviousRun {
    # Returns a one-line notice when a previous run was killed (and closes out its log), else "".
    if (-not (Test-Path $StateFile)) { return "" }
    try { $prev = Get-Content -Path $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json } catch { return "" }
    if ($prev.final) { return "" }
    $alive = $null
    $stale = ""
    if ($prev.pid) { $alive = Get-Process -Id ([int]$prev.pid) -ErrorAction SilentlyContinue }
    if ($alive -and $alive.ProcessName -like "powershell*" -and $alive.StartTime -le [datetime]$prev.started) {
        # STALE RUN (R15, Jake 2026-11-20: the 11-19 run stayed open at "BigQuery check" and there was no 11-20 run):
        # a run open longer than $StaleHours - past the task's own time limit - is hung, not working. It is stopped BY
        # PID, recorded KILLED, and this run proceeds. A younger live run is left alone (this run still proceeds;
        # token_metrics' run lock keeps metrics.db to one writer).
        $ageH = ((Get-Date) - [datetime]$prev.started).TotalHours
        if ($ageH -lt $StaleHours) {
            return "a daily run started $($prev.started) (PID $($prev.pid)) is still running - left alone"
        }
        Stop-StepProcess ([int]$prev.pid)
        $stale = "stale: still open after {0:N1} h (more than $StaleHours h) - PID $($prev.pid) stopped by the next run" -f $ageH
    }
    # ITS STEP MAY OUTLIVE IT (R15): Task Scheduler stops the action's PowerShell; the python step it started can keep
    # running (and holding metrics.db). Stopped BY PID when it is still a python process started after that run.
    if ($prev.step_pid) {
        $sp = Get-Process -Id ([int]$prev.step_pid) -ErrorAction SilentlyContinue
        if ($sp -and $sp.ProcessName -like "py*" -and $sp.StartTime -ge [datetime]$prev.started) {
            Stop-StepProcess ([int]$prev.step_pid)
            if ($stale) { $stale += "; " }
            $stale += "its step's process (PID $($prev.step_pid)) was still running - stopped"
        }
    }
    $ran = (@($prev.steps) | Where-Object { $_ }) -join ", "
    if (-not $ran) { $ran = "none" }
    $doneLabels = @(@($prev.steps) | Where-Object { $_ } | ForEach-Object { $_.Substring(0, $_.LastIndexOf("=")) })
    $notRun = @($Plan | Where-Object { ($doneLabels -notcontains $_) -and ($_ -ne $prev.open) })
    $nr = "none"
    if ($notRun.Count -gt 0) { $nr = $notRun -join ", " }
    $stamp = "[reconciled {0}]" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss")
    $why = "stopped from outside - Task Scheduler stop or time limit, battery, sleep or shutdown; the log does not say which"
    if ($stale) { $why = $stale }
    $lines = @()
    $where = "between steps"
    if ($prev.open) {
        $where = "during $($prev.open)"
        $lines += "$stamp === $($prev.open) : KILLED - no exit code (started $($prev.open_since); $why)"
    }
    $lines += "$stamp daily run FINAL: KILLED $where - steps that ran: $ran; not run: $nr"
    try { Add-Content -Path $prev.log -Value $lines -Encoding UTF8 } catch { }
    $prev.final = $true
    try { ($prev | ConvertTo-Json -Depth 3) | Set-Content -Path $StateFile -Encoding UTF8 } catch { }
    return "the previous run (started $($prev.started)) was KILLED $where; FINAL lines appended to $($prev.log)"
}

function Format-Arg([string]$a) {
    # One Windows command-line argument (Start-Process takes one string): quoted when it has a space or a quote.
    if ($a.Length -gt 0 -and $a -notmatch '[\s"]') { return $a }
    $b = $a -replace '(\\*)"', '$1$1\"'
    $b = $b -replace '(\\+)$', '$1$1'
    return '"' + $b + '"'
}

function Get-StepLimit([string]$label) {
    # R15: the step's own cap, never more than what is left of the run budget (the closing steps' reserve kept back).
    $cap = 30
    if ($StepMinutes.ContainsKey($label)) { $cap = [int]$StepMinutes[$label] }
    $left = $RunBudgetMinutes - ((Get-Date) - $RunT0).TotalMinutes
    # R44 SP: the deferred "workbook build" may use the reserve too - without it there is no workbook today, and the
    # closing steps read the evaluation primed beside it
    if (($TailSteps -notcontains $label) -and ($label -ne "workbook build")) { $left = $left - $TailReserveMinutes }
    return [int][Math]::Floor([Math]::Min([double]$cap, $left))
}

function Read-NewLines($st, [bool]$final) {
    # The complete lines a step has added to its output file since the last read (UTF-8; a split character is kept).
    try {
        $fs = New-Object System.IO.FileStream($st.Path, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read,
                                              [System.IO.FileShare]::ReadWrite)
        try {
            $len = $fs.Length
            if ($len -gt $st.Pos) {
                [void]$fs.Seek($st.Pos, [System.IO.SeekOrigin]::Begin)
                $buf = New-Object byte[] ([int]($len - $st.Pos))
                $n = $fs.Read($buf, 0, $buf.Length)
                $st.Pos += $n
                $chars = New-Object char[] ($n + 4)
                $c = $st.Dec.GetChars($buf, 0, $n, $chars, 0)
                $st.Rest += [string]::new($chars, 0, $c)
            }
        } finally { $fs.Dispose() }
    } catch { }
    $text = ""
    $i = $st.Rest.LastIndexOf("`n")
    if ($final) {
        $text = $st.Rest
        $st.Rest = ""
    } elseif ($i -ge 0) {
        $text = $st.Rest.Substring(0, $i)
        $st.Rest = $st.Rest.Substring($i + 1)
    }
    if (-not $text) { return }
    foreach ($ln in ($text -split "`n")) { $ln.TrimEnd("`r") }
}

function Invoke-Step([string]$label, [string[]]$arguments) {
    # Runs one Python step, writing its output to the log LINE BY LINE as it arrives (a killed step keeps what it
    # printed); the step stays open in the run state until it exits. Returns (exit code, output text).
    # R15 (Jake 2026-11-20): A WALL-CLOCK LIMIT ON EVERY STEP. The step is started (Start-Process; stdin an empty file,
    # so nothing can wait on a key; output to files, so no pipe can hold the run), waited for with a timeout, and on
    # timeout THAT PID is stopped (Stop-StepProcess: by PID, with the processes it started), logged, and the run carries
    # on. A step the run budget leaves no time for is not started, and is named.
    $limit = Get-StepLimit $label
    if ($limit -lt 1) {
        Write-Log "=== $label : NOT RUN - the run budget ($RunBudgetMinutes min, $TailReserveMinutes kept for the closing steps) is spent"
        $script:Steps += ,@($label, $StepNotRun)
        return @($StepNotRun, "")
    }
    Write-Log "=== $label : $Python $($arguments -join ' ') (limit $limit min)"
    Save-State $label
    $t0 = Get-Date
    $out = New-Object System.Collections.Generic.List[string]
    $w = $null
    try {
        $fs = New-Object System.IO.FileStream($Log, [System.IO.FileMode]::Append, [System.IO.FileAccess]::Write,
                                              [System.IO.FileShare]::ReadWrite)
        $w = New-Object System.IO.StreamWriter($fs, (New-Object System.Text.UTF8Encoding($false)))
        $w.AutoFlush = $true
    } catch { $w = $null }
    $tag = "{0}_{1}" -f $PID, ([guid]::NewGuid().ToString("N").Substring(0, 8))
    $inFile = Join-Path $LogDir ".step_$tag.in"
    $outFile = Join-Path $LogDir ".step_$tag.out"
    $errFile = Join-Path $LogDir ".step_$tag.err"
    $code = $null
    $p = $null
    $slept = 0
    try {
        [System.IO.File]::WriteAllText($inFile, "")
        $argLine = (@($PyArgs + $arguments) | ForEach-Object { Format-Arg $_ }) -join " "
        $p = Start-Process -FilePath $Python -ArgumentList $argLine -WorkingDirectory $Repo -NoNewWindow -PassThru `
            -RedirectStandardInput $inFile -RedirectStandardOutput $outFile -RedirectStandardError $errFile
        $null = $p.Handle                 # Windows PowerShell 5.1: keeps ExitCode readable once it exits
        Save-State $label $p.Id
        $streams = @(@{ Path = $outFile; Pos = 0; Rest = ""; Dec = (New-Object System.Text.UTF8Encoding($false)).GetDecoder() },
                     @{ Path = $errFile; Pos = 0; Rest = ""; Dec = (New-Object System.Text.UTF8Encoding($false)).GetDecoder() })
        $deadline = $t0.AddMinutes($limit)
        $timedOut = $false
        $lastPoll = Get-Date
        while (-not $p.WaitForExit(2000)) {
            foreach ($st in $streams) {
                foreach ($s in (Read-NewLines $st $false)) {
                    if ($w) { $w.WriteLine($s) } else { Add-Content -Path $Log -Value $s -Encoding UTF8 }
                    $out.Add($s)
                }
            }
            # R44 SP: two polls more than $SleepGapMinutes apart - the laptop slept during this step
            $now = Get-Date
            $s = Test-SleepGap $lastPoll $now $label
            if ($s) {
                if ($w) { $w.WriteLine($s) } else { Add-Content -Path $Log -Value $s -Encoding UTF8 }
                $out.Add($s)
                $slept += [int][Math]::Round(($now - $lastPoll).TotalMinutes)
            }
            $lastPoll = $now
            if ((Get-Date) -ge $deadline) { $timedOut = $true; break }
        }
        if ($timedOut) {
            Stop-StepProcess $p.Id
            [void]$p.WaitForExit(15000)
            $code = $StepTimedOut
        } else {
            $code = $p.ExitCode
            if ($null -eq $code) { $code = 1 }
        }
        foreach ($st in $streams) {
            foreach ($s in (Read-NewLines $st $true)) {
                if ($w) { $w.WriteLine($s) } else { Add-Content -Path $Log -Value $s -Encoding UTF8 }
                $out.Add($s)
            }
        }
        if ($timedOut) {
            $s = "TIMED OUT after $limit min - stopped PID $($p.Id) (and the processes it started); the run carries on"
            if ($w) { $w.WriteLine($s) } else { Add-Content -Path $Log -Value $s -Encoding UTF8 }
            $out.Add($s)
        }
    } catch {
        $s = "could not start ${Python}: $($_.Exception.Message)"
        if ($w) { $w.WriteLine($s) } else { Add-Content -Path $Log -Value $s -Encoding UTF8 }
        $out.Add($s)
        $code = 9009
    } finally {
        if ($w) { $w.Dispose() }
        foreach ($f in @($inFile, $outFile, $errFile)) { Remove-Item -Path $f -Force -ErrorAction SilentlyContinue }
    }
    $sleptNote = ""
    if ($slept -gt 0) { $sleptNote = "; LAPTOP SLEPT for $slept min of it" }
    Write-Log ("=== $label exited $code ({0:N0}s$sleptNote)" -f ((Get-Date) - $t0).TotalSeconds)
    $script:Steps += ,@($label, $code)
    Save-State ""
    return @($code, ($out -join "`n"))
}

function Invoke-StoreLock([string[]]$arguments, [int]$seconds) {
    # R15.11: storelock.py (acquire / release) for THIS PowerShell's PID, bounded like a step; returns (exit code, text).
    $tag = "{0}_{1}" -f $PID, ([guid]::NewGuid().ToString("N").Substring(0, 8))
    $o = Join-Path $LogDir ".lock_$tag.out"
    $e = Join-Path $LogDir ".lock_$tag.err"
    $code = 1
    $text = ""
    try {
        $argLine = (@($PyArgs + @("storelock.py") + $arguments) | ForEach-Object { Format-Arg $_ }) -join " "
        $lp = Start-Process -FilePath $Python -ArgumentList $argLine -WorkingDirectory $Repo -NoNewWindow -PassThru `
            -RedirectStandardOutput $o -RedirectStandardError $e
        $null = $lp.Handle
        if ($lp.WaitForExit($seconds * 1000)) { $code = $lp.ExitCode } else { Stop-StepProcess $lp.Id; $code = 124 }
        $text = ((@(Get-Content -Path $o -Encoding UTF8 -ErrorAction SilentlyContinue) +
                  @(Get-Content -Path $e -Encoding UTF8 -ErrorAction SilentlyContinue)) -join " ").Trim()
    } catch {
        $text = "could not run storelock.py: $($_.Exception.Message)"
    } finally {
        foreach ($f in @($o, $e)) { Remove-Item -Path $f -Force -ErrorAction SilentlyContinue }
    }
    return @($code, $text)
}

$Steps = @()                              # (label, exit code) of every step, for the closing console line
$FinalWritten = $false

$PrevKilled = Resolve-PreviousRun
if ($Reconcile) {
    if (-not $PrevKilled) { $PrevKilled = "no killed run to close out" }
    Write-Host $PrevKilled
    exit 0
}
Write-Log "daily run start (repo $Repo, python $Python)"
if ($PrevKilled) { Write-Log "PREVIOUS RUN: $PrevKilled" }
Save-State ""
# A FINAL STATUS LINE WHATEVER HAPPENS (Round G 1.8): run_2026-10-18.log ended at "=== BigQuery check" with nothing
# after it. The body runs inside try/finally; if it ends any way other than the closing summary, the finally block
# writes "daily run FINAL: stopped early" with the steps that ran.
try {

# 0. ONE WRITER OF THE STORE (R15.11, Jake 2026-11-20: the missed 05:30 run started at 09:13, the minute he ran the R14
#    block by hand on the same store). storelock.py takes logs\store.lock for this PowerShell's PID before any step;
#    every step runs under it (TOKEN_METRICS_STORE_LOCK_HELD). A LIVE manual holder: this run does NOT start - it logs
#    "SKIPPED: a manual run holds the store (PID, since)", names the MISSED DAY, notifies and exits 76. Another
#    scheduled holder (the Sunday lockup read) is waited for up to -LockWaitScheduledMinutes. A stale lock (PID gone or
#    reused, or older than 6 h) is taken over and recorded in logs\store_lock.log. Released in the finally block below.
$LockWho = "scheduled"
if (-not $Scheduled) { $LockWho = "manual" }
$lk = Invoke-StoreLock @("acquire", "--pid", "$PID", "--who", $LockWho, "--command", "daily_run.ps1",
                         "--wait-scheduled-min", "$LockWaitScheduledMinutes") (($LockWaitScheduledMinutes + 2) * 60)
if ($lk[1]) { Write-Log $lk[1] }
if ($lk[0] -eq $StoreHeld) {
    $skipLine = "daily_run: SKIPPED - MISSED DAY {0}: {1} | log $Log" -f (Get-Date -Format "yyyy-MM-dd"), $lk[1]
    Write-Log $skipLine
    Write-Log "daily run FINAL: SKIPPED - the store was held; nothing ran (exit $StoreHeld). Missed day $(Get-Date -Format 'yyyy-MM-dd')."
    Show-Toast "Crypto-Tracker: daily run SKIPPED (missed day)" "$($lk[1]). Run it by hand when that one has finished. Log: $Log"
    Write-Host $skipLine
    $FinalWritten = $true
    Save-State ""
    exit $StoreHeld
}
if ($lk[0] -eq 0) {
    $StoreLockTaken = $true
    $env:TOKEN_METRICS_STORE_LOCK_HELD = "$PID"
} else {
    # the lock helper itself failed (no Python, a timeout): the run goes on and says so - the steps then take the lock
    # themselves, so a live manual run still refuses them
    Write-Log "STORE LOCK: not taken (storelock.py exit $($lk[0])) - each step takes it itself"
}

# 1. NEAR BigQuery, FIRST, before any other step (Jake 2026-10-12 evening, item 16): his user ADC keeps expiring and
#    service-account keys are blocked by org policy. adc_check.py runs a REAL one-row query. On failure:
#      * run by hand (interactive): log in here - gcloud auth application-default login, then set the quota project -
#        re-test, and continue;
#      * scheduled (-Scheduled, or started by the Task Scheduler service): never wait for a browser; the BigQuery reads
#        are skipped (TOKEN_METRICS_SKIP_NEAR_BQ) and the summary's FIRST line says how to log in.
#    Either way every BigQuery series resumes from its last stored day on the next good run (RUNBOOK 11bs).
function Test-Interactive {
    if ($Scheduled) { return $false }
    if (-not [Environment]::UserInteractive) { return $false }
    try {
        $me = Get-CimInstance Win32_Process -Filter "ProcessId=$PID" -ErrorAction Stop
        $parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($me.ParentProcessId)" -ErrorAction Stop
        if ($parent.Name -in @("svchost.exe", "taskeng.exe", "taskhostw.exe", "conhost.exe")) { return $false }
    } catch { }
    try { if ([Console]::IsInputRedirected) { return $false } } catch { }
    return $true
}
# R15 (b): decided ONCE, before any step. A scheduled run (-Scheduled, which the registered task passes; or no user
# session, or started by the Task Scheduler service, or no console input) never reaches the login below.
$Interactive = Test-Interactive
$BqSkipped = ""
$adc = Invoke-Step "BigQuery check" @("adc_check.py")
if ($adc[0] -ne 0) {
    $gcloud = Get-Command gcloud -ErrorAction SilentlyContinue
    if (-not $Interactive) {
        Write-Log "BigQuery check failed (exit $($adc[0])) - scheduled / non-interactive: no login attempted"
    } elseif (@(2, 3, 9, 124) -notcontains [int]$adc[0]) {
        # Jake 2026-12-10: only an expired sign-in (2), no credentials (3) or a check that hung on a prompt (9, 124) is
        # helped by signing in again. Exit 10 (token refresh refused, e.g. invalid_scope) and the rest are not.
        Write-Log "BigQuery check failed (exit $($adc[0])) - a new Google sign-in would not help: no login attempted"
    } elseif ($gcloud) {
        Write-Log "BigQuery check failed - interactive: logging in (a browser window opens)"
        Write-Host "NEAR BigQuery: the Google login has expired - a browser window opens to log in."
        # BOUNDED (Round G 1.7(b)): the login waits at most $LoginWaitMinutes for the browser, then the run carries on
        $env:CLOUDSDK_CORE_DISABLE_PROMPTS = $null          # this one gcloud call, run by hand, may ask
        $lp = Start-Process -FilePath $gcloud.Source -ArgumentList @("auth", "application-default", "login") -PassThru -NoNewWindow
        $loggedIn = $lp.WaitForExit($LoginWaitMinutes * 60000)
        $env:CLOUDSDK_CORE_DISABLE_PROMPTS = "1"
        if ($loggedIn) {
            # R15: bounded too (60 s), stopped by PID if it hangs
            $qp = Start-Process -FilePath $gcloud.Source -NoNewWindow -PassThru `
                -ArgumentList @("auth", "application-default", "set-quota-project", "near-data-510309")
            if (-not $qp.WaitForExit(60000)) {
                Stop-StepProcess $qp.Id
                Write-Log "gcloud set-quota-project did not finish in 60 s - stopped PID $($qp.Id)"
            }
            $adc = Invoke-Step "BigQuery check (after login)" @("adc_check.py")
        } else {
            Stop-StepProcess $lp.Id
            Write-Log "BigQuery login not completed in $LoginWaitMinutes minute(s) - skipped; the run carries on"
        }
    }
    if ($adc[0] -ne 0) {
        # the em dash from its code point: Windows PowerShell 5.1 reads this BOM-less file as ANSI
        $env:TOKEN_METRICS_SKIP_NEAR_BQ = "1"
        if (@(2, 3, 9, 124) -contains [int]$adc[0]) {
            $BqSkipped = "NEAR BigQuery skipped " + [char]0x2014 + " log in: gcloud auth application-default login"
            Write-Log $BqSkipped
            Show-Toast "Crypto-Tracker: NEAR BigQuery skipped" ("Log in: gcloud auth application-default login, then " +
                "gcloud auth application-default set-quota-project near-data-510309. Each BigQuery series resumes from its " +
                "last stored day on the next good run. Log: $Log")
        } else {
            # Jake 2026-12-10: a failure that is not an expired login names its own cause, never "log in again"
            $BqSkipped = "NEAR BigQuery skipped " + [char]0x2014 + " BigQuery check exit $($adc[0]), not a login problem; see the log"
            Write-Log $BqSkipped
            Show-Toast "Crypto-Tracker: NEAR BigQuery skipped" ("The BigQuery check failed with exit $($adc[0]), which is " +
                "not an expired login. Do not log in again. Log: $Log")
        }
    }
}

# 2. The run, rerun ONCE if the summary shows network-wide trouble.
#    R44 SP (Jake 2026-12-08: "re-read only the sources that had the trouble, not the whole run, then rebuild once"):
#    --defer-build-on-trouble: a run that ends with NETWORK-WIDE TROUBLE leaves its workbook build to the rerun
#    ("BUILD DEFERRED for run <id>") and keeps a plan ("RERUN PLAN: <file>"); the rerun reads again only the tiers the
#    plan names and replays the rest of the run's output (--rerun-plan), then builds once. No plan line: a full rerun.
#    No rerun, or a rerun that did not build: the "workbook build" step builds as the run would have (--build-run).
#    --prime-tail: the closing steps' Credibility build runs beside the run's own build, in a second process.
$run = Invoke-Step "token_metrics" @("token_metrics.py", "--prime-tail", "--defer-build-on-trouble")
$DeferredRun = ""
$m = [regex]::Match($run[1], "BUILD DEFERRED for run (\S+):")
if ($m.Success) { $DeferredRun = $m.Groups[1].Value }
$RerunPlan = ""
$m = [regex]::Match($run[1], "RERUN PLAN: ([^\r\n]+)")
if ($m.Success) { $RerunPlan = $m.Groups[1].Value.Trim() }
$Built = -not $DeferredRun
if ($run[1] -match "NETWORK-WIDE TROUBLE") {
    if (((Get-StepLimit "token_metrics (rerun)") - $RerunPauseMinutes) -lt 30) {
        # R15: the pause and the rerun would not fit in the run budget - the closing steps run instead
        Write-Log "NETWORK-WIDE TROUBLE in the summary - NO rerun: under 30 min of the run budget would be left after the pause"
    } else {
        Write-Log "NETWORK-WIDE TROUBLE in the summary - rerunning once in $RerunPauseMinutes minute(s)"
        # the pause, polled every 5 s so a sleep inside it is seen too (R44 SP); it ends on the wall clock as before
        $pauseEnd = (Get-Date).AddMinutes($RerunPauseMinutes)
        $lastPoll = Get-Date
        while ((Get-Date) -lt $pauseEnd) {
            Start-Sleep -Seconds 5
            $now = Get-Date
            $s = Test-SleepGap $lastPoll $now "the rerun pause"
            if ($s) { Add-Content -Path $Log -Value $s -Encoding UTF8 }
            $lastPoll = $now
        }
        $rerunArgs = @("token_metrics.py", "--prime-tail")
        if ($RerunPlan) { $rerunArgs += @("--rerun-plan", $RerunPlan) }
        $run = Invoke-Step "token_metrics (rerun)" $rerunArgs
        if ($run[1] -match "\(the reader\) and ") { $Built = $true }
        if ($run[1] -match "NETWORK-WIDE TROUBLE") {
            Show-Toast "Crypto-Tracker: network trouble twice" "Both runs hit NETWORK-WIDE TROUBLE. Stored values stand. Log: $Log"
        }
    }
}
if (-not $Built) {
    # R44 SP: the deferred build, when no rerun built the workbook - exactly as the first run would have built it
    [void](Invoke-Step "workbook build" @("token_metrics.py", "--build-run", $DeferredRun, "--prime-tail"))
}
if ($run[0] -eq 75) {
    # RUN LOCK (Round G 1.8): another run held metrics.db for the whole wait; nothing was fetched by this one
    Write-Log "token_metrics did NOT run: another run holds metrics.db (RUN LOCKED - see the line above)"
    Show-Toast "Crypto-Tracker: run skipped" "Another run was using metrics.db; this one did not run. Log: $Log"
} elseif ($run[0] -ne 0) {
    Show-Toast "Crypto-Tracker: run exited $($run[0])" "token_metrics.py did not finish cleanly. Log: $Log"
}

# 2b. NEAR's still-unvested lockups: THE FALLBACK ONLY (D3-2, Jake 2026-10-26). The read has its own weekly task
#     ("Crypto-Tracker NEAR lockups", Sunday 02:15, register_lockup_task.ps1); this step reads only when the last stored
#     read is 8+ days old (the Sunday read failed or did not run), stores nothing when any lockup is unreadable, and
#     resumes a read cut short at its pinned block within 48 h (D2-8). One read at a time (a lock file).
[void](Invoke-Step "NEAR lockups (weekly)" @("near_lockups_weekly.py", "--every-days", "8"))

# 2c. NEAR stage 1 (Round G3 item 6): wallet_inflow_days runs ONCE, inside 2026-11-01..2026-11-07, under that month's
#     BigQuery budget and the top-up reserve rule; on any other day it says so and exits 0. Never wallet_inflows_alltime.
#     R13.1 (Jake 2026-11-19): STAGE 2 NEVER STARTS FROM THIS STEP. When stage 1's day list is there, the step prints one
#     line - "NEAR STAGE 2 WAITING FOR JAKE'S APPROVAL ... Nothing run, nothing billed." - and exits 0, approved or not.
#     Stage 2 starts only by hand: a dated approval in config.NEAR_STAGE2_APPROVAL AND
#     "python check_offline_items.py near_stage2". Do not add that command to this script or to any scheduled task.
[void](Invoke-Step "NEAR stage 1 (November)" @("check_offline_items.py", "near_wallet_inflow_days"))

# 3. Credibility: the root-cause map, then the full report.
[void](Invoke-Step "credibility roots" @("credibility_report.py", "--roots"))
[void](Invoke-Step "credibility report" @("credibility_report.py"))

# 3b. Credibility history (2026-10-11): record this run's verdicts, then per row the flips in 7 / 14 / 28 days,
#     mean and max |gap|, and the rows whose verdict changed since the previous run.
[void](Invoke-Step "credibility history" @("credibility_history.py", "--record"))

# 4. The plain summary, so the log ends with it.
Write-Log "daily run end"
[void](Invoke-Step "daily summary" @("daily_summary.py", "--log", $Log))

# 4b. History gaps (theory layer, Phase 1, 2026-10-12): logs\history_gaps.csv - which series the trajectory engine is
# missing and the cheapest fix. Reads nothing from the network; `python history_gaps.py --run-fixes` runs the free ones.
[void](Invoke-Step "history gaps" @("history_gaps.py"))

# 5. The theory snapshot (Jake 2026-10-11, D2), the LAST step: one row per project, every headline metric with its
#    credibility verdict, NEAR LIMIT flag and coverage days -> snapshots\snapshot_<date>.csv (METRICS.md defines it).
[void](Invoke-Step "export snapshot" @("export_snapshot.py"))

# 6. ONE LINE ON THE CONSOLE (Jake's Phase 1 review 2026-10-12, item 9: the script printed nothing): what ran, the run's
#    exit code, any step that failed, and where the log is. The task's exit code is the run's.
# A FAILED BIGQUERY CHECK NAMES ITS FIX (Jake's review of the ef6dc86 run, item 15): adc_check.py's last line on
# failure is "FIX: <exact command>"; this table is the fallback. A check that failed and then passed after the login
# above is not a failed step.
$AdcFix = @{
    2 = "login expired - run: gcloud auth application-default login; gcloud auth application-default set-quota-project near-data-510309";
    3 = "no credentials or library - run: gcloud auth application-default login (pip install google-cloud-bigquery if missing)";
    4 = "wrong quota project - run: gcloud auth application-default set-quota-project near-data-510309";
    7 = "permission denied - the logged-in user needs roles/bigquery.jobUser on near-data-510309";
    8 = "the one-row query failed - check the network, then: python adc_check.py";
    10 = "Google refused the token refresh and the login is NOT expired - do not log in again; see the log";
    9 = "the check timed out (a login prompt or the network) - run: gcloud auth application-default login; gcloud auth application-default set-quota-project near-data-510309";
    124 = "the check was stopped at its wall-clock limit - run: gcloud auth application-default login; gcloud auth application-default set-quota-project near-data-510309"
}
# R15: adc_check.py's failure is ONE line, "BIGQUERY CHECK: FAILED (exit N) - <why>. FIX: <command>" (was: a second
# line starting "FIX: "); the fix is the text after "FIX: " on either form.
$AdcFixLine = (($adc[1] -split "`n") | Where-Object { $_ -like "*FIX: *" } | Select-Object -Last 1)
if ($AdcFixLine) { $AdcFixLine = $AdcFixLine.Substring($AdcFixLine.IndexOf("FIX: ")) }
$bqOk = ($adc[0] -eq 0)
$failed = @($Steps | Where-Object { $_[1] -ne 0 -and -not ($bqOk -and $_[0] -eq "BigQuery check") } | ForEach-Object {
    $t = "$($_[0])=$($_[1])"
    if ($_[0] -like "BigQuery check*") {
        if ($AdcFixLine) { $t += " ($($AdcFixLine.Substring(5).Trim()))" }
        elseif ($AdcFix.ContainsKey([int]$_[1])) { $t += " ($($AdcFix[[int]$_[1]]))" }
    }
    $t
})
$failText = "no step failed"
if ($failed.Count -gt 0) { $failText = "failed: " + ($failed -join ", ") }
$summary = "daily_run: ran $($Steps.Count) step(s); token_metrics exit $($run[0]); $failText; log $Log"
if ($BqSkipped) { $summary = "$BqSkipped | $summary" }      # the skip notice FIRST (item 16)
if ($PrevKilled -like "*KILLED*") { $summary = "PREVIOUS RUN KILLED - see its log | $summary" }
# R44 SP: a run the laptop slept through says so first - its long steps are not slow steps
if ($SleepGaps.Count -gt 0) { $summary = "LAPTOP SLEPT for $(Get-SleptMinutes) min in $($SleepGaps.Count) gap(s) | $summary" }
# NEARBLOCKS v1 SUNSET (2026-10-31; Jake 2026-10-13, Part E4): fetch/nearblocks.py logs "NEARBLOCKS API SUNSET" when a
# call answers with a Deprecation / Sunset header, HTTP 410 or a sunset message - the console line names NearBlocks
$NbSunset = (($run[1] -split "`n") | Where-Object { $_ -like "*NEARBLOCKS API SUNSET*" } | Select-Object -First 1)
if ($NbSunset) { $summary = "NearBlocks: deprecation/sunset answer - see the log ($($NbSunset.Trim().Substring(0, [Math]::Min(160, $NbSunset.Trim().Length)))) | $summary" }
Write-Log $summary
Write-Host $summary
Write-Log "daily run FINAL: complete - token_metrics exit $($run[0])"
$FinalWritten = $true
Save-State ""
exit $run[0]
} finally {
    if ($StoreLockTaken) {
        # R15.11: released however the run ends (a killed run leaves a dead PID: the next writer takes it over)
        $rl = Invoke-StoreLock @("release", "--pid", "$PID") 60
        if ($rl[1]) { Write-Log $rl[1] }
        $StoreLockTaken = $false
    }
    if (-not $FinalWritten) {
        $ran = ($Steps | ForEach-Object { "$($_[0])=$($_[1])" }) -join ", "
        if (-not $ran) { $ran = "none" }
        Write-Log "daily run FINAL: stopped early - steps that ran: $ran"
        $FinalWritten = $true
        Save-State ""
    }
}
