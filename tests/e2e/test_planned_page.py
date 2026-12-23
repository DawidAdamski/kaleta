# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Planned and Recurring Transactions — the list at /planned.

Maps scenarios from docs/bdd.md — Feature: Planned and Recurring Transactions.
The ledger's upcoming rows and the Payment Calendar are in test_planned_transactions.py.
"""

from __future__ import annotations

import datetime
import re

from playwright.sync_api import Page, expect

from tests.e2e.ledger import search_ledger
from tests.e2e.planned_page import PlannedPage
from tests.e2e.seed_helpers import (
    list_planned_transactions,
    seed_account,
    seed_category,
    seed_payee,
    seed_planned_transaction,
    seed_transaction,
)


def _plan(name: str) -> dict[str, object]:
    [plan] = [p for p in list_planned_transactions() if p["name"] == name]
    return plan


def test_create_monthly_recurring_expense(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-001"""
    seed_account("PKO Main Planned Monthly")
    seed_category("Subscriptions Planned E2E")

    planned = PlannedPage(page, base_url)
    planned.open_add()
    planned.fill(name="Netflix Monthly Test", amount="49", account="PKO Main Planned Monthly")
    # Monthly is what a new plan starts with.
    expect(planned.select("Frequency")).to_contain_text("Monthly")
    planned.save()

    row = planned.row("Netflix Monthly Test")
    expect(row).to_have_count(1, timeout=5000)
    expect(row).to_contain_text("Monthly")
    assert _plan("Netflix Monthly Test")["frequency"] == "monthly"


