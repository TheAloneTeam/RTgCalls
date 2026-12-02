"""Media engine and transport abstractions for RTgCalls."""

from rtgcalls.engine.base import MediaEngineProtocol, MediaTransportProtocol, TransportSession
from rtgcalls.engine.native_engine import NativeMediaEngine, is_native_available
from rtgcalls.engine.python_engine import PythonMediaEngine
from rtgcalls.engine.transport import (
    ExternalWebRTCTransport,
    LoopbackTransport,
    MockTransport,
)


def create_media_engine(*, prefer_native: bool = True) -> MediaEngineProtocol:
    """Create the native RTgCore engine if available and preferred, else Python fallback."""
    if prefer_native and is_native_available():
        return NativeMediaEngine()
    return PythonMediaEngine()


__all__ = [
    "ExternalWebRTCTransport",
    "LoopbackTransport",
    "MediaEngineProtocol",
    "MediaTransportProtocol",
    "MockTransport",
    "NativeMediaEngine",
    "PythonMediaEngine",
    "TransportSession",
    "create_media_engine",
    "is_native_available",
]
