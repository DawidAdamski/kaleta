# SPDX-License-Identifier: AGPL-3.0-or-later
"""One attempt limit for every route that takes a secret.

A password, a second-factor code, a data passphrase or a recovery code typed
into a signed-in session is still a guess an attacker with a stolen cookie
could repeat. Every route that checks one goes through
``SecretGuard.attempt(key, proof)``:

1. a locked key answers 429 with the seconds left;
2. the try is *reserved* before the secret is looked at: one atomic increment
   of the count (Redis ``INCR``). A reservation over the limit answers 429 and
   the secret is never evaluated, so parallel requests, on one worker or on
   many replicas, get at most ``max_failures`` secrets checked per window;
3. the proof runs. Right: the count and any lock are cleared. Wrong: the try
   stays counted, and the one that reaches the limit locks the key and
   answers 429.

An outcome that must cost nothing (the factor turned off, a secret this
install cannot decrypt) is decided before ``attempt``, or raised from the
proof as one of the ``free`` exception types, which gives the reservation back.

The counter is keyed by ``tenant_member_ref`` (``tenant:<id>:user:<n>``): a
user id is unique only within its family, so two families' members never
share a count. A counter store that cannot be read *or written* fails closed:
no secret is evaluated and the route answers 503, because "I could not count"
must not become "unlimited tries".

The guard does not see the secret and does not log it; a route must not put
it in a message either.
"""

from __future__ import annotations

import logging
import time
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


def _unavailable(exc: BaseException) -> AttemptCounterUnavailableError:
    logger.warning("The attempt counter is unreachable: %s", type(exc).__name__)
    return AttemptCounterUnavailableError(
        _UNAVAILABLE, message_key="errors.session.attempts_unavailable"
    )


@dataclass(frozen=True)
class SecretGuard:
    """Counts tries at a secret per member on one ``LoginRateLimiter``'s store and limits."""

    limiter: LoginRateLimiter

    @staticmethod
    def session_key() -> str:
        """The counter of the member signed in to this browser session."""
        ref = session_member_ref()
        if ref is None:
            raise UnauthorizedError("Authentication required")
        return ref

    async def attempt(
        self,
        key: str,
        proof: Callable[[], Awaitable[bool]],
        *,
        free: tuple[type[BaseException], ...] = (),
    ) -> bool:
        """Reserve a try, run ``proof``, and say whether the secret was right.

        Raises ``TooManyAttemptsError`` (429) instead of running ``proof`` while
        the key is locked or its tries are used up, and on the wrong try that
        uses up the last one; ``AttemptCounterUnavailableError`` (503) when the
        store cannot be read or written. An exception of a ``free`` type from
        ``proof`` gives the try back and propagates; any other keeps it counted.
        """
        count = self._reserve(key)
        try:
            passed = await proof()
        except free:
            self._take_back(key)
            raise
        if passed:
            self._clear(key)
            return True
        if count >= self.limiter.max_failures:
            self._lock(key)
        return False

    def _reserve(self, key: str) -> int:
        now = time.time()
        store = self.limiter.store
        try:
            locked_until = store.locked_until(key)
            if now < locked_until:
                raise TooManyAttemptsError(max(1, int(locked_until - now)))
            count = store.add_failure(key, window_seconds=self.limiter.window_seconds, now=now)
        except RATE_LIMITER_BACKEND_ERRORS as exc:
            raise _unavailable(exc) from exc
        if count > self.limiter.max_failures:
            # Used up by tries running alongside this one: lock, if none did yet.
            self._lock(key)
        return count

    def _lock(self, key: str) -> None:
        """Lock ``key`` for the window and answer 429. The count expires on its own."""
        now = time.time()
        until = now + self.limiter.window_seconds
        try:
            if self.limiter.store.locked_until(key) <= now:
                self.limiter.store.lock(key, until=until, now=now)
            seconds = max(1, int(self.limiter.store.locked_until(key) - now))
        except RATE_LIMITER_BACKEND_ERRORS as exc:
            raise _unavailable(exc) from exc
        raise TooManyAttemptsError(seconds)

    def _take_back(self, key: str) -> None:
        try:
            self.limiter.store.take_back(key)
        except RATE_LIMITER_BACKEND_ERRORS as exc:
            # The try stays counted: the safe side.
            logger.warning("A reserved try could not be given back: %s", type(exc).__name__)

    def _clear(self, key: str) -> None:
        """Forget the count after a right secret.

        Cleanup, not a gate: a store that is down now must not undo a step
        that already passed.
        """
        try:
            self.limiter.clear(key)
        except RATE_LIMITER_BACKEND_ERRORS as exc:
            logger.warning("The attempt counter could not be cleared: %s", type(exc).__name__)


#: Passphrases, recovery codes and passwords typed into a signed-in session.
#: Its own store, so that a run of wrong passphrases does not lock the code prompt.
secret_guard = SecretGuard(LoginRateLimiter(store=default_store("secret")))

#: Second-factor codes given for a step-up: the limiter of the login's code prompt.
step_up_guard = SecretGuard(mfa_rate_limiter)
