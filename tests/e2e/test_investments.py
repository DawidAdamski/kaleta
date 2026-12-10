# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Investment Tracking.

Page URL: /investments

The page lists every holding in the family, so each test empties the list
before and in a ``finally`` (rerun-safe on the shared database).
"""

from __future__ import annotations

from playwright.sync_api import Page, expect

from tests.e2e.seed_helpers import (
    clear_holdings,
    delete_account,
    delete_transaction,
    get_or_seed_category,
    seed_account,
    seed_holding,
    seed_transaction,
)


def test_add_a_holding(page: Page, base_url: str) -> None:
    """Covers: KAL-INV-001

    10 units of ETF "V80A" bought at 420.00 each appear with a cost basis of 4200.00.
    """
    clear_holdings()
    try:
        page.goto(f"{base_url}/investments")
        page.get_by_test_id("add-holding").click()
        page.get_by_label("Name", exact=True).fill("Vanguard LifeStrategy 80")
        page.get_by_label("Symbol", exact=True).fill("V80A")
        page.get_by_label("Units", exact=True).fill("10")
        page.get_by_label("Unit price", exact=True).fill("420.00")
        page.get_by_test_id("save-holding").click()

        card = page.locator('[data-testid^="holding-"]').filter(has_text="V80A")
        expect(card).to_be_visible(timeout=10000)
        expect(card.locator('[data-testid^="cost-"]')).to_have_text("4 200.00 PLN")
        expect(card.locator('[data-testid^="units-"]')).to_have_text("10")
    finally:
        clear_holdings()


def test_update_the_valuation(page: Page, base_url: str) -> None:
    """Covers: KAL-INV-002

    With 10 units of "V80A", a unit price of 450.00 shows a value of 4500.00
    and a gain of +300.00.
    """
    clear_holdings()
    try:
        holding_id, _ = seed_holding("Vanguard LifeStrategy 80", "V80A", "10", "420.00")
        page.goto(f"{base_url}/investments")
        page.get_by_test_id(f"price-btn-{holding_id}").click()
        price = page.get_by_label("Unit price", exact=True)
        price.fill("450.00")
        page.get_by_test_id("save-price").click()

        expect(page.get_by_test_id(f"value-{holding_id}")).to_have_text(
            "4 500.00 PLN", timeout=10000
        )
        expect(page.get_by_test_id(f"gain-{holding_id}")).to_contain_text("+300.00 PLN")
    finally:
        clear_holdings()


def test_investments_show_on_the_net_worth_page(page: Page, base_url: str) -> None:
    """Covers: KAL-INV-003

    A holding valued at 4500.00 is in the net worth summary's investments
    breakdown. (The headline sum 20000.00 + 4500.00 = 24500.00 is pinned by
    the integration test: the shared e2e database holds other accounts.)
    """
    clear_holdings()
    try:
        seed_holding("Vanguard LifeStrategy 80", "V80A", "10", "450.00")
        page.goto(f"{base_url}/net-worth")
        expect(page.get_by_test_id("net-worth-investments-total")).to_have_text(
            "4 500.00 PLN", timeout=10000
        )
        expect(page.get_by_text("Vanguard LifeStrategy 80")).to_be_visible()
    finally:
        clear_holdings()


def test_link_a_contribution_to_a_transfer(page: Page, base_url: str) -> None:
    """Covers: KAL-INV-004

    A 1000.00 transfer to the brokerage, linked to a purchase of "V80A"
    units, is marked as an investment contribution in the ledger.
    """
    clear_holdings()
    account_id = seed_account("Konto e2e inwestycje")
    category_id = get_or_seed_category("Inwestycje e2e")
    transfer_id = seed_transaction(
        account_id,
        category_id,
        1000.00,
        tx_type="transfer",
        description="Przelew do biura maklerskiego e2e",
        transfer_direction="out",
    )
    try:
        _, purchase_id = seed_holding("Vanguard LifeStrategy 80", "V80A", "2", "500.00")
        page.goto(f"{base_url}/investments")
        page.get_by_text("Purchases (1)").click()
        page.get_by_test_id(f"link-{purchase_id}").click()
        page.get_by_label("Transaction", exact=True).click()
        page.get_by_role("option").filter(has_text="Przelew do biura maklerskiego e2e").click()
        page.get_by_test_id("save-link").click()

        page.get_by_text("Purchases (1)").click()
        expect(page.get_by_test_id(f"contribution-{purchase_id}")).to_be_visible(timeout=10000)

        page.goto(f"{base_url}/transactions")
        row = page.locator("tr").filter(has_text="Przelew do biura maklerskiego e2e")
        expect(row.get_by_test_id("contribution-chip")).to_have_text(
            "Investment contribution", timeout=10000
        )
    finally:
        clear_holdings()
        delete_transaction(transfer_id)
        delete_account(account_id)
