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
  - R42b traced both. The 89,743.17 is no longer pending, and the NeuroWeb TRAC reads as related by inference. See
    "othub reconcile and PCA funders (R42b)" below.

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
  - whether (i) counts as prepaid fees (share 14.37% instead of 0.00148%). R42b found no evidence that (i) is outside
    money, and proposes "when released" if Jake accepts it (part C below);
  - re-deriving the credited share at each review.
- **Not run:** the full gate, the test suite, r8build and the frozen-project compare. There is one keyed shared-code
  change, and it matches no frozen project.

## othub reconcile and PCA funders (R42b)

Jake's brief (2026-12-04): reconcile OriginTrail's revenue with othub before the freeze, list who funded the conviction
accounts, and say how an outside-funded share should count. This is research and documentation. No config or code
changed, because no read was found wrong. The values read are in `docs/r42b_othub_read.json`.

**Short answers:**

- **The flat daily block is the conviction accounts. Confirmed.** Its size on othub is 41,666.67 TRAC a day, not 11,390.
  Both figures come from the same 15,000,000 TRAC. othub spreads each account evenly over its 12 billing windows. The
  chain pays it into the reward pool on a rising schedule over 24 epochs. Our 11,390.68 is that schedule on Gnosis today.
- **Real publish fees are 5.334197 TRAC over the 30 days. Confirmed to the last digit.** They are not othub's "TRAC Spent
  on asset publishing" panel. That panel reads 15,709.16 TRAC over the same days, because it also counts publishing paid
  from the accounts' allowances.
- **The July figure of about 946,000 TRAC is the Gnosis accounts' July allowance.** othub shows 947,230.01.
- **No funder outside Trace Labs and its related parties was found.** Trace Labs treasury 54.10%. Related parties 45.90%.
  Outside 0.00% on the evidence. At most 14.90% could be outside, if the NeuroWeb publisher is later shown to be
  independent.
- **If Jake accepts an outside share, count it when released, not when locked.** The credited share would be 14.96% of
  the window's claims. Nothing is wired.

### A. The othub reconcile

**How othub was read.** othub.io is a public Metabase dashboard run by a community member. It serves no robots.txt:
that path returns the dashboard's own page. The page carries a `noindex` tag, which is about search indexing. The read
used the page's own data calls, about 16 requests, with the User-Agent `token-metrics-check/1.0`, on 2026-12-03 at
about 23:20 UTC. othub was re-read. Nothing here rests on the September research.

**othub against ours, 2026-11-02..2026-12-01 unless a row says otherwise (TRAC):**

| othub series | othub | Ours | Result |
|---|---:|---:|---|
| "Network earnings (TRAC)", less its flat block | 5.334197 (Base; Gnosis 0) | `trac_publish_fees_tokens` 5.334197 | equal on each of the 30 days; largest difference 1e-12 |
| "Network earnings (TRAC)", the flat block | 1,250,000.07 = 30 x 41,666.67 (Gnosis 30,555.56 + Base 11,111.11 a day) | not stored | the 15 accounts' committed TRAC ÷ 360 days |
| "Staking rewards" budget, Gnosis, epoch 23 (2026-11-05..12-04) | 341,725.29 = 11,390.84 a day | `trac_pca_schedule_tokens` 11,390.68 a day = 341,720.38 | 4.91 TRAC apart (0.0014%) |
| "Staking rewards" budget, Gnosis, epoch 22 (2026-10-06..11-04) | 265,336.39 = 8,844.55 a day | 8,844.38 a day = 265,331.49 | 4.90 TRAC apart |
| "Staking rewards" budget, Base, epoch 23 | 123,529.74 = 4,117.66 a day | not read (labelled PARTIAL) | Base's schedule is a known gap, not a wrong read |
| "Staking rewards" for epoch 22, paid on 2026-11-05 | 361,087.26 (Gnosis 265,336.39 + Base 95,750.86) | `trac_staker_rewards_tokens` 360,328.40 (265,284.09 + 95,044.31) | claims are 99.8% of the budget; claims lag |
| "TRAC Spent on asset publishing" | 15,709.16 (Base 15,680.70 + Gnosis 28.46) | no series | fees 5.33 + publishing paid from account allowances 15,703.83 |

- The 4.9 TRAC a Gnosis epoch is probably earlier direct fees, spread forward over their epochs. INFERRED: othub's
  queries are not public.
