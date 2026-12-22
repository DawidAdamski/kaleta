# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the API gives the rules screen, and how it refuses.

Covers: KAL-RUL-008, KAL-RUL-010

Names are the literals of the KAL-RUL scenarios.
"""

from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient, Response

from tests.integration.conftest import create_category

OPTIONS = "/api/v1/categories/options"
RULES = "/api/v1/categorisation-rules"


def _refusal(response: Response) -> tuple[int, str, str | None, dict[str, str]]:
    error: dict[str, Any] = response.json()["error"]
    return response.status_code, error["message_key"], error.get("field"), error["params"]


@pytest.fixture
async def rule(api_client: AsyncClient) -> dict[str, Any]:
    category = await create_category(api_client, name="Spożywcze", type="expense")
    response = await api_client.post(
        f"{RULES}/", json={"pattern": " LIDL ", "category_id": category["id"]}
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


# ── The category picker ──────────────────────────────────────────────────────


async def test_the_picker_has_every_category_by_the_polish_alphabet(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-RUL-010"""
    await create_category(api_client, name="Żywność", type="expense")
    transport = await create_category(api_client, name="Transport", type="expense")
    await create_category(api_client, name="Łazienka", type="expense")
    for name in ("Ubezpieczenie", "Ćwiczenia"):
        await create_category(api_client, name=name, type="expense", parent_id=transport["id"])

    lines = (await api_client.get(OPTIONS)).json()

    assert [line["label"] for line in lines] == [
        "Łazienka",
        "Transport",
        "Transport → Ćwiczenia",
        "Transport → Ubezpieczenie",
        "Żywność",
    ]
    assert lines[1] == {"id": transport["id"], "label": "Transport", "type": "expense"}


async def test_the_picker_can_have_one_type_only(api_client: AsyncClient) -> None:
    """Covers: KAL-RUL-010"""
    await create_category(api_client, name="Transport", type="expense")
    await create_category(api_client, name="Wynagrodzenie", type="income")

    income = await api_client.get(OPTIONS, params={"type": "income"})
    unknown = await api_client.get(OPTIONS, params={"type": "loan"})

    assert [line["label"] for line in income.json()] == ["Wynagrodzenie"]
    assert unknown.status_code == 422


# ── Refusals ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("change", "message_key", "params"),
    [
        ({"pattern": "   "}, "rules.pattern_required", {}),
        ({"pattern": "L" * 201}, "errors.field.too_long", {"max_length": "200"}),
        ({"category_id": 0}, "rules.category_required", {}),
        ({"category_id": 2**31}, "rules.category_required", {}),
        ({"priority": 1.5}, "errors.rule.priority", {}),
        ({"priority": 1_000_000_000}, "errors.rule.priority", {}),
    ],
)
async def test_a_refusal_names_its_field_and_its_translation(
    api_client: AsyncClient,
    rule: dict[str, Any],
    change: dict[str, object],
    message_key: str,
    params: dict[str, str],
) -> None:
    """Covers: KAL-RUL-008 — for a new rule as for a changed one."""
    body = {"pattern": "ŻABKA", "category_id": rule["category_id"], **change}
    created = await api_client.post(f"{RULES}/", json=body)
    changed = await api_client.put(f"{RULES}/{rule['id']}", json=change)

    refusal = (422, message_key, next(iter(change)), params)
    assert [_refusal(created), _refusal(changed)] == [refusal, refusal]
    assert (await api_client.get(f"{RULES}/")).json() == [rule]


async def test_the_longest_pattern_is_measured_without_the_space_around_it(
    api_client: AsyncClient, rule: dict[str, Any]
) -> None:
    """Covers: KAL-RUL-008"""
    assert rule["pattern"] == "LIDL"
    response = await api_client.put(f"{RULES}/{rule['id']}", json={"pattern": f" {'L' * 200} "})
    assert (response.status_code, response.json()["pattern"]) == (200, "L" * 200)


async def test_a_category_that_is_gone_is_refused_at_its_field(
    api_client: AsyncClient, rule: dict[str, Any]
) -> None:
    """Covers: KAL-RUL-008"""
    gone = {"pattern": "ŻABKA", "category_id": 999_999}
    refusals = [
        await api_client.post(f"{RULES}/", json=gone),
        await api_client.put(f"{RULES}/{rule['id']}", json=gone),
    ]
    assert [_refusal(response) for response in refusals] == [
        (404, "errors.rule.category_not_found", "category_id", {"category_id": "999999"})
    ] * 2
    assert (await api_client.get(f"{RULES}/")).json() == [rule]


async def test_a_rule_that_is_gone_is_a_404_without_a_field(api_client: AsyncClient) -> None:
    """The form tells it from a missing category by the field."""
    missing = f"{RULES}/999999"
    responses = [
        await api_client.get(missing),
        await api_client.put(missing, json={"pattern": "LIDL"}),
        await api_client.delete(missing),
    ]
    assert [_refusal(response) for response in responses] == [
        (404, "errors.rule.rule_not_found", None, {"rule_id": "999999"})
    ] * 3
