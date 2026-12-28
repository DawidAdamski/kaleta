# SPDX-License-Identifier: AGPL-3.0-or-later
"""The financial wizard's hub: setup, the one suggestion, and what needs attention.

Texts travel as i18n keys with their parameters, as ``ActionItem`` and
``MentorSuggestion`` carry them: the services never translate.
"""

from __future__ import annotations

import enum
from typing import Literal

from pydantic import BaseModel, Field

from kaleta.schemas.wizard_actions import ActionKind, ActionSection, ActionSeverity

__all__ = [
    "AttentionEntry",
    "AttentionRow",
    "AttentionSection",
    "MentorKey",
    "MentorSuggestionResponse",
    "SetupSectionUpdate",
    "SetupStatus",
    "SetupStepStatus",
    "WizardHubResponse",
]

SetupStepKey = Literal["institution", "account", "categories", "import"]


class MentorKey(enum.StrEnum):
    """The suggestions ``WizardMentorService`` can make, by the key a dismissal keeps."""

    UNCATEGORISED = "uncategorised"
    NO_BUDGET = "no_budget"
    NO_PLANNED = "no_planned"
    MISSING_LOGOS = "missing_logos"


class SetupStepStatus(BaseModel):
    key: SetupStepKey
    done: bool


class SetupStatus(BaseModel):
    """The four things that must exist before the ledger adds up, and how many there are."""

    institutions: int
    accounts: int
    expense_categories: int
    income_categories: int
    transactions: int
    steps: list[SetupStepStatus]
    all_done: bool


class MentorSuggestionResponse(BaseModel):
    key: str
    icon: str
    title_key: str
    body_key: str
    cta_key: str
    cta_url: str
    params: dict[str, str | int] = Field(default_factory=dict)


class AttentionEntry(BaseModel):
    """One item of a row that stands for several of one kind."""

    title_key: str
    params: dict[str, str | int] = Field(default_factory=dict)
    href: str


class AttentionRow(BaseModel):
    """One thing that needs attention, or several of one kind collapsed into one row.

    A collapsed row has ``entries``; its ``count`` is their number and its texts
    are the group's own (``wizard.attention_group_<kind>_title``).
    """

    kind: ActionKind
    severity: ActionSeverity
    title_key: str
    body_key: str
    href: str
    params: dict[str, str | int] = Field(default_factory=dict)
    entries: list[AttentionEntry] = Field(default_factory=list)


class AttentionSection(BaseModel):
    section: ActionSection
    rows: list[AttentionRow]


class WizardHubResponse(BaseModel):
    setup: SetupStatus
    setup_open: bool = Field(
        description="Whether the Setup section opens: the member's choice in this browser, "
        "else open until all four steps are done."
    )
    suggestion: MentorSuggestionResponse | None = Field(
        description="The first suggestion not dismissed in this browser, once setup is done."
    )
    waiting: int = Field(description="Suggestions not dismissed, once setup is done; else 0.")
    in_household: bool
    attention: list[AttentionSection] = Field(
        description="What every wizard section needs, most urgent section first, without "
        "dismissed suggestions and without the one in `suggestion`."
    )


class SetupSectionUpdate(BaseModel):
    open: bool
