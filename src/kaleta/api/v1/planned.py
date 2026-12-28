# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/planned-transactions`` — scheduled and recurring transactions."""

from __future__ import annotations

import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.exceptions import NotFoundError, ValidationError
from kaleta.models.planned_transaction import PlannedTransaction
from kaleta.schemas.planned_transaction import (
    PlannedOccurrenceResponse,
    PlannedOccurrenceSkipResponse,
    PlannedPostDueResponse,
    PlannedPriceAccept,
    PlannedPriceDrift,
    PlannedTransactionCreate,
    PlannedTransactionListItem,
    PlannedTransactionResponse,
    PlannedTransactionUpdate,
)
from kaleta.services.planned_price_drift_service import PlannedPriceDriftService
from kaleta.services.planned_transaction_service import (
    DEFAULT_OVERDUE_DAYS,
    MAX_OVERDUE_DAYS,
    PlannedListRow,
    PlannedTransactionService,
)

# The longest window one occurrences request may ask for.
MAX_OCCURRENCE_SPAN_DAYS = 366

_404: dict[int | str, dict[str, Any]] = {404: {"description": "Planned transaction not found"}}
_422: dict[int | str, dict[str, Any]] = {
    422: {
        "description": (
            "Invalid body, an account, category or payee that does not exist, "
            "or a required field set to null"
        )
    }
}

router = APIRouter(prefix="/planned-transactions", tags=["Planned transactions"])


def _gone(pt_id: int) -> NotFoundError:
    """The refusal of a plan that is not there, in words a page can show."""
    return NotFoundError(
        f"Planned transaction {pt_id} not found",
        message_key="errors.transaction.planned_not_found",
        params={"planned_transaction_id": pt_id},
    )


def _found(pt: PlannedTransaction | None, pt_id: int) -> PlannedTransactionResponse:
    if pt is None:
        raise _gone(pt_id)
    return PlannedTransactionResponse.model_validate(pt)


def _list_item(row: PlannedListRow) -> PlannedTransactionListItem:
    plan = PlannedTransactionResponse.model_validate(row.plan)
    return PlannedTransactionListItem(
        **plan.model_dump(),
        account_name=row.account_name,
        target_account_name=row.target_account_name,
        category_name=row.category_name,
        payee_name=row.payee_name,
        signed_amount=row.signed_amount,
        next_occurrence=row.next_occurrence,
    )


@router.get(
    "/",
    response_model=list[PlannedTransactionListItem],
    summary="List planned transactions",
    description=(
        "Every plan by start date, then name, with the names of its accounts, category "
        "and payee, and its next date; `active` keeps only active or paused ones."
    ),
)
async def list_planned(
    active: bool | None = Query(None, description="Only active (true) or paused (false) plans"),
    session: AsyncSession = Depends(get_session),
) -> list[PlannedTransactionListItem]:
    rows = await PlannedTransactionService(session).list_rows()
    return [_list_item(row) for row in rows if active is None or row.plan.is_active is active]


@router.get(
    "/price-drifts",
    response_model=list[PlannedPriceDrift],
    summary="Plans whose price changed",
    description=(
        "Active expense plans whose latest new payment came in more than 5% away from "
        "the planned amount, by name. Accept one with `POST /{pt_id}/accept-price`."
    ),
)
async def list_price_drifts(
    session: AsyncSession = Depends(get_session),
) -> list[PlannedPriceDrift]:
    return await PlannedPriceDriftService(session).detect()


@router.post(
    "/",
    response_model=PlannedTransactionResponse,
    status_code=201,
    summary="Create a planned transaction",
    description=(
        "Creates a plan. `target_account_id` makes it a transfer between two of your "
        "own accounts: the money leaves `account_id` and arrives on the target."
    ),
    responses=_422,
)
async def create_planned(
    data: PlannedTransactionCreate,
    session: AsyncSession = Depends(get_session),
) -> PlannedTransactionResponse:
    pt = await PlannedTransactionService(session).create(data)
    return PlannedTransactionResponse.model_validate(pt)


@router.get(
    "/{pt_id}",
    response_model=PlannedTransactionResponse,
    summary="Get a planned transaction",
    responses=_404,
)
async def get_planned(
    pt_id: int,
    session: AsyncSession = Depends(get_session),
) -> PlannedTransactionResponse:
    return _found(await PlannedTransactionService(session).get(pt_id), pt_id)


@router.put(
    "/{pt_id}",
    response_model=PlannedTransactionResponse,
    summary="Update a planned transaction",
    description="Partially updates the plan. Only fields in the body are changed.",
    responses={**_404, **_422},
)
async def update_planned(
    pt_id: int,
    data: PlannedTransactionUpdate,
    session: AsyncSession = Depends(get_session),
) -> PlannedTransactionResponse:
    return _found(await PlannedTransactionService(session).update(pt_id, data), pt_id)


@router.delete(
    "/{pt_id}",
    status_code=204,
    summary="Delete a planned transaction",
    description="Deletes the plan. Transactions already posted from it stay.",
    responses=_404,
)
async def delete_planned(
    pt_id: int,
    session: AsyncSession = Depends(get_session),
) -> None:
    if not await PlannedTransactionService(session).delete(pt_id):
        raise _gone(pt_id)


