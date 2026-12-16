# SPDX-License-Identifier: AGPL-3.0-or-later
"""The irregular-expenses fund's plan: items at a tenth a month, the total, the transfer.

``funds-irregular-items`` Part A. Expected figures are the scenarios' literals.

Covers: KAL-IRR-001, KAL-IRR-002, KAL-IRR-003, KAL-IRR-007, KAL-IRR-008
"""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ConflictError, ValidationError
from kaleta.models.account import AccountType
from kaleta.models.category import Category, CategoryType
from kaleta.models.payee import Payee
from kaleta.models.planned_transaction import RecurrenceFrequency
from kaleta.models.transaction import Transaction
from kaleta.schemas.account import AccountCreate
from kaleta.schemas.category import CategoryCreate
from kaleta.schemas.gift import GiftCellSet, GiftName
from kaleta.schemas.irregular_item import IrregularFundingCreate, IrregularItemCreate
from kaleta.schemas.reserve_fund import ReserveFundCreate, ReserveFundKind
from kaleta.schemas.transaction import TransactionType
from kaleta.services import (
    AccountService,
    CategoryService,
    GiftService,
    IrregularItemService,
    PlannedTransactionService,
    ReserveFundService,
    UnplannedRadarService,
)

START = datetime.date(2026, 11, 1)


class _Fund:
    def __init__(self, session: AsyncSession) -> None:
        self.accounts = AccountService(session)
        self.funds = ReserveFundService(session)
        self.items = IrregularItemService(session)
        self.planned = PlannedTransactionService(session)
        self.gifts = GiftService(session)

    async def account(self, name: str) -> int:
        created = await self.accounts.create(
            AccountCreate(name=name, type=AccountType.SAVINGS, balance=Decimal("0.00"))
        )
        return created.id

    async def fund(self, backing_id: int, kind: ReserveFundKind = ReserveFundKind.IRREGULAR) -> int:
        fund = await self.funds.create(
            ReserveFundCreate(
                name="Wydatki nieregularne",
                kind=kind,
                target_amount=Decimal("3000.00"),
                backing_account_id=backing_id,
            )
        )
        return fund.id

    async def item(self, fund_id: int, name: str, yearly: str) -> None:
        await self.items.create(
            fund_id, IrregularItemCreate(name=name, yearly_amount=Decimal(yearly))
        )

    async def gift(self, person: str, occasion: str, amount: str, year: int | None = None) -> None:
        """One cell of the gift grid (this year unless ``year`` says otherwise)."""
        people = {p.name: p.id for p in await self.gifts.people()}
        occasions = {o.name: o.id for o in await self.gifts.occasions()}
        if person not in people:
            people[person] = (await self.gifts.add_person(GiftName(name=person))).id
        if occasion not in occasions:
            occasions[occasion] = (await self.gifts.add_occasion(GiftName(name=occasion))).id
        await self.gifts.set_cell(
            year if year is not None else datetime.date.today().year,
            people[person],
            occasions[occasion],
            GiftCellSet(amount=Decimal(amount)),
        )


@pytest.fixture
async def fund(session: AsyncSession) -> _Fund:
    return _Fund(session)


async def test_an_item_is_set_aside_at_a_tenth_a_month(fund: _Fund) -> None:
    """Covers: KAL-IRR-001"""
    fund_id = await fund.fund(await fund.account("Konto funduszu"))
    await fund.item(fund_id, "Car insurance", "1200.00")

    plan = await fund.items.plan(fund_id)
    assert [(i.name, i.yearly_amount, i.monthly_contribution) for i in plan.items] == [
        ("Car insurance", Decimal("1200.00"), Decimal("120.00"))
    ]


async def test_the_fund_asks_for_the_sum_of_its_items(fund: _Fund) -> None:
    """Covers: KAL-IRR-002"""
    fund_id = await fund.fund(await fund.account("Konto funduszu"))
    await fund.item(fund_id, "Car insurance", "1200.00")
    await fund.item(fund_id, "Property tax", "600.00")

    plan = await fund.items.plan(fund_id)
    assert plan.monthly_total == Decimal("180.00")
    assert plan.yearly_total == Decimal("1800.00")


