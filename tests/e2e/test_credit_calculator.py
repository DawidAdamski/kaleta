# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Credit Calculator (the ``/credit-calculator`` page).

Covers: KAL-CRD-001, KAL-CRD-002, KAL-CRD-003, KAL-CRD-004, KAL-CRD-005,
KAL-CRD-006, KAL-CRD-007, KAL-CRD-008

``CalculatorPage`` holds every selector. The amounts are those the NiceGUI page
showed before it moved to the SPA, so they pin its arithmetic: rounded rows, totals
summed from the rounded rows. Nothing is saved, so nothing is seeded. Only the dates
of the schedule depend on the day the test runs: it starts in the current month.
"""

from __future__ import annotations

import datetime

from playwright.sync_api import Locator, Page, expect

EQUAL = "Equal installments (annuity)"
DECREASING = "Decreasing installments"
AMOUNT = "Loan Amount (PLN)"
RATE = "Annual Interest Rate (%)"
TERM = "Term (months)"
EXTRA = "Extra Monthly Payment (PLN)"


def _this_month() -> str:
    """The first row's date: this month, as ``Dec 2026``."""
    return datetime.date.today().strftime("%b %Y")


class CalculatorPage:
    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        self.base_url = base_url

    def open(self) -> CalculatorPage:
        self.page.goto(f"{self.base_url}/credit-calculator")
        expect(self.page.get_by_role("button", name="Calculate")).to_be_visible(timeout=15000)
        return self

    def kind(self, name: str) -> None:
        self.page.locator(".q-select").filter(has_text="Payment Type").click()
        self.page.get_by_role("option", name=name).click()

    def fill(self, label: str, value: str) -> None:
        field = self.page.get_by_label(label)
        field.click(click_count=3)
        field.fill(value)

    def loan(self, amount: str, rate: str, term: str, *, extra: str = "0") -> None:
        self.fill(AMOUNT, amount)
        self.fill(RATE, rate)
        self.fill(TERM, term)
        self.fill(EXTRA, extra)

    def calculate(self) -> None:
        self.page.get_by_role("button", name="Calculate").click()

    def figure(self, label: str) -> Locator:
        """The card that names ``label``, with its figure."""
        return self.page.locator(".q-card").filter(has=self.page.get_by_text(label, exact=True))

    def field_error(self, label: str) -> Locator:
        """The message under the field ``label``, as Quasar shows a field's error."""
        field = self.page.locator(".q-field").filter(has=self.page.get_by_label(label))
        return field.locator(".q-field__messages")

    def schedule(self) -> Locator:
        return self.page.locator(".q-table")

    def rows(self) -> Locator:
        """The schedule's months; a virtual scroll puts empty spacer rows around them."""
        return self.schedule().locator("tbody tr").filter(has_text="PLN")

    def row(self, month: int) -> Locator:
        return self.rows().nth(month - 1)


def test_a_consumer_loan_with_equal_installments(page: Page, base_url: str) -> None:
    """Covers: KAL-CRD-001"""
    calc = CalculatorPage(page, base_url).open()
    calc.kind(EQUAL)
    calc.loan("30000", "9.5", "36")
    calc.calculate()

    expect(calc.figure("Monthly Payment")).to_contain_text("960.99 PLN")
    expect(calc.figure("Total Interest")).to_contain_text("4,595.58 PLN")
    # Each row's payment rounded, then added up: 6 grosz above 30,000 + 4,595.58.
    expect(calc.figure("Total Cost")).to_contain_text("34,595.64 PLN")
    expect(calc.figure("Loan Term")).to_contain_text("3y")


def test_a_car_loan_shows_its_schedule(page: Page, base_url: str) -> None:
    """Covers: KAL-CRD-002"""
    calc = CalculatorPage(page, base_url).open()
    calc.kind(EQUAL)
    calc.loan("80000", "7.99", "60")
    calc.calculate()

    expect(calc.figure("Monthly Payment")).to_contain_text("1,621.73 PLN")
    expect(page.get_by_text("Payment Schedule")).to_be_visible()
    head = calc.schedule().locator("thead th")
    expect(head).to_have_text(["#", "Date", "Payment", "Principal", "Interest", "Balance"])
    first = calc.row(1).locator("td")
    expect(first).to_have_text(
        [
            "1",
            _this_month(),
            "1,621.73 PLN",
            "1,089.06 PLN",
            "532.67 PLN",
            "78,910.94 PLN",
        ]
    )


def test_a_mortgage_over_thirty_years(page: Page, base_url: str) -> None:
    """Covers: KAL-CRD-003"""
    calc = CalculatorPage(page, base_url).open()
    calc.kind(EQUAL)
    calc.loan("500000", "6.5", "360")
    calc.calculate()

    expect(calc.figure("Monthly Payment")).to_contain_text("3,160.34 PLN")
    expect(calc.figure("Total Interest")).to_contain_text("637,722.28 PLN")
    expect(calc.figure("Total Cost")).to_contain_text("1,137,722.40 PLN")
    expect(calc.figure("Loan Term")).to_contain_text("30y")
    expect(calc.schedule()).to_be_visible()