@router.post(
    "/{pt_id}/toggle-active",
    response_model=PlannedTransactionResponse,
    summary="Pause or resume a planned transaction",
    description="Flips `is_active`. A paused plan is left out of the Payment Calendar.",
    responses=_404,
)
async def toggle_planned(
    pt_id: int,
    session: AsyncSession = Depends(get_session),
) -> PlannedTransactionResponse:
    return _found(await PlannedTransactionService(session).toggle_active(pt_id), pt_id)


@router.post(
    "/{pt_id}/post-due",
    response_model=PlannedPostDueResponse,
    summary="Post a plan's due occurrences",
    description=(
        "Every occurrence of an active plan from `lookback_days` ago up to today that is "
        "not posted, skipped or settled yet becomes a transaction, all of them or none. "
        "A paused plan posts nothing. Posting again posts nothing new."
    ),
    responses=_404,
)
async def post_planned_due(
    pt_id: int,
    lookback_days: int = Query(
        DEFAULT_OVERDUE_DAYS,
        ge=1,
        le=MAX_OVERDUE_DAYS,
        description="How many days back to look; `payment_calendar_overdue_days` of the session",
    ),
    session: AsyncSession = Depends(get_session),
) -> PlannedPostDueResponse:
    service = PlannedTransactionService(session)
    if await service.get(pt_id) is None:
        raise _gone(pt_id)
    posted = await service.post_due(lookback_days=lookback_days, planned_id=pt_id)
    return PlannedPostDueResponse(posted=len(posted))


@router.post(
    "/{pt_id}/accept-price",
    response_model=PlannedTransactionResponse,
    summary="Plan at the price last paid",
    description="Sets the plan's amount to the one its latest payment showed (`/price-drifts`).",
    responses={**_404, **_422},
)
async def accept_planned_price(
    pt_id: int,
    data: PlannedPriceAccept,
    session: AsyncSession = Depends(get_session),
) -> PlannedTransactionResponse:
    if await PlannedTransactionService(session).get(pt_id) is None:
        raise _gone(pt_id)
    await PlannedPriceDriftService(session).accept(pt_id, data.amount)
    return _found(await PlannedTransactionService(session).get(pt_id), pt_id)


@router.get(
    "/{pt_id}/occurrences",
    response_model=list[PlannedOccurrenceResponse],
    summary="List a planned transaction's occurrences",
    description=(
        "The dates the plan falls on between `start` and `end`, both inclusive, with "
        "the amount of each. A paused plan still lists its schedule. The window may "
        f"span at most {MAX_OCCURRENCE_SPAN_DAYS} days."
    ),
    responses={**_404, 422: {"description": "`end` before `start`, or a window too long"}},
)
async def list_planned_occurrences(
    pt_id: int,
    start: datetime.date,
    end: datetime.date,
    session: AsyncSession = Depends(get_session),
) -> list[PlannedOccurrenceResponse]:
    if end < start:
        raise ValidationError("end must not be before start.")
    if (end - start).days > MAX_OCCURRENCE_SPAN_DAYS:
        raise ValidationError(f"The window may span at most {MAX_OCCURRENCE_SPAN_DAYS} days.")
    service = PlannedTransactionService(session)
    if await service.get(pt_id) is None:
        raise NotFoundError(f"Planned transaction {pt_id} not found")
    occurrences = await service.get_occurrences(start, end, active_only=False, planned_id=pt_id)
    return [PlannedOccurrenceResponse.model_validate(o) for o in occurrences]


@router.post(
    "/{pt_id}/occurrences/{occurrence_date}/skip",
    response_model=PlannedOccurrenceSkipResponse,
    summary="Skip one occurrence",
    description=(
        "The occurrence will not be posted: the payment did not happen, or happened "
        "outside the tracked accounts. It leaves the overdue list and the Payment "
        "Calendar, and no transaction is created. Skipping it again returns the same skip."
    ),
    responses={**_404, 422: {"description": "`occurrence_date` is not one of the plan's dates"}},
)
async def skip_planned_occurrence(
    pt_id: int,
    occurrence_date: datetime.date,
    session: AsyncSession = Depends(get_session),
) -> PlannedOccurrenceSkipResponse:
    skip = await PlannedTransactionService(session).skip_occurrence(pt_id, occurrence_date)
    return PlannedOccurrenceSkipResponse.model_validate(skip)


@router.delete(
    "/{pt_id}/occurrences/{occurrence_date}/skip",
    status_code=204,
    summary="Undo a skipped occurrence",
    description="The occurrence is due again: it is back in the calendar and, if past, overdue.",
    responses={404: {"description": "That occurrence is not skipped"}},
)
async def unskip_planned_occurrence(
    pt_id: int,
    occurrence_date: datetime.date,
    session: AsyncSession = Depends(get_session),
) -> None:
    if not await PlannedTransactionService(session).unskip_occurrence(pt_id, occurrence_date):
        raise NotFoundError(
            f"Occurrence {occurrence_date.isoformat()} of plan {pt_id} is not skipped"
        )
