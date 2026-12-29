# SPDX-License-Identifier: AGPL-3.0-or-later
"""Investment holdings: purchases, hand-entered prices and contribution links (ADR-40).

A holding's figures on a day come from :class:`HoldingPosition`: units held and
cost basis are the sums over its purchases up to that day; the unit price is
the latest valuation up to that day, or the last purchase price when no
valuation exists yet. Value is units times that price. Net worth reads these
figures (``NetWorthService``) and so does the Investments page.
"""

from __future__ import annotations

import builtins
import datetime
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.util import identity_key

from kaleta.exceptions import ConflictError, NotFoundError, ValidationError
from kaleta.models.holding import Holding, HoldingPurchase, HoldingValuation
from kaleta.models.transaction import Transaction, TransactionType, TransferDirection
from kaleta.schemas.holding import (
    HoldingCreate,
    HoldingUpdate,
    PurchaseCreate,
    PurchaseUpdate,
    ValuationCreate,
    ValuationUpdate,
)
from kaleta.services.text_order import by_name

_CENT = Decimal("0.01")


def _money(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True, slots=True)
class HoldingPosition:
    """What one holding amounts to on a day."""

    units: Decimal
    cost_basis: Decimal
    unit_price: Decimal

    @property
    def value(self) -> Decimal:
        return _money(self.units * self.unit_price)

    @property
    def gain(self) -> Decimal:
        return self.value - self.cost_basis

    @property
    def gain_pct(self) -> Decimal | None:
        """Gain as a percentage of cost; ``None`` when nothing was paid."""
        if self.cost_basis == 0:
            return None
        return _money(self.gain / self.cost_basis * 100)

    @classmethod
    def on(
        cls,
        as_of: datetime.date,
        purchases: Iterable[HoldingPurchase],
        valuations: Iterable[HoldingValuation],
    ) -> HoldingPosition:
        bought = sorted(
            (p for p in purchases if p.purchased_on <= as_of),
            key=lambda p: (p.purchased_on, p.id or 0),
        )
        priced = sorted(
            (v for v in valuations if v.valued_on <= as_of),
            key=lambda v: v.valued_on,
        )
        units = sum((p.units for p in bought), Decimal("0"))
        cost = _money(sum((p.units * p.unit_price for p in bought), Decimal("0")))
        if priced:
            price = priced[-1].unit_price
        elif bought:
            price = bought[-1].unit_price
        else:
            price = Decimal("0")
        return cls(units=units, cost_basis=cost, unit_price=price)


@dataclass(frozen=True, slots=True)
class HoldingSnapshot:
    """A holding and its position on a day — one row of the Investments page."""

    holding: Holding
    position: HoldingPosition


@dataclass(frozen=True, slots=True)
class CurrencyTotals:
    """What the holdings in one currency add up to; currencies are never summed together."""

    currency: str
    value: Decimal
    cost_basis: Decimal

    @property
    def gain(self) -> Decimal:
        return self.value - self.cost_basis


