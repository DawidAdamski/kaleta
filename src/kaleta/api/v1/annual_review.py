# SPDX-License-Identifier: AGPL-3.0-or-later
"""The annual review: the year in numbers, the carry into the next, the commitments."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.schemas.annual_review import (
    AnnualSummaryResponse,
    CarryApplied,
    CarryPreview,
    CarryRequest,
    Commitment,
    CommitmentAdjust,
    CommitmentKind,
)
from kaleta.schemas.yearly_plan import BudgetDiffResponse
from kaleta.services.annual_review_service import AnnualReviewService

router = APIRouter(prefix="/annual-review", tags=["Annual review"])

_YEAR = (
    " `year` is one of the last six years (`years` of the summary); another is refused"
    " at the field."
)
_CARRY: dict[int | str, dict[str, Any]] = {
    422: {"description": "Invalid body, or a year the review is not offered for"},
}
_COMMITMENT: dict[int | str, dict[str, Any]] = {
    404: {"description": "No such commitment among those step 3 lists"},
}
_ID = Path(ge=1, le=2**31 - 1)


@router.get(
    "/summary",
    response_model=AnnualSummaryResponse,
    summary="The year in numbers",
    description=(
        "Plan against spending per expense category over `year`, with the totals and "
        "their differences (planned minus actual), and the years a review is offered "
        "for, newest first. A year that is not offered, or none, is the current year."
    ),
)
async def annual_summary(
    year: int | None = Query(None, ge=1, le=9999, description="Default: this year"),
    session: AsyncSession = Depends(get_session),
) -> AnnualSummaryResponse:
    return await AnnualReviewService(session).summary_page(year)


@router.post(
    "/carry",
    response_model=CarryPreview,
    summary="Next year's budgets, carried from this year's",
    description=(
        "Per category, this year's plan, its change in per cent and what it gives next "
        "year. Writes nothing." + _YEAR
    ),
    responses=_CARRY,
)
async def carry(
    data: CarryRequest,
    session: AsyncSession = Depends(get_session),
) -> CarryPreview:
    return await AnnualReviewService(session).carry_preview(data.year, data.adjustments)


@router.post(
    "/carry/diff",
    response_model=BudgetDiffResponse,
    summary="Preview what carrying changes",
    description=(
        "The monthly budget rows of the next year that carrying would add or update, and "
        "`outcome`. Budget rows the carried plan does not cover are left as they are and "
        "not listed. Writes nothing." + _YEAR
    ),
    responses=_CARRY,
)
async def carry_diff(
    data: CarryRequest,
    session: AsyncSession = Depends(get_session),
) -> BudgetDiffResponse:
    return await AnnualReviewService(session).carry_diff(data.year, data.adjustments)


@router.post(
    "/carry/apply",
    response_model=CarryApplied,
    summary="Carry the budgets into the next year",
    description=(
        "Builds the next year's plan again from the budgets as they are now and applies "
        "it: the yearly plan, replacing one that is there, and its monthly budget rows, "
        "all or nothing." + _YEAR
    ),
    responses=_CARRY,
)
async def carry_apply(
    data: CarryRequest,
    session: AsyncSession = Depends(get_session),
) -> CarryApplied:
    return await AnnualReviewService(session).carry_apply(data.year, data.adjustments)


@router.get(
    "/commitments",
    response_model=list[Commitment],
    summary="The commitments to review",
    description=(
        "Every active subscription not on its way out, then every item of every live "
        "irregular fund that does not reserve for one of them, with its yearly cost."
    ),
)
async def commitments(session: AsyncSession = Depends(get_session)) -> list[Commitment]:
    return await AnnualReviewService(session).commitments()


@router.put(
    "/commitments/{kind}/{commitment_id}",
    status_code=204,
    summary="Adjust a commitment",
    description=(
        "A subscription's new charge, which the irregular-fund item reserving for it "
        "follows, or an item's new yearly amount. One write."
    ),
    responses=_COMMITMENT,
)
async def adjust_commitment(
    kind: CommitmentKind,
    data: CommitmentAdjust,
    commitment_id: int = _ID,
    session: AsyncSession = Depends(get_session),
) -> None:
    await AnnualReviewService(session).adjust(kind, commitment_id, data.amount)


@router.delete(
    "/commitments/{kind}/{commitment_id}",
    status_code=204,
    summary="Drop a commitment",
    description="Cancels the subscription as of today, or deletes the irregular-fund item.",
    responses=_COMMITMENT,
)
async def drop_commitment(
    kind: CommitmentKind,
    commitment_id: int = _ID,
    session: AsyncSession = Depends(get_session),
) -> None:
    await AnnualReviewService(session).drop(kind, commitment_id)
