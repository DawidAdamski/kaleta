# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Category Management.

Covers: KAL-CAT-001, KAL-CAT-002, KAL-CAT-003, KAL-CAT-004, KAL-CAT-005,
KAL-CAT-006, KAL-CAT-007, KAL-CAT-008, KAL-CAT-009, KAL-CAT-010, KAL-CAT-011,
KAL-CAT-012, KAL-CAT-013, KAL-CAT-014, KAL-CAT-015

``CategoriesPage`` holds every selector. A subcategory added from its parent's row
has a file of its own, ``test_categories_add.py``, and so have the templates.
"""

from __future__ import annotations

import re
import time
from collections.abc import Iterator

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e.seed_helpers import (
    delete_account,
    delete_categories_starting,
    delete_category,
    delete_transaction,
    get_transaction,
    seed_account,
    seed_category,
    seed_transaction,
)

#: The categories of the scenarios; the family has others, of other files.
NO_PARENT = "— None (top-level) —"
FOOD = "KAL Food"
SHOPPING = "KAL Shopping"
TRANSPORT = "KAL Transport"


@pytest.fixture(autouse=True)
def none_of_our_categories(base_url: str) -> Iterator[None]:
    delete_categories_starting("KAL ")
    yield
    delete_categories_starting("KAL ")


class CategoriesPage:
    """The Categories page as a member uses it."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        page.goto(f"{base_url}/categories")
        expect(page.get_by_role("button", name="Add Category")).to_be_visible(timeout=20000)

    @property
    def dialog(self) -> Locator:
        return self.page.get_by_role("dialog")

    def group(self, name: str) -> Locator:
        """The card of the Income or the Expense tree."""
        heading = self.page.locator(".k-heading", has_text=name)
        return self.page.get_by_role("main").locator(".q-card").filter(has=heading)

    def row(self, name: str, *, group: str = "Expense") -> Locator:
        """The rows of the categories called ``name``."""
        named = self.page.get_by_text(name, exact=True)
        return self.group(group).locator(".k-cat-row").filter(has=named)

    def under(self, parent: str) -> list[str] | None:
        """The subcategories drawn below ``parent``, or ``None`` when it is no root here."""
        rows = (
            self.group("Expense")
            .locator(".k-cat-row")
            .evaluate_all(
                """rows => rows.map(row => {
                const copy = row.cloneNode(true);
                copy.querySelectorAll('i, button').forEach(part => part.remove());
                const sub = row.querySelector('.k-subcat-label') !== null;
                return [sub, copy.textContent.trim()];
            })"""
            )
        )
        names: list[str] | None = None
        for is_sub, name in rows:
            if is_sub and names is not None:
                names.append(name)
            elif not is_sub and names is not None:
                break
            elif not is_sub and name == parent:
                names = []
        return names

    def expect_under(self, parent: str, children: list[str] | None) -> None:
        """Wait until ``parent`` has exactly ``children``, in that order."""
        deadline = time.monotonic() + 5
        while self.under(parent) != children and time.monotonic() < deadline:
            self.page.wait_for_timeout(50)
        assert self.under(parent) == children

    def open_add(self, group: str) -> None:
        self.group(group).get_by_role("button", name=f"Add {group} category").click()
        expect(self.dialog).to_contain_text("Add Category")
        expect(self.name).to_have_value("")

    def open_edit(self, name: str) -> None:
        self.row(name).get_by_role("button", name="Edit").click()
        expect(self.dialog).to_contain_text("Edit Category")
        expect(self.name).to_have_value(name)

    @property
    def name(self) -> Locator:
        return self.dialog.get_by_label("Name")

    def choose(self, field: str, option: str) -> None:
        """Pick ``option`` by typing its name, as a member can on any Quasar select.

        A long list opens at the current value and draws only what is in sight;
        scrolling it under a loaded e2e run sometimes never drew the option. The
        select's own keyboard search moves to the option and scrolls the list there.
        """
        self.dialog.get_by_label(field).click()
        expect(self.page.get_by_role("option").first).to_be_visible()
        if option == NO_PARENT:
            # The list's first entry, and its dash is not a key the search can take.
            self.page.keyboard.press("Home")
        else:
            self.page.keyboard.type(option)
        wanted = self.page.get_by_role("option", name=option, exact=True)
        expect(wanted).to_have_class(re.compile(r"q-manual-focusable--focused"))
        self.page.keyboard.press("Enter")
        expect(self.page.get_by_role("option")).to_have_count(0)

    def save(self) -> None:
        self.dialog.get_by_role("button", name="Save").click()

    def save_and_close(self) -> None:
        self.save()
        expect(self.dialog).to_have_count(0)

    def cancel(self) -> None:
        self.dialog.get_by_role("button", name="Cancel").click()
        expect(self.dialog).to_have_count(0)

    def ask_to_delete(self, name: str) -> None:
        self.row(name).get_by_role("button", name="Delete").click()
        expect(self.dialog).to_contain_text(f'Delete category "{name}"?')

    def confirm_delete(self) -> None:
        self.dialog.get_by_role("button", name="Delete").click()
        expect(self.dialog).to_have_count(0)


