# Live dashboard plan: Home, Leaderboards and Project as a web page

R46 lane 5, 2026-12-12. Plan only. No code changed and no build was run.

## Decisions for Jake

Each decision has its options and one recommendation. The plan below assumes the recommended answers.

### 1. Which approach

- Option A. The daily build also writes a snapshot file and a static page. The laptop pushes them to a private host.
- Option B. A small server holds a copy of the store and builds the page itself.
- Option C. The reader workbook is published as it is through a spreadsheet viewer.

Recommendation: Option A. It shows the reader's own numbers. It costs about $0 a month. No key and no store leaves
the laptop. The full reasons are in "Recommendation" near the end.

### 2. Hosted, or a file only

- A file only. The build writes one `dashboard.html` beside the two workbooks. It is shared the way the reader is today.
- Hosted. The same file sits on a private web address behind a sign-in.

Recommendation: start with the file only. Host it after you and Charlie have used the file for a week.
The file is stage 1 of the hosted version, so no work is thrown away.

### 3. The host and the sign-in

- Cloudflare Pages for the page, with Cloudflare Access in front of it. Sign-in is a one-time code sent to an email.
- Cloudflare Pages with Access, signing in through the firm's Google or Microsoft accounts.
- Azure Static Web Apps on its Free plan, signing in with Microsoft accounts.

Recommendation: Cloudflare Pages with Access and the one-time code. It needs no other account system.
Open the Cloudflare account in the firm's name and turn on two-step login for it.
If the firm already runs on Microsoft 365, Azure is an equal choice.

### 4. Who can see it

- A named list of email addresses. You and Charlie first.
- Everyone with the firm's email domain.

Recommendation: a named list. The list lives in the host's settings and never in this repo.

### 5. Prices during the day

- No. The page shows the same as-of day as the reader, once a day.
- Later, a separate strip of live prices that is labelled as not audited.

Recommendation: no. A live price would change market cap, FDV and every yield on the page.
The page would then disagree with the reader and with the frozen compare.

### 6. How much of the reader goes on the web

- The three pages only: Home, Leaderboards and Project. The workbook stays the full file.
- Every reader tab.

Recommendation: the three pages only. The other eleven tabs are wide tables that suit a spreadsheet.
A link on the web page that pointed at Compare or All projects names the reader tab instead.

## The short version

- "Live" here means the page refreshes itself every day and there is no file to open.
- The store holds one row a day. No option can be fresher than that without a new fetch.
- The reader stays the one source of numbers. The web page is a second view of the finished reader file.
- A new export step copies what the three pages show into one snapshot file. It computes nothing.
- A check compares the snapshot with the reader file. The page is published only when the check passes.
- `export_snapshot.py` already works this way for its daily CSV. Its rule is "the snapshot is the workbook, flattened".
  The new file is separate and is called `dashboard.json`.
- The page refreshes once a day, after the daily run. You can also refresh it by hand in about 8 minutes.
- Only the snapshot and the page leave the laptop. Together they are about 1 MB.
- The keys, the logins, the store, the fetch, the build and both workbooks stay on the laptop.
- The hosted version costs about $0 a month for fewer than 50 viewers. The figures to check are listed at the end.

## How the three pages get their numbers today

This is what the code does now. The plan depends on it.

- `reader.build_reader` writes the reader from the finished audit workbook. `reader_layout.apply_layout` then adds
  the three pages through `reader_home.add_front` and `reader_project.add_project`.
- Home and Leaderboards share one model, `reader_home.Model`. It reads the finished reader tabs, the audit cells
  behind them and the stored daily series.
- A number that a reader table already shows is a formula on that table cell.
- A number worked out on the page is a formula on the hidden sheet `_home`. That sheet has one row a project.
  Annualised revenue, FDV ÷ revenue and the five card totals are made there.
- A 30-day or 90-day change is worked out at build time from the stored daily series. It is written as a value.
  Every page uses the same rule, `reader.fixed_change`.
- The Project page reads the hidden sheet `_project`. Rows 5 to 24 hold one row a project with every field as a stored
  value. The dropdown picks a row through INDEX and MATCH. The chart series sit below from row 30.
- The Data label comes from `reader_labels.data_label`. The plain words for codes come from `reader_words`.
- After the save, `workbook_values.store_values` writes every formula's value into the file.
  So the finished file holds a value for every cell the pages show.
- The frozen compare, `project_freeze.py`, covers the audit cells and the reader's table tabs.
  The three front pages read those cells. `recalc_check` proves their formulas against LibreOffice.

Sizes and times, measured on the live store copy on 2026-12-11:

