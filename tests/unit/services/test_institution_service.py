# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests for InstitutionService."""

from __future__ import annotations

import time

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ConflictError, ValidationError
from kaleta.models.institution import InstitutionType
from kaleta.schemas.institution import InstitutionCreate, InstitutionUpdate
from kaleta.services import InstitutionService
from kaleta.services.institution_service import MAX_LOGO_BYTES, logo_mime_of

SQL_INJECTION_NAMES = [
    "'; DROP TABLE institutions; --",
    "' OR '1'='1",
    "UNION SELECT * FROM institutions--",
    "admin'--",
]


@pytest.fixture
def svc(session: AsyncSession) -> InstitutionService:
    return InstitutionService(session)


class TestInstitutionServiceCreate:
    async def test_create_returns_institution_with_id(self, svc: InstitutionService):
        institution = await svc.create(InstitutionCreate(name="PKO Bank"))
        assert institution.id is not None
        assert institution.name == "PKO Bank"

    async def test_create_sets_default_type(self, svc: InstitutionService):
        institution = await svc.create(InstitutionCreate(name="Test Bank"))
        assert institution.type == InstitutionType.BANK

    async def test_create_preserves_all_fields(self, svc: InstitutionService):
        institution = await svc.create(
            InstitutionCreate(
                name="Revolut",
                type=InstitutionType.FINTECH,
                color="#FF5733",
                website="https://revolut.com",
                description="Digital bank.",
            )
        )
        assert institution.name == "Revolut"
        assert institution.type == InstitutionType.FINTECH
        assert institution.color == "#FF5733"
        assert institution.website == "https://revolut.com"
        assert institution.description == "Digital bank."

    async def test_create_with_nullable_fields_as_none(self, svc: InstitutionService):
        institution = await svc.create(InstitutionCreate(name="Minimal Bank"))
        assert institution.color is None
        assert institution.website is None
        assert institution.description is None

    async def test_create_all_institution_types(self, svc: InstitutionService):
        for i, institution_type in enumerate(InstitutionType):
            institution = await svc.create(
                InstitutionCreate(name=f"Institution {i}", type=institution_type)
            )
            assert institution.type == institution_type

    @pytest.mark.parametrize("payload", SQL_INJECTION_NAMES)
    async def test_sql_injection_name_stored_verbatim(self, svc: InstitutionService, payload: str):
        """ORM parameterises queries — injection string is stored as plain text."""
        institution = await svc.create(InstitutionCreate(name=payload[:100]))
        fetched = await svc.get(institution.id)
        assert fetched is not None
        assert fetched.name == payload[:100]

    async def test_xss_name_stored_verbatim(self, svc: InstitutionService):
        payload = "<script>alert('xss')</script>"
        institution = await svc.create(InstitutionCreate(name=payload[:100]))
        fetched = await svc.get(institution.id)
        assert fetched is not None
        assert fetched.name == payload[:100]

    async def test_xss_description_stored_verbatim(self, svc: InstitutionService):
        payload = '"><img src=x onerror=alert(1)>'
        institution = await svc.create(InstitutionCreate(name="Test", description=payload[:500]))
        fetched = await svc.get(institution.id)
        assert fetched is not None
        assert fetched.description == payload[:500]


class TestNameTakenMeanwhile:
    """Two members save the same name at once: both checks pass, the database decides."""

    @pytest.fixture
    def late_svc(
        self, svc: InstitutionService, monkeypatch: pytest.MonkeyPatch
    ) -> InstitutionService:
        async def sees_nothing(*_args: object, **_kwargs: object) -> None:
            return None

        monkeypatch.setattr(svc, "_check_name_free", sees_nothing)
        return svc

    async def test_create(self, late_svc: InstitutionService):
        await late_svc.create(InstitutionCreate(name="mBank"))
        with pytest.raises(ConflictError) as refused:
            await late_svc.create(InstitutionCreate(name="mBank"))
        assert (refused.value.field, refused.value.params) == ("name", {"name": "mBank"})
        assert [found.name for found in await late_svc.list()] == ["mBank"]

    async def test_rename(self, late_svc: InstitutionService):
        await late_svc.create(InstitutionCreate(name="mBank"))
        other = await late_svc.create(InstitutionCreate(name="PKO BP"))
        with pytest.raises(ConflictError) as refused:
            await late_svc.update(other.id, InstitutionUpdate(name="mBank"))
        assert refused.value.message_key == "errors.institution.name_taken"
        assert [found.name for found in await late_svc.list()] == ["mBank", "PKO BP"]


