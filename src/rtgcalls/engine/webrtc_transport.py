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


def _to_signed_int32(val: int) -> int:
    return val - 0x100000000 if val >= 0x80000000 else val


def extract_telegram_offer_params(sdp: str) -> dict[str, Any]:
    """Extract Telegram `phone.JoinGroupCall` DataJSON fields from a local SDP offer."""
    ufrag = ""
    pwd = ""
    fingerprints: list[dict[str, str]] = []
    audio_ssrcs: list[int] = []
    video_ssrcs: list[int] = []
    all_ssrcs: list[int] = []
    ssrc_groups: list[dict[str, Any]] = []
    current_media: str | None = None

    for raw_line in sdp.splitlines():
        line = raw_line.strip()
        if line.startswith("m="):
            if line.startswith("m=audio "):
                current_media = "audio"
            elif line.startswith("m=video "):
                current_media = "video"
            else:
                current_media = None
        elif line.startswith("a=ice-ufrag:"):
            ufrag = line.split(":", 1)[1].strip()
        elif line.startswith("a=ice-pwd:"):
            pwd = line.split(":", 1)[1].strip()
        elif line.startswith("a=fingerprint:"):
            rest = line.split(":", 1)[1].strip()
            parts = rest.split(None, 1)
            if len(parts) == 2 and parts[0].lower() == "sha-256":
                fp_entry = {
                    "hash": parts[0].lower(),
                    "setup": "active",
                    "fingerprint": parts[1].strip(),
                }
                if fp_entry not in fingerprints:
                    fingerprints.append(fp_entry)
        elif line.startswith("a=ssrc:"):
            match = re.match(r"^a=ssrc:(\d+)\b", line)
            if match:
                ssrc_val = _to_signed_int32(int(match.group(1)))
                if ssrc_val not in all_ssrcs:
                    all_ssrcs.append(ssrc_val)
                if current_media == "audio" and ssrc_val not in audio_ssrcs:
                    audio_ssrcs.append(ssrc_val)
                elif current_media == "video" and ssrc_val not in video_ssrcs:
                    video_ssrcs.append(ssrc_val)
        elif line.startswith("a=ssrc-group:") and current_media == "video":
            parts = line.split(":", 1)[1].strip().split()
            if len(parts) >= 2:
                semantics = parts[0].upper()
                sources = [_to_signed_int32(int(s)) for s in parts[1:] if s.isdigit()]
                if sources:
                    ssrc_groups.append({"semantics": semantics, "sources": sources})

    if not ufrag or not pwd or not fingerprints or not all_ssrcs:
        raise TransportError(
            "Generated WebRTC SDP offer is missing required ICE/DTLS/SSRC parameters."
        )

    if video_ssrcs and not any(g.get("semantics") == "SIM" for g in ssrc_groups):
        ssrc_groups.insert(0, {"semantics": "SIM", "sources": [video_ssrcs[0]]})

    primary_ssrc = audio_ssrcs[0] if audio_ssrcs else all_ssrcs[0]
    return {
        "ufrag": ufrag,
        "pwd": pwd,
        "fingerprints": fingerprints,
        "ssrc": primary_ssrc,
        "ssrc-groups": ssrc_groups,
    }


