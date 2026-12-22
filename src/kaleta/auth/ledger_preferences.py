# SPDX-License-Identifier: AGPL-3.0-or-later
"""The ledger's preferences as this browser's session storage keeps them.

The keys are the ones Settings (NiceGUI) has always written, so a value a member set
before the API existed reads the same through both halves of the app. What a value
means is ``kaleta.services.ledger_preferences``.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass

from nicegui import app

from kaleta.core.weeks import WeekStartMode, coerce_mode
from kaleta.schemas.ledger_preferences import LedgerGrouping, LedgerPageSize, UpcomingDays
from kaleta.services.ledger_preferences import LedgerPreferences, QuickEntryContext

__all__ = ["LedgerPreferenceStore", "StoredLedgerPreferences"]

PAGE_SIZE_KEY = "transactions_page_size"
GROUPING_KEY = "transactions_grouping"
UPCOMING_DAYS_KEY = "transactions_upcoming_days"
WEEK_START_KEY = "week_start_mode"
DEFAULT_ACCOUNT_KEY = "default_account_id"
QUICK_ENTRY_KEY = "quick_entry_context"


@dataclass(frozen=True)
class StoredLedgerPreferences:
    """How this browser opens the ledger and the add form."""

    transactions_page_size: LedgerPageSize
    transactions_grouping: LedgerGrouping
    transactions_upcoming_days: UpcomingDays
    week_start_mode: WeekStartMode
    default_account_id: int | None


class LedgerPreferenceStore:
    """Reads and writes the ledger's keys of ``app.storage.user``."""

    @staticmethod
    def read() -> StoredLedgerPreferences:
        stored = app.storage.user
        return StoredLedgerPreferences(
            transactions_page_size=LedgerPreferences.page_size(stored.get(PAGE_SIZE_KEY)),
            transactions_grouping=LedgerPreferences.grouping(stored.get(GROUPING_KEY)),
            transactions_upcoming_days=LedgerPreferences.upcoming_days(
                stored.get(UPCOMING_DAYS_KEY)
            ),
            week_start_mode=coerce_mode(stored.get(WEEK_START_KEY)),
            default_account_id=LedgerPreferences.account_id(stored.get(DEFAULT_ACCOUNT_KEY)),
        )

    @staticmethod
    def save(
        *,
        transactions_page_size: LedgerPageSize | None = None,
        transactions_grouping: LedgerGrouping | None = None,
        transactions_upcoming_days: UpcomingDays | None = None,
        week_start_mode: WeekStartMode | None = None,
        default_account_id: int | None = None,
        clear_default_account: bool = False,
    ) -> None:
        """Keep what is given; ``None`` leaves a preference as it is.

        ``clear_default_account`` forgets the default account, as Settings' "none" does.
        """
        given: dict[str, object] = {
            PAGE_SIZE_KEY: transactions_page_size,
            GROUPING_KEY: transactions_grouping,
            UPCOMING_DAYS_KEY: transactions_upcoming_days,
            WEEK_START_KEY: str(week_start_mode) if week_start_mode is not None else None,
            DEFAULT_ACCOUNT_KEY: default_account_id,
        }
        app.storage.user.update({key: value for key, value in given.items() if value is not None})
        if clear_default_account:
            app.storage.user.pop(DEFAULT_ACCOUNT_KEY, None)

    @staticmethod
    def quick_entry() -> QuickEntryContext:
        return QuickEntryContext.from_raw(app.storage.user.get(QUICK_ENTRY_KEY))

    @staticmethod
    def remember_quick_entry(account_id: int, date: datetime.date) -> None:
        """Keep the account and date of a save, stamped with today's date."""
        context = QuickEntryContext(
            account_id=account_id, date=date, saved_on=datetime.date.today()
        )
        app.storage.user[QUICK_ENTRY_KEY] = context.to_raw()
