# R40 — World Mobile: the September 2026 hack, the Base recovery mints, and the buyback's funding basis

Lane WORLD MOBILE, items 1 and 6 (Jake 2026-12-02). Read and written 2026-12-02.

**R41 (2026-12-02): Jake approved decisions 1–3 and they are wired — see "R41" at the end. Where the R40 text below
says "not wired" / "Jake decides", the R41 section supersedes it.**

- **Item 1 (the hack).** Show, don't wire. Nothing in this commit changes a World Mobile number. The only config change
  for item 1 is a label fix for 0x58f4…84a2 (d).
- **Item 6 (the buyback's funding basis).** Approved by Jake and wired. It is a text and basis change only: the credited
  dollars are the same.
- **Config block:** "ROUND 40 — WORLD MOBILE", at the end of config.py. No earlier config line was edited.
- **New read-only laptop script:** `wm_r40_store_check.py`.

## Short answer

1. **The hack is confirmed on chain to the token, and World Mobile's own post gives the same figures:**
   - 503 unauthorised mints, totalling **500,479,231.22 WMTX**, on the Ethereum contract
     0xDBB5Cf12408a3Ac17d668037Ce289f9eA75439D7.
   - They ran from block 26,016,082 (2026-09-20 03:38:23 UTC) to block 26,016,274 (04:16:47 UTC).
   - The snapshot block is **26,016,081**. Ethereum's legitimate supply at that block was **1,013,930,149.415209**.
     That is not Wiston's ~1,020,252,845, which I could not reproduce at any block.
   - PeckShield's 53.838M is one recipient's share of the mints: 53,838,000 to 0x2dcc…1dfe. The rest went to
     0x83f4…09c5 (445.1M) and to two smaller wallets.
   - Jake's rule (hack mints are not supply) already holds in every World Mobile series. Nothing reads the Ethereum
     contract's supply, and option C's Ethereum leg is the pre-exploit snapshot figure.
   - **One gap, new here.** On 2026-09-20, after the snapshot, Chainlink CCIP's pool burned **20,606,101.81 WMTX** on
     Ethereum and bridged it to other chains. Only 64,117 of it is covered by the senders' own snapshot balances. These
     tokens now sit inside the Base / BNB / Arbitrum / Solana supply (`total_supply_gross`). Today no cell uses that
     supply: it is rejected by its bound and never stored. This is a decision for Jake (§ 3).
2. **Testing whether the 20 Base recovery mints re-issue pre-exploit balances.**
   - **Matched exactly:** 27,719,211.90 of the 18 self-mints made from 2026-10-05 onwards (69.5%). Each matched amount
     equals one or two Ethereum addresses' balances at block 26,016,081, to the micro-token.
   - **Unmatched:** 12,183,675.40 of those 18 self-mints, plus the two 2026-09-22/23 mints (41,228,706.69). The
     09-22/23 mints went to exchange-like wallets and a WMTX/WETH pool on Base.
   - **None is a "not a re-issue" on the evidence.** The unmatched ones go to exchanges, pools and Safes, whose Ethereum
     side cannot be summed address by address without labels.
   - On the evidence, the self-mints are a **migration**. "Recovery self-mints net 38,877,910.63 = new supply (e)" is
     wrong for at least 27.7M of it.
3. **Before and after on the repo dump** (as-of 2026-12-01):

   | Measure | Now | Matched re-issues are a migration | All self-mints are a migration |
   |---|---|---|---|
   | Dilution (e) | 20.68% | 7.06% | 0.85% |
   | TOTAL DILUTION | 21.75% | 8.13% | 1.92% |

   - The market cap, total supply, free float and holder value yield do not move.
   - Not wired: Jake decides.
4. **Item 6** is wired.
   - The holder value yield on the dump is **0.191%** (not F3's illustrative 0.77%: the build annualises over its
     90-day window).
   - It is unchanged under item 1's treatment, because the market cap and free float do not move.

## Sources (read 2026-12-02)

| Source | Read? | What it gave |
|---|---|---|
| worldmobile.io/blog/post/wmtx-ethereum-bridge-exploit-incident-details-and-recovery-information | **read** (HTTP 200; robots.txt has no Disallow) | **Primary, the issuer's own post.** First mint 03:38:23 UTC, block 26,016,082. Last mint 04:16:47 UTC, block 26,016,274. **500,479,231.22 WMTx in 503 mint transactions.** Minting sender 0xa7a31d206042b8a3e81aa4cf8c68c1b76856ee48. Recipient 0x63bbc71c034bc99a905d5594df985c218a35d392. First mint tx 0xa0c510d2…c245, last mint tx 0x66bc3af2…cfe2. **Snapshot at block 26,016,081.** 24 Sep: minting stopped and Ethereum WMTx permanently deprecated. 3 Nov: recovery opened for the first eligible batch. "WMTx on Base, BNB Chain and Cardano was not affected." Some MEXC / Bitpanda transactions are still under investigation. The only portal is migrate.worldmobiletoken.com |
| x.com/wmchain/status/2101538765332431188 (and …/2102022548225437788, which the blog names) | **not readable: robots** | x.com robots.txt: `User-agent: *` / `Disallow: /`. Not fetched. |
| migrate.worldmobiletoken.com | **not readable: 403** | Cloudflare block ("Sorry, you have been blocked") from this tool and from WebFetch. Its robots.txt request answered HTTP 404 with the app shell, whose meta description reads: "Recover your WMTX from Ethereum to Base. Connect the wallet that held it at the snapshot, burn it, and receive the same amount at the same address." Nothing else was read. |
| SingularityNET's incident report | **not found** | singularitynet.io (robots allows) sitemaps hold no incident post. A web search (2026-12-02) found only third-party coverage (PeckShield 53.838M; Protos/Bitquery "500M WMTx"). The 500.6M / 503 figure is World Mobile's own (above), confirmed on chain. |
| Ethereum chain (keyless: mainnet.gateway.tenderly.co, rpc.mevblocker.io; publicnode answered 403 to archive reads) | **read** | See the table below. |
| Base chain (keyless: base-rpc.publicnode.com) | **read** | The minter's and the recipients' transfers, blocks 51,600,000..65,074,613; code / nonce / Safe owners / pool tokens |
| CoinGecko | **not fetched** | Robots disallows /api/v3. Reasoned from the dump's stored circulating series (§ 2c). |

**On-chain facts (Ethereum, read 2026-12-02).**

- **Supply at the snapshot.** `totalSupply()` at block 26,016,081 = **1,013,930,149.415209**.
  - I rebuilt it from all 111,745 Transfer logs from deployment (block 19,311,796) to the snapshot: the same figure,
    to the micro-token.
  - At the snapshot there were **2,895 holders** with a positive balance, and none with a negative one.
- **The hack mints.** Mints (Transfer from 0x0) in blocks 26,016,082..26,016,274 come to **503 logs, totalling
  500,479,231.217272**. Every one goes to 0x63bb…d392, then:
  - 445,139,793.52 to 0x83f4…09c5
  - 53,838,000 to 0x2dcc…1dfe
  - 750,718.85 each to two other wallets
- **One later mint is not part of the hack:** 50,000 to 0x0521…def1 at block 26,016,371. It came in through CCIP's
  OffRamp, so it is a legitimate bridge-in that landed after the snapshot.
- **Supply over time:**
  - after the last hack mint: 1,506,965,074.50
  - by 09-29: 1,493,853,278.83 (Wiston's 1,493,853,279; = snapshot + 500,529,231.22 minted − 20,606,101.81 bridged out)
  - now: 1,492,656,074.04 (a further 1,197,204.79 burned in the migration, 10-27..12-01)
- **The contract.**
  - Not a proxy: the EIP-1967 implementation and admin slots are 0.
  - Runtime 13,854 bytes, with selectors for `mint`, `burn`, `burnFrom`, `permit` and `grantRole`.
  - `DOMAIN_SEPARATOR()` answers (Permit). `MINTER_ROLE()` and `BURNER_ROLE()` answer (AccessControl).
  - `paused()` reverts, and the code has no `pause()`, `blacklist` or `upgradeTo` selector. So there is no pause,
    blacklist or clawback, as Wiston says.
  - The ERC20Capped 2B cap is on file from the verified source (config, 2026-09-14). `cap()` was not re-read: the RPC
    answered 429.

## 1. The 20 Base recovery mints, mint by mint (item 1a)

**Method.**

- Each Base amount is compared with the recipient's Ethereum balance at block 26,016,081.
- Where the recipient forwarded the tokens, the forwarded-to address is compared too.
- Where there is no single-address match, the amount is searched for as a sum of two or three of the 2,895 snapshot
  balances, to within 0.001 WMTX.
- Classes:
  - **matched**: the amount equals snapshot balances to the micro-token.
  - **re-issue, unmatched**: the recipient is an exchange, pool or Safe, or held a balance, but the amount is not
    explained address by address.
  - **not a re-issue**: evidence against. None was found.

| # | Date (UTC) | Base mint | Went to (via the minter) | Ethereum at the snapshot | Class | Evidence |
|---|---|---|---|---|---|---|
| 1 | 09-22 13:17 | 23,276,831.334 | 0xb0a3a2b6…4411 (EOA). It forwarded 21,500,000 to 0xab782bc7…e1bc and holds 1,776,832.334 | 0xb0a3 held 562,280.01. **0xab782bc7 held 5,623,529.29, with an Ethereum nonce of 881,895: an exchange hot wallet.** | re-issue, unmatched (exchange) | World Mobile's Telegram (on file, G7 0a): "planned WMTX minting on Base … for centralized exchange trading to resume". No sum of ≤3 snapshot balances gives it. |
| 2 | 09-23 13:03 | 17,951,875.36 | 0x8aa42325…df4d (EOA, nonce 0 on Ethereum), then onward: Safe 0xa9f9…7dfd (2-of-3, v1.4.1) 9,141,351.69; **WMTX/WETH pool 0x18c7…86e2** 7,860,523.67; 0xc92c… 750,000; 0x0518… 200,000 | 0 at every one of these addresses | re-issue, unmatched (pool liquidity + a Safe) | the same Telegram notice; the pool's token0 is WMTX and token1 WETH on Base |
| 3 | 10-05 05:18 | 10 | 0xed783990…fcd5, a 2-of-3 Safe (v1.5.0) | 0 | test mint | Together with #4, it closes an exact match (see #4) |
| 4 | 10-23 09:52 | 12,840,322.350937 | 0x72d4efe7…76a4 (EOA; holds it all) | 0x72d4 held 3,017,916.99 and **0xb71a3475…e356 held 9,822,415.360937** | **matched** (two addresses) | 3,017,916.99 + 9,822,415.360937 = 12,840,332.350937 = this mint + the 10 of #3, to the micro-token |
| 5 | 10-30 07:17 | 11,142,105.591699 | 0x0d070796…92fe. It sent 10,464,461.49 on to ~180 addresses and holds 1,271,546.91 | **0x0d07 held 5,410,045.098114. Its Ethereum nonce is 10,192,629: an exchange hot wallet** | **matched 5,410,045.10** (its own balance); **unmatched 5,732,060.49** | No ≤3-balance sum gives the excess. An exchange's re-issue is its customers' total across its wallets. |
| 6 | 11-09 10:41 | 1,039,794.733005 | 0x4ff1d40f…09a1, a contract with owner() 0xc8e4…7a10. It sent 983,719.22 on to the WMTX/WETH pool 0x18c7 | 117.64 | re-issue, unmatched (pool liquidity) | Same pool as #2 |
| 7 | 11-10 06:02 | 59,024.952451 | the migration payout wallet 0x58f4…84a2, then paid to holders | — | **matched** (burn-matched) | See below |
| 8 | 11-10 10:06 | 1,158,916.923768 | 0x3e35737e…b751 | **1,158,916.923768** | **matched** | Equal to the micro-token |
| 9 | 11-12 07:24 | 2,496,023.125119 | 0x0529ea58…53b7 | 0x0529 held 1,583,365.448362 and **0x74dec05e…f9a1 held 912,657.676757** | **matched** (two addresses) | The sum equals the mint to the micro-token |
| 10 | 11-12 07:49 | 133,634.410358 | 0x58f4 → holders | — | **matched** (burn-matched) | |
| 11 | 11-17 08:52 | 28,972.835863 | 0x58f4 → holders | — | **matched** (burn-matched) | |
| 12 | 11-17 13:20 | 19,153.475431 | 0x5b4d69eb…237b | **19,153.475431** | **matched** | Equal to the micro-token. 0x5b4d also forwarded 3,568,776 (from 0x63d9…) to the buyback Safe. |
| 13 | 11-20 10:25 | 262,950.427747 | 0x58f4 → holders | — | **matched** (burn-matched) | |
| 14 | 11-24 07:48 | 202,557.278214 | 0x58f4 → holders 202,000.03; 0xeca5c4dc…bae9 566.249365 | 0xeca5 held **566.249365** | **matched** | Equal to the micro-token |
| 15 | 11-24 09:19 | 1,000 | 0x4ea63c96…c53b (EOA; Ethereum nonce 5, 0 WMTX) | 0 | re-issue, unmatched | A test before #16–19 |
| 16 | 11-25 07:05 | 1,803,606.726 | 0x4ea6 | 0 | re-issue, unmatched | 0x4ea6 holds all 5,411,820.177 and has sent nothing |
| 17 | 11-26 03:03 | 1,803,606.726 | 0x4ea6 | 0 | re-issue, unmatched | No ≤3-balance sum of 5,411,820.177 or 5,410,820.177 is credible (only coincidental dust triples) |
| 18 | 11-26 03:30 | 4,769,198 | the buyback Safe 0x0b6e…d8e3 (2-of-3, v1.4.1) | **4,769,198.000000, held by the same Safe address on Ethereum** | **matched** | The Safe's own pre-exploit Ethereum balance, re-issued at the same address |
| 19 | 11-27 05:42 | 1,803,606.725 | 0x4ea6 | 0 | re-issue, unmatched | |
| 20 | 11-30 06:14 | 338,403.019255 | 0x58f4 → holders | — | **matched** (burn-matched) | |

**The migration payout wallet 0x58f46f0e4ac2abc5715c58700ebd5e3d67c184a2.**

- It is an EOA: no code on Base, nonce 20.
- It made **70 payouts, totalling 1,082,542.787998**, to 70 distinct addresses.
- In **all 70** cases the payout equals, to the micro-token, both the payee's Ethereum balance at block 26,016,081 and
  what that same address burned on the deprecated contract (10-27..11-30).
- It is funded by six self-mints (1,024,976.674523) plus direct mints to it (57,566.113475; these are not among the 20).
- This is the portal's "burn it, and receive the same amount at the same address".
- One Ethereum burner is not paid yet: 0x5108…9525 burned 114,662.00 on 12-01 at 20:01 UTC.

**Totals for the 18 self-mints from 10-05 on (39,902,887.300847, the R37b (e) leg).**

- **Matched: 27,719,211.897257.**
  - #3+#4: 12,840,332.35
  - #5 in part: 5,410,045.10
  - #8: 1,158,916.92
  - #9: 2,496,023.13
  - #12: 19,153.48
  - #18: 4,769,198.00
  - the six payout-wallet mints, plus 0xeca5: 1,025,542.92
- **Unmatched: 12,183,675.403590.**
  - #5's excess: 5,732,060.49
  - #6: 1,039,794.73
  - #15–17, #19: 5,411,820.18
- **Not a re-issue: 0.**
- The two 09-22/23 mints (41,228,706.694) are unmatched, and are exchange and pool re-issues on the evidence. R37b
  already kept them out of (e) as the declared restatement.

**The zero-value look-alikes (item 1d) are address-poisoning spam.**

- 58 zero-value transfers appear in the scan: out of the minter, and out of 0xb0a3, 0x8aa4 and 0x3e35.
- Each goes to an address that shares only the first 4 and last 4 hex characters with a genuine recipient. Examples:
  0xb0a34a88…4411 for 0xb0a3a2b6…4411; 0xab78feeb…e1bc for 0xab782bc7…e1bc; 0x58f4e1db…84a2 for 0x58f46f0e…84a2.
- I read eight of the transactions. None was sent by the minter or the recipient. All came from third parties:
  - 0x3959e49639d3b1bd9d1746a7971155e94fecf1f6, calling 0xc3236716cbdc725b518ac0a5d830fbadcfd05032 with method
    0x12514bba (a batch zero-value `transferFrom`, which needs no allowance)
  - 0x965903…2249, calling 0x2f7917…61c2 with `transfer`

**`fetch/wm_chain.py` does not read them as flows:**

- `_flows` (the reward ledgers) skips `v <= 0` explicitly ("zero-value transfers (address poisoning)"). It also compares
  exact lowercase addresses, so a look-alike is never a tracked wallet.
- `recovery_base_days` reads only mints from 0x0 whose transaction calls `mint()` on the token. It nets only transfers
  whose `fromAddress` is the minter and whose `toAddress` is 0x58f4…84a2 exactly, as a Transfers-API filter. A
  look-alike is a different address and never matches. A zero-value transfer to the exact address would subtract 0.
- `buyback_days` and `burn_days` sum amounts. A zero-value transfer adds 0, and a look-alike token is filtered out by
  its contract address.
- The R39 laptop script `wm_selfmint_recipients.py` lists the look-alikes with 0.000000 as a display only.

## 2. Totals and what still reads Ethereum (items 1b, 1c)

**(b) Matched re-issues against the legitimate pre-exploit Ethereum supply.**

| | WMTX |
|---|---|
| Legitimate Ethereum supply at block 26,016,081 (2,895 holders) | 1,013,930,149.415209 |
| Re-issued on Base and **matched** to snapshot balances (the 27,719,211.90 above + 57,566.11 of direct mints to the payout wallet) | **27,776,778.01 (2.74%)** |
| Not yet re-issued, on the matched basis | **986,153,371.40** |
| Every Base recovery mint (the 20 + 57,566.11), if all of them are re-issues | 81,189,160.11 |
| Not yet re-issued, if all of them are | 932,740,989.31 |

The largest balances not yet re-issued are Safes:

- 0x76607a4d…64d0: 410,000,000
- 0xc853a6be…a8bb: 60,926,797.68
- six Safes of 40,000,000 each, and 0x0733…56d2 with 38,011,137.63

Their Base re-issue is still to come.

**(c) Every World Mobile series, against the Ethereum contract.**

- **`total_supply_gross`.**
  - The Ethereum component, `contracts.token`, has `deprecated_from` = 2026-09-25 and is not read.
  - The out-of-bounds value 309,857,599.78 is **Arbitrum 93,778.56 + BNB 50,213,923.05 + Base 257,063,644.97 +
    Solana 2,486,253.19** (R39 fresh read). So it is those four chains only. Yes.
  - It holds **no hack mint directly**. But Base inside it carries every recovery mint (86,187,761.11 on the dump:
    the 20, + 4,998,601 to the reward hub, + 57,566.11 to the payout wallet).
  - It also carries whatever arrived from the **20,606,101.81 WMTX that CCIP bridged out of Ethereum after the
    snapshot** (2026-09-20, 03:42–15:47 UTC, 1,917 pool burns, 133 senders).
    - Only 64,117.49 of that matches the senders' own snapshot balances.
    - It sits on Base / BNB / Arbitrum / Solana (lane split below).
    - Under Jake's rule this is **hack-derived supply on the live chains** — not minted by the hacker, but moved off
      Ethereum after the snapshot, while the snapshot still re-issues the pre-exploit balances.
    - It is not in any cell today, because `total_supply_gross` is rejected (below 1.42bn) and never stored.
  - **Decision for Jake:** whether a total that sums the chains subtracts it. Not wired.
- **Option C's leg, "Ethereum holders' supply awaiting re-issue"** (`build_workbook._wm_total_supply_views`;
  config `_wm["total_supply_option_c"]`).
  - It is computed as `eth_pre_exploit − reissue_confirmed` = 1,013,930,149.415209 − 0.0.
  - The first figure is Ethereum's `totalSupply` at block 26,016,081. I re-read it: the same to the micro-token. So the
    leg **excludes every hack mint**.
  - But `reissue_confirmed` is still 0. So option C counts every Base re-issue twice: once in Base, inside
    `total_supply_gross`, and once in the Ethereum leg. That is at least 27,776,778.01 matched, and up to
    81,189,160.11.
  - The config note "C may count up to 46,227,317.694 twice" is out of date.
  - Under "migration", `reissue_confirmed` would be the matched sum. Option C would then fall by that much.
  - Option C forms only on days when `total_supply_gross` is stored: none on the dump. On the live store, see Jake's
    command below.
- **The other series:**
  - `wm_recovery_burn_tokens` reads the Ethereum contract's burns. It is used for the matching only, never as supply.
  - `emissions_tokens` holds five old rows (2026-09-23..29, `derived:d_total_supply_gross:PARTIAL:delta`, sum
    4,797.85). They start after the exploit day and hold no hack mint.
  - `locked_tokens`, `wm_staking_base_tokens`, `wm_buyback_held_tokens` and the Koios series are Base, BNB or Cardano
    only.
  - `total_supply` on the dump is CoinGecko's 2,000,000,000 cap.
- **CoinGecko's circulating (851,874,782).**
  - On the dump it is **unchanged from 2026-04-22 to 2026-12-01**, through the exploit (09-20), the deprecation
    (09-24/25) and every Base re-issue.
  - So it did not add the 500.48M hack mints: it would have jumped by about half.
  - It did not drop the deprecated Ethereum balances, and it did not add the re-issues.
  - It is a static figure, set before the exploit. By construction it counts the legitimate Ethereum holders' tokens as
    they stood before the exploit: deprecated now, and awaiting re-issue.
  - That is exactly the "migration" view: a re-issue replaces a deprecated balance one for one, so circulating does not
    move.
  - Under R37b's new-supply view, the circulating in use would have to rise by the 38.9M, and it does not.
  - This is reasoned from the stored series and from CoinGecko's practice of carrying a project-supplied circulating
    figure. CoinGecko itself was not fetched: robots disallows /api/v3.

## 3. How every token category is treated

| Category | Amount | Treatment now | Proposed (Jake to decide, not wired) |
|---|---|---|---|
| Hack mints on Ethereum (503 tx) | 500,479,231.22 | Excluded everywhere. Ethereum is not read (deprecated), and option C's leg is the pre-exploit snapshot. | Unchanged. Jake's rule holds. |
| WMTX bridged out of Ethereum by CCIP after the snapshot (2026-09-20) | 20,606,101.81 | Inside the Base / BNB / Arbitrum / Solana `totalSupply` (`total_supply_gross`, rejected and not stored, so in no cell) | Jake's decision: subtract it from any chain-sum total as hack-derived, or keep it with a note. Not wired. |
| Legitimate Ethereum balances at the snapshot (deprecated, awaiting re-issue) | 1,013,930,149.42 (986.15M not yet re-issued, matched basis) | In CoinGecko's circulating (static, pre-exploit). In option C's Ethereum leg. | Unchanged. Option C's `reissue_confirmed` = the matched re-issues (27,776,778.01) so they are not counted twice. |
| Base re-issues matched to snapshot balances (#4, #5 in part, #7–14, #18, #20, and the payout wallet's direct mints) | 27,776,778.01 | R37b: new supply (e), except the 1,024,976.67 sent to the payout wallet | **A migration, not new supply.** Out of (e). The circulating is unchanged. |
| Base re-issues not matched address by address (#5's excess, #6, #15–17, #19) | 12,183,675.40 | New supply (e) | A migration if Jake accepts the issuer's statement ("eligible holders … receive WMTx on Base", the blog) for exchange, pool and Safe re-issues. Otherwise new supply until matched. |
| The 2026-09-22/23 mints → 0xb0a3…4411 (23,276,831.334) and 0x8aa4…df4d (17,951,875.36) | 41,228,706.694 | The declared restatement (G6, `recovery_restatement_until`), not new supply | Unchanged: an exchange and pool re-issue. Both wallets go on the PROPOSED issuer list (below). |
| Self-mint to the buyback Safe (#18) | 4,769,198 | In held buybacks (off the float). R38 decision 2: never revenue-funded. R37b: new supply (e). | **Matched: the Safe's own Ethereum balance at the snapshot, re-issued at the same address.** A migration, not new supply. Still never revenue-funded (no stablecoin leg) and still off the float while held. |
| The 10 WMTX test mint (#3) → Safe 0xed78…fcd5 | 10 | New supply (e) | A test. Its 10 closes #4's exact match, so it counts as part of that re-issue. |
| The 4,998,601 mint to the reward hub (2026-10-07, not a self-mint) | 4,998,601 | Not in (e). It reaches holders as (a) when paid. | Unchanged. It is not among the 20. Whether it re-issues an Ethereum reward reserve is untested. |

**PROPOSED issuer list: two additions** (docs only, not wired; the list is in docs/r37_world_mobile.md § R38b):

| Wallet | Chain | Evidence |
|---|---|---|
| 0xb0a3a2b60e969afd26561429aa4c1444c57e4411 | Base | It received the 2026-09-22 recovery mint of 23,276,831.334 from the minter (EOA, Base nonce 424) and forwarded 21,500,000 to the exchange hot wallet 0xab782bc7…e1bc. It holds 1,776,832.334 (read 2026-12-01). Its Ethereum balance at the snapshot was 562,280.01. |
| 0x8aa423252c36b50290f7c36ea5260f4fb07fdf4d | Base | It received the 2026-09-23 recovery mint of 17,951,875.36 (EOA, nonce 0 on Ethereum) and passed all of it on: 9,141,351.69 to the 2-of-3 Safe 0xa9f9…7dfd, 7,860,523.67 to the WMTX/WETH pool 0x18c7…86e2, 750,000 to 0xc92c…ca76 and 200,000 to 0x0518…ff18. It holds 0. |

## 4. Before and after (item 1e) — on the repo dump, NOT wired

**How it was run.** Three WM-only builds of fixtures/real_world_mobile.json (as-of 2026-12-01; script
`scratchpad/r40wm/build_wm.py`), each identical except for `wm_recovery_new_supply_tokens`:

- **now**: the stored rows (38,877,910.63)
- **matched only**: only the unmatched self-mints stay new supply (12,183,675.40)
- **all migration**: 0

| Cell (CP Comparability / Summary) | Now | Matched re-issues out | All self-mints out |
|---|---|---|---|
| New supply (e), tokens a year (Summary "Total dilution, tokens a year" = a + e) | 185,257,685 | 69,264,878 | 16,323,907 |
| Dilution (e) ÷ circulating | **20.68%** | **7.06%** | **0.85%** |
| Dilution (e) ÷ free float | 24.18% | 8.26% | 0.99% |
| TOTAL DILUTION ÷ circulating | **21.75%** | **8.13%** | **1.92%** |
| TOTAL DILUTION ÷ free float (Summary "Total dilution, % of float") | 25.43% | 9.51% | 2.24% |
| Outflow (e), $ a year | **$3,120,968** | **$1,022,379** | **$159,255** |
| Dilution, % of market cap | 17.54% | 6.52% | 1.99% |
| Net holder yield | −17.35% | −6.33% | −1.80% |
| Net float pressure | −25.10% | −9.18% | −1.92% |
| Revenue to holders ÷ new supply (A3 key) | 0.0109 | 0.0293 | 0.0961 |
| Total supply | 2,000,000,000 (CoinGecko cap) | same | same |
| Free float | 728,624,081 | same | same |
| Holder value yield | 0.191% | same | same |

The (e) left in the "all migration" column is the WM Community Fund vesting.

**What the live store would change.**

- The live store has the same series from Jake's Alchemy history run, and newer days. Its
  `wm_recovery_new_supply_tokens` sum is what moves.
  - The R37b dump: 38,877,910.63.
  - The laptop's 2026-12-02 read adds no self-mint after 11-30.
- If the live sum equals the dump's, the three columns are the live answer within the window's day count. Otherwise
  scale the (e) leg by the stored sum.
- On the live store, total supply also moves only if option C forms (`total_supply_gross` stored). Under "migration",
  option C's Ethereum leg falls by `reissue_confirmed`.
- I do not guess the live contents. Jake's command:

      python wm_r40_store_check.py

  It is read-only (sqlite `mode=ro`). It prints, for World Mobile:
  - each series' row count, sum, first and last day, and last source;
  - the non-zero days of `wm_recovery_new_supply_tokens`;
  - `total_supply`'s sources (whether option C ever formed).

  **Paste back** the whole output.

## 5. Item 6 — the buyback's funding: company-stated revenue, funder untraced (WIRED, Jake approved)

**Config ("ROUND 40 — WORLD MOBILE").**

- `WM_BUYBACK_FUNDING`:
  - basis "company-stated"
  - the statement: MiCA whitepaper G.13/G.15, read 2026-09-17
  - the traced BNB leg: 13,001.00 USDT from two EOAs, one exchange-like, NOT traced to revenue
  - the Base leg: not read
  - what it does not claim
  - what clears it
  - decided `R40 (Jake 2026-12-02)`, dated 2026-12-02
- `HOLDER_VALUE["World Mobile"]["extra_why"]` says the basis.
- `HOLDER_VALUE["World Mobile"]["funding"] = [("2026-11-11", None, "revenue", …)]`, dated from the first buyback day on
  file.
- `METRICS["wm_buyback_revenue_usd"]` and `["wm_buyback_bsc_usd"]` labels carry "funding COMPANY-STATED …, funder
  UNTRACED".

**The F3 "bug to watch".** The World Mobile buying path in `free_float.buying_views` returns before the generic
non-revenue test. It needed no fix: the period is `revenue`, so the two paths agree. It would matter only if Jake later
chose "treasury". `holder_value_other_usd` is not opened for World Mobile, because no period is non-revenue.

**On the dump** (WM-only build, before vs after this commit):

- Every number is identical. The holder value yield stays **0.191%**: $8,386.04 credited (Base $4,191.20 + BNB
  $4,194.84, 11-11..11-30), annualised over the build's window, against the average market cap.
- F3's 0.77% was illustrative: it annualised over 30 days at the spot market cap.
- One cell's text changes: **CP Comparability "Holder value funding by period"** now reads "2026-11-11..now: revenue —
  REVENUE-FUNDED AS COMPANY-STATED (…MiCA G.13/G.15…); the FUNDER IS UNTRACED — BNB: 13,001.00 USDT from two EOAs, one
  exchange-like …; Base: the USDC funding is not read".

**Under item 1's treatment:** still 0.191%. The holder value yield's base is the market cap, and the free float does
not move either (CoinGecko's circulating is the circulating in use; the Safe's 4,769,198 stays off the float as held
buybacks).

**The net holder yield**, which subtracts dilution, moves as in § 4: −17.35% now, −6.33% with matched re-issues out,
−1.80% with all self-mints out.

## 6. Item 1d — the label fix

`0x58f46f0e4ac2abc5715c58700ebd5e3d67c184a2` is an **EOA**, not a contract: `eth_getCode` = 0x on Base, nonce 20, read
2026-12-02. It is the migration payout wallet (§ 1). Fixed in the R40 block as text only:

- `WM_CHAIN["claim_contract_label"]`
- `METRICS["wm_recovery_new_supply_tokens"]["label"]`
- `PROJECT_BY_NAME["World Mobile"]["r37"]["recovery_mints"]`
- `OUTFLOW_CATEGORIES["World Mobile"]["basis"]`, where "claim-contract transfers" becomes "transfers to the migration
  payout wallet 0x58f4…84a2 (an EOA)"

The key `WM_CHAIN["claim_contract"]` keeps its name, because `fetch/wm_chain.py` reads it. Earlier docs (R37b) call it
"the claim contract"; read that as "the migration payout wallet".

## Not done / open

- **The CCIP lane split of the 20.6M** is read for the 150 largest transactions only. They cover 15,342,615.62
  (74.5%), by each receipt's OnRamp event (`destChainSelector`):

  | Destination | Transactions | WMTX |
  |---|---|---|
  | Arbitrum | 25 | 5,999,372.79 |
  | BNB Chain | 54 | 5,353,443.95 |
  | Solana | 42 | 2,370,364.92 |
  | Base | 26 | 1,569,595.26 |
  | BNB Chain + Base | 2 | 49,838.71 |

  The other 25.5% is not read. Arbitrum's `totalSupply` is only 93,778.56 now, so most of what reached Arbitrum has
  moved on (bridged again or burned). Where it went is not traced.
- **The 12,183,675.40 unmatched self-mints, and the 09-22/23 mints, are not matched address by address.** Exchanges and
  pools need the exchanges' Ethereum wallet sets, and no label source is used. World Mobile's re-issue ledger (the
  official feed) settles it.
- **Option C's `reissue_confirmed`** stays 0. No total-supply number changes until Jake decides.
- **Clear-by dates:** none set. No cell changes class.

## Scratch reads (reproducible, keyless)

All under /tmp/claude-0/-home-user-Crypto-Tracker/e84ff2c6-8546-5133-82ff-742643596bbf/scratchpad/r40wm/:

| File | What it does |
|---|---|
| `s/scan.py` | Every Ethereum Transfer up to the snapshot, the holder set, and the mints / burns after it |
| `s/t5.py`, `s/t6.py`, `s/t7.py` | The matching |
| `s/base_fwd.py`, `s/t10.py`, `s/t11.py` | The Base forwards, the payouts and the poisoning |
| `s/t8.py`, `s/t16.py` | The CCIP outflow |
| `s/t14.py` | The contract's shape |
| `build_wm.py`, `cells.py` | The WM-only builds |

---

# R41 — Jake's three decisions, wired (2026-12-02)

Lane WORLD MOBILE, decisions 1, 2 and 3 (all APPROVED by Jake). Read and written 2026-12-02. Jake's two R41 uploads did
not reach this session: anything about his live store below is "per Jake's R41 prompt (output not uploaded)" or is
left to the laptop command in § R41.5.

- **Config:** one block, "ROUND 41 — WORLD MOBILE", at the very end of config.py. No earlier config line edited; values
  are overridden inside the block.
- **Shared code (keyed, World Mobile only):** `build_workbook._cap_excess_views` (new; runs only for entries in
  `config.CAP_EXCESS_VIEWS`), `build_workbook._wm_total_supply_views` (two new spec keys, `reissue_cum_metric` and
  `hack_origin`, only World Mobile's option C spec has them), `build_workbook.confidence_for` (reads
  `config.CELL_QUALIFIERS[(project, metric)]`, World Mobile's two circulating series only). No frozen project's cell can
  move: none of the three hooks has an entry for any other project.
- **Test pin updated** (it tripped on this change, as expected): `tests/test_round_g7.py::test_0a_wm_total_is_option_c…`
  now expects option B net of the hack-origin and option C's re-issue as the running sum. tests/test_round_g7.py passes
  (35), and the World Mobile tests of g6/g8/g10–g13/g17/pr1d_fdv/review_3500042/fix_round_3 pass (6 selected).
- **New read-only laptop script:** `wm_r41_store_check.py`.

## R41.1 Decision 1 — all 20 recovery-minter mints are a MIGRATION, with a guard

**What is wired.**

- `OUTFLOW_CATEGORIES["World Mobile"]["e"]` = `wm_vesting_release_tokens` + **`wm_recovery_reissue_excess_tokens`**
  (was `+ wm_recovery_new_supply_tokens`). The self-mint series stays stored as a record; nothing reads it into (e).
- **The guard** (`CAP_EXCESS_VIEWS[("World Mobile", "recovery_reissue")]`, view `_cap_excess_views`):
  - `wm_recovery_reissued_cum_tokens` = the running sum, from 2026-09-20, of every direct Base `mint()`
    (`wm_recovery_mint_tokens`: the 20 recovery-minter mints + the 57,566.11 minted straight to the migration payout
    wallet 0x58f4…84a2), **less the 4,998,601 reward-hub mint of 2026-10-07** (it funds staking rewards and is outflow
    (a) when paid — counting it here too would count it twice).
  - `wm_recovery_reissue_excess_tokens` = the day's rise of max(0, that running sum − **1,013,930,149.415209**, the
    legitimate Ethereum supply at block 26,016,081). It is 0 while the re-issues stay within the snapshot, and the
    excess counts as new supply (e) **on the day it happens** (a dated, labelled leg).
  - **Unknown is never 0:** a day of `wm_recovery_mint_tokens` missing on or after 2026-09-20 is a hole — the guard has
    no value from that day, and outflow (e) with it. A synthetic check (scratch `r41wm/optc_test.py`) gives: a hole on
    09-25 → no value from 09-25; a 1,000,000,000 mint on 09-30 → an excess of exactly 27,298,557.278791 on 09-30
    (= 41,228,706.694 + 1e9 − 1,013,930,149.415209).
- On the dump: the running sum to 2026-11-30 is **81,189,160.108322** (= R40's "every Base recovery mint"), headroom
  **932,740,989.306887**, excess **0**.

**OPEN QUESTION TO WORLD MOBILE (kept, not settled by the decision):** which exchanges and pools do the unmatched
re-issues restore? 53,412,382.10 WMTX in all:

| # | Date | WMTX | Went to |
|---|---|---|---|
| 1 | 09-22 | 23,276,831.334 | 0xb0a3…4411 → 21,500,000 to the exchange hot wallet 0xab78…e1bc |
| 2 | 09-23 | 17,951,875.36 | 0x8aa4…df4d → Safe 0xa9f9…7dfd, WMTX/WETH pool 0x18c7…86e2, two EOAs |
| 5 (part) | 10-30 | 5,732,060.49 | 0x0d07…92fe (exchange hot wallet; its own 5,410,045.10 is matched) |
| 6 | 11-09 | 1,039,794.733005 | 0x4ff1…09a1 → the WMTX/WETH pool 0x18c7 |
| 15–17, 19 | 11-24..11-27 | 5,411,820.177 | 0x4ea6…c53b (holds it all) |

**Before / after on the repo dump** (WM-only builds of fixtures/real_world_mobile.json, as-of 2026-12-01; scratch
`r41wm/build_wm.py`; BEFORE = the R40 treatment, AFTER = this commit; AFTER equals R40's "all self-mints out" column to
the last digit):

| Cell | Before | After |
|---|---|---|
| CP Dilution (e) ÷ circulating | 20.68% | **0.85%** |
| CP Dilution (e) ÷ free float | 24.18% | 0.99% |
| CP TOTAL DILUTION ÷ circulating | 21.75% | **1.92%** |
| CP TOTAL DILUTION ÷ free float (Summary / Comparison "Total dilution, % of float") | 25.43% | 2.24% |
| CP Outflow (e), $ a year | $3,120,968.11 | **$159,255.31** |
| Dilution, % of market cap (CP, Summary, Comparison) | 17.54% | 1.99% |
| **Net holder yield** (CP, Summary, Comparison) | −17.35% | **−1.80%** |
| Net float pressure | −25.10% | −1.92% |
| Summary "Total dilution, tokens a year" | 185,257,685 | 16,323,907 |
| A3 Revenue to holders ÷ new supply (key) | 0.0109 | 0.0961 |
| Total supply, FDV, circulating, free float, holder value yield (0.191%) | — | unchanged |

What remains in (e) is the WM Community Fund vesting. done_check on both builds: **World Mobile READY** (0 blockers;
3 stale-source warnings, unchanged: the manual supply_units / utilisation_pct / active_addresses).

## R41.2 Decision 2 — the CCIP outflow: hack-origin, not supply

**Checked on chain first (keyless, 2026-12-02): nothing burned, froze or blocked it on the destination chains.**

| Check | Result |
|---|---|
| The outflow (Ethereum, blocks 26,016,102..26,019,720, 09-20 03:42..15:47 UTC) | 1,917 pool burns in 1,913 transactions, 133 senders, **20,606,101.805305** |
| Backed by the senders' own snapshot balances (each sender's balance at block 26,016,081, allocated to its earliest sends) | **64,117.491285** |
| **Hack-origin (unbacked)** | **20,541,984.314020**. Jake's 20,541,984.81 used the rounded 64,117; exact is 0.495980 lower |
| WMTX contract on Arbitrum, BNB, Base (`r41wm/shape.py`) | The Ethereum code on all three (13,854 bytes, not a proxy). Selectors: mint, burn, burnFrom, grantRole, cap — **no pause, blacklist or freeze**; `paused()` reverts. burnFrom needs the holder's allowance |
| Solana mint WMTXyY…puRH (`r41wm/sol.py`) | It has a freeze authority (GoFoFfED…zYpbf), but **0 of 552 token accounts are frozen**; supply 2,486,253.191273 |
| Arbitrum, every WMTX Transfer to 0x0 / 0x…dEaD from 2026-09-20 to now (`r41wm/burns.py arbitrum`) | 50 burns, 5,728,629.60, **all by 0xf32c…8f05 = CCIP BurnMintTokenPool 1.5.1**: bridged onward, not destroyed. No other burn |
| Base, BNB: the same scan | **Not completed keyless** (publicnode BNB refuses old log ranges; Base answered 429s). Base was rebuilt exactly to 2026-10-19 in G7 0a from CCIP mints/burns + the direct mints only, so no other burn to then |
| CCIP back into Ethereum after the outflow | One OffRamp mint, 50,000 at block 26,016,371 (legitimate, R40). None since (to block 26,541,669) |
| CCIP pool rate limits | Not read: a rate limit caps the flow, it removes nothing that already crossed |
| World Mobile's incident post (re-read 2026-12-02) | Says nothing of the bridged tokens: "WMTx on Base, BNB Chain and Cardano was not affected"; MEXC / Bitpanda transactions under review, "funds … may remain on hold" (an exchange hold, not an on-chain freeze) |

**Per chain (first hop, all 1,913 receipts read; `r41wm/lanes.py`):**

| First hop | Transactions | Sent | Backed | Hack-origin |
|---|---|---|---|---|
| BNB Chain | 807 | 7,212,542.96 | 6,049.06 | 7,206,493.90 |
| Arbitrum | 71 | 6,319,126.43 | 58,051.46 | 6,261,074.98 |
| Base | 711 | 3,601,396.68 | 16.98 | 3,601,379.70 |
| Solana | 322 | 3,423,197.03 | 0 | 3,423,197.03 |
| BNB Chain + Base | 2 | 49,838.71 | 0 | 49,838.71 |
| **Total** | 1,913 | 20,606,101.81 | 64,117.49 | **20,541,984.31** |

Where they went after the first hop is not traced (Arbitrum holds 93,778.56 now: 5.73M left it through its CCIP pool).

**Every place a chain sum is formed, and what was done:**

1. `total_supply_gross` (the fetch layer's sum of Arbitrum + BNB + Base, + Solana from 2026-09-29; Ethereum out from
   2026-09-20). It is a **raw chain read**, stored only inside its bound [1.42bn, 2bn] — so today never (≈0.31bn). It
   stays the raw read (changing a stored measurement would be a change of measuring point); its World Mobile label now
   says it INCLUDES the 20,541,984.31 and where it is taken out.
2. **Option B** (`total_supply_with_cardano_tokens` = gross + Cardano): **the hack-origin is subtracted here, once.**
   Per day: 17,118,787.287466 from 2026-09-20 (Solana's first-hop 3,423,197.03 is not in the sum before Solana joins
   it), 20,541,984.314020 from 2026-09-29. The source names it: "hack-origin bridged out via CCIP".
3. **Option C** (`total_supply` = B + the Ethereum leg): inherits B's subtraction. Its Ethereum leg is now
   max(0, 1,013,930,149.415209 − the running Base re-issues to that day) (decision 1; was − a constant 0).
4. `emissions_tokens`' old d(total_supply_gross) rows (09-23..29): stored deltas, not re-derived; a constant leaves a
   delta unchanged. No other view sums the chains.

**Never subtracted twice — the arithmetic.** The Ethereum leg is the snapshot at block 26,016,081, *before* the first
hack mint; the 20,541,984.31 is hack-minted WMTX that left Ethereum *after* it, so it is not in that leg. It is in the
chains only, and leaves them once (in B). A day ≥ 2026-09-29, illustrated with R39's fresh chain read (gross
309,857,599.78; Cardano 650,808,703; the dump's re-issues 81,189,160.11):

    C = 309,857,599.78 + 650,808,703 − 20,541,984.31 + (1,013,930,149.42 − 81,189,160.11)
      = 940,124,318.47 (B) + 932,740,989.31 (Ethereum awaiting re-issue) = 1,872,865,307.77

Each re-issued WMTX is counted once (on Base, not also in the Ethereum leg). Synthetic check: `r41wm/optc_test.py`.
**On the dump nothing moves**: `total_supply_gross` has no row, so B and C never form (total supply = CoinGecko's cap).

**OPEN QUESTION TO WORLD MOBILE:** the 64,117.49 that IS backed was bridged by legitimate holders after the snapshot —
it is on the chains AND in the snapshot leg until re-issued. Do those senders get a Base re-issue too? Not subtracted.

## R41.3 Decision 3 — circulating labelled STALE (text only)

`config.CELL_QUALIFIERS[("World Mobile", "circulating_supply_used" / "circulating_supply")]` puts on every
circulating cell (audit Master / A2 / A3 / CP, reader A2 / A3, as "AMBER — a real number, qualified"):

> STALE ISSUER FIGURE (R41 (Jake 2026-12-02), decision 3): the circulating in use is CoinGecko's World Mobile figure,
> 851,874,782 WMTX, read every day and UNCHANGED since 2026-04-22 — through the exploit (2026-09-20), Ethereum's
> deprecation and every Base re-issue; kept as the issuer's figure. OPEN QUESTION TO WORLD MOBILE: an official
> circulating figure (the feed Jake is requesting; review 2027-01-31)

**How done_check was handled.** `done_check._STALE` = `STALE\b[^\n]*?\blast (?:point|read)\s+(\d{4}-\d{2}-\d{2})`: a
"STALE … last point/last read <date>" note on one line blocks when the date is more than 3 days before the as-of. That
would be **false** here: CoinGecko is read every day (its newest reading is the as-of), it is the *figure* that has not
moved. So the label says "UNCHANGED since 2026-04-22" and never uses "last point" / "last read". It does not trip the
blocker, and that is the correct outcome. (Dump: the stored figure is 851,874,782 every day 2026-04-22..12-01; on Jake's
store "unchanged since 2026-04-22" is per Jake's R41 prompt — the laptop script prints the run.)

## R41.4 Clear-by dates

None new. The two SERIES_PENDING texts of the new series reuse `WM_LAPTOP_BY` 2026-12-08 (R38b: the laptop's Alchemy
history run; they show only if `wm_recovery_mint_tokens` has no row at all). The circulating label names the review
date `WM_FEED_BY` 2027-01-31 (R38b: Jake's request for World Mobile's official feed) — on a number, not a code.

## R41.5 Jake's laptop command (read-only)

    python wm_r41_store_check.py

(`--db path\to\metrics.db` if not in the folder; `--asof YYYY-MM-DD` to pin the as-of, default the newest
circulating day.) It opens metrics.db read-only, prints [1] the guard's inputs (wm_recovery_mint_tokens from 09-20:
rows, **missing days**, running sum, headroom, excess), [2] whether total_supply_gross / option C ever formed, [3] the
circulating figure's flat run; then copies the store to a temp folder (sqlite backup) and builds World Mobile alone
from the **copy** twice — BEFORE (R40 treatment) and AFTER (R41) — and prints every Dilution (e) / TOTAL DILUTION /
Outflow (e) / net holder yield / dilution % of market cap / total supply / FDV / circulating cell, before and after
("*" = moved). Takes a few minutes; utf-8 stdout. **Paste back the whole output.** Tested here on the dump's store: the
same numbers as the table in R41.1.

## R41.6 Freeze blockers for World Mobile

- **No failing test from this change** (the one pin it tripped is updated to the approved behaviour, above).
- **Live store, guard holes (the one real risk).** If Jake's `wm_recovery_mint_tokens` misses a day on or after
  2026-09-20, the guard (correctly) has no value from it, and outflow (e) — so Dilution (e), TOTAL DILUTION, net holder
  yield, dilution % of market cap — has no value for those days. Section [1] of the laptop output says "days missing:
  0" or names them. If any: re-run `python -m fetch.wm_chain --history 2026-09-08 …` for those days before the freeze.
- **No known non-deterministic cell; no undated n/a added.** The new circulating qualifier is text (AMBER) on a number.
- **Not done (no cell depends on it):** the Base and BNB non-pool burn scans from 2026-09-20 (keyless RPCs refused);
  the onward routes of the hack-origin tokens after their first hop.

## R41 scratch (keyless, reproducible)

/tmp/claude-0/-home-user-Crypto-Tracker/e84ff2c6-8546-5133-82ff-742643596bbf/scratchpad/r41wm/: `backed.py` (the
backed / unbacked split), `lanes.py` (+ `receipts.json`, every first hop), `shape.py` (the destination contracts),
`sol.py` (Solana accounts, frozen state), `burns.py` (+ `burns_arbitrum.json`), `arb_dest.py` (the Arbitrum burner is
the CCIP pool), `optc_test.py` (option B / C and the guard, synthetic), `build_wm.py` (+ `b_before/`, `b_after/`, each
with `done.txt`), `laptop_test.txt` (the laptop script run on the dump's store).
