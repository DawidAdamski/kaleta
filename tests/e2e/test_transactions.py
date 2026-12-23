# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Manual Transaction Entry, on the SPA ledger.

Covers: KAL-TXN-001, KAL-TXN-002, KAL-TXN-003, KAL-TXN-004, KAL-TXN-005,
KAL-TXN-006, KAL-TXN-007, KAL-TXN-008, KAL-TXN-009, KAL-TXN-010, KAL-TXN-011,
KAL-TXN-012, KAL-TXN-013, KAL-TXN-014, KAL-TXN-015, KAL-TXN-016, KAL-TXN-017,
KAL-TXN-018, KAL-TXN-029, KAL-PAG-005, KAL-SPL-001, KAL-SPL-004, KAL-SPL-005,
KAL-SPL-006

Every selector lives in ``tests/e2e/ledger.py``; the tests say what a member
sees and does.
Page URL: /transactions
"""

from __future__ import annotations

import datetime
import re
import uuid

from playwright.sync_api import Page, expect

from tests.e2e.conftest import login
from tests.e2e.ledger import (
    TransactionForm,
    close_menus,
    filter_chip,
    ledger_row,
    ledger_rows,
    open_edit_form,
    open_filter,
    open_new_form,
    pick_open_menu_option,
    search_ledger,
)
from tests.e2e.seed_helpers import (
    count_transactions,
    get_transaction,
    list_transactions,
    seed_account,
    seed_category,
    seed_imported_transaction,
    seed_payee,
    seed_transaction,
    seed_transfer_pair,
)


def _attempt_tag() -> str:
    """A suffix unique to this attempt, for the names a test seeds.

    The conftest reruns a test after a timing flake; a rerun that seeded the
    same names again would hit the category name's uniqueness (409) and find
    the first attempt's rows beside its own.
    """
    return f"E2E {uuid.uuid4().hex[:6]}"


def _split_expense(
    form: TransactionForm, first: str, second: str, first_amount: str, remaining: str
) -> None:
    """Turn the split switch on, fill the first line and let "Fill last" do the second."""
    form.split_switch.click()
    expect(form.split_lines).to_have_count(2, timeout=5000)
    form.fill_split_line(0, first, first_amount)
    form.fill_split_line(1, second)
    # "Fill last" puts on the last line what the server last worked out: wait
    # until that answer is about the line just typed, as a member reads it.
    expect(form.remainder).to_have_text(remaining, timeout=5000)
    form.dialog.get_by_role("button", name="Fill last").click()
    expect(form.dialog.get_by_text("Balanced")).to_be_visible(timeout=5000)


def test_add_edit_split_transaction(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-001, KAL-SPL-001, KAL-SPL-004

    Exercises the full manual-entry flow: add an expense, edit its
    description and amount, then create a split transaction across two
    categories and edit the saved split lines.
    """
    tag = _attempt_tag()
    account_name = f"PKO Main Tx {tag}"
    food_cat = f"Food Tx {tag}"
    split_cat_a = f"Food Split A Tx {tag}"
    split_cat_b = f"Food Split B Tx {tag}"

    account_id = seed_account(account_name)
    seed_category(food_cat)
    seed_category(split_cat_a)
    seed_category(split_cat_b)

    # ── Add expense (KAL-TXN-001: Alt+N opens the form) ───────────────────
    page.goto(f"{base_url}/transactions")
    expect(page.get_by_role("button", name=re.compile("^New transaction"))).to_be_visible(
        timeout=15000
    )
    page.keyboard.press("Alt+n")
    form = TransactionForm(page)
    expect(form.dialog).to_be_visible(timeout=5000)
    form.choose("Type", "Expense")
    form.choose("Account", account_name)
    form.fill_amount("45.50")
    form.description.fill(f"Supermarket Tx {tag}")
    form.pick_category(food_cat)
    form.save_and_close()

    # The form reuses the date of the day's last save, so the row need not be
    # on today's first page: find it through the search.
    search_ledger(page, f"Supermarket Tx {tag}")
    row = ledger_row(page, f"Supermarket Tx {tag}")
    expect(row).to_have_count(1, timeout=10000)
    expect(row.get_by_text("-45.50")).to_be_visible()

    # ── Edit ──────────────────────────────────────────────────────────────
    form = open_edit_form(page, f"Supermarket Tx {tag}")
    form.description.fill(f"Supermarket Updated Tx {tag}")
    form.fill_amount("50.00")
    form.save_and_close()

    search_ledger(page, f"Supermarket Updated Tx {tag}")
    row = ledger_row(page, f"Supermarket Updated Tx {tag}")
    expect(row.get_by_text("-50.00")).to_be_visible(timeout=10000)

    # ── Split ─────────────────────────────────────────────────────────────
    form = open_new_form(page, base_url)
    form.choose("Account", account_name)
    form.fill_amount("100")
    form.description.fill(f"Split Grocery Tx {tag}")
    _split_expense(form, split_cat_a, split_cat_b, "60", "40.00 remaining")
    form.save_and_close()

    search_ledger(page, f"Split Grocery Tx {tag}")
    split_row = ledger_row(page, f"Split Grocery Tx {tag}")
    expect(split_row.get_by_text("-100.00")).to_be_visible(timeout=10000)
    expect(split_row.get_by_text("Split (2)", exact=True)).to_be_visible()
    expect(split_row.locator(".split-row-icon")).to_be_visible()

    # ── Edit split ────────────────────────────────────────────────────────
    form = open_edit_form(page, f"Split Grocery Tx {tag}")
    expect(form.split_lines).to_have_count(2, timeout=5000)
    form.fill_amount("70", form.split_line(0).get_by_role("textbox", name="Amount"))
    form.fill_amount("30", form.split_line(1).get_by_role("textbox", name="Amount"))
    expect(form.dialog.get_by_text("Balanced")).to_be_visible(timeout=5000)
    form.save_and_close()

    expect(split_row.get_by_text("-100.00")).to_be_visible(timeout=10000)
    expect(split_row.get_by_text("Split (2)", exact=True)).to_be_visible()
    (saved,) = [tx for tx in list_transactions(account_id) if tx["is_split"]]
    assert sorted(line["amount"] for line in saved["splits"]) == ["30.00", "70.00"]


