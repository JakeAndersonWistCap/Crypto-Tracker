#!/usr/bin/env python3
"""
token_metrics.py — orchestrator.

    python token_metrics.py

One command, no arguments. Runs every source tier in order, updates the local store
(metrics.db), loads manual_overrides.csv last, and rebuilds token_metrics.xlsx from scratch.

FOUR FLAGS, ALL NARROWING, NONE CHANGING WHAT A FIGURE MEANS:
    --no-fetch            rebuild the workbook from the store and fetch nothing. Every display
                          fix, every label, every confidence rule is read-time, so this is the
                          loop for working on any of them — and it is the ONLY way to rebuild
                          without spending a day's politeness budget on the free endpoints.
    --project NAME        fetch one project. Repeatable. Names are exact and a wrong one is
                          refused with the list, rather than silently fetching nothing.
    --portfolio           fetch only the projects named in portfolio.txt. This is the DEFAULT
                          when that file exists; --all restores the full 30.
    --all                 every project, whatever portfolio.txt says.

CATCH-UP (P3-4): before today's tiers, every run reads the days missed since each daily on-chain series' last stored
day at each day's first block (fetch.archive.catch_up — the archive backfill's own reads), budgeted (--budget-min,
--catch-up-days) and resumable. `--catch-up` runs only that: no tiers, no clean-up, no workbook build.
P4-Q6: the missed days are EVERY missing day in the cells' longest window (450 days to yesterday), not only those after
the last stored day, newest first; an API series' owed days its own tier can read back are kept by today's tiers.
A4: FIRST the daily API series that are not re-read in full each run (CoinGecko's price / market cap / volume, through
the adapter's own market_chart read), THEN the on-chain days, THEN the series derived from the caught-up days (the
run's own derivations replayed for each day, and the P2P legs valued at the stored same-day price).

A NARROWED RUN STILL BUILDS THE WHOLE WORKBOOK. The store holds every project's history and the
workbook is built from the store, so the projects that were not fetched render from what they
already have and go stale in the ordinary way. Nothing is blanked for having been skipped, and
nothing is reported as fresh that is not.

    free API  ->  contract read  ->  render the public page  ->  paid API

First run  backfills the entire available history from every source, so the 3/6/9-month
           trajectory columns are populated on run one rather than accumulating from install.
Later runs extend the series and re-fetch a trailing 30-day window to catch source revisions.
           Tier 4 (Dune) is skipped for any series the store already has history for.

** THE 30-DAY WINDOW NARROWS THE REQUEST ON EXACTLY ONE SOURCE. ** Checked, 2026-09-22, because
"incremental" reads like a network saving and is mostly not one:
    coingecko   days=30 goes into the request. Real, and it saves the transfer.
    defillama   the full daily history is downloaded and trimmed to 30 days locally —
                /summary/fees/{slug} has no date parameter to pass. Saves storage and
                validation work, and no network time.
    dune        the query executes in full whatever the window says; a Dune query has no
                incremental mode. A metric being fetched for the first time ignores the window
                deliberately, so the backfill is never truncated.
    chain / hypercore / tron / scrape
                accept the window and ignore it, correctly: they read a current value, not a
                series. There is no window to apply to one number.
This is recorded rather than "fixed" — trimming after the fact is right for a source with no
date parameter, the alternative being to store a year of history every day. It matters because
the way to make a run faster is --portfolio or --project, not a shorter window.

A failed source never kills the run: it is logged to the Run Log, the last known value is
carried forward and marked stale, and anything unresolved lands in the Gap Report.

Useful environment flags (all optional, all in .env):
    DUNE_API_KEY                     tier 4 backfill
    COINGECKO_API_KEY                raises the CoinGecko free-tier rate limit
    RPC_ETHEREUM / RPC_BSC / ...     comma-separated override of the public RPC fallback list
    TOKEN_METRICS_ALLOW_UNVERIFIED=1 read contract addresses not yet verified against protocol docs
    TOKEN_METRICS_DUNE_ALWAYS=1      re-pull Dune even where the store already has history
    TOKEN_METRICS_SOURCES=path       use a different sources.yaml
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

import config
import fetch
import store as store_mod
from build_workbook import build_workbook

ROOT = Path(__file__).resolve().parent
OVERRIDES_CSV = ROOT / "manual_overrides.csv"
PORTFOLIO_TXT = ROOT / config.PORTFOLIO_FILE
WORKBOOK = ROOT / "token_metrics.xlsx"               # P1: THE READER (reader.py)
AUDIT_WORKBOOK = ROOT / "token_metrics_audit.xlsx"  # P1: the full workbook — every tab and working column
REFETCH_WINDOW_DAYS = 30
SEED_WINDOW_DAYS = 365     # --seed nearblocks reads a year
RERUN_DIR = ROOT / "logs" / "rerun"   # R44 SP: the scoped rerun's plans (one per troubled run)
PRIME_WAIT_MIN = 45                   # R44 SP: the most this run waits for the primed Credibility build after its own
_START_ENV = dict(os.environ)         # R44 SP: the environment as started (before .env), for the primed build


class _RemovedEdition(argparse.Action):
    """P4-Q8: `--edition` is gone - the one reader, token_metrics.xlsx, carries the Highlights tab and the look. An old
    command line that still passes it stops with this message (argparse's usage line, exit 2), never runs half-read."""

    def __call__(self, parser, namespace, values, option_string=None):
        parser.error("--edition was removed (P4-Q8, one workbook): token_metrics.xlsx now has the Highlights tab first "
                     "and the look, and no second reader file is written. Run the same command without --edition, "
                     "e.g. python token_metrics.py --no-fetch")


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="Fetch supply/demand metrics and rebuild token_metrics.xlsx.",
        epilog="With no flags: fetch every project (or, if portfolio.txt exists, the projects "
               "named in it) and rebuild the workbook.")
    ap.add_argument("--no-fetch", action="store_true",
                    help="rebuild the workbook from the store without fetching anything")
    ap.add_argument("--edition", nargs="*", action=_RemovedEdition, default=argparse.SUPPRESS,   # P4-Q8: removed
                    help=argparse.SUPPRESS)
    ap.add_argument("--project", action="append", default=[], metavar="NAME",
                    help="fetch only this project; repeatable. Exact name, as in config.")
    scope = ap.add_mutually_exclusive_group()
    scope.add_argument("--portfolio", action="store_true",
                       help=f"fetch only the projects named in {config.PORTFOLIO_FILE} "
                            f"(the default when that file exists)")
    scope.add_argument("--all", action="store_true",
                       help="fetch every project, whatever portfolio.txt says")
    ap.add_argument("--seed", choices=["nearblocks", "geodnet", "plume_staking", "hl_candles", "plume_settlement", "mev_relays",
                             "near_bigquery", "chainlink_fees", "pendle_gauges", "aero_epochs",
                             "aero_buyback", "aero_managed_locks", "burn_history", "hyperevm_burn", "katana_claims",
                             "morpho_base_claims", "plume_payouts", "pendle_berachain", "eth_p2p_validation",
                             "uni_retro_burn", "ccip_value", "aero_subsidy", "pyth_stocks", "tokenjar"],
                    help="one-off: run only this source with NO time budget, to finish a first "
                         "read that routine runs (60s) take many runs to complete. Stores what it "
                         "reads; records no gaps and does not rebuild the workbook. plume_settlement: a "
                         "year of Plume P2P transfers from Blockscout (~21,755 pages, ~1.5h). hl_candles: a year "
                         "of daily candles for every Hyperliquid perp market (~1 call each, paced). plume_staking: the live diamond read at the first block of each past day "
                         "(locked_tokens, gross/net APR, commission); stops where rpc.plume.org "
                         "serves no historical state. near_bigquery: NEAR's daily top-up, then P2P month "
                         "chunks from BigQuery until only the reserve for the rest of the month's "
                         "top-ups is left of the 900 GB budget. chainlink_fees: a year of Chainlink's "
                         "fee-line event logs (CCIP 1.2/1.5 and 2.0 OnRamps, VRF v2.5, Automation v2.3) on "
                         "Ethereum, Arbitrum, Polygon, Base and OP; routine runs skip it until it is complete. pendle_gauges: "
                         "Pendle's gauge-payout log scans on mainnet, Arbitrum and Optimism, to the head. aero_epochs: every Q0 "
                         "Aerodrome voter epoch (fees, bribes, totalWeight at each epoch start). aero_buyback: the "
                         "Aerodrome Foundation's buyback window of each UTC day and its locked AERO at each day start, "
                         "from 2026-07-15 (archive; day by day, resumable; the v3 read from the 2026-10-22 migration). "
                         "aero_managed_locks: the filing wallets' managed-veNFT deposits at each past day start "
                         "(archive, keyed BASE_RPC_URL) — Aerodrome's circulating history on the current basis. "
                         "hyperevm_burn: the HyperEVM zero address's HYPE at each past day start (archive) — "
                         "Hyperliquid's burned-supply leg, from the earliest Hyperliquid supply row (or --seed-days back), before run_sql "
                         "CU / CW / CX. katana_claims: Morpho's Katana Distributor claims from block 0 (rpc.katana.network), "
                         "resumable, stored only once the history reconciles to the wei. morpho_base_claims: Morpho's Base "
                         "Distributor claims (merkl_morpho_out_base) with no time budget, through its routed explorers "
                         "(Alchemy's Transfers API on Base), the cache saved as it goes; stored once it reconciles. plume_payouts: Plume's "
                         "staking payouts backlog (RewardDistributed) through rpc.plume.org eth_getLogs, resumable. pendle_berachain: "
                         "Pendle's Berachain gauge scan (gauge_pendle_out_berachain) with its own one-hour budget, the "
                         "Alchemy pages checkpointed as it reads (a stop resumes); routine runs are incremental after. "
                         "eth_p2p_validation: the Ethereum P2P leg's validation window on BigQuery (dry run first, Jake's "
                         "approval in config), then the rebuild-vs-Artemis validation printed. aero_subsidy: "
                         "Aerodrome's subsidy targeting for the last 65 complete epochs (five quarters), no time budget, "
                         "resumable — each epoch's table is kept as it completes. tokenjar (PR1B.9): Uniswap's TokenJar "
                         "inflows on every fee-switch chain back to each chain's switch day, no time budget, resumable "
                         "(.cache/tokenjar/state.json is saved after every chain-day).")
    ap.add_argument("--seed-days", type=int, default=None,
                    help="--seed mev_relays: seed this many days back instead of the configured year "
                         "(e.g. 90 first; a later full seed resumes from the days already held). --seed hyperevm_burn: "
                         "also read this many days back when further than the earliest supply row")
    ap.add_argument("--dates", default=None, metavar="YYYY-MM-DD,…",
                    help="--seed ccip_value: re-read ONLY these UTC days (G9 K2 — the days refused for more than 10%% "
                         "of their token-moving messages unpriced): one walk down to the oldest, nothing else closed, "
                         "their remembered no-price answers asked again")
    ap.add_argument("--plume-native-from", default=None, metavar="YYYY-MM-DD",
                    help="--seed plume_settlement only (SPEC D5-1d): read Plume's native-PLUME leg from this day "
                         "instead of the configured native_from (2026-04-01) — the Points Season 2 days. This "
                         "invocation only; the daily run keeps the configured window")
    ap.add_argument("--plume-native-cap", type=int, default=None, metavar="PAGES",
                    help="--seed plume_settlement only (SPEC D5-1d): the native leg's pages-a-day cap for this "
                         "invocation (configured 400; the farmed days need ~600-850). A day refused below it is retried")
    # P3-4 CATCH-UP: the days missed since each daily on-chain series' last stored day, read at each day's first block
    # (fetch.archive.catch_up) inside this run's lock, BEFORE today's tiers. The definitions are the archive's own.
    ap.add_argument("--catch-up", action="store_true",
                    help="run ONLY the catch-up: every daily series is scanned for missing days ANYWHERE in the cells' "
                         "longest window (450 days to yesterday; P4-Q6), newest first: CoinGecko's daily price / market "
                         "cap / volume by its own market_chart read, then every daily on-chain series the archive can "
                         "read at a past block (and NEAR's supply and stake) at each day's first block, then the series "
                         "derived from those days; a page scrape's days are named not recoverable; "
                         "within the budget; nothing else is fetched, no clean-up runs and the workbook is NOT rebuilt "
                         "(rebuild with --no-fetch). A plain run does the same catch-up first, before today's tiers")
    ap.add_argument("--budget-min", type=float, default=None, metavar="MIN",
                    help="the catch-up's time budget in minutes, this run (default TOKEN_METRICS_CATCH_UP_MIN, else "
                         "10; 0 turns the catch-up off). What is not read continues on the next run")
    ap.add_argument("--catch-up-days", type=int, default=None, metavar="N",
                    help="the catch-up's day budget: at most N distinct days read this run, newest first (default "
                         "TOKEN_METRICS_CATCH_UP_DAYS, else 7); a longer gap is filled over several runs")
    ap.add_argument("--wait", type=float, default=0.0, metavar="N",
                    help="R15.11: when another run holds the store (logs/store.lock), wait up to N minutes for it "
                         "(default 0: print one line and exit 76)")
    # R44 SP (Jake 2026-12-08: "the rerun: re-read only the sources that had the trouble, not the whole run, then rebuild
    # once. Same stored result as a full rerun." and "run independent steps side by side"). windows/daily_run.ps1 passes
    # these; by hand a plain run is unchanged.
    ap.add_argument("--rerun-plan", default=None, metavar="FILE",
                    help="R44 SP: the scoped rerun - read again only the tiers the plan names (the run that wrote it hit "
                         "NETWORK-WIDE TROUBLE; its 'RERUN PLAN:' line names the file) and replay every other tier's "
                         "output of that run, then build once. A plan from another day, scope or adapter version is "
                         "refused and the run is a full one")
    ap.add_argument("--defer-build-on-trouble", action="store_true",
                    help="R44 SP: when this run ends with NETWORK-WIDE TROUBLE, do not build the workbook (the rerun "
                         "builds it once); 'BUILD DEFERRED' names the run for --build-run")
    ap.add_argument("--build-run", default=None, metavar="RUN_ID",
                    help="R44 SP: build the workbook exactly as run RUN_ID's own build would have (its Run Log, gaps and "
                         "review) and fetch nothing - daily_run.ps1 runs it when a deferred build got no rerun")
    ap.add_argument("--prime-tail", action="store_true",
                    help="R44 SP: beside this run's workbook build, evaluate the daily run's Credibility build "
                         "(credibility_report.py --prime) in a second process, so the closing steps find it ready")
    args = ap.parse_args(argv)
    if args.catch_up and (args.no_fetch or args.seed):
        ap.error("--catch-up runs alone: not with --no-fetch or --seed")
    if args.build_run and (args.no_fetch or args.seed or args.catch_up or args.rerun_plan):
        ap.error("--build-run runs alone: not with --no-fetch, --seed, --catch-up or --rerun-plan")
    return args


