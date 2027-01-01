# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings — Security tab (two-factor authentication).

The passphrase, sessions and API token cards moved to the SPA
(``web/src/screens/settings/security/``).

The two-factor card is one component over two backends. Locally
``MfaService`` holds the factor; hosted (``KALETA_AUTH_BACKEND=supabase``)
``HostedMfaService`` asks Supabase Auth, which needs the password again for
every act that changes or proves the factor — Kaleta keeps no provider session
to do it with. So the hosted dialogs carry a password field the local ones do
not, and that is the whole visible difference.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

from nicegui import app, ui

from kaleta.auth.login_rate_limit import RATE_LIMITER_BACKEND_ERRORS, mfa_rate_limiter
from kaleta.auth.providers import get_auth_provider
from kaleta.auth.session import (
    SESSION_USER_ID,
    keep_session_after_revocation,
    mark_mfa_verified,
    mfa_verified_at,
    session_tenant,
)
from kaleta.exceptions import ConflictError, EncryptionError, KaletaError, ValidationError
from kaleta.i18n import plural_key, t
from kaleta.services import (
    HostedEnrolment,
    HostedMfaService,
    MfaEnrolment,
    MfaService,
    MfaStatus,
    with_session,
)
from kaleta.views.error_handling import notify_kaleta_error

logger = logging.getLogger(__name__)

#: Redraw the two-factor card after something changed underneath it. NiceGUI's
#: ``refreshable.refresh`` hands back an awaitable these callers do not want,
#: so the return type is the widest thing that says "ignored".
Refresh = Callable[[], object]


def _rate_limiter_unavailable() -> None:
    """Toast shown when the rate limiter's backend (Redis) cannot be reached.

    The limiter fails closed on purpose, so the guarded action does not
    proceed — but a dead button with nothing said is worse than a sentence
    asking the user to try again once the backend is back.
    """
    ui.notify(t("common.rate_limit_unavailable"), type="warning")


async def render_security_tab() -> None:
    user_id = app.storage.user.get(SESSION_USER_ID)
    if user_id is None:
        ui.label(t("settings.security_login_required")).classes("text-slate-500")
        return

    await _render_mfa_card(int(user_id))


# ── Two-factor authentication ─────────────────────────────────────────────────


def _hosted_email() -> str | None:
    """The address the provider knows this account by, when the provider holds the factor."""
    if get_auth_provider().name != "supabase":
        return None
    tenant = session_tenant()
    return tenant.email if tenant is not None else ""


def _hosted(session: Any) -> HostedMfaService:
    return HostedMfaService(session, get_auth_provider())


async def _mfa_status(user_id: int) -> tuple[MfaStatus, bool]:
    """The card's status line, and whether a spent recovery code left it owing a new factor."""

    async def _load(session: Any) -> tuple[MfaStatus, bool]:
        service = MfaService(session)
        return await service.status(user_id), await service.reenrolment_required(user_id)

    return await with_session(_load)


async def mfa_step_up(user_id: int) -> bool:
    """Make sure a code was given recently. True when the caller may proceed.

    With MFA off there is nothing to prove. With MFA on and the last code older
    than the step-up window, this asks for one and remembers the answer, so a
    run of token edits does not turn into a run of dialogs.
    """

    async def _needed(session: Any) -> bool:
        return await MfaService(session).step_up_required(user_id, mfa_verified_at())

    if not await with_session(_needed):
        return True
    if not await _ask_for_code(user_id):
        return False
    mark_mfa_verified()
    return True


