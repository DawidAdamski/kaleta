# SPDX-License-Identifier: AGPL-3.0-or-later
"""Schemas for the gift grid: people (rows), occasions (columns), cells."""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from kaleta.schemas.fields import MoneyAmount, OptionalText

__all__ = [
    "GIFT_SEARCH_MAX",
    "GIFT_YEAR_MAX",
    "GIFT_YEAR_MIN",
    "GiftAmountSet",
    "GiftArchive",
    "GiftBuyable",
    "GiftBuyableList",
    "GiftCellResponse",
    "GiftCellSet",
    "GiftCopied",
    "GiftGrid",
    "GiftLaneResponse",
    "GiftLink",
    "GiftMove",
    "GiftName",
    "GiftNoteSet",
    "GiftRemoval",
    "GiftStarted",
    "GiftsSummary",
]

#: The longest person or occasion name the grid accepts.
GIFT_NAME_MAX = 100
#: The longest note a cell holds ("Other: wedding anniversary").
GIFT_NOTE_MAX = 200
#: The years a grid can be planned for, as the budgets' years.
GIFT_YEAR_MIN = 2000
GIFT_YEAR_MAX = 2100
#: The longest text the bought picker searches for.
GIFT_SEARCH_MAX = 100

#: A year of the grid.
GiftYear = Annotated[int, Field(ge=GIFT_YEAR_MIN, le=GIFT_YEAR_MAX)]


class GiftName(BaseModel):
    """A new or renamed person or occasion.

    Stripped; a blank one is the service's to refuse, at the field, in words.
    """

    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=GIFT_NAME_MAX)]


class GiftCellSet(BaseModel):
    """What one cell should hold. ``amount=None`` empties (deletes) the cell."""

    amount: Decimal | None = Field(default=None, ge=Decimal("0"), decimal_places=2)
    note: str | None = Field(default=None, max_length=GIFT_NOTE_MAX)


class GiftAmountSet(BaseModel):
    """What one cell is planned at. The cell's note stays as it is."""

    amount: MoneyAmount = Field(..., ge=Decimal("0"))


class GiftNoteSet(BaseModel):
    """A cell's note; blank removes it. The amount stays as it is."""

    note: OptionalText = Field(default=None, max_length=GIFT_NOTE_MAX)


class GiftLink(BaseModel):
    """The expense that paid for a gift."""

    transaction_id: int = Field(..., ge=1, le=2_147_483_647)


class GiftMove(BaseModel):
    """One place back (up, left) or forward (down, right)."""

    step: Literal[-1, 1]


class GiftArchive(BaseModel):
    """The year a removal starts from: the one its question named (``GiftRemoval``)."""

    from_year: GiftYear


class GiftRemoval(BaseModel):
    """What removing a person or occasion takes off the plan, before it is confirmed."""

    from_year: int
    #: The not-bought amounts of ``from_year`` and later that the removal deletes.
    total: Decimal
    #: Whether that is more than nothing, so the question says what it takes off.
    takes_off: bool


class GiftCopied(BaseModel):
    from_year: int
    copied: int


class GiftStarted(BaseModel):
    """Whether the default occasions were created just now."""

    created: bool


class GiftBuyable(BaseModel):
    """An expense not linked to any gift yet, as the bought picker lists it."""

    id: int
    date: datetime.date
    description: str
    amount: Decimal


class GiftBuyableList(BaseModel):
    """The newest matches, at most ``limit``; ``more`` when older ones were left out."""

    items: list[GiftBuyable]
    more: bool


class GiftLaneResponse(BaseModel):
    """A person (a row) or an occasion (a column) of the grid."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    position: int
    archived: bool


class GiftCellResponse(BaseModel):
    id: int
    person_id: int
    occasion_id: int
    amount: Decimal
    note: str | None = None
    #: Bought once a ledger expense is linked to the cell (``KAL-GFT-003``).
    bought: bool = False
    #: The sum of the linked expenses; ``None`` until bought.
    actual_cost: Decimal | None = None


class GiftGrid(BaseModel):
    """One year of the grid, with every total the page shows."""

    year: int
    people: list[GiftLaneResponse]
    occasions: list[GiftLaneResponse]
    cells: list[GiftCellResponse]
    #: Per person id, the sum of that row's cells.
    row_totals: dict[int, Decimal]
    #: Per occasion id, the sum of that column's cells.
    column_totals: dict[int, Decimal]
    total: Decimal
    #: Whether ``year - 1`` has cells to copy (offered only for an empty year).
    previous_year_has_cells: bool
    #: The year a copy would come from, when the page offers one: this year is empty
    #: and the one before has cells.
    copy_from_year: int | None = None
    #: The years the switcher moves to; ``None`` past the years a grid can have.
    previous_year: int | None = None
    next_year: int | None = None
    #: Whether the family ever had an occasion, even one removed since. ``False``: the
    #: page starts the grid with the default occasions (``POST /gifts/occasions/defaults``).
    started: bool = True


class GiftsSummary(BaseModel):
    """What the irregular fund reads: one year's gift total."""

    year: int
    yearly_total: Decimal
