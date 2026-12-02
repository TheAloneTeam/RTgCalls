"""Structured logging and secret redaction for RTgCalls."""

from __future__ import annotations

import logging
import re

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(bot\d+:[A-Za-z0-9_-]{20,})"),
    re.compile(r"(api_hash\s*[=:]\s*['\"]?)([A-Fa-f0-9]{16,})(['\"]?)", re.IGNORECASE),
    re.compile(r"(session_string\s*[=:]\s*['\"]?)([A-Za-z0-9+/=_-]{20,})(['\"]?)", re.IGNORECASE),
)


def redact_secrets(text: str) -> str:
    """Redact known Telegram secret formats from log strings."""
    result = _SECRET_PATTERNS[0].sub("[REDACTED_BOT_TOKEN]", text)
    result = _SECRET_PATTERNS[1].sub(r"\1[REDACTED_API_HASH]\3", result)
    result = _SECRET_PATTERNS[2].sub(r"\1[REDACTED_SESSION]\3", result)
    return result


class SecretRedactionFilter(logging.Filter):
    """Logging filter that scrubs Telegram credentials from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(redact_secrets(a) if isinstance(a, str) else a for a in record.args)
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v) if isinstance(v, str) else v for k, v in record.args.items()
                }
        return True


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure the `rtgcalls` logger with secret redaction."""
    logger = logging.getLogger("rtgcalls")
    if logger.level == logging.NOTSET:
        logger.setLevel(level)
    if not any(isinstance(f, SecretRedactionFilter) for f in logger.filters):
        logger.addFilter(SecretRedactionFilter())
    if not logger.handlers and not logging.getLogger().handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
        )
        handler.addFilter(SecretRedactionFilter())
        logger.addHandler(handler)
    return logger
