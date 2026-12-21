# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Tag Management.

Covers: KAL-TAG-001, KAL-TAG-002, KAL-TAG-003, KAL-TAG-004, KAL-TAG-005,
KAL-TAG-006, KAL-TAG-007, KAL-TAG-008, KAL-TAG-009

``TagsPage`` holds every selector. The tests themselves say what a member sees,
so that they read the same whichever stack draws the page.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e.seed_helpers import (
    delete_account,
    delete_category,
    delete_tag,
    delete_transaction,
    get_transaction,
    list_tags,
    seed_account,
    seed_category,
    seed_tag,
    seed_transaction,
)

GREEN = "#2E7D32"
GREEN_CSS = "rgb(46, 125, 50)"
RED = "#C62828"
RED_CSS = "rgb(198, 40, 40)"


@pytest.fixture(autouse=True)
def no_tags(base_url: str) -> Iterator[None]:
    """An empty list for each test; what the suite had comes back after it.

    A new family starts with tags of its own, "Business" among them, and the
    scenarios add that one.
    """
    before = list_tags()
    for tag in before:
        delete_tag(tag["id"])
    yield
    for tag in list_tags():
        delete_tag(tag["id"])
    for tag in before:
        seed_tag(**{key: value for key, value in tag.items() if key != "id"})


class TagsPage:
    """The Tags page as a member uses it."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        page.goto(f"{base_url}/tags")
        expect(self.add_button).to_be_visible(timeout=20000)

    @property
    def add_button(self) -> Locator:
        return self.page.get_by_role("button", name="Add Tag")

    @property
    def dialog(self) -> Locator:
        return self.page.get_by_role("dialog")

    def card(self, name: str) -> Locator:
        return (
            self.page.get_by_role("main")
            .locator(".q-card")
            .filter(has=self.page.get_by_text(name, exact=True))
        )

    def icon(self, name: str) -> Locator:
        """The tag's own icon; the ones on its buttons come after it."""
        return self.card(name).locator(".q-icon").first

    def open_add(self) -> None:
        self.add_button.click()
        expect(self.dialog).to_be_visible()

    def open_edit(self, name: str) -> None:
        self.card(name).get_by_role("button", name="Edit").click()
        expect(self.dialog).to_be_visible()

    def field(self, label: str) -> Locator:
        return self.dialog.get_by_label(label, exact=True)

    def pick_colour_from_the_palette(self) -> str:
        """Click in the colour field's palette; return what the field says then."""
        before = self.field("Color").input_value()
        self.dialog.get_by_role("button").filter(has_text="colorize").click()
        self.page.locator(".q-color-picker__spectrum").click(position={"x": 100, "y": 60})
        expect(self.field("Color")).not_to_have_value(before)
        self.page.keyboard.press("Escape")
        expect(self.page.locator(".q-color-picker")).to_have_count(0)
        return self.field("Color").input_value()

    def save(self) -> None:
        self.dialog.get_by_role("button", name="Save").click()

    def save_and_close(self) -> None:
        self.save()
        expect(self.dialog).to_have_count(0)

    def delete(self, name: str) -> None:
        self.card(name).get_by_role("button", name="Delete").click()
        expect(self.dialog).to_contain_text(f'Delete tag "{name}"?')
        self.dialog.get_by_role("button", name="Delete").click()
        expect(self.dialog).to_have_count(0)


def test_add_a_tag(page: Page, base_url: str) -> None:
    """Covers: KAL-TAG-001"""
    tags = TagsPage(page, base_url)
    expect(page.get_by_text("No tags yet.", exact=True)).to_be_visible()

    tags.open_add()
    expect(tags.dialog).to_contain_text("Add Tag")
    tags.field("Tag name").fill("Vacation")
    colour = tags.pick_colour_from_the_palette()
    tags.save_and_close()

    expect(tags.card("Vacation")).to_have_count(1)
    expect(tags.card("Vacation")).to_contain_text(colour)
    expect(page.get_by_text("Tag created.")).to_be_visible()
    expect(page.get_by_text("No tags yet.", exact=True)).to_have_count(0)
    page.reload()
    expect(tags.card("Vacation")).to_have_count(1)


