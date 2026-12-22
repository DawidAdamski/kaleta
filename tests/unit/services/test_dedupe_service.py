# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests for DedupeService."""

from __future__ import annotations

import datetime
from decimal import Decimal
from itertools import product

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ConflictError, ValidationError
from kaleta.models.account import AccountType
from kaleta.models.category import Category, CategoryType
from kaleta.models.payee import Payee
from kaleta.models.transaction import Transaction, TransactionType
from kaleta.schemas.account import AccountCreate
from kaleta.schemas.budget import BudgetCreate
from kaleta.schemas.category import CategoryCreate
from kaleta.services import (
    AccountService,
    BudgetService,
    CategoryService,
    DedupeService,
)
from kaleta.services.dedupe_service import (
    _core_tokens,
    _descriptions_look_alike,
    _letters_differ,
    _levenshtein_close,
    _within,
    letters_of,
    levenshtein,
    normalise_name,
)
from kaleta.services.payee_merge_service import PayeeMergeService

# ── Helpers ──────────────────────────────────────────────────────────────────


async def _make_account(session: AsyncSession) -> int:
    a = await AccountService(session).create(
        AccountCreate(name="Checking", type=AccountType.CHECKING, balance=Decimal("0"))
    )
    return a.id


async def _make_category(
    session: AsyncSession, name: str, *, type: CategoryType = CategoryType.EXPENSE
) -> int:
    c = await CategoryService(session).create(CategoryCreate(name=name, type=type))
    return c.id


async def _make_payee(session: AsyncSession, name: str) -> Payee:
    payee = Payee(name=name)
    session.add(payee)
    await session.commit()
    await session.refresh(payee)
    return payee


async def _make_tx(
    session: AsyncSession,
    *,
    account_id: int,
    amount: Decimal,
    date: datetime.date,
    description: str,
    payee_id: int | None = None,
    category_id: int | None = None,
    is_internal: bool = False,
) -> Transaction:
    tx = Transaction(
        account_id=account_id,
        category_id=category_id,
        payee_id=payee_id,
        type=(TransactionType.EXPENSE if amount < 0 else TransactionType.INCOME),
        amount=amount,
        date=date,
        description=description,
        is_internal_transfer=is_internal,
    )
    session.add(tx)
    await session.commit()
    await session.refresh(tx)
    return tx


# ── Normaliser + Levenshtein ─────────────────────────────────────────────────


class TestHelpers:
    def test_normalise_strips_case_diacritics_punct(self):
        assert normalise_name("Żabka Sp. z o.o.") == "zabka sp z o o"
        assert normalise_name("  Netflix  ") == "netflix"
        assert normalise_name("") == ""

    def test_levenshtein_basic(self):
        assert levenshtein("netflix", "netflix") == 0
        assert levenshtein("netflix", "netflxx") == 1
        assert levenshtein("kitten", "sitting") == 3

    def test_levenshtein_close_respects_short_threshold(self):
        assert _levenshtein_close("Netflix", "Netflxx") is True
        assert _levenshtein_close("Apple", "Amazon") is False

    @pytest.mark.parametrize(
        ("one", "other", "alike"),
        [
            ("Zakup kartą BIEDRONKA", "Zakup kartą ORLEN", False),
            ("PŁATNOŚĆ KARTĄ 5123 LIDL WARSZAWA", "Platnosc karta 5123 Orlen Warszawa", False),
            ("Biedronka Rynek", "Orlen Rynek", False),
            ("Zakup kartą", "BIEDRONKA", False),
            ("Zakup kartą 1", "Zakup kartą 2", False),
            ("Zakup kartą", "zakup kartą", True),
            ("Zakup kartą BIEDRONKA 123", "Biedronka", True),
            ("SKLEP ŻABKA Z1234 POZNAN", "Żabka Nano", True),
        ],
    )
    def test_most_words_that_say_whom_must_be_shared(self, one: str, other: str, alike: bool):
        assert _descriptions_look_alike(one, other) is alike
        assert _descriptions_look_alike(other, one) is alike

    def test_descriptions_look_alike_on_shared_token(self):
        assert _descriptions_look_alike("NETFLIX /LONDON", "NETFLIX.COM") is True
        assert _descriptions_look_alike("Biedronka", "Lidl") is False
        # Empty descriptions treated as unknown → match allowed.
        assert _descriptions_look_alike("", "anything") is True


