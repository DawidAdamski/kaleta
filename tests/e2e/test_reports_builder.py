# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Report Builder.

Maps scenarios from docs/bdd.md — Feature: Report Builder.
Page URL: /reports/builder
"""

from __future__ import annotations

import datetime
import re
import uuid

from playwright.sync_api import Locator, Page, expect

from tests.e2e import seed_helpers as sh
from tests.e2e.conftest import login

BUILDER = "/reports/builder"
REPORT_NAME = "Spend by account E2E"


#: The seven clickable parts of the sentence, in reading order: measure,
#: grouping, second dimension, types, period, top N, derived columns. The third
#: and the seventh are optional; unused, they wait beside the filters.
SLOT_NAMES = ("metric", "dimension", "series", "types", "period", "top_n", "columns")


def _slots(page: Page) -> Locator:
    return page.locator(".k-slot")


def _slot(page: Page, index: int) -> Locator:
    return page.locator(f'[data-slot="{SLOT_NAMES[index]}"]')


#: The glyph names a material icon renders as text, which `inner_text` reads
#: alongside the slot's own word.
_ICON_WORDS = {"expand_more", "add"}


def _slot_text(page: Page, index: int) -> str:
    # Each slot carries its label and a glyph; the label is whichever line is
    # not the glyph's own name.
    lines = [
        line.strip()
        for line in _slot(page, index).inner_text().split("\n")
        if line.strip() and line.strip() not in _ICON_WORDS
    ]
    return lines[0] if lines else ""


def _pick(page: Page, slot_index: int, option: str) -> None:
    """Open a slot's menu and choose one option by its exact word.

    Waits for the previous menu to finish closing first: a menu still fading
    out is still visible, and picking through it would choose an option from
    the slot before. Exact text for the same reason — "Month" is a word
    inside "This Month".
    """
    expect(page.locator(".q-menu:visible")).to_have_count(0, timeout=5000)
    _slot(page, slot_index).click()
    menu = page.locator(".q-menu:visible")
    expect(menu).to_be_visible(timeout=5000)
    menu.get_by_text(option, exact=True).first.click()


def test_sentence_reflects_state_and_a_saved_report_comes_back(page: Page, base_url: str) -> None:
    """Covers: KAL-RPT-001

    The sentence is the builder's only statement of what it is about to ask,
    so it has to follow the state both ways: when the user edits it, and when
    a saved report puts state back underneath it.
    """
    account_id = sh.seed_account("Reports Builder E2E Account")
    category_id = sh.seed_category("Reports Builder E2E Category")
    sh.seed_transaction(account_id, category_id, 120.0, description="reports builder e2e")

    page.goto(f"{base_url}{BUILDER}")
    # The header arrives before the sentence card below it, so wait for the
    # sentence itself rather than for the page around it.
    expect(_slot(page, 0)).to_be_visible(timeout=10000)

    # The defaults, read off the page rather than assumed.
    expect(_slots(page)).to_have_count(7)
    assert _slot_text(page, 0) == "Sum of amount"
    assert _slot_text(page, 1) == "Category"
    assert _slot_text(page, 2) == "Breakdown", "the second dimension starts unused"
    assert _slot_text(page, 3) == "expenses"
    assert _slot_text(page, 4) == "this year"
    assert _slot_text(page, 5) == "10"
    assert _slot_text(page, 6) == "Columns", "no derived columns to start with"

    # Editing a slot changes the query it describes.
    _pick(page, 1, "Account")
    expect(_slot(page, 1)).to_contain_text("Account", timeout=5000)

    # And so does dragging a field from the rail onto its slot, which is the
    # affordance the old drop zones had.
    page.get_by_text("Count", exact=True).first.drag_to(_slot(page, 0))
    expect(_slot(page, 0)).to_contain_text("Count", timeout=5000)
    assert _slot_text(page, 1) == "Account", "the drop leaves the other slots alone"

    page.get_by_role("button", name="Run").click()
    expect(page.get_by_text("by Account", exact=False).first).to_be_visible(timeout=10000)

    # Save it, then come back to a builder that knows nothing.
    page.get_by_role("button", name="Save report").click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible(timeout=5000)
    dialog.get_by_label("Report Name").fill(REPORT_NAME)
    dialog.get_by_role("button", name="Save").click()
    expect(page.get_by_text("Report saved", exact=False).first).to_be_visible(timeout=10000)

    page.goto(f"{base_url}{BUILDER}")
    expect(_slot(page, 0)).to_be_visible(timeout=10000)
    assert _slot_text(page, 1) == "Category", "a fresh builder starts from the defaults"
    assert _slot_text(page, 0) == "Sum of amount"

    page.get_by_text(REPORT_NAME, exact=True).click()

    # The saved state comes back through the same sentence that wrote it.
    expect(_slot(page, 1)).to_contain_text("Account", timeout=10000)
    expect(_slot(page, 0)).to_contain_text("Count")
    expect(page.get_by_text(REPORT_NAME, exact=True).first).to_be_visible()


def test_the_eyebrow_names_the_report_and_its_scope(page: Page, base_url: str) -> None:
    """Covers: KAL-RPT-003

    Artboard `3e` titles the screen "Reports" and moves the report's own
    name onto the line above it, the way every other screen names what is in
    hand — with the size of the ledger it is drawn from beside it, so a
    figure on the card is read against something.
    """
    account_id = sh.seed_account("Reports Eyebrow E2E Account")
    category_id = sh.seed_category("Reports Eyebrow E2E Category")
    sh.seed_transaction(account_id, category_id, 64.0, description="reports eyebrow e2e")
    saved = "Eyebrow Report E2E"

    page.goto(f"{base_url}{BUILDER}")
    eyebrow = page.locator("[data-page-eyebrow]")
    expect(eyebrow).to_be_visible(timeout=10000)

    # Unsaved, and drawn from however many rows the ledger holds — spaced,
    # never comma-grouped, and never nothing: this test seeded one itself.
    expect(eyebrow).to_contain_text("Unsaved report")
    expect(eyebrow).to_contain_text(re.compile(r"[1-9][0-9  ]* transactions? in the ledger"))

    page.get_by_role("button", name="Save report").click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible(timeout=5000)
    dialog.get_by_label("Report Name").fill(saved)
    dialog.get_by_role("button", name="Save").click()

    # Saved: the name takes the place of "Unsaved report" on the same line.
    expect(eyebrow).to_contain_text(saved, timeout=10000)
    expect(eyebrow).not_to_contain_text("Unsaved report")


def test_the_bar_result_reads_as_rows(page: Page, base_url: str) -> None:
    """Covers: KAL-RPT-002

    Ten labelled bars inside an ECharts canvas could not be selected,
    searched or read aloud, and the shares they were labelled with were
    buried in a tooltip. They are four columns of text and one div now.
    """
    account_id = sh.seed_account("Reports Bars E2E Account")
    big = sh.seed_category("Reports Bars E2E Big")
    small = sh.seed_category("Reports Bars E2E Small")
    sh.seed_transaction(account_id, big, 900.0, description="reports bars e2e big")
    sh.seed_transaction(account_id, small, 100.0, description="reports bars e2e small")

    page.goto(f"{base_url}{BUILDER}")
    expect(_slot(page, 0)).to_be_visible(timeout=10000)
    page.get_by_role("button", name="Run").click()

    rows = page.locator(".k-report-bar-row")
    # 15s, longer than this file's other waits: Run groups the whole seeded
    # ledger in the service before a single row is drawn, and this is the
    # only assertion in the suite that waits on that query rather than on a
    # page already holding its answer.
    expect(rows.first).to_be_visible(timeout=15000)

    # Every row carries four cells: name, track, value, share.
    first = rows.first
    expect(first.locator(".k-report-bar-track")).to_have_count(1)
    cells = [c.strip() for c in first.inner_text().split("\n") if c.strip()]
    assert len(cells) == 3, cells  # the track has no text of its own
    assert cells[2].endswith("%"), cells

    # Ranked largest first, which is what lets the ramp stand in for a legend.
    def _value(row_text: str) -> float:
        line = [c for c in row_text.split("\n") if c.strip()][1]
        return float(line.replace(" ", "").replace(",", ""))

    values = [_value(rows.nth(i).inner_text()) for i in range(min(rows.count(), 5))]
    assert values == sorted(values, reverse=True), values

    # And the total is on the card's title line, not on a row.
    expect(page.locator(".k-result-total")).to_be_visible()


def test_a_run_reads_the_amounts_of_the_ledger(page: Page, base_url: str) -> None:
    """Covers: KAL-RPT-002, KAL-RPT-003

    The figures of a run, not only its shape: one account of its own, filtered
    to, so that the shared ledger adds nothing to the rows.
    """
    tag = uuid.uuid4().hex[:6]
    account = f"Reports Amounts {tag}"
    account_id = sh.seed_account(account)
    rent = sh.seed_category(f"Czynsz {tag}")
    food = sh.seed_category(f"Jedzenie {tag}")
    sh.seed_transaction(account_id, rent, 2700.0, description=f"czynsz {tag}")
    sh.seed_transaction(account_id, food, 200.0, description=f"zakupy {tag} a")
    sh.seed_transaction(account_id, food, 100.0, description=f"zakupy {tag} b")

    page.goto(f"{base_url}{BUILDER}")
    expect(_slot(page, 0)).to_be_visible(timeout=10000)
    page.get_by_text("Filter accounts", exact=True).click()
    page.locator(".q-menu .q-item").filter(has_text=account).click()
    page.keyboard.press("Escape")
    expect(page.get_by_text("1 account", exact=True)).to_be_visible(timeout=5000)
    page.get_by_role("button", name="Run").click()

    rows = page.locator(".k-report-bar-row")
    expect(rows).to_have_count(2, timeout=15000)
    expect(rows.nth(0)).to_contain_text(f"Czynsz {tag}")
    expect(rows.nth(0)).to_contain_text("2 700.00")
    expect(rows.nth(0)).to_contain_text("90%")
    expect(rows.nth(1)).to_contain_text(f"Jedzenie {tag}")
    expect(rows.nth(1)).to_contain_text("300.00")
    expect(rows.nth(1)).to_contain_text("10%")
    expect(page.locator(".k-result-total")).to_contain_text("total 3 000.00")
    # And the eyebrow says what the report was drawn from.
    expect(page.locator("[data-page-eyebrow]")).to_contain_text("3 transactions in scope")


def test_a_total_is_only_shown_where_the_rows_add_up(page: Page, base_url: str) -> None:
    """Covers: KAL-RPT-004

    The card's title line captions its figure "total". Summing a column of
    averages produces a number that is not the average of anything, so on
    that measure the caption is not drawn at all rather than drawn over a
    figure nobody can use.
    """
    account_id = sh.seed_account("Reports Total E2E Account")
    category_id = sh.seed_category("Reports Total E2E Category")
    sh.seed_transaction(account_id, category_id, 300.0, description="reports total e2e a")
    sh.seed_transaction(account_id, category_id, 500.0, description="reports total e2e b")

    page.goto(f"{base_url}{BUILDER}")
    expect(_slot(page, 0)).to_be_visible(timeout=10000)

    page.get_by_role("button", name="Run").click()
    total = page.locator(".k-result-total")
    expect(total).to_be_visible(timeout=15000)
    expect(total).to_contain_text("total")

    _pick(page, 0, "Average amount")
    page.get_by_role("button", name="Run").click()
    # The rows are still drawn; it is the caption over them that goes.
    expect(page.locator(".k-report-bar-row").first).to_be_visible(timeout=15000)
    expect(total).to_have_count(0)


# ---------------------------------------------------------------------------
# Feature: a second dimension (KAL-RPT-005 .. 007)
# ---------------------------------------------------------------------------

PIVOT_MONTHS = ("2025-01", "2025-02")


def _seed_two_months(prefix: str) -> None:
    """One category with spend in two named months, big enough to survive top N.

    The e2e ledger is shared, so the figures are chosen to rank inside the
    default top 10 whatever else the suite has seeded.
    """
    account_id = sh.seed_account(f"{prefix} Account")
    category_id = sh.seed_category(f"{prefix} Category")
    sh.seed_transaction(
        account_id, category_id, 9000.0, date=datetime.date(2025, 1, 15), description=prefix
    )
    sh.seed_transaction(
        account_id, category_id, 7000.0, date=datetime.date(2025, 2, 15), description=prefix
    )


def _chart_type(page: Page, index: int) -> None:
    """One of the five chart squares: bar, line, pie, donut, table."""
    page.locator(".k-chart-pick").nth(index).click()


def test_a_second_dimension_turns_the_table_into_a_pivot(page: Page, base_url: str) -> None:
    """Covers: KAL-RPT-005

    One dimension answers "how much per category"; the question people bring
    is "per category per month", which used to be twelve reports run by hand.
    """
    _seed_two_months("Reports Pivot E2E")

    page.goto(f"{base_url}{BUILDER}")
    expect(_slot(page, 0)).to_be_visible(timeout=10000)

    # All time, because the seeded months are not this year's.
    _pick(page, 4, "All Time")
    _pick(page, 2, "Month")
    expect(_slot(page, 2)).to_contain_text("Month", timeout=5000)
    _chart_type(page, 4)  # Table
    page.get_by_role("button", name="Run").click()

    grid = page.locator(".k-pivot")
    expect(grid).to_be_visible(timeout=15000)

    # A column per month, and the row axis still named by its own header.
    # Upper-cased because the column heads are, in CSS: what is asserted is
    # which words are there, not how the sheet sets them.
    headers = [cell.strip().upper() for cell in grid.locator(".k-pivot-head").all_inner_texts()]
    assert headers[0] == "CATEGORY", headers
    for month in PIVOT_MONTHS:
        assert month in headers, headers
    assert headers[-1] == "TOTAL", headers

    # The seeded row: its two months, and its own total beside them.
    row = grid.locator(".k-pivot-cell", has_text="Reports Pivot E2E Category").first
    expect(row).to_be_visible()
    figures = [
        cell.strip()
        for cell in grid.locator(".k-pivot-cell.k-pivot-figure").all_inner_texts()
        if cell.strip()
    ]
    assert "9 000.00" in figures, figures
    assert "7 000.00" in figures, figures
    assert "16 000.00" in figures, "the row carries its own total"

    # And the grid ends in a Total row of its own.
    expect(grid.locator(".k-pivot-foot").first).to_be_visible()


def test_with_a_second_dimension_the_bars_stack(page: Page, base_url: str) -> None:
    """Covers: KAL-RPT-006

    A ranking of rows cannot show what each row is made of, so with a series
    the rank rows give way to one stacked bar per row. The stacking and the
    legend entries themselves are asserted on the chart's options in
    ``web/tests/reportBuilder.test.ts``; what the browser can say is which of
    the two shapes was drawn.
    """
    _seed_two_months("Reports Stack E2E")

    page.goto(f"{base_url}{BUILDER}")
    expect(_slot(page, 0)).to_be_visible(timeout=10000)

    _pick(page, 4, "All Time")
    page.get_by_role("button", name="Run").click()
    # One dimension: the ranked rows, and no chart canvas at all.
    expect(page.locator(".k-report-bar-row").first).to_be_visible(timeout=15000)
    expect(page.locator(".spa-chart")).to_have_count(0)

    _pick(page, 2, "Month")
    page.get_by_role("button", name="Run").click()

    expect(page.locator(".spa-chart").first).to_be_visible(timeout=15000)
    expect(page.locator(".k-report-bar-row")).to_have_count(0)


def test_a_saved_report_without_a_second_dimension_loads_unchanged(
    page: Page, base_url: str
) -> None:
    """Covers: KAL-RPT-007

    Every `saved_reports.config` written before the second dimension existed
    has no "series" in it. They must come back as the one-dimensional reports
    they were saved as, not as an empty pivot.
    """
    _seed_two_months("Reports Legacy E2E")
    saved = "Legacy One Dimension E2E"

    page.goto(f"{base_url}{BUILDER}")
    expect(_slot(page, 0)).to_be_visible(timeout=10000)
    _pick(page, 4, "All Time")
    page.get_by_role("button", name="Run").click()
    expect(page.locator(".k-report-bar-row").first).to_be_visible(timeout=15000)

    page.get_by_role("button", name="Save report").click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible(timeout=5000)
    dialog.get_by_label("Report Name").fill(saved)
    dialog.get_by_role("button", name="Save").click()
    expect(page.get_by_text("Report saved", exact=False).first).to_be_visible(timeout=10000)

    page.goto(f"{base_url}{BUILDER}")
    expect(_slot(page, 0)).to_be_visible(timeout=10000)
    page.get_by_text(saved, exact=True).click()

    # Loading it runs it: the rank rows come back, the pivot grid does not,
    # and the second dimension still reads as unused.
    expect(page.locator(".k-report-bar-row").first).to_be_visible(timeout=15000)
    expect(page.locator(".k-pivot")).to_have_count(0)
    assert _slot_text(page, 2) == "Breakdown"


# ---------------------------------------------------------------------------
# Feature: derived trend columns (KAL-RPT-008 .. 010)
# ---------------------------------------------------------------------------

COLUMNS_SLOT = 6
TOP_N_SLOT = 5


def _open_columns(page: Page) -> Locator:
    """Open the sentence's last clause and return its menu."""
    expect(page.locator(".q-menu:visible")).to_have_count(0, timeout=5000)
    _slot(page, COLUMNS_SLOT).click()
    menu = page.locator(".q-menu:visible")
    expect(menu).to_be_visible(timeout=5000)
    return menu


