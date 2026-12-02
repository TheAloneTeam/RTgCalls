"""Exception hierarchy for RTgCalls."""

from __future__ import annotations


class RTgCallsError(Exception):
    """Base exception for all RTgCalls errors."""


class ClientNotStartedError(RTgCallsError):
    """Raised when an operation requires a started RTgCalls instance."""


class InvalidArgumentError(RTgCallsError, ValueError):
    """Raised when a caller supplies an invalid argument."""


class InvalidStateError(RTgCallsError):
    """Raised when an operation is not valid in the current call state."""

    def __init__(self, message: str, *, current_state: str | None = None) -> None:
        super().__init__(message)
        self.current_state = current_state


class CallNotFoundError(RTgCallsError):
    """Raised when no active call exists for the given chat_id."""


class CallAlreadyExistsError(RTgCallsError):
    """Raised when attempting to join a chat that already has an active call."""


class AdapterError(RTgCallsError):
    """Base exception for Telegram client adapter failures."""


class UnsupportedClientError(AdapterError):
    """Raised when the provided Telegram client has no compatible adapter."""


class GroupCallNotFoundError(AdapterError):
    """Raised when a chat has no active group call and auto-create is disabled."""


class MediaError(RTgCallsError):
    """Base exception for media decoding and pipeline errors."""


class FFmpegNotFoundError(MediaError):
    """Raised when the configured FFmpeg binary cannot be found."""


class UnsupportedMediaError(MediaError):
    """Raised when a media source or codec cannot be decoded."""


class SeekNotSupportedError(MediaError):
    """Raised when seeking is requested on a non-seekable source."""


class StreamError(MediaError):
    """Raised when an active audio/video stream fails."""


class TransportError(RTgCallsError):
    """Raised when the underlying media transport fails."""


class NativeEngineError(RTgCallsError):
    """Raised when the native RTgCore engine encounters an error."""


class RoomError(RTgCallsError):
    """Base exception for RTgCalls Room System errors."""


class RoomNotFoundError(RoomError):
    """Raised when a room_id does not exist."""


class RoomAlreadyExistsError(RoomError):
    """Raised when creating a room with an already existing room_id."""


class RoomClosedError(RoomError):
    """Raised when operating on a closed room."""


class RoomFullError(RoomError):
    """Raised when a room has reached its max_participants limit."""


class RoomAuthorizationError(RoomError):
    """Raised when a caller lacks permission or provides an invalid access code."""


class DuplicateParticipantError(RoomError):
    """Raised when a participant attempts to join a room they are already in."""
