# SPDX-License-Identifier: AGPL-3.0-or-later
"""Housekeeping detector + merge flows for duplicate rows.

Three detectors find near-duplicates the user may want to merge:
    * duplicate_transactions — same account, type and amount, a day apart at most,
                              similar descriptions
    * similar_payees        — normalised-name collisions, shared core name (legal
                              form, store numbers and city stripped) or a
                              whole-token prefix of it, then Levenshtein
                              (≤ 2 for short names, ≤ 3 for long ones)
    * redundant_categories  — categories of one type whose names collide

Merge methods reassign every foreign-key reference to the "keeper" row and
delete the rest. Operations are committed atomically.
"""

from __future__ import annotations

import asyncio
import builtins
import datetime
import re
import unicodedata
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.models.account import Account
from kaleta.models.budget import Budget
from kaleta.models.category import Category
from kaleta.models.payee import Payee
from kaleta.models.payee_merge import DismissedPayeeMerge
from kaleta.models.transaction import Transaction, TransactionSplit
from kaleta.services.category_service import CategoryService
from kaleta.services.duplicate_merge import (
    DUPLICATE_TX_DATE_WINDOW,
    CategoryMerge,
    Links,
    TransactionMerge,
    loan_and_holding_links,
    own_links,
    same_things,
)
from kaleta.services.payee_service import PayeeService
from kaleta.services.text_order import by_name
from kaleta.services.transaction_service import TransactionService

# ── Tunables ──────────────────────────────────────────────────────────────────

# Scan window for duplicate-transaction detection. Older duplicates are
# unlikely to be actionable. The member's own window is in Settings → Features.
DUPLICATE_TX_SCAN_DAYS = 365
DUPLICATE_TX_SCAN_DAYS_MAX = 1825
#: At most this many candidates are compared, the newest. A merge makes room for more.
DUPLICATE_TX_MAX_ROWS = 20_000
#: More look-alikes than this become a second group.
DUPLICATE_TX_MAX_GROUP = 100
PAYEE_LEVENSHTEIN_SHORT_NAME_MAX = 10
PAYEE_LEVENSHTEIN_SHORT_THRESHOLD = 2
PAYEE_LEVENSHTEIN_LONG_THRESHOLD = 3
# The member's own limit on the distance (Settings → Features) and its default.
PAYEE_MAX_DISTANCE_MIN = 1
PAYEE_MAX_DISTANCE_MAX = 5
DEFAULT_PAYEE_MAX_DISTANCE = 2
# A core name shorter than this is too generic to group on ("ab", "sa").
PAYEE_CORE_MIN_LENGTH = 3
# A core may absorb longer names it is a whole-token prefix of ("lidl" takes
# "lidl sklep") only from this length on — below it prefixes are noise.
PAYEE_CORE_PREFIX_MIN_LENGTH = 4

# Legal-form suffixes, as normalised token runs ("SP. Z O.O." → sp z o o).
# Longest first, so "sp z o o" is stripped before a bare "sp" could be.
_LEGAL_FORM_RUNS: tuple[tuple[str, ...], ...] = tuple(
    sorted(
        (
            ("spolka", "z", "ograniczona", "odpowiedzialnoscia"),
            ("spolka", "akcyjna"),
            ("spolka", "komandytowa"),
            ("spolka", "jawna"),
            ("spolka", "cywilna"),
            ("sp", "z", "o", "o"),
            ("sp", "z", "oo"),
            ("sp", "zoo"),
            ("sp", "k"),
            ("sp", "j"),
            ("sp", "p"),
            ("s", "a"),
            ("s", "c"),
            ("spzoo",),
            ("gmbh",),
            ("ltd",),
            ("llc",),
            ("inc",),
            ("plc",),
            ("bv",),
        ),
        key=len,
        reverse=True,
    )
)
# Location noise bank exports append to a merchant: the country and the
# largest Polish cities, in both spellings a bank tends to write them.
_LOCATION_TOKENS: frozenset[str] = frozenset(
    {
        "pl",
        "pol",
        "polska",
        "poland",
        "warszawa",
        "warsaw",
        "krakow",
        "lodz",
        "wroclaw",
        "poznan",
        "gdansk",
        "szczecin",
        "bydgoszcz",
        "lublin",
        "bialystok",
        "katowice",
        "gdynia",
        "czestochowa",
        "radom",
        "torun",
        "sosnowiec",
        "kielce",
        "rzeszow",
        "gliwice",
        "zabrze",
        "olsztyn",
        "opole",
        "sopot",
    }
)


