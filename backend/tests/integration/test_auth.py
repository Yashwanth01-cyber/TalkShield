"""Authentication and authorization tests (Argon2id + JWT)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.core.config import BACKEND_DIR, Settings
from app.core.security import create_access_token
from app.db.models import User
from app.db.session import create_db_engine, create_session_factory
from app.main import create_application


def _setup_auth_app(tmp_path: Path):
    db_path = tmp_path / "auth_test.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=db_url,
        phone_hmac_secret="test-auth-hmac-secret-0123456789abcdef",
        jwt_secret_key="test-auth-jwt-secret-0123456789abcdef01",
    )
    application = create_application(settings=settings)
    return application, settings, db_url


def test_register_login_and_me_flow(tmp_path: Path) -> None:
    """User can register, login, and read /auth/me without exposing password hashes."""
    application, _, _ = _setup_auth_app(tmp_path)

    with TestClient(application) as client:
        reg_resp = client.post(
            "/api/v1/auth/register",
            json={"email": "Alice@Example.com", "password": "StrongPassword!123"},
        )
        assert reg_resp.status_code == 201
        reg_data = reg_resp.json()
        assert reg_data["email"] == "alice@example.com"
        assert "password" not in reg_data
        assert "password_hash" not in reg_data

        login_resp = client.post(
            "/api/v1/auth/login",
            json={"email": "alice@example.com", "password": "StrongPassword!123"},
        )
        assert login_resp.status_code == 200
        token_data = login_resp.json()
        assert token_data["token_type"] == "bearer"
        assert token_data["expires_in"] > 0

        me_resp = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token_data['access_token']}"},
        )
        assert me_resp.status_code == 200
        me_data = me_resp.json()
        assert me_data["email"] == "alice@example.com"
        assert "password_hash" not in me_data


def test_duplicate_email_and_weak_password_rejected(tmp_path: Path) -> None:
    """Duplicate emails return 409 and weak passwords return 422."""
    application, _, _ = _setup_auth_app(tmp_path)

    with TestClient(application) as client:
        weak = client.post(
            "/api/v1/auth/register",
            json={"email": "bob@example.com", "password": "weak"},
        )
        assert weak.status_code == 422
        assert "weak" not in weak.text

        first = client.post(
            "/api/v1/auth/register",
            json={"email": "bob@example.com", "password": "StrongPassword!123"},
        )
        assert first.status_code == 201

        dup = client.post(
            "/api/v1/auth/register",
            json={"email": "BOB@example.com", "password": "StrongPassword!123"},
        )
        assert dup.status_code == 409


def test_login_failure_invalid_and_expired_tokens(tmp_path: Path) -> None:
    """Wrong passwords, invalid tokens, expired tokens, and missing tokens fail with 401."""
    application, settings, db_url = _setup_auth_app(tmp_path)

    with TestClient(application) as client:
        client.post(
            "/api/v1/auth/register",
            json={"email": "carol@example.com", "password": "StrongPassword!123"},
        )

        bad_pw = client.post(
            "/api/v1/auth/login",
            json={"email": "carol@example.com", "password": "WrongPassword!999"},
        )
        assert bad_pw.status_code == 401

        no_auth = client.get("/api/v1/auth/me")
        assert no_auth.status_code == 401

        bad_token = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer not.a.valid.jwt"},
        )
        assert bad_token.status_code == 401

        engine = create_db_engine(db_url, settings=settings)
        with create_session_factory(engine)() as session:
            from sqlalchemy import select

            user = session.scalar(select(User).where(User.email == "carol@example.com"))
            assert user is not None
            expired_token, _ = create_access_token(
                subject=str(user.id),
                settings=settings,
                expires_delta=timedelta(seconds=-10),
            )
        engine.dispose()

        expired_resp = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {expired_token}"},
        )
        assert expired_resp.status_code == 401


def test_inactive_user_blocked_on_login_and_me(tmp_path: Path) -> None:
    """Inactive accounts receive 403 Forbidden on login and token usage."""
    application, settings, db_url = _setup_auth_app(tmp_path)

    with TestClient(application) as client:
        client.post(
            "/api/v1/auth/register",
            json={"email": "dave@example.com", "password": "StrongPassword!123"},
        )
        login_resp = client.post(
            "/api/v1/auth/login",
            json={"email": "dave@example.com", "password": "StrongPassword!123"},
        )
        token = login_resp.json()["access_token"]

        engine = create_db_engine(db_url, settings=settings)
        with create_session_factory(engine)() as session:
            from sqlalchemy import select

            user = session.scalar(select(User).where(User.email == "dave@example.com"))
            assert user is not None
            user.is_active = False
            session.commit()
        engine.dispose()

        blocked_login = client.post(
            "/api/v1/auth/login",
            json={"email": "dave@example.com", "password": "StrongPassword!123"},
        )
        blocked_me = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert blocked_login.status_code == 403
        assert blocked_me.status_code == 403
