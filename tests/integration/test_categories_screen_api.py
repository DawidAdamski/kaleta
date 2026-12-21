# SPDX-License-Identifier: AGPL-3.0-or-later
"""What ``/api/v1/categories`` and ``/category-templates`` give the categories screen,
and how they refuse.

Covers: KAL-CAT-002, KAL-CAT-004, KAL-CAT-005, KAL-CAT-007, KAL-CAT-008,
KAL-CAT-010, KAL-CAT-014, KAL-CAT-015, KAL-CAT-016, KAL-CAT-018, KAL-CTP-003, KAL-CTP-004,
KAL-CTP-006, KAL-CTP-008, KAL-CTP-009
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from kaleta.exceptions import ConflictError, NotFoundError
from kaleta.i18n.catalog import translate
from kaleta.models.category import Category, CategoryType
from kaleta.schemas.category import CategoryCreate, CategoryUpdate
from kaleta.schemas.category_template import (
    COPY_NAME_MAX,
    CategoryTemplate,
    TemplateSelection,
)
from kaleta.services import CategoryService, CategoryTemplateService
from tests.conftest import make_session_factory
from tests.integration.browser_sessions import World
from tests.integration.conftest import create_account, create_category, transaction_payload

CATEGORIES = "/api/v1/categories"
TEMPLATES = "/api/v1/category-templates"

Tree = list[tuple[str, list[Any]]]


def _error(response: Response) -> tuple[int, str | None, str | None]:
    error = response.json()["error"]
    return response.status_code, error.get("message_key"), error.get("field")


def _shape(categories: list[dict[str, Any]]) -> Tree:
    return [(c["name"], _shape(c["children"])) for c in categories]


async def _tree(client: AsyncClient) -> Tree:
    response = await client.get(f"{CATEGORIES}/tree")
    assert response.status_code == 200, response.text
    return _shape(response.json())


async def _add(client: AsyncClient, name: str, parent: int | None = None, **more: Any) -> int:
    created = await create_category(client, name=name, parent_id=parent, **more)
    return int(created["id"])


async def _put(client: AsyncClient, category_id: int, **changes: Any) -> Response:
    return await client.put(f"{CATEGORIES}/{category_id}", json=changes)


async def _hang(db_engine: AsyncEngine, category_id: int, parent_id: int, **more: Any) -> None:
    """Put a category where the rules no longer let it go, as an older version could."""
    async with make_session_factory(db_engine)() as session:
        category = await session.get(Category, category_id)
        assert category is not None
        category.parent_id = parent_id
        for name, value in more.items():
            setattr(category, name, value)
        await session.commit()


# ── The tree ─────────────────────────────────────────────────────────────────


async def test_the_tree_has_each_category_once_by_name(api_client: AsyncClient) -> None:
    """Covers: KAL-CAT-002 — by the Polish alphabet, on both levels."""
    food = await _add(api_client, "Żywność")
    for name in ("Zupy", "Łosoś", "Lody", "Ćwikła", "Ciasta"):
        await _add(api_client, name, food)
    await _add(api_client, "Zdrowie")
    await _add(api_client, "Śluby")
    await _add(api_client, "Pensja", type="income")

    children: Tree = [(name, []) for name in ("Ciasta", "Ćwikła", "Lody", "Łosoś", "Zupy")]
    assert await _tree(api_client) == [
        ("Pensja", []),
        ("Śluby", []),
        ("Zdrowie", []),
        ("Żywność", children),
    ]
    # The list keeps its shape: a subcategory by itself, and inside its parent.
    listed = (await api_client.get(f"{CATEGORIES}/")).json()
    assert len(listed) == 9
    assert ("Żywność", children) in _shape(listed)


async def test_the_tree_needs_a_sign_in(api_client_unauth: AsyncClient) -> None:
    for path in (f"{CATEGORIES}/tree", f"{TEMPLATES}/"):
        assert (await api_client_unauth.get(path)).status_code == 401
    for action in ("preview", "apply"):
        body = {"selections": [{"key": "single"}]}
        response = await api_client_unauth.post(f"{TEMPLATES}/{action}", json=body)
        assert response.status_code == 401


# ── What does not fit the tree ───────────────────────────────────────────────


async def test_the_tree_keeps_two_levels(api_client: AsyncClient) -> None:
    """Covers: KAL-CAT-015"""
    food = await _add(api_client, "Food")
    groceries = await _add(api_client, "Groceries", food)
    shopping = await _add(api_client, "Shopping")
    before = await _tree(api_client)

    third = await api_client.post(
        f"{CATEGORIES}/", json={"name": "Bread", "type": "expense", "parent_id": groceries}
    )
    assert _error(third) == (422, "errors.category.parent_is_subcategory", "parent_id")
    assert third.json()["error"]["params"] == {"name": "Groceries"}
    refusals = {
        "under a subcategory": await _put(api_client, shopping, parent_id=groceries),
        "itself": await _put(api_client, food, parent_id=food),
        "a loop": await _put(api_client, food, parent_id=groceries),
        "a third level from above": await _put(api_client, food, parent_id=shopping),
    }
    assert {what: _error(response)[1:] for what, response in refusals.items()} == {
        "under a subcategory": ("errors.category.parent_is_subcategory", "parent_id"),
        "itself": ("errors.category.own_parent", "parent_id"),
        "a loop": ("errors.category.has_subcategories", "parent_id"),
        "a third level from above": ("errors.category.has_subcategories", "parent_id"),
    }
    assert {response.status_code for response in refusals.values()} == {422}
    assert await _tree(api_client) == before


async def test_parent_and_child_have_one_type(api_client: AsyncClient) -> None:
    """Covers: KAL-CAT-015"""
    food = await _add(api_client, "Food")
    groceries = await _add(api_client, "Groceries", food)
    salary = await _add(api_client, "Salary", type="income")

    child = await api_client.post(
        f"{CATEGORIES}/", json={"name": "Bonus", "type": "income", "parent_id": food}
    )
    assert _error(child) == (409, "errors.category.type_must_match_parent", "type")
    retyped = await _put(api_client, groceries, type="income")
    assert _error(retyped) == (409, "errors.category.type_must_match_parent", "type")
    moved = await _put(api_client, groceries, parent_id=salary)
    assert _error(moved) == (409, "errors.category.type_must_match_parent", "type")
    parent = await _put(api_client, food, type="income")
    assert _error(parent) == (409, "errors.category.subcategories_have_other_type", "type")

    # Both at once fit, and a category without subcategories may change its type.
    both = await _put(api_client, groceries, type="income", parent_id=salary)
    assert both.status_code == 200, both.text
    assert (await _put(api_client, food, type="income")).json()["type"] == "income"


async def test_a_parent_that_is_gone_is_refused_at_its_field(api_client: AsyncClient) -> None:
    """Covers: KAL-CAT-013 — nothing is added as a root instead."""
    food = await _add(api_client, "Food")
    snacks = await _add(api_client, "Snacks")
    await api_client.delete(f"{CATEGORIES}/{food}")
    body = {"name": "Groceries", "type": "expense", "parent_id": food}
    gone = (404, "errors.category.parent_not_found", "parent_id")
    assert _error(await api_client.post(f"{CATEGORIES}/", json=body)) == gone
    assert _error(await _put(api_client, snacks, parent_id=food)) == gone
    assert await _tree(api_client) == [("Snacks", [])]


async def test_a_parent_deleted_during_the_save_is_refused_too(
    db_engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-CAT-013 — it goes after the check and before the commit."""
    factory = make_session_factory(db_engine)
    async with factory() as session:
        service = CategoryService(session)
        food = await service.create(CategoryCreate(name="Food", type=CategoryType.EXPENSE))
        food_id = food.id
        real = service._assert_unique_name

        async def delete_first(**names: Any) -> None:
            await real(**names)
            await service.delete(food_id)

        monkeypatch.setattr(service, "_assert_unique_name", delete_first)
        with pytest.raises(NotFoundError) as gone:
            await service.create(
                CategoryCreate(name="Groceries", type=CategoryType.EXPENSE, parent_id=food_id)
            )
        assert gone.value.field == "parent_id"
        assert (await session.execute(select(Category))).scalars().all() == []


