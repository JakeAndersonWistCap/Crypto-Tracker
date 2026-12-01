# R39 F items — show, do not wire (2026-12-01)

Five "show me" items. **Nothing in config or code behaviour changes in this commit.** The only files are this note and
one read-only laptop script, `wm_selfmint_recipients.py` (F4). No `REVIEW_ANSWERED` entry is renewed, no
`supply_is_partial` flag moves, no World Mobile funding or wallet list is wired, and `FROZEN_REVISABLE` is untouched.

**Sources.** The fresh reads are my own keyless JSON-RPC calls on 2026-12-01 at about 19:45-20:30 UTC, with User-Agent
`token-metrics-check/1.0`:

- Ethereum: `ethereum-rpc.publicnode.com`
- Arbitrum: `arbitrum-one-rpc.publicnode.com`
- Base: `base.gateway.tenderly.co` and `base-rpc.publicnode.com`
- Optimism: `optimism-rpc.publicnode.com` and `mainnet.optimism.io`
- Scroll: `rpc.scroll.io`

Other figures come from the repo dumps (`fixtures/real_<project>.json`), from config.py, or from docs/. Each one says
which. CoinGecko was not read, because its robots.txt disallows `/api/v3`.

---

## F1. The expired Review Queue answers

**There are twelve expired entries, not nine.** Twelve `config.REVIEW_ANSWERED` entries have `until` < 2026-12-01, and
all twelve have `until` 2026-11-30. `config.review_answered` skips an entry once `day > until`, so from 2026-12-01 every
one of them counts as OPEN wherever its flag is raised:

- **Nine are the R38 set** (docs/r38_review_renewals.md; `r38_review_rows.py` prints their store values). They are
  the rows raised on Jake's live queue.
- **Three more expired the same day:** index 29 GEODNET, 30 Near and 50 Uniswap. All three projects are frozen. They
  are not on the R38 list, so either they were not raised on Jake's live store on 1 Dec, or they were missed. I
  cannot tell which from here. Run `python r38_review_rows.py --days 3` and look for any GEODNET / Near / Uniswap
  line. If none appears, those three are dormant: they need no renewal until the flag fires again.

### The nine rows

"Fresh" means a keyless read made on 2026-12-01. Rows 1 and 2 were read twice: by R38 at 13:35 UTC and by F2 at about
19:47 UTC.