# Words that say how a payment was made, or are in every line of a bank, and nothing
# about whom it went to. Two descriptions that share only these are two payments.
_PAYMENT_WORDS: frozenset[str] = _LOCATION_TOKENS | frozenset(
    [
        "zakup",
        "zakupy",
        "zakupu",
        "karta",
        "karte",
        "karty",
        "karcie",
        "platnosc",
        "platnosci",
        "transakcja",
        "transakcje",
        "transakcji",
        "przelew",
        "przelewu",
        "przelewem",
        "przychodzacy",
        "wychodzacy",
        "wlasny",
        "wewnetrzny",
        "zewnetrzny",
        "krajowy",
        "zagraniczny",
        "ekspresowy",
        "zlecenie",
        "stale",
        "polecenie",
        "zaplata",
        "wplata",
        "wyplata",
        "gotowka",
        "gotowki",
        "bankomat",
        "oplata",
        "prowizja",
        "zwrot",
        "blik",
        "telefon",
        "internet",
        "internetowa",
        "internetowy",
        "online",
        "sklep",
        "terminal",
        "debetowa",
        "kredytowa",
        "zblizeniowa",
        "visa",
        "mastercard",
        "maestro",
        "tytul",
        "tytulem",
        "data",
        "dnia",
        "numer",
        "rachunek",
        "rachunku",
        "konto",
        "konta",
        "kwota",
        "odbiorca",
        "nadawca",
        "faktura",
        "faktury",
        "payment",
        "purchase",
        "transaction",
        "transfer",
        "card",
        "debit",
        "credit",
        "invoice",
        "store",
        "shop",
        "withdrawal",
        "deposit",
        "incoming",
        "outgoing",
        "account",
        "number",
        "date",
    ]
)


# ── Group shapes ─────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class TxGroupItem:
    id: int
    date: datetime.date
    #: Money in is positive, money out negative.
    amount: Decimal
    description: str
    payee_id: int | None
    category_id: int | None
    is_split: bool


@dataclass(frozen=True)
class TxGroup:
    """Entries of one payment, the oldest first."""

    account_id: int
    items: tuple[TxGroupItem, ...]

    @property
    def keeper_id(self) -> int:
        """Whom a merge should keep: the oldest entry, the lowest id on a tie."""
        return self.items[0].id

    @property
    def balance_change(self) -> Decimal:
        """How much the account's balance moves when only one entry is left."""
        return self.balance_changes[-1]

    @property
    def balance_changes(self) -> list[Decimal]:
        """How much it moves when one entry is deleted, when two are, and so on."""
        return [-self.items[0].amount * count for count in range(1, len(self.items))]


@dataclass(frozen=True)
class TxNames:
    """The names that the listed duplicates need, by id."""

    accounts: dict[int, tuple[str, str]]
    payees: dict[int, str]
    categories: dict[int, str]
    #: The category labels of a split's lines, by transaction.
    splits: dict[int, builtins.list[str]]


@dataclass(frozen=True)
class PayeeGroupItem:
    id: int
    name: str
    transaction_count: int


@dataclass(frozen=True)
class PayeeGroup:
    items: tuple[PayeeGroupItem, ...]

    @property
    def keeper_id(self) -> int:
        """Whom a merge should keep: most transactions, the lowest id on a tie."""
        return max(self.items, key=lambda item: (item.transaction_count, -item.id)).id


