"""Live Telegram-compatible WebRTC DTLS-SRTP/ICE/Opus media transport via aiortc."""

from __future__ import annotations

import asyncio
import contextlib
import importlib.util
import json
import logging
import re
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from rtgcalls.config import AudioConfig, VideoConfig
from rtgcalls.exceptions import TransportError

logger = logging.getLogger("rtgcalls.engine.webrtc")

_RTP_CLOCK_VIDEO = 90000


def is_webrtc_available() -> bool:
    """Return True if `aiortc` and `av` (PyAV) are importable."""
    return (
        importlib.util.find_spec("aiortc") is not None
        and importlib.util.find_spec("av") is not None
    )


def _require_webrtc() -> tuple[Any, Any]:
    """Import and return `(aiortc, av)` or raise an actionable `TransportError`."""
    try:
        import aiortc
        import av
    except ImportError as exc:
        raise TransportError(
            "AiortcWebRTCTransport requires 'aiortc' and 'av' (PyAV) for live "
            "Telegram DTLS-SRTP/ICE/Opus media transport. Install with: "
            "pip install 'rtgcalls[webrtc]' (or 'pip install aiortc')."
        ) from exc
    return aiortc, av


def extract_telegram_offer_params(sdp: str) -> dict[str, Any]:
    """Extract Telegram `phone.JoinGroupCall` DataJSON fields from a local SDP offer."""
    ufrag = ""
    pwd = ""
    fingerprints: list[dict[str, str]] = []
    ssrcs: list[int] = []

    for raw_line in sdp.splitlines():
        line = raw_line.strip()
        if line.startswith("a=ice-ufrag:"):
            ufrag = line.split(":", 1)[1].strip()
        elif line.startswith("a=ice-pwd:"):
            pwd = line.split(":", 1)[1].strip()
        elif line.startswith("a=fingerprint:"):
            rest = line.split(":", 1)[1].strip()
            parts = rest.split(None, 1)
            if len(parts) == 2 and parts[0].lower() == "sha-256":
                fingerprints.append(
                    {
                        "hash": parts[0].lower(),
                        "setup": "active",
                        "fingerprint": parts[1].strip(),
                    }
                )
        elif line.startswith("a=ssrc:"):
            match = re.match(r"^a=ssrc:(\d+)\b", line)
            if match:
                ssrc_val = int(match.group(1))
                if ssrc_val >= 0x80000000:
                    ssrc_val -= 0x100000000
                if ssrc_val not in ssrcs:
                    ssrcs.append(ssrc_val)

    if not ufrag or not pwd or not fingerprints or not ssrcs:
        raise TransportError(
            "Generated WebRTC SDP offer is missing required ICE/DTLS/SSRC parameters."
        )

    return {
        "ufrag": ufrag,
        "pwd": pwd,
        "fingerprints": fingerprints,
        "ssrc": ssrcs[0],
    }


