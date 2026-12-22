# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for the Housekeeping page: duplicates found, merged and undone.

Covers: KAL-DUP-004, KAL-DUP-007, KAL-DUP-009, KAL-DUP-013, KAL-PAY-013, KAL-PID-007,
KAL-PID-011, KAL-PID-012, KAL-PID-014, KAL-PID-015

``HousekeepingPage`` holds every selector. What a merge keeps and refuses is
covered without a browser, in ``tests/integration/test_housekeeping_api.py``.
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Iterator

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e.seed_helpers import (
    count_transactions,
    delete_account,
    delete_category,
    delete_payee,
    delete_transaction,
    get_account,
    get_transaction,
    list_payee_identities,
    list_payees,
    list_transactions,
    seed_account,
    seed_category,
    seed_payee,
    seed_payee_identity,
    seed_transaction,
)

#: The payees of the scenarios. Those of other files stay.
OURS = {
    "Kwiaciarnia Magnolia Centrum",
    "Kwiaciarnia Magnolia Rynek",
    "ORLEN S.A.",
    "ORLEN STACJA 401",
    "Rossmann Drogeria 12",
    "Rossmann Drogeria 13",
}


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
    """An account and a category to book transactions on; all of it goes after the test."""
    ids = {
        "account_id": seed_account("Housekeeping Account E2E"),
        "category_id": seed_category("Housekeeping Category E2E"),
    }
    yield ids
    for transaction in list_transactions(ids["account_id"]):
        delete_transaction(transaction["id"])
    delete_category(ids["category_id"])
    delete_account(ids["account_id"])


SCAN_DONE = re.compile(r"Merge scan done: \d+ merged, \d+ proposal\(s\) to review\.")


