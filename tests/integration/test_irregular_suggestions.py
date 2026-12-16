# SPDX-License-Identifier: AGPL-3.0-or-later
"""The irregular fund's suggested items, from yearly subscriptions and yearly plans.

Stage 2a of ``irregular-fund-panel``. Amounts and dates are the plan's literals.

Covers: KAL-IRR-009, KAL-IRR-010, KAL-IRR-011
"""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ConflictError, NotFoundError
from kaleta.models.account import AccountType
from kaleta.models.irregular_item import IrregularItem
from kaleta.models.payee import Payee
from kaleta.models.planned_transaction import PlannedTransaction, RecurrenceFrequency
from kaleta.models.subscription import Subscription, SubscriptionStatus
from kaleta.schemas.account import AccountCreate
from kaleta.schemas.category import CategoryCreate, CategoryType
from kaleta.schemas.irregular_item import (
    IrregularItemCreate,
    IrregularSourceKind,
    IrregularSuggestion,
    IrregularSuggestionAccept,
    IrregularSuggestionOverrides,
)
from kaleta.schemas.reserve_fund import ReserveFundCreate, ReserveFundKind
from kaleta.schemas.transaction import TransactionType
from kaleta.services import (
    AccountService,
    CategoryService,
    IrregularItemService,
    ReserveFundService,
)

TODAY = datetime.date(2026, 12, 1)
SUB = IrregularSourceKind.SUBSCRIPTION
PLANNED = IrregularSourceKind.PLANNED


class _Setup:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.items = IrregularItemService(session)

    async def fund(self, name: str = "Wydatki nieregularne") -> int:
        account = await AccountService(self.session).create(
            AccountCreate(name=f"Konto {name}", type=AccountType.SAVINGS)
        )
        self.account_id = account.id
        fund = await ReserveFundService(self.session).create(
            ReserveFundCreate(
                name=name,
                kind=ReserveFundKind.IRREGULAR,
                target_amount=Decimal("0"),
                backing_account_id=account.id,
            )
        )
        return fund.id

    async def subscription(
        self,
        name: str,
        amount: str,
        cadence_days: int,
        *,
        next_expected_at: datetime.date | None = datetime.date(2027, 3, 10),
        status: SubscriptionStatus = SubscriptionStatus.ACTIVE,
        cancelled_at: datetime.date | None = None,
        payee_id: int | None = None,
        category_id: int | None = None,
    ) -> int:
        # Through the ORM: a 730-day cadence is past the form's limit, but a
        # subscription can hold one.
        sub = Subscription(
            name=name,
            amount=Decimal(amount),
            cadence_days=cadence_days,
            next_expected_at=next_expected_at,
            status=status,
            cancelled_at=cancelled_at,
            payee_id=payee_id,
            category_id=category_id,
        )
        self.session.add(sub)
        await self.session.commit()
        return sub.id

    async def planned(
        self,
        name: str,
        amount: str,
        frequency: RecurrenceFrequency,
        *,
        interval: int = 1,
        start: datetime.date = datetime.date(2026, 4, 20),
        end: datetime.date | None = None,
        is_active: bool = True,
        tx_type: TransactionType = TransactionType.EXPENSE,
        payee_id: int | None = None,
    ) -> int:
        pt = PlannedTransaction(
            name=name,
            amount=Decimal(amount),
            type=tx_type,
            account_id=self.account_id,
            frequency=frequency,
            interval=interval,
            start_date=start,
            end_date=end,
            is_active=is_active,
            payee_id=payee_id,
        )
        self.session.add(pt)
        await self.session.commit()
        return pt.id

    async def payee(self, name: str) -> int:
        payee = Payee(name=name)
        self.session.add(payee)
        await self.session.commit()
        return payee.id

    async def offered(
        self, fund_id: int
    ) -> dict[tuple[IrregularSourceKind, int], IrregularSuggestion]:
        return {
            (s.source_kind, s.source_id): s
            for s in await self.items.suggestions(fund_id, today=TODAY)
        }


@pytest.fixture
async def setup(session: AsyncSession) -> _Setup:
    return _Setup(session)


# ── Subscriptions (KAL-IRR-009) ───────────────────────────────────────────────


