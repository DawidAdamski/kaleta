# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings — Security tab (signed-in browsers, API bearer tokens).

The two-factor card moved to the SPA (``TwoFactorSection.vue``); the step-up
dialog below stays while the sessions and token cards and the Household tab use it.
"""

from __future__ import annotations

import html
import json
import logging
from typing import Any

from nicegui import app, ui

from kaleta.auth.login_rate_limit import RATE_LIMITER_BACKEND_ERRORS, mfa_rate_limiter
from kaleta.auth.providers import get_auth_provider
from kaleta.auth.revocation_cache import revocation_cache
from kaleta.auth.session import (
    SESSION_USER_ID,
    finish_logout,
    mark_mfa_verified,
    mfa_verified_at,
    session_tenant,
)
from kaleta.auth.unlock import lock_member_everywhere
from kaleta.config import settings as app_settings
from kaleta.exceptions import EncryptionError, KaletaError
from kaleta.i18n import t
from kaleta.services import (
    ApiTokenService,
    AuthService,
    HostedMfaService,
    MfaService,
    with_session,
)
from kaleta.views.error_handling import notify_kaleta_error
from kaleta.views.settings.data_passphrase_card import render_data_passphrase_card

logger = logging.getLogger(__name__)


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

    if app_settings.encryption_enabled:
        await render_data_passphrase_card()
    _render_sessions_card(int(user_id))
    await _render_token_card(int(user_id))


# ── Step-up (still used by the sessions and token cards and the Household tab) ──


def _hosted_email() -> str | None:
    """The address the provider knows this account by, when the provider holds the factor."""
    if get_auth_provider().name != "supabase":
        return None
    tenant = session_tenant()
    return tenant.email if tenant is not None else ""


def _hosted(session: Any) -> HostedMfaService:
    return HostedMfaService(session, get_auth_provider())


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


# ── Signed-in browsers ────────────────────────────────────────────────────────


def _render_sessions_card(user_id: int) -> None:
    with ui.card().classes("p-6 w-full mb-6"):
        with ui.row().classes("items-center gap-2 mb-1"):
            ui.icon("devices", color="primary").classes("text-xl")
            ui.label(t("settings.sessions_title")).classes("text-lg font-semibold")
        ui.label(t("settings.sessions_hint")).classes("text-xs text-slate-500 mb-4")
        ui.button(
            t("settings.sign_out_everywhere"),
            icon="logout",
            on_click=lambda: _sign_out_everywhere(user_id),
        ).props("outline color=negative")


async def _sign_out_everywhere(user_id: int) -> None:
    """Revoke every session of this user, this one included.

    Behind the step-up when two-factor is on: a stolen cookie must not be able
    to throw the owner out of their own browsers.
    """
    with ui.dialog() as dialog, ui.card().classes("p-6 w-full max-w-sm"):
        ui.label(t("settings.sign_out_everywhere_confirm")).classes("text-sm mb-4")
        with ui.row().classes("gap-2 justify-end w-full"):
            ui.button(t("common.cancel"), on_click=lambda: dialog.submit(False)).props("flat")
            ui.button(
                t("settings.sign_out_everywhere"), on_click=lambda: dialog.submit(True)
            ).props("color=negative")
    confirmed = await dialog
    dialog.delete()
    if not confirmed or not await mfa_step_up(user_id):
        return

    async def _revoke(session: Any) -> None:
        await AuthService(session).revoke_sessions(user_id)

    try:
        await with_session(_revoke)
    except KaletaError as exc:
        notify_kaleta_error(exc)
        return
    revocation_cache.forget(user_id)
    # Every browser this member unlocked forgets the key now, not at its next
    # page load — a bearer token could otherwise keep riding on one of them.
    lock_member_everywhere()
    finish_logout()


# ── API bearer tokens ─────────────────────────────────────────────────────────


async def _render_token_card(user_id: int) -> None:
    token_dialog = ui.dialog()
    created_token: dict[str, str] = {"value": ""}

    with token_dialog, ui.card().classes("p-6 w-full max-w-lg"):
        ui.label(t("settings.security_token_created_title")).classes("text-lg font-semibold mb-2")
        ui.label(t("settings.security_token_created_hint")).classes("text-sm text-slate-500 mb-4")
        token_field = (
            ui.input(
                label=t("settings.security_token_value"),
                value="",
            )
            .props("readonly")
            .classes("w-full font-mono")
        )
        with ui.row().classes("gap-2 mt-4"):
            ui.button(
                t("settings.security_copy_token"),
                icon="content_copy",
                on_click=lambda: ui.run_javascript(
                    f"navigator.clipboard.writeText({json.dumps(created_token['value'])})"
                ),
            ).props("outline")
            ui.button(t("common.close"), on_click=token_dialog.close).props("flat")

    with ui.card().classes("p-6 w-full"):
        with ui.row().classes("items-center gap-2 mb-1"):
            ui.icon("vpn_key", color="primary").classes("text-xl")
            ui.label(t("settings.security_api_tokens")).classes("text-lg font-semibold")
        ui.label(t("settings.security_api_tokens_hint")).classes("text-xs text-slate-500 mb-4")

        label_input = ui.input(
            label=t("settings.security_token_label"),
            placeholder=t("settings.security_token_label_placeholder"),
        ).classes("w-full max-w-md")

        async def _create_token() -> None:
            label = (label_input.value or "").strip()
            if not label:
                ui.notify(t("settings.security_token_label_required"), type="warning")
                return
            if not await mfa_step_up(user_id):
                # Either a wrong code, which the dialog already explained, or
                # a cancel, which needs no explaining at all.
                return

            async def _create(session: Any) -> tuple[str, str]:
                token, raw = await ApiTokenService(session).create_token(
                    user_id=user_id,
                    label=label,
                    mfa_verified_at=mfa_verified_at(),
                )
                return token.label, raw

            try:
                _label, raw = await with_session(_create)
            except KaletaError as exc:
                # Minting a token now needs a fresh step-up, so this call has a
                # domain failure it did not have before, with a message meant
                # to be read. The bare arm below is for the ones that are not.
                notify_kaleta_error(exc)
                return
            except Exception as exc:
                ui.notify(
                    t("settings.security_token_create_failed", error=str(exc)),
                    type="negative",
                )
                return

            label_input.value = ""
            created_token["value"] = raw
            token_field.value = raw
            token_dialog.open()
            ui.notify(t("settings.security_token_created"), type="positive")
            tokens_table.refresh()

        ui.button(
            t("settings.security_create_token"),
            icon="add",
            on_click=_create_token,
        ).props("color=primary").classes("mb-6")

        @ui.refreshable
        async def tokens_table() -> None:
            async def _load(session: Any) -> list[Any]:
                return await ApiTokenService(session).list_tokens(user_id=user_id)

            tokens = await with_session(_load)
            if not tokens:
                ui.label(t("settings.security_no_tokens")).classes("text-slate-400 text-sm")
                return

            cols = [
                {
                    "name": "label",
                    "label": t("settings.security_col_label"),
                    "field": "label",
                    "align": "left",
                },
                {
                    "name": "created",
                    "label": t("settings.security_col_created"),
                    "field": "created",
                    "align": "left",
                },
                {
                    "name": "last_used",
                    "label": t("settings.security_col_last_used"),
                    "field": "last_used",
                    "align": "left",
                },
                {
                    "name": "status",
                    "label": t("settings.security_col_status"),
                    "field": "status",
                    "align": "left",
                },
                {
                    "name": "actions",
                    "label": "",
                    "field": "id",
                    "align": "right",
                },
            ]
            rows = [
                {
                    "id": token.id,
                    "label": token.label,
                    "created": token.created_at.strftime("%Y-%m-%d %H:%M"),
                    "last_used": (
                        token.last_used_at.strftime("%Y-%m-%d %H:%M")
                        if token.last_used_at
                        else t("settings.security_never_used")
                    ),
                    "status": (
                        t("settings.security_status_active")
                        if token.is_active
                        else t("settings.security_status_revoked")
                    ),
                    "revoked": not token.is_active,
                }
                for token in tokens
            ]
            table = (
                ui.table(columns=cols, rows=rows, row_key="id")
                .classes("w-full")
                .props("flat dense")
            )

            async def _revoke(token_id: int) -> None:
                if not await mfa_step_up(user_id):
                    return

                async def _do_revoke(session: Any) -> None:
                    await ApiTokenService(session).revoke_token(
                        token_id=token_id,
                        user_id=user_id,
                        mfa_verified_at=mfa_verified_at(),
                    )

                try:
                    await with_session(_do_revoke)
                except KaletaError as exc:
                    # The factor may have been switched on in another tab since
                    # the step-up check above said it was off.
                    notify_kaleta_error(exc)
                    return
                ui.notify(t("settings.security_token_revoked"), type="positive")
                tokens_table.refresh()

            revoke_label = html.escape(t("settings.security_token_revoke"), quote=True)
            table.add_slot(
                "body-cell-actions",
                f"""
                <q-td :props="props">
                  <q-btn v-if="!props.row.revoked"
                         flat dense round icon="block" size="sm"
                         color="negative" aria-label="{revoke_label}"
                         @click="$emit('revoke', props.row)" />
                </q-td>
                """,
            )
            table.on("revoke", lambda e: _revoke(int(e.args["id"])))

        await tokens_table()
