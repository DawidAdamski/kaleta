# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_browser_user_id, get_session
from kaleta.auth.budget_month import BudgetMonthStore
from kaleta.exceptions import ValidationError
from kaleta.schemas.budget import (
    MAX_PLAN_YEARS,
    BudgetBulkUpsertRequest,
    BudgetCategoryOption,
    BudgetCopyForwardRequest,
    BudgetCopyPreviousRequest,
    BudgetCreate,
    BudgetMonth,
    BudgetMonthCreate,
    BudgetMonthResponse,
    BudgetMonthRow,
    BudgetPeriodResponse,
    BudgetPlanCellResponse,
    BudgetPlanCellUpdate,
    BudgetPlanMonthsUpdate,
    BudgetPlanResponse,
    BudgetPlanRow,
    BudgetPlanYearlyUpdate,
    BudgetPlanYearResponse,
    BudgetRange,
    BudgetRealizationResponse,
    BudgetRealizationRow,
    BudgetRealizationTotals,
    BudgetResponse,
    BudgetSummaryResponse,
    BudgetSummaryRow,
    BudgetUpdate,
    BudgetWriteCountResponse,
    BudgetYear,
)
from kaleta.services.budget_service import (
    BudgetService,
    RealizationTotals,
    budget_period_for_date,
    copy_target_month,
    date_range_for_key,
    period_years,
    plan_chip_years,
)

_404: dict[int | str, dict[str, Any]] = {404: {"description": "Budget entry not found"}}

router = APIRouter(prefix="/budgets", tags=["Budgets"])


@router.get(
    "/",
    response_model=list[BudgetResponse],
    summary="List budgets",
    description=(
        "Returns all budget entries. Use `year` to filter by year, "
        "and `month` (1–12) together with `year` to narrow down to a specific month."
    ),
)
async def list_budgets(
    year: int | None = Query(None, description="Filter by year"),
    month: int | None = Query(None, ge=1, le=12, description="Filter by month (requires year)"),
    session: AsyncSession = Depends(get_session),
) -> list[BudgetResponse]:
    budgets = await BudgetService(session).list(month=month, year=year)
    return [BudgetResponse.model_validate(budget) for budget in budgets]


@router.post(
    "/",
    response_model=BudgetResponse,
    status_code=201,
    summary="Create or update a budget entry",
    description=(
        "Upserts a budget for the given category + month + year. "
        "If an entry already exists it is updated in place. "
        "`amount` must be greater than 0. "
        "Note: always returns 201 regardless of whether a new entry was created or an existing one "
        "updated."
    ),
)
async def create_budget(
    data: BudgetCreate,
    session: AsyncSession = Depends(get_session),
) -> BudgetResponse:
    return BudgetResponse.model_validate(await BudgetService(session).upsert(data))


@router.get(
    "/realization",
    response_model=BudgetRealizationResponse,
    summary="Budget realization for a month",
    description=(
        "Plan against actual expense, per category, for one month — the Budgets page's "
        "Realization tab. Rows run worst pace first (over, warning, on track). "
        "`as_of` (default today) sets how much of the month has elapsed. A category "
        "with spending but no plan has `used_pct` and `pace_delta` null and is `over`."
    ),
)
async def budget_realization(
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    as_of: datetime.date | None = Query(None, description="Reference day; today if left out"),
    session: AsyncSession = Depends(get_session),
) -> BudgetRealizationResponse:
    day = as_of or datetime.date.today()
    rows = await BudgetService(session).realization_for_month(year, month, today=day)
    return BudgetRealizationResponse(
        year=year,
        month=month,
        as_of=day,
        totals=BudgetRealizationTotals.model_validate(RealizationTotals.of(rows)),
        categories=[BudgetRealizationRow.model_validate(row) for row in rows],
    )


@router.get(
    "/summary",
    response_model=BudgetSummaryResponse,
    summary="Budget against actual over a date range",
    description=(
        "Per expense category, by name: the budget and the spending between `start` and "
        "`end`, both inclusive. Budgets count whole months for every month the range "
        "touches; spending counts only the dates inside it. Instead of the two dates, "
        "`range` names one of the Overview tab's ranges, resolved against today."
    ),
    responses={422: {"description": "`end` before `start`, or neither dates nor `range`"}},
)
async def budget_summary(
    start: datetime.date | None = Query(None, description="Range start (inclusive)"),
    end: datetime.date | None = Query(None, description="Range end (inclusive)"),
    range_key: BudgetRange | None = Query(
        None, alias="range", description="A named range instead of `start` and `end`"
    ),
    session: AsyncSession = Depends(get_session),
) -> BudgetSummaryResponse:
    if range_key is not None:
        if start is not None or end is not None:
            raise ValidationError(
                "Give either `range` or `start` and `end`, not both.",
                message_key="errors.budget.range_or_dates",
                field="range",
            )
        start, end = date_range_for_key(range_key.value)
    elif start is None or end is None:
        raise ValidationError(
            "Give `start` and `end`, or `range`.",
            message_key="errors.budget.range_or_dates",
            field="start" if start is None else "end",
        )
    rows = await BudgetService(session).range_summary(start, end)
    return BudgetSummaryResponse(
        start=start, end=end, categories=[BudgetSummaryRow.model_validate(r) for r in rows]
    )