async def test_a_yearly_subscription_is_suggested(setup: _Setup) -> None:
    """Covers: KAL-IRR-009"""
    fund_id = await setup.fund()
    sub_id = await setup.subscription("Kopia w chmurze", "300.00", 365)

    [suggestion] = await setup.items.suggestions(fund_id, today=TODAY)

    assert (suggestion.source_kind, suggestion.source_id) == (SUB, sub_id)
    assert suggestion.name == "Kopia w chmurze"
    assert suggestion.yearly_amount == Decimal("300.00")
    assert suggestion.monthly_contribution == Decimal("30.00")
    assert suggestion.due_month == 3
    assert suggestion.evidence.message_key == "irregular_fund.evidence_subscription"
    assert suggestion.evidence.params == {"days": "365", "date": "2027-03-10"}


async def test_the_yearly_amount_follows_the_cadence(setup: _Setup) -> None:
    """360 days is one charge a year; 730 is half of one.

    Covers: KAL-IRR-009
    """
    fund_id = await setup.fund()
    near_yearly = await setup.subscription("Licencja", "300.00", 360)
    biennial = await setup.subscription("Domena", "600.00", 730)

    offered = await setup.offered(fund_id)

    assert offered[(SUB, near_yearly)].yearly_amount == Decimal("300.00")
    assert offered[(SUB, biennial)].yearly_amount == Decimal("300.00")


async def test_monthly_cancelled_and_muted_subscriptions_are_not_suggested(
    setup: _Setup,
) -> None:
    """Covers: KAL-IRR-009"""
    fund_id = await setup.fund()
    await setup.subscription("Muzyka", "23.99", 30)
    await setup.subscription("Stara", "300.00", 365, status=SubscriptionStatus.CANCELLED)
    await setup.subscription("Wygasa", "300.00", 365, cancelled_at=datetime.date(2027, 1, 31))
    await setup.subscription("Wyciszona", "300.00", 365, status=SubscriptionStatus.MUTED)

    assert await setup.items.suggestions(fund_id, today=TODAY) == []


async def test_a_subscription_without_a_next_date_has_no_month(setup: _Setup) -> None:
    """Covers: KAL-IRR-009"""
    fund_id = await setup.fund()
    await setup.subscription("Bez daty", "300.00", 365, next_expected_at=None)

    [suggestion] = await setup.items.suggestions(fund_id, today=TODAY)

    assert suggestion.due_month is None
    assert suggestion.evidence.message_key == "irregular_fund.evidence_subscription_no_date"


async def test_a_subscriptions_tree_category_is_not_copied(
    setup: _Setup, session: AsyncSession
) -> None:
    """Covers: KAL-IRR-009"""
    categories = CategoryService(session)
    root = await categories.ensure_subscriptions_root_and_children()
    fund_id = await setup.fund()
    await setup.subscription("Antywirus", "120.00", 365, category_id=root.id)

    [suggestion] = await setup.items.suggestions(fund_id, today=TODAY)

    assert suggestion.category_id is None
    assert suggestion.group_key == "other"


# ── Planned transactions (KAL-IRR-010) ────────────────────────────────────────


async def test_yearly_and_slower_plans_are_suggested(setup: _Setup) -> None:
    """Covers: KAL-IRR-010"""
    fund_id = await setup.fund()
    yearly = await setup.planned("Ubezpieczenie domu", "1200.00", RecurrenceFrequency.YEARLY)
    biennial = await setup.planned(
        "Przegląd komina", "1200.00", RecurrenceFrequency.YEARLY, interval=2
    )
    quarterly = await setup.planned(
        "Opłata roczna", "400.00", RecurrenceFrequency.QUARTERLY, interval=4
    )

    offered = await setup.offered(fund_id)

    assert offered[(PLANNED, yearly)].yearly_amount == Decimal("1200.00")
    assert offered[(PLANNED, yearly)].due_month == 4
    assert offered[(PLANNED, biennial)].yearly_amount == Decimal("600.00")
    assert (PLANNED, quarterly) in offered


async def test_frequent_ended_inactive_and_income_plans_are_not_suggested(
    setup: _Setup,
) -> None:
    """Covers: KAL-IRR-010"""
    fund_id = await setup.fund()
    await setup.planned("Czynsz", "1500.00", RecurrenceFrequency.MONTHLY)
    await setup.planned(
        "Skończony",
        "1200.00",
        RecurrenceFrequency.YEARLY,
        start=datetime.date(2024, 4, 20),
        end=datetime.date(2025, 4, 20),
    )
    await setup.planned("Wstrzymany", "1200.00", RecurrenceFrequency.YEARLY, is_active=False)
    await setup.planned(
        "Premia roczna", "5000.00", RecurrenceFrequency.YEARLY, tx_type=TransactionType.INCOME
    )

    assert await setup.items.suggestions(fund_id, today=TODAY) == []