def seed_nearblocks(st, log) -> int:
    """Finish NearBlocks' first buyback read in one sitting. Added 2026-09-28.

    Routine runs give NearBlocks 60s, and the read resumes across runs (fetch/nearblocks.py
    `pending`), so it always finishes eventually; this finishes it now. No budget and no other
    source, with the heartbeat on. Ctrl-C is safe: every page is saved as it is read. The state
    file is printed before and after, so the cursor visibly advancing is the evidence.

    Deliberately records NO gaps and NO review items: a one-source run would otherwise replace
    the Gap Report with 'everything else is missing'.
    """
    from fetch import Heartbeat
    from fetch.logcache import LogCache
    from fetch.nearblocks import NearBlocks
    from fetch.validate import validate_frame

    near = [p for p in config.PROJECTS if p.get("near_account_flows") or p.get("nearblocks")]

    def state_line():
        lines = []
        for p in near:
            for flow in p.get("near_account_flows") or []:
                f = LogCache().root / f"nearblocks-{flow['account']}.json"
                try:
                    stt = json.loads(f.read_text())
                except (OSError, ValueError):
                    lines.append(f"{flow['account']}: no state yet ({f})")
                    continue
                pend = stt.get("pending") or {}
                lines.append(
                    f"{flow['account']}: " + (
                        f"PARTIAL read — cursor {pend.get('cursor')}, {pend.get('rows', 0)} txn(s) "
                        f"read so far" if pend else
                        f"complete — {len(stt.get('by_day') or {})} day(s) kept, newest txn "
                        f"{stt.get('newest_ts')}") + f" ({f})")
        # WHAT THE SEED ACTUALLY READS (Round G 2.6: it said "no NEAR account flows configured" while storing 2,416
        # rows — the account-txns flows are retired; the seed reads the NearBlocks series and the wallets' balance
        # history), each with the newest stored date
        for p in near:
            nb = p.get("nearblocks") or {}
            names = list((nb.get("metrics") or {}).keys())
            bh = nb.get("balance_history") or {}
            if bh.get("metric"):
                names.append(f"{bh['metric']} ({len(bh.get('accounts') or [])} account(s), stats/balance)")
            last = st.last_dates()
            lines.append(f"{p['name']} NearBlocks series: " + ", ".join(
                f"{m} (newest {str(last.get((p['name'], m.split(' ')[0])) or 'none')[:10]})" for m in names))
            if p.get("near_account_flows_retired") and not p.get("near_account_flows"):
                lines.append(f"{p['name']}: account-txns inflow reads RETIRED "
                             f"({len(p['near_account_flows_retired'])} on file, config near_account_flows_retired)")
        return "; ".join(lines) or "no NearBlocks series configured"

    run_id = fetch.new_run_id()
    log.info("--seed nearblocks: BEFORE — %s", state_line())
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    with Heartbeat():
        # A YEAR, NOT THE ROUTINE 30 DAYS (2026-09-28): the first seed kept 28 days. No page cap.
        NearBlocks(last_dates=st.last_dates(), page_cap=10_000).run(near, SEED_WINDOW_DAYS, out)
    prior = st.latest_values()
    frames = [validate_frame(f, prior, out) for f in out.frames]
    written = sum(st.upsert(f) for f in frames if f is not None and not f.empty)
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
    log.info("--seed nearblocks: AFTER (%.0fs, %d row(s) stored) — %s",
             time.monotonic() - t0, written, state_line())
    return 0


def seed_burn_history(st, log) -> int:
    """Round G 2.3: a burn-log project's daily gross burn BEFORE its first stored row, from the held burn events grouped
    by UTC day (fetch/burn_history.py). Only days with no row, never the day before the first stored delta."""
    from fetch import burn_history as bh
    from fetch.chain import ChainReader
    from fetch.explorer import ExplorerLogs
    from fetch.logcache import LogCache, atomic_write_text
    from fetch.validate import validate_frame
    import pandas as pd
    run_id = fetch.new_run_id()
    out = fetch.FetchOutput()
    reader, explorer = ChainReader(), ExplorerLogs()
    root = LogCache().root
    long = st.load_long()
    for p in config.PROJECTS:
        for key, spec in (p.get("contracts") or {}).items():
            if spec.get("kind") != "burn_transfer_logs" or not (spec.get("burn_logs") or {}).get("from_block"):
                continue
            cfg, chain, name = spec["burn_logs"], spec["chain"], p["name"]
            have = long[(long.project == name) & (long.metric == "gross_burn_tokens")] if not long.empty else long
            if have.empty:
                log.info("--seed burn_history: %s/%s — no stored gross_burn_tokens yet; nothing to extend", name, key)
                continue
            first = pd.to_datetime(have["date"]).min()
            events, _f, _l, _c = reader.burn_transfer_events(chain, spec["address"], config.BURN_ADDRESSES[
                cfg.get("burn_to", "zero")], int(cfg["from_block"]))
            dec = (reader.decimals(chain, spec["address"]) if hasattr(reader, "decimals")
                   else int(reader.erc20(chain, spec["address"]).functions.decimals().call()))
            cache, path = bh.load_cache(root, chain)
            cid = config.CHAIN_IDS[chain]
            try:
                frame, line = bh.history_rows(p, events, first, lambda ts: explorer.block_at(cid, ts), 10 ** int(dec),
                                              cache, chain)
            finally:
                atomic_write_text(path, json.dumps(cache, sort_keys=True))
            log.info("--seed burn_history: %s/%s — %s", name, key, line)
            if frame is not None:
                stored = set(pd.to_datetime(have["date"]).dt.normalize())
                frame = frame[~pd.to_datetime(frame["date"]).dt.normalize().isin(stored)]
                out.add(frame, "chain", name, line, 2)
    prior = st.latest_values()
    frames = [validate_frame(f, prior, out) for f in out.frames]
    written = sum(st.upsert(f) for f in frames if f is not None and not f.empty)
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
    log.info("--seed burn_history: %d row(s) stored", written)
    return 0


