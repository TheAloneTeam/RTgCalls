"""Adapter factory and exports for RTgCalls."""

from __future__ import annotations

from typing import Any

from rtgcalls.adapters.base import (
    GroupCallInfo,
    ParticipantCallback,
    ParticipantInfo,
    TelegramAdapter,
)
from rtgcalls.adapters.mock import MockTelegramAdapter
from rtgcalls.adapters.pyrogram import PyrogramAdapter
from rtgcalls.adapters.telethon import TelethonAdapter
from rtgcalls.exceptions import UnsupportedClientError


def detect_adapter(client: Any) -> TelegramAdapter:
    """Detect the Telegram client type and return a matching adapter."""
    if isinstance(client, TelegramAdapter):
        return client

    module_name = type(client).__module__.lower()
    if module_name.startswith("pyrogram") or module_name.startswith("hydrogram"):
        return PyrogramAdapter(client)
    if module_name.startswith("telethon"):
        return TelethonAdapter(client)

    raise UnsupportedClientError(
        f"Unsupported Telegram client {type(client).__name__} (module {type(client).__module__!r}). "
        "Supported clients: Pyrogram, Telethon, or a custom TelegramAdapter."
    )


__all__ = [
    "GroupCallInfo",
    "MockTelegramAdapter",
    "ParticipantCallback",
    "ParticipantInfo",
    "PyrogramAdapter",
    "TelegramAdapter",
    "TelethonAdapter",
    "detect_adapter",
]
