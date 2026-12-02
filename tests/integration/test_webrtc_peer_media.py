"""Controlled WebRTC peer-to-peer integration tests verifying real DTLS-SRTP/Opus media."""

from __future__ import annotations

import asyncio
import json
import math
import struct
import unittest
from fractions import Fraction

from rtgcalls import AiortcWebRTCTransport, AudioConfig, TransportError, is_webrtc_available
from rtgcalls.engine import sdp_to_telegram_transport


def _generate_sine_pcm16(
    freq_hz: float = 440.0,
    sample_rate: int = 48000,
    channels: int = 2,
    ms: int = 20,
) -> bytes:
    samples = (sample_rate * ms) // 1000
    out = bytearray()
    for i in range(samples):
        val = int(12000 * math.sin(2.0 * math.pi * freq_hz * (i / sample_rate)))
        for _ in range(channels):
            out.extend(struct.pack("<h", val))
    return bytes(out)


@unittest.skipUnless(is_webrtc_available(), "aiortc/av not installed in this environment")
class TestWebRTCPeerMediaIntegration(unittest.IsolatedAsyncioTestCase):
    async def test_real_dtls_srtp_opus_audio_exchange(self) -> None:
        import aiortc
        import av

        received_incoming: list[bytes] = []
        transport = AiortcWebRTCTransport(
            max_audio_frames=50,
            ice_servers=[],
            on_incoming_audio=lambda _cid, pcm, _sr, _ch: received_incoming.append(pcm),
        )
        peer_pc = aiortc.RTCPeerConnection(aiortc.RTCConfiguration(iceServers=[]))
        peer_received_frames: list[int] = []
        peer_connected = asyncio.Event()

        class _PeerSineTrack(aiortc.MediaStreamTrack):
            kind = "audio"

            def __init__(self) -> None:
                super().__init__()
                self._pts = 0

            async def recv(self):
                if self.readyState != "live":
                    raise aiortc.MediaStreamError
                pcm = _generate_sine_pcm16(523.25)
                frame = av.AudioFrame(format="s16", layout="stereo", samples=960)
                frame.sample_rate = 48000
                frame.planes[0].update(pcm)
                frame.pts = self._pts
                frame.time_base = Fraction(1, 48000)
                self._pts += 960
                await asyncio.sleep(0.02)
                return frame

        @peer_pc.on("connectionstatechange")
        async def _on_peer_conn() -> None:
            if peer_pc.connectionState == "connected":
                peer_connected.set()

        @peer_pc.on("track")
        def _on_peer_track(track) -> None:
            if track.kind != "audio":
                return

            async def _drain() -> None:
                for _ in range(25):
                    try:
                        frame = await asyncio.wait_for(track.recv(), timeout=2.0)
                        peer_received_frames.append(frame.samples)
                    except Exception:
                        break

            asyncio.create_task(_drain())

        try:
            # 1. Create offer via RTgCalls AiortcWebRTCTransport
            offer_json = await transport.create_offer(4242, AudioConfig())
            offer_data = json.loads(offer_json)
            self.assertIn("ufrag", offer_data)
            self.assertIn("pwd", offer_data)
            self.assertIn("ssrc", offer_data)

            # 2. Apply local offer SDP on controlled test peer and generate Telegram-style answer
            local_sdp = transport._sessions[4242].local_sdp
            await peer_pc.setRemoteDescription(
                aiortc.RTCSessionDescription(sdp=local_sdp, type="offer")
            )
            peer_track = _PeerSineTrack()
            peer_pc.addTrack(peer_track)
            answer = await peer_pc.createAnswer()
            await peer_pc.setLocalDescription(answer)

            tg_transport = sdp_to_telegram_transport(peer_pc.localDescription.sdp)
            if not tg_transport["candidates"]:
                self.skipTest("No non-loopback ICE candidates available in this environment.")
            telegram_answer = json.dumps({"transport": tg_transport})
            await transport.set_answer(4242, telegram_answer)

            # 3. Wait for real ICE + DTLS-SRTP connection establishment
            await asyncio.wait_for(peer_connected.wait(), timeout=10.0)

            # 4. Transmit real 48kHz stereo PCM frames (encoded to Opus over SRTP)
            pcm_frame = _generate_sine_pcm16(440.0)
            for _ in range(15):
                await transport.send_audio_frame(4242, pcm_frame, AudioConfig())
                await asyncio.sleep(0.02)

            # Allow receiver tasks to collect frames
            await asyncio.sleep(0.5)

            stats = transport.get_session_stats(4242)
            self.assertGreaterEqual(stats["audio_frames_sent"], 15)
            self.assertGreater(len(peer_received_frames), 0, "Peer did not receive Opus audio frames")
            self.assertGreater(len(received_incoming), 0, "Transport did not receive incoming audio")
            self.assertIsNotNone(transport.read_incoming_audio(4242))

            # 5. Test bounded backpressure (drops oldest without blocking)
            for _ in range(70):
                await transport.send_audio_frame(4242, pcm_frame, AudioConfig())
            stats_after = transport.get_session_stats(4242)
            self.assertGreater(stats_after["dropped_audio_frames"], 0)
        finally:
            await transport.close_all()
            await peer_pc.close()

        self.assertEqual(transport.active_sessions, ())
        with self.assertRaises(TransportError):
            await transport.send_audio_frame(4242, b"\x00" * 3840, AudioConfig())


if __name__ == "__main__":
    unittest.main()