def _prefer_opus_payload_type(sdp: str, target_pt: int = 111) -> str:
    """Rewrite SDP so `opus/48000` uses `target_pt` (111 for Telegram SFU)."""
    target = str(target_pt)
    lines = sdp.splitlines()
    in_audio = False
    opus_pt: str | None = None
    audio_pts: list[str] = []

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("m="):
            in_audio = stripped.startswith("m=audio ")
            if in_audio:
                parts = stripped.split()
                audio_pts = parts[3:]
            continue
        if in_audio and stripped.startswith("a=rtpmap:"):
            match = re.match(r"^a=rtpmap:(\d+)\s+opus/48000\b", stripped, re.IGNORECASE)
            if match:
                opus_pt = match.group(1)
                break

    if opus_pt is None:
        return sdp

    swap_pt = target if target in audio_pts and target != opus_pt else None
    new_lines: list[str] = []
    in_audio = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("m="):
            in_audio = stripped.startswith("m=audio ")
            if in_audio:
                parts = stripped.split()
                pts = parts[3:]
                mapped: list[str] = []
                for pt in pts:
                    if pt == opus_pt:
                        mapped.append(target)
                    elif swap_pt is not None and pt == swap_pt:
                        mapped.append(opus_pt)
                    else:
                        mapped.append(pt)
                if target in mapped:
                    mapped = [target] + [pt for pt in mapped if pt != target]
                new_lines.append(" ".join(parts[:3] + mapped))
                continue
        elif in_audio:
            pt_match = re.match(r"^(a=(?:rtpmap|fmtp|rtcp-fb):)(\d+)(\s+.*)$", stripped)
            if pt_match:
                prefix, pt, rest = pt_match.groups()
                if pt == opus_pt:
                    new_lines.append(f"{prefix}{target}{rest}")
                    continue
                if swap_pt is not None and pt == swap_pt:
                    new_lines.append(f"{prefix}{opus_pt}{rest}")
                    continue
        new_lines.append(line)

    suffix = "\r\n" if "\r\n" in sdp else "\n"
    trailing = suffix if sdp.endswith(("\r\n", "\n")) else ""
    return suffix.join(new_lines) + trailing


def sdp_to_telegram_transport(sdp: str) -> dict[str, Any]:
    """Convert a WebRTC SDP into Telegram's `transport` dict (used by tests and peers)."""
    ufrag = ""
    pwd = ""
    setup = "passive"
    fingerprints: list[dict[str, str]] = []
    candidates: list[dict[str, str]] = []

    for raw_line in sdp.splitlines():
        line = raw_line.strip()
        if line.startswith("a=ice-ufrag:"):
            ufrag = line.split(":", 1)[1].strip()
        elif line.startswith("a=ice-pwd:"):
            pwd = line.split(":", 1)[1].strip()
        elif line.startswith("a=setup:"):
            val = line.split(":", 1)[1].strip().lower()
            setup = "passive" if val == "actpass" else val
        elif line.startswith("a=fingerprint:"):
            rest = line.split(":", 1)[1].strip()
            parts = rest.split(None, 1)
            if len(parts) == 2 and parts[0].lower() == "sha-256":
                fingerprints.append(
                    {
                        "hash": parts[0].lower(),
                        "setup": setup,
                        "fingerprint": parts[1].strip(),
                    }
                )
        elif line.startswith("a=candidate:"):
            tokens = line.split(":", 1)[1].split()
            if len(tokens) >= 8 and tokens[6] == "typ":
                candidates.append(
                    {
                        "generation": "0",
                        "component": tokens[1],
                        "protocol": tokens[2].lower(),
                        "priority": tokens[3],
                        "ip": tokens[4],
                        "port": tokens[5],
                        "type": tokens[7],
                        "foundation": tokens[0],
                        "id": tokens[0],
                        "network": "0",
                    }
                )

    for fp in fingerprints:
        fp["setup"] = setup

    return {
        "ufrag": ufrag,
        "pwd": pwd,
        "fingerprints": fingerprints,
        "candidates": candidates,
    }


