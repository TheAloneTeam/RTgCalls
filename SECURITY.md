# Security Policy

## Supported Versions

| Version | Supported |
| ------- | --------- |
| 0.1.x   | Yes       |

## Reporting a Vulnerability

Please **do not** open public GitHub issues for security vulnerabilities, credential leaks, or memory-safety bugs in `RTgCore`.

Report vulnerabilities privately via GitHub Security Advisories on the repository, including:
- Affected version and platform
- Minimal reproduction steps
- Impact assessment

## Security Practices

- Never hardcode Telegram `api_id`, `api_hash`, bot tokens, or session strings in source code or tests.
- `RTgCalls` applies `SecretRedactionFilter` to `rtgcalls` logs to scrub common credential patterns.
- Untrusted media URLs and local paths are validated before invoking `ffprobe`/`ffmpeg`.
