"""Scoring calculation, anti-abuse dampening, and classification logic."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone

from app.fraud.rules import (
    CallerClassification,
    DisputeEvidence,
    DisputeStatus,
    FraudEngineConfig,
    ReportCategory,
    ReportEvidence,
    ReportStatus,
    RiskLevel,
    WarningRecommendation,
    compute_recency_multiplier,
    map_risk_to_recommendation,
    map_score_to_risk_level,
)

_HIGH_SEVERITY_CATEGORIES = {
    ReportCategory.FINANCIAL_FRAUD.value,
    ReportCategory.PHISHING_ATTEMPT.value,
    ReportCategory.IMPERSONATION.value,
}


@dataclass(frozen=True, slots=True)
class FraudSignal:
    """Explainable factor contributing to a caller's risk assessment."""

    code: str
    impact: float
    description: str


@dataclass(frozen=True, slots=True)
class FraudAssessment:
    """Complete deterministic fraud evaluation outcome for a caller fingerprint."""

    reputation_score: int
    risk_level: RiskLevel
    classification: CallerClassification
    recommendation: WarningRecommendation
    algorithm_version: str
    total_reports: int
    unique_reporters: int
    last_reported_at: datetime | None
    signals: tuple[FraudSignal, ...]


def evaluate_caller_signals(
    reports: list[ReportEvidence],
    disputes: list[DisputeEvidence],
    config: FraudEngineConfig,
    *,
    now: datetime | None = None,
) -> FraudAssessment:
    """Compute explainable reputation score, risk level, and classification."""
    reference_now = now or datetime.now(timezone.utc)
    signals: list[FraudSignal] = []

    eligible_reports: dict[str, ReportEvidence] = {}
    for report in reports:
        if report.status in {ReportStatus.REJECTED.value, ReportStatus.QUARANTINED.value}:
            continue
        existing = eligible_reports.get(report.user_id)
        if existing is None or report.created_at > existing.created_at:
            eligible_reports[report.user_id] = report

    deduped = sorted(
        eligible_reports.values(),
        key=lambda r: (r.created_at, r.user_id),
    )
    if not deduped:
        has_accepted_dispute = any(
            d.status == DisputeStatus.ACCEPTED.value for d in disputes
        )
        classification = (
            CallerClassification.SAFE
            if has_accepted_dispute
            else CallerClassification.UNRATED
        )
        return FraudAssessment(
            reputation_score=0,
            risk_level=RiskLevel.UNKNOWN,
            classification=classification,
            recommendation=WarningRecommendation.NO_WARNING,
            algorithm_version=config.algorithm_version,
            total_reports=len(reports),
            unique_reporters=0,
            last_reported_at=None,
            signals=(
                FraudSignal(
                    code="NO_ELIGIBLE_REPORTS",
                    impact=0.0,
                    description="No active or verified community reports exist.",
                ),
            ),
        )

    raw_score = 0.0
    verified_count = 0
    new_account_count = 0
    dampened_new_accounts = 0
    category_counts: Counter[str] = Counter()
    last_reported_at: datetime | None = None

    for report in deduped:
        if last_reported_at is None or report.created_at > last_reported_at:
            last_reported_at = report.created_at

        category_counts[report.category] += 1
        base_weight = config.category_weights.get(report.category, 10.0)
        trust = min(1.5, max(0.1, report.reporter_trust_weight))
        recency = compute_recency_multiplier(report.created_at, now=reference_now)
        status_mult = 1.0
        if report.status == ReportStatus.VERIFIED.value:
            status_mult = config.verified_multiplier
            verified_count += 1

        # Anti-brigading guard: cap contribution from newly created accounts
        if report.reporter_account_age_hours < config.new_account_age_hours:
            new_account_count += 1
            if new_account_count > config.new_account_burst_cap:
                dampened_new_accounts += 1
                trust *= 0.15

        raw_score += base_weight * trust * recency * status_mult

    signals.append(
        FraudSignal(
            code="COMMUNITY_REPORTS",
            impact=round(raw_score, 2),
            description=f"{len(deduped)} unique eligible reporter(s) contributed.",
        )
    )

    if verified_count > 0:
        signals.append(
            FraudSignal(
                code="VERIFIED_MODERATION",
                impact=float(verified_count),
                description=f"{verified_count} report(s) confirmed by moderation.",
            )
        )

    if dampened_new_accounts > 0:
        signals.append(
            FraudSignal(
                code="BURST_DAMPENING",
                impact=-float(dampened_new_accounts),
                description="Dampened burst of reports from newly created accounts.",
            )
        )

    if category_counts:
        top_category, top_count = category_counts.most_common(1)[0]
        if top_count >= config.consensus_min_reporters:
            raw_score += config.consensus_bonus
            signals.append(
                FraudSignal(
                    code="CATEGORY_CONSENSUS",
                    impact=config.consensus_bonus,
                    description=f"Multiple independent reports agree on '{top_category}'.",
                )
            )

    # Single unverified report safeguard (false-positive protection)
    if len(deduped) == 1 and verified_count == 0:
        capped = min(raw_score, float(config.single_unverified_max_score))
        if capped < raw_score:
            raw_score = capped
        signals.append(
            FraudSignal(
                code="SINGLE_REPORT_SAFEGUARD",
                impact=0.0,
                description="Single unverified report capped at low risk to prevent false positives.",
            )
        )
    elif (
        len(deduped) < config.min_independent_reporters_for_high
        and verified_count == 0
        and raw_score > float(config.uncorroborated_max_score)
    ):
        raw_score = float(config.uncorroborated_max_score)
        signals.append(
            FraudSignal(
                code="CORROBORATION_CAP",
                impact=0.0,
                description="Risk capped below high until independent corroboration or moderation.",
            )
        )

    # Dispute handling: reduces risk without deleting community reports
    accepted_disputes = sum(1 for d in disputes if d.status == DisputeStatus.ACCEPTED.value)
    active_disputes = sum(
        1
        for d in disputes
        if d.status in {DisputeStatus.PENDING.value, DisputeStatus.UNDER_REVIEW.value}
    )

    if accepted_disputes > 0:
        raw_score = max(0.0, raw_score - config.accepted_dispute_penalty)
        signals.append(
            FraudSignal(
                code="ACCEPTED_DISPUTE_DAMPENING",
                impact=-config.accepted_dispute_penalty,
                description="Accepted false-positive dispute reduced caller risk score.",
            )
        )
    elif active_disputes > 0:
        raw_score = max(0.0, raw_score - config.active_dispute_penalty)
        signals.append(
            FraudSignal(
                code="ACTIVE_DISPUTE_DAMPENING",
                impact=-config.active_dispute_penalty,
                description="Pending or under-review dispute dampened caller risk score.",
            )
        )

    final_score = max(0, min(100, round(raw_score)))
    risk_level = map_score_to_risk_level(final_score, config)
    classification = _derive_classification(
        category_counts=category_counts,
        risk_level=risk_level,
        verified_count=verified_count,
        accepted_disputes=accepted_disputes,
        final_score=final_score,
    )
    recommendation = map_risk_to_recommendation(risk_level)

    return FraudAssessment(
        reputation_score=final_score,
        risk_level=risk_level,
        classification=classification,
        recommendation=recommendation,
        algorithm_version=config.algorithm_version,
        total_reports=len(reports),
        unique_reporters=len(deduped),
        last_reported_at=last_reported_at,
        signals=tuple(signals),
    )


