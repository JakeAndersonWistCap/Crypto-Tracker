# OriginTrail (TRAC), freeze round: NeuroWeb, who funds the staker rewards, and dilution (2026-12-03)

Code: config block "ROUND 41 — ORIGINTRAIL" (end of config.py, names `_R41OT_`). In build_workbook there is one keyed
helper, `_dilution_pending`, used by CP `nhy` and `dil_mc`. Scratch scripts are in the scratchpad (`r41ot/`). They are
not in the repo.

Jake's live workbook (2026-12-03):

- Protocol revenue: $1.70 over 90 days ($20.03 a year).
- Holder value yield: 0.4746%. Payout ratio: 33,230x.
- Dilution % of market cap reads "by design", and total dilution reads n/a.
- So Net holder yield = holder value yield = +0.47%, 2nd in the Highlights fairness league.

## a) NeuroWeb publishing fees

**NeuroWeb is not read, and that does not understate current revenue.**

- **The docs say no DKG publishing runs on NeuroWeb now.** docs.origintrail.io (read 2026-12-03, robots: `Allow: /`):
  - general/contract-addresses: "DKG V10 is live on Base and Gnosis mainnet ... NeuroWeb mainnet is not yet selectable."
  - active-now/staking-migration: "NeuroWeb is exempt for now — no live nodes. There are no nodes running on NeuroWeb
    yet".
  - NeuroWeb carried most V8 publishing until the 9 Apr 2026 snapshot. Its unemitted V8 publishing TRAC was then
    migrated: R37 source C, 2,146,249 TRAC bridged out through Snowbridge into Gnosis PCAs #2, #3 and #11.
  - "Where most knowledge assets are published" is V8 history, not the current window.
- **The keyless chain read agrees.** The public NeuroWeb EVM RPC (`astrosat-parachain-rpc.origin-trail.network`, chain id
  2043, already in config `origintrail_chain.copies.neuroweb`) answered on 2026-12-03:
  - It held 0 EVM transactions in blocks 15,790,128..15,791,118, about 2.2 hours.
  - `eth_getLogs` over the same blocks returned 0 logs from any contract.
- **The RPC cannot give a 30-day figure, and it is unsafe for history.**
  - It is a pruned node: `eth_getBlockByNumber` returns null more than ~1,000 blocks (~2.2 h, ~8 s blocks) behind head.
  - For older ranges, `eth_getLogs` returns an **empty list, not an error** (checked from block 1 and from head−100,000).
  - A reader built on it would store false zeros. It must never be used for a backfill.
- **Subscan is not a free route.** neuroweb.subscan.io/robots.txt disallows `ClaudeBot`, `anthropic-ai` and `Claude-Web`
  (and sets `ai-train=no`). Its API needs an API key, and the keyless probe of neuroweb.api.subscan.io answered 404. Not
  used.
- **The two other public NeuroWeb RPCs** (onfinality, dwellir) were refused at the proxy (502). They were not pursued.
- **Size, last 30 days:**
  - NeuroWeb: 0. No live nodes per the docs, and no EVM activity in the sample. A full 30 days is not readable keyless.
  - Base + Gnosis: 5.334197 TRAC ($1.70), all on Base.
- **Wiring, if NeuroWeb publishing restarts (not done; no new source):**
  - The V8 Hub `0x0957e25B…` (R24) resolves `KnowledgeCollection` and its fee storage. The full address and the
    EpochStorage name come from the OriginTrail deployments JSON. That repository is not reachable from this session.
  - The read would be EpochStorage `TokensAddedToEpochRange`, the same event as Base and Gnosis, through an **archive**
    NeuroWeb RPC. No free archive endpoint is known.

## b) What funds the staker rewards (holder value)

The reward pool on each chain is filled through EpochStorageV8 `TokensAddedToEpochRange` from two sources:

- (1) publishers' fees;
- (2) the Publishing Conviction (PCA) schedule.

TRAC mints nothing, and the protocol treasury fee is dormant (`protocolTreasury()` = zero address). Claims are StakingV10
`RewardsClaimed`. Over the 30 stored days (2026-11-02..12-01, fixtures/real_origintrail.json = Jake's 12-02 dump; the
same values to every digit as the R41 keyless re-read, docs/r41_small.md fix 12):