@dataclass(frozen=True)
class CategoryGroupItem:
    id: int
    name: str
    #: The name with the parent's before it, as every category picker shows it.
    label: str
    transaction_count: int


@dataclass(frozen=True)
class CategoryGroup:
    items: tuple[CategoryGroupItem, ...]
    #: Whom a merge should keep: most transactions, the lowest id on a tie, and
    #: only one that a merge accepts, when there is one.
    keeper_id: int
    #: Months in which more than one of them has a budget; a merge leaves one.
    shared_budget_months: int = 0


# ── Service ──────────────────────────────────────────────────────────────────


class DedupeService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── Duplicate transactions ────────────────────────────────────────────

    async def duplicate_transactions(
        self,
        *,
        today: datetime.date | None = None,
        window_days: int | None = None,
    ) -> builtins.list[TxGroup]:
        """Payments that are in one account twice within a day, newest first.

        The same amount in the same direction, with descriptions that look alike.
        Scans the last ``window_days`` days, or ``DUPLICATE_TX_SCAN_DAYS``: older
        duplicates are rarely worth merging. The two sides of a transfer are left out,
        and so are rows that paid different things (two gifts, two loans).
        """
        ref = today or datetime.date.today()
        window_start = ref - datetime.timedelta(days=duplicate_window_days(window_days))
        # The database finds the rows with a twin next to them; only the
        # descriptions of those have to be decrypted and compared.
        same_payment: dict[str, Any] = {
            "partition_by": (
                Transaction.account_id,
                Transaction.type,
                Transaction.transfer_direction,
                Transaction.amount,
            ),
            "order_by": (Transaction.date, Transaction.id),
        }
        near = (
            select(
                Transaction.id,
                Transaction.date,
                func.lag(Transaction.date).over(**same_payment).label("before"),
                func.lead(Transaction.date).over(**same_payment).label("after"),
            )
            .where(
                Transaction.is_internal_transfer.is_(False),
                Transaction.date >= window_start,
            )
            .subquery()
        )
        days = DUPLICATE_TX_DATE_WINDOW.days
        result = await self.session.execute(
            select(
                Transaction.id,
                Transaction.date,
                Transaction.amount,
                Transaction.description,
                Transaction.account_id,
                Transaction.type,
                Transaction.transfer_direction,
                Transaction.payee_id,
                Transaction.category_id,
                Transaction.is_split,
                Transaction.irregular_item_id,
                Transaction.gift_id,
                Transaction.planned_transaction_id,
                Transaction.planned_occurrence_date,
                Transaction.linked_transaction_id,
            )
            .join(near, near.c.id == Transaction.id)
            .where(
                (near.c.date - near.c.before <= days) | (near.c.after - near.c.date <= days),
            )
            .order_by(Transaction.date.desc(), Transaction.id.desc())
            .limit(DUPLICATE_TX_MAX_ROWS)
        )
        elsewhere = await loan_and_holding_links(self.session)
        links: dict[int, Links] = {}
        buckets: dict[tuple[int, *tuple[object, ...]], list[TxGroupItem]] = defaultdict(list)
        for r in result.all():
            links[r.id] = {**own_links(r), **elsewhere.get(r.id, {})}
            buckets[(r.account_id, r.type, r.transfer_direction, r.amount)].append(
                TxGroupItem(
                    id=r.id,
                    date=r.date,
                    amount=TransactionService.signed_amount(r.amount, r.type, r.transfer_direction),
                    description=r.description or "",
                    payee_id=r.payee_id,
                    category_id=r.category_id,
                    is_split=r.is_split,
                )
            )
        # In a thread: the server answers others meanwhile.
        return await asyncio.to_thread(
            _duplicate_groups, [(key[0], rows) for key, rows in buckets.items()], links
        )

    async def names_of(self, groups: builtins.list[TxGroup]) -> TxNames:
        """What to call the accounts, payees and categories of these groups."""
        items = [item for group in groups for item in group.items]
        account_ids = {group.account_id for group in groups}
        payee_ids = {item.payee_id for item in items if item.payee_id is not None}
        accounts = await self.session.execute(
            select(Account.id, Account.name, Account.currency).where(Account.id.in_(account_ids))
        )
        payees = await self.session.execute(
            select(Payee.id, Payee.name).where(Payee.id.in_(payee_ids))
        )
        categories = await self.session.execute(select(Category))
        labels = CategoryService.build_option_labels(builtins.list(categories.scalars()))
        lines = await self.session.execute(
            select(TransactionSplit.transaction_id, TransactionSplit.category_id)
            .where(TransactionSplit.transaction_id.in_([i.id for i in items if i.is_split]))
            .order_by(TransactionSplit.id)
        )
        splits: dict[int, builtins.list[str]] = defaultdict(list)
        for transaction_id, category_id in lines.all():
            if category_id in labels and labels[category_id] not in splits[transaction_id]:
                splits[transaction_id].append(labels[category_id])
        return TxNames(
            accounts={row.id: (row.name, row.currency) for row in accounts.all()},
            payees={row.id: row.name for row in payees.all()},
            categories=labels,
            splits=splits,
        )

    async def merge_transactions(self, *, keeper_id: int, other_ids: builtins.list[int]) -> int:
        """Delete the duplicates of one payment: see :class:`TransactionMerge`."""
        return await TransactionMerge(self.session).run(keeper_id, other_ids)

    # ── Similar payees ────────────────────────────────────────────────────

    async def similar_payees(
        self,
        *,
        payee_max_distance: int | None = None,
    ) -> builtins.list[PayeeGroup]:
        """Find payees whose names collide on normalisation or close Levenshtein.

        Two payees the user has marked as not the same never share a group.
        """
        apart_result = await self.session.execute(
            select(DismissedPayeeMerge.first_payee_id, DismissedPayeeMerge.second_payee_id)
        )
        apart = {frozenset(pair) for pair in apart_result.all()}
        # Counts per payee_id for display + keeper-suggestion.
        count_result = await self.session.execute(
            select(Transaction.payee_id, func.count(Transaction.id)).group_by(Transaction.payee_id)
        )
        counts: dict[int, int] = {pid: cnt for pid, cnt in count_result.all() if pid is not None}

        payees_result = await self.session.execute(select(Payee))
        payees = by_name(payees_result.scalars().all())
        if len(payees) < 2:
            return []

        # Pass 1: group by normalised key.
        norm_buckets: dict[str, list[Payee]] = defaultdict(list)
        for p in payees:
            key = normalise_name(p.name)
            if key:
                norm_buckets[key].append(p)

        used: set[int] = set()
        groups: list[PayeeGroup] = []
        for bucket in norm_buckets.values():
            for group in _kept_apart(bucket, apart):
                groups.append(_make_payee_group(group, counts))
                used.update(p.id for p in group)

        # Pass 2: shared core name, or one core a whole-token prefix of another.
        # "LIDL SP. Z O.O." and "Lidl 1234 Warszawa" both reduce to "lidl" —
        # an edit distance can never see that, the lengths differ too much.
        cores = [(p, _core_tokens(p.name)) for p in payees if p.id not in used]
        cores = [(p, c) for p, c in cores if len(" ".join(c)) >= PAYEE_CORE_MIN_LENGTH]
        # Shortest core first, so it gathers the longer names it prefixes.
        cores.sort(key=lambda pc: (len(pc[1]), pc[0].name))
        for i, (a, core_a) in enumerate(cores):
            if a.id in used:
                continue
            prefix_ok = len(" ".join(core_a)) >= PAYEE_CORE_PREFIX_MIN_LENGTH
            cluster = [a]
            for b, core_b in cores[i + 1 :]:
                if b.id in used:
                    continue
                if core_b == core_a or (prefix_ok and core_b[: len(core_a)] == core_a):
                    cluster.append(b)
            for group in _kept_apart(cluster, apart):
                groups.append(_make_payee_group(group, counts))
                used.update(p.id for p in group)

        # Pass 3: Levenshtein pairs among the remainder. Pre-normalise once
        # and skip the inner normalise calls — avoids O(n²) diacritics work.
        remaining = [p for p in payees if p.id not in used]
        by_id = {p.id: p for p in remaining}
        names = [(p.id, normalise_name(p.name)) for p in remaining]
        # Every pair is compared, so in a thread: the server answers others meanwhile.
        clusters = await asyncio.to_thread(_close_names, names, payee_max_distance)
        for ids in clusters:
            kept = _kept_apart([by_id[i] for i in ids], apart)
            groups.extend(_make_payee_group(group, counts) for group in kept)
        return groups

    async def merge_payees(
        self,
        *,
        keeper_id: int,
        other_ids: builtins.list[int],
        new_name: str | None = None,
    ) -> int:
        """:meth:`PayeeService.merge` for a group that includes the keeper."""
        victims = [oid for oid in other_ids if oid != keeper_id]
        return await PayeeService(self.session).merge(keeper_id, victims, new_name=new_name)

    # ── Redundant categories ──────────────────────────────────────────────

    async def redundant_categories(self) -> builtins.list[CategoryGroup]:
        """Categories of one type whose normalised names collide with another category."""
        count_result = await self.session.execute(
            select(Transaction.category_id, func.count(Transaction.id)).group_by(
                Transaction.category_id
            )
        )
        counts: dict[int, int] = {cid: cnt for cid, cnt in count_result.all() if cid is not None}

        cats_result = await self.session.execute(select(Category))
        cats = by_name(cats_result.scalars().all())
        labels = CategoryService.build_option_labels(cats)
        buckets: dict[tuple[str, str], list[Category]] = defaultdict(list)
        for c in cats:
            key = normalise_name(c.name)
            if key:
                buckets[(key, c.type.value)].append(c)
        colliding = [bucket for bucket in buckets.values() if len(bucket) >= 2]
        budgets = await self._budget_months([c.id for bucket in colliding for c in bucket])

        groups: list[CategoryGroup] = []
        for bucket in colliding:
            months = Counter(month for c in bucket for month in budgets.get(c.id, ()))
            groups.append(
                CategoryGroup(
                    items=tuple(
                        CategoryGroupItem(
                            id=c.id,
                            name=c.name,
                            label=labels.get(c.id, c.name),
                            transaction_count=counts.get(c.id, 0),
                        )
                        for c in bucket
                    ),
                    keeper_id=_category_to_keep(bucket, cats, counts),
                    shared_budget_months=sum(1 for times in months.values() if times > 1),
                )
            )
        return groups

    async def _budget_months(
        self, category_ids: builtins.list[int]
    ) -> dict[int, builtins.list[tuple[int, int]]]:
        """The (year, month) of every budget of these categories, by category."""
        result = await self.session.execute(
            select(Budget.category_id, Budget.year, Budget.month).where(
                Budget.category_id.in_(category_ids)
            )
        )
        months: dict[int, builtins.list[tuple[int, int]]] = defaultdict(list)
        for category_id, year, month in result.all():
            months[category_id].append((year, month))
        return months

    async def merge_categories(self, *, keeper_id: int, other_ids: builtins.list[int]) -> int:
        """Move everything to one category and delete the others: see :class:`CategoryMerge`."""
        return await CategoryMerge(self.session).run(keeper_id, other_ids)


