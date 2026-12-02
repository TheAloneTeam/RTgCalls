"""Protocols for media processing engines and real-time transports."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from rtgcalls.config import AudioConfig, VideoConfig


@dataclass
class TransportSession:
    """Represents an active media transport session for a group call."""

    chat_id: int
    local_sdp: str
    remote_sdp: str = ""
    connected: bool = False
    audio_frames_sent: int = 0
    video_frames_sent: int = 0
    audio_bytes_sent: int = 0
    video_bytes_sent: int = 0
    metadata: dict[str, str] = field(default_factory=dict)


@runtime_checkable
class MediaEngineProtocol(Protocol):
    """Interface implemented by both RTgCore (native) and PythonMediaEngine."""

    @property
    def backend_name(self) -> str:
        ...

    def scale_pcm_volume(self, pcm_bytes: bytes, volume_percent: int) -> bytes:
        ...

    def mix_pcm(self, pcm_a: bytes, pcm_b: bytes) -> bytes:
        ...

    def compute_rms(self, pcm_bytes: bytes) -> float:
        ...


@runtime_checkable
class MediaTransportProtocol(Protocol):
    """Interface for sending/receiving real-time audio and video frames."""

    async def create_offer(
        self,
        chat_id: int,
        audio_config: AudioConfig,
        video_config: VideoConfig | None = None,
    ) -> str:
        """Generate local WebRTC/SDP offer JSON string for Telegram JoinGroupCall."""
        ...

    async def set_answer(self, chat_id: int, answer_data_json: str) -> None:
        """Apply remote Telegram JoinGroupCall DataJSON answer to the transport."""
        ...

    async def send_audio_frame(
        self, chat_id: int, pcm_frame: bytes, audio_config: AudioConfig
    ) -> None:
        """Send one 16-bit PCM audio frame to the call transport."""
        ...

    async def send_video_frame(
        self, chat_id: int, yuv_frame: bytes, video_config: VideoConfig
    ) -> None:
        """Send one raw YUV420p video frame to the call transport."""
        ...

    async def close_session(self, chat_id: int) -> None:
        """Tear down transport resources for `chat_id`."""
        ...

    async def close_all(self) -> None:
        """Tear down all transport sessions."""
        ...