async def _ask_for_code(user_id: int) -> bool:
    """A modal that closes only on a correct code (or a cancel).

    Rate-limited on the same counter as the login prompt. A step-up dialog
    sits behind an already-authenticated session, which is exactly the
    situation — borrowed device, stolen cookie — where an attacker would
    otherwise have unlimited guesses at six digits.
    """
    rate_key = str(user_id)
    email = _hosted_email()
    with ui.dialog() as dialog, ui.card().classes("p-6 w-full max-w-sm"):
        ui.label(t("settings.mfa_step_up_title")).classes("text-lg font-semibold mb-1")
        ui.label(
            t("settings.mfa_step_up_hint" if email is None else "settings.mfa_step_up_hint_hosted")
        ).classes("text-sm text-slate-500 mb-4")
        password_input = ui.input(label=t("settings.mfa_password"), password=True).classes("w-full")
        password_input.set_visibility(email is not None)
        code_input = ui.input(label=t("settings.mfa_code")).classes("w-full")
        error = ui.label("").classes("text-sm text-negative mt-2")

        async def _confirm() -> None:
            try:
                if mfa_rate_limiter.is_locked(rate_key):
                    secs = mfa_rate_limiter.remaining_lock_seconds(rate_key)
                    error.set_text(t("settings.mfa_rate_limited", seconds=secs))
                    return
            except RATE_LIMITER_BACKEND_ERRORS:
                # Can't reach the counter to know whether this is locked, so
                # fail closed: do not run the guarded action, say so.
                _rate_limiter_unavailable()
                return
            entered = (code_input.value or "").strip()
            password = password_input.value or ""
            if not entered or (email is not None and not password):
                error.set_text(t("settings.mfa_code_required"))
                return

            async def _verify(session: Any) -> bool | None:
                service = MfaService(session) if email is None else _hosted(session)
                # None means the factor stopped existing between the check
                # that opened this dialog and this submit. `verify_challenge`
                # folds that into the same False as a wrong code, and the two
                # must not cost the same — see the branch below.
                if not await service.is_enabled(user_id):
                    return None
                if isinstance(service, HostedMfaService) and email is not None:
                    return await service.prove(
                        user_id, email=email, password=password, code=entered
                    )
                return await service.verify_challenge(user_id, entered)

            try:
                passed = await with_session(_verify)
            except EncryptionError:
                # A secret written under a different KALETA_SECRET_KEY cannot
                # be checked at all. That is not a wrong guess, so it does not
                # count toward the lockout — and it must not leave the dialog
                # sitting there with nothing said.
                error.set_text(t("settings.mfa_unreadable"))
                return
            except KaletaError as exc:
                error.set_text(exc.message)
                return

            if passed is None:
                # Nothing to prove any more, and nothing the user did wrong.
                # The message goes to a toast rather than the error label,
                # because this dialog is about to close: leaving it open on a
                # prompt no code can satisfy would make Cancel the only way
                # out, which is what `/login/mfa` avoids by navigating away.
                ui.notify(t("settings.mfa_stale"), type="warning")
                dialog.submit(False)
                return
            if not passed:
                try:
                    if mfa_rate_limiter.record_failure(rate_key):
                        secs = mfa_rate_limiter.remaining_lock_seconds(rate_key)
                        error.set_text(t("settings.mfa_rate_limited", seconds=secs))
                    else:
                        error.set_text(t("settings.mfa_failed"))
                except RATE_LIMITER_BACKEND_ERRORS:
                    _rate_limiter_unavailable()
                code_input.value = ""
                return
            try:
                mfa_rate_limiter.clear(rate_key)
            except RATE_LIMITER_BACKEND_ERRORS:
                # Cleanup after a correct credential, not a gate: a backend that
                # is down now must not undo a step that already passed.
                logger.warning(
                    "Rate limiter backend unreachable while clearing MFA counter",
                    exc_info=True,
                )
            dialog.submit(True)

        password_input.on("keydown.enter", _confirm)
        code_input.on("keydown.enter", _confirm)
        with ui.row().classes("gap-2 mt-4 justify-end w-full"):
            ui.button(t("common.cancel"), on_click=lambda: dialog.submit(False)).props("flat")
            ui.button(t("settings.mfa_confirm"), on_click=_confirm).props("color=primary")

    result = await dialog
    dialog.delete()
    return bool(result)


