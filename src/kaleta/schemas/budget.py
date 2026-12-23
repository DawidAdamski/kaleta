# SPDX-License-Identifier: AGPL-3.0-or-later
import math
from datetime import date as _date
from datetime import datetime
from decimal import Decimal
from enum import Enum, StrEnum
from typing import Annotated, Any

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

from kaleta.schemas.fields import MoneyAmount
from kaleta.schemas.ledger_preferences import RowId


class RealizationStatus(str, Enum):  # noqa: UP042
    ON_TRACK = "on_track"
    WARNING = "warning"
    OVER = "over"


class RealizationNoteKind(Enum):
    """The two things a schedule can say about a row whose bar looks wrong."""

    PAID_IN_FULL = "paid_in_full"
    PLANNED_ON = "planned_on"


class BudgetBase(BaseModel):
    category_id: int
    amount: Decimal = Field(..., gt=Decimal("0"), decimal_places=2)
    month: int = Field(..., ge=1, le=12)
    year: int = Field(..., ge=2000, le=2100)


class BudgetCreate(BudgetBase):
    pass


class BudgetUpdate(BaseModel):
    amount: Decimal | None = Field(default=None, gt=Decimal("0"), decimal_places=2)
    month: int | None = Field(default=None, ge=1, le=12)
    year: int | None = Field(default=None, ge=2000, le=2100)

    @model_validator(mode="after")
    def month_and_year_together(self) -> "BudgetUpdate":
        if (self.month is None) != (self.year is None):
            raise ValueError("Provide both 'month' and 'year' together, or neither.")
        return self


