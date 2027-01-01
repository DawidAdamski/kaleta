# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_browser_user_id, get_session
from kaleta.auth.settings_preferences import SettingsPreferenceStore
from kaleta.exceptions import NotFoundError
from kaleta.models.payee import Payee
from kaleta.models.transaction import TransactionType
from kaleta.schemas.category import CategoryType
from kaleta.schemas.payee import (
    PayeeCreate,
    PayeeGroupResponse,
    PayeeLastUsed,
    PayeeListItemResponse,
    PayeeMerge,
    PayeeResponse,
    PayeeUpdate,
)
from kaleta.schemas.payee_identity import (
    PayeeAutoMergeResponse,
    PayeeIdentityCreate,
    PayeeIdentityResponse,
    PayeeIdentityUpdate,
    PayeeMergeDismiss,
    PayeeMergeProposalResponse,
    PayeeMergeScanResponse,
)
from kaleta.services.dedupe_service import (
    DEFAULT_PAYEE_MAX_DISTANCE,
    PAYEE_MAX_DISTANCE_MAX,
    PAYEE_MAX_DISTANCE_MIN,
    DedupeService,
)
from kaleta.services.payee_merge_service import PayeeMergeService
from kaleta.services.payee_service import PayeeService, payee_not_found

_404: dict[int | str, dict[str, Any]] = {404: {"description": "Payee not found"}}
_409: dict[int | str, dict[str, Any]] = {409: {"description": "Another payee has that name"}}

router = APIRouter(prefix="/payees", tags=["Payees"])


def _found(payee: Payee | None) -> Payee:
    if payee is None:
        raise payee_not_found()
    return payee


@router.get(
    "/",
    response_model=list[PayeeListItemResponse],
    summary="List all payees",
    description="Every payee by name, with its number of transactions and its identities.",
)
async def list_payees(
    session: AsyncSession = Depends(get_session),
) -> list[PayeeListItemResponse]:
    service = PayeeService(session)
    payees = await service.list_with_counts()
    identities = await service.identities_by_payee()
    return [
        PayeeListItemResponse(
            **PayeeResponse.model_validate(payee).model_dump(),
            transaction_count=count,
            identities=[
                PayeeIdentityResponse.model_validate(identity)
                for identity in identities.get(payee.id, [])
            ],
        )
        for payee, count in payees
    ]


@router.post(
    "/",
    response_model=PayeeResponse,
    status_code=201,
    summary="Create a payee",
    description=(
        "Creates a new payee. `name` must be unique (case-sensitive). "
        "Payees are also created automatically during mBank CSV import."
    ),
    responses=_409,
)
async def create_payee(
    data: PayeeCreate,
    session: AsyncSession = Depends(get_session),
) -> PayeeResponse:
    return PayeeResponse.model_validate(await PayeeService(session).create(data))


@router.get(
    "/merges/proposals",
    response_model=list[PayeeMergeProposalResponse],
    summary="List payee merge proposals",
    description=(
        "Pairs of payees the merge scan scores as one merchant (score ≥ 0.75), best first. "
        "`left_id` is the payee a merge would keep: more transactions, older on a tie. "
        "Dismissed pairs are left out."
    ),
)
async def list_merge_proposals(
    session: AsyncSession = Depends(get_session),
) -> list[PayeeMergeProposalResponse]:
    proposals = await PayeeMergeService(session).propose_merges()
    return [PayeeMergeProposalResponse.model_validate(p) for p in proposals]


@router.get(
    "/merges/recent",
    response_model=list[PayeeAutoMergeResponse],
    summary="List automatic merges that can be undone",
    description=(
        "Payees the merge scan merged by itself in the last 7 days, newest first, at most 100. "
        "A merge is no longer listed once its kept payee was merged or deleted."
    ),
)
async def list_recent_merges(
    session: AsyncSession = Depends(get_session),
) -> list[PayeeAutoMergeResponse]:
    entries = await PayeeMergeService(session).recent_auto_merges()
    return [PayeeAutoMergeResponse.model_validate(entry) for entry in entries[:100]]


