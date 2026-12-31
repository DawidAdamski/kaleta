# SPDX-License-Identifier: AGPL-3.0-or-later
"""Merge proposals for near-duplicate payees, and automatic merges with undo.

Where :class:`~kaleta.services.dedupe_service.DedupeService` groups payees by
hard rules (same normalised name, same core name, small edit distance), this
service *scores* every pair of payees on a 0–1 scale and ranks them:

    score = 0.5 · name similarity
          + 0.3 · best similarity between any two of their identities
          + 0.2 · overlap of their merchant keys (first word of each spelling)

Similarities are ``1 − Levenshtein / longer length`` on normalised text
(lowercase, no diacritics, no punctuation). Pairs at or above
:data:`PROPOSAL_THRESHOLD` are proposed; a scan with auto-merge on merges the
pairs at or above the user's threshold outright and logs each merge so it
can be undone for :data:`UNDO_WINDOW`.
"""

from __future__ import annotations

import asyncio
import builtins
import datetime
import functools
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import NotRequired, TypedDict, cast

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.db.types import exact_index
from kaleta.exceptions import ConflictError, NotFoundError, ValidationError
from kaleta.models.payee import Payee
from kaleta.models.payee_identity import PayeeIdentity
from kaleta.models.payee_merge import DismissedPayeeMerge, PayeeAutoMerge
from kaleta.models.planned_transaction import PlannedTransaction
from kaleta.models.subscription import Subscription
from kaleta.models.transaction import Transaction
from kaleta.schemas.payee_identity import PayeeMergeReason
from kaleta.services.dedupe_service import (
    DedupeService,
    PayeeGroup,
    letters_of,
    levenshtein,
    normalise_name,
)
from kaleta.services.payee_service import PayeeService, payee_not_found

# ── Tunables ──────────────────────────────────────────────────────────────────

WEIGHT_NAME = 0.5
WEIGHT_IDENTITY = 0.3
WEIGHT_MERCHANT_KEY = 0.2
#: Below this a pair is not worth the user's attention.
PROPOSAL_THRESHOLD = 0.75
DEFAULT_AUTO_MERGE_THRESHOLD = 0.92
AUTO_MERGE_THRESHOLD_MIN = 0.80
AUTO_MERGE_THRESHOLD_MAX = 0.99
#: How long an automatic merge can be taken back.
UNDO_WINDOW = datetime.timedelta(days=7)

#: What undo gives back to a merged payee, besides its identities and rows.
_PAYEE_FIELDS = (
    "name",
    "website",
    "address",
    "city",
    "country",
    "email",
    "phone",
    "notes",
    "user_id",
)


# ── Shapes ────────────────────────────────────────────────────────────────────


class AutoMergeSnapshot(TypedDict):
    """What ``PayeeAutoMerge.snapshot`` holds: all undo needs to give back."""

    fields: dict[str, str | int | None]
    identity_ids: builtins.list[int]
    transaction_ids: builtins.list[int]
    planned_transaction_ids: builtins.list[int]
    subscription_ids: builtins.list[int]
    #: The payees it was marked as different from, and those of them that the keeper
    #: differs from only through merges like this one. Records older than this have neither.
    dismissed_payee_ids: NotRequired[builtins.list[int]]
    dismissed_for_keeper: NotRequired[builtins.list[int]]


@dataclass(frozen=True)
class MergeProposal:
    """Two payees scored as one merchant. ``left`` is the one a merge keeps."""

    left_id: int
    left_name: str
    right_id: int
    right_name: str
    score: float
    reason: PayeeMergeReason
    left_tx_count: int = 0
    right_tx_count: int = 0


@dataclass(frozen=True)
class PayeeSuggestions:
    groups: builtins.list[PayeeGroup]
    proposals: builtins.list[MergeProposal]


@dataclass(frozen=True)
class AutoMergeEntry:
    """A logged automatic merge, as the "Recently merged" list shows it."""

    id: int
    keeper_id: int
    keeper_name: str
    merged_name: str
    score: float
    merged_at: datetime.datetime


@dataclass(frozen=True)
class MergeScanResult:
    merged: builtins.list[AutoMergeEntry]
    proposals: builtins.list[MergeProposal]


