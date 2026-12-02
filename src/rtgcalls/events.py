"""Async-safe event dispatcher for RTgCalls."""

from __future__ import annotations

import asyncio
import inspect
import logging
from collections import defaultdict
from collections.abc import Callable
from enum import Enum
from typing import Any

logger = logging.getLogger("rtgcalls.events")

EventCallback = Callable[..., Any]


class EventType(str, Enum):
    """Supported RTgCalls lifecycle and media events."""

    CALL_STARTED = "call_started"
    CALL_JOINED = "call_joined"
    CALL_LEFT = "call_left"
    PLAYBACK_STARTED = "playback_started"
    PLAYBACK_PAUSED = "playback_paused"
    PLAYBACK_RESUMED = "playback_resumed"
    PLAYBACK_ENDED = "playback_ended"
    STREAM_REPLACED = "stream_replaced"
    STREAM_ERROR = "stream_error"
    TRANSPORT_DISCONNECTED = "transport_disconnected"
    RECONNECTING = "reconnecting"
    RECONNECTION_SUCCEEDED = "reconnection_succeeded"
    PARTICIPANT_UPDATED = "participant_updated"
    VIDEO_STATE_CHANGED = "video_state_changed"
    FATAL_ERROR = "fatal_error"
    ROOM_CREATED = "room_created"
    PARTICIPANT_JOINED = "participant_joined"
    PARTICIPANT_LEFT = "participant_left"
    ROOM_STATE_CHANGED = "room_state_changed"
    ROOM_CLOSED = "room_closed"
    TRACK_CHANGED = "track_changed"


class EventDispatcher:
    """Dispatches events to registered sync and async callbacks safely."""

    def __init__(self) -> None:
        self._handlers: dict[EventType, list[EventCallback]] = defaultdict(list)

    def on(self, event_type: EventType, callback: EventCallback | None = None) -> EventCallback:
        """Register a callback for `event_type` (decorator or direct call)."""
        if callback is not None:
            if callback not in self._handlers[event_type]:
                self._handlers[event_type].append(callback)
            return callback

        def decorator(fn: EventCallback) -> EventCallback:
            if fn not in self._handlers[event_type]:
                self._handlers[event_type].append(fn)
            return fn

        return decorator

    def off(self, event_type: EventType, callback: EventCallback) -> bool:
        """Unregister a previously registered callback."""
        handlers = self._handlers.get(event_type)
        if not handlers or callback not in handlers:
            return False
        handlers.remove(callback)
        return True

    def listener_count(self, event_type: EventType) -> int:
        return len(self._handlers.get(event_type, ()))

    def clear(self) -> None:
        self._handlers.clear()

    async def emit(self, event_type: EventType, *args: Any, **kwargs: Any) -> None:
        """Invoke all handlers for `event_type`. Exceptions are logged, never raised."""
        handlers = list(self._handlers.get(event_type, ()))
        for handler in handlers:
            try:
                if inspect.iscoroutinefunction(handler):
                    await handler(*args, **kwargs)
                else:
                    result = handler(*args, **kwargs)
                    if inspect.isawaitable(result):
                        await result
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception(
                    "Unhandled exception in %s event handler %r",
                    event_type.value,
                    handler,
                )
