# SPDX-License-Identifier: AGPL-3.0-or-later
"""Shared helpers for BackupService round-trip tests."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.db.base import Base
from kaleta.models import (
    Account,
    AccountType,
    ApiToken,
    AppEvent,
    Asset,
    AssetType,
    AuditLog,
    Budget,
    BugReport,
    BugReportStatus,
    CategorisationRule,
    Category,
    CategoryType,
    Counterparty,
    CreditCardProfile,
    CurrencyRate,
    DismissedCandidate,
    DismissedPayeeMerge,
    DismissedTransferPair,
    GiftCell,
    GiftOccasion,
    GiftPerson,
    Holding,
    HoldingPurchase,
    HoldingValuation,
    ImportRule,
    ImportRun,
    Institution,
    InstitutionType,
    InstrumentKind,
    IrregularItem,
    IrregularSourceKind,
    IrregularSuggestionDismissal,
    LoanDirection,
    LoanProfile,
    LoanStatus,
    MemberPreference,
    MonthlyReadiness,
    Notification,
    NotificationKind,
    NotificationPreference,
    NotificationReceipt,
    NotificationSettings,
    NotificationSource,
    Payee,
    PayeeAutoMerge,
    PersonalLoan,
    PersonalLoanRepayment,
    PlannedOccurrenceSkip,
    PlannedTransaction,
    RecurrenceFrequency,
    ReserveFund,
    ReserveFundBackingMode,
    ReserveFundKind,
    RuleMatchMode,
    SavedReport,
    Subscription,
    SubscriptionStatus,
    Tag,
    Transaction,
    TransactionSplit,
    TransactionType,
    User,
    UserMfa,
    YearlyPlan,
    transaction_tags,
)
from kaleta.services.backup_service import _backup_tables, _restorable_tables


async def row_counts(session: AsyncSession) -> dict[str, int]:
    counts: dict[str, int] = {}
    for table in _backup_tables():
        # Core statements, so the family's schema is translated in.
        result = await session.execute(
            select(func.count()).select_from(Base.metadata.tables[table])
        )
        counts[table] = int(result.scalar_one())
    return counts


async def wipe_family_data(session: AsyncSession) -> None:
    """Delete what a restore replaces; logins, tokens and second factors stay."""
    for table in reversed(_restorable_tables()):
        await session.execute(delete(Base.metadata.tables[table]))
    await session.commit()


async def seed_every_model(session: AsyncSession) -> None:
    """Insert at least one row into every ORM table (incl. association tables)."""
    user = User(username="backup-user", password_hash="argon2-not-a-real-hash")
    session.add(user)
    await session.flush()

    institution = Institution(name="mBank", type=InstitutionType.BANK, color="#000000")
    session.add(institution)
    await session.flush()

    account = Account(
        name="Checking",
        type=AccountType.CHECKING,
        opening_balance=Decimal("1000.00"),
        currency="PLN",
        institution_id=institution.id,
        user_id=user.id,
    )
    credit_account = Account(
        name="Credit card",
        type=AccountType.CREDIT,
        opening_balance=Decimal("-200.00"),
        currency="PLN",
        institution_id=institution.id,
        user_id=user.id,
    )
    loan_account = Account(
        name="Car loan",
        type=AccountType.CREDIT,
        opening_balance=Decimal("-5000.00"),
        currency="PLN",
        user_id=user.id,
    )
    session.add_all([account, credit_account, loan_account])
    await session.flush()

    category = Category(name="Food", type=CategoryType.EXPENSE, user_id=user.id)
    session.add(category)
    await session.flush()

    session.add(
        CategorisationRule(
            pattern="LIDL",
            match_mode=RuleMatchMode.CONTAINS,
            category_id=category.id,
            is_active=True,
            priority=0,
            user_id=user.id,
        )
    )
    session.add(
        ImportRule(
            filename_pattern="mbank-*.csv",
            account_id=account.id,
            column_mapping={"date": 0, "amount": 1, "description": 2},
            is_active=True,
            user_id=user.id,
        )
    )
    session.add(
        ImportRun(
            account_id=account.id,
            filename="mbank-2024-06.csv",
            profile="mbank",
            imported_count=1,
            skipped_count=0,
            row_date_min=date(2024, 6, 1),
            row_date_max=date(2024, 6, 1),
            user_id=user.id,
        )
    )

    payee = Payee(name="Biedronka", user_id=user.id)
    lidl = Payee(name="Lidl", user_id=user.id)
    session.add_all([payee, lidl])
    await session.flush()
    # Both payees got their name identity at flush; add the merge tables' rows.
    session.add(DismissedPayeeMerge(first_payee_id=payee.id, second_payee_id=lidl.id))
    session.add(
        PayeeAutoMerge(
            keeper_id=payee.id,
            merged_name="Biedronka 123",
            score=0.95,
            snapshot={"fields": {"name": "Biedronka 123"}, "identity_ids": []},
        )
    )
    await session.flush()

    tag = Tag(name="groceries", color="#112233", user_id=user.id)
    session.add(tag)
    await session.flush()

    txn = Transaction(
        account_id=account.id,
        category_id=category.id,
        payee_id=payee.id,
        amount=Decimal("42.50"),
        type=TransactionType.EXPENSE,
        date=date(2024, 6, 1),
        description="Weekly shop",
        is_split=True,
        user_id=user.id,
    )
    session.add(txn)
    await session.flush()

    session.add(
        TransactionSplit(
            transaction_id=txn.id,
            category_id=category.id,
            amount=Decimal("42.50"),
            note="all food",
        )
    )
    await session.execute(transaction_tags.insert().values(transaction_id=txn.id, tag_id=tag.id))

    session.add(
        Budget(
            category_id=category.id,
            amount=Decimal("800.00"),
            month=6,
            year=2024,
            user_id=user.id,
        )
    )
    session.add(
        Asset(
            name="Bike",
            type=AssetType.OTHER,
            value=Decimal("1500.00"),
            description="City bike",
            user_id=user.id,
        )
    )
    session.add(
        CurrencyRate(
            date=date(2024, 6, 1),
            from_currency="EUR",
            to_currency="PLN",
            rate=Decimal("4.300000"),
        )
    )
    session.add(
        CreditCardProfile(
            account_id=credit_account.id,
            credit_limit=Decimal("10000.00"),
            statement_day=5,
            payment_due_day=25,
            user_id=user.id,
        )
    )
    session.add(
        LoanProfile(
            account_id=loan_account.id,
            principal=Decimal("20000.00"),
            apr=Decimal("7.50"),
            term_months=48,
            start_date=date(2023, 1, 1),
            monthly_payment=Decimal("480.00"),
            user_id=user.id,
        )
    )
    rent = PlannedTransaction(
        name="Rent",
        amount=Decimal("2500.00"),
        type=TransactionType.EXPENSE,
        account_id=account.id,
        category_id=category.id,
        frequency=RecurrenceFrequency.MONTHLY,
        start_date=date(2024, 1, 1),
        user_id=user.id,
    )
    session.add(rent)
    await session.flush()
    session.add(
        PlannedOccurrenceSkip(planned_transaction_id=rent.id, occurrence_date=date(2024, 2, 1))
    )
    session.add(
        Subscription(
            payee_id=payee.id,
            category_id=category.id,
            name="Netflix",
            amount=Decimal("43.00"),
            cadence_days=30,
            first_seen_at=date(2024, 1, 15),
            next_expected_at=date(2024, 7, 15),
            status=SubscriptionStatus.ACTIVE,
            user_id=user.id,
        )
    )
    session.add(
        DismissedCandidate(
            payee_id=payee.id,
            merchant_key=None,
            amount_bucket="40-50",
        )
    )
    refund = Transaction(
        account_id=account.id,
        amount=Decimal("42.50"),
        type=TransactionType.INCOME,
        date=date(2024, 6, 2),
        description="Refund",
        user_id=user.id,
    )
    session.add(refund)
    await session.flush()
    session.add(DismissedTransferPair(first_transaction_id=txn.id, second_transaction_id=refund.id))

    counterparty = Counterparty(name="Anna Kowalska", user_id=user.id)
    session.add(counterparty)
    await session.flush()
    loan = PersonalLoan(
        counterparty_id=counterparty.id,
        direction=LoanDirection.OUTGOING,
        principal=Decimal("500.00"),
        currency="PLN",
        opened_at=date(2024, 3, 1),
        status=LoanStatus.OUTSTANDING,
        user_id=user.id,
    )
    session.add(loan)
    await session.flush()
    session.add(
        PersonalLoanRepayment(
            loan_id=loan.id,
            amount=Decimal("100.00"),
            date=date(2024, 4, 1),
            note="partial",
            linked_transaction_id=None,
        )
    )

    session.add(
        ReserveFund(
            name="Emergency",
            kind=ReserveFundKind.EMERGENCY,
            target_amount=Decimal("10000.00"),
            backing_mode=ReserveFundBackingMode.ACCOUNT,
            backing_account_id=account.id,
            emergency_multiplier=6,
            user_id=user.id,
        )
    )
    irregular = ReserveFund(
        name="Irregular",
        kind=ReserveFundKind.IRREGULAR,
        target_amount=Decimal("3000.00"),
        backing_mode=ReserveFundBackingMode.ACCOUNT,
        backing_account_id=account.id,
        user_id=user.id,
    )
    session.add(irregular)
    await session.flush()
    session.add(
        IrregularItem(
            fund_id=irregular.id,
            name="Car insurance",
            yearly_amount=Decimal("1200.00"),
            due_month=3,
            source_planned_id=rent.id,
            user_id=user.id,
        )
    )
    session.add(
        IrregularSuggestionDismissal(source_kind=IrregularSourceKind.SUBSCRIPTION, source_key="999")
    )
    gift_person = GiftPerson(name="Mum", user_id=user.id)
    gift_occasion = GiftOccasion(name="Birthday", user_id=user.id)
    session.add_all([gift_person, gift_occasion])
    await session.flush()
    session.add(
        GiftCell(
            year=2024,
            person_id=gift_person.id,
            occasion_id=gift_occasion.id,
            amount=Decimal("200.00"),
            note="flowers",
            user_id=user.id,
        )
    )
    holding = Holding(
        name="World ETF", symbol="ETFW", kind=InstrumentKind.ETF, currency="PLN", user_id=user.id
    )
    session.add(holding)
    await session.flush()
    session.add_all(
        [
            HoldingPurchase(
                holding_id=holding.id,
                purchased_on=date(2024, 6, 1),
                units=Decimal("2.5"),
                unit_price=Decimal("100.00"),
                transaction_id=txn.id,
            ),
            HoldingValuation(
                holding_id=holding.id, valued_on=date(2024, 6, 30), unit_price=Decimal("110.00")
            ),
        ]
    )
    session.add(
        MonthlyReadiness(
            year=2024,
            month=6,
            stage_1_done=True,
            seen_planned_ids="[]",
        )
    )
    notification = Notification(
        kind=NotificationKind.SUBS_REVIEW,
        source_kind=NotificationSource.SYSTEM,
        source_id=0,
        event_date=date(2024, 4, 1),
        target_date=date(2024, 4, 1),
    )
    session.add(notification)
    await session.flush()
    session.add_all(
        [
            NotificationReceipt(notification_id=notification.id, user_id=user.id),
            NotificationSettings(enabled=True),
            NotificationPreference(
                user_id=user.id, email=True, webhook_url="https://hooks.example.test/x"
            ),
        ]
    )
    session.add(
        YearlyPlan(
            year=2024,
            income_lines="[]",
            fixed_lines="[]",
            variable_lines="[]",
            reserves_lines="[]",
        )
    )
    session.add(
        SavedReport(
            name="Monthly spend",
            config='{"group_by":"category"}',
            user_id=user.id,
        )
    )
    session.add(
        ApiToken(
            token_hash="a" * 64,
            label="ci",
            user_id=user.id,
        )
    )
    session.add(
        UserMfa(
            user_id=user.id,
            totp_secret="JBSWY3DPEHPK3PXP",
            enabled_at=datetime(2024, 6, 1, 12, 0, 0, tzinfo=UTC),
            last_used_counter=1,
            recovery_codes_hash="[]",
        )
    )
    session.add(
        AuditLog(
            timestamp=datetime(2024, 6, 1, 12, 0, 0, tzinfo=UTC),
            operation="INSERT",
            table_name="accounts",
            record_id=account.id,
            old_data=None,
            new_data='{"name":"Checking"}',
            reverted=False,
        )
    )
    session.add(
        AppEvent(
            event_id="TESTEV01",
            occurred_at=datetime(2024, 6, 1, 12, 0, 0, tzinfo=UTC),
            level="ERROR",
            route="/test",
            exception_class="RuntimeError",
            stack_hash="abc123",
            stack_trace="(test)",
            app_version="test",
            user_id=user.id,
        )
    )
    session.add(
        BugReport(
            report_id="TESTBUG1",
            created_at=datetime(2024, 6, 1, 12, 5, 0, tzinfo=UTC),
            user_id=user.id,
            session_id="backup-session",
            summary="Backup round-trip",
            description="Seeded so every table carries a row.",
            event_ids=["TESTEV01"],
            route="/test",
            app_version="test",
            status=BugReportStatus.NEW,
        )
    )
    session.add(
        MemberPreference(
            user_id=user.id,
            key="dashboard_layout",
            value=[{"id": "ytd_summary", "cols": 2, "rows": 2}],
        )
    )
    await session.commit()
