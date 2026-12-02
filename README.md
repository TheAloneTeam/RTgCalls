# RTgCalls

**RTgCalls** (`import rtgcalls`) is an independent, asynchronous Python library for Telegram group voice chat signaling, bounded-memory audio/video media streaming, and multi-account call management, backed by an optional C++17 native media processing engine (**RTgCore**).

## Features & Honest Scope

### Implemented and Tested
- **Async Public API (`RTgCalls`)**: `start()`, `stop()`, `join_group_call()`, `leave_call()`, `play()`, `pause()`, `resume()`, `stop_playback()`, `set_volume()`, `seek()`, `set_speed()`, `enqueue()`, `skip()`, `get_state()`, `get_stats()`, plus Room System methods (`create_room()`, `join_room()`, `leave_room()`, `close_room()`, `sync_room_playback()`, `pause_room_playback()`, `resume_room_playback()`, `get_room_playback_sync()`).
- **In-Memory Room Management & Synchronized Playback State**: Unique shareable `room_id`s, public/private visibility with SHA-256 + `hmac.compare_digest` access-code verification, role-based permissions (`OWNER`, `MODERATOR`, `LISTENER`), capacity limits, duplicate-join protection, and monotonic-clock `PlaybackSyncState` for late joiners. (Single-process in-memory storage; not distributed across servers.)
- **Explicit Call State Machine**: `IDLE -> JOINING -> JOINED -> PLAYING / PAUSED -> RECONNECTING -> LEAVING -> ENDED / ERROR` with `InvalidStateError` guards.
- **Bounded FFmpeg Audio & Video Pipelines**: Streams MP3, AAC, M4A, Opus, WAV, MP4, and HTTP/HTTPS URLs through FFmpeg into bounded `asyncio.Queue` buffers (no full-file downloads into RAM or temp disk copies).
- **Optional C++17 Native Engine (`RTgCore` / `rtgcalls._rtgcore`)**: Thread-safe `RingBuffer`, `VideoFrameBuffer`, fixed-point PCM16 volume scaling, PCM16 mixing, and RMS calculation, with a seamless `PythonMediaEngine` fallback.
- **Telegram MTProto Signaling Adapters**: Isolated `PyrogramAdapter` (tested with Pyrogram 2.0.106 TL types), `TelethonAdapter` (tested with Telethon 1.41.2 TL types), and `MockTelegramAdapter`.
- **Event System**: Async/sync decorators (`@calls.on_playback_ended`, `@calls.on_stream_error`, etc.) with exception isolation.
- **Multi-Account Assistant Manager**: `MultiAccountRTgCalls` with least-loaded assignment, health checks, and secret redaction in logs.

- **WebRTC Media Transport (`AiortcWebRTCTransport`, optional `rtgcalls[webrtc]`)**: Uses `aiortc` + `av` (PyAV) to exchange Telegram `phone.JoinGroupCall` `DataJSON` ICE/DTLS/SSRC parameters, negotiate DTLS-SRTP, and stream 48kHz Opus RTP audio (and receive incoming audio frames). When `aiortc` is not installed, `RTgCalls` defaults to `ExternalWebRTCTransport`, which raises `TransportError` explicitly instead of faking a live call.

### Current Limitations
- **Live WebRTC Video**: `AiortcWebRTCTransport` currently negotiates audio-only offers (`opus/48000/2`); calling `send_video_frame` on `AiortcWebRTCTransport` raises `TransportError`.
- **Live Telegram Call Verification**: Unit tests and Telegram `DataJSON`/SDP round-trip tests pass without credentials; live Telegram SFU calls require authorized test credentials (`RTGCALLS_RUN_LIVE_TESTS=1`).
- **Hydrogram**: Shares the Pyrogram-compatible adapter path via `detect_adapter()`, but has not been tested against a live Hydrogram installation.

## Architecture

```
+---------------------------------------------------------------+
|                     Python API Layer (RTgCalls)               |
|  client.py | state.py | events.py | stream.py | multi_account |
+-------------------------------+-------------------------------+
                                |
        +-----------------------+-----------------------+
        v                                               v
+-----------------------+               +-----------------------+
| Telegram Integration  |               |  Media & Engine Layer |
| PyrogramAdapter       |               |  AudioStream (FFmpeg) |
| TelethonAdapter       |               |  VideoStream (FFmpeg) |
| MockTelegramAdapter   |               |  RTgCore C++17 / Py   |
+-----------------------+               +-----------------------+
                                                        |
                                                        v
                                        +-----------------------+
                                        | MediaTransportProtocol|
                                        | Loopback / WebRTC     |
                                        +-----------------------+
```

## Installation

### Prerequisites
- Python `>= 3.10`
- `ffmpeg` and `ffprobe` on `PATH`
- Optional (for `RTgCore` C++17 extension): C++17 compiler (`g++`, `clang++`, or MSVC)

```bash
pip install rtgcalls
# With Telegram client & WebRTC media transport extras:
pip install "rtgcalls[pyrogram,webrtc]"
pip install "rtgcalls[telethon,webrtc]"
```

To build from source:

```bash
git clone https://github.com/rtgcalls/RTgCalls.git
cd RTgCalls
pip install -e ".[dev,pyrogram,telethon]"
```

## Quick Start

```python
import asyncio
from rtgcalls import MockTelegramAdapter, MockTransport, RTgCalls

async def main() -> None:
    calls = RTgCalls(MockTelegramAdapter(), transport=MockTransport())

    @calls.on_playback_ended
    async def on_ended(_client: RTgCalls, chat_id: int) -> None:
        print(f"Playback ended in {chat_id}")

    await calls.start()
    await calls.join_group_call(-100123456789)
    await calls.play(-100123456789, "song.mp3")
    await calls.set_volume(-100123456789, 75)
    await calls.leave_call(-100123456789)
    await calls.stop()

asyncio.run(main())
```

## Documentation

- [Installation](docs/installation.md)
- [Quick Start](docs/quickstart.md)
- [API Reference](docs/api-reference.md)
- [Room Management & Sync](docs/rooms.md)
- [Audio Streaming](docs/audio-streaming.md)
- [Video Streaming](docs/video-streaming.md)
- [Events](docs/events.md)
- [Architecture](docs/architecture.md)
- [Troubleshooting](docs/troubleshooting.md)

## Community & Support

- **Telegram Channel:** [https://t.me/RTgCalls](https://t.me/RTgCalls)
- **Telegram Group Chat:** [https://t.me/RTgCall](https://t.me/RTgCall)

## License

MIT License. See [LICENSE](LICENSE).
