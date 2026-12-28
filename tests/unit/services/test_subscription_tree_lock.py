# SPDX-License-Identifier: AGPL-3.0-or-later
"""Two set-ups of the Subscriptions category tree at once file it once.

The shared ``db_engine`` holds every session in one transaction, where a lock cannot
be seen, so this test opens its own connections and removes what it wrote.
"""

from __future__ import annotations

import asyncio

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from kaleta.models.category import Category
from kaleta.services import CategoryService
from tests.conftest import _POSTGRES_URL, SUITE_FAMILY


async def test_two_set_ups_at_once_add_one_tree() -> None:
    """Covers: KAL-SUB-005 — the second set-up waits for the first and finds its tree."""
    engine = create_async_engine(
        _POSTGRES_URL,
        poolclass=NullPool,
        execution_options={"schema_translate_map": {None: SUITE_FAMILY.schema}},
    )
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as before:
        known = list((await before.execute(select(Category.id))).scalars())
        had_tree = await CategoryService(before).get_subscriptions_root() is not None
    ready = asyncio.Barrier(2)

    async def set_up() -> None:
        async with factory() as own:
            await own.connection()
            await ready.wait()
            await CategoryService(own).ensure_subscriptions_root_and_children()

    try:
        assert not had_tree, "the suite family already has the tree: nothing to race for"
        async with asyncio.timeout(30):
            await asyncio.gather(set_up(), set_up())
        async with factory() as after:
            roots = list(
                (
                    await after.execute(select(Category).where(Category.is_subscriptions_root))
                ).scalars()
            )
            assert len(roots) == 1
            children = await CategoryService(after).list_subscription_children()
            assert len(children) == 8
    finally:
        async with factory() as cleanup:
            await cleanup.execute(
                delete(Category).where(Category.id.not_in(known), Category.parent_id.is_not(None))
            )
            await cleanup.execute(delete(Category).where(Category.id.not_in(known)))
            await cleanup.commit()
        await engine.dispose()
