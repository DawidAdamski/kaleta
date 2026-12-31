# SPDX-License-Identifier: AGPL-3.0-or-later
"""The family's backup: download it as a ZIP, restore from one."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.body import read_body
from kaleta.api.deps import get_browser_user_id, get_session
from kaleta.exceptions import PayloadTooLargeError, ValidationError
from kaleta.schemas.data import RestoreResponse
from kaleta.services.backup_service import MAX_RESTORE_BYTES, BackupService

router = APIRouter(prefix="/backup", tags=["Backup"])


@router.get(
    "",
    summary="Download the family's backup",
    description=(
        "The family's data as JSON in one ZIP, with the schema revision it fits; logins, "
        "tokens, second factors and each member's own settings are not in it. The values "
        "are plain, read with this session's key: keep the file as carefully as the "
        "passphrase. The filename is in `Content-Disposition`. For a browser session "
        "only: a bearer token is refused with 401, since the file holds all of it."
    ),
    response_class=Response,
    responses={
        200: {"content": {"application/zip": {}}, "description": "The backup ZIP"},
        401: {"description": "No browser session, or a bearer token"},
    },
)
async def download_backup(
    _browser_user_id: int = Depends(get_browser_user_id),
    session: AsyncSession = Depends(get_session),
) -> Response:
    body = await BackupService(session).export()
    filename = BackupService.export_filename()
    return Response(
        content=body,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.post(
    "/restore",
    response_model=RestoreResponse,
    summary="Replace the family's data with a backup",
    description=(
        "Logins, tokens, second factors and each member's own settings stay as they are; "
        "rows the file has for them are ignored, and rows that name a login this family "
        "does not have lose that reference. "
        "Send the ZIP itself as the body, not multipart, at most 100 MB. What it is gets "
        "read from its first bytes: a file that is not a ZIP, a backup of another schema "
        "revision and a damaged one answer 422 and change nothing. For a browser session "
        "only: a bearer token is refused with 401."
    ),
    responses={
        401: {"description": "No browser session, or a bearer token"},
        413: {"description": "Larger than 100 MB"},
        422: {"description": "Not a ZIP, or not a backup this version can restore"},
    },
    openapi_extra={"requestBody": {"required": True, "content": {"application/zip": {}}}},
)
async def restore_backup(
    request: Request,
    _browser_user_id: int = Depends(get_browser_user_id),
    session: AsyncSession = Depends(get_session),
) -> RestoreResponse:
    limit_mb = MAX_RESTORE_BYTES // (1024 * 1024)
    too_large = PayloadTooLargeError(
        f"The backup is larger than {limit_mb} MB.",
        message_key="errors.data.backup_too_large",
        params={"limit_mb": limit_mb},
    )
    body = await read_body(request, MAX_RESTORE_BYTES, too_large)
    if not body:
        raise ValidationError(
            "The request body is empty: send the backup ZIP as the body.",
            message_key="errors.data.backup_not_zip",
        )
    counts = await BackupService(session).restore(body)
    return RestoreResponse(tables=counts, total=sum(counts.values()))
