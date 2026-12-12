"""Initial TalkShield database schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-09 00:00:00+00:00

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create initial users, caller_numbers, caller_reports, and caller_disputes tables."""
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("trust_weight", sa.Float(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)

    op.create_table(
        "caller_numbers",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("number_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("key_version", sa.String(length=32), nullable=False),
        sa.Column("reputation_score", sa.Integer(), nullable=False),
        sa.Column("risk_level", sa.String(length=32), nullable=False),
        sa.Column("classification", sa.String(length=32), nullable=False),
        sa.Column("algorithm_version", sa.String(length=32), nullable=False),
        sa.Column("total_reports", sa.Integer(), nullable=False),
        sa.Column("unique_reporters", sa.Integer(), nullable=False),
        sa.Column("last_reported_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_caller_numbers")),
        sa.UniqueConstraint(
            "number_fingerprint",
            "key_version",
            name="uq_caller_numbers_fingerprint_key_version",
        ),
    )
    op.create_index(
        op.f("ix_caller_numbers_number_fingerprint"),
        "caller_numbers",
        ["number_fingerprint"],
        unique=False,
    )
    op.create_index(
        "ix_caller_numbers_risk_level",
        "caller_numbers",
        ["risk_level"],
        unique=False,
    )

    op.create_table(
        "caller_reports",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("caller_number_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("report_category", sa.String(length=48), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("report_status", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["caller_number_id"],
            ["caller_numbers.id"],
            name=op.f("fk_caller_reports_caller_number_id_caller_numbers"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_caller_reports_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_caller_reports")),
        sa.UniqueConstraint(
            "user_id",
            "caller_number_id",
            name="uq_caller_reports_user_caller",
        ),
    )
    op.create_index(
        "ix_caller_reports_caller_status",
        "caller_reports",
        ["caller_number_id", "report_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_caller_reports_caller_number_id"),
        "caller_reports",
        ["caller_number_id"],
        unique=False,
    )
    op.create_index(
        "ix_caller_reports_created_at",
        "caller_reports",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_caller_reports_user_id"),
        "caller_reports",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "caller_disputes",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("caller_number_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("dispute_status", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["caller_number_id"],
            ["caller_numbers.id"],
            name=op.f("fk_caller_disputes_caller_number_id_caller_numbers"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_caller_disputes_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_caller_disputes")),
        sa.UniqueConstraint(
            "user_id",
            "caller_number_id",
            name="uq_caller_disputes_user_caller",
        ),
    )
    op.create_index(
        "ix_caller_disputes_caller_status",
        "caller_disputes",
        ["caller_number_id", "dispute_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_caller_disputes_caller_number_id"),
        "caller_disputes",
        ["caller_number_id"],
        unique=False,
    )
    op.create_index(
        "ix_caller_disputes_created_at",
        "caller_disputes",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_caller_disputes_user_id"),
        "caller_disputes",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop initial TalkShield tables."""
    op.drop_index(op.f("ix_caller_disputes_user_id"), table_name="caller_disputes")
    op.drop_index("ix_caller_disputes_created_at", table_name="caller_disputes")
    op.drop_index(
        op.f("ix_caller_disputes_caller_number_id"),
        table_name="caller_disputes",
    )
    op.drop_index("ix_caller_disputes_caller_status", table_name="caller_disputes")
    op.drop_table("caller_disputes")

    op.drop_index(op.f("ix_caller_reports_user_id"), table_name="caller_reports")
    op.drop_index("ix_caller_reports_created_at", table_name="caller_reports")
    op.drop_index(
        op.f("ix_caller_reports_caller_number_id"),
        table_name="caller_reports",
    )
    op.drop_index("ix_caller_reports_caller_status", table_name="caller_reports")
    op.drop_table("caller_reports")

    op.drop_index("ix_caller_numbers_risk_level", table_name="caller_numbers")
    op.drop_index(
        op.f("ix_caller_numbers_number_fingerprint"),
        table_name="caller_numbers",
    )
    op.drop_table("caller_numbers")

    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")
