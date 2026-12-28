# SPDX-License-Identifier: AGPL-3.0-or-later
"""The irregular-expenses fund's plan: its yearly items and the monthly transfer that feeds it.

``funds-irregular-items`` (``KAL-IRR``). The fund itself is a ``ReserveFund``
of kind ``IRREGULAR``; this service owns what makes it a plan — the costs it
saves for, each set aside at a tenth a month (``kaleta.core.irregular``), and
the funding proposal that turns their sum into a monthly planned transfer
into the fund's account, the way the salary proposal does (``KAL-SAL-004``).
"""

from __future__ import annotations

import builtins
import datetime
from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from kaleta.core.cadence import YEARLY_CADENCE_RANGE
from kaleta.core.irregular import DUE_SOON_MONTHS, monthly_contribution, months_until_due
from kaleta.exceptions import ConflictError, NotFoundError, ValidationError
from kaleta.models.account import Account
from kaleta.models.category import Category
from kaleta.models.irregular_item import IrregularItem
from kaleta.models.irregular_suggestion_dismissal import (
    IrregularSourceKind,
    IrregularSuggestionDismissal,
)
from kaleta.models.planned_transaction import PlannedTransaction, RecurrenceFrequency
from kaleta.models.reserve_fund import ReserveFund, ReserveFundKind
from kaleta.models.subscription import Subscription, SubscriptionStatus
from kaleta.models.transaction import Transaction, TransactionType, TransferDirection
from kaleta.schemas.irregular_item import (
    DerivedFundItem,
    IrregularContributionPreview,
    IrregularEntryKind,
    IrregularFundEntry,
    IrregularFundGroup,
    IrregularFundHistory,
    IrregularFundingCreate,
    IrregularFundingProposal,
    IrregularFundingResult,
    IrregularFundingState,
    IrregularFundPlan,
    IrregularGroupKind,
    IrregularItemCreate,
    IrregularItemResponse,
    IrregularItemUpdate,
    IrregularPaymentCreate,
    IrregularSuggestion,
    IrregularSuggestionAccept,
    IrregularSuggestionEvidence,
)
from kaleta.schemas.planned_transaction import (
    PlannedTransactionCreate,
    PlannedTransactionUpdate,
)
from kaleta.schemas.transaction import TransactionCreate
from kaleta.services.account_service import AccountService
from kaleta.services.category_service import CategoryService
from kaleta.services.gift_service import GiftService
from kaleta.services.planned_transaction_service import PlannedTransactionService
from kaleta.services.subscription_service import yearly_amount
from kaleta.services.text_order import text_key
from kaleta.services.transaction_service import TransactionService

#: The feature whose yearly total rides along as a derived fund line.
GIFTS_SOURCE = "gifts"

#: Rows of the fund's history the page shows, newest first.
HISTORY_LIMIT = 100

#: Derived lines this version names: (label key, hint key, the page that owns it).
_DERIVED_SOURCES: dict[str, tuple[str, str, str]] = {
    GIFTS_SOURCE: ("irregular_fund.gifts_item", "irregular_fund.gifts_item_hint", "/wizard/gifts"),
}
_OTHER_LABEL_KEY = "irregular_fund.group_other"


def first_of_next_month(today: datetime.date) -> datetime.date:
    """Where a monthly transfer starts by default."""
    year, month = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
    return datetime.date(year, month, 1)


_CENTS = Decimal("0.01")


def _planned_months_between(pt: PlannedTransaction) -> int | None:
    """Months between a plan's payments, when that is a year or more; else ``None``."""
    interval = max(pt.interval, 1)
    if pt.frequency is RecurrenceFrequency.YEARLY:
        return 12 * interval
    if pt.frequency is RecurrenceFrequency.MONTHLY and interval >= 12:
        return interval
    if pt.frequency is RecurrenceFrequency.QUARTERLY and interval >= 4:
        return 3 * interval
    return None


