"""
fetch/etherscan_supply.py — tier 1: Ethereum's cumulative burn and supply from Etherscan's
stats module (action=ethsupply2). Added 2026-09-28 (A9).

WHY. Ethereum's burn was DefiLlama burned-fee revenue divided by each day's price, and its
issuance waited on beaconcha.in, whose free quota is spent until 2026-10-01. ethsupply2 answers
both from one keyed call on Etherscan's free tier (ETHERSCAN_API_KEY, the key the explorer log
scans already use):

    EthSupply      Ether before staking rewards are added and EIP-1559 burns subtracted
    Eth2Staking    ETH minted as consensus-layer staking rewards
    BurntFees      cumulative ETH burned by EIP-1559
    WithdrawnTotal ETH withdrawn from the beacon chain (beacon_chain_eth only)
All four in wei. Stored:

    consensus_rewards_cumulative = Eth2Staking / 1e18                       (stock, 2026-09-29)
    consensus_rewards_tokens     = d(consensus_rewards_cumulative)          (flow: the yield's
                                   consensus part — Jake's decision, beaconcha.in demoted)

    burn_cumulative_tokens = BurntFees / 1e18                               (stock)
    total_supply_protocol  = (EthSupply + Eth2Staking - BurntFees) / 1e18   (stock)
    gross_burn_tokens      = d(burn_cumulative_tokens)                      (flow)
and _derive_issuance takes gross_issuance_tokens = d(total_supply_protocol) + burn, which is
d(EthSupply + Eth2Staking): what the protocol minted, independent of beaconcha.in.

Field meanings: Etherscan's API reference, "Get Total Supply of Ether 2"
(docs.etherscan.io/api-reference/endpoint/ethsupply2), read 2026-09-28 via search — the docs
host is not reachable from the sandbox that wrote this; check_offline_items etherscan_ethsupply2
prints the live response.

THE KEY NEVER REACHES A LOG. It goes as a query parameter; every message names the host only.
"""
from __future__ import annotations

import logging
import os

import pandas as pd

import config

from .base import Http, derive_flow_from_cumulative, host_pace, point, today

log = logging.getLogger("token_metrics.fetch.etherscan_supply")

SOURCE = "etherscan"
TIER = 1
HOST = "api.etherscan.io"
URL = f"https://{HOST}/v2/api"
WEI = 1e18


def _scrub(text, key: str) -> str:
    return str(text).replace(key, "***") if key else str(text)


