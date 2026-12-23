# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Annotated, Any, cast

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError

from kaleta.models.transaction import TransactionType, TransferDirection
from kaleta.schemas.categorisation_rule import CategorisationRuleSuggestion
from kaleta.schemas.fields import ColumnAmount, MoneyAmount

__all__ = [
    "SplitBalance",
    "SplitBalanceRequest",
    "TransactionBase",
    "TransactionBulkCategory",
    "TransactionBulkCategoryResponse",
    "TransactionBulkCreate",
    "TransactionBulkCreateResponse",
    "TransactionBulkDelete",
    "TransactionBulkDeleteResponse",
    "TransactionCreate",
    "TransactionResponse",
    "TransactionSplitCreate",
    "TransactionSplitResponse",
    "TransactionTagResponse",
    "TransactionType",
    "TransactionUpdate",
    "TransactionUpdateResponse",
    "TransferCreate",
    "TransferDirection",
    "TransferQuote",
]

CHOOSE_KEY = "errors.field.choose"


def _chosen(value: object) -> object:
    """An id of 0 or below is nothing chosen: said so, not as a number too small."""
    if isinstance(value, int) and not isinstance(value, bool) and value < 1:
        raise PydanticCustomError("not_chosen", "Choose one", {"message_key": CHOOSE_KEY})
    return value


#: An id the database can hold; a larger one would fail there instead of here.
_RowId = Annotated[int, BeforeValidator(_chosen), Field(ge=1, le=2**31 - 1)]

#: What ``Numeric(15, 6)`` holds: nine digits before the point, six after.
RATE_LIMIT = Decimal("1000000000")
RATE_PLACES = 6
EXCHANGE_RATE_INVALID_KEY = "errors.transaction.exchange_rate_invalid"


def rate_fits_column(value: Decimal) -> bool:
    """Above zero, below a billion, and no more than six places (trailing zeros aside)."""
    if not (0 < value < RATE_LIMIT):
        return False
    exponent = value.normalize().as_tuple().exponent
    return not isinstance(exponent, int) or exponent >= -RATE_PLACES


def _exchange_rate(value: Decimal) -> Decimal:
    if not rate_fits_column(value):
        raise PydanticCustomError(
            "exchange_rate",
            "An exchange rate is above zero, below 1,000,000,000 and has at most six places",
            {"message_key": EXCHANGE_RATE_INVALID_KEY},
        )
    return value


#: A rate as the column stores it; anything else is refused, not rounded.
ExchangeRate = Annotated[Decimal, AfterValidator(_exchange_rate)]


def _normalise_notes(value: str | None) -> str | None:
    """Collapse blank/whitespace-only notes to ``None`` (single empty representation)."""
    if value is None:
        return None
    return value.strip() or None


# Long-form note; no length cap — the column is TEXT (plan open question 1).
Notes = Annotated[str | None, AfterValidator(_normalise_notes)]


class TransactionSplitCreate(BaseModel):
    category_id: _RowId | None = None
    amount: ColumnAmount = Field(..., decimal_places=2, gt=Decimal("0"))
    note: str = Field(default="", max_length=255)


class TransactionSplitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    transaction_id: int
    category_id: int | None
    amount: Decimal
    note: str


class TransactionBase(BaseModel):
    account_id: int
    category_id: int | None = None
    payee_id: int | None = None
    amount: ColumnAmount = Field(..., decimal_places=2)
    # Exchange rate for cross-currency transfers: dest_currency per 1 src_currency unit
    exchange_rate: Decimal | None = None
    type: TransactionType
    # Required on a transfer leg (``out`` = money left this account), absent
    # on everything else. See ``TransferDirection``.
    transfer_direction: TransferDirection | None = None
    date: datetime.date
    description: str = Field(default="", max_length=500)
    notes: Notes = None
    is_internal_transfer: bool = False
    is_split: bool = False
    linked_transaction_id: int | None = None
    planned_transaction_id: int | None = None


class TransactionCreate(TransactionBase):
    # The base is read back as well; only a request is held to the columns' bounds.
    account_id: _RowId
    category_id: _RowId | None = None
    payee_id: _RowId | None = None
    linked_transaction_id: _RowId | None = None
    planned_transaction_id: _RowId | None = None
    exchange_rate: ExchangeRate | None = None
    splits: list[TransactionSplitCreate] = Field(default_factory=list)
    tag_ids: list[_RowId] = Field(default_factory=list)
    # Free-text payee typed by the user. Resolved to ``payee_id`` by the
    # service (matched case-insensitively, created when new); ignored when
    # ``payee_id`` is already set.
    payee_name: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def validate_rules(self) -> TransactionCreate:
        if self.is_internal_transfer and self.type != TransactionType.TRANSFER:
            raise ValueError("Internal transfers must have type='transfer'.")
        if self.type == TransactionType.TRANSFER and self.transfer_direction is None:
            raise ValueError("A transfer leg needs transfer_direction ('out' or 'in').")
        if self.type != TransactionType.TRANSFER and self.transfer_direction is not None:
            raise ValueError("Only a transfer leg has a transfer_direction.")
        # Category and split lines are the service's to check (``TransactionService.
        # check_shape``), so that a refusal names its field in the member's language.
        return self


def _as_aware(value: datetime.datetime | None) -> datetime.datetime | None:
    """A timestamp without a zone is UTC: compared with the stored ``timestamptz``,
    a naive one would never be equal and every save would read as stale."""
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=datetime.UTC)
    return value


