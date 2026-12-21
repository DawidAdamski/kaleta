# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.body import read_body
from kaleta.api.deps import get_session
from kaleta.exceptions import NotFoundError
from kaleta.models.institution import Institution
from kaleta.schemas.institution import InstitutionCreate, InstitutionResponse, InstitutionUpdate
from kaleta.services.institution_service import (
    LOGO_MIME_BY_SUFFIX,
    MAX_LOGO_BYTES,
    InstitutionService,
    logo_too_large,
)

_404: dict[int | str, dict[str, Any]] = {404: {"description": "Institution not found"}}
_409: dict[int | str, dict[str, Any]] = {409: {"description": "Another institution has that name"}}

router = APIRouter(prefix="/institutions", tags=["Institutions"])


def _not_found() -> NotFoundError:
    return NotFoundError("Institution not found", message_key="errors.institution.not_found")


def _found(institution: Institution | None) -> InstitutionResponse:
    if institution is None:
        raise _not_found()
    return InstitutionResponse.model_validate(institution)


@router.get("/", response_model=list[InstitutionResponse], summary="List all institutions")
async def list_institutions(
    session: AsyncSession = Depends(get_session),
) -> list[InstitutionResponse]:
    institutions = await InstitutionService(session).list()
    return [InstitutionResponse.model_validate(institution) for institution in institutions]


@router.post(
    "/",
    response_model=InstitutionResponse,
    status_code=201,
    summary="Create an institution",
    description=(
        "Creates a new institution (bank, brokerage, etc.). The name is stripped, must not "
        "be blank, and must not be another institution's. "
        "`color` accepts a hex color code (e.g. `#FF5733`). "
        "`website` is optional and must be at most 200 characters."
    ),
    responses=_409,
)
async def create_institution(
    data: InstitutionCreate,
    session: AsyncSession = Depends(get_session),
) -> InstitutionResponse:
    return InstitutionResponse.model_validate(await InstitutionService(session).create(data))


@router.get(
    "/{institution_id}",
    response_model=InstitutionResponse,
    summary="Get institution by ID",
    responses=_404,
)
async def get_institution(
    institution_id: int,
    session: AsyncSession = Depends(get_session),
) -> InstitutionResponse:
    return _found(await InstitutionService(session).get(institution_id))


@router.get(
    "/{institution_id}/logo",
    summary="Fetch an institution's logo image",
    responses=_404,
    response_class=Response,
)
async def get_institution_logo(
    institution_id: int,
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Stream the stored logo. ``get_session`` binds the family schema and the
    data key, so the deferred, encrypted blob decrypts for this request only.
    """
    logo = await InstitutionService(session).get_logo(institution_id)
    if logo is None:
        raise _not_found()
    content, mime = logo
    return Response(
        content=content,
        media_type=mime,
        headers={
            # Private: it is one family's data, never shared-cacheable.
            "Cache-Control": "private, max-age=300",
            # A logo may be an SVG. Sandbox the response so one opened as a
            # top-level navigation cannot run inline script against another
            # family member, even under a permissive page CSP.
            "Content-Security-Policy": "sandbox; default-src 'none'",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": "inline",
        },
    )


@router.put(
    "/{institution_id}",
    response_model=InstitutionResponse,
    summary="Update an institution",
    description=(
        "Partially updates an institution. Only fields included in the request body are changed. "
        "`null` clears the color, website or description."
    ),
    responses={**_404, **_409},
)
async def update_institution(
    institution_id: int,
    data: InstitutionUpdate,
    session: AsyncSession = Depends(get_session),
) -> InstitutionResponse:
    return _found(await InstitutionService(session).update(institution_id, data))


@router.put(
    "/{institution_id}/logo",
    response_model=InstitutionResponse,
    summary="Upload or replace an institution's logo",
    description=(
        "Send the image itself as the body, not multipart. What it is gets read from its "
        "first bytes, not from `Content-Type` or a file name: SVG, PNG, JPEG or WebP, "
        "at most 2 MB."
    ),
    responses={
        **_404,
        413: {"description": "Larger than 2 MB"},
        422: {"description": "Not an image of a supported format"},
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {mime: {} for mime in dict.fromkeys(LOGO_MIME_BY_SUFFIX.values())},
        }
    },
)
async def set_institution_logo(
    institution_id: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> InstitutionResponse:
    content = await read_body(request, MAX_LOGO_BYTES, logo_too_large())
    return _found(await InstitutionService(session).set_logo(institution_id, content))


@router.delete(
    "/{institution_id}/logo",
    status_code=204,
    summary="Remove an institution's logo",
    description="Also succeeds when there is no logo.",
    responses=_404,
)
async def delete_institution_logo(
    institution_id: int,
    session: AsyncSession = Depends(get_session),
) -> None:
    if not await InstitutionService(session).clear_logo(institution_id):
        raise _not_found()


@router.delete(
    "/{institution_id}",
    status_code=204,
    summary="Delete an institution",
    description="Accounts linked to it stay, without an institution.",
    responses=_404,
)
async def delete_institution(
    institution_id: int,
    session: AsyncSession = Depends(get_session),
) -> None:
    if not await InstitutionService(session).delete(institution_id):
        raise _not_found()
