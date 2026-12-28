# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pay yourself a salary: a safe fixed monthly amount out of irregular income."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.schemas.fields import MoneyAmount
from kaleta.schemas.salary import (
    SalaryBasis,
    SalaryPlanCreate,
    SalaryPlanCreated,
    SalaryProposalResponse,
    SalaryWindow,
)
from kaleta.services.salary_service import DEFAULT_WINDOW_MONTHS, SalaryService

router = APIRouter(prefix="/salary", tags=["Pay yourself a salary"])


@router.get(
    "/proposal",
    response_model=SalaryProposalResponse,
    summary="Propose a monthly salary from recent income",
    description=(
        "Income of the last complete months (the running month never counts), the worst, "
        "median and best of them, the salary the `basis` gives, and the buffer it would "
        "have left after each month. `override` replaces the salary and replays the "
        "buffer; a page drops it when the window or the basis changes. Also the accounts "
        "a transfer can use, the first two by name as its default, the first day of next "
        "month as its start, and `create_refusal_key` when no transfer can be made."
    ),
)
async def read_proposal(
    window_months: SalaryWindow = Query(SalaryWindow(DEFAULT_WINDOW_MONTHS)),
    basis: SalaryBasis = Query(SalaryBasis.WORST),
    override: MoneyAmount | None = Query(None, ge=0),
    session: AsyncSession = Depends(get_session),
) -> SalaryProposalResponse:
    return await SalaryService(session).proposal_page(
        window_months=int(window_months), basis=basis, override=override
    )


@router.post(
    "/plans",
    status_code=201,
    response_model=SalaryPlanCreated,
    responses={404: {"description": "An account the family does not have"}},
    summary="Create the monthly salary transfer",
    description=(
        "A monthly planned transfer of `amount` from one account to the other, starting on "
        "`start_date`. The accounts must differ; one the family does not have is a 404."
    ),
)
async def create_plan(
    data: SalaryPlanCreate,
    session: AsyncSession = Depends(get_session),
) -> SalaryPlanCreated:
    plan = await SalaryService(session).create_salary_plan(data)
    return SalaryPlanCreated(
        id=plan.id, name=plan.name, amount=plan.amount, start_date=plan.start_date
    )
