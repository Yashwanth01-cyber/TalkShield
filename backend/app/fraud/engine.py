"""Orchestrator for deterministic rule-based fraud detection."""

from __future__ import annotations

from datetime import datetime

from app.fraud.rules import DisputeEvidence, FraudEngineConfig, ReportEvidence
from app.fraud.scoring import FraudAssessment, evaluate_caller_signals


class FraudDetectionEngine:
    """Configurable, explainable rule-based fraud scoring engine."""

    def __init__(self, config: FraudEngineConfig | None = None) -> None:
        self._config = config or FraudEngineConfig()

    @property
    def config(self) -> FraudEngineConfig:
        """Return active engine configuration."""
        return self._config

    def evaluate(
        self,
        reports: list[ReportEvidence],
        disputes: list[DisputeEvidence] | None = None,
        *,
        now: datetime | None = None,
    ) -> FraudAssessment:
        """Evaluate community reports and disputes into an explainable risk assessment."""
        return evaluate_caller_signals(
            reports=reports,
            disputes=disputes or [],
            config=self._config,
            now=now,
        )
