# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings → Security for the browser session in front of the API.

The rules are in the services (``KeyService``, ``AuthService``); this module
hands them what only the session knows — whose key block — and does what only
the session can: count wrong secrets, lock, forget, sign out. Whether a fresh
step-up is needed is the route's dependency (``require_fresh_step_up``).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from kaleta.auth.revocation_cache import revocation_cache
from kaleta.auth.secret_guard import secret_guard
from kaleta.auth.session import sign_out_request
from kaleta.auth.unlock import is_login_password, lock_member_everywhere, with_key_service
from kaleta.config import settings
from kaleta.exceptions import ConflictError, NotFoundError, UnauthorizedError, ValidationError
from kaleta.services.auth_service import AuthService
from kaleta.services.key_service import KeyService

#: Refusals that mean a secret was checked and was not the right one. A new
#: passphrase that is too short checks nothing, so it does not count.
_WRONG_SECRET = frozenset({"wrong_passphrase", "passphrase_is_login_password"})
#: Refusals that come before any secret is checked: no key block set up yet, a
#: household being re-keyed, a session that ended meanwhile.
_FREE = (NotFoundError, ConflictError, UnauthorizedError)

if TYPE_CHECKING:
    from fastapi import Request
    from sqlalchemy.ext.asyncio import AsyncSession


class SessionSecurity:
    """The signed-in member's passphrase and sessions, as this browser may change them."""

    @staticmethod
    async def has_recovery() -> bool:
        """Whether a recovery code opens the member's key; ``False`` with encryption off."""
        if not settings.encryption_enabled:
            return False

        async def _has(service: KeyService) -> bool:
            return await service.has_recovery()

        return await with_key_service(_has)

    @staticmethod
    async def change_passphrase(current: str, new: str) -> None:
        """Behind ``secret_guard``: a wrong current passphrase counts, and so does a
        new one that is the login password, since checking it tries a password."""

        async def _change(service: KeyService) -> None:
            await service.change_passphrase(current, new, is_login_password=is_login_password)

        # Decided before the attempt: a too-short passphrase checks no secret.
        KeyService.validate_passphrase(new)
        await _guarded(lambda: with_key_service(_change))

    @staticmethod
    async def new_recovery_code(passphrase: str) -> str:
        """Behind ``secret_guard``: a wrong passphrase counts."""

        async def _regenerate(service: KeyService) -> str:
            return await service.regenerate_recovery_code(passphrase)

        return await _guarded(lambda: with_key_service(_regenerate))

    @staticmethod
    async def sign_out_everywhere(request: Request, session: AsyncSession, user_id: int) -> None:
        """Revoke every session of the member, this one included.

        The route has made sure of a fresh step-up (``require_fresh_step_up``).

        The watermark goes to the database first; then this process reads it
        back into its cache, so that its other sessions are refused on their
        next request rather than a minute later. Every unlock of the member, on
        every worker, is dropped at once: a bearer token could otherwise keep
        riding on one of them. Last, this browser is signed out.
        """
        await AuthService(session).revoke_sessions(user_id)
        revocation_cache.forget(user_id)
        await revocation_cache.valid_from(user_id)
        lock_member_everywhere()
        await sign_out_request(request)


async def _guarded[T](step: Callable[[], Awaitable[T]]) -> T:
    """Run ``step``, which checks a secret, as one ``secret_guard.attempt``.

    A wrong secret is a failed attempt, and its refusal is raised once the
    attempt is counted (the try that uses up the last one raises 429 instead).
    An error that checked no secret (``_FREE``) gives the try back; any other
    keeps it counted, the safe side. What must cost no try and can be told
    without the secret, such as a too-short new passphrase, is decided before.
    """
    outcome: list[T] = []
    refusal: list[ValidationError] = []

    async def _proof() -> bool:
        try:
            outcome.append(await step())
        except ValidationError as exc:
            if exc.code not in _WRONG_SECRET:
                raise
            refusal.append(exc)
            return False
        return True

    if not await secret_guard.attempt(secret_guard.session_key(), _proof, free=_FREE):
        raise refusal[0]
    return outcome[0]
