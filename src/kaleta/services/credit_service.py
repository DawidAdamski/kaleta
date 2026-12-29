# SPDX-License-Identifier: AGPL-3.0-or-later
"""Credit cards and loans — utilization, amortisation, status computation."""

from __future__ import annotations

import builtins
import calendar
import datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ConflictError, NotFoundError, ValidationError
from kaleta.models.account import Account, AccountType
from kaleta.models.credit import CreditCardProfile, LoanProfile
from kaleta.schemas.credit import (
    DEFAULT_MIN_PAYMENT_PCT,
    AmortisationRow,
    CardCreate,
    CardUpdate,
    CardView,
    CreditAccountOption,
    CreditCardProfileCreate,
    CreditCardProfileUpdate,
    CreditStatus,
    LoanCreate,
    LoanProfileCreate,
    LoanProfileUpdate,
    LoanSchedule,
    LoanView,
    UtilizationLevel,
)
from kaleta.services.account_service import AccountService
from kaleta.services.text_order import text_key

# Grace period between the statement date and the overdue threshold. We treat
# the payment_due_day as the hard cutoff — a balance paid on or before that day
# is on-time; after it, overdue.
GRACE_DAYS = 0

#: From these shares of the limit a card's use is medium, then high.
UTILIZATION_MEDIUM = Decimal("0.3")
UTILIZATION_HIGH = Decimal("0.7")


