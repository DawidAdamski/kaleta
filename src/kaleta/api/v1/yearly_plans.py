# SPDX-License-Identifier: AGPL-3.0-or-later
"""The yearly plan of the Budget Builder: read it, total it, preview and apply it."""

from __future__ import annotations

import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_member_language, get_session
from kaleta.schemas.yearly_plan import (
    BudgetBuilderResponse,
    BudgetDiffResponse,
    PlanTotals,
    PlanTotalsRequest,
    YearlyPlanApplied,
    YearlyPlanRequest,
)
from kaleta.services.budget_builder_service import BudgetBuilderService

router = APIRouter(prefix="/yearly-plans", tags=["Yearly plans"])

_CATEGORY_REFUSALS = (
    " A category that does not exist is a 404, and one that is not for expenses a 422,"
    " both at the line's field, such as `variable_lines.0.category_id`."
)


@router.get(
    "/builder",
    response_model=BudgetBuilderResponse,
    summary="Read a year's plan for the Budget Builder",
    description=(
        "The plan, the read-only rows pulled from planned transactions, subscriptions, "
        "loans and reserve funds with their monthly and yearly figures, each section's "
        "total, and the category a new variable line starts with. `year` defaults to the "
        "current one. Cadences and labels are in the language of this browser session, "
        "and in English for a bearer token."
    ),
)
async def read_builder(
    year: int | None = Query(None, ge=2000, le=2100, description="Default: this year"),
    session: AsyncSession = Depends(get_session),
    language: str = Depends(get_member_language),
) -> BudgetBuilderResponse:
    wanted = year if year is not None else datetime.date.today().year
    return await BudgetBuilderService(session).read(wanted, language=language)


@router.post(
    "/totals",
    response_model=PlanTotals,
    summary="Total a plan being edited",
    description=(
        "Each section's yearly total, typed lines and pulled rows. Only the amounts are "
        "read, so the body of `diff` and `apply` does as well. Writes nothing."
    ),
)
async def plan_totals(
    data: PlanTotalsRequest,
    session: AsyncSession = Depends(get_session),
) -> PlanTotals:
    return await BudgetBuilderService(session).totals(data)


@router.post(
    "/diff",
    response_model=BudgetDiffResponse,
    summary="Preview what applying a plan changes",
    description=(
        "The monthly budget rows applying the plan would add or update, and `outcome`: "
        "`changes`, `nothing_to_change` or `empty_plan`. Writes nothing." + _CATEGORY_REFUSALS
    ),
)
async def plan_diff(
    data: YearlyPlanRequest,
    session: AsyncSession = Depends(get_session),
) -> BudgetDiffResponse:
    return await BudgetBuilderService(session).diff(data.to_payload())


@router.post(
    "/apply",
    response_model=YearlyPlanApplied,
    summary="Apply a plan",
    description=(
        "Stores the year's plan and writes its monthly budget rows, all or nothing. A "
        "yearly amount is split into 12 months that add up to it exactly. Applying the "
        "same plan again changes nothing." + _CATEGORY_REFUSALS
    ),
)
async def apply_plan(
    data: YearlyPlanRequest,
    session: AsyncSession = Depends(get_session),
) -> YearlyPlanApplied:
    return await BudgetBuilderService(session).apply(data.to_payload())