def test_add_a_tag_with_all_optional_fields(page: Page, base_url: str) -> None:
    """Covers: KAL-TAG-002"""
    tags = TagsPage(page, base_url)
    tags.open_add()
    tags.field("Tag name").fill("Business")
    tags.field("Description").fill("Work-related expenses")
    tags.field("Icon name").fill("work")
    tags.field("Color").fill(GREEN)
    tags.save_and_close()

    card = tags.card("Business")
    expect(card).to_contain_text("Work-related expenses")
    expect(card).to_contain_text(GREEN)
    expect(tags.icon("Business")).to_have_text("work")
    expect(tags.icon("Business")).to_have_css("color", GREEN_CSS)
    assert [{k: v for k, v in tag.items() if k != "id"} for tag in list_tags()] == [
        {
            "name": "Business",
            "description": "Work-related expenses",
            "icon": "work",
            "color": "#2E7D32",
        }
    ]


def test_an_icon_is_picked_from_the_list(page: Page, base_url: str) -> None:
    """Covers: KAL-TAG-002 — the icon can be searched for instead of typed."""
    tags = TagsPage(page, base_url)
    tags.open_add()
    tags.field("Tag name").fill("Business")
    tags.dialog.get_by_role("button", name="Pick icon").click()
    picker = page.get_by_role("dialog").filter(has_text="Pick icon")
    picker.get_by_label("Search icons").fill("work")
    expect(picker.get_by_role("button", name="flight")).to_have_count(0)
    picker.get_by_role("button", name="work", exact=True).click()

    expect(tags.dialog).to_have_count(1)
    expect(tags.field("Icon name")).to_have_value("work")
    tags.save_and_close()
    expect(tags.icon("Business")).to_have_text("work")


def test_edit_a_tag_name(page: Page, base_url: str) -> None:
    """Covers: KAL-TAG-003"""
    seed_tag("Vacation", color=GREEN, icon="flight", description="Sea")
    tags = TagsPage(page, base_url)
    tags.open_edit("Vacation")
    expect(tags.dialog).to_contain_text("Edit Tag")
    expect(tags.field("Tag name")).to_have_value("Vacation")
    tags.field("Tag name").fill("Holiday")
    tags.save_and_close()

    expect(tags.card("Holiday")).to_have_count(1)
    expect(tags.card("Vacation")).to_have_count(0)
    # The rest of the tag is as it was.
    expect(tags.card("Holiday")).to_contain_text("Sea")
    expect(tags.icon("Holiday")).to_have_text("flight")
    expect(tags.icon("Holiday")).to_have_css("color", GREEN_CSS)
    expect(page.get_by_text("Tag updated.")).to_be_visible()


def test_edit_a_tag_colour_and_description(page: Page, base_url: str) -> None:
    """Covers: KAL-TAG-004"""
    seed_tag("Business", color=GREEN, icon="work", description="Work-related expenses")
    tags = TagsPage(page, base_url)
    expect(tags.icon("Business")).to_have_css("color", GREEN_CSS)
    tags.open_edit("Business")
    expect(tags.field("Color")).to_have_value(GREEN)
    expect(tags.field("Description")).to_have_value("Work-related expenses")
    tags.field("Color").fill(RED)
    tags.field("Description").fill("All business travel")
    tags.save_and_close()

    card = tags.card("Business")
    expect(card).to_contain_text(RED)
    expect(card).to_contain_text("All business travel")
    expect(card).not_to_contain_text("Work-related expenses")
    expect(tags.icon("Business")).to_have_css("color", RED_CSS)


