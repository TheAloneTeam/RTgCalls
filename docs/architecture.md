# Architecture

RTgCalls is organized into three isolated layers:

1. **Python API Layer** (`client.py`, `state.py`, `events.py`, `stream.py`, `multi_account.py`): Async user API, validated `CallStateMachine`, bounded queues, and event dispatch.
2. **Native Media Engine (`RTgCore`) & Media Pipelines** (`native/`, `engine/`, `audio.py`, `video.py`): FFmpeg subprocess streaming, C++17 `RingBuffer`, `VideoFrameBuffer`, PCM16 volume/mixing/RMS, and `MediaTransportProtocol`.
3. **Telegram Integration Layer** (`adapters/`): Isolated `PyrogramAdapter`, `TelethonAdapter`, and `MockTelegramAdapter` implementing MTProto group call signaling.
