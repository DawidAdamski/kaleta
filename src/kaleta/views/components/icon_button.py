# SPDX-License-Identifier: AGPL-3.0-or-later
"""A button that shows only an icon, and says what it does."""

from __future__ import annotations

from nicegui import ui
from nicegui.events import ClickEventArguments, Handler


def icon_button(
    icon: str,
    label: str,
    on_click: Handler[ClickEventArguments] | None = None,
    *,
    color: str | None = "primary",
    tooltip: bool = True,
) -> ui.button:
    """An icon-only button named ``label`` for screen readers.

    ``label`` is also its tooltip, unless ``tooltip`` is off.
    """
    button = ui.button(icon=icon, on_click=on_click, color=color)
    # As a value, not as props text: a quote in a translation would end the text.
    button.props["aria-label"] = label
    if tooltip:
        button.tooltip(label)
    return button
