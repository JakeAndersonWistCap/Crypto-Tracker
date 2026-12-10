# R45f lane PLUME: Plume's vault fees and the payout-wallet trace (Jake 2026-12-10, item 2)

Branch from `claude/post-freeze` at 8c44a83. Not pushed. Every frozen move below waits on Jake's yes.

Two commits. **Part A** adds the reader, the daily tier, the backfill pass, the payout-wallet trace, the laptop block and the All projects ratio's reason. It moves no frozen cell. **Part B** puts the vault fees on Plume's fees line, appends them to the frozen dump, makes the S13 revenue line wait on the trace, and declares 24 moves. Part B waits on Jake's yes (Jake 2026-12-10: "change nothing frozen without my yes").

## Findings first

- **Two different vault figures.** DefiLlama's `plume-vaults` ($1.06M over 30 days, about $3M over 90 days; Jake's $1.02M) is the yield that reached depositors' share price after the vaults' fees. It is already in Plume's fees line and rightly out of revenue. The ~$277k over 90 days is the fees the vaults charge on top of that: management, performance and redemption fees, paid to each vault's payout wallet. They do not overlap. Only the second can be Plume's revenue.
- **The $277k is right.** Plume's vault API gives $277,448.82 for the 90 days to 2026-12-09. It matches the Nest accountants on chain to the cent.
- **The payout wallets.** Every wallet that has ever been paid is Plume's or Nest's. Four wallets have never been used and are not yet traced (nBASIS, nCREDIT, nONRE, nREAH1: $235 of the $277k). So revenue reads "waiting on data" in Part B.
- **"nest CL" is not Plume.** It is Nest Exchange, a DEX on Hyperliquid's HyperEVM (section 8). Its revenue goes to veNEST lockers of the NEST token there. It is not Plume's or Nest Credit's business and does not belong in Plume's rows.

Jake: "count the ~$277k over 90 days as fees, by my rule that Plume's fees are the chain plus the vaults. For revenue, trace the payout wallets on chain ... If they're Plume's or Nest's, it's revenue. If they're outside managers or curators, it's a cost of delivery. Until traced, revenue reads 'waiting on data' with the reason."

## What this was measured on

- The dumps: the committed fixtures, with Plume's dump as of 2026-12-07. The build's as-of is 2026-10-13, so Plume's 90-day window on the dumps is 2026-07-16 to 2026-10-13.
- Live reads on 2026-12-10, keyless, with the User-Agent `token-metrics-check/1.0`: Plume's vault API (`api.nest.credit`, robots.txt 404), `rpc.plume.org`, `explorer.plume.org/api/v2` and `eth.blockscout.com/api/v2` (both robots.txt allow `/`), Plume's vault docs (`app.plume.org/docs/llms.mdx/...`, robots allow `/`) and Merkl's API (`api.merkl.xyz`, robots 404). No billed BigQuery, no Dune.
- Jake's store was not read. Section 6 says what moves on the dumps and what will move on his store.

## 1. The fees source: Plume's vault API, checked against the chain

**Chosen: `api.nest.credit/v1/vaults/fees`.** One GET returns every vault's fees per UTC day, by type: management, performance, redemption, instant redemption and deposit. It also returns the claims (`feesClaimed`). It can be read every day and it backfills the whole span in one call.

**Why not the accountants alone.** Each vault's Nest accountant holds only management and performance fees: the fees owed now (`getAccountantState()`) and each claim (`FeesClaimed(address,uint256)`). Redemption fees are charged by the NestVault contracts and are in neither. Redemption fees were $65,721 of the $277,449 in the 90 days to 2026-12-09. A daily on-chain series would also need an archive read per vault per day on every chain. The API gives all of it.

**The API agrees with the chain.** Read on `rpc.plume.org` on 2026-12-10:

| Check | Result |
|---|---|
| API management + performance total, against FeesClaimed sum + fees owed now | Equal to the cent: nOPAL 238,491.62, nALPHA 26,267.21, nPRIME 6,110.79 |
| API `feesClaimed` rows against `FeesClaimed` events | Every claim equal, date and amount (nOPAL 5, nALPHA 5, nTBILL 1, nREAH2 1, nPRIME 1) |
| Day by day: fees owed at the next day's first block, less fees owed at the day's first block, plus the day's claims | Equal to the API's management + performance rows on 18 days of nOPAL, nALPHA and nPRIME, including 9 days with no API row that accrued 0 on chain |
| When accrual starts | The management fee rate is 0 and fees owed 0 at the first block of 2026-06-01 and 2026-06-03 (nOPAL, nALPHA, nTBILL). nALPHA accrues 66.879 on 2026-06-03 |

