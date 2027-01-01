# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for the dashboard's activity cards, with the figures they show.

Covers: KAL-DSH-030, KAL-DSH-031

``ActivityCards`` holds every selector. They are the widget ids, roles and
visible text, so that the same tests read the NiceGUI page and the SPA's. The
figures are asserted without their currency: the old page writes "zł", the new
one the member's currency.

The suite shares one family, so every amount here is large enough to lead its
card whatever other files booked, and every row is deleted afterwards.
"""

from __future__ import annotations

import datetime
from collections.abc import Iterator

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e.seed_helpers import (
    delete_account,
    delete_budget,
    delete_category,
    delete_payee,
    delete_planned_transaction,
    delete_transaction,
    get_or_seed_payee,
    list_planned_transactions,
    list_transactions,
    seed_account,
    seed_budget,
    seed_category,
    seed_planned_transaction,
    seed_transaction,
)

DESKTOP = {"width": 1360, "height": 900}


class ActivityCards:
    """The dashboard's activity cards as a member reads them."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        page.set_viewport_size(DESKTOP)
        page.goto(f"{base_url}/")
        page.wait_for_function(
            """() => window.did_handshake === true
                || document.querySelector('[data-testid="spa-shell"]') !== null""",
            timeout=20000,
        )

    def is_spa(self) -> bool:
        return self.page.locator('[data-testid="spa-shell"]').count() > 0

    def card(self, widget_id: str) -> Locator:
        return self.page.locator(f'[data-widget-id="{widget_id}"]')

    def row(self, widget_id: str, name: str, figure: str) -> Locator:
        """The innermost box of a card that holds both *name* and *figure*: its row."""
        return (
            self.card(widget_id).locator("div").filter(has_text=name).filter(has_text=figure).last
        )


@pytest.fixture
def spending(base_url: str) -> Iterator[dict[str, int]]:
    """An account and a category to book on; both go after the test, with their rows."""
    ids = {
        "account_id": seed_account("Konto Pulpit DSHA E2E"),
        "category_id": seed_category("Wakacje DSHA E2E"),
        # Budgeted on its own, with only today's spend: on the 1st of a month the
        # spend of yesterday belongs to the month before.
        "budgeted_id": seed_category("Telewizory DSHA E2E"),
    }
    yield ids
    for tx in list_transactions(ids["account_id"]):
        delete_transaction(tx["id"])
    delete_category(ids["budgeted_id"])
    delete_category(ids["category_id"])
    delete_account(ids["account_id"])


def test_the_activity_cards_show_what_was_spent(
    page: Page, base_url: str, spending: dict[str, int]
) -> None:
    """Covers: KAL-DSH-031

    Top merchants counts the 30 days up to yesterday, so a payee paid today is
    not there yet. Budget variances shows the category past its plan with how far
    past and its spend against plan. Largest expenses lists the expense by its
    description, with its date and category under it.
    """
    today = datetime.date.today()
    account, category = spending["account_id"], spending["category_id"]
    budgeted = spending["budgeted_id"]
    yesterday_payee = get_or_seed_payee("Sklep Wczoraj DSHA E2E")
    today_payee = get_or_seed_payee("Sklep Dzisiaj DSHA E2E")
    seed_transaction(
        account,
        category,
        97531.24,
        date=today - datetime.timedelta(days=1),
        description="Zakupy wczoraj DSHA",
        payee_id=yesterday_payee,
    )
    seed_transaction(
        account, category, 96420.13, date=today, description="Zakupy dziś", payee_id=today_payee
    )
    budget_id = seed_budget(budgeted, 60000.00, today.month, today.year)
    seed_transaction(account, budgeted, 84000.00, date=today, description="Telewizor DSHA E2E")
    try:
        cards = ActivityCards(page, base_url)

        merchants = cards.card("top_merchants")
        expect(merchants.get_by_text("Top merchants", exact=True)).to_be_visible(timeout=20000)
        expect(cards.row("top_merchants", "Sklep Wczoraj DSHA E2E", "97,531.24")).to_be_visible(
            timeout=10000
        )
        expect(merchants.get_by_text("Sklep Dzisiaj DSHA E2E")).to_have_count(0)

        variance = cards.card("budget_variance_month")
        expect(variance.get_by_text("Budget variances", exact=True)).to_be_visible()
        # 84,000.00 of a 60,000.00 plan: +24,000.00, 140%.
        expect(variance).to_contain_text("Telewizory DSHA E2E", timeout=10000)
        expect(variance).to_contain_text("+24,000.00")
        expect(variance).to_contain_text("84,000.00")
        expect(variance).to_contain_text("60,000.00")
        expect(variance).to_contain_text("140%")

        largest = cards.card("largest_transactions")
        expect(largest.get_by_text("Largest Expenses", exact=True)).to_be_visible()
        biggest = cards.row("largest_transactions", "Zakupy wczoraj DSHA", "97,531.24")
        expect(biggest).to_be_visible(timeout=10000)
        expect(biggest).to_contain_text(
            f"{(today - datetime.timedelta(days=1)).isoformat()} · Wakacje DSHA E2E"
        )
    finally:
        delete_budget(budget_id)
        for tx in list_transactions(account):
            delete_transaction(tx["id"])
        delete_payee(yesterday_payee)
        delete_payee(today_payee)