class CreditService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── Credit-card CRUD ─────────────────────────────────────────────────

    async def create_card(self, payload: CreditCardProfileCreate) -> CreditCardProfile:
        """A card on an existing credit account that has no card or loan yet."""
        await self._free_credit_account(payload.account_id)
        profile = _card_profile(payload.account_id, payload)
        self.session.add(profile)
        await self._commit_profile()
        await self.session.refresh(profile)
        return profile

    async def add_card(self, data: CardCreate) -> CardView:
        """A card on a chosen credit account, or on a new one: all of it, or nothing."""
        if data.account_id is not None:
            account_id = (await self._free_credit_account(data.account_id)).id
        else:
            account_id = await self._new_credit_account(data.name, owed=data.owed)
        self.session.add(_card_profile(account_id, data))
        await self._commit_profile()
        return await self._card_of_account(account_id)

    async def change_card(self, card_id: int, data: CardUpdate) -> CardView:
        """Change a card's terms, or move it to another credit account without a profile.

        Moving it is how a card made on an empty account gets to the account with the
        transactions; the empty account stays, for the member to delete.
        """
        profile = (
            await self.session.execute(
                select(CreditCardProfile).where(CreditCardProfile.id == card_id).with_for_update()
            )
        ).scalar_one_or_none()
        if profile is None:
            raise NotFoundError(f"Card {card_id} not found", message_key="credit.err_card_gone")
        changes = data.model_dump(exclude_unset=True, exclude={"account_id"})
        if data.account_id is not None and data.account_id != profile.account_id:
            await self._free_credit_account(data.account_id)
            profile.account_id = data.account_id
        for key, value in changes.items():
            if value is not None:
                setattr(profile, key, value)
        account_id = profile.account_id
        await self._commit_profile()
        return await self._card_of_account(account_id)

    async def free_credit_accounts(self) -> builtins.list[CreditAccountOption]:
        """Credit accounts with no card and no loan, by name: where a card can go."""
        result = await self.session.execute(
            select(Account).where(
                Account.type == AccountType.CREDIT,
                Account.id.not_in(select(CreditCardProfile.account_id)),
                Account.id.not_in(select(LoanProfile.account_id)),
            )
        )
        accounts = sorted(result.scalars().all(), key=lambda a: text_key(a.name))
        balances = await AccountService(self.session).balances([a.id for a in accounts])
        return [
            CreditAccountOption(id=a.id, name=a.name, currency=a.currency, balance=balances[a.id])
            for a in accounts
        ]

    async def _free_credit_account(self, account_id: int) -> Account:
        """The account a profile is about to go on, locked; refused unless it may."""
        account = (
            await self.session.execute(
                select(Account).where(Account.id == account_id).with_for_update()
            )
        ).scalar_one_or_none()
        if account is None:
            raise ValidationError(
                f"Account {account_id} does not exist",
                message_key="credit.err_account_gone",
                field="account_id",
            )
        if account.type != AccountType.CREDIT:
            raise ValidationError(
                "A card or a loan goes on a credit account",
                message_key="credit.err_not_credit_account",
                params={"name": account.name},
                field="account_id",
            )
        taken = await self.session.execute(
            select(CreditCardProfile.id)
            .where(CreditCardProfile.account_id == account_id)
            .union_all(select(LoanProfile.id).where(LoanProfile.account_id == account_id))
        )
        if taken.first() is not None:
            raise ConflictError(
                "This account has a card or a loan already",
                message_key="credit.err_account_taken",
                params={"name": account.name},
                field="account_id",
            )
        return account

    async def _new_credit_account(self, name: str | None, *, owed: Decimal) -> int:
        """A CREDIT account owing ``owed``, flushed and not committed: its profile comes next."""
        if name is None:
            raise ValidationError(
                "A new account needs a name", message_key="credit.err_name_required", field="name"
            )
        account = Account(name=name, type=AccountType.CREDIT, opening_balance=-owed)
        self.session.add(account)
        await self.session.flush()
        return account.id

    async def _commit_profile(self) -> None:
        """Commit; two profiles on one account at the same time end in a conflict."""
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(
                "This account has a card or a loan already",
                message_key="credit.err_account_taken_now",
                field="account_id",
            ) from exc

    async def _card_of_account(self, account_id: int) -> CardView:
        return next(card for card in await self.list_cards() if card.account_id == account_id)

    async def update_card(
        self, profile_id: int, payload: CreditCardProfileUpdate
    ) -> CreditCardProfile | None:
        result = await self.session.execute(
            select(CreditCardProfile).where(CreditCardProfile.id == profile_id)
        )
        profile = result.scalar_one_or_none()
        if profile is None:
            return None
        for key, value in payload.model_dump(exclude_unset=True).items():
            setattr(profile, key, value)
        await self.session.commit()
        await self.session.refresh(profile)
        return profile

    async def get_card_by_account(self, account_id: int) -> CreditCardProfile | None:
        result = await self.session.execute(
            select(CreditCardProfile).where(CreditCardProfile.account_id == account_id)
        )
        return result.scalar_one_or_none()

    async def list_cards(self) -> builtins.list[CardView]:
        """Join Accounts (type=CREDIT) with their CreditCardProfile."""
        result = await self.session.execute(
            select(Account, CreditCardProfile)
            .join(CreditCardProfile, CreditCardProfile.account_id == Account.id)
            .where(Account.type == AccountType.CREDIT)
        )
        rows = sorted(result.all(), key=lambda row: text_key(row[0].name))
        balances = await AccountService(self.session).balances([a.id for a, _ in rows])
        today = datetime.date.today()
        views: list[CardView] = []
        for account, profile in rows:
            # Current balance on a credit card is negative when money owed —
            # normalise to positive "amount owed".
            balance_owed = abs(min(balances[account.id], Decimal("0")))
            utilization = _compute_utilization(balance_owed, profile.credit_limit)
            min_payment = compute_min_payment(
                balance=balance_owed,
                pct=profile.min_payment_pct,
                floor=profile.min_payment_floor,
            )
            due = next_due_date(profile.payment_due_day, today)
            status = _card_status(balance_owed, due, today)
            views.append(
                CardView(
                    id=profile.id,
                    account_id=account.id,
                    account_name=account.name,
                    currency=account.currency,
                    current_balance=balance_owed,
                    credit_limit=profile.credit_limit,
                    utilization_pct=utilization,
                    utilization_level=utilization_level(utilization),
                    min_payment=min_payment,
                    next_due_at=due,
                    status=status,
                    statement_day=profile.statement_day,
                    payment_due_day=profile.payment_due_day,
                    min_payment_pct=profile.min_payment_pct,
                    min_payment_floor=profile.min_payment_floor,
                    apr=profile.apr,
                )
            )
        return views

    # ── Loan CRUD ────────────────────────────────────────────────────────

    async def create_loan(self, payload: LoanProfileCreate) -> LoanProfile:
        """A loan on an existing credit account that has no card or loan yet."""
        await self._free_credit_account(payload.account_id)
        profile = _loan_profile(payload.account_id, payload, payload.start_date)
        self.session.add(profile)
        await self._commit_profile()
        await self.session.refresh(profile)
        return profile

    async def add_loan(self, data: LoanCreate) -> LoanView:
        """A loan with its new credit account, owing the principal: both, or neither."""
        account_id = await self._new_credit_account(data.name, owed=data.principal)
        start = data.start_date or datetime.date.today()
        self.session.add(_loan_profile(account_id, data, start))
        await self._commit_profile()
        return next(loan for loan in await self.list_loans() if loan.account_id == account_id)

    async def loan_schedule(self, loan_id: int, *, limit: int) -> LoanSchedule:
        """The first ``limit`` months of a loan's schedule, and how many there are."""
        profile = await self.session.get(LoanProfile, loan_id)
        if profile is None:
            raise NotFoundError(f"Loan {loan_id} not found", message_key="credit.err_loan_gone")
        rows = amortisation_schedule(profile)
        return LoanSchedule(total=len(rows), rows=rows[:limit])

    async def update_loan(self, profile_id: int, payload: LoanProfileUpdate) -> LoanProfile | None:
        result = await self.session.execute(select(LoanProfile).where(LoanProfile.id == profile_id))
        profile = result.scalar_one_or_none()
        if profile is None:
            return None
        data = payload.model_dump(exclude_unset=True)
        for key, value in data.items():
            setattr(profile, key, value)
        # If a contract field changed, recompute the monthly payment.
        if any(k in data for k in ("principal", "apr", "term_months")):
            profile.monthly_payment = compute_monthly_payment(
                profile.principal, profile.apr, profile.term_months
            )
        await self.session.commit()
        await self.session.refresh(profile)
        return profile

    async def get_loan_by_account(self, account_id: int) -> LoanProfile | None:
        result = await self.session.execute(
            select(LoanProfile).where(LoanProfile.account_id == account_id)
        )
        return result.scalar_one_or_none()

    async def list_loans(self) -> builtins.list[LoanView]:
        result = await self.session.execute(
            select(Account, LoanProfile)
            .join(LoanProfile, LoanProfile.account_id == Account.id)
            .order_by(LoanProfile.start_date)
        )
        today = datetime.date.today()
        views: list[LoanView] = []
        for account, profile in result.all():
            months_elapsed = _months_between(profile.start_date, today)
            months_elapsed = max(0, min(months_elapsed, profile.term_months))
            schedule = amortisation_schedule(profile)
            remaining = (
                schedule[months_elapsed - 1].remaining_principal
                if months_elapsed > 0
                else profile.principal
            )
            due = _loan_next_due(profile, today)
            status = _loan_status(profile, months_elapsed, today)
            views.append(
                LoanView(
                    id=profile.id,
                    account_id=account.id,
                    account_name=account.name,
                    currency=account.currency,
                    principal=profile.principal,
                    apr=profile.apr,
                    term_months=profile.term_months,
                    monthly_payment=profile.monthly_payment,
                    start_date=profile.start_date,
                    months_elapsed=months_elapsed,
                    progress=loan_progress(months_elapsed, profile.term_months),
                    remaining_balance=remaining,
                    next_due_at=due,
                    status=status,
                )
            )
        return views

    async def amortisation(self, account_id: int) -> builtins.list[AmortisationRow]:
        profile = await self.get_loan_by_account(account_id)
        if profile is None:
            return []
        return amortisation_schedule(profile)


