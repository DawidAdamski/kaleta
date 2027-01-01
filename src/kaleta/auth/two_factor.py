# SPDX-License-Identifier: AGPL-3.0-or-later
"""Two-factor management for the signed-in member, behind one factory.

Locally ``MfaService`` holds the factor; hosted (``KALETA_AUTH_BACKEND=supabase``)
``HostedMfaService`` asks Supabase Auth, which needs the login password again for
every act that changes the factor: Kaleta keeps no provider session to do it with.
:func:`two_factor_for` picks one of the two, so a route never branches on the
provider (:func:`kaleta.auth.step_up.mfa_factor` decides, as it does for the
step-up); :attr:`TwoFactor.factor` tells the page which dialogs ask for the password.

A hosted setup is two requests (the QR code, then the code that confirms it), and
the provider's answer to the first carries an ``aal1`` token the second needs. Like
the login's code prompt (:class:`kaleta.auth.session.HostedMfaChallenges`), the
enrolment waits in this process's memory and the session keeps only a random
reference to it: the token never reaches the session store or the database.
"""

from __future__ import annotations

import logging
import secrets
import time
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from nicegui import app

from kaleta.auth.providers import get_auth_provider
from kaleta.auth.secret_guard import SecretGuard, secret_guard, step_up_guard
from kaleta.auth.session import SESSION_MFA_VERIFIED_AT, session_tenant
from kaleta.auth.step_up import mfa_factor
from kaleta.exceptions import ConflictError, ExternalServiceError, KaletaError, ValidationError
from kaleta.services.hosted_mfa_service import HostedEnrolment, HostedMfaService
from kaleta.services.mfa_service import MfaEnrolment, MfaService, MfaStatus

if TYPE_CHECKING:
    from datetime import datetime

    from sqlalchemy.ext.asyncio import AsyncSession

    from kaleta.schemas.auth import MfaFactor

log = logging.getLogger(__name__)

#: The session's reference to its hosted setup in :data:`hosted_enrolments`.
SESSION_HOSTED_ENROLMENT_REF = "hosted_enrolment_ref"

#: How long a hosted setup waits for its confirming code.
HOSTED_ENROLMENT_TTL_MINUTES = 15

_STALE_SETUP = "Start the two-factor setup before confirming it."
_ALREADY_ON = "Two-factor authentication is already enabled."
_NOT_ON = "Two-factor authentication is not enabled."


class HostedEnrolments:
    """Hosted setups waiting on their confirming code, in this process's memory only.

    Each is kept with the member who started it, so a reference left in a
    browser's storage after a sign-out cannot confirm or drop another member's
    setup. A restart forgets them: confirming then answers that the setup has to
    start again.
    """

    def __init__(self, ttl_seconds: int) -> None:
        self._ttl = ttl_seconds
        self._items: dict[str, tuple[float, int, HostedEnrolment]] = {}

    def put(self, user_id: int, enrolment: HostedEnrolment) -> str:
        self._prune()
        ref = secrets.token_urlsafe(32)
        self._items[ref] = (time.monotonic(), user_id, enrolment)
        return ref

    def get(self, ref: str, user_id: int) -> HostedEnrolment | None:
        self._prune()
        item = self._items.get(ref)
        if item is None or item[1] != user_id:
            return None
        return item[2]

    def drop(self, ref: str) -> None:
        self._items.pop(ref, None)

    def _prune(self) -> None:
        cutoff = time.monotonic() - self._ttl
        for ref in [ref for ref, (born, _, _) in self._items.items() if born < cutoff]:
            del self._items[ref]


hosted_enrolments = HostedEnrolments(HOSTED_ENROLMENT_TTL_MINUTES * 60)


