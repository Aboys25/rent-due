#!/usr/bin/env python3
"""Rent Due engine tests (stdlib unittest).

Run:  python3 -m unittest discover -s tests -v
The probe cases use the real numbers recorded on 2026-12-11 10:04-10:06Z
(Orca SOL/USDC 7d and PumpSwap SCHRO/SOL 3h) so the shipped engine is
pinned to the arithmetic that motivated the project.
"""
import json
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rentdue import (analyse_pool, one_sided_swap_loss, select_window,
                     stress_test, turnover_flag)

H = 3600


class CoreModel(unittest.TestCase):
    def test_r_equals_1_no_rent(self):
        x = stress_test(1.0, 5_000_000, 500_000, 1000, 24 * H, fee=0.0025)
        self.assertEqual(x["il_usd"], 0.0)
        self.assertEqual(x["hodl_usd"], x["lp_no_fees_usd"])
        self.assertEqual(x["break_even_fee"], 0.0)
        self.assertEqual(x["reported_volume_required_usd"], 0.0)
        self.assertGreater(x["net_vs_hodl_usd"], 0)

    def test_textbook_doubling(self):
        # r=4: HODL = 2.5C, LP = 2C, IL = 0.5C = 20% of HODL
        x = stress_test(4.0, 0, 99_000, 1000, 24 * H)
        self.assertAlmostEqual(x["hodl_usd"], 2500)
        self.assertAlmostEqual(x["lp_no_fees_usd"], 2000)
        self.assertAlmostEqual(x["il_usd"], 500)
        self.assertAlmostEqual(x["il_pct_of_hodl"], 20.0)
        self.assertAlmostEqual(x["share"], 0.01)

    def test_direction_symmetry(self):
        # A pool quoted the other way round has r' = 1/r; IL as a share
        # of HODL must be identical (this is why pair_key may alphabetise
        # while prices keep the pool's own direction).
        a = stress_test(2.8, 1e6, 1e5, 1000, 24 * H)
        b = stress_test(1 / 2.8, 1e6, 1e5, 1000, 24 * H)
        self.assertAlmostEqual(a["il_pct_of_hodl"], b["il_pct_of_hodl"], places=9)

    def test_extreme_r(self):
        moon = stress_test(100.0, 1e7, 1e5, 1000, 24 * H, fee=0.01)
        self.assertAlmostEqual(moon["hodl_usd"], 50_500)
        self.assertAlmostEqual(moon["lp_no_fees_usd"], 10_000)
        self.assertTrue(math.isfinite(moon["break_even_fee"]))
        rug = stress_test(0.0001, 1e7, 1e5, 1000, 24 * H, fee=0.01)
        self.assertAlmostEqual(rug["hodl_usd"], 500.05)
        self.assertAlmostEqual(rug["lp_no_fees_usd"], 10.0)
        self.assertGreater(rug["il_usd"], 0)

    def test_no_volume_no_fake_break_even(self):
        x = stress_test(2.0, 0, 100_000, 1000, 24 * H, fee=0.0025)
        self.assertIsNone(x["break_even_fee"])
        self.assertIsNone(x["break_even_fee_pct"])
        self.assertEqual(x["fees_usd"], 0.0)
        self.assertAlmostEqual(x["net_vs_hodl_usd"], -x["il_usd"])
        self.assertGreater(x["reported_volume_required_usd"], 0)  # still answerable

    def test_zero_fee_no_volume_saves_you(self):
        x = stress_test(2.0, 1e9, 100_000, 1000, 24 * H, fee=0.0)
        self.assertEqual(x["fees_usd"], 0.0)
        self.assertIsNone(x["reported_volume_required_usd"])

    def test_haircut_scales_break_even_and_required_volume(self):
        full = stress_test(2.8, 16e6, 158_221, 1000, 3 * H, fee=0.0025)
        for h in (0.5, 0.25, 0.1):
            cut = stress_test(2.8, 16e6, 158_221, 1000, 3 * H, fee=0.0025, haircut=h)
            self.assertAlmostEqual(cut["break_even_fee"], full["break_even_fee"] / h)
            self.assertAlmostEqual(cut["fees_usd"], full["fees_usd"] * h)
            self.assertAlmostEqual(cut["reported_volume_required_usd"],
                                   full["reported_volume_required_usd"] / h)
            self.assertAlmostEqual(cut["effective_volume_usd"], 16e6 * h)
            self.assertEqual(cut["il_usd"], full["il_usd"])   # rent does not shrink

    def test_break_even_fee_actually_breaks_even(self):
        x = stress_test(0.4, 3e6, 250_000, 5000, 7 * 24 * H, haircut=0.25)
        y = stress_test(0.4, 3e6, 250_000, 5000, 7 * 24 * H,
                        fee=x["break_even_fee"], haircut=0.25)
        self.assertAlmostEqual(y["net_vs_hodl_usd"], 0.0, places=6)
        z = stress_test(0.4, y["reported_volume_required_usd"], 250_000, 5000,
                        7 * 24 * H, fee=x["break_even_fee"], haircut=0.25)
        self.assertAlmostEqual(z["net_vs_hodl_usd"], 0.0, places=6)

    def test_share_includes_your_own_deposit(self):
        x = stress_test(1.5, 1e6, 9000, 1000, 24 * H)
        self.assertAlmostEqual(x["share"], 0.1)   # C/(R+C), not C/R

    def test_bad_inputs_raise(self):
        for kw in (dict(r=0), dict(r=-1), dict(volume_usd=-1), dict(reserve_usd=0),
                   dict(capital=0), dict(haircut=0), dict(haircut=1.5), dict(fee=-0.1)):
            base = dict(r=2.0, volume_usd=1e6, reserve_usd=1e5, capital=1000,
                        window_seconds=24 * H)
            with self.assertRaises(ValueError):
                stress_test(**{**base, **kw})


