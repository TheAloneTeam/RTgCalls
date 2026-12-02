"""Unit tests for the RTgCalls Room Management System and synchronized playback state."""

from __future__ import annotations

import asyncio
import unittest

from rtgcalls import (
    ClientNotStartedError,
    DuplicateParticipantError,
    InvalidArgumentError,
    MockTelegramAdapter,
    MockTransport,
    RoomAuthorizationError,
    RoomClosedError,
    RoomFullError,
    RoomNotFoundError,
    RoomPermission,
    RoomRole,
    RoomState,
    RoomVisibility,
    RTgCalls,
)


class TestRoomManagement(unittest.IsolatedAsyncioTestCase):
    async def test_room_lifecycle_and_events(self) -> None:
        calls = RTgCalls(MockTelegramAdapter(), transport=MockTransport())
        with self.assertRaises(ClientNotStartedError):
            await calls.create_room()

        events: list[tuple[str, object]] = []

        @calls.on_room_created
        async def on_created(_client: RTgCalls, room: object) -> None:
            events.append(("created", getattr(room, "room_id", None)))

        @calls.on_participant_joined
        async def on_joined(_client: RTgCalls, room_id: str, participant: object) -> None:
            events.append(("joined", (room_id, getattr(participant, "participant_id", None))))

        @calls.on_participant_left
        async def on_left(_client: RTgCalls, room_id: str, participant: object) -> None:
            events.append(("left", (room_id, getattr(participant, "participant_id", None))))

        @calls.on_room_state_changed
        async def on_state(_client: RTgCalls, room: object, state: RoomState) -> None:
            events.append(("state", (getattr(room, "room_id", None), state)))

        @calls.on_room_closed
        async def on_closed(_client: RTgCalls, room: object) -> None:
            events.append(("closed", getattr(room, "room_id", None)))

        await calls.start()
        try:
            room = await calls.create_room(owner_id="alice", max_participants=5)
            self.assertTrue(room.room_id)
            self.assertEqual(room.owner_id, "alice")
            self.assertEqual(room.state, RoomState.CREATED)
            self.assertEqual(room.storage_backend, "in-memory")

            # Safe metadata never leaks access code digest
            meta = room.to_dict()
            self.assertNotIn("_access_code_digest", meta)
            self.assertEqual(meta["participant_count"], 1)

            p_bob = await calls.join_room(room.room_id, participant_id="bob")
            self.assertEqual(p_bob.role, RoomRole.LISTENER)
            self.assertEqual(room.state, RoomState.ACTIVE)

            await calls.leave_room(room.room_id, participant_id="bob")
            self.assertNotIn("bob", room.participants)

            await calls.close_room(room.room_id, requester_id="alice")
            self.assertEqual(room.state, RoomState.CLOSED)
            self.assertEqual(room.participant_count, 0)

            with self.assertRaises(RoomClosedError):
                await calls.join_room(room.room_id, participant_id="charlie")
            with self.assertRaises(RoomClosedError):
                await calls.leave_room(room.room_id, participant_id="bob")

            event_names = [name for name, _ in events]
            self.assertIn("created", event_names)
            self.assertIn("joined", event_names)
            self.assertIn("left", event_names)
            self.assertIn("state", event_names)
            self.assertIn("closed", event_names)
        finally:
            await calls.stop()

    async def test_private_room_access_capacity_and_duplicates(self) -> None:
        calls = RTgCalls(MockTelegramAdapter(), transport=MockTransport())
        await calls.start()
        try:
            with self.assertRaises(InvalidArgumentError):
                await calls.create_room(visibility=RoomVisibility.PRIVATE)

            room = await calls.create_room(
                owner_id="owner",
                room_id="vip-room",
                visibility=RoomVisibility.PRIVATE,
                access_code="secret-42",
                max_participants=2,
            )

            with self.assertRaises(RoomAuthorizationError):
                await calls.join_room("vip-room", participant_id="eve", access_code="wrong")

            await calls.join_room("vip-room", participant_id="bob", access_code="secret-42")

            with self.assertRaises(DuplicateParticipantError):
                await calls.join_room("vip-room", participant_id="bob", access_code="secret-42")

            with self.assertRaises(RoomFullError):
                await calls.join_room("vip-room", participant_id="dave", access_code="secret-42")

            with self.assertRaises(RoomNotFoundError):
                calls.get_room("does-not-exist")
            self.assertEqual(len(calls.list_rooms()), 1)
            self.assertEqual(room.room_id, "vip-room")
        finally:
            await calls.stop()

    async def test_permissions_and_owner_only_actions(self) -> None:
        calls = RTgCalls(MockTelegramAdapter(), transport=MockTransport())
        await calls.start()
        try:
            room = await calls.create_room(owner_id="alice")
            await calls.join_room(room.room_id, participant_id="bob")

            # Listener cannot close room or control playback
            with self.assertRaises(RoomAuthorizationError):
                await calls.close_room(room.room_id, requester_id="bob")
            with self.assertRaises(RoomAuthorizationError):
                await calls.sync_room_playback(
                    room.room_id, requester_id="bob", track_source="song.mp3"
                )

            # Promote bob to moderator
            bob = await calls.set_room_participant_role(
                room.room_id, "bob", RoomRole.MODERATOR, requester_id="alice"
            )
            self.assertTrue(bob.has_permission(RoomPermission.CONTROL_PLAYBACK))
            self.assertFalse(bob.has_permission(RoomPermission.CLOSE_ROOM))

            # Grant and revoke specific permission
            await calls.grant_room_permission(
                room.room_id, "bob", RoomPermission.MANAGE_PARTICIPANTS, requester_id="alice"
            )
            self.assertTrue(bob.has_permission(RoomPermission.MANAGE_PARTICIPANTS))
            await calls.revoke_room_permission(
                room.room_id, "bob", RoomPermission.MANAGE_PARTICIPANTS, requester_id="alice"
            )
            self.assertFalse(bob.has_permission(RoomPermission.MANAGE_PARTICIPANTS))
        finally:
            await calls.stop()

    async def test_synchronized_music_playback_and_late_joiner(self) -> None:
        calls = RTgCalls(MockTelegramAdapter(), transport=MockTransport())
        track_changes: list[str | None] = []

        @calls.on_track_changed
        async def on_track(_client: RTgCalls, _room_id: str, sync_state: object) -> None:
            track_changes.append(getattr(sync_state, "track_source", None))

        await calls.start()
        try:
            room = await calls.create_room(owner_id="dj")
            sync = await calls.sync_room_playback(
                room.room_id,
                requester_id="dj",
                track_source="https://example.com/track.mp3",
                is_playing=True,
                position_seconds=10.0,
                speed=1.0,
            )
            self.assertEqual(track_changes, ["https://example.com/track.mp3"])
            await asyncio.sleep(0.05)

            late_snapshot = calls.get_room_playback_sync(room.room_id)
            self.assertTrue(late_snapshot["is_playing"])
            self.assertGreater(float(late_snapshot["position_seconds"]), 10.0)

            paused = await calls.pause_room_playback(room.room_id, requester_id="dj")
            self.assertFalse(paused.is_playing)
            paused_pos = paused.current_position_seconds()
            await asyncio.sleep(0.03)
            self.assertAlmostEqual(paused.current_position_seconds(), paused_pos, places=4)

            resumed = await calls.resume_room_playback(room.room_id, requester_id="dj")
            self.assertTrue(resumed.is_playing)
            self.assertEqual(sync.track_source, "https://example.com/track.mp3")
        finally:
            await calls.stop()

    async def test_concurrent_joins_respect_capacity(self) -> None:
        calls = RTgCalls(MockTelegramAdapter(), transport=MockTransport())
        await calls.start()
        try:
            room = await calls.create_room(owner_id="owner", max_participants=4)
            results = await asyncio.gather(
                *[calls.join_room(room.room_id, participant_id=f"user-{i}") for i in range(6)],
                return_exceptions=True,
            )
            successes = [r for r in results if not isinstance(r, Exception)]
            full_errors = [r for r in results if isinstance(r, RoomFullError)]
            self.assertEqual(len(successes), 3)  # owner + 3 = max_participants 4
            self.assertEqual(len(full_errors), 3)
        finally:
            await calls.stop()


if __name__ == "__main__":
    unittest.main()
