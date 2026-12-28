# SPDX-License-Identifier: AGPL-3.0-or-later
"""Subscriptions — CRUD, recurring-charge detector, upcoming renewals."""

from __future__ import annotations

import builtins
import datetime
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.core.cadence import (
    MONTHLY_CADENCE_RANGE,
    YEARLY_CADENCE_RANGE,
    CalendarCadence,
    cadence_kind,
)
from kaleta.exceptions import ConflictError, NotFoundError, ValidationError
from kaleta.models.category import Category
from kaleta.models.dismissed_candidate import (
    DismissedCandidate,
    DismissedCandidateKind,
    merchant_key_index,
)
from kaleta.models.payee import Payee
from kaleta.models.planned_transaction import PlannedTransaction, RecurrenceFrequency
from kaleta.models.subscription import Subscription, SubscriptionStatus
from kaleta.models.transaction import Transaction, TransactionType
from kaleta.schemas.planned_transaction import PlannedTransactionCreate
from kaleta.schemas.subscription import (
    MAX_WINDOW_DAYS,
    DetectorCandidate,
    RenewalRow,
    SubscriptionCandidateResponse,
    SubscriptionCategoryGroupResponse,
    SubscriptionCategoryOption,
    SubscriptionCreate,
    SubscriptionMerchantResponse,
    SubscriptionPanel,
    SubscriptionPanelItem,
    SubscriptionResponse,
    SubscriptionTotals,
    SubscriptionUpdate,
)
from kaleta.seeders.catalog import SUBSCRIPTION_CHILDREN as _PURPOSE_NAMES_PL
from kaleta.services.category_service import SUBSCRIPTION_PURPOSE_CHILDREN as _PURPOSE_NAMES_EN
from kaleta.services.category_service import CategoryService
from kaleta.services.merchant_key import merchant_key_from_description
from kaleta.services.planned_transaction_service import PlannedTransactionService
from kaleta.services.text_order import by_name

# Detector tuning ─ start conservative, revisit after dogfood.
# Window = 24 months so yearly subs that last charged up to ~18 mo ago still
# match (need 2 occurrences for a yearly = one in month 0, one ~12 mo later).
DETECTOR_WINDOW_DAYS = 730
CADENCE_MONTHLY_DAYS = 30
CADENCE_YEARLY_DAYS = 365
CADENCE_MONTHLY_TOLERANCE = 5  # ± days (roomier than plan's 3 to absorb weekends)
CADENCE_YEARLY_TOLERANCE = 21
AMOUNT_TOLERANCE_PCT = Decimal("0.05")  # ±5 %
MIN_OCCURRENCES = 2  # need at least 2 charges to call something recurring
# A charge matches a subscription when it is within this much of its amount
# and this many days of its next expected date (plan payment-calendar-accuracy).
CHARGE_AMOUNT_TOLERANCE_PCT = Decimal("0.10")
CHARGE_DATE_TOLERANCE_DAYS = 5
#: What the panel shows: renewals this far ahead, charges this far back.
RENEWALS_DAYS = 30
#: What an update may leave out but not clear.
_NOT_NULL_FIELDS = frozenset({"name", "amount", "cadence_days", "auto_renew", "status"})
GROUPED_CHARGES_DAYS = 90


def detector_window_days(stored: object) -> int:
    """The detector window a member chose in Settings, as it was kept.

    Zero, nothing or no number means the default; more than the most is the most.
    """
    if not isinstance(stored, (int, float, str)) or isinstance(stored, bool):
        return DETECTOR_WINDOW_DAYS
    try:
        days = int(stored)
    except (ValueError, OverflowError):
        return DETECTOR_WINDOW_DAYS
    return min(days, MAX_WINDOW_DAYS) if days > 0 else DETECTOR_WINDOW_DAYS


# ── By-category view shapes ──────────────────────────────────────────────────


@dataclass
class SubscriptionMerchantRow:
    label: str
    total_spent: Decimal
    charges: int


@dataclass(frozen=True)
class SubscriptionCategoryGroup:
    category_id: int
    category_name: str
    merchants: tuple[SubscriptionMerchantRow, ...] = field(default_factory=tuple)


NOTE_PREVIEW_CHARS = 80


@dataclass(frozen=True)
class NotesPreview:
    preview_text: str
    full_text: str
    can_toggle: bool


class SubscriptionFormError(ValidationError):
    """Raised when subscription form fields fail validation.

    A :class:`ValidationError`, so a raise that carries ``message_key`` and
    ``params`` reaches the dialog's toast translated; ``message`` stays the
    English fallback (and what tests match on).
    """


#: The bounds ``SubscriptionCreate.cadence_days`` and the dialog's widget use.
CADENCE_MIN_DAYS = 1
CADENCE_MAX_DAYS = 400
DEFAULT_CADENCE_DAYS = 30


def _parse_cadence_days(value: object) -> int:
    """A whole number of days in ``1..400`` from whatever the form holds.

    NiceGUI's ``ui.number`` stores every edit as a float (``365.0``), so the
    old ``int(str(value))`` failed on any cadence the user had touched.
    ``None``/``""`` is the default 30; ``0`` is out of range, not the default.
    """
    if value is None or value == "":
        return DEFAULT_CADENCE_DAYS
    whole_days = SubscriptionFormError(
        "Cadence must be a whole number of days.",
        message_key="errors.subscription.cadence_whole_days",
    )
    if isinstance(value, bool):
        raise whole_days
    if isinstance(value, int):
        days = value
    else:
        try:
            number = Decimal(str(value).strip().replace(",", "."))
        except (InvalidOperation, ValueError) as exc:
            raise whole_days from exc
        if not number.is_finite() or number != number.to_integral_value():
            raise whole_days
        days = int(number)
    if not CADENCE_MIN_DAYS <= days <= CADENCE_MAX_DAYS:
        raise SubscriptionFormError(
            f"Cadence must be between {CADENCE_MIN_DAYS} and {CADENCE_MAX_DAYS} days.",
            message_key="errors.subscription.cadence_range",
            params={"min": CADENCE_MIN_DAYS, "max": CADENCE_MAX_DAYS},
        )
    return days


def build_notes_preview(notes: str, *, max_chars: int = NOTE_PREVIEW_CHARS) -> NotesPreview:
    """Collapse multi-line notes into a preview line with optional expand."""
    preview_source = notes.replace("\n", " ").strip()
    is_truncated = len(preview_source) > max_chars
    preview_text = preview_source[:max_chars].rstrip() + "…" if is_truncated else preview_source
    can_toggle = is_truncated or "\n" in notes
    return NotesPreview(preview_text=preview_text, full_text=notes, can_toggle=can_toggle)


