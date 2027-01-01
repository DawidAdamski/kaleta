# SPDX-License-Identifier: AGPL-3.0-or-later
"""Shared seed helpers for e2e tests.

All helpers write to the isolated e2e database via the ephemeral app's REST
API (configured by ``tests/e2e/conftest.py``). Direct DB access uses the same
URL via ``configure(..., db_url=...)``, in the e2e login's family
(``configure(..., family=...)``).
"""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING, Any

import httpx

from tests.e2e._ports import E2E_PORT

if TYPE_CHECKING:
    from kaleta.db.tenant_context import TenantContext

API_BASE = f"http://127.0.0.1:{E2E_PORT}/api/v1"
_client = httpx.Client(timeout=10.0)
#: The e2e database, for the helpers that go through the service layer.
_db_url: str | None = None
#: The family the e2e login works in; the service-layer helpers run in it.
_family: TenantContext | None = None


def configure(
    base_url: str,
    *,
    db_url: str | None = None,
    api_token: str | None = None,
    family: TenantContext | None = None,
) -> None:
    """Point helpers at the active e2e Kaleta instance."""
    global API_BASE, _client, _db_url, _family
    API_BASE = f"{base_url.rstrip('/')}/api/v1"
    headers: dict[str, str] = {}
    if api_token:
        headers["Authorization"] = f"Bearer {api_token}"
    _client = httpx.Client(timeout=10.0, base_url=base_url.rstrip("/"), headers=headers)

    _db_url = db_url
    _family = family


def seed_account(name: str, currency: str = "PLN", institution_id: int | None = None) -> int:
    """Create an account; return its ID."""
    body: dict[str, Any] = {
        "name": name,
        "currency": currency,
        "type": "checking",
        "balance": "0.00",
    }
    if institution_id is not None:
        body["institution_id"] = institution_id
    resp = _client.post(f"{API_BASE}/accounts/", json=body)
    resp.raise_for_status()
    return resp.json()["id"]


def seed_institution(name: str, **fields: str | None) -> int:
    """Create an institution, a bank unless ``fields`` says otherwise; return its ID."""
    resp = _client.post(f"{API_BASE}/institutions/", json={"name": name, "type": "bank", **fields})
    resp.raise_for_status()
    return resp.json()["id"]


def list_institutions() -> list[dict[str, Any]]:
    """Every institution, as the API returns them."""
    resp = _client.get(f"{API_BASE}/institutions/")
    resp.raise_for_status()
    return list(resp.json())


def delete_institution(institution_id: int) -> None:
    """Delete an institution via the REST API (test cleanup); its accounts stay."""
    resp = _client.delete(f"{API_BASE}/institutions/{institution_id}")
    resp.raise_for_status()


def seed_category(name: str, cat_type: str = "expense", parent_id: int | None = None) -> int:
    """Create a category; return its ID."""
    body: dict[str, Any] = {"name": name, "type": cat_type}
    if parent_id is not None:
        body["parent_id"] = parent_id
    resp = _client.post(f"{API_BASE}/categories/", json=body)
    resp.raise_for_status()
    return resp.json()["id"]


def delete_category(category_id: int) -> None:
    """Delete a category via the REST API (test cleanup)."""
    resp = _client.delete(f"{API_BASE}/categories/{category_id}")
    resp.raise_for_status()


def delete_categories_starting(prefix: str) -> None:
    """Delete the top-level categories whose name starts with ``prefix`` (test cleanup)."""
    resp = _client.get(f"{API_BASE}/categories/")
    resp.raise_for_status()
    for cat in resp.json():
        if cat["parent_id"] is None and cat["name"].startswith(prefix):
            delete_category(int(cat["id"]))


def get_or_seed_category(name: str, cat_type: str = "expense") -> int:
    """Return an existing category id by name, or create it."""
    resp = _client.get(f"{API_BASE}/categories/", params={"type": cat_type})
    resp.raise_for_status()
    for cat in resp.json():
        if cat.get("name") == name and cat.get("parent_id") is None:
            return int(cat["id"])
        for child in cat.get("children") or []:
            if child.get("name") == name:
                return int(child["id"])
    return seed_category(name, cat_type=cat_type)


def seed_payee(name: str, **fields: str) -> int:
    """Create a payee, with contact details and notes as given; return its ID."""
    resp = _client.post(f"{API_BASE}/payees/", json={"name": name, **fields})
    resp.raise_for_status()
    return resp.json()["id"]


def delete_payee(payee_id: int) -> None:
    """Delete a payee via the REST API (test cleanup); its transactions stay."""
    resp = _client.delete(f"{API_BASE}/payees/{payee_id}")
    resp.raise_for_status()


def list_payees() -> list[dict[str, Any]]:
    """Every payee, as the API returns them."""
    resp = _client.get(f"{API_BASE}/payees/")
    resp.raise_for_status()
    return list(resp.json())


