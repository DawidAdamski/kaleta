# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import PagedResponse, PaginationParams, get_session
from kaleta.exceptions import NotFoundError
from kaleta.models.transaction import TransactionType
from kaleta.schemas.ledger import LEDGER_MAX_IDS, QueryRowId
from kaleta.schemas.transaction import (
    SplitBalance,
    SplitBalanceRequest,
    TransactionBulkCategory,
    TransactionBulkCategoryResponse,
    TransactionBulkCreate,
    TransactionBulkCreateResponse,
    TransactionBulkDelete,
    TransactionBulkDeleteResponse,
    TransactionCreate,
    TransactionResponse,
    TransactionUpdate,
    TransactionUpdateResponse,
    TransferCreate,
    TransferQuote,
)
from kaleta.schemas.transfer_pair import TransferPairResponse
from kaleta.services.transaction_service import TransactionService

_404: dict[int | str, dict[str, Any]] = {404: {"description": "Transaction not found"}}
_413: dict[int | str, dict[str, Any]] = {
    413: {"description": "More rows or ids than KALETA_API_BULK_MAX_ITEMS (default 1000)"}
}

router = APIRouter(prefix="/transactions", tags=["Transactions"])


def _gone() -> NotFoundError:
    """The row is not there: deleted, or another family's."""
    return NotFoundError("Transaction not found", message_key="errors.transaction.not_found")


@router.get(
    "/",
    response_model=PagedResponse[TransactionResponse],
    summary="List transactions (paginated)",
    description=(
        "Returns a paginated list of transactions. All filters are optional and combinable. "
        "`account_ids` and `category_ids` accept multiple values. "
        "`type` accepts multiple values: `income`, `expense`, `transfer`. "
        "`search` performs a case-insensitive substring match on the description field. "
        "`tag_ids` keeps rows with any of the tags, `user_ids` the rows those members added. "
        "The ledger screen uses `GET /api/v1/ledger`, which pages, signs and groups."
    ),
)
async def list_transactions(
    account_ids: list[int] = Query(default=[], description="Filter by account IDs"),
    category_ids: list[int] = Query(default=[], description="Filter by category IDs"),
    date_from: datetime.date | None = Query(None, description="Start date (inclusive)"),
    date_to: datetime.date | None = Query(None, description="End date (inclusive)"),
    tx_types: list[TransactionType] = Query(
        default=[], alias="type", description="Filter by transaction types"
    ),
    search: str | None = Query(None, max_length=200, description="Search in description"),
    tag_ids: list[QueryRowId] = Query(
        default=[], max_length=LEDGER_MAX_IDS, description="Only rows with one of these tags"
    ),
    user_ids: list[QueryRowId] = Query(
        default=[], max_length=LEDGER_MAX_IDS, description="Only rows these members added"
    ),
    pagination: PaginationParams = Depends(),
    session: AsyncSession = Depends(get_session),
) -> PagedResponse[TransactionResponse]:
    svc = TransactionService(session)
    items = await svc.list(
        account_ids=account_ids or None,
        category_ids=category_ids or None,
        date_from=date_from,
        date_to=date_to,
        tx_types=tx_types or None,
        search=search,
        limit=pagination.page_size,
        offset=pagination.offset,
        tag_ids=tag_ids or None,
        user_ids=user_ids or None,
    )
    total = await svc.count(
        account_ids=account_ids or None,
        category_ids=category_ids or None,
        date_from=date_from,
        date_to=date_to,
        tx_types=tx_types or None,
        search=search,
        tag_ids=tag_ids or None,
        user_ids=user_ids or None,
    )
    return PagedResponse.build(items, total, pagination)  # type: ignore[arg-type]


@router.post(
    "/",
    response_model=TransactionResponse,
    status_code=201,
    summary="Create a transaction",
    description=(
        "Creates a new transaction. Validation rules:\n\n"
        "- `type=transfer` is required when `is_internal_transfer=true`.\n"
        "- `income` and `expense` transactions require a `category_id`, unless `is_split=true`.\n"
        "- Split transactions (`is_split=true`) must not set a top-level `category_id` "
        "and must include at least one entry in `splits` whose amounts sum exactly to "
        "`amount`.\n"
        "- `exchange_rate` is only relevant for cross-currency internal transfers "
        "(destination currency units per 1 source currency unit).\n"
        "- `tag_ids` must reference existing tag IDs.\n"
        "- `linked_transaction_id` links the matching leg of an internal transfer.\n\n"
        "The row is stored exactly as sent: no categorisation rules, no duplicate skip, no "
        "importer description format and no import run. To load a bank statement, use "
        "`POST /api/v1/imports`."
    ),
)
async def create_transaction(
    data: TransactionCreate,
    session: AsyncSession = Depends(get_session),
) -> TransactionResponse:
    return TransactionResponse.model_validate(await TransactionService(session).create(data))


