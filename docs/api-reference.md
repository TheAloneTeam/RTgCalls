# API Reference

## `RTgCalls(client, config=None, *, transport=None, engine=None)`
- `await start()` — Start the Telegram adapter.
- `await stop()` — Leave all calls, close transport, and stop adapter.
- `await join_group_call(chat_id, *, join_as=None, muted=False, video_stopped=True, create_if_missing=True, title=None)`
- `await leave_call(chat_id)`
- `await play(chat_id, source, *, audio_config=None, video_config=None, volume=None, speed=1.0, seek_seconds=0.0, include_video=False)`
- `await enqueue(chat_id, source, ...)` — Queue a track or play immediately if idle.
- `await skip(chat_id)` — Skip to next queued track.
- `await stop_playback(chat_id)` — Stop playback while staying in the call.
- `await pause(chat_id)` / `await resume(chat_id)`
- `await set_volume(chat_id, volume)` — Integer `0..200`.
- `await seek(chat_id, position_seconds)` — Float `>= 0`.
- `await set_speed(chat_id, speed)` — Float `0.25..4.0`.
- `get_state(chat_id) -> CallState`
- `get_stats(chat_id) -> dict[str, Any]`
- `get_queue(chat_id) -> tuple[MediaTrack, ...]` / `clear_queue(chat_id)`

## `MultiAccountRTgCalls(config=None, health_check_interval_seconds=30.0)`
- `add_account(account_id, client, *, config=None, transport=None)`
- `await start()` / `await stop()` / `await check_health()`
- `await join_group_call(chat_id, *, account_id=None, **kwargs)`
- `await play(...)`, `pause(...)`, `resume(...)`, `set_volume(...)`, `seek(...)`, `leave_call(...)`