async def test_only_an_irregular_fund_has_items(fund: _Fund) -> None:
    emergency = await fund.fund(await fund.account("Poduszka"), ReserveFundKind.EMERGENCY)
    with pytest.raises(ValidationError):
        await fund.item(emergency, "Car insurance", "1200.00")


async def test_the_contribution_becomes_a_monthly_planned_transfer(fund: _Fund) -> None:
    """Covers: KAL-IRR-003"""
    backing = await fund.account("Konto funduszu")
    source = await fund.account("Konto główne")
    fund_id = await fund.fund(backing)
    await fund.item(fund_id, "Car insurance", "1200.00")
    await fund.item(fund_id, "Property tax", "600.00")

    payload = IrregularFundingCreate(from_account_id=source, start_date=START)
    await fund.items.create_funding_plan(fund_id, payload)

    [planned] = await fund.planned.list()
    assert planned.type is TransactionType.TRANSFER
    assert planned.amount == Decimal("180.00")
    assert planned.frequency is RecurrenceFrequency.MONTHLY
    assert planned.interval == 1
    assert planned.account_id == source
    assert planned.description == "Konto główne → Konto funduszu"
    assert planned.start_date == START

    # Accepting it twice would feed the fund twice.
    with pytest.raises(ConflictError):
        await fund.items.create_funding_plan(fund_id, payload)


async def test_re_planning_refreshes_the_one_transfer_when_the_total_changes(
    fund: _Fund,
) -> None:
    """Covers: KAL-IRR-006

    With a 180.00 transfer already planned, raising the contribution to 240.00
    and re-accepting updates that one transfer in place — no second row — the
    scenario literals.
    """
    backing = await fund.account("Konto funduszu")
    source = await fund.account("Konto główne")
    fund_id = await fund.fund(backing)
    await fund.item(fund_id, "Car insurance", "1200.00")
    await fund.item(fund_id, "Property tax", "600.00")

    payload = IrregularFundingCreate(from_account_id=source, start_date=START)
    await fund.items.create_funding_plan(fund_id, payload)
    [first] = await fund.planned.list()
    assert first.amount == Decimal("180.00")

    # The contribution rises (1800 + 600 = 2400 yearly → 240.00 a month).
    await fund.item(fund_id, "Car service", "600.00")
    refreshed = await fund.items.create_funding_plan(fund_id, payload)

    assert refreshed.id == first.id
    [planned] = await fund.planned.list()
    assert planned.amount == Decimal("240.00")


async def test_no_transfer_is_planned_from_the_fund_into_itself(fund: _Fund) -> None:
    backing = await fund.account("Konto funduszu")
    fund_id = await fund.fund(backing)
    await fund.item(fund_id, "Car insurance", "1200.00")
    with pytest.raises(ValidationError):
        await fund.items.create_funding_plan(
            fund_id, IrregularFundingCreate(from_account_id=backing, start_date=START)
        )


async def test_the_gift_total_is_a_line_of_the_fund(fund: _Fund) -> None:
    """Covers: KAL-GFT-002

    The yearly gifts total (200.00 + 150.00 = 350.00) rides along as a derived
    "Gifts" line, set aside at a tenth a month like any item (350.00 ÷ 10).
    """
    fund_id = await fund.fund(await fund.account("Konto funduszu"))
    await fund.gift("Mum", "birthday", "200.00")
    await fund.gift("Mum", "Christmas", "150.00")

    plan = await fund.items.plan(fund_id)
    assert [(d.source, d.yearly_amount, d.monthly_contribution) for d in plan.derived_items] == [
        ("gifts", Decimal("350.00"), Decimal("35.00"))
    ]
    # With no stored items, the fund's totals are the gift line alone.
    assert plan.yearly_total == Decimal("350.00")
    assert plan.monthly_total == Decimal("35.00")


