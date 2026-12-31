# SPDX-License-Identifier: AGPL-3.0-or-later
"""Integration coverage for Settings → Data backup/restore.

Covers: KAL-SET-014, KAL-SET-015, KAL-SET-016
"""

from __future__ import annotations

import io
import json
import zipfile

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.db.base import Base
from kaleta.exceptions import ValidationError
from kaleta.models import ApiToken, SavedReport, User, UserMfa
from kaleta.services.backup_service import (
    KEPT_TABLES,
    RESTORABLE_TABLES,
    BackupService,
    _current_alembic_revision,
)
from tests.backup_helpers import row_counts, seed_every_model, wipe_family_data


@pytest.mark.asyncio
async def test_export_includes_the_familys_tables_and_alembic_revision(
    session: AsyncSession,
) -> None:
    """Covers: KAL-SET-014"""
    await seed_every_model(session)
    data = await BackupService(session).export()

    filename = BackupService.export_filename()
    assert filename.startswith("kaleta_backup_")
    assert filename.endswith(".zip")

    with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
        meta = json.loads(zf.read("metadata.json"))
        names = set(zf.namelist())

    assert meta["alembic_revision"] == _current_alembic_revision()
    assert set(meta["tables"]) == RESTORABLE_TABLES
    assert names == {"metadata.json"} | {f"{table}.json" for table in RESTORABLE_TABLES}
    # KAL-SET-014: no login, token or second factor travels in the file.
    for table in ("users", "api_tokens", "user_mfa"):
        assert f"{table}.json" not in names


@pytest.mark.asyncio
async def test_restore_round_trip_preserves_all_row_counts(session: AsyncSession) -> None:
    """Covers: KAL-SET-015"""
    await seed_every_model(session)
    before = await row_counts(session)
    assert all(count >= 1 for count in before.values()), before

    data = await BackupService(session).export()
    await wipe_family_data(session)
    restored = await BackupService(session).restore(data)
    after = await row_counts(session)

    assert before == after
    assert restored == {table: before[table] for table in RESTORABLE_TABLES}


@pytest.mark.asyncio
async def test_restore_refuses_schema_revision_mismatch(session: AsyncSession) -> None:
    """Covers: KAL-SET-016"""
    await seed_every_model(session)
    before = await row_counts(session)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "metadata.json",
            json.dumps(
                {
                    "version": "1",
                    "alembic_revision": "not-a-real-revision",
                    "tables": {},
                }
            ),
        )

    with pytest.raises(ValidationError, match="does not match"):
        await BackupService(session).restore(buf.getvalue())

    assert await row_counts(session) == before


def test_every_table_is_either_restored_or_kept_on_purpose() -> None:
    """Covers: KAL-SET-016

    A new table is in neither list until someone decides: then this fails, and a
    table holding access cannot become restorable by being forgotten.
    """
    tables = {table.name for table in Base.metadata.sorted_tables}

    assert RESTORABLE_TABLES.isdisjoint(KEPT_TABLES)
    assert RESTORABLE_TABLES | set(KEPT_TABLES) == tables
    assert {"users", "api_tokens", "user_mfa"} <= set(KEPT_TABLES)


def _with_members(backup: bytes, files: dict[str, object]) -> bytes:
    """``backup`` with ``files`` (name → JSON) put in or replaced."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(backup)) as source, zipfile.ZipFile(buffer, "w") as out:
        for info in source.infolist():
            if info.filename not in files:
                out.writestr(info.filename, source.read(info))
        for name, rows in files.items():
            out.writestr(name, json.dumps(rows))
    return buffer.getvalue()


@pytest.mark.asyncio
async def test_a_restore_keeps_logins_tokens_and_second_factors(session: AsyncSession) -> None:
    """Covers: KAL-SET-016

    A doctored backup carries a token of its own and no second factor; the
    family's tokens and its second factor stay as they were.
    """
    await seed_every_model(session)
    tokens = (await session.execute(select(ApiToken.id, ApiToken.token_hash))).all()
    secret = (await session.execute(select(UserMfa.totp_secret))).scalar_one()
    logins = (await session.execute(select(User.id, User.password_hash))).all()
    backup = await BackupService(session).export()
    forged = _with_members(
        backup,
        {
            "api_tokens.json": [
                {"id": 999, "user_id": logins[0].id, "label": "forged", "token_hash": "0" * 64}
            ],
            "user_mfa.json": [],
            "users.json": [{"id": logins[0].id, "username": "x", "password_hash": "forged"}],
        },
    )

    await BackupService(session).restore(forged)
    session.expire_all()

    assert (await session.execute(select(ApiToken.id, ApiToken.token_hash))).all() == tokens
    assert (await session.execute(select(UserMfa.totp_secret))).scalar_one() == secret
    assert (await session.execute(select(User.id, User.password_hash))).all() == logins


@pytest.mark.asyncio
async def test_rows_that_name_an_unknown_login_lose_it(session: AsyncSession) -> None:
    """Covers: KAL-SET-015

    A backup of another family names people who are not here: an optional
    reference is emptied, so the rows still come back.
    """
    await seed_every_model(session)
    backup = await BackupService(session).export()
    with zipfile.ZipFile(io.BytesIO(backup)) as archive:
        reports = json.loads(archive.read("saved_reports.json"))
    assert len(reports) == 1
    elsewhere = _with_members(backup, {"saved_reports.json": [{**reports[0], "user_id": 4242}]})

    restored = await BackupService(session).restore(elsewhere)

    assert restored["saved_reports"] == 1
    assert (await session.execute(select(SavedReport.user_id))).scalars().all() == [None]