def list_payee_identities(payee_id: int) -> list[str]:
    """A payee's identity patterns, oldest first."""
    resp = _client.get(f"{API_BASE}/payees/{payee_id}/identities")
    resp.raise_for_status()
    return [item["pattern"] for item in resp.json()]


def seed_payee_identity(payee_id: int, pattern: str) -> None:
    """Tie another spelling to a payee."""
    resp = _client.post(f"{API_BASE}/payees/{payee_id}/identities", json={"pattern": pattern})
    resp.raise_for_status()


def get_or_seed_payee(name: str) -> int:
    """Return an existing payee's id by exact name, or create it."""
    for payee in list_payees():
        if payee["name"] == name:
            return int(payee["id"])
    return seed_payee(name)


def list_tags() -> list[dict[str, Any]]:
    """Every tag, as the API returns them."""
    resp = _client.get(f"{API_BASE}/tags/")
    resp.raise_for_status()
    return list(resp.json())


def seed_tag(name: str, **fields: str | None) -> int:
    """Create a tag, with ``color``, ``icon`` and ``description`` as given; return its ID."""
    resp = _client.post(f"{API_BASE}/tags/", json={"name": name, **fields})
    resp.raise_for_status()
    return int(resp.json()["id"])


def delete_tag(tag_id: int) -> None:
    """Delete a tag via the REST API (test cleanup)."""
    resp = _client.delete(f"{API_BASE}/tags/{tag_id}")
    resp.raise_for_status()


def seed_rule(pattern: str, category_id: int, *, priority: int = 0) -> int:
    """Create a categorisation rule via the service layer; return its ID."""
    from kaleta.db import AsyncSessionFactory
    from kaleta.schemas.categorisation_rule import CategorisationRuleCreate
    from kaleta.services import RuleService

    async def _create() -> int:
        async with AsyncSessionFactory() as session:
            rule = await RuleService(session).create(
                CategorisationRuleCreate(
                    pattern=pattern,
                    category_id=category_id,
                    priority=priority,
                )
            )
            return rule.id

    return _run_async_worker(_create)


def delete_rule(rule_id: int) -> None:
    """Delete a categorisation rule via the REST API."""
    resp = _client.delete(f"{API_BASE}/categorisation-rules/{rule_id}")
    resp.raise_for_status()


def seed_import_rule(
    filename_pattern: str,
    account_id: int,
    *,
    column_mapping: dict[str, Any] | None = None,
    is_active: bool = True,
) -> int:
    """Create a filename-pattern import rule via the REST API; return its ID."""
    body: dict[str, Any] = {
        "filename_pattern": filename_pattern,
        "account_id": account_id,
        "column_mapping": column_mapping or {"date": 0, "amount": 1, "description": 2},
        "is_active": is_active,
    }
    resp = _client.post(f"{API_BASE}/import-rules/", json=body)
    resp.raise_for_status()
    return int(resp.json()["id"])


def update_import_rule(rule_id: int, **fields: Any) -> None:
    """PATCH-like update of an import rule via PUT."""
    resp = _client.put(f"{API_BASE}/import-rules/{rule_id}", json=fields)
    resp.raise_for_status()


def list_import_rules() -> list[dict[str, Any]]:
    """Return all saved import rules."""
    resp = _client.get(f"{API_BASE}/import-rules/")
    resp.raise_for_status()
    return list(resp.json())


def seed_transaction(
    account_id: int,
    category_id: int,
    amount: float,
    tx_type: str = "expense",
    date: datetime.date | None = None,
    description: str = "seed",
    payee_id: int | None = None,
    notes: str | None = None,
    transfer_direction: str | None = None,
    tag_ids: list[int] | None = None,
) -> int:
    """Create a single transaction; returns its ID.

    A transfer leg defaults to ``out`` (money leaving *account_id*), and takes no
    category: *category_id* is left out for it (KAL-TXN-025).
    """
    body: dict[str, Any] = {
        "account_id": account_id,
        "category_id": None if tx_type == "transfer" else category_id,
        "amount": str(amount),
        "type": tx_type,
        "date": str(date or datetime.date.today()),
        "description": description,
    }
    if tx_type == "transfer":
        body["transfer_direction"] = transfer_direction or "out"
    if payee_id is not None:
        body["payee_id"] = payee_id
    if notes is not None:
        body["notes"] = notes
    if tag_ids is not None:
        body["tag_ids"] = tag_ids
    resp = _client.post(f"{API_BASE}/transactions/", json=body)
    resp.raise_for_status()
    return resp.json()["id"]


