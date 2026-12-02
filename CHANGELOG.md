# Changelog

All notable changes to RTgCalls are documented in this file.

## [0.1.0] - 2026-12-02

### Added
- Initial release of `rtgcalls` asynchronous group call & media streaming library.
- Call lifecycle state machine (`CallState`, `CallStateMachine`) with validated transitions.
- FFmpeg-backed bounded-buffer audio (`AudioStream`) and video (`VideoStream`) decoding pipelines with pause, resume, seek, speed (`atempo`), volume scaling, and queue auto-advance (`MediaQueue`, `CallStreamController`).
- Optional C++17 native engine `RTgCore` (`rtgcalls._rtgcore`) with thread-safe `RingBuffer`, `VideoFrameBuffer`, PCM16 volume scaling, mixing, and RMS calculation, plus pure-Python fallback (`PythonMediaEngine`).
- Telegram MTProto signaling adapters for Pyrogram (`PyrogramAdapter`), Telethon (`TelethonAdapter`), and testing (`MockTelegramAdapter`).
- `MultiAccountRTgCalls` for multi-assistant load balancing and health recovery.
- In-memory Room Management System (`RoomManager`, `Room`, `RoomParticipant`, `RoomRole`, `RoomPermission`, `RoomVisibility`, `RoomState`) with monotonic-clock `PlaybackSyncState` and room lifecycle events (`ROOM_CREATED`, `PARTICIPANT_JOINED`, `PARTICIPANT_LEFT`, `ROOM_STATE_CHANGED`, `ROOM_CLOSED`, `TRACK_CHANGED`).
- Lifecycle, media, and room event hooks via `EventDispatcher`.
- Unit, compatibility, FFmpeg streaming, and C++ unit tests, plus benchmark suite and GitHub Actions CI workflows.
