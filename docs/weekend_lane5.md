# R46 lane 5: the live dashboard plan

2026-12-12. Plan only. The plan is `docs/dashboard_plan.md`.

## Decisions for Jake

The plan gives the options for each. These are the recommendations.

1. Approach: the daily build also writes a snapshot and a static page. No server and no spreadsheet viewer.
2. Hosted or a file only: start with the file only. Host it after a week of use.
3. Host and sign-in: Cloudflare Pages with Cloudflare Access and a one-time code by email.
4. Who can see it: a named list of emails, held in the host's settings.
5. Prices during the day: no.
6. Pages on the web: Home, Leaderboards and Project only. The workbook stays the full file.

## Live effect

None. No code changed, no build ran and no stored value or cell moved.

## What was done

- Read the reader page modules, the daily run script and the R45 reader lane docs.
- Measured the three pages on the live reader build of 2026-12-11. They hold about 53,000 values and 884 hover notes.
  That is about 0.95 MB as JSON.
- Read the public pricing pages of Cloudflare, Azure, Render and Fly.io. No CoinGecko page was read.
- Wrote `docs/dashboard_plan.md`.

## Checks

The compare, the measuring guard and the three float tests were not run. This lane changed two docs and nothing else.
