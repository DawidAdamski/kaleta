# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from pydantic_core import PydanticCustomError

from kaleta.models.asset import AssetType
from kaleta.schemas.fields import MoneyAmount

__all__ = [
    "AssetCreate",
    "AssetResponse",
    "AssetType",
    "AssetUpdate",
]

#: The longest note an asset keeps; the old form had no limit, the page shows it as a tooltip.
DESCRIPTION_MAX = 500


def _not_blank(value: str) -> str:
    if not value:
        raise PydanticCustomError(
            "blank", "The name must not be blank", {"message_key": "errors.field.blank"}
        )
    return value


#: A name: stripped, not blank, at most 100 characters.
AssetName = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=100), AfterValidator(_not_blank)
]
#: An asset's worth: not below zero, rounded to the grosz, no larger than its column.
AssetValue = Annotated[MoneyAmount, Field(ge=0)]
AssetNote = Annotated[str, StringConstraints(strip_whitespace=True, max_length=DESCRIPTION_MAX)]


class AssetCreate(BaseModel):
    name: AssetName
    type: AssetType = AssetType.OTHER
    value: AssetValue = Decimal("0.00")
    description: AssetNote = ""
    purchase_date: datetime.date | None = None
    purchase_price: AssetValue | None = None


class AssetUpdate(BaseModel):
    """What changes. ``null`` clears the purchase date or price; it leaves the rest."""

    name: AssetName | None = None
    type: AssetType | None = None
    value: AssetValue | None = None
    description: AssetNote | None = None
    purchase_date: datetime.date | None = None
    purchase_price: AssetValue | None = None


class AssetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    type: AssetType
    value: Decimal
    description: str
    purchase_date: datetime.date | None
    purchase_price: Decimal | None
    created_at: datetime.datetime
    updated_at: datetime.datetime
