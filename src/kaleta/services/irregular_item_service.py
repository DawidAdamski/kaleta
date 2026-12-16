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
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.core.irregular import monthly_contribution, months_until_due
from kaleta.exceptions import ConflictError, NotFoundError, ValidationError
from kaleta.models.account import Account
from kaleta.models.category import Category
from kaleta.models.irregular_item import IrregularItem
from kaleta.models.planned_transaction import PlannedTransaction, RecurrenceFrequency
from kaleta.models.reserve_fund import ReserveFund, ReserveFundKind
from kaleta.models.transaction import Transaction, TransactionType, TransferDirection
from kaleta.schemas.irregular_item import (
    DerivedFundItem,
    IrregularEntryKind,
    IrregularFundEntry,
    IrregularFundGroup,
    IrregularFundingCreate,
    IrregularFundPlan,
    IrregularGroupKind,
    IrregularItemCreate,
    IrregularItemResponse,
    IrregularItemUpdate,
    IrregularPaymentCreate,
)
from kaleta.schemas.planned_transaction import (
    PlannedTransactionCreate,
    PlannedTransactionUpdate,
)
from kaleta.schemas.transaction import TransactionCreate
from kaleta.services.account_service import AccountService
from kaleta.services.gift_service import GiftService
from kaleta.services.planned_transaction_service import PlannedTransactionService
from kaleta.services.text_order import text_key
from kaleta.services.transaction_service import TransactionService

#: The feature whose yearly total rides along as a derived fund line.
GIFTS_SOURCE = "gifts"

#: Rows of the fund's history the page shows, newest first.
HISTORY_LIMIT = 100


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
        return [DerivedFundItem(source=GIFTS_SOURCE, yearly_amount=gifts_total)]

    async def plan(self, fund_id: int, *, today: datetime.date | None = None) -> IrregularFundPlan:
        """The fund's items and what they ask for: ``KAL-IRR-001``, ``-002``, ``KAL-GFT-002``.

        ``today`` sets which month counts as "now" for each group's next due
        month (``KAL-IRR-007``); it defaults to the real date.
        """
        fund = await self._fund(fund_id)
        items = [IrregularItemResponse.model_validate(i) for i in await self.items(fund_id)]
        derived = await self._derived_items(fund)
        groups = await self._groups(items, derived, (today or datetime.date.today()).month)
        return IrregularFundPlan(
            fund_id=fund.id,
            fund_name=fund.name,
            backing_account_id=fund.backing_account_id,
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
        await self._fund(fund_id)
        item = IrregularItem(fund_id=fund_id, **data.model_dump())
        self.session.add(item)
        await self.session.commit()
        await self.session.refresh(item)
        return item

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
        """The item; with ``fund_id``, only if it is that irregular fund's (else not found)."""
        if fund_id is None:
            return await self._item(item_id)
        await self._fund(fund_id)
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
        for field, value in data.model_dump(exclude_unset=True).items():
            if field in ("name", "yearly_amount") and value is None:
                continue
            setattr(item, field, value)
        await self.session.commit()
        await self.session.refresh(item)
        return item

    async def delete(self, item_id: int, *, fund_id: int | None = None) -> None:
        await self.session.delete(await self._item_in(item_id, fund_id))
        await self.session.commit()

    # ── The funding proposal (``KAL-IRR-003``) ────────────────────────────

    async def create_funding_plan(
        self, fund_id: int, payload: IrregularFundingCreate
    ) -> PlannedTransaction:
        """A monthly planned transfer of the fund's contribution into its account.

        Planned transactions carry one account, so — as for the salary — the
        transfer sits on the account the money leaves, and the fund's account
        is named in the description.
        """
        plan = await self.plan(fund_id)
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
            )
        source = await self.session.get(Account, payload.from_account_id)
        target = await self.session.get(Account, plan.backing_account_id)
        if source is None or target is None:
            raise NotFoundError(
                "Account not found.",
                message_key="errors.irregular_item.account_not_found",
            )
        description = f"{source.name} → {target.name}"

        planned = PlannedTransactionService(self.session)
        # Match the active transfer by its route (source → fund account), not by
        # amount: the monthly contribution moves when the fund's items change
        # (gifts fold into it), and an amount-keyed check would miss the existing
        # plan and leave a stale duplicate behind.
        for existing in await planned.list():
            if (
                existing.is_active
                and existing.type is TransactionType.TRANSFER
                and existing.account_id == source.id
                and existing.description == description
            ):
                if existing.amount == plan.monthly_total:
                    raise ConflictError(
                        "This monthly transfer is already planned.",
                        message_key="errors.irregular_item.transfer_already_planned",
                    )
                # The contribution changed: refresh the one transfer in place
                # rather than planning a second one beside it.
                refreshed = await planned.update(
                    existing.id,
                    PlannedTransactionUpdate(amount=plan.monthly_total),
                )
                if refreshed is None:
                    raise NotFoundError(
                        "Planned transfer not found.",
                        message_key="errors.irregular_item.planned_transfer_not_found",
                    )
                return refreshed

        return await planned.create(
            PlannedTransactionCreate(
                name=plan.fund_name,
                amount=plan.monthly_total,
                type=TransactionType.TRANSFER,
                account_id=source.id,
                description=description,
                frequency=RecurrenceFrequency.MONTHLY,
                interval=1,
                start_date=payload.start_date,
                is_active=True,
            )
        )

    # ── Payments and the fund's history (``KAL-IRR-004``, ``-005``) ───────

    async def _fund_account(self, fund_id: int) -> int:
        fund = await self._fund(fund_id)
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
        """An expense out of the fund's account, paying one item or none (unplanned)."""
        account_id = await self._fund_account(fund_id)
        item = await self._fund_item(fund_id, data.item_id) if data.item_id is not None else None
        category_id = data.category_id or (item.category_id if item is not None else None)
        if category_id is None:
            raise ValidationError(
                "Choose a category for the payment.",
                message_key="errors.irregular_item.payment_needs_category",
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
            )
        )
        if item is not None:
            tx.irregular_item_id = item.id
            await self.session.commit()
        return tx

    async def link_payment(self, fund_id: int, transaction_id: int, item_id: int | None) -> None:
        """Say which item an expense on the fund's account paid; ``None`` makes it unplanned."""
        account_id = await self._fund_account(fund_id)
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
        account_id = await self._fund_account(fund_id)
        names = {i.id: i.name for i in await self.items(fund_id)}
        rows = await self.session.execute(
            select(Transaction)
            .where(Transaction.account_id == account_id)
            .order_by(Transaction.date.desc(), Transaction.id.desc())
            .limit(HISTORY_LIMIT)
        )
        return [self._entry(tx, names) for tx in rows.scalars().all()]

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