class TurnoverFlags(unittest.TestCase):
    def test_thresholds_are_strict_and_labelled(self):
        self.assertEqual(turnover_flag(8.0), "ok")
        self.assertEqual(turnover_flag(8.01), "amber")
        self.assertEqual(turnover_flag(25.0), "amber")
        self.assertEqual(turnover_flag(25.01), "red")
        x = stress_test(1.1, 33_572_034, 96_097, 1000, 24 * H)  # HumidiFi probe
        self.assertAlmostEqual(x["turnover_per_day"], 349.4, delta=0.5)
        self.assertEqual(x["turnover_flag"], "red")
        self.assertTrue(x["turnover_flag_is_heuristic"])

    def test_per_day_normalisation_uses_actual_span(self):
        week = stress_test(1.1, 700_000, 100_000, 1000, 7 * 24 * H)
        self.assertAlmostEqual(week["turnover_window"], 7.0)
        self.assertAlmostEqual(week["turnover_per_day"], 1.0)
        self.assertEqual(week["turnover_flag"], "ok")


class OneSidedCosts(unittest.TestCase):
    def test_swap_loss_formula(self):
        # Q = R/2 = 50k; swapping 500 loses 500^2/50500
        self.assertAlmostEqual(one_sided_swap_loss(500, 100_000), 250_000 / 50_500)
        self.assertEqual(one_sided_swap_loss(0, 100_000), 0.0)

    def test_default_off_keeps_hook_clean(self):
        x = stress_test(2.8, 16e6, 158_221, 1000, 3 * H, fee=0.0025)
        self.assertEqual((x["entry_cost_usd"], x["exit_cost_usd"]), (0.0, 0.0))
        self.assertEqual(x["rent_due_usd"], x["il_usd"])
        self.assertAlmostEqual(x["net_vs_hodl_usd"], x["fees_usd"] - x["il_usd"])

    def test_on_adds_entry_and_exit_to_rent(self):
        off = stress_test(4.0, 1e6, 100_000, 1000, 24 * H, fee=0.0025)
        on = stress_test(4.0, 1e6, 100_000, 1000, 24 * H, fee=0.0025, one_sided=True)
        self.assertAlmostEqual(on["entry_cost_usd"], 500 ** 2 / 50_500)      # x=C/2
        self.assertAlmostEqual(on["exit_cost_usd"], 1000 ** 2 / 51_000)      # x=LP/2=1000
        self.assertAlmostEqual(on["rent_due_usd"],
                               on["il_usd"] + on["entry_cost_usd"] + on["exit_cost_usd"])
        self.assertGreater(on["break_even_fee"], off["break_even_fee"])
        self.assertAlmostEqual(on["net_vs_hodl_usd"], on["fees_usd"] - on["rent_due_usd"])
        self.assertAlmostEqual(on["net_vs_hodl_before_entry_exit_usd"],
                               on["fees_usd"] - on["il_usd"])

    def test_big_deposit_into_small_pool_hurts(self):
        x = stress_test(1.0, 1e6, 20_000, 10_000, 24 * H, one_sided=True)
        self.assertEqual(x["il_usd"], 0.0)
        self.assertAlmostEqual(x["entry_cost_usd"], 5000 ** 2 / 15_000)
        self.assertGreater(x["rent_due_usd"], 3000)   # price never moved, rent still due


