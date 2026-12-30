# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the dashboard's money widgets read: one answer per widget, or per group.

Each answer is its own request, so a slow one (the 30-day prediction) never holds
up the others. Percentages are rounded here, to the places the widget writes.
"""

from __future__ import annotations

import datetime
import enum
from decimal import Decimal

from pydantic import BaseModel, Field

from kaleta.schemas.net_worth import NetWorthMonth


class Trend(enum.StrEnum):
    """Which way a figure moved: its colour and its arrow."""

    UP = "up"
    DOWN = "down"
    FLAT = "flat"


class BalanceDeltaResponse(BaseModel):
    """The total's change since ``reference_date``."""

    absolute: Decimal = Field(description="Signed: the total now less the total then")
    percent: Decimal | None = Field(
        description="Of the total then, to two places; none when the total then was 0"
    )
    reference_date: datetime.date
    trend: Trend


class AccountTileResponse(BaseModel):
    id: int
    name: str
    balance: Decimal


class BalanceCardResponse(BaseModel):
    """The ``balance_card`` widget."""

    total: Decimal = Field(
        description="Every account's balance added up as it stands, without conversion"
    )
    delta: BalanceDeltaResponse | None = Field(
        description="None when there is nothing to compare: no money then and none now"
    )
    accounts: list[AccountTileResponse] = Field(
        description="The largest accounts by size, a credit card's debt counting as size"
    )
    other_count: int = Field(description="How many accounts the tiles leave out")
    other_total: Decimal = Field(description="What the accounts left out add up to")


class MonthCardResponse(BaseModel):
    """The ``month_card`` widget: this month, its savings pace, and net worth."""

    year: int
    month: int
    income: Decimal
    expenses: Decimal
    net: Decimal
    rate_pct: Decimal | None = Field(
        description="The share of income kept, to one place; none without income"
    )
    fill_pct: Decimal = Field(description="How full the savings bar is: the rate, 0 to 100")
    target_pct: Decimal
    meets_target: bool
    net_worth: Decimal = Field(description="In the asked-for currency")


class PredictionResponse(BaseModel):
    """The total balance 30 days ahead, as the forecast sees it."""

    as_of: datetime.date
    balance_30d: Decimal | None = Field(
        description="None when the forecast has no answer: too little history, or no model"
    )


class WatchFiguresResponse(BaseModel):
    """The phone's Watch band, less the prediction (``/dashboard/prediction``)."""

    net_worth: Decimal = Field(description="In the asked-for currency")
    savings_rate_pct: Decimal | None = Field(
        description=(
            "The mean rate of the six whole months before this one, to one place; months "
            "without income are left out, and none when no month has a rate"
        )
    )
    target_pct: Decimal
    emergency_cover_months: Decimal | None = Field(
        description="Months of spending the emergency funds cover, to one place"
    )


class NetWorthTrendResponse(BaseModel):
    """The ``net_worth_trend`` widget: twelve months, oldest first."""

    default_currency: str
    history: list[NetWorthMonth]


__all__ = [
    "AccountTileResponse",
    "BalanceCardResponse",
    "BalanceDeltaResponse",
    "MonthCardResponse",
    "NetWorthTrendResponse",
    "PredictionResponse",
    "Trend",
    "WatchFiguresResponse",
]
