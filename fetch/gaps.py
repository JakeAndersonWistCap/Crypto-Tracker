"""
fetch/gaps.py — work out what could not be resolved, and say precisely why.

Anything unresolved after every tier appears in the Gap Report, not as a blank cell in the
Master tab. A silently stale cell is worse than a visible gap, and a blank one is worse still.

The Gap Report is the to-do list: each row names the project, the metric, the tiers attempted,
why it failed and what would fix it. Jake supplies the Dune link or the source page for
anything that lands there, usually by adding an entry to sources.yaml.
"""
from __future__ import annotations

import logging

import pandas as pd

import config

log = logging.getLogger("token_metrics.fetch.gaps")

# Metrics DefiLlama serves only on its Pro tier. Named explicitly so the report says "paywalled",
# not "missing" — a different problem with a different fix.
PRO_PAYWALLED = {
    "emissions_tokens": "DefiLlama emissions/unlocks is Pro tier only ($300/mo, separate API plan)",
}

# Metrics that are the point of the exercise. A headline metric with no working route at all
# outranks everything else in the Gap Report, because it is a hole in the answer rather than a
# missing nicety.
HEADLINE_METRICS = {
    "gross_burn_tokens", "burn_address_balance", "net_mint_monthly",
    "gross_issuance_tokens", "actual_buyback_tokens", "actual_buyback_usd",
    "buyback_fund_balance", "circulating_supply", "revenue_usd", "fees_usd",
}

# Priority bands, ranked by WHAT CAN BE ACTED ON, lowest number first. The top of this report
# should be a to-do list, not a census of everything that is missing.
P_CRITICAL = 1              # an open question flagged critical: a headline figure with no route at all
P_DECISION = 2              # every other open question — each names a specific action for a human
P_ACTIONABLE_HEADLINE = 3   # a headline metric blocked on something fixable: an address, a read method
P_ACTIONABLE = 4            # the same, on a non-headline metric
P_SUPPRESSED = 5            # ANSWERED, NOT OPEN — see ANSWERED_SIGNALS. Listed, never counted as open.
P_UNCOVERED = 6             # no source covers it yet, and none is configured to

PRIORITY_LABEL = {
    P_CRITICAL: "P1 critical",
    P_DECISION: "P2 decision",
    P_ACTIONABLE_HEADLINE: "P3 fixable",
    P_ACTIONABLE: "P4 fixable",
    P_SUPPRESSED: "P5 answered",
    P_UNCOVERED: "P6 uncovered",
}

# ===== A ROW WHOSE REASON IS ITS OWN CONCLUSION IS ANSWERED, NOT OPEN. 2026-09-24. =====
# Twenty-two rows on the 16-project report carried a finished answer — "checked, not tracked",
# "robots.txt disallows", "deliberately disabled", "see the row that carries it" — and were
# counted as open work beside rows that genuinely are. They stay ON the Gap Report, with their
# reasoning, under P5; gap_count counts them separately and never as open. The test is the
# reason's own words, the same mechanism as ACTIONABLE_SIGNALS, so a new row of the same kind
# classifies itself and nothing is maintained by hand.
ANSWERED_SIGNALS = (
    "deliberately disabled in sources.yaml",      # a human chose to switch the route off
    "not tracked by defillama — checked",         # searched, recorded, absent
    # FREEZE round: the R41 lead's record of a listing that is NOT USED (World Mobile, Jake 2026-12-03 item 7) is the same
    # kind of settled answer — searched, recorded, read and declined — and was filed P6 because its words were new
    "listed by defillama, not used — checked",
    "robots.txt disallows",                       # the site said no; it is not worked around
    "the release is measured on this project",    # emissions: the figure is pool_release_tokens
    "emissions are minting here",                 # emissions: the figure is gross_issuance_tokens
    "answered, not open",                         # a *_blocked record marked answered by a human
)

ACTIONABLE_SIGNALS = (
    "not verified", "unverified", "ambiguous", "not established", "no address", "needs sourcing",
    "symbol mismatch", "no deployed bytecode", "returned nothing this run", "no same-chain",
    "component(s) refused", "every component was refused", "is partial",
    # A CONFIGURED ROUTE THAT STORED NOTHING THIS RUN IS NOT UNCOVERED (G4 7c, Jake's 65 P6 rows of 2026-10-18: 14 of
    # Aerodrome's were the Foundation buyback window, the voter-rewards epoch read and CoinGecko's max_supply — each
    # with its route and the command that runs it). P6 is "no source covers it, and none is configured to".
    "stored nothing this run", "tier timed out this run", "source stalled this run", "returned no data for this series",
    "produced nothing this run",
    # G5 (Jake's 06:30 run): "explorer scan timed out after 45s" — a configured scan that ran out of its share
    "scan timed out after",
    "is not assembled yet",
)



# ===== THE ROUND G6 ADAPTERS' ROUTES, for their Gap Report rows (Jake 2026-10-19). (project or "*", metric) -> (route,
# the tier the Run Log names). =====
G6_ADAPTER_ROUTES = {
    ("Pendle", "latent_supply_tokens"): ("an eth_call of PENDLE.claimLiquidityEmissions() from the incentives recipient "
                                         "(fetch/pendle_latent.py)", "pendle_latent"),
    ("World Mobile", "wmtx_cardano_supply_tokens"): ("Koios asset_info for WMTx policy e5a42a1a… (fetch/wm_supply.py)",
                                                     "wm_supply"),
    ("World Mobile", "wmt_legacy_supply_tokens"): ("Koios asset_info for legacy WMT policy 1d7f33bd… "
                                                   "(fetch/wm_supply.py)", "wm_supply"),
    ("World Mobile", "locked_tokens_base"): ("balanceOf(World Mobile Locked Staking 0xBD4f…02Ae) on Base "
                                            "(fetch/wm_supply.py)", "wm_supply"),
    ("World Mobile", "locked_tokens_cardano"): ("Koios address_assets for the Locked Staking script addr1w9l52766… "
                                               "(fetch/wm_supply.py)", "wm_supply"),
    ("World Mobile", "locked_tokens"): ("the two World Mobile Locked Staking legs, Base + Cardano (fetch/wm_supply.py; "
                                        "stored only when both read)", "wm_supply"),
    ("Near", "gross_issuance_tokens"): ("each epoch's mint read at its first block on NEAR's archival RPC "
                                        "(fetch/near_issuance.py); the block-header derivation fills older days",
                                        "near_issuance"),
    ("GEODNET", "issuance_feed_polygon_tokens"): ("GEODNET's own feed issuance-monthly (fetch/geodnet_feed.py)",
                                                  "geodnet_feed"),
    ("GEODNET", "issuance_feed_solana_tokens"): ("GEODNET's own feed issuance-monthly (fetch/geodnet_feed.py)",
                                                 "geodnet_feed"),
}

def _priority(project_name: str, metric: str, reason: str, severity: int | None = None) -> int:
    if metric.startswith("[open]"):
        return P_CRITICAL if severity == 1 else P_DECISION
    if metric.startswith("[data]"):
        # a figure that arrives but cannot be trusted yet: a decision for a human, not a missing row
        return P_DECISION
    if metric.startswith("[config]"):
        return P_SUPPRESSED
    # BY DESIGN, NOT UNCOVERED. A registry entry that is disabled ON PURPOSE, with its page on
    # file and its reason in the entry's note, is a decision someone made and recorded — the same
    # category as a config-suppressed figure, and not the same as a metric nobody has looked at.
    # Filing both at P6 made the to-do list longer than the work it represents.
    if any(k in reason.lower() for k in ANSWERED_SIGNALS):
        return P_SUPPRESSED
    # SETTLED ABSENCE IS NOT AN UNCOVERED METRIC. Added 2026-09-23. "Not tracked by DefiLlama"
    # with a date and the slugs that were tried is a question someone answered — the same
    # category as a config-suppressed figure, and not the same as a metric nobody has looked at.
    # Filing it at P6 puts finished work at the bottom of the to-do list, where the next person
    # repeats the search.
    # "not tracked by defillama — checked" is in ANSWERED_SIGNALS above, with the rest.
    if any(k in reason.lower() for k in ACTIONABLE_SIGNALS):
        return P_ACTIONABLE_HEADLINE if metric in HEADLINE_METRICS else P_ACTIONABLE
    return P_UNCOVERED

NON_EVM = {"Solana", "Tron", "Bitcoin", "Zcash", "Near", "Canton", "Bittensor", "peaq", "Render", "Injective"}

# Which free API serves each tier 1 metric, and the config field it needs.
TIER1_SOURCE = {
    "price_usd": ("CoinGecko", "coingecko_id"), "market_cap_usd": ("CoinGecko", "coingecko_id"),
    "volume_usd": ("CoinGecko", "coingecko_id"), "circulating_supply": ("CoinGecko", "coingecko_id"),
    "circulating_supply_implied": ("CoinGecko", "coingecko_id"), "total_supply": ("CoinGecko", "coingecko_id"),
    "max_supply": ("CoinGecko", "coingecko_id"), "fdv_usd": ("CoinGecko", "coingecko_id"),
    "fees_usd": ("DefiLlama", "defillama_fees_slug"), "revenue_usd": ("DefiLlama", "defillama_fees_slug"),
    "holders_revenue_usd": ("DefiLlama", "defillama_fees_slug"),
    "protocol_tvl_usd": ("DefiLlama", "defillama_protocol"),
    "tvl_usd": ("DefiLlama", "defillama_chain"), "stablecoin_supply_usd": ("DefiLlama", "defillama_chain"),
    "rwa_defillama_usd": ("DefiLlama", "defillama_chain"),
    # the sweep (2026-10-07): DefiLlama's borrowed side, stored as Morpho's in_supply reference
    "borrowed_usd_llama": ("DefiLlama", "defillama_protocol"),
}

# Contract kinds in config that can serve a tier 2 metric. A metric NOT listed here is not
# served by a contract read at all, so a contract problem is never the right explanation for it
# — saying "the token address is ambiguous" about, say, average lock duration would send the
# reader off to fix the wrong thing.
METRIC_CONTRACT_KIND = {
    # The lock-duration proxy's two inputs, so a missing one gets a specific reason rather than
    # "no source configured for this metric".
    "ve_voting_power_tokens": "ve_voting_power",
    "permanent_locked_tokens": "permanent_locked",
    "ve_locked_supply_tokens": "ve_locked_supply",
    "burn_address_balance": "burn_address_balance",
    "gross_burn_tokens": "burn_address_balance",       # derived by differencing the balance
    "buyback_fund_balance": "buyback_fund_balance",
    "actual_buyback_tokens": "buyback_fund_balance",
    "locked_tokens": "ve_total_supply",
    # THE SHARE COUNT OF A COMPOUNDING RECEIPT. Same kind as locked_tokens — it is the same
    # totalSupply() read — and it is here so a project whose lock figure is the ASSETS still gets
    # "no contract of kind 've_total_supply' declared" rather than the generic "no source
    # configured", which would send the reader to write a scraper for a balance read.
    "locked_tokens_shares": "ve_total_supply",
    # The pool's own principal accounting, read by calling getTotalPrincipal() on the pool rather
    # than the token's balance of it. Mapped so a missing one names the contract kind it needs,
    # instead of falling through to "no source configured for this metric".
    "locked_tokens_principal": "stake_principal",
    "locked_tokens_underlying": "stake_underlying",
    # WAS MISSING, and the omission produced the WRONG EXPLANATION on thirteen rows. A treasury
    # holding IS served by a contract read (kind treasury_holding), so a project without one
    # should be told to add the contract — not told "no sources.yaml entry for this metric",
    # which sends the reader off to write a scraper for a figure a balance read already covers.
    # Worse, it hid the opposite case: Near and GEODNET DO have treasury contracts on file, and
    # their rows were reporting a missing registry entry rather than the real reason the read
    # produced nothing.
    "treasury_holding_tokens": "treasury_holding",
    # A governance parameter read from the contract that enforces it, so a missing one names the
    # contract to add rather than falling through to "no source configured".
    "cooldown_days": "cooldown_duration",
    # ===== THE DECOMPOSED BURN SERIES, Sky only. Added 2026-09-22. =====
    # All three come from ONE contract of kind burn_transfer_logs, split by the event's sender.
    # Without these the gap detector reports "no source configured" for series that are read on
    # every run — a to-do list item for work already done, which is how a real gap gets lost in
    # noise. The two FLOWS are derived from their cumulatives and so have no contract of their
    # own; they are mapped to the same kind because the question the detector asks is "is there a
    # route to this figure", and there is.
    "governance_burn_balance": "burn_transfer_logs",
    "governance_burn_tokens": "burn_transfer_logs",
    "other_burn_balance": "burn_transfer_logs",
    "other_burn_tokens": "burn_transfer_logs",
    # The Stage 2 carve-out (burn_logs.stage2_split, 2026-09-24): same scan, Pause Proxy burns
    # dated from the 2026-09-10 spell onward.
    "sky_stage2_burn_balance": "burn_transfer_logs",
    "sky_stage2_burn_tokens": "burn_transfer_logs",
    # No contract serves it — it is DERIVED from the two above. Mapped to neither kind; the
    # tier note below handles it so it cannot fall through to "no source configured".
    "total_supply": "erc20_total_supply",
    # SAME KIND, DIFFERENT METRIC. On a net_of_burn project the token contract carries
    # metric_override="total_supply_gross" (the contract counts tokens at the dead address;
    # CoinGecko does not), so the gross series is served by exactly the kind the net one used to
    # be. The override-aware filter below is what keeps the two apart.
    "total_supply_gross": "erc20_total_supply",
    "circulating_supply": "erc20_total_supply",
}


def _format_blocked(blocked: dict) -> tuple[str, str]:
    """A project's `{metric}_blocked` record as (reason, suggestion). One formatter, two callers."""
    # A human can mark a blocked record ANSWERED: the route is known to be unreachable, not
    # waiting on anything this tool could do. It then ranks P5 and leaves the open count.
    done = blocked.get("answered")
    prefix = ("ANSWERED, NOT OPEN — " + (f"{done} " if isinstance(done, str) else "")) if done else ""
    return (f"{prefix}{blocked.get('status', 'blocked')} — WANTED: {blocked.get('wanted')}. "
            f"{blocked.get('why_not_defillama') or blocked.get('why') or ''} "
            f"(established from {blocked.get('source_url')}, read "
            f"{blocked.get('source_date')})",
            blocked.get("route_that_would_work")
            or "See this project's config entry for what would answer it.")


