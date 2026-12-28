# SPDX-License-Identifier: AGPL-3.0-or-later
"""Service for planned (scheduled / recurring) transactions."""

from __future__ import annotations

import builtins
import calendar
import datetime
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, delete, func, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from kaleta.exceptions import ConflictError, NotFoundError, ValidationError
from kaleta.models.account import Account
from kaleta.models.category import Category, CategoryType
from kaleta.models.payee import Payee
from kaleta.models.planned_occurrence_skip import PlannedOccurrenceSkip
from kaleta.models.planned_transaction import PlannedTransaction, RecurrenceFrequency
from kaleta.models.transaction import Transaction, TransactionType, TransferDirection
from kaleta.schemas.planned_transaction import (
    END_BEFORE_START_KEY,
    PlannedTransactionCreate,
    PlannedTransactionUpdate,
)
from kaleta.services.payee_service import PayeeService
from kaleta.services.text_order import text_key
from kaleta.services.transaction_service import TransactionService

logger = logging.getLogger(__name__)

#: How many days back "Post due" looks when a member has chosen nothing, and at most.
DEFAULT_OVERDUE_DAYS = 30
MAX_OVERDUE_DAYS = 180

CHOOSE_KEY = "errors.field.choose"

# Columns a partial update may leave out but never clear: they are NOT NULL.
_NOT_NULL_FIELDS = frozenset(
    {"name", "amount", "type", "account_id", "frequency", "interval", "start_date", "is_active"}
)

# ── Date arithmetic helpers ───────────────────────────────────────────────────


def _add_months(d: datetime.date, months: int) -> datetime.date:
    """Add `months` to date, clamping day to valid month range."""
    total = d.month + months
    year = d.year + (total - 1) // 12
    month = (total - 1) % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return datetime.date(year, month, day)


def _advance(d: datetime.date, frequency: RecurrenceFrequency, interval: int) -> datetime.date:
    """Return the next occurrence date by advancing `d` by one recurrence step."""
    if frequency == RecurrenceFrequency.DAILY:
        return d + datetime.timedelta(days=interval)
    if frequency == RecurrenceFrequency.WEEKLY:
        return d + datetime.timedelta(weeks=interval)
    if frequency == RecurrenceFrequency.BIWEEKLY:
        return d + datetime.timedelta(weeks=2 * interval)
    if frequency == RecurrenceFrequency.MONTHLY:
        return _add_months(d, interval)
    if frequency == RecurrenceFrequency.QUARTERLY:
        return _add_months(d, 3 * interval)
    if frequency == RecurrenceFrequency.YEARLY:
        try:
            return d.replace(year=d.year + interval)
        except ValueError:  # Feb 29 in non-leap year
            return d.replace(year=d.year + interval, day=28)
    return d  # ONCE — no advance


#: An imported row settles a planned occurrence dated this many days either side.
MATCH_DATE_TOLERANCE_DAYS = 3
#: …and an income or expense within this much of the planned amount. A transfer
#: (a standing order between accounts) must match to the grosz.
MATCH_AMOUNT_TOLERANCE_PCT = Decimal("0.10")


def _settled_date() -> ColumnElement[datetime.date]:
    """The occurrence a ledger row settles: the stored one, else its own date."""
    return func.coalesce(Transaction.planned_occurrence_date, Transaction.date)


def amount_matches(planned: Decimal, actual: Decimal, tx_type: TransactionType) -> bool:
    """Does ``actual`` settle a planned amount of ``planned`` for a row of ``tx_type``?"""
    planned, actual = abs(planned), abs(actual)
    if tx_type == TransactionType.TRANSFER:
        return actual == planned
    return abs(actual - planned) <= planned * MATCH_AMOUNT_TOLERANCE_PCT


# ── Occurrence data ───────────────────────────────────────────────────────────


@dataclass
class PlannedOccurrence:
    date: datetime.date
    planned_id: int
    name: str
    amount: Decimal
    type: TransactionType
    account_id: int
    account_name: str
    category_id: int | None
    category_name: str | None
    #: How often the plan repeats: every ``interval`` × ``frequency``.
    frequency: RecurrenceFrequency = RecurrenceFrequency.ONCE
    interval: int = 1


@dataclass
class DayAggregate:
    """Per-day totals used by the Payment Calendar grid cell."""

    date: datetime.date
    inflow: Decimal
    outflow: Decimal
    occurrences: builtins.list[PlannedOccurrence]

    @property
    def net(self) -> Decimal:
        return self.inflow - self.outflow


@dataclass
class MonthGrid:
    """Calendar data for a single month plus a bucket of overdue items.

    Only days that have at least one occurrence are present in ``days``.
    ``overdue`` holds occurrences whose date fell in the trailing lookback
    window (default 30 days before the first of the month) — they are
    surfaced as a "needs attention" bucket in the calendar sidebar.
    """

    year: int
    month: int
    days: dict[datetime.date, DayAggregate]
    overdue: builtins.list[PlannedOccurrence]

    def total_inflow(self) -> Decimal:
        return sum((d.inflow for d in self.days.values()), Decimal("0"))

    def total_outflow(self) -> Decimal:
        return sum((d.outflow for d in self.days.values()), Decimal("0"))

    def total_net(self) -> Decimal:
        return self.total_inflow() - self.total_outflow()


@dataclass(frozen=True)
class PlannedListRow:
    """One plan of the list of plans, with the names it points to and its next date."""

    plan: PlannedTransaction
    account_name: str
    target_account_name: str | None
    category_name: str | None
    payee_name: str | None
    signed_amount: Decimal
    next_occurrence: datetime.date | None


