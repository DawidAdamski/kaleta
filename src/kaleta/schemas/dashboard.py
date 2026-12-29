# SPDX-License-Identifier: AGPL-3.0-or-later
"""The dashboard's layout, its widget catalogue and the Watch band's figures.

The widget ids are the ones the NiceGUI dashboard stored, legacy ones included,
so a layout saved there reads here; ``DashboardLayout`` in the services keeps
the rules about them.
"""

from __future__ import annotations

import datetime
import enum
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field

__all__ = [
    "MAX_LAYOUT_ENTRIES",
    "DashboardBand",
    "DashboardBandName",
    "DashboardLayoutEntry",
    "DashboardLayoutReset",
    "DashboardLayoutResponse",
    "DashboardLayoutUpdate",
    "DashboardWatchResponse",
    "DashboardWidgetId",
    "DashboardWidgetInfo",
    "LayoutEntryInput",
    "WidgetSizeResponse",
]

#: More than the catalogue holds, so a list this long is never a real layout.
MAX_LAYOUT_ENTRIES = 32


class DashboardWidgetId(enum.StrEnum):
    """Every widget the dashboard knows, the seven legacy KPI widgets among them."""

    BALANCE_CARD = "balance_card"
    BUDGET_VARIANCE_MONTH = "budget_variance_month"
    CASHFLOW_CHART = "cashflow_chart"
    CREDIT_UTILIZATION = "credit_utilization"
    LARGEST_TRANSACTIONS = "largest_transactions"
    MONTH_CARD = "month_card"
    MONTH_EXPENSES = "month_expenses"
    MONTH_INCOME = "month_income"
    MONTH_NET = "month_net"
    NET_WORTH = "net_worth"
    NET_WORTH_TREND = "net_worth_trend"
    PREDICTED_30D = "predicted_30d"
    QUICK_ACTIONS = "quick_actions"
    RECENT_TRANSACTIONS = "recent_transactions"
    SAFE_TO_SPEND = "safe_to_spend"
    SAVINGS_RATE_KPI = "savings_rate_kpi"
    SAVINGS_RATE_TREND = "savings_rate_trend"
    TOP_MERCHANTS = "top_merchants"
    TOTAL_BALANCE = "total_balance"
    UPCOMING_PLANNED = "upcoming_planned"
    WIZARD_ACTIONS = "wizard_actions"
    YTD_SUMMARY = "ytd_summary"


DashboardBandName = Literal["now", "month", "watch", "latest"]

#: A span on the 4-column grid.
GridSpan = Annotated[int, Field(ge=1, le=4)]


class LayoutEntryInput(BaseModel):
    """One widget of a layout being saved. A size it may not take, or none, is its default."""

    id: DashboardWidgetId
    cols: GridSpan | None = None
    rows: GridSpan | None = None


class DashboardLayoutUpdate(BaseModel):
    """The whole layout, in its order."""

    entries: list[LayoutEntryInput] = Field(max_length=MAX_LAYOUT_ENTRIES)


class DashboardLayoutReset(BaseModel):
    """``layout``: default order and sizes, the same widgets; ``widgets``: the default dashboard.

    ``enabled`` is what the Customize dialog has ticked, saved or not, for ``layout``;
    without it, the widgets of the saved layout.
    """

    kind: Literal["layout", "widgets"]
    enabled: list[DashboardWidgetId] | None = Field(default=None, max_length=MAX_LAYOUT_ENTRIES)


class WidgetSizeResponse(BaseModel):
    cols: int
    rows: int


class DashboardLayoutEntry(BaseModel):
    id: DashboardWidgetId
    cols: int
    rows: int


class DashboardWidgetInfo(BaseModel):
    """A widget the Customize dialog offers, and the sizes the grid may give it."""

    id: DashboardWidgetId
    title_key: str
    icon: str
    default_size: WidgetSizeResponse
    allowed_sizes: list[WidgetSizeResponse]


class DashboardBand(BaseModel):
    """One band of the phone dashboard; ``watch`` holds figures, not widgets."""

    band: DashboardBandName
    title_key: str
    widgets: list[DashboardWidgetId]


class DashboardLayoutResponse(BaseModel):
    entries: list[DashboardLayoutEntry] = Field(
        description="The desktop grid, in its order, every widget at a size it may take."
    )
    bands: list[DashboardBand] = Field(
        description=(
            "The phone's bands in their fixed order: safe-to-spend leads even when the grid "
            "lacks it, legacy widgets are left out, the Watch band is always there."
        )
    )
    catalogue: list[DashboardWidgetInfo] = Field(
        description="The widgets on offer, in the order Customize lists the ones that are off."
    )
    today: datetime.date = Field(description="The day the figures stand at, for the eyebrow.")


class DashboardWatchResponse(BaseModel):
    """The four slow figures of the phone's Watch band, in the member's currency."""

    net_worth: Decimal
    savings_rate_pct: Decimal | None = Field(
        description="The mean of the last six whole months that had income; none without one."
    )
    predicted_balance_30d: Decimal | None = Field(
        description="All accounts 30 days from now, as the forecast says; none without one."
    )
    emergency_cover_months: Decimal | None = Field(
        description="How many months of expenses the emergency funds cover; none without one."
    )