| # | Row (config index) | Old answer (until 2026-11-30) | Evidence: numbers, source, date | Holds? Why |
|---|---|---|---|---|
| 1 | Ether.fi · locked_tokens · supply_partial (1) | ACCEPT, standing PARTIAL label. Mainnet sETHFI.totalSupply() 87,478,043 on 10-18. "Re-check when the L2 legs are wired." | **dump 10-13:** 88,054,755.82 (`chain:ethereum:sethfi_shares:PARTIAL`)<br>**fresh 13:35:** 84,042,036.70<br>**fresh 19:47:** 84,030,544.57 (block 26,537,441)<br>**L2 shares, fresh 19:47:** 29,583,242.16<br>**Accountant rate, fresh 19:47:** 1.2071578<br>**all-chain stake:** 137,149,772 ETHFI (F2) | **Holds, but its re-check condition has been met.** The L2 legs were wired in R14.4 (2026-11-19, `MULTICHAIN_STAKE`). `locked_tokens` is now the mainnet leg of `sethfi_staked_all_chains_tokens`, which makes it partial by construction. F2 shows that the L2 shares are additive. |
| 2 | Ether.fi · locked_tokens_underlying · supply_partial (2) | ACCEPT, the same label on the underlying ETHFI (109,245,301 on 10-18) | **dump 10-13:** 109,950,019.31<br>**fresh:** ETHFI.balanceOf(sETHFI) on Ethereum 106,517,317.50 at 13:35, then 106,565,370.32 at 19:47 | **Holds.** The figure is still mainnet assets only. The L2 vaults hold 25,973,266 ETHFI more (F2). |
| 3 | Aethir · circulating_supply · onchain_vs_coingecko (31) | ACCEPT. Both figures are Aethir's published schedule: ours 24,053,550,151 (Oct 2026), CoinGecko's 20,128,764,593 (May 2026). | **dump 10-13:** ours against CoinGecko, +19.50%<br>**schedule** (`config.CIRCULATING_SCHEDULE`): Nov 24,798,862,034 (+23.20%), Dec 25,544,173,917 (+26.90%)<br>**CoinGecko:** not read (robots.txt) | **Holds only if** the live store still shows CoinGecko at 20,128,764,593 and ours on a schedule month. Check `r38_review_rows.py` first. Do not renew if CoinGecko has moved. |
| 4 | Aethir · locked_tokens_wrapper · supply_partial (33) | ACCEPT. Ethereum wrapper only (816.7M); "Arbitrum staking is not in it". | **dump:** 815,139,273.61<br>**fresh (R38):** ATH.balanceOf(0x3f69…) 826,104,594.18, which equals veAethir.totalSupply() to the wei<br>**EigenLayer vault 0x3cFc…, fresh:** totalDeposited 766,214,393 = eATH 550.4M (Ethereum) + 215.8M (Arbitrum) | **Holds, but the old text names the wrong exclusion.** The contract's `partial_reason` excludes the EigenLayer ATH Vault, which is not wired. Renew with the vault named. |
| 5 | Aethir · total_supply · supply_partial (34) | ACCEPT, PARTIAL label on the 42bn read on Ethereum | **fresh:** ATH totalSupply on Ethereum 42,000,000,000<br>**Axelar escrow:** 2,926,966,322.84, against Arbitrum's 2,926,955,935.18 (gap 10,387.66, unchanged since 10-14)<br>**Solana mint:** 18,438,555,444.81, not reconciled | **Holds.** Solana still has no identified Ethereum escrow. |
| 6 | World Mobile · total_supply_gross · out_of_bounds (32) | REJECT. Sum 269,379,305 < floor 1.42bn; Base "flat at 214,679,066". | **dump (run 20261130T215847Z):** 309,857,599.78, rejected<br>**fresh:** Arbitrum 93,778.56 + BNB 50,213,923.05 + Base 257,063,644.97 + Solana 2,486,253.19 = 309,857,599.78<br>**Cardano (11-30, Koios):** 650,808,702.58<br>**EVM + Cardano:** 960.7M < 1.42bn | **The rejection is correct, but the text is stale.** Base is no longer flat (recovery self-mints, F4). The ~1bn gap is the un-reissued legitimate Ethereum supply (G6-1a / option C). Renew the REJECT with the new numbers. It ends when Jake decides G6-1a or World Mobile publishes its re-issue ledger. |
| 7 | World Mobile · total_supply_gross · supply_partial (37) | ACCEPT. "Cardano-native WMTX is outside the EVM sum." | The same 309,857,599.78. The row says `stored_flagged` for a value that row 6 rejects in the same run, and the dump holds no `total_supply_gross` row. | **Holds, but the text is incomplete.** The un-reissued Ethereum supply is also outside the sum, and the value is never stored. Renew with both named. |
| 8 | Hyperliquid · gross_burn_tokens · supply_partial (35) | ACCEPT. The Assistance Fund is one of several HYPE burns. | **dump 10-13:** Fund 27,693.59 a day, core 2,893.98, EVM priority 144.80<br>**fresh:** HyperEVM 0x0 balance 323,333.32 HYPE (321,141 on 11-24)<br>**Fund:** not read today | **Holds.** The column is still the Fund leg alone, and the whole burn is `total_burn_tokens` (R21b). |
| 9 | Maple · treasury_holding_tokens_chain · supply_partial (36) | ACCEPT. The daoMultisig chain read (42,290,111); the transparency page is primary. | **dump:** 42,290,111.33<br>**fresh:** SYRUP.balanceOf(0xd6d4…a196) 42,290,111.325729, identical to the cent<br>**page (dump):** 77,660,000 | **Holds exactly.** |

The proposed renewal texts, all `until` 2026-12-31, are word for word in docs/r38_review_renewals.md. **Not applied.**
Two root fixes would stop the monthly renewals, and both are Jake's call:

- Row 1: drop `supply_is_partial` on `contracts.sethfi_shares`, because it is now a declared leg. F2 is the evidence
  that the L2 legs add.
- Rows 6 and 7: decide the G6-1a measuring point.

### The three expired entries outside the nine

All three belong to frozen projects. Renewing one changes no cell.

| # | Row | Old answer | Can it be confirmed here? |
|---|---|---|---|
| 29 | GEODNET · circulating_supply · flat_supply | ACCEPT. CoinGecko's GEODNET circulating is a rarely updated figure (462,360,759 recorded 10-07, 462,548,399.54 later), recorded but never the judge. The bridge reconciliation judges circulating. | No. It is a CoinGecko figure (robots.txt). The reasoning is structural and still holds while CoinGecko's figure stays static. |
| 30 | Near · circulating_supply · impossible_relation | ACCEPT. A known provider issue: CoinGecko's circulating and total in one response differ by 2 NEAR (1.5e-9). | No (CoinGecko). It holds only if the live pair is still a few NEAR apart. |
| 50 | Uniswap · circulating_supply · onchain_vs_coingecko | ACCEPT. Ours: total − dEaD − Timelock − distributor and vesting wallets (623,751,257 on 11-05). CoinGecko's basis also removes the Foundation wallet and the Aera vault. "re-check by 11-30" | Not here (CoinGecko). The entry itself asked for a re-check by 11-30, so it needs one before renewal. |

---

