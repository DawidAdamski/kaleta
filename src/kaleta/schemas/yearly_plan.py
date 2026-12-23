# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from pydantic_core import PydanticCustomError

from kaleta.schemas.fields import CollapsedText, MoneyAmount
from kaleta.schemas.wizard_projections import SourceKind


class IncomeLine(BaseModel):
    """One income source line: name + yearly total."""

    name: str = Field(..., min_length=1, max_length=100)
    amount: Decimal = Field(..., ge=Decimal("0"), decimal_places=2)


class FixedLine(BaseModel):
    """A fixed cost line: name + yearly total + optional category."""

    name: str = Field(..., min_length=1, max_length=100)
    amount: Decimal = Field(..., ge=Decimal("0"), decimal_places=2)
    category_id: int | None = None


class VariableLine(BaseModel):
    """A variable envelope: name + yearly target + required category."""

    name: str = Field(..., min_length=1, max_length=100)
    amount: Decimal = Field(..., ge=Decimal("0"), decimal_places=2)
    category_id: int


class ReserveLine(BaseModel):
    """A reserve fund contribution line (reserved for Safety Funds work)."""

    name: str = Field(..., min_length=1, max_length=100)
    amount: Decimal = Field(..., ge=Decimal("0"), decimal_places=2)


class YearlyPlanPayload(BaseModel):
    """Editable shape of a yearly plan — what the view sends in and reads back."""

    year: int = Field(..., ge=2000, le=2100)
    income_lines: list[IncomeLine] = []
    fixed_lines: list[FixedLine] = []
    variable_lines: list[VariableLine] = []
    reserves_lines: list[ReserveLine] = []


class YearlyPlanResponse(YearlyPlanPayload):
    model_config = ConfigDict(from_attributes=True)

    id: int


class BudgetDiffEntry(BaseModel):
    """One cell of the diff preview shown before Apply overwrites Budget rows."""

    category_id: int
    category_name: str
    month: int
    current: Decimal | None
    proposed: Decimal


class BudgetDiff(BaseModel):
    """Grouped diff — added, updated, unchanged."""

    added: list[BudgetDiffEntry] = []
    updated: list[BudgetDiffEntry] = []
    unchanged_count: int = 0


# ── What a page sends: stricter than what is stored ───────────────────────────

#: The most lines one section of a plan takes (12 budget rows each at most).
MAX_PLAN_LINES = 200

_LineName = Annotated[CollapsedText, StringConstraints(max_length=100)]
_YearlyAmount = Annotated[MoneyAmount, Field(ge=Decimal("0"))]
_CategoryId = Annotated[int, Field(ge=1, le=2**31 - 1)]


def _chosen(value: int | None) -> int:
    if value is None:
        raise PydanticCustomError(
            "choose", "A variable line needs a category", {"message_key": "errors.field.choose"}
        )
    return value


class IncomeLineIn(BaseModel):
    name: _LineName
    amount: _YearlyAmount


class FixedLineIn(BaseModel):
    name: _LineName
    amount: _YearlyAmount
    category_id: _CategoryId | None = None


class VariableLineIn(BaseModel):
    name: _LineName
    amount: _YearlyAmount
    #: Required; ``null`` is refused at the field, as a category not chosen yet.
    category_id: Annotated[_CategoryId | None, AfterValidator(_chosen)]


class YearlyPlanRequest(BaseModel):
    """A plan as the Budget Builder sends it.

    The reserve lines are not edited there and go back as they were read, so their
    rules are those of what is stored.
    """

    year: int = Field(..., ge=2000, le=2100)
    income_lines: list[IncomeLineIn] = Field(default_factory=list, max_length=MAX_PLAN_LINES)
    fixed_lines: list[FixedLineIn] = Field(default_factory=list, max_length=MAX_PLAN_LINES)
    variable_lines: list[VariableLineIn] = Field(default_factory=list, max_length=MAX_PLAN_LINES)
    reserves_lines: list[ReserveLine] = Field(default_factory=list, max_length=MAX_PLAN_LINES)

    def to_payload(self) -> YearlyPlanPayload:
        return YearlyPlanPayload.model_validate(self.model_dump())


class _AmountOnly(BaseModel):
    amount: _YearlyAmount


class PlanTotalsRequest(BaseModel):
    """The amounts of a plan being edited: all its totals need. Names and categories,
    if sent, are not looked at, so a name not typed yet does not hold the totals up."""

    year: int = Field(..., ge=2000, le=2100)
    income_lines: list[_AmountOnly] = Field(default_factory=list, max_length=MAX_PLAN_LINES)
    fixed_lines: list[_AmountOnly] = Field(default_factory=list, max_length=MAX_PLAN_LINES)
    variable_lines: list[_AmountOnly] = Field(default_factory=list, max_length=MAX_PLAN_LINES)


# ── What the Budget Builder reads ─────────────────────────────────────────────

DiffOutcome = Literal["changes", "nothing_to_change", "empty_plan"]


class BudgetDiffResponse(BudgetDiff):
    """The diff, and whether there is anything to apply.

    ``nothing_to_change``: the plan's budget rows are there already.
    ``empty_plan``: no line of the plan gives a budget row.
    """

    outcome: DiffOutcome


class YearlyPlanApplied(BaseModel):
    plan: YearlyPlanPayload
    #: Budget rows written.
    written: int


class PulledLine(BaseModel):
    """A row from another page, read-only here, with its figures for a month and the year."""

    source_kind: SourceKind
    source_id: int
    label: str
    monthly_amount: Decimal
    yearly_amount: Decimal
    #: How often it falls due, in the member's language.
    cadence: str
    #: The page that edits it.
    href: str | None = None


class PulledLines(BaseModel):
    income: list[PulledLine] = Field(default_factory=list)
    fixed: list[PulledLine] = Field(default_factory=list)
    variable: list[PulledLine] = Field(default_factory=list)
    reserves: list[PulledLine] = Field(default_factory=list)


class SectionTotal(BaseModel):
    #: The year of the pulled rows; ``None`` when the section has none.
    pulled: Decimal | None
    #: Typed lines and pulled rows, for the year.
    total: Decimal


class PlanTotals(BaseModel):
    income: SectionTotal
    fixed: SectionTotal
    variable: SectionTotal
    reserves: SectionTotal


class BudgetBuilderResponse(BaseModel):
    plan: YearlyPlanPayload
    pulled: PulledLines
    totals: PlanTotals
    #: The category a new variable line starts with; ``None`` when there is no expense category.
    default_category_id: int | None
