"""Service for recomputing and persisting caller reputation scores."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import CallerDispute, CallerNumber, CallerReport
from app.fraud.engine import FraudDetectionEngine
from app.fraud.rules import DisputeEvidence, ReportEvidence
from app.fraud.scoring import FraudAssessment


def _ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class ReputationService:
    """Aggregates reports and disputes into CallerNumber reputation records."""

    def __init__(self, engine: FraudDetectionEngine | None = None) -> None:
        self._engine = engine or FraudDetectionEngine()

    def build_evidence(
        self,
        db: Session,
        caller: CallerNumber,
        *,
        now: datetime | None = None,
    ) -> tuple[list[ReportEvidence], list[DisputeEvidence]]:
        """Load reports and disputes for a caller and convert them into fraud evidence."""
        reference_now = now or datetime.now(timezone.utc)

        reports = db.scalars(
            select(CallerReport)
            .options(selectinload(CallerReport.user))
            .where(CallerReport.caller_number_id == caller.id)
        ).all()

        disputes = db.scalars(
            select(CallerDispute).where(CallerDispute.caller_number_id == caller.id)
        ).all()

        report_evidence: list[ReportEvidence] = []
        for report in reports:
            user_created = _ensure_utc(report.user.created_at)
            account_age_hours = max(
                0.0,
                (reference_now - user_created).total_seconds() / 3600.0,
            )
            report_evidence.append(
                ReportEvidence(
                    user_id=str(report.user_id),
                    category=report.report_category,
                    status=report.report_status,
                    created_at=_ensure_utc(report.created_at),
                    reporter_trust_weight=report.user.trust_weight,
                    reporter_account_age_hours=account_age_hours,
                )
            )

        dispute_evidence = [
            DisputeEvidence(
                status=dispute.dispute_status,
                created_at=_ensure_utc(dispute.created_at),
            )
            for dispute in disputes
        ]
        return report_evidence, dispute_evidence

    def evaluate_caller(
        self,
        db: Session,
        caller: CallerNumber,
        *,
        now: datetime | None = None,
    ) -> FraudAssessment:
        """Compute current FraudAssessment for an existing CallerNumber."""
        reports, disputes = self.build_evidence(db, caller, now=now)
        return self._engine.evaluate(reports, disputes, now=now)

    def recalculate_and_update(
        self,
        db: Session,
        caller: CallerNumber,
        *,
        now: datetime | None = None,
    ) -> FraudAssessment:
        """Recompute reputation metrics and persist them on the CallerNumber row."""
        assessment = self.evaluate_caller(db, caller, now=now)
        caller.reputation_score = assessment.reputation_score
        caller.risk_level = assessment.risk_level.value
        caller.classification = assessment.classification.value
        caller.algorithm_version = assessment.algorithm_version
        caller.total_reports = assessment.total_reports
        caller.unique_reporters = assessment.unique_reporters
        caller.last_reported_at = assessment.last_reported_at
        db.add(caller)
        db.flush()
        return assessment
