"""Network HTTP/HTTPS audio stream example."""

from __future__ import annotations

import asyncio
import os

from pyrogram import Client

from rtgcalls import RTgCalls


async def main() -> None:
    app = Client(
        "stream_bot",
        api_id=int(os.environ["TG_API_ID"]),
        api_hash=os.environ["TG_API_HASH"],
    )
    calls = RTgCalls(app)
    chat_id = int(os.environ["TG_CHAT_ID"])
    stream_url = os.environ["STREAM_URL"]

    await calls.start()
    try:
        await calls.join_group_call(chat_id)
        await calls.play(chat_id, stream_url)
        await asyncio.sleep(10)
        await calls.leave_call(chat_id)
    finally:
        await calls.stop()


if __name__ == "__main__":
    asyncio.run(main())
