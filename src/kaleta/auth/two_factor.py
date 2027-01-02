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
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING

from nicegui import app

from kaleta.auth.providers import get_auth_provider
from kaleta.auth.secret_guard import SecretGuard, secret_guard, step_up_guard
from kaleta.auth.session import (
    SESSION_HOSTED_ENROLMENT_REF,
    SESSION_MFA_VERIFIED_AT,
    hosted_enrolments,
    park_hosted_enrolment,
    session_member_ref,
    session_tenant,
)
from kaleta.auth.step_up import mfa_factor
from kaleta.exceptions import (
    AttemptCounterUnavailableError,
    ConflictError,
    EncryptionError,
    ExternalServiceError,
    KaletaError,
    TooManyAttemptsError,
    ValidationError,
)
from kaleta.services.hosted_mfa_service import HostedEnrolment, HostedMfaService
from kaleta.services.mfa_service import MfaEnrolment, MfaService, MfaStatus

if TYPE_CHECKING:
    from datetime import datetime

    from sqlalchemy.ext.asyncio import AsyncSession

    from kaleta.schemas.auth import MfaFactor

log = logging.getLogger(__name__)

_STALE_SETUP = "Start the two-factor setup before confirming it."
_ALREADY_ON = "Two-factor authentication is already enabled."
_NOT_ON = "Two-factor authentication is not enabled."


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
        with _readable():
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
        with _readable():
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
        with _readable():
            return await self._service.regenerate_recovery_codes(
                user_id, mfa_verified_at=verified_at
            )

    @abstractmethod
    async def _pending(self, user_id: int) -> bool:
        """Whether a setup waits for its confirming code."""

    @abstractmethod
    async def _begin(self, user_id: int, *, password: str | None) -> MfaEnrolment: ...

    @abstractmethod
    async def _confirm(self, user_id: int, code: str) -> list[str]: ...

    @abstractmethod
    async def _disable(self, user_id: int, *, password: str, code: str) -> None: ...


@contextmanager
def _readable() -> Iterator[None]:
    """A secret written under another ``KALETA_SECRET_KEY`` is a 409 ``mfa_unreadable``.

    Not a wrong guess (the guard gives the try back), and not a 500: the member is
    told how to get past it, as the step-up tells them.
    """
    try:
        yield
    except EncryptionError as exc:
        raise ConflictError(
            "This second factor cannot be read on this install.",
            code="mfa_unreadable",
            message_key="settings.mfa_unreadable",
        ) from exc


#: Errors raised before the secret was judged: they give the reserved try back.
#: Anything else, a new error type included, keeps it counted.
_NOT_JUDGED: tuple[type[Exception], ...] = (ConflictError, ExternalServiceError, EncryptionError)


class _InnerRefusalError(Exception):
    """An inner guard refused before the secret was judged; carries its answer out."""

    def __init__(self, answer: KaletaError) -> None:
        super().__init__(answer.code)
        self.answer = answer


async def _guarded[T](
    guards: tuple[SecretGuard, ...], wrong: str, act: Callable[[], Awaitable[T]]
) -> T:
    """Run ``act`` behind ``guards``: refused while locked, counted when it answers ``wrong``.

    Through ``SecretGuard.attempt`` only, which reserves a try before ``act`` runs.
    ``act`` signals a wrong secret by raising ``ValidationError`` with the code
    ``wrong``; that is turned into the ``False`` the guard counts, then raised again.
    The errors of ``_NOT_JUDGED`` give the try back: a stale setup, a provider that
    is down.

    With two guards a try the secret was judged on counts on both, also when the
    inner one locks on it. When the inner one refuses before the secret is judged
    (locked, or its store is down), the outer one gives its try back, so a locked
    prompt does not run the other counter up on its own.
    """
    key = SecretGuard.session_key()
    results: list[T] = []
    refusals: list[ValidationError] = []
    locks: list[KaletaError] = []
    judged = False

    async def proof() -> bool:
        nonlocal judged
        try:
            results.append(await act())
        except ValidationError as exc:
            if exc.code != wrong:
                raise
            judged = True
            refusals.append(exc)
            return False
        judged = True
        return True

    async def level(index: int) -> bool:
        return await guards[index].attempt(
            key, lambda: step(index + 1), free=(*_NOT_JUDGED, _InnerRefusalError)
        )

    async def step(index: int) -> bool:
        if index == len(guards):
            return await proof()
        try:
            return await level(index)
        except (TooManyAttemptsError, AttemptCounterUnavailableError) as exc:
            if not judged:
                raise _InnerRefusalError(exc) from exc
            # Judged wrong, and the inner guard locked on it: this one counts it too.
            locks.append(exc)
            return False

    try:
        passed = await level(0)
    except _InnerRefusalError as refusal:
        raise refusal.answer from None
    if passed:
        return results[0]
    if locks:
        raise locks[0]
    raise refusals[0]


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
    """The provider holds the factor; a setup waits in :data:`hosted_enrolments`.

    The setup is bound to the member's ``tenant_member_ref`` and to this browser
    session's reference. Confirming takes it out of the store before it asks the
    provider, so an abandon running meanwhile finds nothing to remove; a wrong code
    or a provider that is down puts it back.
    """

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
        for old in park_hosted_enrolment(SecretGuard.session_key(), enrolment):
            # One setup per member: one begun in another browser goes.
            await self._unenrol(old)
        return enrolment

    async def _pending(self, user_id: int) -> bool:
        ref, member = self._ref(), session_member_ref()
        return (
            ref is not None
            and member is not None
            and hosted_enrolments.get(ref, member) is not None
        )

    async def _confirm(self, user_id: int, code: str) -> list[str]:
        ref, member = self._ref(), session_member_ref()
        # Taken before the first await: an abandon from now on finds nothing.
        enrolment = (
            hosted_enrolments.take(ref, member) if ref is not None and member is not None else None
        )
        if ref is None or member is None or enrolment is None:
            raise ConflictError(_STALE_SETUP, message_key="settings.mfa_stale")
        try:
            codes = await self._hosted.confirm_hosted_enrolment(user_id, enrolment, code)
        except (ValidationError, ExternalServiceError):
            hosted_enrolments.restore(ref, member, enrolment)
            raise
        app.storage.user.pop(SESSION_HOSTED_ENROLMENT_REF, None)
        return codes

    async def abandon(self, user_id: int) -> None:
        ref, member = self._ref(), session_member_ref()
        if ref is None:
            return
        app.storage.user.pop(SESSION_HOSTED_ENROLMENT_REF, None)
        enrolment = hosted_enrolments.take(ref, member) if member is not None else None
        if enrolment is None:
            # Gone, or a confirm holds it: nothing here may remove it.
            return
        if await self._hosted.is_enabled(user_id):
            # Confirmed meanwhile: the factor it names now guards the login.
            return
        await self._unenrol(enrolment)

    async def _unenrol(self, enrolment: HostedEnrolment) -> None:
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
    # Setups past their time go on any two-factor request, not only on the next setup.
    hosted_enrolments.prune()
    if mfa_factor() == "local":
        return LocalTwoFactor(MfaService(session))
    tenant = session_tenant()
    return HostedTwoFactor(
        HostedMfaService(session, get_auth_provider()), tenant.email if tenant else ""
    )
