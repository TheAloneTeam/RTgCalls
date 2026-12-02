# Migration Guide

RTgCalls is an independent implementation (`0.1.0`) with an asynchronous API designed for clarity and explicit state management.

- Always call `await calls.start()` before `join_group_call()`.
- Register event handlers via `@calls.on_playback_ended` (etc.).
- Check `get_capabilities()` at startup to verify FFmpeg and `RTgCore` availability.
