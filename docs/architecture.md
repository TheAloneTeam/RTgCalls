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

## WebRTC Connection Lifecycle & Telegram Signaling

```mermaid
sequenceDiagram
    participant App as RTgCalls Client
    participant Transport as AiortcWebRTCTransport
    participant Adapter as Pyrogram/Telethon Adapter
    participant TG as Telegram SFU

    App->>Transport: create_offer(chat_id, audio_config)
    Transport-->>App: DataJSON (ufrag, pwd, sha-256 setup=active, signed int32 ssrc)
    App->>Adapter: join_group_call(chat_id, call_info, params_json, muted=False)
    Adapter->>TG: phone.JoinGroupCall
    TG-->>Adapter: UpdateGroupCallConnection + UpdateGroupCallParticipants
    opt Self joined muted & can_self_unmute
        Adapter->>TG: phone.EditGroupCallParticipant(muted=False)
    end
    App->>Transport: set_answer(chat_id, answer_json)
    Note over Transport: Builds SDP answer with a=ice-lite & Opus PT=111
    App->>Transport: wait_connected(chat_id)
    Transport->>TG: ICE (aggressive nomination) + DTLS-SRTP Handshake
    App->>App: Start CallStreamController (FFmpeg -> PCM16 -> Opus RTP)
```

## Codec & PCM Requirements

- **Input PCM Format**: 16-bit signed little-endian (`s16le`), 48,000 Hz, 2 channels (stereo), 20 ms frames (`960` samples/channel = `3840` bytes/frame).
- **WebRTC Audio Codec**: Opus (`opus/48000/2`), Payload Type `111`, encoded by `aiortc`'s `OpusEncoder` (`libopus` via PyAV) over DTLS-SRTP.
- **Signaling Cleanup**: `leave_call()` passes the session's signed `int32` `ssrc` to `phone.LeaveGroupCall(source=ssrc)`.

## Silent-Audio Diagnostics

Use `client.get_stats(chat_id)`, `client.diagnose_audio_path(chat_id)`, or `collect_diagnostics(client)` to inspect sanitized runtime state (no secrets or session strings are exposed):

| Stage (`diagnose_audio_path`) | Meaning |
| :--- | :--- |
| `muted_in_call` | Self participant is muted on Telegram; call `unmute(chat_id)` or pass `muted=False`. |
| `transport_disconnected` | ICE/DTLS state is `failed`, `disconnected`, or `closed`. |
| `joined_no_frames_produced` | Call joined, but FFmpeg/audio source produced 0 PCM frames. |
| `frames_produced_encoding_or_engine_failed` | Frames decoded, but not accepted by engine/transport. |
| `frames_accepted_not_transmitted` | Frames queued in transport, but `RTCRtpSender` has not emitted outgoing packets yet. |
| `outgoing_media_observed_remote_unverified` | Outgoing RTP frames emitted; remote participant audibility not independently confirmed. |
| `remote_playback_confirmed` | Outgoing RTP frames emitted and remote playback confirmed. |

## Known Limitations & Security

- **Live Verification**: Real Telegram voice chat audibility requires valid Telegram user/bot credentials and a live group call (`RTGCALLS_RUN_LIVE_TESTS=1`).
- **ICE/NAT**: `AiortcWebRTCTransport` relies on UDP connectivity to Telegram's `ice-lite` SFU; restrictive symmetric firewalls that block all outbound UDP will prevent ICE/DTLS completion.
- **Secret Hygiene**: `collect_diagnostics()` and `diagnose_audio_path()` never log or return session strings, API hashes, or DTLS private keys.

## Testing

```bash
# Unit tests (with aiortc installed)
PYTHONPATH=src python -m unittest discover -s tests/unit -v

# FFmpeg streaming pipeline tests
PYTHONPATH=src python -m unittest discover -s tests/streaming -v

# Pyrogram / Telethon adapter compatibility tests
PYTHONPATH=src python -m unittest discover -s tests/compatibility -v

# Native C++ & C API tests
make -C native test
```
