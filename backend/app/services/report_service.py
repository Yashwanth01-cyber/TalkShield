"""Service for community fraud reporting and false-positive dispute workflows."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.db.models import CallerDispute, CallerNumber, CallerReport, User
from app.fraud.rules import (
    CallerClassification,
    DisputeStatus,
    ReportCategory,
    ReportStatus,
    RiskLevel,
    map_risk_to_recommendation,
)
from app.schemas.dispute import DisputeCreateRequest, DisputeResponse
from app.schemas.report import (
    ReportCreateRequest,
    ReportListResponse,
    ReportResponse,
    ReportSummaryItem,
)
from app.services.phone_service import PhoneNumberProcessor
from app.services.reputation_service import ReputationService


class DuplicateReportError(Exception):
    """Raised when a user submits a duplicate report for the same caller."""


class DuplicateDisputeError(Exception):
    """Raised when a user submits a duplicate dispute for the same caller."""


class CallerNotFoundError(Exception):
    """Raised when disputing a phone number that has no reputation record."""


class ReportQuotaExceededError(Exception):
    """Raised when a user exceeds the daily anti-abuse report submission cap."""


class DisputeQuotaExceededError(Exception):
    """Raised when a user exceeds the daily anti-abuse dispute submission cap."""


class ReportService:
    """Handles report submission, ownership queries, disputes, and reputation updates."""

    MAX_REPORTS_PER_USER_PER_DAY = 25
    MAX_DISPUTES_PER_USER_PER_DAY = 10

    def __init__(
        self,
        settings: Settings,
        *,
        phone_processor: PhoneNumberProcessor | None = None,
        reputation_service: ReputationService | None = None,
    ) -> None:
        self._processor = phone_processor or PhoneNumberProcessor(settings)
        self._reputation_service = reputation_service or ReputationService()

    def _find_or_create_caller(
        self,
        db: Session,
        raw_phone_number: str,
        *,
        region: str | None,
    ) -> CallerNumber:
        candidates = self._processor.all_fingerprints_for_lookup(
            raw_phone_number,
            region=region,
        )
        for candidate in candidates:
            existing = db.scalar(
                select(CallerNumber).where(
                    CallerNumber.number_fingerprint == candidate.fingerprint,
                    CallerNumber.key_version == candidate.key_version,
                ).with_for_update()
            )
            if existing is not None:
                return existing

        active_fp = candidates[0]
        caller = CallerNumber(
            number_fingerprint=active_fp.fingerprint,
            key_version=active_fp.key_version,
        )
        try:
            with db.begin_nested():
                db.add(caller)
                db.flush()
        except IntegrityError:
            for candidate in candidates:
                existing = db.scalar(
                    select(CallerNumber)
                    .where(
                        CallerNumber.number_fingerprint == candidate.fingerprint,
                        CallerNumber.key_version == candidate.key_version,
                    )
                    .with_for_update()
                )
                if existing is not None:
                    return existing
            raise
        return caller

    @staticmethod
    def _lock_user(db: Session, user: User) -> None:
        db.scalar(select(User.id).where(User.id == user.id).with_for_update())

    def submit_report(
        self,
        db: Session,
        *,
        user: User,
        payload: ReportCreateRequest,
    ) -> ReportResponse:
        """Create a community report for an authenticated user and update caller reputation."""
        self._lock_user(db, user)
        since = datetime.now(timezone.utc) - timedelta(hours=24)
        recent_count = db.scalar(
            select(func.count(CallerReport.id)).where(
                CallerReport.user_id == user.id,
                CallerReport.created_at >= since,
            )
        )
        if recent_count is not None and recent_count >= self.MAX_REPORTS_PER_USER_PER_DAY:
            raise ReportQuotaExceededError(
                "Daily report submission limit reached. Please try again later."
            )

        caller = self._find_or_create_caller(
            db,
            payload.phone_number,
            region=payload.region,
        )

        existing_report = db.scalar(
            select(CallerReport).where(
                CallerReport.user_id == user.id,
                CallerReport.caller_number_id == caller.id,
            )
        )
        if existing_report is not None:
            raise DuplicateReportError(
                "You have already submitted a report for this phone number."
            )

        report = CallerReport(
            user_id=user.id,
            caller_number_id=caller.id,
            report_category=payload.category.value,
            description=payload.description,
            report_status=ReportStatus.PENDING.value,
        )
        db.add(report)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise DuplicateReportError(
                "You have already submitted a report for this phone number."
            ) from exc

        assessment = self._reputation_service.recalculate_and_update(db, caller)
        db.refresh(report)

        return ReportResponse(
            id=report.id,
            category=ReportCategory(report.report_category),
            description=report.description,
            report_status=ReportStatus(report.report_status),
            created_at=report.created_at,
            caller_risk_level=assessment.risk_level,
            caller_classification=assessment.classification,
            caller_reputation_score=assessment.reputation_score,
            caller_recommendation=map_risk_to_recommendation(assessment.risk_level),
        )

    def list_user_reports(
        self,
        db: Session,
        *,
        user: User,
        limit: int = 20,
        offset: int = 0,
    ) -> ReportListResponse:
        """Return paginated reports owned by the authenticated user."""
        total = db.scalar(
            select(func.count(CallerReport.id)).where(CallerReport.user_id == user.id)
        ) or 0

        rows = db.scalars(
            select(CallerReport)
            .options(selectinload(CallerReport.caller_number))
            .where(CallerReport.user_id == user.id)
            .order_by(CallerReport.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()

        items = [
            ReportSummaryItem(
                id=row.id,
                category=ReportCategory(row.report_category),
                description=row.description,
                report_status=ReportStatus(row.report_status),
                created_at=row.created_at,
                caller_risk_level=RiskLevel(row.caller_number.risk_level),
                caller_classification=CallerClassification(row.caller_number.classification),
            )
            for row in rows
        ]
        return ReportListResponse(items=items, total=int(total))

    def submit_dispute(
        self,
        db: Session,
        *,
        user: User,
        payload: DisputeCreateRequest,
    ) -> DisputeResponse:
        """Create a false-positive dispute without erasing existing community reports."""
        self._lock_user(db, user)
        since = datetime.now(timezone.utc) - timedelta(hours=24)
        recent_disputes = db.scalar(
            select(func.count(CallerDispute.id)).where(
                CallerDispute.user_id == user.id,
                CallerDispute.created_at >= since,
            )
        )
        if recent_disputes is not None and recent_disputes >= self.MAX_DISPUTES_PER_USER_PER_DAY:
            raise DisputeQuotaExceededError(
                "Daily dispute submission limit reached. Please try again later."
            )

        candidates = self._processor.all_fingerprints_for_lookup(
            payload.phone_number,
            region=payload.region,
        )
        caller: CallerNumber | None = None
        for candidate in candidates:
            caller = db.scalar(
                select(CallerNumber).where(
                    CallerNumber.number_fingerprint == candidate.fingerprint,
                    CallerNumber.key_version == candidate.key_version,
                ).with_for_update()
            )
            if caller is not None:
                break

        if caller is None:
            raise CallerNotFoundError(
                "No caller reputation record exists for the provided phone number."
            )

        existing_dispute = db.scalar(
            select(CallerDispute).where(
                CallerDispute.user_id == user.id,
                CallerDispute.caller_number_id == caller.id,
            )
        )
        if existing_dispute is not None:
            raise DuplicateDisputeError(
                "You have already submitted a dispute for this phone number."
            )

        dispute = CallerDispute(
            user_id=user.id,
            caller_number_id=caller.id,
            reason=payload.reason,
            dispute_status=DisputeStatus.PENDING.value,
        )
        db.add(dispute)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise DuplicateDisputeError(
                "You have already submitted a dispute for this phone number."
            ) from exc

        assessment = self._reputation_service.recalculate_and_update(db, caller)
        db.refresh(dispute)

        return DisputeResponse(
            id=dispute.id,
            reason=dispute.reason,
            dispute_status=DisputeStatus(dispute.dispute_status),
            created_at=dispute.created_at,
            caller_risk_level=assessment.risk_level,
            caller_classification=assessment.classification,
        )
