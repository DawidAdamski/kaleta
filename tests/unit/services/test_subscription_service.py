# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests for SubscriptionService."""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ValidationError
from kaleta.models.account import AccountType
from kaleta.models.category import Category, CategoryType
from kaleta.models.payee import Payee
from kaleta.models.subscription import SubscriptionStatus
from kaleta.models.transaction import Transaction, TransactionType
from kaleta.schemas.account import AccountCreate
from kaleta.schemas.category import CategoryCreate
from kaleta.schemas.subscription import (
    DetectorCandidate,
    SubscriptionCreate,
    SubscriptionUpdate,
)
from kaleta.services import (
    AccountService,
    CategoryService,
    SubscriptionService,
)
from kaleta.services.category_service import SUBSCRIPTION_PURPOSE_CHILDREN
from kaleta.services.subscription_service import (
    PURPOSE_MUSIC,
    PURPOSE_PHONE,
    PURPOSE_STREAMING,
    SubscriptionCategoryGroup,
    SubscriptionFormError,
    SubscriptionMerchantRow,
    build_notes_preview,
    category_group_monthly_total,
    parse_subscription_form,
    suggest_purpose_index,
)


async def _seed_setup(session: AsyncSession) -> tuple[int, int]:
    """Create an account + an expense category. Returns (account_id, cat_id)."""
    acc = await AccountService(session).create(
        AccountCreate(name="Checking", type=AccountType.CHECKING, balance=Decimal("0"))
    )
    cat = await CategoryService(session).create(
        CategoryCreate(name="Streaming", type=CategoryType.EXPENSE)
    )
    return acc.id, cat.id


async def _add_payee(session: AsyncSession, name: str) -> Payee:
    payee = Payee(name=name)
    session.add(payee)
    await session.commit()
    await session.refresh(payee)
    return payee


async def _add_expense(
    session: AsyncSession,
    *,
    account_id: int,
    category_id: int,
    payee_id: int | None,
    amount: Decimal,
    date: datetime.date,
    description: str | None = None,
) -> None:
    tx = Transaction(
        account_id=account_id,
        category_id=category_id,
        payee_id=payee_id,
        type=TransactionType.EXPENSE,
        amount=amount,
        date=date,
        description=description or f"exp-{date}",
        is_internal_transfer=False,
    )
    session.add(tx)
    await session.commit()


# ── CRUD ──────────────────────────────────────────────────────────────────────


class TestCrud:
    async def test_create_persists(self, session: AsyncSession):
        svc = SubscriptionService(session)
        sub = await svc.create(
            SubscriptionCreate(
                name="Netflix",
                amount=Decimal("49.99"),
                cadence_days=30,
                first_seen_at=datetime.date(2025, 1, 1),
            )
        )
        assert sub.id is not None
        assert sub.name == "Netflix"
        assert sub.status == SubscriptionStatus.ACTIVE
        # next_expected_at auto-projected from first_seen_at
        assert sub.next_expected_at is not None

    async def test_list_filters_by_status(self, session: AsyncSession):
        svc = SubscriptionService(session)
        a = await svc.create(
            SubscriptionCreate(name="Spotify", amount=Decimal("19.99"), cadence_days=30)
        )
        b = await svc.create(
            SubscriptionCreate(name="iCloud", amount=Decimal("4.99"), cadence_days=30)
        )
        await svc.cancel(b.id)
        active = await svc.list(status=SubscriptionStatus.ACTIVE)
        assert len(active) == 1
        assert active[0].id == a.id
        cancelled = await svc.list(status=SubscriptionStatus.CANCELLED)
        assert len(cancelled) == 1
        assert cancelled[0].id == b.id

    async def test_update_patches_fields(self, session: AsyncSession):
        svc = SubscriptionService(session)
        sub = await svc.create(SubscriptionCreate(name="X", amount=Decimal("10"), cadence_days=30))
        updated = await svc.update(sub.id, SubscriptionUpdate(amount=Decimal("12.50")))
        assert updated is not None
        assert updated.amount == Decimal("12.50")
        assert updated.name == "X"  # unchanged

    async def test_update_missing_returns_none(self, session: AsyncSession):
        svc = SubscriptionService(session)
        assert await svc.update(999, SubscriptionUpdate(name="N")) is None

    async def test_delete_removes(self, session: AsyncSession):
        svc = SubscriptionService(session)
        sub = await svc.create(SubscriptionCreate(name="X", amount=Decimal("10"), cadence_days=30))
        assert await svc.delete(sub.id) is True
        assert await svc.get(sub.id) is None

    async def test_delete_missing_returns_false(self, session: AsyncSession):
        assert await SubscriptionService(session).delete(999) is False