# ── Helpers ──────────────────────────────────────────────────────────────────


def duplicate_window_days(stored: object) -> int:
    """How many days back to look: what a member chose, as it was kept.

    Zero, nothing or no number means the default.
    """
    if not isinstance(stored, (int, float, str)):
        return DUPLICATE_TX_SCAN_DAYS
    try:
        days = int(stored)
    except (ValueError, OverflowError):
        return DUPLICATE_TX_SCAN_DAYS
    return min(days, DUPLICATE_TX_SCAN_DAYS_MAX) if days > 0 else DUPLICATE_TX_SCAN_DAYS


def payee_max_distance(stored: object) -> int:
    """The distance a member chose, as it was kept; the default when that is no number."""
    if not isinstance(stored, (int, float, str)):
        return DEFAULT_PAYEE_MAX_DISTANCE
    try:
        distance = int(stored)
    except (ValueError, OverflowError):
        return DEFAULT_PAYEE_MAX_DISTANCE
    return max(PAYEE_MAX_DISTANCE_MIN, min(PAYEE_MAX_DISTANCE_MAX, distance))


def normalise_name(name: str) -> str:
    """Strip diacritics, punctuation, collapse whitespace, lowercase."""
    if not name:
        return ""
    nfkd = unicodedata.normalize("NFKD", name)
    stripped = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    alnum = re.sub(r"[^a-z0-9 ]+", " ", stripped.lower())
    return re.sub(r"\s+", " ", alnum).strip()


