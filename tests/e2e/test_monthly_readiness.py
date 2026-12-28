# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Monthly Readiness, at /wizard/monthly-readiness.

Covers: KAL-RDY-001, KAL-RDY-002, KAL-RDY-003, KAL-RDY-004, KAL-RDY-005,
KAL-RDY-006, KAL-RDY-007

The e2e family is shared by every test of a worker, so the figures other tests
leave behind (uncategorised rows, income, budgets) show up here too. What is
asserted is what this file seeds; the exact counts of each stage are pinned in
``tests/integration/test_monthly_readiness_api.py``, on a family of its own.
Every stage a test marks is marked undone again, and every budget the copy
writes is deleted.

``ReadinessPage`` holds every selector.
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Iterator

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e import seed_helpers as sh

PATH = "/wizard/monthly-readiness"
STAGES = (
    "Close last month",
    "Confirm income",
    "Allocate this month",
    "Acknowledge upcoming bills",
)


class ReadinessPage:
    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        self.base_url = base_url

    def open(self) -> None:
        self.page.goto(f"{self.base_url}{PATH}")
        expect(self.stage(STAGES[0])).to_be_visible(timeout=15000)

    def stage(self, title: str) -> Locator:
        """The card of one stage, found by its title."""
        return self.page.locator(".q-card").filter(has=self.page.get_by_text(title, exact=True))

    def button(self, title: str, name: str) -> Locator:
        return self.stage(title).get_by_role("button", name=name, exact=True)

    def is_done(self, title: str) -> Locator:
        """A done stage offers to be marked undone."""
        return self.button(title, "Mark undone")

    def badge(self) -> Locator:
        return self.page.get_by_text(re.compile(r"^\d / 4 stages done$"))

    def bill(self, name: str) -> Locator:
        row = self.page.locator(".row").filter(has=self.page.get_by_text(name, exact=True))
        return row.get_by_role("checkbox")

    def undo_all(self) -> None:
        """Put back what the test marked: the month is shared by the whole worker."""
        for title in STAGES:
            undo = self.is_done(title)
            if undo.count():
                undo.click()
                expect(undo).to_have_count(0, timeout=10000)


@pytest.fixture
def readiness(page: Page, base_url: str) -> Iterator[ReadinessPage]:
    screen = ReadinessPage(page, base_url)
    yield screen
    screen.open()
    screen.undo_all()


