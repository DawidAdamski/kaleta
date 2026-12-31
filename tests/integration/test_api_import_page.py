# SPDX-License-Identifier: AGPL-3.0-or-later
"""The routes the import page calls (plan ``spa-import-wave-b``, lane W1).

``POST /imports/parse`` reads a file and keeps nothing; ``POST /imports``
imports it with the page's format, mapping and Remember; the history, the
formats and limits, the accounts by activity. Every statement is invented
here: numbers, names and amounts are made up.
"""

from __future__ import annotations

import datetime
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.config import settings
from kaleta.models.import_rule import ImportRule
from kaleta.models.import_run import ImportRun
from kaleta.models.transaction import Transaction
from tests.integration.browser_sessions import World
from tests.integration.conftest import create_account, create_category, transaction_payload

PARSE = "/api/v1/imports/parse"
IMPORT = "/api/v1/imports/"
RUNS = "/api/v1/imports/runs"
PROFILES = "/api/v1/imports/profiles"

#: Headers the alias detection knows: date, amount, description.
KNOWN_CSV = "date;amount;description\n2026-03-02;-12.50;Kawa Mokotów\n2026-03-05;3000.00;Wypłata\n"
#: Headers no alias knows: only a mapping reads it.
UNKNOWN_CSV = "Kiedy;Ile;Co\n2026-03-02;-12.50;Kawa Mokotów\n2026-03-05;3000.00;Wypłata\n"

#: The statement's own account: "55 1140 2004 0000 3302 8888 1205".
MBANK_NUMBER = "55114020040000330288881205"
#: Another own account the second row pays into.
SAVINGS_NUMBER = "66114020040000330277772468"
MBANK_CSV = (
    "#Numer rachunku\n"
    "55 1140 2004 0000 3302 8888 1205\n"
    "#Rodzaj rachunku\n"
    "EKONTO\n"
    "#Waluta\n"
    "PLN\n"
    "#Klient\n"
    "Jan Przykładowy\n"
    "#Za okres:\n"
    "2026-03-01;2026-03-31\n"
    "#Data operacji;#Data księgowania;#Opis operacji;#Tytuł;#Nadawca/Odbiorca;"
    "#Numer rachunku;#Kwota\n"
    "2026-03-04;2026-03-04;ZAKUP PRZY UŻYCIU KARTY;PIEKARNIA ZIARNO;;;-18.40\n"
    "2026-03-09;2026-03-09;PRZELEW WŁASNY;Oszczędności;Jan Przykładowy;"
    "66 1140 2004 0000 3302 7777 2468;-500.00\n"
).encode()

NO_MAPPING = {
    "date": None,
    "amount": None,
    "description": None,
    "notes": None,
    "payee": None,
    "counterparty_account": None,
    "debit": None,
    "credit": None,
    "date_format": "",
    "decimal_separator": "",
    "thousands_separator": "",
    "amounts_negative_for_expenses": True,
}
DATE_AMOUNT_DESCRIPTION = {**NO_MAPPING, "date": 0, "amount": 1, "description": 2}


async def _post(
    client: AsyncClient, url: str, body: bytes | str, params: dict[str, Any]
) -> Response:
    content = body.encode() if isinstance(body, str) else body
    return await client.post(
        url, content=content, params=params, headers={"Content-Type": "text/csv"}
    )


async def _written(session: AsyncSession) -> tuple[int, int, int]:
    counts = [
        int(await session.scalar(select(func.count()).select_from(model)) or 0)
        for model in (Transaction, ImportRun, ImportRule)
    ]
    return counts[0], counts[1], counts[2]


async def _categories(client: AsyncClient) -> dict[str, int]:
    expense = await create_category(client, name="Zakupy", type="expense")
    income = await create_category(client, name="Wpływy", type="income")
    return {
        "default_expense_category_id": expense["id"],
        "default_income_category_id": income["id"],
    }


