"""Shared FastAPI dependencies for settings, authentication, and rate limiting."""

from __future__ import annotations

import uuid
from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rate_limit import InMemorySlidingWindowRateLimiter
from app.core.security import AuthConfigurationError, TokenValidationError, decode_access_token
from app.db.models import User
from app.db.session import get_db

_BEARER_SCHEME = HTTPBearer(auto_error=False)


def get_runtime_settings(request: Request) -> Settings:
    """Return runtime Settings bound to the FastAPI app state."""
    return getattr(request.app.state, "settings", None) or get_settings()


def get_rate_limiter(request: Request) -> InMemorySlidingWindowRateLimiter:
    """Return the per-application in-memory rate limiter."""
    limiter: InMemorySlidingWindowRateLimiter | None = getattr(
        request.app.state,
        "rate_limiter",
        None,
    )
    if limiter is None:
        limiter = InMemorySlidingWindowRateLimiter()
        request.app.state.rate_limiter = limiter
    return limiter


def _extract_client_identifier(request: Request) -> str:
    if request.client is not None and request.client.host:
        return request.client.host
    return "unknown"


def rate_limit(
    bucket: str,
    limit_getter: Callable[[Settings], int],
) -> Callable[[Request, Response, Settings, InMemorySlidingWindowRateLimiter], None]:
    """Build a FastAPI dependency enforcing per-bucket sliding-window rate limits."""

    def _dependency(
        request: Request,
        response: Response,
        settings: Settings = Depends(get_runtime_settings),
        limiter: InMemorySlidingWindowRateLimiter = Depends(get_rate_limiter),
    ) -> None:
        if not settings.rate_limit_enabled:
            return

        limit = limit_getter(settings)
        client_id = _extract_client_identifier(request)
        result = limiter.check(
            f"{bucket}:{client_id}",
            limit=limit,
            window_seconds=settings.rate_limit_window_seconds,
        )
        if not result.allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please try again later.",
                headers={
                    "Retry-After": str(result.retry_after_seconds),
                    "X-RateLimit-Limit": str(result.limit),
                    "X-RateLimit-Remaining": "0",
                },
            )
        response.headers["X-RateLimit-Limit"] = str(result.limit)
        response.headers["X-RateLimit-Remaining"] = str(result.remaining)

    return _dependency


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_BEARER_SCHEME),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_runtime_settings),
) -> User:
    """Authenticate the request via Bearer JWT and return the corresponding User."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials, settings)
        user_id = uuid.UUID(payload["sub"])
    except AuthConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is temporarily unavailable.",
        ) from exc
    except (TokenValidationError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive.",
        )
    return user