# ── Status transitions ───────────────────────────────────────────────────────


class TestTransitions:
    async def test_mute_sets_until_one_cycle_away(self, session: AsyncSession):
        svc = SubscriptionService(session)
        sub = await svc.create(
            SubscriptionCreate(name="Netflix", amount=Decimal("50"), cadence_days=30)
        )
        today = datetime.date(2026, 4, 1)
        muted = await svc.mute_one_cycle(sub.id, today=today)
        assert muted is not None
        assert muted.status == SubscriptionStatus.MUTED
        assert muted.muted_until == today + datetime.timedelta(days=30)

    async def test_cancel_stamps_date_and_clears_next(self, session: AsyncSession):
        svc = SubscriptionService(session)
        sub = await svc.create(
            SubscriptionCreate(
                name="X",
                amount=Decimal("10"),
                cadence_days=30,
                first_seen_at=datetime.date(2025, 1, 1),
            )
        )
        today = datetime.date(2026, 4, 1)
        cancelled = await svc.cancel(sub.id, today=today)
        assert cancelled is not None
        assert cancelled.status == SubscriptionStatus.CANCELLED
        assert cancelled.cancelled_at == today
        assert cancelled.next_expected_at is None

    async def test_reactivate_clears_mute_and_cancel(self, session: AsyncSession):
        svc = SubscriptionService(session)
        sub = await svc.create(
            SubscriptionCreate(
                name="X",
                amount=Decimal("10"),
                cadence_days=30,
                first_seen_at=datetime.date(2025, 1, 1),
            )
        )
        await svc.cancel(sub.id, today=datetime.date(2026, 4, 1))
        restored = await svc.reactivate(sub.id)
        assert restored is not None
        assert restored.status == SubscriptionStatus.ACTIVE
        assert restored.cancelled_at is None
        assert restored.muted_until is None


# ── Totals ───────────────────────────────────────────────────────────────────


class TestTotals:
    async def test_totals_sum_only_active(self, session: AsyncSession):
        svc = SubscriptionService(session)
        await svc.create(SubscriptionCreate(name="A", amount=Decimal("30"), cadence_days=30))
        await svc.create(SubscriptionCreate(name="B", amount=Decimal("60"), cadence_days=30))
        cancelled = await svc.create(
            SubscriptionCreate(name="C", amount=Decimal("50"), cadence_days=30)
        )
        await svc.cancel(cancelled.id)

        t = await svc.totals()
        assert t.active_count == 2
        # Both monthly: 30 + 60 = 90/mo, 1080/yr.
        assert t.monthly_total == Decimal("90.00")
        assert t.yearly_total == Decimal("1080.00")

    async def test_odd_cadence_normalises_to_thirty_over_cadence(self, session: AsyncSession):
        svc = SubscriptionService(session)
        await svc.create(SubscriptionCreate(name="Q", amount=Decimal("90"), cadence_days=90))
        t = await svc.totals()
        # 90 × 30 / 90 = 30/mo — only cadences outside monthly/yearly use 30-day months.
        assert t.monthly_total == Decimal("30.00")


# ── Cancel as of a date ──────────────────────────────────────────────────────


class TestScheduledCancel:
    async def _netflix(self, svc: SubscriptionService) -> int:
        sub = await svc.create(
            SubscriptionCreate(name="Netflix", amount=Decimal("49.99"), cadence_days=30)
        )
        return sub.id

    async def test_past_date_cancels_immediately(self, session: AsyncSession):
        svc = SubscriptionService(session)
        sub_id = await self._netflix(svc)
        cancelled = await svc.cancel(
            sub_id,
            effective_on=datetime.date(2026, 3, 31),
            today=datetime.date(2026, 4, 15),
        )
        assert cancelled is not None
        assert cancelled.status == SubscriptionStatus.CANCELLED
        assert cancelled.cancelled_at == datetime.date(2026, 3, 31)

    async def test_reactivate_clears_scheduled_cancel(self, session: AsyncSession):
        svc = SubscriptionService(session)
        sub_id = await self._netflix(svc)
        await svc.cancel(
            sub_id,
            effective_on=datetime.date(2026, 4, 30),
            today=datetime.date(2026, 4, 15),
        )
        await svc.reactivate(sub_id)
        assert await svc.settle_due_cancellations(today=datetime.date(2026, 5, 1)) == 0
        restored = await svc.get(sub_id)
        assert restored is not None
        assert restored.status == SubscriptionStatus.ACTIVE