def _core_tokens(name: str) -> tuple[str, ...]:
    """The merchant behind a payee name, as normalised tokens.

    Drops what banks and registries bolt on around the brand: legal-form
    suffixes ("sp. z o.o.", "S.A.", "GmbH"), any token carrying a digit
    (store numbers, terminal ids) and location words (country, big cities).
    """
    tokens = normalise_name(name).split()
    kept: list[str] = []
    i = 0
    while i < len(tokens):
        run = next(
            (r for r in _LEGAL_FORM_RUNS if tuple(tokens[i : i + len(r)]) == r),
            None,
        )
        if run is not None:
            i += len(run)
            continue
        token = tokens[i]
        i += 1
        if any(ch.isdigit() for ch in token) or token in _LOCATION_TOKENS:
            continue
        kept.append(token)
    return tuple(kept)


@dataclass(frozen=True)
class _Description:
    """What a bank wrote about a payment, ready to be compared."""

    #: Normalised; empty when there was nothing.
    name: str
    #: The words that say who or what, not how it was paid.
    words: frozenset[str]

    @classmethod
    def of(cls, text: str) -> _Description:
        # The bar of an "ł" is no accent, so it has to go by itself.
        name = normalise_name(text.replace("ł", "l").replace("Ł", "L"))
        words = (word for word in name.split() if len(word) >= 4 and word.isalpha())
        return cls(name, frozenset(words) - _PAYMENT_WORDS)

    @property
    def keys(self) -> tuple[str, ...]:
        """What the index finds it by; two that look alike share one, unless one is empty."""
        return tuple({self.name, *self.words})

    def looks_like(self, other: _Description) -> bool:
        """Nothing to compare, the same text, or most of the shorter one's words in common.

        That joins "Netflix /London" and "Netflix", but not "Biedronka Rynek" and
        "Orlen Rynek", nor two shops that both begin with "Zakup kartą".
        """
        if not self.name or not other.name or self.name == other.name:
            return True
        shared = len(self.words & other.words)
        return shared * 2 > min(len(self.words), len(other.words))