@dataclass(frozen=True)
class _Candidate:
    id: int
    name: str
    norm_name: str
    norm_spellings: tuple[str, ...]
    merchant_keys: frozenset[str]
    tx_count: int
    created_at: datetime.datetime
    #: Which characters the normalised name has, one bit each.
    letters: int

    def keeper_rank(self) -> tuple[int, datetime.datetime, int]:
        """Sorts the payee a merge should keep first: most used, then oldest."""
        return (-self.tx_count, self.created_at, self.id)


# ── Service ───────────────────────────────────────────────────────────────────


class PayeeMergeService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── Proposals ─────────────────────────────────────────────────────────

    async def propose_merges(
        self,
        *,
        min_score: float = PROPOSAL_THRESHOLD,
        grouped: Iterable[Iterable[int]] = (),
    ) -> builtins.list[MergeProposal]:
        """Every undismissed pair of payees scoring at least *min_score*, best first.

        *grouped* are payee-id groups already offered for merging elsewhere
        (the similar-payees detector); a pair inside one of them is left out
        so the user is never offered the same merge twice.
        """
        candidates = await self._candidates()
        dismissed = await self._dismissed_pairs()
        group_of = {pid: index for index, ids in enumerate(grouped) for pid in ids}
        # Every pair is compared, so in a thread: the server answers others meanwhile.
        return await asyncio.to_thread(
            _scored_pairs, candidates, dismissed=dismissed, group_of=group_of, min_score=min_score
        )

    async def suggestions(self, *, payee_max_distance: int) -> PayeeSuggestions:
        """What the Housekeeping page offers: the look-alikes, and the proposals beside them.

        A pair that is in a group already is not proposed as well.
        """
        groups = await DedupeService(self.session).similar_payees(
            payee_max_distance=payee_max_distance
        )
        proposals = await self.propose_merges(
            grouped=[[item.id for item in group.items] for group in groups]
        )
        return PayeeSuggestions(groups=groups, proposals=proposals)

    async def dismiss(self, left_id: int, right_id: int) -> None:
        """Stop proposing this pair. Dismissing twice is harmless."""
        if left_id == right_id:
            raise ValidationError(
                "A payee cannot be paired with itself",
                message_key="errors.payee.paired_with_itself",
            )
        for payee_id in (left_id, right_id):
            if await self.session.get(Payee, payee_id) is None:
                raise payee_not_found()
        first, second = _pair(left_id, right_id)
        existing = await self.session.execute(
            select(DismissedPayeeMerge.id).where(
                DismissedPayeeMerge.first_payee_id == first,
                DismissedPayeeMerge.second_payee_id == second,
            )
        )
        if existing.first() is None:
            self.session.add(DismissedPayeeMerge.of(left_id, right_id))
            await self.session.commit()

    # ── Scan + automatic merge ────────────────────────────────────────────

    async def scan(self, *, auto_merge_threshold: float | None = None) -> MergeScanResult:
        """Score all pairs; with a threshold, merge those at or above it.

        ``None`` means auto-merge is off: the scan only proposes. Pairs are merged
        best first, and each is checked again just before (:meth:`_auto_merge`).
        """
        proposals = await self.propose_merges()
        if auto_merge_threshold is None:
            return MergeScanResult(merged=[], proposals=proposals)
        if not AUTO_MERGE_THRESHOLD_MIN <= auto_merge_threshold <= AUTO_MERGE_THRESHOLD_MAX:
            raise ValidationError(
                f"Auto-merge threshold must be between {AUTO_MERGE_THRESHOLD_MIN} "
                f"and {AUTO_MERGE_THRESHOLD_MAX}"
            )
        record_ids: builtins.list[int] = []
        for proposal in proposals:
            if proposal.score < auto_merge_threshold:
                break
            record_id = await self._auto_merge(proposal.left_id, proposal.right_id, proposal.score)
            if record_id is None:
                # Lets go of the two payees before the next pair is locked.
                await self.session.commit()
            else:
                record_ids.append(record_id)
        if not record_ids:
            return MergeScanResult(merged=[], proposals=proposals)
        merged = [e for e in await self.recent_auto_merges() if e.id in record_ids]
        return MergeScanResult(merged=merged, proposals=await self.propose_merges())

    async def recent_auto_merges(
        self, *, now: datetime.datetime | None = None
    ) -> builtins.list[AutoMergeEntry]:
        """Automatic merges still inside the undo window, newest first."""
        cutoff = (now or datetime.datetime.now(datetime.UTC)) - UNDO_WINDOW
        result = await self.session.execute(
            select(PayeeAutoMerge, Payee.name)
            .join(Payee, Payee.id == PayeeAutoMerge.keeper_id)
            .where(PayeeAutoMerge.undone_at.is_(None), PayeeAutoMerge.created_at >= cutoff)
            .order_by(PayeeAutoMerge.id.desc())
        )
        return [
            AutoMergeEntry(
                id=record.id,
                keeper_id=record.keeper_id,
                keeper_name=keeper_name,
                merged_name=record.merged_name,
                score=record.score,
                merged_at=record.created_at,
            )
            for record, keeper_name in result.all()
        ]

    async def undo(self, record_id: int, *, now: datetime.datetime | None = None) -> Payee:
        """Bring an automatically merged payee back, with what the merge took from it.

        The payee returns with its own fields and the identities it handed
        over; the rows the merge re-pointed at the keeper go back to it unless
        the user has since moved them elsewhere. Rows the keeper gained after
        the merge stay with the keeper. The pair is dismissed as well — it
        scores the same as before, and the next scan must not merge it again.
        """
        moment = now or datetime.datetime.now(datetime.UTC)
        record = await self.session.get(PayeeAutoMerge, record_id)
        if record is not None:
            # The payees first and then the record, as a merge does, or the two would
            # wait for each other. Whoever comes second finds what is left: the record
            # goes with its keeper, so once that is merged or deleted there is no undo.
            marked = cast("AutoMergeSnapshot", record.snapshot).get("dismissed_payee_ids", [])
            await PayeeService(self.session).lock_with_dismissals([record.keeper_id], also=marked)
            self.session.expunge(record)
            record = await self.session.get(PayeeAutoMerge, record_id, with_for_update=True)
        if record is None or record.undone_at is not None:
            raise NotFoundError(
                "This merge can no longer be undone. It was undone already, "
                "or the payee it went into is gone.",
                message_key="errors.payee.merge_not_found",
            )
        if moment - record.created_at > UNDO_WINDOW:
            raise ConflictError(
                f"This merge is older than {UNDO_WINDOW.days} days and can no longer be undone",
                message_key="errors.payee.merge_undo_expired",
                params={"days": UNDO_WINDOW.days},
            )
        keeper_id = record.keeper_id
        snapshot = cast("AutoMergeSnapshot", record.snapshot)
        fields = snapshot["fields"]
        clash = await self.session.execute(
            select(Payee.id).where(Payee.name_bidx == exact_index(str(fields["name"])))
        )
        if clash.first() is not None:
            raise ConflictError(
                f"A payee named '{fields['name']}' already exists",
                message_key="errors.payee.name_exists",
                params={"name": fields["name"]},
            )

        identities = await self.session.execute(
            select(PayeeIdentity).where(
                PayeeIdentity.id.in_(snapshot["identity_ids"]),
                PayeeIdentity.payee_id == keeper_id,
            )
        )
        restored = Payee(**fields)
        restored.identities = builtins.list(identities.scalars().all())
        self.session.add(restored)
        await self.session.flush()

        repointed: tuple[
            tuple[type[Transaction | PlannedTransaction | Subscription], list[int]], ...
        ] = (
            (Transaction, snapshot["transaction_ids"]),
            (PlannedTransaction, snapshot["planned_transaction_ids"]),
            (Subscription, snapshot["subscription_ids"]),
        )
        for model, ids in repointed:
            if ids:
                await self.session.execute(
                    update(model)
                    .where(model.id.in_(ids), model.payee_id == keeper_id)
                    .values(payee_id=restored.id)
                )
        record.undone_at = moment
        await self._give_dismissals_back(keeper_id, restored.id, snapshot)
        await self.session.commit()
        await self.session.refresh(restored)
        return restored

    async def _give_dismissals_back(
        self, keeper_id: int, restored_id: int, snapshot: AutoMergeSnapshot
    ) -> None:
        """What the merged payee was marked as different from, and the keeper itself."""
        marked = snapshot.get("dismissed_payee_ids", [])
        still_there = await self.session.execute(select(Payee.id).where(Payee.id.in_(marked)))
        for other in sorted({keeper_id, *still_there.scalars()}):
            self.session.add(DismissedPayeeMerge.of(restored_id, other))
        first, second = DismissedPayeeMerge.first_payee_id, DismissedPayeeMerge.second_payee_id
        carried = {*snapshot.get("dismissed_for_keeper", [])} - await self._carried_to(keeper_id)
        await self.session.execute(
            delete(DismissedPayeeMerge).where(
                ((first == keeper_id) & second.in_(carried))
                | ((second == keeper_id) & first.in_(carried))
            )
        )

    async def _carried_to(self, keeper_id: int) -> set[int]:
        """Whom the keeper differs from only because of merges that still stand."""
        result = await self.session.execute(
            select(PayeeAutoMerge.snapshot).where(
                PayeeAutoMerge.keeper_id == keeper_id, PayeeAutoMerge.undone_at.is_(None)
            )
        )
        snapshots = [cast("AutoMergeSnapshot", snapshot) for snapshot in result.scalars()]
        return {other for kept in snapshots for other in kept.get("dismissed_for_keeper", [])}

    async def _auto_merge(self, keeper_id: int, merged_id: int, score: float) -> int | None:
        """Merge *merged_id* into *keeper_id*, logging what undo needs. Commits.

        ``None``, and nothing happens, when the pair must not be merged any more: an
        earlier merge or another scan took one of them, or carried "not the same" to
        it; or *merged_id* took a payee in itself, whose undo would go with it.
        """
        payees = PayeeService(self.session)
        locked = await payees.lock_with_dismissals([keeper_id, merged_id])
        apart = await payees.dismissed_with([keeper_id, merged_id])
        if len(locked) < 2 or merged_id in apart[keeper_id] or await self._can_undo_into(merged_id):
            return None
        merged = locked[merged_id]
        said_of_keeper = apart[keeper_id] - await self._carried_to(keeper_id)
        fields: dict[str, str | int | None] = {
            field: getattr(merged, field) for field in _PAYEE_FIELDS
        }
        transaction_ids = await self._ids_of(Transaction, merged_id)
        planned_ids = await self._ids_of(PlannedTransaction, merged_id)
        subscription_ids = await self._ids_of(Subscription, merged_id)
        snapshot = AutoMergeSnapshot(
            fields=fields,
            identity_ids=await payees.absorb_identities(keeper_id, [merged_id]),
            transaction_ids=transaction_ids,
            planned_transaction_ids=planned_ids,
            subscription_ids=subscription_ids,
            dismissed_payee_ids=sorted(apart[merged_id]),
            dismissed_for_keeper=sorted(apart[merged_id] - said_of_keeper),
        )
        record = PayeeAutoMerge(
            keeper_id=keeper_id,
            merged_name=merged.name,
            score=score,
            snapshot=dict(snapshot),
        )
        self.session.add(record)
        await self.session.flush()
        record_id = record.id
        # One commit for the log and the merge: an undo record never
        # outlives a merge that failed, nor the other way round.
        await DedupeService(self.session).merge_payees(keeper_id=keeper_id, other_ids=[merged_id])
        return record_id

    async def _can_undo_into(self, payee_id: int) -> bool:
        """Whether this payee is the keeper of an automatic merge that can be undone."""
        cutoff = datetime.datetime.now(datetime.UTC) - UNDO_WINDOW
        found = await self.session.execute(
            select(PayeeAutoMerge.id)
            .where(
                PayeeAutoMerge.keeper_id == payee_id,
                PayeeAutoMerge.undone_at.is_(None),
                PayeeAutoMerge.created_at >= cutoff,
            )
            .limit(1)
        )
        return found.first() is not None

    async def _ids_of(
        self,
        model: type[Transaction] | type[PlannedTransaction] | type[Subscription],
        payee_id: int,
    ) -> builtins.list[int]:
        result = await self.session.execute(select(model.id).where(model.payee_id == payee_id))
        return [row_id for (row_id,) in result.all()]

    # ── Loading ───────────────────────────────────────────────────────────

    async def _candidates(self) -> builtins.list[_Candidate]:
        counts_result = await self.session.execute(
            select(Transaction.payee_id, func.count(Transaction.id)).group_by(Transaction.payee_id)
        )
        counts: dict[int, int] = {pid: cnt for pid, cnt in counts_result.all() if pid is not None}
        spellings: dict[int, builtins.list[str]] = {}
        identity_result = await self.session.execute(
            select(PayeeIdentity.payee_id, PayeeIdentity.pattern).order_by(PayeeIdentity.id)
        )
        for payee_id, pattern in identity_result.all():
            spellings.setdefault(payee_id, []).append(pattern)
        payees = await self.session.execute(select(Payee).order_by(Payee.id))
        candidates: builtins.list[_Candidate] = []
        for payee in payees.scalars().all():
            norm_name = normalise_name(payee.name)
            norm_spellings = tuple(
                dict.fromkeys(
                    n
                    for n in (norm_name, *(normalise_name(s) for s in spellings.get(payee.id, [])))
                    if n
                )
            )
            if not norm_spellings:
                continue
            candidates.append(
                _Candidate(
                    id=payee.id,
                    name=payee.name,
                    norm_name=norm_name,
                    norm_spellings=norm_spellings,
                    merchant_keys=frozenset(s.split()[0] for s in norm_spellings),
                    tx_count=counts.get(payee.id, 0),
                    created_at=payee.created_at,
                    letters=letters_of(norm_name),
                )
            )
        return candidates

    async def _dismissed_pairs(self) -> set[tuple[int, int]]:
        result = await self.session.execute(
            select(DismissedPayeeMerge.first_payee_id, DismissedPayeeMerge.second_payee_id)
        )
        return {(first, second) for first, second in result.all()}


