# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reminders: producers that write them, the drawer that lists them, channels
that deliver them.

Producers run in the background with nobody signed in, so without a data key
(ADR-35): they read only columns that are in the clear — dates, amounts,
statuses — and write notifications without free text. ``NotificationRenderer``
turns a notification into a title and body from i18n templates, in the
reader's language, when it is shown or sent.

Every producer only writes inside a short window around its event (a few days
before a loan is due, the first week of a review period), and the event is the
notification's unique key: a reminder is written once, and a dismissed one is
not written again. The windows are shorter than the 90-day pruning, so pruning
never lets an old event come back.
"""

from __future__ import annotations

import asyncio
import datetime
import ipaddress
import json
import logging
import smtplib
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from email.message import EmailMessage
from typing import Any
from urllib.parse import urlsplit

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.config import settings
from kaleta.exceptions import NotFoundError, ValidationError
from kaleta.i18n.catalog import translate
from kaleta.models.monthly_readiness import MonthlyReadiness
from kaleta.models.notification import (
    Notification,
    NotificationKind,
    NotificationPreference,
    NotificationReceipt,
    NotificationSettings,
    NotificationSource,
)
from kaleta.models.personal_loan import LoanStatus, PersonalLoan, PersonalLoanRepayment
from kaleta.models.subscription import Subscription, SubscriptionStatus
from kaleta.models.user import User
from kaleta.schemas.notification import (
    DEFAULT_SMTP_PORT,
    MUTABLE_KINDS,
    NotificationPreferencesForm,
    NotificationPreferencesResponse,
    NotificationPreferenceUpdate,
    NotificationResponse,
    NotificationSettingsUpdate,
)

logger = logging.getLogger(__name__)

#: Delivered-or-not, a notification older than this is deleted.
PRUNE_AFTER_DAYS = 90
#: How long after the overdue day a missed run may still write the reminder.
_OVERDUE_WINDOW_DAYS = 7
#: How long into a review period a missed run may still write the reminder.
_REVIEW_WINDOW_DAYS = 7
#: E-mail and webhook delivery give up on a notification this many days old,
#: so turning a channel on does not flood it with the backlog.
_DELIVERY_WINDOW_DAYS = 3
_WEBHOOK_TIMEOUT_SECONDS = 10.0
_SMTP_TIMEOUT_SECONDS = 15.0

_LINKS: dict[NotificationKind, str] = {
    NotificationKind.MONTHLY_READINESS_PLAN: "/wizard/monthly-readiness",
    NotificationKind.SUBS_REVIEW: "/wizard/subscriptions",
    NotificationKind.LOAN_DUE_SOON: "/wizard/personal-loans",
    NotificationKind.LOAN_OVERDUE: "/wizard/personal-loans",
    NotificationKind.CUSTOM: "/wizard",
}


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


def _first_of_next_month(day: datetime.date) -> datetime.date:
    return (day.replace(day=1) + datetime.timedelta(days=32)).replace(day=1)


# ── Rendering ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class RenderedNotification:
    title: str
    body: str
    link: str


class NotificationRenderer:
    """Title, body and link for a notification, in one language."""

    @staticmethod
    def key_stem(notification: Notification) -> str:
        """``notifications.kinds.<kind>[_<variant>]`` — loans differ by direction."""
        stem = notification.kind.value
        if notification.variant:
            stem = f"{stem}_{notification.variant}"
        return f"notifications.kinds.{stem}"

    @classmethod
    def render(cls, notification: Notification, lang: str) -> RenderedNotification:
        amount = notification.amount
        params: dict[str, object] = {
            "date": notification.event_date.isoformat(),
            "amount": f"{amount:,.2f}".replace(",", " ") if amount is not None else "",
            "currency": notification.currency or "",
        }
        stem = cls.key_stem(notification)
        return RenderedNotification(
            title=translate(lang, f"{stem}.title", **params),
            body=translate(lang, f"{stem}.body", **params),
            link=_LINKS[notification.kind],
        )


# ── Outbound safety ──────────────────────────────────────────────────────────


class OutboundHostGuard:
    """Refuse to connect to a host that is not on the public internet.

    A member's own SMTP server and webhook are hosts the member chooses; on a
    hosted instance, letting them point at ``localhost`` or the provider's
    private network would make the server a probe into it (SSRF). Checked when
    the address is saved and again before each connection. A DNS answer can
    still change between the check and the connection; that window is
    accepted and recorded in the plan.
    """

    @staticmethod
    def _is_public(address: str) -> bool:
        try:
            return ipaddress.ip_address(address).is_global
        except ValueError:
            return False

    @classmethod
    async def check(cls, host: str) -> None:
        host = host.strip().strip("[]")
        if not host:
            raise ValidationError(
                "Enter a host name.", message_key="errors.notification.host_required"
            )
        try:
            ipaddress.ip_address(host)
            addresses = [host]
        except ValueError:
            loop = asyncio.get_running_loop()
            try:
                infos = await loop.getaddrinfo(host, None)
            except OSError as exc:
                raise ValidationError(
                    "That host name could not be found.",
                    message_key="errors.notification.host_unresolved",
                ) from exc
            addresses = [str(info[4][0]) for info in infos]
        if not addresses or not all(cls._is_public(a) for a in addresses):
            raise ValidationError(
                "Reminders can only be sent to a public address, not a private or local one.",
                message_key="errors.notification.host_private",
            )

    @classmethod
    async def check_webhook(cls, url: str) -> None:
        try:
            parts = urlsplit(url.strip())
            hostname = parts.hostname if parts.scheme == "https" else None
            _ = parts.port  # Raises for a port that is not one.
        except ValueError:
            # An unclosed IPv6 bracket or a bad port: not an address at all.
            hostname = None
        if not hostname:
            raise ValidationError(
                "The webhook must be an https:// address.",
                message_key="errors.notification.webhook_https",
                field="webhook_url",
            )
        await cls.check_field(hostname, "webhook_url")

    @classmethod
    async def check_field(cls, host: str, field: str) -> None:
        """``check``, with a refusal that names the request field the host came from."""
        try:
            await cls.check(host)
        except ValidationError as exc:
            exc.field = field
            raise


# ── Channels ─────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class SmtpConfig:
    host: str
    port: int
    username: str | None
    password: str | None
    sender: str
    starttls: bool = True


class EmailChannel:
    """Plain-text e-mail over SMTP. ``send`` is replaced in tests."""

    @staticmethod
    def _send_sync(config: SmtpConfig, recipient: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = config.sender
        message["To"] = recipient
        message.set_content(body)
        with smtplib.SMTP(config.host, config.port, timeout=_SMTP_TIMEOUT_SECONDS) as smtp:
            if config.starttls:
                smtp.starttls()
            if config.username and config.password:
                smtp.login(config.username, config.password)
            smtp.send_message(message)

    @classmethod
    async def send(cls, config: SmtpConfig, recipient: str, subject: str, body: str) -> None:
        await asyncio.to_thread(cls._send_sync, config, recipient, subject, body)


class WebhookChannel:
    """``POST {title, body, source_url}`` as JSON. ``post`` is replaced in tests."""

    @staticmethod
    async def post(url: str, payload: dict[str, str]) -> None:
        async with httpx.AsyncClient(
            timeout=_WEBHOOK_TIMEOUT_SECONDS, follow_redirects=False
        ) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()


def operator_smtp() -> SmtpConfig | None:
    """The instance's ``KALETA_SMTP_*``, or ``None`` when no host is set."""
    if not settings.smtp_host:
        return None
    sender = settings.smtp_from or settings.smtp_username
    if not sender:
        return None
    return SmtpConfig(
        host=settings.smtp_host,
        port=settings.smtp_port,
        username=settings.smtp_username,
        password=settings.smtp_password,
        sender=sender,
        starttls=settings.smtp_starttls,
    )