- The store is 207 MB.
- A full build of both workbooks took 415 seconds and about 3 GB of memory.
- The reader file is 3.1 MB. The audit file is 26.6 MB.
- The three pages and their two helper sheets hold about 53,000 values and 884 hover notes.
- Written as JSON that is about 0.95 MB, or 0.21 MB compressed.

The daily run is `windows/daily_run.ps1`, started by Task Scheduler at 06:30. Its budget is 5 hours 30 minutes.
The fetch is the long part. I have no log of a real run here, so I give no measured time for it. Lane 3 measures it.

## What each page needs

The snapshot holds these fields and nothing else. Every number comes with five things.
They are the raw value, the text the reader shows, the tint, the hover note and the reason when there is no number.

### Home

- Title bar: the as-of day, the number of projects, the Data label counts.
- Five number cards. Each has a title, the level, the 30-day change and the 90-day change.
  Each also has the count of projects behind the level, the count behind each change and its hover notes.
  The share card adds the median project. The fifth card lists the names and has no change.
- Four small charts on the cards. Each is 52 weekly points from `_home`: revenue, holder revenue, share and new supply.
- The featured chart: holder value yield and dilution as a share of market cap, one pair of bars a project.
  It also needs the sort order and the line that names the projects left out.
- "What changed": up to 8 lines. Each has the project, the sentence and the direction.
- Eight leaderboard cards. Each has a title, a definition, the top five rows and the count with a number.
  Two cards add the bottom three. A row has the project, the value, the bar length and the tint.
- Insights: the cards from `highlights.build_cards`. Each has a headline, its chips, a Reading and a Caveat.
- Data health: one row for each project that is not Good. It has the Data label, what it waits on and the date.
- The tint legend and the footer lines.

### Leaderboards

- Eight boards of 20 rows. A row has the rank, the project, the value, the bar, the change and the Data label.
  A row without a number has a dash and the reason.
- Two league tables. Fairness has net holder yield, payout ratio, total dilution and Data.
  Value has FDV ÷ revenue, free-float market cap ÷ holder revenue, holder value yield and Data.
- The two league cards that moved from Home.
- By category: 20 rows in four groups. A row has the category rank, the key number, the three yields, Data,
  the price date and the "In one line" sentence.
- 777 hover notes. They are the largest part of the page's text.

### Project

One record for each of the 20 projects. The field list is `reader_project.FIELD_ORDER`.

- Header: name, token, category, the Data label with its detail line, and Updated.
- The brief: how the token gets paid, the status line and the three "what we look for" questions.
- Ten cards: Price, FDV, Market cap, Free-float market cap, Revenue, Holder revenue, Holder value yield, Dilution,
  Net holder yield and Payout ratio. Each has the level as text, the raw number, the two changes, a note and a tint.
- The category key for the last four quarters, with its name.
- Eight mechanism facts, from Buyback status to team tokens still to release.
- Up to seven "Waiting on" lines.
- Up to six project notes.
- Three charts. Price is up to 366 daily points. Revenue is up to 53 weekly bars, or monthly bars for a monthly series.
  Supply is circulating supply and free float, up to 366 points each.
- The chart titles, the "too few points" lines and the chart caption.

## The options

### Option A: a static snapshot and a static page

How it works.

1. The daily run builds both workbooks as it does now.
2. A new script, `dashboard_export.py`, opens the finished reader file. It copies what the three pages show into
   `dashboard.json`. It does no arithmetic.
3. A new script, `dashboard_check.py`, compares every snapshot value with the reader file. It also runs `key_check`
   over the snapshot. Any difference stops the publish.
4. The page is one HTML file with its script and styles inside it. It reads the snapshot and draws the three views.
5. The laptop uploads the page and the snapshot to the host. The host only serves files.

What refreshes when.

- Daily, after the run. The publish is a new closing step in `daily_run.ps1` with its own time limit.
- On demand. You run a build from the store without a fetch, then the publish. That is about 7 minutes for the
  build. The export and upload should take seconds, which has to be measured.
- Not during the day. The store holds one row a day, so there is nothing newer to show.

Where it runs. The build, the export and the check run on the laptop. The host is a static file host.

Who can see it. The people on the sign-in list. The sign-in covers the page and the snapshot file alike.

What it costs a month. About $0, on these assumptions.

- Fewer than 50 viewers. Cloudflare's free Zero Trust plan covers up to 50 users.
- One or two uploads a day. Cloudflare Pages allows 500 a month on its Free plan.
- Requests for static files are free and unlimited on Cloudflare Pages.
- The page uses the free `pages.dev` address. A custom address needs a domain that is managed on Cloudflare.

What could break.

