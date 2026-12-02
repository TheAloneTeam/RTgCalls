# Frequently Asked Questions

**Does RTgCalls download entire songs before playing?**
No. `AudioStream` and `VideoStream` stream decoded frames through bounded `asyncio.Queue` buffers directly from FFmpeg.

**Can I use RTgCalls without a C++ compiler?**
Yes. `setup.py` falls back cleanly to `PythonMediaEngine`.

**Why does `ExternalWebRTCTransport` raise `TransportError`?**
Live Telegram SFU media requires a DTLS-SRTP/WebRTC peer (`libwebrtc` / `tgcalls`). Use `LoopbackTransport` for local testing or bind a WebRTC peer to `MediaTransportProtocol`.
