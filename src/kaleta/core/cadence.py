# SPDX-License-Identifier: AGPL-3.0-or-later
"""A subscription's ``cadence_days`` read as a calendar rule.

A subscription stores its period in days, and 30-day steps drift: a charge
that always lands on the 8th walks back about five days a year, and one on the
1st shows twice in a 31-day month. People are billed by the calendar, so a
cadence of 27 to 33 days means "monthly on day D" (D clamped to the month's
end, so the 31st is the 30th in November), 350 to 380 days means "yearly on
the same date" (29 February is the 28th in other years), and anything else
stays a step of that many days.

``CalendarCadence`` answers the two questions the Payment Calendar and the
charge matcher ask: which dates of the rule fall in a window, and which date
comes after a given one.
"""

from __future__ import annotations

import calendar
import datetime
import enum
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal

__all__ = [
    "MONTHLY_CADENCE_RANGE",
    "YEARLY_CADENCE_RANGE",
    "CadenceKind",
    "CadenceUnit",
    "CalendarCadence",
    "cadence_kind",
]

#: Cadences, in days, that are a monthly bill.
MONTHLY_CADENCE_RANGE = range(27, 34)
#: Cadences, in days, that are a yearly bill.
YEARLY_CADENCE_RANGE = range(350, 381)


#: How a cadence reads: a monthly bill, a yearly one, or a number of days.
CadenceKind = Literal["monthly", "yearly", "days"]


def cadence_kind(cadence_days: int) -> CadenceKind:
    if cadence_days in MONTHLY_CADENCE_RANGE:
        return "monthly"
    if cadence_days in YEARLY_CADENCE_RANGE:
        return "yearly"
    return "days"


class CadenceUnit(enum.StrEnum):
    DAY = "day"
    MONTH = "month"
    YEAR = "year"


def _clamped(year: int, month: int, day: int) -> datetime.date:
    return datetime.date(year, month, min(day, calendar.monthrange(year, month)[1]))


@dataclass(frozen=True)
class CalendarCadence:
    """A recurrence rule anchored on one date of the series.

    ``anchor`` is any date the series passes through; for a monthly or yearly
    rule its day (and month) fix every other date. The series runs both ways
    from it.
    """

    unit: CadenceUnit
    count: int
    anchor: datetime.date

    @classmethod
    def from_days(cls, cadence_days: int, anchor: datetime.date) -> CalendarCadence:
        if cadence_days in MONTHLY_CADENCE_RANGE:
            return cls(CadenceUnit.MONTH, 1, anchor)
        if cadence_days in YEARLY_CADENCE_RANGE:
            return cls(CadenceUnit.YEAR, 1, anchor)
        return cls(CadenceUnit.DAY, max(cadence_days, 1), anchor)

    def _nth(self, n: int) -> datetime.date:
        """The ``n``-th date of the series; ``0`` is the anchor."""
        if self.unit == CadenceUnit.DAY:
            return self.anchor + datetime.timedelta(days=n * self.count)
        if self.unit == CadenceUnit.MONTH:
            months = self.anchor.year * 12 + self.anchor.month - 1 + n * self.count
            return _clamped(months // 12, months % 12 + 1, self.anchor.day)
        return _clamped(self.anchor.year + n * self.count, self.anchor.month, self.anchor.day)

    def _index_at_or_after(self, day: datetime.date) -> int:
        """The smallest ``n`` whose date is on or after ``day``."""
        if self.unit == CadenceUnit.DAY:
            gap = (day - self.anchor).days
            n = -((-gap) // self.count)  # ceiling division
        elif self.unit == CadenceUnit.MONTH:
            n = (day.year - self.anchor.year) * 12 + day.month - self.anchor.month
        else:
            n = day.year - self.anchor.year
        # The estimate is at most one step either side of the answer.
        while self._nth(n - 1) >= day:
            n -= 1
        while self._nth(n) < day:
            n += 1
        return n

    def between(self, start: datetime.date, end: datetime.date) -> Iterator[datetime.date]:
        """Every date of the series in ``[start, end]``, in order."""
        if end < start:
            return
        n = self._index_at_or_after(start)
        current = self._nth(n)
        while current <= end:
            yield current
            n += 1
            current = self._nth(n)

    def after(self, day: datetime.date) -> datetime.date:
        """The first date of the series strictly after ``day``."""
        return self._nth(self._index_at_or_after(day + datetime.timedelta(days=1)))
