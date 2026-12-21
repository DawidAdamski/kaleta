# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Institution Management.

Covers: KAL-INS-001, KAL-INS-002, KAL-INS-003, KAL-INS-004, KAL-INS-005,
KAL-INS-006, KAL-INS-007, KAL-INS-008, KAL-INS-009, KAL-INS-011, KAL-INS-012,
KAL-INS-013, KAL-INS-014

``InstitutionsPage`` holds every selector. The tests themselves say what a member
sees, so that they read the same whichever stack draws the page.
"""

from __future__ import annotations

import base64
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e.seed_helpers import (
    delete_account,
    delete_institution,
    get_account,
    list_institutions,
    seed_account,
    seed_institution,
)

# A 1x1 transparent PNG — enough to exercise the upload and the DB-backed route.
_PNG_1x1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAC0lEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)

_SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="90" height="90"/>'


@pytest.fixture(autouse=True)
def no_leftovers() -> Iterator[None]:
    """Whatever a test adds goes again; the rest of the suite's institutions stay."""
    before = {institution["id"] for institution in list_institutions()}
    yield
    for institution in list_institutions():
        if institution["id"] not in before:
            delete_institution(institution["id"])


def _named(name: str) -> list[dict[str, Any]]:
    return [found for found in list_institutions() if found["name"] == name]


class InstitutionsPage:
    """The Institutions page as a member uses it."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        page.goto(f"{base_url}/institutions")
        expect(self.add_button).to_be_visible(timeout=20000)

    @property
    def add_button(self) -> Locator:
        return self.page.get_by_role("button", name="Add Institution")

    @property
    def dialog(self) -> Locator:
        return self.page.get_by_role("dialog")

    def card(self, name: str) -> Locator:
        return (
            self.page.get_by_role("main")
            .locator(".q-card")
            .filter(has=self.page.get_by_text(name, exact=True))
        )

    def logo(self, name: str) -> Locator:
        return self.card(name).locator('img[src^="/api/v1/institutions/"]')

    def open_add(self) -> None:
        self.add_button.click()
        expect(self.dialog).to_be_visible()

    def open_edit(self, name: str) -> None:
        self.card(name).get_by_role("button", name="Edit").click()
        expect(self.dialog).to_be_visible()

    def field(self, label: str) -> Locator:
        return self.dialog.get_by_label(label, exact=True)

    @property
    def type_field(self) -> Locator:
        return self.dialog.locator(".q-select").filter(has_text="Type")

    def choose_type(self, name: str) -> None:
        self.type_field.click()
        self.page.get_by_role("option", name=name, exact=True).click()

    def pick_colour_from_the_palette(self) -> str:
        """Click in the colour field's palette; return what the field says then."""
        colour = self.field("Color (hex)")
        before = colour.input_value()
        self.dialog.get_by_role("button", name="Pick color").click()
        self.page.locator(".q-color-picker__spectrum").click(position={"x": 100, "y": 60})
        expect(colour).not_to_have_value(before)
        self.page.keyboard.press("Escape")
        expect(self.page.locator(".q-color-picker")).to_have_count(0)
        return colour.input_value()

    def choose_logo(self, path: Path) -> None:
        self.dialog.locator('input[type="file"]').set_input_files(path)

    @property
    def logo_preview(self) -> Locator:
        """The picture just chosen: it is on this page only, not on the server yet."""
        return self.dialog.locator('img[src^="data:image"]')

    @property
    def logo_field(self) -> Locator:
        return self.dialog.locator(".spa-file")

    def save(self) -> None:
        self.dialog.get_by_role("button", name="Save").click()

    def save_and_close(self) -> None:
        self.save()
        expect(self.dialog).to_have_count(0)

    def delete(self, name: str) -> None:
        self.card(name).get_by_role("button", name="Delete").click()
        expect(self.dialog).to_contain_text(
            f'Delete institution "{name}"? Accounts linked to it will be unlinked.'
        )
        self.dialog.get_by_role("button", name="Delete").click()
        expect(self.dialog).to_have_count(0)