- The laptop is off or the run fails. The page keeps yesterday's snapshot. It shows the as-of day and the build time
  at the top. It marks the date when the build is more than two days old.
- A change to a reader page breaks the export. The check fails and nothing is published. The daily summary says so.
- The upload token expires or the host is down. The file on the laptop is still written, so stage 1 still works.
- The sign-in is set up wrongly and the address is open. A test from a signed-out browser catches it at set-up.
  Cloudflare's own notes say the `pages.dev` address and its preview addresses need two separate policies.
- Cloudflare's upload tool needs Node.js on the laptop. That is one more thing to install and keep working.

How the numbers stay identical. The snapshot is a copy of the reader file's stored cells, and the page shows the
snapshot's own text. "One source of truth" below gives the full chain.

### Option B: a small server with a copy of the store

How it would work. The laptop uploads the store after each run. A server reads it and serves the page.

The problem is where the numbers come from. The pages do not read the store directly.
They read the audit workbook. `build_workbook.py` builds that from the store in about 7 minutes with 3 GB of memory.
So the server has two ways to get the numbers.

- It ports the page logic to read the store itself. `build_workbook.py` alone is about 20,000 lines.
  A port is a second implementation of its rules. The frozen compare does not cover it. The brief rules this out.
- It runs the same Python build on a schedule and serves the result. Then it is Option A with the build moved.
  It needs a machine with at least 4 GB of memory, and the whole store has to leave the laptop every day.

What refreshes when. Daily, after the store arrives. On demand without the laptop, which is the one real gain.
Not during the day, for the same reason as Option A.

Where it runs. A small cloud machine, plus a daily upload of about 200 MB from the laptop.

Who can see it. The same sign-in can sit in front of it.

What it costs a month. Roughly $25 to $90 for a machine that can run the build, on the two providers I read.

- Render lists a 2 CPU, 4 GB web service at $85 a month. Its 2 GB service is $25, which is less memory than the
  build uses.
- Fly.io lists a 4 GB performance machine at $66 a month. Its small 1 GB machine is $6.70.
- A machine that only serves files costs $2 to $7 a month on those lists. Disk is $0.15 to $0.25 a GB a month.
- A plain virtual server with 4 GB may be cheaper. I did not read a price for one.

What could break.

- The store is copied while the run writes to it. The upload must take the store lock and copy a consistent file.
- The server's Python packages drift from the laptop's. Two builds of one store then differ, and the compare is void.
- The server needs patching, backups and a watch on its disk.
- The store holds run logs and the review queue. It carries no keys since the redaction on 2026-12-11.
  It is still far more than the page needs.

How the numbers stay identical. Only by running the same build code at the same commit with the same packages.
That is a promise to keep by hand. Option A keeps it by construction.

### Option C: publish the reader through a spreadsheet viewer

How it would work. The daily run saves the reader into a synced folder. Viewers open it in the browser.

What refreshes when. Daily, when the file syncs. On demand by building again. Not during the day.

Where it runs. Nothing new runs. The viewer is Excel for the web or Google Sheets.

Who can see it. The people the file is shared with, through their Microsoft or Google accounts.

What it costs a month. $0 if the firm already has the accounts.
Microsoft 365 Business Basic has a list price of about $7 a user a month, so four viewers would be about $28.

What could break. None of this has been tested with the real file.

- The renders in `docs/r45_renders/` come from LibreOffice. Excel for the web and Google Sheets draw charts and
  fonts their own way. Microsoft says charts show "similar to" desktop Excel.
- The Project dropdown is a data-validation cell. I expect a viewer without edit rights cannot change it.
  With edit rights, one person's choice changes the page for everyone and is saved into the file.
- Google Sheets converts the file. The dark page, the charts and the block-character bars may not survive.
- A viewer gets all fourteen tabs and can usually download the file.
- It is poor on a phone.

How the numbers stay identical. It is the reader, so they are identical. That is its one clear strength.
It is not a web page, and it is not live in any new sense.

### Side by side

| | A: snapshot and static page | B: server with the store | C: spreadsheet viewer |
|---|---|---|---|
| Refresh | Daily after the run, or by hand | Daily, or on demand without the laptop | Daily when the file syncs |
| Prices during the day | No | No | No |
| Runs on | Laptop builds, static host serves | Cloud machine builds and serves | Nothing new |
| Leaves the laptop | About 1 MB of page data | The whole store, 207 MB | The reader file, 3 MB |
| Cost a month | About $0 | About $25 to $90 | $0, or about $7 a user |
| Same numbers as the reader | By construction, with a check | Only if the server's build matches | Yes, it is the reader |
| Main risk | Stale page when the laptop is off | Two builds that drift apart | Looks wrong, shared dropdown |
| Work to build | About 6 to 9 days | About 10 to 15 days, then upkeep | Half a day to test |