def make_bars(n, bar_s, start=1_800_000_000, p0=2.0, p1=3.0, vol=1000.0):
    bars = []
    for i in range(n):
        o = p0 + (p1 - p0) * i / n
        c = p0 + (p1 - p0) * (i + 1) / n
        bars.append([start + i * bar_s, o, c, vol])
    return bars


class Windows(unittest.TestCase):
    def test_3h_from_15m_bars(self):
        w = select_window(make_bars(96, 900), "3h")
        self.assertTrue(w["available"])
        self.assertEqual(w["bars"], 12)
        self.assertEqual(w["span_seconds"], 3 * H)
        self.assertEqual(w["volume_usd"], 12_000)

    def test_endpoints_are_first_open_last_close(self):
        bars = make_bars(12, 900, p0=2.0, p1=5.0)
        w = select_window(bars, "3h")
        self.assertAlmostEqual(w["r"], 2.5)

    def test_young_pool_not_forced_into_30d(self):
        w = select_window(make_bars(48, H), "30d")     # two days of hourly bars
        self.assertFalse(w["available"])
        self.assertEqual(w["bars"], 48)
        self.assertAlmostEqual(w["coverage"], 2 / 30)
        self.assertIn("younger", w["reason"])

    def test_80_percent_rule_boundary(self):
        enough = select_window(make_bars(135, H), "7d")   # 135h >= 134.4h
        short = select_window(make_bars(134, H), "7d")
        self.assertTrue(enough["available"])
        self.assertFalse(short["available"])
        self.assertEqual(enough["span_seconds"], 135 * H)  # actual span reported

    def test_empty_and_bad_prices(self):
        self.assertFalse(select_window([], "24h")["available"])
        bars = make_bars(96, 900); bars[-1][2] = 0
        self.assertFalse(select_window(bars, "24h")["available"])
        with self.assertRaises(ValueError):
            select_window(bars, "1y")

    def test_analyse_pool_unavailable_window_is_honest(self):
        pool = {"id": "x", "name": "A / SOL", "dex": "d", "address": "a",
                "base": {"symbol": "A"}, "quote": {"symbol": "SOL"},
                "pair_key": "A/SOL", "reserve_usd": 50_000,
                "fee_percentage": None,
                "bars15": make_bars(12, 900), "bars1h": make_bars(3, H)}
        self.assertIsNone(analyse_pool(pool, 1000, "30d")["result"])
        ok = analyse_pool(pool, 1000, "3h", fee=0.0025)
        self.assertTrue(ok["window_detail"]["available"])
        self.assertIsNotNone(ok["result"]["break_even_fee_pct"])


    def test_drained_pool_refused_not_faked(self):
        pool = {"id": "x", "name": "A / SOL", "dex": "d", "address": "a",
                "base": {"symbol": "A"}, "quote": {"symbol": "SOL"},
                "pair_key": "A/SOL", "reserve_usd": 0.0058,
                "fee_percentage": None,
                "bars15": make_bars(12, 900), "bars1h": []}
        out = analyse_pool(pool, 1000, "3h", fee=0.0025)
        self.assertIsNone(out["result"])
        self.assertIn("drained", out["unusable"])


