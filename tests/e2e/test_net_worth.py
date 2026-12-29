# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for the Net Worth page (artboard 3b).

Covers: KAL-NWT-001, KAL-NWT-002, KAL-NWT-003, KAL-NWT-004, KAL-NWT-005, KAL-DSH-014

``NetWorthPage`` holds every selector. The investments total on this page is
also tested in ``test_investments.py`` (KAL-INV-003). The suite shares one
family, so only what these tests add is checked and removed.
"""

from __future__ import annotations

import csv
import io
import urllib.parse
from collections.abc import Iterator

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e import seed_helpers
from tests.e2e.seed_helpers import clear_holdings, delete_account, seed_holding

#: The assets and accounts of these tests.
PREFIX = "NW e2e "


def _remove_our_assets() -> None:
    """Delete the physical assets these tests add."""
    client, base = seed_helpers._client, seed_helpers.API_BASE
    response = client.get(f"{base}/assets/")
    response.raise_for_status()
    for asset in response.json():
        if asset["name"].startswith(PREFIX):
            client.delete(f"{base}/assets/{asset['id']}").raise_for_status()


def _account(name: str, kind: str, balance: str, currency: str = "PLN") -> int:
    body = {"name": name, "type": kind, "balance": balance, "currency": currency}
    response = seed_helpers._client.post(f"{seed_helpers.API_BASE}/accounts/", json=body)
    response.raise_for_status()
    return int(response.json()["id"])


@pytest.fixture(autouse=True)
def none_of_our_assets(base_url: str) -> Iterator[None]:
    _remove_our_assets()
    yield
    _remove_our_assets()


@pytest.fixture
def accounts(base_url: str) -> Iterator[None]:
    """A current account, a card that owes and an account in a currency with no rate."""
    ids = [
        _account(f"{PREFIX}Konto bieżące", "checking", "6000.00"),
        _account(f"{PREFIX}Karta", "credit", "-2000.00"),
        _account(f"{PREFIX}Krony", "checking", "100.00", currency="ISK"),
    ]
    yield
    for account_id in ids:
        delete_account(account_id)


class NetWorthPage:
    """The Net Worth page as a member uses it."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        page.goto(f"{base_url}/net-worth")
        expect(self.add_button).to_be_visible(timeout=20000)

    @property
    def add_button(self) -> Locator:
        return self.page.get_by_role("button", name="Add asset")

    @property
    def dialog(self) -> Locator:
        return self.page.get_by_role("dialog").last

    def card(self, title: str) -> Locator:
        return self.page.locator(".q-card").filter(
            has=self.page.get_by_role("heading", name=title, exact=True)
        )

    def asset_row(self, name: str) -> Locator:
        return self.page.locator(".k-asset-row").filter(has_text=name)

    def account_row(self, side: str, name: str) -> Locator:
        return self.card(side).get_by_role("row").filter(has_text=name)

    def field(self, label: str) -> Locator:
        return self.dialog.get_by_label(label, exact=False)

    def fill_asset(self, name: str, kind: str, value: str, note: str | None = None) -> None:
        self.field("Name").fill(name)
        self.field("Type").click()
        self.page.get_by_role("option", name=kind, exact=True).click()
        self.field("Current value").fill(value)
        if note is not None:
            self.field("Note (optional)").fill(note)

    def save(self) -> None:
        self.dialog.get_by_role("button", name="Save").click()

    def add_asset(self, name: str, kind: str, value: str, note: str | None = None) -> None:
        self.add_button.click()
        self.fill_asset(name, kind, value, note)
        self.save()
        expect(self.asset_row(name)).to_be_visible(timeout=10000)

    def edit_asset(self, name: str) -> None:
        self.asset_row(name).get_by_role("button", name="Edit").click()
        expect(self.field("Name")).to_have_value(name)

    def delete_asset(self, name: str) -> None:
        self.edit_asset(name)
        self.dialog.get_by_role("button", name="Delete").click()
        self.dialog.get_by_role("button", name="Delete").click()

    def csv_rows(self) -> list[list[str]]:
        href = self.page.get_by_role("link", name="Export CSV").get_attribute("href") or ""
        text = urllib.parse.unquote(href.split(",", 1)[1]).lstrip("\ufeff")
        return list(csv.reader(io.StringIO(text)))


