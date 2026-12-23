# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from pydantic_core import PydanticCustomError

from kaleta.models.planned_transaction import RecurrenceFrequency
from kaleta.models.transaction import TransactionType

__all__ = [
    "PlannedOccurrenceResponse",
    "PlannedPriceDrift",
    "PlannedTransactionCreate",
    "PlannedTransactionResponse",
    "PlannedTransactionUpdate",
    "RecurrenceFrequency",
    "TransactionType",
]


def _named(value: str) -> str:
    if not value:
        raise PydanticCustomError(
            "blank", "A plan needs a name", {"message_key": "planned.name_required"}
        )
    return value


#: A plan's name: without the space around it, and not blank.
PlanName = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=100), AfterValidator(_named)
]


class PlannedTransactionCreate(BaseModel):
    name: PlanName
    amount: Decimal = Field(..., gt=0, decimal_places=2)
    type: TransactionType
    account_id: int
    # Set only for a structured self-transfer (the salary plan): the account
    # the money arrives on. ``None`` posts a single leg on ``account_id``.
    target_account_id: int | None = None
    category_id: int | None = None
    description: str | None = Field(default=None, max_length=255)
    payee_id: int | None = None
    frequency: RecurrenceFrequency
    interval: int = Field(default=1, ge=1)
    start_date: datetime.date
    end_date: datetime.date | None = None
    is_active: bool = True


class PlannedTransactionUpdate(BaseModel):
    # An unknown field is an error, not a silent no-op: a client that sends a
    # field this schema lacks learns it at once instead of seeing a 200.
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=100)
    amount: Decimal | None = Field(default=None, gt=0, decimal_places=2)
    type: TransactionType | None = None
    account_id: int | None = None
    # Only for a transfer, and never the same account. ``null`` clears it.
    target_account_id: int | None = None
    category_id: int | None = None
    payee_id: int | None = None
    description: str | None = None
    frequency: RecurrenceFrequency | None = None
    interval: int | None = Field(default=None, ge=1)
    start_date: datetime.date | None = None
    end_date: datetime.date | None = None
    is_active: bool | None = None


class PlannedTransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    amount: Decimal
    type: TransactionType
    account_id: int
    target_account_id: int | None = None
    category_id: int | None
    description: str | None
    payee_id: int | None = None
    frequency: RecurrenceFrequency
    interval: int
    start_date: datetime.date
    end_date: datetime.date | None
    is_active: bool
    created_at: datetime.datetime
    updated_at: datetime.datetime


class PlannedOccurrenceResponse(BaseModel):
    """One date a plan falls on, with what it moves that day."""

    model_config = ConfigDict(from_attributes=True)

    date: datetime.date
    amount: Decimal
    type: TransactionType
    account_id: int
    category_id: int | None


class PlannedOccurrenceSkipResponse(BaseModel):
    """An occurrence that will not be posted; it counts as settled."""

    model_config = ConfigDict(from_attributes=True)

    planned_transaction_id: int
    occurrence_date: datetime.date
    created_at: datetime.datetime


class PlannedPriceDrift(BaseModel):
    """A plan whose latest matching payment no longer costs what it planned.

    ``change_pct`` is signed: positive when the price went up.
    """

    planned_id: int
    name: str
    planned_amount: Decimal
    payment_amount: Decimal
    payment_date: datetime.date
    change_pct: Decimal
