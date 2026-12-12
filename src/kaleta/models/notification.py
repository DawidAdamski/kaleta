# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reminders the wizard sections raise, and how each member receives them.

A ``Notification`` belongs to the family and holds no free text: the daily job
that writes it runs with nobody signed in, so it has no data key and cannot
read the names it would otherwise quote. It keeps the kind, the source it is
about, the date of the event and, where one exists, an amount — all columns
that stay in the clear by design (``docs/privacy.md``). Title and body are
rendered from i18n templates when a member reads it or it is delivered.

What happened to a notification for one member — read, dismissed, e-mailed,
posted to their webhook — is a ``NotificationReceipt``. The family decides
whether reminders run and when (``NotificationSettings``); each member picks
their own channels and quiet hours (``NotificationPreference``).
"""

from __future__ import annotations

import datetime
import enum
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
    func,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from kaleta.db.base import Base
from kaleta.db.types import EncryptedString


class NotificationKind(enum.StrEnum):
    MONTHLY_READINESS_PLAN = "monthly_readiness_plan"
    SUBS_REVIEW = "subs_review"
    LOAN_DUE_SOON = "loan_due_soon"
    LOAN_OVERDUE = "loan_overdue"
    #: Reserved for notifications no producer writes yet (and for tests).
    CUSTOM = "custom"


class NotificationSource(enum.StrEnum):
    """Which kind of row a notification is about; ``SYSTEM`` for none."""

    PERSONAL_LOAN = "personal_loan"
    SUBSCRIPTION = "subscription"
    SYSTEM = "system"


class NotificationChannel(enum.StrEnum):
    IN_APP = "in_app"
    EMAIL = "email"
    MESSENGER = "messenger"


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


class Notification(Base):
    """One reminder about one event, written once.

    The unique key is the event: a dismissed reminder is never written again
    for the same loan due date or the same review period.
    """

    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint(
            "kind", "source_kind", "source_id", "event_date", name="uq_notifications_event"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[NotificationKind] = mapped_column(
        SAEnum(NotificationKind, native_enum=False, length=32), nullable=False
    )
    source_kind: Mapped[NotificationSource] = mapped_column(
        SAEnum(NotificationSource, native_enum=False, length=32), nullable=False
    )
    #: The source row's id; ``0`` for ``SYSTEM`` (part of the unique key, so
    #: never ``NULL``, which Postgres would treat as distinct every time).
    source_id: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    #: What the reminder is about: a loan's due date, the month to plan, the
    #: first day of a review period.
    event_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    #: From when it shows and may be delivered.
    target_date: Mapped[datetime.date] = mapped_column(Date, nullable=False, index=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    #: A plain enum value the template needs, e.g. a loan's direction.
    variant: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_now, server_default=func.now(), nullable=False
    )

    receipts: Mapped[list[NotificationReceipt]] = relationship(
        back_populates="notification", cascade="all, delete-orphan", passive_deletes=True
    )


class NotificationReceipt(Base):
    """What one member has done with, and received of, one notification."""

    __tablename__ = "notification_receipts"
    __table_args__ = (
        UniqueConstraint("notification_id", "user_id", name="uq_notification_receipts_member"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    notification_id: Mapped[int] = mapped_column(
        ForeignKey("notifications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    read_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    dismissed_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    emailed_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    messaged_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    notification: Mapped[Notification] = relationship(back_populates="receipts")


class NotificationSettings(Base):
    """The family's switch and schedule: one row, created on first read."""

    __tablename__ = "notification_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    #: Off until a member turns reminders on; nothing is backfilled.
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    #: Local hour (0-23) from which the day's producers run.
    run_hour: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    readiness_days_before: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    subs_review_months: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    loan_due_days_before: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    #: The last day the producers ran for this family.
    last_produced_on: Mapped[datetime.date | None] = mapped_column(Date, nullable=True)


class NotificationPreference(Base):
    """One member's channels, muted kinds and quiet hours."""

    __tablename__ = "notification_preferences"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    in_app: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    email: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    messenger: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    #: JSON list of ``NotificationKind`` values this member turned off.
    muted_kinds: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    quiet_start: Mapped[datetime.time | None] = mapped_column(Time, nullable=True)
    quiet_end: Mapped[datetime.time | None] = mapped_column(Time, nullable=True)
    #: The language delivered messages are written in (the UI's, when saved).
    locale: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
    #: Messenger webhook. Under ``KALETA_SECRET_KEY``, not the data key: the
    #: background job reads it with nobody signed in.
    webhook_url: Mapped[str | None] = mapped_column(
        EncryptedString(aad="notification_preferences.webhook_url"), nullable=True
    )
    #: The member's own SMTP server; unset means the operator's.
    smtp_host: Mapped[str | None] = mapped_column(String(255), nullable=True)
    smtp_port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    smtp_username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    smtp_password: Mapped[str | None] = mapped_column(
        EncryptedString(aad="notification_preferences.smtp_password"), nullable=True
    )
    smtp_from: Mapped[str | None] = mapped_column(String(320), nullable=True)
