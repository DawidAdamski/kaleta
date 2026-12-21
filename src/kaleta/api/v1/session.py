# SPDX-License-Identifier: AGPL-3.0-or-later
"""The browser session, as the page running in it sees it."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_browser_user_id, get_session
from kaleta.auth.session import BrowserSession
from kaleta.exceptions import UnauthorizedError
from kaleta.schemas.auth import BrowserSessionResponse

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
    current = BrowserSession.current()
    if current is None:
        raise UnauthorizedError("Authentication required")
    return BrowserSessionResponse.model_validate(current)
