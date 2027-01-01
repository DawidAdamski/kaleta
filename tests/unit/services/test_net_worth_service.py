# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests for NetWorthService."""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.models.account import AccountType
from kaleta.models.category import CategoryType
from kaleta.models.transaction import TransactionType, TransferDirection
from kaleta.schemas.account import AccountCreate, AccountUpdate
from kaleta.schemas.category import CategoryCreate
from kaleta.schemas.currency_rate import CurrencyRateCreate
from kaleta.schemas.transaction import TransactionCreate
from kaleta.services import AccountService, CategoryService, NetWorthService, TransactionService
from kaleta.services.currency_rate_service import CurrencyRateService
from kaleta.services.net_worth_service import (
    AccountSnapshot,
    MonthlyNetWorth,
    NetWorthSummary,
    PhysicalAssetSnapshot,
    balance_sheet_split,
)

TODAY = datetime.date.today()


# ── Helpers ───────────────────────────────────────────────────────────────────


async def _make_account(
    session: AsyncSession,
    name: str = "Checking",
    balance: Decimal = Decimal("0.00"),
    account_type: AccountType = AccountType.CHECKING,
    currency: str = "PLN",
) -> int:
    svc = AccountService(session)
    acc = await svc.create(
        AccountCreate(name=name, type=account_type, balance=balance, currency=currency)
    )
    return acc.id


async def _settle_balance(session: AsyncSession, account_id: int, balance: Decimal) -> None:
    """State the account's balance as it stands now, after its rows are written.

    Balances follow the ledger, so a balance given at creation is the
    opening one; tests that mean "the account holds X today" say so here.
    """
    await AccountService(session).update(account_id, AccountUpdate(balance=balance))


async def _make_category(
    session: AsyncSession,
    name: str = "Salary",
    cat_type: CategoryType = CategoryType.INCOME,
) -> int:
    svc = CategoryService(session)
    cat = await svc.create(CategoryCreate(name=name, type=cat_type))
    return cat.id


async def _make_transaction(
    session: AsyncSession,
    account_id: int,
    category_id: int,
    amount: Decimal,
    tx_type: TransactionType,
    date: datetime.date = TODAY,
    is_internal_transfer: bool = False,
    direction: TransferDirection = TransferDirection.OUT,
) -> None:
    svc = TransactionService(session)
    tx_type_arg = tx_type
    if is_internal_transfer:
        tx_type_arg = TransactionType.TRANSFER
    await svc.create(
        TransactionCreate(
            account_id=account_id,
            category_id=None if is_internal_transfer else category_id,
            amount=amount,
            type=tx_type_arg,
            transfer_direction=direction if tx_type_arg == TransactionType.TRANSFER else None,
            date=date,
            description="",
            is_internal_transfer=is_internal_transfer,
        )
    )


async def _make_internal_transfer(
    session: AsyncSession,
    source_id: int,
    target_id: int,
    amount: Decimal,
    date: datetime.date = TODAY,
) -> None:
    """Both legs of a transfer between two of the user's own accounts.

    Outgoing on ``source_id``, incoming on ``target_id`` — the shape account
    balances are built from, so history can roll them back consistently.
    """
    await _make_transaction(
        session,
        source_id,
        0,
        amount,
        TransactionType.TRANSFER,
        date=date,
        is_internal_transfer=True,
        direction=TransferDirection.OUT,
    )
    await _make_transaction(
        session,
        target_id,
        0,
        amount,
        TransactionType.TRANSFER,
        date=date,
        is_internal_transfer=True,
        direction=TransferDirection.IN,
    )


@pytest.fixture
def svc(session: AsyncSession) -> NetWorthService:
    return NetWorthService(session)


# ── AccountSnapshot properties ────────────────────────────────────────────────