def _descriptions_look_alike(a: str, b: str) -> bool:
    return _Description.of(a).looks_like(_Description.of(b))


def _duplicate_groups(
    buckets: builtins.list[tuple[int, builtins.list[TxGroupItem]]], links: dict[int, Links]
) -> builtins.list[TxGroup]:
    """The groups in rows of the same payment, bucket by bucket; the newest group first."""
    groups: builtins.list[TxGroup] = []
    for account_id, bucket in buckets:
        rows = sorted(bucket, key=lambda row: (row.date, row.id))
        groups.extend(TxGroup(account_id, items) for items in _look_alike_rows(rows, links))
    groups.sort(key=lambda group: (group.items[0].date, group.items[0].id), reverse=True)
    return groups


def _look_alike_rows(
    rows: builtins.list[TxGroupItem], links: dict[int, Links]
) -> builtins.list[tuple[TxGroupItem, ...]]:
    """Each row with the later ones a day away at most that look like it.

    ``rows`` are sorted by date. An index from each word to its rows means that
    only rows with a word in common are met, however many share a day.
    """
    texts = [_Description.of(row.description) for row in rows]
    rows_with: dict[str, builtins.list[int]] = defaultdict(list)
    for index, text in enumerate(texts):
        for key in text.keys:
            rows_with[key].append(index)
    dates = [row.date for row in rows]
    grouped: set[int] = set()
    groups: builtins.list[tuple[TxGroupItem, ...]] = []
    for index, text in enumerate(texts):
        if index in grouped:
            continue
        end = bisect_right(dates, dates[index] + DUPLICATE_TX_DATE_WINDOW)
        near = (
            {
                other
                for key in (*text.keys, "")
                for other in _between(rows_with.get(key, []), index + 1, end)
            }
            if text.name
            else set(range(index + 1, end))
        )
        cluster = [index]
        paid = dict(links[rows[index].id])
        for other in sorted(near - grouped):
            theirs = links[rows[other].id]
            # Like every row of the group, not only the first: one without a
            # description would otherwise join two that differ.
            if same_things(paid, theirs) and all(
                texts[other].looks_like(texts[member]) for member in cluster
            ):
                cluster.append(other)
                paid.update(theirs)
                if len(cluster) == DUPLICATE_TX_MAX_GROUP:
                    break
        if len(cluster) >= 2:
            grouped.update(cluster)
            groups.append(tuple(rows[i] for i in cluster))
    return groups


