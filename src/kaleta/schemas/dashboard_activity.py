# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the dashboard's activity cards read: one answer per card.

Every list is already cut to what the card shows, and every figure is signed and
rounded here, so the page only writes them out.
"""

from __future__ import annotations

import datetime
import enum
from decimal import Decimal

from pydantic import BaseModel, Field

from kaleta.schemas.analysis import MerchantSpendResponse
from kaleta.schemas.payment_calendar import CalendarOccurrence, Direction
from kaleta.schemas.transaction import TransactionType
from kaleta.schemas.wizard_actions import ActionKind, ActionSeverity

__all__ = [
    "DashboardActionItem",
    "DashboardActionItemsResponse",
    "DashboardBudgetVarianceResponse",
    "DashboardLargeExpense",
    "DashboardLargestResponse",
    "DashboardMerchantsResponse",
    "DashboardRecentResponse",
    "DashboardRecentRow",
    "DashboardUpcomingResponse",
    "DashboardVarianceRow",
    "VarianceSeverity",
]


class DashboardActionItem(BaseModel):
    """One thing that needs attention, as "Needs attention" lists it."""

    kind: ActionKind
    severity: ActionSeverity
    title_key: str = Field(description="i18n key of the line, to be filled with `params`")
    params: dict[str, str | int] = Field(description="Its values, `count` among them")
    href: str = Field(description="The page that deals with it")


class DashboardActionItemsResponse(BaseModel):
    total: int = Field(description="How many items need attention")
    more: int = Field(description="How many of them are not in `items`")
    items: list[DashboardActionItem] = Field(
        description="The most urgent first, without the suggestions this member dismissed"
    )


class VarianceSeverity(enum.StrEnum):
    """How far past its plan a category went."""

    WARNING = "warning"
    SEVERE = "severe"


class DashboardVarianceRow(BaseModel):
    category: str
    category_id: int | None
    planned: Decimal
    actual: Decimal
    overspend: Decimal = Field(description="Actual minus planned; positive")
    spent_pct: int = Field(description="Actual as a whole percentage of plan")
    severity: VarianceSeverity = Field(description="`severe` from 110 percent of plan")


class DashboardBudgetVarianceResponse(BaseModel):
    year: int
    month: int
    has_budgets: bool = Field(description="Whether the month has any budget or spending row")
    rows: list[DashboardVarianceRow] = Field(
        description="The categories past their plan, by actual spend, at most five"
    )
    budgeted_count: int = Field(description="Categories with a plan above zero this month")
    over_count: int = Field(description="How many of them spent past it, all of them counted")


class DashboardMerchantsResponse(BaseModel):
    start: datetime.date
    last: datetime.date = Field(description="The last day counted: yesterday")
    rows: list[MerchantSpendResponse]


class DashboardLargeExpense(BaseModel):
    id: int
    date: datetime.date
    label: str = Field(description="The description, or the category when it has none")
    category: str = Field(description="Its name; `—` when the expense has none")
    amount: Decimal


class DashboardLargestResponse(BaseModel):
    start: datetime.date
    end: datetime.date
    rows: list[DashboardLargeExpense]


class DashboardUpcomingResponse(BaseModel):
    start: datetime.date
    end: datetime.date
    rows: list[CalendarOccurrence] = Field(
        description="Unposted occurrences of active plans, by date, at most six"
    )


class DashboardRecentRow(BaseModel):
    id: int
    date: datetime.date
    description: str | None
    account: str | None = Field(description="The account's name")
    category: str | None = Field(description="The category's name; null when it has none")
    type: TransactionType
    signed_amount: Decimal = Field(
        description="Money in plus, money out minus; a transfer leg by its direction"
    )
    tone: Direction = Field(
        description="Its colour: income `in`, expense `out`; a transfer leg or a zero `flat`"
    )


class DashboardRecentResponse(BaseModel):
    rows: list[DashboardRecentRow] = Field(
        description="The ten latest, newest first, without paired internal transfers"
    )