class TestAccountSnapshotProperties:
    """Checking/savings/cash → asset; credit → liability, unless it is overpaid."""

    def _snap(
        self,
        balance: Decimal,
        account_type: AccountType = AccountType.CHECKING,
    ) -> AccountSnapshot:
        # In the single-currency (PLN) case balance_in_default == balance
        return AccountSnapshot(
            id=1,
            name="Test",
            type=account_type,
            institution_name=None,
            balance=balance,
            balance_in_default=balance,
        )

    def test_is_asset_true_for_checking(self):
        snap = self._snap(Decimal("500.00"), AccountType.CHECKING)
        assert snap.is_asset is True

    def test_is_asset_true_for_savings(self):
        snap = self._snap(Decimal("500.00"), AccountType.SAVINGS)
        assert snap.is_asset is True

    def test_is_asset_true_for_cash(self):
        snap = self._snap(Decimal("500.00"), AccountType.CASH)
        assert snap.is_asset is True

    def test_is_asset_true_even_when_checking_is_overdrawn(self):
        # Kind-based classification ignores sign.
        snap = self._snap(Decimal("-100.00"), AccountType.CHECKING)
        assert snap.is_asset is True

    def test_is_asset_false_for_credit(self):
        snap = self._snap(Decimal("-100.00"), AccountType.CREDIT)
        assert snap.is_asset is False

    def test_asset_value_equals_balance_for_asset_kind(self):
        snap = self._snap(Decimal("1234.56"), AccountType.SAVINGS)
        assert snap.asset_value == Decimal("1234.56")

    def test_asset_value_zero_for_liability_kind(self):
        snap = self._snap(Decimal("-500.00"), AccountType.CREDIT)
        assert snap.asset_value == Decimal("0")

    def test_asset_value_includes_overdrawn_balance(self):
        # Overdrawn checking is still an asset-kind account; its (negative)
        # balance contributes to the assets total.
        snap = self._snap(Decimal("-50.00"), AccountType.CHECKING)
        assert snap.asset_value == Decimal("-50.00")

    def test_liability_value_is_abs_balance_for_credit(self):
        snap = self._snap(Decimal("-300.00"), AccountType.CREDIT)
        assert snap.liability_value == Decimal("300.00")

    def test_liability_value_zero_for_asset_kind(self):
        snap = self._snap(Decimal("-300.00"), AccountType.CHECKING)
        assert snap.liability_value == Decimal("0")

    def test_liability_value_zero_when_credit_balance_is_zero(self):
        snap = self._snap(Decimal("0.00"), AccountType.CREDIT)
        assert snap.liability_value == Decimal("0")
        assert snap.is_asset is False

    def test_overpaid_credit_counts_as_an_asset(self):
        snap = self._snap(Decimal("25.00"), AccountType.CREDIT)
        assert snap.is_asset is True
        assert snap.asset_value == Decimal("25.00")
        assert snap.liability_value == Decimal("0")


# ── NetWorthSummary aggregates ────────────────────────────────────────────────


class TestNetWorthSummaryAggregates:
    def _summary(
        self,
        accounts_spec: list[tuple[Decimal, AccountType]],
    ) -> NetWorthSummary:
        accounts = [
            AccountSnapshot(
                id=i,
                name=f"Acc{i}",
                type=t,
                institution_name=None,
                balance=b,
                balance_in_default=b,
            )
            for i, (b, t) in enumerate(accounts_spec, start=1)
        ]
        history = [MonthlyNetWorth(year=2025, month=1, net_worth=Decimal("0"))]
        return NetWorthSummary(
            accounts=accounts, physical_assets=[], history=history, prev_month_net_worth=None
        )

    def test_total_assets_sums_asset_kind_balances(self):
        # Kind-based: all asset-kind accounts contribute (including negatives).
        summary = self._summary(
            [
                (Decimal("1000.00"), AccountType.CHECKING),
                (Decimal("-200.00"), AccountType.CREDIT),
                (Decimal("500.00"), AccountType.SAVINGS),
            ]
        )
        assert summary.total_assets == Decimal("1500.00")

    def test_total_liabilities_sums_credit_balances_as_positive(self):
        summary = self._summary(
            [
                (Decimal("1000.00"), AccountType.CHECKING),
                (Decimal("-200.00"), AccountType.CREDIT),
                (Decimal("-50.00"), AccountType.CREDIT),
            ]
        )
        assert summary.total_liabilities == Decimal("250.00")

    def test_net_worth_equals_assets_minus_liabilities(self):
        summary = self._summary(
            [
                (Decimal("1000.00"), AccountType.CHECKING),
                (Decimal("-300.00"), AccountType.CREDIT),
            ]
        )
        assert summary.net_worth == Decimal("700.00")

    def test_total_liabilities_zero_when_no_credit_accounts(self):
        summary = self._summary(
            [
                (Decimal("100.00"), AccountType.CHECKING),
                (Decimal("50.00"), AccountType.SAVINGS),
            ]
        )
        assert summary.total_liabilities == Decimal("0")

    def test_net_worth_equals_balance_when_single_positive_account(self):
        summary = self._summary([(Decimal("5000.00"), AccountType.CHECKING)])
        assert summary.net_worth == Decimal("5000.00")

    def test_net_worth_negative_when_liabilities_exceed_assets(self):
        summary = self._summary(
            [
                (Decimal("200.00"), AccountType.CHECKING),
                (Decimal("-800.00"), AccountType.CREDIT),
            ]
        )
        assert summary.net_worth == Decimal("-600.00")

    def test_overdrawn_checking_counts_negatively_toward_assets(self):
        # An overdrawn asset-kind account reduces total_assets; it is not
        # reclassified as a liability.
        summary = self._summary(
            [
                (Decimal("-100.00"), AccountType.CHECKING),
                (Decimal("-50.00"), AccountType.CHECKING),
            ]
        )
        assert summary.total_assets == Decimal("-150.00")
        assert summary.total_liabilities == Decimal("0")

    def test_overpaid_card_is_held_and_another_card_is_still_owed(self):
        # The overpayment must not shrink what the second card owes.
        summary = self._summary(
            [
                (Decimal("1000.00"), AccountType.CHECKING),
                (Decimal("25.00"), AccountType.CREDIT),
                (Decimal("-300.00"), AccountType.CREDIT),
            ]
        )
        assert summary.total_assets == Decimal("1025.00")
        assert summary.total_liabilities == Decimal("300.00")
        assert summary.net_worth == Decimal("725.00")

    def test_monthly_change_none_when_prev_month_is_none(self):
        summary = self._summary([(Decimal("500.00"), AccountType.CHECKING)])
        assert summary.monthly_change is None

    def test_monthly_change_positive(self):
        accounts = [
            AccountSnapshot(
                id=1,
                name="A",
                type=AccountType.CHECKING,
                institution_name=None,
                balance=Decimal("1200.00"),
                balance_in_default=Decimal("1200.00"),
            )
        ]
        history = [MonthlyNetWorth(year=2025, month=1, net_worth=Decimal("1000.00"))]
        summary = NetWorthSummary(
            accounts=accounts,
            physical_assets=[],
            history=history,
            prev_month_net_worth=Decimal("1000.00"),
        )
        assert summary.monthly_change == Decimal("200.00")

    def test_monthly_change_negative(self):
        accounts = [
            AccountSnapshot(
                id=1,
                name="A",
                type=AccountType.CHECKING,
                institution_name=None,
                balance=Decimal("800.00"),
                balance_in_default=Decimal("800.00"),
            )
        ]
        history = [MonthlyNetWorth(year=2025, month=1, net_worth=Decimal("1000.00"))]
        summary = NetWorthSummary(
            accounts=accounts,
            physical_assets=[],
            history=history,
            prev_month_net_worth=Decimal("1000.00"),
        )
        assert summary.monthly_change == Decimal("-200.00")


