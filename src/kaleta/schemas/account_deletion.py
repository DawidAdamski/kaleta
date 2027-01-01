# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings → Household → "Delete my account" over the API."""

from __future__ import annotations

from pydantic import BaseModel, Field, SecretStr

from kaleta.models.tenant import TenantRole

__all__ = ["AccountDeleteRequest", "AccountDeletionMember", "AccountDeletionResponse"]

#: Passphrases are checked by the key service; this only bounds the body.
PASSPHRASE_MAX = 1024


class AccountDeletionMember(BaseModel):
    email: str
    role: TenantRole


class AccountDeletionResponse(BaseModel):
    allowed: bool = Field(description="Only the account's active owner may delete it")
    members: list[AccountDeletionMember] = Field(
        description="Who loses access with the account, owner first; empty when not allowed"
    )


class AccountDeleteRequest(BaseModel):
    passphrase: SecretStr = Field(
        min_length=1, max_length=PASSPHRASE_MAX, description="The owner's data passphrase"
    )
