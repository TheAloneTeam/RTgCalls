"""Stream controller, track queue, and A/V frame pacing for RTgCalls."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from rtgcalls.audio import AudioStream
from rtgcalls.config import AudioConfig, BufferConfig, VideoConfig
from rtgcalls.engine.base import MediaEngineProtocol, MediaTransportProtocol
from rtgcalls.exceptions import InvalidArgumentError, StreamError
from rtgcalls.video import VideoStream

logger = logging.getLogger("rtgcalls.stream")


@dataclass(frozen=True)
class MediaTrack:
    """Represents a queued or active audio/video track."""

    source: str
    audio_config: AudioConfig
    video_config: VideoConfig | None = None
    volume: int = 100
    speed: float = 1.0
    seek_seconds: float = 0.0
    include_video: bool = False


class MediaQueue:
    """Bounded FIFO track queue per call."""

    def __init__(self, max_size: int = 100) -> None:
        if max_size < 1:
            raise InvalidArgumentError("max_size must be >= 1.")
        self._max_size = max_size
        self._items: deque[MediaTrack] = deque(maxlen=max_size)

    def enqueue(self, track: MediaTrack) -> int:
        if len(self._items) >= self._max_size:
            raise InvalidArgumentError(f"Media queue is full (max_size={self._max_size}).")
        self._items.append(track)
        return len(self._items)

    def pop_next(self) -> MediaTrack | None:
        if not self._items:
            return None
        return self._items.popleft()

    def clear(self) -> None:
        self._items.clear()

    @property
    def items(self) -> tuple[MediaTrack, ...]:
        return tuple(self._items)

    @property
    def is_empty(self) -> bool:
        return len(self._items) == 0

    def __len__(self) -> int:
        return len(self._items)


class CallStreamController:
    """Coordinates audio/video FFmpeg streams, engine processing, and transport pacing."""

    def __init__(
        self,
        chat_id: int,
        engine: MediaEngineProtocol,
        transport: MediaTransportProtocol,
        buffer_config: BufferConfig,
        *,
        ffmpeg_path: str = "ffmpeg",
        on_track_ended: Callable[[int, MediaTrack], Awaitable[None]] | None = None,
        on_stream_error: Callable[[int, Exception], Awaitable[None]] | None = None,
        on_video_state: Callable[[int, bool], Awaitable[None]] | None = None,
    ) -> None:
        self.chat_id = chat_id
        self._engine = engine
        self._transport = transport
        self._buffer_config = buffer_config
        self._ffmpeg_path = ffmpeg_path
        self._on_track_ended = on_track_ended
        self._on_stream_error = on_stream_error
        self._on_video_state = on_video_state

        self._current_track: MediaTrack | None = None
        self._audio_stream: AudioStream | None = None
        self._video_stream: VideoStream | None = None
        self._audio_task: asyncio.Task[None] | None = None
        self._video_task: asyncio.Task[None] | None = None
        self._paused = False
        self._pause_event = asyncio.Event()
        self._pause_event.set()
        self._volume = 100
        self._speed = 1.0
        self._stop_requested = False
        self._audio_frames_produced = 0
        self._audio_frames_sent = 0
        self._video_frames_sent = 0
        self._audio_clock_start: float | None = None
        self._playback_started_at: float | None = None
        self._last_frame_at: float | None = None
        self._termination_reason: str | None = None
        self._last_error: str | None = None
        self._cleanup_completed = True

    @property
    def current_track(self) -> MediaTrack | None:
        return self._current_track

    @property
    def volume(self) -> int:
        return self._volume

    @property
    def speed(self) -> float:
        return self._speed

    @property
    def position_seconds(self) -> float:
        if self._audio_stream is None:
            return 0.0
        return self._audio_stream.position_seconds

    @property
    def stats(self) -> dict[str, object]:
        return {
            "chat_id": self.chat_id,
            "volume": self._volume,
            "speed": self._speed,
            "paused": self._paused,
            "audio_source_running": self._audio_stream is not None and self._audio_stream.is_running,
            "audio_frames_produced": self._audio_frames_produced,
            "audio_frames_sent": self._audio_frames_sent,
            "video_frames_sent": self._video_frames_sent,
            "position_seconds": round(self.position_seconds, 3),
            "engine_backend": self._engine.backend_name,
            "playback_started_at": self._playback_started_at,
            "last_frame_at": self._last_frame_at,
            "termination_reason": self._termination_reason,
            "last_error": self._last_error,
            "cleanup_completed": self._cleanup_completed,
        }

    def set_volume(self, volume: int) -> None:
        if not 0 <= volume <= 200:
            raise InvalidArgumentError(f"Volume must be between 0 and 200, got {volume}.")
        self._volume = volume

    async def start_track(self, track: MediaTrack) -> None:
        """Start (or replace) playback for `track`."""
        await self.stop()
        self._stop_requested = False
        self._paused = False
        self._pause_event.set()
        self._current_track = track
        self._volume = track.volume
        self._speed = track.speed
        self._audio_frames_produced = 0
        self._audio_frames_sent = 0
        self._video_frames_sent = 0
        self._audio_clock_start = None
        self._playback_started_at = time.time()
        self._last_frame_at = None
        self._termination_reason = None
        self._last_error = None
        self._cleanup_completed = False

        self._audio_stream = AudioStream(
            track.source,
            track.audio_config,
            self._buffer_config,
            ffmpeg_path=self._ffmpeg_path,
        )
        await self._audio_stream.start(seek_seconds=track.seek_seconds, speed=track.speed)

        if track.include_video and track.video_config is not None:
            self._video_stream = VideoStream(
                track.source,
                track.video_config,
                self._buffer_config,
                ffmpeg_path=self._ffmpeg_path,
            )
            await self._video_stream.start(seek_seconds=track.seek_seconds, speed=track.speed)
            if self._on_video_state is not None:
                await self._on_video_state(self.chat_id, True)
            self._video_task = asyncio.create_task(
                self._video_pump_loop(track),
                name=f"rtgcalls-video-pump-{self.chat_id}",
            )

        self._audio_task = asyncio.create_task(
            self._audio_pump_loop(track),
            name=f"rtgcalls-audio-pump-{self.chat_id}",
        )

    async def pause(self) -> None:
        self._paused = True
        self._pause_event.clear()
        if self._audio_stream is not None:
            await self._audio_stream.pause()
        if self._video_stream is not None:
            await self._video_stream.pause()

    async def resume(self) -> None:
        self._paused = False
        self._audio_clock_start = None
        if self._audio_stream is not None:
            await self._audio_stream.resume()
        if self._video_stream is not None:
            await self._video_stream.resume()
        self._pause_event.set()

    async def seek(self, position_seconds: float) -> None:
        if self._current_track is None:
            raise StreamError("No active track to seek.")
        if position_seconds < 0:
            raise InvalidArgumentError(f"Seek position must be >= 0, got {position_seconds}.")
        was_paused = self._paused
        new_track = MediaTrack(
            source=self._current_track.source,
            audio_config=self._current_track.audio_config,
            video_config=self._current_track.video_config,
            volume=self._volume,
            speed=self._speed,
            seek_seconds=position_seconds,
            include_video=self._current_track.include_video,
        )
        await self.start_track(new_track)
        if was_paused:
            await self.pause()

    async def set_speed(self, speed: float) -> None:
        if not 0.25 <= speed <= 4.0:
            raise InvalidArgumentError(f"Speed must be between 0.25 and 4.0, got {speed}.")
        if self._current_track is None:
            self._speed = speed
            return
        pos = self.position_seconds
        was_paused = self._paused
        new_track = MediaTrack(
            source=self._current_track.source,
            audio_config=self._current_track.audio_config,
            video_config=self._current_track.video_config,
            volume=self._volume,
            speed=speed,
            seek_seconds=pos,
            include_video=self._current_track.include_video,
        )
        await self.start_track(new_track)
        if was_paused:
            await self.pause()

    async def stop(self) -> None:
        """Cancel pump tasks and stop underlying FFmpeg streams."""
        self._stop_requested = True
        self._pause_event.set()
        had_video = self._video_stream is not None

        current_task = asyncio.current_task()
        for task in (self._audio_task, self._video_task):
            if task is not None and task is not current_task and not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task

        self._audio_task = None
        self._video_task = None

        if self._audio_stream is not None:
            await self._audio_stream.stop()
            self._audio_stream = None
        if self._video_stream is not None:
            await self._video_stream.stop()
            self._video_stream = None
            if had_video and self._on_video_state is not None:
                with contextlib.suppress(Exception):
                    await self._on_video_state(self.chat_id, False)
        if self._termination_reason is None:
            self._termination_reason = "stopped"
        self._cleanup_completed = True

    async def _audio_pump_loop(self, track: MediaTrack) -> None:
        assert self._audio_stream is not None
        frame_interval = track.audio_config.frame_duration_ms / 1000.0
        paced_frames = 0
        start_time = time.monotonic()
        self._audio_clock_start = start_time

        try:
            while not self._stop_requested:
                await self._pause_event.wait()
                if self._stop_requested:
                    break

                frame = await self._audio_stream.read_frame()
                if frame is None:
                    self._termination_reason = "eof"
                    break
                self._audio_frames_produced += 1

                if self._volume != 100:
                    frame = self._engine.scale_pcm_volume(frame, self._volume)

                await self._transport.send_audio_frame(self.chat_id, frame, track.audio_config)
                self._audio_frames_sent += 1
                self._last_frame_at = time.time()
                paced_frames += 1

                if self._audio_clock_start is None:
                    self._audio_clock_start = time.monotonic()
                    paced_frames = 1

                target_time = self._audio_clock_start + (paced_frames * frame_interval)
                delay = target_time - time.monotonic()
                if delay > 0.001:
                    await asyncio.sleep(delay)

            if not self._stop_requested and self._on_track_ended is not None:
                await self._on_track_ended(self.chat_id, track)
        except asyncio.CancelledError:
            self._termination_reason = "cancelled"
            raise
        except Exception as exc:
            self._termination_reason = "error"
            self._last_error = str(exc)
            logger.exception("Audio pump error in chat %s", self.chat_id)
            if not self._stop_requested and self._on_stream_error is not None:
                await self._on_stream_error(self.chat_id, exc)

    async def _video_pump_loop(self, track: MediaTrack) -> None:
        assert self._video_stream is not None and track.video_config is not None
        frame_interval = track.video_config.frame_interval_seconds
        paced_frames = 0
        clock_start = time.monotonic()

        try:
            while not self._stop_requested:
                await self._pause_event.wait()
                if self._stop_requested:
                    break

                frame = await self._video_stream.read_frame()
                if frame is None:
                    break

                await self._transport.send_video_frame(self.chat_id, frame, track.video_config)
                self._video_frames_sent += 1
                paced_frames += 1

                target_time = clock_start + (paced_frames * frame_interval)
                delay = target_time - time.monotonic()
                if delay > 0.001:
                    await asyncio.sleep(delay)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Video pump error in chat %s", self.chat_id)
            if not self._stop_requested and self._on_stream_error is not None:
                await self._on_stream_error(self.chat_id, exc)
        finally:
            if not self._stop_requested and self._on_video_state is not None:
                with contextlib.suppress(Exception):
                    await self._on_video_state(self.chat_id, False)
