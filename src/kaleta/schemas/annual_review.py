# SPDX-License-Identifier: AGPL-3.0-or-later
"""The annual review's three steps (``budgets-annual-review``, ``KAL-ANR``)."""

from __future__ import annotations

import enum
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, computed_field
from pydantic_core import PydanticCustomError

from kaleta.schemas.fields import MoneyAmount
from kaleta.schemas.yearly_plan import YearlyPlanPayload

__all__ = [
    "MAX_PCT",
    "MIN_PCT",
    "AnnualCarry",
    "AnnualCategoryYear",
    "AnnualSummary",
    "AnnualSummaryResponse",
    "CarryApplied",
    "CarryCategory",
    "CarryPreview",
    "CarryRequest",
    "Commitment",
    "CommitmentAdjust",
    "CommitmentKind",
]

#: A category can go down to nothing, not below.
MIN_PCT = Decimal("-100")
#: Ten times as much is the most one step of the review raises a category.
MAX_PCT = Decimal("1000")


class AnnualCategoryYear(BaseModel):
    """One expense category over one year: what was planned, what was spent."""

    category_id: int
    name: str
    planned: Decimal
    actual: Decimal

    @computed_field  # type: ignore[prop-decorator]
    @property
    def difference(self) -> Decimal:
        """Planned minus actual: positive is money the plan left unspent."""
        return self.planned - self.actual

    @computed_field  # type: ignore[prop-decorator]
    @property
    def over_plan(self) -> bool:
        """More was spent than planned."""
        return self.actual > self.planned


class AnnualSummary(BaseModel):
    """Step 1: the year in numbers."""

    year: int
    rows: list[AnnualCategoryYear]
    planned_total: Decimal
    actual_total: Decimal

    @computed_field  # type: ignore[prop-decorator]
    @property
    def difference_total(self) -> Decimal:
        """Planned minus actual over every row."""
        return self.planned_total - self.actual_total


class AnnualSummaryResponse(AnnualSummary):
    """Step 1, and the years the review can be opened for, newest first."""

    years: list[int]


class CarryCategory(BaseModel):
    """Step 2, one row: a category's plan this year, its adjustment, and next year's."""

    category_id: int
    name: str
    planned: Decimal
    pct: Decimal = Decimal("0")
    next_amount: Decimal


class AnnualCarry(BaseModel):
    """Step 2: next year's payload, built from this year's, and what it gives per category."""

    year: int
    rows: list[CarryCategory]
    payload: YearlyPlanPayload
    #: ``year + 1`` already has a yearly plan, which applying replaces.
    replaces_plan: bool


class CommitmentKind(enum.StrEnum):
    SUBSCRIPTION = "subscription"
    IRREGULAR_ITEM = "irregular_item"


class Commitment(BaseModel):
    """Step 3, one row: a subscription or an irregular-fund item, to keep, adjust or drop."""

    kind: CommitmentKind
    id: int
    name: str
    #: What "adjust" edits: a subscription's charge, an item's yearly amount.
    amount: Decimal = Field(..., gt=0)
    yearly: Decimal


# ── What the review page sends, and what it gets back ─────────────────────────

_RowId = Annotated[int, Field(ge=1, le=2**31 - 1)]


def _pct(value: Decimal) -> Decimal:
    """To the hundredth of a per cent, from ``MIN_PCT`` to ``MAX_PCT``."""
    if not value.is_finite() or not MIN_PCT <= value <= MAX_PCT:
        raise PydanticCustomError(
            "pct_range",
            "The change is a per cent from -100 to 1000",
            {"message_key": "errors.annual_review.pct_range", "min": -100, "max": 1000},
        )
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) + 0


class CarryRequest(BaseModel):
    """A year to carry into the next, and the change of each category, in per cent.

    A category left out carries as it is. The server builds the next year's plan
    from this each time: the page holds no plan between the preview and the apply.
    """

    model_config = ConfigDict(extra="forbid")

    year: int = Field(..., ge=2000, le=2100)
    adjustments: dict[_RowId, Annotated[Decimal, AfterValidator(_pct)]] = Field(
        default_factory=dict, max_length=1000, description="Category id to per cent"
    )


class CarryPreview(BaseModel):
    """Step 2: per category, this year's plan, its change and next year's."""

    year: int
    next_year: int
    rows: list[CarryCategory]
    #: ``next_year`` already has a yearly plan, which applying replaces.
    replaces_plan: bool


class CarryApplied(BaseModel):
    next_year: int
    #: Budget rows written.
    written: int


def _positive(value: Decimal) -> Decimal:
    if value <= 0:
        raise PydanticCustomError(
            "greater_than",
            "The amount must be above 0",
            {"message_key": "errors.field.above", "gt": 0},
        )
    return value


class CommitmentAdjust(BaseModel):
    """A subscription's new charge, or an irregular item's new yearly amount."""

    model_config = ConfigDict(extra="forbid")

    amount: Annotated[MoneyAmount, AfterValidator(_positive)]
