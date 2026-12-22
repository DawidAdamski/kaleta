# SPDX-License-Identifier: AGPL-3.0-or-later
"""The rules behind the ledger's stored preferences and the add form's starting values.

Both the NiceGUI page and the API read here, so a browser opens the ledger and the
add form the same way whichever half draws them.

Stored values come from session storage: a JSON blob an older build may have written
or a person may have edited. Reading one never fails; a value that is not on offer
reads as the default, as the NiceGUI getters always did.

The add form preselects the account and date of the last save, so a run of receipts
does not have to re-pick them. The date is only carried over on the calendar day it
was saved: a context left over from yesterday falls back to today, because an entry
session rarely spans midnight and a stale date is an easy mistake to miss.
"""

from __future__ import annotations

import datetime
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import NotFoundError
from kaleta.models.account import Account
from kaleta.schemas.ledger_preferences import (
    DEFAULT_LEDGER_GROUPING,
    DEFAULT_LEDGER_PAGE_SIZE,
    DEFAULT_UPCOMING_DAYS,
    LEDGER_GROUPINGS,
    LEDGER_PAGE_SIZES,
    UPCOMING_DAYS_CHOICES,
    LedgerGrouping,
    LedgerPageSize,
    NewTransactionDefaultsResponse,
    UpcomingDays,
)
from kaleta.services.account_service import AccountService

__all__ = [
    "LedgerPreferences",
    "NewTransactionDefaultsService",
    "QuickEntryContext",
]


class LedgerPreferences:
    """What a stored value means, with the default for anything not on offer."""

    @staticmethod
    def page_size(raw: object) -> LedgerPageSize:
        value = _parse_int(raw)
        for size in LEDGER_PAGE_SIZES:
            if value == size:
                return size
        return DEFAULT_LEDGER_PAGE_SIZE

    @staticmethod
    def grouping(raw: object) -> LedgerGrouping:
        for grouping in LEDGER_GROUPINGS:
            if raw == grouping:
                return grouping
        return DEFAULT_LEDGER_GROUPING

    @staticmethod
    def upcoming_days(raw: object) -> UpcomingDays:
        value = _parse_int(raw)
        for days in UPCOMING_DAYS_CHOICES:
            if value == days:
                return days
        return DEFAULT_UPCOMING_DAYS

    @staticmethod
    def account_id(raw: object) -> int | None:
        """The default account Settings stored, or ``None``; the id may name a deleted one."""
        value = _parse_int(raw)
        return value if value is not None and value > 0 else None


@dataclass(frozen=True)
class QuickEntryContext:
    """The account and date of the last save, and the day it happened."""

    account_id: int | None
    date: datetime.date | None
    saved_on: datetime.date | None

    def date_for(self, today: datetime.date) -> datetime.date:
        """The date to preselect: the remembered one on the day it was saved, else today."""
        if self.date is not None and self.saved_on == today:
            return self.date
        return today

    def account_for(self, account_ids: Sequence[int], preferred_id: int | None) -> int | None:
        """The account to preselect, from ``account_ids`` in the order the form lists them.

        The remembered one while it still exists, else the preferred (Settings' default
        account) while it exists, else the first; ``None`` when there is no account.
        """
        if self.account_id is not None and self.account_id in account_ids:
            return self.account_id
        if preferred_id is not None and preferred_id in account_ids:
            return preferred_id
        return account_ids[0] if account_ids else None

    @classmethod
    def from_raw(cls, raw: Any) -> QuickEntryContext:
        """Parse the stored dict, treating anything malformed as "nothing remembered"."""
        if not isinstance(raw, dict):
            return cls(account_id=None, date=None, saved_on=None)
        return cls(
            account_id=_parse_int(raw.get("account_id")),
            date=_parse_date(raw.get("date")),
            saved_on=_parse_date(raw.get("saved_on")),
        )

    def to_raw(self) -> dict[str, Any]:
        return {
            "account_id": self.account_id,
            "date": self.date.isoformat() if self.date else None,
            "saved_on": self.saved_on.isoformat() if self.saved_on else None,
        }


class NewTransactionDefaultsService:
    """The rules of the add form that need the family's accounts."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def resolve(
        self,
        context: QuickEntryContext,
        *,
        preferred_id: int | None,
        today: datetime.date,
    ) -> NewTransactionDefaultsResponse:
        """The account and date a new transaction starts with (``QuickEntryContext``)."""
        accounts = await AccountService(self.session).list()
        return NewTransactionDefaultsResponse(
            account_id=context.account_for([account.id for account in accounts], preferred_id),
            date=context.date_for(today),
        )

    async def require_account(self, account_id: int, *, field: str) -> None:
        """Refuse an account id the family does not have. Reads no encrypted column."""
        found = await self.session.scalar(select(Account.id).where(Account.id == account_id))
        if found is None:
            raise NotFoundError(
                f"Account {account_id} not found.",
                message_key="errors.transaction.account_not_found",
                params={"account_id": account_id},
                field=field,
            )


def _parse_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


def _parse_date(value: object) -> datetime.date | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.date.fromisoformat(value)
    except ValueError:
        return None
