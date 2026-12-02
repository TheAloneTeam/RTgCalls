# Deployment

1. Install FFmpeg and `ffprobe` in your container or host image.
2. Install `rtgcalls` from wheel or source (`pip install "rtgcalls[pyrogram]"`).
3. Pass Telegram credentials via environment variables (`TG_API_ID`, `TG_API_HASH`), never hardcoded in source.
4. Monitor `collect_diagnostics(calls)` for active calls, backend status, and process RSS memory.
