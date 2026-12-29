# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for the dashboard's grid: moving a widget from the keyboard.

Covers: KAL-DSH-008
"""

from __future__ import annotations

from playwright.sync_api import Page

from tests.e2e.dashboard import DashboardPage


def test_alt_arrow_moves_a_widget_and_the_move_is_kept(page: Page, base_url: str) -> None:
    """Covers: KAL-DSH-008

    A widget with the focus moves one place with Alt+ArrowDown, and the page
    keeps the new order: it is there after a reload. Alt+ArrowUp moves it back.
    """
    dashboard = DashboardPage(page, base_url).open()
    before = dashboard.order()
    assert before[:2] == ["balance_card", "month_card"], before

    dashboard.move_with_keyboard("balance_card", "ArrowDown")

    dashboard.open()
    moved = dashboard.order()
    assert moved[:2] == ["month_card", "balance_card"], moved
    assert sorted(moved) == sorted(before), (before, moved)

    dashboard.move_with_keyboard("balance_card", "ArrowUp")
    dashboard.open()
    assert dashboard.order() == before
