# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Money Flow.

Covers: KAL-FLW-001, KAL-FLW-002, KAL-RPT-102

Page URL: /reports/money-flow. ``MoneyFlowPage`` holds every selector. The
ribbons themselves are drawn on a canvas; the CSV export lists them, so the
tests read the graph from it. Splits, the accounts view and the direction of a
transfer are covered below the page (``tests/integration/test_analysis_api.py``).
"""

from __future__ import annotations

import calendar
import datetime
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e.ledger import pick_open_menu_option
from tests.e2e.seed_helpers import (
    delete_account,
    delete_category,
    delete_personal_loan,
    delete_transaction,
    seed_account,
    seed_category,
    seed_personal_loan,
    seed_transaction,
)

#: Months no other test of the suite books in: the suite shares one family.
YEAR = datetime.date.today().year - 4
SURPLUS_MONTH = 7
DEFICIT_MONTH = 8


class MoneyFlowPage:
    """The Money Flow report, as a member uses it."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        page.goto(f"{base_url}/reports/money-flow")
        expect(page.get_by_role("combobox", name="Month")).to_be_visible(timeout=20000)

    def pick(self, label: str, option: str) -> None:
        self.page.get_by_role("combobox", name=label).click()
        pick_open_menu_option(self.page, option)

    def show_month(self, year: int, month: int) -> None:
        self.pick("Year", str(year))
        self.pick("Month", calendar.month_name[month])

    def figure(self, label: str) -> Locator:
        """The card of one headline figure, by its label."""
        return self.page.locator(".q-card").filter(has=self.page.get_by_text(label, exact=True))

    @property
    def export(self) -> Locator:
        return self.page.get_by_role("link", name="Export CSV")

    def day(self, label: str) -> Locator:
        return self.page.get_by_label(label, exact=True)

    def exported(self) -> tuple[str, list[str]]:
        """The name and the lines of the CSV file the page exports."""
        with self.page.expect_download() as download:
            self.export.click()
        lines = Path(download.value.path()).read_text(encoding="utf-8-sig").splitlines()
        return download.value.suggested_filename, lines


@pytest.fixture
def two_months(base_url: str) -> Iterator[None]:
    """A month that ends with money left, with a loan, and one that ends short."""
    july = datetime.date(YEAR, SURPLUS_MONTH, 10)
    august = datetime.date(YEAR, DEFICIT_MONTH, 10)
    account_id = seed_account("Konto FLW E2E")
    salary = seed_category("Pensja FLW E2E", cat_type="income")
    rent = seed_category("Czynsz FLW E2E")
    lent = seed_category("Pożyczka FLW E2E")
    rows = [
        seed_transaction(account_id, salary, 6000.0, tx_type="income", date=july),
        seed_transaction(account_id, rent, 2500.0, date=july),
        seed_transaction(account_id, salary, 1000.0, tx_type="income", date=august),
        seed_transaction(account_id, rent, 1500.0, date=august),
    ]
    loan_row = seed_transaction(account_id, lent, 400.0, date=july, description="dla Oli")
    loan = seed_personal_loan("Ola FLW E2E", 400.0, opened_at=july, transaction_id=loan_row)
    yield
    delete_personal_loan(loan)
    for row in [*rows, loan_row]:
        delete_transaction(row)
    for category_id in (salary, rent, lent):
        delete_category(category_id)
    delete_account(account_id)


def test_the_money_flow_of_a_month(page: Page, base_url: str, two_months: None) -> None:
    """Covers: KAL-FLW-001, KAL-FLW-002, KAL-RPT-102"""
    flow = MoneyFlowPage(page, base_url)
    flow.show_month(YEAR, SURPLUS_MONTH)

    expect(page.get_by_text(f"Money flow — {YEAR}-07", exact=True)).to_be_visible(timeout=10000)
    expect(flow.figure("Total Income")).to_contain_text("6,000.00")
    expect(flow.figure("Total Expenses")).to_contain_text("2,500.00")
    # Net leaves the lent money out; the Surplus ribbon counts it (3,500 - 400).
    expect(flow.figure("Surplus")).to_contain_text("3,500.00")
    # ... so the lent money stands beside it (KAL-RPT-102).
    expect(flow.figure("Lent or repaid")).to_contain_text("400.00")

    name, lines = flow.exported()
    assert name == f"money_flow_{YEAR}-07.csv"
    assert lines[0] == "source,target,amount"
    assert "Pensja FLW E2E,Budget,6000.00" in lines
    assert "Budget,Czynsz FLW E2E,2500.00" in lines
    assert "Budget,Loans,400.00" in lines
    assert "Budget,Surplus,3100.00" in lines

    flow.show_month(YEAR, DEFICIT_MONTH)
    expect(flow.figure("Covered from savings")).to_contain_text("500.00", timeout=10000)
    name, lines = flow.exported()
    assert "Covered from savings,Budget,500.00" in lines


def test_a_year_the_accounts_and_a_range_that_ends_first(
    page: Page, base_url: str, two_months: None
) -> None:
    """Covers: KAL-FLW-001, KAL-RPT-016 — the other periods, the accounts view, a refused range."""
    flow = MoneyFlowPage(page, base_url)
    flow.pick("Period", "Year")
    flow.pick("Year", str(YEAR))
    expect(page.get_by_text(f"Money flow — {YEAR}", exact=True)).to_be_visible(timeout=10000)

    flow.pick("View", "Accounts")
    expect(flow.figure("Transfers")).to_be_visible(timeout=10000)

    # A range that ends before it starts is refused at its last day, not drawn empty.
    flow.pick("Period", "Custom range")
    flow.day("From").fill(f"{YEAR}-07-10")
    flow.day("To").fill(f"{YEAR}-07-01")
    expect(page.get_by_text("The end of the period is before its start.")).to_be_visible(
        timeout=10000
    )
    expect(flow.figure("Total Income")).to_have_count(0)
