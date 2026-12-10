#!/usr/bin/env python3
"""archive_backfill.py — a year of daily history for every state-based series. 2026-09-29 (Jake).

Plain mode is a PLAN and reads nothing from the network: every state-based series in scope, how
many of the last 365 days it is missing, and every series that cannot be backfilled with the
reason. --run reads, within a time budget, newest days first, and re-running continues.

    python archive_backfill.py                     the plan
    python archive_backfill.py --run               read (20 min budget), then report coverage
    python archive_backfill.py --run --budget-min 60 --project Uniswap
    python archive_backfill.py --run --near        NEAR's header supply and staked NEAR too (stake from
                                                   `validators` by epoch_id at each day's epoch, 2026-10-12)
    python archive_backfill.py --run --no-solana   skip GEODNET's Solana burn-account history
    python archive_backfill.py --run --project Plume --deposits-only
                                                   Plume's vault deposits history only (R42c: Plume's own vault
                                                   API, /v1/vaults/tvl-history, keyless; fetch/nest_history.py);
                                                   without --deposits-only it runs first in a Plume --run
    python archive_backfill.py --run --project Plume --vault-fees-only
                                                   Plume's vault fees only (R45f: api.nest.credit /v1/vaults/fees,
                                                   keyless, the whole history; fetch/nest_history.py); the daily
                                                   run's nest_fees tier reads the same
    python archive_backfill.py --run --project Pyth --pyth-unvested-only
                                                   Pyth's pyth_unvested_tokens replayed from the staking program's
                                                   own vesting schedules (R45i: the public Solana RPC; genesis
                                                   exactly, the other locks from each account's creation), for
                                                   the days before its first stored day only

WHAT IT WRITES: only (date, project, metric) keys that hold nothing — never an overwrite — with
source strings identical to the live reads plus the `archive` marker, then the flows of
cumulative stocks (burn deltas) for the new dates. Rows whose stored neighbours were read from a
different measuring point are refused and listed. See fetch/archive.py.

ONE WRITER (P3-4): --run takes token_metrics.py's lock on the store (runlock.RunLock, `metrics.db.lock`): it waits for a
running token_metrics.py (and a run waits for it), then exits 75 with the same RUN LOCKED line. The daily run's own
catch-up (token_metrics.py, fetch.archive.catch_up) fills the days missed since each series' last stored day; this
script remains the way to fill a whole year.
"""
from __future__ import annotations

import argparse
import sys
import time

import pandas as pd

import config
from fetch import archive as ar
from fetch.base import today


def scoped(names: list[str]) -> list[dict]:
    if names:
        return [config.PROJECT_BY_NAME[n] for n in names]
    port, _ = config.read_portfolio(config.PORTFOLIO_FILE)
    return [config.PROJECT_BY_NAME[n] for n in port] if port else list(config.PROJECTS)


def _plume_deposits(projects: list[dict]) -> list[dict]:
    """R42c: the projects in scope whose vault deposits history is read (config.PLUME_DEPOSITS_HISTORY)."""
    cfg = getattr(config, "PLUME_DEPOSITS_HISTORY", None)
    return [p for p in projects if cfg and p["name"] == cfg["project"]]


def solana_providers(projects: list[dict]) -> dict:
    """(project, key) -> SolanaAccountHistory for every SPL TOKEN ACCOUNT read (GEODNET's burn) — fetch.archive's,
    shared with the daily run's catch-up (P3-4)."""
    return ar.solana_providers(projects)


def coverage(store, projects: list[dict], metrics_by_project: dict) -> dict:
    since = str((today() - pd.Timedelta(days=ar.ARCHIVE_DAYS)).date())
    out = {}
    for p in projects:
        for m in sorted(metrics_by_project.get(p["name"], ())):
            n = store.conn.execute("SELECT COUNT(DISTINCT date) FROM metrics WHERE project=? AND "
                                   "metric=? AND date>=?", (p["name"], m, since)).fetchone()[0]
            out[(p["name"], m)] = n
    return out


def main(argv=None) -> int:
    # A HEARTBEAT LINE AT LEAST ONCE A MINUTE (2026-10-11): step, n/N, elapsed, ETA (progress.tick in the loops)
    import progress
    with progress.Heartbeat("archive_backfill"):
        return _main(argv)


