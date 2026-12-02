# Getting Started

## Prerequisites

1. Python `3.10`, `3.11`, or `3.12`
2. `ffmpeg` and `ffprobe` available on `PATH`
3. Optional: C++17 compiler (`g++`, `clang++`, MSVC) for `RTgCore`

## Installation

```bash
pip install "rtgcalls[pyrogram]"
```

## Verify Capabilities

```python
from rtgcalls import get_capabilities

print(get_capabilities())
```

## Next Steps

See [quickstart.md](quickstart.md) and [configuration.md](configuration.md).
