"""Multi-chat concurrent call example using MockTelegramAdapter + MockTransport."""

from __future__ import annotations

import asyncio

from rtgcalls import MockTelegramAdapter, MockTransport, RTgCalls, collect_diagnostics


async def main() -> None:
    calls = RTgCalls(MockTelegramAdapter(), transport=MockTransport())
    await calls.start()
    try:
        await asyncio.gather(
            calls.join_group_call(-1001),
            calls.join_group_call(-1002),
            calls.join_group_call(-1003),
        )
        print("Diagnostics:", collect_diagnostics(calls).to_dict())
    finally:
        await calls.stop()


if __name__ == "__main__":
    asyncio.run(main())