def build_sdp_answer_from_telegram(local_sdp: str, answer_data_json: str) -> str:
    """Build a valid WebRTC SDP answer from Telegram's `UpdateGroupCallConnection` DataJSON."""
    try:
        payload = json.loads(answer_data_json)
    except json.JSONDecodeError as exc:
        raise TransportError(f"Invalid Telegram answer DataJSON: {exc}") from exc

    if not isinstance(payload, dict):
        raise TransportError("Telegram answer DataJSON must be a JSON object.")

    if isinstance(payload.get("sdp"), str) and payload.get("type") == "answer":
        return str(payload["sdp"])

    transport = payload.get("transport", payload)
    if not isinstance(transport, dict):
        raise TransportError("Telegram answer DataJSON missing 'transport' object.")

    ufrag = str(transport.get("ufrag") or "").strip()
    pwd = str(transport.get("pwd") or "").strip()
    fingerprints = transport.get("fingerprints") or []
    candidates = transport.get("candidates") or []

    if not ufrag or not pwd or not fingerprints:
        raise TransportError(
            "Telegram answer DataJSON is missing required transport credentials "
            "(ufrag, pwd, or fingerprints)."
        )

    # Extract m-sections from local SDP so mid/payload types match the offer.
    m_sections: list[list[str]] = []
    current_section: list[str] | None = None
    for raw_line in local_sdp.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("m="):
            current_section = [line]
            m_sections.append(current_section)
        elif current_section is not None:
            current_section.append(line)

    if not m_sections:
        raise TransportError("Local SDP offer has no media sections.")

    mids: list[str] = []
    for idx, sec in enumerate(m_sections):
        mid_val = str(idx)
        for line in sec:
            if line.startswith("a=mid:"):
                mid_val = line.split(":", 1)[1].strip()
                break
        mids.append(mid_val)

    sdp_lines = [
        "v=0",
        "o=- 0 2 IN IP4 127.0.0.1",
        "s=-",
        "t=0 0",
        f"a=group:BUNDLE {' '.join(mids)}",
        "a=msid-semantic:WMS *",
    ]

    for idx, sec in enumerate(m_sections):
        m_line = sec[0]
        sdp_lines.append(m_line)
        sdp_lines.append("c=IN IP4 0.0.0.0")
        sdp_lines.append("a=rtcp:9 IN IP4 0.0.0.0")
        sdp_lines.append(f"a=ice-ufrag:{ufrag}")
        sdp_lines.append(f"a=ice-pwd:{pwd}")

        setup_val = "passive"
        for fp in fingerprints:
            if not isinstance(fp, dict):
                continue
            fp_hash = str(fp.get("hash") or "sha-256").lower()
            fp_val = str(fp.get("fingerprint") or "").strip()
            fp_setup = str(fp.get("setup") or "passive").lower()
            if fp_setup in {"active", "passive"}:
                setup_val = fp_setup
            if fp_val:
                sdp_lines.append(f"a=fingerprint:{fp_hash} {fp_val}")

        sdp_lines.append(f"a=setup:{setup_val}")
        sdp_lines.append(f"a=mid:{mids[idx]}")
        sdp_lines.append("a=sendrecv")
        sdp_lines.append("a=rtcp-mux")

        for line in sec[1:]:
            if line.startswith(("a=rtpmap:", "a=fmtp:", "a=rtcp-fb:", "a=extmap:")):
                sdp_lines.append(line)

        for cand in candidates:
            if not isinstance(cand, dict):
                continue
            ip = str(cand.get("ip") or "").strip()
            port = str(cand.get("port") or "").strip()
            if not ip or not port:
                continue
            foundation = str(cand.get("foundation") or cand.get("id") or "1")
            component = str(cand.get("component") or "1")
            protocol = str(cand.get("protocol") or "udp").lower()
            priority = str(cand.get("priority") or "2130706431")
            ctype = str(cand.get("type") or "host")
            generation = str(cand.get("generation") or "0")
            sdp_lines.append(
                f"a=candidate:{foundation} {component} {protocol} {priority} "
                f"{ip} {port} typ {ctype} generation {generation}"
            )
        sdp_lines.append("a=end-of-candidates")

    return "\r\n".join(sdp_lines) + "\r\n"


@dataclass
class _WebRTCSession:
    chat_id: int
    pc: Any
    audio_track: Any
    video_track: Any | None
    local_sdp: str
    offer_json: str
    remote_sdp: str = ""
    connected: bool = False
    audio_frames_sent: int = 0
    video_frames_sent: int = 0
    audio_bytes_sent: int = 0
    video_bytes_sent: int = 0
    audio_frames_received: int = 0
    dropped_audio_frames: int = 0
    dropped_video_frames: int = 0
    incoming_audio: deque[bytes] = field(default_factory=lambda: deque(maxlen=100))
    receiver_tasks: list[asyncio.Task[None]] = field(default_factory=list)


