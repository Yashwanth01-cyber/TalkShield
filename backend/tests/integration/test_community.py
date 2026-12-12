"""Community reporting and dispute workflow tests."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import BACKEND_DIR, Settings
from app.db.models import CallerDispute, CallerReport, User
from app.main import create_application


def _setup_community_app(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "community_test.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=db_url,
        phone_hmac_secret="test-community-hmac-secret-0123456789abcdef",
        jwt_secret_key="test-community-jwt-secret-0123456789abcdef01",
    )
    return TestClient(create_application(settings=settings))


def _register_and_login(client: TestClient, email: str) -> str:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword!123"},
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword!123"},
    )
    assert login.status_code == 200
    return login.json()["access_token"]


def test_unauthenticated_reports_and_disputes_rejected(tmp_path: Path) -> None:
    """Reports and disputes require valid authentication."""
    with _setup_community_app(tmp_path) as client:
        r1 = client.post(
            "/api/v1/reports",
            json={"phone_number": "+14155550100", "category": "spam"},
        )
        r2 = client.get("/api/v1/reports/me")
        r3 = client.post(
            "/api/v1/disputes",
            json={"phone_number": "+14155550100", "reason": "Legitimate business line"},
        )

    assert r1.status_code == 401
    assert r2.status_code == 401
    assert r3.status_code == 401


def test_report_submission_duplicate_prevention_and_ownership(tmp_path: Path) -> None:
    """Authenticated users can submit reports, cannot duplicate, and only see their own."""
    with _setup_community_app(tmp_path) as client:
        token_a = _register_and_login(client, "usera@example.com")
        token_b = _register_and_login(client, "userb@example.com")

        # Reject arbitrary score fields
        tampered = client.post(
            "/api/v1/reports",
            headers={"Authorization": f"Bearer {token_a}"},
            json={
                "phone_number": "+14155550100",
                "category": "phishing_attempt",
                "reputation_score": 100,
            },
        )
        assert tampered.status_code == 422

        created = client.post(
            "/api/v1/reports",
            headers={"Authorization": f"Bearer {token_a}"},
            json={
                "phone_number": "+1 (415) 555-0100",
                "category": "phishing_attempt",
                "description": "Claimed to be bank security team",
            },
        )
        assert created.status_code == 201
        created_data = created.json()
        assert created_data["report_status"] == "pending"
        assert created_data["caller_risk_level"] == "low"
        assert "+14155550100" not in created.text

        # Duplicate by same user (even differently formatted number) returns 409
        duplicate = client.post(
            "/api/v1/reports",
            headers={"Authorization": f"Bearer {token_a}"},
            json={
                "phone_number": "+14155550100",
                "category": "spam",
            },
        )
        assert duplicate.status_code == 409

        # Ownership isolation on /reports/me
        own_a = client.get(
            "/api/v1/reports/me",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        own_b = client.get(
            "/api/v1/reports/me",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert own_a.status_code == 200
        assert own_a.json()["total"] == 1
        assert own_b.status_code == 200
        assert own_b.json()["total"] == 0


def test_dispute_submission_preserves_community_reports(tmp_path: Path) -> None:
    """Users can submit disputes for known numbers without erasing community reports."""
    with _setup_community_app(tmp_path) as client:
        token_a = _register_and_login(client, "reporter@example.com")
        token_b = _register_and_login(client, "disputer@example.com")

        missing_dispute = client.post(
            "/api/v1/disputes",
            headers={"Authorization": f"Bearer {token_b}"},
            json={
                "phone_number": "+442079460958",
                "reason": "This is a verified hospital main switchboard.",
            },
        )
        assert missing_dispute.status_code == 404

        client.post(
            "/api/v1/reports",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"phone_number": "+442079460958", "category": "spam"},
        )

        dispute = client.post(
            "/api/v1/disputes",
            headers={"Authorization": f"Bearer {token_b}"},
            json={
                "phone_number": "+44 20 7946 0958",
                "reason": "This is a verified hospital main switchboard.",
            },
        )
        assert dispute.status_code == 201
        assert dispute.json()["dispute_status"] == "pending"

        # Duplicate dispute rejected
        dup_dispute = client.post(
            "/api/v1/disputes",
            headers={"Authorization": f"Bearer {token_b}"},
            json={
                "phone_number": "+442079460958",
                "reason": "Submitting duplicate dispute.",
            },
        )
        assert dup_dispute.status_code == 409

        # Underlying report remains intact in reporter's /reports/me and lookup
        own_reports = client.get(
            "/api/v1/reports/me",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert own_reports.json()["total"] == 1

        lookup = client.get(
            "/api/v1/callers/lookup",
            params={"phone_number": "+442079460958"},
        )
        assert lookup.status_code == 200
        assert lookup.json()["found"] is True
        assert lookup.json()["total_reports"] == 1


def test_reports_pagination_and_dispute_daily_quota(tmp_path: Path) -> None:
    """GET /reports/me paginates cleanly and daily dispute quota returns 429."""
    from app.services.report_service import ReportService

    with _setup_community_app(tmp_path) as client:
        token_reporter = _register_and_login(client, "pager_rep@example.com")
        token_disputer = _register_and_login(client, "pager_disp@example.com")

        # Create 3 reports for pagination check
        for idx in range(3):
            resp = client.post(
                "/api/v1/reports",
                headers={"Authorization": f"Bearer {token_reporter}"},
                json={"phone_number": f"+1415555011{idx}", "category": "spam"},
            )
            assert resp.status_code == 201

        page1 = client.get(
            "/api/v1/reports/me",
            params={"limit": 2, "offset": 0},
            headers={"Authorization": f"Bearer {token_reporter}"},
        )
        page2 = client.get(
            "/api/v1/reports/me",
            params={"limit": 2, "offset": 2},
            headers={"Authorization": f"Bearer {token_reporter}"},
        )
        assert page1.status_code == 200
        assert page1.json()["total"] == 3
        assert len(page1.json()["items"]) == 2
        assert page2.status_code == 200
        assert len(page2.json()["items"]) == 1

        # Create enough reported numbers to exceed MAX_DISPUTES_PER_USER_PER_DAY
        max_disputes = ReportService.MAX_DISPUTES_PER_USER_PER_DAY
        for idx in range(3, max_disputes + 1):
            r = client.post(
                "/api/v1/reports",
                headers={"Authorization": f"Bearer {token_reporter}"},
                json={"phone_number": f"+141555502{idx:02d}", "category": "spam"},
            )
            assert r.status_code == 201

        for idx in range(max_disputes):
            num = f"+1415555011{idx}" if idx < 3 else f"+141555502{idx:02d}"
            d = client.post(
                "/api/v1/disputes",
                headers={"Authorization": f"Bearer {token_disputer}"},
                json={"phone_number": num, "reason": "Legitimate business line callback."},
            )
            assert d.status_code == 201

        # Clear HTTP sliding-window limiter so this specifically verifies DB daily dispute quota
        client.app.state.rate_limiter.clear()
        over = client.post(
            "/api/v1/disputes",
            headers={"Authorization": f"Bearer {token_disputer}"},
            json={
                "phone_number": f"+141555502{max_disputes:02d}",
                "reason": "Legitimate business line callback.",
            },
        )
        assert over.status_code == 429
        assert "Daily dispute submission limit reached" in over.json()["detail"]


def test_phone_numbers_in_free_text_are_redacted_before_persistence(
    tmp_path: Path,
) -> None:
    """Report descriptions and dispute reasons must not persist phone-like sequences."""
    raw_number = "+14155550199"
    formatted_number = "+1 (415) 555-0199"
    caller_number = "+14155550100"

    with _setup_community_app(tmp_path) as client:
        token = _register_and_login(client, "privacy@example.com")
        headers = {"Authorization": f"Bearer {token}"}
        report = client.post(
            "/api/v1/reports",
            headers=headers,
            json={
                "phone_number": caller_number,
                "category": "spam",
                "description": f"Call the reporter at {formatted_number} about this.",
            },
        )
        dispute = client.post(
            "/api/v1/disputes",
            headers=headers,
            json={
                "phone_number": caller_number,
                "reason": f"Contact {raw_number} about this caller.",
            },
        )

        assert report.status_code == 201
        assert dispute.status_code == 201
        assert raw_number not in report.text
        assert formatted_number not in report.text
        assert raw_number not in dispute.text
        assert formatted_number not in dispute.text
        assert "[phone number redacted]" in report.json()["description"]
        assert "[phone number redacted]" in dispute.json()["reason"]

        with client.app.state.db_sessionmaker() as session:
            user = session.scalar(select(User).where(User.email == "privacy@example.com"))
            assert user is not None
            saved_report = session.scalar(
                select(CallerReport).where(CallerReport.user_id == user.id)
            )
            saved_dispute = session.scalar(
                select(CallerDispute).where(CallerDispute.user_id == user.id)
            )
            assert saved_report is not None
            assert saved_dispute is not None
            assert raw_number not in (saved_report.description or "")
            assert formatted_number not in (saved_report.description or "")
            assert raw_number not in saved_dispute.reason
            assert formatted_number not in saved_dispute.reason
