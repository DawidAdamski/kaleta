# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Interaction feedback — icon buttons have names.

Covers: KAL-UIX-007

The unit test of the same name reads every view; this one asks the browser what
a screen reader is told, once for a button built in Python and once for one in
a table template.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e.seed_helpers import (
    delete_account,
    delete_planned_transaction,
    seed_account,
    seed_planned_transaction,
)

ACCOUNT = "Named buttons E2E"
PLAN = "Named plan E2E"


@pytest.fixture
def account_id(base_url: str) -> Iterator[int]:
    created = seed_account(ACCOUNT)
    yield created
    delete_account(created)


def _expect_one_button_each(row: Locator, *names: str) -> None:
    for name in names:
        expect(row.get_by_role("button", name=name, exact=True)).to_have_count(1)


def test_edit_and_delete_are_told_apart(page: Page, base_url: str, account_id: int) -> None:
    """Covers: KAL-UIX-007"""
    page.goto(f"{base_url}/accounts")
    expect(page.get_by_role("main").get_by_text(ACCOUNT, exact=True)).to_be_visible(timeout=5000)
    # The innermost row with the name and the buttons.
    row = (
        page.locator(".nicegui-row")
        .filter(has=page.get_by_text(ACCOUNT, exact=True))
        .filter(has=page.get_by_role("button"))
        .last
    )
    _expect_one_button_each(row, "Edit", "Delete")


def test_the_buttons_in_a_table_have_names(page: Page, base_url: str, account_id: int) -> None:
    """Covers: KAL-UIX-007"""
    planned_id = seed_planned_transaction(PLAN, 20.00, account_id)
    try:
        page.goto(f"{base_url}/planned")
        row = page.get_by_role("row").filter(has_text=PLAN)
        expect(row).to_have_count(1, timeout=5000)
        _expect_one_button_each(row, "Switch on or off", "Post due", "Edit", "Delete")
    finally:
        delete_planned_transaction(planned_id)
