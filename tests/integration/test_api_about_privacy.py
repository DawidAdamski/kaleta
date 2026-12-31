# SPDX-License-Identifier: AGPL-3.0-or-later
"""The About and Privacy tabs' API: the instance, the debug report, the opt-out and reports.

Through the real session middleware (``tests.integration.browser_sessions``). A
refusal is the status, the error code, and rows or choices that are as they were.

Covers: KAL-BUG-002, KAL-BUG-004, KAL-BUG-005, KAL-SET-028
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest
from sqlalchemy import select

from kaleta.config import settings
from kaleta.db import AsyncSessionFactory
from kaleta.db.tenant_context import use_tenant
from kaleta.db.types import use_data_key
from kaleta.models.bug_report import BugReport
from kaleta.observability import SessionRingBuffer
from kaleta.services import bug_report_delivery
from tests.integration.browser_sessions import SAME_ORIGIN, Browser, Family, World

INSTANCE = "/api/v1/instance"
DEBUG = "/api/v1/instance/debug"
PRIVACY = "/api/v1/session/privacy"
REPORTS = "/api/v1/bug-reports"

REPORT: dict[str, Any] = {
    "summary": "Budget page shows a blank card",
    "description": "I opened the March budget and the groceries card was empty.",
    "contact_email": "jan@example.com",
    "event_ids": ["7K3M9QX2"],
    "route": "/budgets",
    "user_agent": "Mozilla/5.0 (X11; Linux x86_64) Firefox/140.0",
    "viewport": "1280x800",
    "locale": "pl-PL",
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
def deliveries(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """What the webhook would have received, one payload per report."""
    sent: list[dict[str, Any]] = []

    async def _post(_url: str, payload: dict[str, Any]) -> bool:
        sent.append(payload)
        return True

    monkeypatch.setattr(settings, "bug_report_webhook", "https://hooks.example/kaleta")
    monkeypatch.setattr(bug_report_delivery, "_post_webhook", _post)
    return sent


async def _stored_reports(family: Family) -> list[BugReport]:
    with use_tenant(family.member.context(family.key)), use_data_key(family.key):
        async with AsyncSessionFactory() as session:
            rows = await session.execute(select(BugReport).order_by(BugReport.id))
            reports = list(rows.scalars().all())
            for report in reports:
                session.expunge(report)
            return reports


async def _add_foreign_report(family: Family, *, user_id: int | None) -> str:
    """A report in ``family``'s schema that the member did not file."""
    with use_tenant(family.member.context(family.key)), use_data_key(family.key):
        async with AsyncSessionFactory() as session:
            report = BugReport(
                report_id="ZZ99ZZ99",
                user_id=user_id,
                summary="Someone else's words",
                description="Not yours to delete.",
                event_ids=[],
                app_version="0.0.0",
            )
            session.add(report)
            await session.commit()
    return "ZZ99ZZ99"


async def _file(browser: Browser, body: dict[str, Any] | None = None) -> httpx.Response:
    return await browser.http.post(
        REPORTS, json=body if body is not None else REPORT, headers=await browser.proof()
    )


# ── The instance ─────────────────────────────────────────────────────────────


async def test_the_instance_says_what_it_is(laptop: Browser) -> None:
    response = await laptop.http.get(INSTANCE)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mode"] == "web"
    assert body["encryption_enabled"] is True
    assert body["bug_reports_enabled"] is True
    assert {"code": "pl", "name": "Polski"} in body["languages"]
    assert {language["code"] for language in body["languages"]} >= {"en", "pl"}
    assert body["version"]


async def test_the_instance_is_not_told_to_a_stranger(world: World) -> None:
    stranger = world.new_browser()

    response = await stranger.http.get(INSTANCE)

    assert (response.status_code, response.json()["error"]["code"]) == (401, "unauthorized")


