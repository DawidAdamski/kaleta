# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Category templates (the picker on the Categories page).

Covers: KAL-CTP-003, KAL-CTP-004, KAL-CTP-007

Page URL: /categories. Drives the template picker end to end: open it, tick a
template, preview the diff, apply it, and see the template's categories in the
tree. The engine itself is covered by the integration suite
(``tests/integration/test_category_templates.py``).
"""

from __future__ import annotations

from playwright.sync_api import Page, expect

from tests.e2e.seed_helpers import delete_categories_starting


def test_build_tree_from_template_picker(page: Page, base_url: str) -> None:
    """Covers: KAL-CTP-007

    Pick "Single", preview, apply — the template's "Housing" root (English, the
    e2e app's language) must then show in the category tree.
    """
    page.goto(f"{base_url}/categories")
    main = page.get_by_role("main")
    expect(main.get_by_text("Categories", exact=True).first).to_be_visible(timeout=10000)

    page.get_by_role("button", name="Load template").click()

    picker = page.get_by_role("dialog").filter(has_text="Build your tree from templates")
    expect(picker).to_be_visible(timeout=10000)
    picker.get_by_text("Single", exact=True).click()
    picker.get_by_role("button", name="Preview").click()

    preview = page.get_by_role("dialog").filter(has_text="Preview changes")
    expect(preview).to_be_visible(timeout=10000)
    expect(preview.get_by_text("Housing", exact=True)).to_be_visible(timeout=10000)
    preview.get_by_role("button", name="Apply").click()

    expect(main.get_by_text("Housing", exact=True)).to_be_visible(timeout=10000)
    expect(main.get_by_text("Rent", exact=True)).to_be_visible(timeout=10000)


def test_a_named_copy_is_added_once(page: Page, base_url: str) -> None:
    """Covers: KAL-CTP-003, KAL-CTP-004

    Nothing ticked is refused. A car with a name makes a subtree of that name;
    asked for again, the preview has nothing to add and cannot be applied.
    """
    delete_categories_starting("Car: ")
    page.goto(f"{base_url}/categories")
    picker = page.get_by_role("dialog").filter(has_text="Build your tree from templates")
    preview = page.get_by_role("dialog").filter(has_text="Preview changes")

    page.get_by_role("button", name="Load template").click(timeout=20000)
    picker.get_by_role("button", name="Preview").click()
    expect(page.get_by_text("Tick at least one template.")).to_be_visible()

    for attempt in ("adds", "finds"):
        if attempt == "finds":
            page.get_by_role("button", name="Load template").click()
        expect(picker.get_by_role("checkbox", name="Car", exact=True)).not_to_be_checked()
        picker.get_by_role("checkbox", name="Car", exact=True).click()
        # The company takes a name too, and stands above the car.
        picker.get_by_placeholder("Name (e.g. Skoda)").last.fill("Skoda")
        picker.get_by_role("button", name="Preview").click()
        expect(preview.get_by_text("Car: Skoda", exact=True)).to_be_visible()
        apply = preview.get_by_role("button", name="Apply")
        if attempt == "adds":
            expect(preview).to_contain_text("Will add 7 categories")
            apply.click()
            expect(page.get_by_text("Added 7 categories.")).to_be_visible()
        else:
            expect(preview).to_contain_text("already exists")
            expect(apply).to_be_disabled()
            preview.get_by_role("button", name="Cancel").click()
    expect(page.locator(".k-cat-row").filter(has_text="Car: Skoda")).to_have_count(1)
    delete_categories_starting("Car: ")
