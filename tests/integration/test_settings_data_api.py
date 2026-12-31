# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the API gives the Data tab of Settings, and how it refuses.

Rates, the NBP fetch, the backup, clearing and example data, through real browser
sessions (``tests.integration.browser_sessions``) in two families. Restore, clear
and the two seeds take a browser session only; every write has its refusals.

Covers: KAL-SET-013, KAL-SET-014, KAL-SET-015, KAL-SET-016, KAL-SET-033,
KAL-FXR-004, KAL-FXR-005, KAL-FXR-006
"""

from __future__ import annotations

import asyncio
import io
import json
import struct
import zipfile
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from kaleta.api.v1 import backup as backup_route
from kaleta.api.v1 import currency_rates as rates_route
from kaleta.auth.login_rate_limit import MemoryStore, SendThrottle
from kaleta.exceptions import ExternalServiceError
from kaleta.services import backup_service
from kaleta.services.nbp_rate_service import NbpRateService
from tests.integration.browser_sessions import ACCOUNTS, Browser, Family, World

RATES = "/api/v1/currency-rates"
BACKUP = "/api/v1/backup"
RESTORE = "/api/v1/backup/restore"
CLEAR = "/api/v1/data/clear"
SEED = "/api/v1/data/seed"
RESET = "/api/v1/data/seed/reset"

EUR_ACCOUNT = {"name": "Konto EUR", "type": "checking", "balance": "100.00", "currency": "EUR"}
PLN_ACCOUNT = {"name": "Konto główne", "type": "checking", "balance": "100.00", "currency": "PLN"}
#: KAL-FXR-004: the family's own EUR→PLN rate on 2024-07-19.
OWN_RATE = {"date": "2024-07-19", "from_currency": "eur", "to_currency": "PLN", "rate": "4.1000"}


@pytest.fixture
def family(world: World) -> Family:
    return world.kowalscy


@pytest.fixture
async def laptop(world: World, family: Family) -> Browser:
    signed_in = world.new_browser()
    await signed_in.sign_in(family)
    return signed_in


@pytest.fixture
async def other_laptop(world: World) -> Browser:
    """Signed in to the other family."""
    signed_in = world.new_browser()
    await signed_in.sign_in(world.nowakowie)
    return signed_in


def _refusal(response: httpx.Response) -> tuple[int, str, str | None, str | None]:
    error: dict[str, Any] = response.json()["error"]
    return response.status_code, error["code"], error.get("message_key"), error.get("field")


async def _accounts(browser: Browser) -> list[str]:
    response = await browser.http.get(ACCOUNTS)
    assert response.status_code == 200, response.text
    return [account["name"] for account in response.json()]


async def _add_account(browser: Browser, payload: dict[str, str]) -> None:
    response = await browser.http.post(ACCOUNTS, json=payload, headers=await browser.proof())
    assert response.status_code == 201, response.text


# ── Exchange rates ───────────────────────────────────────────────────────────


async def test_a_rate_is_stored_with_its_inverse_and_listed_for_the_pair(
    laptop: Browser,
) -> None:
    """Covers: KAL-FXR-004, KAL-FXR-006"""
    await _add_account(laptop, EUR_ACCOUNT)

    created = await laptop.http.post(RATES, json=OWN_RATE, headers=await laptop.proof())

    assert created.status_code == 201, created.text
    assert [(r["from_currency"], r["to_currency"], r["rate"]) for r in created.json()] == [
        ("EUR", "PLN", "4.100000"),
        ("PLN", "EUR", "0.243902"),
    ]
    overview = (await laptop.http.get(RATES, params={"currency": "PLN"})).json()
    assert overview["default_currency"] == "PLN"
    assert overview["foreign_currencies"] == ["EUR"]
    assert overview["form_from_currency"] == "EUR"
    assert "PLN" not in overview["form_currencies"]
    [row] = overview["rates"]
    assert (row["date"], row["rate"], row["source"], row["deletable"]) == (
        "2024-07-19",
        "4.100000",
        "family",
        True,
    )
    assert row["key"] == f"family:{row['id']}"


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"date": ""}, (422, "validation_error", None, "date")),
        ({"date": "2024-02-30"}, (422, "validation_error", None, "date")),
        (
            {"from_currency": "PLN"},
            (422, "validation_error", "errors.data.rate_same_currency", "from_currency"),
        ),
        ({"rate": "0"}, (422, "validation_error", None, "rate")),
        (
            {"rate": "999999999"},
            (422, "validation_error", "errors.data.rate_inverse_too_small", "rate"),
        ),
        # NUMERIC(15, 6) holds less than a billion.
        ({"rate": "1000000000"}, (422, "validation_error", None, "rate")),
        (
            {"rate": "0.0000004"},
            (422, "validation_error", "errors.data.rate_too_small", "rate"),
        ),
    ],
)
async def test_a_rate_that_cannot_be_stored_is_refused(
    laptop: Browser, change: dict[str, str], expected: tuple[Any, ...]
) -> None:
    """Covers: KAL-FXR-006

    An empty or impossible date is refused, no longer replaced by today.
    """
    response = await laptop.http.post(
        RATES, json={**OWN_RATE, **change}, headers=await laptop.proof()
    )

    status, code, key, field = _refusal(response)
    assert (status, code, field) == expected[:2] + expected[3:]
    if expected[2] is not None:
        assert key == expected[2]
    overview = (await laptop.http.get(RATES, params={"currency": "PLN"})).json()
    assert overview["rates"] == []


async def test_a_rate_is_rounded_half_up_to_six_places(laptop: Browser) -> None:
    """Covers: KAL-FXR-006"""
    created = await laptop.http.post(
        RATES,
        json={**OWN_RATE, "rate": "4.1234565", "also_inverse": False},
        headers=await laptop.proof(),
    )

    assert created.status_code == 201, created.text
    assert [row["rate"] for row in created.json()] == ["4.123457"]


async def test_only_the_familys_own_rate_can_be_deleted(
    laptop: Browser, other_laptop: Browser
) -> None:
    """Another family's rate id answers 404, and that rate stays."""
    await _add_account(other_laptop, EUR_ACCOUNT)
    theirs = await other_laptop.http.post(
        RATES, json={**OWN_RATE, "also_inverse": False}, headers=await other_laptop.proof()
    )
    their_id = theirs.json()[0]["id"]

    foreign = await laptop.http.delete(f"{RATES}/{their_id}", headers=await laptop.proof())

    assert _refusal(foreign)[:3] == (404, "not_found", "errors.data.rate_not_found")
    their_rates = (await other_laptop.http.get(RATES, params={"currency": "PLN"})).json()
    assert [row["id"] for row in their_rates["rates"]] == [their_id]

    own = await other_laptop.http.delete(f"{RATES}/{their_id}", headers=await other_laptop.proof())
    again = await other_laptop.http.delete(
        f"{RATES}/{their_id}", headers=await other_laptop.proof()
    )
    assert (own.status_code, again.status_code) == (204, 404)


