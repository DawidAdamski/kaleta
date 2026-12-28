# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Budget Builder — lines, pulled rows and the Apply notices.

Page URL: /wizard/budget-builder

Covers: KAL-BBD-001, KAL-BBD-003, KAL-BBD-004, KAL-BBD-005, KAL-BBD-006, KAL-BBD-008

``BudgetBuilderPage`` holds every selector. The plan of the current year is the
family's, shared with other files: each test sets the one it needs and puts the
old one back.
"""

from __future__ import annotations

import datetime
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e.seed_helpers import (
    delete_category,
    delete_subscription,
    get_yearly_plan,
    list_budgets,
    put_yearly_plan,
    seed_budget,
    seed_category,
    seed_subscription,
)

YEAR = datetime.date.today().year
APPLIED = "Plan applied to monthly budgets."
EMPTY_PLAN = "Nothing to apply — add at least one fixed-with-category or variable line."
NO_CHANGE = "Budgets already match the plan — nothing to change."


def _plan(**lines: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "year": YEAR,
        "income_lines": [],
        "fixed_lines": [],
        "variable_lines": [],
        "reserves_lines": [],
        **lines,
    }


@pytest.fixture(autouse=True)
def plan_put_back(base_url: str) -> Iterator[None]:
    before = get_yearly_plan(YEAR)
    yield
    put_yearly_plan(before)


@pytest.fixture
def category(base_url: str) -> Iterator[int]:
    """An expense category of the test's own; its budget rows go with it."""
    category_id = seed_category("Paliwo BBD")
    yield category_id
    delete_category(category_id)


