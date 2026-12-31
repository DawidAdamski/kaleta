# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import base64
import binascii
import io
import json
import zipfile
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
from sqlalchemy.exc import DBAPIError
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
#: The most its files may unpack to, so a small archive cannot fill the memory.
MAX_RESTORE_UNPACKED_BYTES = 1024 * 1024 * 1024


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


def _backup_tables() -> list[str]:
    """ORM tables in FK-safe order — single source of truth for export/restore.

    The family's key block is not among them: it is the registry's
    (``public.tenant_members``), and a restore re-encrypts under the key the
    family already has.
    """
    return [table.name for table in Base.metadata.sorted_tables]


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
                # A hand-edited or truncated file. The Data tab catches bare
                # `Exception`, so this is not the difference between a
                # message and a stack trace — it is the difference between
                # the sentence every other malformed-backup path gives and a
                # `binascii` repr the owner can do nothing with.
                msg = "Invalid backup: a binary column is not valid base64"
                raise ValidationError(msg) from exc
        if not isinstance(val, bytes):
            # A number or a list where base64 belongs. Passing it to the
            # driver would come back as a `DBAPIError` repr, for the same
            # reason and with the same remedy as the arm above.
            msg = "Invalid backup: a binary column is not a base64 string"
            raise ValidationError(msg)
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


def _refuse(message: str, key: str, **params: object) -> NoReturn:
    raise ValidationError(message, message_key=f"errors.data.{key}", params=params or None)


def _read_archive(data: bytes, tables: list[str]) -> dict[str, list[dict[str, Any]]]:
    """The rows of every table in a backup ZIP, after checking what the file is.

    Every way a file can fail to be a backup of this version is a ValidationError:
    the type is read from the first bytes, the unpacked size is capped before
    anything is unpacked, and broken members or JSON are refused as such.
    """
    if not data.startswith(_ZIP_MAGIC):
        _refuse("The file is not a ZIP archive.", "backup_not_zip")
    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            infos = zf.infolist()
            if sum(info.file_size for info in infos) > MAX_RESTORE_UNPACKED_BYTES:
                _refuse(
                    "The backup unpacks to more than "
                    f"{MAX_RESTORE_UNPACKED_BYTES // (1024 * 1024)} MB.",
                    "backup_too_large_unpacked",
                    limit_mb=MAX_RESTORE_UNPACKED_BYTES // (1024 * 1024),
                )
            names = {info.filename for info in infos}
            if "metadata.json" not in names:
                _refuse("Invalid backup: missing metadata.json", "backup_missing_metadata")
            meta = json.loads(zf.read("metadata.json"))
            if not isinstance(meta, dict):
                _refuse("Invalid backup: metadata.json is not an object", "backup_damaged")
            _check_metadata(meta)
            table_data: dict[str, list[dict[str, Any]]] = {}
            for table in tables:
                fname = f"{table}.json"
                rows = json.loads(zf.read(fname)) if fname in names else []
                if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
                    _refuse(f"Invalid backup: {fname} is not a list of rows", "backup_damaged")
                table_data[table] = rows
    except (zipfile.BadZipFile, zipfile.LargeZipFile, NotImplementedError, EOFError):
        _refuse("The file is not a readable ZIP archive.", "backup_not_zip")
    except (json.JSONDecodeError, UnicodeDecodeError):
        _refuse("Invalid backup: a file in it is not valid JSON.", "backup_damaged")
    return table_data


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
        """Dump every ORM table to JSON and package as a ZIP archive."""
        tables = _backup_tables()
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
        """Replace all data with the contents of a backup ZIP.

        Returns a mapping of table name → number of rows restored.
        Raises ValidationError for invalid/incompatible backups, a file that is not
        a ZIP among them, and leaves the data as it was.
        """
        tables = _backup_tables()
        table_data = _read_archive(data, tables)

        try:
            # Clear every ORM table so restore never leaves a hybrid state.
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
                            raise ValidationError(
                                f"Backup for {table} has unknown columns: {', '.join(unknown)}"
                            )
                    cols = list(rows[0].keys())
                    if not cols:
                        counts[table] = 0
                        continue
                    # Core insert applies dialect bind processors (Decimal/date/datetime).
                    table_obj = Base.metadata.tables[table]
                    payload = [
                        {c: prepared[c] for c in cols}
                        for prepared in (
                            with_blind_indexes(table, _deserialize_row(table, row)) for row in rows
                        )
                    ]
                    await self.session.execute(insert(table_obj), payload)
                counts[table] = len(rows)

            await self.session.commit()
            return counts
        except DBAPIError as exc:
            await self.session.rollback()
            # The type only: the statement in the message holds the backup's values.
            raise ValidationError(
                f"The backup's rows do not fit this database ({type(exc.orig).__name__}).",
                message_key="errors.data.backup_rows_rejected",
            ) from None
        except Exception:
            await self.session.rollback()
            raise
