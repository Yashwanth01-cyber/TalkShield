"""Database engine, connection pooling, and session lifecycle management."""

from __future__ import annotations

import logging
from collections.abc import Generator
from typing import Any, Literal

from fastapi import Request
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class DatabaseUnavailableError(Exception):
    """Raised when the database cannot be reached or fails unexpectedly."""


def _is_sqlite_url(database_url: str) -> bool:
    return database_url.startswith("sqlite")


def create_db_engine(database_url: str, settings: Settings | None = None) -> Engine:
    """Create a configured SQLAlchemy Engine for PostgreSQL or isolated SQLite tests."""
    resolved = settings if settings is not None else get_settings()
    engine_kwargs: dict[str, Any] = {
        "echo": resolved.db_echo,
        "future": True,
    }

    if _is_sqlite_url(database_url):
        engine_kwargs["connect_args"] = {"check_same_thread": False}
        if database_url in {"sqlite://", "sqlite:///:memory:"}:
            engine_kwargs["poolclass"] = StaticPool
    else:
        engine_kwargs.update(
            {
                "pool_pre_ping": True,
                "pool_size": resolved.db_pool_size,
                "max_overflow": resolved.db_max_overflow,
                "pool_timeout": resolved.db_pool_timeout,
                "pool_recycle": resolved.db_pool_recycle,
            }
        )

    engine = create_engine(database_url, **engine_kwargs)

    if _is_sqlite_url(database_url):

        @event.listens_for(engine, "connect")
        def _enable_sqlite_foreign_keys(dbapi_connection: Any, _record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a SQLAlchemy session factory bound to the given engine."""
    return sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )


def init_db_state(settings: Settings) -> tuple[Engine | None, sessionmaker[Session] | None]:
    """Initialize database engine and session factory if DATABASE_URL is configured."""
    database_url = settings.get_database_url()
    if database_url is None:
        return None, None
    engine = create_db_engine(database_url, settings=settings)
    return engine, create_session_factory(engine)


def get_db(request: Request) -> Generator[Session, None, None]:
    """Yield a transactional SQLAlchemy session for a single HTTP request."""
    session_factory: sessionmaker[Session] | None = getattr(
        request.app.state,
        "db_sessionmaker",
        None,
    )
    if session_factory is None:
        raise DatabaseUnavailableError("Database is not configured.")

    session = session_factory()
    try:
        yield session
        session.commit()
    except DatabaseUnavailableError:
        session.rollback()
        raise
    except SQLAlchemyError as exc:
        session.rollback()
        logger.error("Database operation failed: %s", type(exc).__name__)
        raise DatabaseUnavailableError("Database operation failed.") from exc
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def probe_database(request: Request) -> Literal["ok", "unavailable", "not_configured"]:
    """Execute a lightweight SELECT 1 readiness check without exposing details."""
    session_factory: sessionmaker[Session] | None = getattr(
        request.app.state,
        "db_sessionmaker",
        None,
    )
    if session_factory is None:
        return "not_configured"

    session = session_factory()
    try:
        session.execute(text("SELECT 1"))
        return "ok"
    except Exception as exc:
        logger.warning("Database readiness check failed: %s", type(exc).__name__)
        return "unavailable"
    finally:
        session.close()
