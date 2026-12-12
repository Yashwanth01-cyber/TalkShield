"""Tests for TalkShield health check endpoints and hardened configuration."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.routes.health import check_database_readiness
from app.core.config import DEFAULT_ENV_FILE, Settings, get_settings
from app.main import create_application


@pytest.fixture(autouse=True)
def clear_settings_cache() -> Iterator[None]:
    """Ensure cached settings never leak across test cases."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Provide an isolated FastAPI TestClient instance."""
    settings = Settings(_env_file=None, environment="test", debug=False)
    application = create_application(settings=settings)
    with TestClient(application) as test_client:
        yield test_client


@pytest.mark.parametrize("endpoint", ["/health", "/api/v1/health"])
def test_health_endpoints_return_healthy(client: TestClient, endpoint: str) -> None:
    """Both root and versioned liveness endpoints return static healthy status."""
    response = client.get(endpoint)

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "service": "TalkShield API",
    }


def test_health_endpoints_do_not_expose_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Environment overrides must take effect safely without leaking into health responses."""
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("DEBUG", "true")
    get_settings.cache_clear()

    application = create_application()
    assert application.debug is True

    with TestClient(application) as test_client:
        for endpoint in ("/health", "/api/v1/health"):
            response = test_client.get(endpoint)
            payload = response.json()
            assert response.status_code == 200
            assert set(payload.keys()) == {"status", "service"}
            assert "environment" not in payload
            assert "debug" not in payload


def test_readiness_endpoint_reports_ready_when_database_is_ok() -> None:
    """Readiness endpoint returns 200 when required dependencies report ok."""
    settings = Settings(_env_file=None, environment="test")
    application = create_application(settings=settings)
    application.dependency_overrides[check_database_readiness] = lambda: "ok"

    with TestClient(application) as test_client:
        response = test_client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "service": "TalkShield API",
        "checks": {"database": "ok"},
    }


def test_readiness_endpoint_returns_503_when_database_unavailable() -> None:
    """Readiness endpoint returns 503 without leaking connection strings or credentials."""
    settings = Settings(_env_file=None, environment="test")
    application = create_application(settings=settings)
    application.dependency_overrides[check_database_readiness] = lambda: "unavailable"

    with TestClient(application) as test_client:
        response = test_client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "service": "TalkShield API",
        "checks": {"database": "unavailable"},
    }


def test_settings_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pydantic Settings should load overrides cleanly from environment variables."""
    monkeypatch.setenv("APP_NAME", "TalkShield Test")
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("PORT", "9000")

    settings = Settings(_env_file=None)

    assert settings.app_name == "TalkShield Test"
    assert settings.environment == "test"
    assert settings.port == 9000
    assert DEFAULT_ENV_FILE.name == ".env"
    assert DEFAULT_ENV_FILE.parent.name == "backend"


@pytest.mark.parametrize("bad_port", [0, -1, 65536])
def test_settings_reject_invalid_ports(bad_port: int) -> None:
    """Port must stay within the valid TCP port range 1..65535."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, port=bad_port)


@pytest.mark.parametrize("bad_prefix", ["", "api/v1", "/api/v1/"])
def test_settings_reject_invalid_api_prefix(bad_prefix: str) -> None:
    """API version prefix must start with '/' and not end with '/'."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, api_v1_prefix=bad_prefix)


def test_settings_reject_debug_in_production() -> None:
    """DEBUG=true must fail validation when ENVIRONMENT=production."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="production", debug=True)


def test_documentation_routes_disabled_in_production() -> None:
    """Swagger, ReDoc, and OpenAPI routes must be disabled in production."""
    prod_settings = Settings(
        _env_file=None,
        environment="production",
        debug=False,
        database_url="sqlite:///:memory:",
        phone_hmac_secret="prod-test-hmac-secret-0123456789abcdef0123",
        jwt_secret_key="test-key-" + "x" * 40,
    )
    prod_app = create_application(settings=prod_settings)

    with TestClient(prod_app) as test_client:
        assert test_client.get("/docs").status_code == 404
        assert test_client.get("/redoc").status_code == 404
        assert test_client.get("/openapi.json").status_code == 404


def test_documentation_routes_enabled_in_development() -> None:
    """Swagger, ReDoc, and OpenAPI routes remain enabled in development."""
    dev_settings = Settings(_env_file=None, environment="development", debug=False)
    dev_app = create_application(settings=dev_settings)

    with TestClient(dev_app) as test_client:
        assert test_client.get("/docs").status_code == 200
        assert test_client.get("/redoc").status_code == 200
        assert test_client.get("/openapi.json").status_code == 200
