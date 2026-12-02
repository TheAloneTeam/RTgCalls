"""Call lifecycle state machine for RTgCalls."""

from __future__ import annotations

import time
from dataclasses import dataclass
from enum import Enum

from rtgcalls.exceptions import InvalidStateError


class CallState(str, Enum):
    """Explicit states for a group call session."""

    IDLE = "idle"
    JOINING = "joining"
    JOINED = "joined"
    PLAYING = "playing"
    PAUSED = "paused"
    RECONNECTING = "reconnecting"
    LEAVING = "leaving"
    ENDED = "ended"
    ERROR = "error"


VALID_TRANSITIONS: dict[CallState, frozenset[CallState]] = {
    CallState.IDLE: frozenset({CallState.JOINING, CallState.ENDED}),
    CallState.JOINING: frozenset({CallState.JOINED, CallState.ERROR, CallState.LEAVING, CallState.ENDED}),
    CallState.JOINED: frozenset(
        {CallState.PLAYING, CallState.RECONNECTING, CallState.LEAVING, CallState.ERROR}
    ),
    CallState.PLAYING: frozenset(
        {
            CallState.PAUSED,
            CallState.JOINED,
            CallState.PLAYING,
            CallState.RECONNECTING,
            CallState.LEAVING,
            CallState.ERROR,
        }
    ),
    CallState.PAUSED: frozenset(
        {
            CallState.PLAYING,
            CallState.JOINED,
            CallState.RECONNECTING,
            CallState.LEAVING,
            CallState.ERROR,
        }
    ),
    CallState.RECONNECTING: frozenset(
        {CallState.JOINED, CallState.PLAYING, CallState.PAUSED, CallState.LEAVING, CallState.ERROR}
    ),
    CallState.LEAVING: frozenset({CallState.ENDED, CallState.ERROR}),
    CallState.ERROR: frozenset({CallState.JOINING, CallState.LEAVING, CallState.ENDED}),
    CallState.ENDED: frozenset({CallState.JOINING}),
}


@dataclass
class StateTransition:
    """Record of a single state transition."""

    from_state: CallState
    to_state: CallState
    timestamp: float
    reason: str = ""


class CallStateMachine:
    """Enforces valid call state transitions and tracks transition history."""

    def __init__(self, initial: CallState = CallState.IDLE) -> None:
        self._state: CallState = initial
        self._history: list[StateTransition] = []

    @property
    def state(self) -> CallState:
        return self._state

    @property
    def history(self) -> tuple[StateTransition, ...]:
        return tuple(self._history)

    @property
    def is_active(self) -> bool:
        return self._state in {
            CallState.JOINING,
            CallState.JOINED,
            CallState.PLAYING,
            CallState.PAUSED,
            CallState.RECONNECTING,
        }

    @property
    def can_play(self) -> bool:
        return self._state in {CallState.JOINED, CallState.PLAYING, CallState.PAUSED}

    @property
    def can_pause(self) -> bool:
        return self._state == CallState.PLAYING

    @property
    def can_resume(self) -> bool:
        return self._state == CallState.PAUSED

    @property
    def can_seek(self) -> bool:
        return self._state in {CallState.PLAYING, CallState.PAUSED}

    @property
    def can_leave(self) -> bool:
        return self._state in {
            CallState.JOINING,
            CallState.JOINED,
            CallState.PLAYING,
            CallState.PAUSED,
            CallState.RECONNECTING,
            CallState.ERROR,
        }

    def can_transition_to(self, target: CallState) -> bool:
        return target in VALID_TRANSITIONS[self._state]

    def transition(self, target: CallState, *, reason: str = "") -> StateTransition:
        """Transition to `target` if permitted by `VALID_TRANSITIONS`."""
        if not self.can_transition_to(target):
            raise InvalidStateError(
                f"Cannot transition call state from {self._state.value!r} to {target.value!r}.",
                current_state=self._state.value,
            )
        record = StateTransition(
            from_state=self._state,
            to_state=target,
            timestamp=time.monotonic(),
            reason=reason,
        )
        self._state = target
        self._history.append(record)
        return record
