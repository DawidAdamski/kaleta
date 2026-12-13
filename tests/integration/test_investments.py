# SPDX-License-Identifier: AGPL-3.0-or-later
"""Investment holdings over a real database: cost basis, valuation, net worth, contributions.

Expected figures are the literals of the KAL-INV scenarios in docs/bdd.md.
"""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ConflictError, NotFoundError, ValidationError
from kaleta.models.category import CategoryType
from kaleta.models.currency_rate import CurrencyRate
from kaleta.models.transaction import TransactionType, TransferDirection
from kaleta.schemas.account import AccountCreate, AccountType
from kaleta.schemas.category import CategoryCreate
from kaleta.schemas.holding import (
    HoldingCreate,
    HoldingUpdate,
    InstrumentKind,
    PurchaseCreate,
    ValuationCreate,
    ValuationUpdate,
)
from kaleta.schemas.transaction import TransactionCreate
from kaleta.services import (
    AccountService,
    CategoryService,
    InvestmentService,
    NetWorthService,
    TransactionService,
)
from kaleta.services.net_worth_service import balance_sheet_split

TODAY = datetime.date.today()


def _v80a(units: str = "10", price: str = "420.00") -> HoldingCreate:
    return HoldingCreate(
        name="Vanguard LifeStrategy 80",
        symbol="V80A",
        kind=InstrumentKind.ETF,
        currency="PLN",
        first_purchase=PurchaseCreate(
            purchased_on=TODAY, units=Decimal(units), unit_price=Decimal(price)
        ),
    )


async def _category(session: AsyncSession, kind: CategoryType) -> int:
    category = await CategoryService(session).create(
        CategoryCreate(name=f"Kategoria {kind.value}", type=kind)
    )
    return category.id


async def _account(session: AsyncSession, name: str, balance: str) -> int:
    account = await AccountService(session).create(
        AccountCreate(name=name, type=AccountType.CHECKING, balance=Decimal(balance))
    )
    return account.id


@pytest.mark.asyncio
async def test_adding_a_holding_shows_its_cost_basis(session: AsyncSession) -> None:
    """Covers: KAL-INV-001

    10 units of "V80A" bought at 420.00 each have a cost basis of 4200.00.
    """
    svc = InvestmentService(session)
    holding = await svc.create(_v80a())

    [snapshot] = await svc.snapshots()
    assert snapshot.holding.id == holding.id
    assert snapshot.holding.symbol == "V80A"
    assert snapshot.position.units == Decimal("10")
    assert snapshot.position.cost_basis == Decimal("4200.00")


@pytest.mark.asyncio
async def test_updating_the_unit_price_revalues_the_holding(session: AsyncSession) -> None:
    """Covers: KAL-INV-002

    A price of 450.00 on 10 units shows a value of 4500.00 and a gain of +300.00.
    """
    svc = InvestmentService(session)
    holding = await svc.create(_v80a())

    await svc.set_valuation(
        holding.id, ValuationCreate(valued_on=TODAY, unit_price=Decimal("450.00"))
    )

    [snapshot] = await svc.snapshots()
    assert snapshot.position.unit_price == Decimal("450.00")
    assert snapshot.position.value == Decimal("4500.00")
    assert snapshot.position.gain == Decimal("300.00")


@pytest.mark.asyncio
async def test_a_second_price_on_the_same_day_replaces_the_first(session: AsyncSession) -> None:
    svc = InvestmentService(session)
    holding = await svc.create(_v80a())

    await svc.set_valuation(holding.id, ValuationCreate(valued_on=TODAY, unit_price=Decimal("430")))
    await svc.set_valuation(holding.id, ValuationCreate(valued_on=TODAY, unit_price=Decimal("450")))

    refreshed = await svc.get(holding.id)
    assert [v.unit_price for v in refreshed.valuations] == [Decimal("450")]


@pytest.mark.asyncio
async def test_investments_count_toward_net_worth(session: AsyncSession) -> None:
    """Covers: KAL-INV-003

    Accounts totalling 20000.00 and holdings valued at 4500.00 make a net
    worth of 24500.00, with the holding listed in the investments breakdown.
    """
    await _account(session, "Konto", "20000.00")
    svc = InvestmentService(session)
    holding = await svc.create(_v80a())
    await svc.set_valuation(
        holding.id, ValuationCreate(valued_on=TODAY, unit_price=Decimal("450.00"))
    )

    summary = await NetWorthService(session).get_summary(history_months=2)

    assert summary.net_worth == Decimal("24500.00")
    assert summary.total_investments == Decimal("4500.00")
    assert [(i.symbol, i.value) for i in summary.investments] == [("V80A", Decimal("4500.00"))]
    # The current month of the history line agrees with the headline.
    assert summary.history[-1].net_worth == Decimal("24500.00")
    split = balance_sheet_split(summary)
    assert split is not None
    assert split.investments == pytest.approx(4500 / 24500 * 100)


