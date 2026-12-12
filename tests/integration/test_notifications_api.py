# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/notifications`` over HTTP: list, mark read, dismiss."""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.models.notification import Notification, NotificationKind, NotificationSource


async def _due_loan_reminder(session: AsyncSession) -> int:
    reminder = Notification(
        kind=NotificationKind.LOAN_DUE_SOON,
        source_kind=NotificationSource.SYSTEM,
        source_id=0,
        event_date=datetime.date(2026, 3, 27),
        target_date=datetime.date(2026, 3, 20),
        amount=Decimal("500.00"),
        currency="PLN",
        variant="outgoing",
    )
    session.add(reminder)
    await session.commit()
    return reminder.id


@pytest.mark.asyncio
async def test_the_list_shows_a_due_reminder_rendered(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-NTF-002"""
    reminder_id = await _due_loan_reminder(session)

    resp = await api_client.get("/api/v1/notifications/", params={"lang": "pl"})

    assert resp.status_code == 200, resp.text
    [item] = resp.json()
    assert item["id"] == reminder_id
    assert item["kind"] == "loan_due_soon"
    assert item["title"] == "Zbliża się termin zwrotu udzielonej pożyczki"
    assert item["link"] == "/wizard/personal-loans"
    assert item["read_at"] is None


@pytest.mark.asyncio
async def test_read_then_dismiss(api_client: AsyncClient, session: AsyncSession) -> None:
    """Covers: KAL-NTF-005"""
    reminder_id = await _due_loan_reminder(session)

    assert (await api_client.post(f"/api/v1/notifications/{reminder_id}/read")).status_code == 204
    unread = await api_client.get("/api/v1/notifications/", params={"unread": True})
    assert unread.json() == []
    assert len((await api_client.get("/api/v1/notifications/")).json()) == 1

    resp = await api_client.post(f"/api/v1/notifications/{reminder_id}/dismiss")
    assert resp.status_code == 204
    assert (await api_client.get("/api/v1/notifications/")).json() == []


@pytest.mark.asyncio
async def test_an_unknown_reminder_is_404(api_client: AsyncClient) -> None:
    """Covers: KAL-NTF-005"""
    resp = await api_client.post("/api/v1/notifications/999999/dismiss")

    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"


@pytest.mark.asyncio
async def test_the_list_needs_authentication(api_client_unauth: AsyncClient) -> None:
    """Covers: KAL-NTF-002"""
    resp = await api_client_unauth.get("/api/v1/notifications/")

    assert resp.status_code == 401
