# R45k: keys in stored text (Jake 2026-12-11)

## What the upload showed

- The uploaded metrics.db holds no "[redacted]" marker anywhere. It is the copy before your packing script ran.
- Your script's 1,950 metrics rows are the host name eth-mainnet.g.alchemy.com, written as "... via eth-mainnet.g.alchemy.com". There is no key in any of them.
- The one real leak is 7 run_log rows from 2026-09-23 and 2026-09-24. Each holds the full Alchemy URL with the key in its path. They were written before the store began redacting run_log on 2026-09-29.
- The two uploaded workbooks hold no key.
- Your Alchemy key was in the uploaded file. Rotate it.

## Code paths that could still write a key, and the fix

One rule, two helpers in fetch/base.py: every URL is cut to its host name (host_of), and secret values from the environment are masked wherever they appear.

- fetch.base.redact (used by run_log, the gap report, the review queue's basis, every log record and the stdout of the scripts that install it): it kept the path of a URL it judged keyless, and "/v2/***" for others. It now keeps the host name only.
- fetch.base.mask_url (used in HTTP error text): it kept everything before /v2/. It now returns the host name only.
- store.upsert wrote metrics.source with no redaction. It now goes through fetch.base.safe_source.
- store.record_review wrote reason and source with no redaction. Both now go through the helpers.
- store.record_staging wrote source and note with no redaction. Both now go through the helpers.
- near_p2p_history.py, rederive.py and fetch/archive.py write rows to the store directly, past the store's methods. Their run_log text and source strings now go through the helpers.
- adc_check.py, credibility_history.py, credibility_report.py, daily_summary.py, export_snapshot.py, history_gaps.py and near_lockups_weekly.py did not redact their output, which daily_run.ps1 writes to the run's log. They now install the redaction at start.

safe_source is narrower than redact. A source string is part of how the build tells one measuring point from another. So it masks secret values and cuts full URLs to their host, but leaves a keyless path written without a scheme alone. An example is fluid_buybacks:api.fluid.io/v2/..., which redact would have changed on 442 stored rows.

## The one-time rewrite and the check

- redact_store.py rewrites the stored text with the same helpers. It runs as a dry run unless --write is given. It takes the store lock, exports the rows it changes first, and prints counts only.
- On a copy of your upload it would change 8,162 rows: 5,715 run_log messages, 2,392 gap reasons, 44 gap suggestions, 9 fetch_status errors, 1 review basis and 1 review source. No metrics source changes.
- key_check.py reads .env and searches both workbooks, every file under logs/ and every text column of metrics.db for each secret value. It prints counts per file and per variable name only.

## Laptop lines (PowerShell; run from the repo folder after pulling)

```
Get-Content logs\store.lock -ErrorAction SilentlyContinue
python redact_store.py --wait 60
python redact_store.py --write --wait 60
python token_metrics.py --no-fetch --wait 60
python key_check.py
```

- Line 1 shows who holds the store, if anyone. Each script stops with STORE LOCKED by itself if the store is held.
- Line 2 is the dry run. Line 3 writes, after exporting the old text to logs/redact_store_<stamp>_export.csv.
- Line 4 rebuilds both workbooks from the cleaned store. Line 5 should end "KEY CHECK: CLEAN", apart from one line counting the export file.
- Delete the export file once the check is clean. It holds the old text, keys included.
