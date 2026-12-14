# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Interaction feedback — Enter in a dialog.

Covers: KAL-UIX-006
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Iterator
from decimal import Decimal

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e.seed_helpers import (
    delete_categories_starting,
    get_account,
    list_budgets,
    list_planned_transactions,
    seed_account,
    seed_category,
    seed_institution,
)

YEAR = datetime.date.today().year


@pytest.fixture(autouse=True)
def no_categories_left_behind(base_url: str) -> Iterator[None]:
    """Category lists show only their first rows, and later tests pick theirs from those."""
    yield
    delete_categories_starting("Enter ")


def _open(page: Page, url: str, button: str) -> Locator:
    """The dialog that ``button`` opens on the page at ``url``."""
    page.goto(url)
    page.get_by_role("button", name=button).first.click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible(timeout=5000)
    return dialog


def _open_cell(page: Page, base_url: str, category_id: int) -> Locator:
    """The budget plan's dialog for January of ``category_id``."""
    page.goto(f"{base_url}/budgets?tab=plan")
    page.locator(f'[data-plan-cell="{category_id}-1"]').click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible(timeout=5000)
    return dialog


def _january(category_id: int) -> list[Decimal]:
    """What is stored for January of this year, one entry per budget row."""
    return [
        Decimal(str(b["amount"])) for b in list_budgets(YEAR, 1) if b["category_id"] == category_id
    ]


