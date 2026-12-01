# R37: Ether.fi `actual_buyback_tokens`, "last updated 2026-09-02" (checked 2026-12-01)

**Verdict: the buyback did not stop, and the wallet read did not break. The second leg has no rows in the dump.**
No frozen cell was changed.

## On-chain (eth.blockscout.com v2, every ERC-20 transfer since 2026-08-01)

From 2026-09-08 the buying moved to two buyers. Both are already in config as the `programmatic_buyback_inflow` scan
(`programmatic_buyback_tokens`, joined into `actual_buyback_tokens` from 2026-09-03 by `BUYBACK_LEGS`). Both fill on
CoW every day to today, paying USDC out in the same transaction.

| Buyer | CoW fills | ETHFI bought | By month | First / last fill |
|---|---|---|---|---|
| Programmatic Buybacks Safe `0x43F4cA92F7F378bCdcF1508b866b5B6c47D6408C` | 729 | 3,497,948.60 | Sep 841,413 · Oct 1,264,533 · Nov 1,358,693 · Dec 1 33,309 | 2026-09-08 (`0xa508ffc9…6543a`) / 2026-12-01 09:39 UTC, 6,584.98 (`0x784a2f1f…8b7b`) |
| EthfiBuyback `0xa7b1d3a045fe9566513f3ecc858469640c88be29` | 645 | 1,335,514.71 | Oct 390,488 · Nov 916,848 · Dec 1 27,783 | 2026-09-13 (`0xd29b0936…c046e`) / 2026-12-01 09:16 UTC, 2,758.66 (`0x9debf1d0…a78e`) |

- **USDC funding:** Labs' Safe `0xf40bcc08…` has sent 3,065,229.08 USDC in 15 transfers, the latest on 2026-12-01.
- **The old wallets read by the base scan:**
  - `0x2f5301a3…` has received no ETHFI since 2026-08-01. Its one outflow is 68,659.16 to `0x9eaC7114…` on
    2026-09-10.
  - `0x3fb6784e…` has received ETHFI, but none of it was a purchase:
    - a Binance withdrawal relay, 5M on 08-12/13;
    - four Arrakis LP withdrawals on 09-02, about 1.05M;
    - 5M from the foundation reserve Safe on 11-18.

  The base scan's last real purchase is still 2026-04-01.

## Why the warning fires

`fixtures/real_etherfi.json` was dumped on 2026-10-13, the day the programmatic scan was wired, and holds **no
`programmatic_buyback_tokens` rows**. `build_workbook._buyback_leg_views` joins the legs only on days both hold. Its
docstring says "a leg with no row at all is unknown: every day from `from` is left out". So on the dump, every day from
2026-09-03 to 2026-10-12 (40 days) is left out, and the series ends 2026-09-02 on `explorer:buyback_wallet_inflow`.
That is the stale line. The live store behaves the same way if `programmatic_buyback_inflow` failed to store, for
example on reconciliation or the look-alike filter: both buyers receive dust from look-alike addresses
(`0xa7b1744c…be29`, `0xa7b1383204…e29`). `r37_store_check.py` prints both legs from the live store.

Also noted:
- The 2026-09-02 value in the dump (493,031.75) is three of those Arrakis LP withdrawals. It was stored before the
  R14 payment rule, which would now drop it.
- Once the leg joins, the series' latest source is `derived:…`. `done_check`'s stale warning skips `derived:`
  sources, so it would need to watch `programmatic_buyback_tokens` itself.

## Proposed (not done: Ether.fi is frozen)

1. Re-read or re-dump so the programmatic leg is stored from 2026-09-08. If the live store lacks it, the run log says
   why.
2. `_buyback_leg_views`: when a leg has no rows, say so ("leg programmatic_buyback_tokens has no rows; N days from
   2026-09-03 left out") as a gap, not a silent cut. This changes Ether.fi's frozen cell text, so it needs a declared
   move.
3. `done_check`'s stale warning: name the leg when `BUYBACK_LEG_STATE` shows days left out.

Unverified side note: the bought ETHFI leaves both buyers to `0x9eac7114…` (2,646,206), `0xacddac6c…` (994,450) and
`0xe0080d2f…` (1,327,249). These are probably bridge hops to the OP CashbackDistributor that the repo describes, but
that was not confirmed.
