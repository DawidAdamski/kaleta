# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/notifications`` — the caller's reminders: list, mark read, dismiss.

Read and dismissed are the calling member's own; another member of the family
still sees a reminder this member dismissed.
"""

from __future__ import annotations

import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_current_user_id, get_session
from kaleta.models.notification import NotificationKind
from kaleta.schemas.notification import NotificationResponse
from kaleta.services.notification_service import NotificationService

_NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"description": "Notification not found"}}

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("/", response_model=list[NotificationResponse])
async def list_notifications(
    unread: bool = Query(False, description="Only notifications not read yet"),
    kind: NotificationKind | None = Query(None),
    lang: str = Query("en", max_length=8, description="Language of title and body"),
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[NotificationResponse]:
    """Due, not dismissed and not muted notifications, newest first."""
    return await NotificationService(session).list_for_member(
        user_id,
        today=datetime.date.today(),
        lang=lang,
        unread_only=unread,
        kind=kind,
    )


@router.post("/{notification_id}/read", status_code=204, responses=_NOT_FOUND)
async def mark_read(
    notification_id: int,
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    await NotificationService(session).mark_read(notification_id, user_id)


@router.post("/{notification_id}/dismiss", status_code=204, responses=_NOT_FOUND)
async def dismiss(
    notification_id: int,
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Hide it for the caller; the same event is never written again."""
    await NotificationService(session).dismiss(notification_id, user_id)
