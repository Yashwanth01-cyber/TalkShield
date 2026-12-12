"""Caller lookup orchestration service using privacy-preserving HMAC fingerprints."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import CallerNumber
from app.fraud.engine import FraudDetectionEngine
from app.fraud.rules import (
    CallerClassification,
    RiskLevel,
    WarningRecommendation,
)
from app.schemas.caller import CallerLookupResponse, SignalExplanation
from app.services.phone_service import PhoneNumberProcessor
from app.services.reputation_service import ReputationService


class CallerService:
    """Looks up caller reputation by keyed HMAC-SHA256 fingerprint without storing raw numbers."""

    def __init__(
        self,
        settings: Settings,
        *,
        phone_processor: PhoneNumberProcessor | None = None,
        reputation_service: ReputationService | None = None,
    ) -> None:
        self._processor = phone_processor or PhoneNumberProcessor(settings)
        self._engine = FraudDetectionEngine()
        self._reputation_service = reputation_service or ReputationService(self._engine)

    def lookup_caller(
        self,
        db: Session,
        raw_phone_number: str,
        *,
        region: str | None = None,
    ) -> CallerLookupResponse:
        """Validate, normalize, HMAC-hash, and retrieve reputation for a phone number."""
        candidates = self._processor.all_fingerprints_for_lookup(
            raw_phone_number,
            region=region,
        )

        matched_caller: CallerNumber | None = None
        for candidate in candidates:
            matched_caller = db.scalar(
                select(CallerNumber).where(
                    CallerNumber.number_fingerprint == candidate.fingerprint,
                    CallerNumber.key_version == candidate.key_version,
                )
            )
            if matched_caller is not None:
                break

        if matched_caller is None:
            return CallerLookupResponse(
                found=False,
                risk_level=RiskLevel.UNKNOWN,
                reputation_score=None,
                classification=CallerClassification.UNRATED,
                recommendation=WarningRecommendation.NO_WARNING,
                algorithm_version=self._engine.config.algorithm_version,
                total_reports=0,
                signals=[],
            )

        assessment = self._reputation_service.evaluate_caller(db, matched_caller)
        return CallerLookupResponse(
            found=True,
            risk_level=assessment.risk_level,
            reputation_score=assessment.reputation_score,
            classification=assessment.classification,
            recommendation=assessment.recommendation,
            algorithm_version=assessment.algorithm_version,
            total_reports=matched_caller.total_reports,
            signals=[
                SignalExplanation(
                    code=s.code,
                    impact=s.impact,
                    description=s.description,
                )
                for s in assessment.signals
            ],
        )