def seed_imported_transaction(
    account_id: int, category_id: int, amount: float, description: str
) -> int:
    """An expense stored the way an import stores it, which a form would refuse.

    A bank's 0.00 line, say: the API refuses a new amount of zero (KAL-TXN-024).
    """
    from decimal import Decimal

    from kaleta.db import AsyncSessionFactory
    from kaleta.schemas.transaction import TransactionCreate, TransactionType
    from kaleta.services import TransactionService

    async def _create() -> int:
        async with AsyncSessionFactory() as session:
            row = TransactionCreate(
                account_id=account_id,
                category_id=category_id,
                amount=Decimal(str(amount)),
                type=TransactionType.EXPENSE,
                date=datetime.date.today(),
                description=description,
            )
            (staged,) = TransactionService(session).stage_bulk([row])
            await session.flush()
            new_id = staged.id
            await session.commit()
            return new_id

    created: int = _run_async_worker(_create)
    return created


def import_statement(
    csv_text: str,
    *,
    filename: str,
    account_id: int,
    expense_category_id: int,
    income_category_id: int,
) -> dict[str, Any]:
    """Import a bank statement through ``POST /api/v1/imports/``; return the response."""
    resp = _client.post(
        f"{API_BASE}/imports/",
        content=csv_text.encode(),
        params={
            "filename": filename,
            "account_id": account_id,
            "default_expense_category_id": expense_category_id,
            "default_income_category_id": income_category_id,
        },
        headers={"Content-Type": "text/csv"},
    )
    resp.raise_for_status()
    return dict(resp.json())


def seed_transfer_pair(
    out_account_id: int,
    in_account_id: int,
    category_id: int,
    amount: float,
    description: str,
    date: datetime.date | None = None,
) -> tuple[int, int]:
    """Create two transfer legs that point at each other; returns both ids."""
    out_id = seed_transaction(
        out_account_id,
        category_id,
        amount,
        tx_type="transfer",
        date=date,
        description=f"{description} out",
    )
    in_id = seed_transaction(
        in_account_id,
        category_id,
        amount,
        tx_type="transfer",
        date=date,
        description=f"{description} in",
        transfer_direction="in",
    )
    for tx_id, other in ((out_id, in_id), (in_id, out_id)):
        resp = _client.put(
            f"{API_BASE}/transactions/{tx_id}", json={"linked_transaction_id": other}
        )
        resp.raise_for_status()
    return out_id, in_id


def count_transactions(account_id: int) -> int:
    """Return the number of transactions currently booked on an account."""
    resp = _client.get(
        f"{API_BASE}/transactions/",
        params={"account_ids": [account_id], "page_size": 1},
    )
    resp.raise_for_status()
    return int(resp.json()["total"])


def list_transactions(account_id: int) -> list[dict[str, Any]]:
    """Return the transactions booked on an account, read back through the API."""
    resp = _client.get(
        f"{API_BASE}/transactions/",
        params={"account_ids": [account_id], "page_size": 100},
    )
    resp.raise_for_status()
    return list(resp.json()["items"])


def get_transaction(transaction_id: int) -> dict[str, Any]:
    """Read one transaction back through the API."""
    resp = _client.get(f"{API_BASE}/transactions/{transaction_id}")
    resp.raise_for_status()
    return dict(resp.json())


def seed_budget(category_id: int, amount: float, month: int, year: int) -> int:
    """Create a budget entry; return its ID."""
    body = {
        "category_id": category_id,
        "amount": str(amount),
        "month": month,
        "year": year,
    }
    resp = _client.post(f"{API_BASE}/budgets/", json=body)
    resp.raise_for_status()
    return resp.json()["id"]


def delete_budget(budget_id: int) -> None:
    """Delete a budget entry via the REST API."""
    resp = _client.delete(f"{API_BASE}/budgets/{budget_id}")
    resp.raise_for_status()


def list_budgets(year: int, month: int) -> list[dict[str, Any]]:
    """Return the budget entries saved for one month."""
    resp = _client.get(f"{API_BASE}/budgets/", params={"year": year, "month": month})
    resp.raise_for_status()
    return list(resp.json())


def get_yearly_plan(year: int) -> dict[str, Any]:
    """The Budget Builder's plan of a year, as the service keeps it (JSON-ready)."""
    from kaleta.db import AsyncSessionFactory
    from kaleta.services import YearlyPlanService

    async def _read() -> dict[str, Any]:
        async with AsyncSessionFactory() as session:
            payload = await YearlyPlanService(session).get_payload(year)
            return payload.model_dump(mode="json")

    result: dict[str, Any] = _run_async_worker(_read)
    return result


def put_yearly_plan(plan: dict[str, Any]) -> None:
    """Store a whole plan (the shape ``get_yearly_plan`` returns), budgets untouched."""
    from kaleta.db import AsyncSessionFactory
    from kaleta.schemas.yearly_plan import YearlyPlanPayload
    from kaleta.services import YearlyPlanService

    async def _write() -> None:
        async with AsyncSessionFactory() as session:
            await YearlyPlanService(session).upsert(YearlyPlanPayload.model_validate(plan))

    _run_async_worker(_write)


