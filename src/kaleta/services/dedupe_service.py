# SPDX-License-Identifier: AGPL-3.0-or-later
"""Housekeeping detector + merge flows for duplicate rows.

Three detectors find near-duplicates the user may want to merge:
    * duplicate_transactions — same account + amount + date ± 1 day + similar desc
    * similar_payees        — normalised-name collisions, shared core name (legal
                              form, store numbers and city stripped) or a
                              whole-token prefix of it, then Levenshtein
                              (≤ 2 for short names, ≤ 3 for long ones)
    * redundant_categories  — empty categories whose names collide with another

Merge methods reassign every foreign-key reference to the "keeper" row and
delete the rest. Operations are committed atomically.
"""

from __future__ import annotations

import builtins
import datetime
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.models.budget import Budget
from kaleta.models.category import Category
from kaleta.models.holding import HoldingPurchase
from kaleta.models.irregular_item import IrregularItem
from kaleta.models.payee import Payee
from kaleta.models.planned_transaction import PlannedTransaction
from kaleta.models.reserve_fund import ReserveFund
from kaleta.models.subscription import Subscription
from kaleta.models.transaction import Transaction, TransactionSplit
from kaleta.services.payee_service import PayeeService
from kaleta.services.text_order import by_name

# ── Tunables ──────────────────────────────────────────────────────────────────

DUPLICATE_TX_DATE_WINDOW = datetime.timedelta(days=1)
# Scan window for duplicate-transaction detection. Older duplicates are
# unlikely to be actionable and blow up the O(n^2) clustering step.
DUPLICATE_TX_SCAN_DAYS = 365
PAYEE_LEVENSHTEIN_SHORT_NAME_MAX = 10
PAYEE_LEVENSHTEIN_SHORT_THRESHOLD = 2
PAYEE_LEVENSHTEIN_LONG_THRESHOLD = 3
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


# ── Group shapes ─────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class TxGroupItem:
    id: int
    date: datetime.date
    amount: Decimal
    description: str
    account_id: int | None
    payee_id: int | None
    category_id: int | None


@dataclass(frozen=True)
class TxGroup:
    items: tuple[TxGroupItem, ...]


@dataclass(frozen=True)
class PayeeGroupItem:
    id: int
    name: str
    transaction_count: int


@dataclass(frozen=True)
class PayeeGroup:
    items: tuple[PayeeGroupItem, ...]


@dataclass(frozen=True)
class CategoryGroupItem:
    id: int
    name: str
    parent_id: int | None
    transaction_count: int