class TwoFactor(ABC):
    """What Settings can do to the member's second factor.

    Every secret typed into these prompts is counted by the guards of
    ``kaleta.auth.secret_guard``, keyed by the member: codes on ``step_up_guard``
    (the login's code prompt shares it), the login password on ``secret_guard``.
    Only a wrong secret counts; a setup gone stale does not.
    """

    factor: MfaFactor

    def __init__(self, service: MfaService) -> None:
        self._service = service

    async def status(self, user_id: int) -> MfaStatus:
        return await self._service.status(user_id)

    async def begin(self, user_id: int, *, password: str | None) -> MfaEnrolment:
        """A new, unconfirmed factor: its secret and QR code."""
        return await self._begin(user_id, password=password)

    async def confirm(self, user_id: int, code: str) -> list[str]:
        """Turn the factor begun by :meth:`begin` on; the ten recovery codes.

        A setup that is gone, or a factor already on, is decided before the guard is
        asked: neither is a wrong code, so neither costs a try.
        """
        if await self._service.is_enabled(user_id):
            raise ConflictError(_ALREADY_ON, message_key="settings.mfa_stale")
        if not await self._pending(user_id):
            raise ConflictError(_STALE_SETUP, message_key="settings.mfa_stale")
        return await _guarded(
            (step_up_guard,), "mfa_code_wrong", lambda: self._confirm(user_id, code)
        )

    @abstractmethod
    async def abandon(self, user_id: int) -> None:
        """Drop a factor that was begun and never confirmed. Nothing to drop is fine."""

    async def disable(self, user_id: int, *, password: str, code: str) -> None:
        """Turn the factor off: the login password and a current (or recovery) code.

        One answer for a wrong password and a wrong code, so a wrong try counts on
        both guards: which half was wrong is not known here either. A factor that is
        already off is decided first and costs no try.
        """
        if not await self._service.is_enabled(user_id):
            raise ConflictError(_NOT_ON, message_key="settings.mfa_stale")
        await _guarded(
            (step_up_guard, secret_guard),
            "mfa_disable_failed",
            lambda: self._disable(user_id, password=password, code=code),
        )
        # The stamp proved the factor that is now gone. Left behind, it would count
        # as a fresh step-up for a factor set up within its ten minutes, which no
        # code of the new factor has proved yet.
        app.storage.user.pop(SESSION_MFA_VERIFIED_AT, None)

    async def regenerate(self, user_id: int, *, verified_at: datetime | None) -> list[str]:
        """Ten new recovery codes in place of the old set; needs a fresh step-up."""
        return await self._service.regenerate_recovery_codes(user_id, mfa_verified_at=verified_at)

    @abstractmethod
    async def _pending(self, user_id: int) -> bool:
        """Whether a setup waits for its confirming code."""

    @abstractmethod
    async def _begin(self, user_id: int, *, password: str | None) -> MfaEnrolment: ...

    @abstractmethod
    async def _confirm(self, user_id: int, code: str) -> list[str]: ...

    @abstractmethod
    async def _disable(self, user_id: int, *, password: str, code: str) -> None: ...


async def _guarded[T](
    guards: tuple[SecretGuard, ...], wrong: str, act: Callable[[], Awaitable[T]]
) -> T:
    """Run ``act`` behind ``guards``: refused while locked, counted when it answers ``wrong``.

    Through ``SecretGuard.attempt`` only, which reserves a try before ``act`` runs.
    ``act`` signals a wrong secret by raising ``ValidationError`` with the code
    ``wrong``; that is turned into the ``False`` the guard counts, then raised again.
    Any other domain error gives the try back: a stale setup, a provider that is
    down. With two guards the outer one counts what the inner one judged; when the
    inner one refuses (locked, or its store is down) the outer try is given back,
    so a locked prompt does not run the other counter up on its own.
    """
    key = SecretGuard.session_key()
    results: list[T] = []
    refusals: list[ValidationError] = []

    async def proof() -> bool:
        try:
            results.append(await act())
        except ValidationError as exc:
            if exc.code != wrong:
                raise
            refusals.append(exc)
            return False
        return True

    async def chained(index: int) -> bool:
        if index == len(guards):
            return await proof()
        return await guards[index].attempt(key, lambda: chained(index + 1), free=(KaletaError,))

    if not await chained(0):
        raise refusals[0]
    return results[0]