def seed_many_transactions(
    account_id: int,
    category_id: int,
    n_days: int = 90,
    amount: float = 50.0,
) -> None:
    """Seed one expense transaction per day for the past n_days days."""
    today = datetime.date.today()
    for i in range(n_days):
        d = today - datetime.timedelta(days=i)
        seed_transaction(account_id, category_id, amount, date=d)


def delete_account(account_id: int) -> None:
    """Delete an account via the REST API."""
    resp = _client.delete(f"{API_BASE}/accounts/{account_id}")
    resp.raise_for_status()


def list_accounts() -> list[dict[str, Any]]:
    """Every account, as the API returns them."""
    resp = _client.get(f"{API_BASE}/accounts/")
    resp.raise_for_status()
    return list(resp.json())


def get_account(account_id: int) -> dict[str, Any]:
    """Fetch one account (with its derived balance) via the REST API."""
    resp = _client.get(f"{API_BASE}/accounts/{account_id}")
    resp.raise_for_status()
    return resp.json()


def update_account(account_id: int, **fields: Any) -> dict:
    """PATCH-style update via PUT; only supplied fields are changed."""
    resp = _client.put(f"{API_BASE}/accounts/{account_id}", json=fields)
    resp.raise_for_status()
    return resp.json()


def seed_account_with_external(
    name: str,
    external_account_number: str,
    currency: str = "PLN",
) -> int:
    """Create an account and set its external account number."""
    account_id = seed_account(name, currency=currency)
    update_account(account_id, external_account_number=external_account_number)
    return account_id


def seed_income_category(name: str, parent_id: int | None = None) -> int:
    """Create a top-level income category; return its ID."""
    return seed_category(name, cat_type="income", parent_id=parent_id)


def seed_planned_transaction(
    name: str,
    amount: float,
    account_id: int,
    frequency: str = "monthly",
    tx_type: str = "expense",
    category_id: int | None = None,
    is_active: bool = True,
    start_date: datetime.date | None = None,
    payee_id: int | None = None,
    target_account_id: int | None = None,
) -> int:
    """Create a planned transaction via the service layer; return its ID.

    Runs in a worker thread so ``asyncio.run`` is not invoked from pytest-
    playwright's already-running event loop.
    """
    from decimal import Decimal

    from kaleta.db import AsyncSessionFactory
    from kaleta.models.planned_transaction import RecurrenceFrequency
    from kaleta.models.transaction import TransactionType
    from kaleta.schemas.planned_transaction import PlannedTransactionCreate
    from kaleta.services import PlannedTransactionService

    async def _create() -> int:
        async with AsyncSessionFactory() as session:
            svc = PlannedTransactionService(session)
            pt = await svc.create(
                PlannedTransactionCreate(
                    name=name,
                    amount=Decimal(str(amount)),
                    type=TransactionType(tx_type),
                    account_id=account_id,
                    category_id=category_id,
                    payee_id=payee_id,
                    target_account_id=target_account_id,
                    frequency=RecurrenceFrequency(frequency),
                    start_date=start_date or datetime.date.today(),
                    is_active=is_active,
                )
            )
            return pt.id

    return _run_async_worker(_create)


def _run_async_worker(coro_factory):
    """Run an async coroutine factory in a worker thread (pytest-playwright safe).

    Each call is a new event loop, and an asyncpg connection belongs to the
    loop that opened it: the e2e database gets a fresh engine for the call and
    has its connections closed before the loop goes.
    """
    import asyncio
    from concurrent.futures import ThreadPoolExecutor

    from kaleta.db import AsyncSessionFactory, configure_database
    from kaleta.db.tenant_context import use_tenant

    async def _in_own_engine() -> Any:
        if _db_url is not None:
            configure_database(_db_url, debug=True)
        try:
            with use_tenant(_family):
                return await coro_factory()
        finally:
            await AsyncSessionFactory.dispose()

    def _worker() -> Any:
        return asyncio.run(_in_own_engine())

    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(_worker).result()


def seed_subscription(
    name: str,
    amount: float,
    cadence_days: int = 30,
    *,
    payee_id: int | None = None,
    next_expected_at: datetime.date | None = None,
    first_seen_at: datetime.date | None = None,
    notes: str | None = None,
) -> int:
    """Create a subscription via the service layer; return its ID."""
    from decimal import Decimal

    from kaleta.db import AsyncSessionFactory
    from kaleta.schemas.subscription import SubscriptionCreate
    from kaleta.services import SubscriptionService

    async def _create() -> int:
        async with AsyncSessionFactory() as session:
            sub = await SubscriptionService(session).create(
                SubscriptionCreate(
                    name=name,
                    amount=Decimal(str(amount)),
                    cadence_days=cadence_days,
                    payee_id=payee_id,
                    first_seen_at=first_seen_at or datetime.date.today(),
                    next_expected_at=next_expected_at,
                    notes=notes,
                )
            )
            return sub.id

    return _run_async_worker(_create)


