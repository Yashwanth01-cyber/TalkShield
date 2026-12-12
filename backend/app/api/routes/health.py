"""Health check endpoints for liveness and readiness verification."""

from typing import Literal

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel

from app.db.session import probe_database

router = APIRouter()

SERVICE_NAME = "TalkShield API"


class HealthResponse(BaseModel):
    """Schema returned by the service liveness endpoint."""

    status: Literal["healthy"]
    service: str


class ReadinessChecks(BaseModel):
    """Dependency status summary for service readiness."""

    database: Literal["ok", "unavailable", "not_configured"]


class ReadinessResponse(BaseModel):
    """Schema returned by the service readiness endpoint."""

    status: Literal["ready", "not_ready"]
    service: str
    checks: ReadinessChecks


def check_database_readiness(
    request: Request,
) -> Literal["ok", "unavailable", "not_configured"]:
    """Check PostgreSQL / configured database readiness via SELECT 1."""
    return probe_database(request)


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Service liveness check",
    description="Returns static service liveness status without depending on external services.",
)
def health_check() -> HealthResponse:
    """Return static service liveness metadata."""
    return HealthResponse(status="healthy", service=SERVICE_NAME)


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Service readiness check",
    description=(
        "Reports whether required backend dependencies are operational without "
        "exposing credentials or internal connection details."
    ),
)
def readiness_check(
    response: Response,
    db_status: Literal["ok", "unavailable", "not_configured"] = Depends(
        check_database_readiness
    ),
) -> ReadinessResponse:
    """Verify downstream dependency readiness for serving traffic."""
    is_ready = db_status == "ok"
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(
        status="ready" if is_ready else "not_ready",
        service=SERVICE_NAME,
        checks=ReadinessChecks(database=db_status),
    )
