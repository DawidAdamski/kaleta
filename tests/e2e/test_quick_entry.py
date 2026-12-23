# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Quick Entry.

Covers: KAL-QIK-001, KAL-QIK-002, KAL-QIK-003

Keyboard-first entry in the ledger's transaction form: Enter saves from the
field being typed in, the last account and date are remembered, and "save
and add next" keeps the form open for a run of receipts.
Page URL: /transactions
"""

from __future__ import annotations

import datetime

from playwright.sync_api import Locator, Page, expect

from tests.e2e.ledger import (
    TransactionForm,
    ledger_row,
    open_new_form,
    pick_open_menu_option,
    search_ledger,
)
from tests.e2e.seed_helpers import list_transactions, seed_account, seed_category, seed_payee


def _open_with_shortcut(page: Page) -> TransactionForm:
    """Open the add form with Alt+N, the way a keyboard user does."""
    expect(page.locator("[data-ledger-foot]")).to_be_visible(timeout=15000)
    page.keyboard.press("Alt+n")
    form = TransactionForm(page)
    expect(form.dialog).to_be_visible(timeout=5000)
    return form


def _tab_until(page: Page, target: Locator, *, max_presses: int = 10) -> None:
    """Press Tab until focus lands inside ``target``."""
    for _ in range(max_presses):
        if target.evaluate("(el) => el.contains(document.activeElement)"):
            return
        page.keyboard.press("Tab")
    raise AssertionError("Tab never reached the target field")


def test_enter_saves_from_keyboard_only(page: Page, base_url: str) -> None:
    """Covers: KAL-QIK-001

    Alt+N opens the form with the amount focused, Tab moves between the
    fields, and Enter in the field being typed in saves; no mouse involved.
    """
    category_name = "Zzqik Klawiatura E2E"
    described = "Keyboard only Qik E2E"
    seed_account("Klawiatura Qik E2E")
    seed_category(category_name)

    page.goto(f"{base_url}/transactions")
    form = _open_with_shortcut(page)

    expect(form.amount).to_be_focused(timeout=5000)
    page.keyboard.type("23.45")

    page.keyboard.press("Tab")
    expect(form.description).to_be_focused()
    page.keyboard.type(described)

    _tab_until(page, form.category)
    page.keyboard.type("Zzqik")
    menu = page.locator(".q-menu").last
    expect(menu.get_by_role("option", name=category_name)).to_be_visible(timeout=5000)
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    expect(form.category).to_have_value(category_name, timeout=5000)

    _tab_until(page, form.date)
    page.keyboard.press("Enter")

    expect(form.dialog).to_have_count(0, timeout=10000)
    search_ledger(page, described)
    row = ledger_row(page, described)
    expect(row).to_have_count(1, timeout=10000)
    expect(row.get_by_text("-23.45")).to_be_visible()


def test_reopened_dialog_remembers_account_and_date(page: Page, base_url: str) -> None:
    """Covers: KAL-QIK-002

    Saving for "mBank" on 2026-07-05 preselects both the next time the form
    opens, also after a page reload: the server keeps them for the member.
    """
    account_name = "mBank"
    category_name = "Zakupy Qik E2E"
    seed_account(account_name)
    seed_category(category_name)

    form = open_new_form(page, base_url)
    form.choose("Account", account_name)
    form.fill_amount("10.00")
    form.pick_category(category_name)
    form.date.fill("2026-07-05")
    form.save_and_close()

    form = _open_with_shortcut(page)
    expect(form.shown("Account")).to_contain_text(account_name)
    expect(form.date).to_have_value("2026-07-05")
    page.keyboard.press("Escape")
    expect(form.dialog).to_have_count(0, timeout=5000)

    page.reload()
    form = _open_with_shortcut(page)
    expect(form.shown("Account")).to_contain_text(account_name)
    expect(form.date).to_have_value("2026-07-05")

    # The e2e login is shared across the suite; book one more entry dated
    # today so later tests do not inherit a July date.
    form.fill_amount("1.00")
    form.pick_category(category_name)
    form.date.fill(datetime.date.today().isoformat())
    form.save_and_close()


def test_save_and_add_next_keeps_form_open(page: Page, base_url: str) -> None:
    """Covers: KAL-QIK-003

    "Save and add next" books the receipt, clears amount and payee, and keeps
    the form open with the account and date of the entry just saved.
    """
    account_name = "Paragony Qik E2E"
    category_name = "Spozywcze Qik E2E"
    payee_name = "Lidl Qik E2E"
    backlog_date = (datetime.date.today() - datetime.timedelta(days=3)).isoformat()
    account_id = seed_account(account_name)
    seed_category(category_name)
    seed_payee(payee_name)

    form = open_new_form(page, base_url)
    form.choose("Account", account_name)
    form.fill_amount("214.50")
    form.payee.click()
    form.payee.fill("Lidl Qik")
    pick_open_menu_option(page, payee_name)
    form.pick_category(category_name)
    form.date.fill(backlog_date)
    form.dialog.get_by_role("button", name="Save and add next").click()

    expect(page.get_by_text("Transaction saved.").first).to_be_visible(timeout=5000)
    expect(form.dialog).to_be_visible()
    expect(form.amount).to_have_value("")
    expect(form.amount).to_be_focused()
    expect(form.payee).to_have_value("")
    expect(form.shown("Account")).to_contain_text(account_name)
    expect(form.date).to_have_value(backlog_date)

    # The second receipt: the kept account and date go straight onto it, and
    # Ctrl+Enter is the keyboard form of the same button.
    page.keyboard.type("34.50")
    form.pick_category(category_name)
    form.amount.press("Control+Enter")
    expect(form.amount).to_have_value("", timeout=5000)
    expect(form.dialog).to_be_visible()

    saved = list_transactions(account_id)
    assert sorted(tx["amount"] for tx in saved) == ["214.50", "34.50"]
    assert {tx["date"] for tx in saved} == {backlog_date}
