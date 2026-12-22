# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Auto-categorisation Rules.

Covers: KAL-RUL-001, KAL-RUL-002, KAL-RUL-005, KAL-RUL-006, KAL-RUL-007, KAL-RUL-008,
KAL-RUL-009, KAL-RUL-011, KAL-RUL-012

``RulesPage`` holds every selector of ``/rules``. Each test has categories of its own;
deleting one deletes its rules too (the foreign key cascades).
"""

from __future__ import annotations

import csv
import re
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e.ledger import ledger_row, search_ledger
from tests.e2e.pages import on_import_page
from tests.e2e.seed_helpers import (
    delete_category,
    delete_rule,
    get_or_seed_category,
    seed_account,
    seed_category,
    seed_income_category,
    seed_rule,
)


def _scroll_menu_to(page: Page, menu: Locator, target: Locator) -> None:
    """Scroll a virtualised Quasar menu until *target* renders in the DOM.

    Quasar virtualises long option lists: an option far down the list is not in
    the DOM at all until the menu is scrolled to it, and both the account list
    and the category list grow with every row the suite seeds.
    """
    for _ in range(40):
        if target.count() > 0:
            return
        menu.hover()
        page.mouse.wheel(0, 400)
        page.wait_for_timeout(50)


def _select_option(page: Page, label: str, option: str) -> None:
    page.locator(".q-select").filter(has_text=label).click()
    menu = page.locator(".q-menu").last
    expect(menu).to_be_visible(timeout=5000)
    target = menu.get_by_text(option, exact=True)
    _scroll_menu_to(page, menu, target)
    target.click()


def _account_option(name: str, currency: str = "PLN") -> str:
    return f"{name} ({currency})"


class RulesPage:
    """The Rules page as a member uses it."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        page.goto(f"{base_url}/rules")
        expect(self.add_button).to_be_visible(timeout=20000)

    @property
    def add_button(self) -> Locator:
        return self.page.get_by_role("button", name="Add Rule")

    @property
    def dialog(self) -> Locator:
        return self.page.get_by_role("dialog")

    def row(self, pattern: str) -> Locator:
        return self.page.get_by_role("row").filter(
            has=self.page.get_by_role("cell", name=pattern, exact=True)
        )

    def patterns(self) -> Locator:
        """The first cell of every row, from the top."""
        return self.page.get_by_role("main").locator("tbody tr td:first-child")

    def open_add(self) -> None:
        self.add_button.click()
        expect(self.dialog).to_contain_text("Add Rule")

    def open_edit(self, pattern: str) -> None:
        self.row(pattern).get_by_role("button", name="Edit").click()
        expect(self.dialog).to_contain_text("Edit Rule")

    def field(self, label: str) -> Locator:
        return self.dialog.get_by_label(label, exact=True)

    @property
    def active(self) -> Locator:
        return self.dialog.get_by_role("switch", name="Active")

    @property
    def category(self) -> Locator:
        return self.dialog.locator(".q-select").filter(has_text="Category")

    def open_categories(self) -> Locator:
        self.category.click()
        menu = self.page.locator(".q-menu").last
        expect(menu).to_be_visible()
        return menu

    def category_option(self, menu: Locator, label: str) -> Locator:
        option = menu.get_by_text(label, exact=True)
        _scroll_menu_to(self.page, menu, option)
        return option

    def pick_category(self, label: str) -> None:
        # Typed, as the picker is meant to be used: the suite's categories make a
        # list whose option, unfiltered, may not be drawn at all.
        self.category.click()
        self.category.fill(label)
        menu = self.page.locator(".q-menu").last
        menu.get_by_role("option", name=label, exact=True).click()

    def save(self) -> None:
        self.dialog.get_by_role("button", name="Save").click()

    def save_and_close(self) -> None:
        self.save()
        expect(self.dialog).to_have_count(0)

    def cancel(self) -> None:
        self.dialog.get_by_role("button", name="Cancel").click()
        expect(self.dialog).to_have_count(0)


@pytest.fixture
def groceries(base_url: str) -> Iterator[int]:
    """A root category, with a name no template has: a template's comes as "Parent → Child"."""
    category_id = seed_category("Groceries RUL")
    yield category_id
    delete_category(category_id)


