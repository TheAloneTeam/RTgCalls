# Configuration

`RTgCallsConfig` validates all audio, video, buffering, and reconnection parameters at construction time.

| Setting | Default | Description |
| --- | --- | --- |
| `audio.sample_rate` | `48000` | PCM sample rate (`8000`, `12000`, `16000`, `24000`, `48000`) |
| `audio.channels` | `2` | Channel count (`1` or `2`) |
| `audio.frame_duration_ms` | `20` | Frame duration (`10`, `20`, `40`, `60`) |
| `video.width` / `height` | `1280` / `720` | Even positive dimensions for YUV420p output |
| `video.fps` | `30` | Target video frame rate (`1..120`) |
| `buffer.max_audio_frames` | `100` | Bounded audio queue capacity |
| `buffer.max_video_frames` | `30` | Bounded video queue capacity |
| `reconnect.enabled` | `True` | Exponential backoff stream recovery |
| `prefer_native` | `True` | Use `RTgCore` C++17 extension when compiled |
| `default_volume` | `100` | Default volume (`0..200`) |