async def _render_mfa_card(user_id: int) -> None:
    with ui.card().classes("p-6 w-full mb-6"):
        with ui.row().classes("items-center gap-2 mb-1"):
            ui.icon("phonelink_lock", color="primary").classes("text-xl")
            ui.label(t("settings.mfa_title")).classes("text-lg font-semibold")
        ui.label(t("settings.mfa_hint")).classes("text-xs text-slate-500 mb-4")

        @ui.refreshable
        async def body() -> None:
            status, reenrol = await _mfa_status(user_id)
            if reenrol:
                with ui.row().classes("items-center gap-2 mb-3 no-wrap"):
                    ui.icon("warning", color="warning")
                    ui.label(t("settings.mfa_reenrol_required")).classes("text-sm")
            with ui.row().classes("items-center gap-3 mb-4"):
                ui.icon(
                    "verified_user" if status.enabled else "gpp_maybe",
                    color="positive" if status.enabled else "warning",
                )
                if status.enabled and status.enabled_at is not None:
                    ui.label(
                        t(
                            "settings.mfa_status_enabled",
                            date=status.enabled_at.strftime("%Y-%m-%d"),
                        )
                    ).classes("text-sm")
                    remaining = status.recovery_codes_remaining
                    ui.label(
                        t(plural_key("settings.mfa_recovery_remaining", remaining), count=remaining)
                    ).classes("text-xs text-slate-500")
                else:
                    ui.label(t("settings.mfa_status_disabled")).classes("text-sm")

            with ui.row().classes("gap-2 flex-wrap"):
                if not status.enabled:
                    ui.button(
                        t("settings.mfa_setup"),
                        icon="qr_code_2",
                        on_click=lambda: _open_setup(user_id, body.refresh),
                    ).props("color=primary")
                    return
                ui.button(
                    t("settings.mfa_recovery_codes"),
                    icon="password",
                    on_click=lambda: _open_recovery(user_id, body.refresh),
                ).props("outline")
                ui.button(
                    t("settings.mfa_disable"),
                    icon="lock_open",
                    on_click=lambda: _open_disable(user_id, body.refresh),
                ).props("flat color=negative")

        await body()


async def _begin_hosted(user_id: int, email: str) -> HostedEnrolment | None:
    """Ask for the password, then have the provider mint a factor. ``None`` on cancel.

    Counted on the same limiter as every other prompt here: a wrong password
    is a guess like a wrong code is.
    """
    rate_key = str(user_id)
    with ui.dialog() as dialog, ui.card().classes("p-6 w-full max-w-sm"):
        ui.label(t("settings.mfa_setup_title")).classes("text-lg font-semibold mb-1")
        ui.label(t("settings.mfa_setup_password_hint")).classes("text-sm text-slate-500 mb-4")
        password_input = ui.input(label=t("settings.mfa_password"), password=True).classes("w-full")
        error = ui.label("").classes("text-sm text-negative mt-2")

        async def _confirm() -> None:
            try:
                if mfa_rate_limiter.is_locked(rate_key):
                    secs = mfa_rate_limiter.remaining_lock_seconds(rate_key)
                    error.set_text(t("settings.mfa_rate_limited", seconds=secs))
                    return
            except RATE_LIMITER_BACKEND_ERRORS:
                # Can't reach the counter to know whether this is locked, so
                # fail closed: do not run the guarded action, say so.
                _rate_limiter_unavailable()
                return
            password = password_input.value or ""
            if not password:
                error.set_text(t("settings.mfa_password_required"))
                return

            async def _begin(session: Any) -> HostedEnrolment:
                return await _hosted(session).begin_hosted_enrolment(
                    user_id, email=email, password=password
                )

            try:
                enrolment = await with_session(_begin)
            except ValidationError as exc:
                try:
                    if mfa_rate_limiter.record_failure(rate_key):
                        secs = mfa_rate_limiter.remaining_lock_seconds(rate_key)
                        error.set_text(t("settings.mfa_rate_limited", seconds=secs))
                    else:
                        error.set_text(exc.message)
                except RATE_LIMITER_BACKEND_ERRORS:
                    _rate_limiter_unavailable()
                password_input.value = ""
                return
            except ConflictError:
                ui.notify(t("settings.mfa_stale"), type="warning")
                dialog.submit(None)
                return
            except KaletaError as exc:
                error.set_text(exc.message)
                return
            try:
                mfa_rate_limiter.clear(rate_key)
            except RATE_LIMITER_BACKEND_ERRORS:
                # Cleanup after a correct credential, not a gate: a backend that
                # is down now must not undo a step that already passed.
                logger.warning(
                    "Rate limiter backend unreachable while clearing MFA counter",
                    exc_info=True,
                )
            dialog.submit(enrolment)

        password_input.on("keydown.enter", _confirm)
        with ui.row().classes("gap-2 mt-4 justify-end w-full"):
            ui.button(t("common.cancel"), on_click=lambda: dialog.submit(None)).props("flat")
            ui.button(t("settings.mfa_continue"), on_click=_confirm).props("color=primary")

    result = await dialog
    dialog.delete()
    return result if isinstance(result, HostedEnrolment) else None


