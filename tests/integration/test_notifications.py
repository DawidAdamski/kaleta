# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reminders: producers, the member's view and delivery, with the KAL-NTF literals."""

from __future__ import annotations

import datetime
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import LargeBinary, select, type_coerce
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.config import settings
from kaleta.db.tenant_context import set_tenant
from kaleta.exceptions import ValidationError
from kaleta.models.monthly_readiness import MonthlyReadiness
from kaleta.models.notification import (
    Notification,
    NotificationKind,
    NotificationReceipt,
)
from kaleta.models.personal_loan import (
    Counterparty,
    LoanDirection,
    LoanStatus,
    PersonalLoan,
    PersonalLoanRepayment,
)
from kaleta.models.subscription import Subscription, SubscriptionStatus
from kaleta.models.user import User
from kaleta.schemas.notification import NotificationPreferenceUpdate, NotificationSettingsUpdate
from kaleta.services import notification_service as ns
from kaleta.services.data_service import DataService
from kaleta.services.notification_service import (
    Member,
    NotificationDispatcher,
    NotificationService,
    SmtpConfig,
)
from tests.conftest import SUITE_FAMILY

TODAY = datetime.date(2026, 3, 20)
DUE = datetime.date(2026, 3, 27)
MEMBER_EMAIL = "member@example.test"


async def _turn_on(session: AsyncSession, **schedule: Any) -> None:
    await NotificationService(session).update_settings(
        NotificationSettingsUpdate(enabled=True, **schedule)
    )


async def _loan(
    session: AsyncSession,
    owner: User,
    *,
    principal: str = "500.00",
    due: datetime.date = DUE,
    name: str = "Anna Nowak",
    notes: str | None = None,
) -> PersonalLoan:
    counterparty = Counterparty(name=name, user_id=owner.id)
    session.add(counterparty)
    await session.flush()
    loan = PersonalLoan(
        counterparty_id=counterparty.id,
        direction=LoanDirection.OUTGOING,
        principal=Decimal(principal),
        currency="PLN",
        opened_at=datetime.date(2026, 1, 10),
        due_at=due,
        notes=notes,
        status=LoanStatus.OUTSTANDING,
        user_id=owner.id,
    )
    session.add(loan)
    await session.commit()
    return loan


async def _notifications(session: AsyncSession) -> list[Notification]:
    return list(
        (
            await session.execute(
                select(Notification)
                .order_by(Notification.id)
                .execution_options(populate_existing=True)
            )
        )
        .scalars()
        .all()
    )