@router.get(
    "/period",
    response_model=BudgetPeriodResponse,
    summary="The budget month of today",
    description=(
        "The month the Budgets page opens on: today's, or the month before while today "
        "is before the start day of a budget month that Settings keeps for this browser. "
        "For cookie sessions only: a bearer token is refused with 401."
    ),
)
async def budget_period(
    _browser_user_id: int = Depends(get_browser_user_id),
    _session: AsyncSession = Depends(get_session),
) -> BudgetPeriodResponse:
    today = datetime.date.today()
    start_day = BudgetMonthStore.start_day()
    year, month = budget_period_for_date(today, start_day=start_day)
    years = sorted({*period_years(today=today), year})
    return BudgetPeriodResponse(year=year, month=month, start_day=start_day, years=years)


@router.get(
    "/month",
    response_model=BudgetMonthResponse,
    summary="One month's budgets, to edit",
    description=(
        "The month's budget rows by category name (with spending that has no budget at "
        "0), and the expense categories that have neither, which can be given one."
    ),
)
async def month_budgets(
    year: BudgetYear = Query(...),
    month: BudgetMonth = Query(...),
    session: AsyncSession = Depends(get_session),
) -> BudgetMonthResponse:
    found = await BudgetService(session).month_budgets(year, month)
    return BudgetMonthResponse(
        year=year,
        month=month,
        budgets=[BudgetMonthRow.model_validate(row) for row in found.rows],
        available=[
            BudgetCategoryOption(id=cid, label=label) for cid, label in found.available.items()
        ],
    )


@router.post(
    "/month",
    response_model=BudgetPlanCellResponse,
    status_code=201,
    summary="Give a category a budget for one month",
    description=(
        "Writes the month's budget of an expense category; one it had is replaced. The "
        "amount is rounded to cents and must be above 0. A category that does not exist "
        "answers 404."
    ),
)
async def add_month_budget(
    data: BudgetMonthCreate,
    session: AsyncSession = Depends(get_session),
) -> BudgetPlanCellResponse:
    amount = await BudgetService(session).set_month(
        data.category_id, data.year, data.month, data.amount
    )
    return BudgetPlanCellResponse(
        category_id=data.category_id, year=data.year, month=data.month, amount=amount
    )


@router.get(
    "/plan",
    response_model=BudgetPlanResponse,
    summary="The annual plan grid",
    description=(
        "Per expense category, parents each followed by their children: the planned and "
        "the actual amount of every month of the latest of `years`, last December's "
        "spending, and the spending of the earlier `years` as reference rows. `month` is "
        "the month the page shows, which decides where copy-forward aims by default."
    ),
)
async def plan_grid(
    years: list[BudgetYear] = Query(..., min_length=1, max_length=MAX_PLAN_YEARS),
    month: BudgetMonth | None = Query(None, description="The page's month; today's if left out"),
    session: AsyncSession = Depends(get_session),
) -> BudgetPlanResponse:
    today = datetime.date.today()
    grid = await BudgetService(session).load_annual_plan_grid(years)
    slice_ = grid.year_slice
    return BudgetPlanResponse(
        edit_year=grid.edit_year,
        reference_years=list(grid.reference_years),
        chip_years=list(plan_chip_years(years, today=today)),
        current_month=today.month if grid.edit_year == today.year else None,
        copy_target_month=copy_target_month(month or today.month),
        rows=[BudgetPlanRow.model_validate(row) for row in slice_.rows],
        month_planned_totals=list(slice_.month_planned_totals),
        month_actual_totals=list(slice_.month_actual_totals),
        month_over_totals=list(slice_.month_over_totals),
        grand_planned=slice_.grand_planned,
        grand_actual=slice_.grand_actual,
        prev_december_actual_total=slice_.prev_december_actual_total,
    )


@router.put(
    "/plan/cell",
    response_model=BudgetPlanCellResponse,
    summary="Set or clear one month of a category",
    description=(
        "An amount above 0 is the month's budget. 0 removes it; an amount below 0 is "
        "taken as 0. A category that does not exist answers 404."
    ),
)
async def set_plan_cell(
    data: BudgetPlanCellUpdate,
    session: AsyncSession = Depends(get_session),
) -> BudgetPlanCellResponse:
    amount = await BudgetService(session).set_month(
        data.category_id, data.year, data.month, data.amount
    )
    return BudgetPlanCellResponse(
        category_id=data.category_id, year=data.year, month=data.month, amount=amount
    )