class EtherscanSupply:
    """One ethsupply2 call per project declaring an `etherscan_supply` block (Ethereum only)."""

    def __init__(self, prior_dates: dict | None = None, prior_delta: dict | None = None,
                 deposit_balance=None):
        self.http = Http(min_interval=0.25)
        if deposit_balance is not None:
            self.deposit_balance = deposit_balance
        self.prior_dates = prior_dates or {}
        self.prior_delta = prior_delta or {}

    @staticmethod
    def deposit_balance(address: str) -> int:
        from .chain import ChainReader
        r = ChainReader()
        return int(r.web3("ethereum").eth.get_balance(r.checksum(address)))

    def _ethsupply2(self, spec: dict, key: str):
        """R33: every Etherscan call waits on the ONE run-wide pacer for api.etherscan.io (config.EXPLORERS['etherscan']
        rate_per_s, under the key's 3 calls a second; the explorer adapters share it), and a 'Max calls per sec rate
        limit reached' answer is retried once after the pacer's next slot plus a second."""
        import time as _t                                             # noqa: PLC0415
        rate = min(float(config.EXPLORERS["etherscan"].get("rate_per_s") or 2.5), 2.5)
        pace = host_pace(URL, rate)
        body = None
        for attempt in (1, 2):
            pace.wait(HOST)
            body = self.http.get(URL, params={"chainid": spec.get("chainid", 1), "module": "stats",
                                              "action": "ethsupply2", "apikey": key})
            text = f"{(body or {}).get('message', '')} {(body or {}).get('result', '')}" if isinstance(body, dict) else ""
            if attempt == 1 and "rate limit" in text.lower():
                _t.sleep(1.0)
                continue
            break
        return body

    def run(self, projects: list[dict], window_days, out):
        when = today()
        for p in projects:
            spec = p.get("etherscan_supply")
            if not spec:
                continue
            name = p["name"]
            key = os.environ.get(spec.get("key_env", "ETHERSCAN_API_KEY"), "").strip()
            metrics = (spec["burn_metric"], spec["supply_metric"])
            if not key:
                for m in metrics:
                    out.unconfigured(SOURCE, name, f"{m}: no {spec['key_env']} in .env", TIER)
                continue
            try:
                body = self._ethsupply2(spec, key)
            except Exception as e:  # noqa: BLE001
                msg = _scrub(e, key)
                for m in metrics:
                    out.fail(SOURCE, name, f"{m}: {HOST} ethsupply2 failed — {msg}", TIER)
                    out.gap(name, m, reason=f"{HOST} ethsupply2 did not answer: {msg}",
                            tiers_attempted="1",
                            suggestion="Run check_offline_items.py etherscan_ethsupply2.")
                continue
            res = body.get("result") if isinstance(body, dict) else None
            if str((body or {}).get("status")) != "1" or not isinstance(res, dict):
                # "NOTOK" with a text result is how Etherscan refuses: a rate limit, an invalid
                # key, or an endpoint outside the key's plan. The text says which.
                why = _scrub(f"status {body.get('status')!r}, message {body.get('message')!r}, "
                             f"result {str(res)[:160]!r}" if isinstance(body, dict) else body, key)
                for m in metrics:
                    out.fail(SOURCE, name, f"{m}: {HOST} ethsupply2 refused — {why}", TIER)
                    out.gap(name, m, reason=f"{HOST} ethsupply2 refused: {why}",
                            tiers_attempted="1",
                            suggestion=("If the message names a plan (API Pro), ethsupply2 is not "
                                        "on the free tier for this key and the DefiLlama-derived "
                                        "burn stays primary; otherwise it is a rate limit and the "
                                        "next run retries."))
                continue
            try:
                eth, stake, burnt = (int(res[f]) for f in ("EthSupply", "Eth2Staking", "BurntFees"))
                withdrawn = int(res["WithdrawnTotal"]) if res.get("WithdrawnTotal") is not None else None
            except (KeyError, TypeError, ValueError) as e:
                for m in metrics:
                    out.fail(SOURCE, name, f"{m}: ethsupply2 fields did not parse ({e}); keys "
                                           f"{sorted(res)}. NOTHING STORED.", TIER)
                continue
            burn, supply = burnt / WEI, (eth + stake - burnt) / WEI
            src = f"{SOURCE}:ethsupply2"
            # BurntFees IS YESTERDAY'S CLOSING SNAPSHOT (E5, run review 2026-10-14). Every stored d(BurntFees) dated D
            # equalled the execution-layer burn of UTC day D-1 to ~1e-9 ETH (sum of baseFeePerGas x gasUsed over the
            # day's blocks; 2026-10-12 = 31.2787782593 ETH over blocks 26,172,658..26,179,841 = the row dated 10-13),
            # whatever the time of the read. The burn stock and its delta are dated to the day the snapshot closes, so
            # a 30-day sum is 30 burn days. (Its other fields are not re-dated: their snapshot time is not verified.)
            burn_day = (pd.Timestamp(when) - pd.Timedelta(days=1)).normalize()
            out.add(point(name, spec["burn_metric"], burn, f"{src}.BurntFees", TIER, burn_day), SOURCE,
                    name, f"{spec['burn_metric']}={burn:,.4f} ETH (BurntFees, cumulative)", TIER)
            out.add(point(name, spec["supply_metric"], supply, f"{src}.supply", TIER, when), SOURCE,
                    name, f"{spec['supply_metric']}={supply:,.4f} ETH = EthSupply {eth / WEI:,.0f} "
                          f"+ Eth2Staking {stake / WEI:,.0f} - BurntFees {burn:,.0f}", TIER)
            # ETH ON THE BEACON CHAIN (2026-09-29): deposit contract balance + Eth2Staking -
            # WithdrawnTotal. The deposit contract's native balance is one eth_getBalance.
            if spec.get("stake_metric") and withdrawn is not None:
                try:
                    dep = self.deposit_balance(spec["deposit_contract"])
                    staked = (dep + stake - withdrawn) / WEI
                    out.add(point(name, spec["stake_metric"], staked, f"{src}+deposit_contract", TIER, when),
                            SOURCE, name, f"{spec['stake_metric']}={staked:,.2f} ETH = deposit contract "
                                          f"{dep / WEI:,.0f} + Eth2Staking {stake / WEI:,.0f} - "
                                          f"WithdrawnTotal {withdrawn / WEI:,.0f}", TIER)
                except Exception as e:  # noqa: BLE001
                    out.fail(SOURCE, name, f"{spec['stake_metric']}: deposit contract balance "
                                           f"unreadable — {e}", TIER)
            # CONSENSUS REWARDS (Jake, 2026-09-29): Eth2Staking, and its change since the last
            # earlier-dated reading — the staking yield's consensus part, without beaconcha.in.
            cm, cf = spec.get("consensus_metric"), spec.get("consensus_flow")
            if cm and cf:
                out.add(point(name, cm, stake / WEI, f"{src}.Eth2Staking", TIER, when), SOURCE, name,
                        f"{cm}={stake / WEI:,.4f} ETH (Eth2Staking, cumulative consensus rewards)", TIER)
                cflow = derive_flow_from_cumulative(
                    stake / WEI, self.prior_delta.get((name, cm)), name, cf,
                    config.mark_source(f"{src}.Eth2Staking", "delta"), TIER, when,
                    prior_date=self.prior_dates.get((name, cm)), stock_metric=cm, out=out)
                if not cflow.empty:
                    out.add(cflow, SOURCE, name, f"{cf} = d(Eth2Staking) — the consensus part of "
                                                 f"the staking yield", TIER)
            flow = derive_flow_from_cumulative(
                burn, self.prior_delta.get((name, spec["burn_metric"])), name, "gross_burn_tokens",
                config.mark_source(f"{src}.BurntFees", "delta"), TIER, burn_day,
                prior_date=self.prior_dates.get((name, spec["burn_metric"])),
                stock_metric=spec["burn_metric"], out=out)
            if not flow.empty:
                out.add(flow, SOURCE, name,
                        "gross_burn_tokens = d(BurntFees) — the primary burn; the DefiLlama "
                        "revenue/price derivation is the cross-check", TIER)
