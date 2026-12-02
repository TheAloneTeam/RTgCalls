"""Wrapper for the compiled RTgCore C++17 native extension (`rtgcalls._rtgcore`)."""

from __future__ import annotations

import importlib
from typing import Any

from rtgcalls.exceptions import NativeEngineError

_native_mod: Any | None
try:
    _native_mod = importlib.import_module("rtgcalls._rtgcore")
except ImportError:  # pragma: no cover - exercised when built without C++ extension
    _native_mod = None


def is_native_available() -> bool:
    """Return True if the compiled C++17 `rtgcalls._rtgcore` extension is importable."""
    return _native_mod is not None


class NativeMediaEngine:
    """Delegates PCM16 processing and native buffers to the compiled RTgCore C++17 extension."""

    def __init__(self) -> None:
        if _native_mod is None:
            raise NativeEngineError(
                "RTgCore native extension (_rtgcore) is not compiled/available. "
                "Install with a C++17 compiler or use PythonMediaEngine."
            )
        self._mod: Any = _native_mod

    @property
    def backend_name(self) -> str:
        return "native"

    @property
    def version(self) -> str:
        return str(self._mod.version())

    def scale_pcm_volume(self, pcm_bytes: bytes, volume_percent: int) -> bytes:
        return bytes(self._mod.scale_pcm16_volume(pcm_bytes, int(volume_percent)))

    def mix_pcm(self, pcm_a: bytes, pcm_b: bytes) -> bytes:
        return bytes(self._mod.mix_pcm16(pcm_a, pcm_b))

    def compute_rms(self, pcm_bytes: bytes) -> float:
        return float(self._mod.compute_rms_level(pcm_bytes))

    def create_ring_buffer(self, capacity: int) -> Any:
        return self._mod.RingBuffer(capacity)

    def create_video_buffer(self, max_frames: int) -> Any:
        return self._mod.VideoFrameBuffer(max_frames)