def _main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--db", default=None, help="the store (default: token_metrics.py's, TOKEN_METRICS_DB or metrics.db)")
    ap.add_argument("--project", action="append", default=[])
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--budget-min", type=float, default=ar.DEFAULT_BUDGET_S / 60)
    ap.add_argument("--near", action="store_true", help="also NEAR's archival header supply and staked NEAR (validators by epoch_id)")
    ap.add_argument("--no-solana", action="store_true")
    ap.add_argument("--deposits-only", action="store_true",
                    help="R42c: only Plume's vault deposits pass (Plume's own vault API history); no archive read")
    ap.add_argument("--vault-fees-only", action="store_true",
                    help="R45f: only Plume's vault fees pass (api.nest.credit /v1/vaults/fees, the whole history, "
                         "following the source); no archive read")
    ap.add_argument("--pyth-unvested-only", action="store_true",
                    help="R45i: only Pyth's unvested replay (fetch/pyth_chain.replay_backfill: the staking program's "
                         "vesting schedules, genesis exactly, other locks from each account's creation); no archive read")
    ap.add_argument("--wait", type=float, default=0.0, metavar="N",
                    help="R15.11: with --run, when another run holds the store (logs/store.lock), wait up to N minutes "
                         "(default 0: print one line and exit 76)")
    a = ap.parse_args(argv)
    if a.db is None:           # P3-4: the same store, so the same lock file, as token_metrics.py
        import store as store_mod
        a.db = str(store_mod.DB_PATH)
    if a.run:                 # P2f-4: stop early, in one line, when the disk is too full to write the days
        import disk_guard
        if disk_guard.guard_or_code("archive_backfill --run", a.db):
            return disk_guard.EXIT_DISK
    import logging
    # PROGRESS and RETRY lines (Jake, 2026-10-01) are log records; without a handler they were never shown.
    # ON STDOUT (Round G 1.11): PowerShell 5.1 turns every stderr line under 2>&1 into a NativeCommandError
    logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not a.run:
        return _work(a)        # the PLAN reads nothing from the network and writes no row: it takes no lock
    # P3-4: ONE WRITER ON metrics.db — the SAME lock as token_metrics.py (runlock.RunLock on the store path,
    # `<db>.lock`): a backfill waits for a run (and a run for a backfill) up to TOKEN_METRICS_LOCK_WAIT seconds, saying
    # once a minute what it waits for, then exits 75 with the same plain message. (RUNBOOK 11dh 1a: it took none.)
    from runlock import EXIT_LOCKED, RunLock, RunLocked
    log = logging.getLogger("archive_backfill")
    # R15.11: ONE WRITER OF THE STORE, scheduled or by hand (storelock.py) - taken before the metrics.db lock
    import storelock
    try:
        with storelock.hold("archive_backfill --run", wait_min=a.wait, say=log.warning,
                            path=storelock.lock_path(a.db)):
            try:
                with RunLock(a.db, "archive_backfill --run", say=log.warning):
                    return _work(a)
            except RunLocked as e:
                log.error("%s", e.code)
                return EXIT_LOCKED
    except storelock.StoreHeld as e:
        log.error("%s", e.code)
        return storelock.EXIT_HELD


def _work(a) -> int:
    import store as store_mod
    ar.load_env()         # the keyed <CHAIN>_RPC_URL entries live in .env
    from fetch.base import install_redaction
    install_redaction()    # after .env: no key in any print or log line
    st = store_mod.Store(a.db)
    if a.pyth_unvested_only:
        # R45i (Jake 2026-12-10, item 7): pyth_unvested_tokens from the staking program's own fixed schedules, for the
        # days before the store's first stored day (never an overwrite); the plan prints what the store holds only
        from fetch import pyth_chain as pc
        for line in pc.replay_backfill(st, run=a.run, say=lambda s: print(s, flush=True)):
            print(f"  {line}")
        return 0
    projects = scoped(a.project)
    sol = {} if a.no_solana else solana_providers(projects)
    chains_all = {spec["chain"] for p in projects for m in ar.state_metrics(p)
                  for _, spec in ar.serving_contracts(p, m)} - {"solana"}
    bf = ar.ArchiveBackfill(st, projects, budget_s=a.budget_min * 60, solana=sol)

    if a.vault_fees_only:
        # R45f (Jake 2026-12-10, item 2): the fees Plume's vaults charge, one keyless GET of the whole history
        # (fetch/nest_history.fees_backfill); the plan prints what the store holds and reads nothing
        from fetch import nest_history as nh
        for p in _plume_deposits(projects):
            for line in nh.fees_backfill(st, p, run=a.run):
                print(f"  {line}")
        return 0
    if not a.run and a.deposits_only:
        for p in _plume_deposits(projects):
            from fetch import nest_history as nh
            for line in nh.deposits_backfill(st, p, run=False):
                print(f"  {line}")
        return 0
    if not a.run:
        ok, no = bf.targets(chains_all)          # plan assumes every chain has an archive endpoint
        cov = coverage(st, projects, ok)
        starts = ar.series_starts()
        print(f"PLAN — {sum(len(v) for v in ok.values())} backfillable series (if each chain's "
              f"endpoint serves archive state; --run checks), {len(no)} not:\n")
        for (n, m), days in sorted(cov.items()):
            st_ = starts.get((n, m))
            print(f"  {n:<13} {m:<32} {days:>4} of {ar.ARCHIVE_DAYS} days stored"
                  + (f"  — COMPLETE FROM {st_['from']}: {st_['why']}" if st_ else ""))
        print("\nNOT BACKFILLABLE:")
        for n, m, why in no:
            print(f"  {n:<13} {m:<32} {why}")
        # R42: OriginTrail's staked TRAC is read by its own pass (fetch/origintrail.py), not through `contracts`
        for p in projects:
            if p.get("origintrail_chain") and getattr(config, "ORIGINTRAIL_STAKE_ARCHIVE", None):
                from fetch import origintrail as ot
                print("\nORIGINTRAIL'S OWN PASS (--run reads it):")
                for line in ot.stake_backfill(st, p, 0.0, run=False):
                    print(f"  {line}")
        # R42c: Plume's vault deposits are read from Plume's own vault API history (fetch/nest_history.py), not archive
        for p in _plume_deposits(projects):
            from fetch import nest_history as nh
            print("\nPLUME VAULT DEPOSITS (--run reads them):")
            for line in nh.deposits_backfill(st, p, run=False):
                print(f"  {line}")
        return 0

    # R42c PLUME'S VAULT DEPOSITS, DAY BY DAY (Jake 2026-12-04, approved: "Read Plume's own /v1/vaults/tvl-history into
    # vault_deposits_usd, keyless, robots checked"): one keyless GET of the per-vault daily history, summed per UTC day
    # over the same active vaults as the live snapshot (stats.totalTvl, proved on the live day in the same pass), each
    # complete day before today the store does not hold. No archive endpoint, so it runs first and needs no budget.
    for p in _plume_deposits(projects):
        from fetch import nest_history as nh
        for line in nh.deposits_backfill(st, p):
            print(f"  {line}")
    if a.deposits_only:
        return 0

    # WHICH CHAINS SERVE STATE A YEAR BACK: one eth_getBalance at that day's first block.
    # WHICH ENDPOINT SERVES STATE A YEAR BACK, per chain: env URL first, then every configured
    # endpoint, each tested at a block ~365 days back (fetch.archive.resolve_archive).
    archive_chains = set()
    for c in sorted(chains_all):
        tried: list = []
        w3, host = ar.resolve_archive(c, attempts=tried)
        for h, verdict in tried:
            print(f"  archive {c:<9} {h:<40} {verdict}")
        print(f"  archive {c:<9} -> {'USING ' + host if w3 else 'NO ENDPOINT SERVES YEAR-OLD STATE'}")
        if w3 is not None:
            bf.reader._w3[c] = w3
            bf.hosts[c] = host
            archive_chains.add(c)
    ok, _ = bf.targets(archive_chains)
    before = coverage(st, projects, ok)
    t0 = time.monotonic()
    res = bf.run(archive_chains)
    # CHAINLINK'S REWARD-VAULT RATE, DAY BY DAY (Jake, 2026-09-29): getRewardBuckets() at each
    # past day's first block through the same Ethereum archive endpoint — emissions_tokens is the
    # rate x time series the live read writes one day of. Never overwrites a stored day.
    for p in projects:
        spec = p.get("reward_vault_rates")
        if not spec or spec["chain"] not in archive_chains:
            continue
        from fetch import reward_vault as rv
        w3 = bf.reader._w3[spec["chain"]]
        have = {d for (d,) in st.conn.execute(
            "SELECT date FROM metrics WHERE project=? AND metric='emissions_tokens'", (p["name"],))}
        db = ar.DayBlocks(w3, spec["chain"])
        rows, why = rv.history_rows(p, w3, db, ar.ARCHIVE_DAYS, have, w3.eth.block_number,
                                    deadline=t0 + a.budget_min * 60)
        db.save()
        n = ar._write_new(st, pd.DataFrame(rows)) if rows else 0
        print(f"  reward vault {p['name']}: {n} row(s) (emissions_tokens and the annual rate) — {why}")
    # R7.B2 SKY'S MKR BACKING, DAY BY DAY (Jake's 96f6d97 store held it from 2026-10-12 only): the add leg of Sky's
    # circulating, read at each past day's first block through the Ethereum archive. Never overwrites a stored day.
    for p in projects:
        if not p.get("mkr_backing") or "ethereum" not in archive_chains:
            continue
        from fetch import sky_mkr
        w3 = bf.reader._w3["ethereum"]
        have = {d[:10] for (d,) in st.conn.execute(
            "SELECT date FROM metrics WHERE project=? AND metric='sky_mkr_nonissuer_backing_tokens'", (p["name"],))}
        db = ar.DayBlocks(w3, "ethereum")
        rows, why = sky_mkr.backing_history(p, w3, db, ar.ARCHIVE_DAYS, have, w3.eth.block_number,
                                            deadline=t0 + a.budget_min * 60)
        db.save()
        n = ar._write_new(st, pd.DataFrame(rows)) if rows else 0
        print(f"  MKR backing {p['name']}: {n} row(s) (4 per day: MKR supply, Pause Proxy MKR, fee, the backing) — {why}")
    # R8 item 2 AERODROME'S SUPPLY SERIES, DAY BY DAY (it stopped on 2026-10-29: each epoch-scan timeout dropped the
    # day's supply rows): total, non-circulating, the filing wallets' locked AERO and the two non-circulating legs, read
    # at each past day's first block (found by timestamp) through archive eth_calls on Base, newest first back to the
    # migration cutover. Never overwrites a stored leg; each day is written as it lands. It has the run's budget from
    # its own start (bf.run above may have spent the shared one), so a pass is at most --budget-min longer.
    for p in projects:
        if p["name"] != config.AERODROME_MIGRATION["project"]:
            continue
        from fetch import aero_v3
        # R10.A1a: a day the LEGACY reader wrote after the cutover (total_supply on 2026-10-23, 10-25, 10-26 on Jake's
        # store) is not held on the merged basis — it is read again and that legacy row replaced; nothing else is
        # ever overwritten (supply_history returns only the legs `have` lacks)
        cutover = config.AERODROME_MIGRATION["cutover_utc"]
        have = {m: aero_v3.held_on_the_new_read(st.conn.execute(
            "SELECT date, source FROM metrics WHERE project=? AND metric=?", (p["name"], m)).fetchall(), cutover)
            for m in aero_v3.SUPPLY_LEGS}
        wrote = [0]

        def _land(day_rows, _wrote=wrote):
            f = pd.DataFrame(day_rows)
            _wrote[0] += st.upsert(f[ar.LONG_COLUMNS]) if not f.empty else 0
        rows, why = aero_v3.supply_history(p, have, deadline=time.monotonic() + a.budget_min * 60, write=_land)
        print(f"  Aerodrome supply {p['name']}: {wrote[0]} row(s) written over "
              f"{len({str(r['date'])[:10] for r in rows})} day(s) (legs: {', '.join(aero_v3.SUPPLY_LEGS)}) — {why}")
        # R17 (A1): the days between the cutover and the first v3 read hold no issuance row (the Minter's counter was
        # first read on 2026-10-27 at 2.33M) — read from the same counter at each day's first block
        first = st.conn.execute(
            "SELECT date, value FROM metrics WHERE project=? AND metric='aero_v3_emissions_minted_cumulative' "
            "ORDER BY date LIMIT 1", (p["name"],)).fetchone()
        if first:
            held = {str(r[0])[:10] for r in st.conn.execute(
                "SELECT date FROM metrics WHERE project=? AND metric='gross_issuance_tokens' AND date>=?",
                (p["name"], str(cutover)[:10])).fetchall()}
            wrote[0] = 0
            mrows, mwhy = aero_v3.minted_opening_history(p, (str(first[0])[:10], float(first[1])), held, write=_land)
            print(f"  Aerodrome issuance before the first v3 read {p['name']}: {wrote[0]} row(s) written over "
                  f"{len({str(r['date'])[:10] for r in mrows})} day(s) (gross_issuance_tokens, issuer_mint_tokens) — {mwhy}")
        # R20 (Jake 2026-11-24): the Gauge Caps' unminted surplus at each day's first block, from the cutover to
        # yesterday (all pots or no row) — what the accrued emissions are netted by. A stored day is never rewritten.
        if aero_v3.SURPLUS_METRIC in config.METRICS:
            sheld = {str(r[0])[:10] for r in st.conn.execute(
                "SELECT date FROM metrics WHERE project=? AND metric=?", (p["name"], aero_v3.SURPLUS_METRIC)).fetchall()}
            wrote[0] = 0
            srows, swhy = aero_v3.surplus_history(p, sheld, deadline=time.monotonic() + a.budget_min * 60, write=_land)
            print(f"  Aerodrome Gauge Caps surplus {p['name']}: {wrote[0]} row(s) written over "
                  f"{len({str(r['date'])[:10] for r in srows})} day(s) ({aero_v3.SURPLUS_METRIC}) — {swhy}")
        # R20: the staker revenue of the seven chains other than Base, every complete epoch since the merger the store
        # does not hold (the daily tier reads the newest ones inside its own budget; this pass has the run's)
        if getattr(config, "AERO_LEAF_CHAINS", None):
            from fetch import aero_leaf
            from fetch.base import FetchOutput as _FO
            lstored = pd.read_sql_query(
                "SELECT date, project, metric, value, source, tier FROM metrics WHERE project=? AND metric LIKE "
                "'aero_leaf_fees_usd_%'", st.conn, params=(p["name"],))
            lo = _FO()
            aero_leaf.AeroLeafEpochs(stored_long=lstored, budget_s=a.budget_min * 60, epochs_back=520).run([p], None, lo)
            lf = lo.frame()
            ln = ar._write_new(st, lf) if len(lf) else 0
            print(f"  Aerodrome staker revenue on the other chains {p['name']}: {ln} row(s) written over "
                  f"{lf['date'].nunique() if len(lf) else 0} epoch(s)")
            for e in lo.log:
                if getattr(e, "status", "") in ("failed", "warn"):
                    print(f"    {e.message[:400]}")
        # R10.A2 THE VOTER EPOCHS, FINISHED HERE: the daily tier stops its log scan at 200 s (it stood at block
        # 53,523,726 of 56,256,121 on 2026-11-18); this pass continues the SAME saved scan with the run's budget and
        # writes every complete epoch it reads. An epoch the store holds is never read or written again.
        from fetch.base import FetchOutput
        stored = pd.read_sql_query("SELECT date, project, metric, value, source, tier FROM metrics WHERE project=? AND "
                                   "metric='voter_rewards_onchain_usd'", st.conn, params=(p["name"],))
        eo = FetchOutput()
        aero_v3.AeroV3(part="epoch", stored_long=stored, epoch_budget_s=a.budget_min * 60).run([p], None, eo)
        ef = eo.frame()
        n = ar._write_new(st, ef) if len(ef) else 0
        print(f"  Aerodrome voter epochs {p['name']}: {n} row(s) written over "
              f"{ef['date'].nunique() if len(ef) else 0} epoch(s)")
        for e in eo.log:
            if getattr(e, "status", "") == "failed":
                print(f"    {e.message[:400]}")
    # R11.2c VELODROME'S VELO BEFORE THE MERGER, DAY BY DAY: total supply and the escrow's locks on Optimism at each
    # day's first block, newest first from 2026-10-21 back — the legs that restate Aerodrome's series on the merged
    # basis. Never overwrites a stored day; it has the run's budget from its own start.
    for p in projects:
        spec = (getattr(config, "VELO_MERGED", {}) or {}).get(p["name"])
        if not spec:
            continue
        if not spec.get("restate", True):
            # R18 (Jake 2026-11-24): no Velodrome history in any figure — the VELO days are not read any more
            print(f"  Velodrome VELO history {p['name']}: not read — before the merger the series are Aerodrome's alone "
                  f"(config.VELO_MERGED restate off, R18)")
            continue
        from fetch import velo_history
        have = {m: {d[:10] for (d,) in st.conn.execute(
            "SELECT date FROM metrics WHERE project=? AND metric=?", (p["name"], m))} for m in velo_history.METRICS}
        vw = [0]

        def _land_velo(day_rows, _w=vw):
            _w[0] += ar._write_new(st, pd.DataFrame(day_rows)[ar.LONG_COLUMNS])
        rows, why = velo_history.history(p["name"], spec, have,
                                         deadline=time.monotonic() + a.budget_min * 60, write=_land_velo)
        print(f"  Velodrome VELO history {p['name']}: {vw[0]} row(s) written over "
              f"{len({str(r['date'])[:10] for r in rows})} day(s) (12 per day: VELO v2 total, escrow balance, locked, permanent, voting power, tail rate, active period, weekly, issuer liquid; VELO v1 locked, liquid, distributor) "
              f"— {why}")
    # R42 ORIGINTRAIL'S STAKED TRAC, DAY BY DAY (Jake 2026-12-03, approved; his store held locked_tokens on 2026-12-02
    # and 12-03 only — the live tier writes one row a day): the live tier's own read (TRAC.balanceOf of the V8
    # StakingStorage and the V10 ConvictionStakingStorage on Base and Gnosis, each at the address its Hub held at that
    # block) at each past day's first block, newest first back to the series' start. Same measuring point as the live
    # rows; never overwrites a stored day; a day any leg cannot be read keeps no row. It has the run's budget from its
    # own start.
    for p in projects:
        if not (p.get("origintrail_chain") and getattr(config, "ORIGINTRAIL_STAKE_ARCHIVE", None)):
            continue
        from fetch import origintrail as ot
        for line in ot.stake_backfill(st, p, a.budget_min * 60):
            print(f"  {line}")
    if a.near:
        near = config.PROJECT_BY_NAME.get("Near")
        if near and near in projects:
            # RESUMABLE AND PACED (2026-09-29): days already stored are skipped, each day's row is
            # written as it lands, and the reader paces itself to the archival RPC's limit.
            since = today() - pd.Timedelta(days=ar.ARCHIVE_DAYS)
            have = {m: {d[:10] for (d,) in st.conn.execute(
                "SELECT date FROM metrics WHERE project='Near' AND metric=?", (m,))}
                for m in ("total_supply_protocol", "locked_tokens")}
            na = ar.NearArchive(deadline=t0 + a.budget_min * 60)
            n, why = 0, "every day of the year is stored"
            import progress                               # noqa: PLC0415
            for i in range(1, ar.ARCHIVE_DAYS + 1):
                progress.tick("NEAR archive days", i, ar.ARCHIVE_DAYS)
                d = today() - pd.Timedelta(days=i)
                want = tuple(m for m, days in have.items() if str(d.date()) not in days)
                if not want:
                    continue
                try:
                    n += ar._write_new(st, pd.DataFrame(na.rows(near, d, want)))
                except ar.NearBudgetSpent as e:
                    why = f"{e}; re-run to continue"
                    break
                except Exception as e:  # noqa: BLE001
                    why = f"stopped at {d.date()}: {e}; re-run to continue"
                    break
            else:
                why = "reached the start of the year"
            na.save()
            st_ = na.stats
            print(f"  near: {n} new row(s) since {since.date()} — {why}")
            print(f"  near: pace {na.pace:.2f}s/call at the end (saved for the next pass); "
                  f"{st_['calls']} call(s), {st_['429s']} x 429, {st_['waited_s']:.0f}s waited; "
                  f"served by {st_['endpoint'] or 'none'}")
    after = coverage(st, projects, ok)
    print(f"\nRAN {res['seconds']}s. Days stored in the last {ar.ARCHIVE_DAYS}, before -> after:")
    for k in sorted(after):
        print(f"  {k[0]:<13} {k[1]:<32} {before.get(k, 0):>4} -> {after[k]:>4}"
              + (f"  (+{res['written'].get(k, 0)} archive via {', '.join(res['served_by'].get(k, []))})"
                 if res["written"].get(k) else ""))
    for (n, m), k in sorted(res["flows"].items()):
        print(f"  flow {n}/{m}: {k} new row(s) differenced from the backfilled stock")
    for (n, m), why in sorted(res["refused"].items()):
        print(f"  REFUSED {n}/{m}: {why}")
    for line in res["report"]:
        print(f"  {line}")
    for n, m, why in res["skipped"]:
        print(f"  not backfillable {n}/{m}: {why}")
    # ITS ALCHEMY CALLS COUNT TOWARDS THE MONTH (Round G4 item 6)
    from fetch import alchemy_usage
    print("  " + alchemy_usage.report(today().strftime("%Y-%m"))[0])
    return 0


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    sys.exit(main())
