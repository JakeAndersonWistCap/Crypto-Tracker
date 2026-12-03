"""R40 (Jake 2026-12-02): a CROSS-CHECK of Solana's burn from the chain's own supply — never a replacement for the
burn series. Opens metrics.db READ-ONLY; fetches, writes and bills nothing.

    python r40_solana_burn_xcheck.py [--db metrics.db] [--last 30]

The identity: total supply moves by what is minted less what is destroyed, so

    burned = gross issuance - the change in total supply

Both inputs are already stored by the daily Solana chain reader (fetch/solana.py, keyless RPC): total_supply_protocol
(getSupply.total, one read per run, with its slot in the run log) and gross_issuance_tokens (the EpochRewards sysvar,
from 2026-12-01 on the live store). Nothing new is read.

Prints two comparisons against the stored gross_burn_tokens (and the stored 45-second observation,
solana_burn_observed_tokens_per_day, where held):

  A. PER UTC DAY, the formula as written: implied(d) = gross_issuance_tokens(d) - (supply(d) - supply(d-1)), for each
     pair of consecutive stored days. COARSE: rewards are minted in a lump at each epoch's start (~62,000 SOL an epoch,
     ~1-2 days apart) while the issuance figure is spread evenly per day, and the supply is read at the run's time of
     day, not at midnight — so one day can be off by tens of thousands of SOL against a burn of ~700 SOL a day. Read
     the sums, not the days; even the sums carry up to one epoch's rewards of error at each end.
  B. EPOCH-ALIGNED (the useful one): between two supply reads at slots s0 < s1 (from the run log), the SOL minted is
     exactly the rewards DISTRIBUTED at the start of each epoch e0+1..e1 (each read from the EpochRewards sysvar during
     that epoch; the run log carries "for epoch E (total, distributed)"), so implied = sum(distributed) - (S1 - S0),
     with no per-day spreading. Compared with the stored daily burn integrated over the same span (each day's figure
     pro rata to the hours of it inside the span). Needs EVERY epoch between the two reads to have an EpochRewards read
     stored; a span with an epoch missing is listed and skipped.

How many days: A prints from the second consecutive stored day; B from two runs whose epochs in between were all read
(at daily runs and ~1-day epochs, usually the next day). Judge it on at least 8 stored days (a 7-day span, the
RATE_MIN_DAYS a rate needs), against the same +-10% the declared burn handover uses (R36/R37) — and say only "agrees"
or "does not", never replace the series with it.
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
PROJECT = "Solana"
SLOTS_PER_EPOCH = 432_000            # mainnet-beta: no warmup, 432,000 slots an epoch
SETTLED_SLOT_INDEX = 5_000           # a supply read this far into its epoch is after the epoch's reward distribution
TOL = 0.10                           # the declared burn handover's per-day tolerance (R36/R37), for the verdict line
_SUPPLY = re.compile(r"total_supply_protocol=([\d,]+\.?\d*) SOL \(slot (\d+)\)")
_REWARDS = re.compile(r"for epoch (\d+) \(([\d,]+\.?\d*) SOL, ([\d,]+\.?\d*) distributed\)")


def _ro(db: str) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{Path(db).resolve().as_posix()}?mode=ro", uri=True)


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def _series(con, metric: str, prefix: str | None = None) -> pd.Series:
    df = pd.read_sql_query("SELECT date, value, source FROM metrics WHERE project=? AND metric=? ORDER BY date", con,
                           params=(PROJECT, metric))
    if prefix:
        df = df[df["source"].astype(str).str.startswith(prefix)]
    return pd.Series(df["value"].astype(float).values, index=pd.to_datetime(df["date"]).dt.normalize(), name=metric)


def per_day(con, last: int) -> None:
    sup = _series(con, "total_supply_protocol", "solana_rpc:getSupply.total")
    iss = _series(con, "gross_issuance_tokens")
    burn = _series(con, "gross_burn_tokens")
    obs = _series(con, "solana_burn_observed_tokens_per_day")
    print("\n[A] per UTC day: implied = gross_issuance_tokens(d) - (supply(d) - supply(d-1))")
    print(f"  stored: supply {len(sup)} day(s)"
          + (f" {sup.index.min().date()}..{sup.index.max().date()}" if len(sup) else "")
          + f"; issuance {len(iss)}" + (f" {iss.index.min().date()}..{iss.index.max().date()}" if len(iss) else "")
          + f"; burn {len(burn)}" + (f" to {burn.index.max().date()}" if len(burn) else ""))
    rows = []
    for d in sup.index:
        prev = d - pd.Timedelta(days=1)
        if prev in sup.index and d in iss.index:
            imp = iss[d] - (sup[d] - sup[prev])
            rows.append((d, iss[d], sup[d] - sup[prev], imp, burn.get(d), obs.get(d)))
    if not rows:
        print("  NOT YET: no two consecutive stored supply days with that day's issuance (needs 2 days).")
        return
    print(f"  {'day':10}  {'issuance':>12}  {'d(supply)':>14}  {'implied burn':>13}  {'stored burn':>11}  {'45s obs':>9}")
    for d, i, ds, imp, b, o in rows[-last:]:
        print(f"  {d.date()}  {i:12,.2f}  {ds:14,.2f}  {imp:13,.2f}  "
              f"{(f'{b:,.2f}' if b is not None else 'n/a'):>11}  {(f'{o:,.1f}' if o is not None else 'n/a'):>9}")
    both = [(imp, b) for _d, _i, _ds, imp, b, _o in rows if b is not None]
    if both:
        si, sb = sum(x for x, _ in both), sum(y for _, y in both)
        print(f"  SUM over {len(both)} day(s) holding both: implied {si:,.2f} vs stored burn {sb:,.2f}"
              + (f" (ratio {si / sb:.3f})" if sb else "") + " — COARSE: up to one epoch's rewards (~62,000 SOL) of "
              "error at each end (see [B])")


def epoch_aligned(con) -> None:
    rl = pd.read_sql_query("SELECT ts, message FROM run_log WHERE source='solana_rpc' AND project=? ORDER BY ts", con,
                           params=(PROJECT,))
    reads, minted = [], {}
    for r in rl.itertuples(index=False):
        m = _SUPPLY.search(str(r.message or ""))
        if m:
            reads.append((pd.Timestamp(r.ts), int(m.group(2)), _num(m.group(1))))
        m = _REWARDS.search(str(r.message or ""))
        if m:
            # rewards FOR epoch E are distributed (minted) at the start of epoch E+1
            minted[int(m.group(1)) + 1] = (_num(m.group(3)), _num(m.group(2)))
    print("\n[B] epoch-aligned: implied = sum of rewards distributed at each epoch start in (e0, e1] - (S1 - S0)")
    print(f"  run log: {len(reads)} supply read(s) with a slot; EpochRewards read for {len(minted)} epoch start(s)"
          + (f" ({min(minted)}..{max(minted)})" if minted else ""))
    reads = [x for x in reads if x[1] % SLOTS_PER_EPOCH >= SETTLED_SLOT_INDEX]
    reads = sorted({x[1]: x for x in reads}.values())
    if len(reads) < 2:
        print("  NOT YET: needs two supply reads (each after its epoch's reward distribution).")
        return
    burn = _series(con, "gross_burn_tokens")
    for j in range(1, len(reads)):
        t1, s1, v1 = reads[j]
        e1 = s1 // SLOTS_PER_EPOCH
        # the LONGEST span ending at this read whose every epoch start in between has its EpochRewards read stored
        start = next((reads[i] for i in range(j) if all(e in minted for e in range(reads[i][1] // SLOTS_PER_EPOCH + 1,
                                                                                    e1 + 1))), None)
        if start is None:
            t0, s0 = reads[j - 1][0], reads[j - 1][1]
            missing = [e for e in range(s0 // SLOTS_PER_EPOCH + 1, e1 + 1) if e not in minted]
            print(f"  ..{t1:%Y-%m-%d %H:%M}: SKIPPED — no EpochRewards read stored for epoch start(s) "
                  f"{', '.join(map(str, missing[:6]))}{'...' if len(missing) > 6 else ''}")
            continue
        t0, s0, v0 = start
        e0 = s0 // SLOTS_PER_EPOCH
        need = list(range(e0 + 1, e1 + 1))
        mint = sum(minted[e][0] for e in need)
        implied = mint - (v1 - v0)
        # the stored daily burn over [t0, t1], each UTC day pro rata to its hours inside the span
        tz = lambda t: t.tz_convert(None) if t.tzinfo else t  # noqa: E731
        a, b = tz(t0), tz(t1)
        ours, short = 0.0, []
        for d in pd.date_range(a.normalize(), b.normalize()):
            lo, hi = max(a, d), min(b, d + pd.Timedelta(days=1))
            frac = (hi - lo) / pd.Timedelta(days=1)
            if frac <= 0:
                continue
            if d in burn.index:
                ours += float(burn[d]) * frac
            else:
                short.append(str(d.date()))
        span = (b - a) / pd.Timedelta(days=1)
        line = (f"  {t0:%Y-%m-%d %H:%M}..{t1:%Y-%m-%d %H:%M} ({span:.2f} d, epochs {e0}->{e1}): minted "
                f"{mint:,.2f}, d(supply) {v1 - v0:,.2f}, implied burn {implied:,.2f} SOL "
                f"({implied / span:,.1f}/day)")
        if short:
            line += f"; stored burn MISSING on {', '.join(short[:4])}{'...' if len(short) > 4 else ''} — not compared"
        else:
            gap = (ours - implied) / implied if implied else float("nan")
            line += (f"; stored burn {ours:,.2f} ({ours / span:,.1f}/day), gap {gap:+.1%} — "
                     + ("within" if abs(gap) <= TOL else "OUTSIDE") + f" ±{TOL:.0%}")
        print(line)
    print("  Judge it once the span from the first read is >= 7 days (8 stored days). A cross-check only: the series "
          "stays our DefiLlama-derived leg (R24/R36), never replaced by this.")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=str(ROOT / "metrics.db"))
    ap.add_argument("--last", type=int, default=30, help="per-day rows shown in [A] (default 30)")
    a = ap.parse_args()
    print(f"R40 Solana burn cross-check — store {Path(a.db).name} (read-only); burn = issuance - d(total supply)")
    con = _ro(a.db)
    try:
        per_day(con, a.last)
        epoch_aligned(con)
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    import progress                                    # stdout line-buffered when piped (2026-10-11)
    progress.line_buffered()
    raise SystemExit(main())
