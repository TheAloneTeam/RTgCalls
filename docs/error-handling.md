# Error Handling

All library exceptions inherit from `RTgCallsError`.

- `ClientNotStartedError`: Raised when calling methods before `await calls.start()`.
- `InvalidArgumentError`: Raised on invalid `chat_id`, `volume`, `speed`, `seek_seconds`, or config values.
- `InvalidStateError`: Raised when an operation is invalid for the current `CallState`.
- `CallNotFoundError` / `CallAlreadyExistsError`: Raised when joining an existing call or acting on a missing one.
- `FFmpegNotFoundError` / `UnsupportedMediaError` / `StreamError`: Raised on missing FFmpeg or decoding errors.
- `TransportError`: Raised when `MediaTransportProtocol` fails or `ExternalWebRTCTransport` is unbound.
