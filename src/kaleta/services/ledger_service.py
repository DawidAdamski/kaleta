# SPDX-License-Identifier: AGPL-3.0-or-later
"""One page of the ledger, composed once for every reader of it.

The NiceGUI page and ``GET /api/v1/ledger`` both ask :meth:`LedgerService.page`.
It counts and pages the recorded rows, clamps the page to the last one, heads the
first page with the upcoming planned rows, cuts the rows into week or month bands
and nets each band. The rules it applies are the ones ``TransactionService`` and
``PlannedTransactionService`` already hold (sign, net, band edges, the upcoming
window); this module only puts them together in one place.
"""

from __future__ import annotations

import builtins
import calendar
import datetime
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.core.weeks import DEFAULT_WEEK_START_MODE, WeekStartMode, week_bucket
from kaleta.exceptions import NotFoundError
from kaleta.models.account import Account
from kaleta.models.category import Category
from kaleta.models.transaction import Transaction, TransactionType
from kaleta.schemas.ledger import (
    CurrencyNet,
    LedgerCategory,
    LedgerGroup,
    LedgerMember,
    LedgerMembersResponse,
    LedgerPageResponse,
    LedgerPlanned,
    LedgerRow,
    LedgerSplitLine,
    LedgerTag,
)
from kaleta.schemas.ledger_preferences import LedgerGrouping
from kaleta.schemas.tag import DEFAULT_TAG_COLOR, DEFAULT_TAG_ICON
from kaleta.services.category_service import CategoryService
from kaleta.services.member_name_service import MemberNameService
from kaleta.services.planned_transaction_service import (
    PlannedOccurrence,
    PlannedTransactionService,
)
from kaleta.services.text_order import by_name
from kaleta.services.transaction_service import TransactionService

__all__ = ["LedgerFilters", "LedgerPage", "LedgerService"]


@dataclass(frozen=True, slots=True)
class LedgerFilters:
    """What the reader narrowed the ledger to. An empty list means "any"."""

    date_from: datetime.date | None = None
    date_to: datetime.date | None = None
    account_ids: builtins.list[int] = field(default_factory=builtins.list)
    category_ids: builtins.list[int] = field(default_factory=builtins.list)
    tx_types: builtins.list[TransactionType] = field(default_factory=builtins.list)
    tag_ids: builtins.list[int] = field(default_factory=builtins.list)
    user_ids: builtins.list[int] = field(default_factory=builtins.list)
    search: str | None = None

    def query(self) -> dict[str, Any]:
        """The keyword arguments ``TransactionService.list`` and ``count`` take."""
        return {
            "account_ids": self.account_ids or None,
            "category_ids": self.category_ids or None,
            "date_from": self.date_from,
            "date_to": self.date_to,
            "tx_types": self.tx_types or None,
            "tag_ids": self.tag_ids or None,
            "user_ids": self.user_ids or None,
        }

    @property
    def shows_upcoming(self) -> bool:
        """Planned rows carry no tags and nobody has added them yet, so these filters
        leave none of them."""
        return not self.tag_ids and not self.user_ids


@dataclass(slots=True)
class LedgerPage:
    """A page, as the API answers it and as the NiceGUI table draws it."""

    response: LedgerPageResponse
    #: The same rows in the order of ``response.rows``, shaped for the NiceGUI table
    #: (``TransactionService.build_table_row``), before its labels are translated.
    table_rows: builtins.list[dict[str, Any]]