So a day with no API row is a measured 0, and the series starts 2026-06-03. It is not written before that day.

**Two rows are judged on their own.**

- nTBILL's management fee of 28,345,500 on 2026-06-12 is real on chain: nTBILL's fees owed went from 11.25 at block 74,248,261 to 28,345,511.67 at block 74,466,949. The chain later cleared it without a claim: nTBILL's claims plus fees owed now come to 1,649.18. It is no fee anyone paid. A row bound of $1,000,000 per vault-day refuses it, so 2026-06-12 is not a stored day. This is the 365-day figure lane F found unusable. Every other vault-day in the API is under $25,000.
- nREAH2's last 2,908.55 accrued on chain (fees owed 2,908.55 at block 106,500,000) and was cleared without a claim at block 110,119,635. It is a fee charged, then waived. It is counted, because the measure is fees charged.

**The figure.** 90 days to 2026-12-09: **$277,448.82**, the same as lane F. Management 173,895.41, performance 37,832.55, redemption 56,288.21, instant redemption 9,432.44, deposit 0.21. nOPAL 194,000.39 (70%), FACTOR 41,436.96, nALPHA 17,191.38, nREAH2 13,011.95, nPRIME 6,083.54, nFXCF 4,355.12, nTBILL 1,127.48, the rest 260.

**The wiring.**

- `fetch/nest_history.py`: `fee_days`, `vault_fee_rows`, `fees_backfill` and the tier class `NestVaultFees`. The robots check is the deposits reader's. The User-Agent and the URL come from `config.PLUME_VAULT_FEES`.
- `fetch/__init__.py`: the daily tier `nest_fees`, budget 60 s.
- `archive_backfill.py --run --project Plume --vault-fees-only`: the backfill pass, with the store lock and `--wait`.
- `config.FULL_HISTORY_SERIES` keeps the whole history the GET returns, so a restated day is written over. Nothing is carried forward.
- `config.FEES_TOTAL["Plume"] = ("fees_usd", "vault_fees_usd", "vault_charged_fees_usd")`. The fees line is gas, plus the vault yield to depositors, plus the fees the vaults charge. A day is held only where all three legs hold a row. The S13 composition and Flows show the new leg as `s13c_pl_fees_charged_usd`.
- The yield leg (DefiLlama `plume-vaults`) is the yield after the vaults' fees, so the two vault legs do not overlap.

**The dumps.** Plume's frozen dump held no row of the new series. Its 186 days from 2026-06-03 to 2026-12-06 are appended in `fixtures/r45f_plume_vault_fees.json`, in lane BO's append format, through `FIXTURE_APPENDS["Plume"]`. They were read from the API on 2026-12-10 by `vault_fee_rows(end=2026-12-07)`. That is the same code the daily tier and the backfill run. R44 OT4's append was read from a live source the same way. The days end at 2026-12-06, the last complete day at the dump's as-of. Without them the fees line, which needs every leg, would be empty on the dumps.

## 2. Revenue: the line waits on four wallets

Revenue is the chain's gas plus the vault fees whose payout wallet is Plume's or Nest's. Every payout wallet was traced (section 3). All the wallets that have ever been paid are Plume's or Nest's. Four wallets have never been used, so nothing ties them to anyone: nBASIS, nCREDIT, nONRE and nREAH1. nUSDGO+'s accountant is not on Plume and its payout was not found. Their fees were $235.29 of the $277,448.82 in the 90 days to 2026-12-09 (nBASIS 167.26, nONRE 66.68, nCREDIT 1.35, nREAH1 0).

So the S13 revenue line reads "waiting on data" with that reason. A partial sum would understate revenue, and unknown is never 0. The holder share needs revenue, so it also reads "waiting on data". Holder revenue stays the declared measured 0. Nothing reaches PLUME holders.

Master's "Revenue Q0" and the reader's "Protocol revenue" are not S13 cells. They read `revenue_usd`, the gas, and do not move.

**When the four are traced**, the revenue line is one config change. If they are Plume's or Nest's: `REVENUE_TOTAL["Plume"] = ("revenue_usd", "vault_charged_fees_usd")` and the revenue leg's `metric` set to `revenue_total_usd`. If any is an outside manager's, that vault's fees need their own series, as a cost of delivery. As arithmetic only, on the dumps' window: gas 6,298.78 plus vault fees 179,711.91 is 186,010.69 over 90 days. That is 754,377 a year, and FDV ÷ that is 120.5x. It is not wired.

