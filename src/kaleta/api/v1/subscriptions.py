# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.exceptions import NotFoundError
from kaleta.models.subscription import Subscription, SubscriptionStatus
from kaleta.schemas.subscription import (
    MAX_WINDOW_DAYS,
    SubscriptionCandidateAction,
    SubscriptionCandidateTrack,
    SubscriptionCreate,
    SubscriptionPanel,
    SubscriptionPlanned,
    SubscriptionRefile,
    SubscriptionRefileCount,
    SubscriptionResponse,
    SubscriptionTreeSetup,
    SubscriptionUpdate,
)
from kaleta.services.category_service import CategoryService
from kaleta.services.subscription_service import SubscriptionService

_404: dict[int | str, dict[str, Any]] = {404: {"description": "Subscription not found"}}
_422: dict[int | str, dict[str, Any]] = {
    422: {
        "description": (
            "Invalid body, a category outside the Subscriptions tree (ADR-028), "
            "or a payee that does not exist"
        )
    }
}

_CANDIDATE: dict[int | str, dict[str, Any]] = {
    404: {"description": "The candidate is no longer detected over this window"},
    422: {"description": "Invalid body, or a category outside the Subscriptions tree"},
}
_STATUS: dict[int | str, dict[str, Any]] = {
    **_404,
    409: {"description": "The subscription's status does not allow this"},
}
_WINDOW = Query(
    default=None,
    ge=1,
    le=MAX_WINDOW_DAYS,
    description="Detector window in days; `subscriptions_detector_days` of the session. "
    "Left out: 730",
)

router = APIRouter(prefix="/subscriptions", tags=["Subscriptions"])


def _missing(sub_id: int) -> NotFoundError:
    return NotFoundError(
        f"Subscription id={sub_id} not found",
        message_key="errors.subscription.not_found",
        params={"sub_id": sub_id},
    )


def _found(sub: Subscription | None, sub_id: int) -> SubscriptionResponse:
    if sub is None:
        raise _missing(sub_id)
    return SubscriptionResponse.model_validate(sub)


@router.get(
    "/",
    response_model=list[SubscriptionResponse],
    summary="List subscriptions",
    description=(
        "All subscriptions by name; `status` keeps only active, muted or cancelled ones. "
        "What is due (a cancellation whose day has come, a mute whose cycle has passed) "
        "settles first."
    ),
)
async def list_subscriptions(
    status: SubscriptionStatus | None = None,
    session: AsyncSession = Depends(get_session),
) -> list[SubscriptionResponse]:
    service = SubscriptionService(session)
    await service.settle_due()
    subscriptions = await service.list(status=status)
    return [SubscriptionResponse.model_validate(sub) for sub in subscriptions]


@router.get(
    "/panel",
    response_model=SubscriptionPanel,
    summary="Everything the Subscriptions panel shows",
    description=(
        "Settles first what is due (a cancellation whose day has come, a mute whose "
        "cycle has passed), then answers the totals, the subscriptions, the renewals "
        "of the next 30 days, the detected recurring charges, and the charges of the "
        "last 90 days under the Subscriptions tree."
    ),
)
async def subscription_panel(
    window_days: int | None = _WINDOW,
    session: AsyncSession = Depends(get_session),
) -> SubscriptionPanel:
    return await SubscriptionService(session).panel(window_days=window_days)


@router.post(
    "/category-tree",
    status_code=204,
    summary="Set up the Subscriptions category tree",
    description=(
        "Adds the Subscriptions category and its purpose categories, named in "
        "`language`, when they are missing, and removes an unused billing-period "
        "category. Does nothing to a tree that is ready (`tree_ready` of the panel)."
    ),
)
async def set_up_category_tree(
    data: SubscriptionTreeSetup,
    session: AsyncSession = Depends(get_session),
) -> None:
    categories = CategoryService(session)
    await categories.ensure_subscriptions_root_and_children(
        CategoryService.default_purpose_children(data.language)
    )


@router.post(
    "/candidates/track",
    response_model=SubscriptionResponse,
    status_code=201,
    summary="Track a detected recurring charge",
    description=(
        "Detects again and tracks the candidate `key` names. With `category_id`, the "
        "subscription and its matching past charges in the window are filed there, in "
        "one write."
    ),
    responses=_CANDIDATE,
)
async def track_candidate(
    data: SubscriptionCandidateTrack,
    session: AsyncSession = Depends(get_session),
) -> SubscriptionResponse:
    sub = await SubscriptionService(session).track_candidate(
        data.key, category_id=data.category_id, window_days=data.window_days
    )
    return SubscriptionResponse.model_validate(sub)


@router.post(
    "/candidates/plan",
    response_model=SubscriptionPlanned,
    status_code=201,
    summary="Plan a detected recurring charge",
    description=(
        "Creates a planned transaction from the candidate `key` names and links the "
        "charges that produced it as its history, in one write (KAL-REC-002)."
    ),
    responses=_CANDIDATE,
)
async def plan_candidate(
    data: SubscriptionCandidateAction,
    session: AsyncSession = Depends(get_session),
) -> SubscriptionPlanned:
    planned = await SubscriptionService(session).plan_candidate(
        data.key, window_days=data.window_days
    )
    return SubscriptionPlanned(planned_transaction_id=planned.id, name=planned.name)


@router.post(
    "/candidates/dismiss",
    status_code=204,
    summary="Hide a detected recurring charge",
    description="Not a subscription: the candidate is not detected again.",
    responses={404: _CANDIDATE[404]},
)
async def dismiss_candidate(
    data: SubscriptionCandidateAction,
    session: AsyncSession = Depends(get_session),
) -> None:
    await SubscriptionService(session).dismiss_candidate_by_key(
        data.key, window_days=data.window_days
    )


