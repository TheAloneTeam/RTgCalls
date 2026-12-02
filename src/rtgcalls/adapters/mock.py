"""In-memory mock Telegram adapter for unit and streaming tests."""

from __future__ import annotations

import json
import secrets

from rtgcalls.adapters.base import (
    GroupCallInfo,
    ParticipantCallback,
    ParticipantInfo,
    TelegramAdapter,
)
from rtgcalls.exceptions import GroupCallNotFoundError


class MockTelegramAdapter(TelegramAdapter):
    """Deterministic Telegram adapter for testing without Telegram credentials."""

    def __init__(self, *, auto_create_calls: bool = True) -> None:
        self.auto_create_calls = auto_create_calls
        self._connected = False
        self._calls: dict[int, GroupCallInfo] = {}
        self._joined: dict[int, dict[str, object]] = {}
        self._participant_callback: ParticipantCallback | None = None

    @property
    def name(self) -> str:
        return "mock"

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def joined_calls(self) -> dict[int, dict[str, object]]:
        return dict(self._joined)

    async def start(self) -> None:
        self._connected = True

    async def stop(self) -> None:
        self._connected = False
        self._joined.clear()

    async def is_healthy(self) -> bool:
        return self._connected

    async def get_group_call(self, chat_id: int) -> GroupCallInfo | None:
        return self._calls.get(chat_id)

    async def create_group_call(
        self, chat_id: int, *, title: str | None = None
    ) -> GroupCallInfo:
        info = GroupCallInfo(
            chat_id=chat_id,
            call_id=secrets.randbelow(10**9) + 1,
            access_hash=secrets.randbelow(10**12) + 1,
            title=title,
        )
        self._calls[chat_id] = info
        return info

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
        if chat_id not in self._calls:
            if not self.auto_create_calls:
                raise GroupCallNotFoundError(f"No group call exists for chat_id={chat_id}.")
            self._calls[chat_id] = call

        self._joined[chat_id] = {
            "call": call,
            "params": params_json,
            "join_as": join_as,
            "muted": muted,
            "video_stopped": video_stopped,
        }
        return json.dumps(
            {
                "transport": {
                    "ufrag": "mock_ufrag",
                    "pwd": "mock_pwd",
                    "fingerprints": [],
                    "candidates": [],
                }
            }
        )

    async def leave_group_call(
        self, chat_id: int, call: GroupCallInfo, *, source: int = 0
    ) -> None:
        self._joined.pop(chat_id, None)

    async def set_self_muted(
        self, chat_id: int, call: GroupCallInfo, *, muted: bool
    ) -> None:
        if chat_id in self._joined:
            self._joined[chat_id]["muted"] = muted

    async def set_self_video_stopped(
        self, chat_id: int, call: GroupCallInfo, *, video_stopped: bool
    ) -> None:
        if chat_id in self._joined:
            self._joined[chat_id]["video_stopped"] = video_stopped

    async def emit_mock_participant_update(self, info: ParticipantInfo) -> None:
        """Helper for tests to simulate a Telegram participant update."""
        if self._participant_callback is not None:
            await self._participant_callback(info)
