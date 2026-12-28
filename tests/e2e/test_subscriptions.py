# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Subscriptions Panel.

Page URL: /wizard/subscriptions

Covers: KAL-SUB-001, KAL-SUB-003, KAL-SUB-004, KAL-SUB-005, KAL-SUB-007,
KAL-SUB-008, KAL-SUB-011, KAL-SUB-012, KAL-REC-001, KAL-REC-002, KAL-WAC-002

``SubscriptionsPage`` holds every selector. The e2e family is shared by the
session, so each test names its own rows and never counts the whole page.
"""

from __future__ import annotations

import datetime
import re

from playwright.sync_api import Locator, Page, expect

from tests.e2e.seed_helpers import (
    get_or_seed_category,
    get_subscription,
    list_planned_transactions,
    seed_account,
    seed_category,
    seed_recurring_payee_charges,
    seed_subscription,
    seed_transaction,
)


class SubscriptionsPage:
    """The Subscriptions panel as a member uses it."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        page.goto(f"{base_url}/wizard/subscriptions")
        expect(self.add_button).to_be_visible(timeout=20000)

    @property
    def add_button(self) -> Locator:
        return self.page.get_by_role("button", name="Add subscription")

    @property
    def dialog(self) -> Locator:
        # Modal only: the old page keeps a seamless dialog of its own in the document.
        return self.page.locator(".q-dialog--modal")

    def section(self, heading: str) -> Locator:
        return self.page.locator(".q-card").filter(has=self.page.get_by_text(heading, exact=True))

    @property
    def current(self) -> Locator:
        return self.section("All subscriptions")

    @property
    def cancelled(self) -> Locator:
        return self.section("Cancelled")

    @property
    def detector(self) -> Locator:
        return self.section("Detected recurring charges")

    @property
    def by_category(self) -> Locator:
        return self.section("By category")

    def row(self, section: Locator, name: str, button: str) -> Locator:
        """The innermost block with the name and the button: one row of the list."""
        return (
            section.locator("div")
            .filter(has=self.page.get_by_text(name, exact=True))
            .filter(has=self.page.get_by_role("button", name=button, exact=True))
            .last
        )

    def subscription(self, name: str) -> Locator:
        return self.row(self.current, name, "Edit")

    def candidate(self, name: str) -> Locator:
        return self.row(self.detector, name, "Track")

    def monthly_total(self) -> str:
        header = self.page.get_by_text(re.compile(r"^.+ / month$")).first
        expect(header).to_be_visible(timeout=5000)
        return header.inner_text()

    def pick(self, label: str, option: str) -> None:
        self.dialog.get_by_label(label, exact=True).click()
        self.page.get_by_role("option", name=option, exact=True).click()

    def expect_saved(self) -> None:
        """A good save closes the dialog without a warning."""
        expect(self.dialog).to_be_hidden(timeout=5000)
        expect(self.page.locator(".q-notification.bg-warning")).to_have_count(0)


def test_subscriptions_listed_with_cadence_and_price(page: Page, base_url: str) -> None:
    """Covers: KAL-SUB-001

    Subscriptions panel lists each subscription with its price and billing cadence.
    """
    seed_subscription("Netflix SUB E2E", 49.99, cadence_days=30)
    seed_subscription("Domain SUB E2E", 120.00, cadence_days=365)

    panel = SubscriptionsPage(page, base_url)

    netflix = panel.subscription("Netflix SUB E2E")
    expect(netflix).to_contain_text("49.99", timeout=5000)
    expect(netflix).to_contain_text("Monthly")
    domain = panel.subscription("Domain SUB E2E")
    expect(domain).to_contain_text("120.00")
    expect(domain).to_contain_text("Yearly")