def _between(sorted_numbers: builtins.list[int], start: int, end: int) -> builtins.list[int]:
    return sorted_numbers[bisect_left(sorted_numbers, start) : bisect_left(sorted_numbers, end)]


def _category_to_keep(
    group: builtins.list[Category], categories: builtins.list[Category], counts: dict[int, int]
) -> int:
    """The most used category that can take the others in; else the most used one."""
    ranked = sorted(group, key=lambda c: (-counts.get(c.id, 0), c.id))
    accepted = (
        keeper
        for keeper in ranked
        if CategoryMerge.refusal(keeper, [c for c in group if c is not keeper], categories) is None
    )
    return next(accepted, ranked[0]).id


def levenshtein(a: str, b: str) -> int:
    """Pure-Python Levenshtein distance — fine for short names."""
    if len(a) < len(b):
        return levenshtein(b, a)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a):
        cur = [i + 1]
        for j, cb in enumerate(b):
            cost = 0 if ca == cb else 1
            cur.append(min(cur[-1] + 1, prev[j + 1] + 1, prev[j] + cost))
        prev = cur
    return prev[-1]


def _shared_start(a: str, b: str) -> int:
    """How many characters two names have in common before they first differ."""
    pairs = enumerate(zip(a, b, strict=False))
    return next((i for i, (ca, cb) in pairs if ca != cb), min(len(a), len(b)))