## F2. Ether.fi: are the L2 sETHFI shares additive to mainnet `sethfi_shares`?

**Answer: yes, they are additive.** sETHFI crosses chains by **burn-and-mint** through the vault's LayerZero Teller.
Nothing is locked in a mainnet bridge or OFT adapter, so a share on an L2 is not also counted in mainnet
totalSupply. The evidence is below. It confirms R14.4's five-chain figure (`sethfi_staked_all_chains_tokens`) and
supersedes the E4 caution in `_SETHFI_L2_E4` (config.py:100), which said "at least some L2 shares are bridged
representations of mainnet shares … a sum could count a stake twice".

**Nothing changes `supply_is_partial`.** `contracts.sethfi_shares` is the mainnet leg, so it is still partial by
construction. Ether.fi is frozen.

### What config says

- **`contracts.sethfi_shares`** (config.py ~18540): it reads `sETHFI.totalSupply()` on Ethereum, feeds
  `locked_tokens`, has `supply_is_partial=True`, and its `partial_reason` is "MAINNET ONLY … " + E4.
- **R14.4** (config.py ~46484-46545) wires the four L2 legs `sethfi_shares_{arbitrum,base,optimism,scroll}` and the
  Accountant `0x05A1…a32b` `getRate()`. It defines `MULTICHAIN_STAKE["Ether.fi"]`, with
  `LOCK_DISPLAY_METRIC = sethfi_staked_all_chains_tokens`, as a declared handover.
- **Jake's probes16** (config.py ~18314, ~20683): mainnet burns with no ETHFI out are "sETHFI BRIDGED out by
  LayerZeroTellerWithRateLimiting 0x35dD2463…". `0xe0080d2F…` is ETHFI's OFT lockbox, which is a lockbox for the
  **ETHFI token**, not for sETHFI.
- **`fixtures/real_etherfi.json`** (10-13 vintage) holds only the mainnet leg (`locked_tokens` 88,054,755.82). The L2
  legs post-date the dump.

### The reads (fresh, 2026-12-01 ~19:47 UTC)

`sETHFI.hook()` returns the same Teller on every chain, and `Teller.accountant()` returns the same Accountant on every
chain. That means one vault deployment and one rate across all five chains.

| Chain (block) | sETHFI totalSupply | Teller (hook) | ETHFI token (Accountant.base()) | ETHFI held by sETHFI | ETHFI per share |
|---|---|---|---|---|---|
| Ethereum (26,537,441) | 84,030,544.572191 | 0x35dd2463…c179b | 0xfe0c3006…f9cc0eb | 106,565,370.32 | 1.2682 |
| Arbitrum (529,245,875) | 2,194,419.749515 | same | 0x7189fb5b6504bbff6a852b13b7b82a3c118fdc27 | 2,551,685.03 | 1.1628 |
| Base (64,819,936) | 297,526.235104 | same | 0x6c240dda6b5c336df09a4d011139beaaa1ea2aa2 | 333,168.07 | 1.1198 |
| Optimism (160,277,793) | 27,085,540.021919 | same | 0xe0080d2f853ecddbd81a643dc10da075df26fd3f | 23,088,412.94 | 0.8524 |
| Scroll (36,164,120) | 5,756.153702 | same | 0x056a5fa5da84ceb7f93d36e545c5905607d8bd81 | 0.00 | 0 |
| **All five** | **113,613,786.732430** | | | **132,538,636.36** | |

**Mainnet escrow candidates.** If the L2 shares were locked on mainnet, these would hold the locked sETHFI:

| sETHFI.balanceOf on Ethereum | Balance |
|---|---|
| ETHFI OFT lockbox 0xe0080d2F853ecDdbd81A643dC10DA075Df26fD3f | **0.000000** |
| Teller 0x35dD2463fA7a335b721400C5Ad8Ba40bD85c179b | **0.000000** |
| the vault itself | 224.39 (dust) |

The lockbox holds **ETHFI**, not sETHFI: 37,601,920.85. That equals the four L2 ETHFI token supplies:
7,568,613.62 + 820,181.70 + 29,198,266.61 + 14,118.48 = 37,601,180.41, a difference of 740.44, which is messages in
flight. So the ETHFI token is lock-and-mint and must never be added across chains. That concerns total supply. It is
not about the stake.

### One bridge transfer, traced end to end (burn on Ethereum, mint on Optimism)

**Ethereum, tx `0x1189ba073ba3046d6b46b50cbca950889c7b5138da2315eb7830d404f11f11cd`** (block 26,537,021,
2026-12-01 18:21:23 UTC):

- sETHFI `Transfer(0xf4e147db…, 0x0, 9,879.0951)`: a **burn**. 0xf4e147db… is the ether.fi Cash TopUpFactory, per
  config.
