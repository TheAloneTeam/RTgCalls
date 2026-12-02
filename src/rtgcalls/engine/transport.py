"""Media transport implementations and WebRTC integration boundary."""

from __future__ import annotations

import json
import secrets
from collections.abc import Callable

from rtgcalls.config import AudioConfig, VideoConfig
from rtgcalls.engine.base import TransportSession
from rtgcalls.exceptions import TransportError


class LoopbackTransport:
    """In-memory bounded loopback transport for local testing and pipeline verification."""

    def __init__(
        self,
        *,
        on_audio_frame: Callable[[int, bytes], None] | None = None,
        on_video_frame: Callable[[int, bytes], None] | None = None,
    ) -> None:
        self._sessions: dict[int, TransportSession] = {}
        self._on_audio_frame = on_audio_frame
        self._on_video_frame = on_video_frame

    @property
    def sessions(self) -> dict[int, TransportSession]:
        return dict(self._sessions)

    async def create_offer(
        self,
        chat_id: int,
        audio_config: AudioConfig,
        video_config: VideoConfig | None = None,
    ) -> str:
        ufrag = secrets.token_hex(4)
        pwd = secrets.token_hex(16)
        fingerprint = ":".join(secrets.token_hex(1).upper() for _ in range(32))
        video_ssrc = secrets.randbelow(2**31 - 1) + 1
        offer: dict[str, object] = {
            "ufrag": ufrag,
            "pwd": pwd,
            "fingerprints": [{"hash": "sha-256", "setup": "actpass", "fingerprint": fingerprint}],
            "ssrc": secrets.randbelow(2**31 - 1) + 1,
            "ssrc-groups": (
                [{"semantics": "SIM", "sources": [video_ssrc]}]
                if video_config is not None and video_config.enabled
                else []
            ),
            "audio": {
                "codec": audio_config.codec,
                "sample_rate": audio_config.sample_rate,
                "channels": audio_config.channels,
            },
        }
        if video_config is not None and video_config.enabled:
            offer["video"] = {
                "width": video_config.width,
                "height": video_config.height,
                "fps": video_config.fps,
            }
        payload = json.dumps(offer)
        self._sessions[chat_id] = TransportSession(chat_id=chat_id, local_sdp=payload)
        return payload

    async def set_answer(self, chat_id: int, answer_data_json: str) -> None:
        session = self._sessions.get(chat_id)
        if session is None:
            raise TransportError(f"No transport session found for chat_id={chat_id}.")
        session.remote_sdp = answer_data_json
        session.connected = True

    async def send_audio_frame(
        self, chat_id: int, pcm_frame: bytes, audio_config: AudioConfig
    ) -> None:
        session = self._sessions.get(chat_id)
        if session is None or not session.connected:
            raise TransportError(f"Transport is not connected for chat_id={chat_id}.")
        session.audio_frames_sent += 1
        session.audio_bytes_sent += len(pcm_frame)
        if self._on_audio_frame is not None:
            self._on_audio_frame(chat_id, pcm_frame)

    async def send_video_frame(
        self, chat_id: int, yuv_frame: bytes, video_config: VideoConfig
    ) -> None:
        session = self._sessions.get(chat_id)
        if session is None or not session.connected:
            raise TransportError(f"Transport is not connected for chat_id={chat_id}.")
        session.video_frames_sent += 1
        session.video_bytes_sent += len(yuv_frame)
        if self._on_video_frame is not None:
            self._on_video_frame(chat_id, yuv_frame)

    async def close_session(self, chat_id: int) -> None:
        self._sessions.pop(chat_id, None)

    async def close_all(self) -> None:
        self._sessions.clear()


class MockTransport(LoopbackTransport):
    """Alias for LoopbackTransport intended explicitly for unit tests."""


class ExternalWebRTCTransport:
    """Placeholder boundary for an external DTLS-SRTP/WebRTC media transport.

    Telegram group calls exchange WebRTC ICE/DTLS parameters via `phone.JoinGroupCall`
    (`DataJSON`) and transmit Opus/VP8/H264 RTP packets over UDP/SRTP to Telegram's SFU.
    Because `libwebrtc` / `tgcalls` is not bundled in RTgCalls, attempting to send
    live media through this class without subclassing or wiring a WebRTC peer
    connection raises `TransportError` explicitly instead of faking success.
    """

    async def create_offer(
        self,
        chat_id: int,
        audio_config: AudioConfig,
        video_config: VideoConfig | None = None,
    ) -> str:
        raise TransportError(
            "ExternalWebRTCTransport requires a DTLS-SRTP/WebRTC backend (e.g., aiortc or "
            "libwebrtc/tgcalls) to generate ICE/DTLS credentials for live Telegram SFU calls. "
            "Pass LoopbackTransport/MockTransport for local testing, or subclass "
            "MediaTransportProtocol."
        )

    async def set_answer(self, chat_id: int, answer_data_json: str) -> None:
        raise TransportError("ExternalWebRTCTransport is not bound to a live WebRTC backend.")

    async def send_audio_frame(
        self, chat_id: int, pcm_frame: bytes, audio_config: AudioConfig
    ) -> None:
        raise TransportError("ExternalWebRTCTransport cannot transmit audio without a WebRTC backend.")

    async def send_video_frame(
        self, chat_id: int, yuv_frame: bytes, video_config: VideoConfig
    ) -> None:
        raise TransportError("ExternalWebRTCTransport cannot transmit video without a WebRTC backend.")

    async def close_session(self, chat_id: int) -> None:
        return None

    async def close_all(self) -> None:
        return None
