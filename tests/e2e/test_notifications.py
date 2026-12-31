# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Reminders — the header bell and the Notifications tab.

The bell lists every reminder in the family, so each test empties them before
and in a ``finally`` (rerun-safe on the shared database).
"""

from __future__ import annotations

import re

from playwright.sync_api import Page, expect

from tests.e2e.seed_helpers import (
    clear_notifications,
    delete_personal_loan,
    reminders_enabled,
    seed_loan_reminder,
)


def test_the_bell_shows_the_reminder_and_leads_to_its_page(page: Page, base_url: str) -> None:
    """Covers: KAL-NTF-002

    A "loan due soon" reminder shows as 1 on the bell; the drawer lists
    "A loan you gave is due soon"; "Open" lands on /wizard/personal-loans and
    the count goes away.
    """
    clear_notifications()
    loan_id, reminder_id = seed_loan_reminder("Anna Nowak", 500.0)
    try:
        page.goto(f"{base_url}/")
        badge = page.get_by_test_id("notification-badge")
        expect(badge).to_have_text("1", timeout=10000)

        page.get_by_test_id("notification-bell").click()
        drawer = page.get_by_test_id("notification-list")
        expect(drawer).to_contain_text("A loan you gave is due soon")
        expect(drawer).not_to_contain_text("Anna Nowak")

        page.get_by_test_id(f"notification-open-{reminder_id}").click()
        expect(page).to_have_url(re.compile(r"/wizard/personal-loans$"), timeout=10000)
        expect(page.get_by_test_id("notification-badge")).to_be_hidden(timeout=10000)
    finally:
        clear_notifications()
        delete_personal_loan(loan_id)


def test_reminders_are_turned_on_in_settings(page: Page, base_url: str) -> None:
    """Covers: KAL-NTF-012

    The old address leads to the SPA's tab; the family's card saves on its own.
    """
    clear_notifications()
    try:
        page.goto(f"{base_url}/settings?tab=notifications")
        expect(page).to_have_url(re.compile(r"/settings/notifications$"), timeout=10000)
        family = page.get_by_role("region", name="Reminders for the whole household")
        family.get_by_role("switch", name="Turn reminders on").click()
        family.get_by_role("button", name="Save").click()

        expect(page.get_by_text("Notification settings saved")).to_be_visible(timeout=10000)
        assert reminders_enabled()
    finally:
        clear_notifications()


def test_one_end_of_the_quiet_hours_is_refused_at_its_field(page: Page, base_url: str) -> None:
    """Covers: KAL-NTF-020 — nothing is saved, and the member sees why."""
    page.goto(f"{base_url}/settings/notifications")
    member = page.get_by_role("region", name="How you receive them")
    member.get_by_label("From").fill("22:00")
    member.get_by_role("button", name="Save").click()

    expect(member.get_by_text("Set both ends of the quiet hours, or neither.")).to_be_visible(
        timeout=10000
    )


def test_a_schedule_out_of_range_is_refused_at_its_field(page: Page, base_url: str) -> None:
    """Covers: KAL-NTF-012 — the API judges the number, not the browser."""
    clear_notifications()
    page.goto(f"{base_url}/settings/notifications")
    family = page.get_by_role("region", name="Reminders for the whole household")
    family.get_by_label("Hour of the daily run (0-23)").fill("24")
    family.get_by_role("button", name="Save").click()

    expect(family.get_by_role("alert")).to_be_visible(timeout=10000)
    expect(page.get_by_text("Notification settings saved")).to_be_hidden()
    assert not reminders_enabled()