def test_track_detected_recurring_payment_as_subscription(page: Page, base_url: str) -> None:
    """Covers: KAL-SUB-003, KAL-SUB-008

    A detected Spotify charge opens the track dialog with "Music & audio"
    chosen as its purpose; tracking it lists it among the subscriptions.
    """
    account_id = seed_account("SUB Detect E2E")
    category_id = seed_category("SUB Streaming E2E")
    seed_recurring_payee_charges(account_id, category_id, "Spotify SUB E2E", 23.99, months=3)

    panel = SubscriptionsPage(page, base_url)
    panel.candidate("Spotify SUB E2E").get_by_role("button", name="Track", exact=True).click()

    expect(panel.dialog.get_by_text("Track as a subscription", exact=True)).to_be_visible()
    expect(panel.dialog.get_by_text("Music & audio", exact=True)).to_be_visible()
    panel.dialog.get_by_role("button", name="Track", exact=True).click()

    expect(panel.subscription("Spotify SUB E2E")).to_contain_text("23.99", timeout=5000)
    expect(panel.detector.get_by_text("Spotify SUB E2E", exact=True)).to_have_count(0)


def test_stable_monthly_payment_is_detected(page: Page, base_url: str) -> None:
    """Covers: KAL-REC-001

    Three consecutive months of a 49.99 payment to "Netflix" are listed in
    the Subscriptions panel's detected recurring charges as monthly, 49.99.
    """
    account_id = seed_account("REC Detect E2E")
    category_id = seed_category("REC Streaming E2E")
    seed_recurring_payee_charges(account_id, category_id, "Netflix", 49.99, months=3)

    panel = SubscriptionsPage(page, base_url)

    netflix = panel.candidate("Netflix")
    expect(netflix).to_contain_text("Monthly", timeout=5000)
    expect(netflix).to_contain_text("49.99")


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

    panel = SubscriptionsPage(page, base_url)
    panel.candidate("Netflix REC002 E2E").get_by_role(
        "button", name="Create planned transaction"
    ).click()

    expect(panel.detector.get_by_text("Netflix REC002 E2E", exact=True)).to_have_count(
        0, timeout=5000
    )
    [plan] = [p for p in list_planned_transactions() if p["name"] == "Netflix REC002 E2E"]
    assert plan["amount"] == "49.99"
    assert plan["frequency"] == "monthly"
    assert plan["interval"] == 1
    assert plan["account_id"] == account_id
    assert plan["payee_id"] == payee_id


def test_a_dismissed_detection_is_not_listed(page: Page, base_url: str) -> None:
    """Covers: KAL-REC-001

    "Not a subscription" hides a detected charge, also after a reload.
    """
    account_id = seed_account("REC Dismiss E2E")
    category_id = seed_category("REC Dismiss Cat E2E")
    seed_recurring_payee_charges(account_id, category_id, "Gazeta Dismiss E2E", 12.50, months=3)

    panel = SubscriptionsPage(page, base_url)
    panel.candidate("Gazeta Dismiss E2E").get_by_role("button", name="Not a subscription").click()

    expect(panel.detector.get_by_text("Gazeta Dismiss E2E", exact=True)).to_have_count(
        0, timeout=5000
    )
    page.reload()
    expect(panel.add_button).to_be_visible(timeout=20000)
    expect(panel.detector.get_by_text("Gazeta Dismiss E2E", exact=True)).to_have_count(0)


def _cancel(panel: SubscriptionsPage, name: str, effective_on: datetime.date | None) -> None:
    panel.subscription(name).get_by_role("button", name="Cancel", exact=True).click()
    date = panel.dialog.get_by_label("Cancelled as of")
    expect(date).to_have_value(datetime.date.today().isoformat())
    if effective_on is not None:
        date.fill(effective_on.isoformat())
    panel.dialog.get_by_role("button", name="Cancel subscription").click()


def test_cancel_as_of_today_moves_row_to_cancelled_section(page: Page, base_url: str) -> None:
    """Covers: KAL-SUB-004

    Once the cancellation date has come, the subscription moves to the
    cancelled section below the active list, from where it can come back.
    """
    seed_subscription("Netflix SUB004 E2E", 49.99, cadence_days=30)

    panel = SubscriptionsPage(page, base_url)
    _cancel(panel, "Netflix SUB004 E2E", None)

    gone = panel.row(panel.cancelled, "Netflix SUB004 E2E", "Reactivate")
    expect(gone).to_contain_text("Cancelled", timeout=5000)
    expect(panel.current.get_by_text("Netflix SUB004 E2E", exact=True)).to_have_count(0)

    gone.get_by_role("button", name="Reactivate").click()
    expect(panel.subscription("Netflix SUB004 E2E")).to_contain_text("Active", timeout=5000)


