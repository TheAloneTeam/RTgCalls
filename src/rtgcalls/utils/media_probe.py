"""Media source validation and FFprobe inspection."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from rtgcalls.exceptions import FFmpegNotFoundError, InvalidArgumentError, UnsupportedMediaError

_ALLOWED_SCHEMES = {"http", "https", "rtmp", "rtmps", "rtsp", "udp", "tcp", "file"}
_REMOTE_SCHEMES = {"http", "https", "rtmp", "rtmps", "rtsp", "udp", "tcp"}


@dataclass(frozen=True)
class MediaInfo:
    """Metadata discovered for a media source."""

    source: str
    is_remote: bool
    is_seekable: bool
    has_audio: bool
    has_video: bool
    duration_seconds: float | None = None
    audio_codec: str | None = None
    video_codec: str | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None


def is_remote_source(source: str) -> bool:
    parsed = urlparse(source)
    return parsed.scheme.lower() in _REMOTE_SCHEMES


def validate_source(source: str) -> str:
    """Validate that `source` is a non-empty local path or supported stream URL."""
    if not isinstance(source, str) or not source.strip():
        raise InvalidArgumentError("Media source must be a non-empty string.")
    cleaned = source.strip()
    parsed = urlparse(cleaned)
    scheme = parsed.scheme.lower()
    # Treat single-letter schemes (e.g. "C:\path\file.mp3") as Windows local paths, not URL schemes.
    is_windows_drive = len(scheme) == 1 and scheme.isalpha()
    if scheme and not is_windows_drive:
        if scheme not in _ALLOWED_SCHEMES:
            raise InvalidArgumentError(f"Unsupported media URL scheme: {scheme!r}.")
        if scheme == "file":
            local_path = Path(parsed.path)
            if not local_path.is_file():
                raise UnsupportedMediaError(f"Local media file not found: {local_path}")
        elif not parsed.netloc and scheme in {"http", "https", "rtmp", "rtmps", "rtsp"}:
            raise InvalidArgumentError(f"Invalid media URL (missing host): {cleaned!r}")
        return cleaned

    local_path = Path(cleaned)
    if not local_path.is_file():
        raise UnsupportedMediaError(f"Local media file not found: {cleaned}")
    return str(local_path)


def _parse_fps(rate_str: str | None) -> float | None:
    if not rate_str or rate_str == "0/0":
        return None
    if "/" in rate_str:
        num_s, den_s = rate_str.split("/", 1)
        try:
            num = float(num_s)
            den = float(den_s)
            return num / den if den > 0 else None
        except ValueError:
            return None
    try:
        val = float(rate_str)
        return val if val > 0 else None
    except ValueError:
        return None


async def probe_media(
    source: str,
    *,
    ffprobe_path: str = "ffprobe",
    timeout: float = 10.0,
) -> MediaInfo:
    """Probe a media file or URL using ffprobe without downloading the whole file."""
    validated = validate_source(source)
    remote = is_remote_source(validated)

    cmd = [
        ffprobe_path,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        validated,
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as exc:
        raise FFmpegNotFoundError(
            f"ffprobe binary {ffprobe_path!r} not found. Install FFmpeg to probe media."
        ) from exc

    try:
        stdout_bytes, stderr_bytes = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError as exc:
        proc.kill()
        await proc.wait()
        raise UnsupportedMediaError(
            f"Timed out probing media source {validated!r} after {timeout}s."
        ) from exc

    if proc.returncode != 0:
        err = stderr_bytes.decode("utf-8", errors="replace").strip()
        raise UnsupportedMediaError(f"ffprobe failed for {validated!r}: {err or 'unknown error'}")

    try:
        payload = json.loads(stdout_bytes.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise UnsupportedMediaError(f"ffprobe returned invalid JSON for {validated!r}") from exc

    streams = payload.get("streams", [])
    fmt = payload.get("format", {})

    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)

    duration: float | None = None
    if fmt.get("duration") is not None:
        try:
            duration = float(fmt["duration"])
        except (TypeError, ValueError):
            duration = None

    is_seekable = (not remote) or (duration is not None and duration > 0)

    return MediaInfo(
        source=validated,
        is_remote=remote,
        is_seekable=is_seekable,
        has_audio=audio_stream is not None,
        has_video=video_stream is not None,
        duration_seconds=duration,
        audio_codec=audio_stream.get("codec_name") if audio_stream else None,
        video_codec=video_stream.get("codec_name") if video_stream else None,
        width=int(video_stream["width"]) if video_stream and video_stream.get("width") else None,
        height=int(video_stream["height"]) if video_stream and video_stream.get("height") else None,
        fps=_parse_fps(video_stream.get("r_frame_rate")) if video_stream else None,
    )