def _buyback_gap_reason(project: dict, metric: str, scrape_entries: dict) -> tuple[str, str] | None:
    """(reason, suggestion) for actual_buyback_tokens / actual_buyback_usd, from the ROUTE.

    ** THE PRINCIPLE, SETTLED: a buyback wallet exists to SPEND, so a differenced balance is inflow
    minus spending. The measurable quantity is the INFLOW, which needs Transfer events. ** So no
    branch here ever suggests declaring a buyback_fund_balance contract to difference.

      burn / split      the buyback IS the burn (or its burn leg) — one event, two names. The row
                        points at gross_burn_tokens and carries THAT row's reason, so a reader
                        is never sent to build a second source for the same event.
      treasury_inflow   the fund is known or not; either way the route is a log scan. The
                        project's actual_buyback_tokens_blocked says which and why.
      distribute        no stock and no burn to read; needs the distributor's outflow history.
      none              no mechanism.

    usd FOLLOWS tokens: same reason, prefixed, so the two rows never disagree.
    """
    name = project["name"]
    if metric == "actual_buyback_usd":
        blocked = project.get("actual_buyback_tokens_blocked")
        if blocked:
            reason, suggestion = _format_blocked(blocked)
        else:
            inner = _buyback_gap_reason(project, "actual_buyback_tokens", scrape_entries)
            if inner is None:
                return None
            reason, suggestion = inner
        return (f"FOLLOWS actual_buyback_tokens — usd is tokens x price_usd on each flow's own "
                f"date, so it exists exactly when tokens does. Tokens: {reason}",
                f"Resolve actual_buyback_tokens; this row fills from it with no separate source. "
                f"({suggestion})")

    route = config.buyback_route(name)
    kind = route.get("route")
    if kind in ("burn", "split"):
        if kind == "burn":
            burn_metric, share_note = route.get("metric") or "gross_burn_tokens", ""
        else:
            legs = [l for l in config.stage_split_legs(name)
                    if l.get("effect") == "supply_reduction" and l.get("cross_check_metric")]
            if not legs:
                return (route["reason"], "See stage_split_legs in config.")
            burn_metric = legs[0]["cross_check_metric"]
            share_note = (f" This is the {legs[0].get('share', 0):.0%} supply-reduction leg ONLY "
                          f"(marked PARTIAL when it fills); the distributed leg has no stock or "
                          f"burn to read.")
        inner_reason, inner_suggestion = _tier_note(project, burn_metric, scrape_entries)
        # ** NEVER START A REASON WITH "=". ** It opened with "= gross_burn_tokens" until
        # 2026-09-24, and a spreadsheet stores such text as a formula: the reason rendered
        # empty on GEODNET and Sky, the only two burn/split routes.
        # A WHOLE-BURN ROUTE IS ANSWERED HERE (2026-09-28, GEODNET's P3): the open work, if
        # any, is on the burn row, and listing it twice counts one fact as two to-do items. A
        # split route stays open — its distributed leg has nothing to read.
        answered = "ANSWERED, NOT OPEN — " if kind == "burn" else ""
        return (f"{answered}SAME EVENT AS {burn_metric} — the bought tokens are the burned tokens, one event under two "
                f"names, so this row fills from that one and never has its own source.{share_note} "
                f"That row's reason: {inner_reason}",
                f"Resolve {burn_metric}; this row re-labels from it. ({inner_suggestion})")
    if kind in ("treasury_inflow", "distribute", "none"):
        return (route["reason"],
                "The route is a Transfer-event scan into the receiving address (an INFLOW), never a "
                "balance read — a buyback wallet spends, so its differenced balance understates the "
                "buyback by the buyback. Where the address is unknown, that is the thing to find.")
    return None


def _dashboard_page_of(project: dict, metric: str) -> str | None:
    """The dashboard page (or browser-capture page) whose payload carries `metric`, from its own declaration, or None."""
    def has(x) -> bool:
        if isinstance(x, dict):
            if x.get("metric") == metric or metric in ((x.get("values") or {}).values()
                                                      if isinstance(x.get("values"), dict) else ()):
                return True
            return any(has(v) for v in x.values())
        if isinstance(x, (list, tuple)):
            return any(has(v) for v in x)
        return False
    dp = project.get("dashboard_pages") or {}
    for page, spec in (dp.get("pages") or {}).items():
        if has(spec):
            return str(page)
    for label, spec in (dp.get("labelled") or {}).items():
        if has(spec):
            return str((spec or {}).get("page") or label)
    for bpg in (project.get("browser_capture") or {}).get("pages") or ():
        if has(bpg):
            return str(bpg.get("url") or bpg.get("name") or "browser capture")
    return None


def defillama_settled(project_name: str, metric: str) -> str:
    """G10 2b: the "NOT TRACKED BY DEFILLAMA — checked …" answer for a tier-1 DefiLlama metric of a project whose listing
    was checked and found absent (config defillama_listing_checked) — the same condition _tier_note below answers with —
    else "". coverage_audit classes such a cell E where a build has no Gap Report row to say so."""
    p = config.PROJECT_BY_NAME.get(project_name) or {}
    chk = p.get("defillama_listing_checked") or {}
    api, field = TIER1_SOURCE.get(metric, ("", ""))
    if chk.get("status") != "absent" or api != "DefiLlama" or p.get(field) or \
            1 not in (config.METRICS.get(metric) or {}).get("tiers", []):
        return ""
    return (f"NOT TRACKED BY DEFILLAMA — checked {chk.get('checked_on')}; nothing to add: a sources.yaml entry if "
            f"{project_name} publishes it, otherwise this metric has no source and that is the settled answer")