def test_split_row_indicator_and_plain_row(page: Page, base_url: str) -> None:
    """Covers: KAL-SPL-005

    After creating a split and a plain expense, only the split row shows
    the call_split icon and ``Split (2)`` category label.
    """
    tag = _attempt_tag()
    account_id = seed_account(f"PKO Split Ind {tag}")
    plain_cat = f"Food Plain Ind {tag}"
    plain_id = seed_category(plain_cat)
    split_cat_a = f"Food SplitA Ind {tag}"
    split_cat_b = f"Food SplitB Ind {tag}"
    seed_category(split_cat_a)
    seed_category(split_cat_b)
    seed_transaction(account_id, plain_id, 20.00, description=f"Plain Ind {tag}")

    form = open_new_form(page, base_url)
    form.choose("Account", f"PKO Split Ind {tag}")
    form.fill_amount("100")
    form.description.fill(f"Split Ind {tag}")
    _split_expense(form, split_cat_a, split_cat_b, "60", "40.00 remaining")
    form.save_and_close()

    search_ledger(page, f"Ind {tag}")
    split_row = ledger_row(page, f"Split Ind {tag}")
    plain_row = ledger_row(page, f"Plain Ind {tag}")

    expect(split_row.get_by_text("Split (2)", exact=True)).to_be_visible(timeout=10000)
    expect(split_row.locator(".split-row-icon")).to_be_visible()
    expect(plain_row.get_by_text(plain_cat, exact=True)).to_be_visible()
    expect(plain_row.locator(".split-row-icon")).to_have_count(0)
    expect(plain_row.get_by_text("Split (2)", exact=True)).to_have_count(0)


