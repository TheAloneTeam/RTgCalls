"""Reproducible benchmark for RTgCore (C++17) vs PythonMediaEngine and concurrent streams."""

from __future__ import annotations

import asyncio
import os
import statistics
import tempfile
import time
import tracemalloc

from rtgcalls import LoopbackTransport, MockTelegramAdapter, RTgCalls
from rtgcalls.engine import NativeMediaEngine, PythonMediaEngine, is_native_available


def benchmark_pcm_processing(iterations: int = 5000) -> None:
    # 20ms of 48kHz stereo 16-bit PCM = 3840 bytes
    frame = (b"\x10\x20\xf0\xdf") * 960
    py_engine = PythonMediaEngine()

    t0 = time.perf_counter()
    for _ in range(iterations):
        py_engine.scale_pcm_volume(frame, 75)
    py_elapsed = time.perf_counter() - t0
    print(
        f"PythonMediaEngine.scale_pcm_volume: {iterations} frames in {py_elapsed:.4f}s "
        f"({iterations / py_elapsed:,.0f} frames/s)"
    )

    if is_native_available():
        native = NativeMediaEngine()
        t0 = time.perf_counter()
        for _ in range(iterations):
            native.scale_pcm_volume(frame, 75)
        nat_elapsed = time.perf_counter() - t0
        speedup = py_elapsed / nat_elapsed if nat_elapsed > 0 else float("inf")
        print(
            f"NativeMediaEngine.scale_pcm_volume: {iterations} frames in {nat_elapsed:.4f}s "
            f"({iterations / nat_elapsed:,.0f} frames/s, {speedup:.1f}x speedup)"
        )
    else:
        print("NativeMediaEngine: not compiled in this environment")


async def benchmark_concurrent_streams(num_chats: int = 5) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        wav_path = os.path.join(tmp, "bench.wav")
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.5",
            "-ar",
            "48000",
            "-ac",
            "2",
            wav_path,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        rc = await proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg benchmark fixture failed with exit code {rc}")

        tracemalloc.start()
        adapter = MockTelegramAdapter()
        transport = LoopbackTransport()
        calls = RTgCalls(adapter, transport=transport)
        done: set[int] = set()
        all_done = asyncio.Event()

        @calls.on_playback_ended
        async def _ended(_c: object, chat_id: int) -> None:
            done.add(chat_id)
            if len(done) == num_chats:
                all_done.set()

        await calls.start()
        latencies: list[float] = []
        for idx in range(num_chats):
            cid = -10000 - idx
            t0 = time.perf_counter()
            await calls.join_group_call(cid)
            await calls.play(cid, wav_path)
            latencies.append((time.perf_counter() - t0) * 1000.0)

        await asyncio.wait_for(all_done.wait(), timeout=10.0)
        current_mem, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        await calls.stop()

        print(
            f"Concurrent streams ({num_chats} chats): "
            f"median startup={statistics.median(latencies):.1f}ms, "
            f"peak Python memory={peak_mem / (1024 * 1024):.2f} MiB, "
            f"current={current_mem / (1024 * 1024):.2f} MiB"
        )


if __name__ == "__main__":
    benchmark_pcm_processing()
    asyncio.run(benchmark_concurrent_streams())
