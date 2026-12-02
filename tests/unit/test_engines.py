"""Unit tests for PythonMediaEngine and native RTgCore engine."""

from __future__ import annotations

import struct
import unittest

from rtgcalls.engine import (
    NativeMediaEngine,
    PythonMediaEngine,
    is_native_available,
)


class TestMediaEngines(unittest.TestCase):
    def _verify_engine(self, engine: PythonMediaEngine | NativeMediaEngine) -> None:
        pcm = struct.pack("<4h", 1000, -1000, 30000, -30000)

        half = engine.scale_pcm_volume(pcm, 50)
        self.assertEqual(struct.unpack("<4h", half), (500, -500, 15000, -15000))

        double = engine.scale_pcm_volume(pcm, 200)
        self.assertEqual(struct.unpack("<4h", double)[2:], (32767, -32768))

        silent = engine.scale_pcm_volume(pcm, 0)
        self.assertEqual(silent, b"\x00" * 8)

        pcm_b = struct.pack("<4h", 1000, 1000, 5000, -5000)
        mixed = engine.mix_pcm(pcm, pcm_b)
        self.assertEqual(struct.unpack("<4h", mixed), (2000, 0, 32767, -32768))

        rms = engine.compute_rms(pcm)
        self.assertGreater(rms, 0.5)
        self.assertLessEqual(rms, 1.0)

    def test_python_engine(self) -> None:
        engine = PythonMediaEngine()
        self.assertEqual(engine.backend_name, "python")
        self._verify_engine(engine)

    @unittest.skipUnless(is_native_available(), "RTgCore C++ extension not compiled")
    def test_native_engine(self) -> None:
        from rtgcalls.version import __version__

        engine = NativeMediaEngine()
        self.assertEqual(engine.backend_name, "native")
        self.assertEqual(engine.version, __version__)
        self._verify_engine(engine)

        rb = engine.create_ring_buffer(8)
        self.assertEqual(rb.write(b"hello"), 5)
        self.assertEqual(rb.read(3), b"hel")
        self.assertEqual(rb.write(b"123456"), 6)
        self.assertEqual(rb.free_space(), 0)
        self.assertEqual(rb.read(8), b"lo123456")

        vbuf = engine.create_video_buffer(2)
        self.assertTrue(vbuf.push(b"f1"))
        self.assertTrue(vbuf.push(b"f2"))
        self.assertFalse(vbuf.push(b"f3"))
        self.assertEqual(vbuf.dropped_frames(), 1)
        self.assertEqual(vbuf.pop(), b"f2")
        self.assertEqual(vbuf.pop(), b"f3")
        self.assertIsNone(vbuf.pop())


if __name__ == "__main__":
    unittest.main()
