# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ready-made sets of categories: what there is, what one would add, and adding it."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_member_language, get_session
from kaleta.i18n.catalog import translate
from kaleta.schemas.category_template import (
    CategoryTemplateResponse,
    TemplateApplyResult,
    TemplatePreviewResult,
    TemplateSelections,
)
from kaleta.services.category_template_service import CategoryTemplateService

_404: dict[int | str, dict[str, Any]] = {404: {"description": "No template has that key"}}
_LANGUAGE = " Names are in the language of this browser session, and in English for a bearer token."

router = APIRouter(prefix="/category-templates", tags=["Categories"])


@router.get(
    "/",
    response_model=list[CategoryTemplateResponse],
    summary="List category templates",
    description="Every template, in the order a picker shows them." + _LANGUAGE,
)
async def list_category_templates(
    language: str = Depends(get_member_language),
    _session: AsyncSession = Depends(get_session),
) -> list[CategoryTemplateResponse]:
    return [
        CategoryTemplateResponse(
            key=template.key,
            name=template.display_name(language),
            description=translate(language, f"categories.template_desc_{template.key}"),
            repeatable=template.repeatable,
        )
        for template in CategoryTemplateService.list()
    ]


@router.post(
    "/preview",
    response_model=TemplatePreviewResult,
    summary="Preview category templates",
    description=(
        "What applying the picked templates would add, and what is there already. "
        "Changes nothing." + _LANGUAGE
    ),
    responses=_404,
)
async def preview_category_templates(
    data: TemplateSelections,
    language: str = Depends(get_member_language),
    session: AsyncSession = Depends(get_session),
) -> TemplatePreviewResult:
    return await CategoryTemplateService(session).preview(data.selections, language=language)


@router.post(
    "/apply",
    response_model=TemplateApplyResult,
    summary="Apply category templates",
    description=(
        "Adds the categories of the picked templates that are missing, all or none. "
        "Doing it again adds nothing." + _LANGUAGE
    ),
    responses=_404,
)
async def apply_category_templates(
    data: TemplateSelections,
    language: str = Depends(get_member_language),
    session: AsyncSession = Depends(get_session),
) -> TemplateApplyResult:
    return await CategoryTemplateService(session).apply(data.selections, language=language)
