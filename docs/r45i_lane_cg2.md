# R45i lane CG2: the re-read rule for the bad CoinGecko days, the two-paste laptop block, and laptop-block fixes (2026-12-10)

Worktree branch from `claude/post-freeze` at 1af4899. Not pushed. Item 1 and the laptop-block fixes of Jake's sixth
message of 2026-12-10.

**Deadline: CoinGecko's free tier serves 365 days. 2026-01-10 leaves it on 2027-01-10.** Both pastes must run before
then.

No call to CoinGecko was made from this container. Every run here used a stub in place of the CoinGecko reader, with
`requests.Session.request` and `socket.socket.connect` replaced by a refusal. Every run was on a copy of the dump store
in the scratch folder.

## 1. The extended rule

Jake: "also judge the six projects with no stored DefiLlama price (Aethir, Ether.fi, Fluid, Morpho, Uniswap, World
Mobile, plus any others with bad days), by comparing the stored CoinGecko price with the fresh re-read. Same window,
more than 2%, at least 10 days."

Two rules now pick the bad days. Both use the window 2026-01-01..2026-03-31. Both need more than 2% and at least 10
such days per project. Both leave out Pendle's three timestamp days (2026-01-19, 02-23 and 02-28) by name.

- **The stored-DefiLlama rule** (lane CG, unchanged): the stored CoinGecko `price_usd` is more than 2% from the stored
  `price_usd_llama` of the same day. It reads stored rows only.
- **The re-read rule** (new): the stored CoinGecko `price_usd` is more than 2% from CoinGecko's fresh `market_chart`
  re-read of the same day. The dry run re-reads the whole window for all 20 frozen projects, and for any other
  project the first rule picks. Aerodrome is read from `aerodrome-finance`, the listing its window rows came from.

The days written are the union of the two. On each such day the write overwrites price, market cap and implied supply,
as before. A day is written only when the re-read serves all three.

The gap of the re-read rule is stored ÷ re-read − 1. The gap of the stored-DefiLlama rule is stored ÷ DefiLlama − 1.

## 2. The script: `coingecko_reread.py`

**The dry run (D1)**, `python coingecko_reread.py --wait 60`:

- re-reads the window once per frozen project (one `market_chart` call per project and listing);
- applies both rules and prints the days each rule leaves out and why;
- prints one `PLAN` line per frozen project: the day count, the first and last day, the worst gap against the re-read
  and against DefiLlama, the rule or rules that picked the days with their counts, and the rows it would write;
- writes the plan to `logs/coingecko_reread_<stamp>_plan.json`: every row to write with its old row and its new value,
  the rule or rules that picked its day, the store it was made on, and whether every re-read succeeded;
- writes nothing to the store. It opens the store read-only.

**The write (W1)**, `python coingecko_reread.py --write --wait 60`, writes exactly the plan's rows and nothing else.
It reads the newest plan file, or the one `--plan` names. It refuses, with a `WRITE REFUSED` line, exit 3 and nothing
written, when:

- there is no plan file;
- the plan named is older than the newest dry run's plan;
- the plan is incomplete, because a re-read failed in the dry run;
- the plan was made on another store;
- a planned row's stored value, source or `fetched_at` changed since the dry run;
- a planned day is now older than CoinGecko's 365-day limit;
- a re-read now disagrees with a planned new value by more than one part in a million.

Then, as before: export every row it will overwrite to `logs/coingecko_reread_<stamp>_export.csv`, write in one
transaction with a new `fetched_at`, read every row back, and write `logs/coingecko_reread_<stamp>_overwritten.json`
with old and new values. The record now also names the plan and the rule or rules per row. `--restore` is unchanged.

The store lock comes first in every mode, as before. A held lock prints `STORE LOCKED` and exits 76.

`--project` narrows the dry run only. The write refuses it, because the write takes the plan as it is.

## 3. The stubbed dry run

On a copy of the dump store (as-of 2026-10-13), with the as-of day set to 2026-12-10. The stub serves a synthetic
"corrected" history built from stored rows only. The values are not data. They only exercise the paths.

- On a day with a stored DefiLlama price it serves that price, and the market cap scaled by the same ratio.
- For Aethir, Ether.fi, Fluid, Morpho, Uniswap and World Mobile it serves the stored price and market cap ÷ 1.05 on
  2026-02-01..2026-02-20, 20 days.
- For Aave it serves them ÷ 1.05 on 2026-03-01..2026-03-05, 5 days, under the 10-day floor.
- Every other day it serves the stored values.

Output, the `PLAN` lines and the end (the `not selected` and `market_chart` lines are left out):