class LedgerService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def page(
        self,
        filters: LedgerFilters,
        *,
        page: int = 1,
        page_size: int = 50,
        grouping: LedgerGrouping = "none",
        week_mode: WeekStartMode = DEFAULT_WEEK_START_MODE,
        upcoming_days: int = 0,
        today: datetime.date | None = None,
    ) -> LedgerPage:
        """One page of the ledger, 1-based, clamped to the last page there is."""
        today = today or datetime.date.today()
        transactions = TransactionService(self.session)
        query = filters.query()
        search = filters.search or None
        total = await transactions.count(**query, search=search)
        pages = max(1, -(-total // page_size))
        served = min(max(page, 1), pages)
        rows = await transactions.list(
            **query, search=search, limit=page_size, offset=(served - 1) * page_size
        )
        truncated = (
            await transactions.search_truncated(search, **query) if search is not None else False
        )
        upcoming = await self._upcoming(filters, served, upcoming_days, today)

        table_rows = TransactionService.merge_upcoming_rows(
            TransactionService.build_table_rows(rows, grouping, week_mode),
            PlannedTransactionService.build_upcoming_rows(upcoming, today),
            grouping,
            week_mode,
        )
        categories = await self._category_labels(rows, upcoming)
        currencies = await self._currencies(upcoming)
        by_tx_id = {tx.id: tx for tx in rows}
        by_key = {
            PlannedTransactionService.planned_row_key(occ.planned_id, occ.date): occ
            for occ in upcoming
        }
        ledger_rows = [
            self._transaction_row(by_tx_id[row["id"]], categories)
            if not row.get("is_planned")
            else self._planned_row(by_key[row["id"]], categories, currencies, today)
            for row in table_rows
        ]
        response = LedgerPageResponse(
            rows=ledger_rows,
            groups=self.groups(table_rows, ledger_rows, grouping, week_mode),
            grouping=grouping,
            total=total,
            page=served,
            page_size=page_size,
            pages=pages,
            upcoming_count=len(upcoming),
            search_truncated=truncated,
        )
        return LedgerPage(response=response, table_rows=table_rows)

    async def _upcoming(
        self, filters: LedgerFilters, page: int, days: int, today: datetime.date
    ) -> builtins.list[PlannedOccurrence]:
        """Upcoming planned rows: on the first page only, so they are promised once."""
        if page != 1 or not filters.shows_upcoming:
            return []
        window = PlannedTransactionService.upcoming_window(
            days, today=today, date_from=filters.date_from, date_to=filters.date_to
        )
        if window is None:
            return []
        return await PlannedTransactionService(self.session).upcoming_for_ledger(
            window[0],
            window[1],
            account_ids=filters.account_ids or None,
            category_ids=filters.category_ids or None,
            tx_types=filters.tx_types or None,
            search=filters.search or None,
        )

    async def _category_labels(
        self, rows: builtins.list[Transaction], upcoming: builtins.list[PlannedOccurrence]
    ) -> dict[int, LedgerCategory]:
        """Every category the page names, with its ``Parent → Child`` label, in one query."""
        wanted = {tx.category_id for tx in rows} | {occ.category_id for occ in upcoming}
        wanted |= {split.category_id for tx in rows for split in tx.splits}
        wanted.discard(None)
        if not wanted:
            return {}
        categories = builtins.list((await self.session.execute(select(Category))).scalars())
        labels = CategoryService.build_option_labels(categories)
        return {
            c.id: LedgerCategory(id=c.id, name=c.name, label=labels.get(c.id, c.name))
            for c in categories
            if c.id in wanted
        }

    async def _currencies(self, upcoming: builtins.list[PlannedOccurrence]) -> dict[int, str]:
        """The currency of each account a planned row names (a recorded row has its own)."""
        ids = {occ.account_id for occ in upcoming}
        if not ids:
            return {}
        result = await self.session.execute(
            select(Account.id, Account.currency).where(Account.id.in_(ids))
        )
        return {row.id: row.currency for row in result}

    @staticmethod
    def _transaction_row(tx: Transaction, categories: dict[int, LedgerCategory]) -> LedgerRow:
        split = bool(tx.is_split and tx.splits)
        return LedgerRow(
            id=tx.id,
            date=tx.date,
            amount=TransactionService.signed_amount(tx.amount, tx.type, tx.transfer_direction),
            currency=tx.account.currency,
            type=tx.type,
            transfer_direction=tx.transfer_direction,
            account_id=tx.account_id,
            account_name=tx.account.name,
            category=(
                categories.get(tx.category_id) if tx.category_id is not None and not split else None
            ),
            splits=[
                LedgerSplitLine(
                    amount=line.amount,
                    category=(
                        categories.get(line.category_id) if line.category_id is not None else None
                    ),
                    note=line.note,
                )
                for line in (tx.splits if split else [])
            ],
            payee_id=tx.payee_id,
            payee_name=tx.payee.name if tx.payee is not None else None,
            description=tx.description or "",
            notes=tx.notes or None,
            has_notes=bool(tx.notes),
            tags=[
                LedgerTag(
                    id=tag.id,
                    name=tag.name,
                    color=tag.color or DEFAULT_TAG_COLOR,
                    icon=tag.icon or DEFAULT_TAG_ICON,
                )
                for tag in by_name(tx.tags)
            ],
            user_id=tx.user_id,
            linked_transaction_id=tx.linked_transaction_id,
            is_internal_transfer=tx.is_internal_transfer,
            planned_transaction_id=tx.planned_transaction_id,
            investment_contribution=bool(tx.investment_contribution),
            counts_in_net=LedgerService.counts_in_net(tx.type),
            planned=None,
        )

    @staticmethod
    def _planned_row(
        occ: PlannedOccurrence,
        categories: dict[int, LedgerCategory],
        currencies: dict[int, str],
        today: datetime.date,
    ) -> LedgerRow:
        return LedgerRow(
            id=None,
            date=occ.date,
            amount=TransactionService.signed_amount(occ.amount, occ.type),
            currency=currencies.get(occ.account_id, ""),
            type=occ.type,
            transfer_direction=None,
            account_id=occ.account_id,
            account_name=occ.account_name,
            category=categories.get(occ.category_id) if occ.category_id is not None else None,
            splits=[],
            payee_id=None,
            payee_name=None,
            description=occ.name,
            notes=None,
            has_notes=False,
            tags=[],
            user_id=None,
            linked_transaction_id=None,
            is_internal_transfer=False,
            planned_transaction_id=occ.planned_id,
            investment_contribution=False,
            counts_in_net=False,
            planned=LedgerPlanned(
                key=PlannedTransactionService.planned_row_key(occ.planned_id, occ.date),
                plan_id=occ.planned_id,
                plan_name=occ.name,
                days_ahead=(occ.date - today).days,
            ),
        )

    @staticmethod
    def counts_in_net(tx_type: TransactionType, *, planned: bool = False) -> bool:
        """Whether a row is part of a net, as ``TransactionService.net_of_rows`` sums it."""
        return tx_type != TransactionType.TRANSFER and not planned

    @staticmethod
    def nets(rows: Iterable[tuple[str, Decimal]]) -> builtins.list[CurrencyNet]:
        """One net per currency of ``(currency, signed amount)`` pairs, by currency code.

        Amounts of two currencies are never added up: there is no rate a net could
        honestly use, so a band or a selection with PLN and EUR rows has two nets.
        """
        totals: dict[str, Decimal] = {}
        for currency, amount in rows:
            totals[currency] = totals.get(currency, Decimal("0")) + amount
        return [CurrencyNet(currency=code, net=totals[code]) for code in sorted(totals)]

    @staticmethod
    def groups(
        table_rows: builtins.list[dict[str, Any]],
        ledger_rows: builtins.list[LedgerRow],
        grouping: LedgerGrouping,
        week_mode: WeekStartMode = DEFAULT_WEEK_START_MODE,
    ) -> builtins.list[LedgerGroup]:
        """The bands over the page, where ``TransactionService`` marked a group's start.

        ``ledger_rows`` are the same rows in the same order. A band's nets are those of
        its rows that count in a net (``counts_in_net``: no transfer, no planned row),
        one per currency; a band with none of them has none.
        """
        if grouping == "none":
            return []
        starts = [i for i, row in enumerate(table_rows) if row.get("sep_label")]
        bands: builtins.list[LedgerGroup] = []
        for n, first in enumerate(starts):
            end = starts[n + 1] if n + 1 < len(starts) else len(table_rows)
            members = table_rows[first:end]
            day = datetime.date.fromisoformat(str(members[0]["date"]))
            if grouping == "week":
                bucket = week_bucket(day, week_mode)
                key, start, last, index = (
                    bucket.start.isoformat(),
                    bucket.start,
                    bucket.end,
                    bucket.index,
                )
            else:
                start = day.replace(day=1)
                last = day.replace(day=calendar.monthrange(day.year, day.month)[1])
                key, index = f"{day.year:04d}-{day.month:02d}", None
            bands.append(
                LedgerGroup(
                    key=key,
                    start=start,
                    end=last,
                    index=index,
                    first_row=first,
                    row_count=end - first,
                    nets=LedgerService.nets(
                        (row.currency, row.amount)
                        for row in ledger_rows[first:end]
                        if row.counts_in_net
                    ),
                )
            )
        return bands

    async def net_of(self, ids: builtins.list[int]) -> tuple[int, builtins.list[CurrencyNet]]:
        """How many rows ``ids`` names, and what they did to the money: one net per
        currency, transfers left out.

        All the ids must be rows of this family; one that is not refuses the whole sum,
        so a total never describes a selection other than the one asked about.
        """
        wanted = set(ids)
        result = await self.session.execute(
            select(
                Transaction.id,
                Transaction.amount,
                Transaction.type,
                Transaction.transfer_direction,
                Account.currency,
            )
            .join(Account, Account.id == Transaction.account_id)
            .where(Transaction.id.in_(wanted))
        )
        found = result.all()
        missing = sorted(wanted - {row.id for row in found})
        if missing:
            raise NotFoundError(
                f"Transaction {missing[0]} not found.",
                message_key="errors.transaction.not_found_id",
                params={"transaction_id": missing[0]},
            )
        nets = LedgerService.nets(
            (
                row.currency,
                TransactionService.signed_amount(row.amount, row.type, row.transfer_direction),
            )
            for row in found
            if LedgerService.counts_in_net(row.type)
        )
        return len(found), nets

    async def members(self) -> LedgerMembersResponse:
        """The names "Added by" shows, and whether there is more than one person."""
        names = await MemberNameService(self.session).names()
        return LedgerMembersResponse(
            members=[LedgerMember(id=user_id, name=name) for user_id, name in names.items()],
            is_household=MemberNameService.is_household(names),
        )