def overdue_window_days(stored: object) -> int:
    """How many days back "Post due" looks: what a member chose, as it was kept.

    Zero, nothing or no number means the default; more than the most is the most.
    """
    if not isinstance(stored, (int, float, str)) or isinstance(stored, bool):
        return DEFAULT_OVERDUE_DAYS
    try:
        days = int(stored)
    except (ValueError, OverflowError):
        return DEFAULT_OVERDUE_DAYS
    return min(days, MAX_OVERDUE_DAYS) if days > 0 else DEFAULT_OVERDUE_DAYS


# ── Service ───────────────────────────────────────────────────────────────────


class PlannedTransactionService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def _opts(self) -> builtins.list[Any]:
        return [
            selectinload(PlannedTransaction.account),
            selectinload(PlannedTransaction.category),
        ]

    async def list_rows(
        self, *, today: datetime.date | None = None
    ) -> builtins.list[PlannedListRow]:
        """Every plan as the list of plans shows it, in the order of ``list``.

        A fixed number of queries whatever the number of plans: the plans, then
        one each for their accounts, categories and payees (``selectinload``),
        and one for the accounts transfers arrive on when there is a transfer.
        """
        today = today or datetime.date.today()
        stmt = select(PlannedTransaction).options(
            *self._opts(), selectinload(PlannedTransaction.payee)
        )
        plans = sorted(
            (await self._session.execute(stmt)).scalars().all(),
            key=lambda p: (p.start_date, text_key(p.name)),
        )
        target_ids = {p.target_account_id for p in plans if p.target_account_id is not None}
        targets: dict[int, str] = {}
        if target_ids:
            found = await self._session.execute(select(Account).where(Account.id.in_(target_ids)))
            targets = {account.id: account.name for account in found.scalars()}
        return [
            PlannedListRow(
                plan=p,
                account_name=p.account.name,
                target_account_name=(
                    targets.get(p.target_account_id) if p.target_account_id is not None else None
                ),
                category_name=p.category.name if p.category is not None else None,
                payee_name=p.payee.name if p.payee is not None else None,
                signed_amount=abs(p.amount) if p.type == TransactionType.INCOME else -abs(p.amount),
                next_occurrence=self.next_occurrence(p, today),
            )
            for p in plans
        ]

    async def list(self, *, active: bool | None = None) -> builtins.list[PlannedTransaction]:
        """Every plan by start date, then name; ``active`` keeps only (in)active ones."""
        stmt = select(PlannedTransaction).options(*self._opts())
        if active is not None:
            stmt = stmt.where(PlannedTransaction.is_active.is_(active))
        result = await self._session.execute(stmt)
        return sorted(result.scalars().all(), key=lambda p: (p.start_date, text_key(p.name)))

    async def get(self, pt_id: int) -> PlannedTransaction | None:
        stmt = (
            select(PlannedTransaction).where(PlannedTransaction.id == pt_id).options(*self._opts())
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def _check_references(
        self,
        *,
        account_id: int | None = None,
        target_account_id: int | None = None,
        category_id: int | None = None,
        payee_id: int | None = None,
    ) -> None:
        """Refuse an id that points nowhere before it reaches a foreign key."""
        checks: builtins.list[
            tuple[int | None, type[Account | Category | Payee], str, str, str]
        ] = [
            (account_id, Account, "Account", "unknown_account", "account_id"),
            (target_account_id, Account, "Target account", "unknown_account", "target_account_id"),
            (category_id, Category, "Category", "unknown_category", "category_id"),
            (payee_id, Payee, "Payee", "unknown_payee", "payee_id"),
        ]
        for ref_id, model, label, code, field in checks:
            if ref_id is not None and await self._session.get(model, ref_id) is None:
                raise ValidationError(
                    f"{label} {ref_id} does not exist",
                    code=code,
                    message_key=CHOOSE_KEY,
                    field=field,
                )

    async def _check_category(self, *, tx_type: TransactionType, category_id: int | None) -> None:
        """A plan's category is of its own type; a transfer has none."""
        if category_id is None:
            return
        if tx_type == TransactionType.TRANSFER:
            raise ValidationError(
                "A transfer has no category",
                code="category_on_transfer",
                message_key="errors.planned_transaction.category_on_transfer",
                field="category_id",
            )
        category = await self._session.get(Category, category_id)
        wanted = CategoryType.INCOME if tx_type == TransactionType.INCOME else CategoryType.EXPENSE
        if category is not None and category.type != wanted:
            raise ValidationError(
                f"Category {category_id} is not an {wanted.value} category",
                code="category_type",
                message_key=f"errors.planned_transaction.category_not_{wanted.value}",
                field="category_id",
            )

    @staticmethod
    def _check_dates(start_date: datetime.date, end_date: datetime.date | None) -> None:
        if end_date is not None and end_date < start_date:
            raise ValidationError(
                "The end date must not be before the start date",
                code="end_before_start",
                message_key=END_BEFORE_START_KEY,
                field="end_date",
            )

    async def _payee_of(self, payee_id: int | None, payee_name: str | None) -> int | None:
        """The payee a plan names: by id, or by a typed name matched or created now.

        Not committed here: the plan's own commit keeps both, a refusal neither.
        """
        if payee_id is not None or payee_name is None:
            return payee_id
        return (await PayeeService(self._session).match_or_create_from_name(payee_name)).id

    @staticmethod
    def _check_target(
        *, tx_type: TransactionType, account_id: int, target_account_id: int | None
    ) -> None:
        """A target account makes a two-leg transfer, so it needs one and a second account.

        Checked on the plan as it will be after the update, so turning a
        transfer with a target into an expense is refused as well.
        """
        if target_account_id is None:
            return
        if tx_type != TransactionType.TRANSFER:
            raise ValidationError(
                "Only a transfer can have a target account",
                code="target_requires_transfer",
                message_key="errors.planned_transaction.target_requires_transfer",
                field="target_account_id",
            )
        if target_account_id == account_id:
            raise ValidationError(
                "The target account must differ from the account",
                code="target_is_source",
                message_key="transactions.dest_same_as_src",
                field="target_account_id",
            )

    async def create(self, payload: PlannedTransactionCreate) -> PlannedTransaction:
        """Refused as a whole: a payee typed by name is kept only with the plan."""
        pt = await self.add(payload)
        await self._session.commit()
        return await self.get(pt.id)  # type: ignore[return-value]

    async def add(self, payload: PlannedTransactionCreate) -> PlannedTransaction:
        """``create`` without the commit, for a write of several steps; the caller commits."""
        await self._check_references(
            account_id=payload.account_id,
            target_account_id=payload.target_account_id,
            category_id=payload.category_id,
            payee_id=payload.payee_id,
        )
        self._check_target(
            tx_type=payload.type,
            account_id=payload.account_id,
            target_account_id=payload.target_account_id,
        )
        await self._check_category(tx_type=payload.type, category_id=payload.category_id)
        self._check_dates(payload.start_date, payload.end_date)
        values = payload.model_dump(exclude={"payee_name"})
        values["payee_id"] = await self._payee_of(payload.payee_id, payload.payee_name)
        pt = PlannedTransaction(**values)
        self._session.add(pt)
        await self._session.flush()
        return pt

    async def update(
        self, pt_id: int, payload: PlannedTransactionUpdate
    ) -> PlannedTransaction | None:
        pt = await self._session.get(PlannedTransaction, pt_id)
        if pt is None:
            return None
        data = payload.model_dump(exclude_unset=True)
        cleared = sorted(k for k in _NOT_NULL_FIELDS if k in data and data[k] is None)
        if cleared:
            raise ValidationError(
                f"These fields cannot be null: {', '.join(cleared)}", code="null_field"
            )
        # Only a reference that changes is checked, so an unrelated edit still saves.
        new_account = data.get("account_id")
        new_category = data.get("category_id")
        new_target = data.get("target_account_id")
        new_payee = data.get("payee_id")
        await self._check_references(
            account_id=new_account if new_account != pt.account_id else None,
            target_account_id=new_target if new_target != pt.target_account_id else None,
            category_id=new_category if new_category != pt.category_id else None,
            payee_id=new_payee if new_payee != pt.payee_id else None,
        )
        if {"type", "account_id", "target_account_id"} & data.keys():
            self._check_target(
                tx_type=data.get("type") or pt.type,
                account_id=data.get("account_id") or pt.account_id,
                target_account_id=data.get("target_account_id", pt.target_account_id),
            )
        if {"type", "category_id"} & data.keys():
            await self._check_category(
                tx_type=data.get("type") or pt.type,
                category_id=data.get("category_id", pt.category_id),
            )
        if {"start_date", "end_date"} & data.keys():
            self._check_dates(
                data.get("start_date") or pt.start_date, data.get("end_date", pt.end_date)
            )
        payee_name = data.pop("payee_name", None)
        if payee_name is not None and data.get("payee_id") is None:
            data["payee_id"] = await self._payee_of(None, payee_name)
        for key, val in data.items():
            setattr(pt, key, val)
        await self._session.commit()
        return await self.get(pt_id)

    async def delete(self, pt_id: int) -> bool:
        pt = await self._session.get(PlannedTransaction, pt_id)
        if pt is None:
            return False
        await self._session.delete(pt)
        await self._session.commit()
        return True

    async def toggle_active(self, pt_id: int) -> PlannedTransaction | None:
        pt = await self._session.get(PlannedTransaction, pt_id)
        if pt is None:
            return None
        pt.is_active = not pt.is_active
        await self._session.commit()
        return await self.get(pt_id)

    async def link_history(
        self, planned: PlannedTransaction, transaction_ids: Sequence[int]
    ) -> None:
        """Point the charges a detector found at the plan made from them.

        Shared by every "turn a detection into a plan" path (the radar's
        "Plan it", the subscription detector's "Create planned transaction"),
        so a plan carries its own evidence trail. Only charges predating
        ``start_date`` are linked — a charge on or after it would collide
        with a real posted occurrence. ``(planned_transaction_id, date)`` is
        unique, so at most one charge per date is linked; the rest keep their
        existing link (or none). The caller commits.
        """
        if not transaction_ids:
            return
        result = await self._session.execute(
            select(Transaction)
            .where(
                Transaction.id.in_(transaction_ids),
                Transaction.planned_transaction_id.is_(None),
                Transaction.date < planned.start_date,
            )
            .order_by(Transaction.date)
        )
        seen_dates: set[datetime.date] = set()
        for tx in result.scalars().all():
            if tx.date in seen_dates:
                continue
            seen_dates.add(tx.date)
            tx.planned_transaction_id = planned.id

    # ── Occurrence logic ──────────────────────────────────────────────────────

    def next_occurrence(
        self,
        pt: PlannedTransaction,
        after: datetime.date | None = None,
    ) -> datetime.date | None:
        """Compute the next occurrence of `pt` after `after` (defaults to today)."""
        today = after or datetime.date.today()
        current = pt.start_date

        if pt.frequency == RecurrenceFrequency.ONCE:
            if current > today and (pt.end_date is None or current <= pt.end_date):
                return current
            return None

        # Advance until strictly after today
        while current <= today:
            current = _advance(current, pt.frequency, pt.interval)

        if pt.end_date and current > pt.end_date:
            return None
        return current

    async def get_occurrences(
        self,
        start_date: datetime.date,
        end_date: datetime.date,
        account_id: int | None = None,
        active_only: bool = True,
        *,
        exclude_posted: bool = False,
        planned_id: int | None = None,
    ) -> builtins.list[PlannedOccurrence]:
        """Generate every occurrence of planned transactions in [start_date, end_date].

        ``planned_id`` limits the result to that one plan.
        """
        stmt = select(PlannedTransaction).options(*self._opts())
        if planned_id is not None:
            stmt = stmt.where(PlannedTransaction.id == planned_id)
        if active_only:
            stmt = stmt.where(PlannedTransaction.is_active.is_(True))
        if account_id is not None:
            stmt = stmt.where(PlannedTransaction.account_id == account_id)

        result = await self._session.execute(stmt)
        planned_list = builtins.list(result.scalars().all())

        occurrences: builtins.list[PlannedOccurrence] = []
        for p in planned_list:
            # Skip plans that ended before our window
            if p.end_date and p.end_date < start_date:
                continue

            if p.frequency == RecurrenceFrequency.ONCE:
                if start_date <= p.start_date <= end_date:
                    occurrences.append(self._make_occurrence(p.start_date, p))
                continue

            # Fast-forward to the first occurrence >= start_date
            current = p.start_date
            while current < start_date:
                nxt = _advance(current, p.frequency, p.interval)
                if nxt <= current:  # safety: broken advance
                    break
                current = nxt
                if p.end_date and current > p.end_date:
                    break

            # Collect all occurrences within the window
            while current <= end_date:
                if p.end_date and current > p.end_date:
                    break
                if current >= start_date:
                    occurrences.append(self._make_occurrence(current, p))
                current = _advance(current, p.frequency, p.interval)

        if exclude_posted and occurrences:
            posted = await self._posted_keys({(o.planned_id, o.date) for o in occurrences})
            occurrences = [o for o in occurrences if (o.planned_id, o.date) not in posted]

        occurrences.sort(key=lambda o: o.date)
        return occurrences

    # ── Upcoming rows for the ledger ──────────────────────────────────────────

    @staticmethod
    def upcoming_window(
        days: int,
        *,
        today: datetime.date,
        date_from: datetime.date | None = None,
        date_to: datetime.date | None = None,
    ) -> tuple[datetime.date, datetime.date] | None:
        """The stretch of days to look ahead over, or ``None`` for no window.

        The window starts today — what fell before it either reached the ledger
        as a real row or is overdue, which the Payment Calendar owns — and is
        clipped to whatever date range the caller has filtered down to, so a
        range that ends in the past opens no window at all.
        """
        if days <= 0:
            return None
        start = max(today, date_from) if date_from else today
        end = today + datetime.timedelta(days=days)
        if date_to:
            end = min(end, date_to)
        return None if start > end else (start, end)

    async def upcoming_for_ledger(
        self,
        start_date: datetime.date,
        end_date: datetime.date,
        *,
        account_ids: builtins.list[int] | None = None,
        category_ids: builtins.list[int] | None = None,
        tx_types: builtins.list[TransactionType] | None = None,
        search: str | None = None,
    ) -> builtins.list[PlannedOccurrence]:
        """Occurrences in ``[start_date, end_date]`` that the ledger should show.

        The filters the ledger applies to its actuals, applied to the
        occurrences too — a list narrowed to one account must not grow a
        planned row belonging to another. ``search`` is the one that is not
        quite the same rule: a plan has no description, so it matches the
        plan's name, and it folds case in Python where the ledger's own search
        runs as SQL ``ILIKE``.

        Already-posted occurrences are left out: the ledger is holding the
        real transaction for them, and a row promising money that has already
        moved would be counted twice by eye.
        """
        if start_date > end_date:
            return []

        occurrences = await self.get_occurrences(
            start_date,
            end_date,
            active_only=True,
            exclude_posted=True,
        )

        needle = (search or "").strip().lower()
        return [
            occ
            for occ in occurrences
            if (not account_ids or occ.account_id in account_ids)
            and (not category_ids or occ.category_id in category_ids)
            and (not tx_types or occ.type in tx_types)
            and (not needle or needle in occ.name.lower())
        ]

    @staticmethod
    def planned_row_key(planned_id: int, occurrence_date: datetime.date) -> str:
        """The id an upcoming row carries: ``planned:<plan id>:<ISO date>``.

        A string, so it can never be mistaken for a transaction id by anything
        that deletes or totals by id. Built and parsed in one place, because
        the browser hands the key straight back on a click.
        """
        return f"planned:{planned_id}:{occurrence_date.isoformat()}"

    @staticmethod
    def parse_planned_row_key(row_key: object) -> tuple[int, datetime.date] | None:
        """Split a planned row's key back into its parts, or ``None``.

        The browser sends back whatever the row carried, so a key that is not
        one of ours — a stale event, a hand-edited payload — has to come back
        as ``None`` rather than raise inside a click handler.
        """
        parts = row_key.split(":") if isinstance(row_key, str) else []
        if len(parts) != 3 or parts[0] != "planned":
            return None
        try:
            return int(parts[1]), datetime.date.fromisoformat(parts[2])
        except ValueError:
            return None

    @staticmethod
    def build_upcoming_rows(
        occurrences: builtins.list[PlannedOccurrence],
        today: datetime.date,
    ) -> builtins.list[dict[str, Any]]:
        """Shape occurrences like ledger rows so both can share one table.

        The row carries everything the table's body slot reads, plus the marks
        that tell a promise from a fact: ``is_planned``, the plan behind it and
        how many days out it falls. The id is a string key of its own — a
        planned row must never collide with a transaction id, because the
        selection bar's delete button works off those ids.
        """
        rows: builtins.list[dict[str, Any]] = []
        for occ in occurrences:
            rows.append(  # noqa: PERF401 — large display-row dict; a comprehension would not read better (cold path)
                {
                    "id": PlannedTransactionService.planned_row_key(occ.planned_id, occ.date),
                    # Nobody has added this occurrence yet ("Added by" reads a dash).
                    "user_id": None,
                    "planned_id": occ.planned_id,
                    "is_planned": True,
                    "days_ahead": (occ.date - today).days,
                    "date": str(occ.date),
                    "date_short": TransactionService.short_date(occ.date),
                    "account": occ.account_name,
                    "description": occ.name[:55],
                    "notes": "",
                    "has_notes": False,
                    "category": occ.category_name or "—",
                    "has_splits": False,
                    "split_count": 0,
                    "split_tooltip": "",
                    "type": occ.type.value,
                    # Nothing has been paid yet, so it cannot pay for a purchase.
                    "investment_contribution": False,
                    "amount": TransactionService.format_signed_amount(occ.amount, occ.type),
                    "amount_value": str(TransactionService.signed_amount(occ.amount, occ.type)),
                    "tags": "",
                    "tags_data": [],
                    "sep_label": "",
                }
            )
        return rows

    async def grid_for_month(
        self,
        year: int,
        month: int,
        *,
        account_id: int | None = None,
        active_only: bool = True,
        overdue_window_days: int = 30,
    ) -> MonthGrid:
        """Return per-day aggregates for the month plus overdue bucket.

        Overdue items are occurrences whose date falls within
        ``[month_start - overdue_window_days, month_start)`` and have not
        yet been posted to the ledger.
        """
        first = datetime.date(year, month, 1)
        last_day = calendar.monthrange(year, month)[1]
        last = datetime.date(year, month, last_day)

        occurrences = await self.get_occurrences(
            first,
            last,
            account_id=account_id,
            active_only=active_only,
            exclude_posted=True,
        )

        days: dict[datetime.date, DayAggregate] = {}
        for occ in occurrences:
            cell = days.get(occ.date)
            if cell is None:
                cell = DayAggregate(
                    date=occ.date,
                    inflow=Decimal("0"),
                    outflow=Decimal("0"),
                    occurrences=[],
                )
                days[occ.date] = cell
            amt = abs(occ.amount)
            if occ.type == TransactionType.INCOME:
                cell.inflow += amt
            elif occ.type == TransactionType.EXPENSE:
                cell.outflow += amt
            cell.occurrences.append(occ)

        overdue_start = first - datetime.timedelta(days=overdue_window_days)
        overdue_end = first - datetime.timedelta(days=1)
        overdue: builtins.list[PlannedOccurrence] = []
        if overdue_end >= overdue_start:
            overdue = await self.get_occurrences(
                overdue_start,
                overdue_end,
                account_id=account_id,
                active_only=active_only,
                exclude_posted=True,
            )

        return MonthGrid(year=year, month=month, days=days, overdue=overdue)

    async def post_occurrence(
        self,
        planned_id: int,
        occurrence_date: datetime.date,
    ) -> Transaction:
        """Post one planned occurrence as a real transaction (idempotent)."""
        tx = await self._ensure_posted(planned_id, occurrence_date)
        await self._session.commit()
        fetched = await self._get_transaction(tx.id)
        if fetched is None:
            raise RuntimeError(f"Transaction {tx.id} missing right after posting.")
        return fetched

    async def post_occurrences(
        self,
        occurrences: Sequence[PlannedOccurrence],
    ) -> builtins.list[Transaction]:
        """Post exactly these occurrences and nothing else (idempotent).

        ``post_due`` decides for itself what is due, by a window and a date.
        This posts the list it was handed, which is what a caller needs when
        it has already shown the user a set of occurrences and offered to
        post *that* set — a button labelled with a count must not post more
        rows than it counted. One savepoint and one commit, so the whole set
        lands or none of it does.
        """
        if not occurrences:
            return []
        posted: builtins.list[Transaction] = []
        # One savepoint around the batch, not one commit at the end of it: an
        # item that cannot be posted — a plan deleted between the strip being
        # drawn and its button being pressed — would otherwise leave the rows
        # before it in the session, to be committed by whatever ran next.
        # One entry per occurrence, not per item handed in: the same
        # (plan, date) twice is one ledger row, and a caller that counts what
        # came back would otherwise report a row it did not write.
        wanted = builtins.list(dict.fromkeys((o.planned_id, o.date) for o in occurrences))
        async with self._session.begin_nested():
            for planned_id, occurrence_date in wanted:
                posted.append(await self._ensure_posted(planned_id, occurrence_date))
        # The savepoint has flushed, so every row has its id; read them before
        # the commit expires the instances, and wake them all with one query
        # rather than one per row.
        ids = [tx.id for tx in posted]
        await self._session.commit()
        stmt = select(Transaction).where(Transaction.id.in_(ids))
        by_id = {tx.id: tx for tx in (await self._session.execute(stmt)).scalars()}
        missing = [tx_id for tx_id in ids if tx_id not in by_id]
        if missing:
            # These ids were committed by the line above, in this session, so
            # this cannot happen; if it ever does, say so as a domain error
            # the view can put in a toast rather than as a bare KeyError that
            # reaches the user as a 500. Returning the short list silently
            # would tell the strip's button it posted fewer than it did.
            raise ConflictError(
                f"Posted rows went missing after commit: {missing}",
                message_key="errors.planned_transaction.posted_rows_missing",
                params={"missing": missing},
            )
        results = [by_id[tx_id] for tx_id in ids]
        logger.info("Posted %s named planned occurrence(s)", len(results))
        return results

    async def post_due(
        self,
        *,
        as_of: datetime.date | None = None,
        lookback_days: int = 30,
        planned_id: int | None = None,
    ) -> builtins.list[Transaction]:
        """Post every unposted occurrence in ``[as_of - lookback, as_of]``.

        Idempotent: already-posted occurrences are skipped / returned as-is.
        When ``planned_id`` is set, only that plan is considered.
        """
        as_of = as_of or datetime.date.today()
        start = as_of - datetime.timedelta(days=lookback_days)
        occurrences = await self.get_occurrences(
            start,
            as_of,
            active_only=True,
            exclude_posted=True,
        )
        if planned_id is not None:
            occurrences = [o for o in occurrences if o.planned_id == planned_id]

        # All of them or none: one savepoint and one commit.
        results = await self.post_occurrences(occurrences)
        logger.info(
            "Posted %s due planned occurrence(s) (as_of=%s, lookback=%s)",
            len(results),
            as_of.isoformat(),
            lookback_days,
        )
        return results

    async def _ensure_posted(
        self,
        planned_id: int,
        occurrence_date: datetime.date,
    ) -> Transaction:
        """Create or return the ledger row for ``(planned_id, occurrence_date)``."""
        existing = await self._find_posted(planned_id, occurrence_date)
        if existing is not None:
            return existing

        pt = await self.get(planned_id)
        if pt is None:
            raise NotFoundError(
                f"Planned transaction {planned_id} not found",
                message_key="errors.planned_transaction.not_found",
                params={"planned_id": planned_id},
            )

        description = (pt.description or pt.name or "").strip()
        if pt.type == TransactionType.TRANSFER and pt.target_account_id is not None:
            return await self._post_transfer_legs(pt, occurrence_date, description)

        tx = Transaction(
            account_id=pt.account_id,
            category_id=pt.category_id,
            amount=abs(pt.amount),
            type=pt.type,
            # A planned transfer without a structured target posts only the leg
            # on its own account, the one the money leaves.
            transfer_direction=(
                TransferDirection.OUT if pt.type == TransactionType.TRANSFER else None
            ),
            date=occurrence_date,
            description=description,
            is_internal_transfer=False,
            is_split=False,
            planned_transaction_id=pt.id,
        )
        try:
            async with self._session.begin_nested():
                self._session.add(tx)
                await self._session.flush()
        except IntegrityError:
            existing = await self._find_posted(planned_id, occurrence_date)
            if existing is not None:
                return existing
            raise
        return tx

    async def _post_transfer_legs(
        self,
        pt: PlannedTransaction,
        occurrence_date: datetime.date,
        description: str,
    ) -> Transaction:
        """Post a structured self-transfer as two linked internal legs.

        An outgoing leg on the source account (``pt.account_id``) and an
        incoming leg on the target (``pt.target_account_id``), linked and both
        flagged internal — the same shape ``TransactionService.create_transfer``
        produces, so the money that leaves the source arrives on the target.

        Only the outgoing leg carries ``planned_transaction_id``: the
        ``(planned_transaction_id, date)`` unique constraint guarantees one
        occurrence, and the idempotency / ``exclude_posted`` checks key on it.
        The incoming leg is found through its ``linked_transaction_id``.
        ``create_transfer`` commits on its own, which would break the savepoint
        the batch poster wraps this in, so the legs are built directly here.

        Returns the outgoing leg — the row that represents the occurrence.
        """
        amount = abs(pt.amount)
        out_leg = Transaction(
            account_id=pt.account_id,
            category_id=None,
            amount=amount,
            type=TransactionType.TRANSFER,
            transfer_direction=TransferDirection.OUT,
            date=occurrence_date,
            description=description,
            is_internal_transfer=True,
            is_split=False,
            planned_transaction_id=pt.id,
        )
        in_leg = Transaction(
            account_id=pt.target_account_id,
            category_id=None,
            amount=amount,
            type=TransactionType.TRANSFER,
            transfer_direction=TransferDirection.IN,
            date=occurrence_date,
            description=description,
            is_internal_transfer=True,
            is_split=False,
            planned_transaction_id=None,
        )
        try:
            async with self._session.begin_nested():
                self._session.add(out_leg)
                await self._session.flush()  # assign out_leg.id
                in_leg.linked_transaction_id = out_leg.id
                self._session.add(in_leg)
                await self._session.flush()  # assign in_leg.id
                out_leg.linked_transaction_id = in_leg.id
        except IntegrityError:
            existing = await self._find_posted(pt.id, occurrence_date)
            if existing is not None:
                return existing
            raise
        return out_leg

    async def _find_posted(
        self,
        planned_id: int,
        occurrence_date: datetime.date,
    ) -> Transaction | None:
        stmt = select(Transaction).where(
            Transaction.planned_transaction_id == planned_id,
            _settled_date() == occurrence_date,
        )
        result = await self._session.execute(stmt)
        return result.scalars().first()

    # ── Occurrences settled without "Post" ───────────────────────────────────

    async def skip_occurrence(
        self, planned_id: int, occurrence_date: datetime.date
    ) -> PlannedOccurrenceSkip:
        """Mark one occurrence as one that will not be posted (idempotent).

        It leaves the overdue list and the Payment Calendar; no transaction is
        created. Skipping it again returns the existing skip.
        """
        await self._require_occurrence(planned_id, occurrence_date)
        existing = await self._find_skip(planned_id, occurrence_date)
        if existing is not None:
            return existing
        skip = PlannedOccurrenceSkip(
            planned_transaction_id=planned_id, occurrence_date=occurrence_date
        )
        try:
            async with self._session.begin_nested():
                self._session.add(skip)
                await self._session.flush()
        except IntegrityError:
            existing = await self._find_skip(planned_id, occurrence_date)
            if existing is None:
                raise
            return existing
        await self._session.commit()
        return skip

    async def unskip_occurrence(self, planned_id: int, occurrence_date: datetime.date) -> bool:
        """Undo a skip; ``False`` when that occurrence was not skipped."""
        result = await self._session.execute(
            delete(PlannedOccurrenceSkip).where(
                PlannedOccurrenceSkip.planned_transaction_id == planned_id,
                PlannedOccurrenceSkip.occurrence_date == occurrence_date,
            )
        )
        await self._session.commit()
        return bool(getattr(result, "rowcount", 0))

    async def skipped_between(
        self, start: datetime.date, end: datetime.date
    ) -> builtins.list[PlannedOccurrence]:
        """The skipped occurrences in ``[start, end]``, so a skip can be undone."""
        result = await self._session.execute(
            select(PlannedOccurrenceSkip).where(
                PlannedOccurrenceSkip.occurrence_date >= start,
                PlannedOccurrenceSkip.occurrence_date <= end,
            )
        )
        skips = builtins.list(result.scalars().all())
        if not skips:
            return []
        plans = await self._session.execute(
            select(PlannedTransaction)
            .options(*self._opts())
            .where(PlannedTransaction.id.in_({s.planned_transaction_id for s in skips}))
        )
        by_id = {p.id: p for p in plans.scalars().all()}
        return sorted(
            (
                self._make_occurrence(s.occurrence_date, by_id[s.planned_transaction_id])
                for s in skips
                if s.planned_transaction_id in by_id
            ),
            key=lambda o: (o.date, o.name.lower()),
        )

    async def _find_skip(
        self, planned_id: int, occurrence_date: datetime.date
    ) -> PlannedOccurrenceSkip | None:
        result = await self._session.execute(
            select(PlannedOccurrenceSkip).where(
                PlannedOccurrenceSkip.planned_transaction_id == planned_id,
                PlannedOccurrenceSkip.occurrence_date == occurrence_date,
            )
        )
        return result.scalar_one_or_none()

    async def require_occurrence(
        self, planned_id: int, occurrence_date: datetime.date
    ) -> PlannedOccurrence:
        """The occurrence, if ``occurrence_date`` is one of the plan's; else a domain error."""
        plan = await self._require_occurrence(planned_id, occurrence_date)
        return self._make_occurrence(occurrence_date, plan)

    async def _require_occurrence(
        self, planned_id: int, occurrence_date: datetime.date
    ) -> PlannedTransaction:
        """The plan, if ``occurrence_date`` is one of its occurrences; else a domain error."""
        pt = await self.get(planned_id)
        if pt is None:
            raise NotFoundError(
                f"Planned transaction {planned_id} not found",
                message_key="errors.planned_transaction.not_found",
                params={"planned_id": planned_id},
            )
        occurrences = await self.get_occurrences(
            occurrence_date, occurrence_date, active_only=False, planned_id=planned_id
        )
        if not occurrences:
            raise ValidationError(
                f"{occurrence_date.isoformat()} is not an occurrence of plan {planned_id}",
                message_key="errors.planned_transaction.not_an_occurrence",
                params={"date": occurrence_date.isoformat()},
            )
        return pt

    async def link_candidates(
        self, planned_id: int, occurrence_date: datetime.date
    ) -> builtins.list[Transaction]:
        """Ledger rows that could be this occurrence's payment, closest first.

        The same account and type, dated within three days of it, and not
        linked to a plan already — the rows "Link to existing…" offers in
        place of posting a duplicate. Amount does not filter (a person linking
        by hand knows better), it orders: the closest amount comes first.
        """
        pt = await self._require_occurrence(planned_id, occurrence_date)
        window = datetime.timedelta(days=MATCH_DATE_TOLERANCE_DAYS)
        conditions: builtins.list[ColumnElement[bool]] = [
            Transaction.account_id == pt.account_id,
            Transaction.type == pt.type,
            Transaction.planned_transaction_id.is_(None),
            Transaction.date >= occurrence_date - window,
            Transaction.date <= occurrence_date + window,
        ]
        if pt.type == TransactionType.TRANSFER:
            # A planned transfer leaves its account: only the outgoing leg pays it.
            conditions.append(Transaction.transfer_direction == TransferDirection.OUT)
        result = await self._session.execute(select(Transaction).where(*conditions))
        others = await self._other_occurrence_dates(
            planned_id, occurrence_date - window, occurrence_date + window, occurrence_date
        )
        planned_amount = abs(pt.amount)
        return sorted(
            (tx for tx in result.scalars().all() if tx.date not in others),
            key=lambda tx: (
                abs(abs(tx.amount) - planned_amount),
                abs((tx.date - occurrence_date).days),
                tx.id,
            ),
        )

    async def link_occurrence(
        self, planned_id: int, occurrence_date: datetime.date, transaction_id: int
    ) -> Transaction:
        """Record that an existing ledger row is this occurrence's payment."""
        await self._require_occurrence(planned_id, occurrence_date)
        tx = await self._get_transaction(transaction_id)
        if tx is None:
            raise NotFoundError(
                f"Transaction {transaction_id} not found",
                message_key="errors.transaction.not_found_id",
                params={"transaction_id": transaction_id},
            )
        if await self._find_posted(planned_id, occurrence_date) is not None:
            raise ConflictError(
                f"Occurrence {occurrence_date.isoformat()} of plan {planned_id} is settled already",
                message_key="errors.planned_transaction.occurrence_settled",
                params={"date": occurrence_date.isoformat()},
            )
        if tx.planned_transaction_id is not None:
            raise ConflictError(
                f"Transaction {transaction_id} already settles a planned occurrence",
                message_key="errors.planned_transaction.transaction_linked",
                params={"transaction_id": transaction_id},
            )
        if tx.date in await self._other_occurrence_dates(
            planned_id, tx.date, tx.date, occurrence_date
        ):
            # The row would hold the plan's (plan, date) key for a day that is
            # an occurrence of its own; posting that day would then collide.
            raise ConflictError(
                f"Transaction {transaction_id} falls on another occurrence of plan {planned_id}",
                message_key="errors.planned_transaction.other_occurrence_date",
                params={"date": tx.date.isoformat()},
            )
        tx.planned_transaction_id = planned_id
        tx.planned_occurrence_date = None if tx.date == occurrence_date else occurrence_date
        try:
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError(
                f"Plan {planned_id} already has a ledger row dated {tx.date.isoformat()}",
                message_key="errors.planned_transaction.occurrence_settled",
                params={"date": occurrence_date.isoformat()},
            ) from exc
        return tx

    async def match_imported(self, transactions: Sequence[Transaction]) -> int:
        """Let imported rows settle the planned occurrences they pay.

        For each row, an unsettled occurrence of an active plan on the same
        account and of the same type, dated within three days, whose amount
        matches (``amount_matches``): the closest date wins, then the closest
        amount. The row gets the plan and, when its date is not the
        occurrence's, the occurrence date — so a salary a day early still
        clears the overdue strip, and "Post" no longer offers a duplicate. A
        plan keeps at most one row per date (``uq_transactions_planned_occurrence``),
        so a second row on a date the plan already has is left unlinked. The
        caller flushes and commits. Returns how many rows were linked.
        """
        rows = [tx for tx in transactions if tx.planned_transaction_id is None]
        if not rows:
            return 0
        window = datetime.timedelta(days=MATCH_DATE_TOLERANCE_DAYS)
        start = min(tx.date for tx in rows) - window
        end = max(tx.date for tx in rows) + window
        occurrences = await self.get_occurrences(start, end, exclude_posted=True)
        if not occurrences:
            return 0
        taken_dates = await self._session.execute(
            select(Transaction.planned_transaction_id, Transaction.date).where(
                Transaction.planned_transaction_id.in_({o.planned_id for o in occurrences}),
                Transaction.date >= start,
                Transaction.date <= end,
            )
        )
        taken: set[tuple[int, datetime.date]] = {
            (int(pid), d) for pid, d in taken_dates.all() if pid is not None
        }
        # Every occurrence in the window, settled or not: a row dated on one of
        # a plan's occurrences may pay only that one, or posting it later would
        # collide with the row on ``uq_transactions_planned_occurrence``.
        every_occurrence = {
            (o.planned_id, o.date)
            for o in await self.get_occurrences(start, end, active_only=False)
        }
        settled: set[tuple[int, datetime.date]] = set()
        linked = 0
        for tx in sorted(rows, key=lambda t: (t.date, t.id or 0)):
            fits = [
                o
                for o in occurrences
                if (o.planned_id, o.date) not in settled
                and (o.planned_id, tx.date) not in taken
                and o.account_id == tx.account_id
                and o.type == tx.type
                and (o.date == tx.date or (o.planned_id, tx.date) not in every_occurrence)
                and (
                    tx.type != TransactionType.TRANSFER
                    or tx.transfer_direction == TransferDirection.OUT
                )
                and abs((o.date - tx.date).days) <= MATCH_DATE_TOLERANCE_DAYS
                and amount_matches(o.amount, tx.amount, tx.type)
            ]
            if not fits:
                continue
            best = min(
                fits,
                key=lambda o: (abs((o.date - tx.date).days), abs(abs(o.amount) - abs(tx.amount))),
            )
            tx.planned_transaction_id = best.planned_id
            tx.planned_occurrence_date = None if best.date == tx.date else best.date
            settled.add((best.planned_id, best.date))
            taken.add((best.planned_id, tx.date))
            linked += 1
        return linked

    async def _other_occurrence_dates(
        self,
        planned_id: int,
        start: datetime.date,
        end: datetime.date,
        occurrence_date: datetime.date,
    ) -> set[datetime.date]:
        """The plan's occurrence dates in ``[start, end]`` other than ``occurrence_date``."""
        occurrences = await self.get_occurrences(
            start, end, active_only=False, planned_id=planned_id
        )
        return {o.date for o in occurrences if o.date != occurrence_date}

    async def _get_transaction(self, tx_id: int) -> Transaction | None:
        stmt = select(Transaction).where(Transaction.id == tx_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def _posted_keys(
        self,
        candidates: builtins.set[tuple[int, datetime.date]],
    ) -> builtins.set[tuple[int, datetime.date]]:
        if not candidates:
            return set()
        # Settled: a ledger row for that occurrence — on its date, or one that
        # stores it because the money moved a day or two off it — or a skip.
        stmt = select(Transaction.planned_transaction_id, _settled_date()).where(
            Transaction.planned_transaction_id.is_not(None),
            tuple_(Transaction.planned_transaction_id, _settled_date()).in_(candidates),
        )
        result = await self._session.execute(stmt)
        settled = {(int(pid), d) for pid, d in result.all() if pid is not None}
        skips = await self._session.execute(
            select(
                PlannedOccurrenceSkip.planned_transaction_id, PlannedOccurrenceSkip.occurrence_date
            ).where(
                tuple_(
                    PlannedOccurrenceSkip.planned_transaction_id,
                    PlannedOccurrenceSkip.occurrence_date,
                ).in_(candidates)
            )
        )
        settled.update((int(pid), d) for pid, d in skips.all())
        return settled

    def _make_occurrence(self, d: datetime.date, p: PlannedTransaction) -> PlannedOccurrence:
        return PlannedOccurrence(
            date=d,
            planned_id=p.id,
            name=p.name,
            amount=p.amount,
            type=p.type,
            account_id=p.account_id,
            account_name=p.account.name if p.account else f"Account {p.account_id}",
            category_id=p.category_id,
            category_name=p.category.name if p.category else None,
            frequency=p.frequency,
            interval=p.interval,
        )