class TransactionUpdate(BaseModel):
    account_id: _RowId | None = None
    category_id: _RowId | None = None
    payee_id: _RowId | None = None
    amount: ColumnAmount | None = Field(default=None, decimal_places=2)
    type: TransactionType | None = None
    transfer_direction: TransferDirection | None = None
    date: datetime.date | None = None
    description: str | None = Field(default=None, max_length=500)
    notes: Notes = None
    is_internal_transfer: bool | None = None
    is_split: bool | None = None
    linked_transaction_id: _RowId | None = None
    planned_transaction_id: _RowId | None = None
    tag_ids: list[_RowId] | None = None
    splits: list[TransactionSplitCreate] | None = None
    payee_name: str | None = Field(default=None, max_length=200)
    #: The row's ``updated_at`` as the editor loaded it. When given and the row
    #: has changed since, the update is refused (``StaleWriteError``) instead
    #: of overwriting someone else's change; left out, the last write wins.
    expected_updated_at: Annotated[datetime.datetime | None, AfterValidator(_as_aware)] = None


def _tag_id(tag: TransactionTagResponse) -> int:
    return tag.id


class TransactionTagResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    color: str | None
    icon: str | None


class TransactionResponse(TransactionBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    payee_name: str | None = None
    splits: list[TransactionSplitResponse] = Field(default_factory=list)
    #: A holding purchase names this row as the money that paid for it (KAL-INV-004).
    investment_contribution: Annotated[bool, BeforeValidator(lambda v: bool(v))] = False
    created_at: datetime.datetime
    updated_at: datetime.datetime
    #: The tags the row carries, by id. A client that edits tags must see them, or a
    #: PUT with ``tag_ids`` wipes them.
    tags: Annotated[
        list[TransactionTagResponse], AfterValidator(lambda tags: sorted(tags, key=_tag_id))
    ] = Field(default_factory=list)
    #: The member who added the row ("Added by"); ``None`` before attribution.
    user_id: int | None = None

    @model_validator(mode="wrap")
    @classmethod
    def _set_payee_name(cls, value: Any, handler: Any) -> TransactionResponse:
        obj = cast(TransactionResponse, handler(value))
        if hasattr(value, "payee") and value.payee is not None:
            obj.payee_name = value.payee.name
        return obj


class TransactionUpdateResponse(TransactionResponse):
    """The saved row, and a rule worth offering when the save changed its category."""

    #: Set when a plain row moved to another category and that pattern was booked
    #: there often enough (``RuleService.suggest_from_corrections``); never created.
    rule_suggestion: CategorisationRuleSuggestion | None = None


class TransactionBulkCreate(BaseModel):
    """Many simple rows stored in one commit, or none of them."""

    transactions: list[TransactionCreate] = Field(..., min_length=1)


class TransactionBulkCreateResponse(BaseModel):
    created_count: int
    #: The new rows' ids, in the order the request listed them.
    ids: list[int]


class TransactionBulkCategory(BaseModel):
    """One category for many rows, applied to all of them or to none."""

    transaction_ids: list[_RowId] = Field(..., min_length=1)
    category_id: _RowId


class TransactionBulkCategoryResponse(BaseModel):
    updated_count: int


class TransactionBulkDelete(BaseModel):
    """Rows to delete, all of them or none."""

    transaction_ids: list[_RowId] = Field(
        min_length=1,
        max_length=1000,
        description="The rows to delete; the other side of a transfer goes with its row",
    )


class TransactionBulkDeleteResponse(BaseModel):
    deleted_count: int = Field(description="How many rows are gone, other sides included")
    #: Every row that went, lowest id first.
    deleted_ids: list[int]


class TransferQuote(BaseModel):
    """Both sides of a transfer between two currencies, rounded as they are stored."""

    amount: Decimal
    #: Units of the target currency per unit of the source one, to six places.
    exchange_rate: Decimal
    #: What arrives, to the cent.
    to_amount: Decimal


class SplitBalanceRequest(BaseModel):
    """The amount of a row and its split lines, to see what is left to split."""

    amount: MoneyAmount
    #: A line without an amount yet is ``null`` and counts as nothing.
    lines: list[MoneyAmount | None] = Field(default_factory=list, max_length=1000)


class SplitBalance(BaseModel):
    """What the lines leave of the amount, worked out where money is added up."""

    #: The amount less the lines; ``0.00`` when they add up.
    remaining: Decimal
    balanced: bool
    #: What the last line would be to balance them, when that is above zero.
    last_line: Decimal | None = None


class TransferCreate(BaseModel):
    """A new transfer between two of the user's accounts, both legs at once.

    Shape only: which accounts exist, their currencies and the rate rules are
    checked by ``TransactionService.create_transfer_between``.
    """

    from_account_id: _RowId
    to_account_id: _RowId
    amount: ColumnAmount = Field(..., gt=Decimal("0"), decimal_places=2)
    date: datetime.date
    description: str = Field(default="", max_length=500)
    notes: Notes = None
    #: Units of the target currency per unit of the source one; required
    #: between two currencies, refused within one.
    exchange_rate: ExchangeRate | None = None
    #: What arrives, when the bank says so; defaults to amount × rate.
    to_amount: ColumnAmount | None = Field(default=None, gt=Decimal("0"), decimal_places=2)
    #: The plan whose occurrence on ``date`` this transfer posts; the outgoing leg carries it.
    planned_transaction_id: _RowId | None = None