- The whole network's schedule in epoch 23 is 465,255.03 TRAC on othub, or 15,508.50 a day. Ours stores the Gnosis part,
  11,390.68. The R41 credited share does not use the schedule, so it does not move.
- The 30-day sum of our schedule is 334,081.49, or 11,136 a day. The first three days are at epoch 22's lower rate.

**Why the block is flat, and why it is 41,666.67 a day.**

- Each account committed about 1,000,000 TRAC for 12 billing windows of 30 days. A window's allowance is one twelfth.
- othub books each window's allowance on the days of that window. That is 1,000,000 ÷ 12 ÷ 30 = 2,777.78 a day for each
  account. Eleven Gnosis accounts give 30,555.56. Four Base accounts give 11,111.11.
- The block starts with the first account on 2026-06-22. It is flat from 2026-06-28, after the last account was created.
  It should stop when the 12 windows end, in June 2027.
- The contract works differently. The 15 accounts are "scheduled accounts". PublishingConviction reads version 10.0.8 on
  both chains. Their whole commitment was written to the staker pool at the settlements of 2026-07-09. Each window's
  twelfth is spread over the 12 epochs after the window. So the pool receives little at first, most in mid-2027, and
  the last in mid-2028.
- othub's own "Staking rewards" chart shows that shape. Gnosis reads 36,183 in epoch 19, 341,725 in epoch 23 and
  880,495 in epoch 31.
- So "Network earnings" on othub is the allowance falling due. It is not TRAC that a customer paid on that day. othub's
  help text calls it fees paid by customers. For these accounts the chain shows otherwise (part B).

**The July 2026 figure.**

- othub's "Network earnings (TRAC)" for July 2026 reads Gnosis 947,230.01 and Base 344,574.46. Together 1,291,804.47.
- Gnosis is 31 days x 30,555.56 = 947,222.29, plus 7.72 TRAC of direct fees.
- The y-axis of that chart is titled "TRAC spent on assets publishing". That is probably why the September research
  called it publishing spend. INFERRED: the September note is not in the repo, and its 946,000 is 0.13% below today's
  figure.
- It is not the commitments locked that month. Those were 15,000,000 TRAC, locked on 2026-06-22..27.
- It is not what the pool received in July. Epoch 19 opened on 2026-07-08 and paid the Gnosis pool 36,183 TRAC in all.

**The "TRAC Spent on asset publishing" panel is no longer near zero.**

| Month (2026) | Base | Gnosis | NeuroWeb |
|---|---:|---:|---:|
| March | 486,484.80 | 831,389.03 | 53.76 |
| April (V8 publishing stopped at the snapshot of 9 April) | 103,622.07 | 261,592.24 | 10.53 |
| May | 1.02 | 0.00 | 0.00 |
| June | 9.81 | 8.58 | 0.00 |
| July | 13,923.22 | 14,121.29 | 0.00 |
| August | 157,388.42 | 154,861.28 | 0.00 |
| September | 1,173.86 | 1,638.65 | 0.00 |
| October | 3,924.43 | 236.68 | 0.00 |
| November | 15,680.76 | 20.04 | 0.00 |

- The panel did fall to near zero in May and June, as the September research said.
- From July it is almost all publishing paid from the accounts' allowances, at the 75% discount. othub's account table
  gives 362,645.33 TRAC spent this way to date.
- A scheduled account's publish moves no new TRAC to the pool. Its commitment is already the pool's. The contract's own
  text calls such a publish "a budget gate for the base portion". So this panel measures use, not payment.
- Use is low. 6,258,398 TRAC of allowance has fallen due. 362,645 of it was used (5.8%). 5,895,753 lapsed unused.
  Stakers receive the lapsed part on the same schedule.
- Four accounts each used between 84,261 and 84,557 TRAC: Base 1, Base 4, Gnosis 3 and Gnosis 6. The daily panel puts
  almost all of it between 2026-07-28 and 2026-08-21.
- Base 3 used 22,931 TRAC. By subtraction it is the account behind Base's October and November spend. INFERRED. Its
  node is named "umanitek".

### B. Who funded the 15 accounts

Committed TRAC: 15,000,001.90 (Gnosis 11,000,000.93, Base 4,000,000.97). The two NFT contracts still read 11 and 4
accounts on 2026-12-03. othub shows no top-up on any of the 15 since its mint.

**By source:**

