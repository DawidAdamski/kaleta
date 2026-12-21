# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import base64
import codecs
import re

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from kaleta.db.types import exact_index
from kaleta.exceptions import ConflictError, PayloadTooLargeError, ValidationError
from kaleta.models.institution import NAME_CONSTRAINT, Institution
from kaleta.schemas.institution import InstitutionCreate, InstitutionUpdate
from kaleta.services.text_order import by_name

#: Logos are small brand marks; keep the ceiling well under the generic
#: upload cap so a stray large image cannot bloat the row (and its base64).
MAX_LOGO_BYTES = 2 * 1024 * 1024

#: File name ending → MIME type: what a page offers to choose, and all that is stored.
LOGO_MIME_BY_SUFFIX = {
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

#: The same formats as a member reads them.
LOGO_FORMATS = "SVG, PNG, JPG, WEBP"

_TEXT = re.compile(rb"\S")
_SVG_ROOT = re.compile(rb"<(?:svg:)?svg[\s/>]")
#: Where a DOCTYPE with declarations in brackets ends; drawing programs write those.
_DECLARATIONS_END = re.compile(rb"\]\s*>")


def _is_svg(content: bytes) -> bool:
    """Is ``<svg`` the first element, after whatever XML allows before it?

    Reads each byte once and parses nothing: the file comes from outside.
    """
    at = len(codecs.BOM_UTF8) if content.startswith(codecs.BOM_UTF8) else 0
    while True:
        text = _TEXT.search(content, at)
        if text is None:
            return False
        at = text.start()
        if content.startswith(b"<?", at):
            end = content.find(b"?>", at)
        elif content.startswith(b"<!--", at):
            end = content.find(b"-->", at)
        elif content.startswith(b"<!", at):
            end = content.find(b">", at)
            if end != -1 and content.find(b"[", at, end) != -1:
                closing = _DECLARATIONS_END.search(content, at)
                end = closing.end() - 1 if closing else -1
        else:
            return _SVG_ROOT.match(content, at) is not None
        if end == -1:
            return False
        at = content.index(b">", end) + 1


def logo_mime_of(content: bytes) -> str:
    """The MIME type of an image, by its first bytes, or ``ValidationError``.

    A file's name and the type a client sends with it are only claims; the logo is
    served with this type.
    """
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return LOGO_MIME_BY_SUFFIX[".png"]
    if content.startswith(b"\xff\xd8\xff"):
        return LOGO_MIME_BY_SUFFIX[".jpg"]
    if content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return LOGO_MIME_BY_SUFFIX[".webp"]
    if _is_svg(content):
        return LOGO_MIME_BY_SUFFIX[".svg"]
    raise ValidationError(
        f"The logo is not an image of a supported format: {LOGO_FORMATS}",
        message_key="errors.field.file_format",
        params={"formats": LOGO_FORMATS},
        field="logo",
    )


def logo_too_large() -> PayloadTooLargeError:
    limit = MAX_LOGO_BYTES // (1024 * 1024)
    return PayloadTooLargeError(
        f"The logo is larger than {limit} MB",
        message_key="errors.field.file_too_large",
        params={"limit": limit},
        field="logo",
    )


def _name_taken(name: str) -> ConflictError:
    return ConflictError(
        f"An institution named '{name}' already exists",
        message_key="errors.institution.name_taken",
        params={"name": name},
        field="name",
    )


class InstitutionService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list(self) -> list[Institution]:
        result = await self.session.execute(select(Institution))
        return by_name(result.scalars().all())

    async def get(self, institution_id: int) -> Institution | None:
        return await self.session.get(Institution, institution_id)

    async def get_with_accounts(self, institution_id: int) -> Institution | None:
        result = await self.session.execute(
            select(Institution)
            .options(selectinload(Institution.accounts))
            .where(Institution.id == institution_id)
        )
        return result.scalar_one_or_none()

    async def _check_name_free(self, name: str, *, own_id: int | None = None) -> None:
        """Refuse another institution's name: an exact match, "mBank" is not "MBANK"."""
        stmt = select(Institution.id).where(Institution.name_bidx == exact_index(name))
        if own_id is not None:
            stmt = stmt.where(Institution.id != own_id)
        if (await self.session.execute(stmt)).first() is not None:
            raise _name_taken(name)

    async def _commit(self, name: str) -> None:
        """Commit; when somebody else took ``name`` since the check, say that."""
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            if NAME_CONSTRAINT not in str(exc.orig):
                raise
            raise _name_taken(name) from exc

    async def create(self, data: InstitutionCreate) -> Institution:
        await self._check_name_free(data.name)
        institution = Institution(**data.model_dump())
        self.session.add(institution)
        await self._commit(data.name)
        await self.session.refresh(institution)
        return institution

    async def update(self, institution_id: int, data: InstitutionUpdate) -> Institution | None:
        institution = await self.get(institution_id)
        if institution is None:
            return None
        if data.name is not None:
            await self._check_name_free(data.name, own_id=institution_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(institution, field, value)
        await self._commit(institution.name)
        await self.session.refresh(institution)
        return institution

    async def delete(self, institution_id: int) -> bool:
        institution = await self.get(institution_id)
        if institution is None:
            return False
        await self.session.delete(institution)
        await self.session.commit()
        return True

    async def set_logo(self, institution_id: int, content: bytes) -> Institution | None:
        """Store *content* as this institution's logo (encrypted base64 + plaintext mime).

        Refuses an unsupported format and an oversize image. ``None`` when the
        institution does not exist.
        """
        if len(content) > MAX_LOGO_BYTES:
            raise logo_too_large()
        mime = logo_mime_of(content)
        institution = await self.get(institution_id)
        if institution is None:
            return None
        institution.logo_mime = mime
        institution.logo_b64 = base64.b64encode(content).decode("ascii")
        await self.session.commit()
        await self.session.refresh(institution)
        return institution

    async def clear_logo(self, institution_id: int) -> bool:
        """Drop the stored logo; returns ``False`` when the institution does not exist."""
        institution = await self.get(institution_id)
        if institution is None:
            return False
        institution.logo_mime = None
        institution.logo_b64 = None
        await self.session.commit()
        return True

    async def get_logo(self, institution_id: int) -> tuple[bytes, str] | None:
        """The logo ``(bytes, mime)`` for the serving route, or ``None`` when unset.

        Selects the deferred, encrypted column explicitly — an async lazy
        attribute load would raise ``MissingGreenlet``.
        """
        result = await self.session.execute(
            select(Institution.logo_b64, Institution.logo_mime).where(
                Institution.id == institution_id
            )
        )
        row = result.one_or_none()
        if row is None or row.logo_mime is None or row.logo_b64 is None:
            return None
        return base64.b64decode(row.logo_b64), row.logo_mime
