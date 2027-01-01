# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings' two-factor card: set up, confirm, abandon, new recovery codes, turn off.

For a browser session only, with its CSRF token: a bearer token is refused with
401, so a leaked token cannot remove the factor that guards the login. Whether
the factor is local or hosted is :func:`kaleta.auth.two_factor.two_factor_for`'s
choice, never a branch here. Secrets the server hands out (the setup key,
recovery codes) come back once and are never cached.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import (
    get_browser_user_id,
    get_current_user_id,
    get_session,
    require_fresh_step_up,
)
from kaleta.auth.session import keep_session_after_revocation, mark_mfa_verified, mfa_verified_at
from kaleta.auth.two_factor import two_factor_for
from kaleta.schemas.two_factor import (
    MfaCodeBody,
    MfaDisableBody,
    MfaEnrolmentBody,
    MfaEnrolmentResponse,
    RecoveryCodesResponse,
)

router = APIRouter(prefix="/auth/mfa", tags=["Auth"])

_COOKIE_ONLY = (
    "A factor written under another secret key answers 409 `mfa_unreadable`. "
    "For cookie sessions only: a bearer token is refused with 401."
)


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@router.post(
    "/enrolment",
    response_model=MfaEnrolmentResponse,
    status_code=201,
    summary="Start setting up two-factor authentication",
    description=(
        "Mints a factor that guards nothing until a code confirms it, and answers with "
        "its key and QR code, once. A setup that was started and not confirmed is "
        "replaced. Where the factor is hosted the login password is required; a wrong "
        "one answers 422 `mfa_password_wrong`. Already on answers 409. Wrong passwords "
        "lock the prompt (429 `too_many_attempts`). " + _COOKIE_ONLY
    ),
)
async def begin_enrolment(
    data: MfaEnrolmentBody,
    response: Response,
    user_id: int = Depends(get_browser_user_id),
    _user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> MfaEnrolmentResponse:
    _no_store(response)
    enrolment = await two_factor_for(session).begin(
        user_id, password=data.password.get_secret_value() if data.password else None
    )
    return MfaEnrolmentResponse(secret=enrolment.secret, uri=enrolment.uri, qr_svg=enrolment.qr_svg)


@router.delete(
    "/enrolment",
    status_code=204,
    summary="Abandon a two-factor setup",
    description=(
        "Drops a factor that was started and not confirmed; nothing to drop is not an "
        "error. A confirmed factor is left alone. " + _COOKIE_ONLY
    ),
)
async def abandon_enrolment(
    user_id: int = Depends(get_browser_user_id),
    _user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    await two_factor_for(session).abandon(user_id)


@router.post(
    "/enrolment/confirm",
    response_model=RecoveryCodesResponse,
    summary="Turn two-factor authentication on",
    description=(
        "Checks a code from the authenticator app against the factor being set up and "
        "turns it on. Answers with ten recovery codes, once. Every other session of the "
        "member is signed out; this one stays signed in and counts as freshly stepped up. "
        "A wrong code answers 422 `mfa_code_wrong`, and wrong codes lock the prompt (429); "
        "a setup that is gone answers 409. " + _COOKIE_ONLY
    ),
)
async def confirm_enrolment(
    data: MfaCodeBody,
    response: Response,
    user_id: int = Depends(get_browser_user_id),
    _user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> RecoveryCodesResponse:
    _no_store(response)
    codes = await two_factor_for(session).confirm(user_id, data.code.get_secret_value())
    keep_session_after_revocation(user_id)
    mark_mfa_verified()
    return RecoveryCodesResponse(codes=codes)


@router.post(
    "/recovery-codes",
    response_model=RecoveryCodesResponse,
    summary="Replace the recovery codes",
    description=(
        "Ten new recovery codes, once; the old set stops working. Needs a fresh step-up "
        "(`POST /session/step-up`), else 403 `step_up_required`. Every other session of the "
        "member is signed out; this one stays. " + _COOKIE_ONLY
    ),
)
async def regenerate_recovery_codes(
    response: Response,
    user_id: int = Depends(require_fresh_step_up),
    session: AsyncSession = Depends(get_session),
) -> RecoveryCodesResponse:
    _no_store(response)
    codes = await two_factor_for(session).regenerate(user_id, verified_at=mfa_verified_at())
    keep_session_after_revocation(user_id)
    return RecoveryCodesResponse(codes=codes)


@router.post(
    "/disable",
    status_code=204,
    summary="Turn two-factor authentication off",
    description=(
        "Needs the login password and a current code (or a recovery code) in the same "
        "request: that pair is the fresh proof. A wrong password and a wrong code give "
        "the same 422 `mfa_disable_failed`; wrong tries lock the prompt (429). Already off "
        "answers 409. Every other session "
        "of the member is signed out; this one stays. " + _COOKIE_ONLY
    ),
)
async def disable(
    data: MfaDisableBody,
    user_id: int = Depends(get_browser_user_id),
    _user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    await two_factor_for(session).disable(
        user_id, password=data.password.get_secret_value(), code=data.code.get_secret_value()
    )
    keep_session_after_revocation(user_id)