async def _numbered(client: AsyncClient, name: str, number: str) -> dict[str, Any]:
    """An account carrying a statement number (create takes none, so it is set after)."""
    account = await create_account(client, name=name)
    resp = await client.put(
        f"/api/v1/accounts/{account['id']}", json={"external_account_number": number}
    )
    assert resp.status_code == 200, resp.text
    return account


def _readiness(categories: dict[str, int]) -> dict[str, int]:
    """The parse's names for the default categories."""
    return {
        "expense_category_id": categories["default_expense_category_id"],
        "income_category_id": categories["default_income_category_id"],
    }


# ── POST /imports/parse ───────────────────────────────────────────────────────


async def test_parse_reads_a_known_csv_and_keeps_nothing(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-CSV-006, KAL-CSV-042"""
    before = await _written(session)
    resp = await _post(api_client, PARSE, KNOWN_CSV, {"filename": "kawiarnia-2026-03.csv"})
    assert resp.status_code == 200, resp.text
    assert await _written(session) == before
    assert resp.json() == {
        "filename": "kawiarnia-2026-03.csv",
        "profile": "generic",
        "status": "ok",
        "encoding": "UTF-8",
        "error_key": None,
        "error_params": {},
        "file_errors": [],
        "row_errors": [],
        "has_mapping_step": True,
        "inspection": {
            "delimiter": ";",
            "headers": ["date", "amount", "description"],
            "sample_rows": [
                ["2026-03-02", "-12.50", "Kawa Mokotów"],
                ["2026-03-05", "3000.00", "Wypłata"],
            ],
            "total_rows": 2,
        },
        "column_mapping": DATE_AMOUNT_DESCRIPTION,
        "detected_mapping": DATE_AMOUNT_DESCRIPTION,
        "auto_mapping": DATE_AMOUNT_DESCRIPTION,
        "metadata": None,
        "row_count": 2,
        "preview": [
            {
                "row_index": 0,
                "date": "2026-03-02",
                "amount": "-12.50",
                "description": "Kawa Mokotów",
                "kind": "expense",
            },
            {
                "row_index": 1,
                "date": "2026-03-05",
                "amount": "3000.00",
                "description": "Wypłata",
                "kind": "income",
            },
        ],
        "counts": {"expense": 1, "income": 1, "transfer": 0},
        "rule": None,
        "filename_pattern": "kawiarnia-*.csv",
        "account_id": None,
        "statement_match": None,
        "remember_mapping": True,
        "readiness": {
            "stage": "settings",
            "reason_key": "import.select_account_hint",
            "reason_params": {},
        },
        "currency_warning": False,
    }


async def test_parse_asks_for_a_mapping_then_reads_with_the_one_sent(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-CSV-005, KAL-CSV-007"""
    account = await create_account(api_client, name="Revolut PLN")
    categories = await _categories(api_client)
    first = (await _post(api_client, PARSE, UNKNOWN_CSV, {"filename": "revolut.csv"})).json()
    assert (first["status"], first["readiness"]["stage"]) == ("needs_mapping", "mapping")
    assert first["inspection"]["headers"] == ["Kiedy", "Ile", "Co"]
    assert first["row_count"] == 0

    settings_sent = {"filename": "revolut.csv", "account_id": account["id"], "new_file": "false"}
    settings_sent |= _readiness(categories)
    only_date = await _post(api_client, PARSE, UNKNOWN_CSV, {**settings_sent, "date": 0})
    body = only_date.json()
    assert body["status"] == "needs_mapping"
    assert body["file_errors"] == [
        "Description column is required.",
        "Amount column (or debit/credit columns) is required.",
    ]

    mapped = await _post(
        api_client, PARSE, UNKNOWN_CSV, {**settings_sent, "date": 0, "amount": 1, "description": 2}
    )
    body = mapped.json()
    assert body["status"] == "ok"
    assert body["column_mapping"] == DATE_AMOUNT_DESCRIPTION
    assert body["auto_mapping"] is None
    assert body["account_id"] == account["id"]
    assert body["readiness"] == {"stage": "preview", "reason_key": None, "reason_params": {}}
    assert [row["amount"] for row in body["preview"]] == ["-12.50", "3000.00"]


async def test_parse_answers_a_bad_file_or_mapping_without_a_crash(
    api_client: AsyncClient,
) -> None:
    """A column past the last one and a short record are file and row problems, not a 500."""
    wide = await _post(
        api_client,
        PARSE,
        UNKNOWN_CSV,
        {"filename": "revolut.csv", "date": 0, "amount": 5, "description": 2},
    )
    assert wide.status_code == 200, wide.text
    assert wide.json()["status"] == "needs_mapping"
    assert wide.json()["file_errors"] == [
        "Column 6 is not in this file. Headers: ['Kiedy', 'Ile', 'Co']"
    ]

    short = await _post(
        api_client, PARSE, "date;amount;description\n2026-03-02;-12.50\n", {"filename": "a.csv"}
    )
    assert short.status_code == 200, short.text
    assert [row["amount"] for row in short.json()["preview"]] == ["-12.50"]


async def test_parse_takes_the_filename_rule_over_what_was_sent(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-CSV-015, KAL-CSV-018"""
    mbank = await create_account(api_client, name="mBank PLN")
    cash = await create_account(api_client, name="Cash")
    rule = await api_client.post(
        "/api/v1/import-rules/",
        json={
            "filename_pattern": "mbank-*.csv",
            "account_id": mbank["id"],
            "column_mapping": {"date": 0, "amount": 1, "description": 2},
        },
    )
    assert rule.status_code == 201, rule.text
    params = {"filename": "mbank-2025-11.csv", "account_id": cash["id"]}

    upload = (await _post(api_client, PARSE, UNKNOWN_CSV, params)).json()
    assert upload["rule"] == {
        "id": rule.json()["id"],
        "filename_pattern": "mbank-*.csv",
        "account_id": mbank["id"],
        "column_mapping": DATE_AMOUNT_DESCRIPTION,
    }
    assert upload["account_id"] == mbank["id"]
    assert upload["filename_pattern"] == "mbank-*.csv"
    assert upload["status"] == "ok"
    assert upload["auto_mapping"] == DATE_AMOUNT_DESCRIPTION

    # A re-parse takes the account as the page now holds it.
    again = (await _post(api_client, PARSE, UNKNOWN_CSV, {**params, "new_file": "false"})).json()
    assert (again["rule"], again["account_id"], again["status"]) == (
        None,
        cash["id"],
        "needs_mapping",
    )


async def test_parse_finds_the_account_by_the_statement_number(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-CSV-041, KAL-CSV-004, KAL-CSV-012"""
    konto = await _numbered(api_client, "mBank PLN", MBANK_NUMBER)
    await _numbered(api_client, "Oszczędności", SAVINGS_NUMBER)
    categories = await _categories(api_client)
    resp = await _post(
        api_client,
        PARSE,
        MBANK_CSV,
        {"filename": "88881205_260301_260331.csv", **_readiness(categories)},
    )
    body = resp.json()
    assert body["profile"] == "mbank"
    assert body["has_mapping_step"] is False
    assert body["account_id"] == konto["id"]
    assert body["statement_match"] == {"auto_matched": True, "ambiguous": False}
    assert body["remember_mapping"] is False
    assert body["filename_pattern"] == "88881205_*_*.csv"
    assert body["metadata"] == {
        "client_name": "Jan Przykładowy",
        "account_type": "EKONTO",
        "currency": "PLN",
        "account_number": "55 1140 2004 0000 3302 8888 1205",
        "date_from": "2026-03-01",
        "date_to": "2026-03-31",
    }
    assert body["counts"] == {"expense": 1, "income": 0, "transfer": 1}
    assert [row["kind"] for row in body["preview"]] == ["expense", "transfer"]
    assert body["readiness"] == {"stage": "preview", "reason_key": None, "reason_params": {}}
    assert body["currency_warning"] is False


async def test_parse_warns_of_a_currency_the_account_does_not_have(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-CSV-003"""
    euro = await create_account(api_client, name="mBank EUR", currency="EUR")
    categories = await _categories(api_client)
    params = {
        "filename": "wyciag.csv",
        "account_id": euro["id"],
        "new_file": "false",
        **_readiness(categories),
    }
    body = (await _post(api_client, PARSE, MBANK_CSV, params)).json()
    assert body["currency_warning"] is True
    assert body["readiness"] == {
        "stage": "settings",
        "reason_key": "import.currency_mismatch_block",
        "reason_params": {"file": "PLN", "account": "EUR"},
    }


async def test_parse_reports_a_number_two_accounts_carry(api_client: AsyncClient) -> None:
    """Covers: KAL-API-008, KAL-CSV-046

    The file still parsed: the page queues it with no account and says why. A
    batch account sent with the upload stays the file's account.
    """
    await _numbered(api_client, "Konto A", MBANK_NUMBER)
    await _numbered(api_client, "Konto B", MBANK_NUMBER)
    body = (await _post(api_client, PARSE, MBANK_CSV, {"filename": "wyciag.csv"})).json()
    assert body["status"] == "ok"
    assert body["account_id"] is None
    assert body["statement_match"] == {"auto_matched": False, "ambiguous": True}

    batch = await create_account(api_client, name="Gotówka")
    params = {"filename": "wyciag.csv", "account_id": batch["id"], "new_file": "true"}
    body = (await _post(api_client, PARSE, MBANK_CSV, params)).json()
    assert body["account_id"] == batch["id"]
    assert body["statement_match"] == {"auto_matched": False, "ambiguous": True}


async def test_parse_refuses_what_the_server_does_not_read(
    api_client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-SEC-004"""
    before = await _written(session)
    wrong_type = await _post(api_client, PARSE, KNOWN_CSV, {"filename": "wyciag.pdf"})
    assert wrong_type.status_code == 422
    error = wrong_type.json()["error"]
    assert (error["code"], error["message_key"]) == (
        "unsupported_file_type",
        "import.unsupported_file_type",
    )
    assert error["params"] == {"extensions": ".csv, .qif, .mt940, .940, .sta, .xlsx"}

    empty = await _post(api_client, PARSE, b"", {"filename": "pusty.csv"})
    assert empty.status_code == 422

    monkeypatch.setattr(settings, "max_upload_bytes", 2 * 1024 * 1024)
    too_large = await _post(api_client, PARSE, b"x" * (2 * 1024 * 1024 + 1), {"filename": "a.csv"})
    assert too_large.status_code == 413
    error = too_large.json()["error"]
    assert (error["code"], error["message_key"], error["params"]) == (
        "payload_too_large",
        "import.file_too_large",
        {"limit_mb": "2"},
    )
    at_cap_body = KNOWN_CSV.encode().ljust(2 * 1024 * 1024, b"\n")
    at_cap = await _post(api_client, PARSE, at_cap_body, {"filename": "a.csv"})
    assert at_cap.status_code == 200
    assert await _written(session) == before


async def test_parse_and_import_refuse_an_account_of_another_family(world: World) -> None:
    """Another family's account is not there: 404, as an unknown one."""
    http = world.new_browser().http
    for family in (world.kowalscy, world.nowakowie):
        await world.new_browser().sign_in(family)
    ours = {"Authorization": f"Bearer {await world.kowalscy.bearer_token()}"}
    theirs = {"Authorization": f"Bearer {await world.nowakowie.bearer_token()}"}
    created = await http.post(
        "/api/v1/accounts/", json={"name": "Ich konto", "type": "checking"}, headers=theirs
    )
    assert created.status_code == 201, created.text
    their_account = created.json()["id"]
    headers = {**ours, "Content-Type": "text/csv"}

    parse = await http.post(
        PARSE,
        content=KNOWN_CSV.encode(),
        params={"filename": "a.csv", "account_id": their_account},
        headers=headers,
    )
    assert parse.status_code == 404
    imported = await http.post(
        IMPORT,
        content=KNOWN_CSV.encode(),
        params={
            "filename": "a.csv",
            "account_id": their_account,
            "default_expense_category_id": 1,
            "default_income_category_id": 2,
        },
        headers=headers,
    )
    assert imported.status_code == 404
    assert (await world.nowakowie.rows())["accounts"] == [(their_account, "Ich konto")]


# ── POST /imports with the page's settings ───────────────────────────────────


async def test_import_with_the_pages_mapping_remembers_the_rule(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-CSV-014, KAL-CSV-011, KAL-CSV-002"""
    account = await create_account(api_client, name="Revolut PLN")
    categories = await _categories(api_client)
    params: dict[str, Any] = {
        "filename": "revolut-2026-03.csv",
        "account_id": account["id"],
        **categories,
        "profile": "generic",
        "date": 0,
        "amount": 1,
        "description": 2,
        "pairing_days": 0,
        "remember": "true",
    }
    first = await _post(api_client, IMPORT, UNKNOWN_CSV, params)
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["imported_count"] == 2
    assert body["transfer_window"] == {"date_from": "2026-03-02", "date_to": "2026-03-05"}
    assert body["saved_rule_pattern"] == "revolut-*.csv"
    assert body["rule_error"] is None
    rule = await session.get(ImportRule, body["saved_rule_id"])
    assert rule is not None
    assert (rule.account_id, rule.delimiter, rule.last_used_at is not None) == (
        account["id"],
        ";",
        True,
    )
    assert rule.column_mapping == DATE_AMOUNT_DESCRIPTION

    again = await _post(api_client, IMPORT, UNKNOWN_CSV, {**params, "remember": "false"})
    assert again.status_code == 409
    error = again.json()["error"]
    assert (error["code"], error["message_key"], error["params"]) == (
        "duplicate_file",
        "import.duplicate_file",
        {"import_run_id": str(body["import_run_id"])},
    )

    reimport = await _post(
        api_client, IMPORT, UNKNOWN_CSV, {**params, "remember": "false", "allow_reimport": "true"}
    )
    assert reimport.status_code == 201, reimport.text
    assert reimport.json()["imported_count"] == 0
    assert reimport.json()["skipped"] == [
        {
            "row_index": 0,
            "reason": "duplicate",
            "date": "2026-03-02",
            "amount": "12.50",
            "type": "expense",
            "description": "Kawa Mokotów",
        },
        {
            "row_index": 1,
            "reason": "duplicate",
            "date": "2026-03-05",
            "amount": "3000.00",
            "type": "income",
            "description": "Wypłata",
        },
    ]


async def test_import_marks_the_matched_rule_used(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-CSV-016"""
    account = await create_account(api_client, name="mBank PLN")
    categories = await _categories(api_client)
    created = await api_client.post(
        "/api/v1/import-rules/",
        json={
            "filename_pattern": "mbank-*.csv",
            "account_id": account["id"],
            "column_mapping": {"date": 0, "amount": 1, "description": 2},
        },
    )
    rule_id = created.json()["id"]
    resp = await _post(
        api_client, IMPORT, UNKNOWN_CSV, {"filename": "mbank-2026-03.csv", **categories}
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["account_id"] == account["id"]
    assert resp.json()["saved_rule_id"] is None
    rule = await session.get(ImportRule, rule_id)
    assert rule is not None
    await session.refresh(rule)
    assert rule.last_used_at is not None


async def test_import_refuses_more_rows_than_the_cap_and_a_wrong_type(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-SEC-004, KAL-API-008"""
    account = await create_account(api_client, name="Revolut PLN")
    categories = await _categories(api_client)
    params = {"filename": "a.csv", "account_id": account["id"], **categories}
    monkeypatch.setattr(settings, "api_import_max_rows", 1)
    over = await _post(api_client, IMPORT, KNOWN_CSV, params)
    assert over.status_code == 413
    error = over.json()["error"]
    assert (error["message_key"], error["params"]) == (
        "import.too_many_rows",
        {"count": "2", "limit": "1"},
    )
    wrong = await _post(api_client, IMPORT, KNOWN_CSV, {**params, "filename": "a.txt"})
    assert (wrong.status_code, wrong.json()["error"]["code"]) == (422, "unsupported_file_type")
    days = await _post(api_client, IMPORT, KNOWN_CSV, {**params, "pairing_days": 31})
    assert days.status_code == 422


# ── history, formats, accounts by activity ───────────────────────────────────


async def test_runs_list_the_latest_imports(api_client: AsyncClient) -> None:
    """Covers: KAL-CSV-008"""
    account = await create_account(api_client, name="Revolut PLN")
    categories = await _categories(api_client)
    for name in ("revolut-01.csv", "revolut-02.csv"):
        body = KNOWN_CSV if name.endswith("01.csv") else UNKNOWN_CSV
        resp = await _post(
            api_client,
            IMPORT,
            body,
            {
                "filename": name,
                "account_id": account["id"],
                "date": 0,
                "amount": 1,
                "description": 2,
                **categories,
            },
        )
        assert resp.status_code == 201, resp.text
    runs = (await api_client.get(RUNS)).json()
    assert [
        (r["filename"], r["account_name"], r["imported_count"], r["skipped_count"], r["profile"])
        for r in runs
    ] == [
        ("revolut-02.csv", "Revolut PLN", 0, 2, "generic"),
        ("revolut-01.csv", "Revolut PLN", 2, 0, "generic"),
    ]
    assert [r["filename"] for r in (await api_client.get(RUNS, params={"limit": 1})).json()] == [
        "revolut-02.csv"
    ]
    assert (await api_client.get(RUNS, params={"limit": 0})).status_code == 422


async def test_profiles_name_the_formats_and_the_limits(api_client: AsyncClient) -> None:
    """Covers: KAL-SEC-004"""
    resp = await api_client.get(PROFILES)
    assert resp.status_code == 200
    assert resp.json() == {
        "profiles": [
            {
                "key": "generic",
                "label_key": "import.profile_generic",
                "icon": "table_chart",
                "enabled": True,
                "has_mapping_step": True,
                "has_metadata": False,
            },
            {
                "key": "mbank",
                "label_key": "import.profile_mbank",
                "icon": "account_balance",
                "enabled": True,
                "has_mapping_step": False,
                "has_metadata": True,
            },
            {
                "key": "wise",
                "label_key": "import.profile_wise",
                "icon": "language",
                "enabled": True,
                "has_mapping_step": False,
                "has_metadata": True,
            },
        ],
        "accepted_extensions": [".csv", ".qif", ".mt940", ".940", ".sta", ".xlsx"],
        "max_upload_bytes": settings.max_upload_bytes,
        "max_rows": settings.api_import_max_rows,
        "max_files": 20,
    }


async def test_accounts_by_activity_say_which_are_stale(api_client: AsyncClient) -> None:
    """Covers: KAL-CSV-008, KAL-CSV-009"""
    fresh = await create_account(api_client, name="mBank PLN")
    await create_account(api_client, name="Gotówka")
    category = await create_category(api_client, name="Zakupy")
    today = datetime.date.today().isoformat()
    row = await api_client.post(
        "/api/v1/transactions/",
        json=transaction_payload(fresh["id"], category["id"], date=today),
    )
    assert row.status_code == 201, row.text
    listed = (await api_client.get("/api/v1/accounts/", params={"order": "activity"})).json()
    assert [(a["name"], a["stale"], a["newest_transaction_date"]) for a in listed] == [
        ("Gotówka", True, None),
        ("mBank PLN", False, today),
    ]
