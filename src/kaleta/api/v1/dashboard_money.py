# SPDX-License-Identifier: AGPL-3.0-or-later
"""The dashboard's money widgets: one GET per widget, or per group two places share.

The other money widgets read routes that exist already: ``/reports/safe-to-spend``,
``/reports/cashflow``, ``/reports/savings-rate``, ``/reports/ytd`` and
``/credit/cards``.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.schemas.dashboard_money import (
    BalanceCardResponse,
    MonthCardResponse,
    NetWorthTrendResponse,
    PredictionResponse,
    WatchFiguresResponse,
)
from kaleta.services.dashboard_money_service import DashboardMoneyService

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

#: The member's currency, three capital letters such as ``PLN``: net worth is
#: converted into it.
CurrencyQuery = Annotated[
    str, Query(pattern=r"^[A-Z]{3}$", description="The currency net worth is counted in")
]


@router.get(
    "/balance",
    response_model=BalanceCardResponse,
    summary="The total balance card",
    description=(
        "The total of every account's balance as it stands (not converted), its change "
        "over the last 30 days, the three largest accounts by size, and how many accounts "
        "and how much they leave out."
    ),
)
async def balance_card(session: AsyncSession = Depends(get_session)) -> BalanceCardResponse:
    return await DashboardMoneyService(session).balance_card()


@router.get(
    "/month",
    response_model=MonthCardResponse,
    summary="The this-month card",
    description=(
        "This month's income, expenses and net, the share of income kept against the "
        "20% target, and net worth in `currency`."
    ),
)
async def month_card(
    currency: CurrencyQuery = "PLN", session: AsyncSession = Depends(get_session)
) -> MonthCardResponse:
    return await DashboardMoneyService(session).month_card(currency)


@router.get(
    "/watch",
    response_model=WatchFiguresResponse,
    summary="The figures of the phone's Watch band",
    description=(
        "Net worth in `currency`, the mean savings rate of the six whole months before "
        "this one, and the months of spending the emergency funds cover. The 30-day "
        "balance is `/dashboard/prediction`, which can be slow."
    ),
)
async def watch_figures(
    currency: CurrencyQuery = "PLN", session: AsyncSession = Depends(get_session)
) -> WatchFiguresResponse:
    return await DashboardMoneyService(session).watch_figures(currency)


@router.get(
    "/prediction",
    response_model=PredictionResponse,
    summary="The total balance in 30 days",
    description=(
        "The forecast's total balance 30 days from today, or null when it has no answer. "
        "The first request of the day fits the model, which can take seconds; the answer "
        "is kept for the family until the day ends."
    ),
)
async def prediction(session: AsyncSession = Depends(get_session)) -> PredictionResponse:
    return await DashboardMoneyService(session).prediction()


@router.get(
    "/net-worth-trend",
    response_model=NetWorthTrendResponse,
    summary="Net worth over the last twelve months",
    description="Net worth at the end of each month, oldest first, in `currency`.",
)
async def net_worth_trend(
    currency: CurrencyQuery = "PLN", session: AsyncSession = Depends(get_session)
) -> NetWorthTrendResponse:
    return await DashboardMoneyService(session).net_worth_trend(currency)