def custom_channels_allowed() -> bool:
    return bool(settings.notify_custom_channels)


# ── Preferences ──────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class MemberPreferences:
    """A member's effective preferences — the defaults when none were saved."""

    in_app: bool = True
    email: bool = False
    messenger: bool = False
    muted_kinds: frozenset[NotificationKind] = frozenset()
    quiet_start: datetime.time | None = None
    quiet_end: datetime.time | None = None
    locale: str = "en"
    webhook_url: str | None = None
    smtp: SmtpConfig | None = None

    @classmethod
    def of(cls, row: NotificationPreference | None) -> MemberPreferences:
        if row is None:
            return cls()
        smtp = None
        if row.smtp_host and row.smtp_from:
            smtp = SmtpConfig(
                host=row.smtp_host,
                port=row.smtp_port or 587,
                username=row.smtp_username,
                password=row.smtp_password,
                sender=row.smtp_from,
            )
        return cls(
            in_app=row.in_app,
            email=row.email,
            messenger=row.messenger,
            muted_kinds=frozenset(_parse_kinds(row.muted_kinds)),
            quiet_start=row.quiet_start,
            quiet_end=row.quiet_end,
            locale=row.locale,
            webhook_url=row.webhook_url,
            smtp=smtp,
        )

    def is_quiet(self, at: datetime.time) -> bool:
        """Inside the quiet window; a window may wrap midnight (22:00-07:00)."""
        start, end = self.quiet_start, self.quiet_end
        if start is None or end is None or start == end:
            return False
        if start < end:
            return start <= at < end
        return at >= start or at < end


