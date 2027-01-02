# SPDX-License-Identifier: AGPL-3.0-or-later
"""Step-up: a fresh second factor for a sensitive action, proved and checked by the API.

A member with two-factor authentication on proves a current code (and, when the
provider holds the factor, the login password) with ``POST /session/step-up``;
``prove`` stamps ``mfa_verified_at`` in the browser session. A route that needs a
fresh proof calls ``require``, which asks ``MfaService.step_up_required``: the same
question the screen asks before it opens the dialog, so the two cannot drift.
A member without a second factor has nothing to prove.

Wrong codes count on ``step_up_guard``, keyed by the member's
``tenant_member_ref``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from kaleta.auth.providers import auth_provider_name, get_auth_provider
from kaleta.auth.secret_guard import step_up_guard
from kaleta.auth.session import mark_mfa_verified, mfa_verified_at, session_tenant
from kaleta.exceptions import (
    ConflictError,
    EncryptionError,
    StepUpRequiredError,
    UnauthorizedError,
    ValidationError,
)
from kaleta.schemas.auth import MfaFactor
from kaleta.services import HostedMfaService, MfaService

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


def mfa_factor() -> MfaFactor:
    """``hosted`` when Supabase Auth holds the factor, ``local`` otherwise."""
    return "hosted" if auth_provider_name() == "supabase" else "local"


@dataclass(frozen=True)
class StepUp:
    """The step-up of one member in the browser session of this request."""

    session: AsyncSession
    user_id: int

    async def due(self) -> bool:
        """Whether a sensitive action would ask for a code now."""
        return await MfaService(self.session).step_up_required(self.user_id, mfa_verified_at())

    async def require(self) -> None:
        """Raise ``StepUpRequiredError`` (403 ``step_up_required``) unless the factor is off
        or was proved in this browser session in the last ten minutes.

        The one check every route that needs a fresh step-up makes; a route can also
        take ``kaleta.api.deps.require_fresh_step_up`` as a dependency.
        """
        if await self.due():
            raise StepUpRequiredError

    async def prove(self, *, code: str, password: str | None) -> None:
        """Check the code (and password) and stamp the step-up, or raise.

        A factor turned off meanwhile is a 409 ``mfa_off`` and costs no try: there
        is nothing left to prove, and nothing the member did wrong. Every answer
        that is checked goes through ``step_up_guard.attempt``, which reserves the
        try before the code is looked at.
        """
        key = step_up_guard.session_key()
        hosted = mfa_factor() == "hosted"
        service = (
            HostedMfaService(self.session, get_auth_provider())
            if hosted
            else MfaService(self.session)
        )
        # Decided before a try is reserved: neither costs one.
        if not await service.is_enabled(self.user_id):
            raise ConflictError(
                "Two-factor authentication is off, so there is nothing to confirm.",
                code="mfa_off",
                message_key="errors.session.mfa_off",
            )
        if hosted and not password:
            raise ValidationError(
                "Enter your password as well.",
                code="password_required",
                message_key="errors.field.required",
                field="password",
            )
        entered = code.strip()

        async def proof() -> bool:
            if isinstance(service, HostedMfaService):
                return await service.prove(
                    self.user_id, email=self._email(), password=password or "", code=entered
                )
            return await service.verify_challenge(self.user_id, entered)

        # Only an unreadable secret is free. A provider error (ExternalServiceError)
        # costs its try: a caller can provoke one (the provider's own rate limit),
        # and one raised after the password was accepted would make a free try a
        # password oracle. An outage locks the member out for a window at worst.
        try:
            passed = await step_up_guard.attempt(key, proof, free=(EncryptionError,))
        except EncryptionError as exc:
            # A secret written under another KALETA_SECRET_KEY cannot be checked
            # at all: not a wrong guess, so the try is given back.
            raise ConflictError(
                "This second factor cannot be read on this install.",
                code="mfa_unreadable",
                message_key="settings.mfa_unreadable",
            ) from exc
        if not passed:
            raise ValidationError(
                "The password or code is not right." if hosted else "That code is not right.",
                code="step_up_failed",
                message_key=(
                    "errors.session.step_up_failed_hosted"
                    if hosted
                    else "errors.session.step_up_failed"
                ),
                field=None if hosted else "code",
            )
        mark_mfa_verified()

    @staticmethod
    def _email() -> str:
        tenant = session_tenant()
        if tenant is None:
            raise UnauthorizedError("Authentication required")
        return tenant.email
