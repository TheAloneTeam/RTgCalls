"""Compatibility tests for Pyrogram and Telethon adapters."""

from __future__ import annotations

import unittest

from rtgcalls import (
    MockTelegramAdapter,
    PyrogramAdapter,
    TelethonAdapter,
    UnsupportedClientError,
)
from rtgcalls.adapters import detect_adapter
from rtgcalls.adapters.base import GroupCallInfo


class _FakePyrogramClient:
    __module__ = "pyrogram.client"

    def __init__(self) -> None:
        self.is_connected = True
        self.invoked: list[object] = []

    async def resolve_peer(self, chat_id: int) -> object:
        from pyrogram.raw import types

        return types.InputPeerChannel(channel_id=abs(chat_id), access_hash=999)

    async def invoke(self, query: object) -> object:
        from pyrogram.raw import functions, types

        self.invoked.append(query)
        if isinstance(query, functions.channels.GetFullChannel):
            return types.messages.ChatFull(
                full_chat=types.ChannelFull(
                    id=query.channel.channel_id,
                    about="",
                    read_inbox_max_id=0,
                    read_outbox_max_id=0,
                    unread_count=0,
                    chat_photo=types.PhotoEmpty(id=0),
                    notify_settings=types.PeerNotifySettings(),
                    pts=1,
                    bot_info=[],
                    call=types.InputGroupCall(id=4242, access_hash=777),
                ),
                chats=[],
                users=[],
            )
        if isinstance(query, functions.phone.JoinGroupCall):
            return types.Updates(
                updates=[
                    types.UpdateGroupCallConnection(
                        params=types.DataJSON(data='{"ufrag":"pg","pwd":"ok"}')
                    )
                ],
                users=[],
                chats=[],
                date=0,
                seq=0,
            )
        return types.Updates(updates=[], users=[], chats=[], date=0, seq=0)


class _FakeTelethonClient:
    __module__ = "telethon.client.telegramclient"

    def __init__(self) -> None:
        self.called: list[object] = []

    def is_connected(self) -> bool:
        return True

    async def get_input_entity(self, chat_id: int) -> object:
        from telethon.tl import types

        return types.InputPeerChannel(channel_id=abs(chat_id), access_hash=888)

    async def __call__(self, request: object) -> object:
        from telethon.tl import functions, types

        self.called.append(request)
        if isinstance(request, functions.channels.GetFullChannelRequest):
            return types.messages.ChatFull(
                full_chat=types.ChannelFull(
                    id=request.channel.channel_id,
                    about="",
                    read_inbox_max_id=0,
                    read_outbox_max_id=0,
                    unread_count=0,
                    chat_photo=types.PhotoEmpty(id=0),
                    notify_settings=types.PeerNotifySettings(),
                    pts=1,
                    bot_info=[],
                    call=types.InputGroupCall(id=5151, access_hash=333),
                ),
                chats=[],
                users=[],
            )
        if isinstance(request, functions.phone.JoinGroupCallRequest):
            return types.Updates(
                updates=[
                    types.UpdateGroupCallConnection(
                        params=types.DataJSON(data='{"ufrag":"tl","pwd":"ok"}'),
                        presentation=False,
                    )
                ],
                users=[],
                chats=[],
                date=0,
                seq=0,
            )
        return types.Updates(updates=[], users=[], chats=[], date=0, seq=0)


class TestAdapterCompatibility(unittest.IsolatedAsyncioTestCase):
    def test_detect_adapter(self) -> None:
        self.assertIsInstance(detect_adapter(MockTelegramAdapter()), MockTelegramAdapter)
        self.assertIsInstance(detect_adapter(_FakePyrogramClient()), PyrogramAdapter)
        self.assertIsInstance(detect_adapter(_FakeTelethonClient()), TelethonAdapter)
        with self.assertRaises(UnsupportedClientError):
            detect_adapter(object())

    async def test_pyrogram_adapter_signaling(self) -> None:
        client = _FakePyrogramClient()
        adapter = PyrogramAdapter(client)
        await adapter.start()
        call = await adapter.get_group_call(-10012345)
        self.assertEqual(call, GroupCallInfo(chat_id=-10012345, call_id=4242, access_hash=777))
        assert call is not None
        answer = await adapter.join_group_call(-10012345, call, '{"ufrag":"local"}')
        self.assertIn('"ufrag":"pg"', answer)
        await adapter.leave_group_call(-10012345, call)
        await adapter.stop()

    async def test_telethon_adapter_signaling(self) -> None:
        client = _FakeTelethonClient()
        adapter = TelethonAdapter(client)
        await adapter.start()
        call = await adapter.get_group_call(-10054321)
        self.assertEqual(call, GroupCallInfo(chat_id=-10054321, call_id=5151, access_hash=333))
        assert call is not None
        answer = await adapter.join_group_call(-10054321, call, '{"ufrag":"local"}')
        self.assertIn('"ufrag":"tl"', answer)
        await adapter.leave_group_call(-10054321, call)
        await adapter.stop()


if __name__ == "__main__":
    unittest.main()
