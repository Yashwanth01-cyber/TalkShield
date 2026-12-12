"""Pydantic schemas for false-positive caller disputes."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.fraud.rules import CallerClassification, DisputeStatus, RiskLevel
from app.schemas.text import sanitize_user_text


class DisputeCreateRequest(BaseModel):
    """Request payload for disputing a caller's risk classification."""

    model_config = ConfigDict(extra="forbid")

    phone_number: str = Field(..., min_length=3, max_length=32)
    region: str | None = Field(default=None, min_length=2, max_length=2)
    reason: str = Field(..., min_length=10, max_length=500)

    @field_validator("reason")
    @classmethod
    def _clean_reason(cls, value: str) -> str:
        cleaned = sanitize_user_text(value)
        if len(cleaned) < 10:
            raise ValueError("Dispute reason must be at least 10 characters long.")
        return cleaned


class DisputeResponse(BaseModel):
    """Safe dispute confirmation response (never exposes raw phone numbers or fingerprints)."""

    id: uuid.UUID
    reason: str
    dispute_status: DisputeStatus
    created_at: datetime
    caller_risk_level: RiskLevel
    caller_classification: CallerClassification