class _Outbox:
    """Stands in for SMTP and the webhook; records what would have been sent."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.emails: list[tuple[SmtpConfig, str, str, str]] = []
        self.posts: list[tuple[str, dict[str, str]]] = []

        async def _send(config: SmtpConfig, recipient: str, subject: str, body: str) -> None:
            self.emails.append((config, recipient, subject, body))

        async def _post(url: str, payload: dict[str, str]) -> None:
            self.posts.append((url, payload))

        monkeypatch.setattr(ns.EmailChannel, "send", staticmethod(_send))
        monkeypatch.setattr(ns.WebhookChannel, "post", staticmethod(_post))


@pytest.fixture
def outbox(monkeypatch: pytest.MonkeyPatch) -> _Outbox:
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.test")
    monkeypatch.setattr(settings, "smtp_from", "kaleta@example.test")
    monkeypatch.setattr(settings, "public_url", "https://kaleta.example.test")
    return _Outbox(monkeypatch)


@pytest.fixture
def custom_channels(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "notify_custom_channels", True)


async def _member(session: AsyncSession, owner: User) -> Member:
    owner.email = MEMBER_EMAIL
    await session.commit()
    return Member(user_id=owner.id, email=MEMBER_EMAIL)


# ── Producers ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_loan_due_in_7_days_produces_one_reminder(
    session: AsyncSession, suite_owner: User
) -> None:
    """Covers: KAL-NTF-001"""
    await _turn_on(session)
    loan = await _loan(session, suite_owner)

    service = NotificationService(session)
    assert await service.run_producers(TODAY) == 1
    assert await service.run_producers(TODAY) == 0

    [reminder] = await _notifications(session)
    assert reminder.kind is NotificationKind.LOAN_DUE_SOON
    assert reminder.source_id == loan.id
    assert reminder.amount == Decimal("500.00")
    assert reminder.currency == "PLN"
    assert reminder.event_date == datetime.date(2026, 3, 27)


@pytest.mark.asyncio
async def test_nothing_is_produced_while_reminders_are_off(
    session: AsyncSession, suite_owner: User
) -> None:
    """Covers: KAL-NTF-001 — the switch starts off; nothing is backfilled."""
    await _loan(session, suite_owner)

    assert await NotificationService(session).run_producers(TODAY) == 0
    assert await _notifications(session) == []


@pytest.mark.asyncio
async def test_an_overdue_loan_gets_the_overdue_reminder(
    session: AsyncSession, suite_owner: User
) -> None:
    """Covers: KAL-NTF-014"""
    await _turn_on(session)
    await _loan(session, suite_owner, due=datetime.date(2026, 3, 19))
    await _loan(session, suite_owner, due=datetime.date(2026, 3, 12), name="Ewa Lis")

    await NotificationService(session).run_producers(TODAY)

    [reminder] = await _notifications(session)
    assert reminder.kind is NotificationKind.LOAN_OVERDUE
    assert reminder.event_date == datetime.date(2026, 3, 19)


@pytest.mark.asyncio
async def test_a_reminder_holds_no_names_and_needs_no_key(
    session: AsyncSession, suite_owner: User
) -> None:
    """Covers: KAL-NTF-009"""
    await _turn_on(session)
    await _loan(session, suite_owner, name="Jan Kowalski", notes="Jan Kowalski, for the car")

    set_tenant(replace(SUITE_FAMILY, key_ring=None))
    written = await NotificationService(session).run_producers(TODAY)

    assert written == 1
    [reminder] = await _notifications(session)
    stored = " ".join(str(getattr(reminder, c.key)) for c in Notification.__table__.columns)
    assert "Jan Kowalski" not in stored
    rendered = ns.NotificationRenderer.render(reminder, "en")
    assert "Jan Kowalski" not in f"{rendered.title} {rendered.body}"
    assert rendered.title == "A loan you gave is due soon"
    assert rendered.body == "500.00 PLN is due back on 2026-03-27."


@pytest.mark.asyncio
async def test_monthly_planning_and_subscription_review(
    session: AsyncSession, suite_owner: User
) -> None:
    """Covers: KAL-NTF-010"""
    await _turn_on(session, readiness_days_before=5, subs_review_months=3)
    service = NotificationService(session)

    assert await service.run_producers(datetime.date(2026, 3, 27)) == 1
    [readiness] = await _notifications(session)
    assert readiness.kind is NotificationKind.MONTHLY_READINESS_PLAN
    assert readiness.event_date == datetime.date(2026, 4, 1)

    session.add(
        Subscription(
            name="Streaming",
            amount=Decimal("43.00"),
            cadence_days=30,
            status=SubscriptionStatus.ACTIVE,
            user_id=suite_owner.id,
        )
    )
    await session.commit()
    assert await service.run_producers(datetime.date(2026, 4, 2)) == 1
    review = (await _notifications(session))[-1]
    assert review.kind is NotificationKind.SUBS_REVIEW
    assert review.event_date == datetime.date(2026, 4, 1)


@pytest.mark.asyncio
async def test_a_month_already_ready_gets_no_planning_reminder(session: AsyncSession) -> None:
    """Covers: KAL-NTF-010 — April marked ready, so no nudge."""
    await _turn_on(session)
    session.add(
        MonthlyReadiness(
            year=2026,
            month=4,
            seen_planned_ids="[]",
            ready_at=datetime.datetime(2026, 3, 25, tzinfo=datetime.UTC),
        )
    )
    await session.commit()

    assert await NotificationService(session).run_producers(datetime.date(2026, 3, 27)) == 0


@pytest.mark.asyncio
async def test_one_failing_producer_does_not_stop_the_others(
    session: AsyncSession, suite_owner: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-NTF-007"""
    await _turn_on(session, subs_review_months=3)
    await _loan(session, suite_owner, due=datetime.date(2026, 4, 5))
    session.add(
        Subscription(
            name="Streaming",
            amount=Decimal("43.00"),
            cadence_days=30,
            status=SubscriptionStatus.ACTIVE,
            user_id=suite_owner.id,
        )
    )
    await session.commit()

    async def _boom(self: NotificationService, *_args: Any) -> int:
        raise RuntimeError("loan producer down")

    monkeypatch.setattr(NotificationService, "_produce_loans", _boom)
    written = await NotificationService(session).run_producers(datetime.date(2026, 4, 2))

    assert written == 1
    [review] = await _notifications(session)
    assert review.kind is NotificationKind.SUBS_REVIEW


