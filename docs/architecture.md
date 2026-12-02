# Architecture

RTgCalls separates the public SDK, media processing engine, and Telegram signaling adapters.

## Media Streaming Pipeline

```mermaid
flowchart LR
    Src["Local File / HTTP(S) Stream"] --> FFmpeg["FFmpeg Subprocess"]
    FFmpeg -->|"Bounded asyncio.Queue"| Pump["CallStreamController"]
    Pump -->|"PCM16 / YUV420p"| Core["RTgCore C++17 / PythonEngine"]
    Core -->|"Paced 20ms Frames"| Transport["MediaTransportProtocol"]
```

## Native / Python Boundary

```mermaid
sequenceDiagram
    participant Py as Python CallStreamController
    participant Mod as rtgcalls._rtgcore (C-API)
    participant Cpp as RTgCore C++17
    Py->>Mod: scale_pcm16_volume(frame, vol)
    Note over Mod: Releases GIL (Py_BEGIN_ALLOW_THREADS)
    Mod->>Cpp: rtgcore::scale_pcm16_volume(...)
    Cpp-->>Mod: saturated PCM16 output
    Mod-->>Py: bytes
```
