"""Public enumerations for RTgCalls."""

from __future__ import annotations

from enum import Enum

from rtgcalls.events import EventType
from rtgcalls.state import CallState


class MediaBackend(str, Enum):
    """Available media processing backends."""

    NATIVE = "native"
    PYTHON = "python"


class TransportKind(str, Enum):
    """Media transport types."""

    LOOPBACK = "loopback"
    EXTERNAL_WEBRTC = "external_webrtc"


__all__ = [
    "CallState",
    "EventType",
    "MediaBackend",
    "TransportKind",
]
