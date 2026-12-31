# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings → History in the SPA: a deleted payee comes back with Revert.

Page URL: /settings/history
"""

from __future__ import annotations

import uuid

from playwright.sync_api import Page, expect

from tests.e2e.seed_helpers import delete_payee, list_payees, seed_payee


def test_a_deleted_payee_comes_back_with_revert(page: Page, base_url: str) -> None:
    name = f"Żabka {uuid.uuid4().hex[:6]}"
    payee_id = seed_payee(name)
    delete_payee(payee_id)

    page.goto(f"{base_url}/settings/history")
    panel = page.locator('[data-settings-panel="history"]')
    expect(panel.get_by_text("Change History")).to_be_visible(timeout=15000)
    row = (
        panel.get_by_role("row")
        .filter(has=page.get_by_role("cell", name=str(payee_id), exact=True))
        .filter(has_text="payees")
        .filter(has_text="Deleted")
    )
    row.get_by_role("button", name="Revert").click()

    expect(page.get_by_text("Change reverted successfully.")).to_be_visible(timeout=5000)
    expect(row.get_by_text("Reverted", exact=True)).to_be_visible()
    expect(row.get_by_role("button", name="Revert")).to_have_count(0)
    assert any(p["id"] == payee_id and p["name"] == name for p in list_payees())
    delete_payee(payee_id)