# ── Duplicate transactions ───────────────────────────────────────────────────


class TestDuplicateTransactions:
    async def test_finds_exact_duplicates(self, session: AsyncSession):
        acc = await _make_account(session)
        await _make_tx(
            session,
            account_id=acc,
            amount=Decimal("-50.00"),
            date=datetime.date(2026, 4, 10),
            description="NETFLIX.COM",
        )
        await _make_tx(
            session,
            account_id=acc,
            amount=Decimal("-50.00"),
            date=datetime.date(2026, 4, 10),
            description="NETFLIX.COM",
        )
        groups = await DedupeService(session).duplicate_transactions()
        assert len(groups) == 1
        assert len(groups[0].items) == 2

    async def test_clusters_within_one_day(self, session: AsyncSession):
        acc = await _make_account(session)
        await _make_tx(
            session,
            account_id=acc,
            amount=Decimal("-25.00"),
            date=datetime.date(2026, 4, 10),
            description="NETFLIX",
        )
        await _make_tx(
            session,
            account_id=acc,
            amount=Decimal("-25.00"),
            date=datetime.date(2026, 4, 11),
            description="NETFLIX.COM",
        )
        groups = await DedupeService(session).duplicate_transactions()
        assert len(groups) == 1

    async def test_ignores_different_amounts(self, session: AsyncSession):
        acc = await _make_account(session)
        await _make_tx(
            session,
            account_id=acc,
            amount=Decimal("-50.00"),
            date=datetime.date(2026, 4, 10),
            description="NETFLIX",
        )
        await _make_tx(
            session,
            account_id=acc,
            amount=Decimal("-49.99"),
            date=datetime.date(2026, 4, 10),
            description="NETFLIX",
        )
        groups = await DedupeService(session).duplicate_transactions()
        assert groups == []

    async def test_ignores_internal_transfers(self, session: AsyncSession):
        acc = await _make_account(session)
        await _make_tx(
            session,
            account_id=acc,
            amount=Decimal("-100.00"),
            date=datetime.date(2026, 4, 10),
            description="X",
            is_internal=True,
        )
        await _make_tx(
            session,
            account_id=acc,
            amount=Decimal("-100.00"),
            date=datetime.date(2026, 4, 10),
            description="X",
            is_internal=True,
        )
        assert await DedupeService(session).duplicate_transactions() == []

    async def test_merge_transactions_deletes_others(self, session: AsyncSession):
        acc = await _make_account(session)
        tx1 = await _make_tx(
            session,
            account_id=acc,
            amount=Decimal("-50.00"),
            date=datetime.date(2026, 4, 10),
            description="NETFLIX",
        )
        tx2 = await _make_tx(
            session,
            account_id=acc,
            amount=Decimal("-50.00"),
            date=datetime.date(2026, 4, 10),
            description="NETFLIX",
        )
        svc = DedupeService(session)
        deleted = await svc.merge_transactions(keeper_id=tx1.id, other_ids=[tx2.id])
        assert deleted == 1
        remaining = (await session.execute(select(Transaction.id))).scalars().all()
        assert tx1.id in remaining
        assert tx2.id not in remaining


# ── Similar payees ───────────────────────────────────────────────────────────


