# SPDX-License-Identifier: AGPL-3.0-or-later
"""The member's privacy choices, kept with the browser session."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_browser_user_id, get_session
from kaleta.auth.privacy_preferences import PrivacyPreferenceStore
from kaleta.auth.session import session_log_ref
from kaleta.schemas.instance import PrivacyPreferences, PrivacyPreferencesUpdate

router = APIRouter(prefix="/session/privacy", tags=["Auth"])

_COOKIE_ONLY = "For cookie sessions only: a bearer token is refused with 401."


@router.get(
    "",
    response_model=PrivacyPreferences,
    summary="The member's privacy choices",
    description=(
        "Whether this member's errors are recorded as anonymous events, and the name "
        f"logs and reports know this browser session by. {_COOKIE_ONLY}"
    ),
)
async def privacy_preferences(
    _user_id: int = Depends(get_browser_user_id),
    _session: AsyncSession = Depends(get_session),
) -> PrivacyPreferences:
    return PrivacyPreferences(
        events_enabled=PrivacyPreferenceStore.events_enabled(), session_ref=session_log_ref()
    )


@router.put(
    "",
    status_code=204,
    summary="Change the member's privacy choices",
    description=(
        "Turn the recording of anonymous error events of this member's requests on or "
        "off; the same switch Settings writes. Works while the family is locked. " + _COOKIE_ONLY
    ),
)
async def save_privacy_preferences(
    data: PrivacyPreferencesUpdate,
    _user_id: int = Depends(get_browser_user_id),
    _session: AsyncSession = Depends(get_session),
) -> None:
    PrivacyPreferenceStore.save_events_enabled(data.events_enabled)