# ── Detector ─────────────────────────────────────────────────────────────────


class TestDetector:
    async def test_detects_monthly_pattern(self, session: AsyncSession):
        acc, cat = await _seed_setup(session)
        payee = await _add_payee(session, "Netflix")
        today = datetime.date(2026, 4, 1)
        for months_back in (0, 1, 2, 3):
            tx_date = today - datetime.timedelta(days=30 * months_back)
            await _add_expense(
                session,
                account_id=acc,
                category_id=cat,
                payee_id=payee.id,
                amount=Decimal("49.99"),
                date=tx_date,
            )
        svc = SubscriptionService(session)
        candidates = await svc.detect_candidates(today=today)
        assert len(candidates) == 1
        c = candidates[0]
        assert c.payee_name == "Netflix"
        assert c.cadence_days == 30
        assert c.occurrences == 4

    async def test_detects_yearly_pattern(self, session: AsyncSession):
        acc, cat = await _seed_setup(session)
        payee = await _add_payee(session, "Domain")
        today = datetime.date(2026, 4, 1)
        # 365 days apart
        await _add_expense(
            session,
            account_id=acc,
            category_id=cat,
            payee_id=payee.id,
            amount=Decimal("60"),
            date=today - datetime.timedelta(days=365),
        )
        await _add_expense(
            session,
            account_id=acc,
            category_id=cat,
            payee_id=payee.id,
            amount=Decimal("60"),
            date=today - datetime.timedelta(days=1),
        )
        svc = SubscriptionService(session)
        candidates = await svc.detect_candidates(today=today)
        assert len(candidates) == 1
        assert candidates[0].cadence_days == 365

    async def test_excludes_already_tracked_payees(self, session: AsyncSession):
        acc, cat = await _seed_setup(session)
        payee = await _add_payee(session, "Spotify")
        today = datetime.date(2026, 4, 1)
        for months_back in (0, 1, 2):
            tx_date = today - datetime.timedelta(days=30 * months_back)
            await _add_expense(
                session,
                account_id=acc,
                category_id=cat,
                payee_id=payee.id,
                amount=Decimal("19.99"),
                date=tx_date,
            )
        svc = SubscriptionService(session)
        # Pre-create a subscription for the same payee
        await svc.create(
            SubscriptionCreate(
                name="Spotify",
                amount=Decimal("19.99"),
                cadence_days=30,
                payee_id=payee.id,
            )
        )
        candidates = await svc.detect_candidates(today=today)
        assert candidates == []

    async def test_ignores_single_charges(self, session: AsyncSession):
        acc, cat = await _seed_setup(session)
        payee = await _add_payee(session, "OneOff")
        await _add_expense(
            session,
            account_id=acc,
            category_id=cat,
            payee_id=payee.id,
            amount=Decimal("100"),
            date=datetime.date(2026, 4, 1),
        )
        svc = SubscriptionService(session)
        candidates = await svc.detect_candidates(today=datetime.date(2026, 4, 1))
        assert candidates == []

    async def test_detects_description_based_monthly(self, session: AsyncSession):
        """Rows with payee_id=None but recurring same-description charge."""
        acc, cat = await _seed_setup(session)
        today = datetime.date(2026, 4, 1)
        for months_back in (0, 1, 2, 3):
            await _add_expense(
                session,
                account_id=acc,
                category_id=cat,
                payee_id=None,
                amount=Decimal("24.90"),
                date=today - datetime.timedelta(days=30 * months_back),
                description="HBO Europe S.R.O /Prague",
            )
        svc = SubscriptionService(session)
        candidates = await svc.detect_candidates(today=today)
        assert len(candidates) == 1
        c = candidates[0]
        assert c.payee_id is None
        # Merchant key drops the " /Prague" suffix
        assert c.payee_name == "HBO EUROPE S.R.O"
        assert c.cadence_days == 30
        assert c.occurrences == 4

    async def test_detects_description_based_yearly(self, session: AsyncSession):
        acc, cat = await _seed_setup(session)
        today = datetime.date(2026, 4, 1)
        # Yearly: two 49.99 charges ~365 days apart.
        await _add_expense(
            session,
            account_id=acc,
            category_id=cat,
            payee_id=None,
            amount=Decimal("49.99"),
            date=today - datetime.timedelta(days=365),
            description="APPLE.COM/BILL /APPLE.COM/",
        )
        await _add_expense(
            session,
            account_id=acc,
            category_id=cat,
            payee_id=None,
            amount=Decimal("49.99"),
            date=today - datetime.timedelta(days=1),
            description="APPLE.COM/BILL /APPLE.COM/",
        )
        svc = SubscriptionService(session)
        candidates = await svc.detect_candidates(today=today)
        assert len(candidates) == 1
        assert candidates[0].payee_name == "APPLE.COM"
        assert candidates[0].cadence_days == 365

    async def test_description_based_excluded_by_tracked_name(self, session: AsyncSession):
        """If a subscription already exists with a matching merchant-key name,
        the detector must not re-surface it from description scan."""
        acc, cat = await _seed_setup(session)
        today = datetime.date(2026, 4, 1)
        for months_back in (0, 1, 2):
            await _add_expense(
                session,
                account_id=acc,
                category_id=cat,
                payee_id=None,
                amount=Decimal("28.99"),
                date=today - datetime.timedelta(days=30 * months_back),
                description="Disney Plus /Hoofddorp",
            )
        svc = SubscriptionService(session)
        # Pre-existing subscription with same merchant-key name
        await svc.create(
            SubscriptionCreate(
                name="DISNEY PLUS",
                amount=Decimal("28.99"),
                cadence_days=30,
            )
        )
        candidates = await svc.detect_candidates(today=today)
        assert candidates == []

    async def test_create_from_candidate_tracks_it(self, session: AsyncSession):
        acc, cat = await _seed_setup(session)
        payee = await _add_payee(session, "Netflix")
        today = datetime.date(2026, 4, 1)
        for months_back in (0, 1, 2):
            await _add_expense(
                session,
                account_id=acc,
                category_id=cat,
                payee_id=payee.id,
                amount=Decimal("49.99"),
                date=today - datetime.timedelta(days=30 * months_back),
            )
        svc = SubscriptionService(session)
        candidates = await svc.detect_candidates(today=today)
        assert len(candidates) == 1
        sub = await svc.create_from_candidate(candidates[0])
        assert sub.payee_id == payee.id
        assert sub.name == "Netflix"

        # A second detector run should now exclude it
        candidates2 = await svc.detect_candidates(today=today)
        assert candidates2 == []


