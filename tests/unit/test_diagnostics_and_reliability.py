"""Unit tests for capabilities, diagnostics, repeated cleanup, and startup failure."""

from __future__ import annotations

import unittest

from rtgcalls import (
    MockTelegramAdapter,
    MockTransport,
    RTgCalls,
    UnsupportedMediaError,
    collect_diagnostics,
    get_capabilities,
    is_webrtc_available,
)
from rtgcalls.adapters.base import GroupCallInfo
from rtgcalls.utils.media_probe import validate_source


class _FailingStartAdapter(MockTelegramAdapter):
    async def start(self) -> None:
        raise RuntimeError("simulated network startup failure")


class _FailingJoinAdapter(MockTelegramAdapter):
    async def join_group_call(
        self,
        chat_id: int,
        call: GroupCallInfo,
        params_json: str,
        *,
        join_as: int | str | None = None,
        muted: bool = False,
        video_stopped: bool = True,
    ) -> str:
        raise RuntimeError("simulated join signaling failure")


class TestDiagnosticsAndReliability(unittest.IsolatedAsyncioTestCase):
    async def test_capabilities_and_diagnostics(self) -> None:
        from rtgcalls.version import __version__

        caps = get_capabilities()
        self.assertEqual(caps.version, __version__)
        self.assertEqual(caps.live_webrtc_transport_bundled, is_webrtc_available())

        calls = RTgCalls(MockTelegramAdapter(), transport=MockTransport())
        await calls.start()
        try:
            await calls.join_group_call(-10099)
            snap = collect_diagnostics(calls)
            payload = snap.to_dict()
            self.assertTrue(payload["started"])
            self.assertEqual(payload["active_calls"], [-10099])
            self.assertIn(-10099, payload["call_stats"])
        finally:
            await calls.stop()
            # Repeated stop() must be safe and idempotent
            await calls.stop()

    async def test_startup_and_join_failure_cleanup(self) -> None:
        failing_start = RTgCalls(_FailingStartAdapter(), transport=MockTransport())
        with self.assertRaises(RuntimeError):
            await failing_start.start()
        self.assertFalse(failing_start.is_started)

        transport = MockTransport()
        failing_join = RTgCalls(_FailingJoinAdapter(), transport=transport)
        await failing_join.start()
        try:
            with self.assertRaises(RuntimeError):
                await failing_join.join_group_call(-10088)
            # Transport session and active call map must be cleaned up on join failure
            self.assertEqual(failing_join.active_calls, ())
            self.assertEqual(transport.sessions, {})
        finally:
            await failing_join.stop()

    def test_windows_drive_letter_not_treated_as_url_scheme(self) -> None:
        with self.assertRaises(UnsupportedMediaError):
            validate_source(r"C:\nonexistent\audio.mp3")


if __name__ == "__main__":
    unittest.main()