def test_split_row_action_prearms_editor(page: Page, base_url: str) -> None:
    """Covers: KAL-SPL-006

    The row's Split action opens the edit form with the split switch on;
    saving two balanced lines then shows the table indicator.
    """
    tag = _attempt_tag()
    account_id = seed_account(f"PKO Split Act {tag}")
    food_id = seed_category(f"Food Act {tag}")
    split_cat_a = f"Food SplitA Act {tag}"
    split_cat_b = f"Food SplitB Act {tag}"
    seed_category(split_cat_a)
    seed_category(split_cat_b)
    seed_transaction(account_id, food_id, 80.00, description=f"Arm Split {tag}")

    page.goto(f"{base_url}/transactions")
    search_ledger(page, f"Arm Split {tag}")
    row = ledger_row(page, f"Arm Split {tag}")
    row.get_by_role("button", name="Split", exact=True).click()

    form = TransactionForm(page)
    expect(form.dialog.get_by_role("heading", name="Edit Transaction")).to_be_visible(timeout=10000)
    expect(form.split_lines).to_have_count(2, timeout=5000)
    expect(form.split_switch).to_be_checked()
    form.fill_split_line(0, split_cat_a, "50")
    form.fill_split_line(1, split_cat_b)
    expect(form.remainder).to_have_text("30.00 remaining", timeout=5000)
    form.dialog.get_by_role("button", name="Fill last").click()
    expect(form.dialog.get_by_text("Balanced")).to_be_visible(timeout=5000)
    form.save_and_close()

    expect(row.get_by_text("Split (2)", exact=True)).to_be_visible(timeout=10000)
    expect(row.locator(".split-row-icon")).to_be_visible()


