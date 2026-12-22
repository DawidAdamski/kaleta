# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the ledger page keeps for a browser, and what a new transaction starts with.

The values are the ones the ledger and Settings offer. Settings (NiceGUI) writes them
into the browser's session storage, the API reads and writes the same keys, so both
halves of the app open the ledger the same way.
"""

from __future__ import annotations

import datetime
from typing import Annotated, Final, Literal, get_args

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

__all__ = [
    "DEFAULT_LEDGER_GROUPING",
    "DEFAULT_LEDGER_PAGE_SIZE",
    "DEFAULT_UPCOMING_DAYS",
    "LEDGER_GROUPINGS",
    "LEDGER_PAGE_SIZES",
    "UPCOMING_DAYS_CHOICES",
    "LedgerGrouping",
    "LedgerPageSize",
    "LedgerPageSizeInput",
    "NewTransactionDefaultsResponse",
    "QuickEntrySave",
    "RowId",
    "UpcomingDays",
    "UpcomingDaysInput",
]

#: An id of a row in a family's schema: a positive PostgreSQL ``integer``.
RowId = Annotated[int, Field(strict=True, ge=1, le=2**31 - 1)]

#: The rows per page the ledger's selector and Settings offer.
LedgerPageSize = Literal[50, 100, 200, 500]
#: How the ledger groups its rows: not at all, by week, or by month.
LedgerGrouping = Literal["none", "week", "month"]
#: How many days ahead the ledger shows planned rows; ``0`` is off.
UpcomingDays = Literal[0, 7, 30]

LEDGER_PAGE_SIZES: Final[tuple[LedgerPageSize, ...]] = get_args(LedgerPageSize)
LEDGER_GROUPINGS: Final[tuple[LedgerGrouping, ...]] = get_args(LedgerGrouping)
UPCOMING_DAYS_CHOICES: Final[tuple[UpcomingDays, ...]] = get_args(UpcomingDays)


def _not_a_bool(value: object) -> object:
    """``false`` equals ``0`` in Python, so a literal of numbers would take it for one."""
    if isinstance(value, bool):
        raise ValueError("A number is needed, not true or false")
    return value


#: What a request may send: one of the offered numbers, and never ``true`` or ``false``.
LedgerPageSizeInput = Annotated[LedgerPageSize, BeforeValidator(_not_a_bool)]
UpcomingDaysInput = Annotated[UpcomingDays, BeforeValidator(_not_a_bool)]

DEFAULT_LEDGER_PAGE_SIZE: Final[LedgerPageSize] = 50
DEFAULT_LEDGER_GROUPING: Final[LedgerGrouping] = "none"
DEFAULT_UPCOMING_DAYS: Final[UpcomingDays] = 7


class QuickEntrySave(BaseModel):
    """The account and date of a transaction just saved, for the next one to start with."""

    model_config = ConfigDict(extra="forbid")

    account_id: RowId = Field(description="The account the transaction was saved on")
    date: datetime.date = Field(description="The date the transaction was saved with")


class NewTransactionDefaultsResponse(BaseModel):
    """Where a new transaction starts, as the add form of this browser opens."""

    account_id: int | None = Field(
        description="The account to preselect: the one of the last save while it exists, "
        "else the default account of Settings, else the first by name; "
        "null when the family has no account"
    )
    date: datetime.date = Field(
        description="The date to preselect: the one of the last save on the day it was "
        "saved, else today on the server"
    )
