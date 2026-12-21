# SPDX-License-Identifier: AGPL-3.0-or-later
"""Merging duplicate transactions and categories into the one that is kept.

A merge deletes rows, so it follows three rules:

- it locks its rows first, lowest id first, and refuses when one is gone. Of two
  merges of the same rows, in two tabs or from a double click, one runs;
- it checks again what the detector saw, because the page may be old;
- everything that names a merged row names the kept one afterwards, in the same
  commit. ``test_dedupe_merges.py`` fails when a new table points at either.
"""

from __future__ import annotations

import datetime
import json
from collections.abc import Collection, Iterable
from typing import Any

from sqlalchemy import Row, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute, aliased

from kaleta.exceptions import ConflictError, KaletaError, NotFoundError, ValidationError
from kaleta.models.budget import Budget
from kaleta.models.categorisation_rule import CategorisationRule
from kaleta.models.category import Category
from kaleta.models.dismissed_transfer_pair import DismissedTransferPair
from kaleta.models.holding import HoldingPurchase
from kaleta.models.irregular_item import IrregularItem
from kaleta.models.personal_loan import PersonalLoan, PersonalLoanRepayment
from kaleta.models.planned_transaction import PlannedTransaction
from kaleta.models.report import SavedReport
from kaleta.models.reserve_fund import ReserveFund
from kaleta.models.subscription import Subscription
from kaleta.models.tag import transaction_tags
from kaleta.models.transaction import Transaction, TransactionSplit
from kaleta.models.yearly_plan import YearlyPlan
from kaleta.services.category_service import lock_category_tree

#: How far apart two entries of one payment may be booked.
DUPLICATE_TX_DATE_WINDOW = datetime.timedelta(days=1)

#: What a transaction paid, by kind: a gift, a loan, one day of a plan.
type Links = dict[str, object]

#: Every column with a category in it, apart from the two that need more than a
#: move: a budget (one a month) and a parent (never the category itself).
_CATEGORY_COLUMNS: tuple[InstrumentedAttribute[Any], ...] = (
    Transaction.category_id,
    TransactionSplit.category_id,
    PlannedTransaction.category_id,
    ReserveFund.backing_category_id,
    IrregularItem.category_id,
    Subscription.category_id,
    CategorisationRule.category_id,
)


def _merged_ids(keeper_id: int, other_ids: Iterable[int]) -> list[int]:
    """The rows to delete, each once and in order; never the one that is kept."""
    ids = sorted(set(other_ids))
    if keeper_id in ids:
        raise ValidationError(
            "keep_id must not be in merge_ids",
            message_key="errors.housekeeping.keeper_in_merge",
            field="merge_ids",
        )
    return ids


def _check_all_found(wanted: Collection[int], found: Collection[object]) -> None:
    if len(found) != len(wanted):
        raise NotFoundError(
            "At least one row of the merge no longer exists",
            message_key="errors.housekeeping.rows_gone",
        )


async def loan_and_holding_links(session: AsyncSession) -> dict[int, Links]:
    """What a loan, a repayment or a holding purchase says a transaction paid, by its id."""
    links: dict[int, Links] = {}
    named_by: tuple[tuple[str, InstrumentedAttribute[int | None]], ...] = (
        ("loan", PersonalLoan.transaction_id),
        ("loan", PersonalLoanRepayment.linked_transaction_id),
        ("holding", HoldingPurchase.transaction_id),
    )
    for kind, column in named_by:
        result = await session.execute(select(column, column.class_.id).where(column.is_not(None)))
        for transaction_id, row_id in result.all():
            links.setdefault(transaction_id, {})[kind] = (column.class_.__tablename__, row_id)
    return links


def own_links(tx: Transaction | Row[*tuple[Any, ...]]) -> Links:
    """What the transaction itself says it paid, or which transfer it is a side of."""
    plan = tx.planned_transaction_id
    links: Links = {
        "fund item": tx.irregular_item_id,
        "gift": tx.gift_id,
        "plan": None if plan is None else (plan, tx.planned_occurrence_date or tx.date),
        "transfer": tx.linked_transaction_id,
    }
    return {kind: value for kind, value in links.items() if value is not None}


