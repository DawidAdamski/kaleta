# SPDX-License-Identifier: AGPL-3.0-or-later
"""Request and response shapes for reminders (``/api/v1/notifications``)."""

from __future__ import annotations

import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from kaleta.models.notification import NotificationKind, NotificationSource

__all__ = [
    "MUTABLE_KINDS",
    "NotificationKind",
    "NotificationPreferenceUpdate",
    "NotificationPreferencesForm",
    "NotificationPreferencesResponse",
    "NotificationResponse",
    "NotificationSettingsForm",
    "NotificationSettingsResponse",
    "NotificationSettingsUpdate",
    "NotificationSource",
]

#: The kinds a member may mute, in the order Settings lists them.
MUTABLE_KINDS: tuple[NotificationKind, ...] = (
    NotificationKind.MONTHLY_READINESS_PLAN,
    NotificationKind.SUBS_REVIEW,
    NotificationKind.LOAN_DUE_SOON,
    NotificationKind.LOAN_OVERDUE,
)
#: The port a member's own mail server gets when none is saved.
DEFAULT_SMTP_PORT = 587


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


class NotificationSettingsForm(NotificationSettingsUpdate):
    """``PUT /notifications/settings``: the family's whole schedule, saved at once."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool
    run_hour: int = Field(ge=0, le=23)
    readiness_days_before: int = Field(ge=1, le=27)
    subs_review_months: int = Field(ge=1, le=12)
    loan_due_days_before: int = Field(ge=1, le=60)


class NotificationSettingsResponse(BaseModel):
    """The family's switch and schedule; the defaults while nobody saved them."""

    model_config = ConfigDict(from_attributes=True)

    enabled: bool
    run_hour: int
    readiness_days_before: int
    subs_review_months: int
    loan_due_days_before: int


class NotificationPreferencesForm(BaseModel):
    """``PUT /notifications/preferences``: the member's whole form, saved at once.

    The webhook address and the SMTP password are secrets the answer never
    repeats, so a blank or missing one keeps the stored value. The other SMTP
    text fields are shown and sent back, so a blank one clears it; a missing
    port keeps the saved one. Quiet hours take both ends or neither. While the
    instance does not allow a member's own channels, those fields must be
    blank or missing.
    """

    model_config = ConfigDict(extra="forbid")

    in_app: bool
    email: bool
    #: Missing: as saved.
    messenger: bool | None = None
    #: Kinds left out of ``MUTABLE_KINDS`` here are delivered.
    muted_kinds: list[NotificationKind] = Field(default_factory=list)
    quiet_start: datetime.time | None = None
    quiet_end: datetime.time | None = None
    webhook_url: str | None = Field(default=None, max_length=2048)
    smtp_host: str | None = Field(default=None, max_length=255)
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    smtp_username: str | None = Field(default=None, max_length=255)
    smtp_password: str | None = Field(default=None, max_length=1024)
    smtp_from: str | None = Field(default=None, max_length=320)


class NotificationPreferencesResponse(BaseModel):
    """The member's channels as their form shows them, and what the form needs to know.

    Secrets are reported only as set or not: ``webhook_set``, ``smtp_password_set``.
    """

    in_app: bool
    email: bool
    messenger: bool
    muted_kinds: list[NotificationKind]
    quiet_start: datetime.time | None
    quiet_end: datetime.time | None
    webhook_set: bool
    smtp_host: str | None
    #: The saved port, or 587.
    smtp_port: int
    smtp_username: str | None
    smtp_password_set: bool
    smtp_from: str | None
    #: The member's address that e-mail reminders go to; none means e-mail stays off.
    email_address: str | None
    #: Whether this instance lets a member use a webhook and a mail server of their own.
    custom_channels_allowed: bool
    #: Whether e-mail can be sent: the instance's mail server, or the member's own one
    #: while own channels are allowed.
    email_ready: bool
    #: The kinds the form offers to mute, in order.
    mutable_kinds: list[NotificationKind]
