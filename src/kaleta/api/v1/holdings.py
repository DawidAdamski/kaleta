# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/holdings`` — holdings, their purchases, prices and contributions (ADR-40)."""

from __future__ import annotations

import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.models.holding import Holding
from kaleta.schemas.holding import (
    ContributionCandidate,
    ContributionLink,
    CurrencyTotalsResponse,
    HoldingCreate,
    HoldingSnapshotResponse,
    HoldingUpdate,
    PurchaseCreate,
    PurchaseResponse,
    PurchaseUpdate,
    ValuationCreate,
    ValuationResponse,
    ValuationUpdate,
)
from kaleta.services.investment_service import InvestmentService

_HOLDING_404: dict[int | str, dict[str, Any]] = {404: {"description": "Holding not found"}}
_PURCHASE_404: dict[int | str, dict[str, Any]] = {404: {"description": "Purchase not found"}}
_VALUATION_404: dict[int | str, dict[str, Any]] = {404: {"description": "Price not found"}}
_LINK_ERRORS: dict[int | str, dict[str, Any]] = {
    404: {"description": "The purchase or the transaction does not exist"},
    409: {"description": "The transaction already pays for another purchase"},
    422: {
        "description": "The transaction is not money leaving your accounts, or it is a "
        "transfer that landed on another of your accounts"
    },
}

router = APIRouter(prefix="/holdings", tags=["Investments"])


def _out(holding: Holding, as_of: datetime.date) -> HoldingSnapshotResponse:
    position = InvestmentService.snapshot_of(holding, as_of).position
    return HoldingSnapshotResponse(
        id=holding.id,
        name=holding.name,
        symbol=holding.symbol,
        kind=holding.kind,
        currency=holding.currency,
        note=holding.note,
        archived=holding.archived,
        created_at=holding.created_at,
        updated_at=holding.updated_at,
        units=position.units,
        cost_basis=position.cost_basis,
        unit_price=position.unit_price,
        value=position.value,
        gain=position.gain,
        gain_pct=position.gain_pct,
        purchases=[PurchaseResponse.model_validate(p) for p in holding.purchases],
        valuations=[ValuationResponse.model_validate(v) for v in holding.valuations],
    )


@router.get("/", response_model=list[HoldingSnapshotResponse], summary="List holdings")
async def list_holdings(
    include_archived: bool = Query(True, description="Include holdings marked archived"),
    as_of: datetime.date | None = Query(None, description="Value the holdings on this day"),
    session: AsyncSession = Depends(get_session),
) -> list[HoldingSnapshotResponse]:
    day = as_of or datetime.date.today()
    holdings = await InvestmentService(session).list(include_archived=include_archived)
    return [_out(h, day) for h in holdings]


@router.post(
    "/",
    response_model=HoldingSnapshotResponse,
    status_code=201,
    summary="Add a holding with its first purchase",
)
async def create_holding(
    data: HoldingCreate, session: AsyncSession = Depends(get_session)
) -> HoldingSnapshotResponse:
    holding = await InvestmentService(session).create(data)
    return _out(holding, datetime.date.today())


# These two are declared before ``GET /{holding_id}``: that route would match
# ``/holdings/totals`` first and answer 422 from its int validation.
@router.get(
    "/totals",
    response_model=list[CurrencyTotalsResponse],
    summary="Value, cost and gain per currency",
    description=(
        "What the holdings still held add up to on a day, one row per currency, ordered by "
        "currency. Archived holdings are left out, and currencies are never summed together."
    ),
)
async def holding_totals(
    as_of: datetime.date | None = Query(None, description="Value the holdings on this day"),
    session: AsyncSession = Depends(get_session),
) -> list[CurrencyTotalsResponse]:
    day = as_of or datetime.date.today()
    snapshots = await InvestmentService(session).snapshots(day)
    return [
        CurrencyTotalsResponse.model_validate(row)
        for row in InvestmentService.totals_by_currency(snapshots)
    ]


@router.get(
    "/contribution-candidates",
    response_model=list[ContributionCandidate],
    summary="Ledger rows that can pay for a purchase",
    description=(
        "Recent expenses and outgoing transfers that left your accounts, newest first, "
        "that no purchase is linked to yet."
    ),
)
async def contribution_candidates(
    limit: int = Query(50, ge=1, le=200),
    session: AsyncSession = Depends(get_session),
) -> list[ContributionCandidate]:
    rows = await InvestmentService(session).contribution_candidates(limit=limit)
    return [
        ContributionCandidate(
            id=tx.id,
            date=tx.date,
            type=tx.type,
            amount=tx.amount,
            description=tx.description,
            account_name=tx.account.name,
            currency=tx.account.currency,
        )
        for tx in rows
    ]


