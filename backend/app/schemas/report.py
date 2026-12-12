"""Pydantic schemas for community spam and fraud reporting."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.fraud.rules import (
    CallerClassification,
    ReportCategory,
    ReportStatus,
    RiskLevel,
    WarningRecommendation,
)
from app.schemas.text import sanitize_user_text


class ReportCreateRequest(BaseModel):
    """Request payload for submitting a suspicious caller report."""

    model_config = ConfigDict(extra="forbid")

    phone_number: str = Field(..., min_length=3, max_length=32)
    region: str | None = Field(default=None, min_length=2, max_length=2)
    category: ReportCategory
    description: str | None = Field(default=None, max_length=500)

    @field_validator("description")
    @classmethod
    def _clean_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = sanitize_user_text(value)
        return cleaned or None


class ReportResponse(BaseModel):
    """Safe report representation (never exposes raw phone numbers or fingerprints)."""

    id: uuid.UUID
    category: ReportCategory
    description: str | None
    report_status: ReportStatus
    created_at: datetime
    caller_risk_level: RiskLevel
    caller_classification: CallerClassification
    caller_reputation_score: int = Field(..., ge=0, le=100)
    caller_recommendation: WarningRecommendation


class ReportSummaryItem(BaseModel):
    """Single user-owned report entry returned by GET /reports/me."""

    id: uuid.UUID
    category: ReportCategory
    description: str | None
    report_status: ReportStatus
    created_at: datetime
    caller_risk_level: RiskLevel
    caller_classification: CallerClassification


class ReportListResponse(BaseModel):
    """Paginated list of reports submitted by the authenticated user."""

    items: list[ReportSummaryItem]
    total: int = Field(..., ge=0)
