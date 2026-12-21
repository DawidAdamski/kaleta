# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Payee Management.

Covers: KAL-PAY-001, KAL-PAY-002, KAL-PAY-003, KAL-PAY-004, KAL-PAY-005,
KAL-PAY-006, KAL-PAY-007, KAL-PAY-008, KAL-PAY-009, KAL-PAY-010

``PayeesPage`` holds every selector. The merge suggestions and the identities
have their own file, ``test_payee_identities.py``.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e.seed_helpers import (
    delete_account,
    delete_category,
    delete_payee,
    delete_transaction,
    get_transaction,
    list_payees,
    seed_account,
    seed_category,
    seed_payee,
    seed_transaction,
)

#: The payees of the scenarios. Those of other files stay, with their transactions.
OURS = {
    "BIEDRONKA SP Z OO",
    "Biedronka",
    "OLD PAYEE",
    "ORLEN SA",
    "ORLEN STACJA 401",
    "ORLEN STACJA 999",
}


def _our_payees() -> list[str]:
    return sorted(payee["name"] for payee in list_payees() if payee["name"] in OURS)


@pytest.fixture(autouse=True)
def none_of_our_payees(base_url: str) -> Iterator[None]:
    def _remove() -> None:
        for payee in list_payees():
            if payee["name"] in OURS:
                delete_payee(payee["id"])

    _remove()
    yield
    _remove()


@pytest.fixture
def spend(base_url: str) -> Iterator[dict[str, int]]:
    """An account and a category to book transactions on; both go after the test."""
    ids = {
        "account_id": seed_account("Payee Account E2E"),
        "category_id": seed_category("Payee Category E2E"),
    }
    yield ids
    delete_category(ids["category_id"])
    delete_account(ids["account_id"])


