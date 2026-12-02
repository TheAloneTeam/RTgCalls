"""Error handling example for RTgCalls."""

from __future__ import annotations

import asyncio

from rtgcalls import (
    InvalidStateError,
    MockTelegramAdapter,
    MockTransport,
    RTgCalls,
    UnsupportedMediaError,
)


async def main() -> None:
    calls = RTgCalls(MockTelegramAdapter(), transport=MockTransport())
    await calls.start()
    try:
        await calls.join_group_call(-100111)
        try:
            await calls.pause(-100111)
        except InvalidStateError as exc:
            print(f"Caught expected state error: {exc} (state={exc.current_state})")

        try:
            await calls.play(-100111, "/nonexistent/audio.mp3")
        except UnsupportedMediaError as exc:
            print(f"Caught expected media error: {exc}")
    finally:
        await calls.stop()


if __name__ == "__main__":
    asyncio.run(main())
