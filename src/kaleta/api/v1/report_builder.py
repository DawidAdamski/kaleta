# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/reports/builder`` and ``/api/v1/reports/saved`` — the ad-hoc report builder.

A query is a ``ReportConfigSchema``: run it, ask what it allows, or keep it as a
saved report. Saved reports are kept as they were written; reading one gives
the query as this version reads it.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.exceptions import NotFoundError
from kaleta.schemas.report import (
    ReportConfigDraft,
    ReportConfigSchema,
    ReportDraftResponse,
    ReportRunResponse,
    SavedReportCreate,
    SavedReportResponse,
)
from kaleta.services.saved_report_service import SavedReportService

_404: dict[int | str, dict[str, Any]] = {404: {"description": "No saved report with this id"}}
_422: dict[int | str, dict[str, Any]] = {
    422: {
        "description": "A query the builder cannot run, refused at its field: no transaction "
        "type, a second dimension equal to the grouping, more than 100 rows, an invalid date"
    }
}

#: A saved report's id, within the column's range.
SavedReportId = Annotated[int, Path(ge=1, le=2**31 - 1)]

router = APIRouter(prefix="/reports", tags=["Report builder"])


def _not_found(report_id: int) -> NotFoundError:
    return NotFoundError(
        f"Saved report {report_id} not found",
        message_key="reports.err_not_found",
        params={"report_id": report_id},
    )


@router.post(
    "/builder/run",
    response_model=ReportRunResponse,
    summary="Run a report builder query",
    description=(
        "Answers with the query that ran (a chart that cannot draw it is replaced by `bar`), "
        "what the query allows, and the result: ranked `rows` without a second dimension, a "
        "`pivot` with one. Each label has a `kind` to translate; amounts are to the grosz."
    ),
    responses=_422,
)
async def run_report(
    config: ReportConfigSchema, session: AsyncSession = Depends(get_session)
) -> ReportRunResponse:
    return await SavedReportService(session).run(config)


@router.post(
    "/builder/options",
    response_model=ReportDraftResponse,
    summary="What a query being edited allows",
    description=(
        "The query as it would run, and the charts, columns, row limit and total it allows. "
        "Choosing the grouping the second dimension had clears the second dimension. An "
        "empty body gives a new report's query. Reads no data."
    ),
    responses=_422,
)
async def report_options(
    config: ReportConfigDraft, session: AsyncSession = Depends(get_session)
) -> ReportDraftResponse:
    query = ReportConfigSchema.model_validate(config.model_dump())
    return ReportDraftResponse(config=query, options=SavedReportService(session).options(query))


@router.get(
    "/saved",
    response_model=list[SavedReportResponse],
    summary="List saved reports",
    description="By name. Each carries its query as this version reads it.",
)
async def list_saved_reports(
    session: AsyncSession = Depends(get_session),
) -> list[SavedReportResponse]:
    service = SavedReportService(session)
    return [service.describe(report) for report in await service.list()]


@router.post(
    "/saved",
    response_model=SavedReportResponse,
    status_code=201,
    summary="Save a report",
    description="The name is stripped and must not be blank. Names need not be unique.",
    responses=_422,
)
async def create_saved_report(
    data: SavedReportCreate, session: AsyncSession = Depends(get_session)
) -> SavedReportResponse:
    service = SavedReportService(session)
    return service.describe(await service.create(data))


@router.get(
    "/saved/{report_id}",
    response_model=SavedReportResponse,
    summary="Get a saved report",
    responses=_404,
)
async def get_saved_report(
    report_id: SavedReportId, session: AsyncSession = Depends(get_session)
) -> SavedReportResponse:
    service = SavedReportService(session)
    report = await service.get(report_id)
    if report is None:
        raise _not_found(report_id)
    return service.describe(report)


@router.delete(
    "/saved/{report_id}",
    status_code=204,
    summary="Delete a saved report",
    responses=_404,
)
async def delete_saved_report(
    report_id: SavedReportId, session: AsyncSession = Depends(get_session)
) -> None:
    if not await SavedReportService(session).delete(report_id):
        raise _not_found(report_id)
