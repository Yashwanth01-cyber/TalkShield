"""Caller identification and reputation lookup API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_runtime_settings, rate_limit
from app.core.config import Settings
from app.db.session import get_db
from app.schemas.caller import CallerLookupResponse
from app.services.caller_service import CallerService
from app.services.phone_service import InvalidPhoneNumberError, PhoneSecurityConfigError

router = APIRouter(prefix="/callers", tags=["callers"])


@router.get(
    "/lookup",
    response_model=CallerLookupResponse,
    summary="Lookup caller risk and reputation",
    description=(
        "Validates and normalizes a phone number in memory, computes its keyed "
        "HMAC-SHA256 fingerprint, and returns explainable risk metadata without "
        "storing or logging the raw phone number."
    ),
    dependencies=[Depends(rate_limit("caller_lookup", lambda s: s.rate_limit_lookup))],
)
def lookup_caller(
    phone_number: str = Query(
        ...,
        min_length=3,
        max_length=32,
        description="Phone number in international E.164 format (or regional format when region is supplied).",
    ),
    region: str | None = Query(
        default=None,
        min_length=2,
        max_length=2,
        description="Optional ISO 3166-1 alpha-2 region code for non-E.164 numbers.",
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_runtime_settings),
) -> CallerLookupResponse:
    """Look up caller reputation without exposing raw numbers or DB internals."""
    service = CallerService(settings)
    try:
        return service.lookup_caller(db, phone_number, region=region)
    except InvalidPhoneNumberError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except PhoneSecurityConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Caller lookup service is temporarily unavailable.",
        ) from exc