def _tier_note(project: dict, metric: str, scrape_entries: dict) -> tuple[str, str]:
    """(reason, suggestion) for a metric this project has no data for."""
    name = project["name"]
    m = config.METRICS[metric]
    tiers = m.get("tiers", [])

    # ===== A BLOCKED ROUTE IS NOT A MISSING SOURCE. Added 2026-09-22. =====
    # Morpho's utilisation_pct was going to come from DefiLlama's protocol data until the adapter
    # was read and it turned out not to publish the denominator. "no source configured" would
    # send the next reader to do that same search again; the block says what was looked at, why
    # it does not answer, and what would.
    blocked = project.get(f"{metric}_blocked")
    if blocked:
        return _format_blocked(blocked)
    # ===== A RESTATED COLUMN GAPS BECAUSE ITS SOURCE COLUMN DID. Added 2026-09-24. =====
    # It fell through to "no sources.yaml entry", which sends the reader to build a source for a
    # column that is by declaration a copy. It points at the column it copies instead.
    restated = config.metric_restatements(name).get(metric)
    if restated:
        src = restated["equals"]
        slug = project.get("defillama_fees_slug")
        via = (f" via DefiLlama slug {slug!r}" if slug and src in ("fees_usd", "revenue_usd") else "")
        return (f"SAME SERIES AS {src} — this column is a RESTATEMENT of {src}{via}, not a separate "
                f"measurement, and {src} produced nothing this run. {restated.get('why', '')}",
                f"Resolve {src}; this row fills from it with no source of its own. Check the Run "
                f"Log for the {src} fetch{via}.")

    # ===== A PROBE-GATED L2 SCAN NOT YET OPENED (F2, 2026-10-14). =====
    # The scan exists in config but is wired only for a chain Jake's Etherscan key is shown to serve.
    probed = next((s for s in getattr(config, "EXPLORER_PROBED_SCANS", ()) if s[1] == name and s[4] == metric), None)
    if probed and not any(sp.get("key") == probed[3] for sp in project.get("log_scans") or ()):
        cid, _p, chain, key = probed[:4]
        st = config.explorer_probe_state()
        seen = (f"the probe of {st.get('probed_on')} did not list chain {cid} as served: "
                f"{(st.get('refused') or {}).get(str(cid), 'no message')}" if st else
                "explorer_routes.json is not on file (the probe has not been run)")
        return (f"the {key} scan ({chain}, chain {cid}) is wired only once Etherscan V2 is shown to serve logs on "
                f"{chain} for this key; {seen}",
                "Run `python check_offline_items.py etherscan_v2_routes`; a SERVED chain is scanned from the next "
                "run, reconciled to the wei against balanceOf.")

    # ===== AERODROME'S FOUNDATION LOCK READ (external audit 2026-10-09, item 1). =====
    fb = project.get("foundation_buyback") or {}
    if metric in (fb.get("stock_metric"), fb.get("claimable_metric")):
        return (f"the Foundation lock read (fetch/ve_managed.py: veAERO locks + rebase claimable of "
                f"{', '.join(fb['owners'].values())}) stored nothing this run",
                "Check the Run Log for ve_managed; the history comes from `python token_metrics.py --seed "
                "aero_buyback` (archive reads at each day's first block).")

    if metric in (fb.get("window_metrics") or {}).values():
        return (f"the Foundation buyback window (check_offline_items.aerodrome_buyback_window via fetch/ve_managed.py: "
                f"locks, purchases and compounded rewards of {', '.join(fb['owners'].values())} over the previous UTC "
                f"day; Jake's basis 2026-10-11) stored nothing this run",
                "Check the Run Log for 'Foundation buyback window' (it needs the keyed Base RPC, BASE_RPC_URL); the Q0 "
                "days come from `python token_metrics.py --seed aero_buyback`.")
    # ===== HYPERLIQUID'S EXCLUDED WALLETS (Jake 2026-10-11, A1) and NEAR's weekly lockups / NearBlocks cross-check (C)
    if metric in ("circulating_supply_tokendetails", "excluded_wallets_tokens", "team_wallet_tokens",
                  "staked_noncirculating_tokens"):
        return ("the tokenDetails read and the Foundation / Community Grants wallet reads (fetch/hypercore.py "
                "_circ_less_wallets) stored nothing this run — an unread wallet stores no circulating figure",
                "Check the Run Log for hypercore_info: 'NOT STORED' names the wallet that did not answer.")
    if metric in ("mkr_outstanding_tokens", "mkr_issuer_tokens", "mkr_sky_fee", "sky_mkr_nonissuer_backing_tokens",
                  "emissions_rate_current_annual_tokens"):
        return ("the MKR backing / vest read (fetch/sky_mkr.py: MKR totalSupply, the Pause Proxy's MKR, the converter's "
                "rate and fee, the DssVest award in force) stored nothing this run",
                "Check the Run Log for sky_mkr (a public Ethereum RPC eth_call).")
    if metric == "near_foundation_accounts_tokens":
        return ("the NEAR view_account read of lockup.near + contributors.near (fetch/near.py extra read) stored nothing "
                "this run — until it does, NEAR's lockup-rule circulating falls back to NEAR's own figure",
                "Check the Run Log for near_rpc (all-or-nothing: both accounts must answer).")
    # ===== R20 gate fix: the R18 / R20 series whose reader is not a sources.yaml entry say which reader it is =====
    if metric.startswith(("aero_leaf_fees_usd_", "aero_leaf_incentives_usd_", "aero_leaf_unpriced_count_")):
        return ("Aero's staker revenue on a chain other than Base (fetch/aero_leaf.py, R20: one complete epoch per chain "
                "— fees, incentives, the count of unpriced tokens; all or no row per chain-epoch) stored nothing this "
                "run",
                "Check the Run Log for aero_leaf: it names the chain-epochs still owed (the tier stops at its budget "
                "and continues next run); the epochs since the merger come from `python archive_backfill.py --project "
                "Aerodrome --run`.")
    if metric == "gauge_caps_surplus_tokens":
        return ("the Gauge Caps' unminted surplus (fetch/aero_v3.py, R20: Σ Voter.spendableSurplus over every chain "
                "the Voter lists, at one block; all pots or no row) stored nothing this run — with no row nothing is "
                "netted from the accrued issuance",
                "Check the Run Log for aero_v3; the days since the cutover come from `python archive_backfill.py "
                "--project Aerodrome --run`.")
    if any(sp.get("metric") == metric for sp in project.get("defillama_sum_slugs") or ()):
        sp = next(sp for sp in project["defillama_sum_slugs"] if sp.get("metric") == metric)
        return (f"a sum of DefiLlama listings ({sp.get('parent')}: {sp.get('data_type')}, fetch/llama.py "
                f"defillama_sum_slugs; {sp.get('why', '')}) stored nothing this run",
                "Check the Run Log for defillama: the summed listings of this project.")
    if metric == "insider_stake_principal_tokens":
        return ("the issuer-side wallets' stake (fetch/reward_vault.py, R18: getStakerPrincipal on both staking pools "
                "for every wallet on file, at one block; all or no row) stored nothing this run",
                "Check the Run Log for reward_vault: it names the wallet or pool that did not answer.")
    if metric == "total_supply_coingecko":
        return ("CoinGecko's supply read (fetch/coingecko.py /coins/markets) stored no total this run — it is kept "
                "beside the on-chain total (config.TOTAL_SUPPLY_ONCHAIN_FIRST) for the like-for-like circulating row",
                "Check the Run Log for coingecko: the supply/fdv read for this project.")
    if metric in ("near_lockup_unvested_tokens", "near_lockup_locked_tokens"):
        return ("the weekly lockup read (near_lockups_weekly.py, ~2.5h) has not stored a total yet, or its last one "
                "is older than the week — it stores nothing when any lockup is unreadable",
                "Run `python near_lockups_weekly.py --force` (windows/daily_run.ps1 runs it weekly).")
    if metric == "noncirculating_nearblocks_tokens":
        rs = (project.get("nearblocks") or {}).get("supply_stats_retired") or {}
        return (f"RETIRED ROUTE {rs.get('retired_on', '2026-10-13')}: NearBlocks /v3/stats answers circulating == total "
                f"(0 not circulating) and v1 is flat since {rs.get('v1_flat_since', '2025-08-27')} — not read by design "
                f"(fix round 2 N1; G6 item 3) — answered, not open",
                "Nothing to run: NEAR circulating stays on our own lockup-rule basis; the cross-check is closed.")

    us_ = project.get("ultrasound_history") or {}
    if us_.get("disabled") and metric in (us_.get("series") or {}).values():
        # G17-4 (Jake's run 20261023T132001Z, Gap P4 beacon_validators_eth): the block is switched off by decision
        return (f"RETIRED ROUTE 2026-10-05: ultrasound.money's supply-projection-inputs is {us_['disabled']}; the "
                f"staked-ETH history is ETH.Store's — not read by design — answered, not open",
                "Nothing to run: no cell reads this series; the route stays off (config ultrasound_history.disabled).")

    # ===== A DEDICATED ADAPTER DECLARED FOR THIS METRIC (second pass, 2026-09-30). =====
    # Plume's staking diamond, ultrasound.money's daily history, Hyperliquid's tokenDetails: the
    # route exists, so the row names it and the probe that checks it.
    dedicated = []
    ps = project.get("plume_staking") or {}
    if metric in (ps.get("apr_metric"), ps.get("stake_metric")):
        dedicated.append(("Plume's staking diamond (fetch/plume_staking.py, "
                          f"{ps.get('address')} on {ps.get('rpc')})", "plume_sources"))
    us = project.get("ultrasound_history") or {}
    if metric in (us.get("series") or {}).values():
        dedicated.append((f"ultrasound.money's daily history ({us.get('url')})", "ultrasound_history"))
    if metric in (ps.get("commission_metric"), ps.get("net_apr_metric")):
        dedicated.append(("Plume's staking diamond getValidatorsList() (fetch/plume_staking.py, "
                          f"{ps.get('address')} on {ps.get('rpc')})", "plume_sources"))
    if metric == "circulating_supply_first_party":
        # EACH PROJECT'S OWN ROUTE (Round G5 item 6: Near's row described Hyperliquid's tokenDetails — the text was one
        # project's, written for all)
        if (project.get("near_bigquery") or {}).get("circulating_metric") == metric:
            dedicated.append(("NEAR's circulating_supply table in Google's public BigQuery dataset "
                              "(fetch/near_bigquery.py; needs Jake's Google login — gcloud auth application-default "
                              "login)", "near"))
        elif any(v == metric for v in ((project.get("aethir_pages") or {}).get("fields") or {}).values()) \
                or name == "Aethir":
            dedicated.append(("Aethir's own dashboard athCirculatingSupply (dashboard.aethir.com/protocol/onchain-"
                              "metric, fetch/aethir_pages.py) — the docs' emission-schedule figure", "aethir_pages"))
        elif name == "Hyperliquid":
            dedicated.append(("Hyperliquid's own tokenDetails.circulatingSupply (fetch/hypercore.py)",
                              "hyperliquid_history_routes"))
        else:
            dedicated.append((f"{name}'s own published circulating figure (config.CIRCULATING_ONCHAIN['{name}'])",
                              "circulating_sources"))
    # 2026-09-30: the explorer stats service, growthepie's cross-checks, DefiLlama's staking series.
    bs = project.get("blockscout_stats") or {}
    if metric in (bs.get("lines") or {}):
        dedicated.append((f"the explorer stats service {bs.get('base')} chart {bs['lines'][metric]!r} "
                          f"(fetch/blockscout_stats.py)", "plume_sources"))
    nb = project.get("nearblocks") or {}
    if metric in ("fees_native_tokens", "near_intents_volume_usd_nearblocks") and metric in (nb.get("metrics") or {}):
        dedicated.append((f"NearBlocks {nb['metrics'][metric]['path']} field {nb['metrics'][metric]['field']!r} "
                          f"(fetch/nearblocks.py; needs {nb.get('key_env')})", "near"))
    bh = nb.get("balance_history") or {}
    if metric == bh.get("metric"):                     # NEAR's three wallets' daily close (2026-10-07 14:17)
        dedicated.append((f"NearBlocks {bh['path']} for {', '.join(bh['accounts'])}, summed per day "
                          f"(fetch/nearblocks.py; needs {nb.get('key_env')})", "near_buyback_wallets"))
    # NEAR's other two revenue wallets (2026-10-07): a NearBlocks inflow read, like the buyback wallet's
    flow = next((f for f in project.get("near_account_flows") or []
                 if f["metric"] == metric and metric != "actual_buyback_tokens"), None)
    if flow:
        dedicated.append((f"NearBlocks native NEAR inflow into {flow['account']} (near_account_flows.{flow['key']}; "
                          f"fetch/nearblocks.py; needs {flow['key_env']})", "near_buyback_wallets"))
    gp = project.get("growthepie") or {}
    if metric in (gp.get("metrics") or {}):
        dedicated.append((f"growthepie fundamentals.json ({gp.get('origin_key')!r}, "
                          f"{gp['metrics'][metric]!r}; fetch/growthepie.py)", "plume_growthepie"))
    renamed = {v: k for k, v in (project.get("defillama_metric_as") or {}).items()}
    if metric in renamed:
        dedicated.append((f"DefiLlama's {renamed[metric]} for slug {project.get('defillama_fees_slug')!r}, "
                          f"stored under this cross-check name because {name} publishes its own "
                          f"{renamed[metric]} (defillama_metric_as)", "llama_probe"))
    if metric == config.ARTEMIS_SETTLEMENT["metric"] and name in config.ARTEMIS_SETTLEMENT["chains"]:
        c = config.ARTEMIS_SETTLEMENT["chains"][name]
        dedicated.append((f"Jake's Artemis CSV export '{c['artemis_name']} - Settlement Volume.csv' "
                          f"in the repo root, read at run time (fetch/artemis.py; RUNBOOK 11j)",
                          "settlement_sources"))
    if not dedicated:
        page = _dashboard_page_of(project, metric)
        if page:
            # A DASHBOARD SERIES HAS ITS ROUTE (Round G6 item 0, Aethir's 13 P6 rows "no sources.yaml entry" on 10-18
            # 17:35 and still on 10-19 12:34: each is read off the project's own dashboard payload, fetch/aethir_pages.py
            # — the weekly ones were refused by the parser's 14-day age rule, G6 item 6)
            dedicated.append((f"{name}'s own dashboard ({page}; fetch/aethir_pages.py or fetch/browser_capture.py)",
                              "aethir_pages" if name == "Aethir" else "browser_capture"))
    # ROUND G6 ADAPTERS (2026-10-19): each names its own tier, so its row says where to look in the Run Log
    g6 = G6_ADAPTER_ROUTES.get((name, metric)) or G6_ADAPTER_ROUTES.get(("*", metric))
    if g6 and not dedicated:
        what, tier = g6
        return (f"the route is {what}, and it produced nothing this run",
                f"Check the Run Log's {tier} lines; `python token_metrics.py --project \"{name}\"` re-reads it.")
    if dedicated:
        what, probe = dedicated[0]
        run = (f"`python {probe}.py`" if probe == "llama_probe"
               else f"`python check_offline_items.py {probe}`")
        return (f"the route is {what}, and it produced nothing this run",
                f"Check the Run Log for it; {run} shows what the source answers.")

    # ===== A BUYBACK TOKEN COUNT DERIVED FROM THE $ AND THE PRICE. Added 2026-09-28. =====
    if metric == "actual_buyback_tokens" and config.buyback_tokens_from_usd(name):
        return ("DERIVED: actual_buyback_usd / same-day price_usd (config.buyback_tokens_from_usd), "
                "and one of the two produced nothing for a day this run",
                "Resolve actual_buyback_usd (a restatement of holders_revenue_usd) or price_usd; "
                "this row fills from them with no source of its own.")

    # ===== R21 (item 5): A BUYBACK READ FROM THE PROJECT'S OWN BUYBACK CONTRACT (config.MEASURED_BUYBACK chain_metric) =====
    mb = (getattr(config, "MEASURED_BUYBACK", {}) or {}).get(name) or {}
    if metric in ("actual_buyback_tokens", "actual_buyback_usd") and mb.get("chain_metric"):
        return (f"READ ON CHAIN: {mb.get('chain_label', 'the buyback contract')} — {mb['chain_metric']} (the PENDLE "
                f"bought, dated the day bought; fetch/pendle_buyback_chain.py), and it produced nothing for a day this "
                f"run; the per-epoch amounts stand in only where it holds no row",
                f"Check the Run Log's pendle_buyback_chain line for {name}; it resumes from its last block next run.")

    # ===== THE LAST-INFLOW DATE IS A BY-PRODUCT OF THE BUYBACK SCAN. Added 2026-09-28. =====
    # It has no source of its own: fetch/logscan.py writes it beside actual_buyback_tokens from
    # the same reconciled scan, so its gap is that scan's gap.
    if metric == "buyback_last_inflow_date":
        scan = next((s for s in project.get("log_scans") or []
                     if s.get("metric") == "actual_buyback_tokens"), None)
        where = f"log_scans.{scan['key']}" if scan else "the buyback inflow scan"
        return (f"written by {where} beside actual_buyback_tokens, from the same reconciled "
                f"Transfer scan — it produced nothing this run, so see that row's reason",
                "Resolve actual_buyback_tokens; this date fills from the same scan.")

    # ===== THE BUYBACK PAIR ANSWERS FROM ITS ROUTE, NEVER FROM "no contract of kind ...". =====
    # Added 2026-09-23. Seven projects gapped on actual_buyback_* with variants of "no contract
    # of kind 'buyback_fund_balance' declared", and for none of them was that the reason: Maple
    # HAS the fund address, Pendle's buyback has no wallet by design, GEODNET's is the burn.
    # The route already knows the answer (config.buyback_route); this makes the row say it.
    #
    # AND actual_buyback_usd NEVER GAPS ON ITS OWN. Where tokens is unavailable, usd inherits the
    # same reason and points at it; where tokens exists, usd is tokens x price on the flow's own
    # date, so a usd gap beside a tokens figure is a PRICE gap and says so.
    if metric in ("actual_buyback_tokens", "actual_buyback_usd"):
        answer = _buyback_gap_reason(project, metric, scrape_entries)
        if answer:
            return answer

    if metric in PRO_PAYWALLED:
        # ===== THE PAYWALL IS THE LAST EXPLANATION, NOT THE FIRST. Fixed 2026-09-23. =====
        # This branch returned "DefiLlama emissions/unlocks is Pro tier only" for every project,
        # and it was the wrong obstacle on nearly all of them: it sends the reader to buy a
        # $300/mo plan for a figure that either has a declared schedule already, is not minting
        # at all, or does not exist. A reason that names the wrong obstacle is worse than none,
        # because it looks actionable and somebody acts on it.
        model = config.emissions_model(name)
        if model:
            caveat = ("" if model.get("sourced") else
                      f" CLASSIFIED, NOT YET SOURCED — declared by "
                      f"{model.get('declared_by', 'review')} and not re-confirmed against "
                      f"{name}'s own material, so treat the model as the current best reading "
                      f"rather than settled.")
            note = model.get("note", "")
            if model["model"] == "minted":
                return (f"EMISSIONS ARE MINTING HERE, so this metric is the issuance route and "
                        f"not a second source: see gross_issuance_tokens. {note}{caveat}",
                        "Nothing to buy. If gross_issuance_tokens is itself unresolved, that is "
                        "the one row to fix; this one follows from it.")
            if model["model"] == "distributed_from_premint":
                # ===== THE RELEASE IS MEASURED ON FIVE PROJECTS, AND THE ROW SAYS SO. 2026-09-23. =====
                # "NOT MINTING" was the whole answer, and on the projects that carry
                # pool_release_tokens it sent the reader away from the one figure that measures
                # the release. It is NOT aliased in: d(circulating) - d(total) carries investor,
                # team and ecosystem unlocks as well as reward distribution, so it is a ceiling on
                # emissions rather than emissions — a restatement would put unlock figures in an
                # emissions cell as a displayed number. The row points; it does not copy.
                # DECIDED, not deferred: config.EMISSIONS_ALIAS_DECLINED (2026-09-24).
                reopened = (config.EMISSIONS_ALIAS_DECLINED.get("reopened") or {}).get(project["name"])
                if reopened:
                    pref = (config.metric_restatements(project["name"]).get("emissions_tokens")
                            or {}).get("source_prefix", "the measured release")
                    return (f"RESTATED FROM THE MEASURED RELEASE ({reopened['by']}, "
                            f"{reopened['on']}: {reopened['what']}), and {pref} produced nothing "
                            f"for this window. The derived d(circulating) - d(total) fallback is "
                            f"never copied here: it carries unlocks as well as rewards.{caveat}",
                            "See pool_release_tokens' own row: its measured leg is what fills this.")
                if "pool_release_tokens" in config.metrics_for_project(project):
                    decided = config.EMISSIONS_ALIAS_DECLINED
                    return (f"NOT MINTING — the supply already exists and is being RELEASED, and the "
                            f"release IS measured on this project: pool_release_tokens = "
                            f"d(circulating_supply) - d(total_supply), the tokens leaving pre-minted "
                            f"pools each period. {note} That figure is a CEILING on emissions, not "
                            f"emissions itself — it also carries investor, team and ecosystem "
                            f"unlocks, which is why this column is not aliased to it (DECIDED "
                            f"{decided['decided_on']}, not deferred — see "
                            f"EMISSIONS_ALIAS_DECLINED in config.py). DefiLlama's "
                            f"unlocks feed is the wrong shape for either quantity: the Pro tier "
                            f"would not answer this.{caveat}",
                            "Read pool_release_tokens for the release (if that row is empty, its "
                            "own Gap Report row says why). Emissions proper need the reward pool's "
                            "OUTFLOW history — a Dune query on the distribution wallet, not a "
                            "balance read. Do NOT derive it from total supply.")
                return (f"NOT MINTING — the supply already exists and is being RELEASED. {note} "
                        f"Total supply does not move, so a supply delta cannot see it, and "
                        f"DefiLlama's unlocks feed is the wrong shape for it too: the Pro tier "
                        f"would not answer this question.{caveat}",
                        "The route is the release schedule where one is published, or the "
                        "holding wallet's OUTFLOW history (a Dune query, not a balance read). "
                        "Do NOT derive it from total supply.")
            if model["model"] == "vesting_complete":
                return (f"THE EMISSION HAS FINISHED. {note}{caveat}",
                        "Confirm the schedule's end date from the protocol's own material and "
                        "record it; a zero from then on is a fact about the schedule rather "
                        "than a measurement that failed.")
            if model["model"] == "none":
                return (f"NO EMISSION MECHANISM. {note}{caveat}",
                        "Nothing to source. If this is wrong, the emission schedule is the thing "
                        "to find — not an emissions feed.")
        return (PRO_PAYWALLED[metric] + " (and this project has no emissions_model declared, so "
                "no better explanation is available — classifying it is the first step)",
                f"Add a sources.yaml entry pointing at the protocol's own emissions page, or a Dune query id "
                f"in config.py under {name}.")

    if 1 in tiers and metric in TIER1_SOURCE:
        api, field = TIER1_SOURCE[metric]
        if not project.get(field):
            if api == "DefiLlama":
                # ** "ADD A SLUG IF DEFILLAMA COVERS IT" IS THE WRONG INSTRUCTION ONCE SOMEONE HAS
                # LOOKED. ** It reads as unfinished work on a project that has been checked and is
                # not listed, and the next person repeats the search. Where the check has been
                # done and recorded, the row says so and names what was tried.
                checked = project.get("defillama_listing_checked") or {}
                if checked.get("status") == "listed_not_used":
                    # R41: DefiLlama lists the project, but what it measures is not this metric's quantity; the
                    # choice of source is Jake's, recorded with the read date — never "not tracked"
                    return (f"LISTED BY DEFILLAMA, NOT USED — checked: {checked.get('slug')} on "
                            f"{checked.get('checked_on')}: {checked.get('note')}",
                            f"Nothing to wire until Jake decides whether {checked.get('slug')} is "
                            f"{name}'s {metric} source.")
                if checked.get("status") == "absent":
                    return (f"NOT TRACKED BY DEFILLAMA — checked {checked.get('checked_on')}, not "
                            f"a missing config field. DefiLlama's own adapter repositories "
                            f"({', '.join(checked.get('repos') or ())}) carry no adapter under "
                            f"any of {', '.join(checked.get('slugs_tried') or ())}.",
                            f"Nothing to add here. If {name} publishes this figure itself, a "
                            f"sources.yaml entry for {name}/{metric} is the route; otherwise this "
                            f"metric has no source and that is the settled answer.")
                return (f"not tracked by DefiLlama — no {field} in config",
                        f"If the protocol publishes this itself, add a sources.yaml entry for {name}/{metric}. "
                        f"Otherwise set {field} in config.py if DefiLlama does cover it.")
            return (f"no {field} in config",
                    f"Set {field} in config.py for {name}.")
        if 2 not in tiers:
            return (f"{api} returned no data for this series",
                    f"Check the Run Log for the {api} failure, and confirm {field}="
                    f"{project.get(field)!r} is still correct.")

    # A metric served by a node API read (TRON's BURN_TRX) has a source configured; if it produced
    # nothing the adapter has already raised a specific gap naming the failure.
    # ===== A DECLARED TRANSFER-EVENT SCAN THAT PRODUCED NOTHING. 2026-09-24. =====
    # fetch/logscan.py raises its own specific gap on every failure path (no key, refused,
    # unreconciled, held on attribution), and those win over this. This answers only when the
    # scan did not run at all this pass.
    scan = next((sc for sc in project.get("log_scans") or [] if sc.get("metric") == metric
                 or sc.get("direct_metric") == metric
                 or (sc.get("decompose") or {}).get("metric") == metric
                 or (sc.get("decompose") or {}).get("aps_metric") == metric
                 or (sc.get("decompose") or {}).get("aps_reward_metric") == metric), None)
    if scan:
        return (f"read from Transfer events {'INTO' if scan['direction'] == 'in' else 'OUT OF'} "
                f"{', '.join(scan['holders'])} on {scan['chain']} (log_scans.{scan['key']}) via a "
                f"block-explorer API; the scan produced nothing this run and raised no gap of its "
                f"own, so it did not run this pass.",
                "Check that the 'explorer' adapter ran (a --sources filter excludes it) and that "
                "ETHERSCAN_API_KEY / BLOCKSCOUT_API_KEY are in .env.")
    node_api = project.get("node_api") or {}
    # P4-Q7 FIX (Jake 2026-11-03): THE tokenDetails COMPONENT SERIES (evidence, no headline) are captured daily FROM NOW ON
    # — every other address listed in tokenDetails.nonCirculatingUserBalances, and the Foundation / Community Grants
    # wallets read in the same run. No source serves a past day (tokenDetails and the wallet reads return today's value
    # only), so the days before the capture began STAY GAPS — never filled, never 0.
    for r in node_api.get("extra_reads") or []:
        listed = {str(m): str(a) for a, m in (r.get("noncirc_listed_metrics") or {}).items()}
        walls = {str(w["metric"]): w for w in (r.get("exclude_wallets") or []) if w.get("metric")}
        if metric in listed or metric in walls:
            what = (f"the balance listed for {listed[metric]} in tokenDetails.nonCirculatingUserBalances"
                    if metric in listed else
                    f"the {walls[metric].get('label', metric)} wallet read beside tokenDetails (spot + staked)")
            return (f"captured daily from tokenDetails from now on (P4-Q7, 2026-11-03): {what}; no past-day source — "
                    f"tokenDetails and the wallet reads serve today's value only, so the days before the capture "
                    f"began stay gaps",
                    "Nothing to backfill. A day the run missed stays a gap; read the hypercore_info lines in the Run "
                    "Log for that day ('listed but not stored', or a FAIL line naming the address).")
    # A SECOND FIELD FROM A RESPONSE ALREADY FETCHED — say which, so nobody hunts for a source.
    se = project.get("spendle_epochs") or {}
    if se and metric in (se.get("metric"), se.get("apr_metric"), se.get("epoch_apr_metric")):
        return ("Pendle's spendle/data epoch read is configured but stored nothing this run",
                f"Read the pendle_api lines in the Run Log for {name}: a units refusal prints the raw values.")
    # Aerodrome's voter rewards per epoch and Voter.totalWeight (fetch/aero_voter.py, Jake's run 2026-10-08 11:27)
    ve = project.get("voter_epochs") or {}
    if ve and metric in (ve.get("usd_metric"), ve.get("unpriced_metric"), ve.get("apr_metric"), ve.get("weight_metric"),
                         ve.get("fees_metric"), ve.get("bribes_metric"), ve.get("illiquid_fees_metric"),
                         ve.get("illiquid_bribes_metric")):
        return ("the voting-reward contracts' epoch read (fetch/aero_voter.py: tokenRewardsPerEpoch through Multicall3, "
                "Voter.totalWeight) is configured but stored nothing this run",
                f"Read the aero_voter lines in the Run Log for {name}; `python check_offline_items.py "
                f"aerodrome_voter_rewards` runs the same read and prints each step.")
    # R9.4: the incentives an issuer wallet created — written by the v3 epoch tier only (fetch/aero_v3.py: the creator
    # of each IncentiveStreaming programme); the legacy voter never read a funder
    if ve and metric == ve.get("issuer_bribes_metric"):
        return ("written by the v3 voter-epoch read only (fetch/aero_v3.py epoch tier: each incentive programme's "
                "creator against Aerodrome's filing wallets) — no v3 epoch is stored yet, and the legacy voter's "
                "epochs carry no funder",
                f"Nothing to do by hand: the aero_v3_epoch tier continues its log scan each run (read its line in the "
                f"Run Log for {name}); a legacy epoch stays without this figure.")
    vi = (project.get("nearblocks") or {}).get("validators_info") or {}
    if vi and metric == vi.get("metric"):
        return (f"NearBlocks {vi['path']} ({vi['field']}, once a day) is configured but stored nothing this run",
                f"Read the nearblocks lines in the Run Log for {name}; a 401 is the key "
                f"({(project.get('nearblocks') or {}).get('key_env')}).")
    if project.get("reward_vault_rates") and metric in ("reward_emission_rate_annual", "emissions_tokens",
                                                        "reward_rate_ends_unix"):
        return ("the RewardVault's getRewardBuckets() read is configured but stored nothing this run",
                f"Read the reward_vault lines in the Run Log for {name}.")
    bf = next((sp for sp in project.get("balance_flows") or [] if sp.get("metric") == metric), None)
    if bf:
        return (f"the {bf['key']} balance flow (inflows minus the change in the wallets' daily "
                f"balances) is configured but stored nothing this run",
                f"Read the balance_flow lines in the Run Log for {name}; a refused historical "
                f"balanceOf means the {bf['chain']} endpoint is not archive — run "
                f"check_offline_items.py geod_archive_probe.")
    es = project.get("etherscan_supply") or {}
    if metric in (es.get("burn_metric"), es.get("supply_metric"), es.get("stake_metric")):
        return ("Etherscan stats/ethsupply2 is configured (one call gives BurntFees and the supply "
                "components) but stored nothing this run",
                f"Read the etherscan_supply lines in the Run Log for {name}: 'refused' quotes "
                f"Etherscan's message (a rate limit, the key, or a plan); or run "
                f"check_offline_items.py etherscan_ethsupply2.")
    bcn = project.get("staked_eth_beaconchain") or {}
    if metric in {bcn.get(k) for k in ("metric", "count_metric", "yield_metric")} - {None}:
        # R20 (Jake 2026-11-24): beaconcha.in's v2 API is the route; the public beacon node the cross-check
        return ("staked ETH, the validator count and the ETH.STORE yield are read from beaconcha.in's v2 API (R20; "
                f"{bcn.get('key_env')} in .env) — nothing stored this run. Without the key, or inside its declared "
                "cooldown, only staked ETH is read (the public beacon node, today's state) and only while the series "
                "holds no beaconcha.in row",
                f"Read the beacon_api lines in the Run Log for {name}: 'unconfigured' names the missing key (a free "
                f"30-day trial key from beaconcha.in/user/api-key-management goes in .env as {bcn.get('key_env')}=...), "
                f"'cooldown' the day it ends, a refusal the day and why. Past days fill by themselves from "
                f"{bcn.get('history_from')} (one request a day of history); staked_eth_rebuild.py is not needed.")
    if metric == (project.get("staked_eth_node") or {}).get("metric"):
        return ("ETH staked (Σ actual balances of all validators at the finalized state, a public beacon node — "
                "P5-1.12) stored nothing this run; the node serves today only",
                f"Read the beacon_api line in the Run Log for {name}: it names the endpoint's refusal.")
    efw = project.get("ef_wallets") or {}
    if metric in {efw.get("held_metric"), efw.get("inferred_metric"), (efw.get("stake") or {}).get("metric")} - {None}:
        return ("the Ethereum Foundation's wallets (ETH + WETH at one finalized block; its validators' balances by "
                "public key) are read once a day, keyless (fetch/ef_wallets.py, R18) — nothing stored this run",
                f"Read the ef_wallets lines in the Run Log for {name}: each names the endpoint or the wallet that was "
                f"not read. Past days of the held series: python -m fetch.ef_wallets --backfill.")
    ach = project.get("aethir_chain") or {}
    if metric in {ach.get("unvested_metric"), ach.get("vester_metric"), ach.get("held_metric"), ach.get("inferred_metric"),
                  (ach.get("stake") or {}).get("metric"), (ach.get("stake") or {}).get("eath_metric"),
                  (ach.get("burn") or {}).get("metric"), (ach.get("burn") or {}).get("stock_metric")} - {None}:
        return ("Aethir's vesting stock, issuer wallets and issuer stake (Ethereum, one finalized block; the past days "
                "from the ATH Transfer logs) and its daily fee burn (Arbitrum, the burn contract's transfers to 0x…dEaD) "
                "are read once a day, keyless (fetch/aethir_chain.py, R20) — nothing stored this run",
                f"Read the aethir_chain lines in the Run Log for {name}: each names the endpoint, the wallet or the "
                f"check that refused the read (a re-scheduled vesting; logs that do not sum to a balance). The live "
                f"tables: python -m fetch.aethir_chain.")
    if metric == ((project.get("staked_eth_rebuild") or {}).get("fallback") or {}).get("marker_metric"):
        return ("no change of quantity is declared for staked ETH: the row is stored only by staked_eth_rebuild.py "
                "--apply when its ±1% overlap test did not pass (R18)",
                "Nothing to do unless validatorqueue's series is stale: then run python staked_eth_rebuild.py --apply.")
    if metric in {(project.get("staked_eth_primary") or {}).get(k) for k in ("metric", "count_metric")} - {None}:
        return ("the validator count is read from beaconcha.in's v2 epoch endpoint (R20) — nothing stored this run",
                f"Read the beacon_api lines in the Run Log for {name} (the key, the cooldown or the refusal).")
    se = project.get("staked_eth") or {}
    if metric == se.get("metric"):
        if se.get("retired"):
            return ("ETH staked: validatorqueue.com's GitHub history is RETIRED (R20; stale since 2026-10-25) — the "
                    "series continues on beaconcha.in's v2 API by its declared handover",
                    f"Read the beacon_api lines in the Run Log for {name}.")
        return ("ETH staked (beaconcha.in finalized votedether, via validatorqueue.com's GitHub history) is "
                "configured but stored nothing this run",
                f"Read the validatorqueue line in the Run Log for {name}: 'stopped updating' means the "
                f"repo's newest row has aged; 'units changed' means a row's staked / supply disagreed with "
                f"its own staked_percent.")
    if metric in (es.get("consensus_metric"), es.get("consensus_flow")):
        return ("Etherscan stats/ethsupply2 Eth2Staking (cumulative consensus rewards) is configured "
                "but stored nothing this run; the flow needs an earlier-dated reading as well",
                f"Read the etherscan_supply lines in the Run Log for {name}. The flow fills from the "
                f"second day of readings.")
    fall = next((r for r in (node_api.get("extra_reads") or []) if r.get("supply_fall_metric") == metric), None)
    if fall:
        return (f"the fall in tokenDetails.totalSupply ({fall.get('metric')}) since the last dated "
                f"reading; nothing stored this run",
                "It needs two readings on different days; read the hypercore_info lines in the "
                "Run Log — a RISE in totalSupply is refused, not stored.")
    fut = next((r for r in (node_api.get("extra_reads") or []) if r.get("future_emissions_metric") == metric), None)
    if fut:
        return (f"read from the same tokenDetails response as {fut.get('metric')} "
                f"(futureEmissions) but stored nothing this run",
                "Read the hypercore_info lines in the Run Log — tokenDetails needs the token id "
                "from spotMeta, and a missing futureEmissions field is logged by name.")
    evm = next((r for r in (node_api.get("extra_reads") or []) if r.get("shape") == "evm_native_balance"
                and metric in (r.get("metric"), r.get("derive_flow_metric"))), None)
    if evm:
        return (f"HyperEVM eth_getBalance of {evm['address']} ({evm['metric']}) stored nothing this run"
                + ("; the flow is its day-on-day rise and needs an earlier-dated reading as well"
                   if metric == evm.get("derive_flow_metric") else ""),
                f"Read the hypercore_info lines in the Run Log; endpoints {', '.join(evm['endpoints'])}. "
                f"Spec on file: {evm.get('source_url')}")
    # extra_reads share the node and carry their own kind (NEAR's view_account balance).
    extra = {r.get("metric"): r.get("kind") for r in (node_api.get("extra_reads") or [])}
    if node_api and metric in extra:
        return (f"node API read ({extra[metric]}) is configured but returned nothing this run",
                f"Check the node_api endpoints and this read's accounts/field in config.py for "
                f"{name}. Spec on file: {next((r.get('spec_url') for r in node_api.get('extra_reads') or [] if r.get('metric') == metric), None) or 'none'}")
    if node_api and metric in (node_api.get("metric"), "gross_burn_tokens"):
        return (f"node API read ({node_api.get('kind')}) is configured but returned nothing this run",
                f"Check the node_api endpoints, path and response_keys in config.py for {name}. "
                f"Sources on file: {', '.join(node_api.get('source_urls') or []) or 'none'}")

    # A burn that happens at the protocol level has no address to read, so "no contract declared"
    # would be the wrong explanation entirely — the fix is a different SOURCE, not a missing address.
    if metric in ("gross_burn_tokens", "burn_address_balance"):
        # ===== A LOG-SCAN ROUTE EXISTS: SAY WHAT BLOCKS IT, NOT "add a sources.yaml entry". =====
        # Added 2026-09-23. Sky's burn_read_method is protocol_level (no dead address to read),
        # which is TRUE and used to be the whole answer — until contracts.burn_logs was wired
        # to read the burn from Transfer-to-zero logs. With that route on file, the row was still
        # telling the reader to go and find a dashboard, while the actual blocker (the provider's
        # 10-block eth_getLogs cap, recorded on the contract's own scan_blocked_* entry) went
        # unmentioned. This branch runs FIRST so a declared log route always speaks for itself.
        for key, c in (project.get("contracts") or {}).items():
            if c.get("kind") != "burn_transfer_logs":
                continue
            logs = c.get("burn_logs") or {}
            blocked = next((v for k, v in logs.items() if k.startswith("scan_blocked")), None)
            if blocked:
                ways = "; ".join(blocked.get("ways_out") or ())
                return (f"read from Transfer-to-zero LOGS on contracts.{key}, and the scan is "
                        f"BLOCKED: {blocked.get('provider')} caps eth_getLogs at "
                        f"{blocked.get('eth_getLogs_max_range')} blocks per request "
                        f"({blocked.get('evidence')}) — {blocked.get('requests_needed')} would "
                        f"be needed. {blocked.get('do_not')}",
                        f"A logs endpoint above the cap: {ways}. Nothing in config is missing; "
                        f"the route is wired and waiting on the provider. SINCE 2026-09-24 the "
                        f"scan goes to a block-explorer API FIRST (no range cap) when "
                        f"ETHERSCAN_API_KEY or BLOCKSCOUT_API_KEY is in .env — if this row still "
                        f"shows with a key set, the Run Log line for {key} says what the explorer "
                        f"answered.")
            return (f"read from Transfer-to-zero LOGS on contracts.{key}; the scan produced "
                    f"nothing this run — check the Run Log for the chain adapter's row.",
                    f"See contracts.{key} and the chain adapter's Run Log line for the cause.")
        method = project.get("burn_read_method")
        if method in ("protocol_level", "undetermined", "native_balance"):
            note = project.get("burn_read_note", "")
            headline = {
                "protocol_level": "burn happens at the PROTOCOL LEVEL with no transfer — there is no address "
                                  "balance to read",
                "undetermined": "burn MECHANISM is undetermined — it is not established whether the current "
                                "burn is a transfer or a protocol-level destruction",
                "native_balance": "burn total sits in a native (non-ERC-20) balance the EVM adapter cannot read",
            }[method]
            return (f"{headline}. {note}".strip(),
                    f"Add a sources.yaml entry for {name}/{metric} pointing at the chain-data or dashboard "
                    f"source that publishes it. Do NOT add a burn-address contract entry — reading a dead "
                    f"address here returns other people's discarded tokens, not the protocol burn.")

    # A METRIC THAT EXISTS ONLY BECAUSE A CONTRACT WAS REDIRECTED TO IT (metric_override) has no
    # kind of its own to look up, so it fell through to "no source configured" — false: the
    # contract is right there. Maple's treasury_holding_tokens_chain, 2026-09-24.
    redirected_here = [k for k, c in (project.get("contracts") or {}).items()
                       if c.get("metric_override") == metric]
    if redirected_here:
        return (f"contract {redirected_here[0]} serves this metric (metric_override) and wrote "
                f"nothing this run",
                "See the chain adapter's Run Log line for that contract.")
    # A COMPONENT STORED ON ITS OWN (Round G 2.8, component_metric): the same read as the sum it feeds
    component_of = [k for k, c in (project.get("contracts") or {}).items() if c.get("component_metric") == metric]
    if component_of:
        return (f"contract {component_of[0]} serves this metric (component_metric, its own row beside the sum) and "
                f"wrote nothing this run",
                "See the chain adapter's Run Log line for that contract; archive_backfill.py --run fills its history.")

    want_kind = METRIC_CONTRACT_KIND.get(metric)
    if 2 in tiers and want_kind:
        contracts = project.get("contracts") or {}
        # metric_override redirects a contract's kind away from its normal metric (a net_of_burn
        # project's token contract serves total_supply_gross, not total_supply; Maple's treasury
        # read did the same thing for three days in September 2026). Without this check, a kind
        # match alone would credit BOTH
        # metric names with the same contract: "(override or metric) == metric" is true only when
        # there is no override (an ordinary contract serves whatever its kind normally means) or
        # when the override explicitly targets THIS metric.
        matching = [k for k, c in contracts.items()
                   if c.get("kind") == want_kind and (c.get("metric_override") or metric) == metric]
        # A contract of the right kind that exists but is DELIBERATELY redirected elsewhere is a
        # different situation from no contract at all — "no contract of kind X declared" would be
        # false (one is declared) and would send the reader to add a duplicate. This metric
        # genuinely has no tier 2 route BY DESIGN, so fall through to tier 3 below instead of
        # returning a wrong reason.
        redirected_elsewhere = any(
            c.get("kind") == want_kind and c.get("metric_override") and c.get("metric_override") != metric
            for c in contracts.values())
        if not matching and not redirected_elsewhere:
            if name in NON_EVM:
                return (f"no contract read possible — {name} is not EVM, so the tier 2 web3 path does not apply",
                        f"Use the protocol's own dashboard: add a sources.yaml entry for {name}/{metric}.")
            return (f"no contract of kind {want_kind!r} declared in config",
                    f"Add the contract to contracts in config.py for {name}, with the source URL and the date "
                    f"you verified it on the protocol's own docs.")
        if matching:
            ambiguous = [k for k in matching if contracts[k].get("ambiguous")]
            if ambiguous:
                spec = contracts[ambiguous[0]]
                cands = spec.get("candidates") or []
                return (f"contract {ambiguous[0]!r} is AMBIGUOUS — {len(cands)} addresses circulate publicly and "
                        f"none is established as correct, so none is read",
                        f"Resolve from {spec.get('source_url') or 'the protocol docs'} and replace the candidates "
                        f"list with the single confirmed address. Candidates: {', '.join(cands)}")
            unverified = [k for k in matching if not (contracts[k].get("verified"))]
            if unverified:
                return (f"contract {unverified[0]!r} is declared but NOT verified against the protocol's own docs",
                        f"Confirm {contracts[unverified[0]]['address']} on "
                        f"{contracts[unverified[0]].get('source_url') or 'the protocol docs'}, then set verified "
                        f"in config.py. Or set TOKEN_METRICS_ALLOW_UNVERIFIED=1 to read it anyway.")

            # Every matching contract is verified, so the address is not the problem. Either the chain
            # is outside the EVM adapter's reach, or the read itself failed this run.
            off_chain = [k for k in matching if contracts[k].get("chain") not in config.EVM_CHAINS]
            if off_chain:
                chains = sorted({contracts[k]["chain"] for k in off_chain})
                return (f"contract {off_chain[0]!r} is VERIFIED but sits on {', '.join(chains)}, which the EVM "
                        f"adapter cannot read",
                        f"Add a {chains[0]} adapter, or a sources.yaml entry pointing at a page that publishes "
                        f"the figure. The address itself is confirmed, so this is purely a read-path gap.")
            return (f"contract {matching[0]!r} is verified but the tier 2 read returned nothing this run",
                    f"Check the Run Log for the chain read failure, and confirm the RPC endpoints for "
                    f"{contracts[matching[0]].get('chain')} in .env.")
        # else: matching is empty but redirected_elsewhere is True — this metric has no tier 2
        # route BY DESIGN (see the comment above).
        #
        # WHERE TIER 1 IS THE ONLY REMAINING ROUTE, SAY SO INSTEAD OF FALLING THROUGH. Falling
        # through lands on tier 3's "no source configured for this metric", which is false and
        # sends the reader to write a sources.yaml entry for something a free API already
        # serves. This is live for total_supply on every net_of_burn project: the token contract
        # was re-pointed at total_supply_gross on 2026-09-22, so CoinGecko is the whole route
        # now, and a blank means CoinGecko did not answer.
        if not matching and 1 in tiers and metric in TIER1_SOURCE:
            api, field = TIER1_SOURCE[metric]
            if project.get(field):
                return (f"{api} returned no data for this series, and it is now the ONLY route — "
                        f"the tier 2 contract read is deliberately redirected to a different "
                        f"metric for this project (metric_override), so there is no chain "
                        f"fallback here by design",
                        f"Check the Run Log for the {api} failure and confirm {field}="
                        f"{project.get(field)!r}. Do NOT add a sources.yaml entry or a second "
                        f"contract — the redirect is intentional; see config.py.")

    # ETHEREUM'S SETTLEMENT REBUILD LEGS (Round G7 item 8, config SETTLEMENT_REBUILD.ethereum_rebuild)
    er = config.SETTLEMENT_REBUILD.get("ethereum_rebuild") or {}
    if er and project["name"] == er.get("project") and metric in (er["legs"]["nft"], er["legs"]["p2p"]):
        if metric == er["legs"]["nft"]:
            return (f"DefiLlama {er['nft_endpoint']} (tier eth_nft_volume) has stored no day yet",
                    "A routine run reads it (keyless, once a day); the Run Log line eth_settlement says what came back.")
        if not er["p2p"].get("approved"):
            return ("the P2P leg (BigQuery crypto_ethereum, tier eth_p2p_bigquery) is NOT APPROVED — it dry-runs only and "
                    "logs the bytes a week and the validation window would cost",
                    "Jake's decision: read the dry-run bytes in the Run Log, then set SETTLEMENT_REBUILD['ethereum_rebuild']"
                    "['p2p']['approved'] = True (weekly), or hand-run sql/ethereum/bigquery_p2p_daily.sql and save the CSV "
                    "in data/ethereum/ (RUNBOOK 11ch).")
        return ("the P2P leg (BigQuery crypto_ethereum) has no valued day yet — it needs Jake's Application Default "
                "Credentials and a stored Ethereum price_usd for each day",
                "Run `gcloud auth application-default login` (RUNBOOK 11n); the weekly turn reads the validation window "
                "first, then each complete week.")
    # PLUME'S SETTLEMENT REBUILD AND REWARD PAYOUTS (Jake, 2026-10-01).
    if metric == ((project.get("settlement_rebuild") or {}).get("p2p_metric")):
        if (project.get("settlement_rebuild") or {}).get("engine") == "bigquery":
            return ("NEAR's P2P aggregate (fetch/near_bigquery.py, Google's public BigQuery dataset) has no "
                    "valued day yet — it needs Jake's Application Default Credentials on the machine that runs it",
                    "Run `gcloud auth application-default login` and `gcloud auth application-default set-quota-project "
                    "near-data-510309` (RUNBOOK 11n), then `python token_metrics.py --seed near_bigquery`.")
        return ("Plume's P2P transfer scan (fetch/plume_settlement.py) has no complete day stored yet",
                "Run `python token_metrics.py --seed plume_settlement` once (~1.5h); routine runs top it up.")
    # NEAR EX-KAI-CHING ACTIVITY (Jake's probes7, 2026-10-02): BigQuery, signers *.kaiching counted apart.
    ax = (project.get("near_bigquery") or {}).get("activity_ex") or {}
    if metric in (ax.get("metric"), ax.get("excluded_metric")):
        return ("NEAR's ex-Kai-Ching activity (fetch/near_bigquery.py, transactions by signer) has no day yet — "
                "it needs Jake's Application Default Credentials on the machine that runs it",
                "Run `gcloud auth application-default login` (and set-quota-project near-data-510309 if reminded), "
                "then a routine run: yesterday first, then the year in one backfill query (~25 GB expected).")
    # ETHEREUM'S EXECUTION REWARD WITH MEV (Jake, 2026-10-02): the relay data APIs + ETHEREUM_RPC_URL.
    if project.get("mev_relays") and metric in ("mev_relay_value_eth", "execution_rewards_eth", "mev_relay_block_share"):
        return ("the MEV-Boost relay scan (fetch/mev_relays.py) has no complete day stored yet",
                "Run `python token_metrics.py --seed mev_relays --seed-days 90` first (then without --seed-days "
                "for the year); the non-relay leg is estimated from stored DefiLlama fees - burn. Routine runs "
                "top it up. `python check_offline_items.py mev_relays` checks each relay and prices the seed.")
    # CHAINLINK'S FEE LINES THAT BYPASS THE AGGREGATOR (Jake, 2026-10-05): explorer log scans.
    if project.get("chainlink_fee_lines") and metric in (
            "customer_revenue_ccip_legacy_usd", "customer_revenue_vrf_usd",
            "customer_revenue_automation_premium_usd", "ccip_v2_fees_usd", "ccip_v2_premium_usd"):
        return ("the fee-line scan (fetch/chainlink_fees.py) has not finished every routed chain yet — a line is "
                "stored only when Ethereum, Arbitrum, Polygon, Base and OP are all read to yesterday and every "
                "event is priced; routine runs skip the scan until its one-off seed is complete",
                "Run `python token_metrics.py --seed chainlink_fees` (no time budget; resumes from "
                ".cache/logscan/chainlink-fees.json if interrupted). After it, routine runs read a day or two of "
                "logs; the Run Log's chainlink_fees lines name any chain or line still open.")
    comp = (project.get("customer_revenue_components") or {})
    # A LINE OF ITS OWN FROM ONE DEFILLAMA SLUG (alignment round 2026-10-13: NEAR Intents revenue / fees, Pendle Boros
    # fees) — not a leg of a customer-revenue sum
    own = next((c for c in project.get("defillama_component_slugs") or () if c.get("metric") == metric), None)
    if own and not comp:
        return (f"DefiLlama summary/fees/{own['slug']} ({own.get('data_type', 'dailyFees')}) stored nothing for it "
                f"this run",
                f"Read the Run Log's DefiLlama line for '{metric}'; the endpoint is free and needs no key.")
    if metric == comp.get("metric") or own:
        return ("customer revenue is summed only on days the aggregator core and every line that bypasses it hold "
                "a row; at least one leg has none stored yet",
                "See the legs' own Gap Report rows (fees_usd and the fee-line scan; Direct Requests sit inside fees_usd, P4-Q1).")
    # ASXN'S HYPERSCREENER, IN THE BROWSER (Jake, probes6 2026-10-02).
    if any(metric in {pin.get("metric"), pin.get("flow_metric"), *(pin.get("metric_by_unit") or {}).values()}
           for pg in (project.get("browser_capture") or {}).get("pages") or ()
           for pin in list(pg.get("series") or ()) + list(pg.get("scalars") or ()) + list(pg.get("tiles") or ())):
        return ("the browser route (fetch/browser_capture.py) stored nothing for it this run — one rendered page "
                "load a day; the Run Log's browser_capture line says why (units not established, a pin not found)",
                "Run `python check_offline_items.py browser_captures` and paste back the lines for this page.")
    # PHASE 3 / 4 (overnight 2026-10-12): the business series and market share, fetch/business.py
    if any(metric == s["metric"] for s in config.BUSINESS_SERIES.get(name) or ()):
        spec = next(s for s in config.BUSINESS_SERIES[name] if s["metric"] == metric)
        return (f"fetch/business.py ({spec['route']} route) stored nothing for it this run — source: "
                f"{spec['source_kind']}",
                "Check the Run Log's business line for this project: it names the route and what came back.")
    if metric in ("market_share_2_pct", "market_share_2_category_usd") and name in config.MARKET_SHARE_2:
        return ("fetch/business.py stored no second-basis market share this run — a chain in the 13-chain fee set "
                "may not have answered", "Check the Run Log's business market_share_2_pct line for this project.")
    if metric in ("market_share_pct", "market_share_category_usd") and (config.MARKET_SHARE.get(name) or {}).get(
            "how") == "rwa_turn":
        return ("the weekly RWA turn (fetch/llama.DefiLlama.rwa_share, tier defillama_rwa_share) has not completed — "
                "one /protocol call per RWA-category protocol (~180) until all are read, stored only when the whole pass completes (it resumes across runs from the cache)",
                "Check the Run Log's defillama market_share_pct line: IN PROGRESS n of N, or the protocols that failed.")
    if metric == "plume_airdrop_claims_tokens" and name == "Plume":
        return ("the campaign-filtered claims read (fetch/plume_claims.py, rpc.plume.org) stored nothing this run — it "
                "stores only when both campaigns reconcile to the wei",
                "Check the Run Log's plume_claims line: it names a campaign that did not reconcile, or the RPC error.")
    if metric in ("market_share_pct", "market_share_category_usd") and name in config.MARKET_SHARE:
        return ("fetch/business.py stored no market share this run — a declared peer may not have answered "
                f"({config.MARKET_SHARE[name].get('basis', '')[:120]})",
                "Check the Run Log's business market_share_pct line for this project: it names the peer that failed.")
    pay = (project.get("plume_staking") or {}).get("payouts") or {}
    if metric == pay.get("metric"):
        return ("the staking treasury's RewardDistributed scan (fetch/plume_staking.py) stored nothing this run",
                "Check the Run Log's plume_staking lines: getTreasury() and the explorer logs call.")
    # TRADING THROUGHPUT LEGS (Jake, 2026-09-30): DefiLlama's chain overviews, declared per chain.
    tt = config.TRADING_THROUGHPUT
    if metric in tt["legs"]:
        spec = tt["chains"].get(name) or {}
        if metric in spec.get("covered", ()) and metric not in tt["endpoints"]:
            return ("Hyperliquid's own info API candles (fetch/hl_candles.py) stored nothing this run",
                    "Check the Run Log's hl_candles line; the first year comes from "
                    "`python token_metrics.py --seed hl_candles`.")
        if metric in spec.get("covered", ()):
            path = tt["endpoints"][metric].format(slug=spec["slug"])
            return (f"DefiLlama {path} returned nothing usable this run" +
                    (" — the derivatives route is PRO-ONLY in DefiLlama's current docs" if "derivatives" in path else ""),
                    f"Check the Run Log's defillama line for {name}/{metric}; the response's chain must "
                    f"read {spec['label']!r}.")
        return (f"DefiLlama carries no {metric} adapter on {name}: {spec.get('coverage', 'not in TRADING_THROUGHPUT')}",
                "Nothing to add: the throughput sum uses only the legs DefiLlama covers on this chain.")

    # A DERIVED METRIC HAS NO SOURCE TO CONFIGURE, so "no source configured for this metric" is
    # the wrong answer and sends the reader looking for one. It needs its INPUTS, and naming them
    # is what makes the row actionable.
    ratio = project.get("lock_ratio") or {}
    if ratio.get("metric") == metric:
        return (f"DERIVED, not fetched: {metric} is {ratio['numerator']} / {ratio['denominator']}, "
                f"and at least one of those did not arrive this run. There is no source to add.",
                f"Resolve whichever input is missing — see the Gap Report rows for "
                f"{ratio['numerator']} and {ratio['denominator']}. The ratio computes itself once "
                f"both are present in the same run.")

    # ===== THE SAME ANSWER FOR THE OTHER TWO DERIVATIONS. Added 2026-09-23. =====
    # Both are computed from other columns, so "no source configured" is the wrong instruction —
    # it sends someone to write a scraper for a figure nothing publishes.
    dur = project.get("lock_duration_proxy") or {}
    if dur.get("metric") == metric:
        return (f"DERIVED, not fetched: a PROXY computed as {dur['formula']}, and at least one "
                f"input did not arrive this run. There is no source to add.",
                f"Resolve whichever of {dur['voting_power']}, {dur['locked']} and "
                f"{dur['permanent']} is missing — see their own Gap Report rows. "
                f"{dur['permanent']} is NOT optional: a permanent lock never decays, so without "
                f"it the figure would report positions with no end date as nearly-full-length "
                f"locks.")
    bt = config.burn_total(name)
    if bt and bt["metric"] == metric:
        return (f"DERIVED AT READ TIME, not fetched: {metric} = "
                f"{' + '.join(bt['components'])}, per day, where every component has a figure. "
                f"There is no source to add.",
                f"Resolve {bt['components'][0]} first — see its own Gap Report row.")
    if metric == "pool_release_tokens":
        return ("DERIVED, not fetched: d(circulating_supply) - d(total_supply), the tokens "
                "entering circulation that were NOT newly minted. It needs both stocks in this "
                "run AND an earlier-dated reading of each to difference against. There is no "
                "source to add.",
                "Resolve whichever of circulating_supply and total_supply is missing. If both "
                "are present, the series simply has no prior reading yet and will compute on "
                "the next run — that is not a sourcing problem.")

    entry = scrape_entries.get((name, metric))
    if isinstance(entry, dict):
        # ARMED AND RETURNED NOTHING — a different problem from a missing entry, and the one the
        # old text got wrong. entry_ready() passed, so the url, method and selector are all
        # present; the scrape either did not run this pass or ran and produced no value. Naming
        # the url and the selector is what lets the reader tell those apart at a glance.
        where = f"{entry.get('method')} on {entry.get('url')}"
        sel = entry.get("anchor") or entry.get("json_path")
        return (f"sources.yaml entry EXISTS AND IS ARMED ({where}, selector {sel!r}) but no value "
                f"reached the store this run. The entry is not the problem — either tier 3 did not "
                f"run, or it ran and the page returned nothing usable.",
                f"Check the Run Log for a tier 3 row for {name}. No row at all means the scrape "
                f"never fired; a failed row names the cause (robots.txt, the browser, or the "
                f"selector not matching).")
    if entry is not None:
        return (entry, f"Complete the sources.yaml entry for {name}/{metric}.")

    if metric == "settlement_volume_usd" and name not in config.ARTEMIS_SETTLEMENT["chains"]:
        # ROUND G5 item 4: Near's and Plume's rows said "no sources.yaml entry" — Artemis covers neither chain (Jake
        # checked 2026-09-30); the route is the declared rebuild (config.SETTLEMENT_REBUILD), not a page to scrape
        rb = config.SETTLEMENT_REBUILD.get(name.lower()) or {}
        return (f"Artemis does not cover {name} (Jake checked 2026-09-30); settlement = P2P + DEX + NFT volume is to be "
                f"REBUILT (config.SETTLEMENT_REBUILD.{name.lower()}: {str(rb.get('route', 'no route declared'))[:160]}) "
                f"and is not assembled yet — its P2P leg is p2p_transfer_volume_usd",
                "Build the rebuild leg by leg and validate it against Artemis's Ethereum history before it is "
                "shown (SETTLEMENT_REBUILD.ethereum_validation); the P2P leg's own Gap Report row says what it needs.")
    if 3 in tiers or 5 in tiers:
        return ("no sources.yaml entry for this metric",
                f"Add an entry for {name}/{metric} in sources.yaml pointing at the page that publishes it.")

    if 4 in tiers:
        # A MONTHLY CROSS-CHECK SERIES IS WRITTEN BY ITS PARENT'S DUNE QUERY (Round G5 item 4: GEODNET's
        # gross_burn_tokens_dune_monthly said "no Dune query id" while query 8683175, keyed gross_burn_tokens, writes it)
        for parent, q in (project.get("dune_queries") or {}).items():
            if q.get("query_id") and config.monthly_crosscheck_metric(name, parent) == metric:
                return (f"written by Dune query {q['query_id']} (dune_queries.{parent}, monthly rows routed here); tier 4 "
                        f"is a BACKFILL — skipped once the store holds the series, so a month after the last pull is "
                        f"not read",
                        f"Re-pull the months since the last row: TOKEN_METRICS_DUNE_ALWAYS=1 python token_metrics.py "
                        f"--project {name} (spends Dune credits; DUNE_API_KEY).")
        return ("no Dune query id in config",
                f"Add a dune_queries entry for {name}/{metric} in config.py, or a sources.yaml entry if the "
                f"protocol publishes the figure itself.")

    # ROUND 3 READERS (2026-10-13): each new series names its own reader rather than "no source configured"
    r3 = {"protocol_tvl_constant_price_usd": (
              "DefiLlama /protocol/{slug} returned no `tokens` / `tokensInUsd` for this protocol this run (the TVL at "
              "the latest day's prices is computed from them — fetch/llama.py constant_price_tvl)",
              "Check the Run Log's defillama line for {name}; the protocol's own TVL row (protocol_tvl_usd) uses the "
              "same response."),
          # P3-3c (2026-11-02): the start-of-window constant-price ratio and its price coverage, from the same response
          "protocol_tvl_cp_window_ratio": (
              "DefiLlama /protocol/{slug} returned no `tokens` / `tokensInUsd` for this protocol this run (the TVL "
              "change at start-of-window prices is computed from them — fetch/llama.py window_start_price_tvl)",
              "Check the Run Log's defillama line for {name} (protocol_tvl_cp_window_ratio); the protocol's own TVL row "
              "(protocol_tvl_usd) uses the same response."),
          "protocol_tvl_cp_window_coverage": (
              "DefiLlama /protocol/{slug} returned no `tokens` / `tokensInUsd` for this protocol this run (the share of "
              "the latest day's TVL priced on each start day is computed from them — fetch/llama.py "
              "window_start_price_tvl)",
              "Check the Run Log's defillama line for {name} (protocol_tvl_cp_window_ratio); the protocol's own TVL row "
              "(protocol_tvl_usd) uses the same response."),
          "staker_yield_community_pool": (
              "the RewardVault read (fetch/reward_vault.py) stored no community-pool rate this run — it needs "
              "getRewardBuckets() and CommunityStakingPool.getTotalPrincipal() at the same block",
              "Check the Run Log's rewardvault line for {name} (an RPC failure, or a pool whose typeAndVersion is not "
              "CommunityStakingPool)."),
          "boros_volume_usd": (
              "the Boros reader (fetch/boros.py, api-boros.pendle.finance) stored nothing this run — it reads once a "
              "day, at the API's own pace (one export every 6.5 s; the first run ~22 min)",
              "Check the Run Log's boros_api line for {name}: a 429 waits the minute out; a failure stores nothing "
              "(a market missing would understate the day).")}
    # ROUND G8 READERS (2026-10-20): Pendle TVL by maturity, CCIP token value, subsidy targeting by pool
    for m in ("tvl_maturity_le_30d_usd", "tvl_maturity_31_90d_usd", "tvl_maturity_91_180d_usd",
              "tvl_maturity_gt_180d_usd", "tvl_maturity_total_usd"):
        r3[m] = ("the Pendle maturity reader (fetch/pendle_maturity.py, api-v2.pendle.finance) has not stored this day — "
                 "a day is stored only once every market live that day has been read and holds a point (the first "
                 "read takes 4-5 runs)",
                 "Check the Run Log's pendle_maturity line for {name}: it says how many markets remain, or names the "
                 "market whose missing point refused the day.")
    for m in ("ccip_token_value_usd", "ccip_token_transfers"):
        r3[m] = ("the CCIP reader (fetch/ccip_value.py, api.ccip.chain.link + coins.llama.fi) has not closed this day — a "
                 "day is stored once the message walk has passed below it; a day whose unpriced share is above "
                 "max_unpriced_share is refused",
                 "Check the Run Log's ccip_value line for {name}; the history is filled by python token_metrics.py "
                 "--seed ccip_value.")
    for m in ("subsidy_fee_cover_pools", "subsidy_emissions_to_covered_share", "subsidy_emissions_usd"):
        r3[m] = ("the subsidy-targeting reader (fetch/subsidy_targeting.py) stored no complete epoch this run — an "
                 "epoch with a pool whose fees or price cannot be valued is refused, never filled with 0",
                 "Check the Run Log's subsidy_targeting line for {name}.")
    # ROUND G9 K–N READERS (2026-10-20)
    for c in ("base", "arbitrum"):
        r3[f"ccip_v2_fees_api_{c}_usd"] = (
            f"the CCIP reader (fetch/ccip_value.py) has not closed a day with every message sent from {c.title()} read "
            "in detail (fees.fixedFeesDetails), or a fee token on it has no price that day",
            "Check the Run Log's ccip_value line for {name}; the history comes with python token_metrics.py --seed "
            "ccip_value.")
    r3["ccip_v2_fees_log_arbitrum_usd"] = (
        "the Chainlink fee-line scan (fetch/chainlink_fees.py) has not read Arbitrum's OnRamps through this day, or a "
        "receipt on it is unpriced",
        "Check the Run Log's chainlink_fees line for {name}.")
    r3["near_treasury_mint_tokens"] = (
        "the NEAR epoch walk (fetch/near_issuance.py) has not re-read these epochs with the treasury read yet (state v2 "
        "re-walks the year at 100 s a run)",
        "Check the Run Log's near_issuance line for {name}; it says where the backfill resumes.")
    r3["merkl_campaigns_plume_tokens"] = (
        "the Merkl campaigns reader (fetch/merkl_campaigns.py, api.merkl.xyz) stored nothing this run",
        "Check the Run Log's merkl_campaigns line for {name} (a chain that failed stores nothing).")
    # D2: the round's new readers
    r3["insider_stake_filing_tokens"] = (
        "the filing reader (fetch/filing_statements.py) stored no confirmation: the page did not answer, or it no longer "
        "serves the declared filing (same filed date, current, latest) with the declared answer",
        "Check the Run Log's filing_statement line for {name}: it says what changed.")
    r3["pendle_epoch_revenue_usd"] = (
        "the sPENDLE epoch reader (fetch/pendle_epochs.py) stored no complete epoch's revenues less airdrop $ "
        "(spendle/data did not answer, or a field is missing)",
        "Check the Run Log's pendle_epochs line for {name}.")
    r3["pendle_epoch_market_revenue_usd"] = (
        "the sPENDLE epoch reader (fetch/pendle_epochs.py) stored no complete epoch's per-market revenue "
        "(statistics/market-fees did not answer, or a total is missing)",
        "Check the Run Log's pendle_epochs line for {name}.")
    r3["pendle_pt_looping_fees_usd"] = (
        "the sPENDLE epoch reader (fetch/pendle_epochs.py) stored no complete epoch's PT-looping fee (spendle/data did "
        "not answer, or no epoch has a fee read)",
        "Check the Run Log's pendle_epochs line for {name}.")
    # R7B.C2: Hyperliquid's own statistics (fetch/hl_stats.py)
    for _m in ("hl_exchange_volume_usd", "hl_hip3_dex_count"):
        r3[_m] = ("Hyperliquid's info API (fetch/hl_stats.py) stored nothing this run (userFees / perpDexs did not answer)",
                  "Check the Run Log's hl_stats line for {name}.")
    # (R8.5b: the four stats-data fee series are retired — config.HL_STATS_RETIRED)
    # R7.A2a: the like-for-like legs of Pendle's revenue row (Jake 2026-11-16)
    r3["pendle_epoch_market_revenue_unpriced_usd"] = (
        "the sPENDLE epoch reader (fetch/pendle_epochs.py) stored no complete epoch's revenue on Robinhood Chain / "
        "HyperEVM markets (statistics/market-fees did not answer, or a market's fee is missing)",
        "Check the Run Log's pendle_epochs line for {name}.")
    r3["revenue_usd_defillama_unpriced"] = (
        "DefiLlama's pendle-v2 dailyRevenue breakdown (totalDataChartBreakdown) stored nothing for Robinhood Chain + "
        "Hyperliquid L1 this run",
        "Check the Run Log's DefiLlama line for revenue_usd_defillama_unpriced; the endpoint is free and needs no key.")
    r3["pendle_epoch_market_fees_usd"] = (
        "the sPENDLE epoch reader (fetch/pendle_epochs.py) stored no complete epoch's per-market fees "
        "(statistics/market-fees did not answer, or a total is missing)",
        "Check the Run Log's pendle_epochs line for {name}.")
    r3["pendle_epoch_buyback_usd"] = (
        "the sPENDLE epoch reader (fetch/pendle_epochs.py) stored no complete epoch's buyback amount (spendle/data did "
        "not answer, or every complete epoch reads 0)",
        "Check the Run Log's pendle_epochs line for {name}.")
    r3["near_mpc_operator_payments_tokens"] = (
        "the treasury.near payer scan (fetch/nearblocks.py, NearBlocks v3 receipts + v1.signer's participants) stored "
        "nothing: no NEARBLOCKS_API_KEY, the operator list did not read, or the receipts did not reach 2026-01-29",
        "Check the Run Log's nearblocks line for {name} (near_mpc_operator_payments_tokens).")
    # R11.4 / R11.5: the Foundation set's stake and the HSP-007 payout ledger (fetch/near.py)
    r3["near_foundation_staked_tokens"] = (
        "the staking-pool read (fetch/near.py _pool_stake: get_account on each pool of "
        "config.NEAR_FOUNDATION_STAKE_PAIRS) stored nothing: a pair did not answer — a sum missing one is not stored",
        "Check the Run Log's near_rpc line for {name} (near_foundation_staked_tokens).")
    # R12.2: the Foundation set's liquid NEAR (fetch/near.py _liquid_set)
    r3["near_foundation_liquid_tokens"] = (
        "the Foundation set's balance read (fetch/near.py _liquid_set: view_account on every account of "
        "config.NEAR_FOUNDATION_LIQUID_ACCOUNTS) stored nothing: an account did not answer or the read ran past its "
        "budget — a sum missing one account is not stored",
        "Check the Run Log's near_rpc line for {name} (near_foundation_liquid_tokens); run "
        "`python token_metrics.py --project Near` again.")
    r3["near_mpc_operator_payouts_tokens"] = (
        "the payout-ledger read (fetch/near.py _payout_ledger: gov.near.org/t/42147, each published transaction read on "
        "the archival RPC) stored nothing: the thread did not read, or some of its transactions are not read on chain "
        "yet — the read resumes from its cache on the next run",
        "Check the Run Log's near_rpc line for {name} (near_mpc_operator_payouts_tokens); a first read can take two or "
        "three runs.")
    # R11.2c: Velodrome's VELO before the merger (fetch/velo_history.py, read by archive_backfill only)
    for _vm in ("velo_total_supply_tokens", "velo_locked_tokens", "velo_ve_locked_supply_tokens",
                "velo_permanent_locked_tokens", "velo_ve_voting_power_tokens", "velo_tail_emission_rate_bps",
                "velo_minter_active_period", "velo_minter_weekly_tokens", "velo_issuer_liquid_tokens",
                "velo_v1_locked_tokens", "velo_v1_liquid_tokens", "velo_v1_distributor_tokens"):
        r3[_vm] = (
            "Velodrome's VELO history (fetch/velo_history.py: Optimism, each day's first block from 2025-07-14 to "
            "2026-10-21) is not stored: it is read by archive_backfill, not by the daily run",
            "Run python archive_backfill.py --run --project {name} until its Velodrome line says it reached 2025-07-14.")
    for c in getattr(config, "PENDLE_RATE_CHECK", {}).get("chains", ()):
        r3[f"emissions_tokens_gauge_rate_{c}"] = (
            f"the subsidy-targeting reader (fetch/subsidy_targeting.py) has no complete UTC day with a rewardData sample "
            f"on {c} yet (sampled from 2026-10-20, forward only)",
            "Check the Run Log's subsidy_targeting line for {name}.")
    # PR1B.9: the TokenJar reader's series (Uniswap's revenue line from 2026-11-09)
    for m in ("tokenjar_inflow_usd", "tokenjar_inflow_transfers", "tokenjar_unpriced_transfers",
              "tokenjar_lp_one_side_usd", "tokenjar_balance_usd"):
        r3[m] = ("the TokenJar reader (fetch/tokenjar.py) has not closed this day on every chain where the fee switch "
                 "is live (a chain-day not read, or the backfill has not reached it) — a day's total is stored only "
                 "once every live chain is read",
                 "Check the Run Log's tokenjar line for {name} (it names the chain-day not read); the history comes "
                 "with python token_metrics.py --seed tokenjar.")
    # R21 (item 5): Pendle's buyback contract reader (fetch/pendle_buyback_chain.py)
    for m in ("pendle_buyback_bought_tokens", "pendle_buyback_paid_tokens"):
        r3[m] = ("the buyback contract reader (fetch/pendle_buyback_chain.py: PENDLE Transfer events in and out of "
                 "config.PENDLE_BUYBACK_CHAIN's contract on Ethereum) stored nothing this run: its getLogs did not "
                 "answer, or it stopped at its own time cap before the day closed",
                 "Check the Run Log's pendle_buyback_chain line for {name}; it resumes from its last block next run.")
    # R24: Solana's chain reader (fetch/solana.py SolanaChain) and OriginTrail's (fetch/origintrail.py) — forward-only
    # series from their first run; a read that fails stores nothing (never 0)
    sol = project.get("solana_chain") or {}
    for k, m in sol.items():
        if k.endswith("_metric") and m not in r3:
            r3[m] = ("the Solana chain reader (fetch/solana.py SolanaChain: getSupply, getVoteAccounts, getInflationRate, "
                     "the epoch rewards and the non-circulating stake accounts on the public RPC) stored nothing this "
                     "run: the RPC read failed or ran past its window — the series is forward-only (no history to read)",
                     "Check the Run Log's solana_rpc line for {name}; the next run reads it again.")
    if project.get("origintrail_chain"):
        for m in ("trac_publish_fees_tokens", "trac_staker_rewards_tokens", "trac_staker_rewards_usd"):
            r3.setdefault(m, (
                "the OriginTrail chain reader (fetch/origintrail.py: EpochStorageV8 TokensAddedToEpochRange and "
                "StakingV10 RewardsClaimed on Base and Gnosis) stored nothing this run: a chain's log read did not "
                "answer — a day is stored only when both chains are read (the $ series also needs the day's price)",
                "Check the Run Log's origintrail_chain line for {name}; the next run reads the window again."))
        r3.setdefault("trac_pca_schedule_tokens", (
            "the OriginTrail chain reader (fetch/origintrail.py: PublishingConviction settlements booked to the staker "
            "reward pool as EpochStorageV8 TokensAddedToEpochRange, Gnosis — Base's schedule is not read, PARTIAL) "
            "stored nothing this run: the log read did not answer",
            "Check the Run Log's origintrail_chain line for {name}; the next run reads the window again."))
    # FREEZE round: the R22 / R37b readers' own series (Aave, Pyth, World Mobile) said "no source configured" — each has
    # its configured route, or a recorded reason it is not read
    if name == "Aave" and metric.startswith("aave_"):
        r3[metric] = ("the Aave chain reader (fetch/aave_chain.py: reads at one Ethereum block over a keyless public "
                      "RPC, config.AAVE_CHAIN) stored nothing this run: the read failed or the tier timed out — a line "
                      "that does not read stores nothing (never 0)",
                      "Check the Run Log's aave_chain line for {name}; the next run reads it again.")
    if name == "Pyth" and metric.startswith("pyth_"):
        r3[metric] = ("the Pyth chain reader (fetch/pyth_chain.py: the declared token accounts and the Council vault's "
                      "transactions on Solana's public RPC, config.PYTH_CHAIN) stored nothing this run: the read failed, "
                      "a mint / owner check refused it, or the scan has not covered the day — never 0",
                      "Check the Run Log's pyth_chain line for {name}; the next run reads it again.")
    if name == "World Mobile" and metric.startswith("wm_"):
        from .wm_chain import METRICS as _WM_CHAIN_METRICS
        if metric in _WM_CHAIN_METRICS:
            r3[metric] = ("the World Mobile chain reader (fetch/wm_chain.py: Koios for Cardano, Base / BNB Chain / "
                          "Ethereum through Alchemy, config.WM_CHAIN) stored nothing this run: a leg did not answer or "
                          "the day is not complete — a series that does not read stores nothing (never 0)",
                          "Check the Run Log's wm_chain line for {name}; the next run reads it again.")
        elif metric in getattr(config, "_WM_API_ONLY", {}) or metric == "wm_cardano_staking_tokens":
            by = getattr(config, "_WM_API_ONLY", {}).get(metric, "an explicit 0 deduction from the free float "
                                                                 "(config.WM_CARDANO_STAKING_ZERO): no chain route")
            r3[metric] = ("only World Mobile's stats API serves it, and robots.txt disallows /api/ "
                          "(config.WM_STATS_API_ALLOWED stays False, R37b, Jake 2026-12-01) — replaced by: " + by,
                          "Nothing to fix here: an official World Mobile feed would be a new source (Jake decides).")
    if metric in r3:
        why, fix = r3[metric]
        return why, fix.format(name=name)
    return ("no source configured for this metric", f"Add a source for {name}/{metric}.")