def _toggle_column(page: Page, label: str) -> None:
    _open_columns(page).locator(".q-item", has_text=label).first.click()
    expect(_slot(page, COLUMNS_SLOT)).to_contain_text(label, timeout=5000)
    page.keyboard.press("Escape")


def test_a_moving_average_adds_the_column_and_the_dashed_line(page: Page, base_url: str) -> None:
    """Covers: KAL-RPT-008

    The same average twice: as a figure beside each month in the table, and
    as a dashed line beside the series on the chart. A canvas cannot be read
    here: the dashed line and its hue are asserted on the chart's options in
    ``web/tests/reportBuilder.test.ts``.
    """
    _seed_two_months("Reports Average E2E")

    page.goto(f"{base_url}{BUILDER}")
    expect(_slot(page, 0)).to_be_visible(timeout=10000)
    _pick(page, 1, "Month")
    _pick(page, 4, "All Time")
    _toggle_column(page, "3-month average")
    assert _slot_text(page, COLUMNS_SLOT) == "3-month average"

    _chart_type(page, 4)  # Table
    page.get_by_role("button", name="Run").click()
    expect(page.get_by_text(", 3-month average", exact=False).first).to_be_visible(timeout=15000)
    table = page.locator(".q-table")
    expect(table).to_be_visible(timeout=15000)
    headers = [h.strip() for h in table.locator("th").all_inner_texts()]
    assert headers[-1] == "MA(3)", headers

    _chart_type(page, 1)  # Line
    chart = page.locator(".spa-chart").first
    expect(chart).to_be_visible(timeout=15000)
    expect(chart).to_have_attribute("aria-label", re.compile(r", 3-month average$"))


