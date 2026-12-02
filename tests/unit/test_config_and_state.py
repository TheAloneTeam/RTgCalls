"""Unit tests for configuration validation and call state machine."""

from __future__ import annotations

import unittest

from rtgcalls.config import (
    AudioConfig,
    BufferConfig,
    ReconnectConfig,
    RTgCallsConfig,
    VideoConfig,
)
from rtgcalls.exceptions import InvalidArgumentError, InvalidStateError
from rtgcalls.state import CallState, CallStateMachine


class TestConfig(unittest.TestCase):
    def test_audio_config_defaults_and_properties(self) -> None:
        cfg = AudioConfig()
        self.assertEqual(cfg.samples_per_frame, 960)
        self.assertEqual(cfg.bytes_per_frame, 3840)

    def test_audio_config_invalid(self) -> None:
        with self.assertRaises(InvalidArgumentError):
            AudioConfig(sample_rate=44100)
        with self.assertRaises(InvalidArgumentError):
            AudioConfig(channels=6)
        with self.assertRaises(InvalidArgumentError):
            AudioConfig(frame_duration_ms=15)

    def test_video_config_defaults_and_validation(self) -> None:
        cfg = VideoConfig(width=640, height=360, fps=24)
        self.assertEqual(cfg.frame_size_bytes, 640 * 360 * 3 // 2)
        self.assertAlmostEqual(cfg.frame_interval_seconds, 1.0 / 24.0)
        with self.assertRaises(InvalidArgumentError):
            VideoConfig(width=641)
        with self.assertRaises(InvalidArgumentError):
            VideoConfig(pixel_format="rgb24")

    def test_reconnect_backoff(self) -> None:
        rc = ReconnectConfig(base_delay_seconds=1.0, max_delay_seconds=5.0)
        self.assertEqual(rc.delay_for_attempt(1), 1.0)
        self.assertEqual(rc.delay_for_attempt(2), 2.0)
        self.assertEqual(rc.delay_for_attempt(3), 4.0)
        self.assertEqual(rc.delay_for_attempt(4), 5.0)

    def test_buffer_and_top_level_validation(self) -> None:
        with self.assertRaises(InvalidArgumentError):
            BufferConfig(max_audio_frames=1)
        with self.assertRaises(InvalidArgumentError):
            RTgCallsConfig(default_volume=250)


class TestStateMachine(unittest.TestCase):
    def test_happy_path_transitions(self) -> None:
        sm = CallStateMachine()
        self.assertEqual(sm.state, CallState.IDLE)
        self.assertFalse(sm.is_active)

        sm.transition(CallState.JOINING)
        sm.transition(CallState.JOINED)
        self.assertTrue(sm.is_active)
        self.assertTrue(sm.can_play)
        self.assertFalse(sm.can_pause)

        sm.transition(CallState.PLAYING)
        self.assertTrue(sm.can_pause)
        self.assertTrue(sm.can_seek)

        sm.transition(CallState.PAUSED)
        self.assertTrue(sm.can_resume)
        sm.transition(CallState.PLAYING)
        sm.transition(CallState.LEAVING)
        sm.transition(CallState.ENDED)
        self.assertFalse(sm.is_active)
        self.assertEqual(len(sm.history), 7)

    def test_invalid_transitions_raise(self) -> None:
        sm = CallStateMachine()
        with self.assertRaises(InvalidStateError) as ctx:
            sm.transition(CallState.PLAYING)
        self.assertEqual(ctx.exception.current_state, "idle")


if __name__ == "__main__":
    unittest.main()
