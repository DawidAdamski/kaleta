# SPDX-License-Identifier: AGPL-3.0-or-later
"""Driving the dashboard's grid, bands and Customize dialog from e2e tests.

The selectors are the page's data attributes (``data-widget-id`` with
``data-cols`` and ``data-rows`` on each cell of ``#dash-grid``, ``data-band`` on
each phone band, ``data-customize-row`` on each row of the dialog), roles and
visible text, so that the same tests hold the NiceGUI page and its port.
"""

from __future__ import annotations

import re

from playwright.sync_api import Locator, Page, expect

DESKTOP = {"width": 1360, "height": 900}
PHONE = {"width": 390, "height": 844}

#: Where a layout is saved: the NiceGUI page's own route, or the API.
LAYOUT_SAVE = re.compile(r"(/_dashboard/layout|/api/v1/dashboard/layout(/reset)?)$")


class DashboardPage:
    """The dashboard of one page, wide or narrow."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        self.base_url = base_url

    def open(self, viewport: dict[str, int] = DESKTOP) -> DashboardPage:
        self.page.set_viewport_size(viewport)
        self.page.goto(f"{self.base_url}/")
        if viewport["width"] >= 768:
            self.wait_for_grid()
        else:
            self.page.wait_for_selector("[data-band]", timeout=20000)
        return self

    @property
    def grid(self) -> Locator:
        return self.page.locator("#dash-grid")

    def cell(self, widget_id: str) -> Locator:
        return self.page.locator(f'#dash-grid [data-widget-id="{widget_id}"]')

    def band(self, band: str) -> Locator:
        return self.page.locator(f'[data-band="{band}"]')

    def wait_for_grid(self) -> None:
        """Until the grid holds the same cells three polls running.

        The NiceGUI page streams its widgets in one by one, so a count read
        too early is a count of the ones that have arrived.
        """
        self.page.wait_for_function(
            """() => {
              const grid = document.getElementById('dash-grid');
              if (!grid) return false;
              const n = grid.querySelectorAll('[data-widget-id]').length;
              const s = window.__kaletaGridSettle || {count: -1, stable: 0};
              s.stable = n > 0 && n === s.count ? s.stable + 1 : 0;
              s.count = n;
              window.__kaletaGridSettle = s;
              return s.stable >= 3;
            }""",
            polling=200,
            timeout=30000,
        )

    def order(self) -> list[str]:
        ids: list[str] = self.page.locator("#dash-grid [data-widget-id]").evaluate_all(
            "els => els.map(e => e.dataset.widgetId)"
        )
        return ids

    def size(self, widget_id: str) -> str:
        cell = self.cell(widget_id)
        return f"{cell.get_attribute('data-cols')}x{cell.get_attribute('data-rows')}"

    def move_with_keyboard(self, widget_id: str, key: str) -> None:
        """Alt+Arrow on a focused cell, and the save it sends."""
        cell = self.cell(widget_id)
        cell.focus()
        with self.page.expect_response(LAYOUT_SAVE) as info:
            self.page.keyboard.press(f"Alt+{key}")
        assert info.value.ok, "the layout was not saved"

    def open_customize(self) -> Locator:
        self.page.get_by_role("button", name="Customize").click()
        dialog = self.page.get_by_role("dialog")
        expect(dialog.get_by_text("Customize Dashboard", exact=True)).to_be_visible(timeout=5000)
        return dialog

    def customize_row(self, dialog: Locator, widget_id: str) -> Locator:
        return dialog.locator(f'[data-customize-row="{widget_id}"]')

    def toggle(self, dialog: Locator, widget_id: str) -> None:
        self.customize_row(dialog, widget_id).get_by_role("checkbox").click()

    def press_in_dialog(self, dialog: Locator, name: str) -> None:
        """A button of the dialog that saves; then the grid as it is after the save."""
        with self.page.expect_response(LAYOUT_SAVE) as info:
            dialog.get_by_role("button", name=name).click()
        assert info.value.ok, f"{name} did not save"
        expect(dialog).to_be_hidden(timeout=10000)
        self.page.wait_for_load_state("load")
        self.wait_for_grid()

    def reset_widgets(self) -> None:
        """Put the shared session's dashboard back at its defaults."""
        self.press_in_dialog(self.open_customize(), "Reset widgets")

    def edit_layout(self) -> None:
        """Edit layout on; the grid's widgets drag and resize."""
        self.page.get_by_role("button", name="Edit layout").click()
        expect(self.page.get_by_role("button", name="Done")).to_be_visible(timeout=5000)

    def resize(self, widget_id: str) -> str:
        """The widget's next size, by its resize button, once it is saved."""
        button = self.cell(widget_id).get_by_role("button", name="Cycle to next size")
        with self.page.expect_response(LAYOUT_SAVE) as info:
            button.click()
        assert info.value.ok, "the layout was not saved"
        return self.size(widget_id)
