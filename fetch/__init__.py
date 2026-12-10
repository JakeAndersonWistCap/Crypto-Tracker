"""
fetch — source adapters, one module per tier.

    free API  ->  contract read  ->  render the public page  ->  paid API

Tier 1  llama.py, coingecko.py, schedule.py   free APIs and documented rules
Tier 2  chain.py                              web3 contract reads (build this out first)
Tier 3  scrape.py                             the protocol's own dashboard, via sources.yaml
Tier 4  dune.py                               historical backfill only
Tier 5  scrape.py                             off-chain operational metrics, same registry

Every adapter returns tidy long frames: date, project, metric, value, source, tier.
Every frame passes through validate.validate_frame before it reaches the store, so a value
outside its sanity bounds is rejected and a value that moved more than its change threshold is
flagged. A failed source is logged and reported as a gap; it never kills the run.
"""
from __future__ import annotations

import logging
import os
import threading
import time

import pandas as pd

import config

from .base import (FetchOutput, LogEntry, run_class, derive_flow_from_cumulative, inflight, new_run_id,
                   point, today, LONG_COLUMNS)  # noqa: F401
from .chain import Chain
from .coingecko import CoinGecko
from .price_history import PriceHistory
from .dune import Dune
from .gaps import detect as detect_gaps, note_timeouts
from .hl_candles import HLCandles
from .hl_ledger import HLLedgerReplay
from .merkl_campaigns import MerklCampaigns
from .filing_statements import FilingStatements
from .boros import BorosVolume
from .pendle_maturity import PendleMaturity
from .ccip_value import CcipValue
from .tokenjar import TokenJarInflows
from .subsidy_targeting import SubsidyTargeting
from .hypercore import HyperCoreInfo
from .growthepie import GrowThePie
from .blockscout_stats import BlockscoutStats
from .aethir_pages import AethirPages
from .nearblocks import NearBlocks
from .maple_transparency import MapleTransparency
from .llama import DefiLlama, MorphoBlueApi
from .schedule import Schedule
from .logscan import LogScan
from .near import NearNode
from .tron import TronNode
from .etherscan_supply import EtherscanSupply
from .balance_flow import BalanceFlow
from .reward_vault import RewardVaultRates
from .pendle_epochs import PendleEpochs
from .pendle_buyback_chain import PendleBuybackChain
from .ultrasound import UltrasoundHistory
from .artemis import ArtemisCSV
from .allium import AlliumSolanaP2P
from .plume_settlement import PlumeSettlement
from .mev_relays import MevRelays
from .browser_capture import BrowserCapture
from .chainlink_fees import ChainlinkFees
from .xref import CrossRefs
from .price_onchain import OnchainPrices
from .staked_eth import BeaconchainEth, BeaconNodeStakedEth, BeaconStakedEth, StakedEth  # noqa: F401
from .ef_wallets import EFWallets  # noqa: F401
from .aethir_chain import AethirChain  # noqa: F401
from .aave_chain import AaveChain  # noqa: F401 — R22
from .pyth_chain import PythChain  # noqa: F401 — R22
from .treasury import TreasuryBills
from .sky_msc import SkyMsc
from .fluid_buybacks import FluidBuybacks
from .geodnet_feed import GeodnetFeed
from .pendle_latent import PendleLatent
from .wm_supply import WmSupply
from .wm_stats import WmStats
from .wm_chain import WmChain
from .eth_settlement import EthNftVolume, EthP2PBigQuery
from .near_issuance import NearIssuance
from .solana import SolanaChain
from .sky_ssr import SkySSR
from .business import Business
from .sky_accounting import SkyAccounting
from .sky_mkr import SkyMkr
from .hl_stats import HlStats
from .share_price import SharePrice
from .ve_managed import VeManaged
from .aero_v3 import AeroV3
from .aero_leaf import AeroLeafEpochs
from .aero_voter import AeroVoter
from .near_bigquery import NearBigQuery
from .plume_staking import PlumeStaking
from .origintrail import OriginTrailChain
from .plume_claims import PlumeClaims
from .nest_history import NestVaultFees
from .scrape import Scrape, entry_ready, load_registry
from .validate import (REASON_CHANGE, check_cg_vs_llama, check_cross_checks, check_impossible_relations,
                       check_flat_series, check_level_breaks, check_reference_values, check_watched_wallet,
                       check_migration_watch, check_migration_cutover,
                       validate_frame)

log = logging.getLogger("token_metrics.fetch")

TIER_ORDER = [
    ("schedule:config", 1, lambda ctx: Schedule()),
    ("defillama", 1, lambda ctx: DefiLlama(known_absent=ctx["known_absent"],
                                           stored_long=ctx.get("stored_long"), part="fees")),
    # G5 item 3: the slow full-history TVL payloads in their own concurrent tier (source stays "defillama")
    ("defillama_tvl", 1, lambda ctx: DefiLlama(known_absent=ctx["known_absent"],
                                               stored_long=ctx.get("stored_long"), part="tvl")),
    # R30 item 1: the RWA sum (yields /pools + /protocols, 80 s on Jake's R30 run) in its own tier — first inside
    # defillama_tvl it took most of that tier's budget before the per-project TVL reads (Pendle's core usage) began
    ("defillama_rwa", 1, lambda ctx: DefiLlama(known_absent=ctx["known_absent"],
                                               stored_long=ctx.get("stored_long"), part="rwa")),
    # G18-6: the weekly RWA turn (Plume's market share) in its own tier — at the end of the tvl tier it ran only when 40 s
    # were left, which the per-project downloads never left, and it said nothing (no Run Log line on Jake's 10-26 run)
    ("defillama_rwa_share", 1, lambda ctx: DefiLlama(known_absent=ctx["known_absent"],
                                                     stored_long=ctx.get("stored_long"), part="rwa_share")),
    # BEFORE DefiLlama's own lending route would matter, and independent of it: the protocol's
    # API gives the unbiased figure, and DefiLlama's stands down once it is confirmed. The two
    # must never alternate — see DefiLlama.lending_supply.
    ("morpho_api", 1, lambda ctx: MorphoBlueApi()),
    # Chain activity — daily active addresses and transaction count, free and unauthenticated.
    ("growthepie", 1, lambda ctx: GrowThePie(last_dates=ctx["last_dates"])),
    # Plume's own explorer stats service (Blockscout), full daily history (2026-09-30).
    ("blockscout_stats", 1, lambda ctx: BlockscoutStats(last_dates=ctx["last_dates"])),
    # NEAR's daily transactions and active accounts — keyed (NEARBLOCKS_API_KEY).
    ("nearblocks", 1, lambda ctx: NearBlocks(
        last_dates=ctx["last_dates"], stored_long=ctx.get("stored_long"),
        deadline_s=_budget("nearblocks") - 10.0)),
    # beaconcha.in was DROPPED ENTIRELY 2026-10-01 (Jake): a zero allowance in the new month
    # (config Ethereum.beaconchain_dropped).
    # Ethereum's cumulative burn and protocol supply (Etherscan stats/ethsupply2, A9).
    ("etherscan_supply", 1, lambda ctx: EtherscanSupply(prior_dates=ctx["prior_dates"],
                                                        prior_delta=ctx["prior_delta"])),
    ("coingecko", 1, lambda ctx: CoinGecko(known_absent=ctx["known_absent"], last_dates=ctx["last_dates"])),
    # Prices back to each project's first token flow, where CoinGecko's free year stops short (Round G 2.1).
    ("price_history", 1, lambda ctx: PriceHistory(stored_long=ctx.get("stored_long"))),
    # Hyperliquid's perps volume per day from its own daily candles (DefiLlama's is paid). 2026-10-01.
    ("hl_candles", 1, lambda ctx: HLCandles()),
    # Hyperliquid's issuer-side wallets replayed from their own ledgers, once a day (fix round 3, B1).
    ("hl_ledger", 1, lambda ctx: HLLedgerReplay()),
    ("merkl_campaigns", 1, lambda ctx: MerklCampaigns()),
    # P2a D3: Plume's Merkl campaigns in their own tier and budget (config: its merkl_campaigns own_tier), so neither
    # project's read can spend the other's
    ("merkl_campaigns_plume", 1, lambda ctx: MerklCampaigns(tier="merkl_campaigns_plume")),
    # a project's own published statement, stored dated only while the page still carries it (D2-4e: GEODNET's filing)
    ("filing_statements", 1, lambda ctx: FilingStatements()),
    ("boros", 1, lambda ctx: BorosVolume()),
    # Pendle TVL by days to expiry (Round G8 4b): resumes from .cache/pendle_maturity/state.json, stops itself at 120 s
    ("pendle_maturity", 1, lambda ctx: PendleMaturity()),
    # Chainlink CCIP token value by day (Round G8 4b): walks the message list to the last closed day, stops at 300 s
    ("ccip_value", 1, lambda ctx: CcipValue()),
    # Uniswap's revenue = the TokenJar inflows on every fee-switch chain (PR1B.9): newest day first, resumes from
    # .cache/tokenjar/state.json, stops itself at its budget_s (240 s); --seed tokenjar reads without a budget
    ("tokenjar", 2, lambda ctx: TokenJarInflows()),
    # each pool's emissions against its own fees per epoch (Round G8 4a): Aerodrome weekly, Pendle per sPENDLE epoch
    ("subsidy_targeting", 2, lambda ctx: SubsidyTargeting()),
    ("hypercore_info", 1, lambda ctx: HyperCoreInfo(prior_values=ctx["prior_values"], prior_dates=ctx["prior_dates"],
                                                    prior_delta=ctx["prior_delta"])),
    # "chain" — ONE TIER PER PROJECT (round 4C, item 2): inserted below as chain@<project>
    ("tron_node", 2, lambda ctx: TronNode(prior_values=ctx["prior_values"], prior_dates=ctx["prior_dates"],
                                          prior_delta=ctx["prior_delta"])),
    ("near_rpc", 2, lambda ctx: NearNode(prior_values=ctx["prior_values"])),
    # Transfer-event FLOWS via block-explorer APIs, reconciled to balanceOf before storing.
    ("explorer", 2, lambda ctx: LogScan()),
    # Pendle's GaugeController seed (millions of logs from block 0) on its own tier and budget, so it cannot starve
    # the explorer tier (Jake's run 2026-10-08 11:27: explorer timed out at 300s with the gauge scan at 90%).
    ("explorer_gauge", 2, lambda ctx: LogScan(own_tier="explorer_gauge")),
    # THE L2 SCANS, ONE TIER PER CHAIN (Round G3 item 1; inserted below as explorer_l2:<chain>): Jake's run on b6cf214
    # lost 12 series on 8 chains to one stalled Katana RPC in the shared explorer_gauge_l2 tier.
    # A wallet group's outflow from daily archive balances and its few inflows (GEODNET, B1).
    ("balance_flow", 2, lambda ctx: BalanceFlow()),
    # Chainlink staking v0.2 emission rates from the RewardVault (2026-09-29).
    ("reward_vault", 2, lambda ctx: RewardVaultRates(prior_values=ctx["prior_values"])),
    # Plume's staking APR and total staked, from its own staking diamond (2026-09-30).
    ("plume_staking", 2, lambda ctx: PlumeStaking()),
    # R24: OriginTrail (TRAC) staked, publishing fees and staker rewards from its Base / Gnosis contracts (keyless RPCs)
    ("origintrail_chain", 2, lambda ctx: OriginTrailChain()),
    # G18-2: Plume's airdrop claims by campaign id over rpc.plume.org (never explorer.plume.org, plume_staking's host)
    ("plume_claims", 2, lambda ctx: PlumeClaims()),
    # R45f (Jake 2026-12-10, item 2): the fees Plume's Nest vaults charge, per UTC day, from Plume's own vault API
    # (api.nest.credit /v1/vaults/fees, keyless, robots checked); one GET answers the whole history (fetch/nest_history.py)
    ("nest_fees", 1, lambda ctx: NestVaultFees()),
    # Plume's settlement volume rebuilt by Artemis's method — P2P transfers from Blockscout (2026-10-01).
    ("plume_settlement", 1, lambda ctx: PlumeSettlement()),
    # Ethereum's execution reward with MEV: relay-delivered value + non-relay priority fees (2026-10-02).
    ("mev_relays", 1, lambda ctx: MevRelays()),
    # Chainlink's customer-fee lines that bypass the fee aggregator, from each contract's events (2026-10-05).
    ("chainlink_fees", 2, lambda ctx: ChainlinkFees()),
    ("xref", 1, lambda ctx: CrossRefs(stored_long=ctx.get("stored_long"))),
    # R21 (Jake 2026-11-25): the price cross-check's second source on chain, replacing DefiLlama's coins API
    ("xref_onchain", 1, lambda ctx: OnchainPrices(stored_long=ctx.get("stored_long"))),
    # ETH staked (beaconcha.in votedether via validatorqueue.com's GitHub history), 2026-10-05.
    # R20 (Jake 2026-11-24): validatorqueue is RETIRED — its file has been stale since 2026-10-25; the reader
    # (StakedEth) is no longer a tier and is called by nobody. Its stored rows stand as beacon_chain_eth's history up
    # to 2026-10-25 (config Ethereum["staked_eth"]["retired"]).
    # P3-A3 (2026-11-02): validatorqueue stopped at 2026-10-25. P4-Q4 (Jake 2026-11-03): staked ETH and the validator
    # count from beaconcha.in's v2 epoch endpoint (BEACONCHAIN_API_KEY, a bearer header), each day's first epoch, the
    # window backfilled newest first under the tier's budget — the store is the state (stored_long), so a stopped
    # backfill resumes; switched after the overlap check on validatorqueue's last week.
    # P5-1.12 (Jake 2026-11-04): beaconcha.in's free-trial quota is spent (HTTP 429, a 2,300,523 s wait) — it is in a
    # declared cooldown (config.HOST_COOLDOWN) and BeaconStakedEth is no longer a tier. Staked ETH is read once a day from
    # a free public beacon node (Σ actual balances at the finalized state); past days come from staked_eth_rebuild.py.
    # R20 (Jake 2026-11-24): staked ETH, the validator count and the staking yield (ETH.STORE) from beaconcha.in's v2
    # API (BEACONCHAIN_API_KEY; unconfigured it stores nothing of its own), the public beacon node as the cross-check
    # — and as the day's row while the series holds no beaconcha.in row. The store is the backfill's state.
    ("beacon_api", 1, lambda ctx: BeaconchainEth(stored_long=ctx.get("stored_long"))),
    # R18 (Jake 2026-11-24): the Ethereum Foundation's wallets — ETH + WETH held (published and INFERRED, apart) and the
    # ETH its validators stake, once a day, keyless (a public RPC at one finalized block; the public beacon node by key)
    ("ef_wallets", 1, lambda ctx: EFWallets()),
    # R20 (Jake 2026-11-24): Aethir's vesting stock, issuer wallets, issuer stake and the daily fee burn, once a day,
    # keyless (public RPC: Ethereum at one finalized block + the Transfer logs for the past days; Arbitrum burn logs)
    ("aethir_chain", 2, lambda ctx: AethirChain()),
    # R22 (Jake 2026-11-25): Aave's treasury, held buyback, stake, emission rates and buys (Ethereum, keyless), and
    # Pyth's stocks, stake inside circulating and Council buybacks (Solana, keyless public RPC)
    ("aave_chain", 2, lambda ctx: AaveChain(last_dates=ctx.get("last_dates"))),
    ("pyth_chain", 2, lambda ctx: PythChain()),
    # The 3-month US T-bill, the risk-free benchmark (Phase 3, 2026-10-12 night): Treasury's own daily bill rates, FRED
    # DTB3 the cross-check; stored under the pseudo-project Macro.
    ("treasury_bills", 1, lambda ctx: TreasuryBills()),
    ("sky_ssr", 2, lambda ctx: SkySSR()),
    ("business", 1, lambda ctx: Business()),
    # A share vault's own share price, now and ~Q0 back via archive (Ether.fi sETHFI, 2026-10-06).
    ("share_vault", 2, lambda ctx: SharePrice()),
    # AERO the filing wallets deposited into managed veNFTs (Aerodrome, Jake's probes16 2026-10-07).
    ("ve_managed", 2, lambda ctx: VeManaged()),
    # What veAERO voters were paid per epoch, from the reward contracts' state — Aerodrome's on-chain reference for
    # in_revenue and a3_protocol_yield, stored once a week; Voter.totalWeight daily (Jake's run 2026-10-08 11:27).
    ("aero_voter", 2, lambda ctx: AeroVoter()),
    # Aero after the migration (round F, F1): the new contracts, addresses from aero_migration.json only.
    # R8 item 2: TWO TIERS. The daily state + supply reads ("aero_v3") and the weekly voter-epoch scan
    # ("aero_v3_epoch") — a tier that times out has its stock rows dropped (_drop_stocks), so the epoch scan's timeout
    # must not take the day's supply rows (circulating read n/a from 2026-10-29) with it.
    ("aero_v3", 2, lambda ctx: AeroV3(prior_values=ctx["prior_delta"], prior_dates=ctx["prior_dates"], part="state")),
    ("aero_v3_epoch", 2, lambda ctx: AeroV3(part="epoch", stored_long=ctx.get("stored_long"))),
    # R20 (Jake 2026-11-24): Aero's staker revenue on the seven chains other than Base, per complete epoch — its own
    # tier and budget (it stops itself at config.AERO_LEAF_CHAINS budget_s; a stored chain-epoch is never read again)
    ("aero_leaf", 2, lambda ctx: AeroLeafEpochs(stored_long=ctx.get("stored_long"))),
    # Figures a dashboard draws in the browser, once permitted and pinned (2026-10-02).
    ("browser_capture", 3, lambda ctx: BrowserCapture(stored_long=ctx.get("stored_long"))),
    # NEAR from Google's public BigQuery dataset: its own circulating supply, and the P2P leg of the
    # settlement rebuild (approved 2026-10-01), via Jake's Application Default Credentials.
    ("near_bigquery", 1, lambda ctx: NearBigQuery(stored_long=ctx["stored_long"])),
    # Ethereum's settlement rebuilt from free sources (G7 item 8): the NFT leg daily; the P2P leg weekly on BigQuery,
    # dry runs only until Jake approves (config SETTLEMENT_REBUILD.ethereum_rebuild), on NEAR's quota ledger
    ("eth_nft_volume", 1, lambda ctx: EthNftVolume()),
    ("eth_p2p_bigquery", 1, lambda ctx: EthP2PBigQuery(stored_long=ctx["stored_long"])),
    # R44 lane AL (Jake 2026-12-08, item E.15): Solana P2P from Allium's Explorer API (solana.assets.transfers) — GATED:
    # stores nothing until config.ALLIUM_SOLANA_P2P["approved"] is set; a missing ALLIUM_API_KEY is a SKIPPED line
    ("allium_solana_p2p", 1, lambda ctx: AlliumSolanaP2P(stored_long=ctx.get("stored_long"))),
    # Maple's own transparency page — server-rendered, so a plain GET (no browser).
    ("maple_page", 3, lambda ctx: MapleTransparency()),
    # Sky's accounting (Block Analitica's documented API): monthly NPS, buyback spending, staking rewards (2026-10-07).
    ("sky_accounting", 3, lambda ctx: SkyAccounting()),
    # Sky Net Revenue as Soter Labs' monthly settlement report states it — the monthly measuring point (G5 D1).
    ("sky_msc", 3, lambda ctx: SkyMsc()),
    # Fluid's own buyback list (api.fluid.io; G6 item 5) and GEODNET's own data feed (geodnet.com/geod; G6 item 3).
    ("fluid_buybacks", 1, lambda ctx: FluidBuybacks()),
    ("geodnet_feed", 3, lambda ctx: GeodnetFeed()),
    ("pendle_latent", 2, lambda ctx: PendleLatent()),
    ("wm_supply", 2, lambda ctx: WmSupply()),
    # R37: World Mobile's stats API, each series checked on chain; recovery mints / burns per complete day
    ("wm_stats", 2, lambda ctx: WmStats()),
    # R37b: World Mobile built from the chain (the active path; the stats API stays off — robots.txt)
    ("wm_chain", 2, lambda ctx: WmChain()),
    ("near_issuance", 1, lambda ctx: NearIssuance(deadline_s=100.0)),
    # R24: Solana's chain reads (supply, stake, inflation, epoch rewards), once a day, keyless
    ("solana_rpc", 1, lambda ctx: SolanaChain()),
    # Sky's MKR backing (non-issuer MKR is circulating) and the reward vest in force (Jake 2026-10-12, decision 2).
    ("sky_mkr", 2, lambda ctx: SkyMkr(stored_long=ctx.get("stored_long"))),
    # Hyperliquid's own statistics for its S13 lines (R7B.C2, Jake 2026-11-16): fees by venue, the HIP-3 deployer route.
    ("hl_stats", 1, lambda ctx: HlStats()),
    # Aethir's own dashboard, from the Next.js server-rendered payload (Jake's probes2, 2026-09-30).
    ("aethir_page", 3, lambda ctx: AethirPages()),
    # Pendle's per-epoch sPENDLE distributions and its own APR (spendle/data, 2026-09-29).
    ("pendle_api", 3, lambda ctx: PendleEpochs()),
    # R21: Pendle's buyback contract on Ethereum — PENDLE bought, dated the day bought; the primary buyback.
    ("pendle_buyback_chain", 2, lambda ctx: PendleBuybackChain()),
    # Ethereum's daily supply and staked-ETH history, one call (ultrasound.money API, 2026-09-30).
    ("ultrasound", 3, lambda ctx: UltrasoundHistory()),
    # Artemis settlement volume, from Jake's CSV exports in the repo root, read at run time (never committed).
    ("artemis_csv", 5, lambda ctx: ArtemisCSV(stored_long=ctx.get("stored_long"))),
    ("scrape", 3, lambda ctx: Scrape(prior_values=ctx["prior_values"], prior_dates=ctx["prior_dates"],
                                     prior_delta=ctx["prior_delta"])),
    ("dune", 4, lambda ctx: Dune(has_history=ctx["has_history"], last_dates=ctx["last_dates"],
                                 stored_long=ctx.get("stored_long"))),
]


