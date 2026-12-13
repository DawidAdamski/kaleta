# SPDX-License-Identifier: AGPL-3.0-or-later
"""Request and response shapes for investment holdings (ADR-40)."""

from __future__ import annotations

import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from kaleta.models.holding import InstrumentKind
from kaleta.models.transaction import TransactionType

__all__ = [
    "ContributionCandidate",
    "ContributionLink",
    "CurrencyTotalsResponse",
    "HoldingCreate",
    "HoldingResponse",
    "HoldingSnapshotResponse",
    "HoldingUpdate",
    "InstrumentKind",
    "PurchaseCreate",
    "PurchaseResponse",
    "PurchaseUpdate",
    "ValuationCreate",
    "ValuationResponse",
    "ValuationUpdate",
]


class PurchaseCreate(BaseModel):
    purchased_on: datetime.date
    units: Decimal = Field(..., gt=0, max_digits=20, decimal_places=8)
    unit_price: Decimal = Field(..., ge=0, max_digits=18, decimal_places=6)


class PurchaseUpdate(BaseModel):
    purchased_on: datetime.date | None = None
    units: Decimal | None = Field(default=None, gt=0, max_digits=20, decimal_places=8)
    unit_price: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=6)


class PurchaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    holding_id: int
    purchased_on: datetime.date
    units: Decimal
    unit_price: Decimal
    transaction_id: int | None


class ValuationCreate(BaseModel):
    valued_on: datetime.date
    unit_price: Decimal = Field(..., ge=0, max_digits=18, decimal_places=6)


class ValuationUpdate(BaseModel):
    """A corrected price. Only the price: a price on the wrong day is deleted and set again."""

    unit_price: Decimal = Field(..., ge=0, max_digits=18, decimal_places=6)


class ValuationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    holding_id: int
    valued_on: datetime.date
    unit_price: Decimal


class HoldingCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    symbol: str | None = Field(default=None, max_length=20)
    kind: InstrumentKind = InstrumentKind.OTHER
    currency: str = Field(default="PLN", min_length=3, max_length=3)
    note: str = ""
    #: A holding starts with what was bought — KAL-INV-001's "10 units at 420.00".
    first_purchase: PurchaseCreate


class HoldingUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    symbol: str | None = Field(default=None, max_length=20)
    kind: InstrumentKind | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    note: str | None = None
    archived: bool | None = None


class HoldingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    symbol: str | None
    kind: InstrumentKind
    currency: str
    note: str
    archived: bool
    created_at: datetime.datetime
    updated_at: datetime.datetime


class HoldingSnapshotResponse(HoldingResponse):
    """A holding with its figures on a day: units, cost, price, value, gain."""

    units: Decimal
    cost_basis: Decimal
    unit_price: Decimal
    value: Decimal
    gain: Decimal
    gain_pct: Decimal | None
    purchases: list[PurchaseResponse]
    valuations: list[ValuationResponse]


class ContributionLink(BaseModel):
    transaction_id: int


class CurrencyTotalsResponse(BaseModel):
    """Value, cost and gain of the holdings still held in one currency."""

    model_config = ConfigDict(from_attributes=True)

    currency: str
    value: Decimal
    cost_basis: Decimal
    gain: Decimal


class ContributionCandidate(BaseModel):
    """A ledger row that can pay for a purchase — one choice of the link picker."""

    id: int
    date: datetime.date
    type: TransactionType
    amount: Decimal
    description: str
    account_name: str
    #: The paying account's currency, which may differ from the holding's.
    currency: str
