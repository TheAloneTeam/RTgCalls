"""In-memory Room Management System and synchronized playback state for RTgCalls."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass, field
from enum import Enum

from rtgcalls.exceptions import (
    DuplicateParticipantError,
    InvalidArgumentError,
    RoomAlreadyExistsError,
    RoomAuthorizationError,
    RoomClosedError,
    RoomFullError,
    RoomNotFoundError,
)


class RoomVisibility(str, Enum):
    """Visibility of an RTgCalls room."""

    PUBLIC = "public"
    PRIVATE = "private"


class RoomState(str, Enum):
    """Lifecycle state of an RTgCalls room."""

    CREATED = "created"
    ACTIVE = "active"
    PAUSED = "paused"
    CLOSED = "closed"


class RoomRole(str, Enum):
    """Participant role within a room."""

    OWNER = "owner"
    MODERATOR = "moderator"
    LISTENER = "listener"


class RoomPermission(str, Enum):
    """Fine-grained room permissions."""

    PLAY = "play"
    CONTROL_PLAYBACK = "control_playback"
    MANAGE_PARTICIPANTS = "manage_participants"
    CLOSE_ROOM = "close_room"


ROLE_DEFAULT_PERMISSIONS: dict[RoomRole, frozenset[RoomPermission]] = {
    RoomRole.OWNER: frozenset(RoomPermission),
    RoomRole.MODERATOR: frozenset({RoomPermission.PLAY, RoomPermission.CONTROL_PLAYBACK}),
    RoomRole.LISTENER: frozenset(),
}


@dataclass
class PlaybackSyncState:
    """Monotonic-clock playback synchronization metadata for a room.

    Note: Synchronizing playback metadata does not transmit audio packets by itself;
    actual audio delivery requires an active MediaTransportProtocol session.
    """

    track_source: str | None = None
    is_playing: bool = False
    base_position_seconds: float = 0.0
    sync_monotonic: float = field(default_factory=time.monotonic)
    speed: float = 1.0

    def current_position_seconds(self, *, now: float | None = None) -> float:
        """Compute current playback position using monotonic elapsed time."""
        if not self.is_playing:
            return self.base_position_seconds
        ref = time.monotonic() if now is None else now
        elapsed = max(0.0, ref - self.sync_monotonic)
        return self.base_position_seconds + (elapsed * self.speed)

    def snapshot(self, *, now: float | None = None) -> dict[str, object]:
        """Return a serializable playback sync snapshot."""
        ref = time.monotonic() if now is None else now
        return {
            "track_source": self.track_source,
            "is_playing": self.is_playing,
            "position_seconds": round(self.current_position_seconds(now=ref), 3),
            "sync_timestamp": ref,
            "speed": self.speed,
        }


@dataclass
class RoomParticipant:
    """Tracks a single participant inside a room."""

    participant_id: str
    role: RoomRole = RoomRole.LISTENER
    permissions: frozenset[RoomPermission] = field(default_factory=frozenset)
    joined_at: float = field(default_factory=time.monotonic)
    connected: bool = True

    def has_permission(self, permission: RoomPermission) -> bool:
        return permission in self.permissions

    def to_dict(self) -> dict[str, object]:
        """Return a safe, serializable representation without credentials."""
        return {
            "participant_id": self.participant_id,
            "role": self.role.value,
            "permissions": sorted(p.value for p in self.permissions),
            "joined_at": self.joined_at,
            "connected": self.connected,
        }


@dataclass
class Room:
    """In-memory room model (single-process; not distributed across servers)."""

    room_id: str
    owner_id: str
    visibility: RoomVisibility = RoomVisibility.PUBLIC
    max_participants: int = 100
    state: RoomState = RoomState.CREATED
    chat_id: int | None = None
    created_at: float = field(default_factory=time.monotonic)
    participants: dict[str, RoomParticipant] = field(default_factory=dict)
    playback_sync: PlaybackSyncState = field(default_factory=PlaybackSyncState)
    storage_backend: str = "in-memory"
    _access_code_digest: str | None = field(default=None, repr=False)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    @property
    def participant_count(self) -> int:
        return len(self.participants)

    def to_dict(self) -> dict[str, object]:
        """Return safe room metadata (never exposes access codes or secrets)."""
        return {
            "room_id": self.room_id,
            "owner_id": self.owner_id,
            "visibility": self.visibility.value,
            "max_participants": self.max_participants,
            "state": self.state.value,
            "chat_id": self.chat_id,
            "participant_count": len(self.participants),
            "participants": {pid: p.to_dict() for pid, p in self.participants.items()},
            "playback_sync": self.playback_sync.snapshot(),
            "storage_backend": self.storage_backend,
        }


def _hash_access_code(access_code: str) -> str:
    return hashlib.sha256(access_code.encode("utf-8")).hexdigest()


class RoomManager:
    """Thread/async-safe in-memory room and participant manager."""

    def __init__(self) -> None:
        self._rooms: dict[str, Room] = {}
        self._global_lock = asyncio.Lock()

    @staticmethod
    def _validate_id(value: str, label: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise InvalidArgumentError(f"{label} must be a non-empty string.")
        return value.strip()

    async def create_room(
        self,
        owner_id: str = "default",
        *,
        room_id: str | None = None,
        visibility: RoomVisibility = RoomVisibility.PUBLIC,
        access_code: str | None = None,
        max_participants: int = 100,
        chat_id: int | None = None,
    ) -> Room:
        """Create a new room with a unique shareable `room_id`."""
        owner = self._validate_id(owner_id, "owner_id")
        if max_participants < 1:
            raise InvalidArgumentError("max_participants must be >= 1.")
        if visibility == RoomVisibility.PRIVATE and (access_code is None or not access_code.strip()):
            raise InvalidArgumentError("Private rooms require a non-empty access_code.")

        rid = self._validate_id(room_id, "room_id") if room_id is not None else secrets.token_urlsafe(8)
        digest = _hash_access_code(access_code) if access_code is not None else None

        async with self._global_lock:
            if rid in self._rooms:
                raise RoomAlreadyExistsError(f"Room {rid!r} already exists.")
            room = Room(
                room_id=rid,
                owner_id=owner,
                visibility=visibility,
                max_participants=max_participants,
                state=RoomState.CREATED,
                chat_id=chat_id,
                _access_code_digest=digest,
            )
            room.participants[owner] = RoomParticipant(
                participant_id=owner,
                role=RoomRole.OWNER,
                permissions=ROLE_DEFAULT_PERMISSIONS[RoomRole.OWNER],
            )
            self._rooms[rid] = room
            return room

    def get_room(self, room_id: str) -> Room:
        rid = self._validate_id(room_id, "room_id")
        room = self._rooms.get(rid)
        if room is None:
            raise RoomNotFoundError(f"Room {rid!r} not found.")
        return room

    def list_rooms(self, *, include_closed: bool = False) -> tuple[Room, ...]:
        if include_closed:
            return tuple(self._rooms.values())
        return tuple(r for r in self._rooms.values() if r.state != RoomState.CLOSED)

    async def join_room(
        self,
        room_id: str,
        participant_id: str = "default",
        *,
        access_code: str | None = None,
        role: RoomRole = RoomRole.LISTENER,
    ) -> RoomParticipant:
        """Join an existing room, enforcing capacity, duplicate-join, and access control."""
        room = self.get_room(room_id)
        pid = self._validate_id(participant_id, "participant_id")

        async with room._lock:
            if room.state == RoomState.CLOSED:
                raise RoomClosedError(f"Room {room.room_id!r} is closed.")
            if pid in room.participants:
                raise DuplicateParticipantError(
                    f"Participant {pid!r} is already in room {room.room_id!r}."
                )
            if len(room.participants) >= room.max_participants:
                raise RoomFullError(
                    f"Room {room.room_id!r} is full (max_participants={room.max_participants})."
                )
            if room._access_code_digest is not None:
                candidate = _hash_access_code(access_code) if access_code is not None else ""
                if not hmac.compare_digest(room._access_code_digest, candidate):
                    raise RoomAuthorizationError(
                        f"Invalid access_code for private room {room.room_id!r}."
                    )

            participant = RoomParticipant(
                participant_id=pid,
                role=role,
                permissions=ROLE_DEFAULT_PERMISSIONS[role],
            )
            room.participants[pid] = participant
            if room.state == RoomState.CREATED:
                room.state = RoomState.ACTIVE
            return participant

    async def leave_room(self, room_id: str, participant_id: str = "default") -> RoomParticipant:
        """Remove `participant_id` from `room_id`."""
        room = self.get_room(room_id)
        pid = self._validate_id(participant_id, "participant_id")

        async with room._lock:
            if room.state == RoomState.CLOSED:
                raise RoomClosedError(f"Room {room.room_id!r} is closed.")
            participant = room.participants.pop(pid, None)
            if participant is None:
                raise RoomNotFoundError(
                    f"Participant {pid!r} is not in room {room.room_id!r}."
                )
            participant.connected = False
            return participant

    async def mark_participant_disconnected(
        self,
        room_id: str,
        participant_id: str,
        *,
        remove: bool = True,
    ) -> RoomParticipant | None:
        """Handle graceful cleanup when a participant disconnects."""
        room = self.get_room(room_id)
        pid = self._validate_id(participant_id, "participant_id")

        async with room._lock:
            if room.state == RoomState.CLOSED:
                return None
            if remove:
                participant = room.participants.pop(pid, None)
                if participant is not None:
                    participant.connected = False
                return participant
            participant = room.participants.get(pid)
            if participant is not None:
                participant.connected = False
            return participant

    async def set_participant_role(
        self,
        room_id: str,
        participant_id: str,
        role: RoomRole,
        *,
        requester_id: str = "default",
    ) -> RoomParticipant:
        """Update a participant's role and default permissions (requires MANAGE_PARTICIPANTS)."""
        room = self.get_room(room_id)
        pid = self._validate_id(participant_id, "participant_id")
        req_id = self._validate_id(requester_id, "requester_id")

        async with room._lock:
            if room.state == RoomState.CLOSED:
                raise RoomClosedError(f"Room {room.room_id!r} is closed.")
            self._require_permission(room, req_id, RoomPermission.MANAGE_PARTICIPANTS)
            participant = room.participants.get(pid)
            if participant is None:
                raise RoomNotFoundError(
                    f"Participant {pid!r} is not in room {room.room_id!r}."
                )
            participant.role = role
            participant.permissions = ROLE_DEFAULT_PERMISSIONS[role]
            return participant

    async def grant_permission(
        self,
        room_id: str,
        participant_id: str,
        permission: RoomPermission,
        *,
        requester_id: str = "default",
    ) -> RoomParticipant:
        """Grant a specific permission to a participant."""
        room = self.get_room(room_id)
        pid = self._validate_id(participant_id, "participant_id")
        req_id = self._validate_id(requester_id, "requester_id")

        async with room._lock:
            if room.state == RoomState.CLOSED:
                raise RoomClosedError(f"Room {room.room_id!r} is closed.")
            self._require_permission(room, req_id, RoomPermission.MANAGE_PARTICIPANTS)
            participant = room.participants.get(pid)
            if participant is None:
                raise RoomNotFoundError(
                    f"Participant {pid!r} is not in room {room.room_id!r}."
                )
            participant.permissions = participant.permissions | {permission}
            return participant

    async def revoke_permission(
        self,
        room_id: str,
        participant_id: str,
        permission: RoomPermission,
        *,
        requester_id: str = "default",
    ) -> RoomParticipant:
        """Revoke a specific permission from a participant."""
        room = self.get_room(room_id)
        pid = self._validate_id(participant_id, "participant_id")
        req_id = self._validate_id(requester_id, "requester_id")

        async with room._lock:
            if room.state == RoomState.CLOSED:
                raise RoomClosedError(f"Room {room.room_id!r} is closed.")
            self._require_permission(room, req_id, RoomPermission.MANAGE_PARTICIPANTS)
            participant = room.participants.get(pid)
            if participant is None:
                raise RoomNotFoundError(
                    f"Participant {pid!r} is not in room {room.room_id!r}."
                )
            participant.permissions = participant.permissions - {permission}
            return participant

    @staticmethod
    def _require_permission(room: Room, requester_id: str, permission: RoomPermission) -> None:
        if requester_id == room.owner_id:
            return
        requester = room.participants.get(requester_id)
        if requester is None or not requester.has_permission(permission):
            raise RoomAuthorizationError(
                f"Participant {requester_id!r} lacks {permission.value} permission."
            )

    async def close_room(self, room_id: str, *, requester_id: str = "default") -> Room:
        """Close `room_id` (requires CLOSE_ROOM permission / owner)."""
        room = self.get_room(room_id)
        req_id = self._validate_id(requester_id, "requester_id")

        async with room._lock:
            self._require_permission(room, req_id, RoomPermission.CLOSE_ROOM)
            room.state = RoomState.CLOSED
            room.playback_sync.is_playing = False
            for p in room.participants.values():
                p.connected = False
            room.participants.clear()
            return room

    async def update_playback_sync(
        self,
        room_id: str,
        *,
        requester_id: str = "default",
        track_source: str | None = None,
        is_playing: bool = True,
        position_seconds: float = 0.0,
        speed: float = 1.0,
    ) -> PlaybackSyncState:
        """Update synchronized playback state for a room."""
        room = self.get_room(room_id)
        req_id = self._validate_id(requester_id, "requester_id")
        if position_seconds < 0:
            raise InvalidArgumentError("position_seconds must be >= 0.")
        if not 0.25 <= speed <= 4.0:
            raise InvalidArgumentError("speed must be between 0.25 and 4.0.")

        async with room._lock:
            if room.state == RoomState.CLOSED:
                raise RoomClosedError(f"Room {room.room_id!r} is closed.")
            self._require_permission(room, req_id, RoomPermission.CONTROL_PLAYBACK)
            room.playback_sync = PlaybackSyncState(
                track_source=track_source,
                is_playing=is_playing,
                base_position_seconds=float(position_seconds),
                sync_monotonic=time.monotonic(),
                speed=float(speed),
            )
            room.state = RoomState.ACTIVE if is_playing else RoomState.PAUSED
            return room.playback_sync

    async def pause_playback_sync(
        self,
        room_id: str,
        *,
        requester_id: str = "default",
    ) -> PlaybackSyncState:
        """Pause synchronized room playback while preserving exact monotonic position."""
        room = self.get_room(room_id)
        req_id = self._validate_id(requester_id, "requester_id")

        async with room._lock:
            if room.state == RoomState.CLOSED:
                raise RoomClosedError(f"Room {room.room_id!r} is closed.")
            self._require_permission(room, req_id, RoomPermission.CONTROL_PLAYBACK)
            now = time.monotonic()
            pos = room.playback_sync.current_position_seconds(now=now)
            room.playback_sync.base_position_seconds = pos
            room.playback_sync.sync_monotonic = now
            room.playback_sync.is_playing = False
            room.state = RoomState.PAUSED
            return room.playback_sync

    async def resume_playback_sync(
        self,
        room_id: str,
        *,
        requester_id: str = "default",
    ) -> PlaybackSyncState:
        """Resume synchronized room playback from the paused position."""
        room = self.get_room(room_id)
        req_id = self._validate_id(requester_id, "requester_id")

        async with room._lock:
            if room.state == RoomState.CLOSED:
                raise RoomClosedError(f"Room {room.room_id!r} is closed.")
            self._require_permission(room, req_id, RoomPermission.CONTROL_PLAYBACK)
            room.playback_sync.sync_monotonic = time.monotonic()
            room.playback_sync.is_playing = True
            room.state = RoomState.ACTIVE
            return room.playback_sync

    async def close_all(self) -> None:
        """Close all active rooms during shutdown."""
        async with self._global_lock:
            for room in self._rooms.values():
                room.state = RoomState.CLOSED
                room.playback_sync.is_playing = False
                room.participants.clear()
            self._rooms.clear()
