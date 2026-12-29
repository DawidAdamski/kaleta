# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Debt Tracking.

Covers: KAL-DBT-001, KAL-DBT-002, KAL-DBT-003, KAL-DBT-004, KAL-DBT-006, KAL-DBT-007,
KAL-DBT-008
Page URL: /wizard/personal-loans

``LoansPage`` holds every selector. The suite shares one database, so the
header totals add up every loan the session seeded: the tests read a loan's
own row, and the totals only for a currency no other test uses.
"""

from __future__ import annotations

import datetime

from playwright.sync_api import Locator, Page, expect

from tests.e2e.ledger import pick_open_menu_option
from tests.e2e.seed_helpers import (
    delete_personal_loan,
    seed_account,
    seed_category,
    seed_personal_loan,
    seed_transaction,
)

URL = "/wizard/personal-loans"


class LoansPage:
    """The Personal Loans page as a member uses it."""

    def __init__(self, page: Page, base_url: str, query: str = "") -> None:
        self.page = page
        page.goto(f"{base_url}{URL}{query}")
        expect(self.add_button).to_be_visible(timeout=20000)

    @property
    def add_button(self) -> Locator:
        return self.page.get_by_role("button", name="New loan", exact=True)

    @property
    def dialog(self) -> Locator:
        return self.page.get_by_role("dialog")

    def loan(self, counterparty: str) -> Locator:
        """The block of one loan, found by the name of the person."""
        return self.page.locator(".loan").filter(
            has=self.page.get_by_text(counterparty, exact=True)
        )

    def remaining(self, counterparty: str, amount: str) -> Locator:
        return self.loan(counterparty).get_by_text(f"Remaining: {amount} PLN", exact=True)

    def fill_amount(self, value: str) -> None:
        field = self.dialog.get_by_label("Amount", exact=True)
        field.click(click_count=3)
        field.fill(value)

    def record_repayment(self, counterparty: str, amount: str) -> None:
        self.loan(counterparty).get_by_role("button", name="Record repayment").click()
        expect(self.dialog.get_by_text("Record repayment", exact=True)).to_be_visible(timeout=5000)
        self.fill_amount(amount)
        self.dialog.get_by_role("button", name="Save").click()


def test_debts_panel_shows_balance_per_person(page: Page, base_url: str) -> None:
    """Covers: KAL-DBT-002

    Outstanding loans to and from counterparties appear on the debts panel with
    aggregate header totals and per-person remaining balances.
    """
    seed_personal_loan("Marek DBT E2E", 400.0, direction="outgoing")
    seed_personal_loan("Ania DBT E2E", 150.0, direction="incoming")

    loans = LoansPage(page, base_url)
    expect(page.get_by_role("main").get_by_text("Personal Loans", exact=True).first).to_be_visible(
        timeout=5000
    )
    expect(page.get_by_text("They owe you", exact=True).first).to_be_visible(timeout=5000)
    expect(page.get_by_text("You owe", exact=True).first).to_be_visible(timeout=5000)

    expect(loans.remaining("Marek DBT E2E", "400.00")).to_be_visible(timeout=5000)
    expect(loans.remaining("Ania DBT E2E", "150.00")).to_be_visible(timeout=5000)


def test_repayment_reduces_outstanding_balance(page: Page, base_url: str) -> None:
    """Covers: KAL-DBT-003

    Recording a repayment against an outstanding loan reduces the remaining balance.
    """
    seed_personal_loan("Marek Repay E2E", 400.0, direction="outgoing")

    loans = LoansPage(page, base_url)
    expect(loans.remaining("Marek Repay E2E", "400.00")).to_be_visible(timeout=5000)

    loans.record_repayment("Marek Repay E2E", "250")

    expect(loans.remaining("Marek Repay E2E", "150.00")).to_be_visible(timeout=5000)


def test_lending_linked_to_yesterdays_transfer(page: Page, base_url: str) -> None:
    """Covers: KAL-DBT-001

    The add-loan dialog links an existing transaction (yesterday's transfer);
    picking it fills the principal, and the loan shows the full balance.
    """
    yesterday = datetime.date.today() - datetime.timedelta(days=1)
    acc_id = seed_account("Konto DBT001 E2E")
    cat_id = seed_category("Przelewy DBT001 E2E")
    tx_id = seed_transaction(
        acc_id, cat_id, 400.0, date=yesterday, description="Przelew dla Marka DBT001"
    )

    loans = LoansPage(page, base_url)
    loans.add_button.click()
    loans.dialog.get_by_label("Counterparty").fill("Marek DBT001 E2E")
    loans.dialog.get_by_label("Linked transaction").click()
    pick_open_menu_option(
        page,
        f"{yesterday:%d.%m.%Y} · 400.00 · Przelew dla Marka DBT001 · Konto DBT001 E2E",
    )
    expect(loans.dialog.get_by_label("Amount", exact=True)).to_have_value("400.00", timeout=5000)
    loans.dialog.get_by_role("button", name="Save").click()

    expect(loans.remaining("Marek DBT001 E2E", "400.00")).to_be_visible(timeout=5000)
    expect(loans.loan("Marek DBT001 E2E").get_by_text(f"Transaction #{tx_id}")).to_be_visible(
        timeout=5000
    )


def test_lent_money_is_not_an_expense(page: Page, base_url: str) -> None:
    """Covers: KAL-DBT-004

    A 400.00 transfer recorded as a loan to Marek appears under Loans in the
    monthly income statement, not among the expense categories.
    """
    # Same month last year: the suite shares one database, and the KAL-DBT-001
    # test links its own 400.00 transfer in the current month.
    today = datetime.date.today()
    month_start = datetime.date(today.year - 1, today.month, 1)
    acc_id = seed_account("Konto DBT004 E2E")
    cat_id = seed_category("Przelew Marek DBT004 E2E")
    tx_id = seed_transaction(
        acc_id, cat_id, 400.0, date=month_start, description="Pożyczka dla Marka DBT004"
    )
    seed_personal_loan("Marek DBT004 E2E", 400.0, opened_at=month_start, transaction_id=tx_id)

    page.goto(f"{base_url}/reports/income-statement")
    page.get_by_role("combobox", name="Year").click()
    pick_open_menu_option(page, str(month_start.year))

    loans_card = page.locator(".q-card").filter(has=page.get_by_text("Loans", exact=True))
    expect(loans_card.get_by_role("row", name="Lent or repaid 400.00 PLN")).to_be_visible(
        timeout=10000
    )
    expect(page.get_by_text("Przelew Marek DBT004 E2E", exact=True)).to_have_count(0)


def test_deleting_a_repayment_asks_first(page: Page, base_url: str) -> None:
    """Covers: KAL-DBT-006

    The first question is cancelled and the repayment stays; the second is
    confirmed, and what is left grows back.
    """
    loan_id = seed_personal_loan("Marek Undo E2E", 400.0, direction="outgoing")
    try:
        loans = LoansPage(page, base_url)
        loans.record_repayment("Marek Undo E2E", "100")
        expect(loans.remaining("Marek Undo E2E", "300.00")).to_be_visible(timeout=5000)

        remove = loans.loan("Marek Undo E2E").get_by_role("button", name="Remove repayment")
        remove.click()
        expect(loans.dialog.get_by_text("Remove repayment?", exact=True)).to_be_visible()
        loans.dialog.get_by_role("button", name="Cancel").click()
        expect(loans.dialog).to_be_hidden()
        expect(loans.remaining("Marek Undo E2E", "300.00")).to_be_visible()

        remove.click()
        loans.dialog.get_by_role("button", name="Remove repayment").click()
        expect(loans.remaining("Marek Undo E2E", "400.00")).to_be_visible(timeout=5000)
    finally:
        delete_personal_loan(loan_id)


def test_a_refused_loan_is_told_at_its_field(page: Page, base_url: str) -> None:
    """Covers: KAL-DBT-007

    A blank name and a currency that is no code are refused at their fields in
    plain words, and the dialog stays open; per-currency totals do not mix.
    """
    loans = LoansPage(page, base_url)
    loans.add_button.click()
    loans.dialog.get_by_label("Counterparty").fill("   ")
    loans.dialog.get_by_label("Amount", exact=True).fill("50")
    loans.dialog.get_by_role("button", name="Save").click()
    expect(loans.dialog.get_by_text("This must not be blank.")).to_be_visible(timeout=5000)

    loans.dialog.get_by_label("Counterparty").fill("Jean DBT007 E2E")
    loans.dialog.get_by_label("Currency").fill("E1")
    loans.dialog.get_by_role("button", name="Save").click()
    expect(loans.dialog.get_by_text("A currency is three letters, for example PLN.")).to_be_visible(
        timeout=5000
    )

    loans.dialog.get_by_label("Currency").fill("chf")
    loans.dialog.get_by_role("button", name="Save").click()
    expect(loans.dialog).to_be_hidden(timeout=5000)
    expect(loans.loan("Jean DBT007 E2E").get_by_text("Remaining: 50.00 CHF")).to_be_visible()
    # No other test lends in francs, so the header's CHF line is this loan alone.
    expect(page.get_by_text("50.00 CHF", exact=True)).to_be_visible()


def test_a_focus_link_marks_its_loan(page: Page, base_url: str) -> None:
    """Covers: KAL-DBT-008"""
    loan_id = seed_personal_loan("Ania Focus E2E", 90.0, direction="incoming")
    try:
        loans = LoansPage(page, base_url, f"?focus={loan_id}")
        marked = page.locator(".loan--focused")
        expect(marked).to_have_count(1, timeout=5000)
        expect(marked).to_contain_text("Ania Focus E2E")
        expect(marked).to_be_in_viewport()
        expect(loans.loan("Ania Focus E2E")).to_have_class("loan loan--focused")
    finally:
        delete_personal_loan(loan_id)
