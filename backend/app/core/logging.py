"""Logging hygiene utilities to redact sensitive tokens, credentials, and phone numbers."""

from __future__ import annotations

import logging
import re

_BEARER_PATTERN = re.compile(r"(Bearer\s+)[A-Za-z0-9\-_\.=]+", re.IGNORECASE)
_JWT_PATTERN = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")
_PHONE_QUERY_PATTERN = re.compile(r"((?:phone_number|phone|number)=)[^&\s\"']+", re.IGNORECASE)
_SECRET_KV_PATTERN = re.compile(
    r"((?:password|secret|token|hmac|authorization)\s*[=:]\s*)[^\s,;\"']+",
    re.IGNORECASE,
)


def sanitize_log_text(text: str) -> str:
    """Redact sensitive credentials, tokens, and phone query parameters from log text."""
    redacted = _BEARER_PATTERN.sub(r"\1[REDACTED]", text)
    redacted = _JWT_PATTERN.sub("[REDACTED_JWT]", redacted)
    redacted = _PHONE_QUERY_PATTERN.sub(r"\1[REDACTED_PHONE]", redacted)
    redacted = _SECRET_KV_PATTERN.sub(r"\1[REDACTED]", redacted)
    return redacted


class SensitiveDataFilter(logging.Filter):
    """Logging filter that scrubs sensitive data from formatted log messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
        except Exception:
            rendered = str(record.msg)
        record.msg = sanitize_log_text(rendered)
        record.args = ()
        return True


def configure_logging(*, debug: bool = False) -> None:
    """Configure application and server loggers with sensitive-data scrubbing."""
    level = logging.DEBUG if debug else logging.INFO
    root_logger = logging.getLogger()
    if not root_logger.handlers:
        logging.basicConfig(
            level=level,
            format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        )
    else:
        root_logger.setLevel(level)

    sensitive_filter = SensitiveDataFilter()
    for logger_name in ("", "app", "uvicorn", "uvicorn.access", "uvicorn.error"):
        target_logger = logging.getLogger(logger_name)
        if not any(isinstance(f, SensitiveDataFilter) for f in target_logger.filters):
            target_logger.addFilter(sensitive_filter)
        for handler in target_logger.handlers:
            if not any(isinstance(f, SensitiveDataFilter) for f in handler.filters):
                handler.addFilter(sensitive_filter)