async def _open_setup(user_id: int, refresh: Refresh) -> None:
    email = _hosted_email()

    async def _begin(session: Any) -> MfaEnrolment:
        return await MfaService(session).begin_enrolment(user_id)

    enrolment: MfaEnrolment
    try:
        if email is not None:
            hosted = await _begin_hosted(user_id, email)
            if hosted is None:
                refresh()
                return
            enrolment = hosted
        else:
            enrolment = await with_session(_begin)
    except ConflictError:
        # Another tab confirmed an enrolment meanwhile, so the card behind
        # this toast is showing a stale "Off" and a button that would fail
        # the same way. Anticipated here, so it gets a localized sentence
        # rather than the service's English literal.
        ui.notify(t("settings.mfa_stale"), type="warning")
        refresh()
        return
    except KaletaError as exc:
        notify_kaleta_error(exc)
        refresh()
        return

    rate_key = str(user_id)
    with ui.dialog() as dialog, ui.card().classes("p-6 w-full max-w-md"):
        ui.label(t("settings.mfa_setup_title")).classes("text-lg font-semibold mb-2")
        ui.label(t("settings.mfa_setup_step_scan")).classes("text-sm text-slate-500 mb-3")
        ui.html(enrolment.qr_svg).classes("w-48 h-48 self-center")
        ui.label(t("settings.mfa_setup_manual")).classes("text-xs text-slate-500 mt-3")
        ui.label(enrolment.secret).classes("font-mono text-sm break-all select-all")
        ui.label(t("settings.mfa_setup_confirm_hint")).classes("text-sm mt-4")
        code_input = ui.input(label=t("settings.mfa_code")).classes("w-full")
        error = ui.label("").classes("text-sm text-negative mt-2")

        async def _confirm() -> None:
            # Guessing here gains an attacker nothing — whoever opened this
            # dialog already has the secret on screen. The counter is here
            # because each wrong code writes an `mfa_enrol_failure` row, and a
            # prompt that never locks is a way to pump the audit log.
            try:
                if mfa_rate_limiter.is_locked(rate_key):
                    secs = mfa_rate_limiter.remaining_lock_seconds(rate_key)
                    error.set_text(t("settings.mfa_rate_limited", seconds=secs))
                    return
            except RATE_LIMITER_BACKEND_ERRORS:
                # Can't reach the counter to know whether this is locked, so
                # fail closed: do not run the guarded action, say so.
                _rate_limiter_unavailable()
                return
            entered = (code_input.value or "").strip()
            if not entered:
                error.set_text(t("settings.mfa_code_required"))
                return

            async def _do(session: Any) -> list[str]:
                if isinstance(enrolment, HostedEnrolment):
                    return await _hosted(session).confirm_hosted_enrolment(
                        user_id, enrolment, entered
                    )
                return await MfaService(session).confirm_enrolment(user_id, entered)

            try:
                codes = await with_session(_do)
            except ValidationError:
                # Only a wrong code counts. A dialog gone stale — another tab
                # confirmed the same enrolment, or a shell dropped the pending
                # row — is a `ConflictError`, and this bucket is the one
                # guarding the login prompt, so spending it on that would be a
                # lockout nobody could avoid.
                try:
                    if mfa_rate_limiter.record_failure(rate_key):
                        secs = mfa_rate_limiter.remaining_lock_seconds(rate_key)
                        error.set_text(t("settings.mfa_rate_limited", seconds=secs))
                    else:
                        error.set_text(t("settings.mfa_enrol_failed"))
                except RATE_LIMITER_BACKEND_ERRORS:
                    _rate_limiter_unavailable()
                code_input.value = ""
                return
            except ConflictError:
                error.set_text(t("settings.mfa_stale"))
                return
            except EncryptionError:
                error.set_text(t("settings.mfa_unreadable"))
                return
            except KaletaError as exc:
                error.set_text(exc.message)
                return
            try:
                mfa_rate_limiter.clear(rate_key)
            except RATE_LIMITER_BACKEND_ERRORS:
                # Cleanup after a correct credential, not a gate: a backend that
                # is down now must not undo a step that already passed.
                logger.warning(
                    "Rate limiter backend unreachable while clearing MFA counter",
                    exc_info=True,
                )
            dialog.submit(codes)

        code_input.on("keydown.enter", _confirm)
        with ui.row().classes("gap-2 mt-4 justify-end w-full"):
            ui.button(t("common.cancel"), on_click=lambda: dialog.submit(None)).props("flat")
            ui.button(t("settings.mfa_confirm"), on_click=_confirm).props("color=primary")

    codes = await dialog
    dialog.delete()
    if not codes:
        # Cancelled, or given up on. The pending row holds a live secret and
        # nothing else in the UI can reach it, so it goes with the dialog —
        # hosted, the unverified factor at the provider goes instead.
        async def _abandon(session: Any) -> bool:
            if isinstance(enrolment, HostedEnrolment):
                await _hosted(session).abandon_hosted_enrolment(enrolment)
                return True
            return await MfaService(session).abandon_enrolment(user_id)

        await with_session(_abandon)
        refresh()
        return
    # Confirming bumped the revocation watermark; every other browser is out,
    # this one just proved the new factor.
    keep_session_after_revocation(user_id)
    mark_mfa_verified()
    ui.notify(t("settings.mfa_enabled_notify"), type="positive")
    await _show_recovery_codes(codes)
    refresh()


