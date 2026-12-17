"""T5: select_window must not pass a window with an internal data gap.

Run:  python3 -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rentdue import select_window

BAR = 900  # 24h window uses 15-minute bars


def series(start, hours, gap_hours=0.0):
    bars, t, end = [], start, start + hours * 3600
    while t < end:
        bars.append([t, 1.0, 1.0, 100.0])
        t += BAR + int(gap_hours * 3600)
    return bars


class TestSelectWindowGap(unittest.TestCase):
    def test_internal_gap_makes_window_unavailable(self):
        t0 = 1_700_000_000
        bars = series(t0, 2) + series(t0 + 4 * 3600, 20)  # 2h gap in the middle
        w = select_window(bars, "24h")
        self.assertFalse(w["available"])
        self.assertIn("gapped", w["reason"])
        self.assertGreaterEqual(w["max_gap_seconds"], 3 * BAR)

    def test_small_gap_under_threshold_still_available(self):
        t0 = 1_700_000_000
        # 30m gap < 3x the 15m bar (45m): the window is still usable.
        bars = series(t0, 23) + series(t0 + 23 * 3600 + 30 * 60, 1)
        w = select_window(bars, "24h")
        self.assertTrue(w["available"])

    def test_contiguous_window_available(self):
        t0 = 1_700_000_000
        w = select_window(series(t0, 24), "24h")
        self.assertTrue(w["available"])


if __name__ == "__main__":
    unittest.main()
