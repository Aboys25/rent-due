#!/usr/bin/env python3
"""Rent Due — the LP break-even stress test (pure engine, stdlib only).

The question this engine answers is NOT "what APR will this pool pay?".
It is the inverse, auditable one:

    Given what the relative price actually did over a window, and the
    volume that was actually reported, what fee tier / how much reported
    volume would have had to be real for a liquidity provider to break
    even against simply holding the two tokens?

That break-even amount is the "rent due".  The pool's real fee tier is
never guessed here: in the Solana sample behind this project the data
provider returned ``pool_fee_percentage: null`` for every pool checked,
so the fee tier is always a user scenario, and reported volume can be
haircut (100% / 50% / 25% / 10%) because some of it may be wash,
aggregator-routed, out of range, or simply not capturable.

Model (locked, and labelled everywhere it is shown)
----------------------------------------------------
Full-range constant-product (x*y=k) position, valued at the endpoints:

    r          relative price ratio over the window: base priced in
               quote, open of the first bar -> close of the last bar
    C          capital deposited (USD, split 50/50 at entry spot)
    R          pool reserve now (USD) -- historical liquidity is NOT
               known from the snapshot, so share is a now-share
    HODL       C * (1 + r) / 2
    LP         C * sqrt(r)                      (before any fees)
    IL         HODL - LP                        (>= 0, endpoint IL)
    share      C / (R + C)
    V          reported USD volume over the window
    h          volume haircut in (0, 1]; effective volume = V * h
    break-even fee   rent_due / (share * V * h)
    fees (scenario fee f)        share * V * h * f
    net vs HODL                  fees - rent_due
    reported volume required     rent_due / (share * f * h)

``rent_due`` is IL by default.  Optional one-sided entry/exit costs
(default OFF, so the headline number stays clean): entering or leaving
with a single asset means swapping half the position against the pool.
For a constant-product pool whose one side is Q = R/2, swapping x
loses ``x**2 / (Q + x)`` against spot.  Entry uses x = C/2, exit uses
x = LP/2, both against the same current Q (a stated simplification:
the reserve at the real entry/exit moments is not in the snapshot).
When switched on, rent_due = IL + entry + exit, the break-even uses
that total, and the parts are always reported separately.

Turnover = V / R over the window, also normalised per day using the
ACTUAL span of the bars used.  The flags are heuristics, labelled as
heuristics: > 8x/day amber, > 25x/day red -- "do not trust the fees
until you have haircut the volume".  A red flag does not prove wash
trading; it proves the now-reserve model is being asked to believe an
extraordinary amount of flow through a small pool.

Windows: 3h and 24h from 15-minute bars, 7d and 30d from 1-hour bars.
A window is only "available" when the bars inside it span at least 80%
of the window; the actual span and bar count are always reported, and
a young pool is never forced to pretend it has a 30-day history.

What the model deliberately does not know: concentrated-liquidity
range effects (CLMM/DLMM in-range share), protocol fee cuts, dynamic
fees, rewards/incentives, gas, MEV, and the path between the endpoints
(endpoint IL only).  It is a stress test, not a yield promise.

CLI (audit any number the UI shows, straight from the snapshot):

    python3 rentdue.py --list
    python3 rentdue.py --pool schro --capital 1000 --window 3h \
        --fee-pct 0.25 --haircut 0.1
    python3 rentdue.py --pool Czfq3x --capital 10000 --window 7d \
        --fee-pct 0.05 --one-sided

Output is JSON.  Fees on the CLI are in percent (0.25 = 0.25%); the
library functions take fractions (0.0025).
"""

import argparse
import json
import math
import sys
from pathlib import Path

# window name -> (window seconds, bar key in data.json, bar seconds)
WINDOWS = {
    "3h": (3 * 3600, "bars15", 15 * 60),
    "24h": (24 * 3600, "bars15", 15 * 60),
    "7d": (7 * 86400, "bars1h", 3600),
    "30d": (30 * 86400, "bars1h", 3600),
}
MIN_COVERAGE = 0.80          # a window needs >= 80% of its span in bars
HAIRCUTS = (1.0, 0.5, 0.25, 0.1)
AMBER_TURNOVER_PER_DAY = 8.0     # heuristic, not a law of nature
RED_TURNOVER_PER_DAY = 25.0      # heuristic, not a law of nature