def test_cancel_as_of_future_date_keeps_row_active(page: Page, base_url: str) -> None:
    """Covers: KAL-SUB-004

    Until the cancellation date the subscription stays in the active list.
    """
    seed_subscription("Domain SUB004 E2E", 49.99, cadence_days=30)
    effective_on = datetime.date.today() + datetime.timedelta(days=10)

    panel = SubscriptionsPage(page, base_url)
    _cancel(panel, "Domain SUB004 E2E", effective_on)

    expect(panel.subscription("Domain SUB004 E2E")).to_contain_text(
        f"Cancels {effective_on.strftime('%d.%m.%Y')}", timeout=5000
    )


def test_mute_one_cycle_then_reactivate(page: Page, base_url: str) -> None:
    """Covers: KAL-SUB-012

    Muting a monthly subscription mutes it for its cadence; reactivating it
    makes it active again.
    """
    seed_subscription("Siłownia Mute E2E", 99.00, cadence_days=30)
    until = datetime.date.today() + datetime.timedelta(days=30)

    panel = SubscriptionsPage(page, base_url)
    panel.subscription("Siłownia Mute E2E").get_by_role("button", name="Mute one cycle").click()

    muted = panel.subscription("Siłownia Mute E2E")
    expect(muted).to_contain_text(f"Muted until {until.strftime('%d.%m.%Y')}", timeout=5000)
    expect(muted.get_by_role("button", name="Mute one cycle")).to_have_count(0)
    muted.get_by_role("button", name="Reactivate").click()
    expect(panel.subscription("Siłownia Mute E2E")).to_contain_text("Active", timeout=5000)


def test_delete_asks_first(page: Page, base_url: str) -> None:
    """Delete asks first: Cancel keeps the subscription, Delete removes it."""
    seed_subscription("Czasopismo Delete E2E", 15.00, cadence_days=30)

    panel = SubscriptionsPage(page, base_url)
    row = panel.subscription("Czasopismo Delete E2E")
    row.get_by_role("button", name="Delete").click()
    expect(panel.dialog).to_contain_text("Czasopismo Delete E2E")
    panel.dialog.get_by_role("button", name="Cancel").click()
    expect(panel.dialog).to_be_hidden()
    expect(row).to_be_visible()

    row.get_by_role("button", name="Delete").click()
    panel.dialog.get_by_role("button", name="Delete").click()
    expect(panel.current.get_by_text("Czasopismo Delete E2E", exact=True)).to_have_count(
        0, timeout=5000
    )


def test_filing_under_a_purpose_moves_the_history(page: Page, base_url: str) -> None:
    """Covers: KAL-SUB-005, KAL-SUB-007

    A subscription whose three past charges are filed elsewhere is filed
    under "Streaming": the page reports the three charges first, and after
    "Move charges" they show in the Streaming group with their total.
    """
    account_id = seed_account("SUB007 Account E2E")
    elsewhere = get_or_seed_category("SUB007 Elsewhere E2E")
    today = datetime.date.today()
    for months_ago in range(3):
        seed_transaction(
            account_id,
            elsewhere,
            19.99,
            date=today - datetime.timedelta(days=30 * months_ago),
            description="Kinoteka SUB007 E2E",
        )
    seed_subscription("Kinoteka SUB007 E2E", 19.99, cadence_days=30)

    panel = SubscriptionsPage(page, base_url)
    panel.subscription("Kinoteka SUB007 E2E").get_by_role("button", name="Edit").click()
    expect(panel.dialog.get_by_text("Edit subscription", exact=True)).to_be_visible()
    panel.pick("Category (optional)", "Streaming")
    panel.dialog.get_by_role("button", name="Save").click()

    expect(panel.dialog.get_by_text("Move the history?", exact=True)).to_be_visible(timeout=5000)
    expect(panel.dialog).to_contain_text('Found 3 matching charges. Move them to "Streaming"?')
    panel.dialog.get_by_role("button", name="Move charges").click()

    expect(panel.dialog).to_be_hidden(timeout=5000)
    expect(panel.by_category.get_by_text(re.compile(r"^Streaming · "))).to_be_visible(timeout=5000)