def test_delete_a_tag(page: Page, base_url: str) -> None:
    """Covers: KAL-TAG-005"""
    seed_tag("OldTag")
    seed_tag("Vacation")
    tags = TagsPage(page, base_url)
    expect(tags.card("OldTag")).to_have_count(1)
    tags.delete("OldTag")

    expect(tags.card("OldTag")).to_have_count(0)
    expect(tags.card("Vacation")).to_have_count(1)
    expect(page.get_by_text("Tag deleted.")).to_be_visible()
    assert [tag["name"] for tag in list_tags()] == ["Vacation"]


def test_a_delete_can_be_cancelled(page: Page, base_url: str) -> None:
    """Covers: KAL-TAG-005 — nothing goes without the confirmation."""
    seed_tag("OldTag")
    tags = TagsPage(page, base_url)
    tags.card("OldTag").get_by_role("button", name="Delete").click()
    tags.dialog.get_by_role("button", name="Cancel").click()

    expect(tags.dialog).to_have_count(0)
    expect(tags.card("OldTag")).to_have_count(1)
    assert [tag["name"] for tag in list_tags()] == ["OldTag"]


def test_deleting_a_tag_keeps_its_transactions(page: Page, base_url: str) -> None:
    """Covers: KAL-TAG-006"""
    tag_id = seed_tag("Vacation")
    account_id = seed_account("Tag Delete Account E2E")
    category_id = seed_category("Tag Delete Category E2E")
    transaction_id = seed_transaction(
        account_id, category_id, 120.50, description="Hotel E2E", tag_ids=[tag_id]
    )
    row = page.locator(".q-table tbody tr").filter(has_text="Hotel E2E")
    try:
        page.goto(f"{base_url}/transactions")
        expect(row).to_contain_text("Vacation", timeout=20000)

        tags = TagsPage(page, base_url)
        tags.delete("Vacation")
        expect(tags.card("Vacation")).to_have_count(0)

        kept = get_transaction(transaction_id)
        assert (kept["description"], kept["amount"]) == ("Hotel E2E", "120.50")
        page.goto(f"{base_url}/transactions")
        expect(row).to_have_count(1, timeout=20000)
        expect(row).not_to_contain_text("Vacation")
    finally:
        delete_transaction(transaction_id)
        delete_category(category_id)
        delete_account(account_id)


def test_two_tags_cannot_have_the_same_name(page: Page, base_url: str) -> None:
    """Covers: KAL-TAG-007"""
    seed_tag("Vacation")
    tags = TagsPage(page, base_url)
    tags.open_add()
    tags.field("Tag name").fill("Vacation")
    tags.save()

    expect(tags.dialog.get_by_text('A tag named "Vacation" already exists.')).to_be_visible()
    expect(tags.field("Tag name")).to_have_attribute("aria-invalid", "true")
    tags.dialog.get_by_role("button", name="Cancel").click()
    expect(tags.dialog).to_have_count(0)
    page.reload()
    expect(tags.card("Vacation")).to_have_count(1)
    assert [tag["name"] for tag in list_tags()] == ["Vacation"]


def test_a_tag_needs_a_name(page: Page, base_url: str) -> None:
    """Covers: KAL-TAG-008"""
    tags = TagsPage(page, base_url)
    tags.open_add()
    tags.field("Tag name").fill("   ")
    tags.save()

    expect(page.get_by_text("Tag name is required.")).to_be_visible()
    expect(tags.dialog).to_be_visible()
    assert list_tags() == []


def test_a_tag_without_a_colour_is_blue_in_the_list_and_in_its_form(
    page: Page, base_url: str
) -> None:
    """Covers: KAL-TAG-009"""
    seed_tag("Online", icon="language")
    tags = TagsPage(page, base_url)

    expect(tags.card("Online")).to_contain_text("#42A5F5")
    expect(tags.icon("Online")).to_have_css("color", "rgb(66, 165, 245)")
    tags.open_edit("Online")
    expect(tags.field("Color")).to_have_value("#42A5F5")