def test_a_physical_asset_is_added_edited_and_deleted(page: Page, base_url: str) -> None:
    """Covers: KAL-NWT-001

    A flat worth 350000.00 is added, its value changed to 360000.00 and its
    name changed, and then it is deleted.
    """
    sheet = NetWorthPage(page, base_url)
    flat = f"{PREFIX}Mieszkanie"
    sheet.add_asset(flat, "Real Estate", "350000", note="Kupione w 2019")
    row = sheet.asset_row(flat)
    expect(row).to_contain_text("Real Estate")
    expect(row).to_contain_text("350 000.00")

    sheet.edit_asset(flat)
    sheet.field("Name").fill(f"{flat} na Woli")
    sheet.field("Current value").fill("360000")
    sheet.save()
    renamed = sheet.asset_row(f"{flat} na Woli")
    expect(renamed).to_contain_text("360 000.00", timeout=10000)

    sheet.delete_asset(f"{flat} na Woli")
    expect(renamed).to_have_count(0, timeout=10000)


def test_a_physical_asset_is_refused_at_its_field(page: Page, base_url: str) -> None:
    """Covers: KAL-NWT-002"""
    sheet = NetWorthPage(page, base_url)
    sheet.add_button.click()
    sheet.field("Name").fill("   ")
    sheet.field("Name").press("Enter")
    expect(sheet.dialog.get_by_text("This must not be blank.")).to_be_visible(timeout=10000)

    sheet.field("Name").fill(f"{PREFIX}Rower")
    sheet.field("Current value").fill("-1")
    sheet.save()
    expect(sheet.dialog.get_by_text("Enter 0 or more.")).to_be_visible(timeout=10000)
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)
    expect(sheet.asset_row(f"{PREFIX}Rower")).to_have_count(0)


def test_the_sides_the_rate_note_and_the_csv(page: Page, base_url: str, accounts: None) -> None:
    """Covers: KAL-NWT-003, KAL-NWT-004

    The card owing 2000.00 is a liability written as the amount owed, the ISK
    account is named as counted 1:1, and the CSV lists every line with its side.
    """
    sheet = NetWorthPage(page, base_url)
    sheet.add_asset(f"{PREFIX}Rower", "Vehicle", "1500")

    expect(sheet.account_row("Assets", f"{PREFIX}Konto bieżące")).to_contain_text("6 000.00 PLN")
    expect(sheet.account_row("Liabilities", f"{PREFIX}Karta")).to_contain_text("2 000.00 PLN")
    note = page.get_by_role("note").filter(has_text="counted 1:1")
    expect(note).to_contain_text(f"{PREFIX}Krony")

    ours = {row[0]: row[1:] for row in sheet.csv_rows() if row[0].startswith(PREFIX)}
    assert ours == {
        f"{PREFIX}Konto bieżące": ["Account", "Asset", "6000.00"],
        f"{PREFIX}Krony": ["Account", "Asset", "100.00"],
        f"{PREFIX}Karta": ["Account", "Liability", "2000.00"],
        f"{PREFIX}Rower": ["Physical asset", "Asset", "1500.00"],
    }
    assert sheet.csv_rows()[0] == ["Name", "Kind", "Side", "Amount (PLN)"]


def test_the_statement_leads_to_net_worth(page: Page, base_url: str) -> None:
    """Covers: KAL-NWT-005"""
    page.goto(f"{base_url}/reports/net-worth-statement")
    expect(page).to_have_url(f"{base_url}/net-worth", timeout=10000)
    expect(page.get_by_role("button", name="Add asset")).to_be_visible(timeout=20000)

    page.goto(f"{base_url}/reports")
    expect(page.get_by_role("link", name="Open Builder")).to_be_visible(timeout=20000)
    expect(page.get_by_text("Net Worth Statement", exact=True)).to_have_count(0)


def test_the_investments_are_listed_below_the_chart(page: Page, base_url: str) -> None:
    """Covers: KAL-DSH-014

    With 13 holdings the hero row keeps the headline and the physical assets;
    the investments have their own card under the chart.
    """
    clear_holdings()
    try:
        for n in range(13):
            seed_holding(f"{PREFIX}Fundusz {n:02}", f"F{n:02}", "1", "100.00")
        sheet = NetWorthPage(page, base_url)
        investments = sheet.card("Investments")
        expect(investments.get_by_role("row")).to_have_count(14, timeout=10000)
        expect(sheet.card("Physical assets")).not_to_contain_text("Fundusz")

        chart = sheet.card("Assets and liabilities over time").bounding_box()
        hero = sheet.card("Physical assets").bounding_box()
        below = investments.bounding_box()
        assert chart is not None and hero is not None and below is not None
        assert below["y"] > chart["y"] + chart["height"]
        assert hero["height"] < 400, "the hero row is not stretched by the holdings"
    finally:
        clear_holdings()
