"""Example: Creating, joining, managing permissions, and closing an RTgCalls room."""

from __future__ import annotations

import asyncio

from rtgcalls import (
    MockTelegramAdapter,
    MockTransport,
    RoomPermission,
    RoomRole,
    RoomVisibility,
    RTgCalls,
)


async def main() -> None:
    calls = RTgCalls(MockTelegramAdapter(), transport=MockTransport())

    @calls.on_room_created
    async def on_created(_client: RTgCalls, room: object) -> None:
        print(f"Room created: {getattr(room, 'room_id', '')}")

    @calls.on_participant_joined
    async def on_joined(_client: RTgCalls, room_id: str, participant: object) -> None:
        print(f"{getattr(participant, 'participant_id', '')} joined room {room_id}")

    @calls.on_room_closed
    async def on_closed(_client: RTgCalls, room: object) -> None:
        print(f"Room closed: {getattr(room, 'room_id', '')}")

    await calls.start()
    try:
        room = await calls.create_room(
            owner_id="alice",
            visibility=RoomVisibility.PRIVATE,
            access_code="room-secret-123",
            max_participants=10,
        )
        await calls.join_room(room.room_id, participant_id="bob", access_code="room-secret-123")
        await calls.set_room_participant_role(
            room.room_id, "bob", RoomRole.MODERATOR, requester_id="alice"
        )
        await calls.grant_room_permission(
            room.room_id, "bob", RoomPermission.MANAGE_PARTICIPANTS, requester_id="alice"
        )
        await calls.leave_room(room.room_id, participant_id="bob")
        await calls.close_room(room.room_id, requester_id="alice")
    finally:
        await calls.stop()


if __name__ == "__main__":
    asyncio.run(main())