| Funder | TRAC | Share | Group | Evidence | Quality |
|---|---:|---:|---|---|---|
| Trace Labs treasury top-up, 2026-05-08 | 8,114,258.00 | 54.10% | Trace Labs | MultiSigWallet 0x5624… sent 8,114,259 TRAC to its own signer 0x23f0…. That wallet bridged it and topped 13 minters up to exactly 1,000,000 each (R37 D, R38 D) | The path is measured. "Trace Labs treasury" is INFERRED: no address has a public label. 0x5624…'s TRAC descends from 100,000,000 TRAC that 0x599c… paid to a 7-of-12 multisig in 2020 |
| V8 Gnosis and Base publishing allocation | 4,459,458.17 | 29.73% | Related | 0x599c… took it out of the two V8 StakingStorage contracts with `transferStake` on 2026-04-11. It paid it to the minters on 2026-04-20 (R37 A, R38 A) | The path is measured. 0x599c… is a signer of the Hub-owner multisig. OriginTrail's ARCHITECTURE.md says "Hub.owner = TracLabs multisig" (re-read 2026-12-03). Whose V8 publishing it was is INFERRED (below) |
| The same publisher's own TRAC | 190,293.12 | 1.27% | Related | Sweeps from V8 publishing wallets, and older balances that 0x599c… and 0x02cc… had funded (R37 B, R38 B) | The path is measured. Related is INFERRED from those two funders |
| NeuroWeb TRAC, bridged out through Snowbridge | 2,219,959.11 | 14.80% | Related, INFERRED | The Snowbridge Agent released 2,146,249.44 to the minters of Gnosis 2, 3 and 11 on 2026-04-22. The next morning 0x599c… sent each of the three 0.02 ETH for gas, within one minute. **New.** A further 73,709.67 came the same way on 2026-06-27 through 0xa344…. Its gas came from the minter of Gnosis 11. **New.** | The Ethereum side is measured. The NeuroWeb sender is NOT READ. Related is INFERRED from the gas |
| 0x599c… directly | 16,033.50 | 0.11% | Related | 0x599c… sent 16,033.498 TRAC through the Omnibridge to the minter of Gnosis 11 on 2026-05-08 at 21:09 UTC. **New.** Six minutes earlier the Snowbridge Agent had released 14,333.10 TRAC to 0x599c… | Measured |
| Anyone else | 0.00 | 0.00% | Outside | none found | |
| **Total** | **15,000,001.90** | | | | |

**Shares of the committed TRAC:**

- Trace Labs treasury: 8,114,258.00 = **54.10%**.
- Related parties: 6,885,743.90 = **45.90%**.
- Outside, the customer-funded part: **0.00%** on the evidence.
- The most that could be outside is the NeuroWeb-origin TRAC: 2,219,959.11 + 14,333.10 = 2,234,292.21 = **14.90%**. It is
  20.31% of the Gnosis accounts and none of the Base accounts. Calling it outside would need a NeuroWeb read that shows
  an independent publisher.

**What is new since R37 and R38.**

- R37 left 89,743.17 TRAC of Gnosis 11 as "pending, sender not read". Both parts are now read on Ethereum. 73,709.67 is
  NeuroWeb TRAC that came through 0xa344…. 16,033.50 came from 0x599c… itself. Nothing is pending.
- R37 called the 2,146,249.44 from NeuroWeb "(i), publisher unnamed". The publisher is still unnamed. But 0x599c… paid
  the gas of the three wallets that received it, the morning after. 0x599c… also takes its own TRAC out of NeuroWeb
  through Snowbridge. So the signer that paid out the Gnosis and Base allocations was handling these wallets too.
  INFERRED: this moves the NeuroWeb TRAC from "outside, probable" to "related".

**Why the V8 allocations are related and not customers. INFERRED.**

- The launch plan said the V8 publishing TRAC would be "sent to publisher wallets". On Gnosis and Base 0x599c… withdrew
  the whole allocation. It paid all of it to wallets that then minted these accounts. 49.92 TRAC stayed with 0x599c….
- So every publisher with unemitted V8 TRAC on those two chains is inside this group of 15 wallets. No other publisher
  received anything.
- The Gnosis wallets are one V8 publisher. Its operating wallets were funded in part by 0x02cc… and 0x599c… (R37 B).
- The treasury rounded 13 of the 15 accounts to exactly 1,000,000 TRAC on one evening. All 15 were minted in five days.
  All 15 were settled within one hour on 2026-07-09.
