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

## NTgCalls vs PyTgCalls vs RTgCalls

| Stage | NTgCalls | PyTgCalls | RTgCalls |
| :--- | :--- | :--- | :--- |
| **Telegram Signaling** | Delegates MTProto to Python wrapper | `PyrogramClient` / `TelethonClient` invokes `phone.JoinGroupCall` | `PyrogramAdapter` / `TelethonAdapter` invokes `phone.JoinGroupCall` |
| **Media Decoding** | C++ `ShellReader` / `FileReader` (FFmpeg subprocess) | `pytgcalls/ffmpeg.py` + `ntgcalls` readers | `AudioStream` / `VideoStream` (FFmpeg subprocess -> bounded `asyncio.Queue`) |
| **PCM / Frame Processing** | C++ `AudioMixer` / `RTCAudioSource` / `RTCVideoSource` | Delegated to `ntgcalls` | `RTgCore` C++17 (`_rtgcore`) or `PythonMediaEngine` |
| **WebRTC / DTLS-SRTP** | Embedded `libwebrtc` (`wrtc::GroupConnection`) | Delegated to `ntgcalls` | `AiortcWebRTCTransport` (`aiortc` + PyAV Opus/VP8 RTP over DTLS-SRTP) |
| **Pacing & Jitter Tolerance** | `AudioStreamer::send_data` 10ms/20ms WebRTC source | `ntgcalls` internal pacing | `CallStreamController` 20ms/FPS pacing + 2.5x grace window in `AiortcWebRTCTransport` |