async def _open_recovery(user_id: int, refresh: Refresh) -> None:
    if not await mfa_step_up(user_id):
        return

    async def _regenerate(session: Any) -> list[str]:
        return await MfaService(session).regenerate_recovery_codes(
            user_id,
            mfa_verified_at=mfa_verified_at(),
        )

    try:
        codes = await with_session(_regenerate)
    except ConflictError:
        # A reissue in another tab won the race for the same set.
        ui.notify(t("settings.mfa_stale"), type="warning")
        refresh()
        return
    except EncryptionError:
        # A fresh step-up stamp means `_step_up` answered without touching
        # the row, so this is the first call to decrypt it — which makes
        # this the dialog a rotated KALETA_SECRET_KEY shows up in first.
        ui.notify(t("settings.mfa_unreadable"), type="negative")
        refresh()
        return
    except KaletaError as exc:
        notify_kaleta_error(exc)
        refresh()
        return
    keep_session_after_revocation(user_id)
    await _show_recovery_codes(codes)
    refresh()


async def _show_recovery_codes(codes: list[str]) -> None:
    joined = "\n".join(codes)
    with ui.dialog() as dialog, ui.card().classes("p-6 w-full max-w-md"):
        ui.label(t("settings.mfa_recovery_title")).classes("text-lg font-semibold mb-2")
        ui.label(t("settings.mfa_recovery_hint")).classes("text-sm text-slate-500 mb-4")
        with ui.column().classes("gap-1 font-mono text-sm"):
            for code in codes:
                ui.label(code).classes("select-all")
        with ui.row().classes("gap-2 mt-4 justify-end w-full"):
            ui.button(
                t("settings.mfa_copy_codes"),
                icon="content_copy",
                on_click=lambda: ui.run_javascript(
                    f"navigator.clipboard.writeText({json.dumps(joined)})"
                ),
            ).props("outline")
            ui.button(t("common.close"), on_click=lambda: dialog.submit(True)).props("flat")
    await dialog
    dialog.delete()