def test_change_on_a_pivot_runs_along_each_row(page: Page, base_url: str) -> None:
    """Covers: KAL-RPT-009

    Category by Month with change on: each category's cells read against its
    own previous month, and a month with nothing in it is a full drop rather
    than a month skipped.
    """
    prefix = "Reports Change E2E"
    _seed_two_months(prefix)

    page.goto(f"{base_url}{BUILDER}")
    expect(_slot(page, 0)).to_be_visible(timeout=10000)
    _pick(page, 4, "All Time")
    _pick(page, 5, "no limit")
    _pick(page, 2, "Month")
    _toggle_column(page, "change")
    _chart_type(page, 4)  # Table
    page.get_by_role("button", name="Run").click()

    grid = page.locator(".k-pivot")
    expect(grid).to_be_visible(timeout=15000)
    heads = [h.strip() for h in grid.locator(".k-pivot-head").all_inner_texts()]
    months = [h for h in heads if re.fullmatch(r"\d{4}-\d{2}", h)]
    assert "2025-03" in months, "the empty March is filled in"

    # The grid is row-major: the row's label, then per month its figure, Δ
    # and Δ %, then its total.
    cells = [c.strip() for c in grid.locator(".k-pivot-cell").all_inner_texts()]
    start = cells.index(f"{prefix} Category")
    row = cells[start + 1 : start + 1 + 3 * len(months)]
    by_month = {month: row[3 * i : 3 * i + 3] for i, month in enumerate(months)}
    assert by_month["2025-02"] == ["7 000.00", "-2 000.00", "-22%"], by_month["2025-02"]
    assert by_month["2025-03"] == ["0.00", "-7 000.00", "-100%"], by_month["2025-03"]


