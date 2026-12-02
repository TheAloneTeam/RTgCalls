# Installation

## Requirements
- **Python**: 3.10, 3.11, or 3.12
- **FFmpeg**: `ffmpeg` and `ffprobe` binaries available on `PATH`
- **C++17 Compiler (Optional)**: `g++ >= 9`, `clang++ >= 10`, or MSVC 2019+ to compile `rtgcalls._rtgcore`.

## Platform Notes

### Linux (Debian/Ubuntu)
```bash
sudo apt-get update && sudo apt-get install -y ffmpeg g++ python3-dev
pip install "rtgcalls[pyrogram,webrtc]"
```

### macOS
```bash
brew install ffmpeg
pip install "rtgcalls[pyrogram,webrtc]"
```

### Windows
```powershell
choco install ffmpeg -y
pip install "rtgcalls[pyrogram,webrtc]"
```

If no C++17 compiler is available, `setup.py` falls back cleanly and `RTgCalls` uses `PythonMediaEngine`. Set `RTGCALLS_NO_NATIVE=1` to force pure-Python installation, or `RTGCALLS_REQUIRE_NATIVE=1` to fail if compilation fails.
