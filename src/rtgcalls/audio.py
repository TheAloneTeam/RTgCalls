"""Bounded FFmpeg audio decoding pipeline for RTgCalls."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections import deque

from rtgcalls.config import AudioConfig, BufferConfig
from rtgcalls.exceptions import (
    FFmpegNotFoundError,
    InvalidArgumentError,
    StreamError,
)
from rtgcalls.utils.media_probe import is_remote_source, validate_source

logger = logging.getLogger("rtgcalls.audio")


def build_atempo_filter(speed: float) -> str:
    """Build an FFmpeg atempo filter chain for speeds in [0.25, 4.0]."""
    if not 0.25 <= speed <= 4.0:
        raise InvalidArgumentError(f"Playback speed must be between 0.25 and 4.0, got {speed}.")
    filters: list[str] = []
    remaining = speed
    while remaining > 2.0:
        filters.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5:
        filters.append("atempo=0.5")
        remaining /= 0.5
    filters.append(f"atempo={remaining:.4f}")
    return ",".join(filters)


class AudioStream:
    """Streams decoded 16-bit PCM frames from FFmpeg through a bounded queue."""

    def __init__(
        self,
        source: str,
        audio_config: AudioConfig,
        buffer_config: BufferConfig,
        *,
        ffmpeg_path: str = "ffmpeg",
    ) -> None:
        self.source = validate_source(source)
        self.audio_config = audio_config
        self.buffer_config = buffer_config
        self.ffmpeg_path = ffmpeg_path

        self._queue: asyncio.Queue[bytes | Exception | None] = asyncio.Queue(
            maxsize=buffer_config.max_audio_frames
        )
        self._process: asyncio.subprocess.Process | None = None
        self._reader_task: asyncio.Task[None] | None = None
        self._stderr_task: asyncio.Task[None] | None = None
        self._stderr_lines: deque[str] = deque(maxlen=25)
        self._running = False
        self._stopping = False
        self._paused_event = asyncio.Event()
        self._paused_event.set()
        self._frames_read = 0
        self._seek_seconds = 0.0
        self._speed = 1.0

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def frames_read(self) -> int:
        return self._frames_read

    @property
    def position_seconds(self) -> float:
        """Estimated current playback position in seconds."""
        return self._seek_seconds + (
            self._frames_read * self.audio_config.frame_duration_ms / 1000.0 * self._speed
        )

    def _build_command(self, *, seek_seconds: float, speed: float) -> list[str]:
        cmd = [self.ffmpeg_path, "-hide_banner", "-loglevel", "error"]
        if is_remote_source(self.source) and self.source.startswith(("http://", "https://")):
            cmd.extend(["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5"])
        elif self.source.startswith("rtsp://"):
            cmd.extend(["-rtsp_transport", "tcp"])
        if seek_seconds > 0:
            cmd.extend(["-ss", f"{seek_seconds:.3f}"])
        cmd.extend(["-i", self.source, "-vn"])
        if abs(speed - 1.0) > 1e-4:
            cmd.extend(["-af", build_atempo_filter(speed)])
        cmd.extend(
            [
                "-f",
                "s16le",
                "-acodec",
                "pcm_s16le",
                "-ar",
                str(self.audio_config.sample_rate),
                "-ac",
                str(self.audio_config.channels),
                "pipe:1",
            ]
        )
        return cmd

    async def start(self, *, seek_seconds: float = 0.0, speed: float = 1.0) -> None:
        """Start the FFmpeg audio decoder subprocess."""
        if seek_seconds < 0:
            raise InvalidArgumentError(f"seek_seconds must be >= 0, got {seek_seconds}.")
        if not 0.25 <= speed <= 4.0:
            raise InvalidArgumentError(f"speed must be between 0.25 and 4.0, got {speed}.")
        if self._running:
            await self.stop()

        self._seek_seconds = seek_seconds
        self._speed = speed
        self._frames_read = 0
        self._stopping = False
        self._stderr_lines.clear()
        self._paused_event.set()
        self._drain_queue()

        cmd = self._build_command(seek_seconds=seek_seconds, speed=speed)
        try:
            self._process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError as exc:
            raise FFmpegNotFoundError(
                f"FFmpeg binary {self.ffmpeg_path!r} not found. Install FFmpeg to stream audio."
            ) from exc

        self._running = True
        self._stderr_task = asyncio.create_task(self._read_stderr(), name="rtgcalls-audio-stderr")
        self._reader_task = asyncio.create_task(self._read_loop(), name="rtgcalls-audio-reader")

    async def pause(self) -> None:
        self._paused_event.clear()

    async def resume(self) -> None:
        self._paused_event.set()

    async def read_frame(self) -> bytes | None:
        """Read one PCM frame. Returns None on EOF or raises StreamError on failure."""
        while True:
            await self._paused_event.wait()
            try:
                item = await asyncio.wait_for(
                    self._queue.get(),
                    timeout=self.buffer_config.read_timeout_seconds,
                )
                break
            except asyncio.TimeoutError:
                if not self._paused_event.is_set() and not self._stopping:
                    continue
                raise
        if item is None:
            return None
        if isinstance(item, Exception):
            raise item
        self._frames_read += 1
        return item

    async def stop(self) -> None:
        """Stop FFmpeg and cancel reader tasks cleanly."""
        self._stopping = True
        self._running = False
        self._paused_event.set()

        if self._process is not None and self._process.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                self._process.terminate()
            try:
                await asyncio.wait_for(self._process.wait(), timeout=2.0)
            except asyncio.TimeoutError:
                with contextlib.suppress(ProcessLookupError):
                    self._process.kill()
                with contextlib.suppress(Exception):
                    await self._process.wait()

        for task in (self._reader_task, self._stderr_task):
            if task is not None and not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task

        self._reader_task = None
        self._stderr_task = None
        self._process = None
        self._drain_queue()

    def _drain_queue(self) -> None:
        while not self._queue.empty():
            with contextlib.suppress(asyncio.QueueEmpty):
                self._queue.get_nowait()

    async def _read_stderr(self) -> None:
        assert self._process is not None and self._process.stderr is not None
        try:
            while True:
                line = await self._process.stderr.readline()
                if not line:
                    break
                decoded = line.decode("utf-8", errors="replace").strip()
                if decoded:
                    self._stderr_lines.append(decoded)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.debug("Error reading FFmpeg stderr", exc_info=True)

    async def _read_loop(self) -> None:
        assert self._process is not None and self._process.stdout is not None
        frame_bytes = self.audio_config.bytes_per_frame
        try:
            while not self._stopping:
                await self._paused_event.wait()
                try:
                    chunk = await self._process.stdout.readexactly(frame_bytes)
                except asyncio.IncompleteReadError as exc:
                    if exc.partial:
                        padded = exc.partial + b"\x00" * (frame_bytes - len(exc.partial))
                        await self._queue.put(padded)
                    break
                await self._queue.put(chunk)

            rc = await self._process.wait()
            if self._stderr_task is not None:
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await self._stderr_task

            if not self._stopping and rc != 0:
                detail = " | ".join(self._stderr_lines) or f"FFmpeg exited with status {rc}"
                await self._queue.put(StreamError(f"Audio stream error: {detail}"))
            else:
                await self._queue.put(None)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if not self._stopping:
                await self._queue.put(StreamError(f"Audio reader failure: {exc}"))
        finally:
            self._running = False