async def test_the_debug_report_is_not_there_without_debug(
    laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-SET-028"""
    monkeypatch.setattr(settings, "debug", False)

    response = await laptop.http.get(DEBUG)

    assert response.status_code == 404
    assert (await laptop.http.get(INSTANCE)).json()["debug"] is False


async def test_the_debug_report_masks_secrets_and_lists_keys_by_type(
    laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-SET-028"""
    monkeypatch.setattr(settings, "debug", True)
    monkeypatch.setattr(settings, "smtp_password", "hunter2-not-for-you")
    monkeypatch.setenv("KALETA_SMTP_PASSWORD", "hunter2-not-for-you")
    laptop.bucket["language"] = "pl"
    laptop.bucket["quick_entry_context"] = {"account_id": 4, "date": "2026-03-02"}

    response = await laptop.http.get(DEBUG)

    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert "hunter2" not in response.text
    sections = {section["title"]: section for section in body["sections"]}
    env = {row["key"]: row["value"] for row in sections["Environment"]["rows"]}
    assert env["KALETA_SMTP_PASSWORD"] == "***"
    storage = {row["key"]: row["value"] for row in sections["Session storage keys"]["rows"]}
    # NiceGUI's own type for a stored dict: the type, never the value.
    assert storage["quick_entry_context"] == "ObservableDict"
    features = {row["key"]: row["value"] for row in sections["Feature settings"]["rows"]}
    assert features["language"] == "pl"
    assert "quick_entry_context" not in features
    assert body["markdown"].startswith("## Kaleta debug info")


# ── The opt-out from error events ────────────────────────────────────────────


async def test_events_are_recorded_until_the_member_says_no(laptop: Browser) -> None:
    assert (await laptop.http.get(PRIVACY)).json()["events_enabled"] is True

    response = await laptop.http.put(
        PRIVACY, json={"events_enabled": False}, headers=await laptop.proof()
    )

    assert response.status_code == 204, response.text
    assert (await laptop.http.get(PRIVACY)).json()["events_enabled"] is False
    # The key Settings (NiceGUI) reads, so both halves agree.
    assert laptop.bucket["events_enabled"] is False


async def test_the_opt_out_is_not_changed_without_the_csrf_token(laptop: Browser) -> None:
    response = await laptop.http.put(PRIVACY, json={"events_enabled": False}, headers=SAME_ORIGIN)

    assert (response.status_code, response.json()["error"]["code"]) == (403, "csrf_failed")
    assert (await laptop.http.get(PRIVACY)).json()["events_enabled"] is True


async def test_the_opt_out_is_a_browser_choice_not_a_tokens(
    world: World, family: Family, laptop: Browser
) -> None:
    token = await family.bearer_token()
    script = world.new_browser()

    response = await script.http.put(
        PRIVACY,
        json={"events_enabled": False},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401
    assert (await laptop.http.get(PRIVACY)).json()["events_enabled"] is True


async def test_the_opt_out_refuses_a_value_that_is_not_a_boolean(laptop: Browser) -> None:
    response = await laptop.http.put(
        PRIVACY, json={"events_enabled": "no"}, headers=await laptop.proof()
    )

    assert response.status_code == 422
    assert (await laptop.http.get(PRIVACY)).json()["events_enabled"] is True


# ── Problem reports ──────────────────────────────────────────────────────────


async def test_a_filed_report_is_listed_and_its_issue_link_keeps_the_words_private(
    laptop: Browser, family: Family, deliveries: list[dict[str, Any]]
) -> None:
    response = await _file(laptop)

    assert response.status_code == 201, response.text
    filed = response.json()
    assert filed["status"] == "new"
    assert filed["summary"] == REPORT["summary"]
    assert filed["logs_attached"] is False
    link = filed["github_issue_url"]
    assert filed["report_id"] in link
    assert "7K3M9QX2" in link
    assert "groceries" not in link
    assert "jan%40example.com" not in link and "jan@example.com" not in link

    listed = (await laptop.http.get(REPORTS)).json()
    assert [row["report_id"] for row in listed] == [filed["report_id"]]
    [stored] = await _stored_reports(family)
    assert stored.user_id == family.member.user_id
    assert stored.event_ids == ["7K3M9QX2"]
    assert stored.session_id is not None and stored.session_id.startswith("s-")


async def test_log_lines_go_with_a_report_only_when_asked(
    laptop: Browser, family: Family, deliveries: list[dict[str, Any]]
) -> None:
    """Covers: KAL-BUG-002"""
    assert (await _file(laptop)).status_code == 201
    [first] = await _stored_reports(family)
    assert first.log_excerpt is None
    line = {"ts": "2026-03-02T10:00:00+00:00", "level": "INFO", "logger": "kaleta", "msg": "hi"}
    SessionRingBuffer.append(str(first.session_id), line)
    SessionRingBuffer.append("s-another-browser", {**line, "msg": "not this session"})

    response = await _file(laptop, {**REPORT, "attach_logs": True})

    assert response.status_code == 201, response.text
    assert response.json()["logs_attached"] is True
    second = (await _stored_reports(family))[-1]
    assert second.log_excerpt is not None
    assert "hi" in second.log_excerpt
    assert "not this session" not in second.log_excerpt


async def test_the_webhook_gets_the_report_without_its_log_lines(
    laptop: Browser, deliveries: list[dict[str, Any]], family: Family
) -> None:
    """Covers: KAL-BUG-005"""
    assert (await _file(laptop)).status_code == 201
    [report] = await _stored_reports(family)
    SessionRingBuffer.append(
        str(report.session_id),
        {"ts": "2026-03-02T10:00:00+00:00", "level": "INFO", "logger": "kaleta", "msg": "x"},
    )

    response = await _file(laptop, {**REPORT, "attach_logs": True})
    # Delivery runs off the request path; wait for it as the event loop would.
    await asyncio.gather(*list(bug_report_delivery._in_flight))

    assert response.status_code == 201, response.text
    assert [payload["report_id"] for payload in deliveries] == [
        report.report_id,
        response.json()["report_id"],
    ]
    assert deliveries[-1]["summary"] == REPORT["summary"]
    assert deliveries[-1]["description"] == REPORT["description"]
    assert all("log_excerpt" not in payload for payload in deliveries)


async def test_no_report_is_filed_while_reports_are_off(
    laptop: Browser, family: Family, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "bug_reports_enabled", False)

    response = await _file(laptop)

    assert (response.status_code, response.json()["error"]["code"]) == (
        403,
        "bug_reports_disabled",
    )
    assert await _stored_reports(family) == []
    assert (await laptop.http.get(INSTANCE)).json()["bug_reports_enabled"] is False


async def test_a_report_is_withdrawn_even_while_reports_are_off(
    laptop: Browser,
    family: Family,
    deliveries: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Covers: KAL-BUG-004"""
    report_id = (await _file(laptop)).json()["report_id"]
    monkeypatch.setattr(settings, "bug_reports_enabled", False)

    response = await laptop.http.delete(f"{REPORTS}/{report_id}", headers=await laptop.proof())

    assert response.status_code == 204, response.text
    assert (await laptop.http.get(REPORTS)).json() == []
    assert await _stored_reports(family) == []


async def test_another_members_report_is_neither_listed_nor_withdrawn(
    laptop: Browser, family: Family
) -> None:
    report_id = await _add_foreign_report(family, user_id=None)

    listed = await laptop.http.get(REPORTS)
    response = await laptop.http.delete(f"{REPORTS}/{report_id}", headers=await laptop.proof())

    assert listed.json() == []
    assert (response.status_code, response.json()["error"]["code"]) == (404, "not_found")
    assert [report.report_id for report in await _stored_reports(family)] == [report_id]


async def test_another_familys_report_cannot_be_withdrawn(
    world: World, laptop: Browser, deliveries: list[dict[str, Any]]
) -> None:
    neighbour = world.new_browser()
    await neighbour.sign_in(world.nowakowie)
    report_id = (await _file(neighbour)).json()["report_id"]

    response = await laptop.http.delete(f"{REPORTS}/{report_id}", headers=await laptop.proof())

    assert (response.status_code, response.json()["error"]["code"]) == (404, "not_found")
    assert [report.report_id for report in await _stored_reports(world.nowakowie)] == [report_id]


async def test_a_report_is_not_filed_or_withdrawn_without_the_csrf_token(
    laptop: Browser, family: Family, deliveries: list[dict[str, Any]]
) -> None:
    report_id = (await _file(laptop)).json()["report_id"]

    filed = await laptop.http.post(REPORTS, json=REPORT, headers=SAME_ORIGIN)
    withdrawn = await laptop.http.delete(f"{REPORTS}/{report_id}", headers=SAME_ORIGIN)

    assert (filed.status_code, filed.json()["error"]["code"]) == (403, "csrf_failed")
    assert (withdrawn.status_code, withdrawn.json()["error"]["code"]) == (403, "csrf_failed")
    assert [report.report_id for report in await _stored_reports(family)] == [report_id]


async def test_a_bearer_token_cannot_file_list_or_withdraw(
    world: World, family: Family, laptop: Browser, deliveries: list[dict[str, Any]]
) -> None:
    report_id = (await _file(laptop)).json()["report_id"]
    token = {"Authorization": f"Bearer {await family.bearer_token()}"}
    script = world.new_browser()

    filed = await script.http.post(REPORTS, json=REPORT, headers=token)
    listed = await script.http.get(REPORTS, headers=token)
    withdrawn = await script.http.delete(f"{REPORTS}/{report_id}", headers=token)

    assert (filed.status_code, listed.status_code, withdrawn.status_code) == (401, 401, 401)
    assert [report.report_id for report in await _stored_reports(family)] == [report_id]


async def test_a_stranger_cannot_file_a_report(world: World, family: Family) -> None:
    stranger = world.new_browser()

    response = await stranger.http.post(REPORTS, json=REPORT, headers=SAME_ORIGIN)

    assert (response.status_code, response.json()["error"]["code"]) == (401, "unauthorized")
    assert await _stored_reports(family) == []


async def test_a_report_without_a_summary_names_the_field(laptop: Browser, family: Family) -> None:
    response = await _file(laptop, {**REPORT, "summary": "   "})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert await _stored_reports(family) == []


async def test_an_event_id_that_is_not_one_is_refused(laptop: Browser, family: Family) -> None:
    response = await _file(laptop, {**REPORT, "event_ids": ["<img src=x>"]})

    assert response.status_code == 422
    assert await _stored_reports(family) == []


# ── The test error, and the opt-out at work ──────────────────────────────────


async def test_the_test_error_is_not_there_without_debug(
    laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "debug", False)

    response = await laptop.http.post(f"{DEBUG}/test-error", headers=await laptop.proof())

    assert response.status_code == 404


async def test_a_test_error_carries_an_event_id_until_the_member_opts_out(
    laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "debug", True)
    monkeypatch.setattr(settings, "events_enabled", True)

    captured = await laptop.http.post(f"{DEBUG}/test-error", headers=await laptop.proof())
    await laptop.http.put(PRIVACY, json={"events_enabled": False}, headers=await laptop.proof())
    opted_out = await laptop.http.post(f"{DEBUG}/test-error", headers=await laptop.proof())

    assert (captured.status_code, captured.json()["error"]["code"]) == (500, "test_error")
    assert captured.json()["error"].get("event_id")
    assert (opted_out.status_code, opted_out.json()["error"]["code"]) == (500, "test_error")
    assert "event_id" not in opted_out.json()["error"]


async def test_the_session_reference_is_the_one_a_report_carries(
    laptop: Browser, family: Family, deliveries: list[dict[str, Any]]
) -> None:
    ref = (await laptop.http.get(PRIVACY)).json()["session_ref"]

    assert (await _file(laptop)).status_code == 201

    [report] = await _stored_reports(family)
    assert ref is not None and ref.startswith("s-")
    assert report.session_id == ref
    assert laptop.session_id not in ref