async def test_the_gift_line_adds_to_the_stored_items(fund: _Fund) -> None:
    """Covers: KAL-GFT-002"""
    fund_id = await fund.fund(await fund.account("Konto funduszu"))
    await fund.item(fund_id, "Car insurance", "1200.00")
    await fund.gift("Mum", "birthday", "200.00")
    await fund.gift("Mum", "Christmas", "150.00")

    plan = await fund.items.plan(fund_id)
    # Car insurance 1200.00 (120.00) + gifts 350.00 (35.00).
    assert plan.yearly_total == Decimal("1550.00")
    assert plan.monthly_total == Decimal("155.00")


async def test_removing_a_person_lowers_the_gift_line(fund: _Fund) -> None:
    """Covers: KAL-GFT-006

    Babcia's 100.00 + 350.00 leave the fund with her row: 650.00 → 200.00.
    """
    fund_id = await fund.fund(await fund.account("Konto funduszu"))
    await fund.gift("Mama", "Birthday", "200.00")
    await fund.gift("Babcia", "Birthday", "100.00")
    await fund.gift("Babcia", "Christmas", "350.00")
    before = await fund.items.plan(fund_id)
    assert [d.yearly_amount for d in before.derived_items] == [Decimal("650.00")]

    babcia = next(p.id for p in await fund.gifts.people() if p.name == "Babcia")
    await fund.gifts.archive_person(babcia)
    after = await fund.items.plan(fund_id)
    assert [(d.yearly_amount, d.monthly_contribution) for d in after.derived_items] == [
        (Decimal("200.00"), Decimal("20.00"))
    ]


async def test_only_the_primary_irregular_fund_carries_the_gift_line(fund: _Fund) -> None:
    """Covers: KAL-GFT-002

    The gifts total is one global figure, so it rides on exactly one fund — the
    oldest live irregular fund — never on a second one as well.
    """
    first = await fund.fund(await fund.account("Fundusz 1"))
    second = await fund.fund(await fund.account("Fundusz 2"))
    await fund.gift("Mum", "birthday", "200.00")
    await fund.gift("Mum", "Christmas", "150.00")

    assert [d.source for d in (await fund.items.plan(first)).derived_items] == ["gifts"]
    assert (await fund.items.plan(second)).derived_items == []


async def test_only_this_years_grid_feeds_the_fund(fund: _Fund) -> None:
    """Covers: KAL-GFT-002

    The grid is kept per year; last year's gifts are history, not money to set
    aside now.
    """
    fund_id = await fund.fund(await fund.account("Konto funduszu"))
    last_year = datetime.date.today().year - 1
    await fund.gift("Mama", "Urodziny", "999.00", year=last_year)
    await fund.gift("Mama", "Urodziny", "200.00")
    await fund.gift("Tata", "Boże Narodzenie", "100.00")

    plan = await fund.items.plan(fund_id)
    assert [(d.source, d.yearly_amount) for d in plan.derived_items] == [
        ("gifts", Decimal("300.00"))
    ]


async def test_no_gift_line_when_there_are_no_gifts(fund: _Fund) -> None:
    fund_id = await fund.fund(await fund.account("Konto funduszu"))
    await fund.item(fund_id, "Car insurance", "1200.00")

    plan = await fund.items.plan(fund_id)
    assert plan.derived_items == []
    assert plan.yearly_total == Decimal("1200.00")


# ── Groups (KAL-IRR-007) ──────────────────────────────────────────────────────

GROUP_TODAY = datetime.date(2026, 11, 15)


class _Tree:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.categories = CategoryService(session)

    async def category(self, name: str, parent_id: int | None = None) -> int:
        created = await self.categories.create(
            CategoryCreate(name=name, type=CategoryType.EXPENSE, parent_id=parent_id)
        )
        return created.id


async def _categorised(
    fund: _Fund, fund_id: int, name: str, yearly: str, category_id: int | None, month: int | None
) -> int:
    item = await fund.items.create(
        fund_id,
        IrregularItemCreate(
            name=name, yearly_amount=Decimal(yearly), category_id=category_id, due_month=month
        ),
    )
    return item.id


