# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import datetime
import enum
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from pydantic_core import PydanticCustomError


class CurrencyRateCreate(BaseModel):
    date: datetime.date
    from_currency: str = Field(..., min_length=3, max_length=3)
    to_currency: str = Field(..., min_length=3, max_length=3)
    rate: Decimal = Field(..., gt=Decimal("0"))


class RateSource(enum.StrEnum):
    """Where a rate comes from: the family's own table, or the instance's NBP rates."""

    FAMILY = "family"
    NBP = "nbp"


class CurrencyRateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    #: Unique within its ``source`` only: an NBP row's id is ``public.nbp_rates``'.
    id: int
    date: datetime.date
    from_currency: str
    to_currency: str
    rate: Decimal
    created_at: datetime.datetime
    updated_at: datetime.datetime
    #: NBP rows are the instance's; a family can neither edit nor delete them.
    source: RateSource = RateSource.FAMILY


_RATE_PLACES = Decimal("0.000001")


def _six_places(value: Decimal) -> Decimal:
    rounded = value.quantize(_RATE_PLACES, rounding=ROUND_HALF_UP)
    if rounded == 0:
        raise PydanticCustomError(
            "rate_too_small",
            "The rate is 0 at six decimal places",
            {"message_key": "errors.data.rate_too_small"},
        )
    return rounded


#: Three letters, read in capitals: ``eur`` is ``EUR``.
RateCurrency = Annotated[str, StringConstraints(to_upper=True, pattern=r"^[A-Za-z]{3}$")]


class CurrencyRateEntry(BaseModel):
    """A rate a member types: 1 ``from_currency`` is ``rate`` ``to_currency`` on ``date``.

    The date is required and must be a real one; the old form put today in place of a
    date it could not read, without a word.
    """

    date: datetime.date
    from_currency: RateCurrency
    to_currency: RateCurrency
    #: Rounded half up to the six places the table keeps, as the old form's field did;
    #: below a billion, so that it fits ``NUMERIC(15, 6)``.
    rate: Annotated[
        Decimal, Field(gt=Decimal("0"), lt=Decimal("1000000000")), AfterValidator(_six_places)
    ]
    #: Store ``1 / rate`` the other way round as well, so lookups work both ways.
    also_inverse: bool = True


class CurrencyRateRow(CurrencyRateResponse):
    """One line of the rate list."""

    #: ``source:id``, unique across both tables.
    key: str
    #: Only the family's own rates; an NBP row is the instance's.
    deletable: bool


class CurrencyRatesOverview(BaseModel):
    """What the rate card shows: recent rates of the pairs that matter to the member."""

    default_currency: str
    #: Currencies of the family's accounts other than ``default_currency``.
    foreign_currencies: list[str]
    #: Newest first: the family's own rates and the instance's NBP rates.
    rates: list[CurrencyRateRow]
    #: What the add form offers as the currency a rate is for, and which it preselects.
    form_currencies: list[str]
    form_from_currency: str
