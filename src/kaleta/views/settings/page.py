# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings page — routing, layout, and tab wiring."""

from __future__ import annotations

from typing import Any

from nicegui import app, ui

from kaleta.i18n import t
from kaleta.services import AccountService, CurrencyRateService, with_session
from kaleta.views.layout import page_layout
from kaleta.views.settings.about_tab import render_about_tab
from kaleta.views.settings.appearance_tab import render_appearance_tab
from kaleta.views.settings.data_tab import render_data_tab
from kaleta.views.settings.features_tab import render_features_tab
from kaleta.views.settings.general_tab import render_general_tab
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
    ) -> tuple[str, list[str], list[tuple[str, str]], dict[int, str]]:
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
        account_options = {account.id: account.name for account in accounts}
        return default_currency, foreign_currencies, relevant_pairs, account_options

    _, foreign_currencies, relevant_pairs, account_options = await with_session(_load_data_context)

    with page_layout(t("settings.title")):
        ui.label(t("settings.title")).classes("text-2xl font-bold")

        with ui.tabs().classes("w-full") as tabs:
            general_tab = ui.tab("general", label=t("settings.tab_general"), icon="tune")
            appearance_tab = ui.tab(
                "appearance", label=t("settings.tab_appearance"), icon="palette"
            )
            features_tab = ui.tab("features", label=t("settings.tab_features"), icon="toggle_on")
            notifications_tab = ui.tab(
                "notifications", label=t("settings.tab_notifications"), icon="notifications"
            )
            privacy_tab = ui.tab("privacy", label=t("settings.tab_privacy"), icon="shield")
            import_tab = ui.tab("import", label=t("settings.tab_import"), icon="upload_file")
            data_tab = ui.tab("data", label=t("settings.tab_data"), icon="storage")
            security_tab = ui.tab("security", label=t("settings.tab_security"), icon="security")
            household_tab = ui.tab("household", label=t("settings.tab_household"), icon="group")
            history_tab = ui.tab("history", label=t("settings.tab_history"), icon="history")
            about_tab = ui.tab("about", label=t("settings.tab_about"), icon="info")

        names = {
            "general",
            "appearance",
            "features",
            "notifications",
            "privacy",
            "import",
            "data",
            "security",
            "household",
            "history",
            "about",
        }
        opening = tab if tab in names else "general"
        with ui.tab_panels(tabs, value=opening).classes("w-full"):
            with ui.tab_panel(general_tab):
                render_general_tab(account_options=account_options)
            with ui.tab_panel(appearance_tab):
                render_appearance_tab()
            with ui.tab_panel(features_tab):
                render_features_tab()
            with ui.tab_panel(notifications_tab):
                await render_notifications_tab()
            with ui.tab_panel(privacy_tab):
                await render_privacy_tab()
            with ui.tab_panel(import_tab):
                await render_import_tab()
            with ui.tab_panel(data_tab):
                await render_data_tab(
                    default_currency=default_currency,
                    foreign_currencies=foreign_currencies,
                    relevant_pairs=relevant_pairs,
                )
            with ui.tab_panel(security_tab):
                await render_security_tab()
            with ui.tab_panel(household_tab):
                await render_household_tab()
            with ui.tab_panel(history_tab):
                await render_history_tab()
            with ui.tab_panel(about_tab):
                render_about_tab()