def test_create_categorisation_rule(page: Page, base_url: str, groceries: int) -> None:
    """Covers: KAL-RUL-001"""
    rules = RulesPage(page, base_url)
    rules.open_add()
    rules.field("Pattern").fill("LIDL RUL001")
    rules.pick_category("Groceries RUL")
    rules.save_and_close()

    expect(rules.row("LIDL RUL001")).to_contain_text("Groceries RUL")
    expect(rules.row("LIDL RUL001")).to_contain_text("Yes")
    expect(page.get_by_text("Rule created.")).to_be_visible()


def test_rule_category_picker_shows_the_tree(page: Page, base_url: str) -> None:
    """Covers: KAL-RUL-005"""
    root_id = seed_category("Transport RUL005")
    seed_category("Fuel RUL005", parent_id=root_id)
    try:
        rules = RulesPage(page, base_url)
        rules.open_add()
        menu = rules.open_categories()
        # The child is labelled with its root, not as a bare orphan name.
        expect(rules.category_option(menu, "Transport RUL005 → Fuel RUL005")).to_be_visible()
        # The root is still selectable on its own line.
        expect(rules.category_option(menu, "Transport RUL005")).to_be_visible()
    finally:
        delete_category(root_id)


def test_edit_a_rule(page: Page, base_url: str, groceries: int) -> None:
    """Covers: KAL-RUL-006, KAL-RUL-009 — a higher priority also moves the rule up."""
    alcohol = seed_category("Alcohol RUL")
    try:
        # Rules other tests left behind have a priority of 0.
        seed_rule("ŻABKA RUL006", groceries, priority=20)
        seed_rule("LIDL RUL006", groceries, priority=10)
        rules = RulesPage(page, base_url)
        expect(rules.patterns().first).to_have_text("ŻABKA RUL006")
        rules.open_edit("LIDL RUL006")
        expect(rules.field("Pattern")).to_have_value("LIDL RUL006")
        expect(rules.field("Priority")).to_have_value("10")
        expect(rules.field("Category")).to_have_value("Groceries RUL")
        expect(rules.active).to_be_checked()

        rules.field("Pattern").fill("LIDL ALKOHOLE")
        rules.pick_category("Alcohol RUL")
        rules.active.click()
        rules.field("Priority").fill("30")
        rules.save_and_close()

        expect(page.get_by_text("Rule updated.")).to_be_visible()
        expect(rules.row("LIDL RUL006")).to_have_count(0)
        for text in ("Alcohol RUL", "No", "30"):
            cell = rules.row("LIDL ALKOHOLE").get_by_role("cell", name=text, exact=True)
            expect(cell).to_be_visible()
        expect(rules.patterns().nth(0)).to_have_text("LIDL ALKOHOLE")
        expect(rules.patterns().nth(1)).to_have_text("ŻABKA RUL006")
    finally:
        delete_category(alcohol)


def test_delete_a_rule(page: Page, base_url: str, groceries: int) -> None:
    """Covers: KAL-RUL-007 — and nothing goes without the confirmation."""
    seed_rule("LIDL RUL007", groceries)
    rules = RulesPage(page, base_url)
    question = 'Delete rule "LIDL RUL007" → Groceries RUL?'
    rules.row("LIDL RUL007").get_by_role("button", name="Delete").click()
    expect(rules.dialog).to_contain_text(question)
    rules.cancel()
    expect(rules.row("LIDL RUL007")).to_have_count(1)

    rules.row("LIDL RUL007").get_by_role("button", name="Delete").click()
    rules.dialog.get_by_role("button", name="Delete").click()
    expect(rules.row("LIDL RUL007")).to_have_count(0)
    expect(page.get_by_text("Rule deleted.")).to_be_visible()


def test_a_rule_needs_a_pattern_and_a_category(page: Page, base_url: str, groceries: int) -> None:
    """Covers: KAL-RUL-008"""
    rules = RulesPage(page, base_url)
    rules.open_add()
    rules.field("Pattern").fill("   ")
    rules.save()
    expect(page.get_by_text("Pattern is required.")).to_be_visible()
    rules.field("Pattern").fill("LIDL RUL008")
    rules.save()
    expect(page.get_by_text("Category is required.")).to_be_visible()

    rules.pick_category("Groceries RUL")
    rules.save_and_close()
    expect(rules.row("LIDL RUL008")).to_have_count(1)


