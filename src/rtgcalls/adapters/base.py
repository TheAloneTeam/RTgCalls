"""Base abstractions for Telegram client adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class GroupCallInfo:
    """Identifies a Telegram group call."""

    chat_id: int
    call_id: int
    access_hash: int
    title: str | None = None


@dataclass(frozen=True)
class ParticipantInfo:
    """Represents a participant state update in a group call."""

    chat_id: int
    peer_id: int
    muted: bool = False
    left: bool = False
    just_joined: bool = False
    volume: int = 100
    video_joined: bool = False


ParticipantCallback = Callable[[ParticipantInfo], Awaitable[None]]


class TelegramAdapter(ABC):
    """Abstract adapter isolating Telegram MTProto client library details."""

    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @abstractmethod
    async def start(self) -> None:
        """Ensure the underlying Telegram client is connected and ready."""

    @abstractmethod
    async def stop(self) -> None:
        """Disconnect or clean up adapter-owned handlers."""

    @abstractmethod
    async def is_healthy(self) -> bool:
        """Return True if the underlying Telegram session is connected."""

    @abstractmethod
    async def get_group_call(self, chat_id: int) -> GroupCallInfo | None:
        """Fetch active group call metadata for `chat_id`, or None if none exists."""

    @abstractmethod
    async def create_group_call(
        self, chat_id: int, *, title: str | None = None
    ) -> GroupCallInfo:
        """Create a new group call in `chat_id`."""

    @abstractmethod
    async def join_group_call(
        self,
        chat_id: int,
        call: GroupCallInfo,
        params_json: str,
        *,
        join_as: int | str | None = None,
        muted: bool = False,
        video_stopped: bool = True,
    ) -> str:
        """Send JoinGroupCall signaling and return remote WebRTC DataJSON string."""

    @abstractmethod
    async def leave_group_call(
        self, chat_id: int, call: GroupCallInfo, *, source: int = 0
    ) -> None:
        """Leave the active group call."""

    @abstractmethod
    async def set_self_muted(
        self, chat_id: int, call: GroupCallInfo, *, muted: bool
    ) -> None:
        """Mute or unmute the local participant in the group call."""

    async def set_self_video_stopped(
        self, chat_id: int, call: GroupCallInfo, *, video_stopped: bool
    ) -> None:
        """Toggle the local participant's video_stopped flag in the group call."""
        return None

    def set_participant_callback(self, callback: ParticipantCallback | None) -> None:
        """Register an optional callback for participant updates."""
        self._participant_callback = callback