# ── Pure helpers (exported so tests can exercise them without a session) ─────


def utilization_level(utilization: Decimal) -> UtilizationLevel:
    """Under 30% of the limit is low, under 70% medium, from 70% high."""
    if utilization >= UTILIZATION_HIGH:
        return UtilizationLevel.HIGH
    if utilization >= UTILIZATION_MEDIUM:
        return UtilizationLevel.MEDIUM
    return UtilizationLevel.LOW


def loan_progress(months_elapsed: int, term_months: int) -> Decimal:
    """The share of the term behind us, 0 to 1."""
    if term_months <= 0:
        return Decimal("0")
    return (Decimal(months_elapsed) / Decimal(term_months)).quantize(Decimal("0.0001"))


def _card_profile(account_id: int, data: CreditCardProfileCreate | CardCreate) -> CreditCardProfile:
    return CreditCardProfile(
        account_id=account_id,
        credit_limit=data.credit_limit,
        statement_day=data.statement_day,
        payment_due_day=data.payment_due_day,
        min_payment_pct=(
            DEFAULT_MIN_PAYMENT_PCT if data.min_payment_pct is None else data.min_payment_pct
        ),
        min_payment_floor=data.min_payment_floor,
        apr=data.apr,
    )


def _loan_profile(
    account_id: int, data: LoanProfileCreate | LoanCreate, start: datetime.date
) -> LoanProfile:
    return LoanProfile(
        account_id=account_id,
        principal=data.principal,
        apr=data.apr,
        term_months=data.term_months,
        start_date=start,
        monthly_payment=compute_monthly_payment(data.principal, data.apr, data.term_months),
    )