def test_equal_then_decreasing_installments(page: Page, base_url: str) -> None:
    """Covers: KAL-CRD-004"""
    calc = CalculatorPage(page, base_url).open()
    calc.loan("100000", "8.0", "120")
    calc.kind(EQUAL)
    calc.calculate()

    expect(calc.figure("Monthly Payment")).to_contain_text("1,213.28 PLN")
    expect(calc.figure("Total Interest")).to_contain_text("45,593.04 PLN")

    calc.kind(DECREASING)
    calc.calculate()

    expect(calc.figure("First → Last Payment")).to_contain_text("1,500.00 PLN → 838.89 PLN")
    expect(calc.figure("Total Interest")).to_contain_text("40,333.34 PLN")
    expect(calc.figure("Total Cost")).to_contain_text("140,333.33 PLN")
    expect(calc.figure("Monthly Payment")).to_have_count(0)


def test_a_monthly_overpayment_shortens_the_mortgage(page: Page, base_url: str) -> None:
    """Covers: KAL-CRD-005"""
    calc = CalculatorPage(page, base_url).open()
    calc.kind(EQUAL)
    calc.loan("500000", "6.5", "360", extra="500")
    calc.calculate()

    expect(page.get_by_text("Overpayment Savings")).to_be_visible()
    expect(
        page.get_by_text("Save 225,191.78 PLN in interest · finish 9y 2m earlier", exact=True)
    ).to_be_visible()
    # The figures above the schedule stay those of the loan without the overpayment.
    expect(calc.figure("Total Interest")).to_contain_text("637,722.28 PLN")
    expect(calc.figure("Loan Term")).to_contain_text("30y")
    head = calc.schedule().locator("thead th")
    expect(head).to_have_text(["#", "Date", "Payment", "Principal", "Interest", "Extra", "Balance"])
    expect(calc.row(1).locator("td").nth(5)).to_have_text("500.00 PLN")
    expect(calc.row(1).locator("td").nth(6)).to_have_text("499,047.99 PLN")


def test_the_last_overpayment_is_only_what_is_left(page: Page, base_url: str) -> None:
    """Covers: KAL-CRD-006"""
    calc = CalculatorPage(page, base_url).open()
    calc.kind(DECREASING)
    calc.loan("12000", "6", "12", extra="5500")
    calc.calculate()

    expect(
        page.get_by_text("Save 302.50 PLN in interest · finish 10 months earlier", exact=True)
    ).to_be_visible()
    expect(calc.rows()).to_have_count(2)
    expect(calc.row(2).locator("td")).to_have_text(
        [
            "2",
            _next_month(),
            "1,027.50 PLN",
            "1,000.00 PLN",
            "27.50 PLN",
            "4,500.00 PLN",
            "0.00 PLN",
        ]
    )


def test_a_loan_without_an_amount_is_not_calculated(page: Page, base_url: str) -> None:
    """Covers: KAL-CRD-007"""
    calc = CalculatorPage(page, base_url).open()
    expect(calc.figure("Monthly Payment")).to_contain_text("2,097.64 PLN")
    calc.fill(AMOUNT, "")
    calc.calculate()

    expect(calc.field_error(AMOUNT)).to_have_text("Write a number, for example 1234.56.")
    expect(page.get_by_text("Enter valid loan parameters.")).to_be_visible()
    expect(calc.figure("Monthly Payment")).to_have_count(0)
    expect(calc.schedule()).to_have_count(0)


def test_a_loan_at_zero_percent(page: Page, base_url: str) -> None:
    """Covers: KAL-CRD-008"""
    calc = CalculatorPage(page, base_url).open()
    calc.kind(EQUAL)
    calc.loan("12000", "0", "12")
    calc.calculate()

    # The NiceGUI page refused a rate of 0, although its formula had a branch for it.
    expect(calc.figure("Monthly Payment")).to_contain_text("1,000.00 PLN")
    expect(calc.figure("Total Interest")).to_contain_text("0.00 PLN")
    expect(calc.figure("Total Cost")).to_contain_text("12,000.00 PLN")
    expect(calc.figure("Loan Term")).to_contain_text("1y")

    calc.fill(RATE, "50.5")
    calc.calculate()
    expect(calc.field_error(RATE)).to_have_text("Enter a rate from 0 to 50.")


def _next_month() -> str:
    today = datetime.date.today()
    month = datetime.date(today.year + today.month // 12, today.month % 12 + 1, 1)
    return month.strftime("%b %Y")