@router.post(
    "/merges/scan",
    response_model=PayeeMergeScanResponse,
    summary="Run the payee merge scan",
    description=(
        "Scores every pair of payees. With auto-merge on in this browser's Settings, the "
        "pairs at or above its threshold are merged (and can be undone for 7 days); "
        "otherwise the scan only proposes. For cookie sessions only: the preferences "
        "belong to the browser, so a bearer token is refused with 401."
    ),
)
async def scan_merges(
    _browser_user_id: int = Depends(get_browser_user_id),
    session: AsyncSession = Depends(get_session),
) -> PayeeMergeScanResponse:
    threshold = SettingsPreferenceStore.auto_merge().scan_threshold
    result = await PayeeMergeService(session).scan(auto_merge_threshold=threshold)
    return PayeeMergeScanResponse(merged=len(result.merged), proposals=len(result.proposals))


@router.post(
    "/merges/{merge_id}/undo",
    response_model=PayeeResponse,
    summary="Undo an automatic merge",
    description=(
        "Brings the merged payee back with its identities, transactions, planned transactions "
        "and subscriptions. The pair is dismissed, so that no scan merges it again."
    ),
    responses={
        404: {"description": "Undone already, or its kept payee is gone"},
        409: {"description": "Older than 7 days, or another payee has that name now"},
    },
)
async def undo_merge(
    merge_id: int = Path(ge=1, le=2**31 - 1),
    session: AsyncSession = Depends(get_session),
) -> PayeeResponse:
    return PayeeResponse.model_validate(await PayeeMergeService(session).undo(merge_id))


@router.post(
    "/merges/proposals/dismiss",
    status_code=204,
    summary="Dismiss a payee merge proposal",
    description="Stops proposing this pair, whichever way round it is given.",
    responses={**_404, 422: {"description": "left_id equals right_id"}},
)
async def dismiss_merge_proposal(
    data: PayeeMergeDismiss,
    session: AsyncSession = Depends(get_session),
) -> None:
    await PayeeMergeService(session).dismiss(data.left_id, data.right_id)


@router.get(
    "/look-alikes",
    response_model=list[PayeeGroupResponse],
    summary="List payees that look alike",
    description=(
        "Groups of payees whose names look like one merchant, each with the payee a merge "
        "would best keep. `max_distance` is how many letters two names may differ by."
    ),
)
async def list_look_alikes(
    max_distance: int = Query(
        default=DEFAULT_PAYEE_MAX_DISTANCE, ge=PAYEE_MAX_DISTANCE_MIN, le=PAYEE_MAX_DISTANCE_MAX
    ),
    session: AsyncSession = Depends(get_session),
) -> list[PayeeGroupResponse]:
    groups = await DedupeService(session).similar_payees(payee_max_distance=max_distance)
    return [PayeeGroupResponse.model_validate(group) for group in groups]


@router.get("/{payee_id}", response_model=PayeeResponse, summary="Get payee by ID", responses=_404)
async def get_payee(
    payee_id: int,
    session: AsyncSession = Depends(get_session),
) -> PayeeResponse:
    return PayeeResponse.model_validate(_found(await PayeeService(session).get(payee_id)))


@router.get(
    "/{payee_id}/last-used",
    response_model=PayeeLastUsed,
    summary="How this payee was last booked",
    description=(
        "Returns the category and tags of the payee's most recent categorised, "
        "non-transfer transaction — the learned default a client can pre-fill a "
        "new entry with. With `type`, only that type's rows count, so the category "
        "fits an entry of that type. 404 when the payee does not exist or has no "
        "such history."
    ),
    responses={404: {"description": "Payee not found or has no prior transactions"}},
)
async def payee_last_used(
    payee_id: int,
    tx_type: CategoryType | None = Query(
        None, alias="type", description="Only rows of this type: income or expense"
    ),
    session: AsyncSession = Depends(get_session),
) -> PayeeLastUsed:
    svc = PayeeService(session)
    _found(await svc.get(payee_id))
    wanted = TransactionType(tx_type.value) if tx_type is not None else None
    last_used = await svc.last_used_for(payee_id, wanted)
    if last_used is None:
        raise NotFoundError(
            "Payee has no prior transactions", message_key="errors.payee.never_used"
        )
    return last_used


