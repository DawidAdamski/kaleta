# SPDX-License-Identifier: AGPL-3.0-or-later
"""Automatic merges of payees that can always be undone, and dismissals that last.

Covers: KAL-PAY-007, KAL-PAY-014, KAL-PID-012, KAL-PID-016, KAL-PID-017
"""

from __future__ import annotations

import asyncio
import datetime
from collections import Counter
from collections.abc import AsyncIterator, Awaitable, Callable
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from kaleta.exceptions import KaletaError, NotFoundError
from kaleta.models.account import Account, AccountType
from kaleta.models.payee import Payee
from kaleta.models.payee_merge import DismissedPayeeMerge, PayeeAutoMerge
from kaleta.models.transaction import Transaction, TransactionType
from kaleta.services import PayeeService
from kaleta.services.payee_merge_service import PayeeMergeService
from tests.conftest import _POSTGRES_URL, SUITE_FAMILY

TWELVE, THIRTEEN, FOURTEEN = (f"Rossmann Drogeria {number}" for number in (12, 13, 14))


async def _payee(session: AsyncSession, name: str, transactions: int = 0) -> int:
    payee = Payee(name=name)
    account = Account(name=f"Konto {name}", type=AccountType.CHECKING, currency="PLN")
    session.add_all([payee, account])
    await session.flush()
    for _ in range(transactions):
        session.add(
            Transaction(
                account_id=account.id,
                payee_id=payee.id,
                type=TransactionType.EXPENSE,
                amount=Decimal("10.00"),
                date=datetime.date(2026, 9, 1),
                description="x",
            )
        )
    await session.commit()
    return payee.id


async def _names(session: AsyncSession) -> list[str]:
    return sorted((await session.execute(select(Payee.name))).scalars())


async def _apart(session: AsyncSession) -> set[tuple[int, int]]:
    pairs = select(DismissedPayeeMerge.first_payee_id, DismissedPayeeMerge.second_payee_id)
    return {(first, second) for first, second in (await session.execute(pairs)).all()}


async def _scan(session: AsyncSession, threshold: float = 0.92) -> dict[str, tuple[str, int]]:
    """What was merged into what, with the id of the record."""
    result = await PayeeMergeService(session).scan(auto_merge_threshold=threshold)
    session.expire_all()
    return {entry.merged_name: (entry.keeper_name, entry.id) for entry in result.merged}


# ── What a scan merges can be undone ─────────────────────────────────────────


async def test_a_payee_that_took_one_in_is_not_merged_away(session: AsyncSession) -> None:
    """Covers: KAL-PID-016"""
    prefix = "Rossmann Drogeria Miejska"
    names = [f"{prefix} 1", f"{prefix} 12", f"{prefix} 1234"]
    for name, transactions in zip(names, (1, 5, 9), strict=True):
        await _payee(session, name, transactions)

    merged = await _scan(session, 0.90)
    assert {name: keeper for name, (keeper, _record) in merged.items()} == {names[0]: names[1]}
    # Nor by a later scan, while the first merge can be undone.
    assert await _scan(session, 0.90) == {}

    await PayeeMergeService(session).undo(merged[names[0]][1])
    assert await _names(session) == names


async def test_a_keeper_is_free_again_after_the_week(session: AsyncSession) -> None:
    """Covers: KAL-PID-016"""
    prefix = "Rossmann Drogeria Miejska"
    for number, transactions in ((1, 1), (12, 5), (1234, 9)):
        await _payee(session, f"{prefix} {number}", transactions)
    (_keeper, record_id) = (await _scan(session, 0.90))[f"{prefix} 1"]
    record = await session.get(PayeeAutoMerge, record_id)
    assert record is not None
    record.created_at -= datetime.timedelta(days=8)
    await session.commit()
    assert set(await _scan(session, 0.90)) == {f"{prefix} 12"}


# ── "Not the same" lasts ─────────────────────────────────────────────────────


async def test_not_the_same_holds_while_a_scan_runs(session: AsyncSession) -> None:
    """Covers: KAL-PID-017 — 13 goes into 12, and 14 may not follow."""
    twelve = await _payee(session, TWELVE)
    thirteen = await _payee(session, THIRTEEN)
    fourteen = await _payee(session, FOURTEEN)
    await PayeeMergeService(session).dismiss(thirteen, fourteen)

    merged = await _scan(session)

    assert len(merged) == 1
    # The pair that is left is the dismissed one, whoever holds 13 now.
    (left,) = [p for p in (twelve, thirteen, fourteen) if await session.get(Payee, p) is None]
    survivors = tuple(sorted({twelve, thirteen, fourteen} - {left}))
    assert survivors in await _apart(session)


async def test_a_manual_merge_carries_not_the_same(session: AsyncSession) -> None:
    """Covers: KAL-PID-017"""
    ids = [await _payee(session, name) for name in (TWELVE, THIRTEEN, FOURTEEN, "Rossmann")]
    service = PayeeMergeService(session)
    await service.dismiss(ids[1], ids[2])
    await service.dismiss(ids[0], ids[1])
    await service.dismiss(ids[0], ids[3])
    await service.dismiss(ids[1], ids[3])

    await PayeeService(session).merge(ids[0], [ids[1]])

    assert await _apart(session) == {(ids[0], ids[2]), (ids[0], ids[3])}


