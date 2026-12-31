# SPDX-License-Identifier: AGPL-3.0-or-later
"""Request and response bodies of ``/api/v1/transfer-pairs``."""

from __future__ import annotations

import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from kaleta.schemas.transaction import TransactionResponse


class TransferPairLeg(BaseModel):
    """One side of a suggested transfer, as much as a client needs to decide."""

    id: int
    account_id: int
    account_name: str
    date: datetime.date
    amount: Decimal
    description: str


class TransferPairSuggestionResponse(BaseModel):
    """Two unlinked rows that look like one transfer between own accounts."""

    outgoing: TransferPairLeg
    incoming: TransferPairLeg
    amount: Decimal
    currency: str


#: The largest amount tolerance Settings offers.
MAX_TRANSFER_AMOUNT_TOLERANCE = Decimal("100")


class TransferPairRequest(BaseModel):
    """The two rows of a pair, in either order: their types say which leg is which."""

    transaction_ids: list[int] = Field(min_length=2, max_length=2)
    amount_tolerance: Decimal | None = Field(
        default=None,
        ge=0,
        le=MAX_TRANSFER_AMOUNT_TOLERANCE,
        description="How far the legs' amounts may differ, as when the pair was suggested; "
        "the default 0.01 when left out. Dismissing ignores it.",
    )


class TransferPairAcceptAll(BaseModel):
    """Accept every pair the suggestions would show for this window."""

    date_from: datetime.date
    date_to: datetime.date
    max_days_apart: int = Field(ge=0, le=30, description="Most days between the legs")
    amount_tolerance: Decimal = Field(
        ge=0,
        le=MAX_TRANSFER_AMOUNT_TOLERANCE,
        description="Largest amount difference",
    )


class TransferPairAcceptAllResponse(BaseModel):
    linked_count: int = Field(description="How many pairs became one transfer each")


class TransferPairResponse(BaseModel):
    """Both legs of a transfer after it was paired."""

    outgoing: TransactionResponse
    incoming: TransactionResponse
