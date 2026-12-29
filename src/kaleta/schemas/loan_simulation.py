# SPDX-License-Identifier: AGPL-3.0-or-later
"""A loan worked out month by month for the Credit Calculator; nothing of it is saved."""

from __future__ import annotations

import datetime
import enum
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field
from pydantic_core import PydanticCustomError

from kaleta.schemas.fields import MoneyAmount

_CENT = Decimal("0.01")
#: The calculator's own bounds, as its NiceGUI fields had them.
MAX_RATE = Decimal("50")
MAX_TERM_MONTHS = 600


class InstallmentKind(enum.StrEnum):
    """Equal installments (an annuity) or a fixed share of the principal each month."""

    EQUAL = "equal"
    DECREASING = "decreasing"


def _above_zero(value: Decimal) -> Decimal:
    if value <= 0:
        raise PydanticCustomError(
            "greater_than",
            "Enter an amount above 0",
            {"message_key": "credit_calculator.err_amount_required"},
        )
    return value


def _not_negative(value: Decimal) -> Decimal:
    if value < 0:
        raise PydanticCustomError(
            "greater_than_equal",
            "The amount must not be below 0",
            {"message_key": "errors.field.at_least", "ge": 0},
        )
    return value


def _rate(value: Decimal) -> Decimal:
    """From 0 to 50 per cent a year, to two places."""
    if not 0 <= value <= MAX_RATE:
        raise PydanticCustomError(
            "out_of_range",
            "Enter a rate from 0 to 50",
            {"message_key": "credit_calculator.err_rate_range"},
        )
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _term(value: int) -> int:
    if not 1 <= value <= MAX_TERM_MONTHS:
        raise PydanticCustomError(
            "out_of_range",
            "Enter from 1 to 600 months",
            {"message_key": "credit_calculator.err_term_range"},
        )
    return value


class LoanSimulationRequest(BaseModel):
    """A loan to work out. ``start`` is the month of the first payment, this month if left out."""

    kind: InstallmentKind = InstallmentKind.EQUAL
    principal: Annotated[MoneyAmount, AfterValidator(_above_zero)]
    annual_rate: Annotated[Decimal, AfterValidator(_rate)] = Field(
        description="Per cent a year, from 0 to 50."
    )
    term_months: Annotated[int, AfterValidator(_term)]
    extra_payment: Annotated[MoneyAmount, AfterValidator(_not_negative)] = Field(
        default=Decimal("0.00"),
        description="Paid on top of each installment until nothing is left; 0 for none.",
    )
    start: datetime.date | None = None


class SimulatedMonth(BaseModel):
    """One month of a schedule, every amount rounded to the grosz."""

    month: int
    date: datetime.date = Field(description="The first day of the month.")
    payment: Decimal
    principal: Decimal
    interest: Decimal
    extra: Decimal
    balance: Decimal = Field(description="What is left after this month's payments.")


class LoanTerm(BaseModel):
    """A number of months as whole years and the months over."""

    years: int
    months: int

    @classmethod
    def of(cls, months: int) -> LoanTerm:
        years, rest = divmod(months, 12)
        return cls(years=years, months=rest)


class OverpaymentSavings(BaseModel):
    """What paying ``extra_payment`` each month saves, and the schedule with it."""

    interest_saved: Decimal
    months_saved: int
    time_saved: LoanTerm
    schedule: list[SimulatedMonth]


class LoanSimulation(BaseModel):
    """The loan without the overpayment, and what the overpayment changes.

    The totals add up the rounded months of the schedule without the overpayment, so
    ``total_cost`` may differ from ``principal + total_interest`` by a few grosz.
    """

    kind: InstallmentKind
    monthly_payment: Decimal | None = Field(description="Equal installments only.")
    first_payment: Decimal
    last_payment: Decimal
    total_interest: Decimal
    total_cost: Decimal
    term: LoanTerm
    schedule: list[SimulatedMonth]
    overpayment: OverpaymentSavings | None = Field(
        description="Only when ``extra_payment`` is above 0."
    )
