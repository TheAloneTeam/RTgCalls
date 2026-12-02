"""RTgCalls: Asynchronous Telegram group voice chat & media streaming library."""

from rtgcalls.adapters import (
    GroupCallInfo,
    MockTelegramAdapter,
    ParticipantInfo,
    PyrogramAdapter,
    TelegramAdapter,
    TelethonAdapter,
)
from rtgcalls.capabilities import Capabilities, get_capabilities
from rtgcalls.client import RTgCalls
from rtgcalls.config import (
    AudioConfig,
    BufferConfig,
    ReconnectConfig,
    RTgCallsConfig,
    VideoConfig,
)
from rtgcalls.diagnostics import DiagnosticsSnapshot, collect_diagnostics
from rtgcalls.engine import (
    ExternalWebRTCTransport,
    LoopbackTransport,
    MediaEngineProtocol,
    MediaTransportProtocol,
    MockTransport,
    NativeMediaEngine,
    PythonMediaEngine,
    is_native_available,
)
from rtgcalls.enums import MediaBackend, TransportKind
from rtgcalls.events import EventType
from rtgcalls.exceptions import (
    AdapterError,
    CallAlreadyExistsError,
    CallNotFoundError,
    ClientNotStartedError,
    FFmpegNotFoundError,
    GroupCallNotFoundError,
    InvalidArgumentError,
    InvalidStateError,
    MediaError,
    NativeEngineError,
    RTgCallsError,
    SeekNotSupportedError,
    StreamError,
    TransportError,
    UnsupportedClientError,
    UnsupportedMediaError,
)
from rtgcalls.multi_account import MultiAccountRTgCalls
from rtgcalls.state import CallState
from rtgcalls.stream import MediaQueue, MediaTrack
from rtgcalls.version import __version__

__all__ = [
    "AdapterError",
    "AudioConfig",
    "BufferConfig",
    "CallAlreadyExistsError",
    "CallNotFoundError",
    "CallState",
    "Capabilities",
    "ClientNotStartedError",
    "DiagnosticsSnapshot",
    "EventType",
    "ExternalWebRTCTransport",
    "FFmpegNotFoundError",
    "GroupCallInfo",
    "GroupCallNotFoundError",
    "InvalidArgumentError",
    "InvalidStateError",
    "LoopbackTransport",
    "MediaBackend",
    "MediaEngineProtocol",
    "MediaError",
    "MediaQueue",
    "MediaTrack",
    "MediaTransportProtocol",
    "MockTelegramAdapter",
    "MockTransport",
    "MultiAccountRTgCalls",
    "NativeEngineError",
    "NativeMediaEngine",
    "ParticipantInfo",
    "PyrogramAdapter",
    "PythonMediaEngine",
    "RTgCalls",
    "RTgCallsConfig",
    "RTgCallsError",
    "ReconnectConfig",
    "SeekNotSupportedError",
    "StreamError",
    "TelegramAdapter",
    "TelethonAdapter",
    "TransportError",
    "TransportKind",
    "UnsupportedClientError",
    "UnsupportedMediaError",
    "VideoConfig",
    "__version__",
    "collect_diagnostics",
    "get_capabilities",
    "is_native_available",
]
