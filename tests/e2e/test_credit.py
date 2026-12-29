# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Credit Cards and Loans (the ``/credit`` page).

Covers: KAL-CRD-009, KAL-CRD-010, KAL-CRD-011, KAL-CRD-012

``CreditPage`` holds every selector. The amounts are those the page showed before it
moved to the SPA; a loan's figures come from its schedule, so they do not depend on
the day the test runs, only its dates and its "due soon" do.
"""

from __future__ import annotations

import datetime
from collections.abc import Iterator

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e.seed_helpers import (
    delete_account,
    delete_category,
    list_accounts,
    seed_card,
    seed_category,
    seed_credit_account,
    seed_transaction,
)

#: The accounts of these tests; a card or a loan goes with its account.
OURS = {"Karta Testowa E2E", "Kredyt Testowy E2E", "mKarta E2E", "Pusta karta E2E"}


@pytest.fixture(autouse=True)
def none_of_our_accounts(base_url: str) -> Iterator[None]:
    def _remove() -> None:
        for account in list_accounts():
            if account["name"] in OURS:
                delete_account(account["id"])

    _remove()
    yield
    _remove()


@pytest.fixture
def card_spending(base_url: str) -> Iterator[int]:
    """A credit account owing 750.50 from two expenses, without a card."""
    account_id = seed_credit_account("mKarta E2E")
    category_id = seed_category("Zakupy kartą E2E")
    for amount in (400.00, 350.50):
        seed_transaction(account_id, category_id, amount, description="Zakup kartą")
    yield account_id
    delete_account(account_id)
    delete_category(category_id)


def _our_account_names() -> list[str]:
    return sorted(a["name"] for a in list_accounts() if a["name"] in OURS)


def _next_due(day: int, today: datetime.date) -> datetime.date:
    """The next ``day`` of a month on or after today (all days here are 1..28)."""
    if today.day <= day:
        return today.replace(day=day)
    if today.month == 12:
        return datetime.date(today.year + 1, 1, day)
    return datetime.date(today.year, today.month + 1, day)


def _status(due: datetime.date, today: datetime.date) -> str:
    """With something owed: due within five days is "Due soon", otherwise on time."""
    return "Due soon" if (due - today).days <= 5 else "On-time"


def _months_ago(months: int, today: datetime.date) -> datetime.date:
    total = today.year * 12 + today.month - 1 - months
    return datetime.date(total // 12, total % 12 + 1, 1)


class CreditPage:
    """The Credit page as a member uses it."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        page.goto(f"{base_url}/credit")
        expect(self.page.get_by_role("tab", name="Loans")).to_be_visible(timeout=20000)

    @property
    def dialog(self) -> Locator:
        return self.page.get_by_role("dialog")

    def open_tab(self, name: str) -> None:
        self.page.get_by_role("tab", name=name).click()

    def item(self, name: str) -> Locator:
        """The card of one credit card or loan."""
        return self.page.locator(".q-card").filter(has_text=name)

    def open_new(self, button: str, title: str) -> None:
        self.page.get_by_role("button", name=button).click()
        expect(self.dialog).to_contain_text(title)

    def field(self, label: str) -> Locator:
        return self.dialog.get_by_label(label, exact=True)

    def fill(self, values: dict[str, str]) -> None:
        for label, value in values.items():
            self.field(label).fill(value)

    def choose_account(self, name: str) -> None:
        self.field("Account").click()
        self.page.get_by_role("option", name=name, exact=True).click()

    def save(self) -> None:
        self.dialog.get_by_role("button", name="Save").click()

    def save_and_close(self) -> None:
        self.save()
        expect(self.dialog).to_have_count(0)


def test_the_page_says_when_there_are_no_cards_or_loans(page: Page, base_url: str) -> None:
    """Covers: KAL-CRD-011"""
    credit = CreditPage(page, base_url)
    expect(page.get_by_text('No credit cards yet. Click "New card" to add one.')).to_be_visible()
    credit.open_tab("Loans")
    expect(page.get_by_text('No loans yet. Click "New loan" to add one.')).to_be_visible()


