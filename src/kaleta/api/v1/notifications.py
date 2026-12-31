# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/notifications`` — the caller's reminders: list, mark read, dismiss;
the family's reminder schedule and the member's own channels.

Read and dismissed are the calling member's own; another member of the family
still sees a reminder this member dismissed.
"""

from __future__ import annotations

import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import (
    get_browser_user_id,
    get_current_user_id,
    get_member_language,
    get_session,
)
from kaleta.models.notification import NotificationKind
from kaleta.schemas.notification import (
    NotificationPreferencesForm,
    NotificationPreferencesResponse,
    NotificationResponse,
    NotificationSettingsForm,
    NotificationSettingsResponse,
)
from kaleta.services.notification_service import NotificationService

_NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"description": "Notification not found"}}

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get(
    "/settings",
    response_model=NotificationSettingsResponse,
    summary="The family's reminder schedule",
    description="Whether reminders are on, the hour of the daily run and how far ahead "
    "each kind comes; the defaults while nobody saved them.",
)
async def read_settings(
    _user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> NotificationSettingsResponse:
    return NotificationSettingsResponse.model_validate(
        await NotificationService(session).settings()
    )


@router.put(
    "/settings",
    response_model=NotificationSettingsResponse,
    summary="Save the family's reminder schedule",
    description="Every field at once, for the whole family. From the browser session "
    "only: a bearer token is refused with 401.",
)
async def save_settings(
    data: NotificationSettingsForm,
    _browser_user_id: int = Depends(get_browser_user_id),
    _user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> NotificationSettingsResponse:
    return NotificationSettingsResponse.model_validate(
        await NotificationService(session).update_settings(data)
    )


@router.get(
    "/preferences",
    response_model=NotificationPreferencesResponse,
    summary="How the caller receives reminders",
    description="The member's channels, muted kinds and quiet hours, with what the form "
    "needs: the member's address, whether e-mail can be sent and whether own channels "
    "are allowed. A webhook address and an SMTP password are reported only as set.",
)
async def read_preferences(
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> NotificationPreferencesResponse:
    return await NotificationService(session).preferences_form(user_id)


@router.put(
    "/preferences",
    response_model=NotificationPreferencesResponse,
    summary="Save how the caller receives reminders",
    description="The whole form in one write: a refusal keeps nothing. A blank webhook "
    "address or SMTP password keeps the stored one, as a missing SMTP port does; other "
    "blank SMTP fields clear theirs. Quiet hours need both ends or neither. E-mail stays "
    "off without an address. While the instance does not allow own channels, their "
    "fields are refused unless blank. "
    "Reminders are written in the language of this browser session. From the browser "
    "session only: a bearer token is refused with 401.",
)
async def save_preferences(
    data: NotificationPreferencesForm,
    _browser_user_id: int = Depends(get_browser_user_id),
    user_id: int = Depends(get_current_user_id),
    language: str = Depends(get_member_language),
    session: AsyncSession = Depends(get_session),
) -> NotificationPreferencesResponse:
    return await NotificationService(session).save_preferences_form(user_id, data, locale=language)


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
