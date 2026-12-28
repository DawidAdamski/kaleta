# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E: an irregular-expenses fund's items and the monthly transfer that feeds it.

Page URL: /wizard/safety-funds/{fund_id}, reached from the fund's card.

Covers: KAL-IRR-001, KAL-IRR-002, KAL-IRR-003, KAL-IRR-004, KAL-IRR-005, KAL-IRR-007, KAL-IRR-011,
KAL-IRR-012, KAL-IRR-013
"""

from __future__ import annotations

import datetime
import re
from decimal import Decimal

from playwright.sync_api import Locator, Page, expect

from tests.e2e.seed_helpers import (
    archive_reserve_fund,
    delete_irregular_items_named,
    delete_reserve_fund,
    delete_subscription,
    primary_irregular_fund_id,
    seed_account,
    seed_category,
    seed_irregular_item,
    seed_reserve_fund,
    seed_subscription,
    update_account,
)

FUND = "Wydatki nieregularne IRR E2E"
FUND_ACCOUNT = "Konto funduszu IRR E2E"
SOURCE = "Konto główne IRR E2E"
PAID_ON = "2024-01-15"


def _add_item(page: Page, name: str, yearly: str) -> None:
    page.get_by_role("button", name="Add item").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Item", exact=True).fill(name)
    yearly_field = dialog.get_by_label("Yearly amount", exact=True)
    yearly_field.fill(yearly)
    yearly_field.blur()
    dialog.get_by_role("button", name="Save").click()
    expect(page.get_by_text("Item saved.")).to_be_visible(timeout=5000)


def test_the_fund_plans_its_items_and_the_monthly_transfer(page: Page, base_url: str) -> None:
    """Covers: KAL-IRR-001, KAL-IRR-002, KAL-IRR-003"""
    backing = seed_account(FUND_ACCOUNT)
    seed_account(SOURCE)
    seed_reserve_fund(FUND, 0.0, backing, kind="irregular", emergency_multiplier=None)

    page.goto(f"{base_url}/wizard/safety-funds")
    card = page.locator(".q-card").filter(has_text=FUND)
    card.get_by_role("button", name="Items").click()
    expect(page).to_have_url(re.compile(r"/wizard/safety-funds/\d+$"), timeout=10000)
    expect(page.get_by_text("Yearly costs", exact=True)).to_be_visible(timeout=10000)

    _add_item(page, "Car insurance", "1200")
    row = page.locator('[data-testid^="irregular-item-"]').filter(has_text="Car insurance")
    expect(row.get_by_test_id("irregular-item-monthly")).to_have_text("120.00")

    _add_item(page, "Property tax", "600")
    expect(page.get_by_test_id("irregular-monthly-total")).to_have_text("180.00")

    expect(
        page.get_by_text(f"Set aside 180.00 every month: a monthly transfer into {FUND_ACCOUNT}.")
    ).to_be_visible()
    page.locator(".q-select").filter(has_text="From account").click()
    page.locator(".q-menu").get_by_text(SOURCE, exact=True).click()
    page.get_by_role("button", name="Create the monthly transfer").click()
    expect(page.get_by_text("Monthly transfer of 180.00 planned.")).to_be_visible(timeout=5000)

    page.goto(f"{base_url}/planned")
    expect(page.get_by_text(FUND, exact=True).first).to_be_visible(timeout=10000)


def _fund_page(page: Page, base_url: str, fund: str, account: str, balance: str) -> None:
    backing = seed_account(account)
    update_account(backing, balance=balance)
    # No target: a fund below one is a dashboard warning, and this shared
    # instance's wizard widget has other tests' warnings to rank.
    seed_reserve_fund(fund, 0.0, backing, kind="irregular", emergency_multiplier=None)
    page.goto(f"{base_url}/wizard/safety-funds")
    page.locator(".q-card").filter(has_text=fund).get_by_role("button", name="Items").click()
    expect(page.get_by_test_id("irregular-balance")).to_have_text(
        f"{float(balance):,.2f}", timeout=10000
    )


def _pick(page: Page, scope: Locator, label: str, option: str, *, typed: bool = False) -> None:
    select = scope.locator(".q-select").filter(has_text=label)
    select.click()
    if typed:
        # The shared instance holds every test's categories: filter, do not scroll.
        select.locator("input").fill(option)
    page.locator(".q-menu").get_by_text(option, exact=True).click()


def _record_payment(page: Page, amount: str, *, item: str | None = None, **fields: str) -> None:
    page.get_by_role("button", name="Record a payment").click()
    dialog = page.get_by_role("dialog")
    if item is not None:
        _pick(page, dialog, "Paid for", item)
    dialog.get_by_label("Amount", exact=True).fill(amount)
    # Long ago, so these rows sit below every other test's recent ones.
    dialog.get_by_label("Date", exact=True).fill(PAID_ON)
    if "description" in fields:
        dialog.get_by_label("Description", exact=True).fill(fields["description"])
    if "category" in fields:
        _pick(page, dialog, "Category", fields["category"], typed=True)
    dialog.get_by_role("button", name="Record").click()
    expect(page.get_by_text("Payment recorded.")).to_be_visible(timeout=5000)


def test_paying_an_item_from_the_fund(page: Page, base_url: str) -> None:
    """Covers: KAL-IRR-004"""
    seed_category("Ubezpieczenia IRR4 E2E", cat_type="expense")
    _fund_page(page, base_url, "Fundusz IRR4 E2E", "Konto IRR4 E2E", "1500.00")
    page.get_by_role("button", name="Add item").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Item", exact=True).fill("Car insurance")
    dialog.get_by_label("Yearly amount", exact=True).fill("1200")
    _pick(page, dialog, "Category for its payments", "Ubezpieczenia IRR4 E2E", typed=True)
    dialog.get_by_role("button", name="Save").click()
    expect(page.get_by_text("Item saved.")).to_be_visible(timeout=5000)

    _record_payment(page, "1250", item="Car insurance")

    expect(page.get_by_test_id("irregular-balance")).to_have_text("250.00", timeout=10000)
    entry = page.locator('[data-testid^="irregular-entry-"]').filter(has_text="-1,250.00")
    # Quasar puts the data-testid on the select's inner focus input, which holds
    # no text; the option shown is the text of the select.
    paid_for = entry.locator(".q-select").filter(has=page.get_by_test_id("irregular-paid-for"))
    expect(paid_for).to_contain_text("Car insurance")
    expect(entry.get_by_test_id("irregular-unplanned")).to_have_count(0)


def test_an_unplanned_cost_paid_from_the_fund(page: Page, base_url: str) -> None:
    """Covers: KAL-IRR-005"""
    seed_category("Ogrzewanie IRR5 E2E", cat_type="expense")
    _fund_page(page, base_url, "Fundusz IRR5 E2E", "Konto IRR5 E2E", "800.00")

    _record_payment(page, "300", description="heating underpayment", category="Ogrzewanie IRR5 E2E")

    expect(page.get_by_test_id("irregular-balance")).to_have_text("500.00", timeout=10000)
    entry = page.locator('[data-testid^="irregular-entry-"]').filter(
        has_text="heating underpayment"
    )
    expect(entry.get_by_test_id("irregular-unplanned")).to_have_text("Unplanned")


def test_the_items_group_and_a_collapsed_group_stays_collapsed(page: Page, base_url: str) -> None:
    """Covers: KAL-IRR-007"""
    backing = seed_account("Konto funduszu GRP E2E")
    fund_id = seed_reserve_fund(
        "Wydatki nieregularne GRP E2E", 0.0, backing, kind="irregular", emergency_multiplier=None
    )
    insurance = seed_category("Ubezpieczenia GRP E2E")
    car = seed_category("Auto GRP E2E", parent_id=insurance)
    seed_irregular_item(fund_id, "OC auta GRP", "1500.00", category_id=car, due_month=3)
    seed_irregular_item(fund_id, "Dentysta GRP", "600.00")

    page.goto(f"{base_url}/wizard/safety-funds/{fund_id}")
    insured = page.get_by_test_id(f"irregular-group-category-{insurance}")
    other = page.get_by_test_id("irregular-group-other")
    expect(insured).to_contain_text("Ubezpieczenia GRP E2E", timeout=10000)
    expect(other).to_contain_text("Other")
    car_row = page.locator('[data-testid^="irregular-item-"]').filter(has_text="OC auta GRP")
    expect(car_row).to_be_visible()

    insured.get_by_role("button", name="Ubezpieczenia GRP E2E").click()
    expect(car_row).to_be_hidden()
    expect(
        page.locator('[data-testid^="irregular-item-"]').filter(has_text="Dentysta GRP")
    ).to_be_visible()

    page.reload()
    expect(page.get_by_test_id("irregular-group-other")).to_be_visible(timeout=10000)
    expect(
        page.locator('[data-testid^="irregular-item-"]').filter(has_text="Dentysta GRP")
    ).to_be_visible()
    expect(
        page.locator('[data-testid^="irregular-item-"]').filter(has_text="OC auta GRP")
    ).to_be_hidden()


def test_accepting_a_suggestion_adds_it_to_the_fund(page: Page, base_url: str) -> None:
    """A yearly subscription of 300.00 becomes an item; the monthly total rises by 30.00.

    Covers: KAL-IRR-011
    """
    backing = seed_account("Konto funduszu SUG E2E")
    own_fund = seed_reserve_fund(
        "Wydatki nieregularne SUG E2E", 0.0, backing, kind="irregular", emergency_multiplier=None
    )
    sub_id = seed_subscription(
        "Kopia w chmurze SUG E2E",
        300.0,
        365,
        next_expected_at=datetime.date.today() + datetime.timedelta(days=60),
    )
    primary = primary_irregular_fund_id()
    assert primary is not None
    try:
        page.goto(f"{base_url}/wizard/safety-funds/{primary}")
        row = page.get_by_test_id(f"irregular-suggestion-subscription-{sub_id}")
        expect(row).to_contain_text("Kopia w chmurze SUG E2E", timeout=10000)
        total = page.get_by_test_id("irregular-monthly-total")
        before = Decimal(total.inner_text().replace(",", "")) if total.count() else Decimal("0.00")

        row.get_by_test_id("irregular-suggestion-accept").click()
        dialog = page.get_by_role("dialog")
        expect(dialog.get_by_label("Item", exact=True)).to_have_value("Kopia w chmurze SUG E2E")
        dialog.get_by_role("button", name="Save").click()
        expect(page.get_by_text("Item saved.")).to_be_visible(timeout=5000)

        item = page.locator('[data-testid^="irregular-item-"]').filter(
            has_text="Kopia w chmurze SUG E2E"
        )
        expect(item.get_by_test_id("irregular-item-monthly")).to_have_text("30.00")
        expect(page.get_by_test_id("irregular-group-other")).to_contain_text(
            "Kopia w chmurze SUG E2E"
        )
        expect(page.get_by_test_id(f"irregular-suggestion-subscription-{sub_id}")).to_have_count(0)
        expect(total).to_have_text(f"{before + Decimal('30.00'):,.2f}")
    finally:
        # The primary fund may be another test's: take the item back out of it.
        delete_irregular_items_named(primary, "Kopia w chmurze SUG E2E")
        delete_subscription(sub_id)
        delete_reserve_fund(own_fund)


def test_deleting_an_item_asks_first(page: Page, base_url: str) -> None:
    """Covers: KAL-IRR-013"""
    backing = seed_account("Konto funduszu DEL E2E")
    fund_id = seed_reserve_fund(
        "Wydatki nieregularne DEL E2E", 0.0, backing, kind="irregular", emergency_multiplier=None
    )
    seed_irregular_item(fund_id, "Przegląd auta DEL", "400.00")
    try:
        page.goto(f"{base_url}/wizard/safety-funds/{fund_id}")
        row = page.locator('[data-testid^="irregular-item-"]').filter(has_text="Przegląd auta DEL")
        row.get_by_role("button", name="Delete").click()
        question = page.get_by_role("dialog")
        expect(question).to_contain_text('Delete "Przegląd auta DEL"?', timeout=5000)
        question.get_by_role("button", name="Cancel").click()
        expect(question).to_be_hidden()
        expect(row).to_be_visible()

        row.get_by_role("button", name="Delete").click()
        page.get_by_role("dialog").get_by_role("button", name="Delete").click()
        expect(page.get_by_text("Item deleted.")).to_be_visible(timeout=5000)
        expect(row).to_have_count(0)
    finally:
        delete_reserve_fund(fund_id)


def test_an_archived_fund_opens_read_only(page: Page, base_url: str) -> None:
    """Covers: KAL-IRR-012"""
    backing = seed_account("Konto funduszu ARC E2E")
    update_account(backing, balance="300.00")
    fund_id = seed_reserve_fund(
        "Wydatki nieregularne ARC E2E", 0.0, backing, kind="irregular", emergency_multiplier=None
    )
    seed_irregular_item(fund_id, "Dentysta ARC", "600.00")
    archive_reserve_fund(fund_id)
    try:
        page.goto(f"{base_url}/wizard/safety-funds/{fund_id}")
        expect(page.get_by_role("status")).to_contain_text("archived", timeout=10000)
        expect(page.get_by_test_id("irregular-balance")).to_have_text("300.00")
        row = page.locator('[data-testid^="irregular-item-"]').filter(has_text="Dentysta ARC")
        expect(row.get_by_test_id("irregular-item-monthly")).to_have_text("60.00")
        expect(row.get_by_role("button")).to_have_count(0)
        expect(page.get_by_role("button", name="Add item")).to_have_count(0)
        expect(page.get_by_role("button", name="Record a payment")).to_have_count(0)
        expect(page.get_by_role("button", name="Create the monthly transfer")).to_have_count(0)
    finally:
        delete_reserve_fund(fund_id)
