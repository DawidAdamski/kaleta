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
import re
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
    seed_budget,
    seed_category,
    seed_transaction,
)

TODAY = datetime.date.today()
#: A month no other test of the suite books in: the suite shares one family. Five
#: years back is the annual review's year (budgets in every month) and the year-to-date
#: summary's (totals of the year), so both would see this month's rows.
YEAR = TODAY.year - 7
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
        """The amount of one headline figure, by its label."""
        card = self.page.locator(".q-card").filter(has_text=label).first
        return card.locator("[data-report-figure]")

    @property
    def export(self) -> Locator:
        return self.page.get_by_role("link", name="Export CSV")

    def download(self) -> tuple[str, list[str]]:
        """Export the report; its file name and lines."""
        with self.page.expect_download() as download:
            self.export.click()
        lines = Path(download.value.path()).read_text(encoding="utf-8-sig").splitlines()
        return download.value.suggested_filename, lines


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

    ours = page.locator("main tbody tr").filter(has_text="RPT301")
    expect(ours).to_have_count(3)
    expect(page.locator("main tbody tr").nth(0)).to_contain_text("Dach RPT301")
    expect(page.locator("main tbody tr").nth(1)).to_contain_text("Łódź RPT301")
    expect(page.locator("main tbody tr").nth(2)).to_contain_text("Samochód RPT301")
    # Spending that has happened: not the sale, not next week's expense.
    expect(report.row("Sprzedaż RPT301")).to_have_count(0)
    expect(report.row("Przyszły RPT301")).to_have_count(0)

    report.pick("Window (days)", "30")
    expect(report.row("Łódź RPT301")).to_have_count(0, timeout=10000)
    expect(report.row("Dach RPT301")).to_contain_text("912,345.67")

    roof_day = (TODAY - datetime.timedelta(days=3)).isoformat()
    name, lines = report.download()
    assert name == "largest_transactions.csv"
    assert lines[0] == "Date,Account,Category,Description,Amount"
    assert f"{roof_day},Konto RPT301 E2E,Wydatki RPT301,Dach RPT301,912345.67" in lines

    report.row("Dach RPT301").get_by_role("link", name=f"Open {roof_day} in Transactions").click()
    expect(page).to_have_url(re.compile(rf"/transactions\?.*date_from={roof_day}"), timeout=10000)
    expect(page.get_by_text("Dach RPT301").first).to_be_visible(timeout=20000)


def test_budget_against_spending_for_a_month(page: Page, base_url: str, may_budgets: None) -> None:
    """Covers: KAL-RPT-302"""
    report = ListReportsPage(page, base_url)
    report.open("/reports/budget-variance", "Month")
    report.pick("Year", str(YEAR))
    report.pick("Month", calendar.month_name[MONTH])

    expect(report.figure("Total Planned")).to_contain_text("1,300.00", timeout=10000)
    expect(report.figure("Total Actual")).to_contain_text("1,490.00")
    expect(report.figure("Over Budget")).to_have_text("1")
    expect(report.row("Dom RPT302")).to_contain_text("1,000.00")
    expect(report.row("Dom RPT302")).to_contain_text("1,250.00")
    expect(report.row("Dom RPT302")).to_contain_text("-250.00")
    expect(report.row("Kino RPT302")).to_contain_text("180.00")
    expect(report.row("Prezenty RPT302")).to_contain_text("0.00")
    expect(report.row("Prezenty RPT302")).to_contain_text("-80.00")
    uncategorised = report.row("40.00").filter(has=page.get_by_role("cell", name="—", exact=True))
    expect(uncategorised).to_have_count(1)
    expect(page.get_by_text("Counts the calendar month", exact=False)).to_contain_text(
        "Realization tab of Budgets"
    )

    name, lines = report.download()
    assert name == f"budget_variance_{YEAR}_{MONTH:02d}.csv"
    assert lines[0] == "Category,Planned,Actual,Variance,variance_pct"
    assert "Dom RPT302,1000.00,1250.00,-250.00,-25.0%" in lines
    assert "Kino RPT302,300.00,120.00,180.00,60.0%" in lines
    assert "Prezenty RPT302,0,80.00,-80.00,—" in lines
