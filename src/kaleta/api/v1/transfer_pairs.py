# SPDX-License-Identifier: AGPL-3.0-or-later
"""Transfer pairs: suggest, accept and dismiss, as the import review does."""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.exceptions import ValidationError
from kaleta.schemas.transaction import TransactionResponse
from kaleta.schemas.transfer_pair import (
    MAX_TRANSFER_AMOUNT_TOLERANCE,
    TransferPairAcceptAll,
    TransferPairAcceptAllResponse,
    TransferPairLeg,
    TransferPairRequest,
    TransferPairResponse,
    TransferPairSuggestionResponse,
)
from kaleta.services.import_preferences import MAX_TRANSFER_PAIRING_DAYS
from kaleta.services.import_service import ImportService
from kaleta.services.transaction_service import (
    DEFAULT_TRANSFER_AMOUNT_TOLERANCE,
    DEFAULT_TRANSFER_PAIRING_DAYS,
    TransactionService,
    TransferPairSuggestion,
)

#: The widest date range one suggestion request may cover: a run of the import
#: page spans its files' rows (a year's statement among them) plus the pairing
#: days either side.
MAX_SUGGESTION_SPAN_DAYS = 800

_ERRORS: dict[int | str, dict[str, Any]] = {
    404: {"description": "A transaction does not exist"},
    409: {"description": "A leg is already linked to another row"},
    422: {"description": "The rows cannot be one transfer (currency, amount, roles)"},
}

router = APIRouter(prefix="/transfer-pairs", tags=["Transfer pairs"])


def _check_span(date_from: datetime.date, date_to: datetime.date) -> None:
    if date_to < date_from:
        raise ValidationError("date_to must not be before date_from.")
    if (date_to - date_from).days > MAX_SUGGESTION_SPAN_DAYS:
        raise ValidationError(f"The date range may span at most {MAX_SUGGESTION_SPAN_DAYS} days.")


def _suggestion_response(s: TransferPairSuggestion) -> TransferPairSuggestionResponse:
    return TransferPairSuggestionResponse(
        outgoing=TransferPairLeg(
            id=s.outgoing_id,
            account_id=s.outgoing_account_id,
            account_name=s.outgoing_account,
            date=s.outgoing_date,
            amount=s.outgoing_amount,
            description=s.outgoing_description,
        ),
        incoming=TransferPairLeg(
            id=s.incoming_id,
            account_id=s.incoming_account_id,
            account_name=s.incoming_account,
            date=s.incoming_date,
            amount=s.incoming_amount,
            description=s.incoming_description,
        ),
        amount=s.amount,
        currency=s.currency,
    )


@router.get(
    "/suggestions",
    response_model=list[TransferPairSuggestionResponse],
    summary="Suggest transfer pairs",
    description=(
        "Pairs of unlinked rows on two of your accounts, in the same currency, with the "
        "same amount (within `amount_tolerance`) at most `max_days_apart` days apart, one "
        "leaving and one arriving. Nothing is written. Dismissed pairs are not returned. "
        f"`date_from` and `date_to` are required and may span at most "
        f"{MAX_SUGGESTION_SPAN_DAYS} days."
    ),
)
async def suggest_transfer_pairs(
    date_from: datetime.date = Query(..., description="First day considered (inclusive)"),
    date_to: datetime.date = Query(..., description="Last day considered (inclusive)"),
    max_days_apart: int = Query(
        DEFAULT_TRANSFER_PAIRING_DAYS,
        ge=0,
        le=MAX_TRANSFER_PAIRING_DAYS,
        description="Most days between the legs",
    ),
    amount_tolerance: Decimal = Query(
        DEFAULT_TRANSFER_AMOUNT_TOLERANCE,
        ge=0,
        le=float(MAX_TRANSFER_AMOUNT_TOLERANCE),
        description="Largest amount difference",
    ),
    session: AsyncSession = Depends(get_session),
) -> list[TransferPairSuggestionResponse]:
    _check_span(date_from, date_to)
    suggestions = await TransactionService(session).suggest_transfer_pairs(
        max_days_apart=max_days_apart,
        amount_tolerance=amount_tolerance,
        date_from=date_from,
        date_to=date_to,
    )
    return [_suggestion_response(s) for s in suggestions]


@router.post(
    "/",
    response_model=TransferPairResponse,
    summary="Pair two rows as one transfer",
    description=(
        "Turns two existing rows into the two legs of one internal transfer: both become "
        "`type=transfer`, flagged internal, without a category, linked to each other. "
        "The ids may come in either order; the rows' types say which leg is which. "
        "Two rows already linked to each other are returned unchanged, so a retry, or a "
        "second accept of the same suggestion, is safe. `amount_tolerance` lets the legs' "
        "amounts differ as much as when the pair was suggested.\n\n"
        "There is no unpairing yet: a wrong pair is fixed by editing both legs "
        "(`PUT /api/v1/transactions/{id}`)."
    ),
    responses=_ERRORS,
)
async def accept_transfer_pair(
    data: TransferPairRequest,
    session: AsyncSession = Depends(get_session),
) -> TransferPairResponse:
    first, second = data.transaction_ids
    tolerance = data.amount_tolerance
    if tolerance is None:
        tolerance = DEFAULT_TRANSFER_AMOUNT_TOLERANCE
    outgoing, incoming = await TransactionService(session).pair_selected_as_transfer(
        first, second, amount_tolerance=tolerance
    )
    return TransferPairResponse(
        outgoing=TransactionResponse.model_validate(outgoing),
        incoming=TransactionResponse.model_validate(incoming),
    )


@router.post(
    "/accept-all",
    response_model=TransferPairAcceptAllResponse,
    summary="Accept every suggested pair",
    description=(
        "Makes every pair `GET /transfer-pairs/suggestions` would list for the same window "
        "one transfer, dismissed pairs excluded. Each pair is saved on its own: if one "
        "fails (a row linked elsewhere since), the error is answered and the pairs before "
        f"it stay linked. The range may span at most {MAX_SUGGESTION_SPAN_DAYS} days."
    ),
    responses=_ERRORS,
)
async def accept_all_transfer_pairs(
    data: TransferPairAcceptAll,
    session: AsyncSession = Depends(get_session),
) -> TransferPairAcceptAllResponse:
    _check_span(data.date_from, data.date_to)
    linked = await ImportService(session).detect_and_link_transfers(
        max_days_apart=data.max_days_apart,
        amount_tolerance=data.amount_tolerance,
        date_from=data.date_from,
        date_to=data.date_to,
    )
    return TransferPairAcceptAllResponse(linked_count=linked)


@router.post(
    "/dismiss",
    status_code=204,
    summary="Dismiss a suggested pair",
    description=(
        "Records that the two rows are not one transfer, so they are not suggested again. "
        "The ids may come in either order. Repeating the call changes nothing."
    ),
    responses=_ERRORS,
)
async def dismiss_transfer_pair(
    data: TransferPairRequest,
    session: AsyncSession = Depends(get_session),
) -> None:
    first, second = data.transaction_ids
    await TransactionService(session).dismiss_transfer_pair(first, second)
