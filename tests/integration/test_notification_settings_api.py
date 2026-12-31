# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Notifications tab's API: the family's schedule and the member's channels.

Through real browser sessions (``tests.integration.browser_sessions``): the
writes take the session cookie with its CSRF token only, as ``PATCH /session``
does.

Covers: KAL-NTF-003, KAL-NTF-008, KAL-NTF-012, KAL-NTF-015, KAL-NTF-018, KAL-NTF-019,
KAL-NTF-020
"""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from kaleta.config import settings
from kaleta.db import AsyncSessionFactory
from kaleta.db.tenant_context import use_tenant
from kaleta.db.types import use_data_key
from kaleta.models.user import User
from kaleta.services import notification_service as ns
from tests.integration.browser_sessions import Browser, Family, World

SETTINGS = "/api/v1/notifications/settings"
PREFERENCES = "/api/v1/notifications/preferences"

SCHEDULE: dict[str, Any] = {
    "enabled": True,
    "run_hour": 6,
    "readiness_days_before": 4,
    "subs_review_months": 6,
    "loan_due_days_before": 10,
}
FORM: dict[str, Any] = {
    "in_app": True,
    "email": True,
    "messenger": False,
    "muted_kinds": [],
    "quiet_start": None,
    "quiet_end": None,
}
OWN_SERVER: dict[str, Any] = {
    "smtp_host": "mail.example.test",
    "smtp_port": 2525,
    "smtp_username": "me",
    "smtp_password": "not-a-real-password",
    "smtp_from": "me@example.test",
}


@pytest.fixture
def family(world: World) -> Family:
    return world.kowalscy


@pytest.fixture
async def laptop(world: World, family: Family) -> Browser:
    """Signed in to ``family`` and unlocked."""
    signed_in = world.new_browser()
    await signed_in.sign_in(family)
    return signed_in


@pytest.fixture
def custom_channels(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Own channels allowed, and every host public; returns the hosts checked."""
    monkeypatch.setattr(settings, "notify_custom_channels", True)
    checked: list[str] = []

    async def _public(host: str) -> None:
        checked.append(host)

    monkeypatch.setattr(ns.OutboundHostGuard, "check", staticmethod(_public))
    return checked


async def _put(browser: Browser, url: str, body: object) -> httpx.Response:
    return await browser.http.put(url, json=body, headers=await browser.proof())


async def _read(browser: Browser, url: str) -> dict[str, Any]:
    response = await browser.http.get(url)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def _stored_locale(family: Family) -> str | None:
    with use_tenant(family.member.context(family.key)), use_data_key(family.key):
        async with AsyncSessionFactory() as session:
            row = await ns.NotificationService(session).preference_row(family.member.user_id)
            return row.locale if row is not None else None


# ── The family's schedule ────────────────────────────────────────────────────


async def test_the_schedule_reads_the_defaults_until_it_is_saved(laptop: Browser) -> None:
    """Covers: KAL-NTF-012"""
    assert await _read(laptop, SETTINGS) == {
        "enabled": False,
        "run_hour": 7,
        "readiness_days_before": 5,
        "subs_review_months": 3,
        "loan_due_days_before": 7,
    }


async def test_reminders_are_turned_on_for_the_whole_family(
    world: World, laptop: Browser, family: Family
) -> None:
    """Covers: KAL-NTF-012"""
    response = await _put(laptop, SETTINGS, SCHEDULE)

    assert response.status_code == 200, response.text
    assert response.json() == SCHEDULE
    assert await _read(laptop, SETTINGS) == SCHEDULE
    # Another family keeps its own schedule.
    neighbour = world.new_browser()
    await neighbour.sign_in(world.nowakowie)
    assert (await _read(neighbour, SETTINGS))["enabled"] is False


