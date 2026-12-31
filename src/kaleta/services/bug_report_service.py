# SPDX-License-Identifier: AGPL-3.0-or-later
"""Problem reports written by users, and the diagnostics they agreed to attach."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.config import settings
from kaleta.exceptions import ForbiddenError, NotFoundError, ValidationError
from kaleta.models.bug_report import BugReport, BugReportStatus
from kaleta.observability import MAX_RECORDS, SessionRingBuffer, app_version
from kaleta.services.bug_report_delivery import schedule_delivery, webhook_includes_logs
from kaleta.services.event_service import generate_short_id

logger = logging.getLogger(__name__)

MAX_SUMMARY_CHARS = 120
MAX_DESCRIPTION_CHARS = 5000
#: A member's list shows this many of their newest reports.
OWN_REPORTS_LIMIT = 20
#: The column sizes of what the browser says about itself; longer is cut, not refused.
_ROUTE_CHARS = 260
_USER_AGENT_CHARS = 300
_VIEWPORT_CHARS = 40
_LOCALE_CHARS = 20
GITHUB_NEW_ISSUE = "https://github.com/DawidAdamski/kaleta/issues/new"
#: Reports one session may file within :data:`RATE_LIMIT_WINDOW_HOURS`.
RATE_LIMIT_PER_SESSION = 5
RATE_LIMIT_WINDOW_HOURS = 1
_MAX_REPORT_ID_ATTEMPTS = 5


def _required(value: str | None, *, field: str) -> str:
    text = (value or "").strip()
    if not text:
        # Reached from the report dialog's submit → ``notify_kaleta_error``.
        # ``field`` stays the English column word (``Summary`` / ``Description``):
        # the service has no locale, so only the sentence frame localizes.
        raise ValidationError(
            f"{field} is required",
            message_key="errors.bug_report.field_required",
            params={"field": field},
            field=field.lower(),
        )
    return text


def _cut(value: str | None, limit: int) -> str | None:
    text = (value or "").strip()
    return text[:limit] or None


def github_issue_url(
    *,
    report_id: str,
    summary: str,
    event_ids: list[str],
    version: str,
    route: str | None,
) -> str:
    """Prefilled public issue form — never the description or the log excerpt."""
    query = urlencode(
        {
            "template": "bug.yml",
            "title": f"[Bug]: {summary} ({report_id})"[:120],
            "report_id": report_id,
            "version": version,
            "route": route or "",
            "events": ", ".join(event_ids),
        }
    )
    return f"{GITHUB_NEW_ISSUE}?{query}"


def report_issue_url(report: BugReport) -> str:
    """:func:`github_issue_url` of a filed report."""
    return github_issue_url(
        report_id=report.report_id,
        summary=report.summary,
        event_ids=[str(event_id) for event_id in report.event_ids or []],
        version=report.app_version,
        route=report.route,
    )


def encode_log_excerpt(records: list[dict[str, Any]] | None) -> str | None:
    """Serialise the ring buffer for storage, capped at the buffer size."""
    if not records:
        return None
    return json.dumps(records[-MAX_RECORDS:], ensure_ascii=False)


def decode_log_excerpt(raw: str | None) -> list[dict[str, Any]]:
    """Read back what :func:`encode_log_excerpt` wrote; never raise on junk."""
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return []
    return parsed if isinstance(parsed, list) else []


def webhook_payload(report: BugReport, *, include_logs: bool = False) -> dict[str, Any]:
    """The JSON a delivery route receives — the log excerpt only when asked."""
    payload: dict[str, Any] = {
        "report_id": report.report_id,
        "created_at": report.created_at.isoformat() if report.created_at else None,
        "summary": report.summary,
        "description": report.description,
        "contact_email": report.contact_email,
        "event_ids": list(report.event_ids or []),
        "route": report.route,
        "app_version": report.app_version,
        "user_agent": report.user_agent,
        "viewport": report.viewport,
        "locale": report.locale,
        "status": str(report.status),
    }
    if include_logs:
        payload["log_excerpt"] = decode_log_excerpt(report.log_excerpt)
    return payload


class BugReportService:
    """Create, triage and expire the reports users send from the app."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        summary: str,
        description: str,
        event_ids: list[str] | None = None,
        route: str | None = None,
        user_agent: str | None = None,
        viewport: str | None = None,
        locale: str | None = None,
        contact_email: str | None = None,
        session_id: str | None = None,
        user_id: int | None = None,
        log_records: list[dict[str, Any]] | None = None,
    ) -> BugReport:
        """Persist one report; ``log_records`` is attached only when passed."""
        _require_enabled()
        clean_summary = _required(summary, field="Summary")[:MAX_SUMMARY_CHARS]
        clean_description = _required(description, field="Description")[:MAX_DESCRIPTION_CHARS]
        await self._enforce_rate_limit(session_id)

        report = BugReport(
            report_id=await self._allocate_report_id(),
            created_at=datetime.now(UTC),
            user_id=user_id,
            session_id=session_id,
            contact_email=(contact_email or "").strip() or None,
            summary=clean_summary,
            description=clean_description,
            event_ids=list(event_ids or []),
            route=_cut(route, _ROUTE_CHARS),
            app_version=app_version(),
            user_agent=_cut(user_agent, _USER_AGENT_CHARS),
            viewport=_cut(viewport, _VIEWPORT_CHARS),
            locale=_cut(locale, _LOCALE_CHARS),
            log_excerpt=encode_log_excerpt(log_records),
            status=BugReportStatus.NEW,
        )
        self.session.add(report)
        await self.session.commit()
        await self.session.refresh(report)
        logger.info(
            "Bug report %s filed (events=%s, logs=%s)",
            report.report_id,
            len(report.event_ids or []),
            report.log_excerpt is not None,
        )
        return report

    async def submit(
        self,
        *,
        summary: str,
        description: str,
        session_id: str | None,
        user_id: int | None,
        attach_logs: bool = False,
        event_ids: list[str] | None = None,
        route: str | None = None,
        user_agent: str | None = None,
        viewport: str | None = None,
        locale: str | None = None,
        contact_email: str | None = None,
    ) -> BugReport:
        """File a report and hand it to delivery.

        The log lines are this session's own from the server's ring buffer, and
        only when the member ticked the box; delivery sends them on only when
        the operator allows it (``KALETA_BUG_REPORT_WEBHOOK_INCLUDE_LOGS``).
        """
        report = await self.create(
            summary=summary,
            description=description,
            event_ids=event_ids,
            route=route,
            user_agent=user_agent,
            viewport=viewport,
            locale=locale,
            contact_email=contact_email,
            session_id=session_id,
            user_id=user_id,
            log_records=SessionRingBuffer.records(session_id) if attach_logs else None,
        )
        schedule_delivery(webhook_payload(report, include_logs=webhook_includes_logs()))
        return report

    async def list_own(self, user_id: int) -> list[BugReport]:
        """The member's own newest reports."""
        return await self.list(user_id=user_id, limit=OWN_REPORTS_LIMIT)

    async def list(
        self,
        status: BugReportStatus | None = None,
        *,
        user_id: int | None = None,
        limit: int = 100,
    ) -> list[BugReport]:
        stmt = select(BugReport).order_by(BugReport.created_at.desc()).limit(limit)
        if status is not None:
            stmt = stmt.where(BugReport.status == status)
        if user_id is not None:
            stmt = stmt.where(BugReport.user_id == user_id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get(self, report_id: str) -> BugReport:
        result = await self.session.execute(
            select(BugReport).where(BugReport.report_id == report_id.upper()).limit(1)
        )
        report = result.scalar_one_or_none()
        if report is None:
            # Reached from the Privacy tab's "my reports" delete (a report gone
            # in another tab) → ``DELETE /bug-reports/{id}`` → the SPA's toast.
            raise NotFoundError(
                f"Bug report {report_id} not found",
                message_key="errors.bug_report.report_not_found",
                params={"report_id": report_id},
            )
        return report

    async def mark(self, report_id: str, status: BugReportStatus) -> BugReport:
        report = await self.get(report_id)
        report.status = status
        await self.session.commit()
        await self.session.refresh(report)
        return report

    async def attach_external_ref(self, report_id: str, external_ref: str) -> BugReport:
        report = await self.get(report_id)
        report.external_ref = external_ref
        await self.session.commit()
        await self.session.refresh(report)
        return report

    async def delete(self, report_id: str, *, user_id: int | None = None) -> None:
        """Withdraw a report — the user may always take their words back."""
        report = await self.get(report_id)
        if user_id is not None and report.user_id != user_id:
            # Someone else's report, from the Privacy tab's delete →
            # ``DELETE /bug-reports/{id}`` answers 404, as for an unknown id.
            raise NotFoundError(
                f"Bug report {report_id} not found",
                message_key="errors.bug_report.report_not_found",
                params={"report_id": report_id},
            )
        await self.session.delete(report)
        await self.session.commit()

    async def purge_older_than(self, days: int) -> int:
        if days < 1:
            return 0
        cutoff = datetime.now(UTC) - timedelta(days=days)
        stmt = delete(BugReport).where(BugReport.created_at < cutoff)
        result = await self.session.execute(stmt.execution_options(synchronize_session=False))
        await self.session.commit()
        return int(getattr(result, "rowcount", 0) or 0)

    async def _allocate_report_id(self) -> str:
        for _ in range(_MAX_REPORT_ID_ATTEMPTS):
            candidate = generate_short_id()
            existing = await self.session.scalar(
                select(BugReport.id).where(BugReport.report_id == candidate).limit(1)
            )
            if existing is None:
                return candidate
        raise ValidationError(
            "Could not allocate a unique report id",
            message_key="errors.bug_report.id_allocation_failed",
        )

    async def _enforce_rate_limit(self, session_id: str | None) -> None:
        if session_id is None:
            return
        since = datetime.now(UTC) - timedelta(hours=RATE_LIMIT_WINDOW_HOURS)
        recent = await self.session.scalar(
            select(func.count(BugReport.id)).where(
                BugReport.session_id == session_id,
                BugReport.created_at >= since,
            )
        )
        if int(recent or 0) >= RATE_LIMIT_PER_SESSION:
            raise ValidationError(
                f"Too many reports from this session — try again in an hour "
                f"(limit {RATE_LIMIT_PER_SESSION} per hour)",
                message_key="errors.bug_report.rate_limited",
                params={"limit": RATE_LIMIT_PER_SESSION},
            )


def bug_reports_enabled() -> bool:
    return bool(settings.bug_reports_enabled)


def _require_enabled() -> None:
    if not bug_reports_enabled():
        raise ForbiddenError(
            "Problem reports are turned off on this instance",
            code="bug_reports_disabled",
            message_key="errors.bug_report.disabled",
        )


def bug_report_retention_days() -> int:
    return int(settings.bug_report_retention_days)
