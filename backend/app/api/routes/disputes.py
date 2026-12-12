"""False-positive dispute submission endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, get_runtime_settings, rate_limit
from app.core.config import Settings
from app.db.models import User
from app.db.session import get_db
from app.schemas.dispute import DisputeCreateRequest, DisputeResponse
from app.services.phone_service import InvalidPhoneNumberError, PhoneSecurityConfigError
from app.services.report_service import (
    CallerNotFoundError,
    DisputeQuotaExceededError,
    DuplicateDisputeError,
    ReportService,
)

router = APIRouter(prefix="/disputes", tags=["disputes"])


@router.post(
    "",
    response_model=DisputeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Dispute a caller classification",
    dependencies=[Depends(rate_limit("disputes_submit", lambda s: s.rate_limit_disputes))],
)
def create_dispute(
    payload: DisputeCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_runtime_settings),
) -> DisputeResponse:
    """Submit a dispute against an existing caller classification without erasing community records."""
    service = ReportService(settings)
    try:
        return service.submit_dispute(db, user=current_user, payload=payload)
    except InvalidPhoneNumberError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except CallerNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except DuplicateDisputeError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except DisputeQuotaExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc
    except PhoneSecurityConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Dispute service is temporarily unavailable.",
        ) from exc
