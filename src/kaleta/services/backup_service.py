# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import asyncio
import base64
import binascii
import io
import json
import zipfile
import zlib
from datetime import UTC, date, datetime
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any, NoReturn, cast

from sqlalchemy import (
    ColumnElement,
    Date,
    DateTime,
    LargeBinary,
    Numeric,
    column,
    delete,
    insert,
    inspect,
    select,
)
from sqlalchemy.engine import Result
from sqlalchemy.exc import StatementError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.type_api import TypeDecorator, TypeEngine

import kaleta.models  # noqa: F401 — register every table on Base.metadata
from kaleta.db.base import Base
from kaleta.db.blind_index import with_blind_indexes
from kaleta.db.tenant_context import current_tenant
from kaleta.db.types import EncryptedJSON, EncryptedText
from kaleta.exceptions import ValidationError

_BACKUP_VERSION = "1"
#: A ZIP starts with a local file header, or with the end record when it is empty.
_ZIP_MAGIC = (b"PK\x03\x04", b"PK\x05\x06")
#: The largest backup file a restore takes, as uploaded.
MAX_RESTORE_BYTES = 100 * 1024 * 1024
#: The most its files may unpack to, counted as they are unpacked. A transaction
#: takes about 620 bytes in a backup (the seeded demo: 1,544 of them in 956 kB), so
#: this holds about 400,000, decades of a busy household's ledger, while a lying
#: archive cannot take more than this much memory.
MAX_RESTORE_UNPACKED_BYTES = 256 * 1024 * 1024
#: ``metadata.json`` is a few hundred bytes; it is read before anything is checked.
_MAX_METADATA_BYTES = 64 * 1024
_UNPACK_CHUNK = 1024 * 1024
#: Kaleta writes deflate; stored is what a hand-made archive may use. bzip2 and
#: lzma are refused rather than unpacked.
_READABLE_METHODS = frozenset({zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED})
_ENCRYPTED_FLAG = 0x1