- The vault emits `Exit` with asset = 0x0, amount 0 and shares 9,879.0951, meaning shares burned **with no ETHFI
  paid out**.
- The Teller 0x35dd… emits.
- The LayerZero EndpointV2 0x1a44…728c emits **PacketSent**.
- **No ETHFI moves** in the transaction.

**Optimism, tx `0x7a4bec9416e6c0f087f6efbe04b5dc503774196485f84ecc1c16c13278053c3d`** (block 160,275,650,
2026-12-01 18:34:37 UTC, 13 minutes later, delivered by the LayerZero executor 0x2d2e…666e):

- sETHFI `Transfer(0x0, 0x3a6a7245…6b87, 9,879.0951)`: a **mint** of the same amount.
- The vault emits `Enter` with asset = 0x0, amount 0 and shares 9,879.0951, meaning shares minted **with no ETHFI
  deposited**.
- The Teller emits its receive event, and EndpointV2 0x1a44…728c emits PacketDelivered.

Mainnet totalSupply fell by the shares that left, and Optimism's rose by the same amount. A bridged share is counted
on exactly one chain.

### The arithmetic: one pool, one rate

**Additive (R14.4):** 113,613,786.73 shares × 1.2071578 = **137,149,772 ETHFI** of stake.

ETHFI found in the five vaults is 132,538,636.36. The gap of 4,611,136 matches the vault's Symbiotic strategy
position, which held 4,633,561 on 2026-11-19 (docs/r13_etherfi_pack.md (a)). It was not re-read today, because only a
truncated address `0x21DbBA98…` is on file. R13 reconciled the same identity to 0.01% (138,031,058 against 138,047,108).

**Not additive (the E4 hypothesis):** the stake would be the mainnet shares alone, 84,030,544.57 × 1.2071578 =
101,438,130 ETHFI. The vault system holds about 137.15M, so **about 35.7M ETHFI would back no share at all.** That is
exactly the L2 shares × rate: 29,583,242.16 × 1.2071578 = 35,711,642.

**Why the ETHFI per share differs by chain.** E4's reason for not summing was that ETHFI per share differs by chain:
1.268 on mainnet against 1.163 / 1.120 / 0.852 / 0 on the L2s. That is the pool being rebalanced across chains under
one Accountant rate. Mainnet holds 5,127,240 more than its shares × rate, Optimism 9,608,109 less, and the strategy
position covers the rest. Burn-and-mint makes the shares fungible, and the rate prices all of them.

**For Jake:** these are the facts behind row 1 of F1. If `supply_is_partial` on `sethfi_shares` is ever dropped, or
the E4 text reworded, that is a frozen-project change for him. Not done here.

---

## F3. World Mobile BNB buyback funding: how it would be wired as company-stated revenue-funded, funder untraced

**Facts on file.**

- **The buyback contract 0xDFb707d783D31C8E91114dE7Af55552e20335BEb** is at the same address on Base and BNB, with
  owner 0x4f696c3e…2277. It buys WMTX with a stablecoin and holds it (docs/r37_world_mobile.md, check (c)).
- **The BNB funding:** Jake's laptop trace (`wm_bnb_usdt_trace.py`, R38, relayed by the lead) found **13,001.00 USDT
  into the contract from two EOAs, one of them exchange-like**. R37 implied ≈ 13,001.5 USDT (balance 8,861.77 + spent
  4,139.23). The funders' addresses are in Jake's output, not in the repo.
