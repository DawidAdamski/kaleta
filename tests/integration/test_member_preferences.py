# SPDX-License-Identifier: AGPL-3.0-or-later
"""A member's dashboard layout follows them, and the layouts NiceGUI kept are carried over.

Covers: KAL-DSH-016, KAL-DSH-017

Through real browser sessions and a registry of the test's own, with two
families on it (``tests.integration.browser_sessions``).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select

from kaleta.db import AsyncSessionFactory
from kaleta.db.tenant_context import use_tenant
from kaleta.models.member_preference import MemberPreference
from kaleta.services import member_preference_service
from kaleta.services.preference_carry_over import PreferenceCarryOver
from tests.integration.browser_sessions import Family, World

LAYOUT = "/api/v1/dashboard/layout"


async def _stored(family: Family, user_id: int | None = None) -> dict[str, Any]:
    """Every preference of the family's member, by key."""
    member = family.member
    with use_tenant(member.context(family.key)):
        async with AsyncSessionFactory() as session:
            rows = await session.execute(
                select(MemberPreference.key, MemberPreference.value).where(
                    MemberPreference.user_id == (user_id or member.user_id)
                )
            )
            return {row.key: row.value for row in rows}


def _storage_file(
    folder: Path, name: str, contents: dict[str, Any], *, age_seconds: float = 0
) -> Path:
    path = folder / f"storage-user-{name}.json"
    path.write_text(json.dumps(contents), encoding="utf-8")
    stamp = path.stat().st_mtime - age_seconds
    os.utime(path, (stamp, stamp))
    return path


def _signed_in_to(family: Family, **rest: Any) -> dict[str, Any]:
    """What NiceGUI's storage holds for a browser signed in to ``family``."""
    return {
        "authenticated": True,
        "user_id": family.member.user_id,
        "tenant_id": family.member.tenant_id,
        "tenant_schema": family.member.schema,
        **rest,
    }


async def test_the_layout_follows_the_member_to_another_browser(world: World) -> None:
    """Covers: KAL-DSH-016"""
    laptop = world.new_browser()
    await laptop.sign_in(world.kowalscy)
    entries = [{"id": "cashflow_chart", "cols": 2, "rows": 2}, {"id": "ytd_summary"}]
    saved = await laptop.http.put(LAYOUT, json={"entries": entries}, headers=await laptop.proof())
    assert saved.status_code == 200, saved.text

    phone = world.new_browser()
    await phone.sign_in(world.kowalscy)
    on_the_phone = (await phone.http.get(LAYOUT)).json()["entries"]

    assert on_the_phone == [
        {"id": "cashflow_chart", "cols": 2, "rows": 2},
        {"id": "ytd_summary", "cols": 2, "rows": 2},
    ]
    # The other family's member keeps the default dashboard.
    neighbour = world.new_browser()
    await neighbour.sign_in(world.nowakowie)
    assert len((await neighbour.http.get(LAYOUT)).json()["entries"]) == 13


async def test_a_write_from_another_site_is_refused(world: World) -> None:
    """A session cookie writes only with our own page's proof (CSRF)."""
    laptop = world.new_browser()
    await laptop.sign_in(world.kowalscy)

    refused = await laptop.http.put(LAYOUT, json={"entries": [{"id": "ytd_summary"}]})

    assert refused.status_code in (401, 403), refused.text
    assert await _stored(world.kowalscy) == {}


