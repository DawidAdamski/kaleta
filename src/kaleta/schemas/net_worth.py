# SPDX-License-Identifier: AGPL-3.0-or-later
"""The balance sheet the Net Worth page draws (``GET /api/v1/net-worth/sheet``)."""

from __future__ import annotations

import enum
from decimal import Decimal

from pydantic import BaseModel

from kaleta.models.account import AccountType
from kaleta.models.asset import AssetType


class NetWorthSide(enum.StrEnum):
    """The side of the balance sheet a line is on."""

    ASSET = "asset"
    LIABILITY = "liability"


class NetWorthAccountLine(BaseModel):
    """One account on its side of the sheet."""

    id: int
    name: str
    type: AccountType
    institution_name: str | None
    currency: str
    side: NetWorthSide
    #: The balance in the account's currency, with its sign.
    balance: Decimal
    #: What the row shows, in the account's currency: the balance on the asset side,
    #: the amount owed (positive) on the liability side.
    amount: Decimal
    #: ``amount`` in the default currency: what the side's total adds up.
    amount_in_default: Decimal
    #: The account's currency is not the default one, so the row says both.
    converted: bool
    #: False when no rate was known and the balance was counted 1:1.
    rate_known: bool


class NetWorthPhysicalAsset(BaseModel):
    """A thing owned, valued in the default currency."""

    id: int
    name: str
    type: AssetType
    value: Decimal
    description: str


class NetWorthInvestment(BaseModel):
    """A holding that is not archived, valued today (ADR-40)."""

    id: int
    name: str
    symbol: str | None
    currency: str
    value: Decimal
    value_in_default: Decimal
    rate_known: bool


class NetWorthMonth(BaseModel):
    """The two sides at the end of one month; the page writes the month's name."""

    year: int
    month: int
    total_assets: Decimal
    total_liabilities: Decimal
    net_worth: Decimal


class NetWorthSplitResponse(BaseModel):
    """The proportional bar, in percent of everything on the sheet."""

    accounts: float
    physical: float
    investments: float
    liabilities: float


class NetWorthSheetResponse(BaseModel):
    """Everything the Net Worth page shows, in ``default_currency``."""

    default_currency: str
    net_worth: Decimal
    total_assets: Decimal
    total_liabilities: Decimal
    #: What the accounts on the asset side hold, without physical assets and holdings.
    account_assets: Decimal
    total_physical_assets: Decimal
    total_investments: Decimal
    #: Against the month before; ``None`` without one.
    delta_30d: Decimal | None
    #: Against the first month of this year; ``None`` in January or without one.
    delta_ytd: Decimal | None
    #: ``None`` when there is nothing on either side.
    split: NetWorthSplitResponse | None
    #: Largest first, by the amount in the default currency.
    assets: list[NetWorthAccountLine]
    liabilities: list[NetWorthAccountLine]
    physical_assets: list[NetWorthPhysicalAsset]
    investments: list[NetWorthInvestment]
    #: Oldest month first, the current one last.
    history: list[NetWorthMonth]
    #: Accounts and holdings counted 1:1 because no rate to the default currency was known.
    unrated: list[str]
