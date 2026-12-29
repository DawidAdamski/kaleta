# SPDX-License-Identifier: AGPL-3.0-or-later
"""The four slow figures of the phone dashboard's Watch band."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING

from kaleta.services.forecast_service import ForecastService
from kaleta.services.net_worth_service import NetWorthService
from kaleta.services.report_service import ReportService
from kaleta.services.reserve_fund_service import ReserveFundService

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

__all__ = ["DashboardWatchService", "WatchFigures"]

#: Whole months in the savings-rate mean. The artboard labels it "6-mo avg".
SAVINGS_RATE_MONTHS = 6
_CENT = Decimal("0.01")
_TENTH = Decimal("0.1")


@dataclass(frozen=True, slots=True)
class WatchFigures:
    net_worth: Decimal
    savings_rate_pct: Decimal | None
    predicted_balance_30d: Decimal | None
    emergency_cover_months: Decimal | None


class DashboardWatchService:
    """Net worth, the six-month savings rate, the balance in 30 days, the safety-fund cover."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def figures(self, currency: str) -> WatchFigures:
        net_worth = await NetWorthService(self.session).get_summary(
            history_months=2, default_currency=currency
        )
        # Seven asked for, the last dropped: the current month is in progress, and
        # on the 3rd, before the salary lands, it would pull the mean down by a
        # sixth and put it back a week later. Months without income have no rate
        # and are left out of the mean; none with one is no figure.
        points = await ReportService(self.session).savings_rate(months=SAVINGS_RATE_MONTHS + 1)
        rate = ReportService.mean_savings_rate_pct(points[:-1])
        # The forecaster answers a model that will not fit with no prediction.
        forecast = await ForecastService(self.session).forecast_account(
            account_id=None, horizon_days=30
        )
        predicted = forecast.predicted_balance_30d
        cover = await ReserveFundService(self.session).emergency_cover_months()
        return WatchFigures(
            net_worth=net_worth.net_worth.quantize(_CENT, ROUND_HALF_UP),
            savings_rate_pct=None if rate is None else rate.quantize(_TENTH, ROUND_HALF_UP),
            predicted_balance_30d=(
                None
                if predicted is None
                else Decimal(str(predicted)).quantize(_CENT, ROUND_HALF_UP)
            ),
            emergency_cover_months=(
                None if cover is None else cover.quantize(_TENTH, ROUND_HALF_UP)
            ),
        )