class TestLogoFormat:
    @pytest.mark.parametrize(
        ("content", "mime"),
        [
            (b"\x89PNG\r\n\x1a\n....", "image/png"),
            (b"\xff\xd8\xff\xe0....", "image/jpeg"),
            (b"RIFF\x10\x00\x00\x00WEBPVP8 ", "image/webp"),
            (b"<svg/>", "image/svg+xml"),
            (b"\xef\xbb\xbf\n <?xml version='1.0'?>\n<!-- <a> --><svg:svg >", "image/svg+xml"),
            (
                b'<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN">\n<svg\nid="a">',
                "image/svg+xml",
            ),
            (b'<!DOCTYPE svg [ <!ENTITY a "b"> <!ENTITY c "d"> ] ><svg>', "image/svg+xml"),
        ],
    )
    def test_recognised_by_its_first_bytes(self, content: bytes, mime: str):
        assert logo_mime_of(content) == mime

    @pytest.mark.parametrize(
        "content",
        [
            b"",
            b"  ",
            b"GIF89a",
            b"RIFF\x10\x00\x00\x00WAVEfmt ",
            b"<html><svg></svg></html>",
            b"<!DOCTYPE html><html><svg>",
            b"<svgx>",
            b"<!-- <svg>",
            b"<?xml",
            b"<!DOCTYPE svg [ <svg>",
        ],
    )
    def test_anything_else_is_refused(self, content: bytes):
        with pytest.raises(ValidationError) as refused:
            logo_mime_of(content)
        assert refused.value.field == "logo"

    def test_a_long_prologue_is_read_once(self):
        """2 MB of comments; reading the rest again for each one would take minutes."""
        started = time.perf_counter()
        for piece in (b"<!---->", b"<!a>", b"<??>"):
            with pytest.raises(ValidationError):
                logo_mime_of(piece * (MAX_LOGO_BYTES // len(piece)))
        assert time.perf_counter() - started < 20


class TestInstitutionServiceRead:
    async def test_get_nonexistent_returns_none(self, svc: InstitutionService):
        result = await svc.get(99999)
        assert result is None

    async def test_list_returns_all(self, svc: InstitutionService):
        await svc.create(InstitutionCreate(name="Alpha Bank"))
        await svc.create(InstitutionCreate(name="Beta Bank"))
        institutions = await svc.list()
        assert len(institutions) == 2

    async def test_list_ordered_by_name(self, svc: InstitutionService):
        await svc.create(InstitutionCreate(name="Zebra Finance"))
        await svc.create(InstitutionCreate(name="Alpha Bank"))
        institutions = await svc.list()
        assert institutions[0].name == "Alpha Bank"
        assert institutions[1].name == "Zebra Finance"

    async def test_list_empty_returns_empty_list(self, svc: InstitutionService):
        institutions = await svc.list()
        assert institutions == []

    async def test_get_with_accounts_nonexistent_returns_none(self, svc: InstitutionService):
        result = await svc.get_with_accounts(99999)
        assert result is None

    async def test_get_with_accounts_returns_institution(self, svc: InstitutionService):
        created = await svc.create(InstitutionCreate(name="Bank With Accounts"))
        result = await svc.get_with_accounts(created.id)
        assert result is not None
        assert result.id == created.id
        assert result.accounts == []


class TestInstitutionServiceUpdate:
    async def test_update_name(self, svc: InstitutionService):
        institution = await svc.create(InstitutionCreate(name="Old Name"))
        updated = await svc.update(institution.id, InstitutionUpdate(name="New Name"))
        assert updated is not None
        assert updated.name == "New Name"

    async def test_update_type(self, svc: InstitutionService):
        institution = await svc.create(InstitutionCreate(name="Test", type=InstitutionType.BANK))
        updated = await svc.update(institution.id, InstitutionUpdate(type=InstitutionType.BROKER))
        assert updated is not None
        assert updated.type == InstitutionType.BROKER

    async def test_update_optional_fields(self, svc: InstitutionService):
        institution = await svc.create(InstitutionCreate(name="Test Bank"))
        updated = await svc.update(
            institution.id,
            InstitutionUpdate(
                color="#123456",
                website="https://testbank.com",
                description="A test bank.",
            ),
        )
        assert updated is not None
        assert updated.color == "#123456"
        assert updated.website == "https://testbank.com"
        assert updated.description == "A test bank."

    async def test_update_nonexistent_returns_none(self, svc: InstitutionService):
        result = await svc.update(99999, InstitutionUpdate(name="x"))
        assert result is None

    async def test_update_only_provided_fields(self, svc: InstitutionService):
        institution = await svc.create(InstitutionCreate(name="Test", type=InstitutionType.FINTECH))
        updated = await svc.update(institution.id, InstitutionUpdate(name="New Name"))
        assert updated is not None
        assert updated.type == InstitutionType.FINTECH  # unchanged

    async def test_update_persists_to_db(self, svc: InstitutionService):
        institution = await svc.create(InstitutionCreate(name="Before"))
        await svc.update(institution.id, InstitutionUpdate(name="After"))
        fetched = await svc.get(institution.id)
        assert fetched is not None
        assert fetched.name == "After"


class TestInstitutionServiceDelete:
    async def test_delete_existing(self, svc: InstitutionService):
        institution = await svc.create(InstitutionCreate(name="To Delete"))
        result = await svc.delete(institution.id)
        assert result is True
        assert await svc.get(institution.id) is None

    async def test_delete_nonexistent_returns_false(self, svc: InstitutionService):
        result = await svc.delete(99999)
        assert result is False

    async def test_delete_does_not_affect_other_institutions(self, svc: InstitutionService):
        inst_a = await svc.create(InstitutionCreate(name="Keep Me"))
        inst_b = await svc.create(InstitutionCreate(name="Delete Me"))
        await svc.delete(inst_b.id)
        assert await svc.get(inst_a.id) is not None
        assert await svc.get(inst_b.id) is None
