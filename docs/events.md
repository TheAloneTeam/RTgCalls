# Events

Register async or sync handlers using decorators on `RTgCalls`:

- `@calls.on_call_started` -> `(calls, chat_id)`
- `@calls.on_call_joined` -> `(calls, chat_id)`
- `@calls.on_call_left` -> `(calls, chat_id)`
- `@calls.on_playback_started` -> `(calls, chat_id, track)`
- `@calls.on_playback_paused` -> `(calls, chat_id)`
- `@calls.on_playback_resumed` -> `(calls, chat_id)`
- `@calls.on_playback_ended` -> `(calls, chat_id)`
- `@calls.on_stream_error` -> `(calls, chat_id, exc)`
- `@calls.on_reconnecting` -> `(calls, chat_id, attempt)`
- `@calls.on_participant_updated` -> `(calls, chat_id, participant_info)`
- `@calls.on_video_state_changed` -> `(calls, chat_id, active)`

Exceptions raised inside user callbacks are caught and logged by `EventDispatcher` so they never crash the media pipeline.