class InvestmentService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── holdings ──────────────────────────────────────────────────────────

    async def list(self, *, include_archived: bool = True) -> builtins.list[Holding]:
        stmt = (
            select(Holding)
            .options(selectinload(Holding.purchases), selectinload(Holding.valuations))
            # A purchase or price added in this session must show up on a
            # holding the session already holds.
            .execution_options(populate_existing=True)
        )
        if not include_archived:
            stmt = stmt.where(Holding.archived.is_(False))
        result = await self.session.execute(stmt)
        return by_name(result.scalars().all())

    async def get(self, holding_id: int) -> Holding:
        result = await self.session.execute(
            select(Holding)
            .where(Holding.id == holding_id)
            .options(selectinload(Holding.purchases), selectinload(Holding.valuations))
            .execution_options(populate_existing=True)
        )
        holding = result.scalar_one_or_none()
        if holding is None:
            raise NotFoundError(
                f"Holding {holding_id} not found",
                message_key="errors.investment.holding_not_found",
                params={"holding_id": holding_id},
            )
        return holding

    async def create(self, data: HoldingCreate) -> Holding:
        # The schema strips the name and symbol and writes the currency in capitals.
        holding = Holding(**data.model_dump(exclude={"first_purchase"}))
        holding.purchases.append(HoldingPurchase(**data.first_purchase.model_dump()))
        self.session.add(holding)
        await self.session.commit()
        return await self.get(holding.id)

    async def update(self, holding_id: int, data: HoldingUpdate) -> Holding:
        holding = await self.get(holding_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            # A symbol sent as null or blank is taken away; other fields keep their value.
            if value is None and field != "symbol":
                continue
            setattr(holding, field, value)
        await self.session.commit()
        return await self.get(holding_id)

    async def delete(self, holding_id: int) -> None:
        holding = await self.get(holding_id)
        paid_by = [p.transaction_id for p in holding.purchases]
        await self.session.delete(holding)
        await self.session.commit()
        self._forget_contribution_flags(paid_by)

    # ── purchases ─────────────────────────────────────────────────────────

    async def add_purchase(self, holding_id: int, data: PurchaseCreate) -> HoldingPurchase:
        await self.get(holding_id)
        purchase = HoldingPurchase(holding_id=holding_id, **data.model_dump())
        self.session.add(purchase)
        await self.session.commit()
        await self.session.refresh(purchase)
        return purchase

    async def get_purchase(self, purchase_id: int) -> HoldingPurchase:
        purchase = await self.session.get(HoldingPurchase, purchase_id)
        if purchase is None:
            raise NotFoundError(
                f"Purchase {purchase_id} not found",
                message_key="errors.investment.purchase_not_found",
                params={"purchase_id": purchase_id},
            )
        return purchase

    async def update_purchase(self, purchase_id: int, data: PurchaseUpdate) -> HoldingPurchase:
        purchase = await self.get_purchase(purchase_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            if value is not None:
                setattr(purchase, field, value)
        await self.session.commit()
        await self.session.refresh(purchase)
        return purchase

    async def delete_purchase(self, purchase_id: int) -> None:
        purchase = await self.get_purchase(purchase_id)
        paid_by = purchase.transaction_id
        await self.session.delete(purchase)
        await self.session.commit()
        self._forget_contribution_flags([paid_by])

    # ── valuations ────────────────────────────────────────────────────────

    async def set_valuation(self, holding_id: int, data: ValuationCreate) -> HoldingValuation:
        """Record a unit price on a day; a second price on the same day replaces the first."""
        await self.get(holding_id)
        result = await self.session.execute(
            select(HoldingValuation).where(
                HoldingValuation.holding_id == holding_id,
                HoldingValuation.valued_on == data.valued_on,
            )
        )
        valuation = result.scalar_one_or_none()
        if valuation is None:
            valuation = HoldingValuation(holding_id=holding_id, **data.model_dump())
            self.session.add(valuation)
        else:
            valuation.unit_price = data.unit_price
        await self.session.commit()
        await self.session.refresh(valuation)
        return valuation

    async def get_valuation(self, valuation_id: int) -> HoldingValuation:
        valuation = await self.session.get(HoldingValuation, valuation_id)
        if valuation is None:
            raise NotFoundError(
                f"Price {valuation_id} not found",
                message_key="errors.investment.valuation_not_found",
                params={"valuation_id": valuation_id},
            )
        return valuation

    async def update_valuation(self, valuation_id: int, data: ValuationUpdate) -> HoldingValuation:
        """Correct a price. Its day stays: a price on the wrong day is deleted and set again."""
        valuation = await self.get_valuation(valuation_id)
        valuation.unit_price = data.unit_price
        await self.session.commit()
        await self.session.refresh(valuation)
        return valuation

    async def delete_valuation(self, valuation_id: int) -> None:
        """Remove a price; the holding falls back to its previous price, or its purchase price."""
        valuation = await self.get_valuation(valuation_id)
        await self.session.delete(valuation)
        await self.session.commit()

    # ── figures ───────────────────────────────────────────────────────────

    async def snapshots(
        self, as_of: datetime.date | None = None, *, include_archived: bool = True
    ) -> builtins.list[HoldingSnapshot]:
        day = as_of or datetime.date.today()
        return [
            self.snapshot_of(h, day) for h in await self.list(include_archived=include_archived)
        ]

    @staticmethod
    def totals_by_currency(snapshots: Iterable[HoldingSnapshot]) -> builtins.list[CurrencyTotals]:
        """Value and cost of the holdings still held, per currency, ordered by currency.

        Archived holdings are left out, as net worth leaves them out.
        """
        groups: dict[str, builtins.list[HoldingPosition]] = {}
        for s in snapshots:
            if not s.holding.archived:
                groups.setdefault(s.holding.currency, []).append(s.position)
        return [
            CurrencyTotals(
                currency=currency,
                value=sum((p.value for p in positions), Decimal("0")),
                cost_basis=sum((p.cost_basis for p in positions), Decimal("0")),
            )
            for currency, positions in sorted(groups.items())
        ]

    @staticmethod
    def snapshot_of(holding: Holding, as_of: datetime.date) -> HoldingSnapshot:
        return HoldingSnapshot(
            holding=holding,
            position=HoldingPosition.on(as_of, holding.purchases, holding.valuations),
        )

    # ── contributions (KAL-INV-004) ───────────────────────────────────────

    async def link_contribution(self, purchase_id: int, transaction_id: int) -> HoldingPurchase:
        """Say which ledger row paid for a purchase.

        The row must be money leaving the tracked accounts: an expense, or an
        outgoing transfer leg with no incoming leg on another account. A
        transfer that landed on a tracked account (a brokerage cash account
        kept in Kaleta) is refused — that money is still counted as the
        account's cash, and linking it would count it again as the holding.
        """
        purchase = await self.get_purchase(purchase_id)
        tx = await self.session.get(Transaction, transaction_id)
        if tx is None:
            raise NotFoundError(
                f"Transaction {transaction_id} not found",
                message_key="errors.investment.transaction_not_found",
                params={"transaction_id": transaction_id},
                field="transaction_id",
            )
        self._check_outflow(tx)
        result = await self.session.execute(
            select(HoldingPurchase.id).where(
                HoldingPurchase.transaction_id == transaction_id,
                HoldingPurchase.id != purchase_id,
            )
        )
        if result.scalar_one_or_none() is not None:
            raise ConflictError(
                "That transaction already pays for another purchase.",
                message_key="errors.investment.transaction_pays_another",
                field="transaction_id",
            )
        previous = purchase.transaction_id
        purchase.transaction_id = transaction_id
        await self.session.commit()
        await self.session.refresh(purchase)
        self._forget_contribution_flags([previous, transaction_id])
        return purchase

    async def unlink_contribution(self, purchase_id: int) -> HoldingPurchase:
        purchase = await self.get_purchase(purchase_id)
        previous = purchase.transaction_id
        purchase.transaction_id = None
        await self.session.commit()
        await self.session.refresh(purchase)
        self._forget_contribution_flags([previous])
        return purchase

    def _forget_contribution_flags(self, transaction_ids: Iterable[int | None]) -> None:
        """Make rows this session already holds re-read ``investment_contribution``.

        The flag is a column property loaded with the row; a link made or
        broken here would otherwise go unseen by a later read in the same
        session (the ledger's chip, an API response).
        """
        for tid in transaction_ids:
            if tid is None:
                continue
            tx = self.session.identity_map.get(identity_key(Transaction, tid))
            if tx is not None:
                self.session.expire(tx, ["investment_contribution"])

    async def contribution_candidates(self, limit: int = 50) -> builtins.list[Transaction]:
        """Recent outflows no purchase points at yet — the link picker's choices."""
        linked = select(HoldingPurchase.transaction_id).where(
            HoldingPurchase.transaction_id.is_not(None)
        )
        result = await self.session.execute(
            select(Transaction)
            .where(
                (Transaction.type == TransactionType.EXPENSE)
                | (
                    (Transaction.type == TransactionType.TRANSFER)
                    & (Transaction.transfer_direction == TransferDirection.OUT)
                    & Transaction.linked_transaction_id.is_(None)
                ),
                Transaction.id.not_in(linked),
            )
            .options(selectinload(Transaction.account))
            .order_by(Transaction.date.desc(), Transaction.id.desc())
            .limit(limit)
        )
        return builtins.list(result.scalars().all())

    @staticmethod
    def _check_outflow(tx: Transaction) -> None:
        if tx.type is TransactionType.EXPENSE:
            return
        if tx.type is TransactionType.TRANSFER and tx.transfer_direction is TransferDirection.OUT:
            if tx.linked_transaction_id is None:
                return
            raise ValidationError(
                "This transfer landed on another of your accounts, which already counts "
                "that money. Link the row that left that account instead.",
                message_key="errors.investment.transfer_lands_on_tracked_account",
                field="transaction_id",
            )
        raise ValidationError(
            "Only money leaving your accounts can pay for a purchase.",
            message_key="errors.investment.only_outflow_pays",
            field="transaction_id",
        )
