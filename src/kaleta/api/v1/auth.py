# SPDX-License-Identifier: AGPL-3.0-or-later
"""Auth status routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_current_user_id, get_session, is_bearer_request
from kaleta.auth.step_up import StepUp, mfa_factor
from kaleta.schemas.auth import MfaStatusResponse
from kaleta.services.mfa_service import MfaService

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.get(
    "/mfa",
    response_model=MfaStatusResponse,
    summary="Two-factor authentication status",
    description=(
        "Reports whether the authenticated user has a confirmed second factor, whether "
        "a sensitive action would ask for a code now, and who holds the factor. Changing "
        "the factor needs a browser session; a bearer token can read this only."
    ),
)
async def mfa_status(
    user_id: int = Depends(get_current_user_id),
    bearer: bool = Depends(is_bearer_request),
    session: AsyncSession = Depends(get_session),
) -> MfaStatusResponse:
    service = MfaService(session)
    status = await service.status(user_id)
    return MfaStatusResponse(
        enabled=status.enabled,
        enabled_at=status.enabled_at,
        recovery_codes_remaining=status.recovery_codes_remaining,
        reenrolment_required=await service.reenrolment_required(user_id),
        # A token has no session in which a code could have been given.
        step_up_due=status.enabled if bearer else await StepUp(session, user_id).due(),
        factor=mfa_factor(),
    )
