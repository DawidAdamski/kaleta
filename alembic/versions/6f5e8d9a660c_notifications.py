"""notifications, receipts, family settings and member preferences

``notifications`` are the reminders the wizard sections raise, one per event
(``uq_notifications_event``) and holding no free text; ``notification_receipts``
record what one member did with, and received of, one notification;
``notification_settings`` is the family's switch and schedule (one row);
``notification_preferences`` are one member's channels, muted kinds, quiet
hours and delivery settings (plan ``wizard-reminders``).

No schema is hard-coded: a per-family run is rewritten by
``schema_translate_map`` in ``alembic/env.py`` (ADR-35/ADR-38).

Revision ID: 6f5e8d9a660c
Revises: 0ab8cc4436ca
Create Date: 2026-12-11 00:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "6f5e8d9a660c"
down_revision = "0ab8cc4436ca"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "kind",
            sa.Enum(
                "MONTHLY_READINESS_PLAN",
                "SUBS_REVIEW",
                "LOAN_DUE_SOON",
                "LOAN_OVERDUE",
                "CUSTOM",
                name="notificationkind",
                native_enum=False,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "source_kind",
            sa.Enum(
                "PERSONAL_LOAN",
                "SUBSCRIPTION",
                "SYSTEM",
                name="notificationsource",
                native_enum=False,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("target_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=True),
        sa.Column("variant", sa.String(length=32), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "kind", "source_kind", "source_id", "event_date", name="uq_notifications_event"
        ),
    )
    op.create_index("ix_notifications_target_date", "notifications", ["target_date"])

    op.create_table(
        "notification_receipts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "notification_id",
            sa.Integer(),
            sa.ForeignKey("notifications.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dismissed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("emailed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("messaged_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("notification_id", "user_id", name="uq_notification_receipts_member"),
    )
    op.create_index(
        "ix_notification_receipts_notification_id",
        "notification_receipts",
        ["notification_id"],
    )
    op.create_index("ix_notification_receipts_user_id", "notification_receipts", ["user_id"])

    op.create_table(
        "notification_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("run_hour", sa.Integer(), nullable=False),
        sa.Column("readiness_days_before", sa.Integer(), nullable=False),
        sa.Column("subs_review_months", sa.Integer(), nullable=False),
        sa.Column("loan_due_days_before", sa.Integer(), nullable=False),
        sa.Column("last_produced_on", sa.Date(), nullable=True),
    )

    op.create_table(
        "notification_preferences",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("in_app", sa.Boolean(), nullable=False),
        sa.Column("email", sa.Boolean(), nullable=False),
        sa.Column("messenger", sa.Boolean(), nullable=False),
        sa.Column("muted_kinds", sa.Text(), nullable=False),
        sa.Column("quiet_start", sa.Time(), nullable=True),
        sa.Column("quiet_end", sa.Time(), nullable=True),
        sa.Column("locale", sa.String(length=8), nullable=False),
        # ``EncryptedString`` under ``KALETA_SECRET_KEY``: ciphertext.
        sa.Column("webhook_url", sa.LargeBinary(), nullable=True),
        sa.Column("smtp_host", sa.String(length=255), nullable=True),
        sa.Column("smtp_port", sa.Integer(), nullable=True),
        sa.Column("smtp_username", sa.String(length=255), nullable=True),
        sa.Column("smtp_password", sa.LargeBinary(), nullable=True),
        sa.Column("smtp_from", sa.String(length=320), nullable=True),
        sa.UniqueConstraint("user_id", name="notification_preferences_user_id_key"),
    )


def downgrade() -> None:
    op.drop_table("notification_preferences")
    op.drop_table("notification_settings")
    op.drop_index("ix_notification_receipts_user_id", table_name="notification_receipts")
    op.drop_index("ix_notification_receipts_notification_id", table_name="notification_receipts")
    op.drop_table("notification_receipts")
    op.drop_index("ix_notifications_target_date", table_name="notifications")
    op.drop_table("notifications")