class BudgetBuilderPage:
    """The Budget Builder as a member uses it."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        page.goto(f"{base_url}/wizard/budget-builder")
        expect(self.apply_button).to_be_visible(timeout=20000)

    @property
    def apply_button(self) -> Locator:
        return self.page.get_by_role("button", name="Apply plan")

    @property
    def dialog(self) -> Locator:
        return self.page.get_by_role("dialog")

    def section(self, heading: str) -> Locator:
        return self.page.locator(".q-card").filter(has=self.page.get_by_text(heading, exact=True))

    def pulled_row(self, heading: str, label: str, source: str) -> Locator:
        """The innermost block that holds a pulled row's label and its source's name."""
        blocks = self.section(heading).locator("div").filter(has_text=label)
        return blocks.filter(has_text=source).last

    def notice(self, text: str) -> Locator:
        return self.page.locator(".q-notification").filter(has_text=text).first

    def add_line(self, heading: str) -> None:
        self.section(heading).get_by_role("button", name="Add line").click()

    def fill_last_line(self, heading: str, name: str, amount: str) -> None:
        section = self.section(heading)
        section.get_by_label("Name").last.fill(name)
        amount_field = section.get_by_label("Yearly amount").last
        amount_field.fill(amount)
        amount_field.press("Tab")

    def pick_last_category(self, heading: str, name: str) -> None:
        field = self.section(heading).get_by_label("Category").last
        field.click()
        field.press_sequentially(name)
        self.page.get_by_role("option", name=name, exact=True).click()

    def apply(self) -> None:
        self.apply_button.click()

    def confirm(self) -> None:
        self.dialog.get_by_role("button", name="Apply to budgets").click()

    def count_applies(self) -> list[str]:
        """The apply requests the page sends from now on."""
        sent: list[str] = []
        self.page.on(
            "request",
            lambda request: (
                sent.append(request.url) if "/yearly-plans/apply" in request.url else None
            ),
        )
        return sent


def test_a_pulled_subscription_shows_its_month_and_its_year(page: Page, base_url: str) -> None:
    """Covers: KAL-BBD-003"""
    subscription_id = seed_subscription("Domena BBD", 120.0, cadence_days=365)
    try:
        builder = BudgetBuilderPage(page, base_url)
        row = builder.pulled_row("Fixed expenses", "Domena BBD", "Subscription")
        expect(row).to_contain_text("10.00 / yearly")
        expect(row).to_contain_text("120.00")
    finally:
        delete_subscription(subscription_id)


def test_apply_says_when_there_is_nothing_to_apply(
    page: Page, base_url: str, category: int
) -> None:
    """Covers: KAL-BBD-004"""
    put_yearly_plan(_plan(income_lines=[{"name": "Pensja", "amount": "60000.00"}]))
    builder = BudgetBuilderPage(page, base_url)
    builder.apply()
    expect(builder.notice(EMPTY_PLAN)).to_be_visible(timeout=5000)
    expect(builder.dialog).to_have_count(0)

    line = {"name": "Paliwo", "amount": "1200.00", "category_id": category}
    put_yearly_plan(_plan(variable_lines=[line]))
    for month in range(1, 13):
        seed_budget(category, 100.0, month, YEAR)
    builder = BudgetBuilderPage(page, base_url)
    builder.apply()
    expect(builder.notice(NO_CHANGE)).to_be_visible(timeout=5000)
    expect(builder.dialog).to_have_count(0)


def test_a_typed_line_reaches_the_monthly_budgets(page: Page, base_url: str, category: int) -> None:
    """Covers: KAL-BBD-005"""
    put_yearly_plan(_plan())
    builder = BudgetBuilderPage(page, base_url)
    builder.add_line("Variable expenses")
    builder.pick_last_category("Variable expenses", "Paliwo BBD")
    builder.fill_last_line("Variable expenses", "  ", "1200")
    # KAL-BBD-006: the total follows the amount before anything is applied.
    expect(builder.section("Variable expenses")).to_contain_text("Total: 1,200.00")

    builder.apply()
    expect(builder.section("Variable expenses")).to_contain_text("This must not be blank.")
    expect(builder.dialog).to_have_count(0)
    builder.fill_last_line("Variable expenses", "Paliwo", "1200")
    builder.apply()
    expect(builder.dialog).to_contain_text("Review changes")
    expect(builder.dialog).to_contain_text("12 new · 0 updated · 0 unchanged")
    expect(builder.dialog).to_contain_text("Paliwo BBD · 01/")
    builder.confirm()
    expect(builder.notice(APPLIED)).to_be_visible(timeout=5000)

    january = [b for b in list_budgets(YEAR, 1) if b["category_id"] == category]
    assert [b["amount"] for b in january] == ["100.00"]
    stored = get_yearly_plan(YEAR)["variable_lines"]
    assert [(x["name"], Decimal(x["amount"]), x["category_id"]) for x in stored] == [
        ("Paliwo", Decimal("1200.00"), category)
    ]


def test_confirm_applies_the_plan_once_after_reopening_the_diff(
    page: Page, base_url: str, category: int
) -> None:
    """Covers: KAL-BBD-001

    The NiceGUI page once stacked a confirm handler per opening of the diff, so one
    click applied the plan as often as the diff had been opened. The guard is the
    number of apply requests one click sends, and a double click sends no second.
    """
    line = {"name": "Groceries", "amount": "1200.00", "category_id": category}
    put_yearly_plan(_plan(variable_lines=[line]))
    builder = BudgetBuilderPage(page, base_url)

    builder.apply()
    expect(builder.dialog).to_contain_text("Review changes")
    builder.dialog.get_by_role("button", name="Cancel").click()
    expect(builder.dialog).to_have_count(0)
    builder.apply()
    expect(builder.dialog).to_contain_text("Review changes")

    sent = builder.count_applies()
    builder.dialog.get_by_role("button", name="Apply to budgets").dblclick()
    expect(builder.notice(APPLIED)).to_be_visible(timeout=5000)
    page.wait_for_timeout(500)
    assert len(sent) == 1, f"expected one apply request from the confirm click, saw {len(sent)}"

    january = [b for b in list_budgets(YEAR, 1) if b["category_id"] == category]
    assert [b["amount"] for b in january] == ["100.00"]
