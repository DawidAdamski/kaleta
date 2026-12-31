# SPDX-License-Identifier: AGPL-3.0-or-later
"""The family's change history (Settings → History)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

__all__ = ["AuditEntryResponse", "AuditHistoryResponse"]


class AuditEntryResponse(BaseModel):
    id: int
    timestamp: datetime
    #: ``INSERT``, ``UPDATE`` or ``DELETE``; ``AUTH`` for a sign-in or token event.
    operation: str
    table_name: str
    record_id: int | None
    reverted: bool
    #: Not reverted yet, and a change to the family's ledger data, not to members or access.
    revertible: bool
    #: The names of the fields an ``UPDATE`` changed; empty for the other operations.
    changed_fields: list[str]
    #: Who made the change, in a household only; ``null`` for a family of one.
    member_name: str | None = None


class AuditHistoryResponse(BaseModel):
    entries: list[AuditEntryResponse]
    #: More than one member: the page shows who made each change.
    household: bool
    #: How many entries the history keeps; older ones are dropped.
    max_entries: int = Field(ge=1)
