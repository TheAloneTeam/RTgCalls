# Room Management & Synchronized Playback

RTgCalls includes an in-memory **Room Management System** (`rtgcalls.rooms`) integrated directly into `RTgCalls`.

> **Storage Scope:** Rooms are stored **in-memory** within a single Python process (`Room.storage_backend == "in-memory"`). They are **not** persisted to a database or shared across multiple application servers.

## Room Lifecycle & API

```python
from rtgcalls import MockTelegramAdapter, MockTransport, RTgCalls, RoomVisibility

calls = RTgCalls(MockTelegramAdapter(), transport=MockTransport())
await calls.start()

room = await calls.create_room(
    owner_id="alice",
    visibility=RoomVisibility.PRIVATE,
    access_code="secret-code",
    max_participants=25,
)
await calls.join_room(room.room_id, participant_id="bob", access_code="secret-code")
await calls.leave_room(room.room_id, participant_id="bob")
await calls.close_room(room.room_id, requester_id="alice")
await calls.stop()
```

### Identifiers Kept Separate
- `room_id`: Shareable RTgCalls room identifier (generated via `secrets.token_urlsafe(8)` unless provided).
- `chat_id`: Optional Telegram chat ID (`int | None`) associated with the room.
- `call_id`: Telegram group-call ID from `GroupCallInfo` (never confused with `room_id`).
- `participant_id`: Application-level participant identifier.

## Roles & Permissions

- `RoomRole.OWNER`: `PLAY`, `CONTROL_PLAYBACK`, `MANAGE_PARTICIPANTS`, `CLOSE_ROOM`
- `RoomRole.MODERATOR`: `PLAY`, `CONTROL_PLAYBACK`
- `RoomRole.LISTENER`: No administrative or playback-control permissions by default

Use `set_room_participant_role()`, `grant_room_permission()`, and `revoke_room_permission()` (authorized by `MANAGE_PARTICIPANTS` or room owner).

## Synchronized Music Playback State

`PlaybackSyncState` tracks:
- `track_source`
- `is_playing`
- `base_position_seconds`
- `sync_monotonic` (via `time.monotonic()`)
- `speed`

Use `sync_room_playback()`, `pause_room_playback()`, `resume_room_playback()`, and `get_room_playback_sync()` for late joiners.

> **Important:** Synchronizing playback metadata does not transmit audio packets by itself. Actual audio delivery requires an active `MediaTransportProtocol` session (such as `LoopbackTransport` for local verification or a WebRTC backend bound to `MediaTransportProtocol`).

## Room Events

- `@calls.on_room_created` -> `(client, room)`
- `@calls.on_participant_joined` -> `(client, room_id, participant)`
- `@calls.on_participant_left` -> `(client, room_id, participant)`
- `@calls.on_room_state_changed` -> `(client, room, state)`
- `@calls.on_room_closed` -> `(client, room)`
- `@calls.on_track_changed` -> `(client, room_id, track_or_sync_state)`
