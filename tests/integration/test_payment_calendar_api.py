# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/payment-calendar``: the month the calendar draws, and posting from it.

The Payment Calendar's page computed its days, its totals and what is late by
itself; the month endpoint answers with them now, and posting, linking and
"Post all due" are routes. Dates are relative to the server's today, because
"late" and "can be posted" are.
"""

from __future__ import annotations

import calendar
import datetime
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ConflictError
from kaleta.models.transaction import Transaction
from kaleta.schemas.subscription import SubscriptionCreate
from kaleta.services import SubscriptionService
from kaleta.services.payment_calendar_service import PaymentCalendarService
from kaleta.services.planned_transaction_service import PlannedTransactionService
from tests.integration.browser_sessions import Browser, World
from tests.integration.conftest import (
    create_account,
    create_category,
    create_payee,
    transaction_payload,
)

BASE = "/api/v1/payment-calendar"
PLANNED = "/api/v1/planned-transactions"
TODAY = datetime.date.today()
FIRST = TODAY.replace(day=1)
#: Five days before the first of this month: late, and inside the 30-day window the
#: calendar counts back from the first of the month it shows.
LATE = FIRST - datetime.timedelta(days=5)
#: Five days ago: inside the 30-day window "Post all due" counts back from today.
#: Not LATE: from the 26th of a month on, five days before the 1st is over 30 days ago.
RECENT = TODAY - datetime.timedelta(days=5)
#: The 10th of next month: nothing there can be late or posted yet.
AHEAD = (FIRST + datetime.timedelta(days=32)).replace(day=10)


async def _plan(client: AsyncClient, account_id: int, **changes: Any) -> int:
    body: dict[str, Any] = {
        "name": "Czynsz",
        "amount": "1830.00",
        "type": "expense",
        "account_id": account_id,
        "frequency": "once",
        "start_date": AHEAD.isoformat(),
    }
    created = await client.post(f"{PLANNED}/", json=body | changes)
    assert created.status_code == 201, created.text
    return int(created.json()["id"])


async def _month(client: AsyncClient, **query: Any) -> dict[str, Any]:
    response = await client.get(f"{BASE}/month", params=query)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _day(month: dict[str, Any], date: datetime.date) -> dict[str, Any]:
    day: dict[str, Any] = next(d for d in month["days"] if d["date"] == date.isoformat())
    return day


async def _ledger_rows(session: AsyncSession) -> int:
    return int((await session.execute(select(func.count(Transaction.id)))).scalar_one())


async def test_each_day_says_what_it_comes_to(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-PLN-027 — the day's figures count its subscription charges."""
    account = (await create_account(api_client, name="Konto Główne"))["id"]
    await _plan(api_client, account, name="Pensja", amount="5400.00", type="income")
    await _plan(api_client, account)
    await _plan(api_client, account, name="Na oszczędności", amount="500.00", type="transfer")
    await SubscriptionService(session).create(
        SubscriptionCreate(
            name="iCloud 200 GB", amount=Decimal("12.99"), cadence_days=30, next_expected_at=AHEAD
        )
    )
    await session.commit()

    month = await _month(api_client, year=AHEAD.year, month=AHEAD.month)

    days_in_month = calendar.monthrange(AHEAD.year, AHEAD.month)[1]
    assert (month["year"], month["month"], len(month["days"])) == (
        AHEAD.year,
        AHEAD.month,
        days_in_month,
    )
    assert month["leading_blanks"] == AHEAD.replace(day=1).weekday()
    assert (month["leading_blanks"] + days_in_month + month["trailing_blanks"]) % 7 == 0
    day = _day(month, AHEAD)
    assert (day["incoming"], day["outgoing"], day["net"], day["net_direction"]) == (
        "5400.00",
        "-1842.99",
        "3557.01",
        "in",
    )
    assert sorted(day["dots"]) == ["flat", "flat", "in", "out"]
    assert day["dots"][-1] == "flat"
    assert sorted((o["name"], o["amount"], o["direction"]) for o in day["occurrences"]) == [
        ("Czynsz", "-1830.00", "out"),
        ("Na oszczędności", "500.00", "flat"),
        ("Pensja", "5400.00", "in"),
    ]
    assert all(o["can_post"] is False for o in day["occurrences"])
    assert [(c["name"], c["amount"]) for c in day["charges"]] == [("iCloud 200 GB", "-12.99")]
    # The month's totals are the planned ones; the charge is a projection.
    assert (month["total_in"], month["total_out"], month["total_net"]) == (
        "5400.00",
        "1830.00",
        "3570.00",
    )
    quiet = _day(month, AHEAD + datetime.timedelta(days=1))
    assert (quiet["net_direction"], quiet["dots"], quiet["occurrences"]) == (None, [], [])
    assert _day(month, AHEAD)["weekday"] == AHEAD.weekday()


