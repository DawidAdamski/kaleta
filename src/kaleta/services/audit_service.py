# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import enum
import json
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Any

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError, StatementError
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.db.base import Base
from kaleta.exceptions import ConflictError, NotFoundError, TenantLockedError
from kaleta.models.audit_log import MAX_AUDIT_ENTRIES, AuditLog
from kaleta.services.member_name_service import MemberNameService

if TYPE_CHECKING:
    from sqlalchemy import Table

#: The operations a revert knows how to undo; ``AUTH`` rows are a record, not a change.
_REVERTIBLE = frozenset({"INSERT", "UPDATE", "DELETE"})

#: The tables whose changes a member may revert: the family's money and plans.
#: An allow-list on purpose. Members, tokens, two-factor, preferences, notification
#: channels and the history itself hold who may do what; reverting one of their rows
#: would undo a revocation or a removal without the step-up those changes need. A
#: new table stays out until someone decides it is ledger data.
REVERTIBLE_TABLES: frozenset[str] = frozenset(
    {
        "accounts",
        "assets",
        "budgets",
        "categories",
        "categorisation_rules",
        "counterparties",
        "credit_card_profiles",
        "currency_rates",
        "dismissed_candidate_patterns",
        "dismissed_payee_merges",
        "dismissed_transfer_pairs",
        "gift_cells",
        "gift_occasions",
        "gift_people",
        "holding_purchases",
        "holding_valuations",
        "holdings",
        "import_rules",
        "import_runs",
        "institutions",
        "irregular_items",
        "irregular_suggestion_dismissals",
        "loan_profiles",
        "monthly_readiness",
        "payee_auto_merges",
        "payee_identities",
        "payees",
        "personal_loan_repayments",
        "personal_loans",
        "planned_occurrence_skips",
        "planned_transactions",
        "reserve_funds",
        "saved_reports",
        "subscriptions",
        "tags",
        "transaction_splits",
        "transactions",
        "yearly_plans",
    }
)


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


def _rows(result: Any) -> int:
    """How many rows a DML statement touched (``CursorResult.rowcount``)."""
    return int(getattr(result, "rowcount", 0) or 0)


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
        table = self._revertible_table(entry.table_name, entry.operation)
        if table is None:
            raise ConflictError(
                f"History entry {audit_id} records no change that can be reverted.",
                code="not_revertible",
                message_key="errors.audit.not_revertible",
                params={"audit_id": audit_id},
            )

        try:
            changed = await self._undo(entry, table)
        except SQLAlchemyError as exc:
            await self.session.rollback()
            if isinstance(exc, StatementError) and isinstance(exc.orig, TenantLockedError):
                # Locked data is a 423, not a change that cannot be reverted.
                raise
            raise ConflictError(
                f"History entry {audit_id} can no longer be reverted.",
                code="revert_failed",
                message_key="errors.audit.revert_failed",
                params={"audit_id": audit_id},
            ) from exc
        if not changed:
            await self.session.rollback()
            raise ConflictError(
                f"The record of history entry {audit_id} is gone; there is nothing to revert.",
                code="record_gone",
                message_key="errors.audit.record_gone",
                params={"audit_id": audit_id},
            )
        entry.reverted = True
        await self.session.commit()

    @staticmethod
    def _revertible_table(table_name: str, operation: str) -> Table | None:
        """The table a revert may write, or ``None`` when this change is not one to revert."""
        if table_name not in REVERTIBLE_TABLES or operation not in _REVERTIBLE:
            return None
        table = Base.metadata.tables.get(table_name)
        return table if table is not None and "id" in table.c else None

    @classmethod
    def is_revertible(cls, entry: AuditEntryDisplay) -> bool:
        """Whether a revert of this entry would be tried (it may still find the row gone)."""
        return not entry.reverted and (
            cls._revertible_table(entry.table_name, entry.operation) is not None
        )

    async def _undo(self, entry: AuditLog, table: Table) -> bool:
        """Apply the reverse of ``entry``; false when the row it is about is gone."""
        if entry.operation == "DELETE":
            # Revert: re-insert the deleted record with its original data
            data = self._restored_values(table, json.loads(entry.old_data or "{}"))
            await self.session.execute(table.insert().values(**data))
            return True
        if entry.record_id is None:
            return False
        if entry.operation == "INSERT":
            # Revert: delete the record that was inserted
            result = await self.session.execute(delete(table).where(table.c.id == entry.record_id))
            return _rows(result) > 0
        # UPDATE. Revert: restore the old field values
        data = self._restored_values(table, json.loads(entry.old_data or "{}"))
        if not data:
            return True  # nothing it changed is still a column
        result = await self.session.execute(
            table.update().where(table.c.id == entry.record_id).values(**data)
        )
        return _rows(result) > 0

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
