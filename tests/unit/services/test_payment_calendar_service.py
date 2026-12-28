# SPDX-License-Identifier: AGPL-3.0-or-later
"""The rules of the Payment Calendar's month (artboard 3c), without a database.

What one day cell draws, which occurrences are late, how an amount is signed
and how the stored overdue window is read. They lived in the NiceGUI view;
the month endpoint answers with them now.
"""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest

from kaleta.schemas.transaction import TransactionType
from kaleta.schemas.wizard_projections import SubscriptionCharge
from kaleta.services.payment_calendar_service import (
    DOT_CAP,
    CalendarMonth,
    DayMarks,
    PaymentCalendarService,
    direction_of,
    signed_amount,
)
from kaleta.services.planned_transaction_service import DayAggregate, PlannedOccurrence

DAY = datetime.date(2025, 3, 14)


def _occ(amount: str, kind: TransactionType, date: datetime.date = DAY) -> PlannedOccurrence:
    return PlannedOccurrence(
        date=date,
        planned_id=1,
        name="Item",
        amount=Decimal(amount),
        type=kind,
        account_id=1,
        account_name="PKO",
        category_id=None,
        category_name=None,
    )


def _cell(*occurrences: PlannedOccurrence) -> DayAggregate:
    inflow = sum(
        (abs(o.amount) for o in occurrences if o.type == TransactionType.INCOME), Decimal("0")
    )
    outflow = sum(
        (abs(o.amount) for o in occurrences if o.type == TransactionType.EXPENSE), Decimal("0")
    )
    return DayAggregate(date=DAY, inflow=inflow, outflow=outflow, occurrences=list(occurrences))


def _sub(amount: str) -> SubscriptionCharge:
    return SubscriptionCharge(subscription_id=1, date=DAY, name="Netflix", amount=Decimal(amount))


class TestDayMarks:
    def test_a_day_with_nothing_on_it_has_no_figure_and_no_dots(self) -> None:
        marks = DayMarks.of(None, [])
        assert (marks.net, marks.dots, marks.overflow) == (Decimal("0"), (), 0)

    def test_one_dot_per_thing_happening_by_direction(self) -> None:
        cell = _cell(_occ("100.00", TransactionType.INCOME), _occ("40.00", TransactionType.EXPENSE))
        assert DayMarks.of(cell, []).dots == ("in", "out")

    def test_the_figure_is_the_day_net_not_two_totals(self) -> None:
        cell = _cell(_occ("100.00", TransactionType.INCOME), _occ("40.00", TransactionType.EXPENSE))
        assert DayMarks.of(cell, []).net == Decimal("60.00")

    def test_a_transfer_is_drawn_flat_and_moves_nothing(self) -> None:
        marks = DayMarks.of(_cell(_occ("500.00", TransactionType.TRANSFER)), [])
        assert (marks.dots, marks.net) == (("flat",), Decimal("0"))

    def test_a_subscription_is_flat_but_still_counts_against_the_day(self) -> None:
        marks = DayMarks.of(None, [_sub("29.99")])
        assert (marks.dots, marks.net) == (("flat",), Decimal("-29.99"))

    def test_subscriptions_come_after_the_planned_items(self) -> None:
        cell = _cell(_occ("10.00", TransactionType.INCOME))
        assert DayMarks.of(cell, [_sub("5.00")]).dots == ("in", "flat")

    def test_a_busy_day_caps_its_dots_and_counts_the_rest(self) -> None:
        cell = _cell(*(_occ("1.00", TransactionType.EXPENSE) for _ in range(DOT_CAP + 3)))
        marks = DayMarks.of(cell, [])
        assert (len(marks.dots), marks.overflow) == (DOT_CAP, 3)

    def test_a_day_exactly_at_the_cap_has_no_tail(self) -> None:
        cell = _cell(*(_occ("1.00", TransactionType.EXPENSE) for _ in range(DOT_CAP)))
        assert DayMarks.of(cell, []).overflow == 0

    def test_the_cap_counts_subscriptions_too(self) -> None:
        cell = _cell(*(_occ("1.00", TransactionType.EXPENSE) for _ in range(DOT_CAP)))
        assert DayMarks.of(cell, [_sub("5.00")]).overflow == 1


class TestActuallyOverdue:
    """The month grid windows its overdue bucket by the browsed month, not by today."""

    def test_an_occurrence_still_to_come_is_not_late(self) -> None:
        future = _occ("10.00", TransactionType.EXPENSE, DAY + datetime.timedelta(days=5))
        assert PaymentCalendarService.actually_overdue([future], DAY) == []

    def test_todays_own_occurrence_is_not_late_yet(self) -> None:
        today = _occ("10.00", TransactionType.EXPENSE)
        assert PaymentCalendarService.actually_overdue([today], DAY) == []

    def test_the_oldest_debt_is_listed_first(self) -> None:
        recent = _occ("10.00", TransactionType.EXPENSE, DAY - datetime.timedelta(days=2))
        old = _occ("10.00", TransactionType.EXPENSE, DAY - datetime.timedelta(days=20))
        assert PaymentCalendarService.actually_overdue([recent, old], DAY) == [old, recent]


class TestAmounts:
    def test_income_is_signed_up_and_an_expense_down(self) -> None:
        assert signed_amount(_occ("210.00", TransactionType.INCOME)) == Decimal("210.00")
        assert signed_amount(_occ("210.00", TransactionType.EXPENSE)) == Decimal("-210.00")

    def test_a_transfer_is_neither(self) -> None:
        occ = _occ("500.00", TransactionType.TRANSFER)
        assert (signed_amount(occ), direction_of(occ.type)) == (Decimal("500.00"), "flat")

    def test_a_negative_amount_is_read_by_its_kind_not_its_sign(self) -> None:
        assert signed_amount(_occ("-80.00", TransactionType.EXPENSE)) == Decimal("-80.00")
        assert signed_amount(_occ("-80.00", TransactionType.INCOME)) == Decimal("80.00")


@pytest.mark.parametrize(
    ("stored", "days"),
    [(None, 30), (0, 30), (-3, 30), ("soon", 30), (14, 14), ("45", 45), (60.0, 60), (9999, 180)],
)
def test_the_stored_overdue_window_is_cleaned_up(stored: object, days: int) -> None:
    """Zero or nothing has always meant thirty days (Settings, Features)."""
    assert PaymentCalendarService.overdue_days(stored) == days


class TestTheMonthsFrame:
    @staticmethod
    def _month(year: int, month: int) -> CalendarMonth:
        return CalendarMonth(
            year=year,
            month=month,
            today=DAY,
            days=[],
            overdue=[],
            total_in=Decimal("0"),
            total_out=Decimal("0"),
        )

    def test_september_2026_starts_on_a_tuesday(self) -> None:
        month = self._month(2026, 9)
        assert month.leading_blanks == 1

    def test_the_year_turns_both_ways(self) -> None:
        assert self._month(2026, 1).previous == (2025, 12)
        assert self._month(2026, 12).next == (2027, 1)