def test_find_a_category_by_typing(page: Page, base_url: str) -> None:
    """Covers: KAL-RUL-011"""
    root_id = seed_category("Transport RUL011")
    seed_category("Fuel RUL011", parent_id=root_id)
    try:
        rules = RulesPage(page, base_url)
        rules.open_add()
        rules.field("Pattern").fill("ORLEN RUL011")
        rules.field("Category").press_sequentially("fuel rul011")
        expect(page.get_by_role("option")).to_have_text(["Transport RUL011 → Fuel RUL011"])
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
        expect(rules.field("Category")).to_have_value("Transport RUL011 → Fuel RUL011")
        rules.save_and_close()
        expect(rules.row("ORLEN RUL011")).to_contain_text("Fuel RUL011")
    finally:
        delete_category(root_id)


def test_saving_a_rule_that_is_gone(page: Page, base_url: str, groceries: int) -> None:
    """Covers: KAL-RUL-012"""
    rule_id = seed_rule("LIDL RUL012", groceries)
    rules = RulesPage(page, base_url)
    rules.open_edit("LIDL RUL012")
    delete_rule(rule_id)
    rules.save_and_close()
    expect(page.get_by_text(f"Categorisation rule {rule_id} not found.")).to_be_visible()
    expect(rules.row("LIDL RUL012")).to_have_count(0)


def _import_step(page: Page, step: int) -> None:
    """Walk the import wizard to *step* — it shows one at a time."""
    page.keyboard.press("Escape")
    # Clickable only once the server has the choices that reach it; a click
    # sent before the last option's websocket message lands is dropped.
    node = page.locator(f'[data-step="{step}"]')
    expect(node).to_have_class(re.compile(r"cursor-pointer"), timeout=5000)
    node.click()
    expect(page.locator(f'[data-step-panel="{step}"]')).to_be_visible(timeout=5000)


def test_rules_apply_during_csv_import(page: Page, base_url: str) -> None:
    """Covers: KAL-RUL-002

    Given a rule mapping "LIDL" to "Groceries"
    When I import a CSV containing a LIDL transaction
    Then the imported transaction is pre-categorised "Groceries"
    """
    account_name = "Rules Import Account"
    expense_default = "Other Expenses Rules E2E"
    income_cat = "Other Income Rules E2E"
    groceries = "Groceries"

    seed_account(account_name)
    seed_category(expense_default)
    seed_income_category(income_cat)
    groceries_id = get_or_seed_category(groceries)
    seed_rule("LIDL", groceries_id)

    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["date", "amount", "description"])
        writer.writerow(["2024-03-15", "-45.00", "LIDL Warszawa"])
        csv_path = Path(fh.name)

    try:
        page.goto(f"{base_url}/import")
        on_import_page(page)

        page.locator('input[type="file"]').set_input_files(str(csv_path))
        expect(page.locator("[data-page-eyebrow]")).to_contain_text(csv_path.name, timeout=5000)

        # The import page is a wizard: settings on step 4, the import itself
        # from the preview's footer on step 5.
        _import_step(page, 4)
        _select_option(page, "Target account", _account_option(account_name))
        _select_option(page, "Default expense category", expense_default)
        _select_option(page, "Default income category", income_cat)

        _import_step(page, 5)
        expect(
            page.locator('[data-step-panel="5"]').get_by_text("LIDL Warszawa", exact=False).first
        ).to_be_visible(timeout=5000)
        page.locator("[data-import-run]").click()
        # The heading renders for a failed run too, so the claim is the
        # file's own line in the summary.
        expect(page.locator('[data-step-panel="6"]')).to_contain_text(
            re.compile(r"\b1 imported"), timeout=10000
        )

        page.goto(f"{base_url}/transactions")
        search_ledger(page, "LIDL")
        expect(ledger_row(page, "LIDL Warszawa").first).to_be_visible(timeout=10000)
        row = page.locator(".q-table tbody tr").filter(has_text="LIDL Warszawa")
        expect(row.get_by_text("Groceries").first).to_be_visible(timeout=5000)
    finally:
        csv_path.unlink(missing_ok=True)
