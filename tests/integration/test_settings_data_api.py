# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the API gives the Data tab of Settings, and how it refuses.

Rates, the NBP fetch, the backup, clearing and example data, through real browser
sessions (``tests.integration.browser_sessions``) in two families. Restore, clear
and the two seeds take a browser session only; every write has its refusals.

Covers: KAL-SET-013, KAL-SET-014, KAL-SET-015, KAL-SET-016, KAL-SET-033,
KAL-FXR-004, KAL-FXR-005
"""

from __future__ import annotations

import io
import json
import zipfile
from typing import Any

import httpx
import pytest

from kaleta.api.v1 import backup as backup_route
from kaleta.api.v1 import currency_rates as rates_route
from kaleta.auth.login_rate_limit import MemoryStore, SendThrottle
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
    """Covers: KAL-FXR-004"""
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
    ],
)
async def test_a_rate_that_cannot_be_stored_is_refused(
    laptop: Browser, change: dict[str, str], expected: tuple[Any, ...]
) -> None:
    """An empty or impossible date is refused, no longer replaced by today."""
    response = await laptop.http.post(
        RATES, json={**OWN_RATE, **change}, headers=await laptop.proof()
    )

    status, code, key, field = _refusal(response)
    assert (status, code, field) == expected[:2] + expected[3:]
    if expected[2] is not None:
        assert key == expected[2]
    overview = (await laptop.http.get(RATES, params={"currency": "PLN"})).json()
    assert overview["rates"] == []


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


def _zip(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("body", "key"),
    [
        (b"col1,col2\n1,2\n", "errors.data.backup_not_zip"),
        (b"PK\x03\x04 broken", "errors.data.backup_not_zip"),
        (_zip({"accounts.json": "[]"}), "errors.data.backup_missing_metadata"),
        (_zip({"metadata.json": "{not json"}), "errors.data.backup_damaged"),
        (
            _zip({"metadata.json": json.dumps({"version": "1", "alembic_revision": "0000"})}),
            "errors.data.backup_revision_mismatch",
        ),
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


async def test_a_backup_over_the_limit_is_refused_before_it_is_read(
    laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(backup_route, "MAX_RESTORE_BYTES", 1024)

    response = await laptop.http.post(RESTORE, content=b"PK" * 1024, headers=await laptop.proof())

    assert _refusal(response)[:3] == (413, "payload_too_large", "errors.data.backup_too_large")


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

#: The writes of the tab, with a body each would otherwise accept or validate.
WRITES: list[tuple[str, str, dict[str, Any]]] = [
    ("post", RATES, {"json": OWN_RATE}),
    ("delete", f"{RATES}/1", {}),
    ("post", f"{RATES}/nbp", {}),
    ("post", RESTORE, {"content": b"PK\x03\x04"}),
    ("post", CLEAR, {"json": {"confirm": "DELETE"}}),
    ("post", SEED, {"json": {"keys": ["accounts"]}}),
    ("post", RESET, {}),
]
#: Restore, clear and both seeds take a browser session only.
BROWSER_ONLY = [write for write in WRITES if write[1] in (RESTORE, CLEAR, SEED, RESET)]


@pytest.mark.parametrize(("method", "path", "body"), WRITES)
async def test_a_write_without_a_session_is_refused(
    world: World, laptop: Browser, method: str, path: str, body: dict[str, Any]
) -> None:
    await _add_account(laptop, PLN_ACCOUNT)
    stranger = world.new_browser()

    response = await stranger.http.request(method.upper(), path, **body)

    assert response.status_code == 401
    assert await _accounts(laptop) == ["Konto główne"]


@pytest.mark.parametrize(("method", "path", "body"), WRITES)
async def test_a_cookie_write_without_the_csrf_token_is_refused(
    laptop: Browser, method: str, path: str, body: dict[str, Any]
) -> None:
    await _add_account(laptop, PLN_ACCOUNT)

    response = await laptop.http.request(
        method.upper(), path, headers={"Sec-Fetch-Site": "same-origin"}, **body
    )

    assert _refusal(response)[:2] == (403, "csrf_failed")
    assert await _accounts(laptop) == ["Konto główne"]


@pytest.mark.parametrize(("method", "path", "body"), BROWSER_ONLY)
async def test_a_bearer_token_cannot_restore_clear_or_seed(
    world: World, laptop: Browser, family: Family, method: str, path: str, body: dict[str, Any]
) -> None:
    await _add_account(laptop, PLN_ACCOUNT)
    script = world.new_browser()
    token = await family.bearer_token()

    response = await script.http.request(
        method.upper(), path, headers={"Authorization": f"Bearer {token}"}, **body
    )

    assert _refusal(response)[:2] == (401, "unauthorized")
    assert await _accounts(laptop) == ["Konto główne"]
