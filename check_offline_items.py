#!/usr/bin/env python3
"""
check_offline_items.py — every check this sandbox cannot reach, in one command.

    python check_offline_items.py              run every check
    python check_offline_items.py <name>       run just that one — exact name, or an
                                                unambiguous prefix (e.g. "maple_transparency")
    python check_offline_items.py --list       print the check names, run nothing

The build environment's proxy blocks chain RPCs, Cosmos LCDs and beaconcha.in, so a handful of
questions have been stacking up unanswered. This runs all of them from a machine that has real
network, and prints results in a form that can be pasted straight back. When only one question
is live, the positional filter runs just that check instead of scrolling past the other 20-odd.

Reads only. It touches no contract state, writes nothing to the store, and needs no API key.
"""
from __future__ import annotations

import contextlib
import json
import os
import sys
import time
from typing import TYPE_CHECKING
from urllib.parse import urlparse

import requests

if TYPE_CHECKING:                       # pandas is imported where it is used (kept off this module's import path)
    import pandas as pd                 # _bw_days' return annotation (was ruff F821: undefined name `pd`)

TIMEOUT = 25

# Sky's Splitter/Flapper. The 2024 executive vote set this flapper; SBEBeam has allowed
# reconfiguration since, so the point is to check whether it is STILL this one.
SKY_FLAPPER = "0x374D9c3d5134052Bc558F432Afa1df6575f07407"
# ORDER MATTERS. llamarpc returned 525 for want() and spotter() on two separate days while
# publicnode answered every other call in the same script, so that is not a transient and
# llamarpc is no longer tried first.
_PUBLIC_ETH_RPCS = ["https://ethereum-rpc.publicnode.com", "https://eth.llamarpc.com",
                    "https://rpc.ankr.com/eth", "https://cloudflare-eth.com",
                    "https://eth.drpc.org"]


def _rpc_host(url) -> str:
    """Host only. ** A KEYED ENDPOINT CARRIES ITS KEY IN THE PATH, and this script PRINTS. **

    Everything here goes to stdout to be pasted back into chat, so a full URL in an error line
    is a key in a chat log. Degrades to a placeholder rather than to the raw string: falling
    back to the raw string is how a redactor leaks.
    """
    try:
        return urlparse(str(url)).hostname or "<unparseable endpoint>"
    except Exception:  # noqa: BLE001 — a redactor must never raise
        return "<unparseable endpoint>"


def _eth_rpcs() -> list:
    """ETHEREUM_RPC_URL first, the public list behind it. Same contract as fetch.chain.

    PREPENDED, NOT SUBSTITUTED: the keyed endpoint is what serves eth_getLogs, and the public
    ones answer everything else perfectly well. Losing four working endpoints to gain logs would
    be a bad trade, and it is not one that has to be made.
    """
    keyed = os.environ.get("ETHEREUM_RPC_URL", "").strip()
    urls = [u.strip() for u in keyed.split(",") if u.strip()] if keyed else []
    urls += _PUBLIC_ETH_RPCS
    seen, out = set(), []
    for u in urls:
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


ETH_RPCS = _eth_rpcs()

# Sky's canonical on-chain registry. It exists precisely so integrators never hardcode an address
# governance might change — which is the failure mode that produced a superseded pip in config.
SKY_CHAINLOG = "0xdA0Ab1e0017DEbCd72Be8599041a2aa3bA7e740F"
# ** A FOURTH WRONG SELECTOR, FOUND 2026-09-23 BY WIDENING THE CHECK. ** list() was
# 0x63b0c6b0; keccak says 0x0f560cd7. That is the call that enumerates every ChainLog key so the
# registry key is READ rather than guessed — so the one check built to avoid guessing an address
# was itself calling a function that does not exist, and would have reported "UNREACHABLE".
#
# Three of these were found on 2026-09-23 by checking the three selector DICTS. This one survived
# because it is a bare module constant and the check did not look at those. It does now: every
# selector in this file is derived and compared, whatever shape it is declared in.
CHAINLOG_LIST = "0x0f560cd7"       # keccak("list()")[:4]
CHAINLOG_GET = "0x21f8a721"        # keccak("getAddress(bytes32)")[:4]
# keccak("receiver()")[:4] — SwapOnly exposes the address it sends bought SKY to.
# ** TWO OF THESE WERE WRONG, AND THE SYMPTOM WAS BLAMED ON A PROVIDER. ** Corrected 2026-09-23
# by _assert_selectors, which checks every one against keccak at import:
#     want()     was 0x1f1c827f, is 0x1f1fcd51
#     spotter()  was 0xf3701da2, is 0x2e77468d
# Those are EXACTLY the two calls the Sky flapper question recorded as failing while every other
# call in the same script answered — and the conclusion drawn was that llamarpc was unreliable
# and should not be tried first. A selector that matches no function on the contract is a
# sufficient explanation for a failure that is consistent, repeatable and confined to those two
# calls, which is what was observed. The endpoint ordering is left as it is (it costs nothing),
# but the diagnosis on the config entry is corrected.
SELECTORS = {"receiver()": "0xf7260d3e", "pair()": "0xa8aa1b31", "want()": "0x1f1fcd51",
             "pip()": "0xd741e2f9", "spotter()": "0x2e77468d"}
# ** THE flapper() SELECTOR WAS WRONG. ** Corrected 2026-09-23: keccak("flapper()")[:4] is
# 0x5ca0d723, not 0x5c94e4d2. The old value matches no function on the Splitter, so the call
# would have reverted or returned empty and the check would have read "UNREACHABLE" — a network
# answer to what was actually a typo. Every selector in this file is now machine-checked against
# keccak at import; see _assert_selectors below.
SELECTORS_SPLITTER = {"flapper()": "0x5ca0d723"}

# Sky's Splitter (ChainLog MCD_SPLIT), from config — defaulted so the two new checks below run
# without anyone having to remember to pass it.
SKY_SPLITTER = "0xBF7111F13386d23cb2Fba5A538107A73f6872bCF"
# A FLOOR FOR THE File SCAN, not an estimate of deployment. dss-flappers went live with the
# Smart Burn Engine in mid-2023; 17,000,000 is comfortably before that and cheap to scan past.
# Lower it rather than raise it if in doubt.
SKY_SPLITTER_FROM_BLOCK = 17_000_000

# ===== THE SPLITTER'S OWN PARAMETERS, AND ITS HISTORY. Added 2026-09-23. =====
# `burn` is the WAD share of each SBE cycle sent to the flapper (SKY buybacks) rather than to the
# reward farm. Sky's executive of 2026-08-13 set it to 55%, which reconciles exactly with the
# three-way Stage 2 allocation of 50% of NPS: 27.5/50 = 0.55 to buybacks, 22.5/50 = 0.45 to the
# LSSKY-USDS farm. A live read of 0.55e18 confirms that reading against the chain rather than
# against a reading of a proposal.
SELECTORS_SPLITTER_PARAMS = {"burn()": "0x44df8e70", "hop()": "0xb0b8579b"}
SPLITTER_BURN_EXPECTED_WAD = 0.55

# Aethir staking probe (aethir_staking_probe, below). Checked against keccak at import.
SELECTORS_AETHIR = {"token()": "0xfc0c546a", "supply()": "0x047fc9aa",
                    "totalATH()": "0x0d97beca", "totalDeposited()": "0xff50abdc",
                    "totalEscrowed()": "0xf9168231", "aethirStrategy()": "0x8d214897",
                    # the wrapper at 0x3f69… (DefiLlama's "Aethir staking"), 2026-09-24
                    "aethir()": "0xb8df02f7", "stAethir()": "0xfa56fc42", "veAethir()": "0x5fe36136",
                    # VeAethir itself (0x1b49f587…), and the ERC-4626-style accessors probed on
                    # it DEFENSIVELY even though its verified ABI (Keystone registry) lists none
                    # of them — a live call is what actually proves absence, not a downloaded ABI.
                    "owner()": "0x8da5cb5b", "asset()": "0x38d52e0f", "underlying()": "0x6f307dc3",
                    "totalAssets()": "0x01e1d114"}

# Splitter.file(bytes32 what, uint256 data) emits File(bytes32 indexed what, uint256 data).
# EVERY change to `burn` and `hop` since deployment is in these logs — which makes the pre-August
# split a matter of reading the chain rather than of finding a document nobody published.
FILE_TOPIC_UINT = "0xe986e40cc8c151830d4f61050f4fb2e4add8567caad2d5f5496f9158e91fe4c7"
WHAT_BURN = "0x6275726e" + "0" * 56      # bytes32("burn")
WHAT_HOP = "0x686f70" + "0" * 58         # bytes32("hop")

# Ether.fi's governance token and its staking contract. The open question is what sETHFI IS:
# a 1:1 receipt, or a share that compounds against ETHFI the way a vault share does. It decides
# what a gap between locked_tokens (shares) and locked_tokens_underlying (assets) MEANS, and the
# two answers point opposite ways — so it is read, not inferred from documentation.
ETHFI = "0xFe0c30065B384F05761f15d0CC899D4F9F9Cc0eB"
SETHFI = "0x86B5780b606940Eb59A062aA85a07959518c0161"
SEL_TOTAL_SUPPLY = "0x18160ddd"    # keccak("totalSupply()")[:4]
SEL_BALANCE_OF = "0x70a08231"      # keccak("balanceOf(address)")[:4]
SEL_DECIMALS = "0x313ce567"        # keccak("decimals()")[:4]
SEL_THRESHOLD = "0x42cde4e8"       # keccak("threshold()")[:4]
# R20 gate fix: the selectors fetch/aethir_chain.py (R20) and fetch/ef_wallets.py (R18) wrote by hand live here, where
# tests/test_adapters.py checks each against keccak (all three were right)
SEL_LOCKED_ADDRESS = "0xcbf9fe5f"  # keccak("locked(address)")[:4] — (int128 amount, uint256 end), Curve-style escrow
SEL_GET_DISTRIBUTION = "0x1d850ed6"   # keccak("getDistribution(address)")[:4] — Aethir's VestingWallet
SEL_SAFE_NONCE = "0xaffed0e0"      # keccak("nonce()")[:4] — a Safe's transaction count
# FREEZE round: the selector and event-topic prefix fetch/wm_stats.py and fetch/wm_chain.py (R37/R37b) wrote by hand
SEL_MINT_ADDRESS_UINT = "0x40c10f19"   # keccak("mint(address,uint256)")[:4] — the WMTX recovery minter's direct mints
TOPIC4_STAKED = "0x9e71bc8e"       # keccak("Staked(address,uint256)")[:4] — World Mobile Core's stake event, topic0 prefix
# veAERO (Aerodrome VotingEscrow) — the three reads the lock-duration proxy depends on.
# ** permanentLockBalance() WAS WRITTEN FROM MEMORY AS 0xa4d49d90 AND THAT IS WRONG. ** keccak
# says 0x4d01cb66. The fifth hand-written selector in this file to be wrong, and the first to be
# caught before it ran — because these are declared HERE, where _assert_selectors sees them,
# rather than beside the function that uses them.
SEL_VE_SUPPLY = "0x047fc9aa"       # keccak("supply()")[:4]
SEL_VE_PERMANENT = "0x4d01cb66"    # keccak("permanentLockBalance()")[:4]
SEL_VE_EPOCH = "0x900cf0cf"        # keccak("epoch()")[:4]
AERO_TOKEN = "0x940181a94A35A4569E4529A3CDfB74e38FD98631"
VEAERO = "0xeBf418Fe2512e7E6bd9b87a8F0f294aCDC67e6B4"
# Base, for the veAERO reads. Same shape as ETH_RPCS and the same preference rule: a keyed
# endpoint in BASE_RPC_URL goes first, the public ones stay behind it.
# R10.A2: base.llamarpc.com dropped (HTTP 525 on every try)
_PUBLIC_BASE_RPCS = ["https://base-rpc.publicnode.com", "https://mainnet.base.org"]
# R13.4 (Jake's 00bb8b2 seed, 2026-11-19): base-rpc.publicnode.com answers every PAST-block read with HTTP 403 "Archive
# requests require a personal token" — it is not asked for one (a read at a past block, a past block's receipts or
# header). It stays in the pool for reads at the head.
ARCHIVE_REFUSED_HOSTS = {"base": ("base-rpc.publicnode.com",)}
_PUBLIC_BASE_ARCHIVE_RPCS = ["https://mainnet.base.org", "https://base.drpc.org"]

# --- addresses for the three checks added 2026-09-17 -------------------------------------
SYRUP = "0x643C4E15d7d62Ad0aBeC4a9BD4b001aA3Ef52d66"           # Maple SYRUP token
MAPLE_DAO_MULTISIG = "0xd6d4Bcde6c816F17889f1Dd3000aF0261B03a196"
PENDLE = "0x808507121B80c02388fAd14726482e061B8da827"
SPENDLE = "0x999999999991E178D52Cd95AFd4b00d066664144"
UNI_FIRE_PIT = "0x0D5Cd355e2aBEB8fb1552F56c965B867346d6721"


def _assert_selectors() -> None:
    """Every four-byte selector in this file, checked against keccak at import.

    ** ONE OF THEM WAS WRONG AND THE FAILURE LOOKED LIKE A NETWORK PROBLEM. ** flapper() was
    0x5c94e4d2, which matches no function on the Splitter, so the call returned nothing and the
    check printed "UNREACHABLE" — a network answer to a typo. A selector is the one thing in this
    script that can be verified without a network, so it is.

    SKIPPED SILENTLY IF NO KECCAK IS INSTALLED. This script is meant to run on someone else's
    machine with nothing but `requests`; refusing to start because a hashing library is missing
    would cost more than the check is worth.
    """
    try:
        from eth_utils import keccak                       # noqa: PLC0415
    except ImportError:
        try:
            from Crypto.Hash import keccak as _k           # noqa: PLC0415

            def keccak(text=b""):
                h = _k.new(digest_bits=256)
                h.update(text)
                return h.digest()
        except ImportError:
            return
    # ** EVERY SELECTOR IN THE FILE, WHATEVER SHAPE IT IS DECLARED IN. ** The first version of
    # this checked the three DICTS only, and a fourth wrong selector survived it — list(), a bare
    # module constant. Bare constants are named here explicitly rather than discovered, so adding
    # one and forgetting to register it is a visible omission and not a silent gap.
    tables = [SELECTORS, SELECTORS_SPLITTER, SELECTORS_SPLITTER_PARAMS, SELECTORS_AETHIR,
              {"list()": CHAINLOG_LIST, "getAddress(bytes32)": CHAINLOG_GET,
               "totalSupply()": SEL_TOTAL_SUPPLY, "balanceOf(address)": SEL_BALANCE_OF,
               "decimals()": SEL_DECIMALS, "threshold()": SEL_THRESHOLD,
               # ** A FIFTH WRONG SELECTOR, CAUGHT BEFORE IT RAN. ** permanentLockBalance() was
               # written from memory as 0xa4d49d90; keccak says 0x4d01cb66. Registering these
               # here is what turned that into a one-line correction instead of another
               # "UNREACHABLE" that reads as a network fault.
               "supply()": SEL_VE_SUPPLY, "permanentLockBalance()": SEL_VE_PERMANENT,
               "epoch()": SEL_VE_EPOCH}]
    wrong = []
    for table in tables:
        for sig, sel in table.items():
            want = "0x" + keccak(sig.encode()).hex()[:8]
            if want != sel:
                wrong.append(f"{sig}: file has {sel}, keccak says {want}")
    # AND THE EVENT TOPIC, which is a full 32 bytes rather than four and would not be caught by
    # the loop above. Same class of typo, same cost: a wrong topic matches nothing and reads as
    # "no events found", which is indistinguishable from "the parameter never changed".
    want_topic = "0x" + keccak(b"File(bytes32,uint256)").hex()
    if want_topic != FILE_TOPIC_UINT:
        wrong.append(f"File(bytes32,uint256): file has {FILE_TOPIC_UINT}, keccak says {want_topic}")
    if wrong:
        raise SystemExit("SELECTOR MISMATCH — fix these before running:\n  "
                         + "\n  ".join(wrong))


_assert_selectors()


def head(title: str):
    print(f"\n{'=' * 78}\n{title}\n{'=' * 78}")


# R13.4 (Jake's 00bb8b2 seed, 2026-11-19: "Alchemy returned 429"): A KEYED ALCHEMY ENDPOINT IS PACED TO ITS PLAN. Alchemy
# meters compute units a second, and one eth_getBlockReceipts costs a whole second's allowance of the free plan — the
# seed's block-receipt reads, sent back to back, were refused and fell to the public endpoints. Each request to an
# alchemy.com host now waits until the units of the requests before it have been earned back (ALCHEMY_CU_PER_SECOND,
# default 330 — at or under every plan's allowance; set it in .env to the plan's own figure to go faster). The unit
# costs are Alchemy's published ones for the methods this file sends; an unlisted method is charged as an eth_call.
ALCHEMY_CU = {"eth_getBlockReceipts": 500, "eth_getLogs": 75, "eth_call": 26, "eth_getCode": 26, "eth_getBalance": 26,
              "eth_getBlockByNumber": 20, "eth_getTransactionReceipt": 20, "eth_blockNumber": 10, "eth_chainId": 0}
ALCHEMY_CU_DEFAULT = 26
_ALCHEMY_NEXT: dict = {}                  # host -> the monotonic time its next request may leave


def alchemy_cu_per_second() -> float:
    try:
        v = float(os.environ.get("ALCHEMY_CU_PER_SECOND", "") or 330)
    except ValueError:
        v = 330.0
    return max(v, 1.0)


def _alchemy_pace(url: str, method: str, clock=None, nap=None) -> float:
    """Wait (if needed) before a request to a keyed Alchemy host, then book the request's compute units. Returns the
    seconds waited. Other hosts: 0, nothing booked."""
    import time as _t                                      # noqa: PLC0415
    host = urlparse(url).hostname or ""
    if not host.endswith("alchemy.com"):
        return 0.0
    clock = clock or _t.monotonic
    now = clock()
    due = _ALCHEMY_NEXT.get(host, now)
    wait = max(due - now, 0.0)
    if wait > 0:
        (nap or _nap)(wait, f"{method} via {host} (paced to {alchemy_cu_per_second():g} compute units a second)")
    cost = ALCHEMY_CU.get(method, ALCHEMY_CU_DEFAULT)
    _ALCHEMY_NEXT[host] = max(due, now) + cost / alchemy_cu_per_second()
    return wait


def rpc(url: str, method: str, params=None):
    _alchemy_pace(url, method)
    r = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or []},
                      timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def eth_block_number(chain: str = "ethereum"):
    """The current block, so a pair of reads can be pinned to ONE state rather than two."""
    for url in _rpcs_for(chain):
        try:
            j = rpc(url, "eth_blockNumber")
            if "result" in j:
                return j["result"], url
        except Exception:  # noqa: BLE001
            continue
    return None, None


def is_archive_request(method: str, params) -> bool:
    """A JSON-RPC request that needs a PAST block: an eth_call / balance / code read whose block tag is not a head tag,
    any block's receipts, or a block header by number."""
    head = ("latest", "pending", "safe", "finalized", None)
    p = list(params or [])
    if method == "eth_getBlockReceipts":
        return True
    if method == "eth_getBlockByNumber":
        return bool(p) and p[0] not in head
    if method in ("eth_call", "eth_getBalance", "eth_getCode", "eth_getStorageAt", "eth_getTransactionCount"):
        return bool(p) and isinstance(p[-1], str) and p[-1] not in head
    return False


def _rpcs_archive(chain: str) -> list:
    """The endpoint list for a read at a PAST block: _rpcs_for(chain) with every host known to refuse those
    (ARCHIVE_REFUSED_HOSTS) replaced, where it stood, by the chain's public archive hosts. A list holding no such host
    is returned as it is."""
    urls = _rpcs_for(chain)
    bad = ARCHIVE_REFUSED_HOSTS.get(chain) or ()
    if not any((urlparse(u).hostname or "") in bad for u in urls):
        return urls
    out = []
    for u in urls:
        for x in (_PUBLIC_BASE_ARCHIVE_RPCS if (urlparse(u).hostname or "") in bad else [u]):
            if x not in out:
                out.append(x)
    return out


def _rpcs_for(chain: str) -> list:
    """The endpoint list for a chain, keyed endpoint first. Ethereum and Base only.

    ** ADDED BECAUSE A BASE CONTRACT WAS ABOUT TO BE CALLED AGAINST ETHEREUM RPCs. ** Every
    helper here was Ethereum-only, and the veAERO reads are on Base — which would have returned
    "no code at address" or silence, and read as the contract being wrong rather than the
    endpoint. The chain is now named at the call site.
    """
    if chain == "base":
        keyed = os.environ.get("BASE_RPC_URL", "").strip()
        urls = [u.strip() for u in keyed.split(",") if u.strip()] if keyed else []
        # THE ONE ALCHEMY KEY TOO (Round G5 item 8b: the Foundation buyback window read only BASE_RPC_URL; with
        # ALCHEMY_API_KEY set and BASE_RPC_URL unset it fell to the public RPCs, which cannot serve its receipts)
        if not urls and os.environ.get("ALCHEMY_API_KEY", "").strip():
            urls.append(f"https://base-mainnet.g.alchemy.com/v2/{os.environ['ALCHEMY_API_KEY'].strip()}")
        urls += _PUBLIC_BASE_RPCS
        seen, out = set(), []
        for u in urls:
            if u not in seen:
                seen.add(u)
                out.append(u)
        return out
    if chain != "ethereum":
        # ARBITRUM AND POLYGON (2026-09-24): the pipeline's own list, keyed endpoint first, so the
        # probe and the run read through the same endpoints. Imported lazily — this script is
        # otherwise standalone.
        try:
            from fetch.chain import rpc_endpoints        # noqa: PLC0415
            return rpc_endpoints(chain)
        except Exception:  # noqa: BLE001
            return []
    return ETH_RPCS


def eth_call(to: str, selector: str, block: str = "latest", chain: str = "ethereum"):
    """Try each endpoint until one answers. Returns (result_hex, endpoint) or (None, error).

    `block` pins the read. Two calls at "latest" can straddle a block boundary, which for a
    ratio of two figures is the difference between a measurement and a coincidence.
    """
    errors = []
    arch = chain in ARCHIVE_REFUSED_HOSTS and block not in ("latest", "pending", "safe", "finalized")
    for url in (_rpcs_archive(chain) if arch else _rpcs_for(chain)):
        try:
            j = rpc(url, "eth_call", [{"to": to, "data": selector}, block])
            if "result" in j:
                # "0x" IS NO VALUE (no code there, a revert, or a missing function) — never an int of 0, never a
                # crash (Jake's probes 2026-10-06 18:21). Logged with the call and address.
                if str(j["result"]).strip() in ("", "0x", "0X"):
                    print(f"    eth_call {selector[:10]} on {to} at {block} returned 0x (no value)")
                    return None, f"{to}: {selector[:10]} returned 0x (no code, a revert, or no such function)"
                return j["result"], url
            errors.append(f"{_rpc_host(url)}: {j.get('error')}")
        except Exception as e:  # noqa: BLE001
            errors.append(f"{_rpc_host(url)}: {e}")
    return None, "; ".join(errors)


def as_address(word: str | None) -> str | None:
    if not word or len(word) < 42:
        return None
    body = word[2:] if word.startswith("0x") else word
    return "0x" + body[-40:]


def _decode_bytes32_array(word: str) -> list[str]:
    """ABI-decode a bytes32[] return value into readable key names."""
    raw = word[2:] if word.startswith("0x") else word
    if len(raw) < 128:
        return []
    count = int(raw[64:128], 16)
    keys = []
    for i in range(count):
        chunk = raw[128 + i * 64: 128 + (i + 1) * 64]
        if len(chunk) < 64:
            break
        keys.append(bytes.fromhex(chunk).rstrip(b"\x00").decode("utf-8", "replace"))
    return keys


def sky_chainlog():
    """Resolve Sky's live contracts from the registry rather than from a historical vote.

    The registry is the answer to the whole class of problem that has bitten this project twice:
    an address read from a 2024 executive vote was superseded (pip), and the Splitter's current
    flapper could not be checked at all because nothing on file named the Splitter. list() is
    called FIRST and printed in full, because guessing the registered key blind is the same
    mistake one level up — it may not be "MCD_SPLIT".
    """
    head("SKY CHAINLOG — the canonical registry. Every live Sky address, from Sky itself.")
    word, src = eth_call(SKY_CHAINLOG, CHAINLOG_LIST)
    if word is None:
        print(f"  list() UNREACHABLE  {src[:150]}")
        return
    keys = _decode_bytes32_array(word)
    print(f"  list() returned {len(keys)} registered key(s):\n")
    for i in range(0, len(keys), 4):
        print("    " + "  ".join(k.ljust(26) for k in keys[i:i + 4]))

    # Anything that could plausibly BE the splitter or the flapper. Printed, never auto-chosen.
    interesting = [k for k in keys
                   if any(t in k.upper() for t in ("SPLIT", "FLAP", "BURN", "VOW", "PAUSE", "SKY"))]
    print(f"\n  Candidates worth resolving ({len(interesting)}):")
    for key in interesting:
        padded = key.encode("utf-8").ljust(32, b"\x00").hex()
        got, _ = eth_call(SKY_CHAINLOG, CHAINLOG_GET + padded)
        addr = as_address(got)
        flag = ""
        if addr and addr.lower() == SKY_FLAPPER.lower():
            flag = "   <-- MATCHES the 2024 vote's flapper"
        print(f"    {key.ljust(26)} {addr}{flag}")
    print("\n  PASTE BACK the whole list. The key naming the Splitter tells us which flapper is")
    print("  live; if its flapper is not 0x374D9c3d..., the LP question reopens and every Sky")
    print("  check needs re-running against the new one.")


def sky_splitter(splitter: str | None):
    """Which flapper is the SPLITTER actually pointing at RIGHT NOW?

    Reading the flapper's own parameters says what THAT contract is configured to do. It does not
    say the Splitter still uses it — SBEBeam lets facilitators re-point the splitter, and if it now
    points at FlapperUniV2 rather than FlapperUniV2SwapOnly, the LP-position question reopens.
    """
    head("SKY — which flapper is the SPLITTER pointing at? (the question the flapper read cannot answer)")
    if not splitter:
        print("  SKIPPED — the Splitter's address is not on file and is NOT guessed here.")
        print("  Supply it and re-run:  python check_offline_items.py --splitter 0x...")
        print("  It is the contract the Smart Burn Engine's surplus flows through; Sky's own")
        print("  governance material or the dss-flappers deployment list names it.")
        return
    word, src = eth_call(splitter, SELECTORS_SPLITTER["flapper()"])
    if word is None:
        print(f"  flapper()   UNREACHABLE  {src[:110]}")
        return
    live = as_address(word)
    print(f"  splitter    {splitter}")
    print(f"  flapper()   {live}")
    expected = SKY_FLAPPER.lower()
    if live and live.lower() == expected:
        print("  MATCHES the 2024 executive vote — FlapperUniV2SwapOnly is still active, and the")
        print("  retired LP-position concern stays retired.")
    else:
        print("  *** DOES NOT MATCH the 2024 vote's 0x374D9c3d... ***")
        print("  The splitter has been re-pointed. Report this back: if the live flapper is a")
        print("  FlapperUniV2 rather than SwapOnly, the LP question reopens and Sky's archetype")
        print("  needs looking at again.")


def explorer_logs(chain_id: int, address: str, topics: list, from_block: int = 0,
                 to_block="latest"):
    """(logs, detail) via fetch/explorer.py — Etherscan V2 / Blockscout, paged by record count.

    ** THE RPC RANGE CAP DOES NOT APPLY HERE, which is why the two log checks below try this
    first. ** Needs ETHERSCAN_API_KEY or BLOCKSCOUT_API_KEY in .env; returns (None, why) without
    one, and the caller falls back to eth_getLogs. Logs come back with INT blockNumber/timeStamp.
    """
    try:
        from dotenv import load_dotenv                    # noqa: PLC0415
        load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
    except ImportError:
        pass
    try:
        from fetch.explorer import ExplorerLogs, ExplorerRefused   # noqa: PLC0415
    except ImportError as e:
        return None, f"fetch.explorer not importable: {e}"
    ex = ExplorerLogs()
    if not ex.configured(chain_id):
        import config                                      # noqa: PLC0415
        if not config.explorer_order(chain_id):            # Base (8453): Blockscout PRO 402s, no free route (2026-10-09)
            return None, f"no free explorer log route for chain {chain_id} (config.EXPLORER_LOG_ROUTES)"
        return None, "no explorer key in .env for this chain"
    try:
        logs, meta = ex.get_logs(chain_id, address, topics, from_block, to_block)
    except ExplorerRefused as e:
        return None, f"explorers refused: {e}"
    return logs, (f"{len(logs)} log(s), served by {meta['explorer']} in {meta['requests']} "
                  f"request(s)" + (f" after: {'; '.join(meta['refused'])}" if meta["refused"] else ""))


def eth_get_logs(address: str, topics: list, from_block: int, to_block: int, chunk: int = 50_000,
                 chain: str = "ethereum", min_chunk: int = 1_000):
    """Every matching log between two blocks, chunked, trying each endpoint.

    CHUNKED BECAUSE PUBLIC ENDPOINTS CAP THE RANGE, and NARROWING on the server's own complaint
    rather than blind-retrying: a range refusal is answered by halving, anything else moves to
    the next endpoint. Same discipline as fetch/chain.py, kept simple because this script is a
    one-shot and not part of a run.
    """
    out, block = [], from_block
    while block <= to_block:
        upper = min(block + chunk - 1, to_block)
        got, errors = None, []
        for url in _rpcs_for(chain):
            try:
                j = rpc(url, "eth_getLogs", [{"address": address, "topics": topics,
                                              "fromBlock": hex(block), "toBlock": hex(upper)}])
                if "result" in j:
                    got = j["result"]
                    break
                errors.append(f"{_rpc_host(url)}: {j.get('error')}")
            except Exception as e:  # noqa: BLE001
                errors.append(f"{_rpc_host(url)}: {e}")
        if got is None:
            joined = "; ".join(errors).lower()
            if chunk > min_chunk and any(w in joined for w in
                                         ("range", "too many", "limit", "response size", "timeout")):
                chunk //= 2
                continue
            return None, "; ".join(errors)[:400]
        out.extend(got)
        block = upper + 1
    return out, f"{len(out)} log(s) over blocks {from_block:,}-{to_block:,}"


def block_time(block_hex: str) -> str:
    """UTC date of a block, so a parameter change is dated rather than merely ordered."""
    import datetime as dt
    for url in ETH_RPCS:
        try:
            j = rpc(url, "eth_getBlockByNumber", [block_hex, False])
            ts = (j.get("result") or {}).get("timestamp")
            if ts:
                return dt.datetime.fromtimestamp(int(ts, 16), dt.timezone.utc).strftime("%Y-%m-%d")
        except Exception:  # noqa: BLE001
            continue
    return "?"


def sky_splitter_params(splitter: str | None):
    """Does the Splitter's own `burn` parameter read 0.55e18, as the 2026-08-13 executive says?

    ** THE 55/45 WAS READ AS A BURN/STAKER SPLIT AND IT IS NOT ONE. ** It is THIS parameter: the
    share of each SBE cycle sent to the flapper for SKY buybacks rather than to the reward farm.
    The corrected reading reconciles it with the three-way Stage 2 allocation of 50% of NPS —
    27.5/50 = 0.55 to buybacks (22.5 staking + 5.0 burn), 22.5/50 = 0.45 to the LSSKY-USDS farm.

    So this read is the one thing that can tell the corrected reading from the rejected one
    against the chain rather than against somebody's reading of a proposal. 0.55e18 confirms it;
    anything else means the executive was not applied as understood and the whole Stage 2
    arithmetic goes back to the start.
    """
    head("SKY — does the Splitter's burn parameter read 0.55e18? (the 55/45, on-chain)")
    if not splitter:
        print("  SKIPPED — the Splitter's address is not on file and is NOT guessed here.")
        return
    for name, sel in SELECTORS_SPLITTER_PARAMS.items():
        word, src = eth_call(splitter, sel)
        if word is None:
            print(f"  {name:<8} UNREACHABLE  {src[:110]}")
            continue
        raw = int(word, 16)
        if name == "burn()":
            wad = raw / 1e18
            verdict = ("MATCHES the 2026-08-13 executive — 55% of each SBE cycle to SKY buybacks"
                       if abs(wad - SPLITTER_BURN_EXPECTED_WAD) < 1e-9 else
                       "*** DOES NOT MATCH the expected 0.55 ***")
            print(f"  burn()   {raw} = {wad:.6f} WAD   {verdict}")
            if abs(wad - SPLITTER_BURN_EXPECTED_WAD) >= 1e-9:
                print("  PASTE BACK the figure. Do NOT adjust config to whatever it reads without")
                print("  finding the executive that changed it — an unexplained parameter is a")
                print("  question, not a new constant.")
        else:
            print(f"  hop()    {raw} seconds ({raw / 3600:.2f} hours between kicks)")


def sky_splitter_history(splitter: str | None, from_block: int):
    """The dated history of `burn` and `hop`, rebuilt from the Splitter's own File events.

    ** THE PRE-AUGUST SPLIT WAS BEING TREATED AS AN UNDOCUMENTED FACT. ** It is not undocumented;
    it is just not in prose. Every change to the parameter emitted File(what, data), so the whole
    history is on chain, dated by block timestamp — a PRIMARY source, and a better one than a
    governance post, because it is what the contract actually did rather than what a proposal
    said it would do.

    Layer 1 (the share of surplus reaching the Splitter at all) is separately known: 75% ->
    7.5% interim in April 2026 -> Stage 2 from 2026-08-13. This rebuilds LAYER 2, the Splitter's
    own division of what reaches it.
    """
    head("SKY — the Splitter's parameter history, from its own File events")
    if not splitter:
        print("  SKIPPED — the Splitter's address is not on file and is NOT guessed here.")
        return
    # THE EXPLORER FIRST (2026-09-24): the RPC route is capped at 10 blocks per request on
    # Alchemy's free tier, which is what left this history unread. Rows are normalised to
    # (block, name, raw, date) either way.
    ex_logs, ex_detail = explorer_logs(1, splitter, [FILE_TOPIC_UINT], from_block)
    if ex_logs is not None:
        print(f"  {ex_detail}")
        if not ex_logs:
            print("  NO File EVENTS from the explorer. Same caution as below: a scan that began")
            print("  after every change is not a history.")
            return
        rows = []
        for lg in ex_logs:
            topics = lg.get("topics") or []
            if len(topics) < 2:
                continue
            what = topics[1].lower()
            name = ("burn" if what == WHAT_BURN else "hop" if what == WHAT_HOP else what)
            rows.append((lg["blockNumber"], name, _hexint(lg.get("data")),
                         time.strftime("%Y-%m-%d", time.gmtime(lg["timeStamp"]))))
        _print_splitter_rows(sorted(rows))
        return
    print(f"  explorer route unavailable ({ex_detail}) — trying RPC eth_getLogs")
    head_hex, _ = eth_block_number()
    if not head_hex:
        print("  UNREACHABLE — no endpoint answered eth_blockNumber.")
        return
    logs, detail = eth_get_logs(splitter, [FILE_TOPIC_UINT], from_block, int(head_hex, 16))
    if logs is None:
        print(f"  eth_getLogs UNREACHABLE  {detail}")
        print("  If every endpoint refused the METHOD (403/unsupported), the remedy is an")
        print("  endpoint that serves logs, not a narrower range.")
        return
    print(f"  {detail}")
    if not logs:
        print("  NO File EVENTS in range. Either the scan began after every change, or the")
        print("  parameter has never been filed. Those are different facts: re-run with a")
        print("  --splitter-from-block at or before the Splitter's deployment before concluding")
        print("  anything. A history that starts too late is not a shorter history, it is a")
        print("  wrong one.")
        return
    rows = []
    for lg in logs:
        topics = lg.get("topics") or []
        if len(topics) < 2:
            continue
        what = topics[1].lower()
        name = ("burn" if what == WHAT_BURN else "hop" if what == WHAT_HOP else what)
        raw = _hexint(lg.get("data"))
        rows.append((int(lg["blockNumber"], 16), name, raw, block_time(lg["blockNumber"])))
    _print_splitter_rows(sorted(rows))


def _print_splitter_rows(rows: list) -> None:
    """The File-event table, one row per parameter change: (block, name, raw, date)."""
    print(f"\n  {'block':>10}  {'date':<12} {'what':<8} {'raw':>22}  reading")
    for blk, name, raw, when in rows:
        reading = (f"{raw / 1e18:.6f} WAD = {raw / 1e16:.2f}% to buybacks" if name == "burn"
                   else f"{raw} s = {raw / 3600:.2f} h" if name == "hop" else "")
        print(f"  {blk:>10,}  {when:<12} {name:<8} {raw:>22}  {reading}")
    print("\n  LAYER 2 ONLY. This is the Splitter's own division of what reaches it; the April")
    print("  2026 LAYER 1 change (the share of surplus reaching the Splitter at all) is not a")
    print("  Splitter parameter and is not in these events.")
    print("\n  PASTE BACK the whole table. Each row is one dated period boundary for Sky's")
    print("  fee_split.history LAYER 2 — and the pre-2026-08-13 periods stop being 'unconfirmed'")
    print("  the moment this table exists. Do NOT fill a period from the period after it.")


def morpho_blue_api():
    """Does Morpho's own GraphQL API answer, and DOES ITS SUM MEAN WHAT WE THINK IT MEANS?

    ** THE FIRST RUN CAME BACK WITH A NUMBER THAT CANNOT BE SUPPLY. ** 7,868 markets summing to
    $39.47bn supplied against $38.73bn borrowed is 98.1% aggregate utilisation. No lending
    protocol runs at 98%: at that level borrowers cannot be liquidated and lenders cannot
    withdraw, which is the definition of the thing every risk parameter exists to prevent. The
    first page alone read 96.3%, so it is not one outlier market — it is the population.

    ** SO THE ROUTE STAYS UNCONFIRMED UNTIL THE SUM IS EXPLAINED, NOT UNTIL IT IS FETCHED. **
    Confirming it on the grounds that both fields are present would swap a KNOWN bias
    (DefiLlama's collateral-inflated denominator, which reads too LOW) for an unknown one that
    reads too high, and the second is worse precisely because nothing on the label warns of it.

    THE LEADING HYPOTHESIS, and what this probe now measures:

      MORPHO BLUE IS PERMISSIONLESS. Anyone can create a market with any oracle, and the api
      lists every one of them. A market whose loan asset is a worthless token with a fabricated
      oracle price contributes an arbitrary supplyAssetsUsd, and because the creator lends to
      themselves it contributes almost exactly the same borrowAssetsUsd — which is what drags an
      aggregate to 98%. Real markets hold idle liquidity; a self-dealt one does not.

      ** DEFILLAMA FILTERS EXACTLY THIS, AND THE FILTER IS THE EVIDENCE. ** From their own
      utils/scripts/findInsolventMarkets.js, read 2026-09-23:

        const API_MIN_USD = 1000
        const contradictsMarket = (m) => m.listed === true && !redTypes(m).length ...
        const queuesMarket = (m) => usdOf(m.badDebt) > API_MIN_USD
                                    && !!m.state && m.state.supplyAssetsUsd > API_MIN_USD

      `listed` is a real field on Market and they gate on it being TRUE, with a $1,000 floor
      beside it. They do not trust the unfiltered population either.

    The other two candidates are measured here too rather than argued about:
      (b) DOUBLE COUNTING VAULT AND MARKET — a MetaMorpho vault's deposits sit IN the markets it
          allocates to, so summing vaults and markets together counts them twice. This probe sums
          MARKETS ONLY, so if the total is still 8x TVL that candidate is dead.
      (c) THE SAME MARKET ON SEVERAL CHAINS — measured by grouping on marketId across chain ids.

    THE CROSS-CHECK IS THE DECIDER. DefiLlama's morpho-blue TVL is the same quantity by a
    different route. Order-of-magnitude agreement means supplyAssetsUsd is total supplied;
    an 8x gap means it is not, whatever it is called.
    """
    head("MORPHO — what IS the blue-api sum? (98.1% utilisation is not a lending protocol)")
    url = "https://blue-api.morpho.org/graphql"
    q = ("query($c:[Int!],$skip:Int!,$first:Int!){ markets(first:$first, skip:$skip, "
         "where:{chainId_in:$c}){ pageInfo{countTotal} items{ marketId chain{id} listed "
         "loanAsset{symbol} collateralAsset{symbol} "
         "state{ supplyAssetsUsd borrowAssetsUsd } } } }")
    try:
        chains = requests.post(url, json={"query": "{ chains { id } }"}, timeout=TIMEOUT).json()
    except Exception as e:  # noqa: BLE001
        print(f"  UNREACHABLE  {e}")
        print("  Leave Morpho lending_api.status as 'unconfirmed'. The DefiLlama route stays,")
        print("  with its bias on the label — that is the correct state, not a fallback.")
        return
    ids = [c["id"] for c in ((chains.get("data") or {}).get("chains") or [])]
    print(f"  chains       {len(ids)}: {ids[:14]}")
    if not ids:
        print(f"  *** no chains returned. Response keys: {sorted(chains)} ***")
        return

    # ===== EVERY MARKET, NOT ONE PAGE. ** A DISTRIBUTION CANNOT BE READ OFF 50 ROWS. ** The
    # question is what share of $39.47bn sits in how few markets, and a first page ordered by
    # whatever the api defaults to answers that with a number that is not the population's.
    items, total = [], None
    for skip in range(0, 40_000, 1_000):
        try:
            page = requests.post(url, json={"query": q,
                                            "variables": {"c": ids, "skip": skip, "first": 1000}},
                                 timeout=TIMEOUT).json()
        except Exception as e:  # noqa: BLE001
            print(f"  markets query FAILED at skip={skip}  {e}")
            return
        if page.get("errors"):
            # ** A GraphQL ERROR IS A 200. ** The transport succeeded and the query did not, and
            # a field name that does not exist is reported here rather than as a missing value.
            print(f"  *** GraphQL errors — most likely a FIELD NAME: {page['errors']} ***")
            print("  If it names borrowAssetsUsd, find the right spelling and put it in Morpho's")
            print("  lending_api.borrow_field. If it names `listed`, say so — the whole")
            print("  filtered-population reading below depends on that field existing.")
            return
        node = ((page.get("data") or {}).get("markets") or {})
        got = node.get("items") or []
        total = (node.get("pageInfo") or {}).get("countTotal") or total
        items.extend(got)
        if not got or (total and len(items) >= total):
            break
    print(f"  markets      {len(items)} of {total} returned")
    if not items:
        print("  *** no market items. Nothing to confirm. ***")
        return

    def st(i, k):
        v = (i.get("state") or {}).get(k)
        return float(v) if isinstance(v, (int, float)) else None

    # ---- (0) field presence, over the WHOLE population rather than one page.
    have_supply = sum(1 for i in items if st(i, "supplyAssetsUsd") is not None)
    have_borrow = sum(1 for i in items if st(i, "borrowAssetsUsd") is not None)
    print(f"\n  FIELD PRESENCE (all {len(items)} markets)")
    print(f"    supplyAssetsUsd  {have_supply}/{len(items)}")
    print(f"    borrowAssetsUsd  {have_borrow}/{len(items)}"
          + ("" if have_borrow == len(items) else "   <-- THE PARTIAL-FIELD PROBLEM"))
    # ** A MISSING BORROW FIELD IS NOT A ZERO. ** 8 of the first 50 had none. Summing them as 0
    # understates borrowing; dropping the market understates supply. Which of the two is right
    # depends on why it is absent, and that is not knowable from the absence itself.
    missing_supply_of_missing_borrow = sum(
        1 for i in items if st(i, "borrowAssetsUsd") is None and st(i, "supplyAssetsUsd"))
    if have_borrow < len(items):
        print(f"    of the {len(items) - have_borrow} with no borrow field, "
              f"{missing_supply_of_missing_borrow} DO carry a supply figure — so they are not "
              f"simply empty markets, and neither treating them as 0 nor dropping them is safe.")

    def report(label, rows):
        sup = sum(st(i, "supplyAssetsUsd") or 0 for i in rows)
        bor = sum(st(i, "borrowAssetsUsd") or 0 for i in rows)
        u = f"{bor / sup:7.4f}" if sup else "    n/a"
        print(f"    {label:<34} {len(rows):>6} mkts  supply ${sup:>18,.0f}  "
              f"borrow ${bor:>18,.0f}  util {u}")
        return sup, bor

    # ---- (1) THE FILTERS DEFILLAMA ITSELF APPLIES. If the unfiltered total is 39bn and the
    # listed total is a few bn at a believable utilisation, the question is answered.
    print(f"\n  POPULATION vs THE FILTERS DEFILLAMA APPLIES (listed === true, $1,000 floor)")
    all_sup, _ = report("ALL markets (what we summed)", items)
    listed = [i for i in items if i.get("listed") is True]
    unlisted = [i for i in items if i.get("listed") is not True]
    report("listed === true", listed)
    report("NOT listed", unlisted)
    big = [i for i in items if (st(i, "supplyAssetsUsd") or 0) > 1000]
    report("supply > $1,000 (API_MIN_USD)", big)
    report("listed AND supply > $1,000", [i for i in listed if (st(i, "supplyAssetsUsd") or 0) > 1000])

    # ---- (2) THE CONCENTRATION. A handful of markets carrying most of $39bn with borrow==supply
    # to four decimals is a self-dealt position, not a lending market.
    ranked = sorted(items, key=lambda i: st(i, "supplyAssetsUsd") or 0, reverse=True)
    print(f"\n  TOP 12 BY SUPPLY — look for borrow == supply and for assets nobody has heard of")
    for i in ranked[:12]:
        sup, bor = st(i, "supplyAssetsUsd") or 0, st(i, "borrowAssetsUsd")
        pair = (f"{((i.get('collateralAsset') or {}).get('symbol') or '?')}"
                f"/{((i.get('loanAsset') or {}).get('symbol') or '?')}")
        shown = f"${bor:,.0f}" if bor is not None else "ABSENT"
        print(f"    {pair:<24} chain {str((i.get('chain') or {}).get('id')):<7} "
              f"listed={str(i.get('listed')):<5} supply ${sup:>16,.0f}  "
              f"borrow {shown:>17}  "
              f"{(bor / sup) if (bor and sup) else 0:6.4f}  "
              f"{(sup / all_sup * 100) if all_sup else 0:5.2f}% of total")
    for n in (10, 50, 200):
        share = sum(st(i, "supplyAssetsUsd") or 0 for i in ranked[:n])
        print(f"    top {n:<4} carry ${share:>18,.0f}  "
              f"({(share / all_sup * 100) if all_sup else 0:5.1f}% of the total)")

    # ---- (3) CANDIDATE (c): THE SAME MARKET COUNTED ON SEVERAL CHAINS.
    per_chain, by_id = {}, {}
    for i in items:
        cid = (i.get("chain") or {}).get("id")
        per_chain.setdefault(cid, []).append(i)
        by_id.setdefault(i.get("marketId"), set()).add(cid)
    dupes = {k: v for k, v in by_id.items() if len(v) > 1}
    print(f"\n  PER CHAIN")
    for cid, rows in sorted(per_chain.items(), key=lambda kv: -sum(
            st(i, 'supplyAssetsUsd') or 0 for i in kv[1]))[:10]:
        report(f"chain {cid}", rows)
    print(f"    marketIds appearing on more than one chain: {len(dupes)}")
    if not dupes:
        print("    -> CANDIDATE (c) IS DEAD. Nothing is counted twice across chains.")

    # ---- (4) THE CROSS-CHECK THAT DECIDES IT. Same quantity, different route.
    print(f"\n  CROSS-CHECK against DefiLlama morpho-blue TVL (the same quantity, other route)")
    try:
        tv = requests.get("https://api.llama.fi/protocol/morpho-blue", timeout=TIMEOUT).json()
        cur = tv.get("currentChainTvls") or {}
        llama = sum(float(v) for k, v in cur.items()
                    if isinstance(v, (int, float)) and "-" not in k)
        print(f"    DefiLlama morpho-blue TVL  ${llama:,.0f}")
        print(f"    blue-api supplyAssetsUsd   ${all_sup:,.0f}")
        if llama:
            r = all_sup / llama
            print(f"    ratio                       {r:.2f}x")
            # ** NOTE WHICH DIRECTION EACH BIAS RUNS. ** DefiLlama's morpho-blue tvl COUNTS
            # COLLATERAL as well as the loan token, so it is if anything the LARGER of the two
            # honest measures. A blue-api sum several times LARGER than that cannot be explained
            # by a difference of definition in the direction that would excuse it.
            if r > 3:
                print("    -> supplyAssetsUsd IS NOT TOTAL SUPPLIED as we read it. And note the")
                print("       direction: llama's tvl already includes COLLATERAL, so it is the")
                print("       more generous measure. Being several times larger than the")
                print("       generous one leaves no definitional excuse. Compare against the")
                print("       listed-only line above — if THAT is the same order as llama, the")
                print("       answer is the unlisted spam markets and the route needs the filter.")
            elif r > 1.5:
                print("    -> same order, but not the same number. Find the difference before")
                print("       confirming; do not average them.")
            else:
                print("    -> SAME ORDER. Candidate 'supplyAssetsUsd excludes idle liquidity' is")
                print("       then unlikely, and the 98% needs another explanation.")
    except Exception as e:  # noqa: BLE001
        print(f"    UNREACHABLE — {e}")
        print("    Without this the sum is unexplained, so the route stays unconfirmed.")

    print("\n  ANSWERED 2026-09-23 — THIS PROBE SETTLED IT. Re-run it to re-check, not to decide.")
    print("  The answer was the PERMISSIONLESS TAIL: 651 listed markets at $5.87bn and 0.8802,")
    print("  against 7,217 unlisted at $33.61bn and 0.9989, with 78% of the whole figure in four")
    print("  markets whose supply equals their borrow TO THE DOLLAR. config now filters with")
    print("  where:{whitelisted:true} IN THE QUERY and lending_api.status is 'confirmed'.")
    print("  * The DefiLlama TVL cross-check below is INAPPLICABLE, not unmet: their tvl counts")
    print("    loanToken AND collateralToken, so it is a different quantity from supplyAssetsUsd")
    print("    and will not reconcile at any filter level. Do not reinstate it as a gate.")
    print("  * WHAT WOULD REOPEN THIS: the listed subset drifting outside 0.40-0.92, or the")
    print("    listed/unlisted split moving sharply. Both are visible in the POPULATION block.")


def sky():
    head("SKY — is the 2024 flapper still the live one, and where does the bought SKY go?")
    code, where = eth_call(SKY_FLAPPER, "0x" + "0" * 8)
    print(f"flapper under test : {SKY_FLAPPER}")
    for name, sel in SELECTORS.items():
        word, src = eth_call(SKY_FLAPPER, sel)
        if word is None:
            print(f"  {name:<12} UNREACHABLE  {src[:110]}")
            continue
        addr = as_address(word)
        if name in ("want()",):
            try:
                print(f"  {name:<12} {int(word, 16) / 1e18:.4f}  (WAD; the 2024 vote set 0.98)")
            except ValueError:
                print(f"  {name:<12} {word}")
        elif addr and int(word, 16) != 0:
            print(f"  {name:<12} {addr}")
        else:
            print(f"  {name:<12} {word}  (no address — this variant may not expose it)")
    print("\n  PASTE BACK: the receiver() address is the answer to Sky's archetype 4 question —")
    print("  a receiver that destroys is a burn, one that holds is a treasury position.")
    print("  Also confirm pair() == 0x2621CC0B3F3c079c1Db0E80794AA24976F0b9e3c and")
    print("  pip() == 0x61A12E5b1d5E9CC1302a32f0df1B5451DE6AE437 from the 2024 vote.")


def solana():
    head("SOLANA — current inflation, for the archetype 1 issuance decomposition")
    url = "https://api.mainnet-beta.solana.com"
    for method in ("getInflationRate", "getInflationGovernor"):
        try:
            j = rpc(url, method)
            print(f"  {method}: {json.dumps(j.get('result'), indent=2)}")
        except Exception as e:  # noqa: BLE001
            print(f"  {method}: UNREACHABLE — {e}")
    print("\n  NOTE for the record: SIMD-0550 passed late Aug 2026 and DOUBLED annual disinflation")
    print("  15% -> 30%. SIMD-0553's resource fees were REJECTED (53.9%, two-thirds needed), so")
    print("  Solana's BURN is unchanged — getInflationRate answers issuance only.")


GEODNET_SOL_BURN_ACCOUNT = "5SBfxBdqsCM1SJZGQkf9Y74EFmUfzs8LGDjBZUjZGnED"
GEODNET_SOL_MINT = "7JA5eZdCzztSfQbJvS8aVVxMFfd81Rs9VvwnocV1mKHu"
SOL_INCINERATOR = "1nc1nerator11111111111111111111111111111111"
SOL_SYSTEM_PROGRAM = "11111111111111111111111111111111"


def geod_solana_burn_account():
    """Is 5SBf...GnED a GEOD BURN SINK, before anything sums it into burn_address_balance?

    Added 2026-09-28. Config lists it (from Dune 8683175) as GEODNET's Solana burn destination,
    and GIP-7 proposes Solana as GEODNET's primary chain — if burns moved there, the Polygon
    zeros would look like quiet days. Three questions, all from the public RPC, no key:
      1. is it a token account for GEOD's Solana mint 7JA5...mKHu?
      2. who controls it? A sink is owned by the incinerator (or an authority nobody can sign
         for); an ordinary wallet owner (System Program) can spend it, which is a treasury or a
         bridge, not a burn.
      3. does its balance ever FALL? Recent transactions' pre/post balances for this account:
         a sink only ever rises.
    """
    head("GEODNET — the Solana burn token account: mint, controller, and whether it ever spends")
    url = "https://api.mainnet-beta.solana.com"
    try:
        j = rpc(url, "getAccountInfo", [GEODNET_SOL_BURN_ACCOUNT, {"encoding": "jsonParsed"}])
    except Exception as e:  # noqa: BLE001
        print(f"  UNREACHABLE — {e}")
        return
    val = (j.get("result") or {}).get("value")
    if not val:
        print(f"  NO ACCOUNT at {GEODNET_SOL_BURN_ACCOUNT} — closed or never existed. Do not wire it.")
        return
    parsed = (val.get("data") or {}).get("parsed") or {}
    info = parsed.get("info") or {}
    amt = info.get("tokenAmount") or {}
    owner = info.get("owner")
    print(f"  program        {val.get('owner')}  (type {parsed.get('type')})")
    print(f"  mint           {info.get('mint')}  "
          f"{'= GEOD Solana mint' if info.get('mint') == GEODNET_SOL_MINT else '** NOT GEOD MINT ' + GEODNET_SOL_MINT + ' **'}")
    print(f"  balance        {amt.get('uiAmountString')} GEOD (decimals {amt.get('decimals')})")
    print(f"  state          {info.get('state')}  closeAuthority {info.get('closeAuthority')}  "
          f"delegate {info.get('delegate')}")
    print(f"  owner          {owner}")
    if owner == SOL_INCINERATOR:
        print("                 = the Solana INCINERATOR: nobody can sign for it — a burn sink.")
    elif owner:
        o, failed = None, False
        try:
            o = (rpc(url, "getAccountInfo", [owner, {"encoding": "jsonParsed"}]).get("result") or {}).get("value")
        except Exception as e:  # noqa: BLE001
            failed = True
            print(f"                 owner lookup failed — {e}")
        if failed:
            pass
        elif o is None:
            print("                 owner has no account data (an unfunded key, or a PDA with no state)")
        else:
            prog = o.get("owner")
            print(f"                 owner account program {prog}  executable {o.get('executable')}")
            if prog == SOL_SYSTEM_PROGRAM:
                print("                 ** an ORDINARY WALLET owns it: whoever holds that key can spend "
                      "these tokens. Not a sink unless GEODNET documents the key as destroyed. **")
    try:
        sigs = rpc(url, "getSignaturesForAddress", [GEODNET_SOL_BURN_ACCOUNT, {"limit": 15}]).get("result") or []
    except Exception as e:  # noqa: BLE001
        print(f"  signatures: UNREACHABLE — {e}")
        return
    print(f"\n  last {len(sigs)} transaction(s) touching the account — balance before -> after:")
    falls = 0
    for sg in sigs:
        when = time.strftime("%Y-%m-%d", time.gmtime(sg["blockTime"])) if sg.get("blockTime") else "?"
        try:
            tx = rpc(url, "getTransaction", [sg["signature"], {"encoding": "jsonParsed",
                                                               "maxSupportedTransactionVersion": 0}]).get("result") or {}
        except Exception as e:  # noqa: BLE001
            print(f"    {when} {sg['signature'][:12]}...  unreadable — {e}")
            continue
        keys = [k.get("pubkey") if isinstance(k, dict) else k
                for k in ((tx.get("transaction") or {}).get("message") or {}).get("accountKeys") or []]
        meta = tx.get("meta") or {}
        def bal(lst):
            for b in lst or []:
                if b.get("accountIndex") is not None and b["accountIndex"] < len(keys) \
                        and keys[b["accountIndex"]] == GEODNET_SOL_BURN_ACCOUNT:
                    return float((b.get("uiTokenAmount") or {}).get("uiAmount") or 0)
            return None
        pre, post = bal(meta.get("preTokenBalances")), bal(meta.get("postTokenBalances"))
        move = "" if pre is None or post is None else ("  ** FELL **" if post < pre else "")
        falls += bool(move)
        print(f"    {when} {sg['signature'][:12]}...  {pre} -> {post}{move}")
    print(f"\n  VERDICT INPUTS: mint {'OK' if info.get('mint') == GEODNET_SOL_MINT else 'WRONG'}; "
          f"owner {'incinerator' if owner == SOL_INCINERATOR else owner}; "
          f"{falls} fall(s) in the transactions shown.")
    print("  PASTE BACK the whole block. It is summed into burn_address_balance only if the mint")
    print("  matches, nobody can spend from it, and the balance never falls.")


def near_block_supply():
    """A3 (2026-09-28): NEAR's total supply from the block header, now and ~1 day earlier.

    The issuance derivation reads header.total_supply (yoctoNEAR, net of burn). This shows the
    value, the one-day change and what it annualises to — expected ~2.5%/yr gross less the burn.
    The earlier block comes from the archival endpoint (docs.near.org RPC providers: archival-rpc.
    mainnet.near.org, public, heavily rate-limited)."""
    head("NEAR — block header total_supply, now and ~24h ago")
    def blk(url, params):
        return (rpc(url, "block", params).get("result") or {}).get("header") or {}
    try:
        now = blk("https://rpc.mainnet.near.org", {"finality": "final"})
    except Exception as e:  # noqa: BLE001
        print(f"  UNREACHABLE — {e}")
        return
    h, sup = int(now["height"]), int(now["total_supply"]) / 1e24
    print(f"  block {h:,}  total_supply {sup:,.4f} NEAR  ({now.get('timestamp_nanosec')})")
    try:
        then = blk("https://archival-rpc.mainnet.near.org", {"block_id": h - 86_400})
    except Exception as e:  # noqa: BLE001
        print(f"  archival read failed — {e}")
        return
    sup0 = int(then["total_supply"]) / 1e24
    secs = (int(now["timestamp_nanosec"]) - int(then["timestamp_nanosec"])) / 1e9
    d = sup - sup0
    print(f"  block {h - 86_400:,}  total_supply {sup0:,.4f}  ({secs / 3600:.1f}h earlier)")
    print(f"  change {d:+,.4f} NEAR -> {d / secs * 86400 * 365:,.0f}/yr "
          f"({d / secs * 86400 * 365 / sup0:.3%}/yr) NET of burn")
    print("  PASTE BACK: expect ~2.5%/yr less the burnt gas; issuance = this change + burn.")


def near_protocol_v87():
    """NEAR (Jake's run 2026-10-06 17:20): WHEN did protocol version 87 activate on mainnet? nearcore 87.yaml /
    CHANGELOG 2.14.0: "Remove gas rewards … burnt_gas_reward is changed from 30% (3/10) to 0%" (HSP-027, approved
    2026-07-06). Before it 70% of gas was burned; from it, 100% — and DefiLlama's revenue (fees x 0.7) then
    understates the burn by 30%. Reads the protocol version now (rpc.mainnet.near.org `status`), then
    binary-searches the archival node's EXPERIMENTAL_protocol_config by block for the first block at >= 87."""
    head("NEAR — protocol v87 (100% of gas burned) activation on mainnet")
    live, arch = "https://rpc.mainnet.near.org", "https://archival-rpc.mainnet.near.org"
    try:
        st = rpc(live, "status", []).get("result") or {}
        pv, h = int(st.get("protocol_version") or 0), int((st.get("sync_info") or {}).get("latest_block_height") or 0)
    except Exception as e:  # noqa: BLE001
        print(f"  UNREACHABLE — {e}")
        return
    print(f"  mainnet protocol_version now: {pv} at block {h:,}")
    if pv < 87:
        print("  v87 NOT ACTIVE: 70% of gas is still burned; DefiLlama's fees x 0.7 is the burn. Nothing to change.")
        return

    def ver(height):
        r = rpc(arch, "EXPERIMENTAL_protocol_config", {"block_id": int(height)}).get("result") or {}
        return int(r.get("protocol_version") or 0)

    def when(height):
        hd = (rpc(arch, "block", {"block_id": int(height)}).get("result") or {}).get("header") or {}
        return pd.Timestamp(int(hd.get("timestamp_nanosec") or 0), unit="ns")
    import pandas as pd                                    # noqa: PLC0415
    lo = h - int(120 * 86_400 / 0.6)                       # ~120 days back at ~0.6 s/block (a generous floor)
    try:
        if ver(lo) >= 87:
            print(f"  already >= 87 at block {lo:,} ({when(lo).date()}) — widen the floor")
            return
        hi = h
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if ver(mid) >= 87:
                hi = mid
            else:
                lo = mid
        t = when(hi)
    except Exception as e:  # noqa: BLE001
        print(f"  archival read failed — {e}")
        return
    print(f"  FIRST BLOCK AT >= 87: {hi:,} — {t} UTC ({t.date()})")
    print("  PASTE BACK. From that date the burn is 100% of gas fees; config Near.chain_burn_from_revenue.fees_rule "
          "and the revenue-based burn after it get the activation date.")


# World Mobile on Cardano: policy + asset name from the Cardano Foundation token registry,
# mappings/<policy><asset hex>.json (name "World Mobile Token X", ticker WMTX, decimals 6, url
# worldmobiletoken.com), read 2026-09-28. The legacy WMT policy is the pre-migration token.
WMTX_CARDANO = ("e5a42a1a1d3d1da71b0449663c32798725888d2eb0843c4dabeca05a",
                "576f726c644d6f62696c65546f6b656e58")
WMT_LEGACY_CARDANO = ("1d7f33bd23d85e1a25d87d86fac4f199c3197a2f7afeb662a0f34e1e",
                      "776f726c646d6f62696c65746f6b656e")
WMTX_EVM = (("ethereum", "0xDBB5Cf12408a3Ac17d668037Ce289f9eA75439D7"),
            ("bsc", "0xDBB5Cf12408a3Ac17d668037Ce289f9eA75439D7"),
            ("arbitrum", "0xDBB5Cf12408a3Ac17d668037Ce289f9eA75439D7"),
            ("base", "0x3e31966d4f81C72D2a55310A6365A56A4393E98D"))


WMTX_SOLANA_MINT = "WMTXyYKUMTG3VuZA5beXuHVRLpyTwwaoP7h2i8YpuRH"   # Chainlink CCIP directory


def wm_cardano_supply():
    """A8 / 2026-09-29: World Mobile's supply leg by leg, against the whitepaper curve.

    Koios (api.koios.rest, free, keyless) asset_info gives the Cardano policy's total_supply
    (6 decimals). Beside it: every EVM totalSupply() scaled by its OWN decimals() (WMTX is 6 —
    the 2026-09-28 version of this probe wrongly divided by 1e18), the Solana mint's
    getTokenSupply, and the curve's aggregate today (t0 2022-04-16, the curve's implied start).
      SUMMED NOW   Arbitrum + BNB + Base + Solana (Ethereum deprecated 2026-09-25).
      BASE CHECK   a re-issue of Ethereum holders onto the EXISTING Base contract raises its
                   totalSupply by roughly the pre-exploit Ethereum supply (~1.49bn); if Base is
                   still small, holders went to a NEW contract and config must follow it.
      CARDANO      burn-and-mint: Cardano + the sum ~ the curve; lock-and-mint: Cardano alone
                   ~ the curve. The closer one names the model; Cardano is not summed until
                   Jake has seen it."""
    head("WORLD MOBILE — every WMTX leg vs the whitepaper curve")
    card = {}
    for label, (policy, name) in (("WMTX", WMTX_CARDANO), ("WMT legacy", WMT_LEGACY_CARDANO)):
        try:
            r = requests.post("https://api.koios.rest/api/v1/asset_info",
                              json={"_asset_list": [[policy, name]]}, timeout=TIMEOUT)
            r.raise_for_status()
            row = (r.json() or [{}])[0]
            card[label] = int(row["total_supply"]) / 1e6
            print(f"  Cardano {label:<10} total_supply {card[label]:>18,.0f}  "
                  f"(mint_cnt {row.get('mint_cnt')}, burn_cnt {row.get('burn_cnt')})")
        except Exception as e:  # noqa: BLE001
            print(f"  Cardano {label:<10} UNREACHABLE — {e}")
    legs = {}
    for chain, addr in WMTX_EVM:
        v, d = _uint(addr, SEL_TOTAL_SUPPLY, chain), _uint(addr, SEL_DECIMALS, chain)
        legs[chain] = None if v is None or d is None else v / 10 ** d
        shown = "UNREACHABLE" if legs[chain] is None else f"{legs[chain]:,.0f} (decimals {d})"
        print(f"  {chain:<9} totalSupply {shown}"
              + ("   <- DEPRECATED 2026-09-25, not summed" if chain == "ethereum" else ""))
    try:
        from fetch.solana import SolanaRPC                # noqa: PLC0415
        v, raw, dec, host = SolanaRPC().token_supply(WMTX_SOLANA_MINT)
        legs["solana"] = v
        print(f"  solana    supply {v:,.0f} (raw {raw} / 10^{dec}, via {host})")
    except Exception as e:  # noqa: BLE001
        legs["solana"] = None
        print(f"  solana    UNREACHABLE — {e}")
    try:
        import pandas as pd                               # noqa: PLC0415
        import config                                     # noqa: PLC0415
        c = config.issuance_curve("World Mobile")
        t = (pd.Timestamp.now().normalize() - pd.Timestamp("2022-04-16")).days / 365.25
        model = config.issuance_curve_s0(c) * (t + 1) ** float(c["k"])
        print(f"  curve aggregate today (MODEL, t={t:.2f}y) {model:,.0f}")
    except Exception as e:  # noqa: BLE001
        model = None
        print(f"  curve not evaluated — {e}")
    summed = [k for k in ("arbitrum", "bsc", "base", "solana")]
    if all(legs.get(k) is not None for k in summed):
        total = sum(legs[k] for k in summed)
        print(f"  SUM NOW (arbitrum+bsc+base+solana) {total:,.0f}   band 1,420,000,000..2,000,000,000"
              f" -> {'INSIDE' if 1.42e9 <= total <= 2e9 else 'OUTSIDE — see the Base check'}")
        if model:
            print(f"  sum - curve = {total - model:+,.0f}")
        if "WMTX" in card and model:
            both, alone = abs(card["WMTX"] + total - model), abs(card["WMTX"] - model)
            print(f"  -> {'BURN-AND-MINT (sum)' if both < alone else 'LOCK-AND-MINT (Cardano alone)'}"
                  f" fits the curve better ({min(both, alone):,.0f} away).")
    if legs.get("base") is not None:
        print(f"  BASE CHECK: Base holds {legs['base']:,.0f}. Hundreds of millions to ~1.5bn means "
              f"holders were re-issued on 0x3e31...98D (config is right); tens of millions or less "
              f"means a NEW Base contract — find it on @wmchain and update contracts.token_base.")
    print("  PASTE BACK the lines above.")


def etherscan_ethsupply2():
    """A9 (2026-09-28): is stats/ethsupply2 on the free tier for the key in .env?

    Prints the four fields (wei -> ETH) and the supply they imply, EthSupply + Eth2Staking -
    BurntFees. A 'NOTOK' answer is printed verbatim with the key scrubbed: a message naming a
    plan means the endpoint is not on this key's tier and the DefiLlama-derived burn stays
    primary. The key is never printed; only the host is."""
    head("ETHEREUM — Etherscan stats/ethsupply2 (BurntFees, EthSupply, Eth2Staking)")
    try:
        from dotenv import load_dotenv                    # noqa: PLC0415
        load_dotenv()
    except Exception:  # noqa: BLE001
        pass
    key = os.environ.get("ETHERSCAN_API_KEY", "").strip()
    if not key:
        print("  NO ETHERSCAN_API_KEY in .env — nothing to test.")
        return
    try:
        r = requests.get("https://api.etherscan.io/v2/api", timeout=TIMEOUT,
                         params={"chainid": 1, "module": "stats", "action": "ethsupply2",
                                 "apikey": key})
        body = r.json()
    except Exception as e:  # noqa: BLE001
        print(f"  api.etherscan.io UNREACHABLE — {str(e).replace(key, '***')}")
        return
    res = body.get("result")
    if str(body.get("status")) != "1" or not isinstance(res, dict):
        print(f"  REFUSED: status {body.get('status')!r} message {body.get('message')!r} "
              f"result {str(res).replace(key, '***')[:200]!r}")
        return
    f = {k: int(v) / 1e18 for k, v in res.items()}
    for k, v in f.items():
        print(f"  {k:<15} {v:>20,.4f} ETH")
    print(f"  supply = EthSupply + Eth2Staking - BurntFees = "
          f"{f['EthSupply'] + f['Eth2Staking'] - f['BurntFees']:,.4f} ETH")
    print("  PASTE BACK: FREE TIER CONFIRMED if the four fields printed. Expect supply ~121-122M "
          "and BurntFees in the millions.")


ETHSTORE_GENESIS = "2020-12-01"     # beacon genesis 2020-12-01 12:00:23 UTC: ETH.STORE day d starts here + d days
ETHSTORE_SAMPLES = 12
ETHSTORE_PAUSE_S = 6.0
_RUN_BY_NAME = False                  # ethstore_check runs only by name (beaconcha.in dropped 2026-10-01: lockouts)


def ethstore_day_pair(day) -> tuple[int, int]:
    """The two ETH.STORE days (12:00:23 → 12:00:23 UTC from beacon genesis) that each hold half of UTC day `day`."""
    import pandas as pd                                   # noqa: PLC0415
    b = (pd.Timestamp(day).normalize() - pd.Timestamp(ETHSTORE_GENESIS)).days
    return b - 1, b


def ethstore_consensus_eth(data: dict) -> float | None:
    """ETH.STORE's network consensus rewards for its day, in ETH — from the one field whose name says consensus rewards
    and its unit (wei / gwei). None when no such field is present (the caller prints the field names, never guesses)."""
    hits = [(k, v) for k, v in (data or {}).items() if "consensus_rewards" in str(k).lower()]
    if len(hits) != 1:
        return None
    k, v = hits[0]
    unit = 1e18 if str(k).lower().endswith("_wei") else 1e9 if str(k).lower().endswith("_gwei") else None
    try:
        return float(v) / unit if unit else None
    except (TypeError, ValueError):
        return None


def ethstore_check():
    """D5-2a (Jake: the beaconcha.in key is present): Ethereum's MEASURED consensus-rewards leg before Etherscan's first
    read (ultrasound's d supply + burn, build_workbook._ultrasound_issuance, recomputed from the store) against
    beaconcha.in's ETH.STORE network consensus rewards, one UTC day a month (the 15th; at most 12 days, two ETH.STORE days
    each — its days run 12:00→12:00 UTC, so a UTC day is half of each), one call every 6 s, the key in the request header.
    ETH.STORE counts validators active the whole day, so it can sit slightly below network issuance. Stores nothing. Runs
    only when named (`python check_offline_items.py ethstore_check`)."""
    head("ETHEREUM — measured consensus rewards vs beaconcha.in ETH.STORE (SPEC D5-2a)")
    if not _RUN_BY_NAME:
        print("  skipped in the run-everything mode — run it by name: python check_offline_items.py ethstore_check")
        return
    import pandas as pd                                   # noqa: PLC0415
    import config                                         # noqa: PLC0415
    import store as store_mod                             # noqa: PLC0415
    import build_workbook as bw                           # noqa: PLC0415
    from fetch.base import host_cooldown, record_cooldown, retry_after
    cool = host_cooldown("beaconcha.in")
    if cool:                                   # P5-1.12: no call to beaconcha.in before its declared wait has passed
        print(f"  {cool} (config.HOST_COOLDOWN; SPEC P5-1.12) — nothing compared.")
        return
    key = os.environ.get("BEACONCHAIN_API_KEY", "").strip()
    if not key:
        print("  NO BEACONCHAIN_API_KEY in .env — nothing to compare.")
        return
    h = config.SUPPLY_HISTORY["Ethereum"]
    st = store_mod.Store(store_mod.DB_PATH)
    groups = {}
    for m in (h["from_metric"], h["issuance"]["burn"], config.VALIDATOR_YIELD["Ethereum"]["consensus_metric"]):
        groups[("Ethereum", m)] = pd.read_sql("SELECT date, project, metric, value, source, tier FROM metrics WHERE "
                                              "project='Ethereum' AND metric=?", st.conn, params=(m,))
    st.close()
    iss = bw._ultrasound_issuance(groups, "Ethereum")
    first = pd.to_datetime(groups[("Ethereum", config.VALIDATOR_YIELD["Ethereum"]["consensus_metric"])]["date"]).min()
    if pd.notna(first):
        iss = iss[iss.index < pd.Timestamp(first).normalize()]
    days = [d for d in iss.index if d.day == 15][-ETHSTORE_SAMPLES:]
    if not days:
        print("  no measured day on the 15th of a month in the store — nothing to compare.")
        return
    print(f"  {len(days)} day(s), {2 * len(days)} call(s) to beaconcha.in, {ETHSTORE_PAUSE_S:.0f} s apart")
    sess, cache, shown = requests.Session(), {}, False
    for d in days:
        vals = []
        for idx in ethstore_day_pair(d):
            if idx not in cache:
                try:
                    r = sess.get(f"https://beaconcha.in/api/v1/ethstore/{idx}", headers={"apikey": key},
                                 timeout=TIMEOUT)
                    body = r.json() if r.content else {}
                except Exception as e:  # noqa: BLE001
                    print(f"  beaconcha.in UNREACHABLE — {type(e).__name__}")
                    return
                if r.status_code == 429:
                    record_cooldown("beaconcha.in", retry_after(r.headers.get("Retry-After")) or 0)
                if r.status_code != 200:
                    print(f"  beaconcha.in HTTP {r.status_code} on ETH.STORE day {idx} — stopping (no retry; "
                          f"rate-limit headers: {', '.join(k for k in r.headers if 'ratelimit' in k.lower())})")
                    return
                data = body.get("data") if isinstance(body, dict) else None
                data = data[0] if isinstance(data, list) and data else data
                cache[idx] = ethstore_consensus_eth(data if isinstance(data, dict) else {})
                if cache[idx] is None and not shown:
                    print(f"  NO consensus-rewards field with a wei/gwei unit; the fields served: "
                          f"{sorted((data or {}).keys()) if isinstance(data, dict) else type(data).__name__}")
                    shown = True
                time.sleep(ETHSTORE_PAUSE_S)
            vals.append(cache[idx])
        if any(v is None for v in vals):
            print(f"  {d.date()}  ours {iss[d]:>10,.1f} ETH   ETH.STORE n/a")
            continue
        es = 0.5 * (vals[0] + vals[1])
        print(f"  {d.date()}  ours {iss[d]:>10,.1f} ETH   ETH.STORE {es:>10,.1f} ETH (half of days "
              f"{ethstore_day_pair(d)[0]} and {ethstore_day_pair(d)[1]})   {(iss[d] / es - 1) * 100:+.2f}%")
    print("  PASTE BACK the lines above. Stores nothing.")


# F2 (round F, 2026-10-14): the L2 Pendle GaugeControllers and Fluid MerkleDistributors measured in the sandbox
# (E7) need a log route on Jake's machine to be STORED. One getLogs per chain through the Etherscan V2 API with the key
# in .env: the first PENDLE / FLUID Transfer out of the holder. Addresses: pendle-core-v2-public@87685c8
# deployments/<chainId>-core.json; Instadapp/fluid-contracts-public@9496626f deployments.md.
EXPLORER_PROBE = (
    (56, "BNB Chain", "0xb3Ed0A426155B79B898849803E3B36552f7ED507", "0x704478Dd72FD7F9B83d1F1e0fc18C14B54F034d0"),
    (8453, "Base", "0xA99F6e6785Da0F5d6fB42495Fe424BCE029Eeb3E", "0x17F100fB4bE2707675c6439468d38249DD993d58"),
    (5000, "Mantle", "0xd27B18915e7acc8FD6Ac75DB6766a80f8D2f5729", "0x428f2f93afAc3F96B0DE59854038c585e06165C8"),
    (146, "Sonic", "0xf1eF7d2D4C0c881cd634481e0586ed5d2871A74B", "0xeE708FC793a02F1eDd5BB9DBD7fD13010D1F7136"),
    (80094, "Berachain", "0xFf9c599D51C407A45D631c6e89cB047Efb88AeF6", "0x704478Dd72FD7F9B83d1F1e0fc18C14B54F034d0"),
    (999, "HyperEVM", "0xD6Eb81136884713E843936843E286FD2a85A205A", "0x7e500c6efbb00fd3227888256e477171a1304721"),
    (9745, "Plasma", "0x61E030A56D33e8260FdD81f03B162A79Fe3449Cd", "0x3413D18500D5140095513d57a9Fcd9D882CbD064"),
    # G2 addendum A7 (Jake 2026-10-18, enabling OP Mainnet on his Alchemy app): Ether.fi's cashback Safe on OP and its
    # token (log_scans.cashback_out_optimism) — served opens the Transfers route beside OP's explorers (a fallback)
    (10, "OP Mainnet", "0xe0080d2F853ecDdbd81A643dC10DA075Df26fD3f", "0x38F2fBb259F042DE3A601E0f7135f768DE08F5A2"))


def etherscan_v2_routes():
    """F2 (2026-10-14): does the ETHERSCAN_API_KEY in .env serve logs on each L2 the Pendle gauges / Fluid distributors
    live on? One getLogs per chain (the holder's first Transfer out). SERVED = status 1 with a log; anything else is
    printed verbatim, key scrubbed. Writes explorer_routes.json beside config.py — config opens an Etherscan log route
    (and the pre-wired scans) only for the chains listed there as served. The key is never printed; only the host."""
    import datetime as _dt                                # noqa: PLC0415
    head("EXPLORER ROUTES — Etherscan V2 getLogs on the L2 gauge / distributor chains")
    try:
        from dotenv import load_dotenv                    # noqa: PLC0415
        load_dotenv()
    except Exception:  # noqa: BLE001
        pass
    key = os.environ.get("ETHERSCAN_API_KEY", "").strip()
    if not key:
        print("  NO ETHERSCAN_API_KEY in .env — nothing to test.")
        return
    topic0 = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
    served, refused = [], {}
    for cid, label, token, holder in EXPLORER_PROBE:
        params = {"chainid": cid, "module": "logs", "action": "getLogs", "address": token, "fromBlock": 0,
                  "toBlock": "latest", "topic0": topic0, "topic0_1_opr": "and",
                  "topic1": "0x" + holder.lower()[2:].rjust(64, "0"), "page": 1, "offset": 1, "apikey": key}
        try:
            body = requests.get("https://api.etherscan.io/v2/api", params=params, timeout=TIMEOUT).json()
        except Exception as e:  # noqa: BLE001
            refused[str(cid)] = f"unreachable: {str(e).replace(key, '***')[:160]}"
            print(f"  {cid:>6} {label:<10} UNREACHABLE — {refused[str(cid)]}")
            continue
        res = body.get("result")
        if str(body.get("status")) == "1" and isinstance(res, list) and res:
            served.append(cid)
            print(f"  {cid:>6} {label:<10} SERVED — first log block {int(res[0]['blockNumber'], 16):,} "
                  f"tx {res[0]['transactionHash'][:12]}…")
        else:
            refused[str(cid)] = (f"status {body.get('status')!r} message {body.get('message')!r} "
                                 f"result {str(res).replace(key, '***')[:160]!r}")
            print(f"  {cid:>6} {label:<10} NOT SERVED — {refused[str(cid)]}")
    out = {"probed_on": _dt.date.today().isoformat(), "host": "api.etherscan.io/v2", "served": served,
           "refused": refused}
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "explorer_routes.json")
    out = {**_routes_file(path), **out}             # keeps the alchemy probe's section (Round G 2.7)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print(f"  wrote {os.path.basename(path)}: served {served or 'none'}. The next token_metrics.py run scans the "
          f"served chains (config EXPLORER_PROBED_SCANS).")
    print("  PASTE BACK: the seven lines above.")


def _routes_file(path) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def alchemy_transfer_routes():
    """ROUND G 2.7 (Jake 2026-10-18: "Build window accounting on Base via BASE_RPC_URL (Alchemy) ... For BNB and
    Berachain use keyless or Alchemy routes, or report plainly that none exists"). One alchemy_getAssetTransfers per
    chain (the holder's first ERC-20 transfer out of the token) on the chain's keyed Alchemy URL — BASE_RPC_URL, or the
    key of any Alchemy *_RPC_URL. SERVED = a result with a transfer; anything else is printed verbatim, key scrubbed.
    Writes the "alchemy" section of explorer_routes.json — config opens the TRANSFER route and wires the scans
    (EXPLORER_PROBED_SCANS) only for the chains served. Prints the host only."""
    import datetime as _dt                                # noqa: PLC0415
    head("ALCHEMY TRANSFER ROUTES — alchemy_getAssetTransfers on the L2 gauge / distributor chains")
    try:
        from dotenv import load_dotenv                    # noqa: PLC0415
        load_dotenv()
    except Exception:  # noqa: BLE001
        pass
    from fetch.chain import ALCHEMY_HOSTS, alchemy_endpoint, alchemy_keys, redact_urls  # noqa: PLC0415
    import config as _cfg                                 # noqa: PLC0415
    names = {v: k for k, v in _cfg.CHAIN_IDS.items()}
    keys = alchemy_keys()

    def scrub(x) -> str:
        t = str(x)
        for k in keys:
            t = t.replace(k, "***")
        return redact_urls(t)

    # THREE OUTCOMES (Round G3 items 10/14): SERVED (a transfer came back); NOT SERVED (Alchemy ANSWERED and refused
    # the network, or served nothing for the holder); NOT TRIED (no host on file, no key, or no answer at all — a
    # network error or a timeout says nothing about the route). Only a real NOT SERVED removes a chain served before.
    served, not_served, not_tried = [], {}, {}
    for cid, label, token, holder in EXPLORER_PROBE:
        chain = names.get(cid)
        url = alchemy_endpoint(chain) if chain in ALCHEMY_HOSTS else ""
        if not url:
            not_tried[str(cid)] = ("no Alchemy network on file for this chain (fetch.chain.ALCHEMY_HOSTS)"
                                   if chain not in ALCHEMY_HOSTS else
                                   "no Alchemy key in .env (ALCHEMY_API_KEY, or an Alchemy URL in a <CHAIN>_RPC_URL)")
            print(f"  {cid:>6} {label:<10} NOT TRIED — {not_tried[str(cid)]}")
            continue
        body = {"jsonrpc": "2.0", "id": 1, "method": "alchemy_getAssetTransfers",
                "params": [{"fromBlock": "0x0", "toBlock": "latest", "fromAddress": holder,
                            "contractAddresses": [token], "category": ["erc20"], "excludeZeroValue": False,
                            "order": "asc", "maxCount": "0x1"}]}
        host = url.split("/")[2]
        try:
            got = requests.post(url, json=body, timeout=TIMEOUT).json()
        except Exception as e:  # noqa: BLE001
            not_tried[str(cid)] = f"no answer from {host}: {scrub(e)[:160]}"
            print(f"  {cid:>6} {label:<10} NOT TRIED — {not_tried[str(cid)]}")
            continue
        tr = ((got.get("result") or {}).get("transfers") if isinstance(got, dict) else None)
        if isinstance(tr, list) and tr:
            served.append(cid)
            print(f"  {cid:>6} {label:<10} SERVED by {host} — first transfer out block {int(tr[0]['blockNum'], 16):,} "
                  f"tx {str(tr[0].get('hash'))[:12]}…")
        else:
            err = got.get("error") if isinstance(got, dict) else got
            not_served[str(cid)] = f"{host}: " + scrub(err if err else f"no transfer returned: {str(got)[:120]}")[:200]
            print(f"  {cid:>6} {label:<10} NOT SERVED — {not_served[str(cid)]}")
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "explorer_routes.json")
    out = _routes_file(path)
    prev = out.get("alchemy") or {}
    if not (served or not_served):
        print(f"  {os.path.basename(path)} NOT WRITTEN: every chain was NOT TRIED, which says nothing about the routes — "
              f"the served list stands ({prev.get('served') or 'none'}, probed {prev.get('probed_on') or 'never'}).")
        print("  PASTE BACK: the lines above.")
        return
    # a chain NOT TRIED keeps what the last probe found; only a real NOT SERVED removes a served chain
    kept = [int(c) for c in (prev.get("served") or ()) if str(int(c)) in not_tried and int(c) not in served]
    out["alchemy"] = {"probed_on": _dt.date.today().isoformat(), "method": "alchemy_getAssetTransfers",
                      "served": sorted(set(served) | set(kept)), "refused": not_served, "not_tried": not_tried,
                      "kept_from_last_probe": kept}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print(f"  wrote {os.path.basename(path)} (alchemy): SERVED {served or 'none'}; NOT SERVED {sorted(not_served) or 'none'}; "
          f"NOT TRIED {sorted(not_tried) or 'none'}" + (f" (kept as served from the last probe: {kept})" if kept else "")
          + ". The next token_metrics.py run scans the served chains through the Transfers API (config "
          f"EXPLORER_TRANSFER_ROUTES).")
    print("  PASTE BACK: the lines above.")


AETHIR_PIN_HINTS = {
    "revenue_total": r"(?i)revenue|earning", "purchases_total": r"(?i)purchas|compute.*(ath|token)|spent",
    "apr_ai": r"(?i)apr|apy|yield", "apr_gaming": r"(?i)apr|apy|yield", "locked_ratio": r"(?i)ratio|locked|percent",
    "sophon_stath": r"(?i)sophon|stath", "eco_rewards_total": r"(?i)reward|distribut",
    "edge_earnings": r"(?i)edge|earning", "edge_stipend": r"(?i)stipend", "edge_daily_pool": r"(?i)daily|pool",
    "edge_devices": r"(?i)device|edge|count|node"}


def aethir_pin_keys():
    """Aethir (Jake's run 2026-10-06): the labelled figures without a pinned `key` are matched BY VALUE to
    Jake's 2026-10-01 readings and fail by design once the values move. For each, this prints the page's
    candidate keys with their CURRENT values — the nearest by value (any distance) and every key whose NAME
    fits the label — so the right key can be pinned in config (dashboard_pages.labelled.<id>.key) like `arr`.
    Read-only: one polite GET per page (robots.txt first), nothing stored."""
    import re as _re
    import config
    from fetch import aethir_pages as ap
    from fetch.scrape import robots_verdict
    head("AETHIR — candidate keys for the value-matched labelled figures")
    spec = config.PROJECT_BY_NAME["Aethir"]["dashboard_pages"]
    todo = {fid: f for fid, f in spec["labelled"].items() if not f.get("key") and not f.get("granularity")}
    pages = {}
    for page in sorted({pg for f in todo.values() for pg in f["pages"]}):
        url = spec["base"].rstrip("/") + "/" + page
        ok, why = robots_verdict(url)
        if not ok:
            print(f"  {page}: robots.txt disallows — {why}")
            continue
        try:
            pages[page] = ap.AethirPages(daily=object())._fetch(url)
        except Exception as e:  # noqa: BLE001
            print(f"  {page}: not read — {e}")
            continue
        size, numeric, chunks = ap.payload_health(pages[page])
        print(f"  {page}: {size:,} bytes, {numeric} numeric keys, {chunks} RSC chunks")
    for fid, f in todo.items():
        cands = []
        for pg in f["pages"]:
            html = pages.get(pg)
            if html is None:
                continue
            for k, vals in ap.fields(html).items():
                for v in vals:
                    for scale in ((1.0, 100.0) if f.get("pct") else (1.0,)):
                        if v and f["anchor"]:
                            cands.append((abs(v / scale / f["anchor"] - 1), pg, k, v / scale))
        cands.sort()
        hint = AETHIR_PIN_HINTS.get(fid)
        named = sorted({(pg, k, v) for _d, pg, k, v in cands if hint and _re.search(hint, k)}, key=lambda x: x[1])
        print(f"\n  {fid} — \"{f['label']}\" (read {f['anchor']:,} on {f['read_on']}):")
        print("    nearest by value: " + ("; ".join(f"{pg} `{k}` {v:,.4f} ({d:+.1%})" for d, pg, k, v in cands[:5])
                                          or "no numeric key on its pages"))
        if named:
            print("    keys whose name fits: " + "; ".join(f"{pg} `{k}` {v:,.4f}" for pg, k, v in named[:8]))
    print("\n  PASTE BACK. Each figure gets the key that is BOTH near its reading and named for it; a figure with "
          "no such key stays matched by value (and says so).")


def etherfi_safe_owners():
    """Ether.fi (Jake, 2026-10-05 21:00): WHO OWNS the Safe that sent 600,000 ETHFI into the buyback wallet
    (0x01e42ad3…, last 2026-05-20)? Read-only: getOwners() / getThreshold() / VERSION() on it and on the
    buyback Safe 0x2f5301a3…, and each owner's code size (EOA or contract). An owner shared with the
    buyback Safe, or the ether.fi deployer EOA, makes it an ether.fi-controlled wallet — an internal
    transfer, never a purchase. No address is wired from this; it prints what the chain says."""
    head("ETHER.FI — owners of the 600K-ETHFI Safe vs the buyback Safe")
    from fetch.base import redact
    from fetch.chain import ChainReader
    abi = [{"name": "getOwners", "type": "function", "stateMutability": "view", "inputs": [],
            "outputs": [{"type": "address[]"}]},
           {"name": "getThreshold", "type": "function", "stateMutability": "view", "inputs": [],
            "outputs": [{"type": "uint256"}]},
           {"name": "VERSION", "type": "function", "stateMutability": "view", "inputs": [],
            "outputs": [{"type": "string"}]}]
    known = {"0x9eac7114d1a1eabc4732a886795cfd9e6e35843f": "ether.fi deployer EOA"}
    try:
        r = ChainReader()
        w3 = r.web3("ethereum")
    except Exception as e:  # noqa: BLE001
        print(f"  no Ethereum RPC — {redact(str(e))}")
        return
    got = {}
    for label, addr in (("600K sender", "0x01e42ad3acd58584ffc1d1982ecbbe758996d601"),
                        ("buyback Safe", "0x2f5301a3D59388c509C65f8698f521377D41Fd0F")):
        c = w3.eth.contract(address=r.checksum(addr), abi=abi)
        try:
            owners = [o.lower() for o in c.functions.getOwners().call()]
            thr = c.functions.getThreshold().call()
        except Exception as e:  # noqa: BLE001
            print(f"  {label} {addr}: not a Safe, or unreadable — {redact(str(e))[:160]}")
            continue
        try:
            ver = c.functions.VERSION().call()
        except Exception:  # noqa: BLE001
            ver = "?"
        got[label] = set(owners)
        print(f"  {label} {addr}: Safe v{ver}, {thr}-of-{len(owners)}")
        for o in owners:
            code = len(w3.eth.get_code(r.checksum(o)))
            print(f"      {o}  {'contract' if code else 'EOA'}  {known.get(o, '')}")
    if len(got) == 2:
        shared = got["600K sender"] & got["buyback Safe"]
        print(f"  OWNERS SHARED WITH THE BUYBACK SAFE: {', '.join(sorted(shared)) or 'none'}")
        print("  PASTE BACK. Shared owners or the deployer EOA = ether.fi-controlled (internal transfer); "
              "none = still unidentified (label stays 'owner unidentified').")


def etherfi_sethfi_topups():
    """Ether.fi (Jake's run 2026-10-06 15:33): does the new buyback programme pay INTO sETHFI? sETHFI's share
    price rose 4.7%/yr, then 101.7%/yr over 2026-09-14..23, after the programme passed (2026-09-03).
    Read-only, Etherscan V2 (ETHERSCAN_API_KEY) + the Ethereum RPC:
      a) every ETHFI Transfer INTO sETHFI since 2026-08-01, each split by its transaction: sETHFI minted in the
         same tx = an ordinary DEPOSIT; none = a TOP-UP (assets in, no shares: the share price rises);
      b) the top-up senders, each checked as a Safe (getOwners) against the buyback Safe's owners and the
         known ether.fi addresses;
      c) where each top-up sender's own ETHFI came from since 2026-08-01 (CoW GPv2Settlement = BOUGHT;
         known ether.fi wallets = treasury/internal; other);
      d) top-ups x the day's stored price vs DefiLlama's ether.fi-stake holders revenue over the same days
         (metrics.db, when present). Nothing is wired from this; it prints what the chain says."""
    head("ETHER.FI — ETHFI into sETHFI since 2026-08-01: deposits vs top-ups, and who tops up")
    import pandas as pd                                     # noqa: PLC0415
    from collections import defaultdict                     # noqa: PLC0415
    from fetch.base import redact                           # noqa: PLC0415
    try:
        from fetch.explorer import ExplorerLogs, ExplorerRefused   # noqa: PLC0415
    except ImportError as e:
        print(f"  fetch.explorer not importable: {e}")
        return
    ex = ExplorerLogs()
    if not ex.configured(1):
        print("  no Etherscan key in .env (ETHERSCAN_API_KEY) — nothing read")
        return
    zero = "0x" + "0" * 40
    cow = "0x9008d19f58aabd9ed0d60971565aa8510560ab41"
    known = {"0x2f5301a3d59388c509c65f8698f521377d41fd0f": "OLD-programme buyback Safe",
             "0x9eac7114d1a1eabc4732a886795cfd9e6e35843f": "ether.fi deployer EOA",
             "0x01e42ad3acd58584ffc1d1982ecbbe758996d601": "ether.fi-controlled Safe (600K sender)",
             "0x0c83eae1fe72c390a02e426572854931eeff93ba": "protocol treasury (DefiLlama adapter)",
             cow: "CoW Protocol GPv2Settlement"}
    since = pd.Timestamp("2026-08-01", tz="UTC")
    try:
        b0 = ex.block_at(1, int(since.timestamp()))
        ins, m1 = ex.get_logs(1, ETHFI, [TRANSFER_TOPIC, None, _pad(SETHFI)], b0)
        mints, m2 = ex.get_logs(1, SETHFI, [TRANSFER_TOPIC, _pad(zero)], b0)
    except ExplorerRefused as e:
        print(f"  explorer refused: {redact(str(e))[:200]}")
        return
    from fetch.logscan import drop_poison                   # noqa: PLC0415
    real = {SETHFI.lower()} | set(known) | {"0x" + e["topics"][1][-40:].lower() for e in ins
                                            if _hexint(e.get("data"))}
    ins, poisoned = drop_poison(ins, 1, real)                # address-poisoning spam (2026-10-06 17:20)
    if poisoned:
        print(f"  {poisoned} zero-value lookalike transfer(s) dropped as address poisoning")
    print(f"  from block {b0:,} (2026-08-01): {len(ins):,} ETHFI transfer(s) into sETHFI, {len(mints):,} sETHFI "
          f"mint(s); served by {m1['explorer']} / {m2['explorer']}")
    minted = {str(e["transactionHash"]).lower() for e in mints}
    E = 10 ** 18

    def amt(e):
        return _hexint(e.get("data"))

    def day(e):
        return pd.Timestamp(int(e.get("timeStamp") or 0), unit="s").date()
    dep = [e for e in ins if str(e["transactionHash"]).lower() in minted]
    top = [e for e in ins if str(e["transactionHash"]).lower() not in minted]
    print(f"  DEPOSITS (shares minted in the tx): {len(dep):,} transfer(s), {sum(map(amt, dep)) / E:,.2f} ETHFI")
    print(f"  TOP-UPS (no shares minted):         {len(top):,} transfer(s), {sum(map(amt, top)) / E:,.2f} ETHFI")
    by = defaultdict(lambda: [0, 0, None, None])
    for e in top:
        r = by["0x" + e["topics"][1][-40:].lower()]
        r[0] += amt(e)
        r[1] += 1
        r[2] = min(r[2] or day(e), day(e))
        r[3] = max(r[3] or day(e), day(e))
    print("\n  TOP-UP SENDERS:")
    for a, (v, n, d0, d1) in sorted(by.items(), key=lambda kv: -kv[1][0]):
        print(f"    {a}  {v / E:>16,.2f} ETHFI  {n:>4} tx  {d0}..{d1}  {known.get(a, '')}")
    print("\n  TOP-UPS BY DAY (date, sender, ETHFI, tx):")
    for e in sorted(top, key=lambda e: int(e.get("timeStamp") or 0)):
        print(f"    {day(e)}  0x{e['topics'][1][-40:]}  {amt(e) / E:>14,.2f}  {e['transactionHash']}")

    # b) Safes and owners
    from fetch.chain import ChainReader                     # noqa: PLC0415
    abi = [{"name": "getOwners", "type": "function", "stateMutability": "view", "inputs": [],
            "outputs": [{"type": "address[]"}]},
           {"name": "getThreshold", "type": "function", "stateMutability": "view", "inputs": [],
            "outputs": [{"type": "uint256"}]}]
    try:
        r = ChainReader()
        w3 = r.web3("ethereum")
    except Exception as e:  # noqa: BLE001
        print(f"\n  no Ethereum RPC — owners not read ({redact(str(e))[:160]})")
        w3 = None

    def owners(a):
        try:
            c = w3.eth.contract(address=r.checksum(a), abi=abi)
            return {o.lower() for o in c.functions.getOwners().call()}, int(c.functions.getThreshold().call())
        except Exception:  # noqa: BLE001
            return None, None
    if w3 is not None:
        ref, _ = owners("0x2f5301a3D59388c509C65f8698f521377D41Fd0F")
        print(f"\n  buyback Safe owners: {', '.join(sorted(ref or [])) or 'unreadable'}")
        for a in sorted(by, key=lambda k: -by[k][0])[:6]:
            code = len(w3.eth.get_code(r.checksum(a)))
            own, thr = owners(a)
            if own is None:
                print(f"    {a}: {'contract (not a Safe, or unreadable)' if code else 'EOA'}"
                      + (" — IS a buyback Safe owner" if ref and a in ref else ""))
            else:
                shared = own & (ref or set())
                print(f"    {a}: Safe {thr}-of-{len(own)}; owners shared with the buyback Safe: "
                      f"{len(shared)} of {len(own)}" + (f" ({', '.join(sorted(shared))})" if shared else ""))

    # c) where the top-up senders' ETHFI came from
    print("\n  WHERE EACH TOP-UP SENDER'S ETHFI CAME FROM (since 2026-08-01):")
    for a in sorted(by, key=lambda k: -by[k][0])[:4]:
        try:
            src, _ = ex.get_logs(1, ETHFI, [TRANSFER_TOPIC, None, _pad(a)], b0)
        except ExplorerRefused as e:
            print(f"    {a}: unreadable — {redact(str(e))[:120]}")
            continue
        cls = defaultdict(int)
        for e in src:
            frm = "0x" + e["topics"][1][-40:].lower()
            cls[known.get(frm) or ("MINT" if frm == zero else frm)] += amt(e)
        rows = ", ".join(f"{k} {v / E:,.2f}" for k, v in sorted(cls.items(), key=lambda kv: -kv[1])[:6])
        # CoW AND UNISWAP v4 (Jake, 2026-10-06 16:33: "BOUGHT via CoW 0.00" missed the v4 PoolManager fills); the
        # full any-DEX rule (another token paid out in the same tx) is etherfi_topup_safe's.
        bought = cls.get(known[cow], 0) + sum(v for k, v in cls.items() if k == UNI_V4_POOL_MANAGER)
        print(f"    {a}: in {sum(cls.values()) / E:,.2f} — BOUGHT via CoW + Uniswap v4 {bought / E:,.2f}; "
              f"{rows or 'no inflow'}")

    # d) DefiLlama holders revenue over the same days
    print("\n  vs DEFILLAMA ether.fi-stake HOLDERS REVENUE (metrics.db):")
    try:
        import sqlite3                                       # noqa: PLC0415
        con = sqlite3.connect("metrics.db")
        q = ("SELECT date, metric, value FROM metrics WHERE project = 'Ether.fi' AND metric IN "
             "('holders_revenue_usd', 'price_usd') AND date >= '2026-09-03'")
        rows = con.execute(q).fetchall()
        con.close()
    except Exception as e:  # noqa: BLE001
        print(f"    metrics.db unreadable here ({e}) — compare by hand")
        return
    px = {str(d)[:10]: float(v) for d, m, v in rows if m == "price_usd"}
    hr = {str(d)[:10]: float(v) for d, m, v in rows if m == "holders_revenue_usd"}
    t_usd, unpriced = 0.0, 0
    for e in top:
        d = str(day(e))
        if d < "2026-09-03":
            continue
        if d in px:
            t_usd += amt(e) / E * px[d]
        else:
            unpriced += 1
    print(f"    since 2026-09-03: top-ups x same-day price ${t_usd:,.0f}" + (f" ({unpriced} unpriced)" if unpriced else "")
          + f"; DefiLlama holders revenue ${sum(hr.values()):,.0f} over {len(hr)} day(s)"
          + (f" ({min(hr)}..{max(hr)})" if hr else " — none stored (parent id fixed this round; next run)"))
    print("\n  PASTE BACK. Top-ups from an ether.fi Safe whose ETHFI came via CoW = the bought ETHFI paid to stakers "
          "(wire as the buyback from 2026-09-03 + the yield numerator); from the treasury / unbought = rewards, not a "
          "buyback. For the any-DEX classification by month run etherfi_topup_safe.")


ETHERFI_TOPUP_SAFE = "0x3fb6784e263643656f386a0371644931133d7b78"
ETHERFI_5M_SENDER = "0x83971edb4f24df6cf97b1b17d0e692bf11c63dcd"
UNI_V4_POOL_MANAGER = "0x000000000004444c5dc75cb358380d2e3de08a90"   # Uniswap/sdks sdk-core addresses.ts (mainnet)


def _etherfi_identify(ex, w3, r, addr: str, known: dict, ref_owners) -> None:
    """Who is `addr`: code size, Safe owners (and how many it shares with the buyback Safe), the OpenZeppelin
    VestingWallet getters, and its own ETHFI in/out by counterparty with the first date. Read-only."""
    import pandas as pd                                     # noqa: PLC0415
    from collections import defaultdict                     # noqa: PLC0415
    from fetch.base import redact                           # noqa: PLC0415
    from fetch.explorer import ExplorerRefused              # noqa: PLC0415
    from fetch.logscan import drop_poison                   # noqa: PLC0415
    E = 10 ** 18
    print(f"\n  WHO IS {addr}?  {known.get(addr, '')}")
    if w3 is not None:
        a = r.checksum(addr)
        code = w3.eth.get_code(a)
        print(f"    code: {len(code)} byte(s) — {'contract' if code else 'EOA'}")
        abi = [{"name": n, "type": "function", "stateMutability": "view", "inputs": [], "outputs": [{"type": t}]}
               for n, t in (("getOwners", "address[]"), ("getThreshold", "uint256"), ("VERSION", "string"),
                            ("beneficiary", "address"), ("owner", "address"), ("start", "uint256"),
                            ("duration", "uint256"))]
        c = w3.eth.contract(address=a, abi=abi)
        for fn in (("getOwners", "getThreshold", "VERSION", "beneficiary", "owner", "start", "duration") if code else ()):
            try:
                v = getattr(c.functions, fn)().call()
            except Exception:  # noqa: BLE001
                continue
            if fn == "getOwners":
                own = {o.lower() for o in v}
                print(f"    Safe owners ({len(own)}): {', '.join(sorted(own))}")
                if ref_owners is not None:
                    print(f"    owners shared with the buyback Safe: {len(own & ref_owners)} of {len(own)}")
            elif fn == "start" and isinstance(v, int):
                print(f"    start() = {v} ({pd.Timestamp(v, unit='s').date() if v > 0 else '-'})")
            elif fn == "duration" and isinstance(v, int):
                print(f"    duration() = {v} s ({v / 86_400:,.0f} days)")
            else:
                print(f"    {fn}() = {str(v).lower()}  {known.get(str(v).lower(), '')}")
    try:
        src, _ = ex.get_logs(1, ETHFI, [TRANSFER_TOPIC, None, _pad(addr)])
        out_, _ = ex.get_logs(1, ETHFI, [TRANSFER_TOPIC, _pad(addr), None])
    except ExplorerRefused as e:
        print(f"    its ETHFI flows unreadable — {redact(str(e))[:120]}")
        return
    src, _ = drop_poison(src, 1, [addr] + list(known))
    out_, _ = drop_poison(out_, 2, [addr] + list(known))
    for label, evs, side in (("IN", src, 1), ("OUT", out_, 2)):
        agg, last = defaultdict(int), {}
        for e in evs:
            k = "0x" + e["topics"][side][-40:].lower()
            agg[k] += _hexint(e.get("data"))
            last[k] = max(last.get(k, ""), str(pd.Timestamp(int(e.get("timeStamp") or 0), unit="s").date()))
        print(f"    ETHFI {label}: {sum(agg.values()) / E:,.2f} over {len(evs)} transfer(s) — "
              + ", ".join(f"{k} {v / E:,.2f} (last {last[k]})" + (f" [{known[k]}]" if k in known else "")
                          for k, v in sorted(agg.items(), key=lambda kv: -kv[1])[:6]))
    if src:
        first = min(int(e.get("timeStamp") or 0) for e in src)
        print(f"    first ETHFI in: {pd.Timestamp(first, unit='s').date()}"
              + (" — a mint/allocation-era date" if first < int(pd.Timestamp('2024-04-01').timestamp()) else ""))


BINANCE_HOT_WALLET = "0x28c6c06298d514db089934071355e5743bf21d60"     # Jake's probe 2026-10-06 (Etherscan: Binance 14)
ETHERFI_JULY_SENDERS = ("0x5ec5e6b4eb6827914ca8bc3ae02c39417242adde",
                        "0x66fcfc15a40f22fad40fd6b6b9741eef4de85721",
                        "0xe4439b1d150ab2febd72d699954c7b4dde2b66e2")


def etherfi_topup_safe():
    """Ether.fi (Jake, 2026-10-06 16:33 / 17:20): the top-up Safe 0x3fb6784e… buys ETHFI and pays it into sETHFI.
      a) every ETHFI inflow to it, classified on the pipeline's rule (log_scans.buyback_wallet_inflow,
         attribution "swap"): BOUGHT when the sender is a swap venue (CoW GPv2Settlement, Uniswap v4 PoolManager)
         or the Safe paid ANOTHER token out in the same transaction; otherwise TRANSFERRED — by month and sender.
         Zero-value lookalike transfers (address poisoning) are dropped first;
      b) who sent it ETHFI: 0x83971edb… (5M, Binance-withdrawn) and the July 2026 senders 0x5ec5e6b4…, 0x66fcfc15…,
         0xe4439b1d… — code size, Safe owners vs the buyback Safe's, VestingWallet getters, their own ETHFI flows.
    Read-only, Etherscan V2 + the Ethereum RPC. Nothing is wired from it."""
    head("ETHER.FI — the top-up Safe's ETHFI: bought vs transferred; who sends it")
    import pandas as pd                                     # noqa: PLC0415
    from collections import defaultdict                     # noqa: PLC0415
    from fetch.base import redact                           # noqa: PLC0415
    from fetch.logscan import drop_poison                   # noqa: PLC0415
    try:
        from fetch.explorer import ExplorerLogs, ExplorerRefused   # noqa: PLC0415
    except ImportError as e:
        print(f"  fetch.explorer not importable: {e}")
        return
    ex = ExplorerLogs()
    if not ex.configured(1):
        print("  no Etherscan key in .env (ETHERSCAN_API_KEY) — nothing read")
        return
    safe, cow = ETHERFI_TOPUP_SAFE, "0x9008d19f58aabd9ed0d60971565aa8510560ab41"
    venues = {cow: "CoW GPv2Settlement", UNI_V4_POOL_MANAGER: "Uniswap v4 PoolManager"}
    known = {"0x2f5301a3d59388c509c65f8698f521377d41fd0f": "OLD buyback Safe",
             "0x9eac7114d1a1eabc4732a886795cfd9e6e35843f": "ether.fi deployer EOA",
             "0x01e42ad3acd58584ffc1d1982ecbbe758996d601": "ether.fi-controlled Safe (600K sender)",
             "0x0c83eae1fe72c390a02e426572854931eeff93ba": "protocol treasury (Deployed.s.sol TREASURY)",
             ETHERFI_5M_SENDER: "EOA: 5M from Binance 2026-08-12, forwarded 2026-08-13",
             BINANCE_HOT_WALLET: "Binance hot wallet (Etherscan: Binance 14)",
             safe: "SELF", **venues}
    E = 10 ** 18
    try:
        ins, _ = ex.get_logs(1, ETHFI, [TRANSFER_TOPIC, None, _pad(safe)])
        sent, _ = ex.get_logs(1, None, [TRANSFER_TOPIC, _pad(safe)])
    except ExplorerRefused as e:
        print(f"  explorer refused: {redact(str(e))[:200]}")
        return
    real = {safe} | {"0x" + e["topics"][1][-40:].lower() for e in ins if _hexint(e.get("data"))}
    ins, poisoned = drop_poison(ins, 1, real | set(known))
    paid = {str(e["transactionHash"]).lower() for e in sent
            if str(e.get("address") or "").lower() != ETHFI.lower() and _hexint(e.get("data")) > 0}

    def amt(e):
        return _hexint(e.get("data"))
    month = defaultdict(lambda: [0, 0])                    # bought, transferred
    who = defaultdict(lambda: [0, 0, "", ""])              # amount, n, class, last
    for e in ins:
        frm = "0x" + e["topics"][1][-40:].lower()
        if frm == safe:
            cls = "self"
        elif frm in venues or str(e["transactionHash"]).lower() in paid:
            cls = "BOUGHT"
        else:
            cls = "transferred"
        m = pd.Timestamp(int(e.get("timeStamp") or 0), unit="s").strftime("%Y-%m")
        if cls != "self":
            month[m][0 if cls == "BOUGHT" else 1] += amt(e)
        r_ = who[(frm, cls)]
        r_[0] += amt(e)
        r_[1] += 1
        r_[3] = max(r_[3], str(pd.Timestamp(int(e.get("timeStamp") or 0), unit="s").date()))
    print(f"  {len(ins):,} ETHFI inflow(s) ({poisoned} zero-value lookalike transfer(s) dropped as address poisoning); "
          f"the Safe sent another token out in {len(paid):,} transaction(s)")
    print("\n  BY MONTH (ETHFI):            BOUGHT      TRANSFERRED")
    for m in sorted(month):
        b, t = month[m]
        print(f"    {m}   {b / E:>16,.2f}   {t / E:>16,.2f}")
    tb, tt = sum(v[0] for v in month.values()), sum(v[1] for v in month.values())
    print(f"    TOTAL     {tb / E:>16,.2f}   {tt / E:>16,.2f}"
          + (f"   (bought {tb / (tb + tt):.1%})" if tb + tt else ""))
    print("\n  BY SENDER:")
    for (frm, cls), (v, n, _, last) in sorted(who.items(), key=lambda kv: -kv[1][0]):
        print(f"    {frm}  {cls:<11} {v / E:>16,.2f}  {n:>4} tx  last {last}  {known.get(frm, '')}")

    from fetch.chain import ChainReader                     # noqa: PLC0415
    r = w3 = ref = None
    try:
        r = ChainReader()
        w3 = r.web3("ethereum")
        abi = [{"name": "getOwners", "type": "function", "stateMutability": "view", "inputs": [],
                "outputs": [{"type": "address[]"}]}]
        bs = w3.eth.contract(address=r.checksum("0x2f5301a3D59388c509C65f8698f521377D41Fd0F"), abi=abi)
        ref = {o.lower() for o in bs.functions.getOwners().call()}
    except Exception as e:  # noqa: BLE001
        print(f"\n  no Ethereum RPC — on-chain identity reads skipped ({redact(str(e))[:160]})")
    for a in (ETHERFI_5M_SENDER, *ETHERFI_JULY_SENDERS):
        _etherfi_identify(ex, w3, r, a, known, ref)
    print("\n  PASTE BACK. A Safe sharing owners with the buyback Safe, a vesting contract or a treasury makes a sender's "
          "ETHFI a TRANSFER; an exchange withdrawal is 'bought on a CEX (inferred)' only if etherfi_cex_test finds the "
          "payment going in — never on-chain 'bought'.")

# The two dollar stablecoins on Ethereum mainnet (6 decimals each) — read-only probe constants, not wired.
USDC_ETH = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"
USDT_ETH = "0xdAC17F958D2ee523a2206206994597C13D831ec7"


def etherfi_cex_test():
    """Ether.fi (Jake, 2026-10-06 17:20): was the 5,000,000 ETHFI that reached the top-up Safe from Binance (via the EOA
    0x83971edb…, withdrawn 2026-08-12) BOUGHT on Binance? Test: did any ether.fi wallet — the top-up Safe, the old
    buyback Safe, the 600K Safe, the deployer — send USDC / USDT / ETH (~$3.3M at ~$0.66) toward Binance in the four
    weeks before (2026-07-15..2026-08-13)? A recipient counts as Binance when it IS the Binance hot wallet or
    FORWARDS what it got to it within 7 days (a deposit address). If yes, the 5M is "bought on a CEX (inferred)" —
    its own category, never mixed into on-chain "bought". Read-only, Etherscan V2."""
    head("ETHER.FI — did an ether.fi wallet pay Binance before the 5M ETHFI withdrawal? (CEX-buy test)")
    import pandas as pd                                     # noqa: PLC0415
    from collections import defaultdict                     # noqa: PLC0415
    from fetch.base import redact                           # noqa: PLC0415
    from fetch.logscan import drop_poison                   # noqa: PLC0415
    try:
        from fetch.explorer import ExplorerLogs, ExplorerRefused   # noqa: PLC0415
    except ImportError as e:
        print(f"  fetch.explorer not importable: {e}")
        return
    ex = ExplorerLogs()
    if not ex.configured(1):
        print("  no Etherscan key in .env (ETHERSCAN_API_KEY) — nothing read")
        return
    wallets = {ETHERFI_TOPUP_SAFE: "top-up Safe", "0x2f5301a3d59388c509c65f8698f521377d41fd0f": "old buyback Safe",
               "0x01e42ad3acd58584ffc1d1982ecbbe758996d601": "600K Safe",
               "0x9eac7114d1a1eabc4732a886795cfd9e6e35843f": "deployer EOA"}
    t0, t1 = pd.Timestamp("2026-07-15", tz="UTC"), pd.Timestamp("2026-08-13", tz="UTC")
    try:
        b0, b1 = ex.block_at(1, int(t0.timestamp())), ex.block_at(1, int(t1.timestamp()))
        b2 = ex.block_at(1, int((t1 + pd.Timedelta(days=7)).timestamp()))
    except ExplorerRefused as e:
        print(f"  explorer refused: {redact(str(e))[:200]}")
        return
    print(f"  window blocks {b0:,}..{b1:,} (2026-07-15..2026-08-13); forwarding checked to block {b2:,}")

    def eth_moves(addr, lo, hi):
        """[(to, wei, ts)] of ETH leaving `addr`: its own transactions and internal (Safe) transfers."""
        got = []
        for action in ("txlist", "txlistinternal"):
            try:
                res = ex._call("etherscan", 1, {"module": "account", "action": action, "address": addr,
                                                "startblock": lo, "endblock": hi, "sort": "asc"}) or []
            except ExplorerRefused as e:
                print(f"    {action} for {addr}: refused — {redact(str(e))[:100]}")
                continue
            for t in res if isinstance(res, list) else []:
                if str(t.get("from", "")).lower() == addr and int(t.get("value") or 0) > 0 and str(t.get("isError", "0")) == "0":
                    got.append((str(t.get("to", "")).lower(), int(t["value"]), int(t.get("timeStamp") or 0)))
        return got
    sent = defaultdict(lambda: [0.0, 0, ""])               # (wallet, asset, recipient) -> [amount, n, last]
    for w in wallets:
        for sym, tok in (("USDC", USDC_ETH), ("USDT", USDT_ETH)):
            try:
                logs, _ = ex.get_logs(1, tok, [TRANSFER_TOPIC, _pad(w)], b0, b1)
            except ExplorerRefused as e:
                print(f"    {sym} out of {w}: refused — {redact(str(e))[:100]}")
                continue
            logs, _ = drop_poison(logs, 2, [w])
            for e in logs:
                k = (w, sym, "0x" + e["topics"][2][-40:].lower())
                sent[k][0] += _hexint(e.get("data")) / 1e6
                sent[k][1] += 1
                sent[k][2] = max(sent[k][2], str(pd.Timestamp(int(e.get("timeStamp") or 0), unit="s").date()))
        for to, wei, ts in eth_moves(w, b0, b1):
            k = (w, "ETH", to)
            sent[k][0] += wei / 1e18
            sent[k][1] += 1
            sent[k][2] = max(sent[k][2], str(pd.Timestamp(ts, unit="s").date()))
    if not sent:
        print("\n  NO USDC / USDT / ETH LEFT ANY ether.fi WALLET in the window — no payment toward an exchange is visible "
              "on-chain. VERDICT: not shown to be a CEX purchase; classify the 5M as TRANSFERRED (exchange holdings / "
              "treasury), not bought.")
        return
    print("\n  OUTFLOWS IN THE WINDOW (wallet, asset, recipient, amount, transfers, last) and where each recipient sent it:")
    to_binance = defaultdict(float)
    for (w, sym, to), (amt_, n, last) in sorted(sent.items(), key=lambda kv: -kv[1][0])[:20]:
        verdict = ""
        if to == BINANCE_HOT_WALLET:
            verdict = "BINANCE hot wallet (direct)"
        else:
            try:
                if sym == "ETH":
                    fwd = [x for x in eth_moves(to, b0, b2) if x[0] == BINANCE_HOT_WALLET]
                else:
                    tok = USDC_ETH if sym == "USDC" else USDT_ETH
                    fl, _ = ex.get_logs(1, tok, [TRANSFER_TOPIC, _pad(to), _pad(BINANCE_HOT_WALLET)], b0, b2)
                    fwd = [e for e in fl if _hexint(e.get("data")) > 0]
                verdict = (f"forwards to the Binance hot wallet ({len(fwd)} transfer(s)) — a Binance DEPOSIT address"
                           if fwd else "not seen forwarding to the Binance hot wallet")
            except ExplorerRefused as e:
                verdict = f"onward flow unreadable — {redact(str(e))[:80]}"
        if verdict.startswith(("BINANCE", "forwards")):
            to_binance[sym] += amt_
        print(f"    {wallets[w]:<16} {sym:<4} -> {to}  {amt_:>16,.2f}  {n:>3} tx  last {last}  {verdict}")
    usd = to_binance.get("USDC", 0.0) + to_binance.get("USDT", 0.0)
    print(f"\n  TO BINANCE: USDC+USDT ${usd:,.0f}; ETH {to_binance.get('ETH', 0.0):,.4f}  (the 5M ETHFI at ~$0.66 is ~$3.3M)")
    print("  VERDICT: " + ("PAYMENT TO BINANCE FOUND — classify the 5M as 'bought on a CEX (inferred)', its own category, "
                           "never on-chain 'bought'." if to_binance else
                           "no payment reached Binance — the 5M is not shown to be a CEX purchase (TRANSFERRED)."))
    print("  PASTE BACK.")


GEOD_POLYGON = "0xAC0F66379A6d7801D7726d5a943356A172549Adb"
GEOD_MINING_WALLETS = ("0xfa5fEd5cc2b6DD8F370651D17242C52Ed711B14F",
                       "0x8FB9dd00B9a3D893dA96d444817d0b77330d5478")


def geod_archive_probe():
    """B1 (2026-09-28): which Polygon endpoints serve HISTORICAL balanceOf, a year back?

    The GEODNET release is inflows minus the change in the mining wallets' daily balances, so it
    needs archive state. For each endpoint (POLYGON_RPC_URL first, then the public list) this
    reads both wallets' GEOD balance at head, ~1 day, ~30 days and ~365 days back (Polygon ~2s
    blocks, so 43,200 blocks a day — the probe prints the actual block timestamps). An endpoint
    that answers the 365-day read serves the backfill; one that fails it serves routine runs
    only. Then run: python token_metrics.py --seed geodnet"""
    head("GEODNET — Polygon archive: mining-wallet balances a day, a month and a year back")
    try:
        from dotenv import load_dotenv                    # noqa: PLC0415
        load_dotenv()
    except Exception:  # noqa: BLE001
        pass
    for url in _rpcs_for("polygon"):
        host = _rpc_host(url)
        try:
            h = int(rpc(url, "eth_blockNumber")["result"], 16)
        except Exception as e:  # noqa: BLE001
            print(f"  {host}: UNREACHABLE — {str(e)[:120]}")
            continue
        print(f"  {host}: head {h:,}")
        for label, back in (("head", 0), ("1d", 43_200), ("30d", 1_296_000), ("365d", 15_768_000)):
            blk = hex(max(h - back, 1))
            try:
                ts = int(rpc(url, "eth_getBlockByNumber", [blk, False])["result"]["timestamp"], 16)
                vals = []
                for w in GEOD_MINING_WALLETS:
                    j = rpc(url, "eth_call", [{"to": GEOD_POLYGON, "data": SEL_BALANCE_OF
                                               + w.lower()[2:].rjust(64, "0")}, blk])
                    vals.append("ERR " + str(j.get("error"))[:60] if "error" in j
                                else f"{int(j['result'], 16) / 1e18:,.0f}")
                when = time.strftime("%Y-%m-%d %H:%M", time.gmtime(ts))
                print(f"    {label:<5} block {int(blk, 16):,} ({when} UTC): {' | '.join(vals)}")
            except Exception as e:  # noqa: BLE001
                print(f"    {label:<5} FAILED — {str(e)[:120]}")
    print("  PASTE BACK: the first endpoint whose 365d line shows two numbers serves the backfill.")


def hl_af_fills_depth():
    """2026-09-29 (Jake): is there a HISTORICAL source for Hyperliquid before the first HyperCore
    read? userFillsByTime for the Assistance Fund returns its buy fills over a time range; Hyperliquid's
    API docs cap fills at the most recent 10,000, so this measures how far back that reaches.
    Pages newest-first by moving endTime back to the oldest fill seen."""
    head("HYPERLIQUID — Assistance Fund fills: how far back userFillsByTime reaches")
    import requests
    af = "0xfefefefefefefefefefefefefefefefefefefefe"
    url = "https://api.hyperliquid.xyz/info"
    end = int(time.time() * 1000)
    start = end - 365 * 86_400_000
    total, oldest, hype = 0, None, 0.0
    for _ in range(20):
        try:
            r = requests.post(url, json={"type": "userFillsByTime", "user": af, "startTime": start,
                                         "endTime": end, "aggregateByTime": True}, timeout=TIMEOUT)
            fills = r.json()
        except Exception as e:  # noqa: BLE001
            print(f"  userFillsByTime UNREACHABLE — {e}")
            return
        if not isinstance(fills, list) or not fills:
            break
        total += len(fills)
        hype += sum(float(f.get("sz") or 0) for f in fills
                    if f.get("coin") in ("HYPE", "@107") and f.get("side") == "B")
        t = min(int(f["time"]) for f in fills)
        if oldest is not None and t >= oldest:
            break
        oldest, end = t, t - 1
    if oldest is None:
        print("  no fills returned")
        return
    import datetime as _dt
    print(f"  {total} fill(s) back to {_dt.datetime.utcfromtimestamp(oldest / 1000):%Y-%m-%d}; "
          f"HYPE bought in them {hype:,.2f}. If that date is well inside the year, the 10,000-fill "
          f"cap binds and fills cannot give a year of buybacks — DefiLlama holders revenue stays "
          f"the history leg.")


def coinmetrics_community():
    """1a (2026-09-29): is TxTfrValAdjUSD on Coin Metrics' FREE community API? The GitHub mirror of
    the community catalog (coinmetrics/data @f1a36afb) says no, for every asset. This asks the
    live API: robots.txt, then the timeseries for eth (a metric outside the tier answers 403
    'forbidden'), then which of the portfolio's assets carry it. Licence: CC BY-NC 4.0."""
    head("COIN METRICS community — adjusted transfer value (TxTfrValAdjUSD)")
    base = "https://community-api.coinmetrics.io"
    try:
        r = requests.get(f"{base}/robots.txt", timeout=TIMEOUT)
        print(f"  robots.txt: HTTP {r.status_code} {r.text[:200]!r}")
    except Exception as e:  # noqa: BLE001
        print(f"  robots.txt: UNREACHABLE — {e}")
    assets = "eth,near,link,plume,hype,uni,aero,sky,pendle,inst,ethfi,morpho,syrup,geod,wmtx,ath"
    try:
        r = requests.get(f"{base}/v4/timeseries/asset-metrics",
                         params={"assets": "eth", "metrics": "TxTfrValAdjUSD", "frequency": "1d",
                                 "page_size": 3, "paging_from": "end"}, timeout=TIMEOUT)
        print(f"  eth TxTfrValAdjUSD: HTTP {r.status_code} {r.text[:300]}")
    except Exception as e:  # noqa: BLE001
        print(f"  eth TxTfrValAdjUSD: UNREACHABLE — {e}")
    try:
        r = requests.get(f"{base}/v4/catalog-v2/asset-metrics",
                         params={"assets": assets, "metrics": "TxTfrValAdjUSD"}, timeout=TIMEOUT)
        data = (r.json() or {}).get("data") if r.ok else None
        print(f"  catalog: HTTP {r.status_code}; assets carrying it: "
              f"{sorted({d.get('asset') for d in data or []}) or 'none'}")
    except Exception as e:  # noqa: BLE001
        print(f"  catalog: UNREACHABLE — {e}")
    print("  PASTE BACK. A 403/forbidden or an empty catalog confirms: not on the free tier.")


def archive_probe():
    """2026-09-29 (Jake): which endpoints serve STATE a year back, for archive_backfill.py.

    For each EVM chain the state-based series use (ethereum, polygon, arbitrum, base, bsc): the
    configured <CHAIN>_RPC_URL first, then the public list — eth_getBalance of the zero address at
    head and at a block ~365 days back (estimated from the head's block time, timestamp printed).
    An endpoint that answers the 365d line serves the backfill. Then NEAR's archival RPC (block by
    height ~365 days back, and validators at it) and Solana's getSignaturesForAddress on GEODNET's
    burn account (the oldest signature on the first page). Keys are never printed; hosts only."""
    head("ARCHIVE — which endpoints serve state a year back")
    try:
        from dotenv import load_dotenv                    # noqa: PLC0415
        load_dotenv()
    except Exception:  # noqa: BLE001
        pass
    # THE SAME RESOLVER THE BACKFILL USES (fetch.archive.resolve_archive): <CHAIN>_RPC_URL from
    # .env first (ETHEREUM_RPC_URL included), then every configured endpoint, each tested at a
    # block ~365 days back — so this tests exactly what archive_backfill.py will use.
    from fetch import archive as _ar                    # noqa: PLC0415
    for chain in ("ethereum", "polygon", "arbitrum", "base", "bsc"):
        print(f"\n  {chain}:")
        tried: list = []
        _w3, host = _ar.resolve_archive(chain, attempts=tried, every=True)
        for h, verdict in tried:
            print(f"    {h:<40} {verdict}")
        print(f"    -> the backfill will use: {host or 'NOTHING — no endpoint serves year-old state'}")
    from fetch.archive import near_archival_endpoints   # noqa: PLC0415
    print("\n  near (archival):")
    for url in near_archival_endpoints():
        try:
            hdr = rpc(url, "block", {"finality": "final"})["result"]["header"]
            h = int(hdr["height"]) - 365 * 78_000
            old = rpc(url, "block", {"block_id": h})
            if "error" in old:
                print(f"    {_rpc_host(url)}: head {hdr['height']:,}; height {h:,} REFUSED — {str(old['error'])[:100]}")
                continue
            oh = old["result"]["header"]
            v = rpc(url, "validators", {"block_id": h})
            print(f"    {_rpc_host(url)}: height {h:,} "
                  f"({time.strftime('%Y-%m-%d', time.gmtime(int(oh['timestamp']) // 10**9))}) total_supply "
                  f"{int(oh['total_supply']) / 1e24:,.0f} NEAR; validators "
                  + ("REFUSED — " + str(v["error"])[:100] if "error" in v else
                     f"{len(v['result']['current_validators'])} with "
                     f"{sum(int(x['stake']) for x in v['result']['current_validators']) / 1e24:,.0f} NEAR"))
        except Exception as e:  # noqa: BLE001
            print(f"    {_rpc_host(url)}: FAILED — {str(e)[:120]}")
    print("\n  solana (GEODNET burn account signatures):")
    try:
        import config as _c                                 # noqa: PLC0415
        url = _c.solana_rpc_endpoints()[0]
        sigs = rpc(url, "getSignaturesForAddress", [GEODNET_SOL_BURN_ACCOUNT, {"limit": 1000}]).get("result") or []
        if sigs:
            print(f"    {_rpc_host(url)}: {len(sigs)} signature(s) on the first page, oldest "
                  f"{time.strftime('%Y-%m-%d', time.gmtime(sigs[-1].get('blockTime') or 0))} — "
                  f"{'a full page: more pages behind it' if len(sigs) == 1000 else 'the whole history'}")
        else:
            print(f"    {_rpc_host(url)}: no signatures")
    except Exception as e:  # noqa: BLE001
        print(f"    FAILED — {str(e)[:120]}")
    print("\n  PASTE BACK the block. Then: python archive_backfill.py (plan), and --run.")


def plume_growthepie():
    """C3 (2026-09-28): Plume's last 7 days of daa and txcount as the API serves them, and the
    transactions per active address. Compare the latest day with www.growthepie.com/chains/plume
    (not reachable from the sandbox). growthepie's backend excludes the current day at source
    (json_creation.download_data), so every row printed is a complete day."""
    head("PLUME — growthepie fundamentals: daily active addresses vs transactions")
    try:
        rows = requests.get("https://api.growthepie.com/v1/fundamentals.json", timeout=TIMEOUT).json()
    except Exception as e:  # noqa: BLE001
        print(f"  UNREACHABLE — {e}")
        return
    by = {}
    for r in rows:
        if r.get("origin_key") == "plume" and r.get("metric_key") in ("daa", "txcount"):
            by.setdefault(r["date"], {})[r["metric_key"]] = float(r["value"])
    for d in sorted(by)[-7:]:
        daa, tx = by[d].get("daa"), by[d].get("txcount")
        per = f"{tx / daa:,.0f} tx/address" if daa and tx else ""
        print(f"  {d}  daa {daa if daa is None else f'{daa:,.0f}':>10}  txcount "
              f"{tx if tx is None else f'{tx:,.0f}':>12}  {per}")
    print("  PASTE BACK the latest line and the site's figure for the same date.")


def chainlink_reward_rates():
    """2026-09-29: Chainlink staking v0.2 yield from the RewardVault's own emission rates.

    getRewardBuckets() (RewardVault.sol 1.0.0 layout: operatorBase, communityBase,
    operatorDelegated; each emissionRate Juels/s, rewardDurationEndsAt, vestedRewardPerToken) and
    each pool's getTotalPrincipal(). Community yield = communityBase / community principal;
    operator yield = (operatorBase + operatorDelegated) / operator principal. Compare with
    Chainlink's published 4.32% community effective and 4.5% operator base (+ delegation)."""
    head("CHAINLINK — staking v0.2 reward rates from the RewardVault")
    from fetch.reward_vault import SEL_GET_REWARD_BUCKETS, SEL_TYPE_AND_VERSION, decode_buckets, decode_string
    from eth_utils import keccak                          # noqa: PLC0415
    sel_principal = "0x" + keccak(text="getTotalPrincipal()").hex()[:8]
    vault = "0x996913c8c08472f584ab8834e925b06D0eb1D813"
    pools = {"community": "0xBc10f2E862ED4502144c7d632a3459F49DFCDB5e",
             "operator": "0xA1d76A7cA72128541E9FCAcafBdA3a92EF94fDc5"}
    word, _ = eth_call(vault, SEL_TYPE_AND_VERSION)
    if not word:
        print("  UNREACHABLE")
        return
    print(f"  typeAndVersion: {decode_string(word)}")
    raw, _ = eth_call(vault, SEL_GET_REWARD_BUCKETS)
    b = decode_buckets(raw)
    now = int(time.time())
    yr = 31_557_600 / 1e18
    for k, (rate, ends, vested) in b.items():
        print(f"  {k:<18} {rate * yr:>14,.0f} LINK/yr  ends "
              f"{time.strftime('%Y-%m-%d', time.gmtime(ends))}{'' if ends > now else '  (ENDED)'}")
    pr = {}
    for k, a in pools.items():
        w, _ = eth_call(a, sel_principal)
        pr[k] = int(w, 16) / 1e18 if w else None
        print(f"  {k} principal {pr[k]:,.0f} LINK" if pr[k] else f"  {k} principal UNREACHABLE")
    act = lambda k: b[k][0] * yr if b[k][1] > now else 0.0  # noqa: E731
    if pr.get("community"):
        print(f"  community yield {act('communityBase') / pr['community']:.3%}  (published 4.32% effective)")
    if pr.get("operator"):
        print(f"  operator yield {(act('operatorBase') + act('operatorDelegated')) / pr['operator']:.3%}"
              f"  (published 4.5% base + delegation)")
    if all(pr.values()):
        tot = sum(act(k) for k in b)
        print(f"  blended {tot / sum(pr.values()):.3%} on {sum(pr.values()):,.0f} LINK; {tot:,.0f} LINK/yr")


def pendle_spendle_fees():
    """2026-09-29: where sPENDLE's 5% instant-unstake fee goes, and what spendle/data carries.

    StakedPendle.instantUnstake sends the fee to feeReceiver (owner-settable). This reads
    feeReceiver() and instantUnstakeFeeRate(), says whether the receiver has code, and prints
    the keys of api-v2.pendle.finance/core/v1/spendle/data so a per-epoch distribution field,
    if there is one, can be wired."""
    head("PENDLE — sPENDLE instant-unstake fee receiver, and the spendle/data fields")
    from eth_utils import keccak                          # noqa: PLC0415
    sp = "0x999999999991E178D52Cd95AFd4b00d066664144"
    sel = lambda sig: "0x" + keccak(text=sig).hex()[:8]  # noqa: E731
    w, _ = eth_call(sp, sel("feeReceiver()"))
    recv = as_address(w) if w else None
    r, _ = eth_call(sp, sel("instantUnstakeFeeRate()"))
    print(f"  feeReceiver {recv or 'UNREACHABLE'}  ({_code(recv, 'ethereum') if recv else '-'})")
    print(f"  instantUnstakeFeeRate {int(r, 16) / 1e18:.2%}" if r else "  instantUnstakeFeeRate UNREACHABLE")
    known = {"0x3dae3d1734ca3c7b3089d4dd03c9876e0a0102b4": "merkleDepositor",
             "0x33305665f69b4642d1275f4ce81c23651674d21c": "externalRewardsDistributor",
             "0x3942f7b55094250644cffda7160226caa349a38e": "vePendleAirdropDistributor"}
    if recv:
        print(f"  receiver is {known.get(recv.lower(), 'NOT a Pendle distributor in deployments/1-core.json')}")
    try:
        d = requests.get("https://api-v2.pendle.finance/core/v1/spendle/data", timeout=TIMEOUT).json()
        print(f"  spendle/data keys: {sorted(d)[:40] if isinstance(d, dict) else type(d).__name__}")
    except Exception as e:  # noqa: BLE001
        print(f"  spendle/data UNREACHABLE — {e}")
    print("  PASTE BACK: the receiver line (to a distributor = staker yield) and the keys.")


def injective():
    head("INJECTIVE — mint module: inflation and annual provisions")
    for host in ("https://sentry.lcd.injective.network", "https://lcd.injective.network"):
        ok = False
        for path in ("/cosmos/mint/v1beta1/inflation", "/cosmos/mint/v1beta1/annual_provisions"):
            try:
                r = requests.get(host + path, timeout=TIMEOUT)
                print(f"  {path:<44} HTTP {r.status_code}  {r.text[:120]}")
                ok = ok or r.ok
            except Exception as e:  # noqa: BLE001
                print(f"  {path:<44} UNREACHABLE — {e}")
        if ok:
            print(f"  (answered by {host})")
            return
    print("  no Injective LCD answered — try another public endpoint")


def near():
    head("NEAR — protocol config (inflation rate)")
    try:
        j = rpc("https://rpc.mainnet.near.org", "EXPERIMENTAL_protocol_config",
                {"finality": "final"})
        res = j.get("result") or {}
        keys = ("max_inflation_rate", "num_blocks_per_year", "protocol_reward_rate",
                "protocol_treasury_account", "epoch_length")
        for k in keys:
            if k in res:
                print(f"  {k:<26} {res[k]}")
        if not any(k in res for k in keys):
            print(f"  unexpected shape — top-level keys: {sorted(res)[:18]}")
    except Exception as e:  # noqa: BLE001
        print(f"  UNREACHABLE — {e}")
    print("\n  Expect ~2.5% (cut from 5% on 2025-10-30), ~32.2m NEAR/yr, 90% validators / 10% treasury.")


def etherfi_sethfi():
    """Does sETHFI COMPOUND against ETHFI, or is it a 1:1 receipt? One block settles it.

    This is the open question behind Ether.fi's locked_tokens / locked_tokens_underlying split.
    It is NOT answerable from documentation with any confidence — a previous note in config
    asserted the compounding shape by ANALOGY with Maple's stSYRUP, which was never checked and
    has since been withdrawn. Two reads in one block answer it outright.

    DECIMALS ARE READ TOO, and that is not gold-plating: comparing a share supply against an
    asset balance is only meaningful if both are scaled the same way. If they differ, the ratio
    is meaningless and the script says so rather than printing a number.
    """
    head("ETHER.FI — is sETHFI a 1:1 receipt, or does it COMPOUND against ETHFI?")
    block, src = eth_block_number()
    if block is None:
        print("  UNREACHABLE — no Ethereum RPC answered eth_blockNumber; nothing else attempted.")
        return
    print(f"  pinned to block {block} ({int(block, 16):,}) via {src}")
    print("  both reads use that block, so the two figures describe ONE state.\n")

    holder = SETHFI[2:].lower().rjust(64, "0")
    reads = {
        "sETHFI.totalSupply()":      (SETHFI, SEL_TOTAL_SUPPLY),
        "ETHFI.balanceOf(sETHFI)":   (ETHFI, SEL_BALANCE_OF + holder),
        "sETHFI.decimals()":         (SETHFI, SEL_DECIMALS),
        "ETHFI.decimals()":          (ETHFI, SEL_DECIMALS),
    }
    got = {}
    for name, (to, data) in reads.items():
        word, where = eth_call(to, data, block)
        if word is None or word in ("0x", None):
            print(f"  {name:<26} UNREACHABLE / empty — {str(where)[:110]}")
            continue
        got[name] = int(word, 16)
        print(f"  {name:<26} {word}")
        print(f"  {'':26} = {got[name]:,} raw")

    shares = got.get("sETHFI.totalSupply()")
    assets = got.get("ETHFI.balanceOf(sETHFI)")
    d_s, d_a = got.get("sETHFI.decimals()"), got.get("ETHFI.decimals()")
    if shares is None or assets is None:
        print("\n  VERDICT: NOT ESTABLISHED — one of the two reads did not return. Do not guess "
              "from the other.")
        return
    print(f"\n  decimals: sETHFI {d_s}   ETHFI {d_a}")
    if d_s is not None and d_a is not None and d_s != d_a:
        print("  VERDICT: NOT COMPARABLE — the two contracts use DIFFERENT decimals, so the ratio "
              "of the raw figures means nothing. Rescale before concluding anything.")
        return
    scale = 10 ** (d_a if d_a is not None else 18)
    print(f"  scaled:   sETHFI shares {shares / scale:,.6f}")
    print(f"            ETHFI assets  {assets / scale:,.6f}")

    if shares == 0:
        print("\n  VERDICT: NOT ESTABLISHED — sETHFI totalSupply is zero, so there is no ratio.")
        return
    ratio = assets / shares
    diff = assets - shares
    print(f"  assets / shares = {ratio:.12f}   (difference {diff:,} raw)")

    # A ratio this close to 1 is a receipt; anything above it is accrual. The tolerance is in RAW
    # UNITS rather than a percentage, because a true 1:1 receipt should agree to the wei and a
    # percentage band would quietly absorb a small real accrual.
    if abs(diff) <= 1:
        print("\n  VERDICT: sETHFI IS A 1:1 RECEIPT — shares and assets agree to within 1 wei.")
        print("  MEANING for the split: locked_tokens and locked_tokens_underlying should track")
        print("  each other almost exactly, and a PERSISTENT GAP between them is itself a finding")
        print("  — stray ETHFI at the contract, a sync problem, or a wrong assumption.")
    elif diff > 1:
        print(f"\n  VERDICT: sETHFI COMPOUNDS — assets exceed shares by {diff:,} raw "
              f"({(ratio - 1) * 100:.4f}%).")
        print(f"  That excess IS the accrued rate: 1 sETHFI currently claims {ratio:.8f} ETHFI.")
        print("  MEANING for the split: a GROWING assets-over-shares ratio is expected and")
        print("  informative. The thing worth watching is the ratio SHRINKING, which would mean")
        print("  rewards stopped or holders are exiting at a discount.")
    else:
        # THE THIRD CASE, WHICH THE QUESTION DID NOT ANTICIPATE. Forcing it into one of the two
        # expected buckets would be the whole error this project keeps correcting.
        print(f"\n  VERDICT: NEITHER — assets are BELOW shares by {abs(diff):,} raw "
              f"({(1 - ratio) * 100:.4f}%).")
        print("  This is not one of the two expected outcomes and must not be filed as either.")
        print("  Shares outstanding exceeding the ETHFI actually held means the contract cannot")
        print("  honour every share at par: a shortfall, a slashing event, a pending withdrawal")
        print("  queue, or a wrong assumption about which contract custodies the stake.")
        print("  DO NOT wire a cross-check on this reading — establish the cause first.")

    print("\n  PASTE BACK both raw values, the decimals and the verdict. This settles the open")
    print("  question on Ether.fi's locked_tokens / locked_tokens_underlying split. NO CROSS-CHECK")
    print("  IS WIRED EITHER WAY until the answer is reviewed — the adapter test fails on purpose")
    print("  if one is added before then.")


def maple_dao_multisig():
    """Is the DAO multisig the "Maple Treasury" Maple's own materials name as the buyback destination?

    THE OPEN P1 QUESTION. The address currently on file as Maple's treasury
    (0xa9466EaBd096449d650D5AEB0dD3dA6F52FD0B19) returned 0.51 SYRUP against the ~75.78m Maple
    reports, and was traced to Maple's v2 protocol FEE treasury — right contract, wrong role. Its
    destination_status is DISPUTED and it stores nothing.

    A BALANCE IN THE TENS OF MILLIONS OF DOLLARS CONFIRMS THE ROLE; a dust balance refutes it just
    as cleanly. That asymmetry is why this is worth one read: both outcomes are informative, and
    neither requires interpretation.

    ** IT CANNOT PRICE ITSELF. ** The threshold is expressed in DOLLARS and the read returns
    TOKENS, so the verdict below is stated in SYRUP against the ~75.78m reference and the dollar
    conversion is left to the reader with a price. Printing a dollar figure from a made-up price
    would be the one way to get this wrong.
    """
    head("MAPLE — is the DAO multisig the treasury that holds repurchased SYRUP?")
    block, src = eth_block_number()
    if block is None:
        print("  UNREACHABLE — no Ethereum RPC answered eth_blockNumber; nothing else attempted.")
        return
    print(f"  pinned to block {block} ({int(block, 16):,}) via {src}")
    print(f"  multisig {MAPLE_DAO_MULTISIG}")
    print(f"  SYRUP    {SYRUP}\n")

    holder = MAPLE_DAO_MULTISIG[2:].lower().rjust(64, "0")
    word, where = eth_call(SYRUP, SEL_BALANCE_OF + holder, block)
    if word is None or word == "0x":
        print(f"  SYRUP.balanceOf(multisig)  UNREACHABLE / empty — {str(where)[:110]}")
        print("\n  VERDICT: NOT ESTABLISHED. The read did not return; do not infer from silence.")
        return
    raw = int(word, 16)
    dword, _ = eth_call(SYRUP, SEL_DECIMALS, block)
    if dword is None or dword == "0x":
        print(f"  SYRUP.balanceOf(multisig)  {raw:,} raw — decimals() did not return, so it "
              f"CANNOT be scaled. No verdict.")
        return
    dec = int(dword, 16)
    bal = raw / (10 ** dec)
    print(f"  SYRUP.decimals()           {dec}")
    print(f"  SYRUP.balanceOf(multisig)  {bal:,.6f} SYRUP")

    ref = 75_780_000
    print(f"\n  reference: Maple's transparency page reports ~{ref:,} SYRUP for the Syrup "
          f"Strategic Fund (77.66M at a later reading).")
    if bal >= ref * 0.5:
        print(f"  VERDICT: CONSISTENT — {bal:,.0f} SYRUP is the same ORDER as the reported fund "
              f"({bal / ref:.2f}x the ~75.78m reference). This supports the multisig being the "
              f"treasury Maple's materials name. Confirm against the transparency page before "
              f"changing the disputed status on the other address.")
    elif bal < 1_000:
        print(f"  VERDICT: REFUTED — {bal:,.6f} SYRUP is dust, the same shape as the 0.51 that "
              f"started this. Not the buyback destination either. The question stays open.")
    else:
        print(f"  VERDICT: INCONCLUSIVE — {bal:,.2f} SYRUP is neither dust nor the reported order "
              f"({bal / ref:.4f}x). Report the figure; do not force it either way.")


# ===== THREE OUTCOMES, NOT TWO — AND A VERDICT YOU CAN CALL IS A VERDICT YOU CAN TEST. =====
#
# ** THE FIRST VERSION WAS A TWO-WAY BRANCH INSIDE A print(), AND IT ASSERTED THE OPPOSITE OF ITS
# OWN NUMBER. ** Anything not above 1.01 fell into an else reading "shares are 0.8524x assets,
# i.e. one share is one locked PENDLE within a percent". 0.8524 is fifteen percent from parity.
# The test that was supposed to cover this checked that the string "VERDICT (direct)" APPEARED —
# presence, not correctness — so the contradiction sailed through.
#
# The missing case is the one that turned out to be true: a share worth MORE than one asset, a
# COMPOUNDING receipt, which is what sETHFI and stSYRUP already do in this book. Below parity the
# share count UNDERSTATES what is locked — the opposite direction from the boost the branch was
# written to catch — and the old text waved it through as confirmation that nothing was wrong.
#
# PULLED OUT OF THE PRINTER so it can be called with numbers. A branch that only ever runs inside
# a script nobody can import is a branch nobody can check.
def share_verdict(shares: float, assets: float) -> tuple[str, str]:
    """(code, sentence) for a share token measured against the assets its contract holds."""
    if assets <= 0:
        return ("not_established",
                "NOT ESTABLISHED — the staking contract holds no PENDLE, which means the lock is "
                "not custodied at this address and this comparison does not apply. Do not read "
                "it as 'shares exceed assets'.")
    ratio = shares / assets
    per_share = assets / shares if shares else float("inf")
    if ratio > 1.01:
        return ("boosted",
                f"BOOSTED OR VIRTUAL BALANCES ARE INCLUDED. The share count is {ratio:.2f}x the "
                f"PENDLE the contract actually holds, and every really-locked PENDLE is in that "
                f"balance — so the excess is not locked tokens. locked_tokens OVERSTATES by this "
                f"factor and the non_comparable flag is correct. THE ASSETS FIGURE IS THE ONE TO "
                f"USE.")
    if ratio < 0.99:
        return ("compounds",
                f"sPENDLE COMPOUNDS. One share redeems for {per_share:.4f} PENDLE, so the share "
                f"count UNDERSTATES what is locked by {(per_share - 1) * 100:.1f}%. Same shape as "
                f"sETHFI and stSYRUP. locked_tokens must read PENDLE.balanceOf(sPENDLE) — the "
                f"ASSETS — and the share count belongs in its own column beside the ratio. This "
                f"is NOT the boosted-balance case: a boost would put this ratio ABOVE one.")
    return ("one_to_one",
            f"A 1:1 RECEIPT — shares are {ratio:.4f}x assets, within a percent of parity, so one "
            f"share really is one locked PENDLE. The boosted balance is a VOTING-WEIGHT construct "
            f"that totalSupply() does not carry, and locked_tokens is measuring what its name "
            f"says. This SETTLES the open P1 where the ceiling test below could not.")


def pendle_spendle_virtual():
    """Does sPENDLE.totalSupply() include the vePENDLE-migration BOOSTED and virtual balances?

    THE OPEN P1. vePENDLE holders converting to sPENDLE received a boosted balance of up to 4x,
    decaying over ~2 years, and Pendle's docs describe a separate "virtual sPENDLE balance" used
    for voting power. If either is inside totalSupply(), locked_tokens OVERSTATES real PENDLE
    locked — by up to 4x, which is the kind of error that still looks plausible on a sheet.

    TWO TESTS, AND THE SECOND ONE IS THE ANSWER. Added 2026-09-22.

    THE CEILING (sPENDLE.totalSupply() vs PENDLE.totalSupply()) was the original and it is weak
    by construction: real locked PENDLE cannot exceed PENDLE's total supply, so a figure ABOVE it
    refutes, and a figure below proves nothing — a 4x boost on a small locked fraction still fits
    under the cap. It is kept because a refutation is worth having whichever test produces it.

    THE DIRECT TEST is sPENDLE.totalSupply() against PENDLE.balanceOf(sPENDLE): shares against
    the ASSETS ACTUALLY HELD by the staking contract. Every real locked PENDLE is in that
    balance. So shares materially above assets means the share count contains something that is
    not locked PENDLE — which is exactly what a boosted or virtual balance is — and shares at or
    below assets means it does not. This settles the question the ceiling could only fail to
    refute, and it is the same shares-versus-assets comparison already running on Ether.fi.

    ** BOTH READS PINNED TO ONE BLOCK. ** Two calls at "latest" can straddle a block boundary,
    and for a ratio of two figures that is the difference between a measurement and a
    coincidence. Same discipline as the Ether.fi read, which was pinned to block 25,982,077.
    """
    head("PENDLE — does sPENDLE.totalSupply() include boosted / virtual balances?")
    block, src = eth_block_number()
    if block is None:
        print("  UNREACHABLE — no Ethereum RPC answered eth_blockNumber; nothing else attempted.")
        return
    print(f"  pinned to block {block} ({int(block, 16):,}) via {src}\n")

    # balanceOf(sPENDLE) — the selector plus the address left-padded to 32 bytes.
    bal_of_spendle = SEL_BALANCE_OF + SPENDLE[2:].lower().rjust(64, "0")

    got = {}
    for name, to, data in (("sPENDLE.totalSupply()", SPENDLE, SEL_TOTAL_SUPPLY),
                           ("PENDLE.balanceOf(sPENDLE)", PENDLE, bal_of_spendle),
                           ("PENDLE.totalSupply()", PENDLE, SEL_TOTAL_SUPPLY),
                           ("sPENDLE.decimals()", SPENDLE, SEL_DECIMALS),
                           ("PENDLE.decimals()", PENDLE, SEL_DECIMALS)):
        word, where = eth_call(to, data, block)
        if word is None or word == "0x":
            print(f"  {name:<24} UNREACHABLE / empty — {str(where)[:100]}")
            continue
        got[name] = int(word, 16)
        print(f"  {name:<24} {got[name]:,} raw")

    sp, pe = got.get("sPENDLE.totalSupply()"), got.get("PENDLE.totalSupply()")
    held = got.get("PENDLE.balanceOf(sPENDLE)")
    ds, dp = got.get("sPENDLE.decimals()"), got.get("PENDLE.decimals()")
    if sp is None or pe is None or ds is None or dp is None:
        print("\n  VERDICT: NOT ESTABLISHED — a read did not return. Do not infer from the others.")
        return
    if ds != dp:
        print(f"\n  VERDICT: NOT COMPARABLE — decimals differ ({ds} vs {dp}). Scaling them the "
              f"same way would be wrong; no ratio is printed.")
        return
    locked, total = sp / (10 ** ds), pe / (10 ** dp)
    print(f"\n  sPENDLE totalSupply  {locked:,.6f}   (shares)")
    if held is not None:
        assets = held / (10 ** dp)
        print(f"  PENDLE held by it    {assets:,.6f}   (assets actually locked)")
    print(f"  PENDLE  totalSupply  {total:,.6f}")
    print(f"  ratio to supply      {locked / total:.6f}")

    # ===== THE DIRECT TEST FIRST, because it can SETTLE the question where the ceiling below
    # can only fail to refute it. Reported before the ceiling so a reader meets the answer
    # before the weaker test that does not give one.
    if held is not None:
        assets = held / (10 ** dp)
        if assets <= 0:
            print("\n  VERDICT (direct): NOT ESTABLISHED — the staking contract holds no PENDLE, "
                  "which means the lock is not custodied at this address and this comparison "
                  "does not apply. Do not read it as 'shares exceed assets'.")
        else:
            code, text = share_verdict(locked, assets)
            print(f"  shares / assets      {locked / assets:.6f}")
            print(f"  assets / share       {assets / locked:.6f}")
            print(f"\n  VERDICT (direct): {text}")
            del code

    if locked > total:
        print(f"\n  VERDICT (ceiling): INCLUDES BOOSTED/VIRTUAL — sPENDLE totalSupply EXCEEDS the entire "
              f"PENDLE supply by {locked / total:.2f}x, which is impossible for real locked "
              f"tokens. locked_tokens is overstated and the non_comparable flag is correct.")
    else:
        print(f"\n  VERDICT (ceiling): NOT REFUTED, AND NOT CONFIRMED — {locked / total:.2%} of PENDLE "
              f"supply. This is a CEILING test and it passed, which does not settle the question: "
              f"a 4x boost on a small locked fraction still fits under the cap. The "
              f"non_comparable flag stays until Pendle's own docs or a virtual-balance read "
              f"settles it.")


# ===== PENDLE — COMPOUNDING OR 1:1 PLUS A QUEUE? SETTLED BY sPENDLE'S OWN EVENT LEDGER. =====
# Added 2026-09-24. Two readings of the same gap (PENDLE held above sPENDLE supply) disagree:
#   COMPOUNDING  stake() mints fewer shares than PENDLE deposited; the gap is accrued yield.
#   1:1 + QUEUE  stake() mints 1:1 (StakedPendle.sol: _transferIn then _mint(amount)); cooldown()
#                BURNS the shares at once and the PENDLE leaves only at finalizeCooldown(), so
#                the gap is PENDLE queued to leave.
# Under 1:1 + QUEUE two identities hold TO THE WEI at one block, from events alone:
#   (1) totalSupply = sum Staked - sum CooldownInitiated + sum CooldownCanceled
#                     - sum instantUnstake gross (Unstaked with fee > 0: amountAfterFee + fee)
#   (2) held - totalSupply = sum CooldownInitiated - sum CooldownCanceled
#                            - sum finalized (Unstaked with fee == 0)
# Under compounding (1) fails: minted shares would be below the Staked amounts. No tolerance.
PENDLE_EVENTS = {
    "Staked": "0x9e71bc8eea02a63969f509818f2dafb9254532904319f9dbda79b67bd34a5f3d",
    "Unstaked": "0x7fc4727e062e336010f2c282598ef5f14facb3de68cf8195c2f23e1454b2b74e",
    "CooldownCanceled": "0x526c2f609254f61e4f8ad7e187f5cd1a08553c70348f25168012b30ae57abf44",
    "CooldownInitiated": "0x810500030f51f04e0a6a7c0323c84654a386b2572d248a7ae15432d4496cc9d1",
}
EIP1967_IMPL_SLOT = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"


def _words(data: str) -> list[int]:
    body = (data or "0x")[2:]
    return [int(body[i:i + 64], 16) for i in range(0, len(body), 64)]


def pendle_compounding_ledger():
    head("PENDLE — does sPENDLE compound, or is the gap an unstake queue? (event ledger, to the wei)")
    block_hex, _ = eth_block_number()
    if block_hex is None:
        print("  UNREACHABLE — no Ethereum RPC answered eth_blockNumber.")
        return
    pin = int(block_hex, 16) - 20
    pin_hex = hex(pin)
    impl = None
    for url in _rpcs_for("ethereum"):
        try:
            j = rpc(url, "eth_getStorageAt", [SPENDLE, EIP1967_IMPL_SLOT, pin_hex])
            if "result" in j:
                impl = as_address(j["result"])
                break
        except Exception:  # noqa: BLE001
            continue
    print(f"  pinned to block {pin:,}; sPENDLE implementation (EIP-1967 slot): {impl or 'not read'}")
    sup_w, _ = eth_call(SPENDLE, SEL_TOTAL_SUPPLY, pin_hex)
    bal_w, _ = eth_call(PENDLE, SEL_BALANCE_OF + SPENDLE[2:].lower().rjust(64, "0"), pin_hex)
    if not sup_w or not bal_w or sup_w == "0x" or bal_w == "0x":
        print("  UNREACHABLE — totalSupply or balanceOf did not return.")
        return
    supply, held = int(sup_w, 16), int(bal_w, 16)
    sums = {"Staked": 0, "CooldownInitiated": 0, "CooldownCanceled": 0,
            "finalized": 0, "instant_gross": 0}
    counts = {}
    for name, topic in PENDLE_EVENTS.items():
        logs, detail = explorer_logs(1, SPENDLE, [topic], 0)
        if logs is None:
            print(f"  {name}: UNAVAILABLE — {detail}. No verdict without every event type.")
            return
        logs = [lg for lg in logs if lg["blockNumber"] <= pin]
        counts[name] = len(logs)
        for lg in logs:
            w = _words(lg["data"])
            if name == "Unstaked":
                after, fee = w[0], w[1]
                if fee == 0:
                    sums["finalized"] += after
                else:
                    sums["instant_gross"] += after + fee
            else:
                sums[name] += w[0]
    print(f"  events to block {pin:,}: {counts}")
    pred_supply = (sums["Staked"] - sums["CooldownInitiated"] + sums["CooldownCanceled"]
                   - sums["instant_gross"])
    pred_queue = sums["CooldownInitiated"] - sums["CooldownCanceled"] - sums["finalized"]
    f = lambda v: f"{v / 1e18:,.6f}"
    print(f"  totalSupply            {f(supply)}")
    print(f"  PENDLE held            {f(held)}   held/supply {held / supply:.6f}")
    print(f"  (1) supply from events {f(pred_supply)}   residual {supply - pred_supply} wei")
    print(f"  (2) queue from events  {f(pred_queue)}   held - supply {f(held - supply)}   "
          f"residual {(held - supply) - pred_queue} wei")
    if supply == pred_supply and held - supply == pred_queue:
        print("  VERDICT: 1:1 + QUEUE, PROVEN — every share was minted 1:1 and the whole gap is "
              "PENDLE in cooldown. Nothing accrues to the share.")
    elif supply == pred_supply:
        print("  VERDICT: shares ARE minted 1:1 (identity 1 exact); the gap is the queue plus "
              f"{f((held - supply) - pred_queue)} PENDLE that arrived without a stake() — "
              "a direct transfer or a path the events above do not cover. Not compounding.")
    else:
        print("  VERDICT: identity (1) FAILS — shares were NOT minted 1:1 against Staked amounts. "
              "Consistent with compounding (or a mint path not in these events). Paste back.")


def uniswap_firepit_threshold():
    """The live threshold() on Uniswap's mainnet Fire Pit — governance STORAGE, not a constant.

    config records that the UNI-burn threshold gating release() is a governance-settable
    parameter: `uint256 public threshold;` with setThreshold() behind onlyThresholdSetter, and the
    Governance Timelock holds thresholdSetter and can appoint a different setter. So the value
    cannot be read from source — only from mainnet storage, at a block.
    """
    head("UNISWAP — live threshold() on the mainnet Fire Pit")
    block, src = eth_block_number()
    if block is None:
        print("  UNREACHABLE — no Ethereum RPC answered eth_blockNumber; nothing else attempted.")
        return
    print(f"  pinned to block {block} ({int(block, 16):,}) via {src}")
    print(f"  fire pit {UNI_FIRE_PIT}\n")

    word, where = eth_call(UNI_FIRE_PIT, SEL_THRESHOLD, block)
    if word is None or word == "0x":
        print(f"  threshold()  UNREACHABLE / empty — {str(where)[:110]}")
        print("\n  VERDICT: NOT ESTABLISHED. An empty return may also mean this contract has no "
              "threshold() at all — check the address before assuming the RPC failed.")
        return
    raw = int(word, 16)
    print(f"  threshold()  {word}")
    print(f"  {'':13}{raw:,} raw")
    # UNI is 18 decimals, but that is an ASSUMPTION about this contract's units rather than a
    # read: threshold() returns a bare uint256 and nothing declares its scale. Both are printed.
    print(f"  {'':13}{raw / 1e18:,.6f} if denominated in UNI at 18 decimals")
    print("\n  VERDICT: READ. Record the raw value and the block in config — it is governance "
          "STORAGE and can change, so a figure without a block is not a fact. The 18-decimal "
          "reading is an ASSUMPTION about units, not something this read establishes.")


def aero_team_rate():
    """AERODROME teamRate() LIVE against config.ISSUER_MINTS (fix round 2, S5). setTeamRate emits no event, so a change
    is seen only by reading the rate: a value other than the last rate_by_flip entry means the team-emission line is
    computed on the wrong rate from the change's flip on — add the entry (with the Safe tx) before the next build."""
    import config                                          # noqa: PLC0415
    head("AERODROME — Minter.teamRate() / team() live vs config.ISSUER_MINTS")
    spec = config.ISSUER_MINTS["Aerodrome"]
    rate = _uint(spec["minter"], "0x" + _sel("teamRate()"), "base")
    team = as_address(_call_word(spec["minter"], "0x" + _sel("team()"), "base"))
    want_rate, want_team = spec["rate_by_flip"][-1][1], spec["wallet"]
    print(f"  Minter {spec['minter']} (base)")
    print(f"  teamRate() {rate}   config: {want_rate} (from the {spec['rate_by_flip'][-1][0]} flip)")
    print(f"  team()     {team}   config: {want_team}")
    if rate is None or team is None:
        print("\n  VERDICT: UNREACHABLE — no Base RPC answered; nothing established.")
    elif rate == want_rate and team.lower() == want_team.lower():
        print("\n  VERDICT: UNCHANGED — the team-emission line's rate and wallet stand.")
    else:
        print("\n  VERDICT: CHANGED — add the new rate (dated at the first flip that paid it, with the setTeamRate "
              "tx) to config.ISSUER_MINTS['Aerodrome']['rate_by_flip'], or the new wallet, before the next build.")


def near_revenue_wallet_flows():
    """NEAR'S THREE REVENUE WALLETS — ALL-TIME INFLOWS AND OUTFLOWS, EACH OUTFLOW TRACED ONE HOP (round 3 B5, Jake
    2026-10-13). NearBlocks v3 /accounts/{a}/receipts (native NEAR, receipt level: a DAO's payout is a receipt inside
    its act_proposal transaction, which /txns does not show) and /accounts/{a}/ft-txns (wNEAR, USDC), paged to the end.
    Every outflow to an account outside the three is followed one hop (that account's receipts): forwarded to a bridge
    -> BRIDGED OUT, NOT RETIRED; anything else -> LEFT THE THREE, NOT RETIRED. Under the rule of 2026-10-10 only NEAR
    still HELD in the three counts as retired. Compare with config.NEAR_REVENUE_OUTFLOWS (research 2026-10-13)."""
    import datetime                                        # noqa: PLC0415

    import config                                          # noqa: PLC0415
    head("NEAR — the three revenue wallets: all-time in / out, every outflow traced (NearBlocks v3)")
    try:
        from dotenv import load_dotenv                    # noqa: PLC0415
        load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
    except ImportError:
        pass
    key = os.environ.get("NEARBLOCKS_API_KEY", "").strip()
    hdr = {"Authorization": f"Bearer {key}"} if key else {}
    base = "https://api.nearblocks.io"
    wallets = tuple(config.PROJECT_BY_NAME["Near"]["nearblocks"]["balance_history"]["accounts"])

    # PACED AS THE FETCHER IS (round 3 run X3, Jake 2026-10-14: two of three wallets answered HTTP 429 and the verdict
    # passed on empty data). NearBlocks' free plan: 6 credits a minute, a page of up to 100 rows is one credit, and a
    # 429 carries no Retry-After — so the probe spends through fetch.nearblocks' own pacer and, on a 429, waits the
    # minute out and asks again (3 times) before it gives up on that read.
    from fetch import nearblocks as nb                     # noqa: PLC0415
    pacer = nb._Pacer()

    def page_all(path, cap=400):
        rows, cursor, limited = [], None, 0
        for _ in range(cap):
            pacer.wait(1)
            try:
                r = requests.get(base + path, params={"limit": 100, **({"next": cursor} if cursor else {})},
                                 headers=hdr, timeout=TIMEOUT)
            except Exception as e:  # noqa: BLE001
                return rows, f"UNREACHABLE ({type(e).__name__})"
            finally:
                pacer.charge(1)
            if r.status_code == 429 and limited < 3:
                limited += 1
                print(f"    (HTTP 429 on {path.split('/')[3] if path.count('/') > 3 else path} — waiting "
                      f"{nb.RATE_LIMIT_WAIT:.0f}s, retry {limited} of 3)")
                nb._sleep(nb.RATE_LIMIT_WAIT + 1)
                continue
            if r.status_code != 200:
                return rows, f"HTTP {r.status_code}"
            body = r.json()
            rows += body.get("data") or []
            cursor = (body.get("meta") or {}).get("next_page")
            if not cursor or not body.get("data"):
                return rows, "complete"
        return rows, f"stopped at {cap} pages"

    def when(r):
        ts = r.get("included_in_block_timestamp") or (r.get("block") or {}).get("block_timestamp") or r.get(
            "block_timestamp")
        return datetime.datetime.utcfromtimestamp(int(ts) / 1e9).strftime("%Y-%m-%d")

    outs, reads = [], []                                     # reads: (what, how, rows) — the verdict's inputs
    for a in wallets:
        rows, how = page_all(f"/v3/accounts/{a}/receipts")
        reads.append((f"{a} receipts", how, len(rows)))
        inn, out = {}, {}
        for r in rows:
            if (r.get("outcome") or {}).get("status") is False:
                continue
            dep = float((r.get("actions_agg") or {}).get("deposit") or 0) / 1e24
            frm, to = r.get("predecessor_account_id"), r.get("receiver_account_id")
            if to == a and frm != a:
                inn[frm] = inn.get(frm, 0.0) + dep
            elif frm == a and to != a and dep > 0:
                out[to] = out.get(to, 0.0) + dep
                if to not in wallets and dep >= 1:
                    outs.append((when(r), a, to, dep, r.get("transaction_hash")))
        print(f"\n  {a}: {len(rows)} receipt(s), {how}")
        print(f"    native IN  {sum(inn.values()):>16,.2f} NEAR — top: "
              + ", ".join(f"{k[:28]} {v:,.0f}" for k, v in sorted(inn.items(), key=lambda x: -x[1])[:4]))
        print(f"    native OUT {sum(out.values()):>16,.2f} NEAR — "
              + (", ".join(f"{k[:28]} {v:,.2f}" for k, v in sorted(out.items(), key=lambda x: -x[1])[:6]) or "none"))
        ft, how2 = page_all(f"/v3/accounts/{a}/ft-txns")
        reads.append((f"{a} ft-txns", how2, None))
        agg = {}
        for r in ft:
            dec = int((r.get("meta") or {}).get("decimals") or 0)
            v = float(r.get("delta_amount") or 0) / 10 ** dec
            k = ((r.get("meta") or {}).get("symbol") or r.get("contract_account_id", "")[:16], r.get("involved_account_id"))
            agg[k] = agg.get(k, 0.0) + v
        print(f"    FT: {len(ft)} row(s), {how2}" + ("" if not agg else " — " + "; ".join(
            f"{s_} {'from' if v > 0 else 'to'} {w[:28]} {abs(v):,.2f}" for (s_, w), v in
            sorted(agg.items(), key=lambda x: -abs(x[1]))[:6])))
    print("\n  EVERY NATIVE OUTFLOW OUTSIDE THE THREE, ONE HOP ON:")
    for d, a, to, dep, tx in sorted(outs):
        nxt, _how = page_all(f"/v3/accounts/{to}/receipts", cap=2)
        reads.append((f"{to} receipts (one hop)", "complete" if _how == "stopped at 2 pages" else _how, len(nxt)))
        fwd = [(r.get("receiver_account_id"), float((r.get("actions_agg") or {}).get("deposit") or 0) / 1e24)
               for r in nxt if r.get("predecessor_account_id") == to]
        bridged = any("bridge" in str(t) for t, _v in fwd)
        verdict = "BRIDGED OUT — not retired" if bridged else "LEFT THE THREE — not retired (destination unclassified)"
        print(f"    {d}  {a[:26]:<26} -> {to[:20]}…  {dep:>12,.2f} NEAR  tx {str(tx)[:12]}…  onward: "
              + (", ".join(f"{t} {v:,.2f}" for t, v in fwd[:3]) or "none seen") + f"  => {verdict}")
    print("\n  VERDICT: " + near_flows_verdict(reads, outs, config.NEAR_REVENUE_OUTFLOWS))


def near_flows_verdict(reads, outs, known_outflows) -> str:
    """The near_revenue_wallet_flows verdict. INCONCLUSIVE whenever a read did not complete (a 429, an error, a page cap)
    or a revenue wallet's receipts came back EMPTY — every one of the three has receipts, so empty is a failed read,
    not a quiet wallet (round 3 run X3). Only on complete data: every 1,000+ NEAR outflow on the config list, or not."""
    bad = [f"{w}: {how}" for w, how, n in reads if how != "complete"] + \
          [f"{w}: 0 rows" for w, how, n in reads if how == "complete" and n == 0 and "one hop" not in w]
    if bad:
        return ("INCONCLUSIVE — no verdict on partial or empty data (" + "; ".join(bad) + "). Re-run the probe; "
                "it waits out a 429 three times per read.")
    known = {(o["date"], round(o["tokens"])) for o in known_outflows}
    new = [o for o in outs if (o[0], round(o[3])) not in known and o[3] >= 1000]
    return ("every outflow of 1,000 NEAR or more is on config.NEAR_REVENUE_OUTFLOWS" if not new else
            f"{len(new)} outflow(s) of 1,000+ NEAR NOT on config.NEAR_REVENUE_OUTFLOWS — add them (dated, traced, "
            f"classified) before reading the buyback: " + "; ".join(f"{o[0]} {o[1]} {o[3]:,.0f}" for o in new))


def near_buyback_inflow_probe():
    """NEAR actual_buyback_tokens — WHAT DID THE NEARBLOCKS CALL RETURN? 2026-09-24.

    The live run stored buyback_fund_balance but nothing for actual_buyback_tokens. This makes
    fetch/nearblocks.py's exact call (same account, action, dates, page size, order), follows the
    cursor the same way, and breaks the answer down instead of summing it: direction (in / out /
    self), sender (one of the two excluded near-intents wallets or not), action kind, deposit.
    A second request without the action filter shows whether inflow arrives as native TRANSFER at
    all, or as FUNCTION_CALLs (wrap.near ft_transfer) the TRANSFER filter never sees.

    NearBlocks' own source (services/account/txn.ts, read 2026-09-24): with no from/to the query
    returns receipts where the account is the SENDER OR the RECEIVER; after_date is exclusive
    (>= start of the NEXT day) and before_date is exclusive (< start of that day). Nothing is
    stored. The key is sent as a Bearer header and never printed.
    """
    head("NEAR — buyback inflow: what NearBlocks' v3 account-txns call actually returns")
    try:
        from dotenv import load_dotenv                    # noqa: PLC0415
        load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
    except ImportError:
        pass
    import config as _config                              # noqa: PLC0415
    import pandas as _pd                                  # noqa: PLC0415

    flow = next(f for f in _config.PROJECT_BY_NAME["Near"]["near_account_flows_retired"]
                if f["metric"] == "actual_buyback_tokens")
    key = os.environ.get(flow["key_env"], "").strip()
    print(f"  {flow['key_env']}: {'set' if key else 'NOT SET'}")
    if not key:
        print("  NO KEY SET — the adapter would have gapped with 'needs an API key'. Set it and re-run.")
        return
    account, action = flow["account"], flow.get("action", "TRANSFER")
    exclude = {s.lower() for s in flow.get("exclude_senders") or []}
    scale = 10 ** int(flow.get("yocto_exponent", 24))
    today = _pd.Timestamp.now("UTC").tz_localize(None).normalize()
    after = (today - _pd.Timedelta(days=35)).strftime("%Y-%m-%d")
    before = (today - _pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    # NearBlocks v3 since 2026-10-13 (v1 retires 2026-10-31): /v3/accounts/{a}/txns, `limit` + opaque `next` cursors
    # (meta.next_page), rows under `data`, no server-side action or after-date filter — both applied here
    from fetch import nearblocks as _nb                    # noqa: PLC0415
    url = flow["base_url"].rstrip("/") + _nb.V3_ACCOUNT_TXNS.format(account=account)
    hdr = {"Authorization": f"Bearer {key}"}
    after_ns = int(_pd.Timestamp(after).value)
    before_ts = str(int(today.value))
    print(f"  GET {url}")
    print(f"  the adapter's window: {after}..{before} (rows before today's 00:00 UTC, before_ts={before_ts})")

    def fetch(params, pages):
        rows, cursor = [], None
        for i in range(pages):
            p = dict(params, **({"next": cursor} if cursor else {}))
            try:
                r = requests.get(url, params=p, headers=hdr, timeout=TIMEOUT)
            except Exception as e:  # noqa: BLE001
                print(f"    page {i + 1}: UNREACHABLE — {str(e).replace(key, '***')}")
                return rows, "unreachable"
            print(f"    page {i + 1}: HTTP {r.status_code}", end="")
            if r.status_code != 200:
                print(f" — {r.text[:300]}")
                return rows, f"http {r.status_code}"
            try:
                body = r.json()
            except ValueError:
                print(f" — NON-JSON: {r.text[:200]}")
                return rows, "non-json"
            if not isinstance(body, dict) or not isinstance(body.get("data"), list):
                print(f" — no `data` list; top level {sorted(body) if isinstance(body, dict) else type(body).__name__}")
                return rows, "shape"
            page = body.get("data") or []
            cursor = (body.get("meta") or {}).get("next_page")
            print(f" — {len(page)} row(s), next cursor {'set' if cursor else 'none'}")
            inside = [r for r in page if isinstance(r, dict) and str(r.get("block_timestamp") or "").isdigit()
                      and int(r["block_timestamp"]) >= after_ns]
            rows += inside
            if not cursor or not page or len(inside) < len(page):
                return rows, "complete"
        return rows, f"stopped at {pages} pages with the cursor still set"

    print(f"\n  A. THE ADAPTER'S CALL — receiver={account}, limit=100, newest first; {action}-only kept:")
    rows, how = fetch({"receiver": account, "limit": 100, "before_ts": before_ts}, 20)
    print(f"    -> {len(rows)} row(s), {how}")
    if rows:
        print(f"    first row keys: {sorted(rows[0]) if isinstance(rows[0], dict) else type(rows[0]).__name__}")
    buckets = {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        snd = str(r.get("signer_account_id") or "").lower()
        rcv = str(r.get("receiver_account_id") or "").lower()
        direction = ("self" if snd == rcv == account else "IN" if rcv == account
                     else "OUT" if snd == account else "neither")
        who = "excluded wallet" if snd in exclude else "other sender"
        kinds_r = [a.get("action") for a in (r.get("actions") or []) if isinstance(a, dict)]
        dep = (float((r.get("actions_agg") or {}).get("deposit") or 0) / scale
               if kinds_r and all(k == action for k in kinds_r) else 0.0)
        k = (direction, who)
        n, s = buckets.get(k, (0, 0.0))
        buckets[k] = (n + 1, s + dep)
    if buckets:
        print("    breakdown (direction, sender) -> rows, NEAR deposited:")
        for (d, w), (n, s) in sorted(buckets.items()):
            print(f"      {d:<8} {w:<16} {n:>6}  {s:>22,.4f}")
    counted_in = buckets.get(("IN", "other sender"), (0, 0.0))
    out_rows = sum(n for (d, _), (n, _s) in buckets.items() if d == "OUT")
    adapter_sum = sum(s for (_d, w), (_n, s) in buckets.items() if w == "other sender")

    print(f"\n  B. SAME WINDOW, NO receiver FILTER — first page only, action kinds seen:")
    raw, how_b = fetch({"limit": 100, "before_ts": before_ts}, 1)
    kinds = {}
    for r in raw:
        for a in (r.get("actions") or []) if isinstance(r, dict) else []:
            if isinstance(a, dict):
                kk = (a.get("action"), a.get("method"))
                kinds[kk] = kinds.get(kk, 0) + 1
    for (kind, method), n in sorted(kinds.items(), key=lambda x: -x[1])[:12]:
        print(f"      {str(kind):<16} {str(method):<28} {n:>4}")

    print("\n  VERDICT (mechanical):")
    if how in ("unreachable", "non-json", "shape") or how.startswith("http"):
        print(f"    THE CALL FAILED ({how}). The adapter logged a FAILED line and gapped.")
    elif not rows:
        print("    THE CALL RAN AND RETURNED NO TRANSFER ROWS in the window. The adapter logged "
              "'0 TRANSFER txn(s) seen … 0 stored'. See B for what the wallet DOES receive.")
    elif counted_in[0] == 0:
        print("    ROWS CAME BACK BUT NONE IS AN INBOUND TRANSFER FROM OUTSIDE THE THREE WALLETS "
              "— everything was excluded or outbound. The adapter logged '… none left after "
              "exclusion'.")
    else:
        print(f"    {counted_in[0]} inbound TRANSFER(s) from outside the three wallets, "
              f"{counted_in[1]:,.4f} NEAR — the adapter SHOULD have stored rows.")
    if out_rows:
        print(f"    ** {out_rows} OUTBOUND row(s) present despite receiver={account} — the adapter drops them "
              f"client-side (receiver check, v3 since 2026-10-13): {adapter_sum:,.4f} NEAR before that check, "
              f"{counted_in[1]:,.4f} truly inbound.")
    print("\n  PASTE BACK. Nothing in fetch/nearblocks.py changes until this has been read.")




def nearblocks_v3_parity():
    """NEARBLOCKS v3 PARITY (Jake 2026-10-13, Part E2; v1 retires 2026-10-31). Nothing is stored; the key is sent as a
    Bearer header and never printed. Paced by fetch/nearblocks.py's own credit pacer.

    1. SUPPLY STATS: /v3/stats read now. The v1 side was removed after N1 (v3's circulating == total, never used) and
       N2 (the lockup history adopted) — fix round 2, N4: no v1 call is left anywhere.
    2. ACCOUNT INFLOWS (the retired near_account_flows reads — actual_buyback_tokens and the two other revenue wallets,
       stored from v1 until 2026-10-07): each series' last 30 stored days re-read on v3 (/v3/accounts/{a}/txns,
       receiver = the wallet, TRANSFER-only transactions, the other two wallets excluded as senders) and compared day
       by day. A difference is named: a mixed-action transaction (v3 list rows carry one aggregated deposit, so v3 leaves
       it out where v1 summed its TRANSFER action) or a transaction v1 counted whose receiver is not the wallet.
    """
    head("NEARBLOCKS v1 -> v3 PARITY — the last 30 stored days, re-read on v3")
    try:
        from dotenv import load_dotenv                    # noqa: PLC0415
        load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
    except ImportError:
        pass
    import pandas as _pd                                  # noqa: PLC0415
    import config as _config                              # noqa: PLC0415
    import store as store_mod                             # noqa: PLC0415
    from fetch import nearblocks as _nb                   # noqa: PLC0415
    key = os.environ.get("NEARBLOCKS_API_KEY", "").strip()
    print(f"  NEARBLOCKS_API_KEY: {'set' if key else 'NOT SET — nothing read'}")
    if not key:
        return
    nb = _nb.NearBlocks()
    spec = _config.PROJECT_BY_NAME["Near"]["nearblocks"]
    base = spec["base_url"].rstrip("/")
    st = store_mod.Store(store_mod.DB_PATH)
    try:
        long = st.load_long()
    finally:
        st.close()
    near = long[long["project"] == "Near"] if not long.empty else long

    def get(path, params=None):
        try:
            return nb._get(base + path, params or {}, key), None
        except Exception as e:  # noqa: BLE001
            return None, str(e).replace(key, "***")[:200]

    # ---- 1. supply stats (v3 only: the v1 call was removed after N1/N2, fix round 2 N4) ----
    print("\n  1. SUPPLY STATS — /v3/stats, read now (v1 retired; its parity call removed, fix round 2 N4)")
    v3, e3 = get("/v3/stats")
    row3 = (v3 or {}).get("data") if isinstance(v3, dict) else None
    if e3 or not isinstance(row3, dict):
        print(f"    v3: {e3 or 'no `data` object'}")
    else:
        scale = 10 ** 24
        tot, circ = (int(str(row3.get(f) or 0)) / scale for f in ("total_supply", "circulating_supply"))
        print(f"    total_supply {tot:,.4f}  circulating_supply {circ:,.4f}  non-circulating {tot - circ:,.0f}")
        print("    N1: v3 reports circulating == total (0 non-circulating) — it is NEVER used; NEAR circulating stays on "
              "our basis (fetch/nearblocks._supply_stats refuses it, tests/test_nearblocks_v3.py asserts it)")

    # ---- 2. account inflows ----
    flows = _config.PROJECT_BY_NAME["Near"].get("near_account_flows_retired") or []
    print("\n  2. ACCOUNT INFLOWS — each stored series' last 30 stored days, re-read on v3")
    for fl in flows:
        m, acct = fl["metric"], fl["account"]
        s = near[(near["metric"] == m) & near["source"].astype(str).str.startswith("nearblocks")]
        s = s.assign(d=_pd.to_datetime(s["date"]).dt.normalize()).sort_values("d").tail(30)
        if s.empty:
            print(f"    {m} ({acct}): nothing stored from NearBlocks — no parity to prove")
            continue
        lo, hi = s["d"].min(), s["d"].max()
        exclude = {x.lower() for x in fl.get("exclude_senders") or []}
        scale = 10 ** int(fl.get("yocto_exponent", 24))
        by_day, mixed, foreign, cursor, pages = {}, {}, {}, None, 0
        before_ts = str(int((hi + _pd.Timedelta(days=1)).value))
        while pages < 200:
            params = {"receiver": acct, "limit": 100, "before_ts": before_ts, **({"next": cursor} if cursor else {})}
            body, err = get(_nb.V3_ACCOUNT_TXNS.format(account=acct), params)
            pages += 1
            if err or not isinstance(body, dict) or not isinstance(body.get("data"), list):
                print(f"    {m}: v3 page {pages} failed — {err or 'no data list'}; PARITY NOT PROVEN")
                break
            rows = body["data"]
            stop = False
            for r in rows:
                ts = int(r.get("block_timestamp") or 0)
                d = _pd.Timestamp(ts, unit="ns").normalize()
                if d < lo:
                    stop = True
                    break
                if str(r.get("signer_account_id") or "").lower() in exclude:
                    continue
                if str(r.get("receiver_account_id") or "").lower() != acct.lower():
                    foreign[d] = foreign.get(d, 0) + 1
                    continue
                kinds = [a.get("action") for a in r.get("actions") or [] if isinstance(a, dict)]
                if kinds and all(k == fl.get("action", "TRANSFER") for k in kinds):
                    by_day[d] = by_day.get(d, 0.0) + float((r.get("actions_agg") or {}).get("deposit") or 0) / scale
                elif fl.get("action", "TRANSFER") in kinds:
                    mixed[d] = mixed.get(d, 0) + 1
            cursor = (body.get("meta") or {}).get("next_page")
            if stop or not cursor or not rows:
                break
        diffs = []
        for d, v in zip(s["d"], s["value"].astype(float)):
            v3v = by_day.get(d, 0.0)
            if abs(v3v - v) > 1e-6 * max(1.0, abs(v)):
                why = ("; ".join(x for x in [f"{mixed[d]} mixed-action txn(s) v3 cannot split" if d in mixed else "",
                                             f"{foreign[d]} row(s) not to the wallet" if d in foreign else ""] if x)
                       or "no cause found in the v3 rows — read by hand")
                diffs.append((d, v, v3v, why))
        print(f"    {m} ({acct}): {len(s)} stored day(s) {lo.date()}..{hi.date()}, {pages} v3 page(s); "
              f"{len(diffs)} day(s) differ")
        for d, v, v3v, why in diffs:
            print(f"      {d.date()}  v1 stored {v:>16,.4f}  v3 {v3v:>16,.4f}  — {why}")
        if diffs:
            print(f"      -> a DIFFERENT BASIS on {len(diffs)} day(s): the v3 rows carry source "
                  f"'{_nb.FLOW_SOURCE_V3}', so a series mixing them with the stored v1 rows reads as a SERIES BREAK")
    # ---- 3. E3: the issuer-side wallets on v3's daily balance history (candidate backfill of C6 / unlocks) ----
    print("\n  3. E3 — lockup.near + contributors.near: v3 stats/balance (amount + amount_staked) vs the stored RPC read")
    accts = ("lockup.near", "contributors.near")
    per = {}
    for a in accts:
        body, err = get(f"/v3/accounts/{a}/stats/balance", {"limit": 60})
        rows = (body or {}).get("data") if isinstance(body, dict) else None
        if err or not isinstance(rows, list):
            print(f"    {a}: {err or 'no data list'} — not compared")
            per = {}
            break
        per[a] = {_pd.Timestamp(r["date"]): (int(str(r.get("amount") or 0)) + int(str(r.get("amount_staked") or 0)))
                  / 10 ** 24 for r in rows if isinstance(r, dict) and r.get("date")}
        print(f"    {a}: {len(rows)} daily row(s), {min(per[a]).date() if per[a] else '-'}..{max(per[a]).date() if per[a] else '-'}")
    s3 = near[near["metric"] == "near_foundation_accounts_tokens"]
    s3 = s3.assign(d=_pd.to_datetime(s3["date"]).dt.normalize()).sort_values("d").tail(30)
    if per and not s3.empty:
        worst = 0.0
        for d, v in zip(s3["d"], s3["value"].astype(float)):
            if all(d in per[a] for a in accts):
                v3v = sum(per[a][d] for a in accts)
                worst = max(worst, abs(v3v - v) / max(1.0, abs(v)))
                if abs(v3v - v) > 1.0:
                    print(f"      {d.date()}  stored (RPC) {v:>18,.2f}  v3 {v3v:>18,.2f}  diff {v3v - v:+,.2f}")
        print(f"    largest relative difference over the overlap: {worst:.6%} — ADOPT the v3 history as the backfill only "
              f"if this is ~0 (the RPC reads mid-day, v3 is the day's close: a small difference is timing, not basis)")
    # ---- 4. E3: NEAR Intents volume on v3 vs the stored DefiLlama series (BUSINESS 1) ----
    print("\n  4. E3 — NEAR Intents volume: v3 /intents/volume-stats vs the stored DefiLlama near_intents_volume_usd")
    body, err = get("/v3/intents/volume-stats", {"limit": 60})
    rows = (body or {}).get("data") if isinstance(body, dict) else None
    if err or not isinstance(rows, list):
        print(f"    {err or 'no data list'} — not compared")
    else:
        vv = {_pd.Timestamp(r["date"]): float(r.get("daily") or 0) for r in rows if isinstance(r, dict) and r.get("date")}
        s4 = near[near["metric"] == "near_intents_volume_usd"]
        s4 = s4.assign(d=_pd.to_datetime(s4["date"]).dt.normalize()).sort_values("d").tail(30)
        both = [(d, float(v), vv[d]) for d, v in zip(s4["d"], s4["value"]) if d in vv]
        print(f"    v3 {len(vv)} day(s); overlap with the stored series {len(both)} day(s)")
        for d, a, b in both[-10:]:
            print(f"      {d.date()}  DefiLlama {a:>16,.0f}  NearBlocks v3 {b:>16,.0f}  ratio {b / a if a else float('nan'):.3f}")
        print("    NearBlocks indexes the intents.near events itself; DefiLlama passes NEAR's own Dune dataset through. "
              "Neither carries FEES — C10's Intents revenue stays on DefiLlama near-intents.")
    print("\n  PASTE BACK. No series switches source on this output alone.")


def aerodrome_lock_inputs():
    """WHICH OF THE THREE READS IS WRONG — four calls, ONE block, on Base.

    ** THE ARITHMETIC IS IMPOSSIBLE AND THE DERIVATION REFUSED, WHICH IS THE SYSTEM WORKING. **
    The run gave voting_power 1,026,941,566 against locked 990,636,223 and permanent
    988,513,072. Decaying voting power CANNOT exceed the amount it derives from — bias is
    `amount * remaining / MAXTIME` with remaining <= MAXTIME — so:

        bias      = vp - permanent   = 38,428,494
        decaying  = locked - permanent = 2,123,151
        ratio                          = 18.1x, where the ceiling is 1.0

    Three candidates, and this probe separates them rather than arguing about them:

    (1) locked_tokens IS THE WRONG DENOMINATOR. It reads AERO.balanceOf(escrow) — tokens the
        escrow HOLDS. VotingEscrow keeps its own accounting in `supply` (line 556, incremented
        at 768 and decremented at 907), which is what the bias is actually computed against. If
        supply() != balanceOf, the escrow holds a different amount from what it has locked, and
        `supply` is the figure this derivation wants.

    (2) ** THE TWO PERMANENT FIGURES ARE NOT THE SAME QUANTITY, AND THIS IS THE SUBTLE ONE. **
        BalanceLogicLibrary.supplyAt returns `bias + _point.permanentLockBalance` — the value
        CHECKPOINTED in _pointHistory, not current storage. permanentLockBalance() returns
        CURRENT storage. VotingEscrow refreshes the point from storage only inside _checkpoint
        (line 699). So totalSupply() and permanentLockBalance() can legitimately disagree, and
        subtracting one from the other is not exactly the decaying bias even when every read is
        correct. Reading epoch() alongside them says how stale the point is.

    (3) A UNITS OR TARGET MISMATCH — the least likely, since all three scale by AERO's 18
        decimals and two of them are calls on the escrow itself, but it is what the first two
        being clean would leave.

    ** PINNED TO ONE BLOCK, because the run read these at three different moments. ** A moving
    target cannot produce a 36m excess on its own, but an unpinned comparison cannot prove that.
    """
    head("AERODROME — which of the three lock reads is wrong? (four calls, one block)")
    # ** eth_block_number RETURNS (block, endpoint), NOT A BARE VALUE. ** The first version
    # tested `blk is None` against the tuple, which is never None — so an unreachable chain fell
    # through and printed "block (None, None)" before making four calls that could not work.
    # Caught by running the script rather than by reading it.
    blk, via = eth_block_number(chain="base")
    if blk is None:
        print("  UNREACHABLE — no Base RPC answered eth_blockNumber; nothing else attempted.")
        return
    print(f"  block {int(blk, 16):,} (via {_rpc_host(via)})\n")
    reads = [
        ("AERO.balanceOf(veAERO)", AERO_TOKEN, SEL_BALANCE_OF + VEAERO[2:].lower().rjust(64, "0"),
         "what locked_tokens reads"),
        ("veAERO.supply()", VEAERO, SEL_VE_SUPPLY, "the escrow's OWN accounting of AERO locked"),
        ("veAERO.totalSupply()", VEAERO, SEL_TOTAL_SUPPLY,
         "what ve_voting_power_tokens reads = bias + CHECKPOINTED permanent"),
        ("veAERO.permanentLockBalance()", VEAERO, SEL_VE_PERMANENT,
         "what permanent_locked_tokens reads = CURRENT storage"),
    ]
    vals = {}
    for label, addr, data, why in reads:
        word, src = eth_call(addr, data, block=blk, chain="base")
        if word is None:
            print(f"  {label:<32} UNREACHABLE  {src[:80]}")
            continue
        raw = int(word, 16)
        vals[label] = raw / 1e18
        print(f"  {label:<32} {raw / 1e18:>18,.2f}   {why}")
    word, _ = eth_call(VEAERO, SEL_VE_EPOCH, block=blk, chain="base")
    if word is not None:
        print(f"  {'veAERO.epoch()':<32} {int(word, 16):>18,}   global checkpoints so far")

    bal = vals.get("AERO.balanceOf(veAERO)")
    sup = vals.get("veAERO.supply()")
    ts = vals.get("veAERO.totalSupply()")
    perm = vals.get("veAERO.permanentLockBalance()")
    print("\n  VERDICT")
    if bal is not None and sup is not None:
        d = bal - sup
        print(f"    balanceOf - supply() = {d:,.2f}"
              + ("  -> THE SAME. locked_tokens is NOT the problem; candidate (1) is dead."
                 if abs(d) < max(1.0, abs(sup) * 1e-9) else
                 "  -> THEY DIFFER. The escrow holds a different amount from what it has "
                 "locked, and supply() is the denominator this derivation wants."))
    if ts is not None and sup is not None:
        print(f"    totalSupply() - supply() = {ts - sup:,.2f}"
              + ("  -> voting power EXCEEDS the locked amount, which is impossible for a "
                 "decaying weight. Candidate (2) or (3)." if ts > sup else
                 "  -> within the locked amount, as it must be."))
    if ts is not None and perm is not None and sup is not None:
        bias, decaying = ts - perm, sup - perm
        print(f"    implied bias = {bias:,.2f}   decaying locked = {decaying:,.2f}")
        if decaying > 0:
            r = bias / decaying
            print(f"    bias / decaying = {r:.3f}"
                  + ("  -> AT OR UNDER 1.0. The inputs reconcile against supply(), so "
                     "locked_tokens was the wrong denominator." if r <= 1.0001 else
                     "  -> STILL ABOVE 1.0. Not the denominator. Look at candidate (2): "
                     "totalSupply() carries the CHECKPOINTED permanent balance and "
                     "permanentLockBalance() is current, so they are not the same quantity."))
    print("\n  PASTE BACK all four values, the block and the epoch. Do NOT adjust the 0-1460 "
          "bound or the formula on the strength of this — it is a diagnosis, not a fix.")


# ===== THE RUN PATH, AS DATA. Added 2026-09-23 after a check was built and never called. =====
#
# ** aerodrome_lock_inputs WAS WRITTEN, TESTED AND PUSHED, AND NEVER RAN. ** The edit that was
# supposed to add it to main()'s list did not match, did nothing, and said nothing — and the
# verification was `'aerodrome_lock_inputs' in dir(module)`, which asks whether the function
# EXISTS, not whether anything calls it. A check that is defined and unreferenced produces no
# output, no error and no failing test: it is invisible in exactly the way a missing check is.
#
# THE LIST IS NOW A MODULE-LEVEL REGISTRY, so that:
#   * it can be inspected by a test rather than read by eye, and
#   * test_every_check_is_reachable_from_main compares it against every function in this file
#     that prints a section header, so forgetting to register the NEXT one fails the suite.
# The ordering is the reporting order and is deliberate: Sky first, because it is the one with
# an open question, and beaconchain last, because it is the slowest.
# ===== FLUID — WHICH OF THE THREE CANDIDATES IS THE FUND? Added 2026-09-24. =====
# The buyback proxy swaps into FLUID (LogBuyback) and a rebalancer later calls
# collectFluidTokensToTreasury, which moves FLUID to the HARDCODED TREASURY_ADDRESS. So the first
# hop is settled by the code; the question the scan answers is the SECOND: does TREASURY_ADDRESS
# keep the FLUID (it is the fund), or pass it on (and to which of the other candidates)?
FLUID_TOKEN = "0x6f40d4A6237C257fff2dB00FA0510DeEECd303eb"
FLUID_BUYBACK_PROXY = "0x9Afb8C1798B93a8E04a18553eE65bAFa41a012F1"
FLUID_CANDIDATES = {
    "0x9afb8c1798b93a8e04a18553ee65bafa41a012f1": "FluidBuybackProxy",
    "0x28849d2b63fa8d361e5fc15cb8abb13019884d09": "TREASURY_ADDRESS",
    "0xfb3102759f2d57f547b9c519db49ce1ffde15db2": "FluidReserveContract",
}
# keccak of the event signatures, from contracts/periphery/buyback/events.sol (checked in tests)
LOGBUYBACK_TOPIC = "0x8f05f94eed0b7316abb05990df81da789c0a1f51415a0ff7e8b03f58826018cb"
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def _hexint(value) -> int:
    """A log's data word as an int; "0x" / "" (empty: a zero-value spam Transfer, a reverted call) is 0, never a crash
    (Jake's probes 2026-10-06 18:21)."""
    from fetch.logscan import hexint                       # noqa: PLC0415
    return hexint(value)


def _pad(addr: str) -> str:
    return "0x" + addr.lower()[2:].rjust(64, "0")


def fluid_buyback_destination():
    """Follow bought FLUID two hops, from Transfer events: proxy -> ?, and that -> ?.

    Also sums LogBuyback.buyAmount where tokenOut == FLUID — the buyback flow itself — so the
    destination totals can be compared against what was bought. Evidence only: nothing here
    writes config, and the candidate is chosen by Jake from the printed table.
    """
    head("FLUID — where does the bought FLUID go? (Transfer events, two hops)")
    buys, d = explorer_logs(1, FLUID_BUYBACK_PROXY, [LOGBUYBACK_TOPIC, None, _pad(FLUID_TOKEN)])
    if buys is None:
        print(f"  UNAVAILABLE — {d}. This check needs an explorer key; the RPC route is capped.")
        return
    bought = sum(int(str(b["data"])[2 + 64:2 + 128] or "0", 16) for b in buys) / 1e18
    print(f"  LogBuyback (tokenOut = FLUID): {len(buys)} event(s), {bought:,.2f} FLUID bought — {d}")

    def hop(src: str, label: str):
        logs, det = explorer_logs(1, FLUID_TOKEN, [TRANSFER_TOPIC, _pad(src), None])
        if logs is None:
            print(f"  {label}: UNAVAILABLE — {det}")
            return {}
        tally = {}
        for lg in logs:
            to = "0x" + lg["topics"][2][-40:].lower()
            tally[to] = tally.get(to, 0) + _hexint(lg["data"])
        total = sum(tally.values()) / 1e18
        print(f"\n  FLUID OUT of {label} ({src}): {total:,.2f} over {len(logs)} transfer(s) — {det}")
        for to, v in sorted(tally.items(), key=lambda kv: -kv[1])[:10]:
            print(f"    {to}  {v / 1e18:>18,.2f}  {v / 1e18 / total:6.1%}  {FLUID_CANDIDATES.get(to, '')}")
        return tally

    first = hop(FLUID_BUYBACK_PROXY, "the buyback proxy")
    treasury = "0x28849d2b63fa8d361e5fc15cb8abb13019884d09"
    if treasury in first:
        hop(treasury, "TREASURY_ADDRESS")
    print("\n  READING IT: if TREASURY_ADDRESS receives the proxy's FLUID and sends little or")
    print("  none onward, it is the fund. If it forwards most of it to the Reserve contract, the")
    print("  Reserve is. PASTE BACK the tables — the choice is recorded in config from them.")


# ===== AETHIR — WHICH CHAIN, WHAT HOLDS ATH, AND WHAT THE EIGENLAYER VAULT COUNTS. 2026-09-24. =====
# Three pools from Aethir's staking page (supplied by Jake). Two public contract registries place
# all three on Ethereum only (Keystone metadata registry ethereum/, 0xtorch datasource chains/1),
# and the Gaming and AI pools are wired on that basis as ATH.balanceOf(pool). This probe confirms
# the chain from bytecode on BOTH chains, and answers what the wiring could not settle offline:
#   - ve pools: token() must be ATH; supply() is the locked total in the ve's own accounting and
#     should equal ATH.balanceOf(pool) (totalSupply() is decaying VOTING POWER — never the lock).
#   - EigenLayer vault: its ATH moves into an EigenLayer strategy (DepositToStrategy), so
#     ATH.balanceOf(vault) can undercount. totalATH / totalDeposited / totalEscrowed and the
#     strategy's own ATH balance are printed side by side so the right measure is CHOSEN from
#     them, not guessed.
#   - eATH is the 1:1 receipt for vault deposits: printed for reconciliation, never summed.
ATH_ETH = "0xbe0Ed4138121EcFC5c0E56B40517da27E6c5226B"
ATH_ARB = "0xc87B37a581ec3257B734886d9d3a581F5A9d056c"
AETHIR_POOLS = {
    "EigenLayer ATH Vault": "0x3cFc70a2999a6C35A6A908D634E9B1fb85B98Ab0",
    "Gaming Pool": "0x6F5c81fe067AE25AFD52218F140a73D51f0C6B31",
    "AI Pool": "0x784BC33B9f8fC8e8dE76Dbd3c7b393D747D60bc4",
    # not one of Aethir's three: the only address DefiLlama counts as Aethir staking. Printed
    # so it is seen whether it holds ATH of its own (a fourth pool) or feeds one of the three.
    "DefiLlama staking owner (wrapper)": "0x3f69Bb14860f7F3348Ac8A5f0D445322143F7feE",
}
EATH = {"ethereum": "0x68ff002b30360d3c613c2d6bc7e8c3e1f94883b9",
        "arbitrum": "0x1903aa5b603819b9debd2f4b202b686e9e393aff"}
# (SELECTORS_AETHIR is declared with the other selector tables, near the top.)


def _code(addr: str, chain: str) -> str:
    for url in _rpcs_for(chain):
        try:
            j = rpc(url, "eth_getCode", [addr, "latest"])
            if "result" in j:
                return "CODE" if j["result"] not in ("0x", "0x0", "") else "no code"
        except Exception:  # noqa: BLE001
            continue
    return "UNREACHABLE"


def _uint(to: str, data: str, chain: str):
    word, _ = eth_call(to, data, chain=chain)
    return None if not word or word == "0x" else int(word, 16)


def _bal(token: str, holder: str, chain: str):
    return _uint(token, SEL_BALANCE_OF + holder.lower()[2:].rjust(64, "0"), chain)


def _raw_code(addr: str, chain: str) -> str | None:
    for url in _rpcs_for(chain):
        try:
            j = rpc(url, "eth_getCode", [addr, "latest"])
            if "result" in j:
                return j["result"]
        except Exception:  # noqa: BLE001
            continue
    return None


def _slot(addr: str, slot: str, chain: str) -> str | None:
    for url in _rpcs_for(chain):
        try:
            j = rpc(url, "eth_getStorageAt", [addr, slot, "latest"])
            if "result" in j:
                return j["result"]
        except Exception:  # noqa: BLE001
            continue
    return None


# mint(address,uint256), mint(uint256), mintTo(address,uint256), issue(uint256) — the selectors a
# mint path is usually reached by; PUSH4 <selector> (0x63…) in the dispatcher is how it shows.
MINT_SELECTORS = {"40c10f19": "mint(address,uint256)", "a0712d68": "mint(uint256)",
                  "449a52f8": "mintTo(address,uint256)", "cc872b66": "issue(uint256)"}
EIP1967_IMPL = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"


# Axelar's Interchain Token Service, the same address on every EVM chain, and its InterchainToken
# implementation (axelarnetwork/axelar-contract-deployments@c30f3359 axelar-chains-config/info/
# mainnet.json, chains.ethereum/arbitrum.contracts.InterchainTokenService.address / .interchainToken).
AXELAR_ITS = "0xb5fb4be02232b1bba4dc8f81dc24c26980de9e3c"
AXELAR_INTERCHAIN_TOKEN_IMPL = "0x7f9f70da4af54671a6abac58e705b5634cac8819"


def _sel(sig: str) -> str:
    from eth_utils import keccak                           # noqa: PLC0415
    return keccak(text=sig).hex().removeprefix("0x")[:8]


def _dispatches(code: str, sig: str) -> bool:
    return ("63" + _sel(sig)) in (code or "").lower()


def _call_word(to: str, data: str, chain: str) -> str | None:
    word, _ = eth_call(to, data, chain=chain)
    return None if not word or word == "0x" else word


def _eip1167_impl(code: str) -> str | None:
    """The implementation an EIP-1167 minimal proxy delegates to (363d3d373d3d3d363d73<20 bytes>5af4…)."""
    c = (code or "").lower().removeprefix("0x")
    if c.startswith("363d3d373d3d3d363d73") and c[60:64] == "5af4":
        return "0x" + c[20:60]
    return None


def aethir_mint_path():
    """Jake 2026-10-01: Aethir's gross_issuance_tokens is a DECLARED ZERO (ATH pre-minted) unless a
    token contract shows a mint path. His first run: Ethereum ATH dispatches mint(uint256) (8,806 bytes,
    not EIP-1967, totalSupply 42bn) — and the old summary line wrongly said "no mint selector". Now the
    verdict is computed from what is read:
      ETHEREUM  which mint functions are dispatched; a cap (cap() / maxSupply() / MAX_SUPPLY()) and
                whether totalSupply already equals it; who may mint (owner(), MINTER_ROLE holders).
      ARBITRUM  45 bytes = an EIP-1167 minimal proxy: followed to its implementation, which is checked
                for mint/burn and against Axelar's InterchainToken; interchainTokenService() read through
                the proxy. Axelar ITS mint/burn moves supply between chains — it creates none."""
    head("AETHIR — does either ATH contract carry a mint path? (verdict from the reads)")
    verdicts = []
    # ---- Ethereum
    eth = "0xbe0Ed4138121EcFC5c0E56B40517da27E6c5226B"
    code = _raw_code(eth, "ethereum") or ""
    ts = _uint(eth, "0x18160ddd", "ethereum")
    print(f"  ETHEREUM {eth}: {len(code) // 2 - 1:,} bytes; totalSupply "
          f"{'n/a' if ts is None else f'{ts / 1e18:,.0f}'}")
    mints = [sig for sig in ("mint(uint256)", "mint(address,uint256)", "mintTo(address,uint256)") if _dispatches(code, sig)]
    print(f"    mint functions dispatched: {mints or 'NONE'}")
    cap = None
    for sig in ("cap()", "maxSupply()", "MAX_SUPPLY()", "totalSupplyCap()"):
        if _dispatches(code, sig):
            v = _uint(eth, "0x" + _sel(sig), "ethereum")
            print(f"    {sig} = {'n/a' if v is None else f'{v / 1e18:,.0f}'}")
            cap = v if v is not None else cap
    if cap is None:
        print("    no cap function dispatched (cap()/maxSupply()/MAX_SUPPLY()/totalSupplyCap())")
    owner = _call_word(eth, "0x" + _sel("owner()"), "ethereum") if _dispatches(code, "owner()") else None
    if owner:
        print(f"    owner() = 0x{owner[-40:]}  (code: {_code('0x' + owner[-40:], 'ethereum')})")
    if _dispatches(code, "MINTER_ROLE()") and _dispatches(code, "getRoleMemberCount(bytes32)"):
        role = (_call_word(eth, "0x" + _sel("MINTER_ROLE()"), "ethereum") or "").removeprefix("0x")
        n = _uint(eth, "0x" + _sel("getRoleMemberCount(bytes32)") + role, "ethereum") or 0
        holders = [("0x" + (_call_word(eth, "0x" + _sel("getRoleMember(bytes32,uint256)") + role
                                       + hex(i)[2:].rjust(64, "0"), "ethereum") or "0" * 64)[-40:]) for i in range(n)]
        print(f"    MINTER_ROLE holders ({n}): {holders}")
    elif _dispatches(code, "hasRole(bytes32,address)"):
        print("    AccessControl present (hasRole) but not enumerable — role holders need the RoleGranted logs")
    if not mints:
        verdicts.append("ETHEREUM: no mint function dispatched — no mint path")
    elif cap is not None and ts is not None and ts >= cap:
        verdicts.append(f"ETHEREUM: mint dispatched but totalSupply {ts / 1e18:,.0f} = the hard cap "
                        f"{cap / 1e18:,.0f} — MINTING IMPOSSIBLE; the declared zero stands")
    else:
        verdicts.append("ETHEREUM: MINT PATH EXISTS and no reached cap was read — record who can mint (above) "
                        "and WATCH totalSupply; the declared zero holds only while it stays at 42bn")
    # ---- Arbitrum
    arb = "0xc87B37a581ec3257B734886d9d3a581F5A9d056c"
    acode = _raw_code(arb, "arbitrum") or ""
    impl = _eip1167_impl(acode)
    ats = _uint(arb, "0x18160ddd", "arbitrum")
    print(f"\n  ARBITRUM {arb}: {len(acode) // 2 - 1:,} bytes; totalSupply "
          f"{'n/a' if ats is None else f'{ats / 1e18:,.0f}'}; "
          + (f"EIP-1167 minimal proxy -> {impl}" if impl else "not an EIP-1167 proxy"))
    target = _raw_code(impl, "arbitrum") if impl else acode
    am = [sig for sig in ("mint(address,uint256)", "burn(address,uint256)") if _dispatches(target, sig)]
    print(f"    implementation dispatches: {am or 'no mint/burn'}")
    its = _call_word(arb, "0x" + _sel("interchainTokenService()"), "arbitrum")
    its = ("0x" + its[-40:]).lower() if its else None
    tid = _call_word(arb, "0x" + _sel("interchainTokenId()"), "arbitrum")
    print(f"    interchainTokenService() = {its}; interchainTokenId() = {tid}")
    axelar = (impl or "").lower() == AXELAR_INTERCHAIN_TOKEN_IMPL or its == AXELAR_ITS
    if not am:
        verdicts.append("ARBITRUM: no mint/burn in the implementation — no mint path")
    elif axelar:
        verdicts.append("ARBITRUM: Axelar ITS InterchainToken (implementation and/or service match Axelar's "
                        "registry) — mint/burn by its token manager when ATH bridges; it MOVES supply between "
                        "chains and creates none; the declared zero stands for this chain")
    else:
        verdicts.append("ARBITRUM: mint/burn present and NOT matched to Axelar's InterchainToken — classify "
                        "before relying on the declared zero")
    print("\n  VERDICT:")
    for v in verdicts:
        print(f"    {v}")
    print("  PASTE BACK all lines.")



def aethir_staking_probe():
    head("AETHIR — the three staking pools: chain, ATH held, and what the vault counts")
    fmt = lambda v: "n/a" if v is None else f"{v / 1e18:,.2f}"
    for label, addr in AETHIR_POOLS.items():
        print(f"\n  {label}  {addr}")
        for chain, ath in (("ethereum", ATH_ETH), ("arbitrum", ATH_ARB)):
            code = _code(addr, chain)
            line = f"    {chain:<9} {code:<11}"
            if code == "CODE":
                line += f" ATH.balanceOf = {fmt(_bal(ath, addr, chain))}"
            print(line)
        if label in ("Gaming Pool", "AI Pool"):
            tok = _uint(addr, SELECTORS_AETHIR["token()"], "ethereum")
            print(f"    ve token() = {None if tok is None else '0x' + hex(tok)[2:].rjust(40, '0')}"
                  f"   (must be ATH {ATH_ETH.lower()})")
            print(f"    ve supply() = {fmt(_uint(addr, SELECTORS_AETHIR['supply()'], 'ethereum'))}"
                  f"   (should equal ATH.balanceOf above)")
        if label == "EigenLayer ATH Vault":
            for sig in ("totalATH()", "totalDeposited()", "totalEscrowed()"):
                print(f"    {sig:<17} = {fmt(_uint(addr, SELECTORS_AETHIR[sig], 'ethereum'))}")
            strat = _uint(addr, SELECTORS_AETHIR["aethirStrategy()"], "ethereum")
            if strat:
                s_addr = "0x" + hex(strat)[2:].rjust(40, "0")
                print(f"    aethirStrategy() = {s_addr}; ATH.balanceOf(strategy) = "
                      f"{fmt(_bal(ATH_ETH, s_addr, 'ethereum'))}")
    for chain, a in EATH.items():
        print(f"\n  eATH totalSupply on {chain:<9} = {fmt(_uint(a, SEL_TOTAL_SUPPLY, chain))}  "
              f"(receipt, 1:1 — reconcile against the vault, NEVER add)")
    print("\n  PASTE BACK. The vault's locked_tokens leg is chosen from these numbers; the two")
    print("  ve pools are already wired as ATH.balanceOf(pool) on Ethereum.")


# ===== AETHIR — IS THE WRAPPER AT 0x3f69… INDEPENDENT, OR WHAT THE POOLS LOCK? 2026-09-24. =====
# Jake's probe: the Gaming and AI pools report supply() 369.45M and 415.94M but hold 264.95 and
# 0.00 ATH; the wrapper holds 808.69M ATH. On a Curve-style Voting Escrow supply() is TOKENS
# LOCKED (totalSupply() is the voting power), so the pools are holding ~785M of SOMETHING — and
# if that something is the wrapper's receipt, the wrapper's ATH is what backs the pools and
# adding the two would count the same ATH twice. The wrapper's ABI (Keystone registry):
# aethir(), stAethir(), veAethir(), wrap(), wrapFor(), unwrap(); its source is verified but not
# reachable from the build environment. So this reads the addresses and balances that decide it.
AETHIR_WRAPPER = "0x3f69Bb14860f7F3348Ac8A5f0D445322143F7feE"
AETHIR_VE_POOLS = {"Gaming Pool": "0x6F5c81fe067AE25AFD52218F140a73D51f0C6B31",
                   "AI Pool": "0x784BC33B9f8fC8e8dE76Dbd3c7b393D747D60bc4"}


def aethir_wrapper_relationship():
    head("AETHIR — wrapper 0x3f69… vs the Gaming/AI ve pools: independent, or the same ATH?")
    fmt = lambda v: "n/a" if v is None else f"{v / 1e18:,.2f}"
    addr = lambda v: None if v is None else "0x" + hex(v)[2:].rjust(40, "0")
    wr = {k: addr(_uint(AETHIR_WRAPPER, SELECTORS_AETHIR[f"{k}()"], "ethereum"))
          for k in ("aethir", "stAethir", "veAethir")}
    print(f"  wrapper.aethir()   = {wr['aethir']}   (ATH is {ATH_ETH.lower()})")
    print(f"  wrapper.stAethir() = {wr['stAethir']}")
    print(f"  wrapper.veAethir() = {wr['veAethir']}")
    ath_in_wrapper = _bal(ATH_ETH, AETHIR_WRAPPER, "ethereum")
    st_supply = _uint(wr["stAethir"], SEL_TOTAL_SUPPLY, "ethereum") if wr["stAethir"] else None
    print(f"  ATH held by wrapper     {fmt(ath_in_wrapper)}")
    print(f"  stAethir totalSupply    {fmt(st_supply)}")
    locked_total, pool_tokens = 0, {}
    for label, pool in AETHIR_VE_POOLS.items():
        tok = addr(_uint(pool, SELECTORS_AETHIR["token()"], "ethereum"))
        sup = _uint(pool, SELECTORS_AETHIR["supply()"], "ethereum")
        pool_tokens[label] = tok
        held_st = _bal(wr["stAethir"], pool, "ethereum") if wr["stAethir"] else None
        print(f"\n  {label} {pool}\n    token() = {tok}\n    supply() = {fmt(sup)}   "
              f"stAethir held = {fmt(held_st)}   ATH held = {fmt(_bal(ATH_ETH, pool, 'ethereum'))}")
        print(f"    is wrapper.veAethir(): {bool(wr['veAethir']) and pool.lower() == wr['veAethir']}")
        locked_total += sup or 0
    st = (wr["stAethir"] or "").lower()
    locks_receipt = [l for l, t in pool_tokens.items() if t and t == st]
    locks_ath = [l for l, t in pool_tokens.items() if t and t == ATH_ETH.lower()]
    print(f"\n  pools' supply() summed  {fmt(locked_total)}")
    if locks_receipt and len(locks_receipt) == len(AETHIR_VE_POOLS):
        print("  VERDICT: THE SAME ATH. Both pools lock stAethir, the wrapper's receipt, and the "
              "wrapper holds the ATH behind it. Read ATH.balanceOf(wrapper) as the aggregate; "
              "the pools are a breakdown of it and must NOT be added to it.")
    elif locks_ath and len(locks_ath) == len(AETHIR_VE_POOLS):
        print("  VERDICT: INDEPENDENT BY TOKEN — the pools lock ATH directly, yet hold almost none; "
              "their supply() is ATH held elsewhere. Paste back; do not wire either.")
    else:
        print("  VERDICT: NOT SETTLED BY TOKEN ADDRESS — the pools lock "
              f"{sorted(set(t for t in pool_tokens.values() if t))}, neither ATH nor the wrapper's "
              "stAethir for both. Paste back.")
    print("  The EigenLayer vault (strategy 777.29M ATH) is a separate question: this check does "
          "not touch it.")


def _decode_string(word_hex: str) -> str | None:
    """A dynamic `string` return: 32-byte offset, then 32-byte length, then the UTF-8 bytes."""
    body = (word_hex or "")[2:]
    if len(body) < 128:
        return None
    try:
        length = int(body[64:128], 16)
        data = bytes.fromhex(body[128:128 + length * 2])
        return data.decode("utf-8", errors="replace")
    except (ValueError, IndexError):
        return None


# ===== AETHIR — WHAT IS 0x1b49f587…, THE TOKEN BOTH VE POOLS ACTUALLY LOCK? 2026-09-24. =====
# Jake's read: pool.token() on BOTH the Gaming and AI pools returns 0x1b49f587…, confirmed
# NEITHER ATH nor the wrapper's stAethir (0xc96aa65f…). The Keystone registry's verified ABI for
# it names the contract "VeAethir" and shows a PLAIN mintable/burnable OpenZeppelin ERC-20 plus
# Ownable — balanceOf/transfer/approve, mint(address,uint256), burn(address,uint256), owner() —
# and NO asset(), underlying(), totalAssets(), convertToAssets() or any other redeemable-
# underlying accessor. So from the ABI alone this is NOT an ERC-4626 vault: there is no on-chain
# claim it redeems for. The four accessors are called anyway, LIVE, because a downloaded ABI is
# not proof of absence — only an on-chain revert/empty answer is.
#
# WHAT REMAINS OPEN IS WHO MINTS IT AND WHY. mint()/burn() are owner-gated, so VeAethir's supply
# is exactly as trustworthy as its owner()'s behaviour — not self-evidently backed by anything,
# unlike ATH.balanceOf() or a vault's totalAssets(). This reads owner(), checks whether it is the
# wrapper (0x3f69…) or one of the pools, and checks the wrapper's OWN veAethir() getter against
# this address — the direct on-chain link (or refutation) the wrapper's ABI offers.
VE_AETHIR = "0x1B49F587feca530a7Bf7Cf2bD3fBda780e1B7490"
SEL_NAME = "0x06fdde03"      # keccak("name()")[:4]
SEL_SYMBOL = "0x95d89b41"    # keccak("symbol()")[:4]


def aethir_veaethir_probe():
    head("AETHIR — 0x1b49f587… ('VeAethir'), what both ve pools actually lock")
    fmt = lambda v: "n/a" if v is None else f"{v / 1e18:,.2f}"
    S = SELECTORS_AETHIR

    name = _decode_string(eth_call(VE_AETHIR, SEL_NAME, chain="ethereum")[0] or "")
    symbol = _decode_string(eth_call(VE_AETHIR, SEL_SYMBOL, chain="ethereum")[0] or "")
    decimals = _uint(VE_AETHIR, SEL_DECIMALS, "ethereum")
    supply = _uint(VE_AETHIR, SEL_TOTAL_SUPPLY, "ethereum")
    owner_word, _ = eth_call(VE_AETHIR, S["owner()"], chain="ethereum")
    owner = as_address(owner_word)
    print(f"  name()     {name!r}")
    print(f"  symbol()   {symbol!r}")
    print(f"  decimals() {decimals}")
    print(f"  totalSupply() {fmt(supply)}")
    print(f"  owner()    {owner}")

    print("\n  ERC-4626-style accessors, called LIVE (not inferred from the ABI):")
    no_accessor = True
    for sig in ("asset()", "underlying()", "totalAssets()"):
        word, where = eth_call(VE_AETHIR, S[sig], chain="ethereum")
        if word and word != "0x":
            print(f"    {sig:<16} RETURNED {word} — a redeemable-underlying accessor EXISTS. "
                  f"The 'plain accounting token' reading below is WRONG.")
            no_accessor = False
        else:
            print(f"    {sig:<16} no data / reverted — {str(where)[:80]}")
    if no_accessor:
        print("  CONFIRMED LIVE: no redeemable-underlying accessor answers. VeAethir is not a "
              "vault over any single on-chain balance; treat it as an accounting token.")

    print(f"\n  owner() code check: {_code(owner, 'ethereum') if owner else 'n/a'}")
    is_wrapper = bool(owner) and owner.lower() == AETHIR_WRAPPER.lower()
    print(f"  owner() == the 0x3f69… wrapper: {is_wrapper}")
    for label, pool in AETHIR_VE_POOLS.items():
        is_pool = bool(owner) and owner.lower() == pool.lower()
        print(f"  owner() == {label}: {is_pool}")

    # THE WRAPPER'S OWN GETTER, the direct link (or refutation) its ABI offers.
    wrapper_ve_word, _ = eth_call(AETHIR_WRAPPER, S["veAethir()"], chain="ethereum")
    wrapper_ve = as_address(wrapper_ve_word)
    print(f"\n  wrapper.veAethir() = {wrapper_ve}")
    matches_wrapper_getter = bool(wrapper_ve) and wrapper_ve.lower() == VE_AETHIR.lower()
    print(f"  wrapper.veAethir() == 0x1b49f587…: {matches_wrapper_getter}")

    if supply is not None:
        # LIKE FOR LIKE (Round G 2.9, Jake 2026-10-18: "VeAethir 815.05M vs 785.39M across pools — reconcile
        # on-chain"): the old line compared today's totalSupply with the pools' supply() of 2026-09-24. Every holder is
        # now read at ONE block — aethir_veaethir_reconcile.
        print(f"\n  VeAethir.totalSupply() = {fmt(supply)} — reconciled holder by holder at one block in "
              f"aethir_veaethir_reconcile (the 785.39M was the pools' supply() on 2026-09-24, another day).")

    print("\n  READING IT:")
    if matches_wrapper_getter and is_wrapper:
        print("  The wrapper NAMES this contract as its veAethir() and IS its owner() — the "
              "wrapper is the sole minter. Whether minting is 1:1 against ATH wrapped is NOT "
              "established by this probe (that needs the wrapper's mint call sites / a Mint "
              "event trace on VeAethir correlated with the wrapper's Wrap events) — paste back "
              "and that trace is the next step, not a figure to wire.")
    elif matches_wrapper_getter and not is_wrapper:
        print("  The wrapper NAMES this contract as its veAethir() but is NOT its owner() — the "
              "getter is stale or descriptive only; minting authority sits elsewhere. Paste back.")
    elif is_wrapper:
        print("  The wrapper IS the owner (sole minter) even though its own veAethir() getter "
              "points elsewhere — an inconsistency worth flagging to Aethir, not resolving here.")
    else:
        print("  Owner is NEITHER the wrapper NOR either ve pool. VeAethir is minted at the "
              "discretion of a THIRD party this probe has not identified. Its supply is an "
              "accounting record with no on-chain proof of what backs it. DO NOT WIRE "
              "locked_tokens from pool.supply() until owner()'s identity and mint history are "
              "understood — a plausible-sounding guess here is exactly the error class this "
              "project exists to catch.")


# ===== GEODNET — IS THERE A STAKING CONTRACT AT ALL? 2026-09-24. =====
# GEODNET's own GIPs describe TWO mechanisms: GEOD "staked in a SuperHex" (a per-hex bounty whose
# success test is a station hitting 90% RRR — GIP5) and "locked GEOD" that sets a veNFT's voting
# power (the governance-platform GIP). No address for either is published anywhere this project
# can read. This scan looks for them by BEHAVIOUR: GEOD Transfer destinations on Polygon over a
# recent window, ranked by volume, marked contract vs EOA by bytecode, with the count of
# transfers that are whole multiples of 1,000 GEOD (SuperHex increments). Candidates only —
# nothing is wired from this without GEODNET's own material naming the address.
GEOD_POLYGON = "0xAC0F66379A6d7801D7726d5a943356A172549Adb"


BLOCKSCOUT_ETH_HOLDERS = "https://eth.blockscout.com/api/v2/tokens/{token}/holders"


def aethir_veaethir_reconcile():
    """ROUND G 2.9 (Jake 2026-10-18: "Aethir locked tokens don't reconcile (VeAethir 815.05M vs 785.39M across pools);
    reconcile on-chain"). At ONE pinned block: veAethir.totalSupply(), ATH.balanceOf(wrapper), each pool's
    veAethir.balanceOf and supply(), and balanceOf of EVERY holder Blockscout lists (eth.blockscout.com /api/v2, robots
    allow /api; ~2,400 holders, 50 a page) through Multicall3. The listing only says WHO to ask — every balance is the
    chain's own answer at the block, and the holders' sum must equal totalSupply to the wei or the gap is printed.
    Read 2026-10-18, block 26,219,743: totalSupply 816,251,691.359614 = ATH.balanceOf(wrapper) (0 wei apart) = the sum
    of 2,361 holders (0 wei apart); AI pool 419,432,897.37 + Gaming pool 373,288,683.47 = 792,721,580.84 locked (each
    balanceOf = its supply() to the wei); 23,530,110.52 veAethir OUTSIDE both pools in 2,358 wallets (largest an EOA
    0xc060dD98… 14,855,179.24; Uniswap V4's PoolManager 177,068.93 — veAethir trades); owner() = the wrapper."""
    import time as _time                                   # noqa: PLC0415
    head("AETHIR — veAethir reconciled holder by holder at one block")
    fmt = lambda v: f"{v / 1e18:,.6f}"  # noqa: E731
    holders, params, pages = [], {}, 0
    while True:
        try:
            r = requests.get(BLOCKSCOUT_ETH_HOLDERS.format(token=VE_AETHIR), params=params, timeout=TIMEOUT,
                             headers=_ua())
            r.raise_for_status()
            j = r.json()
        except Exception as e:  # noqa: BLE001
            print(f"  UNAVAILABLE — eth.blockscout.com holders page {pages + 1}: {type(e).__name__}: {str(e)[:120]}")
            return
        holders += [i["address"]["hash"] for i in j.get("items") or ()]
        pages += 1
        params = j.get("next_page_params") or None
        if not params or pages >= 200:
            break
        _time.sleep(0.6)                                   # polite: ~1.5 pages a second
    if params:
        print(f"  STOPPED at {pages} pages ({len(holders):,} holders) — the reconciliation below is NOT complete")
    head_hex = None
    for url in _rpcs_for("ethereum"):
        try:
            head_hex = rpc(url, "eth_blockNumber").get("result")
            if head_hex:
                break
        except Exception:  # noqa: BLE001
            continue
    if not head_hex:
        print("  UNREACHABLE — no Ethereum RPC answered eth_blockNumber.")
        return
    blk = hex(int(head_hex, 16) - 5)
    word = lambda a: SEL_BALANCE_OF + a.lower()[2:].rjust(64, "0")  # noqa: E731
    fixed = [(VE_AETHIR, SEL_TOTAL_SUPPLY), (ATH_ETH, word(AETHIR_WRAPPER))]
    pools = list(AETHIR_VE_POOLS.items())
    fixed += [(VE_AETHIR, word(a)) for _, a in pools] + [(a, "0x047fc9aa") for _, a in pools]   # supply()
    res = _batch_eth_calls("ethereum", fixed + [(VE_AETHIR, word(h)) for h in holders], block=blk)
    val = [None if x is None else int(x, 16) for x in res]
    if any(v is None for v in val[:len(fixed)]):
        print("  UNAVAILABLE — a fixed read returned nothing: " + str(val[:len(fixed)]))
        return
    total, wrapped = val[0], val[1]
    in_pool = val[2:2 + len(pools)]
    pool_supply = val[2 + len(pools):len(fixed)]
    bals = val[len(fixed):]
    missing = sum(1 for v in bals if v is None)
    hsum = sum(v for v in bals if v)
    print(f"  block {int(blk, 16):,}; {len(holders):,} holder(s) listed by eth.blockscout.com, {missing} unread")
    print(f"  veAethir.totalSupply()        {fmt(total)}")
    print(f"  ATH.balanceOf(wrapper 0x3f69…) {fmt(wrapped)}  — {total - wrapped:+,} wei from totalSupply")
    for (label, a), b, sp in zip(pools, in_pool, pool_supply):
        print(f"  {label:<12} veAethir.balanceOf {fmt(b)}  supply() {fmt(sp)}  — {b - sp:+,} wei")
    locked = sum(in_pool)
    print(f"  LOCKED in the two pools       {fmt(locked)}")
    print(f"  OUTSIDE the pools             {fmt(total - locked)}  ({(total - locked) / total:.2%} of veAethir)")
    print(f"  every listed holder summed    {fmt(hsum)}  — {total - hsum:+,} wei from totalSupply "
          + ("(RECONCILED TO THE WEI)" if total == hsum else "(NOT reconciled: the listing is incomplete or stale)"))
    pool_set = {a.lower() for _, a in pools}
    top = sorted(((v or 0, h) for h, v in zip(holders, bals) if h.lower() not in pool_set), reverse=True)[:8]
    for v, h in top:
        print(f"    outside: {h}  {fmt(v)}  ({_code(h, 'ethereum')})")
    print("  PASTE BACK: the lines above.")


def reference_block_reads():
    """G2 ADDENDUM A3 (Jake's run on e2250e5: the Sky Pause Proxy reference compared against a later read of its day).
    Re-reads every config.REFERENCE_BLOCK_READS entry at its block (archive eth_call, the first Ethereum RPC that serves
    past state) and prints it beside the value on file — MATCH to the wei-rounded 6 decimals, else DIFFERS (correct
    config, never the tolerance). Prints the host only."""
    import config as _cfg                                  # noqa: PLC0415
    head("REFERENCE BLOCK READS — our read at each reference's own block")
    for (proj, ref), r in _cfg.REFERENCE_BLOCK_READS.items():
        data = (_selector("balanceOf(address)") + r["holder"].lower()[2:].rjust(64, "0") if r["data"] == "balanceOf"
                else _selector("totalSupply()"))
        got, tried = None, []
        for url in _rpcs_for(r["chain"]):
            try:
                res = rpc(url, "eth_call", [{"to": r["to"], "data": data}, hex(r["block"])]).get("result")
                if res and res != "0x":
                    got = int(res, 16) / 10 ** int(r["decimals"])
                    host = url.split("/")[2]
                    break
                tried.append(f"{url.split('/')[2]}: empty")
            except Exception as e:  # noqa: BLE001 — try the next endpoint
                tried.append(f"{url.split('/')[2]}: {str(e)[:80]}")
        if got is None:
            print(f"  {proj} {ref}: UNREAD at block {r['block']:,} — {'; '.join(tried)[:300]}")
            continue
        verdict = "MATCH" if round(got, 6) == round(float(r["value"]), 6) else "DIFFERS"
        print(f"  {proj} {ref}: {r['call']} at block {r['block']:,} = {got:,.6f} via {host}; on file "
              f"{float(r['value']):,.6f} -> {verdict}")


def insider_stake_check():
    """ROUND G 2.11 (Jake 2026-10-18: insider share — "list the documents checked and the addresses needed"). Reads the
    stake of every issuer-side wallet on file where the lock contract keeps a per-address record, at one block:
    Chainlink's 27 non-circulating wallets against both staking pools (getStakerPrincipal(address)), and Sky's Pause
    Proxy and two converters against the LockstakeEngine (ownerUrnsCount(address)). 2026-10-18, block 26,219,782: all 0.
    A non-zero answer is a wallet to wire (config INSIDER_SHARE_ROUTES / INSIDER_LOCK)."""
    import config as _cfg                                  # noqa: PLC0415
    head("INSIDER STAKE — issuer-side wallets on file, read against the lock contracts")
    head_hex = None
    for url in _rpcs_for("ethereum"):
        try:
            head_hex = rpc(url, "eth_blockNumber").get("result")
            if head_hex:
                break
        except Exception:  # noqa: BLE001
            continue
    if not head_hex:
        print("  UNREACHABLE — no Ethereum RPC answered eth_blockNumber.")
        return
    blk = hex(int(head_hex, 16) - 5)
    word = lambda sel, a: sel + a.lower()[2:].rjust(64, "0")  # noqa: E731
    link = _cfg.PROJECT_BY_NAME["Chainlink"]["contracts"]
    wallets = [(r[0], r[1]) for d in (_cfg._NONCIRC_WALLETS, _cfg._NONCIRC_WALLETS_FIRST_PARTY)
               for r in d.get("Chainlink", ())]
    pools = [("community", link["staking_community"]["address"]), ("operator", link["staking_node_operator"]["address"])]
    calls = [(pa, word(_selector("getStakerPrincipal(address)"), a)) for _, pa in pools
             for _, a in wallets]
    res = _batch_eth_calls("ethereum", calls, block=blk)
    print(f"  block {int(blk, 16):,}")
    i = 0
    for pn, _pa in pools:
        hits = []
        for k, a in wallets:
            v = res[i]
            i += 1
            if v is None:
                hits.append(f"{k} UNREAD")
            elif int(v, 16):
                hits.append(f"{k} {a} {int(v, 16) / 1e18:,.2f} LINK")
        print(f"  Chainlink {pn} pool: {len(wallets)} issuer-side wallet(s) — "
              + ("; ".join(hits) if hits else "every one 0 principal"))
    sky = _cfg.PROJECT_BY_NAME["Sky"]["contracts"]
    eng = sky["lockstake_engine"]["address"]
    sw = [("pause_proxy", sky["pause_proxy"]["address"])] + [(k, c["address"]) for k, c in sky.items()
                                                              if k.startswith("noncirc_")]
    res = _batch_eth_calls("ethereum", [(eng, word(_selector("ownerUrnsCount(address)"), a)) for _, a in sw],
                           block=blk)
    print("  Sky LockstakeEngine urns owned: " + "; ".join(
        f"{k} {'UNREAD' if v is None else int(v, 16)}" for (k, _), v in zip(sw, res)))
    print("  PASTE BACK: the lines above.")


def _selector(sig: str) -> str:
    from eth_utils import keccak                          # noqa: PLC0415
    return "0x" + keccak(text=sig).hex()[:8]


def geodnet_staking_candidates(days: int = 30):
    head(f"GEODNET — GEOD destinations on Polygon, last {days} days: contracts by inflow")
    head_hex = None
    for url in _rpcs_for("polygon"):
        try:
            j = rpc(url, "eth_blockNumber")
            head_hex = j.get("result")
            if head_hex:
                break
        except Exception:  # noqa: BLE001
            continue
    if not head_hex:
        print("  UNREACHABLE — no Polygon RPC answered eth_blockNumber.")
        return
    from_block = int(head_hex, 16) - days * 43_200          # ~2s Polygon blocks
    logs, detail = explorer_logs(137, GEOD_POLYGON, [TRANSFER_TOPIC], from_block)
    if logs is None:
        print(f"  UNAVAILABLE — {detail}")
        return
    print(f"  {detail}")
    agg = {}
    for lg in logs:
        if len(lg["topics"]) < 3:
            continue
        to = "0x" + lg["topics"][2][-40:].lower()
        v = _hexint(lg["data"])
        a = agg.setdefault(to, [0, 0, 0, set()])
        a[0] += v
        a[1] += 1
        a[2] += 1 if v and v % (1_000 * 10 ** 18) == 0 else 0
        a[3].add("0x" + lg["topics"][1][-40:].lower())
    ranked = sorted(agg.items(), key=lambda kv: -kv[1][0])[:25]
    print(f"\n  {'destination':<44} {'GEOD in':>16} {'txs':>6} {'x1000':>6} {'senders':>8}  code")
    for addr, (v, n, whole, senders) in ranked:
        print(f"  {addr:<44} {v / 1e18:>16,.0f} {n:>6} {whole:>6} {len(senders):>8}  "
              f"{_code(addr, 'polygon')}")
    print("\n  READING IT: a staking or lock contract is a CONTRACT with many distinct senders and")
    print("  whole-number deposits. If no such row appears, SuperHex stakes are not held in one")
    print("  contract (per-hex, or custodial in GEODNET's console) — say so and stop hunting.")


# ===== GEODNET: THE ~74M COINGECKO EXCLUDES THAT WE DO NOT (Jake's probe 2026-10-07). =====
# With the three candidates out, ours ~536.4M vs CoinGecko ~462.4M. Our exclusions are POLYGON wallets; GEODNET
# migrated toward Solana (GIP-7), so allocation / mining / treasury SKY-side balances may sit in Solana accounts while
# the Polygon side holds the bridged lock (counted as circulating by us). This lists, read-only:
#   1. the Solana mint's total supply and its 20 largest accounts (getTokenLargestAccounts — free public RPC), each
#      with its OWNER (getAccountInfo) — a treasury / mining / bridge wallet shows up here by size;
#   2. the largest Polygon GEOD destinations of the last `days` days (the same read as geodnet_staking_candidates).
# Nothing is wired: a wallet is excluded only when GEODNET's own page names it (NONCIRCULATING_CANDIDATES).
# ===== ALCHEMY ON BASE — HOW WIDE AN eth_getLogs RANGE DOES THE FREE TIER SERVE? (Jake, 2026-10-07) =====
# Base has no free explorer log route (Etherscan free excludes it; Blockscout's PRO API is paid on Base), so
# Chainlink's Base PLUS lines (VRF, Automation, CCIP) and Fluid's Base MerkleDistributors are not scanned and
# Chainlink's lines read "PARTIAL, missing: base". Alchemy's support page says the FREE tier caps eth_getLogs at
# 10 blocks on Base (PAYG: 10,000 blocks, or any range returning <= 10,000 logs) — this measures it on Jake's key,
# and what a year and a day of those lines would cost at the range that works. Reads only; nothing stored.
_BASE_BLOCKS_PER_DAY = 43_200                                # 2-second blocks


def alchemy_base_logs(chain: str = "base"):
    from fetch.base import redact                           # noqa: PLC0415
    import config                                           # noqa: PLC0415
    head(f"ALCHEMY on {chain.upper()} — widest eth_getLogs range the keyed endpoint serves, and a year at it")
    try:
        from dotenv import load_dotenv                      # noqa: PLC0415
        load_dotenv()
    except Exception:  # noqa: BLE001
        pass
    url = os.environ.get(f"{chain.upper()}_RPC_URL", "").split(",")[0].strip()
    if not url:
        print(f"  {chain.upper()}_RPC_URL is not set — nothing to test.")
        return
    print(f"  endpoint: {_rpc_host(url)} (key not shown)")
    lines = config.PROJECT_BY_NAME["Chainlink"]["chainlink_fee_lines"]["chains"].get(chain) or {}
    addrs = [lines[k] for k in ("vrf_v2_5", "automation_registry", "ccip_router") if lines.get(k)]
    # Fluid's Base MerkleDistributors paying FLUID 0x61E030A5… (Instadapp/fluid-contracts-public deployments.md
    # @9496626, '## MerkleDistributors', read 2026-10-06): Transfer logs OUT of each, on the token.
    fluid_token = "0x61E030A56D33e8260FdD81f03B162A79Fe3449Cd"
    fluid_holders = ["0x94312a608246Cecfce6811Db84B3Ef4B2619054E", "0xF36029358A684CdDD5103A4b84dC8a832c6e5b40"]
    try:
        tip = int(rpc(url, "eth_blockNumber")["result"], 16)
    except Exception as e:  # noqa: BLE001
        print(f"  eth_blockNumber FAILED — {redact(str(e))[:200]}")
        return
    print(f"  head block {tip:,}")
    widest, lat = 0, []
    for span in (10, 100, 1_000, 10_000, 100_000):
        flt = {"fromBlock": hex(tip - span + 1), "toBlock": hex(tip), "address": addrs}
        t0 = time.time()
        try:
            j = rpc(url, "eth_getLogs", [flt])
        except Exception as e:  # noqa: BLE001
            print(f"    {span:>7,} blocks: FAILED — {redact(str(e))[:200]}")
            break
        dt = time.time() - t0
        if "error" in j:
            print(f"    {span:>7,} blocks: REFUSED — {redact(str(j['error']))[:220]}")
            break
        widest = span
        lat.append(dt)
        print(f"    {span:>7,} blocks: OK, {len(j.get('result') or [])} log(s) from the Chainlink lines, {dt:.2f}s")
    if not widest:
        print("  -> no range served: there is no Base log route on this key.")
        return
    flt = {"fromBlock": hex(tip - widest + 1), "toBlock": hex(tip), "address": fluid_token,
           "topics": [TRANSFER_TOPIC, [_pad(h) for h in fluid_holders]]}
    try:
        j = rpc(url, "eth_getLogs", [flt])
        print(f"  Fluid Base distributors, last {widest:,} blocks: "
              + (f"REFUSED — {redact(str(j['error']))[:160]}" if "error" in j else f"{len(j.get('result') or [])} claim(s)"))
    except Exception as e:  # noqa: BLE001
        print(f"  Fluid Base distributors: FAILED — {redact(str(e))[:160]}")
    per = sum(lat) / len(lat)
    year_calls = -(-365 * _BASE_BLOCKS_PER_DAY // widest)
    day_calls = -(-_BASE_BLOCKS_PER_DAY // widest)
    print(f"\n  WIDEST RANGE SERVED: {widest:,} blocks ({widest * 2 / 60:.1f} minutes of Base). One filter carries every")
    print("  address of a line set, so these are calls per FILTER (Chainlink's lines in one, Fluid's in another):")
    print(f"    a year:  {year_calls:,} calls per filter ~ {year_calls * per / 3600:,.1f} h at the measured {per:.2f}s/call, "
          f"one at a time")
    print(f"    a day:   {day_calls:,} calls per filter (the daily increment)")
    print("  READING IT: under ~20,000 calls a year (the explorers' scale) is practical — wire it. At the free tier's")
    print("  10 blocks a year is ~1.58M calls per filter (days of calls, and well past a free monthly compute quota);")
    print("  then Base stays PARTIAL and the choice is Alchemy PAYG (10,000-block ranges: ~1,600 calls a year).")
    print("  Nothing was stored. PASTE BACK the section.")


# ===== NEAR's THREE REVENUE / BUYBACK WALLETS, MONTH BY MONTH (Jake, 2026-10-07). =====
# revenue.near.org's "Wallet Breakdown (All-time)": fefundsadmin.sputnik-dao.near 1,846,188.3 NEAR (48.8%),
# buybacks.multisignature.near 1,384,693 (36.6%), 1csfundsadmin.sputnik-dao.near 555,348.3 (14.7%) — 3,786,229.6
# in all. The page's backend counts NEAR transfers AND wNEAR ft_transfers into the three, excluding transfers
# between them (DefiLlama fees/near-intents/index.ts mirrors it: Dune 6740088 / 6732239). NearBlocks v3
# (Nearblocks/nearblocks @4024051b apps/api/src/routes/v3): /accounts/{a}/balance, /stats/balance (daily end
# balance, yocto, newest first), /txns and /ft-txns (cursor `next`, limit <= 100). ~1 credit a call.
NEAR_REVENUE_WALLETS = ("fefundsadmin.sputnik-dao.near", "buybacks.multisignature.near",
                        "1csfundsadmin.sputnik-dao.near")


# R10.B5b: re-read 2026-11-18 from the page as served — fefundsadmin 2,028,316.66 + buybacks.multisignature
# 1,825,446.71 + 1csfundsadmin 555,348.27 (was 3_786_229.6, Jake 2026-10-07; manual_references.csv carries the same)
NEAR_PAGE_REVENUE_TOTAL = 4_409_111.65      # revenue.near.org "Wallet Breakdown (All-time)", read 2026-11-18


def near_buyback_wallets():
    """The three revenue wallets' balances — the BUYBACK ROUTE since Jake's run 2026-10-07 14:17: the wallets have no
    outflow except between themselves, so the change in their COMBINED liquid balance is the buyback (internal moves
    cancel). Per wallet: the balance now and the daily close history (stats/balance); then the combined month-end,
    the combined monthly change, the total against the page's 3,786,229.6 NEAR, and the monthly change x that
    month's average NEAR price from metrics.db (to set beside the page's monthly net revenue). SIX calls, paced to
    the free plan by fetch/nearblocks.py's own pacer (6/min; a 429 waits a full minute, three times at most).
    The receipts read of 2026-10-07 12:06 is DROPPED: it returned 0 against balance rises of 100K+ a month on the
    14:17 run, and the balance route needs no transaction list."""
    import pandas as pd                                    # noqa: PLC0415
    from fetch import nearblocks as nb                     # noqa: PLC0415
    from fetch.base import redact                          # noqa: PLC0415
    head("NEAR — the three revenue/buyback wallets: balance now, daily close history, combined change by month")
    try:
        from dotenv import load_dotenv                    # noqa: PLC0415
        load_dotenv()
    except Exception:  # noqa: BLE001
        pass
    key = os.environ.get("NEARBLOCKS_API_KEY", "").strip()
    if not key:
        print("  NEARBLOCKS_API_KEY is not set — nothing read.")
        return
    base, hdr = "https://api.nearblocks.io/v3", {**_ua(), "Authorization": f"Bearer {key}"}
    pacer, calls = nb._Pacer(), 0

    def get(path, params=None):
        nonlocal calls
        for attempt in range(4):
            waited = pacer.wait(1)
            if waited:
                print(f"    (paced {waited:.0f}s — free plan, 6 calls/min)")
            calls += 1
            r = requests.get(base + path, params=params or {}, headers=hdr, timeout=TIMEOUT)
            pacer.charge(1)
            if r.status_code == 429 and attempt < 3:
                wait = float(r.headers.get("Retry-After") or nb.RATE_LIMIT_WAIT)
                print(f"    HTTP 429 — waiting {wait:.0f}s (attempt {attempt + 1} of 3)")
                time.sleep(wait)
                continue
            r.raise_for_status()
            return r.json()

    closes = {}
    for w in NEAR_REVENUE_WALLETS:
        print(f"\n  {w}")
        try:
            bal = get(f"/accounts/{w}/balance").get("data") or {}
            print(f"    balance now: {int(bal.get('amount') or 0) / 1e24:,.1f} NEAR liquid, "
                  f"{int(bal.get('amount_staked') or 0) / 1e24:,.1f} staked")
            # 365 rows at most (fetch/nearblocks.STATS_BALANCE_MAX_ROWS: a larger limit is refused with HTTP 422)
            hist = get(f"/accounts/{w}/stats/balance", {"limit": 365}).get("data") or []
            if hist:
                hb = pd.Series({pd.Timestamp(h["date"]): int(h["amount"]) / 1e24 for h in hist}).sort_index()
                closes[w] = hb
                me = hb.groupby(hb.index.to_period("M")).last()
                print(f"    {len(hb)} daily close(s) {hb.index[0].date()}..{hb.index[-1].date()}; month-end: "
                      + ", ".join(f"{m} {v:,.0f}" for m, v in me.items()))
        except Exception as e:  # noqa: BLE001
            print(f"    FAILED — {redact(str(e))[:200]}")
    if len(closes) < len(NEAR_REVENUE_WALLETS):
        print(f"\n  {len(closes)} of {len(NEAR_REVENUE_WALLETS)} wallets read — no combined figure. {calls} call(s).")
        return
    start = max(s_.index.min() for s_ in closes.values())
    days = pd.date_range(start, max(s_.index.max() for s_ in closes.values()), freq="D")
    total = sum(s_.reindex(s_.index.union(days)).ffill().reindex(days) for s_ in closes.values())
    me = total.groupby(total.index.to_period("M")).last()
    chg = me.diff()
    print(f"\n  COMBINED (from {start.date()}, each wallet's close carried over days it did not move):")
    print(f"    now {total.iloc[-1]:,.1f} NEAR vs the page's {NEAR_PAGE_REVENUE_TOTAL:,.1f} "
          f"({total.iloc[-1] / NEAR_PAGE_REVENUE_TOTAL - 1:+.1%}); {calls} call(s)")
    try:
        import store as store_mod                          # noqa: PLC0415
        st = store_mod.Store(store_mod.DB_PATH)
        try:
            px = st.load_long()
        finally:
            st.close()
        px = px[(px["project"] == "Near") & (px["metric"] == "price_usd")]
        px = px.assign(m=pd.to_datetime(px["date"]).dt.to_period("M")).groupby("m")["value"].mean()
    except Exception:  # noqa: BLE001
        px = pd.Series(dtype=float)
    print("    month-end, change (the month's buyback), x the month's average NEAR price:")
    for m, v in me.items():
        c, p = chg.get(m), px.get(m)
        print(f"      {m}: {v:,.0f}" + (f"; change {c:+,.0f}" if c == c and c is not None else "")
              + (f" x ${p:,.3f} = ${c * p:,.0f}" if p and c == c and c is not None else ""))
    print("  READING IT: a fall in one wallet matched by a rise in another is consolidation, not a sale; a fall in")
    print("  the COMBINED figure is a move out of the three — name its destination before calling it anything.")
    print("  Nothing was stored. PASTE BACK the section.")


# ===== MAPLE — IS THE DAO ADDRESS THE SYRUP STRATEGIC FUND? (Jake, 2026-10-07: Maple's Blockworks filing) =====
# The filing's "Labelled Unissued & Operational Token Wallets" names three: the Primary DAO address 0xd6d4… (manages
# stablecoins and SYRUP, 4 of 7), Operational Admin 0xCe1cE7c7… (3 of 5) and Security Admin 0x6b1A78C1… (3 of 6). The
# transparency page's SSF held ~77.66-79.21M SYRUP; our on-chain read of 0xd6d4 was 23.09M (2026-10-05). The rule:
# 0xd6d4 IS the SSF only if its SYRUP (plus stSYRUP, as SYRUP) sits within MAPLE_SSF_MATCH_PCT of the page's
# syrupHoldings on the same days.
MAPLE_DAO = "0xd6d4Bcde6c816F17889f1Dd3000aF0261B03a196"
MAPLE_ADMINS = {"Operational Admin": "0xCe1cE7c7F436DCc4E28Bc8bf86115514d3DC34E8",
                "Security Admin": "0x6b1A78C1943b03086F7Ee53360f9b0672bD60818"}
MAPLE_STABLES = {"USDC": ("0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", 6),
                 "USDT": ("0xdAC17F958D2ee523a2206206994597C13D831ec7", 6)}
MAPLE_SSF_MATCH_PCT = 2.0
SEL_CONVERT_TO_ASSETS = "0x07a2d13a"                      # convertToAssets(uint256)


def maple_dao_vs_ssf(days: int = 180):
    """Maple's filing wallets: 0xd6d4's SYRUP, stSYRUP (as SYRUP) and stablecoins now; the same SYRUP series we store
    (treasury_holding_tokens_chain) against the page's SSF syrupHoldings on every shared day; the two admins'
    balances; and every SYRUP sender into 0xd6d4 over `days`, so a buyback executor (repeated inflows from a contract)
    stands out. Reads only; nothing is stored."""
    import sqlite3                                         # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    from fetch import maple_transparency as mt             # noqa: PLC0415
    from fetch.scrape import robots_verdict                # noqa: PLC0415
    head("MAPLE — the DAO address 0xd6d4 against the transparency page's Syrup Strategic Fund")
    c = config.PROJECT_BY_NAME["Maple"]["contracts"]
    syrup, stsyrup = c["token"]["address"], c["stsyrup"]["address"]
    s = _bal(syrup, MAPLE_DAO, "ethereum")
    sh = _bal(stsyrup, MAPLE_DAO, "ethereum")
    st_assets = _uint(stsyrup, SEL_CONVERT_TO_ASSETS + hex(sh)[2:].rjust(64, "0"), "ethereum") if sh else 0
    syr = None if s is None else s / 1e18
    st = None if st_assets is None else st_assets / 1e18
    print(f"  0xd6d4 SYRUP {syr:,.2f}" if syr is not None else "  0xd6d4 SYRUP UNREACHABLE")
    print(f"  0xd6d4 stSYRUP shares {(sh or 0) / 1e18:,.2f} = {st:,.2f} SYRUP" if st is not None else
          "  0xd6d4 stSYRUP UNREACHABLE")
    for sym, (addr, dec) in MAPLE_STABLES.items():
        b = _bal(addr, MAPLE_DAO, "ethereum")
        print(f"  0xd6d4 {sym} {b / 10 ** dec:,.2f}" if b is not None else f"  0xd6d4 {sym} UNREACHABLE")
    for label, addr in MAPLE_ADMINS.items():
        b = _bal(syrup, addr, "ethereum")
        print(f"  {label} {addr}: {_code(addr, 'ethereum')}, SYRUP "
              + (f"{b / 1e18:,.2f}" if b is not None else "UNREACHABLE"))
    # the page's SSF series, and the same days of our stored 0xd6d4 series
    url = "https://maple.finance/transparency"
    ok, why = robots_verdict(url)
    print(f"  robots for {url}: {'ALLOWED' if ok else 'DISALLOWED'} — {why}")
    ssf = None
    if ok:
        df = mt.ssf_frame(requests.get(url, headers=_ua(), timeout=TIMEOUT).text)
        if isinstance(df, str):
            print(f"  SSF series: {df}")
        else:
            ssf = df.set_index("day")["syrup"]
            print(f"  SSF syrupHoldings: {len(ssf)} day(s) {ssf.index[0].date()}..{ssf.index[-1].date()}, last "
                  f"{ssf.iloc[-1]:,.2f}")
    if ssf is not None and syr is not None:
        now = syr + (st or 0.0)
        gap = (now / ssf.iloc[-1] - 1) * 100
        print(f"  TODAY: 0xd6d4 SYRUP + stSYRUP {now:,.2f} vs the page's latest {ssf.iloc[-1]:,.2f}: {gap:+.2f}%")
    try:
        db = pd.read_sql_query("SELECT date, value FROM metrics WHERE project='Maple' AND "
                               "metric='treasury_holding_tokens_chain'", sqlite3.connect("metrics.db"))
        ours = db.assign(date=pd.to_datetime(db["date"]).dt.normalize()).groupby("date")["value"].last()
    except Exception as e:  # noqa: BLE001
        ours = pd.Series(dtype=float)
        print(f"  stored 0xd6d4 series unreadable — {e}")
    verdict = None
    if ssf is not None and not ours.empty:
        common = ours.index.intersection(ssf.index)
        if len(common):
            pct = (ours.loc[common] / ssf.loc[common] - 1) * 100
            within = int((pct.abs() <= MAPLE_SSF_MATCH_PCT).sum())
            verdict = within == len(common)
            print(f"  STORED 0xd6d4 SYRUP vs SSF on {len(common)} shared day(s) {common.min().date()}..{common.max().date()}: "
                  f"median {pct.median():+.2f}%, {within} within {MAPLE_SSF_MATCH_PCT}% (SYRUP only — stSYRUP is "
                  f"not in the stored series)")
        else:
            print("  no day both the stored 0xd6d4 series and the SSF series hold")
    # SYRUP into 0xd6d4: by sender, contract or not
    t0 = TRANSFER_TOPIC
    logs, detail = explorer_logs(1, syrup, [t0, None, _pad(MAPLE_DAO)])
    print(f"  SYRUP transfers INTO 0xd6d4: {detail}")
    if logs:
        cut = time.time() - days * 86400
        rows = [("0x" + lg["topics"][1][-40:], int(lg["data"], 16) / 1e18, int(lg["timeStamp"]))
                for lg in logs if int(lg["timeStamp"]) >= cut]
        by = {}
        for frm, amt, ts in rows:
            n, tot, last = by.get(frm, (0, 0.0, 0))
            by[frm] = (n + 1, tot + amt, max(last, ts))
        known = {v["address"].lower(): k for k, v in c.items()}
        print(f"  last {days} days: {len(rows)} inflow(s) from {len(by)} sender(s); largest first:")
        for frm, (n, tot, last) in sorted(by.items(), key=lambda kv: -kv[1][1])[:15]:
            print(f"    {frm}  {n:>4} transfer(s)  {tot:>16,.2f} SYRUP  last {pd.Timestamp(last, unit='s').date()}  "
                  f"{_code(frm, 'ethereum')}  {known.get(frm.lower(), '')}")
        print("  A CONTRACT sending SYRUP in many small transfers on a schedule is the buyback executor candidate.")
    word = {True: "MATCH — 0xd6d4 tracks the SSF: it IS the Syrup Strategic Fund",
            False: "NO MATCH — 0xd6d4 is not the SSF (or holds only part of it)", None: "NOT DECIDED"}
    print(f"\n  VERDICT (stored series, every shared day within {MAPLE_SSF_MATCH_PCT}%): {word[verdict]}")
    print("  PASTE BACK the section. On a MATCH the SSF is recorded as 0xd6d4 and its 365-day SYRUP history comes")
    print("  from `python archive_backfill.py --run --project Maple`; the SSF LP/selling test then runs on its flows.")


# ===== AETHIR — WHO PAYS CHECKER AND COMPUTE REWARDS ON ARBITRUM? (Jake, 2026-10-07) =====
# The docs: the Arbitrum interchain ATH 0xc87B37a5… is "for checker node rewards and compute rewards". A reward
# distributor is a sender paying MANY recipients every day. One day of ATH Transfer logs (Etherscan V2, free key),
# grouped by sender; the dashboard's daily rises (checkerRewards, cloudHostRewards) printed beside them.
AETHIR_ARB_ATH = "0xc87B37a581ec3257B734886d9d3a581F5A9d056c"
ARBITRUM_BLOCKS_PER_DAY = 345_600                         # ~0.25 s blocks


def aethir_reward_distributors(days: float = 1.0, top: int = 15):
    """ATH Transfer logs on Arbitrum over the last `days`, grouped by sender: transfers, distinct recipients, ATH sent,
    contract or not. A contract paying hundreds of recipients is a distributor candidate; its daily total is set
    against the dashboard's daily rise in checkerRewards / cloudHostRewards (this store). Reads only."""
    import sqlite3                                         # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    head("AETHIR — reward distributors on Arbitrum (ATH Transfer logs, grouped by sender)")
    head_blk = None
    for url in _rpcs_for("arbitrum"):
        try:
            j = rpc(url, "eth_blockNumber", [])
            head_blk = int(j["result"], 16)
            break
        except Exception:  # noqa: BLE001
            continue
    if head_blk is None:
        print("  Arbitrum head block UNREACHABLE")
        return
    start = head_blk - int(days * ARBITRUM_BLOCKS_PER_DAY)
    logs, detail = explorer_logs(42161, AETHIR_ARB_ATH, [TRANSFER_TOPIC], start, head_blk)
    print(f"  blocks {start:,}..{head_blk:,} (~{days:g} day): {detail}")
    if not logs:
        print("  no logs read — set ETHERSCAN_API_KEY in .env (Etherscan V2 covers Arbitrum on the free key)")
        return
    by = {}
    for lg in logs:
        frm, to = "0x" + lg["topics"][1][-40:], "0x" + lg["topics"][2][-40:]
        n, rec, tot = by.get(frm, (0, set(), 0.0))
        rec.add(to)
        by[frm] = (n + 1, rec, tot + int(lg["data"], 16) / 1e18)
    print(f"  {len(logs):,} transfer(s) from {len(by):,} sender(s); by distinct recipients:")
    for frm, (n, rec, tot) in sorted(by.items(), key=lambda kv: -len(kv[1][1]))[:top]:
        print(f"    {frm}  {n:>6} transfer(s)  {len(rec):>6} recipient(s)  {tot:>16,.2f} ATH  {_code(frm, 'arbitrum')}")
    try:
        db = pd.read_sql_query("SELECT date, metric, value FROM metrics WHERE project='Aethir' AND metric IN "
                               "('eco_checker_rewards_cumulative_tokens','cloud_host_rewards_cumulative_tokens',"
                               "'edge_rewards_cumulative_tokens')", sqlite3.connect("metrics.db"))
        for m, g in db.groupby("metric"):           # the daily rises are read-time views: difference the cumulative
            g = g.assign(date=g["date"].str[:10]).groupby("date")["value"].last().sort_index().diff().dropna().tail(3)
            print(f"  dashboard daily rise of {m}: " + ", ".join(f"{d} {v:,.0f}" for d, v in g.items()))
    except Exception as e:  # noqa: BLE001
        print(f"  dashboard daily rises unreadable — {e}")
    print("  PASTE BACK the section: a contract whose daily ATH matches a dashboard rise is that reward stream's\n"
          "  distributor, and its outflow becomes the on-chain measure of it.")


# ===== ETHER.FI — WHY THE TRAILING YIELD READ 25.97% AGAINST THE SHARE PRICE'S 9.95% (Jake's run 2026-10-07 17:08) =====
def etherfi_yield_reconcile(days: int = 365):
    """Offline: the sETHFI scan's cached Transfer history (.cache/logscan) replayed over the last `days`. Prints the
    decomposition by class; top-ups by sender (the old 0x2f53 programme apart); top-ups with a share mint a few blocks
    away (a deposit split across transactions would read as a top-up); the year's change in assets-per-share x the
    average shares; and the yield four ways — rewards over the AVERAGE stake (the old headline), each day's rewards
    over that day's stake (the new headline), the assets-per-share growth, and metrics.db's stored series."""
    import sqlite3                                         # noqa: PLC0415
    from collections import defaultdict                    # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    from fetch.explorer import TRANSFER_TOPIC as T, pad_address  # noqa: PLC0415
    from fetch.logcache import LogCache, stream_id         # noqa: PLC0415
    from fetch.share_decompose import CLASSES, decompose   # noqa: PLC0415
    head("ETHER.FI — the trailing yield reconciled against the share price (cached logs, no requests)")
    spec = next(s for s in config.PROJECT_BY_NAME["Ether.fi"]["log_scans"] if s["key"] == "sethfi_reward_topups")
    token, vault, share = spec["token"], spec["holders"][0], spec["share_mint"]["token"]
    labels = {a.lower() for a in spec.get("sender_labels") or {}}
    zero = pad_address("0x0000000000000000000000000000000000000000")
    cache = LogCache()
    load = lambda addr, topics: cache.load(stream_id(1, addr, topics))["events"]  # noqa: E731
    ins, outs = load(token, [T, None, pad_address(vault)]), load(token, [T, pad_address(vault), None])
    mints, burns = load(share, [T, zero]), load(share, [T, None, zero])
    print(f"  cached: {len(ins):,} ETHFI in, {len(outs):,} out, {len(mints):,} sETHFI mints, {len(burns):,} burns")
    if not ins or not mints:
        print("  the cache is empty — run token_metrics.py first (the scan fills .cache/logscan)")
        return
    since = pd.Timestamp.now().normalize() - pd.Timedelta(days=days)
    r = decompose(ins, outs, mints, burns, int(since.timestamp()), labels)
    a0, a1 = r["aps_start"], r["aps_end"]
    print(f"  assets-per-share {a0:.6f} -> {a1:.6f} since {since.date()}: {a1 / a0 - 1:+.3%}")
    for c in CLASSES:
        b = r["by_class"][c]
        if b["txs"]:
            print(f"    {c:<20} {b['txs']:>6} tx  {b['aps']:+.6f}/share  {b['tokens']:>+16,.2f} ETHFI")
    tot = sum(r["daily"].values())
    print(f"    {'TOTAL (reconciled)':<20} {'':>9}  {a1 - a0:+.6f}/share  {tot:>+16,.2f} ETHFI")
    # per transaction: the top-ups by sender, and mints near them
    tx = defaultdict(lambda: {"in": 0, "out": 0, "mint": 0, "burn": 0, "senders": set(), "block": 0, "ts": 0})
    for kind, evs in (("in", ins), ("out", outs), ("mint", mints), ("burn", burns)):
        for e in evs:
            t = tx[str(e["transactionHash"]).lower()]
            t[kind] += int(str(e.get("data") or "0x0")[2:66] or "0", 16)
            t["block"], t["ts"] = int(e["blockNumber"]), int(e.get("timeStamp") or 0)
            if kind == "in":
                t["senders"].add("0x" + e["topics"][1][-40:].lower())
    cut = int(since.timestamp())
    topups = [t for t in tx.values() if t["ts"] >= cut and t["in"] and not t["mint"] and not t["burn"] and not t["out"]]
    mint_only = sorted(t["block"] for t in tx.values() if t["ts"] >= cut and t["mint"] and not t["in"])
    by_sender = defaultdict(float)
    for t in topups:
        by_sender[", ".join(sorted(t["senders"]))] += t["in"] / 1e18
    print(f"  top-ups (no shares minted or burned) in the window: {len(topups)} tx, "
          f"{sum(by_sender.values()):,.2f} ETHFI, by sender:")
    names = {k.lower(): v for k, v in (spec.get("sender_labels") or {}).items()}
    for snd, v in sorted(by_sender.items(), key=lambda kv: -kv[1])[:12]:
        print(f"    {v:>14,.2f}  {snd}  {names.get(snd, 'UNLABELLED')[:70]}")
    import bisect                                          # noqa: PLC0415
    near = [t for t in topups if (i := bisect.bisect_left(mint_only, t["block"] - 20)) < len(mint_only)
            and mint_only[i] <= t["block"] + 20]
    print(f"  top-ups with a mint-only transaction within 20 blocks (a split deposit?): {len(near)} tx, "
          f"{sum(t['in'] for t in near) / 1e18:,.2f} ETHFI" + (" — inspect these" if near else ""))
    # daily assets and shares, rebuilt
    a = s = 0
    eod = {}
    for t in sorted(tx.values(), key=lambda t: t["block"]):
        a += t["in"] - t["out"]
        s += t["mint"] - t["burn"]
        eod[pd.Timestamp(t["ts"], unit="s").normalize()] = (a / 1e18, s / 1e18)
    ser = pd.DataFrame(eod, index=["A", "S"]).T.sort_index()
    ser = ser.reindex(pd.date_range(ser.index[0], pd.Timestamp.now().normalize())).ffill()
    w = ser[ser.index >= since]
    daily = pd.Series(r["daily"]).sort_index()
    tw = float((daily / w["A"].reindex(daily.index)).dropna().sum())
    print(f"  average assets {w['A'].mean():,.0f} ETHFI, average shares {w['S'].mean():,.0f}; assets "
          f"{w['A'].iloc[0]:,.0f} -> {w['A'].iloc[-1]:,.0f}")
    print(f"  d(assets-per-share) x average shares = {(a1 - a0) * w['S'].mean():,.2f} ETHFI vs reconciled "
          f"{tot:,.2f} vs top-ups {sum(by_sender.values()):,.2f}")
    print(f"  YIELD, last {days} days:  rewards / AVERAGE assets {tot / w['A'].mean():.2%} (old headline)  |  "
          f"sum of daily rewards / that day's assets {tw:.2%} (new headline)  |  assets-per-share growth "
          f"{a1 / a0 - 1:.2%}")
    try:
        con = sqlite3.connect("metrics.db")
        for m in ("sethfi_reward_tokens_reconciled", "sethfi_topup_tokens", "locked_tokens_underlying",
                  "sethfi_share_price_onchain"):
            d = pd.read_sql_query("SELECT date, value FROM metrics WHERE project='Ether.fi' AND metric=? "
                                  "AND date >= ?", con, params=(m, str(since.date())))
            if d.empty:
                print(f"  stored {m}: none in the window")
                continue
            v = d["value"].astype(float)
            print(f"  stored {m}: {len(d)} row(s) {d['date'].min()[:10]}..{d['date'].max()[:10]}, sum {v.sum():,.2f}, "
                  f"mean {v.mean():,.4f}, zeros {int((v == 0).sum())}, first {v.iloc[0]:,.4f}, last {v.iloc[-1]:,.4f}")
    except Exception as e:  # noqa: BLE001
        print(f"  metrics.db unreadable — {e}")
    print("  PASTE BACK the section. The new headline divides each day's rewards by that day's stake; it should sit\n"
          "  near the assets-per-share growth. A top-up from the old 0x2f53 Safe is a real reward when it happened,\n"
          "  not a double count, unless the same tokens also appear in another class above.")


def _balance_history(token: str, addr: str, chain_id: int = 1):
    """Daily closing balance of `addr` in `token`, rebuilt from its own Transfer logs (in - out), or (None, why)."""
    import pandas as pd                                    # noqa: PLC0415
    ins, d1 = explorer_logs(chain_id, token, [TRANSFER_TOPIC, None, _pad(addr)])
    outs, d2 = explorer_logs(chain_id, token, [TRANSFER_TOPIC, _pad(addr), None])
    if ins is None or outs is None:
        return None, f"logs unreadable ({d1}; {d2})"
    flows = [(int(e["timeStamp"]), int(e["data"], 16)) for e in ins] + \
            [(int(e["timeStamp"]), -int(e["data"], 16)) for e in outs]
    if not flows:
        return None, "no transfers"
    s = pd.Series([v for _t, v in flows], index=[pd.Timestamp(t, unit="s").normalize() for t, _v in flows])
    bal = s.groupby(level=0).sum().sort_index().cumsum() / 1e18
    return bal.reindex(pd.date_range(bal.index[0], pd.Timestamp.now().normalize())).ffill(), \
        f"{len(ins)} in / {len(outs)} out"


def maple_ssf_candidates(top: int = 8):
    """Jake's runs 2026-10-07: 0xd6d4 is NOT the SSF; 0xa9466eab sent it 320,802,480 SYRUP (8 logs); 0xd6d4 has 14 in /
    30 out. Candidates = 0xa9466eab, 0xd6d4 and the largest SYRUP recipients of each. Every candidate's daily balance is
    REBUILT from its own Transfer logs — SYRUP plus stSYRUP (shares at today's convertToAssets rate) — and single
    wallets, every PAIR and the whole set are tested against the page's SSF syrupHoldings on every shared day
    (MATCH = all within MAPLE_SSF_MATCH_PCT). A recipient with code may be a pool: its LP share is not decomposed.
    Reads only."""
    import itertools                                       # noqa: PLC0415
    import config                                          # noqa: PLC0415
    from fetch import maple_transparency as mt             # noqa: PLC0415
    from fetch.scrape import robots_verdict                # noqa: PLC0415
    head("MAPLE — which wallet(s) ARE the Syrup Strategic Fund? (balance histories vs the page's SSF series)")
    c = config.PROJECT_BY_NAME["Maple"]["contracts"]
    syrup, stsyrup = c["token"]["address"], c["stsyrup"]["address"]
    reg = "0xa9466EaBd096449d650D5AEB0dD3dA6F52FD0B19"
    url = "https://maple.finance/transparency"
    ok, why = robots_verdict(url)
    if not ok:
        print(f"  robots DISALLOWS {url} — {why}")
        return
    df = mt.ssf_frame(requests.get(url, headers=_ua(), timeout=TIMEOUT).text)
    if isinstance(df, str):
        print(f"  SSF series: {df}")
        return
    ssf = df.set_index("day")["syrup"]
    print(f"  SSF syrupHoldings: {len(ssf)} day(s) {ssf.index[0].date()}..{ssf.index[-1].date()}, last {ssf.iloc[-1]:,.0f}")
    rate = (_uint(stsyrup, SEL_CONVERT_TO_ASSETS + hex(10 ** 18)[2:].rjust(64, "0"), "ethereum") or 10 ** 18) / 1e18
    print(f"  stSYRUP -> SYRUP at today's rate {rate:.6f}")
    cands = [reg, MAPLE_DAO]
    for src in (reg, MAPLE_DAO):
        sent, detail = explorer_logs(1, syrup, [TRANSFER_TOPIC, _pad(src), None])
        by = {}
        for e in sent or ():
            to = "0x" + e["topics"][2][-40:]
            by[to] = by.get(to, 0.0) + int(e["data"], 16) / 1e18
        print(f"  SYRUP sent by {src}: {detail}")
        for a, v in sorted(by.items(), key=lambda kv: -kv[1])[:top]:
            print(f"    -> {a}  {v:,.0f} SYRUP  {_code(a, 'ethereum')}")
            if a.lower() not in {x.lower() for x in cands}:
                cands.append(a)
    hist = {}
    for a in cands:
        s_, how = _balance_history(syrup, a)
        st, _h = _balance_history(stsyrup, a)
        if s_ is None and st is None:
            print(f"  {a}: {how}")
            continue
        idx = (s_.index if s_ is not None else st.index).union(st.index if st is not None else [])
        tot = (s_.reindex(idx).ffill().fillna(0) if s_ is not None else 0) + \
              ((st.reindex(idx).ffill().fillna(0) * rate) if st is not None else 0)
        hist[a] = tot

    def test(label, series):
        common = series.index.intersection(ssf.index)
        if not len(common):
            return None
        pct = (series.loc[common] / ssf.loc[common] - 1) * 100
        within = int((pct.abs() <= MAPLE_SSF_MATCH_PCT).sum())
        hit = within == len(common)
        print(f"    {label}: now {series.iloc[-1]:,.0f}; {len(common)} day(s), median {pct.median():+.2f}%, "
              f"{within} within {MAPLE_SSF_MATCH_PCT}%{'  <-- MATCH' if hit else ''}")
        return hit
    hits = []
    print("  SINGLE wallets (SYRUP + stSYRUP):")
    for a, h in hist.items():
        if test(a, h):
            hits.append(a)
    big = sorted(hist, key=lambda a: -float(hist[a].iloc[-1]))[:10]
    print("  PAIRS of the ten largest:")
    for x, y in itertools.combinations(big, 2):
        h = hist[x].add(hist[y], fill_value=0).sort_index().ffill()
        if test(f"{x[:10]}… + {y[:10]}…", h):
            hits.append(f"{x} + {y}")
    allsum = None
    for h in hist.values():
        allsum = h if allsum is None else allsum.add(h, fill_value=0)
    if allsum is not None:
        print("  ALL candidates together:")
        if test("sum", allsum.sort_index().ffill()):
            hits.append("all candidates")
    print("\n  VERDICT: " + (f"MATCH — {'; '.join(hits)}" if hits else
                             "no wallet, pair or the whole set tracks the SSF — it may hold SYRUP in LP positions "
                             "(not decomposed here) or in wallets outside these flows"))
    print("  PASTE BACK the section.")


# Aethir's dashboard reward streams, as CUMULATIVE stocks (the daily emissions_* rises are read-time views, not stored)
AETHIR_REWARD_STREAMS = {"checkerRewards": "eco_checker_rewards_cumulative_tokens",
                         "cloudHostRewards": "cloud_host_rewards_cumulative_tokens",
                         "edgeRewards": "edge_rewards_cumulative_tokens"}
AETHIR_DISTRIBUTOR_CANDIDATES = {          # Jake's one-day scan, 2026-10-07 17:08
    "0x4c34a020f02e5623bddf5d354f47816132534f7e": "325 tx / 189 recipients / 496,530 ATH",
    "0xef90d0b328dc5896d10c54eca93f1ab764f64367": "56 tx / 55 recipients / 1,170,136 ATH",
    "0x5cbddc44f31067df328aa7a8da03aca6f2edd2ad": "202 tx / 21 recipients / 2,232,912 ATH",
}
AETHIR_MATCH = {"sum_pct": 10.0, "corr": 0.8}
# Jake's 18:11 run: only 2 days of dashboard rises were stored — re-run after ~10 daily runs (the scheduler). Seen so
# far: 0xef90d0b3 (1.5-3.0M/day) is closest to checker (2.87M) / cloud host (2.62M); 0x5cbddc44 (3-7M/day, 21
# recipients) may be a bridge or an exchange — its identity is printed first.


def aethir_distributor_match(days: int = 10):
    """Each candidate's DAILY ATH outflow on Arbitrum over `days`, against each dashboard stream's daily rise (the
    stored cumulative, differenced). A MATCH = the two sums within AETHIR_MATCH['sum_pct'] and a daily correlation of at
    least AETHIR_MATCH['corr'] over the shared days. Reads only; a match is wired as that stream's on-chain measure
    (claims paid = RELEASED rewards)."""
    import sqlite3                                         # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    head(f"AETHIR — candidate distributors' daily outflow vs the dashboard's reward streams ({days} days)")
    head_blk = None
    for url in _rpcs_for("arbitrum"):
        try:
            head_blk = int(rpc(url, "eth_blockNumber", [])["result"], 16)
            break
        except Exception:  # noqa: BLE001
            continue
    if head_blk is None:
        print("  Arbitrum head block UNREACHABLE")
        return
    start = head_blk - int(days * ARBITRUM_BLOCKS_PER_DAY)
    streams = {}
    try:
        con = sqlite3.connect("metrics.db")
        for label, m in AETHIR_REWARD_STREAMS.items():
            d = pd.read_sql_query("SELECT date, value FROM metrics WHERE project='Aethir' AND metric=?", con, params=(m,))
            s = d.assign(date=pd.to_datetime(d["date"]).dt.normalize()).groupby("date")["value"].last().sort_index()
            streams[label] = s.diff().dropna()
            print(f"  {label} ({m}): {len(s)} day(s) stored; last rises "
                  + ", ".join(f"{i.date()} {v:,.0f}" for i, v in streams[label].tail(3).items()))
    except Exception as e:  # noqa: BLE001
        print(f"  metrics.db unreadable — {e}")
        return
    for addr, seen in AETHIR_DISTRIBUTOR_CANDIDATES.items():
        # WHAT IT IS (Jake, 18:11: 0x5cbddc44 — 21 recipients, 3-7M/day — may be a bridge or an exchange): code, and
        # the contract's own name()/symbol() where it has them
        ident = []
        for sel, lab in (("0x06fdde03", "name"), ("0x95d89b41", "symbol")):
            w, _ = eth_call(addr, sel, chain="arbitrum")
            try:
                txt = bytes.fromhex(w[2 + 128:]).rstrip(b"\0").decode("utf-8", "ignore") if w and len(w) > 130 else ""
            except ValueError:
                txt = ""
            if txt:
                ident.append(f"{lab}={txt[:40]}")
        print(f"\n  {addr}: {_code(addr, 'arbitrum')} {' '.join(ident) or '(no name/symbol)'}")
        logs, detail = explorer_logs(42161, AETHIR_ARB_ATH, [TRANSFER_TOPIC, _pad(addr), None], start, head_blk)
        if not logs:
            print(f"\n  {addr} ({seen}): {detail}")
            continue
        out = pd.Series([int(e["data"], 16) / 1e18 for e in logs],
                        index=[pd.Timestamp(int(e["timeStamp"]), unit="s").normalize() for e in logs]).groupby(level=0).sum()
        print(f"\n  {addr} ({seen}): {len(logs)} transfer(s) out, {out.sum():,.0f} ATH over {len(out)} day(s): "
              + ", ".join(f"{i.date()} {v:,.0f}" for i, v in out.tail(5).items()))
        for label, rise in streams.items():
            common = out.index.intersection(rise.index)
            if len(common) < 3:
                print(f"    vs {label}: {len(common)} shared day(s) — too few")
                continue
            a, b = out.loc[common], rise.loc[common]
            gap = (a.sum() / b.sum() - 1) * 100 if b.sum() else float("inf")
            corr = a.corr(b) if a.std() and b.std() else float("nan")
            ok = abs(gap) <= AETHIR_MATCH["sum_pct"] and corr >= AETHIR_MATCH["corr"]
            print(f"    vs {label}: {len(common)} day(s), sums {a.sum():,.0f} vs {b.sum():,.0f} ({gap:+.1f}%), "
                  f"daily correlation {corr:.2f}  {'<-- MATCH' if ok else ''}")
    print("\n  PASTE BACK the section: a MATCH is wired as that stream's on-chain measure (claims = released rewards).")


# ===== FLUID — WHERE DID IGP-137's 5,000,000 FLUID GO? (the sweep, 2026-10-07) =====
# fluid-governance @8891f73d contracts/payloads/IGP137/description.md: 5M FLUID from the Treasury DSA 0x2884… to the
# Team Multisig 0x4F6F…, "subsequently moved into a dedicated wallet before distribution to the relevant custodial
# partners", "legally locked for at least 4 years until 2030". The wallet is not named; its inflow is on chain.
FLUID_TREASURY_DSA = "0x28849D2b63fA8D361e5fc15cB8aBB13019884d09"
FLUID_TEAM_MULTISIG = "0x4F6F977aCDD1177DCD81aB83074855EcB9C2D49e"


def fluid_igp137_wallet(min_fluid: float = 100_000):
    """The 5M FLUID transfer Treasury DSA -> Team Multisig, then every FLUID transfer OUT of the Team Multisig since,
    of at least `min_fluid`, by recipient (contract or not, and its FLUID balance now). A recipient taking ~5M soon
    after is the dedicated custody wallet: non-circulating under the convention (locked to 2030). Reads only."""
    import pandas as pd                                    # noqa: PLC0415
    head("FLUID — IGP-137's 5M FLUID: the dedicated wallet after the Team Multisig")
    inn, d1 = explorer_logs(1, FLUID_TOKEN, [TRANSFER_TOPIC, _pad(FLUID_TREASURY_DSA), _pad(FLUID_TEAM_MULTISIG)])
    print(f"  Treasury DSA -> Team Multisig: {d1}")
    big = [e for e in inn or () if int(e["data"], 16) / 1e18 >= 4_000_000]
    for e in big:
        print(f"    {pd.Timestamp(int(e['timeStamp']), unit='s')}  {int(e['data'], 16) / 1e18:,.0f} FLUID  "
              f"tx {e['transactionHash']}")
    if not big:
        print("  no transfer of 4M+ found — IGP-137 may not have executed yet")
        return
    since = min(int(e["timeStamp"]) for e in big)
    out, d2 = explorer_logs(1, FLUID_TOKEN, [TRANSFER_TOPIC, _pad(FLUID_TEAM_MULTISIG), None])
    print(f"  FLUID out of the Team Multisig: {d2}")
    by = {}
    for e in out or ():
        if int(e["timeStamp"]) < since:
            continue
        to, amt = "0x" + e["topics"][2][-40:], int(e["data"], 16) / 1e18
        n, tot, first = by.get(to, (0, 0.0, None))
        by[to] = (n + 1, tot + amt, first or pd.Timestamp(int(e["timeStamp"]), unit="s"))
    rows = [(a, v) for a, v in by.items() if v[1] >= min_fluid]
    print(f"  since {pd.Timestamp(since, unit='s').date()}: {len(rows)} recipient(s) of {min_fluid:,.0f}+ FLUID")
    for a, (n, tot, first) in sorted(rows, key=lambda kv: -kv[1][1]):
        bal = _bal(FLUID_TOKEN, a, "ethereum")
        print(f"    {a}  {tot:>14,.0f} FLUID in {n} transfer(s), first {first.date()}  {_code(a, 'ethereum')}  "
              f"holds {bal / 1e18 if bal is not None else float('nan'):,.0f}")
    print("  PASTE BACK the section: a ~5M recipient is wired as Fluid's IGP-137 custody wallet (non-circulating,\n"
          "  locked to 2030), which completes Fluid's on-chain set.")


# ===== FOLLOW-UPS TO 0eda6ce (Jake, 2026-10-10): FLUID CUSTODY, AETHIR ARR FORMULA, NEAR LOCKUPS =====
FLUID_IGP137_CUSTODY = "0xCaBebC7f76D53582a4be7d9972A2b4F531753fd7"   # config _NONCIRC_WALLETS["Fluid"] igp137_lock


def fluid_igp137_custody(since: str = "2026-08-14"):
    """Fluid's IGP-137 custody 0xCaBe… (wired as igp137_lock, Jake's probes15 2026-10-07): its explorer label (Blockscout
    v2 `name` / tags, Etherscan's verified contract name), code, FLUID balance now, and every FLUID transfer IN and OUT
    since `since` (the day the Team Multisig sent it 5,000,000). An outflow means the custody is no longer the full 5M
    and the wiring's premise ('locked per IGP-137') needs a look. Reads only."""
    import pandas as pd                                    # noqa: PLC0415
    a = FLUID_IGP137_CUSTODY
    head(f"FLUID — the IGP-137 custody {a}: label, balance, transfers since {since}")
    j, why = _polite(f"https://eth.blockscout.com/api/v2/addresses/{a}")
    if isinstance(j, dict):
        tags = [t.get("display_name") or t.get("label") for t in (j.get("public_tags") or [])]
        tags += [t.get("name") for t in ((j.get("metadata") or {}).get("tags") or [])]
        impls = [i.get("name") or i.get("address") for i in j.get("implementations") or []]
        print(f"  Blockscout: name {j.get('name')!r}; contract {j.get('is_contract')}; verified "
              f"{j.get('is_verified')}; implementations {impls}; tags {[t for t in tags if t] or 'none'}")
    else:
        print(f"  Blockscout label not read: {why}")
    src = _source(a)
    print(f"  Etherscan verified source: {src.get('name') or '-'}"
          + (f" (proxy -> {src.get('implementation')})" if src.get("proxy") else "")
          + (f" — {src['why']}" if src.get("why") else ""))
    print(f"  code: {_code(a, 'ethereum')}")
    bal = _bal(FLUID_TOKEN, a, "ethereum")
    print(f"  FLUID balance now: {bal / 1e18 if bal is not None else float('nan'):,.2f}")
    b0 = _block_at(int(pd.Timestamp(since, tz="UTC").timestamp()))
    if b0 is None:
        print("  no block for the start date — transfers not read")
        return
    for label, topics in (("IN", [TRANSFER_TOPIC, None, _pad(a)]), ("OUT", [TRANSFER_TOPIC, _pad(a), None])):
        logs, d = explorer_logs(1, FLUID_TOKEN, topics, b0)
        print(f"  FLUID {label} since {since} (block {b0:,}): {d}")
        tot = 0.0
        for e in logs or ():
            amt = int(e["data"], 16) / 1e18
            tot += amt
            other = "0x" + e["topics"][1 if label == "IN" else 2][-40:]
            print(f"    {pd.Timestamp(int(e['timeStamp']), unit='s')}  {amt:>16,.2f} FLUID  "
                  f"{'from' if label == 'IN' else 'to'} {other}  tx {e['transactionHash']}")
        if logs is not None:
            print(f"    total {label}: {tot:,.2f} FLUID in {len(logs)} transfer(s)")
    print("  PASTE BACK the section. No OUT rows and a 5,000,000 balance = the wiring stands as it is.")


def _now_utc() -> str:
    import pandas as pd                                    # noqa: PLC0415
    return str(pd.Timestamp.now(tz="UTC").floor("s"))


def aethir_arr_formula():
    """WHAT AETHIR'S ARR TILE IS COMPUTED FROM (follow-up to 0eda6ce): dashboard.aethir.com/protocol/demand-metric
    serves `"arr"` (tile "Annual Recurring Revenue (ARR) (1d)"); Aethir publishes no formula. This prints the object
    that holds `arr` (its scalar siblings, its list keys) and tests candidate run-rates built from the SAME payload's
    revenue lists — last week x 52, last month x 12, any daily-looking sibling x 365 — marking each within 1% of
    `arr`. A match names the formula; none means the input is not in the page. Reads only."""
    import json as _json                                   # noqa: PLC0415
    from fetch import aethir_pages as ap                   # noqa: PLC0415
    head("AETHIR — the ARR tile's formula, tested against the demand page's own revenue lists")
    html, why = _polite("https://dashboard.aethir.com/protocol/demand-metric")
    if not isinstance(html, str):
        print(f"  page not read: {why}")
        return
    arr, w = ap.key_scalar(html, "arr")
    if arr is None:
        print(f"  arr not read: {w}")
        return
    print(f"  arr = {arr:,.2f}  (read {_now_utc()})  -> per day {arr / 365:,.2f}, per week {arr / 52:,.2f}, "
          f"per month {arr / 12:,.2f}")
    text = ap.rsc_text(html)
    pos = text.find('"arr"')
    obj = ap._enclosing_object(text, pos) if pos >= 0 else None  # noqa: SLF001
    cands = {}
    if isinstance(obj, dict):
        scal = {k: v for k, v in obj.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
        lists = {k: len(v) for k, v in obj.items() if isinstance(v, list)}
        print(f"  the object holding arr: scalars {_json.dumps(scal)[:600]}; lists {lists}")
        for k, v in scal.items():
            if k != "arr" and v:
                cands.update({f"{k} x 365": v * 365, f"{k} x 52": v * 52, f"{k} x 12": v * 12, f"{k} (as is)": v})
    else:
        print("  the object holding arr did not parse — only the page-level lists are tested")
    weeks = ap.array_objects(html, "weeklyNetworkRevenue")
    if isinstance(weeks, list) and weeks:
        amts = [float(o.get("amount") or 0) for o in weeks]
        print(f"  weeklyNetworkRevenue: {len(amts)} weeks, last three "
              f"{[(o.get('startDate'), o.get('amount')) for o in weeks[-3:]]}")
        cands["last listed week x 52"] = amts[-1] * 52
        if len(amts) > 1:
            cands["second-to-last week x 52"] = amts[-2] * 52
            cands["last listed week / 7 x 365"] = amts[-1] / 7 * 365
            cands["last 4 weeks x 13"] = sum(amts[-4:]) * 13
            cands["last 13 weeks x 4"] = sum(amts[-13:]) * 4
    months = ap.array_objects(html, "monthlyNetworkRevenue")
    if isinstance(months, list) and months:
        earn = [float(o.get("earning") or 0) for o in months]
        print(f"  monthlyNetworkRevenue: {len(earn)} months, last three "
              f"{[(o.get('month'), o.get('earning')) for o in months[-3:]]}")
        cands["last listed month x 12"] = earn[-1] * 12
        if len(earn) > 1:
            cands["second-to-last month x 12"] = earn[-2] * 12
            cands["last 3 months x 4"] = sum(earn[-3:]) * 4
    hit = False
    for k, v in sorted(cands.items(), key=lambda kv: abs(kv[1] / arr - 1)):
        mark = "MATCH" if abs(v / arr - 1) <= 0.01 else ""
        hit = hit or bool(mark)
        print(f"    {k:<36} {v:>18,.2f}  {v / arr - 1:+8.2%}  {mark}")
    print("  VERDICT: " + ("the tile matches the candidate(s) marked MATCH" if hit else
                          "no candidate within 1% — the ARR's input is not in this page's payload; it stays "
                          "'Aethir's own figure, formula unpublished'"))


# THE LOCKUP LIST IS NOT READ FROM BIGQUERY (Jake's run on ab3c7fe 2026-10-11: NEAR's lakehouse query over
# receipt_actions dry-ran at 700.3 GB with 194 GB of October's budget left — "Do not use BigQuery for this"). It is the
# lockup factory's sub-accounts from NearBlocks' free API: near_lockup_accounts.
# near-public-lakehouse rust-extract-apis/lockups/src/lockup.rs is_bug_inside_contract: the RPC locked figure is wrong
NEAR_LOCKUP_BUGGY_CODE = ("3kVY9qcVRoW3B5498SMX6R3rtSLiCdmBzKs7zcnzDJ7Q", "DiC9bKCqUHqoYqUXovAnqugiuntHWnM3cAc7KrgaHTu")
NEAR_RPC_LIVE = ("https://rpc.mainnet.fastnear.com", "https://rpc.mainnet.near.org")


# ===== ONE PACER FOR EVERY NEAR RPC CALL (D2-8, Jake's lockup run of 2026-10-26: 456 + 84 x HTTP 429 and 132
# view_account errors from rpc.mainnet.near.org, nothing stored). Each endpoint is called at most once per its interval;
# an HTTP 429 / 5xx cools THAT endpoint for its Retry-After (else 5 s doubling to 60 s) and the call moves to the
# endpoint free soonest. Neither public endpoint publishes a limit (none was reproduced from the build environment), so
# the pacer adapts instead of assuming one. Thread-safe: near_lockups reads several lockups at once.
NEAR_RPC_PACE = {"https://rpc.mainnet.fastnear.com": 0.25, "https://rpc.mainnet.near.org": 1.0}
NEAR_RPC_ATTEMPTS = 8
# P2f-3 (behaviour-neutral for every figure: these change only WHEN a call is made, never what is asked or kept):
#  * Retry-After is read as delta-seconds OR an HTTP-date (RFC 9110); a non-finite, negative or unparseable value falls
#    back to the ladder, and one longer than NEAR_RETRY_AFTER_MAX_S is capped (float("inf") used to park an endpoint for
#    good);
#  * the production pacer adds jitter (NEAR_COOL_JITTER, only ever LATER than the server asked) so the workers do not
#    wake on the same tick;
#  * a 429 / 5xx / network error SLOWS THAT ENDPOINT'S SPACING for every thread (x1.5, at most NEAR_GAP_MAX_S a call; one
#    slow-down per spacing window, so four calls in flight on one 429 burst count once) and NEAR_GAP_FAST_AFTER clean
#    calls in a row speed it x0.9 back towards its base — the pattern fetch/archive.py NearArchive already uses, which
#    this pacer lacked (it kept firing at the base rate the moment each cool-down ended);
#  * one success no longer wipes the cool-down ladder: it resets after NEAR_STRIKE_RESET_OKS clean calls in a row.
NEAR_RETRY_AFTER_MAX_S = 600.0
NEAR_COOL_JITTER = 0.25
NEAR_GAP_SLOW, NEAR_GAP_FAST, NEAR_GAP_FAST_AFTER, NEAR_GAP_MAX_S = 1.5, 0.9, 25, 15.0
NEAR_STRIKE_RESET_OKS = 5


def retry_after_seconds(value, now: float | None = None) -> float | None:
    """A Retry-After header as seconds to wait: delta-seconds or an HTTP-date; None when absent, negative, not finite or
    unparseable (the caller then uses its ladder). Capped at NEAR_RETRY_AFTER_MAX_S."""
    import math                                            # noqa: PLC0415
    if value is None or str(value).strip() == "":
        return None
    try:
        secs = float(value)
    except (TypeError, ValueError):
        try:
            from email.utils import parsedate_to_datetime  # noqa: PLC0415
            secs = parsedate_to_datetime(str(value)).timestamp() - (time.time() if now is None else now)
        except (TypeError, ValueError, IndexError, OverflowError):
            return None
    if not math.isfinite(secs) or secs < 0:
        return None
    return min(secs, NEAR_RETRY_AFTER_MAX_S)


class _NearPacer:
    def __init__(self, pace: dict, default: float = 0.25, jitter: float = 0.0, rng=None, clock=None, sleep=None):
        import random                                      # noqa: PLC0415
        import threading                                   # noqa: PLC0415
        self.lock = threading.Lock()
        self.pace, self.default = dict(pace), default
        self.jitter, self.rng = float(jitter), rng or random.random
        self.clock, self.sleep = clock or time.monotonic, sleep or time.sleep
        self.next_ok: dict = {}
        self.strikes: dict = {}
        self.clean: dict = {}                              # consecutive clean calls (strike reset, speed-up)
        self.mult: dict = {}                               # spacing multiplier per endpoint (1.0 = the base pace)
        self.slowed_until: dict = {}
        self.stats = {"calls": 0, "throttled": 0, "cooled_s": 0.0, "slowdowns": 0}

    def _gap(self, url: str) -> float:
        base = self.pace.get(url, self.default)
        return min(base * self.mult.get(url, 1.0), max(base, NEAR_GAP_MAX_S))

    def pick(self, urls) -> str:
        with self.lock:
            return min(urls, key=lambda u: self.next_ok.get(u, 0.0))

    def wait_turn(self, url: str, sleep=None) -> None:
        sleep = sleep or self.sleep
        while True:
            with self.lock:
                now = self.clock()
                at = self.next_ok.get(url, 0.0)
                if now >= at:
                    self.next_ok[url] = now + self._gap(url)
                    self.stats["calls"] += 1
                    return
                wait = at - now
            sleep(min(wait, 5.0))

    def throttled(self, url: str, retry_after=None) -> float:
        with self.lock:
            now = self.clock()
            self.strikes[url] = self.strikes.get(url, 0) + 1
            self.clean[url] = 0
            cool = retry_after_seconds(retry_after)
            if cool is None:
                cool = min(60.0, 5.0 * 2 ** (self.strikes[url] - 1))
            if self.jitter > 0:
                cool += cool * self.jitter * self.rng()          # only ever later than the server asked
            self.next_ok[url] = max(self.next_ok.get(url, 0.0), now + cool)
            if now >= self.slowed_until.get(url, 0.0):          # one slow-down per burst of 429s, not one per call
                base = self.pace.get(url, self.default)
                top = max(1.0, NEAR_GAP_MAX_S / base) if base > 0 else 1.0     # the gap never passes NEAR_GAP_MAX_S
                self.mult[url] = min(self.mult.get(url, 1.0) * NEAR_GAP_SLOW, top)
                self.slowed_until[url] = now + cool + self._gap(url)
                self.stats["slowdowns"] += 1
            self.stats["throttled"] += 1
            self.stats["cooled_s"] += cool
            return cool

    def ok(self, url: str) -> None:
        with self.lock:
            self.clean[url] = self.clean.get(url, 0) + 1
            if self.clean[url] >= NEAR_STRIKE_RESET_OKS:
                self.strikes[url] = 0
            if self.clean[url] % NEAR_GAP_FAST_AFTER == 0 and self.mult.get(url, 1.0) > 1.0:
                self.mult[url] = max(1.0, self.mult[url] * NEAR_GAP_FAST)


NEAR_PACER = _NearPacer(NEAR_RPC_PACE, jitter=NEAR_COOL_JITTER)
# P2a D4 (near_lockups_at_block): a read pinned at a PAST block goes to the archival endpoints for every call — set only
# for the duration of that read, then restored
_NEAR_URLS_OVERRIDE: tuple = ()


def _near_post(params: dict, method: str = "query", urls: tuple | None = None, attempts: int | None = None):
    """Yields (url, json) — one JSON-RPC call through NEAR_PACER, LAZILY: the next endpoint is asked only when the caller
    asks for another answer (it stops at the first usable one, so a good answer costs one call). HTTP 429 / 5xx and
    network errors yield {"_transient": why} (the endpoint cools; the next attempt goes where the pacer allows); a 200
    — an error object included — is that endpoint's answer, and each endpoint answers at most once."""
    urls = tuple(urls or _NEAR_URLS_OVERRIDE or NEAR_RPC_LIVE)
    answered = set()
    for _ in range(int(attempts or NEAR_RPC_ATTEMPTS)):
        left = [u for u in urls if u not in answered]
        if not left:
            break
        url = NEAR_PACER.pick(left)
        NEAR_PACER.wait_turn(url)
        try:
            r = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                              headers=_ua(), timeout=TIMEOUT)
        except Exception as e:  # noqa: BLE001
            why = f"{urlparse(url).netloc}: {type(e).__name__}"
            NEAR_PACER.throttled(url)
            yield url, {"_transient": why}
            continue
        if r.status_code == 429 or r.status_code >= 500:
            why = f"{urlparse(url).netloc}: HTTP {r.status_code}"
            NEAR_PACER.throttled(url, r.headers.get("Retry-After"))
            yield url, {"_transient": why}
            continue
        NEAR_PACER.ok(url)
        answered.add(url)
        try:
            j = r.json()
        except ValueError:
            j = {"_transient": f"{urlparse(url).netloc}: not JSON (HTTP {r.status_code})"}
        yield url, j


def _near_view(account: str, method: str, args: dict | None = None, block_id: int | None = None, pace: float = 0.12,
               urls: tuple | None = None):
    """call_function on a NEAR contract at `block_id` (or final): (result, why), through NEAR_PACER (D2-8; `pace` is
    kept for callers, the pacer spaces calls now). The lockup getters return JSON."""
    import base64                                          # noqa: PLC0415
    import json as _json                                   # noqa: PLC0415
    params = {"request_type": "call_function", "account_id": account, "method_name": method,
              "args_base64": base64.b64encode(_json.dumps(args or {}).encode()).decode()}
    params.update({"block_id": block_id} if block_id else {"finality": "final"})
    why = ""
    for url, j in _near_post(params, urls=urls):
        if "_transient" in j:
            why = j["_transient"]
            continue
        res = j.get("result") or {}
        if "result" in res:
            return _json.loads(bytes(res["result"]).decode() or "null"), ""
        why = f"{urlparse(url).netloc}: {(j.get('error') or res.get('error') or 'no result')!s:.160}"
        if "MethodNotFound" in why or "CodeDoesNotExist" in why or "does not exist" in why:
            return None, why
    return None, why


NEAR_LOCKUP_LIST_URL = "https://api.nearblocks.io/v3/accounts/lockup.near/subaccounts"


def _lockup_list_page(params: dict, headers: dict) -> tuple[int | None, dict | None, str | None]:
    """One page of NearBlocks' lockup list: (HTTP status or None, JSON or None, Retry-After or the error's name)."""
    try:
        r = requests.get(NEAR_LOCKUP_LIST_URL, params=params, headers=headers, timeout=60)
    except requests.RequestException as e:
        return None, None, type(e).__name__
    if r.status_code != 200:
        return r.status_code, None, r.headers.get("Retry-After")
    return 200, r.json(), None


def lockup_list_wait(retries: int, retry_after) -> float:
    """Seconds to wait after a throttled page (R10.B3c): the server's Retry-After where it gives a number (at most 120),
    else 2^retries, at most 60."""
    try:
        return max(1.0, min(120.0, float(retry_after)))
    except (TypeError, ValueError):
        return float(min(60, 2 ** int(retries)))


def near_lockup_accounts(say=print, pace: float = 1.0, refresh: bool = False, fetch=None, sleep=None,
                         root=None) -> tuple[list, str]:
    """([live *.lockup.near], how) — the lockup factory's sub-accounts from NearBlocks' free API (Jake's run on ab3c7fe
    2026-10-11: "Do not use BigQuery for this" — the receipt_actions list dry-ran at 700.3 GB). Every *.lockup.near is a
    sub-account of lockup.near; /v3/accounts/lockup.near/subaccounts pages them 100 at a time (cursor `next`), each with
    its `deleted` record — a deleted lockup is dropped. NEARBLOCKS_API_KEY is sent as a Bearer header when set (never
    printed). The finished list is cached locally (LogCache root near-lockups.txt, one account a line — never printed,
    never committed) and reused for a day; a paging run that stops resumes from its cursor next time.
    R10.B3c — CACHED AND SLOWER (Jake 2026-11-18: a throttled NearBlocks left no list and so no weekly read): a 429
    waits the server's Retry-After and DOUBLES the pace between pages (to config.NEAR_LOCKUP_LIST_MAX_PACE_S at most);
    when the paging still cannot finish, the last COMPLETE list is used while it is at most
    config.NEAR_LOCKUP_LIST_MAX_AGE_DAYS old — `how` says so with its age — and the cursor is kept for the next run.
    `fetch(params, headers) -> (status, json, retry_after)`, `sleep` and `root` are injectable (the tests' fake reader)."""
    import os                                              # noqa: PLC0415
    import time as _t                                      # noqa: PLC0415
    import progress                                       # noqa: PLC0415
    from fetch.logcache import LogCache                    # noqa: PLC0415
    import config as _cfg                                  # noqa: PLC0415
    from pathlib import Path as _Path                      # noqa: PLC0415
    root = _Path(root) if root is not None else LogCache().root
    root.mkdir(parents=True, exist_ok=True)
    fetch = fetch or _lockup_list_page
    sleep = sleep or _t.sleep
    max_pace = float(_cfg.NEAR_LOCKUP_LIST_MAX_PACE_S)

    def cached_fallback(why: str) -> tuple[list, str]:
        """The last complete list, if it is young enough — else no list (the caller stores nothing)."""
        if done.exists():
            age_d = (_t.time() - done.stat().st_mtime) / 86400.0
            if age_d <= float(_cfg.NEAR_LOCKUP_LIST_MAX_AGE_DAYS):
                accts = [ln.strip() for ln in done.read_text(encoding="utf-8").splitlines() if ln.strip()]
                if accts:
                    return accts, (f"{why} — THE CACHED LIST IS USED: {len(accts):,} lockup(s), cached "
                                   f"{_t.strftime('%Y-%m-%d %H:%M', _t.gmtime(done.stat().st_mtime))} UTC, "
                                   f"{age_d:.1f} day(s) old (at most {_cfg.NEAR_LOCKUP_LIST_MAX_AGE_DAYS}); a lockup "
                                   f"created since is not in it")
        return [], why
    done, part = root / "near-lockups.txt", root / "near-lockups.partial.json"
    heights = root / "near-lockups-heights.json"     # P2a D4: {account: [created height, deleted height or 0]}
    if done.exists() and _t.time() - done.stat().st_mtime < 86400 and not refresh:
        accts = [ln.strip() for ln in done.read_text(encoding="utf-8").splitlines() if ln.strip()]
        return accts, f"the list cached {_t.strftime('%Y-%m-%d %H:%M', _t.gmtime(done.stat().st_mtime))} UTC"
    st = json.loads(part.read_text()) if part.exists() else {"next": None, "live": [], "deleted": 0, "pages": 0,
                                                              "created": [None, None]}
    key = os.environ.get("NEARBLOCKS_API_KEY")
    hdr = {**_ua(), **({"Authorization": f"Bearer {key}"} if key else {})}
    t0, retries = _t.time(), 0
    while True:
        params = {"limit": 100, **({"next": st["next"]} if st["next"] else {})}
        status, j, extra = fetch(params, hdr)
        if status is None or status == 429 or status >= 500:
            retries += 1
            if retries > 6:
                part.write_text(json.dumps(st))
                return cached_fallback(f"STOPPED after {st['pages']} page(s) ({status if status is not None else extra}"
                                       f"); the next run resumes at the cursor")
            if status == 429:
                pace = min(max_pace, max(pace, 1.0) * 2)   # R10.B3c: slower for the rest of the run
            sleep(lockup_list_wait(retries, extra if status == 429 else None))
            continue
        if status != 200:
            part.write_text(json.dumps(st))
            return cached_fallback(f"NearBlocks answered HTTP {status} on page {st['pages'] + 1} (host "
                                   f"api.nearblocks.io)")
        retries = 0
        for a in j.get("data") or []:
            ct = int(((a.get("created") or {}).get("block") or {}).get("block_timestamp") or 0) // 10 ** 9
            if ct:
                lo, hi = st.setdefault("created", [None, None])
                st["created"] = [min(lo or ct, ct), max(hi or ct, ct)]
            if str(a.get("account_id", "")).endswith(".lockup.near"):
                hgt = lambda k: int((((a.get(k) or {}).get("block") or {}).get("block_height")) or 0)  # noqa: E731
                gone = bool((a.get("deleted") or {}).get("transaction_hash"))
                st.setdefault("heights", {})[a["account_id"]] = [hgt("created"),
                                                                 (hgt("deleted") or -1) if gone else 0]
            if (a.get("deleted") or {}).get("transaction_hash"):
                st["deleted"] += 1
            elif str(a.get("account_id", "")).endswith(".lockup.near"):
                st["live"].append(a["account_id"])
        st["pages"] += 1
        progress.tick("NearBlocks lockup list, pages", st["pages"], None)
        st["next"] = (j.get("meta") or {}).get("next_page")
        if st["pages"] % 50 == 0:
            part.write_text(json.dumps(st))
            say(f"    … {st['pages']} page(s): {len(st['live']):,} live, {st['deleted']:,} deleted "
                f"({_t.time() - t0:,.0f}s)")
        if not st["next"] or not j.get("data"):
            break
        sleep(pace)
    accts = sorted(set(st["live"]))
    done.write_text("\n".join(accts) + "\n", encoding="utf-8")
    heights.write_text(json.dumps(st.get("heights") or {}), encoding="utf-8")
    part.unlink(missing_ok=True)
    lo, hi = st.get("created") or [None, None]
    span = (f", created {_t.strftime('%Y-%m-%d', _t.gmtime(lo))} .. {_t.strftime('%Y-%m-%d', _t.gmtime(hi))}"
            if lo and hi else "")
    return accts, (f"NearBlocks: {st['pages']} page(s), {len(accts):,} live and {st['deleted']:,} deleted lockup(s)"
                   f"{span}, {_t.time() - t0:,.0f}s this run")


# THE LAKEHOUSE'S RECOMPUTATION FOR THE BUGGY LOCKUPS (Jake 2026-10-12, decision 8 on e4e50b0). near-public-lakehouse
# @76e0b2cd rust-extract-apis/lockups/src/lockup.rs: the contract's raw state (view_state, Borsh LockupContract,
# lockup_types.rs) with transfers_information forced to TransfersEnabled at the phase-2 timestamp, then
# get_locked_amount(timestamp, has_bug) — for the two buggy code hashes the release starts at the transfers timestamp
# (core-contracts PR #136), not at the lockup timestamp. Reproduced here line for line.
NEAR_TRANSFERS_ENABLED_NS = 1602614338293769340          # 2020-10-13 18:38:58.293 UTC (lockup.rs TRANSFERS_ENABLED)


class _Borsh:
    def __init__(self, b: bytes):
        self.b, self.i = b, 0

    def take(self, n):
        v = self.b[self.i:self.i + n]
        if len(v) != n:
            raise ValueError("lockup state shorter than its layout")
        self.i += n
        return v

    def u8(self):
        return self.take(1)[0]

    def u32(self):
        return int.from_bytes(self.take(4), "little")

    def u64(self):
        return int.from_bytes(self.take(8), "little")

    def u128(self):
        return int.from_bytes(self.take(16), "little")

    def string(self):
        return self.take(self.u32()).decode()

    def option(self, fn):
        return fn() if self.u8() else None


def near_lockup_state(raw: bytes) -> dict:
    """LockupContract (lockup_types.rs) from its Borsh bytes: owner, lockup_information, vesting_information."""
    r = _Borsh(raw)
    owner = r.string()
    li = {"lockup_amount": r.u128(), "termination_withdrawn_tokens": r.u128(), "lockup_duration": r.u64(),
          "release_duration": r.option(r.u64), "lockup_timestamp": r.option(r.u64)}
    t = r.u8()
    li["transfers"] = ("enabled", r.u64()) if t == 0 else ("disabled", r.string())
    v = r.u8()
    if v == 0:
        vest = ("none",)
    elif v == 1:
        vest = ("hash", r.take(r.u32()))
    elif v == 2:
        vest = ("schedule", r.u64(), r.u64(), r.u64())          # start, cliff, end
    elif v == 3:
        vest = ("terminating", r.u128(), r.u8())                 # unvested_amount, status
    else:
        raise ValueError(f"unknown VestingInformation tag {v}")
    out = {"owner": owner, "lockup": li, "vesting": vest}
    # D4-1c: THE STATE'S TAIL (lib.rs LockupContract): staking_pool_whitelist_account_id, staking_information
    # Option<{staking_pool_account_id, status u8, deposit_amount u128}>, foundation_account_id Option<AccountId>. The
    # known deposit is what get_balance adds to the account balance. A tail that does not parse leaves `deposit` None
    # (the state route then reads that lockup by its getters).
    try:
        out["whitelist"] = r.string()
        stk = r.option(lambda: (r.string(), r.u8(), r.u128()))
        out["staking_pool"], out["deposit"] = (stk[0], stk[2]) if stk else (None, 0)
        out["foundation"] = r.option(r.string)
        if r.i != len(r.b):
            out["deposit"] = None
    except (ValueError, UnicodeDecodeError):
        out["deposit"] = None
    return out


def near_locked_getter(state: dict, ts: int) -> int:
    """getters.rs get_locked_amount (near/core-contracts@1b0436c9), exactly — the state's OWN transfers information
    (a lockup whose state still says transfers disabled is wholly locked, as its getter says), the release counted from
    the lockup timestamp. For the fixed code only: the two buggy code hashes are recomputed as the lakehouse does."""
    li = state["lockup"]
    amount, withdrawn = li["lockup_amount"], li["termination_withdrawn_tokens"]
    if li["transfers"][0] == "enabled":
        lockup_ts = max(li["transfers"][1] + li["lockup_duration"], li["lockup_timestamp"] or 0)
        if lockup_ts <= ts:
            rd = li["release_duration"]
            unreleased = 0
            if rd is not None:
                end = lockup_ts + rd
                unreleased = 0 if ts >= end else amount * (end - ts) // rd
            return max(max(unreleased - withdrawn, 0), near_unvested(state, ts))
    return amount - withdrawn


def near_lockup_from_state(state: dict, account_amount: int, ts: int, buggy: bool) -> dict | None:
    """One lockup's figures from its view_account amount and its state, as its getters give them (D4-1c):
    get_balance = account balance + known deposit; get_locked_amount (getters.rs, or the lakehouse's recomputation for
    the buggy code); unvested as get_unvested_amount; get_owners_balance = balance − locked, floored at 0. None when
    the state's tail did not parse (the lockup is then read by its getters)."""
    if state.get("deposit") is None:
        return None
    bal = int(account_amount) + int(state["deposit"])
    if bal == 0:
        return {"zero": True}
    locked = near_locked_recomputed(state, ts, True) if buggy else near_locked_getter(state, ts)
    out = {"balance": str(bal), "locked": str(locked), "unvested": str(near_unvested(state, ts)),
           "owners": str(max(bal - locked, 0)),
           # R10.B3b: the lockup's known deposit at its staking pool — what it has staked (it earns)
           "staked": str(int(state["deposit"]))}
    if buggy:
        out["buggy"] = True
    return out


def near_unvested(state: dict, ts: int) -> int:
    """lockup.rs get_unvested_amount (a private vesting hash counts 0, as the lakehouse assumes)."""
    li, v = state["lockup"], state["vesting"]
    if v[0] == "terminating":
        return v[1]
    if v[0] != "schedule":
        return 0
    start, cliff, end = v[1], v[2], v[3]
    if ts < cliff:
        return li["lockup_amount"]
    if ts >= end:
        return 0
    return li["lockup_amount"] * (end - ts) // (end - start)


def near_locked_recomputed(state: dict, ts: int, has_bug: bool) -> int:
    """lockup.rs get_locked_amount, transfers forced enabled at NEAR_TRANSFERS_ENABLED_NS."""
    li = state["lockup"]
    tr = NEAR_TRANSFERS_ENABLED_NS
    amount, withdrawn = li["lockup_amount"], li["termination_withdrawn_tokens"]
    lockup_ts = max(tr + li["lockup_duration"], li["lockup_timestamp"] or 0)
    if lockup_ts > ts:
        return amount - withdrawn
    rd = li["release_duration"]
    unreleased = 0
    if rd:
        start = tr if has_bug else lockup_ts
        end = start + rd
        unreleased = 0 if ts >= end else amount * (end - ts) // rd
    unvested = near_unvested(state, ts)
    return max(max(unreleased - withdrawn, 0), unvested)


def _near_code_hash(account: str, block_id: int, urls: tuple | None = None) -> tuple[str | None, str]:
    """(code_hash, why) at `block_id` — None with the reason when no endpoint answers (an error reply is NOT a
    non-buggy lockup: 2026-10-12, a garbage-collected block read 1,960 lockups as 0 buggy). Through NEAR_PACER."""
    why = ""
    for url, va in _near_post({"request_type": "view_account", "account_id": account, "block_id": block_id}, urls=urls):
        if "_transient" in va:
            why = f"view_account {va['_transient']}"
            continue
        code = (va.get("result") or {}).get("code_hash")
        if code:
            return code, ""
        err = va.get("error") or {}
        why = f"{urlparse(url).netloc}: view_account {(err.get('cause') or {}).get('name') or err.get('name') or 'no result'}"
    return None, why


def _near_view_state(account: str, block_id: int, urls: tuple | None = None) -> tuple[bytes | None, str]:
    """The contract's raw state value (the lockup keeps one key, the serialised LockupContract). Through NEAR_PACER."""
    import base64                                          # noqa: PLC0415
    why = ""
    for url, j in _near_post({"request_type": "view_state", "account_id": account, "prefix_base64": "",
                              "block_id": block_id}, urls=urls):
        if "_transient" in j:
            why = j["_transient"]
            continue
        vals = (j.get("result") or {}).get("values") or []
        if vals:
            return base64.b64decode(vals[0]["value"]), ""
        why = f"{urlparse(url).netloc}: no state"
    return None, why


def near_lockups_buggy_recompute(block_id: int | None = 219_544_718, workers: int = 4):
    """THE BUGGY-CODE LOCKUPS (1,729 with a balance at Jake's block; his probe flagged 1,685): RPC get_locked_amount
    vs the lakehouse's recomputation from each lockup's own schedule (Jake 2026-10-12, decision 8). Default block = Jake's 2026-10-11 15:50 UTC probe (219,544,718). Per live
    lockup: view_account (code hash); for the two buggy hashes: view_state (the schedule) and get_locked_amount (the RPC
    figure), at that block. AGGREGATES ONLY — no account is named. ~2 calls a lockup + 2 more for each buggy one."""
    import time as _t                                      # noqa: PLC0415
    from concurrent.futures import ThreadPoolExecutor      # noqa: PLC0415
    import progress                                       # noqa: PLC0415
    head("NEAR — buggy-code lockups: RPC locked vs the lakehouse's recomputation (lockup.rs, has_bug)")
    accounts, how = near_lockup_accounts()
    print(f"  {how}")
    if not accounts:
        return None
    blk = (rpc(NEAR_RPC_LIVE[0], "block", {"block_id": block_id}) if block_id else
           rpc(NEAR_RPC_LIVE[0], "block", {"finality": "final"})).get("result") or {}
    height, ts = blk["header"]["height"], int(blk["header"]["timestamp"])
    print(f"  block {height:,} (timestamp {ts}), {len(accounts):,} live lockup(s), {workers} worker(s)")

    # A PAST BLOCK IS READ FROM THE ARCHIVAL NODES (2026-10-12: the public node had garbage-collected Jake's block)
    from fetch.archive import near_archival_endpoints     # noqa: PLC0415
    urls = (*near_archival_endpoints(), *NEAR_RPC_LIVE) if block_id else tuple(NEAR_RPC_LIVE)

    def one(acc):
        code, why0 = _near_code_hash(acc, height, urls)
        if code is None:
            return ("unread", why0)
        if code not in NEAR_LOCKUP_BUGGY_CODE:
            return ("ok", None)
        # THE SAME SET AS near_lockups: a zero-balance lockup is skipped before its locked is read (1,729 at block 219,544,718)
        bal, whyb = _near_view(acc, "get_balance", block_id=height, urls=urls)
        if bal is None:
            return ("unread", whyb)
        if int(bal) == 0:
            return ("zero", None)
        raw, why = _near_view_state(acc, height, urls)
        rpc_locked, why2 = _near_view(acc, "get_locked_amount", block_id=height, urls=urls)
        if raw is None or rpc_locked is None:
            return ("unread", why or why2)
        try:
            st = near_lockup_state(raw)
        except ValueError as e:
            return ("unread", f"state: {e}")
        return ("buggy", (int(rpc_locked), near_locked_recomputed(st, ts, True), near_unvested(st, ts)))
    out = {"buggy": 0, "zero": 0, "rpc": 0, "recomputed": 0, "unvested": 0, "unread": 0, "errors": {},
           "height": height, "retried": 0}
    t0 = _t.time()
    got = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for k, r in enumerate(ex.map(one, accounts), 1):
            got.append(r)
            progress.tick("lockups", k, len(accounts))
            if k % 250 == 0:
                print(f"    … {k:,}/{len(accounts):,} ({_t.time() - t0:,.0f}s)", flush=True)
    # ONE SLOW RETRY of the unread (a 429 or a node's hiccup is not a fact about the lockup)
    again = [i for i, (kind, _v) in enumerate(got) if kind == "unread"]
    for i in again:
        _t.sleep(1.0)
        got[i] = one(accounts[i])
    out["retried"] = len(again)
    for kind, v in got:
        if kind == "zero":
            out["zero"] += 1
        if kind == "buggy":
            out["buggy"] += 1
            out["rpc"] += v[0]
            out["recomputed"] += v[1]
            out["unvested"] += min(v[2], v[1])
        elif kind == "unread":
            out["unread"] += 1
            out["errors"][str(v)[:60]] = out["errors"].get(str(v)[:60], 0) + 1
    y = 10 ** 24
    print(f"\n  buggy-code lockups read (balance > 0): {out['buggy']:,}; zero balance {out['zero']:,}; unreadable "
          f"{out['unread']:,} after one retry of {out['retried']:,} {out['errors'] or ''}")
    print(f"  RPC get_locked_amount (the contracts' own, known off)  {out['rpc'] / y:>18,.0f} NEAR")
    print(f"  RECOMPUTED (lakehouse lockup.rs, has_bug)              {out['recomputed'] / y:>18,.0f} NEAR")
    print(f"    difference recomputed − RPC                          {(out['recomputed'] - out['rpc']) / y:>+18,.0f} NEAR")
    print(f"    of the recomputed, still unvested                    {out['unvested'] / y:>18,.0f} NEAR")
    print("  PASTE BACK the totals.")
    return out


def near_lockups(limit: int | None = None, resume: bool = True, workers: int = 4, cache_path=None,
                 route: str | None = None, block_id: int | None = None, accounts: list | None = None):
    """NEAR LOCKUPS, FROM THE CONTRACTS' OWN VIEW METHODS (follow-up to 0eda6ce). The list: every live *.lockup.near —
    the lockup factory's sub-accounts from NearBlocks' free API (near_lockup_accounts; Jake's run on ab3c7fe 2026-10-11:
    no BigQuery), or a file NEAR_LOCKUPS_FILE (one account per line). Per lockup, at ONE block (near/core-contracts
    @1b0436c9 lockup/src/getters.rs):
      get_balance          everything, incl. NEAR deposited to a staking pool
      get_locked_amount    locked by lockup OR vesting — NEAR's own 'locked' (what its circulating figure subtracts)
      get_vesting_information -> get_unvested_amount(schedule)   still UNVESTED (Terminating: its unvested_amount;
                           None / a private hash: 0, as the contract itself treats it)
      locked − unvested    VESTED BUT STILL LOCKED by the lockup's release schedule
      get_owners_balance   vested AND released, not withdrawn (balance − locked; may sit in a staking pool)
    Lockups on the two buggy code hashes (near-public-lakehouse lockup.rs) are totalled apart: their RPC locked figure
    is known to be wrong. AGGREGATES ONLY are printed — no account is named. Nothing is stored. THE COST, said first:
    the list is ~1 NearBlocks call per 100 lockup accounts ever created (free; no BigQuery), then 2-6 NEAR RPC view
    calls per live lockup (free public RPC).

    RESUMABLE AT ONE PINNED BLOCK (D2-8): each lockup's result is cached (LogCache root near-lockups-read.json — local,
    never printed, never committed) with the block it was read at; a rerun re-reads only the lockups not yet read, at
    the SAME block, while the pin is at most NEAR_LOCKUP_PIN_MAX_H old and the RPC still serves that block (the public
    nodes keep ~5 epochs). Otherwise a new pin starts. `workers` lockups are read at once, every call through
    NEAR_PACER. The totals are over the lockups read at the pin; `unreadable` counts the rest (never a partial total:
    near_lockups_weekly stores only when it is 0)."""
    import os                                              # noqa: PLC0415
    import time as _t                                      # noqa: PLC0415
    head("NEAR — lockup contracts: unvested vs vested-but-locked vs released-not-withdrawn (contracts' own getters)")
    path = os.environ.get("NEAR_LOCKUPS_FILE")
    if accounts is not None:                               # P2a D4: the lockups alive at a past block, chosen by the caller
        accounts = sorted(set(accounts))
        print(f"  {len(accounts):,} lockup account(s) given by the caller")
    elif path:
        with open(path, encoding="utf-8") as fh:
            accounts = sorted({ln.strip() for ln in fh if ln.strip().endswith(".lockup.near")})
        print(f"  {len(accounts):,} lockup account(s) from the file")
    else:
        print("  COST: the list pages NearBlocks' free API (1 call per 100 lockup accounts ever created; no BigQuery), "
              "then 2-6 free NEAR RPC view calls per live lockup")
        accounts, how = near_lockup_accounts()
        print(f"  {how}")
        if not accounts:
            print("  no list — nothing read")
            return None
    if limit:
        accounts = accounts[:int(limit)]
    from concurrent.futures import ThreadPoolExecutor, as_completed   # noqa: PLC0415
    from pathlib import Path as _P                         # noqa: PLC0415
    cache_f = _P(cache_path) if cache_path else _lockup_cache_path()
    cache = _lockup_cache_load(cache_f) if resume else None
    # P2a D4: A READ PINNED AT A NAMED PAST BLOCK (near_lockups_at_block, archival endpoints) resumes only at that block;
    # its pin does not age out (an archival node keeps the block)
    if cache and block_id and int(cache.get("height") or 0) != int(block_id):
        cache = None
    mode = _lockup_pin_mode(cache) if cache and not block_id else None
    if cache and not block_id and mode is None:
        print(f"  a cached read at block {cache['height']:,} (pinned {cache['pinned_at']}) can no longer be resumed — "
              f"older than {NEAR_LOCKUP_PIN_ARCHIVAL_MAX_H} h or no longer served; a new pin starts")
        cache = None
    if mode == "archival" and not _NEAR_URLS_OVERRIDE:
        # R45e lane F: the live nodes no longer serve the pinned block; the read continues at it on the archival nodes
        print(f"  the read pinned at block {int(cache['height']):,} ({cache['pinned_at']}) is past what the live nodes "
              f"keep — it continues AT THE SAME BLOCK on the archival endpoints (host only: "
              f"{', '.join(urlparse(u).netloc for u in _archival_urls())})", flush=True)
        return _archival_read(lambda: near_lockups(limit=limit, resume=resume, workers=workers, cache_path=cache_path,
                                                   route=route, block_id=None, accounts=accounts))
    if cache:
        height, block_ts = int(cache["height"]), int(cache["block_ts"])
        done = sum(1 for a in accounts if a in cache["results"])
        print(f"  RESUMING the read pinned at block {height:,} ({cache['pinned_at']}): {done:,} of {len(accounts):,} "
              f"lockup(s) already read there; reading the rest at the same block")
    else:
        hdr, whys = {}, []
        for _try in range(NEAR_LOCKUP_PIN_TRIES):          # P2f-3: a 429 storm at the start must not end the run
            for _u, j in _near_post({"block_id": int(block_id)} if block_id else {"finality": "final"}, method="block"):
                hdr = (j.get("result") or {}).get("header") or {}
                if hdr.get("height"):
                    break
                whys.append(j.get("_transient") or "no header")
            if hdr.get("height"):
                break
        if not hdr.get("height"):
            print(f"  no endpoint gave the final block ({whys}) — nothing read")
            return None
        height, block_ts = int(hdr["height"]), int(hdr.get("timestamp") or 0)
        cache = {"height": height, "block_ts": block_ts, "pinned_at": _now_utc(), "results": {}}
        print(f"  new pin: every read at block {height:,} ({cache['pinned_at']})")
    route = route or cache.get("route") or NEAR_LOCKUP_ROUTE
    cache["route"] = route
    todo = [a for a in accounts if a not in cache["results"]]
    # D4-1b: THE ETA FROM THROTTLED THROUGHPUT, not the raw call rate (Jake's run of 2026-10-26: "~78 min" promised, 4h35m
    # taken — 2,733 of 15,183 calls throttled, 28,620 s cooled). calls a lockup by route x the calls a second measured
    # end to end on the last full read (429 cool-downs included); Jake's run until a read here measures one.
    tp = _lockup_throughput()
    cpl = NEAR_LOCKUP_CALLS_PER_LOCKUP[route]
    calls = int(len(todo) * cpl)
    eta = calls / max(tp["calls_per_s"], 1e-6)
    print(f"  {len(todo):,} lockup(s) to read by the {route} route, ~{calls:,} RPC calls ({cpl:g} a lockup); ETA "
          f"~{eta / 3600:,.1f} h at the {tp['calls_per_s']:.2f} calls/s measured end to end {tp['measured']} "
          f"({tp['how']}) — throttling included", flush=True)
    errs: dict = {}
    t0 = _t.time()
    calls0 = NEAR_PACER.stats["calls"]
    import progress                                       # noqa: PLC0415
    n_done = n_all = 0
    # P2f-3: A LOCKUP THAT COULD NOT BE READ (its call used up NEAR_RPC_ATTEMPTS under 429s) is tried again LAST in the same
    # run — up to NEAR_LOCKUP_SWEEPS sweeps in all, stopping at a sweep that reads nothing new — at the SAME block, through
    # the same pacer (whose cool-downs are the pause). Nothing already read is read again; the errors counted are the LAST
    # sweep's, so one lockup is never counted once per sweep. Same calls, same block, same figures; only fewer manual reruns.
    pool = ThreadPoolExecutor(max_workers=max(1, int(workers)))
    try:
        for sweep in range(max(1, int(NEAR_LOCKUP_SWEEPS))):
            batch = [a for a in todo if a not in cache["results"]]
            if not batch:
                break
            if sweep:
                print(f"  sweep {sweep + 1}: {len(batch):,} lockup(s) not read yet are tried again at block {height:,} "
                      f"(pacer {NEAR_PACER.stats})", flush=True)
            errs, n_done, before = {}, 0, len(cache["results"])
            futs = {pool.submit(_read_one, acc, height, block_ts, route, _validate_this(acc)): acc for acc in batch}
            for fut in as_completed(futs):
                acc = futs[fut]
                n_done += 1
                n_all += 1
                progress.tick("lockups read", n_done, len(batch))
                try:
                    res, why = fut.result()
                except Exception as e:  # noqa: BLE001 — one lockup's surprise is that lockup's failure, not the run's
                    res, why = None, f"{type(e).__name__}: {str(e)[:80]}"
                if res is not None:
                    cache["results"][acc] = res
                else:
                    errs[why[:60]] = errs.get(why[:60], 0) + 1
                if n_done % 25 == 0:
                    _lockup_cache_save(cache_f, cache)
                if n_done % 100 == 0 or n_done == len(batch):    # kept in the daily log as printed (D2-8a)
                    el = _t.time() - t0
                    print(f"    … {n_done:,}/{len(batch):,} lockups at block {height:,} ({el / 60:,.1f} min; ~"
                          f"{el / n_done * (len(batch) - n_done) / 60:,.0f} min left; pacer {NEAR_PACER.stats})",
                          flush=True)
            _lockup_cache_save(cache_f, cache)
            if len(cache["results"]) == before:             # a sweep that read nothing new: more sweeps would only wait
                break
    finally:
        pool.shutdown(wait=True, cancel_futures=True)       # an interrupt leaves no queue of reads behind it
        _lockup_cache_save(cache_f, cache)
    n_done = n_all
    yocto = 10 ** 24
    # D4-1c: A STATE-ROUTE FIGURE THAT DISAGREES WITH THE GETTERS ON ANY CHECKED LOCKUP condemns the route for this pin:
    # every state-route result is dropped and the read goes on by the getters (nothing stored until it is complete)
    bad = {a: r["mismatch"] for a, r in cache["results"].items() if r.get("mismatch")}
    if bad:
        drop = [a for a, r in cache["results"].items() if r.get("via") == "state"]
        for a in drop:
            cache["results"].pop(a, None)
        cache["route"] = "getters"
        print(f"  STATE ROUTE REFUTED: the state figures disagree with the contracts' getters on {len(bad)} checked "
              f"lockup(s) ({'; '.join(f'{v}' for v in list(bad.values())[:3])}) — the {len(drop):,} state-route result(s) "
              f"are dropped and the read continues by the getters at the same block (the next run)")
        _lockup_cache_save(cache_f, cache)
    # D4-1b: the throughput this run measured, for the next ETA (a read of 200+ lockups only)
    took = _t.time() - t0
    if n_done >= 200 and took > 0 and not block_id:        # an archival read's pace is not the weekly read's
        _lockup_throughput_save({"calls_per_s": (NEAR_PACER.stats["calls"] - calls0) / took, "measured": _now_utc()[:10],
                                 "how": f"{n_done:,} lockups by the {route} route in {took / 3600:.1f} h"})
    tot = {"balance": 0, "locked": 0, "unvested": 0, "owners": 0}
    locked_staked, no_staked = 0, 0     # R10.B3b: Σ min(locked, staked) — formed only when EVERY lockup carries `staked`
    buggy = {"n": 0, "balance": 0, "locked": 0, "recomputed": 0}
    n_read = n_zero = n_fault = 0
    faults = []
    for acc in accounts:
        r = cache["results"].get(acc)
        if r is None:
            continue
        if r.get("fault"):
            n_fault += 1
            errs[r["fault"][:60]] = errs.get(r["fault"][:60], 0) + 1
            faults.append((acc, r))
            continue
        if r.get("zero"):
            n_zero += 1
            continue
        n_read += 1
        tot["balance"] += int(r["balance"])
        tot["locked"] += int(r["locked"])
        tot["unvested"] += min(int(r["unvested"]), int(r["locked"]))
        tot["owners"] += int(r["owners"])
        if r.get("staked") is None:
            no_staked += 1
        else:
            locked_staked += min(int(r["locked"]), int(r["staked"]))
        if r.get("buggy"):
            buggy["n"] += 1
            buggy["balance"] += int(r["balance"])
            # P2a D4 (found re-reading at the manual block): the STATE route never reads the RPC's get_locked_amount, so a
            # buggy lockup read that way has no RPC figure — counted apart, never summed as 0 (it crashed the totals)
            if r.get("rpc_locked") is None:
                buggy["rpc_unread"] = buggy.get("rpc_unread", 0) + 1
            else:
                buggy["locked"] += int(r["rpc_locked"])
            buggy["recomputed"] += int(r["locked"])
    n_err = sum(1 for a in accounts if a not in cache["results"]) + n_fault
    cache["complete"] = n_err - n_fault == 0
    _lockup_cache_save(cache_f, cache)
    n = lambda x: f"{x / yocto:>18,.0f} NEAR"  # noqa: E731
    # D4-1d: A LOCKUP LEFT OUT IS NAMED, WITH ITS BALANCE — the bound on what its omission can move (Jake 2026-10-27)
    for acc, r in faults:
        amt = r.get("account_amount")
        print(f"  LEFT OUT: {acc} — its own getter fails inside the contract ({r['fault'][:90]}); balance "
              + (f"{int(amt) / yocto:,.2f} NEAR (view_account at the pinned block): LOCKED can be off by at most that"
                 if amt is not None else "not read") )
    print(f"\n  read {n_read:,}; zero balance {n_zero:,}; unreadable {n_err:,}" + (f" {errs}" if errs else "")
          + f"; this run {_t.time() - t0:,.0f}s, pacer {NEAR_PACER.stats}")
    print(f"  balance in lockups (incl. staked)            {n(tot['balance'])}")
    print(f"  LOCKED (NEAR's own: lockup or vesting)       {n(tot['locked'])}")
    print(f"    of which STILL UNVESTED                    {n(tot['unvested'])}")
    print(f"    of which VESTED, still lockup-locked       {n(tot['locked'] - tot['unvested'])}")
    print(f"  RELEASED, not withdrawn (owners' balance)    {n(tot['owners'])}")
    print("  LOCKED and STAKED by its lockup (earning)    "
          + (n(locked_staked) if not no_staked else f"NOT FORMED — {no_staked:,} lockup(s) read without their staked "
             f"deposit (an earlier pin's cache, or a contract without the getter)"))
    rpc_txt = (f"RPC locked {n(buggy['locked'])} (known to be off)" if not buggy.get("rpc_unread") else
               f"RPC locked {n(buggy['locked'])} over the {buggy['n'] - buggy['rpc_unread']:,} read by the getters "
               f"(known to be off; {buggy['rpc_unread']:,} read by the state route, where the RPC figure is not read)")
    print(f"  buggy-code lockups: {buggy['n']:,}, balance {n(buggy['balance'])}, {rpc_txt} "
          f"-> RECOMPUTED {n(buggy['recomputed'])} (lakehouse lockup.rs; the totals above use it)")
    # R13.4 (text only): the FINAL rule — was "(clarified 2026-10-12) everything not yet transferable ... out"
    import config as _cfg13                               # noqa: PLC0415
    print("  " + _cfg13.NEAR_LOCKUP_RULE_TEXT + " PASTE BACK the totals.")
    return {"height": height, "accounts": len(accounts), "read": n_read, "zero": n_zero, "unreadable": n_err,
            "errors": dict(errs), "pinned_at": cache["pinned_at"], "block_ts": block_ts,
            "buggy_rpc_locked": None if buggy.get("rpc_unread") else buggy["locked"] / yocto,
            "buggy_recomputed": buggy["recomputed"] / yocto,
            "balance": tot["balance"] / yocto, "locked": tot["locked"] / yocto, "unvested": tot["unvested"] / yocto,
            "locked_staked": None if no_staked else locked_staked / yocto,
            "owners": tot["owners"] / yocto, "buggy": buggy["n"], "route": cache.get("route"),
            "faults": [(a, (int(r["account_amount"]) / yocto if r.get("account_amount") is not None else None))
                       for a, r in faults]}


def near_lockups_at_block(block_id: int | None = None, workers: int = 4, limit: int | None = None):
    """P2a D4 (Jake 2026-10-27): THE OVERLAP OF NEAR'S LOCKUP HANDOVER. near_lockup_locked_tokens and
    near_lockup_unvested_tokens hand over from Jake's hand-entered read (manual_overrides.csv, 2026-10-11, block
    219,544,718) to near_lockups_weekly (near_rpc:lockups, from 2026-10-26). The two legs never share a day, so the
    workbook's overlap check reads UNCHECKED. This re-reads EVERY lockup BY THE WEEKLY ROUTE AT THE MANUAL READ'S BLOCK
    on the archival RPC (fetch.archive.near_archival_endpoints) and prints both legs at that one block, with the gap
    against the handover's declared tolerance. ONE common block: the stored check needs ≥ 3 common days, which a single
    hand-entered read can never give, so this is the evidence, printed, not a stored row. Resumable at the block
    (LogCache root near-lockups-at-<block>.json). THE LIST IS THE LOCKUPS ALIVE AT THE BLOCK: NearBlocks' created /
    deleted heights for every *.lockup.near (near_lockup_accounts writes them) — one deleted since is included, one
    created since is not; one with no height is counted, never placed by guess. Aggregates only; no account named."""
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    from fetch.archive import near_archival_endpoints     # noqa: PLC0415
    from fetch.logcache import LogCache                    # noqa: PLC0415
    decl = config.declared_handover("Near", "near_lockup_locked_tokens") or {}
    block = int(block_id or decl.get("manual_block") or 219_544_718)
    head(f"NEAR — the lockup handover's overlap: the weekly route re-read at the manual read's block {block:,}")
    manual = {}
    try:
        df = pd.read_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "manual_overrides.csv"),
                         dtype=str, comment="#").fillna("")
        for m in ("near_lockup_locked_tokens", "near_lockup_unvested_tokens"):
            hit = df[(df["project"].str.strip() == "Near") & (df["metric"].str.strip() == m)]
            if not hit.empty:
                manual[m] = (hit["date"].iloc[-1], float(hit["value"].iloc[-1]))
    except (OSError, ValueError, KeyError) as e:
        print(f"  manual_overrides.csv unreadable — {e}")
    # THE LOCKUPS ALIVE AT THE BLOCK, from NearBlocks' own created / deleted heights: created at or before it and not
    # deleted by then. A lockup deleted at an unknown height cannot be placed and is counted, never guessed.
    import json as _json                                   # noqa: PLC0415
    hf = LogCache().root / "near-lockups-heights.json"
    try:
        heights = _json.loads(hf.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        heights = {}
    if not heights:
        _accs, how = near_lockup_accounts(refresh=True)
        print(f"  {how}")
        try:
            heights = _json.loads(hf.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            heights = {}
    if not heights:
        print("  no lockup list with created / deleted heights — nothing read")
        return 1
    alive = [a for a, (c, d) in heights.items() if c and c <= block and (d == 0 or d > block)]
    unplaced = [a for a, (c, d) in heights.items() if not c or d == -1]
    print(f"  lockups alive at block {block:,}: {len(alive):,} (created at or before it, not deleted by then; "
          f"{sum(1 for _a, (c, d) in heights.items() if d > block):,} of them deleted since)"
          + (f"; {len(unplaced):,} with no created / deleted height — NOT PLACED, left out and named by count"
             if unplaced else ""))
    global _NEAR_URLS_OVERRIDE
    prev = _NEAR_URLS_OVERRIDE
    _NEAR_URLS_OVERRIDE = tuple(near_archival_endpoints())
    print(f"  endpoints: {', '.join(urlparse(u).netloc for u in _NEAR_URLS_OVERRIDE)} (archival; host only)")
    try:
        got = near_lockups(limit=limit, workers=workers, block_id=block, accounts=alive,
                           cache_path=LogCache().root / f"near-lockups-at-{block}.json")
    finally:
        _NEAR_URLS_OVERRIDE = prev
    if not got:
        print("  no list or no block — nothing compared")
        return 1
    if limit:
        print(f"  limit {limit}: a partial list — nothing compared")
        return 0
    if read_failures_near(got):
        print(f"  {read_failures_near(got):,} lockup(s) not yet read at block {block:,} — NO COMPARISON (never a partial "
              f"total). Re-run the same command: it resumes at the block")
        return 1
    tol = float(((decl.get("overlap") or {}).get("tolerance_pct")) or 2.0)
    print(f"\n  OVERLAP AT BLOCK {block:,} (one common block; the handover's tolerance ±{tol:g}%):")
    for m, k in (("near_lockup_locked_tokens", "locked"), ("near_lockup_unvested_tokens", "unvested")):
        if m not in manual:
            print(f"    {m}: no manual row on file — nothing to compare")
            continue
        d, mv = manual[m]
        rv = float(got[k])
        gap = (rv / mv - 1.0) * 100.0 if mv else float("nan")
        print(f"    {m}: manual ({d}) {mv:,.0f} NEAR vs the weekly route {rv:,.2f} NEAR at the same block — "
              f"{rv - mv:+,.2f} NEAR, {gap:+.3f}% ({'WITHIN' if abs(gap) <= tol else 'OUTSIDE'} ±{tol:g}%)")
    print(f"  lockups alive at the block: {got['accounts']:,} (Jake's 2026-10-11 read listed 1,960 live then); read "
          f"{got['read']:,}, zero {got['zero']:,}, own getter failing {len(got.get('faults') or ())}"
          + (f"; {len(unplaced):,} not placed (no height)" if unplaced else ""))
    print("  PASTE BACK the OVERLAP lines.")
    return 0


def read_failures_near(got: dict) -> int:
    """Lockups that could not be READ at the pin (a getter failing inside the contract is not one) — as
    near_lockups_weekly.read_failures."""
    errs = got.get("errors") or {}
    if not errs:
        return int(got.get("unreadable") or 0)
    return sum(n for why, n in errs.items() if _NEAR_CONTRACT_FAULT not in why)


NEAR_LOCKUP_PIN_MAX_H = 48
# R45e lane F: a pin the live nodes no longer serve continues on the archival nodes, at the same block, up to the weekly
# cadence (near_lockups_weekly.EVERY_DAYS); after that a new pin starts (_lockup_pin_mode)
NEAR_LOCKUP_PIN_ARCHIVAL_MAX_H = 7 * 24
NEAR_LOCKUP_PIN_TRIES = 4      # P2f-3: tries (each up to NEAR_RPC_ATTEMPTS calls) to fetch / confirm the pinned block
NEAR_LOCKUP_SWEEPS = 3        # P2f-3: the read, then up to two more sweeps over the lockups still unread (same block)
# D4-1c: "state" = view_account + view_state, the getters' figures computed from the contract's own state exactly as
# getters.rs computes them (2 calls a lockup); "getters" = the contracts' view methods (~7.8 calls a lockup measured on
# Jake's run of 2026-10-26: 15,183 calls for 1,955 lockups). One lockup in NEAR_LOCKUP_CHECK_EVERY is ALSO read by its
# getters and must agree to the yoctoNEAR, or the route is dropped for the pin (near_lockups). A code hash outside
# NEAR_LOCKUP_STATE_CODES is read by its getters.
NEAR_LOCKUP_ROUTE = "state"
NEAR_LOCKUP_CALLS_PER_LOCKUP = {"getters": 7.8, "state": 2.4}
NEAR_LOCKUP_CHECK_EVERY = 20
# VALIDATED 2026-10-27 at block 221,804,206 (scratch probe: view_account of all 1,956 lockups, then 160 sampled read
# both ways): the codes on 1,954 of the 1,956 — 3kVY… 1,725 (the buggy code: 60 sampled; balance 60/60 and unvested
# 28/28 equal to the getters; locked and owners are the lakehouse recomputation on both routes), 4Pfw… 125 (58 sampled),
# 3skH… 101 (39), Cw7b… 3 (2) — balance, locked, owners 99/99 and unvested 30/30 equal to the yoctoNEAR. Not listed,
# so read by the getters: DiC9… (1 lockup, buggy, not sampled) and ETTv… (1: not a lockup contract — every getter
# MethodNotFound, a 25-byte state).
NEAR_LOCKUP_STATE_CODES: tuple = ("3kVY9qcVRoW3B5498SMX6R3rtSLiCdmBzKs7zcnzDJ7Q",
                                  "4Pfw2RU6e35dUsHQQoFYfwX8KFFvSRNwMSNLXuSFHXrC",
                                  "3skHaUtj85RPdUZwx6M4Jp4PfC9qJHqnsyuWLtuq2xBT",
                                  "Cw7bnyp4B6ypwvgZuMmJtY6rHsxP2D4PC8deqeJ3HP7D")
# Jake's run of 2026-10-26: 15,183 calls in 4h35m (2,733 throttled, 28,620 s cooled) — 0.92 calls/s end to end
NEAR_LOCKUP_THROUGHPUT_DEFAULT = {"calls_per_s": 15_183 / (4 * 3600 + 35 * 60), "measured": "2026-10-26",
                                  "how": "Jake's run: 1,955 lockups by the getters in 4h35m, 2,733 calls throttled"}


def _lockup_throughput() -> dict:
    import json as _json                                   # noqa: PLC0415
    try:
        got = _json.loads((_lockup_cache_path().parent / "near-lockups-throughput.json").read_text())
        if float(got.get("calls_per_s", 0)) > 0:
            return got
    except (OSError, ValueError):
        pass
    return dict(NEAR_LOCKUP_THROUGHPUT_DEFAULT)


def _lockup_throughput_save(tp: dict) -> None:
    import json as _json                                   # noqa: PLC0415
    from fetch.logcache import atomic_write_text           # noqa: PLC0415
    f = _lockup_cache_path().parent / "near-lockups-throughput.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(f, _json.dumps(tp))


def lockup_resumable(cache_path=None) -> dict | None:
    """D4-1a: an UNFINISHED read whose pin is still valid (any run resumes it rather than pinning anew): its cache, else
    None."""
    from pathlib import Path as _P                         # noqa: PLC0415
    c = _lockup_cache_load(_P(cache_path) if cache_path else _lockup_cache_path())
    if not c or c.get("complete"):
        return None
    return c if _lockup_pin_live(c) else None


def _validate_this(acc: str) -> bool:
    import hashlib                                         # noqa: PLC0415
    return int(hashlib.sha1(acc.encode()).hexdigest()[:8], 16) % NEAR_LOCKUP_CHECK_EVERY == 0


def _near_view_account(acc: str, height: int) -> tuple[dict | None, str]:
    why = ""
    for url, va in _near_post({"request_type": "view_account", "account_id": acc, "block_id": height}):
        if "_transient" in va:
            why = f"view_account {va['_transient']}"
            continue
        res = va.get("result") or {}
        if res.get("code_hash"):
            return res, ""
        err = va.get("error") or {}
        why = f"{urlparse(url).netloc}: view_account {(err.get('cause') or {}).get('name') or err.get('name') or 'no result'}"
    return None, why


def _read_lockup_state(acc: str, height: int, block_ts: int) -> tuple[dict | None, str]:
    """The state route: (figures, "") / (None, why) when unread / (None, "GETTERS") when the getters must read it (a
    code hash outside the known lockup codes, or a state whose tail does not parse)."""
    va, why = _near_view_account(acc, height)
    if va is None:
        return None, why
    code = va["code_hash"]
    buggy = code in NEAR_LOCKUP_BUGGY_CODE
    if code not in NEAR_LOCKUP_STATE_CODES:
        return None, "GETTERS"
    raw, why = _near_view_state(acc, height)
    if raw is None:
        return None, f"state: {why}"
    try:
        st_ = near_lockup_state(raw)
    except ValueError:
        return None, "GETTERS"
    out = near_lockup_from_state(st_, int(va["amount"]), block_ts, buggy)
    if out is None:
        return None, "GETTERS"
    out["via"] = "state"
    return out, ""


def _read_one(acc: str, height: int, block_ts: int, route: str = "getters", check: bool = False):
    """One lockup by the route in force; a checked one is read by both routes and must agree (D4-1c)."""
    if route != "state":
        res, why = _read_lockup(acc, height, block_ts)
        return (dict(res, via="getters") if res is not None else None), why
    res, why = _read_lockup_state(acc, height, block_ts)
    if res is None and why == "GETTERS":
        g, gwhy = _read_lockup(acc, height, block_ts)
        return (dict(g, via="getters") if g is not None else None), gwhy
    if res is None or not check:
        return res, why
    g, gwhy = _read_lockup(acc, height, block_ts)
    if g is None:
        return None, gwhy                                  # checked lockups are never taken unchecked: read again
    keys = ("balance", "owners") + (() if res.get("buggy") else ("locked", "unvested"))
    if res.get("zero") or g.get("zero"):
        diff = "" if bool(res.get("zero")) == bool(g.get("zero")) else "zero balance on one route only"
    elif g.get("fault"):
        diff = ""                                          # the getter faults; the state route has a figure — said below
    else:
        diff = "; ".join(f"{k} state {res.get(k)} vs getter {g.get(k)}" for k in keys
                         if str(res.get(k)) != str(g.get(k)))
    if diff:
        return dict(g, via="getters", mismatch=f"{acc}: {diff}"), ""
    return dict(res, checked=True), ""
# the contract's own getter failing inside the contract — the same answer every time: a lockup left out, not unread
_NEAR_CONTRACT_FAULT = "wasm execution failed"


def lockup_pin_utc(when):
    """A pin time (str or Timestamp, with or without a zone) as a naive UTC Timestamp."""
    import pandas as _pd                                   # noqa: PLC0415
    t = _pd.Timestamp(when)
    return t.tz_convert("UTC").tz_localize(None) if t.tzinfo is not None else t


def _lockup_cache_path():
    from fetch.logcache import LogCache                    # noqa: PLC0415
    return LogCache().root / "near-lockups-read.json"


def _lockup_cache_load(f) -> dict | None:
    import json as _json                                   # noqa: PLC0415
    try:
        c = _json.loads(f.read_text())
    except (OSError, ValueError):
        return None
    return c if isinstance(c, dict) and c.get("height") and isinstance(c.get("results"), dict) else None


def _lockup_cache_save(f, cache: dict) -> None:
    import json as _json                                   # noqa: PLC0415
    from fetch.logcache import atomic_write_text           # noqa: PLC0415
    f.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(f, _json.dumps(cache))


def _lockup_pin_live(cache: dict, now=None) -> bool:
    """A cached pin resumes while some RPC still serves its block: the live nodes while it is at most
    NEAR_LOCKUP_PIN_MAX_H old, else the archival nodes while it is at most NEAR_LOCKUP_PIN_ARCHIVAL_MAX_H old
    (_lockup_pin_mode)."""
    return _lockup_pin_mode(cache, now) is not None


def _pin_served(height: int, urls: tuple) -> bool | None:
    """True: an endpoint served the block's header. False: an endpoint ANSWERED without it (no such block), or none
    answered at all. None: every attempt was throttled (429 / 5xx / reset), which says nothing about the block."""
    throttled = False
    for _try in range(NEAR_LOCKUP_PIN_TRIES):
        answered = False
        for _u, j in _near_post({"block_id": int(height)}, method="block", urls=urls):
            if (j.get("result") or {}).get("header"):
                return True
            answered = answered or "_transient" not in j
            throttled = throttled or "_transient" in j
        if answered:
            return False
    return None if throttled else False


def _lockup_pin_mode(cache: dict, now=None) -> str | None:
    """"live", "archival" or None (a new pin starts).

    R45e lane F (Jake 2026-12-10: near_rpc:lockups stop at 2026-11-19, "the weekly lockups step that never finishes").
    The read needs about 2,400 calls. On Jake's laptop it read about 362 lockups an hour (R38b), so the 1,963 lockups
    take about 5 h, and the daily fallback gives it 60 minutes a day. A pin lasted only NEAR_LOCKUP_PIN_MAX_H (48 h),
    because the live nodes keep only about 5 epochs: rpc.mainnet.fastnear.com no longer served a block 2.8 days old on
    2026-12-10. So each new pin threw away what the slices before it had read, and the fallback could never finish. The
    archival nodes serve the same block (archival-rpc.mainnet.fastnear.com served blocks 11 days old, keyless, on
    2026-12-10). A pin older than the live nodes keep now continues AT THE SAME BLOCK on the archival endpoints
    (fetch.archive.near_archival_endpoints, the route near_lockups_at_block already reads), for up to
    NEAR_LOCKUP_PIN_ARCHIVAL_MAX_H. The block, the questions and the figures are unchanged; only the endpoint is."""
    import pandas as _pd                                   # noqa: PLC0415
    from fetch.archive import near_archival_endpoints     # noqa: PLC0415
    try:
        age_h = ((lockup_pin_utc(now) if now is not None else _pd.Timestamp.now(tz="UTC").tz_localize(None))
                 - lockup_pin_utc(cache["pinned_at"])).total_seconds() / 3600
    except (ValueError, TypeError, KeyError):
        return None
    if age_h > NEAR_LOCKUP_PIN_ARCHIVAL_MAX_H:
        return None
    # P2f-3: only an ANSWER that has no such block ends the pin. A 429 / 5xx / reset on every attempt says nothing about
    # the block, and treating it as "not served" threw away every lockup already read (a new pin starts from nothing);
    # after NEAR_LOCKUP_PIN_TRIES throttled tries the pin is kept — if it really is gone, each read then fails loudly.
    if age_h <= NEAR_LOCKUP_PIN_MAX_H:
        live = _pin_served(int(cache["height"]), tuple(NEAR_RPC_LIVE))
        if live is not False:
            return "live"
    arch = _pin_served(int(cache["height"]), tuple(near_archival_endpoints()))
    return None if arch is False else "archival"


def _archival_urls() -> list:
    from fetch.archive import near_archival_endpoints     # noqa: PLC0415
    return near_archival_endpoints()


def _archival_read(call):
    """`call()` with every NEAR RPC call sent to the archival endpoints (as near_lockups_at_block does), then restored."""
    global _NEAR_URLS_OVERRIDE
    from fetch.archive import near_archival_endpoints     # noqa: PLC0415
    prev = _NEAR_URLS_OVERRIDE
    _NEAR_URLS_OVERRIDE = tuple(near_archival_endpoints())
    try:
        return call()
    finally:
        _NEAR_URLS_OVERRIDE = prev


def _fault(acc: str, height: int, why: str) -> dict:
    """A lockup whose own getter fails inside the contract, with its account balance (D4-1d: the bound on leaving it
    out)."""
    va, _w = _near_view_account(acc, height)
    return {"fault": why, "account_amount": (str(va.get("amount")) if va else None)}


def _read_lockup(acc: str, height: int, block_ts: int) -> tuple[dict | None, str]:
    """One lockup at the pinned block: ({balance, locked, unvested, owners[, buggy, rpc_locked]} in yocto, or
    {"zero": True}, or {"fault": why} — its own getter failing inside the contract), or (None, why) when it could not be
    READ this time (a rerun tries it again)."""
    bal, why = _near_view(acc, "get_balance", block_id=height)
    if bal is None:
        return (_fault(acc, height, why), "") if _NEAR_CONTRACT_FAULT in why else (None, why)
    if int(bal) == 0:
        return {"zero": True}, ""
    locked, why = _near_view(acc, "get_locked_amount", block_id=height)
    if locked is None:
        return (_fault(acc, height, why), "") if _NEAR_CONTRACT_FAULT in why else (None, why)
    owners, why_o = _near_view(acc, "get_owners_balance", block_id=height)
    vest, why_v = _near_view(acc, "get_vesting_information", block_id=height)
    if (owners is None and why_o) or (vest is None and why_v and "MethodNotFound" not in why_v):
        w = why_o or why_v
        return (_fault(acc, height, w), "") if _NEAR_CONTRACT_FAULT in w else (None, w)
    unv = 0
    if isinstance(vest, dict) and "VestingSchedule" in vest:
        u, why_u = _near_view(acc, "get_unvested_amount", {"vesting_schedule": vest["VestingSchedule"]},
                              block_id=height)
        if u is None and why_u:
            return (_fault(acc, height, why_u), "") if _NEAR_CONTRACT_FAULT in why_u else (None, why_u)
        unv = int(u or 0)
    elif isinstance(vest, dict) and "Terminating" in vest:
        unv = int((vest["Terminating"] or {}).get("unvested_amount") or 0)
    bal, locked, owners = int(bal), int(locked), int(owners or 0)
    # an unread code hash is an unread lockup — never taken for a non-buggy one (2026-10-12)
    code, why = _near_code_hash(acc, height)
    if code is None:
        return None, why
    out = {"balance": str(bal), "locked": str(locked), "unvested": str(unv), "owners": str(owners)}
    # R10.B3b: what the lockup has staked (getters.rs get_known_deposited_balance). A read that fails is an unread
    # lockup; a contract without the getter leaves the key out (the staked total is then not formed — never a 0)
    dep, why_d = _near_view(acc, "get_known_deposited_balance", block_id=height)
    if dep is not None:
        out["staked"] = str(int(dep))
    elif why_d and "MethodNotFound" not in why_d:
        return (_fault(acc, height, why_d), "") if _NEAR_CONTRACT_FAULT in why_d else (None, why_d)
    if code in NEAR_LOCKUP_BUGGY_CODE:
        # THE LAKEHOUSE'S FIGURE, NOT THE RPC'S (Jake 2026-10-12, decision 8): recomputed from the lockup's own
        # schedule; a state that cannot be read is an unread lockup (never the known-wrong RPC figure)
        raw, why = _near_view_state(acc, height)
        try:
            st_ = near_lockup_state(raw) if raw is not None else None
        except ValueError as e:
            st_, why = None, f"state: {e}"
        if st_ is None:
            return None, f"buggy lockup state: {why}"
        rec = near_locked_recomputed(st_, block_ts, True)
        out.update({"buggy": True, "rpc_locked": str(locked), "locked": str(rec), "owners": str(max(bal - rec, 0)),
                    "unvested": str(near_unvested(st_, block_ts))})
    return out, ""


# ===== JAKE'S RUN ON 20d0eb4 (2026-10-10): BRIBE DEPOSITS, MORPHO LISTED vs ALL, FOUNDATION Q0, NEAR BACKFILL =====
AERO_BRIBE_DEPOSITOR = "0x80f7153d9bc853a9bf8bc21f2517c0acee2fdf75"   # Jake's aerodrome_epoch_rewards run on 20d0eb4


def _safe_nonce_blocks(safe: str, b0: int, b1: int, chain: str = "base") -> tuple[list[int], str]:
    """([block], why): every block in (b0, b1] where a Gnosis Safe's nonce() rose — each holds an executed Safe
    transaction. Bisection on archive eth_call (calls ~ transactions x log2(range)). A Safe's account nonce stays 1;
    its own nonce counts what it executed."""
    cache: dict = {}

    def read(b):
        r, _ = eth_call(safe, _selx("nonce()"), block=hex(b), chain=chain)
        if not r or r == "0x":
            raise ValueError(f"nonce() unreadable at block {b}")
        return int(r, 16)

    import progress                                       # noqa: PLC0415

    def nonce(b):
        if b not in cache:
            cache[b] = _retry(lambda: read(b))             # a rate-limited read is retried, never taken as a value
            progress.tick("Safe nonce bisection, archive reads", len(cache), None)
        return cache[b]
    out: list = []

    def find(lo, hi):
        if nonce(lo) == nonce(hi):
            return
        if hi - lo == 1:
            out.append(hi)
            return
        mid = (lo + hi) // 2
        find(lo, mid)
        find(mid, hi)
    try:
        find(b0, b1)
    except Exception as e:  # noqa: BLE001
        return sorted(out), f"stopped: {type(e).__name__}: {str(e)[:160]}"
    return sorted(out), f"{nonce(b1) - nonce(b0)} Safe transaction(s), {len(cache)} archive read(s)"


# A BUDGET FOR A CALLER INSIDE THE RUN, AND SLEEPS THE HEARTBEAT CAN SEE (Round G 1.4). ve_managed timed out at 120 s
# with "waiting on: nothing registered": the Foundation buyback window's Safe-nonce bisection was asleep in _retry /
# _rpc_retry (a bare time.sleep between rounds of refused archive reads), invisible to the heartbeat and deaf to the
# tier's budget. Now each nap is registered (fetch.base.sleep — it also stops an abandoned tier), names what it retries
# and why, and a caller that sets call_budget(seconds) gets TimeoutError instead of a nap past its deadline.
import threading as _threading

_CALL_BUDGET = _threading.local()


@contextlib.contextmanager
def call_budget(seconds: float | None):
    """Within the block, a retry nap that would end past `seconds` from now raises TimeoutError (this thread only)."""
    import time as _t                                      # noqa: PLC0415
    prev = getattr(_CALL_BUDGET, "deadline", None)
    _CALL_BUDGET.deadline = None if seconds is None else _t.monotonic() + float(seconds)
    try:
        yield
    finally:
        _CALL_BUDGET.deadline = prev


def _nap(seconds: float, what: str) -> None:
    import time as _t                                      # noqa: PLC0415
    deadline = getattr(_CALL_BUDGET, "deadline", None)
    if deadline is not None and _t.monotonic() + seconds >= deadline:
        raise TimeoutError(f"time budget spent — not retrying {what}")
    try:
        from fetch.base import sleep as _registered          # noqa: PLC0415
    except ImportError:                                    # standalone use of this script
        _t.sleep(seconds)
        return
    _registered(seconds, f"sleeping {seconds:.0f}s before retrying {what}")


def _rpc_retry(chain: str, method: str, params: list, tries: int = 5):
    """`result` of a JSON-RPC call from the first endpoint that answers, retried with backoff over every endpoint
    (public Base endpoints rate-limit: 'request limit reached', archive 403s). Raises when none ever answers."""
    why = ""
    arch = chain in ARCHIVE_REFUSED_HOSTS and is_archive_request(method, params)
    for k in range(tries):
        for url in (_rpcs_archive(chain) if arch else _rpcs_for(chain)):
            try:
                j = rpc(url, method, params)
                if j.get("result") is not None:
                    return j["result"]
                why = f"{_rpc_host(url)}: {str(j.get('error'))[:80]}"
            except Exception as e:  # noqa: BLE001 — next endpoint
                if type(e).__name__ == "TierAbandoned":
                    raise
                why = f"{_rpc_host(url)}: {type(e).__name__}"
        if k < tries - 1:
            _nap(2 ** k, f"{chain} {method} ({why})")
    raise ValueError(f"{method} unanswered after {tries} round(s) ({why})")


def _retry(fn, tries: int = 5):
    for k in range(tries):
        try:
            return fn()
        except ValueError as e:
            if k == tries - 1:
                raise
            _nap(2 ** k, f"a read that failed: {str(e)[:120]}")


def _block_receipts(chain: str, block: int) -> list:
    return _rpc_retry(chain, "eth_getBlockReceipts", [hex(block)])


def aerodrome_bribe_scan(depositor: str = AERO_BRIBE_DEPOSITOR, days: int = 90):
    """THE DEPOSITOR'S BRIBES, AND 'UNPRICED AT DEPOSIT' vs THE CAP (Jake's run on ab3c7fe 2026-10-11: the scan of every
    epoch's every bribe token through balance bisection was far too slow; the per-epoch totals showed the cap bit only
    on 09-03 ($6.95M) and 09-24 ($434K), every other Q0 epoch <= $391). Now:
      (a) ONLY THIS DEPOSITOR'S DEPOSITS. It is a Gnosis Safe, so its own nonce() rises once per executed transaction:
          bisection on that finds every block it acted in (9 transactions over Q0 at the 2026-10-11 read, ~200 archive
          calls); each block's receipts give its NotifyReward(from=depositor, reward token, epoch) logs.
      (b) EACH TOKEN'S FIRST DEPOSIT ONLY is priced at DefiLlama's historical price at that moment: no price = the flag
          UNPRICED AT DEPOSIT (a flag on the epoch line, not a second exclusion rule).
    The cap's answer is read (aerodrome_voter_epochs, archive) only for the epochs holding a flagged token. One line per
    epoch, then the flagged tokens the cap missed. Reads only."""
    import time as _t                                      # noqa: PLC0415
    from eth_utils import keccak                           # noqa: PLC0415
    head(f"AERODROME — bribes posted by {depositor[:10]}… over {days} days: 'unpriced at deposit' vs the cap")
    t0 = _t.time()
    notify = "0x" + keccak(text="NotifyReward(address,address,uint256,uint256)").hex().removeprefix("0x")
    b0, b1 = rpc_block_at("base", int(_t.time()) - days * 86400), None
    for url in _rpcs_for("base"):
        try:
            b1 = int(rpc(url, "eth_blockNumber")["result"], 16)
            break
        except Exception:  # noqa: BLE001
            continue
    if not (b0 and b1):
        print("  Base block range unreadable — nothing scanned")
        return
    blocks, why = _safe_nonce_blocks(depositor, b0, b1)
    print(f"  blocks {b0:,}..{b1:,}: {why}; {len(blocks)} block(s) to read")
    import progress                                       # noqa: PLC0415
    deps = []                                              # (epoch, ts, token, reward contract, raw, tx)
    for k_, blk in enumerate(blocks, 1):
        progress.tick("depositor blocks read", k_, len(blocks))
        try:
            rcpts = _block_receipts("base", blk)
        except Exception as e:  # noqa: BLE001
            print(f"    block {blk:,}: receipts unreadable — {e}")
            continue
        ts = None
        for rc in rcpts:
            for lg in rc.get("logs") or ():
                tp = lg.get("topics") or []
                if len(tp) == 4 and tp[0].lower() == notify and tp[1][-40:].lower() == depositor.lower()[2:]:
                    if ts is None:
                        ts = int(_rpc_retry("base", "eth_getBlockByNumber", [hex(blk), False])["timestamp"], 16)
                    deps.append((int(tp[3], 16), ts, "0x" + tp[2][-40:], lg["address"].lower(), int(lg["data"], 16),
                                 rc.get("transactionHash")))
    if not deps:
        print("  no NotifyReward by this depositor in the window")
        return
    # (b) each token's FIRST deposit, priced at that moment
    first: dict = {}
    for ep, ts, tok, _rc, _raw, _tx in sorted(deps, key=lambda d: d[1]):
        first.setdefault(tok, ts)
    info = _llama_prices([f"base:{t}" for t in first], "current/")
    at_dep = {}
    for tok, ts in first.items():
        pr = _llama_prices([f"base:{tok}"], f"historical/{ts}/").get(tok)
        at_dep[tok] = float(pr["price"]) if pr and pr.get("price") else None
    sym = {t: str((info.get(t) or {}).get("symbol") or t[:10])[:12] for t in first}
    dec = {t: int((info.get(t) or {}).get("decimals") or 18) for t in first}
    flagged = {t for t, p in at_dep.items() if p is None}
    eps = sorted({d[0] for d in deps})
    cap_eps = sorted({d[0] for d in deps if d[2] in flagged})
    cap = aerodrome_voter_epochs(cap_eps, archive=True, say=lambda *_: None) if cap_eps else {}
    if cap.get("error"):
        print(f"  the cap's epochs unreadable — {cap['error']}")
        cap = {}
    print(f"\n  ONE LINE PER EPOCH ({len(deps)} deposit(s), {len(first)} token(s); the cap read for "
          f"{len(cap_eps)} epoch(s) holding a flagged token):")
    missed = []
    for ep in eps:
        day = _t.strftime("%Y-%m-%d", _t.gmtime(ep))
        mine = [d for d in deps if d[0] == ep]
        r = cap.get(ep) or {}
        excess = {str(x["token"]).lower(): x.get("excess") or 0.0 for x in r.get("tokens") or ()}
        px = {str(x["token"]).lower(): x.get("price") for x in r.get("tokens") or ()}
        depth = {str(x["token"]).lower(): x.get("depth") for x in r.get("tokens") or ()}
        parts = []
        for tok in sorted({d[2] for d in mine}):
            amt = sum(d[4] for d in mine if d[2] == tok) / 10 ** dec[tok]
            flag = tok in flagged
            if flag and ep in cap_eps and r and not excess.get(tok):
                missed.append((day, tok, amt, amt * px[tok] if px.get(tok) else None, depth.get(tok)))
            parts.append(f"{sym[tok]} {amt:,.0f}" + (" UNPRICED AT DEPOSIT" if flag else f" @${at_dep[tok]:,.4g}")
                         + (f" cap ${excess[tok]:,.0f}" if excess.get(tok) else " cap -" if flag and r else ""))
        print(f"    {day}  {len(mine)} deposit(s): " + "; ".join(parts))
    print(f"\n  FLAGGED (unpriced at first deposit) AND MISSED BY THE CAP: {len(missed)}")
    for day, tok, amt, usd, dep in missed:
        print(f"    epoch {day}  {sym[tok]} {tok}  {amt:,.0f} tokens  "
              + (f"${usd:,.0f} at the epoch's quoted (end) price" if usd is not None else "no quoted price")
              + (f"  pool depth ${dep:,.0f}" if dep is not None else "  depth not read"))
    # MATERIALITY (Jake's run on 97b29ae): the missed deposits' $ over Q0 against Q0 voter revenue (holders_revenue_usd:
    # fees + bribes paid to veAERO voters, from the local store, the same days)
    miss_usd = sum(m[3] or 0.0 for m in missed)
    rev = None
    try:
        import os                                          # noqa: PLC0415
        import pandas as pd                                # noqa: PLC0415
        import store as store_mod                          # noqa: PLC0415
        if os.path.exists(store_mod.DB_PATH):
            lg = store_mod.Store(store_mod.DB_PATH).load_long()
            hr = lg[(lg.project == "Aerodrome") & (lg.metric == "holders_revenue_usd")].copy()
            hr["date"] = pd.to_datetime(hr["date"]).dt.normalize()
            hr = hr.drop_duplicates("date", keep="last")
            end = pd.Timestamp.now().normalize()
            q = hr[(hr.date > end - pd.Timedelta(days=days)) & (hr.date <= end)]
            if len(q):
                rev = (float(q["value"].sum()), len(q))
    except Exception as e:  # noqa: BLE001
        print(f"  (store not read: {type(e).__name__})")
    print(f"  MISSED BY THE CAP, Q0 total at the quoted price: ${miss_usd:,.0f}"
          + (f" = {miss_usd / rev[0]:.3%} of Q0 voter revenue ${rev[0]:,.0f} (holders_revenue_usd, {rev[1]} stored "
             f"day(s))" if rev and rev[0] else " — Q0 voter revenue not in a local store here"))
    print(f"  {_t.time() - t0:,.0f}s. PASTE BACK the epoch lines and the missed list.")


# THE FIELDS morpho_interest_listed_vs_all's QUERIES NAME, per GraphQL type — checked against the live schema by
# introspection before any query (Jake's run on ab3c7fe 2026-10-11). Read live 2026-10-11: Market has marketId (not
# uniqueKey); MarketFilters keeps uniqueKey_in, which takes marketIds.
MORPHO_PROBE_FIELDS = {
    "Market": {"marketId", "chain", "listed", "loanAsset", "collateralAsset", "state", "historicalState"},
    "MarketFilters": {"chainId_in", "uniqueKey_in"},
    "MarketState": {"supplyAssetsUsd", "borrowAssetsUsd", "borrowApy"},
    "MarketHistory": {"borrowAssetsUsd", "borrowApy"},
    "TimeseriesOptions": {"startTimestamp", "endTimestamp", "interval"},
}


def _morpho_schema_missing(url: str, need: dict) -> dict:
    """{type: (missing fields, fields it has)} for every type in `need` the live schema does not fully serve — one
    introspection query (fields for object types, inputFields for input types)."""
    q = "{ " + " ".join(f'{t}: __type(name:"{t}"){{ fields {{ name }} inputFields {{ name }} }}' for t in need) + " }"
    data = (requests.post(url, json={"query": q}, headers=_ua(), timeout=TIMEOUT).json().get("data") or {})
    out = {}
    for t, want in need.items():
        node = data.get(t) or {}
        have = {x["name"] for x in (node.get("fields") or []) + (node.get("inputFields") or [])}
        if want - have:
            out[t] = (want - have, have)
    return out


def morpho_interest_listed_vs_all():
    """MORPHO in_interest_day (Jake's run on 20d0eb4: +10.5% against +/-10%): can Morpho's API sum ALL markets? It can —
    `where` without `listed` — and the population splits three ways, measured here at the read: LISTED (our reference),
    UNLISTED SELF-LENT (supply == borrow within 0.5% on a market over $1M: one position lent to itself, the fabricated
    tail recorded on lending_api.listed_vs_unlisted_2026_09_23) and UNLISTED OTHER. Interest per day = borrowAssetsUsd x
    ((1 + borrowApy)^(1/365) - 1). Then the same for each of the last 7 days from historicalState where the API serves
    it, against DefiLlama's fees for those days from the local store. The tolerance is not touched (Jake decides)."""
    import os                                              # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    head("MORPHO — borrower interest per day: listed vs ALL markets (API at the read, and the last 7 days)")
    url = "https://blue-api.morpho.org/graphql"
    try:
        ids = [c["id"] for c in ((requests.post(url, json={"query": "{ chains { id } }"}, headers=_ua(),
                                                timeout=TIMEOUT).json().get("data") or {}).get("chains") or [])]
        # THE LIVE SCHEMA FIRST (Jake's run on ab3c7fe 2026-10-11: 'Cannot query field "uniqueKey" on type "Market"' —
        # the field is marketId; the filter is still uniqueKey_in). Every field the queries below name is checked by
        # introspection; a missing one is printed with what the type does have, and nothing is guessed around it.
        missing = _morpho_schema_missing(url, MORPHO_PROBE_FIELDS)
    except Exception as e:  # noqa: BLE001
        print(f"  UNREACHABLE — {e}")
        return
    if missing:
        print("  SCHEMA CHANGED — the probe's queries name fields the live API does not serve:")
        for typ, (want, have) in missing.items():
            print(f"    {typ}: missing {sorted(want)}; it has {sorted(have)}")
        print("  Nothing queried. Update MORPHO_PROBE_FIELDS and the queries together.")
        return
    q = ("query($c:[Int!],$skip:Int!,$first:Int!){ markets(first:$first, skip:$skip, where:{chainId_in:$c}){ "
         "pageInfo{countTotal} items{ marketId chain{id} listed loanAsset{symbol} collateralAsset{symbol} "
         "state{ supplyAssetsUsd borrowAssetsUsd borrowApy } } } }")
    items, total = [], None
    for skip in range(0, 60_000, 1_000):
        page = requests.post(url, json={"query": q, "variables": {"c": ids, "skip": skip, "first": 1000}},
                             headers=_ua(), timeout=TIMEOUT).json()
        if page.get("errors"):
            print(f"  GraphQL errors: {page['errors']}")
            return
        node = (page.get("data") or {}).get("markets") or {}
        got = node.get("items") or []
        total = (node.get("pageInfo") or {}).get("countTotal") or total
        items += got
        if not got or (total and len(items) >= total):
            break

    def f(i, k):
        v = (i.get("state") or {}).get(k)
        return float(v) if isinstance(v, (int, float)) else 0.0

    def day_int(i):
        return f(i, "borrowAssetsUsd") * ((1 + f(i, "borrowApy")) ** (1 / 365) - 1)

    def cls(i):
        if i.get("listed"):
            return "listed"
        s, b = f(i, "supplyAssetsUsd"), f(i, "borrowAssetsUsd")
        return "unlisted self-lent" if b > 1e6 and abs(s - b) <= 0.005 * s else "unlisted other"
    classes = ("listed", "unlisted other", "unlisted self-lent")
    agg = {c: [0, 0.0, 0.0, 0.0] for c in classes}                 # markets, supply, borrow, interest/day
    for i in items:
        a_ = agg[cls(i)]
        a_[0] += 1
        a_[1] += f(i, "supplyAssetsUsd")
        a_[2] += f(i, "borrowAssetsUsd")
        a_[3] += day_int(i)
    # THE LAST 7 COMPLETE DAYS PER CLASS, from historicalState: every market with >= $1M borrowed now, self-lent
    # included (Jake's run on 97b29ae: the table puts all three classes beside DefiLlama's same days). The filter takes
    # marketIds, and one marketId can sit on several chains: (marketId, chain) is the market.
    klass = {(i["marketId"], (i.get("chain") or {}).get("id")): cls(i) for i in items if f(i, "borrowAssetsUsd") >= 1e6}
    keys = sorted({k for k, _c in klass})
    today_ = pd.Timestamp.now(tz="UTC").normalize().tz_localize(None)
    days7 = [today_ - pd.Timedelta(days=k) for k in range(7, 0, -1)]
    now_ts = int(today_.tz_localize("UTC").timestamp())
    opts = {"startTimestamp": now_ts - 8 * 86400, "endTimestamp": now_ts, "interval": "DAY"}
    # COMPLEXITY IS CHARGED PER `first`, ~20,105 a market for two 8-day series (measured 2026-10-11 against the cap
    # of 1,000,000: first:1000 read 20,105,000 and was refused). uniqueKey_in matches a marketId on every chain it sits
    # on, so 20 marketIds a query with first:49 (985,145) leaves room for the copies; a batch with more is said.
    hq = ("query($k:[String!],$o:TimeseriesOptions){ markets(first:49, where:{uniqueKey_in:$k}){ pageInfo{countTotal} "
          "items{ marketId chain{id} listed historicalState{ borrowAssetsUsd(options:$o){x y} "
          "borrowApy(options:$o){x y} } } } }")
    per_day, short, hist_err = {}, 0, ""
    for i in range(0, len(keys), 20):
        j = requests.post(url, json={"query": hq, "variables": {"k": keys[i:i + 20], "o": opts}}, headers=_ua(),
                          timeout=TIMEOUT).json()
        if j.get("errors"):
            hist_err, per_day = str(j["errors"])[:400], {}
            break
        node = (j.get("data") or {}).get("markets") or {}
        short += max(0, int((node.get("pageInfo") or {}).get("countTotal") or 0) - len(node.get("items") or []))
        for m in node.get("items") or []:
            k = klass.get((m.get("marketId"), (m.get("chain") or {}).get("id")))
            if k is None:
                continue
            hs = m.get("historicalState") or {}
            apy = {p["x"]: float(p["y"] or 0) for p in hs.get("borrowApy") or []}
            for p in hs.get("borrowAssetsUsd") or []:
                d = pd.Timestamp(int(p["x"]), unit="s").normalize()
                v = float(p["y"] or 0) * ((1 + apy.get(p["x"], 0.0)) ** (1 / 365) - 1)
                per_day.setdefault(d, {}).setdefault(k, 0.0)
                per_day[d][k] += v
    week = {c: sum((per_day.get(d) or {}).get(c, 0.0) for d in days7) for c in classes}
    have_days = sum(1 for d in days7 if d in per_day)
    # DEFILLAMA'S MORPHO FEES FOR THE SAME 7 DAYS: the local store, else DefiLlama's free fees API
    llama, how = None, ""
    try:
        import store as store_mod                          # noqa: PLC0415
        if os.path.exists(store_mod.DB_PATH):
            lg = store_mod.Store(store_mod.DB_PATH).load_long()
            sr = lg[(lg.project == "Morpho") & (lg.metric == "fees_usd")].copy()
            sr["date"] = pd.to_datetime(sr["date"]).dt.normalize()
            sr = sr.drop_duplicates("date", keep="last").set_index("date")["value"]
            if all(d in sr.index for d in days7):
                llama, how = float(sum(sr[d] for d in days7)), "local store fees_usd"
    except Exception as e:  # noqa: BLE001
        print(f"  (store not read: {type(e).__name__})")
    if llama is None:
        try:
            import config                                  # noqa: PLC0415
            slug = config.PROJECT_BY_NAME["Morpho"]["defillama_fees_slug"]
            ch = requests.get(f"https://api.llama.fi/summary/fees/{slug}", params={"dataType": "dailyFees"},
                              headers=_ua(), timeout=TIMEOUT).json().get("totalDataChart") or []
            got = {pd.Timestamp(int(t), unit="s").normalize(): float(v) for t, v in ch}
            if all(d in got for d in days7):
                llama, how = float(sum(got[d] for d in days7)), f"api.llama.fi/summary/fees/{slug} (live)"
        except Exception as e:  # noqa: BLE001
            how = f"DefiLlama not read: {type(e).__name__}"
    print(f"  {len(items)} of {total} markets, {len(ids)} chains, at {pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M} UTC; "
          f"interest/day = borrow x ((1 + borrowApy)^(1/365) - 1)")
    print(f"  last 7 complete days: {days7[0]:%Y-%m-%d} .. {days7[-1]:%Y-%m-%d} "
          f"({have_days} of 7 in historicalState; markets with >= $1M borrowed now)"
          + (f"; historicalState NOT READ: {hist_err}" if hist_err else ""))
    print(f"\n    {'class':<20} {'markets':>7} {'supply $':>18} {'borrow $':>18} {'interest $/day now':>20} "
          f"{'interest $, 7 days':>20}")
    for c in classes:
        n, sup_, bor, d = agg[c]
        print(f"    {c:<20} {n:>7,} {sup_:>18,.0f} {bor:>18,.0f} {d:>20,.0f} {week[c]:>20,.0f}")
    print(f"    {'DefiLlama Morpho fees, the same 7 days':<89} "
          + (f"{llama:>20,.0f}  ({how})" if llama is not None else f"{'not read':>20}  ({how})"))
    if llama is not None and week["listed"]:
        print(f"    DefiLlama vs listed {llama / week['listed'] - 1:+.1%}; vs listed + unlisted other "
              f"{llama / (week['listed'] + week['unlisted other']) - 1:+.1%}")
    if short:
        print(f"  NOTE: {short} market cop(ies) on other chains were past first:49 and not read (the 7 days are short)")
    print("  WHAT DEFILLAMA COUNTS (DefiLlama/dimension-adapters@5e783196 fees/morpho/index.ts, read 2026-10-11; CORRECTED "
          "the same day): on the 9 chains with a chainId (Ethereum, Base, Polygon, Unichain, Katana, Arbitrum and three "
          "more) its markets come from the Morpho API with listed: true; on the other 21 chains from CreateMarket logs, "
          "unlisted markets INCLUDED. Both drop Morpho's exclusion feed and insolvent/stuck markets, and Fees add "
          "liquidation bonuses. Self-lent markets on a log-path chain (2026-10-11: World Chain ~$1.09M/day, HyperEVM "
          "~$0.21M/day at API rates) are NOT in its fees: DefiLlama's per-chain Morpho fees there read ~$0 and ~$7-9K a "
          "day — excluded or unpriced.")
    top = sorted((i for i in items if cls(i) == "unlisted other"), key=day_int, reverse=True)[:10]
    print("  the ten largest UNLISTED OTHER markets by interest/day:")
    for i in top:
        print(f"    {i['marketId'][:14]}… chain {i['chain']['id']}  {(i.get('loanAsset') or {}).get('symbol')}/"
              f"{(i.get('collateralAsset') or {}).get('symbol')}  borrow ${f(i, 'borrowAssetsUsd'):,.0f}  "
              f"apy {f(i, 'borrowApy'):.2%}  ${day_int(i):,.0f}/day")
    print("  PASTE BACK the split. The tolerance stays 10% until Jake decides.")


def aerodrome_foundation_q0(days: int = 90):
    """THE Q0 CHANGE IN THE FOUNDATION'S LOCKED AERO, FROM THE LOCAL STORE (Jake's run on 20d0eb4): the stock
    (foundation_locked_aero_tokens) at the first and last stored day of the last `days` days, its change, the claimable
    rebase at both ends, the sum of the daily buy-and-lock (Δ locked + min(Δ claimable, 0)) and every negative day.
    Set beside Blockworks' 9.17M AERO for Q2 2026 (secondary, for scale only). Reads metrics.db only."""
    import os                                              # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    import store as store_mod                              # noqa: PLC0415
    head(f"AERODROME — the Foundation's locked AERO over the last {days} days (local store)")
    fb = config.PROJECT_BY_NAME["Aerodrome"]["foundation_buyback"]
    if not os.path.exists(store_mod.DB_PATH):
        print(f"  no store at {store_mod.DB_PATH}")
        return
    lg = store_mod.Store(store_mod.DB_PATH).load_long()

    def ser(m):
        s = lg[(lg.project == "Aerodrome") & (lg.metric == m)].copy()
        s["date"] = pd.to_datetime(s["date"]).dt.normalize()
        return s.drop_duplicates("date", keep="last").set_index("date")["value"].astype(float).sort_index()
    st, cl = ser(fb["stock_metric"]), ser(fb["claimable_metric"])
    end = pd.Timestamp.now().normalize()
    st, cl = st[st.index > end - pd.Timedelta(days=days)], cl[cl.index > end - pd.Timedelta(days=days)]
    if st.empty:
        print("  no foundation_locked_aero_tokens rows in the window — run `python token_metrics.py --seed aero_buyback`")
        return
    print(f"  {len(st)} stored day(s), {st.index[0]:%Y-%m-%d} .. {st.index[-1]:%Y-%m-%d}")
    print(f"  locked AERO   {st.iloc[0]:>18,.0f} -> {st.iloc[-1]:>18,.0f}   change {st.iloc[-1] - st.iloc[0]:>+16,.0f}")
    if not cl.empty:
        print(f"  claimable     {cl.iloc[0]:>18,.0f} -> {cl.iloc[-1]:>18,.0f}   change {cl.iloc[-1] - cl.iloc[0]:>+16,.0f}")
    d = st.diff()
    d = d[(d.index.to_series().diff() == pd.Timedelta(days=1)).values & d.notna().values]
    if not cl.empty:
        d = d + cl.diff().reindex(d.index).clip(upper=0).fillna(0.0)
    gaps = int(((st.index.to_series().diff() > pd.Timedelta(days=1))).sum())
    print(f"  daily buy-and-lock summed {d.sum():>+18,.0f} AERO over {len(d)} consecutive-day pair(s); {gaps} gap(s) "
          f"in the stored days (a change across a gap is not counted)")
    for day, v in d[d < 0].items():
        print(f"    NEGATIVE {day:%Y-%m-%d}: {v:,.0f} (a lock left the buyback wallets)")
    print("  for scale only: Blockworks reported 9.17M AERO bought in Q2 2026 (27.95M YTD) — secondary, per the "
          "external audit; a different quarter")


def _foundation_nft_sig(owners: list, ids: list, block: str) -> dict:
    """{tokenId: (owner or None, escrowType, managed id, AERO counted)} at `block` — what aerodrome_foundation_locks
    counts for each NFT: NORMAL locked(id).amount, LOCKED weights(id, idToManaged(id)), MANAGED 0; an NFT no listed owner
    holds counts 0."""
    calls = []
    for t in ids:
        calls += [(AERO_VE, _selx("ownerOf(uint256)") + _word(t)), (AERO_VE, _selx("escrowType(uint256)") + _word(t)),
                  (AERO_VE, _selx("idToManaged(uint256)") + _word(t)), (AERO_VE, SEL_LOCKED + _word(t))]
    got = _batch_eth_calls("base", calls, block=block)
    # A FAILED READ IS NOT A ZERO (Jake's run on ab3c7fe, live 2026-10-11: rate-limited endpoints returned nothing and
    # the bisection took "amount 0" for a change). escrowType / idToManaged / locked answer for ANY id (0 when unknown);
    # only ownerOf reverts — so a missing answer from the other three is a failed read, and raises.
    if any(got[4 * k + j] is None for k in range(len(ids)) for j in (1, 2, 3)):
        raise ValueError(f"VotingEscrow state unread at block {block}")
    mg = {t: int(got[4 * k + 2] or "0x0", 16) for k, t in enumerate(ids)}
    ws = _batch_eth_calls("base", [(AERO_VE, _selx("weights(uint256,uint256)") + _word(t) + _word(mg[t])) for t in ids],
                          block=block)
    if any(w is None for w in ws):
        raise ValueError(f"VotingEscrow.weights unread at block {block}")
    own = {o.lower() for o in owners}
    out = {}
    for k, t in enumerate(ids):
        ow = got[4 * k]
        ow = ("0x" + ow[-40:]).lower() if ow else None
        ty = int(got[4 * k + 1] or "0x0", 16)
        lk = got[4 * k + 3]
        raw = int(lk[2:66], 16) if lk and len(lk) >= 66 else 0
        raw = raw - (1 << 256) if raw >= 1 << 255 else raw
        amt = 0.0 if ow not in own else (int(ws[k] or "0x0", 16) / 1e18 if ty == 1 else 0.0 if ty == 2 else raw / 1e18)
        out[t] = (ow if ow in own else None, ty, mg[t], round(amt, 6))
    return out


def aerodrome_foundation_lock_split(days: int = 90):
    """WHERE THE FOUNDATION'S LOCKED-AERO INCREASE CAME FROM, BY TRANSACTION (Jake's run on ab3c7fe 2026-10-11: the
    stock rose 171,145,889 -> 174,772,260 over his stored Q0 days — does the managed veNFT's rebase compound into it?
    At 2.51% that would be ~1.06M of emissions, not buyback). The stock counts a LOCKED veNFT at weights(id, managed):
    the principal deposited, which the managed NFT's rebase and compounding never change — those accrue in its
    LockedManagedReward (earned(AERO, id), read here at both ends) and reach a weight only through withdrawManaged and
    a fresh depositManaged. So: every NFT whose counted amount differs between the window's two ends is bisected to the
    blocks where it changed (state reads, Base logs being paid), and each block's receipts classify the change —
    REBASE (Deposit by the RewardsDistributor), NEW AERO LOCKED (createLock / increaseAmount by the owner, with any AERO
    the owner received in the same transaction and from whom), veNFT TRANSFERRED IN (from whom, labelled when it is a
    filing wallet), SPLIT / MERGE / MANAGED DEPOSIT-WITHDRAW (moves). Only purchases are buyback; this prints the
    split and leaves the series to Jake's decision. Reads only."""
    import time as _t                                      # noqa: PLC0415
    from eth_utils import keccak                           # noqa: PLC0415
    import config                                          # noqa: PLC0415
    fb = config.PROJECT_BY_NAME["Aerodrome"]["foundation_buyback"]
    owners = list(fb["owners"])
    head(f"AERODROME — the Foundation's locked-AERO change over {days} days, split by transaction")
    t0 = _t.time()
    aero = config.PROJECT_BY_NAME["Aerodrome"]["contracts"]["token"]
    aero = (aero["address"] if isinstance(aero, dict) else aero).lower()
    b0 = rpc_block_at("base", int(_t.time()) - days * 86400, say=lambda *_: None)
    b1 = rpc_block_at("base", int(_t.time()) - 120, say=lambda *_: None)
    if not (b0 and b1):
        print("  Base block range unreadable — nothing read")
        return

    def held(block):
        ns = _batch_eth_calls("base", [(AERO_VE, _selx("balanceOf(address)") + _word(int(o, 16))) for o in owners],
                              block=block)
        if any(x is None for x in ns):
            raise ValueError(f"VotingEscrow.balanceOf unread at block {block}")
        pairs = [(o, i) for o, x in zip(owners, ns) for i in range(int(x, 16))]
        got = _batch_eth_calls("base", [(AERO_VE, SEL_OWNER_TOKEN + _word(int(o, 16)) + _word(i)) for o, i in pairs],
                               block=block)
        if any(x is None for x in got):
            raise ValueError(f"ownerToNFTokenIdList unread at block {block}")
        return {int(x, 16) for x in got}
    ids = sorted(_retry(lambda: held(hex(b0))) | _retry(lambda: held(hex(b1))))
    s0, s1 = (_retry(lambda: _foundation_nft_sig(owners, ids, hex(b0))),
              _retry(lambda: _foundation_nft_sig(owners, ids, hex(b1))))
    tot0, tot1 = sum(v[3] for v in s0.values()), sum(v[3] for v in s1.values())
    print(f"  blocks {b0:,}..{b1:,}: {len(ids)} NFT(s) held at either end; counted {tot0:,.0f} -> {tot1:,.0f} "
          f"({tot1 - tot0:+,.0f} AERO)")
    changed = [t for t in ids if s0[t] != s1[t]]
    print(f"  {len(changed)} NFT(s) changed; the rest are unchanged to the wei (no rebase reached their weights)")
    cache: dict = {}

    def sig(t, b):
        if (t, b) not in cache:
            cache[(t, b)] = _retry(lambda: _foundation_nft_sig(owners, [t], hex(b))[t])
        return cache[(t, b)]
    steps: list = []

    def find(t, lo, hi):
        if sig(t, lo) == sig(t, hi):
            return
        if hi - lo == 1:
            steps.append((hi, t))
            return
        mid = (lo + hi) // 2
        find(t, lo, mid)
        find(t, mid, hi)
    import progress                                       # noqa: PLC0415
    for k_, t in enumerate(changed, 1):
        progress.tick("changed NFTs bisected", k_, len(changed))
        cache[(t, b0)], cache[(t, b1)] = s0[t], s1[t]
        find(t, b0, b1)
    top = lambda x: "0x" + keccak(text=x).hex().removeprefix("0x")  # noqa: E731
    T_XFER, T_DEP = top("Transfer(address,address,uint256)"), top("Deposit(address,uint256,uint8,uint256,uint256,uint256)")
    T_SPLIT = top("Split(uint256,uint256,uint256,address,uint256,uint256,uint256,uint256)")
    T_MERGE = top("Merge(address,uint256,uint256,uint256,uint256,uint256,uint256,uint256)")
    T_DM, T_WM = top("DepositManaged(address,uint256,uint256,uint256,uint256)"), \
        top("WithdrawManaged(address,uint256,uint256,uint256,uint256)")
    own = {o.lower() for o in owners}
    labels = {a.lower(): lab for a, lab in AERO_FILING_WALLETS.items()}
    dist = AERO_REWARDS_DISTRIBUTOR.lower()
    num = lambda h: int(h, 16)  # noqa: E731
    adr = lambda h: "0x" + h[-40:].lower()  # noqa: E731
    by_class: dict = {}
    touched: set = set()
    from_balance: list = []
    print("\n  EACH CHANGE (block, date, NFT, counted AERO before -> after, what the receipts show):")
    for k_, (blk, t) in enumerate(sorted(steps), 1):
        progress.tick("change blocks classified", k_, len(steps))
        before, after = sig(t, blk - 1), sig(t, blk)
        delta = after[3] - before[3]
        try:
            rcpts = _block_receipts("base", blk)
            ts = num(_rpc_retry("base", "eth_getBlockByNumber", [hex(blk), False])["timestamp"])
        except Exception as e:  # noqa: BLE001
            print(f"    {blk:,} #{t}: receipts unreadable — {e}")
            by_class.setdefault("UNREAD", 0.0)
            by_class["UNREAD"] += delta
            continue
        what, cls = [], None
        for rc in rcpts:
            logs = rc.get("logs") or []
            mine = [lg for lg in logs if lg["address"].lower() == AERO_VE.lower() and len(lg.get("topics") or []) > 1
                    and any(num(x) == t for x in lg["topics"][1:] if len(x) == 66)]
            if not mine:
                continue
            aero_in = [(adr(lg["topics"][1]), num(lg["data"]) / 1e18) for lg in logs
                       if lg["address"].lower() == aero and len(lg["topics"]) == 3 and lg["topics"][0] == T_XFER
                       and adr(lg["topics"][2]) in own]
            for lg in mine:
                tp = lg["topics"]
                if tp[0] == T_XFER and len(tp) == 4 and adr(tp[2]) in own:
                    frm = adr(tp[1])
                    if num(tp[1]) == 0:
                        what.append("minted to the owner")
                    else:
                        what.append(f"veNFT TRANSFERRED IN from {frm} ({labels.get(frm, 'not a filing wallet')})")
                        cls = cls or ("TRANSFER IN (filing wallet: internal)" if frm in labels else
                                      "TRANSFER IN (from outside the filing wallets)")
                elif tp[0] == T_XFER and len(tp) == 4:
                    what.append(f"veNFT transferred OUT to {adr(tp[2])}")
                    cls = cls or "TRANSFER OUT"
                elif tp[0] == T_DEP:
                    prov, kind = adr(tp[1]), num(tp[3])
                    val = _words(lg["data"])[0] / 1e18
                    if prov == dist:
                        what.append(f"Deposit {val:,.2f} by the RewardsDistributor (rebase)")
                        cls = cls or "REBASE"
                    else:
                        kn = ("depositFor", "createLock", "increaseAmount", "increaseUnlockTime")[kind] \
                            if kind < 4 else str(kind)
                        what.append(f"Deposit {val:,.2f} ({kn}) by {prov}"
                                    + ("; AERO received in the same tx: "
                                       + ", ".join(f"{a:,.2f} from {f}" for f, a in aero_in) if aero_in else
                                       "; no AERO received in the same tx (paid from the wallet's balance)"))
                        if kind in (1, 2) or (kind == 0 and prov in own):
                            cls = cls or "NEW AERO LOCKED"
                            if not aero_in and prov in own:
                                from_balance.append((blk, t, prov, val))
                elif tp[0] == T_SPLIT:
                    what.append(f"Split of #{num(tp[1])} into #{num(tp[2])} / #{num(tp[3])}")
                    cls = cls or "SPLIT"
                elif tp[0] == T_MERGE:
                    what.append(f"Merge #{num(tp[2])} into #{num(tp[3])}")
                    cls = cls or "MERGE"
                elif tp[0] in (T_DM, T_WM):
                    touched.add(num(tp[3]))
                    w = _words(lg["data"])[0] / 1e18
                    what.append(f"{'depositManaged' if tp[0] == T_DM else 'withdrawManaged'} into/from #{num(tp[3])} "
                                f"weight {w:,.2f}")
                    cls = cls or ("MANAGED DEPOSIT" if tp[0] == T_DM else
                                  "MANAGED WITHDRAW (locked rewards realised: rebase + compounded)")
            what.append(f"tx {rc.get('transactionHash')}")
        cls = cls or "UNCLASSIFIED"
        by_class[cls] = by_class.get(cls, 0.0) + delta
        print(f"    {blk:,} {_t.strftime('%Y-%m-%d', _t.gmtime(ts))} #{t}: {before[3]:,.2f} -> {after[3]:,.2f} "
              f"({delta:+,.2f}) {cls}\n        " + "\n        ".join(what))
    print("\n  THE CHANGE BY CLASS (AERO counted):")
    for k, v in sorted(by_class.items(), key=lambda kv: -abs(kv[1])):
        print(f"    {k:<46} {v:>+18,.2f}")
    print(f"    {'TOTAL':<46} {sum(by_class.values()):>+18,.2f} (counted change {tot1 - tot0:+,.2f})")
    # THE MANAGED NFTs' LOCKED REWARDS (rebase + compounding) accrued to the owners' LOCKED NFTs: not in the stock
    sel_earned = _selx("earned(address,uint256)")
    acc = []
    for blk, s in ((b0, s0), (b1, s1)):
        locked = [(t, v[2]) for t, v in s.items() if v[0] and v[1] == 1]
        lmr = _batch_eth_calls("base", [(AERO_VE, _selx("managedToLocked(uint256)") + _word(m)) for _t2, m in locked],
                               block=hex(blk))
        er = _batch_eth_calls("base", [("0x" + r[-40:], sel_earned + _word(int(aero, 16)) + _word(t2))
                                       for (t2, _m), r in zip(locked, lmr) if r], block=hex(blk))
        acc.append(sum(int(x or "0x0", 16) for x in er) / 1e18)
    print(f"\n  NOT IN THE STOCK — the managed NFTs' locked rewards (rebase + compounded voting rewards) earned by the "
          f"owners' LOCKED NFTs: {acc[0]:,.2f} -> {acc[1]:,.2f} AERO ({acc[1] - acc[0]:+,.2f}); realised only by "
          f"withdrawManaged")
    # WHERE THE WALLET'S AERO CAME FROM, for each lock paid from the wallet's balance: its AERO inflows in the 30 days
    # before (balance bisection; a swap shows as AERO from a pool or router, a reward claim as AERO from a reward
    # contract) — so "bought" is read from the transfers, not assumed
    for blk, t, prov, val in from_balance:
        logs, how = base_logs_where_balance_moves(aero, prov, [T_XFER, None, "0x" + prov[2:].rjust(64, "0")],
                                                  max(blk - 30 * 43_200, b0), blk, say=lambda *_: None,
                                                  max_calls=2000, max_moves=60, emitter=aero)
        by_from: dict = {}
        for lg in logs:
            f = adr(lg["topics"][1])
            by_from[f] = by_from.get(f, 0.0) + int(lg["data"], 16) / 1e18
        print(f"\n  #{t}'s {val:,.2f} AERO came from {prov}'s balance; its AERO INFLOWS in the 30 days before block "
              f"{blk:,} ({how}):")
        for f, a in sorted(by_from.items(), key=lambda kv: -kv[1])[:15]:
            print(f"    {a:>18,.2f} from {f} ({labels.get(f, 'not a filing wallet')})")
    # REBASE vs COMPOUNDED, from each managed NFT's LockedManagedReward NotifyReward(from, AERO, epoch, amount) in the
    # window (VotingEscrow._increaseAmountFor notifies it for the distributor's rebase depositFor AND for a compounder's
    # increaseAmount): from = the RewardsDistributor -> rebase (emissions); anyone else -> compounded voting rewards
    print("\n  THE MANAGED NFTs' LOCKED REWARDS IN THE WINDOW, BY SOURCE (each LockedManagedReward's NotifyReward, found by "
          "bisecting its AERO balance):")
    mids = sorted({v[2] for st_ in (s0, s1) for v in st_.values() if v[0] and v[1] == 1} | touched)
    notify = top("NotifyReward(address,address,uint256,uint256)")
    tot_rb = tot_cp = 0.0
    for k_, m in enumerate(mids, 1):
        progress.tick("managed NFTs' reward logs", k_, len(mids))
        try:
            lmr = _retry(lambda: _rpc_retry("base", "eth_call", [{"to": AERO_VE, "data": _selx("managedToLocked(uint256)")
                                                                   + _word(m)}, hex(b1)]))
            lmr = "0x" + lmr[-40:]
            sup = int(_rpc_retry("base", "eth_call", [{"to": lmr, "data": _selx("totalSupply()")}, hex(b1)]), 16) / 1e18
        except ValueError as e:
            print(f"    #{m}: LockedManagedReward unread — {e}")
            continue
        mine = sum(v[3] for v in s1.values() if v[0] and v[1] == 1 and v[2] == m)
        logs, how = base_logs_where_balance_moves(aero, lmr, [notify, None, "0x" + aero[2:].rjust(64, "0")], b0, b1,
                                                  say=lambda *_: None, max_calls=3000, max_moves=120)
        if not logs and any(w_ in how for w_ in ("refused", "stopped", "unreadable")):
            print(f"    #{m} (LockedManagedReward {lmr}): NOT READ — {how[:300]}")
            continue
        rb = sum(int(lg["data"], 16) for lg in logs if adr(lg["topics"][1]) == dist) / 1e18
        cp = sum(int(lg["data"], 16) for lg in logs if adr(lg["topics"][1]) != dist) / 1e18
        who = sorted({adr(lg["topics"][1]) for lg in logs if adr(lg["topics"][1]) != dist})
        share = mine / sup if sup else 0.0
        tot_rb, tot_cp = tot_rb + rb * share, tot_cp + cp * share
        print(f"    #{m} (LockedManagedReward {lmr}): rebase {rb:,.2f} + compounded {cp:,.2f} AERO notified"
              f"{' by ' + ', '.join(who) if who else ''}; the owners' weights {mine:,.2f} of {sup:,.2f} "
              f"({share:.2%}) at the window's end -> that share: rebase {rb * share:,.2f}, compounded "
              f"{cp * share:,.2f}. {how}")
    print(f"    OWNERS' SHARE IN THE WINDOW (by their weights at its end): rebase (emissions, not buyback) {tot_rb:,.2f}; "
          f"compounded voting rewards {tot_cp:,.2f} — both accrue in the managed NFT and enter the counted stock only "
          f"when realised (withdrawManaged)")
    print(f"  {_t.time() - t0:,.0f}s. PASTE BACK the changes and the class totals. Only purchases count as buyback — "
          f"Jake decides the series.")


def near_bq_backfill_status():
    """WHY NEAR's SETTLEMENT BACKFILL HELD STILL (Jake's run on 20d0eb4: 193/365 days on 10-09 and 10-10). Reads the
    state file only (fetch/near_bigquery: the days held, the re-authentication dates, the month's BigQuery ledger and
    the top-up reserve) and says what the next run will do: an expired login stops every read and stores nothing, and
    the state resumes from where it stopped once `gcloud auth application-default login` is redone; a budget hold says
    so instead."""
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    from fetch.near_bigquery import NearBigQuery           # noqa: PLC0415
    head("NEAR — the settlement (P2P) backfill: days held, re-auth dates, the month's budget")
    spec = config.PROJECT_BY_NAME["Near"]["near_bigquery"]
    nb = NearBigQuery()
    st = nb._load()                                        # noqa: SLF001
    days = sorted(st.get("days") or {})
    print(f"  state {nb._path()}")                         # noqa: SLF001
    print(f"  days held {len(days)} of {spec['days']}" + (f" ({days[0]} .. {days[-1]})" if days else ""))
    r = st.get("reauth") or {}
    print(f"  re-authentication needed on {r.get('count', 0)} day(s): {', '.join(r.get('dates') or []) or 'none'}")
    month = str(pd.Timestamp.now().date())[:7]
    used, budget = int((st.get("ledger") or {}).get(month, 0)), int(spec["monthly_budget_bytes"])
    reserve, how = nb._reserve(spec, st)                   # noqa: SLF001
    print(f"  {month}: {used / 1e9:,.1f} GB used of {budget / 1e9:,.0f} GB; top-up reserve "
          + (f"{reserve / 1e9:,.1f} GB ({how}); left for backfill {max(budget - used - reserve, 0) / 1e9:,.1f} GB"
             if reserve is not None else f"UNKNOWN ({how}) — the backfill is held until a top-up is dry-run"))
    today = str(pd.Timestamp.now().date())
    stalled_auth = any(d >= str((pd.Timestamp.now() - pd.Timedelta(days=2)).date()) for d in r.get("dates") or [])
    print("  VERDICT: " + ("the last two days include a re-authentication stop — every BigQuery read stopped and nothing "
                          "was stored, so the held days did not move. After `gcloud auth application-default login` the "
                          "next run resumes from this state: the daily top-up first, then one backfill chunk of <= "
                          f"{spec['chunk_days']} days a run (or `python token_metrics.py --seed near_bigquery` for "
                          "every chunk the budget allows)." if stalled_auth else
                          "no re-authentication stop in the last two days — if the count did not move, the run log "
                          "line 'BACKFILL HELD' names the budget reason"))
    print(f"  (today {today})")


# ===== MORPHO — MERKL'S CAMPAIGN AMOUNTS FOR MORPHO OVER A WINDOW (the sweep, 2026-10-07) =====
def morpho_merkl_campaigns(days: int = 90):
    """Every Merkl campaign paying MORPHO on Ethereum (api.merkl.xyz/v4/campaigns, any status), each campaign's amount
    pro-rated to the overlap of [start, end] with the last `days` — the reference for Morpho's a2_emissions (MORPHO
    claimed out of Merkl + the URD). Prints the keys the API returned, so a renamed field is visible, not guessed."""
    import time as _t                                      # noqa: PLC0415
    head(f"MORPHO — Merkl campaigns paying MORPHO, pro-rated to the last {days} days")
    morpho = "0x58D97B57BB95320F9a05dC918Aef65434969c2B2"
    try:
        j = requests.get("https://api.merkl.xyz/v4/campaigns", params={"tokenAddress": morpho, "chainId": 1},
                         headers=_ua(), timeout=TIMEOUT).json()
    except Exception as e:  # noqa: BLE001
        print(f"  Merkl API UNREACHABLE — {e}")
        return
    rows = j if isinstance(j, list) else (j.get("campaigns") or j.get("data") or [])
    print(f"  {len(rows)} campaign(s); keys of the first: {sorted(rows[0])[:25] if rows else '-'}")
    now, lo = _t.time(), _t.time() - days * 86400
    total, used = 0.0, 0
    for c in rows:
        try:
            dec = int(((c.get("rewardToken") or {}).get("decimals")) or 18)
            amt = int(c["amount"]) / 10 ** dec
            s, e = int(c["startTimestamp"]), int(c["endTimestamp"])
        except (KeyError, TypeError, ValueError):
            print(f"    skipped (no amount/startTimestamp/endTimestamp): {str(c)[:160]}")
            continue
        ov = max(0.0, min(e, now) - max(s, lo))
        share = amt * ov / (e - s) if e > s else 0.0
        total += share
        used += 1 if share else 0
        print(f"    {c.get('campaignId', c.get('id', '?'))!s:.20}  {amt:>14,.0f} MORPHO  "
              f"{_t.strftime('%Y-%m-%d', _t.gmtime(s))}..{_t.strftime('%Y-%m-%d', _t.gmtime(e))}  in window {share:,.0f}")
    print(f"\n  MORPHO scheduled by Merkl campaigns over the last {days} days: {total:,.0f} ({used} campaign(s) overlap)")
    print("  PASTE BACK the section: this sum is set against our measured claims (emissions_tokens, Q0) — scheduled vs\n"
          "  claimed, so a lag is expected; a large gap means an unscanned distributor.")


# ===== ETHER.FI — WHO FUNDED sETHFI, AND WHAT THE BURNS WITHOUT OUTFLOW ARE (Jake's probes14, 2026-10-07) =====
ETHERFI_TRACE = {
    "0xcf413a1989e33c8ef59fba79935d93205c9be4c7": "unlabelled top-up sender (5,424,500 ETHFI in 365 days)",
    "0xe0080d2f853ecddbd81a643dc10da075df26fd3f": "unlabelled top-up sender (4,963,420 ETHFI in 365 days)",
    "0xe4439b1d150ab2febd72d699954c7b4dde2b66e2": "holder-report wallet; a July 2026 sender into the top-up Safe",
    "0xe67a6ccc7ded59ef055194ed6402465e738339a8": "holder-report wallet",
    "0xbe2cfe1a304b6497e6f64525d0017abab7a5e8cb": "holder-report wallet",
}
SEL_GET_OWNERS, SEL_GET_THRESHOLD = "0xa0e67e2b", "0xe75235b8"


def _safe_owners(addr: str) -> tuple:
    """(owners, threshold) of a Gnosis Safe, or ((), None) when it is not one."""
    w, _ = eth_call(addr, SEL_GET_OWNERS)
    if not w or len(w) < 130:
        return (), None
    body = w[2:]
    n = int(body[64:128], 16)
    owners = tuple("0x" + body[128 + 64 * i + 24:128 + 64 * (i + 1)].lower() for i in range(n))
    t = _uint(addr, SEL_GET_THRESHOLD, "ethereum")
    return owners, t


def etherfi_sender_trace(days: int = 365, sample: int = 6):
    """For each address in ETHERFI_TRACE: contract or EOA, Safe owners / threshold and the overlap with the buyback
    Safe 0x2f53… and the top-up Safe 0x3fb6…, ETHFI held now, and the largest ETHFI senders into it (labelled from
    config where known). Then the sETHFI burns WITHOUT an asset outflow in the last `days` (from the scan cache):
    who burned, how often, the called function on a sample, and whether the burner later received ETHFI from the
    vault (a cooldown escrow pays out later; a penalty never does). Reads only."""
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    from fetch.explorer import TRANSFER_TOPIC as T, pad_address  # noqa: PLC0415
    from fetch.logcache import LogCache, stream_id         # noqa: PLC0415
    head("ETHER.FI — the unlabelled sETHFI funders, the holder-report wallets, and the burns without outflow")
    spec = next(s for s in config.PROJECT_BY_NAME["Ether.fi"]["log_scans"] if s["key"] == "sethfi_reward_topups")
    token, vault = spec["token"], spec["holders"][0]
    labels = {k.lower(): v for k, v in (spec.get("sender_labels") or {}).items()}
    for c in config.PROJECT_BY_NAME["Ether.fi"]["contracts"].values():
        labels.setdefault(c["address"].lower(), c.get("purpose", "")[:70])
    ref = {n: _safe_owners(a)[0] for n, a in (("buyback Safe 0x2f53", "0x2f5301a3D59388c509C65f8698f521377D41Fd0F"),
                                              ("top-up Safe 0x3fb6", "0x3FB6784E263643656f386A0371644931133D7b78"))}
    for a, why in ETHERFI_TRACE.items():
        owners, t = _safe_owners(a)
        bal = _bal(token, a, "ethereum")
        print(f"\n  {a} — {why}\n    {_code(a, 'ethereum')}; ETHFI now "
              + (f"{bal / 1e18:,.0f}" if bal is not None else "UNREACHABLE")
              + (f"; Safe {t}-of-{len(owners)}" if owners else "; not a Safe"))
        for n, o in ref.items():
            if owners and o:
                print(f"    owners shared with the {n}: {len(set(owners) & set(o))} of {len(owners)}")
        ins, d = explorer_logs(1, token, [TRANSFER_TOPIC, None, _pad(a)])
        by = {}
        for e in ins or ():
            s_ = "0x" + e["topics"][1][-40:]
            by[s_] = by.get(s_, 0.0) + int(e["data"], 16) / 1e18
        print(f"    ETHFI into it: {d}; largest senders:")
        for s_, v in sorted(by.items(), key=lambda kv: -kv[1])[:5]:
            print(f"      {v:>14,.0f}  {s_}  {labels.get(s_, '')[:70]}")
    # the burns without outflow, from the cached streams
    cache = LogCache()
    zero = pad_address("0x0000000000000000000000000000000000000000")
    burns = cache.load(stream_id(1, vault, [T, None, zero]))["events"]
    outs = cache.load(stream_id(1, token, [T, pad_address(vault), None]))["events"]
    out_tx = {str(e["transactionHash"]).lower() for e in outs}
    cut = int((pd.Timestamp.now() - pd.Timedelta(days=days)).timestamp())
    lone = [e for e in burns if int(e.get("timeStamp") or 0) >= cut and str(e["transactionHash"]).lower() not in out_tx]
    print(f"\n  sETHFI burns with NO ETHFI out in the same transaction, last {days} days: {len(lone)}")
    if not lone:
        return
    burners = {}
    for e in lone:
        b = "0x" + e["topics"][1][-40:]
        n, tot = burners.get(b, (0, 0.0))
        burners[b] = (n + 1, tot + int(e["data"], 16) / 1e18)
    later = {}
    for e in outs:
        later.setdefault("0x" + e["topics"][2][-40:], []).append(int(e.get("timeStamp") or 0))
    print("  burned FROM (share holder at the burn), largest first; 'paid later' = ETHFI from the vault to it afterwards:")
    for b, (n, tot) in sorted(burners.items(), key=lambda kv: -kv[1][1])[:10]:
        first = min(int(e["timeStamp"]) for e in lone if "0x" + e["topics"][1][-40:] == b)
        paid = sum(1 for ts in later.get(b, ()) if ts > first)
        print(f"    {b}  {n:>4} burn(s)  {tot:>14,.2f} sETHFI  {_code(b, 'ethereum')}  paid later: {paid} transfer(s)")
    print(f"  a sample of {sample} transactions (to, function selector):")
    for e in lone[:sample]:
        h = e["transactionHash"]
        tx = None
        for url in _rpcs_for("ethereum"):
            try:
                tx = rpc(url, "eth_getTransactionByHash", [h]).get("result")
                break
            except Exception:  # noqa: BLE001
                continue
        print(f"    {h}  to {(tx or {}).get('to')}  selector {str((tx or {}).get('input', ''))[:10]}")
    print("  PASTE BACK the section: the selector names the function (look it up on the verified sETHFI contract);\n"
          "  burns 'paid later' are a cooldown escrow (no gain to holders), never paid are a penalty / forfeit.")


# ===== BLOCKWORKS TOKEN TRANSPARENCY FILINGS — THE PROJECTS' OWN LABELLED WALLETS (Jake, 2026-10-07 sweep). =====
# Filings are prepared by the projects and carry a "Labelled Unissued & Operational Token Wallets" question. Blockworks'
# documented, keyless API: GET https://api.blockworks.com/v1/ttf/filings?tickers=<T>&latest=true lists a project's
# filings ({data: [{project_slug, filings: [{filing_id, filing_type, date_filed, static_url, filing_status}]}]}), and
# GET https://api.blockworks.com/v1/ttf/filings/<filing_id> returns {schema: {sections: [{name, questions: [{id,
# label}]}]}, questions: {qN: {answer: {rows: [...]}, gap, label}}}. The wallet question is found by its label; the row
# keys are not documented, so every field of every row is printed. An address is wired only from a filing that answered.
BLOCKWORKS_API = "https://api.blockworks.com/v1/ttf"
BLOCKWORKS_TICKERS = {
    "Ethereum": "ETH", "Hyperliquid": "HYPE", "Near": "NEAR", "Aethir": "ATH", "Plume": "PLUME", "GEODNET": "GEOD",
    "Pendle": "PENDLE", "Aerodrome": "AERO", "Sky": "SKY", "Uniswap": "UNI", "Chainlink": "LINK", "Morpho": "MORPHO",
    "Maple": "SYRUP", "Ether.fi": "ETHFI", "Fluid": "FLUID",
}
# Project slugs (app.blockworks.com/projects/<slug>), asked by the same documented listing when a ticker lists
# nothing. Aerodrome's (Jake, 2026-10-07; project id 36aae2e1-9f91-45a7-b97b-27b3fa1f3d49 — the id is NOT queried:
# app.blockworks.com research data is subscription, so only the open filings API is used).
BLOCKWORKS_SLUGS = {"Aerodrome": "aerodrome-finance", "Maple": "maple-finance", "Ether.fi": "ether-fi"}
BLOCKWORKS_CACHE = os.path.join(".cache", "blockworks")


def _blockworks_get(url: str, params: dict, cache_name: str):
    """One GET, cached under .cache/blockworks/ (a cached answer is reused, not re-asked). Returns (body, note)."""
    path = os.path.join(BLOCKWORKS_CACHE, cache_name)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh), "cached"
    try:
        r = requests.get(url, params=params, headers=_ua(), timeout=TIMEOUT)
    except Exception as e:  # noqa: BLE001
        return None, f"FAILED — {type(e).__name__}: {str(e)[:120]}"
    if r.status_code != 200:
        return None, f"HTTP {r.status_code}"
    try:
        body = r.json()
    except ValueError:
        return None, f"HTTP 200 but not JSON ({r.headers.get('content-type')})"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(body, fh, indent=1)
    return body, "fetched"


_BW_EVM = __import__("re").compile(r"0x[0-9a-fA-F]{40}")
_BW_SOL = __import__("re").compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


def _blockworks_addresses(filing: dict) -> list:
    """EVERY address in a filing (Jake's run 2026-10-07 17:08: the wallet section is 'Labelled Unissued & Operational
    Token Wallets' and no question label contains 'wallet', so the label search found 0 rows). Walks the whole JSON:
    an EVM address anywhere in a string, a Solana address only as a whole string; each with its section, question
    label and the text fields of the object holding it (label, title, function, control...). [(section, question,
    address, context)], first occurrence per (question, address)."""
    sect, lab = {}, {}
    for sec in (filing.get("schema") or {}).get("sections") or []:
        for q in sec.get("questions") or []:
            sect[q.get("id")], lab[q.get("id")] = sec.get("name") or "", q.get("label") or ""
    out, seen = [], set()

    def walk(node, qid, ctx):
        if isinstance(node, dict):
            texts = {k: v for k, v in node.items() if isinstance(v, (str, int, float)) and not isinstance(v, bool)}
            for k, v in node.items():
                walk(v, qid, texts if texts else ctx)
        elif isinstance(node, list):
            for v in node:
                walk(v, qid, ctx)
        elif isinstance(node, str):
            hits = _BW_EVM.findall(node) or ([node] if _BW_SOL.match(node) else [])
            for a in hits:
                if (qid, a.lower()) in seen:
                    continue
                seen.add((qid, a.lower()))
                c = "; ".join(f"{k}={str(v)[:60]}" for k, v in ctx.items() if str(v) != node and a not in str(v))
                out.append((sect.get(qid, ""), lab.get(qid, ""), a, c[:240]))
    for qid, q in (filing.get("questions") or {}).items():
        walk(q, qid, {})
    return out


def blockworks_filings(only: str | None = None):
    """Each project's latest Blockworks Token Transparency filing (documented API, robots first, every answer cached
    for paste-back) and every row of its labelled-wallets question."""
    from fetch.scrape import robots_verdict                # noqa: PLC0415
    head("BLOCKWORKS TOKEN TRANSPARENCY — each project's labelled wallets (the projects' own filings)")
    os.makedirs(BLOCKWORKS_CACHE, exist_ok=True)
    ok, why = robots_verdict(f"{BLOCKWORKS_API}/filings")
    if not ok:
        print(f"  robots.txt DISALLOWS {BLOCKWORKS_API} — {why}; nothing read")
        return
    found = {}
    for proj, ticker in BLOCKWORKS_TICKERS.items():
        if only and proj.lower() != only.lower():
            continue
        listing, note = _blockworks_get(f"{BLOCKWORKS_API}/filings", {"tickers": ticker, "latest": "true"},
                                        f"list-{ticker}.json")
        if listing is None:
            print(f"\n  {proj} [{ticker}]: listing {note}")
            continue
        filings = [f for d in listing.get("data") or [] for f in d.get("filings") or []]
        if not filings and proj in BLOCKWORKS_SLUGS:
            slug = BLOCKWORKS_SLUGS[proj]
            listing, note = _blockworks_get(f"{BLOCKWORKS_API}/filings", {"project_slugs": slug, "latest": "true"},
                                            f"list-{slug}.json")
            filings = [f for d in (listing or {}).get("data") or [] for f in d.get("filings") or []]
            print(f"\n  {proj} [{ticker}]: nothing by ticker; by project slug {slug}: {len(filings)} filing(s) ({note})")
        if not filings:
            print(f"\n  {proj} [{ticker}]: no filing listed")
            continue
        for f in filings:
            fid = f.get("filing_id")
            print(f"\n  {proj} [{ticker}]: filing {fid} — {f.get('filing_type')}, filed {f.get('date_filed')}, "
                  f"status {f.get('filing_status')} ({note})")
            filing, fnote = _blockworks_get(f"{BLOCKWORKS_API}/filings/{fid}", {}, f"{fid}.json")
            if filing is None:
                print(f"    filing body {fnote}")
                continue
            addrs = _blockworks_addresses(filing)
            print(f"    {len(addrs)} address(es) in the filing:")
            last = None
            for sec, label, a, ctx in addrs:
                if (sec, label) != last:
                    print(f"    [{sec or 'no section'}] {label or '(no label)'}")
                    last = (sec, label)
                print(f"      {a}  {ctx}")
            found[proj] = (fid, len(addrs))
    print(f"\n  {len(found)} filing(s) read: "
          + (", ".join(f"{p} ({fid}, {n} address(es))" for p, (fid, n) in found.items()) or "none"))
    print(f"  Raw JSON cached in {BLOCKWORKS_CACHE}/ — attach those files (or paste this section) and the labelled")
    print("  wallets are wired with the filing as their source. Nothing was stored.")


# ===== AERODROME — THE FILING'S WALLETS, LIQUID AND LOCKED (Jake's probes14, 2026-10-07) =====
AERO_VE = "0xeBf418Fe2512e7E6bd9b87a8F0f294aCDC67e6B4"          # VotingEscrow (contracts@1ba30815 DeployCore-Base.json)
AERO_FILING_WALLETS = {
    "0xBDE0c70BdC242577c52dFAD53389F82fd149EA5a": "Team Wallet / AERO Pools Vote Power",
    "0x834C0DA026d5F933C2c18Fa9F8Ba7f1f792fDa52": "Public Goods Wallet (Foundation)",
    "0x51E171d2FDe9b37BBBb624A53Ef54959422388E4": "Protocol Grants / Flight School",
    "0x623CF63A1fA7068EBBDBa9F2EB262613EaB557a1": "Buyback / Locked Funds",
    "0x7269de76188E6597444D0859C4e5c336D3c39dDb": "Liquid AERO at TGE (Incentives)",
    "0x5b1892b546002Ff3dd508500575bD6Bf7a101431": "Velodrome Foundation airdrop",
}
SEL_OWNER_TOKEN, SEL_LOCKED, SEL_SUPPLY = "0x8bf9d84c", "0xb45a3c0e", "0x047fc9aa"


AERO_REWARDS_DISTRIBUTOR = "0x227f65131A261548b057215bB1D5Ab2997964C7d"   # config Aerodrome contracts.rewards_distributor


def _base_move_blocks(token: str, holder: str, b0: int, b1: int, max_calls: int = 1500,
                      seed_span: int = 3600) -> list[int]:
    """Every block in (b0, b1] where token.balanceOf(holder) changes — archive bisection to the exact block (~log2 of
    the span reads per move). Raises on an unread state (a failed read is never a zero) or past `max_calls`.
    SEEDED EVERY `seed_span` BLOCKS (2 hours on Base): a balance equal at both ends of an interval hides every move
    inside it — a pass-through wallet that buys and forwards reads 'no change' over 120 days (the buyer Safe
    0x10b42e92…, 2026-10-11). Moves that net to zero within one seed interval are still missed."""
    sel = _selx("balanceOf(address)") + _word(int(holder, 16))
    seen: dict = {}

    def bal(b):
        if b not in seen:
            if len(seen) >= max_calls:
                raise ValueError(f"balance bisection on {holder[:10]}… stopped after {max_calls} archive reads")
            r = _retry(lambda: _rpc_retry("base", "eth_call", [{"to": token, "data": sel}, hex(b)]))
            seen[b] = int(r, 16)
        return seen[b]
    edges = list(range(b0, b1, max(int(seed_span), 1))) + [b1]
    out, stack = [], list(zip(edges[:-1], edges[1:]))[::-1]
    while stack:
        a, b = stack.pop()
        if bal(a) == bal(b):
            continue
        if b - a <= 1:
            out.append(b)
            continue
        m = (a + b) // 2
        stack += [(m, b), (a, m)]
    return sorted(set(out))


def _is_safe(addr: str) -> bool:
    """A Gnosis Safe answers nonce() and getThreshold()."""
    r, _ = eth_call(addr, _selx("getThreshold()"), chain="base")
    return bool(r) and r != "0x" and int(r, 16) > 0


def aerodrome_buyback_window(b0: int, b1: int, owners: list | None = None, say=print,
                             parts: tuple = ("locks", "purchases", "compounded"), also_aero: tuple = ()) -> dict:
    """THE FOUNDATION'S BUYBACK OVER BLOCKS (b0, b1] ON THE BASIS JAKE AGREED (2026-10-11, B):
      (a) AERO BOUGHT and locked by the Foundation wallets (config foundation_buyback.owners). "Bought" = AERO received
          in a transaction in which the wallet paid out a DIFFERENT token (the Ether.fi rule). Returned in parts: locks
          whose AERO was bought in the lock's own transaction (bought_same_tx), locks paid from the wallet's balance
          (lock_from_balance — matched to purchases oldest-first at build time), and purchases into the wallets
          (purchased, with every other inflow classed by sender in `inflows`).
      (b) COMPOUNDED VOTING REWARDS ON ACCRUAL, OWNERS' SHARE: each managed veNFT the owners' LOCKED NFTs sit in notifies
          its LockedManagedReward (NotifyReward); the transaction's VotingEscrow Deposit for that managed id says what it
          was — provider = the RewardsDistributor (DEPOSIT_FOR_TYPE) is the REBASE (excluded, returned apart), anyone
          else (INCREASE_LOCK_AMOUNT by the managed NFT's owner, the AutoCompounder) is COMPOUNDING. NotifyReward's own
          `from` is always the VotingEscrow (LockedManagedReward.sol L25-31: only `ve` may notify; Reward.sol L240-247
          emits msg.sender), so it cannot tell the two apart. Owners' share = their weights in the managed NFT ÷ the
          LockedManagedReward's totalSupply at b1.
      Excluded in every form: the rebase; withdrawManaged realisations (no NotifyReward); veNFT transfers; splits/merges.
    Reads: state bisection + block receipts on Base (the keyed RPC: BASE_RPC_URL). Returns the parts, or "error".
    R12: `parts` names which of the three reads run (the migration-aware reader aerodrome_buyback_window_v3 takes the
    legacy escrow's locks and compounding from here and reads the purchases itself, across both AERO tokens);
    `also_aero` = further token addresses that are AERO (the new token: paying it out is not paying a different token)."""
    import config                                          # noqa: PLC0415
    from eth_utils import keccak                           # noqa: PLC0415
    fb = config.PROJECT_BY_NAME["Aerodrome"]["foundation_buyback"]
    owners = [o.lower() for o in (owners or list(fb["owners"]))]
    same_token = {str(x).lower() for x in also_aero}
    own = set(owners)
    # UPSTREAM BUYERS (config foundation_buyback.buyer_wallets — the Safe 0x10b42e92…, Jake 2026-10-12): a wallet that
    # buys AERO and passes it to the owners. Its purchases join the pool the owners' balance-funded locks are matched
    # to, and its transfers to the owners are internal moves, neither bought nor lost.
    buyers = [b.lower() for b in (fb.get("buyer_wallets") or {})]
    fam = own | set(buyers)
    aero = config.PROJECT_BY_NAME["Aerodrome"]["contracts"]["token"]
    aero = (aero["address"] if isinstance(aero, dict) else aero).lower()
    ve, dist = AERO_VE.lower(), AERO_REWARDS_DISTRIBUTOR.lower()
    top = lambda x: "0x" + keccak(text=x).hex().removeprefix("0x")  # noqa: E731
    T_XFER, T_DEP = top("Transfer(address,address,uint256)"), top("Deposit(address,uint256,uint8,uint256,uint256,uint256)")
    T_NOTIFY = top("NotifyReward(address,address,uint256,uint256)")
    adr = lambda h: "0x" + h[-40:].lower()  # noqa: E731
    out = {"bought_same_tx": 0.0, "lock_from_balance": 0.0, "purchased": 0.0, "compounded_owner": 0.0,
           "rebase_owner": 0.0, "locks": [], "purchases": [], "inflows": {}, "compounders": {}, "error": None}
    receipts: dict = {}

    def rc_of(blk):
        if blk not in receipts:
            receipts[blk] = _retry(lambda: _block_receipts("base", blk))
        return receipts[blk]

    def paid_out(logs, who):
        """{token: amount} of non-AERO ERC-20 the wallet sent in these logs."""
        got: dict = {}
        for lg in logs:
            tp = lg.get("topics") or []
            if (len(tp) == 3 and tp[0] == T_XFER and lg["address"].lower() != aero and adr(tp[1]) == who
                    and lg["address"].lower() not in same_token):
                got[lg["address"].lower()] = got.get(lg["address"].lower(), 0) + int(lg["data"], 16)
        return got
    try:
        # (a1) LOCKS: every owners' NFT whose counted amount changed, bisected to its blocks (as the lock split probe)
        def held(block):
            ns = _batch_eth_calls("base", [(AERO_VE, _selx("balanceOf(address)") + _word(int(o, 16))) for o in owners],
                                  block=block)
            if any(x is None for x in ns):
                raise ValueError(f"VotingEscrow.balanceOf unread at block {block}")
            pairs = [(o, i) for o, x in zip(owners, ns) for i in range(int(x, 16))]
            got = _batch_eth_calls("base", [(AERO_VE, SEL_OWNER_TOKEN + _word(int(o, 16)) + _word(i)) for o, i in pairs],
                                   block=block)
            if any(x is None for x in got):
                raise ValueError(f"ownerToNFTokenIdList unread at block {block}")
            return {int(x, 16) for x in got}
        ids = sorted(_retry(lambda: held(hex(b0))) | _retry(lambda: held(hex(b1))))
        sig = {}

        def sg(t, b):
            if (t, b) not in sig:
                sig[(t, b)] = _retry(lambda: _foundation_nft_sig(owners, [t], hex(b))[t])
            return sig[(t, b)]
        s0 = _retry(lambda: _foundation_nft_sig(owners, ids, hex(b0))) if ids else {}
        s1 = _retry(lambda: _foundation_nft_sig(owners, ids, hex(b1))) if ids else {}
        steps = []

        def find(t, lo, hi):
            if sg(t, lo) == sg(t, hi):
                return
            if hi - lo == 1:
                steps.append((hi, t))
                return
            mid = (lo + hi) // 2
            find(t, lo, mid)
            find(t, mid, hi)
        for t in ids:
            sig[(t, b0)], sig[(t, b1)] = s0[t], s1[t]
            if s0[t] != s1[t]:
                find(t, b0, b1)
        seen_tx = set()
        for blk, t in sorted(steps):
            for rc in rc_of(blk):
                logs = rc.get("logs") or []
                for lg in logs:
                    tp = lg.get("topics") or []
                    if not (lg["address"].lower() == ve and tp and tp[0] == T_DEP and len(tp) == 4
                            and int(tp[2], 16) == t):
                        continue
                    prov, kind = adr(tp[1]), int(tp[3], 16)
                    val = _words(lg["data"])[0] / 1e18
                    key = (rc.get("transactionHash"), t)
                    if prov not in own or kind not in (0, 1, 2) or val <= 0 or key in seen_tx:
                        continue                      # rebase (distributor), someone else's deposit, a time extension
                    seen_tx.add(key)
                    aero_in = sum(int(x["data"], 16) for x in logs
                                  if x["address"].lower() == aero and len(x.get("topics") or []) == 3
                                  and x["topics"][0] == T_XFER and adr(x["topics"][2]) == prov) / 1e18
                    paid = paid_out(logs, prov)
                    bought = min(val, aero_in) if paid else 0.0
                    out["bought_same_tx"] += bought
                    out["lock_from_balance"] += max(val - aero_in, 0.0) if not paid else max(val - bought, 0.0)
                    out["locks"].append({"block": blk, "tx": rc.get("transactionHash"), "nft": t, "owner": prov,
                                         "amount": val, "aero_in_same_tx": aero_in, "paid_out": paid,
                                         "bought_same_tx": bought})
        # (a2) PURCHASES INTO THE WALLETS: each block the wallet's AERO balance rises; bought iff it paid another token
        for o in (owners + buyers if "purchases" in parts else []):
            # A PURCHASE IS THE WALLET'S OWN TRANSACTION (it pays): for a Safe, every block its nonce() rose, as well
            # as every block its AERO balance moved — a pass-through buyer that forwards at once never shows a balance
            # change at any checkpoint (the Safe 0x10b42e92…, 2026-10-11)
            blocks = set(_base_move_blocks(aero, o, b0, b1))
            safe_blocks, how = _safe_nonce_blocks(o, b0, b1) if _is_safe(o) else ([], "")
            if how.startswith("stopped"):
                raise ValueError(f"Safe nonce bisection on {o[:10]}…: {how}")
            for blk in sorted(blocks | set(safe_blocks)):
                for rc in rc_of(blk):
                    logs = rc.get("logs") or []
                    ins = [(adr(x["topics"][1]), int(x["data"], 16) / 1e18) for x in logs
                           if x["address"].lower() == aero and len(x.get("topics") or []) == 3
                           and x["topics"][0] == T_XFER and adr(x["topics"][2]) == o and adr(x["topics"][1]) not in fam]
                    if not ins:
                        continue
                    if rc.get("transactionHash") in {lk["tx"] for lk in out["locks"]}:
                        continue                  # bought-and-locked in one transaction: counted under (a1)
                    paid = paid_out(logs, o)
                    amt = sum(a for _f, a in ins)
                    if paid:
                        out["purchased"] += amt
                        out["purchases"].append({"block": blk, "tx": rc.get("transactionHash"), "owner": o,
                                                 "aero": amt, "paid_out": paid})
                    else:
                        for f, a in ins:
                            out["inflows"][f] = out["inflows"].get(f, 0.0) + a
        # (b) COMPOUNDED, OWNERS' SHARE: the managed NFTs the owners' LOCKED NFTs sit in at b1
        mids = sorted({v[2] for v in s1.values() if v[0] and v[1] == 1}) if "compounded" in parts else []
        for m in mids:
            lmr = "0x" + _retry(lambda: _rpc_retry("base", "eth_call", [{"to": AERO_VE, "data": _selx(
                "managedToLocked(uint256)") + _word(m)}, hex(b1)]))[-40:]
            sup = int(_retry(lambda: _rpc_retry("base", "eth_call", [{"to": lmr, "data": _selx("totalSupply()")},
                                                                      hex(b1)])), 16) / 1e18
            mine = sum(v[3] for v in s1.values() if v[0] and v[1] == 1 and v[2] == m)
            share = mine / sup if sup else 0.0
            for blk in _base_move_blocks(aero, lmr, b0, b1):
                for rc in rc_of(blk):
                    logs = rc.get("logs") or []
                    notes = [int(x["data"][:66], 16) / 1e18 for x in logs
                             if x["address"].lower() == lmr and (x.get("topics") or [None])[0] == T_NOTIFY
                             and adr(x["topics"][2]) == aero]
                    if not notes:
                        continue                  # a getReward / withdrawManaged: a realisation, not an accrual
                    deps = [(adr(x["topics"][1]), int(x["topics"][3], 16)) for x in logs
                            if x["address"].lower() == ve and (x.get("topics") or [None])[0] == T_DEP
                            and len(x["topics"]) == 4 and int(x["topics"][2], 16) == m]
                    if not deps:
                        raise ValueError(f"NotifyReward on {lmr[:10]}… in block {blk:,} with no VotingEscrow Deposit "
                                         f"for #{m} in the same transaction — unclassifiable")
                    prov, kind = deps[0]
                    amt = sum(notes)
                    if prov == dist:
                        out["rebase_owner"] += amt * share
                    else:
                        out["compounded_owner"] += amt * share
                        out["compounders"][prov] = out["compounders"].get(prov, 0.0) + amt * share
    except Exception as e:  # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {str(e)[:300]}"
    return out


# ===== R12 (Jake 2026-11-19): THE FOUNDATION'S BUYBACK ACROSS THE AERO MIGRATION (2026-10-22 00:00 UTC). =====
# Traced on Base 2026-11-19 (SPEC "Round 12"; sources: the verified contracts on Sourcify, chain 8453 — sAERO
# VotingEscrow 0xBF7977E1…, AerodromeMigration 0x22a2F734…, Relay implementations 0x3de62ff7… / 0x3909f8b8…):
#   * the Public Goods Fund migrated its 26 legacy veNFTs to itself as 26 sAERO (VeNFTMigrated; sAERO Deposit with
#     provider = the MIGRATION contract, 2026-10-22), its liquid 1,728,692.45 legacy AERO 1:1 to new AERO
#     (LiquidMigrated, tx 0xd8d435af…), moved the stakes into four Aero Relays (VotingEscrow.rebalanceUnderlying ->
#     Relay.DepositRequested, 2026-10-23) and migrated its last two veNFTs on 2026-11-10 (sAERO #23940, #23941);
#   * the buyer Safe bought NEW AERO with USDC (2026-10-28, 10-30), staked it itself (createStake, permanent) and moved
#     the stake to the escrow's tokenId-0 accumulator, where it was burned (Transfer sAERO -> 0x0 of the same amount);
#     it bought LEGACY AERO with USDC (2026-11-04, 11-11) and forwarded it to the Public Goods Fund, which holds it.
# So after the cutover the legacy-keyed reader misses purchases of the new token and every sAERO stake, and a reader
# keyed on the new token alone would take the 1:1 migration for a purchase paid in "a different token".
V3_SEEDS_A_DAY = 24                  # state seeds per window when every family wallet is a Safe (its nonce cannot net out)
V3_DEPOSIT_KINDS = (0, 1, 3)         # sAERO DepositType: CREATE_STAKE_TYPE, INCREASE_STAKE_AMOUNT, REVIVE_STAKE_TYPE
                                     # (IVotingEscrow.sol L28-33; 2 = INCREASE_STAKING_PERIOD moves no AERO)


def _sig_move_blocks(sig, b0: int, b1: int, seed_span: int, max_calls: int = 3000) -> list[int]:
    """Every block in (b0, b1] at which `sig(block)` — any hashable state signature — differs from the block before,
    by bisection (the shape of _base_move_blocks, for a signature read in one Multicall3 per block). Seeded every
    `seed_span` blocks: a change that reverts inside one seed interval is missed unless the signature holds something
    monotonic (a Safe's nonce). Raises past `max_calls` reads; a failed read raises in `sig` (never a value)."""
    seen: dict = {}

    def at(b):
        if b not in seen:
            if len(seen) >= max_calls:
                raise ValueError(f"state bisection stopped after {max_calls} archive reads")
            seen[b] = _retry(lambda: sig(b))
        return seen[b]
    edges = list(range(b0, b1, max(int(seed_span), 1))) + [b1]
    out, stack = [], list(zip(edges[:-1], edges[1:]))[::-1]
    while stack:
        a, b = stack.pop()
        if at(a) == at(b):
            continue
        if b - a <= 1:
            out.append(b)
            continue
        m = (a + b) // 2
        stack += [(m, b), (a, m)]
    return sorted(set(out))


def v3_classify_tx(logs: list, ctx: dict, tx_to: str = "") -> dict:
    """ONE TRANSACTION'S PART IN THE FOUNDATION'S BUYBACK AFTER THE MIGRATION, FROM ITS LOGS (pure; R12).
    ctx: {"aero": {legacy token, new token}, "owners": set, "buyers": set, "lockers": set (wallets whose stakes count
    as locks), "escrows": {legacy VotingEscrow, sAERO}, "saero": sAERO, "migration": the migration contract} — all
    lower-case. Rules (SPEC Round 12):
      * BOTH TOKENS ARE AERO. A purchase is AERO of either token received by a family wallet from outside the family
        in a transaction where that wallet paid out a token that is NEITHER AERO token. AERO from the migration
        contract (the 1:1 conversion) or from an escrow (a withdrawal of the wallet's own stake) is never a purchase,
        and legacy AERO handed to the migration is never a payment.
      * A LOCK is a legacy VotingEscrow Deposit (kinds 0-2) or an sAERO Deposit (createStake, increaseStakeAmount,
        reviveStake) whose provider is a locker and whose value is positive. A veNFT migrated to sAERO is a Deposit
        by the MIGRATION contract — not a locker — so an existing lock that merely migrates is not a new lock; a
        stake moved into a Relay (rebalanceUnderlying) emits no Deposit at all.
      * A BURN (R13, Jake 2026-11-19) is new AERO destroyed out of the sAERO escrow (Transfer escrow -> 0x0:
        VotingEscrow.burnFees -> TOKEN.burn) in a transaction a family wallet executed. "burned" is the part that was
        THE WALLET'S OWN STAKE: what a family wallet routed into the escrow's tokenId-0 accumulator in the SAME
        transaction (VoterPaymentsModule DepositedIntoNFT, caller a family wallet, destinationId 0 — ctx["vpm"]),
        capped at what was destroyed. "burned_other" is the rest — AERO at the accumulator that was not that
        wallet's stake (protocol fees of stake moves, or a stake routed in an earlier transaction): destroyed, but
        not shown to be a purchase, so it is stored apart and never counted as a burned buyback. Without ctx["vpm"]
        nothing can be shown to be the wallet's own stake: all of it reads burned_other.
      * SENT OUT: AERO of either token a family wallet sent to an address outside the family that is neither an
        escrow, the migration contract nor 0x0 — AERO that left the Foundation's wallets other than by being locked.
    Returns {"bought_same_tx", "lock_from_balance", "purchased", "locks": [...], "purchases": [...], "inflows":
    {sender: AERO}, "migrated_liquid", "migrated_locks", "burned", "burned_other", "routed_to_accumulator",
    "sent_out"} — AERO, token units."""
    from eth_utils import keccak                           # noqa: PLC0415
    top = lambda x: "0x" + keccak(text=x).hex().removeprefix("0x")  # noqa: E731
    adr = lambda h: "0x" + h[-40:].lower()  # noqa: E731
    T_XFER = top("Transfer(address,address,uint256)")
    T_DEP_OLD = top("Deposit(address,uint256,uint8,uint256,uint256,uint256)")
    T_DEP_NEW = top("Deposit(address,uint256,uint8,uint128,uint256,uint256)")
    T_LIQ = top("LiquidMigrated(address,address,uint256,uint256)")
    T_NFT = top("VeNFTMigrated(address,address,uint256,uint256,uint256,bool,bool)")
    T_VPM_IN = top("DepositedIntoNFT(address,(uint256,uint128)[],uint256,uint256,uint256)")
    aero, fam = ctx["aero"], ctx["owners"] | ctx["buyers"]
    not_a_seller = fam | ctx["escrows"] | {ctx["migration"], "0x" + "0" * 40}
    out = {"bought_same_tx": 0.0, "lock_from_balance": 0.0, "purchased": 0.0, "locks": [], "purchases": [],
           "inflows": {}, "migrated_liquid": 0.0, "migrated_locks": 0.0, "burned": 0.0, "burned_other": 0.0,
           "routed_to_accumulator": 0.0, "sent_out": 0.0}
    xf = [(lg["address"].lower(), adr(lg["topics"][1]), adr(lg["topics"][2]), int(lg["data"], 16))
          for lg in logs if len(lg.get("topics") or []) == 3 and lg["topics"][0] == T_XFER
          and lg.get("data") not in (None, "0x")]
    for lg in logs:
        tp = lg.get("topics") or []
        a = lg["address"].lower()
        if a == ctx["migration"] and tp and tp[0] == T_LIQ and adr(tp[2]) in fam:
            out["migrated_liquid"] += _words(lg["data"])[1] / 1e18
        elif a == ctx["migration"] and tp and tp[0] == T_NFT and adr(tp[2]) in fam:
            out["migrated_locks"] += _words(lg["data"])[1] / 1e18
    # AERO destroyed out of the escrow in a transaction a family wallet executed (the tokenId-0 accumulator's burn):
    # the wallet's own stake routed to the accumulator in this transaction, and the rest apart (R13)
    vpm = str(ctx.get("vpm") or "").lower()
    for lg in logs:
        tp = lg.get("topics") or []
        if (vpm and lg["address"].lower() == vpm and len(tp) == 3 and tp[0] == T_VPM_IN and adr(tp[1]) in fam
                and int(tp[2], 16) == 0):
            out["routed_to_accumulator"] += _words(lg["data"])[1] / 1e18      # totalIn: the net leg and the fee leg
    if str(tx_to or "").lower() in fam:
        destroyed = sum(v for t, f, to, v in xf if t in aero and f == ctx["saero"] and to == "0x" + "0" * 40) / 1e18
        out["burned"] = min(destroyed, out["routed_to_accumulator"])
        out["burned_other"] = destroyed - out["burned"]
    out["sent_out"] = sum(v for t, f, to, v in xf if t in aero and f in fam and to not in not_a_seller) / 1e18
    for w in sorted(fam):
        ins = [(f, v / 1e18) for t, f, to, v in xf if t in aero and to == w and f not in not_a_seller]
        paid: dict = {}
        for t, f, _to, v in xf:
            if f == w and t not in aero:
                paid[t] = paid.get(t, 0) + v
        left = sum(v for _f, v in ins)                     # AERO from outside still unassigned to a lock of this tx
        locks = []
        for lg in logs:
            tp = lg.get("topics") or []
            a = lg["address"].lower()
            if a not in ctx["escrows"] or len(tp) != 4 or tp[0] not in (T_DEP_OLD, T_DEP_NEW) or adr(tp[1]) != w:
                continue
            kind = int(tp[3], 16)
            val = _words(lg["data"])[0] / 1e18
            ok = kind in (V3_DEPOSIT_KINDS if a == ctx["saero"] else (0, 1, 2))
            if not ok or val <= 0 or w not in ctx["lockers"]:
                continue
            bought = min(val, left) if paid else 0.0
            left -= bought
            out["bought_same_tx"] += bought
            out["lock_from_balance"] += val - bought
            locks.append({"nft": int(tp[2], 16), "owner": w, "amount": val, "bought_same_tx": bought,
                          "escrow": "sAERO" if a == ctx["saero"] else "veAERO", "paid_out": paid})
        out["locks"] += locks
        if left <= 0:
            continue
        if paid:
            out["purchased"] += left
            out["purchases"].append({"owner": w, "aero": left, "paid_out": paid})
        else:
            k = left / sum(v for _f, v in ins)
            for f, v in ins:
                out["inflows"][f] = out["inflows"].get(f, 0.0) + v * k
    return out


def _v3_reader(state: dict | None = None):
    """(AeroV3 reader, migration state) — the Foundation's v3 reads go through fetch/aero_v3's Multicall3 plumbing."""
    import config                                          # noqa: PLC0415
    from fetch.aero_v3 import AeroV3                       # noqa: PLC0415
    from fetch.aero_v3 import _is_revert                    # noqa: PLC0415
    st = state if state is not None else config.aerodrome_migration_state()
    base = AeroV3(state=st)

    def rpc_retry(method, params, tries=4):
        """A refused or rate-limited read is asked again (public endpoints); a revert is the answer, raised at once."""
        for k in range(tries):
            try:
                return base.rpc(method, params)
            except RuntimeError as e:
                if _is_revert(e) or k == tries - 1:
                    raise
                _nap(2 ** k, f"base {method} ({str(e)[:80]})")
    return AeroV3(state=st, rpc=rpc_retry), st


V3_DUST_AERO = 1e-6                  # a principal-price move below this is share-mint rounding, not compounding


def aerodrome_relay_compounding(b0: int, b1: int, owners: list, rdr=None, state: dict | None = None) -> dict:
    """THE NEW SYSTEM'S COMPOUNDING, OWNERS' SHARE, OVER (b0, b1] (R12). A Relay's COMPOUNDER stakes voting rewards
    back into the Relay's sAERO: Relay.compound(amount) -> VotingEscrow.increaseStakeAmount(net) and totalBacking += net,
    with event Compounded(net) (RelayBase.sol L527-546, RelayRewardsLib.compound L173-198, verified source of
    0x3de62ff7…) — the equivalent of the legacy AutoCompounder. It is the ONLY write that raises totalBacking without
    minting principal (the others: the seed at initialize, processDeposits and processWithdrawals, which move backing
    and principal supply together at the current price), so it is the only thing that moves the principal's price
    totalBacking / supply. READ FROM STATE, no receipts: for every Relay in which an owner holds principal,
        owners' compounding = their principal x (price at the end - price at the start)
    over each stretch in which their principal is constant — the window whole when it did not change, else split at
    the blocks it changed (bisected). Others' deposits and exits, however many, cost no read. A move below
    V3_DUST_AERO is share-mint rounding and reads 0; a FALL beyond it has no cause in the source and raises.
    {"compounded_owner": AERO, "compounders": {relay: AERO}, "relays": n held} — raises on an unread state."""
    if rdr is None:
        rdr, state = _v3_reader(state)
    labels = {o.lower(): o for o in owners}
    s0 = rdr.locked_read(labels, AERO_VE.lower(), b0, state, allow_no_factory=True)["relay_state"]
    s1 = rdr.locked_read(labels, AERO_VE.lower(), b1, state, allow_no_factory=True)["relay_state"]
    out = {"compounded_owner": 0.0, "compounders": {}, "relays": 0}
    for r in sorted(set(s0) | set(s1)):
        a, b = s0.get(r), s1.get(r)
        if not any((x or {}).get("shares", {}).get(o) for x in (a, b) for o in labels):
            continue
        out["relays"] += 1
        if a is not None and b is not None and (a["backing"], a["supply"]) == (b["backing"], b["supply"]):
            continue                                       # nothing moved in this Relay at all
        pt = (b or a)["pt"]

        def at(blk, r=r, pt=pt):
            """(owners' principal, totalBacking, principal supply) at a block; a Relay not yet deployed reads 0s."""
            got = rdr.multi_try([(r, "totalBacking", ()), (pt, "totalSupply", ())]
                                + [(pt, "balanceOf", (o,)) for o in labels], blk)
            v = [int(x, 16) if x else 0 for x in got]
            return sum(v[2:]), v[0], v[1]
        cuts = _sig_move_blocks(lambda blk: at(blk)[0], b0, b1, max((b1 - b0) // V3_SEEDS_A_DAY, 1))
        gained = 0
        for lo, hi in zip([b0] + cuts, [c - 1 for c in cuts] + [b1]):
            if hi <= lo:
                continue
            (mine, back_lo, sup_lo), (_m, back_hi, sup_hi) = at(lo), at(hi)
            if mine and sup_lo and sup_hi:
                gained += mine * back_hi // sup_hi - mine * back_lo // sup_lo
        amt = gained / 1e18
        if amt < -V3_DUST_AERO:
            raise ValueError(f"Relay {r[:10]}…: the principal's price FELL over blocks {b0:,}..{b1:,} "
                             f"({amt:,.6f} AERO on the owners' principal) — nothing in the source lowers it")
        if amt > V3_DUST_AERO:
            out["compounded_owner"] += amt
            out["compounders"][r] = out["compounders"].get(r, 0.0) + amt
    return out


def aerodrome_foundation_liquid(block, owners: list | None = None, state: dict | None = None) -> dict:
    """THE AERO THE FOUNDATION'S WALLETS HOLD LIQUID AT `block` (R13, Jake 2026-11-19: a purchase counts "while
    held") — balanceOf on the legacy AERO token and, where the migration state names one, the new token (1:1), for the
    owners and the declared buyer wallets, in one Multicall3. {"liquid": AERO, "buyer_liquid": AERO (the buyer
    wallets' part), "by": {wallet: AERO}, "block": n} or {"error": why} — an unread balance is an error, never 0."""
    import config                                          # noqa: PLC0415
    fb = config.PROJECT_BY_NAME["Aerodrome"]["foundation_buyback"]
    st = state if state is not None else config.aerodrome_migration_state()
    owners = [o.lower() for o in (owners or list(fb["owners"]))]
    buyers = [b.lower() for b in (fb.get("buyer_wallets") or {})]
    fam = owners + [b for b in buyers if b not in owners]
    legacy = config.PROJECT_BY_NAME["Aerodrome"]["contracts"]["token"]
    legacy = (legacy["address"] if isinstance(legacy, dict) else legacy).lower()
    new = str((st.get("addresses") or {}).get("token") or "").lower()
    blk = block if isinstance(block, str) else hex(int(block))
    # THE NEW TOKEN IS ASKED ONLY WHERE IT EXISTS: before its deploy block (aero_migration.json deploy_block) there is
    # no contract to hold a balance in — a call there returns nothing, which would read as "unread"
    born = st.get("deploy_block")
    if new and born and blk.startswith("0x") and int(blk, 16) < int(born):
        new = ""
    toks = [legacy] + ([new] if new else [])
    try:
        got = _retry(lambda: _batch_eth_calls(
            "base", [(t, _selx("balanceOf(address)") + _word(int(w, 16))) for w in fam for t in toks], block=blk))
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {str(e)[:300]}"}
    if any(x is None for x in got):
        return {"error": f"the Foundation wallets' AERO balances unread at block {block}"}
    # a token with no code yet (the new token before its deploy) answers "0x": no balance exists there, a measured 0
    vals = [int(x, 16) if x not in ("0x", "") else 0 for x in got]
    by = {w: sum(vals[i * len(toks):(i + 1) * len(toks)]) / 1e18 for i, w in enumerate(fam)}
    return {"liquid": sum(by.values()), "buyer_liquid": sum(v for w, v in by.items() if w in set(buyers)), "by": by,
            "block": int(blk, 16) if blk.startswith("0x") else blk}


def aerodrome_buyback_window_v3(b0: int, b1: int, owners: list | None = None, say=print, state: dict | None = None,
                                legacy_reader=None, relay_reader=None, parts=("legacy", "v3", "relay"),
                                liquid_reader=None) -> dict:
    """THE FOUNDATION'S BUYBACK OVER BLOCKS (b0, b1] AFTER THE AERO MIGRATION — the agreed basis (Jake 2026-10-11, B)
    read across both systems (R12, Jake 2026-11-19; the declared handover of the window metrics at 2026-10-22):
      legacy escrow   locks by the owners and the managed veNFTs' compounding / rebase, from aerodrome_buyback_window
                      (its own purchases read switched off);
      both tokens     purchases, sAERO stakes and what is NOT a purchase (the 1:1 migration, escrow withdrawals), by
                      v3_classify_tx on the receipts of every block at which a family wallet's state moved — ONE
                      Multicall3 a block: its legacy and new AERO balances, its Safe nonce, its veNFT and sAERO counts;
      Relays          compounding, owners' share, from the principal's price (aerodrome_relay_compounding).
    The lockers are the owners AND the declared buyer wallets (config foundation_buyback.migration.lockers): the
    buyer Safe staked what it bought itself (2026-10-28, 10-30) before the stake was burned.
    R13 (Jake 2026-11-19): "burned" is the wallets' own stake burned (v3_classify_tx), "burned_other" what else a
    family wallet destroyed out of the escrow, "sent_out" AERO that left the family, and "liquid" / "buyer_liquid" the
    wallets' liquid AERO at b1 (aerodrome_foundation_liquid). `parts` names which reads run: ("v3",) alone is the
    receipts read of the family's own transactions — what the seed uses to add the burn to a day whose window is
    already stored (the legacy escrow and the Relays are not asked again, and their keys are then absent).
    Returns the legacy reader's keys plus "migrated_liquid", "migrated_locks", "burned", "burned_other", "sent_out",
    "liquid", "buyer_liquid"; "error" set = nothing usable."""
    import config                                          # noqa: PLC0415
    fb = config.PROJECT_BY_NAME["Aerodrome"]["foundation_buyback"]
    st = state if state is not None else config.aerodrome_migration_state()
    adrs = {k: str(v).lower() for k, v in (st.get("addresses") or {}).items()}
    owners = [o.lower() for o in (owners or list(fb["owners"]))]
    buyers = [b.lower() for b in (fb.get("buyer_wallets") or {})]
    fam = owners + [b for b in buyers if b not in owners]
    legacy = config.PROJECT_BY_NAME["Aerodrome"]["contracts"]["token"]
    legacy = (legacy["address"] if isinstance(legacy, dict) else legacy).lower()
    if not all(adrs.get(k) for k in ("token", "voting_escrow", "migration")):
        return {"error": "aero_migration.json names no new token / voting_escrow / migration — the v3 window cannot be read"}
    new, saero, mig = adrs["token"], adrs["voting_escrow"], adrs["migration"]
    lockers = set(owners) | (set(buyers) if "buyers" in str((fb.get("migration") or {}).get("lockers", "")) else set())
    ctx = {"aero": {legacy, new}, "owners": set(owners), "buyers": set(buyers), "lockers": lockers,
           "escrows": {AERO_VE.lower(), saero}, "saero": saero, "migration": mig,
           "vpm": str(((fb.get("burn_leg") or {}).get("voter_payments_module")) or "").lower()}
    if "legacy" in parts:
        out = (legacy_reader or aerodrome_buyback_window)(b0, b1, owners=owners, say=say,
                                                          parts=("locks", "compounded"), also_aero=(new,))
        if out.get("error"):
            out["error"] = f"legacy escrow part: {out['error']}"
            return out
    else:
        out = {"bought_same_tx": 0.0, "lock_from_balance": 0.0, "purchased": 0.0, "locks": [], "purchases": [],
               "inflows": {}, "compounders": {}, "error": None}
    out.update({"migrated_liquid": 0.0, "migrated_locks": 0.0, "burned": 0.0, "burned_other": 0.0, "sent_out": 0.0,
                "basis": "v3", "parts": tuple(parts)})
    try:
        safes = {w: _is_safe(w) for w in fam}
        sel_bal, sel_nonce = _selx("balanceOf(address)"), _selx("nonce()")

        def sig(b):
            calls = []
            for w in fam:
                calls += [(legacy, sel_bal + _word(int(w, 16))), (new, sel_bal + _word(int(w, 16))),
                          (AERO_VE, sel_bal + _word(int(w, 16))), (saero, sel_bal + _word(int(w, 16)))]
                if safes[w]:
                    calls.append((w, sel_nonce))
            got = _batch_eth_calls("base", calls, block=hex(b))
            if any(x is None for x in got):
                raise ValueError(f"the Foundation wallets' state unread at block {b}")
            return tuple(int(x, 16) for x in got)
        span = max((b1 - b0) // V3_SEEDS_A_DAY, 1) if all(safes.values()) else 3600
        seen_tx = {lk["tx"] for lk in out["locks"]}
        for blk in _sig_move_blocks(sig, b0, b1, span):
            for rc in _retry(lambda: _block_receipts("base", blk)):
                tx = rc.get("transactionHash")
                got = v3_classify_tx(rc.get("logs") or [], ctx, tx_to=rc.get("to") or "")
                for lk in got["locks"]:
                    if lk["escrow"] == "veAERO" and tx in seen_tx:
                        # counted by the legacy part (its own bisection): take its figures, not both
                        got["bought_same_tx"] -= lk["bought_same_tx"]
                        got["lock_from_balance"] -= lk["amount"] - lk["bought_same_tx"]
                        continue
                    out["locks"].append({**lk, "block": blk, "tx": tx})
                for pu in got["purchases"]:
                    out["purchases"].append({**pu, "block": blk, "tx": tx})
                for k in ("bought_same_tx", "lock_from_balance", "purchased", "migrated_liquid", "migrated_locks",
                          "burned", "burned_other", "sent_out"):
                    out[k] += got[k]
                if got["burned"] or got["burned_other"]:
                    out.setdefault("burns", []).append({"block": blk, "tx": tx, "burned": got["burned"],
                                                        "burned_other": got["burned_other"]})
                for f, v in got["inflows"].items():
                    out["inflows"][f] = out["inflows"].get(f, 0.0) + v
        if "relay" in parts:
            rel = (relay_reader or aerodrome_relay_compounding)(b0, b1, owners, state=st)
            out["compounded_owner"] += rel["compounded_owner"]
            for r, v in rel["compounders"].items():
                out["compounders"][r] = out["compounders"].get(r, 0.0) + v
            out["relays"] = rel.get("relays", 0)
        liq = (liquid_reader or aerodrome_foundation_liquid)(b1, owners=owners, state=st)
        if liq.get("error"):
            raise ValueError(f"liquid balances at the window's end: {liq['error']}")
        out["liquid"], out["buyer_liquid"] = liq["liquid"], liq["buyer_liquid"]
    except Exception as e:  # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {str(e)[:300]}"
    return out


def aerodrome_foundation_locks_v3(owners: list, block: str = "latest", state: dict | None = None, rdr=None,
                                  legacy_reader=None) -> dict:
    """THE AERO THE FOUNDATION'S BUYBACK WALLETS HOLD LOCKED AFTER THE MIGRATION, AT `block` (R12): the legacy locks
    still held (aerodrome_foundation_locks: normal locks + managed weights, and the legacy rebase claimable) + the
    wallets' sAERO staked amounts + their Relay principal x totalBacking / principal supply + pending Relay deposits
    — the three v3 legs read by fetch/aero_v3.AeroV3.locked_read, the code behind filing_managed_lock_tokens, at the
    SAME block. The legacy read is taken whole (it counts normal locks too; locked_read's own legacy leg, managed
    weights only, is not added). Returns aerodrome_foundation_locks' keys plus "legacy", "direct", "relay",
    "pending", "block", or {"error": why} — a leg that cannot be read is an error, never 0."""
    try:
        if rdr is None:
            rdr, state = _v3_reader(state)
        blk = int(block, 16) if isinstance(block, str) and block.startswith("0x") else (
            int(block) if not isinstance(block, str) else int(rdr.rpc("eth_blockNumber", []), 16))
        out = (legacy_reader or aerodrome_foundation_locks)(list(owners), block=hex(blk))
        if out.get("error"):
            return {"error": f"legacy escrow: {out['error']}"}
        labels = {o.lower(): o for o in owners}
        g = rdr.locked_read(labels, AERO_VE.lower(), blk, state, allow_no_factory=True)
    except Exception as e:  # noqa: BLE001 — unknown, never 0
        return {"error": f"{type(e).__name__}: {str(e)[:300]}"}
    out.update({"legacy": out["locked"], "direct": 0.0, "relay": 0.0, "pending": 0.0, "block": blk,
                "sAERO": len(g["new_ids"]), "relays": len(g["relays"])})
    for o, v in g["by"].items():
        d, r, pn = v[1] / 1e18, v[2] / 1e18, v[3] / 1e18
        out["direct"] += d
        out["relay"] += r
        out["pending"] += pn
        out["by_owner"][labels[o]] = out["by_owner"].get(labels[o], 0.0) + d + r + pn
    out["locked"] = out["legacy"] + out["direct"] + out["relay"] + out["pending"]
    return out


def aerodrome_foundation_locks(owners: list, block: str = "latest") -> dict:
    """THE AERO THE FOUNDATION'S BUYBACK WALLETS HAVE LOCKED, AT `block` (external audit 2026-10-09, item 1: the PGF
    "acquired and max-locked" AERO; Base logs are paid, so the buy-and-lock is read from STATE). For every veNFT the
    owners hold (VotingEscrow balanceOf -> ownerToNFTokenIdList, contracts@1ba30815): escrowType NORMAL -> locked(id)
    .amount, plus RewardsDistributor.claimable(id) apart (a rebase claim moves claimable into locked); LOCKED (deposited
    into a managed veNFT) -> weights(id, idToManaged(id)) — the principal, which rebases do not change; MANAGED veNFTs
    the owners themselves hold are NOT counted (their locked amount compounds rebases, and their principal is the
    depositors' weights). Returns {"locked": AERO, "claimable": AERO, "nfts": n, "by_owner": {...}, "owned_managed": n}
    or {"error": why}."""
    sel_bal, sel_type, sel_mgd, sel_w = (_selx("balanceOf(address)"), _selx("escrowType(uint256)"),
                                         _selx("idToManaged(uint256)"), _selx("weights(uint256,uint256)"))
    sel_claim = _selx("claimable(uint256)")
    ns = _batch_eth_calls("base", [(AERO_VE, sel_bal + _word(int(o, 16))) for o in owners], block=block)
    if any(x is None for x in ns):
        return {"error": f"VotingEscrow.balanceOf unreadable at block {block}"}
    pairs = [(o, i) for o, x in zip(owners, ns) for i in range(int(x, 16))]
    tids = _batch_eth_calls("base", [(AERO_VE, SEL_OWNER_TOKEN + _word(int(o, 16)) + _word(i)) for o, i in pairs],
                            block=block)
    if any(x is None for x in tids):
        return {"error": f"ownerToNFTokenIdList unreadable at block {block}"}
    ids = [int(x, 16) for x in tids]
    types = _batch_eth_calls("base", [(AERO_VE, sel_type + _word(t)) for t in ids], block=block)
    locks = _batch_eth_calls("base", [(AERO_VE, SEL_LOCKED + _word(t)) for t in ids], block=block)
    mgds = _batch_eth_calls("base", [(AERO_VE, sel_mgd + _word(t)) for t in ids], block=block)
    claims = _batch_eth_calls("base", [(AERO_REWARDS_DISTRIBUTOR, sel_claim + _word(t)) for t in ids], block=block)
    w_calls = [(AERO_VE, sel_w + _word(t) + _word(int(m or "0x0", 16))) for t, m in zip(ids, mgds)]
    weights = _batch_eth_calls("base", w_calls, block=block)
    out = {"locked": 0.0, "claimable": 0.0, "nfts": len(ids), "owned_managed": 0, "by_owner": {o: 0.0 for o in owners}}
    for (o, _i), t, ty, lk, w, cl in zip(pairs, ids, types, locks, weights, claims):
        kind = int(ty or "0x0", 16)
        if kind == 2:                                     # MANAGED: compounds rebases; principal = depositors' weights
            out["owned_managed"] += 1
            continue
        if kind == 1:                                     # LOCKED into a managed veNFT: the deposited principal
            amt = int(w or "0x0", 16) / 1e18
        else:                                             # NORMAL: the lock's amount (int128, first word)
            if not lk or len(lk) < 66:
                return {"error": f"locked({t}) unreadable at block {block}"}
            raw = int(lk[2:66], 16)
            amt = (raw - (1 << 256) if raw >= 1 << 255 else raw) / 1e18
            out["claimable"] += int(cl or "0x0", 16) / 1e18
        out["locked"] += amt
        out["by_owner"][o] += amt
    return out


def aerodrome_managed_deposits(owners: list, block: str = "latest", escrow: str = AERO_VE) -> dict:
    """The AERO `owners` deposited into MANAGED veNFTs at `block` — fetch/ve_managed.deposits() batched through
    Multicall3 (balanceOf -> ownerToNFTokenIdList -> idToManaged -> weights(id, managed id) for every id in a managed
    veNFT). One read per round, so a past day costs four eth_calls: the history of filing_managed_lock_tokens (Jake
    2026-10-12, Phase 1 review item 2 — Aerodrome's circulating restated on the on-chain basis). {"total": AERO,
    "by_owner": {...}, "nfts": n, "in_managed": n} or {"error": why}."""
    sel_bal, sel_mgd, sel_w = _selx("balanceOf(address)"), _selx("idToManaged(uint256)"), _selx("weights(uint256,uint256)")
    ns = _batch_eth_calls("base", [(escrow, sel_bal + _word(int(o, 16))) for o in owners], block=block)
    if any(x is None for x in ns):
        return {"error": f"VotingEscrow.balanceOf unreadable at block {block}"}
    pairs = [(o, i) for o, x in zip(owners, ns) for i in range(int(x, 16))]
    tids = _batch_eth_calls("base", [(escrow, SEL_OWNER_TOKEN + _word(int(o, 16)) + _word(i)) for o, i in pairs],
                            block=block)
    if any(x is None for x in tids):
        return {"error": f"ownerToNFTokenIdList unreadable at block {block}"}
    ids = [int(x, 16) for x in tids]
    mgds = _batch_eth_calls("base", [(escrow, sel_mgd + _word(t)) for t in ids], block=block)
    if any(x is None for x in mgds):
        return {"error": f"idToManaged unreadable at block {block}"}
    held = [(o, t, int(m, 16)) for (o, _i), t, m in zip(pairs, ids, mgds) if int(m, 16)]
    ws = _batch_eth_calls("base", [(escrow, sel_w + _word(t) + _word(m)) for _o, t, m in held], block=block)
    if any(x is None for x in ws):
        return {"error": f"weights unreadable at block {block}"}
    out = {"total": 0.0, "by_owner": {o: 0.0 for o in owners}, "nfts": len(ids), "in_managed": len(held)}
    for (o, _t, _m), w in zip(held, ws):
        out["total"] += int(w, 16) / 1e18
        out["by_owner"][o] += int(w, 16) / 1e18
    return out


def _ve_locks(owner: str) -> tuple:
    """(n locks, AERO locked, of which permanent) owned by `owner` in veAERO: balanceOf -> ownerToNFTokenIdList ->
    locked(id) = (int128 amount, uint256 end, bool isPermanent) (IVotingEscrow.sol L10-14, L268, L344)."""
    n = _bal(AERO_VE, owner, "base") or 0
    tot = perm = 0.0
    for i in range(int(n)):
        tid = _uint(AERO_VE, SEL_OWNER_TOKEN + owner.lower()[2:].rjust(64, "0") + hex(i)[2:].rjust(64, "0"), "base")
        if tid is None:
            continue
        w, _ = eth_call(AERO_VE, SEL_LOCKED + hex(tid)[2:].rjust(64, "0"), chain="base")
        if not w or len(w) < 2 + 64 * 3:
            continue
        amt = int(w[2:66], 16)
        amt = amt - (1 << 256) if amt >= 1 << 255 else amt
        tot += amt / 1e18
        perm += amt / 1e18 if int(w[130:194], 16) else 0.0
    return int(n), tot, perm


def aerodrome_filing_wallets():
    """Each filing wallet's liquid AERO and the veAERO locks it OWNS; Aerodrome's on-chain circulating under our
    convention (total - the filing wallets' liquid + locked - the airdrop distributor's AERO) and the like-for-like
    with CoinGecko: CoinGecko excludes ve locks, so CoinGecko + every veAERO lock - the filing wallets' locks should
    equal ours if CoinGecko's other exclusions are the filing wallets' liquid AERO. Reads only."""
    import sqlite3                                         # noqa: PLC0415
    import config                                          # noqa: PLC0415
    head("AERODROME — the Blockworks filing's wallets: liquid AERO and veAERO locks owned")
    token = config.PROJECT_BY_NAME["Aerodrome"]["contracts"]["token"]["address"]
    liq = lock = perm = 0.0
    for a, label in AERO_FILING_WALLETS.items():
        b = (_bal(token, a, "base") or 0) / 1e18
        n, t, p = _ve_locks(a)
        liq, lock, perm = liq + b, lock + t, perm + p
        print(f"  {a}  {label:<38} liquid {b:>16,.0f}  ve locks {n:>4} = {t:>16,.0f} AERO (permanent {p:,.0f})")
    drop = (_bal(token, "0xE4c69af018B2EA9e575026c0472B6531A2bC382F", "base") or 0) / 1e18
    total = (_uint(token, "0x18160ddd", "base") or 0) / 1e18
    ve_total = (_uint(AERO_VE, SEL_SUPPLY, "base") or 0) / 1e18
    ours = total - liq - lock - drop
    print(f"\n  AERO total supply {total:,.0f}; every veAERO lock (supply()) {ve_total:,.0f}")
    print(f"  filing wallets: liquid {liq:,.0f} + locked {lock:,.0f} (permanent {perm:,.0f}); airdrop distributor {drop:,.0f}")
    print(f"  ON-CHAIN CIRCULATING (our convention) = {ours:,.0f}")
    try:
        cg = sqlite3.connect("metrics.db").execute(
            "SELECT value, date FROM metrics WHERE project='Aerodrome' AND metric='circulating_supply' "
            "ORDER BY date DESC LIMIT 1").fetchone()
    except Exception as e:  # noqa: BLE001
        cg = None
        print(f"  metrics.db unreadable — {e}")
    if cg:
        lfl = cg[0] + ve_total - lock
        print(f"  CoinGecko {cg[0]:,.0f} ({cg[1][:10]}); like-for-like = CoinGecko + every lock - the filing's locks = "
              f"{lfl:,.0f} vs ours {ours:,.0f} ({(ours / lfl - 1) * 100:+.2f}%)")
    print("  PASTE BACK the section: the locks are wired as a per-owner read and the on-chain figure is compared\n"
          "  like-for-like on Credibility.")


def blockworks_wallet_balances():
    """Every address in each cached Blockworks filing (.cache/blockworks, from blockworks_filings — no requests to
    Blockworks), with the project token's balance at it, contract or not, and whether config already subtracts it.
    The check before wiring a filing address: only addresses that HOLD tokens matter."""
    import config                                          # noqa: PLC0415
    head("BLOCKWORKS — the filings' addresses: what each holds of the project's token")
    if not os.path.isdir(BLOCKWORKS_CACHE):
        print(f"  no {BLOCKWORKS_CACHE}/ — run blockworks_filings first")
        return
    for proj, ticker in BLOCKWORKS_TICKERS.items():
        path = os.path.join(BLOCKWORKS_CACHE, f"list-{ticker}.json")
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            listing = json.load(fh)
        fids = [f.get("filing_id") for d in listing.get("data") or [] for f in d.get("filings") or []]
        p = config.PROJECT_BY_NAME[proj]
        tok = next((c for c in p.get("contracts", {}).values() if c["kind"] == "erc20_total_supply"), None)
        wired = {c["address"].lower(): k for k, c in p.get("contracts", {}).items()}
        for fid in fids:
            fp = os.path.join(BLOCKWORKS_CACHE, f"{fid}.json")
            if not os.path.exists(fp):
                continue
            with open(fp, encoding="utf-8") as fh:
                addrs = _blockworks_addresses(json.load(fh))
            print(f"\n  {proj} ({fid}): {len(addrs)} address(es); token "
                  + (f"{tok['address']} on {tok['chain']}" if tok else "NOT ON FILE"))
            for _sec, label, a, ctx in addrs:
                if not a.startswith("0x") or tok is None:
                    print(f"    {a}  (not EVM or no token on file)  {label[:40]}")
                    continue
                b = _bal(tok["address"], a, tok["chain"])
                print(f"    {a}  {('%16s' % f'{b / 1e18:,.0f}') if b is not None else 'UNREACHABLE':>16}  "
                      f"{_code(a, tok['chain']):<8} {('WIRED ' + wired[a.lower()]) if a.lower() in wired else 'not wired'}"
                      f"  {label[:40]}  {ctx[:60]}")
    print("\n  PASTE BACK: an address holding tokens and labelled unissued / treasury / team is wired as non-circulating.")


# ===== SKY — BLOCK ANALITICA'S ENDPOINTS: WHAT THEY RETURN (Jake, 2026-10-07). =====
# The accounting API (sky.data.blockanalitica.com/v1/accounting/...) has no public documentation we could find — no
# schema, no category names — so nothing is wired from it until its shape is read. The info-sky endpoints below are
# used in public code (jetstreamgg/tarmac @5b650e1b apps/webapp/src/hooks; DefiLlama fees/makerdao.ts @7bffe3f3).
# robots.txt is checked first for every host; one GET per path.
SKY_BA_PATHS = (
    "https://sky.data.blockanalitica.com/v1/accounting/profit-and-loss/",
    "https://sky.data.blockanalitica.com/v1/accounting/profit-and-loss/history/",
    "https://sky.data.blockanalitica.com/v1/accounting/cash-flow/",
    "https://sky.data.blockanalitica.com/v1/accounting/cash-flow/history/",
    "https://sky.data.blockanalitica.com/v1/accounting/cash-flow/items/",
    "https://sky.data.blockanalitica.com/v1/accounting/balance-sheet/",
    "https://info-sky.blockanalitica.com/api/v1/farms/0xb44c2fb4181d7cb06bdff34a46fdfe4a259b40fc/historic/?p_size=5",
    "https://info-sky.blockanalitica.com/api/v1/farms/0x38e4254bd82ed5ee97cd1c4278faae748d998865/historic/?p_size=5",
    "https://info-sky.blockanalitica.com/api/v1/overall/",
    "https://info-sky.blockanalitica.com/buyback/historic/?days_ago=30&format=json",
)


def sky_ba_endpoints():
    from fetch.scrape import robots_verdict                # noqa: PLC0415
    head("SKY — Block Analitica endpoints: robots.txt, then each path's shape (keys, first rows)")
    for url in SKY_BA_PATHS:
        ok, why = robots_verdict(url)
        print(f"\n  {url}\n    robots: {'ALLOWED' if ok else 'DISALLOWED'} — {why}")
        if not ok:
            continue
        try:
            r = requests.get(url, headers=_ua(), timeout=TIMEOUT)
            print(f"    HTTP {r.status_code}, {len(r.content):,} bytes, {r.headers.get('content-type', '?')}")
            j = r.json()
            body = j.get("data", j) if isinstance(j, dict) else j
            rows = body.get("results", body) if isinstance(body, dict) else body
            if isinstance(rows, list):
                print(f"    {len(rows)} row(s); keys of the first: {sorted(rows[0]) if rows and isinstance(rows[0], dict) else '-'}")
                for row in rows[:3]:
                    print(f"      {json.dumps(row)[:300]}")
            else:
                print(f"    keys: {sorted(rows)[:40] if isinstance(rows, dict) else type(rows).__name__}")
                print(f"      {json.dumps(rows)[:600]}")
        except Exception as e:  # noqa: BLE001
            print(f"    FAILED — {type(e).__name__}: {str(e)[:200]}")
    print("\n  WANTED: monthly Net Protocol Surplus; the cash-flow category for buyback spending (its exact name);")
    print("  staking-reward lines; per-farm apr / total_staked. Nothing was stored. PASTE BACK the section.")


def geod_residual(days: int = 180):
    """GEODNET's Solana side (Jake, 2026-10-07): Solana supply and largest accounts (with owners) through
    SOLANA_RPC_URL (Jake's Alchemy app; the public RPC 429s), the Polygon bridge custody (Wormhole NTT manager
    0x2006B446…, LOCKING) and the shared executor helper 0x6762157b… (should hold ~0), then circulating without
    double counting:
        (Polygon total - Polygon exclusions - bridge custody) + (Solana supply - Solana exclusions)
      = our on-chain set - custody + Solana supply - Solana exclusions
    (our set already subtracts the Solana burn account, which sits inside Solana supply). No GEODNET-controlled
    Solana wallet is named in its docs or GIPs, so Solana exclusions are 0 until one is; the largest accounts are
    listed for that. Reported against Blockworks' 462M. Nothing is stored."""
    import config                                          # noqa: PLC0415
    head("GEODNET — the Solana side: supply, largest accounts, bridge custody, circulating without double counting")
    custody = config.CIRCULATING_ONCHAIN["GEODNET"]["bridge_custody"]
    sup_v, big, used = None, [], None
    for url in config.solana_rpc_endpoints():
        try:
            sup = (rpc(url, "getTokenSupply", [GEODNET_SOL_MINT]).get("result") or {}).get("value") or {}
            sup_v = float(sup.get("uiAmountString") or sup.get("uiAmount") or 0) or None
            big = (rpc(url, "getTokenLargestAccounts", [GEODNET_SOL_MINT]).get("result") or {}).get("value") or []
            used = url
            break
        except Exception as e:  # noqa: BLE001
            print(f"  Solana RPC {urlparse(url).netloc}: {str(e)[:120]}")
    if used:
        print(f"  Solana mint {GEODNET_SOL_MINT}: supply {sup_v:,.2f} GEOD  (via {urlparse(used).netloc})")
    else:
        print("  Solana UNREACHABLE on every endpoint — set SOLANA_RPC_URL (Alchemy) in .env")
    if big:
        print(f"\n  {'token account':<46} {'GEOD':>16}  owner (wallet / program)")
        for a in big:
            owner = "?"
            try:
                v = (rpc(used, "getAccountInfo", [a["address"], {"encoding": "jsonParsed"}]).get("result") or {}).get("value")
                owner = ((((v or {}).get("data") or {}).get("parsed") or {}).get("info") or {}).get("owner") or "?"
            except Exception:  # noqa: BLE001
                pass
            mark = "  <- the burn account (already out of our set)" if a["address"] == GEODNET_SOL_BURN_ACCOUNT else ""
            print(f"  {a['address']:<46} {float(a.get('uiAmount') or 0):>16,.0f}  {owner}{mark}")
        print("  READING IT: an account is a Solana EXCLUSION only once GEODNET's docs or a GIP name its owner (mining")
        print("  distribution, GIP-3 / GIP-7 pools, foundation). Exchange and AMM accounts circulate.")
    cust = _bal(GEOD_POLYGON, custody["address"], "polygon")
    helper = next(iter(custody["not_custody"]))
    hel = _bal(GEOD_POLYGON, helper, "polygon")
    cust_v = None if cust is None else cust / 1e18
    print(f"\n  Polygon bridge custody {custody['address']} (NTT manager, LOCKING): "
          f"{'UNREADABLE' if cust_v is None else f'{cust_v:,.0f} GEOD'}")
    print(f"  shared executor helper {helper}: {'UNREADABLE' if hel is None else f'{hel / 1e18:,.0f} GEOD'} "
          f"(a pass-through; expected ~0 — never added to the custody)")
    if cust_v is not None and sup_v:
        print(f"  custody - Solana supply = {cust_v - sup_v:+,.0f} GEOD (>= 0 expected: SPL burns on Solana lower "
              f"supply, not custody)")
    ours = None
    try:
        import store as store_mod                          # noqa: PLC0415
        from fetch import circulating as circ_mod          # noqa: PLC0415
        st = store_mod.Store(store_mod.DB_PATH)
        try:
            h = st.load_long()
        finally:
            st.close()
        # R17: the reconciliation is made on the wallet set the filing lists (the like-for-like figure, rule=False);
        # under the rule those wallets are in circulating (geod_rule_read prints that figure)
        sr = circ_mod.series(h[h["project"] == "GEODNET"], "GEODNET", rule=False)
        ours = (sr.index[-1], float(sr.iloc[-1])) if len(sr) else None
    except Exception as e:  # noqa: BLE001
        print(f"  (our on-chain set not read from metrics.db: {type(e).__name__}: {str(e)[:100]})")
    if ours and cust_v is not None and sup_v:
        circ = ours[1] - cust_v + sup_v
        print(f"\n  OUR SET ({ours[0].date()}): {ours[1]:,.0f}  - custody {cust_v:,.0f}  + Solana supply {sup_v:,.0f}"
              f"  - Solana exclusions 0 (none named)\n  = CIRCULATING {circ:,.0f} GEOD vs Blockworks' 462,000,000 "
              f"({circ / 462e6 - 1:+.1%})")
    else:
        print("\n  circulating not computed — needs our set (metrics.db), the custody read and the Solana supply")
    print("  Nothing was stored. PASTE BACK the section.")


# ===== SKY lsSKY REWARDS: EVERY RELEASE, AGAINST THE STREAM ACTIVE THAT DAY (Jake's run 2026-10-07). =====
# The measured release (189.1M over Q0) was 2.6x the declared streams as they stood (73.2M). This lists every SKY
# transfer REWARDS_DIST_LSSKY_SKY -> REWARDS_LSSKY_SKY: date, size, tx, and the vest stream config says was paying
# (issuance_schedule, rebuilt from every reset spell on 2026-10-07), plus each release's size in DAYS of that
# stream — a weekly distribute() should read ~7 days; a lump far above it would be a top-up or a migration.
def sky_lssky_releases(days: int = 120):
    import config                                          # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    head(f"SKY lsSKY rewards — every distributor -> farm transfer, last {days} days, vs the declared stream")
    sky, dist, farm = ("0x56072C95FAA701256059aa122697B133aDEd9279", "0x675671A8756dDb69F7254AFB030865388Ef699Ee",
                       "0xB44C2Fb4181D7Cb06bdFf34A46FdFe4a259B40Fc")
    head_hex, _url = eth_block_number()
    if not head_hex:
        print("  UNREACHABLE — no Ethereum RPC answered eth_blockNumber.")
        return
    from_block = int(head_hex, 16) - days * 7_200
    logs, detail = explorer_logs(1, sky, [TRANSFER_TOPIC, _pad(dist), _pad(farm)], from_block)
    if logs is None:
        print(f"  UNAVAILABLE — {detail}")
        return
    print(f"  {detail}")
    steps = sorted(config.PROJECT_BY_NAME["Sky"]["issuance_schedule"]["steps"], key=lambda s: s["from"])

    def rate_on(d):
        r = None
        for s in steps:
            if d >= pd.Timestamp(s["from"]) and (not s.get("until") or d <= pd.Timestamp(s["until"])):
                r = s
        return r
    total, rows = 0.0, []
    for lg in sorted(logs, key=lambda e: int(e["blockNumber"])):
        d = pd.Timestamp(int(lg["timeStamp"]), unit="s")
        v = _hexint(lg["data"]) / 1e18
        st = rate_on(d.normalize())
        per = st["tokens_per_day"] if st else None
        rows.append((d, v, per, st["from"] if st else "-", lg.get("transactionHash", "")))
        total += v
    print(f"\n  {'when (UTC)':<20} {'SKY released':>16} {'stream from':>12} {'= days of it':>13}  tx")
    for d, v, per, frm, tx in rows:
        print(f"  {str(d)[:19]:<20} {v:>16,.0f} {frm:>12} {('%.1f' % (v / per)) if per else '-':>13}  {tx[:18]}")
    lo = pd.Timestamp.now("UTC").tz_localize(None).normalize() - pd.Timedelta(days=90)
    q0 = sum(v for d, v, *_ in rows if d >= lo)
    print(f"\n  {len(rows)} release(s), {total:,.0f} SKY over {days} days; last 90 days: {q0:,.0f} SKY")
    print("  READING IT: ~7 days of the paying stream per release = weekly distribute(); a release far larger is a")
    print("  lump (a yanked stream's unpaid balance is paid out at a reset, by design). Nothing was stored.")


# ===== GEODNET'S CANDIDATE NON-CIRCULATING WALLETS (overnight 2026-10-06, C). =====
# The three allocation wallets in config.NONCIRCULATING_CANDIDATES["GEODNET"] — seen only in search summaries of
# GEODNET's tokenomics page, so NOT subtracted. This prints, per wallet: its GEOD balance on Polygon now, its
# Transfer history over `days` (in/out, counterparties), and what our on-chain circulating would become if all
# three were excluded. Reads only. The switch is config `confirm_candidates` — Jake flips it after reading the page.
def geod_candidate_wallets(days: int = 180):
    import config                                          # noqa: PLC0415
    head(f"GEODNET — candidate non-circulating wallets (Polygon): balances, last {days} days of transfers")
    cand = config.NONCIRCULATING_CANDIDATES["GEODNET"]
    print(f"  confirm_candidates = {cand.get('confirm_candidates')} (config.NONCIRCULATING_CANDIDATES['GEODNET'])")
    head_hex = None
    for url in _rpcs_for("polygon"):
        try:
            head_hex = rpc(url, "eth_blockNumber").get("result")
            if head_hex:
                break
        except Exception:  # noqa: BLE001
            continue
    if not head_hex:
        print("  UNREACHABLE — no Polygon RPC answered eth_blockNumber.")
        return
    from_block = int(head_hex, 16) - days * 43_200          # ~2s Polygon blocks
    total = 0.0
    for a in cand["addresses"]:
        addr = a["address"]
        bal = _bal(GEOD_POLYGON, addr, "polygon")
        b = None if bal is None else bal / 1e18
        total += b or 0.0
        print(f"\n  {a['role']}\n    {addr}  ({_code(addr, 'polygon')})  balance: "
              f"{'UNREADABLE' if b is None else f'{b:,.0f} GEOD'}")
        for label, topics in (("OUT", [TRANSFER_TOPIC, _pad(addr)]), ("IN ", [TRANSFER_TOPIC, None, _pad(addr)])):
            logs, detail = explorer_logs(137, GEOD_POLYGON, topics, from_block)
            if logs is None:
                print(f"    {label}: UNAVAILABLE — {detail}")
                continue
            amt = sum(_hexint(lg["data"]) for lg in logs) / 1e18
            peers = {}
            for lg in logs:
                peer = "0x" + lg["topics"][2 if label == "OUT" else 1][-40:].lower()
                peers[peer] = peers.get(peer, 0.0) + _hexint(lg["data"]) / 1e18
            top = sorted(peers.items(), key=lambda kv: -kv[1])[:4]
            print(f"    {label}: {len(logs)} transfer(s), {amt:,.0f} GEOD"
                  + ("; top counterparties " + ", ".join(f"{p[:10]}… {v:,.0f}" for p, v in top) if top else ""))
    supply = _uint(GEOD_POLYGON, "0x18160ddd", "polygon")
    print(f"\n  the {len(cand['addresses'])} together: {total:,.0f} GEOD"
          + (f" = {total / (supply / 1e18):.1%} of Polygon totalSupply {supply / 1e18:,.0f}" if supply else ""))
    print("  Subtracted from our on-chain circulating while confirm_candidates is True (each wallet's balance on the "
          "day of the read).")
    # 1b (Jake, 2026-10-07): the wallets added since his probe, against CoinGecko at the circulating row's 5%
    pr = cand.get("probe_2026_10_07") or {}
    probed = {"0xca3e874bc4e830796d822f529c29df30302324b2", "0x486559899e96981dfe55c4e6ebf5101a76bfadfa",
              "0x82146cf0f350c241757660fd803c73313b06d75c"}
    extra = sum((_bal(GEOD_POLYGON, a["address"], "polygon") or 0) / 1e18
                for a in cand["addresses"] if a["address"].lower() not in probed)
    if pr:
        ours = pr["ours_excluding_all"] - extra
        gap = ours / pr["coingecko"] - 1
        print(f"  RESULT (approximate — the 2026-10-07 probe's {pr['ours_excluding_all']:,.0f} less today's balance of the "
              f"wallets added since, {extra:,.0f}): ours ~{ours:,.0f} vs CoinGecko {pr['coingecko']:,.0f} = {gap:+.1%} "
              f"-> {'WITHIN' if abs(gap) <= 0.05 else 'OUTSIDE'} the circulating row's 5%. The run's Credibility tab "
              f"has the exact figure. Since the policy of 2026-10-07 GEODNET's OWN figure (462M) is primary and this "
              f"set is its cross-check: outside 5%, the residual is what geod_residual looks for.")
    print("  READING IT: a vesting / allocation wallet sends out in steps to a few recipients (exchanges, OTC);")
    print("  one that never moves is locked in practice. Tokens moved to Solana after the migration are NOT here.")
    print("  Nothing was stored. PASTE BACK the section.")


# ===== MAPLE — robots.txt FIRST, then the transparency page. 2026-09-24. =====
# The only record of Maple's robots.txt is run 20260921T100546Z's "robots.txt disallows
# https://maple.finance/transparency", and that line could not tell a Disallow rule from a
# robots.txt that answered 401/403. This prints the file itself and the verdict by the same rule
# the run applies (fetch.scrape.robots_from_response). The PAGE is fetched only if that verdict
# allows it — a disallowed page is closed, however cleanly it would parse.
def maple_transparency():
    head("MAPLE — robots.txt, then maple.finance/transparency (holdings, liquid assets, buybacks)")
    from fetch.base import USER_AGENT
    from fetch.maple_transparency import URL, parse
    from fetch.scrape import robots_from_response

    robots_url = "https://maple.finance/robots.txt"
    try:
        r = requests.get(robots_url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
    except Exception as e:  # noqa: BLE001
        print(f"  robots.txt UNREACHABLE — {type(e).__name__}. The page is NOT fetched: the "
              f"question is what robots.txt says, and it has not answered.")
        return
    print(f"  robots.txt: HTTP {r.status_code}, {len(r.text)} bytes. The file:")
    for line in r.text.splitlines()[:60]:
        print(f"    | {line}")
    rp, how = robots_from_response(robots_url, r.status_code, r.text)
    allowed = rp.can_fetch(USER_AGENT, URL)
    print(f"\n  VERDICT for {URL} as {USER_AGENT!r}: {'ALLOWED' if allowed else 'DISALLOWED'} — {how}")
    if not allowed:
        print("  CLOSED. The page is not fetched. (If the file above shows no rule covering "
              "/transparency, the refusal is the status code, not a rule — say so and decide.)")
        return

    try:
        page = requests.get(URL, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
        page.raise_for_status()
    except Exception as e:  # noqa: BLE001
        print(f"  page UNREACHABLE — {e}")
        return
    got = parse(page.text)
    fmt = lambda v: "NOT FOUND" if v is None else f"{v:,.0f}"
    print(f"\n  SYRUP Holdings   {fmt(got['holdings_syrup'])} SYRUP"
          + (f"  (page rounds to ±{got['holdings_rounding']:,.0f})" if got["holdings_rounding"] else ""))
    print(f"  Liquid Assets    ${fmt(got['liquid_assets_usd'])}")
    bb = got["buybacks"]
    print(f"  Token Buybacks   {len(bb)} row(s) in the server-rendered HTML"
          + (f"; the page says 'Showing {got['showing'][0]}-{got['showing'][1]} of "
             f"{got['showing'][2]}'" if got["showing"] else ""))
    for row in bb.itertuples(index=False):
        print(f"    {row.month:%Y-%m}  ${row.usd:>14,.2f}  {row.syrup:>16,.2f} SYRUP  @ ${row.avg_price}")
    for why in got["refused"]:
        print(f"  REFUSED: {why}")
    if got["showing"] and len(bb) < got["showing"][2]:
        import re as _re
        hints = sorted(set(_re.findall(r'[?&](page|offset|cursor|p)=[^"&\s]*', page.text)))[:10]
        print(f"  PAGINATION: {got['showing'][2] - len(bb)} row(s) are not in the HTML. Query-"
              f"parameter hints in the markup: {hints or 'none'} — none means paging is "
              f"client-side and those rows are unreachable without a browser.")
    print("\n  PASTE BACK. Promotion to primary waits on this output.")


def sky_burn_breakdown():
    """SKY other_burn_balance = 10,565,078,749 — WHO BURNED IT, AND IS THE SCAN SOUND? 2026-09-24.

    There is no stored per-event table: the run decomposes the scan in memory and keeps only the
    per-bucket totals plus the top six unrecognised senders in the Review Queue basis. So this
    re-runs the SAME scan fetch/chain.py runs (SKY token, Transfer(*, address(0)), from the
    from_block on file, explorer first, then chunked eth_getLogs) pinned to one head block, and
    prints the raw GROUP BY from_address alongside the checks that would expose a scan bug:
      1. DUPLICATES — events sharing (transactionHash, logIndex). Any at all means a chunk or page
         was counted twice; a clean scan has zero.
      2. TOPIC MISREAD — events whose topic0 is not Transfer, whose topic2 is not address(0), or
         whose data is not exactly one word. fetch/chain.py does not re-check these after the
         provider filters, so this is where a provider ignoring a topic would show.
      3. THE SUPPLY IDENTITY — sum(mints) - sum(burns) == SKY.totalSupply() at the same block.
         It holds only if the burn events are complete AND real; a double count or a non-burn
         counted as a burn breaks it by exactly the overcount.
    Nothing is stored. Keys are never printed.
    """
    head("SKY — burn events behind other_burn_balance: by sender, duplicates, topics, supply")
    import config as _config                              # noqa: PLC0415
    try:
        from fetch.explorer import normalise              # noqa: PLC0415
    except ImportError as e:
        print(f"  UNREACHABLE  fetch.explorer not importable: {e}")
        return
    sky = next(p for p in _config.PROJECTS if p["name"] == "Sky")
    spec = sky["contracts"]["burn_logs"]
    cfg = spec["burn_logs"]
    token, from_block = spec["address"], int(cfg["from_block"])
    proxy = cfg["stage2_burner"]["address"].lower()
    zero = "0x" + "0" * 64
    blk_hex, _ = eth_block_number()
    if blk_hex is None:
        print("  UNREACHABLE  no Ethereum RPC answered eth_blockNumber — cannot pin the reads.")
        return
    head_blk = int(blk_hex, 16)
    print(f"token {token}  from_block {from_block:,}  pinned to block {head_blk:,}")

    def scan(topics, label):
        logs, detail = explorer_logs(1, token, topics, from_block, head_blk)
        if logs is None:
            print(f"  {label}: explorer unavailable ({detail}) — falling back to eth_getLogs")
            logs, detail = eth_get_logs(token, topics, from_block, head_blk)
        print(f"  {label}: {detail}")
        return None if logs is None else [normalise(e) for e in logs]

    burns = scan([TRANSFER_TOPIC, None, zero], "burns Transfer(*, 0x0)")
    if burns is None:
        print("  UNREACHABLE  the burn scan did not complete; nothing below would be a figure.")
        return

    # ===== 1. DUPLICATES =====
    keys = {}
    for e in burns:
        keys.setdefault((e["transactionHash"], e["logIndex"]), []).append(e)
    dups = {k: v for k, v in keys.items() if len(v) > 1}
    dup_wei = sum(_hexint(x["data"]) for v in dups.values() for x in v[1:])
    print(f"\n1. DUPLICATES: {len(burns):,} events, {len(keys):,} distinct (tx, logIndex); "
          f"{len(dups):,} duplicated key(s) carrying {dup_wei / 1e18:,.2f} SKY of double count")
    blank = sum(1 for e in burns if not e["transactionHash"])
    if blank:
        print(f"   ** {blank:,} event(s) have NO transactionHash — the dedup key is unreliable.")

    # ===== 2. TOPIC MISREAD =====
    bad0 = [e for e in burns if not e["topics"] or e["topics"][0].lower() != TRANSFER_TOPIC]
    bad2 = [e for e in burns if len(e["topics"]) < 3 or e["topics"][2].lower() != zero]
    badn = [e for e in burns if len(e["topics"]) != 3]
    badd = [e for e in burns if len(str(e["data"])) != 66]
    print(f"\n2. TOPICS: topic0 != Transfer: {len(bad0):,}   topic2 != address(0): {len(bad2):,}"
          f"   topic count != 3: {len(badn):,}   data not one word: {len(badd):,}")
    for e in (bad0 + bad2 + badd)[:5]:
        print(f"   e.g. block {e['blockNumber']:,} tx {e['transactionHash']} topics {e['topics']}")

    # ===== THE RAW GROUP BY — clean events only, one per key =====
    clean = [v[0] for v in keys.values()
             if v[0] not in bad0 and v[0] not in bad2 and v[0] not in badd]
    by, span = {}, {}
    for e in clean:
        f = "0x" + e["topics"][1][-40:].lower()
        n, w, txs = by.get(f, (0, 0, set()))
        txs.add(e["transactionHash"])
        by[f] = (n + 1, w + _hexint(e["data"]), txs)
        lo, hi = span.get(f, (e["blockNumber"], e["blockNumber"]))
        span[f] = (min(lo, e["blockNumber"]), max(hi, e["blockNumber"]))
    total = sum(w for _, w, _ in by.values())
    rows = sorted(by.items(), key=lambda kv: -kv[1][1])
    print(f"\nFROM-ADDRESS BREAKDOWN  (SELECT from_address, COUNT(*), SUM(value) ... GROUP BY "
          f"from_address ORDER BY SUM(value) DESC) — {len(rows):,} distinct sender(s)")
    print(f"  {'#':>4} {'from_address':<42} {'events':>8} {'txs':>8} {'SUM(value) SKY':>22} "
          f"{'share':>7} {'first_block':>11} {'last_block':>11}  code")
    for i, (f, (n, w, txs)) in enumerate(rows[:40], 1):
        code = ""
        if i <= 15:
            c, _ = _code_at(f)
            code = "?" if c is None else ("contract" if len(c) > 2 else "EOA")
        tag = "  <- Pause Proxy (stage2 -> burn_address_balance)" if f == proxy else ""
        print(f"  {i:>4} {f:<42} {n:>8,} {len(txs):>8,} {w / 1e18:>22,.2f} "
              f"{(w / total if total else 0):>7.2%} {span[f][0]:>11,} {span[f][1]:>11,}  "
              f"{code}{tag}")
    if len(rows) > 40:
        rest = rows[40:]
        print(f"  {'rest':>4} {f'{len(rest):,} more sender(s)':<42} "
              f"{sum(n for _, (n, _, _) in rest):>8,} {'':>8} "
              f"{sum(w for _, (_, w, _) in rest) / 1e18:>22,.2f}")
    pp = by.get(proxy, (0, 0, set()))[1]
    print(f"  TOTAL {total / 1e18:,.2f}   Pause Proxy {pp / 1e18:,.2f}   "
          f"everything else (= other_burn_balance) {(total - pp) / 1e18:,.2f}  "
          f"vs stored 10,565,078,749")

    # THE LEGACY CONVERTER AND THE OLD ENGINE STOPPED BURNING IN 2025. If nothing but the
    # Pause Proxy burned after the 2025-06-26 spell's cast (block 22,817,692, the MKR_SKY
    # burnExtraSky event), every non-Pause-Proxy bucket is a CLOSED historical total.
    late = [(f, n) for f, (n, _, _) in rows if f != proxy and span[f][1] > 22_817_692]
    print(f"\n  senders other than the Pause Proxy burning AFTER block 22,817,692: "
          f"{len(late)}" + (" — " + ", ".join(f"{f} ({n})" for f, n in late[:10]) if late else ""))
    # EVERY LATE EVENT, NOT JUST THE COUNT. A residual sender is only "immaterial" once its
    # amount is on the page; the count alone leaves that as an assumption. Added 2026-09-25 for
    # 0xe751bf33164b8786c71d59c48f668d22408e142d (3 burns, not in Sky's spell address registry).
    other_total = total - by.get(proxy, (0, 0, set()))[1]
    for f, _ in late:
        c, _ = _code_at(f)
        kind = "?" if c is None else ("CONTRACT" if len(c) > 2 else "EOA")
        mine = sorted((e for e in clean if "0x" + e["topics"][1][-40:].lower() == f),
                      key=lambda e: e["blockNumber"])
        amt = sum(_hexint(e["data"]) for e in mine)
        print(f"\n  LATE SENDER {f} — {kind}, {len(mine)} burn(s), total {amt / 1e18:,.6f} SKY "
              f"({(amt / other_total if other_total else 0):.8%} of everything-else)")
        for e in mine:
            when = (time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(e["timeStamp"]))
                    if e.get("timeStamp") else block_time(hex(e["blockNumber"])))
            print(f"    block {e['blockNumber']:>11,}  {when}  {int(e['data'], 16) / 1e18:>20,.6f} SKY  "
                  f"tx {e['transactionHash']}")

    print("\n  LARGEST SINGLE EVENTS")
    for e in sorted(clean, key=lambda e: -_hexint(e["data"]))[:10]:
        print(f"    block {e['blockNumber']:>11,}  {int(e['data'], 16) / 1e18:>20,.2f} SKY  "
              f"from 0x{e['topics'][1][-40:]}  tx {e['transactionHash']}")

    # ===== 3. THE SUPPLY IDENTITY =====
    mints = scan([TRANSFER_TOPIC, zero, None], "mints Transfer(0x0, *)")
    word, _ = eth_call(token, SEL_TOTAL_SUPPLY, hex(head_blk))
    if mints is None or word is None:
        print("\n3. SUPPLY IDENTITY: not computed — the mint scan or totalSupply() did not answer.")
    else:
        minted = sum(_hexint(e["data"]) for e in
                     {(e["transactionHash"], e["logIndex"]): e for e in mints}.values())
        supply = int(word, 16)
        gap = (minted - total) - supply
        print(f"\n3. SUPPLY IDENTITY at block {head_blk:,}:  minted {minted / 1e18:,.2f}  - burned "
              f"{total / 1e18:,.2f}  = {(minted - total) / 1e18:,.2f}   totalSupply() "
              f"{supply / 1e18:,.2f}   difference {gap / 1e18:,.2f}")
        print("   ZERO: the burn events are complete and every one is a real burn — the figure is "
              "a CLASSIFICATION question, not a scan bug. NEGATIVE: burns overcounted by that much. "
              "POSITIVE: burns missed.")
    print("\n  PASTE BACK all of the above. Nothing is stored or reclassified until it is read.")


def _code_at(addr: str):
    """(code_hex, endpoint) — '0x' is an EOA. Reported beside a sender, never used to classify."""
    for url in _rpcs_for("ethereum"):
        try:
            j = rpc(url, "eth_getCode", [addr, "latest"])
            if "result" in j:
                return j["result"], url
        except Exception:  # noqa: BLE001
            continue
    return None, None


# =====================================================================================
# SECOND PASS PROBES (Jake, 2026-09-30). Each reads only; each prints what to paste back.
# =====================================================================================
def _ua():
    from fetch.base import USER_AGENT                     # noqa: PLC0415
    return {"User-Agent": USER_AGENT}


def robots_and_terms():
    """The licensing register (config.SOURCE_REGISTER): every declared path through the
    pipeline's own RFC 9309 reader, and each terms page's HTTP status. Paste the lines back and
    the register's 'NOT CHECKED FROM HERE' entries are filled from them."""
    import config                                          # noqa: PLC0415
    from fetch.scrape import robots_verdict                # noqa: PLC0415
    head("LICENSING REGISTER — robots.txt per path, terms page status")
    for host, e in config.SOURCE_REGISTER.items():
        for path in e["paths"]:
            url = f"https://{host}{path}"
            try:
                ok, why = robots_verdict(url)
                print(f"  {host}{path:<45} robots: {'ALLOWED' if ok else 'DISALLOWED'} — {why}")
            except Exception as ex:  # noqa: BLE001
                print(f"  {host}{path:<45} robots: UNREADABLE — {ex}")
        t = (e.get("terms") or {}).get("url")
        if t and e.get("browser_only"):
            print(f"      terms: not fetched — browser-only source ({e.get('access', '')[:80]})")
        elif t:
            try:
                r = requests.get(t, headers=_ua(), timeout=TIMEOUT)
                print(f"      terms {t}: HTTP {r.status_code}, {len(r.text):,} chars")
            except Exception as ex:  # noqa: BLE001
                print(f"      terms {t}: UNREACHABLE — {ex}")
    print("  PASTE BACK every line. Read each terms page yourself for redistribution limits.")


def ultrasound_history():
    """A1/A3: ultrasound.money's supply-projection-inputs — the keys, each series' length and
    ends, and d(supply) over the last week (issuance - burn, ETH/day)."""
    from fetch.scrape import robots_verdict                # noqa: PLC0415
    url = "https://ultrasound.money/api/v2/fees/supply-projection-inputs"
    head("ETHEREUM — ultrasound.money supplyByDay / inBeaconValidatorsByDay")
    ok, why = robots_verdict(url)
    print(f"  robots for the API path: {'ALLOWED' if ok else 'DISALLOWED'} — {why}")
    if not ok:
        return
    try:
        j = requests.get(url, headers=_ua(), timeout=TIMEOUT).json()
    except Exception as e:  # noqa: BLE001
        print(f"  UNREACHABLE — {e}")
        return
    print(f"  keys: {sorted(j) if isinstance(j, dict) else type(j).__name__}")
    for k in ("supplyByDay", "inBeaconValidatorsByDay"):
        rows = j.get(k) if isinstance(j, dict) else None
        if not isinstance(rows, list) or not rows:
            print(f"  {k}: MISSING or empty")
            continue
        f, l = rows[0], rows[-1]
        print(f"  {k}: {len(rows)} rows, first {f}, last {l}")
        if k == "supplyByDay":
            last = rows[-8:]
            for a, b in zip(last, last[1:]):
                print(f"    {time.strftime('%Y-%m-%d', time.gmtime(b['t']))}  d(supply) "
                      f"{b['v'] - a['v']:+,.1f} ETH")
    print("  PASTE BACK: the keys line and both series lines (d(supply) + ~burn should be ~2,700/day).")


def hyperliquid_history_routes():
    """C: tokenDetails (circulating + the non-circulating list), validatorSummaries total stake,
    the stats cloudfront feed's freshness, and HyperEVM's Blockscout (hyperscan.com) stats."""
    head("HYPERLIQUID — first-party circulating, stake, stats feed, HyperEVM explorer")
    info = "https://api.hyperliquid.xyz/info"
    try:
        td = requests.post(info, json={"type": "tokenDetails", "tokenId": "0x0d01dc56dcaaca66ad901c959b4011ec"},
                           headers=_ua(), timeout=TIMEOUT).json()
        print(f"  tokenDetails keys: {sorted(td)[:20]}")
        print(f"  circulatingSupply {td.get('circulatingSupply')}  totalSupply {td.get('totalSupply')}")
        for a, b in (td.get("nonCirculatingUserBalances") or [])[:20]:
            print(f"    non-circulating {a} {b}")
    except Exception as e:  # noqa: BLE001
        print(f"  tokenDetails UNREACHABLE — {e}")
    try:
        vs = requests.post(info, json={"type": "validatorSummaries"}, headers=_ua(), timeout=TIMEOUT).json()
        print(f"  validatorSummaries: {len(vs)} validators, total stake {sum(int(v.get('stake', 0)) for v in vs) / 1e8:,.0f} HYPE")
    except Exception as e:  # noqa: BLE001
        print(f"  validatorSummaries UNREACHABLE — {e}")
    for name in ("daily_unique_users", "daily_trades"):
        url = f"https://d2v1fiwobg9w6.cloudfront.net/{name}"
        try:
            j = requests.get(url, headers=_ua(), timeout=TIMEOUT).json()
            rows = j.get("chart_data") or j.get("table_data") or j
            print(f"  stats {name}: {len(rows)} rows, last {rows[-1] if rows else None}")
        except Exception as e:  # noqa: BLE001
            print(f"  stats {name} UNREACHABLE — {e}")
    for path in ("/api/v2/stats", "/api/v2/stats/charts/transactions"):
        try:
            j = requests.get(f"https://www.hyperscan.com{path}", headers=_ua(), timeout=TIMEOUT).json()
            print(f"  hyperscan{path}: keys {sorted(j)[:12] if isinstance(j, dict) else type(j).__name__}")
        except Exception as e:  # noqa: BLE001
            print(f"  hyperscan{path} UNREACHABLE — {e}")
    # (b) DefiLlama's /protocol staking series — the field name decides the wiring
    # (Jake's probes2, 2026-09-30: Arbitrum and Hyperliquid L1 only — no staking series).
    try:
        j = requests.get("https://api.llama.fi/protocol/hyperliquid", headers=_ua(), timeout=TIMEOUT).json()
        ct = j.get("chainTvls") or {}
        print(f"  llama /protocol/hyperliquid: top keys {sorted(j)[:25]}")
        print(f"    chainTvls keys: {sorted(ct)}")
        for k in sorted(ct):
            if "staking" in k.lower():
                toks = ct[k].get("tokens") or []
                tvl = ct[k].get("tvl") or []
                print(f"    {k}: tvl {len(tvl)} pts {tvl[:1]}..{tvl[-1:]}; tokens {len(toks)} pts, "
                      f"last {toks[-1:] if toks else None}")
        for k in ("currentChainTvls", "otherProtocols", "parentProtocol"):
            if k in j:
                print(f"    {k}: {str(j[k])[:200]}")
    except Exception as e:  # noqa: BLE001
        print(f"  llama /protocol/hyperliquid UNREACHABLE — {e}")
    print("  PASTE BACK all lines: the stats feed's last date says whether it is still updated;\n"
          "  the chainTvls keys say whether DefiLlama carries a HYPE staking series.")


def hyperevm_etherscan():
    """3c (2026-09-30): does the existing ETHERSCAN_API_KEY serve HyperEVM (chainid 999) through
    Etherscan V2 — a plain call, then the daily-stats calls a tx/address series needs? Whatever
    answers measures HyperEVM ONLY (not HyperCore, where the trading is). Key never printed."""
    head("HYPEREVM — Etherscan V2 chainid 999 with the existing key")
    key = os.environ.get("ETHERSCAN_API_KEY", "").strip()
    if not key:
        print("  ETHERSCAN_API_KEY is not set — nothing to test")
        return
    base = "https://api.etherscan.io/v2/api"
    day = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 3 * 86400))
    calls = (("eth_blockNumber", {"module": "proxy", "action": "eth_blockNumber"}),
             ("dailytx", {"module": "stats", "action": "dailytx", "startdate": day, "enddate": day, "sort": "asc"}),
             ("dailynewaddress", {"module": "stats", "action": "dailynewaddress", "startdate": day,
                                  "enddate": day, "sort": "asc"}),
             ("dailyavgblocktime", {"module": "stats", "action": "dailyavgblocktime", "startdate": day,
                                    "enddate": day, "sort": "asc"}))
    for label, params in calls:
        try:
            r = requests.get(base, params={"chainid": 999, **params, "apikey": key}, headers=_ua(), timeout=TIMEOUT)
            j = r.json()
            res = j.get("result")
            print(f"  {label}: HTTP {r.status_code} status={j.get('status')!r} message={j.get('message')!r} "
                  f"result={str(res)[:160]!r}")
        except Exception as e:  # noqa: BLE001
            print(f"  {label} UNREACHABLE — {e}")
    print("  PASTE BACK all lines. 'NOTOK'/'API Pro endpoint' on dailytx = the free key does not serve it.")


def plume_sources():
    """G: the staking diamond (reward rate -> APR, total staked), Plume's Blockscout stats host
    (from the explorer's own envs.js), and growthepie's fees_paid_usd for Plume."""
    head("PLUME — staking APR, explorer stats service, growthepie fees")
    from eth_utils import keccak                          # noqa: PLC0415
    import config                                          # noqa: PLC0415
    # probes3 (2026-09-30): the LIVE diamond, confirmed — every read below is against it. The APR
    # line used to read 0xCF8B, the deploy script's test diamond.
    diamond = config.PROJECT_BY_NAME["Plume"]["plume_staking"]["address"]
    test_diamond = "0xCF8B97260F77c11d58542644c5fD1D5F93FdA57d"
    print(f"  live diamond {diamond}")
    native = "0xEeeeeEeeeEeEeeEeEeEeeEEEeeeeEeeeeeeeEEeE"
    sel_rate = "0x" + keccak(text="getRewardRate(address)").hex()[:8] + native[2:].lower().rjust(64, "0")
    sel_staked = "0x" + keccak(text="totalAmountStaked()").hex()[:8]
    for label, data in (("getRewardRate(PLUME)", sel_rate), ("totalAmountStaked()", sel_staked)):
        try:
            j = rpc("https://rpc.plume.org", "eth_call", [{"to": diamond, "data": data}, "latest"])
            v = int(j.get("result") or "0x0", 16)
            extra = (f" -> gross APR {v * 31_536_000 / 1e18:.4%}" if label.startswith("getRewardRate")
                     else f" -> {v / 1e18:,.0f} PLUME")
            print(f"  {label}: {v}{extra}")
        except Exception as e:  # noqa: BLE001
            print(f"  {label} UNREACHABLE — {e}")
    # probes2 (2026-09-30): WHICH DIAMOND IS LIVE? The myPLUME feed stores the diamond live staking
    # uses; each candidate's total; and validator 1's L1 address on 0xCF8B — "l1val_1_placeholder"
    # means the deploy script's placeholder set.
    try:
        from web3 import Web3                              # noqa: PLC0415
        w3 = Web3(Web3.HTTPProvider("https://rpc.plume.org", request_kwargs={"timeout": 25}))
        cs = Web3.to_checksum_address
        feed = w3.eth.contract(address=cs("0xFbb53aa72c10680e822e255aC70D10f8bb957D64"), abi=[
            {"inputs": [], "name": n, "outputs": [{"name": "", "type": "address"}], "stateMutability": "view",
             "type": "function"} for n in ("plumeStaking", "stPlumeMinter")])
        for n in ("plumeStaking", "stPlumeMinter"):
            try:
                print(f"  myPLUME feed {n}() = {getattr(feed.functions, n)().call()}")
            except Exception as e:  # noqa: BLE001
                print(f"  myPLUME feed {n}() failed — {e}")
        tot_abi = [{"inputs": [], "name": "totalAmountStaked", "outputs": [{"name": "", "type": "uint256"}],
                    "stateMutability": "view", "type": "function"},
                   {"inputs": [], "name": "getCooldownInterval", "outputs": [{"name": "", "type": "uint256"}],
                    "stateMutability": "view", "type": "function"}]
        for cand in (diamond, test_diamond, "0xA20bfe49969D4a0E9abfdb6a46FeD777304ba07f"):
            c = w3.eth.contract(address=cs(cand), abi=tot_abi)
            try:
                tot = c.functions.totalAmountStaked().call()
                cd = c.functions.getCooldownInterval().call()
                app = 134_100_000                     # staking.plume.org, Jake 2026-09-30
                print(f"  {cand}: totalAmountStaked {tot / 1e18:,.2f} PLUME ({tot / 1e18 / app - 1:+.2%} vs the "
                      f"app's 134.1M; live if within ±0.5%), cooldown {cd:,}s")
            except Exception as e:  # noqa: BLE001
                print(f"  {cand}: {e}")
        # getValidatorInfo(uint16) did not decode on the live diamond (probes3): ValidatorInfo's field
        # ORDER changed in d408f63 under the same selector. Word 1 of the raw answer settles which
        # order is deployed: 0/1 = the new order (bool active), ~1e16-5e17 = the old (commission).
        raw = rpc("https://rpc.plume.org", "eth_call", [{"to": diamond, "data": "0x" + keccak(
            text="getValidatorInfo(uint16)").hex()[:8] + "1".rjust(64, "0")}, "latest"])
        words = [(raw.get("result") or "0x")[2:][i:i + 64] for i in range(0, 64 * 4, 64)]
        if words and all(words):
            w = int(words[1 + (int(words[0], 16) == 32)], 16)       # skip a leading tuple offset
            print(f"  {diamond} getValidatorInfo(1) raw word 1 after the offset = {w} -> "
                  f"{'NEW field order (d408f63+)' if w in (0, 1) else 'OLD field order (pre-d408f63)'}")
        else:
            print(f"  {diamond} getValidatorInfo(1) raw: {str(raw)[:200]}")
    except Exception as e:  # noqa: BLE001
        print(f"  live-diamond checks UNREACHABLE — {e}")
    # probes3: what the adapter stores, read exactly as it reads it (fetch/plume_staking._read) —
    # per-validator active flags from getValidatorStats, commission over ACTIVE validators.
    try:
        from fetch.plume_staking import PlumeStaking       # noqa: PLC0415
        spec = config.PROJECT_BY_NAME["Plume"]["plume_staking"]
        g = PlumeStaking()._read(spec, diamond)
        if isinstance(g, str):
            print(f"  adapter read: {g}")
        else:
            comm = "n/a" if g["commission"] is None else f"{g['commission']:.2%}"
            net = "n/a" if g["net_factor"] is None else f"{g['apr'] * g['net_factor']:.4%}"
            print(f"  adapter read of {diamond}: totalAmountStaked {g['aggregate']:,.2f} PLUME; "
                  f"{len(g['rows'])} validators summing {g['total']:,.2f}; {g['n_active']} active "
                  f"({g['active_share']:.2%} of stake); gross APR {g['apr']:.4%}; commission {comm}; "
                  f"net APR {net}; cooldown {g['cooldown']} s")
            for v in sorted(g["rows"], key=lambda x: -x[1])[:10]:
                print(f"    id {v[0]}: {v[1] / 1e18:,.2f} PLUME, commission {v[2] / 1e18:.2%}, active {v[3]}")
    except Exception as e:  # noqa: BLE001
        print(f"  adapter read UNREACHABLE — {e}")
    try:
        env = requests.get("https://explorer.plume.org/assets/envs.js", headers=_ua(), timeout=TIMEOUT).text
        for k in ("NEXT_PUBLIC_STATS_API_HOST", "NEXT_PUBLIC_STATS_API_BASE_PATH", "NEXT_PUBLIC_API_HOST"):
            i = env.find(k)
            print(f"  {k}: {env[i:i + 120].split(',')[0] if i >= 0 else 'absent'}")
    except Exception as e:  # noqa: BLE001
        print(f"  envs.js UNREACHABLE — {e}")
    try:
        rows = requests.get("https://api.growthepie.com/v1/fundamentals.json", headers=_ua(), timeout=TIMEOUT).json()
        fees = sorted((r["date"], r["value"]) for r in rows
                      if r.get("origin_key") == "plume" and r.get("metric_key") == "fees_paid_usd")
        print(f"  growthepie plume fees_paid_usd: {len(fees)} days, last {fees[-3:]}")
    except Exception as e:  # noqa: BLE001
        print(f"  growthepie UNREACHABLE — {e}")
    print("  PASTE BACK all lines, and the TOTAL STAKED staking.plume.org shows: nothing is stored until one\n"
          "  diamond is confirmed live and its stake matches the app's figure.")


def settlement_rebuild_coverage():
    """Jake 2026-09-30 (settlement volume for NEAR / Hyperliquid / Plume): BEFORE any transfer scan is
    wired, the coverage per chain and the call volume a year of history would cost, from MEASURED
    daily transfer counts — and how far the free sources get on Ethereum against Artemis's own
    August 2026 figure (the validation that decides whether a rebuild can be trusted). Reads only;
    keys never printed. config.SETTLEMENT_REBUILD holds the method and routes."""
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    head("SETTLEMENT REBUILD — Ethereum validation, then measured call volume for Plume and NEAR")
    # 1. ETHEREUM: DefiLlama DEX (+ NFT if it answers) for August 2026 beside Artemis's August total
    m0, m1 = pd.Timestamp("2026-08-01"), pd.Timestamp("2026-08-31")

    def month_sum(path):
        try:
            j = requests.get(f"https://api.llama.fi{path}", params={"excludeTotalDataChart": "false",
                             "excludeTotalDataChartBreakdown": "true"}, headers=_ua(), timeout=TIMEOUT)
            if not j.ok:
                return None, f"HTTP {j.status_code}"
            pts = [(pd.Timestamp(int(t), unit="s"), float(v)) for t, v in j.json().get("totalDataChart") or []]
            got = [v for d, v in pts if m0 <= d <= m1]
            return (sum(got), f"{len(got)} day(s)") if got else (None, "no August days")
        except Exception as e:  # noqa: BLE001
            return None, str(e)[:120]
    dex, dex_n = month_sum("/overview/dexs/ethereum")
    nft, nft_n = month_sum("/overview/nft-volume/ethereum")       # path UNVERIFIED
    art = None
    try:
        from fetch.artemis import ArtemisCSV, parse         # noqa: PLC0415
        f = ArtemisCSV()._find("Ethereum")
        got = parse(f, "Ethereum") if f else "no export found"
        if not isinstance(got, str):
            vals = [v for d, v in got[0] if m0 <= d <= m1]
            art = sum(vals) if len(vals) == 31 else None
    except Exception as e:  # noqa: BLE001
        print(f"  Artemis CSV: {e}")
    fmt = lambda v: "n/a" if v is None else f"${v / 1e9:,.1f}bn"          # noqa: E731
    print(f"  ETHEREUM, August 2026: Artemis settlement {fmt(art)}; DefiLlama DEX {fmt(dex)} ({dex_n}); "
          f"DefiLlama NFT {fmt(nft)} ({nft_n}, path unverified)")
    if art and dex:
        rest = art - dex - (nft or 0)
        print(f"  DEX{' + NFT' if nft else ''} = {(dex + (nft or 0)) / art:.1%} of Artemis; the P2P leg would have "
              f"to supply {fmt(rest)} ({rest / art:.1%}). NO FREE P2P VALUE SERIES EXISTS (Coin Metrics' free "
              f"data has TxTfrCnt only) — the rebuild cannot be validated on Ethereum from free sources.")
    # 2. PLUME: measured daily ERC-20 transfer rate (Blockscout v2, newest pages) and native transfers
    base = "https://explorer.plume.org"
    try:
        rows, params = [], {"type": "ERC-20"}
        for _ in range(5):
            j = requests.get(f"{base}/api/v2/token-transfers", params=params, headers=_ua(), timeout=TIMEOUT).json()
            rows += j.get("items") or []
            params = {"type": "ERC-20", **(j.get("next_page_params") or {})}
            if not j.get("next_page_params"):
                break
        ts = sorted(pd.Timestamp(r["timestamp"]) for r in rows if r.get("timestamp"))
        span = (ts[-1] - ts[0]).total_seconds() if len(ts) > 1 else 0
        n_day = len(ts) / span * 86_400 if span else None
        eoa = sum(1 for r in rows if not (r.get("from") or {}).get("is_contract")
                  and not (r.get("to") or {}).get("is_contract"))
        print(f"\n  PLUME: {len(ts)} newest ERC-20 transfers span {span / 3600:.1f} h -> ~{n_day or 0:,.0f} a day; "
              f"{eoa} of {len(rows)} are EOA-to-EOA (is_contract false on both sides)")
        if n_day:
            print(f"    a year on /api/v2/token-transfers (50 a page): ~{365 * n_day / 50:,.0f} calls "
                  f"(~{365 * n_day / 50 / 300 / 60:,.0f} h at 300/min); on the CSV export (10,000 rows a call): "
                  f"~{365 * n_day / 10_000:,.0f} calls + an is_contract lookup per new address")
    except Exception as e:  # noqa: BLE001
        print(f"  PLUME Blockscout: {e}")
    try:
        lines = requests.get(f"{base}/stats-service/api/v1/lines", headers=_ua(), timeout=TIMEOUT).json()
        names = [c.get("id") for sec in lines.get("sections") or [] for c in sec.get("charts") or []]
        print(f"    stats-service charts: {names}")
    except Exception as e:  # noqa: BLE001
        print(f"    stats-service lines: {e}")
    # 3. NEAR: measured FT transfer rate (NearBlocks, keyed) and the plan budget it would use
    key = os.environ.get("NEARBLOCKS_API_KEY", "").strip()
    hdr = {**_ua(), **({"Authorization": f"Bearer {key}"} if key else {})}
    try:
        # v3 since 2026-10-13: /v3/fts/txns answers {"data": [...]}; the lifetime count (v1 /fts/txns/count) is
        # internal-only on v3 and is no longer read
        j = requests.get("https://api.nearblocks.io/v3/fts/txns", params={"limit": 25}, headers=hdr,
                         timeout=TIMEOUT).json()
        txs = j.get("data") or []
        ts = sorted(int(t.get("block_timestamp") or 0) / 1e9 for t in txs if t.get("block_timestamp"))
        span = ts[-1] - ts[0] if len(ts) > 1 else 0
        n_day = len(ts) / span * 86_400 if span else None
        print(f"\n  NEAR: {len(ts)} newest FT transfers span {span / 60:.1f} min -> ~{n_day or 0:,.0f} a day "
              f"(lifetime count: internal-only on NearBlocks v3)")
        if n_day:
            print(f"    a year on /v3/fts/txns (100 a page): ~{365 * n_day / 100:,.0f} calls, ~{365 * n_day / 25:,.0f} "
                  f"credits — the keyed default plan allows 3,666 calls a day / 110,000 a month "
                  f"(~{365 * n_day / 100 / 3_666:,.0f} days of quota)")
    except Exception as e:  # noqa: BLE001
        print(f"  NEAR NearBlocks: {str(e).split('?')[0]}")
    print("\n  HYPERLIQUID: not rebuildable (config.UNAVAILABLE) — HyperCore transfers are per-user only.")
    print("  PASTE BACK. Nothing is wired until you approve a route and its call volume.")


def near_activity_break():
    """Jake 2026-10-01: NEAR's BigQuery rows fell ~80% from 2026-03 to 2026-04 (receipt_actions 516.1M ->
    104.3M; ft_events 191.0M -> 47.3M). Real activity, or the pipeline? Daily row counts per table from
    INFORMATION_SCHEMA.PARTITIONS (metadata: tens of MB, capped at 200 MB) for 2026-03-01..2026-04-30,
    beside NearBlocks' own daily transaction count from metrics.db (an independent indexer). READ: if
    blocks/day hold steady while transactions fall in BOTH sources, activity really fell (a campaign or
    programme ended — the day it fell names the candidate); if BigQuery falls and NearBlocks does not,
    the dataset records less since then (NEAR Lake, its documented source, was deprecated 2026-03-24)."""
    import sqlite3                                         # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    from fetch.near_bigquery import NearBigQuery           # noqa: PLC0415
    head("NEAR — the 2026-03 -> 2026-04 drop: BigQuery rows per day vs NearBlocks transactions")
    spec = config.PROJECT_BY_NAME["Near"]["near_bigquery"]
    nb = NearBigQuery()
    client, why = nb._client(spec)
    sql = ("SELECT table_name, PARSE_DATE('%Y%m%d', partition_id) AS day, total_rows "
           "FROM `bigquery-public-data.crypto_near_mainnet_us`.INFORMATION_SCHEMA.PARTITIONS "
           "WHERE table_name IN ('blocks', 'chunks', 'transactions', 'receipt_actions', 'ft_events') "
           "AND partition_id BETWEEN '20260301' AND '20260430' ORDER BY day, table_name")
    if client is None:
        print(f"  not run here: {why}. In the console (near-data-510309) run:\n  {sql}")
        bq = None
    else:
        from google.cloud import bigquery                  # noqa: PLC0415
        nb._guard_sql(sql, spec)
        rows = [dict(r.items()) for r in client.query(sql, job_config=bigquery.QueryJobConfig(
            maximum_bytes_billed=200 * 1024 ** 2)).result()]
        bq = pd.DataFrame(rows).pivot_table(index="day", columns="table_name", values="total_rows", aggfunc="sum")
    try:
        nbk = pd.read_sql_query("SELECT date, value FROM metrics WHERE project='Near' AND metric='tx_count' "
                                "AND date BETWEEN '2026-03-01' AND '2026-04-30'", sqlite3.connect("metrics.db"))
        nbk = nbk.assign(date=pd.to_datetime(nbk["date"]).dt.date).groupby("date")["value"].last()
    except Exception as e:  # noqa: BLE001
        print(f"  NearBlocks tx_count from metrics.db: {e}")
        nbk = pd.Series(dtype=float)
    if len(nbk) < 40:
        # metrics.db holds only what the daily run kept (100 days a call), so March-April may be
        # missing. ONE txn-stats call reaching back to 2026-03-01 (free API; NearBlocks bills
        # ceil(limit / 25) credits at most, ~9 of the 333 a day; limit <= 365 per nb-schemas
        # packages/nb-schemas/src/stats/request.ts, read 2026-10-01). Key in the header, never printed.
        from fetch.nearblocks import NearBlocks                # noqa: PLC0415
        nspec = config.PROJECT_BY_NAME["Near"]["nearblocks"]
        nbl = NearBlocks()
        key = nbl._key(nspec)
        limit = int((pd.Timestamp.now(tz="UTC").tz_localize(None).normalize() - pd.Timestamp("2026-03-01")).days) + 2
        if not key:
            print(f"  NearBlocks: no {nspec['key_env']} in .env — its side of the comparison is missing")
        else:
            try:
                body = nbl._get(nspec["base_url"].rstrip("/") + "/v3/txn-stats", {"limit": limit}, key)
                got = {pd.Timestamp(r["date"]).date(): float(r["txns"]) for r in (body or {}).get("data") or []
                       if r.get("date") and r.get("txns") is not None}
                got = {d: v for d, v in got.items() if pd.Timestamp("2026-03-01").date() <= d
                       <= pd.Timestamp("2026-04-30").date()}
                print(f"  NearBlocks txn-stats (limit {limit}, one call): {len(got)} day(s) in 2026-03..04")
                nbk = pd.Series(got, dtype=float).sort_index() if got else nbk
            except Exception as e:  # noqa: BLE001
                print(f"  NearBlocks txn-stats: {nbl._scrub(nspec, e)}")
    if bq is None and nbk.empty:
        return
    days = sorted(set(bq.index if bq is not None else []) | set(nbk.index))
    cols = ["blocks", "chunks", "transactions", "receipt_actions", "ft_events"]
    print("  day          " + "  ".join(f"{c[:12]:>12}" for c in cols) + "  nearblocks_tx  bq_tx/nb_tx")
    for d in days:
        vals = [bq.loc[d, c] if bq is not None and d in bq.index and c in bq.columns else None for c in cols]
        nt = nbk.get(d)
        ratio = f"{vals[2] / nt:>11.2f}" if (vals[2] and nt) else f"{'-':>11}"
        cells = "  ".join(f"{v:>12,.0f}" if v is not None else f"{'-':>12}" for v in vals)
        ntxt = f"{nt:>13,.0f}" if nt is not None else f"{'-':>13}"
        print(f"  {d}  {cells}  {ntxt}  {ratio}")
    # THE VERDICT (Jake, 2026-10-01): mean daily transactions 2026-03-01..23 against 2026-04-02..30, in
    # BOTH sources. BigQuery fell (< 0.5x) and NearBlocks held (> 0.8x) -> PIPELINE: every BigQuery NEAR
    # figure is marked SUSPECT on its cell. Both fell -> REAL: windows may span it. Otherwise UNCLEAR.
    def ratio(series):
        if series is None or len(series) == 0:
            return None
        s_ = pd.Series(series).dropna()
        s_.index = pd.to_datetime(s_.index)
        before = s_[(s_.index >= "2026-03-01") & (s_.index <= "2026-03-23")]
        after = s_[(s_.index >= "2026-04-02") & (s_.index <= "2026-04-30")]
        return float(after.mean() / before.mean()) if len(before) and len(after) and before.mean() else None
    bq_r = ratio(bq["transactions"]) if bq is not None and "transactions" in bq.columns else None
    nb_r = ratio(nbk) if not nbk.empty else None
    if bq_r is None or nb_r is None:
        verdict = "UNDETERMINED"
        print(f"\n  VERDICT: UNDETERMINED — needs both series (BigQuery x{bq_r}, NearBlocks x{nb_r}); nothing saved.")
    else:
        verdict = ("PIPELINE" if bq_r < 0.5 and nb_r > 0.8 else "REAL" if bq_r < 0.5 and nb_r < 0.5 else "UNCLEAR")
        print(f"\n  mean daily transactions, Apr 2-30 / Mar 1-23: BigQuery x{bq_r:.2f}, NearBlocks x{nb_r:.2f}")
        print("  VERDICT: " + {
            "PIPELINE": "PIPELINE — BigQuery fell and NearBlocks did not: the dataset records less since NEAR Lake's "
                        "deprecation. Every BigQuery-derived NEAR figure is now marked SUSPECT on its cell.",
            "REAL": "REAL — both indexers fell: NEAR activity really dropped. Windows may span the break; "
                    "pre-April backfill can be reconsidered (config Near.near_bigquery.backfill_floor).",
            "UNCLEAR": "UNCLEAR — neither pattern is clean; nothing changes. Paste back for a closer look.",
        }[verdict])
    if verdict != "UNDETERMINED":
        # an undetermined run (a source missing) never overwrites a verdict an earlier run computed
        from fetch.logcache import LogCache                # noqa: PLC0415
        b = config.SERIES_BREAKS[("Near", "settlement_volume_usd")]
        LogCache().root.mkdir(parents=True, exist_ok=True)
        (LogCache().root / b["verdict_file"]).write_text(json.dumps({
            "verdict": verdict, "bq_ratio": bq_r, "nb_ratio": nb_r,
            "computed_on": str(pd.Timestamp.now(tz="UTC").date())}))
        print(f"  saved to {LogCache().root / b['verdict_file']} — the workbook reads it on its next build.")
    print("  PASTE BACK all lines.")


def near_settlement_routes():
    """Jake 2026-10-01: NEAR from Google's public BigQuery dataset — LIVE (MAX(block_date) 2026-10-01).
    Dune (paid plan to save a query) and Flipside (API shut 2025-07-31) are CLOSED.
    With Jake's Application Default Credentials (RUNBOOK 11n): runs sql/near/bigquery_metadata.sql
    (partitioning, clustering, a year's rows per month, the two schemas — ~30 MB billed, the 10 MB
    INFORMATION_SCHEMA minimum x3) and DRY-RUNS every heavy query (free): the P2P year backfill and
    one day's top-up, the token census, the buyback-wallet balances. Without credentials: writes each
    query with literal dates to data/near/console/ — paste into console.cloud.google.com/bigquery
    (project near-data-510309) and the editor shows "This query will process N GB" before running
    anything. Credentials are never printed; every query is pinned to near-data-510309."""
    import re as _re                                       # noqa: PLC0415
    from pathlib import Path                               # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    from fetch.near_bigquery import NearBigQuery           # noqa: PLC0415
    head("NEAR / BigQuery — layout, schemas and dry-run bytes (nothing heavy is run)")
    spec = config.PROJECT_BY_NAME["Near"]["near_bigquery"]
    here = Path(__file__).resolve().parent / "sql" / "near"
    yday = (pd.Timestamp.now(tz="UTC").tz_localize(None).normalize() - pd.Timedelta(days=1))
    year0 = yday - pd.Timedelta(days=int(spec["days"]) - 1)
    toks = list(spec["seed_tokens"])
    runs = {
        "p2p_year": ("bigquery_p2p_daily.sql", {"d0": year0.date(), "d1": yday.date(), "tokens": toks}),
        "p2p_one_day": ("bigquery_p2p_daily.sql", {"d0": yday.date(), "d1": yday.date(), "tokens": toks}),
        "token_census_30d": ("bigquery_token_census.sql", {"d0": (yday - pd.Timedelta(days=29)).date(), "d1": yday.date()}),
        "buyback_wallet_balances_year": ("bigquery_buyback_wallet_balances.sql", {"d0": year0.date(), "d1": yday.date()}),
        "circulating_full_history": ("bigquery_circulating_supply.sql", {"since": "2000-01-01"}),
        # Round G 2.6: the three revenue wallets' all-time inflow (native NEAR + wNEAR), from fefundsadmin's creation.
        # G2 addendum A6: two stages — the days with a TRANSFER to one of the three (narrow columns), then `args` on
        # those days only. Here stage 2 is dry-run over EVERY day (its ceiling); the real day list follows below.
        "wallet_inflow_days": ("bigquery_wallet_inflow_days.sql", {"d0": pd.Timestamp("2025-09-22").date(),
                                                                   "d1": yday.date()}),
        "wallet_inflows_alltime": ("bigquery_wallet_inflows.sql", {
            "d0": pd.Timestamp("2025-09-22").date(), "d1": yday.date(),
            "days": [d.date() for d in pd.date_range("2025-09-22", yday)]}),
    }
    nb = NearBigQuery()
    client, why = nb._client(spec)
    if client is None:
        out_dir = Path(__file__).resolve().parent / "data" / "near" / "console"
        out_dir.mkdir(parents=True, exist_ok=True)

        def lit(v):
            if isinstance(v, (list, tuple)):
                return "[" + ", ".join(f"'{x}'" for x in v) + "]"
            return f"DATE '{v}'"
        for label, (fn, params) in runs.items():
            sql = (here / fn).read_text()
            for k, v in params.items():
                sql = _re.sub(rf"@{k}\b", lit(v), sql)
            (out_dir / f"{label}.sql").write_text(sql, encoding="utf-8")
        print(f"  not run here: {why}.")
        print(f"  Console route: open each file in {out_dir} in console.cloud.google.com/bigquery (project\n"
              f"  near-data-510309); the editor shows 'This query will process N' BEFORE you run — that figure\n"
              f"  is the dry run, and costs nothing. Also paste sql/near/bigquery_metadata.sql and run it (~30 MB).\n"
              f"  PASTE BACK: each file's bytes, and the metadata results.")
        return
    from google.cloud import bigquery                      # noqa: PLC0415
    # COMMENTS OUT BEFORE SPLITTING (Jake's run 2026-10-01: "Syntax error: Unexpected identifier
    # circulating_supply at [1:2]") — a ';' inside a comment split the file mid-sentence.
    code = "\n".join(line.split("--", 1)[0] for line in (here / "bigquery_metadata.sql").read_text().splitlines())
    for stmt in [x for x in code.split(";") if "SELECT" in x]:
        try:
            nb._guard_sql(stmt, spec)
            for row in client.query(stmt, job_config=bigquery.QueryJobConfig(
                    maximum_bytes_billed=200 * 1024 ** 2)).result():
                print(f"  {dict(row.items())}")
        except Exception as e:  # noqa: BLE001
            print(f"  metadata query refused: {type(e).__name__}: {str(e)[:200]}")
        print("  --")
    measured = {}
    for label, (fn, params) in runs.items():
        try:
            b = nb._dry(client, (here / fn).read_text(), params, spec)
            measured[label] = b
            print(f"  DRY RUN {label}: {b / 1e9:,.2f} GB ({b / 1e12:,.3f} TB) — free; nothing billed")
        except Exception as e:  # noqa: BLE001
            print(f"  DRY RUN {label}: {type(e).__name__}: {str(e)[:200]}")
    # G2 ADDENDUM A6: STAGE 1 IS RUN when its dry run is small (narrow columns; capped by maximum_bytes_billed), and
    # stage 2 is dry-run on the days it returns — the bytes the all-time inflow really needs. Nothing else is run.
    s1 = measured.get("wallet_inflow_days")
    if s1 is not None and s1 <= WALLET_DAYS_RUN_CAP:
        try:
            p1 = {"d0": pd.Timestamp("2025-09-22").date(), "d1": yday.date()}
            sql1 = (here / "bigquery_wallet_inflow_days.sql").read_text()
            nb._guard_sql(sql1, spec)
            rows = list(client.query(sql1, job_config=bigquery.QueryJobConfig(
                query_parameters=nb._params(p1), maximum_bytes_billed=WALLET_DAYS_RUN_CAP)).result())
            days = sorted({r["day"] for r in rows})
            per = {}
            for r in rows:
                per[r["account_id"]] = per.get(r["account_id"], 0) + int(r["n"])
            print(f"  STAGE 1 RUN wallet_inflow_days: {len(days)} day(s) with a native TRANSFER in "
                  f"({', '.join(f'{a} {n}' for a, n in sorted(per.items()))}); billed <= {s1 / 1e9:,.2f} GB")
            if days:
                b2 = nb._dry(client, (here / "bigquery_wallet_inflows.sql").read_text(),
                             {**p1, "days": days}, spec)
                print(f"  DRY RUN wallet_inflows_alltime on those {len(days)} day(s): {b2 / 1e9:,.2f} GB "
                      f"({b2 / 1e12:,.3f} TB) — " + ("UNDER" if b2 <= int(spec["max_bytes_per_query"]) else "OVER")
                      + f" the {int(spec['max_bytes_per_query']) / 1e9:,.0f} GB per-query cap")
        except Exception as e:  # noqa: BLE001
            print(f"  STAGE 1 wallet_inflow_days not run: {type(e).__name__}: {str(e)[:200]}")
    elif s1 is not None:
        print(f"  STAGE 1 wallet_inflow_days NOT RUN: its dry run {s1 / 1e9:,.2f} GB is over the "
              f"{WALLET_DAYS_RUN_CAP / 1e9:,.0f} GB a probe may run unasked")
    # THE REAL SIZES FEED THE TOP-UP RESERVE (Jake, 2026-10-01): saved where the adapter reads them,
    # so the first seed reserves the month's top-ups from measured figures, not estimates.
    st = nb._load()
    day = str(pd.Timestamp.now(tz="UTC").date())
    if "p2p_one_day" in measured:
        st["topup_bytes"] = {"bytes": measured["p2p_one_day"], "on": day, "source": "probe near_settlement_routes"}
    if "token_census_30d" in measured:
        st["census_bytes"] = {"bytes": measured["token_census_30d"], "on": day}
    nb._save(st)
    nb._run_bytes = nb._backfill_bytes = 0
    print("  " + nb._quota_line(spec, st))
    print(f"  Budget in config: {int(spec['monthly_budget_bytes']) / 1e9:,.0f} GB/month of the free 1 TB; per query "
          f"<= {int(spec['max_bytes_per_query']) / 1e9:,.0f} GB. The FT leg's dry run ignores clustering (it bills less).")
    print("  PASTE BACK all lines. P2P is approved: routine runs top up first, then backfill under the budget.")

# G2 addendum A6: stage 1 (narrow columns of receipt_actions since 2025-09-22) is run by the probe only under this many
# bytes — a probe never runs anything heavy unasked
WALLET_DAYS_RUN_CAP = 60 * 10 ** 9


def plume_archive():
    """Jake's run 2026-09-30 17:21: does rpc.plume.org serve HISTORICAL state for the live staking
    diamond? totalAmountStaked() and getRewardRate() at the first block of the day 1, 7, 30, 90,
    180 and 365 days back. Every answer = `token_metrics.py --seed plume_staking` backfills a year;
    the first refusal is where the series becomes forward-only on this RPC."""
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    from fetch.plume_staking import PlumeStaking           # noqa: PLC0415
    head("PLUME — historical state on rpc.plume.org for the live staking diamond")
    spec = config.PROJECT_BY_NAME["Plume"]["plume_staking"]
    try:
        block_at, has_code = PlumeStaking()._chain(spec)
    except Exception as e:  # noqa: BLE001
        print(f"  rpc.plume.org UNREACHABLE — {e}")
        return
    ps = PlumeStaking()
    for back in (1, 7, 30, 90, 180, 365):
        day = (pd.Timestamp.now(tz="UTC").tz_localize(None).normalize() - pd.Timedelta(days=back))
        try:
            b = block_at(day)
            code = has_code(b)
        except Exception as e:  # noqa: BLE001
            print(f"  {day.date()} ({back}d back): block lookup failed — {e}")
            continue
        if not code:
            print(f"  {day.date()} ({back}d back): block {b} — the diamond has NO CODE yet (not deployed)")
            continue
        g = ps._read(spec, spec["address"], block=b)
        print(f"  {day.date()} ({back}d back): block {b} — " + (g if isinstance(g, str) else
              f"totalAmountStaked {g['aggregate']:,.2f} PLUME, gross APR {g['apr']:.4%}"))
    print("  PASTE BACK. All served = run `python token_metrics.py --seed plume_staking`.")


def _xhr_capture(url: str, wanted: tuple = (), deep: bool = False, dump_keys: tuple = (), save_to=None):
    """Load a page in Chromium (robots-checked first) and list every JSON response: URL, top-level
    keys, and any number in it matching `wanted`. Finds a dashboard's API; stores nothing."""
    from fetch.scrape import robots_verdict                # noqa: PLC0415
    ok, why = robots_verdict(url)
    print(f"  robots for {url}: {'ALLOWED' if ok else 'DISALLOWED'} — {why}")
    if not ok:
        return
    try:
        from playwright.sync_api import sync_playwright  # noqa: PLC0415
    except Exception as e:  # noqa: BLE001
        print(f"  playwright unavailable — {e}")
        return
    import re                                              # noqa: PLC0415
    seen, requests_seen, frames, dumped = [], [], [], []
    content = ""

    def _dump(body):
        # deep=True callers name keys whose VALUES matter (a query, a contract): print them, and
        # every 0x address anywhere in the body.
        txt = json.dumps(body)
        for k in dump_keys:
            for m in re.finditer(r'"' + re.escape(k) + r'"\s*:\s*("(?:[^"\\]|\\.){0,600}"|\{[^{}]{0,600}\}|-?\d+)', txt):
                dumped.append(f"{k} = {m.group(1)[:600]}")
        for a in sorted(set(re.findall(r"0x[0-9a-fA-F]{40}", txt)))[:30]:
            dumped.append(f"address {a}")

    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = b.new_page(user_agent=_ua()["User-Agent"])

        def grab(resp):
            if "json" in (resp.headers.get("content-type") or ""):
                try:
                    body = resp.json()
                except Exception:  # noqa: BLE001
                    return
                txt = json.dumps(body)[:200000]
                hits = [w for w in wanted if w in txt]
                keys = sorted(body)[:15] if isinstance(body, dict) else f"list[{len(body)}]"
                seen.append((resp.url.split("?")[0], keys, hits))
                if deep and (hits or dump_keys):
                    _dump(body)
                if save_to is not None and hits:
                    # kept for the next probe (geod_stake_recipient) — local, never committed
                    save_to.mkdir(parents=True, exist_ok=True)
                    (save_to / f"capture-{len(list(save_to.glob('capture-*.json')))}.json").write_text(
                        json.dumps({"url": resp.url.split("?")[0], "body": body}))

        def req(r):
            # EVERY request, not only JSON answers: a GraphQL POST, an RPC call, a websocket upgrade.
            if deep and r.resource_type in ("xhr", "fetch", "websocket", "eventsource", "other"):
                requests_seen.append((r.method, r.url.split("?")[0], (r.post_data or "")[:300]))

        def ws(sock):
            sock.on("framereceived", lambda f: frames.append((sock.url, str(f)[:300]))
                    if any(w in str(f) for w in wanted) or len(frames) < 5 else None)
        pg.on("response", grab)
        if deep:
            pg.on("request", req)
            pg.on("websocket", ws)
        pg.goto(url, wait_until="networkidle", timeout=60000)
        if deep:
            pg.wait_for_timeout(5000)
            content = pg.content()
        b.close()
    for u, k, h in seen:
        print(f"  JSON {u}\n       keys {k}{'  MATCHES ' + ', '.join(h) if h else ''}")
    print(f"  {len(seen)} JSON response(s). PASTE BACK the ones that MATCH.")
    if deep:
        for m_, u, body in requests_seen:
            print(f"  REQ {m_} {u}" + (f"  body {body!r}" if body else ""))
        for u, f in frames[:20]:
            print(f"  WS {u}: {f!r}")
        for w in wanted:
            for m in list(re.finditer(re.escape(w), content))[:3]:
                print(f"  HTML {w!r}: ...{content[max(0, m.start() - 150):m.end() + 150]!r}...")
        for d in dumped[:60]:
            print(f"  VALUE {d}")
        print(f"  {len(requests_seen)} request(s), {len(frames)} websocket frame(s), HTML {len(content):,} chars.")


def aethir_dashboard_xhr():
    """E: the supply-metric page's own API — GPUs/containers (433704), countries (94), TFLOPs
    (38509114), and any utilisation / rented / revenue / ARR field."""
    head("AETHIR — dashboard.aethir.com/protocol/supply-metric: find the underlying endpoint")
    # 2026-09-30: the first capture saw 0 JSON responses — so every request (GraphQL POSTs
    # included), websocket frames and the rendered HTML are searched too.
    _xhr_capture("https://dashboard.aethir.com/protocol/supply-metric",
                 ("433704", "433,704", "38509114", "38,509,114", "utiliz", "utilis", "rented",
                  "revenue", "arr", "ARR"), deep=True)
    print("  If nothing matches: supply_units stays a MONTHLY MANUAL row from Jake (manual_overrides.csv).")


def aethir_pages():
    """Jake's probes2 4 / probes3 2 (2026-09-30): every numeric field in the server-rendered (Next.js
    RSC) payload of Aethir's supply, demand, on-chain and overview pages; for the fields that
    matter, the SHAPE the adapter sees (scalar, or a dated series: dates, spacing, whether it ever
    falls) and the human text printed beside it in the payload (label, tooltip, unit) — what
    settles whether totalRunningHours is cumulative, what capacity it is measured against, and
    whether `amount` / `earning` are USD revenue. Then the Ethereum wrapper's ATH, veAethir's
    supply and the two ve pools' supply() read NOW, beside the page's ai/gaming/edge parts — how
    the wrapper relates to the dashboard's totalStaked."""
    from fetch import aethir_pages as ap                   # noqa: PLC0415
    from fetch.scrape import robots_verdict                # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    head("AETHIR — numeric fields in each dashboard page's server-rendered payload")
    hints = ("used", "rent", "util", "occup", "revenue", "fee", "earn", "income", "arr", "demand", "hours")
    focus = ("totalStaked", "aiStaked", "gamingStaked", "edgeStaked", "idcStaked", "athCirculatingSupply",
             "emitted", "baseRewardDistributed", "bonusRewardDistributed", "airdropRewardDistributed",
             "numberDelegatedCheckers", "totalRunningHours", "totalOnlineHours", "totalMonthlyCapacity",
             "amount", "earning", "reward", "service")
    parts: dict = {}
    pages: dict = {}
    for page in ("protocol/supply-metric", "protocol/demand-metric", "protocol/onchain-metric",
                 "protocol/overview", "overview", "protocol/ecosystem"):
        url = f"https://dashboard.aethir.com/{page}"
        ok, why = robots_verdict(url)
        if not ok:
            print(f"  {page}: robots DISALLOWS — {why}")
            continue
        try:
            r = requests.get(url, headers=_ua(), timeout=TIMEOUT)
        except Exception as e:  # noqa: BLE001
            print(f"  {page}: UNREACHABLE — {e}")
            continue
        html = r.text
        f = ap.fields(html)
        print(f"\n  {page}: HTTP {r.status_code}, {len(f)} numeric field(s)")
        if r.status_code == 200:
            pages[page] = html
        for arr in ("stakeHistory", "emissionStakeRewardSchedule"):
            got_a = ap.array_objects(html, arr)
            if not isinstance(got_a, str):
                print(f"    [{arr}] {len(got_a)} element(s); keys {sorted({k for o in got_a for k in o})}; "
                      f"first {got_a[:2]}; last {got_a[-1:]}")
        for k, vals in sorted(f.items()):
            mark = "  <-- CANDIDATE" if any(h in k.lower() for h in hints) else ""
            print(f"    {k} = {vals[:4]}{' (+' + str(len(vals) - 4) + ' more)' if len(vals) > 4 else ''}{mark}")
        for k in focus:
            if k not in f:
                continue
            got = ap.reading(html, k)
            if isinstance(got, str):
                shape = got
            elif got[0] == "scalar":
                shape = f"SCALAR {got[1]:,.2f}"
            else:
                pts = got[1]
                gaps = pd.Series([(b[0] - a[0]).days for a, b in zip(pts, pts[1:])])
                rising = all(b[1] >= a[1] for a, b in zip(pts, pts[1:]))
                shape = (f"SERIES of {len(pts)}: {pts[0][0].date()} {pts[0][1]:,.2f} .. {pts[-1][0].date()} "
                         f"{pts[-1][1]:,.2f}; median gap {gaps.median():g} d; never falls: {rising}; "
                         f"sum {sum(v for _, v in pts):,.2f}")
                if len(pts) <= 40:
                    shape += "\n        all: " + ", ".join(f"{d.date()} {v:,.0f}" for d, v in pts)
            cur_, pts_, why_ = ap.current_and_series(html, k)
            print(f"       current (tile) {cur_ if cur_ is None else f'{cur_:,.2f}'}; chart "
                  f"{len(pts_) if pts_ else 0} point(s){'; ' + why_ if why_ else ''}")
            if page.endswith("onchain-metric") and cur_ is not None:
                parts[k] = cur_
            print(f"    >> {k}: {shape}")
            print(f"       labels near it: {ap.labels_near(html, k) or '(none found)'}")
            if k == "emitted" or (isinstance(got, str) and "beside a date" in got):
                objs = [o for o in ap.rsc_objects(html) if k in o][:3]
                print(f"       raw objects carrying it (keys reveal the date axis): {objs}")
            for c in ap.context(html, k, width=160, limit=1):
                print(f"       context: …{c}…")
    # THE WRAPPER BESIDE THE PAGE'S PARTS, read now (Ethereum).
    ath = "0xbe0Ed4138121EcFC5c0E56B40517da27E6c5226B"
    wrapper = "0x3f69Bb14860f7F3348Ac8A5f0D445322143F7feE"
    ve = "0x1B49F587feca530a7Bf7Cf2bD3fBda780e1B7490"
    w = _bal(ath, wrapper, "ethereum")
    vs = _uint(ve, "0x18160ddd", "ethereum")
    sup = {k: _uint(AETHIR_POOLS[k], "0x047fc9aa", "ethereum") for k in ("Gaming Pool", "AI Pool")}
    fm = lambda v: "n/a" if v is None else f"{v / 1e18:,.0f}"       # noqa: E731
    print(f"\n  ON-CHAIN NOW: wrapper ATH {fm(w)}; veAethir totalSupply {fm(vs)}; Gaming pool supply() "
          f"{fm(sup['Gaming Pool'])}; AI pool supply() {fm(sup['AI Pool'])}")
    if parts:
        g_, a_, e_ = (parts.get(k) for k in ("gamingStaked", "aiStaked", "edgeStaked"))
        if None not in (g_, a_, e_) and w:
            wt = w / 1e18
            print(f"  page ai+gaming {a_ + g_:,.0f} ({(a_ + g_) / wt - 1:+.2%} vs wrapper); ai+gaming+edge "
                  f"{a_ + g_ + e_:,.0f} ({(a_ + g_ + e_) / wt - 1:+.2%} vs wrapper)")
            if sup["Gaming Pool"] and sup["AI Pool"]:
                print(f"  page gamingStaked {g_:,.0f} vs Gaming pool supply() {sup['Gaming Pool'] / 1e18:,.0f}; "
                      f"page aiStaked {a_:,.0f} vs AI pool supply() {sup['AI Pool'] / 1e18:,.0f}")
        if "totalStaked" in parts:
            four = ("idcStaked", "aiStaked", "gamingStaked", "edgeStaked")
            missing = [k for k in four if parts.get(k) is None]
            if missing:
                # Jake's probes4: a part that was not read is NAMED, never summed as zero.
                print(f"  page totalStaked {parts['totalStaked']:,.0f}: no sum — no current figure for "
                      f"{', '.join(missing)}")
            else:
                s_ = sum(parts[k] for k in four)
                print(f"  page totalStaked {parts['totalStaked']:,.0f} vs sum of the four parts {s_:,.0f} "
                      f"({s_ / parts['totalStaked'] - 1:+.2%}): " + ", ".join(f"{k} {parts[k]:,.0f}" for k in four))
    # LABELLED FIGURES (Jake's PDFs, 2026-10-01): which payload key each label resolves to, by value.
    import config                                          # noqa: PLC0415
    lab = config.PROJECT_BY_NAME["Aethir"]["dashboard_pages"]["labelled"]
    resolved = {}
    print("\n  LABELLED FIGURES -> payload keys (pin these in config `labelled`):")
    for fid, spec_ in lab.items():
        if spec_.get("granularity"):
            continue
        got_ = ap.resolve_scalar(spec_, pages)
        if not isinstance(got_, str):
            resolved[fid] = got_
        print(f"    {spec_['label']}: " + (got_ if isinstance(got_, str) else f"{got_[0]} `{got_[1]}` {got_[2]:,.4f}"))
    for fid, spec_ in lab.items():
        if not spec_.get("granularity"):
            continue
        got_ = ap.resolve_series(spec_, pages, resolved)
        print(f"    {spec_['label']}: " + (got_ if isinstance(got_, str) else
              f"{got_[0]} `{got_[1]}` {len(got_[2])} point(s) {got_[2][0][0].date()}..{got_[2][-1][0].date()}"))
    print("\n  PASTE BACK all lines. Utilisation and revenue are wired only from a label that says what the"
          "\n  figure is, its unit and whether it is cumulative.")


def maple_ssf_history():
    """H: the transparency page's SSF chart — the embedded series (Astro island props) holding the
    SSF's SYRUP balance by date, and the monthly buyback list on the same page."""
    head("MAPLE — transparency page: the SSF SYRUP balance series")
    import re                                              # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    from fetch.scrape import robots_verdict                # noqa: PLC0415
    url = (config.PROJECT_BY_NAME["Maple"].get("maple_transparency") or {}).get("url") \
        or "https://maple.finance/transparency"
    ok, why = robots_verdict(url)
    print(f"  robots for {url}: {'ALLOWED' if ok else 'DISALLOWED'} — {why}")
    if not ok:
        return
    html = requests.get(url, headers=_ua(), timeout=TIMEOUT).text
    for m in re.finditer(r'props="([^"]{0,200000})"', html):
        blob = m.group(1).replace("&quot;", '"')
        if any(w in blob for w in ("SSF", "Strategic", "ssf", "syrup", "SYRUP")):
            dates = re.findall(r"20\d\d-\d\d-\d\d", blob)
            print(f"  island props {len(blob):,} chars, {len(dates)} dates ({dates[:1]}..{dates[-1:]}); "
                  f"head: {blob[:300]}")
    # 2026-09-30: the unwrapped series the adapter stores (fetch/maple_transparency.ssf_series).
    from fetch import maple_transparency as mt              # noqa: PLC0415
    for props in mt.islands(html):
        ds = props.get("datasets")
        if isinstance(ds, dict):
            for k, rows in ds.items():
                n = len(rows) if isinstance(rows, list) else 0
                print(f"  dataset {k}: {n} points; first {rows[:1] if n else None}; last {rows[-1:] if n else None}")
    got = mt.ssf_series(html)
    if isinstance(got, str):
        print(f"  ssf_series: {got}")
    else:
        pts, key = got
        print(f"  ssf_series -> dataset {key}: {len(pts)} day(s) {pts[0][0].date()}..{pts[-1][0].date()}")
        rel, skipped = mt.ssf_release(pts, mt.parse(html)["buybacks"], pd.Timestamp.now().normalize())
        for d, v in rel:
            print(f"    release {d.date()}: {v:,.2f} SYRUP")
        for w in skipped:
            print(f"    skipped {w}")
    print("  PASTE BACK each island line that names the SSF.")


def maple_ssf_lp_test():
    """Jake's probes3 3a-c (2026-09-30): IS THE SSF A LIQUIDITY POSITION? Last week SYRUP rose ~20%,
    SSF syrupHoldings fell 5.4% and liquidAssetsUsd rose 10.5% — the shape of a constant-product
    pool (sqrt(1.2) = +9.5%). Regress the daily SYRUP change and the daily liquidAssetsUsd change on
    the daily log price change over every day the page serves (fetch/maple_transparency.lp_fit),
    with the page's OWN price series where it has one, else this store's CoinGecko price_usd.
    Verdict by the declared rule (config Maple.ssf_lp_test). Reads only."""
    import sqlite3                                         # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    from fetch import maple_transparency as mt             # noqa: PLC0415
    from fetch.scrape import robots_verdict                # noqa: PLC0415
    head("MAPLE — is the SSF a constant-product liquidity position? (daily regression on price)")
    rule = config.PROJECT_BY_NAME["Maple"]["ssf_lp_test"]
    url = "https://maple.finance/transparency"
    ok, why = robots_verdict(url)
    print(f"  robots for {url}: {'ALLOWED' if ok else 'DISALLOWED'} — {why}")
    if not ok:
        return
    html = requests.get(url, headers=_ua(), timeout=TIMEOUT).text
    df = mt.ssf_frame(html)
    if isinstance(df, str):
        print(f"  {df}")
        return
    got = mt.price_series(html)
    if isinstance(got, str):
        print(f"  the page's own price: {got} — using this store's CoinGecko price_usd instead")
        try:
            px = pd.read_sql_query("SELECT date, value FROM metrics WHERE project='Maple' AND metric='price_usd'",
                                   sqlite3.connect("metrics.db"))
            price = px.assign(date=pd.to_datetime(px["date"]).dt.normalize()).groupby("date")["value"].last()
            where = "metrics.db price_usd (CoinGecko)"
        except Exception as e:  # noqa: BLE001
            print(f"  no price series at all — {e}")
            return
    else:
        price, where = got
    df = df.assign(price=df["day"].map(price))
    print(f"  SSF: {len(df)} day(s) {df['day'].min().date()}..{df['day'].max().date()}; price from {where}, "
          f"{df['price'].notna().sum()} day(s) matched")
    verdicts = {}
    for label, part in (("ALL DAYS", df), ("LAST 90 DAYS", df[df["day"] > df["day"].max() - pd.Timedelta(days=90)])):
        r = mt.lp_fit(part, rule)
        verdicts[label] = r.get("verdict")
        if r.get("verdict") is None:
            print(f"  {label}: {r['why']}")
            continue
        print(f"\n  {label} ({r['n']} daily changes, {r['first'].date()}..{r['last'].date()}):")
        print(f"    d(syrup) on dlnP: slope {r['slope_syrup']:,.0f}, R2 {r['r2_syrup']:.3f}  -> implied LP "
              f"{r['x_lp']:,.0f} SYRUP")
        print(f"    d(usd)   on dlnP: slope {r['slope_usd']:,.0f}, R2 {r['r2_usd']:.3f}  -> implied LP "
              f"${r['y_lp']:,.0f}")
        print(f"    the two sides at the mean price ${r['mean_price']:.4f}: {r['size_agreement']:.2f}x (1.00 = "
              f"one x*y=k position)")
        print(f"    d(usd) on -price x d(syrup): slope {r['swap_slope']:.3f}, R2 {r['r2_swap']:.3f} (1 = every "
              f"SYRUP change swapped at market)")
        print(f"    VERDICT by the declared rule: {'LP CONFIRMED' if r['verdict'] else 'NOT CONFIRMED'} — {r['why']}")
    # THE VERDICT ACTUALLY REACHED (Jake's probes4, 2026-10-01: the old closing lines printed "LP
    # CONFIRMED on ALL DAYS" whatever the fit said — R2 0.11/0.05 all days, 0.39/0.43 last 90).
    word = {True: "LP CONFIRMED", False: "NOT CONFIRMED", None: "NOT DECIDED (too few days)"}
    print("\n  OVERALL: " + "; ".join(f"{k}: {word[v]}" for k, v in verdicts.items()))
    if verdicts.get("ALL DAYS") is True:
        print("  The SSF's holding changes fit price-driven rebalancing on all days.")
    else:
        print("  The constant-product LP hypothesis is NOT supported on all days. pool_release stays N/A on its\n"
              "  own ground: no emission programme runs (MIP-019 sunset; Drips ended — config\n"
              "  Maple.pool_release_tokens_blocked). See Maple.ssf_selling_question for the open question.")
    print("  PASTE BACK all lines.")


def maple_drips():
    """Jake's probes3 3c (2026-09-30): Maple's ACTUAL SYRUP reward emissions, from syrupDrip
    0x509712F368255E92410893Ba2E488f40f7E986EA (maple-labs/address-registry@3df2052
    MapleAddressRegistryETH.md:273), a merkle distributor (maple-labs/syrup-utils@87debb1
    contracts/interfaces/ISyrupDrip.sol:16-40): Claimed(uint256 indexed id, address indexed account,
    uint256 amount) and Staked(uint256 indexed id, address indexed account, uint256 assets, uint256
    shares) pay SYRUP out; Reclaimed(address indexed account, uint256 amount) returns what was not
    claimed. Drips ended with Season 12 (Q4 2025; claims 18 Jan-18 Feb 2026, maple-docs
    drips-rewards.md:7-20). Monthly sums, so the emission stream and its end are measured."""
    import pandas as pd                                    # noqa: PLC0415
    from eth_utils import keccak                          # noqa: PLC0415
    head("MAPLE — SYRUP paid out by syrupDrip (Claimed + Staked, less Reclaimed), by month")
    drip = "0x509712F368255E92410893Ba2E488f40f7E986EA"
    rows = []
    for ev, word in (("Claimed(uint256,address,uint256)", 0), ("Staked(uint256,address,uint256,uint256)", 0),
                     ("Reclaimed(address,uint256)", 0)):
        t0 = "0x" + keccak(text=ev).hex().removeprefix("0x")
        logs, detail = explorer_logs(1, drip, [t0])
        print(f"  {ev.split('(')[0]}: {detail}")
        for lg in logs or ():
            data = lg["data"][2:]
            amt = int(data[word * 64:(word + 1) * 64], 16) / 1e18
            ts = pd.Timestamp(int(lg["timeStamp"]), unit="s")
            rows.append((ts.to_period("M"), ev.split("(")[0], amt))
    if not rows:
        print("  no events read — set ETHERSCAN_API_KEY in .env")
        return
    t = pd.DataFrame(rows, columns=["month", "event", "syrup"]).pivot_table(
        index="month", columns="event", values="syrup", aggfunc="sum", fill_value=0.0)
    for c in ("Claimed", "Staked", "Reclaimed"):
        if c not in t:
            t[c] = 0.0
    t["paid_out"] = t["Claimed"] + t["Staked"] - t["Reclaimed"]
    print("  " + t.round(0).to_string().replace("\n", "\n  "))
    print(f"  last month with a payout: {t[t['paid_out'] > 0].index.max()}. PASTE BACK: this is the candidate "
          f"emissions_tokens route for Maple (monthly, pre-minted SYRUP distributed).")


def maple_ssf_inflows():
    """Jake's probes2 3c (2026-09-30): the SSF's net change came out NEGATIVE for 2025-11 and 2026-07
    — it took in more SYRUP than that month's buybacks. For each such month: the days the SSF
    series jumped up, and the SYRUP transfers INTO Maple's treasury (daoMultisig) on those days
    with each sender, so every inflow can be classified before the release is used. Also Maple's
    own monthly revenue beside DefiLlama's (3b). Reads only; the key is never printed."""
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    from fetch import maple_transparency as mt             # noqa: PLC0415
    from fetch.scrape import robots_verdict                # noqa: PLC0415
    head("MAPLE — SSF inflows beyond the buybacks; revenue vs DefiLlama")
    url = "https://maple.finance/transparency"
    ok, why = robots_verdict(url)
    print(f"  robots for {url}: {'ALLOWED' if ok else 'DISALLOWED'} — {why}")
    if not ok:
        return
    html = requests.get(url, headers=_ua(), timeout=TIMEOUT).text
    got = mt.ssf_series(html)
    if isinstance(got, str):
        print(f"  ssf_series: {got}")
        return
    pts, key = got
    h = pd.Series(dict(pts)).sort_index()
    bb = mt.parse(html)["buybacks"]
    now = pd.Timestamp.now().normalize()
    zeros, zwhy = mt.buyback_zero_months(bb, list(bb["month"]), now)
    rel, skipped = mt.ssf_release(pts, bb, now, zeros)
    neg = [(d, v) for d, v in rel if v < 0]
    print(f"  SSF dataset {key}: {len(h)} day(s) {h.index[0].date()}..{h.index[-1].date()}; last {h.iloc[-1]:,.2f}")
    print(f"  buyback zeros: {', '.join(f'{m:%Y-%m}' for m in zeros) or 'none'} — {zwhy}")
    # THE COMPLETE MONTHLY PICTURE (Jake, 2026-09-30): every month since the first visible buyback
    bought = {r.month: float(r.syrup) for r in bb.itertuples()}
    bought.update({m: 0.0 for m in zeros})
    hd = dict(pts)
    print("  month     holdings at start    holdings at end     change     bought      net outflow")
    for d, v in rel:
        m0 = d.to_period("M").to_timestamp()
        m1 = m0 + pd.offsets.MonthBegin(1)
        b = bought.get(m0)
        print(f"  {m0:%Y-%m} {hd[m0]:>19,.0f} {hd[m1]:>18,.0f} {hd[m1] - hd[m0]:>+12,.0f} "
              f"{b:>11,.0f}{' (0)' if m0 in zeros else '    '} {v:>+14,.0f}{'  <-- NEGATIVE' if v < 0 else ''}")
    for w in skipped:
        print(f"  skipped {w}")
    print(f"  months with a NEGATIVE net outflow (an inflow beyond the buybacks): "
          f"{', '.join(f'{d:%Y-%m} {v:,.0f}' for d, v in neg) or 'none'}")
    # every island key that is not a chart dataset: a transactions list would show senders
    for props in mt.islands(html):
        other = [k for k in props if k != "datasets"]
        if other:
            print(f"  island keys besides datasets: {other[:15]}")
    p = config.PROJECT_BY_NAME["Maple"]
    token = p["contracts"]["token"]["address"]
    treasury = p["contracts"]["treasury"]["address"]
    known = {c["address"].lower(): k for k, c in p["contracts"].items()}
    key_ = os.environ.get("ETHERSCAN_API_KEY", "").strip()
    api = "https://api.etherscan.io/v2/api"

    def es(params):
        return requests.get(api, params={"chainid": 1, **params, "apikey": key_}, headers=_ua(),
                            timeout=TIMEOUT).json()
    for m, v in neg:
        start = m.to_period("M").to_timestamp()
        month = h[(h.index >= start - pd.Timedelta(days=1)) & (h.index <= m)]
        jumps = month.diff().dropna()
        jumps = jumps[jumps > 0].sort_values(ascending=False).head(8)
        print(f"\n  {m:%Y-%m}: net {v:,.0f}; the largest daily RISES in SSF holdings:")
        for d, x in jumps.items():
            print(f"    {d.date()}: +{x:,.2f} SYRUP")
        if not key_:
            print("    (no ETHERSCAN_API_KEY — the treasury's SYRUP inflows are not listed)")
            continue
        try:
            b0 = es({"module": "block", "action": "getblocknobytime", "timestamp": int(start.timestamp()),
                     "closest": "after"})["result"]
            b1 = es({"module": "block", "action": "getblocknobytime",
                     "timestamp": int((m + pd.Timedelta(days=1)).timestamp()), "closest": "before"})["result"]
            txs = es({"module": "account", "action": "tokentx", "contractaddress": token, "address": treasury,
                      "startblock": b0, "endblock": b1, "sort": "asc"}).get("result") or []
        except Exception as e:  # noqa: BLE001
            print(f"    Etherscan UNREACHABLE — {e}")
            continue
        ins = [t for t in txs if isinstance(t, dict) and t.get("to", "").lower() == treasury.lower()]
        print(f"    SYRUP transfers INTO the treasury {treasury} that month: {len(ins)}")
        for t in sorted(ins, key=lambda t: -int(t["value"]))[:15]:
            day = pd.Timestamp(int(t["timeStamp"]), unit="s").date()
            frm = t["from"]
            print(f"      {day} {int(t['value']) / 1e18:>16,.2f} SYRUP from {frm} "
                  f"{('(' + known[frm.lower()] + ')') if frm.lower() in known else ''} tx {t['hash'][:12]}…")
    # 3b: Maple's own monthly revenue beside DefiLlama's
    rs = mt.revenue_series(html)
    if isinstance(rs, str):
        print(f"\n  revenue_series: {rs}")
        return
    rev, rkey = rs
    try:
        ll = requests.get("https://api.llama.fi/summary/fees/maple", params={"dataType": "dailyRevenue"},
                          headers=_ua(), timeout=TIMEOUT).json().get("totalDataChart") or []
        dl = pd.Series({pd.Timestamp(int(t), unit="s"): float(v) for t, v in ll})
        dl = dl.groupby(dl.index.to_period("M")).sum()
    except Exception as e:  # noqa: BLE001
        dl = pd.Series(dtype=float)
        print(f"  DefiLlama UNREACHABLE — {e}")
    print(f"\n  Maple's own monthly revenue (dataset {rkey}) vs DefiLlama's, same month:")
    for d, v in rev[-14:]:
        other = dl.get(d.to_period("M"))
        ratio = f"{v / other:.2f}x" if other else "n/a"
        print(f"    {d:%Y-%m}: Maple ${v:>14,.2f}   DefiLlama ${other if other is not None else float('nan'):>14,.2f}   {ratio}")
    print("  PASTE BACK all lines: each inflow's sender decides how the negative months are classified.")


def blockworks_geodnet():
    """D1 (cross-check only): Blockworks' GEODNET staking-flow chart endpoint, robots-checked. Not
    wired: its terms are unread (licensing register)."""
    head("GEODNET — Blockworks staking-flow chart (cross-check only)")
    # 2026-09-30 (Jake: dashboard 326, visualizations 2669, 2573, 2575 matched stake/unstake):
    # print the visualizations' metadata — a query text, a contract address — so a contract can
    # be verified ON-CHAIN (~3.0M now, ~12M Nov 2025) and read directly; Blockworks is only the
    # pointer.
    _xhr_capture("https://app.blockworks.com/projects/geodnet/analytics/geodnet",
                 ("stake", "Stake", "unstake", "2669", "2573", "2575", "geod_stake"), deep=True,
                 dump_keys=("query", "sql", "queryText", "query_sql", "contract", "contractAddress",
                            "address", "source", "dataSource", "table", "description", "title"),
                 save_to=_blockworks_dir())
    print(f"  Matching JSON bodies saved under {_blockworks_dir()} for geod_stake_recipient.")
    print("  PASTE BACK the VALUE lines: a contract address there is checked on-chain before any wiring.")


def _blockworks_dir():
    from fetch.logcache import LogCache                    # noqa: PLC0415
    return LogCache().root / "blockworks-geodnet"


def _blockworks_rows() -> list[dict]:
    """Rows carrying geod_stake from the saved Blockworks captures (query 1243, 'geodnet-issuance-
    burn-stake'), or from $GEODNET_BLOCKWORKS_CSV if Jake exported the query instead."""
    import csv                                             # noqa: PLC0415
    path = os.environ.get("GEODNET_BLOCKWORKS_CSV", "").strip()
    if path:
        with open(path, newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))
    rows = []

    def walk(x):
        if isinstance(x, dict):
            if "geod_stake" in x:
                rows.append(x)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    for f in sorted(_blockworks_dir().glob("capture-*.json")):
        try:
            walk(json.loads(f.read_text()))
        except ValueError:
            continue
    return rows


def _bw_days(values) -> "pd.Series":
    """Blockworks' date column as UTC days. ** Jake's probes3 run (2026-09-30): every date parsed as
    1970-01-01 ** — the column is a UNIX timestamp, and pd.to_datetime reads a bare number as
    NANOSECONDS. FIXED AGAIN 2026-10-05 (Jake: "fix its timestamp parsing"): the unit is decided PER
    VALUE by magnitude — seconds (< 1e11), milliseconds (< 1e14), microseconds (< 1e17), else
    nanoseconds — numbers that arrive as strings or floats ("1761955200.0") included; text dates of
    any common shape (ISO with or without a zone, "2025-11-01 00:00:00.000 UTC") are parsed per
    value. Values that parse before 2015 or after tomorrow are refused rather than used."""
    import pandas as pd                                    # noqa: PLC0415
    raw = pd.Series(list(values), dtype=object)
    num = pd.to_numeric(raw.map(lambda v: str(v).strip() if v is not None else v), errors="coerce")
    out = []
    for v, n in zip(raw, num):
        try:
            if pd.notna(n):
                a = abs(float(n))
                unit = "s" if a < 1e11 else "ms" if a < 1e14 else "us" if a < 1e17 else "ns"
                d = pd.to_datetime(float(n), unit=unit, utc=True)
            else:
                txt = str(v).strip().replace(" UTC", "+00:00")
                d = pd.to_datetime(txt, utc=True, format="mixed")
            out.append(d.tz_localize(None).normalize())
        except (ValueError, TypeError, OverflowError):
            out.append(pd.NaT)
    days = pd.Series(out, dtype="datetime64[ns]")
    good = days.dropna()
    if len(good):
        lo, hi = good.min(), good.max()
        if lo < pd.Timestamp("2015-01-01") or hi > pd.Timestamp.now().normalize() + pd.Timedelta(days=1):
            raise ValueError(f"dates parse to {lo.date()}..{hi.date()} — unit not recognised "
                             f"(sample {raw.head(3).tolist()})")
    return days


def _bw_frame(rows: list[dict]):
    """(DataFrame with a `day` column and numeric columns, date column used, why-not). The date
    column is the one that PARSES to plausible days for most rows — name-like candidates first —
    never simply the first key containing "time" (an "updated_time" or a duration would win)."""
    import pandas as pd                                    # noqa: PLC0415
    df = pd.DataFrame(rows)
    named = [k for k in df.columns if any(w in k.lower() for w in ("date", "day", "time", "block_time", "ts"))]
    best, best_n, errs = None, 0, []
    for k in named + [k for k in df.columns if k not in named]:
        try:
            d = _bw_days(df[k])
        except ValueError as e:
            errs.append(f"{k}: {e}")
            continue
        if d.notna().sum() > best_n and d.dropna().nunique() > 1:
            best, best_n, days = k, int(d.notna().sum()), d
    if best is None:
        return None, None, "no column parses to dates: " + "; ".join(errs[:4])
    df["day"] = days.values
    for c in df.columns:
        if c not in (best, "day"):
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.dropna(subset=["day"]).sort_values("day"), best, ""


_POLY_BLOCKS: dict = {}


def _polygon_block_at(ts: int) -> int | None:
    """First Polygon block at or after UNIX time `ts`, by binary search on block timestamps over
    the configured endpoints (keyed POLYGON_RPC_URL first). Etherscan's getblocknobytime timed
    out in Jake's run, so this needs no Etherscan. Cached per timestamp for the run."""
    if ts in _POLY_BLOCKS:
        return _POLY_BLOCKS[ts]
    for url in _rpcs_for("polygon"):
        try:
            hi = int(rpc(url, "eth_blockNumber")["result"], 16)

            def t(n):
                return int(rpc(url, "eth_getBlockByNumber", [hex(n), False])["result"]["timestamp"], 16)
            lo = max(hi - 40_000_000, 1)
            if t(lo) > ts:
                return None
            while lo < hi:
                mid = (lo + hi) // 2
                if t(mid) < ts:
                    lo = mid + 1
                else:
                    hi = mid
            _POLY_BLOCKS[ts] = lo
            return lo
        except Exception:  # noqa: BLE001
            continue
    return None


def _geod_day_logs(day, topics: list, es=None) -> tuple[list | None, str]:
    """GEOD Transfer logs on Polygon for one UTC day. Etherscan V2 first with retries (60s, then
    2s/4s/8s backoff) when a key is set; then the RPC route (POLYGON_RPC_URL first — Alchemy
    serves logs by block range), chunked and narrowed on the server's own range complaint."""
    import time                                            # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    geod = "0xAC0F66379A6d7801D7726d5a943356A172549Adb"
    t0 = int(pd.Timestamp(day).tz_localize("UTC").timestamp())
    b0, b1 = _polygon_block_at(t0), _polygon_block_at(t0 + 86_400)
    if b0 is None or b1 is None:
        return None, "no Polygon endpoint answered the block lookup"
    b1 -= 1
    if es is not None:
        out, why = [], ""
        for page in range(1, 11):
            res = None
            for wait in (0, 2, 4, 8):
                time.sleep(wait)
                try:
                    j = es({"module": "logs", "action": "getLogs", "address": geod, "fromBlock": b0,
                            "toBlock": b1, "page": page, "offset": 1000,
                            **{f"topic{i}": t for i, t in enumerate(topics) if t},
                            **({"topic0_1_opr": "and"} if len(topics) > 1 and topics[1] else {}),
                            **({"topic0_2_opr": "and"} if len(topics) > 2 and topics[2] else {})})
                    res = j.get("result") if isinstance(j.get("result"), list) else []
                    break
                except Exception as e:  # noqa: BLE001
                    why = str(e).split("?")[0]
            if res is None:
                out = None
                break
            out.extend(res)
            if len(res) < 1000:
                break
        if out is not None:
            return out, f"Etherscan, blocks {b0:,}-{b1:,}"
        print(f"    Etherscan failed after retries ({why}); trying the Polygon RPC route")
    logs, detail = eth_get_logs(geod, topics, b0, b1, chunk=2_000, chain="polygon", min_chunk=10)
    return logs, f"RPC, {detail}"


def geod_stake_recipient():
    """Jake's probes2 5 / probes3 4 (2026-09-30): Blockworks' query 1243 carries geod_stake /
    geod_unstake / geod_total_stake but names no staking address (only the GEOD token), so staking
    likely goes to an EOA. Take the days with the most distinctive geod_stake totals, sum each
    day's GEOD Transfer INFLOWS per recipient on Polygon, and print the recipients whose inflow
    matches; then compare the best candidate's balance with the latest geod_total_stake.

    probes3: (a) Blockworks' dates are UNIX timestamps — read as seconds/ms (_bw_days), never as
    nanoseconds (1970-01-01). (b) Etherscan timed out at 25s: Etherscan is retried with backoff,
    then the Polygon RPC route (POLYGON_RPC_URL/Alchemy) by block range. (c) On the 512,000-GEOD
    stake day the nearest recipient was 0x8FB9dd00… — GEODNET's own mining DISTRIBUTION wallet.
    So, for EVERY stake day, the two mining wallets' inflows (and senders) are compared with
    geod_stake and their outflows with geod_unstake: staking that flows through the mining
    wallets would explain why no staking contract exists — and would mean the mining wallets'
    balance fall (our pool_release) nets stake and unstake flows.

    Also compares the series' issuance and burn columns with this store's GEODNET release and burn
    (cross-check only — Blockworks' terms are unread). Reads only; keys never printed. Run
    blockworks_geodnet first (it saves the query's rows), or set GEODNET_BLOCKWORKS_CSV."""
    import pandas as pd                                    # noqa: PLC0415
    head("GEODNET — who receives the staked GEOD? (Blockworks geod_stake vs Polygon Transfer logs)")
    rows = _blockworks_rows()
    if not rows:
        print(f"  no Blockworks rows: run `check_offline_items.py blockworks_geodnet` first (saves to "
              f"{_blockworks_dir()}), or set GEODNET_BLOCKWORKS_CSV to an export of query 1243")
        return
    df, dkey, why = _bw_frame(rows)
    if df is None:
        print(f"  {why} (columns {sorted(rows[0])})")
        return
    print(f"  {len(df)} row(s) {df['day'].min().date()}..{df['day'].max().date()} (date column {dkey!r}, "
          f"sample {rows[0][dkey]!r}); columns {sorted(df.columns)[:20]}")
    stake = df.dropna(subset=["geod_stake"])
    stake = stake[stake["geod_stake"] > 0]
    # distinctive: large, and not round
    pick = stake.assign(frac=(stake["geod_stake"] % 1).abs()).sort_values(["geod_stake"], ascending=False)
    pick = pick[pick["frac"] > 0].head(5) if (pick["frac"] > 0).any() else pick.head(5)
    key = os.environ.get("ETHERSCAN_API_KEY", "").strip()
    geod = "0xAC0F66379A6d7801D7726d5a943356A172549Adb"
    topic = "0x" + __import__("eth_utils").keccak(text="Transfer(address,address,uint256)").hex().removeprefix("0x")
    api = "https://api.etherscan.io/v2/api"

    def es(params):
        return requests.get(api, params={"chainid": 137, **params, "apikey": key}, headers=_ua(),
                            timeout=60).json()
    es_ = es if key else None
    if not key:
        print("  no ETHERSCAN_API_KEY — Polygon RPC route only (set POLYGON_RPC_URL to a keyed endpoint)")
    votes: dict = {}
    for _, r in pick.iterrows():
        d = r["day"]
        logs, how = _geod_day_logs(d, [topic], es_)
        if logs is None:
            print(f"  {d.date()}: logs unavailable — {how}")
            continue
        inflow: dict = {}
        for lg in logs:
            to = "0x" + lg["topics"][2][-40:]
            inflow[to] = inflow.get(to, 0.0) + _hexint(lg["data"]) / 1e18
        target = float(r["geod_stake"])
        close = sorted(inflow.items(), key=lambda kv: abs(kv[1] - target))[:3]
        print(f"  {d.date()}: geod_stake {target:,.4f} ({len(logs)} transfers, {how}); nearest recipients "
              f"by inflow: " + "; ".join(f"{a} {v:,.4f} ({v / target:.4f}x)" for a, v in close))
        for a, v in close[:1]:
            votes[a] = votes.get(a, 0) + (abs(v - target) <= 1.0)
    if votes:
        best = max(votes, key=votes.get)
        print(f"\n  recipient matching geod_stake to within 1 GEOD on {votes[best]} of {len(pick)} day(s): {best}")
        w, _ = eth_call(geod, "0x70a08231" + best[2:].lower().rjust(64, "0"), chain="polygon")
        last = df.dropna(subset=["geod_total_stake"]).iloc[-1] if "geod_total_stake" in df else None
        print(f"  its GEOD balance now {'UNREACHABLE' if not w else f'{int(w, 16) / 1e18:,.2f}'}; Blockworks "
              f"geod_total_stake {'n/a' if last is None else f'{last.geod_total_stake:,.2f} on {last.day.date()}'}"
              f" (~3.0M now, ~12M Nov 2025 expected)")

    # (c) DOES STAKING FLOW THROUGH THE MINING WALLETS? Every stake/unstake day, both wallets.
    mining = {"mining 0xfa5f": "0xfa5fEd5cc2b6DD8F370651D17242C52Ed711B14F",
              "distribution 0x8FB9": "0x8FB9dd00B9a3D893dA96d444817d0b77330d5478"}
    print("\n  (c) the mining wallets on stake/unstake days — inflow vs geod_stake, outflow vs "
          "geod_unstake (distribution outflows include the daily miner rewards)")
    days = df[(df.get("geod_stake", 0).fillna(0) > 0) | (df.get("geod_unstake", 0).fillna(0) > 0)]
    days = days.sort_values("day").tail(int(os.environ.get("GEOD_STAKE_DAYS", "20")))
    matched = {"stake": 0, "unstake": 0}
    for _, r in days.iterrows():
        cells = []
        for label, addr in mining.items():
            pad = "0x" + addr[2:].lower().rjust(64, "0")
            ins, _h = _geod_day_logs(r["day"], [topic, None, pad], es_)
            outs, _h2 = _geod_day_logs(r["day"], [topic, pad, None], es_)
            if ins is None or outs is None:
                cells.append(f"{label}: logs unavailable")
                continue
            vin = sum(_hexint(x["data"]) for x in ins) / 1e18
            senders = sorted({"0x" + x["topics"][1][-40:] for x in ins})
            big = sorted((_hexint(x["data"]) / 1e18 for x in outs), reverse=True)[:3]
            st, us = float(r.get("geod_stake") or 0), float(r.get("geod_unstake") or 0)
            hit_in = st > 0 and abs(vin - st) <= 1.0
            hit_out = us > 0 and any(abs(v - us) <= 1.0 for v in big)
            matched["stake"] += hit_in
            matched["unstake"] += hit_out
            cells.append(f"{label}: in {vin:,.2f} from {len(senders)} sender(s) {senders[:3]}"
                         f"{' = geod_stake' if hit_in else ''}; largest out {[round(v, 2) for v in big]}"
                         f"{' ∋ geod_unstake' if hit_out else ''}")
        print(f"  {r['day'].date()}: stake {float(r.get('geod_stake') or 0):,.2f}, unstake "
              f"{float(r.get('geod_unstake') or 0):,.2f}\n      " + "\n      ".join(cells))
    print(f"  mining-wallet matches over {len(days)} day(s): stake {matched['stake']}, unstake "
          f"{matched['unstake']}. MOST DAYS MATCHING = staking flows through the mining wallets (no "
          f"separate contract; our pool_release then nets stake flows). FEW = a different recipient.")

    # cross-check: the series' issuance and burn columns vs this store's release and burn
    try:
        import sqlite3                                     # noqa: PLC0415
        con = sqlite3.connect("metrics.db")
        st = pd.read_sql_query("SELECT date, metric, value FROM metrics WHERE project='GEODNET' AND metric IN "
                               "('emissions_tokens','pool_release_tokens','gross_burn_tokens')", con)
        st["m"] = pd.to_datetime(st["date"]).dt.to_period("M")
        ours = st.groupby(["metric", "m"])["value"].sum().unstack(0)
        cols = [c for c in df.columns if any(w in c.lower() for w in ("issu", "burn"))]
        theirs = df.assign(m=df["day"].dt.to_period("M")).groupby("m")[cols].sum()
        both = ours.join(theirs, how="inner").tail(12)
        print("\n  monthly: this store's GEODNET release/burn vs Blockworks' issuance/burn columns (cross-check only)")
        print("  " + both.round(0).to_string().replace("\n", "\n  "))
    except Exception as e:  # noqa: BLE001
        print(f"  cross-check skipped — {e}")
    print("  PASTE BACK all lines. A recipient is wired as locked_tokens only after its balance is "
          "verified to track geod_total_stake.")


# Candidates from Jake's GEOD holder export (2026-10-05), with the balance it showed. NOT WIRED: the
# one whose balance tracks Blockworks' geod_total_stake (~12M Nov 2025 -> ~3.0M now) is wired as
# locked_tokens only after geod_stake_wallets shows it, month by month.
GEOD_STAKE_CANDIDATES = {
    "0x82146cf0f350c241757660fd803c73313b06d75c": 3_911_186,
    "0x0d0707963952f2fba59dd06f2b425ace40b492fe": 3_514_051,
    "0xe3b49ad54ca4ee65070f94324cf880ce9a045ccd": 3_122_500,
    "0x4da4f52a0f4212a881f3c03e4b1998f560ec17df": 3_061_102,
    "0x682ba846eed9934cc89ed89a350ea98781256b6f": 2_995_000,
    "0x237ae888ccb6c43628fd6a24ba48dd1bf65cbff0": 2_938_025,
    "0xe92e65049b3c2ca12806e9567b08895118c5a03f": 2_806_841,
}
# A wallet TRACKS the series when, on the months both exist, its balance is within TRACK_TOL of
# geod_total_stake on at least TRACK_SHARE of them, over at least TRACK_MIN_MONTHS months, and the
# series' peak month is within one month of the wallet's.
TRACK_TOL, TRACK_SHARE, TRACK_MIN_MONTHS = 0.10, 0.80, 10


def stake_wallet_verdict(balances: dict, series: dict) -> list[dict]:
    """balances {label: {month: GEOD}}, series {month: geod_total_stake} -> one row per label, best
    first: months compared, share within TRACK_TOL, median |ratio - 1|, both peak months, tracks?"""
    out = []
    for label, b in balances.items():
        common = sorted(m for m in b if m in series and b[m] is not None and series[m])
        if not common:
            out.append({"label": label, "months": 0, "within": 0.0, "median_err": None, "tracks": False,
                        "peak_wallet": None, "peak_series": None})
            continue
        errs = [abs(b[m] / series[m] - 1) for m in common]
        within = sum(e <= TRACK_TOL for e in errs) / len(errs)
        pw, ps = max(common, key=lambda m: b[m]), max(common, key=lambda m: series[m])
        months_apart = abs((pw.year - ps.year) * 12 + pw.month - ps.month)
        out.append({"label": label, "months": len(common), "within": within,
                    "median_err": sorted(errs)[len(errs) // 2], "peak_wallet": pw, "peak_series": ps,
                    "tracks": (len(common) >= TRACK_MIN_MONTHS and within >= TRACK_SHARE and months_apart <= 1)})
    return sorted(out, key=lambda r: (not r["tracks"], -r["within"], r["median_err"] if r["median_err"] is not None else 9))


def geod_stake_wallets():
    """Jake, 2026-10-05: seven candidates from his GEOD holder export (2.8-3.9M each). Each one's GEOD
    balance on Polygon at the first block of the 1st of every month, 2025-06 -> 2026-10 (ARCHIVE reads
    — POLYGON_RPC_URL, e.g. Alchemy; public RPCs serve recent state only), against Blockworks query
    1243's geod_total_stake on that day (the last value on or before it). Also the sum of all seven,
    in case staking is spread over several wallets. Reads only; keys never printed. Needs the saved
    Blockworks rows (blockworks_geodnet) or GEODNET_BLOCKWORKS_CSV."""
    import pandas as pd                                    # noqa: PLC0415
    head("GEODNET — staking-wallet candidates: monthly GEOD balance vs Blockworks geod_total_stake")
    rows = _blockworks_rows()
    if not rows:
        print(f"  no Blockworks rows: run `check_offline_items.py blockworks_geodnet` first (saves to "
              f"{_blockworks_dir()}), or set GEODNET_BLOCKWORKS_CSV to an export of query 1243")
        return
    df, dkey, why = _bw_frame(rows)
    if df is None:
        print(f"  {why}")
        return
    if "geod_total_stake" not in df:
        print(f"  no geod_total_stake column among {sorted(df.columns)[:20]}")
        return
    st = df.dropna(subset=["geod_total_stake"]).drop_duplicates("day", keep="last").set_index("day")["geod_total_stake"]
    print(f"  Blockworks: {len(st)} day(s) {st.index.min().date()}..{st.index.max().date()} (date column "
          f"{dkey!r}, sample {rows[0][dkey]!r}); peak {st.max():,.0f} on {st.idxmax().date()}, latest "
          f"{st.iloc[-1]:,.0f} on {st.index.max().date()}")
    months = list(pd.date_range("2025-06-01", "2026-10-01", freq="MS"))
    series = {}
    for m in months:
        before = st[st.index <= m]
        if len(before) and (m - before.index.max()).days <= 7:
            series[m] = float(before.iloc[-1])
    geod = "0xAC0F66379A6d7801D7726d5a943356A172549Adb"
    bal = {a: {} for a in GEOD_STAKE_CANDIDATES}
    for m in months:
        blk = _polygon_block_at(int(m.tz_localize("UTC").timestamp()))
        if blk is None:
            print(f"  {m.date()}: no Polygon endpoint answered the block lookup")
            continue
        for a in GEOD_STAKE_CANDIDATES:
            w, where = eth_call(geod, "0x70a08231" + a[2:].lower().rjust(64, "0"), block=hex(blk), chain="polygon")
            bal[a][m] = int(w, 16) / 1e18 if w and w != "0x" else None
            if w is None:
                print(f"  {m.date()} {a[:10]}: UNREADABLE at block {blk:,} — {str(where)[:160]} "
                      f"(an archive endpoint is needed: POLYGON_RPC_URL)")
    bal["SUM of all seven"] = {m: sum(bal[a][m] for a in GEOD_STAKE_CANDIDATES)
                               for m in months if all(bal[a].get(m) is not None for a in GEOD_STAKE_CANDIDATES)}
    short = {a: a[:10] for a in GEOD_STAKE_CANDIDATES}
    print(f"\n  {'month':<10} {'Blockworks':>13} " + " ".join(f"{short.get(k, 'SUM'):>12}" for k in bal))
    for m in months:
        print(f"  {str(m.date()):<10} {series.get(m, float('nan')):>13,.0f} "
              + " ".join(f"{(bal[k].get(m) if bal[k].get(m) is not None else float('nan')):>12,.0f}" for k in bal))
    print(f"\n  verdict (tracks = within {TRACK_TOL:.0%} on >= {TRACK_SHARE:.0%} of >= {TRACK_MIN_MONTHS} months "
          f"and the same peak month +-1):")
    ver = stake_wallet_verdict(bal, series)
    for r in ver:
        err = "n/a" if r["median_err"] is None else f"{r['median_err']:.1%}"
        pw = r["peak_wallet"].date() if r["peak_wallet"] is not None else "n/a"
        ps = r["peak_series"].date() if r["peak_series"] is not None else "n/a"
        print(f"  {'TRACKS ' if r['tracks'] else '       '} {r['label']}: {r['months']} month(s), "
              f"{r['within']:.0%} within {TRACK_TOL:.0%}, median error {err}, peak {pw} vs series {ps}")
    hits = [r["label"] for r in ver if r["tracks"]]
    print("\n  RESULT: " + (f"{', '.join(hits)} tracks geod_total_stake — paste these lines back; it is wired "
                            f"as locked_tokens with a 365-day archive backfill, replacing the manual 3,000,000."
                            if hits else "NO candidate (nor their sum) tracks geod_total_stake — the manual "
                                         "3,000,000 stays. Paste these lines back."))


def morpho_incentives():
    """J: is Morpho paying MORPHO now? Live Merkl campaigns rewarding MORPHO on Ethereum, and the
    Merkl distributor's MORPHO balance."""
    head("MORPHO — live MORPHO reward campaigns (Merkl) and the distributor's balance")
    morpho = "0x58D97B57BB95320F9a05dC918Aef65434969c2B2"
    try:
        j = requests.get("https://api.merkl.xyz/v4/campaigns",
                         params={"tokenAddress": morpho, "chainId": 1, "status": "LIVE"},
                         headers=_ua(), timeout=TIMEOUT).json()
        rows = j if isinstance(j, list) else j.get("campaigns") or []
        print(f"  live campaigns paying MORPHO: {len(rows)}")
        for c in rows[:10]:
            print(f"    {str(c)[:200]}")
    except Exception as e:  # noqa: BLE001
        print(f"  Merkl API UNREACHABLE — {e}")
    from eth_utils import keccak                          # noqa: PLC0415
    sel = "0x" + keccak(text="balanceOf(address)").hex()[:8] + "3Ef3D8bA38EBe18DB133cEc108f4D14CE00Dd9Ae".lower().rjust(64, "0")
    w, _ = eth_call(morpho, sel)
    print(f"  MORPHO held by Merkl's distributor: {int(w, 16) / 1e18:,.0f}" if w else "  balance UNREACHABLE")
    print("  PASTE BACK: zero live campaigns + a flat balance means Jake's reading holds.")


def settlement_sources():
    """B: which settlement-volume sources answer, and on what terms. The Artemis API route is RETIRED (Round G7 item 8):
    it is not called; the free legs of SETTLEMENT_REBUILD['Ethereum'] are probed instead."""
    import config                                          # noqa: PLC0415
    head("SETTLEMENT VOLUME — the free rebuild legs (the Artemis API route is retired)")
    r = config.ARTEMIS_SETTLEMENT["api"]["retired"]
    print(f"  Artemis API: RETIRED {r['on']} ({r['by']}): {r['why']} — not called")
    for leg, url in (("DEX (DefiLlama dexs, chain)", "https://api.llama.fi/overview/dexs/ethereum"),
                     ("NFT (DefiLlama nft-volume, chain)", "https://api.llama.fi/overview/nft-volume/ethereum")):
        try:
            resp = requests.get(url, params={"excludeTotalDataChart": "false", "excludeTotalDataChartBreakdown": "true"},
                                headers=_ua(), timeout=TIMEOUT)
            n = len((resp.json() or {}).get("totalDataChart") or []) if resp.ok else 0
            print(f"  {leg}: HTTP {resp.status_code}, {n} day(s)")
        except Exception as e:  # noqa: BLE001
            print(f"  {leg}: UNREACHABLE — {str(e)[:120]}")
    print("  P2P (BigQuery crypto_ethereum): `python check_offline_items.py eth_settlement_p2p` dry-runs the bytes first")
    _xhr_capture("https://visaonchainanalytics.com/", ("adjusted", "Adjusted", "volume"))


def plume_settlement_routes():
    """Jake, 2026-10-01: `--seed plume_settlement` (chain-wide v2, ~21,755 pages) ran 1h+ unfinished.
    MEASURES, on this machine, what each route would cost for the year, before the seed switches:
      A  v2 chain-wide token-transfers (today's route): 50 rows a call, one cursor (sequential)
      B  token-scoped tokentx (Etherscan-compatible): 10,000 rows a call, in-scope tokens only,
         + eth_getCode once per address (JSON-RPC batches)
      C  eth_getLogs on rpc.plume.org for the in-scope tokens' Transfer events: the node's max block
         range is found by trying 1,000,000 / 100,000 / 10,000 / 1,000 blocks; + the same getCode
      N  native PLUME (no Transfer event): advanced-filters per day — pages for yesterday
    and the explorer's rate limit from its x-ratelimit-* headers, with and without BLOCKSCOUT_API_KEY
    (the key is SENT to explorer.plume.org once, in the query, to see if it applies; never printed).
    About 40-60 calls in all, each paced >= 0.3 s apart."""
    import statistics
    import config                                          # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    from fetch.base import USER_AGENT                      # noqa: PLC0415
    head("PLUME settlement seed — what each route costs for a year (measured here)")
    spec = config.PROJECT_BY_NAME["Plume"]["settlement_rebuild"]
    base, cfg = spec["base"].rstrip("/"), spec["tokentx"]
    S = requests.Session()
    S.headers["User-Agent"] = USER_AGENT
    lat, seen_limits = {}, {}
    from fetch.base import query_params                    # noqa: PLC0415 — true/false/null, as Blockscout expects

    def call(kind, url, params=None, post=None, timeout=90):
        time.sleep(0.3)
        t = time.monotonic()
        r = (S.post(url, json=post, timeout=timeout) if post is not None
             else S.get(url, params=params, timeout=timeout))
        dt = time.monotonic() - t
        lat.setdefault(kind, []).append(dt)
        hs = {k.lower(): v for k, v in r.headers.items() if k.lower().startswith("x-ratelimit")}
        if hs:
            seen_limits[kind] = hs                       # the LAST answer's counters per endpoint
        return r, dt

    def limits(r):
        return {k: r.headers.get(k) for k in ("x-ratelimit-limit", "x-ratelimit-remaining", "x-ratelimit-reset")}

    # --- rate limit, with and without the key -------------------------------------------------
    r, dt = call("v2", f"{base}/api/v2/token-transfers", {"type": "ERC-20"})
    print(f"  v2 token-transfers: HTTP {r.status_code}, {dt:.2f}s, {len(r.content):,} bytes; limits {limits(r)}")
    sample = (r.json().get("items") or []) if r.ok else []
    key = os.environ.get("BLOCKSCOUT_API_KEY")
    if key:
        r2, dt2 = call("v2", f"{base}/api/v2/token-transfers", {"type": "ERC-20", "apikey": key})
        print(f"  ... with BLOCKSCOUT_API_KEY: HTTP {r2.status_code}, {dt2:.2f}s; limits {limits(r2)}")
        same = limits(r2).get("x-ratelimit-limit") == limits(r).get("x-ratelimit-limit")
        print("  KEY " + ("DOES NOT CHANGE the limit here — it is not an account key on this instance"
                          if same else "RAISES the limit here — it applies"))
    else:
        print("  BLOCKSCOUT_API_KEY not set — the keyed limit is not tested")
    nxt = r.json().get("next_page_params") if r.ok else None
    for _ in range(4):                                      # 250 transfers: the in-scope share
        if not nxt:
            break
        rr, _ = call("v2", f"{base}/api/v2/token-transfers", {"type": "ERC-20", **query_params(nxt)})
        if not rr.ok:
            break
        sample += rr.json().get("items") or []
        nxt = rr.json().get("next_page_params")
    # --- scope: tokens DefiLlama has ever priced ----------------------------------------------
    toks, params = [], {"type": "ERC-20"}
    for _ in range(int(cfg.get("scope_max_pages", 1000))):
        rr, _ = call("v2", f"{base}/api/v2/tokens", params)
        if not rr.ok:
            print(f"  token list: HTTP {rr.status_code}")
            break
        toks += [str(i.get("address_hash") or "").lower() for i in rr.json().get("items") or []]
        params = {"type": "ERC-20", **query_params(rr.json().get("next_page_params"))}
        if not rr.json().get("next_page_params"):
            break
    toks = sorted(set(t for t in toks if t) | {str((i.get("token") or {}).get("address_hash") or "").lower()
                                                 for i in sample} - {""})
    priced = set()
    for i in range(0, len(toks), 50):
        rr, _ = call("llama", f"{spec['price_api']}/prices/first/" + ",".join(f"{spec['chain_key']}:{a}" for a in toks[i:i + 50]))
        if rr.ok:
            priced |= {c.split(":", 1)[1].lower() for c in (rr.json().get("coins") or {})}
    share = (sum(str((i.get("token") or {}).get("address_hash") or "").lower() in priced for i in sample) / len(sample)
             if sample else None)
    per_day = 2_980                                          # Jake's measure, ERC-20 transfers a day
    print(f"  SCOPE: {len(priced)} of {len(toks)} candidate tokens DefiLlama has ever priced; "
          f"{share:.0%} of the last {len(sample)} transfers are in them" if share is not None else "  SCOPE: no sample")
    for t in sorted(priced)[:30]:
        rr, _ = call("v2", f"{base}/api/v2/tokens/{t}/counters")
        c = rr.json() if rr.ok else {}
        print(f"    {t}  all-time transfers {c.get('transfers_count')}, holders {c.get('token_holders_count')}")
    # --- B: one tokentx call over the last day for the busiest in-scope token -----------------
    rr, _ = call("api", f"{base}/api", {"module": "block", "action": "getblocknobytime",
                                         "timestamp": int(time.time()) - 86_400, "closest": "after"})
    b_day = int(((rr.json() or {}).get("result") or {}).get("blockNumber") or 0) if rr.ok else 0
    rr, _ = call("api", f"{base}/api", {"module": "block", "action": "getblocknobytime",
                                         "timestamp": int(time.time()) - 365 * 86_400, "closest": "after"})
    b_year = int(((rr.json() or {}).get("result") or {}).get("blockNumber") or 0) if rr.ok else 0
    busiest = max(priced, key=lambda t: sum(str((i.get("token") or {}).get("address_hash") or "").lower() == t
                                            for i in sample), default=None)
    tt_rows, addrs = [], set()
    if busiest and b_day:
        rr, dt = call("tokentx", f"{base}/api", {"module": "account", "action": "tokentx", "contractaddress": busiest,
                                                  "startblock": b_day, "endblock": 99_999_999_999, "sort": "asc",
                                                  "page": 1, "offset": int(cfg["offset"])}, timeout=180)
        tt_rows = (rr.json().get("result") or []) if rr.ok and isinstance(rr.json().get("result"), list) else []
        addrs = {str(x.get(k)).lower() for x in tt_rows for k in ("from", "to")}
        print(f"  B tokentx {busiest} last day: HTTP {rr.status_code}, {len(tt_rows):,} rows in {dt:.1f}s, "
              f"{len(rr.content) / 1e6:.1f} MB; {len(addrs):,} distinct addresses; limits {limits(rr)}")
    # --- getCode batch ------------------------------------------------------------------------
    rpc_url = spec["rpc"]
    batch = sorted(addrs)[:int(spec["rpc_batch"])] or ["0x" + "0" * 40]
    rr, dt = call("rpc", rpc_url, post=[{"jsonrpc": "2.0", "id": k, "method": "eth_getCode", "params": [a, "latest"]}
                                            for k, a in enumerate(batch)])
    ok_batch = rr.ok and isinstance(rr.json(), list) and all("result" in x for x in rr.json())
    print(f"  eth_getCode batch of {len(batch)} on {rpc_url.split('//')[1]}: HTTP {rr.status_code}, {dt:.2f}s, "
          f"{'ANSWERED' if ok_batch else 'REFUSED: ' + rr.text[:160]}")
    # --- C: eth_getLogs max range -------------------------------------------------------------
    rr, _ = call("rpc", rpc_url, post={"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []})
    headb = int(rr.json()["result"], 16) if rr.ok and "result" in rr.json() else 0
    max_range, logs_per_block = None, None
    TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
    for span in (1_000_000, 100_000, 10_000, 1_000):
        rr, dt = call("rpc", rpc_url, post={"jsonrpc": "2.0", "id": 1, "method": "eth_getLogs", "params": [{
            "fromBlock": hex(max(headb - span, 0)), "toBlock": hex(headb), "address": sorted(priced)[:50],
            "topics": [TRANSFER]}]}, timeout=120)
        j = rr.json() if rr.ok else {}
        if "result" in j:
            max_range, logs_per_block = span, len(j["result"]) / span
            print(f"  C eth_getLogs over {span:,} blocks: {len(j['result']):,} logs in {dt:.1f}s — ACCEPTED")
            break
        print(f"  C eth_getLogs over {span:,} blocks: REFUSED {str(j.get('error') or rr.text)[:160]}")
    # --- N: native, yesterday -----------------------------------------------------------------
    yday = (pd.Timestamp.now(tz="UTC").tz_localize(None).normalize() - pd.Timedelta(days=1)).date()
    params, npages = {"transaction_types": "COIN_TRANSFER", "age_from": f"{yday}T00:00:00Z",
                      "age_to": f"{yday}T23:59:59Z"}, 0
    while npages < 60:
        rr, _ = call("v2", f"{base}/api/v2/advanced-filters", params)
        if not rr.ok:
            break
        npages += 1
        if not rr.json().get("next_page_params"):
            break
        params = {**params, **query_params(rr.json()["next_page_params"])}
    print(f"  N native PLUME {yday}: {npages}{'+' if npages >= 60 else ''} advanced-filters page(s)")
    # --- THE ESTIMATES -----------------------------------------------------------------------
    # PER-ENDPOINT LIMITS (Jake's run 2026-10-01: the "~0.36 h" for B ignored /api's 10 calls a window).
    # Blockscout's x-ratelimit-reset is MILLISECONDS to the end of a FIXED window (plug/rate_limit.ex),
    # so a reset is a LOWER BOUND on the window; its likely length is the next of 1 s / 1 min / 1 h / 1 d.
    def window_s(kind):
        hs = seen_limits.get(kind) or {}
        try:
            lim_, reset_ = int(hs["x-ratelimit-limit"]), float(hs["x-ratelimit-reset"]) / 1000
        except (KeyError, ValueError):
            return None, None, None
        if lim_ <= 0:
            return None, None, None                            # -1: unlimited
        likely = next(w for w in (1, 60, 3600, 86400, 10 ** 9) if w >= reset_)
        return lim_, reset_, likely

    def floor_h(kind, calls):
        """(hours at least, hours likely) that `calls` take under the endpoint's own limit."""
        lim_, low, likely = window_s(kind)
        if lim_ is None:
            return None
        return calls / lim_ * low / 3600, calls / lim_ * likely / 3600

    for kind in sorted(seen_limits):
        lim_, low, likely = window_s(kind)
        print(f"  limit {kind}: {seen_limits[kind]}" + (f" -> {lim_} per window of >= {low:,.0f}s (likely "
                                                        f"{likely:,}s)" if lim_ else ""))
    m = {k: statistics.median(v) for k, v in lat.items()}
    rate = float(spec["v2_rate_per_s"])
    lim = limits(r).get("x-ratelimit-limit")
    print(f"\n  median latency: " + ", ".join(f"{k} {v:.2f}s" for k, v in m.items()))
    print(f"  explorer limit header: {lim} (Blockscout's default is 300 per minute per IP = 5/s); pacing {rate}/s shared")
    year_v2 = per_day * 365 / 50
    a_h = year_v2 * m.get("v2", 1.0) / 3600
    fa = floor_h("v2", year_v2)
    a_h = max(a_h, fa[1]) if fa else a_h
    print(f"  A v2 chain-wide: {year_v2:,.0f} pages x {m.get('v2', 1):.2f}s, ONE cursor (sequential)"
          + (f", and the v2 limit allows them in >= {fa[0]:.1f} h" if fa else "") + f" = ~{a_h:.1f} h"
          + " (late March ran ~50x denser than this per-day rate)")
    blocks_year = headb - b_year if headb and b_year else None
    in_year = per_day * 365 * (share or 0)
    uniq = (len(addrs) / max(len(tt_rows), 1)) * in_year if tt_rows else None
    codes = (uniq or 0) / int(spec["rpc_batch"])
    if share is not None and "tokentx" in m:
        calls = in_year / (int(cfg["offset"]) - 1) + len(priced) * int(cfg["segments"])
        b_h = (calls * m["tokentx"] / int(cfg["workers"]) + codes * m.get("rpc", 0.5)) / 3600
        fb_ = floor_h("tokentx", calls + 2)            # + the two getblocknobytime calls, same /api
        print(f"  B tokentx: ~{in_year:,.0f} in-scope transfers/yr -> ~{calls:,.0f} calls x {m['tokentx']:.1f}s over "
              f"{cfg['workers']} workers + ~{codes:,.0f} getCode batches = ~{b_h:.2f} h of requests"
              + (f"; THE /api LIMIT makes it {fb_[0]:.1f}-{fb_[1]:.1f} h — RATE-LIMITED, not the default"
                 if fb_ else "; /api sent no limit headers"))
    if max_range and blocks_year:
        c_calls = blocks_year / max_range * max(1.0, (logs_per_block or 0) * max_range / 10_000)
        bis = 25 * -(-366 // int(spec["rpc_batch"]))     # day boundaries bisected in batches on the RPC
        c_h = (c_calls * m.get("rpc", 0.5) + codes * m.get("rpc", 0.5) + bis * m.get("rpc", 0.5)) / 3600
        fc = floor_h("rpc", c_calls + codes + bis)
        c_h = max(c_h, fc[1]) if fc else c_h
        print(f"  C eth_getLogs (THE ROUTE): {blocks_year:,} blocks a year / {max_range:,} per call -> ~{c_calls:,.0f} "
              f"calls (+ halvings in dense weeks) + ~{codes:,.0f} getCode batches + ~{bis} boundary batches = "
              f"~{c_h:.2f} h" + (f" (RPC limit headers {seen_limits['rpc']})" if "rpc" in seen_limits
                                  else " (the RPC sent no limit headers)"))
    n_h = npages * 365 * m.get("v2", 1.0) / 3600
    print(f"  N native: ~{npages * 365:,} pages a year: sequential ~{n_h:.1f} h; {spec['native_workers']} days side "
          f"by side at {rate}/s ~{max(npages * 365 / rate, npages * 365 * m.get('v2', 1) / spec['native_workers']) / 3600:.1f} h")
    print(f"  PASTE BACK all lines. The seed's ERC-20 route is {spec['erc20_route']!r} (config erc20_route).")


def near_activity_cause():
    """Jake, 2026-10-02: NEAR's activity fell ~74% from March to April 2026 in BigQuery AND NearBlocks.
    Which apps? Top RECEIVER accounts by transaction count, 2026-03-09..15 against 2026-04-06..12, from the
    transactions table — the receiver column is read from INFORMATION_SCHEMA first (metadata, free), the
    query is dry-run (free), and run through the adapter's own path: capped at its dry run, counted in the
    monthly ledger, and held if it would eat the month's top-up reserve (~16 GB expected). Prints each
    receiver whose activity disappeared and its share of the drop."""
    head("NEAR — what disappeared between 2026-03-09..15 and 2026-04-06..12 (top receivers by transactions)")
    try:
        _near_cause_receivers()
    except Exception as e:  # noqa: BLE001
        _near_reauth_or_raise(e)


def _near_reauth_or_raise(e: BaseException) -> None:
    """probes6 4: an expired Google login fails gracefully with the command to run."""
    from fetch.near_bigquery import REAUTH_ACTION, is_reauth   # noqa: PLC0415
    if not is_reauth(e):
        raise e
    print(f"  NOT RUN — Application Default Credentials need re-authentication (\"Reauthentication is needed\"): "
          f"{REAUTH_ACTION}, then `gcloud auth application-default set-quota-project near-data-510309` if ADC has "
          f"no quota project. Nothing was billed.")


def _near_cause_setup():
    """(nb, spec, client, dataset, columns) for the NEAR cause probes, or None (printed why)."""
    import config                                          # noqa: PLC0415
    from fetch.near_bigquery import NearBigQuery           # noqa: PLC0415
    spec = config.PROJECT_BY_NAME["Near"]["near_bigquery"]
    nb = NearBigQuery()
    client, why = nb._client(spec)
    if getattr(nb, "quota_reminder", None):
        print(f"  REMINDER: {nb.quota_reminder}")
    ds = spec.get("allowed_dataset", "bigquery-public-data.crypto_near_mainnet_us")
    meta = (f"SELECT column_name FROM `{ds}`.INFORMATION_SCHEMA.COLUMNS WHERE table_name = 'transactions' "
            f"ORDER BY ordinal_position")
    if client is None:
        print(f"  not run here: {why}. In the console (near-data-510309) run first:\n  {meta}")
        return None
    from google.cloud import bigquery                      # noqa: PLC0415
    nb._guard_sql(meta, spec)
    cols = [r["column_name"] for r in client.query(meta, job_config=bigquery.QueryJobConfig(
        maximum_bytes_billed=200 * 1024 ** 2)).result()]
    print(f"  transactions columns: {', '.join(cols)}")
    return nb, spec, client, ds, cols


_NEAR_CAUSE_WEEKS = {"a0": "2026-03-09", "a1": "2026-03-15", "b0": "2026-04-06", "b1": "2026-04-12"}


def _near_cause_receivers():
    import pandas as pd                                    # noqa: PLC0415
    from fetch.base import FetchOutput                     # noqa: PLC0415
    got = _near_cause_setup()
    if got is None:
        return
    nb, spec, client, ds, cols = got
    recv = next((c for c in cols if c in ("receiver_account_id", "transaction_receiver_account_id")), None) or \
        next((c for c in cols if "receiver" in c), None)
    if recv is None:
        print("  NO receiver column — paste back the column list")
        return
    sql = (f"WITH tx AS (SELECT block_date, {recv} AS receiver FROM `{ds}.transactions` "
           f"WHERE block_date BETWEEN @a0 AND @a1 OR block_date BETWEEN @b0 AND @b1), "
           f"agg AS (SELECT receiver, COUNTIF(block_date BETWEEN @a0 AND @a1) AS before_n, "
           f"COUNTIF(block_date BETWEEN @b0 AND @b1) AS after_n FROM tx GROUP BY receiver) "
           f"SELECT * FROM (SELECT receiver, before_n, after_n FROM agg ORDER BY before_n - after_n DESC LIMIT 40) "
           f"UNION ALL SELECT '__TOTAL__', SUM(before_n), SUM(after_n) FROM agg")
    params = {k: pd.Timestamp(v).date() for k, v in _NEAR_CAUSE_WEEKS.items()}
    st = nb._load()
    nb._run_bytes = nb._backfill_bytes = 0                 # the adapter's per-run counters (set in run())
    out = FetchOutput()
    est = nb._dry(client, sql, params, spec)
    print(f"  dry run (free): {est / 1e9:,.2f} GB")
    rows = nb._run(client, "near_activity_cause", sql, params, spec, st, out, "Near", backfill=True)
    for e in out.log:
        print(f"  {e.status}: {e.message}")
    if not rows:
        return
    tot = next(r for r in rows if r["receiver"] == "__TOTAL__")
    drop = int(tot["before_n"]) - int(tot["after_n"])
    print(f"\n  all receivers: {int(tot['before_n']):,} -> {int(tot['after_n']):,} transactions a week "
          f"(x{int(tot['after_n']) / max(int(tot['before_n']), 1):.2f}); the drop {drop:,}")
    print(f"  {'receiver':<48} {'Mar 9-15':>12} {'Apr 6-12':>12} {'lost':>12} {'share of drop':>14} {'cumulative':>11}")
    cum = 0
    for r in [r for r in rows if r["receiver"] != "__TOTAL__"][:25]:
        lost = int(r["before_n"]) - int(r["after_n"])
        cum += lost
        print(f"  {str(r['receiver'])[:48]:<48} {int(r['before_n']):>12,} {int(r['after_n']):>12,} {lost:>12,} "
              f"{lost / drop if drop else 0:>13.1%} {cum / drop if drop else 0:>10.1%}")
    print("  PASTE BACK all lines: the receivers explaining most of the drop name the programme that ended.")


def near_activity_signers():
    """Jake, 2026-10-02 — NEAR's drop, SECOND PASS (the first: top 25 receivers explain only 9.7%; Kai-Ching
    wallet.kaiching 1,110,074 -> 0 = 6.9%, game.hot.tg 1.5%). Same weeks, same budget path (dry run, capped,
    ledgered, held behind the top-up reserve; ~2 GB expected — three columns over two weeks): (1) top SIGNERS
    by transactions lost, with share of the drop; (2) the drop split by account TYPE for signers and receivers
    — implicit (64-hex), eth-implicit (0x + 40 hex), *.tg, *.near, Aurora (aurora / *.aurora), other; (3) distinct
    signers and receivers per week and the share of transactions where receiver = signer. Says which it is: a
    few senders, a class (e.g. implicit-account farming) or a broad decline."""
    head("NEAR — the drop by SIGNER, by account type, distinct accounts and self-transactions (second pass)")
    try:
        _near_cause_signers()
    except Exception as e:  # noqa: BLE001
        _near_reauth_or_raise(e)


def near_account_class_sql(col: str) -> str:
    return (f"CASE WHEN REGEXP_CONTAINS({col}, r'^[0-9a-f]{{64}}$') THEN 'implicit (64-hex)' "
            f"WHEN REGEXP_CONTAINS({col}, r'^0x[0-9a-f]{{40}}$') THEN 'eth-implicit (0x+40-hex)' "
            f"WHEN ENDS_WITH({col}, '.tg') THEN '*.tg' "
            f"WHEN {col} = 'aurora' OR ENDS_WITH({col}, '.aurora') THEN 'Aurora (aurora / *.aurora)' "
            f"WHEN ENDS_WITH({col}, '.near') THEN '*.near' ELSE 'other' END")


def near_cause_verdict(rows: list[dict]) -> str:
    """Which of the three it is, from the second pass's rows: A FEW SENDERS (top 10 signers >= 50% of the
    drop), A CLASS (one signer type >= 50% of the drop and it fell >= 1.5x as hard, in %, as everything else),
    else BROAD. The thresholds are stated in the verdict so Jake can judge the call."""
    tot = next(r for r in rows if r["section"] == "total")
    drop = int(tot["before_n"]) - int(tot["after_n"])
    if drop <= 0:
        return "NO DROP between the two weeks"
    top = sorted((r for r in rows if r["section"] == "signer"), key=lambda r: -(int(r["before_n"]) - int(r["after_n"])))
    top10 = sum(int(r["before_n"]) - int(r["after_n"]) for r in top[:10]) / drop
    types = [r for r in rows if r["section"] == "signer_type"]
    best = max(types, key=lambda r: int(r["before_n"]) - int(r["after_n"])) if types else None
    if top10 >= 0.5:
        return f"A FEW SENDERS: the top 10 signers explain {top10:.0%} of the drop"
    if best:
        lost = int(best["before_n"]) - int(best["after_n"])
        fall = 1 - int(best["after_n"]) / max(int(best["before_n"]), 1)
        rest_b = int(tot["before_n"]) - int(best["before_n"])
        rest_fall = 1 - (int(tot["after_n"]) - int(best["after_n"])) / max(rest_b, 1)
        if lost / drop >= 0.5 and fall >= 1.5 * max(rest_fall, 0.0001):
            return (f"A CLASS: {best['key']} signers carry {lost / drop:.0%} of the drop (they fell {fall:.0%}; "
                    f"everything else fell {rest_fall:.0%}); the top 10 signers explain only {top10:.0%} "
                    f"[rule: >= 50% of the drop and >= 1.5x the rest's fall]")
    return f"BROAD DECLINE: no few senders (top 10 signers = {top10:.0%}) and no single account type dominates"


def _near_cause_signers():
    import pandas as pd                                    # noqa: PLC0415
    from fetch.base import FetchOutput                     # noqa: PLC0415
    got = _near_cause_setup()
    if got is None:
        return
    nb, spec, client, ds, cols = got
    recv = next((c for c in cols if c in ("receiver_account_id", "transaction_receiver_account_id")), None) or \
        next((c for c in cols if "receiver" in c), None)
    sign = next((c for c in cols if c in ("signer_account_id", "transaction_signer_account_id")), None) or \
        next((c for c in cols if "signer" in c), None)
    if recv is None or sign is None:
        print(f"  NO {'receiver' if recv is None else 'signer'} column — paste back the column list")
        return
    sc, rc = near_account_class_sql("signer"), near_account_class_sql("receiver")
    sql = (f"WITH tx AS (SELECT block_date <= @a1 AS wk_a, {sign} AS signer, {recv} AS receiver "
           f"FROM `{ds}.transactions` WHERE block_date BETWEEN @a0 AND @a1 OR block_date BETWEEN @b0 AND @b1), "
           f"s AS (SELECT signer AS key, COUNTIF(wk_a) AS before_n, COUNTIF(NOT wk_a) AS after_n FROM tx GROUP BY signer) "
           f"SELECT * FROM (SELECT 'signer' AS section, key, before_n, after_n FROM s "
           f"ORDER BY before_n - after_n DESC LIMIT 40) "
           f"UNION ALL SELECT 'signer_type', {sc}, COUNTIF(wk_a), COUNTIF(NOT wk_a) FROM tx GROUP BY 2 "
           f"UNION ALL SELECT 'receiver_type', {rc}, COUNTIF(wk_a), COUNTIF(NOT wk_a) FROM tx GROUP BY 2 "
           f"UNION ALL SELECT 'distinct_signers', '', COUNT(DISTINCT IF(wk_a, signer, NULL)), "
           f"COUNT(DISTINCT IF(NOT wk_a, signer, NULL)) FROM tx "
           f"UNION ALL SELECT 'distinct_receivers', '', COUNT(DISTINCT IF(wk_a, receiver, NULL)), "
           f"COUNT(DISTINCT IF(NOT wk_a, receiver, NULL)) FROM tx "
           f"UNION ALL SELECT 'self', '', COUNTIF(wk_a AND signer = receiver), COUNTIF(NOT wk_a AND signer = receiver) "
           f"FROM tx "
           f"UNION ALL SELECT 'total', '', COUNTIF(wk_a), COUNTIF(NOT wk_a) FROM tx")
    params = {k: pd.Timestamp(v).date() for k, v in _NEAR_CAUSE_WEEKS.items()}
    st = nb._load()
    nb._run_bytes = nb._backfill_bytes = 0
    out = FetchOutput()
    est = nb._dry(client, sql, params, spec)
    print(f"  dry run (free): {est / 1e9:,.2f} GB — the run below spends that from the month's 900 GB budget "
          f"(held if it would eat the top-up reserve)")
    rows = nb._run(client, "near_activity_signers", sql, params, spec, st, out, "Near", backfill=True)
    for e in out.log:
        print(f"  {e.status}: {e.message}")
    if not rows:
        return
    sec = lambda name: [r for r in rows if r["section"] == name]   # noqa: E731
    tot = sec("total")[0]
    b, a = int(tot["before_n"]), int(tot["after_n"])
    drop = b - a
    print(f"\n  all transactions: {b:,} -> {a:,} a week (x{a / max(b, 1):.2f}); the drop {drop:,}")
    print(f"\n  (1) TOP SIGNERS by transactions lost\n  {'signer':<66} {'Mar 9-15':>11} {'Apr 6-12':>11} "
          f"{'lost':>11} {'share':>7} {'cum':>7}")
    cum = 0
    for r in sorted(sec("signer"), key=lambda r: -(int(r["before_n"]) - int(r["after_n"])))[:25]:
        lost = int(r["before_n"]) - int(r["after_n"])
        cum += lost
        print(f"  {str(r['key'])[:66]:<66} {int(r['before_n']):>11,} {int(r['after_n']):>11,} {lost:>11,} "
              f"{lost / drop if drop else 0:>6.1%} {cum / drop if drop else 0:>6.1%}")
    for name, title in (("signer_type", "(2a) SIGNERS by account type"), ("receiver_type", "(2b) RECEIVERS by account type")):
        print(f"\n  {title}\n  {'type':<30} {'Mar 9-15':>11} {'Apr 6-12':>11} {'fell':>7} {'lost':>11} {'share of drop':>14}")
        for r in sorted(sec(name), key=lambda r: -(int(r["before_n"]) - int(r["after_n"]))):
            lost = int(r["before_n"]) - int(r["after_n"])
            print(f"  {str(r['key']):<30} {int(r['before_n']):>11,} {int(r['after_n']):>11,} "
                  f"{1 - int(r['after_n']) / max(int(r['before_n']), 1):>6.0%} {lost:>11,} "
                  f"{lost / drop if drop else 0:>13.1%}")
    print("\n  (3) DISTINCT ACCOUNTS and SELF-TRANSACTIONS")
    for name, label in (("distinct_signers", "distinct signers"), ("distinct_receivers", "distinct receivers")):
        r = sec(name)[0]
        print(f"  {label:<22} {int(r['before_n']):>11,} -> {int(r['after_n']):>11,} "
              f"(x{int(r['after_n']) / max(int(r['before_n']), 1):.2f})")
    r = sec("self")[0]
    print(f"  receiver = signer      {int(r['before_n']) / max(b, 1):>10.1%} -> {int(r['after_n']) / max(a, 1):>10.1%} "
          f"of transactions ({int(r['before_n']):,} -> {int(r['after_n']):,})")
    print(f"\n  VERDICT: {near_cause_verdict(rows)}")
    print("  PASTE BACK all lines; the verdict goes to METHODOLOGY_FLAGS near_activity_cause beside the Kai-Ching "
          "finding.")


def _key_paths(obj, rx, path="", depth=0, out=None):
    """[(path, value or list shape)] for every key matching rx (6 levels), for pinning by key."""
    out = [] if out is None else out
    if depth > 6 or len(out) > 40:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            p_ = f"{path}.{k}" if path else str(k)
            if rx.search(str(k)):
                if isinstance(v, list):
                    first = v[0] if v else None
                    out.append((p_, f"list[{len(v)}] first {json.dumps(first)[:200]} last {json.dumps(v[-1])[:120]}"
                                if v else "list[0]"))
                else:
                    out.append((p_, json.dumps(v)[:200]))
            _key_paths(v, rx, p_, depth + 1, out)
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:50]):
            if isinstance(v, (dict, list)):
                _key_paths(v, rx, f"{path}.{i}", depth + 1, out)
            elif isinstance(v, str) and rx.search(v) and len(v) < 120:
                out.append((f"{path}.{i}", json.dumps(v) + f"  (string; siblings {json.dumps(obj[:6])[:200]})"))
    return out


def browser_captures():
    """Jake, 2026-10-02: the charts a dashboard draws in the browser — ASXN's Hyperliquid dashboard and
    Aethir's compute-hours and stake-duration charts. For each configured page: robots.txt (the verdict
    the adapter applies), the site's terms (an excerpt of any sentence about scraping, automated access or
    commercial use, from the usual terms paths), then ONE render with the timeframe tabs clicked: every JSON
    response (URL, keys, lists with their item keys), websocket frames, and the rendered text around the
    wanted labels. Paste back: the series are pinned from these lines; nothing is stored before."""
    import config                                          # noqa: PLC0415
    from fetch import browser_capture as bc                # noqa: PLC0415
    from fetch.base import USER_AGENT                      # noqa: PLC0415
    from fetch.scrape import robots_verdict                # noqa: PLC0415
    import re                                              # noqa: PLC0415
    import urllib.parse                                    # noqa: PLC0415
    labels = {"Hyperliquid": ("Transactions", "Active Addresses", "Daily Active", "HyperEVM", "HyperCore", "Users"),
              "Aethir": ("Weekly Compute Hours", "Total Compute Hours Delivered Last Week", "Average Stake Duration",
                         "AI Pool", "Gaming Pool")}
    # probes6: what each project's figures look like inside ANY body (JSON, RSC, text)
    wanted_re = {"Hyperliquid": r"transaction|txn|tx_count|active|users|addresses",
                 "Aethir": r"hour|duration"}
    stored = None
    try:                                                   # the unit check needs the stored figures
        import store as store_mod                          # noqa: PLC0415
        if os.path.exists(store_mod.DB_PATH):
            stored = store_mod.Store(store_mod.DB_PATH).load_long()
    except Exception as e:  # noqa: BLE001
        print(f"  (stored figures not loaded: {type(e).__name__})")
    pages = []
    for p in config.PROJECTS:
        for pg in (p.get("browser_capture") or {}).get("pages") or ():
            pages.append((p, pg))
            # probes6 2d: HyperEVM / HyperCore activity pages — rendered page loads, like the dashboard
            for u in pg.get("probe_urls") or ():
                pages.append((p, {**pg, "url": u, "series": (), "scalars": (), "tiles": (), "unit_check": None,
                                  "probe_only": True}))
    for p, pg in pages:
        if pg:
            head(f"{p['name']} — {pg['url']}" + ("  (probe only: is there activity data?)" if pg.get("probe_only") else ""))
            ok, why = robots_verdict(pg["url"])
            print(f"  robots.txt: {'ALLOWED' if ok else 'DISALLOWED'} — {why}")
            base = "{0.scheme}://{0.netloc}".format(urllib.parse.urlsplit(pg["url"]))
            host = urllib.parse.urlsplit(pg["url"]).netloc
            browser_only = (config.SOURCE_REGISTER.get(host) or {}).get("browser_only")
            if browser_only:
                print("  terms: not fetched — browser-only source, terms read by Jake (SOURCE_REGISTER)")
            for path in (() if browser_only or pg.get("probe_only") else
                         ("/terms", "/terms-of-service", "/terms-of-use", "/tos", "/legal")):
                try:
                    r = requests.get(base + path, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
                except Exception as e:  # noqa: BLE001
                    print(f"  terms {path}: {type(e).__name__}")
                    continue
                if r.status_code != 200:
                    continue
                txt = re.sub(r"<[^>]+>", " ", r.text)
                hits = [s.strip() for s in re.split(r"(?<=[.!?])\s+", txt)
                        if re.search(r"scrap|crawl|automated|robot|bot\b|commercial|reproduc", s, re.I)][:6]
                print(f"  terms {base + path}: HTTP 200; " + (" | ".join(h[:220] for h in hits) or
                                                             "no sentence on scraping or automated access"))
            if not ok:
                continue
            toggles = tuple(dict.fromkeys(t["toggle"] for t in pg.get("tiles") or () if t.get("toggle")))
            try:
                got = bc.capture(pg["url"], clicks=pg.get("clicks") or (), toggles=toggles)
            except Exception as e:  # noqa: BLE001
                print(f"  render failed: {type(e).__name__}: {str(e)[:200]}")
                continue
            for tg, txt in (got.get("texts") or {}).items():
                i = txt.find("Average Stake Duration")
                print(f"  after toggle \"{tg}\": " + (' '.join(txt[i:i + 160].split()) if i >= 0 else
                                                    "no \"Average Stake Duration\" text"))
            bodies = got.get("bodies") or []
            kinds = {}
            for _, ct, _b in bodies:
                kinds[ct.split(";")[0]] = kinds.get(ct.split(";")[0], 0) + 1
            print(f"  tabs clicked: {got['clicked'] or 'none found'}; {len(got['responses'])} JSON response(s) "
                  f"(RSC lines included); {len(bodies)} other body(ies) {kinds or ''}; {len(got['ws'])} websocket frame(s)")
            for line in bc.shapes(got["responses"])[:40]:
                print(f"    {line}")
            for u, frame in got["ws"][:5]:
                print(f"    WS {u[:100]}: {frame[:200]}")
            rx = re.compile(wanted_re.get(p["name"], r"$^"), re.I)
            for u, ct, b in bodies[:60]:
                m = rx.search(b)
                print(f"    BODY {ct.split(';')[0]:<22} {len(b):>9,} chars {u[:110]}"
                      + (f"  <- '{m.group(0)}': {' '.join(b[max(m.start() - 80, 0):m.end() + 160].split())[:260]}"
                         if m else ""))
            hits = [u for u, body in got["responses"] if rx.search(json.dumps(body)[:200_000])]
            print(f"  responses mentioning /{rx.pattern}/: {len(hits)}" + (f" — {'; '.join(h[:100] for h in hits[:8])}"
                                                                           if hits else ""))
            # probes7 4: the RSC lines / parsed objects around each hit, with their key paths and list shapes
            for u, ct, b in bodies:
                if "x-component" not in ct:
                    continue
                for m in list(rx.finditer(b))[:8]:
                    print(f"    RSC {u[:80]} @{m.start():,}: {' '.join(b[max(m.start() - 200, 0):m.end() + 400].split())[:600]}")
            for u, body in got["responses"]:
                if "#rsc:" not in u:
                    continue
                for path_, val in _key_paths(body, rx):
                    print(f"    RSC-KEY {u.split('#')[-1]} {path_}: {val}")
            # the pins, DRY — the adapter's own page logic on this render (nothing is stored by the probe)
            if pg.get("series") or pg.get("scalars") or pg.get("tiles"):
                import logging as _lg                          # noqa: PLC0415
                from fetch.base import FetchOutput             # noqa: PLC0415

                class _Due:
                    def due(self, *a):
                        return True

                    def done(self, *a):
                        pass

                class _Grab(_lg.Handler):
                    def emit(self, rec):
                        if "CROSS-CHECK" in rec.getMessage() or "unit check" in rec.getMessage():
                            print(f"  {rec.getMessage()}")
                h = _Grab()
                _lg.getLogger("token_metrics.fetch.browser_capture").addHandler(h)
                _lg.getLogger("token_metrics.fetch.browser_capture").setLevel(_lg.INFO)
                o = FetchOutput()
                try:
                    bc.BrowserCapture(capture_fn=lambda *a, **k: got, daily=_Due(), stored_long=stored)._page(
                        p["name"], {**pg, "alt_urls": ()}, o)
                finally:
                    _lg.getLogger("token_metrics.fetch.browser_capture").removeHandler(h)
                for e in o.log:
                    print(f"  DRY {e.status:<7} {e.message[:300]}")
                if stored is None:
                    print("  (no metrics.db here: unit checks against stored figures cannot decide)")
            for lab in labels.get(p["name"], ()):
                i = got["text"].find(lab)
                if i >= 0:
                    print(f"  text near \"{lab}\": {' '.join(got['text'][i:i + 200].split())}")
            print(f"  configured: permitted={pg.get('permitted')}, wanted {pg.get('wanted') or '(activity series)'}")
    print("\n  PASTE BACK all lines. Each series is pinned with its response URL, list path, date and value keys and "
          "its layer (HyperCore / HyperEVM for ASXN).")


def mev_relays():
    """Jake, 2026-10-02: the relays behind Ethereum's MEV leg — for each configured relay ONE data-API call:
    HTTP status, any rate-limit headers, rows, the newest slot; then the share of the last 200 slots that
    the covered relays delivered together (de-duplicated by slot). Terms are not published at the API; each
    relay's site is listed for Jake to read."""
    import config                                          # noqa: PLC0415
    from fetch.base import USER_AGENT                      # noqa: PLC0415
    from fetch.mev_relays import PATH, seed_cost           # noqa: PLC0415
    import socket                                          # noqa: PLC0415
    from urllib.parse import urlparse                      # noqa: PLC0415
    spec = config.PROJECT_BY_NAME["Ethereum"]["mev_relays"]
    head("Ethereum — MEV-Boost relays: data API, limits, coverage")
    slots, newest = {}, 0
    for r in spec["relays"]:
        try:
            resp = requests.get(r["url"] + PATH, params={"limit": int(r.get("page_limit", 200))},
                                headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
        except Exception as e:  # noqa: BLE001
            # probes6: say WHICH failure — the name not resolving, or the host not answering
            host = urlparse(r["url"]).hostname
            try:
                dns = f"DNS {host} -> {socket.gethostbyname(host)}"
            except OSError as de:
                dns = f"DNS {host} does NOT resolve ({de})"
            print(f"  {r['name']:<22} {type(e).__name__}: {str(e)[:160]}; {dns}")
            continue
        lim = {k: v for k, v in resp.headers.items() if "ratelimit" in k.lower() or k.lower() == "retry-after"}
        rows = resp.json() if resp.ok else []
        s = [int(x["slot"]) for x in rows] if isinstance(rows, list) else []
        newest = max([newest] + s)
        for x in s:
            slots.setdefault(x, []).append(r["name"])
        print(f"  {r['name']:<22} HTTP {resp.status_code}; {len(s)} row(s), newest slot {max(s) if s else '-'}; "
              f"limit headers {lim or 'none'}; site {r['url']}")
        time.sleep(1)
    if newest:
        window = range(newest - 199, newest + 1)
        hit = sum(1 for x in window if x in slots)
        multi = sum(1 for x in window if len(slots.get(x, [])) > 1)
        print(f"\n  last 200 slots ({window.start}..{newest}): {hit} delivered by a covered relay ({hit / 200:.0%}, "
              f"missed slots included in the 200); {multi} slot(s) on more than one relay (counted once)")
        # probes6 1b: what a seed costs, from each relay's share of those 200 slots
        share = {r["name"]: sum(1 for x in window if r["name"] in slots.get(x, [])) / 200 for r in spec["relays"]}
        for days in (90, 365):
            c = seed_cost(spec, share, days, hit / 200)
            print(f"  SEED {days}d: ~{c['relay_calls']:,} relay calls ({c['relay_calls_per_day']}/day), ~{c['wall_h']:.1f} h "
                  f"wall (busiest {c['busiest']}, {c['wall_s_per_day']:.0f} s/day at "
                  f"{spec.get('relay_rate_per_s', 1)}/s per relay, side by side). Non-relay leg: ESTIMATE 0 extra "
                  f"calls; PER-BLOCK ~{c['nonrelay_blocks_per_day']:,} blocks/day = ~{c['per_block_rpc_calls']:,} RPC "
                  f"calls ({c['per_block_http_requests']:,} batched requests)")
        print("  offer: `python token_metrics.py --seed mev_relays --seed-days 90` first; a later full seed resumes")
    print(f"  not covered: {', '.join(spec['not_covered'])}")


# ======================================================================================
# SPOT CHECKS (Jake, 2026-10-05): OUR figure beside an INDEPENDENT reference fetched live.
# Read-only — nothing is stored. Each comparison states its tolerance; a reference that
# cannot be fetched automatically prints where to look by hand and is MANUAL, never PASS.
# A reference read from the SAME source as our figure checks only that the store is current:
# it is reported FRESH (or CHECK), and never counts as a PASS.
# ======================================================================================
SPOT_TOLERANCE_PCT = {
    # our latest stored day vs a live read: the HYPE price moves a few % within a day
    "hl_mcap_first_party": 5.0,
    "hl_mcap_asxn": 5.0,
    "hl_circulating": 0.5,          # first-party circulating changes slowly (emissions, unlocks)
    "aethir_arr_fresh": 1.0,
    "aethir_staked_fresh": 1.0,
    # Aethir's ARR is a run-rate whose definition is not published; our figure is the Q0
    # weekly revenue annualised — a different window by construction
    "aethir_revenue_vs_arr": 25.0,
    # DefiLlama's holders revenue is fee VALUE accrued; UNI is burned in fixed lots when the
    # Firepit threshold is met, so burns lag and track fees net of the burner's margin
    "uni_burn_vs_holders_revenue": 30.0,
    "pendle_shares": 1.0,
    "pendle_total_staked": 1.0,
    "pendle_last_epoch": 1.0,
    # token-terms yield over real + virtual sPENDLE (Q0 epochs) vs Pendle's last-epoch APR
    "pendle_yield_vs_published": 25.0,
    # ROUGH: allocation x 27.5/50 over a window that straddles Stage 2's start (2026-08-17)
    "sky_buyback_vs_allocation": 35.0,
}


def _num(v, unit=""):
    if v is None:
        return "n/a"
    a = abs(float(v))
    if unit == "%":
        return f"{float(v) * 100:.2f}%"
    for div, suf in ((1e12, "tn"), (1e9, "bn"), (1e6, "M"), (1e3, "K")):
        if a >= div:
            s = f"{float(v) / div:,.2f}{suf}"
            break
    else:
        s = f"{float(v):,.2f}"
    return f"${s}" if unit == "$" else (f"{s} {unit}" if unit else s)


# ASCII-SAFE OUTPUT (Jake's run 2026-10-05: spot_checks died on "UnicodeEncodeError: 'charmap' codec
# can't encode character '\u2192'" — his console and Tee write cp1252). Every line this script prints
# passes through _AsciiStream: the symbols used here get ASCII spellings, anything else becomes '?'.
_ASCII = str.maketrans({"\u2014": "-", "\u2013": "-", "\u2026": "...", "\u2192": "->", "\u2190": "<-",
                        "\u00b1": "+/-", "\u00f7": "/", "\u00d7": "x", "\u201c": '"', "\u201d": '"',
                        "\u2018": "'", "\u2019": "'", "\u220b": " contains ", "\u2264": "<=", "\u2265": ">=",
                        "\u2248": "~", "\u00a0": " "})


def ascii_safe(text) -> str:
    return str(text).translate(_ASCII).encode("ascii", "replace").decode("ascii")


class _AsciiStream:
    def __init__(self, stream):
        self._s = stream

    def write(self, text):
        return self._s.write(ascii_safe(text))

    def __getattr__(self, name):
        return getattr(self._s, name)


class _Spot:
    """Collects one line per comparison and one verdict per item."""

    def __init__(self):
        self.items: dict = {}

    def _add(self, item, verdict, text):
        self.items.setdefault(item, []).append((verdict, text))

    def compare(self, item, label, ours, ref, tol_key, ref_from, unit="", same_source=False, ours_from=""):
        tol = SPOT_TOLERANCE_PCT[tol_key]
        if ours is None or ref is None or not ref:
            missing = "our figure" if ours is None else "the reference"
            print(f"  [MANUAL] {label}: {missing} unavailable — ours {_num(ours, unit)} vs {_num(ref, unit)} ({ref_from})")
            self._add(item, "MANUAL", f"{label}: {missing} unavailable")
            return None
        gap = (float(ours) - float(ref)) / abs(float(ref)) * 100
        ok = abs(gap) <= tol
        verdict = ("FRESH" if ok else "CHECK") if same_source else ("PASS" if ok else "CHECK")
        print(f"  [{verdict}] {label}: ours {_num(ours, unit)}{f' ({ours_from})' if ours_from else ''} vs "
              f"{_num(ref, unit)} — {ref_from}; gap {gap:+.1f}% (tolerance ±{tol:g}%)"
              + ("  [same source: checks the store is current, not the figure]" if same_source else ""))
        self._add(item, verdict, f"{label} {gap:+.1f}% (±{tol:g}%)")
        return gap

    def recorded(self, item, label, ours, ref, tol_key, ref_from, unit=""):
        """A BY-HAND reading on record (config), compared with the store: "PASS (manual record)" — the
        reference was read by a person, not fetched by this run, and the line says so."""
        tol = SPOT_TOLERANCE_PCT[tol_key]
        if ours is None:
            print(f"  [MANUAL] {label}: no stored value for it here — on record: {_num(ref, unit)} ({ref_from})")
            self._add(item, "MANUAL", f"{label}: not in the store here")
            return
        gap = (float(ours) - float(ref)) / abs(float(ref)) * 100
        verdict = "PASS" if abs(gap) <= tol else "CHECK"
        print(f"  [{verdict} (manual record)] {label}: ours {_num(ours, unit)} vs {_num(ref, unit)} — {ref_from}; "
              f"gap {gap:+.2f}% (tolerance ±{tol:g}%)")
        self._add(item, verdict, f"{label} {gap:+.2f}% (manual record)")

    def manual(self, item, label, ours, where, unit=""):
        print(f"  [MANUAL] {label}: ours {_num(ours, unit)} — check by hand: {where}")
        self._add(item, "MANUAL", f"{label}: by hand — {where}")

    def info(self, text):
        print(f"           {text}")

    def summary(self):
        head("SPOT CHECKS — SUMMARY (PASS needs an independent reference within tolerance)")
        for item, rows in self.items.items():
            vs = [v for v, _ in rows]
            verdict = ("CHECK" if "CHECK" in vs else "PASS" if "PASS" in vs else "MANUAL")
            print(f"  {verdict:<6} {item}: " + "; ".join(f"{v} {t}" for v, t in rows))


def _spot_ours():
    """(long frame, {"Project|metric": aggregate row}, asof) — the figures the workbook shows, built from
    the store exactly as build_workbook does. (None, {}, asof) without a metrics.db."""
    import pandas as pd                                    # noqa: PLC0415
    asof = pd.Timestamp.now("UTC").tz_localize(None).normalize()
    try:
        import store as store_mod                          # noqa: PLC0415
        if not os.path.exists(store_mod.DB_PATH):
            print(f"  no {store_mod.DB_PATH} here — our figures are unavailable; references still print")
            return None, {}, asof
        import build_workbook as bw                        # noqa: PLC0415
        st = store_mod.Store(store_mod.DB_PATH)
        try:
            long = st.load_long()
            data = bw.aggregate(long, st.fetch_status(), asof, gaps=st.gap_report(), review=st.review_queue())
        finally:
            st.close()
        return long, {r["key"]: r for r in data.to_dict("records")}, asof
    except Exception as e:  # noqa: BLE001
        print(f"  our figures not loaded: {type(e).__name__}: {e}")
        return None, {}, asof


def chainlink_revenue_coverage():
    """A7 (overnight 2026-10-06): Chainlink's customer revenue over the full year — per component, how many of the
    last 365 complete days are stored (a day missing from ANY component is refused from the sum); then Q0, Q0
    annualised over its covered days, and free float / ARR. From metrics.db only; stores nothing."""
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    head("CHAINLINK — customer revenue: full-year coverage, Q0, annualised, free float / ARR")
    long, rows, asof = _spot_ours()
    if long is None:
        return
    spec = config.PROJECT_BY_NAME["Chainlink"]["customer_revenue_components"]
    comps = (spec["core"], *spec["plus"])                  # the SUMMED legs: core_includes is inside the core (P4-Q1)
    end = asof - pd.Timedelta(days=1)
    days = pd.date_range(end - pd.Timedelta(days=364), end)
    have = {}
    g = long[long.project == "Chainlink"]
    for m in comps:
        s = g[g.metric == m]
        have[m] = set(s["date"].dt.normalize())
        miss = [d for d in days if d not in have[m]]
        print(f"  {m:<44} {len(days) - len(miss):>4} of 365 days"
              + (f"; missing {len(miss)}: first {miss[0].date()}, last {miss[-1].date()}" if miss else " — complete"))
    full = [d for d in days if all(d in have[m] for m in comps)]
    print(f"  ALL components present on {len(full)} of 365 days" + ("" if len(full) == 365 else
          " — the summed series refuses the other days (a partial day is never stored)"))
    r = rows.get("Chainlink|customer_revenue_usd") or {}
    q0, cov = _row(rows, "Chainlink|customer_revenue_usd", "q0"), _row(rows, "Chainlink|customer_revenue_usd",
                                                                       "q0_covered_days")
    if q0 is None:
        print("  Q0: not computed (customer_revenue_usd has no Q0 value)")
        return
    cov = cov or 90.0
    arr = q0 * 365.0 / cov
    print(f"  Q0 customer revenue: ${q0:,.0f} over {cov:.0f} covered day(s) (latest {r.get('latest_date')})")
    print(f"  annualised (ARR): ${arr:,.0f}  = Q0 x 365 / {cov:.0f}")
    circ, lock, px = (_row(rows, "Chainlink|circulating_supply"), _row(rows, "Chainlink|locked_tokens"),
                      _row(rows, "Chainlink|price_usd"))
    if None in (circ, lock, px) or not arr:
        print("  free float / ARR: not computed (circulating, locked or price missing)")
        return
    ff = (circ - lock) * px
    print(f"  free float: ({circ:,.0f} circulating - {lock:,.0f} staked) x ${px:,.4f} = ${ff:,.0f}")
    print(f"  FREE FLOAT / ARR: {ff / arr:,.1f}x")
    print("  Nothing was stored.")


def _row(rows, key, field="now"):
    r = rows.get(key) or {}
    v = r.get(field)
    try:
        return None if v is None or v != v else float(v)
    except (TypeError, ValueError):
        return None


def _polite(url, method="GET", **kw):
    """(parsed JSON or text, why) after the pipeline's own robots.txt verdict for the URL."""
    from fetch.scrape import robots_verdict                # noqa: PLC0415
    ok, why = robots_verdict(url)
    if not ok:
        return None, f"robots.txt disallows {url} ({why})"
    try:
        r = (requests.post(url, headers=_ua(), timeout=TIMEOUT, **kw) if method == "POST"
             else requests.get(url, headers=_ua(), timeout=TIMEOUT, **kw))
    except Exception as e:  # noqa: BLE001
        return None, f"{urlparse(url).netloc}: {type(e).__name__}"
    if r.status_code != 200:
        return None, f"{urlparse(url).netloc}: HTTP {r.status_code}"
    try:
        return r.json(), ""
    except ValueError:
        return r.text, ""


def _render_once(url):
    """(rendered text, why) — ONE normal page load in the browser (fetch/browser_capture.capture),
    after robots.txt; for pages whose figures exist only once rendered."""
    from fetch.scrape import robots_verdict                # noqa: PLC0415
    ok, why = robots_verdict(url)
    if not ok:
        return None, f"robots.txt disallows {url} ({why})"
    try:
        from fetch import browser_capture as bc            # noqa: PLC0415
        cap = bc.capture(url)
    except Exception as e:  # noqa: BLE001
        return None, f"browser route unavailable ({type(e).__name__}: {str(e)[:120]})"
    return cap.get("text") or "", ""


_MULT = {"k": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9, "billion": 1e9, "t": 1e12, "tn": 1e12}


def _figure_after(text, label, window=80):
    """($ figure, the snippet) for the first amount printed within `window` characters after `label`."""
    import re                                              # noqa: PLC0415
    m = re.search(re.escape(label), text or "", re.I)
    if not m:
        return None, ""
    snip = text[m.start(): m.end() + window].replace("\n", " ")
    n = re.search(r"\$?\s*([\d][\d,]*(?:\.\d+)?)\s*(bn|billion|million|mn|tn|[kmbt])?\b", snip[len(label):], re.I)
    if not n:
        return None, snip
    v = float(n.group(1).replace(",", ""))
    return v * _MULT.get((n.group(2) or "").lower(), 1.0), snip


def _spot_hyperliquid(spot, rows):
    import config                                          # noqa: PLC0415
    item = "a) Hyperliquid market cap"
    head(item)
    ours = _row(rows, "Hyperliquid|market_cap_usd")
    when = (rows.get("Hyperliquid|market_cap_usd") or {}).get("latest_date")
    price = _row(rows, "Hyperliquid|price_usd")
    circ = _row(rows, "Hyperliquid|circulating_supply_first_party")
    spot.info(f"ours = price x first-party circulating (build_workbook _market_cap_views): "
              f"{_num(price, '$')} x {_num(circ)} HYPE = {_num(ours, '$')} as of {when}")
    info = "https://api.hyperliquid.xyz/info"
    meta, why = _polite(info, "POST", json={"type": "spotMeta"})
    tid = None
    if isinstance(meta, dict):
        tid = next((t.get("tokenId") for t in meta.get("tokens") or () if t.get("name") == "HYPE"), None)
    td, why2 = (_polite(info, "POST", json={"type": "tokenDetails", "tokenId": tid}) if tid else (None, why or "HYPE not in spotMeta"))
    if isinstance(td, dict):
        c_live = float(td.get("circulatingSupply") or 0) or None
        px_key = next((k for k in ("markPx", "midPx", "prevDayPx") if td.get(k) not in (None, "")), None)
        px = float(td[px_key]) if px_key else None
        spot.compare(item, "first-party circulating", circ, c_live, "hl_circulating",
                     "Hyperliquid tokenDetails.circulatingSupply, live", unit="HYPE", same_source=True)
        ref = c_live * px if (c_live and px) else None
        spot.compare(item, "market cap", ours, ref, "hl_mcap_first_party",
                     f"Hyperliquid tokenDetails circulatingSupply x {px_key or 'markPx'} ({_num(px, '$')}), live "
                     f"— our price is CoinGecko's, the circulating is the same first-party figure", unit="$",
                     ours_from=str(when))
    else:
        spot.manual(item, "market cap vs tokenDetails", ours,
                    f"tokenDetails unreadable ({why2}); app.hyperliquid.xyz → HYPE token page: circulating x mark price",
                    unit="$")
    # ASXN — rendered page loads only; its pages carry no market-cap pin in config
    pg = next((pg for p in config.PROJECTS if p["name"] == "Hyperliquid"
               for pg in (p.get("browser_capture") or {}).get("pages") or ()), None)
    url = (pg or {}).get("url", "https://hyperscreener.asxn.xyz")
    text, why = _render_once(url)
    v, snip = _figure_after(text, "Market Cap") if text else (None, "")
    if v:
        spot.info(f"ASXN rendered text: “{snip[:120]}”")
        spot.compare(item, "market cap vs ASXN", ours, v, "hl_mcap_asxn", f"{url}, rendered once", unit="$",
                     ours_from=str(when))
    else:
        spot.manual(item, "market cap vs ASXN", ours,
                    (f"{why}; " if why else "no 'Market Cap' figure in the rendered page; ")
                    + f"open {url} and look for a Market Cap tile (ASXN: internal check only, no public use "
                      f"without ASXN's permission)", unit="$")
    # CoinGecko: shown with the reason it differs, never as the reference
    cg, why = _polite("https://api.coingecko.com/api/v3/coins/markets",
                      params={"vs_currency": "usd", "ids": "hyperliquid"})
    if isinstance(cg, list) and cg:
        c = cg[0]
        spot.info(f"CoinGecko (context, not a reference): market cap {_num(c.get('market_cap'), '$')} = price "
                  f"{_num(c.get('current_price'), '$')} x ITS circulating {_num(c.get('circulating_supply'))} HYPE")
        if circ and c.get("circulating_supply") and ours and c.get("market_cap"):
            spot.info(f"  why it differs: its circulating is {c['circulating_supply'] / circ:.1%} of the first-party "
                      f"{_num(circ)}; its market cap is {c['market_cap'] / ours:.1%} of ours — the gap is the "
                      f"circulating basis, not the price")
    else:
        spot.info(f"CoinGecko market cap not read ({why})")


def _spot_aethir(spot, rows):
    from fetch.aethir_pages import key_scalar              # noqa: PLC0415
    item = "b) Aethir ARR and total staked"
    head(item)
    base = "https://dashboard.aethir.com/protocol/"
    demand, why_d = _polite(base + "demand-metric")
    chain, why_c = _polite(base + "onchain-metric")
    arr = key_scalar(demand, "arr")[0] if isinstance(demand, str) else None
    staked = key_scalar(chain, "totalStaked")[0] if isinstance(chain, str) else None
    if arr is None:
        spot.info(f"dashboard arr not read: {why_d or key_scalar(demand or '', 'arr')[1]}")
    if staked is None:
        spot.info(f"dashboard totalStaked not read: {why_c or key_scalar(chain or '', 'totalStaked')[1]}")
    spot.compare(item, "ARR tile (stored, arr_tile_usd) vs dashboard arr", _row(rows, "Aethir|arr_tile_usd"), arr,
                 "aethir_arr_fresh",
                 base + "demand-metric `arr`, read now", unit="$", same_source=True)
    spot.compare(item, "locked_tokens vs dashboard totalStaked", _row(rows, "Aethir|locked_tokens"), staked,
                 "aethir_staked_fresh", base + "onchain-metric `totalStaked`, read now", unit="ATH", same_source=True)
    q0 = _row(rows, "Aethir|customer_revenue_usd", "q0")
    cov = _row(rows, "Aethir|customer_revenue_usd", "q0_covered_days") or 90.0
    ann = q0 * 365.0 / cov if q0 is not None and cov else None
    spot.info(f"ours: weekly customer revenue, Q0 sum {_num(q0, '$')} over {cov:.0f} covered day(s), x365/{cov:.0f} "
              f"= {_num(ann, '$')}/yr")
    spot.compare(item, "customer revenue annualised vs dashboard arr", ann, arr, "aethir_revenue_vs_arr",
                 "the dashboard's own run-rate (definition not published) — a different derivation from the "
                 "weekly series, both Aethir's own figures", unit="$")
    if arr is None:
        spot.manual(item, "ARR", _row(rows, "Aethir|arr_tile_usd"),
                    "dashboard.aethir.com → Protocol → Demand Metric, the ARR tile", unit="$")


def _spot_uniswap(spot, rows, asof, long=None):
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    item = "c) Uniswap burn (last 90 days, 100M one-off excluded)"
    head(item)
    q0 = _row(rows, "Uniswap|gross_burn_tokens", "q0")
    cov = _row(rows, "Uniswap|gross_burn_tokens", "q0_covered_days") or 90.0
    start = asof - pd.Timedelta(days=90)
    one = next((f for f in (config.PROJECT_BY_NAME["Uniswap"].get("one_off_flows") or ())
                if f.get("metric") == "gross_burn_tokens"), {})
    w = one.get("window") or ("", "")
    inside = bool(w[0]) and pd.Timestamp(w[1]) > start
    spot.info(f"ours: UNI to 0x…dEaD (on-chain, archive reads), window {start.date()}..{asof.date()} — Q0 "
              f"{_num(q0, 'UNI')} over {cov:.0f} covered day(s) = {_num(q0 * 365 / cov if q0 else None, 'UNI')}/yr; "
              f"one-off window {w[0]}..{w[1]} is "
              + (("INSIDE (kept in the series since P5-1C.B1 — this comparison then includes it)"
                  if config.one_offs_in_rates() else "INSIDE (removed by the one-off view)") if inside else "outside")
              + " it")
    fees, why = _polite("https://api.llama.fi/summary/fees/uniswap", params={"dataType": "dailyHoldersRevenue"})
    t0 = int(start.timestamp())
    px, why_p = _polite(f"https://coins.llama.fi/chart/coingecko:uniswap", params={"start": t0, "span": 92, "period": "1d"})
    if not (isinstance(fees, dict) and isinstance(px, dict)):
        spot.manual(item, "UNI burned vs holders revenue", q0,
                    f"DefiLlama not read ({why or why_p}); defillama.com/protocol/uniswap → Holders Revenue, last 90d, "
                    f"÷ the UNI price", unit="UNI")
        return
    prices = {pd.Timestamp(int(p["timestamp"]), unit="s").normalize(): float(p["price"])
              for p in ((px.get("coins") or {}).get("coingecko:uniswap") or {}).get("prices") or ()}
    usd = uni = 0.0
    days, priced = 0, []
    for ts, v in fees.get("totalDataChart") or ():
        d = pd.Timestamp(int(ts), unit="s").normalize()
        if start < d <= asof:
            days += 1
            usd += float(v or 0)
            p = prices.get(d)
            if p:
                uni += float(v or 0) / p
                priced.append(d)
    unpriced = days - len(priced)
    spot.info(f"reference: DefiLlama Uniswap holders revenue {_num(usd, '$')} over {days} day(s), each day ÷ that "
              f"day's UNI price (coins.llama.fi) = {_num(uni, 'UNI')} over {len(priced)} priced day(s)"
              + (f"; {unpriced} day(s) unpriced, left out" if unpriced else ""))
    if not priced:
        spot.manual(item, "UNI burned (90d)", q0, "no priced day in the window; defillama.com/protocol/uniswap -> "
                                                  "Holders Revenue, last 90d, / the UNI price", unit="UNI")
        return
    # LIKE WITH LIKE (Jake, 2026-10-05): our burn over the SAME priced days, from the stored daily rows
    # (one-off removed as the workbook removes it); without them, the reference is scaled up instead.
    ours_days = None
    if long is not None:
        g = long[(long.project == "Uniswap") & (long.metric == "gross_burn_tokens")]
        daily = g.groupby(g["date"].dt.normalize())["value"].sum()
        if len(daily):
            if inside and one.get("tokens"):
                win = daily[(daily.index >= pd.Timestamp(w[0])) & (daily.index <= pd.Timestamp(w[1]))]
                big = win[win >= float(one["tokens"])]
                if len(big) == 1:
                    daily.loc[big.index[0]] -= float(one["tokens"])
            ours_days = float(daily.reindex(priced).fillna(0.0).sum())
    if ours_days is not None:
        spot.info(f"ours over the same {len(priced)} priced day(s): {_num(ours_days, 'UNI')}")
        spot.compare(item, f"UNI burned ({len(priced)} priced days of 90)", ours_days, uni,
                     "uni_burn_vs_holders_revenue",
                     "DefiLlama dailyHoldersRevenue / same-day UNI price, the same days (an independent source: our "
                     "burn is an on-chain read)", unit="UNI")
    else:
        scaled = uni * cov / len(priced)
        spot.info(f"our daily rows are not in the store here: the reference is SCALED x{cov:.0f}/{len(priced)} to our "
                  f"{cov:.0f} covered days = {_num(scaled, 'UNI')}")
        spot.compare(item, "UNI burned (90d)", q0, scaled, "uni_burn_vs_holders_revenue",
                     f"DefiLlama dailyHoldersRevenue / same-day UNI price over {len(priced)} priced day(s), scaled "
                     f"x{cov:.0f}/{len(priced)}", unit="UNI")


def _spot_pendle(spot, rows, long):
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    from fetch.pendle_epochs import fitting_scale          # noqa: PLC0415
    item = "d) Pendle staking"
    head(item)
    spec = config.PROJECT_BY_NAME["Pendle"]["spendle_epochs"]
    api, why = _polite(spec["url"])
    shares = _row(rows, "Pendle|locked_tokens_shares")
    assets = _row(rows, "Pendle|locked_tokens")
    legacy = _row(rows, "Pendle|locked_tokens_legacy_vependle")
    virtual = _row(rows, "Pendle|locked_tokens_virtual")
    spot.info(f"ours (chain reads): sPENDLE assets {_num(assets, 'PENDLE')}, shares {_num(shares)}, legacy vePENDLE "
              f"{_num(legacy, 'PENDLE')}, virtual {_num(virtual)}")
    if not isinstance(api, dict):
        spot.manual(item, "staking totals", shares, f"{spec['url']} not read ({why}); app.pendle.finance → sPENDLE: "
                                                    f"'Total PENDLE Staked'")
        return
    scal = {k: v for k, v in api.items() if not isinstance(v, (list, dict))}
    spot.info("API scalars: " + ", ".join(f"{k}={str(v)[:24]}" for k, v in scal.items()))
    t = api.get("totalStakedInSpendle")
    spot.compare(item, "sPENDLE shares vs totalStakedInSpendle", shares, float(t) / 1e18 if t is not None else None,
                 "pendle_shares", "Pendle spendle/data API (18 decimals, as sources.yaml reads it) — independent of "
                 "our totalSupply() read", unit="sPENDLE")
    hub = api.get("totalPendleStaked")
    ours_hub = (shares + legacy) if shares is not None and legacy is not None else None
    if hub is not None:
        spot.compare(item, "shares + legacy vePENDLE vs totalPendleStaked", ours_hub, float(hub) / 1e18,
                     "pendle_total_staked", "spendle/data totalPendleStaked, READ AS 18 DECIMALS like "
                     "totalStakedInSpendle (assumed; a gap near a power of ten means it is not)", unit="PENDLE")
    else:
        spot.manual(item, "shares + legacy vePENDLE (the hub's ~93.9M)", ours_hub,
                    "no totalPendleStaked in the API answer; app.pendle.finance → sPENDLE: 'Total PENDLE Staked'",
                    unit="PENDLE")
    # last epoch: our stored epoch vs the API's own lastEpochBuybackAmount, at the scale the adapter fits
    try:
        k, done, _med, tried = fitting_scale(api, spec, pd.Timestamp.now("UTC").tz_localize(None))
    except (ValueError, KeyError, TypeError) as e:          # an unreadable epoch history: say so, go on
        k, tried = None, [f"epoch history unreadable: {e}"]
    ours_last = None
    if long is not None:
        s = long[(long.project == "Pendle") & (long.metric == spec["metric"])].sort_values("date")
        ours_last = float(s["value"].iloc[-1]) if len(s) else None
        if len(s):
            spot.info(f"our last stored epoch: {s['date'].iloc[-1].date()} {_num(ours_last, 'PENDLE')}")
    lb = api.get("lastEpochBuybackAmount")
    try:
        lb = float(lb) if lb is not None else None
    except (TypeError, ValueError):
        lb = None
    if lb == 0:
        lb = None
        spot.info("lastEpochBuybackAmount reads 0 in the API answer (as on Jake's run of 2026-10-05)")
    if lb is not None and k is not None:
        spot.compare(item, "last epoch distributed vs lastEpochBuybackAmount", ours_last, float(lb) / 10 ** k,
                     "pendle_last_epoch", f"spendle/data lastEpochBuybackAmount at the scale the epoch series fits "
                     f"(10^{k}; tried {tried})", unit="PENDLE", same_source=True)
    else:
        spot.manual(item, "last epoch", ours_last,
                    ("no usable lastEpochBuybackAmount in the API answer" if lb is None else f"no scale fits the epoch series ({tried})")
                    + "; app.pendle.finance -> sPENDLE: 'Last Epoch Distribution'", unit="PENDLE")
    # BY-HAND CHECKS ON RECORD (config spendle_epochs.manual_checks): the stored epoch vs Jake's reading
    for mc in spec.get("manual_checks") or ():
        mine = None
        if long is not None:
            s_ = long[(long.project == "Pendle") & (long.metric == spec["metric"])]
            hit = s_[s_["date"].dt.normalize() == pd.Timestamp(mc["epoch"])]
            mine = float(hit["value"].iloc[-1]) if len(hit) else None
        spot.recorded(item, f"epoch {mc['epoch']} distributed vs '{mc['field']}'", mine, float(mc["value"]),
                      "pendle_last_epoch", f"{mc['source']}, read {mc['read_on']} by {mc['read_by']}",
                      unit="PENDLE")
    # token-terms yield, exactly as the workbook's _token_yield builds it
    q0 = _row(rows, f"Pendle|{spec['metric']}", "q0")
    ev = _row(rows, f"Pendle|{spec['metric']}", "q0_events")
    stake = (shares or 0) + (virtual or 0)
    y = (q0 / ev) * 365.25 / spec["epoch_days"] / stake if q0 and ev and stake else None
    apr = api.get(spec["apr_field"])
    try:
        apr = float(apr) if apr is not None else None
    except (TypeError, ValueError):
        apr = None
    if not apr:
        hist = (api.get(spec["history_key"]) or {}).get(spec["aprs_field"]) or []
        apr = next((float(a) for a in reversed(hist) if a), None)
        spot.info("lastEpochApr is 0 or absent — the last non-zero entry of the aprs history is used")
    spot.info(f"ours: token yield = (Q0 {_num(q0, 'PENDLE')} / {ev or 0:.0f} epochs) x 365.25/{spec['epoch_days']} ÷ "
              f"(shares + virtual {_num(stake)}) = {_num(y, '%')}")
    spot.compare(item, "token-terms yield vs Pendle's published APR", y, apr, "pendle_yield_vs_published",
                 "spendle/data lastEpochApr (a fraction) — Pendle's own APR, one epoch", unit="%")


def _spot_sky(spot, rows, long, asof):
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    item = "e) Sky buybacks (flapper Exec)"
    head(item)
    usd = _row(rows, "Sky|actual_buyback_usd", "q0")
    tok = _row(rows, "Sky|actual_buyback_tokens", "q0")
    spot.info(f"ours (SKY into the Pause Proxy in flapper Exec transactions), {(asof - pd.Timedelta(days=90)).date()}.."
              f"{asof.date()}: {_num(tok, 'SKY')}, {_num(usd, '$')} at same-day prices")
    page = ((config.PROJECT_BY_NAME["Sky"].get("net_protocol_surplus_reference") or {})
            .get("financials_page_2026_09_29") or {})
    xc = page.get("a3_buyback_cross_check") or {}
    share = float(xc.get("sky_buyback_share") or 27.5 / 50)
    url = page.get("url", "https://financial.skyeco.com/financials/revenue")
    text, why = _render_once(url)
    alloc, snip = _figure_after(text, "Revenue Allocation") if text else (None, "")
    if alloc:
        spot.info(f"financial.skyeco.com rendered once: “{snip[:120]}” — CONFIRM the page's window reads 90 days")
        spot.compare(item, "SKY bought (USD, 90d) vs allocation x 27.5/50", usd, alloc * share,
                     "sky_buyback_vs_allocation", f"{url} Revenue Allocation {_num(alloc, '$')} x {share:.3f} "
                     f"(ROUGH: the window straddles Stage 2's start)", unit="$")
    else:
        last = xc.get("allocation_usd")
        spot.info(f"financial.skyeco.com not read live ({why or 'no Revenue Allocation figure in the rendered text'}); "
                  f"Jake's reading of {page.get('read_on', '?')}: allocation {_num(last, '$')} x {share:.3f} = "
                  f"{_num(last * share if last else None, '$')} — not live, so not a PASS")
        spot.manual(item, "SKY bought (USD, 90d) vs Revenue Allocation", usd,
                    f"{url} → 'Revenue Allocation', last 90 days; implied SKY buyback = it x 27.5/50", unit="$")
    # Sky's announced monthly figures: no automatic route — our months, to compare by hand
    if long is not None:
        s = long[(long.project == "Sky") & (long.metric.isin(["actual_buyback_tokens", "actual_buyback_usd"]))]
        if len(s):
            m = (s.assign(month=s["date"].dt.to_period("M")).pivot_table(index="month", columns="metric",
                                                                           values="value", aggfunc="sum").tail(4))
            for mon, r in m.iterrows():
                spot.info(f"  ours {mon}: {_num(r.get('actual_buyback_tokens'), 'SKY')}, "
                          f"{_num(r.get('actual_buyback_usd'), '$')}")
    spot.manual(item, "monthly SKY bought vs Sky's announced figures", tok,
                "Sky's own monthly buyback posts (forum.sky.money, Stage 2 / Smart Burn Engine updates) — "
                "info.skyeco.com disallows robots; compare the months above", unit="SKY")


def spot_checks():
    """Jake, 2026-10-05: OUR figure (the store, through build_workbook's own views) beside an INDEPENDENT
    reference fetched live, the % gap, and PASS / CHECK against a stated tolerance (SPOT_TOLERANCE_PCT).
    robots.txt first everywhere; the browser route only for a page that needs rendering, once. A
    reference that cannot be fetched prints where to look by hand: MANUAL, never PASS. Stores nothing."""
    spot = _Spot()
    long, rows, asof = _spot_ours()
    for fn, args in ((_spot_hyperliquid, (spot, rows)), (_spot_aethir, (spot, rows)),
                     (_spot_uniswap, (spot, rows, asof, long)), (_spot_pendle, (spot, rows, long)),
                     (_spot_sky, (spot, rows, long, asof))):
        try:
            fn(*args)
        except Exception as e:  # noqa: BLE001 — one item failing must not stop the rest
            print(f"  {fn.__name__} FAILED: {type(e).__name__}: {e}")
            spot._add(fn.__name__, "MANUAL", f"probe failed: {type(e).__name__}")
    spot.summary()
    print("  Nothing was stored. PASTE BACK the whole section.")



# ===== JAKE'S PROBES15 (2026-10-07): Ether.fi archive share price + contract names, Fluid vesting, Maple 0x58be0049,
# Aerodrome managed veNFTs, Pendle's own epoch revenues. Reads only; nothing is stored. =====
def _selx(sig: str) -> str:
    from eth_utils import keccak                          # noqa: PLC0415
    return "0x" + keccak(text=sig).hex()[:8]


def _word(n: int) -> str:
    return hex(int(n))[2:].rjust(64, "0")


def _explorer():
    """(ExplorerLogs, first configured explorer name for Ethereum) or (None, why). Keys come from .env, never echoed."""
    try:
        from dotenv import load_dotenv                    # noqa: PLC0415
        load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
    except ImportError:
        pass
    try:
        from fetch.explorer import ExplorerLogs           # noqa: PLC0415
    except ImportError as e:
        return None, f"fetch.explorer not importable: {e}"
    ex = ExplorerLogs()
    names = ex.configured(1)
    return (ex, names[0]) if names else (None, "no explorer key in .env for Ethereum")


def _block_at(ts: int):
    ex, name = _explorer()
    if ex is None:
        return None
    try:
        return ex.block_at(1, int(ts))
    except Exception as e:  # noqa: BLE001
        print(f"    block_at({ts}) refused — {str(e)[:120]}")
        return None


def _source(addr: str, chain_id: int = 1) -> dict:
    """Etherscan-style getsourcecode for one address: {name, proxy, implementation, abi (list), why}."""
    import json as _json                                   # noqa: PLC0415
    ex, name = _explorer()
    if ex is None:
        return {"why": name}
    try:
        res = ex._call(name, chain_id, {"module": "contract", "action": "getsourcecode", "address": addr})  # noqa: SLF001
    except Exception as e:  # noqa: BLE001
        return {"why": f"getsourcecode refused — {str(e)[:120]}"}
    r = (res or [{}])[0] if isinstance(res, list) else {}
    try:
        abi = _json.loads(r.get("ABI") or "[]")
    except ValueError:
        abi = []
    return {"name": r.get("ContractName") or "(not verified)", "proxy": str(r.get("Proxy")) == "1",
            "implementation": r.get("Implementation") or "", "abi": abi if isinstance(abi, list) else []}


def _abi_selectors(abi: list) -> dict:
    out = {}
    for f in abi:
        if f.get("type") == "function":
            sig = f"{f['name']}({','.join(i['type'] for i in f.get('inputs') or [])})"
            out[_selx(sig)] = sig
    return out


ETHERFI_SETHFI_VAULT = "0x86B5780b606940Eb59A062aA85a07959518c0161"
ETHERFI_ETHFI = "0xFe0c30065B384F05761f15d0CC899D4F9F9Cc0eB"


def etherfi_vault_archive():
    """THE DECISIVE CHECK (Jake's probes15 1a): the sETHFI vault's own convertToAssets(1e18), totalAssets(),
    totalSupply() and ETHFI.balanceOf(vault) at the blocks nearest ~365 and ~180 days ago and today (archive). Set
    against the rebuilt walk 0.940728 -> 1.246158: if convertToAssets moves the same way the rebuilt A/S is the vault's
    own accounting; if it moves less, the rebuild counts flows the vault does not (queued withdrawals, round trips)."""
    import time as _time                                   # noqa: PLC0415
    head("ETHER.FI — sETHFI vault share price at ~365 / ~180 days ago and today (archive)")
    now = int(_time.time())
    rows = []
    for label, days in (("~365 days ago", 365), ("~180 days ago", 180), ("today", 0)):
        blk = "latest" if days == 0 else _block_at(now - days * 86400)
        if blk is None:
            print(f"  {label}: no block (needs an explorer key for getblocknobytime)")
            continue
        tag = blk if blk == "latest" else hex(blk)
        def rd(data, to=ETHERFI_SETHFI_VAULT):
            w, _ = eth_call(to, data, tag)
            return None if not w or w == "0x" else int(w[:66], 16)
        cta = rd(SEL_CONVERT_TO_ASSETS + _word(10 ** 18))
        ta, ts_ = rd(_selx("totalAssets()")), rd("0x18160ddd")
        bal = rd(SEL_BALANCE_OF + ETHERFI_SETHFI_VAULT.lower()[2:].rjust(64, "0"), ETHERFI_ETHFI)
        aps = (bal / ts_) if bal is not None and ts_ else None
        rows.append((label, cta))
        print(f"  {label:<14} block {blk}: convertToAssets(1e18) "
              + (f"{cta / 1e18:.6f}" if cta is not None else "UNREADABLE (archive needed?)")
              + f"; totalAssets {('%.2f' % (ta / 1e18)) if ta is not None else '-'}"
              + f"; totalSupply {('%.2f' % (ts_ / 1e18)) if ts_ is not None else '-'}"
              + f"; ETHFI held {('%.2f' % (bal / 1e18)) if bal is not None else '-'}"
              + (f"; held / supply {aps:.6f}" if aps else ""))
    got = [(l, c) for l, c in rows if c]
    if len(got) >= 2:
        g = got[-1][1] / got[0][1]
        print(f"\n  convertToAssets {got[0][0]} -> {got[-1][0]}: {g - 1:+.2%} (rebuilt walk over 365 days: +32.47%, "
              f"0.940728 -> 1.246158)")
    print("  PASTE BACK the section: a convertToAssets rise well under +32% means the rebuilt walk counts flows the "
          "vault does not (the reward-only walk, sethfi_aps_reward_only, is then the one to keep).")


ETHERFI_TELLER = "0x35dD2463fA7a335b721400C5Ad8Ba40bD85c179b"


def etherfi_accountant():
    """Jake's probes16 1a: the BoringVault's TRUE share price. The Teller's accountant() (immutable), checked against
    accountant.vault(), then getRate() / decimals() at ~365 and ~180 days ago and today — the same three blocks as
    etherfi_vault_archive. The pipeline reads the same (fetch/share_price.py, accountant_rate) daily."""
    import time as _time                                   # noqa: PLC0415
    head("ETHER.FI — the BoringVault Accountant's getRate() at ~365 / ~180 days ago and today")
    w, _ = eth_call(ETHERFI_TELLER, _selx("accountant()"))
    acc = "0x" + w[-40:] if w and len(w) >= 42 else None
    if not acc:
        print("  Teller.accountant() UNREADABLE")
        return
    v, _ = eth_call(acc, _selx("vault()"))
    vault = "0x" + v[-40:] if v and len(v) >= 42 else "?"
    ok = vault.lower() == ETHERFI_SETHFI_VAULT.lower()
    dec = _uint(acc, _selx("decimals()"), "ethereum") or 18
    print(f"  accountant {acc} ({_source(acc).get('name', '?')}); vault() {vault} — "
          + ("MATCHES the sETHFI vault" if ok else "DOES NOT match the sETHFI vault"))
    now, got = int(_time.time()), []
    for label, days in (("~365 days ago", 365), ("~180 days ago", 180), ("today", 0)):
        blk = "latest" if days == 0 else _block_at(now - days * 86400)
        if blk is None:
            print(f"  {label}: no block")
            continue
        r, _ = eth_call(acc, _selx("getRate()"), blk if blk == "latest" else hex(blk))
        rate = int(r[:66], 16) / 10 ** dec if r and r != "0x" else None
        got.append((label, days, rate))
        print(f"  {label:<14} block {blk}: getRate {rate:.6f}" if rate else f"  {label}: getRate UNREADABLE")
    pts = [(d, r) for _l, d, r in got if r]
    if len(pts) >= 2:
        (d0, r0), (d1, r1) = pts[0], pts[-1]
        span = max(d0 - d1, 1)
        print(f"\n  getRate {r1 / r0 - 1:+.2%} over ~{span} days = {(r1 / r0) ** (365 / span) - 1:.2%}/yr "
              f"(Ethereum-only held/supply read +32.4% over the same year)")
    print("  PASTE BACK the section.")


ETHERFI_CONTRACTS = {
    "0xCF413A1989e33C8Ef59fbA79935d93205C9BE4c7": "received 7.85M from the vault and 7.85M from 0xb26bd8d1; sent 5.42M back",
    "0xF4e147Db314947fC1275a8CbB6Cde48c510cd8CF": "231 sETHFI burns with no vault ETHFI out; sent 35.09M to 0xe0080d2f",
    "0xe0080d2F853ecDdbd81A643dC10DA075Df26fD3f": "holds 31.08M ETHFI; sent 4.96M back into the vault",
    "0xB26bD8D1FD5415eED4C99f9fB6A278A42E7d1BA8": "sent 7.85M ETHFI to 0xcf413a19",
    "0x35dD2463fA7a335b721400C5Ad8Ba40bD85c179b": "called with selector 0x05921740 in the sample txs",
    "0x86B5780b606940Eb59A062aA85a07959518c0161": "the sETHFI vault itself",
}
ETHERFI_SELECTORS = {"0x05921740": "0x35dD2463fA7a335b721400C5Ad8Ba40bD85c179b",
                     "0xc3de453d": "0xF4e147Db314947fC1275a8CbB6Cde48c510cd8CF"}


def etherfi_contract_ids():
    """Jake's probes15 1b: every contract in the sETHFI flows named by its verified source (Etherscan getsourcecode
    ContractName; a proxy's implementation followed), and the two sample selectors decoded against the called
    contract's own verified ABI. The decomposition classes them (bridge_shapes / strategy_counterparties / oft_adapters in
    config): a queue's burns and payouts are one withdrawal, a round trip returns the holders' own assets — neither is a
    reward. Reads only."""
    head("ETHER.FI — the sETHFI flow contracts by verified name, and the sample selectors decoded")
    abis = {}
    for a, why in ETHERFI_CONTRACTS.items():
        s = _source(a)
        if "why" in s:
            print(f"  {a}: {s['why']}")
            continue
        line = f"  {a}  {_code(a, 'ethereum'):<8} {s['name']}"
        sels = _abi_selectors(s["abi"])
        if s["proxy"] and s["implementation"]:
            impl = _source(s["implementation"])
            line += f"  (proxy -> {s['implementation']} {impl.get('name', '?')})"
            sels.update(_abi_selectors(impl.get("abi") or []))
        owners, t = _safe_owners(a)
        if owners:
            line += f"  Safe {t}-of-{len(owners)}"
        abis[a.lower()] = sels
        print(line + f"\n      {why}")
    print("\n  SAMPLE SELECTORS:")
    for sel, to in ETHERFI_SELECTORS.items():
        sig = (abis.get(to.lower()) or {}).get(sel)
        print(f"    {sel} on {to}: {sig or 'not in its verified ABI (unverified, or a proxy whose ABI was not read)'}")
    print("  PASTE BACK the section. Jake's run 2026-10-07 20:57 named them (Teller bridge, TopUpFactory, OFT adapter, "
          "PositionManager): config decompose.bridge_shapes / strategy_counterparties / oft_adapters follow them.")


FLUID_TOKEN = "0x6f40d4A6237C257fff2dB00FA0510DeEECd303eb"
FLUID_VESTING_CANDIDATES = {
    "0x52Aa899454998Be5b000Ad077a46Bbe360F4e497": "7.5M in from the Team Multisig, holds 2.63M",
    "0xc1cd3D0913f4633b43FcdDBCd7342bC9b71C676f": "5M in, holds 2.10M",
    "0xa338ac3eF9ba403F3732755fE1cc1A184415B5b8": "5M in, holds 3.19M",
    "0x1716f0C19CbDe6644356a79fBE19361B0790f152": "2.6M in, holds 2.5M",
    "0x19934Bf00B1C3cAA244228563257e32d95aFc257": "3M in, holds 0.44M",
}


def fluid_vesting_recipients():
    """Jake's probes15 2: each earlier Team Multisig recipient — verified name, then the two vesting shapes' getters:
    TreasuryVester (recipient, vestingAmount, vestingBegin, vestingCliff, vestingEnd, lastUpdate — Instadapp's INST
    vester) and OpenZeppelin VestingWallet (owner/beneficiary, start, duration, released(token), releasable(token)).
    The UNVESTED part (not yet claimable) of a vesting contract's FLUID is non-circulating. Reads only."""
    import time as _time                                   # noqa: PLC0415
    head("FLUID — earlier Team Multisig recipients: vesting contracts? (verified source, beneficiary, schedule)")
    now = int(_time.time())
    tok = FLUID_TOKEN.lower()[2:].rjust(64, "0")
    total_unvested = 0.0
    for a, why in FLUID_VESTING_CANDIDATES.items():
        s = _source(a)
        bal = (_bal(FLUID_TOKEN, a, "ethereum") or 0) / 1e18
        print(f"\n  {a}  {_code(a, 'ethereum')}  {s.get('name', s.get('why', '?'))} — {why}; FLUID now {bal:,.0f}")
        g = lambda sig, args="": _uint(a, _selx(sig) + args, "ethereum")  # noqa: E731
        tv = {k: g(f"{k}()") for k in ("vestingAmount", "vestingBegin", "vestingCliff", "vestingEnd", "lastUpdate")}
        rec, _ = eth_call(a, _selx("recipient()"))
        if tv["vestingEnd"]:
            b, e = tv["vestingBegin"] or 0, tv["vestingEnd"]
            frac_left = max(0.0, min(1.0, (e - now) / (e - b))) if e > b else 0.0
            unv = (tv["vestingAmount"] or 0) / 1e18 * frac_left
            total_unvested += min(unv, bal)
            print(f"    TreasuryVester: recipient {('0x' + rec[-40:]) if rec and len(rec) >= 42 else '?'}; amount "
                  f"{(tv['vestingAmount'] or 0) / 1e18:,.0f}; {pd_ts(b)} .. {pd_ts(e)} (cliff {pd_ts(tv['vestingCliff'])}); "
                  f"unvested now ~{min(unv, bal):,.0f}")
            continue
        start, dur = g("start()"), g("duration()")
        if start is not None and dur:
            rel = (g("releasable(address)", tok) or 0) / 1e18
            ben, _ = eth_call(a, _selx("owner()"))
            unv = max(0.0, bal - rel)
            total_unvested += unv
            print(f"    VestingWallet: owner {('0x' + ben[-40:]) if ben and len(ben) >= 42 else '?'}; {pd_ts(start)} + "
                  f"{dur / 86400:,.0f} days; released {(g('released(address)', tok) or 0) / 1e18:,.0f}; releasable "
                  f"{rel:,.0f}; unvested now {unv:,.0f}")
            continue
        owners, t = _safe_owners(a)
        print("    not a TreasuryVester or VestingWallet" + (f" — a Safe {t}-of-{len(owners)}" if owners else
                                                              " (read its verified source above)"))
    print(f"\n  UNVESTED in vesting contracts, total ~{total_unvested:,.0f} FLUID — non-circulating once wired.")
    print("  PASTE BACK the section; a vesting contract is wired with its schedule as the source.")


def pd_ts(t):
    import pandas as pd                                    # noqa: PLC0415
    return "-" if not t else str(pd.Timestamp(int(t), unit="s").date())


MAPLE_SSF_PARTIAL = "0x58BE00490D6a5D298d61f24226d2397983Ee39A1"
MAPLE_STSYRUP_CONTRACT_PREFIX = "0xc7e8b36e"                 # the stSYRUP contract — never a candidate
MAPLE_POISON_LOOKALIKES = {"0x3fcdb6dc": "0x3fcdcc5b"}      # lookalike prefix -> the real prefix it imitates
UNIV3_NPM = "0xC36442b4a4522E871399CD717aBDD847Ab11FE88"
UNIV4_POOL_MANAGER = "0x000000000004444c5dc75cB358380D2e3dE08A90"


def _v3_amounts(liq: int, sqrt_p: int, tl: int, tu: int) -> tuple:
    """(amount0, amount1) of a Uniswap v3 position (raw units) from its liquidity and the pool's sqrtPriceX96."""
    import math                                            # noqa: PLC0415
    sa, sb, sp = math.sqrt(1.0001 ** tl) * 2 ** 96, math.sqrt(1.0001 ** tu) * 2 ** 96, float(sqrt_p)
    if sp <= sa:
        return liq * (sb - sa) * 2 ** 96 / (sa * sb), 0.0
    if sp >= sb:
        return 0.0, liq * (sb - sa) / 2 ** 96
    return liq * (sb - sp) * 2 ** 96 / (sp * sb), liq * (sp - sa) / 2 ** 96


def maple_ssf_partial():
    """Jake's probes15 3: 0x58be0049 (got 76,124,988 SYRUP from 0xd6d4; holds 48,624,988) tracks the SSF on 77 of 420
    days. Its verified name; the days it matches (as runs); where its SYRUP went when it diverged (recipients, LP
    managers flagged); its Uniswap v3 positions decomposed to SYRUP; then 0x58be0049 + its LP SYRUP + the wallets it
    funded, tested against the SSF. stSYRUP's contract and the 0x3fcdb6dc lookalike of 0x3fcdcc5b are excluded."""
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    from fetch import maple_transparency as mt             # noqa: PLC0415
    from fetch.scrape import robots_verdict                # noqa: PLC0415
    head("MAPLE — 0x58be0049: identity, the days it tracks the SSF, where it diverged, LP positions, combinations")
    syrup = config.PROJECT_BY_NAME["Maple"]["contracts"]["token"]["address"]
    s = _source(MAPLE_SSF_PARTIAL)
    print(f"  {MAPLE_SSF_PARTIAL}  {_code(MAPLE_SSF_PARTIAL, 'ethereum')}  {s.get('name', s.get('why'))}"
          + (f" (proxy -> {s['implementation']})" if s.get("proxy") else ""))
    owners, t = _safe_owners(MAPLE_SSF_PARTIAL)
    if owners:
        print(f"    Safe {t}-of-{len(owners)}: {', '.join(o[:10] + '…' for o in owners)}")
    url = "https://maple.finance/transparency"
    ok, why = robots_verdict(url)
    if not ok:
        print(f"  robots DISALLOWS {url} — {why}")
        return
    df = mt.ssf_frame(requests.get(url, headers=_ua(), timeout=TIMEOUT).text)
    if isinstance(df, str):
        print(f"  SSF series: {df}")
        return
    ssf = df.set_index("day")["syrup"]
    h, how = _balance_history(syrup, MAPLE_SSF_PARTIAL)
    if h is None:
        print(f"  balance history: {how}")
        return
    common = h.index.intersection(ssf.index)
    pct = (h.loc[common] / ssf.loc[common] - 1) * 100
    ok_ = pct.abs() <= MAPLE_SSF_MATCH_PCT
    runs, cur = [], None
    for d, v in ok_.items():
        if v and cur is None:
            cur = [d, d]
        elif v:
            cur[1] = d
        elif cur is not None:
            runs.append(cur)
            cur = None
    if cur is not None:
        runs.append(cur)
    print(f"  matches on {int(ok_.sum())} of {len(common)} day(s); runs: "
          + ", ".join(f"{a.date()}..{b.date()}" for a, b in runs[:12]) + (" …" if len(runs) > 12 else ""))
    outs, d2 = explorer_logs(1, syrup, [TRANSFER_TOPIC, _pad(MAPLE_SSF_PARTIAL), None])
    by = {}
    for e in outs or ():
        to = "0x" + e["topics"][2][-40:]
        day = pd.Timestamp(int(e["timeStamp"]), unit="s").normalize()
        by.setdefault(to, [0.0, day])
        by[to][0] += int(e["data"], 16) / 1e18
    print(f"  SYRUP OUT of 0x58be0049: {d2}")
    funded = []
    for a, (v, d) in sorted(by.items(), key=lambda kv: -kv[1][0])[:12]:
        low = a.lower()
        if low.startswith(MAPLE_STSYRUP_CONTRACT_PREFIX):
            tag = "stSYRUP contract (staking, not a candidate)"
        elif any(low.startswith(p) for p in MAPLE_POISON_LOOKALIKES):
            tag = "ADDRESS-POISONING LOOKALIKE (filtered)"
        elif low in (UNIV3_NPM.lower(), UNIV4_POOL_MANAGER.lower()):
            tag = "Uniswap LP manager — an LP position"
        else:
            tag = _code(a, "ethereum")
            funded.append(a)
        print(f"    -> {a}  {v:,.0f} SYRUP (first {d.date()})  {tag}")
    lp_syrup = 0.0
    n = _bal(UNIV3_NPM, MAPLE_SSF_PARTIAL, "ethereum") or 0
    for i in range(int(n)):
        tid = _uint(UNIV3_NPM, _selx("tokenOfOwnerByIndex(address,uint256)") + MAPLE_SSF_PARTIAL.lower()[2:].rjust(64, "0")
                    + _word(i), "ethereum")
        w, _ = eth_call(UNIV3_NPM, _selx("positions(uint256)") + _word(tid or 0))
        if not w or len(w) < 2 + 64 * 8:
            continue
        f = [w[2 + 64 * k:2 + 64 * (k + 1)] for k in range(12)]
        t0, t1, fee = "0x" + f[2][-40:], "0x" + f[3][-40:], int(f[4], 16)
        tl, tu = [int(x, 16) - (1 << 256) if int(x, 16) >= 1 << 255 else int(x, 16) for x in (f[5], f[6])]
        liq = int(f[7], 16)
        factory = "0x1F98431c8aD98523631AE4a59f267346ea31F984"
        pw, _ = eth_call(factory, _selx("getPool(address,address,uint24)") + t0[2:].rjust(64, "0")
                         + t1[2:].rjust(64, "0") + _word(fee))
        pool = "0x" + pw[-40:] if pw else None
        sw, _ = eth_call(pool, _selx("slot0()")) if pool else (None, None)
        if not sw or not liq:
            print(f"    v3 position {tid}: liquidity {liq}, pool slot0 unreadable")
            continue
        a0, a1 = _v3_amounts(liq, int(sw[2:66], 16), tl, tu)
        mine = a0 if t0.lower() == syrup.lower() else a1 if t1.lower() == syrup.lower() else 0.0
        lp_syrup += mine / 1e18
        print(f"    v3 position {tid}: {t0[:10]}…/{t1[:10]}… fee {fee}, ticks {tl}..{tu}: SYRUP {mine / 1e18:,.0f}")
    print(f"  Uniswap v3 positions held: {n}; SYRUP inside them now {lp_syrup:,.0f} (v4 positions are not decomposed)")
    hist = {"0x58be0049": h}
    for a in funded[:6]:
        fh, _h = _balance_history(syrup, a)
        if fh is not None:
            hist[a] = fh
    def test(label, series):
        cm = series.index.intersection(ssf.index)
        if not len(cm):
            return
        p = (series.loc[cm] / ssf.loc[cm] - 1) * 100
        w = int((p.abs() <= MAPLE_SSF_MATCH_PCT).sum())
        print(f"    {label}: {len(cm)} day(s), median {p.median():+.2f}%, {w} within {MAPLE_SSF_MATCH_PCT}%"
              + ("  <-- MATCH" if w == len(cm) else ""))
    print("  COMBINATIONS against the SSF (LP SYRUP added at today's amount to the latest day only):")
    base = h.copy()
    if lp_syrup:
        base.iloc[-1] += lp_syrup
        test("0x58be0049 + its v3 LP SYRUP", base)
    acc = base.copy()
    for a, fh in list(hist.items())[1:]:
        test(f"0x58be0049 + {a[:10]}…", h.add(fh, fill_value=0).sort_index().ffill())
        acc = acc.add(fh, fill_value=0)
    test("0x58be0049 + LP + every wallet it funded", acc.sort_index().ffill())
    print("  PASTE BACK the section: the executor of the buyback (root D) is among 0x58be0049's SYRUP INFLOWS once its "
          "role is known.")


def aerodrome_managed_venfts():
    """Jake's probes15 4: the filing wallets' 50 veNFTs read locked = 0 — consistent with locks DEPOSITED into managed
    veNFTs (depositManaged zeroes locked[tokenId] and records weights[tokenId][mTokenId]). For every veNFT the filing
    wallets own: escrowType, idToManaged, weights. Then every managed veNFT (CreateManaged events): owner, locked amount,
    permanent. And CoinGecko's basis: total - CoinGecko set against the lock legs (all, permanent, non-permanent,
    managed). Reads only (VotingEscrow, contracts@1ba30815)."""
    import sqlite3                                         # noqa: PLC0415
    head("AERODROME — managed veNFTs: the filing wallets' deposits, every managed NFT's owner, CoinGecko's basis")
    managed_w = {}
    for owner, label in AERO_FILING_WALLETS.items():
        n = _bal(AERO_VE, owner, "base") or 0
        dep = 0.0
        for i in range(int(n)):
            tid = _uint(AERO_VE, SEL_OWNER_TOKEN + owner.lower()[2:].rjust(64, "0") + _word(i), "base")
            if tid is None:
                continue
            mid = _uint(AERO_VE, _selx("idToManaged(uint256)") + _word(tid), "base") or 0
            if mid:
                w = (_uint(AERO_VE, _selx("weights(uint256,uint256)") + _word(tid) + _word(mid), "base") or 0) / 1e18
                dep += w
                managed_w[mid] = managed_w.get(mid, 0.0) + w
        print(f"  {owner}  {label:<38} {int(n):>3} veNFT(s); deposited into managed NFTs {dep:,.0f} AERO")
    topic = "0x" + __import__("eth_utils").keccak(
        text="CreateManaged(address,uint256,address,address,address)").hex()
    logs, d = explorer_logs(8453, AERO_VE, [topic])
    print(f"\n  CreateManaged events: {d}")
    tot_m = perm_m = 0.0
    for e in logs or ():
        mid = int(e["topics"][2], 16)
        own = "0x" + e["topics"][1][-40:]
        w, _ = eth_call(AERO_VE, SEL_LOCKED + _word(mid), chain="base")
        amt = 0.0
        if w and len(w) >= 2 + 64 * 3:
            raw = int(w[2:66], 16)
            amt = (raw - (1 << 256) if raw >= 1 << 255 else raw) / 1e18
            perm_m += amt if int(w[130:194], 16) else 0.0
        tot_m += amt
        cur, _ = eth_call(AERO_VE, _selx("ownerOf(uint256)") + _word(mid), chain="base")
        cur = "0x" + cur[-40:] if cur and len(cur) >= 42 else own
        mark = {k.lower(): v for k, v in AERO_FILING_WALLETS.items()}.get(cur.lower(), "")
        if amt >= 1e6 or mid in managed_w or mark:
            print(f"    managed #{mid}: owner {cur} {mark}; locked {amt:,.0f} AERO; filing wallets' deposits in it "
                  f"{managed_w.get(mid, 0.0):,.0f}")
    print(f"  managed NFTs: {len(logs or ())}, locked {tot_m:,.0f} AERO (permanent {perm_m:,.0f})")
    import config                                          # noqa: PLC0415
    token = config.PROJECT_BY_NAME["Aerodrome"]["contracts"]["token"]["address"]
    total = (_uint(token, "0x18160ddd", "base") or 0) / 1e18
    ve_all = (_uint(AERO_VE, SEL_SUPPLY, "base") or 0) / 1e18
    perm_all = (_uint(AERO_VE, _selx("permanentLockBalance()"), "base") or 0) / 1e18
    try:
        cg = sqlite3.connect("metrics.db").execute(
            "SELECT value, date FROM metrics WHERE project='Aerodrome' AND metric='circulating_supply' "
            "ORDER BY date DESC LIMIT 1").fetchone()
    except Exception:  # noqa: BLE001
        cg = None
    print(f"\n  AERO total {total:,.0f}; every lock {ve_all:,.0f} (permanent {perm_all:,.0f}, non-permanent "
          f"{ve_all - perm_all:,.0f}); managed {tot_m:,.0f}")
    if cg:
        ex = total - float(cg[0])
        print(f"  CoinGecko circulating {float(cg[0]):,.0f} ({cg[1]}) -> CoinGecko EXCLUDES {ex:,.0f}. Against: all locks "
              f"{ve_all:,.0f} ({ex - ve_all:+,.0f}); non-permanent {ve_all - perm_all:,.0f} ({ex - ve_all + perm_all:+,.0f}); "
              f"permanent {perm_all:,.0f} ({ex - perm_all:+,.0f})")
    print("  PASTE BACK the section: the managed NFTs the team owns (the '95M in permanent veNFTs') are wired as "
          "non-circulating; the leg CoinGecko's exclusion matches is its basis.")


def pendle_epoch_revenues():
    """Root O (Pendle): spendle/data's per-epoch `revenues` and `fees` — Pendle's OWN revenue per 14-day epoch — printed
    raw with the scales tried for the distributions (/1, /1e-7, /1e18), so the unit is read before anything is wired
    against DefiLlama's revenue for the same epochs. Reads only."""
    import pandas as pd                                    # noqa: PLC0415
    head("PENDLE — spendle/data per-epoch revenues and fees (Pendle's own), raw")
    try:
        d = requests.get("https://api-v2.pendle.finance/core/v1/spendle/data", headers=_ua(), timeout=TIMEOUT).json()
    except Exception as e:  # noqa: BLE001
        print(f"  spendle/data UNREACHABLE — {e}")
        return
    h = (d or {}).get("sPendleHistoricalData") or {}
    ts = h.get("timestamps") or []
    for key in ("revenues", "fees", "allTimeRevenues"):
        vals = h.get(key)
        if not isinstance(vals, list):
            print(f"  {key}: {str(vals)[:120]}")
            continue
        print(f"  {key}:")
        for t, v in list(zip(ts, vals))[-6:]:
            t = int(float(t))
            day = pd.Timestamp(t, unit="s" if t < 10 ** 11 else "ms").date()
            print(f"    epoch {day}: raw {v!r}")
    print("  PASTE BACK the section with DefiLlama's Pendle revenue for two of these epochs; the matching scale wires "
          "revenues as Pendle's first-party revenue reference.")



# ===== JAKE'S PROBES16 (2026-10-07 20:57): the Maple SSF trail, Fluid's Avocado owners, Hyperliquid's pool release
# compared day by day. Reads only; nothing is stored. =====
MAPLE_SSF_NEXT = "0x99f03ca02b232dc124b62b8cf40b2bfd21eae9ca"      # EOA: 27.5M SYRUP from 0x58be0049 on 2025-10-29
MAPLE_TRAIL_FRAGMENTED = 6                                        # more recipients than this: "awaiting Maple"
UNIV4_POSITION_MANAGER = "0xbD216513d74C8cf14cf4747E6AaA6420FF64ee9e"


def maple_ssf_trail():
    """Jake's probes16 3: 0x58BE0049 (Safe 3-of-5) matched the SSF 2025-08-13..10-28, then sent 27.5M SYRUP to the EOA
    0x99f03ca0 on 2025-10-29. (a) The Safe's owners against 0xd6d4's signers — Maple-controlled if they overlap.
    (b) 0x99f03ca0's SYRUP onward (recipients, Uniswap v4 positions flagged). (c) 0x58be0049 + 0x99f03ca0 + its
    recipients against the SSF from 2025-10-29. A trail that fragments beyond MAPLE_TRAIL_FRAGMENTED recipients without
    a match is reported "awaiting Maple"."""
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    from fetch import maple_transparency as mt             # noqa: PLC0415
    from fetch.scrape import robots_verdict                # noqa: PLC0415
    head("MAPLE — the SSF trail after 2025-10-28: 0x58be0049's owners vs 0xd6d4's, and 0x99f03ca0 onwards")
    syrup = config.PROJECT_BY_NAME["Maple"]["contracts"]["token"]["address"]
    safe_o, safe_t = _safe_owners(MAPLE_SSF_PARTIAL)
    dao_o, dao_t = _safe_owners(MAPLE_DAO)
    shared = sorted(set(safe_o) & set(dao_o))
    print(f"  0x58be0049 Safe {safe_t}-of-{len(safe_o)}; 0xd6d4 Safe {dao_t}-of-{len(dao_o)}; shared owners "
          f"{len(shared)}: {', '.join(o[:10] + '…' for o in shared) or 'none'}")
    print("    -> " + ("MAPLE-CONTROLLED (shared signers)" if shared else "no shared signer with Maple's DAO multisig"))
    print(f"  {MAPLE_SSF_NEXT}: {_code(MAPLE_SSF_NEXT, 'ethereum')}; SYRUP now "
          f"{(_bal(syrup, MAPLE_SSF_NEXT, 'ethereum') or 0) / 1e18:,.0f}")
    outs, d = explorer_logs(1, syrup, [TRANSFER_TOPIC, _pad(MAPLE_SSF_NEXT), None])
    by = {}
    for e in outs or ():
        to = "0x" + e["topics"][2][-40:]
        day = pd.Timestamp(int(e["timeStamp"]), unit="s").normalize()
        by.setdefault(to, [0.0, day])
        by[to][0] += int(e["data"], 16) / 1e18
    print(f"  SYRUP OUT of 0x99f03ca0: {d}")
    rec = []
    for a, (v, day) in sorted(by.items(), key=lambda kv: -kv[1][0])[:12]:
        low = a.lower()
        tag = ("Uniswap v4 PositionManager — an LP position (not decomposed)" if low == UNIV4_POSITION_MANAGER.lower()
               else "Uniswap v3 NPM — an LP position" if low == UNIV3_NPM.lower()
               else "ADDRESS-POISONING LOOKALIKE (filtered)" if any(low.startswith(x) for x in MAPLE_POISON_LOOKALIKES)
               else _code(a, "ethereum"))
        print(f"    -> {a}  {v:,.0f} SYRUP (first {day.date()})  {tag}")
        if "LOOKALIKE" not in tag and "Uniswap" not in tag:
            rec.append(a)
    url = "https://maple.finance/transparency"
    ok, why = robots_verdict(url)
    if not ok:
        print(f"  robots DISALLOWS {url} — {why}")
        return
    df = mt.ssf_frame(requests.get(url, headers=_ua(), timeout=TIMEOUT).text)
    if isinstance(df, str):
        print(f"  SSF series: {df}")
        return
    ssf = df.set_index("day")["syrup"]
    ssf = ssf[ssf.index >= pd.Timestamp("2025-10-29")]
    hist = {}
    for a in [MAPLE_SSF_PARTIAL, MAPLE_SSF_NEXT, *rec[:MAPLE_TRAIL_FRAGMENTED]]:
        h, _how = _balance_history(syrup, a)
        if h is not None:
            hist[a] = h
    acc, hit = None, False
    print("  CUMULATIVE against the SSF from 2025-10-29:")
    for a, h in hist.items():
        acc = h if acc is None else acc.add(h, fill_value=0)
        s_ = acc.sort_index().ffill()
        cm = s_.index.intersection(ssf.index)
        if not len(cm):
            continue
        pct = (s_.loc[cm] / ssf.loc[cm] - 1) * 100
        w = int((pct.abs() <= MAPLE_SSF_MATCH_PCT).sum())
        hit = hit or w == len(cm)
        print(f"    + {a[:10]}…: {len(cm)} day(s), median {pct.median():+.2f}%, {w} within {MAPLE_SSF_MATCH_PCT}%"
              + ("  <-- MATCH" if w == len(cm) else ""))
    if not hit and len(by) > MAPLE_TRAIL_FRAGMENTED:
        print(f"\n  VERDICT: the trail FRAGMENTS ({len(by)} recipients) with no match — the SSF's wallets are "
              f"AWAITING MAPLE (ask Maple for the SSF's addresses).")
    elif not hit:
        print("\n  VERDICT: no match yet — paste back; LP positions (v4) are not decomposed here.")
    print("  PASTE BACK the section.")


FLUID_AVOCADO_WALLETS = {"0xa338ac3eF9ba403F3732755fE1cc1A184415B5b8": "3.19M FLUID",
                         "0x1716f0C19CbDe6644356a79fBE19361B0790f152": "2.5M FLUID",
                         "0x19934Bf00B1C3cAA244228563257e32d95aFc257": "0.44M FLUID"}
FLUID_TEAM_MULTISIGS = ("0x4F6F977aCDD1177DCD81aB83074855EcB9C2D49e", "0x1e2e1aeD876f67Fe4Fd54090FD7B8F57Ce234219")


def fluid_avocado_owners():
    """Jake's probes16 4: each Avocado smart wallet's owner() (AvocadoMultisig), against the two Team Multisigs and their
    Safe owners. Owned by a Team Multisig or one of its signers -> a team holding (non-circulating, config
    CIRCULATING_ONCHAIN Fluid decision rule); otherwise circulating. Reads only."""
    head("FLUID — the three Avocado wallets' owners vs the Team Multisigs and their signers")
    team = {a.lower() for a in FLUID_TEAM_MULTISIGS}
    signers = set()
    for t in FLUID_TEAM_MULTISIGS:
        o, th = _safe_owners(t)
        signers |= set(o)
        print(f"  team multisig {t}: Safe {th}-of-{len(o)}" if o else f"  team multisig {t}: not a Safe")
    team_hits = 0
    for a, why in FLUID_AVOCADO_WALLETS.items():
        w, _ = eth_call(a, _selx("owner()"))
        own = "0x" + w[-40:].lower() if w and len(w) >= 42 else None
        bal = (_bal(FLUID_TOKEN, a, "ethereum") or 0) / 1e18
        verdict = ("TEAM (owned by a Team Multisig)" if own in team else
                   "TEAM (owned by a Team Multisig signer)" if own in signers else
                   "not the team — circulating" if own else "owner() UNREADABLE")
        team_hits += verdict.startswith("TEAM")
        print(f"  {a} ({why}; FLUID now {bal:,.0f}): owner {own or '?'} -> {verdict}")
    print(f"\n  {team_hits} of {len(FLUID_AVOCADO_WALLETS)} are team holdings. PASTE BACK: team-owned wallets are wired "
          f"non-circulating and Fluid's on-chain set becomes primary (the decision rule in config).")


def hl_pool_release_compare():
    """Jake's probes16 6: Hyperliquid's a4_pool_release headline against the tokenDetails reference, DAY BY DAY from
    metrics.db: ours (d CoinGecko circulating − d CoinGecko total, pool_release_tokens) beside d(tokenDetails
    circulatingSupply) + the AF buyback on the same day, the covered days and the totals — why the row fails."""
    import sqlite3                                         # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    head("HYPERLIQUID — pool release (ours) vs d(tokenDetails circulating) + AF buyback, day by day")
    try:
        con = sqlite3.connect("metrics.db")
        q = ("SELECT date, metric, value FROM metrics WHERE project='Hyperliquid' AND metric IN "
             "('pool_release_tokens','circulating_supply_first_party','actual_buyback_tokens','circulating_supply',"
             "'total_supply') AND date >= date('now','-95 day')")
        df = pd.read_sql_query(q, con)
    except Exception as e:  # noqa: BLE001
        print(f"  metrics.db unreadable — {e}")
        return
    if df.empty:
        print("  no Hyperliquid rows in the last 95 days")
        return
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()
    w = df.drop_duplicates(["date", "metric"], keep="last").pivot(index="date", columns="metric", values="value")
    w = w.sort_index()
    fp = w.get("circulating_supply_first_party")
    w["d_first_party"] = fp.diff() if fp is not None else float("nan")
    for c in ("circulating_supply", "total_supply"):
        if c in w:
            w[f"d_{c}"] = w[c].diff()
    w["ref"] = w["d_first_party"] + w.get("actual_buyback_tokens", 0).fillna(0)
    cols = [c for c in ("pool_release_tokens", "d_circulating_supply", "d_total_supply", "d_first_party",
                        "actual_buyback_tokens", "ref") if c in w]
    print(w[cols].tail(20).to_string(float_format=lambda x: f"{x:,.0f}"))
    ours = w["pool_release_tokens"].dropna() if "pool_release_tokens" in w else pd.Series(dtype=float)
    both = w.dropna(subset=[c for c in ("pool_release_tokens", "ref") if c in w])
    print(f"\n  ours: {len(ours)} day(s), sum {ours.sum():,.0f}, mean {ours.mean():,.0f}/day")
    if len(both):
        print(f"  shared days {len(both)}: ours {both['pool_release_tokens'].sum():,.0f} vs ref {both['ref'].sum():,.0f} "
              f"({both['pool_release_tokens'].sum() / both['ref'].sum() - 1:+.1%})" if both['ref'].sum() else "")
    print("  PASTE BACK the table: a CoinGecko step (circulating updated in jumps) or a total_supply that moves with the "
          "AF burns shows up here as the day the two sides part.")



# ===== JAKE'S SIGN-OFF ROUND (2026-10-07, overnight): on-chain references for rows that were first-party only. Reads
# only; nothing is stored. =====
PENDLE_TOKEN = "0x808507121B80c02388fAd14726482e061B8da827"
PENDLE_SPENDLE = "0x999999999991E178D52Cd95AFd4b00d066664144"
PENDLE_MERKLE_DEPOSITOR = "0x3dAe3d1734cA3C7B3089D4DD03C9876e0A0102b4"      # deployments/1-core.json @87685c8
PENDLE_AIRDROP_DISTRIBUTOR = "0x3942F7B55094250644cFfDa7160226Caa349A38E"   # vePendleAirdropDistributor, same file


def pendle_spendle_rewards_onchain(days: int = 120):
    """Pendle a3_protocol_yield, on-chain: sPENDLE rewards are paid by merkle "in the form of sPENDLE" every 14 days
    (documentation @3cc3658 sPENDLE.md L24-41). The merkle contract funded each epoch is NOT named in deployments/
    1-core.json, so this reads it from the chain rather than guessing: merkleDepositor.merkleDistributor(), and the
    vePendleAirdropDistributor, each with PENDLE INTO it per day (who sent it) and PENDLE from it INTO sPENDLE (claims
    staked). Set against spendle/data's per-epoch distributions in metrics.db (pendle_distributed_tokens) and the
    82,545 partial epoch Jake read on 2026-09-29; APR = epoch x 365/14 / (sPENDLE PENDLE + virtual)."""
    import sqlite3                                         # noqa: PLC0415
    import time as _t                                      # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    head(f"PENDLE — sPENDLE epoch rewards on-chain vs spendle/data ({days} days)")
    w, _ = eth_call(PENDLE_MERKLE_DEPOSITOR, _selx("merkleDistributor()"))
    dist = ("0x" + w[-40:]) if w and len(w) >= 42 else None
    print(f"  merkleDepositor.merkleDistributor() = {dist or 'UNREADABLE'}"
          + (f" ({_code(dist, 'ethereum')})" if dist else ""))
    start = _block_at(int(_t.time()) - days * 86400) or 0
    stored = pd.Series(dtype=float)
    try:
        con = sqlite3.connect("metrics.db")
        d = pd.read_sql_query("SELECT date, metric, value FROM metrics WHERE project='Pendle' AND metric IN "
                              "('pendle_distributed_tokens','locked_tokens','locked_tokens_virtual')", con)
        d["date"] = pd.to_datetime(d["date"]).dt.normalize()
        stored = d[d.metric == "pendle_distributed_tokens"].groupby("date")["value"].last().sort_index()
        stake = sum(float(d[d.metric == m].sort_values("date")["value"].iloc[-1])
                    for m in ("locked_tokens", "locked_tokens_virtual") if (d.metric == m).any())
    except Exception as e:  # noqa: BLE001
        print(f"  metrics.db unreadable — {e}")
        stake = 0.0
    print("  spendle/data distributions (stored): "
          + (", ".join(f"{i.date()} {v:,.0f}" for i, v in stored.tail(6).items()) or "none"))
    for label, addr in (("merkleDistributor", dist), ("vePendleAirdropDistributor", PENDLE_AIRDROP_DISTRIBUTOR)):
        if not addr:
            continue
        ins, why = explorer_logs(1, PENDLE_TOKEN, [TRANSFER_TOPIC, None, _pad(addr)], start)
        if ins is None:
            print(f"\n  {label} {addr}: {why}")
            continue
        by_day, senders = {}, {}
        for e in ins:
            amt = int(e["data"], 16) / 1e18
            if amt <= 0:
                continue
            day = pd.Timestamp(int(e["timeStamp"]), unit="s").normalize()
            by_day[day] = by_day.get(day, 0.0) + amt
            frm = "0x" + e["topics"][1][-40:]
            senders[frm] = senders.get(frm, 0.0) + amt
        print(f"\n  {label} {addr}: {len(ins)} PENDLE transfer(s) IN, {sum(by_day.values()):,.0f} PENDLE")
        for day, v in sorted(by_day.items())[-10:]:
            print(f"    {day.date()} {v:,.0f}")
        for frm, v in sorted(senders.items(), key=lambda kv: -kv[1])[:5]:
            print(f"    from {frm}: {v:,.0f} ({_code(frm, 'ethereum')})")
        outs, why = explorer_logs(1, PENDLE_TOKEN, [TRANSFER_TOPIC, _pad(addr), _pad(PENDLE_SPENDLE)], start)
        staked = sum(int(e["data"], 16) / 1e18 for e in outs or ())
        print(f"    PENDLE from it INTO sPENDLE (claims staked): {staked:,.0f}" + ("" if outs is not None else f" — {why}"))
        if by_day and stake:
            last = sorted(by_day.items())[-1]
            print(f"    APR if {last[0].date()}'s funding is one epoch: {last[1] * 365 / 14 / stake:.2%} on "
                  f"{stake:,.0f} sPENDLE PENDLE + virtual")
    print("  PASTE BACK: the contract whose funding days line up with the 14-day epochs and whose amounts match "
          "spendle/data (82,545 partial on 2026-09-29) is the on-chain reference; it is wired only after that match.")

MAPLE_REGISTRY_TREASURY = "0xa9466EaBd096449d650D5AEB0dD3dA6F52FD0B19"
ETHERFI_EETH = "0x35fA164735182de50811E8e2E824cFb9B6118ac2"      # etherfi-protocol/smart-contracts @15ff96d tests
ETHERFI_FOUNDATION_BUYBACK = "0x2f5301a3D59388c509C65f8698f521377D41Fd0F"
SWAP_NAME_HINTS = ("pool", "pair", "router", "swap", "settlement", "aggregat", "exchange", "1inch", "0x", "paraswap",
                   "kyber", "odos", "cow", "uniswap", "balancer", "curve", "poolmanager")


def _safes_of(owner: str) -> list:
    """Safes an address signs for, from Safe's own transaction service (api.safe.global, Ethereum). [] if unreachable."""
    try:
        r = requests.get(f"https://safe-transaction-mainnet.safe.global/api/v1/owners/{owner}/safes/", headers=_ua(),
                         timeout=TIMEOUT)
        return [s.lower() for s in (r.json() or {}).get("safes") or []] if r.ok else []
    except Exception:  # noqa: BLE001
        return []


def maple_buyback_inflows(days: int = 365):
    """Maple in_buyback (sign-off round): every Maple-controlled wallet — 0xd6d4 (DAO), 0x58be0049 (the SSF's partial
    match), 0xa9466eab (registry treasury) and every Safe sharing a signer with them (Safe transaction service) —
    and its SYRUP INFLOWS by month, split by whether the sender looks like a swap venue (verified contract name) or
    not, against the transparency page's monthly buybacks (actual_buyback_tokens in metrics.db). Reads only."""
    import sqlite3                                         # noqa: PLC0415
    import time as _t                                      # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    head(f"MAPLE — SYRUP into Maple-controlled wallets from swap venues vs the page's monthly buybacks ({days} days)")
    syrup = config.PROJECT_BY_NAME["Maple"]["contracts"]["token"]["address"]
    base = [MAPLE_DAO, MAPLE_SSF_PARTIAL, MAPLE_REGISTRY_TREASURY]
    wallets = {w.lower() for w in base}
    for w in base:
        owners, t = _safe_owners(w)
        print(f"  {w}: {'Safe ' + str(t) + '-of-' + str(len(owners)) if owners else _code(w, 'ethereum')}")
        for o in owners:
            for sf in _safes_of(o):
                wallets.add(sf)
    print(f"  wallets scanned: {len(wallets)} (the three + Safes sharing a signer)")
    start = _block_at(int(_t.time()) - days * 86400) or 0
    names, rows = {}, []
    for w in sorted(wallets):
        ins, why = explorer_logs(1, syrup, [TRANSFER_TOPIC, None, _pad(w)], start)
        if ins is None:
            print(f"    {w}: {why}")
            continue
        for e in ins:
            amt = int(e["data"], 16) / 1e18
            frm = "0x" + e["topics"][1][-40:]
            if amt <= 0 or frm.lower() in wallets:
                continue                                    # zero-value (poisoning) and internal moves are not buys
            rows.append((pd.Timestamp(int(e["timeStamp"]), unit="s"), w, frm.lower(), amt))
    if not rows:
        print("  no SYRUP inflows from outside the Maple wallets")
    df = pd.DataFrame(rows, columns=["ts", "to", "from", "syrup"])
    for frm in df["from"].unique() if len(df) else ():
        src = _source(frm)
        names[frm] = src.get("name") or src.get("why") or "?"
    if len(df):
        # THREE KINDS OF SENDER (Jake's run 2026-10-08 11:27): 0x0 is a MINT (maple_syrup_mints), not a buy and not an
        # "other sender"; swap venues by verified name; everything else.
        zero = "0x" + "0" * 40
        df["kind"] = df["from"].map(lambda f: "minted (0x0)" if f == zero else "swap venues" if any(
            h in str(names.get(f, "")).lower() for h in SWAP_NAME_HINTS) else "other senders")
        df["month"] = df["ts"].dt.to_period("M")
        m = df.pivot_table(index="month", columns="kind", values="syrup", aggfunc="sum")
        # THE PAGE'S MONTHS JOIN THE TABLE (the join read 0 every month: the index held only months WITH an inflow, so
        # the page's buyback months never appeared, and a month the page does not cover printed 0 rather than blank).
        # The page stores its months dated the month's first or last day; both map to the same period. A month the
        # page does not cover is n/a; a month it lists as no buyback is its stored 0.
        page = pd.Series(dtype=float)
        try:
            con = sqlite3.connect("metrics.db")
            pg = pd.read_sql_query("SELECT date, value FROM metrics WHERE project='Maple' AND "
                                   "metric='actual_buyback_tokens'", con)
            con.close()
            pg["month"] = pd.to_datetime(pg["date"], format="mixed").dt.to_period("M")
            page = pg.groupby("month")["value"].sum()
            print(f"  page buyback rows in metrics.db: {len(pg)} ({', '.join(str(x) for x in page.index) or 'none'})")
        except Exception as e:  # noqa: BLE001
            print(f"  metrics.db unreadable — {e}")
        lo = df["month"].min()
        idx = m.index.union(page.index[page.index >= lo]).sort_values()
        m = m.reindex(idx)
        for c in ("swap venues", "other senders", "minted (0x0)"):
            m[c] = m[c].fillna(0.0) if c in m.columns else 0.0
        m = m[["swap venues", "other senders", "minted (0x0)"]]
        m["page buybacks"] = page.reindex(idx)
        print(m.to_string(float_format=lambda x: f"{x:,.0f}", na_rep="n/a"))
        top = df.groupby("from")["syrup"].sum().sort_values(ascending=False).head(8)
        for f, v in top.items():
            print(f"    from {f}: {v:,.0f} SYRUP — {names.get(f)}")
    print("  PASTE BACK the table: swap-venue inflows that track the page month by month make the on-chain sum the "
          "reference; none that track it make the row a documented limitation. (SYRUP going OUT of the SSF trail to "
          "0x83971edb… is the open SSF-selling question, not a buy.)")


# Maple's own address registry (maple-labs/address-registry @3df2052, MapleAddressRegistryETH.md, read 2026-10-09):
# L4 daoMultisig, L5 governor (= governorTimelock, L275), L6 securityAdmin and L10 recapitalizationClaimer (the same
# Safe), L294 the SyrupToken RecapitalizationModule.
MAPLE_REGISTRY = {
    "0x5dfe0460f66fa06bfcbb3211e723556be6b3f69d": "RecapitalizationModule (registry L294)",
    "0x6b1a78c1943b03086f7ee53360f9b0672bd60818": "securityAdmin + recapitalizationClaimer Safe (registry L6, L10)",
    "0x2efff88747eb5a3ff00d4d8d0f0800e306c0426b": "governor / governorTimelock (registry L5, L275)",
    "0xd6d4bcde6c816f17889f1dd3000af0261b03a196": "daoMultisig (registry L4)",
    "0xa9466eabd096449d650d5aeb0dd3da6f52fd0b19": "treasury (registry L259)",
}
MAPLE_RECAP_MODULE = "0x5dfe0460f66fa06bFCbB3211e723556be6B3f69D"
SAFE_EXEC_TRANSACTION = "0x6a761202"      # execTransaction(address,uint256,bytes,uint8,uint256,uint256,uint256,address,address,bytes)


def _safe_inner_call(tx_input: str):
    """(to, selector) of the call a Safe executes, from execTransaction's calldata; None if it is not one."""
    if not tx_input or not tx_input.startswith(SAFE_EXEC_TRANSACTION):
        return None
    from eth_abi import decode                            # noqa: PLC0415
    to, _v, data, *_ = decode(["address", "uint256", "bytes", "uint8", "uint256", "uint256", "uint256", "address",
                               "address", "bytes"], bytes.fromhex(tx_input[10:]))
    return to.lower(), "0x" + data[:4].hex()


def maple_syrup_mints(days: int = 365):
    """MAPLE — WHERE DOES NEW SYRUP COME FROM, AND THROUGH WHAT? Every SYRUP Transfer FROM 0x0 (mint) and TO 0x0 over
    `days`: tx, date, recipient, amount, the transaction's sender and target and — when the target is a Safe
    (execTransaction) — the call the Safe made, decoded (Jake's run 2026-10-09 ~10:15: both mints were sent by
    0x6b1a78c1 through execTransaction and currentIssuanceRate() was read on the Safe, not on a module). The Safe's
    owners and threshold; the RecapitalizationModule's currentIssuanceRate() read ON THE MODULE (registry L294);
    totalSupply now and `days` back (archive) against the mints alone and against mints − transfers to 0x0, to the
    wei — a transfer to 0x0 that leaves totalSupply unchanged is NOT a burn. Reads only."""
    import time as _t                                      # noqa: PLC0415
    import config                                          # noqa: PLC0415
    head(f"MAPLE — SYRUP minted (from 0x0) and sent to 0x0, last {days} days, against totalSupply")
    syrup = config.PROJECT_BY_NAME["Maple"]["contracts"]["token"]["address"]
    zero = "0x" + "0" * 40
    now = int(_t.time())
    b0, b1 = _block_at(now - days * 86400), _block_at(now - 3600)
    if not b0 or not b1:
        print("  no block for the window ends (explorer block_at refused)")
        return
    lab = lambda a: MAPLE_REGISTRY.get(str(a).lower(), "")              # noqa: E731
    sums, senders = {}, {}
    for label, topics in (("MINT", [TRANSFER_TOPIC, _pad(zero), None]), ("TO 0x0", [TRANSFER_TOPIC, None, _pad(zero)])):
        got, why = explorer_logs(1, syrup, topics, b0 + 1, b1)
        if got is None:
            print(f"  {label}: {why}")
            return
        tot = 0
        for e in sorted(got, key=lambda e: int(e["blockNumber"])):
            amt = int(e["data"], 16)
            if not amt:
                continue
            tot += amt
            to = "0x" + e["topics"][2][-40:]
            path = ""
            if label == "MINT":
                for url in _rpcs_for("ethereum"):
                    try:
                        tx = rpc(url, "eth_getTransactionByHash", [e["transactionHash"]]).get("result") or {}
                    except Exception:  # noqa: BLE001
                        continue
                    frm, tgt, inp = str(tx.get("from")).lower(), str(tx.get("to")).lower(), tx.get("input") or ""
                    path = f"\n      tx from {frm} to {tgt} {lab(tgt)} ({inp[:10]})"
                    inner = _safe_inner_call(inp)
                    if inner:
                        senders[tgt] = senders.get(tgt, 0) + amt
                        path += (f"\n      the Safe executed: {inner[0]} {lab(inner[0]) or '(not in the registry)'} "
                                 f"selector {inner[1]} {'= claim() on the RecapitalizationModule' if inner[0] == MAPLE_RECAP_MODULE.lower() else ''}")
                    break
            print(f"  {label} {_t.strftime('%Y-%m-%d', _t.gmtime(int(e['timeStamp'])))} {e['transactionHash']} to {to} "
                  f"{lab(to)} {amt / 1e18:,.4f} SYRUP{path}")
        sums[label] = tot
        print(f"  {label} total: {tot / 1e18:,.4f} SYRUP")
    ts = {}
    for label, blk in (("start", b0), ("end", b1)):
        r, err = eth_call(syrup, _selx("totalSupply()"), hex(blk))
        if r is None:
            print(f"  totalSupply at {label} block {blk:,} unreadable — {err} (needs an archive endpoint)")
            return
        ts[label] = int(r, 16)
    d = ts["end"] - ts["start"]
    m, z = sums["MINT"], sums["TO 0x0"]
    print(f"  totalSupply {ts['start'] / 1e18:,.4f} -> {ts['end'] / 1e18:,.4f}: change {d / 1e18:,.4f}")
    print(f"    vs mints alone {m / 1e18:,.4f}: " + ("MATCH to the wei" if d == m else f"differ by {d - m} wei"))
    print(f"    vs mints − transfers to 0x0 {(m - z) / 1e18:,.4f}: "
          + ("MATCH to the wei" if d == m - z else f"differ by {d - (m - z)} wei"))
    if z and d == m:
        print(f"    -> the {z / 1e18:,.4f} SYRUP sent to 0x0 did NOT reduce totalSupply: transfers to 0x0, NOT burns")
    for safe in sorted(senders):
        owners, _ = eth_call(safe, _selx("getOwners()"))
        thr, _ = eth_call(safe, _selx("getThreshold()"))
        n = int(owners[66:130], 16) if owners and len(owners) >= 130 else 0
        own = ["0x" + owners[130 + 64 * k + 24:130 + 64 * (k + 1)] for k in range(n)] if n else []
        print(f"  Safe {safe} {lab(safe)}: threshold {int(thr, 16) if thr else '?'} of {n or '?'} owners"
              + ("".join(f"\n      owner {o}" for o in own)))
    rate, err = eth_call(MAPLE_RECAP_MODULE, _selx("currentIssuanceRate()"))
    print(f"  RecapitalizationModule {MAPLE_RECAP_MODULE} (registry L294): "
          + (f"currentIssuanceRate {int(rate, 16) / 1e18:,.6f} SYRUP/s = {int(rate, 16) / 1e18 * 31_536_000:,.0f} a year"
             if rate else f"currentIssuanceRate() unreadable — {err}"))
    print("  PASTE BACK the whole output. 'the Safe executed: 0x5dfe0460… = claim() on the RecapitalizationModule' on "
          "both mints VERIFIES the MIP-009/010 attribution (the Safe is the registry's recapitalizationClaimer); any "
          "other inner target leaves it unverified. A rate of 0 means the schedule has ended (the docs' example ends "
          "it 2026-10-01 04:00 UTC).")


def etherfi_withdrawal_fees(days: int = 365):
    """Ether.fi in_revenue / in_buyback (sign-off round): eETH (and WETH / ETH-equivalent) INTO the Foundation buyback
    wallet 0x2f5301a3 by month — DefiLlama's ether-fi-stake adapter says the eETH withdrawal fees are transferred
    there — beside the ETHFI it received by month (CoW settlements = buys). A fee stream that keeps arriving while
    no ETHFI is bought is the programme declared but not executing. Reads only."""
    import time as _t                                      # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    head(f"ETHER.FI — withdrawal fees into 0x2f5301a3 vs ETHFI bought, by month ({days} days)")
    ethfi = config.PROJECT_BY_NAME["Ether.fi"]["contracts"]["token"]["address"]
    weth = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
    start = _block_at(int(_t.time()) - days * 86400) or 0
    out = {}
    for label, tok in (("eETH in", ETHERFI_EETH), ("WETH in", weth), ("ETHFI in", ethfi)):
        ins, why = explorer_logs(1, tok, [TRANSFER_TOPIC, None, _pad(ETHERFI_FOUNDATION_BUYBACK)], start)
        if ins is None:
            print(f"  {label}: {why}")
            continue
        s = pd.Series([int(e["data"], 16) / 1e18 for e in ins],
                      index=[pd.Timestamp(int(e["timeStamp"]), unit="s").to_period("M") for e in ins])
        out[label] = s[s > 0].groupby(level=0).sum()
        senders = {}
        for e in ins:
            if not int(e["data"], 16):
                continue                                    # zero-value (address-poisoning) transfers are not senders
            senders["0x" + e["topics"][1][-40:]] = senders.get("0x" + e["topics"][1][-40:], 0) + int(e["data"], 16) / 1e18
        for f, v in sorted(senders.items(), key=lambda kv: -kv[1])[:4]:
            print(f"    {label} from {f}: {v:,.2f} ({_source(f).get('name') or _code(f, 'ethereum')})")
    if out:
        print(pd.DataFrame(out).fillna(0.0).to_string(float_format=lambda x: f"{x:,.2f}"))
    print("  PASTE BACK the table: eETH arriving every month with ETHFI in = 0 since 2026-04 records the programme as "
          "declared but not executing (a VERIFIED FINDING); the eETH series is the withdrawal-fee revenue reference.")


# Multicall3, deployed at the same address on 250+ chains (mds1/multicall @b667d67e README.md L25; deployments.json
# L488-490 lists Base, chainId 8453). aggregate3((address target, bool allowFailure, bytes callData)[]) returns
# (bool success, bytes returnData)[] — README L87. Its code is checked on the chain before it is used.
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"


class _Mc3Refused(Exception):
    """An HTTP refusal of one Multicall3 eth_call: its status, the provider's own words, and whether it is about the
    request's SIZE (413, or a 400 / 5xx whose text says so) — the one refusal a smaller batch can answer."""

    def __init__(self, status, text: str):
        self.status, self.text = status, " ".join(str(text or "").split())[:160]
        low = self.text.lower()
        self.too_large = status == 413 or (status in (400, 500, 502, 503) and any(
            w in low for w in ("too large", "payload", "request entity", "size limit", "exceeds", "out of gas",
                               "gas limit", "response size")))
        super().__init__(f"HTTP {status}" + (f": {self.text}" if self.text else ""))


MC3_RATE_TRIES = 4           # R12.4: an HTTP 429 is waited out on the SAME endpoint this many times before moving on


def _mc3_post(url: str, data: str, block: str) -> dict:
    """One Multicall3 eth_call. R12.4 (Jake's 11-19 run: 'Multicall3 aggregate3 via base-mainnet.g.alchemy.com failed —
    HTTPError', repeated): the seed's bisection sends eth_calls back to back and a keyed free plan answers HTTP 429
    when its per-second allowance is spent — the read then fell to the public endpoints for every such call. A 429 is
    now waited out here (the endpoint's Retry-After where it gives one, else 1, 2, 4 s); any other HTTP refusal is
    raised WITH its status and the provider's message (keys redacted), so the log says the cause."""
    for k in range(MC3_RATE_TRIES):
        try:
            return rpc(url, "eth_call", [{"to": MULTICALL3, "data": data}, block])
        except requests.HTTPError as e:
            resp = getattr(e, "response", None)
            status = getattr(resp, "status_code", None)
            if status == 429 and k < MC3_RATE_TRIES - 1:
                try:
                    wait = float((getattr(resp, "headers", None) or {}).get("Retry-After", ""))
                except (TypeError, ValueError):
                    wait = float(2 ** k)
                _nap(min(max(wait, 0.5), 8.0), f"Multicall3 via {_rpc_host(url)} (HTTP 429)")
                continue
            try:
                from fetch.chain import redact_urls      # noqa: PLC0415
                text = str(redact_urls(getattr(resp, "text", "") or ""))
            except Exception:  # noqa: BLE001
                text = ""
            raise _Mc3Refused(status, text) from None
    raise _Mc3Refused(429, "still rate-limited")          # not reached: the last 429 raises above


def _batch_eth_calls(chain: str, calls: list, chunk: int = 200, block: str = "latest") -> list:
    """[(to, data)] -> [hex result or None], through Multicall3.aggregate3 — ONE eth_call per `chunk` calls, with each
    call allowed to fail on its own. Not JSON-RPC batches: Alchemy refused those on Jake's run 2026-10-08, and the
    read came back $10,817/epoch against DefiLlama's ~$1.9M/week. Errors name the endpoint's host only (a keyed URL
    is never printed). `block` pins every call to a past block (hex) — an archive read."""
    from eth_abi import decode, encode                    # noqa: PLC0415
    out = [None] * len(calls)
    code_seen = False
    arch = chain in ARCHIVE_REFUSED_HOSTS and block not in ("latest", "pending", "safe", "finalized")
    for url in (_rpcs_archive(chain) if arch else _rpcs_for(chain)):
        host = urlparse(url).hostname or "?"
        try:
            if not code_seen:
                code = rpc(url, "eth_getCode", [MULTICALL3, "latest"]).get("result") or "0x"
                if code in ("0x", "0x0"):
                    print(f"    Multicall3 has no code on {chain} (via {host}) — nothing read")
                    return out
                code_seen = True
            def one(i, part):
                data = "0x82ad56cb" + encode(["(address,bool,bytes)[]"],
                                             [[(to, True, bytes.fromhex(d[2:])) for to, d in part]]).hex()
                try:
                    j = _mc3_post(url, data, block)
                except _Mc3Refused as e:
                    # R12.4: A BATCH THE ENDPOINT REFUSES FOR ITS SIZE is read in two halves (down to one call) —
                    # the same calls at the same block, so nothing about the read changes
                    if e.too_large and len(part) > 1:
                        h = len(part) // 2
                        one(i, part[:h])
                        one(i + h, part[h:])
                        return
                    raise
                if "result" not in j:
                    raise ValueError(f"aggregate3 error: {j.get('error')}")
                (res,) = decode(["(bool,bytes)[]"], bytes.fromhex(j["result"][2:]))
                if len(res) != len(part):
                    raise ValueError(f"aggregate3 returned {len(res)} results for {len(part)} calls")
                for k, (ok, ret) in enumerate(res):
                    out[i + k] = ("0x" + ret.hex()) if ok and ret else None
            for i in range(0, len(calls), chunk):
                one(i, calls[i:i + chunk])
            failed = sum(1 for v in out if v is None)
            if failed:
                print(f"    Multicall3 via {host}: {failed} of {len(calls)} call(s) returned nothing (reverted or empty)")
            return out
        except Exception as e:  # noqa: BLE001
            # R12.4: THE CAUSE IS SAID (Jake's 11-19 run printed "failed — HTTPError" over and over, with no status)
            why = str(e) if isinstance(e, _Mc3Refused) else f"{type(e).__name__}: {str(e)[:120]}"
            print(f"    Multicall3 aggregate3 via {host} failed — {why}; trying the next endpoint")
            out = [None] * len(calls)                     # never a mix of two endpoints' answers
    return out


def rpc_block_at(chain: str, ts: int, say=print) -> int | None:
    """The FIRST block with timestamp >= ts, from block headers through the chain's RPC endpoints (no explorer: Base's
    is paid on Etherscan V2). Interpolation from the head, then bisection on eth_getBlockByNumber timestamps. None when
    no endpoint answers. A UTC day start already resolved by the archive backfill (fetch/archive.DayBlocks'
    archive-blocks-<chain>.json: the first block at or after that day's start) is taken from that cache."""
    if int(ts) % 86400 == 0:
        try:
            from fetch.archive import cache_root          # noqa: PLC0415
            known = json.loads((cache_root() / f"archive-blocks-{chain}.json").read_text())
            day = time.strftime("%Y-%m-%d", time.gmtime(int(ts)))
            if day in known:
                return int(known[day])
        except Exception:  # noqa: BLE001 — no cache: read the headers
            pass
    for url in _rpcs_archive(chain):
        try:
            cache: dict = {}

            def t(n):
                if n not in cache:
                    cache[n] = int(rpc(url, "eth_getBlockByNumber", [hex(n), False])["result"]["timestamp"], 16)
                return cache[n]

            head = int(rpc(url, "eth_blockNumber")["result"], 16)
            if t(head) < ts:
                return None
            bt = max((t(head) - t(max(head - 10_000, 1))) / min(10_000, head - 1), 1e-3)
            lo = max(head - int((t(head) - ts) / bt * 1.02) - 100, 1)
            step = max(int(86_400 / bt), 100)
            while lo > 1 and t(lo) >= ts:
                lo, step = max(lo - step, 1), step * 2
            hi = head
            while hi - lo > 1:
                mid = (lo + hi) // 2
                lo, hi = (mid, hi) if t(mid) < ts else (lo, mid)
            return hi
        except Exception as e:  # noqa: BLE001
            say(f"    block-at-time via {urlparse(url).hostname or '?'} failed — {type(e).__name__}")
    return None


def _llama_prices(keys: list, at: str, say=print) -> dict:
    """{address (lower): DefiLlama coins entry — price, decimals, symbol, confidence} for `keys` ("base:0x..."), 80 a
    call; `at` = "current/" or "historical/<unix>/"."""
    out = {}
    for i in range(0, len(keys), 80):
        try:
            r = requests.get(f"https://coins.llama.fi/prices/{at}" + ",".join(keys[i:i + 80]), headers=_ua(),
                             timeout=TIMEOUT)
            out.update({kk.split(":", 1)[1].lower(): v for kk, v in (r.json().get("coins") or {}).items()})
        except Exception as e:  # noqa: BLE001
            say(f"  DefiLlama coins unreachable — {type(e).__name__}")
    return out


def _token_depth(want: dict, paid_on: dict, pool_toks: dict, prices: dict, block: str, say=print,
                 per_round: int = 50) -> dict:
    """WHAT A SALE OF EACH REWARD TOKEN COULD TAKE OUT OF AERODROME AT PAYMENT (the illiquid-token rule, Jake
    2026-10-09 17:05; Jake to confirm the definition). For token t worth `want[t]` dollars at its quoted price: the
    pools that hold t among the voted pools (Voter.weights > 0), the ones t was paid on first; for each, the OTHER
    token's balanceOf(pool) at `block` x that token's price — the most a seller of t could receive from that pool,
    which is stricter than an aggregator's "liquidity" (both sides at the quoted price). Pools are read `per_round`
    per token per round, stopping once the depth covers the amount. Pools outside the voted set (other venues, unvoted
    Aerodrome pools) are not read, so the depth is a FLOOR.
    Returns {t: {"depth": usd, "pools_read": n, "pools_held": n, "unread": n, "unpriced_counter": [token, ...]}}."""
    held = {}
    for pl, (a, b) in pool_toks.items():
        held.setdefault(a, []).append(pl)
        held.setdefault(b, []).append(pl)
    queue = {t: ([p for p in sorted(paid_on.get(t, ())) if p in held.get(t, ())]
                 + [p for p in held.get(t, []) if p not in paid_on.get(t, ())]) for t in want}
    res = {t: {"depth": 0.0, "pools_read": 0, "pools_held": len(queue[t]), "unread": 0, "unpriced_counter": []}
           for t in want}
    sel_b = _selx("balanceOf(address)")
    while True:
        todo = [(t, pl) for t, q in queue.items() if q and res[t]["depth"] < want[t] for pl in q[:per_round]]
        if not todo:
            return res
        for t in {t for t, _ in todo}:
            queue[t] = queue[t][per_round:]
        calls, meta = [], []
        for t, pl in todo:
            a, b = pool_toks[pl]
            other = b if a == t else a
            calls.append((other, sel_b + _word(int(pl, 16))))
            meta.append((t, other))
        for (t, other), x in zip(meta, _batch_eth_calls("base", calls, block=block)):
            r = res[t]
            r["pools_read"] += 1
            if x is None:
                r["unread"] += 1
                continue
            pr = prices.get(other)
            if not pr or not pr.get("price"):
                r["unpriced_counter"].append(other)
                continue
            r["depth"] += int(x, 16) / 10 ** int(pr.get("decimals") or 18) * float(pr["price"])


def aerodrome_voter_epochs(epochs: list[int], say=print, price_at_end: bool = True, archive: bool = False,
                           start_weight: bool | None = None, liquidity: bool = True) -> dict:
    """WHAT veAERO VOTERS WERE PAID IN EACH EPOCH, FEES AND BRIBES APART (Jake's run 2026-10-09 ~14:10, 1a/1b/1c). The
    pool/reward structure is read once, then each epoch's FeesVotingReward and BribeVotingReward
    tokenRewardsPerEpoch[token][epoch] (contracts @1ba30815 Reward.sol L34/L245 — per-epoch state, readable now for any
    past epoch). Each epoch priced with DefiLlama's coins API at the epoch's END (`price_at_end`) or now.

    THE POOL SET: pools with votes now, and with `archive` also every pool with votes at the LAST block of each epoch
    (Voter.weights at a past block) — a pool voted then and unvoted since is otherwise missed. `start_weight` (default:
    `archive`): each epoch's Voter.totalWeight AT ITS START BLOCK (the votes cast going into the epoch: the per-epoch
    stake, 1c) — two block lookups and one eth_call an epoch.

    THE ILLIQUID-TOKEN RULE (`liquidity`; Jake 2026-10-09 17:05, the 2026-09-03 LAPTOP bribe): every priced reward
    token other than AERO counts at its quoted price only up to what a sale could take out of the voted Aerodrome pools
    holding it at the epoch's end block (_token_depth); the excess is returned apart (usd_illiquid_fees /
    usd_illiquid_bribes), never dropped silently. A token held by no voted pool, or whose pools could not be read, is
    NOT capped — it is listed (liquidity_unread). usd / usd_fees / usd_bribes stay at the quoted price (the
    like-for-like check against DefiLlama needs the same basis on both sides).
    Returns {epoch: {usd, usd_fees, usd_bribes, usd_illiquid_fees, usd_illiquid_bribes, liquidity_unread, tokens,
    unpriced, unpriced_fees, unpriced_bribes, priced, aero_price, total_weight (now), total_weight_start, start_block,
    end_block, pools, pool_set, priced_at}} or {"error": why}. `tokens`: one dict per reward token paid in the epoch —
    token, symbol, kinds, raw, decimals, price, confidence, usd, paid_on {pool: raw}, rewards {contract: (kind, pool,
    raw)}, depth, excess."""
    import time as _t                                      # noqa: PLC0415
    import config                                          # noqa: PLC0415
    start_weight = archive if start_weight is None else start_weight
    c = config.PROJECT_BY_NAME["Aerodrome"]["contracts"]
    ve = c["ve"]["address"] if isinstance(c["ve"], dict) else c["ve"]
    aero = (c["token"]["address"] if isinstance(c["token"], dict) else c["token"]).lower()
    w, _ = eth_call(ve, _selx("voter()"), chain="base")
    voter = ("0x" + w[-40:]) if w and len(w) >= 42 else None
    if not voter:
        return {"error": "veAERO.voter() unreadable"}
    n = int(eth_call(voter, _selx("length()"), chain="base")[0] or "0x0", 16)
    tw = int(eth_call(voter, _selx("totalWeight()"), chain="base")[0] or "0x0", 16) / 1e18
    week = 7 * 86400
    sel_pools, sel_g, sel_f, sel_b, sel_w = (_selx("pools(uint256)"), _selx("gauges(address)"),
                                             _selx("gaugeToFees(address)"), _selx("gaugeToBribe(address)"),
                                             _selx("weights(address)"))
    pools = ["0x" + (x or "0x" + "0" * 64)[-40:] for x in _batch_eth_calls("base", [(voter, sel_pools + _word(i))
                                                                                    for i in range(n)])]
    wcalls = [(voter, sel_w + _word(int(p, 16))) for p in pools]
    keep = {p for p, x in zip(pools, _batch_eth_calls("base", wcalls)) if int(x or "0x0", 16) > 0}
    n_now = len(keep)
    starts, ends, set_note = {}, {}, f"pools with votes now ({n_now})"
    if archive or start_weight:
        added, refused = 0, []
        import progress                                   # noqa: PLC0415
        for k_, ep in enumerate(epochs, 1):
            progress.tick("voter epochs: pool sets at each epoch", k_, len(epochs))
            b_end = rpc_block_at("base", ep + week, say=say)
            b_start = rpc_block_at("base", ep, say=say)
            if b_end is None or b_start is None:
                refused.append(_t.strftime("%Y-%m-%d", _t.gmtime(ep)))
                continue
            ends[ep] = b_end - 1
            if archive:
                got = _batch_eth_calls("base", wcalls, block=hex(b_end - 1))
                if all(x is None for x in got):
                    refused.append(_t.strftime("%Y-%m-%d", _t.gmtime(ep)))
                    continue
                new = {p for p, x in zip(pools, got) if int(x or "0x0", 16) > 0} - keep
                added += len(new)
                keep |= new
            r, _e = eth_call(voter, _selx("totalWeight()"), hex(b_start), chain="base")
            starts[ep] = (int(r, 16) / 1e18, b_start) if r else None
        if archive:
            set_note = (f"pools with votes now ({n_now}) or at the end of any epoch read (+{added}, Voter.weights at "
                        f"each epoch's last block)")
        if refused:
            set_note += f"; archive refused for {', '.join(refused)}"
    keep = sorted(keep)
    say(f"  Voter {voter}: {n} pools; {set_note}")
    gauges = ["0x" + (x or "0x" + "0" * 64)[-40:] for x in _batch_eth_calls("base", [(voter, sel_g + _word(int(p, 16)))
                                                                                     for p in keep])]
    kinds = []
    for sel, kind in ((sel_f, "fees"), (sel_b, "bribes")):
        got = _batch_eth_calls("base", [(voter, sel + _word(int(g, 16))) for g in gauges])
        kinds += [("0x" + (x or "0x" + "0" * 64)[-40:], kind, pl) for x, pl in zip(got, keep)]
    kinds = [(r, kd, pl) for r, kd, pl in kinds if int(r, 16)]
    lens = [int(x or "0x0", 16) for x in _batch_eth_calls("base", [(r, _selx("rewardsListLength()"))
                                                                    for r, _kd, _pl in kinds])]
    pairs = [(r, kd, pl, j) for (r, kd, pl), L in zip(kinds, lens) for j in range(min(L, 20))]
    toks = ["0x" + (x or "0x" + "0" * 64)[-40:] for x in _batch_eth_calls("base", [(r, _selx("rewards(uint256)") + _word(j))
                                                                                   for r, _kd, _pl, j in pairs])]
    pool_toks = {}
    if liquidity:
        t0s = _batch_eth_calls("base", [(pl, _selx("token0()")) for pl in keep])
        t1s = _batch_eth_calls("base", [(pl, _selx("token1()")) for pl in keep])
        pool_toks = {pl: ("0x" + a[-40:].lower(), "0x" + b[-40:].lower()) for pl, a, b in zip(keep, t0s, t1s)
                     if a and b and len(a) >= 42 and len(b) >= 42}
    sel_t = _selx("tokenRewardsPerEpoch(address,uint256)")
    out = {}
    import progress                                       # noqa: PLC0415
    for k_, ep in enumerate(epochs, 1):
        progress.tick("voter epochs: rewards read and priced", k_, len(epochs))
        amts = [int(x or "0x0", 16) for x in _batch_eth_calls("base", [(r, sel_t + _word(int(t, 16)) + _word(ep))
                                                                       for (r, _kd, _pl, _j), t in zip(pairs, toks)])]
        by_tok = {"fees": {}, "bribes": {}}
        info = {}
        for (r, kd, pl, _j), t, a in zip(pairs, toks, amts):
            if a:
                t = t.lower()
                by_tok[kd][t] = by_tok[kd].get(t, 0) + a
                d = info.setdefault(t, {"token": t, "kinds": set(), "raw": 0, "paid_on": {}, "rewards": {}})
                d["kinds"].add(kd)
                d["raw"] += a
                d["paid_on"][pl] = d["paid_on"].get(pl, 0) + a
                d["rewards"][r] = (kd, pl, d["rewards"].get(r, (kd, pl, 0))[2] + a)
        allt = set(by_tok["fees"]) | set(by_tok["bribes"])
        at = (f"historical/{min(ep + week, int(_t.time()) - 60)}/" if price_at_end else "current/")
        prices = _llama_prices([f"base:{t}" for t in sorted(allt | {aero})], at, say)
        usd, unp = {"fees": 0.0, "bribes": 0.0}, {"fees": [], "bribes": []}
        val = {}
        for kd in ("fees", "bribes"):
            for t, a in by_tok[kd].items():
                pr = prices.get(t)
                if not pr or not pr.get("price"):
                    unp[kd].append(t)
                    continue
                v = a / 10 ** int(pr.get("decimals") or 18) * float(pr["price"])
                usd[kd] += v
                val.setdefault(t, {"fees": 0.0, "bribes": 0.0})[kd] += v
        ap = float((prices.get(aero) or {}).get("price") or 0)
        day = _t.strftime("%Y-%m-%d", _t.gmtime(ep))
        if not allt:
            out[ep] = {"error": f"no reward token paid in epoch {day} across {len(kinds)} reward contracts — not stored"}
            continue
        if not ap:
            out[ep] = {"error": f"DefiLlama returned no AERO price for epoch {day} — not stored without one"}
            continue
        # THE ILLIQUID-TOKEN RULE: every priced reward token but AERO, against its depth at the epoch's end block
        ill, unread, depth = {"fees": 0.0, "bribes": 0.0}, [], {}
        want = {t: v["fees"] + v["bribes"] for t, v in val.items() if t != aero}
        if liquidity and want:
            blk = hex(ends[ep]) if ep in ends else None
            if blk is None and ep + week <= int(_t.time()):
                b = rpc_block_at("base", ep + week, say=say)
                blk = hex(b - 1) if b else None
            counters = {x for pr_ in pool_toks.values() if set(pr_) & set(want) for x in pr_} - set(prices)
            if counters:
                prices.update(_llama_prices([f"base:{t}" for t in sorted(counters)], at, say))
            depth = _token_depth(want, {t: set(info[t]["paid_on"]) for t in want}, pool_toks, prices,
                                 blk or "latest", say)
            for t, v in want.items():
                dp = depth[t]
                if not dp["pools_held"] or dp["unread"] == dp["pools_read"]:
                    unread.append(t)
                    continue
                ex = max(0.0, v - dp["depth"])
                if ex > 0:
                    for kd in ("fees", "bribes"):
                        ill[kd] += ex * val[t][kd] / v
        tokens = []
        for t, d in info.items():
            pr = prices.get(t) or {}
            v = sum((val.get(t) or {}).values()) if t in val else None
            dp = depth.get(t)
            tokens.append({**d, "kinds": sorted(d["kinds"]), "symbol": pr.get("symbol"),
                           "decimals": pr.get("decimals"), "price": pr.get("price"),
                           "confidence": pr.get("confidence"), "usd": v,
                           "depth": dp["depth"] if dp else None, "depth_detail": dp,
                           "excess": (max(0.0, v - dp["depth"]) if dp and v is not None and t not in unread
                                      else None)})
        tokens.sort(key=lambda d: -(d["usd"] or 0))
        unpriced = sorted(set(unp["fees"]) | set(unp["bribes"]))
        st = starts.get(ep)
        out[ep] = {"epoch": ep, "voter": voter, "pools": len(keep), "pool_set": set_note, "total_weight": tw,
                   "total_weight_start": st[0] if st else None, "start_block": st[1] if st else None,
                   "end_block": ends.get(ep),
                   "usd": usd["fees"] + usd["bribes"], "usd_fees": usd["fees"], "usd_bribes": usd["bribes"],
                   "usd_illiquid_fees": ill["fees"] if liquidity else None,
                   "usd_illiquid_bribes": ill["bribes"] if liquidity else None,
                   "liquidity_unread": unread, "tokens": tokens, "price_at": at,
                   "unpriced": unpriced, "unpriced_fees": len(unp["fees"]), "unpriced_bribes": len(unp["bribes"]),
                   "unpriced_raw": {t: by_tok["fees"].get(t, 0) + by_tok["bribes"].get(t, 0) for t in unpriced},
                   "priced": len(allt) - len(unpriced), "aero_price": ap,
                   "priced_at": "epoch end" if price_at_end else "now"}
        say(f"  epoch {day}: fees ${usd['fees']:,.0f} + bribes ${usd['bribes']:,.0f} "
            f"({len(unpriced)} token(s) unpriced)" + (f"; totalWeight at its start {st[0]:,.0f}" if st else "")
            + (f"; illiquid-token rewards excluded ${ill['fees'] + ill['bribes']:,.0f}"
               + (f" ({len(unread)} token(s) with no readable voted pool, not capped)" if unread else "")
               if liquidity else ""))
    return out


def aerodrome_voter_epoch(epoch: int | None = None, min_weight_share: float = 0.0, say=print,
                          price_at_end: bool = False) -> dict:
    """WHAT veAERO VOTERS WERE PAID IN ONE EPOCH, FROM STATE — aerodrome_voter_epochs for one epoch (default the last
    COMPLETE one, Thursday 00:00 UTC), pool set = the pools with votes now. `min_weight_share` is kept for the probe's
    signature; the pool set is every pool with votes. Returns the epoch's dict (usd, usd_fees, usd_bribes, unpriced,
    unpriced_raw, priced, aero_price, total_weight, pools, priced_at) or {"error": why}."""
    import time as _t                                      # noqa: PLC0415
    week = 7 * 86400
    if epoch is None:
        epoch = int(_t.time()) // week * week - week             # the last COMPLETE epoch's start
    r = aerodrome_voter_epochs([int(epoch)], say=say, price_at_end=price_at_end, archive=False)
    return r if "error" in r else r[int(epoch)]


def aerodrome_voter_rewards(min_weight_share: float = 0.0):
    """Aerodrome a3_protocol_yield / in_revenue (sign-off round): what veAERO voters were PAID in the last complete
    epoch, read from state (aerodrome_voter_epoch) — voter APR = that x 52 / (Voter.totalWeight() x AERO price).
    No log route needed (Base logs are paid). Reads only; the daily run stores the same figure weekly."""
    head("AERODROME — fees + bribes paid to voters in the last complete epoch, from the reward contracts' state")
    r = aerodrome_voter_epoch(min_weight_share=min_weight_share)
    if r.get("error"):
        print(f"  {r['error']}")
        return
    usd, tw, ap = r["usd"], r["total_weight"], r["aero_price"]
    print(f"  paid to voters in the epoch: ${usd:,.0f} = fees ${r['usd_fees']:,.0f} + bribes ${r['usd_bribes']:,.0f} "
          f"({len(r['unpriced'])} token(s) unpriced, left out; {r['priced']} priced); AERO ${ap:,.4f}")
    if r["unpriced"]:
        # THEIR SHARE (Jake's run 2026-10-08 11:27): a dollar share needs a price, which is exactly what is missing, so
        # the share is reported by count, with each token's raw amount for a by-hand look-up.
        print(f"  UNPRICED (DefiLlama has no price; their value is not in the total): {len(r['unpriced'])} of "
              f"{len(r['unpriced']) + r['priced']} tokens paid ({len(r['unpriced']) / (len(r['unpriced']) + r['priced']):.0%}"
              " by count; a dollar share cannot be computed without their price):")
        for t, raw in sorted(r["unpriced_raw"].items(), key=lambda kv: -kv[1]):
            print(f"    {t}  raw amount {raw}")
    if tw and ap:
        print(f"  voter APR = ${usd:,.0f} x 52 / ({tw:,.0f} x ${ap:,.4f}) = {usd * 52 / (tw * ap):.2%}")
    print("  PASTE BACK the totals: the run stores this weekly (voter_rewards_onchain_usd) as the on-chain reference "
          "for a3_protocol_yield and in_revenue.")

def aerodrome_epochs_q0(days: int = 90):
    """AERODROME 1a/1b/1c (Jake's run 2026-10-09 ~14:10): every epoch from the one before Q0 to the last complete one —
    fees and bribes notified to the voting-reward contracts (tokenRewardsPerEpoch, priced at each epoch's end),
    Voter.totalWeight at each epoch's start block (archive), the pool set used — and, from metrics.db when present, the
    like-for-like DefiLlama figure (the week before's fees + the epoch's own bribes). Reads only; the daily run stores
    the same figures (fetch/aero_voter.py)."""
    import time as _t                                      # noqa: PLC0415
    head("AERODROME — every Q0 epoch on-chain (fees and bribes apart) and its stake at the epoch start")
    week = 7 * 86400
    now = int(_t.time())
    latest = now // week * week - week
    first = (now - days * 86400) // week * week - week
    eps = list(range(first, latest + 1, week))
    res = aerodrome_voter_epochs(eps, archive=True)
    if res.get("error"):
        print(f"  {res['error']}")
        return
    dl = {}
    try:
        import sqlite3                                     # noqa: PLC0415
        con = sqlite3.connect("metrics.db")
        dl = {d[:10]: v for d, v in con.execute("SELECT date, value FROM metrics WHERE project = 'Aerodrome' AND "
                                                "metric = 'revenue_usd'").fetchall()}
        con.close()
    except Exception:  # noqa: BLE001
        pass
    print(f"  {'epoch':<11}{'fees $':>14}{'bribes $':>14}{'total $':>14}{'unpriced':>9}{'totalWeight@start':>20}"
          f"{'DefiLlama l-f-l':>17}{'gap':>8}{'DL fee leg':>14}{'fee gap':>9}{'illiquid $':>12}")
    prev, fee_gaps, fee_dl, fee_oc = None, [], 0.0, 0.0
    for ep in eps:
        r = res.get(ep) or {}
        day = _t.strftime("%Y-%m-%d", _t.gmtime(ep))
        if r.get("error"):
            print(f"  {day:<11} {r['error']}")
            prev = None
            continue
        lfl, gap, leg, lgap = None, None, None, None
        if prev is not None:
            pdays = [_t.strftime("%Y-%m-%d", _t.gmtime(ep - week + i * 86400)) for i in range(7)]
            if all(d in dl for d in pdays):
                # THE FEE LEG (Jake's run 2026-10-09 15:59, 3): DefiLlama's week before less that week's on-chain
                # bribes, against the fees credited on-chain this epoch — the part not built from our own bribes
                leg = sum(dl[d] for d in pdays) - prev["usd_bribes"]
                lfl = leg + r["usd_bribes"]
                gap = lfl / r["usd"] - 1 if r["usd"] else None
                if r["usd_fees"]:
                    lgap = leg / r["usd_fees"] - 1
                    fee_gaps.append(lgap)
                    fee_dl += leg
                    fee_oc += r["usd_fees"]
        tws = r.get("total_weight_start")
        ill = (r.get("usd_illiquid_fees") or 0) + (r.get("usd_illiquid_bribes") or 0)
        print(f"  {day:<11}{r['usd_fees']:>14,.0f}{r['usd_bribes']:>14,.0f}{r['usd']:>14,.0f}{len(r['unpriced']):>9}"
              f"{(f'{tws:,.0f}' if tws else 'n/a'):>20}{(f'{lfl:,.0f}' if lfl else '—'):>17}"
              f"{(f'{gap:+.1%}' if gap is not None else ''):>8}{(f'{leg:,.0f}' if leg is not None else '—'):>14}"
              f"{(f'{lgap:+.1%}' if lgap is not None else ''):>9}{ill:>12,.0f}")
        prev = r
    if fee_gaps:
        print(f"  FEE LEG over {len(fee_gaps)} epoch(s): DefiLlama ${fee_dl:,.0f} vs on-chain fees ${fee_oc:,.0f} "
              f"({fee_dl / fee_oc - 1:+.1%}); per-epoch spread {min(fee_gaps):+.1%}..{max(fee_gaps):+.1%}, mean |gap| "
              f"{sum(abs(x) for x in fee_gaps) / len(fee_gaps):.1%}")
    print(f"  pool set: {next((r.get('pool_set') for r in res.values() if isinstance(r, dict) and r.get('pool_set')), '?')}")
    print("  DefiLlama like-for-like = its week BEFORE the epoch (fees are credited at the next epoch's distribute()) "
          "- that week's bribes + the epoch's own bribes. DL fee leg = that week less its bribes (on-chain split), "
          "against the epoch's on-chain fees. illiquid $ = what the illiquid-token rule excludes (fees + bribes). "
          "PASTE BACK the table.")


def base_logs_where_balance_moves(token: str, holder: str, topics: list, b0: int, b1: int, say=print,
                                  max_calls: int = 600, max_moves: int = 40, span: int = 10,
                                  emitter: str | None = None) -> tuple[list, str]:
    """(logs, how): every log matching `topics` on `holder` in the blocks where `token`.balanceOf(`holder`) CHANGES
    between b0 and b1, on Base, through the keyed RPC only (external audit 2026-10-09, item 9: Blockscout answers 402 on
    Base and Alchemy's free tier serves eth_getLogs 10 blocks at a time — a week is ~30,000 calls). The archive balance
    is bisected down to `span`-block windows wherever it differs between two ends (~19 eth_calls per move), and only
    those windows are asked for logs. A deposit and an equal withdrawal inside one interval cancel and are missed (said
    in `how`); RPC logs carry no timestamp, so each block's time is read and set as `timeStamp`.
    THE LOGS ARE ASKED OF `emitter` (default: the holder). A Transfer INTO a wallet is emitted by the TOKEN, not the
    wallet (Jake's run on 97b29ae, 2026-10-11: aerodrome_foundation_lock_split found 10 balance moves and read 0 logs —
    it asked the wallet for them); a NotifyReward is emitted by the reward contract, which is the holder."""
    sel = _selx("balanceOf(address)") + _word(int(holder, 16))
    calls = {"n": 0}
    seen: dict = {}

    import progress                                       # noqa: PLC0415

    def bal(b):
        if b not in seen:
            calls["n"] += 1
            progress.tick(f"balance bisection on {holder[:10]}…, archive reads (cap)", calls["n"], max_calls)
            r, err = eth_call(token, sel, hex(b), chain="base")
            if r is None:
                raise RuntimeError(f"archive balanceOf at block {b:,} unreadable — {err}")
            seen[b] = int(r, 16)
        return seen[b]
    moves, stack = [], [(b0 - 1, b1)]
    try:
        while stack:
            a, b = stack.pop()
            if bal(a) == bal(b):
                continue
            if b - a <= span:
                moves.append((a + 1, b))
                if len(moves) >= max_moves:
                    break
                continue
            if calls["n"] >= max_calls:
                return [], f"stopped after {calls['n']} archive reads with {len(moves)} move(s) located"
            m = (a + b) // 2
            stack += [(m, b), (a, m)]
    except RuntimeError as e:
        return [], str(e)
    out, times = [], {}
    for a, b in sorted(moves):
        got, why = eth_get_logs(emitter or holder, topics, a, b, chunk=span, chain="base")
        if got is None:
            return out, f"eth_getLogs refused for blocks {a:,}-{b:,}: {why}"
        for e in got:
            bn = int(e["blockNumber"], 16) if isinstance(e["blockNumber"], str) else int(e["blockNumber"])
            if bn not in times:
                for url in _rpcs_for("base"):
                    try:
                        times[bn] = int(rpc(url, "eth_getBlockByNumber", [hex(bn), False])["result"]["timestamp"], 16)
                        break
                    except Exception:  # noqa: BLE001
                        continue
            out.append({**e, "blockNumber": bn, "timeStamp": times.get(bn, 0)})
    return out, (f"{len(out)} log(s) in {len(moves)} balance move(s) between blocks {b0:,} and {b1:,} "
                 f"({calls['n']} archive balanceOf reads; RPC eth_getLogs over <= {span}-block windows; a deposit "
                 f"and an equal withdrawal inside one interval would cancel and be missed)")


def aerodrome_epoch_rewards(epochs: str | None = None, top: int = 12):
    """AERODROME 2 / 3 (Jake's run 2026-10-09 15:59 + 17:05): EVERY REWARD TOKEN IN AN EPOCH, with what our figure did
    with it. Default epochs 2026-09-03 (bribes $7,595,469 against a normal $55K-$260K; Dune @0xkhmerlab epoch 158 puts
    CL200-USDC/LAPTOP at $14.94M) and 2026-09-24 (its $838,660 of bribes is what 10-01's like-for-like subtracts);
    AERO_EPOCHS=YYYY-MM-DD,... overrides. Per token: address, symbol, kind, raw amount, decimals, the price used and its
    source (DefiLlama coins at the epoch's end) with DefiLlama's `confidence`, $ value, the pools it was paid on, and —
    for the `top` largest bribes — each NotifyReward (depositor, tx, time; IReward.sol L16 @1ba3081: NotifyReward(from
    indexed, reward indexed, epoch indexed, amount)) with DefiLlama's price AT THE DEPOSIT, then the depth a sale could
    reach at the epoch's end block (_token_depth) and what the illiquid-token rule excludes. For the largest bribe
    token, both sides of each pool it was paid on. Reads only."""
    import time as _t                                      # noqa: PLC0415
    import calendar                                        # noqa: PLC0415
    from eth_utils import keccak                           # noqa: PLC0415
    head("AERODROME — every reward token of an epoch: amount, price used, depositor, DEX depth, the illiquid rule")
    days = [d.strip() for d in (epochs or os.environ.get("AERO_EPOCHS") or "2026-09-03,2026-09-24").split(",") if d.strip()]
    eps = [calendar.timegm(_t.strptime(d, "%Y-%m-%d")) for d in days]
    # EPOCHS START ON UNIX WEEKS (Voter / Reward epochStart = ts - ts % 1 weeks): 1970-01-01 was a Thursday, so a
    # Thursday 00:00 UTC is a multiple of 604800 (Jake's run 2026-10-09 18:13: a 3-day shift refused 09-03 and 09-24)
    bad = [d for d, e in zip(days, eps) if e % (7 * 86400)]
    if bad:
        print(f"  not an epoch start (Thursday 00:00 UTC): {', '.join(bad)}")
        return
    res = aerodrome_voter_epochs(eps, archive=True)
    if res.get("error"):
        print(f"  {res['error']}")
        return
    notify = "0x" + keccak(text="NotifyReward(address,address,uint256,uint256)").hex().removeprefix("0x")
    week = 7 * 86400
    for ep, day in zip(eps, days):
        r = res.get(ep) or {}
        if r.get("error"):
            print(f"\n  EPOCH {day}: {r['error']}")
            continue
        print(f"\n  EPOCH {day}: fees ${r['usd_fees']:,.0f} + bribes ${r['usd_bribes']:,.0f} = ${r['usd']:,.0f} at the "
              f"quoted price (DefiLlama coins {r['price_at']}); end block {r.get('end_block')}; {r['pool_set']}")
        print(f"  ILLIQUID-TOKEN RULE: excluded fees ${r['usd_illiquid_fees'] or 0:,.0f} + bribes "
              f"${r['usd_illiquid_bribes'] or 0:,.0f}; not capped (no readable voted pool): "
              f"{', '.join(r['liquidity_unread']) or 'none'}")
        print(f"  {'token':<44}{'symbol':<12}{'kind':<12}{'raw':>28}{'dec':>4}{'price':>14}{'conf':>6}{'$':>14}"
              f"{'depth $':>14}{'excluded $':>13}")
        num = lambda x, f: "-" if x is None else format(x, f)                          # noqa: E731
        for d in r["tokens"]:
            print(f"  {d['token']:<44}{str(d['symbol'] or '?')[:11]:<12}{'+'.join(d['kinds']):<12}{d['raw']:>28}"
                  f"{str(d['decimals'] or '?'):>4}{(num(d['price'], ',.6f') if d['price'] else 'UNPRICED'):>14}"
                  f"{num(d['confidence'], '.2f'):>6}{num(d['usd'], ',.0f'):>14}{num(d['depth'], ',.0f'):>14}"
                  f"{num(d['excess'], ',.0f'):>13}")
        bribes = [d for d in r["tokens"] if "bribes" in d["kinds"]][:top]
        b0 = rpc_block_at("base", ep)
        b1 = r.get("end_block")
        for d in bribes:
            print(f"\n  BRIBE {d['token']} ({d['symbol'] or '?'}), ${d['usd'] or 0:,.0f} at the quoted price:")
            for rc, (kd, pl, raw) in d["rewards"].items():
                if kd != "bribes":
                    continue
                print(f"    pool {pl}, BribeVotingReward {rc}: raw {raw}")
                if not (b0 and b1):
                    print("    NotifyReward not read: no block range for the epoch")
                    continue
                # BASE LOGS THROUGH THE KEYED RPC (audit item 9: Blockscout answers 402 on Base): the blocks where the
                # reward contract's balance of this token moves, then eth_getLogs over those few blocks only
                logs, why = base_logs_where_balance_moves(d["token"], rc,
                                                          [notify, None, _pad(d["token"]), "0x" + _word(ep)], b0, b1)
                print(f"      ({why})")
                if logs is None:
                    print(f"    NotifyReward not read: {why}")
                    continue
                for e in logs:
                    ts = int(e.get("timeStamp") or 0)
                    amt = int(e["data"], 16)
                    pr = _llama_prices([f"base:{d['token']}"], f"historical/{ts}/").get(d["token"]) if ts else None
                    print(f"      from {'0x' + e['topics'][1][-40:]} tx {e['transactionHash']} "
                          f"{_t.strftime('%Y-%m-%d %H:%M', _t.gmtime(ts)) if ts else '?'} raw {amt}"
                          + (f"; DefiLlama price at the deposit {pr['price']:,.6f} (confidence "
                             f"{pr.get('confidence', '-')}) -> ${amt / 10 ** int(pr.get('decimals') or 18) * float(pr['price']):,.0f}"
                             if pr and pr.get("price") else "; DefiLlama has NO price at the deposit"))
            dd = d.get("depth_detail") or {}
            print(f"    depth at the epoch end: ${dd.get('depth', 0):,.0f} over {dd.get('pools_read', 0)} of "
                  f"{dd.get('pools_held', 0)} voted pool(s) holding it ({dd.get('unread', 0)} unread; counter tokens "
                  f"unpriced: {', '.join(dd.get('unpriced_counter') or []) or 'none'})")
        if bribes and b1:
            big = bribes[0]
            print(f"\n  THE LARGEST BRIBE TOKEN {big['token']}: both sides of each pool it was paid on, at block {b1:,}")
            sel_b = _selx("balanceOf(address)")
            for pl in big["paid_on"]:
                t0, _ = eth_call(pl, _selx("token0()"), chain="base")
                t1, _ = eth_call(pl, _selx("token1()"), chain="base")
                if not (t0 and t1):
                    print(f"    {pl}: token0/token1 unreadable")
                    continue
                side = []
                for t in ("0x" + t0[-40:].lower(), "0x" + t1[-40:].lower()):
                    bal, _ = eth_call(t, sel_b + _word(int(pl, 16)), hex(b1), chain="base")
                    pr = _llama_prices([f"base:{t}"], r["price_at"]).get(t) or {}
                    amt = int(bal, 16) / 10 ** int(pr.get("decimals") or 18) if bal else None
                    side.append(f"{pr.get('symbol') or t} {amt:,.2f}" + (f" (${amt * float(pr['price']):,.0f})"
                                                                         if amt is not None and pr.get("price") else "")
                                if amt is not None else f"{t} unreadable")
                print(f"    {pl}: " + " + ".join(side))
            print("    24h volume is not read here (it needs the pools' Swap logs, paid on Base); DexPaprika's page for "
                  "the pool gives today's figure.")
    print("\n  PASTE BACK the tables. The rule's depth = the OTHER token's balance in the voted Aerodrome pools holding "
          "the reward token, at the epoch's end block (a floor: other venues are not read).")


def chainlink_noncirc_transfers(days: int = 90):
    """CHAINLINK in_issuance (Jake's run 2026-10-08 11:27: ours -400,000 LINK over Q0). (a) Every LINK transfer into or
    out of the 27 non-circulating wallets over the last `days` days — tx, date, from, to, amount — hops between the
    wallets marked internal; (b) archive balanceOf of all 27 at the window's start and end blocks against the scanned
    net outflow, TO THE WEI; (c) says whether a negative release is tokens RETURNED into a Chainlink wallet. Reads only."""
    import time as _t                                      # noqa: PLC0415
    import config                                          # noqa: PLC0415
    head(f"CHAINLINK — transfers in/out of the 27 non-circulating wallets, last {days} days, and stock vs flow")
    link = "0x514910771AF9Ca656af840dff83E8264EcF986CA"
    wallets = [w.lower() for w in config._CL_NC]
    now = int(_t.time())
    b0, b1 = _block_at(now - days * 86400), _block_at(now - 3600)
    if not b0 or not b1:
        print("  no block for the window ends (explorer block_at refused)")
        return
    evs, seen = [], set()
    for w in wallets:
        for topics in ([TRANSFER_TOPIC, None, _pad(w)], [TRANSFER_TOPIC, _pad(w), None]):
            got, why = explorer_logs(1, link, topics, b0 + 1, b1)
            if got is None:
                print(f"  {w}: {why}")
                return
            for e in got:
                k = (e["transactionHash"], e.get("logIndex"), e["topics"][1], e["topics"][2], e["data"])
                if k not in seen and int(e["data"], 16):
                    seen.add(k)
                    evs.append(e)
    net_out_wei, rows = 0, []
    for e in sorted(evs, key=lambda e: int(e["blockNumber"])):
        frm, to = "0x" + e["topics"][1][-40:], "0x" + e["topics"][2][-40:]
        amt = int(e["data"], 16)
        kind = ("internal" if frm in wallets and to in wallets else "OUT" if frm in wallets else "IN")
        if kind == "OUT":
            net_out_wei += amt
        elif kind == "IN":
            net_out_wei -= amt
        rows.append((kind, e))
        print(f"  {kind:<8} {_t.strftime('%Y-%m-%d', _t.gmtime(int(e['timeStamp'])))} {e['transactionHash']} "
              f"from {frm} to {to} {amt / 1e18:,.4f} LINK")
    print(f"  scanned net OUTflow blocks {b0 + 1:,}..{b1:,}: {net_out_wei / 1e18:,.6f} LINK ({net_out_wei} wei); "
          f"{sum(1 for k, _ in rows if k == 'IN')} in, {sum(1 for k, _ in rows if k == 'OUT')} out, "
          f"{sum(1 for k, _ in rows if k == 'internal')} internal")
    sel = _selx("balanceOf(address)")
    tot = {}
    for label, blk in (("start", b0), ("end", b1)):
        acc = 0
        for w in wallets:
            r, err = eth_call(link, sel + _word(int(w, 16)), hex(blk))
            if r is None:
                print(f"  balanceOf({w}) at {label} block {blk:,} unreadable — {err} (needs an archive endpoint)")
                return
            acc += int(r, 16)
        tot[label] = acc
    stock = tot["start"] - tot["end"]
    print(f"  archive balances: start {tot['start'] / 1e18:,.6f}, end {tot['end'] / 1e18:,.6f} -> stock change "
          f"(released) {stock / 1e18:,.6f} LINK ({stock} wei)")
    print(f"  STOCK vs FLOW: {'MATCH to the wei' if stock == net_out_wei else f'DIFFER by {stock - net_out_wei} wei'}")
    if net_out_wei < 0:
        ins = [e for k, e in rows if k == "IN"]
        senders = {}
        for e in ins:
            f = "0x" + e["topics"][1][-40:]
            senders[f] = senders.get(f, 0) + int(e["data"], 16)
        print("  NEGATIVE RELEASE: tokens came back INTO the wallets. By sender: " + "; ".join(
            f"{f} {v / 1e18:,.2f} ({_source(f).get('name') or _code(f, 'ethereum')})" for f, v in
            sorted(senders.items(), key=lambda kv: -kv[1])))
    print("  PASTE BACK the whole output: a MATCH with a negative release returned by a Chainlink-controlled sender is "
          "the VERIFIED FINDING credibility records automatically (a1_fees_issuance n/a).")


_ETH_BLOCKS: dict = {}


def _eth_block_at(ts: int) -> int | None:
    """First Ethereum block at or after UNIX time `ts`, by binary search on block timestamps (no explorer key needed);
    cached per timestamp for the run."""
    if ts in _ETH_BLOCKS:
        return _ETH_BLOCKS[ts]
    for url in _rpcs_for("ethereum"):
        try:
            hi = int(rpc(url, "eth_blockNumber")["result"], 16)

            def t(n):
                return int(rpc(url, "eth_getBlockByNumber", [hex(n), False])["result"]["timestamp"], 16)
            lo = max(hi - 3_000_000, 1)
            if t(lo) > ts or t(hi) < ts:
                continue
            while lo < hi:
                mid = (lo + hi) // 2
                if t(mid) < ts:
                    lo = mid + 1
                else:
                    hi = mid
            _ETH_BLOCKS[ts] = lo
            return lo
        except Exception:  # noqa: BLE001
            continue
    return None


def chainlink_noncirc_set_overlap(days: int = 10):
    """P2a D4 (Jake 2026-10-27): THE OVERLAP OF CHAINLINK'S WALLET-SET HANDOVER. noncirculating_holding_tokens summed the
    27 wallets (config._CL_NC: 24 Etherscan labels + 3 from the 2022 blog) until 2026-10-25 and all 33 that
    chain.link/circulating-supply lists from 2026-10-26 (D2-4a). One row a day, so the stored series never holds both
    sets on one day and the workbook's overlap check reads UNCHECKED. This reads BOTH SETS AT THE SAME BLOCK — the first
    block of each of the last `days` UTC days (archive balanceOf; drpc / tenderly serve past state) — and prints the
    27-set, the 6 added wallets, the 33-set and the gap (33 ÷ 27 − 1) against the handover's declared tolerance. Reads
    only; nothing stored."""
    import time as _t                                      # noqa: PLC0415
    import config                                          # noqa: PLC0415
    decl = config.declared_handover("Chainlink", "noncirculating_holding_tokens") or {}
    tol = float(((decl.get("overlap") or {}).get("tolerance_pct")) or 2.0)
    link = config.PROJECT_BY_NAME["Chainlink"]["contracts"]["token"]["address"]
    prior = [w.lower() for w in config._CL_NC]
    full = [c["address"].lower() for c in config.PROJECT_BY_NAME["Chainlink"]["contracts"].values()
            if c.get("metric_override") == "noncirculating_holding_tokens" and c.get("chain") == "ethereum"]
    added = [w for w in full if w not in prior]
    head(f"CHAINLINK — the wallet-set handover's overlap: {len(prior)} wallets vs {len(full)} at the same block, "
         f"last {days} days")
    if set(prior) - set(full):
        print(f"  NOT A NESTED SET: {len(set(prior) - set(full))} wallet(s) of the earlier set are not in the current one")
        return 1
    print(f"  earlier set {len(prior)}, added {len(added)}, current {len(full)}; tolerance ±{tol:g}% (the handover's)")
    sel = SEL_BALANCE_OF
    today0 = int(_t.time()) // 86400 * 86400
    worst = 0.0
    for k in range(days - 1, -1, -1):
        ts = today0 - k * 86400
        blk = _eth_block_at(ts)
        if blk is None:
            print(f"  {_t.strftime('%Y-%m-%d', _t.gmtime(ts))}: no block found — skipped (a hole, not a zero)")
            continue
        sums = {"prior": 0, "added": 0}
        bad = ""
        for grp, ws in (("prior", prior), ("added", added)):
            for w in ws:
                r, err = eth_call(link, sel + w[2:].rjust(64, "0"), hex(blk))
                if r is None:
                    bad = f"balanceOf({w}) unreadable — {str(err)[:120]} (needs an archive endpoint)"
                    break
                sums[grp] += int(r, 16)
            if bad:
                break
        day = _t.strftime('%Y-%m-%d', _t.gmtime(ts))
        if bad:
            print(f"  {day} block {blk:,}: {bad} — skipped (a hole, not a zero)")
            continue
        a, add = sums["prior"], sums["added"]
        gap = add / a * 100.0 if a else float("nan")
        worst = max(worst, abs(gap))
        print(f"  {day} block {blk:,}: {len(prior)} wallets {a / 1e18:,.6f}  + {len(added)} added {add / 1e18:,.6f}  = "
              f"{len(full)} wallets {(a + add) / 1e18:,.6f} LINK  ({gap:+.6f}%)")
    print(f"  WORST GAP {worst:.6f}% — {'WITHIN' if worst <= tol else 'OUTSIDE'} ±{tol:g}%. PASTE BACK the lines above.")
    return 0


def chainlink_noncirc_restatement(db: str = "metrics.db"):
    """P2b-2 (Jake 2026-10-27): IS CHAINLINK'S NON-CIRCULATING HISTORY ON THE 33-WALLET SET? Reads metrics.db only
    (look only). Every stored day of noncirculating_holding_tokens over the history span (TRAJECTORY history_days),
    grouped by the wallet set its source names (33 / 27 / other, PARTIAL marked) and by how it was read (archive at the
    day's first block, or live); whether CLEAN-UP P2b-2 has run (its fetch_status marker); every day before 2026-10-26
    with no 33-wallet row, named (a hole — never the 27-wallet sum, never 0). Ends with one verdict line."""
    return _restatement_status("Chainlink", "noncirculating_holding_tokens", db)


def series_restatements(db: str = "metrics.db"):
    """P2c-5 (Jake 2026-10-28): EVERY DECLARED WALLET-SET RESTATEMENT (config.SERIES_RESTATEMENTS — Chainlink P2b-2;
    Ether.fi noncirculating_holding_tokens P2c-5a; Maple P2c-5b, Pendle P2c-5c and Ether.fi P2d-5 insider_stake_shares),
    one block each, as chainlink_noncirc_restatement: NOT YET RESTATED / INCOMPLETE / RESTATED. Reads metrics.db only
    (look only)."""
    import config                                          # noqa: PLC0415
    rc = 0
    for (proj, metric) in config.SERIES_RESTATEMENTS:
        rc = max(rc, _restatement_status(proj, metric, db))
    return rc


def _restatement_status(project: str, metric: str, db: str = "metrics.db") -> int:
    """One declared restatement on this store (look only): every stored day over the history span, grouped by the wallet
    set its source names (the current set / an n-wallet set, PARTIAL marked) and by how it was read (archive at the
    day's first block, or live); whether the clean-up has run (its fetch_status marker); every day before the current
    set's first live day with no current-set row, named (a hole — never the earlier set's sum, never 0); a row on another
    set dated ON OR AFTER that day, named (the declared date is then too early for this store). One verdict line."""
    import sqlite3                                         # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    from fetch.base import _measuring_point                # noqa: PLC0415
    import build_workbook as bw                            # noqa: PLC0415
    r = config.restatement(project, metric)
    head(f"{project.upper()} — {metric} history on {r['point_label']} ({r['id']})")
    try:
        con = sqlite3.connect(db)
        rows = con.execute("SELECT substr(date, 1, 10), value, source FROM metrics WHERE project = ? AND metric = ? "
                           "ORDER BY date", (project, metric)).fetchall()
        mark = con.execute("SELECT last_success_at FROM fetch_status WHERE source = ? AND project = ?",
                           (f"cleanup:{r['id']}:{metric}", project)).fetchone()
        con.close()
    except Exception as e:  # noqa: BLE001
        print(f"  {db} unreadable here ({e})")
        return 1
    cur = config._sum_set(_measuring_point(r["point"]))
    today0 = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    start = today0 - pd.Timedelta(days=int(config.TRAJECTORY["history_days"]))
    if r.get("series_from"):
        start = max(start, pd.Timestamp(r["series_from"]))   # before the share token existed: not a hole
    before = pd.Timestamp(r["before"])
    groups, on_cur, old, late = {}, set(), [], []
    for d, v, src in rows:
        day = pd.Timestamp(d)
        if day < start:
            continue
        comps = config._sum_set(_measuring_point(src))
        n = len(comps)
        what = (f"{n}-wallet set" + (" (current)" if comps == cur else "") + (" PARTIAL" if "PARTIAL" in src else ""))
        how = "archive (first block)" if ":archive" in src else "live"
        g = groups.setdefault((what, how), [])
        g.append(day)
        if comps == cur and "PARTIAL" not in src:
            on_cur.add(day)
        if config.restatement_superseded(project, metric, d, src):
            if day >= before:
                late.append((day, n, src))             # P2d-2: beside the current set — the archive refuses next to it
            else:
                old.append(day)
    print(f"  span {start.date()}..{today0.date()} ({config.TRAJECTORY['history_days']} days); restated before "
          f"{before.date()} (set grew {', '.join(config.restatement_seams(project, metric))}); CLEAN-UP {r['id']} "
          f"{'RUN ' + str(mark[0])[:19] if mark else 'NOT RUN on this store'}")
    for (what, how), ds in sorted(groups.items(), key=lambda kv: min(kv[1])):
        print(f"  {what:<32} {how:<22} {len(ds):>4} day(s)  {min(ds).date()}..{max(ds).date()}")
    for day, n, src in late:
        print(f"  !! {day.date()} is stored on the {n}-wallet set, not {r['point_label']} — the archive REFUSES to write "
              f"the days beside it")
    span = pd.date_range(start, before - pd.Timedelta(days=1), freq="D")
    holes = [d for d in span if d not in on_cur]
    if late:
        rid = config.restatement_repeat_id(r)
        print(f"  -> BLOCKED: {len(late)} row(s) on another set on or after {before.date()} "
              f"({bw._named_day_ranges([d for d, _n, _s in late])}) stop the backfill — re-running it cannot succeed. "
              f"Fix: `python token_metrics.py` (CLEAN-UP {rid} removes them, each logged), then `{r['refill']}`. "
              f"PASTE BACK the lines above.")
    elif old:
        print(f"  -> NOT YET RESTATED: {len(old)} day(s) before {before.date()} on another set ({bw._named_day_ranges(old)}) — "
              f"the daily run's CLEAN-UP {r['id']} removes them, then `{r['refill']}`. PASTE BACK the lines above.")
    elif holes:
        print(f"  -> RESTATEMENT INCOMPLETE: {len(holes)} day(s) before {before.date()} hold no {len(cur)}-wallet row "
              f"(holes): {bw._named_day_ranges(holes)} — re-run `{r['refill']}` (stored days are skipped). PASTE BACK "
              f"the lines above.")
    else:
        print(f"  -> RESTATED: every day {span[0].date()}..{span[-1].date()} on {r['point_label']}. PASTE BACK the "
              f"lines above.")
    return 0


def chainlink_release_steps():
    """CHAINLINK pool_release_tokens (Jake's run 2026-10-09 ~10:15: ours −400,000 over Q0 while the 27 wallets held
    251,900,000.10 at both ends, with no transfer). Every stored day of noncirculating_holding_tokens: the sum, how many
    wallets its source names, and the step to the day before — marked where the wallet set changed (wallets added to
    config re-base the sum) or a component was refused (PARTIAL). Those steps are NOT releases; the release view now
    skips them. Reads metrics.db only."""
    import sqlite3                                         # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    import build_workbook as bw                            # noqa: PLC0415
    head("CHAINLINK — the non-circulating sum, day by day, with its wallet set")
    try:
        con = sqlite3.connect("metrics.db")
        rows = con.execute("SELECT date, value, source FROM metrics WHERE project = 'Chainlink' AND metric = "
                           "'noncirculating_holding_tokens' AND date >= date('now', '-100 day') ORDER BY date").fetchall()
        con.close()
    except Exception as e:  # noqa: BLE001
        print(f"  metrics.db unreadable here ({e})")
        return
    if not rows:
        print("  no noncirculating_holding_tokens rows in the last 100 days")
        return
    prev, total = None, 0.0
    for d, v, src in rows:
        key = bw._wallet_set(src)
        n = len(key.split("|")[0].split("+")) if "sum(" in (src or "") else 1
        line = f"  {d[:10]}  {v:>22,.6f}  {n:>2} wallet(s)"
        if prev is not None:
            step = prev[1] - v
            same = prev[2] == key and "PARTIAL" not in key
            line += f"  step {step:>+18,.6f}" + ("" if same else "  <- NOT A RELEASE: " + (
                "a component refused (PARTIAL)" if "PARTIAL" in key else
                f"wallet set changed ({prev[3]} -> {n})"))
            if same and pd.Timestamp(d[:10]) - pd.Timestamp(prev[0][:10]) == pd.Timedelta(days=1):
                total += step
        print(line)
        prev = (d, v, key, n)
    print(f"\n  release over consecutive same-set days: {total:,.6f} LINK (what pool_release_tokens now sums)")


def aerodrome_price_q0():
    """AERODROME a3 (Jake's run 2026-10-09 ~10:15, 4a): the dollars agree; the headline gap is price — Q0 mean AERO
    $0.5435 vs $0.8144 now. AERO's DAILY price over Q0 from CoinGecko (price_usd) AND Coinbase (price_usd_coinbase,
    AERO-USD daily open): start, min, max, mean and last of each, then every day side by side. Reads metrics.db only."""
    import sqlite3                                         # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    head("AERODROME — AERO's daily price over Q0, CoinGecko and Coinbase")
    try:
        con = sqlite3.connect("metrics.db")
        df = pd.read_sql_query("SELECT date, metric, value FROM metrics WHERE project = 'Aerodrome' AND metric IN "
                               "('price_usd', 'price_usd_coinbase')", con)
        con.close()
    except Exception as e:  # noqa: BLE001
        print(f"  metrics.db unreadable here ({e})")
        return
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()
    hi = pd.Timestamp.today().normalize()
    lo = hi - pd.Timedelta(days=90)
    df = df[(df["date"] > lo) & (df["date"] <= hi)]
    if df.empty:
        print("  no AERO price in Q0 in metrics.db")
        return
    t = df.pivot_table(index="date", columns="metric", values="value", aggfunc="last").sort_index()
    for m, label in (("price_usd", "CoinGecko"), ("price_usd_coinbase", "Coinbase")):
        if m not in t or t[m].dropna().empty:
            print(f"  {label}: no Q0 days stored")
            continue
        s_ = t[m].dropna()
        print(f"  {label:<9}: {len(s_)} days  start ${s_.iloc[0]:.4f}  min ${s_.min():.4f}  max ${s_.max():.4f}  "
              f"mean ${s_.mean():.4f}  last ${s_.iloc[-1]:.4f}  (last / mean x{s_.iloc[-1] / s_.mean():.2f})")
    if {"price_usd", "price_usd_coinbase"} <= set(t.columns):
        both = t.dropna()
        if len(both):
            print(f"  on the {len(both)} days both hold: CoinGecko mean ${both['price_usd'].mean():.4f} vs Coinbase "
                  f"${both['price_usd_coinbase'].mean():.4f} ({both['price_usd'].mean() / both['price_usd_coinbase'].mean() - 1:+.2%})")
    print("\n  date        CoinGecko   Coinbase")
    for d, r in t.iterrows():
        print(f"  {d.date()}  {r.get('price_usd', float('nan')):>9.4f}  {r.get('price_usd_coinbase', float('nan')):>9.4f}")


def pendle_epoch_table():
    """PENDLE a3_protocol_yield (Jake's 5c decision, 2026-10-09). Per Q0 epoch: start, PENDLE distributed, the stake
    used, the APR and WHICH SOURCE it came from (ours = distributed x 365.25/14 / (sPENDLE + virtual) where our stake
    exists; Pendle's published APR before virtual sPENDLE history starts), Pendle's APR beside it, the no-boost stake
    (shares + legacy vePENDLE PENDLE — Jake's 93.9M basis) and its APR, and the archive vePENDLE voting supply. Then the
    HEADLINE = the mean of those APRs, exactly as the workbook computes it. Reads metrics.db only."""
    import sqlite3                                         # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    head("PENDLE — per-epoch distribution, stake and APR (Q0), and the headline arithmetic")
    want = ("pendle_distributed_tokens", "pendle_epoch_apr_published", "locked_tokens_shares",
            "locked_tokens_virtual", "locked_tokens_legacy_vependle", "vependle_voting_supply_tokens")
    try:
        con = sqlite3.connect("metrics.db")
        q = ("SELECT date, metric, value FROM metrics WHERE project = 'Pendle' AND metric IN (%s)"
             % ",".join("?" * len(want)))
        df = pd.DataFrame(con.execute(q, want).fetchall(), columns=["date", "metric", "value"])
        con.close()
    except Exception as e:  # noqa: BLE001
        print(f"  metrics.db unreadable here ({e})")
        return
    if df.empty:
        print("  no Pendle epoch series in metrics.db — run token_metrics.py first")
        return
    df["date"] = pd.to_datetime(df["date"])
    ser = {m: g.set_index("date")["value"].sort_index() for m, g in df.groupby("metric")}
    q0e = pd.Timestamp.today().normalize()                 # credibility._q0: the 90 days to the as-of date
    q0s = q0e - pd.Timedelta(days=90)

    def near(m, d):
        s = ser.get(m)
        if s is None or s.empty:
            return None, ""
        b = s[s.index <= d]
        if len(b):
            return float(b.iloc[-1]), ""
        a = s[(s.index > d) & (s.index <= d + pd.Timedelta(days=7))]
        return (float(a.iloc[0]), f" (read {a.index[0].date()})") if len(a) else (None, "")

    # THE HEADLINE'S OWN TABLE (Jake's 5c decision, 2026-10-09): credibility.epoch_apr_table, the one computation the
    # workbook and the Credibility rows use — ours where our stake exists, Pendle's published APR before that.
    import credibility as cred                             # noqa: PLC0415
    empty = pd.Series(dtype=float)
    # 5b (Jake's run 2026-10-09): the first run that read each epoch above 0, from the run log — Pendle's publish lag.
    lag, seen = cred.epoch_publish_lag("Pendle", "pendle_distributed_tokens", 14, db="metrics.db")
    print(f"  PUBLISH LAG (run log): {'not observed yet' if lag is None else f'{lag} day(s) after the epoch ends, the longest observed'}")
    for r in seen:
        if r["epoch"] > q0s - pd.Timedelta(days=14):
            z = "—" if r["first_zero"] is None else f"{r['first_zero']:%Y-%m-%d}"
            nz = "never yet" if r["first_nonzero"] is None else f"{r['first_nonzero']:%Y-%m-%d}"
            lagtxt = "" if r["lag_days"] is None else f" ({r['lag_days']:+d} days after the end)"
            print(f"    epoch {r['epoch'].date()} (ended {r['end'].date()}): first read {r['first_read']:%Y-%m-%d %H:%M}; "
                  f"read 0 first {z}; first NON-ZERO {nz}{lagtxt}")
    # JAKE'S 1c DECISION: the calibrated on-chain rebuild of virtual sPENDLE before the API's history — the same
    # computation the headline and the Credibility rows use
    try:
        c2 = sqlite3.connect("metrics.db")
        lg = pd.DataFrame(c2.execute("SELECT date, metric, value, source, fetched_at FROM metrics WHERE project = "
                                     "'Pendle'").fetchall(), columns=["date", "metric", "value", "source", "fetched_at"])
        c2.close()
        lg = lg.assign(project="Pendle", date=pd.to_datetime(lg["date"]).dt.normalize())
    except Exception:  # noqa: BLE001
        lg = None
    cal = cred.pendle_calibration("Pendle", lg)
    if cal:
        print(f"  CALIBRATION: {cal['label']}")
        print("    " + ", ".join(f"{d:%m-%d} {r:.4f}" for d, _b, _a, r in cal["days"])
              + (f"; DRIFT beyond 0.5pp: {', '.join(f'{d:%m-%d} {r:.4f}' for d, r in cal['drift'])} — rebuilt epochs "
                 f"read CHECK" if cal["drift"] else "; no drift"))
        if cal["skipped"]:
            print(f"    SKIPPED (not rebuilt, never judged): " + "; ".join(f"{d:%m-%d} {w}" for d, w in cal["skipped"][-6:]))
    tab = cred.epoch_apr_table(ser.get("pendle_distributed_tokens", empty), ser.get("pendle_epoch_apr_published", empty),
                               {m: ser.get(m, empty) for m in ("locked_tokens_shares", "locked_tokens_virtual")},
                               q0s, q0e, 14, 7, lag,
                               fallback={"locked_tokens_virtual": (cal["calibrated"], cal["label"])} if cal else None)
    f = 365.25 / 14
    fmt = lambda x, p=0: "—" if x is None else f"{x:,.{p}f}"                # noqa: E731
    pct = lambda x: "—" if x is None else f"{x:.2%}"                         # noqa: E731
    print(f"  {'epoch':<11}{'PENDLE':>12}{'stake used':>14}{'APR':>8}  {'APR source':<17}{'Pendle':>8}"
          f"{'shares':>13}{'virtual':>13}{'no-boost stk':>14}{'APR':>8}{'veSupply':>13}")
    for r in tab:
        d = r["date"]
        sh, n1 = near("locked_tokens_shares", d)
        vi, n2 = near("locked_tokens_virtual", d)
        lg, _ = near("locked_tokens_legacy_vependle", d)
        ve, _ = near("vependle_voting_supply_tokens", d)
        nb = (sh + lg) if sh is not None and lg is not None else None
        print(f"  {d.date()!s:<11}{fmt(r['tokens']):>12}{fmt(r['stake']):>14}{pct(r['apr']):>8}  "
              f"{r['source'] or 'NO APR':<17}{pct(r['published']):>8}{fmt(sh):>13}{fmt(vi):>13}{fmt(nb):>14}"
              f"{pct(r['tokens'] * f / nb if nb else None):>8}{fmt(ve):>13}{n1 or n2}")
    if tab:
        hl = cred.epoch_headline(tab)
        for r in tab:
            if r["source"] == "unpublished":
                print(f"  {r['date'].date()}: LEFT OUT of the mean — {r['why']}")
        if hl is None:
            print("\n  HEADLINE: not formed — an epoch has neither our stake nor Pendle's APR")
        else:
            from collections import Counter                # noqa: PLC0415
            n_by = Counter(r["source"] for r in tab if r["source"] != "unpublished")
            print(f"\n  HEADLINE = mean of the {hl[1]} per-epoch APRs (each over its own stake): "
                  f"{hl[0]:.2%} — " + ", ".join(f"{n} {s}" for s, n in n_by.items())
                  + (" (DOCUMENTED LIMITATION while any calibrated or published epoch is in the window)"
                     if set(n_by) - {"ours"} else ""))
        mine = [r for r in tab if r["source"] == "ours" and r["published"] is not None]
        if mine:
            print(f"  OVER THE EPOCHS WE COMPUTE: ours {sum(r['apr'] for r in mine) / len(mine):.2%} vs Pendle's "
                  f"{sum(r['published'] for r in mine) / len(mine):.2%} (in_epoch_mean, 5%); worst single epoch "
                  f"{max(abs(r['apr'] / r['published'] - 1) for r in mine if r['published']):.1%} (in_epoch_reproduction, 5%)")
    print("  Method (pendle-finance spendle-tracker README): APR = distributed / (eligible sPENDLE + virtual sPENDLE) "
          "x 26.09; virtual = locked x (1 + 3 x remaining/2y). A stake without the virtual boost (Jake's 93.9M) "
          "gives the higher APR in the no-boost column.")


# Pendle's gauge controllers and PENDLE per chain, from pendle-finance/pendle-core-v2-public @87685c8
# deployments/<chainId>-core.json (gaugeController, PENDLE), read 2026-10-09. Each L2 controller pays its own markets.
PENDLE_GAUGES = {
    1: ("0x47D74516B33eD5D70ddE7119A40839f6Fcc24e57", "0x808507121B80c02388fAd14726482e061B8da827"),
    10: ("0x6875e4A945E498FE1B90BbB13CFbAF0b68658C9C", "0xBC7B1Ff1c6989f006a1185318eD4E7b5796e66E1"),
    56: ("0x704478Dd72FD7F9B83d1F1e0fc18C14B54F034d0", "0xb3Ed0A426155B79B898849803E3B36552f7ED507"),
    146: ("0xeE708FC793a02F1eDd5BB9DBD7fD13010D1F7136", "0xf1eF7d2D4C0c881cd634481e0586ed5d2871A74B"),
    5000: ("0x428f2f93afAc3F96B0DE59854038c585e06165C8", "0xd27B18915e7acc8FD6Ac75DB6766a80f8D2f5729"),
    42161: ("0x1e56299ebc8a1010cec26005d12e3e5c5cc2db00", "0x0c880f6761F1af8d9Aa9C466984b80DAb9a8c9e8"),
    80094: ("0x704478Dd72FD7F9B83d1F1e0fc18C14B54F034d0", "0xFf9c599D51C407A45D631c6e89cB047Efb88AeF6"),
}


def pendle_emissions_q0(days: int = 90):
    """PENDLE in_emissions (Jake's run 2026-10-09 ~10:15, 5c: ours n/a against the mainnet gauge scan's 77,160; the
    schedule's ceiling is ~1.42M over Q0). Over the last `days` days: mainnet PENDLE totalSupply at both ends
    (archive) and its change; every mint (Transfer from 0x0) by recipient; the mainnet GaugeController's inflows by
    sender (0x0 = minted straight into it) and outflows (to markets vs to the excluded treasury/governance/0x0
    counterparties); each L2 gauge controller's payouts (Etherscan V2 by chain id) and the L2 share of all payouts;
    and the schedule's ceiling (2%/yr x supply x days/365). Reads only."""
    import time as _t                                      # noqa: PLC0415
    import config                                          # noqa: PLC0415
    head(f"PENDLE — what was minted and paid to markets over the last {days} days, against the 2%/yr ceiling")
    now = int(_t.time())
    zero = "0x" + "0" * 40
    scan = next(s for s in config.PROJECT_BY_NAME["Pendle"]["log_scans"] if s["key"] == "gauge_pendle_out")
    excl = {a.lower() for a in scan["exclude_counterparties"]}
    ex, why = _explorer()
    if ex is None:
        print(f"  no explorer: {why}")
        return
    blocks = {}
    for cid in PENDLE_GAUGES:
        try:
            blocks[cid] = (ex.block_at(cid, now - days * 86400), ex.block_at(cid, now - 3600))
        except Exception as e:  # noqa: BLE001
            print(f"  chain {cid}: block_at refused — {str(e)[:120]}")
    if 1 not in blocks:
        return
    gauge, token = PENDLE_GAUGES[1]
    b0, b1 = blocks[1]
    ts = {}
    for label, blk in (("start", b0), ("end", b1)):
        r, err = eth_call(token, _selx("totalSupply()"), hex(blk))
        ts[label] = int(r, 16) / 1e18 if r else None
        if r is None:
            print(f"  totalSupply at {label} block {blk:,} unreadable — {err} (needs an archive endpoint)")
    if None not in ts.values():
        print(f"  MAINNET totalSupply {ts['start']:,.2f} -> {ts['end']:,.2f}: CHANGE {ts['end'] - ts['start']:,.2f} PENDLE "
              f"(ceiling at 2%/yr: {0.02 * ts['end'] * days / 365:,.0f})")
    mints, _w = explorer_logs(1, token, [TRANSFER_TOPIC, _pad(zero), None], b0 + 1, b1)
    by_to = {}
    for e in mints or []:
        to = "0x" + e["topics"][2][-40:]
        by_to[to] = by_to.get(to, 0) + int(e["data"], 16) / 1e18
    print(f"  MINTS (Transfer from 0x0): {sum(by_to.values()):,.2f} PENDLE"
          + "".join(f"\n      to {a} {v:,.2f}{' = the mainnet GaugeController' if a.lower() == gauge.lower() else ''}"
                    for a, v in sorted(by_to.items(), key=lambda kv: -kv[1])) if mints is not None else f"  MINTS: {_w}")
    ins, _w = explorer_logs(1, token, [TRANSFER_TOPIC, None, _pad(gauge)], b0 + 1, b1)
    by_from = {}
    for e in ins or []:
        f = "0x" + e["topics"][1][-40:]
        by_from[f] = by_from.get(f, 0) + int(e["data"], 16) / 1e18
    print(f"  MAINNET GaugeController INFLOWS: {sum(by_from.values()):,.2f}" if ins is not None else f"  INFLOWS: {_w}")
    for a, v in sorted(by_from.items(), key=lambda kv: -kv[1])[:8]:
        print(f"      from {a} {v:,.2f}{' (MINT)' if a == zero else ''}{' (excluded counterparty)' if a.lower() in excl else ''}")
    paid = {}
    for cid, (g, tok) in PENDLE_GAUGES.items():
        if cid not in blocks:
            continue
        outs, w = explorer_logs(cid, tok, [TRANSFER_TOPIC, _pad(g), None], blocks[cid][0] + 1, blocks[cid][1])
        if outs is None:
            print(f"  chain {cid} gauge {g}: {w}")
            continue
        mk = sum(int(e["data"], 16) / 1e18 for e in outs if ("0x" + e["topics"][2][-40:]).lower() not in excl)
        other = sum(int(e["data"], 16) / 1e18 for e in outs) - mk
        paid[cid] = mk
        print(f"  chain {cid:>6} gauge {g}: paid to markets {mk:,.2f} PENDLE"
              + (f" (+{other:,.2f} to excluded counterparties)" if other else ""))
    if paid:
        tot = sum(paid.values())
        l2 = tot - paid.get(1, 0.0)
        print(f"  ALL GAUGES: {tot:,.2f} PENDLE to markets; mainnet {paid.get(1, 0.0):,.2f}, L2s {l2:,.2f} "
              f"(L2 share {l2 / tot:.1%})" if tot else "  ALL GAUGES: nothing paid")
    print("  PASTE BACK the whole output. It decides in_emissions: the totalSupply change is what was MINTED (the "
          "schedule is a ceiling); the gauges' payouts are what markets received; the mainnet scan (77,160) is one "
          "chain of those payouts. A chain the explorer refuses is named, never counted as 0.")


def pendle_gauge_reconcile(chain: str = "arbitrum"):
    """PENDLE gauge scan on an L2 that does not reconcile (Jake's seed 2026-10-09 15:33: Arbitrum in-out 812,025.6 vs
    balanceOf 78,717.9 — 733,307.6 of outflow missing). Reads only, from the scan's own cache (fetch/logcache.py) and
    the chain:
      1. the gauge's own token — PendleGaugeControllerUpg's immutable `pendle()` (pendle-core-v2-public @87685c8
         L28; payouts are IERC20(pendle).safeTransfer(market) and withdrawPendle, L58/L81 — Transfer events only)
         against the configured token;
      2. the cached in/out streams: counts, block span, scanned_to/proven_to, duplicates, events past scanned_to, and
         the largest gaps between consecutive outflows;
      3. BISECTION: archive balanceOf(gauge) against the cached cumulative in-out, to the FIRST block where they part;
      4. that block read afresh — RPC eth_getLogs and the explorer — listing every Transfer the cache lacks, with its
         counterparty and whether config excludes it.
    PASTE BACK the whole output: it names the block, the transactions and the source that dropped them."""
    import config                                          # noqa: PLC0415
    from fetch.explorer import ExplorerLogs, TRANSFER_TOPIC, pad_address   # noqa: PLC0415
    from fetch.logcache import LogCache, stream_id         # noqa: PLC0415
    spec = next((s for s in config.PROJECT_BY_NAME["Pendle"]["log_scans"] if s["chain"] == chain), None)
    if spec is None:
        print(f"  no Pendle gauge scan on {chain}")
        return
    token, gauge, cid = spec["token"], spec["holders"][0].lower(), config.CHAIN_IDS[chain]
    excl = {a.lower() for a in spec.get("exclude_counterparties") or []}
    head(f"PENDLE gauge on {chain} ({gauge}) — why the scan does not reconcile")
    r, err = eth_call(gauge, _selx("pendle()"), chain=chain)
    onchain = ("0x" + r[-40:]).lower() if r and len(r) >= 42 else None
    print(f"  1. gauge.pendle() = {onchain or 'unreadable — ' + str(err)}; configured token {token.lower()} -> "
          + ("SAME" if onchain == token.lower() else "DIFFERENT — the scan reads the wrong token"))
    cache = LogCache()
    st_in = cache.load(stream_id(cid, token, [TRANSFER_TOPIC, None, pad_address(gauge)]))
    st_out = cache.load(stream_id(cid, token, [TRANSFER_TOPIC, pad_address(gauge), None]))
    for lab, st in (("IN ", st_in), ("OUT", st_out)):
        ev = st["events"]
        keys = [(e["transactionHash"], int(e["logIndex"])) for e in ev]
        past = [e for e in ev if st["scanned_to"] is not None and int(e["blockNumber"]) > int(st["scanned_to"])]
        tot = sum(int(e["data"], 16) for e in ev) / 1e18
        print(f"  2. {lab}: {len(ev):,} cached event(s), {tot:,.4f} PENDLE, blocks "
              + (f"{int(ev[0]['blockNumber']):,}..{int(ev[-1]['blockNumber']):,}" if ev else "—")
              + f"; scanned_to {st['scanned_to']}, proven_to {st['proven_to']}; duplicates {len(keys) - len(set(keys))};"
              f" past scanned_to {len(past)}")
    outs = st_out["events"]
    gaps = sorted(((int(b["blockNumber"]) - int(a["blockNumber"]), int(a["blockNumber"]), int(b["blockNumber"]))
                   for a, b in zip(outs, outs[1:])), reverse=True)[:5]
    if gaps:
        print("     largest gaps between consecutive OUT events (blocks): "
              + "; ".join(f"{g:,} ({a:,}..{b:,})" for g, a, b in gaps))
    upto = min(x for x in (st_in["scanned_to"], st_out["scanned_to"]) if x is not None) \
        if st_in["scanned_to"] is not None and st_out["scanned_to"] is not None else None
    if upto is None or not (st_in["events"] or outs):
        print("  the cache holds no complete pair of streams — run `python token_metrics.py --seed pendle_gauges`")
        return
    evs = sorted([(int(e["blockNumber"]), int(e["data"], 16)) for e in st_in["events"]]
                 + [(int(e["blockNumber"]), -int(e["data"], 16)) for e in outs])

    def net(b):
        return sum(v for blk, v in evs if blk <= b)

    def bal(b):
        x, why = eth_call(token, _selx("balanceOf(address)") + _word(int(gauge, 16)), hex(b), chain=chain)
        return int(x, 16) if x else None
    lo, hi = evs[0][0] - 1, int(upto)
    b_hi = bal(hi)
    if b_hi is None:
        print(f"  balanceOf at block {hi:,} unreadable — needs an archive endpoint for {chain} "
              f"({chain.upper()}_RPC_URL)")
        return
    print(f"  3. at block {hi:,}: cached in-out {net(hi) / 1e18:,.4f}, balanceOf {b_hi / 1e18:,.4f}, difference "
          f"{(b_hi - net(hi)) / 1e18:,.4f}")
    if b_hi == net(hi):
        print("     the cache reconciles at its own scanned_to — the failure was in the run's NEW events after it")
        return
    steps = 0
    while hi - lo > 1 and steps < 60:
        steps += 1
        mid = (lo + hi) // 2
        bm = bal(mid)
        if bm is None:
            print(f"     balanceOf at {mid:,} unreadable — bisection stopped at ({lo:,}, {hi:,}]")
            break
        lo, hi = (mid, hi) if bm == net(mid) else (lo, mid)
    print(f"     FIRST DIVERGENCE: block {hi:,} (reconciles to the wei at {lo:,}); at {hi:,} balanceOf "
          f"{bal(hi) / 1e18:,.4f} vs cached in-out {net(hi) / 1e18:,.4f}")
    have = {(e["transactionHash"], int(e["logIndex"])) for e in st_in["events"] + outs}
    print(f"  4. block {hi:,} read afresh:")
    for lab, topics in (("IN ", [TRANSFER_TOPIC, None, pad_address(gauge)]),
                        ("OUT", [TRANSFER_TOPIC, pad_address(gauge), None])):
        rpc_logs = None
        for url in _rpcs_for(chain):
            try:
                j = rpc(url, "eth_getLogs", [{"address": token, "topics": topics, "fromBlock": hex(hi),
                                              "toBlock": hex(hi)}])
                if "result" in j:
                    rpc_logs = j["result"]
                    break
            except Exception:  # noqa: BLE001
                continue
        try:
            ex_logs, meta = ExplorerLogs().get_logs(cid, token, topics, hi, hi)
            ex_src = meta["explorer"]
        except Exception as e:  # noqa: BLE001
            ex_logs, ex_src = None, f"refused — {str(e)[:120]}"
        for src_lab, logs in (("RPC", rpc_logs), (f"explorer ({ex_src})", ex_logs)):
            if logs is None:
                print(f"     {lab} {src_lab}: unreadable")
                continue
            miss = [x for x in logs if (str(x["transactionHash"]).lower(), int(str(x["logIndex"]), 16)
                                        if str(x["logIndex"]).startswith("0x") else int(x["logIndex"])) not in have]
            print(f"     {lab} {src_lab}: {len(logs)} log(s), {len(miss)} NOT IN THE CACHE")
            for x in miss[:10]:
                tp = x["topics"]
                frm, to = "0x" + str(tp[1])[-40:], "0x" + str(tp[2])[-40:]
                party = to if lab == "OUT" else frm
                print(f"       tx {x['transactionHash']} from {frm} to {to} {int(x['data'], 16) / 1e18:,.4f} PENDLE"
                      + (" [excluded counterparty]" if party.lower() in excl else ""))
    print("  A Transfer the cache lacks in a block the explorer serves means the explorer's paging dropped it; one only "
          "the RPC returns means the explorer does not index it. PASTE BACK the whole output.")


def pendle_virtual_rebuild():
    """PENDLE 1c (Jake's run 2026-10-09 11:41): virtual sPENDLE rebuilt on-chain against Pendle's API, every day both
    exist. Pendle's method per lock: virtual = locked x (1 + 3 x remaining/2y) and vePENDLE balance = locked x
    remaining/2y, so summed: virtual = locked + 3 x vePENDLE supply. Two rebuilds, from stored on-chain series:
      A  legacy locked (PENDLE in vePENDLE) + 3 x vePENDLE totalSupply — every lock, expired ones included
      B  ACTIVE locked + 3 x vePENDLE supply, ACTIVE = the supply's own daily decay x 728 days (104-week max lock):
         a lock past expiry no longer decays, so it is not in the slope — expired-but-unwithdrawn locks drop out
    The rule (Jake): within 1% of the API on every day -> archive-read the inputs at each Q0 epoch and use our own stake;
    otherwise the comparison is reported and nothing switches. Reads metrics.db only."""
    import sqlite3                                         # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    head("PENDLE — virtual sPENDLE rebuilt on-chain vs the API, daily")
    want = ("locked_tokens_legacy_vependle", "vependle_voting_supply_tokens", "locked_tokens_virtual")
    try:
        con = sqlite3.connect("metrics.db")
        df = pd.DataFrame(con.execute("SELECT date, metric, value FROM metrics WHERE project = 'Pendle' AND metric IN "
                                      "(%s)" % ",".join("?" * len(want)), want).fetchall(),
                          columns=["date", "metric", "value"])
        con.close()
    except Exception as e:  # noqa: BLE001
        print(f"  metrics.db unreadable here ({e})")
        return
    df["date"] = pd.to_datetime(df["date"])
    s = {m: g.drop_duplicates("date", keep="last").set_index("date")["value"].astype(float).sort_index()
         for m, g in df.groupby("metric")}
    leg, ve, api = (s.get(m, pd.Series(dtype=float)) for m in want)
    # B IS THE ONE GUARDED COMPUTATION (Jake's run 2026-10-09 ~14:10: this probe took the fall between an archive read at
    # 10-08 00:00 and a live read at 10-09 10:41 as one day's, giving active 94,954,481 > all 63,524,138 locked):
    # credibility.virtual_rebuild — reads >= 20h apart, the fall scaled to 24h, active <= PENDLE locked; a failing day
    # is skipped and named.
    import config                                          # noqa: PLC0415
    import credibility as cred                             # noqa: PLC0415
    spec = config.PROTOCOL_YIELD["Pendle"]["token_yield"]["epoch_mean"]["calibrate"]
    try:
        con = sqlite3.connect("metrics.db")
        meta = con.execute("SELECT date, source, fetched_at FROM metrics WHERE project = 'Pendle' AND metric = ?",
                           (spec["ve"],)).fetchall()
        con.close()
    except Exception:  # noqa: BLE001
        meta = []
    src = {pd.Timestamp(d).normalize(): sr for d, sr, _f in meta}
    at = {pd.Timestamp(d).normalize(): f for d, _s, f in meta}
    cal = cred.virtual_rebuild(ve, src, api, int(spec.get("max_lock_days", 728)), float(spec["drift_pp"]) / 100,
                               legacy=leg, ve_at=at, min_gap_h=float(spec.get("min_gap_h", 20)))
    act_s = cal["active"] if cal else pd.Series(dtype=float)
    skipped = dict(cal["skipped"]) if cal else {}
    worst = {"A": 0.0, "B": 0.0}
    print(f"  {'day':<11}{'legacy':>14}{'veSupply':>14}{'active':>14}{'A':>14}{'B':>14}{'API':>14}{'A gap':>8}{'B gap':>8}")
    for d in api.index:
        if d not in leg.index or d not in ve.index:
            print(f"  {d.date()!s:<11} — an on-chain input is missing that day")
            continue
        a = leg[d] + 3 * ve[d]
        act = float(act_s.loc[d]) if d in act_s.index else None
        b = act + 3 * ve[d] if act is not None else None
        ga, gb = a / api[d] - 1, (b / api[d] - 1 if b else None)
        worst["A"] = max(worst["A"], abs(ga))
        if gb is not None:
            worst["B"] = max(worst["B"], abs(gb))
        print(f"  {d.date()!s:<11}{leg[d]:>14,.0f}{ve[d]:>14,.0f}{(act or 0):>14,.0f}{a:>14,.0f}{(b or 0):>14,.0f}"
              f"{api[d]:>14,.0f}{ga:>+8.2%}" + (f"{gb:>+8.2%}" if gb is not None else "     n/a")
              + (f"  SKIPPED: {skipped[d]}" if d in skipped else ""))
    if skipped:
        print(f"  SKIPPED (not rebuilt, not calibrated on, never judged): {len(skipped)} day(s): "
              + "; ".join(f"{d.date()} {w}" for d, w in sorted(skipped.items())[-8:]))
    if cal:
        print(f"  CALIBRATION: {cal['label']}" + (f"; DRIFT on {len(cal['drift'])} day(s)" if cal["drift"] else
                                                   "; no drift"))
    print(f"\n  WORST DAY: A {worst['A']:.2%}, B {worst['B']:.2%} (B = the calibrated rebuild's input, before the "
          "calibration)")
    print("  PASTE BACK the table.")


def price_basis_before_after():
    """THE PAYMENT-DAY PRICE CONVENTION, BEFORE AND AFTER (Jake, 2026-10-09: every protocol yield with non-native rewards
    converts them at the payment-day price — sum over days of $paid_d / price_d — over the stake in tokens over the
    same window; the dollar yield on the same basis). Per project, from metrics.db: the token and dollar yields as they
    were computed, as they are now (credibility.payday_yield, the headline's own arithmetic), and the step between —
    price basis alone (same stake) and then the stake basis (latest -> window mean) — with the APR at today's price
    beside it. Reads metrics.db only."""
    import sqlite3                                         # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    import config                                          # noqa: PLC0415
    import credibility as cred                             # noqa: PLC0415
    head("PROTOCOL YIELD — payment-day prices, before and after (Aerodrome, Sky)")
    try:
        con = sqlite3.connect("metrics.db")
        df = pd.DataFrame(con.execute("SELECT date, project, metric, value FROM metrics WHERE project IN "
                                      "('Aerodrome', 'Sky')").fetchall(), columns=["date", "project", "metric", "value"])
        con.close()
    except Exception as e:  # noqa: BLE001
        print(f"  metrics.db unreadable here ({e})")
        return
    if df.empty:
        print("  no Aerodrome / Sky rows in metrics.db — run token_metrics.py first")
        return
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()
    asof = pd.Timestamp.today().normalize()
    for name in ("Aerodrome", "Sky"):
        spec = config.PROTOCOL_YIELD[name]["token_yield"]["payday"]
        s = lambda m: (df[(df.project == name) & (df.metric == m)].drop_duplicates("date", keep="last")  # noqa: E731
                       .set_index("date")["value"].astype(float).sort_index())
        fl, px, st = s(spec["flow"]), s(spec["price"]), s(spec["stock"])
        lo = asof - pd.Timedelta(days=int(spec["days"]))
        year = float(spec.get("year", 365))
        w = fl[(fl.index > lo) & (fl.index <= asof)]
        pw = px[(px.index > lo) & (px.index <= asof)]
        stn = st[st.index <= asof]
        new = cred.payday_yield(fl, px, st, lo, asof, year, spec.get("stake_epoch_days"))
        print(f"\n  {name.upper()} — {spec['flow']} over the last {spec['days']} days / {spec['stock']}")
        if w.empty or pw.empty or stn.empty or new is None:
            print(f"    not computable here: flow {len(w)} day(s), price {len(pw)} day(s), stake {len(stn)} reading(s)")
            continue
        spot, stake_now = float(pw.iloc[-1]), float(stn.iloc[-1])
        annual_usd = float(w.sum()) * year / len(w)
        if name == "Aerodrome":           # BEFORE: tokens at the Q0 simple mean price / the stake at the as-of date
            tok_before = annual_usd / float(pw.mean()) / stake_now
            basis = f"Q0 simple mean ${float(pw.mean()):,.4f}"
        else:                             # BEFORE: USDS x 365/28 / (stake x spot) — the token and $ columns were one
            tok_before = float(w.sum()) * 365.0 / int(spec["days"]) / (stake_now * spot)
            basis = f"spot ${spot:,.4f}"
        usd_before = annual_usd / (stake_now * spot)
        price_only = new["tokens"] * year / new["days"] / stake_now
        print(f"    BEFORE  token yield {tok_before:.2%} ({basis}, stake {stake_now:,.0f} at {stn.index[-1].date()}); "
              f"dollar yield {usd_before:.2%} (${annual_usd:,.0f}/yr / stake x spot ${spot:,.4f})")
        print(f"    STEP 1  price basis -> payment-day (payment-weighted ${new['p_eff']:,.4f}), same stake: {price_only:.2%}")
        print(f"    AFTER   token yield = dollar yield {new['value']:.2%} — {new['how']}")
        print(f"    TODAY'S PRICE APR (labelled second figure): {annual_usd / (stake_now * spot):.2%}")
    print("\n  PASTE BACK the whole output: these are the before/after figures per project, from your store.")


def plume_supply_read():
    """PLUME in_circ "no figure" (Jake's run 2026-10-08): every step the run takes for circulating_supply_first_party
    (sources.yaml, supply.plume.org/supply), in order, so the step that drops it is named — robots.txt, the back-off
    file, the tier 3 cache, the GET itself (status, content type, the first bytes), the json_path, and then what
    metrics.db, run_log and gap_report hold for it. Not reproducible from the build environment (host unreachable).
    Reads only."""
    import sqlite3                                         # noqa: PLC0415
    from fetch import scrape as sc                         # noqa: PLC0415
    head("PLUME — circulating_supply_first_party (supply.plume.org) step by step")
    e = next((x for x in sc.load_registry() if x.get("project") == "Plume"
              and x.get("metric") == "circulating_supply_first_party"), None)
    if e is None:
        print("  no sources.yaml entry for Plume circulating_supply_first_party")
        return
    print(f"  entry_ready: {sc.entry_ready(e)}")
    print(f"  robots: {sc.robots_verdict(e['url'])}")
    print(f"  back-off: {sc._Backoff().waiting(e) or 'not backed off'}")
    print(f"  tier 3 cache: {sc.cache_read(e)}")
    try:
        r = requests.get(e["url"], headers={"User-Agent": sc.USER_AGENT}, timeout=(10, 30))
        print(f"  GET -> HTTP {r.status_code}, {r.headers.get('content-type')}, {len(r.content)} bytes: "
              f"{r.text[:160]!r}")
    except Exception as ex:  # noqa: BLE001
        print(f"  GET failed — {type(ex).__name__}: {str(ex)[:160]}")
    try:
        print(f"  fetch_json (the run's own read): {sc.fetch_json(e)}")
    except Exception as ex:  # noqa: BLE001
        print(f"  fetch_json raised — {type(ex).__name__}: {str(ex)[:160]}")
    try:
        con = sqlite3.connect("metrics.db")
        q = ("SELECT date, value, source FROM metrics WHERE project='Plume' AND metric='circulating_supply_first_party' "
             "ORDER BY date DESC LIMIT 5")
        print(f"  metrics.db rows: {con.execute(q).fetchall() or 'NONE'}")
        q = ("SELECT ts, status, message FROM run_log WHERE project='Plume' AND message LIKE "
             "'%circulating_supply_first_party%' ORDER BY ts DESC LIMIT 3")
        for row in con.execute(q).fetchall():
            print(f"  run_log: {row[0]} {row[1]} — {str(row[2])[:200]}")
        q = ("SELECT ts, reason FROM gap_report WHERE project='Plume' AND metric='circulating_supply_first_party' "
             "ORDER BY ts DESC LIMIT 3")
        for row in con.execute(q).fetchall():
            print(f"  gap_report: {row[0]} — {str(row[1])[:200]}")
        q = ("SELECT ts, reason, action, value FROM review_queue WHERE project='Plume' AND "
             "metric='circulating_supply_first_party' ORDER BY ts DESC LIMIT 3")
        for row in con.execute(q).fetchall():
            print(f"  review_queue: {row}")
    except Exception as ex:  # noqa: BLE001
        print(f"  metrics.db unreadable — {ex}")
    print("  PASTE BACK the lines: the first step that says no (robots, back-off, HTTP status, json_path, or rows "
          "rejected) is the cause; a stored row with no figure on the tab points at the read-time side instead.")


SKY_FARMS = {"SKY-rewards farm": "0xB44C2Fb4181D7Cb06bdFf34A46FdFe4a259B40Fc",
             "USDS-rewards farm": "0x38E4254bD82ED5Ee97CD1C4278FAae748d998865"}
SKY_FARM_READINGS = {"SKY-rewards farm": 0.0658, "USDS-rewards farm": 0.0461}      # Jake's readings, 2026-10-07
SKY_TOKEN = "0x56072C95FAA701256059aa122697B133aDEd9279"      # SKY (developers.skyeco.com key-info; config Sky token)
SKY_LSSKY = "0xf9A9cfD3229E985B91F99Bc866d42938044FFa1C"      # lsSKY, 1:1 SKY (config Sky lssky)


def sky_farm_rates():
    """Sky farm APYs ON-CHAIN (sign-off round): each StakingRewards farm's rewardRate() x 31,536,000 / totalSupply(),
    with rewardsToken() / stakingToken() priced from DefiLlama where they differ (USDS paid on lsSKY staked), and
    periodFinish() — a finished period pays nothing. Beside Block Analitica's apy as stored (raw, so its unit is read:
    a fraction ~0.05 vs a percent ~5) and Jake's readings of info.skyeco.com (6.58% / 4.61%). Reads only."""
    import sqlite3                                         # noqa: PLC0415
    import time as _t                                      # noqa: PLC0415
    head("SKY — farm rates from the farms' own state vs Block Analitica's apy vs Jake's readings")
    ba = {}
    try:
        con = sqlite3.connect("metrics.db")
        for m in ("sky_farm_apy_ba", "usds_farm_apy_ba"):
            r = con.execute("SELECT date, value FROM metrics WHERE project='Sky' AND metric=? ORDER BY date DESC "
                            "LIMIT 1", (m,)).fetchone()
            ba[m] = r
    except Exception as e:  # noqa: BLE001
        print(f"  metrics.db unreadable — {e}")
    for (label, farm), bam in zip(SKY_FARMS.items(), ("sky_farm_apy_ba", "usds_farm_apy_ba")):
        rate = _uint(farm, _selx("rewardRate()"), "ethereum")
        supply = _uint(farm, _selx("totalSupply()"), "ethereum")
        finish = _uint(farm, _selx("periodFinish()"), "ethereum")
        rt = eth_call(farm, _selx("rewardsToken()"))[0]
        stt = eth_call(farm, _selx("stakingToken()"))[0]
        rt = ("0x" + rt[-40:]) if rt else None
        stt = ("0x" + stt[-40:]) if stt else None
        if not rate or not supply:
            print(f"  {label} {farm}: rewardRate {rate}, totalSupply {supply} — unreadable")
            continue
        live = finish and finish > _t.time()
        apr_tok = rate * 31_536_000 / supply                 # reward tokens per staked token per year (18 dp both)
        px = {}
        try:
            keys = ",".join(f"ethereum:{a}" for a in (rt, stt) if a)
            j = requests.get(f"https://coins.llama.fi/prices/current/{keys}", headers=_ua(), timeout=TIMEOUT).json()
            px = {k.split(":", 1)[1].lower(): float(v["price"]) for k, v in (j.get("coins") or {}).items()}
        except Exception as e:  # noqa: BLE001
            print(f"    DefiLlama coins unreachable — {type(e).__name__}")
        p_r, p_s = px.get((rt or "").lower()), px.get((stt or "").lower())
        # lsSKY IS 1:1 SKY (Jake's run 2026-10-08 11:27: the USDS farm read 0.40% because DefiLlama has no lsSKY price
        # and USDS/s was divided by SKY TOKENS): price the staked lsSKY at SKY
        if p_s is None and stt and stt.lower() == SKY_LSSKY.lower():
            try:
                j = requests.get(f"https://coins.llama.fi/prices/current/ethereum:{SKY_TOKEN}", headers=_ua(),
                                 timeout=TIMEOUT).json()
                p_s = float(next(iter((j.get("coins") or {}).values()))["price"])
                print(f"    lsSKY priced at SKY ${p_s} (lsSKY is 1:1 SKY)")
            except Exception as e:  # noqa: BLE001
                print(f"    SKY price unreachable — {type(e).__name__}")
        apr = apr_tok * p_r / p_s if (p_r and p_s and rt and stt and rt.lower() != stt.lower()) else apr_tok
        print(f"  {label} {farm}: rewardRate {rate / 1e18:,.4f}/s, staked {supply / 1e18:,.0f}, period "
              f"{'LIVE' if live else 'FINISHED'} (ends {_t.strftime('%Y-%m-%d', _t.gmtime(finish or 0))})")
        print(f"    reward {rt} (${p_r}), staked {stt} (${p_s}) -> on-chain APR {apr:.2%}"
              + ("" if live else " (period finished: pays 0 now)"))
        r = ba.get(bam)
        print(f"    Block Analitica {bam}: {r[1] if r else 'not stored'} ({r[0] if r else ''}) — raw, unit as stored; "
              f"Jake's info.skyeco.com reading {SKY_FARM_READINGS[label]:.2%}")
    print("  PASTE BACK the three per farm: the on-chain APR is the reference the Block Analitica unit and Jake's "
          "readings are set against.")


# ===== ISSUER-WALLET AUDIT (Jake 2026-10-12, before any switch): ONE RULE, ALL 15 PORTFOLIO PROJECTS. =====
# Tokens held by issuer-side entities (foundation, DAO / protocol treasury, company / labs, association, undistributed
# ecosystem / rewards reserves) are not circulating; transfers out of them count as unlock dilution. REPORT ONLY —
# nothing is switched until Jake signs off.
_ISSUER_UNVESTED_WHO = ("team", "investor", "core-contributor", "contributor")
_ISSUER_UNVESTED_HOW = ("unlocking", "unvested", "vesting", "custodian origin")
_ISSUER_LEGACY = ("converter", "migrator", "unconverted")
_ISSUER_OTHER = ("public sale",)


def issuer_category(key: str, spec: dict, metric: str) -> str:
    """burned / pre-minted for an unconverted legacy token / team-investor unvested (out by our convention) /
    issuer-side / other (Jake's call) — from the wallet's own config label."""
    text = f"{spec.get('purpose') or key}".lower()
    if metric == "burn_address_balance" or "burn" in spec.get("kind", ""):
        return "burned"
    if any(w in text for w in _ISSUER_LEGACY):
        return "pre-minted for unconverted legacy"
    if any(w in text for w in _ISSUER_OTHER):
        return "other — Jake's call"
    # UNVESTED TEAM / INVESTOR only where the label says both WHO and HOW ("Team (multi-year unlocking)"); a treasury
    # vesting contract or an ecosystem wallet is issuer-side
    if any(w in text for w in _ISSUER_UNVESTED_WHO) and any(w in text for w in _ISSUER_UNVESTED_HOW):
        return "team/investor unvested (convention)"
    return "issuer-side"


def _issuer_wallets(p: dict) -> list[dict]:
    """Every wallet the project's on-chain circulating set subtracts (or that is a non-circulating holding), with its
    label, category and source."""
    import config                                          # noqa: PLC0415
    from fetch.chain import KIND_METRIC                    # noqa: PLC0415
    spec = config.circulating_onchain(p["name"]) or {}
    sub = set(spec.get("subtract") or ())
    # THE PROJECT'S TOKEN on each chain: the contract keyed "token" / "token_<chain>" (never a share token such as
    # sETHFI that is also an erc20_total_supply read)
    toks = {}
    for k, c in (p.get("contracts") or {}).items():
        if (k == "token" or k == f"token_{c['chain']}") and c["chain"] not in toks:
            toks[c["chain"]] = c["address"]
    legacy = (p.get("contracts") or {}).get("token_legacy")
    out = []
    for k, c in (p.get("contracts") or {}).items():
        m = c.get("metric_override") or KIND_METRIC.get(c["kind"])
        if not (m in sub or str(m or "").startswith(("noncirc", "treasury_holding"))):
            continue
        tok = legacy["address"] if (k.endswith("_legacy") and legacy) else (
            toks.get(c["chain"]) or ((p.get("contracts") or {}).get(f"token_{c['chain']}") or {}).get("address"))
        out.append({"key": k, "chain": c["chain"], "address": c.get("address", ""), "metric": m,
                    "label": (c.get("purpose") or c.get("note") or k)[:110],
                    "source": c.get("source_url") or c.get("provenance") or "config", "token": tok,
                    "category": issuer_category(k, c, m), "subtracted_now": m in sub})
    return out


def _hl_wallet(addr: str) -> float | None:
    url = "https://api.hyperliquid.xyz/info"
    try:
        spot = requests.post(url, json={"type": "spotClearinghouseState", "user": addr}, timeout=TIMEOUT).json()
        held = sum(float(b.get("total") or 0) for b in spot.get("balances") or [] if b.get("coin") == "HYPE")
        dele = requests.post(url, json={"type": "delegatorSummary", "user": addr}, timeout=TIMEOUT).json()
        return held + float(dele.get("delegated") or 0) + float(dele.get("totalPendingWithdrawal") or 0)
    except Exception:  # noqa: BLE001
        return None


def _near_account(acc: str) -> float | None:
    try:
        j = rpc(NEAR_RPC_LIVE[0], "query", {"request_type": "view_account", "account_id": acc, "finality": "final"})
        r = j.get("result") or {}
        return (int(r["amount"]) + int(r.get("locked") or 0)) / 1e24 if r else None
    except Exception:  # noqa: BLE001
        return None


def diagnose_net_holder_yield():
    """CP NET HOLDER YIELD n/a WHILE HOLDER VALUE IS OK — WHICH OUTFLOW LEG STARVES IT (Jake's run on 3500042, item 24).
    Reads metrics.db only, runs the build's own aggregation for every project with a holder value yield and prints,
    per outflow category: the category's legs (config.OUTFLOW_CATEGORIES), each leg's stored rows (count, first, last,
    rows inside Q0) and any read-time block on it, then the outflow row's Data status, Q0 and note. Changes nothing."""
    import pandas as pd                                    # noqa: PLC0415
    import build_workbook as bw                            # noqa: PLC0415
    import config                                          # noqa: PLC0415
    import store as store_mod                              # noqa: PLC0415
    head("NET HOLDER YIELD INPUTS — every outflow leg per project (store only)")
    st = store_mod.Store(store_mod.DB_PATH)
    try:
        long = st.load_long()
    finally:
        st.close()
    asof = pd.Timestamp.now("UTC").tz_localize(None).normalize()
    q0_lo = asof - pd.Timedelta(days=int(bw.GLOBALS["period_days"]))
    names = [n for n in config.OUTFLOW_CATEGORIES if n in config.PROJECT_BY_NAME]
    prev_scope = bw._SCOPE
    bw._SCOPE = [config.PROJECT_BY_NAME[n] for n in names]
    try:
        data = bw.aggregate(long[long["project"].isin(names)], pd.DataFrame(), asof)
    finally:
        bw._SCOPE = prev_scope              # never leave the build narrowed (a later build in the same process)
    for n in names:
        print(f"\n  {n}")
        for c in config.OUTFLOW_CATEGORY_NAMES:
            legs = config.outflow_metrics(n, c)
            if not legs:
                continue
            row = data[(data.project == n) & (data.metric == f"outflow_{c}_usd")]
            r = row.iloc[0] if len(row) else None
            print(f"    outflow ({c}) = {'+'.join(legs)}: "
                  + (f"status {r['status']} · q0 {r['q0']} · covered {r['q0_covered_days']} · note {str(r['note'])[:300]}"
                     if r is not None else "no Data row"))
            for m in legs:
                g = bw._LAST_GROUPS.get((n, m))
                blk = bw._VIEW_BLOCKS.get((n, m))
                if g is None or g.empty:
                    print(f"      {m}: NO ROWS after the read-time views" + (f" — {blk}" if blk else ""))
                    continue
                dts = pd.to_datetime(g["date"])
                print(f"      {m}: {len(g)} row(s) {dts.min():%Y-%m-%d}..{dts.max():%Y-%m-%d}, "
                      f"{int(((dts > q0_lo) & (dts <= asof)).sum())} in Q0" + (f" — {blk}" if blk else ""))


def diagnose_geodnet_burn():
    """GEODNET'S A4 GROSS BURN n/a — WHICH CASE, AND THE FIX (Jake's overnight review of ab5f2a9, item 19). Reads
    metrics.db only (no network), runs the build's own aggregation for GEODNET and prints, for gross_burn_tokens and
    burn_address_balance: the Data status and note (the withholding reason, verbatim), the stored rows by measuring
    point (count, first, last), the largest single flow rows against the cumulative, the flow-vs-stock telescoping, and
    then the ONE next command for the case found. Changes nothing."""
    import pandas as pd                                    # noqa: PLC0415
    import build_workbook as bw                            # noqa: PLC0415
    import config                                          # noqa: PLC0415
    import store as store_mod                              # noqa: PLC0415
    from fetch.base import _measuring_point                # noqa: PLC0415
    head("GEODNET BURN DIAGNOSIS — why A4's gross burn is n/a while A3 reads the same burn (store only)")
    st = store_mod.Store(store_mod.DB_PATH)
    try:
        long = st.load_long()
    finally:
        st.close()
    long = long[long["project"] == "GEODNET"]
    if long.empty:
        print("  no GEODNET rows in metrics.db")
        return
    prev_scope = bw._SCOPE
    bw._SCOPE = [config.PROJECT_BY_NAME["GEODNET"]]
    asof = pd.Timestamp.now("UTC").tz_localize(None).normalize()
    try:
        data = bw.aggregate(long, pd.DataFrame(), asof)
    finally:
        bw._SCOPE = prev_scope              # never leave the build narrowed (a later build in the same process)
    for m in ("gross_burn_tokens", "burn_address_balance", "actual_buyback_tokens"):
        row = data[data.metric == m]
        if row.empty:
            print(f"\n  {m}: no Data row")
            continue
        r = row.iloc[0]
        print(f"\n  {m}: status {r['status']} · q0 {r['q0']} · first {r['first_date']} · latest {r['latest_date']} · "
              f"{r['n_points']} point(s)")
        print(f"    note: {str(r['note'])[:900]}")
        g = bw._LAST_GROUPS.get(("GEODNET", m))
        if g is None or g.empty:
            continue
        mp = g["source"].astype(str).map(_measuring_point)
        for point, gg in g.groupby(mp):
            print(f"    point {point[:90]}: {len(gg)} row(s) {gg['date'].min():%Y-%m-%d}..{gg['date'].max():%Y-%m-%d}")
    flows = bw._LAST_GROUPS.get(("GEODNET", "gross_burn_tokens"))
    stock = bw._LAST_GROUPS.get(("GEODNET", "burn_address_balance"))
    if flows is not None and stock is not None and not flows.empty and not stock.empty:
        d = flows[flows["source"].astype(str).str.contains(":delta", na=False)].sort_values("value", ascending=False)
        cum = float(stock.sort_values("date")["value"].iloc[-1])
        print(f"\n  LARGEST DIFFERENCED FLOW ROWS against the latest cumulative {cum:,.0f} "
              f"(case 6 fires above {bw.IMPLAUSIBLE_DELTA_SHARE:.0%}):")
        for _, x in d.head(5).iterrows():
            print(f"    {x['date']:%Y-%m-%d} {float(x['value']):>16,.2f} ({float(x['value']) / cum:.2%})  {str(x['source'])[:90]}")
        s = stock.sort_values("date").drop_duplicates("date", keep="last").set_index("date")["value"].astype(float)
        falls = s[s.diff() < 0]
        gaps = s.index.to_series().diff().dt.days
        print(f"  STOCK: {len(s)} reading(s) {s.index.min():%Y-%m-%d}..{s.index.max():%Y-%m-%d}; falls {len(falls)}"
              + (f" (first {falls.index[0]:%Y-%m-%d})" if len(falls) else "") + f"; gaps > 1 day {(gaps > 1).sum()}")
        if len(d):
            lo, hi = d["date"].min(), d["date"].max()
            moved = float(s[s.index <= hi].iloc[-1] - s[s.index < lo].iloc[-1]) if (s.index < lo).any() else None
            print(f"  TELESCOPING {lo:%Y-%m-%d}..{hi:%Y-%m-%d}: flows {float(d['value'].sum()):,.2f} vs stock move "
                  + (f"{moved:,.2f} (residual {moved - float(d['value'].sum()):,.2f})" if moved is not None
                     else "n/a (no stock reading before the first flow)"))
            # WHERE THE RESIDUAL SITS (Jake's run on 3500042, item 20: 52,018,504.0020 recorded vs 52,118,504.0020 of
            # stock movement — exactly 100,000 short). Every pair of consecutive stock readings whose move the
            # differenced flows dated inside it do not match, with both readings' measuring points and any other flow
            # row dated there: the span, and so the day, of the missing burn.
            g = stock.sort_values("date").drop_duplicates("date", keep="last").set_index("date")
            pts = g["source"].astype(str).map(_measuring_point)
            other = flows[~flows["source"].astype(str).str.contains(":delta", na=False)]
            shown = 0
            print("  SPANS WHERE THE FLOWS DO NOT TELESCOPE (stock pair, move, flows dated in it):")
            for (d0, v0), (d1, v1) in zip(g["value"].astype(float).items(), list(g["value"].astype(float).items())[1:]):
                if d1 < lo or d0 > hi:
                    continue
                fl = float(d[(d["date"] > d0) & (d["date"] <= d1)]["value"].sum())
                if abs((v1 - v0) - fl) <= 1e-6:
                    continue
                shown += 1
                if shown > 10:
                    print("    … more spans; the first ten are above")
                    break
                o = other[(other["date"] > d0) & (other["date"] <= d1)]
                why = ("the measuring point CHANGED across it — rederive.py refuses this pair; the reading on "
                       f"{d1:%Y-%m-%d} is from {pts[d1][:60]!r}, the one before from {pts[d0][:60]!r}"
                       if pts[d0] != pts[d1] else
                       "the stock FELL across it" if v1 < v0 else
                       "no differenced flow covers it — rederive.py fills it" if fl == 0 else
                       "a differenced flow covers only part of it — rederive.py rebuilds it")
                print(f"    {d0:%Y-%m-%d}..{d1:%Y-%m-%d}: stock {v1 - v0:,.4f} vs flows {fl:,.4f} "
                      f"(missing {v1 - v0 - fl:,.4f}) — {why}"
                      + (f"; other flow rows here: {', '.join(f'{x.date:%Y-%m-%d} {x.value:,.2f} {str(x.source)[:50]}' for x in o.itertuples())}"
                         if len(o) else ""))
            if not shown:
                print("    none — every span telescopes; the residual is at the window's edge")
    st_ = str(data[data.metric == "gross_burn_tokens"].iloc[0]["status"]) if not data[
        data.metric == "gross_burn_tokens"].empty else ""
    fix = {
        "measuring_point_changed": "the stored legs are not the declared handover (see the points above): send this "
                                   "output — the fix is an orphan_cleanup.sql section removing the leg outside the "
                                   "declaration, or a declaration for it",
        "implausible_delta": "one flow row is most of the cumulative (above): it is a step between two measuring "
                             "points differenced as a burn — python rederive.py GEODNET gross_burn_tokens (preview), then "
                             "--apply rebuilds the flows from the stock and refuses that step",
        "unreconciled_flow": "the flows do not telescope to the stock: python rederive.py GEODNET gross_burn_tokens "
                             "(preview), then python rederive.py GEODNET gross_burn_tokens --apply",
        "out_of_bounds": "the stored stock is outside its declared bound (config GEODNET sanity): send this output",
        "blocked": "a read-time view blocked it (the note says which): send this output",
    }.get(st_, "status not withheld — the n/a comes from the A4 formula's own inputs: send this output and "
               "`python sanity.py`")
    print(f"\n  NEXT: {fix}")


def issuer_wallet_audit():
    """THE ISSUER-WALLET AUDIT (Jake 2026-10-12). Per project: every wallet on file, its live balance, label, category
    and label source; the total; the figure the ratios use; circulating UNDER THE RULE (total − burned − issuer-side −
    team/investor unvested − pre-minted legacy backing; 'other' listed for Jake); the % change; and whether the
    project's own published figure already excludes issuer holdings. Live reads (public RPCs, CoinGecko /coins/markets,
    Hyperliquid info, NEAR RPC). Changes nothing."""
    import config                                          # noqa: PLC0415
    head("ISSUER-WALLET AUDIT — one rule, the 15 portfolio projects (report only; nothing switched)")
    ids = ",".join(config.PROJECT_BY_NAME[n]["coingecko_id"] for n in config.CREDIBILITY_PROJECTS)
    import time as _t                                      # noqa: PLC0415
    cg = {}
    for attempt in range(4):
        try:
            got = requests.get("https://api.coingecko.com/api/v3/coins/markets",
                               params={"vs_currency": "usd", "ids": ids}, headers=_ua(), timeout=TIMEOUT).json()
            if isinstance(got, list):
                cg = {m["id"]: m for m in got}
                break
            print(f"  CoinGecko markets: {str(got)[:120]} — retrying in {20 * (attempt + 1)}s")
        except Exception as e:  # noqa: BLE001
            print(f"  CoinGecko markets unread ({type(e).__name__}) — retrying")
        _t.sleep(20 * (attempt + 1))
    if not cg:
        print("  CoinGecko markets unread — CoinGecko totals / figures n/a")
    rows = []
    for n in config.CREDIBILITY_PROJECTS:
        p = config.PROJECT_BY_NAME[n]
        m = cg.get(p["coingecko_id"]) or {}
        ws = _issuer_wallets(p)
        for w in ws:
            w["balance"] = (_bal(w["token"], w["address"], w["chain"]) / 1e18
                            if w["token"] and w["chain"] in ("ethereum", "base", "polygon", "arbitrum") else None)
        extra = []
        if n == "Hyperliquid":
            for rd in (p.get("node_api") or {}).get("extra_reads") or ():
                for x in rd.get("exclude_wallets") or ():
                    extra.append({"key": x.get("label", ""), "chain": "hypercore", "address": x["address"],
                                  "label": x.get("label", ""), "source": x.get("source", ""),
                                  "category": "issuer-side", "subtracted_now": True, "balance": _hl_wallet(x["address"])})
                for x in rd.get("unlock_wallets") or ():
                    extra.append({"key": x.get("label", ""), "chain": "hypercore", "address": x["address"],
                                  "label": x.get("label", ""), "source": x.get("source", ""),
                                  "category": "team/investor unvested (convention)", "subtracted_now": True,
                                  "balance": _hl_wallet(x["address"])})
        # ISSUER-SIDE LOCKS: the filing wallets' veNFT principal (managed deposits included) — Aerodrome's on-chain set
        # subtracts it as filing_managed_lock_tokens (config ve_managed_holdings)
        vmh = p.get("ve_managed_holdings")
        if vmh:
            got = aerodrome_foundation_locks(list(vmh["owners"]))
            for o, lab in vmh["owners"].items():
                b = None if got.get("error") else float((got.get("by_owner") or {}).get(o, 0.0))
                extra.append({"key": f"ve_locks_{lab}", "chain": "base", "address": o,
                              "label": f"{lab} — AERO locked in veNFTs (managed deposits included)",
                              "source": vmh.get("source", ""), "category": "issuer-side", "subtracted_now": True,
                              "balance": b})
        # LEGACY TOKEN BALANCES of every issuer-side wallet (Morpho: the legacy MORPHO not yet wrapped is backed by the
        # Wrapper's new MORPHO inside totalSupply, so an issuer's legacy balance is issuer-held supply)
        leg = (p.get("contracts") or {}).get("token_legacy")
        if leg:
            have = {w["address"].lower() for w in ws if w["key"].endswith("_legacy")}
            for w in list(ws):
                if w["chain"] == leg["chain"] and w["category"] == "issuer-side" and w["address"].lower() not in have:
                    have.add(w["address"].lower())
                    b = _bal(leg["address"], w["address"], leg["chain"])
                    if b:
                        extra.append({"key": w["key"] + "_legacy_balance", "chain": leg["chain"], "address": w["address"],
                                      "label": f"{w['label'][:70]} — its LEGACY token", "source": w["source"],
                                      "category": "issuer-side", "subtracted_now": False, "balance": b / 1e18})
        if n == "Near":
            for acc, why in (("lockup.near", "the lockup factory (NEAR's own circulating subtracts it)"),
                             ("contributors.near", "NEAR contributors' account (NEAR's own circulating subtracts it)")):
                extra.append({"key": acc, "chain": "near", "address": acc, "label": why,
                              "source": "near-public-lakehouse@76e0b2cd Aggregated Circulating Supply Pipeline.py "
                                        "L330-375", "category": "issuer-side", "subtracted_now": False,
                              "balance": _near_account(acc)})
        ws += extra
        # THE TOTAL: the token's own totalSupply() where it lives on one main chain (GROSS — burned tokens still in it,
        # so the burn wallets come off); else CoinGecko's, which NETS burns (the burn wallets are then not subtracted)
        main = next((c for k, c in (p.get("contracts") or {}).items() if k == "token"), None)
        total, basis = None, "CoinGecko (net of burns)"
        if main and main["chain"] in ("ethereum", "base", "polygon", "arbitrum"):
            ts = _uint(main["address"], "0x18160ddd", main["chain"])
            if ts is not None:
                total, basis = ts / 1e18, f"{main['chain']} totalSupply() (gross)"
        if total is None:
            total = m.get("total_supply")
        sums = {}
        for w in ws:
            if w.get("balance") is not None and not (w["category"] == "burned" and basis.startswith("CoinGecko")):
                sums[w["category"]] = sums.get(w["category"], 0.0) + w["balance"]
        out_rule = sum(v for k, v in sums.items() if not k.startswith("other"))
        unread = [w["key"] for w in ws if w.get("balance") is None
                  and not (w["category"] == "burned" and basis.startswith("CoinGecko"))]
        rule = (total - out_rule) if total and ws and not unread else None
        # THE FIGURE IN USE, and the rule's figure where the project's own figure is the base
        import build_workbook as bw                       # noqa: PLC0415
        chosen = bw.chosen_circulating_metric(p)
        current, cur_src = None, chosen
        if chosen == "circulating_supply_onchain" and total:
            sub_now = sum(w["balance"] for w in ws if w["subtracted_now"] and w.get("balance") is not None
                          and not (w["category"] == "burned" and basis.startswith("CoinGecko")))
            current, cur_src = total - sub_now, "our on-chain set (total − every wallet it subtracts), read live"
        elif chosen == "circulating_supply":
            current, cur_src = m.get("circulating_supply"), "CoinGecko circulating (live)"
        if n == "Hyperliquid":
            try:
                td = requests.post("https://api.hyperliquid.xyz/info", json={
                    "type": "tokenDetails", "tokenId": "0x0d01dc56dcaaca66ad901c959b4011ec"}, timeout=TIMEOUT).json()
                pub = float(td["circulatingSupply"])
                fg = sum(w["balance"] for w in ws if w["category"] == "issuer-side" and w.get("balance") is not None)
                current = rule = pub - fg
                cur_src = (f"tokenDetails.circulatingSupply {pub:,.0f} (already net of the team wallet, the burned "
                           f"Assistance Fund and zero addresses) − Foundation − Grants")
            except Exception as e:  # noqa: BLE001
                cur_src = f"tokenDetails unread ({type(e).__name__})"
        if n == "Near":
            blk = (rpc(NEAR_RPC_LIVE[0], "block", {"finality": "final"}).get("result") or {}).get("header") or {}
            tot = int(blk.get("total_supply") or 0) / 1e24
            locked = 2_058_522.0       # the stored first weekly read (manual_overrides.csv, 2026-10-11)
            if tot:
                total, basis = tot, "block header total_supply"
                current = tot - locked
                cur_src = "total − lockups LOCKED (2,058,522, the stored weekly read) — Jake's rule"
                rule = current - sum(w["balance"] for w in ws if w.get("balance") is not None)
        if n == "Plume":
            try:
                current = float(requests.get("https://supply.plume.org/supply", headers=_ua(), timeout=TIMEOUT)
                                .json()["result"])
                cur_src = "supply.plume.org result (Plume's own; method not published)"
            except Exception as e:  # noqa: BLE001
                cur_src = f"supply.plume.org unread ({type(e).__name__})"
        if n == "Aethir":
            current, cur_src = m.get("circulating_supply"), ("Aethir's dashboard figure is not read by this probe; "
                                                            "CoinGecko's shown (it relays Aethir's schedule)")
        chg = (rule / current - 1) if rule and current else None
        own = config.CIRCULATING_POLICY.get(n, {}).get("definition", "")
        print(f"    FIGURE IN USE {current or 0:,.0f} — {cur_src}")
        print(f"    UNDER THE RULE {rule:,.0f} ({chg:+.2%})" if rule and chg is not None else
              "    UNDER THE RULE n/a — " + ("no issuer-side wallet on file" if not ws else "see above"))
        print(f"    project's own definition: {own[:160]}")
        rows.append({"project": n, "wallets": ws, "total": total, "total_basis": basis, "current": current,
                     "current_source": cur_src, "change": chg, "coingecko_circ": m.get("circulating_supply"),
                     "rule": rule, "sums": sums, "unread": unread, "own_definition": own})
        print(f"\n  {n}: {len(ws)} wallet(s) on file; total {total or 0:,.0f} ({basis}); CoinGecko circulating "
              f"{m.get('circulating_supply') or 0:,.0f}")
        for w in ws:
            b = w.get("balance")
            print(f"    {w['chain']:9} {w['address'][:14]:14} {('%18s' % f'{b:,.0f}') if b is not None else 'UNREAD':>18}  "
                  f"{w['category'][:34]:34} {'(subtracted now)' if w['subtracted_now'] else '(NOT subtracted)':17} "
                  f"{w['label'][:60]}  [{str(w['source'])[:70]}]")
        print("    " + "; ".join(f"{k} {v:,.0f}" for k, v in sums.items())
              + (f"  ->  UNDER THE RULE {rule:,.0f}" if rule is not None else
                 f"  ->  rule n/a ({'unread: ' + ', '.join(unread) if unread else 'no wallet / no total'})"))
    print("\n  PASTE BACK the per-project lines. Nothing was changed.")
    return rows


def _portfolio_projects():
    import config as _cfg                                 # noqa: PLC0415
    held, _unknown = _cfg.read_portfolio(_cfg.PORTFOLIO_FILE)
    names = [n for n in held if n in _cfg.PROJECT_BY_NAME] or [p["name"] for p in _cfg.PROJECTS]
    return [_cfg.PROJECT_BY_NAME[n] for n in names]


STALE_DAILY_ALLOWED_DAYS = 2      # a daily series' newest row may be yesterday's (UTC) — older is stale


def stale_series():
    """ROUND G4 item 5 (Jake 2026-10-18): every series of the portfolio projects whose newest stored row is older than
    its cadence allows (config.series_granularity / stale_after_days; a daily series may lag
    STALE_DAILY_ALLOWED_DAYS), with the last row's date, the expected date, its age, and whether the missing days can
    be backfilled from the source or are lost (history_gaps.fix_for). Flags the case that hid Aerodrome's circulating
    for a week: a series MARKED READ TODAY (daily-checks.json) with no row today. Reads metrics.db; changes nothing."""
    import json as _json                                  # noqa: PLC0415
    import sqlite3                                        # noqa: PLC0415
    import pandas as pd                                   # noqa: PLC0415
    import config as _cfg                                 # noqa: PLC0415
    import history_gaps as hg                             # noqa: PLC0415
    import store as _store                                # noqa: PLC0415
    from fetch.logcache import DailyChecks                # noqa: PLC0415
    head("STALE SERIES — the newest stored row against each series' cadence (portfolio projects)")
    db = _store.DB_PATH
    if not os.path.exists(db):
        print(f"  no store at {db} — nothing to audit")
        return 0
    con = sqlite3.connect(str(db))
    rows = con.execute("SELECT project, metric, MIN(date), MAX(date), COUNT(*) FROM metrics GROUP BY project, metric") \
        .fetchall()
    last_src = {(p_, m_): s_ for p_, m_, s_ in con.execute(
        "SELECT m.project, m.metric, m.source FROM metrics m JOIN (SELECT project, metric, MAX(date) d FROM metrics "
        "GROUP BY project, metric) x ON m.project = x.project AND m.metric = x.metric AND m.date = x.d")}
    try:
        marks = _json.loads(DailyChecks().f.read_text())
    except (OSError, ValueError):
        marks = {}
    today = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    by = {(p_, m_): (f, l, n) for p_, m_, f, l, n in rows}
    n_stale = n_marked = 0
    explained = []
    for p in _portfolio_projects():
        name = p["name"]
        stale = []
        for m in sorted(_cfg.metrics_for_project(p)):
            if (name, m) not in by:
                continue
            first, last, n = by[(name, m)]
            gran = _cfg.series_granularity(name, m)
            allowed = _cfg.stale_after_days(name, m, STALE_DAILY_ALLOWED_DAYS)
            # AGED FROM THE PERIOD'S END (Round G7 item 3): GEODNET's monthly feed rows on the 1st and Aethir's weekly labels
            # on the week's first day read falsely stale when aged from the label
            age = (today - _cfg.period_end(name, m, str(last)[:10])).days
            marked = [k for k, v in marks.items() if str(v) == str(today.date()) and k.split(":")[1:3] == [name, m]]
            # A MARK IS WRONG ONLY PAST ITS SOURCE'S OWN NEWEST DAY (Round G5 item 4: the 13 business series "marked
            # read today with no row today" held 10-17 on 10-19 — fetch.business.last_complete() stores through the day
            # before yesterday by design, an aggregator's yesterday being partial). A daily flow's newest is yesterday.
            lag = max((MARK_EXPECTED_LAG_DAYS.get(k.split(":")[0], 1) for k in marked), default=1)
            marked = [k for k in marked if age > lag]
            # A MONTHLY SOURCE SERVES THE LAST COMPLETE MONTH (Round G7 item 7: Sky net_revenue_msc_usd, 09-30 read on
            # 10-19, was "marked read today with an older row" — Soter publishes sky_total/<month>/summary.md after the
            # month closes, so September is the newest it serves): the mark is wrong only before that month's end
            if gran == "monthly" and _cfg.period_end(name, m, str(last)[:10]) >= today.replace(day=1) - pd.Timedelta(days=1):
                marked = []
            if age <= allowed and not marked:
                continue
            # NOT EVERY OLD SERIES IS STALE (Round G5 item 4, Jake's g4b_stale.txt): a series CLOSED in config, a route
            # RETIRED by declaration, a READ-TIME VIEW the workbook builds from fresher inputs, or a read REJECTED by its
            # bound each says so instead of offering a backfill that cannot help
            why_not = _not_stale(_cfg, con, name, m, str(last)[:10])
            if why_not:
                explained.append((name, m, str(last)[:10], why_not))
                continue
            reason, fix, cost, _cmd = hg.fix_for(p, m, {"source": last_src.get((name, m)), "first_date": first})
            lost = reason.startswith("FORWARD-ONLY") or "current snapshot" in reason
            stale.append((m, str(last)[:10], str((today - pd.Timedelta(days=allowed)).date()), age, gran, lost, fix,
                          marked))
        # A SERIES WITH STORED ROWS THAT NO LONGER APPLIES (Round G7 item 7: Maple locked_tokens, last row 10-07, was simply
        # absent here): listed with its N/A reason instead of silently skipped
        own = set(_cfg.metrics_for_project(p))
        for (pn, m), (f, l, n) in by.items():
            if pn == name and m not in own and _cfg.not_applicable_reason(name, m):
                explained.append((name, m, str(l)[:10], "N/A FOR THIS PROJECT (no longer read): "
                                  + _cfg.not_applicable_reason(name, m)))
        if not stale:
            continue
        print(f"\n  {name}: {len(stale)} stale series")
        for m, last, exp, age, gran, lost, fix, marked in stale:
            n_stale += 1
            n_marked += bool(marked)
            print(f"    {m:<44} last {last}  expected >= {exp}  ({age} day(s) old, {gran})  "
                  + ("LOST: the source keeps no history" if lost else f"BACKFILL: {fix[:110]}")
                  + (f"  !! MARKED READ TODAY ({', '.join(marked)}) BUT ITS NEWEST ROW IS OLDER THAN THE SOURCE SERVES"
                     if marked else ""))
    if explained:
        print(f"\n  NOT STALE ({len(explained)}) — closed, retired, a view, or rejected by its bound:")
        for name, m, last, why in explained:
            print(f"    {name:<14} {m:<40} last {last}  {why[:220]}")
    print(f"\n  {n_stale} stale series across the portfolio; {n_marked} marked 'read today' with a row older than its "
          f"source's newest day.")
    print("  PASTE BACK the lines above.")
    return 0


# the newest day a source's daily read stores, in days before today (G5 item 4): fetch.business.last_complete
MARK_EXPECTED_LAG_DAYS = {"business": 2}


# G4 item 7 (Jake 2026-10-18): the whole-workbook pass reads the CSV the build writes beside the workbook
G4_FIRST = ("Aethir", "Pendle", "Aerodrome", "Hyperliquid")
# an N/A whose reason is one of these is a MISSING ROUTE (nothing stored, an empty registry stub, a series not read),
# not a column that does not apply — G4 7e
from coverage_audit import NA_MISSING_ROUTE_SIGNS  # noqa: E402 — one list for the check and the MISSING status


def _coverage_csv():
    from pathlib import Path as _P                        # noqa: PLC0415
    p = _P(os.environ.get("TOKEN_METRICS_COVERAGE_CSV", "") or _P(__file__).resolve().parent / "coverage_audit.csv")
    return p if p.exists() else None


def _norm_reason(text: str) -> str:
    import re as _re                                      # noqa: PLC0415
    t = _re.sub(r"\d[\d,.]*", "#", str(text or "").strip())
    return t[:110]


def na_reasons():
    """ROUND G4 item 7e: the N/A BY DESIGN cells of the last build (coverage_audit.csv beside the workbook) counted by
    reason, per project, beside the project's value count — and each reason that is really a MISSING ROUTE
    (NA_MISSING_ROUTE_SIGNS: nothing stored, an empty stub, a series not read) flagged, with its total. Reads the CSV;
    changes nothing."""
    import csv as _csv                                    # noqa: PLC0415
    from collections import Counter, defaultdict          # noqa: PLC0415
    head("N/A REASONS — by count per project; MISSING ROUTE flags the N/A that is not by design (last build)")
    path = _coverage_csv()
    if path is None:
        print("  no coverage_audit.csv beside the workbook — build the workbook first (token_metrics.py --build-only)")
        return 0
    na, values = defaultdict(Counter), Counter()
    with open(path, encoding="utf-8") as f:
        for r in _csv.DictReader(f):
            p = r.get("Project") or ""
            if p in ("", "(all)"):
                continue
            if r.get("Status") in ("N/A BY DESIGN", "MISSING"):           # MISSING since G5 item 5g
                na[p][_norm_reason(r.get("Reason / route / error"))] += 1
            elif r.get("Status") in ("VERIFIED", "LIVE-UNVERIFIED", "CHECK", "BROKEN"):
                values[p] += 1
    order = [p for p in G4_FIRST if p in na] + sorted(p for p in na if p not in G4_FIRST)
    flagged_all = 0
    for p in order:
        tot = sum(na[p].values())
        missing = sum(n for why, n in na[p].items() if any(k in why.lower() for k in NA_MISSING_ROUTE_SIGNS))
        flagged_all += missing
        print(f"  {p}: {tot} N/A vs {values[p]} value(s){' — N/A EXCEEDS VALUES' if tot > values[p] else ''}; "
              f"{missing} of them a MISSING ROUTE")
        for why, n in na[p].most_common():
            mark = "  << MISSING ROUTE" if any(k in why.lower() for k in NA_MISSING_ROUTE_SIGNS) else ""
            print(f"      {n:4d}  {why}{mark}")
    print(f"  TOTAL: {sum(sum(c.values()) for c in na.values())} N/A; {flagged_all} flagged MISSING ROUTE")
    return 0


def missing_triage():
    """ROUND G8 item 2 (Jake 2026-10-20; G7 item 9): every MISSING cell of the last build (coverage_audit.csv) by CLASS
    with its evidence — A no such flow · B accepted limit · C needs history (valid-from date) · D route not filled · E no
    source (coverage_audit.missing_class) — the counts by class per project, then each cell, and the populated /
    applicable count. Reads the CSV; changes nothing."""
    import csv as _csv                                    # noqa: PLC0415
    import re as _re                                      # noqa: PLC0415
    from collections import defaultdict                   # noqa: PLC0415
    import coverage_audit as _ca                          # noqa: PLC0415
    head("MISSING TRIAGE — every MISSING cell by cause (last build)")
    path = _coverage_csv()
    if path is None:
        print("  no coverage_audit.csv beside the workbook — build the workbook first (token_metrics.py --build-only)")
        return 0
    by = defaultdict(lambda: defaultdict(list))
    held, appl = defaultdict(int), defaultdict(int)
    with open(path, encoding="utf-8") as f:
        for r in _csv.DictReader(f):
            p, st = r.get("Project") or "", r.get("Status") or ""
            if p in ("", "(all)"):
                continue
            if st not in ("N/A BY DESIGN", ""):
                appl[p] += 1
            if st in ("VERIFIED", "VERIFIED (derived)", "LIVE-UNVERIFIED", "CHECK", "BROKEN"):
                held[p] += 1
            why = r.get("Reason / route / error") or ""
            if st == "MISSING":
                m = _re.match(r"MISSING \[([^\]]+)\]", why)
                by[m.group(1) if m else _ca.missing_cause(why)][p].append(f"{r.get('Tab')} | {r.get('Column')}: {why}")
            elif st == "N/A BY DESIGN" and why.startswith("N/A BY DESIGN — accepted limit"):     # resolved as B
                by[_ca.MISSING_CLASSES[1]][p].append(f"{r.get('Tab')} | {r.get('Column')}: {why}")
            # G10 2c: a "0 — no such flow" cell shows 0 with its citation and counts as N/A — never listed here
    projects = sorted({p for rows_ in by.values() for p in rows_})
    print("  COUNTS BY CLASS PER PROJECT:")
    print("    " + f"{'project':<16}" + "".join(f"{c[0]:>5}" for c in _ca.MISSING_CLASSES) + "  total")
    for p in projects:
        cnt = [len((by.get(c) or {}).get(p) or ()) for c in _ca.MISSING_CLASSES]
        print("    " + f"{p:<16}" + "".join(f"{x:>5}" for x in cnt) + f"  {sum(cnt):>5}")
    for cause in _ca.MISSING_CAUSES:
        rows = by.get(cause) or {}
        print(f"\n  {cause}: {sum(len(v) for v in rows.values())}"
              + {"A": "  — should be none: a no-such-flow cell shows 0 with its source", "B": "  — N/A BY DESIGN, cited",
                 "C": "  — valid from the date on each line", "D": "  — ours: route exists, fix or run the named seed",
                 "E": "  — for Jake: no source; what would fill it is on each line"}.get(cause[0], ""))
        for p in sorted(rows):
            print(f"    {p} ({len(rows[p])})")
            for line in rows[p][:40]:
                print(f"      {line[:230]}")
    print("\n  POPULATED / APPLICABLE per project:")
    for p in sorted(appl):
        print(f"    {p:<16} {held[p]}/{appl[p]} = {held[p] / appl[p]:.0%}")
    print("  PASTE BACK the lines above.")
    return 0


_WIN_FROM = {"now": (30, 0), "m1": (60, 30), "q0": (90, 0), "q1": (180, 90), "q2": (270, 180), "q3": (360, 270),
             "q4": (450, 360), "y1": (365, 0)}


_DECLARED_NA = __import__("re").compile(
    r"ratio over zero|not applicable|Destination effect|no share of|no published|fixed supply|(?-i:MODELLED)|SERIES BREAK|"
    r"measuring_point_changed|nothing to backfill|this line applies only|declared in config|no such flow|"
    r"included in line|pre-minted|no issuance", __import__("re").I)


def _concept_keys(project: str, metric: str, stored: set) -> list[tuple[str, str]]:
    """(key, why) of the stored metrics of `project` that are the same CONCEPT as `metric`: the measured basis a derived
    input stands for (issuance_basis, emissions_from_metric, REVENUE_FROM_FEES, a defillama_metric_as rename), and a
    renamed / project-suffixed key (the same stem)."""
    import re as _re                                      # noqa: PLC0415
    import config                                         # noqa: PLC0415
    p = config.PROJECT_BY_NAME.get(project) or {}
    out = []

    def add(k, why):
        if k and k != metric and k in stored and k not in [x for x, _ in out]:
            out.append((k, why))
    if metric in ("gross_issuance_tokens", "emissions_tokens"):
        add(config.issuance_basis(project), "the declared issuance basis (config.issuance_basis)")
    em = p.get("emissions_from_metric")
    if metric == "emissions_tokens" and em:
        for k in (em if isinstance(em, (list, tuple)) else (em,)):
            add(k, "emissions_from_metric")
    if metric == "emissions_tokens" and (config.emissions_model(project) or {}).get("model") == "minted":
        add("gross_issuance_tokens", "emissions_model 'minted': the emissions are the measured mint")
    rf = getattr(config, "REVENUE_FROM_FEES", {}).get(project)
    if rf and metric == rf["revenue"]:
        add(rf["fees"], "REVENUE_FROM_FEES")
    for a, b in (p.get("defillama_metric_as") or {}).items():
        if metric == a:
            add(b, "defillama_metric_as (renamed)")
        if metric == b:
            add(a, "defillama_metric_as (renamed)")
    # a renamed or project-suffixed key (X stored as X_<suffix>). Never the other way (a chain LEG X_<chain> is not
    # its sum X), never a cross-check against the series it checks (*_dashboard), and never a different basis of the
    # same stem (the TVL at constant prices takes the price moves out of the TVL)
    stem = _re.sub(r"_(tokens|usd|eth)$", "", metric)
    if metric.endswith(_OTHER_BASIS_SUFFIXES) or "_constant_price" in metric:
        return out
    for k in sorted(stored):
        ks = _re.sub(r"_(tokens|usd|eth)$", "", k)
        if k != metric and (k.startswith(stem + "_") or ks == stem) and not k.endswith(_OTHER_BASIS_SUFFIXES) \
                and "_constant_price" not in k:
            add(k, "the same stem (renamed or project-suffixed)")
    return out


# a key with one of these endings is another MEASURING POINT of its stem (a protocol dashboard read as a cross-check,
# a self-reported figure) — never a stand-in for the stem's own series, nor the other way round
_OTHER_BASIS_SUFFIXES = ("_dashboard", "_self_reported", "_reported", "_defillama")


def stored_but_unshown():
    """ROUND G10 item 1 (Jake 2026-10-21): every MISSING or N/A cell of the last build (coverage_audit.csv) whose input
    metric HAS rows in metrics.db for the cell's window — under its own key, or under another key of the same concept
    (the measured basis of a derived input, a renamed metric, a project-suffixed key). A hit is a cell pointed at the
    wrong series, not a missing source. Reads the CSV and metrics.db (TOKEN_METRICS_COVERAGE_CSV / TOKEN_METRICS_DB
    point it at another build); changes nothing."""
    import csv as _csv                                    # noqa: PLC0415
    import re as _re                                      # noqa: PLC0415
    import sqlite3                                        # noqa: PLC0415
    from collections import defaultdict                   # noqa: PLC0415
    import coverage_audit as _ca                          # noqa: PLC0415
    import pandas as _pd                                  # noqa: PLC0415
    import store as _store                                # noqa: PLC0415
    import config                                         # noqa: PLC0415
    from pathlib import Path                              # noqa: PLC0415
    head("STORED BUT NOT SHOWN — MISSING / N/A cells whose input is stored for their window (last build)")
    path = _coverage_csv()
    if path is None:
        print("  no coverage_audit.csv beside the workbook — build the workbook first (token_metrics.py --build-only)")
        return 0
    db = Path(_store.DB_PATH)
    if not db.exists():
        print(f"  no store at {db}")
        return 0
    con = sqlite3.connect(str(db))
    asof = _pd.Timestamp(con.execute("SELECT MAX(date) FROM metrics").fetchone()[0])
    stored: dict = defaultdict(set)
    for proj, met in con.execute("SELECT DISTINCT project, metric FROM metrics"):
        stored[proj].add(met)

    def rows_in(proj, met, w):
        """(rows, first, last, sources) inside the window — rows only where they SPAN it (a first row within a week
        of its start and a last within a week of its end): a series that starts inside the window is class C, not a
        stored-but-unshown hit."""
        a, b = _WIN_FROM.get(w, _WIN_FROM["q0"])
        lo, hi = (asof - _pd.Timedelta(days=a)).date().isoformat(), (asof - _pd.Timedelta(days=b)).date().isoformat()
        n, d0, d1 = con.execute("SELECT COUNT(*), MIN(date), MAX(date) FROM metrics WHERE project=? AND metric=? "
                                "AND date>? AND date<=?", (proj, met, lo, hi)).fetchone()
        first = con.execute("SELECT MIN(date) FROM metrics WHERE project=? AND metric=?", (proj, met)).fetchone()[0]
        if not n or str(first)[:10] > (asof - _pd.Timedelta(days=a - 7)).date().isoformat() or \
                str(d1)[:10] < (asof - _pd.Timedelta(days=b + 7)).date().isoformat():
            return 0, d0, d1, []
        # G12 C4 (Jake's 10-21 run: Near's six 365-day settlement cells listed with 203 of 365 days held): a DAILY
        # series must also FILL the window the cell needs — spanning it with a hole is the cell's own gap, not a
        # stored-but-unshown hit
        days = con.execute("SELECT COUNT(DISTINCT substr(date, 1, 10)) FROM metrics WHERE project=? AND metric=? "
                           "AND date>? AND date<=?", (proj, met, lo, hi)).fetchone()[0]
        if config.series_granularity(proj, met) == "daily" and days < (a - b) - 7:
            return 0, d0, d1, []
        src = [x[0] for x in con.execute("SELECT DISTINCT source FROM metrics WHERE project=? AND metric=? AND date>? "
                                         "AND date<=? LIMIT 3", (proj, met, lo, hi))]
        return n, d0, d1, src
    hits, checked = [], 0
    with open(path, encoding="utf-8") as f:
        for r in _csv.DictReader(f):
            st, proj = r.get("Status") or "", r.get("Project") or ""
            if st not in ("MISSING", "N/A BY DESIGN") or proj in ("", "(all)"):
                continue
            why = r.get("Reason / route / error") or ""
            if why.startswith(("0 — no such flow", "n/a — included in line")) or _DECLARED_NA.search(why):
                continue                                  # a declared n/a: the stored input is not what is missing
            checked += 1
            # THE INPUT THE CELL ITSELF SAYS IS ABSENT: "<metric> (<window>): gap / no rows / …" in its text, or the
            # metrics a MISSING reason lists — never every metric its formula happens to read
            text = f"{r.get('Value now')} {why}"
            said = [(m, w) for m, w in _re.findall(r"\b([a-z][a-z0-9_]+) \((now|m1|q[0-4]|y1)\)", text)
                    if m in config.METRICS]
            hdr = _re.match(r"MISSING \[[^\]]+\] — ([a-z0-9_, ]+) — ", why)
            listed = [m.strip() for m in (hdr.group(1).split(",") if hdr else ()) if m.strip() in config.METRICS]
            # the window the CELL needs: a trailing-365-day column reads its inputs over 365 days (G12 C4) — and so does
            # a cell built on a 365-day figure, whose own text names that window (G13 4: Near's "NRR HEADROOM
            # (settlement)" reads network_reserve_ratio, "… holds 195 of the 365 days")
            w_cell = "y1" if (_re.search(r"365", r.get("Column") or "")
                              or _re.search(r"of the 365 days|the 365-day window|trailing[- ]365", text)) else "q0"
            pairs = said or [(m, w_cell) for m in listed]
            if r.get("Tab") == "Trajectory" and not pairs:
                pairs = [(m, "q0") for m in _ca._metrics_named(why) if m in config.METRICS]
            if _re.search(r"withdrawn|SOURCE-LIMITED|FORWARD-ONLY|recorded, not compared", text):
                continue                                  # a decided state of the stored row, not an unshown one
            # A BLOCKED cell names what blocks it ("no rows stored for X", "the sum of X, Y", "X has no value"): those
            # are its absent inputs, not the derived metric the text opens with
            blk = _re.search(r"BLOCKED — (.*)", text)
            if blk:
                blockers = [m for m in _re.findall(r"\b([a-z][a-z0-9_]+)\b", blk.group(1)) if m in config.METRICS]
                if blockers:
                    w0 = pairs[0][1] if pairs else "q0"
                    pairs = [(m, w0) for m in blockers]
            # a cell BLOCKED for unequal coverage names each leg's series and window: the SHORT legs are its inputs
            legs = [(m, w) for _l, m, w, c, n in _ca._COVER_LEG.findall(text) if c == "?" or int(c) < int(n)]
            if legs:
                pairs = legs
            # G13 4 (Jake's 10-21 store: Near's 365-day settlement / NRR cells were still judged on their inputs' q0 tag
            # — the "unequal coverage" legs above name the window the INPUT was tagged with): the window the CELL needs
            # wins, whatever its text names
            if w_cell == "y1":
                pairs = [(m, "y1") for m, _w in pairs]
            # a sum of legs (emissions_from_metric) is read from its legs, never from rows under the sum's own key
            em = (config.PROJECT_BY_NAME.get(proj) or {}).get("emissions_from_metric")
            if isinstance(em, (list, tuple)):
                pairs = [p_ for m, w in pairs for p_ in ([(x, w) for x in em] if m == "emissions_tokens" else [(m, w)])]
            # every input the cell names must be stored (under its key or the same concept's): a cell with one input
            # stored and another absent is waiting on the absent one, not pointed at the wrong series
            found, whole = [], True
            for met, w in dict.fromkeys(pairs):
                if (config.METRICS.get(met) or {}).get("view_only"):
                    continue                              # built at read time: its inputs are what is stored
                n, d0, d1, src = rows_in(proj, met, w)
                if n:
                    found.append((proj, r["Tab"], r["Column"], st, met, w, met, "its own key", n, d0, d1, src))
                    continue
                for k, how in _concept_keys(proj, met, stored.get(proj, set())):
                    n, d0, d1, src = rows_in(proj, k, w)
                    if n:
                        found.append((proj, r["Tab"], r["Column"], st, met, w, k, how, n, d0, d1, src))
                        break
                else:
                    whole = False
            if whole:
                hits.extend(found)
    print(f"  store {db} (latest row {asof.date()}); {checked} MISSING / N/A cell(s) read; {len(hits)} hit(s)")
    by = defaultdict(list)
    for h in hits:
        by[h[0]].append(h)
    for proj in sorted(by):
        print(f"\n  {proj} ({len(by[proj])})")
        for _p, tab, col, st, met, w, k, how, n, d0, d1, src in by[proj][:60]:
            print(f"    {tab} | {col[:60]} [{st}] reads {met} ({w}) — STORED as {k} ({how}): {n} row(s) "
                  f"{d0}..{d1}; source {', '.join(str(x)[:50] for x in src)}")
    print("  PASTE BACK the lines above. A hit is a cell to point at the stored series (with its measuring point), "
          "not a source to add.")
    return 0


def wiring():
    """ROUND G12 A1 (Jake 2026-10-21): every series of the last build with a number, classified from the build's own
    dependency graph — SHOWN (a display cell reads it), CROSS-CHECK (a Credibility row), INPUT (a view built a shown /
    cross-checked series from it; the parents named), NOT SHOWN (config.NOT_SHOWN, its reason) — and every UNWIRED one,
    by project, with its label and latest value. Reads wiring.json beside the workbook (TOKEN_METRICS_WIRING points it at
    another build); changes nothing."""
    import wiring as _w                                   # noqa: PLC0415
    from pathlib import Path                              # noqa: PLC0415
    head("WIRING — every series with a number: shown, cross-checked, an input, declared not shown, or UNWIRED")
    p = Path(os.environ.get("TOKEN_METRICS_WIRING", "") or Path(__file__).resolve().parent / "wiring.json")
    if not p.exists():
        print("  no wiring.json beside the workbook — build the workbook first (token_metrics.py --build-only)")
        return 0
    print(_w.report(p, unwired_only=not os.environ.get("TOKEN_METRICS_WIRING_ALL")))
    return 0


def morning_reads():
    """ROUND G15 item 5 / G16 item 1: from the store's Review Queue history, every change flag on YESTERDAY's row from a
    provider that publishes early (config.PROVIDERS_WITH_INCOMPLETE_CURRENT_PERIOD) — the value the flagged run READ
    beside the value finally stored — by the run's UTC hour; each read below 90% of final; then THE PROVISIONAL LIST
    (config.provisional_series): every series with its low-read days and flags, its hours, and why it is listed (declared,
    or low on >= config.PROVISIONAL_LOW_READ_MIN_DAYS days here) or not. store.morning_reads_frame is the one computation,
    shared with the build. Reads metrics.db; changes nothing; no call."""
    import sqlite3                                        # noqa: PLC0415
    import config                                         # noqa: PLC0415
    import store as _store                                # noqa: PLC0415
    head("MORNING READS — yesterday's early-publishing rows as each run read them, against the value finally stored")
    if not os.path.exists(_store.DB_PATH):
        print(f"  no store at {_store.DB_PATH}")
        return 0
    con = sqlite3.connect(_store.DB_PATH)
    ratio, n_min = config.PROVISIONAL_LOW_READ_RATIO, config.PROVISIONAL_LOW_READ_MIN_DAYS
    x = _store.morning_reads_frame(con, config.PROVIDERS_WITH_INCOMPLETE_CURRENT_PERIOD)
    config.set_provisional_from_store(_store.low_read_days(con, config.PROVIDERS_WITH_INCOMPLETE_CURRENT_PERIOD, ratio))
    if x.empty:
        print("  no change flag on yesterday's row in the Review Queue history")
    else:
        print(f"  {len(x)} flag(s) on yesterday's row, {x['run_id'].str[:8].min()}..{x['run_id'].str[:8].max()}")
        for h, g in x.groupby("hour"):
            print(f"    {h:02d}h UTC  n={len(g):3}  read below {ratio:.0%} of final: {int((g['r'] < ratio).sum()):3}  "
                  f"(below 50%: {int((g['r'] < 0.5).sum())})")
        for r in x[x["r"] < ratio].sort_values("run_id").itertuples(index=False):
            print(f"    {r.run_id}  {r.project} / {r.metric} {r.d}: read {r.value:,.0f} = {r.r:.0%} of the final {r.final:,.0f}")
    low = x[x["r"] < ratio] if not x.empty else x
    listed = config.provisional_series()
    keys = sorted(set(listed) | ({tuple(k) for k, _g in low.groupby(["project", "metric"])} if not low.empty else set()))
    print(f"\n  THE PROVISIONAL LIST (G16 1): a series is listed when it read below {ratio:.0%} of final on at least "
          f"{n_min} distinct days here, or is declared (config.PROVISIONAL_SERIES_DECLARED); a listed series' latest day "
          f"is provisional until a later run re-reads it. Unlisted series: no cut-off.")
    for k in keys:
        g = low[(low["project"] == k[0]) & (low["metric"] == k[1])] if not low.empty else low
        days, n = (int(g["d"].nunique()), len(g)) if len(g) else (0, 0)
        hours = ",".join(f"{h:02d}" for h in sorted(set(g["hour"]))) if len(g) else "-"
        why = listed.get(k)
        print(f"    {'LISTED    ' if why else 'not listed'}  {k[0]} / {k[1]}: low on {days} day(s), {n} flag(s), "
              f"hours {hours}" + (f" — {why}" if why else f" — fewer than {n_min} days: a one-off"))
    print(f"  {len(listed)} series listed")
    return 0


WIRING_APART = ("Aerodrome", "World Mobile")      # G17: counted separately (migration pending / out of the round)
WIRING_OPEN = ("NOT WIRED", "UNWIRED", "CHECK", "BLANK-UNEXPLAINED")


def wiring_complete():
    """ROUND G17 item 8 (Jake 2026-10-23): from the last build (coverage_audit.csv and wiring.json beside it), every cell
    outside Aerodrome and World Mobile whose status is NOT WIRED, UNWIRED, CHECK, MISSING [D …] or BLANK-UNEXPLAINED, and
    every stored series referenced nowhere (wiring UNWIRED) or NOT SHOWN without a config reason; per project, Aerodrome
    and World Mobile counted apart. "WIRING COMPLETE" when nothing is open outside them, else each cell and why it
    stays. Also lists the read-time-view cells G17-1h re-classed C. Reads the files only; no call."""
    import csv as _csv                                    # noqa: PLC0415
    import json                                           # noqa: PLC0415
    from collections import Counter                       # noqa: PLC0415
    import config                                         # noqa: PLC0415
    head("WIRING COMPLETE? — open cells outside Aerodrome and World Mobile (last build)")
    path = _coverage_csv()
    if path is None:
        print("  no coverage_audit.csv beside the workbook — build the workbook first (token_metrics.py --build-only)")
        return 0
    with open(path, encoding="utf-8") as f:
        rows = list(_csv.DictReader(f))
    open_rows = []
    for r in rows:
        st, why = str(r.get("Status") or ""), str(r.get("Reason / route / error") or "")
        if st in WIRING_OPEN or (st == "MISSING" and why.startswith("MISSING [D")):
            open_rows.append((r.get("Project") or "", r.get("Tab") or "", r.get("Column") or "",
                              "MISSING D" if st == "MISSING" else st, why))
    wpath = path.with_name("wiring.json")
    if wpath.exists():
        w = json.loads(wpath.read_text(encoding="utf-8"))
        for x in w.get("rows") or ():
            if x.get("class") == "UNWIRED":
                open_rows.append((x["project"], "(wiring)", x["metric"], "UNWIRED", str(x.get("why") or "")))
            elif (x.get("class") == "NOT SHOWN" and not config.not_shown_reason(x["project"], x["metric"])
                  and not str(x.get("why") or "").strip()):        # a closure's reason (config UNAVAILABLE) counts
                open_rows.append((x["project"], "(wiring)", x["metric"], "NOT SHOWN — no reason", ""))
    else:
        print(f"  (no wiring.json beside {path.name}: the stored-series half is not checked)")
    inside = [o for o in open_rows if o[0] not in WIRING_APART]
    apart = [o for o in open_rows if o[0] in WIRING_APART]
    by = Counter(o[0] for o in inside)
    print(f"  {len(rows)} coverage row(s) read from {path}")
    print("  OUTSIDE Aerodrome and World Mobile: " + (", ".join(f"{p} {n}" for p, n in sorted(by.items())) or "0"))
    for p in WIRING_APART:
        c = Counter(o[3] for o in apart if o[0] == p)
        print(f"  {p} (apart): " + (", ".join(f"{k} {n}" for k, n in sorted(c.items())) or "0"))
    for o in sorted(inside):
        print(f"    {o[3]:18} {o[0]:12} {o[1]:22} {o[2][:60]:60} — {o[4][:200]}")
    moved = [r for r in rows if "a read-time view: its inputs are short of the window" in str(r.get("Reason / route / error"))]
    if moved:
        print(f"  G17-1h: {len(moved)} read-time-view cell(s) re-classed D -> C:")
        for r in moved:
            print(f"    {r['Project']:12} {r['Tab']:12} {str(r['Column'])[:70]}")
    print("  WIRING COMPLETE" if not inside else f"  {len(inside)} open cell(s) outside Aerodrome and World Mobile")
    return 0


def chainlink_staking_funding():
    """ROUND G17 item 3a: the evidence behind Chainlink's "Staking-funding part taken OUT of (e)" — each of the three
    LINK log scans (staking_path_in / staking_path_out / staking_funding): its stored span, its last non-zero day, and
    the Run Log's last reconciled line. A scan reconciled to a recent block with no forward to the staking hops is a
    MEASURED zero (the flow stopped); a scan not reconciled recently is a reader that stopped. Reads metrics.db only."""
    import sqlite3                                        # noqa: PLC0415
    import store as _store                                # noqa: PLC0415
    head("CHAINLINK — staking funding: the three LINK scans behind (e)'s staking part")
    if not os.path.exists(_store.DB_PATH):
        print(f"  no store at {_store.DB_PATH}")
        return 0
    con = sqlite3.connect(_store.DB_PATH)
    for m in ("staking_path_in_tokens", "staking_path_out_tokens", "staking_funding_tokens"):
        span = con.execute("SELECT MIN(date), MAX(date), COUNT(*) FROM metrics WHERE project='Chainlink' AND metric=?",
                           (m,)).fetchone()
        nz = con.execute("SELECT MAX(date) FROM metrics WHERE project='Chainlink' AND metric=? AND value > 0",
                         (m,)).fetchone()[0]
        print(f"  {m:26} rows {span[2]:5} {span[0]}..{span[1]}  last non-zero {nz}")
    key = {"staking_path_in_tokens": "staking_path_in", "staking_path_out_tokens": "staking_path_out",
           "staking_funding_tokens": "staking_funding"}
    for m, k in key.items():
        r = con.execute("SELECT ts, substr(message, 1, 200) FROM run_log WHERE project='Chainlink' AND message LIKE ? "
                        "AND message LIKE '%RECONCILED%' ORDER BY ts DESC LIMIT 1", (f"{k}:%",)).fetchone()
        print(f"  {k:26} last reconciled: " + (f"{r[0]} — {r[1]}" if r else "NONE in the Run Log"))
    print("  READ: last non-zero day of staking_funding well before a recent reconciled block = the flow STOPPED "
          "(a measured 0 from then); no recent reconciled line = the reader stopped. PASTE BACK.")
    return 0


def flow_stock_days():
    """ROUND G15 item 2 (Jake's 10-23 run: GEODNET's burn 53,198,504 recorded against 53,093,504 of movement, −105,000;
    Hyperliquid's 1,082,617.76 against 1,059,970.08, −22,647.68): for GEODNET and Hyperliquid, each day of
    TOKEN_METRICS_FROM..TOKEN_METRICS_TO (default 2026-10-10..2026-10-23) — the differenced burn row (value, source,
    when written) beside the stock's move since its previous stored reading — and every row that does not match, named:
    an ORPHAN (a :delta row on a day the stock holds no reading; config.RUN_CLEANUPS G15-2 removes these) or a MISMATCH.
    Reads metrics.db (TOKEN_METRICS_DB); changes nothing; no call."""
    import sqlite3                                        # noqa: PLC0415
    import store as _store                                # noqa: PLC0415
    head("FLOW vs STOCK BY DAY — GEODNET and Hyperliquid gross_burn_tokens against burn_address_balance")
    if not os.path.exists(_store.DB_PATH):
        print(f"  no store at {_store.DB_PATH}")
        return 0
    lo = os.environ.get("TOKEN_METRICS_FROM") or "2026-10-10"
    hi = os.environ.get("TOKEN_METRICS_TO") or "2026-10-23"
    con = sqlite3.connect(_store.DB_PATH)
    for proj in ("GEODNET", "Hyperliquid"):
        stock = con.execute("SELECT substr(date, 1, 10), value FROM metrics WHERE project=? AND "
                            "metric='burn_address_balance' ORDER BY date", (proj,)).fetchall()
        flows = {d: (v, s_, fa) for d, v, s_, fa in con.execute(
            "SELECT substr(date, 1, 10), value, source, fetched_at FROM metrics WHERE project=? AND "
            "metric='gross_burn_tokens' AND source LIKE '%:delta%'", (proj,)).fetchall()}
        print(f"\n  {proj}")
        prev = None
        move = {}
        for d, v in stock:
            if prev is not None:
                move[d] = (float(v) - prev[1], prev[0])
            prev = (d, float(v))
        bad = 0
        for d in sorted(set(flows) | set(move)):
            if not (lo <= d <= hi):
                continue
            f, m = flows.get(d), move.get(d)
            fv = f"{f[0]:>16,.2f}" if f else f"{'—':>16}"
            mv = f"{m[0]:>16,.2f} since {m[1]}" if m else f"{'— no reading':>16}"
            tag = ""
            if f and not m and d not in {x for x, _ in stock}:
                tag, bad = "   <- ORPHAN: no stock reading this day (counted again by the next span)", bad + 1
            elif f and m and abs(f[0] - m[0]) > max(1e-6, abs(m[0]) * 1e-9):
                tag, bad = f"   <- MISMATCH {f[0] - m[0]:+,.2f}", bad + 1
            print(f"    {d}  flow {fv}  stock move {mv}  {f[1][:58] if f else '':58} {f[2] if f else ''}{tag}")
        print(f"  {bad} row(s) that do not match")
    return 0


def total_supply_rows():
    """ROUND G15 item 1a/1d (Jake's 10-23 run on a0e74ee: the chain's total_supply refused against a CoinGecko row
    "dated 2026-10-23"): for the nine on-chain-first totals, every total_supply and total_supply_coingecko row from
    TOKEN_METRICS_FROM (default 2026-10-20) — date, value, source and WHEN IT WAS WRITTEN (fetched_at) — beside each
    run's first and last Run Log time, so which run wrote a CoinGecko row into total_supply is read off the store, not
    inferred. Reads metrics.db (TOKEN_METRICS_DB); changes nothing; no call."""
    import sqlite3                                        # noqa: PLC0415
    import config                                         # noqa: PLC0415
    import store as _store                                # noqa: PLC0415
    head("TOTAL SUPPLY ROWS — the nine on-chain-first totals: value, source, and the run that wrote each row")
    if not os.path.exists(_store.DB_PATH):
        print(f"  no store at {_store.DB_PATH}")
        return 0
    lo = os.environ.get("TOKEN_METRICS_FROM") or "2026-10-20"
    con = sqlite3.connect(_store.DB_PATH)
    runs = con.execute("SELECT run_id, MIN(ts), MAX(ts) FROM run_log WHERE substr(ts, 1, 10) >= ? GROUP BY run_id "
                       "ORDER BY MIN(ts)", (lo,)).fetchall()
    print("  runs:")
    for rid, t0, t1 in runs:
        print(f"    {rid}  {t0} .. {t1}")
    for p in sorted(config.TOTAL_SUPPLY_ONCHAIN_FIRST):
        if config.TOTAL_SUPPLY_ONCHAIN_FIRST[p].get("view"):
            continue
        h = config.declared_handover(p, "total_supply") or {}
        print(f"\n  {p} (handover {' -> '.join(h.get('ordered_points') or ()) or 'none'} from {h.get('declared')})")
        for m in ("total_supply", "total_supply_coingecko"):
            for d, v, src, fa in con.execute("SELECT date, value, source, fetched_at FROM metrics WHERE project=? AND "
                                             "metric=? AND date>=? ORDER BY date", (p, m, lo)).fetchall():
                # a run's rows are written before its Run Log lines: its window opens at the start its id carries
                run = next((r for r, t0, t1 in runs
                            if f"{r[:4]}-{r[4:6]}-{r[6:8]}T{r[9:11]}:{r[11:13]}:{r[13:15]}Z" <= str(fa) <= t1), "?")
                flag = "   <- CoinGecko IN THE ON-CHAIN SERIES" if m == "total_supply" and str(src).startswith(
                    "coingecko") else ""
                print(f"    {m:22} {d}  {v:>22,.2f}  {src:40} written {fa} (run {run}){flag}")
    return 0


def settlement_legs():
    """ROUND G14 item 3 (Jake's 10-22 run: settlement_rebuilt_usd 140 days against p2p_transfer_volume_usd's 144;
    settlement_volume_usd blank 2026-09-20..09-23): Ethereum's three rebuild legs FROM THE STORE, day by day over
    TOKEN_METRICS_FROM..TOKEN_METRICS_TO (default 2026-09-15..2026-09-30) — each row's value and source, the days a leg
    lacks — then the build's own read (aggregate on Ethereum's rows): the leg series the rebuild joined and the days its
    join dropped, by leg (build_workbook.SETTLEMENT_VALIDATION). A day every leg holds in the store but the join lacks
    is a read-time drop; a day a leg lacks in the store is the leg's. Reads metrics.db (TOKEN_METRICS_DB); changes
    nothing; no call."""
    import sqlite3                                        # noqa: PLC0415
    import pandas as _pd                                  # noqa: PLC0415
    import config                                         # noqa: PLC0415
    import store as _store                                # noqa: PLC0415
    head("SETTLEMENT LEGS — Ethereum's DEX / NFT / P2P rows in the store, and the days the rebuild's join drops")
    if not os.path.exists(_store.DB_PATH):
        print(f"  no store at {_store.DB_PATH}")
        return 0
    spec = config.SETTLEMENT_REBUILD["ethereum_rebuild"]
    name, legs = spec["project"], spec["legs"]
    lo = os.environ.get("TOKEN_METRICS_FROM") or "2026-09-15"
    hi = os.environ.get("TOKEN_METRICS_TO") or "2026-09-30"
    con = sqlite3.connect(_store.DB_PATH)
    got = {}
    for k, m in legs.items():
        rows = con.execute("SELECT date, value, source FROM metrics WHERE project=? AND metric=? ORDER BY date",
                           (name, m)).fetchall()
        odd = [d for d, _v, _s in rows if len(str(d)) != 10]
        nulls = [d for d, v, _s in rows if v is None]
        print(f"  {k:4} {m}: {len(rows)} row(s) {rows[0][0] if rows else '-'}..{rows[-1][0] if rows else '-'}"
              + (f"; {len(odd)} date(s) not YYYY-MM-DD (e.g. {odd[0]!r})" if odd else "")
              + (f"; {len(nulls)} NULL value(s) (e.g. {nulls[0]})" if nulls else ""))
        got[k] = {str(d)[:10]: (v, s) for d, v, s in rows}
    print("\n  day         " + "  ".join(f"{k:>26}" for k in legs))
    for d in _pd.date_range(lo, hi):
        day = str(d.date())
        cells = []
        for k in legs:
            v = got[k].get(day)
            cells.append(f"{v[0]:>26,.0f}" if v and v[0] is not None else f"{'— none —':>26}")
        print(f"  {day}  " + "  ".join(cells))
    # the build's own read: the leg series after every read-time view, and the join's dropped days
    import build_workbook as _bw                          # noqa: PLC0415
    st = _store.Store(_store.DB_PATH)
    try:
        long = st.load_long()
    finally:
        st.close()
    long = long[long["project"] == name]
    asof = _pd.Timestamp(long["date"].max()).normalize() if not long.empty else _pd.Timestamp.today().normalize()
    scope = list(_bw._SCOPE)                              # narrowed for this read only, restored after
    _bw._SCOPE[:] = [config.PROJECT_BY_NAME[name]]
    try:
        _bw.aggregate(long, _pd.DataFrame(), asof, gaps=_pd.DataFrame(), review=_pd.DataFrame())
    finally:
        _bw._SCOPE[:] = scope
    val = _bw.SETTLEMENT_VALIDATION.get(name) or {}
    print(f"\n  THE BUILD'S READ (as of {asof.date()}): validation {val.get('status')}; {val.get('common_days')} common "
          f"day(s); {val.get('legs_end', val.get('why', ''))}")
    for k, m in legs.items():
        s = _bw._daily(_bw._LAST_GROUPS.get((name, m)))
        held = {str(x.date()) for x in s.index}
        lost = sorted(d for d in got[k] if lo <= d <= hi and d not in held)
        print(f"  {k:4} after the read-time views: {len(s)} day(s)"
              + (f"; DROPPED AT READ TIME in the window: {', '.join(lost)}" if lost else "; none dropped in the window"))
    rb = _bw._daily(_bw._LAST_GROUPS.get((name, "settlement_rebuilt_usd")))
    rb_days = {str(x.date()) for x in rb.index}
    gap_days = set(val.get("nft_gap_days") or ())
    for d in _pd.date_range(lo, hi):
        day = str(d.date())
        if day in gap_days:
            print(f"  {day}: REBUILD ON DEX + P2P — NFT leg absent (source gap); flagged on the row (G15 3)")
        elif day not in rb_days:
            lacking = [k for k in legs if day not in got[k]]
            print(f"  {day}: NO REBUILD ROW — " + (f"the store lacks {', '.join(lacking)}" if lacking else
                                                    "every leg is stored: a READ-TIME drop (see the lines above)"))
    return 0


def plume_native_status(st: dict, today, seed_from: str = "2025-10-27", seed_to: str = "2026-03-31",
                        seed_cap: int = 1200) -> dict:
    """D9 (P2a, 2026-10-27): what the Plume settlement state file (fetch/plume_settlement, ONE file shared by the daily
    run and `--seed plume_settlement`) holds for the two legs, kept apart. The ERC-20 leg's floor (route C's planned
    floor, done_back) says nothing about the native leg: native PLUME is read DAY BY DAY into native.days, and the
    daily run reads it only from config native_from (2026-04-01) at a 400-page cap. The seed window (D5-1d, `--seed
    plume_settlement --plume-native-from 2025-10-27 --plume-native-cap 1200`) is the days from max(seed_from, the
    365-day floor) to seed_to: each is HELD (read), REFUSED (native.capped: refused at that many pages — the seed
    retries it only while that is below its cap) or NOT READ. Pure: no file, no network."""
    import pandas as _pd                                  # noqa: PLC0415
    today = _pd.Timestamp(today).normalize()
    floor = today - _pd.Timedelta(days=365)
    e, nat = st.get("erc20") or {}, st.get("native") or {}
    plan = (st.get("logs") or {}).get("plan") or {}
    lo = max(_pd.Timestamp(seed_from), floor)
    days = [str(d.date()) for d in _pd.date_range(lo, _pd.Timestamp(seed_to))]
    held = [d for d in days if d in (nat.get("days") or {})]
    capped = nat.get("capped") or {}
    retry = [d for d in days if d not in held and d in capped and int(capped[d]) < seed_cap]
    refused = [d for d in days if d not in held and d in capped and int(capped[d]) >= seed_cap]
    unread = [d for d in days if d not in held and d not in capped]
    todo = retry + unread
    return {"erc20_done_back": bool(e.get("done_back")), "erc20_plan_floor": plan.get("floor"),
            "erc20_completed_on": (st.get("logs") or {}).get("completed_on"), "erc20_oldest": e.get("oldest"),
            "daily_floor": str(floor.date()), "seed_window": (days[0], days[-1]) if days else None,
            "days": len(days), "held": len(held), "retry": retry, "refused_at_cap": refused, "unread": unread,
            "restart": bool(todo)}


def plume_native_seed():
    """D9 (P2a, Jake 2026-10-27): does the Plume native-transfers seed still need restarting? Reads the state file
    <logcache>/plume-settlement.json only (the daily run and the seed share it) and prints the ERC-20 leg's floor and
    the seed window's native days apart. Changes nothing; no network."""
    import json                                           # noqa: PLC0415
    import pandas as _pd                                  # noqa: PLC0415
    import config                                         # noqa: PLC0415
    from fetch.logcache import LogCache                   # noqa: PLC0415
    head("PLUME — plume_native_seed: the ERC-20 leg's floor vs the native seed window 2025-10-27..2026-03-31 (D9)")
    path = LogCache().root / "plume-settlement.json"
    try:
        st = json.loads(path.read_text())
    except (OSError, ValueError) as ex:
        print(f"  no readable state file at {path} ({type(ex).__name__}) — nothing has been read; run the seed line")
        return 0
    spec = config.PROJECT_BY_NAME["Plume"]["settlement_rebuild"]
    s = plume_native_status(st, _pd.Timestamp.now("UTC").tz_localize(None))
    print(f"  state file {path} (ONE file: the daily run and --seed plume_settlement both read and write it)")
    print(f"  ERC-20 leg: done_back {s['erc20_done_back']}; route C planned floor {s['erc20_plan_floor']}, completed "
          f"{s['erc20_completed_on']}; the daily floor today is {s['daily_floor']} (365 days back, moves daily)")
    print(f"  native leg, daily run: from {spec.get('native_from')} at {spec['native_max_pages_per_day']} pages a day "
          f"(config) — it never reads the seed window")
    if not s["seed_window"]:
        print("  the seed window is past the 365-day floor: nothing left to read")
        return 0
    print(f"  native leg, seed window {s['seed_window'][0]}..{s['seed_window'][1]} ({s['days']} days): {s['held']} held, "
          f"{len(s['retry'])} refused below 1,200 pages (the seed retries them), {len(s['refused_at_cap'])} refused at "
          f"1,200+ pages, {len(s['unread'])} not read")
    for k in ("retry", "refused_at_cap", "unread"):
        if s[k]:
            print(f"    {k}: {s[k][0]}..{s[k][-1]}")
    print("  -> " + ("RESTART: python token_metrics.py --seed plume_settlement --plume-native-from 2025-10-27 "
                     "--plume-native-cap 1200 (resumable; not beside a daily run)" if s["restart"] else
                     "NO RESTART NEEDED: every seed-window day is held"
                     + (" or refused at 1,200+ pages (a higher cap is Jake's call)" if s["refused_at_cap"] else "")))
    print("  PASTE BACK the lines above.")
    return 0


def review_triage():
    """ROUND G10 item 6 (Jake 2026-10-21: "Review Queue (20): for each item, fix it or write why it stays"): every OPEN row
    of the store's latest Review Queue (config.review_answered rows are listed apart), with the numbers a disposition
    needs. change_threshold: the day and its comparison day against the series' own 28-day median before the day
    (a comparison day >= 3x that median with the day inside 1/3..3x is an ordinary day set against a spike — accept with
    the numbers; a day itself outside 1/3..3x is OPEN — check the read; a declared LUMPY flow is event-sized). Other
    reasons print their own rule. Reads metrics.db (TOKEN_METRICS_DB); changes nothing."""
    import sqlite3                                        # noqa: PLC0415
    import pandas as _pd                                  # noqa: PLC0415
    import config                                         # noqa: PLC0415
    import store as _store                                # noqa: PLC0415
    head("REVIEW QUEUE TRIAGE — each open row of the latest run, with the numbers for its disposition")
    if not os.path.exists(_store.DB_PATH):
        print(f"  no store at {_store.DB_PATH}")
        return 0
    con = sqlite3.connect(str(_store.DB_PATH))
    run = con.execute("SELECT run_id FROM review_queue ORDER BY ts DESC, rowid DESC LIMIT 1").fetchone()
    if not run:
        print("  the review queue is empty")
        return 0
    rows = [dict(zip(("project", "metric", "date", "prior_date", "value", "prior_value", "reason", "action", "source",
                      "run_id"), r))
            for r in con.execute("SELECT project, metric, date, prior_date, value, prior_value, reason, action, source, "
                                 "run_id FROM review_queue WHERE run_id=? ORDER BY project, metric", (run[0],))]
    # P5-1.6: a row resolved in the store (review_resolutions) is answered too
    if rows:
        rows = _store.attach_resolutions(_pd.DataFrame(rows), con).to_dict("records")
    opened = [r for r in rows if not config.review_answered(r)]
    print(f"  run {run[0]}: {len(rows)} row(s), {len(rows) - len(opened)} answered in config.REVIEW_ANSWERED or "
          f"resolved (review_resolve.py), {len(opened)} open")
    rules = {"anchor_unconfirmed": "STAYS — the page's anchor was inferred, never eyeballed (sources.yaml "
                                   "needs_first_run_check); compare the value with the page once and set "
                                   "first_run_confirmed",
             "onchain_vs_coingecko": "STAYS — ours (on-chain) is the figure; CoinGecko is recorded beside it, never the "
                                     "judge; answer it in REVIEW_ANSWERED with the reconciliation once the gap is "
                                     "explained",
             "supply_partial": "STAYS — a standing PARTIAL label (the figure is labelled partial on the sheet)",
             "flat_supply": "STAYS — a provider figure that does not move; recorded, not used to judge"}
    for r in opened:
        d = str(r["date"] or "")[:10]
        line = (f"  {r['project']:<12} {r['metric']:<36} {d} {r['reason']}: {r['value']!r:.14} "
                f"(prior {r['prior_value']!r:.14} on {str(r['prior_date'] or '')[:10]})")
        verdict = rules.get(r["reason"], "")
        if r["reason"] == "change_threshold" and d:
            lo = (_pd.Timestamp(d) - _pd.Timedelta(days=28)).date().isoformat()
            vals = [v for (v,) in con.execute("SELECT value FROM metrics WHERE project=? AND metric=? AND date>=? "
                                              "AND date<? ORDER BY date", (r["project"], r["metric"], lo, d))]
            med = float(_pd.Series(vals).median()) if vals else None
            lumpy = config.lumpy_flow(r["project"], r["metric"])
            if lumpy:
                verdict = "ACCEPT — a declared LUMPY flow (config.LUMPY_FLOWS): event-sized, the week moves with an event"
            elif med is None:
                verdict = "OPEN — no 28-day history before the day to judge it against"
            elif med == 0:
                verdict = (f"OPEN — the series' 28-day median is 0 ({sum(1 for v in vals if v == 0)} of {len(vals)} days "
                           f"0): the flow stopped or the read did — check the read")
            else:
                k_day = (r["value"] or 0) / med
                k_pri = (r["prior_value"] or 0) / med
                verdict = (f"28-day median {med:,.6g}: the day {k_day:.2f}x, the comparison day {k_pri:.2f}x — "
                           + ("ACCEPT — an ordinary day set against a spike comparison day" if k_pri >= 3 and 1 / 3 <= k_day <= 3
                              else "OPEN — the day itself is off its median: check the read" if not 1 / 3 <= k_day <= 3
                              else "ACCEPT — both within 3x of the median: an ordinary weekly swing"))
        print(line)
        print(f"      -> {verdict or 'OPEN — no rule for this reason; answer it in config.REVIEW_ANSWERED or fix it'}")
    print("  PASTE BACK the lines above. An ACCEPT line goes into config.REVIEW_ANSWERED with its numbers; OPEN is work.")
    return 0


_TAB_OF = {"Master": "Master", "A1": "A1 Infrastructure", "A2": "A2 Coordination", "A3": "A3 Revenue Buyback",
           "A4": "A4 Permanent Burn", "CP": "CP Comparability", "Flows": "Flows", "Trajectory": "Trajectory"}


def spec_coverage():
    """ROUND G5 item 5h: every SPEC formula against the workbook (the last build's coverage_audit.csv): (1) a concept
    whose tab lists a project with no column for it; (2) columns with no SPEC concept; (3) Trajectory columns with
    fewer than 5 quarters where the store's input series spans 5 quarters or more. The formula register is SPEC's
    concept table (spec.concepts) — the section 13-19 amendment rows change those formulas in prose and are covered
    through them. Reads the CSV and metrics.db; changes nothing."""
    import csv as _csv                                    # noqa: PLC0415
    import sqlite3                                        # noqa: PLC0415
    from collections import defaultdict                   # noqa: PLC0415
    import spec as _spec                                  # noqa: PLC0415
    import store as _store                                # noqa: PLC0415
    head("SPEC COVERAGE — formulas with no column, columns with no formula, short quarterly columns (last build)")
    path = _coverage_csv()
    if path is None:
        print("  no coverage_audit.csv beside the workbook — build the workbook first")
        return 0
    with open(path, encoding="utf-8") as f:
        rows = list(_csv.DictReader(f))
    on_tab = defaultdict(set)
    have = defaultdict(set)
    import re as _re                                      # noqa: PLC0415
    for r in rows:
        on_tab[r["Tab"]].add(r["Project"])
        have[(r["Tab"], r["Project"])].add(r["Key"])
        # a Flows line is keyed token_flow / value_flow; its outflow category is the "(b)" in its label
        m = _re.search(r"\(([a-e])\)", r["Column"]) if r["Tab"] == "Flows" else None
        if m:
            have[(r["Tab"], r["Project"])].add(f"outflow_{m.group(1)}")
    missing = defaultdict(list)
    by_design = defaultdict(list)
    for key, c in _spec.concepts().items():
        for t in c.get("tabs") or ():
            tab = _TAB_OF.get(t, t)
            for proj in sorted(on_tab.get(tab, ())):
                if proj in ("(all)", "") or key in have[(tab, proj)]:
                    continue
                (by_design if (key, tab) in NOT_BUILT_BY_DESIGN else missing)[(key, tab)].append(proj)
    print(f"  (1) SPEC formulas with no column for a project on their tab: {len(missing)} formula x tab pair(s)")
    for (key, tab), projs in sorted(missing.items()):
        print(f"      {key:<34} {tab:<22} {len(projs):2d}: {', '.join(projs)[:150]}")
    for (key, tab), projs in sorted(by_design.items()):
        print(f"      NOT BUILT BY DESIGN  {key} on {tab} ({len(projs)} project(s)): {NOT_BUILT_BY_DESIGN[(key, tab)]}")
    nocon = [r for r in rows if str(r.get("MATCHES-SPEC", "")).startswith("no — no SPEC concept")]
    by_col = defaultdict(set)
    for r in nocon:
        by_col[(r["Tab"], r["Column"])].add(r["Project"])
    print(f"  (2) columns with no SPEC formula: {len(by_col)}")
    for (tab, col), projs in sorted(by_col.items()):
        print(f"      {tab:<22} {col[:70]:<70} ({len(projs)} project(s))")
    span = {}
    if os.path.exists(_store.DB_PATH):
        con = sqlite3.connect(str(_store.DB_PATH))
        span = {(p_, m_): (pd_max - pd_min) for p_, m_, pd_min, pd_max in (
            (a, b, __import__("pandas").Timestamp(c), __import__("pandas").Timestamp(d))
            for a, b, c, d in con.execute("SELECT project, metric, MIN(date), MAX(date) FROM metrics GROUP BY 1, 2"))}
    cs = _spec.concepts()
    short, na, lacking = [], [], []
    for r in rows:
        if r["Tab"] != "Trajectory":
            continue
        try:
            depth = int(float(r.get("History depth (quarters with a value)") or 0))
        except ValueError:
            continue
        if depth >= 5:
            continue
        ins = project_inputs(r["Project"], (cs.get(r["Key"]) or {}).get("inputs") or ())
        spans = {m: span.get((r["Project"], m)) for m in ins}
        stored = {m: d.days for m, d in spans.items() if d is not None}
        longest = max(stored.values(), default=None)
        if longest is None or longest < 450:
            continue
        cls, why = classify_short_history(r, stored, [m for m in ins if spans.get(m) is None])
        (na if cls == "N/A BY DESIGN" else lacking if cls == "GENUINELY LACKS HISTORY" else short).append(
            (r["Project"], r["Column"], depth, longest, min(stored.values()), cls, why))
    print(f"  (3) Trajectory columns under 5 quarters whose longest input spans >= 450 days: "
          f"{len(short) + len(na) + len(lacking)} — {len(short)} computable or blocked (each with its reason below), "
          f"{len(lacking)} genuinely lacking history, {len(na)} N/A by design (no quantity to trend)")
    for proj, col, depth, longest, shortest, cls, why in sorted(short) + sorted(lacking):
        print(f"      {proj:<14} {col[:52]:<52} {depth}q; inputs span {shortest}..{longest} d — {cls}: {why[:160]}")
    for proj, col, depth, *_r in sorted(na):
        print(f"      {proj:<14} {col[:52]:<52} N/A BY DESIGN")
    if not span:
        print("      (no metrics.db here: (3) needs the store)")
    return 0


# G6 item 8: a SPEC concept left off a tab on purpose — listed apart, never as missing
NOT_BUILT_BY_DESIGN = {
    ("tvl_native", "CP Comparability"): "SPEC §10 — chains' TVL in native units would restate price, not deposits "
                                        "(the per-token breakdown is paid); Ether.fi / Sky native units are on A3",
}


def project_inputs(project: str, inputs) -> tuple:
    """The SPEC concept's inputs THIS project's built formula reads (Round G7 item 2a: Chainlink, Ether.fi, Maple and Pendle
    rows were blamed on net_protocol_surplus_usd, Sky's series): a metric outside the project's own metric set
    (config.metrics_for_project — only_projects, archetypes) is another project's input, and a read-time view (METRICS
    view_only) is never stored, so neither can be 'never stored' here."""
    import config as _cfg                                 # noqa: PLC0415
    p = _cfg.PROJECT_BY_NAME.get(project)
    if p is None:
        return tuple(inputs)
    own = set(_cfg.metrics_for_project(p))
    return tuple(m for m in inputs if m in own and not (_cfg.METRICS.get(m) or {}).get("view_only"))


def classify_short_history(row: dict, stored: dict, never: list) -> tuple[str, str]:
    """ROUND G6 item 9: why a Trajectory row has fewer than 5 quarters although an input spans 450+ days — one of
    N/A BY DESIGN · INPUT NEVER STORED · SPLIT WITH NO HISTORICAL DATES · READ-TIME VIEW ONLY · COVERAGE BLOCKED ·
    BUILDER NOT WIRED · GENUINELY LACKS HISTORY (the shortest needed input is under 450 days), with the evidence."""
    why = str(row.get("Reason / route / error") or "")
    low = why.lower()
    if row.get("Status") == "N/A BY DESIGN" or "does not read a trailing window" in low:
        return "N/A BY DESIGN", why[:160]
    if never:
        return "INPUT NEVER STORED", f"{', '.join(never)} has no stored rows (the cell needs it)"
    if "split" in low and ("as at this" in low or "the split that applied" in str(row.get("Column", "")).lower()):
        return "SPLIT WITH NO HISTORICAL DATES", why[:160]
    if "blocked" in low or "unequal coverage" in low or "coverage gap" in low:
        return "COVERAGE BLOCKED", why[:160]
    if "read-time view" in low:
        return "READ-TIME VIEW ONLY", why[:160]
    if min(stored.values(), default=0) < 450 or "forward-only" in low or "source-limited" in low:
        return "GENUINELY LACKS HISTORY", why[:160] or f"shortest input spans {min(stored.values(), default=0)} days"
    return "BUILDER NOT WIRED", why[:160] or "Q0 has a value; the shifted quarters return none"


def gap_routes():
    """ROUND G4 item 7c: the Gap Report's open rows (P3/P4/P6) of the last build grouped by project and by route — the
    route named on the row (the source or read that is configured, and the command that runs it), or NO ROUTE (an
    empty registry stub, no source on file). Aethir, Pendle, Aerodrome, Hyperliquid first. Reads metrics.db's
    gap_report for the newest run; changes nothing."""
    import sqlite3                                        # noqa: PLC0415
    from collections import defaultdict                   # noqa: PLC0415
    import store as _store                                # noqa: PLC0415
    head("GAP ROUTES — open Gap Report rows by project and route (the newest run)")
    if not os.path.exists(_store.DB_PATH):
        print(f"  no store at {_store.DB_PATH}")
        return 0
    con = sqlite3.connect(str(_store.DB_PATH))
    run = con.execute("SELECT run_id FROM gap_report ORDER BY rowid DESC LIMIT 1").fetchone()
    if not run:
        print("  no gap_report rows stored")
        return 0
    rows = con.execute("SELECT priority_label, project, metric, reason, suggestion FROM gap_report WHERE run_id = ? "
                       "AND priority_label NOT LIKE 'P5%'", (run[0],)).fetchall()
    by = defaultdict(lambda: defaultdict(list))
    for pl, proj, metric, reason, sugg in rows:
        low = str(reason or "").lower()
        if "empty stub" in low or "no url on file" in low:
            route = "NO ROUTE — empty registry stub (sources.yaml), no source on file"
        else:
            route = f"ROUTE: {_norm_reason(reason)} -> {str(sugg or '')[:120]}"
        by[proj][(str(pl or '')[:2], route)].append(metric)
    order = [p for p in G4_FIRST if p in by] + sorted(p for p in by if p not in G4_FIRST)
    print(f"  run {run[0]}: {len(rows)} open row(s) in {len(by)} project(s)")
    for p in order:
        print(f"  {p}: {sum(len(v) for v in by[p].values())}")
        for (pl, route), ms in sorted(by[p].items(), key=lambda kv: (kv[0][0], -len(kv[1]))):
            print(f"      {pl} x{len(ms)}  {route}")
            print(f"            {', '.join(sorted(ms))[:300]}")
    return 0


def _not_stale(cfg, con, name: str, metric: str, last: str) -> str:
    """Why an old (project, metric) series is not stale, or "" (Round G5 item 4)."""
    closed = (getattr(cfg, "UNAVAILABLE_BY_KEY", {}) or {}).get((name, metric))
    if closed:
        return f"CLOSED {closed.get('closed_on', '')}: {closed.get('summary', '')}"
    # A BLOCK RECORD CLOSED ON THE PROJECT (Round G7 item 3: Maple pool_release_tokens read CLOSED on the Gap Report —
    # pool_release_tokens_blocked.status — and stale here): the same record, one answer
    blk = (cfg.PROJECT_BY_NAME.get(name) or {}).get(f"{metric}_blocked") or {}
    if str(blk.get("status", "")).upper().startswith("CLOSED"):
        return str(blk["status"])
    if metric == "price_usd_coinbase" and name not in (cfg.CREDIBILITY_XREF.get("coinbase_product") or {}):
        return ("RETIRED ROUTE: no declared Coinbase product since 2026-10-05 (a guessed <SYMBOL>-USD can be another "
                "asset); the rows to 10-05 are the guesses — run_sql CZ removes them")
    origin = cfg.relabelled_from(name, metric) if hasattr(cfg, "relabelled_from") else None
    bt = cfg.burn_total(name) if hasattr(cfg, "burn_total") else None
    if origin:
        legs = (bt["components"] if bt and origin == bt["metric"] else [origin])
        lasts = [r[0] for leg in legs for r in con.execute(
            "SELECT MAX(date) FROM metrics WHERE project = ? AND metric = ?", (name, leg)) if r[0]]
        return (f"READ-TIME VIEW: the workbook shows {metric} as {origin}"
                + (f" (= {' + '.join(legs)})" if len(legs) > 1 else "")
                + (f", inputs through {min(lasts)[:10]}" if lasts else "") + "; the stored rows are superseded")
    # A RETIRED NEARBLOCKS ROUTE (Round G8 item 3f, Jake: "Near noncirculating_nearblocks_tokens last stored 10-13
    # although the tier ran"): /v3/stats was retired on 2026-10-13 (fix round 2 N1: v3 answers circulating == total) and
    # v1 is flat since 2025-08-27 (G6 item 3, Jake: "don't use it") — the tier runs but never reads it, by design
    rs = ((cfg.PROJECT_BY_NAME.get(name) or {}).get("nearblocks") or {}).get("supply_stats_retired") or {}
    if rs.get("metric") == metric:
        return (f"RETIRED ROUTE {rs.get('retired_on')}: NearBlocks {rs.get('path')} — {rs.get('why')}; v1 flat since "
                f"{rs.get('v1_flat_since')} (Jake, G6 item 3: don't use it). Never read; the rows to {last} stand as history")
    # A VIEW-ONLY METRIC IS NEVER STORED (Round G8 item 3e, Jake: "Aethir arr_usd still ends 10-10 … find out why ARR
    # isn't stored"): METRICS view_only series are built at read time — Aethir's arr_usd is the last 3 complete months of
    # customer_revenue_monthly_usd x 4 (Jake, 2026-10-10); the rows stored under it to 10-10 were the dashboard tile,
    # which the build carries to arr_tile_usd. They are superseded, not stale.
    # ONLY A DECLARED ONE: view_only alone is not enough (Aerodrome's filing_managed_lock_tokens is view_only on the
    # sheet and still stored daily by ve_managed — its age is real)
    sup = (getattr(cfg, "SUPERSEDED_BY_VIEW", {}) or {}).get((name, metric))
    if sup:
        return (f"READ-TIME VIEW: {metric} is built at read time ({sup}); never stored since — the stored rows to "
                f"{last} are superseded")
    # THE USD TWIN OF A RELABELLED BUYBACK (Round G7 item 7: Hyperliquid actual_buyback_usd, last stored 09-29, read
    # stale while its tokens twin read as a view): build_workbook._relabel_views prices the tokens view per day
    tok_origin = cfg.relabelled_from(name, "actual_buyback_tokens") if hasattr(cfg, "relabelled_from") else None
    if metric == "actual_buyback_usd" and tok_origin and not cfg.dune_query_declared(name, metric):
        bt0 = cfg.burn_total(name) if hasattr(cfg, "burn_total") else None
        legs = bt0["components"] if bt0 and tok_origin == bt0["metric"] else [tok_origin]
        lasts = [r[0] for leg in legs for r in con.execute(
            "SELECT MAX(date) FROM metrics WHERE project = ? AND metric = ?", (name, leg)) if r[0]]
        return (f"READ-TIME VIEW: the workbook shows actual_buyback_usd as actual_buyback_tokens (= {tok_origin}) x the "
                f"same-day price_usd" + (f", inputs through {min(lasts)[:10]}" if lasts else "")
                + "; the stored rows are superseded")
    if metric == "emissions_tokens" and ((getattr(cfg, "ISSUANCE_PRIMARY", {}) or {}).get(name) or {}).get("kind") \
            == "declared_curve":
        return "READ-TIME VIEW: emissions_tokens is the declared curve at read time (ISSUANCE_PRIMARY); not stored since"
    rej = con.execute("SELECT date, basis, reason FROM review_queue WHERE project = ? AND metric = ? AND action = "
                      "'rejected' AND date > ? ORDER BY date DESC LIMIT 1", (name, metric, last)).fetchone() \
        if _has_table(con, "review_queue") else None
    if rej:
        return f"REJECTED BY ITS BOUND since {last} (latest {rej[0]}): {rej[2]} — {str(rej[1] or '')[:160]}"
    return ""


def _has_table(con, name: str) -> bool:
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone())


def mcap_inputs():
    """ROUND G4 item 2: for each portfolio project, the newest stored row of every market-cap input — price, the
    circulating metric in use and its on-chain legs, the total supply (or its net legs) — with its value, source and
    the time it was READ (fetched_at). Market cap itself is a read-time view (price x the circulating used, same day);
    this shows which input stopped it moving. Reads metrics.db; changes nothing."""
    import sqlite3                                        # noqa: PLC0415
    import config as _cfg                                 # noqa: PLC0415
    import store as _store                                # noqa: PLC0415
    head("MARKET-CAP INPUTS — newest stored row and read time of each input (portfolio projects)")
    if not os.path.exists(_store.DB_PATH):
        print(f"  no store at {_store.DB_PATH}")
        return 0
    con = sqlite3.connect(str(_store.DB_PATH))
    for p in _portfolio_projects():
        name = p["name"]
        circ_m = _cfg.circulating_primary_metric(name)
        spec = _cfg.circulating_onchain(name) or {}
        net = _cfg.TOTAL_SUPPLY_NET.get(name) or {}
        legs = ["price_usd", "market_cap_usd_coingecko", "market_cap_usd", circ_m, "circulating_supply",
                *([spec["total"], *spec.get("subtract", ()), *spec.get("add", ())] if spec.get("total") else []),
                *([net["total"], *net.get("less", ())] if net else ["total_supply"])]
        seen = []
        print(f"\n  {name} (circulating in use: {circ_m}" + (f" = {spec['total']} − {' − '.join(spec.get('subtract', ()))}"
                                                            if spec.get("total") else "") + ")")
        for m in legs:
            if m in seen:
                continue
            seen.append(m)
            r = con.execute("SELECT date, value, source, fetched_at FROM metrics WHERE project = ? AND metric = ? "
                            "ORDER BY date DESC, fetched_at DESC LIMIT 1", (name, m)).fetchone()
            if r is None:
                print(f"    {m:<36} no stored row (a read-time view, or never read)")
            else:
                print(f"    {m:<36} {str(r[0])[:10]}  {float(r[1]):>22,.4f}  read {r[3] or '?'}  {str(r[2])[:70]}")
    print("\n  Market cap on the workbook = price x the circulating used ON ONE DATE: the older of the two inputs above "
          "dates it. PASTE BACK the lines above.")
    return 0


# ===== P2a D6: HYPERLIQUID'S CIRCULATING HANDOVER — BOTH SERIES SIDE BY SIDE, AND THE WALLETS BETWEEN THEM. =====
_HL_LEG_SHORT = {"hypercore_info:tokenDetails.circulatingSupply": "gross",
                 "hypercore_info:tokenDetails.circulatingSupply-hyperevm_burn": "gross-burn",
                 "hypercore_info:tokenDetails.circulatingSupply-exclude_wallets": "net",
                 "hypercore_info:tokenDetails.circulatingSupply-exclude_wallets-hyperevm_burn": "net-burn"}


def _hl_handover_spec() -> tuple[dict, dict, list]:
    """(the handover declaration with its overlap spec, the Hyperliquid project, the declared exclude_wallets)."""
    import config as _cfg                                 # noqa: PLC0415
    p = _cfg.PROJECT_BY_NAME["Hyperliquid"]
    decl = (p.get("series_handover") or {}).get("circulating_supply_used") or {}
    excl = [w for rd in (p.get("node_api") or {}).get("extra_reads") or () for w in rd.get("exclude_wallets") or ()]
    return decl, p, excl


def _hl_store_series(con, metric: str, start: str, end: str) -> dict:
    """{YYYY-MM-DD: (value, source)} for Hyperliquid's `metric` between start and end inclusive (metrics.db)."""
    rows = con.execute("SELECT substr(date, 1, 10), value, source FROM metrics WHERE project = 'Hyperliquid' AND "
                       "metric = ? AND substr(date, 1, 10) BETWEEN ? AND ? ORDER BY date", (metric, start, end))
    return {d: (float(v), str(s or "")) for d, v, s in rows if v is not None}


def hl_wallet_parts(message: str, labels: list[str]) -> dict:
    """{label: (total, spot, staked)} parsed from one run-log line 'excluded_wallets_tokens=...: <label> <total>
    (spot <s> + staked <k>); ...' (fetch/hypercore._circ_less_wallets). A label not in the line is absent, never 0."""
    import re                                             # noqa: PLC0415
    num = r"(-?[\d,]+(?:\.\d+)?)"
    out = {}
    for lab in labels:
        m = re.search(re.escape(lab) + rf" {num} \(spot {num} \+ staked {num}\)", message or "")
        if m:
            out[lab] = tuple(float(g.replace(",", "")) for g in m.groups())
    return out


def _hl_live(url: str, body: dict):
    r = requests.post(url, json=body, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def _hl_live_wallet(url: str, addr: str) -> tuple[float, float, float] | None:
    """(total, spot, staked) HYPE for one address, as fetch/hypercore.wallet_hype reads it (spot + delegated +
    undelegated + pending withdrawal), or None when unread — never 0."""
    try:
        spot = _hl_live(url, {"type": "spotClearinghouseState", "user": addr})
        ds = _hl_live(url, {"type": "delegatorSummary", "user": addr})
        if not isinstance(spot.get("balances"), list) or ds.get("delegated") is None:
            return None
        sp = sum(float(b.get("total") or 0) for b in spot["balances"] if b.get("coin") == "HYPE")
        st = sum(float(ds.get(k) or 0) for k in ("delegated", "undelegated", "totalPendingWithdrawal"))
        return sp + st, sp, st
    except Exception:  # noqa: BLE001
        return None


def hl_attribution(gross: float | None, a: float | None, parts: dict, burn: float | None) -> list[tuple[str, float]]:
    """How tokenDetails' gross circulating exceeds CoinGecko's figure, leg by leg: each declared wallet, the HyperEVM
    burn, and the remainder no primary source names. [] when gross or a is unknown (Unknown is never 0); a wallet or
    burn that is unknown is listed as such and leaves the remainder unformed."""
    if gross is None or a is None:
        return []
    out, known = [], True
    for lab, v in parts.items():
        if v is None:
            known = False
        out.append((lab, v))
    out.append(("HyperEVM burn (zero address on HyperEVM)", burn))
    known = known and burn is not None
    out.append(("UNATTRIBUTED: CoinGecko publishes no wallet list for its figure",
                (gross - a - sum(v for _, v in out if v is not None)) if known else None))
    return out


def hl_circulating_overlap(days: int = 30, live: bool = True):
    """P2a D6 (Jake's run: the declared 2026-10-21 handover circulating_supply_used, CoinGecko -> Hyperliquid's own,
    FAILED its overlap check, +7.04% on 10-27, worst +35.72% on 10-07). Reads metrics.db (read-only) and prints, for the
    last `days` stored days, BOTH SERIES SIDE BY SIDE — a = circulating_supply (CoinGecko), b =
    circulating_supply_first_party — with b - a, the gap, tokenDetails' gross figure, each declared exclusion wallet
    (from the run log line of that day) and the HyperEVM burn, and b's leg. Then the overlap verdict as the build
    computes it, the wallets with their addresses, and (live=True) today's figures from api.hyperliquid.xyz with the
    gap attributed wallet by wallet. Changes nothing."""
    import sqlite3                                        # noqa: PLC0415
    import pandas as pd                                   # noqa: PLC0415
    import store as _store                                # noqa: PLC0415
    head("HYPERLIQUID CIRCULATING — the 2026-10-21 handover's two series side by side, and the wallets between them")
    decl, p, excl = _hl_handover_spec()
    ov = decl.get("overlap") or {}
    a_m, b_m = ov.get("a", "circulating_supply"), ov.get("b", "circulating_supply_first_party")
    print(f"  handover circulating_supply_used, declared {decl.get('declared', '?')}: a = {a_m} (CoinGecko) -> "
          f"b = {b_m} (Hyperliquid's own, net of the declared wallets from 2026-10-11); tolerance "
          f"+/-{ov.get('tolerance_pct', '?')}% over >= {ov.get('min_days', '?')} common days")
    labels = [w["label"] for w in excl]
    print("  THE DECLARED EXCLUSION (config Hyperliquid node_api exclude_wallets, Jake A1 2026-10-11) + the HyperEVM burn:")
    for w in excl:
        print(f"    {w['address']}  {w['label']}  (read {w.get('source_date', '?')}: "
              f"{float(w['read_2026_10_11']):,.2f})" if w.get("read_2026_10_11") is not None else
              f"    {w['address']}  {w['label']}")
    print("    0x0000000000000000000000000000000000000000 on HyperEVM  HyperEVM burn (hyperevm_zero_address_balance)")
    rows_out = {}
    if not os.path.exists(_store.DB_PATH):
        print(f"\n  no store at {_store.DB_PATH} — the side-by-side needs Jake's metrics.db")
    else:
        con = sqlite3.connect(f"file:{_store.DB_PATH}?mode=ro", uri=True)
        try:
            last = con.execute("SELECT max(substr(date, 1, 10)) FROM metrics WHERE project = 'Hyperliquid' AND metric "
                               "IN (?, ?)", (a_m, b_m)).fetchone()[0]
            if not last:
                print(f"\n  the store holds no Hyperliquid {a_m} or {b_m} row")
            else:
                start = str((pd.Timestamp(last) - pd.Timedelta(days=days - 1)).date())
                ser = {m: _hl_store_series(con, m, start, last) for m in
                       (a_m, b_m, "circulating_supply_tokendetails", "excluded_wallets_tokens",
                        "excluded_wallets_tokens_replay", "hyperevm_zero_address_balance")}
                parts = {}
                if _has_table(con, "run_log"):
                    for ts, msg in con.execute(
                            "SELECT ts, message FROM run_log WHERE project = 'Hyperliquid' AND message LIKE "
                            "'excluded_wallets_tokens=%' AND substr(ts, 1, 10) BETWEEN ? AND ? ORDER BY ts",
                            (start, last)):
                        got = hl_wallet_parts(msg, labels)
                        if got:
                            parts[str(ts)[:10]] = got        # the day's last read wins
                short = [lab.split(" (")[0] for lab in labels]
                print(f"\n  {'date':<10} {'a CoinGecko':>15} {'b first-party':>15} {'b - a':>13} {'gap':>8} "
                      f"{'tokenDetails':>15} " + " ".join(f"{s[:16]:>16}" for s in short)
                      + f" {'EVM burn':>11}  b's leg")
                fmt = (lambda v, w=15: f"{v:>{w},.0f}" if v is not None else f"{'unread':>{w}}")
                for d in sorted(set().union(*(set(s) for s in ser.values()))):
                    a = (ser[a_m].get(d) or (None,))[0]
                    b, bsrc = ser[b_m].get(d) or (None, "")
                    g = (ser["circulating_supply_tokendetails"].get(d) or (None,))[0]
                    burn = (ser["hyperevm_zero_address_balance"].get(d) or (None,))[0]
                    pw = parts.get(d) or {}
                    gap = (b / a - 1) * 100 if a and b is not None else None
                    rows_out[d] = {"a": a, "b": b, "gross": g, "burn": burn, "parts": pw, "gap": gap}
                    print(f"  {d:<10} {fmt(a)} {fmt(b)} {fmt(b - a if a is not None and b is not None else None, 13)} "
                          + (f"{gap:>+7.2f}%" if gap is not None else f"{'—':>8}") + f" {fmt(g)} "
                          + " ".join(fmt((pw.get(lab) or (None,))[0], 16) for lab in labels)
                          + f" {fmt(burn, 11)}  {_HL_LEG_SHORT.get(bsrc, bsrc[:40] or '—')}")
                av = sorted({round(v[0]) for v in ser[a_m].values()})
                if av:
                    since = con.execute("SELECT min(substr(date, 1, 10)) FROM metrics WHERE project = 'Hyperliquid' "
                                        "AND metric = ? AND round(value) = ?", (a_m, av[-1])).fetchone()[0] \
                        if len(av) == 1 else None
                    print(f"\n  a ({a_m}) took {len(av)} distinct value(s) over the window"
                          + (f" — {av[0]:,} on every stored day, the same figure since {since}: CoinGecko's count is "
                             f"static, so b - a moves with Hyperliquid's figure alone" if len(av) == 1 else ""))
                if ser["excluded_wallets_tokens_replay"]:
                    d = max(ser["excluded_wallets_tokens_replay"])
                    print(f"  excluded_wallets_tokens_replay (the two wallets replayed from their ledgers) on {d}: "
                          f"{ser['excluded_wallets_tokens_replay'][d][0]:,.2f}")
                if not parts:
                    print("  the run log holds no per-wallet line in the window: the per-wallet columns are unread "
                          "(excluded_wallets_tokens holds their sum)")
                # THE VERDICT AS THE BUILD COMPUTES IT, on every common day the store holds (not only the window)
                import build_workbook as bw                    # noqa: PLC0415
                full = {m: pd.read_sql("SELECT date, value FROM metrics WHERE project = 'Hyperliquid' AND metric = ? "
                                       "ORDER BY date", con, params=(m,)) for m in (a_m, b_m)}
                res = bw.handover_overlap({("Hyperliquid", m): g for m, g in full.items()}, "Hyperliquid", ov)
                print(f"\n  {res.get('text', '')}")
                pre = [d for d, r in rows_out.items() if d < "2026-10-11" and r["gap"] is not None]
                if pre:
                    print("  Days before 2026-10-11 hold b on its gross leg (the Foundation and Grants wallets still "
                          "inside it, decision A1 applies from 2026-10-11): their gap is that step, not CoinGecko's.")
        finally:
            con.close()
    if not live:
        return 0
    # ===== LIVE NOW (api.hyperliquid.xyz info + the HyperEVM RPC; read-only, no key) =====
    url = (p.get("node_api") or {}).get("endpoint") or "https://api.hyperliquid.xyz/info"
    print(f"\n  LIVE NOW ({_now_utc()}), {url}:")
    td = None
    try:
        meta = _hl_live(url, {"type": "spotMeta"})
        tid = next(t["tokenId"] for t in meta.get("tokens") or () if t.get("name") == "HYPE")
        td = _hl_live(url, {"type": "tokenDetails", "tokenId": tid})
    except Exception as e:  # noqa: BLE001
        print(f"    tokenDetails unread — {str(e)[:160]}")
    gross = float(td["circulatingSupply"]) if td and td.get("circulatingSupply") is not None else None
    if td:
        print(f"    tokenDetails: totalSupply {float(td['totalSupply']):,.2f}, circulatingSupply {gross:,.2f}, "
              f"futureEmissions {float(td.get('futureEmissions') or 0):,.2f}")
        print("    ALREADY OUT of circulatingSupply (tokenDetails.nonCirculatingUserBalances, Hyperliquid's own list):")
        for addr, bal in td.get("nonCirculatingUserBalances") or ():
            print(f"      {addr}  {float(bal):,.2f}")
    wparts = {}
    for w in excl:
        got = _hl_live_wallet(url, w["address"])
        wparts[w["label"]] = got[0] if got else None
        print(f"    {w['address']}  {w['label']}: " + (f"{got[0]:,.2f} (spot {got[1]:,.2f} + staked {got[2]:,.2f})"
                                                    if got else "unread"))
    burn = None
    evm = next((r for r in (p.get("node_api") or {}).get("extra_reads") or ()
                if r.get("shape") == "evm_native_balance" and r.get("subtract_from_supply")), None)
    for ep in (evm or {}).get("endpoints") or ():
        try:
            j = _hl_live(ep, {"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [evm["address"], "latest"]})
            burn = int(j["result"], 16) / 1e18
            break
        except Exception:  # noqa: BLE001
            continue
    print(f"    HyperEVM burn {evm['address'] if evm else '?'}: " + (f"{burn:,.2f}" if burn is not None else "unread"))
    a_day = max((d for d, r in rows_out.items() if r["a"] is not None), default=None)
    a_now = rows_out[a_day]["a"] if a_day else None
    net = (gross - sum(wparts.values()) - burn) if gross is not None and burn is not None \
        and all(v is not None for v in wparts.values()) else None
    print(f"    b now = {gross:,.2f} - the declared wallets - the burn = " if gross is not None else "    b now = ",
          end="")
    print(f"{net:,.2f}" if net is not None else "unformed (an input is unread)")
    if a_now is None:
        print("    a (CoinGecko) is not in the store here: the attribution below needs it — unformed")
        return 0
    print(f"    a = the store's CoinGecko circulating on {a_day}: {a_now:,.2f}"
          + (f"; b / a - 1 = {(net / a_now - 1) * 100:+.2f}%" if net is not None else ""))
    att = hl_attribution(gross, a_now, wparts, burn)
    if att:
        print(f"    WHY tokenDetails' gross ({gross:,.2f}) exceeds CoinGecko ({a_now:,.2f}) by {gross - a_now:,.2f}:")
        for lab, v in att:
            print(f"      {lab:<64} " + (f"{v:>16,.2f}  ({v / a_now * 100:+.2f}% of a)" if v is not None
                                         else f"{'unread':>16}"))
    return 0


def env_keys():
    """ROUND G3 item 13 (Jake 2026-10-18): each key .env can hold — PRESENT or ABSENT, never its value — what its
    absence disables and the tiers it affects (config.ENV_KEYS). Also validates ALCHEMY_API_KEY's shape. Returns 0."""
    import config as _cfg                                 # noqa: PLC0415
    from fetch.chain import alchemy_key_problem          # noqa: PLC0415
    head("ENV KEYS — present / absent (values are never printed)")
    for k, ok, what, tiers in _cfg.env_keys_status():
        print(f"  {k:<20} {'PRESENT' if ok else 'ABSENT ':<7}" + ("" if ok else f" — disables: {what}")
              + (f" [tiers: {', '.join(tiers)}]" if tiers else ""))
    problem = alchemy_key_problem()
    if problem:
        print(f"  !! {problem}")
    print(f"  {_cfg.env_keys_line()}")
    print("  A tier skipped only for an absent key reads as a CONFIG gap in the run summary, not as FAILED.")
    return 0


def aero_migration():
    """ROUND G3 item 9 (Aerodrome v3 cutover, 2026-10-22): is aero_migration.json complete? Prints launched, each address
    (minter, voting_escrow, token, migration), voting_rewards_factory, deploy_block, source_url and verified, and what is
    missing (fetch.validate._migration_switch_missing, with voting_rewards_factory and deploy_block REQUIRED here). Never
    writes an address. Returns 1 when incomplete (the process exits non-zero when this check is run alone)."""
    import pandas as _pd                                  # noqa: PLC0415
    import config as _cfg                                 # noqa: PLC0415
    from fetch.validate import _migration_switch_missing  # noqa: PLC0415
    m = _cfg.AERODROME_MIGRATION
    head(f"AERODROME MIGRATION — {m['switch_file']} (cutover {m['cutover_utc']}; RUNBOOK 11bx / 11cb)")
    st = _cfg.aerodrome_migration_state()
    if not st:
        print(f"  {m['switch_file']} is ABSENT. Fill it from Aero's own launch-day publication (RUNBOOK 11bx) — never "
              f"from a guess.")
        print("  INCOMPLETE (exit 1)")
        return 1
    if st.get("unreadable"):
        print(f"  {m['switch_file']} is not valid JSON: {st['unreadable']}")
        print("  INCOMPLETE (exit 1)")
        return 1
    addrs = st.get("addresses") or {}
    print(f"  launched: {st.get('launched')!r}   verified: {st.get('verified')!r}")
    print(f"  source_url: {st.get('source_url')!r}")
    for k in ("minter", "voting_escrow", "token", "migration"):
        print(f"  addresses.{k:<14} {addrs.get(k)!r}")
    print(f"  voting_rewards_factory: {st.get('voting_rewards_factory')!r}   deploy_block: {st.get('deploy_block')!r}")
    # P2a D2: every launch chain — its token and escrows, or the named gap the file records (never a blank)
    ct = {str(k).lower(): v for k, v in (st.get("chain_tokens") or {}).items()}
    gaps = {str(k).lower(): v for k, v in (st.get("chain_tokens_gaps") or {}).items()}
    for ch in m.get("launch_chains") or ():
        if ch == "base":
            continue
        esc = [e.get("address") for e in st.get("bridge_escrows") or () if str(e.get("chain", "")).lower() == ch]
        print(f"  chain_tokens.{ch:<10} " + (f"{ct[ch]!r}   bridge_escrows: {esc or 'none'}" if ch in ct else
                                              f"none — {gaps.get(ch) or 'NO REASON RECORDED'}"))
    day = _pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    missing = list(_migration_switch_missing(st, day))
    if st.get("launched") is not True:
        missing.insert(0, "launched is not true")
    for k in ("voting_rewards_factory", "deploy_block"):
        if st.get(k) in (None, "") and not any(x.startswith(k) for x in missing):
            missing.append(f"{k} is missing (required: the epoch read finds the VotingRewardsManagers from it)")
    if missing:
        for x in missing:
            print(f"  MISSING: {x}")
        print("  INCOMPLETE (exit 1)")
        return 1
    print("  COMPLETE — the v3 reader (fetch/aero_v3.py) reads from these on the next run")
    park = _cfg.aerodrome_park_reason(st, day)
    print(f"  {park or 'NOT PARKED — every unpark condition holds (config.aerodrome_park_reason)'}")
    return 0


def near_wallet_inflow_days():
    """ROUND G3 item 6 (Jake 2026-10-18): NEAR's stage 1 (wallet_inflow_days, dry run 242.37 GB) under the NEW month's
    budget. Refuses before 2026-11-01 and after 2026-11-07 (October: 644.0 of 900 GB used, 216.7 GB left). Dry-runs,
    then runs only when the bytes fit monthly_budget − used − the top-up reserve (NearBigQuery._reserve, the existing
    rule) and the per-query cap, with maximum_bytes_billed = the dry run; saves the day list (data/near) and never runs
    again once done. The one-stage all-time query (2,001.57 GB) is never run by any code path. daily_run.ps1 step 2c.
    R13.1 (Jake 2026-11-19): STAGE 2 NEVER FOLLOWS FROM HERE. When the day list is there this says, in one line, that
    stage 2 is waiting for Jake's approval, and returns — it calls nothing and bills nothing, approved or not. Stage 2
    starts only from its own command (near_stage2) under a dated approval in config (config.near_stage2_refusal)."""
    import json as _json                                  # noqa: PLC0415
    from pathlib import Path                              # noqa: PLC0415
    import pandas as pd                                   # noqa: PLC0415
    import config as _cfg                                 # noqa: PLC0415
    from fetch.near_bigquery import NearBigQuery          # noqa: PLC0415
    w = _cfg.NEAR_STAGE1_WINDOW
    head(f"NEAR STAGE 1 — wallet_inflow_days, scheduled {w['from']}..{w['to']} under that month's budget")
    done_file = Path(__file__).resolve().parent / "data" / "near" / "wallet_inflow_days.json"
    if done_file.exists():
        print(f"  DONE already ({done_file.name}) — not run again.")
        print("  " + near_stage2_waiting_line(done_file))        # R13.1: one line; stage 2 is never started from here
        return 0
    day = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    if not (pd.Timestamp(w["from"]) <= day <= pd.Timestamp(w["to"])):
        print(f"  NOT RUN: today {day.date()} is outside {w['from']}..{w['to']} ({w['why']}).")
        return 0
    spec = _cfg.PROJECT_BY_NAME["Near"]["near_bigquery"]
    nb = NearBigQuery()
    client, why = nb._client(spec)
    if client is None:
        print(f"  NOT RUN: no BigQuery client — {why}")
        return 0
    from fetch.base import FetchOutput                    # noqa: PLC0415
    here = Path(__file__).resolve().parent / "sql" / "near"
    yday = day - pd.Timedelta(days=1)
    p1 = {"d0": pd.Timestamp("2025-09-22").date(), "d1": yday.date()}
    st = nb._load()
    out = FetchOutput()
    # THE EXISTING RULE, NOT A NEW ONE: NearBigQuery._run with backfill=True dry-runs, refuses over the per-query cap,
    # holds the job unless it fits budget − used − the month's top-up reserve, caps billing at the dry run, and books
    # what was billed in the month's ledger
    rows = nb._run(client, "NEAR stage 1 wallet_inflow_days", (here / "bigquery_wallet_inflow_days.sql").read_text(),
                   p1, spec, st, out, "Near", backfill=True)
    for e in out.log:
        print(f"  {e.status.upper()}: {e.message}")
    print(f"  {nb._quota_line(spec, nb._load())}")
    if rows is None:
        print("  NOT RUN this time (see above); the next scheduled day in the window tries again.")
        return 0
    days = sorted({str(r["day"]) for r in rows})
    done_file.parent.mkdir(parents=True, exist_ok=True)
    done_file.write_text(_json.dumps({"ran_on": str(day.date()), "days": days}))
    print(f"  RUN: {len(days)} day(s) with a native TRANSFER in to the three wallets; saved {done_file.name}. Stage 2 "
          f"(args on those days) does NOT follow: it waits for Jake's dated approval (config.NEAR_STAGE2_APPROVAL) and "
          f"`{_cfg.NEAR_STAGE2_APPROVAL['command']}` (R13.1). The one-stage all-time query never runs.")
    return 0


NEAR_INFLOW_REF_DAY = "2026-10-13"      # the three references' as_of (revenue.near.org, read 2026-10-13)


_NEAR_STAGE2_COMMAND = False     # R13.1: True only when main() was given the check name `near_stage2`, exactly


def _near_stage2_state(done_file):
    """(already done?, stage 1's day, days in the list) — reads the two files, nothing else."""
    import json as _json                                  # noqa: PLC0415
    from pathlib import Path                              # noqa: PLC0415
    done = Path(done_file).with_name("wallet_inflows_alltime.json").exists()
    try:
        got = _json.loads(Path(done_file).read_text())
    except (OSError, ValueError):
        got = {}
    return done, got.get("ran_on"), len(got.get("days") or ())


def near_stage2_waiting_line(done_file, explicit_command: bool = False) -> str:
    """R13.1: the ONE line a run prints when it finds stage 1's day list — stage 2 is done already, or it is waiting
    and why (config.near_stage2_refusal). It reads two local files and config; it calls nothing and bills nothing."""
    import pandas as pd                                   # noqa: PLC0415
    import config as _cfg                                 # noqa: PLC0415
    done, ran_on, n = _near_stage2_state(done_file)
    if done:
        return "STAGE 2 DONE already (wallet_inflows_alltime.json)."
    why = _cfg.near_stage2_refusal(explicit_command, pd.Timestamp.now(tz="UTC").date(), ran_on)
    return (f"{_cfg.NEAR_STAGE2_WAITING} — the day list is saved ({n} day(s), stage 1 ran {ran_on}); "
            f"{why or 'approved, and the command was given'}. Nothing run, nothing billed.")


def near_stage2():
    """R13.1 (Jake 2026-11-19: "stage 2 must NOT follow automatically. Change it so it can't"). THE ONLY WAY STAGE 2
    STARTS: this check typed by its exact name (`python check_offline_items.py near_stage2`) AND a dated approval in
    config (NEAR_STAGE2_APPROVAL: approved True, approved_by, approved_on — not in the future, not before the day stage 1
    saved its list). Run with every check, by a prefix, or without the approval, it prints the waiting line and bills
    nothing. The presence of the day list is never enough."""
    from pathlib import Path                              # noqa: PLC0415
    head("NEAR STAGE 2 — the three wallets' all-time inflows on stage 1's days; only on Jake's dated approval AND this "
         "command")
    done_file = Path(__file__).resolve().parent / "data" / "near" / "wallet_inflow_days.json"
    if not done_file.exists():
        print(f"  NOT RUN: stage 1 has not saved its day list ({done_file.name}) — stage 1 is run by hand first "
              f"(near_wallet_inflow_days). Nothing billed.")
        return 0
    return near_wallet_inflows_stage2(done_file, explicit_command=_NEAR_STAGE2_COMMAND)


def near_wallet_inflows_stage2(done_file, explicit_command: bool = False) -> int:
    """ROUND G8 item 4c (Jake 2026-10-20: wire the BigQuery receipt_actions TRANSFER route for the three accounts'
    all-time inflows). Stage 2 (sql/near/bigquery_wallet_inflows.sql: native TRANSFER deposits on stage 1's days + wNEAR
    ft_events) runs ONCE under the same rule — dry run, refused over the per-query cap, held unless it fits budget − used
    − the month's top-up reserve, billing capped — cut at NEAR_INFLOW_REF_DAY so it is the same span as the references,
    and saves data/near/wallet_inflows_alltime.json, which the three references read (references route `near_inflow`).
    Never re-run once saved. R13.1: IT NEVER FOLLOWS STAGE 1 BY ITSELF — refused here, before any client is made, unless
    config.near_stage2_refusal(explicit_command, today, stage 1's day) is None (the dated approval AND the command)."""
    import json as _json                                  # noqa: PLC0415
    from pathlib import Path                              # noqa: PLC0415
    import pandas as pd                                   # noqa: PLC0415
    import config as _cfg                                 # noqa: PLC0415
    from fetch.base import FetchOutput                    # noqa: PLC0415
    from fetch.near_bigquery import NearBigQuery          # noqa: PLC0415
    out_file = Path(done_file).with_name("wallet_inflows_alltime.json")
    if out_file.exists():
        print(f"  STAGE 2 DONE already ({out_file.name}).")
        return 0
    # R13.1: the gate — before the day list is used, before a client exists
    _done, ran_on, _n = _near_stage2_state(done_file)
    if _cfg.near_stage2_refusal(explicit_command, pd.Timestamp.now(tz="UTC").date(), ran_on) is not None:
        print("  " + near_stage2_waiting_line(done_file, explicit_command))
        return 0
    print(f"  APPROVED by {_cfg.NEAR_STAGE2_APPROVAL['approved_by']} on {_cfg.NEAR_STAGE2_APPROVAL['approved_on']} "
          f"(config.NEAR_STAGE2_APPROVAL) and started by its command.")
    cut = pd.Timestamp(NEAR_INFLOW_REF_DAY)
    days = [d for d in _json.loads(Path(done_file).read_text()).get("days") or () if pd.Timestamp(d) <= cut]
    if not days:
        print("  STAGE 2 NOT RUN: stage 1 found no day on or before the references' date")
        return 0
    spec = _cfg.PROJECT_BY_NAME["Near"]["near_bigquery"]
    nb = NearBigQuery()
    client, why = nb._client(spec)
    if client is None:
        print(f"  STAGE 2 NOT RUN: no BigQuery client — {why}")
        return 0
    here = Path(__file__).resolve().parent / "sql" / "near"
    out = FetchOutput()
    rows = nb._run(client, "NEAR stage 2 wallet_inflows_alltime", (here / "bigquery_wallet_inflows.sql").read_text(),
                   {"d0": pd.Timestamp("2025-09-22").date(), "d1": cut.date(),
                    "days": [pd.Timestamp(d).date() for d in days]}, spec, nb._load(), out, "Near", backfill=True)
    for e in out.log:
        print(f"  {e.status.upper()}: {e.message}")
    if rows is None:
        print(f"  STAGE 2 NOT RUN this time (see above); nothing billed. No run tries again by itself: give the "
              f"command again (`{_cfg.NEAR_STAGE2_APPROVAL['command']}`).")
        return 0
    acc: dict = {}
    for r in rows:
        a = acc.setdefault(str(r["account_id"]), {"through": str(cut.date()), "total_near": 0.0})
        a[str(r["token"])] = float(r["amount_near"])
        a["total_near"] += float(r["amount_near"])
    out_file.write_text(_json.dumps(acc, indent=1, sort_keys=True))
    print(f"  STAGE 2 RUN: all-time inflow to {cut.date()} — "
          + "; ".join(f"{k} {v['total_near']:,.2f} NEAR" for k, v in sorted(acc.items())) + f"; saved {out_file.name}")
    return 0


def worldmobile_probe():
    """ROUND G3 item 7 (Jake 2026-10-18): World Mobile Chain through Alchemy (worldmobilechain-mainnet) — chainId, the
    head, and eth_getCode / totalSupply() at the WMTX addresses config holds (World Mobile's own, per each entry's
    source). Prints what is served; WIRES NOTHING. total_supply_gross misses Cardano (650,787,233.25, Koios) and the
    Base re-issue; this says whether WorldMobile Chain carries a third leg."""
    import config as _cfg                                 # noqa: PLC0415
    from fetch.chain import alchemy_url, rpc_host        # noqa: PLC0415
    head("WORLD MOBILE CHAIN — via Alchemy (worldmobilechain-mainnet); nothing is wired from this")
    url = alchemy_url("worldmobilechain")
    if not url:
        print("  NOT TRIED: no Alchemy key in .env (ALCHEMY_API_KEY)")
        return 0
    host = rpc_host(url)

    def rpc(method, params):
        r = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=TIMEOUT)
        j = r.json()
        if "result" not in j:
            raise RuntimeError(str(j.get("error"))[:160])
        return j["result"]
    try:
        cid, head_b = int(rpc("eth_chainId", []), 16), int(rpc("eth_blockNumber", []), 16)
    except Exception as e:  # noqa: BLE001
        print(f"  NOT SERVED / NOT REACHED by {host}: {str(e)[:200]}")
        return 0
    print(f"  {host}: chainId {cid}, head block {head_b:,}")
    p = _cfg.PROJECT_BY_NAME["World Mobile"]
    seen = set()
    for key, c in (p.get("contracts") or {}).items():
        a = str(c.get("address") or "")
        if not a.startswith("0x") or a.lower() in seen:
            continue
        seen.add(a.lower())
        try:
            code = rpc("eth_getCode", [a, "latest"])
            if code in ("0x", "0x0"):
                print(f"  {a} ({key}): NO CODE on WorldMobile Chain")
                continue
            ts = int(rpc("eth_call", [{"to": a, "data": "0x18160ddd"}, "latest"]), 16)
            dec = int(rpc("eth_call", [{"to": a, "data": "0x313ce567"}, "latest"]), 16)
            print(f"  {a} ({key}): code present; totalSupply() = {ts / 10 ** dec:,.4f} (decimals {dec}) — a candidate "
                  f"leg, NOT wired (source of the address: {c.get('source') or c.get('provenance') or 'see config'})")
        except Exception as e:  # noqa: BLE001
            print(f"  {a} ({key}): read refused — {str(e)[:160]}")
    print("  PASTE BACK the lines above; wiring waits for them.")
    return 0


# ===== R17 (Jake 2026-11-23): GEODNET's wallets against the circulating rule; Plume's two week-on-week moves =====
def _safe_state(addr: str, chain: str) -> str:
    """Who can move a wallet, read from the chain: 'Safe <version>, <t>-of-<n> (owners …)', 'contract, not a Safe
    (<n> bytes)', 'externally owned account (nonce <n>)' or 'UNREAD'."""
    code = _raw_code(addr, chain)
    if code is None:
        return "UNREAD"
    if len(code) <= 2:
        n = None
        for url in _rpcs_for(chain):
            try:
                n = int(rpc(url, "eth_getTransactionCount", [addr, "latest"])["result"], 16)
                break
            except Exception:  # noqa: BLE001
                continue
        return "externally owned account (one key" + (f"; nonce {n:,})" if n is not None else ")")
    thr = _uint(addr, "0x" + _sel("getThreshold()"), chain)
    own, _ = eth_call(addr, "0x" + _sel("getOwners()"), chain=chain)
    if not thr or not own or len(own) < 130:
        return f"contract, not a Safe ({(len(code) - 2) // 2} bytes)"
    n = int(own[66:130], 16)
    owners = ["0x" + own[130 + 64 * i + 24:130 + 64 * (i + 1)] for i in range(n)]
    return f"Safe, {thr}-of-{n} (owners {', '.join(o[:10] + '…' for o in owners)})"


def geod_rule_read():
    """R17: every wallet GEODNET's circulating used to subtract, read live and set against the rule (out of circulating
    only if unreleased AND nobody can move it AND it earns nothing), then CoinGecko's figure by wallet."""
    import config                                          # noqa: PLC0415
    import requests                                        # noqa: PLC0415
    head("GEODNET — the wallets its circulating subtracted, against the rule; CoinGecko's gap by wallet (R17)")
    rd = config.GEODNET_RULE_READ
    total = _uint(GEOD_POLYGON, "0x" + _sel("totalSupply()"), "polygon")
    dead = _bal(GEOD_POLYGON, "0x000000000000000000000000000000000000dEaD", "polygon")
    if total is None or dead is None:
        print("  UNREACHABLE — no Polygon RPC answered totalSupply() / balanceOf(dead).")
        return 0
    total, dead = total / 1e18, dead / 1e18
    sol = None
    try:
        sol = float(rpc("https://api.mainnet-beta.solana.com", "getTokenAccountBalance",
                        [GEODNET_SOL_BURN_ACCOUNT])["result"]["value"]["uiAmountString"])
    except Exception as e:  # noqa: BLE001
        print(f"  Solana burn account UNREAD — {str(e)[:120]}")
    print(f"  total supply {total:,.2f}   burned: Polygon dead {dead:,.2f}" + (f" + Solana {sol:,.2f}" if sol is not None else ""))
    legs = 0.0
    bal = {}
    for role, addr, was, _who, metric in rd["wallets"]:
        b = _bal(GEOD_POLYGON, addr, "polygon")
        b = None if b is None else b / 1e18
        bal[role] = b
        legs += b or 0.0
        print(f"  {role:<20} {addr}  {('%15s' % f'{b:,.2f}') if b is not None else 'UNREAD':>15}  {_safe_state(addr, 'polygon')}"
              f"  -> can be moved: IN circulating, off the float ({metric}; {was:,.2f} on {rd['read_on']})")
    extra = "0x47c8ebecfa390a59b0e127c9178e936a4ada907d"
    xb = _bal(GEOD_POLYGON, extra, "polygon")
    xb = None if xb is None else xb / 1e18
    print(f"  {'(not in our set)':<20} {extra}  {('%15s' % f'{xb:,.2f}') if xb is not None else 'UNREAD':>15}  {_safe_state(extra, 'polygon')}"
          f"  -> CoinGecko leaves it out; INFERRED (funded by the Investor Safe), not wired")
    if sol is None or None in bal.values():
        print("  NOT COMPLETE — a read is missing; no figure is formed (unknown is never 0).")
        return 0
    rule = total - dead - sol
    print(f"  circulating under the rule = total - burned = {rule:,.2f}   (the old basis, less the seven wallets: {rule - legs:,.2f})")
    try:
        j = requests.get("https://api.coingecko.com/api/v3/coins/geodnet",
                         params={"localization": "false", "tickers": "false", "community_data": "false",
                                 "developer_data": "false"}, headers={"User-Agent": "token-metrics-check/1.0"},
                         timeout=30).json()["market_data"]
        cg, cgt = float(j["circulating_supply"]), float(j["total_supply"])
    except Exception as e:  # noqa: BLE001
        print(f"  CoinGecko UNREAD — {str(e)[:120]} (retry in a minute: the free route throttles)")
        return 0
    named = (bal["Mining"] or 0.0) + (bal["Ecosystem"] or 0.0) + (xb or 0.0)
    print(f"  CoinGecko: total {cgt:,.2f} (ours {rule:,.2f}: {cgt / rule - 1:+.4%}), circulating {cg:,.2f}")
    print(f"  CoinGecko leaves out {cgt - cg:,.2f}; Mining + Ecosystem + {extra[:10]}… = {named:,.2f}; "
          f"not named {cgt - cg - named:,.2f} ({abs(cgt - cg - named) / (rule - cg):.2%} of the gap)")
    print(f"  ours under the rule vs CoinGecko: {rule / cg - 1:+.2%} — a rule-basis difference (three wallets that can be "
          f"moved); the old basis vs CoinGecko: {(rule - legs) / cg - 1:+.2%}")
    return 0


def plume_rwa_points():
    """R17: DefiLlama's RWA-category protocols on Plume — each /protocol TVL list's last points (a 00:00 daily point and
    a 'current' point), and the day's sum read one value a protocol (fetch.llama._daily_tvl) beside every point summed."""
    import config                                          # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    import requests                                        # noqa: PLC0415
    from fetch.llama import DefiLlama                      # noqa: PLC0415
    head("Plume — rwa_defillama_usd: the last points of each RWA protocol, one value a day vs every point summed (R17)")
    chain = config.PROJECT_BY_NAME["Plume"]["defillama_chain"]
    hd = {"User-Agent": "token-metrics-check/1.0"}
    try:
        ps = requests.get("https://api.llama.fi/protocols", headers=hd, timeout=60).json()
    except Exception as e:  # noqa: BLE001
        print(f"  UNREACHABLE — {str(e)[:120]}")
        return 0
    rwa = [q for q in ps if str(q.get("category", "")).lower() in ("rwa", "rwa lending") and chain in (q.get("chains") or [])]
    one, every = {}, {}
    for q in rwa:
        try:
            pts = (requests.get(f"https://api.llama.fi/protocol/{q['slug']}", headers=hd, timeout=90).json()
                   .get("chainTvls") or {}).get(chain, {}).get("tvl") or []
        except Exception as e:  # noqa: BLE001
            print(f"  {q['slug']}: UNREAD — {str(e)[:100]}: no sum is formed")
            return 0
        print(f"  {q['slug']:<22}" + "  ".join(f"{pd.Timestamp(int(p['date']), unit='s'):%m-%d %H:%M} {float(p['totalLiquidityUSD']):>10,.0f}"
                                            for p in pts[-3:]))
        for d, v in DefiLlama._daily_tvl(pts).items():
            one[d] = one.get(d, 0.0) + v
        for p in pts:
            d = pd.Timestamp(int(p["date"]), unit="s").normalize()
            every[d] = every.get(d, 0.0) + float(p["totalLiquidityUSD"])
    for d in sorted(one)[-9:]:
        flag = "" if abs(every[d] - one[d]) < 1 else f"   <- every point summed: {every[d]:,.0f} ({every[d] / one[d] - 1:+.0%})"
        print(f"  {d.date()}  one value a protocol {one[d]:>12,.0f}{flag}")
    print(f"  {len(rwa)} RWA-category protocol(s) on {chain}; today's row is the one-call /protocols sum "
          f"{sum(float((q.get('chainTvls') or {}).get(chain) or 0) for q in rwa):,.0f}")
    return 0


def plume_rwa_issuers():
    """R18: Plume's RWA figure by the declared issuer list (config.RWA_ISSUERS) — each issuer's figure today from
    yields.llama.fi/pools or /protocols, the list's sum, DefiLlama's RWA-category sum beside it, and what is on Plume
    but not on the list. Read-only."""
    import config                                          # noqa: PLC0415
    import requests                                        # noqa: PLC0415
    head("Plume — rwa_defillama_usd by the declared issuer list (R18): where each issuer sits today")
    spec = config.RWA_ISSUERS["Plume"]
    chain, hd = spec["chain"], {"User-Agent": "token-metrics-check/1.0"}
    try:
        ps = requests.get("https://api.llama.fi/protocols", headers=hd, timeout=90).json()
        pools = requests.get("https://yields.llama.fi/pools", headers=hd, timeout=90).json().get("data") or []
    except Exception as e:  # noqa: BLE001
        print(f"  UNREACHABLE — {str(e)[:120]}")
        return 0
    by = {str(q.get("slug")): q for q in ps}
    on = [q for q in pools if q.get("chain") == chain]
    total, unread = 0.0, []
    for it in spec["issuers"]:
        q = by.get(it["slug"]) or {}
        if it["read"] == "yields":
            mine = [x for x in on if x.get("project") == it["slug"]]
            gone = [i for i in it.get("pools", ()) if i not in {x.get("pool") for x in mine}]
            v = sum(float(x["tvlUsd"]) for x in mine) if mine and not gone and all(x.get("tvlUsd") is not None for x in mine) else None
            where = f"yields: {len(mine)} pool(s)" + (f", declared pool {gone[0][:8]} NOT LISTED" if gone else "")
        else:
            v = (q.get("chainTvls") or {}).get(chain)
            where = "/protocols chainTvls"
        if v is None:
            unread.append(it["slug"])
        else:
            total += float(v)
        print(f"  {it['slug']:<22} category {str(q.get('category')):<12} module {str(q.get('module'))[:18]:<18} "
              f"{'UNREAD' if v is None else format(float(v), '>14,.0f')}  ({where})")
    if unread:
        print(f"  UNREAD: {', '.join(unread)} — no sum is formed (the run stores nothing for the day)")
    else:
        print(f"  the list's sum today {total:,.0f}")
    cat = [q for q in ps if str(q.get("category", "")).lower() in ("rwa", "rwa lending") and chain in (q.get("chains") or [])]
    print(f"  DefiLlama's RWA category on {chain} (cross-check row rwa_defillama_category_usd): "
          f"{sum(float((q.get('chainTvls') or {}).get(chain) or 0) for q in cat):,.0f} over {len(cat)} protocol(s)")
    listed = {it["slug"] for it in spec["issuers"]}
    print("  on the chain, not on the list:")
    other = {}
    for x in on:
        if x.get("project") not in listed:
            other[x["project"]] = other.get(x["project"], 0.0) + float(x.get("tvlUsd") or 0)
    for slug, v in sorted(other.items(), key=lambda kv: -kv[1]):
        print(f"    yields  {slug:<22} {v:>14,.0f}  category {(by.get(slug) or {}).get('category')}"
              + ("" if slug in spec["not_listed"] else "   <- NOT DECLARED either way: look at it"))
    for q in sorted(ps, key=lambda q: -float((q.get("chainTvls") or {}).get(chain) or 0))[:8]:
        if q.get("slug") not in listed and float((q.get("chainTvls") or {}).get(chain) or 0) > 1e6:
            print(f"    tvl     {q['slug']:<22} {float(q['chainTvls'][chain]):>14,.0f}  category {q.get('category')}"
                  + ("" if q["slug"] in spec["not_listed"] else "   <- NOT DECLARED either way: look at it"))
    return 0


def plume_rwa_archive(ts: str = "20261011091503"):
    """R18: what DefiLlama's RWA category on Plume held BEFORE the issuers were moved — the Wayback Machine's copy of
    api.llama.fi/protocols (2026-10-11 09:15 UTC; the cloud session could not reach web.archive.org). Lists every
    protocol with a Plume Mainnet figure, RWA-category first, and the category sum. Read-only."""
    import requests                                        # noqa: PLC0415
    head(f"Plume — DefiLlama /protocols as archived {ts[:8]}: the RWA category on Plume Mainnet then (R18)")
    chain = "Plume Mainnet"
    try:
        ps = requests.get(f"https://web.archive.org/web/{ts}id_/https://api.llama.fi/protocols",
                          headers={"User-Agent": "token-metrics-check/1.0"}, timeout=300).json()
    except Exception as e:  # noqa: BLE001
        print(f"  UNREACHABLE — {str(e)[:120]}")
        return 0
    rows = [(str(q.get("category")), float((q.get("chainTvls") or {}).get(chain) or 0), str(q.get("slug")),
             str(q.get("module"))) for q in ps if (q.get("chainTvls") or {}).get(chain)]
    rwa = [r for r in rows if r[0].lower() in ("rwa", "rwa lending")]
    for cat, v, slug, mod in sorted(rwa, key=lambda r: -r[1]):
        print(f"  RWA   {slug:<28} {v:>14,.0f}  {cat}  module {mod[:30]}")
    print(f"  RWA category sum on {chain}: {sum(r[1] for r in rwa):,.0f} over {len(rwa)} protocol(s)")
    for cat, v, slug, mod in sorted((r for r in rows if r not in rwa), key=lambda r: -r[1])[:15]:
        print(f"  other {slug:<28} {v:>14,.0f}  {cat}")
    return 0


def plume_payout_weeks(days: int = 24):
    """R17: PLUME paid by the staking treasury (RewardDistributed, native) per UTC day through rpc.plume.org — an
    independent read of emissions_claimed_tokens' events — and the last two complete weeks."""
    import config                                          # noqa: PLC0415
    import pandas as pd                                    # noqa: PLC0415
    import requests                                        # noqa: PLC0415
    head(f"Plume — emissions_claimed_tokens: the treasury's payouts by day, last {days} days, by RPC (R17)")
    spec = config.PROJECT_BY_NAME["Plume"]["plume_staking"]
    url, hd = spec["rpc"], {"User-Agent": "token-metrics-check/1.0", "Content-Type": "application/json"}

    def call(m, p):
        return requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, headers=hd, timeout=60).json()
    try:
        treasury = "0x" + call("eth_call", [{"to": spec["address"], "data": "0x" + _sel("getTreasury()")}, "latest"])["result"][-40:]
        tip = int(call("eth_blockNumber", [])["result"], 16)
        ts = lambda b: int(call("eth_getBlockByNumber", [hex(b), False])["result"]["timestamp"], 16)  # noqa: E731
        rate = (ts(tip) - ts(tip - 2_000_000)) / 2_000_000
    except Exception as e:  # noqa: BLE001
        print(f"  UNREACHABLE — {str(e)[:120]}")
        return 0
    native = "0x" + spec["reward_token"][2:].lower().rjust(64, "0")
    blk, span, by, n = tip - int(days * 86_400 / rate), 100_000, {}, {}
    while blk <= tip:
        hi = min(tip, blk + span - 1)
        j = call("eth_getLogs", [{"address": treasury, "fromBlock": hex(blk), "toBlock": hex(hi),
                                  "topics": [spec["payouts"]["topic0"], native]}])
        if "result" not in j:
            if span <= 1_000:
                print(f"  stopped at block {blk:,}: {str(j.get('error'))[:120]} — NOT COMPLETE, no weekly figure")
                return 0
            span //= 2
            continue
        if j["result"]:
            t0, t1 = ts(blk), ts(hi)
            for x in j["result"]:
                b = int(x["blockNumber"], 16)
                d = str(pd.Timestamp(int(t0 + (t1 - t0) * (b - blk) / max(1, hi - blk)), unit="s").date())
                by[d] = by.get(d, 0.0) + int(x["data"], 16) / 1e18
                n[d] = n.get(d, 0) + 1
        blk, span = hi + 1, min(100_000, span * 2)
    for d in sorted(by):
        print(f"  {d}  {by[d]:>12,.0f} PLUME  {n[d]:>4} payout(s)")
    full = sorted(by)[1:-1]                                # the first and the last day are read in part
    if len(full) >= 14:
        w1, w0 = sum(by[d] for d in full[-7:]), sum(by[d] for d in full[-14:-7])
        print(f"  treasury {treasury}: {full[-7]}..{full[-1]} {w1:,.0f} PLUME against {full[-14]}..{full[-8]} {w0:,.0f} "
              f"({w1 / w0 - 1:+.0%}); days are dated by interpolating inside each block range (a payout near midnight "
              f"can fall on the neighbouring day)")
    return 0


CHECKS = (
    sky_chainlog, sky, morpho_blue_api,
    sky_splitter, sky_splitter_params, sky_splitter_history,
    solana, injective, near, etherfi_sethfi,
    maple_dao_multisig, pendle_spendle_virtual, pendle_compounding_ledger, aerodrome_lock_inputs,
    uniswap_firepit_threshold, near_buyback_inflow_probe, aero_team_rate, near_revenue_wallet_flows,
    fluid_buyback_destination, aethir_staking_probe, aethir_wrapper_relationship,
    aethir_veaethir_probe, geodnet_staking_candidates, geod_candidate_wallets, sky_lssky_releases, geod_residual, alchemy_base_logs, near_buyback_wallets, sky_ba_endpoints, chainlink_revenue_coverage,
    maple_transparency, sky_burn_breakdown, geod_solana_burn_account, near_block_supply,
    wm_cardano_supply, etherscan_ethsupply2, etherscan_v2_routes, alchemy_transfer_routes, aethir_veaethir_reconcile, insider_stake_check, reference_block_reads, geod_archive_probe, plume_growthepie,
    chainlink_reward_rates, pendle_spendle_fees, archive_probe, coinmetrics_community,
    hl_af_fills_depth, etherfi_safe_owners, etherfi_sethfi_topups, etherfi_topup_safe, etherfi_cex_test, near_protocol_v87, aethir_pin_keys,
    robots_and_terms, ultrasound_history, hyperliquid_history_routes, blockworks_filings, maple_dao_vs_ssf, aethir_reward_distributors, etherfi_yield_reconcile, maple_ssf_candidates,
    aethir_distributor_match, fluid_igp137_wallet, fluid_igp137_custody, aethir_arr_formula, near_lockups, near_lockups_at_block, near_lockups_buggy_recompute,
    aerodrome_bribe_scan, morpho_interest_listed_vs_all, aerodrome_foundation_q0, aerodrome_foundation_lock_split,
    near_bq_backfill_status,
    morpho_merkl_campaigns, etherfi_sender_trace,
    aerodrome_filing_wallets, blockworks_wallet_balances,
    etherfi_vault_archive, etherfi_contract_ids, etherfi_accountant, fluid_vesting_recipients, maple_ssf_partial,
    aerodrome_managed_venfts, pendle_epoch_revenues, maple_ssf_trail, fluid_avocado_owners, hl_pool_release_compare,
    pendle_spendle_rewards_onchain, maple_buyback_inflows, maple_syrup_mints, etherfi_withdrawal_fees, aerodrome_voter_rewards, aerodrome_epochs_q0, aerodrome_epoch_rewards, pendle_gauge_reconcile,
    sky_farm_rates, plume_supply_read, chainlink_noncirc_transfers, chainlink_noncirc_set_overlap, chainlink_noncirc_restatement, series_restatements, chainlink_release_steps, aerodrome_price_q0, pendle_epoch_table, pendle_emissions_q0, price_basis_before_after, pendle_virtual_rebuild,
    plume_sources, aethir_dashboard_xhr, maple_ssf_history, blockworks_geodnet,
    morpho_incentives, settlement_sources, hyperevm_etherscan, maple_ssf_inflows, aethir_pages,
    geod_stake_recipient, geod_stake_wallets, maple_ssf_lp_test, maple_drips, plume_archive, settlement_rebuild_coverage,
    near_settlement_routes,
    env_keys, aero_migration, near_wallet_inflow_days, near_stage2, worldmobile_probe, stale_series, mcap_inputs, hl_circulating_overlap, na_reasons, missing_triage, gap_routes, spec_coverage,
    stored_but_unshown, review_triage, wiring, settlement_legs, total_supply_rows, flow_stock_days, morning_reads, wiring_complete, chainlink_staking_funding,
    aethir_mint_path,
    near_activity_break,
    plume_settlement_routes, plume_native_seed,
    near_activity_cause, near_activity_signers, issuer_wallet_audit,
    diagnose_geodnet_burn,
    diagnose_net_holder_yield,
    browser_captures,
    mev_relays,
    spot_checks,
    nearblocks_v3_parity,
    ethstore_check,
    geod_rule_read, plume_rwa_points, plume_payout_weeks,
    plume_rwa_issuers, plume_rwa_archive,
)

# The three that need a value off the command line. Kept beside the registry rather than folded
# into it, so CHECKS stays a plain list of the functions that run — which is what the
# completeness test compares against.
def _bind(fn, args):
    if fn is sky_splitter:
        return lambda: sky_splitter(args.splitter)
    if fn is sky_splitter_params:
        return lambda: sky_splitter_params(args.splitter)
    if fn is sky_splitter_history:
        return lambda: sky_splitter_history(args.splitter, args.splitter_from_block)
    return fn


def _resolve_check(name: str):
    """(fn, None) on a match, (None, message) on a refusal — never a guess.

    EXACT NAME WINS OUTRIGHT, before prefix matching is even considered. Several checks would
    otherwise be ambiguous against their own siblings' prefix — 'sky' is itself a registered
    check (sky_chainlog, sky_splitter... all start with it too), and 'sky_splitter' is itself
    one (sky_splitter_params, sky_splitter_history start with it) — so typing a check's own full
    name must always run exactly that check, never the group it happens to prefix.

    UNAMBIGUOUS PREFIX IS THE FALLBACK, for the common case of typing enough to be unique
    ('beaconchain', 'maple_transparency') without the whole name. A prefix matching MORE than
    one check REFUSES rather than picking one or running the lot — same rule run_sql.py already
    applies to an unmatched section label, applied here to a name instead of a letter: this
    tool guesses nothing about field names, chain state or which contract holds what, and it
    is not about to start guessing which check the caller meant.
    """
    lname = name.strip().lower()
    exact = next((fn for fn in CHECKS if fn.__name__ == lname), None)
    if exact:
        return exact, None
    matches = [fn for fn in CHECKS if fn.__name__.startswith(lname)]
    if len(matches) == 1:
        return matches[0], None
    if len(matches) > 1:
        names = ", ".join(fn.__name__ for fn in matches)
        return None, (f"{name!r} matches {len(matches)} checks and could mean any of them: "
                      f"{names}. Type the full name of the one you want.")
    return None, f"no check named or starting with {name!r}. Run --list to see the names."


def main():
    import argparse
    # NO KEY IN ANY OUTPUT (2026-09-29: this probe printed an Alchemy key inside an HTTPError's
    # "for url: ..."). .env first so its values are known secrets, then every print and log
    # line passes through fetch.base.redact.
    try:
        from dotenv import load_dotenv                    # noqa: PLC0415
        load_dotenv()
    except Exception:  # noqa: BLE001
        pass
    for name in ("stdout", "stderr"):                     # cp1252 consoles: ASCII only (2026-10-05)
        if not isinstance(getattr(sys, name), _AsciiStream):
            setattr(sys, name, _AsciiStream(getattr(sys, name)))
    from fetch.base import install_redaction              # noqa: PLC0415
    install_redaction()

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("check", nargs="?", default=None,
                    help="run only this check — its exact name, or an unambiguous prefix "
                         "(e.g. 'maple_transparency'). Omit to run everything.")
    ap.add_argument("--list", action="store_true",
                    help="print the check names and exit; nothing is run")
    ap.add_argument("--splitter", default=SKY_SPLITTER,
                    help="Sky's Splitter address, to confirm which flapper is live and to read "
                         "its burn/hop parameters and their File history")
    ap.add_argument("--splitter-from-block", type=int, default=SKY_SPLITTER_FROM_BLOCK,
                    help="first block to scan for the Splitter's File events. Set it at or "
                         "BEFORE deployment — a history that starts too late is not a shorter "
                         "history, it is a wrong one")
    args = ap.parse_args()

    if args.list:
        for fn in CHECKS:
            print(fn.__name__)
        return 0

    selected = CHECKS
    if args.check:
        fn, err = _resolve_check(args.check)
        if err:
            print(f"\n  {err}\n")
            return 1
        selected = (fn,)
        global _RUN_BY_NAME, _NEAR_STAGE2_COMMAND
        _RUN_BY_NAME = True
        # R13.1: stage 2's command is its check name typed in full — a prefix, or every check, is not the command
        _NEAR_STAGE2_COMMAND = args.check.strip().lower() == "near_stage2"

    if selected is CHECKS:
        print("check_offline_items.py — running every check the build sandbox cannot reach.")
    else:
        print(f"check_offline_items.py — running only {selected[0].__name__}.")
    print("Paste the whole output back.")
    ran, worst = [], 0
    import progress                                       # noqa: PLC0415
    for fn in selected:
        ran.append(fn.__name__)
        try:
            # A HEARTBEAT LINE AT LEAST ONCE A MINUTE (Jake's run 2026-10-11: two probes piped through Tee-Object
            # printed nothing for 40+ minutes): the step, n/N, elapsed, ETA — the loops below report via tick()
            with progress.Heartbeat(fn.__name__):
                rc = _bind(fn, args)()
            # ONE CHECK RUN ALONE CAN FAIL THE PROCESS (Round G3 item 9: aero_migration exits 1 when incomplete); the
            # full set always exits 0 — one check's verdict never stops the rest
            if selected is not CHECKS and isinstance(rc, int) and not isinstance(rc, bool) and rc:
                worst = rc
        except Exception as e:  # noqa: BLE001 — one failure must not stop the rest
            print(f"\n  {fn.__name__} FAILED: {e}")
    # ** THE ROLL CALL IS THE POINT. ** A check that silently never ran is invisible; naming
    # every one that did, and the count, makes an absent section obvious in the pasted output
    # instead of something a reader has to notice is missing. Still true for a filtered run of
    # one — it says "1 check ran: beaconchain" rather than leaving the reader to infer that
    # nothing else was supposed to.
    print(f"\nDone. {len(ran)} check{'s' if len(ran) != 1 else ''} ran: {', '.join(ran)}")
    return worst


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    sys.exit(main())