@pytest.mark.parametrize(
    "change",
    [
        {"run_hour": 24},
        {"readiness_days_before": 0},
        {"subs_review_months": 13},
        {"loan_due_days_before": 61},
        {"enabled": None},
        {"colour": "red"},
    ],
)
async def test_a_schedule_out_of_range_is_refused_and_nothing_is_kept(
    laptop: Browser, change: dict[str, Any]
) -> None:
    """Covers: KAL-NTF-012"""
    response = await _put(laptop, SETTINGS, {**SCHEDULE, **change})

    assert response.status_code == 422, response.text
    assert (await _read(laptop, SETTINGS))["enabled"] is False


async def test_a_schedule_missing_a_field_is_refused(laptop: Browser) -> None:
    """Covers: KAL-NTF-012 — the form is saved whole."""
    body = {key: value for key, value in SCHEDULE.items() if key != "run_hour"}
    response = await _put(laptop, SETTINGS, body)

    assert response.status_code == 422
    assert response.json()["error"]["field"] == "run_hour"


# ── The member's channels ────────────────────────────────────────────────────


async def test_a_member_who_saved_nothing_reads_the_defaults(laptop: Browser) -> None:
    """Covers: KAL-NTF-019"""
    assert await _read(laptop, PREFERENCES) == {
        "in_app": True,
        "email": False,
        "messenger": False,
        "muted_kinds": [],
        "quiet_start": None,
        "quiet_end": None,
        "webhook_set": False,
        "smtp_host": None,
        "smtp_port": 587,
        "smtp_username": None,
        "smtp_password_set": False,
        "smtp_from": None,
        "email_address": "jan@example.com",
        "custom_channels_allowed": False,
        "email_ready": False,
        "mutable_kinds": [
            "monthly_readiness_plan",
            "subs_review",
            "loan_due_soon",
            "loan_overdue",
        ],
    }


async def test_a_member_mutes_a_kind_and_sets_quiet_hours(laptop: Browser, family: Family) -> None:
    """Covers: KAL-NTF-015, KAL-NTF-019 — reminders go out in the member's language."""
    laptop.bucket["language"] = "pl"
    body = {
        **FORM,
        "in_app": False,
        "muted_kinds": ["loan_due_soon"],
        "quiet_start": "22:00",
        "quiet_end": "07:00",
    }
    response = await _put(laptop, PREFERENCES, body)

    assert response.status_code == 200, response.text
    saved = await _read(laptop, PREFERENCES)
    assert saved == response.json()
    assert (saved["in_app"], saved["email"], saved["muted_kinds"]) == (
        False,
        True,
        ["loan_due_soon"],
    )
    assert (saved["quiet_start"], saved["quiet_end"]) == ("22:00:00", "07:00:00")
    assert await _stored_locale(family) == "pl"

    cleared = await _put(laptop, PREFERENCES, FORM)
    assert (cleared.json()["quiet_start"], cleared.json()["quiet_end"]) == (None, None)
    assert cleared.json()["muted_kinds"] == []


@pytest.mark.parametrize(
    ("ends", "field"),
    [({"quiet_start": "22:00"}, "quiet_end"), ({"quiet_end": "07:00"}, "quiet_start")],
)
async def test_one_end_of_the_quiet_hours_is_refused(
    laptop: Browser, ends: dict[str, str], field: str
) -> None:
    """Covers: KAL-NTF-020 — the old tab dropped both without a word."""
    response = await _put(laptop, PREFERENCES, {**FORM, "in_app": False, **ends})

    assert response.status_code == 422
    error = response.json()["error"]
    assert (error["message_key"], error["field"]) == (
        "errors.notification.quiet_hours_both",
        field,
    )
    assert (await _read(laptop, PREFERENCES))["in_app"] is True