async def test_items_group_under_their_top_level_category(
    fund: _Fund, session: AsyncSession
) -> None:
    """Covers: KAL-IRR-007"""
    tree = _Tree(session)
    insurance = await tree.category("Insurance")
    car = await tree.category("Car", insurance)
    home = await tree.category("Home", insurance)
    fund_id = await fund.fund(await fund.account("Konto funduszu"))
    car_id = await _categorised(fund, fund_id, "Car insurance", "1500.00", car, 3)
    home_id = await _categorised(fund, fund_id, "Home insurance", "900.00", home, 12)
    loose_id = await _categorised(fund, fund_id, "Dentist", "600.00", None, None)

    plan = await fund.items.plan(fund_id, today=GROUP_TODAY)

    assert [(g.key, g.kind.value, g.label) for g in plan.groups] == [
        (f"category:{insurance}", "category", "Insurance"),
        ("other", "other", None),
    ]
    insured, other = plan.groups
    assert insured.category_id == insurance
    assert insured.item_ids == [car_id, home_id]
    assert insured.yearly_total == Decimal("2400.00")
    assert insured.monthly_total == Decimal("240.00")
    # From 15.11.2026 December comes before March.
    assert insured.next_due_month == 12
    assert other.item_ids == [loose_id]
    assert other.next_due_month is None


async def test_the_gift_line_is_its_own_group(fund: _Fund) -> None:
    """Covers: KAL-IRR-007"""
    fund_id = await fund.fund(await fund.account("Konto funduszu"))
    await fund.item(fund_id, "Car insurance", "1200.00")
    await fund.gift("Mama", "Urodziny", "300.00")

    plan = await fund.items.plan(fund_id, today=GROUP_TODAY)

    derived = [g for g in plan.groups if g.kind.value == "derived"]
    assert [(g.key, g.derived_sources, g.yearly_total) for g in derived] == [
        ("derived:gifts", ["gifts"], Decimal("300.00"))
    ]


async def test_the_groups_add_up_to_the_monthly_total(fund: _Fund) -> None:
    """Rounded per row, the groups' monthly sums match the plan's to the grosz.

    Covers: KAL-IRR-007
    """
    fund_id = await fund.fund(await fund.account("Konto funduszu"))
    await fund.item(fund_id, "Licence", "333.33")
    await fund.item(fund_id, "Water", "111.15")
    await fund.gift("Mama", "Urodziny", "99.95")

    plan = await fund.items.plan(fund_id, today=GROUP_TODAY)

    assert sum((g.monthly_total for g in plan.groups), Decimal("0.00")) == plan.monthly_total
    assert plan.monthly_total == Decimal("54.45")


async def test_a_category_cycle_does_not_hang(fund: _Fund, session: AsyncSession) -> None:
    """Covers: KAL-IRR-007"""
    tree = _Tree(session)
    first = await tree.category("Loop A")
    second = await tree.category("Loop B", first)
    looped = await session.get(Category, first)
    assert looped is not None
    looped.parent_id = second
    await session.commit()
    fund_id = await fund.fund(await fund.account("Konto funduszu"))
    await _categorised(fund, fund_id, "Looped", "100.00", second, None)

    plan = await fund.items.plan(fund_id, today=GROUP_TODAY)

    [group] = plan.groups
    assert group.kind.value == "category"
    assert group.yearly_total == Decimal("100.00")


async def test_the_radar_skips_a_cost_the_fund_saves_for(
    fund: _Fund, session: AsyncSession
) -> None:
    """Covers: KAL-IRR-008"""
    account_id = await fund.account("Konto główne")
    payee = Payee(name="Serwis Auto")
    session.add(payee)
    await session.flush()
    for day, amount in (
        (datetime.date(2024, 9, 10), "1200.00"),
        (datetime.date(2025, 9, 10), "1400.00"),
    ):
        session.add(
            Transaction(
                account_id=account_id,
                payee_id=payee.id,
                type=TransactionType.EXPENSE,
                amount=Decimal(amount),
                date=day,
                description="SERWIS AUTO",
                is_internal_transfer=False,
            )
        )
    await session.commit()
    radar = UnplannedRadarService(session)
    today = datetime.date(2026, 9, 4)
    assert [c.source_name for c in await radar.detect(today=today)] == ["Serwis Auto"]

    fund_id = await fund.fund(await fund.account("Konto funduszu"))
    await fund.item(fund_id, "Serwis auto", "1300.00")

    assert await radar.detect(today=today) == []
