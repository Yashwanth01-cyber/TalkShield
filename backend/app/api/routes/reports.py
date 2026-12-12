"""Community reporting endpoints for suspicious phone numbers."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, get_runtime_settings, rate_limit
from app.core.config import Settings
from app.db.models import User
from app.db.session import get_db
from app.schemas.report import ReportCreateRequest, ReportListResponse, ReportResponse
from app.services.phone_service import InvalidPhoneNumberError, PhoneSecurityConfigError
from app.services.report_service import (
    DuplicateReportError,
    ReportQuotaExceededError,
    ReportService,
)

router = APIRouter(prefix="/reports", tags=["reports"])


@router.post(
    "",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a suspicious caller report",
    dependencies=[Depends(rate_limit("reports_submit", lambda s: s.rate_limit_reports))],
)
def create_report(
    payload: ReportCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_runtime_settings),
) -> ReportResponse:
    """Authenticate, validate, hash phone number, and record a community report."""
    service = ReportService(settings)
    try:
        return service.submit_report(db, user=current_user, payload=payload)
    except InvalidPhoneNumberError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except DuplicateReportError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except ReportQuotaExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc
    except PhoneSecurityConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Reporting service is temporarily unavailable.",
        ) from exc


@router.get(
    "/me",
    response_model=ReportListResponse,
    summary="List reports submitted by the current user",
)
def list_my_reports(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_runtime_settings),
) -> ReportListResponse:
    """Return paginated reports belonging exclusively to the authenticated user."""
    service = ReportService(settings)
    return service.list_user_reports(
        db,
        user=current_user,
        limit=limit,
        offset=offset,
    )