def _parse_kinds(raw: str) -> list[NotificationKind]:
    try:
        values = json.loads(raw or "[]")
    except ValueError:
        return []
    kinds: list[NotificationKind] = []
    for value in values if isinstance(values, list) else []:
        try:
            kinds.append(NotificationKind(value))
        except ValueError:
            continue
    return kinds


@dataclass(frozen=True)
class Member:
    """A member the dispatcher delivers to: their row in ``users`` and address."""

    user_id: int
    email: str | None


# ── Service ──────────────────────────────────────────────────────────────────


class NotificationService:
    """Settings, producers and the per-member view of the family's reminders."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # Settings ---------------------------------------------------------------

    async def settings(self) -> NotificationSettings:
        """The family's settings row, or the defaults (unsaved) when there is none.

        Reading never writes: the hourly job reads every family's settings, and
        a family that never opened the tab keeps an empty table.
        """
        row = (
            await self.session.execute(
                select(NotificationSettings)
                .order_by(NotificationSettings.id)
                .limit(1)
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        if row is not None:
            return row
        return NotificationSettings(
            enabled=False,
            run_hour=7,
            readiness_days_before=5,
            subs_review_months=3,
            loan_due_days_before=7,
        )

    async def update_settings(self, payload: NotificationSettingsUpdate) -> NotificationSettings:
        row = await self.settings()
        if row.id is None:
            self.session.add(row)
        for field, value in payload.model_dump(exclude_none=True).items():
            setattr(row, field, value)
        await self.session.commit()
        await self.session.refresh(row)
        return row

    async def preference_row(self, user_id: int) -> NotificationPreference | None:
        return (
            await self.session.execute(
                select(NotificationPreference)
                .where(NotificationPreference.user_id == user_id)
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()

    async def preferences(self, user_id: int) -> MemberPreferences:
        return MemberPreferences.of(await self.preference_row(user_id))

    async def update_preferences(
        self, user_id: int, payload: NotificationPreferenceUpdate
    ) -> NotificationPreference:
        """Save a member's preferences.

        Raises ``ValidationError`` for a messenger channel or own SMTP server
        the instance does not allow, a webhook that is not HTTPS, and a host
        that is not public.
        """
        custom = custom_channels_allowed()
        wants_custom = bool(payload.webhook_url or payload.smtp_host or payload.messenger)
        if wants_custom and not custom:
            raise ValidationError(
                "This instance does not allow your own mail server or a messenger webhook.",
                message_key="errors.notification.custom_channels_off",
            )
        if payload.webhook_url:
            await OutboundHostGuard.check_webhook(payload.webhook_url)
        if payload.smtp_host:
            await OutboundHostGuard.check_field(payload.smtp_host, "smtp_host")

        row = await self.preference_row(user_id)
        data = payload.model_dump(exclude_none=True, exclude={"clear_quiet_hours", "muted_kinds"})
        for field in ("webhook_url", "smtp_password", "smtp_host", "smtp_username", "smtp_from"):
            if data.get(field) == "":
                data[field] = None
        # Checked before anything changes, so a refusal leaves the row as it was.
        messenger = data.get("messenger", row.messenger if row is not None else False)
        webhook = data.get("webhook_url", row.webhook_url if row is not None else None)
        if messenger and not webhook:
            raise ValidationError(
                "Enter a webhook address to turn on the messenger channel.",
                message_key="errors.notification.webhook_required",
                field="webhook_url",
            )
        if row is None:
            row = NotificationPreference(user_id=user_id, in_app=True, email=False, messenger=False)
            self.session.add(row)
        for field, value in data.items():
            setattr(row, field, value)
        if payload.muted_kinds is not None:
            row.muted_kinds = json.dumps(sorted({k.value for k in payload.muted_kinds}))
        if payload.clear_quiet_hours:
            row.quiet_start = None
            row.quiet_end = None
        await self.session.commit()
        await self.session.refresh(row)
        return row

    async def member_email(self, user_id: int) -> str | None:
        """The address e-mail reminders go to: the member's own."""
        return (
            await self.session.execute(select(User.email).where(User.id == user_id))
        ).scalar_one_or_none()

    async def preferences_form(self, user_id: int) -> NotificationPreferencesResponse:
        """The member's channels as Settings shows them; secrets only as set or not."""
        row = await self.preference_row(user_id)
        prefs = MemberPreferences.of(row)
        custom = custom_channels_allowed()
        address = await self.member_email(user_id)
        return NotificationPreferencesResponse(
            in_app=prefs.in_app,
            email=prefs.email,
            messenger=prefs.messenger,
            muted_kinds=[kind for kind in NotificationKind if kind in prefs.muted_kinds],
            quiet_start=prefs.quiet_start,
            quiet_end=prefs.quiet_end,
            webhook_set=bool(prefs.webhook_url),
            smtp_host=row.smtp_host if row is not None else None,
            smtp_port=(row.smtp_port if row is not None else None) or DEFAULT_SMTP_PORT,
            smtp_username=row.smtp_username if row is not None else None,
            smtp_password_set=bool(row is not None and row.smtp_password),
            smtp_from=row.smtp_from if row is not None else None,
            email_address=address,
            custom_channels_allowed=custom,
            email_ready=operator_smtp() is not None or (custom and prefs.smtp is not None),
            mutable_kinds=list(MUTABLE_KINDS),
        )

    async def save_preferences_form(
        self, user_id: int, form: NotificationPreferencesForm, *, locale: str
    ) -> NotificationPreferencesResponse:
        """Save the member's whole form in one commit, or nothing.

        ``locale`` is the member's interface language: reminders sent by e-mail
        or webhook are written in it. E-mail is saved as off while the member
        has no address. A missing SMTP port keeps the saved one, as the old
        tab did. Raises ``ValidationError`` for one end of the quiet hours
        without the other, for a channel of the member's own while the
        instance does not allow them, and as ``update_preferences`` does.
        """
        if (form.quiet_start is None) != (form.quiet_end is None):
            raise ValidationError(
                "Set both ends of the quiet hours, or neither.",
                message_key="errors.notification.quiet_hours_both",
                field="quiet_end" if form.quiet_end is None else "quiet_start",
            )
        custom = custom_channels_allowed()
        if not custom:
            self._refuse_own_channels(form)
        address = await self.member_email(user_id)
        update = NotificationPreferenceUpdate(
            in_app=form.in_app,
            email=form.email and bool(address),
            muted_kinds=form.muted_kinds,
            quiet_start=form.quiet_start,
            quiet_end=form.quiet_end,
            clear_quiet_hours=form.quiet_start is None,
            locale=locale,
        )
        if custom:
            # Blank secrets keep what is stored; blank shown fields clear it.
            update = update.model_copy(
                update={
                    "messenger": form.messenger,
                    "webhook_url": (form.webhook_url or "").strip() or None,
                    "smtp_host": (form.smtp_host or "").strip(),
                    "smtp_port": form.smtp_port,
                    "smtp_username": (form.smtp_username or "").strip(),
                    "smtp_password": form.smtp_password or None,
                    "smtp_from": (form.smtp_from or "").strip(),
                }
            )
        await self.update_preferences(user_id, update)
        return await self.preferences_form(user_id)

    @staticmethod
    def _refuse_own_channels(form: NotificationPreferencesForm) -> None:
        """Refuse a value in a field the instance does not offer; blank ones are fine."""
        given = {
            "messenger": form.messenger,
            "webhook_url": (form.webhook_url or "").strip(),
            "smtp_host": (form.smtp_host or "").strip(),
            "smtp_port": form.smtp_port,
            "smtp_username": (form.smtp_username or "").strip(),
            "smtp_password": form.smtp_password,
            "smtp_from": (form.smtp_from or "").strip(),
        }
        field = next((name for name, value in given.items() if value), None)
        if field is not None:
            raise ValidationError(
                "This instance does not allow your own mail server or a messenger webhook.",
                message_key="errors.notification.custom_channels_off",
                field=field,
            )

    # Producers --------------------------------------------------------------

    async def run_producers(self, today: datetime.date) -> int:
        """Run every producer once; returns how many notifications were written.

        One producer failing is logged and rolled back; the others still run.
        Nothing runs while the family has reminders off.
        """
        config = await self.settings()
        if not config.enabled:
            return 0
        producers: list[tuple[str, Callable[[NotificationSettings, datetime.date], Awaitable[int]]]]
        producers = [
            ("monthly_readiness", self._produce_readiness),
            ("subscriptions", self._produce_subs_review),
            ("personal_loans", self._produce_loans),
        ]
        written = 0
        for name, producer in producers:
            try:
                written += await producer(config, today)
                await self.session.commit()
            except Exception:
                await self.session.rollback()
                logger.exception("Notification producer %s failed", name)
                # The rollback expired the settings row the next producer reads.
                config = await self.settings()
        config = await self.settings()
        config.last_produced_on = today
        await self.session.commit()
        return written

    async def _emit(
        self,
        *,
        kind: NotificationKind,
        source_kind: NotificationSource,
        source_id: int,
        event_date: datetime.date,
        target_date: datetime.date,
        amount: Decimal | None = None,
        currency: str | None = None,
        variant: str | None = None,
    ) -> int:
        """Write one notification unless its event already has one."""
        stmt = (
            insert(Notification)
            .values(
                kind=kind,
                source_kind=source_kind,
                source_id=source_id,
                event_date=event_date,
                target_date=target_date,
                amount=amount,
                currency=currency,
                variant=variant,
                created_at=_now(),
            )
            .on_conflict_do_nothing(constraint="uq_notifications_event")
            .returning(Notification.id)
        )
        return 1 if (await self.session.execute(stmt)).scalar_one_or_none() is not None else 0

    async def _produce_readiness(self, config: NotificationSettings, today: datetime.date) -> int:
        """``monthly_readiness_plan``: the last N days of a month, unless the
        next month is already marked ready."""
        next_month = _first_of_next_month(today)
        month_end = next_month - datetime.timedelta(days=1)
        # The last N days: with N = 5, from the 27th of a 31-day month.
        if today <= month_end - datetime.timedelta(days=config.readiness_days_before):
            return 0
        ready = (
            await self.session.execute(
                select(MonthlyReadiness.ready_at).where(
                    MonthlyReadiness.year == next_month.year,
                    MonthlyReadiness.month == next_month.month,
                )
            )
        ).scalar_one_or_none()
        if ready is not None:
            return 0
        return await self._emit(
            kind=NotificationKind.MONTHLY_READINESS_PLAN,
            source_kind=NotificationSource.SYSTEM,
            source_id=0,
            event_date=next_month,
            target_date=today,
        )

    async def _produce_subs_review(self, config: NotificationSettings, today: datetime.date) -> int:
        """``subs_review``: the first week of every N-month period, when any
        subscription is active."""
        months = config.subs_review_months
        index = (today.year * 12 + today.month - 1) // months * months
        period_start = datetime.date(index // 12, index % 12 + 1, 1)
        if (today - period_start).days >= _REVIEW_WINDOW_DAYS:
            return 0
        active = (
            await self.session.execute(
                select(func.count(Subscription.id)).where(
                    Subscription.status == SubscriptionStatus.ACTIVE
                )
            )
        ).scalar_one()
        if not active:
            return 0
        return await self._emit(
            kind=NotificationKind.SUBS_REVIEW,
            source_kind=NotificationSource.SYSTEM,
            source_id=0,
            event_date=period_start,
            target_date=today,
        )

    async def _produce_loans(self, config: NotificationSettings, today: datetime.date) -> int:
        """``loan_due_soon`` N days before ``due_at``; ``loan_overdue`` from the
        day after. A loan without a due date gets neither.

        Selects columns, not the entity: a loan's notes are encrypted, and this
        runs without the data key.
        """
        repaid = (
            select(
                PersonalLoanRepayment.loan_id,
                func.sum(PersonalLoanRepayment.amount).label("repaid"),
            )
            .group_by(PersonalLoanRepayment.loan_id)
            .subquery()
        )
        rows = (
            await self.session.execute(
                select(
                    PersonalLoan.id,
                    PersonalLoan.due_at,
                    PersonalLoan.principal,
                    PersonalLoan.currency,
                    PersonalLoan.direction,
                    func.coalesce(repaid.c.repaid, 0),
                )
                .outerjoin(repaid, repaid.c.loan_id == PersonalLoan.id)
                .where(
                    PersonalLoan.status == LoanStatus.OUTSTANDING,
                    PersonalLoan.due_at.is_not(None),
                    PersonalLoan.due_at >= today - datetime.timedelta(days=_OVERDUE_WINDOW_DAYS),
                    PersonalLoan.due_at
                    <= today + datetime.timedelta(days=config.loan_due_days_before),
                )
            )
        ).all()
        written = 0
        for loan_id, due, principal, currency, direction, repaid_total in rows:
            if due is None:
                continue
            kind = NotificationKind.LOAN_DUE_SOON if today <= due else NotificationKind.LOAN_OVERDUE
            written += await self._emit(
                kind=kind,
                source_kind=NotificationSource.PERSONAL_LOAN,
                source_id=loan_id,
                event_date=due,
                target_date=today,
                amount=(Decimal(principal) - Decimal(repaid_total)).quantize(Decimal("0.01")),
                currency=currency,
                variant=direction.value,
            )
        return written

    # The member's view ------------------------------------------------------

    async def _visible(
        self, user_id: int, today: datetime.date
    ) -> list[tuple[Notification, NotificationReceipt | None]]:
        prefs = await self.preferences(user_id)
        if not prefs.in_app:
            return []
        rows = (
            await self.session.execute(
                select(Notification, NotificationReceipt)
                .outerjoin(
                    NotificationReceipt,
                    (NotificationReceipt.notification_id == Notification.id)
                    & (NotificationReceipt.user_id == user_id),
                )
                .where(Notification.target_date <= today)
                .order_by(Notification.target_date.desc(), Notification.id.desc())
                .execution_options(populate_existing=True)
            )
        ).all()
        stale = await self.stale_sources([n for n, _ in rows])
        return [
            (n, r)
            for n, r in rows
            if n.kind not in prefs.muted_kinds
            and (r is None or r.dismissed_at is None)
            and n.id not in stale
        ]

    async def stale_sources(self, notifications: Sequence[Notification]) -> set[int]:
        """Ids of loan reminders whose loan was settled or deleted since.

        Such a reminder would tell the member to chase money that is already
        back, so it is neither shown nor delivered.
        """
        loan_ids = {
            n.source_id for n in notifications if n.source_kind is NotificationSource.PERSONAL_LOAN
        }
        if not loan_ids:
            return set()
        outstanding = set(
            (
                await self.session.execute(
                    select(PersonalLoan.id).where(
                        PersonalLoan.id.in_(loan_ids),
                        PersonalLoan.status == LoanStatus.OUTSTANDING,
                    )
                )
            )
            .scalars()
            .all()
        )
        return {
            n.id
            for n in notifications
            if n.source_kind is NotificationSource.PERSONAL_LOAN and n.source_id not in outstanding
        }

    async def list_for_member(
        self,
        user_id: int,
        *,
        today: datetime.date,
        lang: str = "en",
        unread_only: bool = False,
        kind: NotificationKind | None = None,
    ) -> list[NotificationResponse]:
        """What the drawer shows: due, not dismissed, not muted — newest first."""
        result: list[NotificationResponse] = []
        for notification, receipt in await self._visible(user_id, today):
            if kind is not None and notification.kind is not kind:
                continue
            read_at = receipt.read_at if receipt else None
            if unread_only and read_at is not None:
                continue
            rendered = NotificationRenderer.render(notification, lang)
            result.append(
                NotificationResponse(
                    id=notification.id,
                    kind=notification.kind,
                    source_kind=notification.source_kind,
                    source_id=notification.source_id,
                    event_date=notification.event_date,
                    target_date=notification.target_date,
                    amount=notification.amount,
                    currency=notification.currency,
                    title=rendered.title,
                    body=rendered.body,
                    link=rendered.link,
                    read_at=read_at,
                    dismissed_at=None,
                )
            )
        return result

    async def unread_count(self, user_id: int, *, today: datetime.date) -> int:
        return sum(
            1 for _, r in await self._visible(user_id, today) if r is None or r.read_at is None
        )

    async def receipt_for(self, notification_id: int, user_id: int) -> NotificationReceipt:
        if await self.session.get(Notification, notification_id) is None:
            raise NotFoundError(
                "That notification no longer exists.", message_key="errors.notification.not_found"
            )
        receipt = (
            await self.session.execute(
                select(NotificationReceipt).where(
                    NotificationReceipt.notification_id == notification_id,
                    NotificationReceipt.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if receipt is None:
            receipt = NotificationReceipt(notification_id=notification_id, user_id=user_id)
            self.session.add(receipt)
        return receipt

    async def mark_read(self, notification_id: int, user_id: int) -> None:
        receipt = await self.receipt_for(notification_id, user_id)
        if receipt.read_at is None:
            receipt.read_at = _now()
        await self.session.commit()

    async def mark_all_read(self, user_id: int, *, today: datetime.date) -> int:
        marked = 0
        for notification, receipt in await self._visible(user_id, today):
            if receipt is not None and receipt.read_at is not None:
                continue
            (await self.receipt_for(notification.id, user_id)).read_at = _now()
            marked += 1
        await self.session.commit()
        return marked

    async def dismiss(self, notification_id: int, user_id: int) -> None:
        receipt = await self.receipt_for(notification_id, user_id)
        now = _now()
        receipt.dismissed_at = now
        if receipt.read_at is None:
            receipt.read_at = now
        await self.session.commit()

    async def prune(self, today: datetime.date) -> int:
        """Delete notifications whose day is more than 90 days gone."""
        cutoff = today - datetime.timedelta(days=PRUNE_AFTER_DAYS)
        result = await self.session.execute(
            delete(Notification).where(Notification.target_date < cutoff)
        )
        await self.session.commit()
        return int(getattr(result, "rowcount", 0) or 0)


# ── Delivery ─────────────────────────────────────────────────────────────────


class NotificationDispatcher:
    """Deliver the family's due notifications by e-mail and webhook.

    In-app needs no delivery: the drawer reads the table. Each member's quiet
    hours hold their e-mail and webhook back until the window closes; the next
    tick tries again. A channel that fails is logged and retried next tick;
    one member's failure does not stop the others.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.service = NotificationService(session)

    async def deliver(
        self,
        members: Sequence[Member],
        *,
        today: datetime.date,
        now: datetime.time,
    ) -> int:
        config = await self.service.settings()
        if not config.enabled:
            return 0
        due = await self._due(today)
        if not due:
            return 0
        sent = 0
        for member in members:
            try:
                sent += await self._deliver_to(member, due, now)
            except Exception:
                logger.exception("Notification delivery failed for member %s", member.user_id)
                await self.session.rollback()
                # The rollback expired every loaded row; read them again
                # rather than lazy-load inside the next member's loop.
                due = await self._due(today)
        return sent

    async def _due(self, today: datetime.date) -> list[Notification]:
        """Notifications inside the delivery window whose source still stands."""
        since = today - datetime.timedelta(days=_DELIVERY_WINDOW_DAYS)
        due = (
            (
                await self.session.execute(
                    select(Notification)
                    .where(Notification.target_date <= today, Notification.target_date >= since)
                    .order_by(Notification.id)
                    .execution_options(populate_existing=True)
                )
            )
            .scalars()
            .all()
        )
        stale = await self.service.stale_sources(due)
        return [n for n in due if n.id not in stale]

    async def _deliver_to(
        self, member: Member, due: Sequence[Notification], now: datetime.time
    ) -> int:
        prefs = await self.service.preferences(member.user_id)
        wants_email = prefs.email and bool(member.email)
        wants_webhook = prefs.messenger and bool(prefs.webhook_url) and custom_channels_allowed()
        if not (wants_email or wants_webhook) or prefs.is_quiet(now):
            return 0
        smtp = prefs.smtp if (prefs.smtp and custom_channels_allowed()) else operator_smtp()
        sent = 0
        for notification in due:
            if notification.kind in prefs.muted_kinds:
                continue
            receipt = await self.service.receipt_for(notification.id, member.user_id)
            if receipt.dismissed_at is not None:
                continue
            rendered = NotificationRenderer.render(notification, prefs.locale)
            if (
                wants_email
                and smtp is not None
                and receipt.emailed_at is None
                and member.email
                and await self._email(smtp, member.email, rendered, own=smtp is prefs.smtp)
            ):
                receipt.emailed_at = _now()
                sent += 1
            if (
                wants_webhook
                and receipt.messaged_at is None
                and prefs.webhook_url
                and await self._webhook(prefs.webhook_url, rendered)
            ):
                receipt.messaged_at = _now()
                sent += 1
            await self.session.commit()
        return sent

    @staticmethod
    def source_url(link: str) -> str:
        base = (settings.public_url or "").rstrip("/")
        return f"{base}{link}"

    async def _email(
        self, smtp: SmtpConfig, recipient: str, rendered: RenderedNotification, *, own: bool
    ) -> bool:
        try:
            if own:
                await OutboundHostGuard.check(smtp.host)
            body = f"{rendered.body}\n\n{self.source_url(rendered.link)}"
            await EmailChannel.send(smtp, recipient, f"[Kaleta] {rendered.title}", body)
            return True
        except Exception:
            logger.exception("Notification e-mail failed")
            return False

    async def _webhook(self, url: str, rendered: RenderedNotification) -> bool:
        payload: dict[str, Any] = {
            "title": rendered.title,
            "body": rendered.body,
            "source_url": self.source_url(rendered.link),
        }
        try:
            await OutboundHostGuard.check_webhook(url)
            await WebhookChannel.post(url, payload)
            return True
        except Exception:
            logger.exception("Notification webhook failed")
            return False