def test_add_an_institution(page: Page, base_url: str) -> None:
    """Covers: KAL-INS-001, KAL-INS-008"""
    institutions = InstitutionsPage(page, base_url)
    institutions.open_add()
    expect(institutions.type_field).to_contain_text("Bank")
    institutions.field("Name *").fill("PKO Bank Polski")
    institutions.save_and_close()

    expect(institutions.card("PKO Bank Polski")).to_contain_text("Bank")
    expect(page.get_by_text("Institution created.")).to_be_visible()
    page.reload()
    expect(institutions.card("PKO Bank Polski")).to_have_count(1)
    assert [found["type"] for found in _named("PKO Bank Polski")] == ["bank"]


def test_add_an_institution_with_optional_fields(page: Page, base_url: str) -> None:
    """Covers: KAL-INS-002"""
    institutions = InstitutionsPage(page, base_url)
    institutions.open_add()
    institutions.field("Name *").fill("mBank")
    institutions.choose_type("Fintech")
    institutions.choose_type("Bank")
    institutions.field("Website").fill("https://www.mbank.pl")
    institutions.field("Description").fill("Main everyday account")
    colour = institutions.pick_colour_from_the_palette()
    institutions.save_and_close()

    card = institutions.card("mBank")
    expect(card).to_contain_text("Main everyday account")
    expect(card).to_contain_text("https://www.mbank.pl")
    (saved,) = _named("mBank")
    assert (saved["type"], saved["website"], saved["description"], saved["color"]) == (
        "bank",
        "https://www.mbank.pl",
        "Main everyday account",
        colour,
    )


def test_edit_an_institution(page: Page, base_url: str) -> None:
    """Covers: KAL-INS-003"""
    seed_institution("PKO Bank Polski", color="#1F3A93", description="Savings")
    institutions = InstitutionsPage(page, base_url)
    institutions.open_edit("PKO Bank Polski")
    expect(institutions.field("Name *")).to_have_value("PKO Bank Polski")
    expect(institutions.field("Color (hex)")).to_have_value("#1F3A93")
    institutions.field("Name *").fill("PKO BP")
    institutions.save_and_close()

    # The rest of the institution is as it was.
    expect(institutions.card("PKO BP")).to_contain_text("Savings")
    expect(institutions.card("PKO Bank Polski")).to_have_count(0)
    expect(page.get_by_text("Institution updated.")).to_be_visible()
    assert [found["color"] for found in _named("PKO BP")] == ["#1F3A93"]


def test_deleting_an_institution_unlinks_its_accounts(page: Page, base_url: str) -> None:
    """Covers: KAL-INS-004, KAL-INS-005"""
    seed_institution("Old Bank")
    account_id = seed_account(
        "Institution Delete Account E2E", institution_id=seed_institution("PKO BP")
    )
    try:
        institutions = InstitutionsPage(page, base_url)
        institutions.delete("Old Bank")
        expect(institutions.card("Old Bank")).to_have_count(0)
        expect(page.get_by_text("Institution deleted.")).to_be_visible()

        institutions.delete("PKO BP")
        expect(institutions.card("PKO BP")).to_have_count(0)
        assert (_named("Old Bank"), _named("PKO BP")) == ([], [])
        kept = get_account(account_id)
        assert (kept["name"], kept["institution_id"]) == ("Institution Delete Account E2E", None)
    finally:
        delete_account(account_id)


def test_an_institution_needs_a_name(page: Page, base_url: str) -> None:
    """Covers: KAL-INS-006"""
    before = list_institutions()
    institutions = InstitutionsPage(page, base_url)
    institutions.open_add()
    institutions.field("Name *").fill("   ")
    institutions.save()

    expect(page.get_by_text("Name is required.")).to_be_visible()
    expect(institutions.dialog).to_be_visible()
    assert list_institutions() == before


def test_two_institutions_cannot_have_the_same_name(page: Page, base_url: str) -> None:
    """Covers: KAL-INS-007"""
    seed_institution("mBank")
    institutions = InstitutionsPage(page, base_url)
    institutions.open_add()
    institutions.field("Name *").fill("mBank")
    institutions.save()

    expect(
        institutions.dialog.get_by_text('An institution named "mBank" already exists.')
    ).to_be_visible()
    expect(institutions.field("Name *")).to_have_attribute("aria-invalid", "true")
    institutions.dialog.get_by_role("button", name="Cancel").click()
    expect(institutions.dialog).to_have_count(0)
    expect(institutions.card("mBank")).to_have_count(1)
    assert len(_named("mBank")) == 1