def delete_subscription(subscription_id: int) -> None:
    resp = _client.delete(f"{API_BASE}/subscriptions/{subscription_id}")
    resp.raise_for_status()


def get_subscription(subscription_id: int) -> dict[str, Any]:
    """A subscription as the service returns it (JSON-ready)."""
    from kaleta.db import AsyncSessionFactory
    from kaleta.schemas.subscription import SubscriptionResponse
    from kaleta.services import SubscriptionService

    async def _get() -> dict[str, Any]:
        async with AsyncSessionFactory() as session:
            sub = await SubscriptionService(session).get(subscription_id)
            return SubscriptionResponse.model_validate(sub).model_dump(mode="json")

    return _run_async_worker(_get)


def seed_gift(person: str, occasion: str, amount: float, year: int | None = None) -> int:
    """Set one gift-grid cell (this year by default), creating the person and
    occasion when the grid has no live one of that name; return the cell ID."""
    import datetime
    from decimal import Decimal

    from kaleta.db import AsyncSessionFactory
    from kaleta.schemas.gift import GiftCellSet, GiftName
    from kaleta.services import GiftService

    async def _create() -> int:
        async with AsyncSessionFactory() as session:
            svc = GiftService(session)
            people = {p.name: p.id for p in await svc.people() if not p.archived}
            occasions = {o.name: o.id for o in await svc.occasions() if not o.archived}
            if person not in people:
                people[person] = (await svc.add_person(GiftName(name=person))).id
            if occasion not in occasions:
                occasions[occasion] = (await svc.add_occasion(GiftName(name=occasion))).id
            cell = await svc.set_cell(
                year if year is not None else datetime.date.today().year,
                people[person],
                occasions[occasion],
                GiftCellSet(amount=Decimal(str(amount))),
            )
            if cell is None:
                raise RuntimeError("seed_gift: the cell was not stored")
            return cell.id

    return _run_async_worker(_create)


def gift_lane_ids() -> dict[str, int]:
    """Live gift-grid people and occasions, name → id (the page's test ids use them)."""
    from kaleta.db import AsyncSessionFactory
    from kaleta.services import GiftService

    async def _ids() -> dict[str, int]:
        async with AsyncSessionFactory() as session:
            svc = GiftService(session)
            lanes = [*await svc.people(), *await svc.occasions()]
            return {lane.name: lane.id for lane in lanes if not lane.archived}

    return _run_async_worker(_ids)


def clear_gifts() -> None:
    """Empty the gift grid — totals are sums over the family, so tests start clean.

    Occasions go too; the page recreates the six defaults on its next load.
    """
    from sqlalchemy import delete

    from kaleta.db import AsyncSessionFactory
    from kaleta.models.gift import GiftCell, GiftOccasion, GiftPerson

    async def _clear() -> None:
        async with AsyncSessionFactory() as session:
            await session.execute(delete(GiftCell))
            await session.execute(delete(GiftPerson))
            await session.execute(delete(GiftOccasion))
            await session.commit()

    _run_async_worker(_clear)


def seed_credit_account(name: str) -> int:
    """A CREDIT account with no card or loan; return its ID."""
    resp = _client.post(
        f"{API_BASE}/accounts/",
        json={"name": name, "type": "credit", "currency": "PLN", "balance": "0.00"},
    )
    resp.raise_for_status()
    return int(resp.json()["id"])


def seed_card(name: str, credit_limit: str) -> int:
    """A credit card on a new, empty CREDIT account; return the card's ID."""
    resp = _client.post(
        f"{API_BASE}/credit/cards", json={"name": name, "credit_limit": credit_limit}
    )
    resp.raise_for_status()
    return int(resp.json()["id"])


def seed_holding(name: str, symbol: str, units: str, unit_price: str) -> tuple[int, int]:
    """Add a holding bought today through the API; return (holding id, purchase id)."""
    import datetime

    resp = _client.post(
        f"{API_BASE}/holdings/",
        json={
            "name": name,
            "symbol": symbol,
            "kind": "etf",
            "currency": "PLN",
            "first_purchase": {
                "purchased_on": datetime.date.today().isoformat(),
                "units": units,
                "unit_price": unit_price,
            },
        },
    )
    resp.raise_for_status()
    body = resp.json()
    return body["id"], body["purchases"][0]["id"]


def clear_holdings() -> None:
    """Delete every holding — the Investments page lists them all, so tests start clean."""
    resp = _client.get(f"{API_BASE}/holdings/")
    resp.raise_for_status()
    for holding in resp.json():
        _client.delete(f"{API_BASE}/holdings/{holding['id']}").raise_for_status()


