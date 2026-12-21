# SPDX-License-Identifier: AGPL-3.0-or-later
"""The browser session, as the page running in it sees it."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_browser_user_id, get_session
from kaleta.auth.session import BrowserSession, save_display_preferences, sign_out_request
from kaleta.exceptions import UnauthorizedError
from kaleta.schemas.auth import BrowserSessionResponse, DisplayPreferencesUpdate
from kaleta.services.auth_service import AuthService

log = logging.getLogger(__name__)

router = APIRouter(prefix="/session", tags=["Auth"])


@router.get(
    "",
    response_model=BrowserSessionResponse,
    summary="The signed-in browser session",
    description=(
        "Who is signed in, this browser's display preferences, and the CSRF token its "
        "writes must carry. For cookie sessions only: a bearer token is refused with 401. "
        "While the family is locked it answers with `locked: true` instead of 423."
    ),
)
async def browser_session(
    response: Response,
    _user_id: int = Depends(get_browser_user_id),
    _session: AsyncSession = Depends(get_session),
) -> BrowserSessionResponse:
    # The CSRF token is in the body, so no cache may keep it.
    response.headers["Cache-Control"] = "no-store"
    return BrowserSessionResponse.model_validate(_current())


@router.patch(
    "",
    status_code=204,
    summary="Save how this browser shows Kaleta",
    description=(
        "Dark mode, the collapsed sidebar, and the grouping and folded groups of the "
        "accounts page, kept with this browser's session. "
        "Works while the family is locked."
    ),
)
async def save_preferences(
    data: DisplayPreferencesUpdate,
    _user_id: int = Depends(get_browser_user_id),
    _session: AsyncSession = Depends(get_session),
) -> None:
    save_display_preferences(
        dark_mode=data.dark_mode,
        sidebar_mini=data.sidebar_mini,
        accounts_group_by=data.accounts_group_by,
        accounts_collapsed=data.accounts_collapsed,
    )


@router.delete(
    "",
    status_code=204,
    summary="Sign out",
    description=(
        "Records the sign-out, ends this browser's session, forgets its unlock and "
        "answers with a cookie for a new session id. Works while the family is locked."
    ),
)
async def sign_out(
    request: Request,
    _user_id: int = Depends(get_browser_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    try:
        await AuthService(session).record_logout(username=_current().username or None)
    except SQLAlchemyError as exc:
        # A missing record must not keep the member signed in. The type only: the
        # statement in the message holds the username.
        log.error("The sign-out could not be recorded: %s", type(exc).__name__)
    await sign_out_request(request)


def _current() -> BrowserSession:
    current = BrowserSession.current()
    if current is None:
        raise UnauthorizedError("Authentication required")
    return current