def test_upload_a_logo_when_adding_an_institution(
    page: Page, base_url: str, tmp_path: Path
) -> None:
    """Covers: KAL-INS-009"""
    picture = tmp_path / "revolut.png"
    picture.write_bytes(_PNG_1x1)
    institutions = InstitutionsPage(page, base_url)
    institutions.open_add()
    institutions.field("Name *").fill("Revolut")
    institutions.choose_logo(picture)
    expect(institutions.logo_preview).to_be_visible()
    institutions.save_and_close()

    expect(institutions.logo("Revolut")).to_be_visible()


def test_replace_and_remove_a_logo(page: Page, base_url: str, tmp_path: Path) -> None:
    """Covers: KAL-INS-011"""
    first, second = tmp_path / "first.png", tmp_path / "second.svg"
    first.write_bytes(_PNG_1x1)
    second.write_bytes(_SVG)
    seed_institution("Revolut")
    institutions = InstitutionsPage(page, base_url)
    expect(institutions.logo("Revolut")).to_have_count(0)
    institutions.open_edit("Revolut")
    # With the keyboard: the button opens the file list and does not save the form.
    with page.expect_file_chooser() as chooser:
        institutions.dialog.get_by_role("button", name="Upload logo").press("Enter")
    chooser.value.set_files(first)
    institutions.save_and_close()
    before = institutions.logo("Revolut").get_attribute("src")

    institutions.open_edit("Revolut")
    institutions.choose_logo(second)
    expect(institutions.logo_preview).to_be_visible()
    institutions.save_and_close()
    # Another address, so that the browser does not show the picture it kept.
    expect(institutions.logo("Revolut")).not_to_have_attribute("src", before or "")
    # `decode` waits for the picture and fails when there is none; the first was 1x1.
    width = institutions.logo("Revolut").evaluate(
        "async (img) => { await img.decode(); return img.naturalWidth; }"
    )
    assert width == 90

    institutions.open_edit("Revolut")
    institutions.dialog.get_by_role("button", name="Remove logo").click()
    institutions.save_and_close()
    expect(institutions.logo("Revolut")).to_have_count(0)
    assert [found["has_logo"] for found in _named("Revolut")] == [False]


def test_a_logo_that_cannot_be_used_is_refused_at_its_field(
    page: Page, base_url: str, tmp_path: Path
) -> None:
    """Covers: KAL-INS-012, KAL-INS-013

    What the name and the size say is known before anything is sent. What is inside
    only the server says: the institution is saved by then, and only once.
    """
    text, large, false, good = (
        tmp_path / name for name in ("notes.txt", "large.png", "false.png", "good.png")
    )
    text.write_bytes(b"notes")
    large.write_bytes(_PNG_1x1.ljust(2 * 1024 * 1024 + 1, b"0"))
    false.write_bytes(b"notes")
    good.write_bytes(_PNG_1x1)
    wrong_format = "This kind of file cannot be used here. Choose one of: SVG, PNG, JPG, WEBP."

    institutions = InstitutionsPage(page, base_url)
    institutions.open_add()
    institutions.field("Name *").fill("Revolut")
    institutions.choose_logo(text)
    expect(institutions.logo_field).to_contain_text(wrong_format)
    institutions.choose_logo(large)
    expect(institutions.logo_field).to_contain_text("This file is too large. The limit is 2 MB.")
    assert _named("Revolut") == []

    institutions.choose_logo(false)
    expect(institutions.logo_field).not_to_contain_text("too large")
    institutions.save()
    expect(institutions.logo_field).to_contain_text(wrong_format)
    expect(institutions.dialog).to_contain_text("Edit Institution")
    assert [found["has_logo"] for found in _named("Revolut")] == [False]

    institutions.choose_logo(good)
    institutions.save_and_close()
    expect(institutions.logo("Revolut")).to_be_visible()
    assert [found["has_logo"] for found in _named("Revolut")] == [True]


def test_an_institution_without_a_colour_is_blue_in_the_list_and_in_its_form(
    page: Page, base_url: str
) -> None:
    """Covers: KAL-INS-014"""
    seed_institution("Plain Bank")
    institutions = InstitutionsPage(page, base_url)
    expect(institutions.card("Plain Bank").get_by_text("P", exact=True)).to_have_css(
        "background-color", "rgb(25, 118, 210)"
    )
    institutions.open_edit("Plain Bank")
    expect(institutions.field("Color (hex)")).to_have_value("#1976d2")
