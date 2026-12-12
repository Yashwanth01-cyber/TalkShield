"""FastAPI application entrypoint for TalkShield."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes.auth import router as auth_router
from app.api.routes.callers import router as callers_router
from app.api.routes.disputes import router as disputes_router
from app.api.routes.health import health_check, router as health_router
from app.api.routes.reports import router as reports_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.rate_limit import InMemorySlidingWindowRateLimiter
from app.db.session import DatabaseUnavailableError, init_db_state

logger = logging.getLogger(__name__)

def _sanitize_validation_errors(errors: list[Any]) -> list[dict[str, Any]]:
    sanitized: list[dict[str, Any]] = []
    for err in errors:
        sanitized.append(
            {
                "type": err.get("type", "validation_error"),
                "loc": err.get("loc", ()),
                "msg": err.get("msg", "Invalid input."),
            }
        )
    return sanitized


def create_application(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings if settings is not None else get_settings()
    configure_logging(debug=resolved_settings.debug)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        engine, session_factory = init_db_state(resolved_settings)
        application.state.settings = resolved_settings
        application.state.db_engine = engine
        application.state.db_sessionmaker = session_factory
        if not hasattr(application.state, "rate_limiter"):
            application.state.rate_limiter = InMemorySlidingWindowRateLimiter()
        try:
            yield
        finally:
            if engine is not None:
                engine.dispose()

    docs_url = None if resolved_settings.is_production else "/docs"
    redoc_url = None if resolved_settings.is_production else "/redoc"
    openapi_url = None if resolved_settings.is_production else "/openapi.json"

    application = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        debug=resolved_settings.debug,
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
        lifespan=lifespan,
    )

    # Pre-bind state for callers/tests that inspect app before lifespan startup.
    application.state.settings = resolved_settings
    application.state.db_engine = None
    application.state.db_sessionmaker = None
    application.state.rate_limiter = InMemorySlidingWindowRateLimiter()

    if resolved_settings.cors_allowed_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=resolved_settings.cors_allowed_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type"],
        )

    @application.middleware("http")
    async def apply_security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if request.url.path.startswith(resolved_settings.api_v1_prefix):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @application.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"detail": _sanitize_validation_errors(list(exc.errors()))},
        )

    @application.exception_handler(DatabaseUnavailableError)
    async def handle_database_unavailable(
        _request: Request,
        _exc: DatabaseUnavailableError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": "Service database is temporarily unavailable."},
        )

    @application.exception_handler(Exception)
    async def handle_unexpected_exception(
        _request: Request,
        exc: Exception,
    ) -> JSONResponse:
        logger.error("Unhandled request error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An internal server error occurred."},
        )

    application.add_api_route(
        "/health",
        health_check,
        methods=["GET"],
        tags=["health"],
        include_in_schema=False,
    )
    application.include_router(
        health_router,
        prefix=resolved_settings.api_v1_prefix,
        tags=["health"],
    )
    application.include_router(
        auth_router,
        prefix=resolved_settings.api_v1_prefix,
    )
    application.include_router(
        callers_router,
        prefix=resolved_settings.api_v1_prefix,
    )
    application.include_router(
        reports_router,
        prefix=resolved_settings.api_v1_prefix,
    )
    application.include_router(
        disputes_router,
        prefix=resolved_settings.api_v1_prefix,
    )

    return application


app = create_application()
