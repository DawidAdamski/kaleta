# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a signed-in member may know about the install: the About tab's facts.

The debug report exists only while ``KALETA_DEBUG`` is on. It names the
configuration in force, so on a shared instance it is not a page to leave open
to whoever signs in; its masking is ``kaleta.debug_info``'s, done here on the
server, so a secret never reaches a browser.
"""

from __future__ import annotations

from kaleta.config import settings
from kaleta.debug_info import build_sections, sections_as_markdown
from kaleta.exceptions import KaletaError, NotFoundError
from kaleta.observability import app_version
from kaleta.schemas.instance import (
    DebugReportResponse,
    DebugRow,
    DebugSectionResponse,
    InstanceInfoResponse,
    LanguageOption,
)
from kaleta.services.bug_report_service import bug_reports_enabled
from kaleta.services.event_service import instance_events_enabled

__all__ = ["InstanceInfoService"]


class InstanceInfoService:
    """The instance's version, mode and switches, and the debug report."""

    @staticmethod
    def info(*, languages: dict[str, str]) -> InstanceInfoResponse:
        """``languages`` maps a locale code to its own name (``kaleta.i18n``)."""
        return InstanceInfoResponse(
            version=app_version(),
            mode=settings.mode,
            debug=settings.debug,
            encryption_enabled=settings.encryption_enabled,
            languages=[LanguageOption(code=code, name=name) for code, name in languages.items()],
            bug_reports_enabled=bug_reports_enabled(),
            events_enabled=instance_events_enabled(),
        )

    @staticmethod
    def debug_report(
        *, storage_keys: dict[str, str], feature_flags: dict[str, str]
    ) -> DebugReportResponse:
        """The whole report, or 404 while ``KALETA_DEBUG`` is off.

        ``storage_keys`` maps a session key to the type of its value, never the
        value; ``feature_flags`` holds only the values the member chose.
        """
        if not settings.debug:
            raise NotFoundError("Not found")
        sections = build_sections(storage_keys=storage_keys, feature_flags=feature_flags)
        return DebugReportResponse(
            sections=[
                DebugSectionResponse(
                    title=section.title,
                    rows=[DebugRow(key=key, value=value) for key, value in section.rows],
                    lines=list(section.lines),
                    empty_note=section.empty_note,
                )
                for section in sections
            ],
            markdown=sections_as_markdown(sections),
        )

    @staticmethod
    def raise_test_error() -> None:
        """Fail on purpose, while ``KALETA_DEBUG`` is on, so the report flow can be seen.

        A plain ``KaletaError`` answers 500 and is captured as an event like any
        unexpected failure; that is the point.
        """
        if not settings.debug:
            raise NotFoundError("Not found")
        raise KaletaError(
            "Test error raised from Settings → Privacy & diagnostics.",
            code="test_error",
            message_key="settings.test_error_message",
        )