- **The Base funding** (USDC, implied ≈ 13,101.0) **has not been read at all.**
- **The company statement:** World Mobile's MiCA whitepaper, G.13 / G.15
  (https://worldmobiletoken.com/mica_whitepaper_wmtx.pdf, read 2026-09-15/17, config.py ~6240), says revenue buys WMTX
  that is "distributed as rewards to node operators and stakers".

**Where it sits today (R38b block, config.py ~53990-54080):**

- `wm_buyback_revenue_usd` = `wm_buyback_base_usd` + `wm_buyback_bsc_usd` (`DECLARED_SUM_VIEWS`, on days both chains
  are read). It is credited as holder value through `HOLDER_VALUE["World Mobile"]["distributed_extra"]`.
- `distributed_extra` is credited without a funding test. `config.holder_funding` defaults to "revenue", and
  `extra_credit_share` is absent, so the default is 1.0.
- Buying pressure is `FLOAT_BUYING_BOUGHT["World Mobile"] = wm_buyback_bought_tokens`. That path in
  `free_float.buying_views` bypasses `holder_funding`.
- So the wiring as it stands already **credits** the purchases as revenue-funded, by decision 2's rule ("bought with a
  stablecoin"). What it lacks is the **basis**: the text says nothing about the funding being company-stated and the
  funder untraced.

### The proposed wiring (NOT APPLIED)

It would go in a new "ROUND 39 — WORLD MOBILE" block at the end of config.py:

```python
# R39 F3 (PROPOSED): the buyback's funding is COMPANY-STATED revenue; the funder is UNTRACED
WM_BUYBACK_FUNDING = {
    "basis": "company-stated",
    "statement": "World Mobile MiCA whitepaper G.13/G.15 (worldmobiletoken.com/mica_whitepaper_wmtx.pdf, read "
                 "2026-09-17): network revenue buys WMTX, distributed as rewards to node operators and stakers",
    "traced": {"bsc": "13,001.00 USDT into 0xDFb7…5BEb from two EOAs, one exchange-like — NOT traced to World Mobile "
                      "revenue (wm_bnb_usdt_trace.py, Jake <date>)",
               "base": "the USDC funding of 0xDFb7…5BEb on Base is NOT READ (implied ≈ 13,101.0)"},
    "decided": "proposed R39 (Jake to confirm)"}
HOLDER_VALUE["World Mobile"]["extra_why"] = (
    "the stablecoin the buyback contract spent on WMTX (Base USDC + BNB USDT, wm_buyback_revenue_usd) — REVENUE-FUNDED "
    "AS COMPANY-STATED (MiCA whitepaper G.13/G.15); the funder is UNTRACED (BNB: 13,001.00 USDT from two EOAs, one "
    "exchange-like; Base: not read); the Safe's recovery self-mint never counts (R38b)")
HOLDER_VALUE["World Mobile"]["funding"] = [
    ("2026-11-11", None, "revenue", "company-stated (MiCA G.13/G.15); funder untraced — R39 F3")]
```

`METRICS["wm_buyback_revenue_usd"]["label"]` would gain the suffix " — funding COMPANY-STATED, funder UNTRACED". The
`wm_buyback_bsc_usd` / `wm_buyback_revenue_usd` rows keep tier 2 (the amounts are contract reads). The funding basis
is a separate claim, and it would be labelled `company-stated` in the label and the note, never as a tier.

| Item | Value |
|---|---|
| Metric | `wm_buyback_revenue_usd` (the credited holder value) and `holder_value_revenue_usd` built from it. The buying line `wm_buyback_bought_tokens` does not change. |
| Views | Summary and Comparison: Holder value yield, Payout ratio, Net holder yield. A3 Revenue Buyback: the holder-value cells. Credibility: the funding note. |
| Source label | `derived:sum(wm_buyback_base_usd+wm_buyback_bsc_usd)` with the source rows `wm_chain:chain:{base,bsc}:Transfer({USDC,USDT} out of 0xDFb7)`. The note adds "funding: company-stated, funder untraced". |
| Tier | 2 for the amounts. The funding basis is "company-stated": a primary issuer statement (an EU MiCA filing), not an on-chain trace. |

**What a cell would read** (Summary, Holder value yield), with illustrative arithmetic on the dump:

> **0.77%** — credited: the stablecoin the buyback contract spent on WMTX (Base USDC + BNB USDT, contract reads, tier 2).
> Revenue-funded **as company-stated** (World Mobile MiCA whitepaper G.13/G.15); **funder untraced**: the BNB leg's
> 13,001.00 USDT came from two EOAs, one exchange-like; the Base leg's USDC funding is not read.

The arithmetic: Base $4,191.20 + BNB $4,194.84 = **$8,386.04**, spent 2026-11-11..11-30 according to the dump
`fixtures/real_world_mobile.json`. Taking all of it inside a trailing 30 days, × 365/30 = $102,030 a year, divided by
the market cap $13,249,666 (CoinGecko, 2026-12-01) = **0.770%**. This is illustrative only: the build's own window
decides the real cell, and the BNB leg forms only once the laptop run stores it (`WM_LAPTOP_BY` 2026-12-08).

**What changes:**

- **Holder value:** nothing numerically, against the current wiring. The same $8,386.04 is credited, and only the
  basis is said. The real choice is the alternative, the Ether.fi precedent (item 18 / B9: funding not established
  as revenue → "treasury", **recorded, not credited**). Under that, HVY reads 0 credited and $8,386.04 is recorded as
  `holder_value_other_usd`. Company-stated revenue gives 0.77% (illustrative); treasury gives 0%.
- **Buying pressure:** none either way. `FLOAT_BUYING_BOUGHT` counts the 543,939.44 WMTX bought (270,280.65 Base +
  273,658.79 BNB, dump) as buying whatever the funding, which is 0.0747% of the 728,647,811.66 free float over the
  window. A purchase removes float tokens however it was funded.
- **A caveat if Jake picks "treasury":** the generic buying path (`free_float.py` ~262) zeroes non-revenue days, but
  the World Mobile path returns before that test. The two would disagree. Under the company-stated reading they agree.

**What it would NOT claim:**

- that the 13,001.00 USDT is World Mobile revenue on chain;
- that the exchange-like EOA belongs to World Mobile or to any named exchange;
- that the Base USDC was funded from revenue (it is not read);
- that any customer revenue series exists (`revenue_usd`, `fees_usd` and `customer_revenue_usd` stay BLOCKED to
  2027-01-31; S13 stays n/a);
- that the Safe's 4,769,198 recovery self-mint is holder value (it never is);
- that the figure is "verified". It reads "company-stated, funder untraced" until a funding tx traces to a World Mobile
  revenue wallet or the official feed says so.

---

## F4. World Mobile: the recovery minter's self-mint recipients, written out in full

The WMTX token on Base is **0x3e31966d4f81C72D2a55310A6365A56A4393E98D** (config.py:7051, `contracts.token_base`;
`decimals()` = 6, read fresh). The recovery minter is `WM_CHAIN["recovery_minter"]` =
0x03fb0f5caba1f02d6582f55839ac2cff29330254.

**The read:** keyless `eth_getLogs` of WMTX `Transfer` with `topics[1]` = the minter (everything it sent) and
`[0x0, minter]` (its mints), over Base blocks 51,050,000..64,830,000 (2026-09-08..12-01).

- `base.gateway.tenderly.co` caps a call at 1,000 blocks without a key: "maximum 1000 blocks without an access key".
- `base-rpc.publicnode.com` serves 50,000-block windows, so the read used publicnode with 50,000-block windows.
- Scratch script: /tmp/claude-0/-home-user-Crypto-Tracker/e84ff2c6-8546-5133-82ff-742643596bbf/scratchpad/r39/show/f4.py.

**Result: complete.** 276 windows were read. The last window, 64,800,000..64,830,000, ran past the head and was
re-read to the head 64,822,944: 0 logs. The minter received **20 mints from 0x0**, totalling 81,131,593.994847, and
sent **62 transfers**, also totalling 81,131,593.994847. It holds 0 now. The 20 mints are:

- 2026-09-22: 23,276,831.334, and 2026-09-23: 17,951,875.36. These two are the declared restatement (G6), which is
  not new supply.
- **18 self-mints from 2026-10-05 to 11-30: 39,902,887.300847.** This matches R37b's 39,902,887.30 to the cent.

**The six truncated recipients, in full.** Every one matches the prefix and suffix on file and the amount on file
(R37b rounded to the cent). "Now" is WMTX.balanceOf, read fresh on 2026-12-01.

| On file (R37b) | Full address (Base) | From the minter | On file | Tx | Their self-mints (block, UTC date) | Type | Holds now |
|---|---|---|---|---|---|---|---|
| 0x72d4efe7…76a4 | **0x72d4efe70aaaea3ac9ec85cccfa11ddee0fb76a4** | 12,840,322.350937 | 12,840,322.35 ✓ | 2 | 52,979,903 (10-23) | EOA | 12,840,322.350937 |
| 0x0d070796…92fe | **0x0d0707963952f2fba59dd06f2b425ace40b492fe** | 11,142,105.591699 | 11,142,105.59 ✓ | 2 | 53,277,638 (10-30) | EOA | 1,271,546.907899 |
| 0x4ea63c96…c53b | **0x4ea63c967bedcb92e69de288c965afaed75ec53b** | 5,411,820.177000 | 5,411,820.18 ✓ | 4 | 1,000 (11-24) + 1,803,606.726 (11-25) + 1,803,606.726 (11-26) + 1,803,606.725 (11-27) | EOA | 5,411,820.177000 |
| 0x0529ea58…53b7 | **0x0529ea5885702715e83923c59746ae8734c553b7** | 2,496,023.125119 | 2,496,023.13 ✓ | 2 | 56,389,391 (11-12) | EOA | 2,509,146.420119 |
| 0x3e35737e…b751 | **0x3e35737ed4a3d856ab4c9882e897703190cab751** | 1,158,916.923768 | 1,158,916.92 ✓ | 2 | 55,574,029 (11-10) | EOA | 559,749.477954 |
| 0x4ff1d40f…09a1 | **0x4ff1d40fb7b56665bf95d8d8e3a5320de46709a1** | 1,039,794.733005 | 1,039,794.73 ✓ | 2 | 55,152,581 (11-09) | **contract** (1,868 bytes of code) | 56,075.513578 |

The mint transactions are:

| Recipient | Mint tx (block) |
|---|---|
| 0x72d4…76a4 | 0x480d7d72867d52f0c9f48cde5a8f44883c953ae6c7d9c49a07ac014ee076ff63 |
| 0x0d07…92fe | 0x08f8cfe6e848b0493c22400e40a14830a2d23af21e26605a44b35843081c5a6c |
| 0x0529…53b7 | 0x02a9d4eaa6c22d9f22a44f2f28e8e9c6f687a59724f612a3321fe55f5dfdc63e |
| 0x3e35…b751 | 0x6eabc19f60a1b6219decb2bb423003bb5d2b2f2ecc8db2d9bbafea7951267c33 |
| 0x4ff1…09a1 | 0x42b174056a1177e83440ca194ae2efd371fea3dbd00693e42b6508dec0c6f087 |
| 0x4ea6…c53b | 0x6dc8a657890bfd3a01ffa76403b3501e9363aeb930a75e0660200fd8b3305651 (61,607,962)<br>0x50db96e0ed068be2adf094b0836f569f8b0b464f8645f82b2d226aae9ecba5af (61,999,905)<br>0xb12d857b68c20f00c23b2e1ca1a90d481d0a9272eb30b9ed51611b6070a8e342 (62,359,203)<br>0x052d409d2cf3d64d48817df77858982cb4ab3d6a3036541a6bc1c1fff81f7ca7 (62,838,788) |

Each one is a basescan.org/tx/ link.

**The minter's other recipients.** These were already in full on file, or are new here:

| Recipient | From the minter | Note |
|---|---|---|
| 0x0b6e6E04…d8e3 | 4,769,198.000000 | The buyback Safe (11-26) |
| 0x58f46f0e…84a2 | 1,024,976.674523 | The claim contract, 6 tx |
| 0x5b4d69eb…237b | 19,153.475431 | |
| 0xb0a3a2b60e969afd26561429aa4c1444c57e4411 | 23,276,831.334000 | **New in full.** The 09-22 restatement. EOA, holds 1,776,832.334 now. |
| 0x8aa423252c36b50290f7c36ea5260f4fb07fdf4d | 17,951,875.360000 | **New in full.** The 09-23 restatement. EOA, holds 0. |
| 0xeca5c4dc08c9df79c2f0fc3f1341d420bc2bfae9 | 566.249365 | Dust |
| 0xed78399018aa46031a52a1a24e98e446fdbafcd5 | 10.000000 | Dust. It received the 10-05 mint of 10. |

**Address poisoning.** The other 34 of the 62 transfers are zero-value transfers to 15 lookalike addresses, for
example 0x72d41aa6…76a4 and 0x4ea60b49…053b. They share only the first 4 and last 4 hex characters, so the
8-character prefixes on file tell them apart. All 34 are ignored.

**Two things to note before wiring:**

- **0x4ff1d40f…09a1 is a contract, not an EOA.** Name its type, for example a Safe or a vesting contract, before
  calling it an issuer wallet.
- **0x0d07…92fe and 0x3e35…b751 have already sent most of what they received** (they now hold 1.27M and 0.56M). On
  an issuer list, only the balance still held would leave the float. The flow out of them is the self-mints reaching
  the market.

Output: /tmp/claude-0/-home-user-Crypto-Tracker/e84ff2c6-8546-5133-82ff-742643596bbf/scratchpad/r39/show/f4_out.json

**Laptop confirmation (Alchemy, read-only):**

    python wm_selfmint_recipients.py

- It reuses `wm_bnb_usdt_trace.py`'s Alchemy client: the key comes from `.env`, is never printed, and anything after
  `/v2/` is cut.
- It calls `alchemy_getAssetTransfers` on `base-mainnet` from 2026-09-20.
- **It prints:**
  1. every self-mint (0x0 → minter) with its date, amount and basescan link, and the total;
  2. every recipient of the minter, in full, with the amount, number of transfers, first and last date, and
     contract or EOA. A recipient that matches a truncated address on file is marked
     `MATCHES on-file 0x72d4efe7…76a4 (12,840,322.35; diff +0.00)`. Any address on file that is not found prints
     `NOT FOUND`.
  3. the minter's balance now.
- **Paste back** the whole output. Every recipient should match its on-file amount, with diff +0.00 for those
  recorded to the cent.

**Not wired.** The list stays PROPOSED (docs/r37_world_mobile.md § R38b). Its wiring is Jake's insider-list decision,
and `INSIDER_SHARE_ROUTES["World Mobile"]` stays BLOCKED to 2027-01-31.

---

## F5. NEAR: `FROZEN_REVISABLE["Near"]`

**The declaration** (config.py ~52720):

```python
"Near": [{"pattern": r"(?i)p2p|settlement|\bNRR\b",
          "series": "p2p_transfer_volume_usd (and the settlement / NRR / key cells built on it)",
          "why": "NEAR's P2P leg is restated for 2026-02-12..13 and 02-15..28 on 1 Dec (near_p2p_history.py restate …)",
          "until": "2026-12-31"}]
```

**How it acts.**

- `config.frozen_revisable("Near")` returns the entry while `date.today()` ≤ `until`. That is the **machine's clock,
  not the build's as-of**.
- `project_freeze.undeclared` skips any cell key matching the pattern: a move there needs no `FROZEN_MOVES`
  declaration.
- Every other cell must match a declared `{to, why, date}`. `FROZEN_MOVES["Near"]` is empty today.

**The cells it covers.** Of the 632 NEAR cells in `tests/fixtures/frozen_near.json`, 25 match the pattern. All are on
A1 Infrastructure.

- **audit (13):**
  - Detail — Settlement leg: DEX volume Q0; Detail — Settlement leg: P2P transfer volume Q0
  - NRR HEADROOM (settlement); NRR HEADROOM (trading throughput)
  - NRR ON SETTLEMENT VOLUME; NRR ON TRADING THROUGHPUT
  - Settlement volume, trailing 365d; Settlement volume: last date of the NRR inputs
  - Trading throughput, trailing 365d (it matches on "NOT settlement volume")
  - Trend — a1_nrr_settlement / a1_nrr_settlement_headroom / a1_settlement_volume
  - Which NRR is meaningful here
- **reader (12):**
  - NRR headroom (settlement / throughput); NRR on settlement / on trading throughput
  - Settlement inputs: last date; Settlement per token, 1-yr change; Settlement volume, 365 days
  - Settlement/token 1-yr chg, latest / −1 / −2 / −3 qtrs
  - Which NRR is meaningful

**Two gaps in the pattern, found on the baseline:**

1. **Too wide.** It also frees six cells that P2P history never touches: NRR ON TRADING THROUGHPUT and NRR HEADROOM
   (trading throughput), each in both the audit and reader versions, plus Trading throughput trailing 365d and
   Detail — Settlement leg: DEX volume Q0. These are DefiLlama DEX and perps throughput cells, and the regex lets them move
   undeclared.
2. **Too narrow.** It misses **`reader|Summary|Archetype key`**, which reads "history filling - forms on 2028-03-30"
   on the baseline. That is NEAR's A1 key, the settlement-per-token 1-year change. Each backfill chunk moves its
   "forms on" date, and at the floor it forms a number (R38: March 2027 run). The same goes for **`reader|A1
   Infrastructure|Key: change vs previous quarter`**, which reads n/a. Neither key contains p2p, settlement or NRR, so
   **even in December these moves are undeclared**.

**What happens on 2027-01-01 if the date is not extended.** `frozen_revisable("Near")` returns `[]`. All 25 pattern
cells fall back to per-move declarations. docs/r38_near_backfill.md schedules the history chunks over the January,
February and March 2027 runs, with April if December takes one chunk and May if Ethereum's R20 pieces run first. Each
of those runs moves:

- the stored settlement run's start (r0);
- the 365-day sum cells (`Settlement volume, 365 days`, `NRR on settlement`, the headroom);
- the forms-on texts;
- at the floor, the key.

So **`project_freeze --compare Near` reports undeclared moves after every January-March run**, and Jake's freeze check
on NEAR fails each month until each move is declared or the baseline is rewritten.

**The proposal (not applied): extend to 2027-04-30.** Narrow the pattern and add the key cells:

```python
"Near": [{"pattern": r"(?i)^(?!.*throughput)(?!.*DEX volume).*(p2p|settlement|\bNRR\b)"
                     r"|^reader\|Summary\|Archetype key$|^reader\|A1 Infrastructure\|Key: change vs previous quarter$",
          ..., "until": "2027-04-30"}]
```

On the baseline, the narrowed first half matches 19 cells (the 25 less the six throughput / DEX cells). Adding the
two key cells gives 21 (both counts checked).

**Why 2027-04-30.**

- The December approval as it stands (`chunks` None, one chunk) puts the floor at the **April 2027 run**. With
  `chunks: "fit"` it is the March 2027 run.
- The key forms at the March 2027 run in both cases.
- The April run is on the 1st-2nd of the month and the build follows, so 04-30 covers it with a margin. It does not
  leave a standing exemption open for months after the history has landed.
- If Ethereum's R20 pieces take December's room (floor May 2027), extend once more in April with that reason, or
  declare May's moves.
- After the last chunk, rewrite the NEAR baseline (`python project_freeze.py --write Near`, Jake's call) and let the
  entry lapse.

**The alternative: declare moves per run.** A `declare_later_move("Near", <cell>, <new value>, why, date)` for every
moved cell after each run. That is about 19-21 cells × 4-5 runs, roughly 100 declarations. Each needs the exact new
value, which is known only after the run's build, so it costs a config commit after every monthly run. It is precise,
but it is churn for a series that is declared to be landing.

**Recommendation:** extend to 2027-04-30 with the narrowed and widened pattern. Use per-run declarations only for a
cell outside it.

`FROZEN_REVISABLE["Ethereum"]` (settlement after 2026-08-25, the EthP2PBigQuery fill) also lapses on 2026-12-31. If
the fill has landed, let it lapse. If not, it needs the same decision.