def _within(a: str, b: str, limit: int) -> bool:
    """Whether ``levenshtein(a, b) <= limit``, without working out a larger distance.

    A path of at most *limit* edits stays that close to the diagonal, so only those
    cells are filled, and a row that is all above the limit ends it. Long names that
    differ early, which cost the full table, are done after a few rows.
    """
    if abs(len(a) - len(b)) > limit:
        return False
    # What both names begin and end with costs nothing.
    start = _shared_start(a, b)
    a, b = a[start:], b[start:]
    end = _shared_start(a[::-1], b[::-1])
    a, b = a[: len(a) - end], b[: len(b) - end]
    beyond = limit + 1
    prev = [min(j, beyond) for j in range(len(b) + 1)]
    for i, ca in enumerate(a, start=1):
        first, last = max(1, i - limit), min(len(b), i + limit)
        cur = [beyond] * (len(b) + 1)
        cur[0] = min(i, beyond)
        for j in range(first, last + 1):
            cost = 0 if ca == b[j - 1] else 1
            cur[j] = min(cur[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost, beyond)
        if min(cur) > limit:
            return False
        prev = cur
    return prev[-1] <= limit


def _close_names(
    names: builtins.list[tuple[int, str]], max_distance: int | None
) -> builtins.list[builtins.list[int]]:
    """Ids of payees whose normalised names are a few edits apart, group by group."""
    names = [(payee_id, name) for payee_id, name in names if len(name) >= 3]
    letters = {payee_id: letters_of(name) for payee_id, name in names}
    limit = max_distance or PAYEE_LEVENSHTEIN_LONG_THRESHOLD
    grouped: set[int] = set()
    clusters: builtins.list[builtins.list[int]] = []
    for i, (a, name_a) in enumerate(names):
        if a in grouped:
            continue
        cluster = [a]
        for b, name_b in names[i + 1 :]:
            if b in grouped or _letters_differ(letters[a], letters[b], limit):
                continue
            if _norm_levenshtein_close(name_a, name_b, max_distance=max_distance):
                cluster.append(b)
        if len(cluster) >= 2:
            grouped.update(cluster)
            clusters.append(cluster)
    return clusters


def letters_of(name: str) -> int:
    """Which characters *name* has, one bit each."""
    mask = 0
    for char in name:
        mask |= 1 << ord(char)
    return mask


def _letters_differ(a: int, b: int, limit: int) -> bool:
    """One name has more than *limit* characters the other lacks: too far apart to compare.

    Each of them costs an edit, so this rejects no pair the distance would
    accept. It takes 1,000 payees from three seconds to a fraction of one.
    """
    return (a & ~b).bit_count() > limit or (b & ~a).bit_count() > limit


def _levenshtein_close(a: str, b: str) -> bool:
    """True when two payee names are close enough to be considered similar.

    Normalises both inputs. For performance-critical callers that have
    pre-normalised the strings, use ``_norm_levenshtein_close``.
    """
    return _norm_levenshtein_close(normalise_name(a), normalise_name(b))


def _norm_levenshtein_close(na: str, nb: str, *, max_distance: int | None = None) -> bool:
    """Compare two already-normalised strings."""
    if not na or not nb or na == nb:
        return False
    short_len = min(len(na), len(nb))
    if max_distance is not None:
        threshold = max_distance
    else:
        threshold = (
            PAYEE_LEVENSHTEIN_SHORT_THRESHOLD
            if short_len <= PAYEE_LEVENSHTEIN_SHORT_NAME_MAX
            else PAYEE_LEVENSHTEIN_LONG_THRESHOLD
        )
    # Fast reject: Levenshtein distance is always >= |len(a) - len(b)|.
    if abs(len(na) - len(nb)) > threshold:
        return False
    # Fast reject: very short strings rarely make meaningful pairs.
    if short_len < 3:
        return False
    return _within(na, nb, threshold)


def _kept_apart(
    cluster: builtins.list[Payee], apart: set[frozenset[int]]
) -> builtins.list[builtins.list[Payee]]:
    """*cluster* in groups of two or more that hold no pair from *apart*."""
    groups: builtins.list[builtins.list[Payee]] = []
    for payee in cluster:
        for group in groups:
            if not any(frozenset((payee.id, other.id)) in apart for other in group):
                group.append(payee)
                break
        else:
            groups.append([payee])
    return [group for group in groups if len(group) >= 2]


def _make_payee_group(bucket: builtins.list[Payee], counts: dict[int, int]) -> PayeeGroup:
    items = tuple(
        PayeeGroupItem(id=p.id, name=p.name, transaction_count=counts.get(p.id, 0)) for p in bucket
    )
    return PayeeGroup(items=items)


__all__ = [
    "DEFAULT_PAYEE_MAX_DISTANCE",
    "PAYEE_MAX_DISTANCE_MAX",
    "PAYEE_MAX_DISTANCE_MIN",
    "CategoryGroup",
    "CategoryGroupItem",
    "DedupeService",
    "PayeeGroup",
    "PayeeGroupItem",
    "TxGroup",
    "TxGroupItem",
    "TxNames",
    "duplicate_window_days",
    "letters_of",
    "levenshtein",
    "normalise_name",
    "payee_max_distance",
]
