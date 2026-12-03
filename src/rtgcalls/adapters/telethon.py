"""Telethon MTProto adapter for RTgCalls."""

from __future__ import annotations

import logging
import secrets
from typing import Any

from rtgcalls.adapters.base import (
    GroupCallInfo,
    ParticipantCallback,
    ParticipantInfo,
    TelegramAdapter,
)
from rtgcalls.exceptions import AdapterError, GroupCallNotFoundError

logger = logging.getLogger("rtgcalls.adapters.telethon")


class TelethonAdapter(TelegramAdapter):
    """Telegram group call signaling adapter for Telethon clients."""

    def __init__(self, client: Any) -> None:
        self._client = client
        self._started_by_us = False
        self._raw_handler: Any = None
        self._participant_callback: ParticipantCallback | None = None
        self._join_as_peers: dict[int, Any] = {}

    @property
    def name(self) -> str:
        return "telethon"

    async def start(self) -> None:
        is_conn_fn = getattr(self._client, "is_connected", None)
        is_conn = is_conn_fn() if callable(is_conn_fn) else False
        if not is_conn:
            await self._client.start()
            self._started_by_us = True
        self._install_raw_handler()

    async def stop(self) -> None:
        self._remove_raw_handler()
        is_conn_fn = getattr(self._client, "is_connected", None)
        is_conn = is_conn_fn() if callable(is_conn_fn) else False
        if self._started_by_us and is_conn:
            await self._client.disconnect()
            self._started_by_us = False

    async def is_healthy(self) -> bool:
        fn = getattr(self._client, "is_connected", None)
        return bool(fn()) if callable(fn) else False

    def _install_raw_handler(self) -> None:
        if self._raw_handler is not None:
            return
        try:
            from telethon import events
            from telethon.tl import types
        except ImportError:
            return

        async def _on_raw(event: Any) -> None:
            if self._participant_callback is None:
                return
            if isinstance(event, types.UpdateGroupCallParticipants):
                call_id = int(getattr(event.call, "id", 0))
                for p in getattr(event, "participants", ()):
                    peer = getattr(p, "peer", None)
                    peer_id = (
                        getattr(peer, "user_id", None)
                        or getattr(peer, "channel_id", None)
                        or getattr(peer, "chat_id", None)
                        or 0
                    )
                    await self._participant_callback(
                        ParticipantInfo(
                            chat_id=call_id,
                            peer_id=int(peer_id),
                            muted=bool(getattr(p, "muted", False)),
                            left=bool(getattr(p, "left", False)),
                            just_joined=bool(getattr(p, "just_joined", False)),
                            volume=int(getattr(p, "volume", 10000) or 10000) // 100,
                            video_joined=getattr(p, "video", None) is not None,
                        )
                    )

        self._raw_handler = _on_raw
        if hasattr(self._client, "add_event_handler"):
            self._client.add_event_handler(_on_raw, events.Raw())

    def _remove_raw_handler(self) -> None:
        if self._raw_handler is not None and hasattr(self._client, "remove_event_handler"):
            try:
                self._client.remove_event_handler(self._raw_handler)
            except Exception:
                logger.debug("Failed removing Telethon raw handler", exc_info=True)
        self._raw_handler = None

    async def get_group_call(self, chat_id: int) -> GroupCallInfo | None:
        from telethon.tl import functions, types

        peer = await self._client.get_input_entity(chat_id)
        if isinstance(peer, types.InputPeerChannel):
            full = await self._client(
                functions.channels.GetFullChannelRequest(channel=peer)
            )
        elif isinstance(peer, types.InputPeerChat):
            full = await self._client(
                functions.messages.GetFullChatRequest(chat_id=peer.chat_id)
            )
        else:
            raise AdapterError(
                f"Chat {chat_id} resolved to {type(peer).__name__}, which does not support group calls."
            )

        call = getattr(full.full_chat, "call", None)
        if call is None:
            return None
        return GroupCallInfo(
            chat_id=chat_id,
            call_id=int(call.id),
            access_hash=int(call.access_hash),
        )

    async def create_group_call(
        self, chat_id: int, *, title: str | None = None
    ) -> GroupCallInfo:
        from telethon.tl import functions, types

        peer = await self._client.get_input_entity(chat_id)
        updates = await self._client(
            functions.phone.CreateGroupCallRequest(
                peer=peer,
                random_id=secrets.randbelow(2**31 - 1) + 1,
                title=title,
            )
        )
        for upd in getattr(updates, "updates", ()):
            if isinstance(upd, types.UpdateGroupCall):
                return GroupCallInfo(
                    chat_id=chat_id,
                    call_id=int(upd.call.id),
                    access_hash=int(upd.call.access_hash),
                    title=getattr(upd.call, "title", title),
                )
        info = await self.get_group_call(chat_id)
        if info is None:
            raise GroupCallNotFoundError(f"Group call creation returned no call for chat_id={chat_id}.")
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
        from telethon.tl import functions, types

        join_as_peer = (
            await self._client.get_input_entity(join_as)
            if join_as is not None
            else types.InputPeerSelf()
        )
        self._join_as_peers[chat_id] = join_as_peer
        input_call = types.InputGroupCall(id=call.call_id, access_hash=call.access_hash)
        updates = await self._client(
            functions.phone.JoinGroupCallRequest(
                call=input_call,
                join_as=join_as_peer,
                params=types.DataJSON(data=params_json),
                muted=muted,
                video_stopped=video_stopped,
            )
        )
        connection_data: str | None = None
        should_unmute = False
        for upd in getattr(updates, "updates", ()):
            if isinstance(upd, types.UpdateGroupCallConnection):
                connection_data = str(upd.params.data)
            elif isinstance(upd, types.UpdateGroupCallParticipants) and not muted:
                for p in getattr(upd, "participants", ()):
                    if (
                        getattr(p, "is_self", False)
                        and getattr(p, "muted", False)
                        and getattr(p, "can_self_unmute", False)
                    ):
                        should_unmute = True

        if connection_data is None:
            raise AdapterError(
                "Telegram JoinGroupCall did not return UpdateGroupCallConnection transport parameters."
            )

        if should_unmute:
            await self._client(
                functions.phone.EditGroupCallParticipantRequest(
                    call=input_call,
                    participant=join_as_peer,
                    muted=False,
                )
            )
        return connection_data

    async def leave_group_call(
        self, chat_id: int, call: GroupCallInfo, *, source: int = 0
    ) -> None:
        from telethon.tl import functions, types

        self._join_as_peers.pop(chat_id, None)
        await self._client(
            functions.phone.LeaveGroupCallRequest(
                call=types.InputGroupCall(id=call.call_id, access_hash=call.access_hash),
                source=source,
            )
        )

    async def set_self_muted(
        self, chat_id: int, call: GroupCallInfo, *, muted: bool
    ) -> None:
        from telethon.tl import functions, types

        participant = self._join_as_peers.get(chat_id, types.InputPeerSelf())
        await self._client(
            functions.phone.EditGroupCallParticipantRequest(
                call=types.InputGroupCall(id=call.call_id, access_hash=call.access_hash),
                participant=participant,
                muted=muted,
            )
        )

    async def set_self_video_stopped(
        self, chat_id: int, call: GroupCallInfo, *, video_stopped: bool
    ) -> None:
        from telethon.tl import functions, types

        participant = self._join_as_peers.get(chat_id, types.InputPeerSelf())
        await self._client(
            functions.phone.EditGroupCallParticipantRequest(
                call=types.InputGroupCall(id=call.call_id, access_hash=call.access_hash),
                participant=participant,
                video_stopped=video_stopped,
            )
        )