def turnover_flag(turnover_per_day):
    """Heuristic sanity flag for reported flow through the now-reserve.

    Returns "red", "amber" or "ok".  Thresholds are deliberately crude
    and are labelled as heuristics wherever they surface: they say
    "haircut this volume before believing any fee", nothing stronger.
    """
    if turnover_per_day is None:
        return None
    if turnover_per_day > RED_TURNOVER_PER_DAY:
        return "red"
    if turnover_per_day > AMBER_TURNOVER_PER_DAY:
        return "amber"
    return "ok"


def one_sided_swap_loss(x, reserve_usd):
    """Loss vs spot when swapping x USD into one side of a CPMM pool.

    One side of the pool is Q = R/2; a constant-product swap of x
    against that side returns Q*x/(Q+x) of spot value, i.e. it loses
    x**2/(Q+x).
    """
    q = reserve_usd / 2.0
    return x * x / (q + x)


def stress_test(r, volume_usd, reserve_usd, capital, window_seconds,
                fee=None, haircut=1.0, one_sided=False):
    """The whole model, from primitives.  Pure function, no I/O.

    r              relative price ratio (close/open, base in quote), > 0
    volume_usd     reported USD volume over the window, >= 0
    reserve_usd    pool reserve now, > 0
    capital        deposit in USD, > 0
    window_seconds actual span the volume covers (for turnover/day)
    fee            scenario fee tier as a FRACTION (0.0025 = 0.25%),
                   or None for "no scenario, just the break-even"
    haircut        fraction of reported volume treated as real and
                   capturable, in (0, 1]
    one_sided      add one-sided entry+exit swap losses to the rent

    Impossible break-evens come back as None (never a fake number):
    no volume means no fee tier saves you, a 0% fee means no amount of
    volume does.  A rent of exactly 0 needs a 0% fee and $0 of volume.
    """
    if not (r > 0 and math.isfinite(r)):
        raise ValueError(f"relative price ratio r must be > 0, got {r!r}")
    if volume_usd < 0:
        raise ValueError(f"volume must be >= 0, got {volume_usd!r}")
    if reserve_usd <= 0:
        raise ValueError(f"reserve must be > 0, got {reserve_usd!r}")
    if capital <= 0:
        raise ValueError(f"capital must be > 0, got {capital!r}")
    if window_seconds <= 0:
        raise ValueError(f"window_seconds must be > 0, got {window_seconds!r}")
    if not (0 < haircut <= 1):
        raise ValueError(f"haircut must be in (0, 1], got {haircut!r}")
    if fee is not None and fee < 0:
        raise ValueError(f"fee must be >= 0, got {fee!r}")

    hodl = capital * (1.0 + r) / 2.0
    lp = capital * math.sqrt(r)
    il = hodl - lp
    share = capital / (reserve_usd + capital)

    entry_cost = one_sided_swap_loss(capital / 2.0, reserve_usd) if one_sided else 0.0
    exit_cost = one_sided_swap_loss(lp / 2.0, reserve_usd) if one_sided else 0.0
    rent_due = il + entry_cost + exit_cost

    effective_volume = volume_usd * haircut
    if rent_due == 0:
        break_even_fee = 0.0
    elif share * effective_volume > 0:
        break_even_fee = rent_due / (share * effective_volume)
    else:
        break_even_fee = None        # no volume: no fee tier breaks even

    fees = net = required_volume = None
    if fee is not None:
        fees = share * effective_volume * fee
        net = fees - rent_due        # == fees - IL when one_sided is off
        if rent_due == 0:
            required_volume = 0.0
        elif share * fee * haircut > 0:
            required_volume = rent_due / (share * fee * haircut)
        else:
            required_volume = None   # 0% fee: no volume breaks even

    turnover = volume_usd / reserve_usd
    turnover_per_day = turnover * 86400.0 / window_seconds

    return {
        "model": "full-range constant-product, endpoint IL, now-reserve share",
        "r": r,
        "relative_change_pct": (r - 1.0) * 100.0,
        "capital_usd": capital,
        "reserve_usd": reserve_usd,
        "share": share,
        "hodl_usd": hodl,
        "lp_no_fees_usd": lp,
        "il_usd": il,
        "il_pct_of_hodl": (il / hodl * 100.0) if hodl else None,
        "one_sided": bool(one_sided),
        "entry_cost_usd": entry_cost,
        "exit_cost_usd": exit_cost,
        "rent_due_usd": rent_due,
        "reported_volume_usd": volume_usd,
        "haircut": haircut,
        "effective_volume_usd": effective_volume,
        "break_even_fee": break_even_fee,
        "break_even_fee_pct": None if break_even_fee is None else break_even_fee * 100.0,
        "scenario_fee": fee,
        "scenario_fee_pct": None if fee is None else fee * 100.0,
        "fees_usd": fees,
        "net_vs_hodl_usd": net,
        "net_vs_hodl_before_entry_exit_usd": None if fees is None else fees - il,
        "reported_volume_required_usd": required_volume,
        "turnover_window": turnover,
        "turnover_per_day": turnover_per_day,
        "turnover_flag": turnover_flag(turnover_per_day),
        "turnover_flag_is_heuristic": True,
    }


