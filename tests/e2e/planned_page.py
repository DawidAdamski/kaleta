# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Planned Transactions page as a member uses it: every selector the tests need for it."""

from __future__ import annotations

from playwright.sync_api import Locator, Page, expect

from tests.e2e.ledger import labelled_select, pick_open_menu_option


class PlannedPage:
    """Opens ``/planned``. The tests say what a member sees, whichever stack draws it."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        page.goto(f"{base_url}/planned")
        expect(self.add_button).to_be_visible(timeout=20000)

    @property
    def add_button(self) -> Locator:
        return self.page.get_by_role("button", name="Add Planned")

    @property
    def dialog(self) -> Locator:
        return self.page.get_by_role("dialog")

    @property
    def rows(self) -> Locator:
        return self.page.get_by_role("row").filter(has=self.page.get_by_role("cell"))

    def row(self, name: str) -> Locator:
        return self.rows.filter(has=self.page.get_by_role("cell", name=name, exact=True))

    def press(self, name: str, button: str) -> None:
        """One of a row's buttons: "Switch on or off", "Post due", "Edit" or "Delete"."""
        self.row(name).get_by_role("button", name=button, exact=True).click()

    def open_add(self) -> Locator:
        self.add_button.click()
        expect(self.dialog).to_be_visible(timeout=5000)
        return self.dialog

    def open_edit(self, name: str) -> Locator:
        expect(self.row(name)).to_have_count(1, timeout=5000)
        self.press(name, "Edit")
        expect(self.dialog).to_be_visible(timeout=5000)
        return self.dialog

    def delete(self, name: str) -> None:
        expect(self.row(name)).to_have_count(1, timeout=5000)
        self.press(name, "Delete")
        expect(self.dialog).to_be_visible(timeout=5000)
        self.dialog.get_by_role("button", name="Delete").click()

    def select(self, label: str) -> Locator:
        return labelled_select(self.dialog, label)

    def choose(self, label: str, option: str) -> None:
        """Open the dialog's select ``label`` and pick ``option`` in it."""
        self.select(label).click()
        pick_open_menu_option(self.page, option)

    def fill(self, *, name: str, amount: str, account: str) -> None:
        """What every plan needs: a name, an amount and an account."""
        self.dialog.get_by_label("Name").fill(name)
        self.dialog.get_by_label("Amount").fill(amount)
        self.choose("Account", account)

    def save(self) -> None:
        self.dialog.get_by_role("button", name="Save").click()

    def dates(self, *, start: str, end: str) -> None:
        """The first and the last day of a plan, as ``YYYY-MM-DD``."""
        self.dialog.get_by_label("Start date").fill(start)
        self.dialog.get_by_label("End date (optional)").fill(end)

    def cell(self, name: str, column: str) -> Locator:
        """What the row of plan ``name`` says under the heading ``column``."""
        expect(self.row(name)).to_have_count(1, timeout=5000)
        headings = self.page.get_by_role("columnheader").all_text_contents()
        index = [heading.strip() for heading in headings].index(column)
        return self.row(name).get_by_role("cell").nth(index)

    @property
    def drift_card(self) -> Locator:
        """The card of plans whose latest payment came in at another price."""
        return self.page.get_by_role("region", name="Price changes")
