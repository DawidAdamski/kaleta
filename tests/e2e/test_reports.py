# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Ready-made reports — the library and the income statement.

Covers: KAL-RPT-013, KAL-RPT-014, KAL-RPT-015

Page URLs: /reports, /reports/income-statement, and /reports/cash-flow, which
leads to the income statement now. ``ReportsPage`` holds every
selector. The loan lines of the income statement are in ``test_debt_tracking.py``
(KAL-DBT-004), opening a card from the keyboard in ``test_pointer_only_controls.py``
(KAL-UIX-009).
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
    delete_transaction,
    seed_account,
    seed_category,
    seed_transaction,
)

#: The reports the library lists, by title and address (KAL-RPT-013).
LISTED = [
    ("Income Statement", "/reports/income-statement"),
    ("Budget vs Actual", "/reports/budget-variance"),
    ("Savings Rate", "/reports/savings-rate"),
    ("Spending by Category", "/reports/spending-by-category"),
    ("Top Merchants", "/reports/top-merchants"),
    ("Year-over-Year", "/reports/yoy"),
    ("Year-to-Date Summary", "/reports/ytd-summary"),
    ("Largest Transactions", "/reports/largest-transactions"),
    ("Net Worth Statement", "/reports/net-worth-statement"),
    ("Money Flow", "/reports/money-flow"),
]

#: A month no other test of the suite books in: the suite shares one family.
YEAR = datetime.date.today().year - 4
MONTH = 3


class ReportsPage:
    """The report library and the income statement, as a member uses them."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        self.base_url = base_url

    def open_library(self) -> None:
        self.page.goto(f"{self.base_url}/reports")
        expect(self.card("Income Statement")).to_be_visible(timeout=20000)

    def card(self, title: str) -> Locator:
        return self.page.get_by_role("link").filter(has=self.page.get_by_text(title, exact=True))

    @property
    def builder(self) -> Locator:
        return self.page.get_by_role("link", name="Open Builder")

    @property
    def export(self) -> Locator:
        return self.page.get_by_role("link", name="Export CSV")

    def open_income_statement(self) -> None:
        self.page.goto(f"{self.base_url}/reports/income-statement")
        expect(self.page.get_by_role("combobox", name="Month")).to_be_visible(timeout=20000)

    def pick(self, label: str, option: str) -> None:
        self.page.get_by_role("combobox", name=label).click()
        pick_open_menu_option(self.page, option)

    def show_month(self, year: int, month: int) -> None:
        self.pick("Year", str(year))
        self.pick("Month", calendar.month_name[month])

    def figure(self, label: str) -> Locator:
        """The card of one headline figure, by its label."""
        return self.page.locator(".q-card").filter(has_text=label).first

    def table(self, title: str) -> Locator:
        """The card of one table, by its title."""
        return self.page.locator(".q-card").filter(has=self.page.get_by_text(title, exact=True))

    def row(self, table: str, name: str) -> Locator:
        return self.table(table).get_by_role("row").filter(has_text=name)


@pytest.fixture
def march(base_url: str) -> Iterator[None]:
    """One month of income and spending, in a month nothing else books in."""
    day = datetime.date(YEAR, MONTH, 10)
    account_id = seed_account("Konto RPT014 E2E")
    salary = seed_category("Pensja RPT014", cat_type="income")
    rent = seed_category("Czynsz RPT014")
    food = seed_category("Jedzenie RPT014")
    rows = [
        seed_transaction(account_id, salary, 5000.0, tx_type="income", date=day),
        seed_transaction(account_id, rent, 1800.0, date=day),
        seed_transaction(account_id, food, 420.5, date=day),
    ]
    yield
    for row in rows:
        delete_transaction(row)
    for category_id in (salary, rent, food):
        delete_category(category_id)
    delete_account(account_id)


def test_the_library_lists_the_ready_made_reports(page: Page, base_url: str) -> None:
    """Covers: KAL-RPT-013"""
    reports = ReportsPage(page, base_url)
    reports.open_library()

    for title, path in LISTED:
        expect(reports.card(title)).to_have_attribute("href", path)
    # Merged into the income statement: no card of its own any more.
    expect(reports.card("Cash Flow Statement")).to_have_count(0)
    expect(page.locator('main a[href^="/reports/"]')).to_have_count(len(LISTED) + 1)
    expect(reports.builder).to_have_attribute("href", "/reports/builder")

    reports.card("Income Statement").click()
    expect(page).to_have_url(f"{base_url}/reports/income-statement", timeout=10000)


def test_the_income_statement_of_a_month(page: Page, base_url: str, march: None) -> None:
    """Covers: KAL-RPT-014"""
    reports = ReportsPage(page, base_url)
    reports.open_income_statement()
    reports.show_month(YEAR, MONTH)

    expect(reports.figure("Total Income")).to_contain_text("5,000.00", timeout=10000)
    expect(reports.figure("Total Expenses")).to_contain_text("2,220.50")
    expect(reports.figure("Net Income")).to_contain_text("2,779.50")
    expect(reports.row("Income", "Pensja RPT014")).to_contain_text("5,000.00")
    expect(reports.row("Expense", "Czynsz RPT014")).to_contain_text("1,800.00")
    expect(reports.row("Expense", "Jedzenie RPT014")).to_contain_text("420.50")

    with page.expect_download() as download:
        reports.export.click()
    assert download.value.suggested_filename == f"income_statement_{YEAR}_{MONTH:02d}.csv"
    lines = Path(download.value.path()).read_text(encoding="utf-8-sig").splitlines()
    assert lines[0] == "Type,Category,Amount"
    assert "income,Pensja RPT014,5000.00" in lines
    assert "expense,Czynsz RPT014,1800.00" in lines
    assert "expense,Jedzenie RPT014,420.50" in lines

    # A month with nothing in it says so, instead of a page of zeros.
    reports.show_month(YEAR, MONTH + 1)
    expect(page.get_by_text("Nothing in this period", exact=True)).to_be_visible(timeout=10000)
    expect(reports.export).to_have_count(0)


def test_the_cash_flow_address_leads_to_the_income_statement(page: Page, base_url: str) -> None:
    """Covers: KAL-RPT-015"""
    page.goto(f"{base_url}/reports/cash-flow")
    expect(page).to_have_url(f"{base_url}/reports/income-statement", timeout=10000)
    expect(page.get_by_role("heading", name="Income Statement", level=2)).to_be_visible(
        timeout=20000
    )
