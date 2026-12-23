# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field
from pydantic_core import PydanticCustomError

from kaleta.models.planned_transaction import RecurrenceFrequency
from kaleta.models.transaction import TransactionType
from kaleta.schemas.fields import MoneyAmount, OptionalText, StrippedText

__all__ = [
    "END_BEFORE_START_KEY",
    "MAX_INTERVAL",
    "PlannedOccurrenceResponse",
    "PlannedPostDueResponse",
    "PlannedPriceAccept",
    "PlannedPriceDrift",
    "PlannedTransactionCreate",
    "PlannedTransactionListItem",
    "PlannedTransactionResponse",
    "PlannedTransactionUpdate",
    "RecurrenceFrequency",
    "TransactionType",
]

#: The longest step a plan may take: a daily plan once a year, a yearly one once in
#: 366 years. A larger one would only push the dates past what a date can hold.
MAX_INTERVAL = 366
END_BEFORE_START_KEY = "errors.planned_transaction.end_before_start"


def _named(value: str | None) -> str | None:
    """A name that is sent must be one; leaving it out of an update is something else."""
    if value is not None and not value:
        raise PydanticCustomError(
            "string_too_short",
            "A planned transaction needs a name",
            {"message_key": "errors.planned_transaction.name_required"},
        )
    return value


def _positive(value: Decimal | None) -> Decimal | None:
    """Above zero once rounded to the grosz: 0.004 is no amount to plan."""
    if value is not None and value <= 0:
        raise PydanticCustomError(
            "greater_than",
            "The amount must be above 0",
            {"message_key": "errors.field.above", "gt": 0},
        )
    return value


def _chosen(value: object) -> object:
    """An id of 0 or below is nothing chosen: said so, not as a number too small."""
    if isinstance(value, int) and not isinstance(value, bool) and value < 1:
        raise PydanticCustomError(
            "not_chosen", "Choose one", {"message_key": "errors.field.choose"}
        )
    return value


def _interval(value: int | None) -> int | None:
    if value is not None and value > MAX_INTERVAL:
        raise PydanticCustomError(
            "interval_too_large",
            "Repeat at most every {max} steps",
            {"message_key": "errors.planned_transaction.interval_too_large", "max": MAX_INTERVAL},
        )
    return value


#: An id the database can hold; a larger one would fail there instead of here.
_RowId = Annotated[int, BeforeValidator(_chosen), Field(ge=1, le=2**31 - 1)]
_Name = Annotated[StrippedText, AfterValidator(_named)]
_Amount = Annotated[MoneyAmount, AfterValidator(_positive)]
_Interval = Annotated[int, Field(ge=1), AfterValidator(_interval)]


class PlannedTransactionCreate(BaseModel):
    name: _Name = Field(..., max_length=100)
    amount: _Amount
    type: TransactionType
    account_id: _RowId
    # Set only for a structured self-transfer (the salary plan): the account
    # the money arrives on. ``None`` posts a single leg on ``account_id``.
    target_account_id: _RowId | None = None
    category_id: _RowId | None = None
    description: OptionalText = Field(default=None, max_length=255)
    payee_id: _RowId | None = None
    #: A payee typed by name: matched, or created, in the same transaction as the
    #: plan. Ignored when ``payee_id`` is set.
    payee_name: OptionalText = Field(default=None, max_length=200)
    frequency: RecurrenceFrequency
    interval: _Interval = 1
    start_date: datetime.date
    end_date: datetime.date | None = None
    is_active: bool = True


class PlannedTransactionUpdate(BaseModel):
    # An unknown field is an error, not a silent no-op: a client that sends a
    # field this schema lacks learns it at once instead of seeing a 200.
    model_config = ConfigDict(extra="forbid")

    name: Annotated[StrippedText | None, AfterValidator(_named)] = Field(
        default=None, max_length=100
    )
    amount: Annotated[MoneyAmount | None, AfterValidator(_positive)] = None
    type: TransactionType | None = None
    account_id: _RowId | None = None
    # Only for a transfer, and never the same account. ``null`` clears it.
    target_account_id: _RowId | None = None
    category_id: _RowId | None = None
    payee_id: _RowId | None = None
    #: As on create; set, it replaces ``payee_id``.
    payee_name: OptionalText = Field(default=None, max_length=200)
    description: OptionalText = Field(default=None, max_length=255)
    frequency: RecurrenceFrequency | None = None
    interval: Annotated[int | None, Field(ge=1), AfterValidator(_interval)] = None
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


class PlannedTransactionListItem(PlannedTransactionResponse):
    """A plan as the list of plans shows it: with the names it points to and its next date."""

    account_name: str = Field(description="The account the money leaves, or arrives on")
    target_account_name: str | None = Field(
        default=None, description="For a transfer to an own account: the account it arrives on"
    )
    category_name: str | None = Field(default=None, description="The category's own name")
    payee_name: str | None = Field(default=None, description="The payee's name")
    signed_amount: Decimal = Field(
        description="The amount as the list writes it: above zero for income, below for the rest"
    )
    next_occurrence: datetime.date | None = Field(
        description="The first date after today the plan falls on; null once it has ended"
    )


class PlannedPostDueResponse(BaseModel):
    """What one press of "Post due" wrote."""

    posted: int = Field(description="How many due occurrences became transactions")


class PlannedPriceAccept(BaseModel):
    """The new price of a plan, as its latest payment showed it."""

    model_config = ConfigDict(extra="forbid")

    amount: _Amount
