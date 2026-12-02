"""Pure-Python media processing fallback engine."""

from __future__ import annotations

import array
import math
import sys

from rtgcalls.exceptions import InvalidArgumentError


class PythonMediaEngine:
    """Pure-Python PCM16 audio processor (used when RTgCore is not compiled)."""

    @property
    def backend_name(self) -> str:
        return "python"

    def scale_pcm_volume(self, pcm_bytes: bytes, volume_percent: int) -> bytes:
        if len(pcm_bytes) % 2 != 0:
            raise InvalidArgumentError("PCM16 buffer byte length must be even.")
        vol = max(0, min(200, int(volume_percent)))
        if vol == 0:
            return b"\x00" * len(pcm_bytes)
        if vol == 100 or not pcm_bytes:
            return pcm_bytes

        samples = array.array("h")
        samples.frombytes(pcm_bytes)
        if sys.byteorder != "little":
            samples.byteswap()

        factor = (vol * 1024) // 100
        for i, sample in enumerate(samples):
            scaled = (sample * factor) >> 10
            if scaled > 32767:
                scaled = 32767
            elif scaled < -32768:
                scaled = -32768
            samples[i] = scaled

        if sys.byteorder != "little":
            samples.byteswap()
        return samples.tobytes()

    def mix_pcm(self, pcm_a: bytes, pcm_b: bytes) -> bytes:
        if len(pcm_a) != len(pcm_b) or len(pcm_a) % 2 != 0:
            raise InvalidArgumentError("PCM16 buffers must have equal even byte length.")
        if not pcm_a:
            return b""

        arr_a = array.array("h")
        arr_b = array.array("h")
        arr_a.frombytes(pcm_a)
        arr_b.frombytes(pcm_b)
        if sys.byteorder != "little":
            arr_a.byteswap()
            arr_b.byteswap()

        for i in range(len(arr_a)):
            total = arr_a[i] + arr_b[i]
            if total > 32767:
                total = 32767
            elif total < -32768:
                total = -32768
            arr_a[i] = total

        if sys.byteorder != "little":
            arr_a.byteswap()
        return arr_a.tobytes()

    def compute_rms(self, pcm_bytes: bytes) -> float:
        if len(pcm_bytes) % 2 != 0:
            raise InvalidArgumentError("PCM16 buffer byte length must be even.")
        if not pcm_bytes:
            return 0.0

        samples = array.array("h")
        samples.frombytes(pcm_bytes)
        if sys.byteorder != "little":
            samples.byteswap()

        sum_sq = sum((s / 32768.0) ** 2 for s in samples)
        return min(1.0, math.sqrt(sum_sq / len(samples)))
