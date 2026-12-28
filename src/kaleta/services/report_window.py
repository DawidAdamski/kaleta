# SPDX-License-Identifier: AGPL-3.0-or-later
"""The days a report covers, from the period its page asks for."""

from __future__ import annotations

import datetime
from dataclasses import dataclass

from kaleta.exceptions import ValidationError
from kaleta.services.money_flow_service import month_bounds, year_bounds
from kaleta.services.report_service import check_report_range

_ONE_DAY = datetime.timedelta(days=1)


def _unclear(field: str) -> ValidationError:
    return ValidationError(
        "Ask for a month (`year` and `month`), a year (`year`), or `start` with `end` or `last`.",
        message_key="errors.report.period_unclear",
        field=field,
    )


@dataclass(frozen=True)
class ReportWindow:
    """``[start, end)``: the first day of a report and the day after its last."""

    start: datetime.date
    end: datetime.date

    @property
    def last(self) -> datetime.date:
        """The last day the report covers."""
        return self.end - _ONE_DAY

    @classmethod
    def of(
        cls,
        *,
        year: int | None = None,
        month: int | None = None,
        start: datetime.date | None = None,
        end: datetime.date | None = None,
        last: datetime.date | None = None,
    ) -> ReportWindow:
        """The window of one month, one year, or a range of days.

        A range ends with ``end``, the day after it (as the API always took it),
        or with ``last``, its last day, as a member picks it. A range that ends
        before it starts, or is longer than a report allows, is refused at ``end``
        (``check_report_range``); a request that names no one period at ``start``.
        """
        if start is None:
            if year is None or end is not None or last is not None:
                raise _unclear("start")
            if month is None:
                return cls(*year_bounds(year))
            return cls(*month_bounds(year, month))
        if year is not None or month is not None or (end is None) == (last is None):
            raise _unclear("end" if year is None and month is None else "start")
        if end is None:
            if last is None or last == datetime.date.max:
                raise _unclear("end")
            end = last + _ONE_DAY
        check_report_range(start, end)
        return cls(start, end)