def _l2_tiers() -> list[str]:
    """One tier per project and chain (G3 item 1, G6 item 0a): every tier a scan declares, and every tier a probed scan
    can be wired on (an unwired one finds nothing to do and returns at once)."""
    import config                                                    # noqa: PLC0415
    return sorted(set(config.explorer_scan_tiers())
                  | {config.scan_tier(c[1], {"own_tier": config.l2_tier(c[2])}) for c in config.EXPLORER_PROBED_SCANS})


def _chain_tiers() -> list[str]:
    """PR4C.2 (Jake's run 2026-11-12: "tier chain TIMED OUT after 240s — CAUSE: CODE", every call at its usual speed): the
    contract reads ran every project in ONE thread under one budget, and a cut-off dropped every stock it had read
    (Chainlink, GEODNET, Maple). One tier per project with contracts — chain@<project>, each with the chain budget and its
    own reader — so a slow project can only time out itself and the projects read side by side."""
    import config                                                    # noqa: PLC0415
    return [f"chain{config.PROJECT_TIER_SEP}{p['name']}" for p in config.PROJECTS if p.get("contracts")]


def _chain_factory(tier: str):
    only = tier.split("@", 1)[1]
    return lambda ctx: Chain(prior_values=ctx["prior_values"], prior_dates=ctx["prior_dates"],
                             prior_sources=ctx["prior_sources"], prior_delta=ctx["prior_delta"], only=only)


_at_chain = next(i for i, t in enumerate(TIER_ORDER) if t[0] == "tron_node")
TIER_ORDER[_at_chain:_at_chain] = [(t, 2, _chain_factory(t)) for t in _chain_tiers()]

_at = next(i for i, t in enumerate(TIER_ORDER) if t[0] == "explorer_gauge") + 1
TIER_ORDER[_at:_at] = [(t, 2, (lambda tier: (lambda ctx: LogScan(own_tier=tier, last_dates=ctx.get("last_dates"))))(t))
                       for t in _l2_tiers()]


def _resolve_tier_collisions(out: FetchOutput) -> None:
    """Stop a later tier silently overwriting an earlier one for the same figure.

    Frames are concatenated in tier order and the store upserts on (date, project, metric), so
    without this the LAST writer wins — meaning a tier 3 page scrape would overwrite a verified
    tier 2 contract read, and the verified address would never reach the sheet.

    Two sources for one figure is usually a mistake in the registry: the deliberate case is a
    cross-check, which is stored under its own metric name and never collides. So a collision is
    resolved in favour of the tier that ran FIRST (contract before page) and flagged to the
    Review Queue, because one of the two entries is pointing at the wrong metric.
    """
    frame = out.frame()
    if frame.empty:
        return
    key = ["date", "project", "metric"]
    dupes = frame[frame.duplicated(subset=key, keep=False)]
    if dupes.empty:
        return
    # only a collision ACROSS tiers is a problem; within one adapter the last value is intended
    clashing = (dupes.groupby(key)["tier"].nunique() > 1)
    clashing = set(clashing[clashing].index)
    if not clashing:
        return

    # ON-CHAIN FIRST WHERE DECIDED (config.TOTAL_SUPPLY_ONCHAIN_FIRST, Jake 2026-10-11): the chain read is moved ahead
    # of the earlier tier for those (project, total_supply) keys, so it is the one kept — here and in the dedupe below
    first = config.TOTAL_SUPPLY_ONCHAIN_FIRST
    if first:
        pri = ((frame["metric"] == "total_supply") & frame["project"].isin(list(first))
               & frame["source"].astype(str).str.startswith("chain:"))
        frame = pd.concat([frame[pri], frame[~pri]]).reset_index(drop=True)
        dupes = frame[frame.duplicated(subset=key, keep=False)]
    for (date, project, metric), group in dupes.groupby(key):
        if (date, project, metric) not in clashing:
            continue
        ordered = group.sort_index()
        kept, dropped = ordered.iloc[0], ordered.iloc[1:]
        if metric == "total_supply" and project in first and str(kept["source"]).startswith("chain:"):
            for _, row in dropped.iterrows():
                log.info("total supply on-chain first on %s (config.TOTAL_SUPPLY_ONCHAIN_FIRST): keeping %s, not "
                         "storing tier %s (%s) %s", project, kept["source"], row["tier"], row["source"], row["value"])
            continue
        for _, row in dropped.iterrows():
            log.warning("tier collision on %s/%s: keeping tier %s (%s), dropping tier %s (%s)",
                        project, metric, kept["tier"], kept["source"], row["tier"], row["source"])
            out.review_item(project, metric, "tier_collision", "rejected",
                            value=row["value"], prior_value=kept["value"], date=date,
                            source=f"dropped {row['source']} (tier {row['tier']}) in favour of "
                                   f"{kept['source']} (tier {kept['tier']})",
                            tier=int(row["tier"]) if pd.notna(row["tier"]) else None)
            out.gap(project, metric,
                    reason=f"two sources wrote the same figure: {kept['source']} (tier {kept['tier']}) and "
                           f"{row['source']} (tier {row['tier']}). The earlier tier was kept.",
                    tiers_attempted=f"{kept['tier']},{row['tier']}",
                    suggestion="One of these is pointing at the wrong metric. A deliberate second source should "
                               "be a cross-check stored under its own metric name (see cross_checks in config.py), "
                               "not written over the primary.")

    # ===== A ROW THAT LOSES A COLLISION MUST NOT ALSO BE THRESHOLD-CHECKED. Added 2026-09-23. =====
    # validate_frame runs per TIER, inside the fetch loop, and collisions are only resolved here
    # afterwards — so the losing row has already been compared against the stored series and
    # flagged. Aethir's rejected chain read (3.45bn against CoinGecko's 42bn) arrived in the
    # Review Queue as a -92% change_threshold, which reads as "this series collapsed" when what
    # actually happened is "two sources disagree and we kept the other one".
    #
    # That is doubly wrong: the number is not going to be stored, so a flag about how much it
    # moved is a flag about a value nobody will see — and it is filed under the wrong reason, so
    # the real finding (the disagreement, already recorded as tier_collision above) gets one row
    # while the artefact gets another beside it.
    #
    # REMOVED HERE RATHER THAN PREVENTED EARLIER, because this is the first point at which the
    # collision is known. The tier_collision row itself stays: that IS the finding.
    losers = {(row["project"], row["metric"], str(row["date"])[:10], int(row["tier"]))
              for (date, project, metric), group in dupes.groupby(key)
              if (date, project, metric) in clashing
              for _, row in group.sort_index().iloc[1:].iterrows()
              if pd.notna(row["tier"])}
    before = len(out.review)
    out.review = [r for r in out.review
                  if not (r["reason"] == REASON_CHANGE
                          and (r["project"], r["metric"], r["date"], r["tier"]) in losers)]
    if len(out.review) < before:
        log.info("dropped %d change_threshold flag(s) on rows that lost a tier collision — the "
                 "disagreement is recorded as tier_collision, which is the actual finding",
                 before - len(out.review))

    deduped = frame.drop_duplicates(subset=key, keep="first")
    out.frames = [deduped]


def _refuse_fallback_into_primary(out: FetchOutput, stored_long=None) -> list[str]:
    """A FALLBACK NEVER WRITES INTO A PRIMARY'S SERIES (G14 1; the rule corrected in G15 1b).

    A row whose measuring point is an EARLIER leg of the series' declared handover is refused when a row of a LATER leg
    — stored, or arriving in this run — is dated on or before it: the later leg is current from its first row, so an
    earlier leg's row after that is a fallback written into the primary. The CURRENT leg is NEVER refused. G14 also
    refused a current-leg row whenever an earlier leg's row was stored on or after its day (fetch.archive's
    interleave rule, right for a backfill dated in the past, wrong for today's read): on Jake's 10-23 run the chain's
    total_supply was refused against a CoinGecko row an earlier run had stored that morning, and Pendle's Optimism gauge
    scan (344 rows of 0) against Jake's hand-entered 0 of 2026-10-09. Now the current leg's row is stored and, on the
    same day, replaces the earlier leg's row (the store upserts on date, project, metric). Runs BEFORE the tier
    collisions, so two legs on one day leave the later. Returns the lines logged, one per refused row."""
    from .base import _measuring_point
    frame = out.frame()
    if frame.empty:
        return []
    keys = {(p, m) for p, m in frame[["project", "metric"]].drop_duplicates().itertuples(index=False)
            if (config.declared_handover(p, m) or {}).get("ordered_points")}
    if not keys:
        return []
    st = (stored_long.assign(date=pd.to_datetime(stored_long["date"]))
          if stored_long is not None and not getattr(stored_long, "empty", True) else None)
    drop, lines = [], []
    for p, m in sorted(keys):
        pts = [_measuring_point(x) for x in config.declared_handover(p, m)["ordered_points"]]
        lead = config.handover_monthly_leg(p, m)
        legs = []                                        # (date, leg index, value, source) of every known row
        if st is not None:
            for r in st[(st["project"] == p) & (st["metric"] == m)].itertuples(index=False):
                q = _measuring_point(str(r.source))
                if q in pts and not (lead and q == lead[0]):
                    legs.append((pd.Timestamp(r.date), pts.index(q), r.value, "stored"))
        rows = frame[(frame["project"] == p) & (frame["metric"] == m)]
        for i, r in rows.iterrows():
            q = _measuring_point(str(r["source"]))
            if q in pts and not (lead and q == lead[0]):
                legs.append((pd.Timestamp(r["date"]), pts.index(q), r["value"], "this run"))
        for i, r in rows.iterrows():
            q = _measuring_point(str(r["source"]))
            if q not in pts or (lead and q == lead[0]):
                continue
            k, day = pts.index(q), pd.Timestamp(r["date"])
            later = [x for x in legs if x[1] > k and x[0] <= day]
            if not later:
                continue                                 # the current leg, or an earlier leg before the switch
            first = min(later, key=lambda x: x[0])
            cur = max(later, key=lambda x: x[0])
            drop.append(i)
            lines.append((p, f"FALLBACK REFUSED {p} / {m} {day.date()} from {r['source']}: the series' current leg "
                             f"{pts[first[1]]} has rows from {first[0].date()} ({first[3]}) — an earlier leg's row "
                             f"after that is a fallback; the series keeps its current leg's value "
                             f"({float(cur[2]):,.6g} on {cur[0].date()}, {pts[cur[1]]})"))
    for p, line in lines:
        out.warn("fallback_guard", p, line)
    if drop:
        out.frames = [frame.drop(index=drop)]
    return [line for _p, line in lines]


def _resolve_period_overlaps(out: FetchOutput) -> None:
    """Stop two tiers double counting the same FLOW over the same month.

    The collision guard above catches two sources writing the same DATE. A period aggregate and a
    running delta never share a date, and still double count: GEODNET's Dune backfill writes one
    monthly total dated at the month start, while the tier 2 contract read writes a delta on each
    run day. Both inside a 90-day window sums the month twice, in gross burn — the headline
    figure of the whole exercise — and nothing about the result looks wrong.

    Resolved the same way as a same-date collision, and for the same reason: the earlier tier is
    the verified primary, the later tier is backfill for periods the primary does not cover. So
    the later tier's rows are dropped for MONTHS THE EARLIER TIER ALREADY COVERS, never for the
    months it does not — a backfill still fills the history in front of the contract read.
    """
    frame = out.frame()
    if frame.empty:
        return
    flows = {m for m, spec in config.METRICS.items() if spec.get("kind") == "flow"}
    mask = frame["metric"].isin(flows) & frame["tier"].notna()
    if not mask.any():
        return
    f = frame[mask].assign(_month=frame.loc[mask, "date"].dt.to_period("M"))

    drop = []
    for (project, metric, month), g in f.groupby(["project", "metric", "_month"], sort=True):
        tiers = sorted({int(t) for t in g["tier"]})
        if len(tiers) < 2:
            continue
        keep_tier, losers = tiers[0], g[g["tier"].astype(int) != tiers[0]]
        drop.extend(losers.index.tolist())
        kept_total = float(g[g["tier"].astype(int) == keep_tier]["value"].sum())
        for lose_tier in tiers[1:]:
            lost = losers[losers["tier"].astype(int) == lose_tier]
            log.warning("period overlap on %s/%s in %s: keeping tier %d, dropping %d row(s) from tier %d",
                        project, metric, month, keep_tier, len(lost), lose_tier)
            out.review_item(project, metric, "period_overlap", "rejected",
                            value=float(lost["value"].sum()), prior_value=kept_total,
                            date=str(month), source=f"dropped {len(lost)} tier {lose_tier} row(s) covering "
                                                    f"{month}, already covered by tier {keep_tier}",
                            tier=lose_tier)
        out.gap(project, f"[data] {metric} double counted in {month}",
                reason=f"tier {keep_tier} and tier {', '.join(str(t) for t in tiers[1:])} both reported "
                       f"{metric} for {month} on different dates. A flow counted twice inside the trailing "
                       f"window overstates it, so the later tier's rows for that month were dropped.",
                tiers_attempted=", ".join(str(t) for t in tiers),
                suggestion=f"Expected where a tier 4 backfill reaches into months the live read already "
                           f"covers — nothing to fix, the overlap is removed. Investigate only if tier "
                           f"{keep_tier} is NOT the right source for {metric} in {month}.")
    if drop:
        out.frames = [frame.drop(index=drop)]


# How a burn mechanism relates issuance to the change in total supply. This is the whole reason
# issuance is derived per-model rather than with one formula: the two models give DIFFERENT
# answers from identical inputs, and picking the wrong one is not a small error — it is the burn
# counted twice, or not at all.
#
#   PROTOCOL BURN destroys supply, so totalSupply falls by the burn:
#       d(totalSupply) = issuance - burn    =>   issuance = d(totalSupply) + burn
#
#   TRANSFER BURN moves tokens to an address nobody controls. They still EXIST, and ERC-20
#   totalSupply still counts them, so the burn never appears in the supply change at all:
#       d(totalSupply) = issuance           =>   issuance = d(totalSupply)
#   Adding burn here would invent issuance that never happened. The dead-address balance is
#   subtracted separately, where effective/economic float is what is wanted.
#   NO BURN at all: nothing is destroyed, so the supply change is issuance outright.
#       d(totalSupply) = issuance
#   Declared, never inferred. A project with no burn address in config might have no burn, or
#   might have one nobody has found yet — and those produce the same empty config.
# MOVED TO config.issuance_supply_rule, 2026-09-21, AND THE MOVE IS THE FIX.
#
# The table used to live here and key on the burn mechanism alone, with
# transfer_to_dead_address -> "delta_only" on the reasoning that a transfer burn does not reduce
# the contract's totalSupply. True of the CONTRACT's figure; false of the PROVIDER's, and the
# provider's is what the store holds: CoinGecko's total_supply for these tokens is contract
# totalSupply MINUS the dead-address balance, confirmed to the token on GEODNET and within read
# timing on Uniswap. Differencing a net-of-burn figure and calling the result gross understates
# issuance by exactly the burn — which for a non-minting token is roughly -burn, and is how
# Uniswap came to report -242,000.
#
# The formula follows the convention of the SUPPLY FIGURE, not the burn mechanism. See
# config.issuance_supply_rule and the per-project total_supply_convention fields.
ISSUANCE_FROM_SUPPLY_DELTA = config.ISSUANCE_FROM_SUPPLY_DELTA_BY_MECHANISM


REASON_RATIO_FELL = "accrued_rate_fell"
REASON_RATIO_ROSE_TOO_FAST = "accrued_rate_implausible"
# Same "derived:" prefix the issuance derivation uses, so the source string says at a glance
# that this figure was computed here rather than read from anywhere.
SOURCE_DERIVED = "derived"


