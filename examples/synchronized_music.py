"""Example: Synchronized music room playback metadata using monotonic clock."""

from __future__ import annotations

import asyncio

from rtgcalls import MockTelegramAdapter, MockTransport, RTgCalls


async def main() -> None:
    calls = RTgCalls(MockTelegramAdapter(), transport=MockTransport())

    @calls.on_track_changed
    async def on_track_changed(_client: RTgCalls, room_id: str, sync_state: object) -> None:
        print(f"Room {room_id} track changed: {getattr(sync_state, 'track_source', None)}")

    await calls.start()
    try:
        room = await calls.create_room(owner_id="dj_alice")
        await calls.join_room(room.room_id, participant_id="listener_bob")

        await calls.sync_room_playback(
            room.room_id,
            requester_id="dj_alice",
            track_source="https://example.com/audio.mp3",
            is_playing=True,
            position_seconds=0.0,
            speed=1.0,
        )
        await asyncio.sleep(0.2)

        snapshot = calls.get_room_playback_sync(room.room_id)
        print("Late-joiner playback snapshot:", snapshot)

        await calls.pause_room_playback(room.room_id, requester_id="dj_alice")
        await calls.resume_room_playback(room.room_id, requester_id="dj_alice")
        await calls.close_room(room.room_id, requester_id="dj_alice")
    finally:
        await calls.stop()


if __name__ == "__main__":
    asyncio.run(main())