async def test_undo_gives_not_the_same_back(session: AsyncSession) -> None:
    """Covers: KAL-PID-017 — to the payee it was said of, and to no other."""
    twelve = await _payee(session, TWELVE, 3)
    thirteen = await _payee(session, THIRTEEN)
    fourteen = await _payee(session, FOURTEEN, 2)
    lidl, gone = await _payee(session, "Lidl"), await _payee(session, "Dawny")
    service = PayeeMergeService(session)
    for other in (fourteen, lidl, gone):
        await service.dismiss(thirteen, other)
    await service.dismiss(twelve, lidl)
    merged = await _scan(session)
    assert set(merged) == {THIRTEEN}
    assert await _apart(session) == {(twelve, fourteen), (twelve, lidl), (twelve, gone)}
    await PayeeService(session).delete(gone)

    restored = (await service.undo(merged[THIRTEEN][1])).id

    assert await _apart(session) == {
        (twelve, lidl),
        (twelve, restored),
        (fourteen, restored),
        (lidl, restored),
    }
    assert THIRTEEN not in await _scan(session)


async def test_undo_leaves_what_another_merge_still_needs(session: AsyncSession) -> None:
    """Covers: KAL-PID-017 — 13 and 14 both went into 12, and neither is Lidl."""
    twelve = await _payee(session, TWELVE, 3)
    others = [await _payee(session, name) for name in (THIRTEEN, FOURTEEN)]
    lidl = await _payee(session, "Lidl")
    service = PayeeMergeService(session)
    for other in others:
        await service.dismiss(other, lidl)
    merged = await _scan(session)
    assert set(merged) == {THIRTEEN, FOURTEEN}

    await service.undo(merged[THIRTEEN][1])
    assert (twelve, lidl) in await _apart(session)
    await service.undo(merged[FOURTEEN][1])
    assert (twelve, lidl) not in await _apart(session)


async def test_a_merge_recorded_before_dismissals_were_kept_can_be_undone(
    session: AsyncSession,
) -> None:
    """Covers: KAL-PID-012"""
    for name in (TWELVE, THIRTEEN):
        await _payee(session, name)
    (_keeper, record_id) = (await _scan(session))[THIRTEEN]
    record = await session.get(PayeeAutoMerge, record_id)
    assert record is not None
    record.snapshot = {
        key: value for key, value in record.snapshot.items() if not key.startswith("dismissed")
    }
    await session.commit()
    await PayeeMergeService(session).undo(record_id)
    assert await _names(session) == [TWELVE, THIRTEEN]


async def test_a_merge_with_a_payee_that_is_gone_does_nothing(session: AsyncSession) -> None:
    """Covers: KAL-PAY-014"""
    keep, other = await _payee(session, "Lidl"), await _payee(session, "LIDL")
    with pytest.raises(NotFoundError) as refused:
        await PayeeService(session).merge(keep, [other, 999_999])
    assert refused.value.message_key == "errors.housekeeping.rows_gone"
    await session.rollback()
    assert await _names(session) == ["LIDL", "Lidl"]


# ── Two at once ──────────────────────────────────────────────────────────────


@pytest_asyncio.fixture
async def connections() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Sessions on connections of their own, which commit for real."""
    engine = create_async_engine(
        _POSTGRES_URL,
        poolclass=NullPool,
        execution_options={"schema_translate_map": {None: SUITE_FAMILY.schema}},
    )
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    yield sessions
    async with sessions() as cleanup:
        await _forget_everything(cleanup)
    await engine.dispose()


async def _forget_everything(session: AsyncSession) -> None:
    for model in (Transaction, PayeeAutoMerge, DismissedPayeeMerge, Payee, Account):
        await session.execute(delete(model))
    await session.commit()


async def _both(
    connections: async_sessionmaker[AsyncSession],
    *works: Callable[[AsyncSession], Awaitable[object]],
) -> tuple[str, ...]:
    """How each of the works ended, all started at the same moment."""
    ready = asyncio.Barrier(len(works))

    async def _run(work: Callable[[AsyncSession], Awaitable[object]]) -> str:
        async with connections() as own:
            await own.connection()
            await ready.wait()
            try:
                await work(own)
            except KaletaError as exc:
                return type(exc).__name__
        return "done"

    return tuple(await asyncio.gather(*(_run(work) for work in works)))


async def test_undo_and_a_merge_of_its_keeper_take_turns(
    connections: async_sessionmaker[AsyncSession],
) -> None:
    """Covers: KAL-PID-012 — they used to wait for each other until one was killed."""
    ends: Counter[tuple[str, ...]] = Counter()
    for _ in range(10):
        async with connections() as setup:
            await _payee(setup, TWELVE)
            await _payee(setup, THIRTEEN)
            other = await _payee(setup, "Zupa")
            [entry] = (await PayeeMergeService(setup).scan(auto_merge_threshold=0.92)).merged

        ends[
            await _both(
                connections,
                lambda own, record=entry.id: PayeeMergeService(own).undo(record),
                lambda own, keep=other, keeper=entry.keeper_id: PayeeService(own).merge(
                    keep, [keeper]
                ),
            )
        ] += 1
        async with connections() as after:
            await _forget_everything(after)
    assert set(ends) <= {("done", "done"), ("NotFoundError", "done")}


async def test_two_scans_at_once_log_a_merge_once(
    connections: async_sessionmaker[AsyncSession],
) -> None:
    """Covers: KAL-PID-016"""
    for _ in range(5):
        async with connections() as setup:
            await _payee(setup, TWELVE)
            await _payee(setup, THIRTEEN, 1)

        async def _scan_all(own: AsyncSession) -> object:
            return await PayeeMergeService(own).scan(auto_merge_threshold=0.92)

        assert await _both(connections, _scan_all, _scan_all) == ("done", "done")
        async with connections() as after:
            service = PayeeMergeService(after)
            [entry] = await service.recent_auto_merges()
            await service.undo(entry.id)
            assert await _names(after) == [TWELVE, THIRTEEN]
            await _forget_everything(after)