# ── The member's view ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_dismissed_reminder_stays_gone(session: AsyncSession, suite_owner: User) -> None:
    """Covers: KAL-NTF-005"""
    await _turn_on(session)
    await _loan(session, suite_owner)
    service = NotificationService(session)
    await service.run_producers(TODAY)
    [listed] = await service.list_for_member(suite_owner.id, today=TODAY)
    assert listed.title == "A loan you gave is due soon"
    assert listed.link == "/wizard/personal-loans"
    assert await service.unread_count(suite_owner.id, today=TODAY) == 1

    await service.dismiss(listed.id, suite_owner.id)

    assert await service.list_for_member(suite_owner.id, today=TODAY) == []
    assert await service.run_producers(datetime.date(2026, 3, 22)) == 0
    assert len(await _notifications(session)) == 1


@pytest.mark.asyncio
async def test_marking_read_clears_the_count_but_keeps_the_items(
    session: AsyncSession, suite_owner: User
) -> None:
    """Covers: KAL-NTF-013"""
    await _turn_on(session)
    await _loan(session, suite_owner)
    await _loan(session, suite_owner, due=datetime.date(2026, 3, 25), name="Ewa Lis")
    service = NotificationService(session)
    assert await service.run_producers(TODAY) == 2
    first, _second = await service.list_for_member(suite_owner.id, today=TODAY)

    await service.mark_read(first.id, suite_owner.id)
    assert await service.unread_count(suite_owner.id, today=TODAY) == 1
    assert len(await service.list_for_member(suite_owner.id, today=TODAY)) == 2

    assert await service.mark_all_read(suite_owner.id, today=TODAY) == 1
    assert await service.unread_count(suite_owner.id, today=TODAY) == 0
    listed = await service.list_for_member(suite_owner.id, today=TODAY)
    assert len(listed) == 2
    assert all(n.read_at is not None for n in listed)


@pytest.mark.asyncio
async def test_old_reminders_are_pruned_after_90_days(session: AsyncSession) -> None:
    """Covers: KAL-NTF-016"""
    for shown in (datetime.date(2025, 12, 1), datetime.date(2026, 3, 1)):
        session.add(
            Notification(
                kind=NotificationKind.CUSTOM,
                source_kind=ns.NotificationSource.SYSTEM,
                source_id=0,
                event_date=shown,
                target_date=shown,
            )
        )
    await session.commit()

    assert await NotificationService(session).prune(TODAY) == 1

    [kept] = await _notifications(session)
    assert kept.target_date == datetime.date(2026, 3, 1)


@pytest.mark.asyncio
async def test_planning_reminders_come_only_in_the_last_days(session: AsyncSession) -> None:
    """Covers: KAL-NTF-017"""
    await _turn_on(session, readiness_days_before=5)
    service = NotificationService(session)

    assert await service.run_producers(datetime.date(2026, 3, 26)) == 0
    assert await service.run_producers(datetime.date(2026, 3, 27)) == 1
    [readiness] = await _notifications(session)
    assert readiness.event_date == datetime.date(2026, 4, 1)


