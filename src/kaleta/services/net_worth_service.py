# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import calendar
import datetime
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import extract, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from kaleta.models.account import Account, AccountType
from kaleta.models.asset import Asset
from kaleta.models.holding import Holding
from kaleta.models.transaction import Transaction
from kaleta.services.account_service import AccountService, signed_ledger_amount
from kaleta.services.currency_rate_service import CurrencyRateService
from kaleta.services.investment_service import HoldingPosition, InvestmentService
from kaleta.services.text_order import by_name

# Account-type → asset/liability bucket. See plan net-worth-layout-refresh.
_LIABILITY_TYPES: frozenset[AccountType] = frozenset({AccountType.CREDIT})


def counts_as_asset(account_type: AccountType, balance: Decimal) -> bool:
    """Which side of the balance sheet an account is on while it holds ``balance``.

    The kind decides, with one exception: an overpaid liability-kind account
    owes nothing and is money held. As a negative liability it would break the
    stacked chart, which draws negative values on a stack of their own.
    """
    return account_type not in _LIABILITY_TYPES or balance > 0


@dataclass
class AccountSnapshot:
    id: int
    name: str
    type: AccountType
    institution_name: str | None
    balance: Decimal
    currency: str = "PLN"
    # balance converted to default currency using historical rates from DB
    balance_in_default: Decimal = field(default=Decimal("0"))
    rate_known: bool = True  # False when no rate was found in DB (fell back to 1:1)

    @property
    def is_asset(self) -> bool:
        """Checking/savings/cash → asset; credit → liability, unless it is overpaid.

        Overdrawn asset-kind accounts (e.g. checking with negative balance) still
        count as assets — the negative value is reflected in the Assets total.
        """
        return counts_as_asset(self.type, self.balance_in_default)

    @property
    def asset_value(self) -> Decimal:
        return self.balance_in_default if self.is_asset else Decimal("0")

    @property
    def liability_value(self) -> Decimal:
        """Liabilities are displayed as positive numbers (the amount owed)."""
        return -self.balance_in_default if not self.is_asset else Decimal("0")

    @property
    def shown_amount(self) -> Decimal:
        """The figure the account's row shows, in its own currency.

        The balance on the asset side; on the liability side the amount owed,
        positive, so that the rows add up to the side's total as written.
        """
        return self.balance if self.is_asset else -self.balance

    @property
    def shown_in_default(self) -> Decimal:
        """``shown_amount`` in the default currency: what the side's total adds."""
        return self.balance_in_default if self.is_asset else -self.balance_in_default


@dataclass
class MonthlyNetWorth:
    year: int
    month: int
    net_worth: Decimal
    total_assets: Decimal = Decimal("0")
    total_liabilities: Decimal = Decimal("0")

    @property
    def label(self) -> str:
        return datetime.date(self.year, self.month, 1).strftime("%b %Y")


@dataclass
class PhysicalAssetSnapshot:
    id: int
    name: str
    type: str
    value: Decimal
    description: str


@dataclass
class InvestmentSnapshot:
    """One holding as net worth counts it: its value today, in its own currency and ours."""

    id: int
    name: str
    symbol: str | None
    kind: str
    currency: str
    value: Decimal
    cost_basis: Decimal
    value_in_default: Decimal = field(default=Decimal("0"))
    rate_known: bool = True

    @property
    def gain(self) -> Decimal:
        return self.value - self.cost_basis


@dataclass(frozen=True, slots=True)
class BalanceSheetSplit:
    """The three segments of the proportional bar, as percentages of the whole.

    The whole is everything on the balance sheet — what the accounts hold,
    what the physical assets and the investments are worth, and what is
    owed — not net worth.
    The bar is about the *shape* of the sheet, and a net figure has no shape:
    the same 10 000 can be 10 000 owned or 200 000 owned against 190 000 owed.
    """

    accounts: float
    physical: float
    liabilities: float
    #: Zero when there are no holdings, and then the bar is the three-part one.
    investments: float = 0.0