def _derive_lock_ratio(out: FetchOutput, projects: list[dict], prior_values: dict,
                       prior_delta: dict | None = None,
                       prior_dates: dict | None = None) -> None:
    """Assets per share for a COMPOUNDING stake, and a flag on the ONE direction that matters.

    Ether.fi's sETHFI compounds — settled on-chain 2026-09-14 at block 25,982,077, where
    89,748,241.267610 shares claimed 111,163,214.703019 ETHFI. So a gap between the share
    figure and the asset figure is EXPECTED AND INFORMATIVE, which is the opposite of Chainlink's
    cross-check, where the two readings should agree and a gap is the finding.

    That inverts what a check should do. Flagging divergence would flag healthy accrual on every
    single run and train the reader to ignore the Review Queue. What carries information is the
    DIRECTION: a rising ratio is rewards accruing, and a FALLING one means rewards stopped or
    holders are exiting at a discount. The LEVEL is never the finding — 1.24 is not "too high",
    and neither would 3.0 be — so nothing here compares against a threshold.

    ===== AND THE SECOND FLAG IS ON THE RATE, WHICH IS NOT THE LEVEL. Added 2026-09-23. =====

    ** A TENFOLD ACCELERATION PASSED SILENTLY, ON THE SERIES THAT IS NOW A DENOMINATOR. **
    sETHFI ran 1.238612 (09-14) -> 1.239700 (09-21) -> 1.244475 (09-23): 0.0126%/day over the
    first window and 0.1924%/day over the second, which is 15x and annualises past 100%. Every
    step was an INCREASE, so the direction check — correctly, by its own contract — said nothing.

    THE PARAGRAPH ABOVE STILL HOLDS AND THIS DOES NOT CONTRADICT IT. The level is still never the
    finding: 1.244475 is not flagged for being 1.244475. What is flagged is a MOVE too large for
    the time it took, which is a different quantity and one a staking yield does bound — an
    accrual implying 100%/yr is either not a staking yield or not an accrual.

    ** THE FLAG IS THE OUTPUT AND THE ANNUALISED FIGURE IS NOT STORED ANYWHERE. ** It is computed
    to make the comparison and quoted in the basis as an interval artefact, explicitly labelled.
    Two points across two days cannot measure a yield, and a number that looks like one gets
    quoted as one. Nothing is blanked, suppressed or rescaled: the ratio is stored exactly as
    measured, because the check is about whether a human should look, not about what is true.

    OPT-IN PER PROJECT via lock_ratio.max_annualised_accrual. A project without it gets the
    direction check alone, which is what every project had before.

    Config-driven rather than hardcoded to Ether.fi: a project declares `lock_ratio` naming its
    numerator, denominator and output metric, or gets no ratio at all.
    """
    frame = out.frame()
    if frame.empty:
        return
    latest = {(r.project, r.metric): (r.value, r.date)
              for r in frame.sort_values("date")[["project", "metric", "value", "date"]]
                            .itertuples(index=False)}

    for p in projects:
        spec = p.get("lock_ratio")
        if not spec:
            continue
        name = p["name"]
        num = latest.get((name, spec["numerator"]))
        den = latest.get((name, spec["denominator"]))
        if num is None or den is None:
            # ** "ABSENT" WAS THE WRONG WORD, AND IT SENT THE READER TO THE WRONG PLACE. **
            # A ratio from one number is not a ratio, so skipping is right — but the reason
            # mattered: Ether.fi's lock_assets_per_share has NEVER produced a value, and the
            # message said its denominator was absent. It is not absent. locked_tokens has 
            # rows in the store; they are a tier-4 Dune series, which runs as a BACKFILL and is
            # skipped once history exists, so it never appears in a run's frame and this
            # derivation never sees it. Not "did not arrive this run" — structurally cannot,
            # on every run, for as long as that source stays backfill-only.
            #
            # The distinction is exactly the one prior_values can make, so it is made here
            # rather than described in a comment nobody reads at 9am.
            missing = spec["numerator"] if num is None else spec["denominator"]
            side = "numerator" if num is None else "denominator"
            in_store = prior_values.get((name, missing)) is not None
            if in_store:
                why = (f"the store HOLDS {missing}, but nothing refreshed it this run — a "
                       f"backfill-only source (tier 4 Dune) is skipped once history exists, so "
                       f"this ratio cannot fire on any ordinary run. NOT a missing series: see "
                       f"the stale flag on {missing} itself. Deriving from the stored value "
                       f"instead would divide a fresh {spec['numerator']} by a frozen "
                       f"{spec['denominator']}, and this check reads DIRECTION — the drift would "
                       f"be the numerator's alone and would look exactly like real accrual")
            else:
                why = f"{missing} has no value in the store either — it has never been fetched"
            out.skipped(SOURCE_DERIVED, name,
                        f"{spec['metric']}: needs both {spec['numerator']} and "
                        f"{spec['denominator']} in the same run; {side} {missing} is not in this "
                        f"run's frame. {why}",
                        tier=2)
            continue
        if not den[0]:
            out.skipped(SOURCE_DERIVED, name,
                        f"{spec['metric']}: denominator {spec['denominator']} is zero — no ratio",
                        tier=2)
            continue

        ratio = float(num[0]) / float(den[0])
        when = max(num[1], den[1])
        out.add(point(name, spec["metric"], ratio, f"{SOURCE_DERIVED}:ratio", 2, when),
                SOURCE_DERIVED, name,
                f"{spec['metric']}={ratio:.8f} ({spec['numerator']} / {spec['denominator']})", 2)

        # THE FALL FLAG — the original, and the only one most projects have.
        prior = prior_values.get((name, spec["metric"]))
        if prior is None or prior <= 0:
            continue
        tol = float(spec.get("decrease_tolerance", 0.0))
        fall = (prior - ratio) / prior
        if fall > tol:
            out.review_item(name, spec["metric"], REASON_RATIO_FELL, "stored_flagged",
                            value=ratio, prior_value=prior, date=when,
                            source=f"{SOURCE_DERIVED}:ratio", tier=2)
            continue

        # THE RISE FLAG — see the docstring. A rise too large for the days it took.
        ceiling = spec.get("max_annualised_accrual")
        if not ceiling:
            continue
        # ===== ** THE RATE GUARD DIFFERENCES, SO IT TAKES THE EARLIER-DAY PAIR — NOT THE ONE
        # ** THE FALL CHECK USES. ** prior_values is latest_values(): the newest figure of ANY
        # date, today's included. Pairing that value with prior_dates (which comes from
        # values_before(today)) would put a value from one observation beside the DATE of a
        # different one, and on a same-day re-run that means dividing a near-zero move by a
        # multi-day interval — or a real move by zero days. The rate would be fiction either way.
        #
        # This is the same rule the comment in token_metrics.py sets out for every other
        # differencing operation, and the reason it exists is a real loss: PancakeSwap's
        # 59,857,159.01 burn was overwritten by a dust delta when a same-day prior was used.
        # prior_delta and prior_dates both come from values_before(), so they describe ONE
        # observation. The fall check keeps prior_values, which is right for it: a level
        # comparison wants the newest figure and has no interval to get wrong.
        base = (prior_delta or {}).get((name, spec["metric"]))
        prior_when = (prior_dates or {}).get((name, spec["metric"]))
        if base is None or base <= 0 or ratio <= base:
            continue
        if prior_when is None:
            # ** NO PRIOR DATE MEANS NO RATE, AND A RATE GUESSED FROM AN ASSUMED INTERVAL IS
            # ** WORSE THAN NO GUARD AT ALL. ** Assuming "probably a week" turns a 2-day move
            # into a plausible-looking weekly one and silences the exact case this exists for.
            # Reported so its silence is explicable rather than mistaken for a pass.
            out.skipped(SOURCE_DERIVED, name,
                        f"{spec['metric']}: the rise guard did not run — the store has a prior "
                        f"value but no prior DATE for it, so the interval is unknown and a rate "
                        f"cannot be formed. The direction check ran as normal.", tier=2)
            continue
        days = (pd.Timestamp(when) - pd.Timestamp(prior_when)).days
        if days <= 0:
            continue
        implied = (ratio / base) ** (365.0 / days) - 1.0
        if implied <= float(ceiling):
            continue
        out.review_item(
            name, spec["metric"], REASON_RATIO_ROSE_TOO_FAST, "stored_flagged",
            value=ratio, prior_value=base, date=when,
            source=f"{SOURCE_DERIVED}:ratio", tier=2,
            basis=(f"the ratio moved {base:.6f} -> {ratio:.6f} in {days} day(s), which is "
                   f"{((ratio / base) ** (1.0 / days) - 1.0) * 100:.4f}%/day — faster than a "
                   f"staking yield explains. It is STORED AS MEASURED and nothing is blanked: "
                   f"the flag is the output. "
                   f"** THE ANNUALISATION IS AN INTERVAL ARTEFACT, NOT A YIELD, AND IS NOT "
                   f"STORED ANYWHERE: ** compounding this {days}-day move over a year gives "
                   f"{implied * 100:.1f}% against a declared {float(ceiling) * 100:.0f}% "
                   f"ceiling, and it is quoted only to say WHY this is being raised. Do not "
                   f"read it as a rate of return. "
                   f"WHAT TO LOOK AT: whether the move is a lumpy reward deposit (assets step, "
                   f"shares flat), a withdrawal at a discount or an exit fee (shares fall "
                   f"faster than assets, so the ratio rises with no reward arriving at all), or "
                   f"a genuine change in the reward rate. The three are not distinguishable "
                   f"from this ratio alone — compare {spec['numerator']} against "
                   f"{spec['denominator']} across the same window."))


def _derive_pool_release(out: FetchOutput, projects: list[dict], prior_delta: dict,
                         prior_dates: dict) -> None:
    """Tokens released from a pre-minted pool, as the gap between two supply series.

    ===== ** RELEASE IS NOT ISSUANCE, AND THE WHOLE POINT IS THAT THEY LOOK ALIKE. ** =====
    Minting creates tokens: total supply rises and circulating rises with it. Releasing moves
    tokens that ALREADY EXIST out of a locked pool: circulating rises and total does not. Both
    raise circulating supply, so a reader watching that column alone cannot tell a protocol
    inflating from one distributing what it pre-minted years ago — and for the DePIN names the
    second is the entire supply-side story.

        pool_release_tokens = d(circulating_supply) - d(total_supply)

    Total flat while circulating rises gives exactly the release. Minting straight into
    circulation gives zero, which is the discrimination worth having.

    ** NEVER CLAMPED. ** A negative value means circulating fell faster than total — tokens
    going back OUT of circulation, into a lockup or a treasury purchase. That is real, and it is
    the direction a "releases can't be negative" floor would silently erase.

    ** IT INHERITS COINGECKO'S JUDGEMENT AND SAYS SO. ** circulating_supply is a third-party
    ESTIMATE resting on their classification of what counts as circulating, and differencing two
    independently-sourced stocks compounds both their errors. That is why this is the
    cross-check wherever a measured outflow exists, and the primary only where one does not.
    """
    frame = out.frame()
    if frame.empty:
        return
    latest = {(r.project, r.metric): (r.value, r.date)
              for r in frame.sort_values("date")[["project", "metric", "value", "date"]]
                            .itertuples(index=False)}
    for p in projects:
        name = p["name"]
        if "pool_release_tokens" not in config.metrics_for_project(p):
            continue
        # A PAGE-MEASURED RELEASE IS THE ONLY ROUTE (Maple's SSF, 2026-09-30): declared on the page
        # block, so the derivation never writes beside it — not even on a day the page fails.
        held = p.get("pool_release_tokens_blocked")
        if held:
            out.skipped(SOURCE_DERIVED, name,
                        f"pool_release_tokens: NOT derived — {held['status']}: {held['why']}", tier=2)
            continue
        # ** A MEASURED RELEASE WINS, AND THE DERIVATION STANDS DOWN RATHER THAN COMPETING. **
        # POOL_RELEASE_ROUTES: where a Transfer-event scan of the pool wallet exists and passed
        # its reconciliation this run, it is primary. Writing the derived figure beside it would
        # hand the choice to the tier-collision guard. If the scan failed, nothing measured is in
        # the frame and the derivation runs exactly as before — the column never goes blank
        # because a new route did not answer.
        if (name, "pool_release_tokens") in {(r.project, r.metric) for r in
                                             frame[["project", "metric"]].itertuples(index=False)}:
            out.skipped(SOURCE_DERIVED, name,
                        "pool_release_tokens: NOT derived — a measured release (Transfer events "
                        "out of the pool wallets) is in the frame this run and is primary.", tier=2)
            continue
        # THE PAIR IS BOTH COINGECKO'S (Round G4 item 3): where our total is the net read-time view
        # (config.TOTAL_SUPPLY_NET — Hyperliquid, GEODNET) no total_supply row is ever in the run ("missing
        # total_supply in this run" on every run since G2-D2); CoinGecko's own total is, as total_supply_coingecko —
        # the same source as circulating_supply, and the figure total_supply held for them before G2. Never our net
        # total against CoinGecko's circulating: that would difference two classifications.
        tm = "total_supply_coingecko" if name in config.TOTAL_SUPPLY_NET else "total_supply"
        circ, total = latest.get((name, "circulating_supply")), latest.get((name, tm))
        if circ is None or total is None:
            missing = [m for m, v in (("circulating_supply", circ), (tm, total))
                       if v is None]
            out.skipped(SOURCE_DERIVED, name,
                        f"pool_release_tokens: needs BOTH circulating_supply and total_supply "
                        f"in this run; missing {', '.join(missing)}. The figure is the gap "
                        f"between the two, so one of them alone says nothing.", tier=2)
            continue
        p_circ = prior_delta.get((name, "circulating_supply"))
        p_total = prior_delta.get((name, tm))
        if p_circ is None or p_total is None:
            out.skipped(SOURCE_DERIVED, name,
                        f"pool_release_tokens: a FLOW needs an earlier-dated reading of both "
                        f"stocks to difference against, and the store has none for "
                        f"{'circulating_supply' if p_circ is None else tm}. Not a "
                        f"gap in the source: the series simply has no prior yet.", tier=2)
            continue
        d_circ, d_total = float(circ[0]) - float(p_circ), float(total[0]) - float(p_total)
        release = d_circ - d_total
        when = max(circ[1], total[1])
        # ** THE TWO STOCKS MUST BE DIFFERENCED OVER THE SAME WINDOW. ** They are fetched
        # independently, so their prior readings can sit on different dates — and subtracting a
        # 7-day change from a 1-day change produces a number with no referent that still looks
        # like a release.
        dc, dt = prior_dates.get((name, "circulating_supply")), prior_dates.get((name, tm))
        if dc is not None and dt is not None and pd.Timestamp(dc) != pd.Timestamp(dt):
            out.skipped(SOURCE_DERIVED, name,
                        f"pool_release_tokens: the two stocks' prior readings are on DIFFERENT "
                        f"dates ({str(dc)[:10]} and {str(dt)[:10]}), so differencing them would "
                        f"subtract a change over one window from a change over another. "
                        f"NOTHING STORED — this resolves itself once both series have a reading "
                        f"on the same day.", tier=2)
            continue
        # A ONE-DAY CHANGE ONLY (Round G5 item 8a, the G3-7a rule): CoinGecko serves no supply history, so the prior is
        # the last STORED reading — after a day with no run it is two or more days back, and that change booked on one
        # day reads as a day's release several times too large. Not stored; the next consecutive-day pair is.
        if dc is not None:
            span = (pd.Timestamp(when).normalize() - pd.Timestamp(dc).normalize()).days
            if span > 1:
                out.skipped(SOURCE_DERIVED, name,
                            f"pool_release_tokens: the prior readings are {span} days back ({str(dc)[:10]}); a change "
                            f"over {span} days is not one day's release — NOT STORED (d(circulating) {d_circ:,.0f} - "
                            f"d({tm}) {d_total:,.0f} = {release:,.0f} over the span)", tier=2)
                continue
        # R42h (Jake 2026-12-07): THE CURRENT UTC DAY IS NOT A DAY YET — the partial-day rule the daily flows follow
        # (config.drop_current_day, fetch.validate). Where the series is a MEASURED UTC-day release (a balance_flows
        # read of pool_release_tokens: GEODNET's mining wallets), this fallback's row dated today is a part day in it —
        # GEODNET's 2026-12-07 row read at 09:17 — and while it is the series' newest row the catch-up routes the
        # series' holes to "derived" instead of the balance_flow replay. Not stored, and said; the measured read stores
        # the day once it has closed.
        measured = any(bf.get("metric") == "pool_release_tokens" for bf in p.get("balance_flows") or ())
        if measured and pd.Timestamp(when).normalize() >= today():
            out.skipped(SOURCE_DERIVED, name,
                        f"pool_release_tokens: the derived row dated {str(when)[:10]} is TODAY and was NOT STORED — "
                        f"this series is a measured UTC-day release (balance_flows), and the current day is not a "
                        f"day yet. The measured read stores {str(when)[:10]} once it has closed. (d(circulating) "
                        f"{d_circ:,.0f} - d({tm}) {d_total:,.0f} = {release:,.0f} since the prior readings)", tier=2)
            continue
        out.add(point(name, "pool_release_tokens", release,
                      f"{SOURCE_DERIVED}:d_circulating-d_total", 2, when),
                SOURCE_DERIVED, name,
                f"pool_release_tokens={release:,.0f} = d(circulating) {d_circ:,.0f} - "
                f"d({tm}) {d_total:,.0f}. RELEASE, NOT ISSUANCE: supply that already existed "
                f"entering circulation. Derived from two independently-sourced CoinGecko "
                f"stocks, so it carries their classification of what counts as circulating.", 2)


def _derive_lock_duration(out: FetchOutput, projects: list[dict]) -> None:
    """Average remaining lock, recovered from two aggregates instead of enumerating every NFT.

    ===== ** THE MODEL IS CONFIRMED FROM AERODROME'S OWN SOURCE, NOT ASSUMED. ** =====
    VotingEscrow.sol line 26 states the decay is LINEAR and MAXTIME is four years (line 549).
    Lines 603-604 give each position's weight as `amount / MAXTIME * (end - now)`, so summing
    over positions:

        totalSupply = SUM(amount_i x remaining_i) / MAXTIME  +  permanentLockBalance

    and the amount-weighted mean remaining duration is
    (totalSupply - permanent) / (locked - permanent) x MAXTIME. Two extra eth_calls, against a
    per-NFT enumeration of every position.

    ** THE PERMANENT TRANCHE COMES OFF BOTH SIDES, AND THE NAIVE RATIO MISSES IT. **
    BalanceLogicLibrary.supplyAt returns `bias + permanentLockBalance` — a permanent position
    contributes its FULL amount for ever. Left in, it drags the ratio toward 1.0 and the column
    reports "nearly four years remaining" for locks that have no end date at all. The bias runs
    in the direction that makes the protocol look most locked-in, which is the direction nobody
    questions.

    ** IT IS A PROXY AND THE LABEL SAYS SO. ** The same mean fits "everyone at two years" and
    "half at four years, half about to expire". A distribution needs the enumeration this
    avoids — recorded as next_step in config, deliberately not started here.
    """
    frame = out.frame()
    if frame.empty:
        return
    latest = {(r.project, r.metric): (r.value, r.date)
              for r in frame.sort_values("date")[["project", "metric", "value", "date"]]
                            .itertuples(index=False)}
    for p in projects:
        spec = p.get("lock_duration_proxy")
        if not spec:
            continue
        name = p["name"]
        if (name, spec["metric"]) in {(r.project, r.metric) for r in
                                      frame[["project", "metric"]].itertuples(index=False)}:
            # A SOURCED FIGURE WINS AND THE PROXY STANDS DOWN. A proxy beside a measurement is a
            # second measuring point, and the two alternating blank the column.
            out.skipped(SOURCE_DERIVED, name,
                        f"{spec['metric']}: NOT derived — the metric already has a figure this "
                        f"run, and a PROXY must never alternate with a measurement.", tier=2)
            continue
        parts = {k: latest.get((name, spec[k])) for k in ("voting_power", "locked", "permanent")}
        missing = [spec[k] for k, v in parts.items() if v is None]
        if missing:
            out.skipped(SOURCE_DERIVED, name,
                        f"{spec['metric']}: needs {spec['voting_power']}, {spec['locked']} and "
                        f"{spec['permanent']} in the SAME run; missing {', '.join(missing)}. "
                        f"** {spec['permanent']} IS NOT OPTIONAL: ** a permanent lock never "
                        f"decays, so dropping it from the arithmetic reports positions with no "
                        f"end date as nearly-full-length locks.", tier=2)
            continue
        vp, locked, perm = (float(parts["voting_power"][0]), float(parts["locked"][0]),
                            float(parts["permanent"][0]))
        num, den = vp - perm, locked - perm
        if den <= 0:
            # EVERYTHING PERMANENT IS A REAL STATE, NOT A FAILURE, and it has no average
            # remaining duration because nothing is counting down.
            out.skipped(SOURCE_DERIVED, name,
                        f"{spec['metric']}: the decaying cohort is empty — {spec['locked']} "
                        f"{locked:,.0f} minus {spec['permanent']} {perm:,.0f} is {den:,.0f}. "
                        f"Every lock is permanent, so there is no remaining duration to "
                        f"average. Not a gap: see {spec['permanent']}.", tier=2)
            continue
        days = num / den * float(spec["max_days"])
        lo, hi = spec["sanity"]["min_days"], spec["sanity"]["max_days"]
        if not (lo <= days <= hi):
            # ** OUT OF BAND MEANS THE MODEL IS WRONG, NOT THAT THE NUMBER NEEDS CLIPPING. **
            # Remaining duration cannot exceed the contract's own maximum or go negative, so a
            # value outside [0, MAXTIME] means an input is not what this derivation thinks it
            # is. Storing a clipped figure would hide that.
            out.skipped(SOURCE_DERIVED, name,
                        f"{spec['metric']}: {days:,.1f} days is outside the contract's own "
                        f"0-{hi} bound, so an input is not what this derivation thinks it is — "
                        f"NOTHING STORED and nothing clipped. voting_power={vp:,.0f} "
                        f"locked={locked:,.0f} permanent={perm:,.0f}. Re-read "
                        f"{spec['source_url']} (last read {spec['source_date']}) before "
                        f"changing anything here.", tier=2)
            continue
        when = max(v[1] for v in parts.values())
        out.add(point(name, spec["metric"], days, f"{SOURCE_DERIVED}:decay_proxy", 2, when),
                SOURCE_DERIVED, name,
                f"{spec['metric']}={days:,.1f} — PROXY, not a measurement: "
                f"({spec['voting_power']} {vp:,.0f} - {perm:,.0f} permanent) / "
                f"({spec['locked']} {locked:,.0f} - {perm:,.0f}) x {spec['max_days']} days. "
                f"Amount-weighted MEAN over the decaying cohort only; no distribution can be "
                f"read off it.", 2)


def _stored_prices(stored_long, frame) -> dict:
    """{(project, 'YYYY-MM-DD'): price_usd} over the STORED history plus this run (this run wins).
    Jake's run 2026-10-05 21:00: the write-time valuations read this run's frame only, which since the
    incremental fetch holds a day or two of prices — Chainlink valued 2 of 431 buyback rows with 389
    prices stored."""
    parts = [f[f.metric == "price_usd"][["project", "date", "value"]]
             for f in (stored_long, frame) if f is not None and not getattr(f, "empty", True)]
    out = {}
    for f in parts:
        for r in f.itertuples(index=False):
            if r.value is not None and not pd.isna(r.value):
                out[(r.project, str(pd.Timestamp(r.date).date()))] = float(r.value)
    return out


