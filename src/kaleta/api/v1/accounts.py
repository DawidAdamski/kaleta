# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.exceptions import KaletaError, NotFoundError
from kaleta.schemas.account import (
    AccountActivityResponse,
    AccountCreate,
    AccountOrder,
    AccountResponse,
    AccountUpdate,
)
from kaleta.services.account_service import AccountService

_404: dict[int | str, dict[str, Any]] = {404: {"description": "Account not found"}}

router = APIRouter(prefix="/accounts", tags=["Accounts"])


def _not_found() -> NotFoundError:
    return NotFoundError("Account not found", message_key="errors.account.not_found")


@router.get(
    "/",
    response_model=list[AccountActivityResponse],
    summary="List all accounts",
    description=(
        "Every account with its balance, its newest transaction date and its last import. "
        "By name, or with `order=activity` the ones to look at first: no transactions, then "
        "the oldest newest transaction, then the name."
    ),
)
async def list_accounts(
    order: AccountOrder = Query(default=AccountOrder.NAME, description="`name` or `activity`"),
    session: AsyncSession = Depends(get_session),
) -> list[AccountActivityResponse]:
    return await AccountService(session).list_with_activity(order)


@router.post(
    "/",
    response_model=AccountResponse,
    status_code=201,
    summary="Create an account",
    description=(
        "Creates a new account. `currency` must be a 3-letter ISO 4217 code (e.g. `PLN`, `EUR`). "
        "`balance` is the balance today; with no transactions yet it is also the opening "
        "balance. Afterwards the balance follows the account's transactions. "
        "It is rounded to two places. `institution_id` is optional and must exist."
    ),
)
async def create_account(
    data: AccountCreate,
    session: AsyncSession = Depends(get_session),
) -> AccountResponse:
    svc = AccountService(session)
    created = await svc.create(data)
    response = await svc.get_response(created.id)
    if response is None:
        raise KaletaError(f"Account id={created.id} not found after commit")
    return response


@router.get(
    "/{account_id}",
    response_model=AccountResponse,
    summary="Get account by ID",
    responses=_404,
)
async def get_account(
    account_id: int,
    session: AsyncSession = Depends(get_session),
) -> AccountResponse:
    account = await AccountService(session).get_response(account_id)
    if account is None:
        raise _not_found()
    return account


@router.put(
    "/{account_id}",
    response_model=AccountResponse,
    summary="Update an account",
    description=(
        "Partially updates an account. Only fields included in the request body are changed. "
        "`balance` sets the current balance: the opening balance moves so that it plus the "
        "account's transactions lands on it; no transaction is changed. Leave it out unless "
        "it is meant to change: a transaction added meanwhile would stop counting. "
        "`institution_id: null` clears the institution."
    ),
    responses=_404,
)
async def update_account(
    account_id: int,
    data: AccountUpdate,
    session: AsyncSession = Depends(get_session),
) -> AccountResponse:
    svc = AccountService(session)
    if not await svc.get(account_id):
        raise _not_found()
    await svc.update(account_id, data)
    response = await svc.get_response(account_id)
    if response is None:
        raise _not_found()
    return response


@router.delete("/{account_id}", status_code=204, summary="Delete an account", responses=_404)
async def delete_account(
    account_id: int,
    session: AsyncSession = Depends(get_session),
) -> None:
    svc = AccountService(session)
    if not await svc.get(account_id):
        raise _not_found()
    await svc.delete(account_id)