def _prefer_media_payload_type(
    sdp: str,
    *,
    media_prefix: str,
    codec_pattern: str,
    target_pt: int,
) -> str:
    """Rewrite SDP so the matching codec in `media_prefix` uses `target_pt`."""
    target = str(target_pt)
    lines = sdp.splitlines()
    in_section = False
    found_pt: str | None = None
    section_pts: list[str] = []

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("m="):
            in_section = stripped.startswith(media_prefix)
            if in_section:
                section_pts = stripped.split()[3:]
            continue
        if in_section and stripped.startswith("a=rtpmap:"):
            match = re.match(rf"^a=rtpmap:(\d+)\s+{codec_pattern}\b", stripped, re.IGNORECASE)
            if match:
                found_pt = match.group(1)
                break

    if found_pt is None:
        return sdp

    swap_pt = target if target in section_pts and target != found_pt else None
    new_lines: list[str] = []
    in_section = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("m="):
            in_section = stripped.startswith(media_prefix)
            if in_section:
                parts = stripped.split()
                pts = parts[3:]
                mapped: list[str] = []
                for pt in pts:
                    if pt == found_pt:
                        mapped.append(target)
                    elif swap_pt is not None and pt == swap_pt:
                        mapped.append(found_pt)
                    else:
                        mapped.append(pt)
                if target in mapped:
                    mapped = [target] + [pt for pt in mapped if pt != target]
                new_lines.append(" ".join(parts[:3] + mapped))
                continue
        elif in_section:
            pt_match = re.match(r"^(a=(?:rtpmap|fmtp|rtcp-fb):)(\d+)(\s+.*)$", stripped)
            if pt_match:
                prefix, pt, rest = pt_match.groups()
                if prefix == "a=fmtp:":
                    if swap_pt is not None:
                        rest = re.sub(
                            rf"(\bapt=)({re.escape(found_pt)}|{re.escape(swap_pt)})\b",
                            lambda m: f"{m.group(1)}{target if m.group(2) == found_pt else found_pt}",
                            rest,
                        )
                    else:
                        rest = re.sub(rf"(\bapt=){re.escape(found_pt)}\b", rf"\g<1>{target}", rest)
                if pt == found_pt:
                    new_lines.append(f"{prefix}{target}{rest}")
                    continue
                if swap_pt is not None and pt == swap_pt:
                    new_lines.append(f"{prefix}{found_pt}{rest}")
                    continue
                new_lines.append(f"{prefix}{pt}{rest}")
                continue
        new_lines.append(line)

    suffix = "\r\n" if "\r\n" in sdp else "\n"
    trailing = suffix if sdp.endswith(("\r\n", "\n")) else ""
    return suffix.join(new_lines) + trailing


def _prefer_opus_payload_type(sdp: str, target_pt: int = 111) -> str:
    """Rewrite SDP so `opus/48000` uses `target_pt` (111 for Telegram SFU)."""
    return _prefer_media_payload_type(
        sdp,
        media_prefix="m=audio ",
        codec_pattern=r"opus/48000",
        target_pt=target_pt,
    )


def _prefer_video_payload_type(sdp: str, codec_name: str = "VP8", target_pt: int = 96) -> str:
    """Rewrite SDP so `codec_name/90000` uses `target_pt` in `m=video`."""
    return _prefer_media_payload_type(
        sdp,
        media_prefix="m=video ",
        codec_pattern=rf"{re.escape(codec_name)}/90000",
        target_pt=target_pt,
    )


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


_CANDIDATE_TYPE_MAP = {
    "local": "host",
    "stun": "srflx",
    "relayed": "relay",
}


