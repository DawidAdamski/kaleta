# SPDX-License-Identifier: AGPL-3.0-or-later
"""Real browser sessions against the real API, for tests of the cookie path.

Nothing about the session is replaced: Starlette's ``SessionMiddleware`` signs
the cookie, NiceGUI's ``RequestTrackingMiddleware`` resolves it to a storage
bucket, the app's own rotation route finishes the sign-in, and the API opens
its own database sessions on a registry of the test's own
(``tests.household_helpers``), with encryption on.
"""

from __future__ import annotations

import base64
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from nicegui import app as nicegui_app
from nicegui.storage import RequestTrackingMiddleware, Storage
from sqlalchemy import select
from starlette.middleware.sessions import SessionMiddleware

from kaleta.api import create_api_router
from kaleta.api.errors import register_error_handlers
from kaleta.auth import session as session_mod
from kaleta.auth.providers import RegistryAuthProvider
from kaleta.auth.revocation_cache import revocation_cache
from kaleta.auth.routes import build_session_router
from kaleta.crypto import DataKey, key_ring
from kaleta.db import AsyncSessionFactory
from kaleta.db.tenant_context import use_tenant
from kaleta.db.types import use_data_key
from kaleta.models.account import Account
from kaleta.models.holding import Holding
from kaleta.models.tenant import Tenant, TenantStatus
from kaleta.schemas.identity import RegistrationMode
from kaleta.services.api_token_service import ApiTokenService
from kaleta.services.local_identity_service import LocalIdentityService
from tests.household_helpers import PASSWORD, Member, set_up_passphrase, sign_in

#: Plain HTTP with a port of its own, as on a home network.
BASE_URL = "http://kaleta.test:8080"
ACCOUNTS = "/api/v1/accounts/"
SESSION = "/api/v1/session"
CSRF_HEADER = "X-Kaleta-CSRF"
SAME_ORIGIN = {"Sec-Fetch-Site": "same-origin"}


@dataclass
class Family:
    """A family with one member, and the data key to look into its schema with."""

    member: Member
    key: DataKey

    async def rows(self) -> dict[str, list[tuple[int, str]]]:
        """Every account and holding, read past the API."""
        with use_tenant(self.member.context(self.key)), use_data_key(self.key):
            async with AsyncSessionFactory() as session:
                accounts = await session.execute(
                    select(Account.id, Account.name).order_by(Account.id)
                )
                holdings = await session.execute(
                    select(Holding.id, Holding.name).order_by(Holding.id)
                )
                return {
                    "accounts": [(row.id, row.name) for row in accounts],
                    "holdings": [(row.id, row.name) for row in holdings],
                }

    async def set_status(self, status: TenantStatus) -> None:
        async with AsyncSessionFactory.public() as public:
            tenant = await public.get(Tenant, self.member.tenant_id)
            assert tenant is not None
            tenant.status = status
            await public.commit()

    async def bearer_token(self) -> str:
        with use_tenant(self.member.context(self.key)), use_data_key(self.key):
            async with AsyncSessionFactory() as session:
                _row, raw = await ApiTokenService(session).create_token(
                    user_id=self.member.user_id, label="script"
                )
        return raw


@dataclass
class Browser:
    """One browser: a cookie jar, and what the server keeps for it."""

    http: httpx.AsyncClient
    storage: Storage
    app: FastAPI

    @property
    def session_id(self) -> str:
        """The storage id inside the signed cookie (the raw value changes on every response)."""
        payload = self.http.cookies[session_mod.SESSION_COOKIE_NAME].split(".", 1)[0]
        decoded = json.loads(base64.b64decode(payload + "=" * (-len(payload) % 4)))
        return str(decoded["id"])

    @property
    def bucket(self) -> Any:
        """``app.storage.user`` of this browser."""
        return self.storage._users[self.session_id]

    async def sign_in(self, family: Family, *, unlocked: bool = True) -> None:
        """Park a login and finish it on the rotation route, as the login page does."""
        self.app.state.signing_in = family.member
        rotate_url = (await self.http.get("/test/park-login")).text
        response = await self.http.get(rotate_url)
        assert response.headers["location"] == "/home"
        if unlocked:
            member_ref = f"tenant:{family.member.tenant_id}:user:{family.member.user_id}"
            key_ring.put(self.session_id, family.key, member_ref=member_ref)

    async def csrf_token(self) -> str:
        response = await self.http.get(SESSION)
        assert response.status_code == 200, response.text
        return str(response.json()["csrf_token"])

    async def proof(self) -> dict[str, str]:
        """What our own page sends with a write."""
        return {**SAME_ORIGIN, CSRF_HEADER: await self.csrf_token()}


@dataclass
class World:
    """Two families on one instance, and browsers to sign in to them."""

    app: FastAPI
    storage: Storage
    url: str
    kowalscy: Family
    nowakowie: Family
    browsers: list[Browser]

    def new_browser(self) -> Browser:
        http = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url=BASE_URL)
        browser = Browser(http, self.storage, self.app)
        self.browsers.append(browser)
        return browser


def _build_app() -> FastAPI:
    test_app = FastAPI()
    register_error_handlers(test_app)
    test_app.include_router(create_api_router())
    test_app.include_router(build_session_router())

    @test_app.get("/test/park-login")
    async def park_login() -> PlainTextResponse:
        member: Member = test_app.state.signing_in
        return PlainTextResponse(
            session_mod.park_login(
                user_id=member.user_id,
                username=member.email,
                target="/home",
                tenant=session_mod.SessionTenant(
                    tenant_id=member.tenant_id,
                    schema=member.schema,
                    auth_subject=member.subject,
                    email=member.email,
                ),
            )
        )

    test_app.add_middleware(RequestTrackingMiddleware)
    test_app.add_middleware(
        SessionMiddleware,
        secret_key="test-secret",
        session_cookie=session_mod.SESSION_COOKIE_NAME,
    )
    return test_app


async def _new_family(url: str, email: str) -> Family:
    result = await RegistryAuthProvider().sign_up(email, PASSWORD)
    assert result.identity is not None
    member = await sign_in(url, email)
    key = await set_up_passphrase(member, f"the passphrase of {email}")
    assert key is not None
    # Only browsers unlock from here on: the set-up's own entry is dropped.
    key_ring.lock(member.browser)
    return Family(replace(member, browser="none"), key)


@asynccontextmanager
async def browser_world(
    url: str, storage_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[World]:
    """The world on an empty ``household_database()``."""
    monkeypatch.setattr(Storage, "path", storage_path)
    storage = Storage()
    monkeypatch.setattr(nicegui_app, "storage", storage)
    # Families are numbered from 1 in every test's registry.
    revocation_cache.clear()
    kowalscy = await _new_family(url, "jan@example.com")
    async with AsyncSessionFactory.public() as public:
        await LocalIdentityService(public).set_registration_mode(RegistrationMode.OPEN)
    nowakowie = await _new_family(url, "ewa@example.com")
    world = World(_build_app(), storage, url, kowalscy, nowakowie, [])
    try:
        yield world
    finally:
        for browser in world.browsers:
            await browser.http.aclose()
        revocation_cache.clear()
