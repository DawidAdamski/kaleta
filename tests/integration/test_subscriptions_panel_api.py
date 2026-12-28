# SPDX-License-Identifier: AGPL-3.0-or-later
"""The API of the Subscriptions panel: one read, the tree set-up, and the actions.

Covers: KAL-SUB-002, KAL-SUB-004, KAL-SUB-005, KAL-SUB-006, KAL-SUB-007,
KAL-SUB-008, KAL-SUB-012, KAL-REC-001, KAL-REC-002, KAL-REC-003
"""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.models.account import Account, AccountType
from kaleta.models.category import Category, CategoryType
from kaleta.models.payee import Payee
from kaleta.models.planned_transaction import PlannedTransaction
from kaleta.models.subscription import Subscription, SubscriptionStatus
from kaleta.models.transaction import Transaction, TransactionType
from kaleta.services import CategoryService
from kaleta.services.planned_transaction_service import PlannedTransactionService
from kaleta.services.subscription_service import SubscriptionService
from tests.integration.browser_sessions import Browser, World

BASE = "/api/v1/subscriptions"
TODAY = datetime.date.today()


def _error(response: Any) -> dict[str, Any]:
    error: dict[str, Any] = response.json()["error"]
    return error


async def _tree(session: AsyncSession) -> dict[str, int]:
    categories = CategoryService(session)
    await categories.ensure_subscriptions_root_and_children()
    return {c.name: c.id for c in await categories.list_subscription_children()}


async def _account(session: AsyncSession) -> Account:
    account = Account(name="Konto", type=AccountType.CHECKING, opening_balance=Decimal("0"))
    session.add(account)
    await session.flush()
    return account


async def _monthly_charges(
    session: AsyncSession, name: str, amount: str, *, payee: bool = True
) -> tuple[Account, Payee | None]:
    """Three charges of ``amount``, a month apart, the last today."""
    account = await _account(session)
    found = Payee(name=name) if payee else None
    if found is not None:
        session.add(found)
        await session.flush()
    for months_back in range(3):
        session.add(
            Transaction(
                account_id=account.id,
                payee_id=found.id if found is not None else None,
                amount=-Decimal(amount),
                type=TransactionType.EXPENSE,
                date=TODAY - datetime.timedelta(days=30 * months_back),
                description=name,
            )
        )
    await session.commit()
    return account, found