class ProbeCases(unittest.TestCase):
    """Real probe arithmetic, 2026-12-11 10:04-10:06Z."""

    def test_schro_3h(self):
        # +179.9% relative, $15,999,759 reported, reserve $158,221, $1k in
        x = stress_test(2.7989, 15_999_759, 158_221, 1000, 3 * H, fee=0.0025)
        self.assertAlmostEqual(x["hodl_usd"], 1899.44, delta=0.5)
        self.assertAlmostEqual(x["lp_no_fees_usd"], 1672.99, delta=0.5)
        self.assertAlmostEqual(x["il_usd"], 226.46, delta=0.5)
        self.assertAlmostEqual(x["break_even_fee_pct"], 0.2254, delta=0.001)
        self.assertAlmostEqual(x["fees_usd"], 251.22, delta=0.5)
        self.assertAlmostEqual(x["net_vs_hodl_usd"], 24.76, delta=0.5)
        self.assertEqual(x["turnover_flag"], "red")   # 101x in 3 hours
        cut = stress_test(2.7989, 15_999_759, 158_221, 1000, 3 * H, haircut=0.1)
        self.assertAlmostEqual(cut["break_even_fee_pct"], 2.254, delta=0.01)

    def test_orca_sol_usdc_7d(self):
        # -14.4%, $733,934,464 reported, reserve $14,149,798, $10k in
        x = stress_test(0.8557, 733_934_464, 14_149_798, 10_000, 7 * 24 * H, fee=0.0005)
        self.assertAlmostEqual(x["il_usd"], 28.10, delta=0.2)
        self.assertAlmostEqual(x["break_even_fee_pct"], 0.0054, delta=0.0002)
        self.assertAlmostEqual(x["fees_usd"], 259.16, delta=1.0)
        self.assertAlmostEqual(x["turnover_window"], 51.87, delta=0.05)
        self.assertEqual(x["turnover_flag"], "ok")    # 7.4x/day, under amber


class SnapshotShape(unittest.TestCase):
    """Skipped until docs/data.json exists; then it guards the UI schema."""

    def test_snapshot_if_present(self):
        f = Path(__file__).resolve().parent.parent / "docs" / "data.json"
        if not f.exists():
            self.skipTest("no snapshot yet")
        d = json.loads(f.read_text())
        for k in ("generated_at", "source", "calls", "notes", "pools"):
            self.assertIn(k, d)
        self.assertGreaterEqual(len(d["pools"]), 20)
        ids = set()
        for p in d["pools"]:
            for k in ("id", "address", "name", "dex", "base", "quote", "pair_key",
                      "reserve_usd", "volume_h24_usd", "tx_h24", "pool_created_at",
                      "fee_percentage", "bars15", "bars1h"):
                self.assertIn(k, p)
            self.assertNotIn(p["id"], ids); ids.add(p["id"])
            self.assertEqual(p["pair_key"],
                             "/".join(sorted([p["base"]["symbol"], p["quote"]["symbol"]])))
            for key in ("bars15", "bars1h"):
                ts = [b[0] for b in p[key]]
                self.assertEqual(ts, sorted(ts))
                self.assertTrue(all(len(b) == 4 and b[1] > 0 and b[2] > 0 and b[3] >= 0
                                    for b in p[key]))


if __name__ == "__main__":
    unittest.main()
