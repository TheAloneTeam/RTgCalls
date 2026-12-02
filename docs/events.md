# Events

Register async or sync handlers using decorators on `RTgCalls`.

## Event Flow

```mermaid
sequenceDiagram
    participant App as User Handler
    participant Disp as EventDispatcher
    participant Ctrl as CallStreamController
    Ctrl->>Disp: emit(PLAYBACK_ENDED, calls, chat_id)
    Disp->>App: await handler(calls, chat_id)
    Note over Disp: Exceptions are caught & logged
```

## Available Decorators

- `@calls.on_call_started` -> `(calls, chat_id)`
- `@calls.on_call_joined` -> `(calls, chat_id)`
- `@calls.on_call_left` -> `(calls, chat_id)`
- `@calls.on_playback_started` -> `(calls, chat_id, track)`
- `@calls.on_playback_paused` -> `(calls, chat_id)`
- `@calls.on_playback_resumed` -> `(calls, chat_id)`
- `@calls.on_playback_ended` -> `(calls, chat_id)`
- `@calls.on_stream_replaced` -> `(calls, chat_id, track)`
- `@calls.on_stream_error` -> `(calls, chat_id, exc)`
- `@calls.on_transport_disconnected` -> `(calls, chat_id)`
- `@calls.on_reconnecting` -> `(calls, chat_id, attempt)`
- `@calls.on_reconnection_succeeded` -> `(calls, chat_id, attempt)`
- `@calls.on_participant_updated` -> `(calls, chat_id, participant_info)`
- `@calls.on_video_state_changed` -> `(calls, chat_id, active)`
- `@calls.on_fatal_error` -> `(calls, chat_id, exc)`