## 3. The payout wallets, traced

Each vault's payout wallet is word 0 of `getAccountantState()` on its Nest accountant on Plume (read at block 111,406,309). Facts are from `rpc.plume.org` (P), `explorer.plume.org/api/v2` (PX) and `eth.blockscout.com/api/v2` (EX), read 2026-12-10.

**Who governs the vaults.** Every vault and accountant is owned by one of two TimelockControllers: 0x8faacdc6…b23a or 0x34e8bb9e…c062 (`owner()`, P). Both have Plume's Owner Multisig 0xa08a0dc4…a982 as proposer, canceller and executor (`RoleGranted`, P, blocks 79,684,309 and 75,926,661). Both were set up by 0xc28e1cdf…716e (it sent both setup transactions, P, 0x245a26bf… and 0xb52e75b5…).

**Who claims the fees.** Every claim is a Safe `execTransaction` from the Safe 0x4371e7ec…7eb7, 3 of 6 (`getOwners()`, `getThreshold()`, P). The same wallet, 0x7c656ef9…7b3d, created it (block 27,610,322) and Plume's Owner Multisig (block 25,389,557) (PX creation transactions). The claim transactions were relayed by 0x85833831…9631, a signer of Plume's Owner Multisig, and by 0x4e1d7121…f572 and 0x0fcabe7b…29a9, signers of the nTEST Safe. The redemption fees of the NestVault contracts are paid to the same payout wallet in the same claim transaction (PX, EX).

| Payout wallet | Vaults | What it is | Who funds it | Where the money goes next | Class |
|---|---|---|---|---|---|
| 0xa08a0dc4…a982 | nACRDX, nWISDOM, nFXCF, nCLOA, nBND, RWAC, nJUSD | Safe, 3 of 6 | Created by 0x7c656ef9…7b3d, block 25,389,557 (PX) | Holds; no fee claim yet | **Plume's**: "Owner Multisigs, Plume" in Plume's docs (app.plume.org/docs/developers/nest-protocol) |
| 0xc28e1cdf…716e | nLCRD, nAXI, nPERENA | Plain wallet, 5,839 transactions (PX) | Not traced further: not needed | No fee claim yet | **Nest's**: set up both vault timelocks; created nTEST's accountant (PX) |
| 0x1d73129a…7715 | nTEST | Safe, 4 of 6 | Created by 0xcef3d04f…4cc6, one of its signers, block 29,918,049 | No fee claim yet | **Nest's**: two of its signers relay Plume's fee claims |
| 0x36192f07…b8e4 | nOPAL | Plain wallet | Gas: 0.01 PLUME from 0xd94f2468…90f6 nineteen minutes after its first claim (block 83,694,256), 100 PLUME before its bridge (block 86,638,201) | Claims 12,495.32 (2026-07-27, block 83,691,523), then 40,751.14, 47,331.49, 58,424.52, 58,137.28 USDC (blocks 90,685,356 to 109,264,192). On 2026-08-11 it bridged 12,495.32 USDC by CCTP to itself on Ethereum (tx 0x9183422e…). It holds 208,414.46 USDC on Plume and 17,227.24 USDC on Ethereum. Nothing else has left it | **Plume's or Nest's** |
| 0x88bc8480…c253 | nALPHA | Plain wallet | Gas from 0xd94f2468…90f6 (blocks 83,122,490 and 86,638,157) | Claims 1,648.92 USDC, 7,378.07 pUSD, then 5,135.26, 5,131.48, 5,393.68 USDC. Bridged 1,648.92 USDC by CCTP to itself on Ethereum (tx 0x5d030393…). It holds 15,708.65 USDC and 7,633.77 pUSD on Plume and 2,177.96 USDC on Ethereum | **Plume's or Nest's** |
| 0x20bf117e…48c8 | nTBILL | Plain wallet | Gas from 0xd94f2468…90f6 (block 102,482,582) | Claim 1,171.15 USDC (block 102,478,127). Holds it | **Plume's or Nest's** |
| 0xd7f8d99b…5807 | nPRIME | Plain wallet | Gas from 0xd94f2468…90f6 (block 103,326,335) | Claim 3,475.57 USDC (block 103,322,180). Holds it | **Plume's or Nest's** |
| 0xaf200ebb…7901 | FACTOR | Plain wallet | Gas from 0xd94f2468…90f6 on Plume (block 103,322,602) and Ethereum | FACTOR's redemption fees: 24,537.02 and 8,710.84 USDC from FACTOR's NestVault on Ethereum (EX blocks 26,329,653 and 26,456,846). Sent 16,717 USDC into the nALPHA vault contract 0x593cCcA4… (block 26,336,115), 6,000 USDC to the Nest Etherfi Vault share contract 0x7F80D7A9… (block 26,457,537) and 2,513 USDC to another NestShareOFT, 0x1d46BC6B… (block 26,386,558). It holds 8,017.90 USDC | **Plume's or Nest's** |
| 0x818a587f…3c52 | nREAH2 | Plain wallet | Gas from 0xd94f2468…90f6 on Plume (block 102,482,538) and Ethereum | Claim 12,180.00 USDC (block 102,478,127). 2,215 USDC from the nREAH2 vault on Ethereum. Holds both | **Plume's or Nest's** |
| 0x67c2f3cf…148e | nBASIS | Plain wallet, no transaction on Plume or Ethereum | None | None: no claim | **Not yet traced** |
| 0x016695d5…9d92 | nCREDIT | As above | None | None | **Not yet traced** |
| 0x99251a61…7be7 | nONRE | As above | None | None | **Not yet traced** |
| 0xd5cb9457…8c12 | nREAH1 | As above | None | None | **Not yet traced** |
| not found | nUSDGO+ | Its accountant 0x615b5db5… answers nothing on Plume | | | **Not yet traced** |