| Flow into / out of the pool | TRAC, 30 days | Who funds it |
|---|---:|---|
| Publishers' fees (`trac_publish_fees_tokens`, PCA transactions excluded) | **5.334197** (Base; Gnosis 0) | publishers: revenue |
| PCA schedule booked to these days (`trac_pca_schedule_tokens`, Gnosis; Base's schedule not read) | **334,081.49** | the 15 PCAs, below |
| Staker claims (`trac_staker_rewards_tokens`) | **360,328.40**, all on 2026-11-05 (Gnosis 265,284.09 + Base 95,044.31) | paid from the pool |

Who funded the 15 PCAs (R37/R38: the funding addresses traced on chain, 15,000,001.9 TRAC):

- **(iii) Trace Labs treasury top-up: 8,114,258.0 (54.1%).** MultiSigWallet 0x5624… sent it to 0x23f0… on 2026-05-08,
  which bridged it to Gnosis and Base the same evening.
- **(ii) Related-party migrated V8 balance: 4,649,751.29.** 0x599c… is a signer of the Hub-owner multisig. It withdrew
  the V8 Gnosis and Base allocations through `transferStake` and paid them to the minters. The publisher was itself funded
  in part by 0x02cc… and 0x599c….
- **(i) Probable migrated V8 NeuroWeb publisher balance: 2,146,249.44.** The publisher is unnamed. Separately, 89,743.17
  TRAC is classed "(i) pending": an untraced Ethereum sender.

**Under Jake's rule** (only the revenue-funded part is holder value; treasury- or schedule-paid is supply):

- The PCA TRAC is all paid on a schedule, and (iii) is treasury, so only the fees fund holder value.
- The claims cannot hold more revenue than the fees paid. The credited share is therefore at most
  **fees ÷ claims = 5.334197 ÷ 360,328.398741 = 0.00148%**.
- This is an upper bound: the node operator fee comes out of the fees first, and fees are spread over future epochs.
- Cross-checks:
  - fees ÷ (fees + PCA schedule) over the window = 0.00160%. This is also an upper bound, because Base's schedule is not
    read.
  - R37 Q0 gave 41.38 ÷ (41.38 + 398,774) = 0.0104%.
- The R38 share was 45.205%, because it credited (i) and (ii) as migrated publisher balance.

**Wired** (config only, the existing `HOLDER_VALUE extra_credit_share` hook):

- `extra_credit_share["trac_staker_rewards_usd"] = 0.0000148037`.
- The rest is RECORDED in `holder_value_other_usd`, never credited.
- The evidence and alternatives are in `PROJECT_BY_NAME["OriginTrail"]["pca_r41"]`.

**Not wired, for Jake to decide:** whether (i), a probable prepaid V8 NeuroWeb publishing fee, counts as revenue-funded.

- If it does, the share is Gnosis claims × 19.51% = **14.37%** of the window's claims.
- (ii) is Trace Labs-linked and (iii) is treasury, so neither would be credited in either case.

The constant is derived from one 30-day window. It should be re-derived at each OriginTrail review (`pca_r41.review`).

**What the rule makes supply:** 360,323.06 TRAC in 30 days ($125,057), about **0.98% of the average market cap a year**.
This is indicative and not wired: no outflow category exists for it. Net holder yield under the rule is therefore about
−1% or lower once dilution is wired, because the unlock leg also comes off it.

## c) Dilution never 0 by omission

**Why it read "by design" and 0:**

- OriginTrail has no outflow category (`_cp_cats` = []), because ZERO_NEW_SUPPLY: TRAC mints nothing.
- CP `dil_mc` returned `""` for a project with no category. `reader.blank_reason` turns an empty cell into "by design",
  and done_check accepts "by design".
- CP `nhy` formed `(holder value − 0) / market cap`, because `dil = "+".join(...) or "0"`.
- So net holder yield = holder value yield. Both rest on an omission: the unlock leg is unmeasured (UNLOCK_LEG_PENDING,
  R39), and the schedule-paid rewards are supply under Jake's rule.

**Fix (implemented):**

- build_workbook has a new helper, `_dilution_pending(name)`. It returns the project's UNLOCK_LEG_PENDING text when the
  project has no unlock leg.
- In CP `nhy` and `dil_mc`, a project with no outflow category and a pending unlock leg reads
  `n/a — <that text> — so dilution is not measured ...` instead.
- It is keyed by the existing hook. Today it matches **only OriginTrail**: World Mobile has (a)+(e) and Solana has (b), so
  both keep their formulas. No frozen project is in UNLOCK_LEG_PENDING.
- `UNLOCK_LEG_PENDING["OriginTrail"]` (date first, TRAC_LIST_BY 2027-01-31) now names both missing parts: the
  schedule-paid rewards (supply under the rule; no category wired) and the 52.7M issuer wallet set.

**The Highlights fairness league (C9):**

- `highlights.card_c9` ranks every project whose Comparison "Net holder yield" is a number (`c9_rank`). A project with a
  code goes to the caveat count instead.
- OriginTrail's cell is now n/a BLOCKED, so it **leaves the league with no edit to highlights.py or leaderboard.py**.

**Consequences (also config, the existing hooks):**

- **Summary key / rank:** the key is net holder yield (ZERO_NEW_SUPPLY), so the key reads n/a BLOCKED and the rank reads
  unranked. OriginTrail was 4th in A2 behind the frozen Aethir, Chainlink and GEODNET (1-3) on the repo-dump build.
  Unranked sorts last, so the frozen ranks do not move. World Mobile's A2 rank can move up one if it sat below
  OriginTrail on the live store.
- **Subsidy cover / leakage:** `CP_PENDING_TEXT[("OriginTrail","SUBSIDY COVER")]` reads BLOCKED 2027-01-31. The R36
  DECLARED_NA entry "no supply-side incentive (b)" is dropped, because it no longer holds under the rule.
- **Texts updated:** the texts that cited the 45.2% share now cite the new share. These are SERIES_PENDING (holder value
  views), NOT_YET_SPLIT_PENDING, extra_why, PAYOUT_ABOVE_ONE, the `trac_staker_rewards_usd` label, and the ZERO_NEW_SUPPLY
  why.

## Before → after, on the dump

The build is OriginTrail-only, on fixtures/real_origintrail.json, as-of 2026-12-02.

- The "before" figures are derived from the after build: holder value and payout scale linearly with the share. The
  payout before, 33,230.06x, matches Jake's live 33,230x.
- The live HVY (0.4746%, as-of 12-03) differs from the dump's 0.4983% through the market-cap window.

| Cell (Summary and Comparison) | Before | After |
|---|---|---|
| Holder value yield | 0.4983% | **0.0000163%** (1.63e-7) |
| Dilution, % of market cap | "by design" (empty CP cell) | **n/a — BLOCKED, clears by 2027-01-31** (dilution not measured) |
| Net holder yield | 0.4983% (= HVY − 0) | **n/a — BLOCKED, clears by 2027-01-31** |
| Payout ratio | 33,230x | **1.09x** (credited $1.85 vs revenue $1.70: the claims were paid on 11-05 at a higher price) |
| Archetype key / Rank in archetype | 0.4983% / ranked | n/a BLOCKED 2027-01-31 / unranked |
| Subsidy cover, leakage (ii) | n/a "no supply-side incentive (b)" (declared) | n/a — BLOCKED, clears by 2027-01-31 |
| Credited holder value, 30 days | $56,532.71 | $1.85 (the rest, $125,056.69, recorded in holder_value_other_usd) |

done_check on the after build reads **OriginTrail | READY** (1 READY, 0 NOT READY).

## Clear-by dates (review dates)

| Date | Cells | Why |
|---|---|---|
| 2027-01-31 (TRAC_LIST_BY, reused) | Dilution % mcap, Net holder yield, key/rank, Net float pressure, total dilution, subsidy cover / leakage | Jake's decisions: the issuer wallet set (unlock leg) and the outflow category of the schedule-paid rewards. This is the same reason class as R39's unlock leg, so the same date |
| 2027-05-01 (unchanged, R41 fix 12) | Revenue growth, selected period | two 90-day windows are held from 2026-11-02 |

## Freeze

- **OriginTrail can freeze now.** It is READY on the dump. Every n/a is BLOCKED with a date at or after the as-of, and
  the day values are deterministic (two identical reads, R41).
- **Left for Jake (none blocks the freeze):**
  - the issuer wallet set and the category of the schedule-paid rewards (2027-01-31);
  - whether (i) counts as prepaid fees (share 14.37% instead of 0.00148%);
  - re-deriving the credited share at each review.
- **Not run:** the full gate, the test suite, r8build and the frozen-project compare. There is one keyed shared-code
  change, and it matches no frozen project.