def compute_monthly_payment(principal: Decimal, apr: Decimal, term_months: int) -> Decimal:
    """Standard fixed-rate annuity: P * r / (1 - (1+r)^-n).

    APR is given as a percentage (e.g. 12.50 = 12.5%). Returns a 2-dp Decimal.
    """
    if term_months <= 0:
        return Decimal("0.00")
    if apr <= 0:
        return (principal / Decimal(term_months)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    monthly_rate = apr / Decimal("100") / Decimal("12")
    factor = (Decimal("1") + monthly_rate) ** term_months
    payment = principal * monthly_rate * factor / (factor - Decimal("1"))
    return payment.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def amortisation_schedule(profile: LoanProfile) -> builtins.list[AmortisationRow]:
    """Per-month principal/interest breakdown. Last row absorbs rounding so
    the schedule's principal-paid column sums exactly to the initial principal.
    """
    rows: list[AmortisationRow] = []
    remaining = profile.principal
    monthly_rate = profile.apr / Decimal("100") / Decimal("12")
    payment = profile.monthly_payment
    for month_idx in range(1, profile.term_months + 1):
        interest = (remaining * monthly_rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        principal_paid = payment - interest
        if month_idx == profile.term_months:
            # Absorb rounding residue into the last principal payment.
            principal_paid = remaining
            interest = (payment - principal_paid).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        remaining = (remaining - principal_paid).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        rows.append(
            AmortisationRow(
                month=month_idx,
                date=_add_months(profile.start_date, month_idx - 1),
                payment=payment,
                principal_paid=principal_paid.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
                interest_paid=interest,
                remaining_principal=max(remaining, Decimal("0")),
            )
        )
    return rows


def compute_min_payment(*, balance: Decimal, pct: Decimal, floor: Decimal) -> Decimal:
    """Minimum payment = max(pct × balance, floor), capped at the balance."""
    if balance <= 0:
        return Decimal("0.00")
    by_pct = (balance * pct).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return min(balance, max(by_pct, floor))


def next_due_date(payment_due_day: int, today: datetime.date) -> datetime.date:
    """Return the next ``payment_due_day`` on or after today."""
    if today.day <= payment_due_day:
        return _clamp_to_month_day(today.year, today.month, payment_due_day)
    # Roll to next month.
    year = today.year + (1 if today.month == 12 else 0)
    month = 1 if today.month == 12 else today.month + 1
    return _clamp_to_month_day(year, month, payment_due_day)


def _compute_utilization(balance_owed: Decimal, limit: Decimal) -> Decimal:
    if limit <= 0:
        return Decimal("0")
    return (balance_owed / limit).quantize(Decimal("0.0001"))


def _card_status(balance_owed: Decimal, due: datetime.date, today: datetime.date) -> CreditStatus:
    if balance_owed <= 0:
        return CreditStatus.ON_TIME
    if today > due + datetime.timedelta(days=GRACE_DAYS):
        return CreditStatus.OVERDUE
    # Within 5 days of the due date with a balance pending → "grace".
    if (due - today).days <= 5:
        return CreditStatus.GRACE
    return CreditStatus.ON_TIME


def _loan_next_due(profile: LoanProfile, today: datetime.date) -> datetime.date:
    """Loans bill on the same day-of-month as the start date."""
    return next_due_date(profile.start_date.day, today)


def _loan_status(profile: LoanProfile, months_elapsed: int, today: datetime.date) -> CreditStatus:
    if months_elapsed >= profile.term_months:
        return CreditStatus.ON_TIME  # already paid off per schedule
    due = _loan_next_due(profile, today)
    if (due - today).days <= 5:
        return CreditStatus.GRACE
    return CreditStatus.ON_TIME


def _months_between(start: datetime.date, end: datetime.date) -> int:
    return (end.year - start.year) * 12 + (end.month - start.month)


def _add_months(d: datetime.date, months: int) -> datetime.date:
    total = d.month - 1 + months
    year = d.year + total // 12
    month = total % 12 + 1
    return _clamp_to_month_day(year, month, d.day)


def _clamp_to_month_day(year: int, month: int, day: int) -> datetime.date:
    last_day = calendar.monthrange(year, month)[1]
    return datetime.date(year, month, min(day, last_day))


__all__ = [
    "CreditService",
    "amortisation_schedule",
    "compute_min_payment",
    "compute_monthly_payment",
    "loan_progress",
    "next_due_date",
    "utilization_level",
]
