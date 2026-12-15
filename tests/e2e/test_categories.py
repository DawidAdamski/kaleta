# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Category Management.

Covers: KAL-CAT-011

Smoke test that /categories renders the expense category tree including
the Subscriptions root and its children.
"""

from __future__ import annotations

from playwright.sync_api import Page, expect


def test_categories_page_renders_subscription_tree(page: Page, base_url: str) -> None:
    """Covers: KAL-CAT-011

    Opening /categories must render the Subscriptions root and its direct
    children without a server-side MissingGreenlet crash.

    The tree a family has depends on whether the Subscriptions page has been
    opened yet: that page files the purpose children and retires the unused
    "Monthly" and "Yearly" the migration shipped. Opening it first makes the
    tree the one every family ends up with, whatever ran before this test.
    """
    page.goto(f"{base_url}/wizard/subscriptions")
    expect(page.get_by_role("main")).to_be_visible(timeout=10000)
    page.goto(f"{base_url}/categories")

    main = page.get_by_role("main")
    expect(main.get_by_text("Categories", exact=True).first).to_be_visible(timeout=5000)
    expect(main.get_by_text("Subscriptions", exact=True)).to_be_visible(timeout=5000)
    expect(main.get_by_text("Streaming", exact=True)).to_be_visible(timeout=5000)
    expect(main.get_by_text("Other", exact=True)).to_be_visible(timeout=5000)
    expect(main.get_by_text("Monthly", exact=True)).to_have_count(0)
