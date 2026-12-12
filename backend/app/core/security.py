"""Password hashing (Argon2id) and JWT authentication utilities."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from jwt import InvalidTokenError as PyJWTError

from app.core.config import Settings

_PASSWORD_HASHER = PasswordHasher(type=Type.ID)


class AuthConfigurationError(RuntimeError):
    """Raised when JWT signing configuration is missing."""


class TokenValidationError(Exception):
    """Raised when an access token is missing, malformed, expired, or invalid."""


def validate_password_strength(password: str, *, email: str | None = None) -> str:
    """Enforce baseline password complexity without logging or echoing the password."""
    if len(password) < 10 or len(password) > 128:
        raise ValueError("Password must be between 10 and 128 characters long.")
    if not any(ch.isupper() for ch in password):
        raise ValueError("Password must include at least one uppercase letter.")
    if not any(ch.islower() for ch in password):
        raise ValueError("Password must include at least one lowercase letter.")
    if not any(ch.isdigit() for ch in password):
        raise ValueError("Password must include at least one digit.")
    if not any(not ch.isalnum() for ch in password):
        raise ValueError("Password must include at least one special character.")
    if email:
        local_part = email.split("@", 1)[0].strip().lower()
        if local_part and len(local_part) >= 4 and local_part in password.lower():
            raise ValueError("Password must not contain the account email.")
    return password


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _PASSWORD_HASHER.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    try:
        return _PASSWORD_HASHER.verify(password_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def dummy_password_verify(plain_password: str) -> None:
    """Run constant-work Argon2id verification on login misses to reduce timing leaks."""
    _DUMMY_HASH = (
        "$argon2id$v=19$m=65536,t=3,p=4$"
        "c29tZXNhbHR2YWx1ZTEyMw$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    )
    verify_password(plain_password, _DUMMY_HASH)


def create_access_token(
    *,
    subject: str,
    settings: Settings,
    expires_delta: timedelta | None = None,
) -> tuple[str, int]:
    """Create a signed JWT access token and return (token, expires_in_seconds)."""
    if settings.jwt_secret_key is None:
        raise AuthConfigurationError("JWT_SECRET_KEY is not configured.")

    now = datetime.now(timezone.utc)
    delta = expires_delta or timedelta(minutes=settings.jwt_access_token_expire_minutes)
    expires_at = now + delta

    payload: dict[str, Any] = {
        "sub": subject,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(
        payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    return token, max(1, int(delta.total_seconds()))


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    """Validate and decode a JWT access token."""
    if settings.jwt_secret_key is None:
        raise AuthConfigurationError("JWT_SECRET_KEY is not configured.")

    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "iat", "type"]},
        )
    except PyJWTError as exc:
        raise TokenValidationError("Invalid or expired authentication token.") from exc

    if payload.get("type") != "access":
        raise TokenValidationError("Invalid token type.")
    if not isinstance(payload.get("sub"), str) or not payload["sub"]:
        raise TokenValidationError("Token subject is invalid.")
    return payload
