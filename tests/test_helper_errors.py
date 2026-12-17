"""T7: 429 detection reads the helper's status field, never a substring.

Run:  python3 -m unittest discover -s tests -v
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import refresh_snapshot as rs

HELPER = """import json, os, sys
mode = os.environ.get("HELPER_MODE", "ok")
if mode == "text429":
    print("HTTP 429 while fetching /x/429", file=sys.stderr)
    sys.exit(1)
if mode == "env429":
    print(json.dumps({"status": 429, "error": "rate limited"}))
    sys.exit(1)
if mode == "legacy429":
    print("HTTP/1.1 429 Too Many Requests", file=sys.stderr)
    sys.exit(1)
if mode == "legacy429nover":
    print("HTTP 429 Too Many Requests", file=sys.stderr)
    sys.exit(1)
if mode == "env500":
    print(json.dumps({"status": 500, "error": "boom"}))
    sys.exit(1)
print("{}")
"""


class TestHelper429(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.script = Path(self.tmp.name) / "helper.py"
        self.script.write_text(HELPER)
        os.environ["RENTDUE_CG_HELPER"] = str(self.script)

    def _client(self):
        return rs.Client("helper", 0, 10)

    def test_text_containing_429_is_api_error_not_rate_limited(self):
        os.environ["HELPER_MODE"] = "text429"
        with self.assertRaises(rs.ApiError) as ctx:
            self._client().get("networks/solana/pools/x")
        self.assertNotIsInstance(ctx.exception, rs.RateLimited)

    def test_envelope_status_429_is_rate_limited(self):
        os.environ["HELPER_MODE"] = "env429"
        with self.assertRaises(rs.RateLimited):
            self._client().get("networks/solana/pools/x")

    def test_legacy_status_line_429_is_rate_limited(self):
        # Old helper: text only, but a real HTTP status line (with version),
        # not an arbitrary "429" in a path/message.
        os.environ["HELPER_MODE"] = "legacy429"
        with self.assertRaises(rs.RateLimited):
            self._client().get("networks/solana/pools/x")

    def test_legacy_no_version_429_with_reason_is_rate_limited(self):
        os.environ["HELPER_MODE"] = "legacy429nover"
        with self.assertRaises(rs.RateLimited):
            self._client().get("networks/solana/pools/x")

    def test_envelope_status_500_is_api_error(self):
        os.environ["HELPER_MODE"] = "env500"
        with self.assertRaises(rs.ApiError):
            self._client().get("networks/solana/pools/x")

    def test_success_still_parses_json(self):
        os.environ["HELPER_MODE"] = "ok"
        self.assertEqual(self._client().get("networks/solana/pools/x"), {})


if __name__ == "__main__":
    unittest.main()