def select_window(bars, window):
    """Cut one window out of snapshot bars.

    Bars are [ts, rel_open, rel_close, vol_usd], ascending.  The window
    ends at the close of the last bar; bars starting inside the window
    are taken.  Availability is honest: the bars must span >= 80% of
    the nominal window (span = last close - first open), otherwise the
    window is reported unavailable with what actually exists.  A window
    with an internal gap larger than 3 bars is unavailable too ("gapped
    window"): span coverage alone hides bars that are missing in the
    middle while the endpoints still look complete.
    """
    if window not in WINDOWS:
        raise ValueError(f"unknown window {window!r}; pick from {sorted(WINDOWS)}")
    seconds, _key, bar_seconds = WINDOWS[window]
    bars = sorted(bars)
    base = {"window": window, "window_seconds": seconds,
            "bar_seconds": bar_seconds, "available": False,
            "bars": 0, "span_seconds": 0, "coverage": 0.0,
            "start_ts": None, "end_ts": None}
    if not bars:
        base["reason"] = "no bars in snapshot"
        return base
    end = bars[-1][0] + bar_seconds
    chosen = [b for b in bars if b[0] >= end - seconds]
    span = end - chosen[0][0]
    base.update({"bars": len(chosen), "span_seconds": span,
                 "coverage": span / seconds,
                 "start_ts": chosen[0][0], "end_ts": end})
    if span < MIN_COVERAGE * seconds:
        base["reason"] = (f"bars span {span / 3600:.2f}h of a "
                          f"{seconds / 3600:.0f}h window (< 80%); "
                          "pool is younger than this window")
        return base
    gaps = [chosen[i + 1][0] - chosen[i][0] for i in range(len(chosen) - 1)]
    max_gap = max(gaps, default=0)
    base["max_gap_seconds"] = max_gap
    if max_gap > 3 * bar_seconds:
        base["reason"] = (f"gapped window: largest gap {max_gap / 3600:.2f}h is more than "
                         f"3x the {bar_seconds}s bar; span coverage hides missing bars")
        return base
    open_price, close_price = chosen[0][1], chosen[-1][2]
    if not (open_price > 0 and close_price > 0):
        base["reason"] = "non-positive relative price at a window endpoint"
        return base
    base.update({"available": True,
                 "rel_open": open_price, "rel_close": close_price,
                 "r": close_price / open_price,
                 "volume_usd": sum(b[3] for b in chosen)})
    return base


