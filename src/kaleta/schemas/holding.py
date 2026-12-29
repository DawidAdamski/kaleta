# SPDX-License-Identifier: AGPL-3.0-or-later
"""Request and response shapes for investment holdings (ADR-40)."""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field
from pydantic_core import PydanticCustomError

from kaleta.models.holding import InstrumentKind
from kaleta.models.transaction import TransactionType
from kaleta.schemas.fields import OptionalText, StrippedText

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


#: The columns: ``Numeric(20, 8)`` for units, ``Numeric(18, 6)`` for a unit price.
UNITS_PLACES = 8
PRICE_PLACES = 6
_UNITS_LIMIT = Decimal(10) ** (20 - UNITS_PLACES)
_PRICE_LIMIT = Decimal(10) ** (18 - PRICE_PLACES)
MAX_HOLDING_NAME = 100
MAX_SYMBOL = 20
MAX_NOTE = 2000
_RowId = Annotated[int, Field(ge=1, le=2**31 - 1)]


def _fits(places: int, limit: Decimal, key: str) -> AfterValidator:
    """A number its column holds: at most ``places`` decimals, below ``limit``.

    Pydantic's own ``decimal_places`` refusal has no message in the member's language.
    """

    def check(value: Decimal) -> Decimal:
        if value != value.quantize(Decimal(1).scaleb(-places)):
            raise PydanticCustomError(
                "decimal_max_places",
                "Too many decimal places",
                {"message_key": key, "places": places},
            )
        if abs(value) >= limit:
            raise PydanticCustomError(
                "number_too_large",
                "The number is too large",
                {"message_key": "errors.investment.too_large"},
            )
        return value

    return AfterValidator(check)


#: Units bought: above zero, at most eight decimals.
Units = Annotated[Decimal, _fits(UNITS_PLACES, _UNITS_LIMIT, "errors.investment.units_places")]
#: The price of one unit: at most six decimals.
UnitPrice = Annotated[Decimal, _fits(PRICE_PLACES, _PRICE_LIMIT, "errors.investment.price_places")]


def _upper(value: object) -> object:
    return value.strip().upper() if isinstance(value, str) else value


def _currency_code(value: str) -> str:
    if len(value) != 3 or not value.isascii() or not value.isalpha():
        raise PydanticCustomError(
            "currency_code",
            "A currency is three letters, such as PLN",
            {"message_key": "errors.investment.currency"},
        )
    return value


#: ``usd`` is read as ``USD``; anything but three letters is refused.
CurrencyCode = Annotated[str, BeforeValidator(_upper), AfterValidator(_currency_code)]


def _named(value: str | None) -> str | None:
    """A name that is sent must be one; leaving it out of an update is something else."""
    if not value:
        raise PydanticCustomError(
            "blank",
            "A holding needs a name",
            {"message_key": "errors.investment.name_required"},
        )
    return value


class PurchaseCreate(BaseModel):
    purchased_on: datetime.date
    units: Units = Field(..., gt=0)
    unit_price: UnitPrice = Field(..., ge=0)


class PurchaseUpdate(BaseModel):
    purchased_on: datetime.date | None = None
    units: Units | None = Field(default=None, gt=0)
    unit_price: UnitPrice | None = Field(default=None, ge=0)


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
    unit_price: UnitPrice = Field(..., ge=0)


class ValuationUpdate(BaseModel):
    """A corrected price. Only the price: a price on the wrong day is deleted and set again."""

    unit_price: UnitPrice = Field(..., ge=0)


class ValuationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    holding_id: int
    valued_on: datetime.date
    unit_price: Decimal


class HoldingCreate(BaseModel):
    """A new holding. The name and symbol are kept without the space around them, the
    currency in capitals; the page fills the currency in from the member's setting."""

    name: Annotated[StrippedText, AfterValidator(_named)] = Field(..., max_length=MAX_HOLDING_NAME)
    #: Blank is no symbol.
    symbol: OptionalText = Field(default=None, max_length=MAX_SYMBOL)
    kind: InstrumentKind = InstrumentKind.OTHER
    currency: CurrencyCode = "PLN"
    note: str = Field(default="", max_length=MAX_NOTE)
    #: A holding starts with what was bought — KAL-INV-001's "10 units at 420.00".
    first_purchase: PurchaseCreate


class HoldingUpdate(BaseModel):
    # Not `StrippedText | None`: Pydantic then calls a long name "too many items".
    name: Annotated[OptionalText, AfterValidator(_named)] = Field(
        default=None, max_length=MAX_HOLDING_NAME
    )
    symbol: OptionalText = Field(default=None, max_length=MAX_SYMBOL)
    kind: InstrumentKind | None = None
    currency: CurrencyCode | None = None
    note: str | None = Field(default=None, max_length=MAX_NOTE)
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
    transaction_id: _RowId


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
