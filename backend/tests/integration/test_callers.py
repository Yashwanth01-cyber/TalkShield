"""Integration tests for GET /api/v1/callers/lookup."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.core.config import BACKEND_DIR, Settings
from app.db.models import CallerNumber, CallerReport, User
from app.db.session import DatabaseUnavailableError, create_db_engine, create_session_factory, get_db
from app.main import create_application
from app.services.phone_service import PhoneNumberProcessor
from app.services.reputation_service import ReputationService


def _setup_migrated_app(tmp_path: Path):
    db_path = tmp_path / "callers_test.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=db_url,
        phone_hmac_secret="test-caller-hmac-secret-0123456789abcdef",
    )
    application = create_application(settings=settings)
    return application, settings, db_url


def test_lookup_unknown_caller(tmp_path: Path) -> None:
    """Unknown valid international phone number returns found=false and no_warning."""
    application, _, _ = _setup_migrated_app(tmp_path)

    with TestClient(application) as client:
        response = client.get("/api/v1/callers/lookup", params={"phone_number": "+14155550199"})

    assert response.status_code == 200
    data = response.json()
    assert data["found"] is False
    assert data["risk_level"] == "unknown"
    assert data["reputation_score"] is None
    assert data["classification"] == "unrated"
    assert data["recommendation"] == "no_warning"


def test_lookup_known_caller_does_not_expose_raw_number_or_fingerprint(tmp_path: Path) -> None:
    """Known caller returns explainable risk metadata without raw phone or HMAC fingerprint."""
    application, settings, db_url = _setup_migrated_app(tmp_path)
    processor = PhoneNumberProcessor(settings)
    fp = processor.fingerprint_number("+44 20 7946 0958")

    engine = create_db_engine(db_url, settings=settings)
    session_factory = create_session_factory(engine)
    with session_factory() as session:
        users = [
            User(email=f"reporter{i}@example.com", password_hash="argon2id$stub")
            for i in range(4)
        ]
        caller = CallerNumber(
            number_fingerprint=fp.fingerprint,
            key_version=fp.key_version,
        )
        session.add_all([*users, caller])
        session.flush()

        for user in users:
            session.add(
                CallerReport(
                    user_id=user.id,
                    caller_number_id=caller.id,
                    report_category="financial_fraud",
                    report_status="verified",
                )
            )
        session.flush()
        ReputationService().recalculate_and_update(session, caller)
        session.commit()
    engine.dispose()

    with TestClient(application) as client:
        response = client.get("/api/v1/callers/lookup", params={"phone_number": "+442079460958"})

    assert response.status_code == 200
    data = response.json()
    assert data["found"] is True
    assert data["risk_level"] in {"high", "critical"}
    assert isinstance(data["reputation_score"], int)
    assert data["reputation_score"] >= 60
    assert data["classification"] == "confirmed_fraud"
    assert data["recommendation"] in {"warn", "strong_warning"}
    assert "number_fingerprint" not in data
    assert "phone_number" not in data
    assert fp.fingerprint not in response.text


def test_lookup_invalid_phone_number_returns_422(tmp_path: Path) -> None:
    """Invalid phone number returns 422 without leaking sensitive info."""
    application, _, _ = _setup_migrated_app(tmp_path)

    with TestClient(application) as client:
        response = client.get("/api/v1/callers/lookup", params={"phone_number": "not-a-phone"})

    assert response.status_code == 422


def test_lookup_database_failure_returns_safe_503(tmp_path: Path) -> None:
    """Database failure returns 503 without exposing SQL or connection strings."""
    application, _, _ = _setup_migrated_app(tmp_path)

    def _failing_db():
        raise DatabaseUnavailableError("Database operation failed.")

    application.dependency_overrides[get_db] = _failing_db

    with TestClient(application) as client:
        response = client.get("/api/v1/callers/lookup", params={"phone_number": "+14155550100"})

    assert response.status_code == 503
    assert response.json() == {"detail": "Service database is temporarily unavailable."}


def test_lookup_reflects_live_time_decay_over_stale_snapshot(tmp_path: Path) -> None:
    """Lookup reflects time-decayed live score even if DB snapshot was computed earlier."""
    from datetime import datetime, timedelta, timezone

    application, settings, db_url = _setup_migrated_app(tmp_path)
    processor = PhoneNumberProcessor(settings)
    fp = processor.fingerprint_number("+14155550188")

    engine = create_db_engine(db_url, settings=settings)
    with create_session_factory(engine)() as session:
        users = [
            User(
                email=f"decay{i}@example.com",
                password_hash="argon2id$stub",
                created_at=datetime.now(timezone.utc) - timedelta(days=200),
            )
            for i in range(4)
        ]
        caller = CallerNumber(
            number_fingerprint=fp.fingerprint,
            key_version=fp.key_version,
            reputation_score=95,
            risk_level="critical",
            classification="confirmed_fraud",
            total_reports=4,
            unique_reporters=4,
        )
        session.add_all([*users, caller])
        session.flush()
        for user in users:
            session.add(
                CallerReport(
                    user_id=user.id,
                    caller_number_id=caller.id,
                    report_category="spam",
                    report_status="pending",
                    created_at=datetime.now(timezone.utc) - timedelta(days=120),
                )
            )
        session.commit()
    engine.dispose()

    with TestClient(application) as client:
        response = client.get("/api/v1/callers/lookup", params={"phone_number": "+14155550188"})

    assert response.status_code == 200
    data = response.json()
    assert data["found"] is True
    assert data["reputation_score"] < 95
