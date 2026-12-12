"""CallerNumber ORM model keyed solely by HMAC-SHA256 fingerprint."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Index, Integer, String, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utc_now

if TYPE_CHECKING:
    from app.db.models.caller_dispute import CallerDispute
    from app.db.models.caller_report import CallerReport


class CallerNumber(Base):
    """Aggregated caller reputation record identified by keyed HMAC-SHA256 digest."""

    __tablename__ = "caller_numbers"
    __table_args__ = (
        UniqueConstraint(
            "number_fingerprint",
            "key_version",
            name="uq_caller_numbers_fingerprint_key_version",
        ),
        Index("ix_caller_numbers_risk_level", "risk_level"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    number_fingerprint: Mapped[str] = mapped_column(
        String(64),
        index=True,
        nullable=False,
    )
    key_version: Mapped[str] = mapped_column(
        String(32),
        default="v1",
        nullable=False,
    )
    reputation_score: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    risk_level: Mapped[str] = mapped_column(
        String(32),
        default="unknown",
        nullable=False,
    )
    classification: Mapped[str] = mapped_column(
        String(32),
        default="unrated",
        nullable=False,
    )
    algorithm_version: Mapped[str] = mapped_column(
        String(32),
        default="rule_v1",
        nullable=False,
    )
    total_reports: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    unique_reporters: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    last_reported_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    reports: Mapped[list[CallerReport]] = relationship(
        back_populates="caller_number",
        cascade="all, delete-orphan",
    )
    disputes: Mapped[list[CallerDispute]] = relationship(
        back_populates="caller_number",
        cascade="all, delete-orphan",
    )
