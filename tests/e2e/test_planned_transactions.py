# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Planned and Recurring Transactions.

Maps scenarios from docs/bdd.md — Feature: Planned and Recurring Transactions:
the ledger's upcoming rows and the Payment Calendar. The list at /planned is
in test_planned_page.py.
"""

from __future__ import annotations

import datetime
import re

from playwright.sync_api import Page, expect

from tests.e2e.ledger import filter_ledger_by_account, search_ledger
from tests.e2e.seed_helpers import (
    count_transactions,
    delete_planned_transaction,
    seed_account,
    seed_category,
    seed_planned_transaction,
    seed_subscription,
)


def _day_heading(date: datetime.date) -> str:
    """ "Tuesday 15 September" — what the day sheet heads itself with.

    Built from the date under test rather than read off the page, and
    asserted whole: `to_contain_text("1")` is true of "14" as well.
    """
    return f"{date.strftime('%A')} {date.day} {date.strftime('%B')}"


# ---------------------------------------------------------------------------
# Scenario: Upcoming planned occurrences in the Transactions list
# ---------------------------------------------------------------------------

UPCOMING_CARD = "Upcoming planned transactions"


def _set_upcoming_window(page: Page, base_url: str, option: str) -> None:
    """Pick one of Off / 7 days / 30 days on Settings → Features.

    Every e2e test shares one browser session, so it shares one
    ``app.storage.user`` too: a test that moves this knob has to put it back
    where it found it, or the next test reads a window it never asked for.
    """
    page.goto(f"{base_url}/settings")
    page.get_by_role("tab", name="Features").click()
    card = page.locator(".q-card").filter(has_text=UPCOMING_CARD)
    expect(card).to_be_visible(timeout=10000)
    card.get_by_role("button", name=option, exact=True).click()
    expect(page.get_by_text("Settings saved").first).to_be_visible(timeout=5000)


def _ledger_row(page: Page, text: str):
    return page.locator(".q-table tbody tr").filter(has_text=text)


def test_upcoming_planned_row_heads_the_ledger(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-011"""
    acc_id = seed_account("PKO Main Upcoming Shown")
    seed_planned_transaction(
        name="Netflix Upcoming Test",
        amount=49,
        account_id=acc_id,
        frequency="weekly",
        is_active=True,
        start_date=datetime.date.today() + datetime.timedelta(days=3),
    )

    page.goto(f"{base_url}/transactions")
    search_ledger(page, "Netflix Upcoming Test")

    row = _ledger_row(page, "Netflix Upcoming Test")
    expect(row).to_have_count(1, timeout=10000)
    expect(row).to_have_class(re.compile(r"k-planned-row"))
    expect(row.get_by_text("Planned", exact=True)).to_be_visible()
    expect(row.get_by_text("In 3 days", exact=True)).to_be_visible()
    # A promise cannot be ticked for deletion — its id names no transaction.
    expect(row.locator(".q-checkbox")).to_have_count(0)
    # Nothing recorded matches this search, but the table is not empty: the
    # count under it has to say which kind of row the reader is looking at.
    expect(page.get_by_text("No recorded transactions — 1 upcoming planned row")).to_be_visible()