# ── Scoring ───────────────────────────────────────────────────────────────────


def similarity(a: str, b: str) -> float:
    """``1 − Levenshtein(a, b) / len(longer)`` on already-normalised strings."""
    if not a or not b:
        return 0.0
    longest = max(len(a), len(b))
    return 1.0 - levenshtein(a, b) / longest


def _similarity_ceiling(a: str, b: str) -> float:
    """A cheap upper bound of :func:`similarity`.

    The bag distance (characters one string has that the other lacks, as
    multisets) never exceeds the edit distance, so this lets the O(n²) pair
    loop skip most pairs without running Levenshtein.
    """
    if not a or not b:
        return 0.0
    ca, cb = _bag(a), _bag(b)
    bag = max(sum((ca - cb).values()), sum((cb - ca).values()))
    return 1.0 - bag / max(len(a), len(b))


@functools.lru_cache(maxsize=4096)
def _bag(text: str) -> Counter[str]:
    """Character multiset of a spelling; cached, as each one meets every other."""
    return Counter(text)


def _best_similarity(a: tuple[str, ...], b: tuple[str, ...], floor: float) -> float:
    """The closest pair of spellings; pairs that cannot beat *floor* are skipped."""
    best = 0.0
    for x in a:
        for y in b:
            if _similarity_ceiling(x, y) <= max(best, floor):
                continue
            best = max(best, similarity(x, y))
            if best == 1.0:
                return best
    return best