class PayeesPage:
    """The Payees page as a member uses it."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        page.goto(f"{base_url}/payees")
        expect(self.add_button).to_be_visible(timeout=20000)

    @property
    def add_button(self) -> Locator:
        return self.page.get_by_role("button", name="Add Payee")

    @property
    def dialog(self) -> Locator:
        return self.page.get_by_role("dialog")

    def row(self, name: str) -> Locator:
        return self.page.get_by_role("row").filter(
            has=self.page.get_by_role("cell", name=name, exact=True)
        )

    def open_add(self) -> None:
        self.add_button.click()
        expect(self.dialog).to_contain_text("Add Payee")

    def open_edit(self, name: str) -> None:
        self.row(name).get_by_role("button", name="Edit").click()
        expect(self.dialog).to_contain_text("Edit Payee")

    def show_contact_details(self) -> None:
        self.dialog.get_by_text("Contact details", exact=True).click()
        expect(self.field("Website")).to_be_visible()

    def field(self, label: str) -> Locator:
        return self.dialog.get_by_label(label, exact=True)

    def fill(self, values: dict[str, str]) -> None:
        for label, value in values.items():
            self.field(label).fill(value)

    def save(self) -> None:
        self.dialog.get_by_role("button", name="Save").click()

    def save_and_close(self) -> None:
        self.save()
        expect(self.dialog).to_have_count(0)

    def cancel(self) -> None:
        self.dialog.get_by_role("button", name="Cancel").click()
        expect(self.dialog).to_have_count(0)

    def delete(self, name: str) -> None:
        self.row(name).get_by_role("button", name="Delete").click()
        expect(self.dialog).to_contain_text(f'Delete payee "{name}"?')
        self.dialog.get_by_role("button", name="Delete").click()
        expect(self.dialog).to_have_count(0)

    def merge(self, names: list[str], *, keep: str) -> None:
        for name in names:
            self.row(name).get_by_role("checkbox").click()
        # Several things say "Merge"; this one is beside the number selected.
        count = self.page.get_by_text(f"{len(names)} selected", exact=True)
        count.locator("xpath=..").get_by_role("button", name="Merge").click()
        expect(self.dialog).to_contain_text("Merge Payees")
        self.dialog.get_by_label("Keep this payee").click()
        self.page.get_by_role("option", name=keep, exact=True).click()
        self.dialog.get_by_role("button", name="Merge").click()
        expect(self.dialog).to_have_count(0)


def test_add_a_payee(page: Page, base_url: str) -> None:
    """Covers: KAL-PAY-001"""
    payees = PayeesPage(page, base_url)
    payees.open_add()
    payees.fill({"Payee name": "Biedronka"})
    payees.save_and_close()

    expect(payees.row("Biedronka")).to_have_count(1)
    expect(page.get_by_text("Payee created.")).to_be_visible()


def test_add_a_payee_with_all_contact_fields(page: Page, base_url: str) -> None:
    """Covers: KAL-PAY-002"""
    values = {
        "Payee name": "ORLEN SA",
        "Website": "https://www.orlen.pl",
        "Address": "ul. Chemików 7",
        "City": "Płock",
        "Country": "Poland",
        "E-mail": "kontakt@orlen.pl",
        "Phone": "+48 800 080 080",
        "Notes": "Main fuel supplier",
    }
    payees = PayeesPage(page, base_url)
    payees.open_add()
    payees.show_contact_details()
    payees.fill(values)
    payees.save_and_close()

    expect(payees.row("ORLEN SA")).to_contain_text("Main fuel supplier")
    payees.open_edit("ORLEN SA")
    if not payees.field("Website").is_visible():
        payees.show_contact_details()
    for label, value in values.items():
        expect(payees.field(label)).to_have_value(value)


def test_edit_a_payee_name(page: Page, base_url: str) -> None:
    """Covers: KAL-PAY-003"""
    seed_payee("BIEDRONKA SP Z OO", notes="Obiady")
    payees = PayeesPage(page, base_url)
    payees.open_edit("BIEDRONKA SP Z OO")
    expect(payees.field("Payee name")).to_have_value("BIEDRONKA SP Z OO")
    payees.fill({"Payee name": "Biedronka"})
    payees.save_and_close()

    expect(payees.row("Biedronka")).to_contain_text("Obiady")
    expect(payees.row("BIEDRONKA SP Z OO")).to_have_count(0)
    expect(page.get_by_text("Payee updated.")).to_be_visible()


def test_edit_contact_details(page: Page, base_url: str) -> None:
    """Covers: KAL-PAY-004"""
    seed_payee("Biedronka")
    values = {
        "Address": "ul. Różana 1",
        "City": "Inowrocław",
        "Website": "https://www.biedronka.pl",
    }
    payees = PayeesPage(page, base_url)
    payees.open_edit("Biedronka")
    payees.show_contact_details()
    payees.fill(values)
    payees.save_and_close()

    page.reload()
    payees.open_edit("Biedronka")
    payees.show_contact_details()
    for label, value in values.items():
        expect(payees.field(label)).to_have_value(value)


def test_delete_a_payee(page: Page, base_url: str) -> None:
    """Covers: KAL-PAY-005 — and nothing goes without the confirmation."""
    seed_payee("OLD PAYEE")
    payees = PayeesPage(page, base_url)
    payees.row("OLD PAYEE").get_by_role("button", name="Delete").click()
    payees.cancel()
    expect(payees.row("OLD PAYEE")).to_have_count(1)

    payees.delete("OLD PAYEE")
    expect(payees.row("OLD PAYEE")).to_have_count(0)
    expect(page.get_by_text("Payee deleted.")).to_be_visible()
    assert _our_payees() == []


def test_deleting_a_payee_keeps_its_transactions(
    page: Page, base_url: str, spend: dict[str, int]
) -> None:
    """Covers: KAL-PAY-006"""
    transaction_id = seed_transaction(
        **spend, amount=42.5, payee_id=seed_payee("Biedronka"), description="Obiad E2E"
    )
    try:
        payees = PayeesPage(page, base_url)
        payees.delete("Biedronka")
        expect(payees.row("Biedronka")).to_have_count(0)

        kept = get_transaction(transaction_id)
        assert (kept["description"], kept["amount"], kept["payee_id"]) == (
            "Obiad E2E",
            "42.50",
            None,
        )
    finally:
        delete_transaction(transaction_id)


@pytest.mark.parametrize(
    "names",
    [
        pytest.param(["ORLEN SA", "ORLEN STACJA 401"], id="two"),
        pytest.param(["ORLEN SA", "ORLEN STACJA 401", "ORLEN STACJA 999"], id="three"),
    ],
)
def test_merge_selected_payees(
    page: Page, base_url: str, spend: dict[str, int], names: list[str]
) -> None:
    """Covers: KAL-PAY-007, KAL-PAY-008"""
    ids = {name: seed_payee(name) for name in names}
    transactions = [seed_transaction(**spend, amount=100, payee_id=ids[name]) for name in names]
    try:
        payees = PayeesPage(page, base_url)
        payees.merge(names, keep="ORLEN SA")

        expect(page.get_by_text("Payees merged.")).to_be_visible()
        expect(payees.row("ORLEN SA")).to_contain_text(str(len(names)))
        expect(payees.row("ORLEN STACJA 401")).to_have_count(0)
        # Nothing is selected any more.
        expect(page.get_by_text(f"{len(names)} selected", exact=True)).to_have_count(0)
        assert _our_payees() == ["ORLEN SA"]
        kept = {get_transaction(transaction)["payee_id"] for transaction in transactions}
        assert kept == {ids["ORLEN SA"]}
    finally:
        for transaction in transactions:
            delete_transaction(transaction)


def test_a_merge_with_a_payee_that_is_gone(page: Page, base_url: str) -> None:
    """Covers: KAL-PAY-014"""
    names = ["ORLEN SA", "ORLEN STACJA 401"]
    ids = [seed_payee(name) for name in names]
    payees = PayeesPage(page, base_url)
    expect(payees.row(names[1])).to_have_count(1)
    delete_payee(ids[1])
    payees.merge(names, keep=names[0])

    expect(page.get_by_text("nothing was merged")).to_be_visible()
    expect(payees.row(names[1])).to_have_count(0)
    assert _our_payees() == [names[0]]


def test_a_payee_needs_a_name(page: Page, base_url: str) -> None:
    """Covers: KAL-PAY-009"""
    before = list_payees()
    payees = PayeesPage(page, base_url)
    payees.open_add()
    payees.fill({"Payee name": "   "})
    payees.save()

    expect(page.get_by_text("Payee name is required.")).to_be_visible()
    expect(payees.dialog).to_be_visible()
    assert len(list_payees()) == len(before)


def test_two_payees_cannot_have_the_same_name(page: Page, base_url: str) -> None:
    """Covers: KAL-PAY-010"""
    seed_payee("Biedronka")
    payees = PayeesPage(page, base_url)
    payees.open_add()
    payees.fill({"Payee name": "Biedronka"})
    payees.save()

    refusal = payees.dialog.get_by_text("A payee named 'Biedronka' already exists")
    expect(refusal).to_be_visible()
    expect(payees.field("Payee name")).to_have_attribute("aria-invalid", "true")
    payees.cancel()

    page.reload()
    expect(payees.row("Biedronka")).to_have_count(1)
    assert _our_payees() == ["Biedronka"]
