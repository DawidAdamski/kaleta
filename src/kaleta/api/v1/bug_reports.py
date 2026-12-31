# SPDX-License-Identifier: AGPL-3.0-or-later
"""Problem reports: the member files, lists and withdraws their own."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_browser_user_id, get_session
from kaleta.auth.report_quota import ReportQuota
from kaleta.auth.session import session_log_ref
from kaleta.models.bug_report import BugReport
from kaleta.schemas.bug_report import BugReportCreate, BugReportFiled, BugReportResponse
from kaleta.services.bug_report_service import BugReportService, report_issue_url

router = APIRouter(prefix="/bug-reports", tags=["Bug reports"])

_COOKIE_ONLY = (
    "For cookie sessions only: a bearer token is refused with 401, because a report "
    "belongs to the browser session it was filed from."
)
_404: dict[int | str, dict[str, Any]] = {
    404: {"description": "No report of the member's own has this id"}
}


def _to_response(report: BugReport) -> BugReportResponse:
    return BugReportResponse(
        report_id=report.report_id,
        created_at=report.created_at,
        summary=report.summary,
        status=report.status.value,
    )


@router.get(
    "",
    response_model=list[BugReportResponse],
    summary="The member's own problem reports",
    description=f"The newest 20 reports the signed-in member filed, newest first. {_COOKIE_ONLY}",
)
async def list_own_reports(
    user_id: int = Depends(get_browser_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[BugReportResponse]:
    reports = await BugReportService(session).list_own(user_id)
    return [_to_response(report) for report in reports]


@router.post(
    "",
    response_model=BugReportFiled,
    status_code=201,
    summary="File a problem report",
    description=(
        "Stores the report in the family's schema and hands it to the instance's "
        "delivery (webhook or e-mail, when configured). With `attach_logs` the last "
        "redacted log lines of this browser session go with it. Refused with 403 "
        "`bug_reports_disabled` while `KALETA_BUG_REPORTS_ENABLED` is off, and with 422 "
        "after five reports from one member in an hour (withdrawing one gives no place "
        "back). " + _COOKIE_ONLY
    ),
    responses={403: {"description": "Problem reports are turned off on this instance"}},
)
async def file_report(
    data: BugReportCreate,
    user_id: int = Depends(get_browser_user_id),
    session: AsyncSession = Depends(get_session),
) -> BugReportFiled:
    session_ref = session_log_ref()
    ReportQuota.take(user_id, session_ref=session_ref)
    report = await BugReportService(session).submit(
        summary=data.summary,
        description=data.description,
        session_id=session_ref,
        user_id=user_id,
        attach_logs=data.attach_logs,
        event_ids=list(data.event_ids),
        route=data.route,
        user_agent=data.user_agent,
        viewport=data.viewport,
        locale=data.locale,
        contact_email=data.contact_email,
    )
    return BugReportFiled(
        **_to_response(report).model_dump(),
        github_issue_url=report_issue_url(report),
        logs_attached=report.log_excerpt is not None,
    )


@router.delete(
    "/{report_id}",
    status_code=204,
    summary="Withdraw one of the member's own reports",
    description=(
        "Deletes the report for good. Another member's report, or one of another "
        "family, answers 404 as an unknown id does. Works while filing is turned off: "
        "a member may always take their words back. " + _COOKIE_ONLY
    ),
    responses=_404,
)
async def withdraw_report(
    report_id: str,
    user_id: int = Depends(get_browser_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    await BugReportService(session).delete(report_id, user_id=user_id)