# ── Renewals ─────────────────────────────────────────────────────────────────


class TestDismiss:
    async def test_dismiss_hides_payee_candidate(self, session: AsyncSession):
        acc, cat = await _seed_setup(session)
        payee = await _add_payee(session, "Tax")
        today = datetime.date(2026, 4, 1)
        for months_back in (0, 1, 2):
            await _add_expense(
                session,
                account_id=acc,
                category_id=cat,
                payee_id=payee.id,
                amount=Decimal("5"),
                date=today - datetime.timedelta(days=30 * months_back),
            )
        svc = SubscriptionService(session)
        candidates = await svc.detect_candidates(today=today)
        assert len(candidates) == 1
        await svc.dismiss_candidate(candidates[0])
        assert await svc.detect_candidates(today=today) == []

    async def test_dismiss_hides_description_candidate(self, session: AsyncSession):
        acc, cat = await _seed_setup(session)
        today = datetime.date(2026, 4, 1)
        for months_back in (0, 1, 2):
            await _add_expense(
                session,
                account_id=acc,
                category_id=cat,
                payee_id=None,
                amount=Decimal("5"),
                date=today - datetime.timedelta(days=30 * months_back),
                description="INTERNAL TRANSFER /X",
            )
        svc = SubscriptionService(session)
        candidates = await svc.detect_candidates(today=today)
        assert len(candidates) == 1
        await svc.dismiss_candidate(candidates[0])
        assert await svc.detect_candidates(today=today) == []

    async def test_dismiss_is_idempotent(self, session: AsyncSession):
        acc, cat = await _seed_setup(session)
        payee = await _add_payee(session, "Tax")
        today = datetime.date(2026, 4, 1)
        for months_back in (0, 1, 2):
            await _add_expense(
                session,
                account_id=acc,
                category_id=cat,
                payee_id=payee.id,
                amount=Decimal("5"),
                date=today - datetime.timedelta(days=30 * months_back),
            )
        svc = SubscriptionService(session)
        cands = await svc.detect_candidates(today=today)
        await svc.dismiss_candidate(cands[0])
        await svc.dismiss_candidate(cands[0])  # second call must not raise
        assert len(await svc.list_dismissed()) == 1

    async def test_undismiss_restores_candidate(self, session: AsyncSession):
        acc, cat = await _seed_setup(session)
        payee = await _add_payee(session, "Tax")
        today = datetime.date(2026, 4, 1)
        for months_back in (0, 1, 2):
            await _add_expense(
                session,
                account_id=acc,
                category_id=cat,
                payee_id=payee.id,
                amount=Decimal("5"),
                date=today - datetime.timedelta(days=30 * months_back),
            )
        svc = SubscriptionService(session)
        cand = (await svc.detect_candidates(today=today))[0]
        await svc.dismiss_candidate(cand)
        [dismissed] = await svc.list_dismissed()
        assert await svc.undismiss(dismissed.id) is True
        assert len(await svc.detect_candidates(today=today)) == 1