async def test_secrets_are_reported_only_as_set_and_a_blank_one_keeps_them(
    laptop: Browser, custom_channels: list[str]
) -> None:
    """Covers: KAL-NTF-018"""
    body = {**FORM, **OWN_SERVER, "messenger": True, "webhook_url": "https://hooks.example.test/k"}
    response = await _put(laptop, PREFERENCES, body)

    assert response.status_code == 200, response.text
    assert "not-a-real-password" not in response.text
    assert "hooks.example.test" not in response.text
    saved = await _read(laptop, PREFERENCES)
    assert (saved["webhook_set"], saved["smtp_password_set"]) == (True, True)
    assert (saved["smtp_host"], saved["smtp_port"], saved["smtp_from"]) == (
        "mail.example.test",
        2525,
        "me@example.test",
    )
    assert (saved["custom_channels_allowed"], saved["email_ready"]) == (True, True)
    assert custom_channels == ["hooks.example.test", "mail.example.test"]

    # The form sends the secrets back blank: they stay. A blank shown field clears.
    again = {**body, "webhook_url": "", "smtp_password": "", "smtp_username": ""}
    response = await _put(laptop, PREFERENCES, again)

    assert response.status_code == 200, response.text
    kept = response.json()
    assert (kept["webhook_set"], kept["smtp_password_set"], kept["messenger"]) == (
        True,
        True,
        True,
    )
    assert kept["smtp_username"] is None

    # An empty port field is sent as none: the saved port stays, as in the old tab.
    response = await _put(laptop, PREFERENCES, {**again, "smtp_port": None})
    assert response.json()["smtp_port"] == 2525


async def test_a_refused_webhook_keeps_nothing_of_the_form(
    laptop: Browser, custom_channels: list[str]
) -> None:
    """Covers: KAL-NTF-008 — one write per form, so no half save."""
    response = await _put(laptop, PREFERENCES, {**FORM, "in_app": False, "messenger": True})

    assert response.status_code == 422
    error = response.json()["error"]
    assert (error["message_key"], error["field"]) == (
        "errors.notification.webhook_required",
        "webhook_url",
    )
    plain = {**FORM, "in_app": False, "webhook_url": "http://hooks.example.test/k"}
    response = await _put(laptop, PREFERENCES, plain)

    assert response.status_code == 422
    error = response.json()["error"]
    assert (error["message_key"], error["field"]) == (
        "errors.notification.webhook_https",
        "webhook_url",
    )
    assert (await _read(laptop, PREFERENCES))["in_app"] is True


