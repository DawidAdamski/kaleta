# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import builtins
import dataclasses
import datetime
import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, assert_never, get_args

from sqlalchemy import Integer, String, cast, extract, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ValidationError
from kaleta.models.account import Account
from kaleta.models.category import Category
from kaleta.models.institution import Institution
from kaleta.models.report import SavedReport
from kaleta.models.transaction import Transaction, TransactionType
from kaleta.schemas.report import (
    DEFAULT_MOVING_AVG_WINDOW,
    MOVING_AVG_WINDOWS,
    REPORT_MAX_IDS,
    TIME_DIMENSIONS,
    TOP_N_MAX,
    TREND_COLUMNS,
    TREND_DIMENSIONS,
    ChartType,
    Column,
    DatePreset,
    Dimension,
    Metric,
    ReportChartOption,
    ReportColumnOption,
    ReportConfigSchema,
    ReportOptions,
    ReportRunResponse,
    SavedReportCreate,
    SavedReportResponse,
    TransactionTypeName,
    Window,
    answerable_columns,
    chart_unavailable_reason,
    column_unavailable_reason,
    trend_axis,
)
from kaleta.services.categorised_flows import categorised_flows_selectable
from kaleta.services.loan_links import loan_linked_transaction_ids
from kaleta.services.text_order import by_name, text_key

if TYPE_CHECKING:  # report_columns imports this module's result types at runtime
    from kaleta.services.report_columns import DerivedResult

# ── Config dataclass ───────────────────────────────────────────────────────────

__all__ = [
    "DEFAULT_MOVING_AVG_WINDOW",
    "MOVING_AVG_WINDOWS",
    "NO_INSTITUTION_LABEL",
    "OTHER_ROW_LABEL",
    "TIME_DIMENSIONS",
    "TREND_COLUMNS",
    "TREND_DIMENSIONS",
    "TYPE_LABEL_PREFIX",
    "UNCATEGORISED_LABEL",
    "WEEKDAY_LABEL_PREFIX",
    "ChartType",
    "Column",
    "DatePreset",
    "Dimension",
    "Metric",
    "PivotResult",
    "ReportConfig",
    "ReportResult",
    "ReportTableData",
    "SavedReportService",
    "build_report_table_data",
    "chart_type_icon",
    "report_config_from_builder_state",
    "weekday_label",
]

#: Report labels the views resolve to localized text. The service stays
#: presentation-free: it emits these identifiers, and only the report views
#: call ``t()`` on them. A NUL prefix keeps a sentinel from ever colliding
#: with a user-entered category, account or institution name, which share the
#: label stream with it.
_LABEL_SENTINEL = "\x00"
UNCATEGORISED_LABEL = f"{_LABEL_SENTINEL}uncategorised"
NO_INSTITUTION_LABEL = f"{_LABEL_SENTINEL}no_institution"
WEEKDAY_LABEL_PREFIX = f"{_LABEL_SENTINEL}weekday:"
TYPE_LABEL_PREFIX = f"{_LABEL_SENTINEL}type:"


def weekday_label(ordinal: int) -> str:
    """The sentinel a weekday row carries: a Postgres ``dow`` (0 = Sunday)."""
    return f"{WEEKDAY_LABEL_PREFIX}{ordinal}"


def _type_label(raw: Any) -> str:
    """The sentinel a ``type`` row carries: the transaction type's enum value."""
    value = raw.value if isinstance(raw, TransactionType) else str(raw)
    return f"{TYPE_LABEL_PREFIX}{value}"


#: What the rows cut off by ``top_n`` are folded into on a pivot. A column
#: total that counted rows the table does not draw would read as a bug, and
#: one that ignored them would disagree with the ledger.
OTHER_ROW_LABEL = f"{_LABEL_SENTINEL}other_row"