@pytest.mark.asyncio
async def test_a_settled_loans_reminder_disappears(
    session: AsyncSession, suite_owner: User, outbox: _Outbox
) -> None:
    """Covers: KAL-NTF-011"""
    await _turn_on(session)
    loan = await _loan(session, suite_owner)
    service = NotificationService(session)
    await service.run_producers(TODAY)
    member = await _member(session, suite_owner)
    await service.update_preferences(suite_owner.id, NotificationPreferenceUpdate(email=True))

    session.add(PersonalLoanRepayment(loan_id=loan.id, amount=Decimal("500.00"), date=TODAY))
    loan.status = LoanStatus.SETTLED
    await session.commit()

    assert await service.list_for_member(suite_owner.id, today=TODAY) == []
    sent = await NotificationDispatcher(session).deliver(
        [member], today=TODAY, now=datetime.time(9, 0)
    )
    assert sent == 0
    assert outbox.emails == []


@pytest.mark.asyncio
async def test_a_muted_kind_is_hidden(session: AsyncSession, suite_owner: User) -> None:
    """Covers: KAL-NTF-015"""
    await _turn_on(session)
    await _loan(session, suite_owner)
    service = NotificationService(session)
    await service.run_producers(TODAY)

    await service.update_preferences(
        suite_owner.id,
        NotificationPreferenceUpdate(muted_kinds=[NotificationKind.LOAN_DUE_SOON]),
    )

    assert await service.list_for_member(suite_owner.id, today=TODAY) == []


# ── Delivery ─────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_reminder_is_emailed_once(
    session: AsyncSession, suite_owner: User, outbox: _Outbox
) -> None:
    """Covers: KAL-NTF-003"""
    await _turn_on(session)
    await _loan(session, suite_owner)
    service = NotificationService(session)
    await service.run_producers(TODAY)
    member = await _member(session, suite_owner)
    await service.update_preferences(suite_owner.id, NotificationPreferenceUpdate(email=True))

    dispatcher = NotificationDispatcher(session)
    assert await dispatcher.deliver([member], today=TODAY, now=datetime.time(9, 0)) == 1
    assert await dispatcher.deliver([member], today=TODAY, now=datetime.time(10, 0)) == 0

    [(config, recipient, subject, body)] = outbox.emails
    assert config.host == "smtp.example.test"
    assert recipient == "member@example.test"
    assert subject == "[Kaleta] A loan you gave is due soon"
    assert "https://kaleta.example.test/wizard/personal-loans" in body
    receipt = (await session.execute(select(NotificationReceipt))).scalar_one()
    assert receipt.emailed_at is not None