def _derive_buyback(out: FetchOutput, projects: list[dict], stored_long=None) -> None:
    """actual_buyback_tokens where the destination makes it a re-labelling, and its USD twin.

    TWO DERIVATIONS, BOTH OF WHICH WERE BEING ASKED FOR AS SOURCES.

    (1) A BURN-DESTINATION BUYBACK IS THE BURN. Where a protocol buys its token and destroys it,
    the buyback flow and the burn flow are ONE EVENT under two names. It was gapping as
    "no buyback_fund_balance contract", which is the wrong instruction — there is no fund,
    because the tokens no longer exist. Taken from gross_burn_tokens rather than sourced again:
    two reads of one event can disagree, and then the sheet shows a protocol that burned more
    than it bought.

    (2) THE USD FIGURE IS THE TOKEN FIGURE PRICED. actual_buyback_usd had ten gaps asking for a
    source. It is not a separate observation — a buyback is one event with a token amount and a
    price — so sourcing it separately invites a USD figure that disagrees with its own tokens.

    ** A SOURCED SERIES ALWAYS WINS, AND THE DERIVATION IS SKIPPED RATHER THAN RANKED. ** GEODNET
    publishes both legs through Dune 8683175. Emitting a derived row beside a measured one would
    put the collision guard in charge of which survives, which is a rule about tiers, not about
    evidence. Where the frame already holds the metric, nothing is derived and the skip says so.

    PRICED ON THE FLOW'S OWN DATE, not on today's price. A burn that happened in July valued at
    September's price is not what was spent, and for a monthly series the error compounds across
    the whole window.
    """
    frame = out.frame()
    if frame.empty:
        return
    have = set(map(tuple, frame[["project", "metric"]].drop_duplicates().to_numpy()))
    price_on = _stored_prices(stored_long, frame)
    latest_price = {}
    for r in frame[frame.metric == "price_usd"].sort_values("date").itertuples(index=False):
        latest_price[r.project] = (r.value, str(r.date)[:10])

    for p in projects:
        name = p["name"]
        route = config.buyback_route(name)

        # ===== A DECLARED SOURCE OWNS THE COLUMN, WHATEVER RAN TODAY. Fixed 2026-09-22. =====
        # The `have` test below asks what is in THIS RUN's frame, and tier 4 is a backfill that
        # does not run every day. So on the days GEODNET's Dune query did not run, the derivation
        # wrote actual_buyback_usd from tokens x price into a column that already had a measured
        # series — and the two sources alternating read as MEASURING_POINT_CHANGED, which blanked
        # the column. Whether a source exists is a fact about config, not about which tiers
        # happened to run this morning, so it is asked of config.
        sourced = {m for m in ("actual_buyback_tokens", "actual_buyback_usd")
                   if config.dune_query_declared(name, m)}
        for m in sorted(sourced):
            out.skipped(SOURCE_DERIVED, name,
                        f"{m}: NOT derived — Dune query "
                        f"{config.dune_query_declared(name, m)} sources this column. A derivation "
                        f"beside a measurement is a second measuring point, and the two "
                        f"alternating blank the series.", tier=2)
        # A DECLARED LOG SCAN OWNS ITS COLUMN TOO (Jake's run 2026-10-06, Sky): when it did not produce this
        # run, the burn/split relabel is NOT written in its place — said, with the scan named.
        scan = config.log_scan_declared(name, "actual_buyback_tokens")
        if scan and "actual_buyback_tokens" not in {m for n, m in have if n == name}:
            sourced.add("actual_buyback_tokens")
            out.skipped(SOURCE_DERIVED, name,
                        f"actual_buyback_tokens: NOT derived from {route.get('route')} route — log scan {scan} "
                        f"sources this column and produced nothing this run (see its line); a relabelled "
                        f"row beside the scan's rows would blank the series as MEASURING_POINT_CHANGED. "
                        f"The stored scan series stands.", tier=2)
        # NO AUTOMATIC CROSS-CHECK AGAINST IT, and that is a refusal rather than an omission.
        # GEODNET's sourced figure is MONTHLY and priced per transaction inside the query; the
        # derivation would price a month's tokens at one day's price. The two disagreeing would
        # say nothing about either, so a comparison here would generate a flag a human has to
        # dismiss every month — which is how real flags stop being read.

        # (1) THE BURN ROUTE.
        if (route["route"] == "burn" and "actual_buyback_tokens" not in sourced
                and "actual_buyback_tokens" not in {m for n, m in have if n == name}):
            src = frame[(frame.project == name) & (frame.metric == route["metric"])]
            if src.empty:
                out.skipped(SOURCE_DERIVED, name,
                            f"actual_buyback_tokens: the buyback burns, so it equals "
                            f"{route['metric']} — which produced nothing this run, so there is "
                            f"nothing to re-label. Not a separate gap: see {route['metric']}.",
                            tier=2)
            else:
                rows = src.copy()
                rows["metric"] = "actual_buyback_tokens"
                rows["source"] = rows["source"].astype(str).map(
                    lambda s: config.mark_source(s, "as-buyback"))
                out.add(rows, SOURCE_DERIVED, name,
                        f"actual_buyback_tokens = {route['metric']} ({len(rows)} row(s)) — one "
                        f"event, two names: the bought tokens are the burned tokens", 2)
                have |= {(name, "actual_buyback_tokens")}

        # (2) THE USD TWIN, for whatever token series now exists.
        # ===== THE SPLIT ROUTE: THE SUPPLY-REDUCTION LEG IS A BURN, SO IT RE-LABELS TOO. =====
        # Added 2026-09-23 for Sky. Stage 2 spends 27.5% of NPS on SKY: 22.5 points go to
        # stakers (distributed, unmeasured — no stock, no burn) and 5 points are bought and
        # BURNED. The burn leg is the same event as gross_burn_tokens, exactly as GEODNET's whole
        # buyback is, so it is taken from that series rather than sourced again — and marked
        # PARTIAL, because it is one leg of two and the sheet must not read it as the whole
        # buyback. Where the burn series produced nothing (Sky's scan is blocked by the provider
        # cap) there is nothing to re-label, and that is said rather than reported as a second gap.
        if (route["route"] == "split" and "actual_buyback_tokens" not in sourced
                and "actual_buyback_tokens" not in {m for n, m in have if n == name}):
            legs = config.stage_split_legs(name)
            burn_legs = [l for l in legs
                         if l.get("effect") == "supply_reduction" and l.get("cross_check_metric")]
            other = [l for l in legs if l.get("effect") != "supply_reduction"]
            if burn_legs:
                leg = burn_legs[0]
                src = frame[(frame.project == name) & (frame.metric == leg["cross_check_metric"])]
                unmeasured = ", ".join(f"{l.get('share', 0):.1%} {l.get('effect', '')}" for l in other)
                if src.empty:
                    out.skipped(SOURCE_DERIVED, name,
                                f"actual_buyback_tokens: the {leg.get('share', 0):.0%} "
                                f"supply-reduction leg burns, so it equals "
                                f"{leg['cross_check_metric']} — which produced nothing this run, "
                                f"so there is nothing to re-label. Not a separate gap: see "
                                f"{leg['cross_check_metric']}. The other leg(s) ({unmeasured}) are "
                                f"distributed and have no stock or burn to read.", tier=2)
                else:
                    rows = src.copy()
                    rows["metric"] = "actual_buyback_tokens"
                    rows["source"] = rows["source"].astype(str).map(
                        lambda x: config.mark_source(config.mark_source(x, "as-buyback"), "PARTIAL"))
                    out.add(rows, SOURCE_DERIVED, name,
                            f"actual_buyback_tokens = {leg['cross_check_metric']} ({len(rows)} "
                            f"row(s)) — the {leg.get('share', 0):.0%} supply-reduction leg ONLY, "
                            f"marked PARTIAL: the other leg(s) ({unmeasured}) are distributed to "
                            f"stakers and are not measured here.", 2)
                    have |= {(name, "actual_buyback_tokens")}
        if ("actual_buyback_usd" in sourced
                or "actual_buyback_usd" in {m for n, m in have if n == name}
                or "actual_buyback_tokens" not in {m for n, m in have if n == name}):
            continue
        toks = out.frame()
        toks = toks[(toks.project == name) & (toks.metric == "actual_buyback_tokens")]
        if toks.empty:
            continue
        priced, unpriced = [], []
        for r in toks.itertuples(index=False):
            day = str(pd.Timestamp(r.date).date())
            px = price_on.get((name, day))
            if px is None:
                unpriced.append(day)
                continue
            priced.append((r.date, float(r.value) * float(px)))
        if unpriced:
            # NOT PRICED AT TODAY'S PRICE. A July burn valued in September is not what was spent,
            # and on a monthly series the error compounds across the whole window. Saying which
            # dates could not be priced is the honest answer.
            # Same one-sided report as gross_burn_tokens above, and the same fix: the priced
            # days are stored, so the line says so before it says what was refused.
            spanb = (f"{str(min(d for d, _ in priced))[:10]}.."
                     f"{str(max(d for d, _ in priced))[:10]}" if priced else "")
            out.skipped(SOURCE_DERIVED, name,
                        f"actual_buyback_usd: "
                        + (f"{len(priced)} of {len(toks)} buyback row(s) WERE valued and stored "
                           f"({spanb}); the other " if priced
                           else f"NONE of the {len(toks)} buyback row(s) could be valued — all ")
                        + f"{len(unpriced)} have no price_usd on their own date "
                        f"({', '.join(unpriced[:5])}"
                        f"{'...' if len(unpriced) > 5 else ''}). Valuing them at the latest price "
                        f"would report what they would cost today, not what was spent."
                        + (" The series is stored with those days absent, not blocked."
                           if priced else ""), tier=2)
        if priced:
            out.add(pd.concat([point(name, "actual_buyback_usd", v, f"{SOURCE_DERIVED}:tokens*price", 2, d)
                               for d, v in priced], ignore_index=True),
                    SOURCE_DERIVED, name,
                    f"actual_buyback_usd = actual_buyback_tokens x price_usd on each flow's own "
                    f"date ({len(priced)} row(s))", 2)


def _restated_stored_days(stored_long, name: str, metric: str, source_metric: str, spec: dict,
                          skip_dates: set) -> pd.DataFrame | None:
    """R42h (Jake 2026-12-07, GEODNET C1): the STORED source days whose restated copy is absent or differs.

    The restatement used to copy this run's frame only, so a source day stored by any other path (a run whose frame
    did not carry it, the catch-up's balance_flow replay, --seed geodnet) never reached the restated column: GEODNET's
    emissions_tokens ended 2026-12-02 with 12 days missing while pool_release_tokens held them. The same copy, over
    every stored day, with the same from_date and source_prefix. A stored target row from another source is a
    measurement: then nothing stored is restated (build_workbook._restatement_views' rule), only this run's frame."""
    if stored_long is None or getattr(stored_long, "empty", True):
        return None
    st = stored_long
    if "is_manual" in st.columns:
        st = st[~st["is_manual"].fillna(False).astype(bool)]
    st = st[st["project"] == name]
    if st.empty:
        return None
    restated = f"{SOURCE_DERIVED}:={source_metric}"
    held = st[st["metric"] == metric]
    if len(held) and (held["source"].astype(str) != restated).any():
        return None
    src = st[st["metric"] == source_metric]
    if src.empty:
        return None
    src = src.assign(date=pd.to_datetime(src["date"]).dt.normalize())
    since = spec.get("from_date")
    if since:
        src = src[src["date"] >= pd.Timestamp(since)]
    pref = spec.get("source_prefix")
    if pref:
        src = src[src["source"].astype(str).str.startswith(pref)]
    if skip_dates:
        src = src[~src["date"].isin(skip_dates)]
    if src.empty:
        return None
    have = {pd.Timestamp(d).normalize(): float(v) for d, v in zip(held["date"], held["value"])}

    def differs(d, v) -> bool:
        old = have.get(d)
        return old is None or abs(old - float(v)) > max(1e-9, abs(float(v)) * 1e-9)

    src = src[[differs(d, v) for d, v in zip(src["date"], src["value"])]]
    if src.empty:
        return None
    copy = src.reindex(columns=LONG_COLUMNS).copy()
    copy["metric"], copy["source"] = metric, restated
    return copy.reset_index(drop=True)


def _restate_metrics(out: FetchOutput, projects: list[dict], stored_long=None) -> None:
    """Write a column that IS another column, under the name its archetype asks for.

    ** AN EMPTY CELL SAYS "WE COULD NOT FIND THIS", AND TWICE THAT WAS WRONG. ** GEODNET's and
    Morpho's customer_revenue_usd both sat blank while the number they wanted was in fees_usd on
    the same row — GEODNET because DefiLlama computes its fees AS the burn / 0.8, which is the
    gross end-user spend, and Morpho because it is archetype 2, so fees_usd is fetched for it and
    has no column of its own.

    NOTHING IS COMPUTED HERE. The value is copied and the source says which column it came from,
    so a reader comparing the two is never surprised to find them identical. The caveats live on
    the label, which is what travels to the cell.
    """
    frame = out.frame()
    no_store = stored_long is None or getattr(stored_long, "empty", True)
    if frame.empty and no_store:
        return
    have = ({(r.project, r.metric) for r in frame[["project", "metric"]]
             .drop_duplicates().itertuples(index=False)} if not frame.empty else set())

    for p in projects:
        name = p["name"]
        for metric, spec in config.metric_restatements(name).items():
            source_metric = spec["equals"]
            if (name, metric) in have:
                out.skipped(SOURCE_DERIVED, name,
                            f"{metric}: NOT restated — the column already has a figure this run, "
                            f"and a restatement beside a measurement is a second measuring point.",
                            tier=2)
                continue
            rows = (frame[(frame.project == name) & (frame.metric == source_metric)]
                    if not frame.empty else frame)
            why_none = None
            if rows.empty:
                why_none = (f"{metric}: it IS {source_metric}, which produced nothing this run. "
                            f"Not a separate gap: see {source_metric}.")
            # from_date: the restatement holds only from when the two columns became one
            # (Pendle: holders revenue became buyback $ with the April 2026 overhaul).
            since = spec.get("from_date")
            if since and why_none is None:
                rows = rows[pd.to_datetime(rows["date"]) >= pd.Timestamp(since)]
                if rows.empty:
                    why_none = (f"{metric}: it IS {source_metric} only from {since}, and this "
                                f"run's {source_metric} has nothing on or after that.")
            # source_prefix: only rows from this measuring point are the quantity restated
            # (GEODNET, 2026-09-30: the MEASURED mining-wallet release is emissions; the
            # derived d(circulating) - d(total) fallback also carries unlocks and is not).
            pref = spec.get("source_prefix")
            if pref and why_none is None:
                rows = rows[rows["source"].astype(str).str.startswith(pref)]
                if rows.empty:
                    why_none = (f"{metric}: it IS {source_metric} from {pref} only, and this run's "
                                f"{source_metric} has nothing from there.")
            # R42h: EVERY STORED DAY, not only this run's (the days this run copies are not copied twice)
            run_days = (set(pd.to_datetime(rows["date"]).dt.normalize()) if why_none is None else set())
            stored = _restated_stored_days(stored_long, name, metric, source_metric, spec, run_days)
            if why_none is not None and stored is None:
                out.skipped(SOURCE_DERIVED, name, why_none + (
                    "" if no_store else f" Every stored {source_metric} day"
                    + (f" from {pref}" if pref else "") + " is already restated."), tier=2)
                continue
            parts = []
            if why_none is None:
                copy = rows.copy()
                copy["metric"] = metric
                copy["source"] = f"{SOURCE_DERIVED}:={source_metric}"
                parts.append(copy)
            if stored is not None:
                parts.append(stored)
            copy = pd.concat(parts, ignore_index=True)
            n_st = len(stored) if stored is not None else 0
            span = (f"; {n_st} of them stored {source_metric} day(s) not yet restated "
                    f"({pd.to_datetime(stored['date']).min().date()}..{pd.to_datetime(stored['date']).max().date()})"
                    + (", none from this run" if why_none is not None else "") if n_st else "")
            out.add(copy, SOURCE_DERIVED, name,
                    f"{metric} = {source_metric} ({len(copy)} row(s){span}), restated not recomputed: "
                    f"{spec['why']}", 2)
            have |= {(name, metric)}


def _derive_observed_minting(out: FetchOutput, projects: list[dict],
                             prior_values: dict, prior_dates: dict) -> None:
    """Emissions measured as the change in a gross supply figure, for a project with no model.

    ** THE MODEL NEEDED A LAUNCH DATE AND THE PROJECT DOES NOT HAVE ONE. ** World Mobile's
    whitepaper gives a rate law that integrates cleanly and reproduces its own 29% target, and it
    still cannot be anchored: the Cardano-era mainnet was planned twice and the Chain's mainnet
    is still phasing through 2026, so there is no single t0. A measurement needs none — the
    contracts' own totalSupply moved or it did not.

    IT USES THE SAME DIFFERENCING AS EVERY OTHER FLOW, deliberately: two dated readings or
    nothing, never a 0 from one observation. See derive_flow_from_cumulative.
    """
    frame = out.frame()
    if frame.empty:
        return
    have = {(r.project, r.metric) for r in frame[["project", "metric"]]
            .drop_duplicates().itertuples(index=False)}

    for p in projects:
        name = p["name"]
        spec = p.get("observed_minting") or {}
        if not spec:
            continue
        metric, supply_metric = spec["metric"], spec["supply_metric"]
        if (name, metric) in have:
            out.skipped(SOURCE_DERIVED, name,
                        f"{metric}: NOT derived from the supply delta — the column already has a "
                        f"figure this run, and a derivation beside a measurement is a second "
                        f"measuring point.", tier=2)
            continue
        rows = frame[(frame.project == name) & (frame.metric == supply_metric)].sort_values("date")
        if rows.empty:
            out.skipped(SOURCE_DERIVED, name,
                        f"{metric}: it is the change in {supply_metric}, which produced nothing "
                        f"this run. Not a separate gap: see {supply_metric}.", tier=2)
            continue
        latest = rows.iloc[-1]
        src = f"{SOURCE_DERIVED}:d_{supply_metric}"
        if spec.get("partial_reason"):
            src = config.mark_source(src, "PARTIAL")
        flow = derive_flow_from_cumulative(
            float(latest.value), prior_values.get((name, supply_metric)), name, metric,
            config.mark_source(src, "delta"), 2, latest.date,
            prior_date=prior_dates.get((name, supply_metric)),
            stock_metric=supply_metric, out=out)
        if flow.empty:
            continue
        # store False (World Mobile, 2026-09-29): the delta is bridging and an exploit mint as
        # much as minting; it goes to the Review Queue only, never into emissions_tokens.
        if spec.get("store", True):
            out.add(flow, SOURCE_DERIVED, name,
                    f"{metric} = the change in {supply_metric} — MEASURED, not modelled: "
                    f"{spec['why']}", 2)
        if spec.get("role") == "cross_check":
            # STORED FOR COMPARISON ONLY (World Mobile, A8): config.ISSUANCE_PRIMARY replaces the
            # series at read time, so this delta is never the displayed issuance.
            out.review_item(name, metric, "observed_minting_cross_check", "stored_flagged",
                            value=float(flow["value"].iloc[0]), date=latest.date,
                            source=src, tier=2,
                            basis=(f"CROSS-CHECK ONLY — the displayed {metric} is "
                                   f"ISSUANCE_PRIMARY's model. {spec['partial_reason']}"))
        elif spec.get("partial_reason"):
            out.review_item(name, metric, "supply_partial", "stored_flagged",
                            value=float(flow["value"].iloc[0]), date=latest.date,
                            source=src, tier=2,
                            basis=(f"{spec['partial_reason']} Unlike the model this replaced, "
                                   f"the direction of THIS error is known: it can only be too "
                                   f"small."))