**The gas wallet.** 0xd94f2468…90f6 is a plain wallet. Its first funding was 1,000 PLUME from 0x7a32ded5…3d57 (block 49,611,261, tx 0x995a9806…, PX). Merkl lists 0x7a32ded5…3d57 in its own "plume" creator group (`api.merkl.xyz/v4/creators/plume`), which this repo already reads as Plume's Merkl campaigns. On Ethereum it deposits PLUME into Merkl campaigns each week (EX). The gas wallet funds all six paid payout wallets, each within an hour of its claim.

**Why the six plain wallets count as Plume's or Nest's.** Plume's own claim Safe pushes their fees to them. One wallet funded by Plume's Merkl campaign wallet gives them their gas. The money is held, bridged to the same wallet on Ethereum, or moved into Nest's own vault contracts. No outside manager's or curator's address appears anywhere on the path. No published label names them: Jake said not to wait for one.

**Address poisoning.** Several wallets received fake tokens (a "PLUME" token from 0xd94f8f59…90f6, look-alike "USDC" symbols, zero-value transfers from look-alike addresses). They were left out.

## 4. FDV ÷ revenue and Plume's cells, before and after (the dumps)

Before is the frozen baseline with the moves declared so far. After is this lane's build of the dumps.

| Cell | Before | After |
|---|---|---|
| FEES (S13), 90 days; Master, A3 and reader Fees, last 90 days | 2,505,750.78 | 2,685,462.69 |
| Fees ÷ FDV, a year (Master, A3, reader) | 0.1118 | 0.1198 |
| REVENUE (S13), 90 days (CP; reader Compare) | 6,298.78 | waiting on data (audit: the BLOCKED text with the reason) |
| All projects: Revenue (annualised) | 25,545 (6,298.78 × 365 ÷ 90) | waiting on data |
| All projects: FDV ÷ revenue | 3,557.6x (90,879,899.8 ÷ 25,545) | waiting on data, with the reason on hover |
| HOLDER REVENUE (S13) | 0 | 0 (unchanged) |
| Holder share (S13): CP, reader Business, reader Compare | 0 | waiting on data |
| Payout ratio, gross and net basis | 0 | 0 (unchanged) |
| Supplier payout, fees only = (fees − revenue) ÷ fees | 0.99748627 | 0.99765449 |
| Supplier payout per $ of fees (proposed) | 1.03306199 | 1.03084947 |
| Fees Δ30d | 0.1872 | 0.2264 |
| Fees Δ3m | 1.3907 | BLOCKED: Q1 covers 42 of 90 days (the series starts 2026-06-03; 2026-06-12 is not a stored day) |
| Fees Δ6m | 5.6169 | BLOCKED: Q2 covers 0 days |
| Fees Δ9m | BLOCKED (Q3 75 days) | BLOCKED (Q3 0 days) |
| Trends of Fees Q0 and Fees ÷ FDV | NEW since Q-3 ... | "4Q n/a · QoQ n/a — Q-1 is part-held" |
| reader Summary "What changed" | ... Fees +137% ... | the Fees part drops out (Q-1 part-held) |
| Data label (All projects) | OK | OK |

