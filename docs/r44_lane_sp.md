# R44 lane SP: a faster daily run with no stored value or cell changed (2026-12-08)

Jake's request: the daily run takes 3 to 5 hours and holds the store half the day. Make it faster with no change to
any stored value or workbook cell. Six items: what fired the 12-08 rerun and which tier settles last; a rerun that
re-reads only the troubled sources and builds once; timed and cut closing steps; no budget cut below need; a cell-by-cell
proof; and a LAPTOP SLEPT line in the daily summary.

**Short answer.** The closing steps built the same full workbook three times. They now build it once, and that build
runs beside the run's own build instead of after it. The rerun after network-wide trouble now reads again only the
tiers that need it and replays the rest of the first run, and the workbook is built once across the run and its
rerun. A sleep of more than 5 minutes is named in the daily summary. On the fixture store every cell of the reader and
the audit file is identical before and after, and all 20 frozen projects compare with 0 undeclared moves. Your logs
are on your laptop, so the parts of item 1 that need them are in `docs/r44_laptop_block_sp.md` block A.

## 1. What fired the 12-08 rerun, and which tier settles last

### What fires NETWORK-WIDE TROUBLE (confirmed from the code)

- `token_metrics.run_banner` prints the NETWORK-WIDE TROUBLE line when at least 4 different sources
  (`NETWORK_WIDE_MIN_SOURCES = 4`) have a failed Run Log entry that looks like the network.
- An entry looks like the network when its status is `failed` and either:
  - it is a tier timeout (`TIER TIMED OUT`) whose cause is not CODE and not THROTTLED, so NETWORK and UNCLASSIFIED
    timeouts count; or
  - its message contains one of `NETWORK_SIGNS`: timed out, timeout, connection, could not connect, refused, reset by
    peer, temporarily unavailable, max retries, name resolution, failed to resolve, 502, 503, 504, remote end closed.
- A tier timeout's cause comes from its own calls (`fetch.timeout_cause`). NETWORK means 3 or more timeouts,
  connection errors or 5xx answers, or 3 calls of 10 seconds or more, or a tenth of the calls failed. UNCLASSIFIED
  means no call record or a mix. Both count towards the banner.
- The match is on substrings of the lower-cased message. A message that merely contains "502" (a row count or a
  block number) or the word "connection" counts. This round does not change that rule; it is named here because it can
  fire the banner on a source that did not have network trouble.
- `windows/daily_run.ps1` reruns when the token_metrics step's output matches `NETWORK-WIDE TROUBLE` and the run
  budget still leaves 30 minutes after the 15-minute pause. On 12-08 the first run ended about 11:08:50 and the rerun
  started at 11:23:57, which is that pause.
- `daily_summary.py` section 2 lists the same line.

Which four or more sources fired it on 12-08 is in your log, not here. Block A prints the NETWORK-WIDE TROUBLE line of
each run with the sources it names, and the store's Run Log entries that counted towards it.

### Which tier settles last, and why (confirmed from the code)