The work figures are rough. Option B's is the least certain, because nobody has sized the store upload.

## One source of truth

Option A keeps one chain from the store to the screen. Each link already has a check, or gets one.

1. Store to audit workbook. This is the build. The frozen compare covers it.
2. Audit workbook to the reader's table tabs. The frozen compare covers this too.
3. Table tabs to Home, Leaderboards and Project. These are formulas and build-time values. `recalc_check` covers them.
4. Reader file to snapshot. The export copies stored cells. `dashboard_check.py` compares every one.
5. Snapshot to screen. The page shows the snapshot's text. A browser test reads the page back and compares.

Three rules keep the last two links honest.

- The export does no arithmetic. It reads a value, its number format, its fill and its note.
- The page does no arithmetic on a shown number. It makes no total, ratio, change, rank or rounding.
  The display text is made at build time by the reader's own formatters in `reader_theme`.
- The snapshot names its build. It carries the as-of day, the build time, the commit and a hash of the reader file.
  The page shows the as-of day and the build time. Anyone can match a page to the file it came from.

The page writers know which cell holds which number. They should record that as they write.
The export then reads cells by that record and never by a fixed address. A moved column cannot make it read the
wrong cell.

## How the reader's features carry over

Hover notes. Each note travels as the note text of its value. The page shows it on hover, or on a tap on a phone.
The text is not rewritten. A note that ends "Full working: audit file" still points at the audit file on the laptop.

Data labels. The label, its detail line, its tag and its hover note are fields.
The page colours them as the reader does.
Updated travels the same way, with its own note.

"Waiting on data" codes. A value with no number has no raw value in the snapshot. It has the code's plain words, the
date when the audit gives one and the reason. The page shows the grey dash or the words. It never shows 0.

30-day and 90-day changes. They are values in the reader today, so they are copied as they are.
Each carries its unit, which is percent or percentage points. A change that cannot be worked out is a dash with
its reason. The green and red follow the sign, as in the reader.

Tints. The snapshot carries the tint as one of four words: verified, caveat, not usable or none.
The page uses the colours in `reader_theme`.

Bars. The reader writes a bar as block characters at build time. The snapshot carries the bar's length.

Charts. The snapshot carries the same points the workbook charts read from `_home` and `_project`.
A missing week or day is an empty point, and the page draws nothing there.
A chart with too few points shows the same one-line note the reader shows.
The chart script is inside the page, so nothing loads from another site.
Axis labels are drawn by the page. They are the only numbers the page formats itself.

The Project dropdown. The snapshot holds all 20 project records. The page has a list of the 20 names.
Picking one swaps the record on screen. The choice is in the page address, so a link can open one project.
Each viewer has their own choice. Project names on Home and Leaderboards open that project.

One thing gets better. In the workbook a hover note cannot follow the dropdown, so the Project cards have none.
The build already holds each card's reason in `reader_project.LAST["level_only"]`.
On the web each card can show its own reason. That is a follow-on, not part of the first version.

Links. "View all" on a Home card opens that board on Leaderboards. A link to Compare, All projects or Start here
becomes plain text that names the reader tab.

## What moves off the laptop and what stays

Stays on the laptop.

- Every key and login: CoinGecko, Alchemy, Etherscan and the BigQuery service account.
- The store, `metrics.db`.
- The fetch and the whole daily run.
- The build, both workbooks and the logs.

Leaves the laptop.

- `dashboard.json`: what the three pages show.
- The page file.

New on the laptop.

- One upload token for the host, held in `.env`. It can replace the page. It cannot read the store or any key.
  Its name ends in `_TOKEN`, so `key_check` already searches for it in every output.
- Node.js, for the host's upload tool.

Moving the fetch to a cloud machine is a separate project. It would put four sets of credentials on a server.
Nothing in this plan needs it.

## Security and privacy

- No key is in the page or the snapshot. The export reads only the reader file, which already passes `key_check`.
  The publish step runs `key_check` over the snapshot folder and stops on a hit.
- Host names only. The reader's notes already follow that rule. The export adds no source text of its own.
- Private access. The sign-in sits in front of every file. The page asks search engines not to index it.
- No third parties. The page loads no script, font or image from another site. It has no analytics.
- The viewer list is not in the repo. It lives in the host's settings.
- The snapshot is never committed. It is built from your live store, so it stays out of the repo like the workbooks.
- A short sign-in session. A day to a week is a sensible range.
- A leaked upload token can deface the page. It should be scoped to the one site and rotated like the other keys.