def test_columns_needing_a_time_axis_are_unavailable_on_a_category_report(
    page: Page, base_url: str
) -> None:
    """Covers: KAL-RPT-010"""
    page.goto(f"{base_url}{BUILDER}")
    expect(_slot(page, 0)).to_be_visible(timeout=10000)
    assert _slot_text(page, 1) == "Category"

    menu = _open_columns(page)
    for label in ("change", "3-month average"):
        item = menu.locator(".q-item", has_text=label).first
        expect(item).to_have_class(re.compile(r"disabled"))
        expect(item).to_contain_text("Needs a grouping that runs in time")
    for label in ("share", "rank"):
        expect(menu.locator(".q-item", has_text=label).first).not_to_have_class(
            re.compile(r"disabled")
        )

    menu.locator(".q-item", has_text="share").first.click()
    expect(_slot(page, COLUMNS_SLOT)).to_contain_text("share", timeout=5000)


def test_a_trend_on_a_monthly_report_draws_every_period_not_a_top_n(
    page: Page, base_url: str
) -> None:
    """Covers: KAL-RPT-011

    A change or a moving average on a one-dimensional month report is drawn
    for every period, so the engine ignores the limit. The sentence says "all
    periods" and the limit slot goes inert, rather than offering a cut the
    result will not have — and both come back when the trend is turned off.
    """
    page.goto(f"{base_url}{BUILDER}")
    expect(_slot(page, 0)).to_be_visible(timeout=10000)
    _pick(page, 1, "Month")
    expect(_slot(page, TOP_N_SLOT)).to_contain_text("10")
    expect(_slot(page, TOP_N_SLOT)).not_to_have_class(re.compile(r"k-slot--disabled"))

    _toggle_column(page, "3-month average")
    # The slot follows the API's answer to the toggle, so wait for the text
    # rather than reading it the instant the click returns.
    expect(_slot(page, TOP_N_SLOT)).to_contain_text("all periods")
    limit_slot = _slot(page, TOP_N_SLOT)
    expect(limit_slot).to_have_class(re.compile(r"k-slot--disabled"))
    # Inert: it says so, and even a click that reaches it opens no menu.
    expect(limit_slot).to_be_disabled()
    limit_slot.click(force=True)
    expect(page.locator(".q-menu:visible")).to_have_count(0, timeout=3000)

    _toggle_column(page, "3-month average")
    expect(_slot(page, TOP_N_SLOT)).to_contain_text("10")
    expect(_slot(page, TOP_N_SLOT)).not_to_have_class(re.compile(r"k-slot--disabled"))
    # The columns menu fades out first; one menu is the limit's.
    expect(page.locator(".q-menu:visible")).to_have_count(0, timeout=5000)
    _slot(page, TOP_N_SLOT).click()
    expect(page.locator(".q-menu:visible")).to_be_visible(timeout=5000)