async def test_a_plan_paid_to_a_subscribed_payee_is_suggested_once(setup: _Setup) -> None:
    """Covers: KAL-IRR-010"""
    fund_id = await setup.fund()
    payee_id = await setup.payee("Dostawca chmury")
    sub_id = await setup.subscription("Chmura", "300.00", 365, payee_id=payee_id)
    await setup.planned("Chmura (plan)", "300.00", RecurrenceFrequency.YEARLY, payee_id=payee_id)

    assert list(await setup.offered(fund_id)) == [(SUB, sub_id)]


# ── Accept and dismiss (KAL-IRR-011) ──────────────────────────────────────────


async def test_accepting_creates_a_linked_item_and_retires_the_suggestion(
    setup: _Setup,
) -> None:
    """Covers: KAL-IRR-011"""
    fund_id = await setup.fund()
    other_fund = await setup.fund("Drugi fundusz")
    sub_id = await setup.subscription("Kopia w chmurze", "300.00", 365)

    item, created = await setup.items.accept(
        fund_id, IrregularSuggestionAccept(source_kind=SUB, source_id=sub_id), today=TODAY
    )

    assert created is True
    assert (item.name, item.yearly_amount, item.due_month) == (
        "Kopia w chmurze",
        Decimal("300.00"),
        3,
    )
    assert item.source_subscription_id == sub_id
    source = await setup.session.get(Subscription, sub_id)
    assert source is not None
    assert (source.amount, source.next_expected_at, source.status) == (
        Decimal("300.00"),
        datetime.date(2027, 3, 10),
        SubscriptionStatus.ACTIVE,
    )
    assert await setup.items.suggestions(fund_id, today=TODAY) == []
    assert await setup.items.suggestions(other_fund, today=TODAY) == []

    again, created_again = await setup.items.accept(
        fund_id, IrregularSuggestionAccept(source_kind=SUB, source_id=sub_id), today=TODAY
    )
    assert (again.id, created_again) == (item.id, False)


async def test_accepting_a_source_linked_in_another_fund_is_a_conflict(
    setup: _Setup, session: AsyncSession
) -> None:
    """Covers: KAL-IRR-011"""
    fund_id = await setup.fund()
    other_fund = await setup.fund("Drugi fundusz")
    sub_id = await setup.subscription("Kopia w chmurze", "300.00", 365)
    session.add(
        IrregularItem(
            fund_id=other_fund,
            name="Kopia",
            yearly_amount=Decimal("300.00"),
            source_subscription_id=sub_id,
        )
    )
    await session.commit()

    with pytest.raises(ConflictError):
        await setup.items.accept(
            fund_id, IrregularSuggestionAccept(source_kind=SUB, source_id=sub_id), today=TODAY
        )


async def test_a_dismissed_source_stays_hidden_and_cannot_be_accepted(
    setup: _Setup, session: AsyncSession
) -> None:
    """Covers: KAL-IRR-011"""
    fund_id = await setup.fund()
    sub_id = await setup.subscription("Kopia w chmurze", "300.00", 365)

    await setup.items.dismiss(fund_id, SUB, sub_id)
    await setup.items.dismiss(fund_id, SUB, sub_id)
    sub = await session.get(Subscription, sub_id)
    assert sub is not None
    sub.amount = Decimal("360.00")
    await session.commit()

    assert await setup.items.suggestions(fund_id, today=TODAY) == []
    with pytest.raises(NotFoundError):
        await setup.items.accept(
            fund_id, IrregularSuggestionAccept(source_kind=SUB, source_id=sub_id), today=TODAY
        )


async def test_a_fund_that_is_not_the_primary_one_gets_no_suggestions(setup: _Setup) -> None:
    """Covers: KAL-IRR-009"""
    await setup.fund()
    second = await setup.fund("Drugi fundusz")
    await setup.subscription("Kopia w chmurze", "300.00", 365)

    assert await setup.items.suggestions(second, today=TODAY) == []