def same_things(one: Links, other: Links) -> bool:
    """Whether two transactions can be one payment: no kind of link that both have differs."""
    return all(other.get(kind, value) == value for kind, value in one.items())


class TransactionMerge:
    """One payment that is in the ledger several times becomes one row.

    The balance needs nothing else: it is the opening balance plus the ledger, so it
    is right as soon as the extra rows are gone.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def run(self, keeper_id: int, other_ids: Iterable[int]) -> int:
        """Delete the duplicates and commit. What the kept row lacks, it takes over.

        A value it has is never replaced; when several duplicates offer one, the
        lowest id wins. Returns the number of rows deleted.
        """
        merged_ids = _merged_ids(keeper_id, other_ids)
        if not merged_ids:
            return 0
        keeper, duplicates = await self._lock(keeper_id, merged_ids)
        self._check_same_payment([keeper, *duplicates])
        await self._carry_transfer(keeper, duplicates)
        await self._check_same_things([keeper, *duplicates])
        await self._carry_categories(keeper, duplicates)
        await self._carry_tags(keeper_id, merged_ids)
        await self._carry_money_links(keeper, merged_ids)
        await self._carry_dismissed_transfers(keeper_id, merged_ids)
        taken_over = {
            field: next((v for tx in duplicates if (v := getattr(tx, field)) is not None), None)
            for field in ("irregular_item_id", "gift_id", "payee_id", "notes")
            if getattr(keeper, field) is None
        }
        plan = await self._plan_to_carry(keeper, duplicates)

        await self.session.flush()
        for duplicate in duplicates:
            # What it had has moved in the database; a loaded collection would
            # still list it, and the delete would take it along.
            self.session.expire(duplicate)
            await self.session.delete(duplicate)
        # The unit of work runs updates before deletes, so taking a duplicate's
        # plan while it is there would trip ``uq_transactions_planned_occurrence``.
        await self.session.flush()
        for field, value in taken_over.items():
            if value is not None:
                setattr(keeper, field, value)
        if plan is not None:
            keeper.planned_transaction_id, settled = plan
            keeper.planned_occurrence_date = None if settled == keeper.date else settled
        await self.session.commit()
        return len(merged_ids)

    async def _lock(
        self, keeper_id: int, merged_ids: list[int]
    ) -> tuple[Transaction, list[Transaction]]:
        """Lock the rows, and the other sides of their transfers, lowest id first.

        In one query: merging both sides of a transfer at the same time would
        otherwise make each wait for the other.
        """
        ids = [keeper_id, *merged_ids]
        partner = aliased(Transaction)
        partners = select(partner.linked_transaction_id).where(partner.id.in_(ids))
        result = await self.session.execute(
            select(Transaction)
            .where(
                Transaction.id.in_(ids)
                | Transaction.id.in_(partners)
                | Transaction.linked_transaction_id.in_(ids)
            )
            .order_by(Transaction.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        rows = {tx.id: tx for tx in result.scalars() if tx.id in ids}
        _check_all_found(ids, rows)
        return rows[keeper_id], [rows[tx_id] for tx_id in merged_ids]

    @staticmethod
    def _check_same_payment(rows: list[Transaction]) -> None:
        """Refuse when a row was changed after the page listed it as a duplicate.

        Only then is deleting it sure to correct the balance by one payment.
        """
        payments = {(tx.account_id, tx.type, tx.transfer_direction, tx.amount) for tx in rows}
        dates = [tx.date for tx in rows]
        if len(payments) > 1 or max(dates) - min(dates) > DUPLICATE_TX_DATE_WINDOW:
            raise ConflictError(
                "The transactions differ in account, type, amount or date",
                message_key="errors.housekeeping.not_duplicates",
            )

    async def _check_same_things(self, rows: list[Transaction]) -> None:
        """Refuse rows that paid two gifts, two loans or two days of a plan.

        They are two payments, however alike. One of the two things would lose its
        payment, and the balance would be wrong by it.
        """
        elsewhere = await loan_and_holding_links(self.session)
        paid: Links = {}
        for tx in rows:
            links = {**own_links(tx), **elsewhere.get(tx.id, {})}
            if not same_things(paid, links):
                raise ConflictError(
                    "The transactions are linked to different things",
                    message_key="errors.housekeeping.different_links",
                )
            paid.update(links)

    async def _carry_transfer(self, keeper: Transaction, duplicates: list[Transaction]) -> None:
        """Keep a transfer whole: its other side points at the kept row.

        With two other sides there are two transfers. Merging one side would leave
        the other account with a row that has no partner, and a wrong balance.
        """
        rows = [keeper, *duplicates]
        ids = [tx.id for tx in rows]
        linked = [tx.linked_transaction_id for tx in rows if tx.linked_transaction_id is not None]
        result = await self.session.execute(
            select(Transaction)
            .where(Transaction.id.in_(linked) | Transaction.linked_transaction_id.in_(ids))
            .order_by(Transaction.id)
            .with_for_update()
        )
        partners = result.scalars().all()
        if not partners:
            return
        if len(partners) > 1 or partners[0].id in ids:
            raise ConflictError(
                "The transactions belong to more than one transfer",
                message_key="errors.housekeeping.two_transfers",
            )
        partner = partners[0]
        side = next(
            tx
            for tx in rows
            if partner.id == tx.linked_transaction_id or tx.id == partner.linked_transaction_id
        )
        # The rate between the two sides belongs to the side that had the partner.
        keeper.exchange_rate = side.exchange_rate
        for tx in rows:
            tx.linked_transaction_id = partner.id
        keeper.is_internal_transfer = any(tx.is_internal_transfer for tx in rows)
        partner.linked_transaction_id = keeper.id

    async def _carry_categories(self, keeper: Transaction, duplicates: list[Transaction]) -> None:
        """The category, or the lines of a split, of the first duplicate that has any."""
        if keeper.is_split or keeper.category_id is not None:
            return
        source = next((tx for tx in duplicates if tx.is_split or tx.category_id is not None), None)
        if source is None:
            return
        keeper.category_id, keeper.is_split = source.category_id, source.is_split
        await self.session.execute(
            update(TransactionSplit)
            .where(TransactionSplit.transaction_id == source.id)
            .values(transaction_id=keeper.id)
        )

    async def _carry_tags(self, keeper_id: int, merged_ids: list[int]) -> None:
        tag_id, transaction_id = transaction_tags.c.tag_id, transaction_tags.c.transaction_id
        held = select(tag_id).where(transaction_id == keeper_id)
        result = await self.session.execute(
            select(tag_id)
            .where(transaction_id.in_(merged_ids), tag_id.not_in(held))
            .distinct()
            .order_by(tag_id)
        )
        missing = [{"transaction_id": keeper_id, "tag_id": tag} for tag in result.scalars()]
        if missing:
            await self.session.execute(insert(transaction_tags).values(missing))

    async def _carry_money_links(self, keeper: Transaction, merged_ids: list[int]) -> None:
        """The holding purchase and the loan or repayment the money was for.

        The database sets these links to NULL with the row, and reports would then
        count the money as spending.
        """
        for column in (
            HoldingPurchase.transaction_id,
            PersonalLoan.transaction_id,
            PersonalLoanRepayment.linked_transaction_id,
        ):
            await self.session.execute(
                update(column.class_).where(column.in_(merged_ids)).values({column.key: keeper.id})
            )
        self.session.expire(keeper, ["investment_contribution"])

    async def _carry_dismissed_transfers(self, keeper_id: int, merged_ids: list[int]) -> None:
        """ "These two are no transfer" stays true for the row that is kept."""
        first, second = (
            DismissedTransferPair.first_transaction_id,
            DismissedTransferPair.second_transaction_id,
        )
        ids = [keeper_id, *merged_ids]
        result = await self.session.execute(
            select(first, second).where(first.in_(ids) | second.in_(ids))
        )
        others: dict[int, bool] = {}
        for one, other in result.all():
            for mine, theirs in ((one, other), (other, one)):
                if mine in ids and theirs not in ids:
                    others[theirs] = others.get(theirs, False) or mine == keeper_id
        self.session.add_all(
            DismissedTransferPair(
                first_transaction_id=min(keeper_id, other),
                second_transaction_id=max(keeper_id, other),
            )
            for other, already in sorted(others.items())
            if not already
        )

    async def _plan_to_carry(
        self, keeper: Transaction, duplicates: list[Transaction]
    ) -> tuple[int, datetime.date] | None:
        """The plan a duplicate settles and the day of it, which may not be its own date."""
        if keeper.planned_transaction_id is not None:
            return None
        for duplicate in duplicates:
            plan_id = duplicate.planned_transaction_id
            if plan_id is None:
                continue
            clash = await self.session.execute(
                select(Transaction.id)
                .where(
                    Transaction.planned_transaction_id == plan_id,
                    Transaction.date == keeper.date,
                    Transaction.id.not_in([tx.id for tx in duplicates]),
                )
                .limit(1)
            )
            if clash.first() is not None:
                raise ConflictError(
                    "Another transaction settles the same plan on the kept row's day",
                    message_key="errors.housekeeping.plan_day_taken",
                )
            return plan_id, duplicate.planned_occurrence_date or duplicate.date
        return None


class CategoryMerge:
    """Categories with one name become one category."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def run(self, keeper_id: int, other_ids: Iterable[int]) -> int:
        """Move everything to the kept category, delete the others, and commit.

        Of several budgets for one month one is left: the kept category's own, or
        else the oldest. Returns the number of categories deleted.
        """
        merged_ids = _merged_ids(keeper_id, other_ids)
        if not merged_ids:
            return 0
        await lock_category_tree(self.session)
        ids = [keeper_id, *merged_ids]
        result = await self.session.execute(
            select(Category)
            .where(Category.id.in_(ids) | Category.parent_id.in_(ids))
            .order_by(Category.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        rows = {category.id: category for category in result.scalars()}
        _check_all_found(ids, [category_id for category_id in ids if category_id in rows])
        keeper = rows[keeper_id]
        merged = [rows[category_id] for category_id in merged_ids]
        refusal = self.refusal(keeper, merged, list(rows.values()))
        if refusal is not None:
            raise refusal
        parent_id = self._parent_after(keeper, merged)

        for column in _CATEGORY_COLUMNS:
            await self.session.execute(
                update(column.class_).where(column.in_(merged_ids)).values({column.key: keeper_id})
            )
        await self._merge_budgets(keeper_id, merged_ids)
        await self._rewrite_saved_reports(keeper_id, merged_ids)
        await self._rewrite_yearly_plans(keeper_id, merged_ids)
        # The merged ones leave their places first: two children of one parent may not
        # have one name. A kept child takes the place of a parent that goes.
        await self.session.execute(
            update(Category).where(Category.id.in_(merged_ids)).values(parent_id=None)
        )
        keeper.parent_id = parent_id
        await self.session.flush()
        await self.session.execute(
            update(Category)
            .where(Category.parent_id.in_(merged_ids), Category.id.not_in(ids))
            .values(parent_id=keeper_id)
        )
        for category in merged:
            # Its loaded children would be deleted with it, though they have moved.
            self.session.expire(category)
        for category in merged:
            await self.session.delete(category)
        await self.session.commit()
        return len(merged_ids)

    @classmethod
    def refusal(
        cls, keeper: Category, merged: list[Category], categories: Iterable[Category]
    ) -> KaletaError | None:
        """Why ``keeper`` cannot take the others in, or ``None`` when it can.

        ``categories`` must hold at least the children of all of them. The detector
        asks the same question to suggest a keeper that works.
        """
        group = {category.id for category in (keeper, *merged)}
        if any(category.type != keeper.type for category in merged):
            return ConflictError(
                "Income and expense categories cannot be merged",
                message_key="errors.housekeeping.mixed_types",
            )
        root = next((category for category in merged if category.is_subscriptions_root), None)
        if root is not None:
            return ConflictError(
                f"'{root.name}' holds the subscriptions and must be the one that is kept",
                message_key="errors.housekeeping.keep_subscriptions_root",
                params={"name": root.name},
            )
        names: dict[str | None, Category] = {}
        children = [c for c in categories if c.parent_id in group and c.id not in group]
        for child in children:
            if child.name_bidx is not None and child.name_bidx in names:
                return ConflictError(
                    f"Two of the categories have a subcategory '{child.name}'",
                    message_key="errors.housekeeping.children_share_a_name",
                    params={"name": child.name},
                )
            names[child.name_bidx] = child
        if cls._parent_after(keeper, merged) is not None:
            parents = {child.parent_id for child in children}
            parent = next((category for category in merged if category.id in parents), None)
            if parent is not None:
                return ConflictError(
                    f"'{parent.name}' has subcategories, and the kept one is a subcategory",
                    message_key="errors.housekeeping.third_level",
                    params={"name": parent.name},
                )
        return None

    @staticmethod
    def _parent_after(keeper: Category, merged: list[Category]) -> int | None:
        """The kept category's parent once the merged ones are gone."""
        parent_of = {category.id: category.parent_id for category in merged}
        parent_id = keeper.parent_id
        # ``pop``: a circle in old data ends at the top level instead of never.
        while parent_id in parent_of:
            parent_id = parent_of.pop(parent_id)
        return None if parent_id == keeper.id else parent_id

    async def _merge_budgets(self, keeper_id: int, merged_ids: list[int]) -> None:
        result = await self.session.execute(
            select(Budget)
            .where(Budget.category_id.in_([keeper_id, *merged_ids]))
            .order_by(Budget.id)
        )
        budgets = sorted(result.scalars(), key=lambda budget: budget.category_id != keeper_id)
        months: set[tuple[int, int]] = set()
        for budget in budgets:
            if (budget.year, budget.month) in months:
                await self.session.delete(budget)
            else:
                months.add((budget.year, budget.month))
                budget.category_id = keeper_id
        await self.session.flush()

    async def _rewrite_saved_reports(self, keeper_id: int, merged_ids: list[int]) -> None:
        """A report filtered by a merged category would come out empty."""
        for report in (await self.session.execute(select(SavedReport))).scalars():
            config = json.loads(report.config)
            chosen = config.get("category_ids") or []
            if set(chosen).isdisjoint(merged_ids):
                continue
            moved = [
                keeper_id if category_id in merged_ids else category_id for category_id in chosen
            ]
            config["category_ids"] = list(dict.fromkeys(moved))
            report.config = json.dumps(config)

    async def _rewrite_yearly_plans(self, keeper_id: int, merged_ids: list[int]) -> None:
        """A plan with a category that is gone could not be applied to the budgets."""
        for plan in (await self.session.execute(select(YearlyPlan))).scalars():
            for field in ("fixed_lines", "variable_lines"):
                lines = json.loads(getattr(plan, field))
                named = [line for line in lines if line.get("category_id") in merged_ids]
                for line in named:
                    line["category_id"] = keeper_id
                if named:
                    setattr(plan, field, json.dumps(lines))


__all__ = [
    "DUPLICATE_TX_DATE_WINDOW",
    "CategoryMerge",
    "Links",
    "TransactionMerge",
    "loan_and_holding_links",
    "own_links",
    "same_things",
]