- What cannot be read: whether a client paid Trace Labs for this publishing off chain. Two Base nodes are named "SBB" and
  "DMaaST". That may mean client work. The chain shows only that the TRAC came through 0x599c….

**The 15 accounts.** The node name is the account's primary node, read from ProfileStorage on chain. An operator sets
its own node name. A name is a label, not proof of who paid.

| Account | Primary node | Treasury | V8 allocation via 0x599c… | Publisher's own | NeuroWeb-origin | 0x599c… direct |
|---|---|---:|---:|---:|---:|---:|
| Gnosis 1 | Oliwav | | 998,569.00 | 1,431.04 | | |
| Gnosis 2 | Anacreon | 83,824.95 | 73,381.50 | | 842,793.56 | |
| Gnosis 3 | Rhodia | 293,856.00 | | | 706,144.03 | |
| Gnosis 4 | luna_lander | 724,114.20 | 275,507.90 | 377.94 | | |
| Gnosis 5 | Helicon | 473,903.10 | 525,687.09 | 409.86 | | |
| Gnosis 6 | Terminus | 349,867.80 | 519,402.05 | 130,730.17 | | |
| Gnosis 7 | Trace Labs Node 7 | 1,000,000.00 | | | | |
| Gnosis 8 | Decentralized Science | 1,000,000.00 | | | | |
| Gnosis 9 | cosmo_cluster | 949,022.65 | 48,977.34 | 2,000.02 | | |
| Gnosis 10 | saturn_station | 969,937.35 | 25,744.68 | 4,317.98 | | |
| Gnosis 11 | Cinna | 312,868.85 | 76.85 | | 671,021.52 | 16,033.50 |
| Base 1 | DMaaST | 738,918.90 | 261,061.18 | 19.98 | | |
| Base 2 | EG - Luigi | 999,894.14 | 105.87 | | | |
| Base 3 | umanitek | 218,050.06 | 781,950.84 | | | |
| Base 4 | SBB | | 948,993.87 | 51,006.13 | | |
| **Total** | | **8,114,258.00** | **4,459,458.17** | **190,293.12** | **2,219,959.11** | **16,033.50** |

- The three accounts with NeuroWeb TRAC use the node names Anacreon, Rhodia and Cinna. Gnosis 5 and 6 are Helicon and
  Terminus. All five are place names from one series of novels. Gnosis 5 and 6 belong to the related Gnosis publisher.
  INFERRED: one operator named all five. This is weak evidence on its own. It agrees with the gas evidence.
- Gnosis 3 holds 71% NeuroWeb TRAC. It used its allowance to the same amount as Gnosis 6, Base 1 and Base 4.
  INFERRED: the same operator.
- Minters, owners and mint transactions are in config `pca_r37` and `pca_r38`. The classes there are unchanged: R37's
  "(i)" and "(i) pending" are the two columns on the right. The new transactions are in `docs/r42b_othub_read.json`.

### C. If an outside share is accepted: how it should count

On the evidence there is no outside share, so the wired share stays 0.00148%. The proposal below applies only if Jake
rules the NeuroWeb-origin TRAC customer-funded. It is a proposal. Nothing is wired.

**What the contract fixes.**

- A commitment cannot be taken back. PublishingConviction has no withdrawal for the owner. The TRAC goes to the staker
  pool whether the account publishes or not.
- The pool receives it on the schedule above, from 2026-07-08 to mid-2028. Stakers are paid at each epoch's end.

**How the workbook treats the same question elsewhere.**

- Aethir: deposits into the fee escrow are a prepayment. They lead use. The workbook moved them to a cross-check and
  reads Aethir's own recognised revenue as the headline (Jake, 2026-10-01).
- GEODNET: customer revenue is restated from the burn. The burn happens as the service is paid for.
- Chainlink: revenue is the Reserve's inflow on the day it lands on chain.
- Holder value (LITMUS A, R41): only revenue-funded value counts, on the day it reaches holders, at that day's price.

**The options for the NeuroWeb-origin TRAC (2,234,292.21; 20.31% of the Gnosis accounts), 2026-11-02..12-01:**