def detect(projects: list[dict], frame: pd.DataFrame, manual_keys: set[tuple[str, str]],
           scrape_entries: dict, existing_gaps: list[dict]) -> list[dict]:
    """Gap rows for every project x applicable metric with no data from any tier.

    existing_gaps are rows adapters already raised (a failed read, an incomplete registry
    entry). Those are more specific than anything derivable here, so they win.
    """
    have = set()
    if frame is not None and not frame.empty:
        have = set(map(tuple, frame[["project", "metric"]].drop_duplicates().to_numpy()))
    have |= manual_keys
    # A RESTATED COLUMN IS COVERED WHEN ITS SOURCE IS (2026-09-28). Morpho's customer_revenue_usd
    # IS fees_usd: on a run where fees_usd was skipped as already current, the fetch-time copy
    # did not happen, the sheet still showed it (build_workbook._restatement_views), and the Gap
    # Report said "entry disabled in sources" — a stub's reason for a column that needs none.
    for p in projects:
        for tgt, spec in config.metric_restatements(p["name"]).items():
            if (p["name"], spec.get("equals")) in have:
                have.add((p["name"], tgt))
        # A READ-TIME BURN TOTAL IS COVERED WHEN ITS FIRST COMPONENT IS (Hyperliquid, 2026-09-29):
        # build_workbook._burn_total_views sums the components; nothing fetches the total itself.
        bt = config.burn_total(p["name"])
        if bt and (p["name"], bt["components"][0]) in have:
            have.add((p["name"], bt["metric"]))
        # A TOKEN COUNT CONVERTED AT READ TIME FROM ITS USD TWIN IS COVERED WHEN THE TWIN IS (Round G5 item 6:
        # Hyperliquid's burn_auction_tokens, burn_hyperevm_tokens and buyback_hypercore_asxn_tokens said "no sources.yaml
        # entry" — ASXN serves USD only, stored as *_usd, and the burn total's history converts them at the day's price)
        for leg in (bt or {}).get("history_extra") or ():
            if (p["name"], leg["usd"]) in have:
                have.add((p["name"], leg["tokens"]))
        for tok, usd in config.USD_TWIN_TOKENS.get(p["name"], ()):
            if (p["name"], usd) in have:
                have.add((p["name"], tok))
        # A BUYBACK BUILT AT READ TIME IS COVERED BY ITS INPUTS (Round G5 item 6: Near's and Aerodrome's
        # actual_buyback_tokens sat at P6 "no source" while both routes are built — NEAR's is the daily change of the three
        # wallets' combined close, buyback_fund_balance_eod; Aerodrome's is the Foundation window parts summed by
        # build_workbook._foundation_buyback_views)
        nbh = (p.get("nearblocks") or {}).get("balance_history") or {}
        if nbh.get("flow") and (p["name"], nbh.get("metric")) in have:
            have.add((p["name"], nbh["flow"]))
        fwin = ((p.get("foundation_buyback") or {}).get("window_metrics") or {}).values()
        if any((p["name"], m) in have for m in fwin):
            have.add((p["name"], "actual_buyback_tokens"))
        # A READ-TIME NET TOTAL IS COVERED BY ITS LEGS (G5 item 6: Hyperliquid's total_supply said "no contract of kind
        # erc20_total_supply declared" — since G2-D2 it is total_supply_gross net of the Fund and the HyperEVM burn)
        if p["name"] in config.TOTAL_SUPPLY_NET and (p["name"], "total_supply_gross") in have:
            have.add((p["name"], "total_supply"))
        # R21: a buyback read from the project's own buyback contract (config.MEASURED_BUYBACK chain_metric — Pendle) is
        # built at read time from that daily series and the price: it covers both buyback columns
        cm = ((getattr(config, "MEASURED_BUYBACK", {}) or {}).get(p["name"]) or {}).get("chain_metric")
        if cm and (p["name"], cm) in have:
            have |= {(p["name"], "actual_buyback_tokens"), (p["name"], "actual_buyback_usd")}
        # And a buyback token count derived from that usd and the price (Pendle, 2026-09-28).
        if (config.buyback_tokens_from_usd(p["name"]) and (p["name"], "actual_buyback_usd") in have
                and (p["name"], "price_usd") in have):
            have.add((p["name"], "actual_buyback_tokens"))
    # A gap raised by an earlier tier is superseded when a later tier resolved the same metric.
    # The Gap Report lists what could not be resolved AT ALL, so an unverified contract address
    # for a figure the protocol's own dashboard already supplied does not belong on the to-do list.
    superseded = [g for g in existing_gaps if (g["project"], g["metric"]) in have]
    existing_gaps = [g for g in existing_gaps if (g["project"], g["metric"]) not in have]
    if superseded:
        log.debug("%d gap rows superseded by a later tier", len(superseded))
    already = {(g["project"], g["metric"]) for g in existing_gaps}

    rows = list(existing_gaps)
    # A DECLARED SCHEDULE THAT HAS RUN OUT is not the same as no source. Render's curve is
    # published a year at a time; the 2025 step ends 2025-12-31 and the Year 3 RNP is not out, so
    # the trailing window sits past the end of everything declared. That is the right outcome —
    # far better than projecting a declining rate forward — but "no source configured" describes
    # a different problem and sends the reader somewhere useless.
    expired = {}
    for p in projects:
        sched = p.get("issuance_schedule") or {}
        steps = sorted(sched.get("steps") or [], key=lambda st: st["from"])
        if steps and steps[-1].get("until"):
            expired[(p["name"], "gross_issuance_tokens")] = steps[-1]["until"]
    for g in rows:
        key = (g["project"], g["metric"])
        if key in expired:
            g["reason"] = (f"SCHEDULE EXPIRED on {expired[key]} — not a missing source. The issuance "
                           f"curve is declared in config and correct up to that date; the next period's "
                           f"figure has not been published, so nothing is projected past it. "
                           f"Deliberately silent rather than carrying the last rate forward, which on a "
                           f"declining curve would report the previous period's higher rate as this one's.")
            g["suggestion"] = (f"Publish-watch: add the next step to issuance_schedule when the figure "
                               f"appears, with its own 'from'. Until then this metric is correctly empty "
                               f"and needs no source hunting.")
    already_expired = set(expired)
    # A figure that was chased and closed is not a to-do item. Leaving it on the list forever
    # trains the reader to skim past the list, which costs more than the row is worth. The
    # closure itself is recorded in config.UNAVAILABLE and rendered on Config & Sources, so it
    # is suppressed here rather than lost.
    closed = {k for k in getattr(config, "UNAVAILABLE_BY_KEY", {})}
    # Figures that move annually and are HAND-ENTERED once a quarter are not unresolved gaps.
    # Reporting them as such every run trains the reader to skim the list, and the fix — automate
    # a number that changes once a year — costs more than typing it. They render in their own
    # "Manual — review quarterly" block on the Gap Report tab instead.
    closed |= {(p["name"], m) for p in projects for m in (p.get("manual_quarterly") or ())}
    rows = [g for g in rows if (g["project"], g["metric"]) not in closed]
    for p in projects:
        name = p["name"]
        for metric in config.metrics_for_project(p):
            if (name, metric) in have or (name, metric) in already or (name, metric) in closed:
                continue
            if config.METRICS[metric].get("view_only"):
                continue       # built at read time from another stored series; its gaps are that series'
            if (config.REVENUE_FROM_FEES.get(name) or {}).get("revenue") == metric:
                continue       # G10 1: Plume's revenue is its stored fee series at read time — the fees' gaps are its
            if (getattr(config, "TOKENJAR_REVENUE", {}).get(name) or {}).get("kept_as") == metric:
                continue       # PR1B.9: Uniswap's revenue_usd_defillama is DefiLlama's stored revenue_usd kept beside the
                               # jar line at read time — revenue_usd's gaps are its

            if (name, metric) in already_expired:
                rows.append({
                    "project": name, "metric": metric, "tiers_attempted": "1",
                    "reason": (f"SCHEDULE EXPIRED on {already_expired and expired[(name, metric)]} — not a "
                               f"missing source. The curve is declared and correct up to that date; the "
                               f"next period's figure has not been published, so nothing is projected "
                               f"past it."),
                    "suggestion": "Add the next step to issuance_schedule when the figure is published.",
                })
                continue
            reason, suggestion = _tier_note(p, metric, scrape_entries)
            rows.append({
                "project": name, "metric": metric,
                "tiers_attempted": ", ".join(str(t) for t in config.METRICS[metric].get("tiers", [])),
                "reason": reason, "suggestion": suggestion,
            })

    # Open questions a human must settle. These are not "a metric has no data" — they are
    # decisions and confirmations, and they always appear so they cannot be forgotten.
    #
    # ** EXCEPT THE ONES THAT ARE NO LONGER OPEN, WHICH USED TO APPEAR ANYWAY. ** Every entry was
    # emitted unconditionally with an "[open]" prefix, so a question that had been settled stayed
    # on the P1/P2 list for ever — four of them were sitting there reading "[open] CLOSED
    # 2026-09-14...", "[open] RESOLVED — the zero was the wrong address" and "[open] ANSWERED
    # 2026-09-14 — sETHFI COMPOUNDS". Closure was recorded in the PROSE and nothing read it.
    #
    # Settled entries are NOT deleted from config. Several say so in their own text — the Uniswap
    # zero-burn entry is kept precisely because the wrong reasoning was nearly convincing — and a
    # deleted question is one that gets asked again. They are skipped HERE, on a structural
    # `status` field, so the record survives and the to-do list does not carry it.
    # NEAR BIGQUERY LOGIN, P2 (Round G 1.7(a)): Jake's Google login lapsed on 2026-10-06, 10, 12, 13, 16 and 18 and each
    # time every NEAR BigQuery read stopped. While the latest attempt needed a login, a P2 row carries the two commands.
    if any(p.get("near_bigquery") for p in projects):
        from .near_bigquery import LOGIN_COMMANDS, login_needed, login_state
        ls = login_state()
        if login_needed(ls):
            rows.append({
                "project": "Near", "metric": "[open] NEAR BigQuery login",
                "tiers_attempted": "-",
                "reason": (f"the Google login (Application Default Credentials) needed re-authentication on "
                           f"{ls.get('needed_on')} — every NEAR BigQuery read stopped; stored values stand"
                           + (f"; lapses on record: {', '.join(ls['dates'][-8:])}" if ls.get("dates") else "")),
                "suggestion": (f"Paste: {LOGIN_COMMANDS[0]}  then  {LOGIN_COMMANDS[1]}  — the next run tops up "
                               f"every missed day (each series resumes from its last stored day)."),
                "_severity": 2,
            })
    for q in getattr(config, "OPEN_QUESTIONS", []):
        # AN ANSWER WITH ITS DECISION ON FILE IS LISTED AT P5, NOT DROPPED. 2026-09-28. The
        # decision is the reason text, so the row is its own record of what was settled and why.
        if q.get("status") == "answered" and q.get("decision"):
            rows.append({
                "project": q["project"], "metric": f"[answered] {q['topic']}",
                "tiers_attempted": "-",
                "reason": f"ANSWERED, NOT OPEN — {q.get('answered_on')}: {q['decision']}",
                "suggestion": "No action. Reopen only if the decision is revisited.",
            })
            continue
        if (q.get("status") or "open") != "open":
            continue
        rows.append({
            "project": q["project"], "metric": f"[open] {q['topic']}",
            "tiers_attempted": "-", "reason": q["reason"], "suggestion": q["suggestion"],
            "_severity": q.get("severity"),
        })

    # Config gaps: a documented split we have not confirmed suppresses a derived figure by design.
    for p in projects:
        name = p["name"]
        for block, label in (("fee_split", "revenue-to-buyback split"), ("burn_split", "share-of-fees-burned")):
            spec = p.get(block)
            if spec and spec.get("status") == "unconfirmed":
                rows.append({
                    "project": name, "metric": f"[config] {label}",
                    "tiers_attempted": "1",
                    "reason": f"{label} is UNCONFIRMED — the implied figure is suppressed in the workbook by design",
                    "suggestion": (spec.get("note") or "Document the split, then set status to active in config.py "
                                   f"with the source URL and date. Source on file: {spec.get('source_url') or 'none'}"),
                })

    # ===== ONE GAP, NOT TWO. Added 2026-09-23. =====
    # actual_buyback_usd is tokens x price on each flow's own date, so where tokens is a gap the
    # usd row is the same gap under a second name — seven projects carried it twice. The usd row
    # is folded into the tokens row here and the tokens row says so. A usd row survives only
    # where tokens EXISTS and usd does not: that is a price gap, and a different problem.
    tokens_gapped = {r["project"] for r in rows if r["metric"] == "actual_buyback_tokens"}
    folded = {r["project"] for r in rows
              if r["metric"] == "actual_buyback_usd" and r["project"] in tokens_gapped}
    if folded:
        rows = [r for r in rows if not (r["metric"] == "actual_buyback_usd" and r["project"] in folded)]
        for r in rows:
            if r["metric"] == "actual_buyback_tokens" and r["project"] in folded:
                r["suggestion"] = (f"{r['suggestion']} actual_buyback_usd is NOT listed separately: "
                                   f"it is tokens x price_usd on each flow's own date and fills "
                                   f"from this row.")

    # ===== A NULL REASON IS A REPORTING BUG, AND IT SAYS SO ON THE ROW. Added 2026-09-23. =====
    # Every raiser passes a reason, and _tier_note always returns one, but _priority lower-cases
    # the reason and a None here would take the run down — or, worse, render as an empty cell
    # that reads as "nothing to say". It is replaced with a reason that names the bug and logged
    # as an error, so the row is visible and the raiser is findable.
    for r in rows:
        if not r.get("reason"):
            log.error("gap row %s/%s has NO REASON — reporting bug in whichever raiser produced it",
                      r["project"], r["metric"])
            r["reason"] = (f"NO REASON RECORDED for {r['project']}/{r['metric']} — a reporting "
                           f"bug in the code that raised this row, not a sourcing fact; see the "
                           f"run log")
            r["suggestion"] = r.get("suggestion") or "Find the out.gap( call that raised it without a reason."

    # Rank every row so the report opens on what actually matters, not on alphabetical order.
    for r in rows:
        r["priority"] = _priority(r["project"], r["metric"], r.get("reason", ""), r.pop("_severity", None))
        r["priority_label"] = PRIORITY_LABEL[r["priority"]]
    rows.sort(key=lambda r: (r["priority"], r["project"], r["metric"]))
    return rows


