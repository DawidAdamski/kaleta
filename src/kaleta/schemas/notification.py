# SPDX-License-Identifier: AGPL-3.0-or-later
"""Request and response shapes for reminders (``/api/v1/notifications``)."""

from __future__ import annotations

import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from kaleta.models.notification import NotificationKind, NotificationSource


class NotificationResponse(BaseModel):
    """One notification as one member sees it: rendered, with their receipt."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: NotificationKind
    source_kind: NotificationSource
    source_id: int
    event_date: datetime.date
    target_date: datetime.date
    amount: Decimal | None = None
    currency: str | None = None
    title: str
    body: str
    #: The page the notification is about, e.g. ``/wizard/personal-loans``.
    link: str
    read_at: datetime.datetime | None = None
    dismissed_at: datetime.datetime | None = None


class NotificationSettingsUpdate(BaseModel):
    """The family's switch and schedule; every field optional."""

    enabled: bool | None = None
    run_hour: int | None = Field(default=None, ge=0, le=23)
    readiness_days_before: int | None = Field(default=None, ge=1, le=27)
    subs_review_months: int | None = Field(default=None, ge=1, le=12)
    loan_due_days_before: int | None = Field(default=None, ge=1, le=60)


class NotificationSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    enabled: bool
    run_hour: int
    readiness_days_before: int
    subs_review_months: int
    loan_due_days_before: int


class NotificationPreferenceUpdate(BaseModel):
    """One member's channels; every field optional.

    ``webhook_url`` / ``smtp_password``: an empty string clears the value,
    ``None`` leaves it as it is.
    """

    in_app: bool | None = None
    email: bool | None = None
    messenger: bool | None = None
    muted_kinds: list[NotificationKind] | None = None
    quiet_start: datetime.time | None = None
    quiet_end: datetime.time | None = None
    clear_quiet_hours: bool = False
    locale: str | None = Field(default=None, max_length=8)
    webhook_url: str | None = Field(default=None, max_length=2048)
    smtp_host: str | None = Field(default=None, max_length=255)
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    smtp_username: str | None = Field(default=None, max_length=255)
    smtp_password: str | None = Field(default=None, max_length=1024)
    smtp_from: str | None = Field(default=None, max_length=320)


class NotificationPreferenceResponse(BaseModel):
    """A member's preferences without the secrets: only whether they are set."""

    in_app: bool
    email: bool
    messenger: bool
    muted_kinds: list[NotificationKind]
    quiet_start: datetime.time | None = None
    quiet_end: datetime.time | None = None
    locale: str
    has_webhook: bool
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_username: str | None = None
    has_smtp_password: bool
    smtp_from: str | None = None
