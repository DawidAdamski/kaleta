# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/payment-calendar``: the month grid of planned payments, and posting them.

Skipping an occurrence and undoing the skip are routes of
``/planned-transactions``; a plan is created there too.
"""

from __future__ import annotations

import datetime
from typing import Any

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.schemas.payment_calendar import (
    CalendarCharge,
    CalendarDayResponse,
    CalendarMonthRef,
    CalendarMonthResponse,
    CalendarOccurrence,
    CalendarSkip,
    LinkCandidate,
    LinkRequest,
    PostDueRequest,
    PostedResponse,
    PostOccurrencesRequest,
)
from kaleta.schemas.wizard_projections import SubscriptionCharge
from kaleta.services.payment_calendar_service import (
    DEFAULT_OVERDUE_DAYS,
    MAX_OVERDUE_DAYS,
    CalendarDay,
    ChargeSource,
    PaymentCalendarService,
    direction_of,
    signed_amount,
)
from kaleta.services.planned_transaction_service import (
    PlannedOccurrence,
    PlannedTransactionService,
)

router = APIRouter(prefix="/payment-calendar", tags=["Payment calendar"])

_OCCURRENCE_REFUSALS: dict[int | str, dict[str, Any]] = {
    404: {"description": "The plan, or the transaction, does not exist"},
    422: {"description": "The date is not one of the plan's occurrences"},
}


def _occurrence(occ: PlannedOccurrence, today: datetime.date) -> CalendarOccurrence:
    return CalendarOccurrence(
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


def _charge(charge: SubscriptionCharge, source: ChargeSource | None) -> CalendarCharge:
    return CalendarCharge(
        subscription_id=charge.subscription_id,
        name=charge.name,
        amount=0 - charge.amount,
        account_name=source.account_name if source else None,
        cadence_unit=source.cadence_unit.value if source else "month",
        cadence_count=source.cadence_count if source else 1,
    )


def _day(
    day: CalendarDay, today: datetime.date, sources: dict[int, ChargeSource]
) -> CalendarDayResponse:
    net = day.marks.net
    return CalendarDayResponse(
        date=day.date,
        weekday=day.date.weekday(),
        is_today=day.is_today,
        is_weekend=day.date.weekday() >= 5,
        incoming=day.incoming,
        # 0 - 0 is 0.00, where -0 would be written "-0.00".
        outgoing=0 - day.outgoing,
        net=net,
        net_direction=None if not net else ("in" if net > 0 else "out"),
        dots=list(day.marks.dots),
        more=day.marks.overflow,
        occurrences=[_occurrence(occ, today) for occ in day.occurrences],
        charges=[_charge(c, sources.get(c.subscription_id)) for c in day.charges],
        skipped=[
            CalendarSkip(planned_id=s.planned_id, date=s.date, name=s.name) for s in day.skipped
        ],
    )


@router.get(
    "/month",
    response_model=CalendarMonthResponse,
    summary="A month of the payment calendar",
    description=(
        "Every day of the month with its unposted planned occurrences, projected "
        "subscription charges and skipped occurrences, and what each day comes to; the "
        "month's planned totals; and the occurrences already late. Without `year` and "
        "`month`, the month of the server's today. `overdue_days` is how far before the "
        "first of the month the overdue list looks; only dates before today are late."
    ),
)
async def calendar_month(
    year: int | None = Query(None, ge=1900, le=2999),
    month: int | None = Query(None, ge=1, le=12),
    overdue_days: int = Query(DEFAULT_OVERDUE_DAYS, ge=1, le=MAX_OVERDUE_DAYS),
    session: AsyncSession = Depends(get_session),
) -> CalendarMonthResponse:
    today = datetime.date.today()
    shown = await PaymentCalendarService(session).month(
        year if year is not None and month is not None else today.year,
        month if year is not None and month is not None else today.month,
        today=today,
        overdue_days=overdue_days,
    )
    return CalendarMonthResponse(
        year=shown.year,
        month=shown.month,
        today=today,
        previous=CalendarMonthRef(year=shown.previous[0], month=shown.previous[1]),
        next=CalendarMonthRef(year=shown.next[0], month=shown.next[1]),
        leading_blanks=shown.leading_blanks,
        trailing_blanks=shown.trailing_blanks,
        total_in=shown.total_in,
        total_out=shown.total_out,
        total_net=shown.total_net,
        overdue=[_occurrence(occ, today) for occ in shown.overdue],
        days=[_day(day, today, shown.charge_sources) for day in shown.days],
    )


@router.post(
    "/post",
    response_model=PostedResponse,
    summary="Post these occurrences",
    description=(
        "Posts exactly the occurrences named, as ledger rows, and nothing else: all of "
        "them or, when one is refused, none. Each must be an occurrence of its plan "
        "dated today or earlier. One already posted counts and is not written twice."
    ),
    responses={
        404: {"description": "A plan does not exist"},
        422: {"description": "A date is not an occurrence of its plan, or not due yet"},
    },
)
async def post_occurrences(
    data: PostOccurrencesRequest,
    session: AsyncSession = Depends(get_session),
) -> PostedResponse:
    posted = await PaymentCalendarService(session).post(
        [(o.planned_id, o.date) for o in data.occurrences], today=datetime.date.today()
    )
    return PostedResponse(posted=len(posted))


@router.post(
    "/post-due",
    response_model=PostedResponse,
    summary="Post everything due",
    description=(
        "Posts every unposted occurrence of an active plan from `lookback_days` before "
        "today up to today, all of them or none."
    ),
)
async def post_due(
    data: PostDueRequest,
    session: AsyncSession = Depends(get_session),
) -> PostedResponse:
    posted = await PaymentCalendarService(session).post_due(
        today=datetime.date.today(), lookback_days=data.lookback_days
    )
    return PostedResponse(posted=len(posted))


@router.get(
    "/occurrences/{planned_id}/{occurrence_date}/link-candidates",
    response_model=list[LinkCandidate],
    summary="Transactions that could have paid an occurrence",
    description=(
        "Rows of the plan's account and type within three days of the occurrence that "
        "no plan claims yet, the closest amount first."
    ),
    responses=_OCCURRENCE_REFUSALS,
)
async def link_candidates(
    occurrence_date: datetime.date,
    planned_id: int = Path(ge=1, le=2**31 - 1),
    session: AsyncSession = Depends(get_session),
) -> list[LinkCandidate]:
    rows = await PlannedTransactionService(session).link_candidates(planned_id, occurrence_date)
    return [
        LinkCandidate(id=tx.id, date=tx.date, description=tx.description, amount=abs(tx.amount))
        for tx in rows
    ]


@router.post(
    "/occurrences/{planned_id}/{occurrence_date}/link",
    status_code=204,
    summary="Settle an occurrence with a transaction already in the ledger",
    description=(
        "Records that the transaction paid the occurrence, so that it is no longer due "
        "and posting it would not write it twice."
    ),
    responses={
        **_OCCURRENCE_REFUSALS,
        409: {
            "description": (
                "The occurrence is settled already, the transaction settles another one, "
                "or it falls on another occurrence of the plan"
            )
        },
    },
)
async def link_occurrence(
    occurrence_date: datetime.date,
    data: LinkRequest,
    planned_id: int = Path(ge=1, le=2**31 - 1),
    session: AsyncSession = Depends(get_session),
) -> None:
    await PlannedTransactionService(session).link_occurrence(
        planned_id, occurrence_date, data.transaction_id
    )