```
PLAN Aave: 0 days picked (stored-DefiLlama rule: no stored DefiLlama price; re-read rule: 5 day(s) over 2%)
PLAN Aerodrome: 72 day(s) 2026-01-10..2026-03-27; worst gap stored vs re-read +66.39% on 2026-03-22; worst stored vs DefiLlama +66.39% on 2026-03-22; picked by stored-DefiLlama 72, re-read 72 (both 72); 144 row(s) on 72 day(s) to write; 0 unchanged; 0 not served; 0 refused (older than 365 days); 0 still more than 2% from DefiLlama
PLAN Aethir: 20 day(s) 2026-02-01..2026-02-20; worst gap stored vs re-read +5.00% on 2026-02-01; worst stored vs DefiLlama none; picked by re-read 20 (both 0); 40 row(s) on 20 day(s) to write; ...
PLAN Chainlink: 72 day(s) 2026-01-10..2026-03-27; worst gap stored vs re-read +16.79% on 2026-03-08; ... picked by stored-DefiLlama 72, re-read 72 (both 72); 144 row(s) on 72 day(s) to write; ...
PLAN Ether.fi: 20 day(s) 2026-02-01..2026-02-20; ... picked by re-read 20 (both 0); 40 row(s) on 20 day(s) to write; ...
PLAN Ethereum: 0 days picked (stored-DefiLlama rule: 0 days; re-read rule: 1 day(s) over 2%)
PLAN Fluid: 20 day(s) 2026-02-01..2026-02-20; ... picked by re-read 20 (both 0); 40 row(s) on 20 day(s) to write; ...
PLAN GEODNET: 47 day(s) 2026-02-05..2026-03-27; worst gap stored vs re-read +15.11% on 2026-03-05; ... picked by stored-DefiLlama 47, re-read 47 (both 47); 94 row(s) on 47 day(s) to write; ...
PLAN Hyperliquid: 0 days picked (stored-DefiLlama rule: 0 days; re-read rule: 1 day(s) over 2%)
PLAN Maple: 29 day(s) 2026-02-13..2026-03-27; worst gap stored vs re-read +6.40% on 2026-03-23; ... (both 29); 58 row(s) on 29 day(s) to write; ...
PLAN Morpho: 20 day(s) 2026-02-01..2026-02-20; ... picked by re-read 20 (both 0); 40 row(s) on 20 day(s) to write; ...
PLAN Near: 0 days picked (stored-DefiLlama rule: 0 days; re-read rule: 4 day(s) over 2%)
PLAN OriginTrail: 0 days picked (stored-DefiLlama rule: no stored DefiLlama price; re-read rule: 0 day(s) over 2%)
PLAN Pendle: 25 day(s) 2026-01-10..2026-02-08; worst gap stored vs re-read +47.56% on 2026-02-08; ... (both 25); 50 row(s) on 25 day(s) to write; ...
PLAN Plume: 70 day(s) 2026-01-10..2026-03-27; worst gap stored vs re-read +614.86% on 2026-02-25; ... (both 70); 140 row(s) on 70 day(s) to write; ...
PLAN Pyth: 0 days picked (stored-DefiLlama rule: no stored DefiLlama price; re-read rule: 0 day(s) over 2%)
PLAN Sky: 0 days picked (stored-DefiLlama rule: 0 days; re-read rule: 1 day(s) over 2%)
PLAN Solana: 0 days picked (stored-DefiLlama rule: no stored DefiLlama price; re-read rule: 0 day(s) over 2%)
PLAN Uniswap: 20 day(s) 2026-02-01..2026-02-20; ... picked by re-read 20 (both 0); 40 row(s) on 20 day(s) to write; ...
PLAN World Mobile: 20 day(s) 2026-02-01..2026-02-20; ... picked by re-read 20 (both 0); 40 row(s) on 20 day(s) to write; ...
PLAN FILE: <scratch>/logs/coingecko_reread_<stamp>_plan.json
DRY RUN: 870 row(s) would be overwritten; nothing written. Review this, then run the write (--write), which writes exactly these rows.
STUB CALLS: 20 calls, one per frozen project, each for 344 days (2026-01-01 to 2026-12-10); Aerodrome's from aerodrome-finance
```

Implied supply is unchanged on these days, because the stub scales price and market cap together. So two rows per day
would be written. On Jake's laptop CoinGecko's corrected supply may differ, and then three rows per day are written.

What the stubbed runs showed:

- **The write** took the newest plan, re-read the 12 planned projects, checked, exported 870 rows, wrote them and read
  all 870 back OK. The rows that differ from the untouched copy are exactly the plan's 870 keys, at the plan's values.
- **`--restore`** of the export gave a store identical to the untouched copy, row for row (219,868 rows).
- **Refusals**, each with nothing written and the store identical to the untouched copy afterwards:
  - the same plan run a second time, after the write: "870 planned row(s) changed in the store since the dry run";
  - an older plan named with `--plan` after a newer dry run: "older than the newest dry run's plan";
  - a stub serving Fluid 1% lower at write time: "the re-read now disagrees with 40 planned new value(s)";
  - a dry run where Pyth's read failed: `PLAN INCOMPLETE`, D1 exits 1, and the write refuses the plan;
  - a store with no logs folder: "no plan file".