# ---------------------------------------------------------------------------
# The page on the API (KAL-RPT-012, KAL-RPT-020 .. 024)
# ---------------------------------------------------------------------------

TYPES_SLOT = 3


def _filter_to_account(page: Page, account: str, chip: str = "Filter accounts") -> None:
    page.get_by_text(chip, exact=True).click()
    page.locator(".q-menu .q-item").filter(has_text=account).click()
    page.keyboard.press("Escape")


def _result_title(page: Page) -> Locator:
    return page.locator(".k-card-title").first


def test_a_polish_session_reads_the_builder_in_polish(page_no_auth: Page, base_url: str) -> None:
    """Covers: KAL-RPT-012

    A browser of its own, so that the language it picks stays with it. The
    buckets no test ledger has (uncategorised) are read in
    ``web/tests/reportBuilder.test.ts``.
    """
    page = page_no_auth
    tag = uuid.uuid4().hex[:6]
    account = f"Konto Raport {tag}"
    account_id = sh.seed_account(account)
    food = sh.seed_category(f"Jedzenie {tag}")
    fuel = sh.seed_category(f"Paliwo {tag}")
    salary = sh.seed_category(f"Pensja {tag}", cat_type="income")
    monday = datetime.date(2025, 2, 10)
    sh.seed_transaction(account_id, food, 40.0, date=monday, description=f"pl {tag} a")
    sh.seed_transaction(account_id, fuel, 25.0, date=monday, description=f"pl {tag} b")
    sh.seed_transaction(
        account_id, salary, 900.0, tx_type="income", date=monday, description=f"pl {tag} c"
    )

    login(page, base_url)
    page.goto(f"{base_url}/settings")
    page.get_by_label("Select language", exact=True).click()
    page.get_by_role("option", name="Polski", exact=True).click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Ustawienia", timeout=15000)

    page.goto(f"{base_url}{BUILDER}")
    expect(_slot(page, 0)).to_be_visible(timeout=15000)
    _filter_to_account(page, account, chip="Filtruj po kontach")
    _pick(page, 4, "Cały czas")
    page.locator('[data-rail-row="dimension:weekday"]').click()
    _chart_type(page, 4)  # Table
    page.get_by_role("button", name="Uruchom").click()
    table = page.locator(".q-table")
    expect(table.locator("th").nth(1)).to_have_text("Suma kwot", timeout=15000)
    expect(table.get_by_role("cell", name="Poniedziałek", exact=True)).to_be_visible()

    # Both types, grouped by type: each row is named in Polish.
    _slot(page, TYPES_SLOT).click()
    page.locator(".q-menu:visible .q-item").filter(has_text="Przychód").click()
    page.keyboard.press("Escape")
    page.locator('[data-rail-row="dimension:type"]').click()
    page.get_by_role("button", name="Uruchom").click()
    expect(table.get_by_role("cell", name="Wydatek", exact=True)).to_be_visible(timeout=15000)
    expect(table.get_by_role("cell", name="Przychód", exact=True)).to_be_visible()

    # One category kept by month, the other folded into the row that says so.
    page.locator('[data-rail-row="dimension:category"]').click()
    _pick(page, 2, "Miesiąc")
    expect(page.locator(".q-menu:visible")).to_have_count(0, timeout=5000)
    _slot(page, 5).click()
    field = page.locator(".q-menu:visible").get_by_label("Najlepszych N wyników")
    field.fill("1")
    field.press("Enter")
    expect(_slot(page, 5)).to_contain_text("1", timeout=5000)
    page.get_by_role("button", name="Uruchom").click()
    grid = page.locator(".k-pivot")
    expect(grid.locator(".k-pivot-cell", has_text="Pozostałe")).to_be_visible(timeout=15000)


