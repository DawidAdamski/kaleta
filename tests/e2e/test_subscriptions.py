# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Subscriptions Panel.

Page URL: /wizard/subscriptions
"""

from __future__ import annotations

import datetime
import re

from playwright.sync_api import Page, expect

from tests.e2e.seed_helpers import (
    get_subscription,
    list_planned_transactions,
    seed_account,
    seed_category,
    seed_recurring_payee_charges,
    seed_subscription,
)


def test_subscriptions_listed_with_cadence_and_price(page: Page, base_url: str) -> None:
    """Covers: KAL-SUB-001

    Subscriptions panel lists each subscription with its price and billing cadence.
    """
    seed_subscription("Netflix SUB E2E", 49.99, cadence_days=30)
    seed_subscription("Domain SUB E2E", 120.00, cadence_days=365)

    page.goto(f"{base_url}/wizard/subscriptions")
    expect(page.get_by_role("main").get_by_text("Subscriptions", exact=True).first).to_be_visible(
        timeout=5000
    )

    active_section = page.locator(".q-card").filter(has_text="All subscriptions")
    expect(active_section.get_by_text("Netflix SUB E2E", exact=True).first).to_be_visible(
        timeout=5000
    )
    expect(active_section.get_by_text("Domain SUB E2E", exact=True).first).to_be_visible(
        timeout=5000
    )
    expect(active_section.get_by_text("49.99").first).to_be_visible(timeout=5000)
    expect(active_section.get_by_text("120.00").first).to_be_visible(timeout=5000)
    expect(page.get_by_text(re.compile(r"Netflix SUB E2E.*Monthly"))).to_be_visible(timeout=5000)
    expect(page.get_by_text(re.compile(r"Domain SUB E2E.*Yearly"))).to_be_visible(timeout=5000)


def test_track_detected_recurring_payment_as_subscription(page: Page, base_url: str) -> None:
    """Covers: KAL-SUB-003

    A detected recurring payment can be confirmed from the detector and appears
    in the subscriptions list.
    """
    account_id = seed_account("SUB Detect E2E")
    category_id = seed_category("SUB Streaming E2E")
    seed_recurring_payee_charges(
        account_id,
        category_id,
        "Spotify SUB E2E",
        23.99,
        months=3,
    )

    page.goto(f"{base_url}/wizard/subscriptions")
    expect(page.get_by_text("Detected recurring charges", exact=True)).to_be_visible(timeout=5000)

    # The candidate's own row, not the card around the list: the card holds
    # every candidate the earlier files' charges produced, each with a Track
    # button. Rows nest, and document order puts the innermost match last.
    spotify_row = (
        page.locator(".nicegui-row")
        .filter(has=page.get_by_text("Spotify SUB E2E", exact=True))
        .filter(has=page.get_by_role("button", name="Track"))
        .last
    )
    expect(spotify_row.get_by_text("Spotify SUB E2E", exact=True)).to_be_visible(timeout=5000)
    spotify_row.get_by_role("button", name="Track").click()

    confirm = page.get_by_role("dialog")
    if confirm.get_by_text("Track as a subscription", exact=True).is_visible(timeout=2000):
        confirm.get_by_role("button", name="Track").click()

    expect(page.get_by_text("Spotify SUB E2E", exact=True)).to_be_visible(timeout=5000)
    expect(page.get_by_text("23.99").first).to_be_visible(timeout=5000)


def test_stable_monthly_payment_is_detected(page: Page, base_url: str) -> None:
    """Covers: KAL-REC-001

    Three consecutive months of a 49.99 payment to "Netflix" are listed in
    the Subscriptions panel's detected recurring charges as monthly, 49.99.
    """
    account_id = seed_account("REC Detect E2E")
    category_id = seed_category("REC Streaming E2E")
    seed_recurring_payee_charges(account_id, category_id, "Netflix", 49.99, months=3)

    page.goto(f"{base_url}/wizard/subscriptions")
    detector = page.locator(".q-card").filter(has_text="Detected recurring charges")
    expect(detector).to_be_visible(timeout=5000)

    netflix_row = detector.locator(".nicegui-row").filter(
        has=page.get_by_text("Netflix", exact=True)
    )
    expect(netflix_row).to_have_count(1, timeout=5000)
    expect(netflix_row).to_contain_text("Monthly")
    expect(netflix_row).to_contain_text("49.99")


def test_detection_becomes_planned_transaction(page: Page, base_url: str) -> None:
    """Covers: KAL-REC-002

    "Create planned transaction" on a detected "Netflix 49.99 monthly"
    creates a monthly planned transaction for 49.99, and the detection is
    no longer listed.
    """
    account_id = seed_account("REC002 Plan E2E")
    category_id = seed_category("REC002 Streaming E2E")
    payee_id = seed_recurring_payee_charges(
        account_id, category_id, "Netflix REC002 E2E", 49.99, months=3
    )

    page.goto(f"{base_url}/wizard/subscriptions")
    detector = page.locator(".q-card").filter(has_text="Detected recurring charges")
    row = detector.locator(".nicegui-row").filter(
        has=page.get_by_text("Netflix REC002 E2E", exact=True)
    )
    expect(row).to_have_count(1, timeout=5000)
    row.get_by_role("button", name="Create planned transaction").click()

    # The page reloads after creating the plan, which also drops the toast.
    detector = page.locator(".q-card").filter(has_text="Detected recurring charges")
    expect(detector).to_be_visible(timeout=5000)
    expect(detector.get_by_text("Netflix REC002 E2E", exact=True)).to_have_count(0, timeout=5000)

    [plan] = [p for p in list_planned_transactions() if p["name"] == "Netflix REC002 E2E"]
    assert plan["amount"] == "49.99"
    assert plan["frequency"] == "monthly"
    assert plan["interval"] == 1
    assert plan["account_id"] == account_id
    assert plan["payee_id"] == payee_id


def _open_cancel_dialog(page: Page, base_url: str, name: str) -> None:
    page.goto(f"{base_url}/wizard/subscriptions")
    current = page.locator(".q-card").filter(has_text="All subscriptions")
    row = current.locator(".nicegui-row").filter(has=page.get_by_text(name, exact=True)).last
    expect(row).to_be_visible(timeout=5000)
    # Icon-only button: Quasar marks the icon aria-hidden, so match the glyph.
    row.locator("button").filter(
        has=page.locator(".q-icon", has_text=re.compile(r"^cancel$"))
    ).click()
    expect(page.get_by_text("Cancelled as of").first).to_be_visible(timeout=5000)


def test_cancel_as_of_today_moves_row_to_cancelled_section(page: Page, base_url: str) -> None:
    """Covers: KAL-SUB-004

    Once the cancellation date has come, the subscription moves to the
    cancelled section below the active list.
    """
    seed_subscription("Netflix SUB004 E2E", 49.99, cadence_days=30)

    _open_cancel_dialog(page, base_url, "Netflix SUB004 E2E")
    page.get_by_role("dialog").get_by_role("button", name="Cancel subscription").click()

    cancelled = page.locator(".q-card").filter(
        has=page.locator(".k-heading", has_text=re.compile(r"^Cancelled$"))
    )
    expect(cancelled.get_by_text("Netflix SUB004 E2E", exact=True)).to_be_visible(timeout=5000)
    current = page.locator(".q-card").filter(has_text="All subscriptions")
    expect(current.get_by_text("Netflix SUB004 E2E", exact=True)).to_have_count(0)


def test_cancel_as_of_future_date_keeps_row_active(page: Page, base_url: str) -> None:
    """Covers: KAL-SUB-004

    Until the cancellation date the subscription stays in the active list.
    """
    seed_subscription("Domain SUB004 E2E", 49.99, cadence_days=30)
    effective_on = datetime.date.today() + datetime.timedelta(days=10)

    _open_cancel_dialog(page, base_url, "Domain SUB004 E2E")
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Cancelled as of").fill(effective_on.isoformat())
    dialog.get_by_role("button", name="Cancel subscription").click()

    current = page.locator(".q-card").filter(has_text="All subscriptions")
    expect(current.get_by_text(f"Cancels {effective_on.strftime('%d.%m.%Y')}").first).to_be_visible(
        timeout=5000
    )
    expect(current.get_by_text("Domain SUB004 E2E", exact=True)).to_be_visible(timeout=5000)


def _monthly_header(page: Page) -> str:
    header = page.get_by_text(re.compile(r"^.+ / month$")).first
    expect(header).to_be_visible(timeout=5000)
    return header.inner_text()


def _expect_saved_without_warning(page: Page) -> None:
    """A failed save keeps the dialog open behind a warning toast; a good one reloads."""
    expect(page.get_by_role("dialog")).to_be_hidden(timeout=5000)
    expect(page.locator(".q-notification").filter(has_text="invalid literal")).to_have_count(0)
    expect(page.locator(".q-notification.bg-warning")).to_have_count(0)


def test_add_yearly_subscription(page: Page, base_url: str) -> None:
    """Covers: KAL-SUB-011

    A new subscription saved with cadence 365 - typed into the field, so the
    widget holds 365.0 - is created and listed as yearly.
    """
    page.goto(f"{base_url}/wizard/subscriptions")
    page.get_by_role("button", name="Add subscription").click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_text("New subscription", exact=True)).to_be_visible(timeout=5000)
    dialog.get_by_label("Name", exact=True).fill("Domain renewal SUB011 E2E")
    dialog.get_by_label("Amount", exact=True).fill("120.00")
    cadence = dialog.get_by_label("Cadence (days)", exact=True)
    cadence.fill("365")
    cadence.blur()  # NiceGUI sanitises on blur: the value becomes the float 365.0
    dialog.get_by_role("button", name="Save").click()

    _expect_saved_without_warning(page)
    expect(page.get_by_text(re.compile(r"Domain renewal SUB011 E2E.*Yearly"))).to_be_visible(
        timeout=5000
    )


def test_edit_subscription_cadence(page: Page, base_url: str) -> None:
    """Covers: KAL-SUB-011

    "Disney+" of 49.99 every 30 days, edited to 599.90 every 365 days, saves
    without a warning, is listed as yearly, and still counts 49.99 a month.
    The e2e database is shared by the session, so the header's total holds
    other tests' subscriptions too: 49.99 a month before the edit and
    599.90 / 12 = 49.99 after it leave the header exactly where it was.
    """
    sub_id = seed_subscription("Disney+ SUB011 E2E", 49.99, cadence_days=30)
    page.goto(f"{base_url}/wizard/subscriptions")
    before = _monthly_header(page)

    current = page.locator(".q-card").filter(has_text="All subscriptions")
    row = (
        current.locator(".nicegui-row")
        .filter(has=page.get_by_text("Disney+ SUB011 E2E", exact=True))
        .last
    )
    expect(row).to_be_visible(timeout=5000)
    # Icon-only button: Quasar marks the icon aria-hidden, so match the glyph.
    row.locator("button").filter(
        has=page.locator(".q-icon", has_text=re.compile(r"^edit$"))
    ).click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_text("Edit subscription", exact=True)).to_be_visible(timeout=5000)
    dialog.get_by_label("Amount", exact=True).fill("599.90")
    cadence = dialog.get_by_label("Cadence (days)", exact=True)
    cadence.fill("365")
    cadence.blur()
    dialog.get_by_role("button", name="Save").click()

    _expect_saved_without_warning(page)
    expect(page.get_by_text(re.compile(r"Disney\+ SUB011 E2E.*Yearly"))).to_be_visible(timeout=5000)
    saved = get_subscription(sub_id)
    assert saved["cadence_days"] == 365
    assert saved["amount"] == "599.90"
    assert _monthly_header(page) == before
