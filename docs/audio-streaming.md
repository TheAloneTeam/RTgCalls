# Audio Streaming

`AudioStream` spawns an asynchronous FFmpeg subprocess decoding any FFmpeg-supported format (MP3, AAC, M4A, Opus, WAV, FLAC, OGG, HTTP/HTTPS streams) into 48kHz stereo 16-bit signed little-endian PCM frames (`3840` bytes per 20ms frame).

- **Bounded Memory**: Frames are pushed into a bounded `asyncio.Queue(maxsize=BufferConfig.max_audio_frames)`. When paused or when the consumer slows down, FFmpeg backpressure pauses reading automatically.
- **Volume Scaling**: Real-time PCM16 scaling (`0..200%`) is executed in `RTgCore` (`rtgcalls._rtgcore`) when compiled, or `PythonMediaEngine` otherwise.
- **Speed Control**: Uses FFmpeg `atempo` filter chains (`0.25x` to `4.0x`).
- **Seeking**: Uses FFmpeg input seeking (`-ss`) when restarting the stream at the target position.