def seed_recurring_payee_charges(
    account_id: int,
    category_id: int,
    payee_name: str,
    amount: float,
    *,
    months: int = 3,
    interval_days: int = 30,
) -> int:
    """Seed a payee with recurring monthly-like charges for the subscription detector."""
    payee_id = seed_payee(payee_name)
    today = datetime.date.today()
    for i in range(months):
        tx_date = today - datetime.timedelta(days=interval_days * i)
        seed_transaction(
            account_id,
            category_id,
            amount,
            date=tx_date,
            description=f"{payee_name} charge",
            payee_id=payee_id,
        )
    return payee_id


def seed_irregular_charges(
    account_id: int,
    category_id: int,
    payee_name: str,
    charges: list[tuple[int, float]],
) -> int:
    """Seed a payee with widely spaced charges for the unplanned-expenses radar.

    ``charges`` is a list of ``(days_ago, amount)`` pairs.
    """
    payee_id = seed_payee(payee_name)
    today = datetime.date.today()
    for days_ago, amount in charges:
        seed_transaction(
            account_id,
            category_id,
            amount,
            date=today - datetime.timedelta(days=days_ago),
            description=f"{payee_name} charge",
            payee_id=payee_id,
        )
    return payee_id


def seed_saved_report(name: str, *, dimension: str) -> int:
    """Save a report grouped by ``dimension``, as the builder's Save does; return its ID."""
    from kaleta.db import AsyncSessionFactory
    from kaleta.schemas.report import ReportConfigSchema, SavedReportCreate
    from kaleta.services import SavedReportService

    config = ReportConfigSchema.model_validate({"dimension": dimension})

    async def _create() -> int:
        async with AsyncSessionFactory() as session:
            report = await SavedReportService(session).create(
                SavedReportCreate(name=name, config=config)
            )
            return report.id

    return _run_async_worker(_create)


def delete_saved_report(report_id: int) -> None:
    from kaleta.db import AsyncSessionFactory
    from kaleta.services import SavedReportService

    async def _delete() -> None:
        async with AsyncSessionFactory() as session:
            await SavedReportService(session).delete(report_id)

    _run_async_worker(_delete)


def delete_planned_transaction(pt_id: int) -> bool:
    """Delete a plan behind the browser's back, to stage a stale ledger row."""
    from kaleta.db import AsyncSessionFactory
    from kaleta.services import PlannedTransactionService

    async def _delete() -> bool:
        async with AsyncSessionFactory() as session:
            return await PlannedTransactionService(session).delete(pt_id)

    return _run_async_worker(_delete)


def list_planned_transactions() -> list[dict[str, Any]]:
    """Read every planned transaction back through the service layer."""
    from kaleta.db import AsyncSessionFactory
    from kaleta.services import PlannedTransactionService

    async def _read() -> list[dict[str, Any]]:
        async with AsyncSessionFactory() as session:
            rows = await PlannedTransactionService(session).list()
            return [
                {
                    "id": pt.id,
                    "name": pt.name,
                    "amount": str(pt.amount),
                    "frequency": pt.frequency.value,
                    "interval": pt.interval,
                    "start_date": pt.start_date.isoformat(),
                    "end_date": pt.end_date.isoformat() if pt.end_date else None,
                    "type": pt.type.value,
                    "account_id": pt.account_id,
                    "target_account_id": pt.target_account_id,
                    "category_id": pt.category_id,
                    "payee_id": pt.payee_id,
                    "is_active": pt.is_active,
                }
                for pt in rows
            ]

    return _run_async_worker(_read)


def seed_personal_loan(
    counterparty: str,
    principal: float,
    *,
    direction: str = "outgoing",
    opened_at: datetime.date | None = None,
    due_at: datetime.date | None = None,
    transaction_id: int | None = None,
) -> int:
    """Create a personal loan via the service layer; return its ID."""
    from decimal import Decimal

    from kaleta.db import AsyncSessionFactory
    from kaleta.models.personal_loan import LoanDirection
    from kaleta.schemas.personal_loan import PersonalLoanCreate
    from kaleta.services import PersonalLoanService

    async def _create() -> int:
        async with AsyncSessionFactory() as session:
            svc = PersonalLoanService(session)
            cp = await svc.upsert_counterparty(counterparty)
            loan = await svc.create_loan(
                PersonalLoanCreate(
                    counterparty_id=cp.id,
                    direction=LoanDirection(direction),
                    principal=Decimal(str(principal)),
                    currency="PLN",
                    opened_at=opened_at or datetime.date.today(),
                    due_at=due_at,
                    transaction_id=transaction_id,
                )
            )
            return loan.id

    return _run_async_worker(_create)