async def _open_disable(user_id: int, refresh: Refresh) -> None:
    """Turning the factor off is guessable twice over, so it is throttled too.

    The service answers a wrong password and a wrong code with the same
    sentence; this counter is what stops an attacker at a signed-in browser
    from simply asking often enough.
    """
    rate_key = str(user_id)
    email = _hosted_email()
    with ui.dialog() as dialog, ui.card().classes("p-6 w-full max-w-sm"):
        ui.label(t("settings.mfa_disable_title")).classes("text-lg font-semibold mb-1")
        ui.label(
            t("settings.mfa_disable_hint" if email is None else "settings.mfa_disable_hint_hosted")
        ).classes("text-sm text-slate-500 mb-4")
        password_input = ui.input(label=t("settings.mfa_password"), password=True).classes("w-full")
        code_input = ui.input(label=t("settings.mfa_code")).classes("w-full")
        error = ui.label("").classes("text-sm text-negative mt-2")

        async def _confirm() -> None:
            try:
                if mfa_rate_limiter.is_locked(rate_key):
                    secs = mfa_rate_limiter.remaining_lock_seconds(rate_key)
                    error.set_text(t("settings.mfa_rate_limited", seconds=secs))
                    return
            except RATE_LIMITER_BACKEND_ERRORS:
                # Can't reach the counter to know whether this is locked, so
                # fail closed: do not run the guarded action, say so.
                _rate_limiter_unavailable()
                return

            password = password_input.value or ""
            entered = (code_input.value or "").strip()
            if not password or not entered:
                # The other three prompts all guard this, and this one is the
                # one where it bites: `disable("", "")` is a `ValidationError`
                # like any wrong answer, so clicking Turn off twice before
                # typing used to spend two of the five tries that the next
                # sign-in's code prompt shares.
                error.set_text(t("settings.mfa_code_required"))
                return

            async def _do(session: Any) -> None:
                if email is not None:
                    await _hosted(session).disable_hosted(
                        user_id, email=email, password=password, code=entered
                    )
                    return
                await MfaService(session).disable(
                    user_id,
                    password=password,
                    code=entered,
                )

            try:
                await with_session(_do)
            except ValidationError:
                # Only a wrong credential counts. A stale dialog — the factor
                # was turned off in another tab — is a `ConflictError`, and
                # locking someone out for that would be a lockout they had no
                # way to avoid. One message for both halves, as the service
                # gives it: telling a wrong password from a wrong code here
                # would make this dialog a password oracle.
                try:
                    if mfa_rate_limiter.record_failure(rate_key):
                        secs = mfa_rate_limiter.remaining_lock_seconds(rate_key)
                        error.set_text(t("settings.mfa_rate_limited", seconds=secs))
                    else:
                        error.set_text(t("settings.mfa_disable_failed"))
                except RATE_LIMITER_BACKEND_ERRORS:
                    _rate_limiter_unavailable()
                code_input.value = ""
                return
            except ConflictError:
                error.set_text(t("settings.mfa_stale"))
                return
            except EncryptionError:
                error.set_text(t("settings.mfa_unreadable"))
                return
            except KaletaError as exc:
                error.set_text(exc.message)
                return
            try:
                mfa_rate_limiter.clear(rate_key)
            except RATE_LIMITER_BACKEND_ERRORS:
                # Cleanup after a correct credential, not a gate: a backend that
                # is down now must not undo a step that already passed.
                logger.warning(
                    "Rate limiter backend unreachable while clearing MFA counter",
                    exc_info=True,
                )
            dialog.submit(True)

        password_input.on("keydown.enter", _confirm)
        code_input.on("keydown.enter", _confirm)
        with ui.row().classes("gap-2 mt-4 justify-end w-full"):
            ui.button(t("common.cancel"), on_click=lambda: dialog.submit(False)).props("flat")
            ui.button(t("settings.mfa_disable"), on_click=_confirm).props("color=negative")

    disabled = await dialog
    dialog.delete()
    if disabled:
        keep_session_after_revocation(user_id)
        ui.notify(t("settings.mfa_disabled_notify"), type="positive")
    refresh()
