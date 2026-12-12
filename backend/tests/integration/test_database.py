"""Database integration, model constraint, and Alembic migration tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app.core.config import BACKEND_DIR, Settings
from app.db.models import CallerDispute, CallerNumber, CallerReport, User
from app.db.session import create_db_engine, create_session_factory
from app.main import create_application


def _run_alembic_upgrade(db_path: Path) -> str:
    db_url = f"sqlite:///{db_path.as_posix()}"
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")
    return db_url


def test_alembic_upgrade_and_downgrade(tmp_path: Path) -> None:
    """Alembic migrations cleanly create and tear down all MVP tables."""
    db_path = tmp_path / "migration_test.db"
    db_url = _run_alembic_upgrade(db_path)

    engine = create_db_engine(db_url)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert {"users", "caller_numbers", "caller_reports", "caller_disputes"}.issubset(
        tables
    )

    caller_columns = {col["name"] for col in inspector.get_columns("caller_numbers")}
    assert "number_fingerprint" in caller_columns
    assert "phone_number" not in caller_columns
    assert "raw_number" not in caller_columns
    engine.dispose()

    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.downgrade(alembic_cfg, "base")

    engine = create_db_engine(db_url)
    inspector = inspect(engine)
    assert "users" not in set(inspector.get_table_names())
    engine.dispose()


def test_model_relationships_and_constraints(tmp_path: Path) -> None:
    """Models enforce unique constraints, foreign keys, and relationships."""
    db_url = _run_alembic_upgrade(tmp_path / "models_test.db")
    engine = create_db_engine(db_url)
    session_factory = create_session_factory(engine)

    with session_factory() as session:
        user = User(email="alice@example.com", password_hash="argon2id$stubhash")
        caller = CallerNumber(
            number_fingerprint="a" * 64,
            key_version="v1",
            reputation_score=45,
            risk_level="medium",
            classification="spam",
        )
        session.add_all([user, caller])
        session.flush()

        report = CallerReport(
            user_id=user.id,
            caller_number_id=caller.id,
            report_category="spam",
            description="Repeated unsolicited call",
        )
        dispute = CallerDispute(
            user_id=user.id,
            caller_number_id=caller.id,
            reason="Legitimate courier callback",
        )
        session.add_all([report, dispute])
        session.commit()

        session.refresh(user)
        session.refresh(caller)
        assert len(user.reports) == 1
        assert len(user.disputes) == 1
        assert caller.reports[0].user_id == user.id

    # Unique email constraint
    with session_factory() as session:
        session.add(User(email="alice@example.com", password_hash="argon2id$other"))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()

    # Unique report per user + caller_number constraint
    with session_factory() as session:
        session.add(
            CallerReport(
                user_id=user.id,
                caller_number_id=caller.id,
                report_category="telemarketing",
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()

    # Foreign key enforcement
    with session_factory() as session:
        import uuid

        session.add(
            CallerReport(
                user_id=uuid.uuid4(),
                caller_number_id=caller.id,
                report_category="spam",
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()

    engine.dispose()


def test_readiness_endpoint_with_real_migrated_database(tmp_path: Path) -> None:
    """GET /api/v1/health/ready returns 200 ok when connected to a working database."""
    db_url = _run_alembic_upgrade(tmp_path / "ready_test.db")
    settings = Settings(_env_file=None, environment="test", database_url=db_url)
    application = create_application(settings=settings)

    with TestClient(application) as client:
        response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "service": "TalkShield API",
        "checks": {"database": "ok"},
    }


def test_production_requires_database_url() -> None:
    """Production and staging environments must fail safely if DATABASE_URL is missing."""
    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings(
            _env_file=None,
            environment="production",
            debug=False,
            database_url=None,
            phone_hmac_secret="prod-test-hmac-secret-0123456789abcdef0123",
            jwt_secret_key="test-key-" + "x" * 40,
        )


def test_readiness_endpoint_without_database_url() -> None:
    """GET /api/v1/health/ready returns 503 not_configured when DATABASE_URL is unset."""
    settings = Settings(_env_file=None, environment="test", database_url=None)
    application = create_application(settings=settings)

    with TestClient(application) as client:
        response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "service": "TalkShield API",
        "checks": {"database": "not_configured"},
    }