def _append_media_codec_lines(
    sdp_lines: list[str],
    sec: list[str],
    media_obj: Any,
    default_clockrate: int,
) -> None:
    """Append rtpmap/fmtp/rtcp-fb/extmap lines from Telegram media JSON or local SDP."""
    pts = media_obj.get("payload-types") if isinstance(media_obj, dict) else None
    hdrexts = media_obj.get("rtp-hdrexts") if isinstance(media_obj, dict) else None

    if isinstance(pts, list) and pts:
        for pt in pts:
            if not isinstance(pt, dict) or "id" not in pt or "name" not in pt:
                continue
            pt_id = pt["id"]
            name = pt["name"]
            clockrate = pt.get("clockrate", default_clockrate)
            channels = pt.get("channels")
            rtpmap = f"a=rtpmap:{pt_id} {name}/{clockrate}"
            if channels is not None:
                rtpmap += f"/{channels}"
            sdp_lines.append(rtpmap)
            params = pt.get("parameters")
            if isinstance(params, dict) and params:
                fmtp_str = ";".join(f"{k}={v}" for k, v in params.items())
                sdp_lines.append(f"a=fmtp:{pt_id} {fmtp_str}")
            fbs = pt.get("rtcp-fbs")
            if isinstance(fbs, list):
                for fb in fbs:
                    if isinstance(fb, dict) and fb.get("type"):
                        sub = fb.get("subtype")
                        fb_val = f"{fb['type']} {sub}".strip() if sub else str(fb["type"])
                        sdp_lines.append(f"a=rtcp-fb:{pt_id} {fb_val}")
        if isinstance(hdrexts, list):
            for ext in hdrexts:
                if isinstance(ext, dict) and "id" in ext and ext.get("uri"):
                    sdp_lines.append(f"a=extmap:{ext['id']} {ext['uri']}")
        return

    for line in sec[1:]:
        if line.startswith(("a=rtpmap:", "a=fmtp:", "a=rtcp-fb:", "a=extmap:")):
            sdp_lines.append(line)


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
        "a=ice-lite",
        f"a=group:BUNDLE {' '.join(mids)}",
        "a=msid-semantic:WMS *",
    ]

    audio_media = payload.get("audio")
    video_media = payload.get("video")

    for idx, sec in enumerate(m_sections):
        m_line = sec[0]
        is_audio = m_line.startswith("m=audio ")
        is_video = m_line.startswith("m=video ")
        media_obj = audio_media if is_audio else (video_media if is_video else None)
        media_pts = media_obj.get("payload-types") if isinstance(media_obj, dict) else None
        if isinstance(media_pts, list) and media_pts:
            pt_ids = [str(pt["id"]) for pt in media_pts if isinstance(pt, dict) and "id" in pt]
            if pt_ids:
                m_parts = m_line.split()
                m_line = " ".join(m_parts[:3] + pt_ids)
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

        default_clock = _RTP_CLOCK_VIDEO if is_video else 48000
        _append_media_codec_lines(sdp_lines, sec, media_obj, default_clock)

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
            raw_ctype = str(cand.get("type") or "host").lower()
            ctype = _CANDIDATE_TYPE_MAP.get(raw_ctype, raw_ctype)
            generation = str(cand.get("generation") or "0")
            cand_line = (
                f"a=candidate:{foundation} {component} {protocol} {priority} "
                f"{ip} {port} typ {ctype}"
            )
            if protocol == "tcp":
                tcptype = str(cand.get("tcptype") or "passive").lower()
                cand_line += f" tcptype {tcptype}"
            cand_line += f" generation {generation}"
            sdp_lines.append(cand_line)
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
    ssrc: int = 0
    remote_sdp: str = ""
    connected: bool = False
    audio_frames_sent: int = 0
    video_frames_sent: int = 0
    audio_bytes_sent: int = 0
    video_bytes_sent: int = 0
    audio_frames_received: int = 0
    video_frames_received: int = 0
    dropped_audio_frames: int = 0
    dropped_video_frames: int = 0
    last_error: str | None = None
    connected_event: asyncio.Event = field(default_factory=asyncio.Event)
    failed_event: asyncio.Event = field(default_factory=asyncio.Event)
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
        dtls_state = "unknown"
        audio_sender_ready = False
        get_senders = getattr(session.pc, "getSenders", None)
        if callable(get_senders):
            for sender in get_senders():
                track = getattr(sender, "track", None)
                if getattr(track, "kind", None) == "audio":
                    dtls_transport = getattr(sender, "transport", None)
                    dtls_state = str(getattr(dtls_transport, "state", "unknown"))
                    audio_sender_ready = dtls_state == "connected"
                    break
        audio_queue = getattr(session.audio_track, "queue", None)
        return {
            "connected": session.connected,
            "ssrc": session.ssrc,
            "connection_state": str(getattr(session.pc, "connectionState", "unknown")),
            "ice_connection_state": str(getattr(session.pc, "iceConnectionState", "unknown")),
            "ice_gathering_state": str(getattr(session.pc, "iceGatheringState", "unknown")),
            "dtls_state": dtls_state,
            "audio_sender_ready": audio_sender_ready,
            "audio_frames_queued": audio_queue.qsize() if audio_queue is not None else 0,
            "audio_frames_transmitted": int(getattr(session.audio_track, "frames_emitted", 0)),
            "audio_frames_sent": session.audio_frames_sent,
            "video_frames_sent": session.video_frames_sent,
            "audio_bytes_sent": session.audio_bytes_sent,
            "video_bytes_sent": session.video_bytes_sent,
            "audio_frames_received": session.audio_frames_received,
            "video_frames_received": session.video_frames_received,
            "dropped_audio_frames": session.dropped_audio_frames,
            "dropped_video_frames": session.dropped_video_frames,
            "last_transport_error": session.last_error,
        }

    def get_session_ssrc(self, chat_id: int) -> int:
        """Return the primary signed int32 SSRC for `chat_id`, or 0 if not found."""
        session = self._sessions.get(chat_id)
        return session.ssrc if session is not None else 0

    def has_video_session(self, chat_id: int) -> bool:
        """Return True if `chat_id` has an active negotiated video track."""
        session = self._sessions.get(chat_id)
        return session is not None and session.video_track is not None

    def read_incoming_audio(self, chat_id: int) -> bytes | None:
        """Pop the oldest buffered incoming PCM frame for `chat_id`, if any."""
        session = self._sessions.get(chat_id)
        if session is None or not session.incoming_audio:
            return None
        return session.incoming_audio.popleft()

    async def create_offer(
        self,
        chat_id: int,
        audio_config: AudioConfig,
        video_config: VideoConfig | None = None,
    ) -> str:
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

        video_track: Any | None = None
        if video_config is not None and video_config.enabled:
            VideoTrackCls = _make_video_track_class(aiortc, av)
            video_track = VideoTrackCls(
                width=video_config.width,
                height=video_config.height,
                fps=video_config.fps,
                max_queue_size=self._max_video_frames,
            )

        config = (
            aiortc.RTCConfiguration(iceServers=self._ice_servers)
            if self._ice_servers is not None
            else aiortc.RTCConfiguration()
        )
        pc = aiortc.RTCPeerConnection(configuration=config)

        try:
            pc.addTrack(audio_track)
            if video_track is not None:
                pc.addTrack(video_track)
            offer = await asyncio.wait_for(pc.createOffer(), timeout=self._timeout)
            offer_sdp = _prefer_opus_payload_type(str(offer.sdp), target_pt=111)
            if video_track is not None:
                offer_sdp = _prefer_video_payload_type(offer_sdp, codec_name="VP8", target_pt=96)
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
            video_track=video_track,
            local_sdp=local_sdp,
            offer_json=offer_json,
            ssrc=int(params["ssrc"]),
            incoming_audio=deque(maxlen=self._max_audio_frames),
        )
        self._install_pc_callbacks(session, av)
        self._sessions[chat_id] = session
        return offer_json

    def _install_pc_callbacks(self, session: _WebRTCSession, av: Any) -> None:
        pc = session.pc
        chat_id = session.chat_id

        @pc.on("connectionstatechange")  # type: ignore[untyped-decorator]
        async def _on_conn_state() -> None:
            state = str(getattr(pc, "connectionState", "unknown"))
            if state == "connected":
                session.connected = True
                session.failed_event.clear()
                session.connected_event.set()
            elif state in {"failed", "closed", "disconnected"}:
                session.connected = False
                session.connected_event.clear()
                if state in {"failed", "closed"}:
                    session.failed_event.set()
                if state in {"failed", "disconnected"}:
                    logger.warning("WebRTC connectionState for chat_id=%s -> %s", chat_id, state)
            logger.debug("WebRTC connectionState for chat_id=%s -> %s", chat_id, state)
            if self._on_connection_state_change is not None:
                res = self._on_connection_state_change(chat_id, state)
                if asyncio.iscoroutine(res):
                    await res

        @pc.on("track")  # type: ignore[untyped-decorator]
        def _on_track(track: Any) -> None:
            kind = getattr(track, "kind", None)
            if kind == "video":

                async def _recv_video() -> None:
                    while True:
                        try:
                            await track.recv()
                            session.video_frames_received += 1
                        except Exception:
                            break

                session.receiver_tasks.append(asyncio.create_task(_recv_video()))
                return

            if kind != "audio":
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

    async def wait_connected(self, chat_id: int, timeout: float | None = None) -> bool:
        """Wait for ICE+DTLS connectionState == 'connected' for `chat_id`."""
        session = self._sessions.get(chat_id)
        if session is None:
            raise TransportError(f"No WebRTC session found for chat_id={chat_id}.")
        conn_state = str(getattr(session.pc, "connectionState", ""))
        if conn_state == "connected":
            session.connected_event.set()
            return True
        if conn_state in {"failed", "closed"}:
            return False
        wait_timeout = self._timeout if timeout is None else timeout
        conn_task = asyncio.create_task(session.connected_event.wait())
        fail_task = asyncio.create_task(session.failed_event.wait())
        try:
            done, pending = await asyncio.wait(
                {conn_task, fail_task},
                timeout=wait_timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
            return conn_task in done and session.connected_event.is_set()
        except Exception:
            for task in (conn_task, fail_task):
                if not task.done():
                    task.cancel()
            raise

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
            session.last_error = str(exc)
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
                "join the call with video enabled or pass include_video=True."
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
            self.frames_emitted = 0
            self.queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=max_queue_size)

        async def recv(self) -> Any:
            if self.readyState != "live":
                raise aiortc.MediaStreamError

            loop = asyncio.get_running_loop()
            if self._start_time is None:
                self._start_time = loop.time()

            # Allow a 2.5x frame-duration grace window before injecting silence so
            # minor upstream pacing jitter does not insert spurious silence gaps.
            target_time = self._start_time + ((self._pts + self._samples) / self._sample_rate)
            grace_timeout = max(
                self._frame_duration * 2.5,
                (target_time - loop.time()) + (self._frame_duration * 1.5),
            )
            try:
                pcm_bytes = await asyncio.wait_for(self.queue.get(), timeout=grace_timeout)
                self.frames_emitted += 1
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

            now = loop.time()
            target_time = self._start_time + (self._pts / self._sample_rate)
            delay = target_time - now
            if delay > 0:
                await asyncio.sleep(delay)
            elif delay < -(self._frame_duration * 5):
                # Resync clock after long pause/stalls to avoid burst-draining.
                self._start_time = now - (self._pts / self._sample_rate)
            return frame

    return _QueuedAudioStreamTrack


