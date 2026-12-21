# SPDX-License-Identifier: AGPL-3.0-or-later
"""Auth response schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, StrictBool

__all__ = ["BrowserSessionResponse", "DisplayPreferencesUpdate", "MfaStatusResponse"]


class MfaStatusResponse(BaseModel):
    """Whether the signed-in user has a second factor, and how healthy it is.

    Read-only on purpose: enrolling needs a QR code in front of a person, so
    ``KALETA_MODE=api`` can report the state but never change it.
    """

    enabled: bool = Field(description="True once a code has confirmed the enrolment")
    enabled_at: datetime | None = Field(
        default=None,
        description="When the second factor was confirmed, or null when it is off",
    )
    recovery_codes_remaining: int = Field(
        description="How many one-time recovery codes are still unused"
    )


class BrowserSessionResponse(BaseModel):
    """The browser session a page runs in: who it is, how to look, how to write."""

    model_config = ConfigDict(from_attributes=True)

    member_user_id: int = Field(
        description="The signed-in member's user id, unique only within the family"
    )
    username: str = Field(description="The name the member signed in with")
    family_id: int = Field(description="The family this session works in")
    language: str = Field(description="Interface language chosen in this browser, e.g. `en`")
    dark_mode: bool = Field(description="Whether this browser uses the dark theme")
    sidebar_mini: bool = Field(description="Whether the sidebar is collapsed to icons")
    payee_dedupe_max_distance: int = Field(
        description="How far apart look-alike payee names may be, 1 to 5; "
        "for `max_distance` of `GET /payees/look-alikes`"
    )
    housekeeping_duplicate_days: int = Field(
        description="How many days back to look for duplicate transactions; "
        "for `days` of `GET /housekeeping/transactions`"
    )
    locked: bool = Field(
        description="True while the data passphrase is needed; data routes then answer 423"
    )
    csrf_token: str = Field(
        description="Send as `X-Kaleta-CSRF` with every POST, PUT, PATCH and DELETE"
    )


class DisplayPreferencesUpdate(BaseModel):
    """How this browser shows Kaleta. A field left out, or null, stays as it is."""

    model_config = ConfigDict(extra="forbid")

    dark_mode: StrictBool | None = Field(default=None, description="Use the dark theme")
    sidebar_mini: StrictBool | None = Field(
        default=None, description="Collapse the sidebar to icons"
    )