# ── NBP ──────────────────────────────────────────────────────────────────────


def _table_a() -> bytes:
    return json.dumps(
        [
            {
                "table": "A",
                "no": "140/A/NBP/2024",
                "effectiveDate": "2024-07-22",
                "rates": [{"code": "EUR", "mid": 4.25}, {"code": "USD", "mid": 3.9}],
            }
        ]
    ).encode("utf-8")


@pytest.fixture
def nbp(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """NBP answers KAL-FXR-001's table; a throttle of the test's own; the calls made."""
    calls: list[str] = []

    def _get(url: str) -> bytes:
        calls.append(url)
        return _table_a()

    monkeypatch.setattr(NbpRateService, "default_http_get", staticmethod(_get))
    throttle = SendThrottle(interval_seconds=15 * 60, store=MemoryStore())
    monkeypatch.setattr(rates_route, "nbp_fetch_throttle", throttle)
    return calls


async def test_the_nbp_fetch_is_throttled_for_the_instance_after_a_success(
    laptop: Browser, other_laptop: Browser, nbp: list[str]
) -> None:
    """Covers: KAL-FXR-005"""
    await _add_account(laptop, EUR_ACCOUNT)

    fetched = await laptop.http.post(f"{RATES}/nbp", headers=await laptop.proof())
    again = await other_laptop.http.post(f"{RATES}/nbp", headers=await other_laptop.proof())

    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["effective_date"] == "2024-07-22"
    assert fetched.json()["currencies_stored"] == 2
    assert len(nbp) == 1
    error = again.json()["error"]
    assert (again.status_code, error["code"], error["message_key"]) == (
        409,
        "nbp_throttled",
        "settings.nbp_throttled",
    )
    assert error["params"]["minutes"] == "15"


async def test_two_fetches_at_once_call_nbp_once(
    laptop: Browser, other_laptop: Browser, nbp: list[str]
) -> None:
    """Covers: KAL-FXR-005"""
    first, second = await asyncio.gather(
        laptop.http.post(f"{RATES}/nbp", headers=await laptop.proof()),
        other_laptop.http.post(f"{RATES}/nbp", headers=await other_laptop.proof()),
    )

    assert sorted([first.status_code, second.status_code]) == [200, 409]
    assert len(nbp) == 1


async def test_a_failed_fetch_may_be_tried_again_at_once(
    laptop: Browser, nbp: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-FXR-005"""

    def _offline(url: str) -> bytes:
        nbp.append(url)
        raise ExternalServiceError("NBP is unreachable")

    with monkeypatch.context() as offline:
        offline.setattr(NbpRateService, "default_http_get", staticmethod(_offline))
        failed = await laptop.http.post(f"{RATES}/nbp", headers=await laptop.proof())
    retried = await laptop.http.post(f"{RATES}/nbp", headers=await laptop.proof())

    assert (failed.status_code, retried.status_code) == (503, 200)
    assert len(nbp) == 2


async def test_an_nbp_row_is_listed_as_the_instances_and_cannot_be_deleted(
    laptop: Browser, nbp: list[str]
) -> None:
    """Covers: KAL-FXR-004"""
    await _add_account(laptop, EUR_ACCOUNT)
    assert (await laptop.http.post(f"{RATES}/nbp", headers=await laptop.proof())).is_success

    [row] = (await laptop.http.get(RATES, params={"currency": "PLN"})).json()["rates"]

    assert (row["source"], row["deletable"], row["rate"]) == ("nbp", False, "4.250000")
    deleted = await laptop.http.delete(f"{RATES}/{row['id']}", headers=await laptop.proof())
    assert deleted.status_code == 404
    assert len((await laptop.http.get(RATES, params={"currency": "PLN"})).json()["rates"]) == 1


# ── Backup ───────────────────────────────────────────────────────────────────


async def test_the_backup_downloads_and_restores(laptop: Browser) -> None:
    """Covers: KAL-SET-014, KAL-SET-015"""
    await _add_account(laptop, PLN_ACCOUNT)

    download = await laptop.http.get(BACKUP)

    assert download.status_code == 200
    assert download.headers["content-type"] == "application/zip"
    assert download.headers["cache-control"] == "no-store"
    disposition = download.headers["content-disposition"]
    assert disposition.startswith('attachment; filename="kaleta_backup_')
    assert disposition.endswith('.zip"')
    with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
        assert "metadata.json" in archive.namelist()

    await laptop.http.post(CLEAR, json={"confirm": "DELETE"}, headers=await laptop.proof())
    assert await _accounts(laptop) == []
    restored = await laptop.http.post(
        RESTORE, content=download.content, headers=await laptop.proof()
    )

    assert restored.status_code == 200, restored.text
    assert restored.json()["tables"]["accounts"] == 1
    assert restored.json()["total"] == sum(restored.json()["tables"].values())
    assert await _accounts(laptop) == ["Konto główne"]


def _zip(files: dict[str, str], method: int = zipfile.ZIP_DEFLATED) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", method) as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return buffer.getvalue()


def _rewrite(backup: bytes, name: str, change: Callable[[Any], Any]) -> bytes:
    """``backup`` with one member's JSON changed."""
    with zipfile.ZipFile(io.BytesIO(backup)) as archive:
        files = {info.filename: archive.read(info).decode("utf-8") for info in archive.infolist()}
    files[name] = json.dumps(change(json.loads(files[name])))
    return _zip(files)


def _metadata(backup: bytes) -> dict[str, Any]:
    with zipfile.ZipFile(io.BytesIO(backup)) as archive:
        meta: dict[str, Any] = json.loads(archive.read("metadata.json"))
    return meta


def _forged_size(real_bytes: int) -> bytes:
    """A deflated ``metadata.json`` of ``real_bytes`` whose directory says 10 bytes."""
    data = bytearray(_zip({"metadata.json": " " * real_bytes}))
    directory = data.index(b"PK\x01\x02")
    data[directory + 24 : directory + 28] = struct.pack("<I", 10)
    return bytes(data)


def _encrypted() -> bytes:
    """A member flagged as encrypted, in its header and in the directory."""
    data = bytearray(_zip({"metadata.json": "{}"}))
    directory = data.index(b"PK\x01\x02")
    data[6] |= 1
    data[directory + 8] |= 1
    return bytes(data)


def _corrupt_stream() -> bytes:
    data = bytearray(_zip({"metadata.json": "{}" * 100}))
    start = 30 + len("metadata.json")
    data[start : start + 4] = b"\xff\xff\xff\xff"
    return bytes(data)


@pytest.fixture
async def backup(laptop: Browser) -> bytes:
    """A real backup of the family with one account, downloaded through the API."""
    await _add_account(laptop, PLN_ACCOUNT)
    response = await laptop.http.get(BACKUP)
    assert response.status_code == 200, response.text
    return response.content


@pytest.mark.parametrize(
    ("body", "key"),
    [
        (b"col1,col2\n1,2\n", "errors.data.backup_not_zip"),
        (b"PK\x03\x04 broken", "errors.data.backup_not_zip"),
        (_zip({"accounts.json": "[]"}), "errors.data.backup_missing_metadata"),
        (_zip({"metadata.json": "{not json"}), "errors.data.backup_damaged"),
        (_zip({"metadata.json": "[" * 100_000}), "errors.data.backup_damaged"),
        (_zip({"metadata.json": "1" * 5000}), "errors.data.backup_damaged"),
        (
            _zip({"metadata.json": json.dumps({"version": "1", "alembic_revision": "0000"})}),
            "errors.data.backup_revision_mismatch",
        ),
        (
            _zip({"metadata.json": json.dumps({"version": "2", "alembic_revision": "x"})}),
            "errors.data.backup_version",
        ),
        (_zip({"metadata.json": "{}"}, zipfile.ZIP_BZIP2), "errors.data.backup_damaged"),
        (_zip({"metadata.json": "{}"}, zipfile.ZIP_LZMA), "errors.data.backup_damaged"),
        (_encrypted(), "errors.data.backup_damaged"),
        # Unpacked in chunks, the member stops at its declared 10 bytes and fails its check.
        (_forged_size(8 * 1024 * 1024), "errors.data.backup_not_zip"),
    ],
)
async def test_a_file_that_is_not_a_backup_is_refused_and_changes_nothing(
    laptop: Browser, body: bytes, key: str
) -> None:
    """Covers: KAL-SET-016"""
    await _add_account(laptop, PLN_ACCOUNT)

    response = await laptop.http.post(RESTORE, content=body, headers=await laptop.proof())

    assert _refusal(response)[:3] == (422, "validation_error", key)
    assert await _accounts(laptop) == ["Konto główne"]


async def test_a_broken_deflate_stream_is_refused(laptop: Browser) -> None:
    """Covers: KAL-SET-016"""
    response = await laptop.http.post(
        RESTORE, content=_corrupt_stream(), headers=await laptop.proof()
    )

    status, code, key, _field = _refusal(response)
    assert (status, code) == (422, "validation_error")
    assert key in {"errors.data.backup_damaged", "errors.data.backup_not_zip"}


def _duplicate_first(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [rows[0], dict(rows[0])]


def _second_lacks_a_column(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    other = {key: value for key, value in rows[0].items() if key != "name"}
    return [rows[0], {**other, "id": rows[0]["id"] + 1}]


def _bad_timestamp(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**rows[0], "created_at": "not a date"}]


def _unknown_column(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**rows[0], "nickname": "Konto"}]


@pytest.mark.parametrize(
    ("change", "key"),
    [
        (_duplicate_first, "errors.data.backup_rows_rejected"),
        (_second_lacks_a_column, "errors.data.backup_damaged"),
        (_bad_timestamp, "errors.data.backup_damaged"),
        (_unknown_column, "errors.data.backup_unknown_columns"),
    ],
)
async def test_a_backup_with_rows_that_do_not_fit_is_refused_and_rolled_back(
    laptop: Browser,
    backup: bytes,
    change: Callable[[list[dict[str, Any]]], list[dict[str, Any]]],
    key: str,
) -> None:
    """Covers: KAL-SET-016

    The restore has deleted the family's rows by the time a row fails; they come back.
    """
    await _add_account(laptop, EUR_ACCOUNT)
    broken = _rewrite(backup, "accounts.json", change)

    response = await laptop.http.post(RESTORE, content=broken, headers=await laptop.proof())

    assert _refusal(response)[:3] == (422, "validation_error", key)
    assert await _accounts(laptop) == ["Konto EUR", "Konto główne"]


async def test_a_backup_that_unpacks_past_the_cap_is_refused(
    laptop: Browser, backup: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The unpacked bytes are counted as they come, whatever the archive declares."""
    monkeypatch.setattr(backup_service, "MAX_RESTORE_UNPACKED_BYTES", len(backup))
    padded = _rewrite(backup, "metadata.json", lambda meta: {**meta, "pad": " " * len(backup)})
    assert _metadata(padded)["version"] == "1"

    response = await laptop.http.post(RESTORE, content=padded, headers=await laptop.proof())

    assert _refusal(response)[:3] == (
        422,
        "validation_error",
        "errors.data.backup_too_large_unpacked",
    )
    assert await _accounts(laptop) == ["Konto główne"]


async def test_restoring_leaves_the_other_family_alone(
    laptop: Browser, other_laptop: Browser, backup: bytes
) -> None:
    """Covers: KAL-SET-015"""
    await _add_account(other_laptop, EUR_ACCOUNT)
    await _add_account(laptop, EUR_ACCOUNT)

    restored = await laptop.http.post(RESTORE, content=backup, headers=await laptop.proof())

    assert restored.status_code == 200, restored.text
    assert await _accounts(laptop) == ["Konto główne"]
    assert await _accounts(other_laptop) == ["Konto EUR"]


async def test_a_backup_over_the_limit_is_refused_before_it_is_read(
    laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(backup_route, "MAX_RESTORE_BYTES", 1024)

    response = await laptop.http.post(RESTORE, content=b"PK" * 1024, headers=await laptop.proof())

    assert _refusal(response)[:3] == (413, "payload_too_large", "errors.data.backup_too_large")


async def test_the_ledger_csv_is_not_kept_by_caches(laptop: Browser) -> None:
    """Covers: KAL-SET-020"""
    response = await laptop.http.get("/api/v1/transactions/export")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-disposition"].startswith(
        'attachment; filename="kaleta_ledger_'
    )


# ── Clearing ─────────────────────────────────────────────────────────────────


async def test_clearing_needs_the_typed_word(laptop: Browser, other_laptop: Browser) -> None:
    """Covers: KAL-SET-013"""
    await _add_account(laptop, PLN_ACCOUNT)
    await _add_account(other_laptop, PLN_ACCOUNT)

    for word in ("delete", "", "DELETE ALL"):
        refused = await laptop.http.post(
            CLEAR, json={"confirm": word}, headers=await laptop.proof()
        )
        assert _refusal(refused) == (
            422,
            "validation_error",
            "errors.data.clear_confirm",
            "confirm",
        )
    assert await _accounts(laptop) == ["Konto główne"]

    cleared = await laptop.http.post(
        CLEAR, json={"confirm": " DELETE "}, headers=await laptop.proof()
    )

    assert cleared.status_code == 204
    assert await _accounts(laptop) == []
    assert await _accounts(other_laptop) == ["Konto główne"]


# ── Example data ─────────────────────────────────────────────────────────────


async def test_example_data_is_listed_seeded_and_reset(laptop: Browser) -> None:
    """Covers: KAL-SET-033"""
    status = (await laptop.http.get(SEED)).json()["features"]
    assert [feature["key"] for feature in status][:2] == ["taxonomy", "accounts"]
    assert status[1] == {
        "key": "accounts",
        "label_key": "settings.example_data_accounts",
        "icon": status[1]["icon"],
        "rows": 0,
    }

    seeded = await laptop.http.post(SEED, json={"keys": ["accounts"]}, headers=await laptop.proof())
    twice = await laptop.http.post(SEED, json={"keys": ["accounts"]}, headers=await laptop.proof())

    assert seeded.status_code == 200, seeded.text
    assert seeded.json()["written"] > 0
    assert seeded.json()["skipped"] == []
    assert twice.json()["written"] == 0
    assert twice.json()["skipped"] == ["accounts"]
    after = {f["key"]: f["rows"] for f in (await laptop.http.get(SEED)).json()["features"]}
    assert after["accounts"] > 0
    assert after["transactions"] == 0

    reset = await laptop.http.post(RESET, headers=await laptop.proof())

    assert reset.status_code == 200, reset.text
    assert reset.json()["transactions"] == reset.json()["tables"]["transactions"] > 0


async def test_an_unknown_feature_is_refused_before_anything_is_seeded(laptop: Browser) -> None:
    response = await laptop.http.post(
        SEED, json={"keys": ["accounts", "lottery"]}, headers=await laptop.proof()
    )

    assert _refusal(response) == (422, "validation_error", "errors.data.unknown_seeder", "keys")
    assert response.json()["error"]["params"] == {"keys": "lottery"}
    assert await _accounts(laptop) == []


# ── Who may write ────────────────────────────────────────────────────────────

#: A placeholder for the family's own backup, made in the test.
OWN_BACKUP = b"own backup"
#: A placeholder for the id of the family's own rate.
OWN_RATE_ID = -1

#: The writes of the tab, each with a body it would otherwise accept.
WRITES: list[tuple[str, str, dict[str, Any]]] = [
    ("post", RATES, {"json": {**OWN_RATE, "date": "2024-07-20"}}),
    ("delete", f"{RATES}/{OWN_RATE_ID}", {}),
    ("post", f"{RATES}/nbp", {}),
    ("post", RESTORE, {"content": OWN_BACKUP}),
    ("post", CLEAR, {"json": {"confirm": "DELETE"}}),
    ("post", SEED, {"json": {"keys": ["accounts"]}}),
    ("post", RESET, {}),
]
#: The backup's download, restore, clear and both seeds take a browser session only.
BROWSER_ONLY = [write for write in WRITES if write[1] in (RESTORE, CLEAR, SEED, RESET)] + [
    ("get", BACKUP, {}),
]


@pytest.fixture
async def guarded(laptop: Browser, backup: bytes) -> dict[str, Any]:
    """The family with an account and a rate of its own, and its backup."""
    created = await laptop.http.post(
        RATES, json={**OWN_RATE, "also_inverse": False}, headers=await laptop.proof()
    )
    assert created.status_code == 201, created.text
    return {"backup": backup, "rate_id": created.json()[0]["id"]}


def _request(
    path: str, body: dict[str, Any], guarded: dict[str, Any]
) -> tuple[str, dict[str, Any]]:
    """The path and body with the placeholders filled in."""
    filled = {
        name: guarded["backup"] if value == OWN_BACKUP else value for name, value in body.items()
    }
    return path.replace(str(OWN_RATE_ID), str(guarded["rate_id"])), filled


async def _state(laptop: Browser) -> tuple[list[str], list[str]]:
    rates = (await laptop.http.get(RATES, params={"currency": "PLN"})).json()["rates"]
    return await _accounts(laptop), [row["key"] for row in rates]


@pytest.mark.parametrize(("method", "path", "body"), WRITES)
async def test_a_write_without_a_session_is_refused(
    world: World,
    laptop: Browser,
    guarded: dict[str, Any],
    nbp: list[str],
    method: str,
    path: str,
    body: dict[str, Any],
) -> None:
    before = await _state(laptop)
    stranger = world.new_browser()
    url, sent = _request(path, body, guarded)

    response = await stranger.http.request(method.upper(), url, **sent)

    assert response.status_code == 401
    assert await _state(laptop) == before
    assert nbp == []


@pytest.mark.parametrize(("method", "path", "body"), WRITES)
async def test_a_cookie_write_without_the_csrf_token_is_refused(
    laptop: Browser,
    guarded: dict[str, Any],
    nbp: list[str],
    method: str,
    path: str,
    body: dict[str, Any],
) -> None:
    before = await _state(laptop)
    url, sent = _request(path, body, guarded)

    response = await laptop.http.request(
        method.upper(), url, headers={"Sec-Fetch-Site": "same-origin"}, **sent
    )

    assert _refusal(response)[:2] == (403, "csrf_failed")
    assert await _state(laptop) == before
    assert nbp == []


@pytest.mark.parametrize(("method", "path", "body"), BROWSER_ONLY)
async def test_a_bearer_token_cannot_download_restore_clear_or_seed(
    world: World,
    laptop: Browser,
    family: Family,
    guarded: dict[str, Any],
    method: str,
    path: str,
    body: dict[str, Any],
) -> None:
    before = await _state(laptop)
    script = world.new_browser()
    token = await family.bearer_token()
    url, sent = _request(path, body, guarded)

    response = await script.http.request(
        method.upper(), url, headers={"Authorization": f"Bearer {token}"}, **sent
    )

    assert _refusal(response)[:2] == (401, "unauthorized")
    assert await _state(laptop) == before