@router.post(
    "/bulk",
    response_model=TransactionBulkCreateResponse,
    status_code=201,
    summary="Create many transactions at once",
    description=(
        "Stores simple income and expense rows in one commit, all or none, and returns "
        "their ids in request order. A row with splits, tag_ids, payee_name or "
        "linked_transaction_id, or a transfer row, is refused (use the single-row "
        "route or `/transactions/transfers`). Every account, category, payee and "
        "planned transaction must exist and each category must match its row's type. "
        "At most KALETA_API_BULK_MAX_ITEMS rows (default 1000)."
    ),
    responses={422: {"description": "A row is refused; nothing is stored"}, **_413},
)
async def create_transactions_bulk(
    data: TransactionBulkCreate,
    session: AsyncSession = Depends(get_session),
) -> TransactionBulkCreateResponse:
    ids = await TransactionService(session).create_many(data.transactions)
    return TransactionBulkCreateResponse(created_count=len(ids), ids=ids)


@router.post(
    "/bulk/category",
    response_model=TransactionBulkCategoryResponse,
    summary="Set one category on many transactions",
    description=(
        "Moves every listed row to the category, all or none. The category must be "
        "income or expense and match every row's type; split rows are refused. At most "
        "KALETA_API_BULK_MAX_ITEMS ids (default 1000)."
    ),
    responses={
        404: {"description": "The category, or one of the transactions, does not exist"},
        422: {"description": "Wrong category type, or a split row; nothing changes"},
        **_413,
    },
)
async def set_category_bulk(
    data: TransactionBulkCategory,
    session: AsyncSession = Depends(get_session),
) -> TransactionBulkCategoryResponse:
    count = await TransactionService(session).set_category_bulk(
        data.transaction_ids, data.category_id
    )
    return TransactionBulkCategoryResponse(updated_count=count)


@router.post(
    "/bulk/delete",
    response_model=TransactionBulkDeleteResponse,
    summary="Delete many transactions at once",
    description=(
        "Deletes every listed row in one commit, all or none, and says which rows went. "
        "The other side of a transfer goes with its row, so a transfer is never left half "
        "in one account. Split lines, tags and dismissed transfer suggestions go with "
        "their row; a loan, a repayment or a holding purchase that named a row stays, "
        "without the link. 1 to 1000 ids; one that no longer exists refuses the request "
        "as a whole (`404`, nothing deleted)."
    ),
    responses={
        404: {"description": "A transaction no longer exists; nothing is deleted"},
        422: {"description": "No ids, more than 1000, or an id out of range"},
    },
)
async def delete_transactions_bulk(
    data: TransactionBulkDelete,
    session: AsyncSession = Depends(get_session),
) -> TransactionBulkDeleteResponse:
    ids = await TransactionService(session).delete_many(data.transaction_ids)
    return TransactionBulkDeleteResponse(deleted_count=len(ids), deleted_ids=ids)


@router.get(
    "/transfers/quote",
    response_model=TransferQuote,
    summary="Work out a transfer between two currencies",
    description=(
        "From `exchange_rate`, the amount that arrives is `amount × exchange_rate`, "
        "rounded half up to the cent; from `to_amount`, the rate is `to_amount ÷ amount`, "
        "half up to six places. Both given, both are kept. Nothing is stored: a form "
        "shows this while the member types, and `POST /transfers` rounds the same way."
    ),
    responses={422: {"description": "No amount above zero, or neither rate nor to_amount"}},
)
async def transfer_quote(
    amount: Decimal = Query(..., max_digits=15, decimal_places=2),
    # Its range is the service's to refuse, at the field, in the member's language.
    exchange_rate: Decimal | None = Query(None, max_digits=30),
    to_amount: Decimal | None = Query(None, gt=0, max_digits=15, decimal_places=2),
    # Nothing is read; the dependency still checks who is asking.
    _session: AsyncSession = Depends(get_session),
) -> TransferQuote:
    return TransactionService.transfer_quote(
        amount, exchange_rate=exchange_rate, to_amount=to_amount
    )


@router.post(
    "/split-balance",
    response_model=SplitBalance,
    summary="Work out what split lines leave of an amount",
    description=(
        "`remaining` is the amount less the lines (a line without an amount counts as "
        "nothing), `balanced` whether that is 0.00, and `last_line` what the last line would "
        "be to balance them, when that is above zero. Nothing is stored: a form shows this "
        "while the member types, and a save is checked the same way. At most 1000 lines."
    ),
)
async def split_balance(
    data: SplitBalanceRequest,
    # Nothing is read; the dependency still checks who is asking.
    _session: AsyncSession = Depends(get_session),
) -> SplitBalance:
    return TransactionService.split_balance_of(data.amount, data.lines)