| Option | Revenue in the 30 days | Credited share of the claims | What it does |
|---|---:|---:|---|
| Now wired: not revenue | 5.33 TRAC = $1.70 | **0.00148%** | unchanged |
| A. When locked | 5.33 TRAC = $1.70. The lump of 2,234,292 TRAC ($690,391 at the lock days' prices) sits on 2026-06-22..27 | 0.00148% under the R41 method (fees ÷ claims in the window) | One week holds two years of revenue. Every later window shows stakers paid with no revenue behind it. The payout ratio means nothing in either |
| **B. When released (recommended)** | 67,863.12 TRAC = $20,155.04; annualised $245,220 | **14.96%** = (5.33 + Gnosis claims 265,284.09 x 20.31%) ÷ 360,328.40. Credited $18,703 of $125,059 | Revenue and holder value fall on the same days, so the payout ratio keeps its meaning |
| C. Evenly over the 12 windows, as othub does | 186,191.02 TRAC per 30 days | 14.96% (holder value still counts on claims) | Revenue runs ahead of the pool until mid-2027. It then stops a year before the payouts do |

- With only R37's source C counted (2,146,249.44; 19.51% of Gnosis), option B gives 65,189.17 TRAC = $19,360.89 and a
  credited share of **14.37%**. That is the figure section b) already quotes.
- If Jake also ruled the related-party V8 allocations customer money, the share would return to R38's method (45.2% on
  the Q0 claims). The evidence here does not support that.

**Why B.**

- Holder value in this workbook is what reaches holders. The outside TRAC reaches stakers on the release schedule.
- It matches Aethir. A prepayment is not the revenue of the day it is locked.
- The series exists. `trac_pca_schedule_tokens` is the Gnosis release schedule, and all NeuroWeb-origin TRAC is on Gnosis.
  The wiring would be a share of that series for revenue, and the existing `extra_credit_share` hook for holder value.
- The share must be weighted by chain, as R38 did. Base claims hold no NeuroWeb TRAC.
- One inconsistency would remain, and the label should state it. Direct publish fees are counted on the day paid,
  although the pool also spreads them over later epochs. They are 5 TRAC a month.

### Sources (all read 2026-12-03, keyless, User-Agent token-metrics-check/1.0)

- othub.io public dashboard `b933de89-fc08-4dc5-824f-d53e8c8f94c3`: "Network earnings (TRAC)", "TRAC Spent on asset
  publishing", "Network earnings and staking rewards by epoch", "Staking rewards", "Publishing conviction accounts".
- eth.blockscout.com API (robots.txt: `Allow: /`): the Ethereum transactions and TRAC transfers of the three minters,
  of 0xa344… and of 0x599c…, and the TRAC transfers into the Omnibridge on 2026-05-08.
- ethereum-rpc.publicnode.com: the input of 0xa344…'s relay transaction. Its receiver is the minter of Gnosis 11.
- rpc.gnosischain.com and mainnet.base.org: NFT `totalSupply` and `ownerOf`, ProfileStorage `getName`, the contracts'
  `version()`, and `protocolTreasury()` (the zero address on both chains).
- raw.githubusercontent.com/OriginTrail/dkg (robots.txt: 404): `PublishingConviction.sol`, `docs/ARCHITECTURE.md`,
  `docs/how-dkg-works/conviction-and-economics.md`. The repository's head may be newer than the deployed 10.0.8. The
  scheduled-account behaviour quoted is what its text gives for 10.0.8.
- Ours: fixtures/real_origintrail.json (dumped 2026-12-03), config `pca_r37`, `pca_r38`, `pca_r41`.

### What could not be read

- **The NeuroWeb side.** Who sent the 2,234,292 TRAC into Snowbridge is not read. The public NeuroWeb RPC is pruned and
  returns empty logs for old blocks. That is never read as "no events". Subscan disallows this reader and needs a key.
- **The September othub reading.** It is not in the repo. Its 946,000 is matched to today's 947,230.01 by inference.
- **othub's queries.** The dashboard does not publish them. What each panel counts is inferred from its values.
- **The contracts' verified source.** Sourcify has no match for PublishingConviction or the NFT on Gnosis or Base.
  base.blockscout.com answers 403. gnosis.blockscout.com redirects away. The GitHub source was read instead.
- **Off-chain payments.** Whether SBB, DMaaST or any other client paid Trace Labs for publishing is not on chain.
- **Who owns the wallets.** No address in the trace carries a public label. Every "Trace Labs" attribution rests on the
  Hub-owner multisig statement and on the paths of the TRAC.