async def test_the_layouts_nicegui_kept_are_carried_over(world: World, tmp_path: Path) -> None:
    """Covers: KAL-DSH-017

    Two browsers of one member: the newer file's layout wins, the dismissals of
    both are joined. A file of a browser signed out, of a member who is gone and
    of a family that is gone are skipped; no file is changed; a second run
    changes nothing.
    """
    folder = tmp_path / "nicegui"
    folder.mkdir()
    kowalscy, nowakowie = world.kowalscy, world.nowakowie
    older = _storage_file(
        folder,
        "laptop",
        _signed_in_to(
            kowalscy,
            dashboard_layout=[{"id": "ytd_summary", "cols": 4, "rows": 2}],
            wizard_mentor_dismissed=["no_budget"],
        ),
        age_seconds=3600,
    )
    newer = _storage_file(
        folder,
        "phone",
        _signed_in_to(
            kowalscy,
            dashboard_layout=[
                {"id": "cashflow_chart", "cols": 2, "rows": 2},
                {"id": "no_longer_a_widget", "cols": 1, "rows": 1},
            ],
            wizard_mentor_dismissed=["missing_logos"],
        ),
    )
    id_only = _storage_file(
        folder, "tablet", _signed_in_to(nowakowie, dashboard_widgets=["ytd_summary", "rule"])
    )
    signed_out = _storage_file(folder, "kiosk", {"dashboard_layout": [{"id": "ytd_summary"}]})
    gone_member = _storage_file(
        folder,
        "old",
        {**_signed_in_to(kowalscy, dashboard_layout=[{"id": "ytd_summary"}]), "user_id": 999},
    )
    gone_family = _storage_file(
        folder,
        "moved",
        {
            **_signed_in_to(kowalscy, dashboard_layout=[{"id": "ytd_summary"}]),
            "tenant_schema": "t_000000000000",
        },
    )
    files = [older, newer, id_only, signed_out, gone_member, gone_family]
    before = {path: (path.read_bytes(), path.stat().st_mtime) for path in files}

    result = await PreferenceCarryOver(folder).run()

    assert await _stored(kowalscy) == {
        "dashboard_layout": [{"id": "cashflow_chart", "cols": 2, "rows": 2}],
        "wizard_mentor_dismissed": ["missing_logos", "no_budget"],
    }
    assert await _stored(nowakowie) == {
        "dashboard_layout": [{"id": "ytd_summary", "cols": 2, "rows": 2}]
    }
    assert await _stored(kowalscy, user_id=999) == {}
    assert result.files == 6
    assert result.skipped_files == 1
    assert result.written == 3
    assert {path: (path.read_bytes(), path.stat().st_mtime) for path in files} == before

    # The member sees it in a browser that never had the file.
    browser = world.new_browser()
    await browser.sign_in(kowalscy)
    assert (await browser.http.get(LAYOUT)).json()["entries"] == [
        {"id": "cashflow_chart", "cols": 2, "rows": 2}
    ]

    # A second start changes nothing, and what the member saved since is theirs.
    saved = await browser.http.put(
        LAYOUT, json={"entries": [{"id": "top_merchants"}]}, headers=await browser.proof()
    )
    assert saved.status_code == 200
    again = await PreferenceCarryOver(folder).run()
    assert again.written == 0
    assert (await _stored(kowalscy))["dashboard_layout"] == [
        {"id": "top_merchants", "cols": 2, "rows": 2}
    ]


async def test_a_family_whose_carry_over_fails_half_way_keeps_nothing(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The layout is written, the dismissals fail: neither is kept, and the next start retries."""
    folder = tmp_path / "nicegui"
    folder.mkdir()
    _storage_file(
        folder,
        "laptop",
        _signed_in_to(
            world.kowalscy,
            dashboard_layout=[{"id": "ytd_summary"}],
            wizard_mentor_dismissed=["no_budget"],
        ),
    )
    real = member_preference_service.MemberPreferenceService.put_if_absent

    async def fail_on_dismissals(
        self: member_preference_service.MemberPreferenceService,
        user_id: int,
        key: str,
        value: Any,
    ) -> bool:
        if key == "wizard_mentor_dismissed":
            raise RuntimeError("the disk is full")
        return await real(self, user_id, key, value)

    monkeypatch.setattr(
        member_preference_service.MemberPreferenceService, "put_if_absent", fail_on_dismissals
    )
    await PreferenceCarryOver(folder).run()
    assert await _stored(world.kowalscy) == {}

    monkeypatch.setattr(member_preference_service.MemberPreferenceService, "put_if_absent", real)
    assert (await PreferenceCarryOver(folder).run()).written == 2