class TestRenewals:
    async def test_upcoming_within_30_days(self, session: AsyncSession):
        svc = SubscriptionService(session)
        today = datetime.date(2026, 4, 1)
        a = await svc.create(SubscriptionCreate(name="Soon", amount=Decimal("10"), cadence_days=30))
        b = await svc.create(SubscriptionCreate(name="Far", amount=Decimal("10"), cadence_days=30))
        await svc.update(
            a.id, SubscriptionUpdate(next_expected_at=today + datetime.timedelta(days=7))
        )
        await svc.update(
            b.id, SubscriptionUpdate(next_expected_at=today + datetime.timedelta(days=45))
        )
        upcoming = await svc.upcoming_renewals(today=today)
        assert len(upcoming) == 1
        assert upcoming[0].name == "Soon"
        assert upcoming[0].days_away == 7

    async def test_muted_and_cancelled_excluded(self, session: AsyncSession):
        svc = SubscriptionService(session)
        today = datetime.date(2026, 4, 1)
        sub = await svc.create(
            SubscriptionCreate(
                name="X",
                amount=Decimal("10"),
                cadence_days=30,
                next_expected_at=today + datetime.timedelta(days=5),
            )
        )
        await svc.cancel(sub.id, today=today)
        upcoming = await svc.upcoming_renewals(today=today)
        assert upcoming == []


# ── Category-driven subscription flow ────────────────────────────────────────


class TestCategoryDriven:
    async def test_detector_excludes_tx_under_subscriptions_tree(self, session: AsyncSession):
        acc, _ = await _seed_setup(session)
        from kaleta.services import CategoryService

        cat_svc = CategoryService(session)
        await cat_svc.ensure_subscriptions_root_and_children()
        children = await cat_svc.list_subscription_children()
        monthly_cat = next(c for c in children if c.name == "Streaming")

        payee = await _add_payee(session, "Netflix")
        today = datetime.date(2026, 4, 1)
        for months_back in (0, 1, 2, 3):
            tx_date = today - datetime.timedelta(days=30 * months_back)
            await _add_expense(
                session,
                account_id=acc,
                category_id=monthly_cat.id,
                payee_id=payee.id,
                amount=Decimal("49.99"),
                date=tx_date,
                description=f"netflix-{months_back}",
            )
        svc = SubscriptionService(session)
        candidates = await svc.detect_candidates(today=today)
        # Transactions are under the Subscriptions tree already — not a candidate.
        assert candidates == []

    async def test_create_from_candidate_recategorises_history(self, session: AsyncSession):
        acc, cat = await _seed_setup(session)
        from kaleta.services import CategoryService

        cat_svc = CategoryService(session)
        await cat_svc.ensure_subscriptions_root_and_children()
        children = await cat_svc.list_subscription_children()
        monthly_cat = next(c for c in children if c.name == "Streaming")

        payee = await _add_payee(session, "Spotify")
        today = datetime.date(2026, 4, 1)
        for months_back in (0, 1, 2):
            await _add_expense(
                session,
                account_id=acc,
                category_id=cat,
                payee_id=payee.id,
                amount=Decimal("19.99"),
                date=today - datetime.timedelta(days=30 * months_back),
                description=f"spotify-{months_back}",
            )
        svc = SubscriptionService(session)
        candidates = await svc.detect_candidates(today=today)
        assert len(candidates) == 1
        sub = await svc.create_from_candidate(
            candidates[0], sub_category_id=monthly_cat.id, today=today
        )
        assert sub.category_id == monthly_cat.id
        # Historical tx should now sit under the Monthly sub-category.
        from sqlalchemy import select

        from kaleta.models.transaction import Transaction

        result = await session.execute(
            select(Transaction.category_id).where(Transaction.payee_id == payee.id)
        )
        categories_after = {row[0] for row in result.all()}
        assert categories_after == {monthly_cat.id}

    async def test_subscription_transactions_grouped(self, session: AsyncSession):
        acc, _ = await _seed_setup(session)
        from kaleta.services import CategoryService

        cat_svc = CategoryService(session)
        await cat_svc.ensure_subscriptions_root_and_children()
        children = await cat_svc.list_subscription_children()
        monthly_cat = next(c for c in children if c.name == "Streaming")
        yearly_cat = next(c for c in children if c.name == "Music & audio")

        netflix = await _add_payee(session, "Netflix")
        disney = await _add_payee(session, "Disney Plus")
        today = datetime.date(2026, 4, 20)
        await _add_expense(
            session,
            account_id=acc,
            category_id=monthly_cat.id,
            payee_id=netflix.id,
            amount=Decimal("49.99"),
            date=today - datetime.timedelta(days=5),
            description="netflix",
        )
        await _add_expense(
            session,
            account_id=acc,
            category_id=yearly_cat.id,
            payee_id=disney.id,
            amount=Decimal("229.90"),
            date=today - datetime.timedelta(days=10),
            description="disney",
        )
        svc = SubscriptionService(session)
        groups = await svc.subscription_transactions_grouped(today=today)
        names = {g.category_name for g in groups}
        assert names == {"Streaming", "Music & audio"}
        monthly_group = next(g for g in groups if g.category_name == "Streaming")
        assert monthly_group.merchants[0].label == "Netflix"
        assert monthly_group.merchants[0].total_spent == Decimal("49.99")