@pytest.mark.asyncio
async def test_a_reminder_is_posted_to_the_webhook(
    session: AsyncSession,
    suite_owner: User,
    outbox: _Outbox,
    custom_channels: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Covers: KAL-NTF-004"""

    async def _public(_host: str) -> None:
        return None

    # The example host does not resolve; the guard has its own tests.
    monkeypatch.setattr(ns.OutboundHostGuard, "check", staticmethod(_public))
    await _turn_on(session)
    await _loan(session, suite_owner)
    service = NotificationService(session)
    await service.run_producers(TODAY)
    member = await _member(session, suite_owner)
    await service.update_preferences(
        suite_owner.id,
        NotificationPreferenceUpdate(
            messenger=True, webhook_url="https://hooks.example.test/kaleta"
        ),
    )

    sent = await NotificationDispatcher(session).deliver(
        [member], today=TODAY, now=datetime.time(9, 0)
    )

    assert sent == 1
    [(url, payload)] = outbox.posts
    assert url == "https://hooks.example.test/kaleta"
    assert set(payload) == {"title", "body", "source_url"}
    assert payload["title"] == "A loan you gave is due soon"
    assert payload["source_url"].endswith("/wizard/personal-loans")


@pytest.mark.asyncio
async def test_quiet_hours_hold_delivery_until_they_end(
    session: AsyncSession, suite_owner: User, outbox: _Outbox
) -> None:
    """Covers: KAL-NTF-006"""
    await _turn_on(session)
    await _loan(session, suite_owner)
    service = NotificationService(session)
    await service.run_producers(TODAY)
    member = await _member(session, suite_owner)
    await service.update_preferences(
        suite_owner.id,
        NotificationPreferenceUpdate(
            email=True, quiet_start=datetime.time(22, 0), quiet_end=datetime.time(7, 0)
        ),
    )
    dispatcher = NotificationDispatcher(session)

    assert await dispatcher.deliver([member], today=TODAY, now=datetime.time(23, 0)) == 0
    assert outbox.emails == []
    assert await dispatcher.deliver([member], today=TODAY, now=datetime.time(8, 0)) == 1
    assert len(outbox.emails) == 1


@pytest.mark.asyncio
async def test_a_failing_channel_is_retried_next_run(
    session: AsyncSession, suite_owner: User, outbox: _Outbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-NTF-003 — a mail server that is down is tried again."""
    await _turn_on(session)
    await _loan(session, suite_owner)
    service = NotificationService(session)
    await service.run_producers(TODAY)
    member = await _member(session, suite_owner)
    await service.update_preferences(suite_owner.id, NotificationPreferenceUpdate(email=True))

    async def _down(*_args: Any) -> None:
        raise OSError("connection refused")

    monkeypatch.setattr(ns.EmailChannel, "send", staticmethod(_down))
    dispatcher = NotificationDispatcher(session)
    assert await dispatcher.deliver([member], today=TODAY, now=datetime.time(9, 0)) == 0

    _Outbox.__init__(outbox, monkeypatch)
    assert await dispatcher.deliver([member], today=TODAY, now=datetime.time(10, 0)) == 1


# ── Saving channels ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_private_webhook_is_refused(
    session: AsyncSession, suite_owner: User, custom_channels: None
) -> None:
    """Covers: KAL-NTF-008"""
    with pytest.raises(ValidationError) as caught:
        await NotificationService(session).update_preferences(
            suite_owner.id,
            NotificationPreferenceUpdate(messenger=True, webhook_url="https://127.0.0.1/hook"),
        )
    assert caught.value.message_key == "errors.notification.host_private"


@pytest.mark.asyncio
async def test_own_channels_are_refused_when_the_instance_does_not_allow_them(
    session: AsyncSession, suite_owner: User
) -> None:
    """Covers: KAL-NTF-008"""
    with pytest.raises(ValidationError) as caught:
        await NotificationService(session).update_preferences(
            suite_owner.id,
            NotificationPreferenceUpdate(webhook_url="https://hooks.example.test/kaleta"),
        )
    assert caught.value.message_key == "errors.notification.custom_channels_off"


