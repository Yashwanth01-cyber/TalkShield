"""Sanitizers for user-provided free text."""

from __future__ import annotations

import re

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_PHONE_NUMBER_RE = re.compile(
    r"(?<!\w)\+?\(?\d(?:[\s()./-]*\d){6,14}\)?(?!\w)"
)


def sanitize_user_text(value: str) -> str:
    """Remove control characters and redact phone-like digit sequences."""
    cleaned = _CONTROL_CHARS_RE.sub("", value).strip()
    return _PHONE_NUMBER_RE.sub("[phone number redacted]", cleaned).strip()
