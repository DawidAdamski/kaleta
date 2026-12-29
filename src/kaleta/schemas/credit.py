# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import datetime
import enum
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from pydantic_core import PydanticCustomError

from kaleta.schemas.fields import MoneyAmount

#: An id the database can hold; a larger one would fail there instead of here.
_RowId = Annotated[int, Field(ge=1, le=2**31 - 1)]
_CENT = Decimal("0.01")


def _between(low: int, high: int, message_key: str) -> AfterValidator:
    """From ``low`` to ``high``, with the page's own words for a refusal."""

    def check(value: Decimal) -> Decimal:
        if not low <= value <= high:
            raise PydanticCustomError(
                "out_of_range", f"Enter a number from {low} to {high}", {"message_key": message_key}
            )
        return value

    return AfterValidator(check)


def _cents(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


#: A yearly rate in per cent, to two places. The forms always allowed up to 100.
_Apr = Annotated[Decimal, _between(0, 100, "credit.err_apr_range"), AfterValidator(_cents)]
#: Days 29 to 31 are not in every month.
_Day = Annotated[int, _between(1, 28, "credit.err_day_range")]
_Term = Annotated[int, _between(1, 600, "credit.err_term_range")]


def _positive(message_key: str) -> AfterValidator:
    """Above zero, with the page's own words for a refusal."""

    def check(value: Decimal) -> Decimal:
        if value <= 0:
            raise PydanticCustomError(
                "greater_than", "The amount must be greater than 0", {"message_key": message_key}
            )
        return value

    return AfterValidator(check)


def _not_negative(value: Decimal) -> Decimal:
    if value < 0:
        raise PydanticCustomError(
            "greater_than_equal",
            "The amount must not be below 0",
            {"message_key": "errors.field.at_least", "ge": 0},
        )
    return value


def _named(value: str | None) -> str | None:
    """A name that is sent must be one."""
    if value is not None and not value:
        raise PydanticCustomError(
            "string_too_short", "A name is required", {"message_key": "credit.err_name_required"}
        )
    return value


#: Stripped, at most what an account's name may be; blank is refused.
_Name = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=100), AfterValidator(_named)
]
_OptionalName = Annotated[
    str | None, StringConstraints(strip_whitespace=True, max_length=100), AfterValidator(_named)
]
_Limit = Annotated[MoneyAmount, _positive("credit.err_limit_required")]
_Principal = Annotated[MoneyAmount, _positive("credit.err_principal_required")]
_Floor = Annotated[MoneyAmount, AfterValidator(_not_negative)]

# ── Credit-card profile ──────────────────────────────────────────────────────


#: The share of what a card owes that is due each month, unless the card says otherwise.
DEFAULT_MIN_PAYMENT_PCT = Decimal("0.02")


class CreditCardProfileBase(BaseModel):
    credit_limit: Decimal = Field(..., gt=Decimal("0"), decimal_places=2)
    statement_day: int = Field(default=1, ge=1, le=28)
    payment_due_day: int = Field(default=25, ge=1, le=28)
    min_payment_pct: Decimal = Field(
        default=DEFAULT_MIN_PAYMENT_PCT, ge=Decimal("0"), le=Decimal("1"), decimal_places=4
    )
    min_payment_floor: Decimal = Field(default=Decimal("30.00"), ge=Decimal("0"), decimal_places=2)
    apr: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), decimal_places=2)


class CreditCardProfileCreate(CreditCardProfileBase):
    account_id: int


class CreditCardProfileUpdate(BaseModel):
    credit_limit: Decimal | None = Field(default=None, gt=Decimal("0"), decimal_places=2)
    statement_day: int | None = Field(default=None, ge=1, le=28)
    payment_due_day: int | None = Field(default=None, ge=1, le=28)
    min_payment_pct: Decimal | None = Field(
        default=None, ge=Decimal("0"), le=Decimal("1"), decimal_places=4
    )
    min_payment_floor: Decimal | None = Field(default=None, ge=Decimal("0"), decimal_places=2)
    apr: Decimal | None = Field(default=None, ge=Decimal("0"), decimal_places=2)