@pytest.mark.asyncio
async def test_secrets_are_stored_encrypted(
    session: AsyncSession,
    suite_owner: User,
    custom_channels: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Covers: KAL-NTF-008 — the SMTP password is never stored in the clear."""

    async def _public(_host: str) -> None:
        return None

    monkeypatch.setattr(ns.OutboundHostGuard, "check", staticmethod(_public))
    await NotificationService(session).update_preferences(
        suite_owner.id,
        NotificationPreferenceUpdate(
            smtp_host="mail.example.test",
            smtp_from="me@example.test",
            smtp_password="not-a-real-password",
        ),
    )

    raw = (
        await session.execute(
            select(
                type_coerce(ns.NotificationPreference.__table__.c.smtp_password, LargeBinary)
            ).where(ns.NotificationPreference.__table__.c.user_id == suite_owner.id)
        )
    ).scalar_one()
    assert isinstance(raw, bytes)
    assert b"not-a-real-password" not in raw


@pytest.mark.asyncio
async def test_a_member_sends_through_their_own_mail_server(
    session: AsyncSession,
    suite_owner: User,
    outbox: _Outbox,
    custom_channels: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Covers: KAL-NTF-018"""
    checked: list[str] = []

    async def _public(host: str) -> None:
        checked.append(host)

    monkeypatch.setattr(ns.OutboundHostGuard, "check", staticmethod(_public))
    await _turn_on(session)
    await _loan(session, suite_owner)
    service = NotificationService(session)
    await service.run_producers(TODAY)
    member = await _member(session, suite_owner)
    await service.update_preferences(
        suite_owner.id,
        NotificationPreferenceUpdate(
            email=True,
            smtp_host="mail.example.test",
            smtp_port=2525,
            smtp_username="me",
            smtp_password="not-a-real-password",
            smtp_from="me@example.test",
        ),
    )
    assert await service.member_email(suite_owner.id) == "member@example.test"
    prefs = await service.preferences(suite_owner.id)
    assert prefs.smtp is not None
    assert prefs.smtp.password == "not-a-real-password"

    sent = await NotificationDispatcher(session).deliver(
        [member], today=TODAY, now=datetime.time(9, 0)
    )

    assert sent == 1
    [(config, recipient, _subject, _body)] = outbox.emails
    assert config.host == "mail.example.test"
    assert config.port == 2525
    assert config.sender == "me@example.test"
    assert recipient == "member@example.test"
    assert checked.count("mail.example.test") == 2  # on save, and before connecting


@pytest.mark.asyncio
async def test_turning_the_bell_off_hides_reminders(
    session: AsyncSession, suite_owner: User
) -> None:
    """Covers: KAL-NTF-019"""
    await _turn_on(session)
    await _loan(session, suite_owner)
    service = NotificationService(session)
    await service.run_producers(TODAY)

    await service.update_preferences(suite_owner.id, NotificationPreferenceUpdate(in_app=False))

    assert await service.list_for_member(suite_owner.id, today=TODAY) == []
    assert await service.unread_count(suite_owner.id, today=TODAY) == 0


@pytest.mark.asyncio
async def test_saved_secrets_and_quiet_hours_can_be_cleared(
    session: AsyncSession,
    suite_owner: User,
    custom_channels: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Covers: KAL-NTF-018 — an empty value clears a saved field."""

    async def _public(_host: str) -> None:
        return None

    monkeypatch.setattr(ns.OutboundHostGuard, "check", staticmethod(_public))
    service = NotificationService(session)
    await service.update_preferences(
        suite_owner.id,
        NotificationPreferenceUpdate(
            smtp_host="mail.example.test",
            smtp_from="me@example.test",
            smtp_password="not-a-real-password",
            quiet_start=datetime.time(22, 0),
            quiet_end=datetime.time(7, 0),
        ),
    )

    await service.update_preferences(
        suite_owner.id,
        NotificationPreferenceUpdate(smtp_host="", smtp_password="", clear_quiet_hours=True),
    )

    row = await service.preference_row(suite_owner.id)
    assert row is not None
    assert row.smtp_host is None
    assert row.smtp_password is None
    assert row.smtp_from == "me@example.test"
    assert (row.quiet_start, row.quiet_end) == (None, None)
    assert (await service.preferences(suite_owner.id)).smtp is None


@pytest.mark.asyncio
async def test_the_messenger_needs_a_webhook(
    session: AsyncSession, suite_owner: User, custom_channels: None
) -> None:
    """Covers: KAL-NTF-008"""
    with pytest.raises(ValidationError) as caught:
        await NotificationService(session).update_preferences(
            suite_owner.id, NotificationPreferenceUpdate(messenger=True)
        )
    assert caught.value.message_key == "errors.notification.webhook_required"


@pytest.mark.asyncio
async def test_one_members_failure_does_not_stop_the_next(
    session: AsyncSession,
    suite_owner: User,
    outbox: _Outbox,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Covers: KAL-NTF-007 — delivery goes on past a member that fails."""
    await _turn_on(session)
    await _loan(session, suite_owner)
    service = NotificationService(session)
    await service.run_producers(TODAY)
    partner = User(username="partner@example.test", email="partner@example.test")
    session.add(partner)
    await session.commit()
    owner_id, partner_id = suite_owner.id, partner.id
    for user_id in (owner_id, partner_id):
        await service.update_preferences(user_id, NotificationPreferenceUpdate(email=True))
    real = NotificationService.preferences

    async def _owner_breaks(self: NotificationService, user_id: int) -> ns.MemberPreferences:
        if user_id == owner_id:
            raise RuntimeError("member row unreadable")
        return await real(self, user_id)

    monkeypatch.setattr(NotificationService, "preferences", _owner_breaks)
    members = [
        Member(user_id=owner_id, email=MEMBER_EMAIL),
        Member(user_id=partner_id, email="partner@example.test"),
    ]

    sent = await NotificationDispatcher(session).deliver(
        members, today=TODAY, now=datetime.time(9, 0)
    )

    assert sent == 1
    assert [recipient for _, recipient, _, _ in outbox.emails] == ["partner@example.test"]


@pytest.mark.asyncio
async def test_clearing_the_data_takes_the_reminders_with_it(
    session: AsyncSession, suite_owner: User
) -> None:
    """Covers: KAL-NTF-016 — reminders go with the data they describe."""
    await _turn_on(session)
    await _loan(session, suite_owner)
    service = NotificationService(session)
    await service.run_producers(TODAY)
    [listed] = await service.list_for_member(suite_owner.id, today=TODAY)
    await service.mark_read(listed.id, suite_owner.id)

    await DataService(session).clear_all()

    assert await _notifications(session) == []
    assert (await session.execute(select(NotificationReceipt))).first() is None
    assert (await service.settings()).enabled is True


@pytest.mark.asyncio
async def test_the_first_producer_failing_leaves_the_rest_working(
    session: AsyncSession, suite_owner: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-NTF-007 — the planning producer fails; loans still get theirs."""
    await _turn_on(session)
    await _loan(session, suite_owner)

    async def _boom(self: NotificationService, *_args: Any) -> int:
        raise RuntimeError("readiness producer down")

    monkeypatch.setattr(NotificationService, "_produce_readiness", _boom)

    assert await NotificationService(session).run_producers(TODAY) == 1
    [reminder] = await _notifications(session)
    assert reminder.kind is NotificationKind.LOAN_DUE_SOON


@pytest.mark.asyncio
async def test_muted_dismissed_and_old_reminders_are_not_emailed(
    session: AsyncSession, suite_owner: User, outbox: _Outbox
) -> None:
    """Covers: KAL-NTF-005, KAL-NTF-015 — what the drawer hides is not sent either."""
    await _turn_on(session, subs_review_months=3)
    await _loan(session, suite_owner)
    await _loan(session, suite_owner, due=datetime.date(2026, 3, 19), name="Ewa Lis")
    service = NotificationService(session)
    assert await service.run_producers(TODAY) == 2
    session.add(
        Notification(
            kind=NotificationKind.CUSTOM,
            source_kind=ns.NotificationSource.SYSTEM,
            source_id=0,
            event_date=datetime.date(2026, 3, 16),
            target_date=datetime.date(2026, 3, 16),
        )
    )
    await session.commit()
    member = await _member(session, suite_owner)
    await service.update_preferences(
        suite_owner.id,
        NotificationPreferenceUpdate(email=True, muted_kinds=[NotificationKind.LOAN_DUE_SOON]),
    )
    [overdue] = await service.list_for_member(
        suite_owner.id, today=TODAY, kind=NotificationKind.LOAN_OVERDUE
    )
    await service.dismiss(overdue.id, suite_owner.id)

    sent = await NotificationDispatcher(session).deliver(
        [member], today=TODAY, now=datetime.time(9, 0)
    )

    # Muted (due soon), dismissed (overdue), older than 3 days (custom).
    assert sent == 0
    assert outbox.emails == []