@pytest.fixture
def account_id(base_url: str) -> Iterator[int]:
    account = seed_account("KAL Category Account")
    yield account
    delete_account(account)


def test_add_and_rename(page: Page, base_url: str) -> None:
    """Covers: KAL-CAT-001, KAL-CAT-002, KAL-CAT-003, KAL-CAT-009"""
    categories = CategoriesPage(page, base_url)
    categories.open_add("Expense")
    categories.name.fill(FOOD)
    categories.save_and_close()
    categories.expect_under(FOOD, [])
    expect(page.get_by_text("Category created.")).to_be_visible()

    seed_category(TRANSPORT)
    page.reload()
    for parent in (FOOD, TRANSPORT):
        categories.open_add("Expense")
        categories.name.fill("Other")
        categories.choose("Parent category", parent)
        categories.save_and_close()
        categories.expect_under(parent, ["Other"])
    categories.expect_under(FOOD, ["Other"])

    categories.open_edit(FOOD)
    categories.name.fill("KAL Groceries & Food")
    categories.save_and_close()
    categories.expect_under("KAL Groceries & Food", ["Other"])
    categories.expect_under(FOOD, None)
    expect(page.get_by_text("Category updated.")).to_be_visible()


def test_move_and_promote_keep_the_transactions(page: Page, base_url: str, account_id: int) -> None:
    """Covers: KAL-CAT-004, KAL-CAT-005"""
    food = seed_category(FOOD)
    seed_category(SHOPPING)
    groceries = seed_category("KAL Groceries", parent_id=food)
    transaction = seed_transaction(account_id, groceries, 12.50)
    categories = CategoriesPage(page, base_url)
    categories.expect_under(FOOD, ["KAL Groceries"])

    categories.open_edit("KAL Groceries")
    categories.choose("Parent category", SHOPPING)
    categories.save_and_close()
    categories.expect_under(SHOPPING, ["KAL Groceries"])
    categories.expect_under(FOOD, [])
    assert get_transaction(transaction)["category_id"] == groceries

    categories.open_edit("KAL Groceries")
    categories.choose("Parent category", NO_PARENT)
    categories.save_and_close()
    categories.expect_under("KAL Groceries", [])
    categories.expect_under(SHOPPING, [])
    assert get_transaction(transaction)["category_id"] == groceries
    delete_transaction(transaction)


def test_delete(page: Page, base_url: str, account_id: int) -> None:
    """Covers: KAL-CAT-006, KAL-CAT-007, KAL-CAT-008"""
    food = seed_category(FOOD)
    seed_category("KAL Snacks", parent_id=food)
    groceries = seed_category("KAL Groceries", parent_id=food)
    transactions = [seed_transaction(account_id, category, 5) for category in (food, groceries)]
    categories = CategoriesPage(page, base_url)

    categories.ask_to_delete("KAL Snacks")
    expect(categories.dialog).to_contain_text(
        "Its budgets and categorisation rules will also be deleted. "
        "Transactions stay, without a category."
    )
    expect(categories.dialog).not_to_contain_text("subcategories")
    categories.cancel()
    categories.expect_under(FOOD, ["KAL Groceries", "KAL Snacks"])
    categories.ask_to_delete("KAL Snacks")
    categories.confirm_delete()
    categories.expect_under(FOOD, ["KAL Groceries"])
    expect(page.get_by_text("Category deleted.")).to_be_visible()

    categories.ask_to_delete(FOOD)
    expect(categories.dialog).to_contain_text(
        "Its subcategories will also be deleted, with all their budgets and categorisation "
        "rules. Transactions stay, without a category."
    )
    categories.confirm_delete()
    categories.expect_under(FOOD, None)
    expect(categories.row("KAL Groceries")).to_have_count(0)
    for transaction in transactions:
        assert get_transaction(transaction)["category_id"] is None
        delete_transaction(transaction)


