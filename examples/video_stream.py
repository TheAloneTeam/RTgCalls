"""Video streaming example for RTgCalls."""

from __future__ import annotations

import asyncio
import os

from pyrogram import Client

from rtgcalls import RTgCalls, RTgCallsConfig, VideoConfig


async def main() -> None:
    app = Client(
        "video_bot",
        api_id=int(os.environ["TG_API_ID"]),
        api_hash=os.environ["TG_API_HASH"],
    )
    config = RTgCallsConfig(video=VideoConfig(width=1280, height=720, fps=30))
    calls = RTgCalls(app, config=config)
    chat_id = int(os.environ["TG_CHAT_ID"])

    @calls.on_video_state_changed
    async def on_video(_calls: RTgCalls, cid: int, active: bool) -> None:
        print(f"Video active={active} in {cid}")

    await calls.start()
    try:
        await calls.join_group_call(chat_id, video_stopped=False)
        await calls.play(chat_id, os.environ.get("VIDEO_SOURCE", "video.mp4"), include_video=True)
        await asyncio.sleep(10)
        await calls.leave_call(chat_id)
    finally:
        await calls.stop()


if __name__ == "__main__":
    asyncio.run(main())