@dataclass
class NetWorthSummary:
    accounts: list[AccountSnapshot]
    physical_assets: list[PhysicalAssetSnapshot]
    history: list[MonthlyNetWorth]
    prev_month_net_worth: Decimal | None
    default_currency: str = "PLN"
    #: Holdings not archived (ADR-40), valued today.
    investments: list[InvestmentSnapshot] = field(default_factory=list)

    @property
    def total_physical_assets(self) -> Decimal:
        return sum((a.value for a in self.physical_assets), Decimal("0"))

    @property
    def total_investments(self) -> Decimal:
        return sum((i.value_in_default for i in self.investments), Decimal("0"))

    @property
    def account_assets(self) -> Decimal:
        """What the accounts hold, without the flat and the car.

        The balance-sheet bar shows the two separately, and subtracting one
        total from another in the view is how they drift apart.
        """
        return sum((a.asset_value for a in self.accounts), Decimal("0"))

    @property
    def total_assets(self) -> Decimal:
        return self.account_assets + self.total_physical_assets + self.total_investments

    @property
    def total_liabilities(self) -> Decimal:
        return sum((a.liability_value for a in self.accounts), Decimal("0"))

    @property
    def net_worth(self) -> Decimal:
        return self.total_assets - self.total_liabilities

    @property
    def monthly_change(self) -> Decimal | None:
        if self.prev_month_net_worth is None:
            return None
        return self.net_worth - self.prev_month_net_worth

    @property
    def delta_30d(self) -> Decimal | None:
        """Net worth change vs ~30 days ago (approximated as one history step back).

        Returns None when history has fewer than 2 entries.
        """
        if len(self.history) < 2:
            return None
        return self.net_worth - self.history[-2].net_worth

    @property
    def delta_ytd(self) -> Decimal | None:
        """Net worth change since the start of the current year.

        Uses the first history entry in the current year as the baseline. Returns
        None when no entry from the current year exists (besides the current month).
        """
        today = datetime.date.today()
        # Find the earliest entry in the current year.
        for entry in self.history:
            if entry.year == today.year:
                if entry.year == today.year and entry.month == today.month:
                    # Only the current month's entry exists in-year — no baseline.
                    return None
                return self.net_worth - entry.net_worth
        return None

    @property
    def asset_accounts(self) -> list[AccountSnapshot]:
        """The accounts on the asset side, largest first in the default currency."""
        return self._largest_first([a for a in self.accounts if a.is_asset])

    @property
    def liability_accounts(self) -> list[AccountSnapshot]:
        """The accounts on the liability side, largest debt first."""
        return self._largest_first([a for a in self.accounts if not a.is_asset])

    @staticmethod
    def _largest_first(accounts: list[AccountSnapshot]) -> list[AccountSnapshot]:
        # Stable: accounts of one size keep the order of their names.
        return sorted(accounts, key=lambda a: abs(a.balance_in_default), reverse=True)

    @property
    def unrated_names(self) -> list[str]:
        """Accounts and holdings counted 1:1, because no rate was known for them."""
        return [
            a.name
            for a in self.accounts
            if not a.rate_known and a.currency != self.default_currency
        ] + [
            i.name
            for i in self.investments
            if not i.rate_known and i.currency != self.default_currency
        ]

    @property
    def has_unknown_rates(self) -> bool:
        """True if any foreign-currency account or holding has no known exchange rate."""
        return any(
            not a.rate_known and a.currency != self.default_currency for a in self.accounts
        ) or any(not i.rate_known and i.currency != self.default_currency for i in self.investments)


def balance_sheet_split(summary: NetWorthSummary) -> BalanceSheetSplit | None:
    """The bar's proportions, or ``None`` when there is no bar to draw.

    A sheet with nothing on either side has no proportions — every segment
    would be 0/0 — so the caller gets nothing to draw rather than three
    zeroes to guard against.

    A side that is below zero (overdrawn current accounts, which the model
    still counts as asset-kind) is taken as nothing held rather than as a
    negative width: a bar cannot point backwards, and letting the negative
    into the total would push the other two segments past 100% of it.
    """
    parts = [
        max(value, Decimal("0"))
        for value in (
            summary.account_assets,
            summary.total_physical_assets,
            summary.total_liabilities,
            summary.total_investments,
        )
    ]
    total = sum(parts, Decimal("0"))
    if total <= 0:
        return None
    accounts, physical, liabilities, investments = parts
    return BalanceSheetSplit(
        accounts=float(accounts / total * 100),
        physical=float(physical / total * 100),
        liabilities=float(liabilities / total * 100),
        investments=float(investments / total * 100),
    )


class NetWorthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self._rate_svc = CurrencyRateService(session)

    async def get_summary(
        self,
        history_months: int = 13,
        default_currency: str = "PLN",
    ) -> NetWorthSummary:
        today = datetime.date.today()
        accounts_raw = await self._load_accounts_raw()
        current = await AccountService(self.session).balances()
        physical_assets = await self._load_physical_assets()
        holdings = await InvestmentService(self.session).list(include_archived=False)

        # Determine which foreign currencies we need rates for
        foreign_currencies = {
            c
            for c in [*(a.currency for a in accounts_raw), *(h.currency for h in holdings)]
            if c != default_currency
        }

        # Load full rate history for batch lookups
        rate_history = await self._rate_svc.load_rates_for_currencies(
            foreign_currencies, default_currency
        )

        # Build current account snapshots using today's rate
        accounts = self._apply_rates(accounts_raw, current, rate_history, today, default_currency)
        investments = self._value_holdings(holdings, rate_history, today, default_currency)

        history = await self._monthly_history(
            accounts_raw,
            current,
            rate_history,
            physical_assets,
            history_months,
            default_currency,
            holdings,
        )

        prev = history[-2].net_worth if len(history) >= 2 else None
        return NetWorthSummary(
            accounts=accounts,
            physical_assets=physical_assets,
            history=history,
            prev_month_net_worth=prev,
            default_currency=default_currency,
            investments=investments,
        )

    @staticmethod
    def _value_holdings(
        holdings: list[Holding],
        rate_history: dict[str, list[tuple[datetime.date, Decimal]]],
        on_date: datetime.date,
        default_currency: str,
    ) -> list[InvestmentSnapshot]:
        snapshots = []
        for h in holdings:
            position = HoldingPosition.on(on_date, h.purchases, h.valuations)
            rate, known = _rate_for(h.currency, rate_history, on_date, default_currency)
            snapshots.append(
                InvestmentSnapshot(
                    id=h.id,
                    name=h.name,
                    symbol=h.symbol,
                    kind=h.kind.value,
                    currency=h.currency,
                    value=position.value,
                    cost_basis=position.cost_basis,
                    value_in_default=position.value * rate,
                    rate_known=known,
                )
            )
        return snapshots

    def _apply_rates(
        self,
        accounts_raw: list[Account],
        current: dict[int, Decimal],
        rate_history: dict[str, list[tuple[datetime.date, Decimal]]],
        on_date: datetime.date,
        default_currency: str,
    ) -> list[AccountSnapshot]:
        snapshots = []
        for a in accounts_raw:
            rate: Decimal | None
            if a.currency == default_currency:
                rate = Decimal("1")
                known = True
            else:
                rate = _nearest_rate(rate_history.get(a.currency, []), on_date)
                known = rate is not None
                if rate is None:
                    rate = Decimal("1")  # fallback
            snapshots.append(
                AccountSnapshot(
                    id=a.id,
                    name=a.name,
                    type=a.type,
                    institution_name=a.institution.name if a.institution else None,
                    balance=current[a.id],
                    currency=a.currency,
                    balance_in_default=current[a.id] * rate,
                    rate_known=known,
                )
            )
        return snapshots

    async def _load_physical_assets(self) -> list[PhysicalAssetSnapshot]:
        result = await self.session.execute(select(Asset))
        return [
            PhysicalAssetSnapshot(
                id=a.id,
                name=a.name,
                type=a.type.value,
                value=a.value,
                description=a.description,
            )
            for a in by_name(result.scalars().all())
        ]

    async def _load_accounts_raw(self) -> list[Account]:
        result = await self.session.execute(
            select(Account).options(selectinload(Account.institution))
        )
        return by_name(result.scalars().all())

    async def _monthly_history(
        self,
        accounts_raw: list[Account],
        current: dict[int, Decimal],
        rate_history: dict[str, list[tuple[datetime.date, Decimal]]],
        physical_assets: list[PhysicalAssetSnapshot],
        months: int,
        default_currency: str,
        holdings: list[Holding] | None = None,
    ) -> list[MonthlyNetWorth]:
        """Walk each account backwards month-by-month, classifying it at each month's end.

        Gives us a per-month split of total_assets vs total_liabilities so the
        trend chart can stack them. Physical assets are treated as constant
        (we don't track their historical value for now). Holdings are priced
        at each month's end from their purchases and valuations up to that day
        (ADR-40), so a holding enters the line in the month it was bought.
        """
        today = datetime.date.today()
        physical_total = sum((a.value for a in physical_assets), Decimal("0"))

        # Per-account running balance in default currency — starts at current balance.
        balances: dict[int, Decimal] = {}
        kinds: dict[int, AccountType] = {}
        for a in accounts_raw:
            if a.currency == default_currency:
                rate = Decimal("1")
            else:
                rate = _nearest_rate(rate_history.get(a.currency, []), today) or Decimal("1")
            balances[a.id] = current[a.id] * rate
            kinds[a.id] = a.type

        # Per-account monthly signed delta, using the same signed figure the
        # current balance is built from (``signed_ledger_amount``): income
        # adds, expense subtracts, and each transfer leg moves the account by
        # its ``transfer_direction``. Rolling this back therefore inverts
        # exactly what ``AccountService.balances`` added forward, so every
        # historical month is consistent with the current balance. A transfer
        # between two of the user's own accounts still nets to zero across
        # accounts — the outgoing and incoming legs cancel — but each account's
        # own history is now accurate rather than carrying a lone leg forever.
        result = await self.session.execute(
            select(
                Transaction.account_id,
                extract("year", Transaction.date).label("year"),
                extract("month", Transaction.date).label("month"),
                func.sum(signed_ledger_amount()).label("delta"),
            ).group_by(Transaction.account_id, "year", "month")
        )

        per_account_delta: dict[tuple[int, int, int], Decimal] = {}
        for row in result:
            key = (row.account_id, int(row.year), int(row.month))
            per_account_delta[key] = Decimal(str(row.delta))

        snapshots: list[MonthlyNetWorth] = []
        for i in range(months):
            total = today.year * 12 + today.month - 1 - i
            y, m = total // 12, total % 12 + 1

            month_end = min(datetime.date(y, m, calendar.monthrange(y, m)[1]), today)
            assets_total = physical_total + sum(
                (
                    HoldingPosition.on(month_end, h.purchases, h.valuations).value
                    * _rate_for(h.currency, rate_history, today, default_currency)[0]
                    for h in holdings or []
                ),
                Decimal("0"),
            )
            liabilities_total = Decimal("0")
            for acc_id, bal in balances.items():
                if counts_as_asset(kinds[acc_id], bal):
                    assets_total += bal
                else:
                    liabilities_total += -bal  # liabilities display as positive

            net = assets_total - liabilities_total
            snapshots.insert(
                0,
                MonthlyNetWorth(
                    year=y,
                    month=m,
                    net_worth=net,
                    total_assets=assets_total,
                    total_liabilities=liabilities_total,
                ),
            )

            # Roll each account back by subtracting its delta for this month.
            for acc_id in balances:
                delta = per_account_delta.get((acc_id, y, m), Decimal("0"))
                balances[acc_id] -= delta

        return snapshots


def _rate_for(
    currency: str,
    rate_history: dict[str, list[tuple[datetime.date, Decimal]]],
    on_date: datetime.date,
    default_currency: str,
) -> tuple[Decimal, bool]:
    """The rate into the default currency, and whether it was known (1:1 when not)."""
    if currency == default_currency:
        return Decimal("1"), True
    rate = _nearest_rate(rate_history.get(currency, []), on_date)
    if rate is None:
        return Decimal("1"), False
    return rate, True


def _nearest_rate(
    entries: list[tuple[datetime.date, Decimal]],
    on_date: datetime.date,
) -> Decimal | None:
    """
    Binary-search sorted list of (date, rate) pairs for the most recent entry
    on or before `on_date`. Returns None if no entry qualifies.
    """
    if not entries:
        return None
    lo, hi = 0, len(entries) - 1
    best: Decimal | None = None
    while lo <= hi:
        mid = (lo + hi) // 2
        d, r = entries[mid]
        if d <= on_date:
            best = r
            lo = mid + 1
        else:
            hi = mid - 1
    return best