# ── balance_sheet_split ───────────────────────────────────────────────────────


class TestBalanceSheetSplit:
    """What the proportional bar is allowed to claim (artboard 3b)."""

    def _summary(
        self,
        accounts_spec: list[tuple[Decimal, AccountType]],
        physical: list[Decimal] | None = None,
    ) -> NetWorthSummary:
        accounts = [
            AccountSnapshot(
                id=i,
                name=f"Acc{i}",
                type=t,
                institution_name=None,
                balance=b,
                balance_in_default=b,
            )
            for i, (b, t) in enumerate(accounts_spec, start=1)
        ]
        assets = [
            PhysicalAssetSnapshot(id=i, name=f"Asset{i}", type="other", value=v, description="")
            for i, v in enumerate(physical or [], start=1)
        ]
        return NetWorthSummary(
            accounts=accounts, physical_assets=assets, history=[], prev_month_net_worth=None
        )

    def test_the_three_sides_are_percentages_of_everything_on_the_sheet(self):
        summary = self._summary(
            [
                (Decimal("6000.00"), AccountType.CHECKING),
                (Decimal("-2000.00"), AccountType.CREDIT),
            ],
            physical=[Decimal("2000.00")],
        )
        split = balance_sheet_split(summary)
        assert split is not None
        assert (split.accounts, split.physical, split.liabilities) == (60.0, 20.0, 20.0)

    def test_an_empty_sheet_has_no_bar_at_all(self):
        # Nothing held, owned or owed is 0/0 three times over; the view is
        # given nothing to draw rather than three zeroes to guard against.
        assert balance_sheet_split(self._summary([])) is None

    def test_a_sheet_of_nothing_but_zero_balances_has_no_bar_either(self):
        assert balance_sheet_split(self._summary([(Decimal("0.00"), AccountType.CHECKING)])) is None

    def test_a_side_below_zero_is_drawn_as_nothing_held(self):
        # An overdrawn current account is still an asset-kind account. Letting
        # its negative into the total would give the other segments more than
        # 100% of it between them, and a segment cannot have negative width.
        summary = self._summary(
            [
                (Decimal("-500.00"), AccountType.CHECKING),
                (Decimal("-1000.00"), AccountType.CREDIT),
            ],
            physical=[Decimal("3000.00")],
        )
        split = balance_sheet_split(summary)
        assert split is not None
        assert split.accounts == 0.0
        assert split.physical == 75.0
        assert split.liabilities == 25.0
        assert split.accounts + split.physical + split.liabilities == 100.0

    def test_an_overpaid_card_widens_the_accounts_segment(self):
        summary = self._summary(
            [
                (Decimal("575.00"), AccountType.CHECKING),
                (Decimal("25.00"), AccountType.CREDIT),
                (Decimal("-200.00"), AccountType.CREDIT),
            ],
            physical=[Decimal("200.00")],
        )
        split = balance_sheet_split(summary)
        assert split is not None
        assert (split.accounts, split.physical, split.liabilities) == (60.0, 20.0, 20.0)

    def test_one_side_alone_takes_the_whole_bar(self):
        summary = self._summary([(Decimal("1200.00"), AccountType.CHECKING)])
        split = balance_sheet_split(summary)
        assert split is not None
        assert (split.accounts, split.physical, split.liabilities) == (100.0, 0.0, 0.0)

    def test_account_assets_leaves_the_flat_and_the_car_out_of_it(self):
        # The bar shows the two separately, so the view must not have to
        # subtract one total from the other to get either.
        summary = self._summary(
            [(Decimal("800.00"), AccountType.CHECKING)], physical=[Decimal("200.00")]
        )
        assert summary.account_assets == Decimal("800.00")
        assert summary.total_assets == Decimal("1000.00")


# ── MonthlyNetWorth.label ─────────────────────────────────────────────────────


