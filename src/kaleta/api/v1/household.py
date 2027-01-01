# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings → Household: who shares this family's data, and the owner's part in it.

Every route takes a browser session only: a bearer token cannot invite,
approve, remove or hand over a household (``get_browser_user_id`` refuses it
with 401). Writes carry the session's CSRF token like every cookie write.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_browser_user_id, get_session, require_fresh_step_up
from kaleta.auth.household import (
    approve_member,
    cancel_invitation,
    decline_member,
    hand_over_household,
    household_overview,
    invite_member,
    leave_household,
    remove_member,
    rename_me,
)
from kaleta.auth.session import sign_out_request
from kaleta.config import settings
from kaleta.schemas.household import (
    ApproveMemberRequest,
    DisplayNameUpdate,
    HouseholdInvitationResponse,
    HouseholdMemberResponse,
    HouseholdResponse,
    InvitationCancel,
    InvitationCreate,
    InvitationCreated,
)

router = APIRouter(prefix="/household", tags=["Household"])

_COOKIE_ONLY = "For cookie sessions only: a bearer token is refused with 401."
_OWNER_ONLY = "Only the household's owner may; anyone else is refused with 403."


@router.get(
    "",
    response_model=HouseholdResponse,
    summary="The household",
    description=(
        "The members (role, status, when they joined, their key's fingerprint) with what "
        "the signed-in member may do to each, and, for the owner, the open invitations. "
        + _COOKIE_ONLY
    ),
)
async def household(
    _user_id: int = Depends(get_browser_user_id),
    _session: AsyncSession = Depends(get_session),
) -> HouseholdResponse:
    overview = await household_overview()
    return HouseholdResponse(
        me_member_id=overview.me_id,
        is_owner=overview.is_owner,
        can_leave=overview.can_leave,
        members=[
            HouseholdMemberResponse(
                member_id=m.member_id,
                email=m.email,
                display_name=m.display_name,
                role=m.role,
                status=m.status,
                joined_at=m.joined_at,
                fingerprint=m.fingerprint,
                has_keys=m.has_keys,
                is_me=m.member_id == overview.me_id,
                actions=overview.actions.get(m.member_id, []),
            )
            for m in overview.members
        ],
        invitations=[
            HouseholdInvitationResponse(email=i.email, expires_at=i.expires_at)
            for i in overview.invitations
        ],
    )


@router.post(
    "/invitations",
    status_code=201,
    response_model=InvitationCreated,
    summary="Invite someone",
    description=(
        "A link for the address to join as a member, valid for 72 hours; an earlier open "
        "invitation to the same address stops working. The link carries a one-time token: "
        "it is returned this once, never stored, and the answer is not cached. " + _OWNER_ONLY
    ),
)
async def invite(
    data: InvitationCreate,
    request: Request,
    response: Response,
    _user_id: int = Depends(get_browser_user_id),
    _session: AsyncSession = Depends(get_session),
) -> InvitationCreated:
    invitation = await invite_member(data.email)
    response.headers["Cache-Control"] = "no-store"
    base_url = settings.public_url or str(request.base_url)
    return InvitationCreated(
        email=invitation.email,
        link=invitation.link(base_url),
        expires_at=invitation.expires_at,
    )


@router.post(
    "/invitations/cancel",
    status_code=204,
    summary="Cancel an invitation",
    description=(
        "The open invitation to this address stops working. Nothing happens when there "
        "is none. The address goes in the body, so that it stays out of access logs. " + _OWNER_ONLY
    ),
)
async def cancel(
    data: InvitationCancel,
    _user_id: int = Depends(get_browser_user_id),
    _session: AsyncSession = Depends(get_session),
) -> None:
    await cancel_invitation(data.email)


@router.post(
    "/members/{member_id}/approve",
    status_code=204,
    summary="Approve a waiting member",
    description=(
        "Seals the household's key to the member's keypair. With encryption on it takes "
        "the owner's data passphrase (a wrong one answers 422 `wrong_passphrase`) and the "
        "fingerprint the owner compared; a key that changed since answers 409. " + _OWNER_ONLY
    ),
)
async def approve(
    member_id: int,
    data: ApproveMemberRequest,
    _user_id: int = Depends(get_browser_user_id),
    _session: AsyncSession = Depends(get_session),
) -> None:
    await approve_member(member_id, data.passphrase.get_secret_value(), data.fingerprint)


@router.post(
    "/members/{member_id}/decline",
    status_code=204,
    summary="Turn a waiting member away",
    description=("Their membership goes, and a login the invitation made for them. " + _OWNER_ONLY),
)
async def decline(
    member_id: int,
    _user_id: int = Depends(get_browser_user_id),
    _session: AsyncSession = Depends(get_session),
) -> None:
    await decline_member(member_id)


@router.delete(
    "/members/{member_id}",
    status_code=204,
    summary="Remove a member",
    description=(
        "Signs the member out everywhere and revokes their API tokens. With encryption on "
        "and `rekey` (the default) the household moves to a new key inside the request, "
        "which may take a while. " + _OWNER_ONLY
    ),
)
async def remove(
    member_id: int,
    rekey: bool = Query(default=True),
    _user_id: int = Depends(get_browser_user_id),
    _session: AsyncSession = Depends(get_session),
) -> None:
    await remove_member(member_id, rekey=rekey)


@router.post(
    "/members/{member_id}/owner",
    status_code=204,
    summary="Hand the household over",
    description=(
        "The member becomes the owner and the caller a member. With two-factor on it needs "
        "a code given within the step-up window (`POST /session/step-up`); without one it "
        "answers 403 `step_up_required`. " + _OWNER_ONLY
    ),
)
async def hand_over(
    member_id: int,
    _user_id: int = Depends(require_fresh_step_up),
    _session: AsyncSession = Depends(get_session),
) -> None:
    await hand_over_household(member_id)


@router.put(
    "/me",
    status_code=204,
    summary="Change your display name",
    description="What the household sees the signed-in member as. " + _COOKIE_ONLY,
)
async def rename(
    data: DisplayNameUpdate,
    _user_id: int = Depends(get_browser_user_id),
    _session: AsyncSession = Depends(get_session),
) -> None:
    await rename_me(data.display_name)


@router.post(
    "/leave",
    status_code=204,
    summary="Leave the household",
    description=(
        "Re-keys the household behind the caller, ends this browser's session and answers "
        "with a cookie for a new session id. The owner hands the household over first "
        "(409). " + _COOKIE_ONLY
    ),
)
async def leave(
    request: Request,
    _user_id: int = Depends(get_browser_user_id),
    _session: AsyncSession = Depends(get_session),
) -> None:
    await leave_household()
    await sign_out_request(request)