@router.put(
    "/plan/months",
    response_model=BudgetPlanYearResponse,
    summary="One amount for every month of a category's year",
    description="Writes the twelve months at once, all or none. The amount must be above 0.",
)
async def set_plan_months(
    data: BudgetPlanMonthsUpdate,
    session: AsyncSession = Depends(get_session),
) -> BudgetPlanYearResponse:
    months = await BudgetService(session).fill_year(data.category_id, data.year, data.amount)
    return BudgetPlanYearResponse(category_id=data.category_id, year=data.year, months=list(months))


@router.put(
    "/plan/yearly-total",
    response_model=BudgetPlanYearResponse,
    summary="Split a yearly total over a category's twelve months",
    description=(
        "Each month gets a twelfth, rounded to the cent; the cents left over go to "
        "December, November and October, so the months add up to the total. All or none."
    ),
)
async def set_plan_yearly_total(
    data: BudgetPlanYearlyUpdate,
    session: AsyncSession = Depends(get_session),
) -> BudgetPlanYearResponse:
    months = await BudgetService(session).spread_year(
        data.category_id, data.year, data.yearly_total
    )
    return BudgetPlanYearResponse(category_id=data.category_id, year=data.year, months=list(months))


@router.delete(
    "/plan/{category_id}/{year}",
    status_code=204,
    summary="Clear every month of a category's year",
    description="Removes the twelve months at once. A category that does not exist answers 404.",
)
async def clear_plan_year(
    category_id: int = Path(..., ge=1, le=2**31 - 1),
    year: int = Path(..., ge=2000, le=2100),
    session: AsyncSession = Depends(get_session),
) -> None:
    await BudgetService(session).clear_year(category_id, year)


@router.post(
    "/copy-previous",
    response_model=BudgetWriteCountResponse,
    summary="Copy the month before into a month",
    description=(
        "Copies every budget of the month before `year`/`month` into it; January takes "
        "December of the year before. Amounts the month already has are kept unless "
        "`overwrite` is true. `written` counts the rows created or updated."
    ),
)
async def copy_previous_month(
    data: BudgetCopyPreviousRequest,
    session: AsyncSession = Depends(get_session),
) -> BudgetWriteCountResponse:
    written = await BudgetService(session).copy_previous(
        data.year, data.month, overwrite=data.overwrite
    )
    return BudgetWriteCountResponse(written=written)


@router.post(
    "/copy-forward",
    response_model=BudgetWriteCountResponse,
    summary="Copy one month's budgets into another",
    description=(
        "Copies every budget row of the source month into the target month in one "
        "statement. Amounts the target already has are kept unless `overwrite` is true. "
        "`written` counts the rows created or updated."
    ),
)
async def copy_budgets_forward(
    data: BudgetCopyForwardRequest,
    session: AsyncSession = Depends(get_session),
) -> BudgetWriteCountResponse:
    written = await BudgetService(session).copy_forward(
        data.from_year, data.from_month, data.to_year, data.to_month, overwrite=data.overwrite
    )
    return BudgetWriteCountResponse(written=written)


@router.post(
    "/bulk",
    response_model=BudgetWriteCountResponse,
    summary="Create or update many budgets at once",
    description=(
        "Upserts up to 1000 entries in one statement, all or none. Entries sharing a "
        "category, month and year are summed, and `written` counts distinct keys. "
        "Every category must exist."
    ),
    responses={422: {"description": "An unknown category; nothing is written"}},
)
async def bulk_upsert_budgets(
    data: BudgetBulkUpsertRequest,
    session: AsyncSession = Depends(get_session),
) -> BudgetWriteCountResponse:
    return BudgetWriteCountResponse(written=await BudgetService(session).bulk_upsert(data.entries))


@router.get(
    "/{budget_id}",
    response_model=BudgetResponse,
    summary="Get budget entry by ID",
    responses=_404,
)
async def get_budget(
    budget_id: int,
    session: AsyncSession = Depends(get_session),
) -> BudgetResponse:
    budget = await BudgetService(session).get(budget_id)
    if not budget:
        raise HTTPException(status_code=404, detail="Budget entry not found")
    return BudgetResponse.model_validate(budget)


@router.put(
    "/{budget_id}",
    response_model=BudgetResponse,
    summary="Update a budget entry",
    description=(
        "Partially updates a budget entry. "
        "`month` and `year` must always be provided together, or neither."
    ),
    responses=_404,
)
async def update_budget(
    budget_id: int,
    data: BudgetUpdate,
    session: AsyncSession = Depends(get_session),
) -> BudgetResponse:
    updated = await BudgetService(session).update(budget_id, data)
    if updated is None:
        raise HTTPException(status_code=404, detail="Budget entry not found")
    return BudgetResponse.model_validate(updated)


@router.delete("/{budget_id}", status_code=204, summary="Delete a budget entry", responses=_404)
async def delete_budget(
    budget_id: int,
    session: AsyncSession = Depends(get_session),
) -> None:
    svc = BudgetService(session)
    if not await svc.get(budget_id):
        raise HTTPException(status_code=404, detail="Budget entry not found")
    await svc.delete(budget_id)