def test_upcoming_rows_are_hidden_when_the_window_is_off(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-012"""
    acc_id = seed_account("PKO Main Upcoming Off")
    seed_planned_transaction(
        name="Netflix Off Test",
        amount=49,
        account_id=acc_id,
        frequency="weekly",
        is_active=True,
        start_date=datetime.date.today() + datetime.timedelta(days=3),
    )

    _set_upcoming_window(page, base_url, "Off")
    try:
        page.goto(f"{base_url}/transactions")
        search_ledger(page, "Netflix Off Test")
        expect(_ledger_row(page, "Netflix Off Test")).to_have_count(0, timeout=10000)
    finally:
        _set_upcoming_window(page, base_url, "7 days")


def test_the_account_filter_applies_to_upcoming_rows(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-021"""
    token = "UpcomingAccountE2E"
    mine = f"PKO Main {token}"
    theirs = f"mBank Savings {token}"
    mine_id = seed_account(mine)
    theirs_id = seed_account(theirs)
    due = datetime.date.today() + datetime.timedelta(days=3)
    seed_planned_transaction(
        name=f"Netflix {token}",
        amount=49,
        account_id=mine_id,
        frequency="weekly",
        start_date=due,
    )
    seed_planned_transaction(
        name=f"Spotify {token}",
        amount=23,
        account_id=theirs_id,
        frequency="weekly",
        start_date=due,
    )

    page.goto(f"{base_url}/transactions")
    search_ledger(page, token)
    expect(page.locator(".q-table tbody tr")).to_have_count(2, timeout=10000)

    filter_ledger_by_account(page, mine)

    expect(_ledger_row(page, f"Netflix {token}")).to_have_count(1, timeout=10000)
    expect(_ledger_row(page, f"Spotify {token}")).to_have_count(0)


def test_clicking_an_upcoming_row_opens_the_plan_behind_it(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-022"""
    acc_id = seed_account("PKO Main Upcoming Click")
    seed_planned_transaction(
        name="Netflix Click Test",
        amount=49,
        account_id=acc_id,
        frequency="weekly",
        start_date=datetime.date.today() + datetime.timedelta(days=3),
    )

    page.goto(f"{base_url}/transactions")
    search_ledger(page, "Netflix Click Test")

    _ledger_row(page, "Netflix Click Test").click()

    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_text("Upcoming planned transaction", exact=True)).to_be_visible(
        timeout=5000
    )
    expect(dialog.get_by_text("Netflix Click Test", exact=True)).to_be_visible()
    # The ledger's own editor must stay shut — an occurrence is not a row to edit.
    expect(dialog.get_by_text("Edit Transaction", exact=True)).to_have_count(0)

    dialog.get_by_role("button", name="Open in Planned Transactions").click()
    page.wait_for_url(lambda url: url.endswith("/planned"), timeout=10000)
    expect(page.get_by_text("Netflix Click Test").first).to_be_visible(timeout=10000)


def test_a_row_whose_plan_is_gone_says_so(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-025"""
    acc_id = seed_account("PKO Main Upcoming Stale")
    plan_id = seed_planned_transaction(
        name="Netflix Stale Test",
        amount=49,
        account_id=acc_id,
        frequency="weekly",
        start_date=datetime.date.today() + datetime.timedelta(days=3),
    )

    page.goto(f"{base_url}/transactions")
    search_ledger(page, "Netflix Stale Test")
    row = _ledger_row(page, "Netflix Stale Test")
    expect(row).to_have_count(1, timeout=10000)

    # The plan goes while the row is still on screen — the click that follows
    # has nothing left to open.
    assert delete_planned_transaction(plan_id) is True

    row.click()
    expect(page.get_by_text("That planned transaction no longer exists.").first).to_be_visible(
        timeout=5000
    )
    expect(page.get_by_text("Upcoming planned transaction", exact=True)).to_have_count(0)


# ---------------------------------------------------------------------------
# Scenario: Auto-post on start is off by default
# ---------------------------------------------------------------------------


def test_auto_post_due_off_by_default(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-018"""
    page.goto(f"{base_url}/settings")
    page.get_by_role("tab", name="Features").click()
    switch = page.get_by_text("Auto-post due planned transactions on start")
    expect(switch).to_be_visible(timeout=5000)
    # Quasar switch: aria-checked false when off
    switch_input = page.locator(".q-toggle").filter(
        has_text="Auto-post due planned transactions on start"
    )
    expect(switch_input).to_be_visible()
    checked = switch_input.locator("input").get_attribute("aria-checked")
    assert checked in (None, "false")


# ---------------------------------------------------------------------------
# Scenario: Overdue occurrences are listed in a strip above the calendar
# ---------------------------------------------------------------------------


def test_overdue_strip_above_the_calendar_grid(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-020

    The overdue list used to hang off the day-1 cell, so an item three weeks
    late was invisible until the user clicked a day it had nothing to do with.
    It reads as one line now (artboard `3c`): what is late, since when, for
    how much, and one button that clears exactly the items it names.
    """
    today = datetime.date.today()
    first_of_month = today.replace(day=1)
    due = first_of_month - datetime.timedelta(days=5)
    acc_id = seed_account("PKO Main Calendar Overdue")
    seed_planned_transaction(
        name="Prad Zalegly",
        amount=210,
        account_id=acc_id,
        frequency="once",
        is_active=True,
        start_date=due,
    )

    page.goto(f"{base_url}/payment-calendar")

    strip = page.locator(".k-overdue-strip")
    expect(strip).to_be_visible(timeout=10000)
    expect(strip).to_contain_text("Prad Zalegly")
    # Since when, so "overdue" is a point in time and not just a flag.
    expect(strip).to_contain_text(f"Overdue since {due.strftime('%d.%m')}")

    # One button, naming how many items it will post — and posting exactly
    # those. The suite shares one database, so other tests' overdue items may
    # be listed beside this one; the count is read off the button itself.
    # Each item also carries its own "More actions" menu (link or skip,
    # KAL-PLN-034/036); the one button that posts is the one named "Post N".
    post = strip.get_by_role("button", name=re.compile(r"^Post \d+$"))
    expect(post).to_have_count(1)
    expect(post).to_be_visible()
    label = post.inner_text().strip()
    assert re.fullmatch(r"Post \d+", label), label
    listed = strip.locator(".k-overdue-text").count()
    assert label == f"Post {listed}", (label, listed)

    # Exactly those: this account holds one overdue plan and nothing else, so
    # one press has to leave exactly one new row on it.
    before = count_transactions(acc_id)

    # Posting works from the strip itself — no day has to be opened first.
    post.click()

    # Every item the button named is posted, so nothing is left to be late
    # and the strip goes with its last row — not only the one this test
    # seeded. That is the whole of "posts exactly the items it names": the
    # named ones all go, and the count on this account shows no others did.
    expect(page.locator(".k-overdue-strip")).to_have_count(0, timeout=10000)
    expect(page.locator('[data-kpi="overdue"]')).to_have_text("0")
    assert count_transactions(acc_id) == before + 1
    # And it says how many it posted, in the number it had promised.
    expect(page.get_by_text(f"Posted {listed} due occurrence(s).")).to_be_visible()


def test_a_days_totals_count_its_subscription_charges(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-027

    The cell in the grid always counted a day's projected charges and the
    sheet did not, so a day drawn -12.99 opened onto Out 0.00 — the screen
    disagreeing with itself about the same day.

    The 2nd, because it is a day no other test in this file seeds: the
    figures below are the charge alone, which is what makes them literals.
    """
    today = datetime.date.today()
    second = today.replace(day=2)
    seed_subscription("iCloud Calendar E2E", 12.99, 30, first_seen_at=second)

    page.goto(f"{base_url}/payment-calendar")
    cell = page.locator(f'[data-day="{second.isoformat()}"]')
    expect(cell).to_be_visible(timeout=10000)
    expect(cell).to_contain_text("-12.99")

    cell.click()
    panel = page.locator(".k-day-panel")
    expect(panel.locator(".k-card-title")).to_have_text(_day_heading(second), timeout=5000)
    expect(panel).to_contain_text("-12.99")
    # In, Out and Net, in that order and each with its own figure: nothing
    # came in, 12.99 went out, and the day is 12.99 down. A substring of the
    # whole row would pass on any arrangement of the same three numbers.
    totals = panel.locator(".k-hairline-bottom")
    expect(totals).to_have_text(re.compile(r"In\s*\+0\.00\s*Out\s*-12\.99\s*Net\s*-12\.99"))


def test_the_day_sheet_sits_beside_the_month(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-026

    The sheet used to slide in from the right and cover the grid it was
    about, so the one comparison the screen exists for — this day against
    the ones around it — could not be made while it was open.
    """
    page.goto(f"{base_url}/payment-calendar")

    panel = page.locator(".k-day-panel")
    grid = page.locator(".k-cal-day").first
    expect(panel).to_be_visible(timeout=10000)
    expect(grid).to_be_visible()

    today = datetime.date.today()
    expect(panel.locator(".k-card-title")).to_have_text(_day_heading(today))
    for label in ("In", "Out", "Net"):
        expect(panel.get_by_text(label, exact=True)).to_be_visible()

    # Beside, not over: the two occupy different columns of the same row.
    panel_box = panel.bounding_box()
    grid_box = page.locator(".k-cal-day").first.bounding_box()
    assert panel_box is not None and grid_box is not None
    assert grid_box["x"] + grid_box["width"] <= panel_box["x"], (grid_box, panel_box)

    # Another day moves the sheet, and the grid stays where it is. By its
    # own `data-day`, not by its text: a cell reading "21" or "1 400"
    # contains "1" too, and which of them came first was luck.
    other = today.replace(day=1 if today.day != 1 else 2)
    page.locator(f'[data-day="{other.isoformat()}"]').click()
    expect(panel.locator(".k-card-title")).to_have_text(_day_heading(other), timeout=10000)
    expect(page.locator(".k-cal-day").first).to_be_visible()

    # Closing it gives the grid the page. The panel is redrawn whenever a
    # day is picked, so the close icon is looked up after that redraw has
    # landed rather than before it.
    close = panel.locator("i", has_text="close").first
    expect(close).to_be_visible(timeout=10000)
    close.click()
    expect(panel).to_be_hidden(timeout=10000)
    expect(page.locator(".k-cal-day").first).to_be_visible()


def test_record_or_skip_an_upcoming_payment_from_the_ledger(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-037"""
    acc_id = seed_account("PKO Main Upcoming Record")
    food = seed_category("Streaming Upcoming Record")
    due = datetime.date.today() + datetime.timedelta(days=3)
    seed_planned_transaction(
        name="Netflix Record Test",
        amount=49,
        account_id=acc_id,
        category_id=food,
        frequency="weekly",
        start_date=due,
    )
    seed_planned_transaction(
        name="Netflix Record Skip",
        amount=23,
        account_id=acc_id,
        category_id=food,
        frequency="weekly",
        start_date=due,
    )
    before = count_transactions(acc_id)

    page.goto(f"{base_url}/transactions")
    search_ledger(page, "Netflix Record")
    expect(_ledger_row(page, "Netflix Record Test")).to_have_count(1, timeout=10000)

    _ledger_row(page, "Netflix Record Test").click()
    page.get_by_role("dialog").get_by_role("button", name="Record it").click()
    form = page.get_by_role("dialog").filter(has=page.get_by_label("Amount"))
    expect(form.get_by_label("Amount")).to_have_value("49.00", timeout=10000)
    expect(form).to_contain_text("PKO Main Upcoming Record")
    expect(form.get_by_role("combobox", name="Category")).to_have_value("Streaming Upcoming Record")
    form.get_by_role("button", name="Save", exact=True).click()
    expect(form).to_have_count(0, timeout=10000)
    recorded = _ledger_row(page, "Netflix Record Test")
    expect(recorded).to_have_count(1, timeout=10000)
    expect(recorded).not_to_have_class(re.compile(r"k-planned-row"))
    assert count_transactions(acc_id) == before + 1

    _ledger_row(page, "Netflix Record Skip").click()
    page.get_by_role("dialog").get_by_role("button", name="Skip this one").click()
    expect(_ledger_row(page, "Netflix Record Skip")).to_have_count(0, timeout=10000)
    assert count_transactions(acc_id) == before + 1


def test_post_a_whole_day_from_its_sheet(page: Page, base_url: str) -> None:
    """Covers: KAL-PLN-040

    The 17th of the month three months back, on an account of its own: a
    day nobody else seeds, so "Post this day" there posts only what this test
    put on it. Today would post every other test's plan that starts today.
    """
    today = datetime.date.today()
    months = today.year * 12 + today.month - 1 - 3
    day = datetime.date(months // 12, months % 12 + 1, 17)
    acc_id = seed_account("PKO Post Day E2E")
    for name, amount in (("Woda Dzień E2E", 84), ("Gaz Dzień E2E", 132)):
        seed_planned_transaction(
            name=name, amount=amount, account_id=acc_id, frequency="once", start_date=day
        )
    before = count_transactions(acc_id)

    page.goto(f"{base_url}/payment-calendar")
    expect(page.locator(".k-day-panel")).to_be_visible(timeout=10000)
    for _ in range(3):
        page.get_by_role("button", name="Previous month").click()
    cell = page.locator(f'[data-day="{day.isoformat()}"]')
    expect(cell).to_be_visible(timeout=10000)
    cell.click()
    panel = page.locator(".k-day-panel")
    expect(panel.locator(".k-card-title")).to_have_text(_day_heading(day), timeout=10000)
    mine = panel.locator(".k-day-item").filter(has_text="Dzień E2E")
    expect(mine).to_have_count(2)

    post_day = panel.get_by_role("button", name="Post this day")
    expect(post_day).to_be_enabled()
    post_day.click()

    expect(page.get_by_text("Posted 2 due occurrence(s).")).to_be_visible(timeout=10000)
    expect(mine).to_have_count(0)
    assert count_transactions(acc_id) == before + 2
    # Nothing is due on the day any more, so the button has nothing to post.
    expect(post_day).to_be_disabled()
