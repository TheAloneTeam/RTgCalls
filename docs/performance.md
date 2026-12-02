# Performance Guide

- **Use `RTgCore`**: Compiling the C++17 extension speeds up PCM16 volume scaling by >100x compared to pure Python.
- **Tune Bounded Buffers**: `BufferConfig(max_audio_frames=100, max_video_frames=30)` caps memory per call without downloading entire files.
- **Multi-Account Scaling**: Use `MultiAccountRTgCalls` to distribute concurrent group calls across assistant accounts.
