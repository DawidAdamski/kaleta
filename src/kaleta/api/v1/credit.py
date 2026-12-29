# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/credit`` — credit cards and loans, kept beside their CREDIT accounts.

Also the Credit Calculator's simulation of a loan, which saves nothing.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.schemas.credit import (
    CardCreate,
    CardUpdate,
    CardView,
    CreditAccountOption,
    LoanCreate,
    LoanSchedule,
    LoanView,
)
from kaleta.schemas.loan_simulation import LoanSimulation, LoanSimulationRequest
from kaleta.services.credit_service import CreditService
from kaleta.services.loan_simulation_service import LoanSimulationService

_ACCOUNT_REFUSALS: dict[int | str, dict[str, Any]] = {
    409: {"description": "The account has a card or a loan already"},
    422: {"description": "The account does not exist, or it is no credit account"},
}
_CARD_404: dict[int | str, dict[str, Any]] = {404: {"description": "Card not found"}}
_LOAN_404: dict[int | str, dict[str, Any]] = {404: {"description": "Loan not found"}}

#: An id the database can hold; a larger one would fail there instead of here.
IdPath = Annotated[int, Path(ge=1, le=2**31 - 1)]

router = APIRouter(prefix="/credit", tags=["Credit"])


@router.get(
    "/cards",
    response_model=list[CardView],
    summary="List credit cards",
    description="Every card with what its account owes today, by account name.",
)
async def list_cards(session: AsyncSession = Depends(get_session)) -> list[CardView]:
    return await CreditService(session).list_cards()


@router.post(
    "/cards",
    response_model=CardView,
    status_code=201,
    responses=_ACCOUNT_REFUSALS,
    summary="Add a credit card",
    description=(
        "On the credit account ``account_id`` names, which must have no card or loan yet, "
        "or on a new credit account named ``name`` that owes ``owed``. The account and "
        "the card are saved together, or neither is."
    ),
)
async def add_card(data: CardCreate, session: AsyncSession = Depends(get_session)) -> CardView:
    return await CreditService(session).add_card(data)


@router.patch(
    "/cards/{card_id}",
    response_model=CardView,
    responses={**_CARD_404, **_ACCOUNT_REFUSALS},
    summary="Change a card, or move it to another credit account",
)
async def change_card(
    card_id: IdPath, data: CardUpdate, session: AsyncSession = Depends(get_session)
) -> CardView:
    return await CreditService(session).change_card(card_id, data)


@router.get(
    "/accounts",
    response_model=list[CreditAccountOption],
    summary="Credit accounts a card can go on",
    description="Credit accounts with no card and no loan, by name.",
)
async def free_accounts(session: AsyncSession = Depends(get_session)) -> list[CreditAccountOption]:
    return await CreditService(session).free_credit_accounts()


@router.get(
    "/loans",
    response_model=list[LoanView],
    summary="List loans",
    description="Every loan, by start date. The remaining balance is by schedule.",
)
async def list_loans(session: AsyncSession = Depends(get_session)) -> list[LoanView]:
    return await CreditService(session).list_loans()


@router.post(
    "/loans",
    response_model=LoanView,
    status_code=201,
    summary="Add a loan",
    description=(
        "A loan with a new credit account that owes its principal. The account and the "
        "loan are saved together, or neither is."
    ),
)
async def add_loan(data: LoanCreate, session: AsyncSession = Depends(get_session)) -> LoanView:
    return await CreditService(session).add_loan(data)


@router.get(
    "/loans/{loan_id}/schedule",
    response_model=LoanSchedule,
    responses=_LOAN_404,
    summary="A loan's repayment schedule",
    description="The first ``limit`` months, and how many months there are in all.",
)
async def loan_schedule(
    loan_id: IdPath,
    limit: int = Query(600, ge=1, le=600, description="How many months to return"),
    session: AsyncSession = Depends(get_session),
) -> LoanSchedule:
    return await CreditService(session).loan_schedule(loan_id, limit=limit)


@router.post(
    "/simulation",
    response_model=LoanSimulation,
    summary="Work out a loan, month by month",
    description=(
        "The Credit Calculator: equal or decreasing installments, with an optional "
        "payment on top of each month. Nothing is read or saved."
    ),
)
async def simulate_loan(
    data: LoanSimulationRequest,
    _session: AsyncSession = Depends(get_session),
) -> LoanSimulation:
    return LoanSimulationService().simulate(data)