class AiortcWebRTCTransport:
    """Real WebRTC DTLS-SRTP/ICE/Opus media transport backed by `aiortc`."""

    def __init__(
        self,
        *,
        max_audio_frames: int = 100,
        max_video_frames: int = 30,
        operation_timeout_seconds: float = 15.0,
        ice_servers: list[Any] | None = None,
        on_incoming_audio: Callable[[int, bytes, int, int], Any] | None = None,
        on_connection_state_change: Callable[[int, str], Any] | None = None,
    ) -> None:
        self._max_audio_frames = max(2, max_audio_frames)
        self._max_video_frames = max(2, max_video_frames)
        self._timeout = operation_timeout_seconds
        self._ice_servers = ice_servers
        self._on_incoming_audio = on_incoming_audio
        self._on_connection_state_change = on_connection_state_change
        self._sessions: dict[int, _WebRTCSession] = {}

    @staticmethod
    def is_available() -> bool:
        """Return True when `aiortc` and `av` are installed."""
        return is_webrtc_available()

    @property
    def active_sessions(self) -> tuple[int, ...]:
        return tuple(self._sessions.keys())

    def get_session_stats(self, chat_id: int) -> dict[str, Any]:
        session = self._sessions.get(chat_id)
        if session is None:
            return {}
        return {
            "connected": session.connected,
            "connection_state": str(getattr(session.pc, "connectionState", "unknown")),
            "ice_connection_state": str(getattr(session.pc, "iceConnectionState", "unknown")),
            "audio_frames_sent": session.audio_frames_sent,
            "video_frames_sent": session.video_frames_sent,
            "audio_bytes_sent": session.audio_bytes_sent,
            "video_bytes_sent": session.video_bytes_sent,
            "audio_frames_received": session.audio_frames_received,
            "dropped_audio_frames": session.dropped_audio_frames,
            "dropped_video_frames": session.dropped_video_frames,
        }

    def read_incoming_audio(self, chat_id: int) -> bytes | None:
        """Pop the oldest buffered incoming PCM frame for `chat_id`, if any."""
        session = self._sessions.get(chat_id)
        if session is None or not session.incoming_audio:
            return None
        return session.incoming_audio.popleft()

    async def create_offer(self, chat_id: int, audio_config: AudioConfig) -> str:
        """Create an `RTCPeerConnection` and return Telegram `JoinGroupCall` offer JSON."""
        aiortc, av = _require_webrtc()

        if chat_id in self._sessions:
            await self.close_session(chat_id)

        AudioTrackCls = _make_audio_track_class(aiortc, av)
        audio_track = AudioTrackCls(
            sample_rate=audio_config.sample_rate,
            channels=audio_config.channels,
            frame_duration_ms=audio_config.frame_duration_ms,
            max_queue_size=self._max_audio_frames,
        )

        config = (
            aiortc.RTCConfiguration(iceServers=self._ice_servers)
            if self._ice_servers is not None
            else aiortc.RTCConfiguration()
        )
        pc = aiortc.RTCPeerConnection(configuration=config)

        try:
            pc.addTrack(audio_track)
            offer = await asyncio.wait_for(pc.createOffer(), timeout=self._timeout)
            offer_sdp = _prefer_opus_payload_type(str(offer.sdp), target_pt=111)
            await asyncio.wait_for(
                pc.setLocalDescription(
                    aiortc.RTCSessionDescription(sdp=offer_sdp, type=offer.type)
                ),
                timeout=self._timeout,
            )
            local_sdp = str(pc.localDescription.sdp)
            params = extract_telegram_offer_params(local_sdp)
            offer_json = json.dumps(params)
        except Exception as exc:
            with contextlib.suppress(Exception):
                await pc.close()
            if isinstance(exc, TransportError):
                raise
            raise TransportError(f"Failed creating WebRTC offer for chat_id={chat_id}: {exc}") from exc

        session = _WebRTCSession(
            chat_id=chat_id,
            pc=pc,
            audio_track=audio_track,
            video_track=None,
            local_sdp=local_sdp,
            offer_json=offer_json,
            incoming_audio=deque(maxlen=self._max_audio_frames),
        )
        self._install_pc_callbacks(session, av)
        self._sessions[chat_id] = session
        return offer_json

    def _install_pc_callbacks(self, session: _WebRTCSession, av: Any) -> None:
        pc = session.pc
        chat_id = session.chat_id

        @pc.on("connectionstatechange")
        async def _on_conn_state() -> None:
            state = str(getattr(pc, "connectionState", "unknown"))
            if state == "connected":
                session.connected = True
            elif state in {"failed", "closed", "disconnected"}:
                session.connected = False
            logger.debug("WebRTC connectionState for chat_id=%s -> %s", chat_id, state)
            if self._on_connection_state_change is not None:
                res = self._on_connection_state_change(chat_id, state)
                if asyncio.iscoroutine(res):
                    await res

        @pc.on("track")
        def _on_track(track: Any) -> None:
            if getattr(track, "kind", None) != "audio":
                return

            async def _recv_audio() -> None:
                resampler = av.AudioResampler(format="s16", layout="stereo", rate=48000)
                while True:
                    try:
                        frame = await track.recv()
                    except Exception:
                        break
                    try:
                        resampled = resampler.resample(frame)
                        for out_frame in resampled:
                            pcm_bytes = bytes(out_frame.planes[0])
                            session.audio_frames_received += 1
                            session.incoming_audio.append(pcm_bytes)
                            if self._on_incoming_audio is not None:
                                res = self._on_incoming_audio(
                                    chat_id,
                                    pcm_bytes,
                                    int(out_frame.sample_rate),
                                    len(out_frame.layout.channels),
                                )
                                if asyncio.iscoroutine(res):
                                    await res
                    except Exception:
                        logger.debug("Error decoding incoming audio frame", exc_info=True)

            task = asyncio.create_task(_recv_audio())
            session.receiver_tasks.append(task)

    async def set_answer(self, chat_id: int, answer_data_json: str) -> None:
        """Apply Telegram's `UpdateGroupCallConnection` DataJSON answer to the peer connection."""
        aiortc, _ = _require_webrtc()
        session = self._sessions.get(chat_id)
        if session is None:
            raise TransportError(f"No WebRTC session found for chat_id={chat_id}.")

        answer_sdp = build_sdp_answer_from_telegram(session.local_sdp, answer_data_json)
        try:
            await asyncio.wait_for(
                session.pc.setRemoteDescription(
                    aiortc.RTCSessionDescription(sdp=answer_sdp, type="answer")
                ),
                timeout=self._timeout,
            )
            session.remote_sdp = answer_sdp
            # Mark ready for media queuing; ICE/DTLS completes asynchronously on the loop.
            session.connected = True
        except Exception as exc:
            raise TransportError(
                f"Failed applying WebRTC remote answer for chat_id={chat_id}: {exc}"
            ) from exc

    async def send_audio_frame(
        self, chat_id: int, pcm_frame: bytes, audio_config: AudioConfig
    ) -> None:
        """Queue one 16-bit PCM frame for Opus RTP transmission."""
        session = self._sessions.get(chat_id)
        if session is None or not session.connected:
            raise TransportError(f"WebRTC transport is not connected for chat_id={chat_id}.")

        queue: asyncio.Queue[bytes] = session.audio_track.queue
        if queue.full():
            with contextlib.suppress(asyncio.QueueEmpty):
                queue.get_nowait()
                session.dropped_audio_frames += 1
        queue.put_nowait(pcm_frame)
        session.audio_frames_sent += 1
        session.audio_bytes_sent += len(pcm_frame)

    async def send_video_frame(
        self, chat_id: int, yuv_frame: bytes, video_config: VideoConfig
    ) -> None:
        """Queue one raw YUV420p video frame (if a video track is attached)."""
        session = self._sessions.get(chat_id)
        if session is None or not session.connected:
            raise TransportError(f"WebRTC transport is not connected for chat_id={chat_id}.")
        if session.video_track is None:
            raise TransportError(
                "Video transmission requires a negotiated video m-line; "
                "AiortcWebRTCTransport currently negotiates audio-only offers."
            )
        queue: asyncio.Queue[tuple[bytes, int, int]] = session.video_track.queue
        if queue.full():
            with contextlib.suppress(asyncio.QueueEmpty):
                queue.get_nowait()
                session.dropped_video_frames += 1
        queue.put_nowait((yuv_frame, video_config.width, video_config.height))
        session.video_frames_sent += 1
        session.video_bytes_sent += len(yuv_frame)

    async def close_session(self, chat_id: int) -> None:
        """Close the `RTCPeerConnection` and cancel receiver tasks for `chat_id`."""
        session = self._sessions.pop(chat_id, None)
        if session is None:
            return
        session.connected = False
        session.audio_track.stop()
        if session.video_track is not None:
            session.video_track.stop()
        for task in session.receiver_tasks:
            task.cancel()
        if session.receiver_tasks:
            await asyncio.gather(*session.receiver_tasks, return_exceptions=True)
        with contextlib.suppress(Exception):
            await asyncio.wait_for(session.pc.close(), timeout=5.0)

    async def close_all(self) -> None:
        """Tear down all active WebRTC sessions."""
        for cid in list(self._sessions):
            await self.close_session(cid)


