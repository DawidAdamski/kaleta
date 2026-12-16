# SPDX-License-Identifier: AGPL-3.0-or-later
"""An imported statement keeps the Payment Calendar's days true.

Plan ``payment-calendar-accuracy``: an imported charge moves its subscription
on, an imported salary settles its planned occurrence (also a day off it),
an occurrence can be skipped and unskipped, and a subscription can be matched
to charges already in the ledger. Through the REST API, as a client would.
"""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Any

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.models.account import AccountType
from kaleta.models.category import CategoryType
from kaleta.models.planned_transaction import RecurrenceFrequency
from kaleta.models.subscription import Subscription
from kaleta.models.transaction import Transaction, TransactionType
from kaleta.schemas.account import AccountCreate
from kaleta.schemas.category import CategoryCreate
from kaleta.schemas.planned_transaction import PlannedTransactionCreate
from kaleta.schemas.subscription import SubscriptionCreate
from kaleta.schemas.transaction import TransactionCreate
from kaleta.services import (
    AccountService,
    CategoryService,
    PlannedTransactionService,
    SubscriptionService,
    TransactionService,
)

_HEADER = [
    "#Numer rachunku",
    "55 1140 2004 0000 3302 9999 0802",
    "#Rodzaj rachunku",
    "EKONTO",
    "#Waluta",
    "PLN",
    "#Klient",
    "Kalendarz Client",
    "#Za okres:",
    "2024-03-01;2024-03-31",
    (
        "#Data operacji;#Data księgowania;#Opis operacji;#Tytuł;#Nadawca/Odbiorca;"
        "#Numer rachunku;#Kwota"
    ),
]
_ROWS = [
    (
        "2024-03-08;2024-03-08;ZAKUP PRZY UŻYCIU KARTY;"
        "NETFLIX.COM DATA TRANSAKCJI: 2024-03-07;;;-43.00"
    ),
    (
        "2024-03-09;2024-03-09;PRZELEW PRZYCHODZĄCY;Wynagrodzenie 03/2024;"
        "ACME Sp. z o.o.;11 1020 1010 0000 0000 0000 1111;5400.00"
    ),
]
STATEMENT = ("\n".join(_HEADER + _ROWS) + "\n").encode()


async def _setup(session: AsyncSession) -> dict[str, int]:
    account = await AccountService(session).create(
        AccountCreate(name="Konto Kalendarz", type=AccountType.CHECKING, currency="PLN")
    )
    categories = CategoryService(session)
    expense = await categories.create(CategoryCreate(name="Różne", type=CategoryType.EXPENSE))
    income = await categories.create(CategoryCreate(name="Pensja", type=CategoryType.INCOME))
    await session.commit()
    return {"account": account.id, "expense": expense.id, "income": income.id}


async def _import(client: AsyncClient, ids: dict[str, int]) -> Any:
    resp = await client.post(
        "/api/v1/imports/",
        content=STATEMENT,
        params={
            "filename": "lista_operacji_202403.csv",
            "account_id": ids["account"],
            "default_expense_category_id": ids["expense"],
            "default_income_category_id": ids["income"],
        },
        headers={"Content-Type": "text/csv"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _salary(session: AsyncSession, account_id: int) -> int:
    planned = await PlannedTransactionService(session).create(
        PlannedTransactionCreate(
            name="Wynagrodzenie",
            amount=Decimal("5000.00"),
            type=TransactionType.INCOME,
            account_id=account_id,
            frequency=RecurrenceFrequency.MONTHLY,
            start_date=datetime.date(2024, 2, 10),
        )
    )
    return planned.id


async def test_an_imported_charge_moves_its_subscription_on(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-PLN-033"""
    ids = await _setup(session)
    sub = await SubscriptionService(session).create(
        SubscriptionCreate(
            name="NETFLIX.COM",
            amount=Decimal("43.00"),
            cadence_days=30,
            first_seen_at=datetime.date(2023, 1, 8),
            next_expected_at=datetime.date(2024, 3, 8),
        )
    )
    sub_id = sub.id

    await _import(api_client, ids)

    body = (await api_client.get(f"/api/v1/subscriptions/{sub_id}")).json()
    assert body["last_seen_at"] == "2024-03-08"
    assert body["next_expected_at"] == "2024-04-08"


async def test_an_imported_salary_a_day_early_settles_its_occurrence(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-PLN-032"""
    ids = await _setup(session)
    planned_id = await _salary(session, ids["account"])

    await _import(api_client, ids)

    service = PlannedTransactionService(session)
    assert (await service.grid_for_month(2024, 4)).overdue == []
    salary = (
        await session.execute(select(Transaction).where(Transaction.type == TransactionType.INCOME))
    ).scalar_one()
    assert salary.planned_transaction_id == planned_id
    assert salary.planned_occurrence_date == datetime.date(2024, 3, 10)


async def test_a_skipped_occurrence_leaves_the_overdue_list_and_comes_back(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-PLN-034"""
    ids = await _setup(session)
    planned_id = await _salary(session, ids["account"])
    url = f"/api/v1/planned-transactions/{planned_id}/occurrences/2024-03-10/skip"
    service = PlannedTransactionService(session)
    assert [o.date for o in (await service.grid_for_month(2024, 4)).overdue] == [
        datetime.date(2024, 3, 10)
    ]

    first = await api_client.post(url)
    again = await api_client.post(url)

    assert (first.status_code, again.status_code) == (200, 200)
    assert first.json() == again.json()
    assert (await service.grid_for_month(2024, 4)).overdue == []
    assert await session.scalar(select(func.count()).select_from(Transaction)) == 0

    assert (await api_client.delete(url)).status_code == 204
    assert (await api_client.delete(url)).status_code == 404
    assert [o.date for o in (await service.grid_for_month(2024, 4)).overdue] == [
        datetime.date(2024, 3, 10)
    ]
    not_a_date = f"/api/v1/planned-transactions/{planned_id}/occurrences/2024-03-11/skip"
    assert (await api_client.post(not_a_date)).status_code == 422


async def test_match_backfills_a_subscription_from_the_ledger(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-PLN-035"""
    ids = await _setup(session)
    sub = await SubscriptionService(session).create(
        SubscriptionCreate(
            name="Spotify",
            amount=Decimal("23.99"),
            cadence_days=30,
            next_expected_at=datetime.date(2024, 1, 5),
        )
    )
    sub_id = sub.id
    transactions = TransactionService(session)
    for day in (datetime.date(2024, 1, 5), datetime.date(2024, 2, 4)):
        await transactions.create(
            TransactionCreate(
                account_id=ids["account"],
                category_id=ids["expense"],
                amount=Decimal("23.99"),
                type=TransactionType.EXPENSE,
                date=day,
                description="SPOTIFY",
            )
        )

    resp = await api_client.post(f"/api/v1/subscriptions/{sub_id}/match")

    assert resp.status_code == 200, resp.text
    assert resp.json()["last_seen_at"] == "2024-02-04"
    assert resp.json()["next_expected_at"] == "2024-03-05"
    stored = await session.get(Subscription, sub_id)
    assert stored is not None
    assert (await api_client.post("/api/v1/subscriptions/999999/match")).status_code == 404
