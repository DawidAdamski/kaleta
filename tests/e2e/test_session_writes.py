# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E: a page of ours writes through the API with nothing but its session.

The browser itself sets ``Origin``, ``Sec-Fetch-Site`` and the cookie here, and
the app runs with all of its middleware.

Covers: KAL-SPA-001, KAL-SPA-002
"""

from __future__ import annotations

from typing import Any

from playwright.sync_api import Page

from tests.e2e.conftest import login

_WRITE = """
async ({name, token}) => {
    const headers = {"Content-Type": "application/json"};
    if (token) headers["X-Kaleta-CSRF"] = token;
    const response = await fetch("/api/v1/institutions/", {
        method: "POST", headers, body: JSON.stringify({name, type: "bank"}),
    });
    return {status: response.status, body: await response.json()};
}
"""
_READ = "async (path) => { const r = await fetch(path); return {\
status: r.status, cache: r.headers.get('cache-control'), body: await r.json()}; }"


def _institutions(page: Page) -> list[str]:
    listed: dict[str, Any] = page.evaluate(_READ, "/api/v1/institutions/")
    return [row["name"] for row in listed["body"]]


def test_session_writes_from_a_page(page_no_auth: Page, base_url: str) -> None:
    """Covers: KAL-SPA-001, KAL-SPA-002"""
    page = page_no_auth
    login(page, base_url)
    session = page.evaluate(_READ, "/api/v1/session")
    assert session["status"] == 200
    assert session["cache"] == "no-store"
    assert session["body"]["locked"] is False

    refused = page.evaluate(_WRITE, {"name": "No Token Bank", "token": None})
    assert (refused["status"], refused["body"]["error"]["code"]) == (403, "csrf_failed")
    assert "No Token Bank" not in _institutions(page)

    token = session["body"]["csrf_token"]
    written = page.evaluate(_WRITE, {"name": "Session Write Bank", "token": token})
    assert written["status"] == 201, written
    assert "Session Write Bank" in _institutions(page)

    removed = page.evaluate(
        """async ({id, token}) => (await fetch(`/api/v1/institutions/${id}`, {
            method: "DELETE", headers: {"X-Kaleta-CSRF": token}})).status""",
        {"id": written["body"]["id"], "token": token},
    )
    assert removed == 204
