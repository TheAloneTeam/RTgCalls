"""Event handler registration example for RTgCalls."""

from __future__ import annotations

import asyncio

from rtgcalls import MockTelegramAdapter, MockTransport, RTgCalls


async def main() -> None:
    calls = RTgCalls(MockTelegramAdapter(), transport=MockTransport())

    @calls.on_call_joined
    async def on_joined(_calls: RTgCalls, chat_id: int) -> None:
        print(f"Joined group call in {chat_id}")

    @calls.on_call_left
    async def on_left(_calls: RTgCalls, chat_id: int) -> None:
        print(f"Left group call in {chat_id}")

    @calls.on_stream_error
    async def on_error(_calls: RTgCalls, chat_id: int, exc: Exception) -> None:
        print(f"Stream error in {chat_id}: {exc}")

    await calls.start()
    await calls.join_group_call(-100123456)
    await calls.leave_call(-100123456)
    await calls.stop()


if __name__ == "__main__":
    asyncio.run(main())