class LocalTwoFactor(TwoFactor):
    factor: MfaFactor = "local"

    async def _begin(self, user_id: int, *, password: str | None) -> MfaEnrolment:
        return await self._service.begin_enrolment(user_id)

    async def _pending(self, user_id: int) -> bool:
        return await self._service.enrolment_pending(user_id)

    async def _confirm(self, user_id: int, code: str) -> list[str]:
        return await self._service.confirm_enrolment(user_id, code)

    async def abandon(self, user_id: int) -> None:
        await self._service.abandon_enrolment(user_id)

    async def _disable(self, user_id: int, *, password: str, code: str) -> None:
        await self._service.disable(user_id, password=password, code=code)


class HostedTwoFactor(TwoFactor):
    factor: MfaFactor = "hosted"

    def __init__(self, service: HostedMfaService, email: str) -> None:
        super().__init__(service)
        self._hosted = service
        self._email = email

    async def _begin(self, user_id: int, *, password: str | None) -> MfaEnrolment:
        if not password:
            msg = "Enter your password to set up two-factor authentication."
            raise ValidationError(
                msg, code="password_required", message_key="errors.field.required", field="password"
            )
        if await self._hosted.is_enabled(user_id):
            raise ConflictError(_ALREADY_ON, message_key="settings.mfa_stale")
        # A second setup replaces the first, as a restarted local setup does.
        await self.abandon(user_id)
        enrolment = await _guarded(
            (secret_guard,),
            "mfa_password_wrong",
            lambda: self._hosted.begin_hosted_enrolment(
                user_id, email=self._email, password=password
            ),
        )
        app.storage.user[SESSION_HOSTED_ENROLMENT_REF] = hosted_enrolments.put(user_id, enrolment)
        return enrolment

    async def _pending(self, user_id: int) -> bool:
        ref = self._ref()
        return ref is not None and hosted_enrolments.get(ref, user_id) is not None

    async def _confirm(self, user_id: int, code: str) -> list[str]:
        ref = self._ref()
        enrolment = hosted_enrolments.get(ref, user_id) if ref is not None else None
        if ref is None or enrolment is None:
            raise ConflictError(_STALE_SETUP, message_key="settings.mfa_stale")
        codes = await self._hosted.confirm_hosted_enrolment(user_id, enrolment, code)
        hosted_enrolments.drop(ref)
        app.storage.user.pop(SESSION_HOSTED_ENROLMENT_REF, None)
        return codes

    async def abandon(self, user_id: int) -> None:
        ref = self._ref()
        if ref is None:
            return
        app.storage.user.pop(SESSION_HOSTED_ENROLMENT_REF, None)
        enrolment = hosted_enrolments.get(ref, user_id)
        hosted_enrolments.drop(ref)
        if enrolment is None:
            return
        if await self._hosted.is_enabled(user_id):
            # Confirmed meanwhile: the factor it names now guards the login.
            return
        try:
            await self._hosted.abandon_hosted_enrolment(enrolment)
        except ExternalServiceError as exc:
            # Best effort: an unverified factor at the provider guards nothing.
            log.warning("Could not drop an abandoned setup: %s", type(exc).__name__)

    async def _disable(self, user_id: int, *, password: str, code: str) -> None:
        await self._hosted.disable_hosted(user_id, email=self._email, password=password, code=code)

    @staticmethod
    def _ref() -> str | None:
        ref = app.storage.user.get(SESSION_HOSTED_ENROLMENT_REF)
        return ref if isinstance(ref, str) else None


def two_factor_for(session: AsyncSession) -> TwoFactor:
    """The two-factor backend of this instance, for the member of this request."""
    if mfa_factor() == "local":
        return LocalTwoFactor(MfaService(session))
    tenant = session_tenant()
    return HostedTwoFactor(
        HostedMfaService(session, get_auth_provider()), tenant.email if tenant else ""
    )
