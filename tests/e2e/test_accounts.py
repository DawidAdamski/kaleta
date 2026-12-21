# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Account Management — the list and its forms.

Covers: KAL-ACC-001, KAL-ACC-002, KAL-ACC-003, KAL-ACC-004, KAL-ACC-012,
KAL-ACC-013, KAL-ACC-014, KAL-ACC-015

``AccountsPage`` holds every selector.
"""

from __future__ import annotations

import datetime
from collections.abc import Iterator
from decimal import Decimal

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.accounts_page import AccountsPage
from tests.e2e.seed_helpers import (
    delete_account,
    delete_institution,
    get_account,
    get_or_seed_category,
    list_accounts,
    seed_account,
    seed_institution,
    seed_transaction,
    update_account,
)

FOOD = "Jedzenie ACC E2E"


@pytest.fixture(autouse=True)
def no_accounts_left_behind(base_url: str) -> Iterator[None]:
    before = {account["id"] for account in list_accounts()}
    yield
    for account in list_accounts():
        if account["id"] not in before:
            delete_account(account["id"])


@pytest.fixture
def bank(base_url: str) -> Iterator[str]:
    name = "Bank Kont E2E"
    institution_id = seed_institution(name)
    yield name
    delete_institution(institution_id)


def test_add_an_account(page: Page, base_url: str, bank: str) -> None:
    """Covers: KAL-ACC-001"""
    accounts = AccountsPage(page, base_url)
    accounts.open_add()
    accounts.field("Name").fill("  PKO Main E2E ")
    accounts.choose("Type", "Savings")
    accounts.choose("Currency", "EUR")
    accounts.field("Balance").fill("-1500.5")
    accounts.choose("Institution", bank)
    accounts.save_and_close()

    expect(page.get_by_text("Account created.")).to_be_visible()
    row = accounts.group("Savings").locator(accounts.row("PKO Main E2E"))
    expect(row).to_contain_text("-1,500.50 EUR")
    expect(row).to_contain_text(bank)
    page.reload()
    expect(accounts.row("PKO Main E2E")).to_have_count(1)


def test_edit_an_account(page: Page, base_url: str) -> None:
    """Covers: KAL-ACC-002"""
    account_id = seed_account("PKO Main E2E", currency="CHF")
    accounts = AccountsPage(page, base_url)
    accounts.open_edit("PKO Main E2E")
    expect(accounts.field("Name")).to_have_value("PKO Main E2E")
    accounts.field("Name").fill("PKO Personal E2E")
    accounts.save_and_close()

    expect(accounts.row("PKO Personal E2E")).to_have_count(1)
    expect(accounts.row("PKO Main E2E")).to_have_count(0)
    expect(page.get_by_text("Account updated.")).to_be_visible()
    saved = get_account(account_id)
    assert (saved["name"], saved["currency"]) == ("PKO Personal E2E", "CHF")


def test_delete_an_account(page: Page, base_url: str) -> None:
    """Covers: KAL-ACC-003 — the question says what goes with the account."""
    account_id = seed_account("Old Account E2E")
    accounts = AccountsPage(page, base_url)
    accounts.open_delete("Old Account E2E")
    expect(accounts.dialog).to_contain_text(
        'Delete account "Old Account E2E"? All its transactions will be permanently deleted.'
    )
    accounts.dialog.get_by_role("button", name="Cancel").click()
    expect(accounts.dialog).to_have_count(0)
    assert get_account(account_id)["name"] == "Old Account E2E"

    accounts.open_delete("Old Account E2E")
    accounts.dialog.get_by_role("button", name="Delete").click()
    expect(accounts.row("Old Account E2E")).to_have_count(0)
    expect(page.get_by_text("Account deleted.")).to_be_visible()
    assert account_id not in {account["id"] for account in list_accounts()}


def test_an_account_needs_a_name(page: Page, base_url: str) -> None:
    """Covers: KAL-ACC-004"""
    before = list_accounts()
    accounts = AccountsPage(page, base_url)
    accounts.open_add()
    accounts.field("Name").fill("   ")
    accounts.save()

    expect(accounts.dialog.get_by_text("Name is required.")).to_be_visible()
    expect(accounts.field("Name")).to_have_attribute("aria-invalid", "true")
    expect(accounts.dialog).to_be_visible()
    assert list_accounts() == before


def test_a_transaction_added_while_the_form_is_open_counts(page: Page, base_url: str) -> None:
    """Covers: KAL-ACC-012"""
    account_id = seed_account("PKO Main E2E")
    update_account(account_id, balance="1000.00")
    accounts = AccountsPage(page, base_url)
    accounts.open_edit("PKO Main E2E")
    seed_transaction(account_id, get_or_seed_category(FOOD), 50.00)
    accounts.field("Name").fill("PKO Personal E2E")
    # Visited and left as it was.
    accounts.field("Balance").focus()
    accounts.field("Balance").blur()
    accounts.save_and_close()

    expect(accounts.row("PKO Personal E2E")).to_contain_text("950.00 PLN")
    assert Decimal(get_account(account_id)["balance"]) == Decimal("950.00")


def test_the_grouping_and_the_folds_are_kept(page: Page, base_url: str, bank: str) -> None:
    """Covers: KAL-ACC-013"""
    accounts = AccountsPage(page, base_url)
    accounts.open_add()
    accounts.field("Name").fill("Portfel E2E")
    accounts.choose("Type", "Cash")
    accounts.choose("Institution", bank)
    accounts.save_and_close()
    try:
        accounts.fold_or_unfold("Cash")
        expect(accounts.row("Portfel E2E")).to_be_hidden()
        accounts.group_by("Institution")
        expect(accounts.group(bank)).to_contain_text("Portfel E2E")
        expect(accounts.row("Portfel E2E")).to_be_visible()

        page.reload()
        expect(accounts.group(bank)).to_contain_text("Portfel E2E")
        accounts.group_by("Type")
        expect(accounts.group("Cash")).to_be_visible()
        expect(accounts.row("Portfel E2E")).to_be_hidden()
    finally:
        # The suite shares one login, and this is kept with it.
        accounts.group_by("Type")
        if accounts.row("Portfel E2E").is_hidden():
            accounts.fold_or_unfold("Cash")
        expect(accounts.row("Portfel E2E")).to_be_visible()


def test_the_accounts_to_look_at_come_first(page: Page, base_url: str) -> None:
    """Covers: KAL-ACC-014"""
    newer, older, empty = "A Newer E2E", "B Older E2E", "C Empty E2E"
    food = get_or_seed_category(FOOD)
    seed_transaction(seed_account(newer), food, 1.00, date=datetime.date(2020, 6, 1))
    seed_transaction(seed_account(older), food, 1.00, date=datetime.date(2020, 1, 15))
    seed_account(empty)
    accounts = AccountsPage(page, base_url)

    expect(accounts.row(older)).to_contain_text("2020-01-15")
    expect(accounts.row(empty)).to_contain_text("—")
    texts = accounts.group("Checking").locator(accounts.rows).all_inner_texts()
    shown = [name for text in texts for name in (newer, older, empty) if name in text]
    assert shown == [empty, older, newer]


def test_an_amount_is_read_as_written_or_refused(page: Page, base_url: str) -> None:
    """Covers: KAL-ACC-015"""
    accounts = AccountsPage(page, base_url)
    accounts.open_add()
    accounts.field("Name").fill("PKO Main E2E")
    balance = accounts.field("Balance")
    balance.fill("1,234")
    accounts.save()
    expect(accounts.dialog).to_contain_text("Write a number, for example 1234.56.")
    expect(balance).to_have_attribute("aria-invalid", "true")
    expect(balance).to_have_value("1,234")
    assert "PKO Main E2E" not in [account["name"] for account in list_accounts()]

    for written in ("1 234.50", "1234,5", "1.234,50"):
        balance.fill(written)
        accounts.field("Name").focus()
        expect(balance).to_have_value("1234.50")
    accounts.save_and_close()
    expect(accounts.row("PKO Main E2E")).to_contain_text("1,234.50 PLN")