async def test_a_private_host_is_refused_at_its_field(
    laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-NTF-008"""
    monkeypatch.setattr(settings, "notify_custom_channels", True)
    response = await _put(
        laptop, PREFERENCES, {**FORM, "messenger": True, "webhook_url": "https://127.0.0.1/hook"}
    )
    assert response.status_code == 422
    error = response.json()["error"]
    assert (error["message"], error["field"]) == (
        "Reminders can only be sent to a public address, not a private or local one.",
        "webhook_url",
    )

    response = await _put(laptop, PREFERENCES, {**FORM, "smtp_host": "10.0.0.5"})
    assert response.status_code == 422
    assert response.json()["error"]["field"] == "smtp_host"


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"messenger": True}, "messenger"),
        ({"webhook_url": "https://hooks.example.test/k"}, "webhook_url"),
        ({"smtp_host": "mail.example.test"}, "smtp_host"),
        ({"smtp_port": 2525}, "smtp_port"),
        ({"smtp_password": "not-a-real-password"}, "smtp_password"),
    ],
)
async def test_own_channels_are_refused_while_the_instance_does_not_allow_them(
    laptop: Browser, change: dict[str, Any], field: str
) -> None:
    """Covers: KAL-NTF-008"""
    before = await _read(laptop, PREFERENCES)
    response = await _put(laptop, PREFERENCES, {**FORM, **change})

    assert response.status_code == 422
    error = response.json()["error"]
    assert (error["message"], error["field"]) == (
        "This instance does not allow your own mail server or a messenger webhook.",
        field,
    )
    assert await _read(laptop, PREFERENCES) == before


async def test_blank_own_channel_fields_are_fine_while_they_are_not_allowed(
    laptop: Browser,
) -> None:
    """Covers: KAL-NTF-008"""
    blank = {**FORM, "webhook_url": "", "smtp_host": " ", "smtp_password": "", "smtp_from": ""}
    response = await _put(laptop, PREFERENCES, blank)

    assert response.status_code == 200, response.text


@pytest.mark.parametrize("url", ["https://[abc", "https://hooks.example.test:99999/k", "https://"])
async def test_a_webhook_that_is_no_address_is_refused_at_its_field(
    laptop: Browser, custom_channels: list[str], url: str
) -> None:
    """Covers: KAL-NTF-008 — not a server error."""
    response = await _put(laptop, PREFERENCES, {**FORM, "messenger": True, "webhook_url": url})

    assert response.status_code == 422, response.text
    error = response.json()["error"]
    assert (error["message_key"], error["field"]) == (
        "errors.notification.webhook_https",
        "webhook_url",
    )


async def test_without_an_address_e_mail_stays_off(laptop: Browser, family: Family) -> None:
    """Covers: KAL-NTF-003 — e-mail goes only to the member's own address."""
    with use_tenant(family.member.context(family.key)), use_data_key(family.key):
        async with AsyncSessionFactory() as session:
            user = await session.get(User, family.member.user_id)
            assert user is not None
            user.email = None
            await session.commit()

    response = await _put(laptop, PREFERENCES, FORM)

    assert response.status_code == 200, response.text
    assert (response.json()["email"], response.json()["email_address"]) == (False, None)


# ── Who may write ────────────────────────────────────────────────────────────


@pytest.mark.parametrize(("url", "body"), [(SETTINGS, SCHEDULE), (PREFERENCES, FORM)])
async def test_without_a_session_nothing_is_read_or_saved(
    world: World, url: str, body: dict[str, Any]
) -> None:
    """Covers: KAL-NTF-012"""
    stranger = world.new_browser()
    assert (await stranger.http.get(url)).status_code == 401
    assert (await stranger.http.put(url, json=body)).status_code == 401


@pytest.mark.parametrize(("url", "body"), [(SETTINGS, SCHEDULE), (PREFERENCES, FORM)])
async def test_a_bearer_token_may_read_but_not_save(
    laptop: Browser, family: Family, url: str, body: dict[str, Any]
) -> None:
    """Covers: KAL-NTF-012 — a token cannot change what a browser's form saves."""
    bearer = {"Authorization": f"Bearer {await family.bearer_token()}"}
    assert (await laptop.http.get(url, headers=bearer)).status_code == 200
    before = await _read(laptop, url)

    response = await laptop.http.put(url, json=body, headers=bearer)

    assert response.status_code == 401
    assert await _read(laptop, url) == before


@pytest.mark.parametrize(("url", "body"), [(SETTINGS, SCHEDULE), (PREFERENCES, FORM)])
async def test_a_write_without_the_csrf_token_is_refused(
    laptop: Browser, url: str, body: dict[str, Any]
) -> None:
    """Covers: KAL-NTF-012"""
    before = await _read(laptop, url)
    response = await laptop.http.put(url, json=body, headers={"Sec-Fetch-Site": "same-origin"})

    assert (response.status_code, response.json()["error"]["code"]) == (403, "csrf_failed")
    assert await _read(laptop, url) == before


async def test_a_session_of_another_family_saves_only_its_own(
    world: World, laptop: Browser
) -> None:
    """Covers: KAL-NTF-012 — the routes take no id; the session names the family."""
    neighbour = world.new_browser()
    await neighbour.sign_in(world.nowakowie)
    proof = await laptop.proof()

    foreign = await neighbour.http.put(SETTINGS, json=SCHEDULE, headers=proof)

    assert (foreign.status_code, foreign.json()["error"]["code"]) == (403, "csrf_failed")
    assert (await _put(neighbour, SETTINGS, SCHEDULE)).status_code == 200
    assert (await _read(laptop, SETTINGS))["enabled"] is False