def _scored_pairs(
    candidates: builtins.list[_Candidate],
    *,
    dismissed: set[tuple[int, int]],
    group_of: dict[int, int],
    min_score: float,
) -> builtins.list[MergeProposal]:
    """The pairs that are neither dismissed nor in one group, best first."""
    proposals: builtins.list[MergeProposal] = []
    for i, a in enumerate(candidates):
        for b in candidates[i + 1 :]:
            if _pair(a.id, b.id) in dismissed:
                continue
            if a.id in group_of and group_of[a.id] == group_of.get(b.id):
                continue
            scored = _score(a, b, min_score)
            if scored is None:
                continue
            score, reason = scored
            keep, other = sorted((a, b), key=_Candidate.keeper_rank)
            proposals.append(
                MergeProposal(
                    left_id=keep.id,
                    left_name=keep.name,
                    right_id=other.id,
                    right_name=other.name,
                    score=round(score, 4),
                    reason=reason,
                    left_tx_count=keep.tx_count,
                    right_tx_count=other.tx_count,
                )
            )
    proposals.sort(key=lambda p: (-p.score, p.left_name, p.right_name))
    return proposals


def _too_far_apart(a: _Candidate, b: _Candidate, wanted: float) -> bool:
    """Whether the letters alone show that names and spellings cannot score *wanted*.

    Each letter one name has and the other lacks costs an edit. A few operations on
    integers, which settle nearly every pair before anything is counted.
    """
    lacking = max(
        (a.letters & ~b.letters).bit_count(),
        (b.letters & ~a.letters).bit_count(),
    )
    name = 1.0 - lacking / max(len(a.norm_name), len(b.norm_name), 1)
    only_names = a.norm_spellings == (a.norm_name,) and b.norm_spellings == (b.norm_name,)
    return WEIGHT_NAME * name + WEIGHT_IDENTITY * (name if only_names else 1.0) < wanted - 1e-9


