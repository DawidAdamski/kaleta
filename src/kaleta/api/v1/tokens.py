# SPDX-License-Identifier: AGPL-3.0-or-later
"""The member's own API tokens: list, create and revoke them from a browser.

A bearer token cannot manage tokens: each route takes the browser session,
with its CSRF token on a write. With two-factor on, creating and revoking need
a code given in the last minutes (``POST /session/step-up``): without one they
answer 403 ``step_up_required`` (``require_fresh_step_up``). The service asks
the same ``MfaService`` question again, for callers that are not routes.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import (
    get_browser_user_id,
    get_current_user_id,
    get_session,
    require_fresh_step_up,
)
from kaleta.auth.session import mfa_verified_at
from kaleta.exceptions import NotFoundError
from kaleta.schemas.security import ApiTokenCreate, ApiTokenCreated, ApiTokenResponse
from kaleta.services.api_token_service import ApiTokenService

router = APIRouter(prefix="/auth/tokens", tags=["Auth"])

#: ``api_tokens.id`` is a PostgreSQL ``integer``: a larger id matches no row, and
#: binding it would fail in the driver instead.
MAX_ROW_ID = 2**31 - 1


@router.get(
    "",
    response_model=list[ApiTokenResponse],
    summary="The member's API tokens",
    description="Newest first, revoked ones included. For cookie sessions only.",
)
async def list_tokens(
    user_id: int = Depends(get_browser_user_id),
    _user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[ApiTokenResponse]:
    tokens = await ApiTokenService(session).list_tokens(user_id=user_id)
    return [ApiTokenResponse.model_validate(token) for token in tokens]


@router.post(
    "",
    response_model=ApiTokenCreated,
    status_code=201,
    summary="Create an API token",
    description="Answers with the token once; only its hash is kept. For cookie sessions only.",
)
async def create_token(
    data: ApiTokenCreate,
    response: Response,
    user_id: int = Depends(require_fresh_step_up),
    session: AsyncSession = Depends(get_session),
) -> ApiTokenCreated:
    token, raw = await ApiTokenService(session).create_token(
        user_id=user_id, label=data.label, mfa_verified_at=mfa_verified_at()
    )
    # The token is in the body: no cache may keep it.
    response.headers["Cache-Control"] = "no-store"
    return ApiTokenCreated(
        id=token.id,
        label=token.label,
        created_at=token.created_at,
        last_used_at=token.last_used_at,
        is_active=token.is_active,
        token=raw,
    )


@router.delete(
    "/{token_id}",
    status_code=204,
    summary="Revoke an API token",
    description=(
        "The token stops working at once. Another member's token, or one that does "
        "not exist, answers 404; revoking a revoked token changes nothing. For cookie "
        "sessions only."
    ),
)
async def revoke_token(
    token_id: Annotated[int, Path(ge=1, le=MAX_ROW_ID)],
    user_id: int = Depends(require_fresh_step_up),
    session: AsyncSession = Depends(get_session),
) -> None:
    token = await ApiTokenService(session).revoke_token(
        token_id=token_id, user_id=user_id, mfa_verified_at=mfa_verified_at()
    )
    if token is None:
        raise NotFoundError("No such API token.", message_key="errors.api_token.not_found")
