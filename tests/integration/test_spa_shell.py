# SPDX-License-Identifier: AGPL-3.0-or-later
"""The SPA shell over HTTP: the page guard, the policy, the files, a missing build.

``/spa-shell-test`` is ported in these tests only.

Covers: KAL-SPA-005, KAL-SPA-007
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from nicegui import app as nicegui_app

from kaleta import spa
from kaleta.auth import middleware as middleware_mod
from kaleta.auth import session as session_mod
from kaleta.security_headers import SecurityHeadersMiddleware
from tests.conftest import SUITE_EMAIL, SUITE_FAMILY, SUITE_SUBJECT

SHELL_PATH = "/spa-shell-test"
INDEX = Path(__file__).resolve().parents[2] / "web" / "index.html"


@pytest.fixture
def bucket(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """The browser's session, signed out."""
    stored: dict[str, Any] = {}
    monkeypatch.setattr(session_mod.app, "storage", MagicMock(user=stored))
    return stored


@pytest.fixture
def build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A frontend build: the real page, and one script with a hash in its name."""
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text(INDEX.read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "assets" / "index-abc123.js").write_text("export {};", encoding="utf-8")
    monkeypatch.setattr(spa, "BUILD_DIR", tmp_path)
    return tmp_path


@pytest.fixture
def client(
    bucket: dict[str, Any], build: Path, monkeypatch: pytest.MonkeyPatch
) -> httpx.AsyncClient:
    """The app's own guard and headers around a ported path and one that is not."""
    monkeypatch.setattr(spa, "PORTED_PATHS", (SHELL_PATH, "/settings", "/settings/{tab}"))
    app = FastAPI()
    spa.register_spa(app)

    @app.get("/not-ported")
    async def _not_ported() -> PlainTextResponse:
        return PlainTextResponse("a NiceGUI page")

    guard: list[type] = []
    monkeypatch.setattr(nicegui_app, "add_middleware", lambda cls: guard.append(cls) or cls)
    middleware_mod.register_auth_middleware()
    app.add_middleware(guard[0])
    app.add_middleware(SecurityHeadersMiddleware)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


def _sign_in(monkeypatch: pytest.MonkeyPatch, *, unlocked: bool = True) -> None:
    family = session_mod.SessionTenant(
        tenant_id=SUITE_FAMILY.tenant_id,
        schema=SUITE_FAMILY.schema,
        auth_subject=SUITE_SUBJECT,
        email=SUITE_EMAIL,
    )
    session_mod.login_session(user_id=1, username="anna", tenant=family)

    async def _not_revoked() -> bool:
        return False

    monkeypatch.setattr(middleware_mod, "current_session_revoked", _not_revoked)
    monkeypatch.setattr(middleware_mod, "is_unlocked", lambda: unlocked)


async def test_a_signed_out_visitor_is_sent_to_the_login_page(client: httpx.AsyncClient) -> None:
    """Covers: KAL-SPA-005"""
    resp = await client.get(SHELL_PATH)
    assert resp.status_code == 307
    assert resp.headers["location"] == "/login?redirect_to=/spa-shell-test"


async def test_a_locked_session_is_sent_to_the_unlock_page(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The whole page guard applies, not only its first question."""
    _sign_in(monkeypatch, unlocked=False)
    resp = await client.get(SHELL_PATH)
    assert resp.status_code == 307
    assert resp.headers["location"] == "/unlock?redirect_to=/spa-shell-test"


async def test_a_member_gets_the_shell_in_their_language_and_mode(
    client: httpx.AsyncClient, bucket: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    _sign_in(monkeypatch)
    bucket.update(language="pl", dark_mode=True)
    resp = await client.get(SHELL_PATH)
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/html")
    assert resp.headers["cache-control"] == "no-cache"
    assert '<html lang="pl">' in resp.text
    assert '<body class="body--dark">' in resp.text


async def test_the_policy_allows_no_inline_script_and_no_eval(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A page of the SPA has the strict policy, a NiceGUI page the one it had.

    Covers: KAL-SPA-007
    """
    _sign_in(monkeypatch)
    strict = (await client.get(SHELL_PATH)).headers["content-security-policy"]
    assert "script-src 'self';" in strict
    assert "style-src 'self';" in strict
    assert "connect-src 'self';" in strict
    assert "unsafe-" not in strict
    assert "ws:" not in strict

    resp = await client.get("/not-ported")
    assert resp.text == "a NiceGUI page"
    loose = resp.headers["content-security-policy"]
    assert "script-src 'self' 'unsafe-inline' 'unsafe-eval'" in loose
    assert "connect-src 'self' ws: wss:" in loose


@pytest.mark.parametrize(
    ("path", "location"),
    [
        ("/settings/nonsense", "/settings/general"),
        ("/settings?tab=security", "/settings/security"),
        ("/settings?tab=household", "/settings/household"),
        ("/settings?tab=nonsense", "/settings/general"),
    ],
)
async def test_an_old_or_unknown_settings_address_goes_to_its_tab(
    path: str, location: str, client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """NiceGUI's ``?tab=`` keeps its 302 for old links; an unknown name is the first tab."""
    _sign_in(monkeypatch)
    resp = await client.get(path)
    assert resp.status_code == 302
    assert resp.headers["location"] == location


@pytest.mark.parametrize("path", ["/settings", "/settings/general", "/settings/household"])
async def test_settings_and_its_tabs_are_the_shell(
    path: str, client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _sign_in(monkeypatch)
    resp = await client.get(path)
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/html")


async def test_the_scripts_need_no_login_and_may_be_kept(client: httpx.AsyncClient) -> None:
    resp = await client.get("/spa/assets/index-abc123.js")
    assert resp.status_code == 200
    assert resp.headers["cache-control"] == "private, max-age=31536000, immutable"


async def test_a_missing_script_is_not_kept(client: httpx.AsyncClient) -> None:
    resp = await client.get("/spa/assets/index-old.js")
    assert resp.status_code == 404
    assert "immutable" not in resp.headers.get("cache-control", "")


async def test_a_ported_path_without_a_build_says_how_to_make_one(
    client: httpx.AsyncClient, build: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _sign_in(monkeypatch)
    (build / "index.html").unlink()
    resp = await client.get(SHELL_PATH)
    assert resp.status_code == 503
    assert "npm ci && npm run build" in resp.text


def test_nothing_is_registered_while_no_path_is_ported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A checkout without a frontend build starts as it always did."""
    monkeypatch.setattr(spa, "PORTED_PATHS", ())
    monkeypatch.setattr(spa, "BUILD_DIR", tmp_path / "nowhere")
    app = FastAPI()
    before = len(app.routes)
    spa.register_spa(app)
    assert len(app.routes) == before
