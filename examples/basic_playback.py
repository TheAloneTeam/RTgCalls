"""Basic playback example using RTgCalls."""

from __future__ import annotations

import asyncio
import os

from pyrogram import Client

from rtgcalls import RTgCalls


async def main() -> None:
    app = Client(
        "rtgcalls_session",
        api_id=int(os.environ["TG_API_ID"]),
        api_hash=os.environ["TG_API_HASH"],
    )
    calls = RTgCalls(app)

    @calls.on_playback_ended
    async def on_ended(_client: RTgCalls, chat_id: int) -> None:
        print(f"Playback ended in {chat_id}")

    chat_id = int(os.environ["TG_CHAT_ID"])
    source = os.environ.get("MEDIA_SOURCE", "song.mp3")

    await calls.start()
    try:
        await calls.join_group_call(chat_id)
        await calls.play(chat_id, source)
        await asyncio.sleep(5)
        await calls.pause(chat_id)
        await asyncio.sleep(2)
        await calls.resume(chat_id)
        await calls.set_volume(chat_id, 75)
        await asyncio.sleep(5)
        await calls.leave_call(chat_id)
    finally:
        await calls.stop()


if __name__ == "__main__":
    asyncio.run(main())
