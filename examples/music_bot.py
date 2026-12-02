"""Music queue example with RTgCalls."""

from __future__ import annotations

import asyncio
import os

from pyrogram import Client

from rtgcalls import RTgCalls


async def main() -> None:
    app = Client(
        "music_bot",
        api_id=int(os.environ["TG_API_ID"]),
        api_hash=os.environ["TG_API_HASH"],
    )
    calls = RTgCalls(app)
    chat_id = int(os.environ["TG_CHAT_ID"])
    finished = asyncio.Event()

    @calls.on_playback_ended
    async def on_ended(_calls: RTgCalls, cid: int) -> None:
        if cid == chat_id and not calls.get_queue(cid):
            finished.set()

    await calls.start()
    try:
        await calls.join_group_call(chat_id)
        await calls.play(chat_id, "track1.mp3")
        await calls.enqueue(chat_id, "track2.mp3")
        await finished.wait()
        await calls.leave_call(chat_id)
    finally:
        await calls.stop()


if __name__ == "__main__":
    asyncio.run(main())
