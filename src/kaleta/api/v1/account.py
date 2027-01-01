# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings → Household → "Delete my account": the owner's GDPR path.

Both routes take a browser session only: a bearer token cannot delete the
account (``get_browser_user_id`` refuses it with 401), and the write carries
the session's CSRF token like every cookie write.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_browser_user_id, get_session, require_fresh_step_up
from kaleta.auth.account_deletion import delete_signed_in_account, deletion_overview
from kaleta.auth.session import sign_out_request
from kaleta.schemas.account_deletion import (
    AccountDeleteRequest,
    AccountDeletionMember,
    AccountDeletionResponse,
)

router = APIRouter(prefix="/account", tags=["Account"])


@router.get(
    "/deletion",
    response_model=AccountDeletionResponse,
    summary="Whether I may delete the account",
    description=(
        "Only the account's active owner may; for them, everyone who loses access with it. "
        "For cookie sessions only: a bearer token is refused with 401."
    ),
)
async def deletion(
    _user_id: int = Depends(get_browser_user_id),
    _session: AsyncSession = Depends(get_session),
) -> AccountDeletionResponse:
    overview = await deletion_overview()
    return AccountDeletionResponse(
        allowed=overview.allowed,
        members=[AccountDeletionMember(email=m.email, role=m.role) for m in overview.members],
    )


@router.post(
    "/delete",
    status_code=204,
    summary="Delete the account",
    description=(
        "Deletes the account's data and every member's sign-in, for good, once the owner's "
        "data passphrase opens the key. A wrong one answers 422 `wrong_passphrase`; too many "
        "wrong ones answer 429. Anyone but the owner is refused with 403. With two-factor on "
        "it needs a code given within the step-up window (`POST /session/step-up`); without "
        "one it answers 403 `step_up_required`. On success this "
        "browser's session ends and the answer sets a cookie for a new session id. "
        "For cookie sessions only: a bearer token is refused with 401."
    ),
)
async def delete(
    data: AccountDeleteRequest,
    request: Request,
    _user_id: int = Depends(require_fresh_step_up),
    session: AsyncSession = Depends(get_session),
) -> None:
    # The step-up check read the family's schema on this session: its transaction
    # would hold a lock the schema's drop waits for, for ever.
    await session.close()
    await delete_signed_in_account(data.passphrase.get_secret_value())
    await sign_out_request(request)
