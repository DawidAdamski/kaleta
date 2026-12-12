# SPDX-License-Identifier: AGPL-3.0-or-later
"""The hourly reminder job: produce from the run hour, deliver, in every family.

Covers: KAL-NTF-001, KAL-NTF-003, KAL-NTF-007
"""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import func, select

from kaleta.config import settings
from kaleta.db import AsyncSessionFactory
from kaleta.db.tenant_context import TenantContext, current_tenant, use_tenant
from kaleta.models.notification import Notification
from kaleta.models.personal_loan import Counterparty, LoanDirection, LoanStatus, PersonalLoan
from kaleta.schemas.notification import NotificationPreferenceUpdate, NotificationSettingsUpdate
from kaleta.services import notification_service as ns
from kaleta.services.notification_scheduler import NotificationScheduler
from kaleta.services.notification_service import NotificationService
from kaleta.services.tenant_service import AlembicSchemaProvisioner, TenantService
from tests.tenancy_helpers import identity, multi_tenant_database


async def _family(url: str, n: int, *, enabled: bool) -> TenantContext:
    """A family whose member lent 500.00 PLN due back on 2026-03-27."""
    async with AsyncSessionFactory.public() as public:
        service = TenantService(
            public, provisioner=AlembicSchemaProvisioner(url, AsyncSessionFactory.public)
        )
        await service.provision(identity(n))
        membership = await service.get_member_by_subject(identity(n).subject)
    assert membership is not None
    ctx = membership.context()
    assert ctx.member_user_id is not None
    with use_tenant(ctx):
        async with AsyncSessionFactory() as session:
            notifications = NotificationService(session)
            await notifications.update_settings(NotificationSettingsUpdate(enabled=enabled))
            await notifications.update_preferences(
                ctx.member_user_id, NotificationPreferenceUpdate(email=True)
            )
            counterparty = Counterparty(name="Anna Nowak")
            session.add(counterparty)
            await session.flush()
            session.add(
                PersonalLoan(
                    counterparty_id=counterparty.id,
                    direction=LoanDirection.OUTGOING,
                    principal=Decimal("500.00"),
                    currency="PLN",
                    opened_at=datetime.date(2026, 1, 10),
                    due_at=datetime.date(2026, 3, 27),
                    status=LoanStatus.OUTSTANDING,
                )
            )
            await session.commit()
    return ctx


async def _count(ctx: TenantContext) -> int:
    with use_tenant(ctx):
        async with AsyncSessionFactory() as session:
            return int((await session.execute(select(func.count(Notification.id)))).scalar_one())


async def test_the_job_produces_from_the_run_hour_and_emails_each_family(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Covers: KAL-NTF-001

    At 06:00 on 2026-03-20 nothing is written (the run hour is 07:00); at
    08:00 the loan reminder is written in the family that turned reminders on
    and e-mailed to its member, and the family that did not gets nothing.
    """
    sent: list[tuple[str, str]] = []

    async def _send(_config: Any, recipient: str, subject: str, _body: str) -> None:
        sent.append((recipient, subject))

    monkeypatch.setattr(ns.EmailChannel, "send", staticmethod(_send))
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.test")
    monkeypatch.setattr(settings, "smtp_from", "kaleta@example.test")

    async with multi_tenant_database() as url:
        on = await _family(url, 1, enabled=True)
        off = await _family(url, 2, enabled=False)

        await NotificationScheduler.tick(datetime.datetime(2026, 3, 20, 6, 0))
        assert await _count(on) == 0
        assert sent == []

        await NotificationScheduler.tick(datetime.datetime(2026, 3, 20, 8, 0))
        assert await _count(on) == 1
        assert await _count(off) == 0
        assert sent == [("member1@example.com", "[Kaleta] A loan you gave is due soon")]

        await NotificationScheduler.tick(datetime.datetime(2026, 3, 20, 9, 0))
        assert await _count(on) == 1
        assert len(sent) == 1


async def test_one_family_failing_does_not_stop_the_next(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Covers: KAL-NTF-007"""
    async with multi_tenant_database() as url:
        first = await _family(url, 1, enabled=True)
        second = await _family(url, 2, enabled=True)
        real = NotificationService.run_producers

        async def _first_fails(self: NotificationService, today: datetime.date) -> int:
            ctx = current_tenant()
            if ctx is not None and ctx.tenant_id == first.tenant_id:
                raise RuntimeError("family down")
            return await real(self, today)

        monkeypatch.setattr(NotificationService, "run_producers", _first_fails)
        await NotificationScheduler.tick(datetime.datetime(2026, 3, 20, 8, 0))

        assert await _count(first) == 0
        assert await _count(second) == 1
