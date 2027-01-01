# SPDX-License-Identifier: AGPL-3.0-or-later
"""One attempt limit for every route that takes a secret.

A password, a second-factor code, a data passphrase or a recovery code typed
into a signed-in session is still a guess an attacker with a stolen cookie
could repeat. Every route that checks one goes through a ``SecretGuard``:

* ``check`` first: a locked prompt answers 429 with the seconds left, before
  the secret is looked at;
* ``fail`` after a wrong secret: it counts, and the try that locks answers 429;
* ``succeed`` after a right one: the count is cleared.

The counter is keyed by ``tenant_member_ref`` (``tenant:<id>:user:<n>``): a
user id is unique only within its family, so two families' members never
share a count. A counter store that cannot be reached fails closed: nothing
is checked and the route answers 503, because "I could not count" must not
become "unlimited tries".

The guard does not see the secret and does not log it; a route must not put
it in a message either.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from kaleta.auth.login_rate_limit import (
    RATE_LIMITER_BACKEND_ERRORS,
    LoginRateLimiter,
    default_store,
    mfa_rate_limiter,
)
from kaleta.auth.session import session_member_ref
from kaleta.exceptions import (
    AttemptCounterUnavailableError,
    TooManyAttemptsError,
    UnauthorizedError,
)

logger = logging.getLogger(__name__)

_UNAVAILABLE = "Wrong tries cannot be counted right now. Try again shortly."


@dataclass(frozen=True)
class SecretGuard:
    """Counts wrong secrets per member on one ``LoginRateLimiter``."""

    limiter: LoginRateLimiter

    @staticmethod
    def session_key() -> str:
        """The counter of the member signed in to this browser session."""
        ref = session_member_ref()
        if ref is None:
            raise UnauthorizedError("Authentication required")
        return ref

    def check(self, key: str) -> None:
        """Refuse while ``key`` is locked, or while the count cannot be read."""
        try:
            locked = self.limiter.is_locked(key)
            seconds = self.limiter.remaining_lock_seconds(key) if locked else 0
        except RATE_LIMITER_BACKEND_ERRORS as exc:
            logger.warning("The attempt counter is unreachable: %s", type(exc).__name__)
            raise AttemptCounterUnavailableError(
                _UNAVAILABLE, message_key="errors.session.attempts_unavailable"
            ) from exc
        if locked:
            raise TooManyAttemptsError(max(1, seconds))

    def fail(self, key: str) -> None:
        """Count one wrong secret; the try that locks ``key`` raises ``TooManyAttemptsError``.

        The caller raises its own "wrong secret" error after this returns.
        """
        try:
            locked = self.limiter.record_failure(key)
            seconds = self.limiter.remaining_lock_seconds(key) if locked else 0
        except RATE_LIMITER_BACKEND_ERRORS as exc:
            logger.warning("The attempt counter is unreachable: %s", type(exc).__name__)
            raise AttemptCounterUnavailableError(
                _UNAVAILABLE, message_key="errors.session.attempts_unavailable"
            ) from exc
        if locked:
            raise TooManyAttemptsError(max(1, seconds))

    def succeed(self, key: str) -> None:
        """Forget the count after a right secret.

        Cleanup, not a gate: a store that is down now must not undo a step
        that already passed.
        """
        try:
            self.limiter.clear(key)
        except RATE_LIMITER_BACKEND_ERRORS as exc:
            logger.warning("The attempt counter could not be cleared: %s", type(exc).__name__)

    async def attempt(self, key: str, proof: Callable[[], Awaitable[bool]]) -> bool:
        """``check``, run ``proof``, then ``succeed`` or ``fail``; whether it was right."""
        self.check(key)
        if await proof():
            self.succeed(key)
            return True
        self.fail(key)
        return False


#: Passphrases, recovery codes and passwords typed into a signed-in session.
#: Its own store, so that a run of wrong passphrases does not lock the code prompt.
secret_guard = SecretGuard(LoginRateLimiter(store=default_store("secret")))

#: Second-factor codes given for a step-up: the limiter of the login's code prompt.
step_up_guard = SecretGuard(mfa_rate_limiter)
