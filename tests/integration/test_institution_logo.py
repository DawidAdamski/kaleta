# SPDX-License-Identifier: AGPL-3.0-or-later
"""Institution logos live in the database, encrypted, not on the pod filesystem.

The bug this guards: logos were files under ``~/.kaleta/logos`` served at
``/logos/..``; on a redeploy that directory is wiped while the DB path
survives, so the avatar renders a broken image. Now the bytes are stored in
the family's own schema (base64 inside an ``EncryptedText`` column) and served
from a route — so they outlive any restart and ride the backup.

Covers: KAL-INS-010
"""

from __future__ import annotations

import base64
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import PayloadTooLargeError, ValidationError
from kaleta.schemas.institution import InstitutionCreate, InstitutionType
from kaleta.security_headers import SecurityHeadersMiddleware
from kaleta.services.institution_service import MAX_LOGO_BYTES, InstitutionService
from tests.integration.conftest import create_institution

# A 1x1 transparent PNG — the scenario's "uploaded logo", pinned as a literal.
_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAC0lEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)

_SVG_BYTES = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'


async def _make_institution(session: AsyncSession, name: str = "Revolut") -> int:
    inst = await InstitutionService(session).create(
        InstitutionCreate(name=name, type=InstitutionType.FINTECH)
    )
    return inst.id


async def test_logo_persists_in_db_across_reload(session: AsyncSession) -> None:
    """Covers: KAL-INS-010

    Store a logo, drop every in-memory row (a restart with session storage
    gone), then read it back: identical bytes mean it came from the DB column,
    not from a file or in-process state.
    """
    svc = InstitutionService(session)
    inst_id = await _make_institution(session)
    assert await svc.set_logo(inst_id, _PNG_BYTES) is not None

    session.expire_all()

    logo = await svc.get_logo(inst_id)
    assert logo is not None
    content, mime = logo
    assert content == _PNG_BYTES
    assert mime == "image/png"


async def test_has_logo_reflects_the_stored_state(session: AsyncSession) -> None:
    svc = InstitutionService(session)
    inst_id = await _make_institution(session)

    before = await svc.get(inst_id)
    assert before is not None and before.has_logo is False

    await svc.set_logo(inst_id, _PNG_BYTES)
    session.expire_all()
    after = await svc.get(inst_id)
    assert after is not None and after.has_logo is True


async def test_clear_logo_removes_it(session: AsyncSession) -> None:
    svc = InstitutionService(session)
    inst_id = await _make_institution(session)
    await svc.set_logo(inst_id, _PNG_BYTES)

    assert await svc.clear_logo(inst_id) is True
    session.expire_all()
    assert await svc.get_logo(inst_id) is None
    reloaded = await svc.get(inst_id)
    assert reloaded is not None and reloaded.has_logo is False


async def test_get_logo_is_none_without_a_logo(session: AsyncSession) -> None:
    svc = InstitutionService(session)
    inst_id = await _make_institution(session)
    assert await svc.get_logo(inst_id) is None


async def test_set_logo_rejects_unsupported_format(session: AsyncSession) -> None:
    svc = InstitutionService(session)
    inst_id = await _make_institution(session)
    with pytest.raises(ValidationError):
        await svc.set_logo(inst_id, b"GIF89a\x01\x00\x01\x00")


async def test_set_logo_rejects_oversize_image(session: AsyncSession) -> None:
    svc = InstitutionService(session)
    inst_id = await _make_institution(session)
    too_big = _PNG_BYTES.ljust(MAX_LOGO_BYTES + 1, b"\x00")
    with pytest.raises(PayloadTooLargeError):
        await svc.set_logo(inst_id, too_big)


async def test_logo_route_404_without_a_logo(api_client: AsyncClient) -> None:
    """The serving route is wired and returns 404 when nothing is stored."""
    created = await api_client.post(
        "/api/v1/institutions/", json={"name": "No Logo Bank", "type": "bank"}
    )
    inst_id = created.json()["id"]
    resp = await api_client.get(f"/api/v1/institutions/{inst_id}/logo")
    assert resp.status_code == 404


async def test_logo_route_serves_the_stored_image(
    session: AsyncSession, api_client: AsyncClient
) -> None:
    """Covers: KAL-INS-010

    The route is the "still served" half of the scenario. ``session`` and
    ``api_client`` share the test's single DB connection, so a logo stored
    through the service is visible to the HTTP request. The bytes come back
    byte-identical, with the image's own type and a private, sandboxed response.
    """
    svc = InstitutionService(session)
    inst_id = await _make_institution(session, name="Served Bank")
    await svc.set_logo(inst_id, _PNG_BYTES)

    resp = await api_client.get(f"/api/v1/institutions/{inst_id}/logo")

    assert resp.status_code == 200
    assert resp.content == _PNG_BYTES
    assert resp.headers["content-type"] == "image/png"
    assert "private" in resp.headers["cache-control"]
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in resp.headers["content-security-policy"]


