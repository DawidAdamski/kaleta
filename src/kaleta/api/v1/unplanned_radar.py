# SPDX-License-Identifier: AGPL-3.0-or-later
"""The unplanned expenses radar: irregular costs that repeat, one click from a plan."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.schemas.unplanned_radar import (
    RadarCandidateAction,
    RadarCandidatePlan,
    RadarPanel,
    RadarPlanned,
)
from kaleta.services.unplanned_radar_service import UnplannedRadarService

router = APIRouter(prefix="/unplanned-radar", tags=["Unplanned radar"])

_GONE: dict[int | str, dict[str, Any]] = {
    404: {"description": "The candidate is no longer detected"},
}


@router.get(
    "/",
    response_model=RadarPanel,
    summary="Everything the unplanned expenses radar shows",
    description=(
        "The irregular costs detected over the last three years, biggest yearly cost "
        "first, with their totals and the monthly saving the irregular fund would need; "
        "and the plans that carry charges dated before them, whoever linked them. A "
        "candidate's `account_id` and `category_id` are what a plan made from it starts "
        "with: null when that account is gone or the category is not for expenses."
    ),
)
async def radar_panel(session: AsyncSession = Depends(get_session)) -> RadarPanel:
    return await UnplannedRadarService(session).panel()


@router.post(
    "/candidates/plan",
    response_model=RadarPlanned,
    status_code=201,
    summary="Plan a detected irregular cost",
    description=(
        "Detects again the candidate `key` names, creates a planned expense from it and "
        "links the charges that produced it as its history, in one write. A field left "
        "out takes the candidate's value; `category_id: null` plans without a category. "
        "A category that is not for expenses, or an account or category that does not "
        "exist, is refused at its field."
    ),
    responses={**_GONE, 422: {"description": "Invalid body, or a refused account or category"}},
)
async def plan_candidate(
    data: RadarCandidatePlan,
    session: AsyncSession = Depends(get_session),
) -> RadarPlanned:
    planned = await UnplannedRadarService(session).plan_candidate(data)
    return RadarPlanned(planned_transaction_id=planned.id, name=planned.name)


@router.post(
    "/candidates/dismiss",
    status_code=204,
    summary="Hide a detected irregular cost",
    description="Not a repeating cost: the candidate's payee or merchant is not offered again.",
    responses=_GONE,
)
async def dismiss_candidate(
    data: RadarCandidateAction,
    session: AsyncSession = Depends(get_session),
) -> None:
    await UnplannedRadarService(session).dismiss_by_key(data.key)
