# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Accounts page as a member uses it: every selector the tests need for it."""

from __future__ import annotations

from playwright.sync_api import Locator, Page, expect


class AccountsPage:
    """Opens ``/accounts``. The tests say what a member sees, whichever stack draws it."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        page.goto(f"{base_url}/accounts")
        expect(self.add_button).to_be_visible(timeout=20000)

    @property
    def add_button(self) -> Locator:
        return self.page.get_by_role("button", name="Add Account")

    @property
    def dialog(self) -> Locator:
        return self.page.get_by_role("dialog")

    @property
    def rows(self) -> Locator:
        return self.page.get_by_role("row").filter(has=self.page.get_by_role("cell"))

    def row(self, name: str) -> Locator:
        return self.rows.filter(has=self.page.get_by_text(name, exact=True))

    def group(self, label: str) -> Locator:
        """One fold of the list, with its heading."""
        return (
            self.page.get_by_role("main")
            .locator(".q-expansion-item")
            .filter(has=self.page.locator(".q-item").get_by_text(label, exact=True))
        )

    def fold_or_unfold(self, label: str) -> None:
        self.group(label).locator(".q-item").first.click()

    def group_by(self, choice: str) -> None:
        self.page.locator(".q-btn-toggle").get_by_role("button", name=choice, exact=True).click()

    def open_add(self) -> None:
        self.add_button.click()
        expect(self.dialog).to_be_visible()

    def open_edit(self, name: str) -> None:
        self.row(name).get_by_role("button", name="Edit", exact=True).click()
        expect(self.dialog).to_be_visible()

    def open_delete(self, name: str) -> None:
        self.row(name).get_by_role("button", name="Delete", exact=True).click()
        expect(self.dialog).to_be_visible()

    def field(self, label: str) -> Locator:
        return self.dialog.get_by_label(label)

    def choose(self, field: str, option: str) -> None:
        self.dialog.locator(".q-select").filter(has_text=field).click()
        self.page.get_by_role("option", name=option, exact=True).click()

    def save(self) -> None:
        self.dialog.get_by_role("button", name="Save").click()

    def save_and_close(self) -> None:
        self.save()
        expect(self.dialog).to_have_count(0)
