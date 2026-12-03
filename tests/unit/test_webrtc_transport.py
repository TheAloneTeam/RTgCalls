"""Unit tests for Telegram WebRTC DataJSON/SDP conversion and transport guards."""

from __future__ import annotations

import asyncio
import json
import logging
import unittest
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

from rtgcalls import (
    AiortcWebRTCTransport,
    AudioConfig,
    ExternalWebRTCTransport,
    RTgCalls,
    TransportError,
    VideoConfig,
    get_capabilities,
    is_webrtc_available,
)
from rtgcalls.adapters import MockTelegramAdapter
from rtgcalls.engine import (
    LoopbackTransport,
    build_sdp_answer_from_telegram,
    extract_telegram_offer_params,
    sdp_to_telegram_transport,
)
from rtgcalls.engine.webrtc_transport import _WebRTCSession
from rtgcalls.utils.logging import configure_logging


def _sdp(*lines: str) -> str:
    return "\r\n".join(lines) + "\r\n"


SAMPLE_LOCAL_SDP = _sdp(
    "v=0",
    "o=- 4005211222 4005211222 IN IP4 0.0.0.0",
    "s=-",
    "t=0 0",
    "a=group:BUNDLE 0",
    "m=audio 9 UDP/TLS/RTP/SAVPF 96",
    "c=IN IP4 0.0.0.0",
    "a=sendrecv",
    "a=mid:0",
    "a=rtcp-mux",
    "a=ssrc:1424684514 cname:test-cname",
    "a=rtpmap:96 opus/48000/2",
    "a=ice-ufrag:7KG8",
    "a=ice-pwd:GFAO8mrmVNtH1VHkgIjHFj",
    (
        "a=fingerprint:sha-256 "
        "BC:F7:30:7D:17:6F:3B:E8:28:75:08:79:5A:D0:A0:F9:"
        "BB:54:F2:36:05:BC:38:C3:52:19:E9:AC:C9:0E:28:D4"
    ),
    "a=setup:actpass",
)