async def _panel(api_client: AsyncClient, **params: Any) -> dict[str, Any]:
    response = await api_client.get(f"{BASE}/panel", params=params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _candidate(panel: dict[str, Any], name: str) -> dict[str, Any]:
    [found] = [c for c in panel["candidates"] if c["name"] == name]
    return found


async def _subscription(api_client: AsyncClient, **body: Any) -> dict[str, Any]:
    created = await api_client.post(f"{BASE}/", json=body)
    assert created.status_code == 201, created.text
    sub: dict[str, Any] = created.json()
    return sub


# ── The read ────────────────────────────────────────────────────────────────


async def test_the_panel_lists_totals_sections_and_what_may_be_done(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-SUB-002, KAL-SUB-004

    Netflix 49.99 monthly and Domain 120.00 yearly make 59.99 a month; a
    cancelled one is in its own section and counts for nothing.
    """
    await _tree(session)
    netflix = await _subscription(
        api_client, name="Netflix", amount="49.99", cadence_days=30, notes="Plan\nrodzinny"
    )
    await _subscription(api_client, name="Domain", amount="120.00", cadence_days=365)
    old = await _subscription(api_client, name="Tidal", amount="19.99", cadence_days=45)
    await api_client.post(f"{BASE}/{old['id']}/cancel")

    panel = await _panel(api_client)

    assert panel["totals"] == {
        "active_count": 2,
        "monthly_total": "59.99",
        "yearly_total": "719.88",
    }
    assert [s["name"] for s in panel["current"]] == ["Domain", "Netflix"]
    assert [s["name"] for s in panel["cancelled"]] == ["Tidal"]
    domain, active = panel["current"]
    assert (domain["cadence_kind"], active["cadence_kind"]) == ("yearly", "monthly")
    assert panel["cancelled"][0]["cadence_kind"] == "days"
    assert (active["can_mute"], active["can_cancel"], active["can_reactivate"]) == (
        True,
        True,
        False,
    )
    gone = panel["cancelled"][0]
    assert (gone["can_mute"], gone["can_cancel"], gone["can_reactivate"]) == (False, False, True)
    assert (active["notes_preview"], active["notes_fold"]) == ("Plan rodzinny", True)
    assert active["id"] == netflix["id"]
    assert panel["window_days"] == 730
    assert panel["tree_ready"] is True


async def test_the_panel_lists_renewals_of_the_next_30_days(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-SUB-001"""
    soon = (TODAY + datetime.timedelta(days=3)).isoformat()
    late = (TODAY + datetime.timedelta(days=40)).isoformat()
    await _subscription(api_client, name="Netflix", amount="49.99", next_expected_at=soon)
    await _subscription(api_client, name="Domain", amount="120.00", next_expected_at=late)

    panel = await _panel(api_client)

    assert [(r["name"], r["expected_at"], r["days_away"]) for r in panel["renewals"]] == [
        ("Netflix", soon, 3)
    ]


async def test_detected_charges_come_with_a_suggested_purpose(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-REC-001, KAL-SUB-008

    Spotify suggests "Music & audio"; a merchant nobody knows suggests nothing.
    """
    tree = await _tree(session)
    await _monthly_charges(session, "Spotify", "23.99")
    await _monthly_charges(session, "Piekarnia Pod Lipą", "31.00")

    panel = await _panel(api_client)

    spotify = _candidate(panel, "Spotify")
    assert spotify["amount"] == "23.99"
    assert (spotify["cadence_days"], spotify["cadence_kind"]) == (30, "monthly")
    assert spotify["occurrences"] == 3
    assert spotify["suggested_category_id"] == tree["Music & audio"]
    assert spotify["can_plan"] is True
    assert spotify["key"].startswith("payee.")
    assert _candidate(panel, "Piekarnia Pod Lipą")["suggested_category_id"] is None


async def test_charges_under_the_tree_are_grouped_with_their_total(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-SUB-005"""
    tree = await _tree(session)
    account = await _account(session)
    for day, amount in ((2, "49.99"), (32, "49.99")):
        session.add(
            Transaction(
                account_id=account.id,
                category_id=tree["Streaming"],
                amount=-Decimal(amount),
                type=TransactionType.EXPENSE,
                date=TODAY - datetime.timedelta(days=day),
                description="Netflix",
            )
        )
    await session.commit()

    panel = await _panel(api_client)

    [group] = panel["groups"]
    assert (group["category_name"], group["total"]) == ("Streaming", "99.98")
    assert group["merchants"] == [{"label": "NETFLIX", "total_spent": "99.98", "charges": 2}]
    assert panel["root_name"] == "Subscriptions"
    assert [c["label"] for c in panel["categories"]][:2] == ["Cloud & backup", "Fitness & health"]


async def test_the_window_is_bounded(api_client: AsyncClient) -> None:
    """Covers: KAL-REC-001"""
    for days in (0, 1826):
        response = await api_client.get(f"{BASE}/panel", params={"window_days": days})
        assert response.status_code == 422


# ── What settles before the read ────────────────────────────────────────────


async def test_the_panel_settles_a_due_cancellation_first(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-SUB-004"""
    sub = await _subscription(api_client, name="Netflix", amount="49.99")
    row = await session.get(Subscription, sub["id"])
    assert row is not None
    row.cancelled_at = TODAY
    await session.commit()

    panel = await _panel(api_client)

    assert [s["name"] for s in panel["cancelled"]] == ["Netflix"]
    assert panel["totals"]["active_count"] == 0


async def test_a_mute_ends_when_its_cycle_has_passed(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-SUB-012

    Muted for one cycle of 30 days, the subscription is muted until then and
    active again from that day, without anyone reactivating it.
    """
    sub = await _subscription(api_client, name="Siłownia", amount="99.00", cadence_days=30)
    muted = await api_client.post(f"{BASE}/{sub['id']}/mute")
    assert muted.status_code == 200, muted.text
    assert muted.json()["status"] == "muted"
    assert muted.json()["muted_until"] == (TODAY + datetime.timedelta(days=30)).isoformat()

    [listed] = (await _panel(api_client))["current"]
    assert listed["status"] == "muted"

    row = await session.get(Subscription, sub["id"])
    assert row is not None
    row.muted_until = TODAY
    await session.commit()

    [back] = (await _panel(api_client))["current"]
    assert (back["status"], back["muted_until"]) == ("active", None)


async def test_the_scheduler_ends_a_due_mute_too(session: AsyncSession) -> None:
    """Covers: KAL-SUB-012"""
    sub = Subscription(
        name="Siłownia",
        amount=Decimal("99.00"),
        cadence_days=30,
        status=SubscriptionStatus.MUTED,
        muted_until=datetime.date(2026, 5, 1),
    )
    session.add(sub)
    await session.commit()
    service = SubscriptionService(session)

    assert await service.settle_due(today=datetime.date(2026, 4, 30)) == 0
    assert await service.settle_due(today=datetime.date(2026, 5, 1)) == 1
    await session.refresh(sub)
    assert sub.status == SubscriptionStatus.ACTIVE


# ── The tree ────────────────────────────────────────────────────────────────


async def test_reading_the_panel_leaves_an_old_tree_alone(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-SUB-006

    The read says the tree is not ready and changes nothing; the explicit
    set-up adds the purpose children in Polish and retires the empty cadence
    ones, and a second set-up changes nothing more.
    """
    root = Category(name="Subskrypcje", type=CategoryType.EXPENSE, is_subscriptions_root=True)
    session.add(root)
    await session.flush()
    for name in ("Monthly", "Yearly", "Other"):
        session.add(Category(name=name, type=CategoryType.EXPENSE, parent_id=root.id))
    await session.commit()

    panel = await _panel(api_client)
    assert panel["tree_ready"] is False
    assert [c["label"] for c in panel["categories"]] == ["Monthly", "Other", "Yearly"]

    setup = await api_client.post(f"{BASE}/category-tree", json={"language": "pl"})
    assert setup.status_code == 204
    after = await _panel(api_client)
    names = [c["label"] for c in after["categories"]]
    assert after["tree_ready"] is True
    assert "Monthly" not in names and "Yearly" not in names
    assert {"Streaming wideo", "Muzyka i audio", "Other"} <= set(names)

    again = await api_client.post(f"{BASE}/category-tree", json={"language": "pl"})
    assert again.status_code == 204
    assert [c["label"] for c in (await _panel(api_client))["categories"]] == names


async def test_a_family_without_a_tree_gets_one(api_client: AsyncClient) -> None:
    """Covers: KAL-SUB-005"""
    panel = await _panel(api_client)
    assert (panel["tree_ready"], panel["root_name"], panel["categories"]) == (False, None, [])

    assert (await api_client.post(f"{BASE}/category-tree", json={})).status_code == 204
    after = await _panel(api_client)
    assert after["root_name"] == "Subscriptions"
    assert [c["label"] for c in after["categories"]] == [
        "Cloud & backup",
        "Fitness & health",
        "Music & audio",
        "News & reading",
        "Other",
        "Phone & internet",
        "Software & apps",
        "Streaming",
    ]


# ── Candidates ──────────────────────────────────────────────────────────────


async def test_tracking_a_candidate_files_it_and_its_history(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-SUB-003, KAL-SUB-007"""
    tree = await _tree(session)
    _account_row, payee = await _monthly_charges(session, "Spotify", "23.99")
    key = _candidate(await _panel(api_client), "Spotify")["key"]

    tracked = await api_client.post(
        f"{BASE}/candidates/track", json={"key": key, "category_id": tree["Music & audio"]}
    )

    assert tracked.status_code == 201, tracked.text
    sub = tracked.json()
    assert (sub["name"], sub["amount"], sub["category_id"]) == (
        "Spotify",
        "23.99",
        tree["Music & audio"],
    )
    assert payee is not None and sub["payee_id"] == payee.id
    panel = await _panel(api_client)
    assert [c for c in panel["candidates"] if c["name"] == "Spotify"] == []
    [group] = panel["groups"]
    assert (group["category_name"], group["total"]) == ("Music & audio", "71.97")


async def test_a_candidate_that_is_gone_is_404(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-SUB-003"""
    for path in ("track", "plan", "dismiss"):
        response = await api_client.post(
            f"{BASE}/candidates/{path}", json={"key": "payee.999999.24"}
        )
        assert response.status_code == 404, path
        assert _error(response)["message_key"] == "errors.subscription.candidate_gone"


async def test_tracking_under_a_category_outside_the_tree_changes_nothing(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-SUB-003"""
    await _tree(session)
    outside = Category(name="Zakupy", type=CategoryType.EXPENSE)
    session.add(outside)
    await _monthly_charges(session, "Spotify", "23.99")
    key = _candidate(await _panel(api_client), "Spotify")["key"]

    refused = await api_client.post(
        f"{BASE}/candidates/track", json={"key": key, "category_id": outside.id}
    )

    assert refused.status_code == 422
    assert _error(refused)["field"] == "category_id"
    assert _error(refused)["message_key"] == "errors.subscription.category_outside_tree"
    assert (await session.execute(select(Subscription))).scalars().all() == []


async def test_tracking_that_fails_half_way_keeps_nothing(
    api_client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-SUB-007

    The subscription and the re-filed history are one write.
    """
    tree = await _tree(session)
    await _monthly_charges(session, "Spotify", "23.99")
    key = _candidate(await _panel(api_client), "Spotify")["key"]

    async def broken(self: SubscriptionService, **_kwargs: Any) -> int:
        await self.session.flush()
        raise RuntimeError("the database went away")

    monkeypatch.setattr(SubscriptionService, "_recategorise", broken)
    with pytest.raises(RuntimeError):
        await api_client.post(
            f"{BASE}/candidates/track", json={"key": key, "category_id": tree["Music & audio"]}
        )

    session.expire_all()
    assert (await session.execute(select(Subscription))).scalars().all() == []


async def test_planning_a_candidate_links_its_charges(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-REC-002, KAL-REC-003"""
    account, payee = await _monthly_charges(session, "Netflix", "49.99")
    key = _candidate(await _panel(api_client), "Netflix")["key"]

    planned = await api_client.post(f"{BASE}/candidates/plan", json={"key": key})

    assert planned.status_code == 201, planned.text
    plan_id = planned.json()["planned_transaction_id"]
    plan = await session.get(PlannedTransaction, plan_id)
    assert plan is not None
    assert (plan.amount, plan.account_id) == (Decimal("49.99"), account.id)
    assert payee is not None and plan.payee_id == payee.id
    linked = (
        (
            await session.execute(
                select(Transaction).where(Transaction.planned_transaction_id == plan_id)
            )
        )
        .scalars()
        .all()
    )
    assert len(linked) == 3
    assert [c for c in (await _panel(api_client))["candidates"] if c["name"] == "Netflix"] == []


async def test_planning_that_fails_half_way_keeps_nothing(
    api_client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-REC-002"""
    await _monthly_charges(session, "Netflix", "49.99")
    key = _candidate(await _panel(api_client), "Netflix")["key"]

    async def broken(*_args: Any) -> None:
        raise RuntimeError("the database went away")

    monkeypatch.setattr(PlannedTransactionService, "link_history", broken)
    with pytest.raises(RuntimeError):
        await api_client.post(f"{BASE}/candidates/plan", json={"key": key})

    session.expire_all()
    assert (await session.execute(select(PlannedTransaction))).scalars().all() == []


async def test_a_dismissed_candidate_is_not_detected_again(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-REC-001"""
    await _monthly_charges(session, "GAZETA CODZIENNA", "12.50", payee=False)
    candidate = _candidate(await _panel(api_client), "GAZETA CODZIENNA")
    assert candidate["key"].startswith("merchant.")
    assert "GAZETA" not in candidate["key"]

    dismissed = await api_client.post(f"{BASE}/candidates/dismiss", json={"key": candidate["key"]})

    assert dismissed.status_code == 204
    names = [c["name"] for c in (await _panel(api_client))["candidates"]]
    assert "GAZETA CODZIENNA" not in names


# ── Status ──────────────────────────────────────────────────────────────────


async def test_only_an_active_subscription_is_muted_or_cancelled(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-SUB-004"""
    sub = await _subscription(api_client, name="Netflix", amount="49.99")
    url = f"{BASE}/{sub['id']}"
    assert (await api_client.post(f"{url}/reactivate")).status_code == 409
    assert (await api_client.post(f"{url}/mute")).status_code == 200
    for action in ("mute", "cancel"):
        refused = await api_client.post(f"{url}/{action}")
        assert refused.status_code == 409, action
        assert _error(refused)["message_key"] == "errors.subscription.not_active"
    assert (await api_client.post(f"{url}/reactivate")).json()["status"] == "active"


async def test_a_missing_subscription_is_404(api_client: AsyncClient) -> None:
    """Covers: KAL-SUB-007"""
    missing = f"{BASE}/999999"
    for response in (
        await api_client.post(f"{missing}/mute"),
        await api_client.get(f"{missing}/refile", params={"category_id": 1}),
        await api_client.post(f"{missing}/refile", json={"category_id": 1}),
    ):
        assert response.status_code == 404
        assert _error(response)["message_key"] == "errors.subscription.not_found"


# ── Re-filing ───────────────────────────────────────────────────────────────


async def test_a_dry_run_counts_then_the_refile_moves(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-SUB-007"""
    tree = await _tree(session)
    await _monthly_charges(session, "Kinoteka", "19.99", payee=False)
    sub = await _subscription(api_client, name="Kinoteka", amount="19.99")
    url = f"{BASE}/{sub['id']}/refile"

    counted = await api_client.get(url, params={"category_id": tree["Streaming"]})
    assert counted.json() == {"charges": 3}
    assert [g["category_name"] for g in (await _panel(api_client))["groups"]] == []

    moved = await api_client.post(url, json={"category_id": tree["Streaming"]})
    assert moved.json() == {"charges": 3}
    [group] = (await _panel(api_client))["groups"]
    assert (group["category_name"], group["total"]) == ("Streaming", "59.97")
    again = await api_client.get(url, params={"category_id": tree["Streaming"]})
    assert again.json() == {"charges": 0}


async def test_a_refile_outside_the_tree_is_refused(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-SUB-007"""
    await _tree(session)
    outside = Category(name="Zakupy", type=CategoryType.EXPENSE)
    session.add(outside)
    await session.commit()
    sub = await _subscription(api_client, name="Kinoteka", amount="19.99")
    url = f"{BASE}/{sub['id']}/refile"

    for response in (
        await api_client.get(url, params={"category_id": outside.id}),
        await api_client.post(url, json={"category_id": outside.id}),
    ):
        assert response.status_code == 422
        assert _error(response)["field"] == "category_id"
    assert (await api_client.get(f"{BASE}/{sub['id']}")).json()["category_id"] is None


# ── The form's rules ────────────────────────────────────────────────────────


async def test_the_form_is_cleaned_up_on_the_server(api_client: AsyncClient) -> None:
    """Covers: KAL-SUB-011

    A name is trimmed, an empty URL or note is none, an empty cadence is 30,
    and 365.0 is a whole number of days.
    """
    created = await _subscription(
        api_client, name="  Netflix  ", amount="49.99", cadence_days="", url=" ", notes="  "
    )
    assert (created["name"], created["url"], created["notes"], created["cadence_days"]) == (
        "Netflix",
        None,
        None,
        30,
    )
    edited = await api_client.put(f"{BASE}/{created['id']}", json={"cadence_days": 365.0})
    assert edited.json()["cadence_days"] == 365


@pytest.mark.parametrize(
    ("body", "field", "key"),
    [
        ({"name": "   "}, "name", "errors.subscription.name_required"),
        ({"cadence_days": 1.5}, "cadence_days", "errors.subscription.cadence_whole_days"),
        ({"cadence_days": 401}, "cadence_days", "errors.subscription.cadence_range"),
        ({"amount": "0"}, "amount", "errors.field.above"),
        ({"payee_id": 999_999}, "payee_id", "errors.subscription.payee_not_found"),
    ],
)
async def test_a_refusal_names_its_field(
    api_client: AsyncClient, body: dict[str, Any], field: str, key: str
) -> None:
    """Covers: KAL-SUB-011"""
    refused = await api_client.post(f"{BASE}/", json={"name": "Netflix", "amount": "49.99", **body})
    assert refused.status_code == 422
    assert (_error(refused)["field"], _error(refused)["message_key"]) == (field, key)


async def test_an_edit_cannot_clear_what_a_subscription_needs(api_client: AsyncClient) -> None:
    """Covers: KAL-SUB-011"""
    sub = await _subscription(api_client, name="Netflix", amount="49.99")
    for field in ("name", "amount", "cadence_days", "auto_renew"):
        refused = await api_client.put(f"{BASE}/{sub['id']}", json={field: None})
        assert refused.status_code == 422, field
        assert (_error(refused)["field"], _error(refused)["message_key"]) == (
            field,
            "errors.field.required",
        )


async def test_an_edit_of_some_fields_keeps_the_payee(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-SUB-007

    Only the fields sent change: an edit of the category leaves the payee, so
    the dry run still finds the payee's charges.
    """
    tree = await _tree(session)
    _account_row, payee = await _monthly_charges(session, "Spotify", "23.99")
    assert payee is not None
    sub = await _subscription(api_client, name="Spotify", amount="23.99", payee_id=payee.id)

    edited = await api_client.put(
        f"{BASE}/{sub['id']}", json={"category_id": tree["Music & audio"]}
    )

    assert edited.json()["payee_id"] == payee.id
    counted = await api_client.get(
        f"{BASE}/{sub['id']}/refile", params={"category_id": tree["Music & audio"]}
    )
    assert counted.json() == {"charges": 3}


@pytest.mark.parametrize(
    ("stored", "given"), [(None, 730), (0, 730), (365, 365), ("90", 90), (9999, 1825)]
)
async def test_the_session_says_how_far_back_the_detector_looks(
    world: World, stored: object, given: int
) -> None:
    """Covers: KAL-REC-001 — Settings keeps the window with the browser."""
    laptop: Browser = world.new_browser()
    await laptop.sign_in(world.kowalscy)
    laptop.bucket["subscriptions_detector_days"] = stored
    body = (await laptop.http.get("/api/v1/session")).json()
    assert body["subscriptions_detector_days"] == given


# ── Who may ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", f"{BASE}/panel"),
        ("POST", f"{BASE}/category-tree"),
        ("POST", f"{BASE}/candidates/track"),
        ("POST", f"{BASE}/candidates/plan"),
        ("POST", f"{BASE}/candidates/dismiss"),
        ("POST", f"{BASE}/1/mute"),
        ("GET", f"{BASE}/1/refile?category_id=1"),
        ("POST", f"{BASE}/1/refile"),
    ],
)
async def test_nobody_gets_in_without_signing_in(
    api_client_unauth: AsyncClient, method: str, path: str
) -> None:
    """Covers: KAL-SUB-001"""
    body = {"key": "payee.1.1", "category_id": 1} if method == "POST" else None
    assert (await api_client_unauth.request(method, path, json=body)).status_code == 401


async def test_subscriptions_of_another_family_are_not_there(world: World) -> None:
    """Covers: KAL-SUB-001"""
    http = world.new_browser().http
    for family in (world.kowalscy, world.nowakowie):
        await world.new_browser().sign_in(family)
    ours = {"Authorization": f"Bearer {await world.kowalscy.bearer_token()}"}
    theirs = {"Authorization": f"Bearer {await world.nowakowie.bearer_token()}"}
    await http.post(f"{BASE}/category-tree", json={}, headers=theirs)
    created = await http.post(
        f"{BASE}/", json={"name": "Netflix Nowaków", "amount": "49.99"}, headers=theirs
    )
    sub_id = created.json()["id"]
    their_panel = (await http.get(f"{BASE}/panel", headers=theirs)).json()
    category_id = their_panel["categories"][0]["id"]

    assert (await http.get(f"{BASE}/panel", headers=ours)).json()["current"] == []
    for response in (
        await http.post(f"{BASE}/{sub_id}/mute", headers=ours),
        await http.get(
            f"{BASE}/{sub_id}/refile", params={"category_id": category_id}, headers=ours
        ),
        await http.post(f"{BASE}/{sub_id}/refile", json={"category_id": category_id}, headers=ours),
    ):
        assert response.status_code == 404
    [kept] = (await http.get(f"{BASE}/panel", headers=theirs)).json()["current"]
    assert (kept["status"], kept["category_id"]) == ("active", None)
