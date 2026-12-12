# Weekend round, 2026-12-12 and 12-13 (R46)

This is the one running doc for the round. It is updated after each lane lands.

## Decisions for Jake

Each lane adds its own here, with options and a recommendation.

### From lane 5, the dashboard plan (none is urgent; the plan is `docs/dashboard_plan.md`)

1. **Approach.** A: the daily build also writes a snapshot and one self-contained page. B: a server with a copy of the store. C: the reader through a spreadsheet viewer. Recommended: A.
2. **Hosted, or a file only.** Recommended: a file first, shared like the reader today. Host it after a week of use.
3. **Host and sign-in.** Recommended: Cloudflare Pages with Access and a one-time code by email, on an account in the firm's name. Azure Static Web Apps is an equal choice if the firm is on Microsoft 365.
4. **Who can see it.** Recommended: a named list of emails, held in the host's settings and never in the repo.
5. **Prices during the day.** Recommended: no. A live price would move market cap, FDV and every yield away from the reader and the frozen compare.
6. **Pages on the web.** Recommended: Home, Leaderboards and Project only. The workbook stays the full file.

## The ten numbers trusted least

Filled by lane 1.

## What changed on your live headline cells

Nothing is merged yet. "Before" for the round is the code at fec5861 built on your 2026-12-11 store.

## Status of each lane

| Lane | Status |
|---|---|
| The supply rule | running |
| Lane 1, accuracy audit | the tools and outside reads are being built now; the final run follows the supply rule |
| Lane 2, the Charlie version | waits for lane 1 |
| Lane 3, speed | waits for the supply rule |
| Lane 4, testing and hardening | waits for the supply rule |
| Lane 5, live dashboard plan | done: `docs/dashboard_plan.md` |

## Laptop lines for Monday

None yet.

## What each lane did

### Lane 5, the live dashboard plan

- The plan recommends option A in three stages. The daily build also writes `dashboard.json` and one self-contained `dashboard.html`. Later the laptop pushes them to a private static host.
- The export copies stored cells from the finished reader file and does no arithmetic. A check compares every value with the reader file before anything is published. So the page shows the reader's numbers.
- About 1 MB of display data leaves the laptop. The keys, logins, store, fetch and both workbooks stay.
- The cost is about $0 a month for fewer than 50 viewers. Three prices in the plan came from search summaries and need checking on the providers' own pages before a decision. The plan lists them.
- A missed daily run leaves yesterday's page up, with its date on it.
- A server that rebuilds from the store would cost roughly $25 to $90 a month. It would have to run the same Python build, because the pages read the audit workbook, not the store.
- No option gives prices during the day. The store holds one row a day.
- Nothing was built or tested. The plan says so.

Later lanes are added below as they land.
