"""Unit tests for Telegram WebRTC DataJSON/SDP conversion and transport guards."""

from __future__ import annotations

import asyncio
import json
import unittest
from typing import Any
from unittest.mock import patch

from rtgcalls import (
    AiortcWebRTCTransport,
    AudioConfig,
    ExternalWebRTCTransport,
    TransportError,
    VideoConfig,
    get_capabilities,
    is_webrtc_available,
)
from rtgcalls.engine import (
    build_sdp_answer_from_telegram,
    extract_telegram_offer_params,
    sdp_to_telegram_transport,
)

SAMPLE_LOCAL_SDP = "\r\n".join(
    [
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
        "a=fingerprint:sha-256 "
        "BC:F7:30:7D:17:6F:3B:E8:28:75:08:79:5A:D0:A0:F9:"
        "BB:54:F2:36:05:BC:38:C3:52:19:E9:AC:C9:0E:28:D4",
        "a=setup:actpass",
        "",
    ]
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
        with patch(
            "rtgcalls.engine.webrtc_transport._require_webrtc",
            side_effect=TransportError("missing aiortc"),
        ):
            with self.assertRaises(TransportError):
                await transport.create_offer(100, AudioConfig())

    def test_capabilities_reports_webrtc_availability(self) -> None:
        caps = get_capabilities()
        self.assertEqual(caps.live_webrtc_transport_bundled, is_webrtc_available())

    async def test_connecting_state_does_not_drop_ready_session(self) -> None:
        from types import SimpleNamespace
        from rtgcalls.engine.webrtc_transport import _WebRTCSession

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

        sdp = "\r\n".join(
            [
                "v=0",
                "m=audio 9 UDP/TLS/RTP/SAVPF 96 97 0 8",
                "a=rtpmap:96 opus/48000/2",
                "a=fmtp:96 minptime=10;useinbandfec=1",
                "a=rtcp-fb:96 transport-cc",
                "a=rtpmap:97 red/48000/2",
                "",
            ]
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

    def test_configure_logging_respects_existing_level(self) -> None:
        import logging
        from rtgcalls.utils.logging import configure_logging

        rtg_logger = logging.getLogger("rtgcalls")
        old_level = rtg_logger.level
        try:
            rtg_logger.setLevel(logging.ERROR)
            configure_logging()
            self.assertEqual(rtg_logger.level, logging.ERROR)
        finally:
            rtg_logger.setLevel(old_level)


if __name__ == "__main__":
    unittest.main()