class TestWebRTCTransportUnit(unittest.IsolatedAsyncioTestCase):
    def test_extract_telegram_offer_params(self) -> None:
        params = extract_telegram_offer_params(SAMPLE_LOCAL_SDP)
        self.assertEqual(params["ufrag"], "7KG8")
        self.assertEqual(params["pwd"], "GFAO8mrmVNtH1VHkgIjHFj")
        self.assertEqual(params["ssrc"], 1424684514)
        self.assertEqual(len(params["fingerprints"]), 1)
        self.assertEqual(params["fingerprints"][0]["hash"], "sha-256")
        self.assertEqual(params["fingerprints"][0]["setup"], "active")

    def test_extract_telegram_offer_params_missing_fields_raises(self) -> None:
        with self.assertRaises(TransportError):
            extract_telegram_offer_params("v=0\r\nm=audio 9 UDP/TLS/RTP/SAVPF 96\r\n")

    def test_build_sdp_answer_from_telegram_and_roundtrip(self) -> None:
        telegram_answer = {
            "transport": {
                "ufrag": "remUfrag",
                "pwd": "remPwd1234567890123456",
                "fingerprints": [
                    {
                        "hash": "sha-256",
                        "setup": "passive",
                        "fingerprint": (
                            "AA:BB:CC:DD:EE:FF:00:11:22:33:44:55:66:77:88:99:"
                            "AA:BB:CC:DD:EE:FF:00:11:22:33:44:55:66:77:88:99"
                        ),
                    }
                ],
                "candidates": [
                    {
                        "generation": "0",
                        "component": "1",
                        "protocol": "udp",
                        "port": "1400",
                        "ip": "149.154.167.220",
                        "foundation": "1",
                        "id": "1",
                        "priority": "2130706431",
                        "type": "host",
                        "network": "0",
                    }
                ],
            }
        }
        sdp = build_sdp_answer_from_telegram(SAMPLE_LOCAL_SDP, json.dumps(telegram_answer))
        self.assertIn("a=ice-ufrag:remUfrag", sdp)
        self.assertIn("a=ice-pwd:remPwd1234567890123456", sdp)
        self.assertIn("a=setup:passive", sdp)
        self.assertIn("a=candidate:1 1 udp 2130706431 149.154.167.220 1400 typ host generation 0", sdp)
        self.assertIn("a=rtpmap:96 opus/48000/2", sdp)

        parsed = sdp_to_telegram_transport(sdp)
        self.assertEqual(parsed["ufrag"], "remUfrag")
        self.assertEqual(len(parsed["candidates"]), 1)
        self.assertEqual(parsed["candidates"][0]["ip"], "149.154.167.220")

    def test_build_sdp_answer_invalid_json_raises(self) -> None:
        with self.assertRaises(TransportError):
            build_sdp_answer_from_telegram(SAMPLE_LOCAL_SDP, "{not-json")
        with self.assertRaises(TransportError):
            build_sdp_answer_from_telegram(SAMPLE_LOCAL_SDP, json.dumps({"transport": {}}))

    async def test_external_placeholder_transport_always_raises(self) -> None:
        transport = ExternalWebRTCTransport()
        with self.assertRaises(TransportError):
            await transport.create_offer(1, AudioConfig())
        with self.assertRaises(TransportError):
            await transport.set_answer(1, "{}")
        with self.assertRaises(TransportError):
            await transport.send_audio_frame(1, b"\x00" * 3840, AudioConfig())
        with self.assertRaises(TransportError):
            await transport.send_video_frame(1, b"\x00" * 16, VideoConfig())

    async def test_aiortc_missing_dependency_raises_actionable_error(self) -> None:
        transport = AiortcWebRTCTransport()
        with (
            patch(
                "rtgcalls.engine.webrtc_transport._require_webrtc",
                side_effect=TransportError("missing aiortc"),
            ),
            self.assertRaises(TransportError),
        ):
            await transport.create_offer(100, AudioConfig())

    def test_capabilities_reports_webrtc_availability(self) -> None:
        caps = get_capabilities()
        self.assertEqual(caps.live_webrtc_transport_bundled, is_webrtc_available())

    async def test_connecting_state_does_not_drop_ready_session(self) -> None:
        handlers: dict[str, Any] = {}

        class FakePC:
            connectionState = "connecting"

            def on(self, event: str) -> Any:
                def _wrap(fn: Any) -> Any:
                    handlers[event] = fn
                    return fn
                return _wrap

        transport = AiortcWebRTCTransport()
        session = _WebRTCSession(
            chat_id=-100123,
            pc=FakePC(),
            audio_track=SimpleNamespace(queue=asyncio.Queue(maxsize=10)),
            video_track=None,
            local_sdp="v=0",
            offer_json="{}",
            connected=True,
        )
        transport._install_pc_callbacks(session, SimpleNamespace())
        transport._sessions[-100123] = session

        await handlers["connectionstatechange"]()
        self.assertTrue(session.connected)
        await transport.send_audio_frame(-100123, b"\x00" * 3840, AudioConfig())
        self.assertEqual(session.audio_frames_sent, 1)

        session.pc.connectionState = "failed"
        await handlers["connectionstatechange"]()
        self.assertFalse(session.connected)

    def test_prefer_opus_payload_type_rewrites_to_111(self) -> None:
        from rtgcalls.engine.webrtc_transport import _prefer_opus_payload_type

        sdp = _sdp(
            "v=0",
            "m=audio 9 UDP/TLS/RTP/SAVPF 96 97 0 8",
            "a=rtpmap:96 opus/48000/2",
            "a=fmtp:96 minptime=10;useinbandfec=1",
            "a=rtcp-fb:96 transport-cc",
            "a=rtpmap:97 red/48000/2",
        )
        rewritten = _prefer_opus_payload_type(sdp, target_pt=111)
        self.assertIn("m=audio 9 UDP/TLS/RTP/SAVPF 111 97 0 8", rewritten)
        self.assertIn("a=rtpmap:111 opus/48000/2", rewritten)
        self.assertIn("a=fmtp:111 minptime=10;useinbandfec=1", rewritten)
        self.assertIn("a=rtcp-fb:111 transport-cc", rewritten)
        self.assertIn("a=rtpmap:97 red/48000/2", rewritten)

    def test_extract_telegram_offer_params_wraps_unsigned_ssrc_to_int32(self) -> None:
        sdp = SAMPLE_LOCAL_SDP.replace("a=ssrc:1424684514", "a=ssrc:3000000000")
        params = extract_telegram_offer_params(sdp)
        self.assertEqual(params["ssrc"], 3000000000 - 0x100000000)

    def test_build_sdp_answer_parses_telegram_audio_payload_types(self) -> None:
        telegram_answer = {
            "transport": {
                "ufrag": "remUfrag",
                "pwd": "remPwd1234567890123456",
                "fingerprints": [
                    {
                        "hash": "sha-256",
                        "setup": "passive",
                        "fingerprint": (
                            "AA:BB:CC:DD:EE:FF:00:11:22:33:44:55:66:77:88:99:"
                            "AA:BB:CC:DD:EE:FF:00:11:22:33:44:55:66:77:88:99"
                        ),
                    }
                ],
                "candidates": [
                    {
                        "generation": "0",
                        "component": "1",
                        "protocol": "udp",
                        "port": "32000",
                        "ip": "91.108.9.33",
                        "foundation": "1",
                        "id": "1",
                        "priority": "2130706431",
                        "type": "local",
                        "network": "0",
                    }
                ],
            },
            "audio": {
                "payload-types": [
                    {
                        "id": 111,
                        "name": "opus",
                        "clockrate": 48000,
                        "channels": 2,
                        "parameters": {"minptime": "10", "useinbandfec": "1"},
                        "rtcp-fbs": [{"type": "transport-cc"}],
                    }
                ],
                "rtp-hdrexts": [
                    {"id": 1, "uri": "urn:ietf:params:rtp-hdrext:ssrc-audio-level"}
                ],
            },
        }
        sdp = build_sdp_answer_from_telegram(SAMPLE_LOCAL_SDP, json.dumps(telegram_answer))
        self.assertIn("m=audio 9 UDP/TLS/RTP/SAVPF 111", sdp)
        self.assertIn("a=rtpmap:111 opus/48000/2", sdp)
        self.assertIn("a=fmtp:111 minptime=10;useinbandfec=1", sdp)
        self.assertIn("a=rtcp-fb:111 transport-cc", sdp)
        self.assertIn("a=extmap:1 urn:ietf:params:rtp-hdrext:ssrc-audio-level", sdp)
        self.assertIn("typ host", sdp)

    def test_configure_logging_respects_existing_level(self) -> None:
        rtg_logger = logging.getLogger("rtgcalls")
        old_level = rtg_logger.level
        try:
            rtg_logger.setLevel(logging.ERROR)
            configure_logging()
            self.assertEqual(rtg_logger.level, logging.ERROR)
        finally:
            rtg_logger.setLevel(old_level)

    def test_extract_telegram_offer_params_with_video_ssrc_groups(self) -> None:
        sdp = _sdp(
            SAMPLE_LOCAL_SDP.strip(),
            "m=video 9 UDP/TLS/RTP/SAVPF 96 97",
            "c=IN IP4 0.0.0.0",
            "a=mid:1",
            "a=rtpmap:96 VP8/90000",
            "a=ssrc:3000000001 cname:video-cname",
            "a=ssrc:3000000002 cname:video-rtx",
            "a=ssrc-group:FID 3000000001 3000000002",
        )
        params = extract_telegram_offer_params(sdp)
        self.assertEqual(params["ssrc"], 1424684514)
        self.assertEqual(
            params["ssrc-groups"],
            [
                {"semantics": "SIM", "sources": [3000000001 - 0x100000000]},
                {
                    "semantics": "FID",
                    "sources": [3000000001 - 0x100000000, 3000000002 - 0x100000000],
                },
            ],
        )

    def test_prefer_video_payload_type_rewrites_to_96(self) -> None:
        from rtgcalls.engine.webrtc_transport import _prefer_video_payload_type

        sdp = _sdp(
            "v=0",
            "m=video 9 UDP/TLS/RTP/SAVPF 97 98",
            "a=rtpmap:97 VP8/90000",
            "a=rtcp-fb:97 nack",
            "a=rtpmap:98 H264/90000",
        )
        rewritten = _prefer_video_payload_type(sdp, codec_name="VP8", target_pt=96)
        self.assertIn("m=video 9 UDP/TLS/RTP/SAVPF 96 98", rewritten)
        self.assertIn("a=rtpmap:96 VP8/90000", rewritten)
        self.assertIn("a=rtcp-fb:96 nack", rewritten)

    def test_build_sdp_answer_parses_video_payload_types_and_tcp_candidate(self) -> None:
        local_av_sdp = _sdp(
            SAMPLE_LOCAL_SDP.strip(),
            "m=video 9 UDP/TLS/RTP/SAVPF 96",
            "c=IN IP4 0.0.0.0",
            "a=mid:1",
            "a=rtpmap:96 VP8/90000",
        )
        telegram_answer = {
            "transport": {
                "ufrag": "remUfrag",
                "pwd": "remPwd1234567890123456",
                "fingerprints": [
                    {
                        "hash": "sha-256",
                        "setup": "passive",
                        "fingerprint": (
                            "AA:BB:CC:DD:EE:FF:00:11:22:33:44:55:66:77:88:99:"
                            "AA:BB:CC:DD:EE:FF:00:11:22:33:44:55:66:77:88:99"
                        ),
                    }
                ],
                "candidates": [
                    {
                        "generation": "0",
                        "component": "1",
                        "protocol": "tcp",
                        "port": "32000",
                        "ip": "91.108.9.33",
                        "foundation": "1",
                        "priority": "2130706431",
                        "type": "local",
                        "tcptype": "passive",
                    }
                ],
            },
            "audio": {
                "payload-types": [
                    {"id": 111, "name": "opus", "clockrate": 48000, "channels": 2}
                ]
            },
            "video": {
                "payload-types": [
                    {
                        "id": 96,
                        "name": "VP8",
                        "clockrate": 90000,
                        "rtcp-fbs": [{"type": "nack", "subtype": "pli"}],
                    }
                ],
                "rtp-hdrexts": [
                    {"id": 2, "uri": "http://www.webrtc.org/experiments/rtp-hdrext/abs-send-time"}
                ],
            },
        }
        sdp = build_sdp_answer_from_telegram(local_av_sdp, json.dumps(telegram_answer))
        self.assertIn("m=video 9 UDP/TLS/RTP/SAVPF 96", sdp)
        self.assertIn("a=rtpmap:96 VP8/90000", sdp)
        self.assertIn("a=rtcp-fb:96 nack pli", sdp)
        self.assertIn(
            "a=extmap:2 http://www.webrtc.org/experiments/rtp-hdrext/abs-send-time", sdp
        )
        self.assertIn("typ host tcptype passive generation 0", sdp)

    async def test_send_video_frame_queues_when_video_track_attached(self) -> None:
        transport = AiortcWebRTCTransport(max_video_frames=4)
        session = _WebRTCSession(
            chat_id=-100456,
            pc=SimpleNamespace(connectionState="connected"),
            audio_track=SimpleNamespace(queue=asyncio.Queue(maxsize=10)),
            video_track=SimpleNamespace(queue=asyncio.Queue(maxsize=4)),
            local_sdp="v=0",
            offer_json="{}",
            connected=True,
        )
        transport._sessions[-100456] = session
        self.assertTrue(transport.has_video_session(-100456))

        cfg = VideoConfig(width=640, height=360, fps=30)
        yuv = b"\x10" * cfg.frame_size_bytes
        await transport.send_video_frame(-100456, yuv, cfg)
        stats = transport.get_session_stats(-100456)
        self.assertEqual(stats["video_frames_sent"], 1)
        self.assertEqual(stats["video_bytes_sent"], len(yuv))

    async def test_client_audio_then_video_upgrade_negotiates_video_and_toggles_flag(self) -> None:
        adapter = MockTelegramAdapter()
        transport = LoopbackTransport()
        app = RTgCalls(adapter, transport=transport)
        await app.start()
        try:
            await app.join_group_call(-100999, video_stopped=True)
            self.assertTrue(adapter.joined_calls[-100999]["video_stopped"])
            offer_audio = json.loads(transport.sessions[-100999].local_sdp)
            self.assertEqual(offer_audio["ssrc-groups"], [])

            with (
                patch("rtgcalls.client.validate_source", return_value="https://example.com/sample.mp4"),
                patch(
                    "rtgcalls.stream.CallStreamController.start_track",
                    new_callable=AsyncMock,
                ),
            ):
                await app.play(-100999, "https://example.com/sample.mp4", include_video=True)
            self.assertFalse(adapter.joined_calls[-100999]["video_stopped"])
            offer_video = json.loads(transport.sessions[-100999].local_sdp)
            self.assertEqual(len(offer_video["ssrc-groups"]), 1)
            self.assertEqual(offer_video["ssrc-groups"][0]["semantics"], "SIM")

            await app.stop_playback(-100999)
            self.assertTrue(adapter.joined_calls[-100999]["video_stopped"])
        finally:
            await app.stop()

    def test_prefer_video_payload_type_updates_rtx_apt_reference(self) -> None:
        from rtgcalls.engine.webrtc_transport import _prefer_video_payload_type

        sdp = _sdp(
            "v=0",
            "m=video 9 UDP/TLS/RTP/SAVPF 96 98 99",
            "a=rtpmap:96 H264/90000",
            "a=rtpmap:98 VP8/90000",
            "a=rtpmap:99 rtx/90000",
            "a=fmtp:99 apt=98",
        )
        rewritten = _prefer_video_payload_type(sdp, codec_name="VP8", target_pt=96)
        self.assertIn("a=rtpmap:96 VP8/90000", rewritten)
        self.assertIn("a=rtpmap:98 H264/90000", rewritten)
        self.assertIn("a=fmtp:99 apt=96", rewritten)

    async def test_wait_connected_and_transport_disconnected_event(self) -> None:
        transport = AiortcWebRTCTransport(max_audio_frames=4)
        with self.assertRaises(TransportError):
            await transport.wait_connected(-100111, timeout=0.05)

        session = _WebRTCSession(
            chat_id=-100111,
            pc=SimpleNamespace(connectionState="connecting"),
            audio_track=SimpleNamespace(queue=asyncio.Queue(maxsize=4)),
            video_track=None,
            local_sdp="v=0",
            offer_json="{}",
            connected=True,
        )
        transport._sessions[-100111] = session
        self.assertFalse(await transport.wait_connected(-100111, timeout=0.05))
        session.pc.connectionState = "connected"
        self.assertTrue(await transport.wait_connected(-100111, timeout=0.05))

        adapter = MockTelegramAdapter()
        app = RTgCalls(adapter, transport=LoopbackTransport())
        disconnected: list[tuple[int, str]] = []

        @app.on_transport_disconnected
        async def _on_disc(_client: Any, cid: int, state: str) -> None:
            disconnected.append((cid, state))

        await app.start()
        try:
            await app.join_group_call(-100111)
            await app._on_transport_connection_state(-100111, "failed")
            self.assertEqual(disconnected, [(-100111, "failed")])
        finally:
            await app.stop()

    async def test_audio_stream_read_frame_waits_cleanly_while_paused(self) -> None:
        from rtgcalls.audio import AudioStream
        from rtgcalls.config import BufferConfig

        stream = AudioStream(
            __file__,
            AudioConfig(),
            BufferConfig(read_timeout_seconds=0.05),
        )
        await stream.pause()

        async def _resume_and_push() -> None:
            await asyncio.sleep(0.12)
            await stream._queue.put(b"\x01\x02" * 10)
            await stream.resume()

        task = asyncio.create_task(_resume_and_push())
        frame = await stream.read_frame()
        await task
        self.assertEqual(frame, b"\x01\x02" * 10)

    def test_extract_telegram_offer_params_deduplicates_fingerprints_and_sets_ice_lite(self) -> None:
        sdp = _sdp(
            SAMPLE_LOCAL_SDP.strip(),
            "m=video 9 UDP/TLS/RTP/SAVPF 96",
            "c=IN IP4 0.0.0.0",
            "a=mid:1",
            (
                "a=fingerprint:sha-256 "
                "BC:F7:30:7D:17:6F:3B:E8:28:75:08:79:5A:D0:A0:F9:"
                "BB:54:F2:36:05:BC:38:C3:52:19:E9:AC:C9:0E:28:D4"
            ),
            "a=rtpmap:96 VP8/90000",
            "a=ssrc:123456789 cname:video-cname",
        )
        params = extract_telegram_offer_params(sdp)
        self.assertEqual(len(params["fingerprints"]), 1)

        telegram_answer = {
            "transport": {
                "ufrag": "remUfrag",
                "pwd": "remPwd1234567890123456",
                "fingerprints": [
                    {
                        "hash": "sha-256",
                        "setup": "passive",
                        "fingerprint": (
                            "AA:BB:CC:DD:EE:FF:00:11:22:33:44:55:66:77:88:99:"
                            "AA:BB:CC:DD:EE:FF:00:11:22:33:44:55:66:77:88:99"
                        ),
                    }
                ],
                "candidates": [],
            }
        }
        answer_sdp = build_sdp_answer_from_telegram(sdp, json.dumps(telegram_answer))
        self.assertIn("a=ice-lite", answer_sdp)

    async def test_wait_connected_fails_fast_on_failed_state(self) -> None:
        handlers: dict[str, Any] = {}

        class FakePC:
            connectionState = "connecting"

            def on(self, event: str) -> Any:
                def _wrap(fn: Any) -> Any:
                    handlers[event] = fn
                    return fn
                return _wrap

        transport = AiortcWebRTCTransport(max_audio_frames=4)
        session = _WebRTCSession(
            chat_id=-100222,
            pc=FakePC(),
            audio_track=SimpleNamespace(queue=asyncio.Queue(maxsize=4)),
            video_track=None,
            local_sdp="v=0",
            offer_json="{}",
            connected=True,
        )
        transport._install_pc_callbacks(session, SimpleNamespace())
        transport._sessions[-100222] = session

        async def _fail_soon() -> None:
            await asyncio.sleep(0.02)
            session.pc.connectionState = "failed"
            await handlers["connectionstatechange"]()

        task = asyncio.create_task(_fail_soon())
        result = await transport.wait_connected(-100222, timeout=5.0)
        await task
        self.assertFalse(result)

    async def test_play_unmutes_previously_muted_session(self) -> None:
        adapter = MockTelegramAdapter()
        app = RTgCalls(adapter, transport=LoopbackTransport())
        await app.start()
        try:
            await app.join_group_call(-100333, muted=True)
            self.assertTrue(adapter.joined_calls[-100333]["muted"])
            with (
                patch("rtgcalls.client.validate_source", return_value="https://example.com/a.mp3"),
                patch("rtgcalls.stream.CallStreamController.start_track", new_callable=AsyncMock),
            ):
                await app.play(-100333, "https://example.com/a.mp3", muted=False)
            self.assertFalse(adapter.joined_calls[-100333]["muted"])
        finally:
            await app.stop()

    async def test_diagnose_audio_path_stages(self) -> None:
        adapter = MockTelegramAdapter()
        app = RTgCalls(adapter, transport=LoopbackTransport())
        await app.start()
        try:
            await app.join_group_call(-100444, muted=True)
            diag_muted = app.diagnose_audio_path(-100444)
            self.assertEqual(diag_muted["stage"], "muted_in_call")

            await app.unmute(-100444)
            diag_idle = app.diagnose_audio_path(-100444)
            self.assertEqual(diag_idle["stage"], "joined_no_frames_produced")

            sess = app._sessions[-100444]
            sess.controller._audio_frames_produced = 5
            sess.controller._audio_frames_sent = 5
            diag_unverified = app.diagnose_audio_path(-100444)
            self.assertEqual(
                diag_unverified["stage"],
                "outgoing_media_observed_remote_unverified",
            )
            diag_confirmed = app.diagnose_audio_path(-100444, remote_confirmed=True)
            self.assertEqual(diag_confirmed["stage"], "remote_playback_confirmed")
        finally:
            await app.stop()


if __name__ == "__main__":
    unittest.main()