class HousekeepingPage:
    """The Housekeeping page as a member uses it."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        self.url = f"{base_url}/housekeeping"
        self.open()

    def open(self) -> None:
        self.page.goto(self.url)
        expect(self.section("Redundant categories")).to_be_visible(timeout=20000)

    def section(self, heading: str) -> Locator:
        return self.page.locator(".k-surface").filter(
            has=self.page.get_by_text(heading, exact=True)
        )

    def group(self, heading: str, text: str) -> Locator:
        """The innermost box of a section that shows ``text`` and can be merged."""
        merge = self.page.get_by_role("button", name="Merge", exact=True)
        boxes = self.section(heading).locator("div").filter(has=merge)
        return boxes.filter(has=self.page.get_by_text(text, exact=True)).last

    def suggestion(self, name: str) -> Locator:
        return self.page.locator("[data-merge-suggestion]").filter(
            has=self.page.get_by_text(name, exact=True)
        )

    def merge(
        self, group: Locator, *, keep: str | None = None, warning: str = "cannot be undone"
    ) -> None:
        if keep is not None:
            group.get_by_label("Keep", exact=True).click()
            self.page.get_by_role("option", name=keep).click()
        group.get_by_role("button", name="Merge", exact=True).click()
        dialog = self.page.get_by_role("dialog")
        expect(dialog).to_contain_text(warning)
        dialog.get_by_role("button", name="Merge").click()
        expect(dialog).to_have_count(0)

    def says(self, text: str) -> None:
        expect(self.page.get_by_text(text).first).to_be_visible()

    @property
    def recently_merged(self) -> Locator:
        return self.page.locator("[data-recent-merges]")


def test_merging_duplicate_transactions_corrects_the_balance(
    page: Page, base_url: str, spend: dict[str, int]
) -> None:
    """Covers: KAL-DUP-004, KAL-DUP-013"""
    today = datetime.date.today()
    for description in ("Zakupy Pasibus Rynek", "Pasibus Rynek 22"):
        seed_transaction(**spend, amount=41.5, date=today, description=description)
    assert get_account(spend["account_id"])["balance"] == "-83.00"

    housekeeping = HousekeepingPage(page, base_url)
    group = housekeeping.group("Duplicate transactions", "Pasibus Rynek 22")
    expect(group.get_by_text("41.50")).to_have_count(2)
    expect(
        group.get_by_text("Housekeeping Account E2E · Housekeeping Category E2E", exact=True)
    ).to_have_count(2)
    housekeeping.merge(
        group,
        keep="Pasibus Rynek 22",
        warning="The balance of “Housekeeping Account E2E” will change by +41.50 PLN.",
    )

    housekeeping.says("Removed 1 duplicate transaction(s).")
    expect(page.get_by_text("Pasibus Rynek 22")).to_have_count(0)
    assert [row["description"] for row in list_transactions(spend["account_id"])] == [
        "Pasibus Rynek 22"
    ]
    assert get_account(spend["account_id"])["balance"] == "-41.50"


def test_one_entry_is_left_out_of_the_merge(
    page: Page, base_url: str, spend: dict[str, int]
) -> None:
    """Covers: KAL-DUP-014"""
    today = datetime.date.today()
    for number in (1, 2, 3):
        seed_transaction(**spend, amount=17, date=today, description=f"Bilet Teatr {number}")
    housekeeping = HousekeepingPage(page, base_url)
    group = housekeeping.group("Duplicate transactions", "Bilet Teatr 3")
    expect(group.get_by_text("Kept", exact=True)).to_have_count(1)
    left_out = group.get_by_role("checkbox", name=re.compile("Bilet Teatr 3"))
    left_out.click()
    expect(left_out).not_to_be_checked()

    housekeeping.merge(
        group,
        warning="will change by +17.00 PLN. This will remove 1 row(s)",
    )

    housekeeping.says("Removed 1 duplicate transaction(s).")
    descriptions = {row["description"] for row in list_transactions(spend["account_id"])}
    assert descriptions == {"Bilet Teatr 1", "Bilet Teatr 3"}


def test_a_merge_from_an_old_page_deletes_nothing(
    page: Page, base_url: str, spend: dict[str, int]
) -> None:
    """Covers: KAL-DUP-009"""
    today = datetime.date.today()
    ids = [
        seed_transaction(**spend, amount=17, date=today, description=f"Bilet Kino {number}")
        for number in (1, 2, 3)
    ]
    housekeeping = HousekeepingPage(page, base_url)
    delete_transaction(ids[2])
    housekeeping.merge(housekeeping.group("Duplicate transactions", "Bilet Kino 3"))

    housekeeping.says("This changed in the meantime, so nothing was merged.")
    expect(page.get_by_text("Bilet Kino 3", exact=True)).to_have_count(0)
    expect(housekeeping.group("Duplicate transactions", "Bilet Kino 2")).to_be_visible()
    assert count_transactions(spend["account_id"]) == 2


def test_merging_payees_consolidates_their_identities(
    page: Page, base_url: str, spend: dict[str, int]
) -> None:
    """Covers: KAL-PID-007 — with "S.A.", because the page does not offer "ORLEN SA"."""
    orlen = seed_payee("ORLEN S.A.")
    station = seed_payee("ORLEN STACJA 401")
    seed_payee_identity(station, "PKN ORLEN 401")
    fuel = seed_transaction(**spend, amount=210, payee_id=station, description="Paliwo")

    housekeeping = HousekeepingPage(page, base_url)
    housekeeping.merge(housekeeping.suggestion("ORLEN STACJA 401"), keep="ORLEN S.A. (0)")

    housekeeping.says("Merged 1 payee(s) into the keeper.")
    expect(housekeeping.suggestion("ORLEN STACJA 401")).to_have_count(0)
    assert list_payee_identities(orlen) == ["ORLEN S.A.", "ORLEN STACJA 401", "PKN ORLEN 401"]
    assert get_transaction(fuel)["payee_id"] == orlen


def test_a_proposal_is_shown_and_dismissed_for_good(page: Page, base_url: str) -> None:
    """Covers: KAL-PAY-013, KAL-PID-011, KAL-PID-015"""
    names = ("Kwiaciarnia Magnolia Centrum", "Kwiaciarnia Magnolia Rynek")
    for name in names:
        seed_payee(name)

    housekeeping = HousekeepingPage(page, base_url)
    proposal = housekeeping.section("Similar payees").locator("[data-merge-suggestion]")
    proposal = proposal.filter(has=page.get_by_text(names[0], exact=True))
    expect(proposal).to_contain_text(names[1])
    expect(proposal).to_contain_text(re.compile(r"Merge proposal · \d\d% confidence · mainly: "))
    proposal.get_by_role("button", name="Not the same").click()

    housekeeping.says("Proposal dismissed — this pair won't be proposed again.")
    expect(housekeeping.suggestion(names[0])).to_have_count(0)
    housekeeping.open()
    expect(housekeeping.suggestion(names[0])).to_have_count(0)


def test_a_scan_from_settings_can_be_undone(
    page: Page, base_url: str, spend: dict[str, int]
) -> None:
    """Covers: KAL-PID-012, KAL-PID-014"""
    kept = seed_payee("Rossmann Drogeria 12")
    seed_transaction(**spend, amount=30, payee_id=kept, description="Szampon")
    seed_transaction(**spend, amount=31, payee_id=kept, description="Mydło")
    merged = seed_payee("Rossmann Drogeria 13")
    soap = seed_transaction(**spend, amount=32, payee_id=merged, description="Krem")

    page.goto(f"{base_url}/settings")
    page.get_by_role("tab", name="Features").click()
    auto_merge = page.locator("[data-payee-automerge]")
    switch = auto_merge.get_by_role("switch")
    switch.click()
    expect(switch).to_have_attribute("aria-checked", "true")
    expect(auto_merge).to_contain_text("92%")
    auto_merge.get_by_role("button", name="Run merge scan now").click()
    expect(page.get_by_text(SCAN_DONE)).to_be_visible()
    switch.click()
    expect(switch).to_have_attribute("aria-checked", "false")
    assert get_transaction(soap)["payee_id"] == kept

    housekeeping = HousekeepingPage(page, base_url)
    row = housekeeping.recently_merged.get_by_text(
        "Rossmann Drogeria 13 → Rossmann Drogeria 12 (96%)", exact=True
    )
    expect(row).to_be_visible()
    row.locator("xpath=..").get_by_role("button", name="Undo").click()

    housekeeping.says("Merge undone.")
    expect(row).to_have_count(0)
    back = next(p for p in list_payees() if p["name"] == "Rossmann Drogeria 13")
    assert list_payee_identities(back["id"]) == ["Rossmann Drogeria 13"]
    assert get_transaction(soap)["payee_id"] == back["id"]


def test_merging_redundant_categories(page: Page, base_url: str, spend: dict[str, int]) -> None:
    """Covers: KAL-DUP-007"""
    names = ("Ogród E2E", "ogrod e2e")
    keeper, other = (seed_category(name) for name in names)
    try:
        plant = seed_transaction(spend["account_id"], other, 12, description="Sadzonki")
        housekeeping = HousekeepingPage(page, base_url)
        group = housekeeping.group("Redundant categories", names[1])
        expect(group).to_contain_text("1 transactions")
        housekeeping.merge(group, keep=f"{names[0]} (0)")

        housekeeping.says("Merged 1 category(ies) into the keeper.")
        expect(page.get_by_text(names[1], exact=True)).to_have_count(0)
        assert get_transaction(plant)["category_id"] == keeper
    finally:
        for transaction in list_transactions(spend["account_id"]):
            delete_transaction(transaction["id"])
        delete_category(keeper)
    assert count_transactions(spend["account_id"]) == 0