def test_add_a_credit_card(page: Page, base_url: str) -> None:
    """Covers: KAL-CRD-011"""
    credit = CreditPage(page, base_url)
    credit.open_new("New card", "New credit card")
    credit.save()
    expect(page.get_by_text("Name is required.")).to_be_visible()

    credit.fill(
        {
            "Name": "Karta Testowa E2E",
            "Credit limit": "5000",
            "Current balance owed": "1250",
            "Payment due day": "25",
            "APR (%)": "19.99",
        }
    )
    credit.save_and_close()

    card = credit.item("Karta Testowa E2E")
    expect(card).to_contain_text("1,250.00 / 5,000.00 PLN owed")
    expect(card).to_contain_text("25%")
    # 2% of 1,250.00 is 25.00, under the floor of 30.00.
    expect(card).to_contain_text("30.00 PLN")
    today = datetime.date.today()
    due = _next_due(25, today)
    expect(card).to_contain_text(due.strftime("%d.%m.%Y"))
    expect(card).to_contain_text(_status(due, today))


def test_add_a_loan_and_read_its_schedule(page: Page, base_url: str) -> None:
    """Covers: KAL-CRD-012"""
    credit = CreditPage(page, base_url)
    credit.open_tab("Loans")
    credit.open_new("New loan", "New loan")
    today = datetime.date.today()
    start = _months_ago(3, today)
    credit.fill(
        {
            "Name": "Kredyt Testowy E2E",
            "Principal": "12000",
            "APR (%)": "6",
            "Term (months)": "12",
            "Start date": start.isoformat(),
        }
    )
    credit.save_and_close()

    credit.open_tab("Loans")
    loan = credit.item("Kredyt Testowy E2E")
    expect(loan).to_contain_text("12,000.00 PLN @ 6.00% · 12 months")
    expect(loan).to_contain_text("1,032.80 PLN / month")
    expect(loan).to_contain_text("Remaining by schedule: 9,066.99 PLN")
    expect(loan).to_contain_text("Month 3 / 12")
    due = _next_due(1, today)
    expect(loan).to_contain_text(due.strftime("%d.%m.%Y"))

    loan.get_by_text("Amortisation schedule").click()
    expect(loan.get_by_text("+ 6 more rows")).to_be_visible()
    expect(loan).to_contain_text("972.80")
    expect(loan).to_contain_text("60.00")
    expect(loan).to_contain_text("11,027.20")
    # The sixth month is shown, the seventh is not.
    expect(loan).to_contain_text("6,089.76")
    expect(loan).not_to_contain_text("5,087.41")


def test_credit_card_existing_account_is_the_default(
    page: Page, base_url: str, card_spending: int
) -> None:
    """Covers: KAL-CRD-009"""
    credit = CreditPage(page, base_url)
    credit.open_new("New card", "New credit card")
    expect(
        credit.dialog.get_by_role("radio", name="Use an existing credit account")
    ).to_be_checked()
    expect(credit.dialog).to_contain_text("mKarta E2E")
    expect(credit.field("Name")).to_have_count(0)
    credit.fill({"Credit limit": "3000"})
    credit.save_and_close()

    card = credit.item("mKarta E2E")
    expect(card).to_contain_text("750.50 / 3,000.00 PLN owed")
    expect(card).to_contain_text("25%")
    assert _our_account_names() == ["mKarta E2E"]


def test_credit_card_existing_account_takes_a_moved_card(
    page: Page, base_url: str, card_spending: int
) -> None:
    """Covers: KAL-CRD-010"""
    seed_card("Pusta karta E2E", "3000")
    credit = CreditPage(page, base_url)
    expect(credit.item("Pusta karta E2E")).to_contain_text("0.00 / 3,000.00 PLN owed")

    credit.item("Pusta karta E2E").get_by_role("button", name="Edit card").click()
    expect(credit.dialog).to_contain_text("Edit credit card")
    credit.choose_account("mKarta E2E")
    credit.save_and_close()

    expect(credit.item("mKarta E2E")).to_contain_text("750.50 / 3,000.00 PLN owed")
    expect(credit.item("Pusta karta E2E")).to_have_count(0)
    # The empty account stays, for the member to delete on the Accounts page.
    assert _our_account_names() == ["Pusta karta E2E", "mKarta E2E"]