def test_add_an_income(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-002"""
    tag = _attempt_tag()
    account_name = f"PKO Main Income {tag}"
    salary = f"Salary {tag}"
    seed_account(account_name)
    seed_category(salary, cat_type="income")

    page.goto(f"{base_url}/transactions")
    expect(page.get_by_role("button", name=re.compile("^New transaction"))).to_be_visible(
        timeout=15000
    )
    page.keyboard.press("Alt+n")
    form = TransactionForm(page)
    expect(form.dialog).to_be_visible(timeout=5000)
    form.choose("Type", "Income")
    form.choose("Account", account_name)
    form.fill_amount("5000.00")
    form.pick_category(salary)
    form.save_and_close()

    filter_by_account(page, account_name)
    row = ledger_rows(page).filter(has_text=salary)
    expect(row.get_by_text("+5 000.00", exact=True)).to_be_visible(timeout=10000)


def filter_by_account(page: Page, account_name: str) -> None:
    """Narrow the ledger to one account through its chip."""
    menu = open_filter(page, "Account")
    menu.get_by_role("combobox", name="Account").click()
    pick_open_menu_option(page, account_name)
    close_menus(page)


def test_add_a_transfer_between_two_accounts(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-003"""
    tag = _attempt_tag()
    source = f"PKO Main Trf {tag}"
    target = f"mBank Savings Trf {tag}"
    source_id = seed_account(source)
    target_id = seed_account(target)

    page.goto(f"{base_url}/transactions")
    expect(page.get_by_role("button", name=re.compile("^New transaction"))).to_be_visible(
        timeout=15000
    )
    page.keyboard.press("Alt+n")
    form = TransactionForm(page)
    expect(form.dialog).to_be_visible(timeout=5000)
    form.choose("Type", "Transfer")
    form.fill_amount("1000.00")
    form.choose("Account", source)
    form.choose("To Account", target)
    form.save_and_close()

    filter_by_account(page, source)
    leg = ledger_rows(page).filter(has_text=source)
    expect(leg).to_have_count(1, timeout=10000)
    expect(leg.get_by_text("Transfer", exact=True)).to_be_visible()
    expect(leg.get_by_text("-1 000.00", exact=True)).to_be_visible()
    assert [tx["type"] for tx in list_transactions(source_id)] == ["transfer"]
    assert [tx["type"] for tx in list_transactions(target_id)] == ["transfer"]


def test_a_transaction_needs_an_amount(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-004"""
    tag = _attempt_tag()
    account_name = f"PKO Main Empty {tag}"
    account_id = seed_account(account_name)
    category = f"Food Empty {tag}"
    seed_category(category)

    page.goto(f"{base_url}/transactions")
    expect(page.get_by_role("button", name=re.compile("^New transaction"))).to_be_visible(
        timeout=15000
    )
    page.keyboard.press("Alt+n")
    form = TransactionForm(page)
    expect(form.dialog).to_be_visible(timeout=5000)
    form.choose("Account", account_name)
    form.pick_category(category)
    expect(form.amount).to_have_value("")
    form.save_button.click()

    # The refusal stands at the amount, and the form stays open.
    expect(form.amount).to_have_attribute("aria-invalid", "true", timeout=10000)
    expect(form.dialog.get_by_role("alert")).to_have_text("Write a number, for example 1234.56.")
    expect(form.dialog).to_be_visible()
    assert count_transactions(account_id) == 0


def test_the_type_column_speaks_polish(page_no_auth: Page, base_url: str) -> None:
    """Covers: KAL-TXN-006

    A browser of its own, so that the language it picks stays with it.
    """
    page = page_no_auth
    tag = _attempt_tag()
    account_id = seed_account(f"PKO Typy {tag}")
    other_id = seed_account(f"mBank Typy {tag}")
    expense_id = seed_category(f"Zakupy Typy {tag}")
    income_id = seed_category(f"Pensja Typy {tag}", cat_type="income")
    seed_transaction(account_id, expense_id, 10.00, description=f"Wydatek {tag}")
    seed_transaction(account_id, income_id, 20.00, tx_type="income", description=f"Przychod {tag}")
    seed_transfer_pair(account_id, other_id, 0, 30.00, f"Przelew {tag}")

    login(page, base_url)
    page.goto(f"{base_url}/settings")
    page.get_by_label("Select language", exact=True).click()
    page.get_by_role("option", name="Polski", exact=True).click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Ustawienia", timeout=15000)

    page.goto(f"{base_url}/transactions")
    menu = open_filter(page, "Konto")
    menu.get_by_role("combobox", name="Konto").click()
    pick_open_menu_option(page, f"PKO Typy {tag}")
    close_menus(page)

    expense = ledger_row(page, f"Wydatek {tag}")
    income = ledger_row(page, f"Przychod {tag}")
    transfer = ledger_row(page, f"Przelew {tag} out")
    expect(expense.get_by_role("cell", name="Wydatek", exact=True)).to_be_visible(timeout=10000)
    expect(income.get_by_role("cell", name="Przychód", exact=True)).to_be_visible()
    expect(transfer.get_by_role("cell", name="Przelew", exact=True)).to_be_visible()
    # The colours follow the raw type, whatever the words.
    expect(expense.locator(".ledger-amount span")).to_have_class(re.compile(r"k-amount--out"))
    expect(income.locator(".ledger-amount span")).to_have_class(re.compile(r"k-amount--in"))
    # A transfer is neither in nor out: artboard 2a writes it in the second ink.
    expect(transfer.locator(".ledger-amount span")).to_have_class(re.compile(r"\bk-ink-2\b"))


def test_add_note_then_clear_it(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-007, KAL-TXN-008

    A transaction saved with a long-form note shows the note icon and the note
    text on hover; clearing the textarea on edit removes the indicator again.
    """
    tag = _attempt_tag()
    account_name = f"PKO Notes {tag}"
    category_name = f"Food Notes {tag}"
    described = f"Gift Notes {tag}"

    account_id = seed_account(account_name)
    category_id = seed_category(category_name)

    # ── KAL-TXN-007: add with a note ──────────────────────────────────────
    page.goto(f"{base_url}/transactions")
    expect(page.get_by_role("button", name=re.compile("^New transaction"))).to_be_visible(
        timeout=15000
    )
    page.keyboard.press("Alt+n")
    form = TransactionForm(page)
    expect(form.dialog).to_be_visible(timeout=5000)
    form.choose("Account", account_name)
    form.fill_amount("120.00")
    form.description.fill(described)

    # Alt+Shift+N jumps to the notes from any other field (Ctrl+Shift+N is
    # bound too, but Chrome claims it for a new incognito window).
    page.keyboard.press("Alt+Shift+KeyN")
    expect(form.notes).to_be_focused(timeout=5000)
    page.keyboard.type("Bought for mum's birthday")
    form.pick_category(category_name)
    form.save_and_close()

    search_ledger(page, described)
    row = ledger_row(page, described)
    expect(row).to_have_count(1, timeout=10000)
    note_icon = row.locator(".notes-row-icon")
    expect(note_icon).to_be_visible()
    note_icon.hover()
    expect(page.locator(".q-tooltip").filter(has_text="Bought for mum's birthday")).to_be_visible(
        timeout=5000
    )

    # ── KAL-TXN-008: clear the note ───────────────────────────────────────
    seeded = f"Receipt Notes {tag}"
    seed_transaction(account_id, category_id, 25.0, description=seeded, notes="Receipt #123")
    page.goto(f"{base_url}/transactions")
    search_ledger(page, seeded)
    seeded_row = ledger_row(page, seeded)
    expect(seeded_row.locator(".notes-row-icon")).to_be_visible(timeout=10000)

    form = open_edit_form(page, seeded)
    expect(form.notes).to_have_value("Receipt #123", timeout=5000)
    form.notes.fill("")
    form.save_and_close()

    expect(page.get_by_text("Transaction updated.").first).to_be_visible(timeout=5000)
    expect(seeded_row.locator(".notes-row-icon")).to_have_count(0, timeout=10000)


def _pick_payee(form: TransactionForm, query: str, option: str) -> None:
    """Type into the payee field and pick a matching existing payee."""
    form.payee.click()
    form.payee.fill(query)
    menu = form.page.locator(".q-menu").last
    menu.get_by_role("option", name=option, exact=True).click()


def test_payee_pick_fills_last_used_category(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-009

    Picking a known payee fills the category it was last booked to, and says so.
    """
    tag = _attempt_tag()
    account_name = f"PKO Payee {tag}"
    food_cat = f"Zywnosc Payee {tag}"
    payee_name = f"Biedronka Payee {tag}"

    account_id = seed_account(account_name)
    food_id = seed_category(food_cat)
    payee_id = seed_payee(payee_name)
    seed_transaction(account_id, food_id, 42.0, payee_id=payee_id, description="prior")

    page.goto(f"{base_url}/transactions")
    expect(page.get_by_role("button", name=re.compile("^New transaction"))).to_be_visible(
        timeout=15000
    )
    page.keyboard.press("Alt+n")
    form = TransactionForm(page)
    expect(form.dialog).to_be_visible(timeout=5000)
    form.choose("Account", account_name)
    form.fill_amount("18.00")
    _pick_payee(form, "biedr", payee_name)

    expect(form.category).to_have_value(food_cat, timeout=5000)
    expect(page.get_by_text(f"Filled Category from the last {payee_name} entry")).to_be_visible(
        timeout=5000
    )
    # Still a field like any other: it can be changed before saving.
    expect(form.category).to_be_editable()


def test_payee_autofill_keeps_chosen_category(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-010

    A category the member picked first is a decision, not an empty field.
    """
    tag = _attempt_tag()
    account_name = f"PKO Keep {tag}"
    other_cat = f"Chemia Keep {tag}"
    payee_name = f"Biedronka Keep {tag}"

    account_id = seed_account(account_name)
    food_id = seed_category(f"Zywnosc Keep {tag}")
    seed_category(other_cat)
    payee_id = seed_payee(payee_name)
    seed_transaction(account_id, food_id, 42.0, payee_id=payee_id, description="prior")

    form = open_new_form(page, base_url)
    form.choose("Account", account_name)
    form.fill_amount("18.00")
    form.pick_category(other_cat)
    _pick_payee(form, "biedr", payee_name)

    expect(form.payee).to_have_value(payee_name, timeout=5000)
    expect(form.category).to_have_value(other_cat)


def test_typing_unknown_payee_creates_it_on_save(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-011

    A name that matches nothing is created with the transaction, so the member
    never has to leave the form to register a payee first.
    """
    tag = _attempt_tag()
    account_name = f"PKO New Payee {tag}"
    category_name = f"Restauracje New Payee {tag}"
    payee_name = f"Pasibus New Payee {tag}"
    described = f"Burger New Payee {tag}"

    seed_account(account_name)
    seed_category(category_name)

    form = open_new_form(page, base_url)
    form.choose("Account", account_name)
    form.fill_amount("39.00")
    form.description.fill(described)
    form.payee.click()
    form.payee.fill(payee_name)
    form.payee.press("Enter")
    form.pick_category(category_name)
    form.save_and_close()

    search_ledger(page, described)
    expect(ledger_row(page, described)).to_have_count(1, timeout=10000)

    page.goto(f"{base_url}/payees")
    expect(page.get_by_text(payee_name, exact=True).first).to_be_visible(timeout=10000)


def test_edit_shows_payee_and_fills_nothing(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-012

    The edit form carries the payee, but never rewrites a saved row's category.
    """
    tag = _attempt_tag()
    payee_name = f"Biedronka Edit Payee {tag}"
    other_cat = f"Chemia Edit Payee {tag}"
    described = f"Older Edit Payee {tag}"

    account_id = seed_account(f"PKO Edit Payee {tag}")
    food_id = seed_category(f"Zywnosc Edit Payee {tag}")
    other_id = seed_category(other_cat)
    payee_id = seed_payee(payee_name)
    seed_transaction(
        account_id,
        other_id,
        12.0,
        date=datetime.date(2025, 1, 5),
        payee_id=payee_id,
        description=described,
    )
    seed_transaction(
        account_id,
        food_id,
        30.0,
        date=datetime.date(2025, 8, 5),
        payee_id=payee_id,
        description=f"newer Edit Payee {tag}",
    )

    page.goto(f"{base_url}/transactions")
    search_ledger(page, described)
    form = open_edit_form(page, described)
    expect(form.payee).to_have_value(payee_name, timeout=5000)
    expect(form.category).to_have_value(other_cat)


def test_editing_a_transfer_has_no_payee_field(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-013

    A transfer between own accounts has no counterparty, so the payee field is
    not there, and saving must leave the payee an import attached to the leg alone.
    """
    tag = _attempt_tag()
    described = f"Transfer Payee {tag}"
    account_id = seed_account(f"PKO Transfer Payee {tag}")
    category_id = seed_category(f"Przelewy Transfer Payee {tag}")
    payee_id = seed_payee(f"Imported Transfer Payee {tag}")
    tx_id = seed_transaction(
        account_id,
        category_id,
        100.0,
        tx_type="transfer",
        payee_id=payee_id,
        description=described,
    )

    page.goto(f"{base_url}/transactions")
    search_ledger(page, described)
    form = open_edit_form(page, described)
    expect(form.payee).to_have_count(0)
    expect(form.category).to_have_count(0)

    form.save_and_close()
    expect(page.get_by_text("Transaction updated.").first).to_be_visible(timeout=5000)
    assert get_transaction(tx_id)["payee_id"] == payee_id


def _tick_every_row(page: Page) -> None:
    """Tick each recorded row, waiting for the bar to count it before the next.

    The first tick puts the selection bar above the table, which moves every
    row down; the wait keeps the next click on its checkbox.
    """
    boxes = ledger_rows(page).get_by_role("checkbox")
    for n in range(1, boxes.count() + 1):
        boxes.nth(n - 1).click()
        expect(page.get_by_text(f"{n} selected", exact=True)).to_be_visible(timeout=10000)


def _filter_by_search(page: Page, base_url: str, token: str, rows: int = 2) -> None:
    """Narrow the ledger to the rows a scenario seeded."""
    page.goto(f"{base_url}/transactions")
    search_ledger(page, token)
    expect(ledger_rows(page)).to_have_count(rows, timeout=10000)


def test_selection_bar_totals_the_selected_rows(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-014

    Two rows from artboard 2a, Lidl at -128.74 and a salary at +9 240.00,
    net out to +9 111.26 in the selection bar. Every net names its currency
    (one net per currency, KAL-TXN-034).
    """
    token = f"LedgerChips{uuid.uuid4().hex[:6]}"
    account_id = seed_account(f"PKO Ledger Total {token}")
    expense_cat = seed_category(f"Zywnosc Ledger {token}")
    income_cat = seed_category(f"Wynagrodzenie Ledger {token}", cat_type="income")
    seed_transaction(account_id, expense_cat, 128.74, description=f"Lidl {token}")
    seed_transaction(
        account_id, income_cat, 9240.00, tx_type="income", description=f"Salary {token}"
    )

    _filter_by_search(page, base_url, token)

    # The chip says what it filtered, and the clear-all button counts it.
    expect(filter_chip(page, "Search description")).to_contain_text(token)
    expect(page.get_by_role("button", name="Clear all 1", exact=True)).to_be_visible()

    _tick_every_row(page)

    expect(page.get_by_text("2 selected", exact=True)).to_be_visible()
    bar = page.locator("[data-selection-bar]")
    expect(bar.get_by_text("+9 111.26 PLN", exact=True)).to_be_visible(timeout=10000)

    # Dismissing the bar takes the ticks off the rows too: a row that still
    # looks selected under no bar would send the whole selection back.
    ticked = ledger_rows(page).get_by_role("checkbox", checked=True)
    expect(ticked).to_have_count(2)
    bar.get_by_role("button", name="Clear selection").click()
    expect(page.get_by_text("2 selected", exact=True)).to_have_count(0, timeout=10000)
    expect(ticked).to_have_count(0, timeout=10000)

    # Clearing the filters draws other rows: the bar goes with the old ones.
    _tick_every_row(page)
    page.get_by_role("button", name="Clear all 1", exact=True).click()
    expect(page.get_by_text("2 selected", exact=True)).to_have_count(0, timeout=10000)


def test_week_separator_shows_the_group_net(page: Page, base_url: str) -> None:
    """Covers: KAL-PAG-005

    The same two rows, grouped by week: the separator carries their net.
    """
    token = f"LedgerWeek{uuid.uuid4().hex[:6]}"
    account_id = seed_account(f"PKO Ledger Week {token}")
    expense_cat = seed_category(f"Zywnosc Week {token}")
    income_cat = seed_category(f"Wynagrodzenie Week {token}", cat_type="income")
    seed_transaction(account_id, expense_cat, 128.74, description=f"Lidl {token}")
    seed_transaction(
        account_id, income_cat, 9240.00, tx_type="income", description=f"Salary {token}"
    )

    _filter_by_search(page, base_url, token)

    # Selecting first: regrouping draws the table again with nothing ticked,
    # so the bar must not survive it holding rows nobody sees ticked.
    _tick_every_row(page)
    page.locator("[data-ledger-foot]").get_by_role("button", name="Week", exact=True).click()

    expect(page.get_by_text("2 selected", exact=True)).to_have_count(0, timeout=10000)
    separator = page.locator(".k-sep-row")
    expect(separator.first).to_be_visible(timeout=10000)
    expect(separator.first).to_contain_text("+9 111.26")


def test_a_transfer_pair_nets_to_nothing(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-015

    Both legs of an internal transfer are booked, so the column shows an
    outflow and an inflow; but nothing left the member, and the total says so.
    """
    token = f"LedgerTransfer{uuid.uuid4().hex[:6]}"
    out_account = seed_account(f"PKO Ledger Transfer {token}")
    in_account = seed_account(f"mBank Ledger Transfer {token}")
    seed_transfer_pair(out_account, in_account, 0, 1500.00, f"Own {token}")

    _filter_by_search(page, base_url, token)
    _tick_every_row(page)

    total = page.locator("[data-selected-total]").get_by_text("0.00", exact=True)
    expect(total).to_be_visible(timeout=10000)
    expect(total).to_have_class(re.compile(r"k-amount--neutral"))

    # One leg on its own says nothing either.
    ledger_rows(page).get_by_role("checkbox").first.click()
    expect(page.get_by_text("1 selected", exact=True)).to_be_visible(timeout=10000)
    expect(total).to_be_visible(timeout=10000)
    expect(total).to_have_class(re.compile(r"k-amount--neutral"))


def test_deleting_one_side_of_a_transfer_deletes_both(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-029

    The selection bar's delete is one request, and it takes the other side too.
    """
    token = f"LedgerDeleteSide{uuid.uuid4().hex[:6]}"
    out_account = seed_account(f"PKO Ledger Delete {token}")
    in_account = seed_account(f"mBank Ledger Delete {token}")
    seed_transfer_pair(out_account, in_account, 0, 200.00, f"Own {token}")

    _filter_by_search(page, base_url, token)
    ledger_rows(page).get_by_role("checkbox").first.click()
    expect(page.get_by_text("1 selected", exact=True)).to_be_visible(timeout=10000)
    page.locator("[data-selection-bar]").get_by_role("button", name="Delete").click()
    confirm = page.get_by_role("dialog")
    expect(confirm).to_contain_text("The other side of a transfer goes too.")
    confirm.get_by_role("button", name="Delete").click()

    expect(ledger_rows(page)).to_have_count(0, timeout=10000)
    assert count_transactions(out_account) == 0
    assert count_transactions(in_account) == 0


def test_account_chip_filters_shows_its_value_and_clears(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-005, KAL-TXN-016

    The account filter is a multi-select inside a chip's menu, so this drives
    the whole path: open the chip, pick an account, read the value off the
    chip, and clear it from the chip's own ``×``.
    """
    token = f"LedgerAccount{uuid.uuid4().hex[:6]}"
    mine = f"PKO Chip {token}"
    mine_id = seed_account(mine)
    other_id = seed_account(f"mBank Chip {token}")
    category_id = seed_category(f"Zywnosc Chip {token}")
    seed_transaction(mine_id, category_id, 10.00, description=f"Mine {token}")
    seed_transaction(other_id, category_id, 20.00, description=f"Theirs {token}")

    _filter_by_search(page, base_url, token)

    chip = filter_chip(page, "Account")
    expect(chip).to_have_accessible_name("Account")
    filter_by_account(page, mine)

    # The chip says which account, and the ledger holds only its row.
    expect(chip).to_contain_text(mine, timeout=10000)
    expect(ledger_rows(page)).to_have_count(1, timeout=10000)
    expect(ledger_row(page, f"Mine {token}")).to_be_visible()
    # The search chip and the account chip: two filters, one button.
    expect(page.get_by_role("button", name="Clear all 2")).to_be_visible()

    page.get_by_role("button", name="Clear Account", exact=True).click()

    expect(chip).to_have_accessible_name("Account", timeout=10000)
    expect(ledger_rows(page)).to_have_count(2, timeout=10000)


def test_a_chip_opens_from_the_keyboard(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-016

    Every filter sits behind a chip, so a keyboard user has to be able to
    open one: the chips take the focus and answer Space and Enter.
    """
    page.goto(f"{base_url}/transactions")
    chip = filter_chip(page, "Type")
    expect(chip).to_be_visible(timeout=15000)

    chip.focus()
    page.keyboard.press(" ")
    expect(page.locator(".q-menu").last).to_be_visible(timeout=5000)

    page.keyboard.press("Escape")
    expect(page.locator(".q-menu")).to_have_count(0, timeout=5000)
    chip.focus()
    page.keyboard.press("Enter")
    expect(page.locator(".q-menu").last).to_be_visible(timeout=5000)


def test_a_zero_amount_row_has_no_direction(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-017

    Nothing moved, so the row shows no sign and takes neither amount colour:
    the same rule the group separator and the selection total follow.
    """
    token = f"LedgerZero{uuid.uuid4().hex[:6]}"
    account_id = seed_account(f"PKO Ledger Zero {token}")
    category_id = seed_category(f"Zywnosc Zero {token}")
    seed_imported_transaction(account_id, category_id, 0.00, description=f"Korekta {token}")

    _filter_by_search(page, base_url, token, rows=1)

    amount = ledger_rows(page).locator(".ledger-amount span")
    expect(amount).to_have_text("0.00", timeout=10000)
    expect(amount).to_have_class(re.compile(r"k-amount--neutral"))


def test_a_rows_actions_are_in_reach_without_scrolling_sideways(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-018

    The edit and split buttons must sit inside the window at the width
    artboard `2a` is drawn at, whatever the longest category or account is.
    """
    token = f"Reach{uuid.uuid4().hex[:6]}"
    account_id = seed_account(f"PKO Konto Glowne Oszczednosciowe {token}")
    long_cat = seed_category(f"Mieszkanie, media, czynsz i inne oplaty stale miesieczne {token}")
    seed_transaction(account_id, long_cat, 128.74, description=f"Lidl {token}")
    seed_transaction(account_id, long_cat, 42.00, description=f"Zabka {token}")

    # The width artboard `2a` is drawn at, with the drawer it is drawn with:
    # narrower than this the table scrolls sideways by design.
    page.set_viewport_size({"width": 1360, "height": 900})
    _filter_by_search(page, base_url, token)
    toggle = page.locator("[data-drawer-mini-toggle]")
    narrowed = page.locator(".q-drawer--mini").count() == 0
    if narrowed:
        toggle.first.click()
        expect(page.locator(".q-drawer--mini")).to_have_count(1, timeout=5000)
    try:
        _assert_row_actions_in_reach(page)
    finally:
        # The width is a stored preference the whole suite shares: put it back.
        if narrowed:
            toggle.first.click()
            expect(page.locator(".q-drawer--mini")).to_have_count(0, timeout=10000)


def _assert_row_actions_in_reach(page: Page) -> None:
    """The first row's two actions are on screen at 1360px with the 64px rail."""
    # The class lands when the state flips; the width animates after it.
    page.wait_for_function(
        """() => {
          const a = document.querySelector('aside.q-drawer');
          return a && Math.round(a.getBoundingClientRect().width) === 64;
        }""",
        timeout=10000,
    )

    row = ledger_rows(page).first
    expect(row.locator(".k-row-action")).to_have_count(2)
    for button in row.locator(".k-row-action").all():
        expect(button).to_be_in_viewport()

    # In reach means on the screen, not merely in the DOM.
    table = page.locator(".k-ledger-card table").first
    box = table.bounding_box()
    assert box is not None
    assert box["x"] + box["width"] <= 1360, (box, "1360")