class TestSubscriptionViewHelpers:
    def test_build_notes_preview_truncates_long_single_line(self) -> None:
        preview = build_notes_preview("x" * 100)
        assert preview.can_toggle is True
        assert preview.preview_text.endswith("…")
        assert len(preview.preview_text) <= 81

    def test_build_notes_preview_keeps_short_notes(self) -> None:
        preview = build_notes_preview("Short note")
        assert preview.can_toggle is False
        assert preview.preview_text == "Short note"

    def test_category_group_monthly_total(self) -> None:
        group = SubscriptionCategoryGroup(
            category_id=1,
            category_name="Streaming",
            merchants=(
                SubscriptionMerchantRow(label="A", total_spent=Decimal("10.00"), charges=1),
                SubscriptionMerchantRow(label="B", total_spent=Decimal("5.50"), charges=2),
            ),
        )
        assert category_group_monthly_total(group) == Decimal("15.50")

    def test_parse_subscription_form_rejects_empty_name(self) -> None:
        with pytest.raises(SubscriptionFormError, match="Name required"):
            parse_subscription_form(
                name="  ",
                amount_value=10,
                cadence_value=30,
                first_seen_value="",
                next_expected_value="",
                category_id_value=None,
                url_value="",
                notes_value="",
                auto_renew=True,
            )

    def test_parse_subscription_form_builds_payload(self) -> None:
        payload = parse_subscription_form(
            name=" Netflix ",
            amount_value="49.99",
            cadence_value=30,
            first_seen_value="2024-01-01",
            next_expected_value="2024-02-01",
            category_id_value=3,
            url_value="https://example.com",
            notes_value=" family plan ",
            auto_renew=False,
        )
        assert payload.name == "Netflix"
        assert payload.amount == Decimal("49.99")
        assert payload.category_id == 3
        assert payload.url == "https://example.com"
        assert payload.notes == "family plan"
        assert payload.auto_renew is False


def test_suggest_purpose_index_maps_known_merchants() -> None:
    """Covers: KAL-SUB-008

    A curated merchant map proposes a purpose; an unknown merchant proposes none.
    """
    assert suggest_purpose_index("NETFLIX /AMSTERDAM") == PURPOSE_STREAMING
    assert suggest_purpose_index("Spotify P34324") == PURPOSE_MUSIC
    assert suggest_purpose_index("YouTube Music") == PURPOSE_MUSIC
    assert suggest_purpose_index("Orange Polska") == PURPOSE_PHONE
    assert suggest_purpose_index("Biedronka 1234") is None
    assert suggest_purpose_index("") is None
    assert suggest_purpose_index(None) is None


