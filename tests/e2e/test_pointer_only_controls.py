# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E: what answers a click also answers the keyboard (plan pointer-only-controls).

Each test reaches its control with Tab alone, from the top of the page, and
works it with Enter or Space. A control that only a pointer can reach would
never be the focused element, however many times Tab is pressed.
"""

from __future__ import annotations

import calendar
import datetime
import re
import uuid

from playwright.sync_api import FilePayload, Locator, Page, expect

from tests.e2e.ledger import search_ledger
from tests.e2e.pages import on_import_page
from tests.e2e.seed_helpers import (
    delete_planned_transaction,
    delete_saved_report,
    seed_account,
    seed_payee,
    seed_planned_transaction,
    seed_saved_report,
    seed_subscription,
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


def _has_focus(target: Locator) -> None:
    expect(target).to_be_focused(timeout=5000)


def _shows_focus_ring(target: Locator) -> None:
    """The theme's ring for a control drawn as text, a card or a row."""
    expect(target).to_have_css("outline-style", "solid")
    expect(target).to_have_css("outline-width", "2px")


def test_the_payment_calendar_works_from_the_keyboard(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-008"""
    today = datetime.date.today()
    following = (today.replace(day=1) + datetime.timedelta(days=32)).replace(day=1)

    page.goto(f"{base_url}/payment-calendar")
    expect(page.get_by_text(f"{calendar.month_name[today.month]} {today.year}")).to_be_visible(
        timeout=10000
    )

    this_month = page.get_by_text(f"{calendar.month_name[today.month]} {today.year}")
    next_month = page.get_by_text(f"{calendar.month_name[following.month]} {following.year}")
    _tab_to(page, page.get_by_role("button", name="Next month"))
    page.keyboard.press("Enter")
    expect(next_month).to_be_visible(timeout=10000)
    _tab_to(page, page.get_by_role("button", name="Previous month"))
    page.keyboard.press("Enter")
    expect(this_month).to_be_visible(timeout=10000)
    _tab_to(page, page.get_by_role("button", name="Next month"))
    page.keyboard.press("Enter")
    expect(next_month).to_be_visible(timeout=10000)

    fourteenth = following.replace(day=14)
    day = page.locator(f'[data-day="{fourteenth.isoformat()}"]')
    _tab_to(page, day)
    _shows_focus_ring(day)
    page.keyboard.press("Space")
    panel = page.locator(".k-day-panel")
    expect(panel).to_contain_text(f"14 {calendar.month_name[following.month]}", timeout=10000)
    _has_focus(day)

    _tab_to(page, panel.get_by_role("button", name="Close"))
    page.keyboard.press("Enter")
    expect(panel).to_be_hidden(timeout=10000)
    # The close button went with the panel; the focus is back on the day.
    _has_focus(day)


def test_a_report_card_opens_from_the_keyboard(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-009"""
    page.goto(f"{base_url}/reports")
    card = page.get_by_role("link").filter(has_text="Income Statement")

    _tab_to(page, card)
    _shows_focus_ring(card)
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


def test_the_report_rail_works_from_the_keyboard(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-011"""
    seed_account("Konto Filtr Klawiatura E2E")
    report_id = seed_saved_report("Raport Klawiatura E2E", dimension="weekday")
    other_id = seed_saved_report("Raport Drugi Klawiatura E2E", dimension="month")
    try:
        page.goto(f"{base_url}/reports/builder")

        account = page.locator('[data-rail-row="dimension:account"]')
        _tab_to(page, account)
        _shows_focus_ring(account)
        page.keyboard.press("Enter")
        expect(account).to_have_class(re.compile(r"k-rail-row--on"), timeout=10000)
        # The rail is drawn again; the focus is back on the row it was on.
        _has_focus(account)

        month = page.locator('[data-rail-row="dimension:month"]')
        _tab_to(page, month)
        page.keyboard.press("Space")
        expect(month).to_have_class(re.compile(r"k-rail-row--on"), timeout=10000)
        _has_focus(month)

        saved = page.locator(f'[data-saved-report="{report_id}"]')
        _tab_to(page, saved)
        page.keyboard.press("Enter")
        expect(page.locator('[data-rail-row="dimension:weekday"]')).to_have_class(
            re.compile(r"k-rail-row--on"), timeout=10000
        )
        _has_focus(saved)

        # Its delete button goes with the row: the focus moves to a neighbour.
        _tab_to(page, saved.locator("xpath=..").get_by_role("button", name="Delete"))
        page.keyboard.press("Enter")
        expect(page.locator(f'[data-saved-report="{report_id}"]')).to_have_count(0, timeout=10000)
        # A neighbour: ours, or one another test saved beside it.
        expect(page.locator("[data-saved-report]:focus")).to_have_count(1, timeout=5000)

        # Once no saved report is left, the focus moves to the first field.
        other = page.locator(f'[data-saved-report="{other_id}"]')
        _tab_to(page, other.locator("xpath=..").get_by_role("button", name="Delete"))
        page.keyboard.press("Enter")
        expect(other).to_have_count(0, timeout=10000)
        if page.locator("[data-saved-report]").count() == 0:
            _has_focus(page.locator('[data-rail-row="dimension:category"]'))
        else:
            expect(page.locator("[data-saved-report]:focus")).to_have_count(1, timeout=5000)

        # A filter is set with the pointer (its chip is not a control yet,
        # chores.md); the keyboard clears it.
        page.get_by_text("Filter by Accounts", exact=True).click()
        page.locator(".q-menu .q-item").filter(has_text="Konto Filtr Klawiatura E2E").click()
        page.keyboard.press("Escape")
        clear = page.get_by_role("button", name="Clear this filter")
        _tab_to(page, clear)
        page.keyboard.press("Enter")
        expect(page.get_by_text("Filter by Accounts", exact=True)).to_be_visible(timeout=10000)
        expect(clear).to_have_count(0)
    finally:
        delete_saved_report(report_id)
        delete_saved_report(other_id)


def test_a_payee_pattern_opens_its_editor_from_the_keyboard(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-012"""
    seed_payee("Kiosk Klawiatura E2E")
    page.goto(f"{base_url}/payees")
    row = page.locator(".q-table tbody tr").filter(has_text="Kiosk Klawiatura E2E").first
    expect(row).to_be_visible(timeout=10000)
    row.locator("[data-identities-toggle]").click()
    pattern = page.locator("[data-identity-panel] [data-identity-pattern]").filter(
        has_text="Kiosk Klawiatura E2E"
    )

    _tab_to(page, pattern)
    page.keyboard.press("Enter")

    editor = page.locator(".q-popup-edit input")
    expect(editor).to_have_value("Kiosk Klawiatura E2E", timeout=10000)
    page.keyboard.press("Escape")


def _statement(name: str) -> FilePayload:
    tag = uuid.uuid4().hex[:8]
    body = f"date,amount,description\n2024-02-03,-12.34,Klawiatura {tag}\n"
    return FilePayload(name=name, mimeType="text/csv", buffer=body.encode())


def test_a_queued_file_is_chosen_from_the_keyboard(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-013"""
    page.goto(f"{base_url}/import")
    on_import_page(page)
    page.locator('input[type="file"]').set_input_files(
        [_statement("klawiatura-a.csv"), _statement("klawiatura-b.csv")]
    )
    expect(page.locator("[data-queue-row]")).to_have_count(2, timeout=10000)
    # An upload moves the wizard on to the mapping; the queue is on step 2.
    page.locator('[data-step="2"]').click()
    expect(page.locator('[data-step-panel="2"]')).to_be_visible(timeout=10000)
    first = page.locator('[data-queue-row="klawiatura-a.csv"]')
    second = page.locator('[data-queue-row="klawiatura-b.csv"]')
    # Whichever file is not chosen yet is the one to choose.
    target = second if "border-primary" in (first.get_attribute("class") or "") else first
    expect(target).not_to_have_class(re.compile(r"border-primary"))

    _tab_to(page, target.get_by_role("button", name=re.compile(r"klawiatura-.\.csv")))
    page.keyboard.press("Enter")

    expect(target).to_have_class(re.compile(r"border-primary"), timeout=10000)
    # The queue is drawn again; the focus is back on the name it was on.
    _has_focus(target.get_by_role("button", name=re.compile(r"klawiatura-.\.csv")))


def test_a_long_subscription_note_expands_from_the_keyboard(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-014"""
    seed_subscription(
        "Muzyka Klawiatura E2E",
        24.99,
        notes="Plan rodzinny\nOdnowienie w marcu",
    )
    page.goto(f"{base_url}/wizard/subscriptions")
    note = page.locator("button[aria-expanded]").filter(has_text="Plan rodzinny")

    _tab_to(page, note)
    page.keyboard.press("Enter")

    expect(note).to_have_attribute("aria-expanded", "true", timeout=10000)
    expect(note).to_contain_text("Odnowienie w marcu")
    _has_focus(note)
    page.keyboard.press("Enter")
    expect(note).to_have_attribute("aria-expanded", "false", timeout=10000)


def test_the_wizard_setup_section_opens_from_the_keyboard(page: Page, base_url: str) -> None:
    """Covers: KAL-UIX-015"""
    page.goto(f"{base_url}/wizard")
    header = page.locator('[data-section="setup"]')
    expect(header).to_be_visible(timeout=10000)
    before = header.get_attribute("aria-expanded")
    after = "false" if before == "true" else "true"

    _tab_to(page, header)
    page.keyboard.press("Enter")
    try:
        expect(header).to_have_attribute("aria-expanded", after, timeout=10000)
        _has_focus(header)
    finally:
        # The choice is stored for the login every test shares: put it back.
        page.keyboard.press("Enter")
        expect(header).to_have_attribute("aria-expanded", before or "", timeout=10000)