@router.put(
    "/{payee_id}",
    response_model=PayeeResponse,
    summary="Update a payee",
    description="Partially updates a payee. Only fields included in the request body are changed.",
    responses={**_404, **_409},
)
async def update_payee(
    payee_id: int,
    data: PayeeUpdate,
    session: AsyncSession = Depends(get_session),
) -> PayeeResponse:
    return PayeeResponse.model_validate(_found(await PayeeService(session).update(payee_id, data)))


@router.delete("/{payee_id}", status_code=204, summary="Delete a payee", responses=_404)
async def delete_payee(
    payee_id: int,
    session: AsyncSession = Depends(get_session),
) -> None:
    if not await PayeeService(session).delete(payee_id):
        raise payee_not_found()


@router.post(
    "/merge",
    summary="Merge payees",
    description=(
        "Moves the transactions, planned transactions, subscriptions and identities of "
        "`merge_ids` to `keep_id`, then deletes the merged payees. "
        "`keep_id` must not appear in `merge_ids`. An optional `new_name` renames the kept "
        "payee in the same merge; it may reuse a merged payee's name. "
        "When any of the payees is gone, nothing is merged (404)."
    ),
    responses={
        **_404,
        409: {"description": "new_name is held by a payee outside the merge"},
        422: {"description": "keep_id in merge_ids"},
    },
)
async def merge_payees(
    data: PayeeMerge,
    session: AsyncSession = Depends(get_session),
) -> dict[str, int]:
    deleted = await PayeeService(session).merge(
        data.keep_id, data.merge_ids, new_name=data.new_name
    )
    return {"deleted": deleted}


@router.get(
    "/{payee_id}/identities",
    response_model=list[PayeeIdentityResponse],
    summary="List a payee's identities",
    description="The spellings under which bank data names this payee.",
    responses=_404,
)
async def list_identities(
    payee_id: int,
    session: AsyncSession = Depends(get_session),
) -> list[PayeeIdentityResponse]:
    identities = await PayeeService(session).list_identities(payee_id)
    return [PayeeIdentityResponse.model_validate(i) for i in identities]


@router.post(
    "/{payee_id}/identities",
    response_model=PayeeIdentityResponse,
    status_code=201,
    summary="Add an identity to a payee",
    description=(
        "Ties another literal spelling to the payee. Transactions created or imported "
        "under that spelling attach to this payee. Matching is case-insensitive unless "
        "`case_sensitive` is set."
    ),
    responses={**_404, 409: {"description": "The spelling already belongs to a payee"}},
)
async def create_identity(
    payee_id: int,
    data: PayeeIdentityCreate,
    session: AsyncSession = Depends(get_session),
) -> PayeeIdentityResponse:
    identity = await PayeeService(session).add_identity(payee_id, data)
    return PayeeIdentityResponse.model_validate(identity)


@router.put(
    "/{payee_id}/identities/{identity_id}",
    response_model=PayeeIdentityResponse,
    summary="Update a payee identity",
    responses={**_404, 409: {"description": "The spelling already belongs to a payee"}},
)
async def update_identity(
    payee_id: int,
    identity_id: int,
    data: PayeeIdentityUpdate,
    session: AsyncSession = Depends(get_session),
) -> PayeeIdentityResponse:
    identity = await PayeeService(session).update_identity(payee_id, identity_id, data)
    return PayeeIdentityResponse.model_validate(identity)


@router.delete(
    "/{payee_id}/identities/{identity_id}",
    status_code=204,
    summary="Delete a payee identity",
    description="The last identity of a payee cannot be deleted — delete the payee instead.",
    responses={**_404, 409: {"description": "It is the payee's last identity"}},
)
async def delete_identity(
    payee_id: int,
    identity_id: int,
    session: AsyncSession = Depends(get_session),
) -> None:
    await PayeeService(session).delete_identity(payee_id, identity_id)