async def test_overrides_are_stored_and_the_rest_comes_from_the_source(
    setup: _Setup, session: AsyncSession
) -> None:
    """Covers: KAL-IRR-011"""
    fund_id = await setup.fund()
    category_id = (
        await CategoryService(session).create(
            CategoryCreate(name="Oprogramowanie", type=CategoryType.EXPENSE)
        )
    ).id
    renamed = await setup.subscription("Licencja", "300.00", 365)
    plain = await setup.subscription("Domena", "120.00", 365)

    item, _ = await setup.items.accept(
        fund_id,
        IrregularSuggestionAccept(
            source_kind=SUB,
            source_id=renamed,
            overrides=IrregularSuggestionOverrides(
                name="Licencja biurowa",
                yearly_amount=Decimal("330.00"),
                category_id=category_id,
            ),
        ),
        today=TODAY,
    )
    assert (item.name, item.yearly_amount, item.category_id) == (
        "Licencja biurowa",
        Decimal("330.00"),
        category_id,
    )

    computed, _ = await setup.items.accept(
        fund_id, IrregularSuggestionAccept(source_kind=SUB, source_id=plain), today=TODAY
    )
    assert (computed.name, computed.yearly_amount) == ("Domena", Decimal("120.00"))


async def test_deleting_the_source_unlinks_the_item(setup: _Setup, session: AsyncSession) -> None:
    """Covers: KAL-IRR-011"""
    fund_id = await setup.fund()
    sub_id = await setup.subscription("Kopia w chmurze", "300.00", 365)
    item, _ = await setup.items.accept(
        fund_id, IrregularSuggestionAccept(source_kind=SUB, source_id=sub_id), today=TODAY
    )
    item_id = item.id

    sub = await session.get(Subscription, sub_id)
    await session.delete(sub)
    await session.commit()
    session.expire_all()

    kept = await session.get(IrregularItem, item_id)
    assert kept is not None
    assert kept.source_subscription_id is None


async def test_a_plan_every_twelve_months_is_yearly(setup: _Setup) -> None:
    """Covers: KAL-IRR-010"""
    fund_id = await setup.fund()
    every_twelve = await setup.planned(
        "Abonament RTV", "300.00", RecurrenceFrequency.MONTHLY, interval=12
    )
    every_eleven = await setup.planned(
        "Prawie roczny", "300.00", RecurrenceFrequency.MONTHLY, interval=11
    )

    offered = await setup.offered(fund_id)

    assert offered[(PLANNED, every_twelve)].yearly_amount == Decimal("300.00")
    assert (PLANNED, every_eleven) not in offered


async def test_accepting_a_plan_links_the_item_to_it(setup: _Setup) -> None:
    """Covers: KAL-IRR-011"""
    fund_id = await setup.fund()
    plan_id = await setup.planned("Ubezpieczenie domu", "1200.00", RecurrenceFrequency.YEARLY)

    item, created = await setup.items.accept(
        fund_id, IrregularSuggestionAccept(source_kind=PLANNED, source_id=plan_id), today=TODAY
    )

    assert created is True
    assert (item.source_planned_id, item.source_subscription_id) == (plan_id, None)
    assert (item.yearly_amount, item.due_month) == (Decimal("1200.00"), 4)


async def test_linking_a_source_that_does_not_exist_is_not_found(setup: _Setup) -> None:
    """Covers: KAL-IRR-011"""
    fund_id = await setup.fund()

    with pytest.raises(NotFoundError):
        await setup.items.create(
            fund_id,
            IrregularItemCreate(
                name="Kopia", yearly_amount=Decimal("300.00"), source_planned_id=999_999
            ),
        )


async def test_a_suggestion_joins_its_top_level_category_group(
    setup: _Setup, session: AsyncSession
) -> None:
    """Covers: KAL-IRR-010"""
    categories = CategoryService(session)
    insurance = (
        await categories.create(CategoryCreate(name="Ubezpieczenia", type=CategoryType.EXPENSE))
    ).id
    home = (
        await categories.create(
            CategoryCreate(name="Dom", type=CategoryType.EXPENSE, parent_id=insurance)
        )
    ).id
    fund_id = await setup.fund()
    plan_id = await setup.planned("Ubezpieczenie domu", "1200.00", RecurrenceFrequency.YEARLY)
    plan = await session.get(PlannedTransaction, plan_id)
    assert plan is not None
    plan.category_id = home
    await session.commit()

    [suggestion] = await setup.items.suggestions(fund_id, today=TODAY)

    assert suggestion.category_id == home
    assert (suggestion.group_key, suggestion.group_label) == (
        f"category:{insurance}",
        "Ubezpieczenia",
    )
    assert suggestion.evidence.message_key == "irregular_fund.evidence_planned"
    assert suggestion.evidence.params == {"months": "12", "date": "2027-04-20"}
