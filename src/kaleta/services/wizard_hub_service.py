# SPDX-License-Identifier: AGPL-3.0-or-later
"""The financial wizard's hub: how far setup is, the suggestion, what needs attention.

What this browser dismissed and whether it opened the Setup section come from the
caller (``kaleta.auth.wizard_preferences``): the services layer has no session
storage.
"""

from __future__ import annotations

import builtins
import datetime
from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.models.account import Account
from kaleta.models.category import Category, CategoryType
from kaleta.models.institution import Institution
from kaleta.schemas.wizard_actions import ActionItem, ActionKind
from kaleta.schemas.wizard_hub import (
    AttentionEntry,
    AttentionRow,
    AttentionSection,
    MentorKey,
    MentorSuggestionResponse,
    SetupStatus,
    SetupStepStatus,
    WizardHubResponse,
)
from kaleta.services.member_name_service import MemberNameService
from kaleta.services.transaction_service import TransactionService
from kaleta.services.wizard_action_service import WizardActionService
from kaleta.services.wizard_mentor_service import MentorSuggestion, WizardMentorService

__all__ = ["WizardHubService"]


class WizardHubService:
    """Everything the hub shows, in one answer."""

    #: This many items of one kind collapse into one row with a count.
    COLLAPSE_AT = 3

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def hub(
        self,
        *,
        dismissed: Iterable[str] = (),
        setup_open: bool | None = None,
        today: datetime.date | None = None,
    ) -> WizardHubResponse:
        hidden = frozenset(dismissed)
        setup = await self.setup_status()
        suggestions = await WizardMentorService(self.session).suggestions()
        waiting = [s for s in suggestions if s.key not in hidden] if setup.all_done else []
        shown = waiting[0] if waiting else None
        items = await WizardActionService(self.session).get_action_items(today=today)
        names = await MemberNameService(self.session).names()
        return WizardHubResponse(
            setup=setup,
            setup_open=setup_open if setup_open is not None else not setup.all_done,
            suggestion=_suggestion(shown) if shown is not None else None,
            waiting=len(waiting),
            in_household=MemberNameService.is_household(names),
            attention=self.attention(
                items, hidden=hidden | ({shown.key} if shown is not None else set())
            ),
        )

    async def setup_status(self) -> SetupStatus:
        """At least one institution, one account, one transaction, and categories of both kinds."""
        count = self.session.execute
        institutions: int = (await count(select(func.count(Institution.id)))).scalar_one()
        accounts: int = (await count(select(func.count(Account.id)))).scalar_one()
        of_type = select(func.count(Category.id)).where
        expense: int = (await count(of_type(Category.type == CategoryType.EXPENSE))).scalar_one()
        income: int = (await count(of_type(Category.type == CategoryType.INCOME))).scalar_one()
        transactions = await TransactionService(self.session).count()
        steps = [
            SetupStepStatus(key="institution", done=institutions > 0),
            SetupStepStatus(key="account", done=accounts > 0),
            SetupStepStatus(key="categories", done=expense > 0 and income > 0),
            SetupStepStatus(key="import", done=transactions > 0),
        ]
        return SetupStatus(
            institutions=institutions,
            accounts=accounts,
            expense_categories=expense,
            income_categories=income,
            transactions=transactions,
            steps=steps,
            all_done=all(step.done for step in steps),
        )

    @classmethod
    def attention(
        cls, items: builtins.list[ActionItem], *, hidden: frozenset[str] | set[str] = frozenset()
    ) -> builtins.list[AttentionSection]:
        """The items by section, the most urgent section first; many of one kind in one row.

        ``items`` come ranked (``WizardActionService``): a section stands where its
        first item stood, and a collapsed row where the first item of its kind did.
        Suggestions whose key is in ``hidden`` are left out.
        """
        visible = [i for i in items if i.dismiss_key is None or i.dismiss_key not in hidden]
        by_section: dict[str, builtins.list[ActionItem]] = {}
        for item in visible:
            by_section.setdefault(item.section, []).append(item)

        sections: builtins.list[AttentionSection] = []
        for section_items in by_section.values():
            per_kind: dict[ActionKind, builtins.list[ActionItem]] = {}
            for item in section_items:
                per_kind.setdefault(item.kind, []).append(item)
            rows: builtins.list[AttentionRow] = []
            for item in section_items:
                same = per_kind[item.kind]
                collapses = item.kind != ActionKind.MENTOR_HINT and len(same) >= cls.COLLAPSE_AT
                if not collapses:
                    rows.append(_row(item))
                elif item is same[0]:
                    rows.append(_group(same))
            sections.append(AttentionSection(section=section_items[0].section, rows=rows))
        return sections


def _params(item: ActionItem) -> dict[str, str | int]:
    params = dict(item.params)
    if item.count is not None:
        params["count"] = item.count
    return params


def _row(item: ActionItem) -> AttentionRow:
    return AttentionRow(
        kind=item.kind,
        severity=item.severity,
        title_key=item.title_key,
        body_key=item.body_key,
        href=item.href,
        params=_params(item),
        entries=[],
    )


def _group(items: builtins.list[ActionItem]) -> AttentionRow:
    first = items[0]
    return AttentionRow(
        kind=first.kind,
        # The loudest of them: overdue and due-soon loans are kinds of their own.
        severity=first.severity,
        title_key=f"wizard.attention_group_{first.kind.value}_title",
        body_key=f"wizard.attention_group_{first.kind.value}_body",
        # The page of the kind, not of one of its rows.
        href=first.href.split("?", 1)[0],
        params={"count": len(items)},
        entries=[
            AttentionEntry(title_key=i.title_key, params=_params(i), href=i.href) for i in items
        ],
    )


def _suggestion(suggestion: MentorSuggestion) -> MentorSuggestionResponse:
    return MentorSuggestionResponse(
        key=MentorKey(suggestion.key),
        icon=suggestion.icon,
        title_key=suggestion.title_key,
        body_key=suggestion.body_key,
        cta_key=suggestion.cta_key,
        cta_url=suggestion.cta_url,
        params={k: v if isinstance(v, str | int) else str(v) for k, v in suggestion.params.items()},
    )