class TestSimilarPayees:
    async def test_normalised_collision(self, session: AsyncSession):
        await _make_payee(session, "Netflix")
        await _make_payee(session, "NETFLIX.")
        await _make_payee(session, "Orange")
        groups = await DedupeService(session).similar_payees()
        assert len(groups) == 1
        names = {i.name for i in groups[0].items}
        assert names == {"Netflix", "NETFLIX."}

    async def test_levenshtein_close_catches_typo(self, session: AsyncSession):
        await _make_payee(session, "Netflix")
        await _make_payee(session, "Netflixx")  # one char off
        groups = await DedupeService(session).similar_payees()
        assert len(groups) == 1

    async def test_payee_max_distance_setting(self, session: AsyncSession):
        await _make_payee(session, "Netflix")
        await _make_payee(session, "Netflaz")  # two substitutions away (i→a, x→z): distance 2
        strict = await DedupeService(session).similar_payees(payee_max_distance=1)
        loose = await DedupeService(session).similar_payees(payee_max_distance=3)
        assert len(strict) == 0
        assert len(loose) == 1

    async def test_payees_marked_as_different_share_no_group(self, session: AsyncSession):
        """Covers: KAL-PAY-013"""
        names = ("Żabka", "Żabka Z5977", "Żabka Nano")
        shop, branch, nano = [await _make_payee(session, name) for name in names]
        await PayeeMergeService(session).dismiss(nano.id, shop.id)

        [group] = await DedupeService(session).similar_payees()
        assert {item.name for item in group.items} == {"Żabka", "Żabka Z5977"}

        await PayeeMergeService(session).dismiss(shop.id, branch.id)
        [group] = await DedupeService(session).similar_payees()
        assert {item.name for item in group.items} == {"Żabka Nano", "Żabka Z5977"}

        await PayeeMergeService(session).dismiss(nano.id, branch.id)
        assert await DedupeService(session).similar_payees() == []

    def test_the_quick_check_rejects_no_close_pair(self):
        """Every pair within the distance passes it; only pairs beyond are left out."""
        names = [
            "piekarnia nowak", "piekarnia nowik", "piekarnia noak", "piekarnia wonak",
            "netflix", "netflaz", "netflixx", "kino iskra", "kino malwa", "zabka z5977",
        ]  # fmt: skip
        for limit in (1, 2, 3, 5):
            for a in names:
                for b in names:
                    if levenshtein(a, b) <= limit:
                        assert not _letters_differ(letters_of(a), letters_of(b), limit), (a, b)
        assert _letters_differ(letters_of("kino iskra"), letters_of("netflix"), 2)

    @pytest.mark.parametrize("limit", [0, 1, 2, 3, 5])
    def test_the_bounded_distance_agrees_with_the_full_one(self, limit: int):
        names = ["".join(letters) for n in range(6) for letters in product("ab", repeat=n)]
        for a, b in product(names, names):
            assert _within(a, b, limit) == (levenshtein(a, b) <= limit), (a, b)

    async def test_merge_payees_reassigns_transactions(self, session: AsyncSession):
        acc = await _make_account(session)
        keeper = await _make_payee(session, "Netflix")
        dupe = await _make_payee(session, "NETFLIX")
        await _make_tx(
            session,
            account_id=acc,
            amount=Decimal("-50.00"),
            date=datetime.date(2026, 4, 10),
            description="X",
            payee_id=dupe.id,
        )
        svc = DedupeService(session)
        merged = await svc.merge_payees(keeper_id=keeper.id, other_ids=[dupe.id])
        assert merged == 1
        remaining = (await session.execute(select(Payee.id))).scalars().all()
        assert dupe.id not in remaining
        # Transaction was reassigned.
        reassigned = (
            (
                await session.execute(
                    select(Transaction.payee_id).where(Transaction.payee_id == keeper.id)
                )
            )
            .scalars()
            .all()
        )
        assert reassigned == [keeper.id]