def test_enter_saves_a_category_once(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-006"""
    dialog = _open(page, f"{base_url}/categories", "Add Category")
    dialog.get_by_label("Name").fill("Enter Category E2E")
    dialog.get_by_label("Name").press("Enter")

    expect(dialog).to_be_hidden(timeout=5000)
    page.reload()
    expect(page.get_by_text("Enter Category E2E", exact=True)).to_have_count(1)


def test_holding_enter_saves_once(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-006 — a held key repeats, the save does not."""
    dialog = _open(page, f"{base_url}/accounts", "Add Account")
    dialog.get_by_label("Name").fill("Held Enter E2E")
    page.keyboard.down("Enter")
    for _ in range(5):
        page.keyboard.down("Enter")
    page.keyboard.up("Enter")

    expect(dialog).to_be_hidden(timeout=5000)
    page.reload()
    expect(page.get_by_text("Held Enter E2E", exact=True)).to_have_count(1)


def test_enter_saves_a_budget_cell_once(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-006"""
    category_id = seed_category("Enter Cell E2E")
    dialog = _open_cell(page, base_url, category_id)
    dialog.get_by_label("Amount").fill("250")
    dialog.get_by_label("Amount").press("Enter")

    expect(dialog).to_be_hidden(timeout=5000)
    assert _january(category_id) == [Decimal("250.00")]


def test_enter_rounds_the_amount_like_the_save_button(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-006

    A number field rounds when it loses the focus, and Enter leaves it there.
    """
    category_id = seed_category("Enter Rounding E2E")
    dialog = _open_cell(page, base_url, category_id)
    dialog.get_by_label("Amount").fill("12.346")
    dialog.get_by_label("Amount").press("Enter")

    expect(dialog).to_be_hidden(timeout=5000)
    assert _january(category_id) == [Decimal("12.35")]


def test_enter_saves_the_same_amount_for_all_months(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-006"""
    category_id = seed_category("Enter Monthly E2E")
    page.goto(f"{base_url}/budgets?tab=plan")
    row = page.locator(".nicegui-row").filter(has_text="Enter Monthly E2E").last
    row.locator(".cursor-pointer").first.click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Monthly amount").fill("30.004")
    dialog.get_by_label("Monthly amount").press("Enter")

    expect(dialog).to_be_hidden(timeout=5000)
    assert _january(category_id) == [Decimal("30.00")]


def test_enter_spreads_a_yearly_total(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-006"""
    category_id = seed_category("Enter Yearly E2E")
    page.goto(f"{base_url}/budgets?tab=plan")
    page.get_by_role("button", name="Row actions: Enter Yearly E2E").click()
    page.locator(".q-menu").get_by_text("Set from yearly total").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Yearly total").fill("1200")
    dialog.get_by_label("Yearly total").press("Enter")

    expect(dialog).to_be_hidden(timeout=5000)
    assert _january(category_id) == [Decimal("100.00")]


def test_enter_saves_an_edited_category(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-006"""
    seed_category("Enter Edit E2E")
    page.goto(f"{base_url}/categories")
    row = page.locator(".k-cat-row").filter(has_text="Enter Edit E2E")
    row.get_by_role("button").nth(1).click()  # add a subcategory, edit, delete
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_label("Name")).to_have_value("Enter Edit E2E")
    dialog.get_by_label("Name").fill("Enter Edited E2E")
    dialog.get_by_label("Name").press("Enter")

    expect(dialog).to_be_hidden(timeout=5000)
    expect(page.get_by_text("Enter Edited E2E", exact=True)).to_have_count(1)
    expect(page.get_by_text("Enter Edit E2E", exact=True)).to_have_count(0)


def test_enter_saves_an_edited_institution(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-006"""
    seed_institution("Enter Bank E2E")
    page.goto(f"{base_url}/institutions")
    card = page.locator(".q-card").filter(has_text="Enter Bank E2E")
    card.get_by_role("button").first.click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_label("Name")).to_have_value("Enter Bank E2E")
    dialog.get_by_label("Name").fill("Enter Bank Two E2E")
    dialog.get_by_label("Name").press("Enter")

    expect(dialog).to_be_hidden(timeout=5000)
    expect(page.get_by_text("Enter Bank Two E2E", exact=True)).to_have_count(1)


def test_enter_rounds_a_new_accounts_balance(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-006"""
    dialog = _open(page, f"{base_url}/accounts", "Add Account")
    dialog.get_by_label("Name").fill("Enter Opening E2E")
    dialog.get_by_label("Balance").fill("7.126")
    dialog.get_by_label("Balance").press("Enter")

    expect(dialog).to_be_hidden(timeout=5000)
    row = page.locator(".nicegui-row").filter(has_text="Enter Opening E2E")
    expect(row.filter(has_text="7.13 PLN").last).to_be_visible()


def test_enter_rounds_an_edited_balance(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-006"""
    account_id = seed_account("Enter Balance E2E")
    page.goto(f"{base_url}/accounts")
    row = page.locator(".nicegui-row").filter(has_text="Enter Balance E2E")
    # Innermost row that also holds the buttons: edit, then delete.
    row.filter(has=page.get_by_role("button")).last.get_by_role("button").first.click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible(timeout=5000)
    dialog.get_by_label("Balance").fill("10.126")
    dialog.get_by_label("Balance").press("Enter")

    expect(dialog).to_be_hidden(timeout=5000)
    assert Decimal(str(get_account(account_id)["balance"])) == Decimal("10.13")


@pytest.mark.parametrize(
    ("path", "button", "field", "name"),
    [
        ("accounts", "Add Account", "Name", "Enter Account E2E"),
        ("institutions", "Add Institution", "Name", "Enter Institution E2E"),
        ("payees", "Add Payee", "Name", "Enter Payee E2E"),
        ("tags", "Add Tag", "Tag name", "Enter Tag E2E"),
    ],
)
def test_enter_saves_the_other_dialogs(
    page: Page, base_url: str, path: str, button: str, field: str, name: str
) -> None:
    """Covers: KAL-UIX-006"""
    dialog = _open(page, f"{base_url}/{path}", button)
    dialog.get_by_label(field).first.fill(name)
    dialog.get_by_label(field).first.press("Enter")

    expect(dialog).to_be_hidden(timeout=5000)
    page.reload()
    expect(page.get_by_role("main").get_by_text(name, exact=True)).to_have_count(1)


def test_enter_in_a_planned_payment(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-006

    Enter chooses an option and adds a line without saving; from a one-line
    field it saves.
    """
    seed_account("Enter Planned Account E2E")
    dialog = _open(page, f"{base_url}/planned", "Add Planned")
    dialog.get_by_label("Name").fill("Enter Planned E2E")

    frequency = dialog.locator(".q-select").filter(has_text="Frequency")
    expect(frequency).to_contain_text("Monthly")
    frequency.click()
    expect(page.locator(".q-menu")).to_be_visible()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    expect(page.locator(".q-menu")).to_have_count(0)
    expect(frequency).not_to_contain_text("Monthly")
    expect(dialog).to_be_visible()

    notes = dialog.get_by_label("Description")
    notes.fill("first")
    notes.press("Enter")
    notes.press_sequentially("second")
    expect(notes).to_have_value("first\nsecond")
    expect(dialog).to_be_visible()
    assert not [p for p in list_planned_transactions() if p["name"] == "Enter Planned E2E"]

    dialog.get_by_label("Amount").fill("49.006")
    dialog.get_by_label("Amount").press("Enter")
    expect(dialog).to_be_hidden(timeout=5000)
    saved = [p for p in list_planned_transactions() if p["name"] == "Enter Planned E2E"]
    assert [Decimal(str(p["amount"])) for p in saved] == [Decimal("49.01")]


@pytest.mark.parametrize(
    ("path", "button"),
    [
        ("institutions", "Add Institution"),
        ("tags", "Add Tag"),
        ("planned", "Add Planned"),
    ],
)
def test_only_the_save_button_submits(page: Page, base_url: str, path: str, button: str) -> None:
    """Covers: KAL-UIX-006 — icon, colour and date pickers must not save the dialog."""
    dialog = _open(page, f"{base_url}/{path}", button)
    buttons = dialog.locator("form button")
    expect(buttons.filter(has_text=re.compile("Save"))).to_have_attribute("type", "submit")
    # A <button> without a type is a submit button, so this reads the property.
    submitting = buttons.evaluate_all(
        "(all) => all.filter((b) => b.type === 'submit').map((b) => b.innerText.trim())"
    )
    assert [label.lower() for label in submitting] == ["save"]
