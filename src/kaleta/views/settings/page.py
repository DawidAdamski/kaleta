# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings page — routing, layout, and tab wiring."""

from __future__ import annotations

from nicegui import ui

from kaleta.i18n import t
from kaleta.spa import SETTINGS_PORTED_TABS, SETTINGS_TABS, settings_tab
from kaleta.views.layout import page_layout
from kaleta.views.settings.about_tab import render_about_tab
from kaleta.views.settings.delete_account_section import render_delete_account_section
from kaleta.views.settings.history_tab import render_history_tab
from kaleta.views.settings.household_tab import render_household_tab
from kaleta.views.settings.import_tab import render_import_tab
from kaleta.views.settings.notifications_tab import render_notifications_tab
from kaleta.views.settings.privacy_tab import render_privacy_tab
from kaleta.views.settings.security_tab import render_security_tab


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
            with ui.tab_panel("notifications"):
                await render_notifications_tab()
            with ui.tab_panel("privacy"):
                await render_privacy_tab()
            with ui.tab_panel("import"):
                await render_import_tab()
            with ui.tab_panel("security"):
                await render_security_tab()
            with ui.tab_panel("household"):
                await render_household_tab()
                # Until wave B ports it with this tab: the Data tab is the SPA's now.
                await render_delete_account_section()
            with ui.tab_panel("history"):
                await render_history_tab()
            with ui.tab_panel("about"):
                render_about_tab()