class TestMonthlyNetWorthLabel:
    def test_label_january_2025(self):
        m = MonthlyNetWorth(year=2025, month=1, net_worth=Decimal("0"))
        assert m.label == "Jan 2025"

    def test_label_december_2024(self):
        m = MonthlyNetWorth(year=2024, month=12, net_worth=Decimal("0"))
        assert m.label == "Dec 2024"

    def test_label_june(self):
        m = MonthlyNetWorth(year=2023, month=6, net_worth=Decimal("0"))
        assert m.label == "Jun 2023"

    def test_label_format_matches_strftime(self):
        m = MonthlyNetWorth(year=2026, month=3, net_worth=Decimal("500.00"))
        expected = datetime.date(2026, 3, 1).strftime("%b %Y")
        assert m.label == expected


# ── get_summary() — no accounts ───────────────────────────────────────────────


class TestGetSummaryNoAccounts:
    async def test_empty_accounts_list(self, svc: NetWorthService):
        summary = await svc.get_summary()
        assert summary.accounts == []

    async def test_net_worth_is_zero_with_no_accounts(self, svc: NetWorthService):
        summary = await svc.get_summary()
        assert summary.net_worth == Decimal("0")

    async def test_total_assets_zero_with_no_accounts(self, svc: NetWorthService):
        summary = await svc.get_summary()
        assert summary.total_assets == Decimal("0")

    async def test_total_liabilities_zero_with_no_accounts(self, svc: NetWorthService):
        summary = await svc.get_summary()
        assert summary.total_liabilities == Decimal("0")

    async def test_history_has_correct_number_of_entries_default(self, svc: NetWorthService):
        summary = await svc.get_summary()
        assert len(summary.history) == 13

    async def test_history_custom_months(self, svc: NetWorthService):
        summary = await svc.get_summary(history_months=6)
        assert len(summary.history) == 6

    async def test_history_single_month(self, svc: NetWorthService):
        summary = await svc.get_summary(history_months=1)
        assert len(summary.history) == 1

    async def test_history_ordered_oldest_to_newest(self, svc: NetWorthService):
        summary = await svc.get_summary(history_months=3)
        years_months = [(e.year, e.month) for e in summary.history]
        assert years_months == sorted(years_months)

    async def test_history_last_entry_is_current_month(self, svc: NetWorthService):
        summary = await svc.get_summary()
        last = summary.history[-1]
        assert last.year == TODAY.year
        assert last.month == TODAY.month

    async def test_monthly_change_none_when_history_months_is_1(self, svc: NetWorthService):
        summary = await svc.get_summary(history_months=1)
        assert summary.monthly_change is None


# ── get_summary() — accounts only, no transactions ────────────────────────────


class TestGetSummaryAccountsOnly:
    async def test_accounts_sorted_by_name(self, svc: NetWorthService, session: AsyncSession):
        await _make_account(session, name="Zebra", balance=Decimal("100.00"))
        await _make_account(session, name="Apple", balance=Decimal("200.00"))
        await _make_account(session, name="Mango", balance=Decimal("300.00"))
        summary = await svc.get_summary()
        names = [a.name for a in summary.accounts]
        assert names == sorted(names)

    async def test_total_assets_reflects_asset_kind_accounts(
        self, svc: NetWorthService, session: AsyncSession
    ):
        await _make_account(session, name="Savings", balance=Decimal("5000.00"))
        await _make_account(
            session, name="Credit", balance=Decimal("-1000.00"), account_type=AccountType.CREDIT
        )
        summary = await svc.get_summary()
        assert summary.total_assets == Decimal("5000.00")

    async def test_total_liabilities_reflects_credit_accounts(
        self, svc: NetWorthService, session: AsyncSession
    ):
        await _make_account(session, name="Savings", balance=Decimal("5000.00"))
        await _make_account(
            session, name="Credit", balance=Decimal("-1000.00"), account_type=AccountType.CREDIT
        )
        summary = await svc.get_summary()
        assert summary.total_liabilities == Decimal("1000.00")

    async def test_net_worth_assets_minus_liabilities(
        self, svc: NetWorthService, session: AsyncSession
    ):
        await _make_account(session, name="Savings", balance=Decimal("5000.00"))
        await _make_account(
            session, name="Credit", balance=Decimal("-1000.00"), account_type=AccountType.CREDIT
        )
        summary = await svc.get_summary()
        assert summary.net_worth == Decimal("4000.00")

    async def test_all_history_entries_same_net_worth_when_no_transactions(
        self, svc: NetWorthService, session: AsyncSession
    ):
        await _make_account(session, name="Checking", balance=Decimal("2000.00"))
        summary = await svc.get_summary(history_months=13)
        # No transactions means all history entries should equal current net worth.
        for entry in summary.history:
            assert entry.net_worth == summary.net_worth

    async def test_monthly_change_zero_when_no_transactions(
        self, svc: NetWorthService, session: AsyncSession
    ):
        await _make_account(session, name="Checking", balance=Decimal("3000.00"))
        summary = await svc.get_summary(history_months=13)
        assert summary.monthly_change == Decimal("0")

    async def test_zero_balance_account_contributes_nothing(
        self, svc: NetWorthService, session: AsyncSession
    ):
        # A zero-balance checking still sits in the assets column (kind-based),
        # but contributes 0 to the total.
        await _make_account(session, name="Empty", balance=Decimal("0.00"))
        summary = await svc.get_summary()
        assert summary.total_assets == Decimal("0")
        assert summary.total_liabilities == Decimal("0")
        assert summary.net_worth == Decimal("0")


