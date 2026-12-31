# SPDX-License-Identifier: AGPL-3.0-or-later
"""Two members change the category tree at the same moment, on connections of their own.

Covers: KAL-CAT-010, KAL-CAT-013, KAL-CAT-017

Every write here commits for real, so each test takes its categories away again.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable

import pytest
import pytest_asyncio
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from kaleta.exceptions import KaletaError
from kaleta.models.category import Category, CategoryType
from kaleta.schemas.category import CategoryCreate, CategoryUpdate
from kaleta.schemas.category_template import TemplateSelection
from kaleta.services import CategoryService, CategoryTemplateService, DedupeService
from tests.conftest import _POSTGRES_URL, SUITE_FAMILY

type Write = Callable[[AsyncSession], Awaitable[object]]
type Tree = list[tuple[str, str | None]]

#: The members never start at quite the same time; one round may miss the race.
ROUNDS = 8


@pytest_asyncio.fixture
async def connections() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(
        _POSTGRES_URL,
        poolclass=NullPool,
        execution_options={"schema_translate_map": {None: SUITE_FAMILY.schema}},
    )
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as before:
        known = list((await before.execute(select(Category.id))).scalars())
    try:
        yield factory
    finally:
        async with factory() as cleanup:
            await cleanup.execute(delete(Category).where(Category.id.not_in(known)))
            await cleanup.commit()
        await engine.dispose()


async def _add(
    connections: async_sessionmaker[AsyncSession], name: str, parent_id: int | None = None
) -> int:
    async with connections() as session:
        category = Category(name=name, type=CategoryType.EXPENSE, parent_id=parent_id)
        session.add(category)
        await session.commit()
        return category.id


async def _tree(connections: async_sessionmaker[AsyncSession]) -> Tree:
    """Every category with the name of its parent."""
    async with connections() as session:
        rows = list((await session.execute(select(Category))).scalars())
    names = {category.id: category.name for category in rows}
    return [(c.name, names[c.parent_id] if c.parent_id is not None else None) for c in rows]


async def _at_once(connections: async_sessionmaker[AsyncSession], *writes: Write) -> list[str]:
    """How each write ended: ``ok``, or the key of its refusal. A deadlock is neither."""
    ready = asyncio.Barrier(len(writes))

    async def _run(write: Write) -> str:
        async with connections() as own:
            await own.connection()
            await ready.wait()
            try:
                await write(own)
            except KaletaError as exc:
                return str(exc.message_key)
        return "ok"

    async with asyncio.timeout(30):
        return list(await asyncio.gather(*(_run(write) for write in writes)))


def _move(category_id: int, parent_id: int | None) -> Write:
    data = CategoryUpdate(parent_id=parent_id)
    return lambda own: CategoryService(own).update(category_id, data)


def _create(name: str, parent_id: int | None = None) -> Write:
    data = CategoryCreate(name=name, type=CategoryType.EXPENSE, parent_id=parent_id)
    return lambda own: CategoryService(own).create(data)


def _delete(category_id: int) -> Write:
    return lambda own: CategoryService(own).delete(category_id)


async def test_two_moves_at_once_make_no_loop(
    connections: async_sessionmaker[AsyncSession],
) -> None:
    """Covers: KAL-CAT-017"""
    for turn in range(ROUNDS):
        food, home = f"Jedzenie {turn}", f"Dom {turn}"
        first, second = await _add(connections, food), await _add(connections, home)
        ends = await _at_once(connections, _move(first, second), _move(second, first))
        assert sorted(ends) == ["errors.category.has_subcategories", "ok"]
        ours = {pair for pair in await _tree(connections) if pair[0] in (food, home)}
        assert ours in ({(food, home), (home, None)}, {(food, None), (home, food)})


async def test_one_root_name_created_twice_at_once(
    connections: async_sessionmaker[AsyncSession],
) -> None:
    """Covers: KAL-CAT-010"""
    for turn in range(ROUNDS):
        ends = await _at_once(connections, *[_create(f"Jedzenie {turn}")] * 2)
        assert sorted(ends) == ["errors.category.name_exists", "ok"]
        assert (await _tree(connections)).count((f"Jedzenie {turn}", None)) == 1


async def test_a_parent_deleted_at_once_leaves_no_new_root(
    connections: async_sessionmaker[AsyncSession],
) -> None:
    """Covers: KAL-CAT-013 — the new category goes with its parent, or is refused."""
    for turn in range(ROUNDS):
        food = await _add(connections, f"Jedzenie {turn}")
        ends = await _at_once(connections, _delete(food), _create(f"Pieczywo {turn}", food))
        assert ends in (["ok", "ok"], ["ok", "errors.category.parent_not_found"])
        assert f"Pieczywo {turn}" not in dict(await _tree(connections))


async def test_a_parent_deleted_right_after_the_create_commits(
    connections: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-CAT-013 — the order the race above may hit, driven on purpose.

    The delete waits on the tree lock, so it runs the moment the create commits. The
    category was created, so the create says so, with its (empty) subcategories loaded.
    """
    food = await _add(connections, "Jedzenie")
    async with connections() as own:
        commit = own.commit

        async def _commit_then_parent_deleted() -> None:
            await commit()
            async with connections() as other:
                assert await CategoryService(other).delete(food) is True

        monkeypatch.setattr(own, "commit", _commit_then_parent_deleted)
        data = CategoryCreate(name="Pieczywo", type=CategoryType.EXPENSE, parent_id=food)
        created = await CategoryService(own).create(data)
    assert (created.name, created.parent_id, created.children) == ("Pieczywo", food, [])
    assert "Pieczywo" not in dict(await _tree(connections))


