# Video Streaming

`VideoStream` decodes video inputs via FFmpeg into raw `yuv420p` frames scaled and padded to `VideoConfig` dimensions (`width x height` at `fps`, default `1280x720@30fps`) into a bounded `asyncio.Queue(maxsize=BufferConfig.max_video_frames)`.

Pass `include_video=True` to `calls.play(chat_id, source, include_video=True)` to enable video decoding alongside audio. Note that live Telegram SFU video transmission requires a WebRTC/DTLS-SRTP backend bound to `MediaTransportProtocol`.
