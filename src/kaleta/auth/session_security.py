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

from kaleta.auth.login_rate_limit import RATE_LIMITER_BACKEND_ERRORS, WindowQuota, default_store
from kaleta.auth.revocation_cache import revocation_cache
from kaleta.auth.secret_guard import secret_guard
from kaleta.auth.session import sign_out_request
from kaleta.auth.unlock import is_login_password, lock_member_everywhere, with_key_service
from kaleta.config import settings
from kaleta.exceptions import (
    AttemptCounterUnavailableError,
    ConflictError,
    NotFoundError,
    TooManyAttemptsError,
    UnauthorizedError,
    ValidationError,
)
from kaleta.services.auth_service import AuthService
from kaleta.services.key_service import KeyService

#: Refusals that mean a secret was checked and was not the right one. A new
#: passphrase that is too short checks nothing, so it does not count.
_WRONG_SECRET = frozenset({"wrong_passphrase", "passphrase_is_login_password"})
#: Refusals that come before any secret is checked: no key block set up yet, a
#: household being re-keyed, a session that ended meanwhile; and the change
#: quota's own refusals, which come after a right current passphrase.
_FREE = (
    NotFoundError,
    ConflictError,
    UnauthorizedError,
    TooManyAttemptsError,
    AttemptCounterUnavailableError,
)

#: Passphrase changes that reach the login-password check, per member and hour.
PASSPHRASE_CHANGES_PER_HOUR = 3
_CHANGE_WINDOW_SECONDS = 60 * 60
#: A right current passphrase clears ``secret_guard``, and a new passphrase that
#: is not the login password is a change that succeeds: without this quota a
#: session that knows the passphrase could test login-password guesses without
#: end. Nothing gives a place back, a success included.
passphrase_change_quota = WindowQuota(
    limit=PASSPHRASE_CHANGES_PER_HOUR,
    window_seconds=_CHANGE_WINDOW_SECONDS,
    store=default_store("passphrase_change"),
)


async def _quota_then_is_login_password(passphrase: str) -> bool:
    """Take a place of the change quota, then ask whether ``passphrase`` is the password.

    Fails closed: a quota that cannot be counted checks no password.
    """
    key = secret_guard.session_key()
    try:
        allowed = passphrase_change_quota.take(key)
    except RATE_LIMITER_BACKEND_ERRORS as exc:
        raise AttemptCounterUnavailableError(
            "Passphrase changes cannot be counted right now. Try again shortly.",
            message_key="errors.session.attempts_unavailable",
        ) from exc
    if not allowed:
        # The window runs from the first change; its end is not kept, so this
        # names the longest wait.
        raise TooManyAttemptsError(_CHANGE_WINDOW_SECONDS)
    return await is_login_password(passphrase)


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
        """Behind ``secret_guard``: a wrong current passphrase costs a try, and so does
        a new one that is the login password, since checking it tries a password.

        Past a right current passphrase, every change takes a place of
        ``passphrase_change_quota`` (three an hour), which no success gives back:
        the guard alone would let a member who knows the passphrase test login
        passwords for as long as each guess is a wrong one.
        """

        async def _change(service: KeyService) -> None:
            await service.change_passphrase(
                current, new, is_login_password=_quota_then_is_login_password
            )

        # Decided before the attempt: neither checks a secret.
        _require_encryption()
        KeyService.validate_passphrase(new)
        await _guarded(lambda: with_key_service(_change))

    @staticmethod
    async def new_recovery_code(passphrase: str) -> str:
        """Behind ``secret_guard``: a wrong passphrase counts."""

        async def _regenerate(service: KeyService) -> str:
            return await service.regenerate_recovery_code(passphrase)

        _require_encryption()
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


def _require_encryption() -> None:
    """With encryption off there is no passphrase to change, whatever key block is left."""
    if not settings.encryption_enabled:
        raise NotFoundError(
            "No data passphrase is set up.", message_key="errors.key.no_passphrase_set_up"
        )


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
