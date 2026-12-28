# SPDX-License-Identifier: AGPL-3.0-or-later
"""Monthly Readiness: four stages that close last month and set this one up.

The month is always the server's current one.
"""

from __future__ import annotations

import datetime
from typing import Any

from fastapi import APIRouter, Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.schemas.monthly_readiness import (
    BillSeenUpdate,
    BudgetsCopied,
    MonthlyReadinessPage,
    StageUpdate,
)
from kaleta.services.monthly_readiness_service import MonthlyReadinessService

router = APIRouter(prefix="/monthly-readiness", tags=["Monthly readiness"])

_NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"description": "No such planned transaction"}}
_MAX_ID = 2_147_483_647


def _this_month() -> tuple[int, int]:
    today = datetime.date.today()
    return today.year, today.month


@router.get(
    "",
    response_model=MonthlyReadinessPage,
    summary="Read this month's four stages",
    description=(
        "Close last month (rows without a category, and the ledger over last month), "
        "confirm income (planned income against what came in), allocate this month "
        "(last month's budgets to copy) and acknowledge bills (this month's planned "
        "payments). Writes nothing."
    ),
)
async def read_readiness(session: AsyncSession = Depends(get_session)) -> MonthlyReadinessPage:
    return await MonthlyReadinessService(session).page(*_this_month())


@router.put(
    "/stages/{stage}",
    response_model=MonthlyReadinessPage,
    summary="Mark a stage done or undone",
    description="All four done stamps the month ready; one undone clears it.",
)
async def mark_stage(
    data: StageUpdate,
    stage: int = Path(ge=1, le=4),
    session: AsyncSession = Depends(get_session),
) -> MonthlyReadinessPage:
    service = MonthlyReadinessService(session)
    await service.mark_stage(*_this_month(), stage, done=data.done)
    return await service.page(*_this_month())


@router.post(
    "/copy-budgets",
    response_model=BudgetsCopied,
    summary="Copy last month's budgets into this one",
    description=(
        "Categories that have a budget this month keep it. Marks stage 3 done in the same "
        "transaction: both happen, or neither."
    ),
)
async def copy_budgets(session: AsyncSession = Depends(get_session)) -> BudgetsCopied:
    service = MonthlyReadinessService(session)
    written = await service.copy_budgets_forward(*_this_month())
    return BudgetsCopied(written=written, page=await service.page(*_this_month()))


@router.put(
    "/bills/{planned_id}",
    response_model=MonthlyReadinessPage,
    responses=_NOT_FOUND,
    summary="Acknowledge a planned bill, or take it back",
    description=(
        "Kept per plan for the month, so every occurrence of a weekly bill shares it. "
        "A plan the family does not have is a 404."
    ),
)
async def acknowledge_bill(
    data: BillSeenUpdate,
    planned_id: int = Path(ge=1, le=_MAX_ID),
    session: AsyncSession = Depends(get_session),
) -> MonthlyReadinessPage:
    service = MonthlyReadinessService(session)
    await service.acknowledge_bill(*_this_month(), planned_id, seen=data.seen)
    return await service.page(*_this_month())