COINGECKO_METRICS = ("price_usd", "market_cap_usd", "volume_usd", "circulating_supply",
                     "circulating_supply_implied", "total_supply", "max_supply", "fdv_usd")


def served_by(source: str, project: dict) -> set[str] | None:
    """The metrics `source` fetches for `project`, from the config that drives it — or None
    where this cannot be said (the timeout is then left on the Run Log only, never guessed onto
    a metric). Added 2026-09-28: 'TIER TIMED OUT — nearblocks' was stamped on Chainlink's and
    GEODNET's gaps because it matched on the tier NUMBER, and NearBlocks serves neither."""
    name = project["name"]
    if source == "nearblocks":
        m = set((project.get("nearblocks") or {}).get("metrics") or {})
        m |= {f["metric"] for f in project.get("near_account_flows") or []}
        bh = (project.get("nearblocks") or {}).get("balance_history")
        if bh:                                   # NEAR's three wallets' daily close (2026-10-07 14:17)
            m |= {bh["metric"], bh["flow"]}
        vi = (project.get("nearblocks") or {}).get("validators_info")
        if vi:                                   # total_stake, once a day (Jake's run 2026-10-08 11:27)
            m.add(vi["metric"])
    elif source == "pendle_api":
        se = project.get("spendle_epochs") or {}
        m = ({se["metric"], se["apr_metric"]} | ({se["epoch_apr_metric"]} if se.get("epoch_apr_metric") else set())
             if se else set())
    elif source == "aero_voter":
        ve = project.get("voter_epochs") or {}
        m = {ve[k] for k in ("usd_metric", "unpriced_metric", "apr_metric", "weight_metric", "fees_metric",
                             "bribes_metric", "illiquid_fees_metric", "illiquid_bribes_metric")
             if ve.get(k)} if ve else set()
    elif source == "reward_vault":
        m = ({"reward_emission_rate_annual", "emissions_tokens", "reward_rate_ends_unix"}
             if project.get("reward_vault_rates") else set())
    elif source == "balance_flow":
        m = {sp["metric"] for sp in project.get("balance_flows") or []}
    elif source == "etherscan_supply":
        es = project.get("etherscan_supply") or {}
        m = ({es["burn_metric"], es["supply_metric"], "gross_burn_tokens"}
             | ({es["stake_metric"]} if es.get("stake_metric") else set())
             | {es[k] for k in ("consensus_metric", "consensus_flow") if es.get(k)}) if es else set()
    elif source == "validatorqueue":
        m = {(project.get("staked_eth") or {}).get("metric")} - {None}
    elif source == "beacon_api":                       # P5-1.12: a public beacon node's staked ETH
        m = ({(project.get("staked_eth_node") or {}).get("metric")}
             | {(project.get("staked_eth_beaconchain") or {}).get(k)
                for k in ("metric", "count_metric", "yield_metric")}) - {None}
    elif source == "growthepie":
        m = set((project.get("growthepie") or {}).get("metrics") or {})
    elif source == "blockscout_stats":
        m = set((project.get("blockscout_stats") or {}).get("lines") or {})
    elif source == "artemis_csv":
        m = ({config.ARTEMIS_SETTLEMENT["metric"]}
             if name in config.ARTEMIS_SETTLEMENT["chains"] else set())
    elif source == "plume_staking":
        ps = project.get("plume_staking") or {}
        m = {ps[k] for k in ("apr_metric", "stake_metric", "commission_metric", "net_apr_metric") if ps.get(k)}
    elif source == "maple_page":
        m = set((project.get("transparency_page") or {}).get("metrics") or {})
    elif source == "explorer" or source.startswith("explorer"):
        # G6 item 0a: a per-project tier (explorer@<project>, explorer_l2:<chain>@<project>, explorer_gauge) serves only
        # the scans that declare it; "explorer" is every scan of the project (the run-level view)
        scans = [sc for sc in project.get("log_scans") or [] if source == "explorer" or sc.get("own_tier") == source]
        m = {sc["metric"] for sc in scans}
        # the direct windowed count beside a scan (Pendle's gauges, Jake's run 2026-10-09 ~14:10)
        m |= {sc["direct_metric"] for sc in scans if sc.get("direct_metric")}
        # the share-price decomposition's reconciled series comes out of the same scan (2026-10-06)
        m |= {sc["decompose"]["metric"] for sc in scans if sc.get("decompose")}
        # and its daily rebuilt assets-per-share (Jake's probes14, 2026-10-07)
        m |= {sc["decompose"]["aps_metric"] for sc in scans
              if (sc.get("decompose") or {}).get("aps_metric")}
        m |= {sc["decompose"]["aps_reward_metric"] for sc in scans
              if (sc.get("decompose") or {}).get("aps_reward_metric")}
        if "actual_buyback_tokens" in m:
            m.add("buyback_last_inflow_date")
    elif source == "coingecko":
        m = set(COINGECKO_METRICS) if project.get("coingecko_id") else set()
    elif source in ("defillama", "defillama_tvl", "defillama_rwa"):
        # G5 item 3: the fees tier and the TVL tier serve different metrics — a timeout is stamped on its own only
        m = set()
        if project.get("defillama_fees_slug") and source == "defillama":
            m |= {"fees_usd", "revenue_usd", "holders_revenue_usd"}
        if project.get("defillama_protocol") and source == "defillama_tvl":
            m |= {"protocol_tvl_usd", "protocol_tvl_constant_price_usd"}
        if project.get("defillama_chain") and source == "defillama_tvl":
            m |= {"tvl_usd", "stablecoin_supply_usd"}
        if project.get("defillama_chain") and source == "defillama_rwa":
            m |= {"rwa_defillama_usd"}                       # R30: the RWA sum's own tier
    elif source == "chain" or source.startswith("chain@"):
        # PR4C.2: chain@<project> serves that project's contract reads only
        if source.startswith("chain@") and source.split("@", 1)[1] != name:
            return set()
        specs = list((project.get("contracts") or {}).values())
        m = ({spec.get("metric_override") or config.KIND_METRIC.get(spec.get("kind")) for spec in specs}
             | {spec.get("component_metric") for spec in specs}) - {None}
    elif source == "dune":
        m = set(project.get("dune_queries") or {})
    elif source == "scrape":
        from .scrape import load_registry
        m = {e["metric"] for e in load_registry("sources.yaml")
             if e.get("project") == name and e.get("enabled") is not False}
    else:
        return None
    # what FOLLOWS from a served metric: a buyback's usd twin, a restated column
    if "actual_buyback_tokens" in m:
        m.add("actual_buyback_usd")
    for tgt, spec in config.metric_restatements(name).items():
        if spec.get("equals") in m:
            m.add(tgt)
    if config.buyback_tokens_from_usd(name) and "actual_buyback_usd" in m:
        m.add("actual_buyback_tokens")
    return m


