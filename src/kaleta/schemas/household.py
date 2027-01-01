# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings → Household over the API: the members, the invitations, the owner's actions."""

from __future__ import annotations

import enum
from datetime import datetime

from pydantic import BaseModel, Field, SecretStr

from kaleta.models.tenant import TenantMemberStatus, TenantRole

__all__ = [
    "ApproveMemberRequest",
    "DisplayNameUpdate",
    "HouseholdAction",
    "HouseholdInvitationResponse",
    "HouseholdMemberResponse",
    "HouseholdResponse",
    "InvitationCancel",
    "InvitationCreate",
    "InvitationCreated",
]

#: Long enough for any address; ``HouseholdService.invite`` judges the shape.
EMAIL_MAX = 320
#: Passphrases are checked by the key service; this only bounds the body.
PASSPHRASE_MAX = 1024
#: The service trims and refuses above ``DISPLAY_NAME_MAX``; this bounds the body.
DISPLAY_NAME_INPUT_MAX = 500


class HouseholdAction(enum.StrEnum):
    """What the signed-in member may do to one member, decided by the server."""

    APPROVE = "approve"
    DECLINE = "decline"
    MAKE_OWNER = "make_owner"
    REMOVE = "remove"


class HouseholdMemberResponse(BaseModel):
    member_id: int
    email: str
    display_name: str
    role: TenantRole
    status: TenantMemberStatus
    joined_at: datetime | None
    fingerprint: str | None = Field(
        description="Of the member's public key; null before they set a data passphrase"
    )
    has_keys: bool = Field(description="A keypair is set up, which approving seals the key to")
    is_me: bool
    actions: list[HouseholdAction] = Field(
        description="What the signed-in member may do to this member; empty for most"
    )


class HouseholdInvitationResponse(BaseModel):
    email: str
    expires_at: datetime


class HouseholdResponse(BaseModel):
    me_member_id: int
    is_owner: bool
    can_leave: bool = Field(description="False for the owner, who hands the household over first")
    members: list[HouseholdMemberResponse]
    invitations: list[HouseholdInvitationResponse] = Field(
        description="Open invitations; only the owner sees them, everyone else gets []"
    )


class InvitationCreate(BaseModel):
    email: str = Field(max_length=EMAIL_MAX)


class InvitationCancel(BaseModel):
    email: str = Field(max_length=EMAIL_MAX)


class InvitationCreated(BaseModel):
    """A new invitation. The link holds a one-time token and is shown this once."""

    email: str
    link: str
    expires_at: datetime


class ApproveMemberRequest(BaseModel):
    passphrase: SecretStr = Field(
        default=SecretStr(""),
        max_length=PASSPHRASE_MAX,
        description="The owner's data passphrase; ignored with encryption off",
    )
    fingerprint: str | None = Field(
        default=None,
        max_length=200,
        description=(
            "The fingerprint the owner compared; required with encryption on, and the "
            "approval is refused when the member's key no longer has it"
        ),
    )


class DisplayNameUpdate(BaseModel):
    display_name: str = Field(max_length=DISPLAY_NAME_INPUT_MAX)
