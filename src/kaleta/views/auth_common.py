# SPDX-License-Identifier: AGPL-3.0-or-later
"""Shared auth page chrome — a two-panel split (artboard 3f).

A single-user self-hosted app does not need a card floating in a centred
viewport. The form sits on the sand ground at the left under the wordmark;
an ink panel at the right carries one line of copy and three counts read
from the ledger. Below ``md`` the panel is gone and the form has the screen.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from nicegui import ui

from kaleta.i18n import t
from kaleta.observability import app_version as _app_version
from kaleta.views.page_head import install_page_head
from kaleta.views.theme import (
    ACCENT_TEXT,
    AUTH_FIELD,
    AUTH_FIELD_LABEL,
    AUTH_FOOT,
    AUTH_PANEL,
    AUTH_SUBTITLE,
    AUTH_TITLE,
    BUTTON_INK_WIDE,
    ERROR_SLOT,
    ERROR_SLOT_EMPTY,
    INK,
    PAGE_SHELL,
    apply_brand,
)

logger = logging.getLogger(__name__)

#: Every control on an auth page is at least this tall. On a phone the form
#: is the whole screen, and a 40px field in the middle of it is a target the
#: thumb has to aim at.
AUTH_CONTROL = "min-h-[48px]"

#: The licence the foot of the form column names beside the version. Spelled
#: out rather than read from the metadata: `pyproject` carries the SPDX
#: expression, and "AGPL-3.0-or-later" is not what a login page should say.
LICENCE = "AGPL-3.0"


def app_version() -> str:
    """The `v`-prefixed app version — the same string the drawer's foot carries.

    Defers to the one resolver (``kaleta.observability.app_version``); only
    the `v` prefix is added here, at the view call site.
    """
    return f"v{_app_version()}"


def auth_field(
    label_key: str,
    *,
    password: bool = False,
    password_toggle_button: bool = False,
    autocomplete: str | None = None,
    input_type: str | None = None,
) -> ui.input:
    """One field with its name above it, the way artboard `3f` draws them.

    Quasar floats a label inside the control; the artboard sets it outside as
    an eyebrow, which is what lets the field itself be a plain box.

    ``autocomplete`` tells a password manager what the field is for, in the
    words of the HTML standard (``username``, ``new-password``…).
    ``input_type`` picks the phone's keyboard (``email``).
    """
    with ui.column().classes("w-full gap-0"):
        ui.label(t(label_key)).classes(AUTH_FIELD_LABEL)
        field = (
            ui.input(password=password, password_toggle_button=password_toggle_button)
            .props("borderless")
            .classes(f"{AUTH_FIELD} w-full")
        )
        # Quasar's own label is what a screen reader reads; the eyebrow is
        # type on the page and announces nothing.
        field.props["aria-label"] = t(label_key)
        if autocomplete is not None:
            field.props["autocomplete"] = autocomplete
            field.props["name"] = label_key.rsplit(".", 1)[-1]
        if input_type is not None:
            field.props["type"] = input_type
    return field


def auth_account_hint(email: str) -> None:
    """Tell a password manager whose new password this is, where no field says so.

    Out of sight rather than ``type=hidden``, which password managers skip.
    """
    hint = (
        ui.element("input")
        .props(
            'type="text" name="username" autocomplete="username" readonly'
            ' tabindex="-1" aria-hidden="true"'
        )
        .style("position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)")
    )
    hint.props["value"] = email


def auth_error_slot() -> Callable[[str], None]:
    """The reserved strip for a message, and the one call that fills it.

    Artboard `3f` draws a failed login as a tinted box with an icon, always
    occupying its line: showing and hiding it moved the button down under the
    pointer at the moment the user was clicking it again, which is how a
    second attempt became a misclick. With nothing to say it keeps its height
    and drops its clothes, so the page is not carrying a pink box that says
    nothing.

    ``role=alert`` has a screen reader say the message when it changes; that
    works because the strip itself is always on the page.
    """
    with ui.row().classes(f"{ERROR_SLOT} {ERROR_SLOT_EMPTY} w-full").props("role=alert") as slot:
        ui.icon("error_outline")
        label = ui.label("")

    def say(message: str) -> None:
        label.set_text(message)
        slot.classes(
            add=ERROR_SLOT_EMPTY if not message else "",
            remove="" if not message else ERROR_SLOT_EMPTY,
        )

    return say


def auth_link(label_key: str, target: str) -> ui.link:
    """A quiet secondary way off an auth page (sign up, forgot password)."""
    return ui.link(t(label_key), target).classes(
        f"{ACCENT_TEXT} text-sm no-underline hover:underline {AUTH_CONTROL} flex items-center"
    )


def auth_action(label_key: str, on_click: Callable[[], Any]) -> ui.button:
    """``auth_link``'s look for something that acts in place rather than navigates.

    A real button (screen readers and keyboards treat it as one), dressed as
    the quiet secondary line so the submit button stays the page's one action.
    """
    return (
        ui.button(t(label_key), on_click=on_click, color=None)
        .props("flat dense no-caps padding=0")
        .classes(f"{ACCENT_TEXT} text-sm hover:underline {AUTH_CONTROL}")
    )


def auth_submit(label_key: str, on_click: Callable[[], Any] | None = None) -> ui.button:
    """The one button on an auth page: ink, full width, and no icon.

    Without ``on_click`` it submits the ``submit_form`` it sits in.

    On artboard `3f` the accent belongs to the wordmark alone, and a page
    with a single action needs no mark to say which one it is.
    """
    return (
        ui.button(t(label_key), on_click=on_click, color=None)
        .props(f"unelevated no-caps type={'submit' if on_click is None else 'button'}")
        .classes(f"w-full {AUTH_CONTROL} {BUTTON_INK_WIDE}")
    )


async def auth_page_shell(title_key: str, subtitle_key: str) -> ui.column:
    """Paint the split and return the column the page's form goes into."""
    install_page_head(dark=False)
    apply_brand()
    ui.query("body").classes(PAGE_SHELL)
    # NiceGUI pads its content wrapper by 1rem, which would leave the ink
    # panel floating 16px short of every edge. This page is the panel.
    ui.query(".nicegui-content").classes("p-0 gap-0")

    with ui.row().classes("w-full min-h-screen no-wrap gap-0 items-stretch"):
        # The wordmark at the top, the form in the middle, the version at the
        # foot: artboard `3f` spaces the column with two equal flexible gaps
        # rather than centring the lot.
        with ui.column().classes("flex-1 min-w-0 p-8 md:py-16 md:px-[60px] gap-0"):
            with ui.row().classes("items-center gap-[11px]"):
                ui.icon("account_balance_wallet", size="26px").classes(ACCENT_TEXT)
                ui.label("Kaleta").classes(f"{INK} text-[21px] font-semibold tracking-tight")
            ui.element("div").classes("flex-1 min-h-[36px]")
            with ui.column().classes("w-full max-w-[340px] gap-0") as form_column:
                ui.label(t(title_key)).classes(AUTH_TITLE).props('role="heading" aria-level="1"')
                ui.label(t(subtitle_key)).classes(f"{AUTH_SUBTITLE} mt-2.5 mb-8")
            ui.element("div").classes("flex-1 min-h-[36px]")
            ui.label(f"{app_version()} · {LICENCE}").classes(AUTH_FOOT)

        _side_panel()

    return form_column


def _side_panel() -> None:
    """The ink panel: one line about the app.

    Bottom-aligned, as artboard `3f` draws it — the copy sits on the foot of
    the panel, not in the middle of an empty one. The artboard's counts of
    what is in the database are gone (ADR-38): nobody has signed in yet, so
    there is no family to count, and no family's counts are a stranger's.
    """
    with ui.column().classes(
        f"{AUTH_PANEL} w-[37%] max-w-[560px] flex-none justify-end gap-0 py-16 px-10"
    ):
        ui.label(t("auth.panel_copy")).classes("text-[15px] leading-[1.7]")