def _derive_classification(
    *,
    category_counts: Counter[str],
    risk_level: RiskLevel,
    verified_count: int,
    accepted_disputes: int,
    final_score: int,
) -> CallerClassification:
    if accepted_disputes > 0 and final_score == 0:
        return CallerClassification.SAFE
    if not category_counts or risk_level == RiskLevel.UNKNOWN:
        return CallerClassification.UNKNOWN

    dominant_category, _ = category_counts.most_common(1)[0]
    has_high_severity = any(cat in _HIGH_SEVERITY_CATEGORIES for cat in category_counts)

    if verified_count >= 2 and has_high_severity and risk_level in {
        RiskLevel.HIGH,
        RiskLevel.CRITICAL,
    }:
        return CallerClassification.CONFIRMED_FRAUD

    if has_high_severity and risk_level in {
        RiskLevel.MEDIUM,
        RiskLevel.HIGH,
        RiskLevel.CRITICAL,
    }:
        return CallerClassification.SUSPECTED_FRAUD

    if dominant_category == ReportCategory.TELEMARKETING.value:
        return CallerClassification.TELEMARKETING

    if dominant_category in {
        ReportCategory.SPAM.value,
        ReportCategory.HARASSMENT.value,
        ReportCategory.SUSPICIOUS_ACTIVITY.value,
    }:
        return CallerClassification.SPAM

    if risk_level == RiskLevel.LOW:
        return CallerClassification.UNKNOWN

    return CallerClassification.SPAM
