# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError

from kaleta.models.category import CategoryType
from kaleta.models.personal_loan import LoanDirection, LoanStatus
from kaleta.schemas.fields import CollapsedText, MoneyAmount, OptionalText

#: Longest name of a person on the other side; the column's own limit.
MAX_COUNTERPARTY_NAME = 200
MAX_LOAN_NOTES = 4000
MAX_REPAYMENT_NOTE = 2000
_RowId = Annotated[int, Field(ge=1, le=2**31 - 1)]


def _upper(value: object) -> object:
    return value.strip().upper() if isinstance(value, str) else value


def _currency_code(value: str) -> str:
    if len(value) != 3 or not value.isascii() or not value.isalpha():
        raise PydanticCustomError(
            "currency_code",
            "A currency is three letters, such as PLN",
            {"message_key": "errors.personal_loan.currency"},
        )
    return value


#: ``pln`` is read as ``PLN``; anything but three letters is refused.
CurrencyCode = Annotated[str, BeforeValidator(_upper), AfterValidator(_currency_code)]
#: Not blank, one space between words, as a name is read.
CounterpartyName = Annotated[CollapsedText, Field(max_length=MAX_COUNTERPARTY_NAME)]
#: An amount above zero, rounded to the grosz.
PositiveAmount = Annotated[MoneyAmount, Field(gt=0)]


def _one_counterparty(counterparty_id: int | None, name: str | None, *, required: bool) -> None:
    """The person is named by id or by name, never both; a new loan needs one of them."""
    if counterparty_id is not None and name is not None:
        raise PydanticCustomError(
            "counterparty_ambiguous",
            "Give counterparty_id or counterparty_name, not both",
            {"message_key": "errors.personal_loan.counterparty_ambiguous"},
        )
    if required and counterparty_id is None and name is None:
        raise PydanticCustomError(
            "counterparty_missing",
            "Give counterparty_id or counterparty_name",
            {"message_key": "errors.personal_loan.counterparty_missing"},
        )


# ── Counterparty ─────────────────────────────────────────────────────────────


class CounterpartyBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)


class CounterpartyCreate(CounterpartyBase):
    pass


class CounterpartyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)


class CounterpartyResponse(CounterpartyBase):
    model_config = ConfigDict(from_attributes=True)
    id: int


# ── Repayments ───────────────────────────────────────────────────────────────


class RepaymentCreate(BaseModel):
    amount: PositiveAmount
    date: datetime.date
    #: Blank is no note.
    note: OptionalText = Field(default=None, max_length=MAX_REPAYMENT_NOTE)
    # When set, the service creates a matching Transaction on this account
    # so the repayment is reflected in the ledger.
    link_account_id: _RowId | None = None
    #: The mirrored transaction's category: of the type the loan's
    #: ``repayment_category_type`` names.
    link_category_id: _RowId | None = None
    # When set, the repayment points at this existing Transaction instead of
    # creating a mirror — mutually exclusive with ``link_account_id``.
    link_transaction_id: _RowId | None = None


class RepaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    loan_id: int
    amount: Decimal
    date: datetime.date
    note: str | None = None
    linked_transaction_id: int | None = None


# ── Loans ────────────────────────────────────────────────────────────────────


class PersonalLoanBase(BaseModel):
    counterparty_id: int
    direction: LoanDirection
    principal: Decimal = Field(..., gt=Decimal("0"), decimal_places=2)
    currency: str = Field(default="PLN", min_length=3, max_length=3)
    opened_at: datetime.date
    due_at: datetime.date | None = None
    notes: str | None = Field(default=None, max_length=4000)
    # The existing ledger transaction that moved the principal, if any.
    transaction_id: int | None = None


class PersonalLoanCreate(BaseModel):
    """A new loan. The person is an existing ``counterparty_id``, or ``counterparty_name``:
    the one of that name, or a new one, saved together with the loan."""

    counterparty_id: _RowId | None = None
    counterparty_name: CounterpartyName | None = None
    direction: LoanDirection
    principal: PositiveAmount
    currency: CurrencyCode = "PLN"
    opened_at: datetime.date
    due_at: datetime.date | None = None
    #: Blank is no notes.
    notes: OptionalText = Field(default=None, max_length=MAX_LOAN_NOTES)
    # The existing ledger transaction that moved the principal, if any.
    transaction_id: _RowId | None = None

    @model_validator(mode="after")
    def _check_counterparty(self) -> PersonalLoanCreate:
        _one_counterparty(self.counterparty_id, self.counterparty_name, required=True)
        return self


class PersonalLoanUpdate(BaseModel):
    counterparty_id: _RowId | None = None
    #: Moves the loan to the person of that name, a new one if there is none.
    counterparty_name: CounterpartyName | None = None
    direction: LoanDirection | None = None
    principal: PositiveAmount | None = None
    currency: CurrencyCode | None = None
    opened_at: datetime.date | None = None
    due_at: datetime.date | None = None
    notes: OptionalText = Field(default=None, max_length=MAX_LOAN_NOTES)
    status: LoanStatus | None = None
    transaction_id: _RowId | None = None

    @model_validator(mode="after")
    def _check_counterparty(self) -> PersonalLoanUpdate:
        _one_counterparty(self.counterparty_id, self.counterparty_name, required=False)
        return self


class PersonalLoanResponse(PersonalLoanBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    status: LoanStatus
    settled_at: datetime.datetime | None = None


class PersonalLoanWithRepayments(PersonalLoanResponse):
    counterparty_name: str
    repayments: list[RepaymentResponse] = Field(default_factory=list)
    repaid_total: Decimal
    remaining: Decimal
    #: The type of a category a mirrored repayment may take: money lent comes back
    #: as income, money borrowed goes back as an expense.
    repayment_category_type: CategoryType


# ── Linkable ledger transactions ─────────────────────────────────────────────


class LoanLinkCandidate(BaseModel):
    """A ledger transaction the loan or repayment dialog may link."""

    id: int
    date: datetime.date
    amount: Decimal
    description: str
    account_name: str


# ── Totals for the header ────────────────────────────────────────────────────


class LoanCurrencyTotals(BaseModel):
    """What the outstanding loans in one currency still come to."""

    currency: str
    they_owe_you: Decimal
    you_owe: Decimal


class LoanTotals(BaseModel):
    #: Sum of outstanding remaining for OUTGOING loans, whatever their currency;
    #: with more than one currency, read ``by_currency``.
    they_owe_you: Decimal
    #: The same for INCOMING loans.
    you_owe: Decimal
    outstanding_count: int
    settled_count: int
    #: The two sums per currency of the outstanding loans, by currency code.
    by_currency: list[LoanCurrencyTotals] = Field(default_factory=list)


__all__ = [
    "CounterpartyCreate",
    "CounterpartyResponse",
    "CounterpartyUpdate",
    "CurrencyCode",
    "LoanCurrencyTotals",
    "LoanDirection",
    "LoanLinkCandidate",
    "LoanStatus",
    "LoanTotals",
    "PersonalLoanCreate",
    "PersonalLoanResponse",
    "PersonalLoanUpdate",
    "PersonalLoanWithRepayments",
    "RepaymentCreate",
    "RepaymentResponse",
]
