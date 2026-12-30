# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/dashboard``: the activity cards, one request each.

A due occurrence is posted with ``POST /payment-calendar/post``, and a suggestion is
dismissed with ``PUT /wizard/dismissals/{key}``: the dashboard uses the calls of the
pages those things belong to.
"""

from __future__ import annotations

import datetime

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_current_user_id, get_session
from kaleta.auth.wizard_preferences import WizardPreferences
from kaleta.schemas.analysis import MerchantSpendResponse
from kaleta.schemas.dashboard_activity import (
    DashboardActionItem,
    DashboardActionItemsResponse,
    DashboardBudgetVarianceResponse,
    DashboardLargeExpense,
    DashboardLargestResponse,
    DashboardMerchantsResponse,
    DashboardRecentResponse,
    DashboardRecentRow,
    DashboardUpcomingResponse,
    DashboardVarianceRow,
)
from kaleta.schemas.payment_calendar import CalendarOccurrence
from kaleta.services.dashboard_activity_service import DashboardActivityService
from kaleta.services.payment_calendar_service import direction_of, signed_amount
from kaleta.services.transaction_service import TransactionService

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

_bearer = HTTPBearer(auto_error=False)


@router.get(
    "/action-items",
    response_model=DashboardActionItemsResponse,
    summary="What needs attention",
    description=(
        "What every wizard section needs, most urgent first, at most twelve, without the "
        "suggestions the member dismissed. A bearer token has no browser: nothing is "
        "dismissed for it, as on the wizard hub."
    ),
)
async def read_action_items(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> DashboardActionItemsResponse:
    is_bearer = credentials is not None and credentials.scheme.lower() == "bearer"
    dismissed = (
        frozenset[str]() if is_bearer else await WizardPreferences(session, user_id).dismissed()
    )
    service = DashboardActivityService(session)
    found = await service.action_items(dismissed, today=datetime.date.today())
    return DashboardActionItemsResponse(
        total=found.total,
        more=found.more,
        items=[
            DashboardActionItem(
                kind=item.kind,
                severity=item.severity,
                title_key=item.title_key,
                params=service.message_params(item),
                href=item.href,
            )
            for item in found.shown
        ],
    )


@router.get(
    "/budget-variance",
    response_model=DashboardBudgetVarianceResponse,
    summary="The categories past their plan this month",
    description=(
        "This calendar month's expense categories that spent more than their budget, by "
        "actual spend, at most five. A row is `severe` from 110 percent of its plan."
    ),
)
async def read_budget_variance(
    session: AsyncSession = Depends(get_session),
) -> DashboardBudgetVarianceResponse:
    month = await DashboardActivityService(session).budget_variance(today=datetime.date.today())
    return DashboardBudgetVarianceResponse(
        year=month.year,
        month=month.month,
        has_budgets=month.has_budgets,
        rows=[
            DashboardVarianceRow(
                category=entry.row.category,
                category_id=entry.row.category_id,
                planned=entry.row.planned,
                actual=entry.row.actual,
                overspend=entry.row.overspend,
                spent_pct=entry.spent_pct,
                severity=entry.severity,
            )
            for entry in month.rows
        ],
        budgeted_count=month.budgeted_count,
        over_count=month.over_count,
    )


@router.get(
    "/top-merchants",
    response_model=DashboardMerchantsResponse,
    summary="The payees paid most lately",
    description="The five payees with the largest expenses in the 30 days up to yesterday.",
)
async def read_top_merchants(
    session: AsyncSession = Depends(get_session),
) -> DashboardMerchantsResponse:
    window = await DashboardActivityService(session).top_merchants(today=datetime.date.today())
    return DashboardMerchantsResponse(
        start=window.start,
        last=window.last,
        rows=[
            MerchantSpendResponse(name=r.name, amount=r.amount, count=r.count) for r in window.rows
        ],
    )


@router.get(
    "/largest-expenses",
    response_model=DashboardLargestResponse,
    summary="The largest expenses of the last 30 days",
    description=(
        "The five largest, as `/reports/largest-transactions` counts them: income, "
        "transfers, future dates and personal-loan money are left out."
    ),
)
async def read_largest_expenses(
    session: AsyncSession = Depends(get_session),
) -> DashboardLargestResponse:
    service = DashboardActivityService(session)
    report = await service.largest_expenses(today=datetime.date.today())
    return DashboardLargestResponse(
        start=report.start,
        end=report.end,
        rows=[
            DashboardLargeExpense(
                id=row.id,
                date=row.date,
                label=service.large_expense_label(row.description, row.category),
                category=row.category,
                amount=row.amount,
            )
            for row in report.rows
        ],
    )


@router.get(
    "/upcoming-planned",
    response_model=DashboardUpcomingResponse,
    summary="Planned payments of the next 14 days",
    description=(
        "Unposted occurrences of active plans from today to 14 days ahead, by date, at "
        "most six. One with `can_post` is posted with `POST /payment-calendar/post`."
    ),
)
async def read_upcoming_planned(
    session: AsyncSession = Depends(get_session),
) -> DashboardUpcomingResponse:
    today = datetime.date.today()
    window = await DashboardActivityService(session).upcoming(today=today)
    return DashboardUpcomingResponse(
        start=window.start,
        end=window.end,
        rows=[
            CalendarOccurrence(
                planned_id=occ.planned_id,
                date=occ.date,
                name=occ.name,
                amount=signed_amount(occ),
                type=occ.type,
                direction=direction_of(occ.type),
                account_id=occ.account_id,
                account_name=occ.account_name,
                category_name=occ.category_name,
                can_post=occ.date <= today,
                frequency=occ.frequency,
                interval=occ.interval,
            )
            for occ in window.rows
        ],
    )


@router.get(
    "/recent-transactions",
    response_model=DashboardRecentResponse,
    summary="The latest transactions",
    description=(
        "The ten latest, newest first, with the names of their account and category. "
        "Paired internal transfers are left out."
    ),
)
async def read_recent_transactions(
    session: AsyncSession = Depends(get_session),
) -> DashboardRecentResponse:
    service = DashboardActivityService(session)
    rows = await service.recent()
    return DashboardRecentResponse(
        rows=[
            DashboardRecentRow(
                id=tx.id,
                date=tx.date,
                description=tx.description,
                account=tx.account.name if tx.account else None,
                category=tx.category.name if tx.category else None,
                type=tx.type,
                signed_amount=TransactionService.signed_amount(
                    tx.amount, tx.type, tx.transfer_direction
                ),
                tone=service.tone_of(tx),
            )
            for tx in rows
        ]
    )
