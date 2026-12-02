"""Unit tests for event dispatching, API validation, and secret redaction."""

from __future__ import annotations

import unittest

from rtgcalls import (
    CallNotFoundError,
    CallState,
    ClientNotStartedError,
    InvalidArgumentError,
    InvalidStateError,
    MockTelegramAdapter,
    MockTransport,
    RTgCalls,
)
from rtgcalls.events import EventDispatcher, EventType
from rtgcalls.utils.logging import redact_secrets


class TestEventsAndValidation(unittest.IsolatedAsyncioTestCase):
    async def test_event_dispatcher_sync_async_and_exception_isolation(self) -> None:
        dispatcher = EventDispatcher()
        seen: list[str] = []

        @dispatcher.on(EventType.CALL_JOINED)
        async def async_handler(chat_id: int) -> None:
            seen.append(f"async:{chat_id}")

        @dispatcher.on(EventType.CALL_JOINED)
        def sync_handler(chat_id: int) -> None:
            seen.append(f"sync:{chat_id}")

        @dispatcher.on(EventType.CALL_JOINED)
        async def failing_handler(_chat_id: int) -> None:
            raise RuntimeError("boom in user handler")

        self.assertEqual(dispatcher.listener_count(EventType.CALL_JOINED), 3)
        await dispatcher.emit(EventType.CALL_JOINED, -100123)
        self.assertEqual(seen, ["async:-100123", "sync:-100123"])

        self.assertTrue(dispatcher.off(EventType.CALL_JOINED, sync_handler))
        self.assertEqual(dispatcher.listener_count(EventType.CALL_JOINED), 2)

    async def test_api_validation_and_state_guards(self) -> None:
        adapter = MockTelegramAdapter()
        calls = RTgCalls(adapter, transport=MockTransport())

        with self.assertRaises(ClientNotStartedError):
            await calls.join_group_call(-1001)

        await calls.start()
        try:
            with self.assertRaises(InvalidArgumentError):
                await calls.join_group_call(0)

            with self.assertRaises(CallNotFoundError):
                await calls.pause(-1001)

            await calls.join_group_call(-1001)
            self.assertEqual(calls.get_state(-1001), CallState.JOINED)

            with self.assertRaises(InvalidStateError):
                await calls.pause(-1001)

            with self.assertRaises(InvalidStateError):
                await calls.resume(-1001)

            with self.assertRaises(InvalidArgumentError):
                await calls.set_volume(-1001, 999)

            with self.assertRaises(InvalidArgumentError):
                await calls.seek(-1001, -5.0)

            await calls.mute(-1001)
            await calls.unmute(-1001)

            with self.assertRaises(CallNotFoundError):
                await calls.play(-1002, "https://example.com/audio.mp3", auto_join=False)
        finally:
            await calls.stop()

    def test_secret_redaction(self) -> None:
        msg = "bot123456:ABCdefGHIjklMNOpqrSTUvwxYZ1234 api_hash=0123456789abcdef0123456789abcdef"
        redacted = redact_secrets(msg)
        self.assertNotIn("ABCdefGHIjklMNOpqrSTUvwxYZ1234", redacted)
        self.assertNotIn("0123456789abcdef0123456789abcdef", redacted)
        self.assertIn("[REDACTED_BOT_TOKEN]", redacted)
        self.assertIn("[REDACTED_API_HASH]", redacted)


if __name__ == "__main__":
    unittest.main()
