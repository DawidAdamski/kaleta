# SPDX-License-Identifier: AGPL-3.0-or-later
"""SQLAlchemy session event listeners that auto-record DML changes.

Strategy:
- before_flush  : capture UPDATE old-values (via attr history) and DELETE full rows while
                  objects are still in memory; store INSERT objects + pre-serialised data
                  so we don't need to access expired attributes later.
- after_flush_postexec : IDs are now populated on inserted objects; create AuditLog rows
                         and add them to the session (flushed on commit).
- after_commit  : trim the table to MAX_AUDIT_ENTRIES via a separate sync connection.
- after_rollback: clear any pending audit state so it doesn't bleed into the next txn.

Module-level imports ensure AuditLog is registered in Base.metadata at startup.
"""

from __future__ import annotations

import datetime
import enum
import json
import logging
from decimal import Decimal
from typing import Any

from sqlalchemy import event
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session, UOWTransaction

from kaleta.db.base import Base
from kaleta.db.tenant_context import current_tenant
from kaleta.models.audit_log import AuditLog  # registers table in Base.metadata

log = logging.getLogger(__name__)

# Tables we never audit (prevents infinite recursion and noise).
# ``user_mfa`` is skipped because auditing it would copy the decrypted TOTP
# secret into ``audit_log`` in plain text, which is the one place the
# encrypted column exists to keep it out of. ``notification_preferences`` is
# skipped for the same reason (a member's SMTP password and webhook URL);
# ``notifications`` and their receipts are bookkeeping the hourly reminder job
# writes with nobody signed in, not changes anyone made to the ledger.
# ``member_preferences`` is how the app looks to one member (a dashboard drag
# writes it), not a change to the ledger either.
_SKIP_TABLES: frozenset[str] = frozenset(
    {
        "audit_log",
        "app_events",
        "member_preferences",
        "user_mfa",
        "notification_preferences",
        "notifications",
        "notification_receipts",
        # A withdrawn report must be gone for good, its words with it (docs/privacy.md).
        "bug_reports",
    }
)


# ── Serialisation helpers ─────────────────────────────────────────────────────


def _jsonify(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, datetime.datetime):
        return val.isoformat()
    if isinstance(val, datetime.date):
        return val.isoformat()
    if isinstance(val, Decimal):
        return str(val)
    if isinstance(val, enum.Enum):
        return val.value
    return val


def _serialize(obj: Any) -> dict[str, Any]:
    try:
        return {c.name: _jsonify(getattr(obj, c.name, None)) for c in obj.__table__.columns}
    except Exception:
        return {}


def _acting_member() -> int | None:
    """The household member this change is attributed to, when one is acting."""
    ctx = current_tenant()
    return ctx.member_user_id if ctx is not None else None


def _is_auditable(obj: Any) -> bool:
    return isinstance(obj, Base) and getattr(obj, "__tablename__", None) not in _SKIP_TABLES


# ── Event listeners ───────────────────────────────────────────────────────────


@event.listens_for(Session, "before_flush")
def _before_flush(session: Session, flush_ctx: UOWTransaction, instances: Any) -> None:
    for obj in session.new:
        if not _is_auditable(obj):
            continue
        # Serialise now while attributes are in memory; id is None — filled post-flush.
        session.info.setdefault("_audit_inserts", []).append((obj, _serialize(obj)))

    for obj in session.dirty:
        if not _is_auditable(obj):
            continue
        insp = sa_inspect(obj)
        old: dict[str, Any] = {}
        new: dict[str, Any] = {}
        # Only audit column-mapped attributes. Iterating ``insp.attrs`` would
        # also include relationships (e.g. ``Transaction.tags``) whose history
        # values are ORM instances that can't be JSON-serialised.
        for col_attr in insp.mapper.column_attrs:
            attr = insp.attrs[col_attr.key]
            hist = attr.history
            if not hist.has_changes():
                continue
            if hist.deleted:
                old[attr.key] = _jsonify(hist.deleted[0])
            if hist.added:
                new[attr.key] = _jsonify(hist.added[0])
        if old or new:
            identity = insp.identity
            session.info.setdefault("_audit_updates", []).append(
                {
                    "table_name": obj.__tablename__,
                    "record_id": identity[0] if identity else None,
                    "old_data": json.dumps(old),
                    "new_data": json.dumps(new),
                }
            )

    for obj in session.deleted:
        if not _is_auditable(obj):
            continue
        insp = sa_inspect(obj)
        identity = insp.identity
        session.info.setdefault("_audit_deletes", []).append(
            {
                "table_name": obj.__tablename__,
                "record_id": identity[0] if identity else None,
                "old_data": json.dumps(_serialize(obj)),
            }
        )


@event.listens_for(Session, "after_flush_postexec")
def _after_flush_postexec(session: Session, flush_ctx: UOWTransaction) -> None:
    entries: list[AuditLog] = []

    for obj, data in session.info.pop("_audit_inserts", []):
        record_id = getattr(obj, "id", None)  # PK survives attribute expiry
        data["id"] = record_id
        entries.append(
            AuditLog(
                operation="INSERT",
                table_name=obj.__tablename__,
                record_id=record_id,
                old_data=None,
                new_data=json.dumps(data),
            )
        )

    entries.extend(
        AuditLog(operation="UPDATE", **d) for d in session.info.pop("_audit_updates", [])
    )
    entries.extend(
        AuditLog(operation="DELETE", **d) for d in session.info.pop("_audit_deletes", [])
    )

    member = _acting_member()
    for entry in entries:
        entry.user_id = member
        session.add(entry)


@event.listens_for(Session, "after_rollback")
def _after_rollback(session: Session) -> None:
    session.info.pop("_audit_inserts", None)
    session.info.pop("_audit_updates", None)
    session.info.pop("_audit_deletes", None)


async def record_auth_event(
    session: AsyncSession,
    *,
    event: str,
    username: str | None = None,
    success: bool,
    commit: bool = True,
) -> None:
    """Write a login/logout audit row (not tied to ORM DML).

    ``commit=False`` leaves the row for the caller's own commit, so an event
    that records a change can be written in the same transaction as the change
    itself rather than in one that might not happen.
    """
    payload = json.dumps({"event": event, "username": username, "success": success})
    session.add(
        AuditLog(
            operation="AUTH",
            table_name="session",
            record_id=None,
            old_data=None,
            new_data=payload,
            user_id=_acting_member(),
        )
    )
    if commit:
        await session.commit()


async def record_token_event(
    session: AsyncSession,
    *,
    event: str,
    label: str,
) -> None:
    """Write an API token create/revoke audit row."""
    payload = json.dumps({"event": event, "label": label})
    session.add(
        AuditLog(
            operation="AUTH",
            table_name="api_token",
            record_id=None,
            old_data=None,
            new_data=payload,
            user_id=_acting_member(),
        )
    )
    await session.commit()