@router.post(
    "/transfers",
    response_model=TransferPairResponse,
    status_code=201,
    summary="Create a transfer between two accounts",
    description=(
        "Creates both legs of an internal transfer in one commit, linked to each other. "
        "Between two currencies `exchange_rate` is required, and the incoming leg is "
        "`to_amount` or `amount × exchange_rate` rounded half up to the cent; the rate "
        "is recorded. With `planned_transaction_id` the outgoing leg records that plan's "
        "occurrence on `date`, as `POST /transactions/` does. To pair two rows that already "
        "exist, use `/transfer-pairs`."
    ),
    responses={
        404: {"description": "An account, or the planned transaction, does not exist"},
        409: {"description": "That planned occurrence is already recorded"},
        422: {"description": "The same account twice, or a rate that does not fit"},
    },
)
async def create_transfer(
    data: TransferCreate,
    session: AsyncSession = Depends(get_session),
) -> TransferPairResponse:
    outgoing, incoming = await TransactionService(session).create_transfer_between(data)
    return TransferPairResponse(
        outgoing=TransactionResponse.model_validate(outgoing),
        incoming=TransactionResponse.model_validate(incoming),
    )


@router.get(
    "/export",
    summary="Export the ledger as CSV",
    description=(
        "Every transaction, oldest first, as a UTF-8 CSV attachment — the same file as "
        "Settings → Data → ledger CSV."
    ),
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}, "description": "The ledger CSV"}},
)
async def export_ledger(session: AsyncSession = Depends(get_session)) -> Response:
    body = await TransactionService(session).export_ledger_csv()
    filename = TransactionService.ledger_csv_filename()
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            # The whole ledger: no cache on the way may keep a copy.
            "Cache-Control": "no-store",
        },
    )


@router.get(
    "/{transaction_id}",
    response_model=TransactionResponse,
    summary="Get transaction by ID",
    responses=_404,
)
async def get_transaction(
    transaction_id: int,
    session: AsyncSession = Depends(get_session),
) -> TransactionResponse:
    tx = await TransactionService(session).get(transaction_id)
    if not tx:
        raise _gone()
    return TransactionResponse.model_validate(tx)


@router.put(
    "/{transaction_id}",
    response_model=TransactionUpdateResponse,
    summary="Update a transaction",
    description=(
        "Partially updates a transaction. Only fields included in the request body are changed. "
        "When `splits` is provided, all existing split rows are replaced. Split line amounts "
        "must sum to the transaction `amount` (updated amount when `amount` is included).\n\n"
        "Setting `linked_transaction_id` pairs the row with that transaction as one internal "
        "transfer, checked as `POST /api/v1/transfer-pairs` checks it (two accounts, one "
        "currency, the same amount within 0.01, one leg out and one in, neither linked "
        "elsewhere) and written on **both** legs: `422` or `409` when the check fails. "
        "Clearing it (`null`) clears the partner's link too; both rows stay transfers. "
        "There is no unpairing yet: to undo a wrong pair, clear the link and edit both legs."
        "\n\n"
        "A changed `amount` is above zero; a stored 0.00 keeps any other edit. A plain "
        "income or expense keeps a category of its own type, and split lines take one of "
        "the row's type. A transfer keeps its payee (payee fields are ignored) and has no "
        "category. With `expected_updated_at`, a row changed since is refused with `409` "
        "`stale_write`, whose `params` carry `changed_at` and, when another member made "
        "the change, `changed_by`. When the save moved a plain row to another category, "
        "`rule_suggestion` offers a categorisation rule; none is created."
    ),
    responses={
        **_404,
        409: {"description": "A leg is already linked to another row, or the row is stale"},
    },
)
async def update_transaction(
    transaction_id: int,
    data: TransactionUpdate,
    session: AsyncSession = Depends(get_session),
) -> TransactionUpdateResponse:
    saved = await TransactionService(session).update_and_suggest(transaction_id, data)
    if saved is None:
        raise _gone()
    updated, suggestion = saved
    response = TransactionUpdateResponse.model_validate(updated)
    response.rule_suggestion = suggestion
    return response


@router.delete(
    "/{transaction_id}",
    status_code=204,
    summary="Delete a transaction",
    description=(
        "Deletes the row, and the other side of its transfer with it, as "
        "`POST /transactions/bulk/delete` does."
    ),
    responses=_404,
)
async def delete_transaction(
    transaction_id: int,
    session: AsyncSession = Depends(get_session),
) -> None:
    if not await TransactionService(session).delete(transaction_id):
        raise _gone()