@pytest.mark.asyncio
async def test_a_holding_enters_the_history_in_the_month_it_was_bought(
    session: AsyncSession,
) -> None:
    await _account(session, "Konto", "1000.00")
    await InvestmentService(session).create(_v80a())  # bought today

    summary = await NetWorthService(session).get_summary(history_months=2)

    previous, current = summary.history
    assert previous.net_worth == Decimal("1000.00")
    assert current.net_worth == Decimal("5200.00")


@pytest.mark.asyncio
async def test_an_archived_holding_leaves_net_worth(session: AsyncSession) -> None:
    """Covers: KAL-INV-007"""
    await _account(session, "Konto", "20000.00")
    svc = InvestmentService(session)
    holding = await svc.create(_v80a())

    await svc.update(holding.id, HoldingUpdate(archived=True))

    summary = await NetWorthService(session).get_summary(history_months=1)
    assert summary.net_worth == Decimal("20000.00")
    assert summary.investments == []
    # The page still lists it.
    assert [s.holding.id for s in await svc.snapshots()] == [holding.id]


@pytest.mark.asyncio
async def test_a_transfer_out_is_linked_as_an_investment_contribution(
    session: AsyncSession,
) -> None:
    """Covers: KAL-INV-004, KAL-INV-008

    A 1000.00 transfer to the brokerage, linked to a purchase of "V80A"
    units, reads as an investment contribution on the ledger; unlinking it
    clears the mark.
    """
    account_id = await _account(session, "Konto", "5000.00")
    transfer = await TransactionService(session).create(
        TransactionCreate(
            account_id=account_id,
            amount=Decimal("1000.00"),
            type=TransactionType.TRANSFER,
            transfer_direction=TransferDirection.OUT,
            date=TODAY,
            description="Przelew do biura maklerskiego",
        )
    )
    svc = InvestmentService(session)
    holding = await svc.create(_v80a("2", "500.00"))
    purchase = holding.purchases[0]

    assert [t.id for t in await svc.contribution_candidates()] == [transfer.id]
    await svc.link_contribution(purchase.id, transfer.id)

    [row] = TransactionService.build_table_rows(await TransactionService(session).list(), "none")
    assert row["id"] == transfer.id
    assert row["investment_contribution"] is True
    assert await svc.contribution_candidates() == []

    await svc.unlink_contribution(purchase.id)
    [row] = TransactionService.build_table_rows(await TransactionService(session).list(), "none")
    assert row["investment_contribution"] is False


@pytest.mark.asyncio
async def test_a_transfer_that_landed_on_a_tracked_account_cannot_pay(
    session: AsyncSession,
) -> None:
    """Covers: KAL-INV-006

    Linking it would count the money twice: as brokerage cash and as the holding.
    """
    checking = await _account(session, "Konto", "5000.00")
    brokerage = await _account(session, "Rachunek maklerski", "0.00")
    tx_svc = TransactionService(session)
    leg = TransactionCreate(
        account_id=checking,
        amount=Decimal("1000.00"),
        type=TransactionType.TRANSFER,
        transfer_direction=TransferDirection.OUT,
        date=TODAY,
        description="Do maklera",
    )
    out_leg, _in_leg = await tx_svc.create_transfer(
        leg, leg.model_copy(update={"account_id": brokerage})
    )
    svc = InvestmentService(session)
    holding = await svc.create(_v80a("2", "500.00"))

    with pytest.raises(ValidationError) as caught:
        await svc.link_contribution(holding.purchases[0].id, out_leg.id)
    assert caught.value.message_key == "errors.investment.transfer_lands_on_tracked_account"
    assert await svc.contribution_candidates() == []


@pytest.mark.asyncio
async def test_income_cannot_pay_for_a_purchase(session: AsyncSession) -> None:
    account_id = await _account(session, "Konto", "0.00")
    income = await TransactionService(session).create(
        TransactionCreate(
            account_id=account_id,
            amount=Decimal("100.00"),
            type=TransactionType.INCOME,
            category_id=await _category(session, CategoryType.INCOME),
            date=TODAY,
            description="Wynagrodzenie",
        )
    )
    svc = InvestmentService(session)
    holding = await svc.create(_v80a())

    with pytest.raises(ValidationError):
        await svc.link_contribution(holding.purchases[0].id, income.id)


