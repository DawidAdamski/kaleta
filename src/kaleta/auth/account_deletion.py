# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings → Household → "Delete my account": the owner's GDPR path.

Behind ``/api/v1/account``. :func:`deletion_overview` says whether to offer the
button at all — only the account's active owner gets one — and whom to list as
losing access; :func:`delete_signed_in_account` checks the data passphrase
behind ``secret_guard``, removes every member's identity, the schema and the
registry rows, and forgets every member's unlocked key. Signing the browser
out is the route's last step.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from kaleta.auth.providers import get_auth_provider
from kaleta.auth.secret_guard import secret_guard
from kaleta.auth.session import SessionTenant, session_tenant
from kaleta.auth.unlock import with_key_service
from kaleta.config import settings
from kaleta.crypto import key_ring, tenant_member_ref
from kaleta.crypto.keyring import SharedUnlocksUnavailableError
from kaleta.db import AsyncSessionFactory
from kaleta.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationError,
)
from kaleta.services.account_deletion_service import (
    AccountDeletion,
    AccountDeletionService,
    AccountMember,
)
from kaleta.services.key_service import KeyService

logger = logging.getLogger(__name__)


class WrongPassphraseError(ValidationError):
    """The data passphrase did not open the key — nothing was deleted.

    Its own type and code so the dialog can say "wrong passphrase" for this
    alone, and not for a ``ValidationError`` the provider raises while removing
    identities (a missing service-role key, say).
    """

    code = "wrong_passphrase"


@dataclass(frozen=True)
class DeletionOverview:
    """Whether this session may delete its account, and who would lose access."""

    allowed: bool
    members: list[AccountMember]


async def deletion_overview() -> DeletionOverview:
    """Owner-only: anyone else sees no button.

    Nor does anyone with encryption off: the deletion is proved by the data
    passphrase, and without a key block there is none to type.
    """
    tenant = session_tenant()
    if tenant is None or not settings.encryption_enabled:
        return DeletionOverview(allowed=False, members=[])
    async with AsyncSessionFactory.public() as public:
        service = AccountDeletionService(public, get_auth_provider())
        if not await service.is_owner(tenant.tenant_id, tenant.auth_subject):
            return DeletionOverview(allowed=False, members=[])
        return DeletionOverview(allowed=True, members=await service.members(tenant.tenant_id))


def _signed_in() -> SessionTenant:
    tenant = session_tenant()
    if tenant is None:
        msg = "Sign in first."
        raise UnauthorizedError(msg)
    return tenant


def _not_the_owner() -> ForbiddenError:
    msg = "Only the account's owner can delete it."
    return ForbiddenError(msg, message_key="errors.household.only_owner")


async def delete_signed_in_account(passphrase: str) -> AccountDeletion:
    """Delete the signed-in owner's account, once ``passphrase`` proves it is them.

    A session that is not the owner's raises ``ForbiddenError`` before the
    passphrase is looked at, so it costs no try. The passphrase goes through
    ``secret_guard``: a wrong one raises ``WrongPassphraseError`` and counts,
    the one that uses up the tries answers 429; no key block (``NotFoundError``)
    or a household being re-keyed (``ConflictError``) give the try back.
    Nothing is touched before the passphrase opened the key.
    """
    tenant = _signed_in()
    async with AsyncSessionFactory.public() as public:
        service = AccountDeletionService(public, get_auth_provider())
        if not await service.is_owner(tenant.tenant_id, tenant.auth_subject):
            raise _not_the_owner()

    async def _opens() -> bool:
        async def _prove(keys: KeyService) -> None:
            await keys.open(passphrase)

        try:
            await with_key_service(_prove)
        except ValidationError:
            return False
        return True

    if not await secret_guard.attempt(
        secret_guard.session_key(), _opens, free=(NotFoundError, ConflictError)
    ):
        msg = "That passphrase does not unlock your data."
        raise WrongPassphraseError(msg, message_key="unlock.wrong_passphrase", field="passphrase")
    async with AsyncSessionFactory.public() as public:
        service = AccountDeletionService(public, get_auth_provider())
        # Again: the owner may have handed the household over meanwhile.
        if not await service.is_owner(tenant.tenant_id, tenant.auth_subject):
            raise _not_the_owner()
        members = await service.members(tenant.tenant_id)
        deleted = await service.delete(tenant.tenant_id)
    _forget_members(tenant.tenant_id, members)
    logger.info(
        "Account %s deleted by its owner (%d identities)",
        deleted.tenant_id,
        deleted.identities_removed,
    )
    return deleted


def _forget_members(tenant_id: int, members: list[AccountMember]) -> None:
    """Drop every member's unlocks, as far as the shared store lets us.

    The account is gone already: a store that is down must not turn that into
    an error, nor keep this browser from being signed out. An unlock it leaves
    on another replica opens nothing, since the schema and the key are gone.
    """
    for member in members:
        if member.user_id is None:
            continue
        try:
            key_ring.lock_member(tenant_member_ref(tenant_id, member.user_id))
        except SharedUnlocksUnavailableError:
            logger.warning(
                "Account %s deleted, but a member's unlocks could not be dropped everywhere",
                tenant_id,
            )
