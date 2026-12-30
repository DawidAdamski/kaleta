# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E for Feature: Dashboard — the money widgets, with real amounts.

Covers: KAL-DSH-020, KAL-DSH-021, KAL-DSH-022, KAL-DSH-023, KAL-DSH-024

Characterisation tests, written on the NiceGUI page before the port and kept for
the Vue one. The suite shares one family, so a figure on the dashboard is the sum
of whatever the other tests left behind: each test reads the figures, books its
own rows today, reads them again and checks that each figure moved by exactly
what was booked. The rows go again in ``finally``.

``MoneyWidgets`` holds every selector. A widget is found by its
``data-widget-id``, which both pages carry, and a figure by the label above it.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e.seed_helpers import (
    delete_account,
    delete_transaction,
    get_or_seed_category,
    seed_account,
    seed_transaction,
    update_account,
)

DESKTOP = {"width": 1360, "height": 900}
PHONE = {"width": 390, "height": 844}

#: Invented names; the repository is public.
ACCOUNT = "Konto testowe pulpitu"
OPENING = "9000000.00"
INCOME = 4000.00
EXPENSE = 1500.00

#: A figure as the widgets write it: `9,002,500.00`, `-1,500.00`, and a net signed
#: either way, `+2,500.00`.
_FIGURE = r"[-+]?[\d,]+\.\d{2}"


def _amount(text: str) -> Decimal:
    return Decimal(text.replace(",", ""))


def _joined(text: str) -> str:
    """The widget's text with a hero's muted decimals put back on its figure.

    The NiceGUI hero writes `64,648` and `.01` as two labels, which ``inner_text``
    puts on two lines.
    """
    return re.sub(r"\n(\.\d{2})\b", r"\1", text)


class MoneyWidgets:
    """The money widgets of the dashboard, as a member reads them."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        self.base_url = base_url

    def open(self, viewport: dict[str, int]) -> None:
        self.page.set_viewport_size(viewport)
        self.page.goto(f"{self.base_url}/")
        expect(self.widget("cashflow_chart").locator("canvas").first).to_be_visible(timeout=30000)

    def widget(self, widget_id: str) -> Locator:
        return self.page.locator(f'[data-widget-id="{widget_id}"]')

    def text(self, widget_id: str) -> str:
        widget = self.widget(widget_id)
        # A figure that is still loading is not a figure yet.
        expect(widget.get_by_text(re.compile(_FIGURE)).first).to_be_visible(timeout=30000)
        return _joined(widget.inner_text())

    def figure_after(self, widget_id: str, label: str) -> Decimal:
        """The first figure written after the line *label* (case is the theme's)."""
        text = self.text(widget_id)
        match = re.search(
            rf"^{re.escape(label)}[^\n]*\n(?:[^\n]*\n)*?\s*({_FIGURE})",
            text,
            re.IGNORECASE | re.MULTILINE,
        )
        assert match is not None, f"no figure after {label!r} in {text!r}"
        return _amount(match.group(1))

    def hero(self, widget_id: str) -> Decimal:
        """The first figure of the widget: its hero."""
        match = re.search(_FIGURE, self.text(widget_id))
        assert match is not None
        return _amount(match.group(0))

    def tile(self, name: str) -> Locator:
        """The balance card's tile of one account."""
        return self.widget("balance_card").locator(".k-account-chip").filter(has_text=name)


@dataclass
class Booked:
    account: int
    rows: list[int]


@pytest.fixture
def booked() -> Iterator[Booked]:
    """An account holding a large opening balance; the rows are booked by the test."""
    account = seed_account(ACCOUNT)
    update_account(account, balance=OPENING)
    rows = Booked(account, [])
    try:
        yield rows
    finally:
        for row in rows.rows:
            delete_transaction(row)
        delete_account(account)


def _book_today(booked: Booked) -> None:
    salary = get_or_seed_category("Wynagrodzenie", "income")
    food = get_or_seed_category("Żywność", "expense")
    booked.rows.append(seed_transaction(booked.account, salary, INCOME, tx_type="income"))
    booked.rows.append(seed_transaction(booked.account, food, EXPENSE, tx_type="expense"))


def test_the_desktop_money_widgets_add_what_was_booked(
    page: Page, base_url: str, booked: Booked
) -> None:
    """Covers: KAL-DSH-020, KAL-DSH-021, KAL-DSH-022, KAL-DSH-024"""
    widgets = MoneyWidgets(page, base_url)
    widgets.open(DESKTOP)
    before = {
        "balance": widgets.hero("balance_card"),
        "in": widgets.figure_after("month_card", "In"),
        "out": widgets.figure_after("month_card", "Out"),
        "net": widgets.figure_after("month_card", "Net"),
        "ytd_in": widgets.figure_after("ytd_summary", "YTD Income"),
        "ytd_out": widgets.figure_after("ytd_summary", "YTD Expenses"),
        "ytd_net": widgets.figure_after("ytd_summary", "YTD Net"),
    }

    _book_today(booked)
    widgets.open(DESKTOP)

    # KAL-DSH-020: 4,000.00 in - 1,500.00 out, on an account that opened at 9,000,000.00.
    assert widgets.hero("balance_card") - before["balance"] == Decimal("2500.00")
    tile = widgets.tile(ACCOUNT)
    expect(tile).to_be_visible()
    expect(tile).to_contain_text("9,002,500.00")
    # KAL-DSH-021
    assert widgets.figure_after("month_card", "In") - before["in"] == Decimal("4000.00")
    assert widgets.figure_after("month_card", "Out") - before["out"] == Decimal("1500.00")
    assert widgets.figure_after("month_card", "Net") - before["net"] == Decimal("2500.00")
    expect(widgets.widget("month_card")).to_contain_text("Target 20%")
    # KAL-DSH-022
    assert widgets.figure_after("ytd_summary", "YTD Income") - before["ytd_in"] == Decimal(
        "4000.00"
    )
    assert widgets.figure_after("ytd_summary", "YTD Expenses") - before["ytd_out"] == Decimal(
        "1500.00"
    )
    assert widgets.figure_after("ytd_summary", "YTD Net") - before["ytd_net"] == Decimal("2500.00")
    # KAL-DSH-024: the three trend cards each draw their chart under their title.
    for widget_id, title in (
        ("cashflow_chart", "Cashflow, last 6 months"),
        ("savings_rate_trend", "Savings Rate Trend"),
        ("net_worth_trend", "Net Worth Trend"),
    ):
        card = widgets.widget(widget_id)
        expect(card).to_contain_text(title)
        expect(card.locator("canvas").first).to_be_visible()


def test_the_phone_hero_frees_what_came_in_less_what_went_out(
    page: Page, base_url: str, booked: Booked
) -> None:
    """Covers: KAL-DSH-023"""
    widgets = MoneyWidgets(page, base_url)
    widgets.open(PHONE)
    expect(widgets.widget("safe_to_spend")).to_contain_text(re.compile(r"days? left"))
    before = widgets.hero("safe_to_spend")

    _book_today(booked)
    widgets.open(PHONE)

    assert widgets.hero("safe_to_spend") - before == Decimal("2500.00")
    expect(widgets.widget("safe_to_spend")).to_contain_text("Committed")
