"""T2: keyless pacing sits at the sibling collectors' cadence, under the published limits.

Run:  python3 -m unittest discover -s tests -v
"""

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_refresh():
    spec = importlib.util.spec_from_file_location(
        "refresh_snapshot", ROOT / "scripts" / "refresh_snapshot.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestKeylessPacing(unittest.TestCase):
    def test_default_keyless_delay_is_safe_and_sibling_aligned(self):
        rs = load_refresh()
        # 13s: attic's cadence; >2x the swagger's ~10 calls/min floor (6s);
        # nope's 16s is the more conservative sibling.
        self.assertEqual(rs.KEYLESS_DELAY_SECONDS, 13.0)
        self.assertGreaterEqual(rs.KEYLESS_DELAY_SECONDS, 13.0)
        self.assertLessEqual(rs.KEYLESS_DELAY_SECONDS, 16.0)

    def test_client_carries_the_delay(self):
        rs = load_refresh()
        client = rs.Client("keyless", rs.KEYLESS_DELAY_SECONDS, 10)
        self.assertEqual(client.delay, 13.0)

    def test_override_still_wins(self):
        rs = load_refresh()
        client = rs.Client("keyless", 1.0, 10)
        self.assertEqual(client.delay, 1.0)


if __name__ == "__main__":
    unittest.main()
