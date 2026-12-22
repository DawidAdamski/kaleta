# SPDX-License-Identifier: AGPL-3.0-or-later
"""Duplicates in the family's ledger: what looks like one thing twice, and the merges."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.schemas.housekeeping import (
    DuplicateMerge,
    DuplicateTransactionGroup,
    DuplicateTransactionResponse,
    DuplicateTransactions,
    MergeResult,
    PayeeSuggestionsResponse,
    RedundantCategories,
    RedundantCategoryGroup,
)
from kaleta.schemas.payee import PayeeGroupResponse
from kaleta.schemas.payee_identity import PayeeMergeProposalResponse
from kaleta.services.dedupe_service import (
    DEFAULT_PAYEE_MAX_DISTANCE,
    DUPLICATE_TX_SCAN_DAYS,
    DUPLICATE_TX_SCAN_DAYS_MAX,
    PAYEE_MAX_DISTANCE_MAX,
    PAYEE_MAX_DISTANCE_MIN,
    DedupeService,
    TxGroup,
    TxNames,
)
from kaleta.services.payee_merge_service import PayeeMergeService

#: More than a member works through in one go, and still a small answer.
MAX_GROUPS = 100

_MERGE: dict[int | str, dict[str, Any]] = {
    404: {"description": "One of the rows no longer exists; nothing was merged"},
    409: {"description": "The rows cannot be merged; the message says why"},
    422: {"description": "keep_id in merge_ids"},
}

router = APIRouter(prefix="/housekeeping", tags=["Housekeeping"])


def _transaction_group(group: TxGroup, names: TxNames) -> DuplicateTransactionGroup:
    account, currency = names.accounts[group.account_id]
    return DuplicateTransactionGroup(
        keeper_id=group.keeper_id,
        account=account,
        currency=currency,
        balance_change=group.balance_change,
        balance_changes=group.balance_changes,
        items=[
            DuplicateTransactionResponse(
                id=item.id,
                date=item.date,
                amount=item.amount,
                description=item.description,
                payee=names.payees.get(item.payee_id) if item.payee_id else None,
                category=", ".join(names.splits.get(item.id, []))
                if item.is_split
                else names.categories.get(item.category_id or 0),
            )
            for item in group.items
        ],
    )


@router.get(
    "/transactions",
    response_model=DuplicateTransactions,
    summary="List duplicate transactions",
    description=(
        "Transactions of one account with the same amount in the same direction, a day apart at "
        "most, whose descriptions look alike. The newest groups first."
    ),
)
async def list_duplicate_transactions(
    days: int = Query(
        default=DUPLICATE_TX_SCAN_DAYS,
        ge=0,
        le=DUPLICATE_TX_SCAN_DAYS_MAX,
        description="How many days back to look; 0 means the default",
    ),
    session: AsyncSession = Depends(get_session),
) -> DuplicateTransactions:
    service = DedupeService(session)
    groups = await service.duplicate_transactions(window_days=days)
    shown = groups[:MAX_GROUPS]
    names = await service.names_of(shown)
    return DuplicateTransactions(
        total=len(groups), groups=[_transaction_group(group, names) for group in shown]
    )


@router.post(
    "/transactions/merge",
    response_model=MergeResult,
    summary="Merge duplicate transactions",
    description=(
        "Deletes `merge_ids`. The kept transaction takes over what it lacks: category or split, "
        "payee, notes, tags, the other side of a transfer, and links to plans, funds, gifts, "
        "loans and holdings. Refused when the rows are not entries of one payment (any more), "
        "or belong to two transfers."
    ),
    responses=_MERGE,
)
async def merge_transactions(
    data: DuplicateMerge,
    session: AsyncSession = Depends(get_session),
) -> MergeResult:
    deleted = await DedupeService(session).merge_transactions(
        keeper_id=data.keep_id, other_ids=data.merge_ids
    )
    return MergeResult(deleted=deleted)


@router.get(
    "/payees",
    response_model=PayeeSuggestionsResponse,
    summary="List payees worth merging",
    description=(
        "Groups of look-alike payees, and the pairs a merge scan scores as one merchant that are "
        "in none of the groups. Merge them with `POST /payees/merge`."
    ),
)
async def list_payee_suggestions(
    max_distance: int = Query(
        default=DEFAULT_PAYEE_MAX_DISTANCE,
        ge=PAYEE_MAX_DISTANCE_MIN,
        le=PAYEE_MAX_DISTANCE_MAX,
        description="How many letters two names of a group may differ by",
    ),
    session: AsyncSession = Depends(get_session),
) -> PayeeSuggestionsResponse:
    found = await PayeeMergeService(session).suggestions(payee_max_distance=max_distance)
    return PayeeSuggestionsResponse(
        total=len(found.groups) + len(found.proposals),
        groups=[PayeeGroupResponse.model_validate(g) for g in found.groups[:MAX_GROUPS]],
        proposals=[
            PayeeMergeProposalResponse.model_validate(p) for p in found.proposals[:MAX_GROUPS]
        ],
    )


@router.get(
    "/categories",
    response_model=RedundantCategories,
    summary="List redundant categories",
    description="Categories of one type whose names are the same but for case and accents.",
)
async def list_redundant_categories(
    session: AsyncSession = Depends(get_session),
) -> RedundantCategories:
    groups = await DedupeService(session).redundant_categories()
    return RedundantCategories(
        total=len(groups),
        groups=[RedundantCategoryGroup.model_validate(g) for g in groups[:MAX_GROUPS]],
    )


@router.post(
    "/categories/merge",
    response_model=MergeResult,
    summary="Merge categories",
    description=(
        "Moves everything that names one of `merge_ids` to `keep_id`, then deletes them: "
        "transactions, plans, subscriptions, funds, rules, subcategories, budgets, saved reports "
        "and yearly plans. Of several budgets for one month the kept category's stays. Refused "
        "for categories of two types, for the root of the subscriptions among `merge_ids`, for "
        "subcategories with one name, and when a third level would appear."
    ),
    responses=_MERGE,
)
async def merge_categories(
    data: DuplicateMerge,
    session: AsyncSession = Depends(get_session),
) -> MergeResult:
    deleted = await DedupeService(session).merge_categories(
        keeper_id=data.keep_id, other_ids=data.merge_ids
    )
    return MergeResult(deleted=deleted)