def _make_audio_track_class(aiortc: Any, av: Any) -> type[Any]:
    class _QueuedAudioStreamTrack(aiortc.MediaStreamTrack):  # type: ignore[misc]
        kind = "audio"

        def __init__(
            self,
            *,
            sample_rate: int,
            channels: int,
            frame_duration_ms: int,
            max_queue_size: int,
        ) -> None:
            super().__init__()
            self._sample_rate = sample_rate
            self._channels = channels
            self._samples = (sample_rate * frame_duration_ms) // 1000
            self._frame_bytes = self._samples * channels * 2
            self._frame_duration = frame_duration_ms / 1000.0
            self._pts = 0
            self._start_time: float | None = None
            self.queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=max_queue_size)

        async def recv(self) -> Any:
            if self.readyState != "live":
                raise aiortc.MediaStreamError

            loop = asyncio.get_running_loop()
            if self._start_time is None:
                self._start_time = loop.time()

            try:
                pcm_bytes = await asyncio.wait_for(
                    self.queue.get(), timeout=self._frame_duration
                )
            except asyncio.TimeoutError:
                pcm_bytes = b"\x00" * self._frame_bytes

            if len(pcm_bytes) < self._frame_bytes:
                pcm_bytes = pcm_bytes + b"\x00" * (self._frame_bytes - len(pcm_bytes))
            elif len(pcm_bytes) > self._frame_bytes:
                pcm_bytes = pcm_bytes[: self._frame_bytes]

            layout = "stereo" if self._channels == 2 else "mono"
            frame = av.AudioFrame(format="s16", layout=layout, samples=self._samples)
            frame.sample_rate = self._sample_rate
            frame.planes[0].update(pcm_bytes)
            frame.pts = self._pts
            frame.time_base = Fraction(1, self._sample_rate)
            self._pts += self._samples

            target_time = self._start_time + (self._pts / self._sample_rate)
            delay = target_time - loop.time()
            if delay > 0:
                await asyncio.sleep(delay)
            return frame

    return _QueuedAudioStreamTrack