def category_group_monthly_total(group: SubscriptionCategoryGroup) -> Decimal:
    return sum((row.total_spent for row in group.merchants), Decimal("0"))


def parse_subscription_form(
    *,
    name: str,
    amount_value: object,
    cadence_value: object,
    first_seen_value: str,
    next_expected_value: str,
    category_id_value: object | None,
    url_value: str,
    notes_value: str,
    auto_renew: bool,
) -> SubscriptionCreate:
    """Parse dialog fields into a ``SubscriptionCreate`` payload."""
    name_stripped = (name or "").strip()
    if not name_stripped:
        raise SubscriptionFormError("Name required")
    try:
        amount = Decimal(str(amount_value or 0))
    except (ValueError, TypeError) as exc:
        raise SubscriptionFormError(str(exc)) from exc
    if amount <= 0:
        raise SubscriptionFormError("Amount must be > 0")
    cadence = _parse_cadence_days(cadence_value)
    try:
        first_seen = datetime.date.fromisoformat(first_seen_value) if first_seen_value else None
        next_expected = (
            datetime.date.fromisoformat(next_expected_value) if next_expected_value else None
        )
        category_id = (
            int(str(category_id_value))
            if category_id_value is not None and category_id_value != ""
            else None
        )
    except (ValueError, TypeError) as exc:
        raise SubscriptionFormError(str(exc)) from exc
    url = (url_value or "").strip() or None
    notes = (notes_value or "").strip() or None
    return SubscriptionCreate(
        name=name_stripped,
        amount=amount,
        cadence_days=cadence,
        first_seen_at=first_seen,
        next_expected_at=next_expected,
        category_id=category_id,
        url=url,
        auto_renew=auto_renew,
        notes=notes,
    )