def _derive_curve_issuance(out: FetchOutput, projects: list[dict]) -> None:
    """Issuance from a declared rate law, evaluated at the t the observed supply implies.

    ** THE MODEL IS INVERTIBLE, WHICH IS WHY THIS NEEDS NO LAUNCH DATE. ** World Mobile's
    whitepaper gives rate(t) = k/(t+1). Integrated, that is S(t) = S0 (t+1)^k, and the year-20
    target pins S0 = cap / (horizon+1)^k. An observed supply therefore gives its own t:

        (t+1) = (S / S0) ^ (1/k)        annual issuance = k * S / (t+1)

    The missing emission START DATE blocked this for weeks. It is no longer an input — it is an
    OUTPUT, reported as the launch date the observed supply implies, for Jake to confirm against
    the actual one. A testable output is a better position than a missing input.

    A DERIVED MODEL, LABELLED AS ONE. Nothing here is measured. The source string says
    schedule:curve so the figure can never be read as an observation of tokens minted, and it
    carries PARTIAL wherever the supply it is evaluated on is partial.
    """
    frame = out.frame()
    if frame.empty:
        return
    have = {(r.project, r.metric) for r in frame[["project", "metric"]]
            .drop_duplicates().itertuples(index=False)}

    for p in projects:
        name = p["name"]
        curve = config.issuance_curve(name)
        if not curve:
            continue
        metric = curve["metric"]
        if (name, metric) in have:
            out.skipped(SOURCE_DERIVED, name,
                        f"{metric}: NOT derived from the curve — the metric already has a figure "
                        f"this run, and a model beside a measurement is a second measuring point.",
                        tier=2)
            continue

        supply_metric = curve["supply_metric"]
        rows = frame[(frame.project == name) & (frame.metric == supply_metric)].sort_values("date")
        if rows.empty:
            out.skipped(SOURCE_DERIVED, name,
                        f"{metric}: the curve is evaluated at whatever t the observed "
                        f"{supply_metric} implies, and {supply_metric} produced nothing this run. "
                        f"Not a separate gap: see {supply_metric}.", tier=2)
            continue

        k = float(curve["k"])
        s0 = config.issuance_curve_s0(curve)
        latest = rows.iloc[-1]
        supply = float(latest.value)
        if supply <= s0:
            # BELOW THE CURVE'S OWN ORIGIN there is no t to solve for: the model says the supply
            # cannot have been smaller than S0 since emission began. Refused rather than clamped
            # — a clamp would report year zero's rate for ever and look like a reading.
            out.gap(name, metric,
                    reason=(f"the curve cannot be evaluated: {supply_metric} is {supply:,.0f}, at "
                            f"or below the model's own origin S0 = {s0:,.0f} (= cap / "
                            f"(horizon+1)^k). Solving for t would need the logarithm of a number "
                            f"at or below one."),
                    tiers_attempted="1, 2",
                    suggestion=(f"Check {supply_metric} first — for this project it is PARTIAL "
                                f"({curve.get('partial_reason')}), so a missing deployment moves "
                                f"it. Do NOT lower S0 to fit: it is fixed by the cap and the "
                                f"horizon, both quoted from {curve['source_url']}."))
            continue

        t_plus_1 = (supply / s0) ** (1.0 / k)
        annual = k * supply / t_plus_1
        daily = annual / 365.25
        src = f"schedule:curve"
        if curve.get("partial_reason"):
            src = config.mark_source(src, "PARTIAL")
        when = latest.date

        # ===== A CROSS-CHECK DOES NOT WRITE THE COLUMN. Added 2026-09-23. =====
        # ** THE MODEL'S ONE INDEPENDENT TEST TURNED OUT TO HAVE NOTHING TO TEST AGAINST. ** The
        # curve implied World Mobile's emission began around 2022-04, and the project has no
        # single launch date for that to match: Cardano-era mainnet was PLANNED for Q3 2022 and
        # re-planned for Q1 2023, the Chain's public testnet was 2025-03, a permissioned
        # Developer Mainnet 2025-06, and public mainnet is still phasing through 2026.
        #
        # So the column comes from OBSERVED MINTING instead — a measurement, needing no t0 — and
        # the curve still runs every time and reports its implied t, because the two disagreeing
        # is worth seeing. What it no longer does is write the figure.
        if curve.get("role") == "cross_check":
            out.review_item(
                name, metric, "curve_cross_check", "stored_flagged",
                value=daily, prior_value=None, date=when, source=src, tier=1,
                basis=(f"THE CURVE IS A CROSS-CHECK HERE AND WRITES NOTHING. "
                       f"{supply_metric}={supply:,.0f} puts the whitepaper's model at "
                       f"t={t_plus_1 - 1:.2f}y, a rate of {100 * k / t_plus_1:.4f}%/yr, "
                       f"{annual:,.0f} tokens/yr ({daily:,.2f}/day). Compare that against the "
                       f"MEASURED issuance. {curve.get('why_demoted', '')}"))
            out.skipped(SOURCE_DERIVED, name,
                        f"{metric}: the curve is a CROSS-CHECK, not the route — see "
                        f"issuance_curve.role. The column comes from "
                        f"{curve.get('issuance_route_instead', 'observed minting')}.", tier=1)
            continue

        out.add(point(name, metric, daily, src, 1, when), SOURCE_DERIVED, name,
                f"{metric}={daily:,.2f}/day — the whitepaper's rate law k/(t+1) integrated to "
                f"S(t)=S0(t+1)^k, evaluated at the t that {supply_metric}={supply:,.0f} implies: "
                f"t={t_plus_1 - 1:.2f}y, rate={100 * k / t_plus_1:.4f}%/yr, "
                f"{annual:,.0f} tokens/yr. A DERIVED MODEL, not an observation.", 1)

        if curve.get("partial_reason"):
            out.review_item(name, metric, "supply_partial", "stored_flagged", value=daily,
                            date=when, source=src, tier=1,
                            basis=(f"the model is evaluated on {supply_metric}, which is PARTIAL: "
                                   f"{curve['partial_reason']} An understated supply understates "
                                   f"t, which RAISES the rate k/(t+1) and LOWERS the base it "
                                   f"applies to — the two pull opposite ways, so the net error "
                                   f"has no known sign and cannot be corrected for by direction."))

        if curve.get("report_implied_launch"):
            launch = pd.Timestamp(str(when)[:10]) - pd.Timedelta(days=(t_plus_1 - 1) * 365.25)
            out.gap(name, f"[confirm] {metric} — the launch date the curve implies",
                    reason=(f"{supply_metric}={supply:,.0f} puts the model at t={t_plus_1 - 1:.2f} "
                            f"years since emission began, which implies emission started on "
                            f"{launch.date()}. That is an OUTPUT of the curve, not an input to it "
                            f"— the figure above does not depend on it — but it is the one "
                            f"independent test of the parameterisation available, and it is "
                            f"consistent with the TGE of July-August 2021 having preceded "
                            f"emission rather than coincided with it."),
                    tiers_attempted="1",
                    suggestion=("Jake supplies the actual emission start date. If it matches "
                                "within a few months the curve is corroborated; if it is out by "
                                "more than a year, k or the horizon is wrong and the whole route "
                                "comes down — do NOT adjust S0 to close a gap."))