def _score(a: _Candidate, b: _Candidate, min_score: float) -> tuple[float, PayeeMergeReason] | None:
    keys_union = a.merchant_keys | b.merchant_keys
    merchant = len(a.merchant_keys & b.merchant_keys) / len(keys_union) if keys_union else 0.0
    merchant_part = WEIGHT_MERCHANT_KEY * merchant
    if _too_far_apart(a, b, min_score - merchant_part):
        return None
    # Identity similarity is at least the name similarity (the name is one of
    # the spellings), so the name ceiling bounds the whole score.
    name_ceiling = _similarity_ceiling(a.norm_name, b.norm_name)
    best_spelling_ceiling = max(
        (_similarity_ceiling(x, y) for x in a.norm_spellings for y in b.norm_spellings),
        default=0.0,
    )
    if (
        WEIGHT_NAME * name_ceiling + WEIGHT_IDENTITY * best_spelling_ceiling + merchant_part
        < min_score
    ):
        return None
    name = similarity(a.norm_name, b.norm_name)
    identity_floor = (min_score - WEIGHT_NAME * name - merchant_part) / WEIGHT_IDENTITY
    identity = max(name, _best_similarity(a.norm_spellings, b.norm_spellings, identity_floor))
    score = WEIGHT_NAME * name + WEIGHT_IDENTITY * identity + merchant_part
    if score < min_score:
        return None
    parts = {
        PayeeMergeReason.NAME: WEIGHT_NAME * name,
        PayeeMergeReason.IDENTITY: WEIGHT_IDENTITY * identity,
        PayeeMergeReason.MERCHANT_KEY: merchant_part,
    }
    return score, max(parts, key=lambda reason: parts[reason])


