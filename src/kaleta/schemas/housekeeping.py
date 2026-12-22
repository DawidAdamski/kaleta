# SPDX-License-Identifier: AGPL-3.0-or-later
"""Duplicates the Housekeeping page finds, and the request that merges them."""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from kaleta.schemas.payee import PayeeGroupResponse
from kaleta.schemas.payee_identity import PayeeMergeProposalResponse

#: An id the database can hold; a larger one would fail there instead of here.
_RowId = Annotated[int, Field(ge=1, le=2**31 - 1)]


class DuplicateMerge(BaseModel):
    keep_id: _RowId = Field(description="The row to keep")
    merge_ids: list[_RowId] = Field(
        min_length=1, max_length=1000, description="The rows to merge into it and delete"
    )


class MergeResult(BaseModel):
    deleted: int = Field(description="How many rows are gone")


class DuplicateTransactionResponse(BaseModel):
    id: int
    date: datetime.date
    amount: Decimal = Field(description="Money in is positive, money out negative")
    description: str
    payee: str | None
    category: str | None = Field(
        description="The name, with the parent's before it; of a split, those of its lines"
    )


class DuplicateTransactionGroup(BaseModel):
    """Entries of what looks like one payment, the oldest first."""

    keeper_id: int = Field(description="The entry a merge would best keep: the oldest")
    account: str
    currency: str
    balance_change: Decimal = Field(
        description="How much the account's balance changes when all but one are deleted"
    )
    balance_changes: list[Decimal] = Field(
        description="How much it changes when one entry is deleted, when two are, and so on"
    )
    items: list[DuplicateTransactionResponse]


class DuplicateTransactions(BaseModel):
    total: int = Field(description="How many groups there are; `groups` has the first 100")
    groups: list[DuplicateTransactionGroup]


class RedundantCategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    label: str = Field(description='The name, with the parent\'s before it: "Fuel → Toyota"')
    transaction_count: int


class RedundantCategoryGroup(BaseModel):
    """Categories of one type with the same name."""

    model_config = ConfigDict(from_attributes=True)

    keeper_id: int = Field(
        description="The category a merge would best keep: the most used one that can be kept"
    )
    shared_budget_months: int = Field(
        description="Months in which more than one of them has a budget. A merge leaves one."
    )
    items: list[RedundantCategoryResponse]


class RedundantCategories(BaseModel):
    total: int = Field(description="How many groups there are; `groups` has the first 100")
    groups: list[RedundantCategoryGroup]


class PayeeSuggestionsResponse(BaseModel):
    """Payees that look alike, and pairs that are likely one merchant."""

    total: int = Field(
        description="How many groups and proposals there are; at most 100 of each are given"
    )
    groups: list[PayeeGroupResponse]
    proposals: list[PayeeMergeProposalResponse] = Field(
        description="Best first, without the pairs that are in one of the groups"
    )
