"""Pyrogram MTProto adapter for RTgCalls."""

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

logger = logging.getLogger("rtgcalls.adapters.pyrogram")


class PyrogramAdapter(TelegramAdapter):
    """Telegram group call signaling adapter for Pyrogram clients."""

    def __init__(self, client: Any) -> None:
        self._client = client
        self._started_by_us = False
        self._handler: Any = None
        self._participant_callback: ParticipantCallback | None = None
        self._join_as_peers: dict[int, Any] = {}

    @property
    def name(self) -> str:
        return "pyrogram"

    async def start(self) -> None:
        if not getattr(self._client, "is_connected", False):
            await self._client.start()
            self._started_by_us = True
        self._install_raw_handler()

    async def stop(self) -> None:
        self._remove_raw_handler()
        if self._started_by_us and getattr(self._client, "is_connected", False):
            await self._client.stop()
            self._started_by_us = False

    async def is_healthy(self) -> bool:
        return bool(getattr(self._client, "is_connected", False))

    def _install_raw_handler(self) -> None:
        if self._handler is not None:
            return
        try:
            from pyrogram.handlers import RawUpdateHandler
        except ImportError:
            return

        async def _on_raw_update(_client: Any, update: Any, _users: Any, _chats: Any) -> None:
            if self._participant_callback is None:
                return
            await self._handle_raw_update(update)

        self._handler = RawUpdateHandler(_on_raw_update)
        if hasattr(self._client, "add_handler"):
            self._client.add_handler(self._handler, group=-1)

    def _remove_raw_handler(self) -> None:
        if self._handler is not None and hasattr(self._client, "remove_handler"):
            try:
                self._client.remove_handler(self._handler, group=-1)
            except Exception:
                logger.debug("Failed removing Pyrogram raw handler", exc_info=True)
        self._handler = None

    async def _handle_raw_update(self, update: Any) -> None:
        from pyrogram.raw import types

        if isinstance(update, types.UpdateGroupCallParticipants) and self._participant_callback:
            call_id = getattr(update.call, "id", 0)
            for p in getattr(update, "participants", ()):
                peer_id = self._extract_peer_id(getattr(p, "peer", None))
                info = ParticipantInfo(
                    chat_id=call_id,
                    peer_id=peer_id,
                    muted=bool(getattr(p, "muted", False)),
                    left=bool(getattr(p, "left", False)),
                    just_joined=bool(getattr(p, "just_joined", False)),
                    volume=int(getattr(p, "volume", 10000) or 10000) // 100,
                    video_joined=getattr(p, "video", None) is not None,
                )
                await self._participant_callback(info)

    @staticmethod
    def _extract_peer_id(peer: Any) -> int:
        if peer is None:
            return 0
        for attr in ("user_id", "channel_id", "chat_id"):
            val = getattr(peer, attr, None)
            if val is not None:
                return int(val)
        return 0

    async def get_group_call(self, chat_id: int) -> GroupCallInfo | None:
        from pyrogram.raw import functions, types

        peer = await self._client.resolve_peer(chat_id)
        if isinstance(peer, types.InputPeerChannel):
            full = await self._client.invoke(
                functions.channels.GetFullChannel(
                    channel=types.InputChannel(
                        channel_id=peer.channel_id,
                        access_hash=peer.access_hash,
                    )
                )
            )
        elif isinstance(peer, types.InputPeerChat):
            full = await self._client.invoke(
                functions.messages.GetFullChat(chat_id=peer.chat_id)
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
        from pyrogram.raw import functions, types

        peer = await self._client.resolve_peer(chat_id)
        updates = await self._client.invoke(
            functions.phone.CreateGroupCall(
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
        from pyrogram.raw import functions, types

        join_as_peer = (
            await self._client.resolve_peer(join_as)
            if join_as is not None
            else types.InputPeerSelf()
        )
        self._join_as_peers[chat_id] = join_as_peer
        input_call = types.InputGroupCall(id=call.call_id, access_hash=call.access_hash)
        updates = await self._client.invoke(
            functions.phone.JoinGroupCall(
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
            await self._client.invoke(
                functions.phone.EditGroupCallParticipant(
                    call=input_call,
                    participant=join_as_peer,
                    muted=False,
                )
            )
        return connection_data

    async def leave_group_call(
        self, chat_id: int, call: GroupCallInfo, *, source: int = 0
    ) -> None:
        from pyrogram.raw import functions, types

        self._join_as_peers.pop(chat_id, None)
        await self._client.invoke(
            functions.phone.LeaveGroupCall(
                call=types.InputGroupCall(id=call.call_id, access_hash=call.access_hash),
                source=source,
            )
        )

    async def set_self_muted(
        self, chat_id: int, call: GroupCallInfo, *, muted: bool
    ) -> None:
        from pyrogram.raw import functions, types

        participant = self._join_as_peers.get(chat_id, types.InputPeerSelf())
        await self._client.invoke(
            functions.phone.EditGroupCallParticipant(
                call=types.InputGroupCall(id=call.call_id, access_hash=call.access_hash),
                participant=participant,
                muted=muted,
            )
        )

    async def set_self_video_stopped(
        self, chat_id: int, call: GroupCallInfo, *, video_stopped: bool
    ) -> None:
        from pyrogram.raw import functions, types

        participant = self._join_as_peers.get(chat_id, types.InputPeerSelf())
        await self._client.invoke(
            functions.phone.EditGroupCallParticipant(
                call=types.InputGroupCall(id=call.call_id, access_hash=call.access_hash),
                participant=participant,
                video_stopped=video_stopped,
            )
        )