- **The lock:** with a live holder on the copy's lock, both the dry run and `--write` printed `STORE LOCKED` and
  exited 76 before any read.
- **The pastes' own python:** R1 and R2 were cut from the doc and run on a copy laid out as Jake's repo. R1 printed the
  lane CG counts. R2 printed "read back: 870 row(s) as written, 0 mismatch(es)", the plan it wrote, the export path and
  the undo command.

## 4. The laptop block, now two pastes

`docs/r45g_laptop_block_cg.md`, rewritten. Both pastes are one PowerShell 5.1 block each, plain ASCII, with every
python in a here-string. The deadline 2027-01-10 is the first line of each paste and the first line of the doc.

- **Paste one:** S0 the `logs\store.lock` check; R1 the read-only listing of the days the stored-DefiLlama rule picks;
  D1 the dry run with `--wait 60`, tee'd to `logs\r45i_cg_dryrun.txt`, which writes the plan file. It stops on
  `STORE LOCKED` and on a failed read. It ends by asking Jake to send D1 and the plan file and to hold paste two until
  the review.
- **Paste two:** W1 the lock check again, then `--write --wait 60`, which reads the newest plan file, tee'd to
  `logs\r45i_cg_write.txt`. It stops on `STORE LOCKED` and on `WRITE REFUSED`. R2 reads every overwritten row back
  against the JSON record, and prints the plan it wrote, the export path and the restore command.

## 5. Laptop-block fixes

Jake: "docs/r45f_laptop_block_plume.md V4 builds with --all, which renders 31 projects. Use the default scope." and
"V5 opens token_metrics_reader.xlsx. The reader is token_metrics.xlsx."

`token_metrics.py` writes `token_metrics.xlsx` (the reader) and `token_metrics_audit.xlsx` (the audit). Its default
scope is `portfolio.txt` when that file exists.

Fixed, all in `docs/r45f_laptop_block_plume.md`:

1. V4's command: `python token_metrics.py --no-fetch --all --wait 60` is now `python token_metrics.py --no-fetch --wait
   60`.
2. The step list above the block said V4 builds with `--no-fetch --all --wait 60`. It now says `--no-fetch --wait 60`,
   the default scope.
3. V5's reader: `token_metrics_reader.xlsx` is now `token_metrics.xlsx`.

Checked and found right, with nothing to fix. Every PowerShell block in the round's docs was read for an `--all` build,
a wrong workbook name and any other file name:

- `docs/r45_laptop_block_afix.md`: builds with `--project Aerodrome`; opens `metrics.db` and the logcache; no workbook.
- `docs/r45_lane_ar.md`: opens `token_metrics.xlsx`.
- `docs/r45b_lane_d.md`: opens `token_metrics_audit.xlsx`.
- `docs/r45c_adc_scope.md` (two blocks): `logs\run_*.log` (written by `windows\daily_run.ps1`), `near-bq.json` in the
  logcache, `metrics.db`; no build.
- `docs/r45e_laptop_block_f.md`: `token_metrics_audit.xlsx`, `metrics.db`, `near-lockups-read.json`,
  `logs\near_lockups_*.log` (written by `windows\near_lockups_run.ps1`), `logs\run_*.log`; no build.
- `docs/r45f_lane_seam.md`: `metrics.db` only.
- `docs/r45g_laptop_block_aepoch.md`: builds with `--project Aerodrome`; opens `token_metrics_audit.xlsx` and
  `metrics.db`.
- `docs/r45g_laptop_block_cg.md`: no build; `metrics.db` and its own logs.
- `docs/r45h_lane_dil.md`: `token_metrics_audit.xlsx` and `metrics.db`; no build.
- `docs/r45h_lane_rev.md`: `token_metrics_audit.xlsx`, `token_metrics.xlsx` and `metrics.db`; no build.

No other `--all` and no other `token_metrics_reader` appears in any r45 doc.

## 6. Frozen moves

None from this lane. The script and the docs change no build input. The overwrite on Jake's store reaches the dumps
only through the follow-up lane of docs/r45g_lane_cg.md section 4, which declares every frozen move with before and
after. Section 4.2 there already lists the cells the six projects' days would move.

For that follow-up lane: the `why` text in config `_wire_r45g_cg_reread` names only the stored-DefiLlama rule. It
should name both rules when the fixture is cut. This lane left config untouched.

## 7. Checks

Run once at the end, after `free -g` showed 15 GB available:

- `python project_freeze.py --compare all`: 20 projects, 0 undeclared moves.
- `python measuring_guard.py --compare tests/fixtures/guard_baseline.json`: 0 violations.
- `python -m pytest -q tests/test_r44_aero_float.py tests/test_r44_origintrail_pca.py tests/test_r42_origintrail_stake.py`:
  31 passed.

No new tests, as the round rules say. One build, the compare above.
