# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Dashboard Customization.

Covers: KAL-DSH-001, KAL-DSH-002, KAL-DSH-003, KAL-DSH-004

Drives the two reset buttons in the Customize dialog against a dashboard
that has one widget switched off and one widget resized away from its
default, and a stored layout that still names the seven KPI widgets.
"""

from __future__ import annotations

from playwright.sync_api import Page, expect

from tests.e2e.dashboard import DashboardPage

#: The seven single-figure KPI widgets a pre-restyle profile still stores.
_LEGACY_KPIS = (
    "total_balance",
    "month_income",
    "month_expenses",
    "month_net",
    "predicted_30d",
    "net_worth",
    "savings_rate_kpi",
)


def test_reset_layout_then_reset_widgets(page: Page, base_url: str) -> None:
    """Covers: KAL-DSH-001, KAL-DSH-002

    Reset layout restores sizes while leaving a disabled widget disabled;
    Reset widgets brings the disabled widget back at its default size.
    """
    dashboard = DashboardPage(page, base_url).open()
    expect(dashboard.cell("cashflow_chart")).to_have_attribute("data-cols", "4")

    # ── Given: net_worth_trend toggled off ────────────────────────────────
    dialog = dashboard.open_customize()
    dashboard.toggle(dialog, "net_worth_trend")
    dashboard.press_in_dialog(dialog, "Save")
    expect(dashboard.cell("net_worth_trend")).to_have_count(0)

    # ── Given: cashflow_chart resized 4x2 -> 4x3 -> 2x2 ───────────────────
    dashboard.edit_layout()
    assert dashboard.resize("cashflow_chart") == "4x3"
    assert dashboard.resize("cashflow_chart") == "2x2"
    dashboard.open()
    expect(dashboard.cell("cashflow_chart")).to_have_attribute("data-cols", "2")
    expect(dashboard.cell("cashflow_chart")).to_have_attribute("data-rows", "2")
    expect(dashboard.cell("net_worth_trend")).to_have_count(0)

    # ── KAL-DSH-001: Reset layout ─────────────────────────────────────────
    dashboard.press_in_dialog(dashboard.open_customize(), "Reset layout")
    expect(dashboard.cell("cashflow_chart")).to_have_attribute("data-cols", "4")
    expect(dashboard.cell("cashflow_chart")).to_have_attribute("data-rows", "2")
    # The disabled widget stays disabled — that is the whole point of the split.
    expect(dashboard.cell("net_worth_trend")).to_have_count(0)

    # ── KAL-DSH-002: Reset widgets ────────────────────────────────────────
    dashboard.reset_widgets()
    expect(dashboard.cell("net_worth_trend")).to_have_attribute("data-cols", "4")
    expect(dashboard.cell("net_worth_trend")).to_have_attribute("data-rows", "2")
    expect(dashboard.cell("cashflow_chart")).to_have_attribute("data-cols", "4")


def test_reset_layout_honours_unsaved_toggle(page: Page, base_url: str) -> None:
    """Covers: KAL-DSH-003

    Reset layout reads the live checkboxes, not the snapshot the dialog
    opened with, so a toggle made without saving first is not discarded.
    """
    dashboard = DashboardPage(page, base_url).open()
    expect(dashboard.cell("net_worth_trend")).to_have_count(1)

    dialog = dashboard.open_customize()
    dashboard.toggle(dialog, "net_worth_trend")
    dashboard.press_in_dialog(dialog, "Reset layout")

    expect(dashboard.cell("net_worth_trend")).to_have_count(0)
    expect(dashboard.cell("cashflow_chart")).to_have_attribute("data-cols", "4")

    dashboard.reset_widgets()
    expect(dashboard.cell("net_worth_trend")).to_have_count(1)


def test_legacy_kpi_layout_migrates_to_merged_cards(page: Page, base_url: str) -> None:
    """Covers: KAL-DSH-004

    Stores the pre-restyle layout — the seven single-figure KPI widgets —
    through the API, then loads the dashboard twice: once to see them replaced
    by the two merged cards in the place the first of them held, once to prove
    the migration does not stack up.
    """
    dashboard = DashboardPage(page, base_url).open()
    legacy = [{"id": wid, "cols": 2, "rows": 1} for wid in _LEGACY_KPIS]
    saved = page.evaluate(
        """async (entries) => {
          const session = await (await fetch('/api/v1/session')).json();
          const response = await fetch('/api/v1/dashboard/layout', {
            method: 'PUT',
            headers: {'Content-Type': 'application/json', 'X-Kaleta-CSRF': session.csrf_token},
            body: JSON.stringify({entries}),
          });
          return response.status;
        }""",
        [{"id": "cashflow_chart", "cols": 4, "rows": 2}, *legacy],
    )
    assert saved == 200

    for _ in range(2):
        dashboard.open()
        assert dashboard.order() == ["cashflow_chart", "balance_card", "month_card"]
        for wid in _LEGACY_KPIS:
            expect(page.locator(f'[data-widget-id="{wid}"]')).to_have_count(0)

    dashboard.reset_widgets()
    expect(dashboard.cell("net_worth_trend")).to_have_count(1)
