# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Annual Budget Planning — editing the plan, year by year.

Covers: KAL-BUD-003, KAL-BUD-004, KAL-BUD-008, KAL-BUD-009, KAL-BUD-011

Page URL: /budgets?tab=plan. The years are the page's own selector: the year it
shows is the one planned, and earlier ticked years are reference rows under it.
"""

from __future__ import annotations

import datetime
import re
from decimal import Decimal

from playwright.sync_api import Page, expect

from tests.e2e.budgets_page import BudgetsPage
from tests.e2e.seed_helpers import list_budgets, seed_budget, seed_category


def _saved(year: int, month: int, category_id: int) -> list[Decimal]:
    return [
        Decimal(str(b["amount"]))
        for b in list_budgets(year, month)
        if b["category_id"] == category_id
    ]


def test_months_set_one_by_one_add_up_and_a_negative_amount_clears(
    page: Page, base_url: str
) -> None:
    """Covers: KAL-BUD-003, KAL-BUD-011

    Three months typed one by one make the year's total; a negative amount is
    taken as 0, and 0 removes the month's budget.
    """
    year = datetime.date.today().year
    category = "Wakacje Plan E2E"
    cat_id = seed_category(category)
    budgets = BudgetsPage(page, base_url)
    budgets.open("plan")
    expect(budgets.plan_row(category)).to_be_visible(timeout=10000)

    for month, amount in ((7, "3000"), (8, "2000"), (12, "1000")):
        budgets.set_cell(cat_id, month, amount)
    expect(budgets.plan_cell(cat_id, 7)).to_have_text("3 000")
    expect(budgets.plan_row(category)).to_contain_text("6 000")

    budgets.set_cell(cat_id, 12, "-100")
    expect(budgets.plan_cell(cat_id, 12)).to_have_text("—")
    expect(budgets.plan_row(category)).to_contain_text("5 000")
    assert _saved(year, 12, cat_id) == []
    assert _saved(year, 7, cat_id) == [Decimal("3000.00")]


def test_years_back_and_ahead_and_a_copy_into_the_chosen_month(page: Page, base_url: str) -> None:
    """Covers: KAL-BUD-004, KAL-BUD-008, KAL-BUD-009

    The page's year selector goes to last year, which shows its plan, and to a
    year ahead, which can be planned; copy-forward fills the chosen month from
    the one before it.
    """
    today = datetime.date.today()
    last_year, ahead = today.year - 1, today.year + 2
    food = "Jedzenie Lata E2E"
    food_id = seed_category(food)
    seed_budget(food_id, 450.0, 3, last_year)
    seed_budget(food_id, 800.0, 1, ahead)

    budgets = BudgetsPage(page, base_url)
    budgets.open("plan")
    expect(budgets.plan_row(food)).to_be_visible(timeout=10000)

    budgets.pick_year(last_year)
    expect(budgets.plan_cell(food_id, 3)).to_have_text("450", timeout=5000)
    expect(budgets.year_chip(last_year)).to_have_class(re.compile(r"k-year-chip--on"))

    # Two years ahead: January is planned, February not yet.
    budgets.pick_year(ahead)
    budgets.pick_month(2)
    expect(budgets.plan_cell(food_id, 1)).to_have_text("800", timeout=5000)
    expect(budgets.plan_cell(food_id, 2)).to_have_text("—")

    budgets.copy_forward().click()
    expect(page.get_by_text("categories copied forward").first).to_be_visible(timeout=5000)
    expect(budgets.plan_cell(food_id, 2)).to_have_text("800", timeout=5000)
    assert _saved(ahead, 2, food_id) == [Decimal("800.00")]

    # A month of the year ahead is entered like any other.
    budgets.set_cell(food_id, 5, "120")
    assert _saved(ahead, 5, food_id) == [Decimal("120.00")]
