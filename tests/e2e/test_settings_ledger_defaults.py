# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E test: Settings sets the ledger's default page size and grouping.

The session API reads and writes the same values (KAL-SET-034).

Covers: KAL-SET-032, KAL-SET-034
Page URL: /settings, /transactions
"""

from __future__ import annotations

import re
from typing import Any

from playwright.sync_api import Page, expect

_SESSION = "async () => (await fetch('/api/v1/session')).json()"
_SAVE = """
async (body) => {
    const session = await (await fetch('/api/v1/session')).json();
    const response = await fetch('/api/v1/session', {
        method: 'PATCH',
        headers: {'Content-Type': 'application/json', 'X-Kaleta-CSRF': session.csrf_token},
        body: JSON.stringify(body),
    });
    return response.status;
}
"""


def _ledger(page: Page) -> tuple[Any, Any]:
    session: dict[str, Any] = page.evaluate(_SESSION)
    return session["transactions_page_size"], session["transactions_grouping"]


def test_ledger_opens_on_the_settings_page_size_and_grouping(page: Page, base_url: str) -> None:
    """Covers: KAL-SET-032, KAL-SET-034

    The "Transactions list" settings card picks the rows-per-page and grouping
    the ledger opens on. The ledger's own selector and toggle still override
    within a session.
    """
    page.goto(f"{base_url}/settings?tab=features")

    # On the features tab, "200" is unique to the ledger page-size toggle and
    # "Month" to the ledger grouping toggle (other prefs are number inputs or
    # different values), so the labels locate each toggle option on their own.
    page_size_200 = page.get_by_role("button", name="200", exact=True)
    expect(page_size_200).to_be_visible(timeout=10000)

    try:
        # Inside the try from the first write, so a failure between the two
        # clicks still restores the default and nothing leaks into the session.
        page_size_200.click()
        page.get_by_role("button", name="Month", exact=True).click()

        page.goto(f"{base_url}/transactions")
        # The page-size select (the only select in the ledger footer) opens on 200.
        expect(page.locator(".k-ledger-foot .q-select")).to_contain_text("200", timeout=10000)
        # The grouping segment opens on Month (Quasar marks the active option).
        expect(page.locator(".k-segment button.bg-primary")).to_have_text("Month")

        # The session API reads what Settings wrote, and Settings what the API saved.
        assert _ledger(page) == (200, "month")
        saved = page.evaluate(
            _SAVE, {"transactions_page_size": 100, "transactions_grouping": "none"}
        )
        assert saved == 204
        page.goto(f"{base_url}/settings?tab=features")
        expect(page.get_by_role("button", name="100", exact=True)).to_have_class(
            re.compile(r"\bbg-primary\b"), timeout=10000
        )
        expect(page.get_by_role("button", name="None", exact=True)).to_have_class(
            re.compile(r"\bbg-primary\b")
        )
    finally:
        # Left as found: this pref is shared across the suite's one session, so
        # every other ledger test reads the default 50 rows / no grouping.
        page.goto(f"{base_url}/settings?tab=features")
        page.get_by_role("button", name="50", exact=True).click()
        page.get_by_role("button", name="None", exact=True).click()
        # A click is only a websocket message: the test ending here can close
        # the browser before the server stores it, and every ledger test after
        # this file then opens on Month — a separator row more than it counts
        # — and 200 rows a page. Read the defaults back off a fresh ledger.
        page.goto(f"{base_url}/transactions")
        expect(page.locator(".k-ledger-foot .q-select")).to_contain_text("50", timeout=10000)
        expect(page.locator(".k-segment button.bg-primary")).to_have_text("None")
