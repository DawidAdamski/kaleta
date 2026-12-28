# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/gifts``: the gift grid the Gifts page draws, and every write it makes.

Covers: KAL-GFT-001, KAL-GFT-003, KAL-GFT-004, KAL-GFT-006, KAL-GFT-008

Names and amounts are the literals of the KAL-GFT scenarios.
"""

from __future__ import annotations

import datetime
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.models.gift import GiftCell, GiftPerson
from kaleta.services.gift_service import GiftService
from tests.integration.browser_sessions import World
from tests.integration.conftest import create_account, create_category, transaction_payload

BASE = "/api/v1/gifts"
THIS_YEAR = datetime.date.today().year


async def _lane(client: AsyncClient, lanes: str, name: str) -> int:
    created = await client.post(f"{BASE}/{lanes}", json={"name": name})
    assert created.status_code == 201, created.text
    return int(created.json()["id"])


async def _plan(
    client: AsyncClient, year: int, person: int, occasion: int, amount: str
) -> dict[str, Any]:
    saved = await client.put(
        f"{BASE}/years/{year}/cells/{person}/{occasion}", json={"amount": amount}
    )
    assert saved.status_code == 200, saved.text
    grid: dict[str, Any] = saved.json()
    return grid


def _cell(grid: dict[str, Any], person: int, occasion: int) -> dict[str, Any]:
    cell: dict[str, Any] = next(
        c for c in grid["cells"] if (c["person_id"], c["occasion_id"]) == (person, occasion)
    )
    return cell


async def _expense(client: AsyncClient, amount: str, description: str, **changes: Any) -> int:
    account = await create_account(client, name=f"Konto {description}")
    kind = "income" if changes.get("type") == "income" else "expense"
    category = await create_category(client, name=f"Prezenty {description}", type=kind)
    body = transaction_payload(
        account["id"], category["id"], amount=amount, description=description, **changes
    )
    created = await client.post("/api/v1/transactions/", json=body)
    assert created.status_code == 201, created.text
    return int(created.json()["id"])


async def test_a_new_grid_starts_with_the_default_occasions(api_client: AsyncClient) -> None:
    """Covers: KAL-GFT-001"""
    before = (await api_client.get(f"{BASE}/grid")).json()
    assert (before["year"], before["started"], before["occasions"]) == (THIS_YEAR, False, [])

    started = await api_client.post(f"{BASE}/occasions/defaults")
    assert started.json() == {"created": True}
    again = await api_client.post(f"{BASE}/occasions/defaults")
    assert again.json() == {"created": False}

    grid = (await api_client.get(f"{BASE}/grid")).json()
    assert grid["started"] is True
    assert [o["name"] for o in grid["occasions"]] == [
        "Birthday",
        "Name day",
        "Christmas",
        "Easter",
        "St Nicholas' Day",
        "Other",
    ]


async def test_typing_amounts_adds_up_the_grid(api_client: AsyncClient) -> None:
    """Covers: KAL-GFT-001"""
    mama = await _lane(api_client, "people", "Mama")
    tata = await _lane(api_client, "people", "Tata")
    birthday = await _lane(api_client, "occasions", "Birthday")
    christmas = await _lane(api_client, "occasions", "Christmas")

    await _plan(api_client, THIS_YEAR, mama, birthday, "200.00")
    await _plan(api_client, THIS_YEAR, mama, christmas, "150")
    grid = await _plan(api_client, THIS_YEAR, tata, christmas, "99.999")

    assert grid["row_totals"] == {str(mama): "350.00", str(tata): "100.00"}
    assert grid["column_totals"][str(christmas)] == "250.00"
    assert grid["total"] == "450.00"
    # Rounded to the grosz, as the old page did before it saved.
    assert _cell(grid, tata, christmas)["amount"] == "100.00"


async def test_a_new_amount_keeps_the_note_and_a_new_note_the_amount(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-GFT-001"""
    mama = await _lane(api_client, "people", "Mama")
    other = await _lane(api_client, "occasions", "Other")
    cell_id = _cell(await _plan(api_client, THIS_YEAR, mama, other, "100.00"), mama, other)["id"]

    noted = await api_client.put(f"{BASE}/cells/{cell_id}/note", json={"note": "  Dzień Matki "})
    assert _cell(noted.json(), mama, other)["note"] == "Dzień Matki"
    grid = await _plan(api_client, THIS_YEAR, mama, other, "120.00")
    assert (_cell(grid, mama, other)["amount"], _cell(grid, mama, other)["note"]) == (
        "120.00",
        "Dzień Matki",
    )
    blank = await api_client.put(f"{BASE}/cells/{cell_id}/note", json={"note": "   "})
    assert _cell(blank.json(), mama, other)["note"] is None


