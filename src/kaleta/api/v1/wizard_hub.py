# SPDX-License-Identifier: AGPL-3.0-or-later
"""The financial wizard's hub, and what a member and a browser keep about it."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_browser_user_id, get_current_user_id, get_session
from kaleta.auth.wizard_preferences import WizardPreferences, WizardPreferenceStore
from kaleta.schemas.wizard_hub import MentorKey, SetupSectionUpdate, WizardHubResponse
from kaleta.services.wizard_hub_service import WizardHubService

router = APIRouter(prefix="/wizard", tags=["Financial wizard"])

_bearer = HTTPBearer(auto_error=False)


@router.get(
    "/hub",
    response_model=WizardHubResponse,
    summary="Read the financial wizard's hub",
    description=(
        "How far setup is, the first suggestion the member has not dismissed (once setup "
        "is done), how many are waiting, whether the family is a household, and what every "
        "wizard section needs, by section. Of a kind with three items or more, one row with "
        "the items under it. Texts are i18n keys with their parameters. A bearer token has "
        "no browser: nothing is dismissed for it and Setup opens until it is done."
    ),
)
async def read_hub(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> WizardHubResponse:
    if credentials is not None and credentials.scheme.lower() == "bearer":
        return await WizardHubService(session).hub()
    return await WizardHubService(session).hub(
        dismissed=await WizardPreferences(session, user_id).dismissed(),
        setup_open=WizardPreferenceStore.setup_open(),
    )


@router.put(
    "/dismissals/{key}",
    status_code=204,
    summary="Dismiss a suggestion for the member",
    description=(
        "The hub shows the next suggestion, and the dashboard's banner leaves this one out, "
        "in every browser of the member. For cookie sessions only: a bearer token is "
        "refused with 401."
    ),
)
async def dismiss(
    key: MentorKey,
    user_id: int = Depends(get_browser_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    await WizardPreferences(session, user_id).dismiss(key)


@router.delete(
    "/dismissals",
    status_code=204,
    summary="Bring back every dismissed suggestion",
    description="What Settings' reset of the wizard does to them. For cookie sessions only.",
)
async def restore_dismissals(
    user_id: int = Depends(get_browser_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    await WizardPreferences(session, user_id).restore_all()


@router.put(
    "/setup-section",
    status_code=204,
    summary="Keep the Setup section open or closed in this browser",
    description="The member's choice wins over the default. For cookie sessions only.",
)
async def keep_setup_section(
    data: SetupSectionUpdate,
    _user_id: int = Depends(get_browser_user_id),
    _session: AsyncSession = Depends(get_session),
) -> None:
    WizardPreferenceStore.keep_setup_open(data.open)
