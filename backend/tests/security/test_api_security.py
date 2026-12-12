"""API security tests: rate limiting, CORS, logging hygiene, and safe error handling."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import BACKEND_DIR, Settings
from app.core.logging import sanitize_log_text
from app.main import create_application


def _make_security_app(
    tmp_path: Path,
    *,
    cors_origins: list[str] | None = None,
    rate_limit_lookup: int = 2,
    rate_limit_auth_login: int = 2,
):
    db_path = tmp_path / "security_test.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=db_url,
        phone_hmac_secret="test-security-hmac-secret-0123456789abcdef",
        jwt_secret_key="test-security-jwt-secret-0123456789abcdef01",
        cors_allowed_origins=cors_origins or [],
        rate_limit_enabled=True,
        rate_limit_lookup=rate_limit_lookup,
        rate_limit_auth_login=rate_limit_auth_login,
    )
    return create_application(settings=settings)


def test_rate_limiting_enforced_with_retry_after(tmp_path: Path) -> None:
    """Rate limiter returns 429 Too Many Requests and Retry-After once threshold is exceeded."""
    app = _make_security_app(tmp_path, rate_limit_lookup=2, rate_limit_auth_login=2)

    with TestClient(app) as client:
        r1 = client.get("/api/v1/callers/lookup", params={"phone_number": "+14155550100"})
        r2 = client.get("/api/v1/callers/lookup", params={"phone_number": "+14155550101"})
        r3 = client.get("/api/v1/callers/lookup", params={"phone_number": "+14155550102"})

        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r3.status_code == 429
        assert "Retry-After" in r3.headers

        l1 = client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@example.com", "password": "SomePassword!123"},
        )
        l2 = client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@example.com", "password": "SomePassword!123"},
        )
        l3 = client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@example.com", "password": "SomePassword!123"},
        )
        assert l1.status_code == 401
        assert l2.status_code == 401
        assert l3.status_code == 429


def test_cors_configuration_and_production_wildcard_rejected(tmp_path: Path) -> None:
    """Configured CORS origins are respected and '*' is forbidden in production."""
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment="production",
            debug=False,
            database_url="sqlite:///:memory:",
            phone_hmac_secret="prod-test-hmac-secret-0123456789abcdef0123",
            jwt_secret_key="test-key-" + "x" * 40,
            cors_allowed_origins=["*"],
        )

    app = _make_security_app(tmp_path, cors_origins=["https://app.talkshield.example"])
    with TestClient(app) as client:
        allowed = client.get(
            "/api/v1/health",
            headers={"Origin": "https://app.talkshield.example"},
        )
        blocked = client.get(
            "/api/v1/health",
            headers={"Origin": "https://evil.example"},
        )

    assert allowed.headers.get("access-control-allow-origin") == "https://app.talkshield.example"
    assert "access-control-allow-origin" not in blocked.headers


def test_security_headers_and_sanitized_validation_errors(tmp_path: Path) -> None:
    """Security headers are set and validation errors never echo raw passwords or phone numbers."""
    app = _make_security_app(tmp_path)

    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/auth/register",
            json={"email": "user@example.com", "password": "bad"},
        )

    assert resp.status_code == 422
    assert "bad" not in resp.text
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("Cache-Control") == "no-store"


def test_unhandled_exception_does_not_leak_internals(tmp_path: Path) -> None:
    """Unexpected server exceptions return generic 500 JSON without stack traces."""
    app = _make_security_app(tmp_path)

    @app.get("/api/v1/_test_crash")
    def _crash() -> None:
        raise RuntimeError("postgresql://secret_user:secret_pass@db/prod crashed")

    with TestClient(app, raise_server_exceptions=False) as client:
        resp = client.get("/api/v1/_test_crash")

    assert resp.status_code == 500
    assert resp.json() == {"detail": "An internal server error occurred."}
    assert "secret_pass" not in resp.text
    assert "RuntimeError" not in resp.text


def test_log_sanitization_scrubs_sensitive_values() -> None:
    """Log sanitizer masks Bearer tokens, JWTs, phone query params, and passwords."""
    sample = (
        "GET /api/v1/callers/lookup?phone_number=+14155550100 "
        "Authorization=Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.signature123 "
        "password=SuperSecret!1"
    )
    cleaned = sanitize_log_text(sample)

    assert "+14155550100" not in cleaned
    assert "eyJhbGciOiJIUzI1NiJ9" not in cleaned
    assert "SuperSecret!1" not in cleaned
    assert "[REDACTED_PHONE]" in cleaned
    assert "[REDACTED]" in cleaned


def test_malformed_json_validation_error_never_echoes_secret_payload(tmp_path: Path) -> None:
    """Malformed JSON bodies must not echo raw password or phone snippets in 422 responses."""
    app = _make_security_app(tmp_path)

    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/auth/login",
            content='{"email": "a@b.com", "password": "VerySecretPassword!1",',
            headers={"Content-Type": "application/json"},
        )

    assert resp.status_code == 422
    assert "VerySecretPassword!1" not in resp.text


def test_rate_limiter_pruning_exact_retry_after_and_concurrency() -> None:
    """Rate limiter prunes stale buckets, bounds Retry-After, and is thread-safe."""
    from concurrent.futures import ThreadPoolExecutor

    from app.core.rate_limit import InMemorySlidingWindowRateLimiter

    limiter = InMemorySlidingWindowRateLimiter(max_buckets=3)
    assert limiter.check("k1", limit=1, window_seconds=60, now=100.0).allowed is True
    blocked = limiter.check("k1", limit=1, window_seconds=60, now=100.0)
    assert blocked.allowed is False
    assert blocked.retry_after_seconds == 60

    # Stale k1 pruned when new buckets arrive after window expires
    assert limiter.check("k2", limit=1, window_seconds=60, now=200.0).allowed is True
    assert limiter.check("k3", limit=1, window_seconds=60, now=200.0).allowed is True
    assert limiter.check("k4", limit=1, window_seconds=60, now=200.0).allowed is True
    assert len(limiter._buckets) <= 3

    concurrent_limiter = InMemorySlidingWindowRateLimiter()

    def _hit(_: int) -> bool:
        return concurrent_limiter.check("shared", limit=5, window_seconds=60, now=100.0).allowed

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(_hit, range(20)))

    assert sum(1 for ok in outcomes if ok) == 5
    assert sum(1 for ok in outcomes if not ok) == 15


def test_cors_rejects_invalid_scheme_and_staging_wildcard() -> None:
    """Invalid CORS origin schemes and staging wildcards fail validation."""
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment="development",
            cors_allowed_origins=["null"],
        )

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment="staging",
            database_url="sqlite:///:memory:",
            phone_hmac_secret="staging-hmac-secret-0123456789abcdef01234",
            jwt_secret_key="staging-jwt-secret-0123456789abcdef012345",
            cors_allowed_origins=["*"],
        )