def test_a_due_occurrence_is_posted_from_the_dashboard(
    page: Page, base_url: str, spending: dict[str, int]
) -> None:
    """Covers: KAL-DSH-030

    An occurrence due today carries a Post button; one later in the fortnight
    does not. Posting it books the transaction once, says so, and the row goes.
    """
    today = datetime.date.today()
    account, category = spending["account_id"], spending["category_id"]
    # The card shows six. Files that ran before on this worker leave plans due today
    # (each file runs on one worker, so none of them is still running): clear them.
    for plan in list_planned_transactions():
        delete_planned_transaction(plan["id"])
    due = seed_planned_transaction(
        "Czynsz DSHA E2E", 2345.67, account, frequency="once", category_id=category
    )
    later = seed_planned_transaction(
        "Ubezpieczenie DSHA E2E",
        321.00,
        account,
        frequency="once",
        category_id=category,
        start_date=today + datetime.timedelta(days=5),
    )
    try:
        cards = ActivityCards(page, base_url)
        upcoming = cards.card("upcoming_planned")
        expect(upcoming.get_by_text("Upcoming Planned", exact=True)).to_be_visible(timeout=20000)

        due_row = cards.row("upcoming_planned", "Czynsz DSHA E2E", "-2,345.67")
        expect(due_row).to_be_visible(timeout=10000)
        expect(due_row).to_contain_text(today.isoformat())
        later_row = cards.row("upcoming_planned", "Ubezpieczenie DSHA E2E", "-321.00")
        expect(later_row).to_be_visible()
        expect(later_row.get_by_role("button", name="Post")).to_have_count(0)

        due_row.get_by_role("button", name="Post").click()
        # The NiceGUI page reloads itself right after its toast, which then goes with
        # the page whenever the reload is quick; the SPA's card stays and so does the toast.
        if cards.is_spa():
            expect(page.get_by_text('Posted "Czynsz DSHA E2E".')).to_be_visible(timeout=10000)
        expect(upcoming.get_by_text("Czynsz DSHA E2E")).to_have_count(0, timeout=10000)
        expect(upcoming.get_by_text("Ubezpieczenie DSHA E2E")).to_be_visible()

        posted = [tx for tx in list_transactions(account) if tx["description"] == "Czynsz DSHA E2E"]
        assert len(posted) == 1, posted
        assert posted[0]["amount"] == "2345.67"
        assert posted[0]["date"] == today.isoformat()
    finally:
        for tx in list_transactions(account):
            delete_transaction(tx["id"])
        delete_planned_transaction(due)
        delete_planned_transaction(later)


def test_quick_actions_lead_to_their_pages(page: Page, base_url: str) -> None:
    """Covers: KAL-DSH-031

    The six shortcuts, in their order; one of them followed.
    """
    cards = ActivityCards(page, base_url)
    quick = cards.card("quick_actions")
    expect(quick.get_by_text("Quick Actions", exact=True)).to_be_visible(timeout=20000)
    labels = [
        "Add Transaction",
        "Open Forecast",
        "Reports Library",
        "Net Worth",
        "Budgets",
        "Import CSV",
    ]
    for label in labels:
        expect(quick.get_by_role("button", name=label)).to_be_visible()
    quick.get_by_role("button", name="Reports Library").click()
    page.wait_for_url("**/reports", timeout=10000)
