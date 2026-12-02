# Benchmarks & Performance

Reproducible benchmark script: [benchmarks/benchmark_engine.py](https://github.com/TheAloneTeam/RTgCalls/blob/main/benchmarks/benchmark_engine.py).

## Measured Results (Linux x86_64, Python 3.11.2, g++ 12.2.0 `-O3`)

| Benchmark | Measured Result |
| --- | --- |
| `PythonMediaEngine.scale_pcm_volume` (5,000 × 20ms frames) | `1.8720s` (`2,671 frames/s`) |
| `NativeMediaEngine.scale_pcm_volume` (5,000 × 20ms frames) | `0.0134s` (`371,813 frames/s`, `139.2x` speedup) |
| 5 Concurrent FFmpeg Audio Streams (LoopbackTransport) | `7.7ms` median startup, `0.51 MiB` peak Python memory |

*Note: Real-world latency over Telegram SFU depends on network RTT and the bound WebRTC transport.*