def test_purpose_child_index_map_resolves_children_by_name() -> None:
    """Covers: KAL-SUB-008

    The purpose index resolves to the tree child carrying that purpose's name;
    a renamed child matches nothing and is absent.
    """
    children = [
        Category(id=10 + i, name=name, type=CategoryType.EXPENSE)
        for i, name in enumerate(SUBSCRIPTION_PURPOSE_CHILDREN)
    ]
    children.append(Category(id=99, name="My own thing", type=CategoryType.EXPENSE))

    index_map = SubscriptionService.purpose_child_index_map(children)

    # Streaming is index 0, Music & audio index 1 — aligned with the tuple.
    assert index_map[PURPOSE_STREAMING] == 10
    assert index_map[PURPOSE_MUSIC] == 11
    # The renamed child is not mapped to any purpose.
    assert 99 not in index_map.values()


def _form(cadence_value: object) -> SubscriptionCreate:
    return parse_subscription_form(
        name="Domain renewal",
        amount_value="120.00",
        cadence_value=cadence_value,
        first_seen_value="",
        next_expected_value="",
        category_id_value=None,
        url_value="",
        notes_value="",
        auto_renew=True,
    )


class TestParseFormCadence:
    """The dialog's ``ui.number`` hands the parser a float once it was touched.

    ``subscription-cadence-float-parse``: ``int("365.0")`` used to raise, so a
    cadence could not be changed from the UI at all.
    """

    def test_parse_form_accepts_float_cadence(self) -> None:
        """Covers: KAL-SUB-011"""
        assert _form(365.0).cadence_days == 365

    @pytest.mark.parametrize("value", ["365", "365.0", "365,0", " 365 ", Decimal("365.00")])
    def test_parse_form_accepts_numeric_string_cadence(self, value: object) -> None:
        assert _form(value).cadence_days == 365

    @pytest.mark.parametrize("value", [365.5, "365,5"])
    def test_parse_form_rejects_fractional_cadence(self, value: object) -> None:
        with pytest.raises(SubscriptionFormError) as caught:
            _form(value)
        assert caught.value.message_key == "errors.subscription.cadence_whole_days"

    @pytest.mark.parametrize("value", ["abc", True, float("nan"), float("inf")])
    def test_parse_form_rejects_non_numeric_cadence(self, value: object) -> None:
        with pytest.raises(SubscriptionFormError) as caught:
            _form(value)
        assert caught.value.message_key == "errors.subscription.cadence_whole_days"
        assert caught.value.message == "Cadence must be a whole number of days."

    @pytest.mark.parametrize("value", [0, 401, "0", 401.0])
    def test_parse_form_rejects_out_of_range_cadence(self, value: object) -> None:
        with pytest.raises(SubscriptionFormError) as caught:
            _form(value)
        assert caught.value.message_key == "errors.subscription.cadence_range"
        assert caught.value.params == {"min": 1, "max": 400}

    @pytest.mark.parametrize("value", [1, 400])
    def test_parse_form_accepts_the_bounds(self, value: int) -> None:
        assert _form(value).cadence_days == value

    @pytest.mark.parametrize("value", [None, ""])
    def test_parse_form_default_cadence(self, value: object) -> None:
        assert _form(value).cadence_days == 30

    def test_parse_form_error_is_a_validation_error(self) -> None:
        """The dialog's toast resolves ``message_key`` only on a ``KaletaError``."""
        with pytest.raises(ValidationError):
            _form("abc")


# ── Next charge on the calendar (payment-calendar-accuracy) ──────────────────


def _candidate(*, next_expected: datetime.date, account_id: int | None) -> DetectorCandidate:
    return DetectorCandidate(
        payee_id=None,
        payee_name="Streamio",
        amount=Decimal("29.99"),
        cadence_days=30,
        occurrences=3,
        first_seen_at=datetime.date(2025, 11, 1),
        last_seen_at=datetime.date(2025, 12, 31),
        next_expected_at=next_expected,
        account_id=account_id,
    )


