# SPDX-License-Identifier: AGPL-3.0-or-later
"""Whether a write that rides on the session cookie was sent by our own page.

A browser attaches the session cookie by itself, so the cookie alone says who
the browser belongs to, not which page asked. Two answers are needed before a
cookie may write (``docs/plans/spa-session-writes.md``): the request came from
this instance's own origin, and it carries the session's CSRF token, which only
a page of that origin can read.

Pure decisions over header values: nothing here reads a request or a session.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import SplitResult, urlsplit

from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from starlette.datastructures import Headers

CSRF_HEADER = "X-Kaleta-CSRF"

#: Keeps this key apart from every other one derived from ``KALETA_SECRET_KEY``.
_CSRF_KEY_INFO = b"kaleta/session-csrf/v1"
_DEFAULT_PORTS = {"http": 80, "https": 443}
#: ``host[:port]`` and nothing else. ``urlsplit`` alone would drop a path, a
#: query or a tab after it and compare the rest.
_HOST_HEADER = re.compile(r"(\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9._-]+)(:[0-9]{1,5})?")


@dataclass(frozen=True)
class RequestSource:
    """What a request's headers say about the page that sent it.

    Every value of each header is kept: a header that should come once and
    comes twice is ambiguous, and ambiguous is refused. ``X-Forwarded-Host`` is
    left out on purpose, because whoever sends the request may set it.
    """

    fetch_site: tuple[str, ...]
    origin: tuple[str, ...]
    host: tuple[str, ...]

    @classmethod
    def from_headers(cls, headers: Headers) -> RequestSource:
        return cls(
            fetch_site=tuple(headers.getlist("sec-fetch-site")),
            origin=tuple(headers.getlist("origin")),
            host=tuple(headers.getlist("host")),
        )

    def is_same_origin(self, public_url: str | None) -> bool:
        """The browser's own verdict when it gives one, else ``Origin`` compared.

        Browsers send ``Sec-Fetch-Site`` only over HTTPS and to localhost, so
        a plain-HTTP install on a home network is judged by ``Origin``.
        """
        if self.fetch_site:
            return self.fetch_site == ("same-origin",)
        if len(self.origin) != 1:
            return False
        origin = _parse_origin(self.origin[0])
        if origin is None:
            return False
        return origin == _origin_of_url(public_url) or self._is_addressed_to(origin)

    def _is_addressed_to(self, origin: _Origin) -> bool:
        """Whether ``Host`` names the origin's host and port.

        The scheme is not compared: behind a proxy that ends TLS the app sees
        ``http``. It only fills in the port a ``Host`` without one leaves out.
        """
        if len(self.host) != 1 or _HOST_HEADER.fullmatch(self.host[0]) is None:
            return False
        host = _split(f"{origin.scheme}://{self.host[0]}")
        return host is not None and _origin_of(host) == origin


@dataclass(frozen=True)
class _Origin:
    scheme: str
    host: str
    port: int


def _split(url: str) -> SplitResult | None:
    """``url`` split, or ``None`` when it does not parse or names a user."""
    try:
        parts = urlsplit(url)
        _ = parts.port  # raises for a port that is not a number in range
    except ValueError:
        return None
    return None if "@" in parts.netloc else parts


def _origin_of(parts: SplitResult) -> _Origin | None:
    default_port = _DEFAULT_PORTS.get(parts.scheme)
    if default_port is None or not parts.hostname:
        return None
    port = parts.port if parts.port is not None else default_port
    return _Origin(parts.scheme, parts.hostname, port)


def _parse_origin(value: str) -> _Origin | None:
    """An ``Origin`` header: scheme, host and port, nothing after them (so not ``null``)."""
    parts = _split(value)
    if parts is None or parts.path or parts.query or parts.fragment:
        return None
    return _origin_of(parts)


def _origin_of_url(url: str | None) -> _Origin | None:
    """The origin of ``KALETA_PUBLIC_URL``, which may end in a slash or a path."""
    parts = _split(url) if url else None
    return _origin_of(parts) if parts is not None else None


def derive_csrf_token(secret_key: str, session_id: str) -> str:
    """The CSRF token of ``session_id``: 64 hex digits.

    Derived, not stored: every replica computes the same one, sessions already
    open have one, and a rotated session id brings a new one.
    """
    key = HKDF(algorithm=SHA256(), length=32, salt=None, info=_CSRF_KEY_INFO).derive(
        secret_key.encode("utf-8")
    )
    return hmac.new(key, session_id.encode("utf-8"), hashlib.sha256).hexdigest()


def csrf_token_matches(given: Sequence[str], expected: str | None) -> bool:
    """Whether the header came exactly once and carries ``expected``.

    Bytes, because ``compare_digest`` refuses a ``str`` that is not ASCII with
    an exception, and a header may hold one.
    """
    if expected is None or len(given) != 1:
        return False
    return hmac.compare_digest(given[0].encode("utf-8", "replace"), expected.encode("utf-8"))