class TestCoreNameMatching:
    """Covers: KAL-PID-001"""

    def test_core_tokens_strip_legal_form_store_number_and_city(self):
        assert _core_tokens("LIDL SP. Z O.O.") == ("lidl",)
        assert _core_tokens("Lidl 1234 Warszawa") == ("lidl",)
        assert _core_tokens("Orange Polska S.A.") == ("orange",)
        assert _core_tokens("Allegro.pl sp. z o.o.") == ("allegro",)

    async def test_scenario_pair_is_suggested(self, session: AsyncSession):
        await _make_payee(session, "LIDL SP. Z O.O.")
        await _make_payee(session, "Lidl 1234 Warszawa")
        await _make_payee(session, "Biedronka")
        groups = await DedupeService(session).similar_payees()
        assert len(groups) == 1
        assert {i.name for i in groups[0].items} == {"LIDL SP. Z O.O.", "Lidl 1234 Warszawa"}

    async def test_whole_token_prefix_joins_the_group(self, session: AsyncSession):
        await _make_payee(session, "Netflix")
        await _make_payee(session, "Netflix International B.V.")
        groups = await DedupeService(session).similar_payees()
        assert len(groups) == 1
        assert {i.name for i in groups[0].items} == {"Netflix", "Netflix International B.V."}

    async def test_partial_token_is_not_a_prefix(self, session: AsyncSession):
        """A string prefix ("Orlen" of "Orlenowo") is not a whole-token prefix."""
        await _make_payee(session, "Orlen")
        await _make_payee(session, "Orlenowo Market")
        assert await DedupeService(session).similar_payees() == []

    async def test_short_core_does_not_absorb_longer_names(self, session: AsyncSession):
        await _make_payee(session, "ABC")
        await _make_payee(session, "ABC Hurtownia Budowlana")
        assert await DedupeService(session).similar_payees() == []

    async def test_name_of_only_noise_is_never_grouped(self, session: AsyncSession):
        await _make_payee(session, "Sp. z o.o. 1234")
        await _make_payee(session, "Warszawa 55")
        assert await DedupeService(session).similar_payees() == []


class TestMergePayeesNewName:
    """Covers: KAL-PID-002"""

    async def test_scenario_merge_under_new_name(self, session: AsyncSession):
        acc = await _make_account(session)
        spolka = await _make_payee(session, "LIDL SP. Z O.O.")
        sklep = await _make_payee(session, "Lidl 1234 Warszawa")
        for payee_id in (spolka.id, sklep.id):
            await _make_tx(
                session,
                account_id=acc,
                amount=Decimal("-10.00"),
                date=datetime.date(2026, 4, 10),
                description="Zakupy",
                payee_id=payee_id,
            )

        merged = await DedupeService(session).merge_payees(
            keeper_id=spolka.id, other_ids=[sklep.id], new_name="Lidl"
        )

        assert merged == 1
        session.expire_all()
        names = (await session.execute(select(Payee.name))).scalars().all()
        assert names == ["Lidl"]
        tx_payees = (
            (
                await session.execute(
                    select(Payee.name).join(Transaction, Transaction.payee_id == Payee.id)
                )
            )
            .scalars()
            .all()
        )
        assert tx_payees == ["Lidl", "Lidl"]

    async def test_new_name_may_reuse_a_merged_payees_name(self, session: AsyncSession):
        keeper_id = (await _make_payee(session, "LIDL")).id
        dupe = await _make_payee(session, "Lidl")
        await DedupeService(session).merge_payees(
            keeper_id=keeper_id, other_ids=[dupe.id], new_name="Lidl"
        )
        session.expire_all()
        rows = (await session.execute(select(Payee.id, Payee.name))).all()
        assert [tuple(r) for r in rows] == [(keeper_id, "Lidl")]

    async def test_blank_new_name_keeps_keeper_name(self, session: AsyncSession):
        keeper = await _make_payee(session, "Netflix")
        dupe = await _make_payee(session, "NETFLIX")
        await DedupeService(session).merge_payees(
            keeper_id=keeper.id, other_ids=[dupe.id], new_name="   "
        )
        session.expire_all()
        assert (await session.execute(select(Payee.name))).scalars().all() == ["Netflix"]

    async def test_name_held_outside_the_merge_conflicts_and_changes_nothing(
        self, session: AsyncSession
    ):
        keeper = await _make_payee(session, "LIDL SP. Z O.O.")
        dupe = await _make_payee(session, "Lidl 1234 Warszawa")
        await _make_payee(session, "Lidl")
        with pytest.raises(ConflictError):
            await DedupeService(session).merge_payees(
                keeper_id=keeper.id, other_ids=[dupe.id], new_name="Lidl"
            )
        await session.rollback()
        names = set((await session.execute(select(Payee.name))).scalars().all())
        assert names == {"LIDL SP. Z O.O.", "Lidl 1234 Warszawa", "Lidl"}

    async def test_overlong_new_name_is_rejected(self, session: AsyncSession):
        keeper = await _make_payee(session, "Netflix")
        dupe = await _make_payee(session, "NETFLIX")
        with pytest.raises(ValidationError):
            await DedupeService(session).merge_payees(
                keeper_id=keeper.id, other_ids=[dupe.id], new_name="x" * 201
            )


