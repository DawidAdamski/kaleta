# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Ready-made reports — the savings rate, year over year, year to date.

Covers: KAL-RPT-201, KAL-RPT-202, KAL-RPT-203

Page URLs: /reports/savings-rate, /reports/yoy, /reports/ytd-summary. ``RatesPage``
holds every selector. The suite shares one family, so each test books in a period
no other test books in, and takes its rows away again.
"""

from __future__ import annotations

import calendar
import datetime
import re
from collections.abc import Iterator
from dataclasses import dataclass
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

TODAY = datetime.date.today()


def _months_back(count: int) -> tuple[int, int]:
    """The year and month ``count`` months before this one."""
    index = TODAY.year * 12 + TODAY.month - 1 - count
    return index // 12, index % 12 + 1


#: A month inside the 24-month window and outside the last 12, which other tests use,
#: and not a July: the budget comparisons e2e books one in July of last year.
RATE_YEAR, RATE_MONTH = _months_back(17) if _months_back(17)[1] != 7 else _months_back(18)
#: Year over year compares this year with the one before; nothing else books in either
#: (four back is the money flow, spending and reports e2e's year).
YOY_YEAR = TODAY.year - 9
#: A whole past year for the year-to-date summary.
YTD_YEAR = TODAY.year - 5


class RatesPage:
    """The three reports, as a member reads them."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        self.base_url = base_url

    def open(self, path: str, control: str) -> None:
        self.page.goto(f"{self.base_url}/reports/{path}")
        expect(self.page.get_by_role("combobox", name=control, exact=True)).to_be_visible(
            timeout=20000
        )

    def pick(self, label: str, option: str) -> None:
        self.page.get_by_role("combobox", name=label, exact=True).click()
        pick_open_menu_option(self.page, option)

    def figure(self, label: str) -> Locator:
        """The card of one headline figure, by its label."""
        return (
            self.page.locator(".q-card").filter(has=self.page.get_by_text(label, exact=True)).first
        )

    def row(self, name: str) -> Locator:
        return self.page.get_by_role("row").filter(has_text=name)

    def tone(self, label: str) -> Locator:
        """The icon of one headline figure, coloured as good or bad news."""
        return self.figure(label).locator(".q-icon")

    @property
    def export(self) -> Locator:
        return self.page.get_by_text("Export CSV", exact=True)

    def download(self) -> tuple[str, list[str]]:
        """The exported file's name and lines."""
        with self.page.expect_download() as download:
            self.export.click()
        lines = Path(download.value.path()).read_text(encoding="utf-8-sig").splitlines()
        return download.value.suggested_filename, lines


@dataclass
class Ledger:
    """What a test booked, to take away again."""

    account: int
    categories: list[int]
    rows: list[int]

    def book(self, category: int, amount: float, day: datetime.date, kind: str) -> None:
        self.rows.append(seed_transaction(self.account, category, amount, tx_type=kind, date=day))

    def remove(self) -> None:
        for row in self.rows:
            delete_transaction(row)
        for category in self.categories:
            delete_category(category)
        delete_account(self.account)


@pytest.fixture
def ledger(request: pytest.FixtureRequest) -> Iterator[Ledger]:
    tag = request.node.name[-12:]
    booked = Ledger(seed_account(f"Konto {tag}"), [], [])
    yield booked
    booked.remove()


def test_the_savings_rate_of_each_month(page: Page, base_url: str, ledger: Ledger) -> None:
    """Covers: KAL-RPT-201"""
    salary = seed_category("Pensja RPT201", cat_type="income")
    rent = seed_category("Czynsz RPT201")
    ledger.categories += [salary, rent]
    day = datetime.date(RATE_YEAR, RATE_MONTH, 10)
    ledger.book(salary, 4000.0, day, "income")
    ledger.book(rent, 3000.0, day, "expense")

    rates = RatesPage(page, base_url)
    rates.open("savings-rate", "Months")
    rates.pick("Months", "24")

    row = rates.row(f"{calendar.month_abbr[RATE_MONTH]} {RATE_YEAR}")
    expect(row).to_contain_text("4,000.00", timeout=10000)
    expect(row).to_contain_text("3,000.00")
    expect(row).to_contain_text("1,000.00")
    expect(row).to_contain_text("25.0%")
    # The average's rule and the unfinished last month are said, not left to guess.
    expect(page.get_by_text("counts a month without income as 0%")).to_be_visible()
    expect(page.get_by_text("is not over yet")).to_be_visible()

    name, lines = rates.download()
    assert name == "savings_rate.csv"
    assert lines[0] == "Month,Income,Expense,Savings,Savings Rate"
    assert f"{RATE_YEAR}-{RATE_MONTH:02d},4000.00,3000.00,1000.00,25.0%" in lines


