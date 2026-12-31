# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings page — routing, layout, and tab wiring."""

from __future__ import annotations

from typing import Any

from nicegui import app, ui

from kaleta.i18n import t
from kaleta.services import AccountService, CurrencyRateService, with_session
from kaleta.spa import SETTINGS_PORTED_TABS, SETTINGS_TABS, settings_tab
from kaleta.views.layout import page_layout
from kaleta.views.settings.about_tab import render_about_tab
from kaleta.views.settings.data_tab import render_data_tab
from kaleta.views.settings.history_tab import render_history_tab
from kaleta.views.settings.household_tab import render_household_tab
from kaleta.views.settings.import_tab import render_import_tab
from kaleta.views.settings.notifications_tab import render_notifications_tab
from kaleta.views.settings.privacy_tab import render_privacy_tab
from kaleta.views.settings.security_tab import render_security_tab


async def settings_page(*, tab: str = "") -> None:
    """``tab`` opens that tab first (``?tab=security`` after a recovery-code sign-in)."""
    default_currency: str = app.storage.user.get("currency", "PLN")

    async def _load_data_context(
        session: Any,
    ) -> tuple[list[str], list[tuple[str, str]]]:
        accounts = await AccountService(session).list()
        rate_svc = CurrencyRateService(session)
        rate_pairs = await rate_svc.list_pairs()
        account_currencies = {account.currency for account in accounts}
        foreign_currencies = sorted(c for c in account_currencies if c != default_currency)
        relevant_pairs = rate_svc.build_relevant_pairs(
            default_currency,
            account_currencies,
            rate_pairs,
        )
        return foreign_currencies, relevant_pairs

    foreign_currencies, relevant_pairs = await with_session(_load_data_context)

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
            with ui.tab_panel("data"):
                await render_data_tab(
                    default_currency=default_currency,
                    foreign_currencies=foreign_currencies,
                    relevant_pairs=relevant_pairs,
                )
            with ui.tab_panel("security"):
                await render_security_tab()
            with ui.tab_panel("household"):
                await render_household_tab()
            with ui.tab_panel("history"):
                await render_history_tab()
            with ui.tab_panel("about"):
                render_about_tab()
