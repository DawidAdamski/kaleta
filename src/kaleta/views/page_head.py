# SPDX-License-Identifier: AGPL-3.0-or-later
"""What every page puts in its ``<head>``: language, PWA tags, theme, dark start."""

from __future__ import annotations

from functools import cache

from nicegui import app, ui

from kaleta.i18n import available_languages
from kaleta.pwa import GROUND_DARK, pwa_head
from kaleta.views.theme import theme_css

#: NiceGUI always sends the light scheme, and the dark class arrives only when
#: its JavaScript has run. Until then these two stand in. Quasar puts one of the
#: two classes on ``<body>`` as it mounts, so the rule ends there by itself and
#: never fights the toggle.
_DARK_START = (
    (
        "<script>"
        'document.getElementById("nicegui-color-scheme").setAttribute("content", "dark");'
        "</script>"
    ),
    f"<style>body:not(.body--light):not(.body--dark){{background-color:{GROUND_DARK}}}</style>",
)


@cache
def _languages() -> frozenset[str]:
    """The shipped language codes; they cannot change while the app runs."""
    return frozenset(available_languages())


def page_head_html(stored_language: str, *, dark: bool) -> list[str]:
    """The parts of the head, in order.

    The language is set by a script because NiceGUI fixes ``lang`` per page
    function, and Kaleta's language is the user's. Only a shipped code is ever
    written into it.
    """
    language = stored_language if stored_language in _languages() else "en"
    return [
        f'<script>document.documentElement.lang = "{language}";</script>',
        pwa_head(dark=dark),
        f"<style>{theme_css()}</style>",
        *(_DARK_START if dark else ()),
    ]


def install_page_head(*, dark: bool) -> None:
    """Add the head to the page being built, in the signed-in user's language."""
    for part in page_head_html(app.storage.user.get("language", "en"), dark=dark):
        ui.add_head_html(part)