def test_a_year_against_the_year_before(page: Page, base_url: str, ledger: Ledger) -> None:
    """Covers: KAL-RPT-202"""
    salary = seed_category("Pensja RPT202", cat_type="income")
    food = seed_category("Jedzenie RPT202")
    ledger.categories += [salary, food]
    ledger.book(food, 1000.0, datetime.date(YOY_YEAR - 1, 3, 10), "expense")
    ledger.book(food, 500.0, datetime.date(YOY_YEAR - 1, 5, 10), "expense")
    ledger.book(food, 1200.0, datetime.date(YOY_YEAR, 3, 10), "expense")
    ledger.book(salary, 2000.0, datetime.date(YOY_YEAR - 1, 6, 10), "income")
    ledger.book(salary, 1500.0, datetime.date(YOY_YEAR, 6, 10), "income")

    rates = RatesPage(page, base_url)
    rates.open("yoy", "Year")
    rates.pick("Year", str(YOY_YEAR))

    expect(rates.figure(str(YOY_YEAR))).to_contain_text("1,200.00", timeout=10000)
    expect(rates.figure(str(YOY_YEAR - 1))).to_contain_text("1,500.00")
    expect(rates.figure("Delta")).to_contain_text("-300.00")
    # Less spent is good news.
    expect(rates.tone("Delta")).to_have_class(re.compile("k-amount--in"))

    name, lines = rates.download()
    assert name == f"yoy_{YOY_YEAR}.csv"
    assert lines[0] == f"Month,{YOY_YEAR},{YOY_YEAR - 1},Delta,delta_pct"
    assert "Mar,1200.00,1000.00,200.00,20.0%" in lines
    assert "May,0.00,500.00,-500.00,-100.0%" in lines

    rates.pick("Compare", "Income")
    expect(rates.figure(str(YOY_YEAR))).to_contain_text("1,500.00", timeout=10000)
    expect(rates.figure(str(YOY_YEAR - 1))).to_contain_text("2,000.00")
    expect(rates.figure("Delta")).to_contain_text("-500.00")
    # Less earned is bad news; the old page showed it green.
    expect(rates.tone("Delta")).to_have_class(re.compile("k-amount--out"))


def test_the_summary_of_a_year(page: Page, base_url: str, ledger: Ledger) -> None:
    """Covers: KAL-RPT-203"""
    salary = seed_category("Pensja RPT203", cat_type="income")
    rent = seed_category("Czynsz RPT203")
    food = seed_category("Jedzenie RPT203")
    ledger.categories += [salary, rent, food]
    ledger.book(salary, 10000.0, datetime.date(YTD_YEAR, 2, 10), "income")
    ledger.book(rent, 3000.0, datetime.date(YTD_YEAR, 2, 12), "expense")
    ledger.book(food, 1500.0, datetime.date(YTD_YEAR, 11, 20), "expense")

    rates = RatesPage(page, base_url)
    rates.open("ytd-summary", "Year")
    rates.pick("Year", str(YTD_YEAR))

    expect(rates.figure("YTD Income")).to_contain_text("10,000.00", timeout=10000)
    # A past year is the whole year, and the page says which days it summed.
    expect(page.get_by_text(f"From 01.01.{YTD_YEAR} to 31.12.{YTD_YEAR}.")).to_be_visible()
    expect(rates.figure("YTD Expenses")).to_contain_text("4,500.00")
    expect(rates.figure("YTD Net")).to_contain_text("5,500.00")
    expect(rates.figure("Savings Rate")).to_contain_text("55.0%")

    name, lines = rates.download()
    assert name == f"ytd_summary_{YTD_YEAR}.csv"
    assert lines[0] == "kind,label,Amount"
    assert "income,,10000.00" in lines
    assert "expenses,,4500.00" in lines
    assert "net,,5500.00" in lines
    assert "savings_rate_pct,,55.00" in lines
    assert lines.index("category,Czynsz RPT203,3000.00") < lines.index(
        "category,Jedzenie RPT203,1500.00"
    )