# ── Redundant categories ─────────────────────────────────────────────────────


class TestRedundantCategories:
    async def test_normalised_collision_same_type(self, session: AsyncSession):
        await _make_category(session, "Food")
        await _make_category(session, "food")
        await _make_category(session, "Transport")
        groups = await DedupeService(session).redundant_categories()
        assert len(groups) == 1
        names = {i.name for i in groups[0].items}
        assert names == {"Food", "food"}

    async def test_income_expense_not_merged(self, session: AsyncSession):
        await _make_category(session, "Bonus", type=CategoryType.EXPENSE)
        await _make_category(session, "bonus", type=CategoryType.INCOME)
        assert await DedupeService(session).redundant_categories() == []

    async def test_merge_categories_reassigns_and_drops_conflicting_budgets(
        self, session: AsyncSession
    ):
        acc = await _make_account(session)
        keeper_id = await _make_category(session, "Food")
        victim_id = await _make_category(session, "FOOD")
        # Keeper has a budget for April 2026.
        await BudgetService(session).upsert(
            BudgetCreate(category_id=keeper_id, month=4, year=2026, amount=Decimal("500"))
        )
        # Victim has budgets for April (conflict, must be dropped) + May (move).
        await BudgetService(session).upsert(
            BudgetCreate(category_id=victim_id, month=4, year=2026, amount=Decimal("300"))
        )
        await BudgetService(session).upsert(
            BudgetCreate(category_id=victim_id, month=5, year=2026, amount=Decimal("400"))
        )
        # A transaction pointed at the victim.
        await _make_tx(
            session,
            account_id=acc,
            amount=Decimal("-20.00"),
            date=datetime.date(2026, 4, 3),
            description="X",
            category_id=victim_id,
        )
        merged = await DedupeService(session).merge_categories(
            keeper_id=keeper_id, other_ids=[victim_id]
        )
        assert merged == 1
        # Victim gone.
        cat_ids = (await session.execute(select(Category.id))).scalars().all()
        assert victim_id not in cat_ids
        # Keeper's April budget is still 500 (victim's 300 was dropped).
        budgets = await BudgetService(session).list()
        april = [b for b in budgets if b.month == 4 and b.category_id == keeper_id]
        may = [b for b in budgets if b.month == 5 and b.category_id == keeper_id]
        assert len(april) == 1 and april[0].amount == Decimal("500")
        assert len(may) == 1 and may[0].amount == Decimal("400")
        # Transaction was reassigned.
        tx_cats = (await session.execute(select(Transaction.category_id))).scalars().all()
        assert all(c == keeper_id for c in tx_cats if c is not None)
