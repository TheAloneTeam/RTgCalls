# Troubleshooting

- **`FFmpegNotFoundError`**: Ensure `ffmpeg` and `ffprobe` are installed and on `PATH`, or pass `RTgCallsConfig(ffmpeg_path=..., ffprobe_path=...)`.
- **`TransportError` when using `ExternalWebRTCTransport`**: `ExternalWebRTCTransport` is the boundary for live WebRTC/DTLS-SRTP media packets. Use `LoopbackTransport` / `MockTransport` for local pipeline testing, or bind a WebRTC peer implementation to `MediaTransportProtocol`.
- **`InvalidStateError`**: Check `calls.get_state(chat_id)`. Operations like `play()` require `JOINED`/`PLAYING`/`PAUSED`, and `pause()` requires `PLAYING`.
- **Native extension not loaded**: Run `python3 setup.py build_ext --inplace` with a C++17 compiler, or check `rtgcalls.is_native_available()`.