async def test_the_same_subcategory_twice_at_once_is_a_conflict(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-CAT-010 — the database refuses what the check could not see."""
    service = CategoryService(session)
    food = await service.create(CategoryCreate(name="Food", type=CategoryType.EXPENSE))
    data = CategoryCreate(name="Bread", type=CategoryType.EXPENSE, parent_id=food.id)
    await service.create(data)

    async def sees_nothing(**_names: Any) -> None:
        return None

    monkeypatch.setattr(service, "_assert_unique_name", sees_nothing)
    with pytest.raises(ConflictError) as taken:
        await service.create(data)
    assert taken.value.message_key == "errors.category.name_exists"


async def test_names_are_stripped_and_refused_at_their_field(api_client: AsyncClient) -> None:
    """Covers: KAL-CAT-001, KAL-CAT-010"""
    food = await _add(api_client, "  Food ")
    assert await _tree(api_client) == [("Food", [])]
    for wrong, key in (("   ", "categories.name_required"), ("x" * 101, "errors.field.too_long")):
        body = {"name": wrong, "type": "expense"}
        for response in (
            await api_client.post(f"{CATEGORIES}/", json=body),
            await _put(api_client, food, name=wrong),
        ):
            assert _error(response) == (422, key, "name")
    taken = await api_client.post(f"{CATEGORIES}/", json={"name": " Food", "type": "expense"})
    assert _error(taken) == (409, "errors.category.name_exists", "name")

    # Nothing in the request that says "no name" takes the name away.
    unchanged = await _put(api_client, food, name=None, type=None)
    assert (unchanged.json()["name"], unchanged.json()["type"]) == ("Food", "expense")


async def test_an_id_no_category_can_have_is_refused(api_client: AsyncClient) -> None:
    """Covers: KAL-CAT-015"""
    for wrong in (0, -1, 2**31):
        body = {"name": "Food", "type": "expense", "parent_id": wrong}
        response = await api_client.post(f"{CATEGORIES}/", json=body)
        assert (response.status_code, response.json()["error"]["field"]) == (422, "parent_id")


# ── Older data that breaks a rule ────────────────────────────────────────────


async def test_older_data_can_be_read_renamed_and_put_right(
    api_client: AsyncClient, db_engine: AsyncEngine
) -> None:
    """Covers: KAL-CAT-016

    A third level, a category that is its own parent and an income category under an
    expense one: merging categories, or a script, could leave them.
    """
    food = await _add(api_client, "Food")
    groceries = await _add(api_client, "Groceries", food)
    bread = await _add(api_client, "Bread")
    lost = await _add(api_client, "Lost")
    bonus = await _add(api_client, "Bonus", type="income")
    await _hang(db_engine, bread, groceries)
    await _hang(db_engine, lost, lost)
    await _hang(db_engine, bonus, food)
    assert await _tree(api_client) == [
        ("Food", [("Bonus", []), ("Groceries", [("Bread", [])])]),
        ("Lost", []),
    ]
    assert len((await api_client.get(f"{CATEGORIES}/")).json()) == 5
    assert (await api_client.get(f"{CATEGORIES}/{lost}")).json()["children"] == []

    # The form sends all three fields, whatever changed.
    same = {"type": "expense"}
    for category_id, parent_id, body in (
        (food, None, same),
        (bread, groceries, same),
        (lost, None, same),
        (bonus, food, {"type": "income"}),
    ):
        body = {"name": f"N{category_id}", "parent_id": parent_id, **body}
        renamed = await _put(api_client, category_id, **body)
        assert renamed.status_code == 200, renamed.text

    assert (await _put(api_client, bread, parent_id=food)).status_code == 200
    assert (await _put(api_client, bonus, type="expense")).status_code == 200


async def test_older_data_can_be_deleted(api_client: AsyncClient, db_engine: AsyncEngine) -> None:
    """Covers: KAL-CAT-016"""
    food = await _add(api_client, "Food")
    groceries = await _add(api_client, "Groceries", food)
    bread = await _add(api_client, "Bread")
    lost = await _add(api_client, "Lost")
    await _hang(db_engine, bread, groceries)
    await _hang(db_engine, lost, lost)
    for category_id in (lost, food):
        response = await api_client.delete(f"{CATEGORIES}/{category_id}")
        assert response.status_code == 204, response.text
    assert await _tree(api_client) == []


async def test_a_loop_of_two_is_shown_once_and_comes_apart(
    api_client: AsyncClient, db_engine: AsyncEngine
) -> None:
    """Covers: KAL-CAT-016"""
    food = await _add(api_client, "Food")
    meals = await _add(api_client, "Meals")
    await _hang(db_engine, food, meals)
    await _hang(db_engine, meals, food)
    assert await _tree(api_client) == [("Food", [("Meals", [])])]
    renamed = await _put(api_client, food, name="Groceries")
    assert (renamed.status_code, renamed.json()["parent_id"]) == (200, None)
    assert await _tree(api_client) == [("Groceries", [("Meals", [])])]
    await _hang(db_engine, food, meals)
    assert (await api_client.delete(f"{CATEGORIES}/{food}")).status_code == 204
    assert await _tree(api_client) == []


async def test_two_older_roots_with_one_name_do_not_break_a_save(
    db_engine: AsyncEngine,
) -> None:
    """Covers: KAL-CAT-016"""
    async with make_session_factory(db_engine)() as session:
        twins = [Category(name="Food", type=CategoryType.EXPENSE) for _ in range(2)]
        session.add_all(twins)
        await session.commit()
        service = CategoryService(session)
        with pytest.raises(ConflictError):
            await service.create(CategoryCreate(name="Food", type=CategoryType.EXPENSE))
        renamed = await service.update(twins[0].id, CategoryUpdate(name="Meals"))
        assert renamed is not None and renamed.name == "Meals"


# ── Deleting ─────────────────────────────────────────────────────────────────


async def test_a_deleted_tree_leaves_its_transactions(api_client: AsyncClient) -> None:
    """Covers: KAL-CAT-007, KAL-CAT-008 — what the question before it says will happen."""
    food = await _add(api_client, "Food")
    groceries = await _add(api_client, "Groceries", food)
    account = await create_account(api_client)
    spent = [
        await api_client.post("/api/v1/transactions/", json=transaction_payload(account["id"], c))
        for c in (food, groceries)
    ]
    month = {"amount": "100.00", "month": 4, "year": 2026}
    for category_id in (food, groceries):
        budget = {"category_id": category_id, **month}
        assert (await api_client.post("/api/v1/budgets/", json=budget)).status_code == 201
        rule = {"pattern": f"SHOP {category_id}", "category_id": category_id}
        added = await api_client.post("/api/v1/categorisation-rules/", json=rule)
        assert added.status_code == 201, added.text

    assert (await api_client.delete(f"{CATEGORIES}/{food}")).status_code == 204
    assert await _tree(api_client) == []
    assert (await api_client.get("/api/v1/categorisation-rules/")).json() == []
    budgets = await api_client.get("/api/v1/budgets/", params={"month": 4, "year": 2026})
    assert budgets.json() == []
    for transaction in spent:
        left = await api_client.get(f"/api/v1/transactions/{transaction.json()['id']}")
        assert left.status_code == 200
        assert left.json()["category_id"] is None


async def test_the_subscriptions_root_says_so_and_stays(
    api_client: AsyncClient, db_engine: AsyncEngine
) -> None:
    """Covers: KAL-CAT-014"""
    async with make_session_factory(db_engine)() as session:
        root = await CategoryService(session).ensure_subscriptions_root_and_children()
        root_id = root.id
    tree = (await api_client.get(f"{CATEGORIES}/tree")).json()
    assert [(c["name"], c["is_subscriptions_root"]) for c in tree] == [("Subscriptions", True)]
    assert not any(child["is_subscriptions_root"] for child in tree[0]["children"])

    refused = await api_client.delete(f"{CATEGORIES}/{root_id}")
    assert _error(refused)[:2] == (409, "errors.category.subscriptions_root_protected")
    assert (await api_client.get(f"{CATEGORIES}/tree")).json() == tree


async def _subscriptions_root(db_engine: AsyncEngine) -> int:
    async with make_session_factory(db_engine)() as session:
        root = Category(name="Subscriptions", type=CategoryType.EXPENSE, is_subscriptions_root=True)
        session.add(root)
        await session.commit()
        return root.id


async def test_the_subscriptions_root_stays_an_expense_root(
    api_client: AsyncClient, db_engine: AsyncEngine
) -> None:
    """Covers: KAL-CAT-018 — it has no subcategories here, which would refuse it anyway."""
    root = await _subscriptions_root(db_engine)
    home = await _add(api_client, "Dom")
    moved = await _put(api_client, root, parent_id=home)
    assert _error(moved) == (409, "errors.category.subscriptions_root_place", "parent_id")
    retyped = await _put(api_client, root, type="income")
    assert _error(retyped) == (409, "errors.category.subscriptions_root_type", "type")
    assert await _tree(api_client) == [("Dom", []), ("Subscriptions", [])]

    body = {"name": "Subskrypcje", "type": "expense", "parent_id": None}
    assert (await _put(api_client, root, **body)).status_code == 200


async def test_a_category_that_holds_the_subscriptions_is_not_deleted(
    api_client: AsyncClient, db_engine: AsyncEngine
) -> None:
    """Covers: KAL-CAT-018 — older data: the root of the subscriptions two levels down."""
    root = await _subscriptions_root(db_engine)
    home = await _add(api_client, "Dom")
    bills = await _add(api_client, "Rachunki", home)
    await _hang(db_engine, root, bills, type=CategoryType.INCOME)
    before = await _tree(api_client)
    for category_id in (home, bills):
        refused = await api_client.delete(f"{CATEGORIES}/{category_id}")
        assert _error(refused)[:2] == (409, "errors.category.subscriptions_root_inside")
    assert await _tree(api_client) == before

    # It can be put right, and then the others can go.
    assert (await _put(api_client, root, type="expense", parent_id=None)).status_code == 200
    assert (await api_client.delete(f"{CATEGORIES}/{home}")).status_code == 204
    assert await _tree(api_client) == [("Subscriptions", [])]


# ── Templates ────────────────────────────────────────────────────────────────


async def _pick(client: AsyncClient, action: str, *picks: tuple[str, str | None]) -> Response:
    selections = [{"key": key, "copy_name": copy_name} for key, copy_name in picks]
    return await client.post(f"{TEMPLATES}/{action}", json={"selections": selections})


async def test_the_catalogue_is_what_the_picker_shows(api_client: AsyncClient) -> None:
    """Covers: KAL-CTP-008 — in English for a client without a browser session."""
    templates = (await api_client.get(f"{TEMPLATES}/")).json()
    assert templates[0] == {
        "key": "single",
        "name": "Single",
        "description": "The basics: housing, everyday life, income.",
        "repeatable": False,
    }
    assert [t["key"] for t in templates if t["repeatable"]] == ["company", "car"]


async def test_a_preview_says_what_an_apply_then_does(api_client: AsyncClient) -> None:
    """Covers: KAL-CTP-003, KAL-CTP-004, KAL-CTP-006"""
    picks = (("car", " Skoda "), ("car", "Skoda"), ("car", "Toyota"))
    preview = (await _pick(api_client, "preview", *picks)).json()
    # The second Skoda is the first one.
    assert (preview["to_add"], len(preview["rows"])) == (14, 21)
    assert preview["rows"][0] == {"label": "Car: Skoda", "type": "expense", "exists": False}
    assert await _tree(api_client) == []

    applied = await _pick(api_client, "apply", *picks)
    assert applied.json()["created"] == 14
    assert [name for name, _children in await _tree(api_client)] == ["Car: Skoda", "Car: Toyota"]
    assert (await _pick(api_client, "apply", *picks)).json()["created"] == 0
    assert (await _pick(api_client, "preview", *picks)).json()["to_add"] == 0


@pytest.mark.parametrize("action", ["preview", "apply"])
async def test_a_selection_is_checked(api_client: AsyncClient, action: str) -> None:
    """Covers: KAL-CTP-009"""
    nothing = await _pick(api_client, action)
    assert _error(nothing) == (422, "categories.template_pick_one", "selections")
    unknown = await _pick(api_client, action, ("single", None), ("castle", None))
    assert _error(unknown) == (404, "errors.category.template_not_found", "selections")
    long_name = await _pick(api_client, action, ("car", "x" * 61))
    assert _error(long_name)[:2] == (422, "errors.field.too_long")
    assert (await _pick(api_client, action, *[("car", None)] * 21)).status_code == 422
    assert await _tree(api_client) == []


def test_the_longest_copy_name_leaves_a_name_that_can_be_saved() -> None:
    """Covers: KAL-CTP-004"""
    for template in CategoryTemplateService.list():
        for group in template.groups if template.repeatable else []:
            for language in ("en", "pl"):
                name = f"{group.parent_name(language)}: {'x' * COPY_NAME_MAX}"
                assert CategoryCreate(name=name, type=group.type).name == name


async def test_an_apply_that_fails_half_way_adds_nothing(
    db_engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-CTP-009"""
    factory = make_session_factory(db_engine)
    real = CategoryTemplateService._ensure_child

    async def fails_at_groceries(
        self: CategoryTemplateService, parent: Category, name: str, type: CategoryType
    ) -> int:
        if name == "Groceries":
            raise RuntimeError("the connection broke")
        return await real(self, parent, name, type)

    monkeypatch.setattr(CategoryTemplateService, "_ensure_child", fails_at_groceries)
    async with factory() as session:
        with pytest.raises(RuntimeError):
            await CategoryTemplateService(session).apply(
                [TemplateSelection(key="single")], language="en"
            )
    async with factory() as session:
        assert (await session.execute(select(Category))).scalars().all() == []


# ── In a browser session ─────────────────────────────────────────────────────


async def test_the_names_are_in_the_language_of_the_session(world: World) -> None:
    """Covers: KAL-CTP-003, KAL-CTP-008

    Two tabs apply at once: one waits for the other, and nothing is there twice. The
    other family has none of it.
    """
    jan = world.new_browser()
    await jan.sign_in(world.kowalscy)
    jan.bucket["language"] = "pl"
    ewa = world.new_browser()
    await ewa.sign_in(world.nowakowie)
    names = {t["key"]: t["name"] for t in (await jan.http.get(f"{TEMPLATES}/")).json()}
    assert (names["car"], names["pets"]) == ("Samochód", "Zwierzęta")

    proof = await jan.proof()
    body = {"selections": [{"key": "car", "copy_name": "Skoda"}]}
    unproven = await jan.http.post(f"{TEMPLATES}/apply", json=body)
    assert unproven.status_code == 403
    both = await asyncio.gather(
        *(jan.http.post(f"{TEMPLATES}/apply", json=body, headers=proof) for _ in range(2))
    )
    assert sorted(response.json()["created"] for response in both) == [0, 7]

    def cars(tree: Tree) -> Tree:
        return [root for root in tree if root[0].startswith(("Samochód", "Car"))]

    [(name, children)] = cars(await _tree(jan.http))
    assert (name, len(children)) == ("Samochód: Skoda", 6)
    assert cars(await _tree(ewa.http)) == []

    # A category of the other family is no category here, neither to change nor to hang from.
    [skoda] = [c for c in (await jan.http.get(f"{CATEGORIES}/")).json() if c["name"] == name]
    proof = await ewa.proof()
    url = f"{CATEGORIES}/{skoda['id']}"
    for response in (
        await ewa.http.put(url, json={"name": "Mine"}, headers=proof),
        await ewa.http.delete(url, headers=proof),
        await ewa.http.post(
            f"{CATEGORIES}/",
            json={"name": "Fuel", "type": "expense", "parent_id": skoda["id"]},
            headers=proof,
        ),
    ):
        assert response.status_code == 404
    assert cars(await _tree(jan.http)) == [(name, children)]


def test_every_template_has_a_description_in_both_languages() -> None:
    """Covers: KAL-CTP-008"""
    templates: list[CategoryTemplate] = CategoryTemplateService.list()
    for template in templates:
        key = f"categories.template_desc_{template.key}"
        assert key not in {translate("en", key), translate("pl", key)}