async def test_a_delete_takes_only_what_is_still_below(
    connections: async_sessionmaker[AsyncSession],
) -> None:
    """Covers: KAL-CAT-017 — a subcategory that moved away meanwhile stays.

    The session has read the tree before the move, as the API route does.
    """
    food = await _add(connections, "Jedzenie")
    bread = await _add(connections, "Pieczywo", food)
    async with connections() as late:
        assert await CategoryService(late).get(food) is not None
        assert await _at_once(connections, _move(bread, None)) == ["ok"]
        assert await CategoryService(late).delete(food) is True
    tree = await _tree(connections)
    assert "Jedzenie" not in dict(tree)
    assert ("Pieczywo", None) in tree


@pytest.mark.parametrize("other", ["move", "create", "delete", "template"])
async def test_a_merge_at_the_same_time_ends(
    connections: async_sessionmaker[AsyncSession], other: str
) -> None:
    """Covers: KAL-CAT-017 — neither waits for the other forever."""
    for turn in range(ROUNDS):
        home = await _add(connections, f"Dom {turn}")
        ids = [await _add(connections, name) for name in (f"Ogród {turn}", f"OGRÓD {turn}")]
        # The higher id is kept in every other round: the locks must not follow the request.
        merged, keep = ids if turn % 2 else reversed(ids)
        selection = TemplateSelection(key="car", copy_name=str(turn))
        write: Write = {
            "move": _move(merged, home),
            "create": _create(f"Sadzonki {turn}", keep),
            "delete": _delete(merged),
            "template": lambda own, pick=selection: CategoryTemplateService(own).apply([pick]),
        }[other]

        async def _merge(own: AsyncSession, keep: int = keep, merged: int = merged) -> object:
            return await DedupeService(own).merge_categories(keeper_id=keep, other_ids=[merged])

        ends = await _at_once(connections, _merge, write)
        assert ends[0] in {"ok", "errors.housekeeping.rows_gone"}
        assert "ok" in ends
        left = [name for name, _parent in await _tree(connections)]
        assert len({f"Ogród {turn}", f"OGRÓD {turn}"} & set(left)) == 1


async def test_a_subcategory_added_during_a_merge_makes_no_third_level(
    connections: async_sessionmaker[AsyncSession],
) -> None:
    """Covers: KAL-CAT-017 — the kept category is under "Dom", the merged one is a root."""
    for turn in range(ROUNDS):
        home = await _add(connections, f"Dom {turn}")
        keep = await _add(connections, f"Ogród {turn}", home)
        merged = await _add(connections, f"OGRÓD {turn}")

        async def _merge(
            own: AsyncSession, keep: int = keep, merged: int = merged, turn: int = turn
        ) -> object:
            # The new subcategory has to be written, and not committed, when this starts.
            await asyncio.sleep(turn / 1000)
            return await DedupeService(own).merge_categories(keeper_id=keep, other_ids=[merged])

        ends = await _at_once(connections, _merge, _create(f"Sadzonki {turn}", merged))
        assert "ok" in ends
        parents = dict(await _tree(connections))
        assert not [name for name, parent in parents.items() if parent and parents[parent]]