class TestNextChargeOnTheCalendar:
    """A monthly charge stays on its day of the month, however far it is walked.

    Thirty-day steps from 31.01.2026 would land on 27.12.2026; the calendar
    rule keeps the 31st, clamped to a shorter month's end.
    """

    async def test_track_walks_to_the_same_day_of_the_month(self, session: AsyncSession):
        svc = SubscriptionService(session)
        sub = await svc.create_from_candidate(
            _candidate(next_expected=datetime.date(2026, 1, 31), account_id=None),
            today=datetime.date(2026, 12, 16),
        )
        assert sub.next_expected_at == datetime.date(2026, 12, 31)

    async def test_track_clamps_to_a_short_months_end(self, session: AsyncSession):
        svc = SubscriptionService(session)
        sub = await svc.create_from_candidate(
            _candidate(next_expected=datetime.date(2026, 1, 31), account_id=None),
            today=datetime.date(2026, 11, 16),
        )
        assert sub.next_expected_at == datetime.date(2026, 11, 30)

    async def test_track_keeps_a_future_next_expected(self, session: AsyncSession):
        svc = SubscriptionService(session)
        sub = await svc.create_from_candidate(
            _candidate(next_expected=datetime.date(2026, 12, 20), account_id=None),
            today=datetime.date(2026, 12, 16),
        )
        assert sub.next_expected_at == datetime.date(2026, 12, 20)

    async def test_plan_starts_on_the_same_day_of_the_month(self, session: AsyncSession):
        acc, _cat = await _seed_setup(session)
        planned = await SubscriptionService(session).create_planned_from_candidate(
            _candidate(next_expected=datetime.date(2026, 1, 31), account_id=acc),
            today=datetime.date(2026, 12, 16),
        )
        assert planned.start_date == datetime.date(2026, 12, 31)

    async def test_create_projects_from_first_seen_onto_its_day(self, session: AsyncSession):
        today = datetime.date.today()
        sub = await SubscriptionService(session).create(
            SubscriptionCreate(
                name="Gym",
                amount=Decimal("120"),
                cadence_days=30,
                first_seen_at=datetime.date(2023, 1, 8),
            )
        )
        assert sub.next_expected_at is not None
        assert sub.next_expected_at.day == 8
        assert today < sub.next_expected_at <= today + datetime.timedelta(days=31)

    async def test_reactivate_projects_from_first_seen_onto_its_day(self, session: AsyncSession):
        today = datetime.date.today()
        svc = SubscriptionService(session)
        sub = await svc.create(
            SubscriptionCreate(
                name="Gym",
                amount=Decimal("120"),
                cadence_days=30,
                first_seen_at=datetime.date(2023, 1, 8),
            )
        )
        await svc.cancel(sub.id, today=today)
        restored = await svc.reactivate(sub.id)
        assert restored is not None
        assert restored.next_expected_at is not None
        assert restored.next_expected_at.day == 8
        assert today < restored.next_expected_at <= today + datetime.timedelta(days=31)


class TestAdvanceOnCharges:
    """A charge moves a subscription on only when it is that subscription's charge."""

    async def _sub(self, session: AsyncSession, *, payee_id: int | None):
        return await SubscriptionService(session).create(
            SubscriptionCreate(
                name="Streamio",
                amount=Decimal("29.99"),
                cadence_days=30,
                payee_id=payee_id,
                first_seen_at=datetime.date(2026, 10, 8),
                next_expected_at=datetime.date(2026, 12, 8),
            )
        )

    def _charge(self, acc: int, *, payee_id: int | None, description: str) -> Transaction:
        return Transaction(
            account_id=acc,
            payee_id=payee_id,
            type=TransactionType.EXPENSE,
            amount=Decimal("-29.99"),
            date=datetime.date(2026, 12, 9),
            description=description,
            is_internal_transfer=False,
        )

    async def test_a_subscription_with_a_payee_takes_only_that_payees_charge(
        self, session: AsyncSession
    ):
        acc, _cat = await _seed_setup(session)
        payee = await _add_payee(session, "Streamio")
        other = await _add_payee(session, "Inny sklep")
        sub = await self._sub(session, payee_id=payee.id)
        svc = SubscriptionService(session)

        stranger = self._charge(acc, payee_id=other.id, description="STREAMIO")
        assert await svc.advance_on_charges([stranger]) == 0
        assert sub.next_expected_at == datetime.date(2026, 12, 8)

        own = self._charge(acc, payee_id=payee.id, description="karta 1234")
        assert await svc.advance_on_charges([own]) == 1
        assert sub.last_seen_at == datetime.date(2026, 12, 9)
        assert sub.next_expected_at == datetime.date(2027, 1, 8)

    async def test_without_a_payee_the_description_names_the_merchant(self, session: AsyncSession):
        acc, _cat = await _seed_setup(session)
        sub = await self._sub(session, payee_id=None)
        svc = SubscriptionService(session)

        unrelated = self._charge(acc, payee_id=None, description="Piekarnia")
        assert await svc.advance_on_charges([unrelated]) == 0

        named = self._charge(acc, payee_id=None, description="STREAMIO")
        assert await svc.advance_on_charges([named]) == 1
        assert sub.next_expected_at == datetime.date(2027, 1, 8)
