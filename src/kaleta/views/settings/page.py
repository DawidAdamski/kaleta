# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings page — routing, layout, and tab wiring."""

from __future__ import annotations

from nicegui import ui

from kaleta.i18n import t
from kaleta.spa import SETTINGS_PORTED_TABS, SETTINGS_TABS, settings_tab
from kaleta.views.layout import page_layout
from kaleta.views.settings.delete_account_section import render_delete_account_section


async def settings_page(*, tab: str = "") -> None:
    """``tab`` opens that tab first (``?tab=security`` after a recovery-code sign-in)."""
    with page_layout(t("settings.title")):
        ui.label(t("settings.title")).classes("text-2xl font-bold")

        # A ported tab is a link to the SPA's page of it; NiceGUI keeps the others.
        with ui.tabs().classes("w-full") as tabs:
            for name, icon in SETTINGS_TABS:
                ui.tab(name, label=t(f"settings.tab_{name}"), icon=icon)
        tabs.on_value_change(
            lambda event: (
                ui.navigate.to(f"/settings/{event.value}")
                if event.value in SETTINGS_PORTED_TABS
                else None
            )
        )

        with ui.tab_panels(tabs, value=settings_tab(tab)).classes("w-full"):
            with ui.tab_panel("security"):
                # Unreachable: every ?tab= goes to the SPA's Security panel. Kept empty
                # until lane L5 removes this page.
                pass
            with ui.tab_panel("household"):
                # Unreachable: every ?tab= goes to the SPA, whose Household panel has no
                # account deletion until lane L5 ports it. Kept for L5 to move.
                await render_delete_account_section()