The 90-day fees rise by 179,711.91, the vault fees charged from 2026-07-16 to 2026-10-13. FDV is unchanged at 90,879,899.8.

The All projects ratio change is a small reader change (`reader.py`, the All projects row). Where revenue reads a code, FDV ÷ revenue now reads the same code with the revenue cell's reason, not a bare "n/a". It applies to every project whose revenue reads a code. No frozen cell holds this column.

## 5. The declared moves

24 Plume cells, in `tests/fixtures/frozen_moves_r45f_plume.json`, each "Jake 2026-12-10 R45f Plume vault fees", loaded by `config._load_r45f_plume_moves`. They are the rows of the table above that are frozen cells: CP fees, revenue, holder share and the two supplier payouts; Master Fees Q0, Fees ÷ FDV, the four Fees Δ and the two trends; A3 Fees Q0 and Fees ÷ FDV (audit and reader); reader Business Fees and holder share; reader Compare Fees, Fees ÷ FDV, Revenue (S13) and holder share; reader Summary "What changed". No other frozen project moves. They wait on Jake's yes.

## 6. On the dumps and on Jake's store

- **On the dumps** the moves above are what moves. The window is 2026-07-16 to 2026-10-13, so the vault fees in it are $179,712, not $277,449.
- **On Jake's store** nothing moves until the vault fees are stored. The laptop block (`docs/r45f_laptop_block_plume.md`) backfills them and prints the result. After it, his window ends at his as-of, so his fees cells rise by about $277k over 90 days (the 90 days to 2026-12-09 hold $277,449). His revenue, holder share and FDV ÷ revenue read "waiting on data", as on the dumps. On an as-of after 2026-12-09 his Q1 window starts after 2026-06-12, so Fees Δ3m has a number. Fees Δ6m and Δ9m read BLOCKED until the series covers those quarters: Q2 holds 2026-06-12, or starts before 2026-06-03, until about 2027-03-10.
- The daily run's `nest_fees` tier keeps the series current after the backfill.

## 7. Checks

Run once at the end, on the final code:

| Check | Result |
|---|---|
| `python project_freeze.py --compare all` (Part A + Part B) | 20 projects, 0 undeclared |
| `python measuring_guard.py --compare tests/fixtures/guard_baseline.json` | 0 violations |
| `python -m pytest -q tests/test_r44_aero_float.py tests/test_r44_origintrail_pca.py tests/test_r42_origintrail_stake.py` | 31 passed |
| `python recalc_check.py` | Plain, with no file, it prints its usage and exits 1. On this lane's reader: 5,837 formulas, 0 mismatches, 0 errors |

No new tests.

## 8. DefiLlama's "nest CL" (Jake 2026-12-10, R45h item 7)

Read keyless on 2026-12-10: `api.llama.fi/summary/fees/nest-cl` and the adapter source, DefiLlama/dimension-adapters `dexs/nest/index.ts` (a public clone).

- **What it is.** DefiLlama id 7209, "nest CL", category Dexs, parent "nest", chain Hyperliquid L1. Its site is app.usenest.xyz and its X account is NestExchange. Its token is NEST at 0x07c57E32…3035 on HyperEVM (chain 999; `name()` "Nest", `symbol()` "NEST").
- **What the adapter measures.** Swap fees of the DEX's pools, from the team's own API (`blaze.nest.aegas.it/pools/aggregated-fees-sum`). It splits them by `defaultDistributionConfig().toGaugeRate` on the FeesVaultFactory 0x705C76e2…24C0. Revenue is all fees. Holders revenue is the gauge share, which goes to veNEST lockers.
- **Who receives it on chain.** `defaultDistributionConfig()` on HyperEVM (block 53,539,770) reads toGaugeRate 10,000 of 10,000 and no other recipients. So all swap fees go to the gauges, and from there to veNEST voters. The factory's voter is 0x566bdc54…a901. NEST's owner is 0x574f6865…356d.
- **The figures.** 30 days $933,520 (that annualises to $11.4M, Jake's figure); a year so far $5.25M since 2025-11-12; 90 days $2.43M. Fees, revenue and holders revenue are the same series.
- **Is it Plume's?** No. Plume's vaults are DefiLlama's `plume-vaults`, module `nest-credit` (Nest Credit, app.plume.org, api.nest.credit). Nest Exchange shares only the word "Nest". It runs on another chain, has its own token, and none of its addresses appears among Plume's or Nest Credit's owners, multisigs, payout wallets or deployers traced in section 3. Its fees are an outside party's and are not added to Plume.