@router.post(
    "/",
    response_model=SubscriptionResponse,
    status_code=201,
    summary="Create a subscription",
    description=(
        "Creates an active subscription. `category_id`, when given, must be the "
        "Subscriptions root or one of its direct children (ADR-028). Without "
        "`next_expected_at` the next charge is projected from `first_seen_at` and "
        "`cadence_days`."
    ),
    responses=_422,
)
async def create_subscription(
    data: SubscriptionCreate,
    session: AsyncSession = Depends(get_session),
) -> SubscriptionResponse:
    return SubscriptionResponse.model_validate(await SubscriptionService(session).create(data))


@router.get(
    "/{sub_id}",
    response_model=SubscriptionResponse,
    summary="Get a subscription",
    responses=_404,
)
async def get_subscription(
    sub_id: int,
    session: AsyncSession = Depends(get_session),
) -> SubscriptionResponse:
    return _found(await SubscriptionService(session).get(sub_id), sub_id)


@router.put(
    "/{sub_id}",
    response_model=SubscriptionResponse,
    summary="Update a subscription",
    description="Partially updates a subscription. Only fields in the body are changed.",
    responses={**_404, **_422},
)
async def update_subscription(
    sub_id: int,
    data: SubscriptionUpdate,
    session: AsyncSession = Depends(get_session),
) -> SubscriptionResponse:
    return _found(await SubscriptionService(session).update(sub_id, data), sub_id)


@router.delete(
    "/{sub_id}",
    status_code=204,
    summary="Delete a subscription",
    responses=_404,
)
async def delete_subscription(
    sub_id: int,
    session: AsyncSession = Depends(get_session),
) -> None:
    if not await SubscriptionService(session).delete(sub_id):
        raise _missing(sub_id)


@router.post(
    "/{sub_id}/cancel",
    response_model=SubscriptionResponse,
    summary="Cancel a subscription",
    description=(
        "Cancels as of `effective_on` (default: today). A future date only schedules "
        "the cancellation: the subscription stays active, with `cancelled_at` set, "
        "until that day. Only an active subscription can be cancelled."
    ),
    responses=_STATUS,
)
async def cancel_subscription(
    sub_id: int,
    effective_on: datetime.date | None = None,
    session: AsyncSession = Depends(get_session),
) -> SubscriptionResponse:
    return _found(
        await SubscriptionService(session).cancel(sub_id, effective_on=effective_on), sub_id
    )


@router.post(
    "/{sub_id}/reactivate",
    response_model=SubscriptionResponse,
    summary="Reactivate a subscription",
    description=(
        "Back to active: clears `muted_until` and `cancelled_at`. Only a muted or "
        "cancelled subscription can be reactivated."
    ),
    responses=_STATUS,
)
async def reactivate_subscription(
    sub_id: int,
    session: AsyncSession = Depends(get_session),
) -> SubscriptionResponse:
    return _found(await SubscriptionService(session).reactivate(sub_id), sub_id)


@router.post(
    "/{sub_id}/match",
    response_model=SubscriptionResponse,
    summary="Match a subscription to charges already in the ledger",
    description=(
        "Backfill: expenses of the subscription's payee (or, without one, with its "
        "name's merchant key), within 10 % of its amount and 5 days of "
        "`next_expected_at`, set `last_seen_at` and move `next_expected_at` on, the "
        "way an import does. Charges are taken in date order up to today."
    ),
    responses=_404,
)
async def match_subscription(
    sub_id: int,
    session: AsyncSession = Depends(get_session),
) -> SubscriptionResponse:
    return _found(await SubscriptionService(session).match_existing(sub_id), sub_id)


@router.post(
    "/{sub_id}/mute",
    response_model=SubscriptionResponse,
    summary="Mute a subscription for one cycle",
    description=(
        "Muted until today plus its cadence; when that day comes it is active again. "
        "Only an active subscription can be muted."
    ),
    responses=_STATUS,
)
async def mute_subscription(
    sub_id: int,
    session: AsyncSession = Depends(get_session),
) -> SubscriptionResponse:
    return _found(await SubscriptionService(session).mute_one_cycle(sub_id), sub_id)


@router.get(
    "/{sub_id}/refile",
    response_model=SubscriptionRefileCount,
    summary="Count the past charges a re-file would move",
    description=(
        "A dry run of `POST /subscriptions/{sub_id}/refile`: how many matching charges "
        "in the detector window are not filed under `category_id` yet. Writes nothing."
    ),
    responses={**_404, **_422},
)
async def count_refile(
    sub_id: int,
    category_id: int = Query(ge=1, le=2**31 - 1),
    window_days: int | None = _WINDOW,
    session: AsyncSession = Depends(get_session),
) -> SubscriptionRefileCount:
    charges = await SubscriptionService(session).count_refilable(
        sub_id, category_id, window_days=window_days
    )
    return SubscriptionRefileCount(charges=charges)


@router.post(
    "/{sub_id}/refile",
    response_model=SubscriptionRefileCount,
    summary="File a subscription and move its past charges",
    description=(
        "Files the subscription under `category_id` (the Subscriptions root or one of "
        "its children) and moves its matching charges in the detector window there, "
        "in one write."
    ),
    responses={**_404, **_422},
)
async def refile_subscription(
    sub_id: int,
    data: SubscriptionRefile,
    session: AsyncSession = Depends(get_session),
) -> SubscriptionRefileCount:
    moved = await SubscriptionService(session).refile(
        sub_id, data.category_id, window_days=data.window_days
    )
    return SubscriptionRefileCount(charges=moved)