@pytest.mark.asyncio
async def test_one_row_pays_for_one_purchase(session: AsyncSession) -> None:
    account_id = await _account(session, "Konto", "5000.00")
    expense = await TransactionService(session).create(
        TransactionCreate(
            account_id=account_id,
            amount=Decimal("840.00"),
            type=TransactionType.EXPENSE,
            category_id=await _category(session, CategoryType.EXPENSE),
            date=TODAY,
            description="Zakup jednostek",
        )
    )
    svc = InvestmentService(session)
    first = await svc.create(_v80a("1", "420.00"))
    second = await svc.add_purchase(
        first.id, PurchaseCreate(purchased_on=TODAY, units=Decimal("1"), unit_price=Decimal("420"))
    )

    await svc.link_contribution(first.purchases[0].id, expense.id)
    with pytest.raises(ConflictError):
        await svc.link_contribution(second.id, expense.id)


@pytest.mark.asyncio
async def test_deleting_a_holding_keeps_the_ledger_row(session: AsyncSession) -> None:
    """Covers: KAL-INV-009"""
    account_id = await _account(session, "Konto", "5000.00")
    expense = await TransactionService(session).create(
        TransactionCreate(
            account_id=account_id,
            amount=Decimal("420.00"),
            type=TransactionType.EXPENSE,
            category_id=await _category(session, CategoryType.EXPENSE),
            date=TODAY,
            description="Zakup jednostek",
        )
    )
    svc = InvestmentService(session)
    holding = await svc.create(_v80a("1", "420.00"))
    await svc.link_contribution(holding.purchases[0].id, expense.id)

    await svc.delete(holding.id)

    assert await svc.snapshots() == []
    [row] = TransactionService.build_table_rows(await TransactionService(session).list(), "none")
    assert row["id"] == expense.id
    assert row["investment_contribution"] is False


@pytest.mark.asyncio
async def test_a_foreign_holding_is_converted_at_the_known_rate(session: AsyncSession) -> None:
    session.add(
        CurrencyRate(date=TODAY, from_currency="EUR", to_currency="PLN", rate=Decimal("4.300000"))
    )
    await session.commit()
    svc = InvestmentService(session)
    data = _v80a("10", "100.00").model_copy(update={"currency": "EUR"})
    await svc.create(data)

    summary = await NetWorthService(session).get_summary(history_months=1)

    [inv] = summary.investments
    assert inv.value == Decimal("1000.00")
    assert inv.value_in_default == Decimal("4300.00")
    assert summary.total_investments == Decimal("4300.00")
    assert summary.has_unknown_rates is False


@pytest.mark.asyncio
async def test_a_foreign_holding_without_a_rate_is_flagged(session: AsyncSession) -> None:
    svc = InvestmentService(session)
    await svc.create(_v80a("10", "100.00").model_copy(update={"currency": "USD"}))

    summary = await NetWorthService(session).get_summary(history_months=1)

    [inv] = summary.investments
    assert inv.rate_known is False
    assert inv.value_in_default == Decimal("1000.00")  # 1:1 fallback, as for accounts
    assert summary.has_unknown_rates is True


@pytest.mark.asyncio
async def test_a_price_is_corrected_and_deleted(session: AsyncSession) -> None:
    """Covers: KAL-API-022

    10 units of "V80A" bought at 420.00, priced 450.00 yesterday and 460.00
    today: re-pricing today's 460.00 to 440.00 reads 4400.00; with both prices
    gone the holding falls back to its purchase price, 4200.00.
    """
    svc = InvestmentService(session)
    holding = await svc.create(_v80a())
    yesterday = TODAY - datetime.timedelta(days=1)
    older = await svc.set_valuation(
        holding.id, ValuationCreate(valued_on=yesterday, unit_price=Decimal("450.00"))
    )
    latest = await svc.set_valuation(
        holding.id, ValuationCreate(valued_on=TODAY, unit_price=Decimal("460.00"))
    )

    corrected = await svc.update_valuation(latest.id, ValuationUpdate(unit_price=Decimal("440.00")))
    assert corrected.valued_on == TODAY
    snapshot = InvestmentService.snapshot_of(await svc.get(holding.id), TODAY)
    assert snapshot.position.value == Decimal("4400.00")

    await svc.delete_valuation(latest.id)
    await svc.delete_valuation(older.id)
    snapshot = InvestmentService.snapshot_of(await svc.get(holding.id), TODAY)
    assert snapshot.position.value == Decimal("4200.00")


@pytest.mark.asyncio
async def test_an_unknown_price_is_not_found(session: AsyncSession) -> None:
    """Covers: KAL-API-022"""
    svc = InvestmentService(session)

    with pytest.raises(NotFoundError) as caught:
        await svc.get_valuation(999999)
    assert caught.value.message_key == "errors.investment.valuation_not_found"
    with pytest.raises(NotFoundError):
        await svc.update_valuation(999999, ValuationUpdate(unit_price=Decimal("1.00")))
    with pytest.raises(NotFoundError):
        await svc.delete_valuation(999999)