class CreditCardProfileResponse(CreditCardProfileBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    account_id: int


# ── Loan profile ─────────────────────────────────────────────────────────────


class LoanProfileBase(BaseModel):
    principal: Decimal = Field(..., gt=Decimal("0"), decimal_places=2)
    apr: Decimal = Field(..., ge=Decimal("0"), decimal_places=2)
    term_months: int = Field(..., ge=1, le=600)
    start_date: datetime.date


class LoanProfileCreate(LoanProfileBase):
    account_id: int


class LoanProfileUpdate(BaseModel):
    principal: Decimal | None = Field(default=None, gt=Decimal("0"), decimal_places=2)
    apr: Decimal | None = Field(default=None, ge=Decimal("0"), decimal_places=2)
    term_months: int | None = Field(default=None, ge=1, le=600)
    start_date: datetime.date | None = None


# ── What the Credit page sends ──────────────────────────────────────────────


class CardCreate(BaseModel):
    """A card on a credit account that has no card or loan yet, or on a new one.

    With ``account_id`` the card goes on that account, and ``name`` and ``owed`` are
    not used. Without it a new CREDIT account is made, named ``name``, owing ``owed``.
    """

    account_id: _RowId | None = Field(
        default=None, description="A credit account without a card or a loan"
    )
    name: _OptionalName = Field(default=None, description="The new account's name")
    owed: _Floor = Field(
        default=Decimal("0.00"), description="What the new account owes today, 0 or more"
    )
    credit_limit: _Limit
    statement_day: _Day = 1
    payment_due_day: _Day = 25
    min_payment_pct: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        le=Decimal("1"),
        decimal_places=4,
        description="The share of what is owed due each month; 2% when left out",
    )
    min_payment_floor: _Floor = Decimal("30.00")
    apr: _Apr = Decimal("0.00")


class CardUpdate(BaseModel):
    """What is left out stays. ``account_id`` moves the card to another credit account."""

    account_id: _RowId | None = Field(
        default=None, description="Move the card to this credit account without a card or loan"
    )
    credit_limit: _Limit | None = None
    statement_day: _Day | None = None
    payment_due_day: _Day | None = None
    min_payment_pct: Decimal | None = Field(
        default=None, ge=Decimal("0"), le=Decimal("1"), decimal_places=4
    )
    min_payment_floor: _Floor | None = None
    apr: _Apr | None = None


class LoanCreate(BaseModel):
    """A loan on a new CREDIT account that owes its principal."""

    name: _Name
    principal: _Principal
    apr: _Apr = Decimal("0.00")
    term_months: _Term = 60
    start_date: datetime.date | None = Field(
        default=None, description="The month of the first payment; today when left out"
    )


class LoanProfileResponse(LoanProfileBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    account_id: int
    monthly_payment: Decimal


# ── Derived types for the view ───────────────────────────────────────────────


class CreditStatus(enum.StrEnum):
    ON_TIME = "on_time"
    GRACE = "grace"
    OVERDUE = "overdue"


class UtilizationLevel(enum.StrEnum):
    """How much of a card's limit is used: under 30%, under 70%, or more."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class CardView(BaseModel):
    """Everything the Credit → Cards tab needs for one row."""

    id: int = Field(description="The card's own id")
    account_id: int
    account_name: str
    currency: str
    current_balance: Decimal
    credit_limit: Decimal
    utilization_pct: Decimal  # 0..1+
    utilization_level: UtilizationLevel
    min_payment: Decimal
    next_due_at: datetime.date
    status: CreditStatus
    statement_day: int
    payment_due_day: int
    min_payment_pct: Decimal
    min_payment_floor: Decimal
    apr: Decimal


class AmortisationRow(BaseModel):
    month: int
    date: datetime.date
    payment: Decimal
    principal_paid: Decimal
    interest_paid: Decimal
    remaining_principal: Decimal


class LoanView(BaseModel):
    """Everything the Credit → Loans tab needs for one row.

    ``remaining_balance`` is by schedule, after the months elapsed; the account's
    ledger may say otherwise.
    """

    id: int = Field(description="The loan's own id")
    account_id: int
    account_name: str
    currency: str
    principal: Decimal
    apr: Decimal
    term_months: int
    monthly_payment: Decimal
    start_date: datetime.date
    months_elapsed: int
    progress: Decimal = Field(description="Months elapsed over the term, 0 to 1")
    remaining_balance: Decimal
    next_due_at: datetime.date
    status: CreditStatus


class LoanSchedule(BaseModel):
    """The first rows of a loan's schedule, and how many there are in all."""

    total: int
    rows: list[AmortisationRow]


class CreditAccountOption(BaseModel):
    """A credit account a card can go on: it has no card and no loan."""

    id: int
    name: str
    currency: str
    balance: Decimal


__all__ = [
    "DEFAULT_MIN_PAYMENT_PCT",
    "AmortisationRow",
    "CardCreate",
    "CardUpdate",
    "CardView",
    "CreditAccountOption",
    "CreditCardProfileCreate",
    "CreditCardProfileResponse",
    "CreditCardProfileUpdate",
    "CreditStatus",
    "LoanCreate",
    "LoanProfileCreate",
    "LoanProfileResponse",
    "LoanProfileUpdate",
    "LoanSchedule",
    "LoanView",
    "UtilizationLevel",
]
