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
    """Covers: KAL-NTF-012"""
    clear_notifications()
    try:
        page.goto(f"{base_url}/settings?tab=notifications")
        page.get_by_test_id("notif-enabled").click()
        page.get_by_test_id("notif-save").click()

        expect(page.get_by_text("Notification settings saved")).to_be_visible(timeout=10000)
        assert reminders_enabled()
    finally:
        clear_notifications()