def note_timeouts(gaps: list[dict], timed_out: dict, projects: list[dict] | None = None) -> None:
    """Every gap a timed-out source SERVES says so first. Added 2026-09-28; attribution by
    served_by() the same day — a gap is annotated only for (project, metric) pairs the timed-out
    source is configured to fetch."""
    if not timed_out:
        return
    by_name = {p["name"]: p for p in projects or config.PROJECTS}
    for g in gaps:
        p = by_name.get(g.get("project"))
        if p is None or str(g.get("reason", "")).startswith("TIER TIMED OUT"):
            continue
        hit = [f"{src} (tier {tier}) timed out after {budget:.0f}s"
               for src, (tier, budget) in timed_out.items()
               if g.get("metric") in (served_by(src, p) or set())]
        if hit:
            g["reason"] = (f"TIER TIMED OUT this run — {'; '.join(hit)} and was abandoned before "
                           f"this was read. {g.get('reason', '')}")


# R32 lane C (Jake 2026-11-30): two series the Gap Report filed at P6 "uncovered" have code routes; registered here (the
# registry for code adapters; sources.yaml is for pages read in a browser)
G6_ADAPTER_ROUTES.update({
    ("Maple", "ssf_net_outflow_tokens"): ("Maple's transparency feed: the Syrup Strategic Fund's monthly ssf_release "
                                          "(fall in holdings + SYRUP bought, signed) — fetch/maple_transparency.py",
                                          "maple_page"),
    ("Near", "near_lockup_locked_staked_tokens"): ("the weekly lockup read: per lockup min(locked, its staking-pool "
                                                   "deposit), summed — near_lockups_weekly.py (daily_run.ps1, weekly; "
                                                   "--every-days 8 fallback)", "near_lockups_weekly"),
})
