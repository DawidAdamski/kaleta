# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reading a file sent as the raw request body, never more of it than a limit.

Raw, not multipart: FastAPI parses form data before the router's auth dependency
runs, and Starlette spools large parts to disk. A route that takes the ``Request``
reads nothing until its dependencies have passed, and this keeps the body in memory.
"""

from __future__ import annotations

from fastapi import Request

from kaleta.exceptions import KaletaError, ValidationError


async def read_body(request: Request, limit: int, too_large: KaletaError) -> bytes:
    """The body, or ``too_large`` as soon as it is known to pass ``limit`` bytes.

    ``Content-Length`` refuses it up front; the bytes are counted as well, so a
    lying or absent header does not get past the limit.
    """
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            size = int(declared)
        except ValueError:
            raise ValidationError("Content-Length is not a number.") from None
        if size > limit:
            raise too_large
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > limit:
            raise too_large
        chunks.append(chunk)
    return b"".join(chunks)
