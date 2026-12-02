"""Integration tests requiring real Telegram credentials (opt-in only)."""

from __future__ import annotations

import os
import unittest


@unittest.skipUnless(
    os.environ.get("RTGCALLS_RUN_LIVE_TESTS") == "1",
    "Set RTGCALLS_RUN_LIVE_TESTS=1 with valid Telegram session credentials to run live tests.",
)
class TestTelegramLiveIntegration(unittest.TestCase):
    def test_live_placeholder_requires_credentials(self) -> None:
        api_id = os.environ.get("TG_API_ID")
        api_hash = os.environ.get("TG_API_HASH")
        self.assertTrue(api_id and api_hash, "TG_API_ID and TG_API_HASH must be set.")


if __name__ == "__main__":
    unittest.main()
