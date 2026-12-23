# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for the SPA ledger: page size, paging and bands, filtered from the address.

Covers: KAL-PAG-001, KAL-PAG-002, KAL-PAG-003, KAL-PAG-004, KAL-TXN-034
Page URL: /transactions
"""

from __future__ import annotations

import datetime
import re
import uuid
from pathlib import Path

from playwright.sync_api import Locator, Page, expect

from tests.e2e.seed_helpers import seed_account, seed_category, seed_transaction


class LedgerPage:
    """The selectors of the ledger, in one place."""

    def __init__(self, page: Page) -> None:
        self.page = page
        self.foot = page.locator("[data-ledger-foot]")
        self.rows = page.locator("tbody tr.ledger-row")
        self.bands = page.locator("td.k-sep-row")

    def open(self, base_url: str, query: str) -> None:
        self.page.goto(f"{base_url}/transactions?{query}")
        expect(self.foot).to_be_visible(timeout=15000)

    def group_by(self, label: str) -> None:
        self.foot.get_by_role("button", name=label, exact=True).click()

    def page_size(self, size: int) -> None:
        self.foot.locator(".q-select").click()
        self.page.get_by_role("option", name=str(size), exact=True).click()

    def band(self, index: int) -> Locator:
        return self.bands.nth(index)


def test_page_size_paging_and_bands(page: Page, base_url: str) -> None:
    """Covers: KAL-PAG-001, KAL-PAG-002, KAL-PAG-003, KAL-PAG-004"""
    tag = uuid.uuid4().hex[:6]
    account_id = seed_account(f"Ledger Paging {tag}")
    category_id = seed_category(f"Ledger Paging {tag}")
    today = datetime.date.today()
    for i in range(60):
        seed_transaction(
            account_id,
            category_id,
            10.0,
            date=today - datetime.timedelta(days=i),
            description=f"Paging {i:02d}",
        )
    ledger = LedgerPage(page)
    ledger.open(base_url, f"account_id={account_id}&grouping=none&page_size=100")
    expect(ledger.rows).to_have_count(60)

    # KAL-PAG-001: 50 a page.
    ledger.page_size(50)
    expect(ledger.rows).to_have_count(50)
    expect(ledger.foot).to_contain_text("Page 1 of 2")

    # KAL-PAG-004: the next page holds the other 10.
    ledger.foot.get_by_role("button", name="Next", exact=True).click()
    expect(ledger.foot).to_contain_text("Page 2 of 2")
    expect(ledger.rows).to_have_count(10)
    assert "page=2" in page.url

    # PageUp and PageDown turn the pages as the chevrons do.
    page.keyboard.press("PageUp")
    expect(ledger.foot).to_contain_text("Page 1 of 2")
    page.keyboard.press("PageDown")
    expect(ledger.foot).to_contain_text("Page 2 of 2")

    ledger.page_size(100)
    expect(ledger.foot).to_contain_text("Page 1 of 1")
    expect(ledger.rows).to_have_count(60)

    ledger.group_by("Month")
    expect(ledger.bands.first).to_be_visible()
    assert ledger.bands.count() >= 2
    ledger.group_by("Week")
    expect(ledger.band(0)).to_contain_text(re.compile(r"Week \d+ · "))
    assert ledger.bands.count() >= 9


def test_a_week_band_keeps_currencies_apart(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-034"""
    tag = uuid.uuid4().hex[:6]
    pln = seed_account(f"Ledger PLN {tag}")
    eur = seed_account(f"Ledger EUR {tag}", currency="EUR")
    category_id = seed_category(f"Ledger Nets {tag}")
    day = datetime.date.today() - datetime.timedelta(days=1)
    seed_transaction(pln, category_id, 128.74, date=day, description="Biedronka")
    seed_transaction(eur, category_id, 20.0, date=day, description="Bäckerei")

    ledger = LedgerPage(page)
    ledger.open(base_url, f"account_id={pln}&account_id={eur}&grouping=week")
    expect(ledger.band(0)).to_contain_text("-20.00 EUR · -128.74 PLN")

    for row in range(2):
        ledger.rows.nth(row).locator(".q-checkbox").click()
    total = page.locator("[data-selected-total]")
    expect(total).to_contain_text("-20.00 EUR")
    expect(total).to_contain_text("-128.74 PLN")


def test_export_the_ledger_from_the_transactions_page(page: Page, base_url: str) -> None:
    """Covers: KAL-TXN-035"""
    tag = uuid.uuid4().hex[:6]
    account = seed_account(f"PKO Export {tag}")
    food = seed_category(f"Food Export {tag}")
    seed_transaction(account, food, 12.5, description=f"Export row {tag}")

    page.goto(f"{base_url}/transactions")
    expect(page.locator("tbody tr.ledger-row").first).to_be_visible(timeout=10000)
    with page.expect_download() as waiting:
        page.get_by_role("link", name="Export").click()
    download = waiting.value
    assert download.suggested_filename.endswith(".csv")
    body = Path(download.path()).read_text(encoding="utf-8-sig")
    assert f"Export row {tag}" in body
