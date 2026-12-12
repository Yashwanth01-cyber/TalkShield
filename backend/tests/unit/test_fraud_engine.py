"""Unit tests for the deterministic rule-based fraud detection engine."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.fraud.engine import FraudDetectionEngine
from app.fraud.rules import (
    CallerClassification,
    DisputeEvidence,
    DisputeStatus,
    ReportCategory,
    ReportEvidence,
    ReportStatus,
    RiskLevel,
    WarningRecommendation,
)


def _now() -> datetime:
    return datetime(2026, 12, 9, 12, 0, 0, tzinfo=timezone.utc)


def test_no_reports_returns_unknown_and_no_warning() -> None:
    """Callers with no reports must return unknown/unrated/no_warning."""
    engine = FraudDetectionEngine()
    assessment = engine.evaluate([], now=_now())

    assert assessment.reputation_score == 0
    assert assessment.risk_level == RiskLevel.UNKNOWN
    assert assessment.classification == CallerClassification.UNRATED
    assert assessment.recommendation == WarningRecommendation.NO_WARNING


def test_single_unverified_report_capped_at_low_risk() -> None:
    """Single unverified user report must not escalate to high/critical risk."""
    engine = FraudDetectionEngine()
    now = _now()
    reports = [
        ReportEvidence(
            user_id="user-1",
            category=ReportCategory.FINANCIAL_FRAUD.value,
            status=ReportStatus.PENDING.value,
            created_at=now - timedelta(hours=1),
        )
    ]

    assessment = engine.evaluate(reports, now=now)

    assert assessment.reputation_score <= 25
    assert assessment.risk_level == RiskLevel.LOW
    assert assessment.recommendation == WarningRecommendation.CAUTION
    assert any(s.code == "SINGLE_REPORT_SAFEGUARD" for s in assessment.signals)


def test_duplicate_reports_from_same_user_deduplicated() -> None:
    """Repeated reports from the same user must not inflate reputation score."""
    engine = FraudDetectionEngine()
    now = _now()
    reports = [
        ReportEvidence(
            user_id="user-1",
            category=ReportCategory.SPAM.value,
            status=ReportStatus.PENDING.value,
            created_at=now - timedelta(hours=i),
        )
        for i in range(1, 6)
    ]

    assessment = engine.evaluate(reports, now=now)

    assert assessment.unique_reporters == 1
    assert assessment.risk_level == RiskLevel.LOW
    assert assessment.reputation_score <= 25


def test_multiple_independent_reports_raise_risk_with_warnings_only() -> None:
    """Multiple independent fraud reports escalate risk tier without auto-blocking."""
    engine = FraudDetectionEngine()
    now = _now()
    reports = [
        ReportEvidence(
            user_id=f"user-{i}",
            category=ReportCategory.FINANCIAL_FRAUD.value,
            status=ReportStatus.VERIFIED.value if i <= 2 else ReportStatus.PENDING.value,
            created_at=now - timedelta(days=1),
        )
        for i in range(1, 5)
    ]

    assessment = engine.evaluate(reports, now=now)

    assert assessment.unique_reporters == 4
    assert assessment.risk_level in {RiskLevel.HIGH, RiskLevel.CRITICAL}
    assert assessment.classification == CallerClassification.CONFIRMED_FRAUD
    assert assessment.recommendation in {
        WarningRecommendation.WARN,
        WarningRecommendation.STRONG_WARNING,
    }


def test_report_recency_decays_stale_reports() -> None:
    """Older reports contribute significantly less weight than recent reports."""
    engine = FraudDetectionEngine()
    now = _now()

    recent_reports = [
        ReportEvidence(
            user_id=f"u-{i}",
            category=ReportCategory.SPAM.value,
            status=ReportStatus.PENDING.value,
            created_at=now - timedelta(days=2),
        )
        for i in range(4)
    ]
    stale_reports = [
        ReportEvidence(
            user_id=f"u-{i}",
            category=ReportCategory.SPAM.value,
            status=ReportStatus.PENDING.value,
            created_at=now - timedelta(days=120),
        )
        for i in range(4)
    ]

    recent = engine.evaluate(recent_reports, now=now)
    stale = engine.evaluate(stale_reports, now=now)

    assert recent.reputation_score > stale.reputation_score


def test_new_account_burst_dampening_and_accepted_dispute_safeguard() -> None:
    """New-account brigading is dampened and accepted disputes lower risk without deleting reports."""
    engine = FraudDetectionEngine()
    now = _now()

    burst_reports = [
        ReportEvidence(
            user_id=f"new-{i}",
            category=ReportCategory.SPAM.value,
            status=ReportStatus.PENDING.value,
            created_at=now - timedelta(minutes=10),
            reporter_trust_weight=1.0,
            reporter_account_age_hours=2.0,
        )
        for i in range(6)
    ]
    burst_assessment = engine.evaluate(burst_reports, now=now)
    assert any(s.code == "BURST_DAMPENING" for s in burst_assessment.signals)

    disputed_assessment = engine.evaluate(
        burst_reports,
        disputes=[DisputeEvidence(status=DisputeStatus.ACCEPTED.value, created_at=now)],
        now=now,
    )
    assert disputed_assessment.reputation_score < burst_assessment.reputation_score
    assert disputed_assessment.total_reports == 6
    assert any(s.code == "ACCEPTED_DISPUTE_DAMPENING" for s in disputed_assessment.signals)


def test_scoring_is_deterministic_across_input_orderings() -> None:
    """Reordering identical report evidence must produce identical score and signals."""
    engine = FraudDetectionEngine()
    now = _now()
    reports = [
        ReportEvidence(
            user_id="new-b",
            category=ReportCategory.SPAM.value,
            status=ReportStatus.PENDING.value,
            created_at=now - timedelta(hours=1),
            reporter_trust_weight=1.2,
            reporter_account_age_hours=2.0,
        ),
        ReportEvidence(
            user_id="new-a",
            category=ReportCategory.FINANCIAL_FRAUD.value,
            status=ReportStatus.PENDING.value,
            created_at=now - timedelta(hours=2),
            reporter_trust_weight=0.5,
            reporter_account_age_hours=3.0,
        ),
        ReportEvidence(
            user_id="new-c",
            category=ReportCategory.TELEMARKETING.value,
            status=ReportStatus.PENDING.value,
            created_at=now - timedelta(minutes=30),
            reporter_trust_weight=1.0,
            reporter_account_age_hours=1.0,
        ),
    ]

    forward = engine.evaluate(reports, now=now)
    reversed_eval = engine.evaluate(list(reversed(reports)), now=now)

    assert forward == reversed_eval
    assert 0 <= forward.reputation_score <= 100
    assert forward.recommendation in {
        WarningRecommendation.NO_WARNING,
        WarningRecommendation.CAUTION,
        WarningRecommendation.WARN,
        WarningRecommendation.STRONG_WARNING,
    }
