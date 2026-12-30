# SPDX-License-Identifier: AGPL-3.0-or-later
"""A report builder result as the API answers it: typed labels, amounts, totals.

The query engine (``saved_report_service``) labels its rows with NUL-prefixed
sentinels for the buckets no language spells the same; this module turns each
into a ``ReportLabel`` with a kind, so a client translates kinds and never
parses a string. It also states the totals the page used to add up itself:
none on the average measure, whose sum is not the average of anything
(`KAL-RPT-004`).
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from kaleta.schemas.report import (
    Dimension,
    ReportConfigSchema,
    ReportLabel,
    ReportPivotCell,
    ReportPivotResult,
    ReportPivotRow,
    ReportRow,
    ReportRowsResult,
)
from kaleta.services.report_columns import DerivedLine, shares
from kaleta.services.saved_report_service import (
    NO_INSTITUTION_LABEL,
    OTHER_ROW_LABEL,
    TYPE_LABEL_PREFIX,
    UNCATEGORISED_LABEL,
    WEEKDAY_LABEL_PREFIX,
    PivotResult,
    ReportResult,
)

_CENT = Decimal("0.01")


def _amount(value: float) -> Decimal:
    """A figure to the grosz; ``repr`` keeps the float's shortest exact spelling."""
    return Decimal(repr(value)).quantize(_CENT, rounding=ROUND_HALF_UP) + 0


def _optional_amount(value: float | None) -> Decimal | None:
    return None if value is None else _amount(value)


def label_of(raw: str, axis: Dimension | None) -> ReportLabel:
    """One engine label as a kind and a value."""
    if raw == UNCATEGORISED_LABEL:
        return ReportLabel(kind="uncategorised")
    if raw == NO_INSTITUTION_LABEL:
        return ReportLabel(kind="no_institution")
    if raw == OTHER_ROW_LABEL:
        return ReportLabel(kind="other")
    if raw.startswith(WEEKDAY_LABEL_PREFIX):
        return ReportLabel(kind="weekday", value=raw[len(WEEKDAY_LABEL_PREFIX) :])
    if raw.startswith(TYPE_LABEL_PREFIX):
        return ReportLabel(kind="type", value=raw[len(TYPE_LABEL_PREFIX) :])
    return ReportLabel(kind="category" if axis == "category" else "text", value=raw)


def _rows(result: ReportResult, config: ReportConfigSchema) -> ReportRowsResult:
    line = result.derived.lines[0] if result.derived is not None else DerivedLine()
    row_shares = shares(result.values)
    rows = [
        ReportRow(
            label=label_of(label, config.dimension),
            value=_amount(value),
            share=row_shares[index],
            rank=None if line.rank is None else line.rank[index],
            change=None if line.change is None else _optional_amount(line.change[index]),
            change_pct=None if line.change_pct is None else line.change_pct[index],
            moving_avg=None
            if line.moving_avg is None
            else _optional_amount(line.moving_avg[index]),
        )
        for index, (label, value) in enumerate(zip(result.labels, result.values, strict=True))
    ]
    total = None if config.metric == "avg" else _amount(sum(result.values))
    return ReportRowsResult(rows=rows, total=total)


def _cell(value: float, line: DerivedLine, index: int) -> ReportPivotCell:
    return ReportPivotCell(
        value=_amount(value),
        share=None if line.share is None else line.share[index],
        rank=None if line.rank is None else line.rank[index],
        change=None if line.change is None else _optional_amount(line.change[index]),
        change_pct=None if line.change_pct is None else line.change_pct[index],
        moving_avg=None if line.moving_avg is None else _optional_amount(line.moving_avg[index]),
    )


def _pivot(result: PivotResult, config: ReportConfigSchema) -> ReportPivotResult:
    with_totals = config.metric != "avg"
    rows = []
    for row_index, (label, cells) in enumerate(zip(result.row_labels, result.cells, strict=True)):
        line = result.derived.lines[row_index] if result.derived is not None else DerivedLine()
        rows.append(
            ReportPivotRow(
                label=label_of(label, config.dimension),
                cells=[_cell(value, line, index) for index, value in enumerate(cells)],
                total=_amount(sum(cells)) if with_totals else None,
            )
        )
    series_totals = [_amount(total) for total in result.series_totals]
    return ReportPivotResult(
        series=[label_of(label, config.series) for label in result.series_labels],
        rows=rows,
        series_totals=series_totals if with_totals else None,
        grand_total=_amount(sum(result.series_totals)) if with_totals else None,
    )


def answer(
    result: ReportResult | PivotResult, config: ReportConfigSchema
) -> ReportRowsResult | ReportPivotResult:
    """The engine's result for ``config`` as the API answers it."""
    if isinstance(result, PivotResult):
        return _pivot(result, config)
    return _rows(result, config)