@dataclass
class ReportConfig:
    dimension: Dimension = "category"
    #: The second axis, or ``None`` for the one-dimensional report that
    #: every saved report was before it existed.
    series: Dimension | None = None
    metric: Metric = "sum"
    chart_type: ChartType = "bar"
    transaction_types: list[str] = field(default_factory=lambda: ["expense"])
    date_preset: DatePreset = "this_year"
    date_from: str | None = None  # ISO date string
    date_to: str | None = None  # ISO date string
    account_ids: list[int] = field(default_factory=list)
    category_ids: list[int] = field(default_factory=list)
    top_n: int | None = 10
    #: Derived columns, in the order they were picked. Empty on every report
    #: saved before they existed.
    columns: list[Column] = field(default_factory=list)
    #: The moving average's window, in periods.
    window: int = DEFAULT_MOVING_AVG_WINDOW

    @property
    def trend_axis(self) -> Dimension:
        """The axis a change or a moving average runs along (``schemas.report.trend_axis``)."""
        return trend_axis(self.dimension, self.series)

    def active_columns(self) -> list[Column]:
        """The picked columns this query can answer (``schemas.report.answerable_columns``)."""
        return answerable_columns(self.columns, self.dimension, self.series)

    def to_dict(self) -> dict[str, Any]:
        return {
            "dimension": self.dimension,
            "series": self.series,
            "metric": self.metric,
            "chart_type": self.chart_type,
            "transaction_types": self.transaction_types,
            "date_preset": self.date_preset,
            "date_from": self.date_from,
            "date_to": self.date_to,
            "account_ids": self.account_ids,
            "category_ids": self.category_ids,
            "top_n": self.top_n,
            "columns": list(self.columns),
            "window": self.window,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ReportConfig:
        return cls(
            dimension=d.get("dimension", "category"),
            series=d.get("series"),
            metric=d.get("metric", "sum"),
            chart_type=d.get("chart_type", "bar"),
            transaction_types=d.get("transaction_types", ["expense"]),
            date_preset=d.get("date_preset", "this_year"),
            date_from=d.get("date_from"),
            date_to=d.get("date_to"),
            account_ids=d.get("account_ids", []),
            category_ids=d.get("category_ids", []),
            top_n=d.get("top_n", 10),
            columns=_known_columns(d.get("columns", [])),
            window=_known_window(d.get("window")),
        )


def _known_columns(raw: Any) -> list[Column]:
    """The stored columns this version knows, anything else left out."""
    if not isinstance(raw, list):
        return []
    known: list[Column] = [column for column in get_args(Column) if column in raw]
    return known


def _known_window(raw: Any) -> Window:
    """A window the builder offers, or the default when it is not one."""
    known = (window for window in MOVING_AVG_WINDOWS if type(raw) is int and raw == window)
    return next(known, DEFAULT_MOVING_AVG_WINDOW)


def _stored_date(raw: Any) -> datetime.date | None:
    """A stored ISO date, or None for anything else (the engine used to fail on it)."""
    if not isinstance(raw, str):
        return None
    try:
        return datetime.date.fromisoformat(raw)
    except ValueError:
        return None


def _stored_ids(raw: Any) -> list[int]:
    """The stored ids that can be ids, as many as a filter takes."""
    if not isinstance(raw, list):
        return []
    ids = [value for value in raw if type(value) is int and 1 <= value <= 2**31 - 1]
    return ids[:REPORT_MAX_IDS]


def _top_n_applies(series: Dimension | None, active: list[Column]) -> bool:
    """Whether ``top_n`` cuts the result.

    Not on a one-dimensional trend: a sequence cut to its ten biggest months
    is not a sequence, and the months it dropped would come back from the
    zero-fill as months of nothing. A pivot cuts its rows, not its series.
    """
    return series is not None or not any(column in TREND_COLUMNS for column in active)


#: The charts in the order the builder offers them.
_CHART_ORDER: tuple[ChartType, ...] = ("bar", "line", "pie", "donut", "table")


@dataclass
class ReportResult:
    labels: list[str]
    values: list[float]
    column_header: str  # dimension i18n key, e.g. "dim_category"; the view calls t()
    metric_header: str  # metric i18n key, e.g. "metric_sum"; the view calls t()
    #: The derived columns, when the config asked for any it can answer.
    derived: DerivedResult | None = None


@dataclass(frozen=True)
class PivotResult:
    """A report grouped by two dimensions: rows, series, and a cell for each pair.

    ``cells[row][series]`` is the metric for that pair, zero where the
    ledger has nothing — a category with no spend in March is a zero in
    March, not a missing column. The totals are sums along each axis, which
    is arithmetic the ``avg`` metric has no use for: a column of averages
    added together is not the average of anything (`KAL-RPT-004`), and the
    view leaves the Total column and footer off on that measure.
    """

    row_header: str  # dimension i18n key, e.g. "dim_category"; the view calls t()
    series_header: str  # dimension i18n key, e.g. "dim_month"; the view calls t()
    row_labels: list[str]
    series_labels: list[str]
    cells: list[list[float]]  # [row][series]
    metric_header: str  # metric i18n key, e.g. "metric_sum"; the view calls t()
    row_totals: list[float]
    series_totals: list[float]
    #: The derived columns, per row along the series axis.
    derived: DerivedResult | None = None


@dataclass(frozen=True)
class ReportTableData:
    columns: list[dict[str, str]]
    rows: list[dict[str, str]]


_CHART_TYPE_ICONS: dict[str, str] = {
    "bar": "bar_chart",
    "line": "show_chart",
    "pie": "pie_chart",
    "donut": "donut_large",
    "table": "table_chart",
}


def chart_type_icon(chart_type: str) -> str:
    return _CHART_TYPE_ICONS.get(chart_type, "bar_chart")


def report_config_from_builder_state(state: dict[str, Any]) -> ReportConfig:
    """Build a ``ReportConfig`` from the report builder UI state dict."""
    return ReportConfig(
        dimension=state["dimension"],
        series=state["series"],
        metric=state["metric"],
        chart_type=state["chart_type"],
        transaction_types=state["transaction_types"],
        date_preset=state["date_preset"],
        date_from=state["date_from"] or None,
        date_to=state["date_to"] or None,
        account_ids=state["account_ids"],
        category_ids=state["category_ids"],
        top_n=int(state["top_n"] or 0) or None,
        columns=_known_columns(state["columns"]),
        window=_known_window(state["window"]),
    )


def build_report_table_data(result: ReportResult) -> ReportTableData:
    columns = [
        {
            "name": "label",
            "label": result.column_header,
            "field": "label",
            "align": "left",
        },
        {
            "name": "value",
            "label": result.metric_header,
            "field": "value",
            "align": "right",
        },
    ]
    rows = [
        {"label": lbl, "value": f"{v:,.2f}"}
        for lbl, v in zip(result.labels, result.values, strict=False)
    ]
    return ReportTableData(columns=columns, rows=rows)


#: Axes grouped by id and named in Python, with the label of their null bucket.
_NAMED_AXES: dict[str, tuple[type[Category] | type[Account] | type[Institution], str]] = {
    "category": (Category, UNCATEGORISED_LABEL),
    "account": (Account, "—"),
    "institution": (Institution, NO_INSTITUTION_LABEL),
}


# ── Service ────────────────────────────────────────────────────────────────────


class SavedReportService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── CRUD ──────────────────────────────────────────────────────────────────

    async def list(self) -> builtins.list[SavedReport]:
        result = await self.session.execute(select(SavedReport))
        return by_name(result.scalars().all())

    async def get(self, report_id: int) -> SavedReport | None:
        result = await self.session.execute(select(SavedReport).where(SavedReport.id == report_id))
        return result.scalar_one_or_none()

    async def create(self, data: SavedReportCreate) -> SavedReport:
        stored = json.dumps(data.config.model_dump(mode="json"))
        report = SavedReport(name=data.name, config=stored)
        self.session.add(report)
        await self.session.commit()
        await self.session.refresh(report)
        return report

    async def delete(self, report_id: int) -> bool:
        """Delete a saved report; False when there is none with this id."""
        report = await self.get(report_id)
        if report is None:
            return False
        await self.session.delete(report)
        await self.session.commit()
        return True

    @classmethod
    def describe(cls, report: SavedReport) -> SavedReportResponse:
        return SavedReportResponse(
            id=report.id, name=report.name, config=cls.stored_config(report.config)
        )

    # ── The query as a schema ─────────────────────────────────────────────────

    @classmethod
    def stored_config(cls, raw: str) -> ReportConfigSchema:
        """A stored query as this version reads it (`KAL-RPT-007`).

        A config is free-form JSON, some of it written before the second
        dimension, the columns and the window existed, or by a page that kept
        rules the schema now states. What is missing gets its default; what
        the schema would refuse is read the way the engine always read it.
        """
        try:
            data = json.loads(raw)
        except ValueError:
            data = None
        return cls.readable_config(data if isinstance(data, dict) else {})

    @staticmethod
    def readable_config(data: dict[str, Any]) -> ReportConfigSchema:
        """``ReportConfig.to_dict``'s shape, of any age, as a valid schema."""

        def one_of(key: str, allowed: tuple[Any, ...], default: Any) -> Any:
            value = data.get(key)
            return value if value in allowed else default

        dimension = one_of("dimension", get_args(Dimension), "category")
        series = one_of("series", get_args(Dimension), None)
        raw_types = data.get("transaction_types", ["expense"])
        types = raw_types if isinstance(raw_types, builtins.list) else ["expense"]
        known_types = [t for t in get_args(TransactionTypeName) if t in types]
        raw_top_n = data.get("top_n", 10)
        top_n = raw_top_n if type(raw_top_n) is int else 0
        return ReportConfigSchema(
            dimension=dimension,
            # One axis twice asks nothing; the grouping keeps it.
            series=None if series == dimension else series,
            metric=one_of("metric", get_args(Metric), "sum"),
            chart_type=one_of("chart_type", get_args(ChartType), "bar"),
            # No type at all was read as no filter: every type.
            transaction_types=known_types if types else list(get_args(TransactionTypeName)),
            date_preset=one_of("date_preset", get_args(DatePreset), "this_year"),
            date_from=_stored_date(data.get("date_from")),
            date_to=_stored_date(data.get("date_to")),
            account_ids=_stored_ids(data.get("account_ids")),
            category_ids=_stored_ids(data.get("category_ids")),
            top_n=min(max(top_n, 0), TOP_N_MAX),
            columns=_known_columns(data.get("columns", [])),
            window=_known_window(data.get("window")),
        )

    @staticmethod
    def options(config: ReportConfigSchema) -> ReportOptions:
        """What the query allows: its charts, its columns, its limit and its total."""
        active = config.active_columns()
        return ReportOptions(
            charts=[
                ReportChartOption(chart_type=chart, available=reason is None, reason_key=reason)
                for chart in _CHART_ORDER
                for reason in [chart_unavailable_reason(chart, config.series)]
            ],
            columns=[
                ReportColumnOption(column=column, available=reason is None, reason_key=reason)
                for column in get_args(Column)
                for reason in [column_unavailable_reason(column, config.dimension, config.series)]
            ],
            active_columns=active,
            top_n_applies=_top_n_applies(config.series, active),
            has_total=config.metric != "avg",
        )

    async def run(self, config: ReportConfigSchema) -> ReportRunResponse:
        """Run a query and answer with what ran, what it allows and its typed result."""
        from kaleta.services.report_answer import answer

        query = ReportConfig.from_dict(config.model_dump(mode="json"))
        result = await self.execute(query)
        date_from, date_to = self._resolve_dates(query)
        return ReportRunResponse(
            config=config,
            options=self.options(config),
            result=answer(result, config),
            date_from=date_from,
            date_to=date_to,
            transactions=await self._count_in_scope(query, date_from, date_to),
        )

    async def _count_in_scope(
        self,
        config: ReportConfig,
        date_from: datetime.date | None,
        date_to: datetime.date | None,
    ) -> int:
        """How many transactions the query reads, by the filters its run applied.

        A category filter reads split lines, so it counts the transactions
        whose lines it took, each once.
        """
        if config.category_ids:
            flow = categorised_flows_selectable()
            stmt = select(func.count(func.distinct(flow.c.transaction_id))).where(
                *self._flow_filters(config, date_from, date_to, flow)
            )
        else:
            stmt = select(func.count(Transaction.id)).where(
                *self._transaction_filters(config, date_from, date_to)
            )
        return int((await self.session.execute(stmt)).scalar_one())

    # ── Query execution ────────────────────────────────────────────────────────

    async def execute(self, config: ReportConfig) -> ReportResult | PivotResult:
        """Run the query. A ``series`` makes the answer a matrix, not a list.

        Callers branch on the type they get back: a report without a second
        dimension is the ``ReportResult`` it has always been, so every saved
        report still runs and draws exactly as it did.
        """
        if config.series is not None and config.series == config.dimension:
            raise ValidationError("A report cannot be grouped by the same dimension twice.")
        date_from, date_to = self._resolve_dates(config)
        # The flows path attributes split lines to their own categories, so it
        # is the one that can answer for a category on *either* axis.
        result: ReportResult | PivotResult
        if config.dimension == "category" or config.series == "category" or config.category_ids:
            result = await self._execute_on_flows(config, date_from, date_to)
        else:
            result = await self._execute_on_transactions(config, date_from, date_to)
        return self._with_columns(result, config)

    @staticmethod
    def _with_columns(
        result: ReportResult | PivotResult, config: ReportConfig
    ) -> ReportResult | PivotResult:
        """The result with its derived columns, computed over the grouped rows.

        In Python, not SQL: the rows are a few hundred cells at most, both
        dialects stay untouched, and the arithmetic sits in one pure module.
        Imported here rather than at the top because that module reads this
        one's result types.
        """
        from kaleta.services.report_columns import derive, fill_time_axis

        columns = config.active_columns()
        if not columns:
            return result
        if any(column in TREND_COLUMNS for column in columns):
            result = fill_time_axis(result, config.trend_axis)
        return dataclasses.replace(result, derived=derive(result, columns, config.window))

    @staticmethod
    def _limit(config: ReportConfig) -> int | None:
        """The SQL row limit of a one-dimensional report, if any.

        None when a trend column is on: a sequence cut to its ten biggest
        months is not a sequence, and the months it dropped would come back
        from the zero-fill as months of nothing.
        """
        if not config.top_n or config.top_n <= 0:
            return None
        if not _top_n_applies(config.series, config.active_columns()):
            return None
        return config.top_n

    async def _execute_on_transactions(
        self,
        config: ReportConfig,
        date_from: datetime.date | None,
        date_to: datetime.date | None,
    ) -> ReportResult | PivotResult:
        filters = self._transaction_filters(config, date_from, date_to)
        dim_expr, joins, col_header, is_weekday, is_type = self._dimension(config.dimension)
        metric_expr, metric_header = self._metric_exprs(config.metric, use_flows=False)

        if config.series is not None:
            series_expr, series_joins, series_header, series_is_weekday, series_is_type = (
                self._dimension(config.series)
            )
            stmt = (
                select(
                    dim_expr.label("label"),
                    series_expr.label("series"),
                    metric_expr.label("value"),
                )
                .where(*filters)
                .group_by(dim_expr, series_expr)
            )
            for join_target, condition, isouter in self._merge_joins(joins, series_joins):
                stmt = stmt.join(join_target, condition, isouter=isouter)
            rows = builtins.list((await self.session.execute(stmt)).fetchall())
            return self._rows_to_pivot(
                rows,
                config=config,
                headers=(col_header, series_header, metric_header),
                weekday_axes=(is_weekday, series_is_weekday),
                type_axes=(is_type, series_is_type),
                names=(
                    await self._axis_names(config.dimension, {r.label for r in rows}),
                    await self._axis_names(config.series, {r.series for r in rows}),
                ),
            )

        stmt = (
            select(dim_expr.label("label"), metric_expr.label("value"))
            .where(*filters)
            .group_by(dim_expr)
            .order_by(metric_expr.desc())
        )
        for join_target, condition, isouter in joins:
            stmt = stmt.join(join_target, condition, isouter=isouter)
        if (limit := self._limit(config)) is not None:
            stmt = stmt.limit(limit)

        rows = builtins.list((await self.session.execute(stmt)).fetchall())
        names = await self._axis_names(config.dimension, {r.label for r in rows})
        return self._rows_to_result(rows, col_header, metric_header, is_weekday, is_type, names)

    async def _execute_on_flows(
        self,
        config: ReportConfig,
        date_from: datetime.date | None,
        date_to: datetime.date | None,
    ) -> ReportResult | PivotResult:
        flow = categorised_flows_selectable()
        filters = self._flow_filters(config, date_from, date_to, flow)
        dim_expr, joins, col_header, is_weekday, is_type = self._flow_dimension(
            config.dimension, flow
        )
        metric_expr, metric_header = self._metric_exprs(config.metric, use_flows=True, flow=flow)

        if config.series is not None:
            series_expr, series_joins, series_header, series_is_weekday, series_is_type = (
                self._flow_dimension(config.series, flow)
            )
            stmt = (
                select(
                    dim_expr.label("label"),
                    series_expr.label("series"),
                    metric_expr.label("value"),
                )
                .select_from(flow)
                .where(*filters)
                .group_by(dim_expr, series_expr)
            )
            for join_target, condition, isouter in self._merge_joins(joins, series_joins):
                stmt = stmt.join(join_target, condition, isouter=isouter)
            rows = builtins.list((await self.session.execute(stmt)).fetchall())
            return self._rows_to_pivot(
                rows,
                config=config,
                headers=(col_header, series_header, metric_header),
                weekday_axes=(is_weekday, series_is_weekday),
                type_axes=(is_type, series_is_type),
                names=(
                    await self._axis_names(config.dimension, {r.label for r in rows}),
                    await self._axis_names(config.series, {r.series for r in rows}),
                ),
            )

        stmt = (
            select(dim_expr.label("label"), metric_expr.label("value"))
            .select_from(flow)
            .where(*filters)
            .group_by(dim_expr)
            .order_by(metric_expr.desc())
        )
        for join_target, condition, isouter in joins:
            stmt = stmt.join(join_target, condition, isouter=isouter)
        if (limit := self._limit(config)) is not None:
            stmt = stmt.limit(limit)

        rows = builtins.list((await self.session.execute(stmt)).fetchall())
        names = await self._axis_names(config.dimension, {r.label for r in rows})
        return self._rows_to_result(rows, col_header, metric_header, is_weekday, is_type, names)

    async def _axis_names(
        self, dimension: Dimension | None, keys: set[Any]
    ) -> dict[Any, str] | None:
        """``{id: name}`` for an axis grouped by id; None for any other axis.

        The id ``None`` is the axis's own bucket for "nothing": an
        uncategorised flow, an account without an institution.
        """
        if dimension not in _NAMED_AXES:
            return None
        model, nothing = _NAMED_AXES[dimension]
        ids = [key for key in keys if key is not None]
        names: dict[Any, str] = {None: nothing}
        if ids:
            rows = await self.session.execute(select(model.id, model.name).where(model.id.in_(ids)))
            names.update({row.id: row.name for row in rows})
        for key in ids:
            names.setdefault(key, "—")
        return names

    @staticmethod
    def _merge_joins(
        *join_lists: builtins.list[tuple[Any, Any, bool]],
    ) -> builtins.list[tuple[Any, Any, bool]]:
        """Both axes' joins, each table joined once.

        Grouping by Institution and Account both want ``accounts`` in the
        statement, and joining it twice is an error rather than a wider query.
        The first condition for a table wins: the axes ask for the same rows,
        so the two conditions on a shared table are the same condition.
        """
        merged: builtins.list[tuple[Any, Any, bool]] = []
        seen: set[Any] = set()
        for joins in join_lists:
            for join_target, condition, isouter in joins:
                if join_target in seen:
                    continue
                seen.add(join_target)
                merged.append((join_target, condition, isouter))
        return merged

    # ── Pivot shaping ─────────────────────────────────────────────────────────

    @classmethod
    def _rows_to_pivot(
        cls,
        rows: builtins.list[Any],
        *,
        config: ReportConfig,
        headers: tuple[str, str, str],
        weekday_axes: tuple[bool, bool],
        type_axes: tuple[bool, bool],
        names: tuple[dict[Any, str] | None, dict[Any, str] | None] = (None, None),
    ) -> PivotResult:
        """Turn ``(row, series, value)`` triples into the matrix the view draws.

        Ordering and the ``top_n`` cut happen here rather than in SQL: the row
        axis is cut by what each row *totals* across the whole series, which is
        a figure the grouped query does not have a row for.
        """
        row_header, series_header, metric_header = headers
        row_is_weekday, series_is_weekday = weekday_axes
        row_is_type, series_is_type = type_axes
        row_names, series_names = names
        if config.series is None:  # only ever called on the pivot path
            raise ValueError("A pivot needs a series dimension.")

        cells: dict[Any, dict[Any, float]] = {}
        row_totals: dict[Any, float] = {}
        for row in rows:
            value = float(row.value) if row.value is not None else 0.0
            cells.setdefault(row.label, {})[row.series] = value
            row_totals[row.label] = row_totals.get(row.label, 0.0) + value

        series_totals: dict[Any, float] = {}
        for by_series in cells.values():
            for series_key, value in by_series.items():
                series_totals[series_key] = series_totals.get(series_key, 0.0) + value

        kept, folded = cls._cut_rows(row_totals, config)
        row_order = cls._axis_order(kept, config.dimension, row_totals, row_names)
        series_order = cls._axis_order(
            builtins.list(series_totals), config.series, series_totals, series_names
        )

        matrix = [[cells.get(key, {}).get(s, 0.0) for s in series_order] for key in row_order]
        labels = [cls._label_of(key, row_is_weekday, row_is_type, row_names) for key in row_order]
        if folded:
            matrix.append(
                [sum(cells.get(key, {}).get(s, 0.0) for key in folded) for s in series_order]
            )
            labels.append(OTHER_ROW_LABEL)

        return PivotResult(
            row_header=row_header,
            series_header=series_header,
            row_labels=labels,
            series_labels=[
                cls._label_of(key, series_is_weekday, series_is_type, series_names)
                for key in series_order
            ],
            cells=matrix,
            metric_header=metric_header,
            row_totals=[sum(cell_row) for cell_row in matrix],
            series_totals=[sum(column) for column in zip(*matrix, strict=True)] if matrix else [],
        )

    @staticmethod
    def _cut_rows(
        row_totals: dict[Any, float],
        config: ReportConfig,
    ) -> tuple[builtins.list[Any], builtins.list[Any]]:
        """The rows the pivot draws, and the ones an ``Other`` row stands for.

        ``top_n`` keeps the biggest rows by their total across the series, not
        the first ones on the axis: a pivot of twelve months cut to the ten
        earliest would answer a question nobody asked.

        Nothing is folded on the ``avg`` measure — averaging a column of
        averages is the same lie as summing one (`KAL-RPT-004`), so the
        cut-off rows are left out instead of being misrepresented.
        """
        keys = builtins.list(row_totals)
        limit = config.top_n or 0
        if limit <= 0 or len(keys) <= limit:
            return keys, []
        biggest = sorted(keys, key=lambda key: row_totals[key], reverse=True)
        if config.metric == "avg":
            return biggest[:limit], []
        return biggest[:limit], biggest[limit:]

    @staticmethod
    def _axis_order(
        keys: builtins.list[Any],
        dimension: Dimension,
        totals: dict[Any, float],
        names: dict[Any, str] | None = None,
    ) -> builtins.list[Any]:
        """A sequence stays in its own order; a bucket is ranked by its total.

        Sorted on the raw grouped value rather than on the label, so weekdays
        run Sunday-first off their index instead of alphabetically off their
        name. A named axis (grouped by id) breaks ties on the name.
        """
        if dimension in TIME_DIMENSIONS:
            return sorted(keys, key=lambda key: (key is None, str(key)))
        if names is not None:
            return sorted(keys, key=lambda key: (-totals.get(key, 0.0), text_key(names[key])))
        return sorted(keys, key=lambda key: (-totals.get(key, 0.0), str(key)))

    @staticmethod
    def _label_of(
        raw: Any, is_weekday: bool, is_type: bool, names: dict[Any, str] | None = None
    ) -> str:
        """The same labelling the one-dimensional path does, for one value.

        A named axis is already resolved to its name (or a fallback sentinel);
        a weekday carries its ordinal and a ``type`` its enum value, both as
        sentinels the view turns into the reader's own words.
        """
        if names is not None:
            return names[raw]
        if raw is None:
            return "?" if is_weekday else "—"
        if is_weekday:
            return weekday_label(int(raw))
        if is_type:
            return _type_label(raw)
        return str(raw)

    @staticmethod
    def _rows_to_result(
        rows: builtins.list[Any],
        col_header: str,
        metric_header: str,
        is_weekday: bool,
        is_type: bool,
        names: dict[Any, str] | None = None,
    ) -> ReportResult:
        if names is not None:
            labels = [names[r.label] for r in rows]
        elif is_weekday:
            labels = [weekday_label(int(r.label)) if r.label is not None else "?" for r in rows]
        elif is_type:
            labels = [_type_label(r.label) if r.label is not None else "—" for r in rows]
        else:
            labels = [str(r.label) if r.label is not None else "—" for r in rows]

        values = [float(r.value) if r.value is not None else 0.0 for r in rows]
        return ReportResult(
            labels=labels,
            values=values,
            column_header=col_header,
            metric_header=metric_header,
        )

    @staticmethod
    def _transaction_filters(
        config: ReportConfig,
        date_from: datetime.date | None,
        date_to: datetime.date | None,
    ) -> builtins.list[Any]:
        filters: builtins.list[Any] = [Transaction.is_internal_transfer == False]  # noqa: E712
        filters.append(Transaction.id.not_in(loan_linked_transaction_ids()))
        if date_from:
            filters.append(Transaction.date >= date_from)
        if date_to:
            filters.append(Transaction.date <= date_to)
        filters.extend(SavedReportService._type_filters(config, Transaction.type))
        if config.account_ids:
            filters.append(Transaction.account_id.in_(config.account_ids))
        return filters

    @staticmethod
    def _flow_filters(
        config: ReportConfig,
        date_from: datetime.date | None,
        date_to: datetime.date | None,
        flow: Any,
    ) -> builtins.list[Any]:
        filters: builtins.list[Any] = [flow.c.is_internal_transfer == False]  # noqa: E712
        filters.append(flow.c.transaction_id.not_in(loan_linked_transaction_ids()))
        if date_from:
            filters.append(flow.c.date >= date_from)
        if date_to:
            filters.append(flow.c.date <= date_to)
        filters.extend(SavedReportService._type_filters(config, flow.c.type))
        if config.account_ids:
            filters.append(flow.c.account_id.in_(config.account_ids))
        if config.category_ids:
            filters.append(flow.c.category_id.in_(config.category_ids))
        return filters

    @staticmethod
    def _type_filters(config: ReportConfig, type_column: Any) -> builtins.list[Any]:
        if not config.transaction_types:
            return []
        _type_map = {
            "expense": TransactionType.EXPENSE,
            "income": TransactionType.INCOME,
            "transfer": TransactionType.TRANSFER,
        }
        type_clauses = [
            type_column == _type_map[t] for t in config.transaction_types if t in _type_map
        ]
        return [or_(*type_clauses)] if type_clauses else []

    @staticmethod
    def _metric_exprs(
        metric: Metric,
        *,
        use_flows: bool,
        flow: Any | None = None,
    ) -> tuple[Any, str]:
        amount_col = flow.c.amount if use_flows and flow is not None else Transaction.amount
        if metric == "sum":
            return func.sum(amount_col), "metric_sum"
        if metric == "count":
            if use_flows:
                return func.count(), "metric_count"
            return func.count(Transaction.id), "metric_count"
        return func.avg(amount_col), "metric_avg"

    # ── Helpers ────────────────────────────────────────────────────────────────

    @staticmethod
    def _resolve_dates(
        config: ReportConfig,
    ) -> tuple[datetime.date | None, datetime.date | None]:
        today = datetime.date.today()
        preset = config.date_preset

        if preset == "this_month":
            return today.replace(day=1), today
        if preset == "last_month":
            first = today.replace(day=1)
            last_day_prev = first - datetime.timedelta(days=1)
            return last_day_prev.replace(day=1), last_day_prev
        if preset == "this_year":
            return today.replace(month=1, day=1), today
        if preset == "last_year":
            y = today.year - 1
            return datetime.date(y, 1, 1), datetime.date(y, 12, 31)
        if preset == "last_30":
            return today - datetime.timedelta(days=30), today
        if preset == "last_90":
            return today - datetime.timedelta(days=90), today
        if preset == "last_12_months":
            return today - datetime.timedelta(days=365), today
        if preset == "custom":
            df = datetime.date.fromisoformat(config.date_from) if config.date_from else None
            dt = datetime.date.fromisoformat(config.date_to) if config.date_to else None
            return df, dt
        # all_time
        return None, None

    @staticmethod
    def _dimension(
        dim: Dimension,
    ) -> tuple[Any, builtins.list[tuple[Any, Any, bool]], str, bool, bool]:
        """Return (dim_expr, joins, column_key, is_weekday, is_type).

        ``column_key`` is a ``reports.*`` i18n key (e.g. ``"dim_category"``),
        not a word: the service stays presentation-free and the view resolves
        it through ``t()``. Category, account and institution group by **id**:
        their names are ciphertext, which SQL can neither group nor order by.
        ``_axis_names`` turns the ids into names afterwards, in Python.
        """
        if dim == "category":
            return (Transaction.category_id, [], "dim_category", False, False)
        if dim == "account":
            return (Transaction.account_id, [], "dim_account", False, False)
        if dim == "institution":
            return (
                Account.institution_id,
                [(Account, Transaction.account_id == Account.id, False)],
                "dim_institution",
                False,
                False,
            )
        if dim == "month":
            return (
                func.to_char(Transaction.date, "YYYY-MM", type_=String),
                [],
                "dim_month",
                False,
                False,
            )
        if dim == "year":
            return (
                extract("year", Transaction.date).label("year"),
                [],
                "dim_year",
                False,
                False,
            )
        if dim == "type":
            return (
                Transaction.type,
                [],
                "dim_type",
                False,
                True,
            )
        if dim == "weekday":
            return (
                cast(extract("dow", Transaction.date), Integer),
                [],
                "dim_weekday",
                True,
                False,
            )
        # Dimension is a closed Literal and every member is handled above, so
        # this is unreachable; assert_never makes a future unhandled member a
        # mypy error here (and a loud failure at runtime) instead of silently
        # grouping by category.
        assert_never(dim)

    @staticmethod
    def _flow_dimension(
        dim: Dimension,
        flow: Any,
    ) -> tuple[Any, builtins.list[tuple[Any, Any, bool]], str, bool, bool]:
        """Return (dim_expr, joins, column_key, is_weekday, is_type) for categorised flows."""
        if dim == "category":
            return (flow.c.category_id, [], "dim_category", False, False)
        if dim == "account":
            return (flow.c.account_id, [], "dim_account", False, False)
        if dim == "institution":
            return (
                Account.institution_id,
                [(Account, flow.c.account_id == Account.id, False)],
                "dim_institution",
                False,
                False,
            )
        if dim == "month":
            return (
                func.to_char(flow.c.date, "YYYY-MM", type_=String),
                [],
                "dim_month",
                False,
                False,
            )
        if dim == "year":
            return (
                extract("year", flow.c.date).label("year"),
                [],
                "dim_year",
                False,
                False,
            )
        if dim == "type":
            return (
                flow.c.type,
                [],
                "dim_type",
                False,
                True,
            )
        if dim == "weekday":
            return (
                cast(extract("dow", flow.c.date), Integer),
                [],
                "dim_weekday",
                True,
                False,
            )
        # Unreachable for the same reason as ``_dimension``; fail loudly rather
        # than silently grouping an unknown dimension by category.
        assert_never(dim)
