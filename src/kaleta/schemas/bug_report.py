# SPDX-License-Identifier: AGPL-3.0-or-later
"""Problem reports a member files and withdraws from the browser."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints

__all__ = [
    "MAX_REPORT_EVENT_IDS",
    "BugReportCreate",
    "BugReportFiled",
    "BugReportResponse",
    "BugReportStatusName",
]

#: As many as the browser remembers (``web/src/stores/shell.ts``).
MAX_REPORT_EVENT_IDS = 20

BugReportStatusName = Literal["new", "seen", "closed"]

#: An event id as ``event_service.generate_short_id`` makes them.
EventId = Annotated[str, StringConstraints(pattern=r"^[0-9A-HJKMNP-TV-Z]{4,16}$")]


class BugReportCreate(BaseModel):
    """What the member typed and what the page knows about itself.

    The log lines are not in the request: with `attach_logs` the server attaches
    the last lines it logged for this browser session, already redacted.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    # One line: it becomes an e-mail's Subject, where a line break ends the header.
    summary: str = Field(
        max_length=120,
        pattern=r"^[^\r\n]*$",
        description="One line, the member's own; required",
    )
    description: str = Field(
        max_length=5000,
        description=(
            "What happened, in the member's words; required, and stored unencrypted "
            "as operator data"
        ),
    )
    contact_email: str | None = Field(
        default=None,
        max_length=320,
        description="Where the maintainer may answer; blank by default",
    )
    event_ids: list[EventId] = Field(
        default_factory=list,
        max_length=MAX_REPORT_EVENT_IDS,
        description="Error ids this browser saw and the member kept",
    )
    # Longer than the columns: the service cuts them, a browser's own string is not refused.
    route: str | None = Field(default=None, max_length=1000, description="The page's path")
    user_agent: str | None = Field(default=None, max_length=1000)
    viewport: str | None = Field(default=None, max_length=40, description="`<width>x<height>`")
    locale: str | None = Field(default=None, max_length=20, description="The browser's language")
    attach_logs: StrictBool = Field(
        default=False,
        description="Attach the last log lines of this browser session (redacted)",
    )


class BugReportResponse(BaseModel):
    """One of the member's own reports, as their list shows it."""

    report_id: str
    created_at: datetime
    summary: str
    status: BugReportStatusName


class BugReportFiled(BugReportResponse):
    """A report just filed, with the public issue form it may be copied to."""

    github_issue_url: str = Field(
        description=(
            "A prefilled GitHub issue: the report id, summary, version, page and error ids, "
            "never the description, the contact address or the log lines"
        )
    )
    logs_attached: bool = Field(description="Whether any log lines were attached")
