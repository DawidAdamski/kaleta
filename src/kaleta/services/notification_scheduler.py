# SPDX-License-Identifier: AGPL-3.0-or-later
"""Background reminders: produce once a day, deliver every hour, in every family.

Same shape as ``SubscriptionSettlementScheduler``: one asyncio task on the web
server's loop, visiting each active family in turn with its schema set. Each
tick, for each family:

* the producers run once a day, from the family's ``run_hour`` (local time) —
  ``NotificationSettings.last_produced_on`` says whether today's run happened,
  so a restart does not run them twice; the same daily step prunes notifications
  older than 90 days;
* delivery runs every tick, so a member's quiet hours delay an e-mail by hours,
  not until the next day.

No step blocks the server: SMTP runs in a worker thread and the webhook is an
async request. One family, one producer or one member failing is logged and the
rest carry on.
"""

from __future__ import annotations

import asyncio
import datetime
import logging
from contextlib import suppress

from sqlalchemy import select

from kaleta.db import AsyncSessionFactory
from kaleta.db.tenant_context import TenantContext, use_tenant
from kaleta.models.tenant import TenantMember, TenantMemberStatus, TenantStatus
from kaleta.services.notification_service import (
    Member,
    NotificationDispatcher,
    NotificationService,
)
from kaleta.services.tenant_service import TenantService

logger = logging.getLogger(__name__)

_TICK_SECONDS = 3600


class NotificationScheduler:
    """Run reminder producers and delivery for every family, hourly."""

    _task: asyncio.Task[None] | None = None

    @classmethod
    def start(cls) -> None:
        if cls._task is not None and not cls._task.done():
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            logger.warning("Notification scheduler start skipped: no running event loop")
            return
        cls._task = loop.create_task(cls._loop(), name="kaleta-notifications")
        logger.info("Notification scheduler started")

    @classmethod
    async def stop(cls) -> None:
        task = cls._task
        cls._task = None
        if task is None:
            return
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    @classmethod
    async def _loop(cls) -> None:
        while True:
            await cls.tick(datetime.datetime.now())
            await asyncio.sleep(_TICK_SECONDS)

    @classmethod
    async def tick(cls, now: datetime.datetime) -> None:
        """One pass over every active family at local time ``now``."""
        try:
            async with AsyncSessionFactory.public() as registry:
                tenants = await TenantService(registry).list_tenants()
                members = (
                    await registry.execute(
                        select(TenantMember.tenant_id, TenantMember.user_id, TenantMember.email)
                        .where(TenantMember.status == TenantMemberStatus.ACTIVE)
                        .where(TenantMember.user_id.is_not(None))
                    )
                ).all()
        except Exception:
            logger.exception("Notification run failed: could not list families")
            return
        by_tenant: dict[int, list[Member]] = {}
        for tenant_id, user_id, email in members:
            if user_id is not None:
                by_tenant.setdefault(tenant_id, []).append(Member(user_id=user_id, email=email))
        for tenant in tenants:
            if tenant.status is not TenantStatus.ACTIVE:
                continue
            with use_tenant(TenantContext(tenant_id=tenant.id, schema=tenant.schema_name)):
                await cls.run_family(now, by_tenant.get(tenant.id, []), where=f" {tenant.id}")

    @classmethod
    async def run_family(
        cls, now: datetime.datetime, members: list[Member], *, where: str = ""
    ) -> None:
        """Produce (once a day, from the run hour) and deliver for the current family."""
        today = now.date()
        try:
            async with AsyncSessionFactory() as session:
                service = NotificationService(session)
                config = await service.settings()
                if (
                    config.enabled
                    and now.hour >= config.run_hour
                    and config.last_produced_on != today
                ):
                    written = await service.run_producers(today)
                    await service.prune(today)
                    if written:
                        logger.info("Wrote %s reminder(s) in family%s", written, where)
        except Exception:
            logger.exception("Reminder producers failed in family%s", where)
        try:
            async with AsyncSessionFactory() as session:
                await NotificationDispatcher(session).deliver(members, today=today, now=now.time())
        except Exception:
            logger.exception("Reminder delivery failed in family%s", where)