async def test_emptying_a_cell_deletes_it_and_unlinks_its_expense(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-GFT-008"""
    mum = await _lane(api_client, "people", "Mum")
    birthday = await _lane(api_client, "occasions", "Birthday")
    cell_id = _cell(await _plan(api_client, THIS_YEAR, mum, birthday, "200.00"), mum, birthday)[
        "id"
    ]
    tx_id = await _expense(api_client, "189.99", "Prezent dla mamy")
    linked = await api_client.put(f"{BASE}/cells/{cell_id}/bought", json={"transaction_id": tx_id})
    assert linked.status_code == 200, linked.text

    emptied = await api_client.delete(f"{BASE}/years/{THIS_YEAR}/cells/{mum}/{birthday}")
    assert emptied.status_code == 200
    assert (emptied.json()["cells"], emptied.json()["total"]) == ([], "0")
    tx = (await api_client.get(f"/api/v1/transactions/{tx_id}")).json()
    assert tx["amount"] == "189.99"
    assert await session.scalar(select(GiftCell).where(GiftCell.id == cell_id)) is None
    # An empty cell stays empty.
    again = await api_client.delete(f"{BASE}/years/{THIS_YEAR}/cells/{mum}/{birthday}")
    assert again.status_code == 200


async def test_mark_a_gift_as_bought_and_not_bought(api_client: AsyncClient) -> None:
    """Covers: KAL-GFT-003"""
    mum = await _lane(api_client, "people", "Mum")
    birthday = await _lane(api_client, "occasions", "Birthday")
    cell_id = _cell(await _plan(api_client, THIS_YEAR, mum, birthday, "200.00"), mum, birthday)[
        "id"
    ]
    tx_id = await _expense(api_client, "189.99", "Prezent dla mamy")

    bought = await api_client.put(f"{BASE}/cells/{cell_id}/bought", json={"transaction_id": tx_id})
    cell = _cell(bought.json(), mum, birthday)
    assert (cell["bought"], cell["actual_cost"], cell["amount"]) == (True, "189.99", "200.00")
    buyable = (await api_client.get(f"{BASE}/buyable")).json()
    assert tx_id not in [item["id"] for item in buyable["items"]]

    undone = await api_client.delete(f"{BASE}/cells/{cell_id}/bought")
    cell = _cell(undone.json(), mum, birthday)
    assert (cell["bought"], cell["actual_cost"], cell["amount"]) == (False, None, "200.00")


async def test_what_cannot_pay_for_a_gift_is_refused(api_client: AsyncClient) -> None:
    """Covers: KAL-GFT-003"""
    mum = await _lane(api_client, "people", "Mum")
    birthday = await _lane(api_client, "occasions", "Birthday")
    christmas = await _lane(api_client, "occasions", "Christmas")
    first = _cell(await _plan(api_client, THIS_YEAR, mum, birthday, "200.00"), mum, birthday)
    second = _cell(await _plan(api_client, THIS_YEAR, mum, christmas, "150.00"), mum, christmas)
    tx_id = await _expense(api_client, "189.99", "Prezent dla mamy")
    income = await _expense(api_client, "50.00", "Zwrot", type="income")
    await api_client.put(f"{BASE}/cells/{first['id']}/bought", json={"transaction_id": tx_id})

    taken = await api_client.put(
        f"{BASE}/cells/{second['id']}/bought", json={"transaction_id": tx_id}
    )
    assert (taken.status_code, taken.json()["error"]["message_key"]) == (
        409,
        "errors.gift.transaction_pays_another",
    )
    not_expense = await api_client.put(
        f"{BASE}/cells/{second['id']}/bought", json={"transaction_id": income}
    )
    assert (not_expense.status_code, not_expense.json()["error"]["message_key"]) == (
        422,
        "errors.gift.only_expense_pays",
    )
    missing = await api_client.put(
        f"{BASE}/cells/{second['id']}/bought", json={"transaction_id": 2_000_000_000}
    )
    assert missing.status_code == 404


async def test_the_picker_finds_an_expense_older_than_the_newest_fifty(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-GFT-003"""
    old = await _expense(api_client, "189.99", "Perfumy dla mamy", date="2024-03-02")
    account = await create_account(api_client, name="Konto codzienne")
    category = await create_category(api_client, name="Jedzenie", type="expense")
    for day in range(51):
        body = transaction_payload(
            account["id"],
            category["id"],
            amount="12.00",
            description=f"Zakupy {day}",
            date=(datetime.date(2026, 1, 1) + datetime.timedelta(days=day)).isoformat(),
        )
        assert (await api_client.post("/api/v1/transactions/", json=body)).status_code == 201

    newest = (await api_client.get(f"{BASE}/buyable")).json()
    assert len(newest["items"]) == 50
    assert newest["more"] is True
    assert old not in [item["id"] for item in newest["items"]]

    for search in ("perfumy", "189.99", "2024-03"):
        found = (await api_client.get(f"{BASE}/buyable", params={"search": search})).json()
        assert [item["id"] for item in found["items"]] == [old], search
        assert found["items"][0] | {"id": 0} == {
            "id": 0,
            "date": "2024-03-02",
            "description": "Perfumy dla mamy",
            "amount": "189.99",
        }
    too_long = await api_client.get(f"{BASE}/buyable", params={"search": "x" * 101})
    assert too_long.status_code == 422


async def test_a_new_year_starts_as_a_copy_of_the_last(api_client: AsyncClient) -> None:
    """Covers: KAL-GFT-004"""
    mama = await _lane(api_client, "people", "Mama")
    tata = await _lane(api_client, "people", "Tata")
    birthday = await _lane(api_client, "occasions", "Birthday")
    christmas = await _lane(api_client, "occasions", "Christmas")
    await _plan(api_client, 2041, mama, birthday, "200.00")
    await _plan(api_client, 2041, mama, christmas, "150.00")
    await _plan(api_client, 2041, tata, christmas, "100.00")

    empty = (await api_client.get(f"{BASE}/grid", params={"year": 2042})).json()
    assert (empty["copy_from_year"], empty["previous_year"], empty["next_year"]) == (
        2041,
        2041,
        2043,
    )
    copied = await api_client.post(f"{BASE}/years/2042/copy-previous")
    assert copied.json() == {"from_year": 2041, "copied": 3}
    grid = (await api_client.get(f"{BASE}/grid", params={"year": 2042})).json()
    assert (grid["total"], grid["copy_from_year"]) == ("450.00", None)
    assert not any(cell["bought"] for cell in grid["cells"])

    twice = await api_client.post(f"{BASE}/years/2042/copy-previous")
    assert (twice.status_code, twice.json()["error"]["message_key"]) == (
        409,
        "errors.gift.year_not_empty",
    )
    nothing = await api_client.post(f"{BASE}/years/2045/copy-previous")
    assert (nothing.status_code, nothing.json()["error"]["message_key"]) == (
        422,
        "errors.gift.nothing_to_copy",
    )


async def test_the_years_end_where_the_grid_does(api_client: AsyncClient) -> None:
    """Covers: KAL-GFT-004"""
    first = (await api_client.get(f"{BASE}/grid", params={"year": 2000})).json()
    last = (await api_client.get(f"{BASE}/grid", params={"year": 2100})).json()
    assert (first["previous_year"], last["next_year"]) == (None, None)
    for year in (1999, 2101):
        assert (await api_client.get(f"{BASE}/grid", params={"year": year})).status_code == 422


async def test_removing_a_person_says_and_takes_what_it_takes_off(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-GFT-006"""
    mama, babcia = (
        await _lane(api_client, "people", "Mama"),
        await _lane(api_client, "people", "Babcia"),
    )
    birthday = await _lane(api_client, "occasions", "Birthday")
    christmas = await _lane(api_client, "occasions", "Christmas")
    await _plan(api_client, THIS_YEAR, mama, birthday, "200.00")
    await _plan(api_client, THIS_YEAR, babcia, birthday, "100.00")
    await _plan(api_client, THIS_YEAR, babcia, christmas, "350.00")

    preview = (await api_client.get(f"{BASE}/people/{babcia}/removal")).json()
    assert preview == {"from_year": THIS_YEAR, "total": "450.00", "takes_off": True}
    later = await api_client.get(f"{BASE}/people/{mama}/removal", params={"from_year": 2099})
    assert later.json() == {"from_year": 2099, "total": "0", "takes_off": False}
    removed = await api_client.post(
        f"{BASE}/people/{babcia}/archive", json={"from_year": preview["from_year"]}
    )
    assert removed.status_code == 204
    grid = (await api_client.get(f"{BASE}/grid")).json()
    assert ([p["name"] for p in grid["people"]], grid["total"]) == (["Mama"], "200.00")


async def test_an_archive_that_fails_half_way_changes_nothing(
    api_client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-GFT-006"""
    babcia = await _lane(api_client, "people", "Babcia")
    birthday = await _lane(api_client, "occasions", "Birthday")
    await _plan(api_client, THIS_YEAR, babcia, birthday, "100.00")
    service = GiftService(session)

    async def broken() -> None:
        raise RuntimeError("the connection dropped")

    monkeypatch.setattr(session, "commit", broken)
    with pytest.raises(RuntimeError):
        await service.archive_lane("person", babcia, THIS_YEAR)
    await session.rollback()
    monkeypatch.undo()

    person = await session.scalar(select(GiftPerson).where(GiftPerson.id == babcia))
    assert person is not None
    assert person.archived is False
    grid = (await api_client.get(f"{BASE}/grid")).json()
    assert grid["total"] == "100.00"


async def test_lanes_are_renamed_and_moved(api_client: AsyncClient) -> None:
    """Covers: KAL-GFT-001"""
    mama = await _lane(api_client, "people", "Mama")
    tata = await _lane(api_client, "people", "Tata")
    birthday = await _lane(api_client, "occasions", "Birthday")
    easter = await _lane(api_client, "occasions", "Easter")

    renamed = await api_client.put(f"{BASE}/people/{mama}", json={"name": "  Mamusia "})
    assert renamed.json()["name"] == "Mamusia"
    moved = await api_client.post(f"{BASE}/people/{tata}/move", json={"step": -1})
    assert moved.status_code == 204
    await api_client.post(f"{BASE}/occasions/{birthday}/move", json={"step": 1})
    grid = (await api_client.get(f"{BASE}/grid")).json()
    assert [p["name"] for p in grid["people"]] == ["Tata", "Mamusia"]
    assert [o["id"] for o in grid["occasions"]] == [easter, birthday]

    taken = await api_client.put(f"{BASE}/people/{tata}", json={"name": "mamusia"})
    error = taken.json()["error"]
    assert (taken.status_code, error["message_key"], error["field"]) == (
        409,
        "errors.gift.name_taken",
        "name",
    )


@pytest.mark.parametrize(
    ("method", "path", "body", "field", "key"),
    [
        ("POST", "people", {"name": "   "}, "name", "errors.gift.name_required"),
        ("POST", "people", {"name": "N" * 101}, "name", "errors.field.too_long"),
        ("PUT", "cell", {"amount": "-0.01"}, "amount", "errors.field.at_least"),
        ("PUT", "cell", {"amount": "dużo"}, "amount", "errors.field.number"),
        ("PUT", "cell", {"amount": "99999999999999"}, "amount", "errors.field.amount_too_large"),
        ("PUT", "note", {"note": "N" * 201}, "note", "errors.field.too_long"),
        ("POST", "move", {"step": 2}, "step", None),
        ("PUT", "bought", {"transaction_id": 2_147_483_648}, "transaction_id", None),
    ],
)
async def test_a_refusal_names_its_field(
    api_client: AsyncClient,
    method: str,
    path: str,
    body: dict[str, Any],
    field: str,
    key: str | None,
) -> None:
    """Covers: KAL-GFT-001"""
    mama = await _lane(api_client, "people", "Mama")
    birthday = await _lane(api_client, "occasions", "Birthday")
    cell_id = _cell(await _plan(api_client, THIS_YEAR, mama, birthday, "1.00"), mama, birthday)[
        "id"
    ]
    url = {
        "people": f"{BASE}/people",
        "cell": f"{BASE}/years/{THIS_YEAR}/cells/{mama}/{birthday}",
        "note": f"{BASE}/cells/{cell_id}/note",
        "move": f"{BASE}/people/{mama}/move",
        "bought": f"{BASE}/cells/{cell_id}/bought",
    }[path]
    refused = await api_client.request(method, url, json=body)
    assert refused.status_code == 422, refused.text
    error = refused.json()["error"]
    assert error["field"] == field
    if key is not None:
        assert error["message_key"] == key


async def test_what_is_not_there_is_a_404(api_client: AsyncClient) -> None:
    """Covers: KAL-GFT-001"""
    mama = await _lane(api_client, "people", "Mama")
    birthday = await _lane(api_client, "occasions", "Birthday")
    missing = 2_000_000_000
    for method, path, body in [
        ("PUT", f"years/{THIS_YEAR}/cells/{missing}/{birthday}", {"amount": "1"}),
        ("PUT", f"years/{THIS_YEAR}/cells/{mama}/{missing}", {"amount": "1"}),
        ("DELETE", f"years/{THIS_YEAR}/cells/{missing}/{birthday}", None),
        ("PUT", f"cells/{missing}/note", {"note": "x"}),
        ("PUT", f"cells/{missing}/bought", {"transaction_id": 1}),
        ("DELETE", f"cells/{missing}/bought", None),
        ("PUT", f"people/{missing}", {"name": "Ktoś"}),
        ("POST", f"occasions/{missing}/move", {"step": 1}),
        ("GET", f"people/{missing}/removal", None),
        ("POST", f"occasions/{missing}/archive", {"from_year": THIS_YEAR}),
    ]:
        response = await api_client.request(method, f"{BASE}/{path}", json=body)
        assert response.status_code == 404, (method, path, response.text)
    assert (await api_client.post(f"{BASE}/pets", json={"name": "Burek"})).status_code == 422


ROUTES = [
    ("GET", f"{BASE}/grid"),
    ("POST", f"{BASE}/occasions/defaults"),
    ("PUT", f"{BASE}/years/2026/cells/1/1"),
    ("DELETE", f"{BASE}/years/2026/cells/1/1"),
    ("PUT", f"{BASE}/cells/1/note"),
    ("PUT", f"{BASE}/cells/1/bought"),
    ("DELETE", f"{BASE}/cells/1/bought"),
    ("GET", f"{BASE}/buyable"),
    ("POST", f"{BASE}/years/2026/copy-previous"),
    ("POST", f"{BASE}/people"),
    ("PUT", f"{BASE}/occasions/1"),
    ("POST", f"{BASE}/people/1/move"),
    ("GET", f"{BASE}/people/1/removal"),
    ("POST", f"{BASE}/occasions/1/archive"),
]


@pytest.mark.parametrize(("method", "path"), ROUTES)
async def test_nobody_gets_in_without_signing_in(
    api_client_unauth: AsyncClient, method: str, path: str
) -> None:
    """Covers: KAL-GFT-001"""
    response = await api_client_unauth.request(method, path, json={})
    assert response.status_code == 401


async def test_the_gifts_of_another_family_are_not_there(world: World) -> None:
    """Covers: KAL-GFT-001"""
    http = world.new_browser().http
    for family in (world.kowalscy, world.nowakowie):
        await world.new_browser().sign_in(family)
    ours = {"Authorization": f"Bearer {await world.kowalscy.bearer_token()}"}
    theirs = {"Authorization": f"Bearer {await world.nowakowie.bearer_token()}"}
    person = (await http.post(f"{BASE}/people", json={"name": "Babcia"}, headers=theirs)).json()
    occasion = (
        await http.post(f"{BASE}/occasions", json={"name": "Imieniny"}, headers=theirs)
    ).json()
    cells = f"{BASE}/years/{THIS_YEAR}/cells/{person['id']}/{occasion['id']}"
    grid = (await http.put(cells, json={"amount": "80.00"}, headers=theirs)).json()
    cell_id = grid["cells"][0]["id"]

    assert (await http.put(cells, json={"amount": "1.00"}, headers=ours)).status_code == 404
    assert (await http.delete(cells, headers=ours)).status_code == 404
    note = await http.put(f"{BASE}/cells/{cell_id}/note", json={"note": "x"}, headers=ours)
    assert note.status_code == 404
    rename = await http.put(f"{BASE}/people/{person['id']}", json={"name": "X"}, headers=ours)
    assert rename.status_code == 404
    removal = await http.get(f"{BASE}/people/{person['id']}/removal", headers=ours)
    assert removal.status_code == 404
    mine = (await http.get(f"{BASE}/grid", headers=ours)).json()
    assert (mine["people"], mine["total"]) == ([], "0")
    theirs_grid = (await http.get(f"{BASE}/grid", headers=theirs)).json()
    assert theirs_grid["total"] == "80.00"
