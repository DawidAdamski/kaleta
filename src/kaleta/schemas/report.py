# SPDX-License-Identifier: AGPL-3.0-or-later
"""The report builder's query, its answer and its saved reports.

``ReportConfigSchema`` is both what a request sends and what a saved report
stores (as JSON, under column encryption). Its rules are the builder's: a
query the page could not have built is refused here, at its field, and the
one rule the page applied silently — a chart that cannot draw the query falls
back to bars — is applied here the same way.

The rules that decide what a query allows (`chart_unavailable_reason`,
`column_unavailable_reason`, `answerable_columns`) are plain functions, so the
schema, the service and its options metadata read one copy of each.
"""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal, Self, get_args

from pydantic import (
    AfterValidator,
    BaseModel,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

from kaleta.schemas.ledger_preferences import RowId

__all__ = [
    "DEFAULT_MOVING_AVG_WINDOW",
    "MOVING_AVG_WINDOWS",
    "REPORT_MAX_IDS",
    "REPORT_NAME_MAX",
    "TIME_DIMENSIONS",
    "TOP_N_MAX",
    "TREND_COLUMNS",
    "TREND_DIMENSIONS",
    "ChartType",
    "Column",
    "DatePreset",
    "Dimension",
    "LabelKind",
    "Metric",
    "ReportChartOption",
    "ReportColumnOption",
    "ReportConfigDraft",
    "ReportConfigSchema",
    "ReportDraftResponse",
    "ReportLabel",
    "ReportOptions",
    "ReportPivotCell",
    "ReportPivotResult",
    "ReportPivotRow",
    "ReportRow",
    "ReportRowsResult",
    "ReportRunResponse",
    "SavedReportCreate",
    "SavedReportResponse",
    "TransactionTypeName",
    "Window",
    "answerable_columns",
    "chart_unavailable_reason",
    "column_unavailable_reason",
    "trend_axis",
]

Dimension = Literal["category", "account", "month", "year", "type", "institution", "weekday"]
Metric = Literal["sum", "count", "avg"]
ChartType = Literal["pie", "donut", "bar", "line", "table"]
DatePreset = Literal[
    "all_time",
    "this_month",
    "last_month",
    "this_year",
    "last_year",
    "last_30",
    "last_90",
    "last_12_months",
    "custom",
]
#: A column derived from the grouped result rather than queried for it.
Column = Literal["share", "rank", "change", "moving_avg"]
TransactionTypeName = Literal["expense", "income", "transfer"]
#: A moving average's window, in periods.
Window = Literal[3, 6, 12]
#: The moving-average windows the builder offers, in periods.
MOVING_AVG_WINDOWS: tuple[Window, ...] = (3, 6, 12)
DEFAULT_MOVING_AVG_WINDOW: Window = 3
#: The most rows a report is cut to; 0 means no cut.
TOP_N_MAX = 100
#: The most accounts or categories one filter names.
REPORT_MAX_IDS = 1000
REPORT_NAME_MAX = 100

#: The dimensions that are a sequence rather than a bucket. They are ordered
#: chronologically on either axis of a pivot, where everything else is
#: ordered by what it adds up to.
TIME_DIMENSIONS: frozenset[str] = frozenset({"month", "year", "weekday"})

#: The dimensions a trend runs along. Narrower than ``TIME_DIMENSIONS``: a
#: weekday is ordered, but Sunday is not "the period after" Saturday, so a
#: change or a moving average across weekdays measures nothing.
TREND_DIMENSIONS: frozenset[str] = frozenset({"month", "year"})

#: The derived columns that only mean something along a trend dimension.
TREND_COLUMNS: frozenset[str] = frozenset({"change", "moving_avg"})


# ── The rules of what a query allows ──────────────────────────────────────────


def trend_axis(dimension: Dimension, series: Dimension | None) -> Dimension:
    """The axis a change or a moving average runs along.

    The grouping on a one-dimensional report; the series on a pivot, so that
    *Category by Month* is month-over-month for each category.
    """
    return series if series is not None else dimension


def column_unavailable_reason(
    column: Column, dimension: Dimension, series: Dimension | None
) -> str | None:
    """Why a derived column cannot answer the query, as a translation key; None when it can."""
    if column in TREND_COLUMNS and trend_axis(dimension, series) not in TREND_DIMENSIONS:
        return "reports.column_needs_time_axis"
    return None


def answerable_columns(
    columns: list[Column], dimension: Dimension, series: Dimension | None
) -> list[Column]:
    """The picked columns this query can answer, in canonical order.

    A change or a moving average needs a trend axis; picked on a report that
    has none, they are dropped rather than refused, so a saved report whose
    grouping was changed afterwards still runs.
    """
    return [
        column
        for column in get_args(Column)
        if column in columns and column_unavailable_reason(column, dimension, series) is None
    ]


def chart_unavailable_reason(chart_type: ChartType, series: Dimension | None) -> str | None:
    """Why this chart cannot draw the query, as a translation key; None when it can.

    Only a second dimension rules a chart out: a pie has one ring to divide
    between one dimension's values, and a line needs a series that runs
    somewhere — a weekday is a bucket, not a sequence.
    """
    if series is None:
        return None
    if chart_type in ("pie", "donut"):
        return "reports.chart_unavailable_with_series"
    if chart_type == "line" and series not in TIME_DIMENSIONS:
        return "reports.chart_needs_time_series"
    return None


# ── The query ─────────────────────────────────────────────────────────────────


def _at_least_one_type(value: list[TransactionTypeName]) -> list[TransactionTypeName]:
    """Each type once, in the order the sentence names them; never none."""
    kept: list[TransactionTypeName] = [t for t in get_args(TransactionTypeName) if t in value]
    if not kept:
        raise PydanticCustomError(
            "types_required",
            "Choose at least one transaction type",
            {"message_key": "reports.err_types_required"},
        )
    return kept


def _expense_only() -> list[TransactionTypeName]:
    return ["expense"]


def _top_n_in_range(value: int) -> int:
    if not 0 <= value <= TOP_N_MAX:
        raise PydanticCustomError(
            "top_n_range",
            "The number of rows is from 0 (no limit) to 100",
            {"message_key": "reports.err_top_n_range", "max": TOP_N_MAX},
        )
    return value


def _canonical_columns(value: list[Column]) -> list[Column]:
    """Each column once, in the order the table draws them."""
    return [column for column in get_args(Column) if column in value]


class ReportConfigSchema(BaseModel):
    """A report builder query. The defaults are a new report's.

    Expense by category, summed, this year, the ten largest, as bars. A
    ``series`` makes it a pivot; ``top_n`` 0 means every row; ``columns``
    asked for on a query that cannot answer them are kept and not drawn
    (see ``ReportOptions.active_columns``).
    """

    dimension: Dimension = "category"
    series: Dimension | None = Field(
        None, description="The second dimension, which makes the result a pivot"
    )
    metric: Metric = "sum"
    chart_type: ChartType = Field(
        "bar", description="A chart that cannot draw the query is replaced by `bar`"
    )
    transaction_types: Annotated[
        list[TransactionTypeName], Field(max_length=3), AfterValidator(_at_least_one_type)
    ] = Field(default_factory=_expense_only)
    date_preset: DatePreset = "this_year"
    date_from: datetime.date | None = Field(None, description="Used by `custom` only")
    date_to: datetime.date | None = Field(None, description="Used by `custom` only, inclusive")
    account_ids: list[RowId] = Field(default_factory=list, max_length=REPORT_MAX_IDS)
    category_ids: list[RowId] = Field(default_factory=list, max_length=REPORT_MAX_IDS)
    top_n: Annotated[int, AfterValidator(_top_n_in_range)] = Field(
        10, description="The number of rows kept, largest first; 0 keeps every row"
    )
    columns: Annotated[list[Column], Field(max_length=4), AfterValidator(_canonical_columns)] = (
        Field(default_factory=list)
    )
    window: Window = Field(
        DEFAULT_MOVING_AVG_WINDOW, description="The moving average's window, in periods"
    )

    @field_validator("series")
    @classmethod
    def _series_unlike_grouping(
        cls, value: Dimension | None, info: ValidationInfo
    ) -> Dimension | None:
        if value is not None and value == info.data.get("dimension"):
            raise PydanticCustomError(
                "series_same",
                "The second dimension must differ from the grouping",
                {"message_key": "reports.err_series_same"},
            )
        return value

    @model_validator(mode="after")
    def _drawable_chart(self) -> Self:
        if chart_unavailable_reason(self.chart_type, self.series) is not None:
            self.chart_type = "bar"
        return self

    def active_columns(self) -> list[Column]:
        return answerable_columns(self.columns, self.dimension, self.series)


class ReportConfigDraft(ReportConfigSchema):
    """A query while it is being edited.

    The same rules, except that choosing the grouping the second dimension
    had clears the second dimension, as the old page did, instead of refusing.
    """

    @model_validator(mode="before")
    @classmethod
    def _grouping_takes_the_series(cls, data: Any) -> Any:
        if (
            isinstance(data, dict)
            and data.get("series") is not None
            and data.get("series") == data.get("dimension", "category")
        ):
            return {**data, "series": None}
        return data


# ── What a query allows ───────────────────────────────────────────────────────


class ReportChartOption(BaseModel):
    chart_type: ChartType
    available: bool
    reason_key: str | None = Field(None, description="Why not, as a translation key")


class ReportColumnOption(BaseModel):
    column: Column
    available: bool
    reason_key: str | None = Field(None, description="Why not, as a translation key")


class ReportOptions(BaseModel):
    """What the query allows, so a page draws its controls without a rule of its own."""

    charts: list[ReportChartOption]
    columns: list[ReportColumnOption]
    active_columns: list[Column] = Field(
        description="The picked columns the result carries, in table order"
    )
    top_n_applies: bool = Field(
        description="False on a one-dimensional trend: every period is drawn, whatever `top_n` is"
    )
    has_total: bool = Field(
        description="False for the average: a sum of averages is not the average of anything"
    )


class ReportDraftResponse(BaseModel):
    config: ReportConfigSchema = Field(description="The query as it will run")
    options: ReportOptions


# ── The answer ────────────────────────────────────────────────────────────────

#: What a label is. ``category`` and ``text`` carry the words to show (a
#: category's name; an account, an institution, a month as ``2025-01``, a
#: year); ``weekday`` carries 0 to 6, 0 being Sunday; ``type`` carries
#: ``expense``, ``income`` or ``transfer``; the three buckets carry nothing.
LabelKind = Literal[
    "category", "uncategorised", "no_institution", "other", "weekday", "type", "text"
]


class ReportLabel(BaseModel):
    kind: LabelKind
    value: str = ""


class ReportRow(BaseModel):
    """One row of a one-dimensional report. A derived column not asked for is null."""

    label: ReportLabel
    value: Decimal
    share: float = Field(description="Percent of the sum of the rows' sizes; 0 when that is 0")
    rank: int | None = None
    change: Decimal | None = Field(None, description="Null on the first period")
    change_pct: float | None = Field(None, description="Null on the first period and from 0")
    moving_avg: Decimal | None = Field(None, description="Null until a full window exists")


class ReportRowsResult(BaseModel):
    shape: Literal["rows"] = "rows"
    rows: list[ReportRow]
    total: Decimal | None = Field(description="The sum of the rows; null for the average")


class ReportPivotCell(BaseModel):
    """One cell of a pivot. Share and rank are within its column; change along its row."""

    value: Decimal
    share: float | None = None
    rank: int | None = None
    change: Decimal | None = None
    change_pct: float | None = None
    moving_avg: Decimal | None = None


class ReportPivotRow(BaseModel):
    label: ReportLabel
    cells: list[ReportPivotCell] = Field(description="One per series value, in its order")
    total: Decimal | None = Field(description="The sum of the row; null for the average")


class ReportPivotResult(BaseModel):
    shape: Literal["pivot"] = "pivot"
    series: list[ReportLabel]
    rows: list[ReportPivotRow]
    series_totals: list[Decimal] | None = Field(
        description="The sum of each column; null for the average"
    )
    grand_total: Decimal | None = Field(description="The sum of every cell; null for the average")


class ReportRunResponse(BaseModel):
    config: ReportConfigSchema = Field(description="The query that ran")
    options: ReportOptions
    date_from: datetime.date | None = Field(
        None, description="The first day the run covered; null where the query has no start"
    )
    date_to: datetime.date | None = Field(
        None, description="The last day the run covered, included; null where it has no end"
    )
    transactions: int = Field(
        0, description="How many transactions the query took in: its types, days and filters"
    )
    result: Annotated[ReportRowsResult | ReportPivotResult, Field(discriminator="shape")]


# ── Saved reports ─────────────────────────────────────────────────────────────


def _named(value: str) -> str:
    if not value:
        raise PydanticCustomError(
            "blank", "The report needs a name", {"message_key": "reports.name_required"}
        )
    return value


class SavedReportCreate(BaseModel):
    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, max_length=REPORT_NAME_MAX),
        AfterValidator(_named),
    ]
    config: ReportConfigSchema = Field(default_factory=ReportConfigSchema)


class SavedReportResponse(BaseModel):
    id: int
    name: str
    config: ReportConfigSchema = Field(
        description="The stored query, read as this version reads it: an older report gets the "
        "defaults of what it lacks"
    )
