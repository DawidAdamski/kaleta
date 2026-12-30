# SPDX-License-Identifier: AGPL-3.0-or-later
"""The figures of the dashboard's money widgets, with the rules the NiceGUI view held.

One method per widget (or per group of figures that two places share), so that the
API can answer each on its own and a slow one holds up nothing else.
"""

from __future__ import annotations

import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING

from kaleta.schemas.dashboard_money import (
    AccountTileResponse,
    BalanceCardResponse,
    BalanceDeltaResponse,
    MonthCardResponse,
    NetWorthTrendResponse,
    PredictionResponse,
    Trend,
    WatchFiguresResponse,
)
from kaleta.schemas.net_worth import NetWorthMonth
from kaleta.services.account_service import AccountService
from kaleta.services.forecast_service import ForecastService
from kaleta.services.net_worth_service import NetWorthService
from kaleta.services.report_service import SAVINGS_RATE_TARGET_PCT, ReportService
from kaleta.services.reserve_fund_service import ReserveFundService

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

#: Accounts named under the balance hero before the rest become one tile.
ACCOUNT_TILES = 3
#: How far back the balance card compares the total.
DELTA_DAYS = 30
#: The months the savings-rate figure of the Watch band averages.
WATCH_RATE_MONTHS = 6
#: The months the net worth trend draws.
TREND_MONTHS = 12
#: How far ahead the predicted balance looks.
PREDICTION_DAYS = 30

_CENT = Decimal("0.01")
_TENTH = Decimal("0.1")
_HUNDRED = Decimal("100")


def _cents(amount: Decimal) -> Decimal:
    return amount.quantize(_CENT, rounding=ROUND_HALF_UP) + 0


def _tenths(value: Decimal | None) -> Decimal | None:
    return None if value is None else value.quantize(_TENTH, rounding=ROUND_HALF_UP) + 0


def _trend(amount: Decimal) -> Trend:
    if amount > 0:
        return Trend.UP
    return Trend.DOWN if amount < 0 else Trend.FLAT


class DashboardMoneyService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def balance_card(self) -> BalanceCardResponse:
        """The total, its change over 30 days, and the largest accounts by size."""
        reports = ReportService(self.session)
        total = await reports.total_balance()
        delta = await reports.balance_delta_vs_days_ago(DELTA_DAYS)
        breakdown = await AccountService(self.session).balance_breakdown(ACCOUNT_TILES)
        change = None
        if delta.absolute is not None and delta.reference_date is not None:
            change = BalanceDeltaResponse(
                absolute=_cents(delta.absolute),
                percent=None if delta.percent is None else _cents(delta.percent),
                reference_date=delta.reference_date,
                trend=_trend(delta.absolute),
            )
        return BalanceCardResponse(
            total=_cents(total),
            delta=change,
            accounts=[
                AccountTileResponse(id=a.id, name=a.name, balance=_cents(a.balance))
                for a in breakdown.shown
            ],
            other_count=breakdown.hidden_count,
            other_total=_cents(breakdown.hidden_total),
        )

    async def month_card(self, currency: str) -> MonthCardResponse:
        """This month's in, out and net, how much of the income was kept, and net worth."""
        point = await ReportService(self.session).current_month_point()
        rate = point.rate_pct
        fill = Decimal("0") if rate is None else min(max(rate, Decimal("0")), _HUNDRED)
        net_worth = await self._net_worth(currency)
        return MonthCardResponse(
            year=point.year,
            month=point.month,
            income=_cents(point.income),
            expenses=_cents(point.expenses),
            net=_cents(point.savings),
            rate_pct=_tenths(rate),
            fill_pct=_cents(fill),
            target_pct=SAVINGS_RATE_TARGET_PCT,
            meets_target=point.meets_target(SAVINGS_RATE_TARGET_PCT),
            net_worth=net_worth,
        )

    async def watch_figures(self, currency: str) -> WatchFiguresResponse:
        """Net worth, the six-month savings rate and the emergency cover.

        The rate asks for one month more than it averages and drops the last: this
        month is not over, and on the 3rd, before the salary, it would pull the mean
        down for a week.
        """
        points = await ReportService(self.session).savings_rate(months=WATCH_RATE_MONTHS + 1)
        rate = ReportService.mean_savings_rate_pct(points[:-1])
        cover = await ReserveFundService(self.session).emergency_cover_months()
        return WatchFiguresResponse(
            net_worth=await self._net_worth(currency),
            savings_rate_pct=_tenths(rate),
            target_pct=SAVINGS_RATE_TARGET_PCT,
            emergency_cover_months=_tenths(cover),
        )

    async def prediction(self) -> PredictionResponse:
        """The total balance 30 days ahead.

        The model runs in a thread pool, off the event loop, and its answer is kept
        for the family for the rest of the day (``ForecastService``).
        """
        forecast = await ForecastService(self.session).forecast_account(
            account_id=None, horizon_days=PREDICTION_DAYS
        )
        predicted = forecast.predicted_balance_30d
        return PredictionResponse(
            as_of=datetime.date.today(),
            balance_30d=None if predicted is None else _cents(Decimal(str(predicted))),
        )

    async def net_worth_trend(self, currency: str) -> NetWorthTrendResponse:
        summary = await NetWorthService(self.session).get_summary(
            history_months=TREND_MONTHS, default_currency=currency
        )
        return NetWorthTrendResponse(
            default_currency=summary.default_currency,
            history=[
                NetWorthMonth(
                    year=m.year,
                    month=m.month,
                    total_assets=_cents(m.total_assets),
                    total_liabilities=_cents(m.total_liabilities),
                    net_worth=_cents(m.net_worth),
                )
                for m in summary.history
            ],
        )

    async def _net_worth(self, currency: str) -> Decimal:
        summary = await NetWorthService(self.session).get_summary(
            history_months=2, default_currency=currency
        )
        return _cents(summary.net_worth)


__all__ = ["DashboardMoneyService"]