async def test_the_web_app_keeps_the_logo_routes_own_policy(
    session: AsyncSession, api_client: AsyncClient
) -> None:
    """The middleware stamps the page policy only where a response has none."""
    svc = InstitutionService(session)
    inst_id = await _make_institution(session, name="Policy Bank")
    await svc.set_logo(inst_id, _SVG_BYTES)
    app = api_client._transport.app  # type: ignore[attr-defined]
    transport = ASGITransport(app=SecurityHeadersMiddleware(app))

    async with AsyncClient(
        transport=transport, base_url="http://test", headers=api_client.headers
    ) as web:
        logo = await web.get(f"/api/v1/institutions/{inst_id}/logo")
        other = await web.get("/api/v1/institutions/")

    assert logo.headers["content-type"] == "image/svg+xml"
    assert logo.headers["content-security-policy"] == "sandbox; default-src 'none'"
    assert logo.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'self'" in other.headers["content-security-policy"]


class TestUploadRoutes:
    async def test_upload_replace_and_remove(self, api_client: AsyncClient) -> None:
        created = await create_institution(api_client)
        url = f"/api/v1/institutions/{created['id']}/logo"

        first = await api_client.put(url, content=_PNG_BYTES)
        assert first.status_code == 200
        assert first.json()["has_logo"] is True
        assert first.json()["updated_at"] != created["updated_at"]

        # What it is comes from the bytes, whatever the client calls it.
        await api_client.put(url, content=_SVG_BYTES, headers={"content-type": "image/png"})
        served = await api_client.get(url)
        assert (served.content, served.headers["content-type"]) == (_SVG_BYTES, "image/svg+xml")

        assert (await api_client.delete(url)).status_code == 204
        assert (await api_client.get(url)).status_code == 404
        # Nothing left to remove is no error.
        assert (await api_client.delete(url)).status_code == 204

    async def test_a_picture_only_by_name_is_refused(self, api_client: AsyncClient) -> None:
        created = await create_institution(api_client)
        url = f"/api/v1/institutions/{created['id']}/logo"
        await api_client.put(url, content=_PNG_BYTES)

        for content in (b"<html><script>alert(1)</script></html>", b""):
            refused = await api_client.put(
                url, content=content, headers={"content-type": "image/png"}
            )
            assert refused.status_code == 422
            error = refused.json()["error"]
            assert (error["field"], error["message_key"], error["params"]) == (
                "logo",
                "errors.field.file_format",
                {"formats": "SVG, PNG, JPG, WEBP"},
            )
        # The logo that was there stays.
        assert (await api_client.get(url)).content == _PNG_BYTES

    async def test_a_body_over_the_limit_is_refused_while_it_is_read(
        self, api_client: AsyncClient
    ) -> None:
        created = await create_institution(api_client)
        url = f"/api/v1/institutions/{created['id']}/logo"
        chunk = b"\x00" * (512 * 1024)
        sent = 0

        async def endless() -> AsyncIterator[bytes]:
            nonlocal sent
            for _ in range(100):
                sent += 1
                yield chunk

        streamed = await api_client.put(url, content=endless())
        declared = await api_client.put(url, content=_PNG_BYTES.ljust(MAX_LOGO_BYTES + 1, b"\0"))
        at_the_limit = await api_client.put(url, content=_PNG_BYTES.ljust(MAX_LOGO_BYTES, b"\0"))

        for refused in (streamed, declared):
            assert refused.status_code == 413
            error = refused.json()["error"]
            assert (error["field"], error["message_key"], error["params"]) == (
                "logo",
                "errors.field.file_too_large",
                {"limit": "2"},
            )
        # 2 MB is four chunks; the fifth is the one too many.
        assert sent == 5
        assert at_the_limit.status_code == 200

    async def test_an_unknown_institution_is_a_404(self, api_client: AsyncClient) -> None:
        url = "/api/v1/institutions/999/logo"
        for response in (
            await api_client.put(url, content=_PNG_BYTES),
            await api_client.delete(url),
        ):
            assert response.status_code == 404
            assert response.json()["error"]["message_key"] == "errors.institution.not_found"

    async def test_without_a_login_nothing_is_read_or_changed(
        self, api_client_unauth: AsyncClient
    ) -> None:
        url = "/api/v1/institutions/1/logo"
        assert (await api_client_unauth.put(url, content=_PNG_BYTES)).status_code == 401
        assert (await api_client_unauth.delete(url)).status_code == 401