# ── get_summary() — with transactions ─────────────────────────────────────────


class TestGetSummaryWithTransactions:
    async def test_income_in_current_month_reflected_in_last_history_entry(
        self, svc: NetWorthService, session: AsyncSession
    ):
        acc_id = await _make_account(session, name="Checking", balance=Decimal("1500.00"))
        cat_id = await _make_category(session, name="Salary", cat_type=CategoryType.INCOME)
        # Income of 500 this month — net worth is 1500, so prior month net worth = 1500 - 500 = 1000
        await _make_transaction(
            session, acc_id, cat_id, Decimal("500.00"), TransactionType.INCOME, date=TODAY
        )
        await _settle_balance(session, acc_id, Decimal("1500.00"))
        summary = await svc.get_summary(history_months=2)
        assert summary.history[-1].net_worth == Decimal("1500.00")
        assert summary.history[-2].net_worth == Decimal("1000.00")

    async def test_expense_in_current_month_reflected_in_last_history_entry(
        self, svc: NetWorthService, session: AsyncSession
    ):
        acc_id = await _make_account(session, name="Checking", balance=Decimal("800.00"))
        cat_id = await _make_category(session, name="Food", cat_type=CategoryType.EXPENSE)
        # Expense of 200 this month — prior month net worth = 800 + 200 = 1000
        await _make_transaction(
            session, acc_id, cat_id, Decimal("200.00"), TransactionType.EXPENSE, date=TODAY
        )
        await _settle_balance(session, acc_id, Decimal("800.00"))
        summary = await svc.get_summary(history_months=2)
        assert summary.history[-1].net_worth == Decimal("800.00")
        assert summary.history[-2].net_worth == Decimal("1000.00")

    async def test_monthly_change_positive_when_income_exceeds_expenses(
        self, svc: NetWorthService, session: AsyncSession
    ):
        acc_id = await _make_account(session, name="Checking", balance=Decimal("2000.00"))
        inc_cat_id = await _make_category(session, name="Salary", cat_type=CategoryType.INCOME)
        exp_cat_id = await _make_category(session, name="Food", cat_type=CategoryType.EXPENSE)
        # Net this month: +1000 income, -300 expense = +700
        await _make_transaction(
            session, acc_id, inc_cat_id, Decimal("1000.00"), TransactionType.INCOME, date=TODAY
        )
        await _make_transaction(
            session, acc_id, exp_cat_id, Decimal("300.00"), TransactionType.EXPENSE, date=TODAY
        )
        summary = await svc.get_summary(history_months=2)
        assert summary.monthly_change == Decimal("700.00")

    async def test_monthly_change_negative_when_expenses_exceed_income(
        self, svc: NetWorthService, session: AsyncSession
    ):
        acc_id = await _make_account(session, name="Checking", balance=Decimal("500.00"))
        inc_cat_id = await _make_category(session, name="Salary", cat_type=CategoryType.INCOME)
        exp_cat_id = await _make_category(session, name="Food", cat_type=CategoryType.EXPENSE)
        # Net this month: +100 income, -600 expense = -500
        await _make_transaction(
            session, acc_id, inc_cat_id, Decimal("100.00"), TransactionType.INCOME, date=TODAY
        )
        await _make_transaction(
            session, acc_id, exp_cat_id, Decimal("600.00"), TransactionType.EXPENSE, date=TODAY
        )
        summary = await svc.get_summary(history_months=2)
        assert summary.monthly_change == Decimal("-500.00")

    async def test_transaction_in_prior_month_affects_correct_history_slot(
        self, svc: NetWorthService, session: AsyncSession
    ):
        acc_id = await _make_account(session, name="Checking", balance=Decimal("1000.00"))
        cat_id = await _make_category(session, name="Salary", cat_type=CategoryType.INCOME)
        # Compute the month that will land in history[-2] (one month ago) by arithmetic
        total_months = TODAY.year * 12 + TODAY.month - 1
        last_month_total = total_months - 1
        last_month_year, last_month_month = last_month_total // 12, last_month_total % 12 + 1
        last_month_date = datetime.date(last_month_year, last_month_month, 15)
        # Income of 400 placed in the previous calendar month
        await _make_transaction(
            session, acc_id, cat_id, Decimal("400.00"), TransactionType.INCOME, date=last_month_date
        )
        await _settle_balance(session, acc_id, Decimal("1000.00"))
        summary = await svc.get_summary(history_months=3)
        # history[-1] = current month (1000, no tx here)
        # history[-2] = last month — has the 400 income, so the entry records net_worth BEFORE
        #               subtracting it; running starts at 1000, so history[-2] = 1000 still
        # After subtracting 400: running = 600
        # history[-3] = two months ago = 600
        assert summary.history[-1].net_worth == Decimal("1000.00")
        assert summary.history[-2].net_worth == Decimal("1000.00")
        assert summary.history[-3].net_worth == Decimal("600.00")

    async def test_history_months_1_monthly_change_is_none(
        self, svc: NetWorthService, session: AsyncSession
    ):
        acc_id = await _make_account(session, name="Checking", balance=Decimal("500.00"))
        cat_id = await _make_category(session, name="Salary", cat_type=CategoryType.INCOME)
        await _make_transaction(
            session, acc_id, cat_id, Decimal("200.00"), TransactionType.INCOME, date=TODAY
        )
        summary = await svc.get_summary(history_months=1)
        assert summary.monthly_change is None

    async def test_history_months_2_gives_monthly_change(
        self, svc: NetWorthService, session: AsyncSession
    ):
        acc_id = await _make_account(session, name="Checking", balance=Decimal("1200.00"))
        cat_id = await _make_category(session, name="Salary", cat_type=CategoryType.INCOME)
        await _make_transaction(
            session, acc_id, cat_id, Decimal("200.00"), TransactionType.INCOME, date=TODAY
        )
        summary = await svc.get_summary(history_months=2)
        assert summary.monthly_change is not None
        assert summary.monthly_change == Decimal("200.00")