def seed_reserve_fund(
    name: str,
    target_amount: float,
    backing_account_id: int,
    *,
    kind: str = "emergency",
    emergency_multiplier: int | None = 3,
    target_date: datetime.date | None = None,
) -> int:
    """Create a reserve fund via the service layer; return its ID."""
    from decimal import Decimal

    from kaleta.db import AsyncSessionFactory
    from kaleta.models.reserve_fund import ReserveFundBackingMode, ReserveFundKind
    from kaleta.schemas.reserve_fund import ReserveFundCreate
    from kaleta.services import ReserveFundService

    async def _create() -> int:
        async with AsyncSessionFactory() as session:
            fund = await ReserveFundService(session).create(
                ReserveFundCreate(
                    name=name,
                    kind=ReserveFundKind(kind),
                    target_amount=Decimal(str(target_amount)),
                    backing_mode=ReserveFundBackingMode.ACCOUNT,
                    backing_account_id=backing_account_id,
                    emergency_multiplier=emergency_multiplier,
                    target_date=target_date,
                )
            )
            return fund.id

    return _run_async_worker(_create)


def seed_irregular_item(
    fund_id: int,
    name: str,
    yearly_amount: str,
    *,
    category_id: int | None = None,
    due_month: int | None = None,
) -> int:
    """Add an item to an irregular fund via the REST API; return its ID."""
    resp = _client.post(
        f"{API_BASE}/reserve-funds/{fund_id}/items",
        json={
            "name": name,
            "yearly_amount": yearly_amount,
            "category_id": category_id,
            "due_month": due_month,
        },
    )
    resp.raise_for_status()
    return int(resp.json()["id"])


def delete_irregular_items_named(fund_id: int, name: str) -> None:
    """Delete an irregular fund's items called ``name`` (test cleanup)."""
    resp = _client.get(f"{API_BASE}/reserve-funds/{fund_id}/items")
    resp.raise_for_status()
    for item in resp.json():
        if item["name"] == name:
            _client.delete(
                f"{API_BASE}/reserve-funds/{fund_id}/items/{item['id']}"
            ).raise_for_status()


def primary_irregular_fund_id() -> int | None:
    """The irregular fund the gift total attaches to: the oldest live one.

    Mirrors ``IrregularItemService`` so a test can open the exact fund that
    carries the derived "Gifts" line regardless of other funds in the family.
    """
    from sqlalchemy import func, select

    from kaleta.db import AsyncSessionFactory
    from kaleta.models.reserve_fund import ReserveFund, ReserveFundKind

    async def _read() -> int | None:
        async with AsyncSessionFactory() as session:
            result = await session.execute(
                select(func.min(ReserveFund.id)).where(
                    ReserveFund.kind == ReserveFundKind.IRREGULAR,
                    ReserveFund.is_archived.is_(False),
                )
            )
            return result.scalar_one_or_none()

    return _run_async_worker(_read)


def delete_reserve_fund(fund_id: int) -> None:
    """Remove a reserve fund seeded by a test, to keep the shared family tidy."""
    from sqlalchemy import delete

    from kaleta.db import AsyncSessionFactory
    from kaleta.models.reserve_fund import ReserveFund

    async def _delete() -> None:
        async with AsyncSessionFactory() as session:
            await session.execute(delete(ReserveFund).where(ReserveFund.id == fund_id))
            await session.commit()

    _run_async_worker(_delete)


def archive_reserve_fund(fund_id: int) -> None:
    """Archive a reserve fund through the REST API, as its card's button does."""
    _client.post(f"{API_BASE}/reserve-funds/{fund_id}/archive").raise_for_status()


def delete_transaction(transaction_id: int) -> None:
    """Remove a transaction seeded by a test, to keep the shared ledger tidy."""
    from sqlalchemy import delete

    from kaleta.db import AsyncSessionFactory
    from kaleta.models.transaction import Transaction

    async def _delete() -> None:
        async with AsyncSessionFactory() as session:
            await session.execute(delete(Transaction).where(Transaction.id == transaction_id))
            await session.commit()

    _run_async_worker(_delete)


def disable_mfa_for_all() -> int:
    """Drop every second-factor enrolment in the e2e database.

    The suite shares one app and one login: an enrolment left behind by a
    failing test would lock every test that logs in after it out of the app.
    """

    async def _disable() -> int:
        from kaleta.db import AsyncSessionFactory
        from kaleta.services import MfaService

        async with AsyncSessionFactory() as session:
            return await MfaService(session).disable_all()

    return _run_async_worker(_disable)


def enrol_mfa_keeping_sessions() -> list[str]:
    """Turn two-factor on for the e2e login; return its recovery codes.

    A real confirmation ends every session of the login. Here the revocation
    watermark is put back afterwards, so that a browser already signed in with
    the password alone stays in, with no fresh second factor: the state in which
    a sensitive action asks for a step-up. Undo with ``disable_mfa_for_all``.
    """
    import time

    import pyotp

    async def _enrol() -> list[str]:
        from sqlalchemy import update

        from kaleta.db import AsyncSessionFactory
        from kaleta.models.user import User
        from kaleta.services import MfaService
        from kaleta.services.mfa_service import TOTP_INTERVAL

        if _family is None or _family.member_user_id is None:
            msg = "seed_helpers.configure was not given the e2e family"
            raise RuntimeError(msg)
        user_id = _family.member_user_id
        async with AsyncSessionFactory() as session:
            mfa = MfaService(session)
            enrolment = await mfa.begin_enrolment(user_id)
            code = pyotp.TOTP(enrolment.secret, interval=TOTP_INTERVAL).at(int(time.time()))
            codes = await mfa.confirm_enrolment(user_id, str(code))
            await session.execute(
                update(User).where(User.id == user_id).values(sessions_valid_from=None)
            )
            await session.commit()
            return codes

    return _run_async_worker(_enrol)