def test_a_root_name_is_taken_once_per_type(page: Page, base_url: str) -> None:
    """Covers: KAL-CAT-010, KAL-CAT-012"""
    seed_category(FOOD)
    categories = CategoriesPage(page, base_url)
    categories.open_add("Expense")
    categories.name.fill(FOOD)
    categories.save()
    expect(categories.dialog).to_contain_text(f'There is already a category named "{FOOD}" here.')
    categories.cancel()
    expect(categories.row(FOOD)).to_have_count(1)

    categories.open_add("Income")
    categories.name.fill(FOOD)
    categories.save_and_close()
    expect(categories.row(FOOD, group="Income")).to_have_count(1)
    expect(categories.row(FOOD)).to_have_count(1)


def test_what_does_not_fit_the_tree_is_refused_in_the_form(page: Page, base_url: str) -> None:
    """Covers: KAL-CAT-013, KAL-CAT-015"""
    food = seed_category(FOOD)
    seed_category("KAL Groceries", parent_id=food)
    shopping = seed_category(SHOPPING)
    categories = CategoriesPage(page, base_url)

    # Its own name is not offered, and one with subcategories stays a root.
    categories.open_edit(FOOD)
    categories.dialog.get_by_label("Parent category").click()
    expect(page.get_by_role("option", name=SHOPPING)).to_be_visible()
    expect(page.get_by_role("option", name=FOOD)).to_have_count(0)
    page.get_by_role("option", name=SHOPPING).click()
    categories.save()
    expect(categories.dialog).to_contain_text("it cannot become a subcategory")
    # The other type has other parents, and the subcategories keep theirs.
    categories.choose("Type", "Income")
    categories.save()
    expect(categories.dialog).to_contain_text("The subcategories have the other type.")
    categories.cancel()

    # A parent deleted meanwhile: said at its field, and nothing is added as a root.
    categories.row(SHOPPING).get_by_role("button", name="Add subcategory").click()
    categories.name.fill("KAL Orphan")
    delete_category(shopping)
    categories.save()
    expect(categories.dialog).to_contain_text("The chosen parent category no longer exists.")
    categories.cancel()
    page.reload()
    categories.expect_under(FOOD, ["KAL Groceries"])
    expect(categories.row(SHOPPING)).to_have_count(0)
    expect(categories.row("KAL Orphan")).to_have_count(0)


def test_a_blank_name_is_refused(page: Page, base_url: str) -> None:
    """Covers: KAL-CAT-001 — and Escape leaves the form without a trace."""
    categories = CategoriesPage(page, base_url)
    categories.open_add("Expense")
    categories.name.fill("   ")
    categories.save()
    expect(page.get_by_text("Name is required.")).to_be_visible()
    expect(categories.dialog).to_be_visible()
    page.keyboard.press("Escape")
    expect(categories.dialog).to_have_count(0)


def test_categories_page_renders_subscription_tree(page: Page, base_url: str) -> None:
    """Covers: KAL-CAT-011, KAL-CAT-014

    Opening /categories must render the Subscriptions root and its direct
    children without a server-side MissingGreenlet crash.

    The tree a family has depends on whether the Subscriptions page has been
    opened yet: that page files the purpose children and retires the unused
    "Monthly" and "Yearly" the migration shipped. Opening it first makes the
    tree the one every family ends up with, whatever ran before this test.
    """
    page.goto(f"{base_url}/wizard/subscriptions")
    # The panel shows its list once the tree is set up.
    expect(page.get_by_text("All subscriptions", exact=True)).to_be_visible(timeout=10000)
    categories = CategoriesPage(page, base_url)

    main = page.get_by_role("main")
    expect(main.get_by_text("Categories", exact=True).first).to_be_visible(timeout=5000)
    expect(main.get_by_text("Subscriptions", exact=True)).to_be_visible(timeout=5000)
    expect(main.get_by_text("Streaming", exact=True)).to_be_visible(timeout=5000)
    expect(main.get_by_text("Other", exact=True)).to_be_visible(timeout=5000)
    expect(main.get_by_text("Monthly", exact=True)).to_have_count(0)
    # The root of the tracker offers no delete; what is under it does.
    root = categories.row("Subscriptions")
    expect(root.get_by_role("button", name="Edit")).to_be_visible()
    expect(root.get_by_role("button", name="Delete")).to_have_count(0)
    expect(categories.row("Streaming").get_by_role("button", name="Delete")).to_be_visible()
