# Security

- **Credential Hygiene**: Never hardcode `api_id`, `api_hash`, bot tokens, or session strings.
- **Log Redaction**: `SecretRedactionFilter` scrubs bot tokens, `api_hash`, and session strings from `rtgcalls` logs.
- **Input Validation**: `validate_source()` restricts URL schemes and verifies local files before invoking FFmpeg.
- **Sanitized Diagnostics**: `collect_diagnostics(calls)` exposes only non-sensitive state and metrics.
