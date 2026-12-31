# SPDX-License-Identifier: AGPL-3.0-or-later
"""The family's change history: the newest changes, undoing one, clearing it."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_browser_user_id, get_session
from kaleta.schemas.audit import AuditEntryResponse, AuditHistoryResponse
from kaleta.services.audit_service import AuditHistory, AuditService

_REVERT: dict[int | str, dict[str, Any]] = {
    401: {"description": "No browser session; a bearer token may not revert"},
    404: {"description": "The history holds no such entry"},
    409: {
        "description": (
            "Already reverted (already_reverted), not a change (not_revertible), "
            "the record is gone (record_gone), or the data no longer allows it (revert_failed)"
        )
    },
}

router = APIRouter(prefix="/audit", tags=["History"])


def _to_response(history: AuditHistory) -> AuditHistoryResponse:
    return AuditHistoryResponse(
        entries=[
            AuditEntryResponse(
                id=item.entry.id,
                timestamp=item.entry.timestamp,
                operation=item.entry.operation,
                table_name=item.entry.table_name,
                record_id=item.entry.record_id,
                reverted=item.entry.reverted,
                revertible=AuditService.is_revertible(item.entry),
                changed_fields=list(item.entry.changed_fields),
                member_name=item.member_name,
            )
            for item in history.entries
        ],
        household=history.household,
        max_entries=history.max_entries,
    )


@router.get(
    "",
    response_model=AuditHistoryResponse,
    summary="List the change history",
    description=(
        "The family's newest changes, newest first. In a household each entry names the "
        "member who made it."
    ),
)
async def list_history(session: AsyncSession = Depends(get_session)) -> AuditHistoryResponse:
    return _to_response(await AuditService(session).history())


#: A revert or a clear is a member's own act in the browser, with the session's CSRF
#: proof; a bearer token is refused (401) even when it is valid.
_BROWSER_ONLY = [Depends(get_browser_user_id)]


@router.post(
    "/{audit_id}/revert",
    status_code=204,
    dependencies=_BROWSER_ONLY,
    summary="Revert one change",
    responses=_REVERT,
)
async def revert_change(audit_id: int, session: AsyncSession = Depends(get_session)) -> None:
    await AuditService(session).revert(audit_id)


@router.delete("", status_code=204, summary="Clear the change history", dependencies=_BROWSER_ONLY)
async def clear_history(session: AsyncSession = Depends(get_session)) -> None:
    await AuditService(session).clear()
