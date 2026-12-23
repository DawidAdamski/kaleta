# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/payment-calendar``: a month of planned occurrences and subscription charges."""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from kaleta.models.planned_transaction import RecurrenceFrequency
from kaleta.models.transaction import TransactionType

#: The id of a row: within the range of an int32 column.
RowId = Annotated[int, Field(ge=1, le=2**31 - 1)]

#: Which way an item moves money: in, out, or between the member's own accounts.
Direction = Literal["in", "out", "flat"]

#: The step a subscription renews by: every ``count`` days, months or years.
CadenceUnit = Literal["day", "month", "year"]

#: The most occurrences one request may post.
MAX_POSTED = 1000


class CalendarOccurrence(BaseModel):
    """One unposted date of a plan."""

    planned_id: int
    date: datetime.date
    name: str
    amount: Decimal = Field(
        description="Signed by its kind: income plus, expense minus, a transfer unsigned"
    )
    type: TransactionType
    direction: Direction
    account_id: int
    account_name: str
    category_name: str | None
    can_post: bool = Field(
        description="Dated today or earlier: it may be posted, linked or skipped now"
    )
    frequency: RecurrenceFrequency = Field(description="How often the plan repeats")
    interval: int = Field(description="Every this many of `frequency`; 1 for each one")


class CalendarCharge(BaseModel):
    """A subscription charge the calendar projects onto a day; it cannot be posted."""

    subscription_id: int
    name: str
    amount: Decimal = Field(description="Money leaving, so below zero")
    account_name: str | None = Field(
        description=(
            "The account the subscription's newest charge left from: the newest expense "
            "to its payee; null without a payee or such an expense"
        )
    )
    cadence_unit: CadenceUnit = Field(description="What the subscription renews by")
    cadence_count: int = Field(description="Renews every this many of `cadence_unit`")


class CalendarSkip(BaseModel):
    """An occurrence that was skipped, so that the skip can be undone."""

    planned_id: int
    date: datetime.date
    name: str


class CalendarDayResponse(BaseModel):
    date: datetime.date
    weekday: int = Field(description="0 for Monday to 6 for Sunday")
    is_today: bool
    is_weekend: bool
    incoming: Decimal = Field(description="What arrives; zero or above")
    outgoing: Decimal = Field(
        description="What leaves, subscription charges included; zero or below"
    )
    net: Decimal = Field(description="What the day comes to: incoming plus outgoing")
    net_direction: Literal["in", "out"] | None = Field(
        description="Which way the day goes; null when it comes to nothing"
    )
    dots: list[Direction] = Field(
        description="One per item, planned first, then charges; at most eight"
    )
    more: int = Field(description="Items beyond the dots")
    occurrences: list[CalendarOccurrence]
    charges: list[CalendarCharge]
    skipped: list[CalendarSkip]


class CalendarMonthRef(BaseModel):
    year: int
    month: int


class CalendarMonthResponse(BaseModel):
    """A month of the Payment Calendar, as of the server's today."""

    year: int
    month: int
    today: datetime.date
    previous: CalendarMonthRef
    next: CalendarMonthRef
    leading_blanks: int = Field(description="Empty cells before the 1st, weeks start on Monday")
    trailing_blanks: int = Field(description="Empty cells after the last day")
    total_in: Decimal = Field(description="Planned income of the month, charges left out")
    total_out: Decimal = Field(description="Planned expenses of the month, as a positive amount")
    total_net: Decimal
    overdue: list[CalendarOccurrence] = Field(
        description="Unposted occurrences before today in the overdue window, oldest first"
    )
    days: list[CalendarDayResponse]


class OccurrenceRef(BaseModel):
    planned_id: RowId
    date: datetime.date


class PostOccurrencesRequest(BaseModel):
    occurrences: list[OccurrenceRef] = Field(min_length=1, max_length=MAX_POSTED)


class PostDueRequest(BaseModel):
    lookback_days: int = Field(
        default=30, ge=1, le=180, description="How many days back from today to post"
    )


class PostedResponse(BaseModel):
    posted: int = Field(description="How many occurrences are posted now")


class LinkCandidate(BaseModel):
    """A ledger row that could be the occurrence's payment."""

    id: int
    date: datetime.date
    description: str
    amount: Decimal = Field(description="Unsigned")


class LinkRequest(BaseModel):
    transaction_id: RowId