@router.get(
    "/{holding_id}",
    response_model=HoldingSnapshotResponse,
    responses=_HOLDING_404,
    summary="One holding with its figures",
)
async def get_holding(
    holding_id: int,
    as_of: datetime.date | None = Query(None, description="Value the holding on this day"),
    session: AsyncSession = Depends(get_session),
) -> HoldingSnapshotResponse:
    holding = await InvestmentService(session).get(holding_id)
    return _out(holding, as_of or datetime.date.today())


@router.patch(
    "/{holding_id}",
    response_model=HoldingSnapshotResponse,
    responses=_HOLDING_404,
    summary="Rename, re-describe or archive a holding",
)
async def update_holding(
    holding_id: int, data: HoldingUpdate, session: AsyncSession = Depends(get_session)
) -> HoldingSnapshotResponse:
    holding = await InvestmentService(session).update(holding_id, data)
    return _out(holding, datetime.date.today())


@router.delete(
    "/{holding_id}",
    status_code=204,
    responses=_HOLDING_404,
    summary="Delete a holding with its purchases and prices",
)
async def delete_holding(holding_id: int, session: AsyncSession = Depends(get_session)) -> None:
    await InvestmentService(session).delete(holding_id)


@router.post(
    "/{holding_id}/purchases",
    response_model=PurchaseResponse,
    status_code=201,
    responses=_HOLDING_404,
    summary="Record a purchase",
)
async def add_purchase(
    holding_id: int, data: PurchaseCreate, session: AsyncSession = Depends(get_session)
) -> PurchaseResponse:
    purchase = await InvestmentService(session).add_purchase(holding_id, data)
    return PurchaseResponse.model_validate(purchase)


@router.patch(
    "/purchases/{purchase_id}",
    response_model=PurchaseResponse,
    responses=_PURCHASE_404,
    summary="Correct a purchase",
)
async def update_purchase(
    purchase_id: int, data: PurchaseUpdate, session: AsyncSession = Depends(get_session)
) -> PurchaseResponse:
    purchase = await InvestmentService(session).update_purchase(purchase_id, data)
    return PurchaseResponse.model_validate(purchase)


@router.delete(
    "/purchases/{purchase_id}",
    status_code=204,
    responses=_PURCHASE_404,
    summary="Delete a purchase",
)
async def delete_purchase(purchase_id: int, session: AsyncSession = Depends(get_session)) -> None:
    await InvestmentService(session).delete_purchase(purchase_id)


@router.post(
    "/{holding_id}/valuations",
    response_model=ValuationResponse,
    status_code=201,
    responses=_HOLDING_404,
    summary="Set the unit price on a day",
)
async def set_valuation(
    holding_id: int, data: ValuationCreate, session: AsyncSession = Depends(get_session)
) -> ValuationResponse:
    valuation = await InvestmentService(session).set_valuation(holding_id, data)
    return ValuationResponse.model_validate(valuation)


@router.patch(
    "/valuations/{valuation_id}",
    response_model=ValuationResponse,
    responses=_VALUATION_404,
    summary="Correct a price",
    description="Change the unit price. A price on the wrong day is deleted and set again.",
)
async def update_valuation(
    valuation_id: int, data: ValuationUpdate, session: AsyncSession = Depends(get_session)
) -> ValuationResponse:
    valuation = await InvestmentService(session).update_valuation(valuation_id, data)
    return ValuationResponse.model_validate(valuation)


@router.delete(
    "/valuations/{valuation_id}",
    status_code=204,
    responses=_VALUATION_404,
    summary="Delete a price",
)
async def delete_valuation(valuation_id: int, session: AsyncSession = Depends(get_session)) -> None:
    await InvestmentService(session).delete_valuation(valuation_id)


@router.put(
    "/purchases/{purchase_id}/contribution",
    response_model=PurchaseResponse,
    responses=_LINK_ERRORS,
    summary="Link the ledger row that paid for a purchase",
)
async def link_contribution(
    purchase_id: int, data: ContributionLink, session: AsyncSession = Depends(get_session)
) -> PurchaseResponse:
    purchase = await InvestmentService(session).link_contribution(purchase_id, data.transaction_id)
    return PurchaseResponse.model_validate(purchase)


@router.delete(
    "/purchases/{purchase_id}/contribution",
    response_model=PurchaseResponse,
    responses=_PURCHASE_404,
    summary="Unlink a purchase from its ledger row",
)
async def unlink_contribution(
    purchase_id: int, session: AsyncSession = Depends(get_session)
) -> PurchaseResponse:
    purchase = await InvestmentService(session).unlink_contribution(purchase_id)
    return PurchaseResponse.model_validate(purchase)
