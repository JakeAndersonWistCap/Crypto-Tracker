# R45c: the BigQuery check misread a scope error as an expired login (Jake 2026-12-10)

## What was wrong

Jake's NEAR BigQuery login was fine.
The tracker asked Google for a token with a scope the login was never granted.
`gcloud auth application-default login` grants the cloud-platform scope.
The code asked for the narrower bigquery scope in adc_check.py and fetch/near_bigquery.py.
bigquery_backfill.py asked for the cloud-billing.readonly scope on its REST billing read.
Google refused those token refreshes with invalid_scope.
is_reauth() counted every RefreshError as an expired login.
So adc_check.py exited 2, "the login expired", and the daily run skipped NEAR's BigQuery reads.

## The fix

All three places now ask for cloud-platform, through one constant, fetch.near_bigquery.ADC_SCOPES.
The places are adc_check.py, fetch/near_bigquery.py and bigquery_backfill.py.
cloud-platform is the scope a user login is granted.
Google documents it as accepted by BigQuery and by the Cloud Billing API's getBillingInfo.
The billing read with google-cloud-billing installed never set a scope, so it was not affected.
Only its REST fallback changed.

is_reauth() now counts only these as an expired login.

- "Reauthentication is needed".
- invalid_rapt.
- google-auth's ReauthFailError, "Reauthentication challenge could not be answered". This is the same expired login when prompts are off, which is how adc_check.py and a scheduled run meet it.
- An invalid_grant that says the token expired or was revoked.

Any other RefreshError is a new failure, refresh_refused().
adc_check.py reports it as exit 10 with Google's own message.
Its fix line says not to log in again.
The NEAR BigQuery reads already logged a non-login error with its real message, and now do so for invalid_scope too.

windows/daily_run.ps1 now opens the login only for exit 2, 3, 9 or 124.
Those are an expired login, no credentials, or a check that hung on a prompt.
For any other exit code it skips the reads and says the failure is not a login problem.

One test pin stated the old rule, that any invalid_grant is an expired login.
It is repinned in tests/test_adapters.py with the old assert in a comment.

## How long the reads were skipped

The fixtures cannot answer this.
They end on 2026-10-13, and every failure in them reads "Reauthentication is needed", which is a real expired login.
On the fixtures NEAR's BigQuery series last hold 2026-10-12.
Lane A-FIX found Jake's live gross_burn_tokens_bigquery last holds 2026-12-01, with the last good read on 12-02.
So the scope failure most likely began on 2026-12-02 or 2026-12-03.
The block below reads the answer from Jake's store.

The old adc_check.py did not print Google's message, so the run logs cannot tell a scope error from a real expiry.
The block prints every failed check since 2026-11-01 with its exit code.
The first day of the unbroken run of failures that ends today is the onset.
Each NEAR series whose last stored day is just before that day stopped because of it.

## Laptop block 1: when the reads stopped (read-only, writes nothing)

```powershell
& {
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

# R1. every BigQuery check line in the daily-run logs since 2026-11-01
"R1. BigQuery check results by day (daily-run logs):"
Get-ChildItem logs\run_*.log | Where-Object { $_.Name -ge "run_2026-11-01.log" } | Sort-Object Name | ForEach-Object {
    $day = $_.BaseName.Substring(4)
    $hits = Select-String -Path $_.FullName -Pattern "BIGQUERY CHECK:" | ForEach-Object { $_.Line }
    if ($hits) { foreach ($h in $hits) { "  $day  " + $h.Substring($h.IndexOf("BIGQUERY CHECK:")) } } else { "  $day  (no BigQuery check line)" }
}

@'
import json, sqlite3
from pathlib import Path

# R2. the BigQuery state file
p = Path(".cache/logscan/near-bq.json")
st = json.loads(p.read_text()) if p.exists() else {}
print("R2. state file:", p, "exists" if p.exists() else "MISSING")
print("    login_needed_on:", st.get("login_needed_on"), "| login_ok_on:", st.get("login_ok_on"))
print("    reauth days:", (st.get("reauth") or {}).get("dates"))

c = sqlite3.connect("file:metrics.db?mode=ro", uri=True)
# R3. NEAR BigQuery outcomes per run day since 2026-11-01
print("R3. near_bigquery run_log since 2026-11-01 (day: status counts, first message of a failure or skip):")
rows = c.execute("""SELECT substr(ts,1,10) d, status, message FROM run_log WHERE source='near_bigquery'
                    AND ts >= '2026-11-01' ORDER BY ts""").fetchall()
days = {}
for d, s, m in rows:
    e = days.setdefault(d, {"n": {}, "msg": None})
    e["n"][s] = e["n"].get(s, 0) + 1
    if s != "ok" and e["msg"] is None:
        e["msg"] = (m or "")[:110]
for d in sorted(days):
    print("   ", d, days[d]["n"], "|", days[d]["msg"] or "")
# R4. the last stored day of every NEAR BigQuery series
print("R4. NEAR BigQuery series, last stored day:")
for m, last in c.execute("""SELECT metric, max(substr(date,1,10)) FROM metrics WHERE project='Near'
                            AND (source LIKE '%bigquery%' OR metric LIKE '%bigquery%') GROUP BY metric ORDER BY 2, 1"""):
    print("   ", last, m)
'@ | python -
}
```

What to read.

- R1 lists each day's check line. The onset is the first failed day in the unbroken run of failures that ends today.
- R2 gives the state file's dates. login_needed_on is the latest day a read needed a login, not the first.
- R3 shows the near_bigquery reads per day. A day with only "skipped" rows is a day the run skipped them.
- R4 names the series. Those whose last day is the day before the onset stopped because of this bug.

## Laptop block 2: the check after the fix (run after pulling)

It runs adc_check.py once and prints its exit code.
It then makes the read-only Cloud Billing read that bigquery_backfill.py uses, which bills nothing.

```powershell
& {
# S0. READ-ONLY: no run holds the store
if (Test-Path logs\store.lock) { "LOCK HELD - stop here:"; Get-Content logs\store.lock; return } else { "store free (no logs\store.lock)" }

# C1. the BigQuery check: one real one-row query, billed bytes capped at 100 MB (it bills the 10 MB minimum)
python adc_check.py
"adc_check.py exit code: $LASTEXITCODE  (0 = good, 2 = login expired, 10 = token refused, not a login problem)"

# C2. the backfill's billing read, read-only (projects.getBillingInfo)
@'
import bigquery_backfill as b
ok, how = b.billing_check("near-data-510309")
print("C2. billing read:", "billingEnabled =" , ok, "|", how)
'@ | python -
}
```

What to expect: exit code 0, and C2 printing billingEnabled True or False with no error.
If C2 prints "the Cloud Billing API answered HTTP 403" or a RefreshError, the billing read does not work without its narrow scope; send it back.
