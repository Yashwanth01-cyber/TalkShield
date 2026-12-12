"""CallerReport ORM model for authenticated community fraud/spam reports."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utc_now

if TYPE_CHECKING:
    from app.db.models.caller_number import CallerNumber
    from app.db.models.user import User


class CallerReport(Base):
    """Community report associating an authenticated user with a hashed caller record."""

    __tablename__ = "caller_reports"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "caller_number_id",
            name="uq_caller_reports_user_caller",
        ),
        Index("ix_caller_reports_caller_status", "caller_number_id", "report_status"),
        Index("ix_caller_reports_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    caller_number_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("caller_numbers.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    report_category: Mapped[str] = mapped_column(
        String(48),
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )
    report_status: Mapped[str] = mapped_column(
        String(32),
        default="pending",
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped[User] = relationship(back_populates="reports")
    caller_number: Mapped[CallerNumber] = relationship(back_populates="reports")