class BudgetResponse(BudgetBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime


class RealizationNoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kind: RealizationNoteKind
    date: _date
    amount: Decimal


class BudgetRealizationRow(BaseModel):
    """Serialisable form of a CategoryRealization row."""

    model_config = ConfigDict(from_attributes=True)

    category_id: int
    category_name: str
    parent_id: int | None = None
    parent_name: str | None = None
    planned: Decimal
    actual: Decimal
    remaining: Decimal
    elapsed_pct: float
    #: ``None`` for spending with no plan: the service's infinity is not JSON.
    used_pct: float | None
    pace_delta: float | None
    status: RealizationStatus
    note: RealizationNoteResponse | None = None

    @field_validator("used_pct", "pace_delta", mode="before")
    @classmethod
    def _finite_or_none(cls, value: Any) -> Any:
        if isinstance(value, float) and not math.isfinite(value):
            return None
        return value


class BudgetRealizationTotals(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    planned: Decimal
    actual: Decimal
    remaining: Decimal
    used_pct: float
    over: int
    rows: int


class BudgetRealizationResponse(BaseModel):
    year: int
    month: int
    as_of: _date
    totals: BudgetRealizationTotals
    categories: list[BudgetRealizationRow]


class BudgetSummaryRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    category_id: int
    category_name: str
    budget_amount: Decimal
    actual_amount: Decimal
    remaining: Decimal
    percent_used: float
    over_budget: bool


class BudgetSummaryResponse(BaseModel):
    start: _date
    end: _date
    categories: list[BudgetSummaryRow]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def budget_total(self) -> Decimal:
        return sum((c.budget_amount for c in self.categories), Decimal("0"))

    @computed_field  # type: ignore[prop-decorator]
    @property
    def actual_total(self) -> Decimal:
        return sum((c.actual_amount for c in self.categories), Decimal("0"))

    @computed_field  # type: ignore[prop-decorator]
    @property
    def remaining_total(self) -> Decimal:
        return self.budget_total - self.actual_total


class BudgetCopyForwardRequest(BaseModel):
    from_year: int = Field(..., ge=2000, le=2100)
    from_month: int = Field(..., ge=1, le=12)
    to_year: int = Field(..., ge=2000, le=2100)
    to_month: int = Field(..., ge=1, le=12)
    #: Replace amounts the target month already has; by default they are kept.
    overwrite: bool = False

    @model_validator(mode="after")
    def _different_months(self) -> "BudgetCopyForwardRequest":
        if (self.from_year, self.from_month) == (self.to_year, self.to_month):
            raise ValueError("The source and target month must differ.")
        return self


class BudgetBulkUpsertRequest(BaseModel):
    entries: list[BudgetCreate] = Field(..., min_length=1, max_length=1000)


class BudgetWriteCountResponse(BaseModel):
    written: int


# ── The Budgets page (/budgets): period, Overview presets, the month's dialog, the Plan tab ──

#: A year a budget can be planned for: the range of ``BudgetBase.year``.
BudgetYear = Annotated[int, Field(ge=2000, le=2100)]
BudgetMonth = Annotated[int, Field(ge=1, le=12)]
#: The most years the Plan tab may show at once: the planned one and its references.
MAX_PLAN_YEARS = 12


class BudgetRange(StrEnum):
    """The ranges the Overview tab offers, resolved against today on the server."""

    THIS_MONTH = "this_month"
    LAST_MONTH = "last_month"
    THIS_QUARTER = "this_quarter"
    LAST_QUARTER = "last_quarter"
    THIS_YEAR = "this_year"
    LAST_YEAR = "last_year"
    LAST_30_DAYS = "last_30_days"
    LAST_60_DAYS = "last_60_days"
    LAST_90_DAYS = "last_90_days"
    LAST_5_YEARS = "last_5_years"


class BudgetPeriodResponse(BaseModel):
    """The budget month a day falls in, by the start day of Settings."""

    year: int
    month: int
    start_day: int = Field(description="The day a budget month starts on, 1 to 28")
    #: The years the page's selector offers: two back and two ahead of today's.
    years: list[int]


def _positive(value: Decimal) -> Decimal:
    if value <= 0:
        raise PydanticCustomError(
            "greater_than",
            "The amount must be above 0",
            {"message_key": "errors.field.above", "gt": 0},
        )
    return value


#: An amount of money above zero, rounded to two places.
PositiveAmount = Annotated[MoneyAmount, AfterValidator(_positive)]


class BudgetMonthCreate(BaseModel):
    """One category's budget for one month, added from the month's dialog."""

    category_id: RowId
    year: BudgetYear
    month: BudgetMonth
    amount: PositiveAmount


class BudgetPlanCellUpdate(BaseModel):
    """One month of one category on the Plan tab. 0 removes it; below 0 is taken as 0."""

    category_id: RowId
    year: BudgetYear
    month: BudgetMonth
    amount: MoneyAmount

    @field_validator("amount")
    @classmethod
    def _below_zero_is_zero(cls, value: Decimal) -> Decimal:
        return max(value, Decimal("0.00"))


class BudgetPlanCellResponse(BaseModel):
    category_id: int
    year: int
    month: int
    #: ``None`` when the month has no budget (any more).
    amount: Decimal | None


class BudgetPlanMonthsUpdate(BaseModel):
    """The same amount for every month of a category's year."""

    category_id: RowId
    year: BudgetYear
    amount: PositiveAmount


class BudgetPlanYearlyUpdate(BaseModel):
    """A yearly total, split over the twelve months of a category's year."""

    category_id: RowId
    year: BudgetYear
    yearly_total: PositiveAmount


class BudgetPlanYearResponse(BaseModel):
    category_id: int
    year: int
    #: January to December, as written.
    months: list[Decimal]


class BudgetCopyPreviousRequest(BaseModel):
    """Copy the month before ``year``/``month`` into it; January copies last December."""

    year: BudgetYear
    month: BudgetMonth
    #: Replace amounts the month already has; by default they are kept.
    overwrite: bool = False


class BudgetMonthRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    category_id: int
    category_name: str
    budget_amount: Decimal


class BudgetCategoryOption(BaseModel):
    id: int
    label: str


class BudgetMonthResponse(BaseModel):
    """What the month's dialog edits: its budgets, and the categories that have none."""

    year: int
    month: int
    #: The month's summary rows, by name: budgets, and spending with no budget at 0.
    budgets: list[BudgetMonthRow]
    #: Expense categories with neither, labelled ``Parent → Child``.
    available: list[BudgetCategoryOption]


class BudgetPlanMonthCell(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    month: int
    planned: Decimal | None
    actual: Decimal | None
    #: Typed over the category's recurring amount.
    is_override: bool
    is_over_budget: bool


class BudgetPlanReferenceRow(BaseModel):
    """A past year's actual spending of a category, read-only."""

    model_config = ConfigDict(from_attributes=True)

    year: int
    actuals: list[Decimal | None]
    total: Decimal


class BudgetPlanRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    category_id: int
    name: str
    parent_id: int | None
    is_child: bool
    #: The amount of all twelve months when they are equal.
    uniform_monthly: Decimal | None
    has_any_plan: bool
    months: list[BudgetPlanMonthCell]
    total_planned: Decimal
    total_actual: Decimal
    #: Spending in December of the year before: January's previous month.
    prev_december_actual: Decimal | None
    #: Whether the actual line is drawn under the plan line.
    show_actual_row: bool
    references: list[BudgetPlanReferenceRow]


class BudgetPlanResponse(BaseModel):
    """The Plan tab: the latest asked year planned, the earlier ones as reference rows."""

    edit_year: int
    reference_years: list[int]
    #: The years a chip is offered for, oldest first.
    chip_years: list[int]
    #: Today's month when the planned year is this year: the column that is tinted.
    current_month: int | None
    #: The month copy-forward aims at by default: the page's month, never January.
    copy_target_month: int
    rows: list[BudgetPlanRow]
    month_planned_totals: list[Decimal]
    month_actual_totals: list[Decimal]
    #: Per month, whether the actual total is above the planned one (none planned: no).
    month_over_totals: list[bool]
    grand_planned: Decimal
    grand_actual: Decimal
    prev_december_actual_total: Decimal
