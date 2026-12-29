# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.models.asset import AssetType
from kaleta.schemas.analysis import NetWorthSnapshotResponse
from kaleta.schemas.net_worth import (
    NetWorthAccountLine,
    NetWorthInvestment,
    NetWorthMonth,
    NetWorthPhysicalAsset,
    NetWorthSheetResponse,
    NetWorthSide,
    NetWorthSplitResponse,
)
from kaleta.services.net_worth_service import (
    AccountSnapshot,
    NetWorthService,
    balance_sheet_split,
)

router = APIRouter(prefix="/net-worth", tags=["Net worth"])

#: Three capital letters, such as ``PLN``.
CurrencyQuery = Annotated[str, Query(pattern=r"^[A-Z]{3}$")]

#: The months the sheet's chart draws: this one and the twelve before it.
SHEET_MONTHS = 13


@router.get("/", response_model=NetWorthSnapshotResponse, summary="Current net worth snapshot")
async def get_net_worth(
    default_currency: str = Query("PLN", min_length=3, max_length=3),
    session: AsyncSession = Depends(get_session),
) -> NetWorthSnapshotResponse:
    summary = await NetWorthService(session).get_summary(default_currency=default_currency)
    return NetWorthSnapshotResponse(
        total_assets=summary.total_assets,
        total_liabilities=summary.total_liabilities,
        net_worth=summary.net_worth,
        total_investments=summary.total_investments,
        default_currency=summary.default_currency,
        prev_month_net_worth=summary.prev_month_net_worth,
        has_unknown_rates=summary.has_unknown_rates,
    )


def _line(account: AccountSnapshot, default_currency: str) -> NetWorthAccountLine:
    return NetWorthAccountLine(
        id=account.id,
        name=account.name,
        type=account.type,
        institution_name=account.institution_name,
        currency=account.currency,
        side=NetWorthSide.ASSET if account.is_asset else NetWorthSide.LIABILITY,
        balance=account.balance,
        amount=account.shown_amount,
        amount_in_default=account.shown_in_default,
        converted=account.currency != default_currency,
        rate_known=account.rate_known,
    )


@router.get(
    "/sheet",
    response_model=NetWorthSheetResponse,
    summary="The balance sheet, as the Net Worth page shows it",
    description=(
        "Accounts by side, physical assets, holdings and 13 months of history, in "
        "`default_currency`. A balance in another currency is converted at the latest "
        "known rate, or counted 1:1 and named in `unrated` when none is known."
    ),
)
async def get_net_worth_sheet(
    default_currency: CurrencyQuery = "PLN",
    session: AsyncSession = Depends(get_session),
) -> NetWorthSheetResponse:
    summary = await NetWorthService(session).get_summary(
        history_months=SHEET_MONTHS, default_currency=default_currency
    )
    split = balance_sheet_split(summary)
    return NetWorthSheetResponse(
        default_currency=summary.default_currency,
        net_worth=summary.net_worth,
        total_assets=summary.total_assets,
        total_liabilities=summary.total_liabilities,
        account_assets=summary.account_assets,
        total_physical_assets=summary.total_physical_assets,
        total_investments=summary.total_investments,
        delta_30d=summary.delta_30d,
        delta_ytd=summary.delta_ytd,
        split=None
        if split is None
        else NetWorthSplitResponse(
            accounts=split.accounts,
            physical=split.physical,
            investments=split.investments,
            liabilities=split.liabilities,
        ),
        assets=[_line(a, default_currency) for a in summary.asset_accounts],
        liabilities=[_line(a, default_currency) for a in summary.liability_accounts],
        physical_assets=[
            NetWorthPhysicalAsset(
                id=a.id,
                name=a.name,
                type=AssetType(a.type),
                value=a.value,
                description=a.description,
            )
            for a in summary.physical_assets
        ],
        investments=[
            NetWorthInvestment(
                id=i.id,
                name=i.name,
                symbol=i.symbol,
                currency=i.currency,
                value=i.value,
                value_in_default=i.value_in_default,
                rate_known=i.rate_known,
            )
            for i in summary.investments
        ],
        history=[
            NetWorthMonth(
                year=m.year,
                month=m.month,
                total_assets=m.total_assets,
                total_liabilities=m.total_liabilities,
                net_worth=m.net_worth,
            )
            for m in summary.history
        ],
        unrated=summary.unrated_names,
    )
