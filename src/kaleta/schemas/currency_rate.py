# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import datetime
import enum
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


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
    rate: Decimal = Field(..., gt=Decimal("0"), max_digits=15, decimal_places=6)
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
