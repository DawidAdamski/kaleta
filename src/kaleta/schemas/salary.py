# SPDX-License-Identifier: AGPL-3.0-or-later
"""Schemas for the "pay yourself a salary" wizard panel.

Irregular income is smoothed into one fixed monthly transfer. The proposal
is derived from a recent window of *complete* months; the surplus above the
salary is what accumulates as the buffer.
"""

from __future__ import annotations

import datetime
import enum
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from kaleta.schemas.fields import CollapsedText

__all__ = [
    "WINDOW_CHOICES",
    "BufferPoint",
    "MonthlyIncome",
    "SalaryAccountOption",
    "SalaryBasis",
    "SalaryPlanCreate",
    "SalaryPlanCreated",
    "SalaryProposal",
    "SalaryProposalResponse",
    "SalaryWindow",
]


class SalaryWindow(enum.IntEnum):
    """The look-back windows the panel offers, in complete months."""

    SIX = 6
    TWELVE = 12
    TWENTY_FOUR = 24


WINDOW_CHOICES = tuple(int(w) for w in SalaryWindow)


class SalaryBasis(str, enum.Enum):  # noqa: UP042
    """Which statistic of the income window feeds the proposed salary."""

    WORST = "worst"
    P25 = "p25"
    MEDIAN = "median"


class MonthlyIncome(BaseModel):
    """Total non-transfer income booked in one complete calendar month."""

    model_config = ConfigDict(frozen=True)

    year: int
    month: int = Field(ge=1, le=12)
    total: Decimal

    @property
    def label(self) -> str:
        return f"{self.year}-{self.month:02d}"


class BufferPoint(BaseModel):
    """One month of the buffer replay: what the salary would have left over."""

    model_config = ConfigDict(frozen=True)

    year: int
    month: int = Field(ge=1, le=12)
    income: Decimal
    surplus: Decimal  # income − salary; negative when the month underpays
    buffer: Decimal  # running sum of ``surplus`` from the window's start

    @property
    def label(self) -> str:
        return f"{self.year}-{self.month:02d}"


class SalaryProposal(BaseModel):
    """Income variability of the window plus the salary it supports."""

    model_config = ConfigDict(frozen=True)

    window_months: int
    months: list[MonthlyIncome] = Field(default_factory=list)
    worst: Decimal = Decimal("0.00")
    best: Decimal = Decimal("0.00")
    median: Decimal = Decimal("0.00")
    p25: Decimal = Decimal("0.00")
    basis: SalaryBasis = SalaryBasis.WORST
    salary: Decimal = Decimal("0.00")
    projection: list[BufferPoint] = Field(default_factory=list)
    has_enough_history: bool = False
    currencies: list[str] = Field(default_factory=list)

    @property
    def is_multi_currency(self) -> bool:
        return len(self.currencies) > 1

    @property
    def final_buffer(self) -> Decimal:
        return self.projection[-1].buffer if self.projection else Decimal("0.00")


class SalaryPlanCreate(BaseModel):
    """Turn an accepted proposal into a recurring self-transfer."""

    name: CollapsedText = Field(..., max_length=100)
    amount: Decimal = Field(..., gt=0, decimal_places=2)
    from_account_id: int
    to_account_id: int
    start_date: datetime.date


class SalaryAccountOption(BaseModel):
    id: int
    name: str
    currency: str


class SalaryProposalResponse(BaseModel):
    """The proposal as the panel shows it, with what creating the transfer needs.

    ``SalaryProposal``'s fields, each required, and its two properties as fields.
    """

    window_months: int
    months: list[MonthlyIncome]
    worst: Decimal
    best: Decimal
    median: Decimal
    p25: Decimal
    basis: SalaryBasis
    salary: Decimal
    projection: list[BufferPoint]
    has_enough_history: bool
    currencies: list[str]
    final_buffer: Decimal
    is_multi_currency: bool
    required_months: int = Field(description="Complete months needed before a proposal.")
    window_choices: list[int]
    suggested_start: datetime.date = Field(description="The first day of next month.")
    accounts: list[SalaryAccountOption]
    default_from_account_id: int | None
    default_to_account_id: int | None
    create_refusal_key: str | None = Field(
        description="Why no transfer can be created now (an i18n key), or null when it can: "
        "fewer than two accounts, or a salary of 0.00."
    )


class SalaryPlanCreated(BaseModel):
    id: int
    name: str
    amount: Decimal
    start_date: datetime.date
