# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E: what answers a click also answers the keyboard (plan pointer-only-controls).

Each test reaches its control with Tab alone, from the top of the page, and
works it with Enter or Space. A control that only a pointer can reach would
never be the focused element, however many times Tab is pressed.
"""

from __future__ import annotations

import calendar
import datetime

from playwright.sync_api import Locator, Page, expect

from tests.e2e.ledger import search_ledger
from tests.e2e.seed_helpers import (
    delete_planned_transaction,
    seed_account,
    seed_planned_transaction,
)

#: More than any page here has tab stops before the control under test.
_TAB_LIMIT = 400


def _tab_to(page: Page, target: Locator) -> None:
    """Press Tab from the top of the page until ``target`` has the focus."""
    expect(target).to_be_visible(timeout=10000)
    page.evaluate("() => document.activeElement && document.activeElement.blur()")
    for _ in range(_TAB_LIMIT):
        page.keyboard.press("Tab")
        if target.evaluate("el => el === document.activeElement"):
            return
    raise AssertionError(f"Tab never reached {target} in {_TAB_LIMIT} presses")


def test_the_payment_calendar_works_from_the_keyboard(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-008"""
    today = datetime.date.today()
    following = (today.replace(day=1) + datetime.timedelta(days=32)).replace(day=1)

    page.goto(f"{base_url}/payment-calendar")
    expect(page.get_by_text(f"{calendar.month_name[today.month]} {today.year}")).to_be_visible(
        timeout=10000
    )

    _tab_to(page, page.get_by_role("button", name="Next month"))
    page.keyboard.press("Enter")
    expect(
        page.get_by_text(f"{calendar.month_name[following.month]} {following.year}")
    ).to_be_visible(timeout=10000)

    fourteenth = following.replace(day=14)
    day = page.locator(f'[data-day="{fourteenth.isoformat()}"]')
    _tab_to(page, day)
    page.keyboard.press("Space")
    expect(page.locator(".k-day-panel")).to_contain_text(
        f"14 {calendar.month_name[following.month]}", timeout=10000
    )


def test_a_report_card_opens_from_the_keyboard(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-009"""
    page.goto(f"{base_url}/reports")
    card = page.get_by_role("link").filter(has_text="Income Statement")

    _tab_to(page, card)
    page.keyboard.press("Enter")

    expect(page).to_have_url(f"{base_url}/reports/income-statement", timeout=10000)


def test_a_planned_row_opens_its_plan_from_the_keyboard(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-010"""
    account_id = seed_account("Konto Klawiatura E2E")
    planned_id = seed_planned_transaction(
        name="Abonament Klawiatura E2E",
        amount=59,
        account_id=account_id,
        frequency="monthly",
        is_active=True,
        start_date=datetime.date.today() + datetime.timedelta(days=3),
    )
    try:
        page.goto(f"{base_url}/transactions")
        search_ledger(page, "Abonament Klawiatura E2E")
        row = page.locator(".q-table tbody tr").filter(has_text="Abonament Klawiatura E2E")

        _tab_to(page, row.get_by_role("button", name="Open the plan"))
        page.keyboard.press("Enter")

        dialog = page.locator(".q-dialog")
        expect(dialog.get_by_text("Abonament Klawiatura E2E")).to_be_visible(timeout=10000)
    finally:
        delete_planned_transaction(planned_id)