def analyse_pool(pool, capital, window, fee=None, haircut=1.0, one_sided=False):
    """Stress-test one snapshot pool over one window.

    Relative price always follows the pool's own base/quote direction
    (base priced in quote), even though pair_key is alphabetised for
    grouping -- so a USDC/SOL pool and a SOL/USDC pool have reciprocal
    r values and identical IL economics, which the caller can see from
    the base/quote symbols echoed here.
    """
    _seconds, key, _bar = WINDOWS[window] if window in WINDOWS else (None, None, None)
    if key is None:
        raise ValueError(f"unknown window {window!r}; pick from {sorted(WINDOWS)}")
    win = select_window(pool.get(key) or [], window)
    out = {"pool_id": pool.get("id"), "name": pool.get("name"),
           "dex": pool.get("dex"), "address": pool.get("address"),
           "base": (pool.get("base") or {}).get("symbol"),
           "quote": (pool.get("quote") or {}).get("symbol"),
           "pair_key": pool.get("pair_key"),
           "reserve_usd": pool.get("reserve_usd"),
           "fee_percentage_reported": pool.get("fee_percentage"),
           "window_detail": win}
    if not win["available"]:
        out["result"] = None
        return out
    if not (pool.get("reserve_usd") or 0) >= 1.0:
        # A drained pool is a finding, not an input: with ~$0 of reserve
        # the now-share model would hand you ~100% of the pool and print
        # nonsense with a straight face.  (Real case in the shipped
        # snapshot: a pool that held $159k at 10:10Z held $0.006 at
        # 10:19Z.)  Report it, refuse to stress-test it.
        out["result"] = None
        out["unusable"] = (f"reserve is ${pool.get('reserve_usd') or 0:.4f} at "
                           "snapshot time -- pool drained; a now-reserve "
                           "break-even would be fiction")
        return out
    out["result"] = stress_test(
        r=win["r"], volume_usd=win["volume_usd"],
        reserve_usd=float(pool["reserve_usd"]), capital=capital,
        window_seconds=win["span_seconds"], fee=fee,
        haircut=haircut, one_sided=one_sided)
    return out


def find_pool(pools, needle):
    """Exact id/address first, then unique case-insensitive substring."""
    for p in pools:
        if needle in (p.get("id"), p.get("address")):
            return p
    hits = [p for p in pools
            if needle.lower() in f"{p.get('id','')} {p.get('name','')} "
                                 f"{p.get('dex','')} {p.get('address','')}".lower()]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise SystemExit(f"no pool matches {needle!r} (try --list)")
    raise SystemExit("ambiguous pool %r; matches:\n  %s" % (
        needle, "\n  ".join(f"{p['id']}  {p['name']} on {p['dex']}" for p in hits)))


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Rent Due: audit an LP break-even stress test from "
                    "the snapshot. Full-range constant-product model; "
                    "the fee tier is your scenario, never guessed.")
    ap.add_argument("--data", default=str(Path(__file__).parent / "docs" / "data.json"))
    ap.add_argument("--list", action="store_true", help="list snapshot pools and exit")
    ap.add_argument("--pool", help="pool id, address, or unique substring")
    ap.add_argument("--capital", type=float, default=1000.0, help="deposit USD")
    ap.add_argument("--window", choices=sorted(WINDOWS), default="24h")
    ap.add_argument("--fee-pct", type=float, default=None,
                    help="scenario fee tier in percent, e.g. 0.25")
    ap.add_argument("--haircut", type=float, default=1.0,
                    help="fraction of reported volume believed: 1, 0.5, 0.25, 0.1")
    ap.add_argument("--one-sided", action="store_true",
                    help="add one-sided entry+exit swap losses to the rent")
    args = ap.parse_args(argv)

    data = json.loads(Path(args.data).read_text())
    if args.list:
        for p in data["pools"]:
            print(f"{p['id']:<44} {p['name']:<22} {p['dex']:<14} "
                  f"reserve ${p['reserve_usd']:>14,.0f}  {p['address']}")
        print(f"\n{len(data['pools'])} pools, snapshot {data.get('generated_at')} "
              f"({data.get('source')})", file=sys.stderr)
        return 0
    if not args.pool:
        ap.error("--pool is required unless --list is given")
    pool = find_pool(data["pools"], args.pool)
    out = analyse_pool(pool, capital=args.capital, window=args.window,
                       fee=None if args.fee_pct is None else args.fee_pct / 100.0,
                       haircut=args.haircut, one_sided=args.one_sided)
    out["snapshot_generated_at"] = data.get("generated_at")
    out["snapshot_source"] = data.get("source")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
