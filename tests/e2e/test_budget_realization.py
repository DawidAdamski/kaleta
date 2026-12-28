# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Annual Budget Planning — the Realization tab.

Covers: KAL-BUD-012, KAL-BUD-013, KAL-BUD-014, KAL-BUD-017

Artboard 2b: the status word becomes a pace bar, and the month's schedule
explains the rows the bar alone would misread.
Page URL: /budgets
"""

from __future__ import annotations

import calendar
import datetime
import re

from playwright.sync_api import Locator, Page, expect

from tests.e2e.budgets_page import BudgetsPage
from tests.e2e.seed_helpers import (
    seed_account,
    seed_budget,
    seed_category,
    seed_planned_transaction,
    seed_transaction,
)


def _style_pct(locator: Locator, prop: str) -> float:
    """Read a percentage out of an inline style, however the browser rounded it."""
    style = locator.get_attribute("style") or ""
    match = re.search(rf"{prop}:\s*([0-9.]+)%", style)
    assert match is not None, f"no {prop} in {style!r}"
    return float(match.group(1))


def _open_realization(page: Page, base_url: str) -> None:
    page.goto(f"{base_url}/budgets")
    page.get_by_role("tab", name="Realization").click()


def _row_for(page: Page, category_name: str) -> Locator:
    # Artboard 2b's table is a CSS grid, not a stack of Quasar rows: a body
    # row is one `.k-realization-body` element holding all six cells.
    return page.locator("div.k-realization-body").filter(has_text=category_name).last


def test_a_pace_bar_replaces_the_status_word(page: Page, base_url: str) -> None:
    """Covers: KAL-BUD-013

    Every row ends with a track filled to what was spent and a tick where the
    month stands, instead of a word the reader had to weigh against nothing.
    """
    # Read the date per test, not at import: a suite that crosses midnight
    # would otherwise assert the tick against yesterday.
    today = datetime.date.today()
    category = "Zywnosc Pace E2E"
    account = "PKO Pace E2E"
    cat_id = seed_category(category)
    acc_id = seed_account(account)
    # 5% of the budget is on track on every day of every month: WARNING needs
    # used_pct above elapsed_pct + 5, and elapsed is never negative. A test
    # that only passes after the 6th is a test that fails on the 1st.
    seed_budget(cat_id, 800.0, today.month, today.year)
    seed_transaction(acc_id, cat_id, 40.0, description="Lidl Pace E2E")

    _open_realization(page, base_url)

    row = _row_for(page, category)
    expect(row).to_be_visible(timeout=10000)

    # 40 of 800: the fill is a twentieth of the track, not a word.
    fill = row.locator(".k-pace__fill")
    expect(fill).to_be_visible()
    assert _style_pct(fill, "width") == 5.0

    # The tick sits where the month does, which is what the fill is measured
    # against — the one thing the status badge never showed.
    elapsed = today.day / calendar.monthrange(today.year, today.month)[1] * 100
    assert abs(_style_pct(row.locator(".k-pace__tick"), "left") - elapsed) < 0.01

    # The status word did not disappear; it explains the bar on hover.
    row.locator(".k-pace").hover()
    tooltip = page.locator(".q-tooltip").last
    expect(tooltip).to_be_visible(timeout=5000)
    expect(tooltip).to_contain_text("On track")
    expect(tooltip).to_contain_text("elapsed")

    # The header names the column after the bar, not after the badge — and
    # says once, at the top, what the tick on every bar under it means.
    header = page.locator("div.k-realization-head").first
    expect(header).to_contain_text(f"Pace vs {elapsed:.0f}% elapsed")
    expect(header.get_by_text("Status", exact=True)).to_have_count(0)


def test_the_month_is_added_up_above_the_table_too(page: Page, base_url: str) -> None:
    """Covers: KAL-BUD-017

    Artboard 2b opens the tab with the four figures its Total row closes it
    with: the reader should not have to scroll past forty categories to
    learn whether the month is inside its plan. The two are the same
    reduction, so what this pins is that they agree.
    """
    today = datetime.date.today()
    # The last year the selector offers: other tests on this worker budget this
    # month, and the scenario's figures are of a month with this category alone.
    year = today.year + 2
    category = "Zywnosc Stats E2E"
    account = "PKO Stats E2E"
    cat_id = seed_category(category)
    acc_id = seed_account(account)
    seed_budget(cat_id, 600.0, today.month, year)
    seed_transaction(
        acc_id,
        cat_id,
        150.0,
        date=datetime.date(year, today.month, 1),
        description="Lidl Stats E2E",
    )

    _open_realization(page, base_url)
    BudgetsPage(page, base_url).pick_year(year)

    cards = page.locator(".k-stat-card")
    expect(cards.first).to_be_visible(timeout=10000)
    expect(cards).to_have_count(4)
    for label in ("Planned", "Actual", "Remaining"):
        expect(cards.filter(has_text=label).first).to_be_visible()
    # The fourth says what share of the plan is gone and how many rows are
    # over it, which a bare percentage could not.
    expect(cards.nth(3)).to_contain_text("Used")
    expect(cards.nth(3)).to_contain_text("over")

    # The same four figures at the foot: the cards and the Total row are one
    # reduction, and a screen that summed twice could have said two things.
    # The scenario's literals, awaited: the cards draw the chosen year a moment after
    # the year picker closes, and reading them at once read the month before.
    total = page.locator(".k-realization-total")
    for index, figure in enumerate(("600.00", "150.00", "450.00")):
        expect(cards.nth(index).locator(".k-stat-figure")).to_have_text(figure)
        expect(total).to_contain_text(figure)
    # A figure's tone colours it: the remaining 450.00 is the income green, not the
    # stat figure's ink (theme fix 46b0efd3, artboard 2b).
    tones = (
        cards.nth(2)
        .locator(".k-stat-figure")
        .evaluate(
            "el => [getComputedStyle(el).color,"
            " getComputedStyle(document.body).getPropertyValue('--k-income').trim()]"
        )
    )
    probe = page.evaluate(
        "c => { const s = document.createElement('span'); s.style.color = c;"
        " document.body.append(s); const v = getComputedStyle(s).color; s.remove(); return v }",
        tones[1],
    )
    assert tones[0] == probe
    # The card gives the share one decimal (artboard 2b), the Total row the whole.
    expect(cards.nth(3).locator(".k-stat-figure")).to_have_text("25.0%")
    expect(total).to_contain_text("25%")


def test_a_row_paid_in_full_early_says_so(page: Page, base_url: str) -> None:
    """Covers: KAL-BUD-012

    Rent leaves on the 1st, so its bar is full while the month is barely
    elapsed. Without the line under it, the row reads as an overspend.
    """
    today = datetime.date.today()
    month_start = today.replace(day=1)
    category = "Czynsz Pace E2E"
    account = "PKO Rent Pace E2E"
    cat_id = seed_category(category)
    acc_id = seed_account(account)
    seed_budget(cat_id, 2000.0, today.month, today.year)
    # "once", not "monthly": an open-ended plan seeded into the shared e2e
    # database would show up in every later test that reads the schedule —
    # payment calendar, upcoming planned, the 30-day forecast.
    seed_planned_transaction(
        "Czynsz Pace E2E plan",
        2000.0,
        acc_id,
        frequency="once",
        category_id=cat_id,
        start_date=month_start,
    )
    seed_transaction(acc_id, cat_id, 2000.0, description="Czynsz Pace E2E tx")

    _open_realization(page, base_url)

    row = _row_for(page, category)
    expect(row).to_be_visible(timeout=10000)
    expect(row).to_contain_text(f"Paid in full on {month_start.day:02d}.{month_start.month:02d}")

    # The budget is used up exactly, so the bar is full and never terracotta.
    # Which colour it *is* depends on the day: at 100 % used the row is a
    # WARNING until the month itself passes 95 %, and ON_TRACK after that. So
    # the shade is pinned by test_a_posted_rent_still_carries_its_note, which
    # controls `today`; asserting it here would turn verify red on the 30th.
    fill = row.locator(".k-pace__fill")
    expect(fill).to_be_visible()
    assert _style_pct(fill, "width") == 100.0
    assert "var(--k-expense)" not in (fill.get_attribute("style") or "")


def test_a_bill_still_to_come_is_named(page: Page, base_url: str) -> None:
    """Covers: KAL-BUD-014

    An empty bar on the 20th is not thrift if the bill simply has not been
    paid yet. The bill is seeded as due *today*, which is a date that exists
    in every month — "later this month" does not, on the 31st.
    """
    today = datetime.date.today()
    category = "Prad Pace E2E"
    account = "PKO Prad Pace E2E"
    cat_id = seed_category(category)
    acc_id = seed_account(account)
    seed_budget(cat_id, 400.0, today.month, today.year)
    seed_planned_transaction(
        "Prad Pace E2E plan",
        284.0,
        acc_id,
        frequency="once",
        category_id=cat_id,
        start_date=today,
    )

    _open_realization(page, base_url)

    row = _row_for(page, category)
    expect(row).to_be_visible(timeout=10000)
    expect(row).to_contain_text(f"284.00 planned for {today.day:02d}.{today.month:02d}")

    # Nothing spent: an empty bar, and a row that is on track rather than
    # thrifty — which is the whole reason the line is there.
    assert _style_pct(row.locator(".k-pace__fill"), "width") == 0.0
    row.locator(".k-pace").hover()
    expect(page.locator(".q-tooltip").last).to_contain_text("On track", timeout=5000)