# ── Internal transfers net to zero across accounts ────────────────────────────


class TestInternalTransfersNetToZero:
    """A transfer between two of the user's own accounts moves no net worth.

    History now rolls transfer legs back the same way the current balance adds
    them forward (``signed_ledger_amount``), so both legs are reflected and
    cancel — rather than the legs being skipped, which left a lone leg sitting
    in the current balance but not the history.
    """

    async def test_internal_transfer_does_not_affect_net_worth_history(
        self, svc: NetWorthService, session: AsyncSession
    ):
        source_id = await _make_account(session, name="Checking", balance=Decimal("1000.00"))
        target_id = await _make_account(session, name="Savings", balance=Decimal("1000.00"))
        # 500 moved between the two accounts this month: -500 on source, +500 on
        # target. Net worth is 2000 before and after, in every history month.
        await _make_internal_transfer(session, source_id, target_id, Decimal("500.00"), date=TODAY)
        summary = await svc.get_summary(history_months=2)
        assert summary.history[-1].net_worth == Decimal("2000.00")
        assert summary.history[-2].net_worth == Decimal("2000.00")
        assert summary.monthly_change == Decimal("0")

    async def test_internal_transfer_mixed_with_real_income(
        self, svc: NetWorthService, session: AsyncSession
    ):
        source_id = await _make_account(session, name="Checking", balance=Decimal("1300.00"))
        target_id = await _make_account(session, name="Savings", balance=Decimal("0.00"))
        inc_cat_id = await _make_category(session, name="Salary", cat_type=CategoryType.INCOME)
        # Real income of 300 this month lifts net worth; the paired transfer of
        # 500 between the accounts does not.
        await _make_transaction(
            session, source_id, inc_cat_id, Decimal("300.00"), TransactionType.INCOME, date=TODAY
        )
        await _make_internal_transfer(session, source_id, target_id, Decimal("500.00"), date=TODAY)
        summary = await svc.get_summary(history_months=2)
        # Only the 300 income should be counted
        assert summary.monthly_change == Decimal("300.00")


# ── account snapshot institution_name ────────────────────────────────────────


class TestAccountSnapshotInstitutionName:
    async def test_institution_name_is_none_without_institution(
        self, svc: NetWorthService, session: AsyncSession
    ):
        await _make_account(session, name="Lone Account", balance=Decimal("100.00"))
        summary = await svc.get_summary()
        assert summary.accounts[0].institution_name is None


# ── AccountSnapshot currency & balance_in_default ────────────────────────────


class TestAccountSnapshotCurrency:
    def _snap(
        self, balance: Decimal, currency: str = "PLN", balance_in_default: Decimal | None = None
    ) -> AccountSnapshot:
        return AccountSnapshot(
            id=1,
            name="Test",
            type=AccountType.CHECKING,
            institution_name=None,
            balance=balance,
            currency=currency,
            balance_in_default=balance_in_default if balance_in_default is not None else balance,
        )

    def test_currency_field_stored(self):
        snap = self._snap(Decimal("100.00"), currency="EUR")
        assert snap.currency == "EUR"

    def test_balance_in_default_computed_correctly(self):
        # 100 EUR * 4.25 = 425 PLN
        snap = self._snap(Decimal("100.00"), currency="EUR", balance_in_default=Decimal("425.00"))
        assert snap.balance_in_default == Decimal("425.00")

    def test_is_asset_by_kind_regardless_of_currency(self):
        # Kind-based classification ignores balance sign/currency — a CHECKING
        # account is always an asset.
        snap = AccountSnapshot(
            id=1,
            name="Test",
            type=AccountType.CHECKING,
            institution_name=None,
            balance=Decimal("-50.00"),
            currency="EUR",
            balance_in_default=Decimal("100.00"),
        )
        assert snap.is_asset is True

    def test_is_asset_false_for_credit_kind(self):
        snap = AccountSnapshot(
            id=1,
            name="Credit EUR",
            type=AccountType.CREDIT,
            institution_name=None,
            balance=Decimal("-100.00"),
            currency="EUR",
            balance_in_default=Decimal("-425.00"),
        )
        assert snap.is_asset is False

    def test_asset_value_uses_balance_in_default(self):
        snap = self._snap(Decimal("200.00"), currency="USD", balance_in_default=Decimal("760.00"))
        assert snap.asset_value == Decimal("760.00")

    def test_liability_value_uses_balance_in_default(self):
        snap = AccountSnapshot(
            id=1,
            name="Credit EUR",
            type=AccountType.CREDIT,
            institution_name=None,
            balance=Decimal("-100.00"),
            currency="EUR",
            balance_in_default=Decimal("-425.00"),
        )
        assert snap.liability_value == Decimal("425.00")


