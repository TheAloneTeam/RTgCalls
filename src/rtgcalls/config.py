"""Configuration dataclasses and validation for RTgCalls."""

from __future__ import annotations

from dataclasses import dataclass, field

from rtgcalls.exceptions import InvalidArgumentError


@dataclass(frozen=True)
class AudioConfig:
    """Audio PCM and codec parameters for group call streaming."""

    sample_rate: int = 48000
    channels: int = 2
    frame_duration_ms: int = 20
    bitrate_kbps: int = 128
    codec: str = "opus"

    def __post_init__(self) -> None:
        if self.sample_rate not in (8000, 12000, 16000, 24000, 48000):
            raise InvalidArgumentError(
                f"Unsupported sample_rate={self.sample_rate}; "
                "expected one of 8000, 12000, 16000, 24000, 48000."
            )
        if self.channels not in (1, 2):
            raise InvalidArgumentError(f"Unsupported channels={self.channels}; expected 1 or 2.")
        if self.frame_duration_ms not in (10, 20, 40, 60):
            raise InvalidArgumentError(
                f"Unsupported frame_duration_ms={self.frame_duration_ms}; expected 10, 20, 40, or 60."
            )
        if self.bitrate_kbps <= 0 or self.bitrate_kbps > 510:
            raise InvalidArgumentError(f"bitrate_kbps must be between 1 and 510, got {self.bitrate_kbps}.")

    @property
    def samples_per_frame(self) -> int:
        """Number of samples per channel in one PCM frame."""
        return (self.sample_rate * self.frame_duration_ms) // 1000

    @property
    def bytes_per_frame(self) -> int:
        """Size in bytes of one 16-bit signed little-endian PCM frame."""
        return self.samples_per_frame * self.channels * 2


@dataclass(frozen=True)
class VideoConfig:
    """Video frame parameters for group call video streaming."""

    width: int = 1280
    height: int = 720
    fps: int = 30
    pixel_format: str = "yuv420p"
    enabled: bool = True

    def __post_init__(self) -> None:
        if self.width <= 0 or self.width % 2 != 0:
            raise InvalidArgumentError(f"Video width must be a positive even integer, got {self.width}.")
        if self.height <= 0 or self.height % 2 != 0:
            raise InvalidArgumentError(f"Video height must be a positive even integer, got {self.height}.")
        if self.fps <= 0 or self.fps > 120:
            raise InvalidArgumentError(f"Video fps must be between 1 and 120, got {self.fps}.")
        if self.pixel_format != "yuv420p":
            raise InvalidArgumentError(
                f"Unsupported pixel_format={self.pixel_format!r}; only 'yuv420p' is currently supported."
            )

    @property
    def frame_size_bytes(self) -> int:
        """Byte size of a single YUV420p frame."""
        return (self.width * self.height * 3) // 2

    @property
    def frame_interval_seconds(self) -> float:
        """Target duration of a single video frame in seconds."""
        return 1.0 / self.fps


@dataclass(frozen=True)
class BufferConfig:
    """Bounded buffering and timeout settings."""

    max_audio_frames: int = 100
    max_video_frames: int = 30
    ring_buffer_frames: int = 200
    read_timeout_seconds: float = 10.0

    def __post_init__(self) -> None:
        if self.max_audio_frames < 2:
            raise InvalidArgumentError("max_audio_frames must be >= 2.")
        if self.max_video_frames < 2:
            raise InvalidArgumentError("max_video_frames must be >= 2.")
        if self.ring_buffer_frames < 4:
            raise InvalidArgumentError("ring_buffer_frames must be >= 4.")
        if self.read_timeout_seconds <= 0:
            raise InvalidArgumentError("read_timeout_seconds must be > 0.")


@dataclass(frozen=True)
class ReconnectConfig:
    """Controlled exponential-backoff reconnection policy."""

    enabled: bool = True
    max_attempts: int = 5
    base_delay_seconds: float = 1.0
    max_delay_seconds: float = 30.0

    def __post_init__(self) -> None:
        if self.max_attempts < 0:
            raise InvalidArgumentError("max_attempts must be >= 0.")
        if self.base_delay_seconds <= 0:
            raise InvalidArgumentError("base_delay_seconds must be > 0.")
        if self.max_delay_seconds < self.base_delay_seconds:
            raise InvalidArgumentError("max_delay_seconds must be >= base_delay_seconds.")

    def delay_for_attempt(self, attempt: int) -> float:
        """Compute bounded exponential backoff delay for 1-based attempt number."""
        if attempt <= 1:
            return self.base_delay_seconds
        delay = self.base_delay_seconds * (2.0 ** (attempt - 1))
        return float(min(delay, self.max_delay_seconds))


@dataclass(frozen=True)
class RTgCallsConfig:
    """Top-level configuration for RTgCalls."""

    audio: AudioConfig = field(default_factory=AudioConfig)
    video: VideoConfig = field(default_factory=VideoConfig)
    buffer: BufferConfig = field(default_factory=BufferConfig)
    reconnect: ReconnectConfig = field(default_factory=ReconnectConfig)
    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"
    prefer_native: bool = True
    operation_timeout_seconds: float = 15.0
    queue_max_size: int = 100
    default_volume: int = 100

    def __post_init__(self) -> None:
        if self.operation_timeout_seconds <= 0:
            raise InvalidArgumentError("operation_timeout_seconds must be > 0.")
        if self.queue_max_size < 1:
            raise InvalidArgumentError("queue_max_size must be >= 1.")
        if not 0 <= self.default_volume <= 200:
            raise InvalidArgumentError("default_volume must be between 0 and 200.")
