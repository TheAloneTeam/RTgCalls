"""Runtime capability detection for RTgCalls."""

from __future__ import annotations

import importlib.util
import platform
import shutil
import sys
from dataclasses import dataclass

from rtgcalls.engine.native_engine import is_native_available
from rtgcalls.engine.webrtc_transport import is_webrtc_available
from rtgcalls.version import __version__


@dataclass(frozen=True)
class Capabilities:
    """Reports genuinely available runtime features in the current environment."""

    version: str
    python_version: str
    platform: str
    native_engine_available: bool
    ffmpeg_available: bool
    ffprobe_available: bool
    pyrogram_installed: bool
    telethon_installed: bool
    hydrogram_installed: bool
    live_webrtc_transport_bundled: bool = False


def get_capabilities(
    *,
    ffmpeg_path: str = "ffmpeg",
    ffprobe_path: str = "ffprobe",
) -> Capabilities:
    """Inspect the current environment and return a `Capabilities` snapshot."""
    return Capabilities(
        version=__version__,
        python_version=f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        platform=platform.platform(),
        native_engine_available=is_native_available(),
        ffmpeg_available=shutil.which(ffmpeg_path) is not None,
        ffprobe_available=shutil.which(ffprobe_path) is not None,
        pyrogram_installed=importlib.util.find_spec("pyrogram") is not None,
        telethon_installed=importlib.util.find_spec("telethon") is not None,
        hydrogram_installed=importlib.util.find_spec("hydrogram") is not None,
        live_webrtc_transport_bundled=is_webrtc_available(),
    )