# ── get_summary() — multi-currency rate conversion ────────────────────────────


async def _add_rate(
    session: AsyncSession,
    from_currency: str,
    to_currency: str,
    rate: Decimal,
    on_date: datetime.date | None = None,
) -> None:
    svc = CurrencyRateService(session)
    await svc.create(
        CurrencyRateCreate(
            date=on_date or TODAY,
            from_currency=from_currency,
            to_currency=to_currency,
            rate=rate,
        )
    )


class TestGetSummaryMultiCurrency:
    async def test_eur_account_converted_via_rate(
        self, svc: NetWorthService, session: AsyncSession
    ):
        await _make_account(session, name="Euro Acc", balance=Decimal("100.00"), currency="EUR")
        await _add_rate(session, "EUR", "PLN", Decimal("4.25"))
        summary = await svc.get_summary(default_currency="PLN")
        snap = summary.accounts[0]
        assert snap.currency == "EUR"
        assert snap.balance_in_default == Decimal("425.00")

    async def test_pln_account_with_default_pln_unchanged(
        self, svc: NetWorthService, session: AsyncSession
    ):
        await _make_account(session, name="PLN Acc", balance=Decimal("1000.00"), currency="PLN")
        summary = await svc.get_summary(default_currency="PLN")
        snap = summary.accounts[0]
        assert snap.balance_in_default == Decimal("1000.00")

    async def test_total_assets_sums_balance_in_default(
        self, svc: NetWorthService, session: AsyncSession
    ):
        # 100 EUR @ 4.25 = 425 PLN, 200 PLN = 200 PLN → total = 625 PLN
        await _make_account(session, name="Euro Acc", balance=Decimal("100.00"), currency="EUR")
        await _make_account(session, name="PLN Acc", balance=Decimal("200.00"), currency="PLN")
        await _add_rate(session, "EUR", "PLN", Decimal("4.25"))
        summary = await svc.get_summary(default_currency="PLN")
        assert summary.total_assets == Decimal("625.00")

    async def test_unknown_currency_falls_back_to_1_to_1(
        self, svc: NetWorthService, session: AsyncSession
    ):
        """When no rate is in the DB for a currency, falls back to 1:1 — no crash."""
        await _make_account(session, name="CHF Acc", balance=Decimal("50.00"), currency="CHF")
        # No CHF rate in DB
        summary = await svc.get_summary(default_currency="PLN")
        snap = summary.accounts[0]
        assert snap.balance_in_default == Decimal("50.00")
        assert snap.rate_known is False

    async def test_no_foreign_accounts_no_crash(self, svc: NetWorthService, session: AsyncSession):
        """No foreign currency accounts — get_summary() must not raise."""
        await _make_account(session, name="PLN Acc", balance=Decimal("100.00"), currency="PLN")
        summary = await svc.get_summary()
        assert summary.accounts[0].balance_in_default == Decimal("100.00")

    async def test_net_worth_uses_converted_balances(
        self, svc: NetWorthService, session: AsyncSession
    ):
        await _make_account(session, name="Euro Asset", balance=Decimal("200.00"), currency="EUR")
        await _make_account(
            session,
            name="Euro Credit",
            balance=Decimal("-50.00"),
            currency="EUR",
            account_type=AccountType.CREDIT,
        )
        await _add_rate(session, "EUR", "PLN", Decimal("4.00"))
        summary = await svc.get_summary(default_currency="PLN")
        # assets: 200 * 4 = 800, liabilities: 50 * 4 = 200, net = 600
        assert summary.total_assets == Decimal("800.00")
        assert summary.total_liabilities == Decimal("200.00")
        assert summary.net_worth == Decimal("600.00")

    async def test_default_currency_in_summary(self, svc: NetWorthService, session: AsyncSession):
        summary = await svc.get_summary(default_currency="EUR")
        assert summary.default_currency == "EUR"

    async def test_pln_account_is_default_currency(
        self, svc: NetWorthService, session: AsyncSession
    ):
        """PLN account with default_currency=PLN needs no rate entry in DB."""
        await _make_account(session, name="PLN Acc", balance=Decimal("500.00"), currency="PLN")
        summary = await svc.get_summary(default_currency="PLN")
        snap = summary.accounts[0]
        assert snap.balance_in_default == Decimal("500.00")
        assert snap.rate_known is True

    async def test_inverse_rate_used_when_direct_missing(
        self, svc: NetWorthService, session: AsyncSession
    ):
        """If EUR→PLN is missing but PLN→EUR exists, service uses the inverse."""
        await _make_account(session, name="Euro Acc", balance=Decimal("100.00"), currency="EUR")
        # Store PLN→EUR (inverse); service should find EUR→PLN = 1/0.235... ≈ 4.25
        await _add_rate(session, "PLN", "EUR", Decimal("1") / Decimal("4.25"))
        summary = await svc.get_summary(default_currency="PLN")
        snap = summary.accounts[0]
        assert abs(snap.balance_in_default - Decimal("425.00")) < Decimal("0.01")