def seed_nbp_rate(on: datetime.date, currency: str, mid: str) -> int:
    """An NBP mid in the instance's ``public.nbp_rates``; return its ID."""
    from decimal import Decimal

    from kaleta.db import AsyncSessionFactory
    from kaleta.models.nbp_rate import NbpRate

    async def _create() -> int:
        async with AsyncSessionFactory.public() as public:
            row = NbpRate(date=on, currency=currency, mid=Decimal(mid))
            public.add(row)
            await public.commit()
            return row.id

    return _run_async_worker(_create)


def delete_nbp_rates() -> None:
    """Empty ``public.nbp_rates`` — the instance's rates are shared by every test."""
    from sqlalchemy import delete

    from kaleta.db import AsyncSessionFactory
    from kaleta.models.nbp_rate import NbpRate

    async def _delete() -> None:
        async with AsyncSessionFactory.public() as public:
            await public.execute(delete(NbpRate))
            await public.commit()

    _run_async_worker(_delete)


def seed_family_rate(on: datetime.date, from_currency: str, to_currency: str, rate: str) -> int:
    """A rate in the e2e family's own ``currency_rates``; return its ID."""
    from decimal import Decimal

    from kaleta.schemas.currency_rate import CurrencyRateCreate
    from kaleta.services import CurrencyRateService

    async def _create() -> int:
        from kaleta.db import AsyncSessionFactory

        async with AsyncSessionFactory() as session:
            row = await CurrencyRateService(session).create(
                CurrencyRateCreate(
                    date=on,
                    from_currency=from_currency,
                    to_currency=to_currency,
                    rate=Decimal(rate),
                )
            )
            return row.id

    return _run_async_worker(_create)


def delete_family_rate(rate_id: int) -> None:
    from kaleta.services import CurrencyRateService

    async def _delete() -> None:
        from kaleta.db import AsyncSessionFactory

        async with AsyncSessionFactory() as session:
            await CurrencyRateService(session).delete(rate_id)

    _run_async_worker(_delete)


def seed_loan_reminder(counterparty: str, principal: float) -> tuple[int, int]:
    """Lend ``principal`` due in 7 days and write its "loan due soon" reminder.

    Only this loan's reminder is written (not every producer), so loans other
    tests left behind do not add to the bell. Returns (loan id, reminder id).
    """
    from decimal import Decimal

    from kaleta.db import AsyncSessionFactory
    from kaleta.models.notification import Notification, NotificationKind, NotificationSource

    today = datetime.date.today()
    due = today + datetime.timedelta(days=7)
    loan_id = seed_personal_loan(counterparty, principal, due_at=due)

    async def _write() -> int:
        async with AsyncSessionFactory() as session:
            reminder = Notification(
                kind=NotificationKind.LOAN_DUE_SOON,
                source_kind=NotificationSource.PERSONAL_LOAN,
                source_id=loan_id,
                event_date=due,
                target_date=today,
                amount=Decimal(str(principal)),
                currency="PLN",
                variant="outgoing",
            )
            session.add(reminder)
            await session.commit()
            return reminder.id

    return loan_id, int(_run_async_worker(_write))


def clear_notifications() -> None:
    """Delete every reminder and the household's reminder settings (back to off)."""
    from sqlalchemy import delete

    from kaleta.db import AsyncSessionFactory
    from kaleta.models.notification import Notification, NotificationSettings

    async def _clear() -> None:
        async with AsyncSessionFactory() as session:
            await session.execute(delete(Notification))
            await session.execute(delete(NotificationSettings))
            await session.commit()

    _run_async_worker(_clear)


def reminders_enabled() -> bool:
    """Whether the household's reminders are on."""
    from kaleta.db import AsyncSessionFactory
    from kaleta.services import NotificationService

    async def _read() -> bool:
        async with AsyncSessionFactory() as session:
            return (await NotificationService(session).settings()).enabled

    return bool(_run_async_worker(_read))


def delete_personal_loan(loan_id: int) -> None:
    """Remove a loan seeded by a test."""
    from kaleta.db import AsyncSessionFactory
    from kaleta.services import PersonalLoanService

    async def _delete() -> None:
        async with AsyncSessionFactory() as session:
            await PersonalLoanService(session).delete_loan(loan_id)

    _run_async_worker(_delete)
