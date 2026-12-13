# SPDX-License-Identifier: AGPL-3.0-or-later
"""A real ``<form>``: what password managers look for, and what makes Enter submit."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from nicegui import ui


def submit_form(on_submit: Callable[[], Any]) -> ui.element:
    """A form that calls ``on_submit`` and never posts anything itself.

    It needs one button with ``type=submit`` inside. Enter in any field then
    submits, so a field must not have an Enter handler of its own: one key
    press would submit twice.
    """
    # `novalidate`: the messages are Kaleta's own, translated, not the browser's.
    form = ui.element("form").classes("w-full flex flex-col gap-4").props("novalidate")
    # No arguments: the handler reads the fields, the event has nothing to add.
    form.on("submit.prevent", on_submit, args=[])
    # On Enter Quasar moves the focus from the field to the submit button. The
    # person who mistyped is still in the field, so it stays there.
    form.on("click.capture", js_handler="(e) => { e.qAvoidFocus = true; }")
    return form
