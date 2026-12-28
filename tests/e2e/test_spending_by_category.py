# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for the Spending by Category report.

Covers: KAL-RPT-101

Page URL: /reports/spending-by-category. ``SpendingPage`` holds every selector.
How split lines feed the report is covered below the page (KAL-SPL-003).
"""

from __future__ import annotations

import datetime
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e.seed_helpers import (
    delete_account,
    delete_category,
    delete_transaction,
    seed_account,
    seed_category,
    seed_transaction,
)

#: An October no other test of the suite books in: the suite shares one family.
YEAR = datetime.date.today().year - 4
FIRST = datetime.date(YEAR, 10, 1)
LAST = datetime.date(YEAR, 10, 31)


class SpendingPage:
    """The Spending by Category report, as a member uses it."""

    FROM = "From"
    TO = "To"

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        page.goto(f"{base_url}/reports/spending-by-category")
        expect(self.day(self.TO)).to_be_visible(timeout=20000)

    def day(self, label: str) -> Locator:
        return self.page.get_by_label(label, exact=True)

    def show(self, first: datetime.date, last: datetime.date) -> None:
        """The range from ``first`` to ``last``, both days included."""
        self.day(self.FROM).fill(first.isoformat())
        self.day(self.TO).fill(last.isoformat())

    def row(self, name: str) -> Locator:
        return self.page.get_by_role("row").filter(has_text=name)

    @property
    def export(self) -> Locator:
        return self.page.get_by_role("link", name="Export CSV")

    def exported(self) -> tuple[str, list[str]]:
        with self.page.expect_download() as download:
            self.export.click()
        lines = Path(download.value.path()).read_text(encoding="utf-8-sig").splitlines()
        return download.value.suggested_filename, lines


@pytest.fixture
def october(base_url: str) -> Iterator[None]:
    """Rent on the last day of October, a film on the fifth, and a book after it."""
    account_id = seed_account("Konto RPT101 E2E")
    rent = seed_category("Czynsz RPT101")
    film = seed_category("Kino RPT101")
    book = seed_category("Książki RPT101")
    rows = [
        seed_transaction(account_id, rent, 300.0, date=LAST),
        seed_transaction(account_id, film, 100.0, date=datetime.date(YEAR, 10, 5)),
        seed_transaction(account_id, book, 50.0, date=datetime.date(YEAR, 11, 1)),
    ]
    yield
    for row in rows:
        delete_transaction(row)
    for category_id in (rent, film, book):
        delete_category(category_id)
    delete_account(account_id)


def test_the_spending_of_a_range_by_category(page: Page, base_url: str, october: None) -> None:
    """Covers: KAL-RPT-101"""
    spending = SpendingPage(page, base_url)
    spending.show(FIRST, LAST)

    expect(spending.row("Czynsz RPT101")).to_contain_text("300.00", timeout=10000)
    expect(spending.row("Czynsz RPT101")).to_contain_text("75.0%")
    expect(spending.row("Kino RPT101")).to_contain_text("100.00")
    expect(spending.row("Kino RPT101")).to_contain_text("25.0%")
    # The day after the range is not in it.
    expect(spending.row("Książki RPT101")).to_have_count(0)

    name, lines = spending.exported()
    assert name == f"spending_by_category_{FIRST}_{LAST}.csv"
    assert "Czynsz RPT101,300.00,75.0" in lines
    assert "Kino RPT101,100.00,25.0" in lines
