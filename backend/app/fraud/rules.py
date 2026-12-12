"""Fraud detection domain enums, configurable weights, and deterministic rules."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum


class RiskLevel(StrEnum):
    """Caller risk tier."""

    UNKNOWN = "unknown"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class CallerClassification(StrEnum):
    """Caller classification label."""

    UNRATED = "unrated"
    SAFE = "safe"
    UNKNOWN = "unknown"
    TELEMARKETING = "telemarketing"
    SPAM = "spam"
    SUSPECTED_FRAUD = "suspected_fraud"
    CONFIRMED_FRAUD = "confirmed_fraud"


class WarningRecommendation(StrEnum):
    """Warning-only action recommendations (automatic blocking is disabled in MVP)."""

    NO_WARNING = "no_warning"
    CAUTION = "caution"
    WARN = "warn"
    STRONG_WARNING = "strong_warning"


class ReportCategory(StrEnum):
    """Supported community report categories."""

    SPAM = "spam"
    TELEMARKETING = "telemarketing"
    FINANCIAL_FRAUD = "financial_fraud"
    PHISHING_ATTEMPT = "phishing_attempt"
    IMPERSONATION = "impersonation"
    HARASSMENT = "harassment"
    SUSPICIOUS_ACTIVITY = "suspicious_activity"
    OTHER = "other"


class ReportStatus(StrEnum):
    """Moderation lifecycle status for a community report."""

    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"
    QUARANTINED = "quarantined"


class DisputeStatus(StrEnum):
    """Lifecycle status for a false-positive dispute."""

    PENDING = "pending"
    UNDER_REVIEW = "under_review"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class FraudEngineConfig:
    """Configurable weights and anti-abuse thresholds for rule-based scoring."""

    algorithm_version: str = "rule_v1"
    category_weights: dict[str, float] = field(
        default_factory=lambda: {
            ReportCategory.FINANCIAL_FRAUD.value: 26.0,
            ReportCategory.PHISHING_ATTEMPT.value: 25.0,
            ReportCategory.IMPERSONATION.value: 24.0,
            ReportCategory.HARASSMENT.value: 20.0,
            ReportCategory.SPAM.value: 16.0,
            ReportCategory.SUSPICIOUS_ACTIVITY.value: 15.0,
            ReportCategory.TELEMARKETING.value: 12.0,
            ReportCategory.OTHER.value: 10.0,
        }
    )
    verified_multiplier: float = 1.5
    consensus_bonus: float = 10.0
    consensus_min_reporters: int = 2
    single_unverified_max_score: int = 25
    uncorroborated_max_score: int = 54
    min_independent_reporters_for_high: int = 3
    new_account_age_hours: int = 24
    new_account_burst_cap: int = 2
    accepted_dispute_penalty: float = 40.0
    active_dispute_penalty: float = 10.0
    low_threshold: int = 1
    medium_threshold: int = 30
    high_threshold: int = 60
    critical_threshold: int = 85


@dataclass(frozen=True, slots=True)
class ReportEvidence:
    """Normalized report input passed to the fraud detection engine."""

    user_id: str
    category: str
    status: str
    created_at: datetime
    reporter_trust_weight: float = 1.0
    reporter_account_age_hours: float = 720.0


@dataclass(frozen=True, slots=True)
class DisputeEvidence:
    """Normalized dispute input passed to the fraud detection engine."""

    status: str
    created_at: datetime


def compute_recency_multiplier(report_time: datetime, now: datetime | None = None) -> float:
    """Apply time decay so older reports gradually lose weight."""
    reference = now or datetime.now(timezone.utc)
    ts = report_time if report_time.tzinfo is not None else report_time.replace(tzinfo=timezone.utc)
    age_days = max(0.0, (reference - ts).total_seconds() / 86400.0)
    if age_days <= 7.0:
        return 1.0
    if age_days <= 30.0:
        return 0.75
    if age_days <= 90.0:
        return 0.45
    return 0.2


def map_score_to_risk_level(score: int, config: FraudEngineConfig) -> RiskLevel:
    """Map numeric score (0..100) to a RiskLevel tier."""
    if score <= 0:
        return RiskLevel.UNKNOWN
    if score < config.medium_threshold:
        return RiskLevel.LOW
    if score < config.high_threshold:
        return RiskLevel.MEDIUM
    if score < config.critical_threshold:
        return RiskLevel.HIGH
    return RiskLevel.CRITICAL


def map_risk_to_recommendation(risk_level: RiskLevel) -> WarningRecommendation:
    """Map risk tier to warning-only recommendation (never automatic blocking)."""
    mapping = {
        RiskLevel.UNKNOWN: WarningRecommendation.NO_WARNING,
        RiskLevel.LOW: WarningRecommendation.CAUTION,
        RiskLevel.MEDIUM: WarningRecommendation.WARN,
        RiskLevel.HIGH: WarningRecommendation.WARN,
        RiskLevel.CRITICAL: WarningRecommendation.STRONG_WARNING,
    }
    return mapping[risk_level]
