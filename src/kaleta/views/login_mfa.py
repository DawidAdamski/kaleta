# SPDX-License-Identifier: AGPL-3.0-or-later
"""The second half of a login: the code from the authenticator app.

Reached only from :mod:`kaleta.views.login` (or, hosted, a magic link), and
only once the first factor has been accepted. Until the code lands the session
carries no authentication at all, so this page is public to the route guard and
guards itself instead.

The provider checks the code — a local login's against ``user_mfa``,
Supabase Auth its own — and ``SignInFlow`` finishes the sign-in. With
Supabase a recovery code removes the provider's factor, which the recovery
hint says before anyone spends one.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING
from urllib.parse import quote

from fastapi.responses import RedirectResponse
from nicegui import ui

from kaleta.auth.login_rate_limit import RATE_LIMITER_BACKEND_ERRORS, mfa_rate_limiter
from kaleta.auth.redirects import safe_redirect
from kaleta.auth.session import (
    adopt_hosted_mfa_challenge,
    clear_mfa_challenge,
    finish_login,
    hosted_mfa_pending,
    is_authenticated,
    is_hosted_mfa_pending,
)
from kaleta.auth.sign_in import SignedIn, SignInFlow
from kaleta.exceptions import ConflictError, EncryptionError, KaletaError, ValidationError
from kaleta.i18n import t
from kaleta.views.auth_common import (
    AUTH_CONTROL,
    auth_error_slot,
    auth_field,
    auth_page_shell,
    auth_submit,
)
from kaleta.views.components.submit_form import submit_form
from kaleta.views.theme import AUTH_SUBTITLE

if TYPE_CHECKING:
    from kaleta.schemas.identity import MfaRequired

logger = logging.getLogger(__name__)


def _rate_limiter_unavailable() -> None:
    """Toast shown when the rate limiter's backend (Redis) cannot be reached.

    The limiter fails closed on purpose, so the code is not accepted — but a
    dead click with nothing said is worse than a sentence asking the user to
    try again once the backend is back.
    """
    ui.notify(t("common.rate_limit_unavailable"), type="warning")


def _back_to_login(reason: str, target: str) -> str:
    """The sign-in page, told why we are back and where we were going."""
    url = f"/login?reason={reason}"
    if target != "/":
        url += f"&redirect_to={quote(target, safe='/')}"
    return url


def register() -> None:
    @ui.page("/login/mfa")
    async def login_mfa_page(redirect_to: str = "/", c: str = "") -> RedirectResponse | None:
        if is_authenticated():
            return RedirectResponse(safe_redirect(redirect_to))

        # The password step (or a magic link) hands the challenge ref here in
        # the URL; adopt it into this session's storage before the checks below,
        # so the prompt does not depend on the deferred app.storage.user write
        # from the previous page having landed (the /login/mfa hand-off race).
        if c:
            adopt_hosted_mfa_challenge(c)

        # Asked before, because `hosted_mfa_pending()` clears a stale challenge
        # on its way to answering None — and the difference matters: one of
        # these two cases has something to explain and a destination to keep.
        had_challenge = is_hosted_mfa_pending()
        pending = hosted_mfa_pending()
        if pending is None:
            if had_challenge:
                # It existed and aged out. This is the reload that KAL-AUTH-021
                # describes, and the one place the expiry message is most owed.
                return RedirectResponse(_back_to_login("mfa_expired", safe_redirect(redirect_to)))
            # There never was a password step, so there is no code prompt and
            # nothing here to brute force — and nothing to explain either.
            return RedirectResponse("/login")
        await _prompt(pending, safe_redirect(redirect_to))
        return None


async def _prompt(pending: MfaRequired, target: str) -> None:
    """The same prompt, answered by the provider (Supabase, or local logins on the registry).

    Supabase removes its factor when a recovery code is spent; a local factor
    (``factor_id == "local"``, ADR-38) stays and the code is crossed off.
    """
    rate_key = pending.identity.subject
    local_factor = pending.factor_id == "local"
    recovery_hint = "auth.mfa_recovery_hint" if local_factor else "auth.mfa_recovery_hint_hosted"
    shell = await auth_page_shell("auth.mfa_title", "auth.mfa_subtitle")

    with shell, ui.column().classes("w-full gap-4"):

        def _toggle() -> None:
            to_recovery = not recovery_block.visible
            code_block.set_visibility(not to_recovery)
            recovery_block.set_visibility(to_recovery)
            switch.set_text(t("auth.mfa_use_code" if to_recovery else "auth.mfa_use_recovery"))
            # Said before the code is spent, not after: with Supabase a
            # recovery code turns the factor off.
            hint.set_text(t(recovery_hint if to_recovery else "auth.mfa_hint"))
            (recovery if to_recovery else code).run_method("focus")

        async def _submit() -> None:
            _say("")
            if hosted_mfa_pending() != pending:
                ui.navigate.to(_back_to_login("mfa_expired", target))
                return
            try:
                if mfa_rate_limiter.is_locked(rate_key):
                    secs = mfa_rate_limiter.remaining_lock_seconds(rate_key)
                    _say(t("auth.mfa_rate_limited", seconds=secs))
                    return
            except RATE_LIMITER_BACKEND_ERRORS:
                # Can't reach the counter to know whether this user is locked,
                # so fail closed: do not check the code, say so.
                _rate_limiter_unavailable()
                return

            using_recovery = recovery_block.visible
            entered = ((recovery.value if using_recovery else code.value) or "").strip()
            if not entered:
                _say(t("auth.mfa_code_required"))
                return

            flow = SignInFlow()
            signed_in: SignedIn | None
            try:
                if using_recovery:
                    signed_in = await flow.recover(pending, entered)
                else:
                    signed_in = await flow.verify_code(pending, entered)
            except ValidationError:
                signed_in = None
            except EncryptionError:
                # A local factor's secret written under a different
                # KALETA_SECRET_KEY: no code will ever match it, and saying so
                # beats a login that fails forever for no stated reason.
                _say(t("auth.mfa_unreadable"))
                return
            except ConflictError:
                # The factor was removed at the provider while the prompt sat
                # open: the password is all this account needs now.
                clear_mfa_challenge()
                ui.navigate.to(_back_to_login("mfa_gone", target))
                return
            except KaletaError as exc:
                _say(exc.message)
                return
            if signed_in is None:
                try:
                    if mfa_rate_limiter.record_failure(rate_key):
                        secs = mfa_rate_limiter.remaining_lock_seconds(rate_key)
                        _say(t("auth.mfa_rate_limited", seconds=secs))
                    else:
                        _say(t("auth.mfa_failed"))
                except RATE_LIMITER_BACKEND_ERRORS:
                    _rate_limiter_unavailable()
                code.value = ""
                recovery.value = ""
                return

            try:
                mfa_rate_limiter.clear(rate_key)
            except RATE_LIMITER_BACKEND_ERRORS:
                # The code was right; clearing the counter is cleanup, not a
                # gate, so a backend that is down now must not block a sign-in
                # that already succeeded.
                logger.warning(
                    "Rate limiter backend unreachable while clearing MFA counter",
                    exc_info=True,
                )
            clear_mfa_challenge()
            finish_login(
                user_id=signed_in.user_id,
                username=signed_in.username,
                target=signed_in.target(target),
                mfa_verified=True,
                tenant=signed_in.tenant,
            )

        with submit_form(_submit):
            with ui.column().classes("w-full gap-0") as code_block:
                code = auth_field("auth.mfa_code", autocomplete="one-time-code").props(
                    'autofocus inputmode="numeric" maxlength="6"'
                )
            with ui.column().classes("w-full gap-0") as recovery_block:
                recovery = auth_field("auth.mfa_recovery_code", autocomplete="off")
            recovery_block.set_visibility(False)
            _say = auth_error_slot()
            auth_submit("auth.mfa_verify")

        switch = (
            ui.button(t("auth.mfa_use_recovery"), on_click=_toggle, color=None)
            .props("flat no-caps dense")
            .classes(f"{AUTH_CONTROL} self-start px-0")
        )
        hint = ui.label(t("auth.mfa_hint")).classes(f"{AUTH_SUBTITLE} text-[13px]")
