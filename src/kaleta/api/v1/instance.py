# SPDX-License-Identifier: AGPL-3.0-or-later
"""The install a member uses: version, mode, switches, and the debug report."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.auth.privacy_preferences import SessionDiagnostics
from kaleta.i18n import available_languages
from kaleta.schemas.instance import DebugReportResponse, InstanceInfoResponse
from kaleta.services.instance_info_service import InstanceInfoService

router = APIRouter(prefix="/instance", tags=["Instance"])


@router.get(
    "",
    response_model=InstanceInfoResponse,
    summary="What this install is",
    description=(
        "The version, the runtime mode, whether debug, encryption, problem reports and "
        "error events are on, and the languages the pages come in."
    ),
)
async def instance_info(
    _session: AsyncSession = Depends(get_session),
) -> InstanceInfoResponse:
    return InstanceInfoService.info(languages=available_languages())


@router.get(
    "/debug",
    response_model=DebugReportResponse,
    summary="The debug report for an issue",
    description=(
        "Versions, the `KALETA_*` variables set, the settings in force, the keys this "
        "browser session holds (by type only), the member's own feature settings and "
        "the session's last log lines. Secrets are masked by the name they are stored "
        "under. Only while `KALETA_DEBUG` is on; otherwise 404."
    ),
    responses={404: {"description": "Debug is off on this instance"}},
)
async def debug_report(
    response: Response,
    _session: AsyncSession = Depends(get_session),
) -> DebugReportResponse:
    # The log lines and the configuration move; no cache may keep a copy.
    response.headers["Cache-Control"] = "no-store"
    return InstanceInfoService.debug_report(
        storage_keys=SessionDiagnostics.storage_types(),
        feature_flags=SessionDiagnostics.feature_values(),
    )


@router.post(
    "/debug/test-error",
    status_code=204,
    summary="Fail on purpose",
    description=(
        "Answers 500 with an event id, as an unexpected failure does, so the error "
        "tray and the problem report can be tried. Only while `KALETA_DEBUG` is on; "
        "otherwise 404."
    ),
    responses={
        404: {"description": "Debug is off on this instance"},
        500: {"description": "Always, while debug is on"},
    },
)
async def test_error(_session: AsyncSession = Depends(get_session)) -> None:
    InstanceInfoService.raise_test_error()
