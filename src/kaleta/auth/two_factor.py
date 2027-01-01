# SPDX-License-Identifier: AGPL-3.0-or-later
"""Two-factor management for the signed-in member, behind one factory.

Locally ``MfaService`` holds the factor; hosted (``KALETA_AUTH_BACKEND=supabase``)
``HostedMfaService`` asks Supabase Auth, which needs the login password again for
every act that changes the factor: Kaleta keeps no provider session to do it with.
:func:`two_factor_for` picks one of the two, so a route never branches on the
provider; :attr:`TwoFactor.factor` tells the page which dialogs ask for the password.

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
from typing import TYPE_CHECKING, Literal

from nicegui import app

from kaleta.auth.providers import get_auth_provider
from kaleta.auth.session import session_tenant
from kaleta.exceptions import ConflictError, ExternalServiceError, ValidationError
from kaleta.services.hosted_mfa_service import HostedEnrolment, HostedMfaService
from kaleta.services.mfa_service import MfaEnrolment, MfaService, MfaStatus

if TYPE_CHECKING:
    from datetime import datetime

    from sqlalchemy.ext.asyncio import AsyncSession

    from kaleta.auth.providers import AuthProvider

log = logging.getLogger(__name__)

#: ``local``: Kaleta checks the codes. ``hosted``: the identity provider does, and
#: every change to the factor asks for the login password too.
FactorKind = Literal["local", "hosted"]

#: The session's reference to its hosted setup in :data:`hosted_enrolments`.
SESSION_HOSTED_ENROLMENT_REF = "hosted_enrolment_ref"

#: How long a hosted setup waits for its confirming code.
HOSTED_ENROLMENT_TTL_MINUTES = 15

_STALE_SETUP = "Start the two-factor setup before confirming it."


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
    """What Settings can do to the member's second factor."""

    factor: FactorKind

    def __init__(self, service: MfaService) -> None:
        self._service = service

    async def status(self, user_id: int) -> MfaStatus:
        return await self._service.status(user_id)

    @abstractmethod
    async def begin(self, user_id: int, *, password: str | None) -> MfaEnrolment:
        """A new, unconfirmed factor: its secret and QR code."""

    @abstractmethod
    async def confirm(self, user_id: int, code: str) -> list[str]:
        """Turn the factor begun by :meth:`begin` on; the ten recovery codes."""

    @abstractmethod
    async def abandon(self, user_id: int) -> None:
        """Drop a factor that was begun and never confirmed. Nothing to drop is fine."""

    @abstractmethod
    async def disable(self, user_id: int, *, password: str, code: str) -> None:
        """Turn the factor off: the login password and a current (or recovery) code."""

    async def regenerate(self, user_id: int, *, verified_at: datetime | None) -> list[str]:
        """Ten new recovery codes in place of the old set; needs a fresh step-up."""
        return await self._service.regenerate_recovery_codes(user_id, mfa_verified_at=verified_at)


class LocalTwoFactor(TwoFactor):
    factor: FactorKind = "local"

    async def begin(self, user_id: int, *, password: str | None) -> MfaEnrolment:
        return await self._service.begin_enrolment(user_id)

    async def confirm(self, user_id: int, code: str) -> list[str]:
        return await self._service.confirm_enrolment(user_id, code)

    async def abandon(self, user_id: int) -> None:
        await self._service.abandon_enrolment(user_id)

    async def disable(self, user_id: int, *, password: str, code: str) -> None:
        await self._service.disable(user_id, password=password, code=code)


class HostedTwoFactor(TwoFactor):
    factor: FactorKind = "hosted"

    def __init__(self, service: HostedMfaService, email: str) -> None:
        super().__init__(service)
        self._hosted = service
        self._email = email

    async def begin(self, user_id: int, *, password: str | None) -> MfaEnrolment:
        if not password:
            msg = "Enter your password to set up two-factor authentication."
            raise ValidationError(msg, code="password_required", field="password")
        # A second setup replaces the first, as a restarted local setup does.
        await self.abandon(user_id)
        enrolment = await self._hosted.begin_hosted_enrolment(
            user_id, email=self._email, password=password
        )
        app.storage.user[SESSION_HOSTED_ENROLMENT_REF] = hosted_enrolments.put(user_id, enrolment)
        return enrolment

    async def confirm(self, user_id: int, code: str) -> list[str]:
        ref = self._ref()
        enrolment = hosted_enrolments.get(ref, user_id) if ref is not None else None
        if ref is None or enrolment is None:
            raise ConflictError(_STALE_SETUP)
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

    async def disable(self, user_id: int, *, password: str, code: str) -> None:
        await self._hosted.disable_hosted(user_id, email=self._email, password=password, code=code)

    @staticmethod
    def _ref() -> str | None:
        ref = app.storage.user.get(SESSION_HOSTED_ENROLMENT_REF)
        return ref if isinstance(ref, str) else None


def factor_kind(provider: AuthProvider | None = None) -> FactorKind:
    """Which factor this instance's members have."""
    return "hosted" if (provider or get_auth_provider()).name == "supabase" else "local"


def two_factor_for(session: AsyncSession) -> TwoFactor:
    """The two-factor backend of this instance, for the member of this request."""
    provider = get_auth_provider()
    if factor_kind(provider) == "local":
        return LocalTwoFactor(MfaService(session))
    tenant = session_tenant()
    return HostedTwoFactor(HostedMfaService(session, provider), tenant.email if tenant else "")