def seed_hyperevm_burn(st, log, extra_days: int | None = None) -> int:
    """Round G2 D2 / G3 item 3: the HyperEVM zero address's HYPE at each past UTC day start (archive), for every day from
    the earliest row of any Hyperliquid circulating / total series (or --seed-days back, when further) that holds none
    (fetch/hyperevm_burn.py). Alchemy's HyperEVM first where ALCHEMY_API_KEY is set and it serves past state, then the
    archive list. Stored every 30 days read, so a stopped seed keeps what it read. Run BEFORE run_sql CW / CU / CX."""
    from fetch import hyperevm_burn as hb
    from fetch.base import Http
    from fetch.chain import rpc_host
    from fetch.validate import validate_frame
    run_id = fetch.new_run_id()
    p = config.PROJECT_BY_NAME["Hyperliquid"]
    read = next(r for r in p["node_api"]["extra_reads"] if r.get("subtract_from_supply"))
    days = hb.days_needed(st.load_long(), p["name"], read["metric"], extra_days)
    if not days:
        log.info("--seed hyperevm_burn: every day already holds %s", read["metric"])
        return 0
    http = Http(min_interval=0.2)
    url, refused = None, []
    for u in hb.archive_urls(read):
        def rpc(method, params, u=u):
            body = http.post(u, json_body={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            if "result" not in body:
                raise RuntimeError(str(body.get("error"))[:160])
            return body["result"]
        why = hb.serves_past_state(rpc, read["address"])
        if why is None:
            url = u
            break
        refused.append(f"{rpc_host(u)}: {why}")
    if url is None:
        log.error("--seed hyperevm_burn: NO endpoint serves HyperEVM past state — %s", "; ".join(refused))
        return 1

    def rpc(method, params):
        body = http.post(url, json_body={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        if "result" not in body:
            raise RuntimeError(str(body.get("error"))[:160])
        return body["result"]
    log.info("--seed hyperevm_burn: %d day(s) %s..%s via %s%s", len(days), days[0].date(), days[-1].date(),
             rpc_host(url), f" (after: {'; '.join(refused)})" if refused else "")
    written, failed_all, got_all = 0, [], []
    for i in range(0, len(days), 30):
        out = fetch.FetchOutput()
        got, failed = hb.history_rows(p["name"], read, days[i:i + 30], rpc)
        got_all += got
        failed_all += failed
        for f in hb.frames(p["name"], read, got):
            out.add(f, "hypercore_info", p["name"], f"{read['metric']} archive history", 1)
        prior = st.latest_values()
        frames = [validate_frame(f, prior, out) for f in out.frames]
        written += sum(st.upsert(f) for f in frames if f is not None and not f.empty)
        for e in out.log:
            st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
        log.info("--seed hyperevm_burn: %d/%d day(s) done; %d row(s) stored so far (state is the store: a re-run reads "
                 "only days with no row)", min(i + 30, len(days)), len(days), written)
    log.info("--seed hyperevm_burn: %d day(s) read %s..%s; %d not read%s; %d row(s) stored", len(got_all),
             got_all[0][0].date() if got_all else "-", got_all[-1][0].date() if got_all else "-", len(failed_all),
             (" (first: " + f"{failed_all[0][0].date()} {failed_all[0][1]})") if failed_all else "", written)
    return 0


def seed_katana_claims(st, log) -> int:
    """Round G3 item 1(d): Morpho's Katana claims history (fetch/katana_seed.py) — block 0 to the head through the
    chain's own RPC, chunked, state saved after every chunk (.cache/seed_katana_claims.json; a re-run resumes), stored
    only once the whole history reconciles to the wei at the head."""
    from fetch import Heartbeat, katana_seed
    from fetch.chain import ChainReader
    from fetch.validate import validate_frame
    run_id = fetch.new_run_id()
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    with Heartbeat():
        res = katana_seed.run(ChainReader(), out)
    prior = st.latest_values()
    frames = [validate_frame(f, prior, out) for f in out.frames]
    written = sum(st.upsert(f) for f in frames if f is not None and not f.empty)
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
        log.info("--seed katana_claims: %s — %s", e.status, e.message)
    log.info("--seed katana_claims: %s after %.0fs — %d row(s) stored", res.get("status"), time.monotonic() - t0, written)
    return 0 if res.get("status") == "stored" else 1


def seed_morpho_base_claims(st, log) -> int:
    """Round G5 item 2: Morpho's Base claims (merkl_morpho_out_base, emissions_tokens_claims_base) have never stored —
    the history does not fit a routine run's share of explorer_l2:base, so emissions_tokens (the four-chain claims sum)
    stays BLOCKED and Morpho's four headline cells with it. This runs that one scan with NO time budget through the same
    LogScan as the routine run: the same routes, the cache saved as it reads (a stop resumes), reconciled to the wei at
    the head before anything is stored, then the 100-day window. Records no gaps."""
    from fetch import Heartbeat
    from fetch.logscan import LogScan
    from fetch.validate import validate_frame
    p = config.PROJECT_BY_NAME["Morpho"]
    spec = next((s for s in p.get("log_scans") or () if s.get("key") == "merkl_morpho_out_base"), None)
    if spec is None:
        log.error("--seed morpho_base_claims: merkl_morpho_out_base is NOT WIRED here — it opens only when "
                  "explorer_routes.json lists Base (8453) as served (check_offline_items.py alchemy_transfer_routes, "
                  "with ALCHEMY_API_KEY in .env). Nothing read.")
        return 2
    run_id = fetch.new_run_id()
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    one = {**p, "log_scans": [spec]}
    with Heartbeat():
        LogScan(own_tier=spec.get("own_tier"), unbounded=True).run([one], None, out)
    prior = st.latest_values()
    frames = [validate_frame(f, prior, out) for f in out.frames]
    written = sum(st.upsert(f) for f in frames if f is not None and not f.empty)
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
        log.info("--seed morpho_base_claims: %s — %s", e.status, e.message)
    log.info("--seed morpho_base_claims: AFTER (%.0fs) — %d row(s) stored%s", time.monotonic() - t0, written,
             "" if written else " (run it again: the cache resumes where it stopped)")
    return 0 if written else 1


def seed_plume_payouts(st, log) -> int:
    """Round G5 item 4: Plume's emissions_claimed_tokens (RewardDistributed(PLUME) from the staking treasury) stopped at
    2025-08-11 — the explorer API's 10 calls per 40 minutes never caught up. This reads the backlog through
    rpc.plume.org eth_getLogs from the routine's own cursor (fetch.plume_staking.PlumeStaking.seed_payouts_rpc), saving
    the cursor after every chunk; the daily read continues from where it stops. Records no gaps."""
    from fetch import Heartbeat
    from fetch.plume_staking import PlumeStaking
    from fetch.validate import validate_frame
    p = next((p for p in config.PROJECTS if p.get("plume_staking")), None)
    if p is None:
        log.error("--seed plume_payouts: no project declares plume_staking")
        return 2
    run_id = fetch.new_run_id()
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    with Heartbeat():
        res = PlumeStaking().seed_payouts_rpc(p["name"], p["plume_staking"], out,
                                             say=lambda m: log.info("--seed plume_payouts: %s", m))
    prior = st.latest_values()
    frames = [validate_frame(f, prior, out) for f in out.frames]
    written = sum(st.upsert(f) for f in frames if f is not None and not f.empty)
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
        log.info("--seed plume_payouts: %s — %s", e.status, e.message)
    log.info("--seed plume_payouts: %s after %.0fs — %d event(s), %d row(s) stored", res.get("status"),
             time.monotonic() - t0, res.get("events", 0), written)
    return 0 if res.get("status") == "stored" else 1


def seed_geodnet(st, log) -> int:
    """Fill GEODNET's mining-wallet release (balance_flows) in one sitting. 2026-09-28 (B1).

    The release is external inflow minus the change in the two wallets' daily balances: one
    boundary block and one archive balanceOf per wallet per day, for a year, plus the few inflow
    events. A routine run fills what its 60s allow, newest day first; this runs with no budget
    and the heartbeat on. Ctrl-C loses nothing: the state is saved after every day
    (<TOKEN_METRICS_LOGCACHE>/balance-flow-<key>.json).

    Records NO gaps and NO review items, for the same reason as --seed nearblocks. Days held
    before and after are printed.
    """
    from fetch import Heartbeat
    from fetch.balance_flow import BalanceFlow
    from fetch.logcache import LogCache
    from fetch.validate import validate_frame

    geod = [p for p in config.PROJECTS if p["name"] == "GEODNET" and p.get("balance_flows")]

    def state_line():
        lines, root = [], LogCache().root
        for p in geod:
            for spec in p["balance_flows"]:
                try:
                    stt = json.loads((root / f"balance-flow-{spec['key']}.json").read_text())
                except (OSError, ValueError):
                    stt = {}
                bal = sorted((stt.get("balance") or {}))
                lines.append(f"{spec['key']}: " + (f"{len(bal)} daily balance(s), {bal[0]}..{bal[-1]}"
                                                   if bal else "no state yet"))
        return "; ".join(lines) or "GEODNET has no balance_flows configured"

    run_id = fetch.new_run_id()
    log.info("--seed geodnet: BEFORE — %s", state_line())
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    with Heartbeat():
        BalanceFlow(unbounded=True).run(geod, None, out)
    prior = st.latest_values()
    frames = [validate_frame(f, prior, out) for f in out.frames]
    written = sum(st.upsert(f) for f in frames if f is not None and not f.empty)
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
        log.info("--seed geodnet: %s %s — %s", e.status, e.project, e.message)
    log.info("--seed geodnet: AFTER (%.0fs, %d row(s) stored) — %s",
             time.monotonic() - t0, written, state_line())
    return 0


def seed_near_bigquery(st, log) -> int:
    """NEAR from BigQuery with no chunk limit (Jake, 2026-10-01): the top-up, then every month chunk the
    budget allows AFTER reserving the rest of the month's top-ups, newest first — only reads config
    Near.near_bigquery.approved allows. Records no gaps."""
    from fetch.near_bigquery import NearBigQuery
    from fetch.validate import validate_frame
    pl = [p for p in config.PROJECTS if p.get("near_bigquery")]
    run_id = fetch.new_run_id()
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    NearBigQuery(stored_long=st.load_long()).run(pl, None, out, unbounded=True)
    prior = st.latest_values()
    frames = [validate_frame(f, prior, out) for f in out.frames]
    written = sum(st.upsert(f) for f in frames if f is not None and not f.empty)
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
        log.info("--seed near_bigquery: %s — %s", e.status, e.message)
    log.info("--seed near_bigquery: AFTER (%.0fs) — %d row(s) stored", time.monotonic() - t0, written)
    return 0


def plume_seed_projects(native_from=None, native_cap=None) -> list[dict]:
    """The projects the Plume settlement seed reads, with D5-1d's native-leg overrides applied to COPIES of their
    settlement_rebuild spec (config is never changed: the daily run keeps its window)."""
    pl = [p for p in config.PROJECTS if (p.get("settlement_rebuild") or {}).get("engine", "blockscout") == "blockscout"]
    if native_from is None and native_cap is None:
        return pl
    out = []
    for p in pl:
        if not p.get("settlement_rebuild"):
            out.append(p)                       # no rebuild declared: PlumeSettlement.run skips it, as before
            continue
        spec = dict(p["settlement_rebuild"])
        if native_from is not None:
            spec["native_from"] = str(native_from)
        if native_cap is not None:
            spec["native_max_pages_per_day"] = int(native_cap)
        out.append({**p, "settlement_rebuild": spec})
    return out


def seed_plume_settlement(st, log, native_from=None, native_cap=None) -> int:
    """Plume's settlement-volume rebuild, the first year in one sitting (Jake, 2026-10-01): every
    ERC-20 transfer page back a year and each day's native transfers, no time budget, progress
    cached (an interrupted seed resumes). Records no gaps. D5-1d: --plume-native-from / --plume-native-cap widen the
    native leg for this invocation only (plume_seed_projects)."""
    from fetch import Heartbeat
    from fetch.plume_settlement import PlumeSettlement
    from fetch.validate import validate_frame
    pl = plume_seed_projects(native_from, native_cap)
    if native_from is not None or native_cap is not None:
        log.info("--seed plume_settlement: native leg from %s, cap %s pages a day (this invocation only — SPEC D5-1d)",
                 native_from or "(configured)", native_cap or "(configured)")
    run_id = fetch.new_run_id()
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    with Heartbeat():
        PlumeSettlement(max_seconds=None).run(pl, None, out, unbounded=True)
    prior = st.latest_values()
    frames = [validate_frame(f, prior, out) for f in out.frames]
    written = sum(st.upsert(f) for f in frames if f is not None and not f.empty)
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
        log.info("--seed plume_settlement: %s — %s", e.status, e.message)
    log.info("--seed plume_settlement: AFTER (%.0fs) — %d row(s) stored", time.monotonic() - t0, written)
    return 0


def seed_mev_relays(st, log, days: int | None = None) -> int:
    """Ethereum's MEV year in one sitting (Jake, 2026-10-02): every covered relay's delivered payloads
    back a year (~16k pages, 1/s per relay, relays side by side) and the non-relay blocks' priority fees
    on ETHEREUM_RPC_URL; per-day aggregates checkpointed, so an interrupted seed resumes. `days` (--seed-days)
    seeds fewer days first (Jake, probes6: offer 90)."""
    from fetch import Heartbeat
    from fetch.mev_relays import MevRelays
    from fetch.validate import validate_frame
    pl = [p for p in config.PROJECTS if p.get("mev_relays")]
    run_id = fetch.new_run_id()
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    with Heartbeat():
        MevRelays(max_seconds=None, days=days).run(pl, None, out, unbounded=True)
    prior = st.latest_values()
    frames = [validate_frame(f, prior, out) for f in out.frames]
    written = sum(st.upsert(f) for f in frames if f is not None and not f.empty)
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
        log.info("--seed mev_relays: %s — %s", e.status, e.message)
    log.info("--seed mev_relays: AFTER (%.0fs) — %d row(s) stored", time.monotonic() - t0, written)
    return 0


def seed_chainlink_fees(st, log) -> int:
    """Chainlink's fee lines that bypass the aggregator, the first year in one sitting (Jake,
    2026-10-05): every stream (Router OnRampSet history, each OnRamp, the VRF v2.5 coordinator, the
    Automation v2.3 registry, per chain) read to the head with NO time budget, in passes of
    SEED_PASS_S with the cache saved after each, so an interrupted seed resumes. Routine runs skip
    the source until this completes. Records no gaps."""
    from fetch import Heartbeat
    from fetch.chainlink_fees import ChainlinkFees
    from fetch.validate import validate_frame
    pl = [p for p in config.PROJECTS if p.get("chainlink_fee_lines")]
    run_id = fetch.new_run_id()
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    with Heartbeat():
        ChainlinkFees().run(pl, None, out, unbounded=True)
    prior = st.latest_values()
    frames = [validate_frame(f, prior, out) for f in out.frames]
    written = sum(st.upsert(f) for f in frames if f is not None and not f.empty)
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
        log.info("--seed chainlink_fees: %s — %s", e.status, e.message)
    log.info("--seed chainlink_fees: AFTER (%.0fs) — %d row(s) stored", time.monotonic() - t0, written)
    return 0


def seed_aero_epochs(st, log) -> int:
    """Aerodrome's voter epochs, every Q0 epoch in one sitting (Jake's run 2026-10-09 ~14:37: fourteen epochs in one
    read outran the aero_voter tier's 180s budget and stored none). fetch/aero_voter.py with no per-run cap and no
    tier budget: fees and bribes per epoch, and Voter.totalWeight at each epoch's start block (archive). Records no
    gaps."""
    from fetch import Heartbeat
    from fetch.aero_voter import AeroVoter
    from fetch.validate import validate_frame
    pl = [p for p in config.PROJECTS if p.get("voter_epochs")]
    run_id = fetch.new_run_id()
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    with Heartbeat():
        AeroVoter(max_backfill=0).run(pl, None, out)
    # R45g lane AEPOCH: the same cutover refusal as the daily run (fetch/__init__.py), so this seed can never write a
    # legacy row of a metric the v3 reader owns from 2026-10-22 (AeroVoter emits none either: aero_voter.v3_owned)
    from fetch.validate import check_migration_cutover
    check_migration_cutover(out)
    prior = st.latest_values()
    frames = [validate_frame(f, prior, out) for f in out.frames]
    written = sum(st.upsert(f) for f in frames if f is not None and not f.empty)
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
        log.info("--seed aero_epochs: %s — %s", e.status, e.message)
    log.info("--seed aero_epochs: AFTER (%.0fs) — %d row(s) stored", time.monotonic() - t0, written)
    return 0


def seed_aero_buyback(st, log) -> int:
    """The Aerodrome Foundation's buy-and-lock (external audit 2026-10-09, item 1; the agreed basis, Jake 2026-10-11):
    for every UTC day of the span (fetch/ve_managed.seed_span: the last 100 days, back to foundation_buyback.seed_from)
    the day's buyback window and the AERO locked at the day's first block — two independent reads, each only where no
    row is stored (R12: a legacy-basis row dated after the Aero migration is read again on the v3 basis), stored day by
    day, one log line a day. build_workbook._foundation_buyback_views sums the parts. Records no gaps."""
    from fetch.aero_voter import _stored
    from fetch.ve_managed import LAST_SEED, seed_foundation, stored_source, why_nothing_stored
    from fetch.validate import validate_frame
    pl = [p for p in config.PROJECTS if p.get("foundation_buyback")]
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    prior = st.latest_values()
    done = {"rows": 0}

    def write(day_frames):
        # R12: STORED DAY BY DAY (a seed that is stopped keeps what it read; the next run reads only what is missing)
        done["rows"] += sum(st.upsert(f) for f in (validate_frame(f, prior, out) for f in day_frames)
                            if f is not None and not f.empty)
    frames = seed_foundation(pl, stored=_stored, stored_src=stored_source, write=write,
                             say=lambda m: log.info("--seed aero_buyback:%s", m))
    written = done["rows"]
    log.info("--seed aero_buyback: AFTER (%.0fs) — %d row(s) stored; of %d day(s): %d already held, %d buyback "
             "window(s) read (%d already stored, %d not read), %d lock stock(s) read (%d not read), %d day(s) with no "
             "block; beside the windows %d burn read(s) and %d liquid balance(s) (%d not read)",
             time.monotonic() - t0, written, LAST_SEED.get("days", 0), LAST_SEED.get("already_stored", 0),
             LAST_SEED.get("window_read", 0), LAST_SEED.get("window_stored", 0), LAST_SEED.get("window_error", 0),
             LAST_SEED.get("stock_read", 0), LAST_SEED.get("read_error", 0), LAST_SEED.get("no_block", 0),
             LAST_SEED.get("burn_read", 0), LAST_SEED.get("liquid_read", 0), LAST_SEED.get("extra_error", 0))
    if not written:
        n = sum(len(f) for f in frames if f is not None)
        log.warning("--seed aero_buyback: WHY 0 STORED — %s", why_nothing_stored(LAST_SEED, n))
    return 0


def seed_aero_managed_locks(st, log) -> int:
    """Aerodrome's filing wallets' managed-veNFT deposits at each past day start (Jake 2026-10-12, decision 7 on
    6f8c86c: restate the on-chain circulating history on the basis in force since 2026-10-07). Records no gaps."""
    from fetch.aero_voter import _stored
    from fetch.ve_managed import seed_managed_locks
    from fetch.validate import validate_frame
    from fetch.archive import load_env
    load_env()
    pl = [p for p in config.PROJECTS if p.get("ve_managed_holdings")]
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    frames, line = seed_managed_locks(pl, stored=_stored, say=lambda m: log.info("--seed aero_managed_locks:%s", m))
    prior = st.latest_values()
    written = sum(st.upsert(f) for f in (validate_frame(f, prior, out) for f in frames) if f is not None and not f.empty)
    log.info("--seed aero_managed_locks: AFTER (%.0fs) — %d row(s) stored; %s", time.monotonic() - t0, written, line)
    return 0


def uni_retro_burn_row(tx: dict, transfers: list, spec: dict):
    """The one-off's stored row from the explorer's answers, or (None, why): the tx must be status ok at the declared
    block, and carry ONE token Transfer of exactly spec['tokens'] from the declared sender to the declared receiver."""
    import pandas as pd
    t = spec["tx"]
    if str(tx.get("status")) != "ok" or int(tx.get("block_number") or tx.get("block") or -1) != int(t["block"]):
        return None, f"tx status {tx.get('status')!r} at block {tx.get('block_number')} — expected ok at {t['block']}"
    lo = lambda a: str(a or "").lower()  # noqa: E731
    hits = [x for x in transfers
            if lo((x.get("token") or {}).get("address_hash") or (x.get("token") or {}).get("address")) == lo(t["token"])
            and lo((x.get("from") or {}).get("hash")) == lo(t["from"]) and lo((x.get("to") or {}).get("hash")) == lo(t["to"])]
    if len(hits) != 1:
        return None, f"{len(hits)} matching Transfer(s) of the token from the sender to the receiver — expected 1"
    tot = (hits[0].get("total") or {})
    amt = int(tot.get("value")) / 10 ** int(tot.get("decimals") or 18)
    if abs(amt - float(spec["tokens"])) > 1e-6:
        return None, f"the Transfer moved {amt:,.6f}, not the declared {spec['tokens']:,.0f}"
    day = pd.Timestamp(tx["timestamp"]).tz_convert(None).normalize()
    return {"date": day, "value": amt, "source": f"tx:{t['hash']} (block {t['block']}, {spec['what']})"}, ""


def seed_ccip_value(st, log, dates: str | None = None) -> int:
    """Round G8 4b: Chainlink's CCIP token value, its 270-day history in one sitting (no time budget; the walk is
    checkpointed, so an interrupted seed resumes). ~1.5-3 h at the default 10% detail sample. Records no gaps.
    dates (G9 K2): re-read only those days (comma-separated)."""
    from fetch import Heartbeat
    from fetch.ccip_value import CcipValue
    from fetch.validate import validate_frame
    pl = [p for p in config.PROJECTS if p.get("ccip_value")]
    run_id = fetch.new_run_id()
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    with Heartbeat():
        days = [d.strip() for d in str(dates or "").split(",") if d.strip()]
        if days:
            log.info("--seed ccip_value: re-reading %d listed day(s) only: %s", len(days), ", ".join(days))
        CcipValue().run(pl, None, out, unbounded=True, days=days or None)
    prior = st.latest_values()
    written = sum(st.upsert(f) for f in (validate_frame(f, prior, out) for f in out.frames) if f is not None and not f.empty)
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
        log.info("--seed ccip_value: %s — %s", e.status, e.message)
    log.info("--seed ccip_value: AFTER (%.0fs) — %d row(s) stored", time.monotonic() - t0, written)
    return 0


def seed_tokenjar(st, log) -> int:
    """PR1B.9 (Jake 2026-11-09): Uniswap's TokenJar inflows back to each chain's fee-switch day with NO time budget —
    newest day first, every chain-day saved to .cache/tokenjar/state.json as it is read, so a stop resumes. Stores
    tokenjar_inflow_usd (+ its transfer counts) for every day all live chains are read, and the jars' balance at
    yesterday's close and 90 days before. Records no gaps."""
    from fetch import Heartbeat
    from fetch.tokenjar import TokenJarInflows
    from fetch.validate import validate_frame
    p = config.PROJECT_BY_NAME["Uniswap"]
    run_id = fetch.new_run_id()
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    with Heartbeat():
        TokenJarInflows().run([p], None, out, unbounded=True)
    prior = st.latest_values()
    written = sum(st.upsert(f) for f in (validate_frame(f, prior, out) for f in out.frames) if f is not None and not f.empty)
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
        log.info("--seed tokenjar: %s — %s", e.status, e.message)
    log.info("--seed tokenjar: AFTER (%.0fs) — %d row(s) stored", time.monotonic() - t0, written)
    return 0 if written else 1


def seed_aero_subsidy(st, log) -> int:
    """Round G9 H1 (Jake 2026-10-20): Aerodrome's subsidy targeting back five quarters — config seed_epochs_back (65)
    complete epochs — with NO time budget. Each epoch is read from the contracts' own per-epoch records
    (gauge.rewardRateByEpoch, Sugar), so no archive node is needed; each epoch's table is written as it completes, so an
    interrupted seed resumes (fetch.subsidy_targeting._restore skips a tabled epoch). Records no gaps."""
    from fetch import Heartbeat
    from fetch.subsidy_targeting import SubsidyTargeting
    from fetch.validate import validate_frame
    p = config.PROJECT_BY_NAME["Aerodrome"]
    spec = dict(p["subsidy_targeting"])
    spec["epochs_back"] = int(spec.get("seed_epochs_back", 65))
    spec["budget_s"] = 10 ** 7
    run_id = fetch.new_run_id()
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    log.info("--seed aero_subsidy: %d complete epoch(s) back, resumable (tables in %s)", spec["epochs_back"],
             spec.get("dir", "data/subsidy"))
    with Heartbeat():
        SubsidyTargeting().run([dict(p, subsidy_targeting=spec)], None, out)
    prior = st.latest_values()
    written = sum(st.upsert(f) for f in (validate_frame(f, prior, out) for f in out.frames) if f is not None and not f.empty)
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
        log.info("--seed aero_subsidy: %s — %s", e.status, e.message)
    log.info("--seed aero_subsidy: AFTER (%.0fs) — %d row(s) stored%s", time.monotonic() - t0, written,
             "" if written else " (run it again: tabled epochs are kept and the rest resume)")
    return 0 if written else 1


def seed_uni_retro_burn(st, log) -> int:
    """Round G8 item 4c (Jake): Uniswap's 100M UNI retroactive burn, stored as history from the transaction itself
    (config one_off_flows tx). Keyless explorer reads; idempotent (upsert on the same day). Records no gaps."""
    from fetch.base import Http, tidy
    p = config.PROJECT_BY_NAME["Uniswap"]
    spec = next(s for s in p["one_off_flows"] if s.get("tx"))
    base = spec["tx"]["explorer"] + spec["tx"]["hash"]
    h = Http(min_interval=0.5)
    try:
        tx = h.get(base)
        tr = h.get(base + "/token-transfers")
    except Exception as e:  # noqa: BLE001
        log.error("--seed uni_retro_burn: eth.blockscout.com did not answer (%s) — nothing stored", e)
        return 1
    row, why = uni_retro_burn_row(tx, (tr or {}).get("items") or [], spec)
    if row is None:
        log.error("--seed uni_retro_burn: NOT STORED — %s", why)
        return 1
    n = st.upsert(tidy([(row["date"], row["value"])], "Uniswap", "one_off_burn_tokens", row["source"], 1))
    log.info("--seed uni_retro_burn: %s UNI on %s stored (%d row) — %s", f"{row['value']:,.0f}", row["date"].date(),
             n, row["source"])
    return 0




def seed_pendle_berachain(st, log) -> int:
    """Round G8 item 3d (Jake 2026-10-20: Berachain moved 25% -> 27% in a run). Pendle's Berachain gauge scan, alone,
    through the same LogScan and routes as the routine run — G10 5c (Jake 2026-10-21): RUN TO COMPLETION, NO TIME BUDGET
    (LogScan unbounded, as --seed geodnet), with an ETA on every progress line (the Transfers API pages report the share of
    the block range read). The pages are checkpointed after each page (<logcache>/alchemy-pages/), so a stop — Ctrl-C or a
    lost connection — resumes on the next seed or routine run. Stored only once the history reconciles, as every scan.
    Records no gaps."""
    from fetch import Heartbeat
    from fetch.logscan import LogScan
    from fetch.validate import validate_frame
    p = config.PROJECT_BY_NAME["Pendle"]
    spec = next((s for s in p.get("log_scans") or () if "berachain" in str(s.get("own_tier", ""))), None)
    if spec is None:
        log.error("--seed pendle_berachain: gauge_pendle_out_berachain is NOT WIRED here — it opens when "
                  "explorer_routes.json lists Berachain (80094) as served (check_offline_items.py "
                  "alchemy_transfer_routes, with ALCHEMY_API_KEY in .env). Nothing read.")
        return 2
    run_id = fetch.new_run_id()
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    # R21 (Jake 2026-11-25: 48 minutes for 99 rows; Berachain is ~0% of Pendle — config.PENDLE_BERACHAIN_GAP): a TIME
    # CAP, then a NAMED GAP saying what is unread. Was (G10-5c): no time budget, run to completion.
    gap = getattr(config, "PENDLE_BERACHAIN_GAP", {}) or {}
    cap_min = float(gap.get("seed_cap_min") or 0) or None
    log.info("--seed pendle_berachain: %s — resumable (pages and the repair's ranges checkpointed); progress lines "
             "carry the ETA", f"stops after {cap_min:g} minutes (config.PENDLE_BERACHAIN_GAP)" if cap_min else
             "no time cap")
    with Heartbeat():
        LogScan(own_tier=spec.get("own_tier"), unbounded=True, cap_s=cap_min * 60 if cap_min else None).run(
            [{**p, "log_scans": [spec]}], None, out)
    prior = st.latest_values()
    frames = [validate_frame(f, prior, out) for f in out.frames]
    written = sum(st.upsert(f) for f in frames if f is not None and not f.empty)
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
        log.info("--seed pendle_berachain: %s — %s", e.status, e.message)
    log.info("--seed pendle_berachain: AFTER (%.0fs) — %d row(s) stored%s", time.monotonic() - t0, written,
             "" if written else " (run it again: the pages resume where they stopped)")
    if not written and gap:
        # THE NAMED GAP (R21): what stays unread, what it is worth, and why it is not chased further
        unread = "; ".join(e.message for e in out.log if "IN PROGRESS" in str(e.message) or "stopped" in str(e.message))
        msg = berachain_gap_line(gap, cap_min, time.monotonic() - t0, unread)
        st.record_fetch(run_id, "explorer", "Pendle", 0, "skipped", msg, 2)
        log.info("--seed pendle_berachain: %s", msg)
    return 0 if written else 1


def berachain_gap_line(gap: dict, cap_min, seconds: float, unread: str) -> str:
    """R21: the one line naming Pendle's Berachain gauge history as a gap — the cap, what is unread, its size."""
    return (f"pendle_berachain NAMED GAP — stopped at the time cap ({f'{cap_min:g} min' if cap_min else 'none'}; ran "
            f"{seconds:.0f} s) with the gauge "
            f"history unreconciled; unread: {unread[:400] or 'see the trace lines above'}. Worth: {gap['worth']}. "
            f"Share of Pendle: {gap['share']}.")


def seed_eth_p2p_validation(st, log) -> int:
    """Round G8 item 5 (Jake approved the weekly P2P leg, 2026-10-20): the Ethereum P2P leg's turn now, whatever the
    weekly cadence — dry runs, then the validation window and the complete weeks since (fetch.eth_settlement), on
    NEAR's BigQuery quota ledger — then the rebuild (DEX + NFT + P2P) against the Artemis CSV to 2026-08-25
    (build_workbook.settlement_validation: every complete week within ±10%), printed with the bytes billed."""
    import json as _json
    from fetch.eth_settlement import EthP2PBigQuery
    from fetch.validate import validate_frame
    import build_workbook as bw
    run_id = fetch.new_run_id()
    out = fetch.FetchOutput()
    import pandas as pd
    px = pd.DataFrame(st.conn.execute("SELECT project, metric, date, value FROM metrics WHERE project = 'Ethereum' "
                                      "AND metric = 'price_usd'").fetchall(), columns=["project", "metric", "date", "value"])
    a = EthP2PBigQuery(stored_long=px)
    stt = a._load()
    stt.setdefault("eth_p2p", {}).pop("turn_on", None)          # the turn runs now
    a._save(stt)
    led0 = dict(a._load().get("ledger") or {})
    t0 = time.monotonic()
    a.run([config.PROJECT_BY_NAME["Ethereum"]], None, out, unbounded=True)
    prior = st.latest_values()
    written = sum(st.upsert(f) for f in (validate_frame(f, prior, out) for f in out.frames) if f is not None and not f.empty)
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
        log.info("--seed eth_p2p_validation: %s — %s", e.status, e.message)
    led1 = a._load().get("ledger") or {}
    billed = sum(int(v) for v in led1.values()) - sum(int(v) for v in led0.values())
    spec = config.SETTLEMENT_REBUILD["ethereum_rebuild"]
    rows = st.conn.execute("SELECT metric, date, value FROM metrics WHERE project = 'Ethereum' AND metric IN (?, ?, ?, ?)",
                           (*spec["legs"].values(), config.ARTEMIS_SETTLEMENT["metric"])).fetchall()
    df = pd.DataFrame(rows, columns=["metric", "date", "value"])
    ser = {m: df[df.metric == m].assign(date=lambda x: pd.to_datetime(x.date).dt.normalize())
           .drop_duplicates("date", keep="last").set_index("date")["value"].astype(float) for m in df.metric.unique()}
    legs = [ser.get(m) for m in spec["legs"].values()]
    if any(x is None or x.empty for x in legs) or config.ARTEMIS_SETTLEMENT["metric"] not in ser:
        missing = [m for m, x in zip(spec["legs"].values(), legs) if x is None or x.empty]
        log.info("--seed eth_p2p_validation: NOT VALIDATED — not stored: %s", ", ".join(missing) or "the Artemis CSV")
        val = {"status": "NOT VALIDATED", "why": "legs not stored: " + ", ".join(missing)}
    else:
        rebuilt = pd.concat(legs, axis=1, sort=True).dropna().sum(axis=1)
        val = bw.settlement_validation(rebuilt, ser[config.ARTEMIS_SETTLEMENT["metric"]], spec["validation"])
    log.info("--seed eth_p2p_validation: %d row(s) stored; %.2f GB billed this seed (%.0fs); VALIDATION %s — %s",
             written, billed / 1e9, time.monotonic() - t0, val["status"], val.get("why", ""))
    print(_json.dumps({"bytes_billed": billed, "validation": val}, indent=1, default=str))
    return 0 if val["status"] == "PASSED" else 1


def seed_pendle_gauges(st, log) -> int:
    """Pendle's gauge-payout scans, every chain, in one sitting (Jake's run 2026-10-09 ~14:10: the Arbitrum and
    Optimism scans seed from block 0 at 140s a run, store nothing until their whole history reconciles, and the
    emissions sum is refused until they have). Runs the explorer_gauge and the per-chain explorer_l2:<chain> tiers' scans with NO
    time budget; each resumes from its cache. Stores what reconciles (and the once-a-day direct counts); records
    no gaps."""
    from fetch import Heartbeat
    from fetch.logscan import LogScan
    from fetch.validate import validate_frame
    pl = [p for p in config.PROJECTS if p["name"] == "Pendle"]
    run_id = fetch.new_run_id()
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    with Heartbeat():
        for tier in ("explorer_gauge", *config.l2_scan_tiers()):     # G3: one tier per chain
            LogScan(own_tier=tier, unbounded=True).run(pl, None, out)
    prior = st.latest_values()
    frames = [validate_frame(f, prior, out) for f in out.frames]
    written = sum(st.upsert(f) for f in frames if f is not None and not f.empty)
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
        log.info("--seed pendle_gauges: %s — %s", e.status, e.message)
    log.info("--seed pendle_gauges: AFTER (%.0fs) — %d row(s) stored", time.monotonic() - t0, written)
    return 0


def seed_hl_candles(st, log) -> int:
    """Hyperliquid's perps volume, the first year in one sitting (Jake, 2026-10-01): one 1d
    candleSnapshot per perp market (main dex + HIP-3), paced to the published weight limit, with
    no time budget. Progress is cached per market, so an interrupted seed resumes. Records no gaps."""
    from fetch import Heartbeat
    from fetch.hl_candles import HLCandles
    from fetch.validate import validate_frame
    hl = [p for p in config.PROJECTS if p.get("hl_candles")]
    run_id = fetch.new_run_id()
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    with Heartbeat():
        HLCandles(max_seconds=None).run(hl, None, out, unbounded=True)
    prior = st.latest_values()
    frames = [validate_frame(f, prior, out) for f in out.frames]
    written = sum(st.upsert(f) for f in frames if f is not None and not f.empty)
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
        log.info("--seed hl_candles: %s — %s", e.status, e.message)
    log.info("--seed hl_candles: AFTER (%.0fs) — %d row(s) stored", time.monotonic() - t0, written)
    return 0


def seed_plume_staking(st, log) -> int:
    """Plume's staking history from the LIVE diamond (Jake's run 2026-09-30 17:21: locked_tokens and
    staking_yield_pct held 1 day each, flagged NOT FORWARD-ONLY). One read of the diamond at the
    first block of each past day, a year back, newest first; days already held are skipped. It
    STOPS at the first day rpc.plume.org will not serve state for — the answer to whether Plume's
    RPC serves history, printed — or at the diamond's deployment (recorded as the series' start).
    Records NO gaps and NO review items."""
    from fetch import Heartbeat
    from fetch.archive import record_series_start
    from fetch.plume_staking import PlumeStaking
    from fetch.validate import validate_frame
    import pandas as pd
    plume = [p for p in config.PROJECTS if p.get("plume_staking")]
    spec = plume[0]["plume_staking"] if plume else {}
    long = st.load_long()
    held = long[(long["project"] == "Plume") & (long["metric"] == spec.get("stake_metric"))] if not long.empty else long
    have = set(pd.to_datetime(held["date"]).dt.normalize()) if not held.empty else set()
    log.info("--seed plume_staking: BEFORE — %d day(s) of %s held", len(have), spec.get("stake_metric"))
    run_id = fetch.new_run_id()
    out = fetch.FetchOutput()
    t0 = time.monotonic()
    prior = st.latest_values()
    written = 0

    def flush():
        # CHECKPOINT (Jake, 2026-10-01): the days read so far go to the store at every progress
        # line, so an interrupted seed keeps them and resumes past them (`have`).
        nonlocal written
        frames = [validate_frame(f, prior, out) for f in out.frames]
        out.frames.clear()
        written += sum(st.upsert(f) for f in frames if f is not None and not f.empty)

    with Heartbeat():
        res = PlumeStaking().seed(plume, SEED_WINDOW_DAYS, out, have=have, flush=flush)
    flush()
    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
        if e.status != "ok":
            log.info("--seed plume_staking: %s — %s", e.status, e.message)
    if res["mechanism_start"]:
        for m in ("stake_metric", "apr_metric", "commission_metric", "net_apr_metric"):
            record_series_start("Plume", spec[m], res["mechanism_start"],
                                f"the live staking diamond {spec['address']} has no code before "
                                f"{res['mechanism_start']} (its deployment)")
    log.info("--seed plume_staking: AFTER (%.0fs) — %d day(s) read, %d row(s) stored; %s",
             time.monotonic() - t0, res["stored_days"], written,
             f"STOPPED at {res['stopped']} — earlier days are FORWARD-ONLY on this RPC" if res["stopped"]
             else f"series starts {res['mechanism_start']} (deployment)" if res["mechanism_start"]
             else f"the whole {SEED_WINDOW_DAYS} days were served")
    return 0


def read_pyth_stocks(st, log, run_id: str | None = None) -> int:
    """D7-1 (SPEC §19): Pyth's STOCK reads from the public Solana RPC, STORE ONLY (config.STORE_ONLY_PROJECTS) — every
    line dated today (UTC) with its slot in the source; a line that does not read stores nothing and is logged FAILED."""
    from fetch import pyth_stocks
    res = pyth_stocks.read()
    n = st.upsert(pyth_stocks.frame(res, fetch.today().date().isoformat()))
    for e in pyth_stocks.log_entries(res):
        (log.info if e.status == "ok" else log.warning)("PYTH STOCKS (store only): %s", e.message)
        if run_id:
            st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
    return 0 if n else 1


def seed_pyth_stocks(st, log) -> int:
    return read_pyth_stocks(st, log, fetch.new_run_id())


def no_fetch_asof(st, scope: list[dict]):
    """R40 (lane MISC, item 2): a --no-fetch build's as-of is the NEWEST day the store holds a circulating_supply
    reading for ANY in-scope project (never later than today, UTC) — not the wall clock. A rebuild run after midnight
    UTC and before that day's fetch was dated to a day nothing had been read for yet, so every 90-day net supply change
    read 'n/a — the circulating change does not cover every day of the window' (89 of 90 days). The newest day of ANY
    project, not the oldest of all: a project whose circulating stopped earlier still shows its own gap. A fetching run
    is unchanged (it reads today's rows, so this is today), as is the repo-dump build (it passes its pinned as-of).
    The same rule as a1_break_check's default ('the newest stored date'), on the one series every project reads daily.
    Returns (as-of, why)."""
    import pandas as pd                                     # noqa: PLC0415
    today = pd.Timestamp.now("UTC").tz_localize(None).normalize()
    names = {p["name"] for p in scope}
    days = [d for (proj, m), d in st.last_dates().items() if m == "circulating_supply" and proj in names and d]
    if not days:
        return today, "no circulating_supply row in scope: today (UTC)"
    newest = min(pd.Timestamp(str(max(days))[:10]).normalize(), today)
    if newest == today:
        return today, "today (UTC): today's circulating readings are stored"
    return newest, (f"the newest day any in-scope project has a circulating reading (today, {today.date()}, has none "
                    f"yet: this rebuild ran before today's fetch)")


def render_scope(args, log) -> list[dict]:
    """Which projects the workbook draws: the run's default scope (portfolio.txt, or --all) even when --project
    narrowed the FETCH (Round G 1.9). A --project name outside that scope is drawn too."""
    if not getattr(args, "project", None):
        return resolve_scope(args, log)
    import copy
    a2 = copy.copy(args)
    a2.project = None
    base = resolve_scope(a2, logging.getLogger("token_metrics.render_scope"))
    names = {p["name"] for p in base}
    return base + [config.PROJECT_BY_NAME[n] for n in args.project if n not in names]


def resolve_scope(args, log) -> list[dict]:
    """Which projects this run fetches. REFUSES on a name it does not recognise.

    A mistyped --project that silently fetched nothing would look identical to a run where every
    source had nothing to add, and the same is true of a typo in portfolio.txt — which is worse,
    because it persists. Both are reported with the list of valid names instead.
    """
    if args.project:
        unknown = [n for n in args.project if n not in config.PROJECT_BY_NAME]
        if unknown:
            raise SystemExit(
                f"unknown project name(s): {', '.join(unknown)}\n"
                f"Names are exact. Valid: {', '.join(p['name'] for p in config.PROJECTS)}")
        picked = [config.PROJECT_BY_NAME[n] for n in args.project]
        log.info("scope: %d project(s) named on the command line — %s",
                 len(picked), ", ".join(p["name"] for p in picked))
        return picked

    names, unknown = config.read_portfolio(PORTFOLIO_TXT)
    if unknown:
        # NOT FATAL, AND NOT IGNORED. A typo here would park a held asset, and a series that
        # stops collecting cannot be backfilled — CoinGecko serves total_supply as a current
        # value only. So the run widens rather than narrows, and says exactly what it could not
        # match.
        log.error("%s: %d name(s) not recognised and IGNORED — %s. Fetching every project this "
                  "run rather than risk parking a held asset on a typo. Valid names: %s",
                  PORTFOLIO_TXT.name, len(unknown), ", ".join(unknown),
                  ", ".join(p["name"] for p in config.PROJECTS))
        return list(config.PROJECTS)
    if args.all:
        log.info("scope: --all — every project (%d)", len(config.PROJECTS))
        return list(config.PROJECTS)
    if names:
        log.info("scope: %s — %d of %d projects (%s). Use --all for the rest.",
                 PORTFOLIO_TXT.name, len(names), len(config.PROJECTS), ", ".join(names))
        return [config.PROJECT_BY_NAME[n] for n in names]
    if args.portfolio:
        raise SystemExit(
            f"--portfolio needs {PORTFOLIO_TXT.name}, which does not exist (or is empty).\n"
            f"Create it with one project name per line — the held ones — and the default run "
            f"will use it. Names are exact:\n  "
            + "\n  ".join(p["name"] for p in config.PROJECTS))
    log.info("scope: every project (%d) — no %s on file",
             len(config.PROJECTS), PORTFOLIO_TXT.name)
    return list(config.PROJECTS)


def main(argv=None) -> int:
    args = parse_args(argv)
    # ON STDOUT (Round G 1.11): PowerShell 5.1 turns every stderr line under 2>&1 into a NativeCommandError
    logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger("token_metrics")
    # P2f-4: stop early, in one line, when the disk is too full to write the store and the workbooks (exit 74)
    import disk_guard
    if disk_guard.guard_or_code("token_metrics " + ("--no-fetch build" if args.no_fetch
                                                    else "--catch-up" if args.catch_up else "run"),
                                store_mod.DB_PATH, say=log.error):
        return disk_guard.EXIT_DISK
    # A HEARTBEAT LINE AT LEAST ONCE A MINUTE for the whole run, seeds and --no-fetch included (Jake's run
    # 2026-10-11: piped output showed nothing for 40+ minutes): the step, n/N, elapsed, ETA (progress.tick)
    import progress
    what = (f"--seed {args.seed}" if args.seed else "--no-fetch build" if args.no_fetch
            else "--catch-up" if args.catch_up else f"--build-run {args.build_run}" if args.build_run
            else "rerun (scoped)" if args.rerun_plan else "run")
    # ONE WRITER OF THE STORE, scheduled or by hand (R15.11, storelock.py): every mode takes it, the --no-fetch build
    # too (it writes). A live holder: one line, exit 76 (or wait --wait N minutes); a stale one is taken over.
    # Released however this ends. Under daily_run.ps1 the run is nested in the daily run's lock.
    import storelock
    try:
        with storelock.hold(f"token_metrics {what}", wait_min=args.wait, say=log.warning):
            # ONE WRITER ON metrics.db (Round G 1.8): a second run waits for the first, then exits 75 with a plain message
            from runlock import RunLock, RunLocked
            try:
                with RunLock(store_mod.DB_PATH, f"token_metrics {what}", say=log.warning):
                    with progress.Heartbeat(f"token_metrics {what}", say=log.info):
                        return _main(args, log)
            except RunLocked as e:
                log.error("%s", e.code)
                return 75
    except storelock.StoreHeld as e:
        log.error("%s", e.code)
        return storelock.EXIT_HELD


def run_catch_up(st, projects: list[dict], args, log, run_id: str | None = None):
    """P3-4: fetch.archive.catch_up inside THIS process's RunLock (it takes none itself — RunLock is not re-entrant and a
    second take in one process would wait on itself), logged one line per series that had missed days plus a summary.
    Never stops the run: an error is one WARNING line and today's tiers run as usual. Returns its result, or None."""
    from fetch import archive as ar
    budget_min, days = ar.catch_up_defaults()
    budget_min = budget_min if getattr(args, "budget_min", None) is None else args.budget_min
    days = days if getattr(args, "catch_up_days", None) is None else args.catch_up_days
    if budget_min <= 0 or days <= 0:
        log.info("CATCH-UP: off (budget %g min, %d day(s) a run)", budget_min, days)
        return None
    try:
        ar.load_env()
        # P4-Q6: every daily series' missing days in the cells' longest window; `tiers` says whether today's tiers run
        # after it (a plain run) or not (--catch-up alone) — the days only a tier reads back wait for the next plain run
        res = ar.catch_up(st, projects, budget_s=budget_min * 60, max_days=days,
                          tiers=not getattr(args, "catch_up", False))
    except Exception as e:  # noqa: BLE001 — the catch-up never stops a run
        from fetch.base import redact
        line = f"CATCH-UP: not run — {type(e).__name__}: {redact(e)[:300]}; today's tiers run as usual"
        log.warning("%s", line)
        if run_id:
            st.record_fetch(run_id, "catch_up", None, 0, "warn", line, 2)
        return None
    for level, line in res["lines"]:
        (log.warning if level == "warning" else log.info)("%s", line)
    # A4: the API series (CoinGecko) and the derived rows count too
    api = res.get("api") or {}
    if run_id and (res["gaps"] or api.get("gaps") or res.get("derived") or res.get("scan")):
        summary = res["lines"][-1]
        n = sum(len(v) for part in (res["filled"], api.get("filled") or {}, res.get("derived") or {})
                for v in part.values())
        st.record_fetch(run_id, "catch_up", None, n, "warn" if summary[0] == "warning" else "ok", summary[1], 2)
    return res


def _mark_stored(frame):
    """verify(key) for DailyChecks.commit: a key shaped <source>:<project>:<metric>[:…] whose metric and project are
    known is kept only when that series is in the frame written to the store; any other key is kept (G4 item 2)."""
    pairs = set() if frame is None or frame.empty else set(map(tuple, frame[["project", "metric"]].drop_duplicates()
                                                              .to_numpy()))

    def verify(key: str) -> bool:
        parts = str(key).split(":")
        if len(parts) >= 3 and parts[1] in config.PROJECT_BY_NAME and parts[2] in config.METRICS:
            return (parts[1], parts[2]) in pairs
        return True
    return verify


def restatement_lines(st, frame) -> list[tuple[str, str]]:
    """D5-0: per series of the DefiLlama fee family (config.DEFILLAMA_REREAD_METRICS, source `defillama`) and calendar
    quarter, the incoming rows against the stored rows on the same days; a quarter whose sum moves more than
    config.RESTATEMENT_LOG_PCT gives (project, "RESTATED BY THE SOURCE: <project> <metric> <quarter>: stored X → now Y (±z%)")."""
    import pandas as pd
    if frame is None or frame.empty:
        return []
    # R44 C11: plus the series named in config.DEFILLAMA_REREAD_SERIES, compared against rows of their own source
    f = frame[[config.defillama_reread(p, m, s) for p, m, s in
               zip(frame["project"], frame["metric"], frame["source"].astype(str))]]
    lines = []
    for (proj, metric, src), g in f.groupby(["project", "metric", "source"]):
        rows = st.conn.execute("SELECT substr(date, 1, 10), value FROM metrics WHERE project=? AND metric=? AND "
                               "source=?", (proj, metric, str(src))).fetchall()
        if not rows:
            continue
        old = pd.Series({pd.Timestamp(d): float(v) for d, v in rows})
        new = (g.assign(date=pd.to_datetime(g["date"]).dt.normalize()).drop_duplicates("date", keep="last")
               .set_index("date")["value"].astype(float))
        both = old.index.intersection(new.index)
        if both.empty:
            continue
        q = pd.DataFrame({"old": old[both], "new": new[both]})
        for per, r in q.groupby(q.index.to_period("Q")).sum().iterrows():
            if r["new"] == r["old"]:
                continue
            pct = (r["new"] / r["old"] - 1) * 100 if r["old"] else float("inf")
            if abs(pct) > float(config.RESTATEMENT_LOG_PCT):
                lines.append((proj, f"RESTATED BY THE SOURCE: {proj} {metric} {per}: stored {r['old']:,.0f} → now "
                             f"{r['new']:,.0f} ({pct:+.1f}%) — DefiLlama's current figure is stored (SPEC D5-0)"))
    return lines


def _short_source(src: str) -> str:
    """A summed source names every component; in a log line its count stands in for the list (P2b-2: 27 wallet keys a
    row, 450 rows). Other sources are shown whole."""
    src = str(src)
    i, j = src.find("sum("), src.rfind(")")
    if i < 0 or j < i or len(src) <= 120:
        return src
    return f"{src[:i]}sum({len([x for x in src[i + 4:j].split('+') if x])} components){src[j + 1:]}"


def apply_run_cleanups(st, run_id: str, log) -> list[str]:
    """config.RUN_CLEANUPS (G14 1): delete exactly the rows each declared one-off names, logging every row removed —
    console and Run Log. Returns the lines logged. A second run finds nothing to remove."""
    from fetch.logcache import DailyChecks
    lines = []
    for c in config.RUN_CLEANUPS:
        for proj in c["projects"]:
            mark = f"cleanup:{c['id']}:{c['metric']}"
            if c.get("once"):
                # D3-5: ONCE — every row of exactly that source, removed on the first run that carries the declaration
                # (the series is then re-read from its new basis under the same label, which must never be removed
                # again): skipped while fetch_status holds this clean-up's marker for the project
                if st.conn.execute("SELECT 1 FROM fetch_status WHERE source=? AND project=?",
                                   (mark, proj)).fetchone():
                    continue
                q = ("FROM metrics WHERE project=? AND metric=? AND source=?", (proj, c["metric"], c.get("source")))
                if c.get("superseded_by") == "restatement":
                    # P2b-2: every row a declared restatement replaces (config.restatement_superseded: dated before the
                    # current point's first day, read from another point) — whatever its source variant (archive,
                    # live, PARTIAL). Selected here, deleted below by its exact key and source.
                    r = config.restatement(proj, c["metric"]) or {}
                    q = ("FROM metrics WHERE project=? AND metric=? AND substr(date, 1, 10)<?",
                         (proj, c["metric"], str(r.get("before") or "")))
                if c.get("dates"):              # D6-5: once, on exactly these days
                    q = (q[0] + f" AND substr(date, 1, 10) IN ({','.join('?' * len(c['dates']))})",
                         q[1] + tuple(c["dates"]))
            elif c.get("repeat") and c.get("not_current_set"):
                # PR4D.3: EVERY RUN, a switch leg's rows read on another wallet set than the config serves it from now
                # (config.current_set_point) — selected here, filtered and deleted by exact key below; the catch-up
                # refills those days on the current set in the same run
                q = ("FROM metrics WHERE project=? AND metric=?", (proj, c["metric"]))
            elif c.get("repeat") and c.get("superseded_by") == "restatement":
                # P2d-1: EVERY RUN, any row of the series on another set, whatever its date (filtered below by
                # config.restatement_superseded) — the rows the once-only pass left beside the current set
                q = ("FROM metrics WHERE project=? AND metric=?", (proj, c["metric"]))
            elif c.get("orphan_delta_of"):
                # G15 2: a differenced row dated a day its stock holds no reading
                q = ("FROM metrics WHERE project=? AND metric=? AND source LIKE '%:delta%' AND substr(date, 1, 10) "
                     "NOT IN (SELECT substr(date, 1, 10) FROM metrics WHERE project=? AND metric=?)",
                     (proj, c["metric"], proj, c["orphan_delta_of"]))
            elif c.get("from") == "handover":
                # G15 1c: every row of that source dated on or after the series' declared handover
                since = str((config.declared_handover(proj, c["metric"]) or {}).get("declared") or "")[:10]
                if not since:
                    continue
                q = ("FROM metrics WHERE project=? AND metric=? AND substr(date, 1, 10)>=? AND "
                     "(source=? OR source LIKE ?)", (proj, c["metric"], since, c["source"], c["source"] + ":%"))
            elif c.get("every_row"):
                # G18-2: every row a retired reader stored (its whole method withdrawn), whatever its date or value
                q = ("FROM metrics WHERE project=? AND metric=? AND (source=? OR source LIKE ?)",
                     (proj, c["metric"], c["source"], c["source"] + ":%"))
            elif c.get("value") is not None:
                # G17-1b: every row of that source holding exactly this value, whatever its date (a 0 never a reading)
                q = ("FROM metrics WHERE project=? AND metric=? AND value=? AND (source=? OR source LIKE ?)",
                     (proj, c["metric"], float(c["value"]), c["source"], c["source"] + ":%"))
            else:
                q = ("FROM metrics WHERE project=? AND metric=? AND substr(date, 1, 10)=? AND source=?",
                     (proj, c["metric"], c["date"], c["source"]))
            rows = st.conn.execute("SELECT date, value, source " + q[0], q[1]).fetchall()
            if c.get("stale_value") is not None:
                # R30: remove a row only while it still holds the STALE value it was declared for (within stale_tol,
                # relative) — a re-read value on the same day and source is never removed again
                sv, tol = float(c["stale_value"]), float(c.get("stale_tol", 0.01))
                rows = [r for r in rows if r[1] is not None and abs(float(r[1]) - sv) <= tol * abs(sv)]
            restating = c.get("superseded_by") == "restatement" or bool(c.get("not_current_set"))
            if c.get("not_current_set"):
                rows = [r for r in rows if not config.on_current_set(proj, c["metric"], r[2])]
            elif restating:
                rows = [r for r in rows if config.restatement_superseded(proj, c["metric"], r[0], r[2])]
            if c.get("once"):
                # the marker is recorded whatever was found (a store with no such row never needs it); a line is
                # returned only when rows go — each of them is logged below as every clean-up's are
                what = (c.get("source") if not restating else
                        f"every point but {(config.restatement(proj, c['metric']) or {}).get('point_label', 'the current')} "
                        f"dated before {(config.restatement(proj, c['metric']) or {}).get('before')}")
                done = (f"CLEAN-UP {c['id']}: applied once — {len(rows)} row(s) of {proj} / {c['metric']} from "
                        f"{what} removed — {c['why']}")
                (log.warning if rows else log.info)("%s", done)
                if rows:
                    lines.append(done)
                st.record_fetch(run_id, mark, proj, len(rows), "ok", done)
            if restating and c.get("repeat") and rows:
                done = (f"CLEAN-UP {c['id']}: {len(rows)} row(s) of {proj} / {c['metric']} on another set "
                        f"({_short_source(rows[0][2])}{', …' if len(rows) > 1 else ''}) removed — {c['why']}")
                log.warning("%s", done)
                lines.append(done)
            if not rows:
                continue
            if restating:
                # exactly the rows selected — by key AND source, so a row re-written since the SELECT is never touched
                st.conn.executemany("DELETE FROM metrics WHERE project=? AND metric=? AND date=? AND source=?",
                                    [(proj, c["metric"], d, src) for d, _v, src in rows])
            else:
                st.conn.execute("DELETE " + q[0], q[1])
            # D2-7: THE REMOVED SERIES IS RE-READ THIS RUN — its daily read marks go with its rows (Jake's 17:37 run of
            # 2026-10-26: D1-1 removed Near's rows and the DefiLlama tier then skipped Near as "read complete earlier
            # today")
            for src in sorted({r[2] for r in rows}):
                for k in DailyChecks().forget_series(proj, c["metric"], src):
                    line = f"CLEAN-UP {c['id']}: daily read mark {k} cleared — {proj} / {c['metric']} is re-read this run"
                    log.warning("%s", line)
                    lines.append(line)
            for d, v, src in rows:
                shown = _short_source(src) if restating else src
                line = (f"CLEAN-UP {c['id']}: removed {proj} / {c['metric']} {str(d)[:10]} from {shown} "
                        f"({float(v):,.2f}) — {c['why']}")
                log.warning("%s", line)
                st.record_fetch(run_id, f"cleanup:{c['id']}", proj, 1, "ok", line)
                lines.append(line)
    st.conn.commit()
    return lines


def _alchemy_report(log, what: str):
    """Log what this process asked of Alchemy and the month so far (fetch/alchemy_usage.py); (line, level)."""
    from fetch import alchemy_usage
    line, level = alchemy_usage.report(fetch.today().strftime("%Y-%m"))
    (log.warning if level else log.info)("%s (%s)%s", line, what, f" — {level}: the month is near the Free plan's "
                                                                   f"allowance" if level else "")
    # PER-HOST RPC TIMING (Round G6 item 0c): saved for the next run's chain-tier endpoint order (fetch.chain)
    from fetch.chain import rpc_latency_report
    for ln in rpc_latency_report():
        log.info("%s (%s)", ln, what)
    return line, level


def _main(args, log) -> int:
    load_dotenv(ROOT / ".env")
    # NO KEY IN ANY LOG LINE OR PRINT (2026-09-29): after .env, so its values are known secrets.
    from fetch.base import install_redaction
    install_redaction()
    # ONE ALCHEMY KEY, CHECKED BEFORE ANYTHING READS (Round G3 item 12): a malformed ALCHEMY_API_KEY stops the run here,
    # loudly, and the message never contains the value
    from fetch.chain import alchemy_key_problem
    problem = alchemy_key_problem()
    if problem:
        log.error("%s Fix .env (RUNBOOK 11cd) and run again.", problem)
        return 2

    st = store_mod.Store(store_mod.DB_PATH)

    if args.seed:
        rc = {"nearblocks": seed_nearblocks, "geodnet": seed_geodnet,
              "plume_staking": seed_plume_staking, "hl_candles": seed_hl_candles,
              "plume_settlement": lambda st_, log_: seed_plume_settlement(st_, log_, args.plume_native_from,
                                                                          args.plume_native_cap),
              "near_bigquery": seed_near_bigquery,
              "chainlink_fees": seed_chainlink_fees, "pendle_gauges": seed_pendle_gauges,
              "aero_epochs": seed_aero_epochs, "burn_history": seed_burn_history,
              "hyperevm_burn": lambda st_, log_: seed_hyperevm_burn(st_, log_, args.seed_days),
              "katana_claims": seed_katana_claims, "morpho_base_claims": seed_morpho_base_claims,
              "plume_payouts": seed_plume_payouts, "pendle_berachain": seed_pendle_berachain,
              "eth_p2p_validation": seed_eth_p2p_validation, "uni_retro_burn": seed_uni_retro_burn,
              "ccip_value": lambda st_, log_: seed_ccip_value(st_, log_, args.dates), "aero_subsidy": seed_aero_subsidy,
              "aero_buyback": seed_aero_buyback, "aero_managed_locks": seed_aero_managed_locks,
              "mev_relays": lambda st_, log_: seed_mev_relays(st_, log_, args.seed_days),
              "pyth_stocks": seed_pyth_stocks, "tokenjar": seed_tokenjar}[args.seed](st, log)
        st.close()
        # SEEDS COUNT TOO (Round G4 item 6): the run's Alchemy usage and the month's total include every seed
        _alchemy_report(log, f"--seed {args.seed}")
        return rc

    # ===== BUILD ONLY. =====
    # Every display rule in this project is READ-TIME — the confidence bands, the withheld
    # mechanisms, the labels, the window arithmetic — so all of them are worked on against the
    # store as it stands. Refetching to see a label change is a day's politeness budget spent on
    # free endpoints for nothing, and the standing rule is one run a day.
    if args.no_fetch:
        # THE SAME SCOPE AS A FETCHING RUN. --no-fetch is how every read-time change is checked,
        # so a build that quietly widened to 30 projects would show a workbook nobody is going to
        # get from a real run.
        scope = render_scope(args, log)
        log.info("--no-fetch: rebuilding %s from the store, fetching nothing (%d project(s))",
                 WORKBOOK.name, len(scope))
        asof, why = no_fetch_asof(st, scope)
        log.info("--no-fetch: as-of %s — %s", asof.date(), why)
        prime = _start_prime(args, log)
        build_workbook(st, AUDIT_WORKBOOK, asof=asof, only=[p["name"] for p in scope], reader_path=WORKBOOK)
        _finish_prime(prime, log)
        log.info("wrote %s and %s%s", WORKBOOK, AUDIT_WORKBOOK, _reader_note())
        _highlights_report(log)
        st.close()
        return 0

    # ===== THE DEFERRED BUILD (R44 SP). ===== A run that ended with NETWORK-WIDE TROUBLE under --defer-build-on-trouble
    # left its build to the rerun; when no rerun built (the run budget, or the rerun failed), daily_run.ps1 builds it
    # here exactly as that run would have: its run id (its Run Log, gaps and review), the default scope, as of today.
    if args.build_run:
        rendered = render_scope(args, log)
        prime = _start_prime(args, log)
        build_workbook(st, AUDIT_WORKBOOK, run_id=args.build_run, only=[p["name"] for p in rendered],
                       reader_path=WORKBOOK)
        _finish_prime(prime, log)
        log.info("wrote %s (the reader) and %s (every working column) for run %s — %d project(s) rendered from the "
                 "store%s", WORKBOOK, AUDIT_WORKBOOK.name, args.build_run, len(rendered), _reader_note())
        import build_workbook as _bw                       # noqa: PLC0415
        for line in _bw.SCOREBOARD_LINES:
            log.info("%s", line)
        _highlights_report(log)
        st.close()
        return 0

    # ===== CATCH-UP ONLY (P3-4). ===== The days missed since each daily on-chain series' last stored day, nothing
    # else: no tier, no clean-up, no workbook (rebuild with --no-fetch; Jake's order is --catch-up, then
    # --no-fetch).
    if args.catch_up:
        from fetch import alchemy_usage
        alchemy_usage.reset()
        run_catch_up(st, resolve_scope(args, log), args, log)
        st.close()
        _alchemy_report(log, "--catch-up")
        return 0

    projects = resolve_scope(args, log)
    # R44 SP: THE SCOPED RERUN reads again only the tiers its plan names and replays the rest of that run's output
    plan = load_rerun_plan(args.rerun_plan, projects, log) if args.rerun_plan else None
    run_id = fetch.new_run_id()
    apply_run_cleanups(st, run_id, log)     # G14 1: declared one-offs (config.RUN_CLEANUPS), each row logged
    # G16 1: the series whose yesterday is provisional — declared, or read low on >= 2 days in this store's history
    config.set_provisional_from_store(store_mod.low_read_days(st.conn, config.PROVIDERS_WITH_INCOMPLETE_CURRENT_PERIOD,
                                                              config.PROVISIONAL_LOW_READ_RATIO))
    _listed = config.provisional_series()
    _line = (f"PROVISIONAL LIST (G16 1): {len(_listed)} series whose latest day waits for a re-read — "
             + "; ".join(f"{p} / {m}" for p, m in sorted(_listed)))
    log.info("%s", _line)
    st.record_fetch(run_id, "provisional_list", None, len(_listed), "ok", _line, None)
    # WHICH KEYS THIS RUN HAS (Round G3 item 13): presence only, never a value; a read skipped for an absent key is a
    # CONFIG gap (python check_offline_items.py env_keys says what each absence disables)
    log.info("%s", config.env_keys_line())
    from fetch import alchemy_usage
    alchemy_usage.reset()
    # P3-4 CATCH-UP, BEFORE TODAY'S TIERS: the days missed since each daily on-chain series' last stored day, read at
    # each day's first block (budgeted, resumable), so today's deltas difference yesterday's reading and the days
    # between runs are not left as holes. After the clean-ups (no old-set row stands beside a day it writes) and inside
    # this run's lock. Its Alchemy calls count in this run's usage line.
    caught = run_catch_up(st, projects, args, log, run_id)
    # P4-Q6: the API series' owed days a tier reads back from its own history (window() keeps them this run)
    tier_owed = dict((caught or {}).get("tier_owed") or {})
    fetch.base.set_catch_up_owed(tier_owed)
    first_run = st.is_empty()
    window = None if first_run else REFETCH_WINDOW_DAYS
    log.info("run %s — %s", run_id, "FIRST RUN: full backfill" if first_run else f"incremental, trailing {window}d re-fetch")

    # Manual overrides load LAST into the store, but the Gap Report needs to know what they
    # cover before the gap detector runs, so read the file's keys up front.
    try:
        n_manual = st.load_overrides_csv(OVERRIDES_CSV)
        manual_keys = set(
            st.conn.execute("SELECT DISTINCT project, metric FROM manual_overrides").fetchall()
        )
        st.record_fetch(run_id, "manual", None, n_manual, "ok", f"{OVERRIDES_CSV.name}: {n_manual} overrides loaded")
    except Exception as e:  # noqa: BLE001
        n_manual, manual_keys = 0, set()
        st.record_fetch(run_id, "manual", None, 0, "failed", f"{OVERRIDES_CSV.name}: {e}")
        log.error("manual overrides failed: %s", e)

    # The change-threshold check compares against the newest figure of any date.
    prior_values = st.latest_values()
    # P5-1.6: and the date and source of each of those rows, so a [span=Nd] prior is compared per day and a same-date
    # prior (a second run today) is not compared at all
    prior_meta = st.latest_rows()
    # DIFFERENCING is different: its inputs must come from an EARLIER DAY. Two runs on one day
    # write to the same (date, project, metric) key, so a same-day prior makes the second run
    # overwrite the first's correct flow with a dust delta — which is exactly what happened to
    # PancakeSwap's 59,857,159.01 burn. Anchoring on the last earlier-dated row makes a same-day
    # re-run recompute the identical answer instead of destroying it.
    today_key = fetch.today().date().isoformat()
    before = st.values_before(today_key)
    prior_values_for_delta = {k: v[0] for k, v in before.items()}
    prior_dates = {k: v[1] for k, v in before.items()}
    prior_sources = {k: v[2] for k, v in before.items()}
    has_history = {k for k, _ in prior_values.items()}
    # ENDPOINTS THE STORE HAS WATCHED 404 WITHOUT EVER WORKING. Not called this run, retried
    # automatically once 14 days pass without an attempt. Derived from fetch_status rather than
    # declared in config: a hand-maintained list of absent resources goes stale against reality
    # and nothing reconciles it back.
    absent = st.known_absent() | st.declared_absent(projects)
    if absent:
        log.info("%d source/project pair(s) are KNOWN ABSENT and will not be called: %s",
                 len(absent), ", ".join(f"{s}/{p}" for s, p in sorted(absent)))

    # ===== HISTORY SHORTER THAN THE SOURCE'S: RE-READ A YEAR. 2026-09-28. =====
    backfill = set()
    if not first_run:
        from fetch import backfill as bf
        backfill, why = bf.plan(projects, st.first_dates())
        if why:
            log.info("backfill: %d series shorter than %d days are re-read over the full year "
                     "this run — %s", len(why), fetch.base.BACKFILL_DAYS, "; ".join(why))

    started = time.monotonic()
    # DAILY MARKS WAIT FOR THE STORE (Round G3 item 5): buffered now, written only once the upsert below succeeds
    from fetch.logcache import DailyChecks
    # A CHANGED ADAPTER READS AGAIN TODAY (Round G7 item 11): its "read today already" marks are cleared first
    try:
        fetch.refresh_changed_adapters(say=lambda m: log.info("%s", m))
    except Exception as e:  # noqa: BLE001 — the check must never stop a run
        log.warning("adapter-version check not run: %s", e)
    DailyChecks.defer()
    out = fetch.fetch_all(
        projects, window,
        backfill=backfill,
        prior_values=prior_values,
        prior_values_for_delta=prior_values_for_delta,
        prior_dates=prior_dates,
        prior_sources=prior_sources,
        prior_meta=prior_meta,
        has_history=has_history,
        last_dates=st.last_dates(),
        known_absent=absent,
        manual_keys=manual_keys,
        # THE STORE'S OWN HISTORY, for the level-break check. Every other check works on what
        # just arrived; a level break is in the shape of the last month, which is why none of
        # them could see Morpho's source change after the day it happened.
        stored_long=st.load_long(),
        # R44 SP: a scoped rerun runs the plan's tiers and replays the rest; every run keeps each tier's own output
        # for a plan, should this run end with network-wide trouble
        sources=plan["rerun"] if plan else None,
        replay=plan["replay"] if plan else None,
        keep_tier_outputs=True,
    )

    fetch.base.set_catch_up_owed({})
    if tier_owed:
        # P4-Q6: the read-back days are written only where no row is held (never an overwrite)
        from fetch import archive as _ar
        out.frames = [_ar.tier_fill_guard(st, out.frame(), tier_owed, window, backfill)]
    # D5-0: what the source restated, said before it overwrites the stored days (the store then follows the source)
    for proj, line in restatement_lines(st, out.frame()):
        log.warning("%s", line)
        st.record_fetch(run_id, "restated:defillama", proj, 0, "ok", line)
    written = st.upsert(out.frame())
    log.info("upserted %d rows", written)
    if tier_owed:
        from fetch import archive as _ar
        tl = _ar.tier_fill_line(st, tier_owed)
        if tl:
            (log.warning if tl[0] == "warning" else log.info)("%s", tl[1])
            st.record_fetch(run_id, "catch_up", None, 0, "warn" if tl[0] == "warning" else "ok", tl[1], 2)
    # D7-1: Pyth's STOCK reads, store only — never a reason to stop the run
    try:
        read_pyth_stocks(st, log, run_id)
    except Exception as e:  # noqa: BLE001
        log.warning("PYTH STOCKS (store only): not read — %s", e)
        st.record_fetch(run_id, "pyth_stocks", config.PYTH_STOCKS["project"], 0, "failed", f"not read — {e}", 2)
    marks_now = DailyChecks.pending()                     # R44 SP: which tier set which mark, for a rerun plan
    log.info("daily checks: %d mark(s) written after the store write (none from an abandoned tier)",
             DailyChecks.commit(verify=_mark_stored(out.frame())))
    if DailyChecks.last_dropped:
        # A MARK WITHOUT ITS ROWS IS NOT KEPT (Round G4 item 2): Aerodrome's filing_managed_lock_tokens read "read today
        # already" while no row of it reached the store, so circulating_supply_onchain stopped at 2026-10-14
        log.warning("daily checks NOT kept (their series did not reach the store this run; read again next run): %s",
                    ", ".join(DailyChecks.last_dropped))
    # WHAT THIS RUN ASKED OF ALCHEMY, AND THE MONTH SO FAR (Round G3 item 10): WARN at 80% of the Free plan's CU, a
    # FAILED line at 95% — before the allowance runs out, not after
    line, level = _alchemy_report(log, "run")
    if level:
        from fetch.base import LogEntry
        out.log.append(LogEntry("alchemy_usage", None, 0, "failed" if level == "FAIL" else "warn", line, 2))
    if backfill:
        frame = out.frame()
        answered = (set(map(tuple, frame[["project", "metric"]].drop_duplicates().values))
                    if not frame.empty else set())
        bf.record(backfill, st.first_dates(), answered)

    for e in out.log:
        st.record_fetch(run_id, e.source, e.project, e.rows, e.status, e.message, e.tier)
    n_review = st.record_review(run_id, out.review)
    n_gaps = st.record_gaps(run_id, out.gaps)
    n_staged = st.record_staging(run_id, out.staged)

    # ===== WHERE THE TIME WENT, PER TIER. =====
    # Not a profile and not trying to be: it answers the one question that decides what to do
    # about a slow run — which TIER is slow. A tier-2 run is contract reads over public RPC and a
    # tier-4 run is Dune; they have nothing in common and the remedy for one does nothing for the
    # other. The row count beside the time is what separates "slow" from "doing a lot".
    elapsed = time.monotonic() - started
    # ===== ACTION FIRST (Jake's run 2026-10-06 11:01): what needs a human goes at the TOP of the summary.
    banner = []
    for line in run_banner(out.log):
        banner.append(line)
        log.warning(line)
    trouble = any("NETWORK-WIDE TROUBLE" in line for line in banner)
    if trouble:
        # R44 SP: what a rerun must read again, and the rest of this run's output to replay (logs/rerun/<run id>.pkl)
        for line in write_rerun_plan(out, run_id, projects, marks_now, DailyChecks.last_dropped, log):
            log.warning("%s", line)
    # FAILED / WARN / SKIPPED-BY-DESIGN (Jake, 2026-10-11): one classifier (fetch.base.run_class) for every count,
    # so "FAILED … LAG GREW … stored" is a WARN and a robots.txt rule obeyed is a skip, not a failure
    from fetch.base import run_class
    rows_by_source, cls_by_source = {}, {}
    for e in out.log:
        rows_by_source[e.source] = rows_by_source.get(e.source, 0) + int(e.rows or 0)
        c = cls_by_source.setdefault(e.source, {"FAILED": 0, "WARN": 0, "SKIPPED": 0, "OK": 0, "UNCONFIGURED": 0})
        c[run_class(e)] += 1
    log.info("fetch took %.1fs across %d project(s):", elapsed, len(projects))
    for t in sorted(out.timings, key=lambda x: -x["seconds"]):
        src = t["source"]
        c = cls_by_source.get(src) or {}
        log.info("    tier %-3s %-16s %7.1fs  %6d rows  %d FAILED  %d WARN  %d SKIPPED-by-design",
                 t["tier"], src, t["seconds"], t.get("rows", rows_by_source.get(src, 0)),
                 t.get("failed", c.get("FAILED", 0)), t.get("warned", c.get("WARN", 0)),
                 t.get("skipped", c.get("SKIPPED", 0)))
    # SLOWEST FIRST, and the slowest line is the answer. A source taking minutes and returning
    # nothing is the most useful row in a slow run's log, and a rows-only summary cannot show it.

    failures = [e for e in out.log if run_class(e) == "FAILED"]
    warns = [e for e in out.log if run_class(e) == "WARN"]
    skips = [e for e in out.log if run_class(e) == "SKIPPED"]
    log.info("run summary: %d rows | %d FAILED | %d WARN | %d SKIPPED-by-design | %d review items "
             "| %d gaps | %d manual overrides | %d staged (captured, used by nothing)",
             written, len(failures), len(warns), len(skips), n_review, n_gaps, n_manual, n_staged)
    if failures:
        log.warning("%d FAILED — real fetch failures; see the Run Log tab", len(failures))
    for e in warns:
        log.warning("    WARN  tier %s  %s / %s — %s", e.tier, e.source, e.project, e.message[:300])
    # ACTION NEEDED (probes6 4, Jake 2026-10-02): an expired Google login stops every NEAR BigQuery read;
    # say what to run at the end of the run, not only in the Run Log.
    for e in out.log:
        if e.source == "near_bigquery" and ("gcloud auth application-default login" in e.message
                                            or e.message.startswith("REMINDER:")):
            log.warning("ACTION NEEDED — %s: %s", e.project, e.message)
    # A skip is not a success. It produces no error, no failure and no gap, so without this it
    # reads exactly like a source that ran and had nothing to add — which is how a backfill that
    # never executed gets reported as one that worked.
    if skips:
        log.warning("%d source/metric pair(s) were SKIPPED (by design) and fetched nothing:", len(skips))
        for e in skips:
            log.warning("    SKIPPED  tier %s  %s / %s — %s", e.tier, e.source, e.project, e.message)
    if n_gaps:
        log.warning("%d unresolved metrics — see the Gap Report tab, it is the to-do list", n_gaps)

    # THE WORKBOOK IS THE WHOLE PORTFOLIO (Round G 1.9; was "drawn at the scope that was fetched"): `--project X`
    # fetches X only, and the workbook is still every project of the run's default scope (portfolio.txt, or --all),
    # drawn from the store — Jake's `--project Ether.fi` run wrote a one-project workbook ("1 project(s) rendered of
    # 30"). Each cell's as-of date and freshness marking say which values this run touched.
    rendered = render_scope(args, log)
    if trouble and args.defer_build_on_trouble:
        # R44 SP: "then rebuild once" — the rerun builds; daily_run.ps1 runs --build-run when no rerun built
        log.warning("BUILD DEFERRED for run %s: the run ended with trouble on the network - the rerun builds the "
                    "workbook once; if no rerun builds it, `python token_metrics.py --build-run %s` builds it as this "
                    "run would have", run_id, run_id)
        st.close()
        return 0
    prime = _start_prime(args, log)
    build_workbook(st, AUDIT_WORKBOOK, run_id=run_id, only=[p["name"] for p in rendered], reader_path=WORKBOOK)
    _finish_prime(prime, log)
    log.info("wrote %s (the reader) and %s (every working column) — %d project(s) fetched, %d rendered from the "
             "store%s%s", WORKBOOK, AUDIT_WORKBOOK.name, len(projects), len(rendered),
             "" if len(rendered) == len(config.PROJECTS)
             else f" (the default scope; {len(config.PROJECTS)} configured, --all draws every one)", _reader_note())
    # THE SCOREBOARD AFTER EVERY FULL RUN (G4 7f): the same per-project line the Run Log tab and Coverage open with
    import build_workbook as _bw                           # noqa: PLC0415
    for line in _bw.SCOREBOARD_LINES:
        log.info("%s", line)
    _highlights_report(log)
    st.close()
    return 0


def _highlights_report(log) -> None:
    """P2g / P4-Q8: the reader's Highlights cards with their displayed values, at the end of the run (so they can be
    read in PowerShell) - or, when fewer than reader_layout.MIN_CARDS render, a warning that the floor was not met and
    the tab shows the statement instead of cards."""
    import reader_layout                                   # noqa: PLC0415
    last = reader_layout.LAST
    if not last:
        return
    reader_layout.print_report(WORKBOOK)
    if not last.get("floor_met", True):
        log.warning("HIGHLIGHTS FLOOR NOT MET: %d of 9 card(s) rendered (%s), %d needed - %s is written; its "
                    "Highlights tab shows no card, only the statement and each unmet condition",
                    len(last.get("rendered", [])), ", ".join(last.get("rendered", [])) or "none",
                    reader_layout.MIN_CARDS, WORKBOOK.name)


def _reader_note() -> str:
    """P1: the reader's one line — or its error, loudly (the reader file then says it was not built)."""
    import build_workbook as _bw                           # noqa: PLC0415
    st = _bw.READER_STATS
    if st.get("error"):
        return f" — READER NOT BUILT: {st['error']} (token_metrics.xlsx says so; every figure is on the audit file)"
    if not st:
        return ""
    return (f" — reader: {', '.join(st.get('tabs', []))}; {sum(st.get('numbers', {}).values()):,} number cells, "
            f"{sum(st.get('codes', {}).values()):,} codes, {st.get('failed', 0)} formula(s) unevaluated")


NETWORK_SIGNS = ("timed out", "timeout", "connection", "could not connect", "couldn't connect", "refused",
                 "reset by peer", "temporarily unavailable", "max retries", "nameresolution", "name resolution",
                 "failed to resolve", "502", "503", "504", "remote end closed", "remotedisconnected")
NETWORK_WIDE_MIN_SOURCES = 4


def network_trouble(e) -> bool:
    """A failed entry that counts towards NETWORK-WIDE TROUBLE: a tier timeout that was not CAUSE: CODE / THROTTLED, or
    a failure whose message carries a network sign (NETWORK_SIGNS). run_banner and the rerun plan both use it."""
    if e.status != "failed":
        return False
    m = e.message.lower()
    if "tier timed out" in m and ("cause: code" in m or "cause: throttled" in m):
        return False
    return "tier timed out" in m or any(k in m for k in NETWORK_SIGNS)


def run_banner(log_entries) -> list[str]:
    """The lines that need Jake BEFORE anything else in the run summary (2026-10-06):

    1. NEAR's Google login expired — his org's policy forces re-authentication about daily — with the two
       gcloud lines to paste.
    2. FAILURES THAT LOOK NETWORK-WIDE: when sources on at least NETWORK_WIDE_MIN_SOURCES different
       adapters timed out or could not connect in one run, it is said plainly — likely the connection, so
       rerun — rather than left as N unrelated-looking failures. A tier that times out keeps what it had
       already produced, and the store is only ever upserted, so earlier values stand either way."""
    out = []
    reauth = [e for e in log_entries if e.source == "near_bigquery" and e.status == "failed"
              and "re-authentication" in e.message.lower()]
    if reauth:
        proj = (config.PROJECT_BY_NAME.get("Near") or {}).get("near_bigquery", {}).get("project", "near-data-510309")
        out += ["=" * 78,
                "ACTION NEEDED — NEAR BigQuery: Google login expired (your org forces re-auth about daily). Paste:",
                "    gcloud auth application-default login",
                f"    gcloud auth application-default set-quota-project {proj}",
                "  then rerun. Every NEAR BigQuery read was skipped this run; stored values stand."]
    net, work = {}, {}
    for e in log_entries:
        if e.status != "failed":
            continue
        m = e.message.lower()
        # D4-2c: a timeout whose own calls all answered (CAUSE: CODE) or that waited on 429s (CAUSE: THROTTLED) is not the
        # network — it is listed apart and never counted towards NETWORK-WIDE TROUBLE
        if "tier timed out" in m and ("cause: code" in m or "cause: throttled" in m):
            work.setdefault(e.source, "THROTTLED" if "cause: throttled" in m else "CODE")
            continue
        if network_trouble(e):
            net.setdefault(e.source, e.message)
    if work:
        out += ["=" * 78,
                f"TIMED OUT, NOT THE NETWORK — {len(work)} source(s) whose calls all answered: "
                + ", ".join(f"{k} ({v})" for k, v in sorted(work.items())) + ".",
                "  CODE: the work did not fit the budget; THROTTLED: the server's rate limit. A rerun does not fix "
                "either — see each source's TIER TIMED OUT line (CAUSE)."]
    if len(net) >= NETWORK_WIDE_MIN_SOURCES:
        out += ["=" * 78,
                f"NETWORK-WIDE TROUBLE — {len(net)} sources timed out or could not connect this run: "
                f"{', '.join(sorted(net))}.",
                "  That pattern is usually the connection, not the sources: RERUN when the network is steady. "
                "Stored values stand — a timed-out tier keeps what it read and nothing is deleted."]
    if out:
        out.append("=" * 78)
    return out




# ===== THE SCOPED RERUN (R44 SP, Jake 2026-12-08). =====
# "The rerun: re-read only the sources that had the trouble, not the whole run, then rebuild once. Same stored result as a
# full rerun." A full rerun the same day runs every tier again. What each tier then does:
#   * a tier with NETWORK TROUBLE, one that TIMED OUT, one with a FAILED read, or one whose daily mark was not kept: reads
#     again - so the scoped rerun runs exactly these tiers again (the plan's `rerun`);
#   * any other tier: its once-a-day reads find this morning's marks (fetch.logcache.DailyChecks, committed only after
#     their rows reached the store) and read nothing; its every-run reads read the same source again and hand back the
#     rows this run already stored. The scoped rerun does not call it: it REPLAYS this run's output of the tier, less the
#     rows of the series its committed marks cover (the reads a same-day rerun skips), so the validation, the collision
#     guards, the derivations, the checks and the gap report run over the same frame a full rerun's would.
# The plan is kept only for that day, that scope and those adapter files; anything else is refused and the rerun is a
# full one. A banner source that is no tier's own (nothing to scope by) leaves no plan: the rerun is a full one.

def _mark_series(marks) -> dict:
    """{tier: {(project, metric)}} — the series each tier's committed marks cover (a `<source>:<project>:<metric>[:…]`
    key, or a per-project `…:project:<project>` key with its `:metrics` list). A key of any other shape covers nothing,
    so its tier's rows are replayed (re-stored as they are), never dropped."""
    vals = {str(k): v for _f, k, v, _t in marks}
    out: dict = {}
    for _f, key, _v, tier in marks:
        parts = str(key).split(":")
        cov = out.setdefault(tier, set())
        if len(parts) >= 3 and parts[1] in config.PROJECT_BY_NAME and parts[2] in config.METRICS:
            cov.add((parts[1], parts[2]))
        elif len(parts) >= 3 and parts[-2] == "project" and parts[-1] in config.PROJECT_BY_NAME:
            for m in str(vals.get(f"{key}:metrics") or "").split(","):
                if m in config.METRICS:
                    cov.add((parts[-1], m))
    return out


def _adapter_hashes() -> dict:
    """{tier: sha1 of its adapter file} — a plan is replayed only on the same adapter code."""
    import hashlib                                         # noqa: PLC0415
    out = {}
    for tier, (path, _prefix) in fetch.adapter_files().items():
        try:
            out[tier] = hashlib.sha1(Path(path).read_bytes()).hexdigest()
        except OSError:
            out[tier] = None
    return out


def rerun_plan(out, run_id: str, projects: list[dict], marks, dropped_keys=()) -> tuple[dict | None, str]:
    """(plan, why) from this run's tier outputs (fetch_all keep_tier_outputs) — plan None when no scoped rerun can
    stand in for a full one (why says so)."""
    from fetch.base import FetchOutput, LogEntry, run_class   # noqa: PLC0415
    outputs = getattr(out, "tier_outputs", None)
    if not outputs:
        return None, "this run kept no tier outputs"
    why: dict = {}
    covered_sources = set()
    for name, _tier, sub, _secs, timed_out in outputs:
        net = {e.source for e in sub.log if network_trouble(e)}
        if net:
            why[name] = "network trouble"
            covered_sources |= net
        elif timed_out:
            why[name] = "timed out"
        elif any(run_class(e) == "FAILED" for e in sub.log):
            why[name] = "a failed read"
    banner = {e.source for e in out.log if network_trouble(e)}
    if banner - covered_sources:
        return None, (f"{', '.join(sorted(banner - covered_sources))} had the trouble outside any tier's own output - "
                      f"nothing to scope the rerun by")
    dropped = set(dropped_keys or ())
    for _f, key, _v, tier in marks:
        if key in dropped and tier not in why:
            why[tier] = "a daily mark not kept"
    covered = _mark_series([m for m in marks if m[1] not in dropped])
    import pandas as pd                                    # noqa: PLC0415
    replay = {}
    note = f" [replayed from run {run_id}: no trouble there, not read again]"
    for name, tier, sub, _secs, _to in outputs:
        if name in why:
            continue
        cov = covered.get(name, set())
        frames = []
        for f in sub.frames:
            if f is None or f.empty:
                continue
            keep = pd.Series([(p, m) not in cov for p, m in zip(f["project"], f["metric"])], index=f.index)
            if keep.any():
                frames.append(f[keep])
        # the review items and gaps the adapter raised on a series its marks cover are not replayed either: a same-day
        # rerun skips that read, so it raises nothing on it
        def kept(items, cov=cov):
            return [i for i in items if (i.get("project"), i.get("metric")) not in cov]
        replay[name] = (tier, FetchOutput(
            frames=frames, log=[LogEntry(e.source, e.project, e.rows, e.status, f"{e.message}{note}", e.tier)
                                for e in sub.log],
            review=kept(sub.review), gaps=kept(sub.gaps), staged=list(sub.staged), current=set(sub.current)))
    return {"version": 1, "date": fetch.today().date().isoformat(), "run_id": run_id,
            "projects": [p["name"] for p in projects], "rerun": sorted(why), "why": why, "replay": replay,
            "adapters": _adapter_hashes(), "tiers": len(outputs)}, ""


def write_rerun_plan(out, run_id: str, projects: list[dict], marks, dropped_keys, log) -> list[str]:
    """Keep the plan (logs/rerun/<run id>.pkl) and return the lines that name it: RERUN SCOPE and RERUN PLAN."""
    import pickle                                          # noqa: PLC0415
    try:
        plan, why = rerun_plan(out, run_id, projects, marks, dropped_keys)
    except Exception as e:  # noqa: BLE001 — a plan that cannot be formed leaves the full rerun
        plan, why = None, f"{type(e).__name__}: {str(e)[:200]}"
    if plan is None:
        return [f"RERUN SCOPE: none - a rerun reads every tier ({why})"]
    path = RERUN_DIR / f"{run_id}.pkl"
    try:
        RERUN_DIR.mkdir(parents=True, exist_ok=True)
        for old in sorted(RERUN_DIR.glob("*.pkl"))[:-6]:      # a week of plans is plenty
            old.unlink(missing_ok=True)
        path.write_bytes(pickle.dumps(plan))
    except OSError as e:
        return [f"RERUN SCOPE: none - the plan could not be kept ({e}); a rerun reads every tier"]
    groups: dict = {}
    for t, w in sorted(plan["why"].items()):
        groups.setdefault(w, []).append(t)
    return [f"RERUN SCOPE: {len(plan['rerun'])} of {plan['tiers']} tier(s) read again on a rerun ("
            + "; ".join(f"{w}: {', '.join(ts)}" for w, ts in groups.items())
            + f"); the other {len(plan['replay'])} are replayed from this run, less the series their daily marks "
              f"cover - the rerun stores what a full rerun stores",
            f"RERUN PLAN: {path}"]


def load_rerun_plan(path, projects: list[dict], log) -> dict | None:
    """The plan, when it can stand in for a full rerun: written today, for this scope, on these adapter files. Else
    None with one line saying why (the run is then a full one)."""
    import pickle                                          # noqa: PLC0415
    try:
        plan = pickle.loads(Path(path).read_bytes())
    except Exception as e:  # noqa: BLE001
        log.warning("RERUN PLAN %s not readable (%s: %s) - a full rerun", path, type(e).__name__, str(e)[:200])
        return None
    bad = None
    if plan.get("version") != 1:
        bad = "an unknown plan version"
    elif plan.get("date") != fetch.today().date().isoformat():
        bad = f"written on {plan.get('date')}, not today"
    elif plan.get("projects") != [p["name"] for p in projects]:
        bad = "written for another project scope"
    elif plan.get("adapters") != _adapter_hashes():
        bad = "an adapter file changed since"
    if bad:
        log.warning("RERUN PLAN %s refused (%s) - a full rerun", path, bad)
        return None
    log.warning("RERUN (scoped) of run %s: reading again %d tier(s) - %s; %d tier(s) replayed from that run",
                plan["run_id"], len(plan["rerun"]), ", ".join(plan["rerun"]), len(plan["replay"]))
    return plan


# ===== THE TAIL'S BUILD BESIDE THIS ONE (R44 SP). =====
# The daily run's closing steps evaluate the full workbook as of today (credibility_report.evaluated, shared since R44 SP
# with history_gaps.py and export_snapshot.py). That build reads the store as this run leaves it, so with --prime-tail it
# starts in a second process when this run starts its own build, and the closing steps find it ready (its cache key is
# every input of the build: a later write to the store, a code or config change, rebuilds as before).

def _start_prime(args, log):
    if not getattr(args, "prime_tail", False):
        return None
    import subprocess                                      # noqa: PLC0415
    import tempfile                                        # noqa: PLC0415
    fh = tempfile.TemporaryFile()
    try:
        p = subprocess.Popen([sys.executable, str(ROOT / "credibility_report.py"), "--prime"], cwd=str(ROOT),
                             env=_START_ENV, stdin=subprocess.DEVNULL, stdout=fh, stderr=subprocess.STDOUT)
    except OSError as e:
        log.warning("PRIME: the tail's Credibility build did not start (%s) - the closing steps build it", e)
        fh.close()
        return None
    log.info("PRIME: the tail's Credibility build started beside this build (PID %d)", p.pid)
    return p, fh, time.monotonic()


def _finish_prime(handle, log) -> None:
    if not handle:
        return
    import subprocess                                      # noqa: PLC0415
    p, fh, t0 = handle
    try:
        rc = p.wait(timeout=PRIME_WAIT_MIN * 60)
    except subprocess.TimeoutExpired:
        p.kill()                                           # by its PID (Popen.kill)
        p.wait()
        rc = "stopped"
    fh.seek(0)
    lines = [ln for ln in fh.read().decode("utf-8", "replace").splitlines() if ln.strip()]
    fh.close()
    (log.info if rc == 0 else log.warning)("PRIME: exited %s after %.0fs - %s", rc, time.monotonic() - t0,
                                           (lines[-1] if lines else "no output")[:300])


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    sys.exit(main())
