"""End-to-end FFmpeg streaming tests for RTgCalls (using MockTelegramAdapter + LoopbackTransport)."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from rtgcalls import (
    CallState,
    LoopbackTransport,
    MockTelegramAdapter,
    RTgCalls,
    RTgCallsConfig,
    VideoConfig,
)
from rtgcalls.utils.media_probe import probe_media

HAS_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


@unittest.skipUnless(HAS_FFMPEG, "ffmpeg/ffprobe not installed")
class TestFFmpegStreamingPipeline(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        root = Path(cls._tmpdir.name)
        cls.audio_wav = root / "tone.wav"
        cls.audio_mp3 = root / "tone.mp3"
        cls.video_mp4 = root / "av_test.mp4"

        # Generate a 1.5s 440Hz sine wave WAV
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=1.5",
                "-ar",
                "48000",
                "-ac",
                "2",
                str(cls.audio_wav),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        # Generate a 0.8s MP3
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=880:duration=0.8",
                str(cls.audio_mp3),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        # Generate a 0.6s MP4 with both video (testsrc) and audio (sine)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "testsrc=size=320x240:rate=15:duration=0.6",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=523:duration=0.6",
                "-pix_fmt",
                "yuv420p",
                "-shortest",
                str(cls.video_mp4),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmpdir.cleanup()

    async def test_probe_media(self) -> None:
        info = await probe_media(str(self.video_mp4))
        self.assertTrue(info.has_audio)
        self.assertTrue(info.has_video)
        self.assertEqual(info.width, 320)
        self.assertEqual(info.height, 240)
        self.assertTrue(info.is_seekable)

    async def test_full_audio_lifecycle_pause_resume_seek_volume_and_eos(self) -> None:
        adapter = MockTelegramAdapter()
        transport = LoopbackTransport()
        calls = RTgCalls(adapter, transport=transport)

        events_seen: list[str] = []
        eos_event = asyncio.Event()

        @calls.on_call_joined
        async def _joined(_c: object, chat_id: int) -> None:
            events_seen.append(f"joined:{chat_id}")

        @calls.on_playback_started
        async def _started(_c: object, chat_id: int, _track: object) -> None:
            events_seen.append(f"started:{chat_id}")

        @calls.on_playback_paused
        async def _paused(_c: object, chat_id: int) -> None:
            events_seen.append(f"paused:{chat_id}")

        @calls.on_playback_resumed
        async def _resumed(_c: object, chat_id: int) -> None:
            events_seen.append(f"resumed:{chat_id}")

        @calls.on_playback_ended
        async def _ended(_c: object, chat_id: int) -> None:
            events_seen.append(f"ended:{chat_id}")
            eos_event.set()

        await calls.start()
        try:
            await calls.join_group_call(-10010)
            await calls.play(-10010, str(self.audio_mp3))
            self.assertEqual(calls.get_state(-10010), CallState.PLAYING)

            await asyncio.sleep(0.15)
            await calls.pause(-10010)
            self.assertEqual(calls.get_state(-10010), CallState.PAUSED)

            await calls.set_volume(-10010, 75)
            await calls.resume(-10010)
            self.assertEqual(calls.get_state(-10010), CallState.PLAYING)

            await calls.seek(-10010, 0.2)
            await asyncio.wait_for(eos_event.wait(), timeout=5.0)
            await asyncio.sleep(0.05)

            self.assertEqual(calls.get_state(-10010), CallState.JOINED)
            self.assertGreater(transport.sessions[-10010].audio_frames_sent, 5)
            self.assertIn("joined:-10010", events_seen)
            self.assertIn("started:-10010", events_seen)
            self.assertIn("paused:-10010", events_seen)
            self.assertIn("resumed:-10010", events_seen)
            self.assertIn("ended:-10010", events_seen)

            await calls.leave_call(-10010)
            self.assertEqual(calls.get_state(-10010), CallState.IDLE)
        finally:
            await calls.stop()

    async def test_video_streaming_and_queue_auto_advance(self) -> None:
        adapter = MockTelegramAdapter()
        transport = LoopbackTransport()
        cfg = RTgCallsConfig(video=VideoConfig(width=320, height=240, fps=15))
        calls = RTgCalls(adapter, config=cfg, transport=transport)

        video_states: list[bool] = []
        ended_count = 0
        all_done = asyncio.Event()

        @calls.on_video_state_changed
        async def _vid(_c: object, _chat_id: int, active: bool) -> None:
            video_states.append(active)

        @calls.on_playback_ended
        async def _ended(_c: object, _chat_id: int) -> None:
            nonlocal ended_count
            ended_count += 1
            if ended_count >= 2:
                all_done.set()

        await calls.start()
        try:
            await calls.join_group_call(-10020, video_stopped=False)
            await calls.play(-10020, str(self.video_mp4), include_video=True)
            pos = await calls.enqueue(-10020, str(self.audio_mp3))
            self.assertEqual(pos, 1)

            await asyncio.wait_for(all_done.wait(), timeout=6.0)
            sess = transport.sessions[-10020]
            self.assertGreater(sess.audio_frames_sent, 10)
            self.assertGreater(sess.video_frames_sent, 3)
            self.assertIn(True, video_states)
        finally:
            await calls.stop()

    async def test_concurrent_calls_across_multiple_chats(self) -> None:
        adapter = MockTelegramAdapter()
        transport = LoopbackTransport()
        calls = RTgCalls(adapter, transport=transport)

        done_chats: set[int] = set()
        both_done = asyncio.Event()

        @calls.on_playback_ended
        async def _ended(_c: object, chat_id: int) -> None:
            done_chats.add(chat_id)
            if done_chats == {-10031, -10032}:
                both_done.set()

        await calls.start()
        try:
            await asyncio.gather(
                calls.join_group_call(-10031),
                calls.join_group_call(-10032),
            )
            self.assertEqual(set(calls.active_calls), {-10031, -10032})

            await asyncio.gather(
                calls.play(-10031, str(self.audio_mp3)),
                calls.play(-10032, str(self.audio_mp3)),
            )
            await asyncio.wait_for(both_done.wait(), timeout=6.0)
            self.assertGreater(transport.sessions[-10031].audio_frames_sent, 10)
            self.assertGreater(transport.sessions[-10032].audio_frames_sent, 10)
        finally:
            await calls.stop()


if __name__ == "__main__":
    unittest.main()
