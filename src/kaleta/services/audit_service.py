# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import enum
import json
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Any

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.db.base import Base
from kaleta.exceptions import ConflictError, NotFoundError
from kaleta.models.audit_log import MAX_AUDIT_ENTRIES, AuditLog
from kaleta.services.member_name_service import MemberNameService

if TYPE_CHECKING:
    from sqlalchemy import Table

#: The operations a revert knows how to undo; ``AUTH`` rows are a record, not a change.
_REVERTIBLE = frozenset({"INSERT", "UPDATE", "DELETE"})


@dataclass(frozen=True)
class AuditEntryDisplay:
    """Audit log row prepared for the settings history tab."""

    id: int
    timestamp: datetime
    operation: str
    table_name: str
    record_id: int | None
    reverted: bool
    changed_fields: tuple[str, ...]
    #: The member who made the change; ``None`` when nobody is recorded.
    user_id: int | None = None


@dataclass(frozen=True)
class AuditHistoryEntry:
    """One change for the history page, with the member's name when it says whose."""

    entry: AuditEntryDisplay
    #: ``None`` outside a household, where every change is the member's own.
    member_name: str | None


@dataclass(frozen=True)
class AuditHistory:
    """The history page: the newest changes, and whether to say who made them."""

    entries: list[AuditHistoryEntry]
    household: bool
    max_entries: int


class AuditService:
    MAX_ENTRIES = MAX_AUDIT_ENTRIES

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_entries(self, limit: int = MAX_AUDIT_ENTRIES) -> list[AuditLog]:
        result = await self.session.execute(
            select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
        )
        entries = list(result.scalars())

        # Trim: if we filled the limit, older entries exist — delete them now.
        if len(entries) == limit:
            oldest_kept_id = entries[-1].id
            await self.session.execute(delete(AuditLog).where(AuditLog.id < oldest_kept_id))
            await self.session.commit()

        return entries

    async def list_for_display(self, limit: int = MAX_AUDIT_ENTRIES) -> list[AuditEntryDisplay]:
        """Return audit entries with parsed change metadata for UI rendering."""
        entries = await self.list_entries(limit)
        return [self._to_display(entry) for entry in entries]

    async def history(self) -> AuditHistory:
        """The newest entries; a household's entries carry the name of who made each."""
        entries = await self.list_for_display()
        names = await MemberNameService(self.session).names()
        # Alone, every change is the member's own; a household says whose.
        household = MemberNameService.is_household(names)
        return AuditHistory(
            entries=[
                AuditHistoryEntry(
                    entry=entry,
                    member_name=(
                        names.get(entry.user_id)
                        if household and entry.user_id is not None
                        else None
                    ),
                )
                for entry in entries
            ],
            household=household,
            max_entries=self.MAX_ENTRIES,
        )

    @staticmethod
    def changed_field_names(entry: AuditLog) -> tuple[str, ...]:
        """Parse UPDATE ``old_data`` JSON and return changed field names."""
        if entry.operation != "UPDATE":
            return ()
        try:
            keys = list(json.loads(entry.old_data or "{}").keys())
        except json.JSONDecodeError:
            return ()
        return tuple(keys)

    @classmethod
    def _to_display(cls, entry: AuditLog) -> AuditEntryDisplay:
        return AuditEntryDisplay(
            id=entry.id,
            timestamp=entry.timestamp,
            operation=entry.operation,
            table_name=entry.table_name,
            record_id=entry.record_id,
            reverted=entry.reverted,
            changed_fields=cls.changed_field_names(entry),
            user_id=entry.user_id,
        )

    async def last_changed_by(self, table_name: str, record_id: int) -> int | None:
        """The member behind the newest recorded change of one row, if anyone is recorded."""
        result = await self.session.execute(
            select(AuditLog.user_id)
            .where(AuditLog.table_name == table_name, AuditLog.record_id == record_id)
            .order_by(AuditLog.id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def revert(self, audit_id: int) -> None:
        """Undo one recorded change.

        Raises ``NotFoundError`` for an entry the history does not hold and
        ``ConflictError`` for one already undone, one that records no change
        (sign-ins, tokens), or one the data no longer allows to undo (the row
        it restores is back, or a row it points at is gone).
        """
        entry = await self.session.get(AuditLog, audit_id)
        if entry is None:
            raise NotFoundError(
                f"History entry {audit_id} not found.",
                message_key="errors.audit.not_found",
                params={"audit_id": audit_id},
            )
        if entry.reverted:
            raise ConflictError(
                f"History entry {audit_id} is already reverted.",
                code="already_reverted",
                message_key="errors.audit.already_reverted",
                params={"audit_id": audit_id},
            )
        table = Base.metadata.tables.get(entry.table_name)
        if table is None or entry.operation not in _REVERTIBLE:
            raise ConflictError(
                f"History entry {audit_id} records no change that can be reverted.",
                code="not_revertible",
                message_key="errors.audit.not_revertible",
                params={"audit_id": audit_id},
            )

        try:
            await self._undo(entry, table)
            entry.reverted = True
            await self.session.commit()
        except SQLAlchemyError as exc:
            await self.session.rollback()
            raise ConflictError(
                f"History entry {audit_id} can no longer be reverted.",
                code="revert_failed",
                message_key="errors.audit.revert_failed",
                params={"audit_id": audit_id},
            ) from exc

    async def _undo(self, entry: AuditLog, table: Table) -> None:
        if entry.operation == "INSERT":
            # Revert: delete the record that was inserted
            await self.session.execute(delete(table).where(table.c.id == entry.record_id))
        elif entry.operation == "DELETE":
            # Revert: re-insert the deleted record with its original data
            data = self._restored_values(table, json.loads(entry.old_data or "{}"))
            await self.session.execute(table.insert().values(**data))
        elif entry.operation == "UPDATE":
            # Revert: restore the old field values
            data = self._restored_values(table, json.loads(entry.old_data or "{}"))
            if data and entry.record_id is not None:
                await self.session.execute(
                    table.update().where(table.c.id == entry.record_id).values(**data)
                )

    @staticmethod
    def _restored_values(table: Table, data: dict[str, Any]) -> dict[str, Any]:
        """The snapshot's values as the columns take them back.

        ``kaleta.db.audit`` wrote dates, amounts and enums as JSON strings; the
        driver wants the Python values. A column dropped since is left out.
        """
        restored: dict[str, Any] = {}
        for key, value in data.items():
            column = table.c.get(key)
            if column is None:
                continue
            restored[key] = AuditService._column_value(column.type, value)
        return restored

    @staticmethod
    def _column_value(column_type: Any, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        try:
            python_type = column_type.python_type
        except NotImplementedError:
            return value
        try:
            if issubclass(python_type, datetime):
                return datetime.fromisoformat(value)
            if issubclass(python_type, date):
                return date.fromisoformat(value)
            if issubclass(python_type, Decimal):
                return Decimal(value)
            if issubclass(python_type, enum.Enum):
                return python_type(value)
        except (ValueError, InvalidOperation):
            return value
        return value

    async def clear(self) -> None:
        await self.session.execute(delete(AuditLog))
        await self.session.commit()