A leaked snapshot would reveal three things. They are the 20 projects the firm tracks, its measured figures for
them and the briefs in `config.PROJECT_BRIEF`. The figures come from public sources. The briefs are the firm's own
view. If that is too much for an outside host, stop at stage 1.

## The staged path

Stage 1: a file. Small and safe.

- The build writes `dashboard.json` and one `dashboard.html` beside the workbooks.
- The check compares the snapshot with the reader file.
- Nothing is uploaded. There is no account, no token and no cost.
- You and Charlie open the file from disk and compare it with the reader for a week.

Stage 2: hosted and private.

- A Cloudflare account in the firm's name, a Pages project and an Access policy with the named list.
- A publish step at the end of `daily_run.ps1`. It runs only after the check passes.
- A signed-out test of every address.
- Each day's snapshot is also kept on the laptop. At 0.2 MB compressed that is under 100 MB a year.

Stage 3: what could follow. Each is optional and separate.

- A date picker that shows an earlier day's snapshot as it was built.
- A hover reason on each Project card.
- A line in the daily summary that says whether the page was published.
- More reader tabs as web views, if the three pages prove useful.
- A labelled live-price strip. It needs its own decision, because it puts one key or one public feed off the laptop.
- Moving the build or the fetch to a cloud machine. This is Option B and carries its costs.

## Recommendation

Build Option A in the three stages above.

- It cannot disagree with the reader. It copies the finished file and a check gates every publish.
- It moves the least. About 1 MB of display data leaves the laptop, and no credential does.
- It costs about $0 a month at this size.
- It has nothing to patch. A static host has no server of ours to keep safe.
- It fails safe. A missed run leaves yesterday's page with its date on it.
- It keeps every door open. Option B's server could later serve the same snapshot and page.

Option C is worth half a day as a test, because it costs nothing to try. I would not rely on it.
Option B is not worth its cost until the fetch itself has a reason to leave the laptop.

### The first three steps

| Step | What | Rough effort |
|---|---|---|
| 1 | `dashboard_export.py`, the cell record written by the three page modules, `dashboard_check.py` and tests. No change to any workbook cell, which the frozen compare must show. | 2 to 3 days |
| 2 | `dashboard.html`: the three views, the charts, hover notes and the project list. A browser test that reads the page back. Renders set beside `docs/r45_renders/`. | 3 to 5 days |
| 3 | The host: account, Pages project, sign-in list, upload token, the publish step in `daily_run.ps1` and the signed-out test. | 1 day, plus about an hour of your time |

The effort is for whoever builds it, working the way the R45 reader lanes did. It is a rough range, not a quote.
Step 3 needs you for the account, the sign-in list and one laptop block.

## Prices, and where to check them

I read these on 2026-12-12. Check each on the provider's own pricing page before a decision.

| Figure | What I read | Where to check |
|---|---|---|
| Cloudflare Pages, Free plan | 500 builds a month, 20,000 files a site, 25 MiB a file | Cloudflare Pages docs, "Limits" |
| Cloudflare Pages, static requests | "free and unlimited" on free and paid plans | Cloudflare Pages docs, "Functions pricing" |
| Cloudflare Zero Trust, Free plan | Up to 50 users at $0. Pay-as-you-go is $7 a user a month. | Cloudflare's Zero Trust plans page |
| Azure Static Web Apps, Free plan | $0, 100 GB of bandwidth, 250 MB an app | Azure Static Web Apps pricing page |
| Render web services | $7 for 512 MB, $25 for 2 GB, $85 for 4 GB. Disk $0.25 a GB. | render.com/pricing |
| Fly.io machines | $2.19 for 256 MB, $6.70 for 1 GB, $66 for a 4 GB performance machine. Volumes $0.15 a GB. | Fly.io pricing docs |
| Microsoft 365 Business Basic | About $7 a user a month on an annual plan | Microsoft 365 business plans page |

Three of these need extra care.

- The Zero Trust figures came from a search summary of Cloudflare's pages. The plans page itself did not show them to
  me. Confirm the 50-user limit and that the one-time code is on the Free plan.
- The Azure page did not show the Standard plan's price. Only the Free plan is quoted here.
- The Microsoft 365 price came from a search summary. It rose in July 2026 and sources differ by 50 cents.

GitHub Pages is ruled out. GitHub's docs say a private Pages site needs GitHub Enterprise Cloud.

## What this plan did not test

- No snapshot was written and no page was drawn.
- The reader was not opened in Excel for the web or in Google Sheets.
- No account was opened with any host.
- The time for the export and the upload is an estimate.
- The daily run's real length on the laptop is not known here.