def _month_start(months_back: int) -> datetime.date:
    today = datetime.date.today()
    index = today.year * 12 + today.month - 1 - months_back
    return datetime.date(index // 12, index % 12 + 1, 1)


def test_the_wizard_opens_the_four_stages(page: Page, base_url: str) -> None:
    """Covers: KAL-RDY-001"""
    page.goto(f"{base_url}/wizard")
    page.locator("[data-step='next_month']").get_by_role("link", name="Open").click()

    expect(page).to_have_url(f"{base_url}{PATH}", timeout=10000)
    screen = ReadinessPage(page, base_url)
    for title in STAGES:
        expect(screen.stage(title)).to_be_visible(timeout=15000)


def test_closing_last_month(readiness: ReadinessPage, base_url: str) -> None:
    """Covers: KAL-RDY-002, KAL-RDY-003"""
    readiness.open()
    close = readiness.stage("Close last month")
    expect(close).to_contain_text(re.compile(r"\d+ transactions still need a category\."))

    readiness.button("Close last month", "Mark closed").click()
    expect(readiness.is_done("Close last month")).to_be_visible(timeout=10000)

    # KAL-RDY-003: the way to the rows that still need a category.
    account = sh.seed_account("Readiness RDY E2E")
    category = sh.seed_category("Readiness RDY E2E")
    day = _month_start(1)
    try:
        _uncategorise(
            sh.seed_transaction(account, category, 10.0, date=day, description="rdy uncategorised")
        )
        readiness.open()
        readiness.stage("Close last month").get_by_text("Review transactions").click()
        expect(readiness.page).to_have_url(re.compile(r"/transactions"), timeout=10000)
    finally:
        sh.delete_account(account)
        sh.delete_category(category)


def test_confirming_income(readiness: ReadinessPage) -> None:
    """Covers: KAL-RDY-004"""
    account = sh.seed_account("Income RDY E2E")
    category = sh.seed_income_category("Salary RDY E2E cat")
    planned = sh.seed_planned_transaction(
        "Salary RDY E2E",
        5000,
        account,
        tx_type="income",
        category_id=category,
        start_date=datetime.date.today().replace(day=1),
    )
    try:
        readiness.open()
        income = readiness.stage("Confirm income")
        row = income.get_by_text("Salary RDY E2E", exact=True)
        expect(row).to_be_visible()
        expect(income).to_contain_text("5,000.00")

        readiness.button("Confirm income", "Confirm income").click()
        expect(readiness.is_done("Confirm income")).to_be_visible(timeout=10000)
    finally:
        sh.delete_planned_transaction(planned)
        sh.delete_account(account)
        sh.delete_category(category)


def test_copying_budgets_forward(readiness: ReadinessPage) -> None:
    """Covers: KAL-RDY-005"""
    today = datetime.date.today()
    last = _month_start(1)
    food = sh.seed_category("Food RDY E2E")
    rent = sh.seed_category("Rent RDY E2E")
    before = {b["id"] for b in sh.list_budgets(today.year, today.month)}
    sh.seed_budget(food, 400, last.month, last.year)
    sh.seed_budget(rent, 2000, last.month, last.year)
    kept = sh.seed_budget(food, 450, today.month, today.year)
    try:
        readiness.open()
        allocate = readiness.stage("Allocate this month")
        expect(allocate).to_contain_text(re.compile(r"\d+ new, \d+ already set\."))

        readiness.button("Allocate this month", "Copy budgets forward").click()
        expect(readiness.is_done("Allocate this month")).to_be_visible(timeout=10000)

        now = {b["category_id"]: b for b in sh.list_budgets(today.year, today.month)}
        assert now[rent]["amount"] == "2000.00"
        assert now[food]["id"] == kept
        assert now[food]["amount"] == "450.00"
    finally:
        for budget in sh.list_budgets(today.year, today.month):
            if budget["id"] not in before:
                _delete_budget(budget["id"])
        for budget in sh.list_budgets(last.year, last.month):
            if budget["category_id"] in (food, rent):
                _delete_budget(budget["id"])
        sh.delete_category(food)
        sh.delete_category(rent)


def test_acknowledging_a_bill_is_kept(readiness: ReadinessPage) -> None:
    """Covers: KAL-RDY-006"""
    account = sh.seed_account("Bills RDY E2E")
    category = sh.seed_category("Rent RDY E2E bill")
    planned = sh.seed_planned_transaction(
        "Rent RDY E2E",
        2000,
        account,
        category_id=category,
        start_date=datetime.date.today().replace(day=1),
    )
    try:
        readiness.open()
        rent = readiness.bill("Rent RDY E2E")
        expect(rent).not_to_be_checked()
        rent.click()
        expect(rent).to_be_checked()

        readiness.open()
        expect(readiness.bill("Rent RDY E2E")).to_be_checked(timeout=10000)
    finally:
        sh.delete_planned_transaction(planned)
        sh.delete_account(account)
        sh.delete_category(category)


def test_four_stages_done_make_the_month_ready(readiness: ReadinessPage) -> None:
    """Covers: KAL-RDY-007"""
    readiness.open()
    for title, mark in zip(
        STAGES,
        ("Mark closed", "Confirm income", "Mark allocated", "Mark bills seen"),
        strict=True,
    ):
        readiness.button(title, mark).click()
        expect(readiness.is_done(title)).to_be_visible(timeout=10000)

    expect(readiness.page.get_by_text("You're ready for the month.")).to_be_visible()
    expect(readiness.badge()).to_have_text("4 / 4 stages done")


def _delete_budget(budget_id: int) -> None:
    response = sh._client.delete(f"{sh.API_BASE}/budgets/{budget_id}")
    response.raise_for_status()


def _uncategorise(transaction_id: int) -> None:
    """What an import leaves behind and the API refuses: an expense with no category."""
    from sqlalchemy import update

    from kaleta.db import AsyncSessionFactory
    from kaleta.models.transaction import Transaction

    async def _clear() -> None:
        async with AsyncSessionFactory() as session:
            await session.execute(
                update(Transaction).where(Transaction.id == transaction_id).values(category_id=None)
            )
            await session.commit()

    sh._run_async_worker(_clear)