def auto_merge_threshold(stored: object) -> float:
    """The threshold a member chose, as it was kept: in range, in hundredths.

    Anything that is no number means the default.
    """
    if not isinstance(stored, (int, float, str)) or isinstance(stored, bool):
        return DEFAULT_AUTO_MERGE_THRESHOLD
    try:
        value = float(stored)
    except ValueError:
        return DEFAULT_AUTO_MERGE_THRESHOLD
    if value != value:  # NaN
        return DEFAULT_AUTO_MERGE_THRESHOLD
    return round(max(AUTO_MERGE_THRESHOLD_MIN, min(AUTO_MERGE_THRESHOLD_MAX, value)), 2)


def _pair(a: int, b: int) -> tuple[int, int]:
    return (a, b) if a < b else (b, a)


__all__ = [
    "AUTO_MERGE_THRESHOLD_MAX",
    "AUTO_MERGE_THRESHOLD_MIN",
    "DEFAULT_AUTO_MERGE_THRESHOLD",
    "PROPOSAL_THRESHOLD",
    "UNDO_WINDOW",
    "AutoMergeEntry",
    "AutoMergeSnapshot",
    "MergeProposal",
    "MergeScanResult",
    "PayeeMergeService",
    "PayeeSuggestions",
    "auto_merge_threshold",
    "similarity",
]
