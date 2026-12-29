# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for the dashboard's grid: moving a widget, and widgets that load on their own.

Covers: KAL-DSH-008, KAL-DSH-013, KAL-DSH-019
"""

from __future__ import annotations

import time

from playwright.sync_api import Page, expect

from tests.e2e.dashboard import DESKTOP, PHONE, DashboardPage


def test_alt_arrow_moves_a_widget_and_the_move_is_kept(page: Page, base_url: str) -> None:
    """Covers: KAL-DSH-008, KAL-DSH-019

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


def _hold_widget_data(page: Page, seconds: float) -> None:
    """Every request under ``/api/v1/dashboard/`` but the layout's answers ``seconds`` late.

    In the page, around ``fetch``: a route handler that sleeps would stop the
    test's own thread with it.
    """
    page.add_init_script(
        """(() => {
          const ms = MS;
          const real = window.fetch;
          window.fetch = async (input, init) => {
            const url = typeof input === 'string' ? input : input.url;
            if (/\\/api\\/v1\\/dashboard\\/(?!layout)/.test(url)) {
              await new Promise((done) => setTimeout(done, ms));
            }
            return real(input, init);
          };
        })();""".replace("MS", str(int(seconds * 1000)))
    )


def test_a_slow_widget_holds_up_no_other(page: Page, base_url: str) -> None:
    """Covers: KAL-DSH-013

    Every widget's data is held back for three seconds, all but the layout's:
    the grid is drawn with every widget in it well before any of them answers.
    On a phone the Watch band's figures wait, and the bands around them do not.
    """
    _hold_widget_data(page, 3)
    dashboard = DashboardPage(page, base_url)
    page.set_viewport_size(DESKTOP)
    started = time.monotonic()
    page.goto(f"{base_url}/")
    expect(dashboard.cell("net_worth_trend")).to_be_attached(timeout=10000)
    assert time.monotonic() - started < 2.5
    assert len(dashboard.order()) == 13

    page.set_viewport_size(PHONE)
    started = time.monotonic()
    page.goto(f"{base_url}/")
    expect(dashboard.band("latest").locator("[data-widget-id]")).to_be_attached(timeout=10000)
    expect(dashboard.band("watch").locator("[data-watch-loading]")).to_be_visible()
    assert time.monotonic() - started < 2.5
    expect(dashboard.band("watch").get_by_text("Net Worth", exact=True)).to_be_visible(
        timeout=10000
    )