def test_add_yearly_subscription(page: Page, base_url: str) -> None:
    """Covers: KAL-SUB-011

    A new subscription saved with cadence 365 is created and listed as yearly.
    """
    panel = SubscriptionsPage(page, base_url)
    panel.add_button.click()
    expect(panel.dialog.get_by_text("New subscription", exact=True)).to_be_visible(timeout=5000)
    panel.dialog.get_by_label("Name", exact=True).fill("Domain renewal SUB011 E2E")
    panel.dialog.get_by_label("Amount", exact=True).fill("120.00")
    cadence = panel.dialog.get_by_label("Cadence (days)", exact=True)
    cadence.fill("365")
    cadence.blur()
    panel.dialog.get_by_role("button", name="Save").click()

    panel.expect_saved()
    expect(panel.subscription("Domain renewal SUB011 E2E")).to_contain_text("Yearly", timeout=5000)


def test_edit_subscription_cadence(page: Page, base_url: str) -> None:
    """Covers: KAL-SUB-011

    "Disney+" of 49.99 every 30 days, edited to 599.90 every 365 days, saves
    without a warning, is listed as yearly, and still counts 49.99 a month.
    The e2e database is shared by the session, so the header's total holds
    other tests' subscriptions too: 49.99 a month before the edit and
    599.90 / 12 = 49.99 after it leave the header exactly where it was.
    """
    sub_id = seed_subscription("Disney+ SUB011 E2E", 49.99, cadence_days=30)
    panel = SubscriptionsPage(page, base_url)
    before = panel.monthly_total()

    panel.subscription("Disney+ SUB011 E2E").get_by_role("button", name="Edit").click()
    expect(panel.dialog.get_by_text("Edit subscription", exact=True)).to_be_visible(timeout=5000)
    panel.dialog.get_by_label("Amount", exact=True).fill("599.90")
    cadence = panel.dialog.get_by_label("Cadence (days)", exact=True)
    cadence.fill("365")
    cadence.blur()
    panel.dialog.get_by_role("button", name="Save").click()

    panel.expect_saved()
    expect(panel.subscription("Disney+ SUB011 E2E")).to_contain_text("Yearly", timeout=5000)
    saved = get_subscription(sub_id)
    assert saved["cadence_days"] == 365
    assert saved["amount"] == "599.90"
    assert panel.monthly_total() == before


def test_a_focus_link_marks_its_subscription(page: Page, base_url: str) -> None:
    """Covers: KAL-WAC-002

    The "Needs attention" link opens the panel scrolled to the subscription,
    and marks it.
    """
    sub_id = seed_subscription("Prasa Focus E2E", 29.00, cadence_days=30)

    page.goto(f"{base_url}/wizard/subscriptions?focus={sub_id}")
    row = page.locator(f"#subscription-{sub_id}")

    expect(row).to_have_attribute("aria-current", "true", timeout=20000)
    expect(row).to_contain_text("Prasa Focus E2E")
    expect(row).to_be_in_viewport()
    expect(page.locator('[aria-current="true"][id^="subscription-"]')).to_have_count(1)


def test_a_refused_save_stands_at_its_field(page: Page, base_url: str) -> None:
    """Covers: KAL-SUB-011

    A blank name, then a cadence of 1.5, are refused at their fields; the
    dialog stays open, and Escape closes it without saving.
    """
    panel = SubscriptionsPage(page, base_url)
    panel.add_button.click()
    panel.dialog.get_by_label("Name", exact=True).fill("   ")
    panel.dialog.get_by_label("Amount", exact=True).fill("10.00")
    panel.dialog.get_by_label("Cadence (days)", exact=True).fill("1.5")
    panel.dialog.get_by_label("Cadence (days)", exact=True).press("Enter")

    expect(panel.dialog.get_by_text("A subscription needs a name.")).to_be_visible(timeout=5000)
    panel.dialog.get_by_label("Name", exact=True).fill("Rower Refused E2E")
    panel.dialog.get_by_label("Name", exact=True).press("Enter")
    expect(panel.dialog.get_by_text("Cadence must be a whole number of days.")).to_be_visible(
        timeout=5000
    )
    expect(panel.dialog.get_by_text("A subscription needs a name.")).to_have_count(0)
    page.keyboard.press("Escape")
    expect(panel.dialog).to_be_hidden()