def _update_yuv_plane(plane: Any, data: bytes, row_bytes: int, rows: int) -> None:
    """Copy tightly-packed plane bytes into a PyAV VideoPlane, padding stride if needed."""
    line_size = int(getattr(plane, "line_size", row_bytes))
    if line_size == row_bytes:
        plane.update(data)
        return
    padded = bytearray(line_size * rows)
    for row in range(rows):
        src_start = row * row_bytes
        dst_start = row * line_size
        padded[dst_start:dst_start + row_bytes] = data[src_start:src_start + row_bytes]
    plane.update(bytes(padded))


def _make_video_track_class(aiortc: Any, av: Any) -> type[Any]:
    class _QueuedVideoStreamTrack(aiortc.MediaStreamTrack):  # type: ignore[misc]
        kind = "video"

        def __init__(
            self,
            *,
            width: int,
            height: int,
            fps: int,
            max_queue_size: int,
        ) -> None:
            super().__init__()
            self._width = width
            self._height = height
            self._fps = fps
            self._frame_interval = 1.0 / fps
            self._pts_step = _RTP_CLOCK_VIDEO // fps
            self._pts = 0
            self._start_time: float | None = None
            self.queue: asyncio.Queue[tuple[bytes, int, int]] = asyncio.Queue(
                maxsize=max_queue_size
            )

        def _black_yuv420p(self) -> tuple[bytes, int, int]:
            w, h = self._width, self._height
            y_size = w * h
            uv_size = y_size // 4
            return (b"\x10" * y_size) + (b"\x80" * (uv_size * 2)), w, h

        async def recv(self) -> Any:
            if self.readyState != "live":
                raise aiortc.MediaStreamError

            loop = asyncio.get_running_loop()
            if self._start_time is None:
                self._start_time = loop.time()

            target_time = self._start_time + ((self._pts + self._pts_step) / _RTP_CLOCK_VIDEO)
            grace_timeout = max(
                self._frame_interval * 2.5,
                (target_time - loop.time()) + (self._frame_interval * 1.5),
            )
            try:
                yuv_bytes, w, h = await asyncio.wait_for(self.queue.get(), timeout=grace_timeout)
            except asyncio.TimeoutError:
                yuv_bytes, w, h = self._black_yuv420p()

            y_size = w * h
            uv_size = y_size // 4
            expected_size = y_size + (2 * uv_size)
            if len(yuv_bytes) < expected_size:
                yuv_bytes = yuv_bytes + b"\x80" * (expected_size - len(yuv_bytes))

            frame = av.VideoFrame(width=w, height=h, format="yuv420p")
            _update_yuv_plane(frame.planes[0], yuv_bytes[:y_size], w, h)
            _update_yuv_plane(
                frame.planes[1], yuv_bytes[y_size:y_size + uv_size], w // 2, h // 2
            )
            _update_yuv_plane(
                frame.planes[2],
                yuv_bytes[y_size + uv_size:expected_size],
                w // 2,
                h // 2,
            )
            frame.pts = self._pts
            frame.time_base = Fraction(1, _RTP_CLOCK_VIDEO)
            self._pts += self._pts_step

            now = loop.time()
            target_time = self._start_time + (self._pts / _RTP_CLOCK_VIDEO)
            delay = target_time - now
            if delay > 0:
                await asyncio.sleep(delay)
            elif delay < -(self._frame_interval * 5):
                self._start_time = now - (self._pts / _RTP_CLOCK_VIDEO)
            return frame

    return _QueuedVideoStreamTrack