def _derive_chain_burn(out: FetchOutput, projects: list[dict], stored_long=None) -> None:
    """gross_burn_tokens for a chain whose DefiLlama Revenue IS its burned fees.

    ** THE FIGURE WAS ALREADY IN THE STORE UNDER ANOTHER NAME. ** Ethereum and Near both gapped
    gross_burn_tokens asking for a source, while revenue_usd sat on the row above carrying exactly
    that quantity. For a CHAIN, DefiLlama's "Revenue" is not a share of fees taken by a protocol —
    it is the part of the fees that no one receives, because it was destroyed.

    CONFIRMED FROM THE ADAPTER, NOT FROM THE RATIO. Ethereum's adapter adds base fees and blob
    fees to dailyRevenue and says "Amount of ETH burned"; NEAR's adds fees * 0.7 and says "70% of
    every gas fee is permanently burned". Both were read from DefiLlama's own repository on
    2026-09-22 and the URLs are on the config entries. Reading NEAR's 0.700 ratio and concluding
    the same thing would have been reading our own arithmetic back — see chain_burn_from_revenue.

    PRICED ON THE FLOW'S OWN DATE. A July burn valued at September's price is not what was
    destroyed, and across a 30-day window the error compounds the whole way.

    A SOURCED SERIES WINS AND THIS IS SKIPPED — never ranked against one. Two figures for one
    burn is a measuring-point change, which blanks the column; that is what the GEODNET
    actual_buyback_usd rows had to be deleted for.
    """
    frame = out.frame()
    if frame.empty:
        return
    have = {(r.project, r.metric) for r in frame[["project", "metric"]]
            .drop_duplicates().itertuples(index=False)}
    price_on = _stored_prices(stored_long, frame)

    for p in projects:
        name = p["name"]
        decl = config.chain_burn_from_revenue(name)
        if not decl:
            continue
        if decl.get("protocol_burn"):
            # THE PROTOCOL'S RULE, NOT DEFILLAMA'S REVENUE (NEAR, Jake 2026-10-06): fees x the burned share in force
            # each day, over the whole stored span, in fetch/history_derive — one writer, one label.
            out.skipped(SOURCE_DERIVED, name,
                        "gross_burn_tokens: derived by the protocol rule (fees x burned share in force) in the "
                        "history step; DefiLlama's revenue is a cross-check only, never converted.", tier=2)
            continue
        # R40 (Solana, Jake 2026-12-02): THE EARLIER LEG OF A DECLARED HANDOVER IS NOT "A FIGURE THIS RUN" AFTER ITS DAY.
        # Where this derivation is the LATER leg and the declaration names the day (series_handover handover_on), rows of
        # the earlier leg dated before that day (Artemis's Burns Native CSV, to 2025-11-26) do not stand it down: it
        # converts from the day on, never on a day the earlier leg holds. Every other project: unchanged.
        from .history_derive import later_leg_cut, BURN_SOURCE as _BURN_PT       # noqa: PLC0415
        from .base import _measuring_point                                       # noqa: PLC0415
        later = later_leg_cut(name, "gross_burn_tokens", _BURN_PT)
        early_days: set = set()
        if later and (name, "gross_burn_tokens") in have:
            g = frame[(frame.project == name) & (frame.metric == "gross_burn_tokens")]
            gd = pd.to_datetime(g["date"]).dt.normalize()
            early = (g["source"].astype(str).map(_measuring_point).isin(later[1]) & (gd < later[0])).to_numpy()
            if early.all():
                early_days = set(gd)
            else:
                later = None                     # a row on or after the day: the measured figure stands, as before
        if (name, "gross_burn_tokens") in have and not early_days:
            # THE CROSS-CHECK (Ethereum, A9): the derivation stands down, and says what it would
            # have read for the latest priced revenue day beside the measured flow.
            xc = ""
            meas = frame[(frame.project == name) & (frame.metric == "gross_burn_tokens")]
            rev = frame[(frame.project == name) & (frame.metric == "revenue_usd")].sort_values("date")
            for r in rev.iloc[::-1].itertuples(index=False):
                px = price_on.get((name, str(r.date)[:10]))
                if px and px > 0:
                    xc = (f" Cross-check: DefiLlama revenue/price for {str(r.date)[:10]} reads "
                          f"{float(r.value) / px:,.2f}/day; the measured flow this run is "
                          f"{float(meas['value'].iloc[-1]):,.2f} ({meas['source'].iloc[-1]}).")
                    break
            out.skipped(SOURCE_DERIVED, name,
                        "gross_burn_tokens: NOT derived from revenue — the metric already has a "
                        "figure this run. A derivation beside a measurement is a second measuring "
                        "point, and the two alternating blank the column." + xc, tier=2)
            continue

        rev = frame[(frame.project == name) & (frame.metric == "revenue_usd")]
        if rev.empty:
            out.skipped(SOURCE_DERIVED, name,
                        "gross_burn_tokens: revenue_usd produced nothing this run, so there is "
                        "nothing to convert. Not a separate gap: see revenue_usd.", tier=2)
            continue
        fees_on = {str(r.date)[:10]: float(r.value)
                   for r in frame[(frame.project == name)
                                  & (frame.metric == "fees_usd")].itertuples(index=False)}

        share = decl.get("share_of_fees")
        tol = float(decl.get("share_tolerance") or 0.001)
        rows, unpriced, off_ratio = [], [], []
        before_cut = 0
        for r in rev.sort_values("date").itertuples(index=False):
            day = str(r.date)[:10]
            if later and (pd.Timestamp(day) < later[0] or pd.Timestamp(day) in early_days):
                before_cut += 1                  # the earlier leg's span (R40): never both on one day
                continue
            # ===== THE RATIO GATE IS A TRIPWIRE ON THE METHODOLOGY, NOT A CHECK ON THE FIGURE. =====
            # NEAR's revenue IS fees * 0.7, so this can only fail if DefiLlama CHANGES that split
            # — at which point revenue stops being the burn and the derivation must stop with it.
            # It proves nothing about today's number and is not counted as corroborating anything.
            if share is not None:
                fee = fees_on.get(day)
                if fee is None or fee <= 0:
                    off_ratio.append(f"{day} (no fees_usd to check against)")
                    continue
                got = float(r.value) / fee
                if abs(got - share) > tol:
                    off_ratio.append(f"{day} ({got:.4f})")
                    continue
            px = price_on.get((name, day))
            if px is None or px <= 0:
                unpriced.append(day)
                continue
            rows.append((r.date, float(r.value) / px))

        if off_ratio:
            out.review_item(
                name, "gross_burn_tokens", "burn_share_changed", "rejected",
                value=len(off_ratio), prior_value=share, date=off_ratio[-1].split(" ")[0],
                source=decl["source_url"], tier=2,
                basis=(f"{len(off_ratio)} day(s) where revenue_usd / fees_usd is not "
                       f"{share} within {tol}: {', '.join(off_ratio[:5])}"
                       f"{'...' if len(off_ratio) > 5 else ''}. That ratio is DefiLlama's own "
                       f"constant — the adapter computes revenue as fees x {share} — so a day "
                       f"that misses it means the methodology moved, and revenue is no longer the "
                       f"burn. Those days are NOT converted. Re-read {decl['source_url']} "
                       f"(last read {decl['source_date']}) before changing anything here."))
        if unpriced:
            # ===== SAY WHAT WAS CONVERTED, NOT ONLY WHAT WAS REFUSED. *****
            # ** ONE MISSING PRICE DAY READ AS A DEAD SERIES. ** This line used to name only the
            # unpriced dates, so "1 revenue row(s) have no price_usd ... were NOT converted" was
            # read off the run as the whole derivation failing — when 29 of 30 days had in fact
            # been converted and stored. The refusal was right and the report was one-sided: a
            # message that names a denominator and a rejection, and never a survivor, leaves the
            # reader to assume the worst, and they did.
            #
            # The counts are already known here: rows are the days that converted, unpriced the
            # days that did not, and they partition whatever survived the ratio gate. So the
            # sentence carries both, and the span, and it leads with the series rather than the
            # hole.
            span = (f"{str(min(d for d, _ in rows))[:10]}..{str(max(d for d, _ in rows))[:10]}"
                    if rows else "")
            out.skipped(SOURCE_DERIVED, name,
                        f"gross_burn_tokens: "
                        + (f"{len(rows)} of {len(rows) + len(unpriced)} revenue row(s) WERE "
                           f"converted and stored ({span}); the other " if rows
                           else f"NONE of the {len(unpriced)} revenue row(s) could be converted — "
                                f"all ")
                        + f"{len(unpriced)} have no price_usd on their own date "
                        f"({', '.join(unpriced[:5])}"
                        f"{'...' if len(unpriced) > 5 else ''}) and were NOT converted at the "
                        f"latest price — that would report what the burn would cost today, not "
                        f"what was destroyed."
                        + (f" The series is stored with those days absent, not blocked."
                           if rows else ""), tier=2)
        if not rows:
            continue

        out.add(pd.concat([point(name, "gross_burn_tokens", v,
                                 f"{SOURCE_DERIVED}:defillama_burned_fee_revenue/price", 2, d)
                           for d, v in rows], ignore_index=True),
                SOURCE_DERIVED, name,
                f"gross_burn_tokens = revenue_usd / price_usd on each day's own price "
                f"({len(rows)} row(s)) — derived from DefiLlama burned-fee revenue "
                f"({decl['components']})"
                + (f"; the declared handover's later leg, from {later[0].date()} only ({before_cut} revenue day(s) "
                   f"before it or on an earlier-leg day not converted; this run's {len(early_days)} earlier-leg "
                   f"row(s) end {max(early_days).date()})" if later and early_days else
                   f"; the declared handover's later leg, from {later[0].date()} only" if later else ""), 2)

        # ** THE SANITY BAND, WHICH ETHEREUM DOES NOT MEET. ** Raised, not resolved: the adapter
        # is unambiguous about what the number is, so the derivation runs; the disagreement with
        # the researched level is a question for a human, and silently preferring either figure
        # is how a wrong one gets believed.
        band = decl.get("expect_daily_tokens")
        if band and rows:
            daily = sorted(v for _, v in rows)
            median = daily[len(daily) // 2]
            lo, hi = band
            if not (lo <= median <= hi):
                out.review_item(
                    name, "gross_burn_tokens", "outside_expected_band", "stored_flagged",
                    value=median, prior_value=(lo + hi) / 2.0, date=str(rows[-1][0])[:10],
                    source=f"{SOURCE_DERIVED}:defillama_burned_fee_revenue/price", tier=2,
                    basis=(f"the median derived daily burn over {len(rows)} day(s) is "
                           f"{median:,.2f} tokens, against an expected {lo:,.0f}-{hi:,.0f}/day. "
                           f"STORED ANYWAY: the adapter says plainly that Revenue is the burned "
                           f"amount, so the figure is what DefiLlama reports and the question is "
                           f"which input is wrong, not which to believe. "
                           f"Expectation's provenance: {decl.get('expect_source')}. Check the "
                           f"stored revenue_usd and price_usd for the same days before changing "
                           f"the band — widening it to fit is how this stops being a check."))


def _burns_since_last_move(stored_long, name: str, smetric: str, prior: float, prior_date) -> tuple[float, str | None]:
    """(stored burn dated after the supply last moved, up to prior_date; the date it moved).

    The prior reading equals every reading back to the day the supply last changed, U. A delta
    against it spans U -> today, so its issuance is d(supply) + the burn of (U, today]: the burn
    rows dated (U, prior_date] from the store, plus today's from the run."""
    s = stored_long[(stored_long["project"] == name) & (stored_long["metric"] == smetric)]
    s = s.sort_values("date")
    flat = s[(s["value"] - prior).abs() <= config.FLAT_TOLERANCE_TOKENS]
    if flat.empty:
        return 0.0, None
    moved = s[(s["value"] - prior).abs() > config.FLAT_TOLERANCE_TOKENS]
    later = flat if moved.empty else flat[flat["date"] > moved["date"].max()]
    if later.empty:
        return 0.0, None
    u = pd.Timestamp(later["date"].min())
    pd_ = pd.Timestamp(str(prior_date)[:10]) if prior_date else u
    b = stored_long[(stored_long["project"] == name) & (stored_long["metric"] == "gross_burn_tokens")]
    b = b[(pd.to_datetime(b["date"]) > u) & (pd.to_datetime(b["date"]) <= pd_)]
    return float(b["value"].sum()), str(u.date())


def _derive_issuance(out: FetchOutput, projects: list[dict], prior_values: dict, prior_dates: dict,
                     stored_long=None) -> None:
    """Derive gross_issuance_tokens from the supply change, keyed on the burn mechanism.

    Issuance is DERIVED, not fetched, wherever the store already holds what it needs. Every
    project has total_supply from tier 1, so this costs no call and no paid query — where a burn
    figure is also needed, it is the one already computed this run.

    Three things it refuses to do, each of which would produce a plausible wrong number:
      * derive from a single observation. A supply delta needs two dated readings, exactly like
        a burn flow — see derive_flow_from_cumulative. One reading gives 0, which reads as "no
        issuance" on a chain that mints every block.
      * derive under an unestablished mechanism. Sky swaps on an AMM and sends proceeds to a
        configurable receiver: until the receiver's behaviour is known, its supply effect is
        unknown, so no formula applies and none is guessed.
      * overwrite a measured figure. A real source beats a derivation, always.
    """
    frame = out.frame()
    have = set()
    if not frame.empty:
        have = {(r.project, r.metric) for r in frame[["project", "metric"]].itertuples(index=False)}

    supply = {}
    burn = {}
    gross = {}
    alt_supply = {}
    if not frame.empty:
        alt = {p.get("issuance_supply_metric") for p in projects} - {None}
        for row in frame[frame["metric"].isin(alt)].itertuples(index=False):
            alt_supply[(row.project, row.metric)] = (row.value, row.date)
        wanted = ("total_supply", "gross_burn_tokens", "total_supply_gross")
        for row in frame[frame["metric"].isin(wanted)].itertuples(index=False):
            bucket = {"total_supply": supply, "gross_burn_tokens": burn,
                      "total_supply_gross": gross}[row.metric]
            bucket[row.project] = (row.value, row.date)

    for p in projects:
        name = p["name"]
        if (name, "gross_issuance_tokens") in have:
            continue                       # a measured figure is already here; never overwrite it
        if "gross_issuance_tokens" not in config.metrics_for_project(p):
            continue

        # SUPPRESSED BY CONFIG, because the supply delta is the WRONG SHAPE for this project's
        # issuance — not merely imprecise. GEODNET emits per-miner on a halving schedule, so no
        # sampling interval recovers it from a supply difference. Left alone the derivation returns
        # a plausible zero, and a false zero is worse than a gap: it renders as measured, feeds the
        # burn/issuance ratio as a denominator, and carries a confidence band it has not earned.
        supp = p.get("issuance_derivation") or {}
        if supp.get("suppressed"):
            # ANSWERED where config records the decision (GEODNET, 2026-09-28): the row is kept,
            # at P5, as the record of why this column will never fill.
            done = supp.get("answered")
            out.gap(name, "gross_issuance_tokens",
                    reason=((f"ANSWERED, NOT OPEN — {done} " if done else "")
                            + "the supply-delta derivation is SUPPRESSED for this project: "
                            + supp.get("why", "no reason recorded in config.")),
                    tiers_attempted="1, 2",
                    suggestion=supp.get("resolves_when", "see this project's config entry."))
            continue

        # THE PROVIDER IS SERVING THE CAP. Refused before the mechanism is even looked at, and
        # with its own reason rather than the generic one — "the burn mechanism's supply effect
        # is not established" would send the reader to settle a question that is already settled
        # and is not the problem. The problem is that the input does not move.
        cap = config.supply_denominator_unusable(name)
        if cap:
            out.gap(name, "gross_issuance_tokens",
                    reason=f"cannot be derived: {cap}",
                    tiers_attempted="1, 2",
                    suggestion=("Sum this project's token deployments into total_supply_gross — a "
                                "contract's own totalSupply() is the minted amount and moves as it "
                                "mints. Until then neither figure exists, which is correct: a "
                                "derived 0 would render as measured and feed every downstream "
                                "ratio as though nothing were being issued."))
            continue

        # ===== A DECLARED FIRST-PARTY GROSS SUPPLY: ISSUANCE IS ITS CHANGE, NOTHING ELSE. =====
        # Hyperliquid, 2026-09-24: its own tokenDetails.totalSupply is stored as
        # total_supply_gross and the provider's convention is abandoned rather than guessed, so
        # the convention-keyed rules below do not apply. Same two-reading and same-day guards.
        decl = p.get("issuance_from_gross_supply")
        if decl:
            g_now = gross.get(name)
            if g_now is None:
                continue                   # total_supply_gross's own gap covers it
            g_prior = prior_values.get((name, "total_supply_gross"))
            g_prior_date = prior_dates.get((name, "total_supply_gross"))
            if g_prior is None or (g_prior_date and str(g_prior_date)[:10] >= str(g_now[1])[:10]):
                out.gap(name, "gross_issuance_tokens",
                        reason=("cannot be derived yet: it is the CHANGE in total_supply_gross and "
                                "the store holds no earlier-dated reading of it"),
                        tiers_attempted="1",
                        suggestion="It resolves itself on the next run on a later day.")
                continue
            g_delta = g_now[0] - g_prior
            if g_delta < 0:
                out.review_item(name, "gross_issuance_tokens", "negative_derived_issuance", "rejected",
                                value=float(g_delta), prior_value=float(g_prior), date=g_now[1],
                                source="derived:d_supply_gross", tier=2)
                out.gap(name, "gross_issuance_tokens",
                        reason=f"d(total_supply_gross) = {g_delta:,.4f}: {decl['negative_means']}",
                        tiers_attempted="1",
                        suggestion="Nothing to fix; the next period with no burn derives normally.")
                continue
            out.add(point(name, "gross_issuance_tokens", float(g_delta), "derived:d_supply_gross",
                          2, g_now[1]), SOURCE_DERIVED, name,
                    f"gross_issuance_tokens={g_delta:,.4f} from d(total_supply_gross) "
                    f"(declared first-party gross supply)", 2)
            continue

        mech = config.burn_mechanism(p)
        rule = config.issuance_supply_rule(p, mech.get("model"))
        # A TRANSFER BURN WITH AN UNDECLARED SUPPLY CONVENTION REFUSES, and says which test to
        # run. The two candidate formulas differ by the entire burn, so there is no safe default
        # — picking one is picking a number that is either right or wrong by 100% of the burn.
        if (rule is None and mech.get("model") == "transfer_to_dead_address"
                and mech.get("status") != "refuted"):
            out.gap(name, "gross_issuance_tokens",
                    reason=("cannot be derived: this project burns by TRANSFER to a dead address, and "
                            "whether the stored total_supply is NET of that burn is not established. "
                            "CoinGecko's total_supply is contract totalSupply minus the dead-address "
                            "balance for every project tested so far (GEODNET exactly, Uniswap within "
                            "read timing), and the two readings imply formulas that differ by the "
                            "ENTIRE burn: d(supply) under a gross figure, d(supply)+burn under a net "
                            "one. Deriving without knowing which would produce a figure wrong by 100% "
                            "of the burn, in the direction that looks like negative issuance."),
                    tiers_attempted="1, 2",
                    suggestion=("Run the test recorded in this project's total_supply_convention_untested "
                                "block: contract totalSupply minus the provider's total_supply, compared "
                                "against burn_address_balance. Equal means net_of_burn; a zero difference "
                                "means gross. Then set total_supply_convention in config.py and the "
                                "derivation follows automatically."))
            continue
        if rule is None or mech.get("status") == "refuted":
            out.gap(name, "gross_issuance_tokens",
                    reason=f"cannot be derived: the burn mechanism is {mech.get('model')!r} "
                           f"(status {mech.get('status')!r}), and how that mechanism affects total supply "
                           f"is not established. A protocol burn reduces totalSupply and a transfer burn "
                           f"does not, so the two need different arithmetic — and a mechanism that is "
                           f"neither has no formula at all until its supply effect is known.",
                    tiers_attempted="1, 2",
                    suggestion="Settle the mechanism (see this project's OPEN_QUESTIONS), then declare "
                               "burn_mechanism.model in config.py. The derivation follows automatically.")
            continue

        # A PROTOCOL-NATIVE SUPPLY READ WINS WHERE DECLARED (NEAR, 2026-09-28): the block
        # header's total_supply moves with every mint and burn; CoinGecko's NEAR total rose ~0.8M
        # over a window with ~8M of expected issuance, which tripped the 10x guard.
        smetric = p.get("issuance_supply_metric") or "total_supply"
        now = supply.get(name) if smetric == "total_supply" else alt_supply.get((name, smetric))
        # PR1.U5: where total_supply is our own READ-TIME net view (config.TOTAL_SUPPLY_NET — Uniswap) no fetch writes a
        # total_supply row, so the gross route (d(total_supply_gross), the contract's own totalSupply) runs on its own:
        # the same figure as below, without CoinGecko's total (whose net+burn cross-check is retired for Uniswap)
        if now is None and name in config.TOTAL_SUPPLY_NET and rule == "add_burn" and gross.get(name) is not None:
            g_now = gross[name]
            g_prior = prior_values.get((name, "total_supply_gross"))
            g_prior_date = prior_dates.get((name, "total_supply_gross"))
            if g_prior is None or (g_prior_date and str(g_prior_date)[:10] >= str(g_now[1])[:10]):
                out.gap(name, "gross_issuance_tokens",
                        reason="cannot be derived yet: it is the CHANGE in total_supply_gross and the store holds no "
                               "earlier-dated reading of it",
                        tiers_attempted="1, 2", suggestion="It resolves itself on the next run on a later day.")
                continue
            g_delta = g_now[0] - g_prior
            if g_delta < 0:
                out.review_item(name, "gross_issuance_tokens", "negative_derived_issuance", "rejected",
                                value=float(g_delta), prior_value=float(g_prior), date=g_now[1],
                                source="derived:d_supply_gross", tier=2)
                out.gap(name, "gross_issuance_tokens",
                        reason=(f"the gross-supply delta came out NEGATIVE ({g_delta:,.4f}) and was rejected. A "
                                f"contract's totalSupply cannot fall on a transfer burn, so this is a read fault."),
                        tiers_attempted="1, 2", suggestion="Check the two total_supply_gross readings in the store.")
                continue
            out.add(point(name, "gross_issuance_tokens", float(g_delta), "derived:d_supply_gross", 2, g_now[1]),
                    SOURCE_DERIVED, name, f"gross_issuance_tokens={g_delta:,.4f} from d(total_supply_gross) (total "
                                          f"supply is the net read-time view, PR1.U5)", 2)
            continue
        if now is None:
            continue                       # no supply read this run; the metric's own gap covers it
        value, when = now
        prior = prior_values.get((name, smetric))
        prior_date = prior_dates.get((name, smetric))
        if prior is None or (prior_date and str(prior_date)[:10] >= str(when)[:10]):
            out.gap(name, "gross_issuance_tokens",
                    reason=("cannot be derived yet: it is the CHANGE in total supply, and the store holds "
                            "only one observation of total supply" + (f" (dated {str(prior_date)[:10]})"
                                                                      if prior_date else "") +
                            ". A delta needs two dated readings. Deliberately not reported as 0, which on "
                            "a chain that mints every block would be a plausible and entirely wrong number."),
                    tiers_attempted="1, 2",
                    suggestion="It resolves itself on the next run on a later day. AND IT WILL NEVER "
                               "BACKFILL: CoinGecko serves total_supply as a current value only, and "
                               "/coins/{id}/history was confirmed on a live call (2026-09-14) to return "
                               "current_price, market_cap and total_volume and NO supply at all. So the "
                               "series accumulates from first run and there is no route to history for "
                               "any project without a live issuance endpoint or a declared schedule. "
                               "Settled — see RUNBOOK, not a question to re-ask.")
            continue

        # ===== ONE SOURCE, ONE READ, NO DRIFT. Added 2026-09-22. =====
        # d(total_supply_gross) IS gross issuance for a transfer burn, directly: the contract's
        # totalSupply counts the tokens at the dead address, so a burn does not move it and only
        # minting does. No burn term, no second source.
        #
        # THE NET+BURN ROUTE IS EXPOSED TO READ-TIMING DRIFT between two providers sampled at
        # different moments, and it showed: Uniswap derived 219,999.99 of issuance on a run where
        # total_supply_gross was EXACTLY 1,000,000,000 both times. UNI minted nothing. The figure
        # was the gap between CoinGecko's net number and the chain's burn delta, not a mint.
        #
        # The net+burn figure is still computed, and disagreement between the two is raised to the
        # Review Queue rather than discarded — that is the cross-check, and it costs nothing
        # because both inputs are already in hand.
        gross_now, gross_prior = gross.get(name), prior_values.get((name, "total_supply_gross"))
        if gross_now is not None and gross_prior is not None and rule == "add_burn":
            gross_delta = gross_now[0] - gross_prior
            crosscheck = None
            got = burn.get(name)
            # C2: retired where the two providers' read timing is known to be all it measures.
            if got is not None and not p.get("issuance_net_burn_crosscheck_retired"):
                crosscheck = (value - prior) + got[0]
                # A real mint shows in both. A divergence is read timing between two providers,
                # and it is worth seeing rather than silently preferring one.
                if abs(crosscheck - gross_delta) > max(1.0, abs(gross_delta) * 0.01):
                    out.review_item(name, "gross_issuance_tokens", "issuance_route_divergence",
                                    "stored_flagged", value=float(gross_delta),
                                    prior_value=float(crosscheck), date=gross_now[1],
                                    source="derived:d_supply_gross vs derived:d_supply+burn", tier=2)
            if gross_delta < 0:
                out.review_item(name, "gross_issuance_tokens", "negative_derived_issuance",
                                "rejected", value=float(gross_delta), prior_value=float(gross_prior),
                                date=gross_now[1], source="derived:d_supply_gross", tier=2)
                out.gap(name, "gross_issuance_tokens",
                        reason=(f"the gross-supply delta came out NEGATIVE ({gross_delta:,.4f}) and was "
                                f"rejected. A contract's totalSupply cannot fall on a transfer burn, so "
                                f"this is a read fault, not a supply event."),
                        tiers_attempted="1, 2",
                        suggestion="Check the two total_supply_gross readings in the store.")
                continue
            out.add(point(name, "gross_issuance_tokens", float(gross_delta),
                          "derived:d_supply_gross", 2, gross_now[1]),
                    SOURCE_DERIVED, name,
                    f"gross_issuance_tokens={gross_delta:,.4f} from d(total_supply_gross)"
                    + (f"; net+burn route says {crosscheck:,.4f}" if crosscheck is not None else ""),
                    2)
            continue

        delta = value - prior
        # ===== A SUPPLY THAT MOVES EVERY DAY DID NOT MOVE: A STALE READING. 2026-09-30 (Jake). =====
        # CoinGecko's ETH total_supply read 122,090,190.712258 on 09-28 and 09-29 (it copies
        # Etherscan's figure periodically), so d(supply) = 0 and both stored issuance rows were the
        # burn alone. Refused; the gap says so. When the supply next moves, the delta spans every
        # day since it LAST moved, so the burns of those days are added back (below).
        stale = config.moves_daily(name, smetric)
        if stale and abs(delta) <= config.FLAT_TOLERANCE_TOKENS:
            out.review_item(name, "gross_issuance_tokens", "stale_supply", "rejected",
                            value=float(value), prior_value=float(prior), date=when,
                            source=f"derived:d_{smetric}", tier=2, prior_date=prior_date,
                            basis=f"{smetric} unchanged since {str(prior_date)[:10]}")
            out.gap(name, "gross_issuance_tokens",
                    reason=(f"NOT DERIVED — {smetric} reads {value:,.6f}, unchanged since "
                            f"{str(prior_date)[:10]}, on a supply that moves every day ({stale}). "
                            f"That is a stale reading, not a flat day: d(supply) + burn would "
                            f"report the burn alone as issuance."),
                    tiers_attempted="1, 2",
                    suggestion="Nothing to fix here; the next reading that has moved derives the "
                               "whole interval since the last move.")
            continue
        span_burn, span_from = 0.0, None
        if stale and stored_long is not None and not getattr(stored_long, "empty", True):
            span_burn, span_from = _burns_since_last_move(stored_long, name, smetric, prior, prior_date)
        if rule == "add_burn":
            got = burn.get(name)
            if got is None:
                # WHY the burn has to be added back differs by project, and saying the wrong one
                # sends the reader to check the wrong thing: a protocol burn destroys supply at
                # the contract, while a transfer burn leaves the contract alone and the PROVIDER
                # subtracts it. Both end at the same formula and at different explanations.
                why_net = ("the stored total_supply is NET OF BURN (see this project's "
                           "total_supply_convention) — the provider subtracts the dead-address "
                           "balance, so the burn has to be added back"
                           if p.get("total_supply_convention") == "net_of_burn" else
                           "this project's burn DESTROYS supply at the contract")
                out.gap(name, "gross_issuance_tokens",
                        reason=(f"cannot be derived: {why_net}, so issuance is the supply change PLUS "
                                f"the burn — and no burn figure was produced this run. Deriving from "
                                f"the supply delta alone would report issuance NET of burn while "
                                f"labelling it gross, understating it by exactly the burn."),
                        tiers_attempted="1, 2",
                        suggestion="Source gross_burn_tokens for this project first; issuance follows from "
                                   "it automatically. Until then neither figure exists, which is correct.")
                continue
            basis = ("provider supply is net of burn" if p.get("total_supply_convention") == "net_of_burn"
                     else "protocol burn reduces supply")
            issued, how = delta + got[0], f"d(total_supply)={delta:,.4f} + burn={got[0]:,.4f} ({basis})"
            if span_burn:
                issued += span_burn
                how += (f" + {span_burn:,.4f} burned on the days since {smetric} last moved "
                        f"({span_from}): the delta spans them")
        else:
            issued, how = delta, f"d(total_supply)={delta:,.4f} (supply figure is gross of burn)"

        if issued < 0:
            out.review_item(name, "gross_issuance_tokens", "negative_derived_issuance", "rejected",
                            value=issued, prior_value=prior, date=when,
                            source=f"derived:{mech.get('model')}", tier=2)
            out.gap(name, "gross_issuance_tokens",
                    reason=f"the derivation came out NEGATIVE ({issued:,.4f}) and was rejected. Issuance "
                           f"cannot be below zero, so one of its inputs is wrong: {how}. The likeliest "
                           f"causes are a supply figure that was restated between observations, or a burn "
                           f"that belongs to a different period than the supply delta.",
                    tiers_attempted="1, 2",
                    suggestion="Check total_supply's last two observations on the Data tab, and whether "
                               "the burn figure covers the same interval.")
            continue

        src = f"derived:{'d_supply+burn' if rule == 'add_burn' else 'd_supply'}"
        if smetric != "total_supply":
            # its own measuring point, so the guard can read this series apart from the old one
            src = f"derived:d_{smetric}{'+burn' if rule == 'add_burn' else ''}"
        if span_from:
            # THE DAYS THE ROW COVERS, ON THE ROW (Jake's run 2026-10-09 ~10:15): the delta spans every day since the
            # supply last moved, as the history leg already tags it — so a day filter downstream can tell a one-day row
            # from a catch-up (credibility._eth_net_formula reads it).
            span_days = (pd.Timestamp(str(when)[:10]) - pd.Timestamp(span_from)).days
            if span_days > 1:
                src += f"[span={span_days}d]"
        if mech.get("status") == "assumed":
            src += ":MECHANISM_ASSUMED"
            out.review_item(name, "gross_issuance_tokens", "derived_on_assumed_mechanism", "stored_flagged",
                            value=issued, prior_value=None, date=when, source=src, tier=2)
        out.add(point(name, "gross_issuance_tokens", issued, src, 2, when), "derive", name,
                f"gross_issuance_tokens={issued:,.4f} from {how}", 2)


def supply_cadence(sup: pd.Series, tol: float | None = None) -> dict:
    """How often a daily supply series ACTUALLY CHANGES (Jake, 2026-09-30).

    CoinGecko's ETH supply is a copy of Etherscan's figure taken periodically, so a daily series of
    it is runs of identical values and then a jump. Returns the days, the distinct values, the
    update days (a value different from the day before), and the gaps between updates."""
    tol = config.FLAT_TOLERANCE_TOKENS if tol is None else tol
    sup = sup.sort_index()
    ups = [d for d, prev, cur in zip(sup.index[1:], sup.values[:-1], sup.values[1:]) if abs(cur - prev) > tol]
    gaps = [(b - a).days for a, b in zip(ups, ups[1:])]
    return {"days": int(len(sup)), "distinct": int(pd.Series(sup.values).round(2).nunique()),
            "updates": ups, "median_gap": float(pd.Series(gaps).median()) if gaps else None,
            "max_gap": int(max(gaps)) if gaps else None}


def registry_reasons() -> dict:
    """(project, metric) -> the sources.yaml entry's state, as the gap detector reads it.

    A function so gap_count.py counts the report the run WRITES: it used to pass an empty dict,
    so a deliberately disabled entry counted there as "no sources.yaml entry" (P6) while the
    run filed it as by design.
    """
    reasons = {}
    for e in load_registry():
        ok, why = entry_ready(e)
        if not (e.get("project") and e.get("metric")):
            continue
        reasons[(e["project"], e["metric"])] = (
            {"ready": True, "url": e.get("url"), "anchor": e.get("anchor"), "method": e.get("method")}
            if ok else why)
    return reasons


def derive_written(out: FetchOutput, projects: list[dict], ctx: dict) -> None:
    """THE WRITE-TIME DERIVATIONS, in their one order, over `out`'s frame — fetch_all's own step, and the step the
    catch-up replays for each caught-up day (fetch.archive.derive_caught_up, P3-4 A4) with that day's stored rows as
    the frame and the store's values before that day as the priors. ctx: prior_values, prior_delta, prior_dates,
    stored_long."""
    _derive_chain_burn(out, projects, ctx.get("stored_long"))
    _derive_curve_issuance(out, projects)
    # PRIOR VALUE AND PRIOR DATE FROM THE SAME QUERY (2026-09-29): prior_values is the newest
    # row of ANY date, today's included, while prior_dates is the last EARLIER day — so a second
    # run the same day differenced against this morning's reading under yesterday's date, and the
    # upsert replaced the day's issuance with a few hours of it. Both now come from values_before.
    _derive_observed_minting(out, projects, ctx["prior_delta"], ctx["prior_dates"])
    # AFTER the derivations, so a restatement copies the settled series rather than one that is
    # about to be superseded, and BEFORE the checks, so the restated column is validated too.
    _restate_metrics(out, projects, ctx.get("stored_long"))
    _derive_issuance(out, projects, ctx["prior_delta"], ctx["prior_dates"], ctx.get("stored_long"))
    # AFTER issuance, so both lock figures are certainly in the frame by now.
    _derive_lock_ratio(out, projects, ctx["prior_values"], ctx.get("prior_delta") or {},
                       ctx.get("prior_dates") or {})
    _derive_lock_duration(out, projects)
    _derive_pool_release(out, projects, ctx.get("prior_delta") or {},
                         ctx.get("prior_dates") or {})
    # AFTER the burn derivation above, so a burn-destination buyback re-labels the deduped burn
    # rather than a figure that is about to be superseded.
    _derive_buyback(out, projects, ctx.get("stored_long"))


def fetch_all(projects: list[dict], window_days: int | None, *,
              prior_values: dict | None = None,
              prior_values_for_delta: dict | None = None,
              prior_dates: dict | None = None,
              prior_sources: dict | None = None,
              prior_meta: dict | None = None,
              has_history: set | None = None,
              known_absent: set | None = None,
              last_dates: dict | None = None,
              manual_keys: set | None = None,
              stored_long=None,
              sources: list[str] | None = None,
              backfill: set | None = None,
              replay: dict | None = None,
              keep_tier_outputs: bool = False) -> FetchOutput:
    """Run every tier in order and return one FetchOutput carrying frames, log, review and gaps.

    prior_values  (project, metric) -> last stored value. Feeds the change-threshold check and
                  the cumulative-to-flow differencing in tiers 2 and 3.
    prior_dates   (project, metric) -> the DATE that value was observed on. A differenced flow
                  needs an interval, not just a number to subtract: two readings on one date are
                  a single observation, and their difference is 0 whatever the truth is.
    has_history   (project, metric) pairs the store already has history for. Tier 4 skips these,
                  because Dune is a backfill dependency, not an ongoing one.
    last_dates    (project, metric) -> the newest stored date, for tier 4's refresh_days. A
                  backfill's freshness is a property of the SERIES, not of when the query last
                  ran: a query that executed yesterday and returned nothing new refreshed nothing.
    known_absent  (source, project) pairs whose endpoint 404'd and has never worked — see
                  store.known_absent. Not called at all, and logged as SKIPPED rather than
                  failed: no call was made, so there is no error to report.
    manual_keys   (project, metric) pairs covered by manual_overrides.csv, so the Gap Report
                  does not list something Jake has already entered by hand.
    replay        R44 SP, the scoped rerun: {tier name: (tier number, FetchOutput)} — tiers NOT run this time; each
                  hands back that output (an earlier run's, already reduced to what a same-day rerun would produce)
                  and everything after the dispatch (validation, the collision guards, the derivations, the checks,
                  the gaps) runs over it exactly as over a tier that ran. `sources` names the tiers that do run.
    keep_tier_outputs  R44 SP: out.tier_outputs = [(name, tier, FetchOutput copy as the tier produced it, seconds,
                  timed_out)] — what token_metrics keeps for a scoped rerun when the run hits network-wide trouble.
    """
    # prior_values is the newest figure of ANY date, for the change-threshold check.
    # prior_values_for_delta is the last EARLIER-DATED figure, for differencing — see
    # store.values_before. Defaulting the second to the first keeps older callers working.
    ctx = {"prior_values": prior_values or {},
           "prior_delta": prior_values_for_delta if prior_values_for_delta is not None else (prior_values or {}),
           "prior_dates": prior_dates or {},
           "prior_sources": prior_sources or {},
           "prior_meta": prior_meta or {},          # P5-1.6: (value, date, source) of the row prior_values came from
           "has_history": has_history or set(),
           "known_absent": known_absent or set(),
           "last_dates": last_dates or {},
           "stored_long": stored_long}
    # backfill: (project, metric) pairs to re-read over BACKFILL_DAYS (see fetch.base.window).
    from .base import set_backfill
    set_backfill(backfill)
    # THE STALL BREAKER IS PER RUN (Round G3 item 1): a host that stalled yesterday is asked again today
    from .base import host_stall_reset
    from .chain import BREAKER
    BREAKER.reset()
    host_stall_reset()
    out = FetchOutput()
    replay = dict(replay or {})
    todo = [(name, tier, build) for name, tier, build in TIER_ORDER
            if name not in replay
            and (not sources or name in sources or name.split("@", 1)[0] == "chain" and "chain" in sources)]
    results = _dispatch(todo, projects, window_days, ctx)
    results = _recheck_robots(results, todo, projects, window_days, ctx)
    if replay:
        # R44 SP: a replayed tier takes its place in TIER_ORDER, as if it had run — the merge below is order-sensitive
        ran = {r[0]: r for r in results}
        results = [ran[name] if name in ran else (name, tier, replay[name][1], 0.0, False)
                   for name, tier, _b in TIER_ORDER if name in ran or name in replay]
        log.info("rerun: %d tier(s) read again, %d replayed from the earlier run (not read again)", len(ran),
                 len(replay))
    if keep_tier_outputs:
        out.tier_outputs = [(name, tier, FetchOutput(frames=[f.copy() for f in sub.frames if f is not None],
                                                     log=list(sub.log), review=list(sub.review), gaps=list(sub.gaps),
                                                     staged=list(sub.staged), current=set(sub.current)),
                             seconds, timed_out) for name, tier, sub, seconds, timed_out in results]
    # THE CONNECTION CAPS' EFFECT, ONE LINE (Round G 1.1): how many calls waited for a slot and for how long
    from .base import MAX_CONN, MAX_CONN_PER_HOST, connection_stats
    cs = connection_stats()
    log.info("connections: at most %d in flight run-wide (cap %d, %d per host); %d call(s) queued for a slot, %.0fs "
             "queued in all; %d connect retr%s", cs["peak"], MAX_CONN, MAX_CONN_PER_HOST, cs["queued"], cs["queued_s"],
             cs["connect_retries"], "y" if cs["connect_retries"] == 1 else "ies")

    # MERGED IN TIER_ORDER, NOT IN COMPLETION ORDER. Sources run concurrently, each into its own
    # FetchOutput; folding them back in the fixed order below is what keeps the tier-collision
    # guard (first frame wins) and every later step exactly as deterministic as the old serial
    # loop, whichever source happened to finish first.
    for name, tier, sub, seconds, timed_out in results:
        before = len(out.frames)
        out.frames.extend(sub.frames)
        out.log.extend(sub.log)
        out.review.extend(sub.review)
        out.gaps.extend(sub.gaps)
        out.staged.extend(sub.staged)
        out.current |= sub.current
        if timed_out:
            out.timed_out[name] = (tier, TIER_BUDGET_S.get(name, DEFAULT_BUDGET_S))
        # validate each tier's own output, so a rejection names the tier that produced it
        for i in range(before, len(out.frames)):
            out.frames[i] = validate_frame(out.frames[i], ctx["prior_values"], out, ctx.get("prior_meta"))
        # ROWS COUNTED BY TIER, from what survived validation (Jake's run 2026-09-30 17:21:
        # artemis_csv read "0 rows" while storing 1,061 — the summary looked its rows up by the log
        # entries' source name, "artemis", not by the tier's own name). Failures and skips likewise.
        out.timings.append({"source": name, "tier": tier, "seconds": seconds,
                            "frames": len(sub.frames), "timed_out": timed_out,
                            "rows": sum(len(f) for f in out.frames[before:] if f is not None),
                            "failed": sum(run_class(e) == "FAILED" for e in sub.log),
                            "warned": sum(run_class(e) == "WARN" for e in sub.log),
                            "skipped": sum(run_class(e) == "SKIPPED" for e in sub.log)})
        out.frames = [f for f in out.frames if f is not None and not f.empty]

    _refuse_fallback_into_primary(out, stored_long)     # BEFORE the collisions: two legs on one day leave the later
    _resolve_tier_collisions(out)
    _resolve_period_overlaps(out)
    # AFTER the collision guards, so a derivation can never displace a measured figure, and so the
    # burn it consumes is the deduped one rather than a double-counted month.
    # BEFORE the issuance derivation, not after. Both chains burn at the protocol level, so
    # issuance is d(total_supply) + burn — and without the burn in the frame first, _derive_issuance
    # gaps them for want of a figure that is one division away.
    derive_written(out, projects, ctx)
    # AFTER every write-time derivation: the same formulas over the FULL span of the stored
    # inputs, so a backfilled input (a year of prices, of header supply) reaches the series
    # derived from it. See fetch/history_derive.py.
    from .history_derive import derive_from_history, _history
    derive_from_history(out, projects, ctx.get("stored_long"))
    # ON-CHAIN CIRCULATING vs CoinGecko's (M, Jake 2026-09-30): beyond the tolerance, reviewed.
    from . import circulating
    circulating.check(out, _history(ctx.get("stored_long"), out.frame()), projects)
    check_reference_values(out.frame(), out)
    check_watched_wallet(out.frame(), out)
    check_migration_watch(out.frame(), out, ctx["prior_delta"], ctx["prior_dates"])
    check_migration_cutover(out)          # fix round 2 S5: refuse legacy Aerodrome rows after 2026-10-22, loudly
    check_cross_checks(out.frame(), out)
    check_impossible_relations(out.frame(), out)

    # ===== THE LEVEL CHECK READS THE STORE, NOT THIS RUN. Added 2026-09-23. =====
    # Every other check here works on what just arrived, which is exactly why none of them could
    # see Morpho's break: the shape of the last month is not in a run's frame. The store's rows
    # are concatenated with this run's so today's points are included — a break that happens
    # today is caught today, not tomorrow.
    if stored_long is not None and not getattr(stored_long, "empty", True):
        fresh = out.frame()
        cols = [c for c in ("date", "project", "metric", "value", "source", "tier")
                if c in stored_long.columns]
        history = pd.concat([stored_long[cols], fresh[cols]], ignore_index=True)
        history = history.sort_values("date").drop_duplicates(
            subset=["date", "project", "metric"], keep="last")
        check_level_breaks(history, out)
        check_flat_series(history, out)
        # R45g lane CG (Jake 2026-12-10): every stored CoinGecko price day more than 10% from DefiLlama's that day
        check_cg_vs_llama(history, out)
    else:
        log.info("no stored history passed — the level-break check did not run. It compares a "
                 "recent median against an older one, so it has nothing to say on a first run.")

    # BOTH STATES, NOT JUST THE BROKEN ONE. This used to record only the NOT-READY entries, so a
    # registry entry that was complete and armed looked, to the gap reporter, exactly like an
    # entry that had never been written — and Maple's armed cross-check was reported as "no
    # sources.yaml entry for this metric" when there plainly was one. A ready entry that returned
    # nothing is a different problem from a missing entry and has to say so.
    out.gaps = detect_gaps(projects, out.frame(), (manual_keys or set()) | out.current | stored_fresh(last_dates),
                           registry_reasons(), out.gaps)
    note_timeouts(out.gaps, out.timed_out, projects)
    return out


def stored_fresh(last_dates: dict | None, asof=None) -> set:
    """(project, metric) pairs whose newest STORED row is within the series' own staleness threshold (G9 I5, Jake: 17
    Gap Report "P4 fixable" items; on the 10-13 store all 13 were Hyperliquid's ASXN series, stored to 10-12/10-13, gapped
    "stored nothing for it this run" on a run whose browser tier did not render). The Gap Report lists what could not be
    resolved at all; a current stored series is resolved, whichever tier ran this time. A stale one still gaps."""
    import pandas as pd
    import config as _c
    if not last_dates:
        return set()
    now = pd.Timestamp(asof) if asof is not None else today()
    out = set()
    for (proj, metric), d in last_dates.items():
        try:
            age = (now - pd.Timestamp(str(d)[:10])).days
        except (ValueError, TypeError):
            continue
        if age <= _c.stale_after_days(proj, metric, int(_c.GLOBALS.get("stale_after_days", 7))):
            out.add((proj, metric))
    return out


# ===== WALL-CLOCK BUDGET PER SOURCE, ENFORCED HERE. Added 2026-09-28. =====
# A run hung for over an hour inside beaconchain: one source held the whole run. Each source now
# runs on its own thread (named after the source, which is what the heartbeat and the in-flight
# registry report) and gets the seconds below. On exhaustion the dispatcher ABANDONS it: whatever
# it had already produced is kept, the rest is gapped "tier timed out after Ns", and the run
# moves on. Python cannot kill a thread, so the abandoned one is a daemon that dies with the
# process; nothing reads its output after the cut-off.
# Sized from the run log of 20260928T090446Z (coingecko 62s, defillama 62s, explorer 126s,
# chain 27s, scrape 18s, near_rpc 13s, nearblocks 13s) with room for a first run of the day and
# for a cache seed; override one with TOKEN_METRICS_BUDGET_<SOURCE> (e.g. ..._BUDGET_EXPLORER).
# coingecko is 240 because WITHOUT a key it paces 6s a call: 31 calls = ~186s.
# nearblocks was 60 (2026-09-28): its buyback read resumes across runs, so a short budget only
# means more runs to finish a first read — or one `token_metrics.py --seed nearblocks`.
# NEARBLOCKS 60 -> 180 (round 3 run X4, Jake 2026-10-14): the v3 day is now 9 one-credit calls (validators, three stat
# paths, three revenue-wallet balances, two Foundation balances) on a free plan of 6 credits a minute — the 7th waits
# ~54s for the window, so 60s cut it with 5 of 9 read and Near's series gapped. 180s = two pacing windows + requests,
# with a third window of slack (nearblocks_daily_calls(), tested).
# DEFILLAMA 150 -> 300, DEFILLAMA_TVL 150 -> 240, + DEFILLAMA_RWA 150 (R30 item 1, Jake's full run: "defillama" TIMED OUT
# after 150 s — 43 calls, 65 s in requests, CAUSE: CODE — and Pendle's core usage went stale): budgets that fit the
# work, and each of the four DefiLlama tiers (fees, per-project TVL, the RWA sum, the weekly RWA share) on its own
# budget, so one slow call cannot cost another its frames. The fees and TVL tiers also stop themselves 10 s before
# (fetch/llama.DefiLlama.run, cursor) and so hand back every frame and mark instead of being cut off.
# BEACON_API 60 -> 180 (P4-Q4, 2026-11-03): beaconcha.in's v2 epoch backfill reads one epoch a second (the Free Trial /
# Hobbyist rate): ~165 days a run, stopped 10 s before the budget so what was read is stored; the next run resumes.
TIER_BUDGET_S = {
    "schedule:config": 15, "solana_rpc": 240, "defillama": 300, "defillama_tvl": 240, "defillama_rwa": 150, "defillama_rwa_share": 150, "morpho_api": 60, "growthepie": 60,
    "nearblocks": 180, "coingecko": 240, "price_history": 120, "hypercore_info": 60, "chainlink_fees": 180, "xref": 90, "xref_onchain": 150, "validatorqueue": 30, "beacon_api": 180, "treasury_bills": 60, "sky_ssr": 120, "sky_msc": 60, "fluid_buybacks": 60, "geodnet_feed": 60, "pendle_latent": 60, "wm_supply": 60, "wm_stats": 150, "wm_chain": 240, "near_issuance": 120, "business": 900, "share_vault": 60,
    # NEAR_RPC 90 -> 240 (R12.2, 2026-11-19): + the Foundation set's liquid NEAR, ~190 view_account calls (it stops
    # itself at its own budget_s and stores nothing short of every account), before the payout ledger (45 s)
    "chain": 240, "tron_node": 60, "near_rpc": 240, "explorer": 300, "balance_flow": 150, "maple_page": 60,
    "explorer_gauge": 300,
    # the L2 chain tiers (explorer_l2:<chain>, G3 item 1) take config.L2_TIER_BUDGET_S, set below
    # one epoch a week: ~10 Multicall3 batches + one DefiLlama price call; the daily totalWeight is one eth_call
    "aero_voter": 180,
    # R20: ~45 eth_calls + ~30 eth_getLogs pieces (two chains), measured ~25 s. R21 (Jake 2026-11-25): 180 -> 300 —
    # measured 81 s alone on 2026-11-24 (the Ethereum history 58 s of it, 14 eth_getLogs of 1M blocks); the burn now
    # reads first, so a cut-off costs the history only
    "aethir_chain": 300,
    # R22: Aave ~25 eth_calls + ~34 eth_getLogs of 100,000 blocks on a first run (~60 s); Pyth ~20 calls of stocks,
    # 258 getProgramAccounts for the stake once a week (measured 8 min with the 429s waited) and the buyback scan, which stops
    # itself at PYTH_CHAIN["scan_budget_s"] and resumes next run
    "aave_chain": 240, "pyth_chain": 900,
    "aero_v3": 240,
    "aero_v3_epoch": 240,              # R8 item 2: stops itself at 200 s (fetch.aero_v3.EPOCH_BUDGET_S), scan saved
    "scrape": 240, "dune": 420, "ultrasound": 60, "plume_staking": 180, "plume_claims": 180, "blockscout_stats": 90,
    # R45f: one keyless GET of api.nest.credit/v1/vaults/fees (~100 KB), the robots read first
    "nest_fees": 60,
    # R40: OriginTrail's 30-day window keyless, Base and Gnosis side by side — measured 165-236 s on 2026-12-02 (the slow
    # runs waiting out publicnode 429s); 240 s left no margin (was 240; the window it read was ~4 days on Base).
    # R41: 360 s CONFIRMED by Jake 2026-12-02 (decision 5) — his live run that day took 302 s (per his R41 prompt)
    "origintrail_chain": 360,
    # one candle call per perp market a day, paced to Hyperliquid's 1200 weight/min (~50 calls/min);
    # the adapter stops itself at 540s and resumes next run, storing only fully-read days
    "hl_candles": 600,
    # daily top-up ~60 ERC-20 pages + the day's native pages; the adapter stops itself at 240s
    "plume_settlement": 300,
    "near_bigquery": 300,
    "eth_nft_volume": 60, "eth_p2p_bigquery": 300,
    # R44 AL: at most 2 Allium query runs of <= 180 s each (config ALLIUM_SOLANA_P2P), polled every 5 s
    "allium_solana_p2p": 420,
    # ~45 relay pages + ~700 non-relay blocks' receipts a day; the adapter stops itself at 240s
    "mev_relays": 300,
    "browser_capture": 180,
    # round 3 run X2: the adapter stops itself at 420s (fetch.boros.MAX_SECONDS, ~60 exports at 6.5s) and resumes
    # next run from .cache/boros/state.json — the first read of 232 markets takes 4 runs, a day's top-up ~40 exports
    "boros": 480,
    "pendle_maturity": 150,
    "pendle_buyback_chain": 120,      # R21: ~6 eth_getLogs (1M blocks each) + one balanceOf; stops itself at 100 s
    "ccip_value": 330,
    # R20 (Jake 2026-11-24: "tokenjar timed out again — the work doesn't fit 300s; give it the time it needs"): one day
    # on the twelve chains measured 870 calls / 231 s keyless, so 300 s held barely one day and nothing was stored when
    # it ran over. 900 s: new chain-days start until 780 s, the balance reads have 60 s, NO call starts after 840 s
    # (config TOKENJAR_INFLOWS budget_s / balance_budget_s). Was 300 (the adapter stopped itself at 240 s)
    "tokenjar": 900,
    "aero_leaf": 600,                  # R20: stops itself at 540 s (config AERO_LEAF_CHAINS budget_s)
    # Base calls spaced 1 s (mainnet.base.org 429s bursts): ~60-85 s an Aerodrome epoch; a first read of 4 epochs
    # takes 2-4 runs, then one epoch a week
    "subsidy_targeting": 300,          # G9 A1: Pendle's nine-chain sample (90 s) first, then Aerodrome (150 s)
    # P2a D3: each Merkl tier stops itself at 100 s (fetch.merkl_campaigns.READ_BUDGET_S), inside its own 120 s
    "merkl_campaigns": 120, "merkl_campaigns_plume": 120,
}
DEFAULT_BUDGET_S = 120
# NEARBLOCKS 180 -> WHAT ITS PACING NEEDS (R20, Jake's store run 2026-11-23: five Near reads "NOT CALLED" — the budget
# ended before the free plan's minute windows). The budget is computed from the declared calls at their dearest, paced
# 6 credits a minute (fetch.nearblocks.budget_seconds: 82 credits, 605 s of pacing, 750 s today). A normal day (12
# credits) still ends in about a minute. It stays under the longest tier's budget (business, 900 s), so the fetch
# stage's longest wait — and windows/daily_run.ps1's step limits — are unchanged.
from .nearblocks import budget_seconds as _nearblocks_budget     # noqa: E402
import config as _config_nb                                       # noqa: E402
TIER_BUDGET_S["nearblocks"] = _nearblocks_budget(_config_nb.PROJECTS)
for _t in _l2_tiers():
    import config as _config                                        # noqa: E402
    TIER_BUDGET_S[_t] = _config.explorer_tier_budget(_t)
for _t in _chain_tiers():                                           # PR4C.2: each project's chain tier, the chain budget
    TIER_BUDGET_S[_t] = TIER_BUDGET_S["chain"]


def adapter_files() -> dict:
    """{tier: (adapter source file, SOURCE prefix of its daily marks)} for every registered tier, from the class its
    factory names (fetch module globals). A tier whose class cannot be resolved is left out."""
    import inspect                                                # noqa: PLC0415
    import sys                                                    # noqa: PLC0415
    mod = sys.modules[__name__]
    out = {}
    for name, _t, factory in TIER_ORDER:
        cls = next((getattr(mod, n) for n in factory.__code__.co_names if inspect.isclass(getattr(mod, n, None))),
                   None)
        if cls is None:
            continue
        try:
            f = inspect.getsourcefile(cls)
        except TypeError:
            continue
        src = getattr(cls, "SOURCE", None) or getattr(sys.modules.get(cls.__module__), "SOURCE", None) or name
        out[name] = (f, str(src))
    return out


def refresh_changed_adapters(daily=None, root=None, say=None) -> list:
    """ROUND G7 item 11 (Jake 2026-10-19: "already read today" skips hide problems): an adapter whose source file
    changed since the last run has its daily marks cleared, so its reads run again today on the new code. The file's
    sha1 per tier is kept in <logcache>/adapter-versions.json; with no record yet every tier counts as changed.
    [(tier, marks cleared)]."""
    import hashlib                                                # noqa: PLC0415
    import json                                                   # noqa: PLC0415
    from .logcache import DailyChecks, LogCache, atomic_write_text  # noqa: PLC0415
    daily = daily or DailyChecks(root)
    f = LogCache(root).root / "adapter-versions.json"
    try:
        seen = json.loads(f.read_text())
    except (OSError, ValueError):
        seen = None
    now, changed = {}, []
    for tier, (path, prefix) in adapter_files().items():
        try:
            now[tier] = hashlib.sha1(open(path, "rb").read()).hexdigest()
        except OSError:
            continue
        # no record yet (the first run with this check): every adapter counts as changed — the round that added the
        # check changed many, and their marks of the same day were written by the old code
        if seen is None or seen.get(tier) != now[tier]:
            gone = daily.forget(prefix + ":")
            changed.append((tier, len(gone)))
            if say:
                say(f"ADAPTER CHANGED {tier} ({path.rsplit('/', 1)[-1]}): {len(gone)} daily mark(s) cleared — read "
                    f"again today on the new code")
    f.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(f, json.dumps({**(seen or {}), **now}, sort_keys=True))
    return changed


def nearblocks_daily_calls() -> int:
    """The NearBlocks calls one run makes on a first read: the validators read, one per distinct v3 stats path, and one
    balance read per declared revenue / Foundation account. R17: a call is billed by its rows (fetch.nearblocks
    .call_credits); on a normal day the run asks only what is owed — 12 credits, two minute windows."""
    import config                                                 # noqa: PLC0415
    n = 0
    for p in config.PROJECTS:
        nb = p.get("nearblocks") or {}
        if not nb:
            continue
        n += bool(nb.get("validators_info")) + len({m["path"] for m in (nb.get("metrics") or {}).values()})
        for k in ("balance_history", "foundation_history"):
            n += len((nb.get(k) or {}).get("accounts") or ())
    return n
HEARTBEAT_AFTER_S = 30.0


def _budget(name: str) -> float:
    env = os.environ.get("TOKEN_METRICS_BUDGET_" + name.upper().replace(":", "_").replace("-", "_"))
    if not env and name == "nearblocks":
        # R20: from the declared calls AS THEY ARE NOW (this module can be imported while config is still loading)
        TIER_BUDGET_S[name] = max(TIER_BUDGET_S[name], _nearblocks_budget(_config_nb.PROJECTS))
    return float(env) if env else float(TIER_BUDGET_S.get(name, DEFAULT_BUDGET_S))


class Heartbeat:
    """Logs anything outstanding for more than HEARTBEAT_AFTER_S — which source, which host —
    every HEARTBEAT_AFTER_S while it lasts, so a stall is visible instead of a frozen shell."""

    def __init__(self, every: float = HEARTBEAT_AFTER_S):
        self.every, self._stop = every, threading.Event()
        self._t = threading.Thread(target=self._loop, name="heartbeat", daemon=True)

    def __enter__(self):
        self._t.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._t.join(timeout=2)

    def beat(self) -> list[str]:
        lines = [f"still waiting {secs:.0f}s — [{src}] {what}"
                 for src, what, secs in sorted(inflight(), key=lambda x: -x[2])
                 if secs >= self.every]
        for line in lines:
            log.info("HEARTBEAT %s", line)
        return lines

    def _loop(self):
        while not self._stop.wait(self.every):
            self.beat()


def start_order(todo) -> list:
    """R21 (Jake 2026-11-24: "any tidy-up that makes the run faster, with no change to behaviour"): the order the
    concurrent dispatcher STARTS tiers in — the longest budget first (stable: ties keep TIER_ORDER). Starts stay
    staggered TIER_STAGGER_S apart, so the fetch stage's worst case was max(start offset + budget): business (900 s)
    started 39 s in (position 78 of 105) and ended by 939 s; now the two 900 s tiers start at 0 and 0.5 s and it ends by
    900.5 s. Only the start order changes: results are still returned, merged and validated in TIER_ORDER (the order
    given), budgets and staggering are unchanged, and TOKEN_METRICS_SERIAL keeps the given order."""
    return sorted(todo, key=lambda t: -_budget(t[0]))


def _dispatch(todo, projects, window_days, ctx) -> list[tuple]:
    """Run every source concurrently, each under its own budget.

    Returns [(name, tier, FetchOutput, seconds, timed_out)] in the ORDER GIVEN — never in
    completion order. TOKEN_METRICS_SERIAL=1 runs them one after another (same budgets).
    """
    serial = os.environ.get("TOKEN_METRICS_SERIAL", "").strip() in ("1", "true", "yes")
    state = {}

    def start(name, tier, build):
        sub = FetchOutput()

        def work():
            try:
                adapter = build(ctx)
                state[name]["adapter"] = adapter
                adapter.run(projects, window_days, sub)
            except Exception as e:  # noqa: BLE001 — never let one source kill the run
                sub.fail(name, None, f"adapter crashed: {e}", tier)

        log.info("tier %d — %s (window=%s, budget %.0fs)", tier, name,
                 window_days or "full history", _budget(name))
        t = threading.Thread(target=work, name=name, daemon=True)
        state[name] = {"tier": tier, "sub": sub, "thread": t, "t0": time.monotonic()}
        t.start()

    def settle(name, wait: bool):
        st = state[name]
        budget = _budget(name)
        left = budget - (time.monotonic() - st["t0"])
        st["thread"].join(timeout=max(0.0, left) if wait else 0)
        if st["thread"].is_alive() and time.monotonic() - st["t0"] >= budget:
            return _abandon(name, st, budget)
        if not st["thread"].is_alive():
            secs = time.monotonic() - st["t0"]
            log.info("tier %s done in %.0fs — %s", name, secs, _http_summary(st))
            st["result"] = (name, st["tier"], st["sub"], secs, False)
            import progress                               # noqa: PLC0415 — the run's heartbeat (token_metrics)
            progress.tick("fetch tiers settled", sum(1 for v in state.values() if v.get("result")), len(todo))
            return st["result"]
        return None

    # STAGGERED STARTS (Round G 1.1): every tier used to start in the same instant, ~45 of them opening their
    # first connections together. Each now starts TIER_STAGGER_S after the one before (its budget counts from
    # its own start), while the ones already running are settled as usual.
    stagger = float(os.environ.get("TOKEN_METRICS_TIER_STAGGER", 0.5))
    with Heartbeat():
        if serial:
            for name, tier, build in todo:
                start(name, tier, build)
                settle(name, wait=True)
        else:
            queue = start_order(todo)
            pending, next_at = [], time.monotonic()
            while queue or pending:
                while queue and time.monotonic() >= next_at:
                    name, tier, build = queue.pop(0)
                    start(name, tier, build)
                    pending.append(name)
                    next_at = time.monotonic() + stagger
                for n in list(pending):
                    if settle(n, wait=False) is not None:
                        pending.remove(n)
                if queue or pending:
                    time.sleep(min(0.2, stagger) if queue else 0.2)
    return [state[n]["result"] for n, _, _ in todo]


def _recheck_robots(results, todo, projects, window_days, ctx):
    """ROBOTS.TXT RE-CHECKED ONCE LATER IN THE RUN (Jake's run 2026-10-05 09:19). After every tier: each host
    whose robots.txt was concluded UNREACHABLE is read once more; for every source that refused a project
    for it, the source is run AGAIN for those projects only, and the refusal lines are replaced by what the
    second pass produced. A host still unreachable keeps its refusal (complete disallow, RFC 9309)."""
    from .scrape import UNREACHABLE_MARK, recheck_unreachable
    refused = {}
    for name, tier, sub, secs, timed_out in results:
        hits = [e for e in sub.log if UNREACHABLE_MARK in str(e.message)]
        if hits and not timed_out:
            refused[name] = {e.project for e in hits}
    if not refused:
        return results
    now = recheck_unreachable()
    for root, (ok, how) in now.items():
        (log.info if ok else log.warning)("ROBOTS RE-CHECK %s: %s", root, "readable now" if ok else how)
    if not any(ok for ok, _ in now.values()):
        return results
    by_name = {p["name"]: p for p in projects}
    again = []
    for name, tier, build in todo:
        if name in refused:
            names = refused[name]
            subset = projects if None in names else [by_name[n] for n in names if n in by_name]
            again.append((name, tier, build, subset))
    out = []
    redo = {}
    for name, tier, build, subset in again:
        log.info("ROBOTS RE-CHECK: re-running %s for %s", name, ", ".join(p["name"] for p in subset))
        redo[name] = _dispatch([(name, tier, build)], subset, window_days, ctx)[0]
    for name, tier, sub, secs, timed_out in results:
        if name in redo:
            _, _, sub2, secs2, to2 = redo[name]
            names = refused[name]
            sub.log = [e for e in sub.log if not (UNREACHABLE_MARK in str(e.message)
                                                   and (None in names or e.project in names))]
            sub.frames.extend(sub2.frames)
            sub.log.extend(sub2.log)
            sub.review.extend(sub2.review)
            sub.gaps.extend(sub2.gaps)
            sub.staged.extend(sub2.staged)
            sub.current |= sub2.current
            out.append((name, tier, sub, secs + secs2, timed_out or to2))
        else:
            out.append((name, tier, sub, secs, timed_out))
    return out


NO_WEB_CALLS = "no web calls (local/derived tier)"
NO_ADAPTER = "FAULT: the adapter was not built (see its 'adapter crashed' line) — no call was made"


def _http_summary(st: dict) -> str:
    """The source's Http stats, if it has an Http client (fetch.base.Http.summary).

    R21 (Jake's store run 2026-11-24: "no Http client" 63 times, including on tiers that make no web calls — it read
    as a fault). A tier with no Http client of its own is described by the web calls counted against its thread
    (fetch.base.web_calls: requests and web3 alike): none -> "no web calls (local/derived tier)"; some -> their count,
    time and hosts. A tier whose adapter was never built (its factory raised) stays a FAULT. Was: "no Http client"."""
    if st.get("adapter") is None:
        return NO_ADAPTER
    http = getattr(st.get("adapter"), "http", None)
    fn = getattr(http, "summary", None)
    if callable(fn):
        return fn()
    from .base import web_calls                                    # noqa: PLC0415
    wc = web_calls(st.get("thread"))
    if not wc["calls"]:
        return NO_WEB_CALLS
    hosts = wc["hosts"]
    return (f"{wc['calls']} web call(s) outside an Http client (web3 / requests; RPC timing in the RPC LATENCY lines), "
            f"{wc['secs']:.0f}s in requests, {len(hosts)} host(s): " + ", ".join(hosts[:4])
            + (f" and {len(hosts) - 4} more" if len(hosts) > 4 else ""))


def _drop_stocks(frames: list) -> tuple[list, list[str]]:
    """(frames without any STOCK row, ['project/metric', ...] dropped). G11 E (Jake's 10-21 run: Aerodrome's
    filing_managed_lock_tokens fell 444.3M -> 245.1M on the day ve_managed timed out with 3 frames kept, and the fall
    read as a 199.3M unlock): a stock written by a tier that timed out in the same run is not stored — its reading may
    be a sum over the part of the scan that finished. Flows read per day are kept.

    A DIFFERENCED FLOW GOES WITH ITS READING (G15 2, Jake's 10-23 run: GEODNET's burn recorded 105,000 more than its
    stock moved, Hyperliquid's 22,647.68). A `:delta` row is the difference between the stock's last stored reading and
    the one this tier just took; when that reading is dropped, the next run differences against the older stored one
    (GEODNET's "delta[span=2d]" on 10-23), so the dropped day's move is counted twice. A `:delta` row of a project whose
    stock was dropped here — the declared stock (config.stock_for_flow) or the reading its source was differenced from
    — is dropped with it, and the next reading's span carries the day once."""
    import config
    stocks: set = set()                                  # (project, stock metric) dropped
    srcs: set = set()                                    # (project, source) of a dropped stock reading
    for f in frames:
        if f is None or f.empty or "metric" not in f:
            continue
        stock = f["metric"].astype(str).map(lambda m: (config.METRICS.get(m) or {}).get("kind") == "stock")
        stocks |= set(zip(f.loc[stock, "project"], f.loc[stock, "metric"]))
        if "source" in f:
            srcs |= set(zip(f.loc[stock, "project"], f.loc[stock, "source"].astype(str)))
    out, dropped = [], []
    for f in frames:
        if f is None or f.empty or "metric" not in f:
            out.append(f)
            continue
        stock = f["metric"].astype(str).map(lambda m: (config.METRICS.get(m) or {}).get("kind") == "stock")
        src = f["source"].astype(str) if "source" in f else pd.Series("", index=f.index)
        delta = src.str.contains(":delta", regex=False) & pd.Series(
            [(p, config.stock_for_flow(p, m)) in stocks or (p, s_.split(":delta")[0]) in srcs
             for p, m, s_ in zip(f["project"], f["metric"], src)], index=f.index)
        gone = stock | delta
        if gone.any():
            dropped += sorted({f"{p}/{m}" for p, m in zip(f.loc[gone, "project"], f.loc[gone, "metric"])})
        rest = f[~gone]
        if not rest.empty:
            out.append(rest)
    return out, sorted(set(dropped))


def timeout_cause(stats: dict | None, budget: float, rpc: dict | None = None) -> tuple[str, str]:
    """WHY A TIER TIMED OUT, FROM ITS OWN CALLS (Round D4-2c, Jake's run on D2: five sources timed out and the run said
    "NETWORK-WIDE TROUBLE"). (cause, evidence):
      NETWORK      the calls failed: >= 3 timeouts / connection errors / 5xx, or >= 3 calls of 10 s or more, or a tenth of
                   the calls failed — the path to the servers, not the work
      THROTTLED    >= 3 HTTP 429 and a quarter of the budget spent waiting on them — the server's rate limit: fewer calls
                   or a cache, not a rerun
      CODE         every call answered at its usual speed and the budget still ran out — the work did not fit (too many
                   calls for the budget): fixed in the code, never by a rerun
      UNCLASSIFIED no call record, or a mix
    `stats` is the tier's Http stats (fetch.base.Http); `rpc` a {"n", "timeouts", "throttled", "errors", "p50", "p90"}
    total of its RPC calls (fetch.chain.latency_summary), for a tier reading through web3."""
    if stats and stats.get("calls"):
        calls, net, thr = int(stats["calls"]), int(stats.get("net_errors", 0)), int(stats.get("throttled", 0))
        times = [t for t, _p in stats.get("times") or ()]
        slow = sum(1 for t in times if t >= 10)
        http_s, waited = float(stats.get("http_s", 0.0)), float(stats.get("waited_s", 0.0))
        p50 = sorted(times)[len(times) // 2] if times else 0.0
        ev = (f"{calls} call(s), {net} network error(s), {thr} HTTP 429, {slow} call(s) >= 10s, p50 {p50:.2f}s; "
              f"{http_s:.0f}s in calls + {waited:.0f}s waiting/spacing of the {budget:.0f}s budget")
    elif rpc and rpc.get("n"):
        calls, net, thr = int(rpc["n"]), int(rpc.get("timeouts", 0)) + int(rpc.get("errors", 0)), int(rpc.get("throttled", 0))
        slow, waited = int(rpc.get("slow", 0)), float(rpc.get("waited_s", 0.0))
        ev = (f"{calls} RPC call(s), {net} timeout(s)/error(s), {thr} HTTP 429, p50 {float(rpc.get('p50', 0)):.2f}s "
              f"p90 {float(rpc.get('p90', 0)):.2f}s, of the {budget:.0f}s budget")
    else:
        return "UNCLASSIFIED", "no call record for this tier"
    if net >= 3 or slow >= 3 or (calls and net / calls >= 0.1):
        return "NETWORK", ev
    if thr >= 3 and waited >= 0.25 * budget:
        return "THROTTLED", ev
    if net == 0 and slow == 0:
        return "CODE", ev + " — every call answered at its usual speed: the work did not fit the budget"
    return "UNCLASSIFIED", ev


def _abandon(name, st, budget) -> tuple:
    """Keep what the source produced before the cut-off; stop reading its output."""
    sub = st["sub"]
    # R30 item 1: A SNAPSHOT, NOTHING LEFT BEHIND. The worker thread may still be appending, so the marks it set are
    # snapshotted FIRST (a mark is set only after its frames were added) and then every frame added so far — all of
    # them, never a tail. An adapter whose frames are whole when added (WHOLE_FRAMES: DefiLlama) keeps its stocks
    # and those marks; any other keeps its flows and loses its stocks and marks (G11 E, G3 item 5), as before.
    from .logcache import DailyChecks
    whole = bool(getattr(st.get("adapter"), "WHOLE_FRAMES", False))
    marks_kept = DailyChecks.tier_marks(name) if whole else []
    snap = list(sub.frames)
    frames, stocks_dropped = (snap, []) if whole else _drop_stocks(snap)
    kept = FetchOutput(frames=frames, log=list(sub.log), review=list(sub.review),
                       gaps=list(sub.gaps), staged=list(sub.staged), current=set(sub.current))
    waiting = [what for src, what, _ in inflight() if src == name]
    # THE LAST PHASE ENTERED (Round G4 item 1): with nothing in flight, what the tier was doing — and since when
    from .base import last_phase
    lp = last_phase(name)
    doing = f"{lp[0]} (entered {lp[1]:.0f}s before the cut-off)" if lp else "no phase recorded"
    # PR4D.2: every phase's time, so a timeout says where the budget went, not only where it ended
    from .base import phase_times
    pt = phase_times(name)
    if pt:
        doing += f". Time by phase: {pt}"
    # NAME WHAT WAS GAPPED (Jake's run 2026-10-08 11:27: "everything else it serves is gapped" named nothing). An
    # adapter that lists what it planned to serve (LogScan.planned) has those not in the kept frames printed.
    planned = list(getattr(st.get("adapter"), "planned", None) or [])
    got = {(str(r.project), str(r.metric)) for f in kept.frames for r in f[["project", "metric"]].itertuples()} \
        if kept.frames else set()
    gapped = [f"{pn}/{m}" for pn, m in planned if (pn, m) not in got]
    # D4-2c: the cause, from the tier's own calls (its Http client, or the chain tier's RPC timing)
    rpc = None
    if getattr(getattr(st.get("adapter"), "http", None), "stats", None) is None:
        from .chain import latency_summary
        summ = latency_summary()
        if summ:
            rpc = {"n": sum(v["n"] for v in summ.values()), "timeouts": sum(v["timeouts"] for v in summ.values()),
                   "throttled": sum(v["throttled"] for v in summ.values()),
                   "errors": sum(v["errors"] for v in summ.values()),
                   "p50": max(v["p50"] for v in summ.values()), "p90": max(v["p90"] for v in summ.values())}
    cause, evidence = timeout_cause(getattr(getattr(st.get("adapter"), "http", None), "stats", None), budget, rpc)
    kept.fail(name, None,
              f"TIER TIMED OUT after {budget:.0f}s — abandoned and the run moved on. Kept the "
              f"{len(kept.frames)} frame(s) it had produced; everything else it serves is gapped "
              f"for this run" + (f": {', '.join(gapped)}" if gapped else "")
              + (f". STOCKS NOT STORED (a stock read by a tier that timed out may be a partial sum — G11 E): "
                 f"{', '.join(stocks_dropped)}" if stocks_dropped else "") + ". Still waiting on: "
              f"{'; '.join(waiting) or 'nothing registered'}. Last phase: {doing}. Where the time went: "
              f"{_http_summary(st)}. CAUSE: {cause} — {evidence}.",
              st["tier"])
    log.warning("tier %s TIMED OUT after %.0fs — abandoned (waiting on: %s; last phase: %s)", name, budget,
                "; ".join(waiting) or "nothing registered", doing)
    # ITS DAILY MARKS ARE DROPPED (Round G3 item 5): a tier cut off mid-read has not stored what it marked as read
    dropped = DailyChecks.discard_tier(name, keep=marks_kept)
    if dropped:
        log.info("tier %s: %d daily-check mark(s) dropped with it — those reads run again next run", name, dropped)
    if marks_kept:
        log.info("tier %s: %d daily-check mark(s) kept — their frames were whole and are kept", name, len(marks_kept))
    # ...and it STOPS (Round G 1.2(d)): its next HTTP call or registered sleep raises, its log lines are dropped
    from .base import abandon_thread
    if st.get("thread") is not None:
        abandon_thread(st["thread"])
    st["result"] = (name, st["tier"], kept, time.monotonic() - st["t0"], True)
    return st["result"]
