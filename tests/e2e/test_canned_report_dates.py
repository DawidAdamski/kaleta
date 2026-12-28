# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E: an emptied date field on a ready-made report keeps the last range.

Page URL: /reports/top-merchants (the same period controls of the report frame
serve every report over a range of days, ``PeriodControls.vue``).

Clearing "From" on the old page stored ``""`` and every later reload crashed on
``date.fromisoformat("")``, so the report stopped following the other field.
"""

from __future__ import annotations

import datetime

from playwright.sync_api import Page, expect

from tests.e2e.seed_helpers import seed_account, seed_category, seed_payee, seed_transaction


def test_clearing_date_from_keeps_the_report_working(page: Page, base_url: str) -> None:
    today = datetime.date.today()
    account_id = seed_account("Canned Dates E2E")
    category_id = seed_category("Canned Dates Food E2E")
    payee_id = seed_payee("Canned Dates Shop E2E")
    seed_transaction(
        account_id,
        category_id,
        90.0,
        date=today - datetime.timedelta(days=10),
        payee_id=payee_id,
        description="canned dates",
    )

    page.goto(f"{base_url}/reports/top-merchants")
    table = page.locator(".q-table")
    shop = table.get_by_text("Canned Dates Shop E2E", exact=True)
    start = page.get_by_label("From", exact=True)
    expect(start).to_be_visible(timeout=20000)
    start.fill((today - datetime.timedelta(days=40)).isoformat())
    expect(shop).to_be_visible(timeout=10000)

    start.fill("")
    expect(shop).to_be_visible()

    # The start stays 40 days back; ending the range 15 days back leaves the
    # 10-day-old purchase outside it.
    page.get_by_label("To", exact=True).fill((today - datetime.timedelta(days=15)).isoformat())
    expect(shop).to_be_hidden(timeout=10000)
    expect(page.get_by_text("Nothing in this period", exact=True)).to_be_visible()
