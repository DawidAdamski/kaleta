# SPDX-License-Identifier: AGPL-3.0-or-later
"""One page of the ledger as ``GET /api/v1/ledger`` serves it, and the selection total.

The server filters, pages, signs, groups and totals; a client draws what it is given.
"""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field

from kaleta.models.transaction import TransactionType, TransferDirection
from kaleta.schemas.ledger_preferences import LedgerGrouping, RowId

__all__ = [
    "LEDGER_MAX_IDS",
    "LEDGER_PAGE_SIZE_MAX",
    "LEDGER_PAGE_SIZE_MIN",
    "LEDGER_SEARCH_MAX",
    "LEDGER_UPCOMING_DAYS_MAX",
    "CurrencyNet",
    "LedgerCategory",
    "LedgerGroup",
    "LedgerMember",
    "LedgerMembersResponse",
    "LedgerNetRequest",
    "LedgerNetResponse",
    "LedgerPageResponse",
    "LedgerPlanned",
    "LedgerRow",
    "LedgerSplitLine",
    "LedgerTag",
    "QueryRowId",
]

#: The page sizes a client may ask for. The ledger offers 50 to 500; 25 is a narrow screen.
LEDGER_PAGE_SIZE_MIN = 25
LEDGER_PAGE_SIZE_MAX = 500
#: The longest search text, as ``GET /transactions/`` takes it.
LEDGER_SEARCH_MAX = 200
#: How far ahead a client may ask for planned rows. Settings offers 0, 7 and 30.
LEDGER_UPCOMING_DAYS_MAX = 366
#: The most ids in one filter or one selection.
LEDGER_MAX_IDS = 1000

#: ``RowId``'s range for an id in a query string: not strict, as a query string is text.
QueryRowId = Annotated[int, Field(ge=1, le=2**31 - 1)]


class LedgerTag(BaseModel):
    id: int
    name: str
    #: The tag's own colour and icon, or the defaults every page shows for none.
    color: str
    icon: str


class LedgerCategory(BaseModel):
    id: int
    name: str
    #: ``Parent → Child`` for a subcategory, the name alone for a root.
    label: str


class LedgerSplitLine(BaseModel):
    amount: Decimal
    category: LedgerCategory | None
    note: str


class LedgerPlanned(BaseModel):
    """What makes an upcoming row a promise and not a record."""

    #: ``planned:<plan id>:<ISO date>``, the key the plan's dialog is opened with.
    key: str
    plan_id: int
    plan_name: str
    #: Days from today to the occurrence; 0 is today.
    days_ahead: int


class LedgerRow(BaseModel):
    #: The transaction's id, or ``None`` on an upcoming planned row.
    id: int | None
    date: datetime.date
    #: Money in is positive, money out negative; a transfer leg by its direction.
    amount: Decimal
    currency: str
    type: TransactionType
    transfer_direction: TransferDirection | None
    account_id: int
    account_name: str
    #: The row's category; ``None`` on a split row (see ``splits``) and on a row without one.
    category: LedgerCategory | None
    splits: list[LedgerSplitLine]
    payee_id: int | None
    payee_name: str | None
    description: str
    notes: str | None
    has_notes: bool
    #: By name, in the Polish alphabet.
    tags: list[LedgerTag]
    #: Who added the row; ``None`` before attribution and on a planned row.
    user_id: int | None
    #: The other leg of a transfer, and whether it is a move between the family's own accounts.
    linked_transaction_id: int | None
    is_internal_transfer: bool
    #: The plan a recorded row was posted from.
    planned_transaction_id: int | None
    #: A holding purchase names this row as the money that paid for it.
    investment_contribution: bool
    #: Whether the row is part of a net: neither a transfer nor a planned row.
    counts_in_net: bool
    planned: LedgerPlanned | None


class CurrencyNet(BaseModel):
    """What rows of one currency did to the money. Nets are never added across currencies."""

    currency: str
    net: Decimal


class LedgerGroup(BaseModel):
    """A band over consecutive rows of the page: one week or one month."""

    #: ``YYYY-MM`` for a month; the week's first day (ISO) for a week.
    key: str
    start: datetime.date
    end: datetime.date
    #: The week's number as its heading says it: ISO week, or the week of the month.
    index: int | None
    #: Where the band starts in ``rows``, and how many rows it covers.
    first_row: int
    row_count: int
    #: What the band's recorded rows did to the money, transfers left out: one net per
    #: currency, by currency code; empty when no row of the band counts in a net.
    nets: list[CurrencyNet]


class LedgerPageResponse(BaseModel):
    rows: list[LedgerRow]
    groups: list[LedgerGroup]
    grouping: LedgerGrouping
    #: Recorded rows that match the filters; planned rows are not counted.
    total: int
    #: The page served, 1-based: the last one when the one asked for is past the end.
    page: int
    page_size: int
    pages: int
    upcoming_count: int
    #: The search read its most rows and may have missed older matches.
    search_truncated: bool


class LedgerNetRequest(BaseModel):
    ids: list[RowId] = Field(..., min_length=1, max_length=LEDGER_MAX_IDS)


class LedgerNetResponse(BaseModel):
    count: int
    #: What the rows did to the money, transfers left out: one net per currency, by
    #: currency code; empty when no row counts in a net.
    nets: list[CurrencyNet]


class LedgerMember(BaseModel):
    id: int
    name: str


class LedgerMembersResponse(BaseModel):
    #: In the order they joined.
    members: list[LedgerMember]
    #: More than one member: the ledger says who added each row and filters by it.
    is_household: bool
