# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E: the Payment Calendar shows charges and planned items on their real days.

Plan ``payment-calendar-accuracy``. A monthly subscription stays on its day of
the month however long ago it was first seen; an imported salary clears the
planned one from the overdue strip; an overdue item can be linked to the
payment already in the ledger, or skipped and the skip undone.
"""

from __future__ import annotations

import datetime

from playwright.sync_api import Locator, Page, expect

from tests.e2e.seed_helpers import (
    delete_subscription,
    import_statement,
    seed_account,
    seed_category,
    seed_income_category,
    seed_planned_transaction,
    seed_subscription,
    seed_transaction,
)


def _last_month(day: int) -> datetime.date:
    """``day`` of last month: overdue, inside the strip's 30-day window."""
    first = datetime.date.today().replace(day=1)
    return (first - datetime.timedelta(days=1)).replace(day=day)


def _strip(page: Page) -> Locator:
    return page.locator(".k-overdue-strip")


def _strip_item(page: Page, name: str) -> Locator:
    return _strip(page).get_by_role("group", name=name)


def _menu_item(page: Page, text: str) -> Locator:
    return page.locator(".q-menu .q-item").filter(has_text=text)


def test_a_monthly_charge_sits_on_its_day_of_the_month(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-031"""
    today = datetime.date.today()
    eighth = today.replace(day=8)
    sub_id = seed_subscription(
        "Muzyka Dzien E2E", 21.99, 30, first_seen_at=datetime.date(today.year - 3, 1, 8)
    )
    try:
        page.goto(f"{base_url}/payment-calendar")
        page.locator(f'[data-day="{eighth.isoformat()}"]').click()
        panel = page.locator(".k-day-panel")
        expect(panel).to_contain_text("Muzyka Dzien E2E", timeout=10000)
        # 30-day steps from three years back would have put it days earlier.
        for drifted in range(1, 8):
            page.locator(f'[data-day="{today.replace(day=drifted).isoformat()}"]').click()
            expect(panel).not_to_contain_text("Muzyka Dzien E2E")
    finally:
        delete_subscription(sub_id)


def test_an_imported_salary_leaves_the_overdue_strip(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-032"""
    payday = _last_month(10)
    acc_id = seed_account("Konto Pensja Import E2E")
    seed_planned_transaction(
        name="Pensja Import E2E",
        amount=4000,
        account_id=acc_id,
        tx_type="income",
        frequency="once",
        start_date=payday,
    )
    page.goto(f"{base_url}/payment-calendar")
    expect(_strip(page)).to_contain_text("Pensja Import E2E", timeout=10000)

    # The bank paid it a day early and a little more than planned.
    import_statement(
        f"date,amount,description\n{payday - datetime.timedelta(days=1)},4120.00,PENSJA IMPORT\n",
        filename="pensja-import-e2e.csv",
        account_id=acc_id,
        expense_category_id=seed_category("Wydatki Pensja Import E2E"),
        income_category_id=seed_income_category("Wplywy Pensja Import E2E"),
    )

    page.reload()
    expect(page.locator(".k-cal-day").first).to_be_visible(timeout=10000)
    expect(page.get_by_text("Pensja Import E2E")).to_have_count(0)


def test_an_overdue_item_is_linked_to_its_payment(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-036"""
    due = _last_month(12)
    acc_id = seed_account("Konto Powiazanie E2E")
    cat_id = seed_category("Media Powiazanie E2E")
    seed_planned_transaction(
        name="Gaz Powiazanie E2E",
        amount=180,
        account_id=acc_id,
        frequency="once",
        start_date=due,
    )
    seed_transaction(
        acc_id, cat_id, 183.40, date=due + datetime.timedelta(days=1), description="PGNIG GAZ"
    )

    page.goto(f"{base_url}/payment-calendar")
    item = _strip_item(page, "Gaz Powiazanie E2E")
    item.get_by_role("button", name="More actions").click()
    _menu_item(page, "Link to existing…").click()
    dialog = page.locator(".q-dialog")
    candidate = dialog.locator("[data-link-candidate]").filter(has_text="PGNIG GAZ")
    expect(candidate).to_contain_text("183.40", timeout=10000)
    candidate.get_by_role("button", name="Link").click()

    expect(page.get_by_text('"Gaz Powiazanie E2E" is settled')).to_be_visible(timeout=10000)
    expect(_strip(page).get_by_text("Gaz Powiazanie E2E", exact=False)).to_have_count(0)


def test_an_overdue_item_is_skipped_and_the_skip_undone(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-034"""
    due = _last_month(14)
    acc_id = seed_account("Konto Pominiecie E2E")
    seed_planned_transaction(
        name="Fryzjer Pominiecie E2E",
        amount=90,
        account_id=acc_id,
        frequency="once",
        start_date=due,
    )

    page.goto(f"{base_url}/payment-calendar")
    _strip_item(page, "Fryzjer Pominiecie E2E").get_by_role("button", name="More actions").click()
    _menu_item(page, "Skip").click()
    expect(_strip(page).get_by_text("Fryzjer Pominiecie E2E", exact=False)).to_have_count(
        0, timeout=10000
    )

    # The skip is undone from the day it was skipped on.
    page.get_by_role("button", name="Previous month").click()
    page.locator(f'[data-day="{due.isoformat()}"]').click()
    panel = page.locator(".k-day-panel")
    expect(panel).to_contain_text("Skipped", timeout=10000)
    panel.locator(".k-day-item").filter(has_text="Fryzjer Pominiecie E2E").get_by_role(
        "button", name="Undo skip"
    ).click()
    expect(panel.get_by_role("button", name="Undo skip")).to_have_count(0, timeout=10000)
    page.get_by_role("button", name="Next month").click()
    expect(_strip(page)).to_contain_text("Fryzjer Pominiecie E2E", timeout=10000)


def test_a_plan_is_added_on_a_day_and_posted_from_it(page: Page, base_url: str) -> None:
    """Quick add plans something on the picked day; a due item posts from the day panel.

    The name is the API's to refuse, at its field; Enter saves.
    """
    today = datetime.date.today()
    seed_account("Konto Szybkie E2E")
    page.goto(f"{base_url}/payment-calendar")
    panel = page.locator(".k-day-panel")
    panel.get_by_role("button", name=f"Add for {today:%d.%m}").click()
    dialog = page.locator(".q-dialog")
    expect(dialog).to_contain_text(f"Start date: {today.isoformat()}")
    dialog.get_by_role("button", name="Save").click()
    expect(dialog.get_by_text("Give the plan a name.")).to_be_visible(timeout=10000)

    dialog.get_by_label("Name").fill("Kwiaciarnia Szybka E2E")
    dialog.get_by_label("Amount").fill("42,50")
    dialog.get_by_label("Name").press("Enter")
    expect(dialog).to_be_hidden(timeout=10000)

    item = panel.locator(".k-day-item").filter(has_text="Kwiaciarnia Szybka E2E")
    expect(item).to_contain_text("-42.50", timeout=10000)
    item.get_by_role("button", name="Post").click()
    expect(page.get_by_text('Posted "Kwiaciarnia Szybka E2E".')).to_be_visible(timeout=10000)
    expect(item).to_have_count(0)
