# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E: the annual review — the year in numbers, the carry, the commitments.

Page URL: /wizard/annual-review?year=…. ``ReviewPage`` holds every selector. The
year reviewed is the oldest one offered: the shared instance's other tests plan
the current year, and the review sums every category of the year it shows.

Covers: KAL-ANR-001, KAL-ANR-002, KAL-ANR-003, KAL-ANR-004
"""

from __future__ import annotations

import datetime
from decimal import Decimal

from playwright.sync_api import Locator, Page, expect

from tests.e2e import seed_helpers
from tests.e2e.seed_helpers import (
    API_BASE,
    seed_budget,
    seed_category,
    seed_subscription,
)

#: The oldest year the review offers, five before this one.
YEAR = datetime.date.today().year - 5
INSURANCE = "Insurance ANR E2E"
FOOD = "Food ANR E2E"
SUBSCRIPTION = "Gazeta ANR E2E"
KEPT = "Radio ANR E2E"
DROPPED = "Kino ANR E2E"


def _status(name: str) -> str:
    resp = seed_helpers._client.get(f"{API_BASE}/subscriptions/")
    resp.raise_for_status()
    [found] = [s for s in resp.json() if s["name"] == name]
    status: str = found["status"]
    return status


def _budgets_in(year: int, category_id: int) -> Decimal:
    # The module's client, as configured with the e2e token (not a copy bound earlier).
    resp = seed_helpers._client.get(f"{API_BASE}/budgets/", params={"year": year})
    resp.raise_for_status()
    return sum(
        # ``?year=`` alone does not filter (chores.md): the year is checked here.
        (
            Decimal(b["amount"])
            for b in resp.json()
            if b["category_id"] == category_id and b["year"] == year
        ),
        Decimal("0"),
    )


class ReviewPage:
    """The annual review as a member uses it."""

    def __init__(self, page: Page, base_url: str, year: int) -> None:
        self.page = page
        page.goto(f"{base_url}/wizard/annual-review?year={year}")
        expect(page.get_by_text(f"1 · {year} in numbers")).to_be_visible(timeout=10000)

    def summary(self, category_id: int) -> Locator:
        return self.page.get_by_test_id(f"anr-summary-{category_id}")

    def change(self, category_id: int, pct: str) -> None:
        field = self.page.get_by_test_id(f"anr-pct-{category_id}")
        field.fill(pct)
        field.blur()

    def next_amount(self, category_id: int) -> Locator:
        return self.page.get_by_test_id(f"anr-next-{category_id}")

    def carry(self, next_year: int) -> None:
        self.page.get_by_role("button", name=f"Carry into {next_year}").click()
        self.page.get_by_role("dialog").get_by_role("button", name="Apply to budgets").click()

    def drop(self, name: str, *, confirm: bool) -> None:
        self.commitment(name).get_by_role("button", name="Drop", exact=True).click()
        question = self.page.get_by_role("dialog")
        expect(question.get_by_text("Drop this commitment?")).to_be_visible(timeout=5000)
        if confirm:
            question.get_by_role("button", name="Drop").click()
        else:
            question.get_by_role("button", name="Cancel").click()
        expect(question).to_have_count(0, timeout=5000)

    def commitment(self, name: str) -> Locator:
        return self.page.locator('[data-testid^="anr-commitment-"]').filter(has_text=name)


def test_the_annual_review(page: Page, base_url: str) -> None:
    """Covers: KAL-ANR-001, KAL-ANR-002, KAL-ANR-003"""
    insurance = seed_category(INSURANCE)
    food = seed_category(FOOD)
    for month in range(1, 13):
        seed_budget(insurance, 100.0, month, YEAR)
        seed_budget(food, 500.0, month, YEAR)
    seed_subscription(SUBSCRIPTION, 30.0)

    review = ReviewPage(page, base_url, YEAR)
    # Step 1: the year in numbers.
    expect(review.summary(insurance)).to_contain_text("1,200.00", timeout=10000)
    expect(review.summary(food)).to_contain_text("6,000.00")

    # Step 2: raise Insurance by 10% and carry the year over.
    review.change(insurance, "10")
    expect(review.next_amount(insurance)).to_have_text("1,320.00", timeout=10000)
    review.carry(YEAR + 1)
    expect(page.get_by_text(f"The {YEAR + 1} budgets are set.")).to_be_visible(timeout=10000)
    assert _budgets_in(YEAR + 1, insurance) == Decimal("1320.00")
    assert _budgets_in(YEAR + 1, food) == Decimal("6000.00")

    # Step 3: each commitment asks keep / adjust / drop.
    row = review.commitment(SUBSCRIPTION)
    for action in ("Keep", "Adjust", "Drop"):
        expect(row.get_by_role("button", name=action, exact=True)).to_be_visible()
    review.drop(SUBSCRIPTION, confirm=True)
    expect(page.get_by_text(f"{SUBSCRIPTION} dropped.")).to_be_visible(timeout=10000)
    expect(row).to_have_count(0)


def test_drop_asks_first_and_keep_saves_nothing(page: Page, base_url: str) -> None:
    """Covers: KAL-ANR-004, KAL-ANR-003

    Drop cancelled once keeps the subscription; confirmed, it is cancelled. Keep
    only marks the row, and the page says so. An amount of 0 is refused at the field.
    """
    seed_subscription(KEPT, 15.0)
    seed_subscription(DROPPED, 25.0)
    review = ReviewPage(page, base_url, YEAR)
    expect(page.get_by_text("Keep only marks it on this page; nothing is saved.")).to_be_visible()

    kept = review.commitment(KEPT)
    kept.get_by_role("button", name="Keep", exact=True).click()
    expect(kept.get_by_text("Kept", exact=True)).to_be_visible()

    kept.get_by_role("button", name="Adjust", exact=True).click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("New amount").fill("0")
    dialog.get_by_label("New amount").press("Enter")
    expect(dialog.get_by_text("Enter more than 0.")).to_be_visible(timeout=5000)
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0, timeout=5000)

    review.drop(DROPPED, confirm=False)
    expect(review.commitment(DROPPED)).to_have_count(1)
    assert _status(DROPPED) == "active"
    review.drop(DROPPED, confirm=True)
    expect(review.commitment(DROPPED)).to_have_count(0, timeout=10000)
    assert _status(DROPPED) == "cancelled"