def test_a_refused_query_stands_at_its_part_and_a_result_keeps_its_query(
    page: Page, base_url: str
) -> None:
    """Covers: KAL-RPT-020, KAL-RPT-021"""
    page.goto(f"{base_url}{BUILDER}")
    expect(_slot(page, 0)).to_be_visible(timeout=10000)

    # The one type taken away: the API refuses it, at the types.
    _slot(page, TYPES_SLOT).click()
    page.locator(".q-menu:visible .q-item").filter(has_text="Expense").click()
    refusal = page.locator("[role=alert]").filter(has_text="Choose at least one type.")
    expect(refusal).to_be_visible(timeout=5000)
    expect(_slot(page, TYPES_SLOT)).to_have_attribute("aria-invalid", "true")
    page.keyboard.press("Escape")
    assert _slot_text(page, TYPES_SLOT) == "expenses", "a refused query changes nothing"

    # More rows than a report keeps: refused at the number.
    expect(page.locator(".q-menu:visible")).to_have_count(0, timeout=5000)
    _slot(page, TOP_N_SLOT).click()
    field = page.locator(".q-menu:visible").get_by_label("Top N results")
    field.fill("150")
    field.press("Enter")
    expect(page.locator(".q-menu:visible")).to_contain_text(
        "Choose a number from 0 to 100. 0 shows every row.", timeout=5000
    )
    page.keyboard.press("Escape")
    assert _slot_text(page, TOP_N_SLOT) == "10"

    # A result keeps the query that ran until the next run.
    page.get_by_role("button", name="Run").click()
    by_category = re.compile(r"^Expenses by category, ")
    expect(_result_title(page)).to_have_text(by_category, timeout=15000)
    _pick(page, 1, "Account")
    expect(page.get_by_text("The query has changed since this run.", exact=False)).to_be_visible(
        timeout=5000
    )
    expect(_result_title(page)).to_have_text(by_category)
    page.get_by_role("button", name="Run").click()
    expect(_result_title(page)).to_have_text(re.compile(r"^Expenses by account, "), timeout=15000)
    expect(page.get_by_text("The query has changed since this run.", exact=False)).to_have_count(0)


