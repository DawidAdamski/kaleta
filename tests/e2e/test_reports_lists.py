# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Ready-made reports — largest transactions and budget variance.

Covers: KAL-RPT-301, KAL-RPT-302

Page URLs: /reports/largest-transactions, /reports/budget-variance.
``ListReportsPage`` holds every selector. The amounts are too large for any other
test of the suite to outrank them, and the budget month is one nothing else books in.
"""

from __future__ import annotations

import calendar
import datetime
from collections.abc import Iterator

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e.ledger import pick_open_menu_option
from tests.e2e.seed_helpers import (
    delete_account,
    delete_category,
    delete_transaction,
    seed_account,
    seed_budget,
    seed_category,
    seed_transaction,
)

TODAY = datetime.date.today()
#: A month no other test of the suite books in: the suite shares one family.
YEAR = TODAY.year - 5
MONTH = 5


class ListReportsPage:
    """The two list reports, as a member uses them."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        self.base_url = base_url

    def open(self, path: str, ready: str) -> None:
        self.page.goto(f"{self.base_url}{path}")
        expect(self.page.get_by_role("combobox", name=ready)).to_be_visible(timeout=20000)

    def pick(self, label: str, option: str) -> None:
        self.page.get_by_role("combobox", name=label).click()
        pick_open_menu_option(self.page, option)

    def row(self, name: str) -> Locator:
        return self.page.get_by_role("row").filter(has_text=name)

    def figure(self, label: str) -> Locator:
        """The card of one headline figure, by its label."""
        return self.page.locator(".q-card").filter(has_text=label).first


@pytest.fixture
def large_expenses() -> Iterator[None]:
    """KAL-RPT-301's rows: three large expenses, a larger sale, a larger future expense."""
    account_id = seed_account("Konto RPT301 E2E")
    spend = seed_category("Wydatki RPT301")
    sale = seed_category("Sprzedaż RPT301", cat_type="income")
    days = datetime.timedelta
    rows = [
        seed_transaction(
            account_id, spend, 912345.67, date=TODAY - days(3), description="Dach RPT301"
        ),
        seed_transaction(
            account_id, spend, 845000.0, date=TODAY - days(10), description="Samochód RPT301"
        ),
        seed_transaction(
            account_id, spend, 880000.0, date=TODAY - days(60), description="Łódź RPT301"
        ),
        seed_transaction(
            account_id,
            sale,
            990000.0,
            tx_type="income",
            date=TODAY - days(5),
            description="Sprzedaż RPT301",
        ),
        seed_transaction(
            account_id, spend, 999999.0, date=TODAY + days(7), description="Przyszły RPT301"
        ),
    ]
    yield
    for row in rows:
        delete_transaction(row)
    for category_id in (spend, sale):
        delete_category(category_id)
    delete_account(account_id)


@pytest.fixture
def may_budgets() -> Iterator[None]:
    """KAL-RPT-302's month: two budgets, spending on three categories and on none."""
    day = datetime.date(YEAR, MONTH, 12)
    account_id = seed_account("Konto RPT302 E2E")
    home = seed_category("Dom RPT302")
    cinema = seed_category("Kino RPT302")
    gifts = seed_category("Prezenty RPT302")
    gone = seed_category("Usunięta RPT302")
    seed_budget(home, 1000.0, MONTH, YEAR)
    seed_budget(cinema, 300.0, MONTH, YEAR)
    rows = [
        seed_transaction(account_id, home, 1250.0, date=day),
        seed_transaction(account_id, cinema, 120.0, date=day),
        seed_transaction(account_id, gifts, 80.0, date=day),
        seed_transaction(account_id, gone, 40.0, date=day),
    ]
    # A deleted category leaves its spending without one.
    delete_category(gone)
    yield
    for row in rows:
        delete_transaction(row)
    for category_id in (home, cinema, gifts):
        delete_category(category_id)
    delete_account(account_id)


def test_the_largest_expenses_of_a_window(page: Page, base_url: str, large_expenses: None) -> None:
    """Covers: KAL-RPT-301"""
    report = ListReportsPage(page, base_url)
    report.open("/reports/largest-transactions", "Window (days)")

    expect(report.row("Dach RPT301")).to_contain_text("912,345.67", timeout=10000)
    expect(report.row("Łódź RPT301")).to_contain_text("880,000.00")
    expect(report.row("Samochód RPT301")).to_contain_text("845,000.00")

    report.pick("Window (days)", "30")
    expect(report.row("Łódź RPT301")).to_have_count(0, timeout=10000)
    expect(report.row("Dach RPT301")).to_contain_text("912,345.67")


def test_budget_against_spending_for_a_month(page: Page, base_url: str, may_budgets: None) -> None:
    """Covers: KAL-RPT-302"""
    report = ListReportsPage(page, base_url)
    report.open("/reports/budget-variance", "Month")
    report.pick("Year", str(YEAR))
    report.pick("Month", calendar.month_name[MONTH])

    expect(report.figure("Total Planned")).to_contain_text("1,300.00", timeout=10000)
    expect(report.figure("Total Actual")).to_contain_text("1,490.00")
    expect(report.figure("Over Budget")).to_contain_text("1")
    expect(report.row("Dom RPT302")).to_contain_text("1,000.00")
    expect(report.row("Dom RPT302")).to_contain_text("1,250.00")
    expect(report.row("Dom RPT302")).to_contain_text("-250.00")
    expect(report.row("Kino RPT302")).to_contain_text("180.00")
    expect(report.row("Prezenty RPT302")).to_contain_text("0.00")
    expect(report.row("Prezenty RPT302")).to_contain_text("-80.00")
    uncategorised = report.row("40.00").filter(has=page.get_by_role("cell", name="—", exact=True))
    expect(uncategorised).to_have_count(1)