- The fetch stage starts every tier in one dispatcher, longest budget first, half a second apart (`fetch.start_order`).
- Three tiers have the longest budget, 900 seconds: `tokenjar`, `pyth_chain` and `business`. They start at 0, 0.5 and
  1.0 seconds. `nearblocks` follows at 750 seconds (its budget is computed from its declared calls at its plan's pace).
- So the fetch stage can never end later than 901 seconds after it starts, and the last tier to settle is one of
  those three whenever one of them uses its whole budget.
- Each of the three can use it legitimately:
  - `tokenjar` reads Uniswap's TokenJar inflows newest day first on twelve chains, about 231 seconds a day keyless. It
    starts new chain-days until 780 seconds and makes no call after 840 seconds. After missed days it reads until
    then.
  - `pyth_chain` reads Pyth's stake once a staking epoch, measured at 8 minutes with the 429 waits, and scans the
    Council vault's buybacks backwards within the tier's budget.
  - `business` gives each of its sources its own budget, 780 seconds in all, with the CCIP walk last.
- "Settled except one by about 10:49, the last one about 15 minutes later" fits this exactly: the catch-up ended at
  10:45:21 and 900 seconds after the tiers started is about 11:00 to 11:01.
- A tier cut at its budget never moves the `fetch tiers settled n/N` counter: only a tier that finishes calls
  `progress.tick`. That is why the 12-08 rerun showed 114/115 until the dispatcher gave up on the last tier. The
  laptop has 115 tiers; this branch has 116 since lane AL added `allium_solana_p2p`.
- The 12-08 catch-up took its whole budget: "4 day(s) read in 608s" against the default 10 minutes
  (`fetch.archive.CATCH_UP_BUDGET_MIN`).

Which of the three it was on 12-07 and 12-08 is in your log. Block A prints the last eight tiers to settle with their
clock times, and the eight slowest tiers of each run from the table printed after `fetch took`.

### What the 12-07 log shows

The 12-07 run had no log line for 195.8 minutes after the catch-up. token_metrics prints a heartbeat line at least once
a minute for its whole run, so a gap that long means the process did not run: the laptop slept. Block A prints that gap
from the log, and Windows' own sleep and wake events of that morning (Kernel-Power 42 and 107, Power-Troubleshooter 1).

### What needs your block

| Question | Confirmed from code | Needs block A |
|---|---|---|
| What fires the banner and the rerun | yes | |
| Which sources fired it on 12-08 | | yes (A1, A4) |
| Which tier can settle last, and why | yes | |
| Which tier did settle last on 12-07 and 12-08 | | yes (A2, A3) |
| Why the rerun sat at 114/115 | yes | the tier's name (A2) |
| The 12-07 sleep | the heartbeat rule | the gap and Windows' events (A5, A6) |
| Why the 12-08 rerun's build was still running at 12:11 | | yes (A1: the `upserted`, `fetch took` and `wrote` times) |

## 2. The rerun reads again only what needs it, then builds once

### What changed

- `token_metrics.py` keeps each tier's own output of the run (`fetch_all(keep_tier_outputs=True)`).
- When the run ends with NETWORK-WIDE TROUBLE it writes a plan to `logs/rerun/<run id>.pkl` and prints two lines:
  `RERUN SCOPE: n of N tier(s) read again on a rerun (...)` and `RERUN PLAN: <file>`.
- With `--defer-build-on-trouble` (the daily run passes it) such a run does not build the workbook. It prints
  `BUILD DEFERRED for run <id>`.
- `windows/daily_run.ps1` passes the plan to the rerun: `token_metrics.py --prime-tail --rerun-plan <file>`.
- The rerun runs only the plan's tiers. Every other tier hands back the first run's output as if it had run
  (`fetch_all(replay=...)`). Validation, the collision guards, the derivations, the checks and the gap report then run
  as in any run, and the rerun builds the workbook once.
- If no rerun builds (the budget leaves no room, or the rerun fails), a `workbook build` step builds the workbook as the
  first run would have: `token_metrics.py --build-run <id>`, with that run's id, so its Run Log, gaps and review.
  That step may use the closing steps' reserve, because without it there would be no workbook that day.
- A plan from another day, another project scope or other adapter files is refused, and the rerun is a full one. A
  banner source that is not a tier's own (nothing to scope by) leaves no plan, and the rerun is a full one.

### Which tiers the rerun reads again

A full rerun the same day runs every tier again. Here is what each tier then does, and what the scoped rerun does in its
place.

| Tier in the first run | What a full rerun does with it | What the scoped rerun does |
|---|---|---|
| had network trouble | reads again | reads again |
| timed out, any cause | reads again (its marks were dropped) | reads again |
| had a FAILED read | reads again (a failed read sets no mark) | reads again |
| had a daily mark not kept (its rows did not reach the store) | reads again | reads again |
| none of these: its once-a-day reads | finds this morning's mark and reads nothing | replays nothing of them |
| none of these: its every-run reads | reads the same source again and hands back the same rows | replays the first run's rows |

- The daily marks are written only after the store write succeeded (`DailyChecks.commit`), and each mark carries the
  tier that set it. The plan drops from a tier's replay the rows of every series its committed marks cover. Those are
  exactly the reads a same-day rerun skips.
- A mark whose key does not name a project and a metric covers nothing, so its tier's rows are replayed. Replayed rows
  are re-stored as they are, so the stored value is the same either way.
- The review items and gaps a tier raised on a series its marks cover are not replayed either, because a same-day rerun
  raises nothing on a read it skips.
- A replayed tier's Run Log lines are the first run's lines, each ending
  `[replayed from run <id>: no trouble there, not read again]`. A full rerun would log "read today already" for its
  once-a-day reads instead. That is the one place the rerun's own tabs read differently from a full rerun's; the
  stored figures do not.
- The every-run rows are replayed, not left out, because they take part in the frame. A full rerun's collision guard
  keeps the earlier tier's row. In the test, a tier-1 every-run read and a troubled tier-2 read write the same day:
  the full rerun keeps the tier-1 row, and so does the scoped rerun. A rerun of the troubled tier alone would have
  stored the tier-2 figure.

### What "the same stored result" rests on

- For the troubled, timed-out and failed tiers, the scoped rerun runs the same code as a full rerun.
- For a once-a-day read, a full rerun reads nothing, and so does the scoped rerun.
- For an every-run read, a full rerun reads the source again about 40 minutes later. The scoped rerun stores the first
  run's answer. The two are the same when the source has not moved in between. A live current value, such as a supply
  read at the newest block, can move in that time. That is the one case where a full rerun would store a later reading
  of the same day; it is not a different rule, only a different minute.
- The test `test_2_the_scoped_rerun_stores_what_a_full_rerun_stores` runs both from the same store and marks, through
  the real `fetch_all`, the real `DailyChecks` and the real upsert, and compares every stored row.

## 3. The closing steps: timed, and cut

### What each step did (before)

- `token_metrics` builds the audit file and the reader once.
- The closing steps then built the same full workbook (every project, as of today, no run id) three more times:
  - `credibility_report.py --roots` built and evaluated it. `credibility report`, `credibility history --record` and
    `daily summary` read that evaluation from its cache (`metrics.db.credibility.pkl`).
  - `history_gaps.py` built it again.
  - `export_snapshot.py` built it again and evaluated its Credibility tab again.
- No step of the daily run runs a LibreOffice recalc. `credibility_report.py --libreoffice` and `recalc_check.py`
  exist, but the daily run calls neither, so there was nothing to run twice.

### What changed

1. **One build for the closing steps.** The Credibility evaluation's cache entry now also keeps the evaluated workbook
   and its headline cells. `history_gaps.py` and `export_snapshot.py` read it (`credibility_report.shared_build`) when
   the entry's key is the key of their own build now and it was built as of the same day. Otherwise they build as
   before.
2. **The key names every input of the build.** A changed input always rebuilds:
   - the store file's bytes (sha256), where it was row counts and a sum;
   - every code, config and data file of the repo (outputs, logs, caches and the test suite aside;
     `tests/fixtures/*.json` are read by config and kept in), where it was six named files;
   - the provisional-held file the build reads from `.cache/logscan`;
   - the `TOKEN_METRICS_*` settings and the presence of the read keys (never their values);
   - the previous snapshot the continuity guard reads;
   - the narrowing and the evaluator, as before.
   - An evaluation whose store moved under it is not kept.
3. **That build runs beside the run's own build.** With `--prime-tail` (the daily run passes it) token_metrics starts
   `credibility_report.py --prime` in a second process when it starts its own build, and waits for it before it
   exits. The second process starts from the environment token_metrics was started with. When the closing steps
   start, the evaluation is ready. A write to the store in between (the NEAR lockup fallback) changes the key, and
   the Credibility step then builds as before.
4. **The run and its rerun build once** (item 2).

Nothing is dropped. Every step still runs, in the same order, with the same checks. The evaluator is the same
`xlcalc` evaluation of the same workbook. `TOKEN_METRICS_FRESH_EVAL=1` still forces a fresh evaluation in every step.

Running the closing steps side by side was looked at and left alone. With the build shared, each step is a few seconds
to a minute, and existing tests pin their order (the daily summary, then the history gaps, then the snapshot last).

### Timings

Measured here on the fixture store (the 20 real dumps, 31 projects rendered), with the steps as the daily run runs
them, before (code at `c002434`) and after (this change). This machine has 4 cores and was shared with other lanes
(load about 9 throughout), so wall times run about twice the CPU times. CPU is the user and system time of the step
and every process it started, so the primed build counts in the after-build's CPU.

| Step | Before wall | Before CPU | After wall | After CPU |
|---|---:|---:|---:|---:|
| build: reader and audit file (after: with the closing steps' build primed beside it) | 732 s | 325 s | 1,103 s | 571 s |
| credibility roots | 725 s | 330 s | 4.6 s | 1.9 s |
| credibility report | 4.3 s | 1.9 s | 4.6 s | 2.0 s |
| credibility history | 4.5 s | 1.8 s | 4.2 s | 1.7 s |
| daily summary | 4.1 s | 1.7 s | 4.2 s | 1.8 s |
| history gaps | 534 s | 294 s | 70 s | 31 s |
| export snapshot | 667 s | 356 s | 81 s | 36 s |
| **total** | **2,670 s** | **1,311 s** | **1,273 s** | **644 s** |

- Builds of the full workbook: four before (the run's, Credibility's, the history gaps', the snapshot's), two after
  (the run's and the primed one, side by side).
- Wall time of the build step and the closing steps: 44.5 minutes before, 21.2 minutes after (-52%).
- CPU: 1,311 s before, 644 s after (-51%).
- The two builds cost 655 s of CPU before and 571 s after. Two hot spots inside every build are now worked out once:
  `fetch.base._measuring_point` (about 10 million calls a build, from `config.is_modelled` via the coverage audit) and
  the secret list `redact` builds from the environment (about 60,000 calls a build). Both keep the same answer; a
  change to config's markers or to any environment variable works them out again.
- One build alone, the proof's builds below: 335 s of CPU before, 295 s after (-12%), 675 s and 597 s of wall time.
- The after-build's wall time (1,103 s) is the two builds sharing 4 busy cores. On an idle laptop with 4 or more cores
  the two run side by side, so that step should take about as long as the run's build alone. Block B prints your
  laptop's own times.
- The catch-up and the fetch tiers are not timed here: they read the network, and their budgets are unchanged (item 4).
  On a day with network-wide trouble the rerun also saves one full build (the first run's is deferred) and the fetch of
  every tier that had no trouble.
- Memory: while the two builds run side by side the step holds both. Each took about 1.7 GB here. If the laptop is short
  of memory, take `--prime-tail` out of its three lines in `windows/daily_run.ps1`; the closing steps then
  build once, after the run, as the first step of the tail.

## 4. No budget cut, no data dropped

- No tier budget, catch-up budget, step limit or run budget changed. The only new limit is the `workbook build`
  step's 45 minutes, a step that did not exist.
- The rerun reads again every tier that a full rerun would read for a reason (trouble, timeout, failure, a mark not
  kept). It replays every other tier's rows except the ones a same-day rerun skips.
- The cache never stands in for a build whose inputs changed.

## 5. The proof

### On the fixture store (here)

The store is the 20 real dumps the tests use (`tests/real_dump.to_store` over `fixtures/real_*.json`, as of
2026-10-13). The workbook renders all 31 projects: the 20 with dumps and 11 with nothing stored. So all 31 projects'
rows are compared, but only 20 carry figures. Your store has figures for all 31; block B proves it there.

Each version built the reader and the audit file from its own copy of the same store
(`token_metrics.py --no-fetch --all`), then ran the closing steps.

| Compared | Cells | Result |
|---|---:|---|
| reader (`token_metrics.xlsx`), every cell of all 15 sheets, formula and value | 85,147 | identical |
| audit file (`token_metrics_audit.xlsx`), every cell of all 19 sheets, formula and value | 1,291,807 | identical |
| projects on Master | 31 | the same 31, in the same order |
| `history_gaps.csv` | | identical |
| `snapshots/snapshot_2026-12-08.csv` | | identical |
| credibility report, credibility roots (from its CREDIBILITY lines), daily summary | | identical |
| credibility history rows recorded | | identical |

- The one cell that differs between any two builds is the Run Log's title, which carries the build's clock time
  ("workbook built HH:MM UTC"). It is named apart, not hidden.
- Both builds ran with one hash seed (`PYTHONHASHSEED=0`). Without it, 128 rows of the audit file's Data sheet sit in
  another order: the `_sinceburn` view rows of each project, whose metrics config.py adds by looping over a set of
  strings (config.py, the R22 "burn since" block). Python orders a set of strings by a hash seed that changes with every
  process, so any two builds of one store differ in that order, before this round as after it. The rows themselves are
  identical (the Data sheet is the same multiset of 23,865 rows), and every other sheet reads Data by key, not by row.
  The unseeded comparison showed exactly that: 590 cells of 128 Data rows in another place, 0 cells anywhere else.
  This round does not touch it. Sorting that set in config.py would make the order fixed; it is a one-line change in
  the middle of config.py, outside this lane.
- `credibility roots` before printed one more line than after: the build's own Hyperliquid OPTION C note, which the
  build prints wherever it runs. After this change that build runs in the primed process. Only the primed process's
  last line is logged, so its copy of the note does not reach the daily log. The run's own build still prints the note.
  The report from its first CREDIBILITY line is identical.

### The frozen projects

`python project_freeze.py --compare all`, on this change: all 20 frozen projects, 9,140 cells, 0 undeclared moves.

| Project | Cells | Undeclared |
|---|---:|---:|
| Aave | 352 | 0 |
| Aerodrome | 499 | 0 |
| Aethir | 614 | 0 |
| Chainlink | 496 | 0 |
| Ether.fi | 390 | 0 |
| Ethereum | 614 | 0 |
| Fluid | 370 | 0 |
| GEODNET | 584 | 0 |
| Hyperliquid | 633 | 0 |
| Maple | 377 | 0 |
| Morpho | 362 | 0 |
| Near | 629 | 0 |
| OriginTrail | 276 | 0 |
| Pendle | 390 | 0 |
| Plume | 339 | 0 |
| Pyth | 350 | 0 |
| Sky | 499 | 0 |
| Solana | 423 | 0 |
| Uniswap | 489 | 0 |
| World Mobile | 454 | 0 |

### On your store

Block B in `docs/r44_laptop_block_sp.md` does the same on a copy of your store: it builds with the code at `c002434`
and with this change, compares every cell of the reader and the audit file for your 31 projects, compares the closing
steps' outputs, and prints each step's time before and after. It reads `metrics.db` once, to copy it.

## 6. LAPTOP SLEPT for N min

- `windows/daily_run.ps1` polls each step every 2 seconds and the rerun pause every 5 seconds. Two polls more than
  5 minutes apart (`-SleepGapMinutes 5`) mean the PowerShell did not run: the laptop slept.
- Each gap is logged at once: `LAPTOP SLEPT for N min (no poll from 05:36:56 to 08:52:43, during token_metrics) -
  the clock moved while the laptop slept; not a slow run`. N is the gap in minutes, rounded.
- The step's exit line says how much of it was asleep: `=== token_metrics exited 0 (13087s; LAPTOP SLEPT for 196 min
  of it)`.
- The console line starts `LAPTOP SLEPT for N min in K gap(s) |`.
- `daily_summary.py` puts one line per gap under its title, before the run's counts. It reads the PowerShell's lines,
  and also any gap of more than 5 minutes between two timestamped lines of a token_metrics step. token_metrics
  prints a heartbeat at least once a minute, so such a gap means the process did not run. That second reading also
  finds the 12-07 sleep in the old log. A gap both readings see is listed once.
- A closing step that prints nothing for 8 minutes is not called a sleep: it has no heartbeat.
- The rerun pause is now 180 sleeps of 5 seconds instead of one sleep of 15 minutes. It still ends on the wall clock.

## Tests

- New: `tests/test_r44_sp.py` (23 tests): the sleep lines and the PowerShell's polls; the banner's rule; the scoped
  rerun against a full rerun through the real `fetch_all`, the real `DailyChecks` and the real upsert; why the
  every-run tiers are replayed; the plan's tiers, its refusals and its file; the run that defers its build, the rerun
  that builds once, and `--build-run` (token_metrics end to end, fetch and build faked); the cache key against each
  input; one build for the reports, the history gaps and the snapshot; an evaluation whose store moved is not kept; the
  prime beside the run's build; the two memos give the same answers and follow their inputs.
- Changed pins: `tests/test_r15_daily_run.py` (the worst-case run simulates the `workbook build` step too),
  `tests/test_round_d2.py` (`workbook build`, like the rerun, is not in the list of always-run steps) and
  `tests/test_round_p3_4.py` (the token_metrics step's command line now carries its two flags; still no catch-up flag).
- Run, all passing: `test_r44_sp`, `test_r15_daily_run`, `test_round_d2`, `test_round_d3`, `test_round_d4`,
  `test_round_g`, `test_round_g15`, `test_round_p3_4`, `test_round_p4_q6`, `test_credibility_history`,
  `test_final_round`, `test_nearblocks_v3`, `test_review_ef6dc86`, `test_disk_guard`, `test_r22_bq`,
  `test_decisions_6f8c86c`, `test_p2f3_near_throttling`, the `test_adapters` tests of the daily summary, the banner,
  the tier summary, the dispatcher and redaction, and the `test_signoff_fixtures` midnight test.
- Four tests that start token_metrics failed here only because this shared machine had under 1 GB of disk free (the
  disk guard's exit 74). With `TOKEN_METRICS_MIN_FREE_GB=0.5` set for that run they pass. Nothing in the repo changes
  the guard.
- `tests/test_progress.py::test_every_entry_point_is_line_buffered_before_it_runs` fails on `fetch/allium.py`, which
  lane AL added at `c002434`. It fails the same way before this change.
- `gate.py` was not run, as asked.