class IrregularItemService:
    HISTORY_LIMIT = HISTORY_LIMIT

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── The fund ──────────────────────────────────────────────────────────

    async def _fund(self, fund_id: int) -> ReserveFund:
        fund = await self.session.get(ReserveFund, fund_id)
        if fund is None:
            raise NotFoundError(
                f"Fund {fund_id} not found.",
                message_key="errors.irregular_item.fund_not_found",
                params={"fund_id": fund_id},
            )
        if fund.kind is not ReserveFundKind.IRREGULAR:
            raise ValidationError(
                "Only an irregular-expenses fund has items.",
                message_key="errors.irregular_item.not_irregular_fund",
            )
        return fund

    async def plan_exists(self, fund_id: int) -> None:
        """Refused as :meth:`plan` would be: no such fund, or not an irregular one."""
        await self._fund(fund_id)

    async def _live_fund(self, fund_id: int) -> ReserveFund:
        """The fund, for a write: an archived fund is read only."""
        fund = await self._fund(fund_id)
        if fund.is_archived:
            raise ValidationError(
                "This fund is archived. Restore it to change it.",
                message_key="errors.irregular_item.fund_archived",
            )
        return fund

    async def items(self, fund_id: int) -> builtins.list[IrregularItem]:
        """The fund's items, by due month (a cost without one last), then by name."""
        await self._fund(fund_id)
        result = await self.session.execute(
            select(IrregularItem).where(IrregularItem.fund_id == fund_id)
        )
        return sorted(
            result.scalars().all(),
            key=lambda i: (i.due_month is None, i.due_month or 0, text_key(i.name)),
        )

    async def _primary_irregular_id(self) -> int | None:
        """The irregular fund the gift total attaches to: the oldest live one.

        There can be several irregular funds, but the gifts total is one global
        figure — so it rides on exactly one, the non-archived fund with the
        lowest id, to avoid asking the user to set the money aside twice.
        """
        result = await self.session.execute(
            select(func.min(ReserveFund.id)).where(
                ReserveFund.kind == ReserveFundKind.IRREGULAR,
                ReserveFund.is_archived.is_(False),
            )
        )
        return result.scalar_one_or_none()

    async def _derived_items(self, fund: ReserveFund) -> builtins.list[DerivedFundItem]:
        """Lines owned by other features: the yearly gifts total, on the primary fund."""
        if fund.id != await self._primary_irregular_id():
            return []
        gifts_total = (await GiftService(self.session).summary()).yearly_total
        if gifts_total <= 0:
            return []
        return [self._derived(GIFTS_SOURCE, gifts_total)]

    @staticmethod
    def _derived(source: str, yearly: Decimal) -> DerivedFundItem:
        label_key, hint_key, href = _DERIVED_SOURCES.get(source, (None, None, None))
        return DerivedFundItem(
            source=source, yearly_amount=yearly, label_key=label_key, hint_key=hint_key, href=href
        )

    @staticmethod
    def responses(
        items: Sequence[IrregularItem], today: datetime.date
    ) -> builtins.list[IrregularItemResponse]:
        """The items as the API answers them, each saying whether it is due soon."""
        return [
            IrregularItemResponse.model_validate(item).model_copy(
                update={
                    "due_soon": item.due_month is not None
                    and months_until_due(item.due_month, today.month) <= DUE_SOON_MONTHS
                }
            )
            for item in items
        ]

    async def plan(self, fund_id: int, *, today: datetime.date | None = None) -> IrregularFundPlan:
        """The fund's items and what they ask for: ``KAL-IRR-001``, ``-002``, ``KAL-GFT-002``.

        ``today`` sets which month counts as "now" for each group's next due
        month (``KAL-IRR-007``); it defaults to the real date.
        """
        fund = await self._fund(fund_id)
        day = today or datetime.date.today()
        items = self.responses(await self.items(fund_id), day)
        derived = await self._derived_items(fund)
        groups = await self._groups(items, derived, day.month)
        accounts = dict((await self.session.execute(select(Account.id, Account.name))).all())
        backing_id = fund.backing_account_id
        return IrregularFundPlan(
            fund_id=fund.id,
            fund_name=fund.name,
            backing_account_id=backing_id,
            is_archived=fund.is_archived,
            backing_account_name=accounts.get(backing_id) if backing_id is not None else None,
            funding=IrregularFundingProposal(
                state=self._funding_state(backing_id, bool(items or derived), accounts),
                start_date=first_of_next_month(day),
            ),
            items=items,
            derived_items=derived,
            groups=groups,
            yearly_total=(
                sum((i.yearly_amount for i in items), Decimal("0.00"))
                + sum((d.yearly_amount for d in derived), Decimal("0.00"))
            ),
            # The sum of what each row shows, so the column adds up on screen.
            monthly_total=(
                sum((i.monthly_contribution for i in items), Decimal("0.00"))
                + sum((d.monthly_contribution for d in derived), Decimal("0.00"))
            ),
            balance=(
                await AccountService(self.session).balance(fund.backing_account_id)
                if fund.backing_account_id is not None
                else Decimal("0.00")
            ),
        )

    @staticmethod
    def _funding_state(
        backing_id: int | None, has_rows: bool, accounts: dict[int, str]
    ) -> IrregularFundingState:
        """The proposal needs the fund's account, a row, and another account to pay from."""
        if backing_id is None:
            return IrregularFundingState.NEEDS_ACCOUNT
        if not has_rows:
            return IrregularFundingState.NEEDS_ITEMS
        if not any(account_id != backing_id for account_id in accounts):
            return IrregularFundingState.NEEDS_SOURCE
        return IrregularFundingState.READY

    # ── Groups (``KAL-IRR-007``) ──────────────────────────────────────────

    async def _roots(self) -> dict[int, tuple[int, str]]:
        """Each category's top-level ancestor: ``{category_id: (root_id, root_name)}``.

        The walk keeps a visited set, so a cycle or a parent that is gone stops
        it at the last category it reached rather than looping.
        """
        rows = await self.session.execute(select(Category.id, Category.parent_id, Category.name))
        nodes = {cid: (parent_id, name) for cid, parent_id, name in rows.all()}
        roots: dict[int, tuple[int, str]] = {}
        for cid in nodes:
            current, seen = cid, {cid}
            while True:
                parent_id = nodes[current][0]
                if parent_id is None or parent_id not in nodes or parent_id in seen:
                    break
                seen.add(parent_id)
                current = parent_id
            roots[cid] = (current, nodes[current][1])
        return roots

    async def _groups(
        self,
        items: Sequence[IrregularItemResponse],
        derived: Sequence[DerivedFundItem],
        today_month: int,
    ) -> builtins.list[IrregularFundGroup]:
        """The rows by top-level category; an item without one goes to ``other``."""
        roots = await self._roots() if any(i.category_id is not None for i in items) else {}
        buckets: dict[str, builtins.list[IrregularItemResponse]] = {}
        labels: dict[str, tuple[int, str]] = {}
        for item in items:
            root = roots.get(item.category_id) if item.category_id is not None else None
            if root is None:
                key = IrregularGroupKind.OTHER.value
            else:
                key = f"{IrregularGroupKind.CATEGORY.value}:{root[0]}"
                labels[key] = root
            # ``items`` is already in the page's order; a bucket keeps it.
            buckets.setdefault(key, []).append(item)

        groups = [
            IrregularFundGroup(
                key=key,
                kind=IrregularGroupKind.CATEGORY if key in labels else IrregularGroupKind.OTHER,
                category_id=labels[key][0] if key in labels else None,
                label=labels[key][1] if key in labels else None,
                label_key=None if key in labels else _OTHER_LABEL_KEY,
                item_ids=[i.id for i in rows],
                yearly_total=sum((i.yearly_amount for i in rows), Decimal("0.00")),
                monthly_total=sum((i.monthly_contribution for i in rows), Decimal("0.00")),
                next_due_month=self._next_due_month(
                    [i.due_month for i in rows if i.due_month is not None], today_month
                ),
            )
            for key, rows in buckets.items()
        ]
        groups.extend(
            IrregularFundGroup(
                key=f"{IrregularGroupKind.DERIVED.value}:{d.source}",
                kind=IrregularGroupKind.DERIVED,
                label_key=d.label_key,
                derived_sources=[d.source],
                yearly_total=d.yearly_amount,
                monthly_total=d.monthly_contribution,
            )
            for d in derived
        )
        return sorted(groups, key=lambda g: (-g.yearly_total, text_key(g.label or g.key)))

    @staticmethod
    def _next_due_month(months: Sequence[int], today_month: int) -> int | None:
        """The month that comes next from ``today_month`` (this month first)."""
        if not months:
            return None
        return min(months, key=lambda m: months_until_due(m, today_month))

    # ── Items ─────────────────────────────────────────────────────────────

    async def create(self, fund_id: int, data: IrregularItemCreate) -> IrregularItem:
        await self._live_fund(fund_id)
        await self._check_sources(None, data.source_subscription_id, data.source_planned_id)
        item = IrregularItem(fund_id=fund_id, **data.model_dump())
        self.session.add(item)
        await self._commit_linked()
        await self.session.refresh(item)
        return item

    async def _check_sources(
        self, item_id: int | None, subscription_id: int | None, planned_id: int | None
    ) -> None:
        """The sources exist and no other item is linked to them (else 404 / 409)."""
        for column, model, source_id in (
            (IrregularItem.source_subscription_id, Subscription, subscription_id),
            (IrregularItem.source_planned_id, PlannedTransaction, planned_id),
        ):
            if source_id is None:
                continue
            if await self.session.get(model, source_id) is None:
                raise NotFoundError(
                    f"Source {source_id} not found.",
                    message_key="errors.irregular_item.source_not_found",
                    params={"source_id": source_id},
                )
            holder = await self.session.scalar(select(IrregularItem.id).where(column == source_id))
            if holder is not None and holder != item_id:
                raise ConflictError(
                    "That payment schedule is linked to another item already.",
                    message_key="errors.irregular_item.source_already_linked",
                )

    async def _commit_linked(self) -> None:
        """Commit; a race past ``_check_sources`` hits the unique index — the same 409."""
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(
                "That payment schedule is linked to another item already.",
                message_key="errors.irregular_item.source_already_linked",
            ) from exc

    async def _item(self, item_id: int) -> IrregularItem:
        item = await self.session.get(IrregularItem, item_id)
        if item is None:
            raise NotFoundError(
                f"Item {item_id} not found.",
                message_key="errors.irregular_item.item_not_found",
                params={"item_id": item_id},
            )
        return item

    async def _item_in(self, item_id: int, fund_id: int | None) -> IrregularItem:
        """The item, for a write; with ``fund_id``, only if it is that fund's (else not found).

        The fund it is in must not be archived.
        """
        if fund_id is None:
            item = await self._item(item_id)
            await self._live_fund(item.fund_id)
            return item
        await self._live_fund(fund_id)
        item = await self._item(item_id)
        if item.fund_id != fund_id:
            raise NotFoundError(
                f"Item {item_id} not found in fund {fund_id}.",
                message_key="errors.irregular_item.item_not_found",
                params={"item_id": item_id},
            )
        return item

    async def update(
        self, item_id: int, data: IrregularItemUpdate, *, fund_id: int | None = None
    ) -> IrregularItem:
        item = await self._item_in(item_id, fund_id)
        changes = data.model_dump(exclude_unset=True)
        await self._check_sources(
            item.id,
            changes.get("source_subscription_id"),
            changes.get("source_planned_id"),
        )
        for field, value in changes.items():
            if field in ("name", "yearly_amount") and value is None:
                continue
            setattr(item, field, value)
        await self._commit_linked()
        await self.session.refresh(item)
        return item

    async def delete(self, item_id: int, *, fund_id: int | None = None) -> None:
        await self.session.delete(await self._item_in(item_id, fund_id))
        await self.session.commit()

    # ── Suggestions (``KAL-IRR-009``…``011``) ─────────────────────────────

    async def _linked_sources(self) -> tuple[set[int], set[int]]:
        """Subscription and planned ids an item of any irregular fund is linked to."""
        rows = await self.session.execute(
            select(IrregularItem.source_subscription_id, IrregularItem.source_planned_id)
        )
        subs: set[int] = set()
        planned: set[int] = set()
        for sub_id, planned_id in rows.all():
            if sub_id is not None:
                subs.add(sub_id)
            if planned_id is not None:
                planned.add(planned_id)
        return subs, planned

    async def _dismissed(self) -> set[tuple[IrregularSourceKind, str]]:
        rows = await self.session.execute(
            select(
                IrregularSuggestionDismissal.source_kind, IrregularSuggestionDismissal.source_key
            )
        )
        return {(kind, key) for kind, key in rows.all()}

    async def suggestions(
        self, fund_id: int, *, today: datetime.date | None = None
    ) -> builtins.list[IrregularSuggestion]:
        """Fund items proposed from yearly subscriptions and yearly-or-slower plans.

        Only the primary irregular fund gets them (the gifts rule). A source
        already linked to an item of any fund, or dismissed, is left out. The
        sources are read, never changed.
        """
        fund = await self._fund(fund_id)
        if fund.id != await self._primary_irregular_id():
            return []
        ref = today or datetime.date.today()
        linked_subs, linked_planned = await self._linked_sources()
        dismissed = await self._dismissed()
        subscription_tree = await CategoryService(self.session).subscription_category_ids()

        def _category(category_id: int | None) -> int | None:
            return None if category_id in subscription_tree else category_id

        found: builtins.list[IrregularSuggestion] = []
        active = (
            (
                await self.session.execute(
                    select(Subscription).where(
                        Subscription.status == SubscriptionStatus.ACTIVE,
                        Subscription.cancelled_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        for sub in active:
            if (
                sub.cadence_days < YEARLY_CADENCE_RANGE.start
                or sub.id in linked_subs
                or (IrregularSourceKind.SUBSCRIPTION, str(sub.id)) in dismissed
            ):
                continue
            next_date = sub.next_expected_at
            found.append(
                IrregularSuggestion(
                    source_kind=IrregularSourceKind.SUBSCRIPTION,
                    source_id=sub.id,
                    name=sub.name[:100],
                    yearly_amount=yearly_amount(sub.amount, sub.cadence_days),
                    due_month=next_date.month if next_date is not None else None,
                    category_id=_category(sub.category_id),
                    evidence=IrregularSuggestionEvidence(
                        message_key=(
                            "irregular_fund.evidence_subscription"
                            if next_date is not None
                            else "irregular_fund.evidence_subscription_no_date"
                        ),
                        params={
                            "days": str(sub.cadence_days),
                            "date": next_date.isoformat() if next_date is not None else "",
                        },
                    ),
                )
            )

        # One cost entered both as a subscription and a plan is suggested once.
        subscribed_payees = {s.payee_id for s in active if s.payee_id is not None}
        planned_svc = PlannedTransactionService(self.session)
        plans = (
            (
                await self.session.execute(
                    select(PlannedTransaction).where(
                        PlannedTransaction.is_active.is_(True),
                        PlannedTransaction.type == TransactionType.EXPENSE,
                    )
                )
            )
            .scalars()
            .all()
        )
        for pt in plans:
            months = _planned_months_between(pt)
            if (
                months is None
                or pt.id in linked_planned
                or (IrregularSourceKind.PLANNED, str(pt.id)) in dismissed
                or (pt.payee_id is not None and pt.payee_id in subscribed_payees)
            ):
                continue
            next_date = planned_svc.next_occurrence(pt, after=ref)
            if next_date is None:
                continue  # the plan has ended
            found.append(
                IrregularSuggestion(
                    source_kind=IrregularSourceKind.PLANNED,
                    source_id=pt.id,
                    name=pt.name[:100],
                    yearly_amount=(abs(pt.amount) * 12 / Decimal(months)).quantize(
                        _CENTS, rounding=ROUND_HALF_UP
                    ),
                    due_month=next_date.month,
                    category_id=_category(pt.category_id),
                    evidence=IrregularSuggestionEvidence(
                        message_key="irregular_fund.evidence_planned",
                        params={"months": str(months), "date": next_date.isoformat()},
                    ),
                )
            )
        if any(f.category_id is not None for f in found):
            roots = await self._roots()
            for suggestion in found:
                root = roots.get(suggestion.category_id) if suggestion.category_id else None
                if root is not None:
                    suggestion.group_key = f"{IrregularGroupKind.CATEGORY.value}:{root[0]}"
                    suggestion.group_label = root[1]
        return sorted(found, key=lambda g: (-g.yearly_amount, text_key(g.name)))

    @staticmethod
    def _source_column(kind: IrregularSourceKind) -> InstrumentedAttribute[int | None]:
        return (
            IrregularItem.source_subscription_id
            if kind is IrregularSourceKind.SUBSCRIPTION
            else IrregularItem.source_planned_id
        )

    async def accept(
        self,
        fund_id: int,
        payload: IrregularSuggestionAccept,
        *,
        today: datetime.date | None = None,
    ) -> tuple[IrregularItem, bool]:
        """Create the fund item a suggestion proposes; ``(item, created)``.

        The amounts come from the live source, never from the caller; only the
        overrides the user typed are taken. A source already linked to an item
        of this fund returns that item (a double click); of another fund, 409.
        """
        await self._live_fund(fund_id)
        holder = await self.session.scalar(
            select(IrregularItem).where(
                self._source_column(payload.source_kind) == payload.source_id
            )
        )
        if holder is not None:
            if holder.fund_id == fund_id:
                return holder, False
            raise ConflictError(
                "That payment schedule is linked to another item already.",
                message_key="errors.irregular_item.source_already_linked",
            )
        suggestion = next(
            (
                s
                for s in await self.suggestions(fund_id, today=today)
                if s.source_kind is payload.source_kind and s.source_id == payload.source_id
            ),
            None,
        )
        if suggestion is None:
            raise NotFoundError(
                "That suggestion is not offered.",
                message_key="errors.irregular_item.suggestion_not_found",
            )
        overrides = payload.overrides
        given = overrides.model_fields_set
        item = IrregularItem(
            fund_id=fund_id,
            name=overrides.name if overrides.name is not None else suggestion.name,
            yearly_amount=(
                overrides.yearly_amount
                if overrides.yearly_amount is not None
                else suggestion.yearly_amount
            ),
            due_month=overrides.due_month if "due_month" in given else suggestion.due_month,
            category_id=(
                overrides.category_id if "category_id" in given else suggestion.category_id
            ),
            source_subscription_id=(
                payload.source_id
                if payload.source_kind is IrregularSourceKind.SUBSCRIPTION
                else None
            ),
            source_planned_id=(
                payload.source_id if payload.source_kind is IrregularSourceKind.PLANNED else None
            ),
        )
        self.session.add(item)
        await self._commit_linked()
        await self.session.refresh(item)
        return item, True

    async def dismiss(self, fund_id: int, kind: IrregularSourceKind, source_id: int) -> None:
        """Stop suggesting a source, in every fund; dismissing twice is the same."""
        await self._live_fund(fund_id)
        key = str(source_id)
        exists = await self.session.scalar(
            select(IrregularSuggestionDismissal.id).where(
                IrregularSuggestionDismissal.source_kind == kind,
                IrregularSuggestionDismissal.source_key == key,
            )
        )
        if exists is not None:
            return
        self.session.add(IrregularSuggestionDismissal(source_kind=kind, source_key=key))
        try:
            await self.session.commit()
        except IntegrityError:
            # Dismissed by a concurrent request: the outcome is the same.
            await self.session.rollback()

    async def link_suggestion(
        self, fund_id: int, kind: IrregularSourceKind, source_id: int, item_id: int
    ) -> IrregularItem:
        """Link a suggested source to one of the fund's items that has no source yet.

        The suggestion's kind decides which of the item's two links is set.
        """
        item = await self._item_in(item_id, fund_id)
        if item.source_subscription_id is not None or item.source_planned_id is not None:
            raise ConflictError(
                "That item is linked to a payment schedule already.",
                message_key="errors.irregular_item.item_already_linked",
                field="item_id",
            )
        update = (
            IrregularItemUpdate(source_subscription_id=source_id)
            if kind is IrregularSourceKind.SUBSCRIPTION
            else IrregularItemUpdate(source_planned_id=source_id)
        )
        return await self.update(item.id, update, fund_id=fund_id)

    async def sync_from_subscription(self, subscription: Subscription) -> None:
        """Set the linked item's yearly amount from the subscription's new charge.

        Called by the annual review's explicit "adjust" (not a silent sync).
        The caller commits.
        """
        item = await self.session.scalar(
            select(IrregularItem).where(IrregularItem.source_subscription_id == subscription.id)
        )
        if item is not None:
            item.yearly_amount = yearly_amount(subscription.amount, subscription.cadence_days)

    # ── The funding proposal (``KAL-IRR-003``) ────────────────────────────

    async def create_funding_plan(
        self, fund_id: int, payload: IrregularFundingCreate
    ) -> PlannedTransaction:
        """:meth:`plan_funding`, answered with the planned transfer itself."""
        result = await self.plan_funding(fund_id, payload)
        planned = await self.session.get(PlannedTransaction, result.planned_transaction_id)
        if planned is None:
            raise NotFoundError(
                "Planned transfer not found.",
                message_key="errors.irregular_item.planned_transfer_not_found",
            )
        return planned

    async def plan_funding(
        self,
        fund_id: int,
        payload: IrregularFundingCreate,
        *,
        today: datetime.date | None = None,
    ) -> IrregularFundingResult:
        """A monthly planned transfer of the fund's contribution into its account.

        The transfer names both accounts, as the salary plan does: ``account_id``
        is where the money leaves, ``target_account_id`` the fund's account, so
        posting it writes both legs and the fund receives the money. The
        description keeps the ``source → target`` label for the calendar.

        An active transfer on the same route is refreshed in place
        (``KAL-IRR-006``). One planned before transfers named their target is
        found by its description, and gets the target now.
        """
        await self._live_fund(fund_id)
        day = today or datetime.date.today()
        plan = await self.plan(fund_id, today=day)
        if plan.backing_account_id is None:
            raise ValidationError(
                "The fund needs an account before it can be fed.",
                message_key="errors.irregular_item.fund_needs_account",
            )
        if plan.monthly_total <= 0:
            raise ValidationError(
                "Add an item before planning the monthly transfer.",
                message_key="errors.irregular_item.add_item_before_planning",
            )
        if payload.from_account_id == plan.backing_account_id:
            raise ValidationError(
                "The money has to come from another account than the fund's.",
                message_key="errors.irregular_item.source_must_differ",
                field="from_account_id",
            )
        source = await self.session.get(Account, payload.from_account_id)
        target = await self.session.get(Account, plan.backing_account_id)
        if source is None or target is None:
            raise NotFoundError(
                "Account not found.",
                message_key="errors.irregular_item.account_not_found",
                field="from_account_id" if source is None else None,
            )
        description = f"{source.name} → {target.name}"

        planned = PlannedTransactionService(self.session)
        # Match the active transfer by its route (source → fund account), not by
        # amount: the monthly contribution moves when the fund's items change
        # (gifts fold into it), and an amount-keyed check would miss the existing
        # plan and leave a stale duplicate behind.
        for existing in await planned.list():
            if not (
                existing.is_active
                and existing.type is TransactionType.TRANSFER
                and existing.account_id == source.id
            ):
                continue
            legacy = existing.target_account_id is None and existing.description == description
            if existing.target_account_id != target.id and not legacy:
                continue
            if existing.amount == plan.monthly_total and not legacy:
                raise ConflictError(
                    "This monthly transfer is already planned.",
                    message_key="errors.irregular_item.transfer_already_planned",
                )
            # The contribution changed (or the old transfer lacks its target):
            # refresh the one transfer in place rather than plan a second one.
            refreshed = await planned.update(
                existing.id,
                PlannedTransactionUpdate(amount=plan.monthly_total, target_account_id=target.id),
            )
            if refreshed is None:
                raise NotFoundError(
                    "Planned transfer not found.",
                    message_key="errors.irregular_item.planned_transfer_not_found",
                )
            return IrregularFundingResult(
                planned_transaction_id=refreshed.id, amount=refreshed.amount, refreshed=True
            )

        created = await planned.create(
            PlannedTransactionCreate(
                name=plan.fund_name,
                amount=plan.monthly_total,
                type=TransactionType.TRANSFER,
                account_id=source.id,
                target_account_id=target.id,
                description=description,
                frequency=RecurrenceFrequency.MONTHLY,
                interval=1,
                start_date=payload.start_date or first_of_next_month(day),
                is_active=True,
            )
        )
        return IrregularFundingResult(
            planned_transaction_id=created.id, amount=created.amount, refreshed=False
        )

    # ── Payments and the fund's history (``KAL-IRR-004``, ``-005``) ───────

    async def _fund_account(self, fund_id: int, *, write: bool = False) -> int:
        fund = await (self._live_fund(fund_id) if write else self._fund(fund_id))
        if fund.backing_account_id is None:
            raise ValidationError(
                "The fund has no account to pay from.",
                message_key="errors.irregular_item.fund_no_account",
            )
        return fund.backing_account_id

    async def _fund_item(self, fund_id: int, item_id: int) -> IrregularItem:
        item = await self._item(item_id)
        if item.fund_id != fund_id:
            raise ValidationError(
                "That item belongs to another fund.",
                message_key="errors.irregular_item.item_other_fund",
            )
        return item

    async def record_payment(self, fund_id: int, data: IrregularPaymentCreate) -> Transaction:
        """An expense out of the fund's account, paying one item or none (unplanned).

        The expense and its link to the item are one commit: a failure leaves
        neither, so a retry cannot leave an unplanned twin behind.
        """
        account_id = await self._fund_account(fund_id, write=True)
        item = await self._fund_item(fund_id, data.item_id) if data.item_id is not None else None
        category_id = data.category_id or (item.category_id if item is not None else None)
        if category_id is None:
            raise ValidationError(
                "Choose a category for the payment.",
                message_key="errors.irregular_item.payment_needs_category",
                field="category_id",
            )
        description = data.description.strip() or (item.name if item is not None else "")
        tx = await TransactionService(self.session).create(
            TransactionCreate(
                account_id=account_id,
                category_id=category_id,
                amount=data.amount,
                type=TransactionType.EXPENSE,
                date=data.date,
                description=description,
            ),
            commit=False,
        )
        if item is not None:
            tx.irregular_item_id = item.id
        await self.session.commit()
        return tx

    async def entry(self, fund_id: int, transaction_id: int) -> IrregularFundEntry:
        """One movement of the fund's history, as the history shows it."""
        account_id = await self._fund_account(fund_id)
        tx = await self.session.get(Transaction, transaction_id, populate_existing=True)
        if tx is None or tx.account_id != account_id:
            raise NotFoundError(
                f"Transaction {transaction_id} not found.",
                message_key="errors.irregular_item.transaction_not_found",
                params={"transaction_id": transaction_id},
            )
        names = {i.id: i.name for i in await self.items(fund_id)}
        return self._entry(tx, names)

    async def link_payment(self, fund_id: int, transaction_id: int, item_id: int | None) -> None:
        """Say which item an expense on the fund's account paid; ``None`` makes it unplanned."""
        account_id = await self._fund_account(fund_id, write=True)
        tx = await self.session.get(Transaction, transaction_id)
        if tx is None:
            raise NotFoundError(
                f"Transaction {transaction_id} not found.",
                message_key="errors.irregular_item.transaction_not_found",
                params={"transaction_id": transaction_id},
            )
        if tx.account_id != account_id or tx.type is not TransactionType.EXPENSE:
            raise ValidationError(
                "Only an expense paid from the fund's account is a payment.",
                message_key="errors.irregular_item.only_expense_is_payment",
            )
        if item_id is not None:
            await self._fund_item(fund_id, item_id)
        tx.irregular_item_id = item_id
        await self.session.commit()

    async def history(self, fund_id: int) -> builtins.list[IrregularFundEntry]:
        """The fund's account's movements, newest first, each said for what it is."""
        return (await self.history_page(fund_id)).entries

    async def history_page(self, fund_id: int) -> IrregularFundHistory:
        """The latest ``HISTORY_LIMIT`` movements, and whether older ones exist."""
        account_id = await self._fund_account(fund_id)
        names = {i.id: i.name for i in await self.items(fund_id)}
        rows = await self.session.execute(
            select(Transaction)
            .where(Transaction.account_id == account_id)
            .order_by(Transaction.date.desc(), Transaction.id.desc())
            .limit(HISTORY_LIMIT + 1)
        )
        found = rows.scalars().all()
        return IrregularFundHistory(
            entries=[self._entry(tx, names) for tx in found[:HISTORY_LIMIT]],
            limit=HISTORY_LIMIT,
            has_more=len(found) > HISTORY_LIMIT,
        )

    @staticmethod
    def _entry(tx: Transaction, names: dict[int, str]) -> IrregularFundEntry:
        incoming = tx.type is TransactionType.INCOME or (
            tx.type is TransactionType.TRANSFER and tx.transfer_direction is TransferDirection.IN
        )
        item_id = tx.irregular_item_id if tx.irregular_item_id in names else None
        if incoming:
            kind = IrregularEntryKind.CONTRIBUTION
        elif tx.type is TransactionType.EXPENSE:
            kind = (
                IrregularEntryKind.PAYMENT if item_id is not None else IrregularEntryKind.UNPLANNED
            )
        else:
            kind = IrregularEntryKind.WITHDRAWAL
        return IrregularFundEntry(
            transaction_id=tx.id,
            date=tx.date,
            description=tx.description,
            amount=tx.amount if incoming else -tx.amount,
            kind=kind,
            item_id=item_id,
            item_name=names.get(item_id) if item_id is not None else None,
        )

    @staticmethod
    def monthly_contribution(yearly: Decimal) -> Decimal:
        """The ÷10 rule, for views that preview an amount being typed."""
        return monthly_contribution(yearly)

    @staticmethod
    def preview(yearly: Decimal) -> IrregularContributionPreview:
        """What a typed yearly amount asks for a month: rounded to the grosz first."""
        amount = yearly.quantize(_CENTS, rounding=ROUND_HALF_UP)
        return IrregularContributionPreview(
            yearly_amount=amount, monthly_contribution=monthly_contribution(amount)
        )
