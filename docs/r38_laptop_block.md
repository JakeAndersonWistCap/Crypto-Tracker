# R38 / R38b laptop block

Run this in PowerShell 5.1 from the repo root. The quick steps come first and the long ones last. Paste the whole output back.

Things this block does not do:
- It does **not** run the `eth_p2p_validation` seed. That seed is redundant: all 186 of 186 days are held, there are no pieces to fetch, and it would read 0 GB (docs/r37_ethereum_seam.md, R38).
- It does not repeat the NEAR February restate, which has already landed.
- It never calls the World Mobile stats API (`WM_STATS_API_ALLOWED` stays off).
- `done_check.py` has no flag for "all projects". It judges whichever projects are in the workbook, so step 13 builds the workbook with `--all` before done_check runs.

```powershell
git checkout claude/post-freeze
git pull origin claude/post-freeze
python r38_review_rows.py
python solana_bq_freshness.py --used-gb 119.4
python wm_bnb_usdt_trace.py
python -m fetch.wm_chain --history 2026-09-08 --history-eth 2026-09-30
python trac_base_pca_trace.py
python near_p2p_history.py plan --fit
python dump_fixture.py --project "World Mobile"
python exempt_dump.py --project "World Mobile"
git add fixtures/real_world_mobile.json
git commit -m "R38b: World Mobile dump (as-of exempt, vintage run id)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01QjjkAGRRivLFCp5XzjAxYs"
git push origin claude/post-freeze
python near_p2p_history.py dry-run
python near_p2p_history.py run
python token_metrics.py --no-fetch --all
New-Item -ItemType Directory -Force logs | Out-Null
python done_check.py --verbose > logs\done.txt
type logs\done.txt
```

## What each line should print

1. **`git pull`**: a fast-forward to the merge of the OriginTrail R38 branch or a later commit.
2. **`r38_review_rows.py`** (read-only): for each of the nine expired review answers, the stored rows the proposed renewal rests on (docs/r38_review_renewals.md).
   - The Aethir circulating row must still read **20,128,764,593**. If it does not, that renewal does not hold.
   - Nothing is renewed by this step. The renewals wait for your approval.
3. **`solana_bq_freshness.py --used-gb 119.4`**:
   - First, the eight tables with their modified time.
   - Then `freshness dry run: N MB`, which must be under the 150 MB cap. If it is not, the line reads `NOT run` and the step stops there.
   - Then either `CURRENT` or `STALE`.
   - Only if the result is `CURRENT`: two `DRY RUN` lines (Token Transfers and Instructions, yesterday), then `P2P method, one day: X GB ... FITS / DOES NOT FIT this month`.
   - Dry runs bill nothing. The freshness query bills at most 150 MB.
4. **`wm_bnb_usdt_trace.py`**: the BNB USDT funders of the World Mobile reward Safe, read through Alchemy.
   - If BNB is not enabled on your Alchemy app, it prints one plain `UNTRACED: ... BNB not enabled` line and stops. In that case, turn BNB on in the Alchemy dashboard (it is free) and run it again.
5. **`fetch.wm_chain --history ...`**: per chain, the stocks and the daily flows from 2026-09-08 (Ethereum burns from 09-30).
   - Base and BNB should no longer fail with 429 or 525, because they now go through `alchemy_getAssetTransfers`.
   - A chain without a key prints `NOT READ`, never 0.
   - URLs are shown masked after `/v2/`.
6. **`trac_base_pca_trace.py`**: for the four Base PCAs, the minter, funders, `SOURCE ... -> class` lines and a `SUGGESTION #n` line each, then the totals compared against the wired config.
   - The totals should match the keyless run here: **#1 (ii) 261,081.16 / (iii) 738,918.90; #2 105.87 / 999,894.14; #3 781,950.84 / 218,050.06; #4 (ii) 1,000,000.00**.
   - This is the first test of the Alchemy path, because the demo key returned 429 from the cloud. If it fails, run `python trac_base_pca_trace.py --keyless`.
7. **`near_p2p_history.py plan --fit`**: the backfill plan to 2024-12-10 with `chunks: "fit"`.
   - December has room for about 515 GB, which is 2 chunks.
   - The rest of the backfill runs in 3, 3 and 4 chunks over the following months, about 2,895 GB in all at 7.54 GB a day.
   - It reads nothing.
8. **`dump_fixture.py` and `exempt_dump.py` for World Mobile**: `dumps/real_world_mobile.json -> fixtures/real_world_mobile.json: asof ... marked asof_exempt; N run id(s) -> 20261013T211210Z-072f49`.
   - If it prints `REFUSED`, the fixture is left unchanged. Do not commit in that case; paste the output instead.
9. **`git add` / `commit` / `push`**: one file changed.
10. **`near_p2p_history.py dry-run`**: the GB that this month's chunks would bill. It must be at or under `max_gb` (about 240). It runs nothing.
11. **`near_p2p_history.py run`** (LONG, and only with your approval for this month):
    - It reads this month's chunks and stores the NEAR P2P days.
    - It ends with the days stored and the GB billed.
    - If it is refused for lack of approval, it bills nothing.
12. **`token_metrics.py --no-fetch --all`** (LONG): builds the workbook for every project from the store. It ends with the workbook path.
13. **`done_check.py`**: READY or NOT READY per project, then the blockers, then the stale-source warnings.
    - World Mobile should now show BLOCKED cells with the clear-by dates **2026-12-08** (laptop reads) and **2027-01-31** (feed), instead of the 41 blockers from before.
    - The 50 stale warnings are expected until the items in docs/r38_stale_sources.md are dealt with.

Kill any process by its PID only.