async def test_the_day_says_how_often_and_where_from(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-PLN-039 — a plan's cadence, a charge's account and its renewal step."""
    main = (await create_account(api_client, name="Konto Główne"))["id"]
    card = (await create_account(api_client, name="Karta Wirtualna"))["id"]
    category = (await create_category(api_client, name="Usługi", type="expense"))["id"]
    payee = (await create_payee(api_client, name="Chmura Sp. z o.o."))["id"]
    # The older charge left from the main account, the newer one from the card:
    # the newer one says where the subscription is paid from now.
    for account, date in ((main, FIRST - datetime.timedelta(days=60)), (card, LATE)):
        payload = transaction_payload(
            account, category, amount="12.99", date=date.isoformat(), payee_id=payee
        )
        assert (await api_client.post("/api/v1/transactions/", json=payload)).status_code == 201
    await _plan(api_client, main, name="Rata", frequency="monthly")
    await _plan(api_client, main, name="Woda", frequency="weekly", interval=2)
    service = SubscriptionService(session)
    await service.create(
        SubscriptionCreate(
            name="Chmura 200 GB",
            amount=Decimal("12.99"),
            cadence_days=30,
            payee_id=payee,
            next_expected_at=AHEAD,
        )
    )
    await service.create(
        SubscriptionCreate(
            name="Domena roczna", amount=Decimal("60.00"), cadence_days=365, next_expected_at=AHEAD
        )
    )
    await session.commit()

    day = _day(await _month(api_client, year=AHEAD.year, month=AHEAD.month), AHEAD)

    assert sorted((o["name"], o["frequency"], o["interval"]) for o in day["occurrences"]) == [
        ("Rata", "monthly", 1),
        ("Woda", "weekly", 2),
    ]
    assert sorted(
        (c["name"], c["account_name"], c["cadence_unit"], c["cadence_count"])
        for c in day["charges"]
    ) == [
        ("Chmura 200 GB", "Karta Wirtualna", "month", 1),
        # No payee, so no charge to read an account from.
        ("Domena roczna", None, "year", 1),
    ]


async def test_only_what_is_before_today_is_late(api_client: AsyncClient) -> None:
    """Covers: KAL-PLN-020"""
    account = (await create_account(api_client, name="Konto Zaległe"))["id"]
    late = await _plan(api_client, account, name="Prąd zaległy", start_date=LATE.isoformat())
    await _plan(api_client, account, name="Dzisiejszy", start_date=TODAY.isoformat())

    month = await _month(api_client)
    assert (month["year"], month["month"], month["today"]) == (
        TODAY.year,
        TODAY.month,
        TODAY.isoformat(),
    )
    assert [(o["planned_id"], o["date"], o["can_post"]) for o in month["overdue"]] == [
        (late, LATE.isoformat(), True)
    ]
    today = _day(month, TODAY)
    assert today["is_today"] is True
    assert [(o["name"], o["can_post"]) for o in today["occurrences"]] == [("Dzisiejszy", True)]
    # A window of three days before the 1st does not reach five days back.
    assert (await _month(api_client, overdue_days=3))["overdue"] == []
    ahead = await _month(api_client, year=AHEAD.year, month=AHEAD.month)
    assert ahead["previous"] == {"year": TODAY.year, "month": TODAY.month}


async def test_post_writes_exactly_what_it_names(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-PLN-020 — and posting it again writes nothing twice."""
    account = (await create_account(api_client, name="Konto Księgowanie"))["id"]
    late = await _plan(api_client, account, name="Gaz", start_date=LATE.isoformat())
    await _plan(api_client, account, name="Woda", start_date=LATE.isoformat())
    body = {"occurrences": [{"planned_id": late, "date": LATE.isoformat()}]}

    first = await api_client.post(f"{BASE}/post", json=body)
    assert (first.status_code, first.json()) == (200, {"posted": 1})
    again = await api_client.post(f"{BASE}/post", json=body)
    assert again.json() == {"posted": 1}
    assert await _ledger_rows(session) == 1
    assert [o["name"] for o in (await _month(api_client))["overdue"]] == ["Woda"]


async def test_a_refused_post_writes_nothing(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-PLN-020 — one item that cannot be posted refuses the lot."""
    account = (await create_account(api_client, name="Konto Odmowa"))["id"]
    late = await _plan(api_client, account, name="Gaz", start_date=LATE.isoformat())
    ahead = await _plan(api_client, account, name="Abonament")
    due = {"planned_id": late, "date": LATE.isoformat()}

    early = await api_client.post(
        f"{BASE}/post",
        json={"occurrences": [due, {"planned_id": ahead, "date": AHEAD.isoformat()}]},
    )
    assert early.status_code == 422, early.text
    assert early.json()["error"]["message_key"] == "errors.planned_transaction.not_due"
    assert early.json()["error"]["params"] == {"date": AHEAD.isoformat()}

    other_day = LATE - datetime.timedelta(days=1)
    stray = await api_client.post(
        f"{BASE}/post",
        json={"occurrences": [due, {"planned_id": late, "date": other_day.isoformat()}]},
    )
    assert stray.status_code == 422
    assert stray.json()["error"]["message_key"] == "errors.planned_transaction.not_an_occurrence"

    gone = await api_client.post(
        f"{BASE}/post",
        json={"occurrences": [due, {"planned_id": 999999, "date": LATE.isoformat()}]},
    )
    assert gone.status_code == 404
    assert await _ledger_rows(session) == 0


@pytest.mark.parametrize(
    "occurrences",
    [
        [],
        [{"planned_id": 1, "date": "2026-01-10"}] * 1001,
        [{"planned_id": 2**31, "date": "2026-01-10"}],
        [{"planned_id": 0, "date": "2026-01-10"}],
    ],
)
async def test_post_takes_a_bounded_list_of_real_ids(
    api_client: AsyncClient, occurrences: list[dict[str, Any]]
) -> None:
    """Covers: KAL-PLN-020"""
    response = await api_client.post(f"{BASE}/post", json={"occurrences": occurrences})
    assert response.status_code == 422


async def test_post_all_due_posts_the_window_and_says_how_many(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-PLN-016"""
    account = (await create_account(api_client, name="Konto Wszystko"))["id"]
    await _plan(api_client, account, name="Gaz", start_date=RECENT.isoformat())
    await _plan(api_client, account, name="Woda", start_date=TODAY.isoformat())
    await _plan(api_client, account, name="Abonament")

    short = await api_client.post(f"{BASE}/post-due", json={"lookback_days": 1})
    assert short.json() == {"posted": 1}
    rest = await api_client.post(f"{BASE}/post-due", json={})
    assert rest.json() == {"posted": 1}
    assert (await api_client.post(f"{BASE}/post-due", json={})).json() == {"posted": 0}
    assert await _ledger_rows(session) == 2
    for refused in (0, 367):
        response = await api_client.post(f"{BASE}/post-due", json={"lookback_days": refused})
        assert response.status_code == 422


async def test_post_all_due_that_fails_half_way_writes_nothing(
    api_client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-PLN-016 — the old page posted and committed one at a time."""
    account = (await create_account(api_client, name="Konto Awaria"))["id"]
    for name in ("Gaz", "Woda", "Prąd"):
        await _plan(api_client, account, name=name, start_date=RECENT.isoformat())
    real = PlannedTransactionService._ensure_posted
    calls: list[int] = []

    async def fails_second(
        self: PlannedTransactionService, planned_id: int, occurrence_date: datetime.date
    ) -> Transaction:
        calls.append(planned_id)
        if len(calls) == 2:
            raise ConflictError("The database went away")
        return await real(self, planned_id, occurrence_date)

    monkeypatch.setattr(PlannedTransactionService, "_ensure_posted", fails_second)
    with pytest.raises(ConflictError):
        await PaymentCalendarService(session).post_due(today=TODAY)
    await session.rollback()
    assert len(calls) == 2
    assert await _ledger_rows(session) == 0


async def test_an_occurrence_is_linked_to_its_payment(api_client: AsyncClient) -> None:
    """Covers: KAL-PLN-036"""
    account = (await create_account(api_client, name="Konto Powiązanie"))["id"]
    category = (await create_category(api_client, name="Media"))["id"]
    gas = await _plan(api_client, account, name="Gaz", amount="180.00", start_date=LATE.isoformat())
    paid = LATE + datetime.timedelta(days=1)
    created = await api_client.post(
        "/api/v1/transactions/",
        json=transaction_payload(
            account, category, amount="183.40", date=paid.isoformat(), description="PGNIG GAZ"
        ),
    )
    assert created.status_code == 201, created.text
    tx_id = created.json()["id"]
    path = f"{BASE}/occurrences/{gas}/{LATE.isoformat()}"

    candidates = await api_client.get(f"{path}/link-candidates")
    assert candidates.status_code == 200, candidates.text
    assert [(c["id"], c["description"], c["amount"]) for c in candidates.json()] == [
        (tx_id, "PGNIG GAZ", "183.40")
    ]
    linked = await api_client.post(f"{path}/link", json={"transaction_id": tx_id})
    assert linked.status_code == 204, linked.text
    assert (await _month(api_client))["overdue"] == []

    twice = await api_client.post(f"{path}/link", json={"transaction_id": tx_id})
    assert twice.status_code == 409
    assert twice.json()["error"]["message_key"] == "errors.planned_transaction.occurrence_settled"
    stray = await api_client.get(f"{BASE}/occurrences/{gas}/{TODAY.isoformat()}/link-candidates")
    assert stray.status_code == 422
    unknown = await api_client.post(f"{path}/link", json={"transaction_id": 999999})
    assert unknown.status_code == 404
    missing = await api_client.get(f"{BASE}/occurrences/999999/{LATE.isoformat()}/link-candidates")
    assert missing.status_code == 404


async def test_a_skip_shows_on_its_day_until_it_is_undone(api_client: AsyncClient) -> None:
    """Covers: KAL-PLN-034"""
    account = (await create_account(api_client, name="Konto Pominięcie"))["id"]
    cut = await _plan(api_client, account, name="Fryzjer", amount="90.00")
    path = f"{PLANNED}/{cut}/occurrences/{AHEAD.isoformat()}/skip"

    assert (await api_client.post(path)).status_code == 200
    day = _day(await _month(api_client, year=AHEAD.year, month=AHEAD.month), AHEAD)
    assert (day["occurrences"], day["skipped"]) == (
        [],
        [{"planned_id": cut, "date": AHEAD.isoformat(), "name": "Fryzjer"}],
    )
    assert (await api_client.delete(path)).status_code == 204
    day = _day(await _month(api_client, year=AHEAD.year, month=AHEAD.month), AHEAD)
    assert ([o["name"] for o in day["occurrences"]], day["skipped"]) == (["Fryzjer"], [])


async def test_a_quick_plan_needs_a_name(api_client: AsyncClient) -> None:
    """Covers: KAL-API-012 — the calendar's quick add refused a blank name itself."""
    account = (await create_account(api_client, name="Konto Szybkie"))["id"]
    body = {
        "amount": "49.00",
        "type": "expense",
        "account_id": account,
        "frequency": "monthly",
        "start_date": AHEAD.isoformat(),
    }
    blank = await api_client.post(f"{PLANNED}/", json=body | {"name": "   "})
    assert blank.status_code == 422
    error = blank.json()["error"]
    assert (error["field"], error["message_key"]) == (
        "name",
        "errors.planned_transaction.name_required",
    )
    long = await api_client.post(f"{PLANNED}/", json=body | {"name": "N" * 101})
    assert (long.status_code, long.json()["error"]["field"]) == (422, "name")
    saved = await api_client.post(f"{PLANNED}/", json=body | {"name": "  Netflix  "})
    assert saved.json()["name"] == "Netflix"


ROUTES = [
    ("GET", f"{BASE}/month"),
    ("POST", f"{BASE}/post"),
    ("POST", f"{BASE}/post-due"),
    ("GET", f"{BASE}/occurrences/1/2026-01-10/link-candidates"),
    ("POST", f"{BASE}/occurrences/1/2026-01-10/link"),
]


@pytest.mark.parametrize(("method", "path"), ROUTES)
async def test_nobody_gets_in_without_signing_in(
    api_client_unauth: AsyncClient, method: str, path: str
) -> None:
    """Covers: KAL-PLN-020"""
    response = await api_client_unauth.request(method, path, json={})
    assert response.status_code == 401


async def test_plans_of_another_family_are_not_there(world: World) -> None:
    """Covers: KAL-PLN-020"""
    http = world.new_browser().http
    for family in (world.kowalscy, world.nowakowie):
        await world.new_browser().sign_in(family)
    ours = {"Authorization": f"Bearer {await world.kowalscy.bearer_token()}"}
    theirs = {"Authorization": f"Bearer {await world.nowakowie.bearer_token()}"}
    account = await http.post(
        "/api/v1/accounts/",
        json={"name": "Konto Nowaków", "type": "checking", "balance": "0.00"},
        headers=theirs,
    )
    plan = await http.post(
        f"{PLANNED}/",
        json={
            "name": "Czynsz Nowaków",
            "amount": "1200.00",
            "type": "expense",
            "account_id": account.json()["id"],
            "frequency": "once",
            "start_date": LATE.isoformat(),
        },
        headers=theirs,
    )
    plan_id = plan.json()["id"]
    due = {"occurrences": [{"planned_id": plan_id, "date": LATE.isoformat()}]}
    path = f"{BASE}/occurrences/{plan_id}/{LATE.isoformat()}"

    assert (await http.post(f"{BASE}/post", json=due, headers=ours)).status_code == 404
    assert (await http.get(f"{path}/link-candidates", headers=ours)).status_code == 404
    mine = (await http.get(f"{BASE}/month", headers=ours)).json()
    assert mine["overdue"] == []
    theirs_month = (await http.get(f"{BASE}/month", headers=theirs)).json()
    assert [o["name"] for o in theirs_month["overdue"]] == ["Czynsz Nowaków"]


@pytest.mark.parametrize(("stored", "given"), [(None, 30), (0, 30), (14, 14), ("90", 90)])
async def test_the_session_says_how_far_back_overdue_looks(
    world: World, stored: object, given: int
) -> None:
    """Covers: KAL-PLN-020 — Settings keeps the window with the browser."""
    laptop: Browser = world.new_browser()
    await laptop.sign_in(world.kowalscy)
    laptop.bucket["payment_calendar_overdue_days"] = stored
    body = (await laptop.http.get("/api/v1/session")).json()
    assert body["payment_calendar_overdue_days"] == given
