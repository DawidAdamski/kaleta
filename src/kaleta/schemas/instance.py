# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the About and Privacy tabs say about the instance."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool

__all__ = [
    "DebugReportResponse",
    "DebugRow",
    "DebugSectionResponse",
    "InstanceInfoResponse",
    "LanguageOption",
    "PrivacyPreferences",
    "PrivacyPreferencesUpdate",
]


class LanguageOption(BaseModel):
    code: str = Field(description="The locale file's name, e.g. `pl`")
    name: str = Field(description="The language's own name for itself")


class InstanceInfoResponse(BaseModel):
    """The facts a member may know about the install they use."""

    version: str
    mode: Literal["web", "api"]
    debug: bool = Field(description="Whether `GET /instance/debug` answers")
    encryption_enabled: bool = Field(
        description="Whether the family's data is encrypted with the members' passphrases"
    )
    languages: list[LanguageOption]
    bug_reports_enabled: bool = Field(description="Whether `POST /bug-reports` takes reports")
    events_enabled: bool = Field(
        description="Whether the instance records anonymous error events at all"
    )


class DebugRow(BaseModel):
    key: str
    value: str


class DebugSectionResponse(BaseModel):
    """One titled block: `key: value` rows, or free-form lines, or neither."""

    title: str
    rows: list[DebugRow]
    lines: list[str]
    empty_note: str


class DebugReportResponse(BaseModel):
    """Everything an issue needs, secrets masked on the server."""

    sections: list[DebugSectionResponse]
    markdown: str = Field(description="The same report, ready to paste into a GitHub issue")


class PrivacyPreferences(BaseModel):
    """The member's choices on the Privacy tab, kept with this browser's session."""

    events_enabled: bool = Field(
        description="Record anonymous error events of this member's requests"
    )
    session_ref: str | None = Field(
        description=(
            "This browser session's name in logs, error events and problem reports: "
            "derived from the session, not the session's own id"
        )
    )


class PrivacyPreferencesUpdate(BaseModel):
    """A change of the member's privacy choices."""

    model_config = ConfigDict(extra="forbid")

    events_enabled: StrictBool = Field(
        description="Record anonymous error events of this member's requests"
    )