# ── Deltas (30d, YTD) and per-month asset/liability split ────────────────────


class TestDeltas:
    async def test_delta_30d_none_when_history_has_one_entry(
        self, svc: NetWorthService, session: AsyncSession
    ):
        await _make_account(session, balance=Decimal("1000.00"))
        summary = await svc.get_summary(history_months=1)
        assert summary.delta_30d is None

    async def test_delta_30d_zero_when_no_transactions(
        self, svc: NetWorthService, session: AsyncSession
    ):
        await _make_account(session, balance=Decimal("1000.00"))
        summary = await svc.get_summary(history_months=2)
        assert summary.delta_30d == Decimal("0")

    async def test_delta_30d_reflects_current_month_income(
        self, svc: NetWorthService, session: AsyncSession
    ):
        acc_id = await _make_account(session, balance=Decimal("1500.00"))
        cat_id = await _make_category(session)
        await _make_transaction(
            session, acc_id, cat_id, Decimal("500.00"), TransactionType.INCOME, date=TODAY
        )
        summary = await svc.get_summary(history_months=2)
        # current = 1500, history[-2] = 1000, delta = +500
        assert summary.delta_30d == Decimal("500.00")

    async def test_delta_ytd_none_when_only_current_month_in_history(
        self, svc: NetWorthService, session: AsyncSession
    ):
        await _make_account(session, balance=Decimal("1000.00"))
        summary = await svc.get_summary(history_months=1)
        assert summary.delta_ytd is None

    async def test_delta_ytd_computes_from_january_baseline(
        self, svc: NetWorthService, session: AsyncSession
    ):
        """YTD delta uses the first history entry in the current year as baseline."""
        await _make_account(session, balance=Decimal("2000.00"))
        # 13 months of history reach back to January of this year. In January
        # itself the only in-year entry is the current month, so there is no
        # baseline and the documented answer is None.
        summary = await svc.get_summary(history_months=13)
        if TODAY.month == 1:
            assert summary.delta_ytd is None
        else:
            # With no transactions, net worth is constant → YTD delta = 0.
            assert summary.delta_ytd == Decimal("0")


class TestMonthlySplit:
    async def test_monthly_history_includes_total_assets_and_liabilities(
        self, svc: NetWorthService, session: AsyncSession
    ):
        await _make_account(session, name="Checking", balance=Decimal("3000.00"))
        await _make_account(
            session, name="Card", balance=Decimal("-500.00"), account_type=AccountType.CREDIT
        )
        summary = await svc.get_summary(history_months=3)
        for entry in summary.history:
            # With no transactions, assets/liabilities are constant.
            assert entry.total_assets == Decimal("3000.00")
            assert entry.total_liabilities == Decimal("500.00")
            assert entry.net_worth == Decimal("2500.00")

    async def test_monthly_history_rolls_back_per_account(
        self, svc: NetWorthService, session: AsyncSession
    ):
        """Income on the checking side raises current assets; history[-2] shows pre-income state."""
        acc_id = await _make_account(session, balance=Decimal("1500.00"))
        cat_id = await _make_category(session)
        await _make_transaction(
            session, acc_id, cat_id, Decimal("500.00"), TransactionType.INCOME, date=TODAY
        )
        await _settle_balance(session, acc_id, Decimal("1500.00"))
        summary = await svc.get_summary(history_months=2)
        assert summary.history[-1].total_assets == Decimal("1500.00")
        assert summary.history[-2].total_assets == Decimal("1000.00")

    async def test_monthly_history_liabilities_tracked_separately(
        self, svc: NetWorthService, session: AsyncSession
    ):
        """Payments against a credit card should not inflate the assets line."""
        credit_id = await _make_account(
            session, balance=Decimal("-200.00"), account_type=AccountType.CREDIT, name="Card"
        )
        cat_id = await _make_category(session, cat_type=CategoryType.EXPENSE)
        # -200 today, after a 300 expense this month: the card ended last
        # month overpaid by 100.
        await _make_transaction(
            session, credit_id, cat_id, Decimal("300.00"), TransactionType.EXPENSE, date=TODAY
        )
        await _settle_balance(session, credit_id, Decimal("-200.00"))
        summary = await svc.get_summary(history_months=2)
        # The overpaid month holds an asset; it does not owe a negative amount.
        assert summary.history[-1].total_assets == Decimal("0.00")
        assert summary.history[-1].total_liabilities == Decimal("200.00")
        assert summary.history[-1].net_worth == Decimal("-200.00")
        assert summary.history[-2].total_assets == Decimal("100.00")
        assert summary.history[-2].total_liabilities == Decimal("0.00")
        assert summary.history[-2].net_worth == Decimal("100.00")