class SubscriptionService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── CRUD ──────────────────────────────────────────────────────────────

    async def get(self, sub_id: int) -> Subscription | None:
        result = await self.session.execute(select(Subscription).where(Subscription.id == sub_id))
        return result.scalar_one_or_none()

    async def list(
        self, *, status: SubscriptionStatus | None = None
    ) -> builtins.list[Subscription]:
        stmt = select(Subscription)
        if status is not None:
            stmt = stmt.where(Subscription.status == status)
        result = await self.session.execute(stmt)
        return by_name(result.scalars().all())

    async def _check_references(self, *, category_id: int | None, payee_id: int | None) -> None:
        """A subscription files under the Subscriptions tree (ADR-028) and a real payee."""
        if category_id is not None and category_id not in await self._subscription_category_ids():
            raise ValidationError(
                f"Category {category_id} is not the Subscriptions root or one of its children",
                code="invalid_subscription_category",
                message_key="errors.subscription.category_outside_tree",
                field="category_id",
            )
        if payee_id is not None and await self.session.get(Payee, payee_id) is None:
            raise ValidationError(
                f"Payee {payee_id} does not exist",
                code="unknown_payee",
                message_key="errors.subscription.payee_not_found",
                field="payee_id",
            )

    async def create(self, payload: SubscriptionCreate) -> Subscription:
        sub = await self._add(payload)
        await self.session.commit()
        await self.session.refresh(sub)
        return sub

    async def _add(self, payload: SubscriptionCreate) -> Subscription:
        """A new subscription in the session, not committed: the caller's write keeps it."""
        await self._check_references(category_id=payload.category_id, payee_id=payload.payee_id)
        sub = Subscription(
            name=payload.name,
            amount=payload.amount,
            cadence_days=payload.cadence_days,
            payee_id=payload.payee_id,
            category_id=payload.category_id,
            first_seen_at=payload.first_seen_at,
            next_expected_at=payload.next_expected_at
            or _project_next_expected(payload.first_seen_at, payload.cadence_days),
            url=payload.url,
            auto_renew=payload.auto_renew,
            notes=payload.notes,
            status=SubscriptionStatus.ACTIVE,
        )
        self.session.add(sub)
        await self.session.flush()
        return sub

    async def update(self, sub_id: int, payload: SubscriptionUpdate) -> Subscription | None:
        sub = await self.get(sub_id)
        if sub is None:
            return None
        data = payload.model_dump(exclude_unset=True)
        cleared = sorted(key for key in _NOT_NULL_FIELDS if key in data and data[key] is None)
        if cleared:
            raise ValidationError(
                f"These fields cannot be empty: {', '.join(cleared)}",
                code="null_field",
                message_key="errors.field.required",
                field=cleared[0],
            )
        # Only a reference that changes is checked: a row filed before ADR-028
        # can still be edited without first being moved into the tree.
        new_category = data.get("category_id")
        new_payee = data.get("payee_id")
        await self._check_references(
            category_id=new_category if new_category != sub.category_id else None,
            payee_id=new_payee if new_payee != sub.payee_id else None,
        )
        for key, value in data.items():
            setattr(sub, key, value)
        await self.session.commit()
        await self.session.refresh(sub)
        return sub

    async def delete(self, sub_id: int) -> bool:
        sub = await self.get(sub_id)
        if sub is None:
            return False
        await self.session.delete(sub)
        await self.session.commit()
        return True

    async def mute_one_cycle(
        self, sub_id: int, *, today: datetime.date | None = None
    ) -> Subscription | None:
        sub = await self.get(sub_id)
        if sub is None:
            return None
        _must_be_active(sub)
        ref = today or datetime.date.today()
        muted_until = ref + datetime.timedelta(days=sub.cadence_days)
        sub.status = SubscriptionStatus.MUTED
        sub.muted_until = muted_until
        await self.session.commit()
        await self.session.refresh(sub)
        return sub

    async def cancel(
        self,
        sub_id: int,
        *,
        effective_on: datetime.date | None = None,
        today: datetime.date | None = None,
    ) -> Subscription | None:
        """Cancel as of ``effective_on`` (default: today).

        A date in the future only schedules the cancellation: the row stays
        active and counted until that day, when ``settle_due_cancellations``
        moves it to cancelled.
        """
        sub = await self.get(sub_id)
        if sub is None:
            return None
        _must_be_active(sub)
        ref = today or datetime.date.today()
        effective = effective_on or ref
        sub.cancelled_at = effective
        if effective <= ref:
            _mark_cancelled(sub)
        await self.session.commit()
        await self.session.refresh(sub)
        return sub

    async def settle_due_cancellations(self, *, today: datetime.date | None = None) -> int:
        """Move subscriptions whose scheduled cancellation date has come to cancelled."""
        ref = today or datetime.date.today()
        result = await self.session.execute(
            select(Subscription).where(
                Subscription.status != SubscriptionStatus.CANCELLED,
                Subscription.cancelled_at.is_not(None),
                Subscription.cancelled_at <= ref,
            )
        )
        due = list(result.scalars().all())
        for sub in due:
            _mark_cancelled(sub)
        if due:
            await self.session.commit()
        return len(due)

    async def end_due_mutes(self, *, today: datetime.date | None = None) -> int:
        """Make active again what was muted for a cycle that has passed."""
        ref = today or datetime.date.today()
        result = await self.session.execute(
            select(Subscription).where(
                Subscription.status == SubscriptionStatus.MUTED,
                Subscription.muted_until.is_not(None),
                Subscription.muted_until <= ref,
            )
        )
        due = list(result.scalars().all())
        for sub in due:
            sub.status = SubscriptionStatus.ACTIVE
            sub.muted_until = None
        if due:
            await self.session.commit()
        return len(due)

    async def settle_due(self, *, today: datetime.date | None = None) -> int:
        """Cancellations whose day has come, and mutes whose cycle has passed."""
        return await self.settle_due_cancellations(today=today) + await self.end_due_mutes(
            today=today
        )

    async def reactivate(self, sub_id: int) -> Subscription | None:
        sub = await self.get(sub_id)
        if sub is None:
            return None
        # An active one with a cancellation still ahead may take it back.
        if sub.status == SubscriptionStatus.ACTIVE and sub.cancelled_at is None:
            raise ConflictError(
                f"Subscription {sub_id} is active already",
                message_key="errors.subscription.already_active",
            )
        sub.status = SubscriptionStatus.ACTIVE
        sub.muted_until = None
        sub.cancelled_at = None
        if sub.first_seen_at:
            sub.next_expected_at = _project_next_expected(sub.first_seen_at, sub.cadence_days)
        await self.session.commit()
        await self.session.refresh(sub)
        return sub

    # ── Detector ──────────────────────────────────────────────────────────

    # ── Charges that keep a subscription's dates current ────────────────────

    async def advance_on_charges(self, transactions: builtins.list[Transaction]) -> int:
        """Move each active subscription past the charges in ``transactions``.

        A charge is an expense of the subscription's payee (or, for one without
        a payee, whose description has the same merchant key as its name),
        within 10 % of its amount and 5 days of its ``next_expected_at``. A
        match sets ``last_seen_at`` to the charge's date and ``next_expected_at``
        to the date after the one it settled, so a charge two days early still
        leaves the series on its own day of the month. Charges are taken in date
        order, so a statement with several months moves the subscription along
        all of them. The caller commits. Returns how many charges matched.
        """
        charges = sorted(
            (
                tx
                for tx in transactions
                if tx.type == TransactionType.EXPENSE and not tx.is_internal_transfer
            ),
            key=lambda tx: (tx.date, tx.id or 0),
        )
        if not charges:
            return 0
        result = await self.session.execute(
            select(Subscription).where(
                Subscription.status == SubscriptionStatus.ACTIVE,
                Subscription.next_expected_at.is_not(None),
            )
        )
        subs = builtins.list(result.scalars().all())
        matched = 0
        for tx in charges:
            for sub in subs:
                if _charge_matches(sub, tx):
                    _settle_charge(sub, tx.date)
                    matched += 1
                    break
        return matched

    async def match_existing(
        self, sub_id: int, *, today: datetime.date | None = None
    ) -> Subscription | None:
        """Backfill: move ``sub_id`` past charges already in the ledger.

        Looks at expenses from five days before its ``next_expected_at`` up to
        ``today``, the same rule an import applies. ``None`` when the
        subscription does not exist.
        """
        sub = await self.get(sub_id)
        if sub is None:
            return None
        if sub.status == SubscriptionStatus.ACTIVE and sub.next_expected_at is not None:
            since = sub.next_expected_at - datetime.timedelta(days=CHARGE_DATE_TOLERANCE_DAYS)
            result = await self.session.execute(
                select(Transaction).where(
                    Transaction.type == TransactionType.EXPENSE,
                    Transaction.date >= since,
                    Transaction.date <= (today or datetime.date.today()),
                )
            )
            charges = sorted(result.scalars().all(), key=lambda tx: (tx.date, tx.id))
            for tx in charges:
                if _charge_matches(sub, tx):
                    _settle_charge(sub, tx.date)
            await self.session.commit()
            await self.session.refresh(sub)
        return sub

    async def detect_candidates(
        self,
        *,
        today: datetime.date | None = None,
        window_days: int | None = None,
    ) -> builtins.list[DetectorCandidate]:
        ref = today or datetime.date.today()
        effective_window = window_days if window_days and window_days > 0 else DETECTOR_WINDOW_DAYS
        window_start = ref - datetime.timedelta(days=effective_window)

        # Transactions already under the Subscriptions tree are considered
        # tracked — skip them. This narrows the detector to "help me
        # categorise un-categorised recurring charges".
        sub_cat_ids = await self._subscription_category_ids()

        # Existing subscriptions block their payees/names from candidates.
        existing = await self.session.execute(
            select(Subscription.payee_id, Subscription.name).where(
                Subscription.status != SubscriptionStatus.CANCELLED,
            )
        )
        tracked_payee_ids: set[int] = set()
        tracked_merchant_keys: set[str] = set()
        for payee_id, name in existing.all():
            if payee_id is not None:
                tracked_payee_ids.add(payee_id)
            if name:
                tracked_merchant_keys.add(merchant_key_from_description(name))

        # A charge already planned is handled too (KAL-REC-002): same rule as a
        # tracked subscription — its payee, or for a payee-less plan its name.
        # Only active expense plans, so a planned salary cannot silence a
        # same-named payee.
        plans = await self.session.execute(
            select(PlannedTransaction.payee_id, PlannedTransaction.name).where(
                PlannedTransaction.is_active.is_(True),
                PlannedTransaction.type == TransactionType.EXPENSE,
            )
        )
        for payee_id, name in plans.all():
            if payee_id is not None:
                tracked_payee_ids.add(payee_id)
            elif name:
                tracked_merchant_keys.add(merchant_key_from_description(name))
        tracked_merchant_keys.discard("")

        # Dismissed patterns — user previously clicked "not a subscription".
        dismissed_result = await self.session.execute(
            select(
                DismissedCandidate.payee_id,
                DismissedCandidate.merchant_key,
                DismissedCandidate.amount_bucket,
            ).where(DismissedCandidate.kind == DismissedCandidateKind.SUBSCRIPTION)
        )
        dismissed_by_payee: set[tuple[int, str]] = set()
        dismissed_by_key: set[tuple[str, str]] = set()
        for d_payee_id, d_merchant_key, d_bucket in dismissed_result.all():
            if d_payee_id is not None:
                dismissed_by_payee.add((d_payee_id, d_bucket))
            elif d_merchant_key is not None:
                dismissed_by_key.add((d_merchant_key, d_bucket))

        # ── PASS 1: rows with a Payee ──────────────────────────────────────
        stmt1 = (
            select(Transaction, Payee)
            .join(Payee, Transaction.payee_id == Payee.id)
            .where(
                Transaction.type == TransactionType.EXPENSE,
                Transaction.is_internal_transfer == False,  # noqa: E712
                Transaction.date >= window_start,
                Transaction.date <= ref,
            )
            .order_by(Transaction.date)
        )
        if sub_cat_ids:
            stmt1 = stmt1.where(
                Transaction.category_id.is_(None) | Transaction.category_id.not_in(sub_cat_ids)
            )
        payee_rows = await self.session.execute(stmt1)
        pass1_groups: dict[tuple[int, str], list[Transaction]] = defaultdict(list)
        payee_names: dict[int, str] = {}
        for tx, payee in payee_rows.all():
            if payee.id in tracked_payee_ids:
                continue
            bucket = _amount_bucket(abs(tx.amount))
            if (payee.id, bucket) in dismissed_by_payee:
                continue
            pass1_groups[(payee.id, bucket)].append(tx)
            payee_names[payee.id] = payee.name

        candidates: list[DetectorCandidate] = []
        for (payee_id, bucket), txs in pass1_groups.items():
            candidate = _candidate_from_group(
                txs, name=payee_names[payee_id], payee_id=payee_id, key=f"payee.{payee_id}.{bucket}"
            )
            if candidate is not None:
                candidates.append(candidate)

        # ── PASS 2: rows without a Payee — group by description-key ────────
        # Many imported rows (HBO, Disney Plus, APPLE.COM/BILL, AMAZON.PL)
        # never get a Payee row created for them, so pass 1 misses them.
        stmt2 = (
            select(Transaction)
            .where(
                Transaction.type == TransactionType.EXPENSE,
                Transaction.is_internal_transfer == False,  # noqa: E712
                Transaction.payee_id.is_(None),
                Transaction.date >= window_start,
                Transaction.date <= ref,
            )
            .order_by(Transaction.date)
        )
        if sub_cat_ids:
            stmt2 = stmt2.where(
                Transaction.category_id.is_(None) | Transaction.category_id.not_in(sub_cat_ids)
            )
        orphan_rows = await self.session.execute(stmt2)
        pass2_groups: dict[tuple[str, str], list[Transaction]] = defaultdict(list)
        for tx in orphan_rows.scalars().all():
            key = merchant_key_from_description(tx.description)
            if not key:
                continue
            if key in tracked_merchant_keys:
                continue
            bucket = _amount_bucket(abs(tx.amount))
            if (merchant_key_index(key), bucket) in dismissed_by_key:
                continue
            pass2_groups[(key, bucket)].append(tx)

        for (merchant_key, bucket), txs in pass2_groups.items():
            candidate = _candidate_from_group(
                txs,
                name=merchant_key,
                payee_id=None,
                key=f"merchant.{merchant_key_index(merchant_key)}.{bucket}",
            )
            if candidate is not None:
                candidates.append(candidate)

        candidates.sort(key=lambda c: c.amount, reverse=True)
        return candidates

    async def find_candidate(
        self,
        key: str,
        *,
        window_days: int | None = None,
        today: datetime.date | None = None,
    ) -> DetectorCandidate:
        """The candidate ``key`` names, detected again now; the client's copy is not trusted."""
        for candidate in await self.detect_candidates(today=today, window_days=window_days):
            if candidate.key == key:
                return candidate
        raise NotFoundError(
            "This recurring charge is no longer detected",
            message_key="errors.subscription.candidate_gone",
        )

    async def dismiss_candidate(self, candidate: DetectorCandidate) -> None:
        """Persist a 'not a subscription' decision so it doesn't resurface."""
        bucket = _amount_bucket(candidate.amount)
        # The key's blind index, never the key: it is derived from descriptions.
        merchant_key = (
            None if candidate.payee_id is not None else merchant_key_index(candidate.payee_name)
        )
        existing = await self.session.execute(
            select(DismissedCandidate).where(
                DismissedCandidate.payee_id == candidate.payee_id,
                DismissedCandidate.merchant_key == merchant_key,
                DismissedCandidate.amount_bucket == bucket,
                DismissedCandidate.kind == DismissedCandidateKind.SUBSCRIPTION,
            )
        )
        if existing.scalar_one_or_none() is not None:
            return
        self.session.add(
            DismissedCandidate(
                payee_id=candidate.payee_id,
                merchant_key=merchant_key,
                amount_bucket=bucket,
                kind=DismissedCandidateKind.SUBSCRIPTION,
            )
        )
        await self.session.commit()

    async def list_dismissed(self) -> builtins.list[DismissedCandidate]:
        result = await self.session.execute(
            select(DismissedCandidate)
            .where(DismissedCandidate.kind == DismissedCandidateKind.SUBSCRIPTION)
            .order_by(DismissedCandidate.id)
        )
        return list(result.scalars().all())

    async def undismiss(self, dismissed_id: int) -> bool:
        result = await self.session.execute(
            select(DismissedCandidate).where(
                DismissedCandidate.id == dismissed_id,
                DismissedCandidate.kind == DismissedCandidateKind.SUBSCRIPTION,
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            return False
        await self.session.delete(row)
        await self.session.commit()
        return True

    async def create_from_candidate(
        self,
        candidate: DetectorCandidate,
        *,
        sub_category_id: int | None = None,
        window_days: int | None = None,
        today: datetime.date | None = None,
    ) -> Subscription:
        ref_today = today or datetime.date.today()
        next_expected = _next_expected_after(candidate, ref_today)
        payload = SubscriptionCreate(
            name=candidate.payee_name,
            amount=candidate.amount,
            cadence_days=candidate.cadence_days,
            payee_id=candidate.payee_id,
            category_id=sub_category_id,
            first_seen_at=candidate.first_seen_at,
            next_expected_at=next_expected,
        )
        sub = await self._add(payload)
        # Optionally re-categorise the historical charges that match this
        # candidate so the By-category view shows them immediately. One commit
        # for both: a failure half-way leaves neither.
        if sub_category_id is not None:
            await self._recategorise(
                payee_id=candidate.payee_id,
                merchant_name=candidate.payee_name,
                amount=candidate.amount,
                sub_category_id=sub_category_id,
                window_days=window_days,
                today=ref_today,
                commit=False,
            )
        await self.session.commit()
        await self.session.refresh(sub)
        return sub

    async def create_planned_from_candidate(
        self,
        candidate: DetectorCandidate,
        *,
        today: datetime.date | None = None,
    ) -> PlannedTransaction:
        """Turn a detected recurring charge into a planned transaction (KAL-REC-002).

        Same creation path as the radar's "Plan it": the plan is created
        through :class:`PlannedTransactionService` and the charges that
        produced the detection are linked to it as history. The plan records
        the candidate's payee, which both retires the detection (see
        :meth:`detect_candidates`) and lets later payments be matched to the
        plan for price-drift checks.
        """
        if candidate.account_id is None:
            raise ValidationError(
                "A detected charge without an account cannot be planned",
                message_key="errors.subscription.candidate_needs_account",
            )
        name = candidate.payee_name.strip()[:100]
        if not name:
            raise ValidationError(
                "A planned transaction needs a name",
                message_key="errors.subscription.planned_needs_name",
            )
        if candidate.amount <= 0:
            raise ValidationError(
                "A planned transaction needs a positive amount",
                message_key="errors.subscription.planned_needs_positive_amount",
            )
        frequency = (
            RecurrenceFrequency.YEARLY
            if candidate.cadence_days == CADENCE_YEARLY_DAYS
            else RecurrenceFrequency.MONTHLY
        )
        payload = PlannedTransactionCreate(
            name=name,
            amount=candidate.amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            type=TransactionType.EXPENSE,
            account_id=candidate.account_id,
            category_id=candidate.category_id,
            payee_id=candidate.payee_id,
            frequency=frequency,
            start_date=_next_expected_after(candidate, today or datetime.date.today()),
        )
        planned_svc = PlannedTransactionService(self.session)
        # One commit for the plan and its history: a failure half-way leaves neither.
        planned = await planned_svc.add(payload)
        await planned_svc.link_history(planned, candidate.transaction_ids)
        await self.session.commit()
        return planned

    async def _recategorise(
        self,
        *,
        payee_id: int | None,
        merchant_name: str,
        amount: Decimal,
        sub_category_id: int,
        window_days: int | None,
        today: datetime.date,
        dry_run: bool = False,
        commit: bool = True,
    ) -> int:
        """Re-file (or, ``dry_run``, count) the charges that match a subscription.

        Matching = same payee_id (when set) or same description merchant-key,
        AND same amount bucket, AND a non-transfer expense inside the detector
        window. A dry run counts only the charges that would actually move
        (those not already filed under ``sub_category_id``) and writes nothing.
        Returns the number of rows touched / that would move.
        """
        effective = window_days if window_days and window_days > 0 else DETECTOR_WINDOW_DAYS
        window_start = today - datetime.timedelta(days=effective)
        target_bucket = _amount_bucket(amount)
        # A subscription's name is a display name; normalise it to the same
        # merchant-key the detector stores so the compare is apples to apples.
        target_key = merchant_key_from_description(merchant_name)

        stmt = select(Transaction).where(
            Transaction.type == TransactionType.EXPENSE,
            Transaction.is_internal_transfer == False,  # noqa: E712
            Transaction.date >= window_start,
            Transaction.date <= today,
        )
        if payee_id is not None:
            stmt = stmt.where(Transaction.payee_id == payee_id)
        else:
            stmt = stmt.where(Transaction.payee_id.is_(None))
        result = await self.session.execute(stmt)
        touched = 0
        for tx in result.scalars().all():
            if _amount_bucket(abs(tx.amount)) != target_bucket:
                continue
            if payee_id is None and merchant_key_from_description(tx.description) != target_key:
                # Description-based match whose merchant-key doesn't match.
                continue
            if dry_run:
                if tx.category_id != sub_category_id:
                    touched += 1
                continue
            tx.category_id = sub_category_id
            touched += 1
        if not dry_run and commit:
            await self.session.commit()
        return touched

    async def refile(
        self,
        sub_id: int,
        sub_category_id: int | None,
        *,
        window_days: int | None = None,
        today: datetime.date | None = None,
    ) -> int:
        """File a subscription under a purpose child and re-file its history.

        Generalises the candidate flow (:meth:`create_from_candidate`) to an
        existing subscription: its matching charges (payee or merchant-key +
        amount bucket) move to ``sub_category_id``. Returns how many charges
        were re-filed. A ``None`` category clears the filing and moves nothing.
        """
        sub = await self._found(sub_id)
        await self._check_references(category_id=sub_category_id, payee_id=None)
        sub.category_id = sub_category_id
        if sub_category_id is None:
            await self.session.commit()
            return 0
        return await self._recategorise(
            payee_id=sub.payee_id,
            merchant_name=sub.name,
            amount=sub.amount,
            sub_category_id=sub_category_id,
            window_days=window_days,
            today=today or datetime.date.today(),
        )

    async def count_refilable(
        self,
        sub_id: int,
        sub_category_id: int,
        *,
        window_days: int | None = None,
        today: datetime.date | None = None,
    ) -> int:
        """How many matching charges would move to ``sub_category_id`` (no writes)."""
        sub = await self._found(sub_id)
        await self._check_references(category_id=sub_category_id, payee_id=None)
        return await self._recategorise(
            payee_id=sub.payee_id,
            merchant_name=sub.name,
            amount=sub.amount,
            sub_category_id=sub_category_id,
            window_days=window_days,
            today=today or datetime.date.today(),
            dry_run=True,
        )

    async def _found(self, sub_id: int) -> Subscription:
        sub = await self.get(sub_id)
        if sub is None:
            raise NotFoundError(
                f"Subscription id={sub_id} not found",
                message_key="errors.subscription.not_found",
                params={"sub_id": sub_id},
            )
        return sub

    async def _subscription_category_ids(self) -> set[int]:
        """Return the id set: Subscriptions root + every direct child."""
        root_result = await self.session.execute(
            select(Category.id).where(Category.is_subscriptions_root.is_(True))
        )
        root_id = root_result.scalar_one_or_none()
        if root_id is None:
            return set()
        ids = {root_id}
        children_result = await self.session.execute(
            select(Category.id).where(Category.parent_id == root_id)
        )
        ids.update(children_result.scalars().all())
        return ids

    @staticmethod
    def purpose_child_index_map(sub_children: builtins.list[Category]) -> dict[int, int]:
        """Map a purpose index → the tree child's id, matched by the child's name.

        Lets a caller resolve :func:`suggest_purpose_index` to a concrete child
        regardless of the tree's language (the children carry stored names in one
        language — EN or PL). A child the user renamed matches neither and is
        simply absent from the map.
        """
        by_index: dict[int, int] = {}
        for child in sub_children:
            for index in range(len(_PURPOSE_NAMES_EN)):
                if child.name in (_PURPOSE_NAMES_EN[index], _PURPOSE_NAMES_PL[index]):
                    by_index[index] = child.id
                    break
        return by_index

    async def subscription_transactions_grouped(
        self, *, today: datetime.date | None = None, window_days: int = 90
    ) -> builtins.list[SubscriptionCategoryGroup]:
        """Return recent (last ``window_days``) transactions under the
        Subscriptions tree, grouped by child category + merchant.
        """
        ref = today or datetime.date.today()
        window_start = ref - datetime.timedelta(days=window_days)
        sub_cat_ids = await self._subscription_category_ids()
        if not sub_cat_ids:
            return []

        # Fetch child categories to name the groups.
        root_result = await self.session.execute(
            select(Category.id, Category.name).where(Category.is_subscriptions_root.is_(True))
        )
        root_id, root_name = root_result.one()
        cats_result = await self.session.execute(
            select(Category).where(Category.parent_id == root_id)
        )
        children = by_name(cats_result.scalars().all())
        by_cat: dict[int, builtins.list[SubscriptionMerchantRow]] = defaultdict(list)
        merchant_state: dict[tuple[int, str], SubscriptionMerchantRow] = {}

        tx_result = await self.session.execute(
            select(Transaction, Payee)
            .outerjoin(Payee, Transaction.payee_id == Payee.id)
            .where(
                Transaction.category_id.in_(sub_cat_ids),
                Transaction.date >= window_start,
                Transaction.date <= ref,
            )
            .order_by(Transaction.date)
        )
        for tx, payee in tx_result.all():
            if tx.category_id is None:
                continue
            label = (
                payee.name
                if payee is not None
                else merchant_key_from_description(tx.description) or "—"
            )
            amt = abs(tx.amount)
            key = (tx.category_id, label)
            row = merchant_state.get(key)
            if row is None:
                row = SubscriptionMerchantRow(label=label, total_spent=Decimal("0"), charges=0)
                merchant_state[key] = row
                by_cat[tx.category_id].append(row)
            row.total_spent += amt
            row.charges += 1

        groups: builtins.list[SubscriptionCategoryGroup] = []
        for cat in children:
            merchants = by_cat.get(cat.id, [])
            if not merchants:
                continue
            merchants.sort(key=lambda r: r.total_spent, reverse=True)
            groups.append(
                SubscriptionCategoryGroup(
                    category_id=cat.id,
                    category_name=cat.name,
                    merchants=tuple(merchants),
                )
            )
        # Include a pseudo-group for tx filed at the root itself.
        root_merchants = by_cat.get(root_id, [])
        if root_merchants:
            root_merchants.sort(key=lambda r: r.total_spent, reverse=True)
            groups.append(
                SubscriptionCategoryGroup(
                    category_id=root_id,
                    category_name=root_name,
                    merchants=tuple(root_merchants),
                )
            )
        return groups

    # ── Renewals ──────────────────────────────────────────────────────────

    async def upcoming_renewals(
        self,
        *,
        days: int = 30,
        today: datetime.date | None = None,
    ) -> builtins.list[RenewalRow]:
        ref = today or datetime.date.today()
        deadline = ref + datetime.timedelta(days=days)
        result = await self.session.execute(
            select(Subscription)
            .where(
                Subscription.status == SubscriptionStatus.ACTIVE,
                Subscription.next_expected_at.is_not(None),
                Subscription.next_expected_at >= ref,
                Subscription.next_expected_at <= deadline,
            )
            .order_by(Subscription.next_expected_at)
        )
        subs = list(result.scalars().all())
        return [
            RenewalRow(
                subscription_id=s.id,
                name=s.name,
                amount=s.amount,
                expected_at=s.next_expected_at,  # type: ignore[arg-type]
                days_away=(s.next_expected_at - ref).days,  # type: ignore[operator]
            )
            for s in subs
        ]

    # ── Totals ────────────────────────────────────────────────────────────

    async def totals(self, *, today: datetime.date | None = None) -> SubscriptionTotals:
        ref = today or datetime.date.today()
        active = [
            s
            for s in await self.list(status=SubscriptionStatus.ACTIVE)
            if s.cancelled_at is None or s.cancelled_at > ref
        ]
        monthly = Decimal("0.00")
        for s in active:
            monthly += _to_monthly(s.amount, s.cadence_days)
        return SubscriptionTotals(
            active_count=len(active),
            monthly_total=monthly.quantize(Decimal("0.01")),
            yearly_total=(monthly * 12).quantize(Decimal("0.01")),
        )

    # ── The panel ─────────────────────────────────────────────────────────

    async def panel(
        self, *, window_days: int | None = None, today: datetime.date | None = None
    ) -> SubscriptionPanel:
        """What /wizard/subscriptions shows, after due cancellations and mutes settled.

        The settling is the only write, and it is what the daily scheduler does too:
        between midnight and its run, a due change is not shown as pending.
        """
        ref = today or datetime.date.today()
        await self.settle_due(today=ref)
        window = detector_window_days(window_days)
        categories = CategoryService(self.session)
        children = await categories.list_subscription_children()
        root = await categories.get_subscriptions_root()
        items = [_panel_item(sub) for sub in await self.list()]
        detected = await self.detect_candidates(today=ref, window_days=window)
        suggest = _purpose_suggester(children)
        return SubscriptionPanel(
            totals=await self.totals(today=ref),
            current=[item for item in items if item.status != SubscriptionStatus.CANCELLED],
            cancelled=[item for item in items if item.status == SubscriptionStatus.CANCELLED],
            renewals=await self.upcoming_renewals(days=RENEWALS_DAYS, today=ref),
            candidates=[
                SubscriptionCandidateResponse(
                    key=candidate.key,
                    payee_id=candidate.payee_id,
                    name=candidate.payee_name,
                    amount=candidate.amount,
                    cadence_days=candidate.cadence_days,
                    cadence_kind=cadence_kind(candidate.cadence_days),
                    occurrences=candidate.occurrences,
                    first_seen_at=candidate.first_seen_at,
                    last_seen_at=candidate.last_seen_at,
                    suggested_category_id=suggest(candidate.payee_name),
                    can_plan=candidate.account_id is not None,
                )
                for candidate in detected
            ],
            groups=[
                SubscriptionCategoryGroupResponse(
                    category_id=group.category_id,
                    category_name=group.category_name,
                    total=sum((row.total_spent for row in group.merchants), Decimal("0")),
                    merchants=[
                        SubscriptionMerchantResponse(
                            label=row.label, total_spent=row.total_spent, charges=row.charges
                        )
                        for row in group.merchants
                    ],
                )
                for group in await self.subscription_transactions_grouped(
                    today=ref, window_days=GROUPED_CHARGES_DAYS
                )
            ],
            root_name=root.name if root is not None else None,
            categories=[SubscriptionCategoryOption(id=c.id, label=c.name) for c in children],
            tree_ready=await categories.subscriptions_tree_ready(),
            window_days=window,
        )

    async def track_candidate(
        self,
        key: str,
        *,
        category_id: int | None,
        window_days: int | None = None,
        today: datetime.date | None = None,
    ) -> Subscription:
        """Track the candidate ``key`` names, filing it and its past charges under the category."""
        window = detector_window_days(window_days)
        candidate = await self.find_candidate(key, window_days=window, today=today)
        return await self.create_from_candidate(
            candidate, sub_category_id=category_id, window_days=window, today=today
        )

    async def plan_candidate(
        self, key: str, *, window_days: int | None = None, today: datetime.date | None = None
    ) -> PlannedTransaction:
        candidate = await self.find_candidate(
            key, window_days=detector_window_days(window_days), today=today
        )
        return await self.create_planned_from_candidate(candidate, today=today)

    async def dismiss_candidate_by_key(
        self, key: str, *, window_days: int | None = None, today: datetime.date | None = None
    ) -> None:
        candidate = await self.find_candidate(
            key, window_days=detector_window_days(window_days), today=today
        )
        await self.dismiss_candidate(candidate)


# ── Helpers ──────────────────────────────────────────────────────────────


def _panel_item(sub: Subscription) -> SubscriptionPanelItem:
    preview = build_notes_preview(sub.notes) if sub.notes else None
    active = sub.status == SubscriptionStatus.ACTIVE
    return SubscriptionPanelItem(
        **SubscriptionResponse.model_validate(sub).model_dump(),
        cadence_kind=cadence_kind(sub.cadence_days),
        can_mute=active,
        can_cancel=active,
        can_reactivate=not active,
        notes_preview=preview.preview_text if preview is not None else None,
        notes_fold=preview.can_toggle if preview is not None else False,
    )


def _purpose_suggester(children: builtins.list[Category]) -> Callable[[str], int | None]:
    """The tree's child a known merchant is filed under, or ``None`` (KAL-SUB-008)."""
    by_index = SubscriptionService.purpose_child_index_map(children)

    def suggest(merchant: str) -> int | None:
        index = suggest_purpose_index(merchant)
        return by_index.get(index) if index is not None else None

    return suggest


def _amount_bucket(amount: Decimal) -> str:
    """Rough bucket for grouping amounts. Tight buckets → merged later."""
    # Round to the nearest 1 PLN; the ±5 % tolerance absorbs fine-grain drift.
    return str(round(float(amount)))


# Purpose-child index, aligned between ``SUBSCRIPTION_PURPOSE_CHILDREN`` (EN)
# and its Polish twin in ``seeders.catalog`` — 0 Streaming, 1 Music, 2 Software,
# 3 Phone & internet, 4 News & reading, 5 Fitness & health, 6 Cloud & backup
# (7 is the "Other" catch-all, never suggested).
(
    PURPOSE_STREAMING,
    PURPOSE_MUSIC,
    PURPOSE_SOFTWARE,
    PURPOSE_PHONE,
    PURPOSE_READING,
    PURPOSE_FITNESS,
    PURPOSE_CLOUD,
) = range(7)

#: Curated merchant → purpose-child index (subscriptions-categories plan, Part B).
#: Each needle is matched as a substring of the uppercased merchant-key, so a
#: distinctive token is enough. Order matters: the first group that matches wins,
#: so the more specific tokens (e.g. "YOUTUBE MUSIC") sit before the broader ones.
_MERCHANT_PURPOSE_HINTS: tuple[tuple[tuple[str, ...], int], ...] = (
    (("YOUTUBE MUSIC", "SPOTIFY", "TIDAL", "DEEZER", "APPLE MUSIC"), PURPOSE_MUSIC),
    (
        ("NETFLIX", "HBO", "DISNEY", "CANAL+", "VIAPLAY", "SKYSHOWTIME", "YOUTUBE PREMIUM"),
        PURPOSE_STREAMING,
    ),
    (
        (
            "MICROSOFT",
            "OFFICE365",
            "ADOBE",
            "JETBRAINS",
            "GITHUB",
            "OPENAI",
            "CHATGPT",
            "NOTION",
            "CANVA",
            "1PASSWORD",
        ),
        PURPOSE_SOFTWARE,
    ),
    (("ORANGE", "T-MOBILE", "TMOBILE", "NETIA", "VECTRA", "PLAY ", "PLUS ", "UPC"), PURPOSE_PHONE),
    (
        ("STORYTEL", "LEGIMI", "AUDIBLE", "EMPIK", "KINDLE", "NYTIMES", "ONET PREMIUM"),
        PURPOSE_READING,
    ),
    (
        ("MULTISPORT", "MEDICOVER", "ZDROFIT", "FITATU", "HEADSPACE", "STRAVA"),
        PURPOSE_FITNESS,
    ),
    (("GOOGLE ONE", "ICLOUD", "DROPBOX", "BACKBLAZE", "ONEDRIVE", "MEGA.NZ"), PURPOSE_CLOUD),
)


def suggest_purpose_index(merchant_name: str | None) -> int | None:
    """Guess a merchant's subscription purpose, or ``None`` when unknown.

    A substring match of a curated token list against the uppercased merchant
    key. The returned index aligns with ``SUBSCRIPTION_PURPOSE_CHILDREN`` and
    its Polish twin, so the caller resolves it to the tree's own language.
    """
    key = merchant_key_from_description(merchant_name)
    if not key:
        return None
    for needles, purpose in _MERCHANT_PURPOSE_HINTS:
        if any(needle in key for needle in needles):
            return purpose
    return None


def _candidate_from_group(
    txs: builtins.list[Transaction], *, name: str, payee_id: int | None, key: str
) -> DetectorCandidate | None:
    """Return a DetectorCandidate if the tx group is a plausible subscription."""
    if len(txs) < MIN_OCCURRENCES:
        return None
    dates = sorted(tx.date for tx in txs)
    cadence = _infer_cadence(dates)
    if cadence is None:
        return None
    amount_median = _median([abs(tx.amount) for tx in txs])
    ordered = sorted(txs, key=lambda tx: (tx.date, tx.id))
    categories = Counter(tx.category_id for tx in txs if tx.category_id is not None)
    return DetectorCandidate(
        payee_id=payee_id,
        payee_name=name,
        amount=amount_median,
        cadence_days=cadence,
        occurrences=len(txs),
        first_seen_at=dates[0],
        last_seen_at=dates[-1],
        next_expected_at=dates[-1] + datetime.timedelta(days=cadence),
        account_id=ordered[-1].account_id,
        category_id=categories.most_common(1)[0][0] if categories else None,
        transaction_ids=[tx.id for tx in ordered],
        key=key,
    )


def _next_expected_after(candidate: DetectorCandidate, today: datetime.date) -> datetime.date:
    """The candidate's next charge date, walked forward past ``today``.

    ``next_expected_at`` is "last seen + cadence"; when that is already in the
    past (irregular history), keep stepping so the result lands in the future
    — where Upcoming Renewals and the Payment Calendar can see it.
    """
    next_expected = candidate.next_expected_at
    if next_expected > today:
        return next_expected
    return CalendarCadence.from_days(candidate.cadence_days, next_expected).after(today)


def _median(values: builtins.list[Decimal]) -> Decimal:
    s = sorted(values)
    n = len(s)
    if n == 0:
        return Decimal("0")
    mid = n // 2
    if n % 2 == 1:
        return s[mid]
    return ((s[mid - 1] + s[mid]) / 2).quantize(Decimal("0.01"))


def _infer_cadence(dates: builtins.list[datetime.date]) -> int | None:
    """Return 30 (monthly) or 365 (yearly) when the gaps match; else None."""
    if len(dates) < 2:
        return None
    gaps = [(dates[i] - dates[i - 1]).days for i in range(1, len(dates))]
    avg = sum(gaps) / len(gaps)

    if abs(avg - CADENCE_MONTHLY_DAYS) <= CADENCE_MONTHLY_TOLERANCE:
        return CADENCE_MONTHLY_DAYS
    if abs(avg - CADENCE_YEARLY_DAYS) <= CADENCE_YEARLY_TOLERANCE:
        return CADENCE_YEARLY_DAYS
    return None


def _project_next_expected(
    first_seen_at: datetime.date | None, cadence_days: int
) -> datetime.date | None:
    if first_seen_at is None:
        return None
    today = datetime.date.today()
    if first_seen_at > today:
        return first_seen_at
    # The first date of the calendar series after today: a monthly charge first
    # seen on the 5th is next due on a 5th, however long ago that was.
    return CalendarCadence.from_days(cadence_days, first_seen_at).after(today)


def _charge_matches(sub: Subscription, tx: Transaction) -> bool:
    """Is ``tx`` the charge ``sub`` expects next? (See ``advance_on_charges``.)"""
    if sub.next_expected_at is None or tx.is_internal_transfer:
        return False
    if tx.type != TransactionType.EXPENSE:
        return False
    if abs((tx.date - sub.next_expected_at).days) > CHARGE_DATE_TOLERANCE_DAYS:
        return False
    expected = abs(sub.amount)
    if abs(abs(tx.amount) - expected) > expected * CHARGE_AMOUNT_TOLERANCE_PCT:
        return False
    if sub.payee_id is not None:
        return tx.payee_id == sub.payee_id
    key = merchant_key_from_description(sub.name)
    return bool(key) and merchant_key_from_description(tx.description) == key


def _settle_charge(sub: Subscription, charged_on: datetime.date) -> None:
    """Record a charge and move ``next_expected_at`` past the date it settled."""
    expected = sub.next_expected_at
    if expected is None:
        return
    sub.last_seen_at = charged_on
    sub.next_expected_at = CalendarCadence.from_days(sub.cadence_days, expected).after(expected)


def _must_be_active(sub: Subscription) -> None:
    """Only an active subscription is muted or cancelled; the others are reactivated first."""
    if sub.status != SubscriptionStatus.ACTIVE:
        raise ConflictError(
            f"Subscription {sub.id} is not active",
            message_key="errors.subscription.not_active",
        )


def _mark_cancelled(sub: Subscription) -> None:
    sub.status = SubscriptionStatus.CANCELLED
    sub.next_expected_at = None


def yearly_amount(amount: Decimal, cadence_days: int) -> Decimal:
    """What a recurring charge costs in a year, to the grosz.

    A yearly cadence (``YEARLY_CADENCE_RANGE``, 350–380 days) is one charge a
    year, so a 360-day cadence is the charge itself, not 365/360 of it; any
    other cadence scales by 365 days.
    """
    if cadence_days in YEARLY_CADENCE_RANGE:
        return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if cadence_days <= 0:
        return Decimal("0.00")
    return (amount * Decimal(365) / Decimal(cadence_days)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def _to_monthly(amount: Decimal, cadence_days: int) -> Decimal:
    """Normalise a recurring charge to a monthly equivalent.

    A monthly bill counts in full and a yearly bill as a twelfth; only odd
    cadences use the 30-day approximation.
    """
    if cadence_days <= 0:
        return Decimal("0")
    if cadence_days in MONTHLY_CADENCE_RANGE:
        return amount
    if cadence_days in YEARLY_CADENCE_RANGE:
        return amount / Decimal(12)
    return amount * Decimal(30) / Decimal(cadence_days)


__all__ = ["SubscriptionService"]