@lru_cache(maxsize=1)
def _current_alembic_revision() -> str:
    """Return the alembic head revision for the installed code."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    alembic_ini = Path(__file__).resolve().parents[3] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    script = ScriptDirectory.from_config(cfg)
    head = script.get_current_head()
    if head is None:
        raise ValidationError("No alembic head revision found")
    return head


#: What a backup carries and a restore writes: the family's own data. An allow-list,
#: so that a new table is left out until someone decides it belongs here (a test
#: holds every table of the metadata to this list or to ``KEPT_TABLES``).
RESTORABLE_TABLES: frozenset[str] = frozenset(
    {
        "accounts",
        "assets",
        "audit_log",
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
        "notification_receipts",
        "notification_settings",
        "notifications",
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
        "transaction_tags",
        "transactions",
        "yearly_plans",
    }
)

#: What a restore never touches, and why. The owner decided (plan spa-identity-wave-a,
#: M2) that a restore brings back the family's data and nothing about who may get in:
#: any member may restore, and an old or doctored file must not bring back a revoked
#: token, a password hash or a session watermark, nor remove a member's second factor.
#: The download leaves them out too: a file that cannot restore them gains nothing from
#: carrying their hashes and ciphertext.
KEPT_TABLES: dict[str, str] = {
    "users": "logins: password hashes, e-mail addresses, the session watermark",
    "api_tokens": "bearer tokens",
    "user_mfa": "second factors and their recovery codes",
    "member_preferences": "one member's own settings, not the family's data",
    "notification_preferences": "one member's channels, with webhook and SMTP secrets",
    "app_events": "the instance's error events",
    "bug_reports": "a member's own problem reports",
}


def _backup_tables() -> list[str]:
    """Every table of the family's schema, in FK-safe order.

    The family's key block is not among them: it is the registry's
    (``public.tenant_members``), and a restore re-encrypts under the key the
    family already has.
    """
    return [table.name for table in Base.metadata.sorted_tables]


def _restorable_tables() -> list[str]:
    """The tables a backup carries and a restore replaces, in FK-safe order."""
    return [name for name in _backup_tables() if name in RESTORABLE_TABLES]


def _user_columns(table: str) -> list[tuple[str, bool]]:
    """The columns of ``table`` that name a login, and whether they may be empty."""
    return [
        (fk.parent.name, bool(fk.parent.nullable))
        for fk in Base.metadata.tables[table].foreign_keys
        if fk.column.table.name == "users"
    ]


def _attach_to_known_logins(
    table: str, rows: list[dict[str, Any]], known: set[int]
) -> list[dict[str, Any]]:
    """Rows that name a login this family does not have lose it.

    Logins are not restored, so a backup from another family or install names
    people who are not here: an optional reference becomes empty, and a row that
    cannot be without one (a member's receipt of a reminder) is left out.
    """
    columns = _user_columns(table)
    if not columns:
        return rows
    kept: list[dict[str, Any]] = []
    for row in rows:
        fixed = dict(row)
        orphan = False
        for name, nullable in columns:
            value = fixed.get(name)
            if value is None or value in known:
                continue
            if nullable:
                fixed[name] = None
            else:
                orphan = True
        if not orphan:
            kept.append(fixed)
    return kept


def _is_user_text(col_type: TypeEngine[Any]) -> bool:
    """A column ``hosted-field-encryption`` encrypts under the account's data key.

    These travel through a backup as plaintext (plan §6: the export is the
    unlocked session's plaintext, a restore re-encrypts on insert), unlike an
    ``EncryptedString`` secret, which stays ciphertext.
    """
    return isinstance(col_type, (EncryptedText, EncryptedJSON))


def _export_columns(table_name: str) -> list[ColumnElement[Any]]:
    """The ``SELECT`` list of one table's export.

    Untyped columns come back raw, as ``SELECT *`` did — no type decorator
    runs, so an ``EncryptedString`` stays ciphertext. User text is selected
    with its type, which decrypts it.
    """
    table = Base.metadata.tables[table_name]
    return [
        column(col.name, col.type) if _is_user_text(col.type) else column(col.name)
        for col in table.columns
    ]


def _serialize(val: object) -> object:
    if isinstance(val, Decimal):
        return str(val)
    if isinstance(val, (date, datetime)):
        return val.isoformat()
    if isinstance(val, (bytes, bytearray, memoryview)):
        # Encrypted columns (kaleta.db.types.EncryptedString) are BLOBs, and a
        # BLOB is not JSON. Base64 keeps the ciphertext byte-exact through the
        # export; it stays ciphertext, so a backup never carries a readable
        # secret. Restoring into an install with a different KALETA_SECRET_KEY
        # will not decrypt it — the same trade the key derivation already makes.
        return base64.b64encode(bytes(val)).decode("ascii")
    return val


def _storage_type(col_type: TypeEngine[Any]) -> TypeEngine[Any]:
    """Peel decorators off a column type to reach what the database actually stores."""
    seen = col_type
    while isinstance(seen, TypeDecorator):
        seen = seen.impl_instance
    return seen


def _deserialize_value(val: object, col_type: TypeEngine[Any]) -> object:
    """Convert JSON-scalar values back to driver-friendly Python types (asyncpg-safe)."""
    if val is None:
        return None
    if _is_user_text(col_type):
        # Plaintext from the export; the column type encrypts it on insert.
        return val
    if isinstance(_storage_type(col_type), LargeBinary):
        if isinstance(val, str):
            try:
                return base64.b64decode(val, validate=True)
            except (binascii.Error, ValueError) as exc:
                # A hand-edited or truncated file: the sentence every other
                # malformed-backup path gives, not a `binascii` repr the owner
                # can do nothing with.
                msg = "Invalid backup: a binary column is not valid base64"
                raise ValidationError(msg, message_key="errors.data.backup_damaged") from exc
        if not isinstance(val, bytes):
            # A number or a list where base64 belongs. Passing it to the
            # driver would come back as a `DBAPIError` repr, for the same
            # reason and with the same remedy as the arm above.
            msg = "Invalid backup: a binary column is not a base64 string"
            raise ValidationError(msg, message_key="errors.data.backup_damaged")
        return val
    if isinstance(col_type, DateTime):
        if isinstance(val, str):
            parsed = datetime.fromisoformat(val)
            if not col_type.timezone and parsed.tzinfo is not None:
                return parsed.replace(tzinfo=None)
            return parsed
        return val
    if isinstance(col_type, Date):
        if isinstance(val, str):
            # Accept plain dates; tolerate accidental datetime ISO by taking the date part.
            return date.fromisoformat(val[:10])
        return val
    if isinstance(col_type, Numeric):
        if isinstance(val, Decimal):
            return val
        return Decimal(str(val))
    return val


def _deserialize_row(table_name: str, row: dict[str, Any]) -> dict[str, Any]:
    table = Base.metadata.tables[table_name]
    prepared: dict[str, Any] = {}
    for key, val in row.items():
        column = table.columns.get(key)
        if column is None:
            prepared[key] = val
            continue
        prepared[key] = _deserialize_value(val, column.type)
    return prepared


def _payload(table: str, cols: list[str], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rows as the insert takes them; a row the export could not have written is refused."""
    try:
        return [
            {c: prepared[c] for c in cols}
            for prepared in (
                with_blind_indexes(table, _deserialize_row(table, row)) for row in rows
            )
        ]
    except (KeyError, ValueError, TypeError, ArithmeticError) as exc:
        # Rows with other columns than the first, a date or amount that does not
        # read. The type only: the message would quote the value.
        _refuse(
            f"Invalid backup: a row of {table} cannot be read ({type(exc).__name__}).",
            "backup_damaged",
        )


def _refuse(message: str, key: str, **params: object) -> NoReturn:
    raise ValidationError(message, message_key=f"errors.data.{key}", params=params or None)


def _read_archive(data: bytes, tables: list[str]) -> dict[str, list[dict[str, Any]]]:
    """The rows of every table in a backup ZIP, after checking what the file is.

    Every way a file can fail to be a backup of this version is a ValidationError.
    The type is read from the first bytes. Members are unpacked in chunks and the
    bytes really unpacked are counted, so a member that lies about its size cannot
    fill the memory; only the two methods Kaleta writes are read. Synchronous: the
    caller runs it in a thread.
    """
    if not data.startswith(_ZIP_MAGIC):
        _refuse("The file is not a ZIP archive.", "backup_not_zip")
    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            members = {info.filename: info for info in zf.infolist()}
            meta_info = members.get("metadata.json")
            if meta_info is None:
                _refuse("Invalid backup: missing metadata.json", "backup_missing_metadata")
            budget = _Budget(MAX_RESTORE_UNPACKED_BYTES)
            meta = json.loads(_unpack(zf, meta_info, budget, limit=_MAX_METADATA_BYTES))
            if not isinstance(meta, dict):
                _refuse("Invalid backup: metadata.json is not an object", "backup_damaged")
            _check_metadata(meta)
            table_data: dict[str, list[dict[str, Any]]] = {}
            for table in tables:
                info = members.get(f"{table}.json")
                rows = [] if info is None else json.loads(_unpack(zf, info, budget))
                if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
                    _refuse(f"Invalid backup: {table}.json is not a list of rows", "backup_damaged")
                table_data[table] = rows
    except (zipfile.BadZipFile, zipfile.LargeZipFile, EOFError):
        _refuse("The file is not a readable ZIP archive.", "backup_not_zip")
    except (NotImplementedError, RuntimeError, zlib.error, OSError):
        # An unknown method, an encrypted member, a broken stream.
        _refuse("Invalid backup: a file in it cannot be unpacked.", "backup_damaged")
    except (ValueError, RecursionError):
        # Broken JSON (JSONDecodeError is a ValueError), text that is not UTF-8,
        # a number too long to read, nesting too deep.
        _refuse("Invalid backup: a file in it is not valid JSON.", "backup_damaged")
    return table_data


class _Budget:
    """What is left of the unpacked bytes a restore may hold."""

    def __init__(self, left: int) -> None:
        self.left = left

    def spend(self, size: int) -> None:
        self.left -= size
        if self.left < 0:
            limit_mb = MAX_RESTORE_UNPACKED_BYTES // (1024 * 1024)
            _refuse(
                f"The backup unpacks to more than {limit_mb} MB.",
                "backup_too_large_unpacked",
                limit_mb=limit_mb,
            )


def _unpack(
    zf: zipfile.ZipFile, info: zipfile.ZipInfo, budget: _Budget, *, limit: int | None = None
) -> bytes:
    """One member, counted as it is unpacked: what it declares is not trusted."""
    if info.compress_type not in _READABLE_METHODS or info.flag_bits & _ENCRYPTED_FLAG:
        _refuse(f"Invalid backup: {info.filename} cannot be unpacked.", "backup_damaged")
    chunks: list[bytes] = []
    size = 0
    with zf.open(info) as member:
        while chunk := member.read(_UNPACK_CHUNK):
            size += len(chunk)
            budget.spend(len(chunk))
            if limit is not None and size > limit:
                _refuse(f"Invalid backup: {info.filename} is too large.", "backup_damaged")
            chunks.append(chunk)
    return b"".join(chunks)


def _check_metadata(meta: dict[str, Any]) -> None:
    if str(meta.get("version")) != _BACKUP_VERSION:
        _refuse(
            f"Unsupported backup version: {meta.get('version')} (expected {_BACKUP_VERSION})",
            "backup_version",
            version=str(meta.get("version")),
        )
    backup_revision = meta.get("alembic_revision")
    if not backup_revision:
        _refuse(
            "Backup is missing alembic_revision; refuse restore to avoid "
            "silent data loss. Re-export from a current Kaleta version.",
            "backup_revision_missing",
        )
    current_revision = _current_alembic_revision()
    if str(backup_revision) != current_revision:
        _refuse(
            f"Backup schema revision {backup_revision!r} does not match "
            f"this app ({current_revision!r}). Migrate the backup before "
            "restoring (not yet supported).",
            "backup_revision_mismatch",
        )


class BackupService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    @staticmethod
    def export_filename() -> str:
        """Return a timestamped ZIP filename for backup downloads."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"kaleta_backup_{timestamp}.zip"

    async def export(self) -> bytes:
        """Dump the family's data (``RESTORABLE_TABLES``) to JSON and package it as a ZIP."""
        tables = _restorable_tables()
        buf = io.BytesIO()
        meta: dict[str, Any] = {
            "version": _BACKUP_VERSION,
            "alembic_revision": _current_alembic_revision(),
            "exported_at": datetime.now(UTC).isoformat(),
            "tables": {},
        }

        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for table in tables:
                # Selected from the Table object, not from a string: the
                # schema translate map then puts a hosted tenant's schema on
                # it. See `_export_columns` for which values come back raw.
                result: Result[Any] = await self.session.execute(
                    select(*_export_columns(table)).select_from(Base.metadata.tables[table])
                )
                columns = list(result.keys())
                rows = [
                    {col: _serialize(val) for col, val in zip(columns, row, strict=False)}
                    for row in result.fetchall()
                ]
                meta["tables"][table] = len(rows)
                zf.writestr(f"{table}.json", json.dumps(rows, ensure_ascii=False, indent=2))

            zf.writestr("metadata.json", json.dumps(meta, ensure_ascii=False, indent=2))

        return buf.getvalue()

    async def restore(self, data: bytes) -> dict[str, int]:
        """Replace the family's data with the contents of a backup ZIP.

        Only ``RESTORABLE_TABLES``: logins, tokens, second factors and each member's
        own settings stay as they are, and the file's rows for them are ignored.
        Returns a mapping of table name → number of rows restored.
        Raises ValidationError for invalid/incompatible backups, a file that is not
        a ZIP among them, and leaves the data as it was.
        """
        tables = _restorable_tables()
        # Unpacking and parsing take seconds on a large file; the event loop must not wait.
        table_data = await asyncio.to_thread(_read_archive, data, tables)
        users = Base.metadata.tables["users"]
        known = set((await self.session.execute(select(users.c.id))).scalars())
        table_data = {
            table: _attach_to_known_logins(table, rows, known) for table, rows in table_data.items()
        }

        try:
            # Clear every restorable table so restore never leaves a hybrid state.
            for table in reversed(tables):
                await self.session.execute(delete(Base.metadata.tables[table]))

            # Build a map of known columns per table from the live schema.
            # run_sync is required because SQLAlchemy's inspect() is synchronous.
            conn = await self.session.connection()
            # Reflection does not go through the translate map; name the
            # tenant's schema outright (``None`` on a single-tenant install).
            tenant = current_tenant()
            schema = tenant.schema if tenant is not None else None
            schema_cols: dict[str, set[str]] = {}
            for _t in tables:

                def _column_names(sync_conn: Any, table_name: str = _t) -> set[str]:
                    return {
                        cast(str, col["name"])
                        for col in inspect(sync_conn).get_columns(table_name, schema=schema)
                    }

                schema_cols[_t] = await conn.run_sync(_column_names)

            counts: dict[str, int] = {}
            for table in tables:
                rows = table_data.get(table, [])
                if rows:
                    allowed = schema_cols[table]
                    for row in rows:
                        unknown = sorted(set(row) - allowed)
                        if unknown:
                            _refuse(
                                f"Backup for {table} has unknown columns: {', '.join(unknown)}",
                                "backup_unknown_columns",
                                table=table,
                                columns=", ".join(unknown),
                            )
                    cols = list(rows[0].keys())
                    if not cols:
                        counts[table] = 0
                        continue
                    # Core insert applies dialect bind processors (Decimal/date/datetime).
                    table_obj = Base.metadata.tables[table]
                    payload = _payload(table, cols, rows)
                    await self.session.execute(insert(table_obj), payload)
                counts[table] = len(rows)

            await self.session.commit()
            return counts
        except StatementError as exc:
            await self.session.rollback()
            # The type only: the statement in the message holds the backup's values.
            cause = exc.orig if exc.orig is not None else exc
            raise ValidationError(
                f"The backup's rows do not fit this database ({type(cause).__name__}).",
                message_key="errors.data.backup_rows_rejected",
            ) from None
        except Exception:
            await self.session.rollback()
            raise
