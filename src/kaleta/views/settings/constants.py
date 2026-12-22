# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings page default values for user storage keys."""

from __future__ import annotations

from kaleta.core.weeks import DEFAULT_WEEK_START_MODE as _DEFAULT_WEEK_START_MODE
from kaleta.schemas.ledger_preferences import (
    DEFAULT_LEDGER_GROUPING,
    DEFAULT_LEDGER_PAGE_SIZE,
    DEFAULT_UPCOMING_DAYS,
    LEDGER_GROUPINGS,
    LEDGER_PAGE_SIZES,
    UPCOMING_DAYS_CHOICES,
)
from kaleta.services.dedupe_service import DEFAULT_PAYEE_MAX_DISTANCE
from kaleta.services.transaction_service import (
    DEFAULT_TRANSFER_AMOUNT_TOLERANCE,
    DEFAULT_TRANSFER_PAIRING_DAYS,
)

DEFAULT_DATE_FORMAT = "iso"
DEFAULT_WEEK_START = "monday"
#: Which of ``kaleta.core.weeks.WeekStartMode`` a fresh install buckets by.
DEFAULT_WEEK_START_MODE = str(_DEFAULT_WEEK_START_MODE)
DEFAULT_SUBSCRIPTIONS_DETECTOR_DAYS = 730
DEFAULT_HOUSEKEEPING_DUPLICATE_DAYS = 365
DEFAULT_PAYMENT_CALENDAR_OVERDUE_DAYS = 30
DEFAULT_AUTO_POST_DUE_ON_STARTUP = False
DEFAULT_NUMBER_FORMAT = "eu"
DEFAULT_BUDGET_MONTH_START_DAY = 1
DEFAULT_PAYEE_DEDUPE_MAX_DISTANCE = DEFAULT_PAYEE_MAX_DISTANCE
#: Auto-merging payees is opt-in: users turn it on once they trust the proposals.
DEFAULT_PAYEE_AUTOMERGE_ENABLED = False
DEFAULT_IMPORT_SKIP_DUPLICATES = True
DEFAULT_EVENTS_ENABLED = True
DEFAULT_EVENT_RETENTION_DAYS = 7
#: The ledger's preferences are defined in ``kaleta.schemas.ledger_preferences``,
#: which the API reads too; these names are what the Settings page has used.
DEFAULT_TRANSACTIONS_UPCOMING_DAYS = DEFAULT_UPCOMING_DAYS
#: The only windows the ledger offers for upcoming planned rows. ``0`` is off.
TRANSACTIONS_UPCOMING_DAYS_CHOICES = UPCOMING_DAYS_CHOICES
#: How many rows the ledger shows per page by default.
DEFAULT_TRANSACTIONS_PAGE_SIZE = DEFAULT_LEDGER_PAGE_SIZE
#: The page sizes the ledger offers. Kept in step with the in-page selector's
#: ``PAGE_SIZES`` (a unit test asserts they match).
TRANSACTIONS_PAGE_SIZE_CHOICES = LEDGER_PAGE_SIZES
#: How the ledger groups rows by default; the ledger's own toggle can override.
DEFAULT_TRANSACTIONS_GROUPING = DEFAULT_LEDGER_GROUPING
#: The groupings the ledger offers, matching the ledger toggle's options.
TRANSACTIONS_GROUPING_CHOICES = LEDGER_GROUPINGS

__all__ = [
    "DEFAULT_AUTO_POST_DUE_ON_STARTUP",
    "DEFAULT_BUDGET_MONTH_START_DAY",
    "DEFAULT_DATE_FORMAT",
    "DEFAULT_EVENTS_ENABLED",
    "DEFAULT_EVENT_RETENTION_DAYS",
    "DEFAULT_HOUSEKEEPING_DUPLICATE_DAYS",
    "DEFAULT_IMPORT_SKIP_DUPLICATES",
    "DEFAULT_NUMBER_FORMAT",
    "DEFAULT_PAYEE_AUTOMERGE_ENABLED",
    "DEFAULT_PAYEE_DEDUPE_MAX_DISTANCE",
    "DEFAULT_PAYMENT_CALENDAR_OVERDUE_DAYS",
    "DEFAULT_SUBSCRIPTIONS_DETECTOR_DAYS",
    "DEFAULT_TRANSACTIONS_GROUPING",
    "DEFAULT_TRANSACTIONS_PAGE_SIZE",
    "DEFAULT_TRANSACTIONS_UPCOMING_DAYS",
    "DEFAULT_TRANSFER_AMOUNT_TOLERANCE",
    "DEFAULT_TRANSFER_PAIRING_DAYS",
    "DEFAULT_WEEK_START",
    "DEFAULT_WEEK_START_MODE",
    "TRANSACTIONS_GROUPING_CHOICES",
    "TRANSACTIONS_PAGE_SIZE_CHOICES",
    "TRANSACTIONS_UPCOMING_DAYS_CHOICES",
]