@dataclass(frozen=True)
class CategoryGroup:
    items: tuple[CategoryGroupItem, ...]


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
        """Find transactions with the same account, amount, near-same date, similar desc.

        Scans only the last ``window_days`` days (or ``DUPLICATE_TX_SCAN_DAYS``
        when omitted) — older duplicates are rarely worth merging and make the
        O(n²) clustering step slow on large histories.
        """
        ref = today or datetime.date.today()
        effective_window = (
            window_days if window_days and window_days > 0 else DUPLICATE_TX_SCAN_DAYS
        )
        window_start = ref - datetime.timedelta(days=effective_window)
        # Fetch lightweight rows within the scan window.
        result = await self.session.execute(
            select(
                Transaction.id,
                Transaction.date,
                Transaction.amount,
                Transaction.description,
                Transaction.account_id,
                Transaction.payee_id,
                Transaction.category_id,
            ).where(
                Transaction.is_internal_transfer == False,  # noqa: E712
                Transaction.date >= window_start,
            )
        )
        rows = [
            TxGroupItem(
                id=r.id,
                date=r.date,
                amount=r.amount,
                description=r.description or "",
                account_id=r.account_id,
                payee_id=r.payee_id,
                category_id=r.category_id,
            )
            for r in result.all()
        ]

        # Bucket by (account_id, amount) then compare dates + descriptions.
        buckets: dict[tuple[int | None, Decimal], list[TxGroupItem]] = defaultdict(list)
        for r in rows:
            buckets[(r.account_id, r.amount)].append(r)

        groups: list[TxGroup] = []
        for bucket in buckets.values():
            if len(bucket) < 2:
                continue
            bucket.sort(key=lambda r: r.date)
            # Greedy cluster: tx within ±1 day AND overlapping desc-key.
            used: set[int] = set()
            for i, r in enumerate(bucket):
                if r.id in used:
                    continue
                cluster = [r]
                for other in bucket[i + 1 :]:
                    if other.id in used:
                        continue
                    if abs((other.date - r.date).days) > DUPLICATE_TX_DATE_WINDOW.days:
                        continue
                    if not _descriptions_look_alike(r.description, other.description):
                        continue
                    cluster.append(other)
                if len(cluster) >= 2:
                    for m in cluster:
                        used.add(m.id)
                    groups.append(TxGroup(items=tuple(cluster)))
        return groups

    async def merge_transactions(self, *, keeper_id: int, other_ids: builtins.list[int]) -> int:
        """Delete the non-keeper duplicates, carrying their fund/plan links to the keeper.

        A duplicate may be the row that carries a link the keeper lacks: the
        irregular-fund item it settles (``irregular_item_id``), the planned
        occurrence it posts (``planned_transaction_id``), the gift it settles
        (``gift_id``) or the holding purchase it paid for (KAL-INV-004).
        Deleting the duplicate outright would lose that link, so
        each is moved onto the keeper when the keeper has none of its own. A link
        the keeper already holds is never overwritten; when several duplicates
        offer one, the lowest-id duplicate wins (deterministic). Returns the
        number of rows deleted.
        """
        deletable = [oid for oid in other_ids if oid != keeper_id]
        if not deletable:
            return 0
        keeper = await self.session.get(Transaction, keeper_id)
        result = await self.session.execute(
            select(Transaction).where(Transaction.id.in_(deletable)).order_by(Transaction.id)
        )
        txs = result.scalars().all()
        # Decide which links to carry before the rows are deleted. The keeper's
        # own link always wins; among duplicates the lowest id (first here) does.
        carried_irregular_item_id: int | None = None
        carried_planned_transaction_id: int | None = None
        carried_occurrence_date: datetime.date | None = None
        carried_gift_id: int | None = None
        if keeper is not None:
            if keeper.irregular_item_id is None:
                carried_irregular_item_id = next(
                    (tx.irregular_item_id for tx in txs if tx.irregular_item_id is not None),
                    None,
                )
            if keeper.planned_transaction_id is None:
                carrier = next((tx for tx in txs if tx.planned_transaction_id is not None), None)
                if carrier is not None:
                    carried_planned_transaction_id = carrier.planned_transaction_id
                    # The occurrence the duplicate settled, which may not be its own date.
                    carried_occurrence_date = carrier.planned_occurrence_date or carrier.date
            if keeper.gift_id is None:
                carried_gift_id = next(
                    (tx.gift_id for tx in txs if tx.gift_id is not None),
                    None,
                )
        if keeper is not None:
            await self._carry_contribution(keeper, [tx.id for tx in txs])
        for tx in txs:
            await self.session.delete(tx)
        if keeper is not None and (
            carried_irregular_item_id is not None
            or carried_planned_transaction_id is not None
            or carried_gift_id is not None
        ):
            # Flush the deletes first: the unit of work runs updates before
            # deletes, so taking a still-present duplicate's planned link on a
            # shared date would trip ``uq_transactions_planned_occurrence``.
            await self.session.flush()
            if carried_irregular_item_id is not None:
                keeper.irregular_item_id = carried_irregular_item_id
            if carried_planned_transaction_id is not None:
                keeper.planned_transaction_id = carried_planned_transaction_id
                keeper.planned_occurrence_date = (
                    None if carried_occurrence_date == keeper.date else carried_occurrence_date
                )
            if carried_gift_id is not None:
                keeper.gift_id = carried_gift_id
        await self.session.commit()
        return len(txs)

    async def _carry_contribution(
        self, keeper: Transaction, duplicate_ids: builtins.list[int]
    ) -> None:
        """Point a purchase paid by a duplicate at the keeper, unless the keeper pays one.

        Done before the duplicates are deleted: the link is ``SET NULL`` on
        delete, so afterwards there would be nothing left to move.
        """
        keeper_pays = await self.session.execute(
            select(HoldingPurchase.id).where(HoldingPurchase.transaction_id == keeper.id)
        )
        if keeper_pays.scalar_one_or_none() is not None:
            return
        result = await self.session.execute(
            select(HoldingPurchase)
            .where(HoldingPurchase.transaction_id.in_(duplicate_ids))
            .order_by(HoldingPurchase.transaction_id)
            .limit(1)
        )
        purchase = result.scalar_one_or_none()
        if purchase is not None:
            purchase.transaction_id = keeper.id
            await self.session.flush()
            self.session.expire(keeper, ["investment_contribution"])

    # ── Similar payees ────────────────────────────────────────────────────

    async def similar_payees(
        self,
        *,
        payee_max_distance: int | None = None,
    ) -> builtins.list[PayeeGroup]:
        """Find payees whose names collide on normalisation or close Levenshtein."""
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
            if len(bucket) < 2:
                continue
            groups.append(_make_payee_group(bucket, counts))
            for p in bucket:
                used.add(p.id)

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
            if len(cluster) >= 2:
                for m in cluster:
                    used.add(m.id)
                groups.append(_make_payee_group(cluster, counts))

        # Pass 3: Levenshtein pairs among the remainder. Pre-normalise once
        # and skip the inner normalise calls — avoids O(n²) diacritics work.
        remaining = [p for p in payees if p.id not in used]
        norm_cache: list[tuple[Payee, str]] = [(p, normalise_name(p.name)) for p in remaining]
        norm_cache = [(p, n) for p, n in norm_cache if len(n) >= 3]
        visited: set[int] = set()
        for i, (a, na) in enumerate(norm_cache):
            if a.id in visited:
                continue
            cluster = [a]
            for b, nb in norm_cache[i + 1 :]:
                if b.id in visited:
                    continue
                if _norm_levenshtein_close(na, nb, max_distance=payee_max_distance):
                    cluster.append(b)
            if len(cluster) >= 2:
                for m in cluster:
                    visited.add(m.id)
                groups.append(_make_payee_group(cluster, counts))
        return groups

    async def merge_payees(
        self,
        *,
        keeper_id: int,
        other_ids: builtins.list[int],
        new_name: str | None = None,
    ) -> int:
        """Reassign every FK reference to keeper, delete the other payees.

        ``new_name`` renames the keeper in the same commit ("LIDL SP. Z O.O."
        and "Lidl 1234 Warszawa" become "Lidl"). It may reuse a merged
        payee's name; a name held by a payee outside the merge is a conflict.
        Blank means keep the keeper's current name.
        """
        victims = [oid for oid in other_ids if oid != keeper_id]
        if not victims:
            return 0
        name = (new_name or "").strip()
        keeper: Payee | None = None
        if name:
            keeper = await PayeeService(self.session).check_merge_name(
                name, keeper_id=keeper_id, merged_ids=victims
            )
        # Reassign Transaction.payee_id
        await self.session.execute(
            update(Transaction).where(Transaction.payee_id.in_(victims)).values(payee_id=keeper_id)
        )
        # Reassign Subscription.payee_id
        await self.session.execute(
            update(Subscription)
            .where(Subscription.payee_id.in_(victims))
            .values(payee_id=keeper_id)
        )
        # Reassign PlannedTransaction.payee_id — the plan's payment matching
        # (price drift) follows the payee, so it must survive the merge.
        await self.session.execute(
            update(PlannedTransaction)
            .where(PlannedTransaction.payee_id.in_(victims))
            .values(payee_id=keeper_id)
        )
        # The keeper answers to every spelling the merged payees did.
        payee_svc = PayeeService(self.session)
        await payee_svc.absorb_identities(keeper_id, victims)
        # Delete the victim payees. DismissedCandidate.payee_id → CASCADE.
        result = await self.session.execute(select(Payee).where(Payee.id.in_(victims)))
        for p in result.scalars().all():
            await self.session.delete(p)
        if keeper is not None and keeper.name != name:
            # Flush the deletes first: the unit of work runs updates before
            # deletes, so taking a merged payee's name would trip UNIQUE.
            await self.session.flush()
            keeper.name = name
            await payee_svc.add_name_identity(keeper_id, name)
        await self.session.commit()
        return len(victims)

    # ── Redundant categories ──────────────────────────────────────────────

    async def redundant_categories(self) -> builtins.list[CategoryGroup]:
        """Categories whose normalised names collide with another category."""
        count_result = await self.session.execute(
            select(Transaction.category_id, func.count(Transaction.id)).group_by(
                Transaction.category_id
            )
        )
        counts: dict[int, int] = {cid: cnt for cid, cnt in count_result.all() if cid is not None}

        cats_result = await self.session.execute(select(Category))
        cats = by_name(cats_result.scalars().all())
        if len(cats) < 2:
            return []

        buckets: dict[tuple[str, str], list[Category]] = defaultdict(list)
        for c in cats:
            key = normalise_name(c.name)
            if not key:
                continue
            # Same type so we don't merge income into expense.
            buckets[(key, c.type.value)].append(c)

        groups: list[CategoryGroup] = []
        for bucket in buckets.values():
            if len(bucket) < 2:
                continue
            items = tuple(
                CategoryGroupItem(
                    id=c.id,
                    name=c.name,
                    parent_id=c.parent_id,
                    transaction_count=counts.get(c.id, 0),
                )
                for c in bucket
            )
            groups.append(CategoryGroup(items=items))
        return groups

    async def merge_categories(self, *, keeper_id: int, other_ids: builtins.list[int]) -> int:
        """Reassign every FK reference to keeper, delete the other categories.

        Budget rows pointing at victims with a period conflict against the
        keeper's budgets are dropped (keeper's value wins). Nested children
        are re-parented to keeper.
        """
        victims = [oid for oid in other_ids if oid != keeper_id]
        if not victims:
            return 0

        # Budget conflict handling: delete victim budgets whose (month, year)
        # already exists under keeper. Others get reassigned.
        keeper_periods_result = await self.session.execute(
            select(Budget.month, Budget.year).where(Budget.category_id == keeper_id)
        )
        keeper_periods: set[tuple[int, int]] = {(m, y) for m, y in keeper_periods_result.all()}
        victim_budgets_result = await self.session.execute(
            select(Budget).where(Budget.category_id.in_(victims))
        )
        for b in victim_budgets_result.scalars().all():
            if (b.month, b.year) in keeper_periods:
                await self.session.delete(b)
            else:
                b.category_id = keeper_id
                keeper_periods.add((b.month, b.year))

        # Reassign every other FK reference.
        await self.session.execute(
            update(Transaction)
            .where(Transaction.category_id.in_(victims))
            .values(category_id=keeper_id)
        )
        await self.session.execute(
            update(TransactionSplit)
            .where(TransactionSplit.category_id.in_(victims))
            .values(category_id=keeper_id)
        )
        await self.session.execute(
            update(PlannedTransaction)
            .where(PlannedTransaction.category_id.in_(victims))
            .values(category_id=keeper_id)
        )
        await self.session.execute(
            update(ReserveFund)
            .where(ReserveFund.backing_category_id.in_(victims))
            .values(backing_category_id=keeper_id)
        )
        await self.session.execute(
            update(IrregularItem)
            .where(IrregularItem.category_id.in_(victims))
            .values(category_id=keeper_id)
        )
        await self.session.execute(
            update(Subscription)
            .where(Subscription.category_id.in_(victims))
            .values(category_id=keeper_id)
        )
        # Re-parent any child categories pointing at a victim.
        await self.session.execute(
            update(Category).where(Category.parent_id.in_(victims)).values(parent_id=keeper_id)
        )

        cats_to_delete_result = await self.session.execute(
            select(Category).where(Category.id.in_(victims))
        )
        for c in cats_to_delete_result.scalars().all():
            await self.session.delete(c)
        await self.session.commit()
        return len(victims)


# ── Helpers ──────────────────────────────────────────────────────────────────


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


def _descriptions_look_alike(a: str, b: str) -> bool:
    """Very lenient: either description is empty, or they share a key token."""
    na = normalise_name(a)
    nb = normalise_name(b)
    if not na or not nb:
        return True
    if na == nb:
        return True
    # Share at least one 4+ char token — catches "Netflix /London" vs "Netflix".
    tokens_a = {t for t in na.split() if len(t) >= 4}
    tokens_b = {t for t in nb.split() if len(t) >= 4}
    return bool(tokens_a & tokens_b)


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
    return levenshtein(na, nb) <= threshold


def _make_payee_group(bucket: builtins.list[Payee], counts: dict[int, int]) -> PayeeGroup:
    items = tuple(
        PayeeGroupItem(id=p.id, name=p.name, transaction_count=counts.get(p.id, 0)) for p in bucket
    )
    return PayeeGroup(items=items)


__all__ = [
    "CategoryGroup",
    "CategoryGroupItem",
    "DedupeService",
    "PayeeGroup",
    "PayeeGroupItem",
    "TxGroup",
    "TxGroupItem",
    "levenshtein",
    "normalise_name",
]
