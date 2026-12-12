"""Pydantic schemas for caller lookup responses."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.fraud.rules import CallerClassification, RiskLevel, WarningRecommendation


class SignalExplanation(BaseModel):
    """Explainable signal contributing to a caller risk verdict."""

    code: str
    impact: float
    description: str


class CallerLookupResponse(BaseModel):
    """Privacy-preserving caller risk and reputation response."""

    found: bool
    risk_level: RiskLevel
    reputation_score: int | None = Field(default=None, ge=0, le=100)
    classification: CallerClassification
    recommendation: WarningRecommendation
    algorithm_version: str
    total_reports: int = Field(default=0, ge=0)
    signals: list[SignalExplanation] = Field(default_factory=list)