def test_a_report_another_tab_deleted_is_said_to_be_gone(page: Page, base_url: str) -> None:
    """Covers: KAL-RPT-022"""
    name = f"Raport Usunięty {uuid.uuid4().hex[:6]}"
    report_id = sh.seed_saved_report(name, dimension="month")
    page.goto(f"{base_url}{BUILDER}")
    saved = page.locator(f'[data-saved-report="{report_id}"]')
    expect(saved).to_have_text(name, timeout=10000)

    sh.delete_saved_report(report_id)  # in another tab
    saved.locator("xpath=..").get_by_role("button", name="Delete").click()
    expect(page.get_by_text("This report no longer exists.", exact=True)).to_be_visible(
        timeout=10000
    )
    expect(saved).to_have_count(0)


def test_a_report_needs_a_name_to_be_saved(page: Page, base_url: str) -> None:
    """Covers: KAL-RPT-023"""
    page.goto(f"{base_url}{BUILDER}")
    expect(_slot(page, 0)).to_be_visible(timeout=10000)
    page.get_by_role("button", name="Save report").click()
    dialog = page.get_by_role("dialog")
    name = dialog.get_by_label("Report Name")
    name.fill("   ")
    name.press("Enter")
    expect(dialog.get_by_text("Enter a report name.", exact=True)).to_be_visible(timeout=5000)
    expect(dialog).to_be_visible()
    expect(name).to_have_attribute("aria-invalid", "true")


def test_the_result_exports_to_csv(page: Page, base_url: str) -> None:
    """Covers: KAL-RPT-024"""
    tag = uuid.uuid4().hex[:6]
    account = f"Reports Csv {tag}"
    account_id = sh.seed_account(account)
    rent = sh.seed_category(f"Czynsz Csv {tag}")
    sh.seed_transaction(account_id, rent, 1250.5, description=f"csv {tag}")

    page.goto(f"{base_url}{BUILDER}")
    expect(_slot(page, 0)).to_be_visible(timeout=10000)
    # Before a run there is nothing to export; after one, it is a link to the file.
    expect(page.get_by_role("button", name="Export CSV")).to_be_disabled()
    export = page.get_by_role("link", name="Export CSV")

    _filter_to_account(page, account)
    page.get_by_role("button", name="Run").click()
    expect(page.locator(".k-report-bar-row")).to_have_count(1, timeout=15000)
    expect(export).to_be_visible()
    with page.expect_download() as download:
        export.click()
    path = download.value.path()
    text = path.read_text(encoding="utf-8-sig")
    assert text.splitlines() == ["Category,Total Amount", f"Czynsz Csv {tag},1250.50"], text