def test_create_weekly_recurring_expense(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-002"""
    seed_account("PKO Main Planned Weekly")

    planned = PlannedPage(page, base_url)
    planned.open_add()
    planned.fill(name="Weekly groceries Test", amount="300", account="PKO Main Planned Weekly")
    planned.choose("Frequency", "Weekly")
    planned.save()

    row = planned.row("Weekly groceries Test")
    expect(row).to_have_count(1, timeout=5000)
    expect(row).to_contain_text("Weekly")


def test_create_yearly_recurring_expense(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-003"""
    seed_account("PKO Main Planned Yearly")
    seed_category("Insurance")

    planned = PlannedPage(page, base_url)
    planned.open_add()
    planned.fill(name="Car insurance Test", amount="2400", account="PKO Main Planned Yearly")
    planned.choose("Frequency", "Yearly")
    planned.save()

    row = planned.row("Car insurance Test")
    expect(row).to_have_count(1, timeout=5000)
    expect(row).to_contain_text("Yearly")


def test_edit_planned_transaction_amount(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-009"""
    acc_id = seed_account("PKO Main Planned Edit")
    cat_id = seed_category("Subs Edit")
    seed_planned_transaction(
        name="Netflix Edit Test", amount=49, account_id=acc_id, category_id=cat_id
    )

    planned = PlannedPage(page, base_url)
    dialog = planned.open_edit("Netflix Edit Test")
    amount_field = dialog.get_by_label("Amount")
    amount_field.click(click_count=3)
    amount_field.fill("59")
    planned.save()

    expect(planned.row("Netflix Edit Test")).to_contain_text("-59.00", timeout=5000)
    assert _plan("Netflix Edit Test")["amount"] == "59.00"


def test_delete_planned_transaction(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-010"""
    acc_id = seed_account("PKO Main Planned Delete")
    seed_planned_transaction(name="Old subscription Delete Test", amount=10, account_id=acc_id)

    planned = PlannedPage(page, base_url)
    planned.delete("Old subscription Delete Test")

    expect(planned.row("Old subscription Delete Test")).to_have_count(0, timeout=5000)
    assert not [
        p for p in list_planned_transactions() if p["name"] == "Old subscription Delete Test"
    ]


def test_toggle_planned_transaction_inactive(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-007"""
    acc_id = seed_account("PKO Main Planned Toggle")
    seed_planned_transaction(
        name="Netflix Toggle Test", amount=49, account_id=acc_id, is_active=True
    )

    planned = PlannedPage(page, base_url)
    row = planned.row("Netflix Toggle Test")
    expect(row.get_by_text("check_circle")).to_have_count(1, timeout=5000)
    planned.press("Netflix Toggle Test", "Switch on or off")

    expect(row.get_by_text("pause_circle")).to_have_count(1, timeout=5000)
    assert _plan("Netflix Toggle Test")["is_active"] is False


def test_reactivate_paused_planned_transaction(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-008"""
    acc_id = seed_account("PKO Main Planned Reactivate")
    seed_planned_transaction(
        name="Netflix Reactivate Test", amount=49, account_id=acc_id, is_active=False
    )

    planned = PlannedPage(page, base_url)
    row = planned.row("Netflix Reactivate Test")
    expect(row.get_by_text("pause_circle")).to_have_count(1, timeout=5000)
    planned.press("Netflix Reactivate Test", "Switch on or off")

    expect(row.get_by_text("check_circle")).to_have_count(1, timeout=5000)
    assert _plan("Netflix Reactivate Test")["is_active"] is True


def test_create_recurring_transaction_with_end_date(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-005"""
    seed_account("PKO Main Planned EndDate")

    planned = PlannedPage(page, base_url)
    planned.open_add()
    planned.fill(name="Gym membership Test", amount="120", account="PKO Main Planned EndDate")
    planned.choose("Frequency", "Monthly")
    planned.dates(start="2025-01-31", end="2025-12-31")
    planned.save()

    expect(planned.cell("Gym membership Test", "End date")).to_have_text("2025-12-31")
    # It has ended, so there is nothing next.
    expect(planned.cell("Gym membership Test", "Next occurrence")).to_have_text("—")
    assert _plan("Gym membership Test")["end_date"] == "2025-12-31"


def test_an_income_that_ends_on_a_date(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-004"""
    seed_account("PKO Main Planned Contract")
    seed_category("Salary Planned Contract", cat_type="income")

    planned = PlannedPage(page, base_url)
    planned.open_add()
    planned.choose("Type", "Income")
    planned.fill(name="Freelance contract", amount="3000", account="PKO Main Planned Contract")
    planned.choose("Category", "Salary Planned Contract")
    planned.dates(start="2099-01-10", end="2099-06-10")
    planned.save()

    expect(planned.cell("Freelance contract", "Amount")).to_have_text("+3,000.00")
    expect(planned.cell("Freelance contract", "Next occurrence")).to_have_text("2099-01-10")
    expect(planned.cell("Freelance contract", "End date")).to_have_text("2099-06-10")


def test_a_recurring_transfer_between_accounts(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-006"""
    seed_account("PKO Main Planned Source")
    seed_account("mBank Savings Planned Target")

    planned = PlannedPage(page, base_url)
    planned.open_add()
    planned.choose("Type", "Transfer")
    planned.fill(name="Monthly savings transfer", amount="500", account="PKO Main Planned Source")
    planned.choose("To Account", "mBank Savings Planned Target")
    planned.save()

    expect(planned.cell("Monthly savings transfer", "Account")).to_have_text(
        "PKO Main Planned Source"
    )
    expect(planned.cell("Monthly savings transfer", "To Account")).to_have_text(
        "mBank Savings Planned Target"
    )


def test_a_plan_that_breaks_a_rule_says_so_at_the_field(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-005 — the end may not come before the start."""
    seed_account("PKO Main Planned Refused")

    planned = PlannedPage(page, base_url)
    planned.open_add()
    planned.fill(name="Backwards plan", amount="10", account="PKO Main Planned Refused")
    planned.dates(start="2099-05-01", end="2099-04-30")
    planned.save()

    expect(
        planned.dialog.get_by_text("The end date cannot be before the start date.")
    ).to_be_visible()
    planned.dialog.get_by_label("End date (optional)").fill("2099-05-31")
    planned.save()
    expect(planned.dialog).to_have_count(0, timeout=5000)
    expect(planned.row("Backwards plan")).to_have_count(1)


def test_post_due_from_planned_list(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-015"""
    start = datetime.date.today() - datetime.timedelta(days=5)
    acc_id = seed_account("PKO Main Planned PostDue")
    seed_planned_transaction(
        name="Netflix PostDue Test",
        amount=49,
        account_id=acc_id,
        frequency="once",
        is_active=True,
        start_date=start,
    )

    planned = PlannedPage(page, base_url)
    expect(planned.row("Netflix PostDue Test")).to_have_count(1, timeout=5000)
    planned.press("Netflix PostDue Test", "Post due")
    expect(
        page.get_by_text('Posted 1 due occurrence(s) for "Netflix PostDue Test".')
    ).to_be_visible(timeout=5000)

    # Searched for, not looked for on page one: the ledger pages by 50 rows,
    # and what other files seeded can push a 5-day-old row past the first.
    page.goto(f"{base_url}/transactions")
    search_ledger(page, "Netflix PostDue Test")
    expect(page.get_by_text("Netflix PostDue Test").first).to_be_visible(timeout=5000)


def test_amount_drift_is_flagged_and_plan_updated(page: Page, base_url: str) -> None:
    """Covers: KAL-REC-004

    Given a planned transaction "Netflix 49.99 monthly", a new matching
    payment at 54.99 is flagged on the planned page, and accepting the offer
    updates the plan to 54.99.
    """
    account_id = seed_account("REC004 Drift E2E")
    category_id = seed_category("REC004 Streaming E2E")
    payee_id = seed_payee("Netflix REC004 E2E")
    plan_id = seed_planned_transaction(
        "Netflix REC004 E2E",
        49.99,
        account_id,
        payee_id=payee_id,
        start_date=datetime.date.today() + datetime.timedelta(days=5),
    )
    seed_transaction(
        account_id,
        category_id,
        54.99,
        date=datetime.date.today(),
        description="Netflix REC004 E2E charge",
        payee_id=payee_id,
    )

    planned = PlannedPage(page, base_url)
    card = planned.drift_card
    expect(card.get_by_text("Netflix REC004 E2E", exact=True)).to_have_count(1, timeout=5000)
    expect(
        card.get_by_text(re.compile(r"^Planned 49\.99 · last paid 54\.99 on .* \(\+10\.0%\)$"))
    ).to_have_count(1)

    card.get_by_role("button", name="Update plan to 54.99").click()

    expect(page.get_by_text("Netflix REC004 E2E is now planned at 54.99.")).to_be_visible(
        timeout=5000
    )
    expect(card.get_by_text("Netflix REC004 E2E", exact=True)).to_have_count(0, timeout=5000)
    [plan] = [p for p in list_planned_transactions() if p["id"] == plan_id]
    assert plan["amount"] == "54.99"
