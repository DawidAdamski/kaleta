# SPDX-License-Identifier: AGPL-3.0-or-later
"""Selectors of the Budgets page (``/budgets``: Overview, Realization, Plan).

One place for them, so that a test says what it does and this class says how the
page is reached. The Plan tab is the annual grid of artboard `2c`; a cell is found by
its ``data-plan-cell`` key (``<category id>-<month>``), which the Realization tab's
pencil also aims at.
"""

from __future__ import annotations

import re

from playwright.sync_api import Locator, Page, expect

MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


class BudgetsPage:
    """The Budgets page of one browser tab."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        self.base_url = base_url

    def open(self, tab: str | None = None) -> None:
        query = f"?tab={tab}" if tab else ""
        self.page.goto(f"{self.base_url}/budgets{query}")

    def tab(self, name: str) -> Locator:
        return self.page.get_by_role("tab", name=name, exact=True)

    # ── The month and year both tabs look at ──────────────────────────────
    @property
    def year_select(self) -> Locator:
        return self.page.locator("[data-period-year]")

    @property
    def month_select(self) -> Locator:
        return self.page.locator("[data-period-month]")

    def pick(self, select: Locator, option: str) -> None:
        select.click()
        menu_item = self.page.locator(".q-menu .q-item").filter(has_text=re.compile(rf"^{option}$"))
        menu_item.first.click()

    def pick_year(self, year: int) -> None:
        self.pick(self.year_select, str(year))
        expect(self.year_select).to_have_value(str(year))

    def pick_month(self, month: int) -> None:
        self.pick(self.month_select, MONTHS[month - 1])
        expect(self.month_select).to_have_value(MONTHS[month - 1])

    # ── The Plan tab ──────────────────────────────────────────────────────
    def plan_panel(self) -> Locator:
        return self.page.locator(".q-tab-panel").filter(has=self.page.locator("[data-plan-cell]"))

    def year_chip(self, year: int) -> Locator:
        """A year's chip; they stand on the page's title row while Plan is open."""
        return self.page.locator("[data-plan-years]").get_by_role(
            "button", name=str(year), exact=True
        )

    def plan_row(self, category: str) -> Locator:
        """A category's plan line with its actual line and reference lines under it."""
        return self.page.locator(".k-plan-row").filter(has_text=category).first

    def plan_cell(self, category_id: int, month: int) -> Locator:
        return self.page.locator(f'[data-plan-cell="{category_id}-{month}"]')

    def recurring_cell(self, category: str) -> Locator:
        """The Month column of a category: one amount for all twelve months."""
        return self.plan_row(category).locator(".cursor-pointer").first

    def row_actions(self, category: str) -> Locator:
        return self.page.get_by_role("button", name=f"Row actions: {category}")

    @property
    def dialog(self) -> Locator:
        return self.page.get_by_role("dialog")

    def amount_field(self, label: str = "Amount") -> Locator:
        return self.dialog.get_by_label(label)

    def open_cell(self, category_id: int, month: int) -> Locator:
        self.plan_cell(category_id, month).click()
        expect(self.dialog).to_be_visible(timeout=5000)
        return self.dialog

    def set_cell(self, category_id: int, month: int, amount: str) -> None:
        """Type an amount into one month and save it with the button."""
        dialog = self.open_cell(category_id, month)
        field = self.amount_field()
        field.fill(amount)
        dialog.get_by_role("button", name="Save").click()
        expect(dialog).to_be_hidden(timeout=5000)

    def copy_forward(self) -> Locator:
        return self.page.get_by_role("button", name="Copy forward")

    def expect_refused(self, dialog: Locator) -> None:
        """The dialog stays open and says why it did not save, at the field."""
        expect(dialog.locator(".q-field--error")).to_be_visible(timeout=5000)
        expect(dialog).to_be_visible()
