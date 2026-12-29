# SPDX-License-Identifier: AGPL-3.0-or-later
"""Carry the dashboard layouts and dismissed suggestions out of NiceGUI's storage files.

NiceGUI kept them per browser, one JSON file each under ``~/.kaleta/nicegui/``
(``storage-user-<id>.json``), beside the member and the family the browser was
signed in to. They belong to the member now (``member_preferences``). At startup,
before the sweep removes old files, every file is read and what it holds is
written for its member, unless the member has that preference already, which
makes a second run change nothing.

When one member has several files, the newest file that has a layout wins, and
the dismissed suggestions of all of them are joined. A file without a member, or
with a family or member that is gone, is skipped. The files are not changed:
their removal belongs to the removal of NiceGUI.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import select

from kaleta.db import AsyncSessionFactory
from kaleta.db.tenant_context import TenantContext, use_tenant
from kaleta.db.tenant_schemas import is_valid_schema_name
from kaleta.models.tenant import TenantStatus
from kaleta.models.user import User
from kaleta.services.dashboard_layout_service import (
    LAYOUT_KEY,
    LEGACY_WIDGETS_KEY,
    DashboardLayout,
)
from kaleta.services.member_preference_service import MemberPreferenceService
from kaleta.services.nicegui_storage_service import NiceguiStorageService
from kaleta.services.tenant_service import TenantService

logger = logging.getLogger(__name__)

__all__ = ["CarryOverResult", "PreferenceCarryOver"]

#: What the session keeps about who is signed in (``kaleta.auth.session``).
_USER_ID = "user_id"
_TENANT_SCHEMA = "tenant_schema"
#: ``kaleta.auth.wizard_preferences.DISMISSED_KEY``; the services may not import auth.
DISMISSED_KEY = "wizard_mentor_dismissed"
_FILE_PATTERN = "storage-user-*.json"


@dataclass
class _Member:
    """What the files of one member hold."""

    layout: list[dict[str, Any]] | None = None
    layout_mtime: float = -1.0
    dismissed: set[str] = field(default_factory=set)
    has_dismissed: bool = False


@dataclass
class CarryOverResult:
    files: int = 0
    skipped_files: int = 0
    written: int = 0
    kept: int = 0


class PreferenceCarryOver:
    """Reads the storage files and writes what they hold into each family's schema."""

    def __init__(self, storage_dir: Path | None = None) -> None:
        self.storage_dir = storage_dir or NiceguiStorageService().storage_dir

    async def run(self) -> CarryOverResult:
        result = CarryOverResult()
        members = self._read_files(result)
        if not members:
            return result
        async with AsyncSessionFactory.public() as registry:
            tenants = await TenantService(registry).list_tenants()
        active = {
            tenant.schema_name: tenant.id
            for tenant in tenants
            if tenant.status is TenantStatus.ACTIVE
        }
        by_schema: dict[str, dict[int, _Member]] = {}
        for (schema, user_id), member in members.items():
            by_schema.setdefault(schema, {})[user_id] = member
        for schema, family in by_schema.items():
            tenant_id = active.get(schema)
            if tenant_id is None:
                logger.info("Carry-over: %d member(s) of a family that is gone", len(family))
                continue
            try:
                with use_tenant(TenantContext(tenant_id=tenant_id, schema=schema)):
                    await self._write_family(family, result)
            except Exception:
                # One family failing does not keep the others from their layouts.
                logger.exception("Carry-over failed in family %s", tenant_id)
        if result.written:
            logger.info(
                "Carried %d dashboard preference(s) over from %d NiceGUI storage file(s)",
                result.written,
                result.files,
            )
        return result

    def _read_files(self, result: CarryOverResult) -> dict[tuple[str, int], _Member]:
        members: dict[tuple[str, int], _Member] = {}
        if not self.storage_dir.is_dir():
            return members
        for path in sorted(self.storage_dir.glob(_FILE_PATTERN)):
            result.files += 1
            try:
                mtime = path.stat().st_mtime
                stored = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                logger.warning("Carry-over: could not read %s", path.name)
                result.skipped_files += 1
                continue
            owner = _owner(stored)
            if owner is None:
                result.skipped_files += 1
                continue
            member = members.setdefault(owner, _Member())
            layout = _layout(stored)
            if layout and mtime > member.layout_mtime:
                member.layout = layout
                member.layout_mtime = mtime
            dismissed = stored.get(DISMISSED_KEY)
            if isinstance(dismissed, list):
                member.has_dismissed = True
                member.dismissed.update(key for key in dismissed if isinstance(key, str))
        return members

    async def _write_family(self, family: dict[int, _Member], result: CarryOverResult) -> None:
        async with AsyncSessionFactory() as session:
            present = set(await session.scalars(select(User.id).where(User.id.in_(list(family)))))
            preferences = MemberPreferenceService(session)
            for user_id, member in family.items():
                if user_id not in present:
                    continue
                if member.layout:
                    await self._keep(preferences, user_id, LAYOUT_KEY, member.layout, result)
                if member.has_dismissed:
                    value = sorted(member.dismissed)
                    await self._keep(preferences, user_id, DISMISSED_KEY, value, result)
            await session.commit()

    @staticmethod
    async def _keep(
        preferences: MemberPreferenceService,
        user_id: int,
        key: str,
        value: Any,
        result: CarryOverResult,
    ) -> None:
        if await preferences.put_if_absent(user_id, key, value):
            result.written += 1
        else:
            result.kept += 1


def _owner(stored: Any) -> tuple[str, int] | None:
    """The family's schema and the member a file belongs to, when it says."""
    if not isinstance(stored, dict):
        return None
    schema, user_id = stored.get(_TENANT_SCHEMA), stored.get(_USER_ID)
    if not isinstance(schema, str) or not is_valid_schema_name(schema):
        return None
    if isinstance(user_id, bool) or not isinstance(user_id, int):
        return None
    return schema, user_id


def _layout(stored: dict[str, Any]) -> list[dict[str, Any]]:
    """The file's layout, cleaned; the id-only list of an older release when it has no other."""
    layout = DashboardLayout.clean(stored.get(LAYOUT_KEY) or [])
    return layout or DashboardLayout.from_widget_ids(stored.get(LEGACY_WIDGETS_KEY))
